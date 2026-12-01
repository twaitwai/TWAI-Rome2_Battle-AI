"""test_twai_lc2.py - LC2: the side jobs ask LC1's place and effect rule BEFORE they pick a line 1 unit
(twai_linekeep.may_side, owner 21.11.). Synthetic scenes in metres, bearing 0 = facing +z, the line faces +z from the
anchor (0, 0), types from twai_units.json. Start: python twai_dev\\tests\\test_twai_lc2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_elshock as ES
import twai_linekeep as LK
import twai_escortleash as ML
import twai_mcover as MC
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
PIKE, SWORD, SPEAR, CAV, GEN = "Gre_Bronze_Shield_Pike", "Gal_Shortswordsmen", "Rom_Hastati", "Gal_Medium_Cav", "Rom_General"
JAV, ELE = "Gal_Karian_Skirmishers", "3c_Sas_Armoured_Indian_War_Elephants"


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=40.0):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": width, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1", "A1.6": "line2",
         "A1.8": "missile", "A1.9": "line2"}


def tactician(logs, st, phase="engage"):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = phase, 0, {"intent": "x", "posture": "attack"}, dict(ROLES)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def line(name, uids, z=0.0):
    return {"name": name, "units": list(uids), "task": "move", "to": [0, z], "shape": "line", "face": [0, 300],
            "run": False, "engage_within_m": 40.0}


def back(logs):
    return [x for x in logs if x.startswith("LC1:") and "back into the line" in x]


def names(groups):
    return {u: g["name"] for g in groups for u in g["units"]}


def switched(on, fn):
    """fn() with LK.LC2_ON = on, the switch restored after."""
    old = LK.LC2_ON
    LK.LC2_ON = on
    try:
        return fn()
    finally:
        LK.LC2_ON = old


print("--- 1. may_side: LC1's rule as a yes or no before the pick")
U = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", SWORD, -50, 0), unit("A1.4", PIKE, 50, 0), unit("A1.5", SPEAR, 100, 0),
     unit("A1.6", SWORD, 30, -90), unit("E1.1", SWORD, -50, 160), unit("E1.2", SWORD, 50, 30), unit("E1.3", CAV, 100, 30)]
st = scene(60, U)
t = tactician([], st)
b = st["by_id"]
check("1a: swords of line 1 160 m from a foot target: no; a line 2 unit as far away: yes",
      LK.may_side(t, st, b["A1.2"], b["E1.1"]) is False and LK.may_side(t, st, b["A1.6"], b["E1.1"]) is True)
res = [LK.may_side(t, st, b["A1.4"], x) for x in (b["E1.2"], "E1.2", (50.0, 16.0), (50.0, 10.0))]
check("1b: pikes 30 m from the target (unit or id): no (15 m), 16 m from a point: no, 10 m: yes",
      res == [False, False, False, True], res)
check("1c: spears 30 m from cavalry: yes; swords near cavalry (kind 'cav' at a point 10 m away): no",
      LK.may_side(t, st, b["A1.5"], b["E1.3"]) is True and LK.may_side(t, st, b["A1.2"], (-50.0, 10.0), "cav") is False
      and LK.may_side(t, st, b["A1.2"], (-50.0, 10.0)) is True)
t.siege_def = lambda: True
siege = LK.may_side(t, st, b["A1.2"], b["E1.1"])
del t.siege_def
t.hopeless = True
hopeless = LK.may_side(t, st, b["A1.2"], b["E1.1"])
t.hopeless = False
check("1d: siege, hopeless and deployment: always yes (LC1 does not act there)",
      siege and hopeless and LK.may_side(t, dict(st, phase="deploy"), b["A1.2"], b["E1.1"]), (siege, hopeless))
st_m = scene(60, U + [unit("E1.9", SWORD, -50, 15)])
t_m = tactician([], st_m)
check("1e: a line 1 unit in melee: yes (LC1 never touches it)", LK.may_side(t_m, st_m, st_m["by_id"]["A1.2"],
                                                                             st_m["by_id"]["E1.1"]) is True)
try:
    ok = LK.may_side(t, st, {"id": "A1.2", "x": None}, b["E1.1"]) is True and LK.may_side(None, None, None, None)
    ok = ok and LK.box_free(None, None, [1], []) == [1] and LK.escort_ok(None, None, None, None, None, 20.0) is True
except Exception as e:  # noqa
    ok = e
check("1f: broken input never raises and says yes (the old filter); switch on by default", ok is True and LK.LC2_ON is True,
      ok)

print("--- 2. general guard box: a near or non-line unit instead of a far line 1 unit")
BOX = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", SPEAR, -150, 0), unit("A1.3", SWORD, 0, 0), unit("A1.4", PIKE, 150, 0),
       unit("A1.6", SWORD, 30, -90), unit("E1.3", SWORD, 0, -60)]


def box(units, on, ticks=(60, 61), prep=None):
    """The box as Tactician.step calls it, the role groups, then LC1 (two ticks). Returns (picks per tick, groups, logs, t)."""
    def go():
        logs = []
        t = tactician(logs, scene(60, units))
        if prep:
            prep(t)
        picks = []
        for tick in ticks:
            st = scene(tick, [dict(u) for u in units])
            t.tick, used = tick, set()
            gs = t.general_guard_groups(st, t.foes(st), used)
            gs += [line("Line 1", [u for u in ("A1.2", "A1.3", "A1.4", "A1.5") if u not in used and u in st["by_id"]]),
                   line("Line 2", [u for u in ("A1.6",) if u not in used and u in st["by_id"]], -50)]
            gs = [x for x in gs if x["units"]]
            picks.append(sorted(x["units"][0] for x in gs if x["name"].startswith("Guard general")))
            LK.apply(t, st, gs, t.foes(st))
        return picks, gs, logs, t
    return switched(on, go)


picks, gs, logs, t = box(BOX, True)
check("2a: on: the box takes the near line 2 unit A1.6 at once, not the far spears A1.2 or pikes A1.4 (150 m)",
      picks == [["A1.6"], ["A1.6"]] and names(gs).get("A1.2") == "Line 1" and set(t.gen_guard) == {"A1.6"}, (picks, t.gen_guard))
check("2b: on: LC1 logged no 'back into the line' for the box", not back(logs), logs)
picks, gs, logs, t = box(BOX, False)
check("2c: off: the old filter takes A1.2 and A1.4, LC1 sends them back as before",
      picks[0] == ["A1.2", "A1.4"] and len(back(logs)) == 2, (picks, back(logs)))
picks, gs, logs, t = box([u for u in BOX if u["id"] != "A1.6"], True)
check("2d: on, only far line 1 units free: the box still gets one guard (the spears A1.2 by the box's own order), LC1 "
      "keeps it ('keeps the general guard'), no 'back into the line'", picks == [["A1.2"], ["A1.2"]] and not back(logs)
      and any(x.startswith("LC1: A1.2 keeps the general guard") for x in logs), (picks, logs))
CAVB = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", SPEAR, -150, 0), unit("A1.3", SWORD, 0, 0),
        unit("E1.5", CAV, 0, -60)]
picks, gs, logs, t = box(CAVB, True)
check("2e: on, cavalry at the general and only far line 1 units free: the last resort is the suited spears A1.2 (170 m), "
      "not the nearer swords A1.3 (80 m); never empty", picks == [["A1.2"], ["A1.2"]] and not back(logs), (picks, logs))
NEAR = [unit("A1.1", GEN, 0, -80, 100), unit("A1.5", SPEAR, 25, -30), unit("A1.6", SWORD, 30, -150),
        unit("E1.3", SWORD, 0, -60), unit("E1.5", CAV, -10, -100)]
picks, gs, logs, t = box(NEAR, True, prep=lambda t: setattr(t, "gen_guard", {"A1.5": "E1.3"}))
check("2f: on: a line 1 guard near its own target (39 m) keeps it although a second threat (cavalry, 78 m) appears; "
      "the box is never empty while a non-line unit is free", picks == [["A1.5", "A1.6"], ["A1.5", "A1.6"]]
      and t.gen_guard.get("A1.5") == "E1.3" and not back(logs), (picks, t.gen_guard, logs))

print("--- 3. free flank job: the next candidate instead of a far line 1 unit")
FL = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", SWORD, -150, 0), unit("A1.3", SWORD, 0, 0), unit("A1.5", SPEAR, 35, 10),
      unit("A1.6", SWORD, -60, -60), unit("E1.1", SWORD, 0, 20)]


def flank(units, on, cands, kind="line1"):
    def go():
        logs = []
        st = scene(200, [dict(u) for u in units])
        t = tactician(logs, st)
        t.free_since = {u: 100 for u in cands}
        gs = t.free_flank_groups(st, t.foes(st), [st["by_id"][u] for u in cands], set(), kind)
        gs += [line("Line 1", [u for u in ("A1.2", "A1.3", "A1.5") if u not in names(gs) and u in st["by_id"]])]
        LK.apply(t, st, gs, t.foes(st))
        return names(gs), logs, t
    return switched(on, go)


o, logs, t = flank(FL, True, ["A1.2", "A1.5"])
check("3a: on: the far swords A1.2 (150 m) get no flank job, the near spears A1.5 (36 m) take it",
      o.get("A1.5") == "Flank A1.5" and o.get("A1.2") == "Line 1" and set(t.free_job) == {"A1.5"}, (o, t.free_job))
check("3b: on: LC1 logged no 'back into the line' for the flank job", not back(logs), logs)
o, logs, t = flank(FL, False, ["A1.2", "A1.5"])
check("3c: off: the old filter gives A1.2 the job, LC1 sends it back and frees the job memory",
      o.get("A1.2") == "Line 1" and len(back(logs)) == 1 and "A1.2" not in t.free_job, (o, logs, t.free_job))
o, logs, t = flank(FL, True, ["A1.2"])
o2, logs2, t2 = flank(FL, True, ["A1.6"], "line2")
check("3d: on: a far line 1 unit as the only candidate stays out; a line 2 unit as far away still takes the job",
      o.get("A1.2") == "Line 1" and not t.free_job and o2.get("A1.6") == "Flank A1.6" and not back(logs + logs2), (o, o2))

print("--- 4. EL2 helpers: near or non-line helpers")
EL = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", SWORD, -50, 0), unit("A1.3", SWORD, 0, 5), unit("A1.4", PIKE, 50, 0),
      unit("A1.6", SWORD, 30, -90), unit("A1.9", ELE, 0, 30), unit("E1.1", SWORD, 0, 40)]


def helpers(on):
    def go():
        logs = []
        st = scene(60, [dict(u) for u in EL])
        t = tactician(logs, st)
        b = st["by_id"]
        out = ES.helpers(t, st, b["A1.9"], b["E1.1"], t.own(st), t.foes(st), 35.0, set(), {"help": {}})
        gs = out + [line("Line 1", [u for u in ("A1.2", "A1.3", "A1.4") if u not in names(out)])]
        LK.apply(t, st, gs, t.foes(st))
        return sorted(x["units"][0] for x in out), logs
    return switched(on, go)


h, logs = helpers(True)
check("4a: on: helpers A1.3 (line 1, 35 m) and A1.6 (line 2, 137 m), not A1.2 (64 m) or the pikes A1.4 (64 m)",
      h == ["A1.3", "A1.6"], h)
check("4b: on: LC1 logged no 'back into the line' for EL2", not back(logs), logs)
h, logs = helpers(False)
check("4c: off: the old filter takes a far line 1 helper, LC1 sends it back", "A1.6" not in h and len(back(logs)) == 1,
      (h, logs))

print("--- 5. MS1 escort: the next candidate instead of a far line 1 unit")
MS = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", SWORD, 220, 0), unit("A1.3", SWORD, 0, 0), unit("A1.5", SPEAR, 100, 0),
      unit("A1.6", SWORD, 230, -60), unit("A1.8", JAV, 300, 50), unit("E1.3", CAV, 300, 300), unit("E1.1", SWORD, 0, 400)]


def escort(on, sticky, roles=MC.ESCORT_PLAN_ROLES):
    def go():
        logs = []
        st = scene(60, [dict(u) for u in MS])
        t = tactician(logs, st)
        if sticky:
            t.mc_escort = {"A1.8": "A1.2"}
        gs = [line("Line 1", ["A1.2", "A1.3", "A1.5"]), line("Line 2", ["A1.6"], -60),
              {"name": "Missiles A1.8", "units": ["A1.8"], "task": "halt"}]
        old, MC.ESCORT_PLAN_ROLES = MC.ESCORT_PLAN_ROLES, roles
        ml1, ML.ML1_ON = ML.ML1_ON, False   # pinned (ML1, owner 22.11.): the escort goes ahead while E1.3 is free; ML1
        try:                                # puts the javelins behind the foot instead (test_twai_ml1)
            MC.cover_groups(t, st, gs, t.foes(st))
        finally:
            MC.ESCORT_PLAN_ROLES, ML.ML1_ON = old, ml1
        LK.apply(t, st, gs, t.foes(st))
        return names(gs), dict(t.__dict__.get("mc_escort") or {}), logs
    return switched(on, go)


o, esc, logs = escort(True, True)
check("5a: on: the remembered escort A1.2 (line 1, 94 m from the escort point, swords against cavalry) is let go, the "
      "line 2 unit A1.6 escorts", o.get("A1.6") == "Escort of A1.8" and esc == {"A1.8": "A1.6"} and not back(logs),
      (o, esc, logs))
o, esc, logs = escort(False, True)
check("5b: off: the remembered A1.2 escorts as before, LC1 sends it back", o.get("A1.2") == "Line 1"
      and len(back(logs)) == 1, (o, esc, logs))
wide = ("reserve", "line2", "line1")
o, esc, logs = escort(True, False, wide)
o2, esc2, logs2 = escort(False, False, wide)
check("5c: candidates (line 1 allowed for the test): on picks A1.6, off picks the nearer A1.2 (LC1 sends it back)",
      esc == {"A1.8": "A1.6"} and not back(logs) and any("A1.2 goes with it as escort" in x for x in logs2)
      and len(back(logs2)) == 1,
      (esc, esc2, logs, logs2))

print("--- 6. through Tactician.step: the box in a full step, siege unchanged")


def stepped(on):
    def go():
        logs = []
        us = [dict(u) for u in BOX] + [unit("A1.5", SPEAR, 60, 0), unit("E1.1", SWORD, 0, 30)]
        st = scene(60, us)
        t = tactician(logs, st)
        out = []
        for tick in (60, 61):
            t.step(scene(tick, [dict(u) for u in us]))
            out.append(names(t.last_groups))
        return out, logs, t
    return switched(on, go)


out, logs, t = stepped(True)
out2, logs2, t2 = stepped(False)
g_on = sorted(u for u, n in out[-1].items() if n.startswith("Guard general"))
g_off = sorted(u for u, n in out2[0].items() if n.startswith("Guard general"))
check("6a: Tactician.step on: the box holds A1.6, no far line 1 unit and no LC1 'back into the line' line",
      g_on == ["A1.6"] and not back(logs), (out, back(logs)))
check("6b: Tactician.step off: LC1 sends far box guards back as before", len(back(logs2)) >= 1, (out2, back(logs2)))
st = scene(60, [dict(u) for u in BOX])
t = tactician([], st)
t.siege_def = lambda: True
on = switched(True, lambda: LK.box_free(t, st, [st["by_id"]["A1.2"]], [st["by_id"]["E1.3"]]))
check("6c: siege: the filters keep the old candidates (box_free and may_side say yes)",
      [a["id"] for a in on] == ["A1.2"] and LK.may_side(t, st, st["by_id"]["A1.2"], st["by_id"]["E1.3"]), on)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
