"""test_twai_army1.py - ARMY1 (owner rule, game test 20261130_151845 battle 2, twai_fullarmy.py): TWAI knows his full
army (types and men of all his units, hidden ones and reinforcements still to come), never the hidden positions. Scene:
battle 2 start, only E1.2 in sight (1 of 6): PS1 said 10.65, FLD7 (all his units) 1.45 in the same tick. Own units and
men from the battle 2 briefing, his units as the Roman army of the session (types from twai_units.json). Frame of
test_twai_z24.py. Start: python twai_dev\\tests\\test_twai_army1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import tempfile
import time

import twai_cavhold as CH
import twai_convexline as CV
import twai_fullarmy as FAR
import twai_genmass as GM
import twai_javgeneral as JG
import twai_posture as PO
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
FAR.ARMY1_ON = True
fails = []
N = [0]
OWN = {"A1.1": ("Gre_Royal_Cav", 74, 84, 404), "A1.10": ("AOR_10_Sicily_Lucanian_Light_Infantry", 131, 22, 306),
       "A1.2": ("Gre_Bronze_Shield_Pike", 185, 30, 325), "A1.3": ("AOR_9_lucanian_hoplites", 144, 15, 325),
       "A1.4": ("Gre_Tarantine_Cav", 77, -56, 406), "A1.5": ("AOR_9_Campanian_Cav", 52, -88, 404),
       "A1.6": ("AOR_9_Campanian_Hoplites", 133, 52, 325), "A1.7": ("AOR_9_Italy_Taurisci_Axemen", 199, -15, 326),
       "A1.8": ("Syr_Greek_Levies", 225, -15, 373), "A1.9": ("MERC_Ind_Mercenary_Elephants", 6, -71, 404)}
HIS = {"E1.1": ("Rom_General", 62, 60, -240, False), "E1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", 103, -20, -207,
                                                               True),
       "E1.3": ("Rom_Principes_Early_Allied", 125, 40, -220, False), "E1.4": ("Rom_Hastati_Early_Allied", 125, 80, -200,
                                                                             False),
       "E1.5": ("AOR_9_Campanian_Cav", 62, 0, -240, False), "E1.6": ("MERC_Sam_Hired_Riders", 62, -40, -240, False)}
GENS = ("Rom_General", "Gre_Royal_Cav")


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, men, x, z, vis=True):
    kind = "cav" if T.is_cav(DB.role_of({"type": typ})) or typ in GENS else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False,
            "visible": vis, "ammo": None, "general": typ in GENS, "width": 30.0, "hidden": False, "under_fire": False,
            "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick=31, his=None, shift=0.0, men=1.0, drop=()):
    us = [unit(k, *v) for k, v in OWN.items()]
    for k, v in (his or HIS).items():
        if k in drop:
            continue
        typ, m, x, z, vis = v
        us.append(unit(k, typ, int(m * men), x + (0.0 if vis else shift), z, vis))
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(battle=None):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (20.0, 330.0), (20.0, -200.0)
    t.plan = {"intent": "Default plan", "posture": "attack"}
    t.phase = "hold"
    t.battle = dict(battle or {"kind": "field", "ai": "defender", "battle_type": "land_normal",
                                     "text": "BATTLE TYPE FIELD BATTLE: you defend, the player attacks."})
    t.init_men = {}
    for k, v in list(OWN.items()) + list(HIS.items()):
        t.init_men[k] = (DB.get(v[0]) or {}).get("men") or v[1]
    return t, logs


def ratio(t, st, on=True):
    FAR.ARMY1_ON = on
    try:
        return PO.ratio(t, st)
    finally:
        FAR.ARMY1_ON = True


def his_sum(t, st):
    return sum(t.power(u) for u in st["units"] if u["side"] == "E")


def own_sum(t, st):
    return sum(t.power(u) for u in t.own(st))


print("--- 1. battle 2 start: only E1.2 seen")
t, logs = tactician()
st = scene()
r_vis, r_full, r_fld7 = ratio(t, st, False), ratio(t, st), CV.power_ratio(t, st)
check("1a: switch ARMY1_ON on", FAR.ARMY1_ON is True)
check("1b: visible view (switch off) reproduces the game: ratio %.2f from E1.2 alone (game 10.65)" % r_vis,
      r_vis is not None and r_vis > 5.0, r_vis)
check("1c: ARMY1 ratio %.2f = own power / power of all his 6 units, the FLD7 whole-army value %.2f (game 1.45)" % (
      r_full, r_fld7), abs(r_full - own_sum(t, st) / his_sum(t, st)) < 1e-6 and abs(r_full - r_fld7) <= 0.03 * r_fld7
      and 1.0 <= r_full <= 2.0, (r_full, r_fld7))
check("1d: hidden positions never matter: his hidden units 900 m elsewhere give the same ratio",
      abs(ratio(t, scene(32, shift=900.0)) - r_full) < 1e-9)
s = FAR.see(t, st)
check("1e: snapshot: 6 units, 1 seen, 5 hidden, no gap without a prebattle count",
      (s["units"], s["seen"], s["hidden"], s["gap"]) == (6, 1, 5, 0), s)
line = FAR.brief_line(t, st)
check("1f: briefing line 'His full army ...: 6 units, power P, 5 not seen yet'", line is not None
      and "6 units, power %d, 5 not seen yet." % round(his_sum(t, st)) in line, line)
txt = t.briefing(st, ["test"])
check("1g: Tactician.briefing carries the line after 'Enemies out of sight'", line in txt
      and txt.index("Enemies out of sight") < txt.index(line), txt[-300:])

print("--- 2. posture by the full army")
heavy = dict(HIS)
t2, _l = tactician()
st2 = scene(men=1.0, his=dict(heavy, **{"E1.7": ("Rom_Principes_Early_Allied", 200, 120, -220, False),
                                        "E1.8": ("Rom_Principes_Early_Allied", 200, 160, -220, False),
                                        "E1.9": ("Rom_Hastati_Early_Allied", 200, -80, -220, False),
                                        "E1.10": ("Rom_Hastati_Early_Allied", 200, -120, -220, False)}))
for k in ("E1.7", "E1.8", "E1.9", "E1.10"):
    t2.init_men[k] = 200
rv, rf = ratio(t2, st2, False), ratio(t2, st2)
check("2a: a bigger hidden army: visible view says attack (%.2f), the full army says defend or Claude (%.2f)" % (
      rv, rf), PO.pick(rv) == "attack" and PO.pick(rf) != "attack" and rf < 1.3, (rv, rf))

print("--- 3. prebattle count: reinforcements still to come")
t3, _l = tactician({"kind": "field", "ai": "defender", "battle_type": "land_normal", "his_units": 8})
s3 = FAR.see(t3, scene(40))
mean = his_sum(t3, scene(40)) / 6.0
check("3a: prebattle 8 units, 6 in the state: gap 2, total = power + 2 x mean unit power, 8 units",
      s3["gap"] == 2 and abs(s3["total"] - (his_sum(t3, scene(40)) + 2 * mean)) < 1e-6 and s3["units"] == 8, s3)
st41 = scene(41, his=dict(HIS, **{"E2.1": ("Rom_Hastati_Early_Allied", 150, 300, -300, False)}))
t3.init_men["E2.1"] = 200
check("3b: a reinforcement unit appears (E2.1): gap 1", FAR.see(t3, st41)["gap"] == 1, FAR.see(t3, st41))
check("3c: a destroyed unit left out of the state still counts as seen: gap stays 1",
      FAR.see(t3, scene(42, drop=("E1.6",), his=dict(HIS, **{"E2.1": HIS["E1.4"]})))["gap"] == 1)
gd = tempfile.mkdtemp(prefix="twai_army1_")
pb = os.path.join(gd, "twai_prebattle.txt")
with open(pb, "w", encoding="utf-8") as f:
    f.write("pb.battle_type=land_normal\nplayer_faction=rom_rome\nattacker.faction=rom_rome\nattacker.units=9\n"
            "defender.faction=rom_epirus\ndefender.units=10\n")
t4, _l = tactician()
t4.game_dir = gd
t5, _l = tactician({"kind": "field", "ai": "defender", "battle_type": "land_river"})
t5.game_dir = gd
check("3d: fresh prebattle file: his (the player's, attacker) count 9; another battle type: no count",
      FAR.his_count(t4) == 9 and FAR.his_count(t5) is None, (FAR.his_count(t4), FAR.his_count(t5)))
os.utime(pb, (time.time() - FAR.FRESH_S - 60,) * 2)
t6, _l = tactician()
t6.game_dir = gd
check("3e: a stale prebattle file gives no count", FAR.his_count(t6) is None)

print("--- 4. cavalry and help (types and men only)")
t7, _l = tactician()
r_ch = CH.army_ratio(t7, scene(50))
FAR.ARMY1_ON = False
r_ch_off = CH.army_ratio(t7, scene(51))
FAR.ARMY1_ON = True
check("4a: CH1b army ratio counts his hidden riders (%.2f); visible view has none (no free rider: %s)" % (
      r_ch, r_ch_off), r_ch < CH.INF and r_ch_off >= CH.INF, (r_ch, r_ch_off))
check("4b: CH1b ratio does not change when his hidden riders stand elsewhere",
      abs(CH.army_ratio(t7, scene(52, shift=700.0)) - r_ch) < 1e-9)
st8 = scene(53)
gen = st8["by_id"]["E1.1"]
blind = FAR.hidden_riders(t7, st8, (gen["x"], gen["z"]), lambda e: CH.rider(t7, e), [])
check("4c: hidden riders as blind copies at the given spot (his general): E1.1, E1.5, E1.6, never their own spot",
      sorted(b["id"] for b in blind) == ["E1.1", "E1.5", "E1.6"] and all(
          (b["x"], b["z"]) == (gen["x"], gen["z"]) and b.get("blind") for b in blind), blind)
thr = JG._threats(t7, t7.own(st8), [b for b in blind if b["id"] != "E1.1"])
check("4d: JG1: his hidden riders become threats at his general's spot", len(thr) >= 1 and all(
    x["pos"] == (gen["x"], gen["z"]) for x in thr), thr)
own8 = t7.own(st8)
vis8 = [u for u in st8["units"] if u["side"] == "E" and u["visible"]]
team8 = [u for u in own8 if u["id"] in ("A1.4", "A1.5", "A1.1")]
FAR.see(t7, st8)
ok_full = GM._army_ok(t7, own8, vis8, team8, [])
FAR.ARMY1_ON = False
ok_vis = GM._army_ok(t7, own8, vis8, team8, [])
FAR.ARMY1_ON = True
check("4e: GH2/DD2 'the army needs them': our riders A1.1, A1.4, A1.5 sent away pass against E1.2 alone, not against his full "
      "army", ok_vis and not ok_full, (ok_vis, ok_full))
grp = GM.group_of(t7, gen, vis8 + blind, own8, 0.0)
check("4f: GH2: the blind riders join his general's group (the ratio decides with them)",
      {"E1.5", "E1.6"} <= {e["id"] for e in grp}, [e["id"] for e in grp])

print("--- 5. switch off")
FAR.ARMY1_ON = False
t9, _l = tactician()
st9 = scene(60)
check("5a: off: no snapshot, no blind riders, total = the visible sum, no briefing line",
      FAR.see(t9, st9) is None and FAR.hidden_riders(t9, st9, (0, 0), lambda e: True) == []
      and FAR.total(t9, [st9["by_id"]["E1.2"]], lambda e: 5.0, st9) == 5.0 and FAR.brief_line(t9, st9) is None
      and "His full army" not in t9.briefing(st9, ["test"]))
FAR.ARMY1_ON = True

print("RESULT army1: %s (%d checks, %d failed)" % ("OK" if not fails else "FAILED", N[0], len(fails)))
raise SystemExit(len(fails))
