"""test_twai_sea.py - SEA: sea battles led by TWAI (twai_naval2.py, owner rules naval.2 to naval.7). Synthetic naval
states (positions in metres, bearing 0 = +z, ship types and Row Hard values from twai_ships_dei_naval.json). Each rule,
the gate (land battles and coastal sieges unchanged), the switch, the Commander hook.
Start: python twai_dev\\tests\\test_twai_sea.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import tempfile
from types import SimpleNamespace

import twai_general2 as G2
import twai_naval2 as NV
import twai_tactics as T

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


GEN = "Gre_Assault_Quinquereme_Admiral_Car"   # admiral quinquereme, can ram, hard_20 (initial 60 s)
MIS = "Gre_Raiding_Hemolia_Car"               # missile ship (shp_mis), can ram, hard_10 (initial 40, active 20, recharge 60)
ART = "Gre_Quinquereme_Ballista"              # artillery ship (shp_art), can ram
NORAM = "CiG_Gallic_Ship"                     # melee ship that cannot ram
TRN = "Supply_Ship_Greek"                     # transport (shp_trn), speed 1.9
ETRI = "Gre_Scorpion_Trireme_Admiral"         # enemy trireme, speed 3.05


def ship(uid, typ, x, z, b, men=60, gen=False, vis=True, kind="ship"):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "bearing": float(b),
            "men": men, "routing": False, "moving": True, "ctl": False, "hidden": False, "visible": vis,
            "under_fire": False, "ammo": 10, "range": 100, "width": 10, "idle": False, "alt": 0.0, "ability": None,
            "sa_read": True, "spear": False, "general": gen}


def state(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "phase": "battle", "caps": None,
            "buildings": {}, "vehicles": {}, "last_seq": None, "end": None}


def fake(kind="naval", ai="defender", hands_off=(), coast=None, db=None):
    lg = []
    tac = SimpleNamespace(battle={"kind": kind, "ai": ai, "battle_type": kind} if kind else None, db=db,
                          hands_off=set(hands_off))
    cmd = SimpleNamespace(tac=tac, dir=tempfile.gettempdir(), log=lg.append, sea_coast=coast)
    cmd.sea = NV.Sea(TABLE, db, lg.append)
    return cmd, lg


def fleet():
    return [ship("A1.1", GEN, -100, -300, 0, gen=True), ship("A1.2", MIS, 0, -300, 0), ship("A1.3", ART, 100, -300, 0),
            ship("E1.1", ETRI, -80, 300, 180, gen=True), ship("E1.2", MIS, 20, 300, 180), ship("E1.3", MIS, 120, 300, 180)]


def by_unit(lines):
    out = {}
    for l in lines:
        f = l[2:].split(",")
        out.setdefault(f[0], []).append(f)
    return out


# --- 1. data: the ship types and Row Hard keys the module uses are in the mod set's files
with open(os.path.join(DATA, "twai_abilities_dei_naval.json"), encoding="utf-8") as f:
    ABIL = json.load(f)
rows = TABLE.get("ships", {})
keys = {r["ability"] for v in rows.values() for r in (v.get("row_hard") or [])}
check("data: ships file has the test types, every row_hard key is an ability of the set, classes art/mis/trn",
      all(t in rows for t in (GEN, MIS, ART, NORAM, TRN, ETRI)) and keys and keys <= set(ABIL)
      and rows[ART]["class"] == "shp_art" and rows[MIS]["class"] == "shp_mis" and rows[TRN]["class"] == "shp_trn"
      and rows[NORAM]["can_ram"] is False, (sorted(keys - set(ABIL)), [t for t in (GEN, MIS, ART) if t not in rows]))
cmd0, _ = fake()
cmd0.tac.db = SimpleNamespace(set_name="dei_naval")
p = NV.ships_path(cmd0)
check("ships_path: the file of the Commander's unit data set", bool(p) and p.endswith("twai_ships_dei_naval.json")
      and os.path.exists(p), p)

# --- 2. gate: sea battle only; land battles and coastal sieges unchanged; switch
land = [ship("A1.1", "Rom_General", 0, -200, 0, kind="cav"), ship("A1.2", "Rom_Hastati", 0, -180, 0, kind="inf"),
        ship("E1.1", "Rom_Hastati", 0, 200, 180, kind="inf")]
siege = [ship("A1.%d" % i, "Rom_Hastati", i * 10, 0, 0, kind="inf") for i in range(1, 15)] \
    + [ship("A1.15", MIS, 0, -400, 0), ship("A1.16", MIS, 50, -400, 0)] \
    + [ship("E1.%d" % i, "Rom_Hastati", i * 10, 300, 180, kind="inf") for i in range(1, 17)]
g = [NV.active(fake("naval")[0], state(1, fleet())), NV.active(fake(None)[0], state(1, fleet())),
     NV.active(fake("field")[0], state(1, land)), NV.active(fake(None)[0], state(1, land)),
     NV.active(fake("siege")[0], state(1, siege)), NV.active(fake(None)[0], state(1, siege))]
check("gate: naval kind and unknown kind with ships >= half on; field, unknown land, siege 2 of 32 ships off",
      g == [True, True, False, False, False, False], g)

# --- 3. naval.5 diekplous while together; naval.2 the defender attacks as the attacker; naval.7 the general's ship
cmd, lg = fake(ai="defender")
lines = NV.tick(cmd, state(100, fleet()))
u = by_unit(lines)
lane_ok = len(u) == 3 and all(len(u[k]) == 1 and u[k][0][1] == "move" and u[k][0][4] == "run" for k in u)
pts = {k: (float(v[0][2]), float(v[0][3]), float(v[0][5])) for k, v in u.items()} if lane_ok else {}
ex = {"A1.1": -80, "A1.2": 20, "A1.3": 120}
check("naval.5 together: every war ship (naval.7: the general's A1.1 too) sails a lane beside its enemy, beyond its "
      "line, bow to the enemy (angle ~0)",
      lane_ok and all(pts[k][1] > 330 and 25 < abs(pts[k][0] - ex[k]) < 60 and min(pts[k][2], 360 - pts[k][2]) < 10
                      for k in pts) and sum(1 for x in lg if x.startswith("SEA: diekplous:")) == 3, (lines, lg[:4]))
cmd_a, _ = fake(ai="attacker")
check("naval.2: the defender's orders equal the attacker's (always attack, no posture rule)",
      NV.tick(cmd_a, state(100, fleet())) == lines, lines)
check("resend: the same lanes are not sent again the next tick", NV.tick(cmd, state(101, fleet())) == [])
fl = fleet()
fl[0]["z"], fl[2]["z"] = 250.0, 250.0   # the fleet sails on together ...
fl[1]["x"], fl[1]["z"] = -20.0, 330.0   # ... and A1.2 is past E1.2's centre line
lines = NV.tick(cmd, state(102, fl))
check("naval.5: past its enemy the ship turns and rams it (attack with melee on)", "o=A1.2,attack,E1.2,melee" in lines
      and not cmd.sea.chaos, lines)

# --- 4. contact: chaotic; naval.3/4 every ship rams with melee on (missile and artillery ships too)
fl = fleet()
fl[0]["x"], fl[0]["z"] = -80.0, 270.0   # A1.1 touches E1.1
lines = NV.tick(cmd, state(103, fl))
u = by_unit(lines)
check("naval.3/4/7 contact = chaotic: every ship (general, missile, artillery) attacks with melee on, none fires",
      cmd.sea.chaos and all(k in u and u[k][0][1] == "attack" and u[k][0][3] == "melee" for k in ("A1.1", "A1.3"))
      and cmd.sea.last["A1.2"][0] == ("attack", "E1.2") and not [x for x in lines if ",fire" in x]
      and any(x.startswith("SEA: chaotic now (contact A1.1") for x in lg), (lines, [x for x in lg if "chaotic" in x]))


def chaos(units, tick=200, hands_off=(), coast=None, db=None):
    c, l = fake(hands_off=hands_off, coast=coast, db=db)
    c.sea.chaos = True
    return c, l, NV.tick(c, state(tick, units))


# --- 5. naval.5 chaotic: ram what is in front, side shown, bow to a threat, hysteresis, retarget
_, _, lines = chaos([ship("A1.2", MIS, 0, 0, 0), ship("E1.1", MIS, 0, 200, 180), ship("E1.2", MIS, 0, -150, 180)])
check("naval.5 chaotic: the enemy in front (200 m) before the one astern (150 m)", lines == ["o=A1.2,attack,E1.1,melee"],
      lines)
_, _, lines = chaos([ship("A1.2", MIS, 0, 0, 0), ship("E1.1", MIS, -40, 200, 169), ship("E1.2", MIS, 40, 200, 270)])
check("naval.5 chaotic: of two enemies ahead the one showing its side, not the one showing its bow",
      lines == ["o=A1.2,attack,E1.2,melee"], lines)
_, lgt, lines = chaos([ship("A1.2", MIS, 0, 0, 0), ship("E1.1", MIS, 0, 140, 90), ship("E1.3", MIS, 100, 0, 270)])
check("naval.5 bow to the enemy: an enemy bearing down on the side (bow at us, 100 m) is rammed first",
      lines == ["o=A1.2,attack,E1.3,melee"] and any("bow to E1.3" in x for x in lgt), (lines, lgt[-1:]))
c, _, lines = chaos([ship("A1.2", MIS, 0, 0, 0), ship("E1.1", MIS, 0, 200, 180)], tick=300)
keep = NV.tick(c, state(301, [ship("A1.2", MIS, 0, 0, 0), ship("E1.1", MIS, 0, 200, 180), ship("E1.2", MIS, 0, 180, 180)]))
swap = NV.tick(c, state(302, [ship("A1.2", MIS, 0, 0, 0), ship("E1.1", MIS, 0, 200, 180), ship("E1.2", MIS, 0, 100, 180)]))
dead = NV.tick(c, state(303, [ship("A1.2", MIS, 0, 0, 0), ship("E1.1", MIS, 0, 200, 180),
                              ship("E1.2", MIS, 0, 100, 180, men=0)]))
check("hysteresis: a slightly better target does not take over, a much better one does; a sunk target: new one at once",
      keep == [] and swap == ["o=A1.2,attack,E1.2,melee"] and dead == ["o=A1.2,attack,E1.1,melee"], (keep, swap, dead))
c, _, first = chaos([ship("A1.2", MIS, 0, 0, 0), ship("E1.1", MIS, 0, 200, 180)], tick=400)
again = [NV.tick(c, state(t, [ship("A1.2", MIS, 0, 0, 0), ship("E1.1", MIS, 0, 200, 180)])) for t in (401, 409, 410)]
check("resend: the same attack again only after ATTACK_RESEND_S (orders expire, no spam that breaks the ram run)",
      first and again[0] == [] and again[1] == [] and again[2] == first, (first, again))
_, _, lines = chaos([ship("A1.4", NORAM, 0, 0, 0), ship("E1.1", MIS, 0, 200, 180)])
check("naval.3: a ship that cannot ram closes in with melee on too (boarding is the game's second step)",
      lines == ["o=A1.4,attack,E1.1,melee"], lines)
_, _, lines = chaos([ship("A1.2", MIS, 0, 0, 0), ship("E1.1", MIS, 0, 200, 180, vis=False)])
check("no visible enemy: no attack, the ship sails at the enemy fleet (bow to it)", len(lines) == 1
      and lines[0].startswith("o=A1.2,move,0.0,200.0,run,0,"), lines)

# --- 6. Row Hard about 50 m before impact, the ship's own times (hard_10: initial 40 s, active 20 s + recharge 60 s)
c, lr, l0 = chaos([ship("A1.2", MIS, 0, 0, 0), ship("E1.1", MIS, 0, 40, 180)], tick=100)
rh = []
for t in (110, 141, 150, 221):
    rh.append([x for x in NV.tick(c, state(t, [ship("A1.2", MIS, 0, 0, 0), ship("E1.1", MIS, 0, 40, 180)]))
               if ",ability," in x])
c, _, _ = chaos([ship("A1.2", MIS, 0, 0, 0), ship("E1.1", MIS, 0, 300, 180)], tick=100)
far = NV.tick(c, state(200, [ship("A1.2", MIS, 0, 0, 0), ship("E1.1", MIS, 0, 300, 180)]))
check("Row Hard: not before initial_s, then once, not during active plus recharge, then again; never for a far target",
      rh == [[], ["o=A1.2,ability,hard_10"], [], ["o=A1.2,ability,hard_10"]] and not [x for x in l0 if ",ability," in x]
      and not [x for x in far if ",ability," in x], (rh, far))

# --- 7. naval.6 transports
_, lt, lines = chaos([ship("A1.5", TRN, 0, 0, 0), ship("E1.1", ETRI, 0, 300, 180)])
check("naval.6: no coast point known: the transport boards the nearest enemy (attack, melee on)",
      lines == ["o=A1.5,attack,E1.1,melee"] and any("no coast point known" in x for x in lt), (lines, lt))
c, lt, lines = chaos([ship("A1.5", TRN, 0, 0, 0), ship("E1.1", ETRI, 0, 600, 180)], coast=[(-100.0, 0.0), (500.0, 0.0)])
arr = NV.tick(c, state(260, [ship("A1.5", TRN, -80, 0, 270), ship("E1.1", ETRI, 0, 600, 180)]))
after = NV.tick(c, state(261, [ship("A1.5", TRN, -80, 0, 270), ship("E1.1", ETRI, 0, 600, 180)]))
check("naval.6: a coast it reaches first: sails there, at the coast to the game AI (release), then no more lines",
      len(lines) == 1 and lines[0].startswith("o=A1.5,move,-100.0,0.0,run,270,") and arr == ["o=A1.5,release"]
      and after == [], (lines, arr, after))
_, lt, lines = chaos([ship("A1.5", TRN, 0, 0, 0), ship("E1.1", ETRI, -300, 200, 180)], coast=[(-300.0, 0.0)])
check("naval.6: a coast an enemy war ship reaches sooner: boards instead", lines == ["o=A1.5,attack,E1.1,melee"]
      and any("too slow, boards instead" in x for x in lt), (lines, lt))
c, lt, lines = chaos([ship("A1.5", TRN, 0, 0, 0), ship("E1.1", ETRI, 0, 600, 180)], coast=[(-200.0, 0.0)])
cut = NV.tick(c, state(230, [ship("A1.5", TRN, -100, 0, 270), ship("E1.1", ETRI, -100, 80, 180)]))
check("naval.6: a coast run cut off by an enemy war ship within INTERCEPT_M turns to boarding",
      lines[0].startswith("o=A1.5,move,") and cut == ["o=A1.5,attack,E1.1,melee"], (lines, cut))
db = SimpleNamespace(get=lambda t: {"role": "melee_inf"} if t == "Rom_Hastati" else {})
_, _, lines = chaos([ship("A1.6", "Rom_Hastati", 0, 0, 0), ship("E1.1", ETRI, 0, 300, 180)], db=db)
sea = NV.Sea(TABLE, db)
check("naval.6: a land unit afloat counts as a transport (speed and radius of the set's transports)",
      sea.info(ship("A1.6", "Rom_Hastati", 0, 0, 0)).transport and lines == ["o=A1.6,attack,E1.1,melee"]
      and sea.info(ship("A1.6", "Rom_Hastati", 0, 0, 0)).speed == 1.9, lines)

# --- 8. hands_off; the Commander hook; switch off; land battle unchanged
_, _, lines = chaos([ship("A1.2", MIS, 0, 0, 0), ship("A1.3", MIS, 50, 0, 0), ship("E1.1", MIS, 0, 200, 180)],
                    hands_off={"A1.2"})
check("hands_off (absolute flight): such a ship gets no line", lines == ["o=A1.3,attack,E1.1,melee"], lines)

DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
gdir = tempfile.mkdtemp(prefix="twai_sea_")


def commander(kind):
    lg = []
    c = G2.Commander(G2.NoBackend(), DB, gdir, lg.append, G2.NullDiag(), None, os.path.join(gdir, "plans.txt"))
    c.setup_done = True
    c.tac.battle = {"kind": kind, "ai": "defender", "battle_type": kind, "text": "BATTLE TYPE test"}
    c.tac.gabil.avail = {}
    c.tac.gabil.known = True
    return c, lg


res = {}
for on in (True, False):
    NV.SEA_ON = on
    c, lg = commander("naval")
    res[on] = (c.tick(state(5, fleet())), lg)
    if on:   # the main loop's sequence: tick, feed, ... close; the fleets close in 25 ticks (lanes, contact, chaos)
        seq, err, sea_chaos = [], None, None
        try:
            c.feed(state(5, fleet()))
            for t in range(6, 31):
                fl = fleet()
                for x in fl:
                    x["z"] += (25.0 if x["side"] == "A" else -2.0) * (t - 5)
                seq.append(c.tick(state(t, fl)))
                c.feed(state(t, fl))
            c.close()
            sea_chaos = c.sea.chaos
        except Exception as e:   # noqa
            err = repr(e)
NV.SEA_ON = True
ship_ids = ("A1.1", "A1.2", "A1.3")
att = {x[2:].split(",")[0] for ls in seq for x in ls if ",attack," in x}
check("Commander hook: in a sea battle the tick sends the naval lines (all three ships, SEA log); 25 closing ticks "
      "with feed and close raise nothing and end in attacks of all three",
      sorted(by_unit(res[True][0])) == list(ship_ids) and any(x.startswith("SEA: sea battle") for x in res[True][1])
      and err is None and att == set(ship_ids) and sea_chaos, (res[True][0], err, att, sea_chaos))
check("switch SEA_ON False: as before, no line for any ship, no SEA log",
      not [x for x in res[False][0] if x[2:].split(",")[0] in ship_ids]
      and not any(x.startswith("SEA") for x in res[False][1]), res[False][0])
field = [ship("A1.1", "Rom_General", 0, -260, 0, kind="cav"), ship("A1.2", "Rom_Hastati_Early_Allied", -20, -200, 0,
                                                                        kind="inf"),
         ship("A1.3", "Rom_Principes_Early_Allied", 20, -200, 0, kind="inf"),
         ship("E1.1", "Rom_Hastati_Early_Allied", 0, 220, 180, kind="inf"),
         ship("E1.2", "Rom_Principes_Early_Allied", 30, 230, 180, kind="inf")]
out = {}
for on in (True, False):
    NV.SEA_ON = on
    c, _ = commander("field")
    out[on] = [c.tick(state(t, field)) for t in (5, 6, 7)]
NV.SEA_ON = True
check("land battle unchanged: a field battle gives the same lines with SEA on and off", out[True] == out[False]
      and any(out[True]), out)

print("RESULT sea: %s (%d checks, %d failed)" % ("OK" if not fails else "FAILED", num[0], len(fails)))
raise SystemExit(len(fails))
