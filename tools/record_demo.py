"""record_demo.py -- records the README animations (GIF, animated WebP, poster PNG) from site/index.html.

WHAT  Opens the demo page with the #record hash (its clock then advances only through DEMO.recordStep), plays a
      scenario, takes one element screenshot of the device replica per frame and assembles them with Pillow (one
      shared palette per animation, no dithering). Writes site/media/smoothspace-hero.* and smoothspace-tour.*.
      Scenarios: hero (8 s = two signal loops, so it repeats without a jump) and tour (about 14 s, with captions).
WHY   GitHub runs no JavaScript in a README, so the demo is shown there as looping images. The virtual clock makes
      every frame exact and the result repeatable.
USAGE conda run -n m4l-dev python tools/record_demo.py [--fps N] [--scale 1.5] [--out site/media] [--only hero|tour]
                                                       [--frames-dir DIR]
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

# frames per second and palette size per animation: chosen so that each GIF stays under 3 MB at readable text
FORMAT = {"hero": (20, 255), "tour": (12.5, 128)}

# Steps: ("scene", id) | ("seek", second of the signal loop) | ("set", {control: value}) | ("select", node) | ("caption", text) | ("settle", ms)
#        | ("hold", ms) | ("ramp", ms, {control: target}).  Values are the ones the device shows.
BASE = {"smoothAmt": 0, "spaceAmt": 0, "n3On": 0, "n3Freq": 800, "n3Amt": 0, "rangeLoHz": 20, "rangeHiHz": 20000, "deltaOn": 0}


def part(caption, values, at, node=1):
    """Steps that start a part of the tour: caption, defaults plus own values, a time of the signal loop that
    shows the effect well (the resonances swell), then a silent settle."""
    return [("caption", caption), ("set", {**BASE, **values}), ("select", node), ("seek", at), ("settle", SETTLE_MS)]


HERO = [
    ("scene", "pad_lead"), ("set", dict(BASE)), ("settle", 2 * SETTLE_MS), ("hold", 500),
    ("ramp", 1500, {"smoothAmt": 60}), ("hold", 900), ("ramp", 1500, {"spaceAmt": 70}), ("hold", 1800),
    ("ramp", 1500, {"smoothAmt": 0, "spaceAmt": 0}), ("hold", 300),
]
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


def save(frames, out, name, fps, colors):
    """Write <name>.gif (shared palette of `colors`, optimised), <name>.webp (lossy) and <name>.png (middle frame poster)."""
    dur = round(1000 / fps)
    sample = frames[:: max(1, len(frames) // 14)]       # one palette from a sample keeps colours stable between frames
    w, h = sample[0].size
    sheet = Image.new("RGB", (w, h * len(sample)))
    for i, f in enumerate(sample):
        sheet.paste(f, (0, i * h))
    pal = sheet.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    q = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    gif = out / (name + ".gif")
    q[0].save(gif, save_all=True, append_images=q[1:], duration=dur, loop=0, optimize=True, disposal=1)
    webp = out / (name + ".webp")
    frames[0].save(webp, save_all=True, append_images=frames[1:], duration=dur, loop=0, quality=80, method=4)
    frames[len(frames) // 2].save(out / (name + ".png"))
    return gif, webp


def main():
    """Parse the options, record the scenarios and print file sizes."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--fps", type=float, default=None, help="default: per animation, see FORMAT")
    ap.add_argument("--scale", type=float, default=1.5)
    ap.add_argument("--out", default="site/media")
    ap.add_argument("--only", choices=["hero", "tour"])
    ap.add_argument("--frames-dir", default=None, help="also write every frame as PNG here (for checking)")
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    if not out.is_absolute():
        out = ROOT / out
    out.mkdir(parents=True, exist_ok=True)
    url = (ROOT / "site" / "index.html").as_uri() + "#record"
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        for name, steps in (("hero", HERO), ("tour", TOUR)):
            if a.only and a.only != name:
                continue
            fps, colors = a.fps or FORMAT[name][0], FORMAT[name][1]
            ctx = br.new_context(viewport={"width": 1300, "height": 900}, device_scale_factor=a.scale)
            page = ctx.new_page()
            page.goto(url)
            page.wait_for_function("() => window.DEMO && DEMO.recording && DEMO.state.scene")
            page.add_style_tag(content=CSS)
            if name == "tour":
                page.evaluate("() => { const c = document.createElement('div'); c.className = 'caption-rec';"
                              " document.querySelector('.devwrap').appendChild(c); }")
            frames = run_script(page, steps, fps, page.locator(".devwrap"))
            gif, webp = save(frames, out, "smoothspace-" + name, fps, colors)
            if a.frames_dir:
                d = pathlib.Path(a.frames_dir)
                d.mkdir(parents=True, exist_ok=True)
                for i, f in enumerate(frames):
                    f.save(d / ("%s_%03d.png" % (name, i)))
            print(name, len(frames), "frames, %.1f s" % (len(frames) / fps), "gif %.2f MB" % (gif.stat().st_size / 1e6),
                  "webp %.2f MB" % (webp.stat().st_size / 1e6), "size", frames[0].size)
            ctx.close()
        br.close()


if __name__ == "__main__":
    main()
