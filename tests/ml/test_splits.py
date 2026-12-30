import json
from copy import deepcopy
from dataclasses import FrozenInstanceError
from datetime import datetime, timezone
from pathlib import Path

import pytest

from devrescue.config import ConfigError
from devrescue.ml.splits import (
    SplitPeriod,
    canonical_split_periods,
    validate_split_spec,
)

_EXPECTED = (
    SplitPeriod(
        "train_a",
        datetime(2013, 1, 1, tzinfo=timezone.utc),
        datetime(2013, 7, 1, tzinfo=timezone.utc),
        datetime(2014, 1, 1, tzinfo=timezone.utc),
    ),
    SplitPeriod(
        "train_b",
        datetime(2013, 7, 1, tzinfo=timezone.utc),
        datetime(2014, 1, 1, tzinfo=timezone.utc),
        datetime(2014, 7, 1, tzinfo=timezone.utc),
    ),
    SplitPeriod(
        "validation",
        datetime(2014, 1, 1, tzinfo=timezone.utc),
        datetime(2014, 7, 1, tzinfo=timezone.utc),
        datetime(2015, 1, 1, tzinfo=timezone.utc),
    ),
    SplitPeriod(
        "test",
        datetime(2014, 7, 1, tzinfo=timezone.utc),
        datetime(2015, 1, 1, tzinfo=timezone.utc),
        datetime(2015, 7, 1, tzinfo=timezone.utc),
    ),
)


def read_split_spec():
    path = Path(__file__).resolve().parents[2] / "config" / "splits.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_repository_split_config_matches_prd_periods():
    assert validate_split_spec(read_split_spec()) == _EXPECTED


def test_canonical_periods_match_validated_repository_split_config():
    assert canonical_split_periods() == validate_split_spec(read_split_spec())


def test_input_order_does_not_change_return_order():
    split_spec = read_split_spec()
    split_spec["splits"].reverse()

    assert validate_split_spec(split_spec) == _EXPECTED


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda spec: spec["splits"].pop(), "missing periods"),
        (
            lambda spec: spec["splits"].__setitem__(1, deepcopy(spec["splits"][0])),
            "defined more than once",
        ),
        (
            lambda spec: spec["splits"][0].__setitem__("name", "unknown"),
            "unknown",
        ),
    ],
)
def test_missing_duplicate_and_unknown_periods_are_rejected(mutate, message):
    split_spec = read_split_spec()
    mutate(split_spec)

    with pytest.raises(ConfigError, match=message):
        validate_split_spec(split_spec)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("timezone", None, "timezone"),
        ("interval", "[start,end]", "interval"),
        ("splits", {}, "must be a list"),
    ],
)
def test_invalid_root_values_are_rejected(field, value, message):
    split_spec = read_split_spec()
    split_spec[field] = value

    with pytest.raises(ConfigError, match=message):
        validate_split_spec(split_spec)


@pytest.mark.parametrize("field", ["name", "feature_start", "cutoff", "label_end"])
def test_missing_period_fields_are_rejected(field):
    split_spec = read_split_spec()
    del split_spec["splits"][0][field]

    with pytest.raises(ConfigError):
        validate_split_spec(split_spec)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", 42),
        ("feature_start", None),
        ("cutoff", 20130701),
        ("label_end", []),
    ],
)
def test_invalid_period_field_types_are_rejected(field, value):
    split_spec = read_split_spec()
    split_spec["splits"][0][field] = value

    with pytest.raises(ConfigError):
        validate_split_spec(split_spec)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("feature_start", "2013-01-02T00:00:00Z"),
        ("cutoff", "2013-07-01T01:00:00Z"),
        ("label_end", "2014-01-02T00:00:00Z"),
        ("feature_start", "2013-01-01T00:00:00"),
        ("cutoff", "2013-07-01T00:00:00+01:00"),
    ],
)
def test_shifted_naive_and_non_utc_dates_are_rejected(field, value):
    split_spec = read_split_spec()
    split_spec["splits"][0][field] = value

    with pytest.raises(ConfigError):
        validate_split_spec(split_spec)


def test_malformed_date_is_rejected():
    split_spec = read_split_spec()
    split_spec["splits"][0]["feature_start"] = "not-a-date"

    with pytest.raises(ConfigError, match="timezone-aware UTC"):
        validate_split_spec(split_spec)


def test_input_is_not_modified_and_return_records_are_immutable():
    split_spec = read_split_spec()
    original = deepcopy(split_spec)

    periods = validate_split_spec(split_spec)

    assert split_spec == original
    with pytest.raises(FrozenInstanceError):
        periods[0].name = "changed"
