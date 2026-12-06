from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta

from contracts.types import ErrorCode, Row


class LabelingError(ValueError):
    def __init__(self, error_code: ErrorCode, detail: str):
        self.error_code = error_code
        super().__init__(detail)


def label_candidate_pairs(
    pairs: Sequence[tuple[str, str]],
    comments: Iterable[Row],
    cutoff: datetime,
    label_end: datetime,
    observed_until: datetime,
) -> list[int]:
    _validate_utc_datetime(cutoff, "cutoff")
    _validate_utc_datetime(label_end, "label_end")
    _validate_utc_datetime(observed_until, "observed_until")
    if cutoff >= label_end:
        raise LabelingError("INVALID_INPUT", "cutoff must be earlier than label_end.")
    if observed_until < label_end:
        raise LabelingError(
            "INCOMPLETE_HORIZON",
            "observed_until must reach label_end to produce complete labels.",
        )

    canonical_pairs = _validate_pairs(pairs)
    positive_pairs: set[tuple[str, str]] = set()
    try:
        comment_iterator = iter(comments)
    except TypeError as error:
        raise LabelingError("INVALID_INPUT", "comments must be an iterable of records.") from error

    for index, comment in enumerate(comment_iterator):
        if not isinstance(comment, dict):
            raise LabelingError("INVALID_INPUT", f"comments[{index}] must be an object.")
        commenter_id = _validate_identifier(
            comment.get("commenter_id"), f"comments[{index}].commenter_id"
        )
        author_id = _validate_identifier(comment.get("author_id"), f"comments[{index}].author_id")
        created_at = comment.get("created_at")
        _validate_utc_datetime(created_at, f"comments[{index}].created_at")

        if cutoff <= created_at < label_end and commenter_id != author_id:
            pair = tuple(sorted((commenter_id, author_id)))
            if pair in canonical_pairs:
                positive_pairs.add(pair)

    return [int(pair in positive_pairs) for pair in pairs]


def _validate_pairs(pairs: Sequence[tuple[str, str]]) -> set[tuple[str, str]]:
    if not isinstance(pairs, Sequence) or isinstance(pairs, (str, bytes)):
        raise LabelingError("INVALID_INPUT", "pairs must be an ordered sequence of pairs.")

    unique_pairs: set[tuple[str, str]] = set()
    for index, pair in enumerate(pairs):
        if not isinstance(pair, tuple) or len(pair) != 2:
            raise LabelingError("INVALID_INPUT", f"pairs[{index}] must be a two-item tuple.")
        u = _validate_identifier(pair[0], f"pairs[{index}][0]")
        v = _validate_identifier(pair[1], f"pairs[{index}][1]")
        if u >= v:
            raise LabelingError(
                "INVALID_INPUT",
                f"pairs[{index}] must be a canonical pair with distinct u < v identifiers.",
            )
        if pair in unique_pairs:
            raise LabelingError("INVALID_INPUT", f"pairs[{index}] duplicates an earlier pair.")
        unique_pairs.add(pair)
    return unique_pairs


def _validate_identifier(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise LabelingError("INVALID_INPUT", f"{field} must be a non-empty trimmed string.")
    return value


def _validate_utc_datetime(value: object, field: str) -> None:
    if not isinstance(value, datetime):
        raise LabelingError("INVALID_INPUT", f"{field} must be a timezone-aware UTC datetime.")
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise LabelingError("INVALID_INPUT", f"{field} must be a timezone-aware UTC datetime.")
