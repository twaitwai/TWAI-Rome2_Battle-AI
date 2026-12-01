"""test_twai_lc1.py - LC1: a side job takes a line 1 unit only where and when it is effective (twai_linekeep.py, owner
21.11.). Synthetic scenes in metres, bearing 0 = facing +z, the line faces +z from the anchor (0, 0), types from
twai_units.json. Start: python twai_dev\\tests\\test_twai_lc1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_linekeep as LK
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
PIKE, SWORD, SPEAR, CAV, GEN = "Gre_Bronze_Shield_Pike", "Gal_Shortswordsmen", "Rom_Hastati", "Gal_Medium_Cav", "Rom_General"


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


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1", "A1.8": "missile"}


def tactician(logs, st, phase="engage"):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = phase, 0, {"intent": "x", "posture": "attack"}, dict(ROLES)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def attack(uid, eid, name, **kw):
    g = {"name": name, "units": [uid], "task": "attack", "target": eid, "run": True, "on_target_lost": "nearest"}
    g.update(kw)
    return g


def line1(uids):
    return {"name": "Line 1", "units": list(uids), "task": "move", "to": [0, 0], "shape": "line", "face": [0, 300],
            "run": False, "engage_within_m": 40.0}


def run(groups, units, phase="engage", logs=None, prep=None):
    """LC1 on the given groups; returns (tactician, state, groups, {uid: group name}, logs)."""
    logs = [] if logs is None else logs
    st = scene(60, [unit("A1.1", GEN, 0, -80, 100)] + list(units))
    t = tactician(logs, st, phase)
    if prep:
        prep(t, st)
    gs = [dict(g) for g in groups]
    LK.apply(t, st, gs, t.foes(st))
    return t, st, gs, {u: g["name"] for g in gs for u in g["units"]}, logs


OWN = [unit("A1.2", SWORD, -50, 0), unit("A1.3", SWORD, 0, 0), unit("A1.4", PIKE, 50, 0), unit("A1.5", SPEAR, 100, 0),
       unit("A1.8", "Gal_Karian_Skirmishers", 160, 30)]

print("--- 1. place: an escort 160 m away goes back, a guard within 40 m stays, pikes only within 15 m")
esc = {"name": "Escort of A1.8", "units": ["A1.2"], "task": "move", "to": [110, 0], "shape": "free",
       "positions": [{"unit": "A1.2", "x": 110, "z": 0}], "face": [110, 200], "run": True, "engage_within_m": 40}
t, st, gs, o, logs = run([line1(["A1.3", "A1.4", "A1.5"]), esc], OWN + [unit("E1.1", SWORD, 110, 200)])
check("1a: MS1 escort 160 m away: A1.2 back into 'Line 1'", o.get("A1.2") == "Line 1", o)
check("1b: logged once 'LC1: A1.2 back into the line (MS1 escort ... is 160 m away, line 1 only within 40 m)'",
      ["LC1: A1.2 back into the line (MS1 escort on E1.1 is 160 m away, line 1 only within 40 m)"] == logs, logs)
t, st, gs, o, logs = run([line1(["A1.2", "A1.4", "A1.5"]), attack("A1.3", "E1.1", "Guard general A1.3")],
                         OWN + [unit("E1.1", SWORD, 0, 35)])
check("1c: general guard on foot 35 m away: A1.3 stays", o.get("A1.3") == "Guard general A1.3" and not logs, (o, logs))
t, st, gs, o, logs = run([line1(["A1.2", "A1.3", "A1.5"]), attack("A1.4", "E1.1", "EL2 help A1.4")],
                         OWN + [unit("E1.1", SWORD, 50, 30)])
check("1d: pikes 30 m from their EL2 help target go back, the log names the 15 m pike limit",
      o.get("A1.4") == "Line 1" and any("pikes only within 15 m" in l for l in logs), (o, logs))
t, st, gs, o, logs = run([line1(["A1.2", "A1.3", "A1.5"]), attack("A1.4", "E1.1", "EL2 help A1.4")],
                         OWN + [unit("E1.1", SWORD, 50, 10)])
check("1e: pikes 10 m from the target may help", o.get("A1.4") == "EL2 help A1.4", o)

print("--- 2. effect: against cavalry only spears, hoplites and pikes")
t, st, gs, o, logs = run([line1(["A1.2", "A1.3", "A1.4"]), attack("A1.5", "E1.3", "Guard general A1.5")],
                         OWN + [unit("E1.3", CAV, 100, 30)])
check("2a: spears (Rom_Hastati, spear_inf) 30 m from cavalry are suited: the guard job stays",
      o.get("A1.5") == "Guard general A1.5", o)
t, st, gs, o, logs = run([line1(["A1.3", "A1.4", "A1.5"]), attack("A1.2", "E1.3", "Flank A1.2", attack_from="flank")],
                         OWN + [unit("E1.3", CAV, -50, 30)])
check("2b: swords 30 m from cavalry are not suited: the flank job ends, logged",
      o.get("A1.2") == "Line 1" and any("only spears, hoplites and pikes are suited against cavalry" in l for l in logs), (o, logs))
t, st, gs, o, logs = run([line1(["A1.3", "A1.4", "A1.5"]), attack("A1.2", "E1.1", "Pair A1.2")],
                         OWN + [unit("E1.1", SWORD, -50, 150)])
check("2c: a pair against foot 150 m ahead is the line's own fight: untouched (CO1 limits it)", o.get("A1.2") == "Pair A1.2", o)


def paired(eid):
    def prep(t, st):
        t.assign["A1.2"] = (eid, 50)
    return prep


t, st, gs, o, logs = run([line1(["A1.3", "A1.4", "A1.5"]), attack("A1.2", "E1.3", "Pair A1.2")],
                         OWN + [unit("E1.3", CAV, -50, 30)], prep=paired("E1.3"))
check("2d: swords paired with cavalry: back into the line, that pairing is blocked and dropped",
      o.get("A1.2") == "Line 1" and ("A1.2", "E1.3") in t.block and "A1.2" not in t.assign, (o, t.block, t.assign))
t, st, gs, o, logs = run([line1(["A1.2", "A1.3", "A1.4"]), attack("A1.5", "E1.3", "Pair A1.5")],
                         OWN + [unit("E1.3", CAV, 100, 90)])
check("2e: spears paired with cavalry 90 m away: a chase, back into the line", o.get("A1.5") == "Line 1", o)


def foot_then_cav(t, st):
    t.assign["A1.2"] = ("E1.1", 40)                       # tick 59: its foot pair since 40
    LK.apply(t, dict(st, tick=59), [line1(["A1.2", "A1.3", "A1.4", "A1.5"])], t.foes(st))
    t.assign["A1.2"] = ("E1.3", 60)                       # tick 60: the pairing gives it the cavalry


t, st, gs, o, logs = run([line1(["A1.3", "A1.4", "A1.5"]), attack("A1.2", "E1.3", "Pair A1.2")],
                         OWN + [unit("E1.3", CAV, -50, 30), unit("E1.1", SWORD, -50, 120)], prep=foot_then_cav)
g2 = next((x for x in gs if x["name"] == "Pair A1.2"), {})
check("2f: swords refused on cavalry keep their previous foot pair: tac.assign back to E1.1 with its old time 40, "
      "'Pair A1.2' on E1.1, the cavalry pair blocked", t.assign.get("A1.2") == ("E1.1", 40) and g2.get("target") == "E1.1"
      and ("A1.2", "E1.3") in t.block, (t.assign.get("A1.2"), g2, t.block))

print("--- 3. never touched: melee, GE1/GE2, directive, plan task, exit; GE3 and H2 far away are")
far = [unit("E1.1", SWORD, 0, 160), unit("E1.9", SWORD, -50, 18)]
t, st, gs, o, logs = run([line1(["A1.3", "A1.4", "A1.5"]), attack("A1.2", "E1.1", "Flank A1.2")], OWN + far)
check("3a: A1.2 in melee (enemy 18 m away) keeps its far flank job", o.get("A1.2") == "Flank A1.2", o)
keep = [attack("A1.2", "E1.1", "Guard general GE1 A1.2"), attack("A1.3", "E1.1", "Guard general GE2 A1.3"),
        attack("A1.4", "E1.1", "Claude: A1.4"), attack("A1.5", "E1.1", "Plan: A1.5")]
t, st, gs, o, logs = run(keep, OWN + [unit("E1.1", SWORD, 0, 160)])
check("3b: GE1, GE2, a Claude directive and a plan task 160 m away are not touched",
      [o.get(u) for u in ("A1.2", "A1.3", "A1.4", "A1.5")] == [g["name"] for g in keep], o)
t, st, gs, o, logs = run([{"name": "Withdraw A1.2", "units": ["A1.2"], "task": "withdraw"},
                          attack("A1.3", "E1.1", "Guard general GE3 A1.3"), attack("A1.5", "E1.1", "H2 A1.5")],
                         OWN + [unit("E1.1", SWORD, 0, 160)])
check("3c: an exit group stays, a GE3 guard and an H2 attack 160 m away go back (no 'Line 1': own slot groups)",
      o.get("A1.2") == "Withdraw A1.2" and o.get("A1.3") == "Line 1 LC1 A1.3" and o.get("A1.5") == "Line 1 LC1 A1.5", o)
g = next(x for x in gs if x["name"] == "Line 1 LC1 A1.5")
check("3d: the slot group lies on the anchor line, moves facing +z, defends 40 m in contact",
      g["task"] == "move" and abs(g["to"][1]) < 0.01 and g["face"][1] > 200 and g.get("engage_within_m") == 40.0, g)


def paired2(t, st):
    t.assign["A1.5"] = ("E1.2", 50)


t, st, gs, o, logs = run([line1(["A1.2", "A1.3", "A1.4"]), attack("A1.5", "E1.1", "H2 A1.5")],
                         OWN + [unit("E1.1", SWORD, 0, 160), unit("E1.2", SWORD, 100, 120)], prep=paired2)
check("3e: in contact the unit goes back into its own pair (its line 1 job), not to the anchor",
      o.get("A1.5") == "Pair A1.5" and next(x for x in gs if x["name"] == "Pair A1.5")["target"] == "E1.2", o)

ROLES["A1.6"] = "line2"
lc2_was, LK.LC2_ON = getattr(LK, "LC2_ON", False), False   # LC1 after-the-fact replacement; LC2 (owner 21.11.) asks before picking
box_units = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", SPEAR, -150, 0), unit("A1.3", SWORD, 0, 0),
             unit("A1.4", PIKE, 150, 0), unit("A1.6", SWORD, 30, -90), unit("E1.3", SWORD, 0, -60)]
logs = []
st = scene(60, box_units)
t = tactician(logs, st)
names = []
for tick in (60, 61):
    st = scene(tick, [dict(u) for u in box_units])
    t.tick = tick
    used = set()
    gs = t.general_guard_groups(st, t.foes(st), used)   # the box as Tactician.step calls it, then the role groups
    gs += [line1([u for u in ("A1.2", "A1.3", "A1.4") if u not in used]),
           {"name": "Line 2", "units": [u for u in ("A1.6",) if u not in used], "task": "move", "to": [0, -50],
            "shape": "line", "face": [0, 300]}]
    gs = [x for x in gs if x["units"]]
    names.append(sorted(x["units"][0] for x in gs if x["name"].startswith("Guard general")))
    LK.apply(t, st, gs, t.foes(st))
o = {u: x["name"] for x in gs for u in x["units"]}
check("3f: the box takes the far spears A1.2 and pikes A1.4 (150 m); LC1 sends them back and frees their box memory: "
      "by tick 2 the nearer free A1.6 (line 2) holds the box job, the far ones stay out",
      names[0] == ["A1.2", "A1.4"] and o.get("A1.6") == "Guard general A1.6" and o.get("A1.2") == "Line 1"
      and o.get("A1.4") == "Line 1" and set(t.gen_guard) == {"A1.6"}, (names, o, t.gen_guard, logs))
del ROLES["A1.6"]
LK.LC2_ON = lc2_was

print("--- 4. full Tactician.step, log once, switch off, siege, deployment, errors")
st = scene(60, [unit("A1.1", GEN, 0, -80, 100)] + OWN + [unit("E1.1", SWORD, 110, 200), unit("E1.2", SWORD, -60, 500)])
logs = []
t = tactician(logs, st, phase="hold")
t.plan["posture"] = "defend"
grp = []
orig = T.MC.cover_groups


def fake_cover(tac, st_, groups, foes, contact):
    LK.take_out(groups, "A1.2")
    groups.append(dict(esc))


T.MC.cover_groups = fake_cover
t.step(st)
t.step(dict(st, tick=61))
o = {u: g["name"] for g in t.last_groups for u in g["units"]}
check("4a: through Tactician.step (an MS1 escort 160 m away each tick): A1.2 is in Line 1, one LC1 line for two ticks",
      o.get("A1.2") == "Line 1" and sum(1 for l in logs if l.startswith("LC1: A1.2")) == 1, (o, [l for l in logs if "LC1" in l]))
LK.LC1_ON = False
t.step(dict(st, tick=62))
o = {u: g["name"] for g in t.last_groups for u in g["units"]}
check("4b: switch off: the escort keeps A1.2 as before", o.get("A1.2") == "Escort of A1.8", o)
LK.LC1_ON = True
T.MC.cover_groups = orig
base = [line1(["A1.3", "A1.4", "A1.5"]), esc]
t, st, gs, o, logs = run(base, OWN + [unit("E1.1", SWORD, 110, 200)], prep=lambda t, st: setattr(t, "siege_def", lambda: True))
check("4c: siege: groups unchanged", gs == base, gs)
t, st, gs, o, logs = run(base, OWN + [unit("E1.1", SWORD, 110, 200)], prep=lambda t, st: st.update(phase="deploy"))
t2, st2, gs2, o2, logs2 = run(base, OWN + [unit("E1.1", SWORD, 110, 200)], prep=lambda t, st: setattr(t, "hopeless", True))
check("4d: deployment and hopeless: groups unchanged", gs == base and gs2 == base, (gs, gs2))
logs = []
t = tactician(logs, scene(60, []))
bad = scene(60, [dict(unit("A1.2", SWORD, 0, 0), x=None)])
try:
    LK.apply(t, bad, None, [])
    ok = True
except Exception:  # noqa
    ok = False
check("4e: broken input never raises (logged as LC1 error); switch on by default", ok and LK.LC1_ON is True
      and any(l.startswith("LC1 error") for l in logs), logs)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
