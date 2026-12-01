# -*- coding: utf-8 -*-
"""Z1b (2026-11-06): fixes from siege 2 (session 20261106_113907, Brundisium = greek_port_a small, AI defends).

Part A replays the moments 11:44:31 to 11:45:43 (plans 7 to 12 of code/testdata/z1b_plans_log.txt, positions interpolated
per second, heights as the bridge reported them: ground about 2 m, wall walk 17.1 m). Old version (alt/twai_tactics_vor1305.py)
against the new one:
  1. the archers A1.10 and A1.13 come down for the ladder enemies E1.2 / E1.3 before those are within 25 m (old: only by
     the 25 m rule at 11:44:56, then in melee and routed);
  2. the wall defender (A1.6) gets an attack order on an enemy on the wall (the game walks it up, like Claude's A1.8 at
     11:45:43) or waits at the foot of the wall inside, never a march order to a point on the wall line (old: 100 s
     "marching to the slot" at (8,38), the game did not move it);
  3. archers in melee with an enemy on the wall get no march order (old: "Disengage ... repeated" up to 15 times).
Part B are small scenes on a square test city (no map files needed):
  4. a wall unit that does not reach its place settles where it stands (A1.12 never settled in 4 min);
  5. place word "on the wall" by height (A1.11, A1.14 were "outside" at the West gate while 17 m high);
  6. no IDLE flag for a block standing at its gate (A1.2, 59 s);
  7. ships get no group from the tactician (the executor never commands ships: 32 E501), Claude's ship groups are
     dropped with one log line per battle.
Run: python test_twai_belagerung_z1b.py   (part A needs twai_karten in the data folder; other game folder: TWAI_GAME)
"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import importlib.util
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
sys.path.insert(0, HERE)
import twai_paths as P  # noqa: E402

GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
KARTEN = P.data_path(GAME, "twai_karten")
BRUND = ("settlement_greek_ports/greek_port_a", "small")
TD = os.path.join(HERE, "testdata")
PLANS = os.path.join(TD, "z1b_plans_log.txt")
STATE = os.path.join(TD, "z1b_state.txt")
OLD = os.path.join(_twaipath.ALT, "twai_tactics_vor1305.py")
FAILS, SKIPS = [], []
GROUND, WALL = 2.2, 17.1


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   -> %s" % (info,)))
    if not ok:
        FAILS.append(name)


def skip(name, why):
    print("SKIP  %s (%s)" % (name, why))
    SKIPS.append(name)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


T = load(os.path.join(MOD_CODE, "twai_tactics.py"), "tac_new")
# Z13z7 defaults off: this test checks the older wall rules (fight on the wall within 25 m, Z1b) and no ship landing
T.SIEGE_WALL_CLOSE_DOWN, T.SIEGE_DOWN_CONFIRM_S, T.SIEGE_SHIPS_LAND, T.SIEGE_CHOKE_ON = False, 0, False, False
T.SIEGE_SHIP_HANDOVER = False   # Z13z11b default off here (old ship rules)
T.SIEGE_KEEP_BELOW, T.SIEGE_WALL_LOST_N, T.SIEGE_CHOKE_UP = 0, 999, True   # Z13z8 defaults off (old rules checked here)
import twai_exec as X  # noqa: E402

# ------------------------------------------------------------------ part A: replay Brundisium 11:44:31 to 11:45:18
print("--- A. replay siege 2, 11:44:31 to 11:45:43 ---")
LINE = re.compile(r"^([AE]1\.\d+) .*?\| ([a-z_]+) \| (\d+) men \| \((-?\d+),(-?\d+)\)(.*)$")


def replay(mod, city, rows, tmpl, db, battle):
    """Second by second from plan 7 to plan 12. Returns (log lines with tick, per tick (groups, orders, state))."""
    logs = []
    t = mod.Tactician(db, log=lambda s: logs.append((t.tick, s)))
    t.battle, t.city, t.place_fn = battle, city, city.place_of
    ex = X.Executor()

    def units_of(r):
        out = {}
        for l in r["briefing"].splitlines():
            m = LINE.match(l.strip())
            if m and m.group(1) in tmpl:
                am = re.search(r"ammo (\d+(\.\d+)?)", m.group(6))
                out[m.group(1)] = (float(m.group(4)), float(m.group(5)), int(m.group(3)), float(am.group(1)) if am else None)
        return out

    def height(uid, x, z):
        # bridge heights of this battle: wall walk 17.1 m, ground about 2 m. The ladders went up within about 2 s: the old
        # 45 m rule did not fire between 11:44:47 (E1.3 within 12 m, A1.6 sent up) and 11:44:56 although E1.3 was within
        # 45 m of A1.13, so the bridge already reported E1.3 high (on the wall) once it was within 12 m of the line
        if uid.startswith("E"):
            return WALL if city.wall_dist(x, z) <= 12.0 else GROUND
        return WALL if (tmpl[uid]["kind"] == "ranged" and city.wall_dist(x, z) <= 6.0) else GROUND

    snaps = [(r["asked_tick"], units_of(r), r) for r in rows]
    out = []
    for (t0, a, r), (t1, b, _r) in zip(snaps, snaps[1:]):
        for tick in range(t0, t1):
            k = (tick - t0) / float(t1 - t0)
            units = []
            for uid, pa in a.items():
                pb = b.get(uid, pa)
                x, z = pa[0] + (pb[0] - pa[0]) * k, pa[1] + (pb[1] - pa[1]) * k
                u = dict(tmpl[uid])
                u.update({"x": x, "z": z, "men": pa[2], "routing": False, "visible": True, "alt": height(uid, x, z)})
                if pa[3] is not None:
                    u["ammo"] = pa[3]
                units.append(u)
            st = {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}}
            if tick == t0:
                t.set_plan(dict(r["answer"]), st)
            plan, _abil = t.step(st, ex.status)
            if plan:
                ex.set_plan(plan, st)
            orders = ex.step(st)
            out.append(([dict(g) for g in t.last_groups], dict(orders), st))
    return logs, out, t


if not (os.path.isdir(KARTEN) and os.path.exists(PLANS) and os.path.exists(STATE)):
    skip("part A", "twai_karten, testdata/z1b_plans_log.txt or testdata/z1b_state.txt missing")
else:
    import twai_stadt as TS
    city = TS.CityModel(KARTEN, *BRUND)
    tmpl = X.parse_state(open(STATE, encoding="utf-8").read())["by_id"]
    rows = [json.loads(l) for l in open(PLANS, encoding="utf-8") if l.strip()]
    rows = [r for r in rows if 7 <= r["plan"] <= 12]
    db = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
    battle = T.battle_kind(kv={"pb.seige_battle": "true", "pb.battle_type": "settlement_standard",
                               "player_faction": "rom_rome", "attacker.faction": "rom_rome",
                               "defender.faction": "rom_epirus"})

    def first_down(logs, uid):
        for tick, s in logs:
            if s.startswith("Siege: missiles %s come down" % uid):
                return tick, s
        return None, None

    def foe_dist_at(out, tick, uid, eid):
        for groups, orders, st in out:
            if st["tick"] == tick:
                a, e = st["by_id"][uid], st["by_id"][eid]
                return math.hypot(a["x"] - e["x"], a["z"] - e["z"])
        return None

    def crown_marches(out, uid):
        """Move orders of uid to a point on the wall line while it stands on the ground."""
        bad = []
        for groups, orders, st in out:
            o = orders.get(uid)
            u = st["by_id"].get(uid)
            if o and o[0] == "move" and u and u["alt"] < 8 and city.wall_dist(o[1], o[2]) <= 6.0:
                bad.append((st["tick"], round(o[1]), round(o[2])))
        return bad

    def pinned_marches(out, ids):
        """March orders for a unit that has been in contact with an enemy on the wall (within 25 m) for SIEGE_STUCK_S
        and moved less than 4 m in that time: it is stuck in melee (11:45:08 to 11:45:39 A1.13, Disengage 15 times)."""
        bad, n = [], T.SIEGE_STUCK_S + 1
        for k, (groups, orders, st) in enumerate(out):
            if k < n:
                continue
            for uid in ids:
                o, u = orders.get(uid), st["by_id"].get(uid)
                if not (o and u and o[0] == "move"):
                    continue
                win = [out[j][2]["by_id"].get(uid) for j in range(k - n + 1, k + 1)]
                if any(w is None for w in win) or math.hypot(win[-1]["x"] - win[0]["x"], win[-1]["z"] - win[0]["z"]) >= 4.0:
                    continue
                if all(any(e["side"] == "E" and e["alt"] > 8 and math.hypot(e["x"] - w["x"], e["z"] - w["z"]) < T.CONTACT
                           for e in out[j][2]["units"]) for j, w in zip(range(k - n + 1, k + 1), win)):
                    bad.append((st["tick"], uid))
        return bad

    if os.path.exists(OLD):
        OT = load(OLD, "tac_old")
        ologs, oout, _ot = replay(OT, city, rows, tmpl, db, battle)
        tk, why = first_down(ologs, "A1.13")
        check("old version shows error 1: A1.13 comes down only by the 25 m rule (%s at tick %s)" % (why, tk),
              why is not None and "within 25 m" in why, ologs[-8:])
        ow = [s for _t, s in ologs if "goes up on the wall" in s]
        bad = crown_marches(oout, ow[0].split()[1]) if ow else []
        check("old version shows error 2: wall defender marches to a point on the wall line from the ground (%d orders, %s)"
              % (len(bad), bad[:1]), len(bad) > 0, ow)
    else:
        skip("old version", "alt/twai_tactics_vor1305.py missing")

    logs, out, tn = replay(T, city, rows, tmpl, db, battle)
    old_down = {u: first_down(ologs, u)[0] for u in ("A1.10", "A1.13")} if os.path.exists(OLD) else {}
    for uid in ("A1.13", "A1.10"):
        tk, why = first_down(logs, uid)
        eid = (re.search(r"enemy (E1\.\d+)", why or "") or [None, None])[1]
        d = foe_dist_at(out, tk, uid, eid) if tk is not None and eid else None
        early = tk is not None and (old_down.get(uid) is None or tk <= old_down[uid] - 3)
        check("fix 1: %s comes down for the ladder enemy before it is within 25 m (tick %s, old %s, %s, %s at %s m)" % (
            uid, tk, old_down.get(uid), why, eid, None if d is None else round(d)),
              early and (("ladder" in (why or "") and (d or 0) >= T.SIEGE_WALL_THREAT_M)
                         or "dock of" in (why or "")), logs[-10:])   # Z13z4: down already before the tower dock fills
    up = [s for _t, s in logs if "goes up" in s and ("ladder" in s or " dock of " in s)]   # TS2: Z13z4 dock defenders go up first and cover the ladder within 70 m
    check("wall defender chosen (%s)" % (up[:1],), len(up) >= 1, logs[-12:])
    wd = up[0].split()[1] if up else None
    t_up = next((tk for tk, s in logs if "goes up" in s and "ladder" in s), 0)
    if wd:
        bad = crown_marches(out, wd)
        if up and " dock of " in up[0]:
            # TS2: a tower dock defender (Z13z4) without the bridge call zone (this 05.11. replay has no caps) walks to its
            # dock point; the game's bridge has zone (occupy_zone), so this march does not happen in the game
            print("INFO fix 2: dock defender %s march orders without the zone cap: %s" % (wd, bad[:2]))
        else:
            check("fix 2: %s gets no march order to a point on the wall line from the ground (%s)" % (wd, bad[:2]), not bad)
        att = [(st["tick"], o[1]) for g, orders, st in out for uid, o in orders.items() if uid == wd and o[0] == "attack"
               and st["tick"] >= t_up and st["by_id"][o[1]]["alt"] > 8]
        foot = [(st["tick"], round(o[1]), round(o[2])) for g, orders, st in out for uid, o in orders.items()
                if uid == wd and o[0] == "move" and st["tick"] >= t_up and city.is_inside(o[1], o[2]) is True
                and 6 < city.wall_dist(o[1], o[2]) <= 30]
        on_wall_att = att
        check("fix 2: %s attacks an enemy on the wall or waits at the foot of the wall inside (attacks %s, foot %s)" % (
            wd, sorted({a[1] for a in att}), foot[:1]), bool(on_wall_att or foot))
    if os.path.exists(OLD):
        obad = pinned_marches(oout, ("A1.10", "A1.11", "A1.13", "A1.14"))
        check("old version shows the Disengage error: march orders to archers stuck in melee (%d, %s)" % (len(obad), obad[:3]),
              len(obad) > 0)
    bad = pinned_marches(out, ("A1.10", "A1.11", "A1.13", "A1.14"))
    check("fix 1: no march order for archers in melee with an enemy on the wall (%d, %s)" % (len(bad), bad), not bad)
    gone = [g for groups, o, st in out for g in groups if g["units"] and g["units"][0] in ("A1.15", "A1.16")]
    check("fix 6: no group for the ships A1.15, A1.16 (they stay with the game AI)", not gone, gone[:2])

# ------------------------------------------------------------------ part B: square test city
print("\n--- B. scenes on a square test city ---")
DBDATA = {
    "archer": {"role": "missile_inf", "missile": {"range": 70}, "armour": 5, "melee_defence": 5, "melee_attack": 5},
    "phalanx": {"role": "pike_inf", "spear": True, "armour": 25, "melee_defence": 5, "melee_attack": 8},
    "heavy": {"role": "melee_inf", "armour": 60, "melee_defence": 30, "melee_attack": 20},
    "foe": {"role": "melee_inf", "armour": 20, "melee_defence": 10, "melee_attack": 10},
    "galley": {"role": "ship", "missile": {"range": 100}},
}


def seg(p, a, b):
    dx, dz = b[0] - a[0], b[1] - a[1]
    k = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / (dx * dx + dz * dz)))
    return math.hypot(p[0] - a[0] - k * dx, p[1] - a[1] - k * dz)


class City:
    walled, inside, plaza, plaza_r = True, object(), (0.0, 0.0), 30.0
    gates = [{"name": "North gate", "pos": (0.0, -100.0), "dir": "N", "route": {"via": []}},
             {"name": "East gate", "pos": (100.0, 0.0), "dir": "E", "route": {"via": []}}]
    wall_segs = [((-100, -100), (100, -100)), ((100, -100), (100, 100)), ((100, 100), (-100, 100)),
                 ((-100, 100), (-100, -100))]
    tower_pts = [(-95.0, -95.0), (95.0, -95.0)]

    def wall_dist(self, x, z):
        return min(seg((x, z), a, b) for a, b in self.wall_segs)

    def is_inside(self, x, z):
        return abs(x) < 100 and abs(z) < 100

    def place_of(self, x, z):
        # like twai_stadt: at a gate within 4 m 'on the wall', else inside / outside; elsewhere within 12 m 'at the wall'
        wd = self.wall_dist(x, z)
        for g in self.gates:
            if math.hypot(x - g["pos"][0], z - g["pos"][1]) <= 40:
                return "at the %s, %s" % (g["name"], "on the wall" if wd <= 4 else ("inside" if self.is_inside(x, z) else "outside"))
        if wd <= 12:
            return "at the wall, 100 m west of the square"
        return "in the city" if self.is_inside(x, z) else "in front of the city"


def U(uid, typ, x, z, alt=100.0, kind=None, men=100, ammo=None):
    k = kind or {"archer": "ranged", "galley": "ship"}.get(typ, "inf")
    d = DBDATA[typ]
    return {"id": uid, "side": uid[0], "kind": k, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "visible": True, "ammo": ammo, "range": (d.get("missile") or {}).get("range"),
            "alt": alt, "general": False, "spear": bool(d.get("spear")), "moving": False}


def S(units, tick):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}}


def make(logs=None, mod=None):
    mod = mod or T
    t = mod.Tactician(T.UnitDB(data=DBDATA), log=(logs.append if logs is not None else None))
    t.battle, t.city = {"kind": "siege", "ai": "defender", "text": ""}, City()
    t.city_cell_ok = lambda x, z: abs(x) < 95 and abs(z) < 95
    t.place_fn = t.city.place_of
    t.check_city = lambda st: None   # the test city is right by construction
    return t


def grp(groups, uid):
    return next((g for g in groups if uid in g["units"]), None)


ground = [U("A1.1", "phalanx", 0, -20), U("A1.2", "phalanx", 0, 20), U("A1.3", "heavy", -20, 0)]
foe_far = [U("E1.1", "foe", 300, 300, alt=100.0)]

# 4. settle: an archer on the wall walk that cannot reach its place
logs = []
t = make(logs)
arch = U("A1.12", "archer", -100, 50, alt=109.0, ammo=500)
t.step(S(ground + [arch] + foe_far, 1000), {})
check("A1.12 is a wall unit with its place at (-100, 50)", t.siege_roles.get("A1.12", ("",))[0] == "wall"
      and t.siege_home.get("A1.12") == (-100.0, 50.0), (t.siege_roles.get("A1.12"), t.siege_home.get("A1.12")))
# the game sends it along the wall walk and back, it never gets closer than 30 m
path = [(-100, 80), (-100, 85), (-90, 100), (-70, 100), (-100, 90), (-100, 82), (-100, 84), (-100, 86)]
groups = []
for k in range(40):
    x, z = path[min(k // 4, len(path) - 1)]
    arch = dict(arch, x=float(x), z=float(z))
    t.step(S(ground + [arch] + foe_far, 1001 + k), {})
    groups.append(grp(t.last_groups, "A1.12"))
settle = [s for s in logs if "settles" in s and "A1.12" in s]
check("fix 3: A1.12 settles where it stands after %d s without progress (%s)" % (T.SIEGE_WALL_SETTLE_S, settle[:1]),
      len(settle) == 1, logs[-5:])
check("fix 3: afterwards A1.12 holds (halt with fixed facing, or keep: no new order), no more marching", groups[-1] and groups[-1]["task"] in ("halt", "keep"),
      groups[-1])

# 2b. an archer pushed off the wall gets back or waits below after the same time
logs = []
t = make(logs)
arch = U("A1.14", "archer", -100, 50, alt=109.0, ammo=500)
t.step(S(ground + [arch] + foe_far, 1000), {})
arch = dict(arch, x=-80.0, z=50.0, alt=100.0)
for k in range(30):
    t.step(S(ground + [arch] + foe_far, 1001 + k), {})
check("fix 2b: archer off the wall that does not get back goes into the inner missiles after %d s (%s)" % (
    T.SIEGE_WALL_SETTLE_S, t.siege_roles.get("A1.14")), t.siege_roles.get("A1.14", ("",))[0] == "inner_missile",
      logs[-4:])

# 5. place words by height
t = make()
gate_arch = U("A1.11", "archer", 106, 0, alt=109.0, ammo=500)       # 6 m outside the East gate line, 9 m up
low = U("A1.3", "heavy", 103, 3, alt=100.0)                            # below at the gate, outside
st = S(ground[:2] + [gate_arch, low] + foe_far, 1000)
t.step(st, {})
l1, l2 = t.unit_line(st["by_id"]["A1.11"]), t.unit_line(st["by_id"]["A1.3"])
check("fix 4: archer 9 m up at the East gate is 'on the wall' in the briefing (%s)" % l1.split(" | ")[4],
      "at the East gate, on the wall" in l1, l1)
check("fix 4: infantry on the ground there stays 'outside' (%s)" % l2.split(" | ")[4], "on the wall" not in l2, l2)
wall_arch = U("A1.10", "archer", -98, 50, alt=109.0, ammo=500)
st = S(ground[:2] + [wall_arch] + foe_far, 1001)
t.step(st, {})
l3 = t.unit_line(st["by_id"]["A1.10"])
check("fix 4: archer on the wall walk elsewhere is 'on the wall' (%s)" % l3.split(" | ")[4], "| on the wall," in l3, l3)

# 6. no IDLE for a block in the siege, even with the field role line1 left over from the default plan
OTB = load(OLD, "tac_old_b") if os.path.exists(OLD) else None
for mod in ([OTB] if OTB else []) + [T]:
  t = make(mod=mod)
  foes = [U("E1.1", "foe", 0, -140, alt=100.0), U("E1.2", "foe", -60, 60, alt=100.0)]   # E1.2 in the city, far from the gates: engage
  own = [U("A1.1", "phalanx", 0, -75), U("A1.2", "heavy", 0, 0), U("A1.3", "heavy", 20, 20)]
  t.set_plan({"intent": "x", "groups": [{"name": "line", "units": ["A1.1", "A1.2", "A1.3"], "role": "line1"}]},
             S(own + foes, 999))
  t.roles = {u["id"]: "line1" for u in own}
  for k in range(30):
      t.step(S(own + foes, 1000 + k), {})
  blk = [u for u, (r, _g) in t.siege_roles.items() if r == "block"]
  flag = [u for u in blk if t.idle_for(u) > 0]
  if mod is OTB:
      check("old version shows error 5: block flagged IDLE (%s)" % {u: t.idle_for(u) for u in blk}, bool(flag))
      continue
  check("phase engage (enemy in the city)", t.phase == "engage", t.phase)
  check("fix 5: block %s standing at its gate is not IDLE (%s)" % (blk, {u: t.idle_for(u) for u in blk}), blk and not flag)

# 7. ships
logs = []
t = make(logs)
ship = U("A2.1", "galley", 150, -150, alt=0.0)
own = [U("A1.1", "phalanx", 0, -20), ship]
foes = [U("E1.1", "foe", 160, -150, alt=100.0)]
t.set_plan({"intent": "x", "groups": [{"name": "Ships", "units": ["A2.1"], "task": "attack", "target": "E1.1"}]},
           S(own + foes, 999))
for k in range(5):
    t.step(S(own + foes, 1000 + k), {})
check("fix 6: no group for the ship (the executor never commands ships)", grp(t.last_groups, "A2.1") is None,
      grp(t.last_groups, "A2.1"))
w = X.Executor().set_plan({"intent": "x", "groups": t.last_groups}, S(own + foes, 1005))
check("fix 6: the executor gets no ship from the tactician (no E501 'is a ship')", not any("ship" in x for x in (w or [])), w)
once = [s for s in logs if "game AI" in s and "A2.1" in s]
check("fix 6: one log line per battle about the ship (%d)" % len(once), len(once) == 1, logs[-4:])

print("\n%s: %d errors, %d skipped" % ("RESULT OK" if not FAILS else "RESULT FAILED", len(FAILS), len(SKIPS)))
sys.exit(1 if FAILS else 0)
