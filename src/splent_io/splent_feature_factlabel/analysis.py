"""The characterization of a model, run in a process of its own.

What a model costs to analyse depends on the model, and one of twenty
megabytes took nineteen minutes and 1.45 GB inside the web process. It runs
in a child (splent_framework.tasks.isolated) with FACTLABEL_ANALYSIS_TIMEOUT
seconds and FACTLABEL_ANALYSIS_MEMORY_MB megabytes; past either the model is
recorded as one that could not be analysed (``UNREADABLE``), and the label
says so instead of waiting for ever.
"""

from __future__ import annotations

#: The key of the label stored for a model that could not be analysed.
UNREADABLE = "unreadable"


def characterize(path: str, light_fact_label: bool, metadata: dict) -> dict:
    """The fact label of the model at ``path``, with ``metadata`` (name,
    description, authors, year, tags, reference, domains) filled in. Runs in
    the child, so it imports what it needs itself."""
    from fmfactlabel import FMCharacterization

    from splent_io.splent_feature_factlabel import _flamapy_patches

    _flamapy_patches.apply()
    characterization = FMCharacterization.from_path(
        path, light_fact_label=light_fact_label
    )
    for name, value in metadata.items():
        setattr(characterization.metadata, name, value)
    return characterization.to_json()


def unreadable(reason: str) -> dict:
    """What is stored for a model that could not be analysed, and why."""
    return {UNREADABLE: reason}


def is_unreadable(label) -> bool:
    return isinstance(label, dict) and UNREADABLE in label
