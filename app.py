"""
Multi-Agent Interview Panel Simulator — PromptWars build

Flow (matches the official problem statement):
1. build_profile()       -> extracts facts from resume + transcript, using the job description as context
2. get_agent_opinions()  -> 4 SEPARATE, isolated Gemini calls (no agent sees another's opinion)
3. run_debate()          -> 1 call, AFTER all 4 opinions exist, forcing agents to respond to each other
4. final_decision()      -> 1 call, a "Judge" that reasons instead of averaging scores
5. Streamlit UI          -> lets you run one candidate, then move on to the next, and view past results
"""

import os
import time
import streamlit as st
import google.generativeai as genai
from google.api_core.exceptions import ResourceExhausted
from pypdf import PdfReader
from dotenv import load_dotenv

load_dotenv()
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
model = genai.GenerativeModel("gemini-3.6-flash")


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
# Each persona's instructions. Note NONE of these mention other agents —
# that's what keeps them independent.
PERSONAS = {
    "Technical Agent": """You are a Technical Evaluator. Judge the candidate's
technical skill and depth based ONLY on the profile and transcript below.
Every claim you make MUST be backed by a direct quote or fact from the text.
Give: a score (1-10), your opinion (2-3 sentences), and at least one supporting quote.""",

    "HR / Culture Agent": """You are an HR/Culture Evaluator. Judge the candidate's
communication style, teamwork signals, and honesty based ONLY on the profile
and transcript below. Every claim you make MUST be backed by a direct quote
or fact from the text.
Give: a score (1-10), your opinion (2-3 sentences), and at least one supporting quote.""",

    "Hiring Manager Agent": """You are a Hiring Manager. Judge whether this
candidate is worth hiring for THIS SPECIFIC ROLE (compare against the job
description provided), based ONLY on the profile and transcript below.
Every claim you make MUST be backed by a direct quote or fact from the text.
Give: a score (1-10), your opinion (2-3 sentences), and at least one supporting quote.""",

    "Skeptic Agent": """You are a Skeptic. Actively look for contradictions,
exaggeration, or red flags in the candidate's claims, based ONLY on the
profile and transcript below. Every claim you make MUST be backed by a direct
quote or fact from the text.
Give: a score (1-10), your opinion (2-3 sentences), and at least one supporting quote.""",
}


def get_agent_opinions(job_description: str, profile: str, resume_text: str, transcript_text: str) -> dict:
    """Calls Gemini once PER persona. Each call is completely separate —
    this is what makes the opinions independent."""
    opinions = {}
    for name, instructions in PERSONAS.items():
        prompt = f"""{instructions}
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

Simulate a debate between them. Requirements:
- At least one agent must directly respond to another agent's specific point
  (agreeing, disagreeing, or revising its own opinion because of it).
- Show this as a back-and-forth exchange, not 4 opinions side by side.
- If an agent changes its mind, say so explicitly and explain why — this is
  the moment that proves the opinion actually shifted because of the debate.

INDEPENDENT OPINIONS:
{combined}

Write the debate as a dialogue.
"""
    return call_ai(prompt)


# ---------- STEP 4: Final decision (not averaging) ----------
def final_decision(job_description: str, profile: str, opinions: dict, debate: str) -> str:
    combined = "\n\n".join(f"{name}:\n{text}" for name, text in opinions.items())
    prompt = f"""You are the final Decision Judge. You are given a job
description, a candidate profile, 4 independent agent opinions, and the
debate between those agents.

IMPORTANT: Do NOT simply average the 4 scores. Instead, reason about:
- Which evidence is strongest and best-supported by direct quotes
- How confident each agent seemed, and whether the debate changed that
- Which concerns were resolved in the debate and which were not
- Fit against the job description specifically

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
"""
    return call_ai(prompt)


def run_full_pipeline(job_description, resume_text, transcript_text):
    with st.spinner("Step 1/4: Building candidate profile..."):
        profile = build_profile(job_description, resume_text, transcript_text)
    st.subheader("Candidate Profile")
    st.markdown(profile)

    with st.spinner("Step 2/4: Getting 4 independent agent opinions..."):
        opinions = get_agent_opinions(job_description, profile, resume_text, transcript_text)
    st.subheader("Independent Agent Opinions")
    for name, text in opinions.items():
        with st.expander(name):
            st.markdown(text)

    with st.spinner("Step 3/4: Running the debate..."):
        debate = run_debate(opinions)
    st.subheader("Agent Debate")
    st.markdown(debate)

    with st.spinner("Step 4/4: Reaching final decision..."):
        report = final_decision(job_description, profile, opinions, debate)
    st.subheader("📋 Final Report")
    st.markdown(report)

    return {"profile": profile, "opinions": opinions, "debate": debate, "report": report}


# ---------------- Streamlit UI ----------------
st.set_page_config(page_title="Multi-Agent Interview Panel Simulator", page_icon="🕵️")
st.title("🕵️ Multi-Agent Interview Panel Simulator")

if "candidate_count" not in st.session_state:
    st.session_state.candidate_count = 1
if "evaluations" not in st.session_state:
    st.session_state.evaluations = {}

# Job description is shared across every candidate, so it lives outside the per-candidate loop
st.header("1. Job Description (shared for all candidates)")
job_description = get_text_input("job description", "jd")

st.header(f"2. Candidate #{st.session_state.candidate_count}")
count = st.session_state.candidate_count
candidate_label = st.text_input(
    "Candidate name/label", value=f"Candidate {count}", key=f"label_{count}"
)
resume_text = get_text_input("resume", f"resume_{count}")
transcript_text = get_text_input("interview transcript", f"transcript_{count}")

if st.button("Run Full Evaluation", type="primary"):
    if not job_description.strip() or not resume_text.strip() or not transcript_text.strip():
        st.warning("Please provide the job description, resume, and transcript first.")
    else:
        result = run_full_pipeline(job_description, resume_text, transcript_text)
        st.session_state.evaluations[candidate_label] = result
        st.success(f"Done evaluating {candidate_label}.")

        if st.button("➕ Evaluate Next Candidate"):
            st.session_state.candidate_count += 1
            st.rerun()

# Let the user revisit any candidate they've already evaluated
if st.session_state.evaluations:
    st.header("3. Previously Evaluated Candidates")
    chosen = st.selectbox("View a past evaluation:", list(st.session_state.evaluations.keys()))
    if chosen:
        st.markdown(st.session_state.evaluations[chosen]["report"])
