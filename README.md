# splent_feature_factlabel

The `factlabel` feature of a [SPLENT](https://splent.io) product line.

A SPLENT feature is a Python package that a product composes with others:
its models, routes, services, templates and hooks are registered when the
product starts. What this feature provides and requires is listed in the
`[tool.splent.contract]` section of `pyproject.toml`, which
`splent feature:contract --write` keeps in sync with the source.

## Use it in a product

```bash
splent feature:add splent_feature_factlabel
```

## What explore narrows by

When the product has explore 0.4.0 or later, this feature registers one of
its facets (`facets.py`): the number of features of a dataset's models, and
of each model, from the metrics the full fact label materialises
(`HubfileMetrics.features`). The explore page offers it as a range, and the
search API takes `features_min` and `features_max`. An older explore read
those metrics itself.

## Develop

```bash
splent feature:test splent_feature_factlabel
splent feature:contract splent_feature_factlabel
```

## Release

```bash
splent feature:release splent_feature_factlabel --dry-run --bump patch
splent feature:release splent_feature_factlabel
```

The first command rehearses the release and changes nothing. The second
publishes it to the git forge and to PyPI, and a PyPI version is permanent.
