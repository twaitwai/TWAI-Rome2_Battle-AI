"""test_twai_so1b.py - SO1b (game test 20261130_151845 battle 3, twai_battlefield.py): the sally check no longer
collides with the stand-off breaker twai_standoff (tac._so1), keeps checking until decided and logs why it waits; a
sally out on open ground runs every field rule (CMD1-9, DD2, GH2, TWO1, DEF2 plain gate, JG1, LV1 plain field,
TERR2 map) and the AI army that sallies out attacks. Data: testdata/so1_prebattle.txt (same profile as battle 3:
seige_battle=true, settlement_unfortified, has_contested_garrison=true, defender in_settlement=true, the player
attacks), testdata/so1_terrain.json (open ground). Frame of test_twai_z24.py.
Start: python twai_dev\\tests\\test_twai_so1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import tempfile
import time

import twai_battlefield as BF
BF.SO1R_ON = False   # SO1 fix 15.12.: this test is about the old attacker/defender flip of a sally (see test_twai_so1r.py for the kept role)
import twai_battlemap as BM
import twai_command as CMD
import twai_detailstrike as DS
import twai_engineposture as EP
import twai_giveup as GU
import twai_javgeneral as JG
import twai_localplan as LP
import twai_standoff as SD
import twai_tactics as T
import twai_terrain
import twai_twofront as TW

HERE = os.path.dirname(os.path.abspath(__file__))
TD = os.path.join(HERE, "testdata")
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
with open(os.path.join(TD, "so1_prebattle.txt"), "r", encoding="utf-8", errors="replace") as f:
    KV = dict(l.rstrip("\n").split("=", 1) for l in f if "=" in l)
with open(os.path.join(TD, "so1_terrain.json"), "r", encoding="utf-8") as f:
    TERRAIN = json.load(f)
twai_terrain.newest_map = lambda game_dir, now=None, pattern="*_terrain.json": None
twai_terrain.map_pending = lambda game_dir, now=None: False
BF.FIELD_CHECK_ON = BF.SO1B_ON = True
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def game():
    """Temporary game folder with the battle 3 profile prebattle file (fresh)."""
    d = tempfile.mkdtemp(prefix="twai_so1b_")
    with open(os.path.join(d, "twai_prebattle.txt"), "w", encoding="utf-8") as f:
        f.write("".join("%s=%s\n" % kv for kv in KV.items()))
    return d


GAME = game()


def tac(kv=None):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.battle = dict(T.battle_kind(kv=kv or KV))
    t.city, t.game_dir = None, GAME
    GU.profile(t)
    return t, logs


def run(t, logs, **kw):
    return BF.check(t, terrain_json=kw.pop("ter", TERRAIN), st={"buildings": {}}, game_dir=GAME, log=logs.append,
                    pending=kw.pop("pending", False), now=kw.pop("now", None))


def standoff(t, tick=40):
    """twai_standoff (also "SO1") writes its dict into tac._so1 from update_phase, as in battle 3."""
    SD._state(t, tick)
    return t.__dict__.get("_so1")


ST = {"tick": 60, "phase": "battle", "units": [], "by_id": {}, "buildings": {}}

print("--- 1. battle 3 profile and the attribute clash")
t, logs = tac()
check("1a: prebattle as battle 3: seige_battle, settlement_unfortified, contested garrison, defender in the settlement, "
      "AI defends a siege", (KV["pb.seige_battle"], KV["pb.battle_type"], KV["pb.has_contested_garrison"],
                             KV["defender.in_settlement"]) == ("true", "settlement_unfortified", "true", "true")
      and t.battle["kind"] == "siege" and t.battle["ai"] == "defender", t.battle)
BF.SO1B_ON = False
t, logs = tac()
standoff(t)
check("1b: switch off (old code): the stand-off dict in tac._so1 stops the check, the siege stays (the bug)",
      not run(t, logs) and t.battle["kind"] == "siege" and not logs, logs)
BF.SO1B_ON = True
t, logs = tac()
so = standoff(t)
ok = run(t, logs)
check("1c: switch on: the check runs past the stand-off dict and switches to a field battle",
      ok and t.battle["kind"] == "field" and BF.decision(t) == "field", logs)
check("1d: the stand-off state stays untouched in tac._so1 (a dict) and twai_standoff keeps using it",
      t.__dict__.get("_so1") is so and isinstance(so, dict) and standoff(t, 41) is so)
check("1e: the AI army sallies out and attacks: ai attacker, sally, sally_field, campaign values kept",
      t.battle["ai"] == "attacker" and t.battle.get("sally") is True and t.battle.get("sally_field") is True
      and t.battle.get("campaign_kind") == "siege" and t.battle.get("campaign_ai") == "defender", t.battle)
check("1f: log 'Sally out: ... field battle, AI attacks' once, a second call is False", any(
    l.startswith("Sally out:") and l.endswith("AI attacks") for l in logs) and not run(t, logs), logs)
p = GU.profile(t)
check("1g: give-up profile field attack", (p["kind"], p["side"]) == ("field", "attack"), p)

print("--- 2. undecided: keeps checking after the start, logs the reason")
t, logs = tac()
standoff(t)
t0 = time.time()
r1 = run(t, logs, pending=True, now=t0)
r2 = run(t, logs, pending=True, now=t0 + BF.RECHECK_S + 0.1)
wait = [l for l in logs if l.startswith("SO1b: sally check undecided")]
check("2a: map evaluation running: undecided, one log line 'SO1b: sally check undecided (the map evaluation still "
      "runs ...)', not repeated within %.0f s" % BF.UNDECIDED_LOG_S, not r1 and not r2 and BF.decision(t) is None
      and len(wait) == 1 and "map evaluation still runs" in wait[0], logs)
run(t, logs, pending=True, now=t0 + BF.UNDECIDED_LOG_S + 0.5)
check("2b: the same reason again after %.0f s" % BF.UNDECIDED_LOG_S,
      len([l for l in logs if l.startswith("SO1b: sally check undecided")]) == 2, logs)
r3 = run(t, logs, pending=False, now=t0 + BF.UNDECIDED_LOG_S + BF.RECHECK_S + 1.0)
check("2c: evaluation over (battle running, stand-off dict present): decided field", r3 and BF.decision(t) == "field"
      and t.battle["kind"] == "field", logs[-3:])

print("--- 3. field rules on an open-ground sally")
t, logs = tac()
run(t, logs)
check("3a: EP.is_field and twai_command.field (CMD1 to CMD9)", EP.is_field(t) and CMD.field(t))
check("3b: BF.open_sally on the tactician and on its battle dict", BF.open_sally(t) and BF.open_sally(t.battle))
check("3c: twai_localplan.plain_field (LV1, TERR2b) takes it as a plain field battle", LP.plain_field(t) == (True, ""),
      LP.plain_field(t))
check("3d: twai_detailstrike.plain (DD2, GH2, DEF2) and twai_twofront.plain (TWO1) open", DS.plain(t, ST)
      and TW.plain(t, ST))
check("3e: JG1 gate open", JG.gate(t, ST) == (True, ""), JG.gate(t, ST))
plan, why = BM.choose(GAME, t.battle, resume=os.path.join(GAME, "no_save.sav"))
check("3f: TERR2: the battle map is chosen (field type for the sally, defender rule without a save)",
      plan is not None and plan["type"] == "land_normal" and plan["source"] == "defender", (plan, why))
ts, _l = tac()
plan2, why2 = BM.choose(GAME, ts.battle, resume=os.path.join(GAME, "no_save.sav"))
check("3g: the undecided siege gets no field map", plan2 is None and "siege battle" in why2, why2)

print("--- 4. switch off: the field gates stay shut for a sally")
BF.SO1B_ON = False
t, logs = tac()
run(t, logs)
check("4a: SO1B_ON False (no stand-off dict): SO1 still switches, but no sally_field mark, no open_sally",
      t.battle["kind"] == "field" and not t.battle.get("sally_field") and not BF.open_sally(t), t.battle)
check("4b: plain_field, DD2 plain and JG1 gate refuse the sally as before",
      not LP.plain_field(t)[0] and not DS.plain(t, ST) and not JG.gate(t, ST)[0], (LP.plain_field(t), JG.gate(t, ST)))
BF.SO1B_ON = True

print("--- 5. kept and untouched")
t, logs = tac()
t.city = object()
standoff(t)
check("5a: a city map: decision kept, siege stays, the stand-off dict untouched",
      not run(t, logs) and BF.decision(t) == "kept" and t.battle["kind"] == "siege"
      and isinstance(t.__dict__.get("_so1"), dict), logs)
FIELD = T.battle_kind(kv={"pb.battle_type": "land_normal", "pb.seige_battle": "false", "pb.naval_battle": "false",
                          "player_faction": "rom_rome", "attacker.faction": "rom_rome", "defender.faction": "x"})
t, logs = tac(dict(KV, **{"pb.battle_type": "land_normal", "pb.seige_battle": "false"}))
check("5b: a real field battle: untouched, no log, no open_sally (no sally)", not run(t, logs) and not logs
      and t.battle == FIELD and not BF.open_sally(t), (t.battle, logs))
kv_att = dict(KV, player_faction=KV["defender.faction"])
t, logs = tac(kv_att)
run(t, logs)
check("5c: the player sallies out of his settlement against the AI: the AI defends the field battle",
      t.battle["kind"] == "field" and t.battle["ai"] == "defender" and any(l.endswith("AI defends") for l in logs),
      (t.battle, logs))

print("RESULT so1b: %s (%d checks, %d failed)" % ("OK" if not fails else "FAILED", N[0], len(fails)))
raise SystemExit(len(fails))
