import logging
import uuid

from flask import jsonify, make_response, request

from splent_framework.services.service_locator import service_proxy

from splent_io.splent_feature_factlabel import factlabel_bp
from splent_io.splent_feature_factlabel.services import (
    FactlabelNotReady,
    FactlabelService,
    InvalidFactlabel,
)

logger = logging.getLogger(__name__)

VIEW_COOKIE = "view_cookie"
VIEW_COOKIE_MAX_AGE = 60 * 60 * 24 * 365 * 2  # two years

factlabel_service = FactlabelService()
hubfile_service = service_proxy("HubfileService")
# Who may read a dataset, and so the labels of its files (DS-2).
dataset_access = service_proxy("DatasetAccessPolicy")


@factlabel_bp.route("/factlabel/view/<int:file_id>", methods=["GET"])
def view_factlabel(file_id):
    hubfile = hubfile_service.get_or_404(file_id)
    # The label describes the model, so it is read by whoever may read the
    # file, and a 404 for anyone else: dataset's access policy (DS-2).
    dataset_access.readable_or_404(hubfile.dataset)

    try:
        content = factlabel_service.parse_factlabel(hubfile)
    except FactlabelNotReady as exc:
        return jsonify({"success": False, "error": str(exc)}), 404
    except InvalidFactlabel as exc:
        return jsonify({"success": False, "error": str(exc)}), 500

    incoming_cookie = request.cookies.get(VIEW_COOKIE)
    user_cookie = incoming_cookie or str(uuid.uuid4())
    factlabel_service.record_view(hubfile, user_cookie)

    response = jsonify({"success": True, "content": content})
    if not incoming_cookie:
        response = make_response(response)
        response.set_cookie(VIEW_COOKIE, user_cookie, max_age=VIEW_COOKIE_MAX_AGE)
    return response


@factlabel_bp.route("/factlabel/dataset/<int:dataset_id>.json", methods=["GET"])
def dataset_label(dataset_id):
    """The fact label of a whole dataset (dataset_label.py), as JSON, for
    whoever may read the dataset and a 404 for anyone else (DS-2).
    ?download=1 gives it as a file."""
    from splent_io.splent_feature_factlabel.dataset_label import label_of

    dataset = service_proxy("DataSetService").get_or_404(dataset_id)
    dataset_access.readable_or_404(dataset)
    label = label_of(dataset)
    if label is None:
        return jsonify(
            {
                "success": False,
                "error": "No model of this dataset has been analysed yet.",
            }
        ), 404
    response = jsonify(label)
    if request.args.get("download"):
        response.headers["Content-Disposition"] = (
            f'attachment; filename="factlabel_dataset_{dataset_id}.json"'
        )
    return response


def serves_api_v2() -> bool:
    """Whether the fact labels are in API v2 (api_v2.py): in a product with
    dataset_api, whose API v2 they stand on."""
    import importlib.util

    from splent_framework.refinement.registry import get_registry

    features = get_registry().features
    if features:
        return "splent_feature_dataset_api" in features
    try:
        return (
            importlib.util.find_spec("splent_io.splent_feature_dataset_api") is not None
        )
    except (ImportError, ValueError):
        return False


def serve_api_v2(state) -> None:
    """api_v2.py's routes, added as each app registers factlabel_bp, when
    the product serves API v2."""
    if not serves_api_v2():
        return
    from splent_io.splent_feature_factlabel import api_v2

    api_v2.register(state)


factlabel_bp.record(serve_api_v2)
