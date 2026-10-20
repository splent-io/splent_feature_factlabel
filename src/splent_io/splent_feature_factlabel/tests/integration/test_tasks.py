"""Fact labels computed for real (fmfactlabel) against a real database."""

import json

from click.testing import CliRunner
from splent_framework.db import db

from splent_io.splent_feature_factlabel.models import FactLabel, HubfileMetrics
from splent_io.splent_feature_factlabel.tasks import (
    compute_factlabel,
    compute_factlabels,
)
from splent_io.splent_feature_hubfile.models import Hubfile

PIZZA = """features
    Pizza
        mandatory
            Dough
        optional
            Cheese
            Ham
constraints
    Ham => Cheese
"""


def _name(label):
    """The model name of a fact label: its metadata section is a list."""
    return next(e["value"] for e in label["metadata"] if e["name"] == "Name")


def test_a_new_hubfile_gets_its_fact_label_after_the_commit(
    clean_database, storage, make_user, make_dataset, make_hubfile
):
    # TESTING runs it in place, once the hubfile row is committed.
    hubfile = make_hubfile(make_dataset(make_user()), name="pizza.uvl", content=PIZZA)

    label = db.session.get(FactLabel, hubfile.id)
    assert label is not None
    assert _name(json.loads(label.factlabel_json)) == "pizza.uvl"
    metrics = db.session.get(HubfileMetrics, hubfile.id)
    assert metrics.parse_error is None
    assert metrics.features == 4
    assert metrics.cross_tree_constraints == 1


def test_the_light_label_is_the_one_kept_and_metrics_come_from_the_full_one(
    clean_database, storage, make_user, make_dataset, make_hubfile
):
    hubfile = make_hubfile(make_dataset(make_user()), name="pizza.uvl", content=PIZZA)
    db.session.query(FactLabel).delete()
    db.session.query(HubfileMetrics).delete()
    db.session.commit()

    compute_factlabels(hubfile.id)

    stored = json.loads(db.session.get(FactLabel, hubfile.id).factlabel_json)
    light_only = json.loads(json.dumps(stored))
    compute_factlabel(hubfile.id)  # the full one, for comparison
    full = json.loads(db.session.get(FactLabel, hubfile.id).factlabel_json)
    assert len(json.dumps(light_only)) <= len(json.dumps(full))
    assert db.session.get(HubfileMetrics, hubfile.id).satisfiable is True


def test_an_unknown_hubfile_is_ignored(clean_database):
    compute_factlabel(12345)
    assert FactLabel.query.count() == 0


def test_deleting_a_hubfile_deletes_its_label_and_metrics(
    clean_database, storage, make_user, make_dataset, make_hubfile
):
    hubfile = make_hubfile(make_dataset(make_user()), name="pizza.uvl", content=PIZZA)

    db.session.delete(db.session.get(Hubfile, hubfile.id))
    db.session.commit()

    assert FactLabel.query.count() == 0
    assert HubfileMetrics.query.count() == 0


def test_commands_report_and_generate(
    clean_database, storage, make_user, make_dataset, make_hubfile, test_app
):
    from splent_io.splent_feature_factlabel.commands import (
        generate,
        metrics_status,
        pending,
    )

    hubfile = make_hubfile(make_dataset(make_user()), name="pizza.uvl", content=PIZZA)
    db.session.query(FactLabel).filter_by(hubfile_id=hubfile.id).delete()
    db.session.commit()
    runner = CliRunner()

    assert "1 hubfiles pending" in runner.invoke(pending).output
    result = runner.invoke(generate)
    assert "Computed 1 FactLabels" in result.output, result.output
    assert "No pending FactLabels" in runner.invoke(pending).output
    assert "Metrics rows total:       1" in runner.invoke(metrics_status).output


def test_a_label_another_run_wrote_meanwhile_is_updated_not_duplicated(
    clean_database, storage, make_user, make_dataset, make_hubfile, monkeypatch
):
    """The seeder and the task a new hubfile dispatches computed the same label
    at once: both found no row, both inserted, and the second failed."""
    from splent_io.splent_feature_factlabel import tasks

    hubfile = make_hubfile(make_dataset(make_user()), name="pizza.uvl", content=PIZZA)
    assert db.session.get(FactLabel, hubfile.id) is not None  # the other run's row

    real_get = db.session.get
    misses = []

    def get_missing_once(model, key, *args, **kwargs):
        if model is FactLabel and not misses:
            misses.append(key)
            return None  # as it looked before the other run committed
        return real_get(model, key, *args, **kwargs)

    monkeypatch.setattr(db.session, "get", get_missing_once)
    tasks._store(hubfile.id, '{"from": "the second run"}')
    monkeypatch.undo()

    assert misses == [hubfile.id]
    assert db.session.get(FactLabel, hubfile.id).factlabel_json == (
        '{"from": "the second run"}'
    )
