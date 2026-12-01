"""test_twai_lc3.py - LC3: H2 (twai_front2) and the pairing (Tactician.update_assign) ask LC1's place and effect rule
BEFORE they take a line 1 unit (twai_linekeep.h2_ok, group_ok, pair_ok; follow-up of LC2). Synthetic scenes in metres,
bearing 0 = facing +z, the line faces +z from the anchor (0, 0), types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_lc3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_front2 as F2
import twai_linekeep as LK
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
SWORD, SPEAR, CAV, GEN = "Gal_Shortswordsmen", "Rom_Hastati", "Gal_Medium_Cav", "Rom_General"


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
         "A1.9": "line2"}


def tactician(logs, st, phase="engage", melee=()):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = phase, 0, {"intent": "x", "posture": "attack", "min_reserve": 0}, dict(ROLES)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), (0.0, 0.0)
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    for uid in melee:   # NR1 evidence of real fighting: 4 men lost in the last 10 s
        m = st["by_id"][uid]["men"]
        t.hist[uid] = [(st["tick"] - 10, m + 4), (st["tick"], m)]
    return t


def attack(uid, eid, name=None):
    return {"name": name or "Pair %s" % uid, "units": [uid], "task": "attack", "target": eid, "run": True,
            "on_target_lost": "nearest"}


def line(name, uids, z=-40.0):
    return {"name": name, "units": list(uids), "task": "move", "to": [0, z], "shape": "line", "face": [0, 300]}


def back(logs, what=""):
    return [x for x in logs if x.startswith("LC1:") and "back into the line" in x and what in x]


def names(groups):
    return {u: g["name"] for g in groups for u in g["units"]}


def switched(on, fn):
    """fn() with LK.LC3_ON = on, the switch restored after."""
    old = LK.LC3_ON
    LK.LC3_ON = on
    try:
        return fn()
    finally:
        LK.LC3_ON = old


print("--- 1. pair_ok: a foot pair always, a pair on riders only as LC1 lets it")
U = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", SWORD, -50, 0), unit("A1.5", SPEAR, 100, 0), unit("A1.6", SWORD, 0, -60),
     unit("E1.1", SWORD, -50, 200), unit("E1.3", CAV, 100, 30), unit("E1.4", CAV, 100, 120)]
st = scene(60, U)
t = tactician([], st)
b = st["by_id"]
check("1a: swords of line 1 and foot 200 m ahead: yes (the line's own fight, no place test)",
      LK.pair_ok(t, st, b["A1.2"], b["E1.1"]) is True)
check("1b: spears 30 m from riders: yes (LC1's allowed case); spears 120 m from riders: no",
      LK.pair_ok(t, st, b["A1.5"], b["E1.3"]) is True and LK.pair_ok(t, st, b["A1.5"], b["E1.4"]) is False)
check("1c: swords of line 1 on riders: no; a line 2 unit on far riders: yes (LC1 checks only line 1)",
      LK.pair_ok(t, st, b["A1.2"], b["E1.3"]) is False and LK.pair_ok(t, st, b["A1.6"], b["E1.4"]) is True)
st_m = scene(60, U + [unit("E1.9", CAV, -50, 15)])
t_m = tactician([], st_m)
check("1d: swords in melee with riders: yes (LC1 never touches a unit in melee)",
      LK.pair_ok(t_m, st_m, st_m["by_id"]["A1.2"], st_m["by_id"]["E1.9"]) is True)
try:
    ok = (LK.pair_ok(None, None, None, None) is True and LK.group_ok(None, None, None, None) is True
          and LK.h2_ok(None, None, None) is True)
except Exception as e:  # noqa
    ok = e
check("1e: broken input never raises and says yes (the old pick); switch on by default", ok is True and LK.LC3_ON is True,
      ok)

print("--- 2. the pairing (old update_assign, PR1 not frozen: his foot is farther than 100 m)")
P = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", SWORD, -50, 0), unit("A1.5", SPEAR, 100, 0),
     unit("A1.6", SWORD, 100, 100), unit("E1.1", SWORD, -50, 160), unit("E1.4", CAV, 100, 120)]


def pairing(units, on, extra=()):
    """update_assign for line 1 (A1.2, A1.5 and extra), "Pair" groups as Tactician.step builds them, then LC1."""
    def go():
        logs = []
        st = scene(60, [dict(u) for u in units])
        t = tactician(logs, st)
        line1 = [st["by_id"][x] for x in ("A1.2", "A1.5") + tuple(extra) if x in st["by_id"]]
        a = t.update_assign(st, line1, t.foes(st))
        gs = [attack(u["id"], a[u["id"]]) for u in line1 if a.get(u["id"])]
        gs.append(line("Line 1", [u["id"] for u in line1 if not a.get(u["id"])]))
        gs = [g for g in gs if g["units"]]
        LK.apply(t, st, gs, t.foes(st))
        return a, gs, logs
    return switched(on, go)


a_off, gs_off, logs_off = pairing(P, False)
a_on, gs_on, logs_on = pairing(P, True)
check("2a: off (old behaviour): the spears A1.5 pair with riders 120 m away (they fight A1.6), LC1 sends them back",
      a_off.get("A1.5") == "E1.4" and back(logs_off, "pair"), (a_off, logs_off))
check("2b: on: the spears get no pair on the far riders, LC1 logs no pair correction",
      a_on.get("A1.5") != "E1.4" and not back(logs_on, "pair"), (a_on, logs_on))
check("2c: on: the swords keep their foot pair 160 m ahead (line 1 always fights what is in front of it)",
      a_on.get("A1.2") == "E1.1" and names(gs_on).get("A1.2") == "Pair A1.2", (a_on, names(gs_on)))
NEAR = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", SWORD, -50, 0), unit("A1.5", SPEAR, 100, 0),
        unit("E1.1", SWORD, -50, 160), unit("E1.4", CAV, 100, 32)]
a_n, gs_n, logs_n = pairing(NEAR, True)
check("2d: on: riders 32 m in front of the spears: they pair (LC1's allowed case), LC1 keeps them",
      a_n.get("A1.5") == "E1.4" and names(gs_n).get("A1.5") == "Pair A1.5" and not back(logs_n), (a_n, logs_n))
TOUCH = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", SWORD, -50, 0), unit("A1.5", SPEAR, 100, 0),
         unit("E1.1", SWORD, 100, 160), unit("E1.5", CAV, -50, 20)]
a_t, gs_t, logs_t = pairing(TOUCH, True)
check("2e: on: swords touched by riders keep them as their pair (melee is fixed, LC1 never touches it)",
      a_t.get("A1.2") == "E1.5" and names(gs_t).get("A1.2") == "Pair A1.2", (a_t, names(gs_t)))
a_s, gs_s, logs_s = pairing([dict(u, x=-50.0, z=32.0) if u["id"] == "E1.5" else u for u in TOUCH], True)
check("2f: on: riders 32 m in front of swords (not yet in contact): no pair on them, no LC1 correction",
      a_s.get("A1.2") != "E1.5" and not back(logs_s, "pair"), (a_s, logs_s))

print("--- 3. H2: side walks, the slot beside the holder and unfaced fills ask LC1's rule first")
H = [unit("A1.1", GEN, 0, -200, 100), unit("A1.2", SWORD, -60, -150), unit("A1.3", SWORD, 0, 8), unit("A1.4", SWORD, 45, 0),
     unit("A1.5", SWORD, -55, -100), unit("A1.6", SWORD, -55, -105), unit("E1.2", SWORD, 0, 30),
     unit("E1.4", SWORD, -55, 40)]


def h2(on, prep=None, ticks=(60,)):
    """F2.apply on the role groups (the pairs on E1.2, Line 1 and Line 2 idle), then LC1. Returns (groups, logs, t)."""
    def go():
        logs, t, gs = [], None, []
        for k, tick in enumerate(ticks):
            st = scene(tick, [dict(u) for u in H])
            if t is None:
                t = tactician(logs, st, melee=("A1.3",))
            else:
                t.tick = tick
                tactician_hurt(t, st)
            if prep and k == len(ticks) - 1:
                prep(t)
            gs = [attack("A1.3", "E1.2"), attack("A1.2", "E1.2"), attack("A1.4", "E1.2"),
                  line("Line 1", ["A1.5"], -100), line("Line 2", ["A1.6"], -105)]
            F2.apply(t, st, gs, t.foes(st))
            LK.apply(t, st, gs, t.foes(st))
        return gs, logs, t
    return switched(on, go)


def tactician_hurt(t, st):
    m = st["by_id"]["A1.3"]["men"]
    t.hist["A1.3"] = [(st["tick"] - 10, m + 4), (st["tick"], m)]


gs_off, logs_off, t_off = h2(False)
gs_on, logs_on, t_on = h2(True)
n_off, n_on = names(gs_off), names(gs_on)
check("3a: off (old behaviour): H2 sends the far A1.2 (190 m) to a side or beside job, LC1 sends it back",
      bool(back(logs_off, "A1.2 back")), (n_off, [x for x in logs_off if "A1.2" in x]))
check("3b: on: A1.2 keeps its pair on E1.2, no H2 job, no LC1 correction for it",
      n_on.get("A1.2") == "Pair A1.2" and "A1.2" not in t_on._h2["job"] and not back(logs_on, "A1.2"),
      (n_on, t_on._h2["job"], back(logs_on)))
check("3c: on: the near A1.4 (30 m from E1.2's left side point) still walks round to it ('H2 A1.4')",
      n_on.get("A1.4") == "H2 A1.4" and (t_on._h2["job"].get("A1.4") or {}).get("side") == "left",
      (n_on, t_on._h2["job"]))
check("3d: off: the unfaced E1.4 gets the nearest idle line foot, line 1 A1.5 (140 m), LC1 sends it back",
      bool(back(logs_off, "A1.5 back into the line (H2 on E1.4")), (n_off, back(logs_off)))
check("3e: on: the fill is not empty, line 2 A1.6 takes E1.4; line 1 A1.5 stays in its line",
      n_on.get("A1.6") == "H2 A1.6" and n_on.get("A1.5") == "Line 1", n_on)
check("3f: on: LC1 logged no H2 correction at all", not back(logs_on, "(H2"), back(logs_on))


def old_job(t):
    """A side job for A1.2 left from an earlier tick (as H2 without LC3 made it)."""
    t._h2["job"]["A1.2"] = {"kind": "side", "t": "E1.2", "side": "right", "src": "E1.2", "t0": 59}


gs_j, logs_j, t_j = h2(True, old_job, ticks=(59, 60))
check("3g: on: an old side job of the far A1.2 is dropped, A1.2 is back on its pair at once",
      names(gs_j).get("A1.2") == "Pair A1.2" and "A1.2" not in t_j._h2["job"] and not back(logs_j, "A1.2"),
      (names(gs_j), t_j._h2["job"]))
st_h = scene(60, [dict(u) for u in H])
t_h = tactician([], st_h, melee=("A1.3",))
c = F2._Ctx(t_h, st_h, [attack("A1.3", "E1.2")], t_h.foes(st_h))
by = st_h["by_id"]
res = [LK.h2_ok(c, by["A1.4"], by["E1.2"], "left"), LK.h2_ok(c, by["A1.4"], by["E1.2"], "rear"),
       LK.h2_ok(c, by["A1.2"], by["E1.2"], "right"), LK.h2_ok(c, by["A1.2"], by["E1.2"]),
       LK.h2_ok(c, by["A1.3"], by["E1.2"], "front"), LK.h2_ok(c, by["A1.6"], by["E1.2"])]
check("3h: h2_ok: A1.4 left and rear (via its near flank, 30 m) yes; A1.2 190 m away no; A1.3 in melee and line 2 yes",
      res == [True, True, False, False, True, True], res)

print("--- 4. switch off: the old pickers, on: LC1 lines by kind")
check("4a: off: H2 and the pairing pick as before LC3 (LC1 corrects them after the fact); on: none of these",
      len(back(logs_off, "(H2")) == 2 and not back(logs_on) and not back(logs_j) and not back(logs_n),
      (back(logs_off), back(logs_on)))

print("\n%d checks, %d FAIL" % (N[0], len(fails)))
for f in fails:
    print("  FAIL:", f)
raise SystemExit(len(fails))
