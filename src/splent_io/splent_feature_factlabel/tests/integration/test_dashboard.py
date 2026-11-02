"""What factlabel adds to statistics' dashboard (dashboard.py): the
characterisation of the corpus, its export one row per model (UV-12), and
how both go into statistics' slots when the product has them."""

import csv
import io
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from splent_framework.db import db

from splent_io.splent_feature_factlabel import dashboard
from splent_io.splent_feature_factlabel.models import HubfileMetrics


def _metrics(hubfile, **values):
    """The metrics a full fact label leaves, whatever the test's run made."""
    db.session.merge(
        HubfileMetrics(hubfile_id=hubfile.id, extractor_version="1", **values)
    )
    db.session.commit()


def _context(*shown):
    return SimpleNamespace(shown_ids=[dataset.id for dataset in shown])


@pytest.fixture
def corpus(clean_database, storage, make_user, make_dataset, make_hubfile):
    """A published dataset with three analysed models, and a draft with one."""
    user = make_user()
    published = make_dataset(user, title='=HYPERLINK("http://evil/","x")')
    draft = make_dataset(user, doi=None, title="Secret draft")
    with patch("splent_io.splent_feature_hubfile.tasks.run_task"):
        for i, features in enumerate((10, 20, 30)):
            _metrics(
                make_hubfile(published, name=f"m{i}.uvl"),
                features=features,
                cross_tree_constraints=i,
                depth_of_tree=i + 1,
                satisfiable=True,
                requires_constraints=1,
                configurations=float(2**features),
                configurations_is_upper_bound=False,
            )
        _metrics(make_hubfile(draft, name="secret.uvl"), features=99)
    return SimpleNamespace(published=published, draft=draft)


def test_the_corpus_counts_the_models_of_the_versions_shown(corpus):
    section = dashboard.corpus(_context(corpus.published))

    assert section["total_hubfiles"] == 3
    assert section["metrics_ok"] == 3
    assert section["summary_features"]["count"] == 3
    assert section["summary_features"]["max"] == 30.0
    assert section["satisfiable_count"] == 3 and section["satisfiable_pct"] == 100.0
    assert ["Requires", 3] in section["constraint_types"]
    assert len(section["top_by_features"]) == 3
    top = section["top_by_features"][0]
    assert top["value"] == 30
    # The model by its own name, and what it belongs to apart, so that neither
    # pushes the other out of a row.
    assert top["title"].endswith(".uvl") and " · " not in top["title"]
    assert top["detail"]
    assert "secret.uvl" not in json.dumps(section)
    # Plain data, which the dashboard caches as JSON.
    assert json.loads(json.dumps(section)) == section


def test_an_empty_corpus_says_nothing(clean_database):
    section = dashboard.corpus(_context())

    assert section["total_hubfiles"] == 0
    assert section["summary_features"]["count"] == 0
    assert sum(section["features_histogram"]["counts"]) == 0


def test_the_export_lists_every_public_model_and_no_draft(corpus):
    export = dashboard.CorpusExport()
    rows = list(export.rows())

    assert sorted(row["hubfile_name"] for row in rows) == ["m0.uvl", "m1.uvl", "m2.uvl"]
    assert all(row["schema_version"] == "1" for row in rows)
    assert all(row["dataset_doi"] == "10.1234/test1" for row in rows)
    assert {"relative_path", "features"} <= set(export.columns())
    assert export.columns()[:3] == ["schema_version", "hubfile_id", "hubfile_name"]


def test_a_withdrawn_dataset_leaves_the_export(corpus):
    corpus.published.status = "withdrawn"
    db.session.commit()

    assert list(dashboard.CorpusExport().rows()) == []


def test_the_summaries_and_the_buckets():
    summary = dashboard.summarize([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
    assert (summary.count, summary.min, summary.max, summary.mean) == (
        10,
        1.0,
        10.0,
        5.5,
    )
    assert dashboard.summarize([]).mean is None

    buckets = [("low", 0, 10), ("high", 10, None)]
    assert dashboard.bucket([1, 5, 10, 20], buckets) == {
        "labels": ["low", "high"],
        "counts": [2, 2],
    }
    assert dashboard.linear_bucket([0, 1, 1, 5, 20], max_bucket=3)["counts"] == [
        1,
        2,
        0,
        2,
    ]
    assert dashboard.format_top_value(1024) == 1024
    assert dashboard.format_top_value(1e20) == "1.00e+20"


def test_factlabel_fills_the_slots_it_is_given():
    registered = {}
    slots = SimpleNamespace(
        register_section=lambda key, build, template, **kw: registered.update(
            section=(key, build, template)
        ),
        register_export=lambda key, label, columns, rows, **kw: registered.update(
            export=(key, kw["filename"])
        ),
    )

    dashboard.register(slots)

    assert registered["section"][:1] == ("corpus",)
    assert registered["section"][1] is dashboard.corpus
    assert registered["export"] == ("corpus", "corpus-metrics")


# ── With statistics' slots, through its routes ───────────────────────────────


@pytest.fixture
def statistics(test_client):
    slots = pytest.importorskip("splent_io.splent_feature_statistics.slots")
    if "statistics" not in test_client.application.blueprints:
        pytest.skip("the product has no statistics")
    if slots.get_export("corpus") is None:
        pytest.skip("this statistics has none of factlabel's slots")
    return test_client


def test_the_frozen_exports_serve_the_corpus(statistics, corpus):
    with statistics.get("/statistics/export.csv") as response:
        body = response.get_data(as_text=True)
    [*rows] = csv.DictReader(io.StringIO(body))

    assert len(rows) == 3
    # A title a spreadsheet would run as a formula is text (UV-12).
    assert rows[0]["dataset_title"] == '\'=HYPERLINK("http://evil/","x")'
    assert "secret.uvl" not in body


def test_the_dashboard_draws_the_corpus(statistics, corpus):
    body = statistics.get("/statistics").get_data(as_text=True)

    assert "Corpus characterisation" in body
    assert 'data-statistics-chart="featuresHistChart-spec"' in body
