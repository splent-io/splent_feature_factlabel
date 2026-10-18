from flask import current_app
from splent_framework.seeders.BaseSeeder import BaseSeeder

from splent_io.splent_feature_factlabel.models import FactLabel
from splent_io.splent_feature_factlabel.tasks import compute_factlabels
from splent_io.splent_feature_hubfile.models import Hubfile


class FactlabelSeeder(BaseSeeder):
    """The fact labels of the seeded UVL models.

    In uvlhub the worker computed them from the queue as the files were
    seeded; here the seeding process does it, before it exits.
    """

    def run(self):
        current_app.config["HUBFILE_TASKS_MODE"] = "sync"
        missing = (
            Hubfile.query.outerjoin(FactLabel, FactLabel.hubfile_id == Hubfile.id)
            .filter(FactLabel.hubfile_id.is_(None))
            .order_by(Hubfile.id)
            .all()
        )
        for hubfile in missing:
            compute_factlabels(hubfile.id)
