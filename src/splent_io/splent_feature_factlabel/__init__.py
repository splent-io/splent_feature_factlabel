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
    # A number of configurations in the dataset's fact label (1.3 × 10¹²).
    from splent_io.splent_feature_factlabel.dataset_label import format_configurations

    app.add_template_filter(format_configurations, "configurations")
    _register_facets()
    _register_dashboard()


def _register_facets():
    """What the search narrows models and datasets by (the framework's search
    registry, which explore and the search feature read), from each model's
    fact label: its UVL language level, its size and structure, what the
    analysis found and its variability (facets.py)."""
    from splent_framework.search import (
        BOOLEAN_FACET,
        LOG_RANGE,
        RANGE,
        TERMS,
        boolean,
        integer,
        keyword,
        number,
        register_search_facet,
        register_search_field,
    )

    from splent_io.splent_feature_factlabel import facets

    register_search_field(
        "dataset", "number_of_features", integer(), batch=facets.features_in_batch
    )
    register_search_field(
        "hubfile", "number_of_features", integer(), batch=facets.features_of_batch
    )

    kinds = {
        "uvl_level": keyword(),
        "group_kinds": keyword(),
        "cross_tree_constraints": integer(),
        "depth": integer(),
        "satisfiable": boolean(),
        "has_dead_features": boolean(),
        "has_false_optional": boolean(),
        "configurations": number(),
        "variability": integer(),
        "homogeneity": integer(),
    }
    of_datasets = set(kinds) - {"variability", "homogeneity"}
    for name, kind in kinds.items():
        register_search_field("hubfile", name, kind, batch=facets.file_field(name))
        if name in of_datasets:
            register_search_field(
                "dataset", name, kind, batch=facets.dataset_field(name)
            )

    language = _l("UVL language")
    structure = _l("Size and structure")
    analysis = _l("Analysis")
    variability = _l("Variability")
    register_search_facet(
        "uvl_level",
        _l("Language level"),
        field="uvl_level",
        kind=TERMS,
        group=language,
        order=100,
        labels=facets.LEVELS,
        help=_l("The UVL levels a model uses, or a dataset's models."),
    )
    register_search_facet(
        "features",
        _l("Number of features"),
        field="number_of_features",
        kind=RANGE,
        group=structure,
        order=110,
    )
    register_search_facet(
        "cross_tree_constraints",
        _l("Cross-tree constraints"),
        field="cross_tree_constraints",
        kind=RANGE,
        group=structure,
        order=125,
    )
    register_search_facet(
        "depth",
        _l("Depth of the tree"),
        field="depth",
        kind=RANGE,
        group=structure,
        order=126,
    )
    register_search_facet(
        "group_kinds",
        _l("Kinds of group"),
        field="group_kinds",
        kind=TERMS,
        group=structure,
        order=127,
        labels=facets.GROUPS,
    )
    register_search_facet(
        "satisfiable",
        _l("Satisfiable"),
        field="satisfiable",
        kind=BOOLEAN_FACET,
        group=analysis,
        order=130,
    )
    register_search_facet(
        "dead_features",
        _l("With dead features"),
        field="has_dead_features",
        kind=BOOLEAN_FACET,
        group=analysis,
        order=131,
    )
    register_search_facet(
        "false_optional",
        _l("With false optional features"),
        field="has_false_optional",
        kind=BOOLEAN_FACET,
        group=analysis,
        order=132,
    )
    register_search_facet(
        "configurations",
        _l("Configurations"),
        field="configurations",
        kind=LOG_RANGE,
        group=analysis,
        order=133,
        labels={
            "0": "0",
            "1": "1–9",
            "10": "10–99",
            "100": "100–999",
            "1k": "1,000–9,999",
            "10k": "10⁴–10⁶",
            "1M": "10⁶–10⁹",
            "1G": "10⁹–10¹²",
            "1T": _l("More than 10¹²"),
        },
    )
    register_search_facet(
        "variability",
        _l("Total variability (%)"),
        field="variability",
        kind=RANGE,
        sources=("hubfile",),
        group=variability,
        order=150,
    )
    register_search_facet(
        "homogeneity",
        _l("Homogeneity (%)"),
        field="homogeneity",
        kind=RANGE,
        sources=("hubfile",),
        group=variability,
        order=151,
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
