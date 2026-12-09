"""test_twai_mtp1.py - MTP1 (owner decisions 06.12., twai_missiletarget.py): missile riders first after contact (not
over CMD7a's relieve tier), his general a little in every missile pick, missile foot never out of cover (MS1 without a
threat). Hand-built CMD1 boards and a small fake tactician for CMD7a (as test_twai_cmd7), the real Tactician for the
engine picks, MS1 and the full step. Positions in metres, the line faces +z from the anchor (0, 0), +x is the right.
Start: python twai_dev\\tests\\test_twai_mtp1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import math
import os

import twai_cmdmiss as CM7
import twai_command as CMD
import twai_escortleash as ML
import twai_mcover as MC
import twai_missiletarget as MT
import twai_missiletype as MTY
import twai_skirmcav as SK
import twai_startplan as SP
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SAVE = (MT.MTP1_ON, CM7.CMD7A_ON, CMD.CMD1_ON, ML.ML1_ON, T.H1_ON)
MT.MTP1_ON = CM7.CMD7A_ON = CMD.CMD1_ON = ML.ML1_ON = True   # pinned on, restored at the end
T.H1_ON = False   # the stub H1 below stands in for tac.h1
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


# ---------------------------------------------------------------- fake tactician and hand boards (as test_twai_cmd7)
class Tac:
    def __init__(self):
        self.anchor, self.face, self.phase = (0.0, 0.0), (0.0, 300.0), "engage"
        self.battle, self.siege, self.db, self.board, self.logs = {"kind": "field"}, False, DB, None, []
        self.roles = {}
        self.__dict__["_cmd1"] = {}

    def log(self, s):
        self.logs.append(s)

    @staticmethod
    def alive(u):
        return u["men"] > 0 and not u.get("routing")

    def eff_role(self, u):
        return self.db.role_of(u)

    def axes(self):
        return (0.0, 1.0), (1.0, 0.0)

    def siege_known_def(self):
        return self.siege

    siege_known_att = siege_def = siege_att = lambda self: False


TYPES = {"A1.2": "Rom_Principes_Early_Allied", "A1.3": "Rom_Principes_Early_Allied", "A1.4": "Rom_Principes_Early_Allied",
         "A1.10": "Rom_Velites", "E1.2": "Gal_Shortswordsmen", "E1.3": "Gal_Shortswordsmen",
         "E1.5": "Gal_Shortswordsmen", "E1.7": "AOR_9_Campanian_Cav"}
BASE = {"A1.2": (-80, 0), "A1.3": (0, 0), "A1.4": (80, 0), "A1.10": (-140, 20), "E1.3": (-80, 22), "E1.5": (-110, 50),
        "E1.2": (0, 20), "E1.7": (-140, 100)}   # E1.7: an enemy missile rider 80 m from A1.10 (Velites throw 90 m)
SEC = {"A1.2": "left", "A1.3": "centre", "A1.4": "right", "A1.10": "left", "E1.2": "centre", "E1.3": "left",
       "E1.5": "centre", "E1.7": "left"}
L1, MIS = ("A1.2", "A1.3", "A1.4"), ("A1.10",)
LEFT, C = (-130.0, 10.0), (0.0, 0.0)


def unit(uid, x, z, **kw):
    typ = TYPES[uid]
    r = DB.role_of({"type": typ})
    u = {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if T.is_cav(r) else "ranged" if T.is_missile(r)
         else "inf", "x": float(x), "z": float(z), "men": 100, "routing": False, "visible": True,
         "ammo": ((DB.get(typ) or {}).get("missile") or {}).get("ammo") if uid in MIS else None}
    u.update(kw)
    return u


def st_at(tick, pos=None):
    us = [unit(k, x, z) for k, (x, z) in dict(BASE if pos is None else pos).items()]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}}


def sec(s, cls="even", contact=0, ratio=1.0):
    own = [u for u in L1 + MIS if SEC[u] == s]
    return {"own": own, "enemy": [e for e in SEC if e[0] == "E" and SEC[e] == s], "routing": [], "hidden": [],
            "ratio": ratio, "cls": cls, "cls_stable": cls, "contact": contact, "lost": 0, "free_riders": []}


def board(tick, left=None):
    return {"tick": tick, "band": [-40, 40],
            "sectors": {"left": left or sec("left"), "centre": sec("centre"), "right": sec("right")},
            "formations": {"line1": {"members": list(L1), "units": {u: {"sector": SEC[u]} for u in L1}},
                           "missiles": {"members": list(MIS), "units": {u: {"sector": SEC[u]} for u in MIS}}},
            "goal": {"army": "hold", "main": "right", "sectors": {"left": "hold", "centre": "pin", "right": "break"},
                     "formations": {}}, "tasks": []}


def primed(weak, pos=None):
    tac = Tac()
    for k in range(11):
        b = board(100 + k, sec("left", "weak", 1, 0.55) if weak else None)
        tac.board = b
        CM7.update(tac, st_at(100 + k, pos), b)
    return tac


def rf(tac, st, t, spot=LEFT):
    foes = [e for e in st["units"] if e["side"] == "E"]
    return MT.rider_first(tac, st, st["by_id"]["A1.10"], st["by_id"].get(t), spot, foes, None, C)


def tid(x):
    return (x[0] if isinstance(x, tuple) else x or {}).get("id") if (x[0] if isinstance(x, tuple) else x) else None


print("--- 1 switch and constants")
check("1 MTP1_ON default True (owner 06.12. new switches on), general bonus 40 m below the plan's 90 m",
      SAVE[0] is True and MT.MTP1_GEN_M == 40.0 and MT.MTP1_GEN_M < SP.HUNT_MISSILE_M, (SAVE[0], MT.MTP1_GEN_M))

print("--- 2 decision 1: missile riders first after contact, not over CMD7a's relieve tier")
st = st_at(111)
tw = primed(True)
r_w = rf(tw, st, "E1.5")
check("2 weak left, A1.2 in melee with E1.3: CMD7a's tier 1 is open, the engine pick E1.5 stays (no rider swap)",
      CM7.relieve_open(tw, st, st["by_id"]["A1.10"], LEFT, [e for e in st["units"] if e["side"] == "E"], None, C)
      and tid(r_w) == "E1.5", tid(r_w))
te = primed(False)
r_e = rf(te, st, "E1.5")
check("3 even left: no relieve target, the free missile rider E1.7 80 m away in range becomes the engine pick",
      tid(r_e) == "E1.7" and any(l.startswith("MTP1: A1.10 shoots the missile rider E1.7") for l in te.logs),
      (tid(r_e), te.logs[-2:]))
foes = [e for e in st["units"] if e["side"] == "E"]
p_e = CM7.pick(te, st, st["by_id"]["A1.10"], r_e, LEFT, foes, None, C)
rec = (te.__dict__["_cmd1"]["cmd7"].get("units") or {}).get("A1.10") or {}   # the hooks' record of this tick
check("4 CMD7a keeps the swapped rider above its tiers (tier 4 'enemy missile rider')",
      tid(p_e) == "E1.7" and rec.get("tier") == 4 and rec.get("why") == "enemy missile rider", (tid(p_e), rec))
far = dict(BASE, **{"E1.7": (-140, 125)})   # 105 m: beyond 90 + 10
bound = dict(BASE, **{"E1.7": (-90, 25)})    # 10 m from A1.2: in melee with own men
st_far, st_bd = st_at(111, far), st_at(111, bound)
check("5 a rider out of range (105 m) or in melee with own A1.2 is not swapped in",
      tid(rf(primed(False, far), st_far, "E1.5")) == "E1.5" and tid(rf(primed(False, bound), st_bd, "E1.5")) == "E1.5")
MT.MTP1_ON = False
r_off = rf(primed(False), st, "E1.5")
fl_off = MT.skip_flank(primed(False), st, st["by_id"]["A1.10"], foes, None)
MT.MTP1_ON = True
fl_on = MT.skip_flank(te, st, st["by_id"]["A1.10"], foes, None)
te.free_job = {"A1.10": ("E1.3", 100)}
fl_job = MT.skip_flank(te, st, st["by_id"]["A1.10"], foes, None)
check("6 Z13z7 entry: a rider in range blocks a new flank shot, a running flank job goes on; off: no change at all",
      tid(r_off) == "E1.5" and fl_off is False and fl_on is True and fl_job is False, (tid(r_off), fl_off, fl_on, fl_job))

print("--- 3 decision 1 end to end: Tactician.step, MS1 and ML1 after the pick")
TYPES1 = {"A1.1": "Rom_General", "A1.2": "Rom_Principes_Early_Allied", "A1.3": "Rom_Principes_Early_Allied",
          "A1.4": "Rom_Principes_Early_Allied", "A1.8": "GAR_Gre_Local_Archers", "E1.2": "Gal_Shortswordsmen",
          "E1.3": "Gal_Shortswordsmen", "E1.5": "Gal_Shortswordsmen", "E1.7": "AOR_9_Campanian_Cav"}
ROLES1 = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.8": "missile"}
POS1 = {"A1.1": (0, -80), "A1.2": (-60, 0), "A1.3": (0, 0), "A1.4": (60, 0), "A1.8": (70, -25),
        "E1.2": (-60, 22), "E1.3": (0, 22), "E1.5": (60, 22), "E1.7": (150, 100)}   # E1.7 128 m from A1.8 (155 m)


class H1:
    def score(self, uid):
        return None

    level = score

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def run(ticks=6, pos=None, types=None, roles=None, phase="engage"):
    pos, types, roles = pos or POS1, types or TYPES1, roles or ROLES1
    lg = []
    tt = T.Tactician(DB, log=lg.append)
    tt.anchor, tt.face, tt.front_ref = (0.0, 0.0), (0.0, 300.0), None
    tt.plan, tt.roles = {"intent": "x", "posture": "defend"}, dict(roles)
    tt.phase, tt.phase_since, tt.battle = phase, 0, {"kind": "field", "ai": "attacker"}
    tt.init_men = {k: 100 for k in pos}
    tt.gabil.avail, tt.gabil.known, tt.h1 = {}, True, H1()
    out = []
    for k in range(ticks):
        us = []
        for uid, (x, z) in pos.items():
            r = DB.role_of({"type": types[uid]})
            us.append({"id": uid, "side": uid[0], "type": types[uid], "kind": "cav" if T.is_cav(r) else "ranged"
                       if T.is_missile(r) else "inf", "x": float(x), "z": float(z), "bearing": 0.0 if uid[0] == "A"
                       else 180.0, "men": 100, "routing": False, "moving": False, "visible": True,
                       "ammo": 10 if r in ("missile_inf", "javelin_inf", "missile_cav") else None,
                       "general": uid.endswith(".1"), "width": None, "hidden": False, "under_fire": False,
                       "range": None, "idle": False, "ctl": True, "spear": False})
        tt.step({"tick": 300 + k, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}})
        out.append((json.dumps(tt.last_groups, sort_keys=True, default=str), json.dumps(tt.notes, sort_keys=True)))
    return tt, out, lg


def grp(tt, uid):
    return next((g for g in tt.last_groups if uid in g["units"]), None)


t_on, out_on, lg_on = run()
g_on = grp(t_on, "A1.8")
MT.MTP1_ON = False
t_off, out_off, lg_off = run()
g_off = grp(t_off, "A1.8")
MT.MTP1_ON = True
check("7 on: after MS1 and ML1 the archers A1.8 (36 m beside A1.4) still shoot the missile rider E1.7 128 m away",
      g_on is not None and g_on.get("task") == "attack" and g_on.get("target") == "E1.7", g_on)
check("8 off: the archers shoot a foot unit in melee with line 1 (today's engine)",
      g_off is not None and g_off.get("target") in ("E1.2", "E1.3", "E1.5"), g_off)

print("--- 4 decision 2: his general a little in every missile pick")
tg = T.Tactician(DB, log=lambda s: None)
vel = {"id": "A1.10", "side": "A", "type": "Rom_Velites", "kind": "ranged", "x": 0.0, "z": 0.0, "men": 100, "ammo": 6}
gen = lambda z, gid="E1.1": {"id": gid, "side": "E", "type": "Rom_General", "kind": "cav", "x": 0.0, "z": float(z),  # noqa: E731
                            "men": 50, "general": True, "visible": True, "routing": False}
MTY.MTY1_ON = False   # MTY1 adds its own lead for foot shooters (test_twai_mty1): pinned off for 9 and 10
m_in, m_out, m_foot = MT.general_m(tg, vel, gen(95)), MT.general_m(tg, vel, gen(120)), MT.general_m(
    tg, vel, dict(gen(60), id="E1.4", general=False, type="Gal_Shortswordsmen"))
check("9 general_m: 40 m for his general 95 m away (Velites 90 + 10), 0 at 120 m, 0 for a foot unit",
      (m_in, m_out, m_foot) == (40.0, 0.0, 0.0), (m_in, m_out, m_foot))
SP.state(tg)["hunt"] = "none"
f_none = SP.missile_focus_m(tg, vel, gen(95))
SP.state(tg)["hunt"] = "missiles"
f_hunt = SP.missile_focus_m(tg, vel, gen(95))
MT.MTP1_ON = False
f_hunt_off = SP.missile_focus_m(tg, vel, gen(95))
SP.state(tg)["hunt"] = "none"
f_none_off = SP.missile_focus_m(tg, vel, gen(95))
MT.MTP1_ON = True
check("10 missile_focus_m: +40 without the start plan's hunt, hunt 'missiles' stays 90 (no stacking)",
      f_none - f_none_off == 40.0 and f_hunt == f_hunt_off and f_hunt - f_none_off == SP.HUNT_MISSILE_M,
      (f_none, f_none_off, f_hunt, f_hunt_off))
MTY.MTY1_ON = True
TYPES2 = {"A1.1": "Rom_General", "A1.2": "Rom_Principes_Early_Allied", "A1.3": "Rom_Principes_Early_Allied",
          "A1.8": "GAR_Gre_Local_Archers", "E1.1": "Rom_General", "E1.4": "Gal_Shortswordsmen"}
ROLES2 = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.8": "missile"}
POS2 = {"A1.1": (0, -80), "A1.2": (-30, 0), "A1.3": (30, 0), "A1.8": (0, -10), "E1.1": (20, 110), "E1.4": (-10, 85)}
tp_on = run(2, POS2, TYPES2, ROLES2, "hold")[0]
MT.MTP1_ON = False
tp_off = run(2, POS2, TYPES2, ROLES2, "hold")[0]
MT.MTP1_ON = True
gp_on, gp_off = grp(tp_on, "A1.8"), grp(tp_off, "A1.8")
check("11 before contact: the archers take his general 121 m away over foot 95 m away; off: the foot unit",
      (gp_on or {}).get("target") == "E1.1" and (gp_off or {}).get("target") == "E1.4", (gp_on, gp_off))
cam = {"id": "A1.5", "side": "A", "type": "AOR_9_Campanian_Cav", "kind": "cav", "x": 0.0, "z": 0.0, "men": 60, "ammo": 5}
equ = dict(cam, id="A1.6", type="Rom_Equites", ammo=None)
SP.state(tg)["hunt"] = "none"
v_cam, v_equ = SP.focus_bonus(tg, cam, gen(80), []), SP.focus_bonus(tg, equ, gen(80), [])
SP.state(tg)["hunt"] = "missiles"
v_hunt = SP.focus_bonus(tg, cam, gen(80), [])
SP.state(tg)["hunt"] = "none"
check("12 hammer pick (focus_bonus): a missile rider in range values his general 40 x 0.15 = 6 more, a shock rider "
      "0, hunt 'missiles' only its 45", abs(v_cam - 6.0) < 1e-9 and v_equ == 0.0 and v_hunt == SP.HUNT_HAMMER,
      (v_cam, v_equ, v_hunt))
foot = {"id": "E1.4", "side": "E", "type": "Gal_Shortswordsmen", "kind": "inf", "x": 0.0, "z": 50.0, "men": 100,
        "visible": True, "routing": False}
sts = {"tick": 1, "units": [cam, gen(70), foot], "by_id": {}}
sts["by_id"] = {u["id"]: u for u in sts["units"]}
cam["range"] = 85.0
k_on = SK.SkirmCav.target(cam, None, {"on_target_lost": "nearest"}, [gen(70), foot], sts)
MT.MTP1_ON = False
k_off = SK.SkirmCav.target(cam, None, {"on_target_lost": "nearest"}, [gen(70), foot], sts)
MT.MTP1_ON = True
check("13 SK1 fallback pick: his general 70 m away over foot 50 m away; off: the nearest",
      (k_on or {}).get("id") == "E1.1" and (k_off or {}).get("id") == "E1.4", (k_on, k_off))

print("--- 5 decision 3: never out of cover (MS1 without a threat)")
SPEAR, SWORD, CAV, GEN, JAV = "Rom_Hastati", "Gal_Shortswordsmen", "Rom_Equites", "Rom_General", "Rom_Velites"


def munit(uid, typ, x, z, men=150):
    role = DB.role_of({"type": typ})
    return {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if T.is_cav(role) else "ranged" if T.is_missile(role)
            else "inf", "x": float(x), "z": float(z), "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men,
            "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1", "width": 40.0,
            "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def army(extra=(), x10=0.0, z10=-20.0):
    return [munit("A1.1", GEN, 0, -90, 100), munit("A1.2", SPEAR, -60, 0), munit("A1.3", SWORD, 0, 0),
            munit("A1.4", SWORD, 60, 0), munit("A1.8", SPEAR, 0, -30), munit("A1.10", JAV, x10, z10, 80)] + list(extra)


def slot(x, z):
    return {"name": "Missiles", "units": ["A1.10"], "task": "move", "to": [x, z], "shape": "free",
            "positions": [{"unit": "A1.10", "x": x, "z": z}], "face": [x, z + 300], "run": False}


def lines(mg):
    return [{"name": "Line 1", "units": ["A1.2", "A1.3", "A1.4"], "task": "move", "to": [0, 0], "shape": "line",
             "face": [0, 300]}, {"name": "Line 2", "units": ["A1.8"], "task": "move", "to": [0, -30], "shape": "line",
                                 "face": [0, 270]}, mg]


def cov(us, mg, tick=60, t=None, logs=None, phase="hold"):
    logs = [] if logs is None else logs
    st_ = {"tick": tick, "units": [dict(u) for u in us], "buildings": {}, "phase": "battle"}
    st_["by_id"] = {u["id"]: u for u in st_["units"]}
    if t is None:
        t = T.Tactician(DB, log=logs.append)
        t.phase, t.phase_since, t.plan = phase, 0, {"intent": "x", "posture": "defend"}
        t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.8": "line2",
                   "A1.10": "missile"}
        t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
        t.init_men, t.notes = {u["id"]: u["men"] for u in us}, {}
    t.tick = tick
    gs = [dict(g, units=list(g["units"])) for g in lines(mg)]
    MC.cover_groups(t, st_, gs, t.foes(st_))
    return t, {u: g for g in gs for u in g["units"]}, logs


FAR = [munit("E1.1", SWORD, 0, 600)]   # no threat: his foot 600 m away, no cavalry
t5, o5, lg5 = cov(army(FAR), slot(200.0, 40.0))
g5 = o5.get("A1.10") or {}
p5 = tuple(g5.get("to") or (0, 0))
check("14 a slot 200 m right of the line (A1.4 145 m away), no threat: 'Missiles covered MTP1 A1.10' 55 m from A1.4",
      g5.get("name") == "Missiles covered MTP1 A1.10" and abs(d(p5, (60, 0)) - (MC.MC_COVER_M - MT.MTP1_COVER_PAD_M)) < 0.01
      and any(l.startswith("MTP1: A1.10 has no own foot within 70 m") for l in lg5), (g5, lg5[-2:]))
_, o6, _ = cov(army(FAR), slot(30.0, 40.0))
MT.MTP1_ON = False
_, o6b, _ = cov(army(FAR), slot(200.0, 40.0))
MT.MTP1_ON = True
check("15 a covered slot (A1.3 50 m) stays 'Missiles'; off: the uncovered slot stays as before",
      (o6.get("A1.10") or {}).get("name") == "Missiles" and (o6b.get("A1.10") or {}).get("to") == [200.0, 40.0],
      (o6.get("A1.10"), o6b.get("A1.10")))
_, o7, lg7 = cov(army(FAR, z10=-20.0), {"name": "Missiles A1.10", "units": ["A1.10"], "task": "attack",
                                        "target": "E1.1", "keep_range_m": 70, "run": True}, phase="advance")
g7 = o7.get("A1.10") or {}
check("16 an attack on E1.1 600 m away: ML1 clamps the firing place to 90 m ahead, MTP1 then keeps it 55 m from A1.3, "
      "facing the target, at a run", g7.get("name") == "Missiles covered MTP1 A1.10" and abs(g7["to"][1] - 55.0) < 0.01
      and g7.get("face") == [0.0, 600.0] and g7.get("run") is True and any("ML1: A1.10 firing place clamped" in l
                                                                          for l in lg7), (g7, lg7[-3:]))
t8, o8a, _ = cov(army(FAR), slot(0.0, 80.0), tick=60)
_, o8b, _ = cov(army(FAR), slot(0.0, 65.0), tick=61, t=t8)
_, o8c, _ = cov(army(FAR), slot(0.0, 65.0), tick=61 + MT.MTP1_HOLD_S, t=t8)
_, o8d, _ = cov(army(FAR), slot(0.0, 55.0), tick=62 + MT.MTP1_HOLD_S, t=t8)
check("17 hysteresis: 80 m on; 65 m 1 s and %d s later still on (off only below 60 m); 55 m: the slot again"
      % MT.MTP1_HOLD_S, [(o.get("A1.10") or {}).get("name") for o in (o8a, o8b, o8c, o8d)] ==
      ["Missiles covered MTP1 A1.10"] * 3 + ["Missiles"], [(o.get("A1.10") or {}).get("name") for o in (o8a, o8b, o8c, o8d)])
RIDER = [munit("E1.5", CAV, 200, 300), munit("E1.1", SWORD, 0, 600)]
_, o9, lg9 = cov(army(RIDER), slot(0.0, 80.0))
check("18 ML1 holds: free cavalry E1.5 within 400 m, a slot 80 m ahead: ML1 rule 3 'Missiles covered A1.10' behind "
      "the foot, line 2 A1.8 stays in its line, MTP1 not involved",
      (o9.get("A1.10") or {}).get("name") == "Missiles covered A1.10" and (o9.get("A1.8") or {}).get("name") == "Line 2"
      and not any(l.startswith("MTP1") for l in lg9), (o9.get("A1.10"), o9.get("A1.8")))
MEL = [munit("E1.1", SWORD, 200, 50)]   # a lone enemy foot unit in melee with the javelins far out
_, o10, lg10 = cov(army(MEL, x10=200.0, z10=40.0), {"name": "Missiles A1.10", "units": ["A1.10"], "task": "attack",
                                                    "target": "E1.1", "keep_range_m": 70})
check("19 a threat at the firing place (enemy foot within 90 m) stays MS1's case: no MTP1 group",
      not (o10.get("A1.10") or {}).get("name", "").startswith("Missiles covered MTP1"), o10.get("A1.10"))
_, o11, _ = cov(army(FAR), slot(200.0, 40.0), phase="pursuit")
check("20 phase pursuit (MS1 off): the slot stays", (o11.get("A1.10") or {}).get("to") == [200.0, 40.0], o11.get("A1.10"))

print("--- 6 full step on and off")
keep = (MT.rider_first, MT.skip_flank, MT.general_m, MT.general_v, MT.cover)
MT.MTP1_ON = False
_, out_a, lg_a = run(8)
MT.MTP1_ON = True
MT.rider_first, MT.skip_flank = (lambda tac, st, u, t, *a: t), (lambda *a: False)
MT.general_m = MT.general_v = (lambda *a, **k: 0.0)
MT.cover = lambda *a, **k: False
_, out_b, _ = run(8)
MT.rider_first, MT.skip_flank, MT.general_m, MT.general_v, MT.cover = keep
check("21 off: 8 Tactician.step ticks give the same groups and notes as the hooks taken out (today's code)",
      out_a == out_b, [k for k in range(len(out_a)) if out_a[k] != out_b[k]])
tt_on, out_c, lg_c = run(8)
check("22 on: 8 ticks without an error line, groups every tick, the state lives in tac._mtp1 only",
      not any("error" in l for l in lg_c + lg_on) and all(o[0] != "[]" for o in out_c) and "_mtp1" in vars(tt_on),
      [l for l in lg_c if "error" in l][:3])

# fix 06.12.: MS3 keeps a missile rider target only in range (no walk after a kiting rider, out of cover)
MT.MTP1_ON = True
tk, sk = primed(False), st_at(120)
a10, e17 = sk["by_id"]["A1.10"], dict(sk["by_id"]["E1.7"])
far = dict(e17, x=a10["x"] - 140.0, z=a10["z"] + 120.0)   # about 184 m: beyond the 90 m javelin range + 10
check("23 kite: a kept missile rider in range stays, one beyond range + pad is dropped, foot targets never",
      MT.kite(tk, a10, e17, None) is False and MT.kite(tk, a10, far, None) is True
      and MT.kite(tk, a10, dict(sk["by_id"]["E1.5"], x=far["x"], z=far["z"]), None) is False,
      (MT._d(MT._p(a10), MT._p(e17)), MT._d(MT._p(a10), MT._p(far))))
MT.MTP1_KITE_ON = False
check("24 kite switch off: nothing is dropped", MT.kite(tk, a10, far, None) is False)
MT.MTP1_KITE_ON = True
MT.MTP1_ON, CM7.CMD7A_ON, CMD.CMD1_ON, ML.ML1_ON, T.H1_ON = SAVE
print("%d checks, %d failed" % (N[0], len(fails)))
print("RESULT mtp1: %s" % ("OK" if not fails else "%d FAILED" % len(fails)))
raise SystemExit(len(fails))
