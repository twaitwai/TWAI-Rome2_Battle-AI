"""test_twai_fort2.py - FORT2 (owner answers 28.11. to the FORT1 questions, twai_fort2.py): any palisade square of the
map dump (turned and shifted tiles, no false positive on a village palisade), breaches by fire missiles and artillery,
tower areas (defender holds, attacker stages out of tower range and takes an area when stronger), stay inside by
quality or go out by mass, rider sorties and the general by the power ratio, riders out again after the cool down,
the field give-up profile, switch off. Synthetic situations (positions in metres, types from twai_units.json).
Start: python twai_dev\\tests\\test_twai_fort2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_giveup as _GU2_PIN   # noqa: E402  GU2 (13.12.2026) pinned off: this file checks the rules at the 09.12. values;
_GU2_PIN.GU2_CONTACT_ON = _GU2_PIN.GU2_LOSS_ON = False   # GU2 itself: test_twai_w1_1312.py
import copy
import inspect
import math
import os
import types

import twai_fort as F
import twai_fort2 as F2
import twai_giveup as GU
import twai_paths as P
import twai_tactics as T
import twai_village as V

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
S = V._S()
F2.FORT2_ON = True   # this test pins its switch (the off case is its last check)
F._MODELS.pop(KARTEN, None)
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


PIKE, HOPL, SPEAR, PRIN = "Gre_Bronze_Shield_Pike", "Gre_Hoplites", "Car_Libyan_Spears", "Rom_Principes_Early_Allied"
LANCER = "3c_Ala_Armoured_Steppe_Lancers"
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": (PIKE, "inf"), "A1.3": (PIKE, "inf"), "A1.4": (HOPL, "inf"),
         "A1.5": (HOPL, "inf"), "A1.6": (HOPL, "inf"), "A1.7": ("3c_Aux_Archers", "ranged"),
         "A1.8": ("3c_Ara_Arabian_Slingers", "ranged"), "A1.9": (LANCER, "cav"),
         "A1.10": ("3c_Ala_Alani_Horse_Skirmishers", "cav"), "A1.11": ("3c_Sas_Armoured_Indian_War_Elephants", "other"),
         "A1.12": (SPEAR, "inf")}
for _i in range(1, 14):
    TYPES["E1.%d" % _i] = (PRIN, "inf")
TYPES["E1.14"] = (LANCER, "cav")
OWN = ["A1.%d" % i for i in range(1, 13)]
GT_OWN = [(0, 438), (-10, 385), (-75, 450), (-40, 436), (2, 450), (-16, 429), (-40, 446), (-35, 456), (-16, 446),
          (0, 463), (-40, 464), (-18, 468)]
GT_HIS = [(635, 411), (553, 338), (556, 355), (-498, 507), (-497, 480), (-497, 450), (6, 5), (31, 5), (56, 4),
          (-478, 480), (-478, 462), (-478, 444), (-478, 426)]
DEF = {u: p for u, p in zip(OWN, GT_OWN)}
HIS = {"E1.%d" % (i + 1): p for i, p in enumerate(GT_HIS)}


def unit(uid, x, z, men=150, ty=None):
    t, kind = ty or TYPES[uid]
    return {"id": uid, "side": uid[0], "type": t, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": 20 if kind == "ranged" or uid
            == "A1.10" else None, "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False,
            "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick, pos, phase="battle", men=None, ty=None):
    us = [unit(k, x, z, (men or {}).get(k, 150), (ty or {}).get(k)) for k, (x, z) in pos.items()]
    return {"tick": tick, "phase": phase, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(ai="defender", logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.game_dir = GAME
    t.anchor, t.face = (-15.0, 445.0), (-15.0, 0.0)
    t.plan = {"intent": "Default plan: form a line.", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.7": "missile", "A1.8": "missile", "A1.9": "hammer_left",
               "A1.10": "hammer_right", "A1.11": "hammer_left"}
    t.roles.update({u: "line1" for u in ("A1.2", "A1.3", "A1.4", "A1.5", "A1.6", "A1.12")})
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": "field", "ai": ai, "battle_type": "land_normal", "text": "BATTLE TYPE FIELD BATTLE"}
    t.gabil.avail = {}
    t.gabil.known = True
    return t


def by_unit(t):
    return {x: g for g in t.last_groups for x in g["units"]}


def turn(city, a, sh, conv="A"):
    """Copy of an encampment city turned by a degrees round its plaza and shifted by sh (map units)."""
    c = copy.deepcopy(city)
    p0 = (504.5, 289.7)
    ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))

    def tr(x, y):
        dx, dy = x - p0[0], y - p0[1]
        return p0[0] + dx * ca - dy * sa + sh[0], p0[1] + dx * sa + dy * ca + sh[1]
    for b in c.buildings:
        b["x"], b["y"] = tr(b["x"], b["y"])
        b["dir"] = (b.get("dir") or 0.0) + (-a if conv == "A" else a)
    for p in c.capture:
        p["x"], p["y"] = tr(p["x"], p["y"])
    c.deploy = {al: [[tr(x, y) for x, y in q] for q in qs] for al, qs in c.deploy.items()}
    return c, (lambda q: S.to_game(*tr(*S.to_map(*q))))


# ---------------------------------------------------------------- 1. the palisade square, any turn and shift
m = F.encampment(KARTEN)
F2.FORT2_ON = False
m0 = F.FortModel(KARTEN, m.tile, m.size, city=m.city)
F2.FORT2_ON = True
g0 = {g["name"]: g for g in m0.gaps}
same = sorted(g0) == sorted(g["name"] for g in m.gaps) and all(
    V._d(g["pt"], g0[g["name"]]["pt"]) < 1e-6 and g["out"] == g0[g["name"]]["out"]
    and abs(g["width"] - g0[g["name"]]["width"]) < 1e-6 and abs((g["screen"] or 0) - (g0[g["name"]]["screen"] or 0)) < 1e-6
    and all(V._d(a, b) < 1e-6 for a, b in zip(g["ways"], g0[g["name"]]["ways"])) for g in m.gaps)
check("fit: the encampment palisade is a 139 m square, not turned, with the FORT1 rect, gaps, outs, screens and ways",
      m.fr2.th == 0.0 and "139 x 139" in m.square_why and same
      and max(abs(a - b) for a, b in zip(m.rect, m0.rect)) < 1e-6, (m.square_why, m.rect, m0.rect))
check("every encampment tile of the map dump is read (4 folders), the shared palisade once (.alts)",
      len(F2.tiles(KARTEN)) >= 4 and len(m.alts) >= 1 and m.alts[0] is m, (F2.tiles(KARTEN), len(m.alts)))
c37, tr37 = turn(m.city, 37.0, (150.0, 0.0))
m37 = F.FortModel(KARTEN, "encampments/turned_37", "turned_37", city=c37)
hit = [min(V._d(tr37(g["pt"]), x["pt"]) for x in m37.gaps) for g in m.gaps]
check("turned 37 deg and shifted 300 m: a square, turn 37, 3 gaps at the turned places, 20 m wide, screens 15..25 m",
      abs(m37.fr2.th - 37.0) < 0.01 and len(m37.gaps) == 3 and max(hit) < 1.0
      and all(18 <= g["width"] <= 22 and 15 <= (g["screen"] or 0) <= 25 for g in m37.gaps), (m37.fr2.th, hit))
check("turned: the inside test turns along (plaza and tower areas inside, 20 m out of each gap and the ways outside)",
      m37.is_inside(*tr37(m.plaza)) and all(m37.is_inside(*a["pt"]) for a in m37.tower_areas)
      and len(m37.tower_areas) == 4 and not any(m37.is_inside(*V._add(g["pt"], g["out"], 20.0)) for g in m37.gaps)
      and not any(m37.is_inside(*w) for g in m37.gaps for w in g["ways"]), [g["out"] for g in m37.gaps])
c118, tr118 = turn(m.city, 118.0, (-100.0, 75.0), conv="B")
m118 = F.FortModel(KARTEN, "encampments/turned_118", "turned_118", city=c118)
hit2 = [min(V._d(tr118(g["pt"]), x["pt"]) for x in m118.gaps) for g in m.gaps] if m118.gaps else [99]
check("turned 118 deg the other direction convention, shifted: fitted too (turn 28 mod 90, gaps in place)",
      m118.fr2.conv == "B" and abs(F2._adiff(m118.fr2.th, 28.0)) < 0.01 and len(m118.gaps) == 3 and max(hit2) < 1.0,
      (m118.fr2.th, m118.fr2.conv, hit2))
own37, his37 = [tr37(p) for p in GT_OWN], [tr37(p) for p in GT_HIS]
sa, _ta = F.judge(m37, own37, his37)
sb, _tb = F.judge(m37, his37, own37)
sc, _tc = F.judge(m, own37, his37)
check("turned deployment: the turned model says defender, swapped attacker; the plain tile does not fit it",
      sa == "defender" and sb == "attacker" and sc is None, (sa, sb, sc))
old_alts = m.alts
m.alts = [m, m37]
lg = []
tt = tactician(logs=lg)
pos37 = dict({u: tr37(p) for u, p in DEF.items()}, **{k: tr37(p) for k, p in HIS.items()})
ok = F.check(tt, scene(0, pos37, phase="deploy"), lg.append)
m.alts = old_alts
check("check: a turned tile of the map dump (.alts) makes its deployment a fort battle, logged with the tile",
      ok and tt.battle.get("fort") == "defender" and F.state(tt)["model"] is m37
      and any("tile encampments/turned_37" in x for x in lg), lg[-2:])
vm = V.load(KARTEN, "settlement_barbarian_cities/barbarian_minor_city_b", "minor_b")
vw = [b for b in vm.city.buildings if b.get("cat") == "fort_wall"]
vth, vcv = F2.fit_angle(vw)
vml, _vs, vst = F2.lines(vw, F2.Frame(vth, vcv))
vok, vwhy = F2.square_ok(vml, vst)
field_own = [(p[0] + 300, p[1] - 440) for p in GT_OWN]
field_his = [(p[0] + 300, p[1] - 440) for p in GT_HIS]
check("no false positive: a village palisade (86 pieces) is no square; a field deployment fits no fort model",
      len(vw) > 50 and not vok and F.judge(m, field_own, field_his)[0] is None
      and F.judge(m37, field_own, field_his)[0] is None, (vwhy,))
ta_ = m.tower_areas
check("tower areas from the map: 4 tower capture points, radius 15 m, inside the palisade corners",
      len(ta_) == 4 and all(a["r"] == 15.0 and m.is_inside(*a["pt"]) and min(V._d(a["pt"], c) for c in m.ring) < 20
                            for a in ta_), ta_)

# ---------------------------------------------------------------- 4. stay inside (quality) or go out (mass)
lq = []
t = tactician(logs=lq)
F.check(t, scene(0, dict(DEF, **HIS), phase="deploy"))
t.step(scene(10, dict(DEF, **HIS)))
g = by_unit(t)
lg = lq
check("quality (fewer men): stays inside, logged with men and cost per man; FORT1 gap holders",
      any(x.startswith("FORT2: stays inside (quality: men 1800 vs 1950") for x in lg)
      and any(x["name"].startswith("FORT1 hold ") for x in t.last_groups), [x for x in lg if "FORT2" in x][:2])
check("towers: the archer holds the most threatened tower area at its centre (logged), slingers behind a gap",
      g["A1.7"]["name"].startswith("FORT1 archers ") and " tower A1.7" in g["A1.7"]["name"]
      and any(V._d(g["A1.7"]["to"], a["pt"]) < 5.0 for a in m.tower_areas)
      and g["A1.8"]["name"].startswith("FORT1 missiles ") and any("FORT2: A1.7 holds the" in x for x in lg),
      (g["A1.7"]["name"], g["A1.8"]["name"]))
check("the general rides out with the riders when their power beats his riders by 1.1 (logged)",
      g["A1.1"]["name"].startswith("FORT1 out ") and any(x.startswith("FORT2: the general A1.1 rides out") for x in lg),
      g["A1.1"]["name"])
MASS = {u: (PRIN, "inf") for u in OWN}
lg = []
tm = tactician(logs=lg)
mpos = dict(DEF, **{k: p for k, p in list(HIS.items())[:8]})
F.check(tm, scene(0, mpos, phase="deploy", ty=MASS, men={u: 160 for u in OWN}))
tm.step(scene(10, mpos, ty=MASS, men={u: 160 for u in OWN}))
check("mass (more men, cost per man under 1.25, power over 0.9): goes out, no FORT1 group, the anchor in front, logged",
      any(x.startswith("FORT2: goes out (mass: men 1920 vs 1200") for x in lg)
      and not any(x["name"].startswith("FORT1 ") for x in tm.last_groups) and not m.inside_tol(tm.anchor, 20.0)
      and any("inside the palisade moved in front of it" in x for x in lg), (tm.anchor, [x for x in lg if "FORT2" in x]))
lp = F.local_plan(tm, scene(10, mpos, ty=MASS, men={u: 160 for u in OWN}))
check("level easy: the mass defender gets the FORT2 plan (defend in front of the palisade)",
      lp and lp["intent"].startswith("Local plan (fort, FORT2)") and lp["posture"] == "defend"
      and not m.is_inside(*lp["anchor"]), lp)
lw = []
fake = types.SimpleNamespace(power=lambda u: 10.0 if u["side"] == "A" else 100.0, log=lw.append)
md = F2.defence_mode(fake, scene(10, mpos, ty=MASS, men={u: 160 for u in OWN}), {"said": set()})
check("mass with a bad power ratio (under 0.9) stays inside (no field battle, logged)",
      md == "in" and any(x.startswith("FORT2: stays inside (mass, but") for x in lw), lw)

# ---------------------------------------------------------------- 5. and 6. riders by the power ratio
lg = []
tr_ = tactician(logs=lg)
rpos = dict(DEF, **HIS)
rty = {}
for i in range(15, 23):
    rpos["E1.%d" % i] = (-470.0, 400.0 + 10 * i)
    rty["E1.%d" % i] = (LANCER, "cav")
F.check(tr_, scene(0, rpos, phase="deploy", ty=rty))
tr_.step(scene(10, rpos, ty=rty))
gr = by_unit(tr_)
rr = F.state(tr_)["riders"]
check("against stronger riders (ratio under 0.9) the riders and the general stay inside (logged)",
      all(rr[u]["st"] == "in" and not gr[u]["name"].startswith("FORT1 out") for u in ("A1.9", "A1.10", "A1.11"))
      and gr["A1.1"]["name"] == "FORT1 general A1.1" and any("stays inside (rider power ratio" in x for x in lg),
      {u: gr[u]["name"] for u in ("A1.1", "A1.9", "A1.10", "A1.11")})
s1 = F.state(t)
gs = s1["riders"]["A1.1"]
gs.update(st="harass", spot=gs.get("spot") or (-200.0, 445.0))
hpos = {u: p for u, p in DEF.items() if u not in ("A1.9", "A1.10", "A1.11")}
hpos["A1.1"] = (-200.0, 445.0)
hpos.update(HIS)
hpos["E1.14"] = (600.0, 600.0)   # his riders far away: no threat, but ours are gone
t.step(scene(12, hpos))
check("out, the general comes back in when the rider power ratio falls under 0.9 (his riders, ours gone)",
      s1["riders"]["A1.1"]["st"] == "back" and by_unit(t)["A1.1"]["name"].startswith("FORT1 back in ")
      and any("A1.1 comes back in through the" in x and "rider power ratio" in x for x in lq),
      (s1["riders"]["A1.1"], by_unit(t)["A1.1"]["name"]))
lg = []
ta2 = tactician(logs=lg)
F.check(ta2, scene(0, dict(DEF, **HIS), phase="deploy"))
s2 = F.state(ta2)
s2["riders"]["A1.9"] = {"st": "in", "gap": None, "spot": None, "ways": [], "men0": 150, "t_in": 0}
ta2.step(scene(10, dict(DEF, **HIS)))
early = s2["riders"]["A1.9"]["st"]
ta2.step(scene(31, dict(DEF, **HIS)))
again = s2["riders"]["A1.9"]
check("a rider inside goes out again after 30 s without a threat near it or at the flank (logged), not before",
      early == "in" and again["st"] in ("out", "harass") and again.get("again") == 1
      and any(x.startswith("FORT2: A1.9 goes out again (inside 31 s") for x in lg), (early, again))
lg = []
ta3 = tactician(logs=lg)
F.check(ta3, scene(0, dict(DEF, **HIS), phase="deploy"))
s3 = F.state(ta3)
s3["riders"]["A1.9"] = {"st": "in", "gap": None, "spot": None, "ways": [], "men0": 150, "t_in": 0}
spots = F.flank_spots(m, V._his(scene(0, dict(DEF, **HIS))))
tpos = dict(DEF, **HIS)
tty = {}
for i, sp in enumerate(spots):
    tpos["E1.%d" % (20 + i)] = (sp[0] + 10, sp[1])
    tty["E1.%d" % (20 + i)] = ("Rom_General", "cav")
ta3.step(scene(40, tpos, ty=tty))
check("with his strong riders at the flank spots the rider stays inside", s3["riders"]["A1.9"]["st"] == "in"
      and not any("A1.9 goes out again" in x for x in lg), s3["riders"]["A1.9"])

# ---------------------------------------------------------------- 3. towers: side change, attack staging and take
st0 = scene(50, dict(DEF, **{"E1.1": m.tower_areas[0]["pt"]}))
sx = {"said": set(), "fort": "defender"}
tw = tactician(logs=lg)
for tk in (50, 70, 81):
    st0["tick"] = tk
    F2.towers_update(tw, st0, sx, m)
check("towers: his unit alone in a tower area 30 s: the tower changes side (logged)",
      sx["f2towers"][m.tower_areas[0]["name"]]["holder"] == "attacker"
      and any("FORT2: tower %s now attacker" % F2.tower_name(m.tower_areas[0]) in x for x in lg), sx.get("f2towers"))
lg = []
ta = tactician(ai="attacker", logs=lg)
F.check(ta, scene(0, dict({u: p for u, p in zip(OWN, GT_HIS)}, **{k: p for k, p in zip(HIS, GT_OWN)}), phase="deploy"))
att = dict({u: p for u, p in zip(OWN, GT_HIS)}, **{k: p for k, p in zip(list(HIS)[:12], GT_OWN)})
ta.step(scene(10, att))
stg = [x for x in ta.last_groups if x["name"].endswith(" stage")]
R = F2.tower_range()
gen = by_unit(ta).get("A1.1")
check("attack: the foot stages out of tower range (190 m) at every gap, the general waits out of range, logged",
      stg and all(min(V._d(x["to"], a["pt"]) for a in m.tower_areas) >= R - 15 for x in stg)
      and gen and min(V._d(gen["to"], a["pt"]) for a in m.tower_areas) >= R
      and any(x.startswith("FORT2: fort attack, staging out of tower range") for x in lg),
      ([(x["name"], x["to"]) for x in stg], gen))
sa_ = {"said": set(), "fort": "attacker"}
twa = m.tower_areas[3]
inpos = {"A1.2": V._add(twa["pt"], V._norm(*F2._sub(m.plaza, twa["pt"])), 40.0), "E1.1": (600.0, 600.0)}
sti = scene(60, inpos)
out = [{"name": "FORT1 South gap A1.2 to the centre", "units": ["A1.2"], "task": "move", "to": list(m.plaza)}]
lt = []
tt2 = tactician(ai="attacker", logs=lt)
res = F2.attack_post(tt2, sti, sa_, m, out, [u for u in sti["units"] if u["side"] == "E"], 60)
inpos2 = dict(inpos, **{"E1.%d" % i: V._add(twa["pt"], (5.0 * i, 0.0), 1.0) for i in range(2, 7)})
sti2 = scene(61, inpos2)
out2 = [{"name": "FORT1 South gap A1.2 to the centre", "units": ["A1.2"], "task": "move", "to": list(m.plaza)}]
res2 = F2.attack_post(tactician(ai="attacker"), sti2, {"said": set(), "fort": "attacker"}, m, out2, [], 61)
check("attack: a foot unit inside takes a free tower area when stronger there (logged); not with his foot there",
      res[0]["name"] == "FORT1 tower %s A1.2" % twa["name"] and V._d(res[0]["to"], twa["pt"]) < 0.1
      and any(x.startswith("FORT2: A1.2 takes the %s" % twa["name"]) for x in lt)
      and res2[0]["name"].endswith(" to the centre"), (res[0], res2[0], lt))

# ---------------------------------------------------------------- 2. breaches
art = unit("E1.30", -15, 200, ty=("3c_Afr_Ballista", "other"))
arc = unit("E1.31", 0, 200, ty=("3c_Aux_Archers", "ranged"))
sli = unit("E1.32", -60, 330, ty=("3c_Ara_Arabian_Slingers", "ranged"))
rider = unit("A1.9", -60, 320)
tgt, why = F._harass_target(t, {}, rider, [art, sli], set(), m)
sb_ = {"said": set(), "fort": "defender"}
lb = []
tb = types.SimpleNamespace(log=lb.append, db=DB, own=lambda st: [])
F2.breach_log(tb, {"units": [art, arc, sli], "tick": 1}, sb_)
check("breaches: artillery and fire archers can break the palisade, slingers not; riders harass the artillery first; "
      "the defender log names them",
      F2.breacher(t, art) == "artillery" and F2.breacher(t, arc) == "fire" and F2.breacher(t, sli) is None
      and tgt is art and lb and "E1.30 (artillery)" in lb[0] and "E1.31 (fire)" in lb[0], (tgt and tgt["id"], lb))

# ---------------------------------------------------------------- 7. give-up as in a field battle
tg = tactician()
F.check(tg, scene(0, dict(DEF, **HIS), phase="deploy"))
p = GU.profile(tg)
stg_ = scene(20, dict(DEF, **HIS))
tg.caps, tg.phase, tg.hopeless = {"withdraw"}, "engage", True
used = set()
foes = [u for u in stg_["units"] if u["side"] == "E"]
hg = tg.hopeless_groups(stg_, foes, used)
fg = F.groups(tg, stg_, foes, used)
src = inspect.getsource(T.Tactician.step)
check("give-up: the fort battle keeps the field profile (withdraw) and the hopeless withdraw runs before the fort "
      "groups (they leave those units alone)",
      tg.battle.get("fort") == "defender" and (p["kind"], p["side"], p["after"]) == ("field", "defend", "withdraw")
      and GU.PROFILES[("field", "defend")] == (p["bal_max"], p["loss_min"], p["after"]) and hg
      and not ({x for g_ in hg for x in g_["units"]} & {x for g_ in fg for x in g_["units"]})
      and src.index("self.hopeless_groups(") < src.index("FT.groups("), (p, len(hg), len(fg)))

# ---------------------------------------------------------------- switch off
F2.FORT2_ON = False
F._MODELS.pop(KARTEN, None)
try:
    lg = []
    to = tactician(logs=lg)
    F.check(to, scene(0, dict(DEF, **HIS), phase="deploy"))
    to.step(scene(10, dict(DEF, **HIS)))
    go = by_unit(to)
    mo = F.state(to)["model"]
    off_ok = (go["A1.1"]["name"] == "FORT1 general A1.1" and go["A1.7"]["name"].endswith(" wall A1.7")
              and not any("FORT2" in x for x in lg) and getattr(mo, "frame2", None) is None and not hasattr(mo, "alts"))
finally:
    F2.FORT2_ON = True
    F._MODELS.pop(KARTEN, None)
check("switch off: FORT1 geometry and play (general at the centre, archers at a wall), no FORT2 line", off_ok,
      (go.get("A1.1", {}).get("name"), go.get("A1.7", {}).get("name")))

print("RESULT: %s" % ("OK" if not fails else "FAILED (%d)" % len(fails)))
raise SystemExit(len(fails))
