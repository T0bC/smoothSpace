/*
 text_view.js  --  texts of the display: display gain chip, largest cut and the pointer readout

 WHAT   create(layout, axes) -> { drawStatus(g, W, H, reader, colors), drawHover(g, W, H, reader, hover, colors, data),
        chipHit(x, y) }.
        drawStatus: second row, "Auto +18 dB" chip at the left ("Offset +x dB" for a manual offset) and
        "max cut -x.x dB @ <freq>" at the right. drawHover: lower left, frequency, note, level and cut at the pointer
        (data false, i.e. nothing analysed or Analyze off: frequency and note only). chipHit: pointer over the chip as
        last drawn.
 WHY    The texts lie on top of every layer.
*/

"use strict";

// create(layout, axes): status and hover texts
function create(layout, axes) {
    // signed(v): "+18", "0", "-3"
    function signed(v) { return (v > 0 ? "+" : "") + v; }

    var chipW = 0;             // width of the chip as last drawn, 0 = not shown

    // chipHit(x, y): pointer over the gain chip
    function chipHit(x, y) { return chipW > 0 && x >= 24 && x <= 24 + chipW && y >= 12 && y <= 22; }

    // hide(): the chip is not drawn in this frame
    function hide() { chipW = 0; }

    // drawStatus(g, W, H, r, colors): gain chip and largest cut
    function drawStatus(g, W, H, r, colors) {
        var ro = Math.round(r.off);
        var chip = (r.isAuto() ? "Auto " : "Offset ") + signed(ro) + " dB";
        g.select_font_face("Ableton Sans Medium Regular");
        g.set_font_size(7.5);
        var cw = g.text_measure(chip)[0] + 8;
        chipW = cw;
        g.set_source_rgba(0.149, 0.149, 0.149, 0.92);
        g.rectangle(24, 12, cw, 10);
        g.fill();
        g.set_source_rgba(0.29, 0.29, 0.29, 1);
        g.set_line_width(1);
        g.rectangle(24.5, 12.5, cw - 1, 9);
        g.stroke();
        var c = ro > 0 ? colors.fg : colors.dim;
        g.set_source_rgba(c[0], c[1], c[2], 1);
        g.move_to(28, 19.7);
        g.show_text(chip);
        var txt = "max cut -" + r.maxCut.toFixed(1) + " dB";
        if (r.maxCut >= 0.05) txt += " @ " + axes.fmtHz(layout.bandHz(r.maxBand));
        g.set_source_rgba(colors.fg[0], colors.fg[1], colors.fg[2], 0.85);
        g.move_to(W - 3 - g.text_measure(txt)[0], 19.7);
        g.show_text(txt);
    }

    // drawHover(g, W, H, r, hover, colors, data): readout for the pointer position
    function drawHover(g, W, H, r, hover, colors, data) {
        var f = Math.max(layout.F_MIN, Math.min(layout.F_MAX, layout.hzOfX(hover.x, W)));
        var i = layout.bandAtX(hover.x, W);
        var txt = axes.fmtHz(f) + "  " + layout.noteName(f);
        if (data) txt += "  " + layout.dbOfY(hover.y, H, r.off).toFixed(1) + " dB  cut " + (r.cs[i] + r.cp[i] - r.bs[i]).toFixed(1) + " dB";
        g.select_font_face("Ableton Sans Medium Regular");
        g.set_font_size(7.5);
        g.set_source_rgba(colors.fg[0], colors.fg[1], colors.fg[2], 0.85);
        g.move_to(24, H - 12);
        g.show_text(txt);
    }

    return { drawStatus: drawStatus, drawHover: drawHover, chipHit: chipHit, hide: hide };
}

if (typeof module !== "undefined") {
    module.exports = { create: create };
}
