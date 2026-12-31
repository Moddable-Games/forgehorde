"""Redraw as vector previews: a gradient on an ellipse must not come out black (#59).

    .venv/bin/python tests/test_svg_preview.py
"""
import importlib.util
from pathlib import Path

RUN = Path(__file__).resolve().parents[1] / "tools" / "unlimited-svg" / "run.py"
spec = importlib.util.spec_from_file_location("unlimited_svg_run", RUN)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)

SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><defs>
<radialGradient id="g"><stop offset="0" stop-color="#f80"/><stop offset="1" stop-color="#f80" stop-opacity="0"/></radialGradient>
</defs>{shape}</svg>"""


def draw(shape):
    return tool.render(SVG.format(shape=shape), 100, 100)


def test_ellipse_matches_circle():
    circle = draw('<circle cx="50" cy="50" r="40" fill="url(#g)"/>')
    ellipse = draw('<ellipse cx="50" cy="50" rx="40" ry="41" fill="url(#g)"/>')
    for at in ((50, 50), (50, 30), (75, 50), (2, 2)):
        a, b = circle.getpixel(at), ellipse.getpixel(at)
        assert max(abs(x - y) for x, y in zip(a, b)) <= 8, f"at {at}: circle {a}, ellipse {b}"


if __name__ == "__main__":
    test_ellipse_matches_circle()
    print("ok")
