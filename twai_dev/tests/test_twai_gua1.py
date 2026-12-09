"""test_twai_gua1.py - GUA1: the battle is given up once over all TWAI armies, with a hopeless veto (twai_giveupall.py).
One army passes through (today); a wing view (st["friends"] with other own armies): side not lost = the locally lost
army holds its line before tac.hopeless is set (N7, answer I), side lost = it gives up with the others; helper rule J;
field only; never raises. Full steps on the Z13z7 hopeless scene. Start: python twai_dev\\tests\\test_twai_gua1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import os
import sys

import twai_giveup as GU
import twai_giveupall as GUA
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def un(uid, typ, x, z, kind="inf", men=150, routing=False, bearing=0.0):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": routing, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": 2.4, "bearing": bearing,
            "general": uid == "A1.1"}


def mkst(units, tick, friends=None, **extra):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
          "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    if friends is not None:
        st["friends"] = [dict(u) for u in friends]
    st.update(extra)
    return st


def tac(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line2"}
    t.phase, t.phase_since = "engage", 0
    t.hammer_go = {"hammer_left": True}
    return t


# the Z13z7 6f scene: 150 own men against 960, two first-line units gone: hopeless by the old men rule
HOPE = [un("A1.1", "Rom_General", 0, -150, "cav", men=40), un("A1.5", "Rom_Hastati", -40, -20, men=60),
        un("A1.4", "Rom_Hastati", 300, -300, men=50)]
HOPE += [un("E1.%d" % i, "Gal_Axemen", -60 + 20 * i, 0, men=160, bearing=180.0) for i in range(2, 8)]
BIG = [un("A2.%d" % i, "Rom_Hastati", 600 + 30 * i, -100, men=150) for i in range(1, 7)]    # 900 men: side not lost
SMALL = [un("A2.1", "Rom_Hastati", 600, -100, men=50)]                                       # 50 men: side lost


def run(friends=None, on=True, ticks=1, **extra):
    """Full Tactician steps; returns (tac, logs, {uid: task})."""
    logs = []
    t = tac(logs)
    old = (T.VERDICT_ON, GU.GIVEUP_ON, GUA.GUA1_ON)
    T.VERDICT_ON, GU.GIVEUP_ON, GUA.GUA1_ON = False, False, on   # the old men rule, as in test_twai_z13z7 6f
    try:
        for k in range(ticks):
            t.step(mkst(HOPE, 1100 + k, friends, **extra), {})
    finally:
        T.VERDICT_ON, GU.GIVEUP_ON, GUA.GUA1_ON = old
    tasks = {}
    for g in t.last_groups or []:
        for u in g.get("units") or []:
            tasks.setdefault(u, g.get("task"))
    return t, logs, tasks


def gua_lines(logs):
    return [s for s in logs if "GUA1" in s]


print("--- 1. one army: pass through (today's behaviour)")
t_off, l_off, k_off = run(on=False)
t_on, l_on, k_on = run(on=True)
check("switch off: the scene is hopeless, A1.4 withdraws (today)", t_off.hopeless and k_off.get("A1.4") == "withdraw", k_off)
check("switch on, one army: the same tasks as switch off", k_on == k_off, (k_on, k_off))
check("switch on, one army: hopeless and the usual log, no GUA1 line",
      t_on.hopeless and any("Battle hopeless" in s for s in l_on) and not gua_lines(l_on), gua_lines(l_on))
t2 = tac([])
st2 = mkst(HOPE + [un("A2.1", "Rom_Hastati", 600, -100)], 5)
check("A1 and A2 in one view (today: one Tactician sees all side A units): pass through",
      GUA.gate(t2, st2, t2.foes(st2), T.HOPELESS_RATIO) is None)
check("empty friends list: pass through", GUA.gate(t2, mkst(HOPE, 5, []), t2.foes(st2), T.HOPELESS_RATIO) is None)

print("--- 2. wing view, side not lost: the locally lost army holds its line (N7, I)")
t_h, l_h, k_h = run(BIG, ticks=2)
check("hopeless never set (NR1, MK1, TP1, RP1, ESC1 stay on)", not getattr(t_h, "hopeless", False))
check("no withdraw order for any unit", "withdraw" not in k_h.values(), k_h)
check("no last stand group (the normal plan keeps the melee)", not any(str(g.get("name", "")).startswith("Last stand")
                                                                     for g in t_h.last_groups or []))
check("nobody marked withdrawn", not t_h.withdrawn, t_h.withdrawn)
hl = gua_lines(l_h)
check("one GUA1 line over two ticks: locally lost, holds its line", len(hl) == 1 and "locally lost" in hl[0]
      and "holds its line" in hl[0] and "army A1" in hl[0], hl)
check("Claude not asked about a hopeless battle", not any("hopeless" in r for r in t_h.ask_reasons), t_h.ask_reasons)
check("the general's escape (GE1) has no hopeless gate, so it stays available",
      "hopeless" not in inspect.getsource(__import__("twai_genescape")))

print("--- 3. wing view, side lost: the army gives up with the others")
t_g, l_g, k_g = run(SMALL)
gl = gua_lines(l_g)
check("hopeless set, the same orders as today's give up of one army (withdraw, Z13z8 sticky rules)",
      t_g.hopeless and k_g == k_off and k_g.get("A1.4") == "withdraw", (k_g, k_off))
check("GUA1 line: side lost over all armies, totals named", len(gl) == 1 and "side lost over all armies" in gl[0]
      and "200 own men" in gl[0] and "against 960" in gl[0], gl)
t_s, l_s, _ = run(SMALL)
t_s.step(mkst(HOPE, 1200, BIG), {})
check("given up once: later friends with many men do not undo it (sticky)", t_s.hopeless and len(gua_lines(l_s)) == 1)
t3 = tac([])
st3 = mkst(HOPE[:3] + HOPE[3:4], 5, BIG[:2], gua1_foes=HOPE[3:] + [un("E2.%d" % i, "Gal_Axemen", 0, 500, men=160)
                                                                    for i in range(1, 9)])
check("st['gua1_foes'] (the whole enemy) decides over the lane foes of the view",
      GUA.gate(t3, st3, t3.foes(st3), T.HOPELESS_RATIO) == "give_up")
check("switch off with friends: today's rule (hopeless, withdraw)", run(BIG, on=False)[0].hopeless)

print("--- 4. helper rule J")
PL_OK = [un("E1.1", "Rom_Hastati", 0, 50), un("E1.2", "Rom_Hastati", 30, 50)]
PL_RT = [dict(u, routing=True) for u in PL_OK]
t4 = tac([])
f4 = t4.foes(mkst(HOPE, 5))
check("player army fighting: None (its own hopeless rule decides)",
      GUA.gate(t4, mkst(HOPE, 5, PL_OK, help1=True, help1_player="E1"), f4, 0.3) is None)
check("player army all routing: give up", GUA.gate(t4, mkst(HOPE, 6, PL_RT, help1=True, help1_player="E1"), f4, 0.3)
      == "give_up")
t5 = tac([])
GUA.gate(t5, mkst(HOPE, 5, PL_OK, help1=True, help1_player="E1"), f4, 0.3)
check("player units seen, then gone at the map edge (ids missing): give up",
      GUA.gate(t5, mkst(HOPE, 6, [], help1=True, help1_player="E1"), f4, 0.3) == "give_up")
t6 = tac([])
check("no player unit ever seen (late arrival): None", GUA.gate(t6, mkst(HOPE, 5, [], help1=True, help1_player="E1"),
                                                                f4, 0.3) is None)
check("helper view without the player army key: None",
      GUA.gate(t6, mkst(HOPE, 5, PL_RT, help1=True), f4, 0.3) is None)

print("--- 5. field only, never raises, hook placement")
t7 = tac([])
t7.battle = {"kind": "naval", "ai": "defender", "battle_type": "naval_standard"}
check("naval battle: None", GUA.gate(t7, mkst(HOPE, 5, SMALL), f4, 0.3) is None)
t7.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_standard"}
check("city battle: None", GUA.gate(t7, mkst(HOPE, 5, SMALL), f4, 0.3) is None)
l8 = []
t8 = tac(l8)
bad = [dict(SMALL[0], men="x")]
r1 = GUA.gate(t8, mkst(HOPE, 5, bad), f4, 0.3)
r2 = GUA.gate(t8, mkst(HOPE, 6, bad), f4, 0.3)
check("broken friend data: None, one 'GUA1 error' line", r1 is None and r2 is None
      and len([s for s in l8 if "GUA1 error" in s]) == 1, l8)
src = inspect.getsource(T.Tactician.hopeless_groups)
hook = [ln for ln in src.splitlines() if "GUA" in ln or "gua ==" in ln]
check("hook before both 'self.hopeless = True' of today's rules and at most 10 lines",
      src.index("GUA.gate") < src.index("self.hopeless = True   # side lost") < src.index("H6: the battle state")
      and len(hook) <= 10, hook)

print("RESULT %d failures" % len(fails))
sys.exit(len(fails))
