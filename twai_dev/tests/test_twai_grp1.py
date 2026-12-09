"""test_twai_grp1.py - GRP1 (twai_grpcheck.GRP1_ON): formations, lines and groups measure themselves against where they
go and what they leave. Board gate (reserve commit, cavalry hammer, line 2 relieve, CMD5c commit), forecast path
joiners (REPLY1 part d), leaves() for GEN3 mates and H2, CMD1 sector power through tac.power, the 20261207_191928
scenes of test_twai_reply1 / reply1b with STR1_GLOBAL_ON, full Tactician.step on and off. Scenes reuse the builders of
test_twai_reply1.py. Start: python twai_dev\\tests\\test_twai_grp1.py (about 90 s)."""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import contextlib
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
fails, done = [], []


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def head(fname, cut):
    src = open(os.path.join(HERE, fname), encoding="utf-8").read().split(cut)[0]
    g = {"__name__": "grp1_" + fname, "__file__": os.path.join(HERE, fname)}
    with contextlib.redirect_stdout(io.StringIO()):
        exec(compile(src, fname, "exec"), g)
    return g


import twai_strength as STR  # noqa: E402
STR.STR1_MODEL_ON = False   # pin (STR1 fix 09.12.): fitted combat model on since 09.12.; the scene numbers were measured with the old GP q (line 2 relieve scene)
B = head("test_twai_reply1.py", "# ---- (a) free_at")
CMD, CG, FC, RP = B["CMD"], B["CG"], B["FC"], B["RP"]
import twai_grpcheck as GRP  # noqa: E402
import twai_genrear as GR3  # noqa: E402
import twai_strength as STR  # noqa: E402
SW = GRP.GRP1_ON
ROLES = {"A1.1": "general", "A1.10": "hammer_right", "A1.6": "hammer_right", "A1.2": "hammer_right",
         "A1.5": "line1", "A1.7": "line1", "A1.3": "reserve", "A1.4": "line2"}


def setup(pos, on=True):
    GRP.GRP1_ON = on
    tt, st, lg = B["setup"](pos, True, 300, ROLES)
    return tt, st, lg, CMD.build(tt, st, [])


def grp(lg):
    return [x for x in lg if x.startswith("GRP1")]


# ---- (1) reserve commit: the enemy there plus late joiners (49 s, after the old 25 s window) beat it ---------------------
R = {"A1.1": (0, -40, 100), "A1.5": (-100, 60, 160), "E1.5": (-100, 75, 160), "A1.7": (100, 60, 160),
     "E1.7": (100, 75, 160), "A1.3": (0, -10, 160), "A1.4": (-100, 20, 160), "E1.8": (140, 140, 160),
     "E1.9": (60, 140, 160)}
tt, st, lg, b = setup(R)
ok, why = GRP.check(tt, st, b, {"main": "right"}, "reserve", "commit right")
check("reserve commit right: A1.3 + A1.7 against E1.7 plus E1.8, E1.9 joining in 49 s (span) fails", not ok
      and "ratio" in (why or ""), why)
g = GRP.gate(tt, st, b, {"main": "right", "formations": {"reserve": "commit right", "line1": "hold"}})
check("gate: the reserve gets its safe task wait, line 1 hold untouched", g["formations"] == {
    "reserve": "wait", "line1": "hold"}, g["formations"])
check("log: one 'GRP1: reserve commit right -> wait: ...' line saying why", any(
    x.startswith("GRP1: reserve commit right -> wait: A1.3 to right") for x in lg), grp(lg))
ans = GRP.big(tt, st, b, "right", "commit reserve", "need 900, help 980", ["A1.3"])
check("CMD5c: the same commit as an answer becomes hold, no units, the why from GRP1", ans[0] == "hold"
      and ans[2] == [] and ans[1].startswith("GRP1: "), ans)
R0 = {k: v for k, v in R.items() if k not in ("E1.8", "E1.9")}
tt, st, lg, b = setup(R0)
check("reserve commit right without the joiners: A1.3 + A1.7 beat E1.7, the commit stays (no regression)",
      GRP.check(tt, st, b, {"main": "right"}, "reserve", "commit right") == (True, None))
tt, st, lg, b = setup(R, False)
g = GRP.gate(tt, st, b, {"main": "right", "formations": {"reserve": "commit right"}})
check("switch off: the commit stays (old), no GRP1 line", g["formations"]["reserve"] == "commit right"
      and not grp(lg), grp(lg))

# ---- (2) cavalry hammer on an outnumbered wing gives cover; on a wing it beats it hammers -----------------------------
W = {"A1.1": (0, -40, 100), "A1.5": (0, 60, 160), "E1.5": (0, 75, 160), "A1.10": (160, 80, 90),
     "E1.1": (190, 170, 100), "E1.10": (205, 170, 100)}
tt, st, lg, b = setup(W)
ok, why = GRP.check(tt, st, b, {"main": "right"}, "cavalry", "hammer right")
check("hammer right: the lone light rider A1.10 against E1.1 + E1.10 fails (forecast or escape)", not ok, why)
g = GRP.gate(tt, st, b, {"main": "right", "formations": {"cavalry": "hammer right"}})
check("gate: cavalry gets cover", g["formations"]["cavalry"] == "cover", g)
WS = {"A1.1": (0, -40, 100), "A1.5": (0, 60, 160), "E1.5": (0, 75, 160), "A1.10": (160, 80, 90),
      "A1.6": (175, 80, 100), "A1.2": (190, 80, 100), "E1.10": (205, 170, 25)}
tt, st, lg, b = setup(WS)
check("hammer right: three riders against a worn E1.10 (25 men) hammer (no regression)",
      GRP.check(tt, st, b, {"main": "right"}, "cavalry", "hammer right") == (True, None))

# ---- (3) line 2 relieve does not leave line 1's flank open to a free enemy that reaches it ----------------------------
L2 = dict(R0, **{"E1.10": (-520, 60, 100)})   # reaches A1.5 in 60 s, never E1.7 within the 84 s span
tt, st, lg, b = setup(L2)
b["sectors"]["right"].update(cls_stable="weak", contact=1)
ok, why = GRP.check(tt, st, b, {"main": "right"}, "line2", "relieve")
check("line 2 relieve to the weak right: the free rider E1.10 reaches line 1 left (A1.5 in melee) in the span: fails",
      not ok and "line 1 in left" in (why or "") and "E1.10" in why, why)
check("gate: line 2 gets hold", GRP.gate(tt, st, b, {"main": "right", "formations": {"line2": "relieve"}})[
    "formations"]["line2"] == "hold")
tt, st, lg, b = setup(R0)
b["sectors"]["right"].update(cls_stable="weak", contact=1)
check("line 2 relieve without a free enemy at line 1 left: passes",
      GRP.check(tt, st, b, {"main": "right"}, "line2", "relieve") == (True, None))
CL = sys.modules["twai_cmdline"]
src = open(CL.__file__, encoding="utf-8").read()
check("CMD6 reads line 2 hold (no weak-sector focus) behind GRP1_ON", 'get("line2") == "hold"' in src
      and "GRP1_ON" in src)

# ---- (4) a move past free enemy riders counts them (REPLY1 part d) ----------------------------------------------------
P = {"A1.1": (0, -200, 100), "A1.10": (0, 0, 90), "E1.7": (0, 300, 160), "E1.10": (40, 40, 100)}
GRP.GRP1_PATH_ON, _po = True, GRP.GRP1_PATH_ON   # every forecast caller (staged off); the board checks count them always
for on in (True, False):
    tt, st, lg, b = setup(P, on)
    foes = [u for u in st["units"] if u["side"] == "E"]
    u, x = st["by_id"]["A1.10"], st["by_id"]["E1.7"]
    pj = GRP.path_joiners(tt, st, u, x, foes, {"E1.7"}, tt.own(st), FC.FC_WINDOW_S)
    FC.decide(tt, st, u, x, foes, tt.own(st), who="T")
    fl = [y for y in lg if y.startswith("T: forecast")]
    if on:
        check("path joiners: E1.10 beside the way (37 s from E1.7, outside the window) reaches his side early",
              [f["id"] for f, _ in pj] == ["E1.10"] and pj[0][1] <= 10, [(f["id"], t) for f, t in pj])
        check("forecast counts E1.10 as a joiner of the move and logs it (GRP1 line)", fl and "(+E1.10 in" in fl[0]
              and any("passes E1.10" in y for y in grp(lg)), (fl, grp(lg)))
    else:
        check("switch off: no path joiners, the forecast does not count E1.10 (old)", pj == [] and fl
              and "E1.10" not in fl[0], fl)

GRP.GRP1_PATH_ON = _po
tt, st, lg, b = setup(P)
FC.decide(tt, st, st["by_id"]["A1.10"], st["by_id"]["E1.7"], [u for u in st["units"] if u["side"] == "E"], tt.own(st),
          who="T")
check("GRP1_PATH_ON off (default): other forecast callers do not count path joiners yet", not any(
    "E1.10" in y for y in lg if y.startswith("T: forecast")), [y for y in lg if y.startswith("T: forecast")])

# ---- (5) leaves(): GEN3 mates and H2 helpers ---------------------------------------------------------------------------
M = {"A1.1": (0, 100, 100), "A1.5": (100, 160, 160), "E1.5": (100, 175, 160), "A1.6": (60, 200, 100)}
tt, st, lg, b = setup(M)
foes = [u for u in st["units"] if u["side"] == "E"]
g, x = st["by_id"]["A1.1"], st["by_id"]["E1.5"]
m0 = GR3._mate(tt, st, g, x, foes, tt.own(st), 300)
_lv = GRP.leaves
GRP.leaves = lambda tac, st_, u, now: u["id"] == "A1.6"
m1 = GR3._mate(tt, st, g, x, foes, tt.own(st), 300)
GRP.leaves = _lv
check("GEN3 mate: A1.6 is chosen, not when GRP1.leaves says its move leaves a place open", m0 is not None
      and m0["id"] == "A1.6" and m1 is None, (m0 and m0["id"], m1 and m1["id"]))
src = open(sys.modules["twai_front2"].__file__, encoding="utf-8").read()
check("H2 _fill: the idle pool goes through twai_grpcheck.leaves", '__import__("twai_grpcheck").leaves(' in src)

# ---- (6) CMD1 sector power is tac.power (STR1 with the global switch) ---------------------------------------------------
tt, st, lg, b = setup(R)
by = st["by_id"]
own_r = [by[k] for k in b["sectors"]["right"]["own"]]
g0 = STR.STR1_GLOBAL_ON
STR.STR1_GLOBAL_ON = True
b2 = CMD.build(tt, st, [])
STR.STR1_GLOBAL_ON = g0
check("CMD1: sector power = sum of tac.power; with STR1_GLOBAL_ON it is twai_strength.unit_value",
      b["sectors"]["right"]["own_power"] == round(sum(tt.power(u) for u in own_r))
      and b2["sectors"]["right"]["own_power"] == round(sum(STR.unit_value(tt, u) for u in own_r)),
      (b["sectors"]["right"]["own_power"], b2["sectors"]["right"]["own_power"]))

# ---- (7) full Tactician.step on and off ---------------------------------------------------------------------------------
for on in (True, False):
    lg = []
    GRP.GRP1_ON = on
    tt = B["tactician"](lg, ROLES)
    ok, err = True, ""
    try:
        for k in range(6):
            tt.step(B["scene"](400 + k, R), {})
    except Exception as e:  # noqa
        ok, err = False, "%s: %s" % (type(e).__name__, e)
    check("Tactician.step 6 ticks, switch %s: no exception, no GRP1 or forecast error" % ("on" if on else "off"),
          ok and not any(("GRP1" in y and "error" in y) or "forecast error" in y for y in lg),
          (err, [y for y in lg if "error" in y][:3]))
GRP.GRP1_ON = SW

# ---- (8) the 20261207_191928 scenes of test_twai_reply1 and reply1b with STR1_GLOBAL_ON -----------------------------------
for t in ("test_twai_reply1.py", "test_twai_reply1b.py"):
    code = ("import sys, runpy; sys.path.insert(0, r'%s'); import _twaipath, twai_strength as S; "
            "S.STR1_GLOBAL_ON = True; sys.argv = [r'%s']; runpy.run_path(r'%s', run_name='__main__')"
            % (HERE, os.path.join(HERE, t), os.path.join(HERE, t)))
    p = subprocess.run([sys.executable, "-c", code], cwd=HERE, capture_output=True, text=True,
                       env=dict(os.environ, PYTHONHASHSEED="0"))
    last = (p.stdout.strip().splitlines() or [""])[-1]
    check("%s with STR1_GLOBAL_ON and GRP1: every check green" % t, p.returncode == 0, last)

print("RESULT grp1: %d checks, %d failed%s" % (len(done), len(fails), (": " + "; ".join(fails)) if fails else ""))
raise SystemExit(len(fails))
