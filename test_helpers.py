"""
Unit tests for the pure logic in helpers.py.
Run with: pytest
"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from helpers import (
    normalize, extract_quotes, locate_quote, find_data_gaps,
    extract_field, extract_score, extract_revised_scores,
    confidence_to_value, parse_debate_turns, leaderboard_rows,
    highlight_quotes_in_text,
)


def test_normalize_collapses_whitespace():
    assert normalize("Hello   \n World") == "hello world"


def test_extract_quotes_finds_quoted_text():
    text = 'He said "I led the project" and also "shipped it on time".'
    quotes = extract_quotes(text)
    assert "I led the project" in quotes
    assert "shipped it on time" in quotes


def test_locate_quote_finds_resume_page():
    resume_pages = ["I led the migration project in 2023."]
    transcript_pages = ["We talked about teamwork."]
    result = locate_quote("led the migration project", resume_pages, transcript_pages)
    assert result == "Resume, page 1"


def test_locate_quote_not_found():
    result = locate_quote("nonexistent phrase", ["some resume text"], ["some transcript text"])
    assert "Not found" in result


def test_find_data_gaps_detects_flag():
    profile = "Not enough information to assess leadership experience."
    opinions = {"Technical Agent": "Not enough information to assess depth in Rust."}
    gaps = find_data_gaps(profile, opinions)
    assert len(gaps) == 2


def test_extract_field_pulls_value():
    report = "FINAL RECOMMENDATION: Hire\nCONFIDENCE LEVEL: High, strong evidence"
    assert extract_field(report, "FINAL RECOMMENDATION") == "Hire"
    assert "High" in extract_field(report, "CONFIDENCE LEVEL")


def test_extract_score_parses_number():
    assert extract_score("Great candidate. SCORE: 8/10") == 8


def test_extract_score_missing_returns_none():
    assert extract_score("No score here") is None


def test_extract_revised_scores():
    debate = "Some dialogue...\nREVISED SCORES:\nTechnical Agent: 7/10\nSkeptic Agent: 5/10"
    result = extract_revised_scores(debate, ["Technical Agent", "Skeptic Agent", "HR / Culture Agent"])
    assert result["Technical Agent"] == 7
    assert result["Skeptic Agent"] == 5
    assert result["HR / Culture Agent"] is None


def test_confidence_to_value():
    assert confidence_to_value("High confidence") == 90
    assert confidence_to_value("medium") == 60
    assert confidence_to_value("low") == 30


def test_parse_debate_turns():
    debate = "Technical Agent: I think X.\nSkeptic Agent: I disagree.\nREVISED SCORES:\nTechnical Agent: 7/10"
    turns = parse_debate_turns(debate, ["Technical Agent", "Skeptic Agent"])
    assert turns[0][0] == "Technical Agent"
    assert "I think X." in turns[0][1]
    assert turns[1][0] == "Skeptic Agent"


def test_leaderboard_rows_orders_by_recommendation():
    evaluations = {
        "Candidate A": {"report": "FINAL RECOMMENDATION: Hire\nCONFIDENCE LEVEL: High"},
        "Candidate B": {"report": "FINAL RECOMMENDATION: No Hire\nCONFIDENCE LEVEL: Medium"},
    }
    rows = leaderboard_rows(evaluations)
    assert rows[0]["Candidate"] == "Candidate A"


def test_highlight_quotes_wraps_in_bold():
    text = "She led the migration project successfully."
    result = highlight_quotes_in_text(text, ["led the migration project"])
    assert "**led the migration project**" in result
