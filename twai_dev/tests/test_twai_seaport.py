"""test_twai_seaport.py - SEA fix / LND1 fix 12.12.: port mode (twai_seaport.py, hooks in twai_naval2, twai_general2,
twai_landatt, twai_landing, Tactician.ship_handover, twai_tactics.battle_kind). Synthetic port scenes (metres, ship types
from twai_ships_dei_naval.json). Attacker with and without enemy ships, weak attacker, defender stronger by ram or by
boarding, weaker holds, hysteresis, a spot blocked by an enemy ship, battle_kind cases, switch off, and the guard for the
regression of 12.12.: in a port battle NV still leads the TWAI ships when the enemy has ships.
Start: python twai_dev\\tests\\test_twai_seaport.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import tempfile
from types import SimpleNamespace

import twai_general2 as G2
import twai_landatt as LA
import twai_naval2 as NV
import twai_seaport as SPT
import twai_tactics as T

SPT.SEA_DEF_LAND_ON = False   # SEA fix 13.12.: this file tests the old hold (switch off); test_twai_seaport2.py tests the weak defender landing
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DATA = os.path.join(os.path.dirname(MOD_CODE), "data")
TABLE = NV.load_ships(os.path.join(DATA, "twai_ships_dei_naval.json"))
fails = []
num = [0]


def check(name, ok, info=""):
    num[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MIS = "Gre_Raiding_Hemolia_Car"      # missile ship, can ram
GEN = "Gre_Assault_Quinquereme_Admiral_Car"   # heavy, can ram
NORAM = "CiG_Gallic_Ship"            # melee ship that cannot ram
LAND = "Rom_Hastati_Early_Allied"


def ship(uid, typ, x, z, men=60, kind="ship", routing=False):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": routing, "moving": True, "ctl": False, "hidden": False, "visible": True,
            "under_fire": False, "ammo": 10, "range": 100, "width": 10, "idle": False, "alt": 0.0, "ability": None,
            "sa_read": True, "spear": False, "general": False}


def state(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "phase": "battle", "caps": None,
            "buildings": {}, "vehicles": {}, "last_seq": None, "end": None}


def tac_of(kind="siege", ai="attacker"):
    lg = []
    t = SimpleNamespace(battle={"kind": kind, "ai": ai, "battle_type": kind}, db=None, init_men={}, log=lg.append,
                        ship_hand={}, hands_off=set())
    return t, lg


def line_ids(lines):
    return {l[2:].split(",", 1)[0] for l in lines}


# --- 1. data and strength
w = SPT.ram_weights(TABLE)
t0, _ = tac_of()
c, r, b = SPT.ship_value(t0, ship("E1.1", NORAM, 0, 0), TABLE)
c2, r2, b2 = SPT.ship_value(t0, ship("E1.2", GEN, 0, 0, men=30), TABLE)
c3, r3, b3 = SPT.ship_value(t0, ship("E1.3", GEN, 0, 0, men=60), TABLE)
_rt = T.Tactician(T.UnitDB(os.path.join(MOD_CODE, "twai_units.json")), log=lambda *_a: None)
_u = ship("A1.1", MIS, 0, 0)
check("strength: ram weights from the ramming table (light 1, medium 400/300, heavy 800/300), fallback without it; a ship "
      "that cannot ram has no ram strength but boards; a hurt ship counts its hp share",
      w == {"light_ship": 1.0, "medium_ship": 400.0 / 300.0, "heavy_ship": 800.0 / 300.0}
      and SPT.ram_weights({}) == SPT.RAM_W_FALLBACK
      and c is False and r == 0.0 and b > 0 and c2 and c3 and 0 < r2 < r3 and b2 < b3
      and SPT.ship_value(_rt, _u, TABLE)[2] == _rt.power(_u) > 0, (w, c, r, b, r2, r3))
fa = SPT.fleet(t0, [ship("A1.1", MIS, 0, 0), ship("A1.2", MIS, 0, 0)], TABLE)
fe = SPT.fleet(t0, [ship("E1.1", MIS, 0, 0)], TABLE)
check("ratio: equal fleets 1.0, double fleet 2.0, nothing on his side a big number",
      abs(SPT.ratio(fa, fa) - 1.0) < 1e-9 and abs(SPT.ratio(fa, fe) - 2.0) < 1e-9
      and SPT.ratio(fa, {"ram": 0.0, "board": 0.0}) > 10, (SPT.ratio(fa, fe),))

# --- 2. battle_kind
base = {"pb.naval_battle": "true", "pb.battle_type": "settlement_standard", "pb.seige_battle": "true"}
check("battle_kind: naval flag + siege flag + settlement type = siege (a city battle), + village type = settlement",
      T.battle_kind(kv=base)["kind"] == "siege"
      and T.battle_kind(kv={"pb.naval_battle": "true", "pb.battle_type": "settlement_unfortified"})["kind"] == "settlement")
check("battle_kind: naval flag alone and naval_* type stay naval (also with a siege flag)",
      T.battle_kind(kv={"pb.naval_battle": "true", "pb.battle_type": "land_normal"})["kind"] == "naval"
      and T.battle_kind(kv=dict(base, **{"pb.battle_type": "naval_x"}))["kind"] == "naval")
SPT.SEA_PORT_ON = False
off_kind = T.battle_kind(kv=base)["kind"]
SPT.SEA_PORT_ON = True
check("battle_kind: switch off = as before (the naval flag keeps kind naval)", off_kind == "naval", off_kind)

# --- 3. the gate
ships_both = [ship("A1.1", MIS, 0, 0), ship("E1.1", MIS, 600, 0)]
ships_own = [ship("A1.1", MIS, 0, 0)]
land_own = ship("A1.9", LAND, 20, 40, kind="inf")


def cmd_of(kind="siege", ai="attacker"):
    t, lg = tac_of(kind, ai)
    cm = SimpleNamespace(tac=t, dir=tempfile.gettempdir(), log=lg.append, sea_coast=None)
    cm.sea = NV.Sea(TABLE, None, lg.append)
    return cm, lg


cm, _ = cmd_of()
check("gate: a port battle (siege) with ships of both sides is active and a port; only TWAI ships: not active (plain landing)",
      NV.active(cm, state(1, ships_both + [land_own])) and NV.port(cm, state(1, ships_both))
      and not NV.active(cm, state(1, ships_own + [land_own])))
check("gate: settlement is a port too; field and naval kinds as before (naval: pure sea battle, no port)",
      NV.active(cmd_of("settlement")[0], state(1, ships_both)) and not NV.active(cmd_of("field")[0], state(1, ships_both))
      and NV.active(cmd_of("naval")[0], state(1, ships_both)) and not NV.port(cmd_of("naval")[0], state(1, ships_both)))
gone = [ship("A1.1", MIS, 0, 0), ship("E1.1", MIS, 600, 0, routing=True)]
SPT.SEA_PORT_ON = False
off_gate = NV.active(cmd_of()[0], state(1, ships_both))
SPT.SEA_PORT_ON = True
check("gate: enemy ships all routing: no port mode; switch off: a siege with ships of both sides is not active (as before)",
      not NV.active(cm, state(1, gone)) and not off_gate)

# --- 4. attacker
t, lg = tac_of("siege", "attacker")
sc = state(10, [ship("A1.1", MIS, 0, 0), ship("A1.2", MIS, 30, 0), ship("E1.1", MIS, 900, 0), land_own])
s = SPT.update(t, sc, TABLE)
check("attacker: enemy ship 900 m away (beyond PORT_CLEAR_M): no fight, LND1 lands as today, NV leads no ship",
      s["port"] and not s["fight"] and not SPT.fight_on(t, sc) and SPT.led_ids(t, sc) == set(), s)
sc = state(11, [ship("A1.1", MIS, 0, 0), ship("A1.2", MIS, 30, 0), ship("E1.1", MIS, 300, 0), land_own])
s = SPT.update(t, sc, TABLE)
check("attacker: an enemy ship within PORT_CLEAR_M of our ships: the fight is on, the landing waits, NV leads both ships",
      s["fight"] and SPT.fight_on(t, sc) and SPT.led_ids(t, sc) == {"A1.1", "A1.2"}
      and any("SEA port: attacker fights first" in x for x in lg), (s, lg))
t.ship_hand = {"A1.1": {"stage": "sail"}, "A1.2": {"stage": "queue"}}
_lt = SimpleNamespace(battle={"kind": "siege", "ai": "attacker"}, siege_att=lambda: True, city=object(), ship_hand={},
                      log=lambda *_a: None, ship_handover=lambda st_, used: [], own=lambda st_: [land_own], extra_lines=[],
                      hands_off=set(), init_men={}, db=None)
_ls = LA.state(_lt)
_ls.update(mode="ships", spot={"A1.2": (5.0, 5.0)})
SPT.update(_lt, sc, TABLE)
LA._groups(_lt, sc, set())
check("attacker: a ship in a landing job (sail) stays with LND1, a queued ship goes to NV while the fight is on; the fight "
      "state is of this tick only", SPT.led_ids(t, sc) == {"A1.2"} and not SPT.fight_on(t, state(12, sc["units"]))
      and not SPT.led_ids(t, dict(sc, phase="deploy")) and _ls["spot"] == {}   # the fight clears the queue spots
      and not _lt.ship_hand, SPT.led_ids(t, sc))
t, lg = tac_of("siege", "attacker")
sp_state = SPT.state(t)
sp_state["spots"] = [(500.0, 0.0)]
sc = state(10, [ship("A1.1", MIS, 0, 0), ship("E1.1", MIS, 700, 0)])
check("attacker: an enemy ship within PORT_CLEAR_M of a harbour landing spot also starts the fight",
      SPT.update(t, sc, TABLE)["fight"])
t, lg = tac_of("siege", "attacker")
weak_sc = state(10, [ship("A1.1", MIS, 0, 0, men=20), ship("E1.1", GEN, 200, 0), ship("E1.2", GEN, 230, 0),
                     ship("E1.3", GEN, 260, 0), ship("E1.4", MIS, 290, 0)])
strong_again = state(11, [ship("A1.1", MIS, 0, 0), ship("A1.2", GEN, 20, 0), ship("A1.3", GEN, 40, 0), ship("E1.1", MIS, 200, 0)])
s = SPT.update(t, weak_sc, TABLE)
check("attacker weak (ratio below PORT_ATT_WEAK): no fight although the enemy is near, NV leads nothing, LND1 weak flag set, "
      "logged; weak is sticky (a later better ratio does not bring the fight back)",
      s["weak"] and not s["fight"] and SPT.weak(t, weak_sc) and SPT.led_ids(t, weak_sc) == set()
      and any("attacker fleet weak" in x for x in lg) and SPT.update(t, strong_again, TABLE)["weak"]
      and not SPT.fight_on(t, strong_again), (s["ratio"], lg))


# --- 5. harbour spots: blocked and farthest first (twai_landatt._free)
slots = [{"i": 0, "q": (0.0, 0.0), "seg": None}, {"i": 1, "q": (200.0, 0.0), "seg": None}, {"i": 2, "q": (400.0, 0.0), "seg": None}]
la_state = {"slots": slots}
t, _ = tac_of("siege", "attacker")
sc_free = state(1, [ship("A1.1", MIS, 0, 900), ship("E1.1", MIS, 20, 0)])   # enemy 20 m from spot 0
free = [sl["i"] for sl in LA._free(t, sc_free, la_state)]
sc_free2 = state(1, [ship("A1.1", MIS, 0, 900), ship("E1.1", MIS, 45, 0)])   # 45 m: not blocking
free2 = [sl["i"] for sl in LA._free(t, sc_free2, la_state)]
check("spot blocked: an enemy ship within PORT_BLOCK_M takes the place out of the free list, one at 45 m does not",
      free == [1, 2] and free2 == [0, 1, 2], (free, free2))
SPT.SEA_PORT_ON = False
free_off = [sl["i"] for sl in LA._free(t, sc_free, la_state)]
SPT.SEA_PORT_ON = True
order = [sl["i"] for sl in SPT.far_first(slots, [ship("E1.1", MIS, 10, 0)])]
check("spot blocked: switch off = as before (the enemy ship does not block); weak attacker: free places farthest from the "
      "enemy ships first", free_off == [0, 1, 2] and order == [2, 1, 0], (free_off, order))

# --- 6. defender: attacks only when stronger, holds otherwise, hysteresis
def defender_scene(tick, own, foes):
    return state(tick, own + foes)


td, lgd = tac_of("siege", "defender")
SPT.state(td)["spots"] = [(0.0, 0.0), (40.0, 0.0)]
own2 = [ship("A1.1", MIS, 200, 0), ship("A1.2", MIS, 230, 0)]
foe_few = [ship("E1.1", MIS, 20, 300), ship("E1.2", NORAM, 50, 300), ship("E1.3", NORAM, 80, 300)]
s = SPT.update(td, defender_scene(10, own2, foe_few), TABLE)
ram_ok = s["mode"] == "attacks" and any(x.startswith("SEA port: defender attacks (ram 2 vs 1, board") for x in lgd)
td2, lgd2 = tac_of("siege", "defender")
own_nr = [ship("A1.1", NORAM, 200, 0), ship("A1.2", NORAM, 230, 0)]
foe_nr = [ship("E1.1", NORAM, 20, 300)]
s = SPT.update(td2, defender_scene(10, own_nr, foe_nr), TABLE)
check("defender stronger by ram (2 ram ships vs 1, logged with the numbers) or by boarding (no ram ships, 2 boarders vs 1): "
      "attacks", ram_ok and s["mode"] == "attacks", (s["mode"], lgd2, lgd))
td3, lgd3 = tac_of("siege", "defender")
s = SPT.update(td3, defender_scene(10, [ship("A1.1", MIS, 200, 0)], [ship("E1.1", MIS, 20, 300), ship("E1.2", MIS, 50, 300)]), TABLE)
check("defender weaker (1 vs 2 ships): holds, logged; fight_on (no landing job for its ships)",
      s["mode"] == "holds" and any("SEA port: defender holds (ram 1 vs 2" in x for x in lgd3)
      and SPT.fight_on(td3, defender_scene(10, [ship("A1.1", MIS, 200, 0)], [ship("E1.1", MIS, 20, 300)])), (s["mode"], lgd3))
# hysteresis: first choice attacks (tick 10); weaker from tick 15 on must hold 10 s; a flip back resets
th, lgh = tac_of("siege", "defender")
SPT.state(th)["spots"] = [(0.0, 0.0)]
strong = lambda tk: defender_scene(tk, own2, foe_few)
weaker = lambda tk: defender_scene(tk, [ship("A1.1", MIS, 200, 0)], [ship("E1.1", MIS, 20, 300), ship("E1.2", MIS, 50, 300)])
modes = {}
for tk in range(10, 51):
    scn = weaker(tk) if 15 <= tk <= 30 else strong(tk)
    modes[tk] = SPT.update(th, scn, TABLE)["mode"]
hyst_a = modes[10] == "attacks" and modes[24] == "attacks" and modes[25] == "holds"
hyst_b = modes[44] == "holds" and modes[45] == "attacks"
th2, _ = tac_of("siege", "defender")
SPT.state(th2)["spots"] = [(0.0, 0.0)]
seq = {}
for tk in range(10, 31):
    flap = weaker(tk) if tk in (15, 25) else strong(tk)   # one weak check at 15 and 25, strong between
    seq[tk] = SPT.update(th2, flap, TABLE)["mode"]
check("hysteresis: weaker from tick 15 still attacks at 24, holds from 25 (10 s held, checked every 5 s); stronger again from "
      "tick 31 holds at 44, attacks at 45; a weak check that does not hold for 10 s never switches (flapping)",
      hyst_a and hyst_b and all(m == "attacks" for m in seq.values()), (modes[24], modes[25], modes[44], modes[45], seq))

# --- 7. NV lines in port mode (twai_naval2.port_lines)
def lines_for(tac, st, out=()):
    cm_ = SimpleNamespace(tac=tac, dir=tempfile.gettempdir(), log=tac.log, sea_coast=None)
    cm_.sea = NV.Sea(TABLE, None, tac.log)
    return NV.port_lines(cm_, st, list(out))


tdh, lgh2 = tac_of("siege", "defender")
SPT.state(tdh)["spots"] = [(0.0, 0.0), (40.0, 0.0)]
own_w = [ship("A1.1", MIS, 200, 0)]
st_far = state(10, own_w + [ship("E1.1", MIS, 20, 600), ship("E1.2", MIS, 50, 600)])
SPT.update(tdh, st_far, TABLE)
ln = lines_for(tdh, st_far)
hold_far = SPT.state(tdh)["mode"] == "holds" and len(ln) == 1 and ",move," in ln[0] and ",attack," not in ln[0]
st_near = state(11, own_w + [ship("E1.1", MIS, 20, 100), ship("E1.2", MIS, 50, 600)])
SPT.update(tdh, st_near, TABLE)
ln = lines_for(tdh, st_near)
check("holding defender: enemy far from the hold point = a move to the hold point, no attack; an enemy ship within "
      "PORT_HOLD_R of it = that ship is attacked (ram run)",
      hold_far and len(ln) == 1 and ln[0].startswith("o=A1.1,attack,E1.1,melee"), (hold_far, ln))
tda, _ = tac_of("siege", "defender")
st_a = state(10, own2 + foe_few)
SPT.update(tda, st_a, TABLE)
ln = lines_for(tda, st_a)
check("attacking defender: every ship rams (naval.2, naval.3) as in a sea battle", line_ids(ln) == {"A1.1", "A1.2"}
      and all(",attack," in l or ",move," in l for l in ln), ln)
land_line = "o=A1.9,move,10.0,20.0,run,0,0"
ship_line = "o=A1.1,move,5.0,5.0,run,0,10"
ln = lines_for(tda, st_a, [land_line, ship_line])
merge_a = land_line in ln and ship_line not in ln and ln[0] == land_line
tdj, _ = tac_of("siege", "defender")
tdj.ship_hand = {"A1.1": {"stage": "sail"}}
SPT.update(tdj, st_a, TABLE)
ln = lines_for(tdj, st_a, [ship_line])
check("merge: a tactician line for a ship NV leads is dropped, a land line stays, NV's lines come after; a ship in a landing "
      "job keeps its LND1 line and gets none from NV, the other ship is NV's",
      merge_a and ship_line in ln and not [l for l in ln if l.startswith("o=A1.1,attack")]
      and any(l.startswith("o=A1.2") for l in ln), ln)
tdw, lgw = tac_of("siege", "attacker")
st_w = state(10, [ship("A1.1", MIS, 0, 0, men=20), ship("E1.1", GEN, 200, 0), ship("E1.2", GEN, 230, 0),
                  ship("E1.3", GEN, 260, 0), ship("E1.4", MIS, 290, 0)])
SPT.update(tdw, st_w, TABLE)
weak_nv_none = lines_for(tdw, st_w) == []

# --- 8. ship_handover: no new landing job while the fight is on (Tactician)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))


def tactician(kind, ai):
    tt = T.Tactician(DB, log=lambda *_a: None)
    tt.battle = {"kind": kind, "ai": ai, "battle_type": kind}
    return tt


tt = tactician("siege", "defender")
st_j = state(10, [ship("A1.1", MIS, 200, 0), ship("E1.1", MIS, 600, 0)])
SPT.update(tt, st_j, TABLE)
tt.ship_handover(st_j)
gated = dict(tt.ship_hand)
SPT.SEA_PORT_ON = False
tt2 = tactician("siege", "defender")
SPT.update(tt2, st_j, TABLE)
tt2.ship_handover(st_j)
SPT.SEA_PORT_ON = True
check("weak attacker: NV gives no line; ship_handover: while the port fight is on no landing job starts for a jobless ship; "
      "switch off: the old job (here: done, no beach)",
      weak_nv_none and gated == {} and "A1.1" in tt2.ship_hand, (weak_nv_none, gated, tt2.ship_hand))

# --- 9. guard (12.12.): the real Commander in a port battle, NV still leads the TWAI ships when the enemy has ships
gdir = tempfile.mkdtemp(prefix="twai_seaport_")


def commander(kind, ai):
    lg = []
    c = G2.Commander(G2.NoBackend(), DB, gdir, lg.append, G2.NullDiag(), None, os.path.join(gdir, "plans.txt"))
    c.setup_done = True
    c.tac.battle = {"kind": kind, "ai": ai, "battle_type": kind, "text": "BATTLE TYPE test"}
    c.tac.gabil.avail = {}
    c.tac.gabil.known = True
    return c, lg


def port_scene(tick):
    return state(tick, [ship("A1.1", MIS, 0, 0), ship("A1.2", MIS, 40, 0), ship("E1.1", MIS, 200, 0), ship("E1.2", MIS, 240, 0),
                        ship("E1.3", MIS, 280, 0)])


err = None
res = {}
for on in (True, False):
    SPT.SEA_PORT_ON = on
    c, lg = commander("settlement", "attacker")
    try:
        res[on] = (c.tick(port_scene(5)), lg)
    except Exception as e:   # noqa: BLE001
        err = repr(e)
        res[on] = ([], lg)
SPT.SEA_PORT_ON = True
ids_on = line_ids(res[True][0])
check("GUARD 12.12.: in a port battle (settlement, attacker) the Commander tick still sends naval lines for the TWAI ships "
      "when the enemy has ships near (the fight is on)", err is None and {"A1.1", "A1.2"} <= ids_on
      and any(x.startswith("SEA port: port battle, TWAI leads") for x in res[True][1]), (err, res[True][0], res[True][1]))
check("switch off: the same scene gives no ship line and no SEA port log (as before)",
      not ({"A1.1", "A1.2"} & line_ids(res[False][0])) and not any("SEA port" in x for x in res[False][1]), res[False])

import twai_navfire as NFG   # port mode: a ship NV does not lead keeps its one fire arrow try (only=)
_cmd = SimpleNamespace(tac=SimpleNamespace(hands_off=set(), game_dir=None), log=lambda *a: None)
_st = {"tick": 1, "units": [{"id": "A1.5", "side": "A", "kind": "ship", "men": 50, "x": 0.0, "z": 0.0, "type": "x"},
                            {"id": "A1.6", "side": "A", "kind": "ship", "men": 50, "x": 0.0, "z": 0.0, "type": "x"}]}
NFG.tick(_cmd, _st, None, only={"A1.5"})
check("NAV2 in port mode: a ship not led (A1.6) is not marked as tried, so its fire arrow try stays",
      "A1.6" not in getattr(getattr(_cmd, "navfire", None), "tried", set()))

print("RESULT seaport: %s (%d checks, %d failed)" % ("OK" if not fails else "FAIL", num[0], len(fails)))
raise SystemExit(len(fails))
