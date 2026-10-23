"""The fact label draws its icons with no icon font.

The arrows that collapse and expand a metric, and the link to the model's
reference, were Font Awesome glyphs: private use code points, which draw
only in that font. Metronic's stylesheet loaded it, so they went blank when
uvlhub's shell left Metronic, and a downloaded SVG never had them. They are
characters of the label's own font now.
"""

import re
from pathlib import Path

SCRIPTS_JS = Path(__file__).resolve().parents[2] / "assets" / "js" / "scripts.js"

# U+E000 to U+F8FF, as a JavaScript escape or as the character itself.
PRIVATE_USE = re.compile(
    r"\\u(?:[eE][0-9a-fA-F]{3}|[fF][0-8][0-9a-fA-F]{2})"
    r"|[\ue000-\uf8ff]"
)


def test_the_label_names_no_icon_font():
    assert "FontAwesome" not in SCRIPTS_JS.read_text(encoding="utf-8")


def test_the_label_draws_no_private_use_character():
    assert PRIVATE_USE.findall(SCRIPTS_JS.read_text(encoding="utf-8")) == []
