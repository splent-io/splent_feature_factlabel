"""Fact label computation, run in the background (hubfile's run_task)."""

import json
import logging

from sqlalchemy.exc import IntegrityError

from splent_framework.db import db
from splent_framework.tasks.isolated import IsolatedFailed

from splent_io.splent_feature_factlabel.analysis import unreadable
from splent_io.splent_feature_factlabel.models import FactLabel
from splent_io.splent_feature_factlabel.repositories import (
    FactLabelRepository,
    ModelFileRepository,
)
from splent_io.splent_feature_factlabel.services import FactlabelService

logger = logging.getLogger(__name__)

FACTLABELS_TASK = "splent_io.splent_feature_factlabel.tasks.compute_factlabels"


def _store(hubfile_id: int, factlabel_json: str):
    """Insert or update the fact label of a hubfile.

    Two runs can compute the same label at once (the seeder and the task a
    new hubfile dispatches): both find no row and both insert, and the second
    hits the primary key. The loser updates the row the winner wrote.
    """
    repository = FactLabelRepository()
    factlabel = repository.get_by_id(hubfile_id)
    if factlabel is not None:
        factlabel.factlabel_json = factlabel_json
        db.session.commit()
        return
    db.session.add(FactLabel(hubfile_id=hubfile_id, factlabel_json=factlabel_json))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        repository.get_by_id(hubfile_id).factlabel_json = factlabel_json
        db.session.commit()


def compute_factlabel(hubfile_id: int, light_fact_label: bool = False):
    """Compute and store the fact label of a hubfile (runs in an app context).

    The caller (run_task, or a command) provides the context; no worker
    builds an app of its own for it.
    """
    logger.info(
        f"[FACTLABEL] Starting computation for Hubfile {hubfile_id} (light={light_fact_label})"
    )
    try:
        hubfile = ModelFileRepository().get_by_id(hubfile_id)
        if not hubfile:
            logger.warning(f"[FACTLABEL] Hubfile {hubfile_id} not found")
            return

        try:
            content = FactlabelService().get_characterization(
                hubfile, light_fact_label=light_fact_label
            )
        except IsolatedFailed as error:
            # Too big or too slow to analyse: recorded, so the label says so
            # instead of waiting, and no task tries it again.
            logger.warning("[FACTLABEL] Hubfile %s not analysed: %s", hubfile_id, error)
            _store(hubfile_id, json.dumps(unreadable(type(error).__name__)))
            return
        _store(hubfile_id, json.dumps(content))
        logger.info(
            f"[FACTLABEL] FactLabel computed and stored for Hubfile {hubfile_id}"
        )

        # Materialise typed metrics for the dashboard. Only the full
        # (non-light) run carries the complete semantic analysis, so we
        # don't overwrite a richer row with a sparser light one.
        if not light_fact_label:
            from splent_io.splent_feature_factlabel.metrics_sync import (
                upsert_metrics_from_payload,
            )

            try:
                upsert_metrics_from_payload(hubfile_id, content)
                logger.info(
                    f"[FACTLABEL] Metrics row upserted for Hubfile {hubfile_id}"
                )
            except Exception:
                # Metrics extraction failures must not poison the fact label
                # itself; the row is recoverable via backfill.
                logger.exception(
                    f"[FACTLABEL] Metrics upsert failed for Hubfile {hubfile_id}"
                )
    except Exception as e:
        logger.exception(
            f"[FACTLABEL] Error computing FactLabel for Hubfile {hubfile_id}: {e}"
        )
        db.session.rollback()


def compute_factlabels(hubfile_id: int):
    """The full fact label (metrics included), then the light one shown.

    The light label is the one that stays stored, so it is computed last;
    running both in one task keeps that order without two writers racing.
    """
    compute_factlabel(hubfile_id)
    compute_factlabel(hubfile_id, light_fact_label=True)
