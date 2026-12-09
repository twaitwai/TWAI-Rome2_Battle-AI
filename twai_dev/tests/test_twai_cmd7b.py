"""test_twai_cmd7b.py - CMD7b (twai_cmdskirm.py): skirmish line before contact, pull back, missile duel by forecast,
units without ammunition, ML1 rule 3 relaxed while the rider is answered (Plan_CMD7b.md section 4). Hand-built CMD1
boards and a small fake tactician (positions in metres, the line faces +z from (0, 0), +x is the right, line 1 at
x -80, 0, 80 and z 0), the real Tactician for the switch.
Start: python twai_dev\\tests\\test_twai_cmd7b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import sys

import twai_cmdmiss as CM7
import twai_cmdskirm as CM7B
import twai_command as CMD
import twai_escortleash as ML
import twai_missileduel as MD
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SAVE = (CM7B.CMD7B_ON, CM7.CMD7A_ON, CMD.CMD1_ON, T.H1_ON, MD.forecast, ML.ML1B_ON)
CM7B.CMD7B_ON = CM7.CMD7A_ON = CMD.CMD1_ON = True   # pinned on (the regression runs it off too), restored at the end
T.H1_ON = False   # the stub H1 below stands in for tac.h1
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- fake tactician and hand boards
class Tac:
    def __init__(self, phase="advance", kind="field"):
        self.anchor, self.face, self.phase = (0.0, 0.0), (0.0, 300.0), phase
        self.battle, self.siege, self.db, self.board, self.logs = {"kind": kind}, False, DB, None, []
        self.roles, self.notes = {"A1.2": "line1", "A1.3": "line1", "A1.4": "line1"}, {}
        self.__dict__["_cmd1"] = {}

    def log(self, s):
        self.logs.append(s)

    @staticmethod
    def alive(u):
        return u["men"] > 0 and not u.get("routing")

    def axes(self):
        return (0.0, 1.0), (1.0, 0.0)

    def own(self, st):
        return [u for u in st["units"] if u["side"] == "A" and self.alive(u)]

    def with_role(self, st, role):
        return [u for u in st["units"] if self.roles.get(u["id"]) == role]

    def is_general(self, u):
        return False

    def line_halfwidth(self, line1, center, lat):
        return max(abs(u["x"] - center[0]) for u in line1) + 20.0 if line1 else 60.0

    def siege_known_def(self):
        return self.siege

    siege_known_att = siege_def = siege_att = lambda self: False


PRIN, SWORD = "Rom_Principes_Early_Allied", "Gal_Shortswordsmen"
TYPES = {"A1.2": PRIN, "A1.3": PRIN, "A1.4": PRIN, "A1.10": "Rom_Velites", "A1.11": "GAR_Gre_Local_Archers",
         "A1.14": "3c_Ala_Medium_Missile_Raider", "A1.15": "3c_Ala_Medium_Missile_Raider", "A1.16": "Rom_Velites",
         "E1.1": "Gre_Light_Cav", "E1.9": "Gre_Light_Cav", "E1.2": SWORD, "E1.3": SWORD, "E1.4": SWORD,
         "E1.5": "3c_Ala_Alani_Axemen", "E1.6": "3c_Aux_African_Elephants", "E1.7": "CiG_Rome_Legionary_Garr",
         "E1.8": "3c_Arm_Armenian_Archers"}
L1 = {"A1.2": (-80, 0), "A1.3": (0, 0), "A1.4": (80, 0)}
FAR_RIDER = {"E1.1": (0, 900)}   # an enemy rider on the field, far from every unit
C, FWD, LAT = (0.0, 0.0), (0.0, 1.0), (1.0, 0.0)


def unit(uid, x, z, **kw):
    typ = TYPES[uid]
    r = DB.role_of({"type": typ})
    u = {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if T.is_cav(r) else "ranged" if T.is_missile(r)
         else "inf", "x": float(x), "z": float(z), "men": 100, "routing": False, "visible": True,
         "ammo": ((DB.get(typ) or {}).get("missile") or {}).get("ammo") if uid[0] == "A" and uid not in L1 else None}
    u.update(kw)
    return u


def st_at(tick, pos, kw=None):
    kw = kw or {}
    us = [unit(k, x, z, **kw.get(k, {})) for k, (x, z) in dict(L1, **pos).items()]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}}


def sec_of(u):
    return "left" if u["x"] < -40 else "right" if u["x"] > 40 else "centre"


def board(st, main="centre", army="attack", riders=(), power=None, lines=None, missiles=None):
    secs = {}
    for s in ("left", "centre", "right"):
        own = [u["id"] for u in st["units"] if u["side"] == "A" and sec_of(u) == s]
        en = [u["id"] for u in st["units"] if u["side"] == "E" and sec_of(u) == s]
        secs[s] = {"own": own, "enemy": en, "routing": [], "hidden": [], "ratio": 1.0, "cls": "even",
                   "cls_stable": "even", "contact": 0, "lost": 0, "enemy_power": (power or {}).get(s, 1000 * len(en)),
                   "free_riders": [{"id": r, "near": None, "dist": None} for r in riders if sec_of(st["by_id"][r]) == s]}
    mis = [u["id"] for u in st["units"] if u["side"] == "A" and u["id"] not in L1]
    b = {"tick": st["tick"], "band": [-40, 40], "sectors": secs,
         "formations": {"line1": {"members": list(L1), "units": {u: {"sector": sec_of(st["by_id"][u])} for u in L1}},
                        "missiles": {"members": mis, "units": {u: {"sector": sec_of(st["by_id"][u])} for u in mis}}},
         "goal": {"army": army, "main": main, "sectors": {"left": "pin", "centre": "pin", "right": "pin"},
                  "formations": {}}, "tasks": []}
    if lines is not None:
        b["lines"] = lines
    if missiles is not None:
        b["missiles"] = missiles
    return b


def tick(tac, st, **kw):
    b = board(st, **kw)
    tac.board = b
    CM7B.update(tac, st, b)
    return b


def engine(uid, st, target=None):
    u = st["by_id"][uid]
    if target:
        return {"name": "Missiles %s" % uid, "units": [uid], "task": "attack", "target": target, "keep_range_m": 70,
                "on_target_lost": "nearest"}
    return {"name": "Missiles front %s" % uid, "units": [uid], "task": "move", "to": [u["x"], u["z"] + 30.0],
            "shape": "free", "positions": [{"unit": uid, "x": u["x"], "z": u["z"] + 30.0}], "face": [u["x"], 400.0],
            "keep_range_m": 70}


def scr(tac, st, uid, target=None):
    g = engine(uid, st, target)
    gs = [g]
    CM7B.screen(tac, st, st["by_id"][uid], gs, [e for e in st["units"] if e["side"] == "E"], None, C, FWD, LAT)
    return gs[0], g


def state(tac, uid):
    return ((tac.board or {}).get("skirm") or {}).get("state", {}).get(uid)


# ---------------------------------------------------------------- 1 switch off: the real Tactician
print("--- 1 switch off: the engine as before")
TYPES1 = {"A1.1": "Rom_General", "A1.2": PRIN, "A1.3": PRIN, "A1.4": "Gal_Axewarriors", "A1.7": "Rom_Velites",
          "A1.8": "GAR_Gre_Local_Archers", "E1.1": "Gre_Light_Cav", "E1.2": "Gre_Bronze_Shield_Pike",
          "E1.3": "Syr_Greek_Levies", "E1.5": SWORD}
ROLES1 = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.7": "missile", "A1.8": "missile"}
POS1 = {"A1.1": (0, -80), "A1.2": (-60, 0), "A1.3": (0, 0), "A1.4": (60, 0), "A1.7": (-40, -40), "A1.8": (40, -40),
        "E1.1": (-500, 700), "E1.2": (60, 300), "E1.3": (0, 320), "E1.5": (-60, 340)}


class H1:
    def score(self, uid):
        return None

    level = score

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def run(on, ident=False, ticks=14):
    CM7B.CMD7B_ON = on
    keep = (CM7B.screen, CM7B.update, CM7B.empty_pool, CM7B.empty_spot)
    if ident:   # the engine alone: hooks and extension do nothing
        CM7B.screen, CM7B.update = (lambda *a: None), (lambda tac, st, b: None)
        CM7B.empty_pool, CM7B.empty_spot = (lambda tac, st, u, pool, kind: pool), (lambda tac, st, u, spot: spot)
    lg = []
    tt = T.Tactician(DB, log=lg.append)
    tt.anchor, tt.face, tt.front_ref = (0.0, 0.0), (0.0, 300.0), None
    tt.plan, tt.roles = {"intent": "x", "posture": "attack"}, dict(ROLES1)
    tt.phase, tt.phase_since, tt.battle = "advance", 0, {"kind": "field", "ai": "attacker"}
    tt.init_men = {k: 100 for k in POS1}
    tt.gabil.avail, tt.gabil.known, tt.h1 = {}, True, H1()
    out = []
    for k in range(ticks):
        us = []
        for uid, (x, z) in POS1.items():
            r = DB.role_of({"type": TYPES1[uid]})
            us.append({"id": uid, "side": uid[0], "type": TYPES1[uid], "kind": "cav" if T.is_cav(r) else "ranged"
                       if T.is_missile(r) else "inf", "x": float(x), "z": float(z - (6 * k if uid[0] == "E" else 0)),
                       "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 100, "routing": False, "moving": False,
                       "visible": True, "ammo": 10 if uid in ("A1.7", "A1.8") else None, "general": uid == "A1.1",
                       "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False,
                       "ctl": True, "spear": False})
        tt.step({"tick": 300 + k, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us},
                 "buildings": {}})
        out.append((json.dumps(tt.last_groups, sort_keys=True, default=str), json.dumps(tt.notes, sort_keys=True)))
    CM7B.screen, CM7B.update, CM7B.empty_pool, CM7B.empty_spot = keep
    CM7B.CMD7B_ON = True
    return tt, out, lg


t_off, out_off, lg_off = run(False)
t_eng, out_eng, lg_eng = run(True, ident=True)
t_on, out_on, lg_on = run(True)
check("1 switch off: 14 Tactician.step ticks (advance) give the same groups and notes as the engine alone",
      out_off == out_eng and any("Missiles" in g for g, _ in out_off),
      [k for k in range(len(out_off)) if out_off[k] != out_eng[k]])
attrs = lambda tt: sorted(k for k in vars(tt) if k != "board" and not k.startswith("_cmd"))   # noqa: E731
check("2 off: no cmd7b memory, no board['skirm'], no CMD7b line; on: board['skirm'], a screen group, no new attribute",
      "cmd7b" not in (t_off.__dict__.get("_cmd1") or {}) and "skirm" not in (t_off.board or {}) and
      not any(l.startswith("CMD7b") for l in lg_off) and "skirm" in (t_on.board or {}) and
      any("Missiles screen" in g or "Missiles back" in g for g, _ in out_on) and attrs(t_on) == attrs(t_off)
      and not any(l.startswith("CMD7b error") for l in lg_on),
      (sorted(set(attrs(t_on)) ^ set(attrs(t_off))), [l for l in lg_on if l.startswith("CMD7b")][:3]))

# ---------------------------------------------------------------- 2 inactive
print("--- 2 siege, form, engage, stale board, save the army: input back")
POS2 = dict(FAR_RIDER, **{"A1.14": (0, 35), "E1.3": (0, 300)})
res = []
for phase, kind, age, army in (("advance", "siege", 0, "attack"), ("form", "field", 0, "attack"),
                               ("engage", "field", 0, "attack"), ("advance", "field", 3, "attack"),
                               ("hold", "field", 0, "save the army"), ("hold", "field", 0, "pursue")):
    tc = Tac(phase, kind)
    tick(tc, st_at(100, POS2), army=army)
    s2 = st_at(100 + age, POS2)
    g, g0 = scr(tc, s2, "A1.14")
    res.append(g is g0 and g == engine("A1.14", s2))
tc = Tac("hold")
tick(tc, st_at(100, POS2))
g, g0 = scr(tc, st_at(100, POS2), "A1.14")
check("3 siege, phase form, engage, a board 3 ticks old, save the army and pursue: the engine group stays; hold: "
      "replaced", all(res) and g is not g0 and g["name"] == "Missiles screen A1.14", (res, g))

# ---------------------------------------------------------------- 3 slots
print("--- 3 slots: one per sector, main first, 50 m apart, line ends without enemy riders")
POS3 = dict(FAR_RIDER, **{"A1.10": (-80, -30), "A1.11": (80, -30), "A1.14": (0, -30),
                          "E1.2": (-80, 300), "E1.3": (0, 300), "E1.4": (80, 300)})
tc = Tac()
s3 = st_at(100, POS3)
tick(tc, s3, main="right")
sl = tc.board["skirm"]["slots"]
check("4 three members, main right, enemies in all sectors: one per sector, the main first in the log",
      sl == {"A1.11": "right", "A1.14": "centre", "A1.10": "left"} and
      "CMD7b: A1.11 screens right (slot 1 of 3)" in tc.logs, (sl, tc.logs))
POS3b = dict(POS3, **{"A1.15": (10, -30)})
tc = Tac()
s3b = st_at(100, POS3b)
tick(tc, s3b, main="right", power={"left": 1000, "centre": 1000, "right": 3000})
ga, gb = scr(tc, s3b, "A1.11")[0], scr(tc, s3b, "A1.15")[0]
check("5 a fourth member goes to the strongest enemy sector (right): 50 m apart, line 1 front + 35 m",
      tc.board["skirm"]["slots"].get("A1.15") == "right" and ga["to"] == [55.0, 35.0] and gb["to"] == [105.0, 35.0]
      and ga["name"] == "Missiles screen A1.11", (tc.board["skirm"]["slots"], ga["to"], gb["to"]))
POS3c = {k: v for k, v in POS3.items() if k != "E1.1"}
tc = Tac()
s3c = st_at(100, POS3c)
tick(tc, s3c, main="right")
gr, gl = scr(tc, s3c, "A1.11")[0], scr(tc, s3c, "A1.10")[0]
check("6 no enemy rider: the slots are the line ends (lat +-(half + 25 m), fwd +10 m) at once",
      gr["to"] == [125.0, 10.0] and gl["to"] == [-125.0, 10.0], (gr["to"], gl["to"]))

# ---------------------------------------------------------------- 4 pull back
print("--- 4 pull back by eta, floor, javelins, front again")
tc = Tac()
seen = []
for k in range(17):
    d = 153.5 - 4.5 * k
    s4 = st_at(100 + k, dict(FAR_RIDER, **{"A1.14": (0, 35), "E1.3": (0, 35 + d)}))
    tick(tc, s4)
    g = scr(tc, s4, "A1.14")[0]
    seen.append((d, state(tc, "A1.14"), g))
at140 = [x for x in seen if x[0] == 140.0][0]
first = next((x for x in seen if x[1] == "back"), None)
check("7 enemy foot closing 4.5 m/s at 140 m (way 15 s + 4): front, the screen move",
      at140[1] == "front" and at140[2]["name"] == "Missiles screen A1.14", at140[:2])
check("8 at the eta trigger (85.8 m at his run 3.2 m/s): 'Missiles back' at a run, 25 m behind A1.3",
      first is not None and 81.0 < first[0] <= 85.8 and first[2]["name"] == "Missiles back A1.14" and
      first[2].get("run") is True and first[2]["to"] == [0.0, -25.0] and
      any(l.startswith("CMD7b: A1.14 back behind A1.3 (E1.3 eta") for l in tc.logs), (first and first[:2], tc.logs[-2:]))
res = []
for d in (41, 40):
    tf = Tac()
    s4 = st_at(100, dict(FAR_RIDER, **{"A1.14": (0, -20), "E1.5": (0, -20 + d)}))
    tick(tf, s4)
    scr(tf, s4, "A1.14")
    res.append(state(tf, "A1.14"))
check("9 floor: slow axemen (2 m/s, eta beyond the way) at 41 m front, at 40 m back", res == ["front", "back"], res)
res = []
for uid, d in (("A1.14", 80), ("A1.10", 80), ("A1.10", 60)):
    tf = Tac()
    s4 = st_at(100, dict(FAR_RIDER, **{uid: (0, 35), "E1.3": (0, 35 + d)}))
    tick(tf, s4)
    g = scr(tf, s4, uid)[0]
    res.append((state(tf, uid), g["to"] if g["task"] == "move" else g["task"]))
check("10 javelin foot later and shallower: slingers back at 80 m, javelins front at 80 m, back at 60 m to 10 m behind",
      res[0][0] == "back" and res[1][0] == "front" and res[2] == ("back", [0.0, -10.0]), res)
res = []
for k in range(17):
    s4 = st_at(200 + k, dict(FAR_RIDER, **{"A1.14": (0, -25), "E1.3": (0, 185)}))
    tick(tc, s4)
    scr(tc, s4, "A1.14")
    res.append(state(tc, "A1.14"))
check("11 the enemy back beyond 200 m: back for 15 ticks, then front again", res[:15] == ["back"] * 15 and
      res[15] == "front", res)

# ---------------------------------------------------------------- 5 duel
print("--- 5 duel by the MD1 forecast")
res = []
for fc in ((0.6, 1.0), (1.7, 1.0), (1.3, 1.0)):
    MD.forecast = lambda tac, u, team, shots, _f=fc: _f
    tf = Tac()
    s5 = st_at(100, dict(FAR_RIDER, **{"A1.14": (0, 35), "E1.8": (0, 175)}))
    tick(tf, s5)
    res.append((scr(tf, s5, "A1.14", "E1.8"), state(tf, "A1.14"), tf.logs, tf.board["skirm"]["duel"].get("A1.14")))
MD.forecast = SAVE[4]
g = res[0][0][0]
check("12 forecast 0.6: duel target E1.8 (attack), board duel [E1.8, 0.6], log",
      g["task"] == "attack" and g["target"] == "E1.8" and g is not res[0][0][1] and res[0][3] == ["E1.8", 0.6] and
      "CMD7b: A1.14 duels E1.8 (forecast 0.6)" in res[0][2], (g, res[0][2]))
g = res[1][0][0]
check("13 forecast 1.7: avoid, 'Missiles back' out of his reach (range 150 + 10 m)",
      res[1][1] == "avoid" and g["name"] == "Missiles back A1.14" and g["to"][1] < 175 - 160 and
      "CMD7b: A1.14 avoids E1.8 (forecast 1.7)" in res[1][2], (res[1][1], g))
check("14 forecast 1.3: the engine pick stands", res[2][0][0] is res[2][0][1] and res[2][1] == "front", res[2][:2])

# ---------------------------------------------------------------- 6 javelins and state back
print("--- 6 javelins on one target, state back")
tf = Tac()
s6 = st_at(100, dict(FAR_RIDER, **{"A1.10": (-20, 35), "A1.16": (20, 35), "E1.6": (0, 140), "E1.7": (40, 135)}))
tick(tf, s6)
ga, gb = scr(tf, s6, "A1.10")[0], scr(tf, s6, "A1.16")[0]
check("15 two javelin units, an enemy elephant in range + 20 m: both on it (not the heavier foot)",
      ga.get("target") == "E1.6" and gb.get("target") == "E1.6", (ga, gb))
tf = Tac()
s6 = st_at(100, dict(FAR_RIDER, **{"A1.11": (-25, -25), "A1.14": (25, -25), "E1.3": (0, 90)}))
tick(tf, s6)
m = tf._cmd1["cmd7b"]
m["state"]["A1.11"], m["state"]["A1.14"] = ["back", 100], ["back", 100]
__import__("twai_overranks").CMD7D_ON = False   # CMD7d off: measures the old bows-only back spot (sling 25 m behind line)
ga, gb = scr(tf, s6, "A1.11", "E1.3")[0], scr(tf, s6, "A1.14", "E1.3")[0]
__import__("twai_overranks").CMD7D_ON = True
check("16 state back at the back spot: the bow shoots over the line, the sling only moves",
      ga["task"] == "attack" and ga["target"] == "E1.3" and gb["name"] == "Missiles back A1.14" and
      gb["to"] == [25.0, -25.0], (ga, gb))

# ---------------------------------------------------------------- 7 engage tier 6
print("--- 7 engage: CMD7a tier 6 duel")
MD.forecast = lambda tac, u, team, shots: (0.6, 1.0)
tf = Tac("engage")
POS7 = {"A1.14": (100, 20), "E1.4": (80, 60), "E1.8": (150, 160)}
picks = []
for k, ammo in ((0, 20), (1, 6)):
    s7 = st_at(100 + k, POS7, {"A1.14": {"ammo": ammo}})
    b = tick(tf, s7, main="right")
    CM7.update(tf, s7, b)
    r = CM7.pick(tf, s7, s7["by_id"]["A1.14"], s7["by_id"]["E1.4"], (130.0, 10.0),
                 [e for e in s7["units"] if e["side"] == "E"], None, C)
    picks.append(((r[0] or {}).get("id"), dict(tf._cmd1["cmd7"]["units"].get("A1.14") or {})))
tiers = CM7B.duel_tiers(tf, s7, s7["by_id"]["A1.14"], [s7["by_id"]["E1.8"]], ((1, []), (2, ["x"]), (3, ["y"])))
MD.forecast = SAVE[4]
check("17 engage: tier 6 duel between soften and main front (E1.8 over the main sector's E1.4, why 'duel right')",
      picks[0][0] == "E1.8" and picks[0][1].get("tier") == 6 and picks[0][1].get("why") == "duel right" and
      [t[0] for t in tiers] == [1, 2, 6, 3], (picks[0], [t[0] for t in tiers]))
check("18 ammunition 30 %: no tier 6 (the engine pick E1.4)", picks[1][0] == "E1.4" and picks[1][1].get("tier") == 4,
      picks[1])

# ---------------------------------------------------------------- 8 empty units
print("--- 8 empty units: reserve spot, free flank pool")
tf = Tac("engage")
POS8 = dict(FAR_RIDER, **{"A1.14": (0, -40), "E1.3": (0, 30), "E1.4": (80, 30)})
s8 = st_at(100, POS8, {"A1.14": {"ammo": 0}})
tick(tf, s8, lines={"focus": {"reserve": "left", "line2": "centre"}})
sp1 = CM7B.empty_spot(tf, s8, s8["by_id"]["A1.14"], (0.0, -110.0))
s8r = st_at(100, dict(POS8, **{"E1.1": (-80, -220)}), {"A1.14": {"ammo": 0}})
tick(tf, s8r, riders=("E1.1",), lines={"focus": {"reserve": "left", "line2": "centre"}})
sp2 = CM7B.empty_spot(tf, s8r, s8r["by_id"]["A1.14"], (0.0, -110.0))
check("19 empty: the fallback spot 110 m behind line 1 of the reserve focus (left); an unanswered rider there: input",
      sp1 == (-80.0, -110.0) and sp2 == (0.0, -110.0) and any("A1.14 empty, reserve spot left" in l for l in tf.logs),
      (sp1, sp2))
tick(tf, s8, missiles={"focus": "right"})
p1 = CM7B.empty_pool(tf, s8, s8["by_id"]["A1.14"], [s8["by_id"]["E1.3"], s8["by_id"]["E1.4"]], "missile")
s8r = st_at(100, dict(POS8, **{"E1.1": (100, 120)}), {"A1.14": {"ammo": 0}})
tick(tf, s8r, riders=("E1.1",), missiles={"focus": "right"})
p2 = CM7B.empty_pool(tf, s8r, s8r["by_id"]["A1.14"], [s8r["by_id"]["E1.3"], s8r["by_id"]["E1.4"]], "missile")
p3 = CM7B.empty_pool(tf, s8, s8["by_id"]["A1.14"], [s8["by_id"]["E1.3"]], "shooter")
check("20 free flank pool: the CMD7a focus sector first; an enemy near an unanswered rider dropped (empty pool); "
      "other kinds untouched", [e["id"] for e in p1] == ["E1.4"] and p2 == [] and [e["id"] for e in p3] == ["E1.3"],
      (p1, p2, p3))

# ---------------------------------------------------------------- 9 ML1 rule 3 relaxed
print("--- 9 ML1 rule 3 relaxed while the rider is answered")


def relax(dist, ticks, ux=0.0, extra=None):
    tf = Tac("hold")
    tf.__dict__["_cmd5"] = {"loans": {"A1.3": {"to": "A1.14"}}}   # a CMD5 loan to the unit answers the rider
    out = None
    for k in range(ticks):
        pos = dict({"A1.14": (ux, 35), "E1.1": (ux, 35 + dist)}, **(extra or {}))
        s9 = st_at(100 + k, pos)
        tick(tf, s9)
        cav = [s9["by_id"][r] for r in ("E1.1", "E1.9") if r in s9["by_id"]]
        out = CM7B.ml1_cav(tf, s9, s9["by_id"]["A1.14"], (ux, 35.0), cav)
    return [e["id"] for e in out], tf


r3, tf3 = relax(240, 3)
check("21 E1.1 answered at 240 m for 3 ticks: dropped from ML1's rider list, board relax, log",
      r3 == [] and tf3.board["skirm"]["relax"] == {"A1.14": ["E1.1"]} and
      "CMD7b: ML1 rule 3 relaxed for A1.14: E1.1 answered (240 m)" in tf3.logs, (r3, tf3.logs))
r2, _ = relax(240, 2)
r60, _ = relax(60, 3)
check("22 two ticks only, or 60 m away (under 40 m + 7.5 m/s x (way + 2 + 5)): kept", r2 == ["E1.1"] and
      r60 == ["E1.1"], (r2, r60))
rf, _ = relax(240, 3, ux=200.0, extra={"E1.9": (200, 140)})
ri, _ = relax(240, 3, extra={"E1.9": (0, 140)})
check("23 open flank (beyond the line end, a rider within 120 m): the full list; inside the line E1.1 dropped",
      rf == ["E1.1", "E1.9"] and ri == ["E1.9"], (rf, ri))

# ---------------------------------------------------------------- 10 logs, errors, board
print("--- 10 one line per key per 30 ticks, one error, board")
MD.forecast = lambda tac, u, team, shots: (0.6, 1.0)
tf = Tac()
for k in range(41):
    s10 = st_at(100 + k, dict(FAR_RIDER, **{"A1.14": (0, 35), "E1.8": (0, 175)}))
    tick(tf, s10)
    scr(tf, s10, "A1.14", "E1.8")
MD.forecast = SAVE[4]
duel_lines = [l for l in tf.logs if "duels E1.8" in l]
bad = dict(s10["by_id"]["A1.14"])
del bad["x"]
gs = [engine("A1.14", s10)]
before = list(gs)
CM7B.screen(tf, s10, bad, gs, [], None, C, FWD, LAT)
CM7B.screen(tf, s10, bad, gs, [], None, C, FWD, LAT)
sp = CM7B.empty_spot(tf, s10, bad, (1.0, 2.0))
check("24 duel line at ticks 0 and 30 only; a broken unit: input back, one 'CMD7b error'; board['skirm'] keys",
      len(duel_lines) == 2 and gs == before and sp == (1.0, 2.0) and
      len([l for l in tf.logs if l.startswith("CMD7b error")]) == 1 and
      sorted(tf.board["skirm"]) == ["asks", "duel", "relax", "slots", "state"], (duel_lines, tf.logs[-3:]))

CM7B.CMD7B_ON, CM7.CMD7A_ON, CMD.CMD1_ON, T.H1_ON, MD.forecast, ML.ML1B_ON = SAVE
print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
