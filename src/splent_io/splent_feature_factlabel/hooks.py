"""Template hooks for splent_feature_factlabel.

uvlhub's file workbench showed the FM Fact Label of the open model beside its
UVL. Here it goes into the room the hubfile feature leaves for it:

- hubfile.workbench.views: the Fact label, a tab beside the model's code,
  the width of the workbench, with its display options, its SVG and the
  FactLabel app among the buttons it has while it is open,
- hubfile.workbench.content: the label (and its FactLabel link) in the JSON
  the workbench fetches for each model,
- dataset.view.scripts: d3, the drawing bundle, the metric modal and the
  wiring to the workbench events (after hubfile's own scripts).
"""

import json

from flask import render_template
from flask_babel import gettext as _

from splent_framework.hooks.template_hooks import register_template_hook


def view(selected_file):
    """The Fact label of the open model, a view of hubfile's workbench."""
    return {
        "key": "factlabel",
        "label": _("Fact label"),
        "panel": render_template(
            "hooks/factlabel_panel.html", selected_file=selected_file
        ),
        "actions": render_template(
            "hooks/factlabel_actions.html", selected_file=selected_file
        ),
    }


def workbench_content(hubfile):
    from splent_io.splent_feature_factlabel.analysis import is_unreadable
    from splent_io.splent_feature_factlabel.services import FactlabelService

    factlabel = None
    stored = getattr(hubfile, "factlabel", None)
    if stored and stored.factlabel_json:
        try:
            factlabel = json.loads(stored.factlabel_json)
        except Exception:
            factlabel = None
    unreadable = is_unreadable(factlabel)
    if unreadable:
        factlabel = None
    return {
        "factlabel": factlabel,
        "factlabel_ready": factlabel is not None,
        "factlabel_unreadable": unreadable,
        "factlabel_external_url": FactlabelService.external_url(hubfile),
    }


def scripts(dataset):
    if not dataset.files():
        return ""
    return render_template("hooks/factlabel_modal.html") + render_template(
        "hooks/factlabel_scripts.html"
    )


def dataset_section(dataset):
    """The fact label of the whole dataset, under its files, once one of its
    models has been analysed (dataset_label.py)."""
    from splent_io.splent_feature_factlabel.dataset_label import label_of

    label = label_of(dataset)
    if label is None:
        return ""
    from splent_io.splent_feature_factlabel.facets import LEVELS

    return render_template(
        "hooks/factlabel_dataset_section.html",
        label=label,
        dataset=dataset,
        language_names=LEVELS,
    )


register_template_hook("hubfile.workbench.views", view)
register_template_hook("dataset.view.sections", dataset_section)
register_template_hook("hubfile.workbench.content", workbench_content)
register_template_hook("dataset.view.scripts", scripts, order=110)
