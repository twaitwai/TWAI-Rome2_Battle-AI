"""test_twai_fx1.py - FX1: the owner churn fixes that make ADV45 safe to switch on (twai_advhint.cmd4_yields and
box_free, twai_churnfix.gen_evade and dry_free; switches twai_advhint.ADV45_ON, twai_churnfix.FX1_GE_ON, FX1_DRY_ON).
Unit checks on a small fake tactician, then the IV3 scenes (twai_scene, the real Commander on the simulator) with each
fix taken out on its own: owner flips are counted per unit from the group names (twai_arbiter.owner_of).
Start: python twai_dev\\tests\\test_twai_fx1.py (re-runs itself with PYTHONHASHSEED=0; about 60 s)."""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, checks 18 and 19 assert the old CMD4/CS1 bars in scene 4; the live KU1 bars are tested in test_twai_ku1_live_1512
__import__("twai_arb5rider").ARB5R_KEEP_ON = False   # ARB5 fix 15.12.: pinned off, the 30 m charge keep moves the scene 4 ADV45 off control counts (check 20, a pinned control count); the keep is tested in test_twai_arb5_keep_1512
__import__("twai_cavsweep").CS1_COMMIT_ON = False   # CS1 fix 15.12. pin: the rider commitment moves the scene 4 ADV45 off control from active 18 to 17 (owner flips 68 unchanged), a pinned control count
__import__("twai_churnfix").FX1_DRY_HAMMER_ON = False   # FX1 fix 14.12. pin (dry missiles hammer into a bound enemy at once): the scene counts were calibrated with the old no ammunition spot; guarded in test_twai_missfix_1412.py
__import__("twai_skirmfoot").SK2_FOOT_OFF_ON = False   # SK2 fix 14.12. pin (no foot skirmish in field battles): old scene course kept; guarded in test_twai_missfix_1412.py
__import__("twai_support").SU1_GATE_ON = False   # SU1 fix 14.12. pin (GEN3 rider timing gate): scene 4 ADV45 off control moves to 16/66 (fewer, no churn); guarded in test_twai_riderfix_1412.py
__import__("twai_giveup").LOST1F_ON = False   # LOST1 fix 08.12. pin: the scenes count violations and flips, not the withdraw timing
__import__("twai_strength").STR1_ON = False   # STR1 07.12.: scene 4 control flip counts were calibrated with the old cost forecast (re-baseline in STR1b)
# REPLY1 pin 07.12.: CH1 holds the outnumbered hammers A1.2, A1.3 (wing 0.46, 0.12); scene 4 then takes another course
#   (67 vs 60 flips: CH1 wait / SV1 escape of the held riders and the general's chain; Hammer / CH1 flips 4 to 0)
# REPLY1b 07.12.: CH1 holds out of SV1's ring: 57 flips (CH1 / SV1 pairs 7 to 4) but active 19 vs 18, and the course
#   change drops the controls' FX1 situations (checks 15, 16, 18, 20 red); pin kept (scene 4 with REPLY1: test_twai_reply1b)
__import__("twai_reply").REPLY1_ON = False
import collections
import json
import os
import subprocess
import sys

if os.environ.get("PYTHONHASHSEED") != "0":   # same set order as twai_scene.main (results are compared as text)
    sys.exit(subprocess.call([sys.executable] + sys.argv, env=dict(os.environ, PYTHONHASHSEED="0")))

import twai_scene as S  # noqa: E402  (sets a temp TWAI_GAME first)
import twai_giveup as _GU2_PIN   # noqa: E402  GU2 (13.12.2026) pinned off: this file checks the rules at the 09.12. values;
_GU2_PIN.GU2_CONTACT_ON = _GU2_PIN.GU2_LOSS_ON = False   # GU2 itself: test_twai_w1_1312.py
import twai_arbiter as ARB  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_advhint as ADH  # noqa: E402
import twai_churnfix as FXC  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_shieldside as MSH  # noqa: E402
import twai_cavexit as CXP, twai_genrear as G3P  # noqa: E401,E402
# pin 01.12. (CX1, GEN3 relief fix): both change the simulated scenes whose flip counts these checks pin (scene 4:
# GEN3 relief strikes remove the A1.4 / A1.7 flips, CX1 lets the losing A1.2 out, which in the ADV45-off control
# shows the old SV1 / Hammer flip); FX1 is checked on the scenes as before
CXP.CX1_ON = G3P.GEN3R_ON = False
import twai_exitpoint as EPP  # noqa: E402
EPP.ARB7C_MODE = "off"   # pin 04.12. (ARB7c): the shared exit point changes the general's escapes in scene 4
MSH.MSH1_ON = False   # MSH1 (01.12.) changes the missile walks of scene 4; FX1's numbers are measured without it
import twai_riderexit as RXP  # noqa: E402
RXP.RX1_ON = False   # RX1 (01.12.) changes the rider exits of scene 4 (FX1 56 vs 53 flips, no fix 65 vs 94); pinned off
import twai_pikefront as PFP  # noqa: E402
PFP.PIKE1_SIDE_KEEP_ON = False   # PIKE1 fix 02.12. (kept side, arc push) changes scene 4's rider ways (check 16: 7 vs 13,
#                                 check 20: 20 / 69); FX1's numbers are measured without it, pinned off
import twai_ridehold as CPP  # noqa: E402
CPP.CPP1_WING_ON = False   # CPP1 fix 05.12. (wing hysteresis): at tick 124 the general keeps his ride-ahead point
#   instead of a 60 m wing jump on a 2 m sighting change; scene 4 then takes another course (FX1 70 vs 53 flips, all
#   extra flips from tick 157 on, after the sweep ended at 136; no fix 2 control 61 vs 78 with General / General
#   evades 7 vs 13, FX1 stays 4); FX1's numbers are measured without it, pinned off (hold and guards stay on)
import twai_genstrike as H5P  # noqa: E402
H5P.H5_WAY_ON = H5P.H5_FC_ON = False   # H5 fixes 09.12. (clear way, forecast check) change the general's rear strikes in
#   scene 4 (check 20: 20 / 87 flips); FX1's numbers are measured without them, pinned off
import twai_hammercharge as HCP  # noqa: E402
import twai_hammercommit as HCCP  # noqa: E402
HCP.HC_MELEE_M = 40.0   # HC1 owner 05.12. (60 m): the hammer rider A1.2 switches to melee at 48 m on E1.2, scene 4
#   then takes another course from tick 124 (FX1 19 vs 15 active, 65 vs 53 flips: the extra flips are the general's
#   GE3, GN1, GEN3 and escape chain and A1.3's CH1, CS1, SU1, F5 jobs; no fix 2 control General / General evades 1 vs
#   12, the box scene has no rider threat: (5, 0) with the skip out); FX1's numbers are measured at 40 m, pinned
HCCP.HC1C_ON = False   # HC1c fix 05.12. (contact attack): only the ADV45 off control moves (23 / 95 vs 18 / 68:
#   A1.2 attacks E1.2 at 6 m, the course splits at tick 78, later a GE3 / escape ping-pong of the general); defaults 15 / 53 unchanged,
#   scenes 1 and 6 better (13 vs 15, 5 vs 7 active); pinned off (HC1C_SHOCK_ON changes nothing here)
import twai_genplus as GN1FP  # noqa: E402
GN1FP.GN1F_ON = False   # GN1f fix 06.12. (straight in on a pinned target): defaults unchanged (15 / 53), only the
#   controls move (no fix 25 / 78, ADV45 off 20 / 66, fix 4 scene 7 vs 8): the general's strikes in scene 4 hit earlier; pinned off
import twai_forecast as PT1BP  # noqa: E402
PT1BP.PT1B_ON = False   # PT1b fix 06.12. (forecast counts only real helpers): defaults unchanged (15 / 53), the no fix
#   controls calm down (no fix 24 / 70 vs 26 / 94, fix 4 scene 4 vs 4), so the margins measured without it shrink; pinned off
import twai_linebook as CMD6DP  # noqa: E402
CMD6DP.CMD6D_ON = False   # CMD6d 06.12. (the line 1 book binds the writers): defaults unchanged (15 / 53), only the ADV45 off
#   control moves (19 / 76 vs 18 / 68); pinned off
import twai_arb5b as ARB5BP  # noqa: E402
ARB5BP.ARB5B_ON = False   # ARB5b 06.12. (special tasks and rescues live, goal rank): defaults unchanged (15 / 53, no fix
#   26 / 94), only the ADV45 off control moves (24 / 90 vs 18 / 68); pinned off
__import__("twai_missiletype").MTY1_ON = False   # MTY1 07.12. (missile type targets): only the ADV45 off control moves (20 / 69 vs 18 / 68)

fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


DEFAULTS = (ADH.ADV45_ON, FXC.FX1_GE_ON, FXC.FX1_DRY_ON)


# ---------------------------------------------------------------- unit checks (fake tactician)
class Tac:
    def __init__(self, tick=10):
        self.tick = tick
        self.logs = []
        self.free_job = {}
        self.touch = set()

    def log(self, s):
        self.logs.append(s)

    def contacts(self, e, units):
        return [e] if e["id"] in self.touch else []


def U(uid, x, z, **kw):
    return dict({"id": uid, "x": float(x), "z": float(z)}, **kw)


# 1. defaults
check("1 defaults: ADV45_ON, FX1_GE_ON and FX1_DRY_ON are True", DEFAULTS == (True, True, True), DEFAULTS)

# 2-3. fix 1: cmd4_yields
t = Tac()
t._adv45 = {"hint": {"A1.4": (10, "E1.1", None, "Claude", ADH.FOCUS), "A1.2": (10, "E1.2", None, "Claude", ADH.REAR),
                     "A1.7": (9, "E1.1", None, "Claude", ADH.FOCUS)}, "said": set()}
ADH.ADV45_ON = True
r_on = (ADH.cmd4_yields(t, "A1.4"), ADH.cmd4_yields(t, "A1.2"), ADH.cmd4_yields(t, "A1.7"), ADH.cmd4_yields(t, "A1.9"))
ADH.ADV45_ON = False
r_off = ADH.cmd4_yields(t, "A1.4")
ADH.ADV45_ON = DEFAULTS[0]
check("2 fix 1: CMD4 yields only to a missile focus hint of this tick (not a rear job hint, not an old tick)",
      r_on == (True, False, False, False), r_on)
check("3 fix 1 switch off: with ADV45 off no hint makes CMD4 yield; a broken tactician gives False",
      r_off is False and ADH.cmd4_yields(object(), "A1.4") is False, r_off)

# 4-5. fix 3: box_free
a, sp, sw = U("A1.3", 0, 0), U("E1.5", 10, 0), U("E1.4", 20, 0)
g0 = ADH.ge3_spear
ADH.ge3_spear = lambda tac, u, c: c["id"] == "E1.5"
r3 = [e["id"] for e in ADH.box_free(t, a, [sp, sw])]
ADH.ge3_spear = g0
ADH.ADV45_ON = False
r3off = [e["id"] for e in ADH.box_free(t, a, [sp, sw])]
ADH.ADV45_ON = DEFAULTS[0]
check("4 fix 3: the guard box gives a rider no threat ge3_spear drops (spear E1.5 out, E1.4 kept)", r3 == ["E1.4"], r3)
check("5 fix 3 switch off: with ADV45 off box_free keeps every threat", r3off == ["E1.5", "E1.4"], r3off)

# 6-10. fix 2: gen_evade hysteresis
g, e, s1 = U("A1.1", 0, 0), U("E1.1", 0, 60), U("A1.5", 0, 40)


def ev(tac, ex, now, unc, foes=None):
    tac.tick = now
    return [x["id"] for x in FXC.gen_evade(tac, {}, g, foes or [ex], [s1], unc, now)]


t2 = Tac()
seq = [ev(t2, e, 100, [e]), ev(t2, e, 101, []), ev(t2, e, 103, [])]
e_far = U("E1.1", 0, 85)       # 25 m farther than at the start (60 m)
seq += [ev(t2, e_far, 104, []), ev(t2, e_far, 105, [])]
check("6 fix 2: a started evade goes on without a threat that counts as uncovered for at least FX1_GE_HOLD_S (%d s)"
      % FXC.FX1_GE_HOLD_S, seq[:3] == [["E1.1"], ["E1.1"], ["E1.1"]], seq)
check("7 fix 2: after the hold it ends once the threat is FX1_GE_CLEAR_M (%.0f m) farther than at the start"
      % FXC.FX1_GE_CLEAR_M, seq[3] == [] and t2._fx1["ev"] is None and seq[4] == [], seq)
t3 = Tac()
seq3 = [ev(t3, e, 200, [e])] + [ev(t3, e, 200 + k, []) for k in range(1, FXC.FX1_GE_MAX_S + 1)]
check("8 fix 2: a near threat keeps the evade at most FX1_GE_MAX_S (%d s)" % FXC.FX1_GE_MAX_S,
      all(x == ["E1.1"] for x in seq3[:FXC.FX1_GE_MAX_S]) and seq3[FXC.FX1_GE_MAX_S] == [],
      [len(x) for x in seq3])
t4 = Tac()
ev(t4, e, 300, [e])
t4.touch.add("E1.1")
r_melee = ev(t4, e, 301, [])
t5 = Tac()
ev(t5, e, 300, [e])
r_rout = ev(t5, U("E1.1", 0, 60, routing=True), 301, [])
t6 = Tac()
ev(t6, e, 300, [e])
r_stale = ev(t6, e, 304, [])
check("9 fix 2: the evade ends at once when an own unit is in melee with the threat, when it routs, or when the "
      "evade did not run the tick before", r_melee == [] and r_rout == [] and r_stale == [],
      (r_melee, r_rout, r_stale))
FXC.FX1_GE_ON = False
t7 = Tac()
r_off2 = [ev(t7, e, 400, [e]), ev(t7, e, 401, [])]
FXC.FX1_GE_ON = DEFAULTS[1]
t8 = Tac()
ev(t8, e, 500, [e])
r_bad = FXC.gen_evade(t8, {}, g, [None], [s1], [], 501)    # broken foe list
r_bad2 = FXC.gen_evade(t8, {}, g, [None], [s1], [], 502)
check("10 fix 2 switch off: uncovered unchanged; a broken call returns uncovered and logs 'FX1 error' once",
      r_off2 == [["E1.1"], []] and r_bad == [] and r_bad2 == []
      and sum(x.startswith("FX1 error") for x in t8.logs) == 1, (r_off2, r_bad, r_bad2, t8.logs))

# 11-12. fix 4: dry_free
t9 = Tac()
u = U("A1.4", 0, 0)
t9.free_job["A1.4"] = ("E1.1", 50)
d = [FXC.dry_free(t9, u, 50), FXC.dry_free(t9, u, 51)]
del t9.free_job["A1.4"]
d += [FXC.dry_free(t9, u, 52), FXC.dry_free(t9, u, 52 + FXC.FX1_DRY_HOLD_S - 1), FXC.dry_free(t9, u, 52 + FXC.FX1_DRY_HOLD_S)]
check("11 fix 4: a running flank job goes on; after it ended the dry unit holds FX1_DRY_HOLD_S (%d s), then may go"
      % FXC.FX1_DRY_HOLD_S, d == [True, True, False, False, True] and any(x.startswith("FX1: A1.4") for x in t9.logs),
      (d, t9.logs))
FXC.FX1_DRY_ON = False
t10 = Tac()
t10.free_job["A1.4"] = ("E1.1", 50)
FXC.dry_free(t10, u, 50)
del t10.free_job["A1.4"]
d_off = FXC.dry_free(t10, u, 51)
FXC.FX1_DRY_ON = DEFAULTS[2]
check("12 fix 4 switch off: dry_free always True; a broken call returns True",
      d_off is True and FXC.dry_free(Tac(), None, 1) is True, d_off)

# ---------------------------------------------------------------- scenes
REC = {"logs": [], "own": collections.defaultdict(list), "box": [0, 0]}
_upd0 = ARB.Meter._update


def _upd(self, tac, st, groups):
    _upd0(self, tac, st, groups)
    seen = {}
    for gr in groups or []:
        for uid in gr.get("units") or []:
            seen.setdefault(uid, gr.get("name") or "")
    for uid, name in seen.items():
        h = REC["own"][uid]
        own = ARB.owner_of(name)[0]
        if not h or h[-1][1] != own:
            h.append((st["tick"], own, name))


_init0 = G2.Commander.__init__


def _init(self, backend, db, game_dir, log, diag, *a, **k):
    def lg(s):
        REC["logs"].append(str(s))
        return log(s)
    _init0(self, backend, db, game_dir, lg, diag, *a, **k)


_box0 = T.Tactician.general_guard_groups


def _box(self, st, foes, used):
    out = _box0(self, st, foes, used)
    for gr in out:
        a, c = st["by_id"].get(gr["units"][0]), st["by_id"].get(gr.get("target"))
        if a is not None and c is not None:
            REC["box"][0] += 1
            REC["box"][1] += bool(T.is_cav(self.eff_role(a)))   # box jobs on a rider
    return out


ARB.Meter._update, G2.Commander.__init__, T.Tactician.general_guard_groups = _upd, _init, _box
_y0 = ADH.cmd4_yields


def short(name):
    """The first two words of a group name ("General evades", "Flank A1.4", "no ammunition")."""
    return " ".join(name.split(" ")[:2])


def scene(n, adv=True, ge=True, dry=True, yields=True):
    REC["logs"].clear()
    REC["own"].clear()
    REC["box"][:] = [0, 0]
    ADH.ADV45_ON, FXC.FX1_GE_ON, FXC.FX1_DRY_ON = adv, ge, dry
    ADH.cmd4_yields = _y0 if yields else (lambda tac, uid: False)
    try:
        r = S.run_scene(n)
    finally:
        ADH.ADV45_ON, FXC.FX1_GE_ON, FXC.FX1_DRY_ON = DEFAULTS
        ADH.cmd4_yields = _y0
    act = sum(v or 0 for k, v in r["invariants"].items() if not S.IV.INVARIANTS[k][1])
    flips = sum(len(h) - 1 for h in REC["own"].values())
    pair = collections.Counter()
    for uid, h in REC["own"].items():
        for x, y in zip(h, h[1:]):
            pair[(uid, tuple(sorted((short(x[2]), short(y[2])))))] += 1
    return {"act": act, "flips": flips, "pair": pair, "logs": list(REC["logs"]), "box": tuple(REC["box"]),
            "err": r["errors"] + r["logged_errors"], "text": json.dumps(r, sort_keys=True)}


def gen_pp(r):
    return sum(c for (uid, p), c in r["pair"].items() if p == ("General", "General evades"))


def dry_pp(r, uids=("A1.4", "A1.7")):
    return sum(c for (uid, p), c in r["pair"].items() if uid in uids and p == ("Flank " + uid, "no ammunition"))


D4 = scene(4)
X4 = scene(4, ge=False, dry=False, yields=False)     # every fix out (fix 3 needs a real spear pair: none in the scene)
Y4 = scene(4, yields=False)                          # fix 1 out
G4 = scene(4, ge=False)                              # fix 2 out
W4 = scene(4, ge=False, dry=False, yields=False)     # = X4, the base for fix 4 alone
V4 = scene(4, ge=False, dry=True, yields=False)      # fix 4 alone
O4 = scene(4, adv=False)                             # ADV45 off control
DA = {n: scene(n) for n in (1, 2, 3, 5, 6)}
DA[4] = D4

# 13-14. scene 4 with every fix vs none
check("13 scene 4 (ADV45 on): active violations at most 18 and fewer than without the fixes",
      D4["act"] <= 18 and D4["act"] < X4["act"], (D4["act"], X4["act"]))
check("14 scene 4: owner flips at most 60 and at least 30 fewer than without the fixes",
      D4["flips"] <= 60 and X4["flips"] - D4["flips"] >= 30, (D4["flips"], X4["flips"]))
# 15. fix 1
check("15 fix 1 scene: scene 4 without the CMD4 yield has more active violations and flips",
      Y4["act"] > D4["act"] and Y4["flips"] > D4["flips"], (Y4["act"], Y4["flips"], D4["act"], D4["flips"]))
# 16-17. fix 2
check("16 fix 2 scene: scene 4 General / General evades flips with the hysteresis at most half of those without",
      gen_pp(G4) >= 6 and gen_pp(D4) * 2 <= gen_pp(G4), (gen_pp(D4), gen_pp(G4)))
check("17 fix 2 scene: 'FX1: general A1.1 keeps evading' logged in scene 4, never with FX1_GE_ON off",
      any(x.startswith("FX1: general A1.1 keeps evading") for x in D4["logs"])
      and not any(x.startswith("FX1: general") for x in G4["logs"]))
# 18. fix 4
check("18 fix 4 scene: without the CMD4 yield and the hysteresis, A1.4 / A1.7 Flank and no ammunition flips: the dry "
      "hold at least halves them", dry_pp(W4) >= 10 and dry_pp(V4) * 2 <= dry_pp(W4), (dry_pp(V4), dry_pp(W4)))
# 19. fix 3
_g3, _bf = ADH.ge3_spear, ADH.box_free
ADH.ge3_spear = lambda tac, a, c: bool(T.is_cav(tac.eff_role(a)))   # every threat counts as a spear for every rider
B4 = scene(4)
ADH.box_free = lambda tac, a, threats: list(threats)                # the FX1 skip taken out
B4x = scene(4)
ADH.ge3_spear, ADH.box_free = _g3, _bf
check("19 fix 3 scene (wiring, scene 4 with ge3_spear true for every rider): the box gives no rider a job; with the "
      "skip taken out it does", B4["box"][0] > 0 and B4["box"][1] == 0 and B4x["box"][1] > 0,
      (B4["box"], B4x["box"]))
# 20. ADV45 off control
check("20 ADV45 off control: scene 4 active 18 and owner flips 68 (as before FX1)",
      (O4["act"], O4["flips"]) == (18, 68), (O4["act"], O4["flips"]))
# 21-22. every scene, defaults
check("21 defaults: every scene at most 25 active violations (iv3 bound)", all(r["act"] <= 25 for r in DA.values()),
      {n: r["act"] for n, r in DA.items()})
check("22 defaults: no exception and no logged error (no 'FX1 error', 'ADV45 error') in any scene",
      all(not r["err"] for r in DA.values()) and not any(x.startswith(("FX1 error", "ADV45 error"))
                                                          for r in DA.values() for x in r["logs"]),
      {n: r["err"] for n, r in DA.items() if r["err"]})
# 23. determinism and restore
check("23 deterministic (scene 4 twice the same) and switches restored",
      X4["text"] == W4["text"] and (ADH.ADV45_ON, FXC.FX1_GE_ON, FXC.FX1_DRY_ON) == DEFAULTS
      and ADH.cmd4_yields is _y0)
print("      scene 4 active/flips: FX1 %d/%d, no fix %d/%d, no fix 1 %d/%d, no fix 2 %d/%d, ADV45 off %d/%d" % (
    D4["act"], D4["flips"], X4["act"], X4["flips"], Y4["act"], Y4["flips"], G4["act"], G4["flips"], O4["act"],
    O4["flips"]))

ARB.Meter._update, G2.Commander.__init__, T.Tactician.general_guard_groups = _upd0, _init0, _box0
if fails:
    print("RESULT fx1: %d of %d FAILED: %s" % (len(fails), N[0], "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT fx1: OK (%d checks)" % N[0])
