"""test_twai_h1.py - H1 + B2a: combat state level 1..5 and break score 0..100 per unit (twai_combatstate.py).
Synthetic situations (positions in metres, types from twai_units.json). Start: python test_twai_h1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import time

import twai_tactics as T
import twai_combatstate as CS

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "E1.1": ("Aux_Ita_Socii_Extraordinarii", "inf"),
         "E1.2": ("3c_Ala_Alani_Axemen", "inf"), "E1.3": ("3c_Ala_Armoured_Steppe_Lancers", "cav")}


def unit(uid, x, z, men=100, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
         "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class Fat:
    def __init__(self, lv=None):
        self.lv = lv or {}

    def level(self, uid, default=None):
        return self.lv.get(uid, default)

    def update(self, tac, st):
        pass


def tactician(logs=None, fat=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1"}
    t.phase, t.phase_since = "deploy", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.fatigue = Fat(fat)
    return t


def run(t, frames):
    """frames: list of (tick, units); observe (men history) then the H1 update, as Tactician.step does."""
    for tick, us in frames:
        st = scene(tick, us)
        t.observe(st)
        CS.update(t, st)
    return t.h1


def steady(uid, ticks, men_at, **kw):
    """One unit per tick at (x, z) given in kw; men_at(tick) gives its men."""
    x, z = kw.pop("x", 0), kw.pop("z", 0)
    return [unit(uid, x, z, men_at(tk), **kw) for tk in ticks]


print("--- 1. levels")
t = tactician()
h = run(t, [(k, [unit("A1.2", 0, 0), unit("E1.2", 0, 200)]) for k in range(1, 4)])
check("unknown unit: level and score None", h.level("A1.9") is None and h.score("A1.9") is None and h.note("A1.9") == "")
check("no contact: level 1 ready", h.level("A1.2") == 1 and h.label("A1.2") == "ready", h.facts("A1.2"))
t = tactician()
h = run(t, [(1, [unit("A1.2", 0, 0), unit("E1.2", 0, 20)])])
check("enemy within 28 m: level 2 engaged, both sides", h.level("A1.2") == 2 and h.level("E1.2") == 2)
t = tactician()
h = run(t, [(1, [unit("A1.2", 0, 0, under_fire=True), unit("E1.2", 0, 200)])])
check("under fire alone: level 2", h.level("A1.2") == 2)
t = tactician()
h = run(t, [(1, [unit("A1.2", 0, 0, 100)]), (2, [unit("A1.2", 0, 0, 74)])])
check("26 % men lost: level 3 worn", h.level("A1.2") == 3, h.facts("A1.2"))
t = tactician(fat={"A1.2": 4.0})
h = run(t, [(1, [unit("A1.2", 0, 0)])])
t2 = tactician(fat={"A1.2": 3.9})
h2 = run(t2, [(1, [unit("A1.2", 0, 0)])])
check("fatigue level 4: level 3 worn (3.9 without losses stays 1)", h.level("A1.2") == 3 and h2.level("A1.2") == 1)
t = tactician()
h = run(t, [(1, [unit("A1.2", 0, 0, 100)]), (2, [unit("A1.2", 0, 0, 50)])])
check("50 % lost: level 4 wavering", h.level("A1.2") == 4 and h.label("A1.2") == "wavering")
burst = [(k, [unit("A1.2", 0, 0, 100 if k <= 5 else 88), unit("E1.2", 0, 15)]) for k in range(1, 13)]
h = run(tactician(), burst)
check("12 % lost within 10 s in melee: level 4", h.level("A1.2") == 4, h.facts("A1.2"))
far = [(k, [unit("A1.2", 0, 0, 100 if k <= 5 else 88), unit("E1.2", 0, 200)]) for k in range(1, 13)]
h = run(tactician(), far)
check("same burst without contact: not level 4", h.level("A1.2") == 1, h.facts("A1.2"))
t = tactician()
h = run(t, [(1, [unit("A1.2", 0, 0, 90, routing=True)])])
check("routing: level 5 broken, score 100, band about to rout",
      h.level("A1.2") == 5 and h.score("A1.2") == 100 and h.band("A1.2") == "about to rout")

print("--- 2. rally, start strength, enemy rules")
fr = [(1, [unit("A1.2", 0, 0, 80)]), (2, [unit("A1.2", 0, 0, 80, routing=True)]), (3, [unit("A1.2", 0, 0, 80)])]
t = tactician()
h = run(t, fr)
check("rallied after a rout: level 4 and +20 in the score", h.level("A1.2") == 4 and h.facts("A1.2")["rallied"]
      and h.score("A1.2") >= 20, (h.level("A1.2"), h.score("A1.2")))
s_rally = h.score("A1.2")
h = run(t, [(70, [unit("A1.2", 0, 0, 80)])])
check("60 s after the rally: bonus gone, level back to 1", h.level("A1.2") == 1 and h.score("A1.2") == s_rally - 20,
      (h.level("A1.2"), h.score("A1.2"), s_rally))
t = tactician()
h = run(t, [(1, [unit("A1.2", 0, 0)]), (50, [unit("A1.2", 0, 0), unit("A1.3", 0, -40, 60)])])
check("start strength = men at the first tick seen (late unit with 60 men is not worn)", h.level("A1.3") == 1
      and h.facts("A1.3")["lost"] == 0.0)
t = tactician()
h = run(t, [(1, [unit("E1.2", 0, 300, 100)]), (2, [unit("E1.2", 0, 300, 50)]), (3, [unit("E1.3", 50, 300, 60, routing=True)])])
check("enemy: same rules (50 % lost = 4, routing = 5)", h.level("E1.2") == 4 and h.level("E1.3") == 5)
t = tactician()
fr = ([(1, [unit("E1.2", 0, 300, 100, visible=False)])] + [(2, [unit("E1.2", 0, 300, 100)])]
      + [(k, [unit("E1.2", 0, 300, 40, visible=False)]) for k in range(3, 40)])
h = run(t, fr)
hid = h.level("E1.2") == 1 and h.facts("E1.2")["lost"] == 0.0 and t.h1.mem["E1.2"].start == 100
h = run(t, [(40, [unit("E1.2", 0, 300, 92), unit("A1.2", 0, 280)])])
check("enemy out of sight: first visible start, hidden losses not counted, no burst over the gap",
      hid and h.level("E1.2") == 2 and h.facts("E1.2")["burst"] == 0.0 and h.facts("E1.2")["rate"] == 0.0, h.facts("E1.2"))

print("--- 3. break score parts and bands")
t = tactician()
h = run(t, [(1, [unit("A1.2", 0, 0, 100)]), (2, [unit("A1.2", 0, 0, 50)])])
mor = CS.morale_share(t, unit("A1.2", 0, 0))
check("men lost part: 50 % lost gives the full 25 (+ morale)", h.score("A1.2") == round(25 + 10 * mor), (h.score("A1.2"), mor))
lo, hi = CS.morale_range(DB)
check("morale inverted within the json range (lower morale = higher share)",
      lo < hi and CS.morale_share(t, unit("E1.2", 0, 0)) > CS.morale_share(t, unit("A1.2", 0, 0)), (lo, hi))
t = tactician(fat={"A1.2": 5.0})
h = run(t, [(1, [unit("A1.2", 0, 0)])])
check("fatigue part: level 5 gives 20", h.score("A1.2") == round(20 + 10 * mor), h.score("A1.2"))
t = tactician()
h = run(t, [(1, [unit("A1.2", 0, 0, bearing=0.0), unit("E1.2", -20, 0), unit("E1.1", 20, 0)])])
check("flanked from both sides: +15", h.facts("A1.2")["flank"] and h.score("A1.2") == round(15 + 10 * mor), h.facts("A1.2"))
rate = [(k, [unit("A1.2", 0, 0, 100 - 2 * max(0, k - 5)), unit("E1.2", 0, 20, 100)]) for k in range(1, 36)]
h = run(tactician(), rate)
check("loss rate over 25 s: 60 %/min or more gives the full 30 (+ 25 lost + morale)",
      h.facts("A1.2")["rate"] >= 60 and h.score("A1.2") == round(30 + 25 + 10 * mor), (h.score("A1.2"), h.facts("A1.2")))
check("bands 39 / 40 / 70 / 90", [CS.band_of(v) for v in (39, 40, 69, 70, 89, 90)] == [
    "steady", "shaken", "shaken", "near break", "near break", "about to rout"])

print("--- 4. hook, briefing note, log, cost")
logs = []
t = tactician(logs=logs)
run(t, [(1, [unit("A1.2", 0, 0, 100)]), (2, [unit("A1.2", 0, 0, 70)])])
check("log line on a rise to worn and note text", any(l.startswith("H1: A1.2 state 3 worn") for l in logs)
      and t.h1.note("A1.2").startswith("state 3 worn, break "), (logs, t.h1.note("A1.2")))
old = T.H1_ON
try:
    T.H1_ON = True
    t = tactician()
    t.fatigue = T.FA.Fatigue()
    st = scene(1, [unit("A1.2", 0, 0), unit("A1.3", 30, 0), unit("E1.2", 0, 20)])
    t.step(st)
    on_ok = getattr(t, "h1", None) is not None and t.h1.level("A1.2") == 2 and "break" in t.unit_line(st["by_id"]["A1.2"])
    T.H1_ON = False
    t2 = tactician()
    t2.fatigue = T.FA.Fatigue()
    t2.step(scene(1, [unit("A1.2", 0, 0), unit("E1.2", 0, 20)]))
    off_ok = getattr(t2, "h1", None) is None and "break" not in t2.unit_line(st["by_id"]["A1.2"])
finally:
    T.H1_ON = old
check("hook in Tactician.step: switch on fills tac.h1 and the briefing line", on_ok)
check("switch off: nothing computed, no briefing text", off_ok)
us = [unit("A1.2" if i % 2 else "E1.2", i * 3.0, (i % 7) * 4.0, 100) for i in range(80)]
for i, u in enumerate(us):
    u["id"] = "%s1.%d" % (u["side"], i + 2)
t = tactician()
t0 = time.perf_counter()
for k in range(1, 61):
    for u in us:
        u["men"] = max(1, 100 - k // 3)
    st = scene(k, us)
    t.observe(st)
    CS.update(t, st)
ms = (time.perf_counter() - t0) * 1000.0 / 60
check("cheap: 80 units under 15 ms per tick (with observe)", ms < 15.0, "%.1f ms" % ms)

if fails:
    print("RESULT h1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT h1: OK (0 errors)")
