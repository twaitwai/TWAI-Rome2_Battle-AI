"""test_twai_ge2_stick_1512.py - GE2 fix 15.12. (session 20261215_083702): target hysteresis of the general's GE2 job
(twai_genfight._pick, switch GE2_STICK_ON). Game test 08:49:06 to 08:49:46: A2.1 stood in melee with several enemy riders
and a new job each second took the nearest one at 10 to 15 m: E1.32, E1.33, E1.32, E1.33, E1.1, E1.39, E1.1 (the charge
cut at 14.9 m). Now the last chaser stays for the ARB5 hold time unless the nearest is GE2_STICK_X closer or the last is
gone or routing. Synthetic scene (types from twai_units.json, H1 a stub), the job is cleared every tick like the log.
Start: python twai_dev\\tests\\test_twai_ge2_stick_1512.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys

import twai_commit as CM
import twai_genescape as GE
import twai_genfight as GX
import twai_genplus as GNP
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails, done = [], []
T.H1_ON = False
GX.GE2_ON = GE.GE1_ON = GNP.GN1_ON = True   # the regression may run this file with the switches off: pinned on here
STICK0 = GX.GE2_STICK_ON


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "E1.6": ("Gre_Light_Cav", "cav"), "E1.7": ("Gre_Light_Cav", "cav"),
         "E1.8": ("Gre_Light_Cav", "cav")}
GEN = (60.0, -120.0)


def unit(uid, x, z, men=120, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0 if
         uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True, "ammo": None,
         "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (20.0, -60.0), (20.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def step(t, tick, ds, **kw):
    """One tick: general A1.1 with riders at the distances ds {uid: metres north}; the GE1 job is cleared first (the log
    shows a new job every second). Returns the group (its target)."""
    us = [unit("A1.1", GEN[0], GEN[1], 75)]
    for uid, d in ds.items():
        us.append(unit(uid, GEN[0], GEN[1] + d, **kw.get(uid, {})))
    st = {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    t.tick = tick
    t.observe(st)
    GE._mem(t, tick)["job"] = None
    foes = t.foes(st)
    on_him = [e for e in foes if e["id"] in ds]
    return GX.escape(t, st, st["by_id"]["A1.1"], foes, on_him, False)


def target(g):
    return (g or {}).get("target")


HOLD = CM.hold_for("F")
print("--- A. switch and constants")
check("A1 switch default ON, 1.2 x, the hold time is ARB5's", STICK0 is True and GX.GE2_STICK_X == 1.2 and HOLD >= 5, HOLD)

print("--- B. the old fault (switch off) and the fix")
SEQ = [{"E1.6": 10.0, "E1.7": 12.0}, {"E1.6": 13.0, "E1.7": 11.0}, {"E1.6": 10.0, "E1.7": 12.5},
       {"E1.6": 12.0, "E1.7": 10.5}, {"E1.6": 10.0, "E1.7": 12.0}]
GX.GE2_STICK_ON = False
logs = []
t = tactician(logs)
off = [target(step(t, 100 + k, ds)) for k, ds in enumerate(SEQ)]
check("B1 switch off: the target flips every tick (the fault of the log)", off == ["E1.6", "E1.7", "E1.6", "E1.7", "E1.6"],
      off)
GX.GE2_STICK_ON = True
logs = []
t = tactician(logs)
on = [target(step(t, 100 + k, ds)) for k, ds in enumerate(SEQ)]
check("B2 switch on: the same scene keeps one target for the hold time", on == ["E1.6"] * 5, on)
check("B3 the stick memory holds the first chaser and its start tick", GE._mem(t, 104).get("stick", {}).get("id") == "E1.6"
      and GE._mem(t, 104)["stick"]["t0"] == 100, GE._mem(t, 104).get("stick"))

print("--- C. when the target changes")
t = tactician([])
a = target(step(t, 100, {"E1.6": 10.0, "E1.7": 12.0}))
b = target(step(t, 101, {"E1.6": 12.0, "E1.7": 10.5}))
check("C1 the new one is only a little closer (10.5 vs 12): no switch", (a, b) == ("E1.6", "E1.6"), (a, b))
t = tactician([])
step(t, 100, {"E1.6": 10.0, "E1.7": 12.0})
b = target(step(t, 101, {"E1.6": 12.0, "E1.7": 9.9}))
check("C2 the new one is 1.2 x closer (9.9 x 1.2 <= 12): switch at once", b == "E1.7", b)
t = tactician([])
step(t, 100, {"E1.6": 10.0, "E1.7": 12.0})
b = target(step(t, 101, {"E1.7": 11.0}))
check("C3 the old chaser is gone (not in the scene): the new one", b == "E1.7", b)
t = tactician([])
step(t, 100, {"E1.6": 10.0, "E1.7": 12.0})
b = target(step(t, 101, {"E1.6": 10.0, "E1.7": 11.0}, **{"E1.6": {"routing": True}}))
check("C4 the old chaser routs: the new one (routing riders are no threat)", b == "E1.7", b)
t = tactician([])
step(t, 100, {"E1.6": 10.0, "E1.7": 12.0})
b = target(step(t, 100 + HOLD, {"E1.6": 13.0, "E1.7": 11.0}))
check("C5 after the hold time the nearest may take over without 1.2 x", b == "E1.7", b)
t = tactician([])
step(t, 100, {"E1.6": 10.0, "E1.7": 12.0})
b = target(step(t, 100 + HOLD - 1, {"E1.6": 13.0, "E1.7": 11.0}))
check("C6 one second before the hold time ends the old chaser stays", b == "E1.6", b)
t = tactician([])
step(t, 100, {"E1.6": 10.0, "E1.7": 12.0})
b = target(step(t, 100 + 3 * HOLD, {"E1.6": 13.0, "E1.7": 11.0}))
check("C7 a long gap (stale memory): the nearest as before", b == "E1.7", b)
t = tactician([])
step(t, 100, {"E1.6": 10.0})
step(t, 101, {"E1.6": 10.0, "E1.7": 9.0})
step(t, 102, {"E1.6": 10.0, "E1.7": 9.0})
check("C8 the memory keeps the first choice's start (t0 is not renewed by later picks of the same unit)",
      GE._mem(t, 102)["stick"]["t0"] == 100, GE._mem(t, 102).get("stick"))
t = tactician([])
g = step(t, 100, {"E1.6": 10.0})
check("C9 a single chaser: the group is the GE2 stay or charge on it as before", g is not None and target(g) == "E1.6"
      and g["name"].startswith("General GE2"), g)

print("--- D. ARB5 flavour and robustness")
t = tactician([])
t.__dict__["ge1"] = {"job": None, "tick": 100, "said": {}, "broken": False, "stick": {"id": "E1.9", "t0": "bad", "seen": 100}}
g = step(t, 101, {"E1.6": 10.0})
check("D1 a broken memory never raises: the nearest is taken", target(g) == "E1.6", g)
t = tactician([])
step(t, 100, {"E1.6": 10.0, "E1.7": 12.0})
t.__dict__.pop("ge1", None)
g = step(t, 101, {"E1.6": 13.0, "E1.7": 11.0})
check("D2 a new battle (fresh GE1 memory) forgets the stick: the nearest", target(g) == "E1.7", g)

print("--- E. full step guard (Tactician.step through the executor scene, switch on and off)")
import twai_scene as S  # noqa: E402
for sw in (True, False):
    GX.GE2_STICK_ON = sw
    try:
        S.run_scene(1, ticks=10)
        ok = True
    except Exception as e:  # noqa: BLE001
        ok = str(e)
    check("E%d a full scene step with GE2_STICK_ON=%s runs" % (1 if sw else 2, sw), ok is True, ok)
GX.GE2_STICK_ON = STICK0

print("RESULT ge2_stick_1512: %s (%d checks)" % ("OK" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails)),
                                                 len(done)))
sys.exit(len(fails))
