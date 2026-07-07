"""Tests for the boardroom discussion loop's data models."""

import pytest
from pydantic import ValidationError

from boardroom.models.discussion import (
    BoardroomDiscussion,
    BoardroomQuestion,
    DiscussionAssessment,
    DiscussionRound,
    DiscussionStatus,
    StopReason,
)
from boardroom.models.roles import ExecutiveRole


def _question() -> BoardroomQuestion:
    return BoardroomQuestion(
        target=ExecutiveRole.CTO,
        contradiction="CTO says simple; CFO's cost estimate implies otherwise.",
        question="Revise your architecture assessment.",
        also_notify=[ExecutiveRole.CFO],
    )


def test_consensus_assessment_requires_no_questions():
    assessment = DiscussionAssessment(status=DiscussionStatus.CONSENSUS, rationale="Reports agree.")
    assert assessment.questions == []


def test_questions_raised_without_questions_rejected():
    with pytest.raises(ValidationError):
        DiscussionAssessment(status=DiscussionStatus.QUESTIONS_RAISED, rationale="x", questions=[])


def test_consensus_with_questions_rejected():
    with pytest.raises(ValidationError):
        DiscussionAssessment(
            status=DiscussionStatus.CONSENSUS, rationale="x", questions=[_question()]
        )


def test_questions_raised_with_questions_valid():
    assessment = DiscussionAssessment(
        status=DiscussionStatus.QUESTIONS_RAISED, rationale="A real contradiction.", questions=[_question()]
    )
    assert assessment.questions[0].target == ExecutiveRole.CTO
    assert assessment.questions[0].also_notify == [ExecutiveRole.CFO]


def test_boardroom_discussion_had_contradictions():
    with_contradiction = BoardroomDiscussion(
        rounds=[
            DiscussionRound(
                round_number=1,
                assessment=DiscussionAssessment(
                    status=DiscussionStatus.QUESTIONS_RAISED, rationale="x", questions=[_question()]
                ),
                revised_executives=[ExecutiveRole.CTO],
            ),
            DiscussionRound(
                round_number=2,
                assessment=DiscussionAssessment(status=DiscussionStatus.CONSENSUS, rationale="agree"),
            ),
        ],
        stopped_reason=StopReason.CONSENSUS,
    )
    assert with_contradiction.had_contradictions is True

    no_contradiction = BoardroomDiscussion(
        rounds=[
            DiscussionRound(
                round_number=1,
                assessment=DiscussionAssessment(status=DiscussionStatus.CONSENSUS, rationale="agree"),
            ),
        ],
        stopped_reason=StopReason.CONSENSUS,
    )
    assert no_contradiction.had_contradictions is False


def test_boardroom_discussion_roundtrips_json():
    discussion = BoardroomDiscussion(
        rounds=[
            DiscussionRound(
                round_number=1,
                assessment=DiscussionAssessment(status=DiscussionStatus.CONSENSUS, rationale="agree"),
            ),
        ],
        stopped_reason=StopReason.CONSENSUS,
    )
    restored = BoardroomDiscussion.model_validate_json(discussion.model_dump_json())
    assert restored == discussion
