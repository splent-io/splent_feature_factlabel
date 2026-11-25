"""The number of features of a model, as explore's search narrows by it
(explore's facet registry, which __init__.py fills when the product has
explore): the metric the full fact label materialises (HubfileMetrics)."""

from flask_babel import lazy_gettext as _l
from sqlalchemy import func

from splent_framework.db import db

from splent_io.splent_feature_factlabel.models import HubfileMetrics


def features_of(hubfile) -> int:
    """The features of one model, 0 while its fact label is not made."""
    metrics = HubfileMetrics.query.filter_by(hubfile_id=hubfile.id).first()
    return (metrics.features or 0) if metrics else 0


def features_of_batch(hubfiles: list) -> list[int]:
    """features_of each of ``hubfiles``, in order, read with one query: one
    per file took four minutes to index a hub of some 16,000 files."""
    metrics = _metrics_of([hubfile.id for hubfile in hubfiles])
    return [
        (metrics[hubfile.id].features or 0) if hubfile.id in metrics else 0
        for hubfile in hubfiles
    ]


def features_in_batch(datasets: list) -> list[int]:
    """features_in each of ``datasets``, in order, read with one query."""
    files = {
        dataset.id: [hubfile.id for hubfile in dataset.files()] for dataset in datasets
    }
    metrics = _metrics_of([i for ids in files.values() for i in ids])
    return [
        int(sum((metrics[i].features or 0) for i in files[dataset.id] if i in metrics))
        for dataset in datasets
    ]


def features_in(dataset) -> int:
    """The features of every model of a dataset, added up."""
    ids = [hubfile.id for hubfile in dataset.files()]
    if not ids:
        return 0
    total = (
        db.session.query(func.sum(HubfileMetrics.features))
        .filter(HubfileMetrics.hubfile_id.in_(ids))
        .scalar()
    )
    return int(total or 0)


# ── What the fact label of each model says, for the search ─────────────────
#
# The search narrows models by their UVL language level, their size and
# structure, what the analysis found and their variability, and datasets by
# the same, over their models: a dataset uses every level one of its models
# uses, has dead features if one of its models has, and reaches the largest
# figure any of them reaches. Each is computed for a batch of files or of
# datasets with one query, so indexing thousands of files does not ask the
# database once per file. A model whose fact label is not made yet has
# none of these values.

#: The UVL language levels, as the fact label's metrics show them used.
LEVELS = {
    "boolean": _l("Boolean"),
    "group_cardinality": _l("Boolean, group cardinality"),
    "arithmetic": _l("Arithmetic"),
    "feature_cardinality": _l("Arithmetic, feature cardinality"),
    "aggregate": _l("Arithmetic, aggregate functions"),
    "type": _l("Type"),
}

#: The kinds of group a model has.
GROUPS = {
    "alternative": _l("Alternative"),
    "or": _l("Or"),
    "cardinality": _l("Group cardinality"),
}


def levels_of(m) -> list[str]:
    levels = ["boolean"]
    if m.cardinality_groups:
        levels.append("group_cardinality")
    if m.arithmetic_constraints or m.aggregation_constraints or m.multi_features:
        levels.append("arithmetic")
    if m.multi_features:
        levels.append("feature_cardinality")
    if m.aggregation_constraints:
        levels.append("aggregate")
    if m.typed_features:
        levels.append("type")
    return levels


def groups_of(m) -> list[str]:
    return [
        kind
        for kind, count in (
            ("alternative", m.alternative_groups),
            ("or", m.or_groups),
            ("cardinality", m.cardinality_groups),
        )
        if count
    ]


def _percent(value):
    return None if value is None else round(value * 100)


def model_values(m) -> dict:
    """The search's values of one model, from its metrics."""
    if m is None or m.parse_error:
        return {}
    return {
        "uvl_level": levels_of(m),
        "group_kinds": groups_of(m),
        "cross_tree_constraints": m.cross_tree_constraints,
        "depth": m.depth_of_tree,
        "satisfiable": m.satisfiable,
        "has_dead_features": bool(m.dead_features),
        "has_false_optional": bool(m.false_optional_features),
        "configurations": m.configurations,
        "variability": _percent(m.total_variability),
        "homogeneity": _percent(m.homogeneity),
    }


def dataset_values(models: list) -> dict:
    """The search's values of a dataset, over the values of its models."""
    models = [values for values in models if values]
    if not models:
        return {}

    def most(key):
        found = [values[key] for values in models if values.get(key) is not None]
        return max(found) if found else None

    def union(key):
        seen = []
        for values in models:
            for item in values.get(key) or []:
                if item not in seen:
                    seen.append(item)
        return seen

    analysed = [
        values["satisfiable"]
        for values in models
        if values.get("satisfiable") is not None
    ]
    return {
        "uvl_level": union("uvl_level"),
        "group_kinds": union("group_kinds"),
        "cross_tree_constraints": most("cross_tree_constraints"),
        "depth": most("depth"),
        "satisfiable": all(analysed) if analysed else None,
        "has_dead_features": any(values.get("has_dead_features") for values in models),
        "has_false_optional": any(
            values.get("has_false_optional") for values in models
        ),
        "configurations": most("configurations"),
    }


def _metrics_of(hubfile_ids) -> dict:
    ids = [i for i in hubfile_ids if i is not None]
    if not ids:
        return {}
    rows = HubfileMetrics.query.filter(HubfileMetrics.hubfile_id.in_(ids))
    return {row.hubfile_id: row for row in rows}


def files_batch(hubfiles: list) -> list[dict]:
    """model_values of each file, in order."""
    metrics = _metrics_of([hubfile.id for hubfile in hubfiles])
    return [model_values(metrics.get(hubfile.id)) for hubfile in hubfiles]


def datasets_batch(datasets: list) -> list[dict]:
    """dataset_values of each dataset, in order, its files' metrics read at
    once."""
    files = {
        dataset.id: [hubfile.id for hubfile in dataset.files()] for dataset in datasets
    }
    metrics = _metrics_of([i for ids in files.values() for i in ids])
    return [
        dataset_values([model_values(metrics.get(i)) for i in files[dataset.id]])
        for dataset in datasets
    ]


_last: dict = {}


def _once_per_batch(name, compute, items):
    """compute(items), asked once for a batch however many fields read it:
    the search asks each field for the same list of items in turn."""
    key = (name, id(items), len(items))
    if _last.get("key") != key:
        _last.clear()
        _last.update(key=key, values=compute(items))
    return _last["values"]


def file_field(name):
    return lambda items: [
        v.get(name) for v in _once_per_batch("files", files_batch, items)
    ]


def dataset_field(name):
    return lambda items: [
        v.get(name) for v in _once_per_batch("datasets", datasets_batch, items)
    ]
