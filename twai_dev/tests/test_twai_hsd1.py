"""test_twai_hsd1.py - HSD1 (twai_planside.py): the attack anchor of TR1 stays in front of the army, the default plan
faces his centre and every hammer gets the wing it stands on (game test 06.12., battle 2: 9 minute stand-off).
Synthetic situations (positions in metres, a synthetic game grid like test_twai_tr1.py, types from twai_units.json).
Start: python twai_dev\\tests\\test_twai_hsd1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_command as CMD
import twai_localplan as LP
import twai_mapfiles as M
import twai_planside as HSD
import twai_position as TP
import twai_tactics as T
import twai_terrainmap as TM
import twai_terraintac as TT

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.8": ("Rom_Hastati_Early_Allied", "inf"), "A1.10": ("Rom_Principes_Early_Allied", "inf"),
         "A1.5": ("Gre_Royal_Cav", "cav"), "A1.6": ("Gre_Royal_Cav", "cav"), "A1.7": ("Gre_Royal_Cav", "cav"),
         "A1.9": ("3c_Sas_Armoured_Indian_War_Elephants", "other"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("AOR_10_Greek_Colonist_Levies", "inf"),
         "E1.3": ("AOR_10_Greek_Colonist_Levies", "inf"), "E1.4": ("AOR_10_Greek_Colonist_Levies", "inf"),
         "E1.5": ("AOR_10_Greek_Colonist_Levies", "inf")}
FIELD = {"kind": "field", "ai": "defender", "battle_type": "land_normal"}
EFF = {"stat": {"forest": {"stat_speed": 0.33}}, "move": {"cavalry": {"forest": 0.33, "grass": 1.0},
                                                       "inf_melee": {"forest": 0.7}},
       "enum": {0: ["forest"], 1: ["grass"]}, "from": {}, "packs": [], "height": {}}   # ground codes as test_twai_tr1


def unit(uid, x, z, men=150, width=30.0):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 180.0 if uid[0] == "E" else 0.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": width, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, us):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "caps": None, "phase": "battle", "last_seq": None}


def tactician(logs, game=None):
    t = T.Tactician(DB, log=logs.append)
    t.battle = dict(FIELD)
    t.gabil.avail = {}
    t.gabil.known = True
    t._tr1_eff = EFF
    if game is not None:
        t.tr1_game = game
    return t


def grid(hills, forest=None):
    """Synthetic game grid x = -500 + 5 ix, z = 500 - 5 iy (as test_twai_tr1.py); hills (x, z, h, sigma)."""
    n, cell = 200, 5.0
    hv, wv, gv = [], [], []
    for iy in range(n):
        for ix in range(n):
            x, z = -500 + cell * (ix + 0.5), 500 - cell * (iy + 0.5)
            hv.append(sum(h * math.exp(-(((x - hx) ** 2 + (z - hz) ** 2) / s ** 2)) for hx, hz, h, s in hills))
            wv.append(-1000.0)
            gv.append(0 if forest and forest(x, z) else 1)
    tile = M.TileTerrain(M.Grid(n, n, hv), M.Grid(n, n, wv), M.Grid(n, n, gv, 1.0), None, cell)
    return tile, {"x0": -500.0, "z0": 500.0, "rot": 0.0, "cell": cell, "dh": 0.0}


LINE = [unit("A1.2", -60, -300), unit("A1.3", -20, -300), unit("A1.4", 20, -300), unit("A1.8", 60, -300)]
HIS = [unit(k, x, 300) for k, x in (("E1.2", -60), ("E1.3", -20), ("E1.4", 20), ("E1.5", 60))]
ROLES = [{"unit": u["id"], "role": "line1"} for u in LINE]


def tr1(game, posture, on=True):
    """TR1 default anchor of the base anchor 30 m in front of the own centre (the default plan's call)."""
    logs = []
    t = tactician(logs, game)
    st = scene(5, [unit("A1.1", 0, -380)] + LINE + HIS)
    TM.update(t, st)
    mc = T.centroid(T.pos(u) for u in t.own(st))
    fc = T.centroid(T.pos(e) for e in t.foes(st))
    fwd = T.norm(fc[0] - mc[0], fc[1] - mc[1])
    base = T.add(mc, fwd, 30.0)
    old = HSD.HSD1_ON
    HSD.HSD1_ON = on
    try:
        t.__dict__.pop("_tr1_anchor", None)
        a = TT.default_anchor(t, st, base, fwd, posture, ROLES)
    finally:
        HSD.HSD1_ON = old
    lat = (fwd[1], -fwd[0])
    return a, (a[0] - base[0]) * lat[0] + (a[1] - base[1]) * lat[1], logs, t


# --- 1. (a) TR1 sideways cap: a hill 220 m beside the centre line (the game case: 264 m)
FAR = grid([(220.0, -290.0, 20.0, 60.0)])
a1, off1, logs1, t1 = tr1(FAR, "attack")
cap1 = HSD.lat_cap("attack", t1.__dict__["_tr1_anchor"]["hw"])
check("1 attack: TR1 does not move the anchor to the hill 220 m sideways (within the cap)", abs(off1) <= cap1 + 1e-6,
      (a1, off1, cap1))
hl = [s for s in logs1 if s.startswith("HSD1:")]
check("2 attack: one HSD1 cap line names the skipped hill", len(hl) == 1 and "skipped" in hl[0], hl)
a2, off2, logs2, _t = tr1(FAR, "defend")
check("3 defend: the cap is attack only, TR1 still takes the hill sideways", off2 > 150 and not any(
    s.startswith("HSD1:") for s in logs2), (a2, off2))
a3, off3, logs3, _t = tr1(FAR, "attack", on=False)
check("4 switch off: the old sideways jump to the hill comes back", off3 > 150 and not any(
    s.startswith("HSD1:") for s in logs3), (a3, off3))
NEAR = grid([(90.0, -290.0, 20.0, 60.0)])
a4, off4, logs4, _t = tr1(NEAR, "attack")
check("5 attack: a hill inside the cap is still taken (high ground stays a TR1 choice)",
      40 < off4 <= HSD.lat_cap("attack", _t.__dict__["_tr1_anchor"]["hw"]) and "high ground" in "".join(logs4), (a4, off4))
check("6 lat_cap: attack half line + margin, defend none",
      HSD.lat_cap("attack", 69.0) == 69.0 + HSD.HSD1_LAT_MARGIN_M and HSD.lat_cap("defend", 69.0) is None)
check("7 beyond: sideways of the base along lat only (forward does not count)",
      HSD.beyond(100.0, (0, 0), (1, 0), (101, 0)) and not HSD.beyond(100.0, (0, 0), (1, 0), (99, 400))
      and not HSD.beyond(None, (0, 0), (1, 0), (900, 0)))
# flank shift on top of the high ground: a ridge to the right, forest on it beyond the line end: the total stays in the cap
FL = grid([(float(x), -290.0, 6.0, 40.0) for x in range(40, 340, 20)], forest=lambda x, z: x >= 250 and -420 <= z <= -160)
a5, off5, logs5, t5 = tr1(FL, "attack")
a6, off6, logs6, _t = tr1(FL, "attack", on=False)
cap5 = HSD.lat_cap("attack", t5.__dict__["_tr1_anchor"]["hw"])
check("8 cumulative: high ground plus flank shift stays within the cap (off: it goes beyond)",
      abs(off5) <= cap5 + 1e-6 and off6 > cap5 and "flank" not in "".join(logs5) and "flank on forest" in "".join(logs6),
      (off5, off6, cap5, logs5, logs6))

# --- 2. (b) hammer sides by position, (d) face at his centre (default plan, live heights: no terrain move)
lp = []
tp = tactician(lp)
# list order puts the right standing rider first: k % 2 would send A1.5 left across the army
ARMY = [unit("A1.1", 0, -380)] + LINE + [unit("A1.5", 150, -300), unit("A1.6", -150, -300)]
st = scene(10, ARMY + HIS)
dp = tp.default_plan(st)
rl = {r["unit"]: r["role"] for r in dp["roles"]}
check("9 sides by position: A1.5 on the right wing is hammer_right, A1.6 on the left hammer_left",
      rl["A1.5"] == "hammer_right" and rl["A1.6"] == "hammer_left", rl)
tp.default_plan(st)
tp.default_plan(st)
sl = [s for s in lp if s.startswith("HSD1: hammer sides")]
check("10 one HSD1 sides line over three default plan calls", len(sl) == 1 and "list order had" in sl[0], sl)
HSD.HSD1_ON = False
lo = []
to = tactician(lo)
do = to.default_plan(st)
HSD.HSD1_ON = True
ro = {r["unit"]: r["role"] for r in do["roles"]}
mc = T.centroid(T.pos(u) for u in to.own(st))
fc = T.centroid(T.pos(e) for e in to.foes(st))
f0 = T.norm(fc[0] - mc[0], fc[1] - mc[1])
check("11 switch off: list order sides and face = anchor + own centre bearing * 300 (as before)",
      ro["A1.5"] == "hammer_left" and ro["A1.6"] == "hammer_right"
      and math.hypot(do["face"][0] - do["anchor"][0] - 300 * f0[0], do["face"][1] - do["anchor"][1] - 300 * f0[1]) < 1e-6
      and not any("HSD1" in s for s in lo), (ro, do["face"]))
# sticky: A1.5 rides round to the far left later, the LV1 re-plan keeps its side
ARMY2 = [unit("A1.1", 0, -380)] + LINE + [unit("A1.5", -300, -280), unit("A1.6", -150, -300)]
st2 = scene(40, ARMY2 + HIS)
r2 = {r["unit"]: r["role"] for r in tp.default_plan(st2)["roles"]}
check("12 sticky: a later re-plan keeps the side given in this battle", r2["A1.5"] == "hammer_right"
      and r2["A1.6"] == "hammer_left", r2)
sit = LP.situation(tp, st2)
check("13 LV1 situation carries the same hammer sides", sit["default_plan"]["roles"].get("A1.5") == "hammer_right"
      and sit["default_plan"]["roles"].get("A1.6") == "hammer_left", sit["default_plan"]["roles"])
st3 = scene(3, ARMY2 + HIS)   # the tick went back: a new battle
r3 = {r["unit"]: r["role"] for r in tp.default_plan(st3)["roles"]}
check("14 new battle, both riders on the left: balanced split, the outer one left",
      r3["A1.5"] == "hammer_left" and r3["A1.6"] == "hammer_right", r3)
# three riders, two on the right, one on the left; an elephant on the right is split on its own
lt = []
t3 = tactician(lt)
ARMY3 = [unit("A1.1", 0, -380)] + LINE + [unit("A1.5", 160, -300), unit("A1.6", -160, -300), unit("A1.7", 200, -300),
                                          unit("A1.9", 120, -320)]
r4 = {r["unit"]: r["role"] for r in t3.default_plan(scene(10, ARMY3 + HIS))["roles"]}
check("15 odd count: the lone left rider left, both right riders right; the elephant by its own side",
      r4["A1.6"] == "hammer_left" and r4["A1.5"] == "hammer_right" and r4["A1.7"] == "hammer_right"
      and r4["A1.9"] == "hammer_right", r4)
ARMY4 = [unit("A1.1", 0, -380)] + LINE + [unit("A1.5", 160, -300), unit("A1.6", 220, -300), unit("A1.7", 300, -300)]
r5 = {r["unit"]: r["role"] for r in tactician([]).default_plan(scene(10, ARMY4 + HIS))["roles"]}
check("16 three riders all right: the innermost goes left (balanced, at most one more on a side)",
      r5["A1.5"] == "hammer_left" and r5["A1.6"] == "hammer_right" and r5["A1.7"] == "hammer_right", r5)
# (d) face: an anchor 220 m beside the centre line faces his centre, not 300 m beside his army
lf = []
tf = tactician(lf)
stf = scene(10, ARMY + HIS)
roles = [{"unit": "A1.5", "role": "hammer_left"}, {"unit": "A1.6", "role": "hammer_right"}] + [dict(r) for r in ROLES]
fwd = HSD.plan(tf, stf, (220.0, -270.0), (0.0, 1.0), (0.0, 300.0), roles)
want = T.norm(0.0 - 220.0, 300.0 + 270.0)
check("17 face: the plan bearing from a shifted anchor points at his centre (logged once)",
      abs(fwd[0] - want[0]) < 1e-6 and abs(fwd[1] - want[1]) < 1e-6
      and sum(1 for s in lf if s.startswith("HSD1: plan face")) == 1, (fwd, want, lf))
# fix 06.12. (golive1 scene 3 t215: a replan anchor beyond his centre turned the face 180 deg): a turn over 90 deg keeps fwd
lk = []
tk = tactician(lk)
fwdk = HSD.plan(tk, stf, (0.0, 400.0), (0.0, 1.0), (0.0, 300.0), [dict(r) for r in roles])
HSD.plan(tk, stf, (0.0, 400.0), (0.0, 1.0), (0.0, 300.0), [dict(r) for r in roles])
check("23 face guard: an anchor beyond his centre keeps the own bearing, no 180 deg turn (logged once)",
      fwdk == (0.0, 1.0) and sum(1 for s in lk if s.startswith("HSD1: face kept")) == 1
      and not any(s.startswith("HSD1: plan face") for s in lk), (fwdk, lk))
HIS_STRONG = [dict(e, men=600) for e in HIS] + [unit("E1.1", 0, 320)]   # he is stronger: defend, TR1 takes the hill 220 m sideways
TP.TERR1_PLAN_ON = False   # TERR1's defend spot faces him on its own: off here so the check sees the HSD1 face


def face_off(on):
    old = HSD.HSD1_ON
    HSD.HSD1_ON = on
    try:
        t = tactician([], FAR)
        s_ = scene(10, [unit("A1.1", 0, -380, men=40)] + [dict(u, men=60) for u in LINE] + HIS_STRONG)
        TM.update(t, s_)
        d = t.default_plan(s_)
    finally:
        HSD.HSD1_ON = old
    f = T.centroid(T.pos(e) for e in t.foes(s_))
    ang = math.degrees(abs(math.atan2(d["face"][1] - d["anchor"][1], d["face"][0] - d["anchor"][0])
                           - math.atan2(f[1] - d["anchor"][1], f[0] - d["anchor"][0])))
    return d, ang


dg, ang_on = face_off(True)
dg0, ang_off = face_off(False)
TP.TERR1_PLAN_ON = True
check("18 default plan, anchor on the hill 220 m sideways: the face points at his centre (off: beside him)",
      dg["posture"] == "defend" and dg["anchor"][0] > 100 and ang_on < 1.0 and ang_off > 5.0,
      (dg["posture"], dg["anchor"], ang_on, ang_off))

# --- 3. full step guard: plan, board and hammer groups agree, no error
lg = []
tg2 = tactician(lg)
stp = scene(10, ARMY + HIS)
tg2.set_plan(None, stp)
err = None
try:
    for k in (10, 11, 12):
        tg2.step(scene(k, ARMY + HIS))
except Exception as e:  # noqa: BLE001
    err = e
check("19 full step: three Tactician.step ticks with the default plan, no error, no HSD1 error",
      err is None and not any("HSD1 error" in s for s in lg), (err, [s for s in lg if "error" in s][:3]))
fwd_b, lat_b = tg2.axes()
band = CMD.centre_band(tg2, stp, tuple(tg2.anchor), lat_b)
sec = {u: CMD.sector_of(T.pos(stp["by_id"][u]), tuple(tg2.anchor), lat_b, band) for u in ("A1.5", "A1.6")}
check("20 the CMD1 board sector of each hammer is the side of its plan role",
      tg2.roles["A1.5"] == "hammer_right" and sec["A1.5"] == "right"
      and tg2.roles["A1.6"] == "hammer_left" and sec["A1.6"] == "left", (tg2.roles, sec))
hg = [g for g in (tg2.last_groups or []) if g["name"].startswith("Hammer")]
side_ok = all(((g["to"][0] - tg2.anchor[0]) * lat_b[0] + (g["to"][1] - tg2.anchor[1]) * lat_b[1]) *
              (1 if "A1.5" in g["units"] else -1) > 0 for g in hg if g.get("to"))
check("21 hammer wait points lie on the wing each rider stands on (no crossing)",
      side_ok and len([g for g in hg if g.get("to")]) >= 2, hg)
HSD.HSD1_ON = False
err2 = None
try:
    to2 = tactician([])
    to2.set_plan(None, stp)
    to2.step(scene(10, ARMY + HIS))
except Exception as e:  # noqa: BLE001
    err2 = e
HSD.HSD1_ON = True
check("22 full step with the switch off runs as before", err2 is None, err2)

print("RESULT hsd1: %s" % ("OK (0 errors)" if not fails else "%d of 23 FAILED: %s" % (len(fails), "; ".join(fails))))
raise SystemExit(len(fails))
