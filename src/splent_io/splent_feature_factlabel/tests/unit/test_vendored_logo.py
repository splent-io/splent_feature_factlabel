"""FM Fact Label's logo travels with a note of whose it is.

The feature ships the logo under assets/vendor as FM Fact Label's mark, not
as a drawing of its own, so the note that says where it comes from goes
with it into the package. The file as uvlhub had it linked a colour profile
from a Windows path on the machine it was drawn on; a shipped file points
at nothing outside itself.
"""

import re
from pathlib import Path

FEATURE = Path(__file__).resolve().parents[2]
VENDOR = FEATURE / "assets" / "vendor" / "fmfactlabel"
MANIFEST = FEATURE.parents[2] / "MANIFEST.in"


def test_the_logo_travels_with_its_notice():
    notice = (VENDOR / "NOTICE").read_text(encoding="utf-8")

    assert "factlabel_logo.svg" in notice
    assert "https://fmfactlabel.github.io/" in notice
    assert re.search(
        r"^recursive-include \S+/assets/vendor .*\bNOTICE\*",
        MANIFEST.read_text(encoding="utf-8"),
        re.M,
    )


def test_the_logo_links_nothing_outside_itself():
    svg = (VENDOR / "factlabel_logo.svg").read_text(encoding="utf-8")
    links = re.findall(r'(?:xlink:)?href="([^"]*)"', svg)

    assert "color-profile" not in svg
    assert links and all(link.startswith("data:") for link in links)
