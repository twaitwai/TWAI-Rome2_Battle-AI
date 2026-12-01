import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
"""test_twai_pt1b.py - PT1 fix 19.11.: the PLAN TASKS briefing row tells the real state of a hold_off task
(twai_planbrief.py, hook in twai_plancheck.brief_lines) and the pin check never counts the holder itself.
Scene after session 20261119_113034 battle 2: A1.3 holds the pikes E1.2 off, ends up in frontal melee with them.
Start: python twai_dev/tests/test_twai_pt1b.py"""
import os

import twai_pikes as PK
import twai_planbrief as PB
import twai_plancheck as PTC
import twai_plantask as PT
import twai_tactics as T

PT.PT1_ON = True
PK.PK1_ON = True
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails, done = [], []


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Hastati", "inf"), "A1.4": ("Rom_Hastati", "inf"), "E1.1": ("Gre_Royal_Cav", "cav"),
         "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.3": ("Gre_Hoplites", "inf"),
         "E1.4": ("Gre_Helot_Javelinmen", "ranged")}
POS = {"A1.1": (0, -150, 0), "A1.2": (0, 20, 0), "A1.3": (60, 20, 0), "A1.4": (54, -120, 0),
       "E1.1": (150, 300, 180), "E1.2": (0, 100, 180), "E1.3": (-120, 100, 180), "E1.4": (0, 165, 180)}
IDS = list(POS)
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2"}
HOLD = {"unit": "A1.3", "action": "hold_off", "target": "E1.2", "then": "E1.3", "then_from": "flank"}
FRONT, SIDE, REAR = (0, 82, 0), (24, 100, 270), (0, 118, 180)   # A1.3 in contact with E1.2 (faces -z)


def unit(uid, x, z, b, routing=False):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": b,
            "men": 150, "routing": routing, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": 40.0, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, routing=(), **mv):
    us = [unit(u, *mv.get(u.replace(".", "_"), POS[u]), routing=u in routing) for u in IDS]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def hold(logs=None, hold_=HOLD):
    th = T.Tactician(DB, log=(logs if logs is not None else []).append)
    th.anchor, th.face = (0.0, -60.0), (0.0, 300.0)
    th.plan = {"intent": "x", "posture": "attack", "min_reserve": 0}
    th.roles = dict(ROLES)
    th.phase, th.phase_since = "engage", 0
    th.sp = {"opposite": {}, "escort": None, "focus": [], "hunt": "none", "order": None, "told": set()}
    PTC.take(th, {"intent": "x", "keep_plan": False, "tasks": [hold_]}, scene(299))
    PT.groups(th, scene(300), th.foes(scene(300)), set())
    return th, PT.state(th)["tasks"]["A1.3"]


def row(th, st, t):
    return PB.row(th, st, "A1.3", t, st["tick"])


print("--- 1. briefing row of a hold_off task")
th, tk = hold()
tk["holder"] = "PK1"
th._pk1 = {"P": {"E1.2": {"a": "A1.3", "st": "HOLD"}}, "said": set(), "tick": None}
r_hold = row(th, scene(310), tk)
check("PK1 holds, no contact: 'held by PK1 (state HOLD), part 1 since 11 s'",
      r_hold.endswith("| running | held by PK1 (state HOLD), part 1 since 11 s"), r_hold)
for name in ("BACK", "SIDE", "PIN"):
    th._pk1["P"]["E1.2"]["st"] = name
    r = row(th, scene(310), tk)
    check("PK1 state %s is named" % name, "held by PK1 (state %s)" % name in r, r)
del th._pk1
r_nopk = row(th, scene(310), tk)
check("no tac._pk1: plain 'held by PK1', no state, no error", "held by PK1, part 1" in r_nopk
      and "state" not in r_nopk, r_nopk)
tk["holder"] = "PT1"
check("own plan group: 'held by its plan group'", "held by its plan group" in row(th, scene(310), tk))
r_run = row(th, scene(310, A1_3=FRONT), tk)
check("running and in front contact: 'in melee with E1.2 (front), the hold failed', no holder",
      r_run.endswith("| running | in melee with E1.2 (front), the hold failed") and "held by" not in r_run, r_run)
r_side, r_rear = row(th, scene(310, A1_3=SIDE), tk), row(th, scene(310, A1_3=REAR), tk)
check("contact on the side and in the rear is named", "in melee with E1.2 (side)" in r_side
      and "in melee with E1.2 (rear)" in r_rear, (r_side, r_rear))
snb = scene(310, A1_3=FRONT)
snb["by_id"]["E1.2"]["bearing"] = None
r_nb = row(th, snb, tk)
check("target without a bearing: no side qualifier", "in melee with E1.2, the hold failed" in r_nb, r_nb)

print("--- 2. the log case: done task, holder frozen at PK1")
th2, tk2 = hold()
tk2["holder"], tk2["status"] = "PK1", "done"
th2._pk1 = {"P": {"E1.2": {"a": "A1.3", "st": "HOLD"}}, "said": set(), "tick": None}
r_log = row(th2, scene(500, A1_3=FRONT), tk2)
check("done, holder still PK1, A1.3 in front melee: 'hold failed', no 'held by', no 'since'",
      "| done | in melee with E1.2 (front), the hold failed" in r_log and "held by" not in r_log
      and "since" not in r_log, r_log)
lg = []
th3, tk3 = hold(lg)
tk3["holder"] = "PK1"
st3 = scene(301, routing=("A1.2",))
PT.groups(th3, st3, th3.foes(st3), set())
bl3 = PTC.brief_lines(th3, scene(400))
r3 = next((x for x in bl3 if x.startswith("  A1.3:")), "")
check("done without contact: 'ended (hold released, neighbour A1.2 routs)', no holder, part or time",
      tk3["status"] == "done" and r3.endswith("| done | ended (hold released, neighbour A1.2 routs)")
      and "held by" not in r3 and "part" not in r3, (tk3["status"], r3))
tk3.pop("why")
r3b = row(th3, scene(400), tk3)
check("done without a reason: the row ends with 'done'", r3b.endswith("| done"), r3b)
th4, tk4 = hold()
tk4["part"], tk4["t1"] = 2, 305
sp2 = scene(320, A1_3=FRONT, E1_3=(0, 100, 180), E1_2=(200, 300, 180))
r_p2 = row(th4, sp2, tk4)
check("part 2 (now on E1.3) in melee with E1.3: no 'failed', holder line as before",
      "(now on E1.3)" in r_p2 and "failed" not in r_p2 and "part 2 since 15 s" in r_p2, r_p2)
r_p2b = row(th4, scene(320, A1_3=FRONT), tk4)
check("part 2 next to the old target E1.2: no 'hold failed'", "failed" not in r_p2b, r_p2b)
bl_b = PTC.brief_lines(th2, scene(500, A1_3=FRONT))
check("brief_lines carries the new row (hook in twai_plancheck)",
      any("A1.3: hold_off E1.2 then E1.3 flank" in x and "the hold failed" in x for x in bl_b), bl_b)
nob = scene(500)
nob.pop("by_id")
check("brief_lines without by_id: no error, plain row", any(x.startswith("  A1.3:") for x in PTC.brief_lines(th2, nob)))
PT.PT1_ON = False
check("switch off: no PLAN TASKS lines", PTC.brief_lines(th2, scene(500, A1_3=FRONT)) == [])
PT.PT1_ON = True

print("--- 3. the pin check never counts the holder itself")
la = []
ta, tka = hold(la)
parts = []
for k in range(301, 312):
    sa = scene(k, A1_3=FRONT)
    PT.groups(ta, sa, ta.foes(sa), set())
    parts.append((tka["part"], tka["status"]))
pm = dict(__import__("twai_pikepin").pinned(scene(311, A1_3=FRONT), ta))
check("holder alone in melee with E1.2 for 10 s: the hold is not released as 'pinned by another own unit'",
      parts[-1] == (1, "running") and not any("pinned by another" in x for x in la), (parts, la[-2:]))
check("PK2 map names the holder A1.3 as the pinner of E1.2", pm.get("E1.2") == "A1.3", pm)
check("loose() is None for the holder in melee with its own target",
      PTC.loose(ta, scene(312, A1_3=FRONT), "A1.3", tka) is None)
lb = []
tb, tkb = hold(lb)
pb = []
for k in range(301, 309):
    sb = scene(k, A1_3=FRONT, A1_2=(-20, 82, 0))   # A1.2 fights E1.2 too
    PT.groups(tb, sb, tb.foes(sb), set())
    pb.append(tkb["part"])
check("another own unit A1.2 in melee with E1.2 for 5 s: released, then E1.3",
      pb[:4] == [1, 1, 1, 1] and pb[-1] == 2
      and any("hold on E1.2 released (E1.2 pinned by another own unit), then E1.3" in x for x in lb), (pb, lb[-2:]))

print("%d checks, %d failed" % (len(done), len(fails)))
raise SystemExit(len(fails))
