"""
Multi-Agent Interview Panel Simulator — PromptWars build

<<<<<<< HEAD
Flow:
1. build_profile()       -> extracts facts from resume + transcript, using job description as context
2. get_agent_opinions()  -> 4 SEPARATE, isolated Gemini calls (no agent sees another's opinion)
3. bias_audit()          -> UNIQUE: a 5th agent that checks the other 4 agents' REASONING for bias
4. run_debate()          -> AFTER all 4 opinions exist, forces agents to respond to each other,
                            and asks them to state a revised score at the end
5. Opinion Drift Chart   -> UNIQUE: visualizes each agent's score before vs after the debate
6. final_decision()      -> a "Judge" that reasons instead of averaging scores
7. Streamlit UI          -> run one candidate, move to the next, revisit past results
"""

import os
import re
import json
=======
Flow (matches the official problem statement):
1. build_profile()       -> extracts facts from resume + transcript, using the job description as context
2. get_agent_opinions()  -> 4 SEPARATE, isolated Gemini calls (no agent sees another's opinion)
3. run_debate()          -> 1 call, AFTER all 4 opinions exist, forcing agents to respond to each other
4. final_decision()      -> 1 call, a "Judge" that reasons instead of averaging scores
5. Streamlit UI          -> lets you run one candidate, then move on to the next, and view past results
"""

import os
>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca
import time
import streamlit as st
import google.generativeai as genai
from google.api_core.exceptions import ResourceExhausted
from pypdf import PdfReader
from dotenv import load_dotenv
<<<<<<< HEAD
import matplotlib.pyplot as plt
import numpy as np

load_dotenv()
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
model = genai.GenerativeModel("gemini-3.5-flash-lite")
=======

load_dotenv()
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
model = genai.GenerativeModel("gemini-3.6-flash")
>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca


def call_ai(prompt: str, max_retries: int = 3) -> str:
    """One place that talks to Gemini. Retries with a growing wait if we
    hit the rate limit (ResourceExhausted) instead of crashing."""
    for attempt in range(max_retries):
        try:
            response = model.generate_content(prompt)
            return response.text
        except ResourceExhausted:
            wait_seconds = 15 * (attempt + 1)
            st.warning(f"Rate limit hit — waiting {wait_seconds}s before retrying...")
            time.sleep(wait_seconds)
    raise ResourceExhausted("Still rate-limited after retries. Wait a bit longer and try again.")


<<<<<<< HEAD
def extract_pdf_pages(uploaded_file) -> list:
    """Reads a PDF and returns a list of text, one entry per page —
    needed so we can later say WHICH page a quote came from."""
    reader = PdfReader(uploaded_file)
    return [page.extract_text() or "" for page in reader.pages]


def get_document_input(label: str, key_prefix: str):
    """Gives the user a choice: upload a PDF, or paste text directly.
    Returns (full_text, list_of_pages) — pasted text counts as 1 page."""
    pdf_file = st.file_uploader(f"Upload {label} (PDF)", type="pdf", key=f"{key_prefix}_file")
    pasted_text = st.text_area(f"Or paste {label} text:", height=120, key=f"{key_prefix}_text")
    if pdf_file is not None:
        pages = extract_pdf_pages(pdf_file)
        return "\n".join(pages), pages
    return pasted_text, ([pasted_text] if pasted_text else [])


def extract_score(text: str):
    """Pulls the 'SCORE: X/10' line out of an agent's opinion. Returns None if missing."""
    match = re.search(r"SCORE:\s*(\d{1,2})", text)
    return int(match.group(1)) if match else None


def extract_revised_scores(debate_text: str, persona_names: list):
    """Pulls each agent's post-debate score from the 'REVISED SCORES:' block."""
    marker = "REVISED SCORES:"
    idx = debate_text.find(marker)
    block = debate_text[idx + len(marker):] if idx != -1 else debate_text
    revised = {}
    for name in persona_names:
        match = re.search(rf"{re.escape(name)}\s*:\s*(\d{{1,2}})", block)
        revised[name] = int(match.group(1)) if match else None
    return revised


def plot_drift_chart(persona_names, initial_scores, revised_scores):
    """Bar chart: each agent's score before vs after the debate."""
    x = np.arange(len(persona_names))
    width = 0.35
    fig, ax = plt.subplots()
    ax.bar(x - width / 2, initial_scores, width, label="Before Debate")
    ax.bar(x + width / 2, revised_scores, width, label="After Debate")
    ax.set_ylabel("Score (out of 10)")
    ax.set_title("Opinion Drift During Debate")
    ax.set_xticks(x)
    ax.set_xticklabels(persona_names, rotation=15, ha="right")
    ax.set_ylim(0, 10)
    ax.legend()
    st.pyplot(fig)


def normalize(text: str) -> str:
    """Collapses whitespace and lowercases text so quote matching isn't
    thrown off by line breaks or capitalization."""
    return re.sub(r"\s+", " ", text).lower().strip()


def extract_quotes(text: str) -> list:
    """Pulls out anything the AI put in double quotes (its cited evidence)."""
    return list(set(re.findall(r'"([^"\n]{8,200})"', text)))


def locate_quote(quote: str, resume_pages: list, transcript_pages: list) -> str:
    """UNIQUE FEATURE: checks which actual PDF page a quoted piece of
    evidence came from — this is what makes evidence traceable, not just
    claimed."""
    nq = normalize(quote)
    for i, page in enumerate(resume_pages, start=1):
        if nq in normalize(page):
            return f"Resume, page {i}"
    for i, page in enumerate(transcript_pages, start=1):
        if nq in normalize(page):
            return f"Transcript, page {i}"
    return "Not found verbatim (may be paraphrased)"


def build_evidence_map(report_text: str, resume_pages: list, transcript_pages: list) -> dict:
    quotes = extract_quotes(report_text)
    return {q: locate_quote(q, resume_pages, transcript_pages) for q in quotes}


def find_data_gaps(profile: str, opinions: dict) -> list:
    """UNIQUE FEATURE: scans everything the AI produced for moments it said
    'not enough information' and collects them in one visible place —
    proof the system doesn't guess when it shouldn't."""
    gaps = []
    pattern = re.compile(r"(not enough information[^.\n]*\.)", re.IGNORECASE)
    for match in pattern.findall(profile):
        gaps.append(f"Profile: {match.strip()}")
    for name, text in opinions.items():
        for match in pattern.findall(text):
            gaps.append(f"{name}: {match.strip()}")
    return gaps


def extract_field(report_text: str, field_name: str) -> str:
    """Pulls a single labeled line (like 'FINAL RECOMMENDATION: Hire') out
    of a final report, used to build the candidate comparison table."""
    pattern = re.compile(rf"{field_name}[:\-]?\s*(.+)", re.IGNORECASE)
    match = pattern.search(report_text)
    return match.group(1).strip() if match else "N/A"
=======
def extract_text_from_pdf(uploaded_file) -> str:
    """Reads a PDF uploaded through Streamlit and returns its text."""
    reader = PdfReader(uploaded_file)
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def get_text_input(label: str, key_prefix: str) -> str:
    """Gives the user a choice: upload a PDF, or paste text directly.
    Returns whichever one actually has content."""
    pdf_file = st.file_uploader(f"Upload {label} (PDF)", type="pdf", key=f"{key_prefix}_file")
    pasted_text = st.text_area(f"Or paste {label} text:", height=120, key=f"{key_prefix}_text")
    if pdf_file is not None:
        return extract_text_from_pdf(pdf_file)
    return pasted_text
>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca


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


# ---------- STEP 2: 4 independent agents ----------
<<<<<<< HEAD
=======
# Each persona's instructions. Note NONE of these mention other agents —
# that's what keeps them independent.
>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca
PERSONAS = {
    "Technical Agent": """You are a Technical Evaluator. Judge the candidate's
technical skill and depth based ONLY on the profile and transcript below.
Every claim you make MUST be backed by a direct quote or fact from the text.
<<<<<<< HEAD
Give your opinion (2-3 sentences) and at least one supporting quote.""",
=======
Give: a score (1-10), your opinion (2-3 sentences), and at least one supporting quote.""",
>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca

    "HR / Culture Agent": """You are an HR/Culture Evaluator. Judge the candidate's
communication style, teamwork signals, and honesty based ONLY on the profile
and transcript below. Every claim you make MUST be backed by a direct quote
or fact from the text.
<<<<<<< HEAD
Give your opinion (2-3 sentences) and at least one supporting quote.""",
=======
Give: a score (1-10), your opinion (2-3 sentences), and at least one supporting quote.""",
>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca

    "Hiring Manager Agent": """You are a Hiring Manager. Judge whether this
candidate is worth hiring for THIS SPECIFIC ROLE (compare against the job
description provided), based ONLY on the profile and transcript below.
Every claim you make MUST be backed by a direct quote or fact from the text.
<<<<<<< HEAD
Give your opinion (2-3 sentences) and at least one supporting quote.""",
=======
Give: a score (1-10), your opinion (2-3 sentences), and at least one supporting quote.""",
>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca

    "Skeptic Agent": """You are a Skeptic. Actively look for contradictions,
exaggeration, or red flags in the candidate's claims, based ONLY on the
profile and transcript below. Every claim you make MUST be backed by a direct
quote or fact from the text.
<<<<<<< HEAD
Give your opinion (2-3 sentences) and at least one supporting quote.""",
}

SCORE_INSTRUCTION = """
End your response with a new line in EXACTLY this format (replace X with a
whole number 1-10): SCORE: X/10
"""

=======
Give: a score (1-10), your opinion (2-3 sentences), and at least one supporting quote.""",
}

>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca

def get_agent_opinions(job_description: str, profile: str, resume_text: str, transcript_text: str) -> dict:
    """Calls Gemini once PER persona. Each call is completely separate —
    this is what makes the opinions independent."""
    opinions = {}
    for name, instructions in PERSONAS.items():
        prompt = f"""{instructions}
<<<<<<< HEAD
{SCORE_INSTRUCTION}
=======
>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca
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
<<<<<<< HEAD
        opinions[name] = call_ai(prompt)
        time.sleep(5)  # pause between calls so we don't burst past the rate limit
    return opinions


# ---------- UNIQUE FEATURE 1: Bias Audit Agent ----------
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
=======
        opinions[name] = call_ai(prompt)  # separate call, no other opinions included
        time.sleep(2)  # small pause between calls so we don't burst past the rate limit
    return opinions


# ---------- STEP 3: Debate ----------
def run_debate(opinions: dict) -> str:
    """Only called AFTER all 4 opinions exist. Forces the agents to react
    to each other directly, not just restate their own view."""
    combined = "\n\n".join(f"{name}:\n{text}" for name, text in opinions.items())
    prompt = f"""Below are 4 independent evaluations of a job candidate from
4 different agents: Technical Agent, HR/Culture Agent, Hiring Manager Agent,
and Skeptic Agent.
>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca

Simulate a debate between them. Requirements:
- At least one agent must directly respond to another agent's specific point
  (agreeing, disagreeing, or revising its own opinion because of it).
- Show this as a back-and-forth exchange, not 4 opinions side by side.
<<<<<<< HEAD
- If an agent changes its mind, say so explicitly and explain why.

After the dialogue, add a new section titled EXACTLY "REVISED SCORES:" and
then, on separate lines, list each agent's name followed by a colon and its
final score out of 10 AFTER the debate — one line per agent, e.g.:
Technical Agent: 8/10
Include all 4 agents even if a score didn't change.
=======
- If an agent changes its mind, say so explicitly and explain why — this is
  the moment that proves the opinion actually shifted because of the debate.
>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca

INDEPENDENT OPINIONS:
{combined}

Write the debate as a dialogue.
"""
    return call_ai(prompt)


# ---------- STEP 4: Final decision (not averaging) ----------
<<<<<<< HEAD
def final_decision(job_description: str, profile: str, opinions: dict, debate: str, audit: str) -> str:
    combined = "\n\n".join(f"{name}:\n{text}" for name, text in opinions.items())
    prompt = f"""You are the final Decision Judge. You are given a job
description, a candidate profile, 4 independent agent opinions, the debate
between those agents, and a bias audit of the agents' own reasoning.
=======
def final_decision(job_description: str, profile: str, opinions: dict, debate: str) -> str:
    combined = "\n\n".join(f"{name}:\n{text}" for name, text in opinions.items())
    prompt = f"""You are the final Decision Judge. You are given a job
description, a candidate profile, 4 independent agent opinions, and the
debate between those agents.
>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca

IMPORTANT: Do NOT simply average the 4 scores. Instead, reason about:
- Which evidence is strongest and best-supported by direct quotes
- How confident each agent seemed, and whether the debate changed that
- Which concerns were resolved in the debate and which were not
- Fit against the job description specifically
<<<<<<< HEAD
- Whether the bias audit raised any concerns that should lower your
  confidence in a particular agent's input
=======
>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca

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
<<<<<<< HEAD

BIAS AUDIT:
{audit}
=======
>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca
"""
    return call_ai(prompt)


<<<<<<< HEAD
def run_full_pipeline(job_description, resume_text, transcript_text, resume_pages, transcript_pages):
    with st.spinner("Step 1/6: Building candidate profile..."):
=======
def run_full_pipeline(job_description, resume_text, transcript_text):
    with st.spinner("Step 1/4: Building candidate profile..."):
>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca
        profile = build_profile(job_description, resume_text, transcript_text)
    st.subheader("Candidate Profile")
    st.markdown(profile)

<<<<<<< HEAD
    with st.spinner("Step 2/6: Getting 4 independent agent opinions..."):
=======
    with st.spinner("Step 2/4: Getting 4 independent agent opinions..."):
>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca
        opinions = get_agent_opinions(job_description, profile, resume_text, transcript_text)
    st.subheader("Independent Agent Opinions")
    for name, text in opinions.items():
        with st.expander(name):
            st.markdown(text)

<<<<<<< HEAD
    gaps = find_data_gaps(profile, opinions)
    st.subheader("⚠️ Data Gaps Flagged by the Panel")
    if gaps:
        for gap in gaps:
            st.markdown(f"- {gap}")
    else:
        st.caption("No gaps flagged — the panel found enough information to judge every aspect.")

    with st.spinner("Step 3/6: Auditing the panel for bias..."):
        audit = bias_audit(opinions)
    st.subheader("🔍 Panel Bias Audit")
    st.markdown(audit)

    with st.spinner("Step 4/6: Running the debate..."):
=======
    with st.spinner("Step 3/4: Running the debate..."):
>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca
        debate = run_debate(opinions)
    st.subheader("Agent Debate")
    st.markdown(debate)

<<<<<<< HEAD
    st.subheader("📊 Opinion Drift During Debate")
    persona_names = list(PERSONAS.keys())
    initial_scores = [extract_score(opinions[name]) or 5 for name in persona_names]
    revised = extract_revised_scores(debate, persona_names)
    revised_scores = [
        revised[name] if revised[name] is not None else initial_scores[i]
        for i, name in enumerate(persona_names)
    ]
    plot_drift_chart(persona_names, initial_scores, revised_scores)

    with st.spinner("Step 5/6: Reaching final decision..."):
        report = final_decision(job_description, profile, opinions, debate, audit)
    st.subheader("📋 Final Report")
    st.markdown(report)

    st.subheader("🔗 Evidence Traceability Map")
    evidence_map = build_evidence_map(report, resume_pages, transcript_pages)
    if evidence_map:
        for quote, location in evidence_map.items():
            st.markdown(f"> \"{quote}\"  \n**Found in:** {location}")
    else:
        st.caption("No quoted strings detected in the final report to trace.")

    st.download_button(
        "⬇️ Download Final Report",
        data=report,
        file_name="final_report.txt",
        mime="text/plain",
    )

    return {
        "profile": profile, "opinions": opinions, "audit": audit,
        "debate": debate, "report": report,
        "initial_scores": initial_scores, "revised_scores": revised_scores,
        "gaps": gaps,
    }


def save_result_cache(candidate_label: str, result: dict):
    """Saves a successful run to disk so it can be replayed later if the
    API is unavailable during the live demo. This is a genuine past result
    from this app, not fabricated data."""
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
=======
    with st.spinner("Step 4/4: Reaching final decision..."):
        report = final_decision(job_description, profile, opinions, debate)
    st.subheader("📋 Final Report")
    st.markdown(report)

    return {"profile": profile, "opinions": opinions, "debate": debate, "report": report}
>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca


# ---------------- Streamlit UI ----------------
st.set_page_config(page_title="Multi-Agent Interview Panel Simulator", page_icon="🕵️")
st.title("🕵️ Multi-Agent Interview Panel Simulator")

if "candidate_count" not in st.session_state:
    st.session_state.candidate_count = 1
if "evaluations" not in st.session_state:
    st.session_state.evaluations = {}

<<<<<<< HEAD
st.header("1. Job Description (shared for all candidates)")
job_description, _ = get_document_input("job description", "jd")
=======
# Job description is shared across every candidate, so it lives outside the per-candidate loop
st.header("1. Job Description (shared for all candidates)")
job_description = get_text_input("job description", "jd")
>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca

st.header(f"2. Candidate #{st.session_state.candidate_count}")
count = st.session_state.candidate_count
candidate_label = st.text_input(
    "Candidate name/label", value=f"Candidate {count}", key=f"label_{count}"
)
<<<<<<< HEAD
resume_text, resume_pages = get_document_input("resume", f"resume_{count}")
transcript_text, transcript_pages = get_document_input("interview transcript", f"transcript_{count}")
=======
resume_text = get_text_input("resume", f"resume_{count}")
transcript_text = get_text_input("interview transcript", f"transcript_{count}")
>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca

if st.button("Run Full Evaluation", type="primary"):
    if not job_description.strip() or not resume_text.strip() or not transcript_text.strip():
        st.warning("Please provide the job description, resume, and transcript first.")
    else:
<<<<<<< HEAD
        result = run_full_pipeline(job_description, resume_text, transcript_text, resume_pages, transcript_pages)
        st.session_state.evaluations[candidate_label] = result
        save_result_cache(candidate_label, result)
        st.success(f"Done evaluating {candidate_label}. (Saved locally as a backup too.)")
=======
        result = run_full_pipeline(job_description, resume_text, transcript_text)
        st.session_state.evaluations[candidate_label] = result
        st.success(f"Done evaluating {candidate_label}.")
>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca

        if st.button("➕ Evaluate Next Candidate"):
            st.session_state.candidate_count += 1
            st.rerun()

<<<<<<< HEAD
=======
# Let the user revisit any candidate they've already evaluated
>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca
if st.session_state.evaluations:
    st.header("3. Previously Evaluated Candidates")
    chosen = st.selectbox("View a past evaluation:", list(st.session_state.evaluations.keys()))
    if chosen:
        st.markdown(st.session_state.evaluations[chosen]["report"])
<<<<<<< HEAD

if len(st.session_state.evaluations) >= 2:
    st.header("4. Candidate Comparison (bonus)")
    rows = []
    for label, res in st.session_state.evaluations.items():
        rec = extract_field(res["report"], "FINAL RECOMMENDATION")
        conf = extract_field(res["report"], "CONFIDENCE LEVEL")
        rows.append({"Candidate": label, "Recommendation": rec, "Confidence": conf})
    st.table(rows)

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
=======
>>>>>>> 2acaf269058b58b77d0af26aa7d8fbc8d7fe5bca
