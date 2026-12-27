from collections.abc import Mapping
from datetime import datetime, timedelta

from devrescue.ml.labels import LabelingError
from devrescue.ml.splits import SplitPeriod

APPROVED_PROXY = {
    "assumed_observed_until": "2015-08-04T23:04:06Z",
    "coverage_status": "assumed",
    "coverage_basis": "last_pr_created_at_proxy",
}
LIMITATION = (
    "PR comment coverage is assumed, not verified. A negative label means the relationship "
    "was not observed in the archive during the target interval."
)


def validate_proxy(value: object) -> None:
    if not isinstance(value, Mapping) or value != APPROVED_PROXY:
        raise LabelingError("INVALID_INPUT", "Invalid or incomplete assumed_coverage.")


def effective_limit(
    period: SplitPeriod, observed: datetime | None, assumption: Mapping | None
) -> datetime:
    if assumption is not None:
        validate_proxy(assumption)
        if observed is not None:
            raise LabelingError("INVALID_INPUT", f"{period.name}: conflicting observed_until.")
        limit = datetime.fromisoformat(APPROVED_PROXY["assumed_observed_until"])
    else:
        limit = observed
    if limit is not None and (
        not isinstance(limit, datetime) or limit.utcoffset() != timedelta(0)
    ):
        raise LabelingError("INVALID_INPUT", f"{period.name}: observed_until must be UTC.")
    if limit is None or limit < period.label_end:
        raise LabelingError(
            "INCOMPLETE_HORIZON", f"{period.name} observed_until does not reach label_end."
        )
    return limit
