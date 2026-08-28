# Multi-Agent AI Interview Panel Simulator

An AI-powered interview simulator where multiple specialized agents act as a
virtual hiring panel. Each agent independently evaluates a candidate from a
different angle — technical skill, culture/communication, hiring fit, and
skepticism/red-flags — before debating each other and reaching a final,
reasoned hiring decision.

Built for the PromptWars x HackClub challenge (VIT Chennai, Aug 2026).

## What it does

1. **Candidate Profile Builder** — reads the job description, resume, and
   interview transcript, and extracts skills, experience, and specific
   claims the candidate made.
2. **4 independent agents** — Technical Agent, HR/Culture Agent, Hiring
   Manager Agent, and Skeptic Agent. Each is called separately with no
   access to the others' opinions, and every opinion must cite a real quote.
3. **Bias Audit Agent (unique)** — a 5th agent that reviews the other 4
   agents' *reasoning*, not the candidate, checking for bias not tied to
   job-relevant evidence (e.g. name, school prestige, communication-style
   stereotypes).
4. **Debate step** — after all 4 opinions exist, the agents respond to each
   other directly (agree, disagree, or revise), and restate a post-debate
   score.
5. **Opinion Drift Chart (unique)** — a bar chart visualizing each agent's
   score before vs after the debate, so you can literally see when and how
   much an opinion shifted.
6. **Final Decision** — a Judge step that reasons over all the evidence and
   confidence levels instead of averaging the 4 scores.
7. **Final Report** — recommendation, confidence level, strengths, concerns,
   and any disagreement that was never fully resolved.
8. **Multi-candidate support** — evaluate one candidate, then move to the
   next, and revisit any past candidate's report.

## Extra features beyond the requirements
- **Distinct agent voices** — each persona has its own communication style
  (precise/technical, warm/culture-focused, pragmatic/business, blunt/skeptical)
- **Interactive chat-style debate** — rendered as a live back-and-forth, not a wall of text
- **Judge Confidence Meter** — visualizes the final confidence level
- **Evidence highlighted inline** — quotes are bolded directly inside the
  resume/transcript text, not just listed separately
- **Data Gaps Panel** — a dedicated, always-visible section for anything the
  panel couldn't judge due to missing information
- **Leaderboard** — ranks candidates by recommendation + confidence (not by
  averaging scores, staying consistent with the challenge's core rule)
- **Downloadable report + downloadable drift chart (PNG)**
- **Unit tests** for all deterministic logic (`tests/test_helpers.py`, run with `pytest`)
- **Logging** of every pipeline step and API call (`app.log`)

## Tech stack
Python, Streamlit, Google Gemini API (`google-generativeai`), `pypdf` for
PDF parsing, `matplotlib` for the drift chart, `pytest` for unit tests.

## Project structure
```
app.py               # Gemini calls + Streamlit UI
helpers.py            # pure logic — no AI, no UI, fully unit-tested
tests/test_helpers.py # unit tests for helpers.py
```

## Setup

1. Get a free Gemini API key: https://aistudio.google.com/app/apikey

2. Create a virtual environment and activate it:
   ```
   python -m venv venv
   venv\Scripts\activate      # Windows
   source venv/bin/activate   # Mac/Linux
   ```

3. Install dependencies:
   ```
   pip install -r requirements.txt
   ```

4. Create a `.env` file in the project root with:
   ```
   GEMINI_API_KEY=your_actual_key_here
   ```

5. Run the app:
   ```
   streamlit run app.py
   ```

## Running the tests
```
pytest
```
All logic in `helpers.py` (score parsing, evidence matching, leaderboard
ranking, etc.) is covered — this runs independently of the Gemini API, so
it works even with no internet or API quota.

## Usage
- Upload (or paste) the job description once — it's shared across candidates.
- Upload the resume and transcript for a candidate, click **Run Full
  Evaluation**.
- After it finishes, click **Evaluate Next Candidate** to move to the next
  one.
- Use the dropdown at the bottom to revisit any past candidate's final
  report without re-running the AI.

## Notes
- If any part of the resume/transcript lacks enough information to judge,
  the agents are instructed to say so explicitly rather than inventing a
  score.
- API calls include automatic retry-with-backoff if the free-tier rate
  limit is hit.
