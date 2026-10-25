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
    """What explore's page can narrow by: the number of features of a
    dataset's models, and of each model. explore is optional, and a release
    of it older than its facet registry (0.4.0) read the metrics itself."""
    try:
        explore = importlib.import_module("splent_io.splent_feature_explore.facets")
    except ImportError:
        return
    from splent_io.splent_feature_factlabel.facets import features_in, features_of

    explore.register_facet(
        "features",
        _l("Number of features"),
        field="number_of_features",
        dataset_value=features_in,
        hubfile_value=features_of,
        order=10,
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
