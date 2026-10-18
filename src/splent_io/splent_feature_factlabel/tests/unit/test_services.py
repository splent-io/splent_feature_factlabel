"""Ported from uvlhub's factlabel unit tests, plus the metrics extractor."""

import pytest

from splent_io.splent_feature_factlabel.services import (
    FactlabelNotReady,
    FactlabelService,
    InvalidFactlabel,
)


class _FakeFactLabel:
    def __init__(self, factlabel_json):
        self.factlabel_json = factlabel_json


class _FakeHubfile:
    def __init__(self, factlabel_json):
        self.factlabel = (
            _FakeFactLabel(factlabel_json) if factlabel_json is not None else None
        )


def test_parse_factlabel_returns_the_decoded_content():
    assert FactlabelService().parse_factlabel(_FakeHubfile('{"name": "demo"}')) == {
        "name": "demo"
    }


def test_parse_factlabel_raises_when_not_ready():
    with pytest.raises(FactlabelNotReady):
        FactlabelService().parse_factlabel(_FakeHubfile(None))


def test_parse_factlabel_raises_on_corrupted_json():
    with pytest.raises(InvalidFactlabel):
        FactlabelService().parse_factlabel(_FakeHubfile("{not valid json"))


def test_extract_metrics_reads_counts_and_percentages():
    from splent_io.splent_feature_factlabel.metrics_extraction import (
        EXTRACTOR_VERSION,
        extract_metrics,
    )

    payload = {
        "metrics": [
            # list-valued entries carry their count in "size"
            {"name": "Features", "value": ["A", "B"], "size": 10},
            {"name": "Depth of tree", "value": 2},
        ],
        "analysis": [
            {"name": "Satisfiable (valid)", "value": "Yes"},
            {"name": "Configurations", "value": "<= 56"},
            {"name": "Total variability", "value": "5.47%"},
        ],
    }

    fields = extract_metrics(payload)

    assert fields["extractor_version"] == EXTRACTOR_VERSION
    assert fields["parse_error"] is None
    assert fields["features"] == 10
    assert fields["depth_of_tree"] == 2
    assert fields["satisfiable"] is True
    assert fields["configurations"] == 56
    assert fields["configurations_is_upper_bound"] is True
    assert abs(fields["total_variability"] - 0.0547) < 1e-9


def test_extract_metrics_records_a_parse_error():
    from splent_io.splent_feature_factlabel.metrics_extraction import extract_metrics

    assert extract_metrics("not json")["parse_error"]
    assert extract_metrics(None)["parse_error"]
