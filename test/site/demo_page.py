"""demo_page.py -- page object of the demo page (site/index.html) for test_page.py.

WHAT  Reads values and drives controls and figures of the page through Playwright.
WHY   Keeps the selectors and the page's hooks (window.DEMO, window.SHIM) in one place.
USAGE import demo_page; demo_page.value(page, "smoothAmt")
"""
import math


def x_of(hz):
    """Display x of a frequency: log 20 Hz..20 kHz over 360 px with 8 px padding (UI spec)."""
    return 8 + math.log10(hz / 20) / 3 * 344


def value(page, cid):
    """Shown value of a control (aria-valuenow)."""
    return float(page.get_attribute("#c-" + cid, "aria-valuenow"))


def engine(page, name):
    """Parameter value in engine units as the page holds it."""
    return page.evaluate("n => DEMO.state.params[n]", name)


def drag(page, x0, y0, x1, y1):
    """Press, move in steps, release (page coordinates)."""
    page.mouse.move(x0, y0)
    page.mouse.down()
    page.mouse.move(x1, y1, steps=6)
    page.mouse.up()


def number(page, caption):
    """Main number of a figure caption (data-value)."""
    return float(page.get_attribute(caption, "data-value"))


def slide(page, slider, v):
    """Set a figure's slider and wait for the throttled redraw."""
    page.eval_on_selector(slider, "(e, v) => { e.value = v; e.dispatchEvent(new Event('input', {bubbles: true})); }", v)
    page.wait_for_timeout(250)


def scenes(page):
    """Id and sidechain presence of every scene."""
    return page.evaluate("DEMO_SIGNALS.map(s => ({id: s.id, sc: !!s.sc}))")


def probe_shim(page):
    """Draw with close_path, arc_negative and a gradient on a spare surface and read pixels back."""
    return page.evaluate("""() => {
        const s = SHIM.surface(document.createElement('canvas'), 100, 100);
        const a = (x, y) => Array.from(s.c.getImageData(x, y, 1, 1).data);
        s.set_source_rgba(1, 0, 0, 1); s.set_line_width(4);
        s.move_to(10, 10); s.line_to(90, 10); s.line_to(90, 90); s.close_path(); s.stroke();
        const closed = a(50, 50)[3];
        s.clear(); s.arc_negative(50, 50, 30, 0, Math.PI); s.stroke();
        const top = a(50, 20)[3], bottom = a(50, 80)[3];
        s.clear();
        const g = s.pattern_create_linear(0, 0, 100, 0);
        g.add_color_stop_rgba(0, 1, 0, 0, 1); g.add_color_stop_rgba(1, 0, 0, 1, 1);
        s.rectangle(0, 0, 100, 100); s.set_source(g); s.fill();
        return {closed, top, bottom, left: a(2, 50), right: a(97, 50)};
    }""")
