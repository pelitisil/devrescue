import random
from copy import deepcopy

from contracts.types import Row, TemporalDataset

_SEED = 42
_NEGATIVE_SAMPLING_RATIO = 5
_TRAIN_SPLITS = ("train_a", "train_b")
_ALL_SPLITS = (*_TRAIN_SPLITS, "validation", "test")
_TRAIN_ORDER = {split: index for index, split in enumerate(_TRAIN_SPLITS)}


def sample_training_negatives(dataset: TemporalDataset) -> TemporalDataset:
    if not isinstance(dataset, TemporalDataset):
        raise ValueError("dataset must be a TemporalDataset.")
    if not isinstance(dataset.rows, tuple):
        raise ValueError("dataset.rows must be a tuple.")
    if not isinstance(dataset.feature_columns, tuple):
        raise ValueError("dataset.feature_columns must be a tuple.")
    if not isinstance(dataset.quality, dict):
        raise ValueError("dataset.quality must be an object.")

    rows_by_split: dict[str, list[Row]] = {split: [] for split in _ALL_SPLITS}
    seen_keys: set[tuple[str, str, str]] = set()
    for index, row in enumerate(dataset.rows):
        if not isinstance(row, dict):
            raise ValueError(f"dataset.rows[{index}] must be an object.")
        split = row.get("split")
        if not isinstance(split, str) or split not in _ALL_SPLITS:
            raise ValueError(f"dataset.rows[{index}].split is unknown: {split!r}.")
        key = _row_key(row, index)
        if key in seen_keys:
            raise ValueError(f"dataset.rows[{index}] duplicates cutoff,u,v key {key!r}.")
        seen_keys.add(key)

        if split in _TRAIN_SPLITS:
            label = row.get("y")
            if type(label) is not int or label not in (0, 1):
                raise ValueError(
                    f"dataset.rows[{index}].y must be integer 0 or 1 for training rows."
                )
        rows_by_split[split].append(row)

    training_rows = rows_by_split["train_a"] + rows_by_split["train_b"]
    if not training_rows:
        raise ValueError("training pool is empty; negative sampling requires both classes.")
    positive_rows = [row for row in training_rows if row["y"] == 1]
    negative_rows = [row for row in training_rows if row["y"] == 0]
    if not positive_rows or not negative_rows:
        raise ValueError("training pool must contain both positive and negative classes.")

    positive_rows.sort(key=_row_sort_key)
    negative_rows.sort(key=_row_sort_key)
    negative_limit = len(positive_rows) * _NEGATIVE_SAMPLING_RATIO
    selected_negatives = (
        random.Random(_SEED).sample(negative_rows, negative_limit)
        if len(negative_rows) > negative_limit
        else negative_rows
    )
    selected_training = sorted(
        positive_rows + selected_negatives,
        key=_training_sort_key,
    )

    selected_counts_by_split = {
        split: {
            "positive": sum(
                row["y"] == 1 for row in selected_training if row["split"] == split
            ),
            "negative": sum(
                row["y"] == 0 for row in selected_training if row["split"] == split
            ),
            "total": sum(row["split"] == split for row in selected_training),
        }
        for split in _TRAIN_SPLITS
    }
    training_rows_after = selected_training
    training_positive_after = sum(row["y"] == 1 for row in training_rows_after)
    training_negative_after = sum(row["y"] == 0 for row in training_rows_after)

    ordered_rows = list(selected_training)
    ordered_rows.extend(rows_by_split["validation"])
    ordered_rows.extend(rows_by_split["test"])

    quality = deepcopy(dataset.quality)
    quality["sampling"] = {
        "seed": _SEED,
        "negative_sampling_ratio": _NEGATIVE_SAMPLING_RATIO,
        "training_class_counts_before": {
            "positive": len(positive_rows),
            "negative": len(negative_rows),
            "total": len(training_rows),
        },
        "training_class_counts_after": {
            "positive": training_positive_after,
            "negative": training_negative_after,
            "total": len(training_rows_after),
        },
        "selected_counts_by_split": selected_counts_by_split,
    }

    return TemporalDataset(
        rows=tuple(deepcopy(row) for row in ordered_rows),
        feature_columns=dataset.feature_columns,
        quality=quality,
    )


def _row_key(row: Row, index: int) -> tuple[str, str, str]:
    cutoff = row.get("cutoff")
    u = row.get("u")
    v = row.get("v")
    if not isinstance(cutoff, str) or not cutoff:
        raise ValueError(f"dataset.rows[{index}].cutoff must be a non-empty string.")
    if not isinstance(u, str) or not u or not isinstance(v, str) or not v or u >= v:
        raise ValueError(f"dataset.rows[{index}] must have a canonical u < v pair.")
    return cutoff, u, v


def _row_sort_key(row: Row) -> tuple[str, str, str]:
    return row["cutoff"], row["u"], row["v"]


def _training_sort_key(row: Row) -> tuple[int, str, str, str]:
    return _TRAIN_ORDER[row["split"]], row["cutoff"], row["u"], row["v"]
