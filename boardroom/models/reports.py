from datetime import UTC, datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from boardroom.models.roles import ExecutiveRole


# Kept for backward compatibility: boardroom.utils.formatting and
# frontend/components/executive_card.py still import this and render on
# report.verdict. ExecutiveReport no longer has a `verdict` field (see below)
# — those two call sites are now stale and will need updating separately;
# this enum stays defined so importing them doesn't raise ImportError.
class Verdict(str, Enum):
    PROCEED = "PROCEED"
    CAUTION = "CAUTION"
    REJECT = "REJECT"


class BoardVerdict(str, Enum):
    FUND = "FUND"
    PILOT = "PILOT"
    REWORK = "REWORK"
    REJECT = "REJECT"


class RiskSeverity(str, Enum):
    """Standard 4-point risk-matrix severity. Kept independent of BoardVerdict:
    a CRITICAL risk and an eventual PILOT verdict aren't contradictory — the
    CEO can accept a severe risk if a mitigation condition is attached."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class Risk(BaseModel):
    """One identified risk. Modelled as its own type instead of a bare
    string because severity is the one dimension every risk in this domain
    needs — a risk register without severity isn't actionable. See the
    extensibility notes on ExecutiveReport for how this can grow further
    (e.g. a `likelihood` field) without touching anything else."""

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    description: str = Field(..., min_length=1, max_length=500)
    severity: RiskSeverity


class Evidence(BaseModel):
    """One piece of supporting evidence behind a finding or recommendation.
    `source` is None when the claim is drawn from the model's own knowledge
    rather than a tool call — compare against tool_usage on ExecutiveReport,
    which records the tool calls this evidence may have come from."""

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    claim: str = Field(..., min_length=1, max_length=500)
    source: str | None = Field(
        default=None,
        max_length=500,
        description=(
            "URL or citation if this evidence came from a tool call; "
            "None if drawn from the model's own knowledge."
        ),
    )


class ToolInvocation(BaseModel):
    """A record of one tool call made while producing a report. Exists so a
    report is fully self-describing — a reviewer (or the CEO synthesis step)
    can tell whether a claim was looked up or inferred, without needing the
    raw ADK event trace."""

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    tool_name: str = Field(..., min_length=1, max_length=100)
    input_summary: str = Field(..., min_length=1, max_length=500)
    succeeded: bool = True
    output_summary: str | None = Field(default=None, max_length=500)


class ExecutiveReport(BaseModel):
    """
    The single reusable report structure every executive — CTO, CFO, CMO,
    CPO, Legal, Risk — returns, regardless of domain. Only the *content* of
    summary/findings/recommendations/etc. differs by role; the shape never
    does, which is what lets BaseExecutiveAgent, the CEO synthesis step, and
    the frontend all handle any executive identically.

    Field provenance — not every field is authored by the model:

      Model-authored (must appear in the LLM's JSON response):
        executive_name, summary, findings, recommendations, risks,
        confidence_score, supporting_evidence, open_questions, next_actions

      System-attached (deliberately NOT requested from the model — each has
      a default so the schema validates immediately after parsing raw LLM
      output, and BaseExecutiveAgent overwrites them post-parse via
      report.model_copy(update={...}) with the real measured values):
        tool_usage, execution_time, timestamp

    Asking an LLM to self-report its own wall-clock latency or produce an
    exact timestamp is unreliable — that's execution telemetry the calling
    system already knows precisely, not something to infer from the model's
    output. Separating "what the model decided" from "what the system
    observed" also means the model-authored fields can be validated the
    moment raw JSON comes back, before the system-attached fields are even
    known.

    Extensibility — this schema is designed to be added to, not rewritten:
      - Every list field has a per-item type (str, or a small model like
        Risk/Evidence/ToolInvocation) rather than one big free-text blob, so
        a new dimension (e.g. Risk.likelihood, Evidence.source_type) can be
        added to a sub-model later without touching ExecutiveReport itself
        or any other field.
      - executive_name reuses the existing ExecutiveRole enum rather than a
        bare string, so adding a 7th board seat is a one-place enum change
        that automatically flows through validation here.
      - confidence_score is a normalised 0.0-1.0 float rather than a 1-10
        int tied to this domain's current scoring convention, so it composes
        cleanly if a future aggregation step (e.g. weighting reports by
        confidence) is added.
      - All sub-models are frozen, so a new field can only ever be added
        with a default (to not break already-produced reports) — this
        schema can never be extended in a way that silently invalidates
        historical data.
    """

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    executive_name: ExecutiveRole = Field(
        ..., description="Which board seat produced this report."
    )
    summary: str = Field(
        ...,
        min_length=20,
        max_length=600,
        description="A short, decision-oriented synthesis of this executive's take.",
    )
    findings: list[str] = Field(
        ...,
        min_length=1,
        max_length=10,
        description="Neutral, domain-specific observations backing the summary.",
    )
    recommendations: list[str] = Field(
        ...,
        min_length=1,
        max_length=10,
        description="Actionable guidance for the founder/CEO.",
    )
    risks: list[Risk] = Field(
        default_factory=list,
        max_length=10,
        description="Identified risks in this executive's domain, each with a severity.",
    )
    confidence_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description=(
            "This executive's own confidence in the accuracy/completeness of this "
            "analysis — not a rating of the idea itself."
        ),
    )
    supporting_evidence: list[Evidence] = Field(
        default_factory=list,
        max_length=10,
        description="Claims backed by a citation or tool result, where applicable.",
    )
    open_questions: list[str] = Field(
        default_factory=list,
        max_length=10,
        description="Unresolved questions this executive wants surfaced to the CEO.",
    )
    next_actions: list[str] = Field(
        ...,
        min_length=1,
        max_length=10,
        description="Concrete, assignable next steps in this executive's domain.",
    )
    tool_usage: list[ToolInvocation] = Field(
        default_factory=list,
        max_length=20,
        description="System-populated record of tool calls made while producing this report.",
    )
    execution_time: float = Field(
        default=0.0,
        ge=0.0,
        description="System-populated wall-clock seconds for the agent turn.",
    )
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        description="System-populated UTC timestamp when the report was finalized.",
    )

    @field_validator("timestamp")
    @classmethod
    def _require_timezone_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("timestamp must be timezone-aware")
        return value


class BoardroomContext(BaseModel):
    """Passed to the CEO agent — contains all executive reports."""

    idea: "EnrichedIdea"  # type: ignore[name-defined]  # forward ref resolved at runtime
    reports: dict[str, ExecutiveReport] = Field(
        description="Keyed by role: 'CTO', 'CFO', 'CMO', 'CPO', 'Legal', 'Risk'"
    )


class VoteStance(str, Enum):
    """An executive's inferred position on whether the board should proceed.

    ExecutiveReport deliberately has no categorical verdict field (only a
    confidence_score in its own analysis) — executives don't vote directly.
    The CEO is the one place a stance gets assigned, inferred from a report's
    findings/risks/recommendations, and it must come with a rationale (see
    ExecutiveVote) rather than being asserted bare."""

    SUPPORT = "SUPPORT"
    CAUTION = "CAUTION"
    OPPOSE = "OPPOSE"


class ExecutiveVote(BaseModel):
    """The CEO's read of one executive's stance. One of these per executive
    who actually reported in — not every board seat is convened for every
    idea (see BoardPlan.required_executives), so this list's length varies."""

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    executive: ExecutiveRole
    stance: VoteStance
    rationale: str = Field(
        ..., min_length=1, max_length=300, description="Why the CEO read this report this way."
    )


class Recommendation(BaseModel):
    """The board's decision, grouped as one object rather than flat
    top-level fields — the CEO's mandate is to produce ONE decisive verdict,
    not a diffuse set of opinions, and the schema should say so."""

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    verdict: BoardVerdict
    rationale: str = Field(..., min_length=20, max_length=800)
    conditions: list[str] = Field(
        default_factory=list,
        max_length=10,
        description="Conditions that must be met before proceeding, if any.",
    )


class BoardRecommendation(BaseModel):
    """
    The CEO's final synthesis of every executive report into one board
    decision. Every field maps to one of the CEO's five responsibilities:

      1. Identify agreements / 2. Identify contradictions
         -> board_vote. Consensus and dissent aren't separate list fields
         here (an earlier version of this schema had consensus_points /
         dissent_points) — a per-executive stance with a rationale shows
         both at once: if every stance is SUPPORT, that's consensus; a split
         is the contradiction, made explicit rather than left to prose.
      3. Detect missing information
         -> critical_assumptions. Not "open questions" again (executives
         already have open_questions, and EnrichedIdea already has
         ambiguities) — an assumption is something the recommendation
         *depends on* being true that hasn't been verified; naming it is
         what makes a gap actionable at the board level.
      4. Prioritize recommendations
         -> action_plan. Ordered, most important/urgent first — the CEO's
         job is to rank, not to concatenate every executive's next_actions.
      5. Produce the final board decision
         -> recommendation (the verdict itself) + confidence.

    key_risks reuses Risk (the same type ExecutiveReport.risks uses) rather
    than inventing a second risk shape — these are the risks the CEO judges
    most important at the board level, not a copy of every executive's risk
    list.

    confidence is a 0.0-1.0 float, matching ExecutiveReport.confidence_score,
    not the 1-10 int an earlier version of this schema used — one confidence
    convention across every agent in the system, executive or CEO.

    There is deliberately no "critical_opportunity" field (an earlier version
    had one): if the recommendation is FUND or PILOT, the opportunity is
    already implied by the verdict's rationale; a separate upside callout
    isn't one of the CEO's five responsibilities above.
    """

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    executive_summary: str = Field(
        ...,
        min_length=40,
        max_length=900,
        description="A board-level synthesis — not a restatement of each executive's summary.",
    )
    board_vote: list[ExecutiveVote] = Field(..., min_length=1, max_length=10)
    key_risks: list[Risk] = Field(..., min_length=1, max_length=10)
    critical_assumptions: list[str] = Field(
        ...,
        min_length=1,
        max_length=10,
        description="What the recommendation depends on being true but hasn't been verified.",
    )
    recommendation: Recommendation
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="The CEO's own confidence in this synthesis, not an average of executive scores.",
    )
    action_plan: list[str] = Field(
        ...,
        min_length=1,
        max_length=10,
        description="Concrete next steps, ordered most important/urgent first.",
    )

    @property
    def vote_tally(self) -> dict[VoteStance, int]:
        """Derived from board_vote, not stored — so it can never drift out
        of sync with the votes it's summarizing."""
        tally = dict.fromkeys(VoteStance, 0)
        for vote in self.board_vote:
            tally[vote.stance] += 1
        return tally
