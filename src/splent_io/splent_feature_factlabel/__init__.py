import importlib

from flask_babel import lazy_gettext as _l
from splent_framework.blueprints.base_blueprint import create_blueprint
from splent_framework.services.service_locator import register_service

from splent_io.splent_feature_factlabel.services import FactlabelService

factlabel_bp = create_blueprint(__name__)


def init_feature(app):
    register_service(app, "FactlabelService", FactlabelService)
    # The FactLabel URL is a UVL-domain concern; expose it to templates without
    # the generic hubfile model knowing about it.
    app.add_template_global(FactlabelService.external_url, name="factlabel_url")
    _register_facets()
    _register_dashboard()


def _register_facets():
    """What the search narrows by (the framework's search registry, which
    explore and the search feature read): the number of features of each
    model, and of a dataset's models together."""
    from splent_framework.search import (
        RANGE,
        integer,
        register_search_facet,
        register_search_field,
    )

    from splent_io.splent_feature_factlabel.facets import features_in, features_of

    register_search_field("dataset", "number_of_features", integer(), value=features_in)
    register_search_field("hubfile", "number_of_features", integer(), value=features_of)
    register_search_facet(
        "features",
        _l("Number of features"),
        field="number_of_features",
        kind=RANGE,
        group=_l("Models"),
        order=110,
    )


def _register_dashboard():
    """The characterisation of the corpus and the export of its metrics, in
    statistics' dashboard. statistics is optional, and a release of it older
    than its slots (0.5.0) read these tables itself."""
    try:
        slots = importlib.import_module("splent_io.splent_feature_statistics.slots")
    except ImportError:
        return
    from splent_io.splent_feature_factlabel import dashboard

    dashboard.register(slots)


def inject_context_vars(app):
    return {}
