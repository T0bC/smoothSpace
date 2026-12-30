#!/usr/bin/env python3
"""genexpr_js.py -- translate the gen~ source (.genexpr) into JavaScript for the browser demo (stdlib only).

WHAT  Parses a .genexpr with the parser of tools/genexpr_run.py and writes a JavaScript factory
          create([{ samplerate }]) -> { setParam(name, v), setBuffer(name, channels), run(inputs, n),
                                        data(name, ch), history(name), reset() }
      with the semantics of genexpr_run (x / 0 = 0, History persists, peek out of range = 0, block scope,
      comparisons are numbers). setBuffer keeps the given arrays (no copy); run returns the list of output
      arrays, which is reused by the next run. Only the constructs of the engine are translated; every other
      one raises GenError with its name.
WHY   The demo page runs the device's own engine code; a hand-written copy could differ from it.
USAGE python3 tools/genexpr_js.py gen/fft_engine.genexpr   (prints the JavaScript; tools/build_site.py uses it)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from genexpr_run import CONSTS, GenError, Parser, Translator, expand_file, find_root  # noqa: E402

# built-in -> (number of arguments, JavaScript template)
JS_OPS = {
    "abs": (1, "Math.abs({0})"), "min": (2, "_min({0}, {1})"), "max": (2, "_max({0}, {1})"),
    "floor": (1, "Math.floor({0})"), "ceil": (1, "Math.ceil({0})"), "clamp": (3, "_clamp({0}, {1}, {2})"),
    "log": (1, "Math.log({0})"), "log2": (1, "Math.log2({0})"), "log10": (1, "Math.log10({0})"),
    "exp": (1, "Math.exp({0})"), "pow": (2, "Math.pow({0}, {1})"), "dbtoa": (1, "Math.pow(10, {0} / 20)"),
    "fixnan": (1, "_fixnan({0})"), "sign": (1, "_sign({0})"),
}

COMPARE = ("==", "!=", "<", "<=", ">", ">=")

# helpers of the generated file: same edge behaviour as the Python runner
HELPERS = """var _min = function (a, b) { return b < a ? b : a; };
var _max = function (a, b) { return b > a ? b : a; };
var _clamp = function (x, lo, hi) { return x > hi ? hi : (x < lo ? lo : x); };
var _fixnan = function (x) { return x !== x ? 0 : x; };
var _sign = function (x) { return x < 0 ? -1 : (x > 0 ? 1 : x); };
var _peek = function (dc, i, ch) {
    if (!(ch >= 0 && ch < dc.length)) return 0;
    var d = dc[ch | 0];
    return (i >= 0 && i < d.length) ? d[i | 0] : 0;
};
var _poke = function (dc, v, i, ch) {
    if (!(ch >= 0 && ch < dc.length)) return;
    var d = dc[ch | 0];
    if (i >= 0 && i < d.length) d[i | 0] = v;
};"""


class Emitter:
    """Turns a validated program (functions, items, declarations) into JavaScript."""

    def __init__(self, funcs, items, decls):
        """Keep the AST and the declaration table of the Python translator."""
        self.funcs, self.items = funcs, items
        self.decls = decls
        self.user = {f[1] for f in funcs}
        self.lines, self.names = [], set()
        self.ins, self.outs = set(), set()
        self.ntmp = self.nloop = 0
        self.main = True

    def emit(self, ind, text):
        """Append one line at indent level `ind`."""
        self.lines.append("    " * ind + text)

    def tmp(self):
        """A fresh temporary variable, declared by the enclosing function."""
        self.ntmp += 1
        self.names.add("t%d" % self.ntmp)
        return "t%d" % self.ntmp

    def name(self, name):
        """JavaScript expression (also usable as assignment target) for a GenExpr name."""
        if self.main:
            kind = self.decls.get(name, ("",))[0]
            if kind == "Param":
                return "p_" + name
            if kind == "History":
                return "h_" + name
            for prefix, used in (("in", self.ins), ("out", self.outs)):
                if name.startswith(prefix) and (name[len(prefix):] == "" or name[len(prefix):].isdigit()):
                    k = int(name[len(prefix):] or 1)
                    used.add(k)
                    return "%s%d" % (prefix, k)
        if name == "samplerate":
            return "samplerate"
        if name in CONSTS:
            return repr(CONSTS[name])
        self.names.add("v_" + name)
        return "v_" + name

    def ex(self, n):
        """JavaScript expression (a number) for an AST expression."""
        k = n[0]
        if k == "num":
            return repr(float(n[1])) if n[1] != int(n[1]) else str(int(n[1]))
        if k == "id":
            return self.name(n[1])
        if k == "un" and n[1] == "-":
            return "(-%s)" % self.ex(n[2])
        if k == "tern":
            return "(%s ? %s : %s)" % (self.cond(n[1]), self.ex(n[2]), self.ex(n[3]))
        if (k == "un" and n[1] == "!") or (k == "bin" and n[1] in COMPARE + ("&&", "||")):
            return "(%s ? 1 : 0)" % self.cond(n)
        if k == "un":
            raise GenError("operator '%s' is not supported in JavaScript" % n[1])
        if k == "bin":
            op = n[1]
            if op not in ("+", "-", "*", "/"):
                raise GenError("operator '%s' is not supported in JavaScript" % op)
            a, b = self.ex(n[2]), self.ex(n[3])
            if op != "/" or (n[3][0] == "num" and n[3][1] != 0):
                return "(%s %s %s)" % (a, op, b)
            t = self.tmp()
            return "((%s = %s) !== 0 ? %s / %s : 0)" % (t, b, a, t)
        if k == "call":
            return self.call(n)
        raise GenError("expression '%s' (%s) is not supported in JavaScript" % (k, n[1]))

    def cond(self, n):
        """JavaScript condition for a GenExpr condition (nonzero = true)."""
        if n[0] == "bin" and n[1] in COMPARE:
            op = {"==": "===", "!=": "!=="}.get(n[1], n[1])
            return "(%s %s %s)" % (self.ex(n[2]), op, self.ex(n[3]))
        if n[0] == "bin" and n[1] in ("&&", "||"):
            return "(%s %s %s)" % (self.cond(n[2]), n[1], self.cond(n[3]))
        if n[0] == "un" and n[1] == "!":
            return "(!%s)" % self.cond(n[2])
        return "(%s !== 0)" % self.ex(n)

    def call(self, n):
        """User function or built-in (peek included)."""
        name, args = n[1], n[2]
        if any(a[0] for a in args):
            raise GenError("line %d: attribute '%s' of %s() is not supported in JavaScript" % (n[3], args[-1][0], name))
        if name in self.user:
            return "f_%s(%s)" % (name, ", ".join(self.ex(a[1]) for a in args))
        if name == "peek":
            store = args[0][1][1]
            idx = self.ex(args[1][1])
            if len(args) == 2 or args[2][1] == ("num", 0.0):
                t = self.tmp()
                return "((%s = %s) >= 0 && %s < n_%s ? d_%s[%s | 0] : 0)" % (t, idx, t, store, store, t)
            return "_peek(c_%s, %s, %s)" % (store, idx, self.ex(args[2][1]))
        if name in JS_OPS and len(args) == JS_OPS[name][0]:
            return JS_OPS[name][1].format(*[self.ex(a[1]) for a in args])
        raise GenError("line %d: %s() with %d arguments is not supported in JavaScript" % (n[3], name, len(args)))

    def assignment(self, s):
        """`a = e` or `a += e` as a JavaScript expression."""
        names, op, rhs = s[1], s[2], s[3]
        if len(names) != 1 or len(rhs) != 1:
            raise GenError("line %d: list assignment is not supported in JavaScript" % s[4])
        if op not in ("=", "+=", "-=", "*="):
            raise GenError("line %d: '%s' is not supported in JavaScript" % (s[4], op))
        value = self.ex(rhs[0])
        return "%s %s %s" % (self.name(names[0]), op, value)

    def statement(self, s, ind):
        """Emit one statement."""
        kind = s[0]
        if kind == "assign":
            self.emit(ind, self.assignment(s) + ";")
        elif kind == "block":
            for x in s[1]:
                self.statement(x, ind)
        elif kind == "if":
            self.emit(ind, "if %s {" % self.cond(s[1]))
            self.statement(s[2], ind + 1)
            if s[3] is not None:
                self.emit(ind, "} else {")
                self.statement(s[3], ind + 1)
            self.emit(ind, "}")
        elif kind == "for":
            init, test, update, body = s[1], s[2], s[3], s[4]
            if init[0] != "assign" or (update and update[0] != "assign"):
                raise GenError("line %d: this for header is not supported in JavaScript" % s[-1])
            self.nloop += 1
            lc = "lc%d" % self.nloop
            self.names.add(lc)
            self.emit(ind, "%s = 0;" % lc)
            self.emit(ind, "for (%s; %s; %s) {" % (self.assignment(init), self.cond(test),
                                                  self.assignment(update) if update else ""))
            self.emit(ind + 1, "if (++%s > 100000) throw new Error('line %d: too many iterations (runaway loop?)');"
                      % (lc, s[-1]))
            self.statement(body, ind + 1)
            self.emit(ind, "}")
        elif kind == "return":
            if len(s[1]) != 1:
                raise GenError("line %d: return of several values is not supported in JavaScript" % s[2])
            self.emit(ind, "return %s;" % self.ex(s[1][0]))
        elif kind == "expr" and s[1][0] == "call" and s[1][1] == "poke":
            args = s[1][2]
            if any(a[0] for a in args):
                raise GenError("line %d: poke() attributes are not supported in JavaScript" % s[2])
            store = args[0][1][1]
            value, idx = self.ex(args[1][1]), self.ex(args[2][1])
            if len(args) == 3 or args[3][1] == ("num", 0.0):
                t = self.tmp()
                self.emit(ind, "if ((%s = %s) >= 0 && %s < n_%s) d_%s[%s | 0] = %s;" % (t, idx, t, store, store, t, value))
            else:
                self.emit(ind, "_poke(c_%s, %s, %s, %s);" % (store, value, idx, self.ex(args[3][1])))
        elif kind == "expr":
            raise GenError("line %d: this statement is not supported in JavaScript" % s[2])
        else:
            raise GenError("line %d: '%s' is not supported in JavaScript" % (s[-1], kind))

    def block_of(self, emit_body):
        """Emit into a fresh line list; return (lines, local names) of that function."""
        saved, self.lines, self.names = self.lines, [], set()
        emit_body()
        body, names, self.lines = self.lines, self.names, saved
        return body, names

    def function(self, f):
        """One user function."""
        _, name, params, body, line = f
        if any(d is not None for _p, d in params):
            raise GenError("line %d: default arguments are not supported in JavaScript" % line)
        self.main = False
        lines, names = self.block_of(lambda: self.statement(body, 2))
        self.main = True
        self.emit(1, "function f_%s(%s) {" % (name, ", ".join("v_" + p for p, _d in params)))
        local = sorted(names - {"v_" + p for p, _d in params})
        if local:
            self.emit(2, "var %s;" % ", ".join(local))
        self.lines.extend(lines)
        self.emit(2, "return 0;")
        self.emit(1, "}")

    def constant(self, node):
        """JavaScript of a declaration argument."""
        return self.ex(node)

    def source(self, factory):
        """The whole factory as JavaScript text."""
        params, hists, datas, buffers = [], [], [], []
        for it in self.items:
            if it[0] != "decl":
                continue
            for name, args in it[2]:
                pos = [a[1] for a in args if a[0] is None and a[1][0] != "str"]
                named = {a[0]: self.constant(a[1]) for a in args if a[0] is not None}
                first = self.constant(pos[0]) if pos else None
                if it[1] == "Param":
                    params.append((name, named.get("default", first or "0"), named.get("min", "-Infinity"),
                                   named.get("max", "Infinity")))
                elif it[1] == "History":
                    hists.append((name, first or "0"))
                elif it[1] == "Data":
                    datas.append((name, first or "512", self.constant(pos[1]) if len(pos) > 1 else "1"))
                elif it[1] == "Buffer":
                    buffers.append(name)
                else:
                    raise GenError("line %d: %s is not supported in JavaScript" % (it[3], it[1]))

        def main_body():
            """The statements of one sample."""
            for it in self.items:
                if it[0] != "decl":
                    self.statement(it, 3)

        for f in self.funcs:
            self.function(f)
        body, names = self.block_of(main_body)
        stores = [n for n, _s, _c in datas] + buffers
        nin, nout = max(self.ins, default=0), max(self.outs, default=0)
        head = ["%s = function (options) {" % factory, '    "use strict";',
                "    var samplerate = (options && options.samplerate) || 48000;"]
        head += ["    " + h for h in HELPERS.split("\n")]
        head += ["    var P, H, D, outs = [];",
                 "    var limits = { %s };" % ", ".join("%s: [%s, %s]" % (n, lo, hi) for n, _d, lo, hi in params)]
        run = ["    function run(ins, n) {",
               "        var _i, %s;" % ", ".join(["o%d" % k for k in range(1, nout + 1)] or ["_o"])]
        for n, *_ in params:
            run.append("        var p_%s = P.%s;" % (n, n))
        for n, _init in hists:
            run.append("        var h_%s = H.%s;" % (n, n))
        for n in stores:
            run.append("        var c_%s = D.%s, d_%s = c_%s[0] || [], n_%s = d_%s.length;" % (n, n, n, n, n, n))
        for k in range(1, nin + 1):
            run.append("        var i%d = ins[%d], in%d;" % (k, k - 1, k))
        for k in range(1, nout + 1):
            run.append("        if (!outs[%d] || outs[%d].length !== n) outs[%d] = new Float64Array(n);" % ((k - 1,) * 3))
            run.append("        var out%d; o%d = outs[%d];" % (k, k, k - 1))
        if names:
            run.append("        var %s;" % ", ".join(sorted(names)))
        run.append("        for (_i = 0; _i < n; _i++) {")
        run += ["            in%d = i%d[_i];" % (k, k) for k in range(1, nin + 1)]
        run += ["            out%d = 0;" % k for k in range(1, nout + 1)]
        run += body
        run += ["            o%d[_i] = out%d;" % (k, k) for k in range(1, nout + 1)]
        run.append("        }")
        run += ["        H.%s = h_%s;" % (n, n) for n, _init in hists]
        run += ["        return outs;", "    }"]
        tail = ["    function reset() {",
                "        P = {}; H = {}; D = {};"]
        tail += ["        P.%s = _clamp(%s, limits.%s[0], limits.%s[1]);" % (n, d, n, n) for n, d, _l, _h in params]
        tail += ["        H.%s = %s;" % (n, init) for n, init in hists]
        for n, size, chans in datas:
            tail.append("        D.%s = [];" % n)
            tail.append("        for (var c_%s = 0; c_%s < %s; c_%s++) D.%s.push(new Float64Array(%s));"
                        % (n, n, chans, n, n, size))
        tail += ["        D.%s = bound.%s || [];" % (n, n) for n in buffers]
        tail += [
            "    }",
            "    var bound = {};",
            "    reset();",
            "    return {",
            "        reset: reset,",
            "        run: run,",
            "        setParam: function (name, v) {",
            "            if (!limits.hasOwnProperty(name)) throw new Error(\"no Param '\" + name + \"'\");",
            "            P[name] = _clamp(+v, limits[name][0], limits[name][1]);",
            "        },",
            "        setBuffer: function (name, channels) { bound[name] = channels; D[name] = channels; },",
            "        data: function (name, ch) { return D[name][ch || 0]; },",
            "        history: function (name) { return H[name]; }",
            "    };",
            "};",
        ]
        return "\n".join(head + self.lines + run + tail) + "\n"


def translate(text, factory="create"):
    """JavaScript `factory = function (options) {...};` for GenExpr text without include lines."""
    funcs, items = Parser(text).program()
    checker = Translator(funcs, items)
    checker.translate()                        # the runner's checks: scope, arity, declarations, compile rules
    return Emitter(funcs, items, checker.decls).source(factory if "." in factory else "var " + factory)


def engine_source(path, root=None, glob="SMOOTH_ENGINE"):
    """The file text for the page: window.<glob> = { create: function (options) {...} }."""
    body = translate(expand_file(path, root or find_root(path)), "window.%s.create" % glob)
    return ("/* engine.js -- generated by tools/genexpr_js.py from %s: the device's engine for the browser demo. */\n"
            "window.%s = window.%s || {};\n" % (Path(path).relative_to(root) if root else path, glob, glob)) + body


if __name__ == "__main__":
    sys.stdout.write(engine_source(Path(sys.argv[1]).resolve(), find_root(sys.argv[1])))
