from splent_framework.blueprints.base_blueprint import create_blueprint
from splent_framework.services.service_locator import register_service

from splent_io.splent_feature_factlabel.services import FactlabelService

factlabel_bp = create_blueprint(__name__)


def init_feature(app):
    register_service(app, "FactlabelService", FactlabelService)
    # The FactLabel URL is a UVL-domain concern; expose it to templates without
    # the generic hubfile model knowing about it.
    app.add_template_global(FactlabelService.external_url, name="factlabel_url")


def inject_context_vars(app):
    return {}
