"""Fact labels are computed one at a time, each in a child process with a
time and a memory limit (analysis.py)."""

import json
import threading
import time
from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from flask import Flask

from splent_io.splent_feature_factlabel import analysis, hooks, services

PIZZA = "features\n    Pizza\n        mandatory\n            Dough\n        optional\n            Cheese\n"


class Storage:
    """The analysis reads the file's readable copy (hubfile's READABLE), or
    the file itself when it has none."""

    @contextmanager
    def readable_file(self, hubfile):
        yield "model.uvl"


HUBFILE = SimpleNamespace(
    name="model.uvl",
    get_dataset=lambda: SimpleNamespace(get_zenodo_metadata=lambda: {"year": 2024}),
)


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(services, "StorageService", Storage)
    app = Flask(__name__)
    app.config.update(FACTLABEL_ANALYSIS_TIMEOUT=30, FACTLABEL_ANALYSIS_MEMORY_MB=512)
    return app


def _characterize(app):
    with app.app_context():
        return services.FactlabelService.get_characterization(
            object.__new__(services.FactlabelService), HUBFILE
        )


def test_two_threads_never_analyse_at_the_same_time(app, monkeypatch):
    running, peak = [0], [0]
    guard = threading.Lock()

    def isolated(func, *args, timeout, memory_mb):
        with guard:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        time.sleep(0.05)
        with guard:
            running[0] -= 1
        return {}

    monkeypatch.setattr(services, "run_isolated", isolated)
    threads = [threading.Thread(target=_characterize, args=(app,)) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert peak[0] == 1


def test_the_analysis_runs_isolated_within_the_products_limits(app, monkeypatch):
    seen = {}

    def isolated(func, *args, timeout, memory_mb):
        seen.update(func=func, args=args, timeout=timeout, memory_mb=memory_mb)
        return {"metadata": {}}

    monkeypatch.setattr(services, "run_isolated", isolated)
    _characterize(app)

    assert seen["func"] is analysis.characterize
    assert seen["args"][0] == "model.uvl"
    assert seen["args"][2]["name"] == "model.uvl" and seen["args"][2]["year"] == 2024
    assert (seen["timeout"], seen["memory_mb"]) == (30, 512)


def test_the_characterization_reads_a_model_and_its_metadata(tmp_path):
    model = tmp_path / "pizza.uvl"
    model.write_text(PIZZA)
    label = analysis.characterize(str(model), True, {"name": "pizza.uvl", "year": 2024})
    text = label if isinstance(label, str) else json.dumps(label)
    assert "pizza.uvl" in text


def test_a_model_that_could_not_be_analysed_is_said_so():
    stored = SimpleNamespace(
        factlabel_json=json.dumps(analysis.unreadable("IsolatedTimeout"))
    )
    hubfile = SimpleNamespace(factlabel=stored, id=1, name="big.uvl")
    with pytest.raises(services.InvalidFactlabel):
        object.__new__(services.FactlabelService).parse_factlabel(hubfile)


def test_the_workbench_tells_a_model_that_could_not_be_analysed(monkeypatch):
    stored = SimpleNamespace(
        factlabel_json=json.dumps(analysis.unreadable("IsolatedMemoryError"))
    )
    hubfile = SimpleNamespace(factlabel=stored)
    monkeypatch.setattr(
        services.FactlabelService, "external_url", staticmethod(lambda h: "x")
    )
    content = hooks.workbench_content(hubfile)
    assert content["factlabel"] is None
    assert content["factlabel_ready"] is False
    assert content["factlabel_unreadable"] is True
