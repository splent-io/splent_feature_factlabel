"""The number of features of a model, which explore's search narrows by
when the product has explore (its facet registry)."""

import pytest
from splent_framework.db import db

from splent_io.splent_feature_factlabel.facets import features_in, features_of
from splent_io.splent_feature_factlabel.models import HubfileMetrics

PIZZA = """features
    Pizza
        optional
            Cheese
"""


def _with_features(hubfile, features):
    """The metrics a full fact label leaves, whatever the test's run made."""
    db.session.merge(
        HubfileMetrics(hubfile_id=hubfile.id, extractor_version="t", features=features)
    )
    db.session.commit()


def test_the_features_of_a_model_and_of_its_dataset(
    clean_database, storage, make_user, make_dataset, make_hubfile
):
    dataset = make_dataset(make_user())
    first = make_hubfile(dataset, name="a.uvl", content=PIZZA)
    second = make_hubfile(dataset, name="b.uvl", content=PIZZA)
    _with_features(first, 4)
    _with_features(second, 6)

    assert features_of(first) == 4
    assert features_in(dataset) == 10


def test_a_model_without_its_metrics_counts_none(
    clean_database, storage, make_user, make_dataset
):
    dataset = make_dataset(make_user())

    assert features_in(dataset) == 0


def test_explore_offers_the_facet_when_the_product_has_it(test_app):
    if "explore" not in test_app.blueprints:
        pytest.skip("the product has no explore")
    facets = pytest.importorskip("splent_io.splent_feature_explore.facets")
    if not hasattr(facets, "get_facet"):
        pytest.skip("this explore has no facet registry")

    facet = facets.get_facet("features")

    assert facet.field == "number_of_features"
    assert facet.dataset_value is features_in
    assert facet.hubfile_value is features_of
