"""test_twai_cmd3.py - CMD3 (twai_cmdboard.py): board messages requests, offers, gaps, cover; measure only.
Hand-built state, board and a small fake tactician for the message rules; full Tactician.step runs (CMD3 off and on)
for the proof that no group changes. Line faces +z from the anchor (0, 0), +x is the right.
Start: python twai_dev\tests\test_twai_cmd3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import sys

import twai_cmdboard as CB
import twai_command as CMD
import twai_tactics as T

SAVE = (CB.CMD3_ON, CMD.CMD1_ON)
CB.CMD3_ON = True
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


ROLE = {"inf": "melee_inf", "cav": "shock_cav", "hx": "missile_cav", "lc": "melee_cav"}
SPEED = {"inf": 3.2, "cav": 7.0, "hx": 8.0, "lc": 7.5}


class DB:
    def get(self, typ):
        return {"speed_run": SPEED.get(typ)} if typ in SPEED else {}

    def role_of(self, u):
        return ROLE.get(u["type"], "melee_inf")


class Tac:
    def __init__(self):
        self.db, self.anchor, self.logs = DB(), (0.0, 0.0), []

    def alive(self, u):
        return u["men"] > 0

    def is_general(self, u):
        return bool(u.get("general"))

    def axes(self):
        return (0.0, 1.0), (1.0, 0.0)

    def log(self, s):
        self.logs.append(s)


def U(uid, x, z, men, typ="inf", **kw):
    u = {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if typ in ("cav", "hx", "lc") else "inf",
         "x": float(x), "z": float(z), "men": men, "routing": False, "general": False, "width": None}
    u.update(kw)
    return u


def st(tick, units):
    return {"tick": tick, "units": units}


def board(units, free=(), targets=None, owners=None):
    """formations from the uid prefix rule of this test: line1 / reserve / cavalry."""
    targets, owners = targets or {}, owners or {}
    forms = {f: {"members": [], "units": {}} for f in ("line1", "line2", "reserve", "cavalry", "missiles", "general")}
    for u in units:
        if u["side"] != "A":
            continue
        f = u.get("form", "line1")
        forms[f]["members"].append(u["id"])
        forms[f]["units"][u["id"]] = {"sector": "centre", "men": u["men"], "contact": False,
                                      "owner": owners.get(u["id"], "line" if f == "line1" else f),
                                      "target": targets.get(u["id"])}
    return {"tick": 0, "sectors": {"left": {"free_riders": [{"id": r} for r in free]}, "centre": {"free_riders": []},
                                   "right": {"free_riders": []}}, "formations": forms}


def cmd3(t):
    return [l for l in t.logs if l.startswith("CMD3")]


print("--- the A1.7 / A1.8 case (game test 20261123_151227 battle 2)")
t = Tac()
msgs = []
for k in range(25):
    us = [U("A1.7", 0, 0, 200 - 3 * k), U("A1.8", 0, -45, 300, form="reserve", owner="reserve"),
          U("E1.3", 0, 20, 300)]
    b = board(us)
    CB.update(t, st(100 + k, us), b)
    msgs.append(b["msgs"])
r5 = msgs[5]["requests"]
check("1 a request after 8 men lost in 10 s (tick 103)", not msgs[2]["requests"] and len(msgs[3]["requests"]) == 1,
      [m["requests"] for m in msgs[:4]])
check("2 request fields: unit, formation, sector, enemies, lost, harm_s", r5 and r5[0]["unit"] == "A1.7" and
      r5[0]["formation"] == "line1" and r5[0]["sector"] == "centre" and r5[0]["enemies"] == ["E1.3"] and
      r5[0]["lost"] == 15 and r5[0]["harm_s"] == 62 and r5[0]["answered"] is False, r5)
check("3 age counts from the first tick", r5 and r5[0]["age"] == 2 and msgs[24]["requests"][0]["age"] == 21,
      [m["requests"][0]["age"] for m in msgs[3:]])
o5 = msgs[5]["offers"]
check("4 A1.8 offers, eta 45 m / 3.2 m/s = 14 s", len(o5) == 1 and o5[0]["unit"] == "A1.8" and
      o5[0]["eta_s"] == {"A1.7": 14}, o5)
idle = [l for l in cmd3(t) if "unanswered" in l]
check("5 the idle line once after 10 s", idle == ["CMD3: request A1.7 (lost 30 men/10 s, E1.3) unanswered 10 s, "
                                                  "free A1.8 14 s away"], cmd3(t))
check("6 the new request line logged once", len([l for l in cmd3(t) if l.startswith("CMD3: request A1.7")
                                                 and "harm" in l]) == 1, cmd3(t))
check("7 the offer line logged while a request is open", any(l.startswith("CMD3: offer A1.8") for l in cmd3(t)),
      cmd3(t))
n0 = len(cmd3(t))
for k in range(25, 50):
    us = [U("A1.7", 0, 0, 200 - 3 * k), U("A1.8", 0, -45, 300, form="reserve", owner="reserve"),
          U("E1.3", 0, 20, 300)]
    CB.update(t, st(100 + k, us), board(us))
idle2 = [l for l in cmd3(t) if "unanswered" in l]
check("8 throttle: the second idle line 30 s after the first", len(idle2) == 2 and len(cmd3(t)) - n0 == 1, cmd3(t))

print("--- answered, solved, outnumbered")
t = Tac()
for k in range(6):
    us = [U("A1.7", 0, 0, 200 - 3 * k), U("A1.8", 0, -45, 300, form="reserve"), U("E1.3", 0, 20, 300)]
    CB.update(t, st(100 + k, us), board(us, targets={"A1.8": "E1.3"} if k >= 4 else None))
check("9 another unit targets E1.3: answered, logged once", sum("answered" in l for l in cmd3(t)) == 1, cmd3(t))
us = [U("A1.7", 0, 0, 180), U("A1.8", 0, 10, 300, form="reserve"), U("E1.3", 0, 20, 300)]
b = board(us)
CB.update(t, st(106, us), b)
check("10 a mate in contact with the enemy answers", b["msgs"]["requests"][0]["answered"] is True,
      b["msgs"]["requests"])
us = [U("A1.7", 0, 0, 180), U("E1.3", 0, 300, 300)]
b = board(us)
CB.update(t, st(107, us), b)
check("11 contact gone: no request, held; no solved line yet (CMD3 fix 15.12.: the unit's state decides)",
      not b["msgs"]["requests"] and len(b["msgs"]["held"]) == 1 and
      not any("solved" in l for l in cmd3(t)), cmd3(t))
for k in range(108, 135):
    b = board(us)
    CB.update(t, st(k, us), b)
check("11b calm for CMD3_LOSS_S s with the attacker gone: the solved line", not b["msgs"]["held"] and
      any(l.startswith("CMD3: request A1.7 solved") for l in cmd3(t)), cmd3(t))
t = Tac()
us = [U("A1.2", 0, 0, 200), U("E1.1", 10, 15, 200), U("E1.2", -10, 15, 200)]
b = board(us)
CB.update(t, st(5, us), b)
r = b["msgs"]["requests"]
check("12 two enemies in contact without losses: request, harm unknown", len(r) == 1 and
      r[0]["enemies"] == ["E1.1", "E1.2"] and r[0]["harm_s"] is None, r)
us = [U("A1.2", 0, 0, 200, routing=True), U("E1.1", 10, 15, 200), U("E1.2", -10, 15, 200)]
b = board(us)
CB.update(Tac(), st(5, us), b)
check("13 a routing unit sends no request", not b["msgs"]["requests"], b["msgs"])

print("--- offers")
t = Tac()
us = [U("A1.4", 0, -60, 100, form="line2"), U("A1.1", 0, -90, 100, form="general", general=True),
      U("E1.3", 0, 300, 300)]
for k in range(25):
    b = board(us, owners={"A1.4": "SU1"})
    CB.update(t, st(10 + k, us), b)
    if k == 0:
        first = b["msgs"]["offers"]
check("14 a task owner offers only after 20 s unchanged, the general never",
      first == [] and [o["unit"] for o in b["msgs"]["offers"]] == ["A1.4"], (first, b["msgs"]["offers"]))
check("15 offer lines stay quiet without an open request", not cmd3(t), cmd3(t))

print("--- gaps")
t = Tac()
us = [U("A1.2", -60, 0, 200), U("A1.3", 0, 0, 200, width=40.0), U("A1.4", 25, 0, 200), U("E1.3", 0, 300, 300)]
b = board(us)
CB.update(t, st(5, us), b)
g = b["msgs"]["gaps"]
check("16 gap between A1.2 and A1.3 (60 - 15 - 20 = 25 m), none to A1.4", len(g) == 1 and g[0]["left"] == "A1.2" and
      g[0]["right"] == "A1.3" and g[0]["gap_m"] == 25, g)
check("17 gap line logged", any(l.startswith("CMD3: gap line 1 centre A1.2-A1.3 25 m") for l in cmd3(t)), cmd3(t))

print("--- cover")
t = Tac()
us = [U("A1.9", -100, -20, 80, "hx", form="cavalry"), U("E1.6", -100, 100, 100, "cav")]
b = board(us, free=["E1.6"])
CB.update(t, st(5, us), b)
c = b["msgs"]["cover"]
check("18 horse archer alone, free enemy rider 120 m: cover", len(c) == 1 and c[0]["unit"] == "A1.9" and
      c[0]["enemy"] == "E1.6" and c[0]["dist"] == 120, c)
us = us + [U("A1.5", -120, -30, 100, "lc", form="cavalry")]
b = board(us, free=["E1.6"])
CB.update(Tac(), st(5, us), b)
check("19 an own melee rider within 60 m: no cover", not b["msgs"]["cover"], b["msgs"]["cover"])

print("--- switch, errors")
CB.CMD3_ON = False
t, b = Tac(), board([])
CB.update(t, st(5, []), b)
check("20 switch off: no msgs, no memory", "msgs" not in b and "_cmd3" not in vars(t), vars(t))
CB.CMD3_ON = True
t = Tac()
bad = [U("A1.2", 0, 0, 200), U("E1.1", 10, 15, 200)]
del bad[0]["x"]
r1 = CB.update(t, st(5, bad), board(bad))
CB.update(t, st(6, bad), board(bad))
check("21 an error never raises, logged once", r1 is None and
      [l for l in t.logs if l.startswith("CMD3 error")] == t.logs and len(t.logs) == 1, t.logs)

print("--- full Tactician.step: identical groups with CMD3 off and on")
import os  # noqa: E402
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
TDB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
H1_SAVE, T.H1_ON = T.H1_ON, False   # the stub below stands in for tac.h1
# scene and tactician as in test_twai_cmd1.py
TYPES = {"A1.1": "Rom_General", "A1.2": "Rom_Principes_Early_Allied", "A1.3": "Rom_Principes_Early_Allied",
         "A1.4": "Gal_Axewarriors", "A1.5": "AOR_9_Campanian_Cav", "A1.6": "Rom_Equites", "A1.7": "GAR_Gre_Local_Archers",
         "A1.8": "Gal_Axewarriors", "E1.1": "Gre_Royal_Cav", "E1.2": "Gre_Bronze_Shield_Pike", "E1.3": "Syr_Greek_Levies",
         "E1.5": "Gal_Shortswordsmen", "E1.6": "Gre_Light_Cav"}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "hammer_left", "A1.6": "line2",
         "A1.7": "line2", "A1.8": "reserve"}
# line 1 spans x -60..60: centre band -40..40 (minimum half-width); E1.1 a free rider on the left, E1.2 in contact
# with A1.4 on the right, E1.6 in contact with A1.6 on the right, E1.5 routing on the left
POS = {"A1.1": (0, -80, 100), "A1.2": (-60, 0, 200), "A1.3": (0, 0, 200), "A1.4": (60, 0, 300),
       "A1.5": (-150, -20, 100), "A1.6": (150, -20, 100), "A1.7": (0, -40, 160), "A1.8": (0, -120, 300),
       "E1.1": (-150, 100, 100), "E1.2": (60, 20, 256), "E1.3": (0, 150, 300), "E1.5": (-60, 200, 300),
       "E1.6": (155, -10, 120)}


def unit(uid, x, z, men0, **kw):
    typ = TYPES[uid]
    role = TDB.role_of({"type": typ})
    u = {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if T.is_cav(role) else "ranged" if T.is_missile(role)
         else "inf", "x": float(x), "z": float(z), "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men0,
         "routing": uid == "E1.5", "moving": False, "visible": True, "ammo": None, "general": uid in ("A1.1",),
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos=None, kw=None):
    kw = kw or {}
    us = [unit(k, *v, **kw.get(k, {})) for k, v in (pos or POS).items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def tactician(logs):
    t = T.Tactician(TDB, log=logs.append)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(ROLES)
    t.phase, t.phase_since = "engage", 0
    t.init_men = {k: v[2] for k, v in POS.items()}
    t.battle = {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


CMD._EXT.clear()
CMD._EXT["twai_cmdgoal"] = None   # CMD2 is built in parallel: kept out of this comparison


def run(on, ticks=14):
    CMD.CMD1_ON, CB.CMD3_ON = True, on
    lg = []
    tt = tactician(lg)
    out = []
    for k in range(ticks):
        pos = {u: (x, z - (12 * k if u[0] == "E" else 0), m) for u, (x, z, m) in POS.items()}
        plan, abil = tt.step(scene(200 + k, pos))
        out.append((json.dumps(tt.last_groups, sort_keys=True, default=str), json.dumps(abil, default=str),
                    json.dumps(tt.roles, sort_keys=True), json.dumps(tt.assign, sort_keys=True, default=str),
                    json.dumps(tt.__dict__.get("arb"), sort_keys=True, default=str),
                    sorted(set(vars(tt)) - {"board", "_cmd1", "_cmd3"})))
    CB.CMD3_ON = True
    return tt, out, lg


t_off, out_off, lg_off = run(False)
t_on, out_on, lg_on = run(True)
check("22 identical groups, abilities, roles, assignments and claims every tick", out_off == out_on and
      bool(t_on.last_groups), [k for k in range(len(out_on)) if out_on[k] != out_off[k]])
check("23 the on-run has board msgs, the off-run not, no error line", "msgs" in t_on.board and
      "msgs" not in t_off.board and not any(" error" in l for l in lg_on if l.startswith("CMD")),
      [l for l in lg_on if l.startswith("CMD3")][:3])
check("24 defaults: 8 men / 10 s, gap 20 m, cover 150 m, idle 10 s, throttle 30 s",
      (CB.CMD3_LOSS_MEN, CB.CMD3_LOSS_S, CB.CMD3_GAP_M, CB.CMD3_COVER_M, CB.CMD3_IDLE_S, CB.CMD3_THROTTLE_S) ==
      (8, 10, 20.0, 150.0, 10, 30))
CMD._EXT.clear()
T.H1_ON = H1_SAVE
CB.CMD3_ON, CMD.CMD1_ON = SAVE
print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
