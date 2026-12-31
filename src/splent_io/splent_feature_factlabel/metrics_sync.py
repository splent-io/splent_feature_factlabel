"""Persist extracted metrics into the `hubfile_metrics` table.

Lives in its own module (rather than alongside the pure extractor) because
this side touches the DB and the Flask session: the extractor stays import-
safe for tests and CLI tools that don't want a DB connection.

The upsert is "last write wins" per `hubfile_id`. A row is always written —
even when extraction fails — with `parse_error` set, so the dashboard can
report coverage as `COUNT(parse_error IS NULL) / COUNT(*)`.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Mapping

import pytz

from splent_framework.db import db
from splent_io.splent_feature_factlabel.metrics_extraction import extract_metrics
from splent_io.splent_feature_factlabel.models import HubfileMetrics
from splent_io.splent_feature_factlabel.repositories import HubfileMetricsRepository

logger = logging.getLogger(__name__)


def save_metrics(hubfile_id: int, fields: Mapping[str, Any]) -> HubfileMetrics:
    """Write ``fields`` in the row for `hubfile_id`, made if there is none. The
    caller owns the transaction."""
    row = HubfileMetricsRepository().get_by_id(hubfile_id)
    if row is None:
        row = HubfileMetrics(hubfile_id=hubfile_id)
        db.session.add(row)

    row.extracted_at = datetime.now(pytz.utc)
    for column, value in fields.items():
        setattr(row, column, value)
    return row


def upsert_metrics_from_payload(
    hubfile_id: int, factlabel_json: str | Mapping[str, Any] | None
) -> HubfileMetrics:
    """Extract metrics from a payload, upsert the row for `hubfile_id` and
    commit: `compute_factlabel` has committed the fact label already."""
    row = save_metrics(hubfile_id, extract_metrics(factlabel_json))
    db.session.commit()
    return row
