"""test_twai_ps2.py - PS2: after a new battle plan the phase follows the posture (twai_posturesync.py, hook at the end of
Tactician.set_plan). Battle 2 of game test G-FX23 (session 20261122_231325): default plan attack in phase advance,
then Claude's defend plan moved the anchor only 39 m, the phase stayed advance and the anchor kept stepping forward.
Synthetic scenes in metres (types from twai_units.json). Start: python test_twai_ps2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_defattack as DA
import twai_defwait as DW
import twai_posturesync as PSY
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": "Rom_General", "A1.2": "Gre_Bronze_Shield_Pike", "A1.3": "AOR_9_lucanian_hoplites",
         "A1.4": "3c_Ala_Armoured_Steppe_Lancers", "E1.2": "Gal_Shortswordsmen", "E1.3": "AOR_9_lucanian_hoplites"}
ROLES = [{"unit": "A1.1", "role": "general"}, {"unit": "A1.2", "role": "line1"}, {"unit": "A1.3", "role": "line1"},
         {"unit": "A1.4", "role": "hammer_right"}]


def unit(uid, x, z, men=150):
    typ = TYPES[uid]
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": 30.0, "hidden": False, "under_fire": False,
            "range": None, "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, ez=500.0):
    pos = {"A1.1": (0, -60), "A1.2": (-16, 0), "A1.3": (16, 0), "A1.4": (70, -20), "E1.2": (-20, ez), "E1.3": (20, ez)}
    us = [unit(k, x, z) for k, (x, z) in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, phase="advance", posture="attack", kind="field", ai="defender"):
    """A running plan with the anchor at (0, 0); ratio 1.0 (no DW1 or DA1 attack by default)."""
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": kind, "ai": ai}
    t.power = lambda u: 0.5 if u["side"] == "A" else 1.0   # 4 own units against 2: ratio 1.0, foot 1.0
    st = scene(90)
    t.set_plan({"intent": "Start plan", "posture": posture, "anchor": [0, 0], "face": [0, 300], "roles": ROLES}, st)
    t.phase, t.phase_since, t.step_since = phase, 90, 90
    del logs[:]
    return t, st


def claude(t, st, posture, dz=39.0, **kw):
    plan = {"intent": "Hold with the pike block and let him attack." if posture == "defend" else "Attack now.",
            "posture": posture, "anchor": [0, dz], "face": [0, 300 + dz], "roles": ROLES}
    plan.update(kw)
    return t.set_plan(plan, st)


def phase_ticks(t, ticks, ez=500.0):
    for k in ticks:
        st = scene(k, ez)
        line1 = [u for u in t.own(st) if u["id"] in ("A1.2", "A1.3")]
        foes = t.foes(st)
        t.update_phase(st, line1, foes, t.front_dist(line1, foes, t.axes()[0]), {})


print("--- 1. battle 2: attack plan in phase advance, Claude's defend plan 39 m away")
logs = []
t, st = tactician(logs)
claude(t, st, "defend")
check("1a: defend plan with a 39 m anchor shift: phase hold", t.phase == "hold" and t.posture() == "defend",
      (t.phase, logs))
check("1b: log 'PS2: posture defend in phase advance: phase hold (the anchor stops)'",
      "PS2: posture defend in phase advance: phase hold (the anchor stops)" in logs, logs)
a0 = tuple(t.anchor)
phase_ticks(t, range(100, 170))
check("1c: 70 s later the anchor has not stepped forward (findings: z -282 -> -131 in 70 s)",
      tuple(t.anchor) == a0 and t.phase == "hold", (a0, t.anchor, t.phase))
PSY.PS2_ON = False
logs = []
t, st = tactician(logs)
claude(t, st, "defend")
a1 = tuple(t.anchor)
phase_ticks(t, range(100, 170))
PSY.PS2_ON = True
check("1d: switch off: phase stays advance and the anchor steps forward (the old fault), no PS2 line",
      t.phase == "advance" and t.anchor[1] > a1[1] + 30 and not any("PS2" in s for s in logs), (a1, t.anchor, t.phase))

print("--- 2. defend plan in phase hold, then attack")
logs = []
t, st = tactician(logs, phase="hold", posture="defend")
claude(t, st, "attack")
check("2a: attack plan in phase hold: phase advance, log line",
      t.phase == "advance" and "PS2: posture attack in phase hold: phase advance (the line advances)" in logs, logs)
logs = []
t, st = tactician(logs, phase="hold", posture="defend")
claude(t, st, "defend")
check("2b: defend plan in phase hold: unchanged, no PS2 line", t.phase == "hold" and not any("PS2" in s for s in logs))
logs = []
t, st = tactician(logs, phase="advance", posture="attack")
claude(t, st, "attack")
check("2c: attack plan in phase advance: unchanged", t.phase == "advance" and not any("PS2" in s for s in logs))
logs = []
t, st = tactician(logs, phase="engage", posture="attack")
claude(t, st, "defend")
check("2d: phase engage: unchanged", t.phase == "engage" and not any("PS2" in s for s in logs))
logs = []
t, st = tactician(logs, phase="advance", posture="attack")
claude(t, st, "defend", dz=100.0)
check("2e: anchor moved 100 m: phase form as before (form picks by posture), no PS2 line",
      t.phase == "form" and not any("PS2" in s for s in logs), (t.phase, logs))
logs = []
t, st = tactician(logs, phase="advance", posture="attack")
t.set_plan({"keep_plan": True, "intent": "Review, posture stays", "posture": "defend", "directives": []}, st)
check("2f: keep_plan review: posture and phase unchanged", t.phase == "advance" and t.posture() == "attack")

print("--- 3. sieges, errors, the attack rules later")
logs = []
t, st = tactician(logs, kind="siege")
claude(t, st, "defend")
check("3a: siege: phase advance unchanged, no PS2 line", t.phase == "advance" and not any("PS2" in s for s in logs))
logs = []
t, st = tactician(logs)
t.posture = lambda: 1 / 0
check("3b: an error is caught ('PS2 error'), sync returns None",
      PSY.sync(t, st) is None and any(s.startswith("PS2 error") for s in logs), logs)
logs = []
t, st = tactician(logs, ai="attacker")
claude(t, st, "defend")
t.power = lambda u: ((1.0 if u["id"] in ("A1.2", "A1.3") else 0.4) if u["side"] == "A" else 1.0)   # Claude plan, power 1.4, foot 1.0: DA1 attacks after his stand
phase_ticks(t, range(100, 160))
check("3c: after PS2 hold, DA1 still turns defence into attack (he stands, ratio 1.40)",
      t.posture() == "attack" and t.phase == "advance" and any(s.startswith("DA1: superiority 1.40") for s in logs),
      [s for s in logs if "DA1" in s or "DW1" in s])
DA.DA1_ON = False
logs = []
t, st = tactician(logs, ai="attacker")
claude(t, st, "defend")
t.power = lambda u: ((1.0 if u["id"] in ("A1.2", "A1.3") else 0.4) if u["side"] == "A" else 1.0)
phase_ticks(t, range(100, 125))
DA.DA1_ON = True
check("3d: DA1 off: the DW1 re-check turns defence into attack in the PS2 hold phase",
      t.posture() == "attack" and any(s.startswith("DW1: power ratio 1.40") for s in logs),
      [s for s in logs if "DW1" in s])
check("3e: switch on by default", PSY.PS2_ON is True and DW.DW1_ON is True)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
