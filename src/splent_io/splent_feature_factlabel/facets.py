"""The number of features of a model, as explore's search narrows by it
(explore's facet registry, which __init__.py fills when the product has
explore): the metric the full fact label materialises (HubfileMetrics)."""

from sqlalchemy import func

from splent_framework.db import db

from splent_io.splent_feature_factlabel.models import HubfileMetrics


def features_of(hubfile) -> int:
    """The features of one model, 0 while its fact label is not made."""
    metrics = HubfileMetrics.query.filter_by(hubfile_id=hubfile.id).first()
    return (metrics.features or 0) if metrics else 0


def features_in(dataset) -> int:
    """The features of every model of a dataset, added up."""
    ids = [hubfile.id for hubfile in dataset.files()]
    if not ids:
        return 0
    total = (
        db.session.query(func.sum(HubfileMetrics.features))
        .filter(HubfileMetrics.hubfile_id.in_(ids))
        .scalar()
    )
    return int(total or 0)
