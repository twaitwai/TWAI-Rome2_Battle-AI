"""test_twai_seaport2.py - SEA fix 13.12.: a weaker port defender lands its ships (twai_seaport SEA_DEF_LAND_ON, hooks in
twai_landing._groups log and Tactician.ship_handover via SPT.fight_on). Owner test 13.12.: the defender held at sea with two
war ships and both were sunk, the owner wants them to land like reinforcement ships. Synthetic port scenes (metres, ship types
from twai_ships_dei_naval.json). Weak defender gets landing jobs and is not NV-led, strong defender still fights, attacker
unchanged, rule B R2 unchanged, switch off = old hold, one log line, LND1 job and the no-job log.
Start: python twai_dev\\tests\\test_twai_seaport2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
from types import SimpleNamespace

import twai_landing as LND
LND.LND1_PULL_TEST_FILE = "twai_test_pullfree_never.txt"   # the owner's test file in the game folder must not change this test
import twai_naval2 as NV
import twai_seaport as SPT
import twai_tactics as T
import twai_village as V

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


def ship(uid, typ, x, z, men=60, kind="ship"):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": True, "ctl": False, "hidden": False, "visible": True,
            "under_fire": False, "ammo": 10, "range": 100, "width": 10, "idle": False, "alt": 0.0, "ability": None,
            "sa_read": True, "spear": False, "general": False}


def state(tick, units, phase="battle"):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "phase": phase, "caps": None,
            "buildings": {}, "vehicles": {}, "last_seq": None, "end": None}


def tac_of(kind="settlement", ai="defender"):
    lg = []
    t = SimpleNamespace(battle={"kind": kind, "ai": ai, "battle_type": "settlement_unfortified"}, db=None, init_men={},
                        log=lg.append, ship_hand={}, hands_off=set(), ship_handover=lambda st, used=None: [])
    return t, lg


def line_ids(lines):
    return {l[2:].split(",", 1)[0] for l in lines}


# the owner's scene: 2 war ships against 4 (ram 2 vs 3 in the log: the defender holds)
OWN = [ship("A1.16", GEN, 200, 0), ship("A1.17", GEN, 230, 0)]
FOE4 = [ship("E1.1", GEN, 20, 300), ship("E1.2", GEN, 50, 300), ship("E1.3", GEN, 80, 300), ship("E1.4", MIS, 110, 300)]
FOE1 = [ship("E1.1", MIS, 20, 300)]


def run(ai, own, foes, tick=10, on=True, tac=None, lg=None, is_trn=None):
    SPT.SEA_DEF_LAND_ON = on
    t, l = (tac, lg) if tac is not None else tac_of("settlement", ai)
    sc = state(tick, own + foes)
    s = SPT.update(t, sc, TABLE, is_trn=is_trn)
    return t, l, sc, s


# --- 1. weak defender: holds, lands, not NV-led
t, lg, sc, s = run("defender", OWN, FOE4)
check("weak defender (2 vs 4): mode holds, no fight, no hold at sea: fight_on False", s["mode"] == "holds" and not s["fight"]
      and not SPT.fight_on(t, sc), (s["mode"], s["fight"]))
check("weak defender: NV leads no ship (led_ids empty)", SPT.led_ids(t, sc) == set(), SPT.led_ids(t, sc))
check("log: 'SEA port: defender is weaker: the ships land (2 ships)' exactly once, after the 'defender holds' line",
      lg.count("SEA port: defender is weaker: the ships land (2 ships)") == 1
      and any(x.startswith("SEA port: defender holds") for x in lg), lg)
for tk in range(11, 20):
    SPT.update(t, state(tk, OWN[:1] + FOE4), TABLE)   # a ship died: the number differs, the line must not come again
check("the log line comes once per battle, also when the ship count changes", sum("defender is weaker" in x for x in lg) == 1, lg)

# --- 2. NV port_lines: no NV line for the landing ships
cmd = SimpleNamespace(tac=t, log=lambda *a: None)
cmd.sea = NV.Sea(TABLE, None, lambda *a: None)
t2, lg2, sc2, s2 = run("defender", OWN, FOE4)
tl = NV.port_lines(SimpleNamespace(tac=t2, sea=cmd.sea, log=lambda *a: None, sea_coast=None), sc2, ["o=A1.16,move,1,1"])
check("port_lines: a weak defender's ship keeps its tactician/LND1 line and gets no NV line", tl == ["o=A1.16,move,1,1"], tl)

# --- 3. strong defender still fights
t3, lg3, sc3, s3 = run("defender", OWN + [ship("A1.18", GEN, 260, 0)], FOE1)
check("strong defender (3 vs 1): attacks, fight_on, NV leads all ships, no 'ships land' log",
      s3["mode"] == "attacks" and s3["fight"] and SPT.fight_on(t3, sc3) and SPT.led_ids(t3, sc3) == {"A1.16", "A1.17", "A1.18"}
      and not any("defender is weaker" in x for x in lg3), (s3["mode"], SPT.led_ids(t3, sc3), lg3))

# --- 4. hysteresis: attacks first, flips to holds after PORT_SWITCH_S: fight goes False only then
th, lgh = tac_of("settlement", "defender")
SPT.SEA_DEF_LAND_ON = True
fl = {}
for tk in range(10, 41):
    own_s = OWN + [ship("A1.18", GEN, 260, 0)] if tk < 15 else OWN
    foe_s = FOE1 if tk < 15 else FOE4
    _s = SPT.update(th, state(tk, own_s + foe_s), TABLE)
    fl[tk] = {"mode": _s["mode"], "fight": _s["fight"]}
check("hysteresis: the ships land only when the mode has switched to holds (not at the first weak tick)",
      fl[10]["fight"] and fl[24]["fight"] and fl[25]["mode"] == "holds" and not fl[25]["fight"]
      and sum("defender is weaker" in x for x in lgh) == 1, [(k, v["mode"], v["fight"]) for k, v in fl.items() if k in (14, 24, 25)])

# --- 5. attacker unchanged
ta, lga, sca, sa = run("attacker", OWN, FOE4)
check("attacker unchanged: weak fleet = no fight, lands at once, no 'ships land' defender log",
      sa["weak"] and not sa["fight"] and SPT.led_ids(ta, sca) == set() and not any("defender is weaker" in x for x in lga), (sa, lga))
ta2, lga2, sca2, sa2 = run("attacker", OWN + [ship("A1.18", GEN, 260, 0)], [ship("E1.1", MIS, 300, 0)])
check("attacker unchanged: an enemy ship near the harbour spot or ships = fight, NV leads",
      sa2["fight"] and SPT.led_ids(ta2, sca2) == {"A1.16", "A1.17", "A1.18"}, (sa2["fight"], SPT.led_ids(ta2, sca2)))

# --- 6. rule B R2 unchanged: main force on water and he has ships: the war ships fight (NV)
orig = LND.rb_mode
LND.rb_mode = lambda tac, st: {"mode": "r2", "share": 0.9, "n_foe": 4, "trn": set()}
tr, lgr = tac_of("settlement", "defender")
sc_r = state(10, OWN + FOE4)
SPT.SEA_DEF_LAND_ON = True
sr = SPT.update(tr, sc_r, TABLE, is_trn=lambda u: False)
check("R2 (main force on water, 2 war ships, he has ships): the weak defender's war ships still fight, NV leads them, no land log",
      sr["rb2"] and sr["fight"] and SPT.led_ids(tr, sc_r) == {"A1.16", "A1.17"} and not any("defender is weaker" in x for x in lgr),
      (sr["rb2"], sr["fight"], SPT.led_ids(tr, sc_r), lgr))
tr2, lgr2 = tac_of("settlement", "defender")
tr2.ship_hand["A1.17"] = {"stage": "sail"}   # the transport has its landing job already
sr2 = SPT.update(tr2, sc_r, TABLE, is_trn=lambda u: u["id"] == "A1.17")
check("R2 with one transport that has its job: the war ship is NV's, the transport is not (as before the fix)",
      sr2["fight"] and SPT.led_ids(tr2, sc_r) == {"A1.16"}, SPT.led_ids(tr2, sc_r))
LND.rb_mode = lambda tac, st: {"mode": "r1", "share": 0.1, "n_foe": 4, "trn": set()}
tr3, lgr3 = tac_of("settlement", "defender")
sr3 = SPT.update(tr3, sc_r, TABLE, is_trn=lambda u: False)
check("R1 (main force on land): the weak defender's war ships land (fight False, nobody NV-led)",
      not sr3["rb2"] and not sr3["fight"] and SPT.led_ids(tr3, sc_r) == set(), (sr3["rb2"], sr3["fight"]))
LND.rb_mode = orig

# --- 7. switch off = the old hold
t7, lg7, sc7, s7 = run("defender", OWN, FOE4, on=False)
check("switch off: weak defender holds as before (fight True, NV leads both ships, no 'ships land' log)",
      s7["mode"] == "holds" and s7["fight"] and SPT.fight_on(t7, sc7) and SPT.led_ids(t7, sc7) == {"A1.16", "A1.17"}
      and not any("defender is weaker" in x for x in lg7), (s7["mode"], s7["fight"]))
SPT.SEA_DEF_LAND_ON = True
check("the switch SEA_DEF_LAND_ON exists and is ON by default", SPT.SEA_DEF_LAND_ON is True
      and "SEA_DEF_LAND_ON = True" in open(os.path.join(MOD_CODE, "twai_seaport.py"), encoding="utf-8").read())

# --- 8. port mode off: no port state, no fight
SPT.SEA_PORT_ON = False
t8, lg8, sc8, s8 = run("defender", OWN, FOE4)
SPT.SEA_PORT_ON = True
check("SEA_PORT_ON off: no port state, fight_on False, nothing logged", not s8["port"] and not SPT.fight_on(t8, sc8) and not lg8, lg8)

# --- 9. LND1 village defence (_groups): a weak defender gets landing jobs, a fighting one gets none and a log line
bak = (V.village, LND.pick, LND._his, LND._space_land)
V.village = lambda tac: True
LND.pick = lambda tac, st, m, p, his, s, u, avoid=None: {"q": (300.0, 80.0), "off": (330.0, 80.0), "land": (310.0, 80.0), "safe": True,
                                                         "walk": 300.0, "margin": 400.0, "r": 192.0, "t_total": 100.0}
LND._his = lambda tac, st: []
LND._space_land = lambda tac, uid, r: None


def vil_tac(kind_ai="defender"):
    t, l = tac_of("settlement", kind_ai)
    V.state(t)["model"] = {}
    return t, l


tw, lgw = vil_tac()
scw = state(10, OWN + FOE4)
SPT.update(tw, scw, TABLE)
LND._groups(tw, scw, set())
check("village defence: the weak defender's ships A1.16 and A1.17 get a landing job (stage sail) and the beach log line",
      {"A1.16", "A1.17"} <= set(tw.ship_hand) and all(tw.ship_hand[k]["stage"] == "sail" for k in ("A1.16", "A1.17"))
      and sum("LND1: ship A1.1" in x and "lands at the beach" in x for x in lgw) == 2, (tw.ship_hand, lgw))
check("village defence: after the jobs exist NV leads neither ship (led_ids empty)", SPT.led_ids(tw, scw) == set(), SPT.led_ids(tw, scw))
tf, lgf = vil_tac()
scf = state(10, OWN + [ship("A1.18", GEN, 260, 0)] + FOE1)
SPT.update(tf, scf, TABLE)
LND._groups(tf, scf, set())
LND._groups(tf, scf, set())
check("village defence: a stronger defender (fight on) gets no job, and the reason is logged once per ship",
      not tf.ship_hand and sum("gets no landing job: port mode" in x for x in lgf) == 3, (tf.ship_hand, lgf))
SPT.SEA_DEF_LAND_ON = False
to, lgo = vil_tac()
sco = state(10, OWN + FOE4)
SPT.update(to, sco, TABLE)
LND._groups(to, sco, set())
SPT.SEA_DEF_LAND_ON = True
check("village defence, switch off: the weak defender holds, no job, NV leads (the old hold)",
      not to.ship_hand and SPT.led_ids(to, sco) == {"A1.16", "A1.17"}, (to.ship_hand, lgo))
V.village, LND.pick, LND._his, LND._space_land = bak

# --- 10. city siege path (Tactician.ship_handover): the same gate, a weak defender gets a job
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
tt = T.Tactician(DB, log=lambda *_a: None)
tt.battle = {"kind": "siege", "ai": "defender", "battle_type": "siege"}
tt.beach_target = lambda u: ((300.0, 80.0), (330.0, 80.0), (310.0, 80.0))
sct = state(10, [ship("A1.16", GEN, 200, 0), ship("E1.1", GEN, 20, 300), ship("E1.2", GEN, 50, 300), ship("E1.3", MIS, 80, 300)])
SPT.update(tt, sct, TABLE)
tt.ship_handover(sct)
check("city siege (ship_handover): a weak defender's ship gets the beach job through the same gate",
      "A1.16" in tt.ship_hand and tt.ship_hand["A1.16"].get("stage") in ("sail", "game", "self"), tt.ship_hand)

SPT.SEA_DEF_LAND_ON = True
print("RESULT seaport2: %s (%d checks, %d failed)" % ("OK" if not fails else "FAIL", num[0], len(fails)))
raise SystemExit(len(fails))
