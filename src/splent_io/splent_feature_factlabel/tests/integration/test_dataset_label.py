"""The fact label of a whole dataset: what the labels of its models say
together, as JSON and under the dataset's files."""

from splent_framework.db import db

from splent_io.splent_feature_factlabel.dataset_label import (
    SCHEMA,
    format_configurations,
    label_of,
)
from splent_io.splent_feature_factlabel.models import HubfileMetrics

PIZZA = """features
    Pizza
        optional
            Cheese
"""


def _metrics(hubfile, **values):
    base = dict(
        hubfile_id=hubfile.id,
        extractor_version="t",
        features=10,
        leaf_features=7,
        cross_tree_constraints=2,
        depth_of_tree=2,
        feature_groups=1,
        alternative_groups=1,
        or_groups=0,
        cardinality_groups=0,
        arithmetic_constraints=0,
        aggregation_constraints=0,
        multi_features=0,
        typed_features=0,
        satisfiable=True,
        dead_features=0,
        false_optional_features=0,
        configurations=24.0,
        configurations_is_upper_bound=False,
        total_variability=0.1,
        homogeneity=0.5,
    )
    base.update(values)
    db.session.merge(HubfileMetrics(**base))
    db.session.commit()


def test_the_label_adds_up_its_models(
    clean_database, storage, make_user, make_dataset, make_hubfile
):
    dataset = make_dataset(make_user())
    first = make_hubfile(dataset, name="a.uvl", content=PIZZA)
    second = make_hubfile(dataset, name="b.uvl", content=PIZZA)
    third = make_hubfile(dataset, name="c.uvl", content=PIZZA)
    _metrics(first)
    _metrics(
        second,
        features=30,
        typed_features=2,
        satisfiable=False,
        dead_features=1,
        configurations=1e12,
        total_variability=0.3,
    )
    _metrics(third, parse_error="bad")

    label = label_of(dataset)

    assert label["schema"] == SCHEMA
    assert label["models"] == {"total": 3, "analysed": 2, "failed": 1, "pending": 0}
    assert label["language"] == {"boolean": 2, "type": 1}
    assert label["size"]["features"] == {
        "min": 10,
        "median": 20,
        "max": 30,
        "total": 40,
    }
    assert "total" not in label["size"]["depth"]
    assert (
        label["analysis"]["satisfiable"] == 1
        and label["analysis"]["unsatisfiable"] == 1
    )
    assert label["analysis"]["with_dead_features"] == 1
    assert label["analysis"]["configurations"]["max"] == 1e12
    assert label["variability"]["total_variability"] == {"mean": 20.0, "median": 20.0}


def test_no_label_until_a_model_is_analysed(
    clean_database, storage, make_user, make_dataset, make_hubfile
):
    dataset = make_dataset(make_user())
    assert label_of(dataset) is None

    hubfile = make_hubfile(dataset, name="a.uvl", content=PIZZA)
    HubfileMetrics.query.filter_by(hubfile_id=hubfile.id).delete()
    db.session.commit()

    assert label_of(dataset) is None


def test_configurations_read_as_a_person_takes_them_in():
    assert format_configurations(24.0) == "24"
    assert format_configurations(123456.0) == "123,456"
    assert format_configurations(1.3e12) == "1.3 × 10¹²"
    assert format_configurations(None) == ""


def test_the_label_is_json_and_a_section_of_the_dataset_page(
    test_client, clean_database, storage, make_user, make_dataset, make_hubfile
):
    with test_client.application.app_context():
        dataset = make_dataset(make_user())
        _metrics(make_hubfile(dataset, name="a.uvl", content=PIZZA))
        dataset_id = dataset.id

    answer = test_client.get(f"/factlabel/dataset/{dataset_id}.json")
    download = test_client.get(f"/factlabel/dataset/{dataset_id}.json?download=1")

    assert answer.status_code == 200 and answer.get_json()["schema"] == SCHEMA
    assert "attachment" in download.headers.get("Content-Disposition", "")
    assert test_client.get("/factlabel/dataset/999999.json").status_code == 404
    with test_client.application.test_request_context():
        from splent_io.splent_feature_factlabel.hooks import dataset_section

        with test_client.application.app_context():
            from splent_io.splent_feature_dataset.models import DataSet

            page = dataset_section(db.session.get(DataSet, dataset_id))
    assert "Dataset fact label" in page and "Download the JSON" in page
