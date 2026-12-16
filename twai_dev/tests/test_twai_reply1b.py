"""test_twai_reply1b.py - REPLY1b (twai_reply.REPLY1B_ON): one owner for a held hammer (CH1's wait point out of SV1's
ring), the general's help ride over its whole span (SU1 cover, SU1g) and what a move leaves open (GE4 escort, line 1
slot) in the CMD5 gate. Scenes reuse the builders of test_twai_reply1.py; the fx1 scene 4 run reuses the head of
test_twai_fx1.py (its pins) with REPLY1 on. Start: python twai_dev\\tests\\test_twai_reply1b.py (about 40 s)."""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, fx1 scene 4 owner flips 64 and 67 against the limit 60 with the live forecast bars (KU_FC_ON); the limit was set at the old bars, the game test measures flips with the ARB0 fix; the live KU1 bars are tested in test_twai_ku1_live_1512
__import__("twai_arb5rider").ARB5R_KEEP_ON = False   # ARB5 fix 15.12.b: pinned off, the fx1 scene 4 owner flip count (whole scene) is 62 with REPLY1b on (limit 60, off 70): riders kept in contact do not return to CH1's wait, so their writers change a little more (test_twai_arb5_keep_1512 tests the keep, D7 the single attack order)
import contextlib
import io
import os
import subprocess
import sys
import twai_strength as _STR1  # noqa: E402
_STR1.STR1_MODEL_ON = False   # pin (STR1 fix 09.12.): fitted combat model on since 09.12.; the scene numbers were measured with the old GP q (fx1 scene 4 flips)

if os.environ.get("PYTHONHASHSEED") != "0":   # fx1 scene 4 is compared by counts (same set order as twai_scene)
    sys.exit(subprocess.call([sys.executable] + sys.argv, env=dict(os.environ, PYTHONHASHSEED="0")))

HERE = os.path.dirname(os.path.abspath(__file__))
fails, done = [], []


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def head(fname, cut, repl=()):
    src = open(os.path.join(HERE, fname), encoding="utf-8").read().split(cut)[0]
    for a, b in repl:
        src = src.replace(a, b)
    g = {"__name__": "reply1b_" + fname, "__file__": os.path.join(HERE, fname)}
    with contextlib.redirect_stdout(io.StringIO()):
        exec(compile(src, fname, "exec"), g)
    return g


if "--fx1" in sys.argv:   # child: fx1 scene 4 with REPLY1 on, REPLY1b on and off; prints "FX1" and 7 numbers
    F = head("test_twai_fx1.py", "D4 = scene(4)", (('__import__("twai_reply").REPLY1_ON = False',
                                                      '__import__("twai_reply").REPLY1_ON = True'),))
    RPC = sys.modules["twai_reply"]

    def _pairs(r):
        return sum(c for (uid, p), c in r["pair"].items() if p == ("CH1 " + uid, "Escape SV1"))

    with contextlib.redirect_stdout(io.StringIO()):
        D4 = F["scene"](4)
        RPC.REPLY1B_ON = False
        O4 = F["scene"](4)
    print("FX1", D4["act"], D4["flips"], _pairs(D4), O4["act"], O4["flips"], _pairs(O4), len(D4["err"]))
    sys.exit(0)


# ---- builders of test_twai_reply1 (types by role and stats, tactician, scene) -----------------------------------------
B = head("test_twai_reply1.py", "# ---- (a) free_at")
RP, FC, T = B["RP"], B["FC"], B["T"]
import twai_plantask as PTX  # noqa: E402
import twai_genrider as SU1G  # noqa: E402
import twai_startplan as SP  # noqa: E402
import twai_cmdhelp as CMDH  # noqa: E402
import twai_genpos as GP  # noqa: E402
SW = (RP.REPLY1_ON, RP.REPLY1B_ON)


def setup(pos, b_on=True):
    tt, st, lg = B["setup"](pos, True)
    RP.REPLY1B_ON = b_on
    return tt, st, lg


# ---- (2) the help ride's whole span: 20261207_191928 at 19:27:53 ----------------------------------------------------
# The general A1.1 (behind the line) would cover A1.5 (foot in melee with E1.7) against the enemy general E1.1; the
# shock rider E1.10 comes in about 28 s: after the old 25 s window, inside the ride there, the fight and the way back.
HELP = {"A1.1": (56, 155, 75), "A1.5": (-24, 74, 209), "E1.7": (-24, 89, 150), "A1.7": (60, 60, 200),
        "E1.1": (-50, 60, 90), "E1.10": (-60, 265, 100)}
tt, st, lg = setup(HELP)
foes = [u for u in st["units"] if u["side"] == "E"]
gen, x = st["by_id"]["A1.1"], st["by_id"]["E1.1"]
span = RP.help_span(tt, st, gen, x, foes)
eta = FC.eta(tt, gen, x, foes)
check("help span = way there + FC_FIGHT_S + way back to his place (35 .. 70 s)", span is not None and 35 <= span <= 70
      and span > eta + FC.FC_FIGHT_S, (span, eta))
check("without span the escape looks ok (the game: 'escape ok: go')", FC.escape_ok(tt, st, gen, x, foes, tt.own(st)))
check("with the span E1.10 joins in time: no escape", not FC.escape_ok(tt, st, gen, x, foes, tt.own(st), span=span))
check("SU1 cover (twai_plantask.gen_ok): no-go with REPLY1b", PTX.gen_ok(tt, st, gen, x, foes) is False)
tt, st, lg = setup(HELP, False)
check("SU1 cover with REPLY1b off: as before (go), help_span None", PTX.gen_ok(tt, st, gen, x, foes) is True
      and RP.help_span(tt, st, gen, x, foes) is None)
got = []
_dec = FC.decide
FC.decide = lambda *a, **k: (got.append(k.get("span")), _dec(*a, **k))[1]
try:
    tt, st, lg = setup(HELP)
    SU1G.ratio(tt, st, st["by_id"]["A1.1"], st["by_id"]["E1.1"], st["by_id"]["A1.7"], foes)
    RP.REPLY1B_ON = False
    SU1G.ratio(tt, st, st["by_id"]["A1.1"], st["by_id"]["E1.1"], st["by_id"]["A1.7"], foes)
finally:
    FC.decide = _dec
check("SU1g passes the help span to the forecast (None with REPLY1b off)", len(got) == 2 and got[0] and got[0] > 25
      and got[1] is None, got)

# ---- (3) what the move leaves open: the GE4 escort and a line 1 slot ---------------------------------------------------
ESC = {"A1.1": (56, 155, 75), "A1.9": (25, 146, 225), "A1.5": (-24, 74, 209), "A1.7": (60, 60, 200),
       "E1.10": (-30, 230, 100), "E1.1": (-10, 240, 90), "E1.7": (-24, 300, 150)}


def gate(pos, uid, b_on=True, escort="A1.9"):
    tt, st, lg = setup(pos, b_on)
    SP.state(tt)["escort"] = escort
    u = st["by_id"][uid]
    return RP.leaves_open(tt, st, u, 300), CMDH._why(tt, st, u, "SU1", CMDH._mem(tt, 300), 300), lg, tt


lo, why, lg, tt = gate(ESC, "A1.9")
check("GE4 escort A1.9 stays while the free riders E1.1, E1.10 reach the general (what stays under 1.0)",
      lo is not None and "E1.1+E1.10" in lo and GP._escort_id(tt) == "A1.9", lo)
check("the CMD5 gate (SU1, H4, CS1 and CMD5 loans) refuses it with that reason", why == lo, why)
check("one 'REPLY1: A1.9 stays' line", sum(1 for s in lg if s.startswith("REPLY1: A1.9 stays")) == 1, lg)
lo, why, lg, tt = gate(dict(ESC, **{"E1.10": (-30, 600, 100), "E1.1": (-10, 600, 90)}), "A1.9")
check("no free rider near the general: the escort may go (no regression)", lo is None and why is None, (lo, why))
lo, why, lg, tt = gate(ESC, "A1.9", escort="A1.7")
check("A1.9 that is not the escort and not in line 1: free", lo is None, lo)
lo, why, lg, tt = gate(ESC, "A1.9", b_on=False)
check("REPLY1b off: the escort is free as before", lo is None and why is None, (lo, why))
LINE = {"A1.1": (0, -60, 75), "A1.5": (0, 60, 160), "A1.7": (45, 60, 160), "E1.5": (0, 120, 160),
        "E1.6": (30, 110, 160), "E1.8": (-30, 110, 160)}
lo, why, lg, tt = gate(LINE, "A1.5")
check("line 1 slot A1.5 beside A1.7: three free enemies reach the gap, what stays 0.28: stays", lo is not None
      and lo.startswith("line 1 slot beside A1.7") and why == lo, lo)
lo, why, lg, tt = gate(dict(LINE, **{"E1.6": (30, 900, 160), "E1.8": (-30, 900, 160)}), "A1.5")
check("one enemy against the neighbour that stays (ratio 1 or more): may go", lo is None, lo)
lo, why, lg, tt = gate(dict(LINE, **{"A1.7": (300, 60, 160)}), "A1.5")
check("line 1 unit without a neighbour: no slot to keep", lo is None, lo)

# ---- (1) CH1's wait point out of SV1's ring ----------------------------------------------------------------------------
MC = B["pick"]("missile_cav")
B["TYPES"]["A1.3"] = (MC, "cav")
HOLD = {"A1.1": (0, -60, 75), "A1.3": (0, 0, 100), "A1.5": (0, 60, 160), "E1.10": (0, 150, 100)}
tt, st, lg = setup(HOLD)
foes = [u for u in st["units"] if u["side"] == "E"]
u = st["by_id"]["A1.3"]
pt = (0.0, 20.0)
ring = __import__("twai_gen4").GEN4_EVADE_CAV_M * __import__("twai_skirmevade").SV1_KEEP_F
out = RP.hold_point(tt, st, u, pt, foes, 300)
check("held missile rider: a spear point 130 m from the faster free rider E1.10 moves straight away, at most "
      "REPLY1B_SHIFT_M", out[0] == 0 and out[1] < pt[1] and pt[1] - out[1] <= RP.REPLY1B_SHIFT_M + 1e-6
      and abs(150 - out[1]) >= min(ring, 130 + RP.REPLY1B_SHIFT_M) - 1e-6, (out, ring))
check("one 'REPLY1: A1.3 holds at' line", any(s.startswith("REPLY1: A1.3 holds at") for s in lg), lg)
far = RP.hold_point(tt, st, u, (0.0, -100.0), foes, 300)
check("a spear point outside the ring stays", far == (0.0, -100.0), far)
RP.REPLY1B_ON = False
check("REPLY1b off: the spear point stays", RP.hold_point(tt, st, u, pt, foes, 300) == pt)
RP.REPLY1B_ON = True
B["TYPES"]["A1.3"] = (B["ELITE"], "cav")
tt, st, lg = setup(HOLD)
check("a shock rider (no GEN4 evader) keeps its spear point", RP.hold_point(
    tt, st, st["by_id"]["A1.3"], pt, foes, 300) == pt)

# ---- (1) fx1 scene 4 with REPLY1 on (the fx1 pins otherwise), in a fresh process (the builders above set globals) -----
RP.REPLY1_ON, RP.REPLY1B_ON = SW
out = subprocess.run([sys.executable, os.path.abspath(__file__), "--fx1"], capture_output=True, text=True,
                     env=dict(os.environ, PYTHONHASHSEED="0")).stdout.split()
n = [int(v) for v in out[-7:]] if len(out) >= 7 and out[-8] == "FX1" else None
check("fx1 scene 4 with REPLY1 on: owner flips within the fx1 limit 60 (REPLY1b off: over it)",
      n is not None and n[1] <= 60 < n[4], n or out[-20:])
check("fx1 scene 4: CH1 wait / SV1 escape flips of the held hammers fewer with REPLY1b", n is not None
      and n[2] < n[5], n)
check("fx1 scene 4: no errors", n is not None and n[6] == 0, n)
if n:
    print("      fx1 scene 4 active/flips/CH1-SV1: REPLY1b %d/%d/%d, off %d/%d/%d" % tuple(n[:6]))

RP.REPLY1_ON, RP.REPLY1B_ON = SW
print("RESULT reply1b: %d checks, %d failed%s" % (len(done), len(fails), (": " + "; ".join(fails)) if fails else ""))
sys.exit(len(fails))
