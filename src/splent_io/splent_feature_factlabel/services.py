import json
import logging
import threading
from typing import Any

from bs4 import BeautifulSoup

from flask import current_app
from splent_framework.db import db
from splent_framework.tasks.isolated import run_isolated

from splent_io.splent_feature_factlabel import _flamapy_patches
from splent_io.splent_feature_factlabel.analysis import characterize, is_unreadable
from splent_io.splent_feature_factlabel.repositories import FactLabelRepository
from splent_io.splent_feature_hubfile.models import Hubfile
from splent_io.splent_feature_hubfile.repositories import HubfileViewRecordRepository
from splent_io.splent_feature_hubfile.storage import StorageService

logger = logging.getLogger(__name__)

# flamapy 2.5.0 crashes classifying top-level negations like `!(A & B)`; patch it
# before any characterization runs (the web app and any worker import this).
_flamapy_patches.apply()

# One analysis at a time: each runs in a child process that may take
# FACTLABEL_ANALYSIS_MEMORY_MB, and a pool of tasks would add them up.
_ANALYSIS_LOCK = threading.Lock()


class FactlabelNotReady(Exception):
    """The fact label for a hubfile has not been generated yet."""


class InvalidFactlabel(Exception):
    """The stored fact label JSON is corrupted."""


class FactlabelService:
    """Reads the fact label stored on a hubfile and delegates view bookkeeping
    to the hubfile domain."""

    def __init__(self):
        self.repository = FactLabelRepository()
        self.view_record_repository = HubfileViewRecordRepository()

    @staticmethod
    def external_url(hubfile) -> str:
        """URL that opens a hubfile in FactLabel (registered as a template global).

        We deliberately don't pass `?v=<version>`: FactLabel's JS compares it
        against its own version.json and 404s on mismatch, which broke when
        FactLabel bumped versions. Omitting it lets FactLabel use whatever it
        is currently serving.
        """
        return f"https://fmfactlabel.github.io/app/?file={hubfile.public_raw_url()}"

    def parse_factlabel(self, hubfile: Hubfile) -> dict:
        factlabel = getattr(hubfile, "factlabel", None)
        if not factlabel or not factlabel.factlabel_json:
            raise FactlabelNotReady("FactLabel not ready yet")
        try:
            label = json.loads(factlabel.factlabel_json)
        except (ValueError, TypeError):
            raise InvalidFactlabel("Invalid FactLabel JSON in DB")
        if is_unreadable(label):
            raise InvalidFactlabel("The model could not be analysed")
        return label

    def delete_all(self) -> int:
        """Delete every fact label. Answers how many there were."""
        deleted = self.repository.delete_all()
        db.session.commit()
        return deleted

    def record_view(self, hubfile: Hubfile, user_cookie: str) -> None:
        if not self.view_record_repository.the_record_exists(hubfile, user_cookie):
            self.view_record_repository.create_new_record(hubfile, user_cookie)

    def get_characterization(
        self, hubfile: Hubfile, light_fact_label: bool = False
    ) -> Any:
        dataset_metadata = hubfile.get_dataset().get_zenodo_metadata()
        logger.info(f"dataset_metadata: {dataset_metadata}")

        # Flatten the HTML description into a single clean line.
        html = dataset_metadata.get("description") or ""
        metadata = {
            "name": hubfile.name,
            "description": " ".join(
                BeautifulSoup(html, "html.parser").get_text().split()
            ),
            "author": dataset_metadata.get("authors"),
            "year": dataset_metadata.get("year"),
            "tags": dataset_metadata.get("tags"),
            "reference": dataset_metadata.get("doi"),
            "domains": dataset_metadata.get("domain"),
        }
        # The model as hubfile's storage hands it over: a path on this
        # machine, which a remote store downloads to first. The analysis runs
        # in a child with a time and a memory limit (analysis.py), one at a
        # time so the children of a pool of tasks do not add up.
        config = current_app.config
        with _ANALYSIS_LOCK, StorageService().readable_file(hubfile) as path:
            return run_isolated(
                characterize,
                path,
                light_fact_label,
                metadata,
                timeout=int(config.get("FACTLABEL_ANALYSIS_TIMEOUT") or 300),
                memory_mb=int(config.get("FACTLABEL_ANALYSIS_MEMORY_MB") or 1536),
            )
