"""test_twai_el6.py - EL6: matchup in 5 grades, elephant targets by gang strength, fire arrows on elephants among his
units (twai_elstrength.py, hooks in twai_startplan.py, twai_localplan.py, twai_elshock.py). Synthetic situations
(positions in metres, types from twai_units.json and twai_ammo.json) plus the gold battle 20261124_190959 of
test_twai_lv1. Start: python twai_dev\\tests\\test_twai_el6.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys
import tempfile

import twai_artillery as ART
import twai_elshock as EK
import twai_elstrength as ES
import twai_localplan as LP
import twai_startplan as SP
import twai_tactics as T
import lv3_situations as LS
__import__("twai_cmdeleph").CMD9A_ON = False   # CMD9a: no timing gate in the pick scenes (test_twai_cmd9a)

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
num = [0]


def check(name, ok, info=""):
    num[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYP = {"gen": ("Rom_General", "cav"), "ped": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
       "pri": ("Rom_Principes_Early_Allied", "inf"), "has": ("Rom_Hastati_Early_Allied", "inf"),
       "camp": ("AOR_9_Campanian_Cav", "cav"), "rcav": ("Gre_Royal_Cav", "cav"), "pike": ("Gre_Bronze_Shield_Pike", "inf"),
       "lev": ("AOR_10_Greek_Colonist_Levies", "inf"), "luc": ("AOR_10_Sicily_Lucanian_Light_Infantry", "ranged"),
       "ele": ("MERC_Syri_Mercenary_Elephants_Start", "ranged"), "cit": ("GAR_Gre_Armed_Citizens", "inf"),
       "arch": ("3c_Aux_Archers", "ranged"), "iele": ("3c_Sas_Armoured_Indian_War_Elephants", "other"),
       "axe": ("3c_Ala_Alani_Axemen", "inf")}


def unit(uid, typ, x, z, men=150, bearing=None, ammo=None, width=30.0):
    t, kind = TYP[typ]
    return {"id": uid, "side": uid[0], "type": t, "kind": kind, "x": float(x), "z": float(z),
            "bearing": (0.0 if uid[0] == "A" else 180.0) if bearing is None else bearing, "men": men,
            "routing": False, "moving": False, "visible": True, "ammo": ammo, "general": uid.endswith(".1"),
            "width": width, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False, "alt": None, "ability": None}


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "vehicles": {}, "caps": None, "last_seq": None}


def tactician(logs=None, game_dir=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else (lambda s: None)))
    t.battle = {"kind": "field", "ai": "attacker", "battle_type": "land_normal",
                "text": "BATTLE TYPE FIELD BATTLE: you attack, the player defends."}
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.game_dir = game_dir
    t.gabil.avail, t.gabil.known = {}, True
    return t


print("--- 1. five grades from the matchup score")
C = ES.EL6_CLEAR_SCORE
check("grade5: wins above the clear score is wins clearly, below stays wins",
      ES.grade5("wins", C + 1) == "wins clearly" and ES.grade5("wins", C - 1) == "wins")
check("grade5: loses below minus the clear score is loses clearly, above stays loses",
      ES.grade5("loses", -C - 1) == "loses clearly" and ES.grade5("loses", -C + 1) == "loses")
check("grade5: even and never stay; a pike front 'loses' by rule with a high score stays loses",
      ES.grade5("even", 50) == "even" and ES.grade5("never", -50) == "never" and ES.grade5("loses", 30) == "loses")
check("clear score above the 3 grade threshold", C > SP.VERDICT_WIN)

# gold battle 20261124_190959 (test_twai_lv1)
GOLD = [unit("A1.1", "gen", 7, -260, 75, 0.0), unit("A1.2", "ped", -7, -192), unit("A1.3", "pri", 14, -215, ammo=150.0),
        unit("A1.4", "has", 29, -194, ammo=150.0), unit("A1.5", "camp", -31, -193, 75, ammo=375.0),
        unit("E1.1", "rcav", 69, 239, 75, 184.0), unit("E1.2", "pike", 31, 215, 192, 184.0, ammo=0.0),
        unit("E1.3", "lev", -11, 236, 225, 184.0), unit("E1.4", "luc", 30, 238, 132, 184.0, ammo=792.0)]
tac = tactician()
tac.step(scene(1, [dict(u) for u in GOLD]))
st = scene(2, [dict(u) for u in GOLD])
sit5 = LP.situation(tac, st)
cells = [c["result"] for r in sit5["matchup"]["table"].values() for c in r.values()]
check("gold battle: the situation table holds 5 grade words (wins clearly present)",
      "wins clearly" in cells and set(cells) <= set(ES.GRADES), sorted(set(cells)))
three = {a: {e: c["result"].replace(" clearly", "") for e, c in r.items()} for a, r in sit5["matchup"]["table"].items()}
old = {a: {e: SP.verdict(tac, st["by_id"][a], st["by_id"][e])[0] for e in r} for a, r in sit5["matchup"]["table"].items()}
check("gold battle: 5 grades fold back to the old 3 grade verdict", three == old, (three, old))
txt = "\n".join(SP.start_text(tac, st))
check("START PLAN DATA: MATCHUP header names the 5 grades, rows parse with lv3_situations",
      "wins clearly, wins, even, loses, loses clearly" in txt, txt[txt.find("MATCHUP"):][:200])
lines = txt.splitlines()
pm = LS.parse_matchup(lines, next(k for k, ln in enumerate(lines) if ln.startswith("MATCHUP")))
check("lv3 parser reads the 5 grade table cell by cell (same as the situation)",
      {a: {e: c["result"] for e, c in r.items()} for a, r in pm["table"].items()} ==
      {a: {e: c["result"] for e, c in r.items()} for a, r in sit5["matchup"]["table"].items()}, pm)
oldrows = ["MATCHUP (x):", "       E1.3      E1.4", "  A1.2 even,n    wins,n", "  A1.10loses,y   never,y", "DEFAULT"]
po = LS.parse_matchup(oldrows, 0)
check("lv3 parser still reads the old 3 word corpus (no gap after a long id too)",
      po["table"] == {"A1.2": {"E1.3": {"result": "even", "catch": "n"}, "E1.4": {"result": "wins", "catch": "n"}},
                      "A1.10": {"E1.3": {"result": "loses", "catch": "y"}, "E1.4": {"result": "never", "catch": "y"}}}, po)
plan5 = LP.decide(sit5)
ES.EL6_ON = False
sit3 = LP.situation(tac, st)
plan3 = LP.decide(sit3)
txt_off = "\n".join(SP.start_text(tac, st))
ES.EL6_ON = True
check("LV1: the gold battle pairs and tasks as before (5 grades and 3 grades give the same plan)",
      plan5 == plan3, (plan5.get("opposite"), plan3.get("opposite")))
check("switch off: 3 grade words and the old header", "wins clearly" not in txt_off and
      "MATCHUP (your unit frontally against his: wins, even, loses, never" in txt_off
      and all(c["result"] in ("wins", "even", "loses", "never") for r in sit3["matchup"]["table"].values()
              for c in r.values()))

print("--- 2. elephant target by gang strength (EL2 pick)")


def pick(us, foes_ids, own_ids, logs=None):
    t = tactician(logs)
    s = scene(100, us)
    u = s["by_id"]["A1.9"]
    foes = [s["by_id"][i] for i in foes_ids]
    own = [s["by_id"][i] for i in own_ids]
    return EK.pick(t, s, u, foes, own, {"bar": {}}, 25.0), t, u, foes, own


# weak target slightly farther, strong target (many men plus a mate near it) slightly nearer
US = [unit("A1.9", "ele", 0, 0, 24), unit("A1.2", "has", -200, 0),
      unit("E1.2", "cit", 60, 140, 60), unit("E1.3", "axe", -40, 120, 200), unit("E1.4", "axe", -60, 140, 200)]
(t_, why), tac2, u2, f2, o2 = pick(US, ["E1.2", "E1.3", "E1.4"], ["A1.9", "A1.2"])
g_weak = ES.gang(tac2, u2, f2[0], [], f2)
g_strong = ES.gang(tac2, u2, f2[1], [], f2)
check("gang strength: the weak lone foot is beaten clearly, the strong pair much less",
      g_weak > 2.0 and g_weak > 2 * g_strong, (g_weak, g_strong))
check("EL6 on: the elephant picks the target it beats clearly (farther away)", t_ is not None and t_["id"] == "E1.2",
      (t_ and t_["id"], why))
check("the pick reason carries the gang strength ratio", "gang strength" in why, why)
ES.EL6_ON = False
(t0, why0), *_ = pick(US, ["E1.2", "E1.3", "E1.4"], ["A1.9", "A1.2"])
ES.EL6_ON = True
check("switch off: the nearest foot as today, no gang strength in the reason",
      t0 is not None and t0["id"] == "E1.3" and "gang strength" not in why0, (t0 and t0["id"], why0))
# a few real pikes right in front: beaten clearly by strength, still never from the front
PK = [unit("A1.9", "ele", 0, 0, 24), unit("E1.5", "pike", 0, 60, 30, 180.0), unit("E1.3", "axe", 120, 150, 200)]
(tp, whyp), tac3, u3, f3, _o = pick(PK, ["E1.5", "E1.3"], ["A1.9"])
check("real pikes from the front stay forbidden even when beaten clearly",
      ES.gang(tac3, u3, f3[0], [], f3) > 1.0 and (tp is None or tp["id"] != "E1.5"), (tp and tp["id"], whyp))
# strength alone never bans: a lone target it loses to is still picked
LO = [unit("A1.9", "ele", 0, 0, 3), unit("E1.3", "axe", 0, 80, 200)]
(tl, whyl), tac4, u4, f4, _o = pick(LO, ["E1.3"], ["A1.9"])
check("no hard ban from strength: a lone stronger target is still a target (scored lowest)",
      tl is not None and ES.gang(tac4, u4, f4[0], [], f4) < 1.0, (tl and tl["id"], whyl))
logs = []
t5 = tactician(logs)
t5.plan, t5.roles = {"intent": "x", "posture": "attack"}, {"A1.9": "line2", "A1.2": "line1"}
t5.phase, t5.phase_since = "engage", 0
t5.caps, t5.caps_told = {"withdraw", "rout"}, True
__import__("twai_elescort").EL3_ON = False
FIGHT = [dict(u) for u in US if u["id"] != "A1.2"] + [unit("A1.2", "has", -40, 100)]   # A1.2 fights E1.3: fight on
for k in range(3):
    t5.step(scene(300 + k, [dict(u) for u in FIGHT]))
__import__("twai_elescort").EL3_ON = True
ln = [x for x in logs if x.startswith("EL2: A1.9 charges")]
check("Tactician.step: the 'EL2 ... charges' line logs the gang strength", ln and "gang strength" in ln[0], ln or
      [x for x in logs if "EL2" in x][:3])

print("--- 3. fire arrows on an elephant among his units")
gd = tempfile.mkdtemp()
FA = [unit("A1.7", "arch", 0, 0, ammo=200), unit("E1.4", "iele", 0, 130, 20),
      unit("E1.2", "axe", 25, 140), unit("E1.3", "axe", -25, 140), unit("E1.5", "axe", 30, 80)]
t6 = tactician(game_dir=gd)
s6 = scene(10, FA)
a7, foes6 = s6["by_id"]["A1.7"], [u for u in FA if u["side"] == "E"]
fm = ES.fire_m(t6, a7, s6["by_id"]["E1.4"], foes6)
check("elephant within range among 2 of his units: strong bonus", fm == ES.EL6_FIRE_M, fm)
key = lambda e: T.dist(T.pos(e), T.pos(a7)) - SP.missile_focus_m(t6, a7, e, foes6)   # noqa: E731
check("missile pick: the elephant among his units before the nearer foot", min(foes6, key=key)["id"] == "E1.4",
      [(e["id"], round(key(e))) for e in foes6])
lone = [unit("E1.4", "iele", 0, 130, 20), unit("E1.5", "axe", 30, 80)]
check("a lone elephant: no bonus", ES.fire_m(t6, a7, lone[0], lone) == 0.0)
check("no flaming missiles (axemen shooter): no bonus",
      ES.fire_m(t6, dict(a7, type=TYP["axe"][0]), s6["by_id"]["E1.4"], foes6) == 0.0)
check("out of ammunition: no bonus", ES.fire_m(t6, dict(a7, ammo=0), s6["by_id"]["E1.4"], foes6) == 0.0)
open(os.path.join(gd, ART.RAIN_MARKER), "w").close()
check("rain (twai_rain.txt): no bonus", ES.fire_m(t6, a7, s6["by_id"]["E1.4"], foes6) == 0.0)
os.remove(os.path.join(gd, ART.RAIN_MARKER))
ES.EL6_ON = False
check("switch off: no bonus, missile_focus_m as before",
      ES.fire_m(t6, a7, s6["by_id"]["E1.4"], foes6) == 0.0
      and SP.missile_focus_m(t6, a7, s6["by_id"]["E1.4"], foes6) == SP.missile_focus_m(t6, a7, s6["by_id"]["E1.4"]))
ES.EL6_ON = True

print("EL6: %d checks, %d failed" % (num[0], len(fails)))
sys.exit(len(fails))
