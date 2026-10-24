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
