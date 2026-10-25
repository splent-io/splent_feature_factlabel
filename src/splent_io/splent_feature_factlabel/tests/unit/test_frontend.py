"""d3 and the title's face are npm dependencies the bundle ships (SD-01),
and the label loads nothing from another origin.

It loaded d3 from jsDelivr, without a version, and imported Libre Franklin
from Google Fonts and Font Awesome from cdnjs into its SVG.
"""

import json
import re
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[2]
ROOT = PACKAGE.parents[2]
# An address the scripts would fetch; the SVG namespaces name no origin.
OTHER_ORIGIN = re.compile(r"https?://(?!www\.w3\.org/)[\w.-]+")


def test_d3_and_the_title_face_are_dependencies_of_frontend():
    package = json.loads((ROOT / "frontend" / "package.json").read_text())
    assert package["dependencies"] == {
        "@fontsource/libre-franklin": "5.3.0",
        "d3": "7.9.0",
    }
    assert package["peerDependencies"] == {"bootstrap": "^5.2.0"}
    assert package["splent"]["entries"] == {"factlabel": "./js/panel.js"}


def test_the_scripts_load_nothing_from_another_origin():
    for name in ("scripts.js", "panel.js"):
        text = (PACKAGE / "assets" / "js" / name).read_text()
        assert "@import" not in text, name
        assert not OTHER_ORIGIN.search(text), name


def test_the_page_links_the_bundle_and_its_stylesheet_and_runs_no_inline_script():
    text = (PACKAGE / "templates" / "hooks" / "factlabel_scripts.html").read_text()
    assert "filename='factlabel.bundle.js'" in text
    assert "filename='factlabel.css'" in text
    assert not re.search(r"<script(?![^>]*\bsrc=)", text)
    assert "cdn.jsdelivr.net" not in text
