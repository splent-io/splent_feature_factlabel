"""The fact label of a whole dataset: what the fact labels of its models say
together.

A model's FM Fact Label characterises one feature model. A dataset holds
many, and a reader choosing one wants the picture of all of them: how many
there are and how many could be analysed, the UVL language levels they use,
how large and how constrained they are (least, median, most and total of
each figure), how many are satisfiable or have dead or false optional
features, the range of their configurations, and their variability.

It is computed from the metrics each model's label materialised
(HubfileMetrics, one query for the dataset), drawn on the dataset's page
(hooks.dataset_section) and given as JSON (routes.dataset_label), the
model's label JSON widened to the dataset: ``schema`` names its shape.
"""

from __future__ import annotations

from statistics import mean, median

from splent_io.splent_feature_factlabel import facets
from splent_io.splent_feature_factlabel.models import HubfileMetrics

SCHEMA = "splent.factlabel.dataset/1"

#: The figures of size and structure, as (key, metrics column, totalled).
SIZE = (
    ("features", "features", True),
    ("leaf_features", "leaf_features", True),
    ("cross_tree_constraints", "cross_tree_constraints", True),
    ("depth", "depth_of_tree", False),
    ("feature_groups", "feature_groups", True),
)


def _spread(values: list, total: bool = True) -> dict | None:
    """Least, median, most and, for a count, total of ``values``."""
    values = [v for v in values if v is not None]
    if not values:
        return None
    spread = {
        "min": min(values),
        "median": median(values),
        "max": max(values),
    }
    if total:
        spread["total"] = sum(values)
    return spread


def _percent(values: list) -> dict | None:
    values = [v * 100 for v in values if v is not None]
    if not values:
        return None
    return {"mean": round(mean(values), 1), "median": round(median(values), 1)}


def label_of(dataset) -> dict | None:
    """The dataset's fact label, or None when none of its models has been
    analysed yet."""
    files = list(dataset.files())
    rows = {
        row.hubfile_id: row
        for row in HubfileMetrics.query.filter(
            HubfileMetrics.hubfile_id.in_([f.id for f in files] or [-1])
        )
    }
    analysed = [
        rows[f.id] for f in files if f.id in rows and not rows[f.id].parse_error
    ]
    if not analysed:
        return None
    failed = sum(1 for f in files if f.id in rows and rows[f.id].parse_error)

    levels: dict[str, int] = {}
    groups: dict[str, int] = {}
    for m in analysed:
        for level in facets.levels_of(m):
            levels[level] = levels.get(level, 0) + 1
        for kind in facets.groups_of(m):
            groups[kind] = groups.get(kind, 0) + 1

    configurations = [
        m.configurations for m in analysed if m.configurations is not None
    ]
    satisfiable = [m.satisfiable for m in analysed if m.satisfiable is not None]
    meta = dataset.ds_meta_data
    return {
        "schema": SCHEMA,
        "dataset": {
            "id": dataset.id,
            "title": meta.title,
            "doi": meta.dataset_doi,
            "version": getattr(dataset, "dataset_version", None) or 1,
        },
        "models": {
            "total": len(files),
            "analysed": len(analysed),
            "failed": failed,
            "pending": len(files) - len(analysed) - failed,
        },
        "language": {
            key: levels.get(key, 0) for key in facets.LEVELS if levels.get(key)
        },
        "size": {
            key: _spread([getattr(m, column) for m in analysed], total)
            for key, column, total in SIZE
        },
        "groups": groups,
        "analysis": {
            "satisfiable": sum(1 for s in satisfiable if s),
            "unsatisfiable": sum(1 for s in satisfiable if not s),
            "with_dead_features": sum(1 for m in analysed if m.dead_features),
            "with_false_optional_features": sum(
                1 for m in analysed if m.false_optional_features
            ),
            "configurations": (
                {
                    "min": min(configurations),
                    "median": median(configurations),
                    "max": max(configurations),
                    "upper_bounds": sum(
                        1 for m in analysed if m.configurations_is_upper_bound
                    ),
                }
                if configurations
                else None
            ),
        },
        "variability": {
            "total_variability": _percent([m.total_variability for m in analysed]),
            "homogeneity": _percent([m.homogeneity for m in analysed]),
        },
    }


_SUPERSCRIPT = str.maketrans("0123456789-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻")


def format_configurations(value) -> str:
    """A number of configurations as a reader takes it in: whole with its
    thousands under a million, as a power of ten above (1.3 × 10¹²)."""
    from math import floor, log10

    if value is None:
        return ""
    if value < 1_000_000:
        return f"{int(value):,}"
    exponent = floor(log10(value))
    mantissa = value / 10**exponent
    return f"{mantissa:.1f} × 10{str(exponent).translate(_SUPERSCRIPT)}"
