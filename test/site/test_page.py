"""test_page.py -- browser smoke test of the demo page in site/.

WHAT  Opens site/index.html from file:// once and drives it like a visitor: drawing host calls (pixels), number box,
      node handle, range line, node strip, scene buttons, the "How it works" figures and a narrow phone width.
WHY   The page runs the device code on an emulated host; only a browser shows whether that works.
USAGE conda run -n m4l-dev pytest test/site/test_page.py   (after python3 tools/build_site.py)
"""
from pathlib import Path

import demo_page
import pytest
from playwright.sync_api import sync_playwright

SITE = Path(__file__).resolve().parents[2] / "site"


@pytest.fixture(scope="module")
def browser():
    """One headless Chromium for the whole module."""
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture(scope="module")
def page(browser):
    """The demo page at desktop width; console errors are collected in page.errors."""
    pg = browser.new_page(viewport={"width": 1200, "height": 900})
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    pg.on("console", lambda m: m.type in ("error", "warning") and "willReadFrequently" not in m.text and pg.errors.append(m.text))
    pg.goto((SITE / "index.html").as_uri())
    pg.wait_for_timeout(400)
    return pg


def test_shim_draws_the_calls_the_device_uses(page):
    """close_path closes the outline, arc_negative runs counter-clockwise, gradients colour by position."""
    r = demo_page.probe_shim(page)
    assert r["closed"] > 200
    assert r["top"] > 200 and r["bottom"] == 0
    assert r["left"][0] > 200 and r["left"][2] < 40
    assert r["right"][2] > 200 and r["right"][0] < 40


def test_number_box_drag_and_double_click(page):
    """200 px of drag is the full range: 40 px up on Smooth (-100..100 %) adds 40; double-click restores 50."""
    b = page.locator("#c-smoothAmt").bounding_box()
    cx, cy = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    assert demo_page.value(page, "smoothAmt") == 50
    demo_page.drag(page, cx, cy, cx, cy - 40)
    assert demo_page.value(page, "smoothAmt") == pytest.approx(90, abs=2)
    assert demo_page.engine(page, "smoothAmt") == pytest.approx(demo_page.value(page, "smoothAmt") / 100, abs=0.01)
    page.mouse.dblclick(cx, cy)
    assert demo_page.value(page, "smoothAmt") == 50


def test_node_handle_and_range_line_drag(page):
    """Dragging node 1 to 200 Hz / +50 % and Range Low to 100 Hz moves knobs and parameters along."""
    b = page.locator("#display").bounding_box()
    amp = 133 / 2 - 10
    demo_page.drag(page, b["x"] + demo_page.x_of(60), b["y"] + 66.5, b["x"] + demo_page.x_of(200), b["y"] + 66.5 - amp / 2)
    assert demo_page.engine(page, "n1Freq") == pytest.approx(200, rel=0.03)
    assert demo_page.value(page, "n1Freq") == pytest.approx(200, rel=0.03)
    assert demo_page.value(page, "n1Amt") == pytest.approx(50, abs=3)
    demo_page.drag(page, b["x"] + demo_page.x_of(20), b["y"] + 110, b["x"] + demo_page.x_of(100), b["y"] + 110)
    assert demo_page.engine(page, "rangeLoHz") == pytest.approx(100, rel=0.04)


def test_node_strip_switches_a_node_on_and_knobs_follow(page):
    """The On square of cell 2 (6 cells of 360 px) switches node 2 on and gives the knobs its 200 Hz."""
    b = page.locator("#strip").bounding_box()
    # cell 2 spans x 60..119; the 9 px square and the number are centred in it, the square left of the middle
    page.mouse.click(b["x"] + 85, b["y"] + 6)
    assert demo_page.engine(page, "n2On") == 1
    assert demo_page.value(page, "n2Freq") == pytest.approx(200, rel=0.01)


def test_scene_switch_and_sidechain_column(page):
    """Every scene button switches the sidechain name; the Space column dims exactly when there is none."""
    for scene in demo_page.scenes(page):
        page.click("#scene-" + scene["id"])
        page.wait_for_timeout(100)
        assert ("No Input" in page.text_content("#c-scType")) == (not scene["sc"])
        assert page.eval_on_selector("#c-spaceAmt", "e => e.classList.contains('dim')") == (not scene["sc"])


def test_figures_follow_their_controls(page):
    """Width 100 % ducks a wider band than 0 %; a low range line above the loudest bass lowers the line."""
    page.locator("#how").scroll_into_view_if_needed()
    for fig in ("fig-line", "fig-range", "fig-width", "fig-smooth", "fig-nodes"):
        page.locator("#" + fig).scroll_into_view_if_needed()
        page.wait_for_timeout(250)
        assert page.locator("#%s svg path" % fig).count() > 0, fig
    page.locator("#fig-width").scroll_into_view_if_needed()
    demo_page.slide(page, "#fig-width input", "0")
    narrow = demo_page.number(page, "#fig-width .caption")
    demo_page.slide(page, "#fig-width input", "100")
    assert demo_page.number(page, "#fig-width .caption") > narrow + 0.1
    page.locator("#fig-range").scroll_into_view_if_needed()
    before = demo_page.number(page, "#fig-range .caption")
    page.focus("#fig-range [data-line=lo]")
    for _ in range(24):
        page.keyboard.press("ArrowRight")
    page.wait_for_timeout(250)
    assert demo_page.number(page, "#fig-range .caption") < before - 1


def test_phone_width_has_no_sideways_scroll_and_no_errors(browser, page):
    """At 360 px only the device box scrolls; the whole run stays free of console errors."""
    pg = browser.new_page(viewport={"width": 360, "height": 740})
    pg.goto((SITE / "index.html").as_uri())
    pg.wait_for_timeout(300)
    assert pg.evaluate("document.documentElement.scrollWidth") <= 360
    assert page.errors == []


def test_figure_captions_state_what_the_engine_gets(browser):
    """Outermost range handles mean 20 Hz / 20 kHz; the falling-line reach is where the ducking is at least half."""
    pg = browser.new_page(viewport={"width": 1200, "height": 900})
    pg.goto((SITE / "index.html").as_uri())
    pg.locator("#fig-line").scroll_into_view_if_needed()
    pg.wait_for_selector("#fig-line .handle, #fig-line svg path", state="attached")
    assert "Space ducks by half or more up to" in pg.inner_text("#fig-line .caption")
    pg.locator("#fig-range").scroll_into_view_if_needed()
    pg.wait_for_selector("#fig-range [data-line=lo]", state="attached")
    lo, hi = "#fig-range [data-line=lo]", "#fig-range [data-line=hi]"
    assert (pg.get_attribute(lo, "aria-valuenow"), pg.get_attribute(hi, "aria-valuenow")) == ("20", "20000")
    assert pg.inner_text("#fig-range .caption").startswith("Range 20 Hz to 20.0 kHz.")
    pg.focus(lo)
    pg.keyboard.press("ArrowRight")
    pg.wait_for_timeout(250)
    assert pg.get_attribute(lo, "aria-valuenow") == "45"
    assert pg.inner_text("#fig-range .caption").startswith("Range 45 Hz to 20.0 kHz.")
    pg.close()
