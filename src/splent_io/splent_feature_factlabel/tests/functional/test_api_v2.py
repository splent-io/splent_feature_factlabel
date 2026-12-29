"""The fact labels in API v2 (api_v2.py): a file's and a dataset's, by the
ids v2 names them by, read as their dataset is, with an ETag, and
problem+json for what is not there."""

import pytest
from splent_framework.db import db

from splent_io.splent_feature_factlabel.models import HubfileMetrics

PIZZA = "features\n    Pizza\n        optional\n            Cheese\n"
PROBLEM = "application/problem+json"


@pytest.fixture(autouse=True)
def _api_v2(test_client):
    """API v2 is dataset_api's, which is optional."""
    if "dataset_api" not in test_client.application.blueprints:
        pytest.skip("the app has no dataset_api")


def _published_file(test_client, make_user, make_dataset, make_hubfile, doi):
    with test_client.application.app_context():
        dataset = make_dataset(make_user(), doi=doi)
        hubfile = make_hubfile(dataset, name="pizza.uvl", content=PIZZA)
        return dataset.public_id, hubfile.id


def test_a_files_label_is_its_models(
    test_client, make_user, make_dataset, make_hubfile
):
    _, file_id = _published_file(
        test_client, make_user, make_dataset, make_hubfile, "10.1234/v2label"
    )

    response = test_client.get(f"/api/v2/files/{file_id}/fact-label")

    assert response.status_code == 200
    names = [e["value"] for e in response.get_json()["metadata"] if e["name"] == "Name"]
    assert names == ["pizza.uvl"]
    again = test_client.get(
        f"/api/v2/files/{file_id}/fact-label",
        headers={"If-None-Match": response.headers["ETag"]},
    )
    assert again.status_code == 304


def test_a_label_of_a_draft_is_not_there_for_anyone_else(
    test_client, make_user, make_dataset, make_hubfile
):
    public_id, file_id = _published_file(
        test_client, make_user, make_dataset, make_hubfile, None
    )

    for url in (
        f"/api/v2/files/{file_id}/fact-label",
        f"/api/v2/datasets/{public_id}/fact-label",
    ):
        response = test_client.get(url)
        assert response.status_code == 404, url
        assert response.mimetype == PROBLEM


def test_a_datasets_label_names_it_by_its_public_id(
    test_client, make_user, make_dataset, make_hubfile
):
    public_id, file_id = _published_file(
        test_client, make_user, make_dataset, make_hubfile, "10.1234/v2whole"
    )
    with test_client.application.app_context():
        db.session.merge(
            HubfileMetrics(
                hubfile_id=file_id,
                extractor_version="t",
                features=2,
                leaf_features=1,
                cross_tree_constraints=0,
                depth_of_tree=1,
                feature_groups=0,
                satisfiable=True,
                dead_features=0,
                false_optional_features=0,
                configurations=2.0,
                configurations_is_upper_bound=False,
            )
        )
        db.session.commit()

    response = test_client.get(f"/api/v2/datasets/{public_id}/fact-label")

    assert response.status_code == 200
    body = response.get_json()
    assert body["dataset"]["id"] == public_id
    assert body["models"]["analysed"] == 1
    assert body["links"]["dataset"].endswith(f"/api/v2/datasets/{public_id}")


def test_an_unknown_file_is_a_404_problem(test_client):
    response = test_client.get("/api/v2/files/999999/fact-label")

    assert response.status_code == 404
    assert response.get_json()["code"] == "not_found"
