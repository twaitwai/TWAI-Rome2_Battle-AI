"""test_twai_fd1.py - FD1 (twai_forestdet.py, design twai_dev/docs/FA_forest_detachment_design.md, phase FA-C): the
hidden forest detachment. A synthetic battle terrain (game grid of 200 x 200 samples of 5 m, a forest block on our left
flank) and the real Tactician.step: the unseen reserve walks through the forest (every simulated executor walk point
in forest once inside), waits hidden, strikes when his line is bound; abort when spotted, when the army needs it;
never an elephant; Claude's forest hint; nothing at night, without ground types or with the switch off.
Spotting ranges injected (tac._fd1_sight), no game packs read. Start: python twai_dev\\tests\\test_twai_fd1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_arbclaim as AC
import twai_arbiter as ARB
import twai_exec as X
import twai_forestdet as FD
import twai_mapfiles as M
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


PRI, HAS, EQ, GEN, ELE = "Rom_Principes", "Rom_Hastati", "Rom_Equites", "Rom_General", \
    "3c_Sas_Indian_War_Elephants"
LEV, HOP = "AOR_10_Greek_Colonist_Levies", "Gre_Hoplites"
OWN = {"A1.1": (GEN, 0, -120, "general"),
       "A1.2": (PRI, -60, 0, "line1"), "A1.3": (PRI, -20, 0, "line1"), "A1.4": (PRI, 20, 0, "line1"),
       "A1.5": (PRI, 60, 0, "line1"), "A1.10": (HAS, -30, -40, "line2"), "A1.11": (HAS, 30, -40, "line2"),
       "A1.6": (PRI, -150, -60, "reserve"), "A1.7": (HAS, -140, -95, "reserve"),
       "A1.8": (EQ, 160, -40, "hammer_right")}
HIS = {"E1.1": (GEN, 0, 720), "E1.2": (LEV, -100, 650), "E1.3": (LEV, -40, 650), "E1.4": (LEV, 20, 650),
       "E1.5": (LEV, 80, 650)}
SIGHT = {g: {"tree": 120.0, "min": 250.0} for g in ("average_scouting", "very_poor_scouting", "good_scouting",
                                                     "excellent_scouting", "elite_scouting", "poor_scouting")}
EFF = {"stat": {"forest": {"stat_speed": 0.7}},
       "move": {"cavalry": {"forest": 0.33, "grass": 1.0}, "inf_melee": {"forest": 0.7}},
       "enum": {0: ["forest"], 1: ["grass"]}, "from": {}, "packs": [], "height": {}}


def forest(x, z):
    return -420 <= x <= -170 and -220 <= z <= 240


NG, CELL = 200, 5.0
hv, wv, gv = [], [], []
for iy in range(NG):
    for ix in range(NG):
        x, z = -500 + CELL * (ix + 0.5), 500 - CELL * (iy + 0.5)
        hv.append(0.0)
        wv.append(-1000.0)
        gv.append(0 if forest(x, z) else 1)
GAME = (M.TileTerrain(M.Grid(NG, NG, hv), M.Grid(NG, NG, wv), M.Grid(NG, NG, gv, 1.0), None, CELL),
        {"x0": -500.0, "z0": 500.0, "rot": 0.0, "cell": CELL, "dh": 0.0})


def unit(uid, typ, x, z, seen):
    d = DB.get(typ) or {}
    kind = "cav" if T.is_cav(DB.role_of({"type": typ})) or typ == GEN else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 180.0 if uid[0] == "E" else 0.0, "men": d.get("men") or 120, "routing": False,
            "moving": False, "visible": seen, "ammo": None, "general": typ == GEN, "width": 30.0, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False, "alt": None,
            "ability": None}


class World:
    """Positions of both sides; own units unseen by default (his army far); members walk like the executor."""

    def __init__(self, own=None, his=None):
        self.own = {k: list(v) for k, v in (own or OWN).items()}
        self.his = {k: list(v) for k, v in (his or HIS).items()}
        self.seen = {}      # own uid -> visible flag (default False)
        self.men = {}

    def state(self, tick):
        us = [unit(k, v[0], v[1], v[2], self.seen.get(k, False)) for k, v in self.own.items()]
        us += [unit(k, v[0], v[1], v[2], True) for k, v in self.his.items()]
        for u in us:
            if u["id"] in self.men:
                u["men"] = self.men[u["id"]]
        return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
                "vehicles": {}, "caps": None, "last_seq": None}

    def walk(self, groups, tick, trail):
        """FD1 move groups: straight to route[0], waypoint passed within WAYPOINT_REACHED (as twai_exec)."""
        for g in groups:
            if not str(g.get("name", "")).startswith("FD1 ") or g.get("task") != "move":
                continue
            uid = g["units"][0]
            v = self.own[uid]
            route = [tuple(w) for w in g.get("waypoints") or []] + [tuple(g["to"])]
            spd = (DB.get(v[0]) or {}).get("speed_run") or 3.0
            sp = spd * (0.7 if forest(v[1], v[2]) else 1.0)
            left = sp
            while left > 0.01:
                while len(route) > 1 and T.dist((v[1], v[2]), route[0]) < X.WAYPOINT_REACHED:
                    route.pop(0)
                t = route[0]
                dd = T.dist((v[1], v[2]), t)
                if dd < 0.01:
                    break
                k = min(1.0, left / dd)
                v[1], v[2] = v[1] + (t[0] - v[1]) * k, v[2] + (t[1] - v[2]) * k
                left -= dd * k
                trail.setdefault(uid, []).append((v[1], v[2]))


def tactician(logs, roles=None, plan=None, text="BATTLE TYPE FIELD BATTLE: you defend, the player attacks."):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = plan or {"intent": "x", "posture": "defend"}
    t.roles = roles or {k: v[3] for k, v in OWN.items()}
    t.phase, t.phase_since = "hold", 0
    t.battle = {"kind": "field", "ai": "defender", "battle_type": "land_normal", "text": text}
    t.gabil.avail, t.gabil.known = {}, True
    t.init_men = {}
    t._tr1_eff = EFF
    t.tr1_game = GAME
    t._fd1_sight = SIGHT
    return t


def fd1(groups):
    return {g["units"][0]: g for g in groups if str(g.get("name", "")).startswith("FD1 ")}


def run(t, w, t0, t1, trail=None, hook=None):
    """Tactician.step from t0 to t1; FD1 groups of every tick (uid -> group) and the members' walk."""
    seen = []
    for tick in range(t0, t1):
        if hook:
            hook(tick, w)
        st = w.state(tick)
        for u in st["units"]:
            t.init_men.setdefault(u["id"], u["men"])
        t.step(st, {})
        g = fd1(t.last_groups)
        seen.append((tick, g))
        w.walk(t.last_groups, tick, trail if trail is not None else {})
    return seen


print("--- 1. switch, arbiter row, unit rules")
check("1a: FD1 on; groups 'FD1 ...' belong to FD1, arbiter class task (TR1 and calm passes leave them alone)",
      FD.FD1_ON is True and ARB.owner_of("FD1 walk A1.6") == ("FD1", "task") and AC.cls_of("FD1")[0] == "task")
t0 = tactician([])
check("1b: can hide in forest by the unit data: Principes and Equites yes; an elephant, the general and a missile "
      "unit never", FD.can_hide(t0, unit("A1.6", PRI, 0, 0, False)) and FD.can_hide(t0, unit("A1.8", EQ, 0, 0, False))
      and not FD.can_hide(t0, unit("A1.12", ELE, 0, 0, False)) and not FD.can_hide(t0, unit("A1.1", GEN, 0, 0, False))
      and not FD.can_hide(t0, unit("A1.13", "Rom_Leves", 0, 0, False)))


class LForest:
    """An L-shaped forest corridor 60 m wide: east along z 0..60, then north along x 340..400."""

    @staticmethod
    def forest(x, z):
        return (0 <= x <= 400 and 0 <= z <= 60) or (340 <= x <= 400 and 0 <= z <= 420)

    @staticmethod
    def passable(x, z):
        return True


gl = FD.Grid(LForest(), {})
okl = FD._path_ok(gl, [], 1.0)
cl = FD.astar(okl, FD._key((24.0, 30.0)), FD._key((370.0, 390.0)))
pl = FD.waypoints(cl, okl) if cl else []
wl = FD.simulate((-30.0, 30.0), pl) if pl else []
inl = [LForest.forest(*q) for q in wl]
check("1c: a long bent forest way (L corridor, 60 m wide): A* path over 600 m, waypoints at most 45 m apart, the "
      "executor walk from the open enters once and never leaves the forest", len(pl) > 10
      and sum(T.dist(a, b) for a, b in zip(pl, pl[1:])) > 600 and all(T.dist(a, b) <= FD.FD1_WP_M + 0.1
                                                                      for a, b in zip(pl, pl[1:]))
      and True in inl and all(inl[inl.index(True):]) and FD.walk_hidden(gl, (-30.0, 30.0), pl), (len(pl), pl[:4]))

print("--- 2. the concealed walk: the unseen reserve walks through the forest to a hidden spot on the left flank")
logs = []
t = tactician(logs)
w = World()
trail = {}
ticks = run(t, w, 1, 140, trail)
start = next((tick for tick, g in ticks if g), None)
first = next((g for tick, g in ticks if g), {})
job = t.__dict__.get("_fd1", {}).get("job") or {}
mem = job.get("members") or {}
check("2a: no start before the reserve is unseen for 6 s (bridge ground truth); then a start log names the members "
      "and TWAI's choice", start is not None and 7 <= start <= 12 and any(
          x.startswith("FD1: ") and "walk hidden through forest" in x and "TWAI's choice" in x for x in logs),
      (start, [x for x in logs if x.startswith("FD1")][:4]))
check("2b: the reserve A1.6 and A1.7 first, then line 2 (rest ratio 2.19 allows 3); line 1, the general and the "
      "riders far right stay", {"A1.6", "A1.7"} <= set(first) and len(first) <= 3
      and all(t.roles[u] in ("reserve", "line2") for u in first), sorted(first))
g6 = first.get("A1.6") or {}
check("2c: walk group: move at a run (in the final groups every tick of the walk), single unit, waypoints at most "
      "45 m apart, the spot deep in forest", g6.get("task") == "move" and g6.get("run") is True
      and all(x["run"] is True for tick, g in ticks for x in g.values() if x["name"].startswith("FD1 walk"))
      and g6.get("waypoints") and forest(*g6["to"])
      and all(T.dist(a, b) <= FD.FD1_WP_M + 0.1 for a, b in zip(g6["waypoints"], g6["waypoints"][1:])), g6)
ex = X.Executor()
st = w.state(start)
ex.set_plan({"intent": "x", "groups": [first["A1.6"], first["A1.7"]]}, World().state(start))
routes = {u: ex.mem[u]["route"] for u in ("A1.6", "A1.7")}
check("2d: the real executor route of each member: every point in forest, every straight leg after the entry too",
      all(forest(*p) for r in routes.values() for p in r)
      and all(forest(*q) for r in routes.values() for a, b in zip(r, r[1:])
              for q in [(a[0] + (b[0] - a[0]) * i / 10.0, a[1] + (b[1] - a[1]) * i / 10.0) for i in range(11)]),
      routes)
ins = {u: [forest(*p) for p in tr] for u, tr in trail.items()}
check("2e: the simulated executor walk: once a member is in forest it never leaves it (concealed path)",
      all(True in f and all(f[f.index(True):]) for f in ins.values()) and set(ins) == set(first),
      {u: (f.index(True) if True in f else None, all(f[f.index(True):]) if True in f else None) for u, f in ins.items()})
spot6 = mem.get("A1.6", {}).get("spot")
check("2f: both reach their spots and wait ('FD1 wait', no run); the spots are beyond his tree range + margin of his "
      "way to our line and within 320 m of our front", job.get("state") == "wait" and spot6 is not None
      and all(g["name"].startswith("FD1 wait") and not g.get("run") for g in ticks[-1][1].values())
      and min(T.dist(spot6, (x, 0.0)) for x in (-60, -20, 20, 60)) <= FD.FD1_STRIKE_M
      and any("FD1: A1.6 waits hidden" in x for x in logs), (job.get("state"), spot6, ticks[-1][1]))
c = AC.claim_of(t, "A1.6", 139)
check("2g: the FD1 groups stay the final owner every tick of walk and wait (task claim held)",
      all(set(g) == set(first) for tick, g in ticks if tick >= start) and c is not None and c["src"] == "FD1",
      ([(tick, sorted(g)) for tick, g in ticks if tick >= start and set(g) != set(first)][:5], c))

print("--- 3. strike when his line is bound")


def advance(tick, w):
    if tick == 140:   # his line has come and fights our line 1
        for k, x in (("E1.2", -60), ("E1.3", -20), ("E1.4", 20), ("E1.5", 60)):
            w.his[k][1], w.his[k][2] = x, 20.0
        w.his["E1.1"][1], w.his["E1.1"][2] = 0.0, 120.0


ticks3 = run(t, w, 140, 160, trail, hook=advance)
strike = [(tick, g) for tick, g in ticks3 if g and all(x["task"] == "attack" for x in g.values())]
check("3a: no strike in the first 8 s of the bind; then both strike one bound unit from the rear at a run",
      strike and strike[0][0] >= 148 and all(x["run"] and x["attack_from"] == "rear" for x in strike[0][1].values())
      and len({x["target"] for x in strike[0][1].values()}) == 1 and strike[0][1]["A1.6"]["target"] in (
          "E1.2", "E1.3", "E1.4", "E1.5"), [(tick, {u: (x["task"], x.get("target")) for u, x in g.items()})
                                           for tick, g in ticks3][:12])
check("3b: log 'FD1: strike on E1.x from the forest: A1.6, A1.7, ... (his line bound ...)'",
      any(x.startswith("FD1: strike on E1.") and "A1.6, A1.7" in x and "his line bound" in x for x in logs),
      [x for x in logs if x.startswith("FD1")][-3:])

print("--- 4. abort when spotted early (the bridge flag after the hide time)")
logs4 = []
t4 = tactician(logs4)
w4 = World()


def spotted(tick, w):
    if tick >= 60:
        w.seen["A1.6"] = True


ticks4 = run(t4, w4, 1, 80, hook=spotted)
check("4a: A1.6 seen in forest after the hide time: no bound line, no good strike: abort, both units released, no "
      "FD1 group after it, log 'FD1: abort (A1.6 spotted ...)'", any(x.startswith("FD1: abort (A1.6 spotted")
                                                                    for x in logs4) and not ticks4[-1][1]
      and t4.__dict__["_fd1"]["job"] is None and AC.claim_of(t4, "A1.6", 79) is None,
      [x for x in logs4 if x.startswith("FD1")][-3:])
check("4b: one detachment per battle: no second start after the abort",
      sum(1 for x in logs4 if "walk hidden through forest" in x) == 1)

print("--- 5. the power ratio turns: the army needs them")
logs5 = []
t5 = tactician(logs5)
w5 = World()


def losses(tick, w):
    if tick >= 40:
        for k in ("A1.2", "A1.3", "A1.4", "A1.5", "A1.10", "A1.11", "A1.8"):
            w.men[k] = 8


run(t5, w5, 1, 45, hook=losses)
check("5a: our line melts: abort 'the army needs them', units back to their roles",
      any(x.startswith("FD1: abort (the army needs them") for x in logs5), [x for x in logs5 if x.startswith("FD1")])

print("--- 6. Claude's hint: role ambush and a forest ambush point; an elephant with role ambush never goes")
roles = {k: v[3] for k, v in OWN.items()}
roles.update({"A1.7": "ambush", "A1.12": "ambush"})
own6 = dict(OWN, **{"A1.12": (ELE, -150, -130, "ambush")})
logs6 = []
t6 = tactician(logs6, roles=roles, plan={"intent": "x", "posture": "defend", "ambush_point": [-250.0, -60.0]})
w6 = World(own=own6)
ticks6 = run(t6, w6, 1, 20)
g6 = next((g for tick, g in ticks6 if g), {})
check("6a: the detachment is Claude's ambush unit A1.7 only (not the reserve A1.6), log names Claude's ambush point",
      set(g6) == {"A1.7"} and any("Claude's ambush point (-250, -60)" in x for x in logs6),
      (sorted(g6), [x for x in logs6 if x.startswith("FD1")][:3]))
check("6b: the elephant is in no FD1 group and logged 'cannot hide in forest'",
      all("A1.12" not in g for tick, g in ticks6) and any("FD1: A1.12 cannot hide in forest" in x for x in logs6),
      [x for x in logs6 if x.startswith("FD1")][:4])
spot = (t6.__dict__["_fd1"]["job"] or {}).get("members", {}).get("A1.7", {}).get("spot")
check("6c: A1.7 waits within 60 m of Claude's point", spot is not None and T.dist(spot, (-250, -60)) <= 60, spot)

print("--- 7. Claude's ambush point in the open: its ambush units stay with the old ambush rule")


def names_of(on, uid, plan, roles):
    FD.FD1_ON = on
    lg = []
    tt = tactician(lg, roles=roles, plan=plan)
    ww = World()
    tk = run(tt, ww, 1, 15)
    FD.FD1_ON = True
    return [next((g["name"] for g in tt.last_groups if uid in g["units"]), None)], tk, lg


roles7 = {k: v[3] for k, v in OWN.items()}
roles7["A1.7"] = "ambush"
plan7 = {"intent": "x", "posture": "defend", "ambush_point": [150.0, -60.0]}
n_on, tk7, lg7 = names_of(True, "A1.7", plan7, roles7)
n_off, _, _ = names_of(False, "A1.7", plan7, roles7)
check("7a: A1.7 keeps the group of the old ambush rule, the same as with FD1 off; FD1 logs that the point is no "
      "forest", n_on == n_off and str(n_on[0]).startswith("Ambush") and all("A1.7" not in g for tick, g in tk7)
      and any("FD1: Claude's ambush point (150, -60) is no forest" in x for x in lg7), (n_on, n_off))

print("--- 8. no start: seen, night, no ground types, switch off")
logs8 = []
t8 = tactician(logs8)
w8 = World()
for k in OWN:
    w8.seen[k] = True
tk8 = run(t8, w8, 1, 20)
check("8a: our units seen by him (bridge): never a start (never seen walking in)", not any(g for tick, g in tk8)
      and not any("walk hidden" in x for x in logs8))
logs8b = []
t8b = tactician(logs8b, text="BATTLE TYPE FIELD BATTLE: you defend, the player attacks. Night battle.")
tk8b = run(t8b, World(), 1, 20)
check("8b: night battle: no detachment, one log line", not any(g for tick, g in tk8b)
      and sum(1 for x in logs8b if x.startswith("FD1: night battle")) == 1)
logs8c = []
t8c = tactician(logs8c)
t8c.tr1_game = None
tk8c = run(t8c, World(), 1, 20)
check("8c: no ground types (live heights only): no detachment, one log line", not any(g for tick, g in tk8c)
      and sum(1 for x in logs8c if x.startswith("FD1: the terrain knows no ground types")) == 1, logs8c[:3])
FD.FD1_ON = False
logs8d = []
t8d = tactician(logs8d)
tk8d = run(t8d, World(), 1, 30)
FD.FD1_ON = True
check("8d: switch off: Tactician.step has no FD1 group, no FD1 log, no FD1 state",
      not any(g for tick, g in tk8d) and not any("FD1" in x for x in logs8d) and "_fd1" not in t8d.__dict__)
logs8e = []
t8e = tactician(logs8e)
w8e = World()
st8e = w8e.state(1)
for u in st8e["units"]:
    u["visible"] = None
t8e.step(st8e, {})
check("8e: no visibility reading of our units (bridge extra fields off): no start, one log line",
      not fd1(t8e.last_groups) and any("FD1: no visibility reading" in x for x in logs8e))

if fails:
    print("RESULT fd1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT fd1: OK (%d checks)" % N[0])
