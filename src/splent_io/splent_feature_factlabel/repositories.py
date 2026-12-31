from __future__ import annotations

from splent_framework.db import db
from splent_framework.repositories.BaseRepository import BaseRepository
from sqlalchemy import case, func, select

from splent_io.splent_feature_dataset.models import DataSet, DSMetaData
from splent_io.splent_feature_factlabel.models import FactLabel, HubfileMetrics
from splent_io.splent_feature_hubfile.models import Hubfile


class FactLabelRepository(BaseRepository):
    def __init__(self):
        super().__init__(FactLabel)

    def delete_all(self) -> int:
        """How many there were. Whoever calls commits."""
        return FactLabel.query.delete()

    def how_many_made(self, files=None) -> int:
        """Those with a label, of ``files`` (a SELECT of ids) or of all."""
        query = self._made(db.session.query(func.count(FactLabel.hubfile_id)))
        if files is not None:
            query = query.filter(FactLabel.hubfile_id.in_(files))
        return query.scalar() or 0

    def payloads(self, not_extracted_by: str | None = None, limit: int | None = None):
        """The query of ``(hubfile_id, factlabel_json)`` of those with a label:
        of all, or of those without metrics of the extractor's version
        ``not_extracted_by``."""
        query = self._made(
            db.session.query(FactLabel.hubfile_id, FactLabel.factlabel_json)
        )
        if not_extracted_by is not None:
            query = query.outerjoin(
                HubfileMetrics, HubfileMetrics.hubfile_id == FactLabel.hubfile_id
            ).filter(
                HubfileMetrics.hubfile_id.is_(None)
                | (HubfileMetrics.extractor_version != not_extracted_by)
            )
        return query if limit is None else query.limit(limit)

    @staticmethod
    def _made(query):
        return query.filter(
            FactLabel.factlabel_json.isnot(None), FactLabel.factlabel_json != ""
        )


class HubfileMetricsRepository(BaseRepository):
    def __init__(self):
        super().__init__(HubfileMetrics)

    def of_file(self, hubfile_id: int) -> HubfileMetrics | None:
        return HubfileMetrics.query.filter_by(hubfile_id=hubfile_id).first()

    def by_file(self, hubfile_ids) -> dict[int, HubfileMetrics]:
        """Those of some files by the file's id, read at once."""
        ids = [id for id in hubfile_ids if id is not None]
        if not ids:
            return {}
        rows = HubfileMetrics.query.filter(HubfileMetrics.hubfile_id.in_(ids))
        return {row.hubfile_id: row for row in rows}

    def total_features(self, hubfile_ids) -> int:
        total = (
            db.session.query(func.sum(HubfileMetrics.features))
            .filter(HubfileMetrics.hubfile_id.in_(hubfile_ids))
            .scalar()
        )
        return int(total or 0)

    def tally(self, files=None) -> tuple[int, int, int]:
        """How many there are, were read and failed, of ``files`` (a SELECT of
        ids) or of all."""
        query = db.session.query(
            func.count(HubfileMetrics.hubfile_id),
            func.sum(case((HubfileMetrics.parse_error.is_(None), 1), else_=0)),
            func.sum(case((HubfileMetrics.parse_error.isnot(None), 1), else_=0)),
        )
        if files is not None:
            query = query.filter(HubfileMetrics.hubfile_id.in_(files))
        total, read, failed = query.one()
        return int(total or 0), int(read or 0), int(failed or 0)

    def how_many_not_extracted_by(self, version: str) -> int:
        return HubfileMetrics.query.filter(
            HubfileMetrics.extractor_version != version
        ).count()

    def read(self, files) -> list[HubfileMetrics]:
        """Those of ``files`` (a SELECT of ids) whose label could be read."""
        return (
            db.session.query(HubfileMetrics)
            .filter(HubfileMetrics.hubfile_id.in_(files))
            .filter(HubfileMetrics.parse_error.is_(None))
            .all()
        )

    def with_most(
        self, metric: str, files, limit: int, exact: bool = False
    ) -> list[tuple]:
        """``(file, dataset, value)`` of the files with the most of ``metric``,
        the most first. ``exact`` leaves out the configurations that are only
        an upper bound."""
        column = getattr(HubfileMetrics, metric)
        query = (
            db.session.query(Hubfile, DataSet, column)
            .join(HubfileMetrics, HubfileMetrics.hubfile_id == Hubfile.id)
            .join(DataSet, DataSet.id == Hubfile.dataset_id)
            .filter(Hubfile.id.in_(files))
            .filter(HubfileMetrics.parse_error.is_(None))
            .filter(column.isnot(None))
        )
        if exact:
            query = query.filter(
                HubfileMetrics.configurations_is_upper_bound.is_(False)
            )
        return query.order_by(column.desc()).limit(limit).all()

    def with_dataset(self, listed):
        """``(metrics, file, dataset, its metadata)`` of the datasets the clause
        ``listed`` keeps, streamed so a large corpus never sits in memory."""
        return (
            db.session.query(HubfileMetrics, Hubfile, DataSet, DSMetaData)
            .join(Hubfile, Hubfile.id == HubfileMetrics.hubfile_id)
            .join(DataSet, DataSet.id == Hubfile.dataset_id)
            .join(DSMetaData, DSMetaData.id == DataSet.ds_meta_data_id)
            .filter(listed)
            .order_by(HubfileMetrics.hubfile_id)
            .yield_per(500)
        )


class ModelFileRepository(BaseRepository):
    """hubfile's files, as the fact labels need them."""

    def __init__(self):
        super().__init__(Hubfile)

    def by_size(self) -> list[Hubfile]:
        return Hubfile.query.order_by(Hubfile.size, Hubfile.id).all()

    def without_label(self):
        """The query of those with no fact label, the smallest first."""
        return (
            Hubfile.query.outerjoin(FactLabel, FactLabel.hubfile_id == Hubfile.id)
            .filter((FactLabel.hubfile_id.is_(None)) | (FactLabel.factlabel_json == ""))
            .order_by(Hubfile.size, Hubfile.id)
        )

    @staticmethod
    def ids_in(dataset_ids):
        """The ids of the files of some datasets, as a SELECT to narrow by."""
        return select(Hubfile.id).where(Hubfile.dataset_id.in_(dataset_ids or [-1]))

    def how_many_in(self, files) -> int:
        return db.session.scalar(select(func.count()).select_from(files.subquery()))
