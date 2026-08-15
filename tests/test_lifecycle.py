import pytest

from knowledge_core.services.lifecycle import (
    InvalidVersionTransitionError,
    validate_version_transition,
)


@pytest.mark.parametrize(
    ("from_state", "to_state"),
    [
        ("stored", "parsing"),
        ("failed_parse", "parsing"),
        ("parsing", "classifying"),
        ("classifying", "awaiting_review"),
        ("awaiting_review", "ready_for_indexing"),
        ("ready_for_indexing", "indexing"),
        ("indexing", "published"),
        ("published", "published"),
    ],
)
def test_valid_version_transitions(from_state: str, to_state: str) -> None:
    validate_version_transition(from_state, to_state)


@pytest.mark.parametrize(
    ("from_state", "to_state"),
    [
        ("awaiting_review", "published"),
        ("ready_for_indexing", "published"),
        ("published", "parsing"),
        ("stored", "awaiting_review"),
    ],
)
def test_invalid_version_transitions(from_state: str, to_state: str) -> None:
    with pytest.raises(InvalidVersionTransitionError):
        validate_version_transition(from_state, to_state)
