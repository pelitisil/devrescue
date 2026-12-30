from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone

from devrescue.config import ConfigError, parse_utc

_SPLIT_ORDER = ("train_a", "train_b", "validation", "test")
_EXPECTED_SPLITS = {
    "train_a": (
        datetime(2013, 1, 1, tzinfo=timezone.utc),
        datetime(2013, 7, 1, tzinfo=timezone.utc),
        datetime(2014, 1, 1, tzinfo=timezone.utc),
    ),
    "train_b": (
        datetime(2013, 7, 1, tzinfo=timezone.utc),
        datetime(2014, 1, 1, tzinfo=timezone.utc),
        datetime(2014, 7, 1, tzinfo=timezone.utc),
    ),
    "validation": (
        datetime(2014, 1, 1, tzinfo=timezone.utc),
        datetime(2014, 7, 1, tzinfo=timezone.utc),
        datetime(2015, 1, 1, tzinfo=timezone.utc),
    ),
    "test": (
        datetime(2014, 7, 1, tzinfo=timezone.utc),
        datetime(2015, 1, 1, tzinfo=timezone.utc),
        datetime(2015, 7, 1, tzinfo=timezone.utc),
    ),
}


@dataclass(frozen=True)
class SplitPeriod:
    name: str
    feature_start: datetime
    cutoff: datetime
    label_end: datetime


def canonical_split_periods() -> tuple[SplitPeriod, ...]:
    return tuple(
        SplitPeriod(name, *_EXPECTED_SPLITS[name])
        for name in _SPLIT_ORDER
    )


def validate_split_spec(split_spec: Mapping[str, object]) -> tuple[SplitPeriod, ...]:
    if not isinstance(split_spec, Mapping):
        raise ConfigError("Split specification must be an object.")
    if split_spec.get("timezone") != "UTC":
        raise ConfigError("Split timezone must be 'UTC'.")
    if split_spec.get("interval") != "[start,end)":
        raise ConfigError("Split interval must be '[start,end)'.")

    raw_splits = split_spec.get("splits")
    if not isinstance(raw_splits, list):
        raise ConfigError("Split specification 'splits' must be a list.")

    periods: dict[str, SplitPeriod] = {}
    for index, raw_split in enumerate(raw_splits):
        if not isinstance(raw_split, Mapping):
            raise ConfigError(f"splits[{index}] must be an object.")
        name = raw_split.get("name")
        if not isinstance(name, str) or not name:
            raise ConfigError(f"splits[{index}].name must be a non-empty string.")
        if name not in _EXPECTED_SPLITS:
            raise ConfigError(f"splits[{index}].name is unknown: {name!r}.")
        if name in periods:
            raise ConfigError(f"Split {name!r} is defined more than once.")

        parsed_dates = tuple(
            _parse_split_date(raw_split, field, index)
            for field in ("feature_start", "cutoff", "label_end")
        )
        if parsed_dates != _EXPECTED_SPLITS[name]:
            raise ConfigError(f"Split {name!r} dates do not match PRD 1.3.")
        periods[name] = SplitPeriod(name, *parsed_dates)

    missing = [name for name in _SPLIT_ORDER if name not in periods]
    if missing:
        raise ConfigError(f"Split specification is missing periods: {', '.join(missing)}.")
    return tuple(periods[name] for name in _SPLIT_ORDER)


def _parse_split_date(raw_split: Mapping[str, object], field: str, index: int) -> datetime:
    value = raw_split.get(field)
    if not isinstance(value, str):
        raise ConfigError(f"splits[{index}].{field} must be a UTC datetime string.")
    try:
        return parse_utc(value)
    except ConfigError as error:
        raise ConfigError(
            f"splits[{index}].{field} must be a valid timezone-aware UTC datetime."
        ) from error
