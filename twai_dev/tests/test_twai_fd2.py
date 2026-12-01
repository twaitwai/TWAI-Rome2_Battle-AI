"""test_twai_fd2.py - FD2 (twai_forestdeploy.py): the forest detachment deploys hidden in forest during the deployment.
The synthetic battle terrain of test_twai_fd1 (forest block on our left flank), bridge phase=deploy with the call
teleport: the teleport orders (onto hidden forest cells inside our guessed deployment zone, facing his army, never an
elephant), the landing check, a new plan when he redeploys, FD1 taking over in its "wait" phase at the start (real
Tactician.step) and striking from there; nothing without forest in the zone, without the cap, at night, with the switch
off. Spotting ranges injected (tac._fd1_sight), no game packs read. Start: python twai_dev\\tests\\test_twai_fd2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect

import twai_forestdeploy as F2
import twai_forestdet as FD
import twai_general2 as G2
import twai_tactics as T
import os

import twai_exec as X
import twai_mapfiles as M

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- the frame of test_twai_fd1 (same terrain, armies)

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


def tactician(logs, roles=None, plan=None, text="BATTLE TYPE FIELD BATTLE: you defend, the player attacks."):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = plan or {"intent": "x", "posture": "defend"}
    t.roles = dict(roles) if roles is not None else {k: v[3] for k, v in OWN.items()}
    t.phase, t.phase_since = "hold", 0
    t.battle = {"kind": "field", "ai": "defender", "battle_type": "land_normal", "text": text}
    t.gabil.avail, t.gabil.known = {}, True
    t.init_men = {}
    t._tr1_eff = EFF
    t.tr1_game = GAME
    t._fd1_sight = SIGHT
    return t


def dstate(w, tick, caps=("teleport",)):
    st = w.state(tick)
    st["phase"], st["caps"] = "deploy", set(caps) if caps is not None else None
    for u in st["units"]:
        u["visible"] = True   # in the deployment everything is seen
    return st


def tele(lines):
    """uid -> (x, z, angle, width) of the teleport order lines."""
    out = {}
    for s in lines:
        p = s[2:].split(",")
        if len(p) >= 5 and p[1] == "teleport":
            out[p[0]] = (float(p[2]), float(p[3]), float(p[4]), float(p[5]) if len(p) > 5 else None)
    return out


def deploy(t, w, t0, t1, land=True, hook=None, caps=("teleport",)):
    """FD2.deploy every deployment tick; the bridge puts a teleported unit there one tick later (land)."""
    sent, todo = [], {}
    for tick in range(t0, t1):
        if hook:
            hook(tick, w)
        for uid, p in list(todo.items()):
            w.own[uid][1], w.own[uid][2] = p
        todo = {}
        lines = F2.deploy(t, dstate(w, tick, caps))
        sent.append((tick, lines))
        if land:
            todo = {uid: (v[0], v[1]) for uid, v in tele(lines).items()}
    return sent


def all_tele(sent):
    out = {}
    for tick, lines in sent:
        for uid, v in tele(lines).items():
            out.setdefault(uid, []).append((tick, v))
    return out


print("--- 1. switch, hooks")
check("1a: FD2 on; the hooks: Commander.deploy adds FD2.deploy after the siege deployer, FD1 groups asks FD2.handover",
      F2.FD2_ON is True and "FD2.deploy(self.tac, st)" in inspect.getsource(G2.Commander.deploy)
      and "F2.handover(tac, st, foes, used, now)" in inspect.getsource(FD.groups))

print("--- 2. the deployment: teleport orders onto hidden forest cells")
logs = []
t = tactician(logs)
w = World()
sent = deploy(t, w, 1, 30)
tl = all_tele(sent)
first = {uid: v[0][1] for uid, v in tl.items()}
m = t.__dict__.get("_fd2") or {}
check("2a: teleport orders at the first deployment tick, FD1's choice: the reserve first (A1.6, A1.7), then line 2, at "
      "most 3 units; line 1, the general and the riders of the far right wing (330 m from the forest, over FD1's 200 m "
      "reach) stay", sent[0][1] and {"A1.6", "A1.7"} <= set(first) and len(first) <= 3 and "A1.8" not in first
      and all(OWN[u][3] in ("reserve", "line2") for u in first), (sent[0], sorted(first)))
check("2b: the order format o=ID,teleport,x,z,angle,width (Z26a, twai_deploy.teleport_line)",
      all(s.startswith("o=A1.") and ",teleport," in s and len(s.split(",")) == 6 for s in sent[0][1]), sent[0][1])
spots = [(v[0], v[1]) for v in first.values()]
wys = FD.ways(t, [u for u in w.state(1)["units"] if u["side"] == "E"], [(x, 0.0) for x in (-60, -20, 20, 60)])
check("2c: every cell deep in forest (2 cells round it), hidden from his ways to our line (tree range + margin), within "
      "320 m of our front, members at least 40 m apart",
      all(forest(x, z) and forest(x - 16, z) and forest(x + 16, z) and forest(x, z - 16) and forest(x, z + 16)
          and FD.safe((x, z), wys, 1.0) and min(T.dist((x, z), (f, 0.0)) for f in (-60, -20, 20, 60)) <= 320
          for x, z in spots)
      and all(T.dist(a, b) >= FD.FD1_SPACING_M - 0.1 for i, a in enumerate(spots) for b in spots[i + 1:]), first)
fwd, lat = F2._axes(t, w.state(1), m, [u for u in w.state(1)["units"] if u["side"] == "E"])
inz = F2.zone(t, w.state(1), m, fwd, lat)
check("2d: inside the guessed deployment zone (our army's box + 150 m side and back, nothing in front of our "
      "foremost unit); the zone holds our army and not his", all(inz(p) for p in spots)
      and all(inz((v[1], v[2])) for v in OWN.values()) and not any(inz((v[1], v[2])) for v in HIS.values())
      and not inz((-250.0, 150.0)), spots)
hc = (sum(v[1] for v in HIS.values()) / len(HIS), sum(v[2] for v in HIS.values()) / len(HIS))
check("2e: facing his army (bearing to his centre), at most 32 m wide (the men stay inside the forest ring)",
      all(abs((v[2] - T.bearing_to((v[0], v[1]), hc) + 180) % 360 - 180) <= 1.0 and v[3] <= F2.FD2_WIDTH_M
          for v in first.values()), first)
check("2f: logs 'FD2: ... deploy hidden in forest ... (TWAI's choice)' and 'landed hidden in forest'; one teleport "
      "per member (landed, no second order)", any(x.startswith("FD2: ") and "deploy hidden in forest" in x
                                                   and "TWAI's choice" in x for x in logs)
      and sum("landed hidden in forest" in x for x in logs) == len(first)
      and all(len(v) == 1 for v in tl.values()), ([x for x in logs if "FD2" in x], {u: len(v) for u, v in tl.items()}))
check("2g: no FD1 state in the deployment, the tactician's roles untouched", "_fd1" not in t.__dict__
      and t.roles == {k: v[3] for k, v in OWN.items()})

print("--- 3. the start: FD1 takes over in its wait phase")


def lag(tick, w):
    for u in first:   # the bridge's cached visible flag reads True for the first 5 battle ticks
        w.seen[u] = tick < 35


ticks = run(t, w, 30, 60, hook=lag)
job = (t.__dict__.get("_fd1") or {}).get("job") or {}
g0 = ticks[0][1]
check("3a: first battle tick: FD1 job in state 'wait' with the teleported members, one FD1 job of the battle",
      job.get("state") == "wait" and set(job.get("members") or {}) == set(first)
      and t.__dict__["_fd1"]["jobs"] == 1, (job.get("state"), sorted(job.get("members") or {})))
check("3b: groups 'FD1 wait <uid>' from the first tick, no walk, no run, every tick; logs 'FD2: ... FD1 takes over' and "
      "'FD1: A1.6 waits hidden'", set(g0) == set(first) and all(
          x["name"].startswith("FD1 wait") and not x.get("run") for tick, g in ticks for x in g.values())
      and all(set(g) == set(first) for tick, g in ticks)
      and any("FD1 takes over" in x for x in logs) and any("FD1: A1.6 waits hidden" in x for x in logs),
      ([x for x in logs if x.startswith("FD")][-4:], g0))
check("3c: the members stay on their forest cells while waiting; the visible flag True for the first 5 battle ticks "
      "(bridge cache) is no spotting (FD1_HIDE_S grace from the handover): no abort",
      all(T.dist((w.own[u][1], w.own[u][2]), first[u][:2]) <= FD.FD1_AT_SPOT_M for u in first)
      and job.get("state") == "wait" and not any("spotted" in x or "back to the army" in x for x in logs))


def advance(tick, w):
    if tick == 60:   # his line has come and fights our line 1
        for k, x in (("E1.2", -60), ("E1.3", -20), ("E1.4", 20), ("E1.5", 60)):
            w.his[k][1], w.his[k][2] = x, 20.0
        w.his["E1.1"][1], w.his["E1.1"][2] = 0.0, 120.0


ticks3 = run(t, w, 60, 80, hook=advance)
strike = [(tick, g) for tick, g in ticks3 if g and all(x["task"] == "attack" for x in g.values())]
check("3d: his line bound 8 s: the deployed detachment strikes from the forest (FD1 strike, rear, at a run)",
      strike and strike[0][0] >= 68 and all(x["run"] and x["attack_from"] == "rear" for x in strike[0][1].values())
      and any(x.startswith("FD1: strike on E1.") for x in logs), [(tk, sorted(g)) for tk, g in ticks3][:12])

print("--- 4. landing check, a new plan when he redeploys")
logs4 = []
t4 = tactician(logs4)
w4 = World()
s4 = all_tele(deploy(t4, w4, 1, 30, land=False))
check("4a: not landed: sent once more after 8 ticks, then dropped with a log; no teleport landed at all: no new "
      "plan in this battle", s4 and all(len(v) == 2 and v[1][0] - v[0][0] >= F2.FD2_CHECK_T for v in s4.values())
      and any("did not land at its forest cell" in x for x in logs4) and t4.__dict__["_fd2"]["team"] is None
      and any("no teleport landed" in x for x in logs4),
      ({u: [tk for tk, _ in v] for u, v in s4.items()}, [x for x in logs4 if "FD2" in x][-3:]))
logs5 = []
t5 = tactician(logs5)
w5 = World()


def redeploy(tick, w):
    if tick == 12:   # he deploys his army right beside the forest (a test of the mechanics, not a real zone)
        for k, (x, z) in (("E1.2", (-330, -60)), ("E1.3", (-280, -60)), ("E1.4", (-230, -60)), ("E1.5", (-180, -60))):
            w.his[k][1], w.his[k][2] = x, z


s5 = deploy(t5, w5, 1, 30, hook=redeploy)
later = [lines for tick, lines in s5 if tick >= 12 and lines]
back = [s for lines in later for s in lines if s.split(",")[0][2:] in ("A1.6", "A1.7")]
check("4b: he redeploys near the forest: plan again; the cells are no longer hidden, so the members are teleported "
      "back to their deployment places", later and any("back to its deployment place" in x for x in logs5)
      and any(abs(float(s.split(",")[2]) - OWN["A1.6"][1]) < 0.5 and abs(float(s.split(",")[3]) - OWN["A1.6"][2]) < 0.5
              for s in back if s.startswith("o=A1.6,")), ([x for x in logs5 if "FD2" in x][-4:], later[:2]))

print("--- 5. never without forest in the zone, never an elephant, Claude's hint, level easy")
logs6 = []
t6 = tactician(logs6)
t6._fd2_zone = [(-150, -200), (200, -200), (200, 60), (-150, 60)]   # a zone without forest
s6 = deploy(t6, World(), 1, 12)
check("5a: no forest inside the deployment zone: no teleport, one log 'FD2: no forest deployment: no hidden forest "
      "cell in our deployment zone'", not any(lines for tick, lines in s6)
      and sum("FD2: no forest deployment: no hidden forest cell in our deployment zone" in x for x in logs6) == 1,
      [x for x in logs6 if "FD2" in x])
own7 = dict(OWN)
own7["A1.6"], own7["A1.7"] = (ELE, -150, -60, "reserve"), (ELE, -140, -95, "reserve")
own7.pop("A1.10"), own7.pop("A1.11")
logs7 = []
t7 = tactician(logs7, roles={k: v[3] for k, v in own7.items()})
s7 = all_tele(deploy(t7, World(own=own7), 1, 12))
check("5b: elephants never (FD1 rule): the elephant reserve is not teleported", "A1.6" not in s7 and "A1.7" not in s7,
      sorted(s7))
plan8 = {"intent": "x", "posture": "defend", "ambush_point": [-260.0, -30.0]}
roles8 = {k: v[3] for k, v in OWN.items()}
roles8["A1.10"] = "ambush"
logs8 = []
t8 = tactician(logs8, roles=roles8, plan=plan8)
s8 = all_tele(deploy(t8, World(), 1, 6))
check("5c: Claude's hint (ambush role A1.10, ambush point in forest): only A1.10, within 60 m of the point, log "
      "names Claude's ambush point", set(s8) == {"A1.10"} and T.dist(s8["A1.10"][0][1][:2], (-260.0, -30.0)) <= 60
      and any("Claude's ambush point" in x for x in logs8), (sorted(s8), [x for x in logs8 if "FD2" in x]))
logs9 = []
t9 = tactician(logs9, roles={})
s9 = all_tele(deploy(t9, World(), 1, 6))
check("5d: level easy (no roles yet): the default plan's roles choose the members; tac.roles stays empty",
      s9 and t9.roles == {} and all(OWN[u][0] != "Rom_General" for u in s9), (sorted(s9), t9.roles))

print("--- 6. nothing without the cap, before every enemy is seen, at night, outside the deployment, switch off")
logs10 = []
t10 = tactician(logs10)
s10 = deploy(t10, World(), 1, 12, caps=())
check("6a: bridge without the call teleport: no order, one log", not any(lines for tick, lines in s10)
      and sum("FD2: bridge call teleport off" in x for x in logs10) == 1, [x for x in logs10 if "FD2" in x])
t11 = tactician([])
w11 = World()
st11 = dstate(w11, 1)
st11["by_id"]["E1.2"]["visible"] = False
st11b = w11.state(2)   # battle phase
check("6b: an enemy unit not visible yet: wait (no order); a battle state: no order",
      F2.deploy(t11, st11) == [] and F2.deploy(t11, st11b) == [] and (t11.__dict__["_fd2"]["team"] is None))
logs12 = []
t12 = tactician(logs12, text="Night battle. BATTLE TYPE FIELD BATTLE")
s12 = deploy(t12, World(), 1, 8)
check("6c: night battle: no order, one log", not any(lines for tick, lines in s12)
      and any("FD2: night battle" in x for x in logs12))
F2.FD2_ON = False
logs13 = []
t13 = tactician(logs13)
w13 = World()
s13 = deploy(t13, w13, 1, 12)
tk13 = run(t13, w13, 12, 20)
F2.FD2_ON = True
check("6d: switch off: no teleport, no FD2 log, no FD2 state; FD1 at the start plans as before (no handover)",
      not any(lines for tick, lines in s13) and not any("FD2" in x for x in logs13) and "_fd2" not in t13.__dict__
      and not any("FD1 wait" in x["name"] for tick, g in tk13 for x in g.values()), [x for x in logs13 if "FD" in x])

if fails:
    print("RESULT fd2: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT fd2: OK (%d checks)" % N[0])
