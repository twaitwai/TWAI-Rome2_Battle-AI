"""RT (owner 11.11. 19:59, session 20261111_193814): routes through the street net knot by knot (twai_route).
1. Cause: the old "go round" order (move to the enemy with engage_within_m) is an attack order in the executor.
2. Knots of a way; the Walker orders one short stretch at a time, the next one shortly before the unit arrives.
3. Whole chain tactician - executor with units that walk: the way round is walked, the planned enemy is hit from behind.
4. Enemies in the way are fought, others not. An order that does not work: again, next knot, given up.
5. Left over units take another front. 6. Claude: attack_from rear, via, text, schema. 7. Switch off.
8. RT fix 09.12.: defenders in a village or walled city walk the street net (lead), E503R measures the knot.
Needs the maps (TWAI_GAME with twai_karten) and twai_units.json. Run: PYTHONPATH=. python3 test_twai_rt.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
sys.path.insert(0, HERE)
FAILS = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   -> %s" % (info,)))
    if not ok:
        FAILS.append(name)


import twai_exec as X     # noqa: E402
import twai_paths as P    # noqa: E402
import twai_route as RT   # noqa: E402
import twai_siege as SG   # noqa: E402
import twai_stadt as S    # noqa: E402
import twai_streets as STR  # noqa: E402
import twai_tactics as T  # noqa: E402

GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json")) if os.path.exists(p)), None)
if not UNITS or not os.path.isdir(KARTEN):
    print("SKIP  (no twai_units.json or no twai_karten)")
    sys.exit(0)
DB = T.UnitDB(UNITS)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
GROUND = 2.4
HEAVY, FAST, PIKE = "Rom_Triarii", "Rom_Plebs", "Gre_Hoplites"
T.STARTPLAN_ON_SAVE = T.STARTPLAN_ON


def un(uid, typ, x, z, men=150, width=20.0, alt=GROUND, kind="inf", routing=False):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": routing, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": width, "idle": False, "alt": alt, "bearing": 0.0, "general": uid == "A1.1"}


def mkst(units, tick, buildings=None):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": buildings or {},
          "vehicles": {}, "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def grp(groups, uid):
    return next((g for g in (groups or []) if uid in (g.get("units") or [])), None)


city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
WG = {g["name"]: g for g in city.gates}["West gate"]
BROKEN = {WG["k"]: {"health": 0.0, "owner": 1.0}}
BLOCK = [(-35, 75), (-30, 68), (-27, 80)]            # the pike block on the street West gate -> area 19
N19, N20 = city.nodes[19]["c"], city.nodes[20]["c"]


def attacker(units, phase="city", spread=True):
    SG.ATT_SPREAD = spread
    log = []
    ta = T.Tactician(DB, log=log.append)
    ta.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
    ta.city, ta.city_ok, ta.place_fn = city, True, city.place_of
    ta.step(mkst(units, 1, BROKEN), {})
    sa = ta.siege_attack
    sa.phase, sa.phase_t = phase, 0
    return ta, sa, log


def run(ta, sa, units, tick):
    st = mkst(units, tick, BROKEN)
    return sa.step(st, [u for u in st["units"] if u["side"] == "E"], set())


def walk(ta, sa, units, t0, t1, speed=4.0, frozen=(), full=False, hook=None):
    """The chain as in the game: SiegeAttack (or the whole tactician with full=True) -> executor -> the units walk
    `speed` m per tick towards their order. Returns {uid: [(tick, order, x, z)]}."""
    ex, hist = X.Executor(), {}
    for tick in range(t0, t1):
        st = mkst(units, tick, BROKEN)
        if full:
            plan, _ab = ta.step(st, {})
            groups = (plan or {}).get("groups") if plan else None
            if groups is None:
                groups = ex.groups
            else:
                ex.set_plan(plan, st)
        else:
            groups = sa.step(st, [u for u in st["units"] if u["side"] == "E"], set())
            ex.set_plan({"intent": "t", "groups": groups}, st)
        orders = ex.step(st)
        for u in units:
            o = orders.get(u["id"])
            if u["side"] != "A" or not o:
                continue
            hist.setdefault(u["id"], []).append((tick, o, u["x"], u["z"]))
            if u["id"] in frozen or o[0] not in ("move", "attack"):
                continue
            tg = (o[1], o[2]) if o[0] == "move" else (st["by_id"][o[1]]["x"], st["by_id"][o[1]]["z"])
            d = math.hypot(tg[0] - u["x"], tg[1] - u["z"])
            if d > 0.5 and not (o[0] == "attack" and d < 18):
                s = min(speed, d)
                u["x"] += (tg[0] - u["x"]) / d * s
                u["z"] += (tg[1] - u["z"]) / d * s
        if hook:
            hook(tick, units)
    return hist


GEN = [un("A1.1", "Rom_General", -423, 338, 48, kind="cav")]
pikes = [un("E1.%d" % (i + 1), PIKE, x, z) for i, (x, z) in enumerate(BLOCK)]
FOOT = [un("A1.2", HEAVY, -50, 78), un("A1.3", HEAVY, -58, 84), un("A1.4", HEAVY, -70, 88), un("A1.5", HEAVY, -76, 82),
        un("A1.6", HEAVY, -80, 92), un("A1.7", FAST, -84, 96), un("A1.8", FAST, -90, 90), un("A1.9", FAST, -82, 86)]

# ---------------------------------------------------------------- 1. the cause
print("--- 1. cause in session 20261111_193814 (A1.7 at 19:44:23: task 'goes round', doing 'defends slot against E1.9')")
st = mkst(GEN + FOOT + pikes, 5, BROKEN)
old = {"name": "Round A1.7", "units": ["A1.7"], "task": "move", "to": [-35, 75], "shape": "free",
       "positions": [{"unit": "A1.7", "x": -35, "z": 75}], "waypoints": [[-40, 127], [111, 174]], "run": True,
       "engage_within_m": 30}
ex = X.Executor()
ex.set_plan({"intent": "t", "groups": [old]}, st)
o = ex.step(st)["A1.7"]
check("the old order (move to the enemy's place, waypoints, engage 30 m) is a plain attack order in the executor (%s)" % (o[:2],),
      o[0] == "attack" and o[1] == "E1.1", o)
ta, sa, L = attacker(GEN + FOOT + pikes)
g1 = run(ta, sa, GEN + FOOT + pikes, 100)
rnd = sorted(g["units"][0] for g in g1 if g["name"].startswith("Round "))
gr = grp(g1, rnd[0]) if rnd else {}
ex = X.Executor()
st = mkst(GEN + FOOT + pikes, 100, BROKEN)
ex.set_plan({"intent": "t", "groups": g1}, st)
o = ex.step(st).get(rnd[0] if rnd else "")
check("the new order of a unit going round is a march to ONE street knot, point only, no engage reflex (%s)" % (o and o[:3],),
      len(rnd) == 2 and gr["task"] == "move" and not gr.get("waypoints") and not gr.get("engage_within_m")
      and gr.get("free_form") and o and o[0] == "move" and o[4] is None, (gr, o))

# ---------------------------------------------------------------- 2. knots
print("--- 2. knots: short stretches along the streets")
K = sa.spread.walker.left(rnd[0]) if rnd else []
gaps = [math.hypot(K[i + 1][0] - K[i][0], K[i + 1][1] - K[i][1]) for i in range(len(K) - 1)]
check("the way round has %d knots, %d to %d m apart (short stretches)" % (len(K), min(gaps or [0]), max(gaps or [0])),
      len(K) >= 8 and min(gaps) >= RT.RT_KNOT_MIN_M - 0.1 and max(gaps) <= 100, gaps)
check("it starts north along the street to the North gate and ends in the area behind the block (%s ... %s)" % (
    K and tuple(round(v) for v in K[0]), K and tuple(round(v) for v in K[-1])),
      K and K[0][1] > 110 and math.hypot(K[-1][0] - N19[0], K[-1][1] - N19[1]) < 1, K)
check("no knot lies on the street the block stands on, every knot is a walkable place",
      K and all(STR.locate(city, q) != STR.locate(city, BLOCK[0]) for q in K)
      and all(bool(city.free[city._cell(*S.to_map(*q))[1], city._cell(*S.to_map(*q))[0]]) for q in K), K)
check("the unit remembers its target and its knots (plan and walker record)",
      rnd and sa.spread.walker.rec[rnd[0]]["eid"] in ("E1.1", "E1.2", "E1.3") and sa.spread.plan[rnd[0]]["knots"] == K)
u0 = next(u for u in FOOT if u["id"] == rnd[0])
a = RT.Walker.arrive_m(sa.spread.speed(ta, u0))
far_ = [dict(u, x=K[0][0] - a - 6, z=K[0][1]) if u["id"] == rnd[0] else u for u in FOOT]
near_ = [dict(u, x=K[0][0] - a + 2, z=K[0][1]) if u["id"] == rnd[0] else u for u in FOOT]
ga, gb = grp(run(ta, sa, GEN + far_ + pikes, 101), rnd[0]), grp(run(ta, sa, GEN + near_ + pikes, 102), rnd[0])
check("%d m before the knot the order still names it, %d m before it the next knot is ordered (shortly before arriving)" % (
    a + 6, a - 2), ga["to"] == list(K[0]) and gb["to"] == list(K[1]) and a > X.SLOT_REACHED, (ga["to"], gb["to"]))

# ---------------------------------------------------------------- 3. the whole chain
print("--- 3. chain SiegeAttack - executor - walking units")
ta, sa, L = attacker(GEN + FOOT + pikes)
units = [dict(u) for u in GEN + FOOT + pikes]
H = walk(ta, sa, units, 100, 330)
r0 = sorted(uid for uid in H if any(o[0] == "move" and STR.dist((o[1], o[2]), K[0]) < 1 for _t, o, _x, _z in H[uid]))
h = H[r0[0]] if r0 else []
first_att = next((i for i, (_t, o, _x, _z) in enumerate(h) if o[0] == "attack"), None)
seen = []
for _t, o, _x, _z in h[:first_att]:
    p = (round(o[1]), round(o[2]))
    if o[0] == "move" and (not seen or seen[-1] != p):
        seen.append(p)
check("%s got %d march orders in a row, one per knot, in the order of the way" % (r0 and r0[0], len(seen)),
      len(r0) == 2 and seen == [(round(q[0]), round(q[1])) for q in K], (seen, K))
check("no attack order before the last knot (%s orders), then the attack on the planned enemy" % first_att,
      first_att is not None and h[first_att][1][1] in ("E1.1", "E1.2", "E1.3")
      and all(o[0] == "move" for _t, o, _x, _z in h[:first_att]), h[first_att] if first_att else None)
xa, za = h[first_att][2], h[first_att][3]
check("it attacks from the far side: at the attack order it stands at (%.0f, %.0f), in the area behind the block" % (xa, za),
      math.hypot(xa - N19[0], za - N19[1]) < 40 and math.hypot(xa - N20[0], za - N20[1]) > 100, (xa, za))
way = sum(math.hypot(h[i + 1][2] - h[i][2], h[i + 1][3] - h[i][3]) for i in range(first_att))
check("it walked the long way (%.0f m; straight it was %.0f m)" % (way, math.hypot(-35 + 84, 75 - 96)), 350 <= way <= 520, way)
check("the two heavy units in front attacked at once with the old orders",
      all(H[i][0][1][0] == "attack" for i in ("A1.2", "A1.3")), (H["A1.2"][0], H["A1.3"][0]))
check("log: at the end of its way, attacks as planned", any("at the end of its way, attacks" in s for s in L), L[-5:])

# ---------------------------------------------------------------- 4. enemies in the way, orders that do not work
print("--- 4. enemies in the way; an order that does not work")
ta, sa, L = attacker(GEN + FOOT + pikes)
g1 = run(ta, sa, GEN + FOOT + pikes, 100)
rnd = sorted(g["units"][0] for g in g1 if g["name"].startswith("Round "))
K = sa.spread.walker.left(rnd[0])
inway = un("E1.8", FAST, K[2][0], K[2][1], 60)                      # stands on the third knot
aside = un("E1.9", FAST, 250, -150, 60)                             # somewhere else in town
at1 = [dict(u, x=K[1][0] + 8, z=K[1][1] + 8) if u["id"] == rnd[0] else u for u in FOOT]
g2 = grp(run(ta, sa, GEN + at1 + pikes + [inway, aside], 110), rnd[0])
check("an enemy on the next knot stands in the way: it is attacked (%s)" % (g2 and (g2["task"], g2.get("target")),),
      g2 and g2["task"] == "attack" and g2["target"] == "E1.8" and "stands in its way" in ta.notes.get(rnd[0], ""), g2)
g3 = grp(run(ta, sa, GEN + at1 + pikes + [dict(inway, routing=True), aside], 111), rnd[0])
check("it routs: the unit walks on to the next knot, the enemy elsewhere in town is left alone (%s)" % (g3 and g3["task"],),
      g3 and g3["task"] == "move" and g3["to"] == list(K[2]), g3)
off = un("E1.8", FAST, K[1][0] + 70, K[1][1] + 60, 60)
g4 = grp(run(ta, sa, GEN + at1 + pikes + [off], 112), rnd[0])
check("an enemy 90 m beside the way is not attacked", g4 and g4["task"] == "move", g4)
ta, sa, L = attacker(GEN + FOOT + pikes)
units = [dict(u) for u in GEN + FOOT + pikes]
run(ta, sa, units, 100)
stuck_uid = sorted(sa.spread.walker.rec)[0]
walk(ta, sa, units, 101, 101 + RT.RT_STUCK_S * RT.RT_STUCK_MAX + 6, frozen={stuck_uid})
check("a unit that does not move: the order again, then the next knot, then the route is given up",
      any("the order is sent again" in s for s in L) and any("the next knot is ordered" in s for s in L)
      and any("route given up" in s for s in L) and stuck_uid not in sa.spread.walker.rec
      and stuck_uid not in sa.spread.plan and sa.spread.block.get(stuck_uid, 0) > 101, [s for s in L if "street net" in s][-4:])
g5 = grp(run(ta, sa, units, 160), stuck_uid)
check("... it then has the old direct orders again (%s)" % (g5 and g5["name"]),
      g5 and not g5["name"].startswith("Round") and g5["task"] == "attack", g5)

# ---------------------------------------------------------------- 5. another front
print("--- 5. left over units take another front")
second = [un("E1.5", PIKE, 150, -56), un("E1.6", PIKE, 146, -40)]          # on the street 42 - 22, far from the gate
many = FOOT + [un("A1.10", FAST, -92, 84), un("A1.11", FAST, -96, 98), un("A1.12", FAST, -98, 104)]
ta, sa, L = attacker(GEN + many + pikes + second)
g6 = run(ta, sa, GEN + many + pikes + second, 100)
plans = sa.spread.plan
to2 = [uid for uid, r in plans.items() if set(r["eids"]) <= {"E1.5", "E1.6"}]
to1 = [uid for uid, r in plans.items() if "E1.1" in r["eids"]]
check("2 go round the block at the gate, others walk to the second front by the streets (%s / %s)" % (to1, to2),
      len(to1) == 2 and 1 <= len(to2) <= 3 and len(plans) <= int(len(many) * STR.SN_ROUTE_SHARE)
      and any("another street, another angle" in s for s in L), (to1, to2))
check("not all: at most half of the foot is on a route, the heavy ones stay in front (%d of %d on a route)" % (len(plans), len(many)),
      len(plans) <= len(many) // 2 and all(grp(g6, u["id"]) for u in many)
      and all((grp(g6, i) or {}).get("task") == "attack" for i in ("A1.2", "A1.3")), len(plans))
check("no knot of the way to the second front lies on the street of the first block",
      to2 and all(STR.locate(city, q) != STR.locate(city, BLOCK[0]) for uid in to2 for q in plans[uid]["knots"]))

# ---------------------------------------------------------------- 6. Claude
print("--- 6. Claude (level 2 and 3): routes by directive")
T.STARTPLAN_ON = False
ta, sa, L = attacker(GEN + FOOT + pikes)
st = mkst(GEN + FOOT + pikes, 100, BROKEN)
w = ta.set_directives([{"unit": "A1.6", "action": "attack", "target": "E1.1", "attack_from": "rear", "seconds": 90}], st)
plan, _ab = ta.step(st, {})
gq = grp(plan["groups"], "A1.6")
check("directive attack E1.1 from the rear: A1.6 marches to a street knot, no attack order (%s)" % (gq and (gq["name"], gq["task"]),),
      gq and gq["name"] == "Claude: A1.6" and gq["task"] == "move" and gq["to"][1] > 110
      and "A1.6" in sa.spread.walker.rec and any("route (Claude)" in s for s in L), (gq, w))
check("its note for the briefing names the knot and the target", "street knot" in ta.notes.get("A1.6", "") and "E1.1" in ta.notes["A1.6"],
      ta.notes.get("A1.6"))
units = [dict(u) for u in GEN + FOOT + pikes]
H = walk(ta, sa, units, 101, 330, full=True)
h = H["A1.6"]
fa = next((i for i, (_t, o, _x, _z) in enumerate(h) if o[0] == "attack"), None)
check("chain with the whole tactician: A1.6 walks round and attacks E1.1 from the area behind it (also after the "
      "directive's time is over)", fa is not None and h[fa][1][1] == "E1.1" and math.hypot(h[fa][2] - N19[0], h[fa][3] - N19[1]) < 40
      and h[fa][0] - 101 > 90, h[fa] if fa is not None else h[-1])
ta, sa, L = attacker(GEN + FOOT + pikes)
st = mkst(GEN + FOOT + pikes, 100, BROKEN)
n22, n42, n23 = city.nodes[22]["c"], city.nodes[42]["c"], city.nodes[23]["c"]
ta.set_directives([{"unit": "A1.6", "action": "attack", "target": "E1.1", "seconds": 90,
                    "via": [{"x": n23[0] + 8, "z": n23[1] - 5}, {"x": n42[0], "z": n42[1]}, {"x": n22[0], "z": n22[1]}]}], st)
plan, _ab = ta.step(st, {})
Kv = sa.spread.walker.left("A1.6")
near = lambda q: any(math.hypot(q[0] - k[0], q[1] - k[1]) < 1 for k in Kv)
idx = lambda q: next(i for i, k in enumerate(Kv) if math.hypot(q[0] - k[0], q[1] - k[1]) < 1)
check("directive with via points: the way passes Claude's knots n23, n42, n22 in that order and ends behind the target (%d knots)" % len(Kv),
      Kv and near(n23) and near(n42) and near(n22) and idx(n23) < idx(n42) < idx(n22)
      and math.hypot(Kv[-1][0] - N19[0], Kv[-1][1] - N19[1]) < 1, Kv)
ta, sa, L = attacker(GEN + FOOT + pikes)
st = mkst(GEN + FOOT + pikes, 100, BROKEN)
ta.set_directives([{"unit": "A1.6", "action": "attack", "target": "E1.1", "seconds": 90}], st)
plan, _ab = ta.step(st, {})
gq = grp(plan["groups"], "A1.6")
check("a plain attack directive stays a plain attack order (Claude decides)", gq and gq["task"] == "attack" and gq["target"] == "E1.1"
      and "A1.6" not in sa.spread.walker.rec, gq)
txt = sa.text(st)
check("briefing: the street net with knots, streets, the enemy's place and how to order a route (%d characters)" % len(txt),
      "STREET NET" in txt and "n19 (" in txt and "n20-n19" in txt and "E1.1" in txt.split("Enemy on the net")[1]
      and "attack_from" in txt and "via" in txt and len(txt) < 6000, txt[-900:])
via = T.BATTLEPLAN_SCHEMA["properties"]["directives"]["items"]["properties"].get("via")
check("answer schema: directives may carry via points", via is not None and via["items"]["required"] == ["x", "z"], via)
T.STARTPLAN_ON = T.STARTPLAN_ON_SAVE

# ---------------------------------------------------------------- 7. switch
print("--- 7. switch")
check("the switch is ON by default (owner 19:59)", "ATT_SPREAD = True" in open(os.path.join(MOD_CODE, "twai_siege.py"), encoding="utf-8").read())
tb, sb, LB = attacker(GEN + FOOT + pikes, spread=False)
g0 = run(tb, sb, GEN + FOOT + pikes, 100)
check("switch ATT_SPREAD off: no route, no street net text, the old groups",
      not any(g["name"].startswith("Round") and not g.get("waypoints") for g in g0) and getattr(sb, "spread", None) is None
      and "STREET NET" not in sb.text(mkst(GEN + FOOT + pikes, 100, BROKEN)), [g["name"] for g in g0])
bad = RT.Walker.order
RT.Walker.order = lambda *a, **k: 1 / 0
tc, sc, LC = attacker(GEN + FOOT + pikes)
gx = run(tc, sc, GEN + FOOT + pikes, 100)
RT.Walker.order = bad
check("an error inside the walker does not stop the siege attack (logged, every unit has an order)",
      any("street net: error" in s for s in LC) and all(grp(gx, u["id"]) for u in FOOT), LC[-2:])

# ---------------------------------------------------------------- 8. RT fix 09.12.: defenders walk the street net
# Owner game test 20261208_140208 (village defence, roman_minor_port_b): the game's own path took the defenders from the
# north to the west entry (-179, -152) and back east to the square; E503R resent those detours as drift.
print("--- 8. RT fix 09.12.: village and city defence walk the street net, E503R measures the knot")
import twai_village as V  # noqa: E402
import twai_general2 as G2  # noqa: E402
dist = RT.dist
VMAP = [x for x in V.minor_maps(KARTEN) if x[0].endswith("roman_minor_port_b")]
VM = V.load(KARTEN, *VMAP[0]) if VMAP else None
WEST = (-179.0, -152.0)          # the west entry node where the units piled up
SLOT = (107.0, -170.0)


class DefTac:
    def __init__(self, ai="defender", model=VM, city_def=None):
        self.battle = {"kind": "land", "ai": ai}
        self._vil1 = {"model": model}
        self.city = city_def
        self.db, self.L = DB, []

    def log(self, t):
        self.L.append(t)

    def siege_def(self):
        return self.city is not None


def def_run(start, to, ticks=110, task="move", tac=None, step_m=6.0, extra=None):
    """One defender with a group order to `to`; it walks 6 m per tick to its last sent order point.
    Returns (sent [(tick, x, z, line)], tac, ex, unit)."""
    tac = tac or DefTac()
    ex = X.Executor()
    u = un("A1.4", HEAVY, start[0], start[1])
    u["moving"] = True

    def st_(t):
        s = {"tick": t, "phase": "battle", "units": [u], "buildings": {}, "vehicles": {}, "caps": set(CAPS)}
        s["by_id"] = {"A1.4": u}
        return s
    g = {"name": "hold square A1.4", "units": ["A1.4"], "task": task, "run": True}
    g.update({"to": list(to)} if task == "move" else {"target": "E1.1"})
    g.update(extra or {})
    ex.set_plan({"intent": "t", "groups": [g]}, st_(0))
    sent, tgt = [], None
    for t in range(1, ticks):
        s = st_(t)
        o = ex.step(s)
        o = RT.lead(tac, ex, s, o)
        for ln in ex.order_lines(s, o):
            p = ln.split(",")
            if p[1] == "move":
                tgt = (float(p[2]), float(p[3]))
                sent.append((t, tgt[0], tgt[1], ln, (u["x"], u["z"])))
        if tgt:
            d = math.hypot(tgt[0] - u["x"], tgt[1] - u["z"])
            if d > 0:
                u["x"] += (tgt[0] - u["x"]) / d * min(step_m, d)
                u["z"] += (tgt[1] - u["z"]) / d * min(step_m, d)
    return sent, tac, ex, u


if VM is None:
    check("roman_minor_port_b village map present", False, "no map")
else:
    check("R1 switch RT_DEF_ON default True, one hook in twai_general2 before the order lines",
          "\nRT_DEF_ON = True" in open(RT.__file__, encoding="utf-8").read()
          and "RTW.lead(self.tac, self.ex, st, orders)" in open(G2.__file__, encoding="utf-8").read())
    check("R2 the street map only in defence: village defender yes, attacker no, field (no map) no",
          RT.def_model(DefTac()) is VM and RT.def_model(DefTac(ai="attacker")) is None
          and RT.def_model(DefTac(model=None)) is None)
    check("R3 the straight line (-60, 0) -> (107, -170) crosses houses, (84, 14) -> (70, -175) does not",
          RT.house_m(VM, (-60.0, 0.0), SLOT) >= RT.RT_DEF_HOUSE_M and RT.house_m(VM, (84.0, 14.0), (70.0, -175.0)) == 0,
          (RT.house_m(VM, (-60.0, 0.0), SLOT), RT.house_m(VM, (84.0, 14.0), (70.0, -175.0))))
    w = RT.def_way(VM, (-60.0, 0.0), SLOT)
    check("R4 the street way never comes near the west entry (all knots > 60 m from (-179, -152)), it ends on the slot",
          w is not None and min(dist(p, WEST) for p in w[0]) > 60.0 and w[0][-1] == SLOT, w)
    alt = sum(dist(p, q) for p, q in zip([(-60.0, 0.0), (30.0, 17.0), (84.0, 14.0), (84.0, -139.0), (47.8, -172.0)],
                                         [(30.0, 17.0), (84.0, 14.0), (84.0, -139.0), (47.8, -172.0), SLOT]))
    check("R5 the street length is the shortest street way (longer than the straight 238 m, shorter than the east way %.0f m)"
          % alt, w is not None and dist((-60.0, 0.0), SLOT) < w[1] < alt, w and w[1])
    sent, tac, ex, u = def_run((-60.0, 0.0), SLOT)
    pts = [(s[1], s[2]) for s in sent]
    check("R6 the first order is the first street knot, not the slot (one short stretch)",
          sent and dist(pts[0], SLOT) > 100 and dist(pts[0], (-60.0, 0.0)) <= RT.RT_KNOT_MAX_M + 1, sent[:2])
    check("R7 no order of the walk goes near the west entry, the unit never comes within 60 m of it",
          min(dist(p, WEST) for p in pts) > 60.0, pts)
    first_end = next((i for i, p in enumerate(pts) if dist(p, SLOT) < 1.0), None)
    legs = pts[:first_end + 1] if first_end is not None else pts
    check("R8 the knots go out one after the other, each shortly before arrival (within Walker.arrive_m of the last knot)",
          len(legs) >= 4 and all(dist(sent[i][4], legs[i - 1]) <= RT.Walker.arrive_m(DB.get(HEAVY).get("speed_run")) + 6.0
                                 for i in range(1, len(legs))), [(round(s[4][0]), round(s[4][1])) for s in sent])
    last = [s for s in sent if dist((s[1], s[2]), SLOT) < 1.0]
    check("R9 the last order is the original slot order with its facing; the unit arrives",
          last and dist((u["x"], u["z"]), SLOT) < 2.0 and last[0][3].count(",") >= 5, last[:1])
    check("R10 one 'RT:' line per walk start with from, to, knots, street m and straight m",
          len([t for t in tac.L if t.startswith("RT: A1.4 walks")]) == 1 and "straight 238 m" in tac.L[0], tac.L)
    check("R11 E503R: no drift resend during the walk", not ex.drift_msgs, ex.drift_msgs)
    RT.RT_DEF_ON = False
    s0, tac0, _, _ = def_run((-60.0, 0.0), SLOT, ticks=4)
    RT.RT_DEF_ON = True
    check("R12 switch off: the old single order to the slot, no RT line",
          s0 and dist((s0[0][1], s0[0][2]), SLOT) < 1.0 and not tac0.L, s0)
    s1, tac1, _, _ = def_run((-60.0, 0.0), SLOT, ticks=4, task="attack")
    check("R13 attack orders stay untouched (no walk record, no RT line)", not tac1.L and not tac1.__dict__.get("_rtdef"),
          tac1.L)
    s2, tac2, _, _ = def_run((84.0, 14.0), (70.0, -175.0), ticks=4)
    s3, tac3, _, _ = def_run((-20.0, -100.0), (30.0, -150.0), ticks=4)
    check("R14 a free straight line (no house on it) and a short move (< RT_DEF_MIN_M) go out as one order",
          s2 and dist((s2[0][1], s2[0][2]), (70.0, -175.0)) < 1.0 and s3 and dist((s3[0][1], s3[0][2]), (30.0, -150.0)) < 1.0
          and not tac2.L and not tac3.L, (s2, s3))
    s4, tac4, _, _ = def_run((-60.0, 0.0), SLOT, ticks=4, tac=DefTac(ai="attacker"))
    s5, tac5, _, _ = def_run((-60.0, 0.0), SLOT, ticks=4, extra={"waypoints": [[-20.0, -140.0]]})
    check("R15 village attack and a group with its own waypoints (VIL5, Claude via): no walk",
          not tac4.L and s4 and dist((s4[0][1], s4[0][2]), SLOT) < 1.0 and not tac5.L, (s4[:1], tac5.L))
    # target change: the walk ends, a new one starts to the new slot
    tacc = DefTac()
    sent_c, _, exc, uc = def_run((-60.0, 0.0), SLOT, ticks=8, tac=tacc)
    stc = {"tick": 8, "phase": "battle", "units": [uc], "buildings": {}, "vehicles": {}, "caps": set(CAPS), "by_id": {"A1.4": uc}}
    exc.set_plan({"intent": "t", "groups": [{"name": "g", "units": ["A1.4"], "task": "move", "to": [-150.0, 30.0], "run": True}]}, stc)
    oc = RT.lead(tacc, exc, stc, exc.step(stc))
    rc = tacc._rtdef.get("A1.4")
    nxt = (-150.0, 30.0) if rc is None else rc["pts"][0]
    check("R16 the slot changes: the walk to the old slot ends (a record only for the new slot, its own first knot)",
          (rc is None or rc["to"] == (-150.0, 30.0)) and dist((oc["A1.4"][1], oc["A1.4"][2]), nxt) < 1.0
          and min(dist(nxt, (p[1], p[2])) for p in sent_c) > 10.0, (rc, oc))
    # given up: the walk's time ran out
    tacg = DefTac()
    _, _, exg, ug = def_run((-60.0, 0.0), SLOT, ticks=4, tac=tacg)
    tacg._rtdef["A1.4"]["end"] = 0
    stg = {"tick": 5, "phase": "battle", "units": [ug], "buildings": {}, "vehicles": {}, "caps": set(CAPS), "by_id": {"A1.4": ug}}
    og = RT.lead(tacg, exg, stg, exg.step(stg))
    og2 = RT.lead(tacg, exg, dict(stg, tick=6), exg.step(dict(stg, tick=6)))
    check("R17 a walk over its time is given up once: the direct order, one log line, no restart",
          dist((og["A1.4"][1], og["A1.4"][2]), SLOT) < 1.0 and dist((og2["A1.4"][1], og2["A1.4"][2]), SLOT) < 1.0
          and len([t for t in tacg.L if "given up" in t]) == 1, (og, tacg.L))
    # an error inside: the direct orders, one log line
    class BadMap:
        nodes = {1: {"c": (0.0, 0.0)}}

        def in_house(self, x, z):
            return 1 / 0
    tace = DefTac(model=BadMap())
    se, _, _, _ = def_run((-60.0, 0.0), SLOT, ticks=4, tac=tace)
    check("R18 an error inside the walk: the direct order, one 'RT: street walk error' line",
          se and dist((se[0][1], se[0][2]), SLOT) < 1.0 and len([t for t in tace.L if "street walk error" in t]) == 1,
          tace.L)
    # walled city defence (greek_port_a): the walk grid decides
    a16, b19 = tuple(city.nodes[16]["c"]), tuple(city.nodes[19]["c"])
    tcy = DefTac(model=None, city_def=city)
    sc, _, _, _ = def_run(a16, b19, ticks=6, tac=tcy)
    check("R19 walled city defence: a move across blocked cells inside the walls walks the street net",
          RT.def_model(tcy) is city and RT.house_m(city, a16, b19) >= RT.RT_DEF_HOUSE_M and sc
          and dist((sc[0][1], sc[0][2]), b19) > 60 and any(t.startswith("RT: A1.4 walks") for t in tcy.L), (sc[:1], tcy.L))
    # the four square entry holders of the game (VIL4e posts, starts from the trace at t=23)
    real = {"A1.4": ((-64.0, 7.0), (107.0, -170.0)), "A1.5": ((-64.0, 46.0), (82.0, -126.0)),
            "A1.6": ((-12.0, 219.0), (1.0, -146.0)), "A1.7": ((7.0, 208.0), (10.0, -206.0))}
    ways = {k: RT.def_way(VM, a, b) for k, (a, b) in real.items()}
    check("R23 game 20261208_140208: the four square holders all walk, no knot within 60 m of the west entry, way < 1.7 x straight",
          all(w and RT.house_m(VM, *real[k]) >= RT.RT_DEF_HOUSE_M and min(dist(p, WEST) for p in w[0]) > 60.0
              and w[1] < 1.7 * dist(*real[k]) for k, w in ways.items()),
          {k: w and (round(w[1]), round(dist(*real[k])), round(min(dist(p, WEST) for p in w[0]))) for k, w in ways.items()})
    # RT fix 08.12. (game 20261208_164130): a walker that stands still takes the next knot, the last one the direct order
    FACE = (-300.0, -170.0)
    ss, tas, exs, _ = def_run((-64.0, 7.0), SLOT, ticks=140, step_m=0.0, extra={"face": list(FACE)})
    tg = []
    for t_, x_, z_, ln_, _p in ss:
        if not tg or tg[-1][:2] != (x_, z_):
            tg.append((x_, z_, ln_))
    check("R24 stands still: knot after knot every RT_DEF_STUCK_T ticks, then the direct order to the slot",
          len(tg) >= 3 and dist(tg[-1][:2], SLOT) < 1.0
          and len([t for t in tas.L if "stands still" in t]) >= 2 and not any("given up" in t for t in tas.L), (tg, tas.L))
    check("R25 the last knot: the direct order (log says so)", any("the direct order" in t and "stands still" in t for t in tas.L), tas.L)
    ang = float(tg[-1][2].split(",")[5])
    want = X.bearing_towards(SLOT, FACE)
    check("R26 facing of the final move = the group's facing (towards its face point)",
          abs((ang - want + 180) % 360 - 180) < 1.0, (ang, want))
    sm, tam, _, _ = def_run((-64.0, 7.0), SLOT, ticks=140, step_m=6.0)
    check("R27 a unit that keeps walking gets no stuck jump", not any("stands still" in t for t in tam.L), tam.L)
    # E503R on a leg: the unit closes on its knot while its distance to the final target grows
    def drift_leg(walk):
        exd = X.Executor()
        out = []
        for k in range(1, 25):
            ud = {"id": "A1.1", "side": "A", "kind": "inf", "x": 100.0, "z": 10.0 * k, "men": 80, "routing": False,
                  "moving": True}
            sd = {"tick": k, "units": [ud], "by_id": {"A1.1": ud}}
            o = ("move", 100.0, 250.0, "run", 0.0) if walk else ("move", 0.0, 0.0, "run", 0.0)
            if walk:
                exd.walk["A1.1"] = (100.0, 250.0)
            if exd.order_lines(sd, {"A1.1": o}):
                out.append(k)
        return out, exd
    ow, exw = drift_leg(True)
    on, _ = drift_leg(False)
    check("R20 E503R: a walking unit on its leg (order = its knot, closing on it while the final target (0, 0) falls 160 m behind) is not resent",
          ow == [1] and not exw.drift_msgs, ow)
    check("R21 E503R unchanged without a walk: the same path away from the order point is resent as drift",
          len(on) >= 2, on)
    exk = X.Executor()
    exk.walk["A1.1"] = (100.0, 250.0)
    uk = {"id": "A1.1", "side": "A", "kind": "inf", "x": 100.0, "z": 200.0, "routing": False}
    exk.drifting("A1.1", ("move", 100.0, 250.0, "run", 0.0), uk, 1)
    exk.walk["A1.1"] = (160.0, 250.0)
    exk.drifting("A1.1", ("move", 160.0, 250.0, "run", 0.0), uk, 2)
    check("R22 E503R: the next knot starts a new drift record (measured against that knot)",
          exk.drift["A1.1"][2] == (160.0, 250.0) and abs(exk.drift["A1.1"][0] - dist((100.0, 200.0), (160.0, 250.0))) < 0.1,
          exk.drift)

SG.ATT_SPREAD = True
print("\nRESULT rt: %s (%d errors)" % ("OK" if not FAILS else "ERRORS", len(FAILS)))
sys.exit(len(FAILS))
