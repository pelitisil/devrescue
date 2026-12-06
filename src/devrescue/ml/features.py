import math

from contracts.types import FEATURE_COLUMNS, GraphSnapshot
from devrescue.graphs.similarity import cosine_similarity
from devrescue.ml.candidates import _identifier, _validate_ml_snapshot


def compute_pair_features(
    snapshot: GraphSnapshot,
    pair: tuple[str, str],
) -> dict[str, float]:
    developers, adjacency, modules, technical_weights = _validate_ml_snapshot(snapshot)
    if not isinstance(pair, tuple) or len(pair) != 2:
        raise ValueError("pair must be a two-item tuple.")
    u = _identifier(pair[0], "pair developer")
    v = _identifier(pair[1], "pair developer")
    if u == v:
        raise ValueError("pair must contain two different developers.")
    if u not in developers or v not in developers:
        raise ValueError("pair developers must both belong to the snapshot U6.")

    neighbors_u = adjacency.get(u, set())
    neighbors_v = adjacency.get(v, set())
    common_neighbors = neighbors_u & neighbors_v
    union_neighbors = neighbors_u | neighbors_v
    jaccard = len(common_neighbors) / len(union_neighbors) if union_neighbors else 0.0

    modules_u = {
        module for module in modules if technical_weights.get((u, module), 0.0) > 0.0
    }
    modules_v = {
        module for module in modules if technical_weights.get((v, module), 0.0) > 0.0
    }
    common_modules = modules_u & modules_v
    vector_u = [technical_weights.get((u, module), 0.0) for module in modules]
    vector_v = [technical_weights.get((v, module), 0.0) for module in modules]
    technical_cosine = cosine_similarity(vector_u, vector_v)

    denominator = len(developers) - 1
    degree_u = len(neighbors_u) / denominator
    degree_v = len(neighbors_v) / denominator

    values = (
        float(len(common_neighbors)),
        jaccard,
        float(len(common_modules)),
        technical_cosine,
        min(degree_u, degree_v),
        max(degree_u, degree_v),
    )
    if not all(math.isfinite(value) for value in values):
        raise ValueError("computed pair features must be finite.")
    return dict(zip(FEATURE_COLUMNS, values, strict=True))
