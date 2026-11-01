"""The fact labels in API v2: /api/v2/datasets/{public_id}/fact-label and
/api/v2/files/{id}/fact-label.

They stand on dataset_api's API v2: its resource layer loads the dataset by
its public id or the file by its id, checks the caller's token (a public
read needs none) and who may read it, and answers errors as problem+json.
So they are served in a product with dataset_api alone, added to this
blueprint as each app registers it (routes.serve_api_v2).

- A dataset's is dataset_label.py's, with ``dataset.id`` its public id, as
  v2 names a dataset, and its ``links``.
- A file's is the FM Fact Label of its model, the document fmfactlabel
  writes, as it is.

Each has an ETag, and 404 ``not_analysed`` while nothing has been analysed.
"""

from flask import jsonify
from splent_framework.api import Problem, conditional
from splent_framework.managers.csrf_manager import exempt

from splent_io.splent_feature_dataset.access import DatasetAccessPolicy

# API v2 is dataset_api's, an optional feature: routes.serve_api_v2 imports
# this module only in a product with it, and the guard tells the contract so.
try:
    from splent_io.splent_feature_dataset_api.scopes import READ
    from splent_io.splent_feature_dataset_api.v2 import docs as d
    from splent_io.splent_feature_dataset_api.v2.resource import (
        DATASET,
        FILE,
        api_v2,
        vary,
    )
    from splent_io.splent_feature_dataset_api.v2.schemas import link
except ImportError:
    pass
from splent_io.splent_feature_factlabel.dataset_label import SCHEMA, label_of
from splent_io.splent_feature_factlabel.services import (
    FactlabelNotReady,
    FactlabelService,
    InvalidFactlabel,
)

PREFIX = "/api/v2"
TAGS = ("Fact labels",)


def _answer(body: dict, dataset):
    public = DatasetAccessPolicy.is_public(dataset)
    return vary(conditional(jsonify(body), private=not public))


@api_v2(READ, DATASET, public=True)
def v2_dataset_fact_label(dataset):
    """The fact label of a whole dataset."""
    label = label_of(dataset)
    if label is None:
        raise Problem(
            404, "not_analysed", "No model of this dataset has been analysed yet."
        )
    label["dataset"]["id"] = dataset.public_id
    label["links"] = {
        "self": _self("v2_dataset_fact_label", public_id=dataset.public_id),
        "dataset": link("v2_dataset", public_id=dataset.public_id),
    }
    return _answer(label, dataset)


def _self(endpoint: str, **values) -> str:
    from flask import url_for

    return url_for(f"factlabel.{endpoint}", _external=True, **values)


v2_dataset_fact_label.openapi = d.operation(
    "The fact label of a whole dataset",
    scope=READ,
    public=True,
    tags=TAGS,
    description=f"""What the fact labels of its models say together: how many
    there are and were analysed, the UVL language levels, their size and
    structure, the analysis and their variability ({SCHEMA}).""",
    parameters=[d.PUBLIC_ID],
    responses={
        200: ("Its fact label", {"type": "object"}),
        304: "It has not changed since the ETag in If-None-Match",
        404: "No such dataset, one the caller may not read, or none of its "
        "models analysed yet (not_analysed)",
        **d.PUBLIC_REFUSALS,
    },
)


@api_v2(READ, FILE, public=True)
def v2_file_fact_label(file):
    """The FM Fact Label of a file's model."""
    try:
        label = FactlabelService().parse_factlabel(file)
    except FactlabelNotReady:
        raise Problem(
            404, "not_analysed", "The model of this file has not been analysed yet."
        ) from None
    except InvalidFactlabel:
        raise Problem(
            500, "invalid_fact_label", "The fact label of this file cannot be read."
        ) from None
    return _answer(label, file.dataset)


v2_file_fact_label.openapi = d.operation(
    "The FM Fact Label of a file's model",
    scope=READ,
    public=True,
    tags=TAGS,
    description="""The document fmfactlabel writes of the model: its
    metadata, metrics and analysis.""",
    parameters=[d.path_id("file_id", "The file")],
    responses={
        200: ("Its fact label", {"type": "object"}),
        304: "It has not changed since the ETag in If-None-Match",
        404: "No such file, one of a dataset the caller may not read, or its "
        "model not analysed yet (not_analysed)",
        **d.PUBLIC_REFUSALS,
    },
)


ROUTES = (
    (f"{PREFIX}/datasets/<public_id>/fact-label", v2_dataset_fact_label),
    (f"{PREFIX}/files/<int:file_id>/fact-label", v2_file_fact_label),
)


def register(state) -> None:
    """Add ROUTES to factlabel_bp as an app registers it, out of that app's
    CSRF check, as dataset_api's are."""
    for rule, view in ROUTES:
        state.add_url_rule(rule, view_func=view, methods=["GET"])
        exempt(view, app=state.app)
