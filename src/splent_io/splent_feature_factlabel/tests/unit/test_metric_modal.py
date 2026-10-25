"""The metric dialog of the fact label shows what the model holds as text.

A click on a metric of the fact label opens a dialog with its value, and the
value of a metric such as "Leaf features" is the list of the names the
uploaded UVL file gives its features. UVL quotes a name with any character
in it, so a name can be markup, and the dataset page that draws the label is
public. The dialog is built from elements and text, never from markup.

The suite has no browser, so assets/js/scripts.js runs in node, against a
stand-in for the page that records every string given to innerHTML, and
for the modules it imports.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPTS_JS = Path(__file__).resolve().parents[2] / "assets" / "js" / "scripts.js"

NAMES = [
    "Root",
    '<img src=x onerror="alert(1)">',
    "<script>alert(2)</script>",
]

_HARNESS = r"""
const fs = require("fs");
const vm = require("vm");
const markup = [];

class FakeElement {
    constructor(tag) {
        this.tagName = String(tag).toUpperCase();
        this.childNodes = [];
    }
    append(...nodes) {
        for (const node of nodes) this.childNodes.push(typeof node === "string" ? { text: node } : node);
    }
    appendChild(node) { this.childNodes.push(node); return node; }
    replaceChildren(...nodes) { this.childNodes = []; this.append(...nodes); }
    get textContent() {
        return this.childNodes.map((node) => (node.text !== undefined ? node.text : node.textContent)).join("");
    }
    set textContent(value) { this.childNodes = [{ text: String(value) }]; }
    get innerHTML() { return this.html || ""; }
    set innerHTML(value) { markup.push(String(value)); this.html = String(value); this.childNodes = []; }
    toJSON() { return { tag: this.tagName.toLowerCase(), children: this.childNodes }; }
}

const title = new FakeElement("h5");
const body = new FakeElement("div");
const document = {
    createElement: (tag) => new FakeElement(tag),
    addEventListener() {},
    getElementById: (id) => (id === "metricModalLabel" ? title : new FakeElement("div")),
    querySelector: (selector) => (selector === "#metricModal .modal-body" ? body : null),
};
const context = vm.createContext({
    document,
    window: {},
    Modal: class { show() {} },
    metrics: JSON.parse(fs.readFileSync(process.argv[3], "utf8")),
});
// An ES module: the context stands in for what it imports (d3, Bootstrap's
// Modal), and its exports are plain functions here.
const source = fs
    .readFileSync(process.argv[2], "utf8")
    .replace(/^import .*$/gm, "")
    .replace(/^export /gm, "");
vm.runInContext(source, context);
const shown = vm.runInContext(
    "metrics.map((metric) => { showMetricModal(metric); return { title: JSON.parse(JSON.stringify(document.getElementById('metricModalLabel'))), body: JSON.parse(JSON.stringify(document.querySelector('#metricModal .modal-body'))) }; })",
    context
);
process.stdout.write(JSON.stringify({ markup, shown }));
"""


def _node():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    return node


def _show(tmp_path, *metrics):
    harness = tmp_path / "harness.js"
    harness.write_text(_HARNESS)
    data = tmp_path / "metrics.json"
    data.write_text(json.dumps(list(metrics)))
    result = subprocess.run(
        [_node(), str(harness), str(SCRIPTS_JS), str(data)],
        capture_output=True,
        text=True,
        timeout=60,
        env={**os.environ, "NODE_OPTIONS": ""},
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def _walk(node):
    yield node
    for child in node.get("children", []):
        yield from _walk(child)


def _text(node):
    if "text" in node:
        return node["text"]
    return "".join(_text(child) for child in node.get("children", []))


def test_the_feature_names_of_a_metric_show_as_text(tmp_path):
    metric = {
        "name": "Leaf features",
        "description": "Features that have not subfeatures.",
        "value": NAMES,
    }

    drawn = _show(tmp_path, metric)

    assert drawn["markup"] == []
    (shown,) = drawn["shown"]
    assert _text(shown["body"]) == ", ".join(NAMES)
    assert _text(shown["title"]) == "Leaf features Features that have not subfeatures."
    tags = {node.get("tag") for node in _walk(shown["body"])}
    assert not tags & {"img", "script"}


def test_the_statistics_of_a_metric_keep_their_labels(tmp_path):
    metric = {
        "name": "Product distribution",
        "description": "Distribution of products.",
        "stats": {"mean": 2.5, "median": 2, "min": None, "max": 4},
    }

    drawn = _show(tmp_path, metric)

    assert drawn["markup"] == []
    (shown,) = drawn["shown"]
    lines = [_text(line) for line in shown["body"]["children"]]
    assert lines == ["Mean: 2.5", "Median: 2", "Min: N/A", "Max: 4"]
    assert [
        node["tag"]
        for line in shown["body"]["children"]
        for node in _walk(line)
        if "tag" in node
    ] == ["p", "strong"] * 4
