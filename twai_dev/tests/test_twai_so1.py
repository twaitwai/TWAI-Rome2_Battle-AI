"""test_twai_so1.py - SO1: a sally out on a field map is a field battle in which the AI attacks (twai_battlefield.py).
Session 20261112_154020: the player attacked a small settlement, the garrison sallied out, the battle was fought on an
open field, but twai_prebattle.txt said seige_battle=true / settlement_unfortified. Data: testdata/so1_prebattle.txt
(the session's prebattle file) and testdata/so1_terrain.json (its terrain pass 2: open ground, one wood).
Start: python test_twai_so1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import tempfile
import time
from types import SimpleNamespace

import twai_battlefield as BF
BF.SO1R_ON = False   # SO1 fix 15.12.: this test is about the old attacker/defender flip of a sally (see test_twai_so1r.py for the kept role)
import twai_general2 as G2
import twai_giveup as GU
import twai_overlay as O
import twai_startplan as SP
import twai_tactics as T
import twai_terrain

HERE = os.path.dirname(os.path.abspath(__file__))
TD = os.path.join(HERE, "testdata")
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
with open(os.path.join(TD, "so1_prebattle.txt"), "r", encoding="utf-8", errors="replace") as f:
    KV = dict(l.rstrip("\n").split("=", 1) for l in f if "=" in l)
with open(os.path.join(TD, "so1_terrain.json"), "r", encoding="utf-8") as f:
    TERRAIN = json.load(f)
FIELD = T.battle_kind(kv={"pb.battle_type": "land_normal", "pb.seige_battle": "false", "pb.naval_battle": "false",
                          "player_faction": "rom_rome", "attacker.faction": "rom_rome", "defender.faction": "x"})
NAVAL = T.battle_kind(kv={"pb.battle_type": "naval_normal", "pb.naval_battle": "true", "pb.seige_battle": "true",
                          "player_faction": "rom_rome", "attacker.faction": "rom_rome", "defender.faction": "x"})
BF.FIELD_CHECK_ON = True              # the package under test (check 20 switches it off)
fails = []
N = [0]
CITY_JSON = [None]                    # what the fake twai_terrain.newest_map gives for *_city.json
twai_terrain.newest_map = lambda game_dir, now=None, pattern="*_terrain.json": (
    CITY_JSON[0] if pattern == "*_city.json" else None)
twai_terrain.map_pending = lambda game_dir, now=None: False


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def game(ziele_age=None):
    """Temporary game folder with the session prebattle file and (optionally) twai_stadt_ziele.txt, ziele_age seconds
    older than the prebattle file (negative = newer)."""
    d = tempfile.mkdtemp(prefix="twai_so1_")
    pb = os.path.join(d, "twai_prebattle.txt")
    with open(pb, "w", encoding="utf-8") as f:
        f.write("".join("%s=%s\n" % kv for kv in KV.items()))
    t = time.time()
    os.utime(pb, (t, t))
    if ziele_age is not None:
        sz = os.path.join(d, "twai_stadt_ziele.txt")
        with open(sz, "w", encoding="utf-8") as f:
            f.write("tile=settlement_greek_ports/greek_port_a|small\n")
        os.utime(sz, (t - ziele_age, t - ziele_age))
    return d


def tac(battle=None, city=None):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.battle = dict(battle if battle is not None else T.battle_kind(kv=KV))
    t.city = city
    GU.profile(t)
    return t, logs


def run(t, logs, gd=None, st=None, ter=TERRAIN, **kw):
    return BF.check(t, terrain_json=ter, st=st or {"buildings": {}}, game_dir=gd or game(72000), log=logs.append,
                    pending=kw.pop("pending", False), now=kw.pop("now", None), **kw)


# 1: the session as the campaign wrote it
b0 = T.battle_kind(kv=KV)
check("session prebattle = siege, AI defends", b0["kind"] == "siege" and b0["ai"] == "defender"
      and b0["battle_type"] == "settlement_unfortified", b0)

# 2-6: city None, stale stadt_ziele (20 h older), open terrain: field battle, AI attacks
t, logs = tac()
check("profile before = settlement defend", (t.battle_kind, t.battle_side) == ("settlement", "defend"))
ok = run(t, logs)
b = t.battle
check("switched: kind field, ai attacker, sally", ok and b["kind"] == "field" and b["ai"] == "attacker"
      and b.get("sally") is True, b)
check("campaign fields kept", b.get("campaign_type") == "settlement_unfortified" and b.get("campaign_kind") == "siege"
      and b.get("campaign_ai") == "defender", b)
check("battle text", b["text"] == "BATTLE TYPE FIELD (sally out: campaign said settlement, battlefield is open ground); "
      "you attack", b["text"])
p = GU.profile(t)
check("GU1 profile field attack withdraw", (p["kind"], p["side"], p["after"]) == ("field", "attack", "withdraw")
      and (t.battle_kind, t.battle_side) == ("field", "attack"), p)

# 7: the overlay feed and header
cmd = SimpleNamespace(backend=SimpleNamespace(model="opus", usage=None, tokens=None), latency=None, pending=None, tac=t,
                      ex=SimpleNamespace(feed_groups=lambda: []))
fd = G2.Commander.feed(cmd, {"tick": 30})
check("overlay feed field/attack, header FIELD ATTACKER", fd["giveup"]["kind"] == "field" and fd["giveup"]["side"] ==
      "attack" and O.head_text(fd).endswith("FIELD  ·  ATTACKER"), (fd["giveup"], O.head_text(fd)))

# 8-9: log once, GU text logged again, second call does nothing
sally = [l for l in logs if l.startswith("Sally out: campaign said settlement_unfortified, battlefield is open ground")]
check("GU text logged again", any(l.startswith("Give-up profile: field attack") for l in logs), logs)
again = run(t, logs, now=time.time() + 100)
sally2 = [l for l in logs if l.startswith("Sally out:")]
check("log line once, second call False", len(sally) == 1 and len(sally2) == 1 and again is False, logs)

# 10: start plan picks the field strategy for the attacker
files = SP.strategy_files(t.battle["kind"], t.battle["ai"])
check("start plan: field strategy, is_field", SP.is_field(t) and "strategy_siege_def.md" not in files
      and files[0] == "strategy_field.md", files)

# 11: city map loaded -> unchanged
t, logs = tac(city=SimpleNamespace(walled=False))
check("city map loaded: unchanged", not run(t, logs) and t.battle["kind"] == "siege" and BF.decision(t) == "kept", t.battle)

# 12: city map file of this battle in twai_maps -> unchanged
CITY_JSON[0] = {"tile": "x", "size": "small"}
t, logs = tac()
check("city json of this battle: unchanged", not run(t, logs) and t.battle["kind"] == "siege", logs)
CITY_JSON[0] = None

# 13: b= lines in the state -> unchanged
t, logs = tac()
check("b= building lines: unchanged", not run(t, logs, st={"buildings": {1: {"health": 1.0}}})
      and t.battle["kind"] == "siege", logs)

# 14-15: stadt_ziele fresh -> unchanged; missing -> field
t, logs = tac()
check("fresh stadt_ziele: unchanged", not run(t, logs, gd=game(-5)) and t.battle["kind"] == "siege", logs)
t, logs = tac()
check("no stadt_ziele: field", run(t, logs, gd=game(None)) and t.battle["kind"] == "field", logs)

# 16: terrain with a village / houses -> unchanged; the session terrain is open ground
vil = dict(TERRAIN, points=[{"kind": "village", "cell": [10, 10]}])
houses = dict(TERRAIN, terrain=["HHHHHH" + r[6:] for r in TERRAIN["terrain"][:1]] + TERRAIN["terrain"][1:])
t, logs = tac()
check("terrain: village point / 6 house cells / session open",
      not run(t, logs, ter=vil) and BF.terrain_settlement(houses) and BF.terrain_settlement(TERRAIN) is None, logs)

# 17: map evaluation still running -> undecided, decided later (after RECHECK_S)
t, logs = tac()
t0 = time.time()
r1 = run(t, logs, pending=True, now=t0)
r2 = run(t, logs, pending=False, now=t0 + 0.5)
r3 = run(t, logs, pending=False, now=t0 + BF.RECHECK_S + 0.1)
check("pending: wait, then field", not r1 and not r2 and r3 and t.battle["kind"] == "field", (r1, r2, r3, logs))

# 18-19: real field battle and naval battle untouched
t, logs = tac(FIELD)
check("real field battle untouched", not run(t, logs) and t.battle == FIELD and not logs, t.battle)
t, logs = tac(NAVAL)
check("naval untouched", not run(t, logs) and t.battle["kind"] == "naval" and not logs, t.battle)

# 20: switch off -> old behaviour
BF.FIELD_CHECK_ON = False
t, logs = tac()
check("switch off: siege stays", not run(t, logs) and t.battle["kind"] == "siege" and not logs, t.battle)
BF.FIELD_CHECK_ON = True

# 21-22: Commander.so1: no plan yet -> field prompt, no review; plan given -> new conversation and review
def fake_commander(plans, started):
    t, logs = tac()
    c = SimpleNamespace(tac=t, dir=game(72000), log=logs.append, sp_t0=None, backend=SimpleNamespace(system_prompt="x"),
                        started=started, turns=1 if started else 0, plans=plans, pending=None, calls=[])
    c.setup_s = lambda: c.calls.append(SP.strategy_files(c.tac.battle["kind"], c.tac.battle["ai"]))
    return c


c = fake_commander(0, False)
G2.Commander.so1(c, {"buildings": {}})
check("so1 before the start plan: field prompt, no review", c.calls == [["strategy_field.md"]] and c.turns == 0
      and BF.REASON not in c.tac.ask_reasons, (c.calls, c.turns, c.tac.ask_reasons))
c = fake_commander(1, True)
G2.Commander.so1(c, {"buildings": {}})
check("so1 after a plan: new conversation + review", c.calls == [["strategy_field.md"]] and c.turns >= G2.SESSION_TURNS
      and c.tac.ask_reasons == [BF.REASON], (c.calls, c.turns, c.tac.ask_reasons))

print("\n%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
