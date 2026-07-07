"""
Canned, realistic board meeting used for the "sample board meeting" demo
path — lets the full premium UI be experienced without a configured
GOOGLE_API_KEY or waiting on live Gemini calls.
"""

from __future__ import annotations

from boardroom.models.discussion import (
    BoardroomDiscussion,
    BoardroomQuestion,
    DiscussionAssessment,
    DiscussionRound,
    DiscussionStatus,
    StopReason,
)
from boardroom.models.idea import EnrichedIdea
from boardroom.models.plan import BoardPlan
from boardroom.models.reports import (
    BoardRecommendation,
    Evidence,
    ExecutiveReport,
    ExecutiveVote,
    Recommendation,
    Risk,
    VoteStance,
)
from boardroom.models.roles import ExecutiveRole
from boardroom.service import BoardResult

_IDEA = EnrichedIdea(
    title="MedSync AI",
    description=(
        "A HIPAA-compliant AI assistant that helps hospital administrators reduce "
        "discharge delays by predicting bed availability 48 hours in advance."
    ),
    value_proposition="Reduce hospital discharge delays by 30% using predictive AI.",
    industry="HealthTech",
    target_market="Hospital administrators at US mid-size hospitals",
    stage="idea",
    ambiguities=[
        "Which EHR systems must be supported at launch?",
        "Is a pilot hospital already identified, or does one need to be recruited?",
    ],
)

_PLAN = BoardPlan(
    category="HealthTech SaaS",
    required_executives=[
        ExecutiveRole.CTO,
        ExecutiveRole.CFO,
        ExecutiveRole.CMO,
        ExecutiveRole.CPO,
        ExecutiveRole.LEGAL,
        ExecutiveRole.RISK,
    ],
    rationale=(
        "Data handling and regulatory exposure, technical feasibility, financial "
        "viability, and market positioning are all material to a clinical HealthTech idea."
    ),
)

_REPORTS = {
    ExecutiveRole.CTO: ExecutiveReport(
        executive_name=ExecutiveRole.CTO,
        summary="Technically feasible with a standard cloud stack; the AI component needs a short feasibility spike before committing to the full build.",
        findings=[
            "Bed-availability prediction is a well-understood time-series forecasting problem.",
            "No novel infrastructure is required to ship a v1.",
            "EHR integration is the single largest source of engineering uncertainty.",
        ],
        recommendations=[
            "Spike the prediction model against one hospital's historical data before committing to the full build.",
            "Scope v1 to a single EHR vendor (Epic or Cerner) rather than building a universal adapter.",
        ],
        risks=[
            Risk(description="EHR integration APIs vary widely by vendor and are poorly documented.", severity="HIGH"),
            Risk(description="Real-time bed-status data may not be reliably available from all hospital systems.", severity="MEDIUM"),
        ],
        confidence_score=0.78,
        supporting_evidence=[
            Evidence(claim="Most major EHR vendors expose a FHIR-compliant API.", source=None),
        ],
        open_questions=["Which EHR vendor will the pilot hospital use?"],
        next_actions=["Build a two-week technical spike against a FHIR sandbox environment."],
    ),
    ExecutiveRole.CFO: ExecutiveReport(
        executive_name=ExecutiveRole.CFO,
        summary="Strong unit economics are plausible if customer acquisition cost stays below $8K per hospital account, but the sales cycle length is a real burn-rate risk.",
        findings=[
            "SaaS pricing on a per-bed or per-facility basis is standard in this market.",
            "Hospital procurement cycles typically run 6-12 months, extending time-to-revenue.",
        ],
        recommendations=[
            "Raise a $2M seed round sized to fund an 18-month runway, not 12, given the sales cycle.",
            "Price per-facility rather than per-bed to simplify the pitch to procurement committees.",
        ],
        risks=[
            Risk(description="Long hospital sales cycles could exhaust seed funding before revenue materializes.", severity="HIGH"),
        ],
        confidence_score=0.7,
        next_actions=["Build a 18-month cash flow model under three CAC/sales-cycle scenarios."],
    ),
    ExecutiveRole.CMO: ExecutiveReport(
        executive_name=ExecutiveRole.CMO,
        summary="A credible niche entry point exists via discharge-planning departments, but broader hospital-network positioning will require case studies this idea doesn't have yet.",
        findings=[
            "Discharge delay costs are a well-documented pain point hospital administrators actively search for solutions to.",
            "No dominant incumbent owns this specific niche yet.",
        ],
        recommendations=[
            "Lead go-to-market with a single, well-documented pilot case study rather than broad outbound marketing.",
        ],
        risks=[
            Risk(description="Without a reference customer, hospital buyers are unlikely to engage.", severity="MEDIUM"),
        ],
        confidence_score=0.62,
        open_questions=["Is there a design partner hospital willing to be a named reference?"],
        next_actions=["Identify and approach three candidate pilot hospitals for a design-partner conversation."],
    ),
    ExecutiveRole.CPO: ExecutiveReport(
        executive_name=ExecutiveRole.CPO,
        summary="The core workflow — predicting and surfacing bed availability — is a real, urgent pain point, but v1 scope must resist adding scheduling or staffing features.",
        findings=[
            "The problem is specific enough to build a defensible v1 around.",
            "Administrators' core journey is checking bed status multiple times per shift — this is the moment to design for.",
        ],
        recommendations=[
            "Scope v1 to prediction + alerting only; defer any staffing or scheduling functionality to v2.",
        ],
        confidence_score=0.74,
        next_actions=["Map the discharge-planner's daily workflow with one hospital before finalizing the v1 feature set."],
    ),
    ExecutiveRole.LEGAL: ExecutiveReport(
        executive_name=ExecutiveRole.LEGAL,
        summary="HIPAA compliance is achievable but will materially extend the pre-launch timeline and requires a signed BAA with every hospital customer.",
        findings=[
            "Patient bed-status data used for prediction likely qualifies as protected health information.",
            "A Business Associate Agreement will be required with every hospital customer before go-live.",
        ],
        recommendations=[
            "Engage a healthcare compliance advisor before writing a single line of production code.",
        ],
        risks=[
            Risk(description="HIPAA audit trail and BAA requirements could delay launch by 3-6 months.", severity="HIGH"),
        ],
        confidence_score=0.68,
        open_questions=["Will the pilot hospital's legal team accept a standard BAA, or require custom terms?"],
        next_actions=["Retain a healthcare compliance advisor and draft a standard BAA template."],
    ),
    ExecutiveRole.RISK: ExecutiveReport(
        executive_name=ExecutiveRole.RISK,
        summary="The primary strategic risk is execution timing: the compliance and integration timeline could outlast the seed runway before any revenue lands.",
        findings=[
            "The combination of a long sales cycle, HIPAA compliance work, and EHR integration compounds time-to-revenue risk.",
        ],
        recommendations=[
            "Treat the first pilot hospital relationship as the single most important near-term milestone.",
        ],
        risks=[
            Risk(description="Compounding delays across compliance, integration, and sales could exhaust runway before product-market fit is proven.", severity="CRITICAL"),
        ],
        confidence_score=0.65,
        next_actions=["Build a single integrated timeline across compliance, engineering, and sales to identify the true critical path."],
    ),
}

_RECOMMENDATION = BoardRecommendation(
    executive_summary=(
        "MedSync AI addresses a real, underserved pain point with a technically achievable v1. "
        "The board sees strong problem-solution fit but significant compounding risk across "
        "regulatory compliance, EHR integration, and hospital sales cycles. A narrow pilot with "
        "one design-partner hospital is the right next step before committing further capital."
    ),
    board_vote=[
        ExecutiveVote(
            executive=ExecutiveRole.CTO,
            stance=VoteStance.SUPPORT,
            rationale="High confidence the core prediction problem is technically feasible with a standard stack.",
        ),
        ExecutiveVote(
            executive=ExecutiveRole.CFO,
            stance=VoteStance.CAUTION,
            rationale="Flagged hospital sales cycles as a real risk to seed runway.",
        ),
        ExecutiveVote(
            executive=ExecutiveRole.CMO,
            stance=VoteStance.CAUTION,
            rationale="Sees a credible niche entry but no reference customer yet to anchor go-to-market.",
        ),
        ExecutiveVote(
            executive=ExecutiveRole.CPO,
            stance=VoteStance.SUPPORT,
            rationale="Core workflow is specific and defensible if v1 scope is held to prediction and alerting.",
        ),
        ExecutiveVote(
            executive=ExecutiveRole.LEGAL,
            stance=VoteStance.CAUTION,
            rationale="HIPAA and BAA requirements are achievable but will materially extend the timeline.",
        ),
        ExecutiveVote(
            executive=ExecutiveRole.RISK,
            stance=VoteStance.CAUTION,
            rationale="Compliance, integration, and sales-cycle delays compound into a real runway risk.",
        ),
    ],
    key_risks=[
        Risk(
            description="Compounding delays across compliance, integration, and sales could exhaust runway before product-market fit is proven.",
            severity="CRITICAL",
        ),
        Risk(
            description="EHR integration APIs vary widely by vendor and are poorly documented.",
            severity="HIGH",
        ),
        Risk(
            description="HIPAA audit trail and BAA requirements could delay launch by 3-6 months.",
            severity="HIGH",
        ),
    ],
    critical_assumptions=[
        "Assumes a pilot hospital can be recruited within the current fundraising timeline.",
        "Assumes the pilot hospital's legal team will accept a standard BAA rather than custom terms.",
    ],
    recommendation=Recommendation(
        verdict="PILOT",
        rationale=(
            "Technical and product feasibility are strong enough to justify a narrow pilot, but "
            "compounding compliance, integration, and sales-cycle risk mean the board should not "
            "commit further capital until a design-partner hospital relationship is secured."
        ),
        conditions=[
            "Signed letter of intent from one pilot hospital before the seed round closes.",
            "Healthcare compliance advisor retained before any patient data is touched in code.",
        ],
    ),
    confidence=0.71,
    action_plan=[
        "Approach three candidate pilot hospitals for a design-partner conversation.",
        "Run a two-week technical spike against a FHIR sandbox environment.",
        "Retain a healthcare compliance advisor.",
    ],
)


_DISCUSSION = BoardroomDiscussion(
    rounds=[
        DiscussionRound(
            round_number=1,
            assessment=DiscussionAssessment(
                status=DiscussionStatus.QUESTIONS_RAISED,
                rationale=(
                    "CTO's summary calls the build technically simple, but CFO's cost estimate "
                    "implies significant engineering complexity — these can't both be true as stated."
                ),
                questions=[
                    BoardroomQuestion(
                        target=ExecutiveRole.CTO,
                        contradiction=(
                            "CTO's report calls the MVP technically simple; CFO's cost estimate "
                            "implies months of complex engineering work."
                        ),
                        question=(
                            "Revise your architecture assessment accounting for the CFO's cost "
                            "estimate — is 'simple' still accurate, or does it need qualification?"
                        ),
                        also_notify=[ExecutiveRole.CFO],
                    ),
                ],
            ),
            revised_executives=[ExecutiveRole.CTO, ExecutiveRole.CFO],
        ),
        DiscussionRound(
            round_number=2,
            assessment=DiscussionAssessment(
                status=DiscussionStatus.CONSENSUS,
                rationale=(
                    "CTO's revised report now scopes 'simple' to v1 prediction and alerting only, "
                    "excluding EHR integration — which matches the complexity CFO's estimate assumed."
                ),
            ),
        ),
    ],
    stopped_reason=StopReason.CONSENSUS,
)


def build_demo_result() -> BoardResult:
    return BoardResult(
        idea=_IDEA,
        plan=_PLAN,
        reports=_REPORTS,
        discussion=_DISCUSSION,
        recommendation=_RECOMMENDATION,
    )
