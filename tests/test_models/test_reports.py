"""Tests for data models — no LLM calls, pure Pydantic validation."""

import json
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from boardroom.models.reports import (
    BoardRecommendation,
    BoardVerdict,
    Evidence,
    ExecutiveReport,
    ExecutiveVote,
    Recommendation,
    Risk,
    RiskSeverity,
    VoteStance,
)
from boardroom.models.roles import ExecutiveRole

VALID_REPORT_KWARGS = dict(
    executive_name=ExecutiveRole.CFO,
    summary="Strong unit economics if CAC stays below $500 per hospital account.",
    findings=["Recurring revenue model with low marginal cost per user."],
    recommendations=["Raise $2M seed to fund a 12-month pilot programme."],
    confidence_score=0.8,
    next_actions=["Model 12-month burn under three CAC scenarios."],
)

VALID_RECOMMENDATION_KWARGS = dict(
    executive_summary="A sufficiently long board-level synthesis for validation purposes here.",
    board_vote=[
        ExecutiveVote(executive=ExecutiveRole.CTO, stance=VoteStance.SUPPORT, rationale="Feasible."),
        ExecutiveVote(executive=ExecutiveRole.CFO, stance=VoteStance.OPPOSE, rationale="Runway risk."),
    ],
    key_risks=[Risk(description="A key risk.", severity=RiskSeverity.HIGH)],
    critical_assumptions=["Assumes a pilot hospital can be recruited in time."],
    recommendation=Recommendation(
        verdict=BoardVerdict.PILOT,
        rationale="A sufficiently long rationale grounded in the reports above, for validation.",
    ),
    confidence=0.7,
    action_plan=["Do the most important thing first."],
)


def test_executive_report_valid(sample_executive_report):
    assert sample_executive_report.executive_name == ExecutiveRole.CTO
    assert sample_executive_report.confidence_score == 0.75
    assert sample_executive_report.risks[0].severity == RiskSeverity.MEDIUM
    assert sample_executive_report.timestamp.tzinfo is not None


def test_executive_report_confidence_score_bounds():
    with pytest.raises(ValidationError):
        ExecutiveReport(**{**VALID_REPORT_KWARGS, "confidence_score": 1.5})


@pytest.mark.parametrize("field", ["findings", "recommendations", "next_actions"])
def test_executive_report_requires_at_least_one_item(field):
    with pytest.raises(ValidationError):
        ExecutiveReport(**{**VALID_REPORT_KWARGS, field: []})


def test_executive_report_summary_too_short_rejected():
    with pytest.raises(ValidationError):
        ExecutiveReport(**{**VALID_REPORT_KWARGS, "summary": "too short"})


def test_executive_report_naive_timestamp_rejected():
    with pytest.raises(ValidationError):
        ExecutiveReport(**{**VALID_REPORT_KWARGS, "timestamp": datetime(2026, 1, 1)})


def test_executive_report_is_frozen(sample_executive_report):
    with pytest.raises(ValidationError):
        sample_executive_report.confidence_score = 0.1  # type: ignore[misc]


def test_executive_report_system_fields_default_without_llm_input():
    """tool_usage/execution_time/timestamp aren't requested from the model —
    confirm the schema still validates when they're simply absent, so raw
    LLM JSON (which won't include them) parses immediately."""
    report = ExecutiveReport(**VALID_REPORT_KWARGS)
    assert report.tool_usage == []
    assert report.execution_time == 0.0
    assert report.timestamp.tzinfo is not None


def test_risk_requires_severity():
    with pytest.raises(ValidationError):
        Risk(description="Some risk")  # type: ignore[call-arg]


def test_evidence_source_optional():
    evidence = Evidence(claim="Hospitals are actively seeking discharge tools.")
    assert evidence.source is None


def test_executive_report_roundtrips_json(sample_executive_report):
    raw = sample_executive_report.model_dump_json()
    restored = ExecutiveReport.model_validate_json(raw)
    assert restored == sample_executive_report


def test_board_recommendation_roundtrips_json(sample_board_recommendation):
    raw = sample_board_recommendation.model_dump_json()
    restored = BoardRecommendation.model_validate_json(raw)
    assert restored == sample_board_recommendation


def test_board_recommendation_vote_tally_derived(sample_board_recommendation):
    tally = sample_board_recommendation.vote_tally
    assert tally[VoteStance.SUPPORT] == 1
    assert tally[VoteStance.CAUTION] == 1
    assert tally[VoteStance.OPPOSE] == 0


def test_board_recommendation_requires_at_least_one_vote():
    with pytest.raises(ValidationError):
        BoardRecommendation(**{**VALID_RECOMMENDATION_KWARGS, "board_vote": []})


def test_board_recommendation_confidence_bounds():
    with pytest.raises(ValidationError):
        BoardRecommendation(**{**VALID_RECOMMENDATION_KWARGS, "confidence": 1.5})


def test_board_recommendation_is_frozen(sample_board_recommendation):
    with pytest.raises(ValidationError):
        sample_board_recommendation.confidence = 0.1  # type: ignore[misc]


def test_board_recommendation_has_no_critical_opportunity_field():
    """Deliberate omission (see BoardRecommendation's docstring) — confirm
    it doesn't quietly reappear."""
    assert "critical_opportunity" not in BoardRecommendation.model_fields


def test_recommendation_rationale_too_short_rejected():
    with pytest.raises(ValidationError):
        Recommendation(verdict=BoardVerdict.FUND, rationale="too short")


def test_board_recommendation_parse_from_llm_output():
    """Simulate what the CEO's output_schema-validated JSON looks like once
    ADK hands it back — this is the contract the real Gemini call has to
    satisfy."""
    llm_output = json.dumps(
        {
            "executive_summary": "A sufficiently long board-level synthesis for this test case.",
            "board_vote": [
                {"executive": "CTO", "stance": "SUPPORT", "rationale": "Feasible with commodity stack."},
            ],
            "key_risks": [{"description": "Sales cycle risk.", "severity": "HIGH"}],
            "critical_assumptions": ["Assumes a pilot hospital signs within one quarter."],
            "recommendation": {
                "verdict": "PILOT",
                "rationale": "Sufficiently long rationale grounded in the executive reports above.",
                "conditions": ["Signed LOI before further build."],
            },
            "confidence": 0.65,
            "action_plan": ["Recruit a pilot hospital."],
        }
    )
    rec = BoardRecommendation.model_validate_json(llm_output)
    assert rec.recommendation.verdict == BoardVerdict.PILOT
    assert rec.vote_tally[VoteStance.SUPPORT] == 1


def test_executive_report_parse_from_llm_output():
    """Simulate what BaseExecutiveAgent._parse_output() does with raw LLM
    JSON — only the model-authored fields are present; system-attached
    fields (tool_usage/execution_time/timestamp) are absent, as they would
    be from a real LLM response."""
    llm_output = json.dumps(
        {
            "executive_name": "CFO",
            "summary": "Strong unit economics if CAC stays below $500 per account.",
            "findings": ["Recurring revenue model", "Low marginal cost per user"],
            "recommendations": ["Raise $2M seed to fund 12-month pilot programme."],
            "risks": [{"description": "Long hospital sales cycles", "severity": "HIGH"}],
            "confidence_score": 0.8,
            "supporting_evidence": [],
            "open_questions": ["What is the target payback period?"],
            "next_actions": ["Build a 12-month cash flow model."],
        }
    )
    report = ExecutiveReport.model_validate_json(llm_output)
    assert report.executive_name == ExecutiveRole.CFO
    assert report.risks[0].severity == RiskSeverity.HIGH
    assert report.timestamp.tzinfo == UTC or report.timestamp.tzinfo is not None
