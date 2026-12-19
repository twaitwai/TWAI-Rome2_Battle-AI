"""test_twai_attsea.py - ATT-SEA: sea battles, port fights, ambushes and river battles on Attila data (twai_naval2,
twai_seaport, twai_tactics.battle_kind, twai_river.candidate). Synthetic ships, crews and abilities copied from the Attila
vanilla build (the auto and vanilla Attila sets are built per PC and not tracked): a ram ship with Ramming Speed on its
crew, a fire siphon ship, an archer ship that can neither ram nor board, a boarding ship, a transport, and the MK1212
ramming table (all 0). The Rome II proof uses the tracked DeI file twai_ships_dei_naval.json.
Start: python twai_dev\\tests\\test_twai_attsea.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import tempfile
from types import SimpleNamespace

import twai_naval2 as NV
import twai_river as RIV
import twai_seaport as SPT
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DATA = os.path.join(os.path.dirname(MOD_CODE), "data")
fails = []
num = [0]


def check(name, ok, info=""):
    num[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# --- Attila fixtures (values of the Attila vanilla build, 18.12.)
RAM, FIRE, ARCH, MEL, TRN = ("att_shp_ger_boatment_lib_light_ram", "att_shp_ger_boatment_dro_light_fs",
                             "att_shp_alan_archers_lon_light", "att_shp_ger_marines_lib_medium", "att_shp_cel_transport_heavy")
EMEL = "att_shp_nor_marines_lib_medium"


def row(cls, cat, ram, board, missile, speed=6.0, radius=17.0):
    return {"class": cls, "category": cat, "can_ram": ram, "can_board": board, "row_hard": [], "speed": speed,
            "radius": radius, "crew": {"men": 60, "missile": missile, "melee_attack": 30, "melee_defence": 10}}


ZERO = {a: {b: 0 for b in ("heavy_ship", "light_ship", "medium_ship")} for a in ("heavy_ship", "light_ship", "medium_ship")}
TABLE = {"ships": {RAM: row("shp_stk", "light_ship", True, False, None, 6.2),
                   FIRE: row("shp_fir", "medium_ship", False, False, None, 5.6, 20.0),
                   ARCH: row("shp_mis", "light_ship", False, False, "arrow", 8.5),
                   MEL: row("shp_mel", "medium_ship", False, True, None, 5.0, 20.0),
                   EMEL: row("shp_mel", "medium_ship", False, True, None, 5.0, 20.0),
                   TRN: row("shp_trn", "heavy_ship", False, True, None, 4.5, 25.0)},
         "ramming": ZERO}
ABIL = {
    "att_ramming_speed": {"name": "Ramming Speed!", "passive": False, "active_time": 30.0, "recharge_time": 210.0,
                          "phases": [{"phase": "att_ramming_speed_1", "duration": 20.0, "type": "positive",
                                      "stats": [["scalar_entity_acceleration_modifier", "mult", 2.0],
                                                ["stat_ship_move_speed", "mult", 2.0]]},
                                     {"phase": "att_ramming_speed_2", "duration": 10.0, "type": "negative",
                                      "stats": [["stat_ship_move_speed", "mult", 0.25]]}]},
    "douse_fire": {"name": "Douse Fire", "passive": False, "active_time": 15.0, "recharge_time": 60.0,
                   "phases": [{"phase": "douse_fire", "duration": 15.0, "type": "positive",
                               "stats": [["stat_ship_douse_fire", "mult", 10.0], ["stat_ship_move_speed", "mult", 0.5]]}]},
    "refill_ammo": {"name": "Replenish Ammo", "passive": False, "active_time": 30.0, "recharge_time": 30.0,
                    "phases": [{"phase": "replenish_ammo", "duration": 29.0, "type": "negative",
                                "stats": [["stat_ship_move_speed", "mult", 0.25]]},
                               {"phase": "replenish_ammo_01", "duration": 1.0, "type": "positive",
                                "stats": [["stat_remaining_ammo", "add", 10.0]]}]}}
UNITS = {RAM: {"role": "melee_inf", "abilities": ["att_ramming_speed", "douse_fire"]},
         FIRE: {"role": "melee_inf", "abilities": ["att_ramming_speed", "douse_fire"]},
         ARCH: {"role": "missile_inf", "abilities": ["douse_fire", "refill_ammo"]},
         MEL: {"role": "melee_inf", "abilities": ["douse_fire"]}, EMEL: {"role": "melee_inf", "abilities": ["douse_fire"]},
         TRN: {"role": "melee_inf", "abilities": []}}
_tmp = tempfile.NamedTemporaryFile("w", suffix="_attsea_abil.json", delete=False, encoding="utf-8")
json.dump(ABIL, _tmp)
_tmp.close()
DB = SimpleNamespace(get=lambda t: UNITS.get(t), abil_path=_tmp.name, role_of=lambda u: (UNITS.get(u["type"]) or {}).get("role"))


def ship(uid, typ, x, z, b, men=60, ammo=10):
    return {"id": uid, "side": uid[0], "kind": "ship", "type": typ, "x": float(x), "z": float(z), "bearing": float(b),
            "men": men, "routing": False, "moving": True, "ctl": False, "hidden": False, "visible": True,
            "under_fire": False, "ammo": ammo, "range": 200, "width": 10, "idle": False, "alt": 0.0, "ability": None,
            "sa_read": True, "spear": False, "general": False}


def state(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}}


def sea():
    lg = []
    return NV.Sea(TABLE, DB, lg.append), lg


def lines_of(lines, uid):
    return [l for l in lines if l.startswith("o=%s," % uid)]


# --- 1 to 5: crew abilities and ship info (Attila keeps ship abilities on the crew land unit)
r, f = NV.crew_abilities(DB, RAM)
check("1 ram ship: Row Hard from the crew = att_ramming_speed (x2, active 30, recharge 210, initial 0)",
      r and r["ability"] == "att_ramming_speed" and r["speed_mult"] == 2.0 and r["active_s"] == 30.0
      and r["recharge_s"] == 210.0 and r["initial_s"] == 0.0 and f is None, (r, f))
check("2 Douse Fire (x0.5) and Replenish Ammo (x0.25) are never taken as Row Hard",
      NV.crew_abilities(DB, MEL)[0] is None and NV.crew_abilities(DB, ARCH)[0] is None)
check("3 archer crew: refill = refill_ammo (active 30, recharge 30)",
      (NV.crew_abilities(DB, ARCH)[1] or {}).get("ability") == "refill_ammo")
s0, _ = sea()
ia, ifi, im, ir = (s0.info({"type": t}) for t in (ARCH, FIRE, MEL, RAM))
check("4 shooter = no ram, no boarding, missile crew: archer yes; fire siphon (no missile crew), boarder, ram ship no",
      ia.shooter and not ifi.shooter and not im.shooter and not ir.shooter)
check("5 ram ship: the landing row (.row) stays empty, the SEA crew row is set; the shooter gets the refill row",
      ir.row is None and ir.crew_row and ir.crew_row["ability"] == "att_ramming_speed" and ia.refill
      and ia.crew_row is None)

# --- 6 to 8: orders at the start (fleet together: diekplous) and in the melee
own = [ship("A1.1", RAM, -60, -300, 0), ship("A1.2", ARCH, 0, -300, 0), ship("A1.3", MEL, 60, -300, 0),
       ship("A1.4", FIRE, 120, -300, 0)]
foe = [ship("E1.1", EMEL, -60, 300, 180), ship("E1.2", EMEL, 60, 300, 180)]
s1, lg1 = sea()
out = s1.step(state(100, own + foe))
a2 = lines_of(out, "A1.2")
check("6 start: the archer ship shoots (attack ...,fire), no diekplous lane", len(a2) == 1 and a2[0].endswith(",fire")
      and ",attack,E1." in a2[0], out)
check("7 start: the boarder and the ram ship sail the diekplous lane (move), as in Rome II",
      lines_of(out, "A1.3")[0].split(",")[1] == "move" and lines_of(out, "A1.1")[0].split(",")[1] == "move", out)
sb, lgb = sea()
sb.step(state(100, [ship("A1.1", RAM, -40, -300, 0), ship("A1.3", MEL, 40, -300, 0), ship("A1.2", ARCH, 0, -600, 0)] + foe))
check("7b an archer ship 300 m behind two rammers that sail together does not end the diekplous (no fleet apart)",
      not sb.chaos and not any("fleet apart" in l for l in lgb), lgb)
s2, lg2 = sea()
s2.chaos = True
close = [ship("A1.1", RAM, 0, 0, 0), ship("A1.2", ARCH, 200, 0, 0), ship("A1.4", FIRE, -200, 0, 0),
         ship("E1.1", EMEL, 0, 75, 90), ship("E1.2", EMEL, 200, 150, 90), ship("E1.3", EMEL, -200, 60, 90)]
out = s2.step(state(100, close))
check("8 melee phase: ram ship and fire ship ram (melee), the archer shoots (fire)",
      lines_of(out, "A1.1")[0].endswith(",melee") and lines_of(out, "A1.4")[0].endswith(",melee")
      and lines_of(out, "A1.2")[0].endswith(",fire"), out)

# --- 9 to 11: Row Hard from the crew (Ramming Speed) and no Row Hard for shooters
check("9 ram ship within 50 m of its target: o=A1.1,ability,att_ramming_speed",
      "o=A1.1,ability,att_ramming_speed" in out and any("Row Hard att_ramming_speed" in l for l in lg2), out)
out2 = s2.step(state(200, close))
out3 = s2.step(state(341, close))
check("10 not again within active + recharge (240 s), again after", "o=A1.1,ability,att_ramming_speed" not in out2
      and "o=A1.1,ability,att_ramming_speed" in out3, (out2, out3))
check("11 the fire ship rams with Ramming Speed too; the archer gets no speed ability",
      "o=A1.4,ability,att_ramming_speed" in out and not any(l.startswith("o=A1.2,ability") for l in out), out)

# --- 12 to 13: ammunition refill
s3, lg3 = sea()
s3.chaos = True
dry = [ship("A1.2", ARCH, 0, 0, 0, ammo=0), ship("E1.1", EMEL, 0, 200, 180)]
o1, o2, o3 = s3.step(state(10, dry)), s3.step(state(40, dry)), s3.step(state(71, dry))
check("12 archer ship out of ammunition: o=A1.2,ability,refill_ammo once, again after 60 s",
      "o=A1.2,ability,refill_ammo" in o1 and "o=A1.2,ability,refill_ammo" not in o2 and "o=A1.2,ability,refill_ammo" in o3,
      (o1, o2, o3))
s4, _ = sea()
s4.chaos = True
check("13 with ammunition left: no refill", not any("refill_ammo" in l for l in s4.step(state(10, [ship("A1.2", ARCH, 0, 0, 0, ammo=5), ship("E1.1", EMEL, 0, 200, 180)]))))

# --- 14: emit resends when only the mode changes (melee -> fire on the same target)
s5, _ = sea()
u = ship("A1.3", MEL, 0, 0, 0)
l1 = s5.emit(u, ("attack", "E1.1"), 10)
l2 = s5.emit(u, ("attack", "E1.1", "fire"), 11)
l3 = s5.emit(u, ("attack", "E1.1", "fire"), 12)
check("14 emit: same target, new mode goes out at once, the same order not again", l1 == "o=A1.3,attack,E1.1,melee"
      and l2 == "o=A1.3,attack,E1.1,fire" and l3 is None, (l1, l2, l3))

# --- 15: port defender that holds: the shooter's hold attack is a fire attack
s6, _ = sea()
hold = {"pt": (0.0, 0.0), "r": 150.0}
out = s6.step(state(10, [ship("A1.2", ARCH, 0, 0, 0), ship("E1.1", EMEL, 0, 100, 180)]), port=True, hold=hold, lead={"A1.2"})
check("15 holding port defender: the archer ship shoots at the ship within the hold radius", out == ["o=A1.2,attack,E1.1,fire"], out)

# --- 16 to 18: switches off = the old behaviour
NV.SEA_SHOOT_ON = False
s7, _ = sea()
s7.chaos = True
out = s7.step(state(10, [ship("A1.2", ARCH, 0, 0, 0, ammo=0), ship("E1.1", EMEL, 0, 200, 180)]))
NV.SEA_SHOOT_ON = True
check("16 SEA_SHOOT_ON off: the archer ship rams (melee) and gets no refill, as before", out == ["o=A1.2,attack,E1.1,melee"], out)
NV.SEA_CREW_ROW_ON = False
s8, _ = sea()
s8.chaos = True
out = s8.step(state(100, close))
NV.SEA_CREW_ROW_ON = True
check("17 SEA_CREW_ROW_ON off: no Ramming Speed line", not any("att_ramming_speed" in l for l in out), out)
NV.SEA_REFILL_ON = False
s9, _ = sea()
s9.chaos = True
out = s9.step(state(10, dry))
NV.SEA_REFILL_ON = True
check("18 SEA_REFILL_ON off: the dry archer ship still shoots, no refill", out == ["o=A1.2,attack,E1.1,fire"], out)

# --- 19 to 20: port fight strength with the MK1212 ramming table (all 0): no crash, fallback weights
err = None
try:
    w = SPT.ram_weights(TABLE)
    tac = SimpleNamespace(power=lambda u: 100.0, init_men={}, db=DB)
    fl = SPT.fleet(tac, [ship("A1.1", RAM, 0, 0, 0), ship("A1.3", MEL, 0, 0, 0)], TABLE)
except Exception as e:  # noqa: BLE001
    err, w, fl = e, None, None
check("19 ramming table all 0 (MK1212): ram_weights falls back to light 1 / medium 1.5 / heavy 2, no ZeroDivisionError",
      err is None and w == SPT.RAM_W_FALLBACK, (err, w))
check("20 port fleet strength with that table: 2 ships, 1 can ram", fl and fl["n"] == 2 and fl["n_ram"] == 1, fl)

# --- 21: Rome II unchanged (tracked DeI file): no shooter, no crew ability counts as Row Hard
dei = NV.load_ships(os.path.join(DATA, "twai_ships_dei_naval.json"))
dab = NV.load_ships(os.path.join(DATA, "twai_abilities_dei_naval.json"))
sd = NV.Sea(dei, None, lambda *_: None)
shooters = [t for t in dei.get("ships", {}) if sd.info({"type": t}).shooter]
hits = [k for k, rec in dab.items() if isinstance(rec, dict) and not rec.get("passive") and NV._phases(rec)
        and (NV._stat(NV._phases(rec)[0], "stat_ship_move_speed", "mult") or 0) > 1.0]
check("21 Rome II DeI: 0 of %d ships are shooters, 0 DeI abilities count as a crew Row Hard" % len(dei.get("ships", {})),
      dei.get("ships") and not shooters and not hits, (shooters[:3], hits[:3]))

# --- 22 to 23: battle types (same enum strings in both games' empire.retail.dll)
def bk(bt, naval="false", seige="false", ambush="false"):
    return T.battle_kind(kv={"pb.battle_type": bt, "pb.naval_battle": naval, "pb.seige_battle": seige,
                             "pb.ambush_battle": ambush})["kind"]


check("22 battle kinds: naval_normal naval, land_ambush ambush, settlement_standard with ships siege (port mode), "
      "land_bridge field", bk("naval_normal", "true") == "naval" and bk("land_ambush", ambush="true") == "ambush"
      and bk("settlement_standard", "true", "true") == "siege" and bk("land_bridge") == "field")
tac = SimpleNamespace(battle={"kind": "field", "ai": "defender", "battle_type": "land_bridge"}, city=None,
                      siege_def=lambda: False, siege_att=lambda: False)
c1 = RIV.candidate(tac)[0]
tac.battle = dict(tac.battle, battle_type="land_normal")
check("23 RIV1: land_bridge is a river candidate, land_normal is not", c1 and not RIV.candidate(tac)[0])

try:
    os.unlink(_tmp.name)
except OSError:
    pass
print("RESULT attsea: %s (%d checks, %d failed)" % ("OK" if not fails else "FAILED", num[0], len(fails)))
raise SystemExit(len(fails))
