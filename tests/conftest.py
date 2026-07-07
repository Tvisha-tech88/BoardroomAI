"""Shared fixtures for all test modules."""

import pytest

from boardroom.models.idea import EnrichedIdea, IdeaSubmission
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


@pytest.fixture
def sample_idea() -> IdeaSubmission:
    return IdeaSubmission(
        title="MedSync AI",
        description=(
            "A HIPAA-compliant AI assistant that helps hospital administrators "
            "reduce discharge delays by predicting bed availability 48 hours in advance."
        ),
        industry="HealthTech",
        target_market="Hospital administrators at US mid-size hospitals",
        stage="idea",
    )


@pytest.fixture
def sample_enriched_idea() -> EnrichedIdea:
    return EnrichedIdea(
        title="MedSync AI",
        description=(
            "A HIPAA-compliant AI assistant that helps hospital administrators "
            "reduce discharge delays by predicting bed availability 48 hours in advance."
        ),
        value_proposition="Reduce hospital discharge delays by 30% using predictive AI.",
        industry="HealthTech",
        target_market="Hospital administrators at US mid-size hospitals",
        stage="idea",
        ambiguities=["Data source for bed prediction?", "Integration with existing EHR systems?"],
    )


@pytest.fixture
def sample_executive_report() -> ExecutiveReport:
    return ExecutiveReport(
        executive_name=ExecutiveRole.CTO,
        summary="Technically feasible, but HIPAA compliance is a real six-month wall to clear.",
        findings=[
            "ML prediction models for bed availability are mature and well-understood.",
            "Cloud infrastructure for this workload is commodity, not a differentiator.",
        ],
        recommendations=[
            "Validate EHR API access with one pilot hospital before building.",
        ],
        risks=[
            Risk(
                description="HIPAA audit trail requirements add significant engineering overhead.",
                severity=RiskSeverity.MEDIUM,
            ),
        ],
        confidence_score=0.75,
        supporting_evidence=[
            Evidence(claim="Most major EHR vendors expose a FHIR-compliant API.", source=None),
        ],
        open_questions=["Which EHR systems must we support at launch?"],
        next_actions=["Schedule a technical call with Epic and Cerner integration teams."],
    )


@pytest.fixture
def sample_board_recommendation() -> BoardRecommendation:
    return BoardRecommendation(
        executive_summary=(
            "MedSync AI addresses a real pain point with an emerging technical capability. "
            "The board sees strong market need but significant regulatory and integration risk. "
            "A narrow pilot with one hospital is the right next step."
        ),
        board_vote=[
            ExecutiveVote(
                executive=ExecutiveRole.CTO,
                stance=VoteStance.SUPPORT,
                rationale="High confidence the technical approach is feasible with a standard stack.",
            ),
            ExecutiveVote(
                executive=ExecutiveRole.CFO,
                stance=VoteStance.CAUTION,
                rationale="Flagged the hospital sales cycle as a real burn-rate risk.",
            ),
        ],
        key_risks=[
            Risk(
                description="HIPAA compliance timeline could delay launch by 12+ months.",
                severity=RiskSeverity.HIGH,
            ),
        ],
        critical_assumptions=[
            "Assumes a pilot hospital can be recruited within the current fundraising timeline.",
        ],
        recommendation=Recommendation(
            verdict=BoardVerdict.PILOT,
            rationale=(
                "Strong problem-solution fit and technical feasibility, but regulatory and "
                "sales-cycle risk mean a narrow pilot should precede further capital commitment."
            ),
            conditions=["Signed LOI from one pilot hospital before building"],
        ),
        confidence=0.7,
        action_plan=["Recruit a healthcare compliance advisor", "Map EHR API landscape"],
    )
