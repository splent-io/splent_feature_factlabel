"""What factlabel adds to statistics' dashboard (its slots, which
__init__.py fills when the product has statistics): the characterisation of
the corpus, built from the metrics the full fact labels materialise
(HubfileMetrics), and the export of those metrics, one row per model.

statistics used to read these tables itself, so a hub without factlabel
could not have a dashboard. They are factlabel's, and so is what they say.

The section counts the models of the version each lineage shows (D15),
only what anyone may read; the export lists every model of every public
version, keyed by its dataset's DOI and its path, for a study to cite.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from statistics import median, quantiles, stdev

from flask_babel import lazy_gettext as _l
from sqlalchemy import case, func, select

from splent_framework.db import db
from splent_io.splent_feature_factlabel.models import FactLabel, HubfileMetrics

TOP_N = 10
TITLE_MAX_LEN = 50

# Log-spaced buckets for size-like quantities (features, constraints): the
# distribution of FM sizes is heavy-tailed in every corpus paper, so a
# linear histogram would put 95% of the mass into one bar.
SIZE_BUCKETS: list[tuple[str, int, int | None]] = [
    ("0–9", 0, 10),
    ("10–49", 10, 50),
    ("50–99", 50, 100),
    ("100–499", 100, 500),
    ("500–999", 500, 1000),
    ("1k–4.9k", 1000, 5000),
    ("5k–9.9k", 5000, 10000),
    ("≥10k", 10000, None),
]

CONFIG_BUCKETS: list[tuple[str, int, int | None]] = [
    ("1", 1, 2),
    ("2–9", 2, 10),
    ("10–99", 10, 100),
    ("100–999", 100, 1000),
    ("1k–9.9k", 1000, 10000),
    ("10k–99k", 10000, 100000),
    ("100k–999k", 100000, 1_000_000),
    ("≥1M", 1_000_000, None),
]


@dataclass
class StatsSummary:
    """Five-number summary + mean/std for one numeric series.

    Mirrors what most FM-corpus papers print: min/Q1/median/Q3/max plus a
    mean and stddev for the parametric crowd. Computed in Python from a
    single pulled column: O(N) over <2k rows is negligible and beats
    DB-version-specific PERCENTILE_CONT plumbing.
    """

    count: int = 0
    min: float | None = None
    q1: float | None = None
    median: float | None = None
    q3: float | None = None
    p90: float | None = None
    max: float | None = None
    mean: float | None = None
    stddev: float | None = None


def summarize(values: list[float | int]) -> StatsSummary:
    """Five-number summary + mean/stddev. Tolerates short/empty inputs."""
    if not values:
        return StatsSummary()
    s = sorted(float(v) for v in values)
    n = len(s)
    mean = sum(s) / n
    sd = stdev(s) if n > 1 else 0.0
    if n >= 4:
        q1, q2, q3 = quantiles(s, n=4)
        # `quantiles` doesn't expose p90 directly; compute it from a 10-quantile.
        p90 = quantiles(s, n=10)[8]
    else:
        q1, q2, q3, p90 = s[0], median(s), s[-1], s[-1]
    return StatsSummary(
        count=n,
        min=s[0],
        q1=round(q1, 3),
        median=round(q2, 3),
        q3=round(q3, 3),
        p90=round(p90, 3),
        max=s[-1],
        mean=round(mean, 3),
        stddev=round(sd, 3),
    )


def bucket(values, buckets) -> dict:
    """Values counted into half-open ranges ``[lo, hi)``, ``hi`` None being
    open-ended, as the labels and the counts of a chart."""
    counts = [0] * len(buckets)
    for v in values:
        for i, (_, lo, hi) in enumerate(buckets):
            if v >= lo and (hi is None or v < hi):
                counts[i] += 1
                break
    return {"labels": [label for label, _, _ in buckets], "counts": counts}


def linear_bucket(values, max_bucket: int) -> dict:
    """One bucket per integer up to ``max_bucket``, plus a ``≥max_bucket``
    bin."""
    counts = [0] * (max_bucket + 1)
    for v in values:
        idx = int(v)
        if idx >= 0:
            counts[min(idx, max_bucket)] += 1
    labels = [str(i) for i in range(max_bucket)] + [f"≥{max_bucket}"]
    return {"labels": labels, "counts": counts}


def format_top_value(v) -> int | str:
    """A metric for a table: whole numbers up to ~1e15 as they are (features,
    constraints, depth); anything bigger, realistically only the number of
    configurations, which reaches 2^N, in scientific notation so the cell
    stays readable."""
    if v is None:
        return 0
    try:
        fv = float(v)
    except (TypeError, ValueError):
        return 0
    if abs(fv) < 1e15 and float(int(fv)) == fv:
        return int(fv)
    return f"{fv:.2e}"


def _sum(rows, attr: str) -> int:
    return sum(getattr(r, attr) or 0 for r in rows)


def _shown_hubfiles(context):
    """The ids of the models of the versions each lineage shows, as a
    SELECT the queries below narrow by."""
    from splent_io.splent_feature_hubfile.models import Hubfile

    return select(Hubfile.id).where(Hubfile.dataset_id.in_(context.shown_ids or [-1]))


def _top(column, files, extra_filter=None) -> list[dict]:
    """The models with the most of ``column``, each named by its dataset's
    title and its own name, with a link to its dataset."""
    from splent_io.splent_feature_dataset.models import DataSet
    from splent_io.splent_feature_hubfile.models import Hubfile

    query = (
        db.session.query(Hubfile, DataSet, column)
        .join(HubfileMetrics, HubfileMetrics.hubfile_id == Hubfile.id)
        .join(DataSet, DataSet.id == Hubfile.dataset_id)
        .filter(Hubfile.id.in_(files))
        .filter(HubfileMetrics.parse_error.is_(None))
        .filter(column.isnot(None))
    )
    if extra_filter is not None:
        query = query.filter(extra_filter)
    rows = []
    for hubfile, dataset, value in query.order_by(column.desc()).limit(TOP_N):
        title = (dataset.ds_meta_data.title or "")[:TITLE_MAX_LEN]
        try:
            url = dataset.get_uvlhub_doi_path()
        except Exception:
            url = "#"
        rows.append(
            {
                "title": f"{title} · {hubfile.name}",
                "url": url,
                "value": format_top_value(value),
            }
        )
    return rows


def corpus(context) -> dict:
    """The characterisation of the corpus, as the dashboard caches it.

    One SELECT pulls every row of the models shown, then the aggregations
    run in Python: with <10k models that is simpler than ten aggregate
    queries, and the summaries, histograms and breakdowns share the scan.
    """
    files = _shown_hubfiles(context)
    total = db.session.scalar(select(func.count()).select_from(files.subquery()))
    with_label = (
        db.session.query(func.count(FactLabel.hubfile_id))
        .filter(FactLabel.hubfile_id.in_(files))
        .filter(FactLabel.factlabel_json.isnot(None))
        .filter(FactLabel.factlabel_json != "")
        .scalar()
        or 0
    )
    metrics_total, metrics_ok, metrics_errored = (
        db.session.query(
            func.count(HubfileMetrics.hubfile_id),
            func.sum(case((HubfileMetrics.parse_error.is_(None), 1), else_=0)),
            func.sum(case((HubfileMetrics.parse_error.isnot(None), 1), else_=0)),
        )
        .filter(HubfileMetrics.hubfile_id.in_(files))
        .one()
    )
    metrics_ok, metrics_errored = int(metrics_ok or 0), int(metrics_errored or 0)

    rows = (
        db.session.query(HubfileMetrics)
        .filter(HubfileMetrics.hubfile_id.in_(files))
        .filter(HubfileMetrics.parse_error.is_(None))
        .all()
    )
    features = [r.features for r in rows if r.features is not None]
    constraints = [
        r.cross_tree_constraints for r in rows if r.cross_tree_constraints is not None
    ]
    depth = [r.depth_of_tree for r in rows if r.depth_of_tree is not None]
    branching = [r.branching_factor for r in rows if r.branching_factor is not None]
    # An upper bound is no count: averaging it with exact ones would mislead.
    configurations = [
        r.configurations
        for r in rows
        if r.configurations is not None and not r.configurations_is_upper_bound
    ]
    satisfiable = sum(1 for r in rows if r.satisfiable is True)
    unsatisfiable = sum(1 for r in rows if r.satisfiable is False)
    unknown = sum(1 for r in rows if r.satisfiable is None)
    decided = satisfiable + unsatisfiable

    return {
        "total_hubfiles": int(total),
        "hubfiles_with_factlabel": int(with_label),
        "metrics_rows": int(metrics_total or 0),
        "metrics_ok": metrics_ok,
        "metrics_errored": metrics_errored,
        "coverage_pct": round(metrics_ok / with_label * 100, 2) if with_label else 0.0,
        "satisfiable_count": satisfiable,
        "unsatisfiable_count": unsatisfiable,
        "unknown_satisfiability": unknown,
        "satisfiable_pct": round(satisfiable / decided * 100, 2) if decided else 0.0,
        "summary_features": asdict(summarize(features)),
        "summary_constraints": asdict(summarize(constraints)),
        "summary_depth": asdict(summarize(depth)),
        "summary_branching_factor": asdict(summarize(branching)),
        "summary_configurations": asdict(summarize(configurations)),
        "features_histogram": bucket(features, SIZE_BUCKETS),
        "constraints_histogram": bucket(constraints, SIZE_BUCKETS),
        "depth_histogram": linear_bucket(depth, max_bucket=15),
        "configurations_histogram": bucket(configurations, CONFIG_BUCKETS),
        "constraint_types": [
            ["Requires", _sum(rows, "requires_constraints")],
            ["Excludes", _sum(rows, "excludes_constraints")],
            ["Complex (logical)", _sum(rows, "complex_constraints")],
            ["Arithmetic", _sum(rows, "arithmetic_constraints")],
            ["Aggregation", _sum(rows, "aggregation_constraints")],
        ],
        "group_types": [
            ["Alternative", _sum(rows, "alternative_groups")],
            ["Or", _sum(rows, "or_groups")],
            ["Mutex", _sum(rows, "mutex_groups")],
            ["Cardinality", _sum(rows, "cardinality_groups")],
        ],
        "feature_classification": [
            ["Core", _sum(rows, "core_features")],
            ["Dead", _sum(rows, "dead_features")],
            ["False-optional", _sum(rows, "false_optional_features")],
            ["Variant", _sum(rows, "variant_features")],
            ["Pure-optional", _sum(rows, "pure_optional_features")],
        ],
        "top_by_features": _top(HubfileMetrics.features, files),
        "top_by_constraints": _top(HubfileMetrics.cross_tree_constraints, files),
        "top_by_configurations": _top(
            HubfileMetrics.configurations,
            files,
            extra_filter=HubfileMetrics.configurations_is_upper_bound.is_(False),
        ),
    }


# ── The export ───────────────────────────────────────────────────────────────


class CorpusExport:
    """The metrics of every model of a public dataset, one row per model,
    streamed for the CSV and JSON downloads (UV-12).

    Every row names the schema it follows (``schema_version``), so a study
    that cites an export can tell which columns it had, and is keyed by
    ``dataset_doi`` and ``relative_path``: the ids are this hub's own, the
    DOI and the path inside the dataset are the citable ones.
    """

    #: Raised when a column goes or changes meaning; a new column alone
    #: does not raise it.
    SCHEMA_VERSION = "1"

    BASE_COLUMNS = (
        "schema_version",
        "hubfile_id",
        "hubfile_name",
        "relative_path",
        "dataset_id",
        "dataset_title",
        "dataset_doi",
        "extracted_at",
        "extractor_version",
        "parse_error",
    )
    _SKIP = {"hubfile_id", "extracted_at", "extractor_version", "parse_error"}
    # The keys of a row: no metric column may take their names.
    _KEYS = {"schema_version", "relative_path"}

    def columns(self) -> list[str]:
        metric_cols = [
            c.name
            for c in HubfileMetrics.__table__.columns
            if c.name not in self._SKIP | self._KEYS
        ]
        return [*self.BASE_COLUMNS, *metric_cols]

    def rows(self):
        """One dict per model of a published dataset that has a metrics row,
        streamed via ``yield_per`` so a large corpus never sits in memory.
        Only public datasets (dataset's access policy): the export is
        public, and it listed the titles and the metrics of everybody's
        drafts (UV-12)."""
        from splent_io.splent_feature_dataset.access import DatasetAccessPolicy
        from splent_io.splent_feature_dataset.models import DataSet, DSMetaData
        from splent_io.splent_feature_hubfile.models import Hubfile

        metric_cols = [c for c in self.columns() if c not in self.BASE_COLUMNS]
        query = (
            db.session.query(HubfileMetrics, Hubfile, DataSet, DSMetaData)
            .join(Hubfile, Hubfile.id == HubfileMetrics.hubfile_id)
            .join(DataSet, DataSet.id == Hubfile.dataset_id)
            .join(DSMetaData, DSMetaData.id == DataSet.ds_meta_data_id)
            .filter(DatasetAccessPolicy.public_clause())
            .order_by(HubfileMetrics.hubfile_id)
        )
        for metrics, hubfile, dataset, meta in query.yield_per(500):
            row = {
                "schema_version": self.SCHEMA_VERSION,
                "hubfile_id": metrics.hubfile_id,
                "hubfile_name": hubfile.name,
                "relative_path": hubfile.relative_path,
                "dataset_id": dataset.id,
                "dataset_title": meta.title,
                "dataset_doi": meta.dataset_doi,
                "extracted_at": (
                    metrics.extracted_at.isoformat() if metrics.extracted_at else None
                ),
                "extractor_version": metrics.extractor_version,
                "parse_error": metrics.parse_error,
            }
            for col in metric_cols:
                row[col] = getattr(metrics, col)
            yield row


def register(slots) -> None:
    """Fill statistics' slots (``slots`` is its slots module)."""
    export = CorpusExport()
    slots.register_section(
        "corpus", corpus, "hooks/factlabel_statistics_corpus.html", order=50
    )
    slots.register_export(
        "corpus",
        _l("Corpus metrics"),
        export.columns,
        export.rows,
        filename="corpus-metrics",
        order=10,
    )
