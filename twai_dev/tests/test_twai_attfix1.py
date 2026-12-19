"""test_twai_attfix1.py - ATTFIX1 (Rome II side): the shared code was changed for the Attila port, Rome II must behave as before.
art_siege maps to artillery (Rome II has no such class: nothing changes), the general ability rules and the deployables
forecast keep their Rome II values (no twai_game.py here). The Attila checks live in the Attila repo.
Start: python twai_dev\\tests\\test_twai_attfix1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os

import twai_autobuild as AB
import twai_deployables as D
import twai_genabil as GA
import twai_tactics as T
import twai_units_build as B

DATA = os.path.join(_twaipath.TWAI, "twai_mod", "data")
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def skip(name, why):
    print("SKIP  %s (%s)" % (name, why))


check("01 art_siege maps to artillery, the old classes stay",
      B.ROLE_BY_CLASS.get("art_siege") == "artillery" and B.ROLE_BY_CLASS["art_fld"] == "artillery"
      and B.ROLE_BY_CLASS["inf_mel"] == "melee_inf")
old = {"onager": {"role": "art_siege"}, "x": {"role": "melee_inf"}}
check("02 an old unit json with the raw role art_siege is mapped at load, other roles untouched",
      T.attfix1_roles(old) == 1 and old["onager"]["role"] == "artillery" and old["x"]["role"] == "melee_inf", old)
p = os.path.join(DATA, "twai_units_dei.json")
if os.path.exists(p):
    d = json.load(open(p, encoding="utf-8"))
    before = {k: v.get("role") for k, v in d.items() if isinstance(v, dict)}
    n = T.attfix1_roles(d)
    check("03 the Rome II set: no role changes at load (%d units)" % len(before),
          n == 0 and before == {k: v.get("role") for k, v in d.items() if isinstance(v, dict)}, n)
else:
    skip("03 the Rome II set", "twai_units_dei.json missing")
check("04 no twai_game.py: Rome II ability rules (prefix, scope, no level suffix, no wire keys, same names)",
      GA.ENABLE_PREFIX == "rom_general_ability_enable_" and GA.ENABLE_SCOPE == "this_general" and not GA.LEVEL_SUFFIX
      and GA.WIRE == {} and GA.ABILITY_ENUM == ["battle_rhythm", "inspire", "raise_banner", "rally", "rally_and_inspire",
                                                "second_wind", "war_cry"], (GA.ENABLE_PREFIX, GA.ABILITY_ENUM))
g = GA.GenAbil()
check("05 probes as before, to_wire keeps the lines", set(g.avail) == {"com_rally", "com_inspire_unit"} and g.wire == {}
      and g.to_wire(["o=A1.1,ability,com_rally"]) == ["o=A1.1,ability,com_rally"])
ep = os.path.join(DATA, "twai_general_effects_dei.json")
if os.path.exists(ep):
    eff = json.load(open(ep, encoding="utf-8"))
    base = ["player_faction=Epirus", "attacker.faction=Rome", "defender.faction=Epirus", "attacker.rank=5"]
    w = {}
    k, known = GA.commander_abilities(base + ["attacker.trait=r2_faction_leader_republic_default level=1 points=1"], eff, w)
    check("06 Rome II effects: the faction leader trait opens rally and inspire, no wire keys", known and "com_rally" in k
          and "com_inspire_unit" in k and w == {}, (k, w))
else:
    skip("06 Rome II effects", "twai_general_effects_dei.json missing")
check("07 the deployables constants are the Rome II ones (PER_SET off, this_army, no zero filter)",
      not D.PER_SET and D.SCOPE == "this_army" and not D.SKIP_ZERO)
dp = os.path.join(DATA, D.DATA)
if os.path.exists(dp):
    rdata = json.load(open(dp, encoding="utf-8"))
    kv = {"player_faction": "rom_rome", "attacker.faction": "rom_rome", "defender.faction": "rom_etruscan",
          "defender.in_settlement": "true", "pb.ambush_battle": "true"}
    e = D.expect(rdata, kv)
    g6 = {"deployable_barricade": 2, "deployable_brimstone": 1, "deployable_caltrop": 1, "deployable_sharp_stones": 1,
          "deployable_spiketrap": 2, "deployable_stakes": 1}
    check("08 Rome II forecast: garrison gives the six kinds of the owner's test, the old file is loaded as before",
          e["defender"]["items"] == g6 and (D.load(None) or {}).get("bundles") == rdata["bundles"], e["defender"])
else:
    skip("08 Rome II forecast", "twai_deployables.json missing")
man = {"sets": {"s": {"files": {"units": "u.json"}}}}
check("09 AB1: Rome II needs no deployables file per set (has_deployables True)", AB.has_deployables(man, "s", "."))

print("RESULT attfix1: %s" % ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), "; ".join(fails))))
raise SystemExit(len(fails))
