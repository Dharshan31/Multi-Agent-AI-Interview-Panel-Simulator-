"""
Multi-Agent Interview Panel Simulator — PromptWars build

Pure logic (no AI, no UI) lives in helpers.py and is unit-tested in
tests/test_helpers.py. This file handles the Gemini calls and the
Streamlit UI on top of that logic.

Flow:
1. build_profile()       -> extracts facts from resume + transcript, using job description as context
2. get_agent_opinions()  -> 4 SEPARATE, isolated Gemini calls (no agent sees another's opinion)
3. bias_audit()          -> a 5th agent that checks the other 4 agents' REASONING for bias
4. run_debate()          -> forces agents to respond to each other, then states revised scores
5. Opinion Drift Chart   -> visualizes each agent's score before vs after the debate
6. final_decision()      -> a Judge that reasons instead of averaging scores
7. Streamlit UI          -> sidebar inputs, chat-style debate, leaderboard, evidence highlighting
"""

import os
import io
import json
import time
import logging
import streamlit as st
import google.generativeai as genai
from google.api_core.exceptions import ResourceExhausted
from pypdf import PdfReader
from dotenv import load_dotenv
import matplotlib.pyplot as plt
import numpy as np

from helpers import (
    extract_score, extract_revised_scores, extract_quotes, build_evidence_map,
    highlight_quotes_in_text, find_data_gaps, extract_field, confidence_to_value,
    parse_debate_turns, leaderboard_rows,
)

# ---------------- Logging (for debuggability / code-quality) ----------------
logging.basicConfig(
    filename="app.log", level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
logger = logging.getLogger(__name__)

load_dotenv()
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
model = genai.GenerativeModel("gemini-3.5-flash-lite")


def call_ai(prompt: str, max_retries: int = 3) -> str:
    """One place that talks to Gemini. Retries with a growing wait if we
    hit the rate limit instead of crashing. Every call is logged."""
    for attempt in range(max_retries):
        try:
            logger.info("Calling Gemini (attempt %d, prompt length %d chars)", attempt + 1, len(prompt))
            response = model.generate_content(prompt)
            logger.info("Gemini call succeeded (response length %d chars)", len(response.text))
            return response.text
        except ResourceExhausted:
            wait_seconds = 15 * (attempt + 1)
            logger.warning("Rate limit hit on attempt %d, waiting %ds", attempt + 1, wait_seconds)
            st.warning(f"Rate limit hit — waiting {wait_seconds}s before retrying...")
            time.sleep(wait_seconds)
    logger.error("Still rate-limited after %d retries", max_retries)
    raise ResourceExhausted("Still rate-limited after retries. Wait a bit longer and try again.")


def extract_pdf_pages(uploaded_file) -> list:
    """Reads a PDF and returns a list of text, one entry per page."""
    reader = PdfReader(uploaded_file)
    return [page.extract_text() or "" for page in reader.pages]


def get_document_input(label: str, key_prefix: str, container=st):
    """Gives the user a choice: upload a PDF, or paste text directly.
    Returns (full_text, list_of_pages). `container` lets us render this
    in the sidebar or the main area."""
    pdf_file = container.file_uploader(f"Upload {label} (PDF)", type="pdf", key=f"{key_prefix}_file")
    pasted_text = container.text_area(f"Or paste {label} text:", height=100, key=f"{key_prefix}_text")
    if pdf_file is not None:
        pages = extract_pdf_pages(pdf_file)
        return "\n".join(pages), pages
    return pasted_text, ([pasted_text] if pasted_text else [])


def plot_drift_chart(persona_names, initial_scores, revised_scores):
    """Bar chart: each agent's score before vs after the debate.
    Also offers the chart itself as a downloadable PNG, and includes a
    text description below it for accessibility (screen readers cannot
    read the contents of an image)."""
    x = np.arange(len(persona_names))
    width = 0.35
    fig, ax = plt.subplots()
    bars1 = ax.bar(x - width / 2, initial_scores, width, label="Before Debate")
    bars2 = ax.bar(x + width / 2, revised_scores, width, label="After Debate")
    ax.bar_label(bars1, padding=3)
    ax.bar_label(bars2, padding=3)
    ax.set_ylabel("Score (out of 10)")
    ax.set_title("Opinion Drift During Debate")
    ax.set_xticks(x)
    ax.set_xticklabels(persona_names, rotation=15, ha="right")
    ax.set_ylim(0, 10)
    ax.legend()
    st.pyplot(fig)

    # Text alternative to the chart image, for screen readers and quick scanning
    summary_lines = [
        f"- **{name}**: {before} → {after}"
        + (" (changed)" if before != after else " (unchanged)")
        for name, before, after in zip(persona_names, initial_scores, revised_scores)
    ]
    st.caption("Chart data (text alternative): " + "; ".join(
        f"{name} {before}\u2192{after}" for name, before, after in zip(persona_names, initial_scores, revised_scores)
    ))
    with st.expander("View drift data as text (accessibility)"):
        st.markdown("\n".join(summary_lines))

    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    st.download_button(
        "⬇️ Download Drift Chart (PNG)", data=buf.getvalue(),
        file_name="opinion_drift_chart.png", mime="image/png",
    )


# Shared instruction added to every agent so the "don't make up a score" rule is enforced everywhere
NO_GUESSING_RULE = """
If the resume/transcript does not contain enough information to judge a
particular aspect, say so explicitly (e.g. "Not enough information to assess
X") instead of inventing a score or opinion for it.
"""


# ---------- STEP 1: Candidate Profile Builder ----------
def build_profile(job_description: str, resume_text: str, transcript_text: str) -> str:
    prompt = f"""You are extracting facts for a hiring pipeline.
Read the job description, resume, and interview transcript below. Pull out:
- Key skills claimed
- Work/project experience
- Specific claims the candidate made about themselves (quote them)
- Academic background
- How their background relates to the job description's requirements

Output as clear structured text (use headers), not prose paragraphs.
{NO_GUESSING_RULE}

JOB DESCRIPTION:
{job_description}

RESUME:
{resume_text}

INTERVIEW TRANSCRIPT:
{transcript_text}
"""
    return call_ai(prompt)


# ---------- STEP 2: 4 independent agents, each with a distinct voice ----------
PERSONAS = {
    "Technical Agent": """You are a Technical Evaluator. Judge the candidate's
technical skill and depth based ONLY on the profile and transcript below.
Every claim you make MUST be backed by a direct quote or fact from the text.
COMMUNICATION STYLE: Speak precisely. Reference specific tools, frameworks,
or technical concepts by name. Be exacting about depth vs surface knowledge.
Give your opinion (2-3 sentences) and at least one supporting quote.""",

    "HR / Culture Agent": """You are an HR/Culture Evaluator. Judge the candidate's
communication style, teamwork signals, and honesty based ONLY on the profile
and transcript below. Every claim you make MUST be backed by a direct quote
or fact from the text.
COMMUNICATION STYLE: Speak warmly and focus on tone, communication patterns,
and team dynamics — notice HOW something was said, not just what.
Give your opinion (2-3 sentences) and at least one supporting quote.""",

    "Hiring Manager Agent": """You are a Hiring Manager. Judge whether this
candidate is worth hiring for THIS SPECIFIC ROLE (compare against the job
description provided), based ONLY on the profile and transcript below.
Every claim you make MUST be backed by a direct quote or fact from the text.
COMMUNICATION STYLE: Speak pragmatically, focused on business outcomes, team
fit, and time-to-productivity — like someone who owns the hiring budget.
Give your opinion (2-3 sentences) and at least one supporting quote.""",

    "Skeptic Agent": """You are a Skeptic. Actively look for contradictions,
exaggeration, or red flags in the candidate's claims, based ONLY on the
profile and transcript below. Every claim you make MUST be backed by a direct
quote or fact from the text.
COMMUNICATION STYLE: Speak bluntly, use rhetorical questions, and assume
claims are exaggerated until proven otherwise with hard evidence.
Give your opinion (2-3 sentences) and at least one supporting quote.""",
}

SCORE_INSTRUCTION = """
End your response with a new line in EXACTLY this format (replace X with a
whole number 1-10): SCORE: X/10
"""


def get_agent_opinions(job_description: str, profile: str, resume_text: str, transcript_text: str) -> dict:
    """Calls Gemini once PER persona. Each call is completely separate —
    this is what makes the opinions independent."""
    opinions = {}
    for name, instructions in PERSONAS.items():
        logger.info("Getting opinion from %s", name)
        prompt = f"""{instructions}
{SCORE_INSTRUCTION}
{NO_GUESSING_RULE}

JOB DESCRIPTION:
{job_description}

CANDIDATE PROFILE:
{profile}

RESUME:
{resume_text}

INTERVIEW TRANSCRIPT:
{transcript_text}
"""
        opinions[name] = call_ai(prompt)
        time.sleep(5)  # pause between calls so we don't burst past the rate limit
    return opinions


# ---------- Bias Audit Agent ----------
def bias_audit(opinions: dict) -> str:
    """A 5th agent that does NOT evaluate the candidate. It reviews the other
    4 agents' REASONING for signs of bias not tied to job-relevant evidence."""
    combined = "\n\n".join(f"{name}:\n{text}" for name, text in opinions.items())
    prompt = f"""You are a Bias Auditor for a hiring panel. You do NOT evaluate
the candidate yourself. Your only job is to review the following 4 independent
agent opinions and check whether any of them appear to base their judgment on
factors that are NOT relevant to job performance — for example: name-based
assumptions, communication-style stereotypes, unearned prestige assumptions
about a school/company, gender-coded language, or age-related assumptions —
instead of concrete quotes/evidence about job-relevant skills.

For each concern you find, quote the exact line from the agent's opinion that
raised it, and name which agent said it.
If you find no such issues, say so clearly, and briefly note why the opinions
look evidence-based rather than assuming bias where none exists.

AGENT OPINIONS:
{combined}
"""
    return call_ai(prompt)


# ---------- STEP 3: Debate ----------
def run_debate(opinions: dict) -> str:
    """Forces the agents to react to each other directly, then states a
    revised score per agent so we can chart the drift."""
    combined = "\n\n".join(f"{name}:\n{text}" for name, text in opinions.items())
    persona_list = ", ".join(PERSONAS.keys())
    prompt = f"""Below are 4 independent evaluations of a job candidate from
4 different agents: {persona_list}.

Simulate a debate between them, staying true to each agent's communication
style from their earlier opinions. Requirements:
- At least one agent must directly respond to another agent's specific point
  (agreeing, disagreeing, or revising its own opinion because of it).
- Show this as a back-and-forth exchange, not 4 opinions side by side.
- If an agent changes its mind, say so explicitly and explain why.
- Format each line as "Agent Name: dialogue" so it can be parsed.

After the dialogue, add a new section titled EXACTLY "REVISED SCORES:" and
then, on separate lines, list each agent's name followed by a colon and its
final score out of 10 AFTER the debate — one line per agent, e.g.:
Technical Agent: 8/10
Include all 4 agents even if a score didn't change.

INDEPENDENT OPINIONS:
{combined}

Write the debate as a dialogue.
"""
    return call_ai(prompt)


# ---------- STEP 4: Final decision (not averaging) ----------
def final_decision(job_description: str, profile: str, opinions: dict, debate: str, audit: str) -> str:
    combined = "\n\n".join(f"{name}:\n{text}" for name, text in opinions.items())
    prompt = f"""You are the final Decision Judge. You are given a job
description, a candidate profile, 4 independent agent opinions, the debate
between those agents, and a bias audit of the agents' own reasoning.

IMPORTANT: Do NOT simply average the 4 scores. Instead, reason about:
- Which evidence is strongest and best-supported by direct quotes
- How confident each agent seemed, and whether the debate changed that
- Which concerns were resolved in the debate and which were not
- Fit against the job description specifically
- Whether the bias audit raised any concerns that should lower your
  confidence in a particular agent's input

Produce a final report with these exact sections:
1. FINAL RECOMMENDATION (hire / no hire / borderline)
2. CONFIDENCE LEVEL (low / medium / high, with a one-line reason)
3. STRENGTHS (bullet points, with quotes)
4. CONCERNS (bullet points, with quotes)
5. UNRESOLVED DISAGREEMENTS (anything the agents never fully agreed on)

JOB DESCRIPTION:
{job_description}

CANDIDATE PROFILE:
{profile}

INDEPENDENT OPINIONS:
{combined}

DEBATE:
{debate}

BIAS AUDIT:
{audit}
"""
    return call_ai(prompt)


def save_result_cache(candidate_label: str, result: dict):
    """Saves a successful run to disk as an offline demo safety net."""
    cache_path = "results_cache.json"
    cache = {}
    if os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            cache = json.load(f)
    cache[candidate_label] = result
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(cache, f, indent=2)


def load_result_cache() -> dict:
    cache_path = "results_cache.json"
    if os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def run_full_pipeline(job_description, resume_text, transcript_text, resume_pages, transcript_pages):
    progress = st.progress(0, text="Starting evaluation...")

    profile = build_profile(job_description, resume_text, transcript_text)
    progress.progress(1 / 6, text="Step 1/6 done: profile built")
    st.subheader("Candidate Profile")
    st.markdown(profile)

    opinions = get_agent_opinions(job_description, profile, resume_text, transcript_text)
    progress.progress(2 / 6, text="Step 2/6 done: 4 independent opinions collected")
    st.subheader("Independent Agent Opinions")
    for name, text in opinions.items():
        with st.expander(name):
            st.markdown(text)

    gaps = find_data_gaps(profile, opinions)
    with st.container(border=True):
        st.subheader("⚠️ Data Gaps Panel")
        if gaps:
            for gap in gaps:
                st.warning(gap)
        else:
            st.caption("No gaps flagged — the panel found enough information to judge every aspect.")

    audit = bias_audit(opinions)
    progress.progress(3 / 6, text="Step 3/6 done: bias audit complete")
    st.subheader("🔍 Panel Bias Audit")
    bias_flags = extract_quotes(audit)
    st.metric("Bias Flags Quoted", len(bias_flags))
    st.markdown(audit)

    debate = run_debate(opinions)
    progress.progress(4 / 6, text="Step 4/6 done: debate complete")
    st.subheader("💬 Agent Debate (interactive)")
    persona_names = list(PERSONAS.keys())
    for speaker, content in parse_debate_turns(debate, persona_names):
        with st.chat_message("assistant"):
            st.markdown(f"**{speaker}:** {content}")

    st.subheader("📊 Opinion Drift During Debate")
    initial_scores = [extract_score(opinions[name]) or 5 for name in persona_names]
    revised = extract_revised_scores(debate, persona_names)
    revised_scores = [
        revised[name] if revised[name] is not None else initial_scores[i]
        for i, name in enumerate(persona_names)
    ]
    plot_drift_chart(persona_names, initial_scores, revised_scores)

    report = final_decision(job_description, profile, opinions, debate, audit)
    progress.progress(5 / 6, text="Step 5/6 done: final decision reached")
    st.subheader("📋 Final Report")
    st.markdown(report)

    st.subheader("🎯 Judge Confidence Meter")
    conf_text = extract_field(report, "CONFIDENCE LEVEL")
    st.progress(confidence_to_value(conf_text) / 100)
    st.caption(f"Confidence: {conf_text}")

    st.subheader("🔗 Evidence Traceability Map")
    evidence_map = build_evidence_map(report, resume_pages, transcript_pages)
    if evidence_map:
        for quote, location in evidence_map.items():
            st.markdown(f"> \"{quote}\"  \n**Found in:** {location}")
    else:
        st.caption("No quoted strings detected in the final report to trace.")

    resume_quotes = [q for q, loc in evidence_map.items() if loc.startswith("Resume")]
    transcript_quotes = [q for q, loc in evidence_map.items() if loc.startswith("Transcript")]
    with st.expander("📄 Resume with evidence highlighted"):
        st.markdown(highlight_quotes_in_text(resume_text, resume_quotes))
    with st.expander("🗣️ Transcript with evidence highlighted"):
        st.markdown(highlight_quotes_in_text(transcript_text, transcript_quotes))

    st.download_button(
        "⬇️ Download Final Report", data=report,
        file_name="final_report.txt", mime="text/plain",
    )

    progress.progress(1.0, text="Step 6/6 done: evaluation complete")

    return {
        "profile": profile, "opinions": opinions, "audit": audit,
        "debate": debate, "report": report,
        "initial_scores": initial_scores, "revised_scores": revised_scores,
        "gaps": gaps,
    }


# ---------------- Streamlit UI ----------------
st.set_page_config(page_title="Multi-Agent Interview Panel Simulator", page_icon="🕵️", layout="wide")
st.title("🕵️ Multi-Agent Interview Panel Simulator")

if "candidate_count" not in st.session_state:
    st.session_state.candidate_count = 1
if "evaluations" not in st.session_state:
    st.session_state.evaluations = {}

with st.sidebar:
    st.header("1. Job Description")
    st.caption("Shared across all candidates.")
    job_description, _ = get_document_input("job description", "jd", container=st.sidebar)

    st.header(f"2. Candidate #{st.session_state.candidate_count}")
    count = st.session_state.candidate_count
    candidate_label = st.text_input(
        "Candidate name/label", value=f"Candidate {count}", key=f"label_{count}"
    )
    resume_text, resume_pages = get_document_input("resume", f"resume_{count}", container=st.sidebar)
    transcript_text, transcript_pages = get_document_input(
        "interview transcript", f"transcript_{count}", container=st.sidebar
    )
    run_clicked = st.button("Run Full Evaluation", type="primary")
    next_clicked = st.button("➕ Evaluate Next Candidate")

if run_clicked:
    if not job_description.strip() or not resume_text.strip() or not transcript_text.strip():
        st.warning("Please provide the job description, resume, and transcript first.")
    else:
        result = run_full_pipeline(job_description, resume_text, transcript_text, resume_pages, transcript_pages)
        st.session_state.evaluations[candidate_label] = result
        save_result_cache(candidate_label, result)
        st.success(f"Done evaluating {candidate_label}. (Saved locally as a backup too.)")

if next_clicked:
    st.session_state.candidate_count += 1
    st.rerun()

if st.session_state.evaluations:
    st.header("3. Previously Evaluated Candidates")
    chosen = st.selectbox("View a past evaluation:", list(st.session_state.evaluations.keys()))
    if chosen:
        st.markdown(st.session_state.evaluations[chosen]["report"])

if len(st.session_state.evaluations) >= 2:
    st.header("🏆 Leaderboard")
    st.caption("Ranked by recommendation + confidence — NOT by averaging agent scores.")
    st.table(leaderboard_rows(st.session_state.evaluations))

st.divider()
st.caption("⚠️ Backup: if the API fails during a live demo, you can still show a real result saved earlier.")
cached = load_result_cache()
if cached:
    backup_choice = st.selectbox("Load a saved backup result:", list(cached.keys()), key="backup_select")
    if st.button("Show backup result"):
        st.subheader(f"📋 Final Report (saved earlier) — {backup_choice}")
        st.markdown(cached[backup_choice]["report"])
        st.subheader("Independent Agent Opinions (saved earlier)")
        for name, text in cached[backup_choice]["opinions"].items():
            with st.expander(name):
                st.markdown(text)
        st.subheader("Agent Debate (saved earlier)")
        st.markdown(cached[backup_choice]["debate"])
