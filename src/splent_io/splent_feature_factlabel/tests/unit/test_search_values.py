"""What the fact label of a model, and of a dataset's models, gives the
search to narrow by (facets.py)."""

from types import SimpleNamespace

from splent_io.splent_feature_factlabel import facets


def metrics(**values):
    base = dict(
        parse_error=None,
        cardinality_groups=0,
        arithmetic_constraints=0,
        aggregation_constraints=0,
        multi_features=0,
        typed_features=0,
        alternative_groups=0,
        or_groups=0,
        cross_tree_constraints=0,
        depth_of_tree=1,
        satisfiable=True,
        dead_features=0,
        false_optional_features=0,
        configurations=2.0,
        total_variability=0.5,
        homogeneity=0.25,
    )
    base.update(values)
    return SimpleNamespace(**base)


def test_the_language_level_follows_what_the_model_uses():
    assert facets.levels_of(metrics()) == ["boolean"]
    assert facets.levels_of(metrics(cardinality_groups=1)) == [
        "boolean",
        "group_cardinality",
    ]
    assert facets.levels_of(metrics(aggregation_constraints=2)) == [
        "boolean",
        "arithmetic",
        "aggregate",
    ]
    assert facets.levels_of(metrics(multi_features=1, typed_features=3)) == [
        "boolean",
        "arithmetic",
        "feature_cardinality",
        "type",
    ]


def test_a_model_says_its_groups_analysis_and_variability_in_percent():
    values = facets.model_values(
        metrics(
            alternative_groups=2,
            cardinality_groups=1,
            dead_features=1,
            homogeneity=0.716,
        )
    )

    assert values["group_kinds"] == ["alternative", "cardinality"]
    assert values["has_dead_features"] is True and values["has_false_optional"] is False
    assert values["variability"] == 50 and values["homogeneity"] == 72
    assert facets.model_values(metrics(parse_error="bad")) == {}
    assert facets.model_values(None) == {}


def test_a_dataset_is_what_its_models_are_together():
    """Every level one of them uses, dead features if one has them, the
    largest figure, satisfiable only if all are."""
    one = facets.model_values(metrics(cross_tree_constraints=3, configurations=10.0))
    two = facets.model_values(
        metrics(
            typed_features=1, satisfiable=False, dead_features=2, configurations=1e9
        )
    )

    together = facets.dataset_values([one, two, {}])

    assert together["uvl_level"] == ["boolean", "type"]
    assert together["cross_tree_constraints"] == 3
    assert together["configurations"] == 1e9
    assert together["satisfiable"] is False
    assert together["has_dead_features"] is True
    assert facets.dataset_values([{}]) == {}


def test_every_field_of_a_batch_asks_once(monkeypatch):
    asked = []

    def compute(items):
        asked.append(len(items))
        return [{"depth": n, "satisfiable": True} for n in items]

    monkeypatch.setattr(facets, "files_batch", compute)
    batch = [1, 2, 3]

    assert facets.file_field("depth")(batch) == [1, 2, 3]
    assert facets.file_field("satisfiable")(batch) == [True, True, True]
    assert asked == [3]
