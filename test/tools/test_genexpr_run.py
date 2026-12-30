"""Tests of tools/genexpr_run.py: the offline GenExpr runner (language core, declarations, built-ins, the shipped gen files).

Every expectation is derived by hand, from a closed form (one-pole step response), from scipy (RBJ biquads) or from
the independent hand-written Python model of the fixture gen~ in fixtures/stereo_split (cross-check); the runner is never mocked.
"""
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

from genexpr_run import GenProgram, GenError, main as cli_main  # noqa: E402


def run(src, inputs=None, n=None, sr=48000, params=None):
    """Compile `src` (no includes) and run it; returns the per-channel output lists."""
    g = GenProgram.from_source(src, samplerate=sr)
    for k, v in (params or {}).items():
        g.set_param(k, v)
    return g.run(inputs or [], n=n)


def first(src, **kw):
    """Output 1, sample 0 of a one-sample run."""
    g = GenProgram.from_source(src, samplerate=kw.get("sr", 48000))
    return g.run([], n=1)[0][0]


# ================================================================ expressions
def test_arithmetic_follows_c_precedence_and_left_associativity():
    assert first("out1 = 2 + 3 * 4;") == 14.0
    assert first("out1 = (2 + 3) * 4;") == 20.0
    assert first("out1 = 10 - 4 - 3;") == 3.0
    assert first("out1 = 100 / 10 / 5;") == 2.0
    assert first("out1 = 2 * 3 % 4;") == 2.0
    assert first("out1 = -2 * 3;") == -6.0
    assert first("out1 = 1 + 1 == 2;") == 1.0
    assert first("out1 = 1 < 2 && 2 < 3;") == 1.0
    assert first("out1 = 0 || 0;") == 0.0
    assert first("out1 = 1 || 0 && 0;") == 1.0       # && binds tighter than ||


def test_unary_not_gives_one_for_zero_and_zero_otherwise():
    assert first("out1 = !0;") == 1.0
    assert first("out1 = !5;") == 0.0
    assert first("out1 = -(3 - 5);") == 2.0


def test_ternary_picks_a_branch_and_chains_to_the_right():
    out = run("out1 = in1 > 0.5 ? 1 : -1;", [[0.0, 1.0, 0.5, 0.6]])
    assert out[0] == [-1.0, 1.0, -1.0, 1.0]
    out = run("out1 = in1 < 1 ? 10 : in1 < 2 ? 20 : 30;", [[0.5, 1.5, 2.5]])
    assert out[0] == [10.0, 20.0, 30.0]


def test_a_single_bare_expression_is_assigned_to_out1():
    assert run("in1 * 2", [[1.0, 2.5]])[0] == [2.0, 5.0]


def test_compound_assignment_operators():
    assert first("x = 1; x += 2; x *= 3; x -= 1; x /= 4; out1 = x;") == 2.0
    assert first("x = 7; x %= 4; out1 = x;") == 3.0


def test_inputs_outputs_and_samplerate_constant():
    out = run("out1 = in1 + in2; out2 = in1 - in2;", [[1.0, 2.0], [0.5, 4.0]])
    assert out == [[1.5, 6.0], [0.5, -2.0]]
    assert first("out1 = samplerate;", sr=44100) == 44100.0
    assert run("out1 = in1;", n=3)[0] == [0.0, 0.0, 0.0]       # missing input channel reads 0
    assert run("out1 = 1; out2 = 2;", n=1) == [[1.0], [2.0]]
    assert run("out2 = in1;", [[3.0]])[0] == [0.0]             # an output that is never assigned stays 0


def test_multiple_assignment_pads_with_zero_and_truncates():
    out = run("a, b = 5; c, d = 1, 2, 3; out1 = a; out2 = b; out3 = c; out4 = d;", n=1)
    assert [o[0] for o in out] == [5.0, 0.0, 1.0, 2.0]


# ================================================================ control flow
def test_if_else_if_chain():
    src = "if (in1 > 0.5) { out1 = 1; } else if (in1 > 0.25) { out1 = 2; } else { out1 = 3; }"
    assert run(src, [[0.9, 0.3, 0.1]])[0] == [1.0, 2.0, 3.0]


def test_while_for_break_continue_match_the_documented_examples():
    assert first("i = 0; val = 0; while (i < 10) { i += 1; val += i; } out1 = val;") == 55.0
    assert first("val = 0; for (i = 0; i < 10; i += 1) { val += i; } out1 = val;") == 45.0
    assert first("val = 0; for (i = 0; i < 10; i += 1) { if (val > 20) { break; } val += i; } out1 = val;") == 21.0
    assert first("val = 0; for (i = 0; i < 10; i += 1) { if (val == 6) { continue; } val += i; } out1 = val;") == 6.0


def test_a_variable_set_before_a_block_keeps_the_value_assigned_inside():
    assert first("x = 0; if (1) { x = 5; } out1 = x;") == 5.0


def test_a_variable_first_assigned_in_a_block_is_not_defined_after_it():
    with pytest.raises(GenError, match="not defined"):
        GenProgram.from_source("if (in1 > 0) { t = 1; } out1 = t;", samplerate=48000)
    with pytest.raises(GenError, match="not defined"):
        GenProgram.from_source("for (i = 0; i < 2; i += 1) { t = i; } out1 = t;", samplerate=48000)


# ================================================================ functions
def test_user_function_single_and_multiple_return_values():
    src = "sq(x) { return x * x; } pair(a, b) { return a + b, a - b; } out1 = sq(in1) + 1; s, d = pair(in1, in2); out2 = s; out3 = d;"
    out = run(src, [[3.0], [1.0]])
    assert [o[0] for o in out] == [10.0, 4.0, 2.0]


def test_function_early_return_and_nested_calls():
    src = "f(x) { if (x > 1) { return 10; } return x; } g(x) { return f(x) + f(x * 2); } out1 = g(in1);"
    assert run(src, [[0.25, 0.75, 2.0]])[0] == [0.75, 10.75, 20.0]


def test_function_default_argument():
    assert first("f(a, b = 2) { return a * b; } out1 = f(5);") == 10.0
    assert first("f(a, b = 2) { return a * b; } out1 = f(5, 3);") == 15.0


def test_function_defined_after_a_statement_is_an_error():
    with pytest.raises(GenError, match="before"):
        GenProgram.from_source("out1 = 1; f(x) { return x; }", samplerate=48000)


def test_function_cannot_see_variables_of_the_main_body():
    with pytest.raises(GenError, match="not defined"):
        GenProgram.from_source("f(x) { return x + y; } y = 1; out1 = f(1);", samplerate=48000)


# ================================================================ errors
def test_errors_name_the_line_and_the_problem():
    with pytest.raises(GenError, match="line 2"):
        GenProgram.from_source("out1 = 1;\nout2 = ;", samplerate=48000)
    with pytest.raises(GenError, match="nosuchfunc"):
        GenProgram.from_source("out1 = nosuchfunc(1);", samplerate=48000)
    with pytest.raises(GenError, match="y"):
        GenProgram.from_source("out1 = y;", samplerate=48000)
    with pytest.raises(GenError, match="wrong number"):
        GenProgram.from_source("f(a) { return a; } out1 = f(1, 2);", samplerate=48000)


# ================================================================ declarations: Param / History / Data / Buffer / Delay
def test_param_default_and_set_by_name_with_clamping():
    g = GenProgram.from_source("Param gain(0.5, min=0, max=2); out1 = in1 * gain;", samplerate=48000)
    assert g.run([[2.0]])[0] == [1.0]
    g.set_param("gain", 1.5)
    assert g.run([[2.0]])[0] == [3.0]
    g.set_param("gain", 9)                      # above max: clamped like gen~
    assert g.run([[1.0]])[0] == [2.0]
    with pytest.raises(GenError, match="nosuch"):
        g.set_param("nosuch", 1)


def test_history_counts_and_starts_at_its_initial_value():
    assert run("History c(10); c = c + 1; out1 = c;", n=3)[0] == [11.0, 12.0, 13.0]


def test_history_read_before_assignment_is_the_previous_sample():
    out = run("History h(0); out1 = h; h = in1;", [[5.0, 6.0, 7.0]])
    assert out[0] == [0.0, 5.0, 6.0]


def test_history_keeps_its_value_between_run_calls():
    g = GenProgram.from_source("History c(0); c = c + 1; out1 = c;", samplerate=48000)
    assert g.run([], n=2)[0] == [1.0, 2.0]
    assert g.run([], n=2)[0] == [3.0, 4.0]


def test_one_pole_step_response_matches_the_closed_form():
    a = 0.1
    out = run("Param a(0.1); History y(0); y = y + a * (in1 - y); out1 = y;", [[1.0] * 20])[0]
    assert out == pytest.approx([1 - (1 - a) ** (k + 1) for k in range(20)], abs=1e-12)


def test_delay_read_before_write_is_n_samples():
    out = run("Delay d(8); out1 = d.read(2); d.write(in1);", [[1.0, 2.0, 3.0, 4.0, 5.0]])
    assert out[0] == [0.0, 0.0, 1.0, 2.0, 3.0]


def test_delay_read_after_write_counts_the_new_sample_as_zero_back():
    out = run("Delay d(8); d.write(in1); out1 = d.read(0);", [[1.0, 2.0, 3.0]])
    assert out[0] == [1.0, 2.0, 3.0]


def test_delay_fractional_read_interpolates_linearly_and_none_truncates():
    x = [[0.0, 10.0, 20.0, 40.0]]
    assert run("Delay d(8); out1 = d.read(1.5); d.write(in1);", x)[0] == [0.0, 0.0, 5.0, 15.0]
    assert run('Delay d(8); out1 = d.read(1.5, "none"); d.write(in1);', x)[0] == [0.0, 0.0, 10.0, 20.0]


def test_delay_read_is_limited_to_the_declared_size():
    out = run("Delay d(3); out1 = d.read(100); d.write(in1);", [[1.0, 2.0, 3.0, 4.0, 5.0]])
    assert out[0] == [0.0, 0.0, 0.0, 1.0, 2.0]


def test_data_peek_poke_and_dim_channels():
    g = GenProgram.from_source("Data t(4, 2); poke(t, in1 * 2, 1); poke(t, 7, 2, 1); out1 = peek(t, 1); out2 = peek(t, 2, 1);"
                               "out3 = dim(t); out4 = channels(t);", samplerate=48000)
    out = g.run([[3.0]])
    assert [o[0] for o in out] == [6.0, 7.0, 4.0, 2.0]
    assert g.data("t", 0) == [0.0, 6.0, 0.0, 0.0] and g.data("t", 1) == [0.0, 0.0, 7.0, 0.0]


def test_peek_out_of_range_reads_zero_and_poke_out_of_range_writes_nothing():
    g = GenProgram.from_source("Data t(3); poke(t, 5, in1); out1 = peek(t, in2);", samplerate=48000)
    assert g.run([[3.0, -1.0, 2.0, 0.5], [0.0, 3.0, 2.0, 2.7]])[0] == [0.0, 0.0, 5.0, 5.0]   # index 3 of 3 and -1 are out; 2.7 reads frame 2
    assert g.data("t") == [5.0, 0.0, 5.0]


def test_peek_boundmode_clamp_and_wrap():
    g = GenProgram.from_source('Buffer b; out1 = peek(b, in1, boundmode="clamp"); out2 = peek(b, in1, boundmode="wrap");', samplerate=48000)
    g.set_buffer("b", [10.0, 20.0, 30.0])
    out = g.run([[-2.0, 4.0]])
    assert out == [[10.0, 30.0], [20.0, 20.0]]      # wrap: -2 -> 1, 4 -> 1


def test_buffer_is_empty_until_registered_and_writable_by_the_program():
    g = GenProgram.from_source('Buffer b("x"); poke(b, 9, 0); out1 = peek(b, 0); out2 = dim(b);', samplerate=48000)
    assert g.run([], n=1) == [[0.0], [0.0]]          # unbound: reads 0, dim 0
    g.set_buffer("b", [0.0] * 4)
    assert g.run([], n=1) == [[9.0], [4.0]]
    assert g.buffer("b") == [9.0, 0.0, 0.0, 0.0]


def test_declaration_errors():
    for bad, msg in [("Param p(1); Param p(2);", "twice"), ("Param p(1); p = 2;", "cannot assign"),
                     ("if (1) { History h(0); }", "top level"), ("Delay d(4); out1 = d;", "cannot be read"),
                     ("out1 = in1.foo;", "not supported"), ("Param p(1, bogus=3);", "bogus")]:
        with pytest.raises(GenError, match=msg):
            GenProgram.from_source(bad, samplerate=48000)


# ================================================================ built-in math operators
@pytest.mark.parametrize("expr, expected", [
    ("abs(-3)", 3.0), ("min(2, 5)", 2.0), ("max(2, 5)", 5.0), ("floor(-1.5)", -2.0), ("ceil(-1.5)", -1.0),
    ("trunc(-1.5)", -1.0), ("round(2.5)", 3.0), ("round(-2.5)", -3.0), ("sign(-3)", -1.0), ("sign(0)", 0.0),
    ("fract(-1.25)", -0.25), ("fract(1.25)", 0.25), ("mod(5.5, 2)", 1.5), ("mod(-5.5, 2)", -1.5), ("mod(3, 0)", 0.0),
    ("7 % 4", 3.0), ("3 / 0", 0.0), ("clamp(5, 0, 1)", 1.0), ("clamp(-5, 0, 1)", 0.0), ("clamp(0.25)", 0.25),
    ("clip(5, -2, 2)", 2.0), ("mix(2, 4, 0.25)", 2.5), ("scale(5, 0, 10, 0, 100)", 50.0), ("scale(0.5, 0, 1, 10, 20)", 15.0),
    ("wrap(1.25, 0, 1)", 0.25), ("wrap(-0.25, 0, 1)", 0.75), ("fold(1.25, 0, 1)", 0.75), ("fold(-0.25, 0, 1)", 0.25),
    ("pow(2, 10)", 1024.0), ("sqrt(81)", 9.0), ("exp(0)", 1.0), ("log(1)", 0.0), ("log10(1000)", 3.0), ("log2(8)", 3.0),
    ("exp2(3)", 8.0), ("hypot(3, 4)", 5.0), ("absdiff(2, 5)", 3.0), ("neg(4)", -4.0), ("step(0.5, 0.7)", 1.0),
    ("step(0.5, 0.2)", 0.0), ("mstosamps(10)", 480.0), ("sampstoms(480)", 10.0), ("degtorad(180)", math.pi),
    ("radtodeg(pi)", 180.0), ("atan2(1, 1)", math.pi / 4), ("sin(pi / 2)", 1.0), ("cos(0)", 1.0), ("tanh(0)", 0.0),
    ("isnan(sqrt(-1))", 1.0), ("fixdenorm(0.5)", 0.5), ("mtof(69)", 440.0), ("ftom(880)", 81.0),
    ("pi", math.pi), ("twopi", 2 * math.pi), ("halfpi", math.pi / 2), ("5 & 3", 1.0), ("5 | 3", 7.0), ("1 << 3", 8.0),
])
def test_builtin_operator_values(expr, expected):
    assert first(f"out1 = {expr};") == pytest.approx(expected, abs=1e-12)


def test_dbtoa_and_atodb_are_inverse_decibel_conversions():
    assert first("out1 = dbtoa(-6.020599913279624);") == pytest.approx(0.5, abs=1e-12)
    assert first("out1 = dbtoa(20);") == pytest.approx(10.0, abs=1e-12)
    assert first("out1 = atodb(0.1);") == pytest.approx(-20.0, abs=1e-12)


def test_fixdenorm_zeroes_only_denormal_numbers():
    assert first("out1 = fixdenorm(1e-310);") == 0.0
    assert first("out1 = fixdenorm(-1e-310);") == 0.0
    assert first("out1 = fixdenorm(3e-308);") == 3e-308       # smallest normal double is 2.2e-308


def test_invalid_math_follows_c_not_python_exceptions():
    assert math.isnan(first("out1 = sqrt(-4);"))
    assert first("out1 = log(0);") == -math.inf
    assert math.isnan(first("out1 = pow(-8, 0.5);"))
    assert first("out1 = exp(1000);") == math.inf


def test_unsupported_operators_are_errors_not_silent():
    for bad in ("out1 = noise();", "out1 = scale(0.5, 0, 1, 0, 1, 2);", "out1 = smoothstep(0, 1, 0.5);", 'require("x"); out1 = 1;'):
        with pytest.raises(GenError):
            GenProgram.from_source(bad, samplerate=48000)


# ================================================================ the shipped gen files
import subprocess  # noqa: E402
import time  # noqa: E402

import numpy as np  # noqa: E402
from scipy.signal import lfilter  # noqa: E402

FIX = "test/tools/fixtures"
STEREO = ROOT / FIX / "stereo_split"          # self-contained second project: instances and a Python model
TOOL = str(ROOT / "tools" / "genexpr_run.py")


def test_envelope_part_follows_attack_and_release_closed_forms():
    g = GenProgram.from_file(f"{FIX}/envelope_host.genexpr", root=ROOT, samplerate=48000)
    sr = 48000.0
    att, rel = math.exp(-1 / (0.010 * sr)), math.exp(-1 / (0.100 * sr))
    up = g.run([[1.0] * 2000])[0]
    assert up == pytest.approx([1 - att ** (k + 1) for k in range(2000)], abs=1e-12)    # step up: 1 - exp(-t / 10 ms)
    down = g.run([[0.0] * 3000])[0]
    assert down == pytest.approx([up[-1] * rel ** (k + 1) for k in range(3000)], rel=1e-9)  # fall: exp(-t / 100 ms)


def rbj(kind, fc, q, fs):
    """RBJ cookbook low / high-pass coefficients (b, a), derived here independently of the gen file."""
    w0 = 2 * math.pi * fc / fs
    cs, al = math.cos(w0), math.sin(w0) / (2 * q)
    a0 = 1 + al
    b = [(1 - cs) / 2, 1 - cs, (1 - cs) / 2] if kind == "lp" else [(1 + cs) / 2, -(1 + cs), (1 + cs) / 2]
    return np.array(b) / a0, np.array([1.0, -2 * cs / a0, (1 - al) / a0])


def cascade(kind, x, fc, qs, fs):
    """Series of RBJ biquads with the given Q values applied with scipy's lfilter."""
    for q in qs:
        b, a = rbj(kind, fc, q, fs)
        x = lfilter(b, a, x)
    return x


BW4 = [1 / (2 * math.cos(math.pi / 8)), 1 / (2 * math.cos(3 * math.pi / 8))]       # 4th-order Butterworth section Qs
SLOPES = {0: ([0.5], -1.0), 1: ([1 / math.sqrt(2)] * 2, 1.0), 2: (BW4 * 2, 1.0)}   # Q chain, high-band polarity


@pytest.mark.parametrize("slope", [0, 1, 2])
def test_biquad_crossover_equals_scipy_rbj_cascades(slope):
    rng = np.random.default_rng(slope)
    xl, xr = rng.standard_normal(3000), rng.standard_normal(3000)
    g = GenProgram.from_file(f"{FIX}/biquad_host.genexpr", root=ROOT, samplerate=48000)
    g.set_param("xover", 180.0)
    g.set_param("slope", slope)
    lo_l, lo_r, hi_l, hi_r = g.run([xl.tolist(), xr.tolist()])
    qs, pol = SLOPES[slope]
    assert lo_l == pytest.approx(cascade("lp", xl, 180.0, qs, 48000), abs=1e-9)
    assert lo_r == pytest.approx(cascade("lp", xr, 180.0, qs, 48000), abs=1e-9)
    assert hi_l == pytest.approx(pol * cascade("hp", xl, 180.0, qs, 48000), abs=1e-9)
    assert hi_r == pytest.approx(pol * cascade("hp", xr, 180.0, qs, 48000), abs=1e-9)


def test_biquad_crossover_low_plus_high_sums_to_an_allpass():
    g = GenProgram.from_file(f"{FIX}/biquad_host.genexpr", root=ROOT, samplerate=48000)
    g.set_param("slope", 1)
    n = 16384
    out = g.run([[1.0] + [0.0] * (n - 1), [0.0] * n])
    total = np.array(out[0]) + np.array(out[2])
    assert np.abs(np.fft.rfft(total)) == pytest.approx(np.ones(n // 2 + 1), abs=1e-6)     # LR4: |LP + HP| = 1


def test_biquad_crossover_clamps_the_cutoff_to_40_500_hz():
    g = GenProgram.from_file(f"{FIX}/biquad_host.genexpr", root=ROOT, samplerate=48000)
    g.set_param("xover", 5000.0)
    x = np.random.default_rng(5).standard_normal(500)
    lo = g.run([x.tolist(), x.tolist()])[0]
    assert lo == pytest.approx(cascade("lp", x, 500.0, [1 / math.sqrt(2)] * 2, 48000), abs=1e-9)


def test_check_cli_passes_every_gen_file_of_this_project_and_the_fixture(capsys):
    for proj, entries in ((ROOT, ("fft_engine", "io", "view_power")), (STEREO, ("main",))):
        for name in entries:
            assert cli_main([str(proj / "gen" / f"{name}.genexpr"), "--check"]) == 0
            assert "OK" in capsys.readouterr().out
        for part in sorted((proj / "gen" / "lib").glob("*.genexpr")):
            assert cli_main([str(part), "--check", "--part"]) == 0, part
            assert "OK" in capsys.readouterr().out


def test_check_cli_script_rejects_a_broken_file_with_the_line(tmp_path):
    bad = ROOT / FIX / "broken.genexpr"
    bad.write_text("out2 = 1;\nout1 = in1 +;\n")
    try:
        r = subprocess.run([sys.executable, TOOL, str(bad), "--check"], capture_output=True, text=True)
        assert r.returncode == 1 and "line 2" in r.stdout
        assert cli_main([str(bad), "--check"]) == 1
    finally:
        bad.unlink()


def test_check_cli_reports_a_block_scope_error_in_a_real_file():
    bad = ROOT / FIX / "scope_broken.genexpr"
    bad.write_text("if (in1 > 0) {\n    t = 1;\n}\nout1 = t;\n")
    try:
        assert cli_main([str(bad), "--check"]) == 1
    finally:
        bad.unlink()


def test_stereo_fixture_gen_matches_the_independent_python_model_sample_exactly():
    sys.path.insert(0, str(STEREO / "test" / "sim"))
    from gen_model import Gen
    n, sr = 4800, 48000
    rng = np.random.default_rng(7)
    t = np.arange(n) / sr
    xl = 0.3 * rng.standard_normal(n) + 0.5 * np.sin(2 * np.pi * 440 * t)
    xr = 0.2 * rng.standard_normal(n) + 0.4 * np.sin(2 * np.pi * 1200 * t)
    for pos, width, ag in [(0.0, 100.0, 1.0), (20.0, 60.0, 1.0), (-35.0, -80.0, 0.0)]:
        g = GenProgram.from_file(str(STEREO / "gen" / "main.genexpr"), root=STEREO, samplerate=sr)
        g.set_buffer("metaBuf", [0.0] * 16)
        g.set_buffer("grainBuf", [0.0] * 5120)
        for k, v in (("panPos", pos), ("panWidth", width), ("autoGain", ag)):
            g.set_param(k, v)
        m = Gen(sr)
        m.panPos, m.panWidth, m.autoGain = pos, width, ag
        out = g.run([xl.tolist(), xr.tolist()])
        ml, mr = m.run(xl, xr)
        assert np.array(out[0]) == pytest.approx(ml, abs=1e-9)
        assert np.array(out[1]) == pytest.approx(mr, abs=1e-9)
        assert g.buffer("metaBuf")[:13] == pytest.approx(m.meta[:13], abs=1e-9)
        assert g.buffer("grainBuf") == pytest.approx(m.grain, abs=1e-9)


def test_sixty_biquad_loop_runs_fast_enough():
    src = """
    Data co(300); Data st(240); History init(0);
    if (init == 0) { for (k = 0; k < 60; k += 1) { poke(co, 0.2, k * 5); poke(co, 0.1, k * 5 + 1); poke(co, 0.2, k * 5 + 2);
        poke(co, -0.3, k * 5 + 3); poke(co, 0.1, k * 5 + 4); } init = 1; }
    x = in1;
    for (k = 0; k < 60; k += 1) {
        b = k * 5; s = k * 4;
        y = peek(co, b) * x + peek(co, b + 1) * peek(st, s) + peek(co, b + 2) * peek(st, s + 1) - peek(co, b + 3) * peek(st, s + 2) - peek(co, b + 4) * peek(st, s + 3);
        poke(st, x, s); poke(st, peek(st, s), s + 1); poke(st, y, s + 2); poke(st, peek(st, s + 2), s + 3);
        x = y;
    }
    out1 = x;
    """
    g = GenProgram.from_source(src, samplerate=48000)
    x = np.random.default_rng(1).standard_normal(4000).tolist()
    t0 = time.perf_counter()
    out = g.run([x])[0]
    rate = len(x) / (time.perf_counter() - t0)
    assert all(math.isfinite(v) for v in out)
    assert rate >= 20000, f"{rate:.0f} samples/s"


def test_shipped_io_passes_audio_through_and_publishes_the_peak_meter():
    g = GenProgram.from_file("gen/io.genexpr", root=ROOT, samplerate=48000)
    g.set_buffer("metaBuf", [0.0] * 16)
    x = [0.5] * 255 + [0.25]
    zero = [0.0] * 256
    out = g.run([x, [-0.25] * 256, zero, zero, [0.125] * 256, [-0.5] * 256])
    assert out[0] == [0.125] * 256 and out[1] == [-0.5] * 256           # the outputs are the pfft~ audio (in5 / in6), bit-exact
    meta = g.buffer("metaBuf")
    assert meta[0] == pytest.approx(0.5 * math.exp(-1 / (0.3 * 48000)), rel=1e-12)   # peak 0.5 decayed one sample
    assert meta[1] == 0.25                                               # constant input: the peak is simply held
    assert meta[4] == 48000.0


def test_call_runs_a_top_level_function_of_a_real_file():
    g = GenProgram.from_file(str(STEREO / "gen" / "lib" / "stereo_funcs.genexpr"), root=STEREO, samplerate=48000)
    assert g.call("stereoPos", 1.0, 1.0) == pytest.approx(0.0, abs=1e-12)     # equal powers = centre
    assert g.call("stereoPos", 0.0, 1.0) == pytest.approx(1.0, abs=1e-12)     # right only
    assert g.call("stereoPos", 0.0, 0.0) == 0.0                               # silence
    assert g.call("stereoCorr", 1.0, 1.0, -1.0) == pytest.approx(-1.0, abs=1e-12)
    assert g.call("autoGainDb", 1.0, 1.0, 0.0, 1.0, 0.0, 0.0, 1.0) == pytest.approx(0.0, abs=1e-12)   # identity matrix


# ================================================================ runaway loop guard (gen~ aborts a loop past 100000 iterations)
def test_an_endless_while_loop_raises_a_runaway_error_like_gen():
    with pytest.raises(GenError, match="runaway"):
        first("x = 0; while (1) { x += 1; } out1 = x;")


def test_an_endless_for_loop_raises_a_runaway_error_like_gen():
    with pytest.raises(GenError, match="runaway"):
        first("x = 0; for (i = 0; i < 1; i += 0) { x += 1; } out1 = x;")


def test_a_loop_of_exactly_the_limit_runs_and_one_more_raises():
    assert first("x = 0; for (i = 0; i < 100000; i += 1) { x += 1; } out1 = x;") == 100000.0
    with pytest.raises(GenError, match="runaway"):
        first("x = 0; for (i = 0; i < 100001; i += 1) { x += 1; } out1 = x;")


def test_the_limit_counts_per_loop_run_not_per_program():
    # two loops of 60000 each = 120000 iterations in one sample, each loop under the limit
    assert first("x = 0; for (i = 0; i < 60000; i += 1) { x += 1; } for (j = 0; j < 60000; j += 1) { x += 1; } out1 = x;") == 120000.0
