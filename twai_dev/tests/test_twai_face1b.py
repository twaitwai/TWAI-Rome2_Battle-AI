"""test_twai_face1b.py - FACE1b (owner 26.11.: the facing is never more than 40 deg off his visible centre): the hard
cap of twai_faceguard.py also in the phases FC1 (form/hold, posture not attack) and LA1 own. LA1, FC1 and FACE1 run
in Tactician.step order on a Tactician with synthetic scenes (metres, types from twai_units.json).
Start: python twai_dev\\tests\\test_twai_face1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import sys

import twai_scene as S   # first: sets a temp TWAI_GAME before the runtime imports
import twai_faceguard as FG
import twai_frontface as FC
import twai_linealign as LA
import twai_tactics as T

DB = S.DB
fails = []
# GT2 FACE1c (29.11.): these scenes put his heavy foot and his light spears 550 to 780 m apart (two groups); with FACE1c
# the strongest group is the reference and FC1's aim at the heavy foot is legal. The cap mechanics are tested here
# against his visible centre: FACE1c pinned off (its own checks are in test_twai_gt2b.py)
FG.FACE1C_ON = False
N = [0]
HEAVY, LIGHT, SWORD = "Rom_Triarii", "Car_Libyan_Spears", "Gal_Shortswordsmen"


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, vis=True):
    kind = "cav" if T.is_cav(DB.role_of({"type": typ})) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": 160, "routing": False, "moving": False, "visible": vis, "ammo": 0, "general": False,
            "width": 40.0, "hidden": not vis, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False, "alt": None, "ability": None}


def at(deg, d):
    return (d * math.sin(math.radians(deg)), d * math.cos(math.radians(deg)))


def own():
    return [unit("A1.%d" % (k + 2), SWORD, -120 + 40 * k, 0.0) for k in range(7)]


def scene(tick, foes):
    us = own() + foes
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "vehicles": {}}


def his(heavy_deg, light_deg, d=550.0, n_light=6):
    """Two heavy foot units at heavy_deg (FC1's threat point), n_light light spears round light_deg."""
    out = []
    for k in range(2):
        p = at(heavy_deg + (k - 0.5) * 4.0, d)
        out.append(unit("E1.%d" % (k + 2), HEAVY, p[0], p[1]))
    for k in range(n_light):
        p = at(light_deg + (k - (n_light - 1) / 2.0) * 4.0, d)
        out.append(unit("E1.%d" % (k + 4), LIGHT, p[0], p[1]))
    return out


def tac(posture="defend", phase="hold"):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan = phase, 0, {"intent": "x", "posture": posture}
    t.roles = {"A1.%d" % k: "line1" for k in range(2, 9)}
    t.anchor, t.front_ref = (0.0, 0.0), None
    t.notes, t.tick, t.step_since = {}, 0, 0
    return t, logs


def vcm(t, st):
    vis = [e for e in t.foes(st)]
    return T.norm(sum(e["x"] for e in vis) / len(vis) - t.anchor[0], sum(e["z"] for e in vis) / len(vis) - t.anchor[1])


def ang(a, b):
    return T.angle_between(a, b)


def run(t, foes, t0=100, ticks=60, mk=None):
    """LA1, FC1, FACE1 in Tactician.step order; returns the end-of-tick forward vectors."""
    out = []
    for k in range(ticks):
        st = scene(t0 + k, mk(t0 + k) if mk else [dict(e) for e in foes])
        t.tick = st["tick"]
        line1 = [u for u in st["units"] if t.roles.get(u["id"]) == "line1"]
        fs = t.foes(st)
        LA.align(t, st, line1, fs)
        FC.update(t, st, line1, fs)
        FG.update(t, st, line1, fs)
        out.append(t.axes()[0])
    return out, st


def changes(fw):
    return sum(1 for a, b in zip(fw, fw[1:]) if ang(a, b) > 0.01)


print("--- FC1 phase (defend, hold): the heavy foot far off his centre")
foes = his(75.0, -15.0)
t, logs = tac()
st0 = scene(100, foes)
cm = vcm(t, st0)
tp = FC.compute(t, st0)
tpv = T.norm(tp[0][0], tp[0][1])
t.face = (tpv[0] * 300.0, tpv[1] * 300.0)   # the line already faces FC1's threat point
check("1a: scene: FC1's threat point is his heavy foot, %.0f deg off his visible centre (FACE1 centre)"
      % ang(tpv, cm), tp[1] == "foot" and 55.0 <= ang(tpv, cm) <= 75.0, (tp, ang(tpv, cm)))
fw, st = run(t, foes)
offs = [ang(f, cm) for f in fw]
k0 = next((k for k, o in enumerate(offs) if o <= FG.FACE1_MAX_DEG), None)
check("1b: the facing %.0f deg off his centre is capped after %s s (FACE1_HOLD_S %d)"
      % (offs[0], k0, FG.FACE1_HOLD_S), k0 is not None and k0 <= FG.FACE1_HOLD_S + 1, offs[:6])
check("1c: from the cap on, every tick ends within 40 deg of his centre although FC1 keeps pulling (max %.1f deg)"
      % max(offs[k0:] or [99]), k0 is not None and max(offs[k0:]) <= FG.FACE1_MAX_DEG, offs)
check("1d: no flicker: one face change in 60 ticks (%d), the end-of-tick face stays the same" % changes(fw),
      changes(fw) == 1, [round(o, 1) for o in offs])
check("1e: FC1 really runs (its goal is set, it turns toward the heavy foot every tick)",
      bool((t.__dict__.get("_fc1") or {}).get("goal")) or any(x.startswith("FC1:") for x in logs),
      (t.__dict__.get("_fc1"), logs))
caps = [x for x in logs if x.startswith("FACE1: caps the line")]
check("1f: logged once: '%s'" % (caps[0] if caps else ""), len(caps) == 1, logs)
check("1g: the cap keeps FC1's side: the face stands between his centre and the heavy foot (%.0f deg to the foot, "
      "%.0f to the centre)" % (ang(fw[-1], tpv), ang(fw[-1], cm)),
      abs(ang(fw[-1], cm) + ang(fw[-1], tpv) - ang(cm, tpv)) < 1.0
      and abs(ang(fw[-1], cm) - (FG.FACE1_MAX_DEG - FG.FACE1_CAP_MARGIN_DEG)) < 0.5, fw[-1])
check("1h: no re-aim at the centre (the cap only clamps): re-aims %d" % t._face1.get("n", 0),
      t._face1.get("n", 0) == 0, t._face1)

print("--- FC1 aims 30 deg off his centre: legitimate, left alone")
foes = his(40.0, -5.0, n_light=4)
t, logs = tac()
st0 = scene(100, foes)
cm = vcm(t, st0)
tp = FC.compute(t, st0)
tpv = T.norm(tp[0][0], tp[0][1])
t.face = (tpv[0] * 300.0, tpv[1] * 300.0)
fw, st = run(t, foes, ticks=30)
check("2a: heavy foot %.0f deg off his centre (above the far tolerance 12, below the cap 40): the face is never "
      "changed in 30 ticks (%d changes), FC1 owns it" % (ang(tpv, cm), changes(fw)),
      20.0 <= ang(tpv, cm) <= 38.0 and changes(fw) == 0 and ang(fw[0], tpv) < 0.5
      and (t._face1.get("eval") or {}).get("by") == "FC1" and "cap" not in t._face1, (ang(tpv, cm), t._face1))

print("--- melee: no change")
foes = his(75.0, -15.0)
foes.append(unit("E1.20", SWORD, own()[3]["x"] + 12.0, 10.0))
t, logs = tac()
t.face = (tpv[0] * 300.0, tpv[1] * 300.0)
f0 = t.face
fw, st = run(t, foes, ticks=20)
check("3a: a line 1 unit in melee, the face far off his centre: FACE1 never caps, the face is unchanged",
      not any("FACE1: caps" in x for x in logs) and "cap" not in t._face1 and t.face == f0, (logs, t._face1))

print("--- the latch ends when the phase changes")
foes = his(75.0, -15.0)
t, logs = tac()
st0 = scene(100, foes)
tp = FC.compute(t, st0)
tpv = T.norm(tp[0][0], tp[0][1])
t.face = (tpv[0] * 300.0, tpv[1] * 300.0)
run(t, foes, ticks=10)
had = "cap" in t._face1
t.phase = "advance"
t.plan = {"intent": "x", "posture": "attack"}
run(t, foes, t0=110, ticks=2)
check("4a: latched in hold (%s), released after the change to attack/advance (%s)" % (had, "cap" in t._face1),
      had and "cap" not in t._face1, t._face1)

print("--- LA1 phase (attack, form): one front, no fight")
t, logs = tac(posture="attack", phase="form")
t.face = (0.0, 300.0)
ef = [unit("E1.%d" % (k + 1), SWORD, -150 + 75 * k, 260 + 75 * k * math.tan(math.radians(25))) for k in range(5)]
fw, st = run(t, ef, t0=200)
cm = vcm(t, st)
check("5a: tilted foot line, LA1, FC1 and FACE1 over 60 ticks: at most one face change (%d), every tick within 40 deg "
      "(max %.1f), no cap needed" % (changes(fw), max(ang(f, cm) for f in fw)),
      any(x.startswith("LA1:") for x in logs) and changes(fw) <= 1
      and max(ang(f, cm) for f in fw) <= FG.FACE1_MAX_DEG and not any("FACE1: caps" in x for x in logs),
      (changes(fw), logs))
t, logs = tac(posture="attack", phase="form")
t.face = (0.0, 300.0)
t.__dict__["_la1"] = {"n": (0.0, 1.0)}
FG._sync_la1(t, (1.0, 0.0))
check("5b: a FACE1 turn becomes LA1's kept facing (LA1 does not put its old one back)",
      t._la1["n"] == (1.0, 0.0), t._la1)

print("--- switch")
t, logs = tac()
src = open(FG.__file__, encoding="utf-8").read()
check("6a: no new switch: the cap sits in FG.update behind FACE1_ON (hook in Tactician.step)",
      "FACE1_ON" in open(T.__file__, encoding="utf-8").read() and "def _cap(" in src
      and "FACE1B_ON" not in src, "")

print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
