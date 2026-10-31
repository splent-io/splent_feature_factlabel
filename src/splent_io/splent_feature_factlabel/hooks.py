"""Template hooks for splent_feature_factlabel.

uvlhub's file workbench showed the FM Fact Label of the open model beside its
UVL. Here it goes into the room the hubfile feature leaves for it:

- hubfile.workbench.side_panel: the Fact Label panel,
- hubfile.workbench.content: the label (and its FactLabel link) in the JSON
  the workbench fetches for each model,
- dataset.view.scripts: d3, the drawing bundle, the metric modal and the
  wiring to the workbench events (after hubfile's own scripts).
"""

import json

from flask import render_template

from splent_framework.hooks.template_hooks import register_template_hook


def side_panel(selected_file):
    return render_template("hooks/factlabel_panel.html", selected_file=selected_file)


def workbench_content(hubfile):
    from splent_io.splent_feature_factlabel.services import FactlabelService

    factlabel = None
    stored = getattr(hubfile, "factlabel", None)
    if stored and stored.factlabel_json:
        try:
            factlabel = json.loads(stored.factlabel_json)
        except Exception:
            factlabel = None
    return {
        "factlabel": factlabel,
        "factlabel_ready": factlabel is not None,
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


register_template_hook("hubfile.workbench.side_panel", side_panel)
register_template_hook("dataset.view.sections", dataset_section)
register_template_hook("hubfile.workbench.content", workbench_content)
register_template_hook("dataset.view.scripts", scripts, order=110)
