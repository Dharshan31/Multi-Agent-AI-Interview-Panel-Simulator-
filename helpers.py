"""
Pure helper functions — no Streamlit, no API calls, no side effects.
Fully unit-testable in isolation (see tests/test_helpers.py).
"""
import re


def normalize(text: str) -> str:
    """Collapses whitespace and lowercases text so quote matching isn't
    thrown off by line breaks or capitalization."""
    return re.sub(r"\s+", " ", text).lower().strip()


def extract_quotes(text: str) -> list:
    """Pulls out anything in double quotes (an agent's cited evidence)."""
    return list(set(re.findall(r'"([^"\n]{8,200})"', text)))


def locate_quote(quote: str, resume_pages: list, transcript_pages: list) -> str:
    """Checks which actual PDF page a quoted piece of evidence came from."""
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


def highlight_quotes_in_text(text: str, quotes: list) -> str:
    """Wraps each quote (case-insensitive) in markdown bold within the text,
    so you can show judges exactly where evidence lives in the source doc."""
    highlighted = text
    for q in quotes:
        pattern = re.compile(re.escape(q), re.IGNORECASE)
        highlighted = pattern.sub(lambda m: f"**{m.group(0)}**", highlighted)
    return highlighted


def find_data_gaps(profile: str, opinions: dict) -> list:
    """Scans everything the AI produced for 'not enough information'
    moments and collects them — proof the system doesn't guess."""
    gaps = []
    pattern = re.compile(r"(not enough information[^.\n]*\.)", re.IGNORECASE)
    for match in pattern.findall(profile):
        gaps.append(f"Profile: {match.strip()}")
    for name, text in opinions.items():
        for match in pattern.findall(text):
            gaps.append(f"{name}: {match.strip()}")
    return gaps


def extract_field(report_text: str, field_name: str) -> str:
    """Pulls a single labeled line (e.g. 'FINAL RECOMMENDATION: Hire')
    out of a final report."""
    pattern = re.compile(rf"{field_name}[:\-]?\s*(.+)", re.IGNORECASE)
    match = pattern.search(report_text)
    return match.group(1).strip() if match else "N/A"


def extract_score(text: str):
    """Pulls the 'SCORE: X/10' line out of an agent's opinion."""
    match = re.search(r"SCORE:\s*(\d{1,2})", text)
    return int(match.group(1)) if match else None


def extract_revised_scores(debate_text: str, persona_names: list) -> dict:
    """Pulls each agent's post-debate score from the 'REVISED SCORES:' block."""
    marker = "REVISED SCORES:"
    idx = debate_text.find(marker)
    block = debate_text[idx + len(marker):] if idx != -1 else debate_text
    revised = {}
    for name in persona_names:
        match = re.search(rf"{re.escape(name)}\s*:\s*(\d{{1,2}})", block)
        revised[name] = int(match.group(1)) if match else None
    return revised


def confidence_to_value(text: str) -> int:
    """Maps a low/medium/high confidence string to a 0-100 meter value."""
    t = text.lower()
    if "high" in t:
        return 90
    if "medium" in t:
        return 60
    if "low" in t:
        return 30
    return 50


def parse_debate_turns(debate_text: str, persona_names: list) -> list:
    """Splits a debate transcript into (speaker, content) turns for
    rendering as an interactive chat-style exchange."""
    main_text = debate_text.split("REVISED SCORES:")[0]
    pattern = "|".join(re.escape(n) for n in persona_names)
    matches = list(re.finditer(rf"^({pattern}):", main_text, re.MULTILINE))
    turns = []
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(main_text)
        speaker = m.group(1)
        content = main_text[start:end].strip()
        if content:
            turns.append((speaker, content))
    return turns


REC_RANK = {"hire": 3, "borderline": 2, "no hire": 1}
CONF_RANK = {"high": 3, "medium": 2, "low": 1}


def leaderboard_rows(evaluations: dict) -> list:
    """Builds a ranked leaderboard from stored reports. Ranks by
    recommendation category then confidence — NOT by averaging scores,
    to stay consistent with the challenge's 'don't average' rule."""
    rows = []
    for label, res in evaluations.items():
        rec = extract_field(res["report"], "FINAL RECOMMENDATION")
        conf = extract_field(res["report"], "CONFIDENCE LEVEL")
        rec_key = next((k for k in REC_RANK if k in rec.lower()), None)
        conf_key = next((k for k in CONF_RANK if k in conf.lower()), None)
        rows.append({
            "Candidate": label, "Recommendation": rec, "Confidence": conf,
            "_rec_rank": REC_RANK.get(rec_key, 0), "_conf_rank": CONF_RANK.get(conf_key, 0),
        })
    rows.sort(key=lambda r: (r["_rec_rank"], r["_conf_rank"]), reverse=True)
    for r in rows:
        del r["_rec_rank"]
        del r["_conf_rank"]
    return rows
