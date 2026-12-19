"""test_twai_dpl2.py - DPL2: deployables of both sides from the campaign situation (twai_deployables.py).
Real data file twai_mod/data/twai_deployables.json (built from the pack dump), synthetic prebattle lines and the
prebattle of the owner's game test 30.11. (sally out of Arretium: the defender had fire pits, stakes, barricades,
deadfall traps, caltrops and slowing stones). Start: python twai_dev\\tests\\test_twai_dpl2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_deployables as D

fails = []
ROOT = os.path.dirname(os.path.dirname(_twaipath.MOD_CODE))
DUMP = os.path.join(ROOT, "twai_dev", "data", "twai_packdump")
SCHEMA = os.path.join(ROOT, "twai_mod", "data", "schema_rom2.ron")
# ATTFIX1: the Rome II / DeI data file is the fixture of this test: the Rome II rules (Attila never loads it, PER_SET)
D.PER_SET, D.SCOPE, D.SKIP_ZERO = False, "this_army", False
DATA = D.load(None) or {}
GARRISON6 = {"deployable_barricade": 2, "deployable_brimstone": 1, "deployable_caltrop": 1,
             "deployable_sharp_stones": 1, "deployable_spiketrap": 2, "deployable_stakes": 1}


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class Tac(object):
    def __init__(self, battle=None):
        self.battle = battle or {}


def pb(**kw):
    base = {"player_faction": "rom_rome", "attacker.faction": "rom_rome", "defender.faction": "rom_etruscan",
            "defender.in_settlement": "false", "defender.has_garrison_residence": "false", "pb.ambush_battle": "false"}
    base.update(kw)
    return ["%s=%s" % (k, v) for k, v in base.items()]


# 1-4: data file
check("01 data file loads", bool(DATA.get("bundles")), sorted(DATA))
check("02 seven deployable kinds with values", len(DATA.get("deployables", {})) == 7 and
      DATA["deployables"].get("deployable_stakes", {}).get("kill_chance") is not None, DATA.get("deployables"))
check("03 DeI pack is in the data, data.pack last", "data.pack" == (DATA.get("packs") or [""])[-1] and
      any("divide_et_impera" in p for p in DATA.get("packs", [])), DATA.get("packs"))
check("04 every garrison bundle gives the six kinds of the owner's test",
      all(DATA["bundles"].get(b) == GARRISON6 for b in DATA["bundles"] if "garrisoned" in b), DATA["bundles"])

# 5-8: stance -> bundle by culture
check("05 Roman faction garrison -> DeI garrisoned_rome",
      D.bundle_of(DATA, D.GARRISON, "rom_etruscan") == "rom_stance_army_garrisoned_rome",
      D.bundle_of(DATA, D.GARRISON, "rom_etruscan"))
check("06 unknown faction garrison -> generic bundle",
      D.bundle_of(DATA, D.GARRISON, "no_such_faction") == "rom_stance_army_garrisoned")
check("07 ambush bundle gives fireballs",
      DATA["bundles"].get(D.bundle_of(DATA, D.AMBUSH, "rom_rome")) == {"deployable_fireball": 1})
check("08 subculture row beats culture row",
      D.bundle_of({"factions": {"f": "sc"}, "subcultures": {"sc": "cu"},
                   "stances": [{"stance": "S", "culture": "cu", "effect_bundle": "b_cu"},
                               {"stance": "S", "culture": "cu", "subculture": "sc", "effect_bundle": "b_sc"},
                               {"stance": "S", "effect_bundle": "b_any"}]}, "S", "f") == "b_sc")

# 9-13: situations
own = os.path.join(ROOT, "twai_dev", "sessions", "20261130_220542", "twai_prebattle.txt")
if os.path.exists(own):
    with open(own, "r", encoding="utf-8", errors="replace") as f:
        ex = D.expect(DATA, D.kv_of(f.read().splitlines()))
else:
    ex = D.expect(DATA, D.kv_of(pb(**{"defender.in_settlement": "true"})))
check("09 owner's test battle: AI defender has the six kinds", ex["defender"]["ai"] and
      ex["defender"]["items"] == GARRISON6, ex["defender"])
check("10 owner's test battle: player attacker none", not ex["attacker"]["ai"] and not ex["attacker"]["items"],
      ex["attacker"])
e = D.expect(DATA, D.kv_of(pb()))
check("11 open field battle: nobody has deployables", not e["attacker"]["items"] and not e["defender"]["items"], e)
e = D.expect(DATA, D.kv_of(pb(**{"pb.ambush_battle": "true"})))
check("12 ambush: attacker fireballs", e["attacker"]["items"] == {"deployable_fireball": 1}, e["attacker"])
e = D.expect(DATA, D.kv_of(pb()), fort="defender")
check("13 fort battle: defender fortified camp items",
      e["defender"]["stance"] == D.SET_CAMP and e["defender"]["items"].get("deployable_barricade", 0) > 0,
      e["defender"])

# 14-19: hooks
logs = []
t = Tac()
r = D.setup(t, None, logs.append, lines=pb(**{"defender.has_garrison_residence": "true"}))
check("14 setup logs one DPL2 line", len(logs) == 1 and logs[0].startswith("DPL2: ") and "up to 1 stakes" in logs[0], logs)
sl = D.start_lines(t)
check("15 start line: AI defender's deployables are yours (up to, maximums), with kill chance", len(sl) == 1 and
      "yours up to 2 barricade" in sl[0] and "kill chance" in sl[0] and "his none" in sl[0] and
      "some or all" in sl[0], sl)
t2 = Tac({"fort": "defender"})
D.setup(t2, None, None, lines=pb(**{"player_faction": "rom_etruscan"}))
sl2 = D.start_lines(t2)
check("16 fort known only in the deployment: start line recomputed", len(sl2) == 1 and "yours" in sl2[0] and
      "fortified camp" in sl2[0], sl2)
t3 = Tac()
D.setup(t3, None, None, lines=pb())
check("17 nobody has deployables: no start line", D.start_lines(t3) == [])
logs = []
check("18 no prebattle: None and a log line", D.setup(Tac(), None, logs.append, lines=[]) is None and
      "unknown" in logs[0], logs)
D.DPL2_ON = False
t4 = Tac()
check("19 switch off: nothing done", D.setup(t4, None, logs.append, lines=pb()) is None and
      D.start_lines(t) == [] and "_dpl2" not in t4.__dict__)
D.DPL2_ON = True

# 20-21: never raises
logs = []
t5 = Tac()
t5.__dict__["_dpl2"] = {"data": {"bundles": None}, "kv": None, "exp": None, "fort": None}
check("20 broken state: start_lines returns []", D.start_lines(t5) == [])
D.load, old = (lambda g: {"stances": 5}), D.load
check("21 broken data: setup logs DPL2 error",
      D.setup(Tac(), None, logs.append, lines=pb(**{"defender.in_settlement": "true"})) is None and
      any(x.startswith("DPL2 error") for x in logs), logs)
D.load = old

# 22-23: hooks in the callers
src = open(os.path.join(_twaipath.MOD_CODE, "twai_general2.py"), encoding="utf-8").read()
check("22 general2 calls DPL.setup in setup", "DPL.setup(self.tac, self.dir, self.log, st=st)" in src and
      src.index("GF.setup(self.tac, st, self.log, self.dir)") < src.index("DPL.setup(self.tac, self.dir, self.log, st=st)"))
src = open(os.path.join(_twaipath.MOD_CODE, "twai_startplan.py"), encoding="utf-8").read()
check("23 startplan adds the DPL2 start line", '__import__("twai_deployables").start_lines(tac, st)' in src)

# 24: the data file is what build() gives from the dump (skipped without the dump)
if os.path.isdir(DUMP) and os.path.exists(SCHEMA):
    import twai_db
    b = D.build(DUMP, DATA.get("packs", []), twai_db.load_schema(SCHEMA))
    check("24 data file equals a fresh build", b["bundles"] == DATA["bundles"] and b["stances"] == DATA["stances"])
else:
    check("24 data file equals a fresh build (no dump: skipped)", True)

# 25: garrison-only side (no army with a general) has no stance (owner game test 30.11., battle 1)
fst = {"units": [{"id": "E1.1", "side": "E"}, {"id": "E1.2", "side": "E"}, {"id": "A1.1", "side": "A"}],
       "nogen_armies": ["E1"]}
own_def = pb(**{"player_faction": "rom_etruscan", "defender.in_settlement": "true"})
g1 = D.expect(DATA, D.kv_of(own_def), st=fst)
t6, logs = Tac(), []
D.setup(t6, None, logs.append, lines=own_def, st=fst)
g2 = D.expect(DATA, D.kv_of(pb(**{"defender.in_settlement": "true", "defender.has_military_force": "false"})))
g3 = D.expect(DATA, D.kv_of(pb(**{"defender.in_settlement": "true"})), st=fst)   # AI defender with a general
check("25 garrison only (st nogen_armies or has_military_force=false): no deployables for that side",
      not g1["defender"]["items"] and g1["defender"]["reason"] == "garrison only" and
      "none (garrison only)" in logs[0] and D.start_lines(t6, fst) == [] and
      not g2["defender"]["items"] and g3["defender"]["items"] == GARRISON6, (g1, logs, g2, g3))

print("RESULT %d fails" % len(fails))
raise SystemExit(len(fails))
