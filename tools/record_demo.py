"""record_demo.py -- records the README animation site/media/smoothspace-tour.gif from site/index.html.

WHAT  Opens the demo page with the #record hash (its clock then advances only through DEMO.recordStep), plays the
      tour (about 14 s, with captions), takes one element screenshot of the device replica per frame and assembles
      them with Pillow (one shared palette, no dithering).
WHY   GitHub runs no JavaScript in a README, so the demo is shown there as a looping image. The virtual clock makes
      every frame exact and the result repeatable.
USAGE conda run -n m4l-dev python tools/record_demo.py [--fps N] [--scale 1.5] [--out site/media] [--frames-dir DIR]
      Needs: pip install playwright pillow; python -m playwright install chromium (see environment.yml).
"""
import argparse
import io
import math
import pathlib

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
SETTLE_MS = 800          # silent run after a jump of scene or values: attack and release settle before frames count

GIF_NAME = "smoothspace-tour.gif"
# frames per second and palette size: chosen so that the GIF stays under 3 MB at readable text
FPS, COLORS = 12.5, 128

# Steps: ("scene", id) | ("seek", second of the signal loop) | ("set", {control: value}) | ("select", node) | ("caption", text) | ("settle", ms)
#        | ("hold", ms) | ("ramp", ms, {control: target}).  Values are the ones the device shows.
BASE = {"smoothAmt": 0, "spaceAmt": 0, "n3On": 0, "n3Freq": 800, "n3Amt": 0, "rangeLoHz": 20, "rangeHiHz": 20000, "deltaOn": 0}


def part(caption, values, at, node=1):
    """Steps that start a part of the tour: caption, defaults plus own values, a time of the signal loop that
    shows the effect well (the resonances swell), then a silent settle."""
    return [("caption", caption), ("set", {**BASE, **values}), ("select", node), ("seek", at), ("settle", SETTLE_MS)]


TOUR = (
    [("scene", "pad_lead")]
    + part("Smooth cuts what sticks out", {}, at=0.4)
    + [("hold", 400), ("ramp", 1200, {"smoothAmt": 80}), ("hold", 1200)]
    + part("A node lowers or raises Smooth around it", {"smoothAmt": 60, "n3On": 1, "n3Freq": 420}, at=0.4, node=3)
    + [("hold", 400), ("ramp", 800, {"n3Amt": -100}), ("hold", 500), ("ramp", 1200, {"n3Amt": 100}), ("hold", 700)]
    + part("Space ducks where the sidechain is strong", {}, at=0)
    + [("hold", 500), ("ramp", 1100, {"spaceAmt": 80}), ("hold", 1200)]
    + part("The range lines limit the band that is processed", {"smoothAmt": 70, "spaceAmt": 70}, at=0)
    + [("hold", 500), ("ramp", 1200, {"rangeLoHz": 1000}), ("hold", 1100)]
    + part("Delta plays only what is removed", {"smoothAmt": 70, "spaceAmt": 70}, at=1.0)
    + [("hold", 700), ("set", {"deltaOn": 1}), ("hold", 1500)]
)
CSS = ("*:focus,*:focus-visible,*:focus-within{outline:none!important}"
       ".caption-rec{height:18px;background:#2b2b2b;color:#e0e0e0;font:600 11px/18px 'Helvetica Neue',Arial,sans-serif;padding-left:8px}")


def ease(t):
    """Smoothstep easing of t in 0..1."""
    return t * t * (3 - 2 * t)


def between(cid, a, b, f):
    """Value of a control the fraction f of the way from a to b; frequencies move on a log scale."""
    if cid.endswith(("Hz", "Freq")):
        return a * math.pow(b / a, f)
    return a + (b - a) * f


def expand(steps, fps):
    """Turn holds and ramps into one ("frame", values) per recorded frame; other steps stay as they are."""
    ops, now = [], {}
    for s in steps:
        if s[0] in ("hold", "ramp"):
            n = max(1, round(s[1] * fps / 1000))
            targets = s[2] if s[0] == "ramp" else {}
            start = dict(now)
            for i in range(1, n + 1):
                values = {c: between(c, start[c], v, ease(i / n)) for c, v in targets.items()}
                now.update(values)
                ops.append(("frame", values))
        else:
            if s[0] == "set":
                now.update(s[1])
            ops.append(s)
    return ops


def run_script(page, steps, fps, el):
    """Play the steps on the virtual clock and return the device screenshots as PIL images."""
    step_ms, frames = 1000 / fps, []

    def set_values(values):
        """Set controls of the device replica."""
        for cid, v in values.items():
            page.evaluate("a => DEMO.setControl(a[0], a[1])", [cid, v])

    for op in expand(steps, fps):
        if op[0] == "scene":
            page.evaluate("id => DEMO.setScene(id)", op[1])
        elif op[0] == "seek":
            page.evaluate("t => DEMO.seek(t)", op[1])
        elif op[0] == "set":
            set_values(op[1])
        elif op[0] == "select":
            page.evaluate("k => DEMO.select(k)", op[1])
        elif op[0] == "caption":
            page.evaluate("t => { document.querySelector('.caption-rec').textContent = t; }", op[1])
        elif op[0] == "settle":
            for _ in range(round(op[1] / step_ms)):
                page.evaluate("ms => DEMO.recordStep(ms)", step_ms)
        else:
            set_values(op[1])
            page.evaluate("ms => DEMO.recordStep(ms)", step_ms)
            frames.append(Image.open(io.BytesIO(el.screenshot())).convert("RGB"))
    return frames


def save(frames, out, fps):
    """Write the looping GIF (one shared palette of COLORS, optimised) into `out` and return its path."""
    sample = frames[:: max(1, len(frames) // 14)]       # one palette from a sample keeps colours stable between frames
    w, h = sample[0].size
    sheet = Image.new("RGB", (w, h * len(sample)))
    for i, f in enumerate(sample):
        sheet.paste(f, (0, i * h))
    pal = sheet.quantize(colors=COLORS, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    q = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    gif = out / GIF_NAME
    q[0].save(gif, save_all=True, append_images=q[1:], duration=round(1000 / fps), loop=0, optimize=True, disposal=1)
    return gif


def main():
    """Parse the options, record the tour and print the file size."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--fps", type=float, default=FPS)
    ap.add_argument("--scale", type=float, default=1.5)
    ap.add_argument("--out", default="site/media")
    ap.add_argument("--frames-dir", default=None, help="also write every frame as PNG here (for checking)")
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    if not out.is_absolute():
        out = ROOT / out
    out.mkdir(parents=True, exist_ok=True)
    url = (ROOT / "site" / "index.html").as_uri() + "#record"
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        page = br.new_page(viewport={"width": 1300, "height": 900}, device_scale_factor=a.scale)
        page.goto(url)
        page.wait_for_function("() => window.DEMO && DEMO.recording && DEMO.state.scene")
        page.add_style_tag(content=CSS)
        page.evaluate("() => { const c = document.createElement('div'); c.className = 'caption-rec';"
                      " document.querySelector('.devwrap').appendChild(c); }")
        frames = run_script(page, TOUR, a.fps, page.locator(".devwrap"))
        gif = save(frames, out, a.fps)
        if a.frames_dir:
            d = pathlib.Path(a.frames_dir)
            d.mkdir(parents=True, exist_ok=True)
            for i, f in enumerate(frames):
                f.save(d / ("tour_%03d.png" % i))
        print(len(frames), "frames, %.1f s" % (len(frames) / a.fps), "gif %.2f MB" % (gif.stat().st_size / 1e6),
              "size", frames[0].size)
        br.close()


if __name__ == "__main__":
    main()
