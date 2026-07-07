"""
Tests for prompt/schema consistency.

These exist specifically to catch the kind of drift that happened once
already: ExecutiveReport's fields changed and _executive_output_block() kept
advertising the old schema, silently making every executive prompt invalid.
"""

from boardroom.config.prompts import CEO_PROMPT, CTO_PROMPT, _executive_output_block
from boardroom.models.reports import BoardRecommendation, ExecutiveReport
from boardroom.models.roles import ExecutiveRole

MODEL_AUTHORED_FIELDS = {
    "executive_name",
    "summary",
    "findings",
    "recommendations",
    "risks",
    "confidence_score",
    "supporting_evidence",
    "open_questions",
    "next_actions",
}
SYSTEM_ONLY_FIELDS = {"tool_usage", "execution_time", "timestamp"}


def test_output_block_advertises_every_model_authored_field():
    block = _executive_output_block(ExecutiveRole.CTO)
    for field in MODEL_AUTHORED_FIELDS:
        assert f'"{field}"' in block


def test_output_block_never_advertises_system_only_fields():
    """The model must never be asked to *produce* these as a schema key —
    they're attached by the executing agent after the call completes. The
    prompt is allowed to mention them by name in a "don't include X"
    instruction; it must not appear as `"field": ...` in the JSON schema."""
    block = _executive_output_block(ExecutiveRole.CTO)
    for field in SYSTEM_ONLY_FIELDS:
        assert f'"{field}":' not in block


def test_cto_prompt_covers_every_required_evaluation_dimension():
    dimensions = [
        "architecture",
        "scalability",
        "AI feasibility",
        "stack",
        "infrastructure",
        "engineering effort",
        "timeline",
        "technical risks",
    ]
    lowered = CTO_PROMPT.lower()
    for dimension in dimensions:
        assert dimension.lower() in lowered


def test_cto_prompt_excludes_marketing_and_finance():
    lowered = CTO_PROMPT.lower()
    assert "not the cfo" in lowered
    assert "not the cmo" in lowered
    assert "never assess cost" in lowered
    assert "never assess marketing" in lowered


def test_cto_sample_response_parses_into_executive_report():
    """A realistic response following CTO_PROMPT's schema block must parse
    cleanly — this is the contract the real Gemini call has to satisfy."""
    sample = {
        "executive_name": "CTO",
        "summary": (
            "Feasible with a standard cloud stack; the AI component needs a "
            "short feasibility spike before committing to the full build."
        ),
        "findings": [
            "Bed-availability prediction is a well-understood time-series problem.",
            "No novel infrastructure is required to ship v1.",
        ],
        "recommendations": [
            "Spike the prediction model against one hospital's historical data first.",
        ],
        "risks": [
            {"description": "EHR integration APIs vary widely by vendor.", "severity": "HIGH"},
        ],
        "confidence_score": 0.7,
        "supporting_evidence": [
            {"claim": "Most major EHR vendors expose a FHIR API.", "source": None},
        ],
        "open_questions": ["Which EHR vendor will the pilot hospital use?"],
        "next_actions": ["Build a two-week technical spike against a FHIR sandbox."],
    }
    report = ExecutiveReport.model_validate(sample)
    assert report.executive_name == ExecutiveRole.CTO
    assert report.risks[0].severity.value == "HIGH"


def test_ceo_prompt_states_no_tools_no_research():
    lowered = CEO_PROMPT.lower()
    assert "no research" in lowered
    assert "no tools" in lowered


def test_ceo_prompt_covers_every_output_field():
    """Since the CEO uses output_schema (native structured output, not a
    hand-written JSON block like the executives), there's no schema block to
    check field names against — so instead confirm the prompt at least
    explains every field BoardRecommendation actually requires."""
    fields = [
        "executive_summary",
        "board_vote",
        "key_risks",
        "critical_assumptions",
        "recommendation",
        "confidence",
        "action_plan",
    ]
    lowered = CEO_PROMPT.lower()
    for field in fields:
        assert field in lowered


def test_ceo_prompt_covers_every_responsibility():
    responsibilities = [
        "identify agreements",
        "identify contradictions",
        "detect missing information",
        "prioritize recommendations",
        "produce the final board decision",
    ]
    lowered = CEO_PROMPT.lower()
    for responsibility in responsibilities:
        assert responsibility in lowered


def test_ceo_sample_response_parses_into_board_recommendation():
    """A realistic response following CEO_PROMPT's reasoning must parse
    cleanly into BoardRecommendation — the contract the real Gemini call
    (via output_schema) has to satisfy."""
    sample = {
        "executive_summary": (
            "Strong technical feasibility meets real financial risk: the board recommends "
            "a narrow pilot rather than a full commitment."
        ),
        "board_vote": [
            {
                "executive": "CTO",
                "stance": "SUPPORT",
                "rationale": "High confidence in a standard cloud stack.",
            },
            {
                "executive": "CFO",
                "stance": "CAUTION",
                "rationale": "Flagged hospital sales cycles as a burn-rate risk.",
            },
        ],
        "key_risks": [
            {"description": "Sales cycle length could exhaust seed runway.", "severity": "HIGH"},
        ],
        "critical_assumptions": [
            "Assumes a pilot hospital can be recruited within the fundraising timeline.",
        ],
        "recommendation": {
            "verdict": "PILOT",
            "rationale": (
                "Technical feasibility is strong, but financial risk from the sales cycle "
                "means a narrow pilot should precede further capital commitment."
            ),
            "conditions": ["Signed LOI from one pilot hospital before further build."],
        },
        "confidence": 0.72,
        "action_plan": ["Recruit a pilot hospital.", "Retain a compliance advisor."],
    }
    rec = BoardRecommendation.model_validate(sample)
    assert rec.recommendation.verdict.value == "PILOT"
    assert rec.vote_tally[rec.board_vote[0].stance] >= 1
