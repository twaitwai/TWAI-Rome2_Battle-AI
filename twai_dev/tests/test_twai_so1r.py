"""test_twai_so1r.py - SO1 fix 15.12. (owner, switch twai_battlefield.SO1R_ON): a sally out keeps the campaign role.
The side that attacked on the campaign map stays the attacker on the open field (and the defender the defender).
Session 20261215_012707 battle 4: AI attacked the settlement, the player sallied out, the field battle was read with
the AI as the defender. Checks marked [off] fail with SO1R_ON False. Start: python twai_dev\\tests\\test_twai_so1r.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import tempfile

import twai_battlefield as BF
import twai_defwait as DW
import twai_engineposture as PS
import twai_giveup as GU
import twai_supattack as SA
import twai_tactics as T
import twai_terrain

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails, N = [], [0]
twai_terrain.newest_map = lambda game_dir, now=None, pattern="*_terrain.json": None
twai_terrain.map_pending = lambda game_dir, now=None: False


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"),
         "E1.1": ("Aux_Ita_Socii_Extraordinarii", "inf"), "E1.2": ("3c_Ala_Alani_Axemen", "inf"),
         "E1.3": ("3c_Ala_Armoured_Steppe_Lancers", "cav")}
POS = {"A1.1": (0, -80), "A1.2": (-30, 0), "A1.3": (30, 0), "E1.1": (-30, 300), "E1.2": (30, 300), "E1.3": (80, 320)}


def unit(uid, x, z, men=150):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick=1, phase="deploy"):
    us = [unit(k, x, z) for k, (x, z) in POS.items()]
    return {"tick": tick, "phase": phase, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def campaign(ai):
    """battle-4-like: an unfortified settlement, the AI is the attacker or the defender, player the other side."""
    kv = {"pb.battle_type": "settlement_unfortified", "pb.seige_battle": "true", "pb.naval_battle": "false",
          "player_faction": "rom_rome",
          "attacker.faction": "rom_liguria" if ai == "attacker" else "rom_rome",
          "defender.faction": "rom_rome" if ai == "attacker" else "rom_liguria"}
    return T.battle_kind(kv=kv)


def tac(battle, power=None):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.battle = dict(battle)
    t.city = None
    GU.profile(t)
    if power is not None:
        t.power = lambda u: power[0] / 3.0 if u["side"] == "A" else power[1] / 3.0
    return t, logs


def sally(t, logs):
    return BF.check(t, terrain_json=None, st={"buildings": {}}, game_dir=tempfile.mkdtemp(prefix="twai_so1r_"),
                    log=logs.append, pending=False)


print("--- as_field keeps the role")
a = campaign("attacker")
check("campaign says AI attacker (setup sanity)", a["ai"] == "attacker" and a["kind"] == "siege", a)
f = BF.as_field(a)
check("1 as_field keeps attacker", f["ai"] == "attacker", f)
d = campaign("defender")
fd = BF.as_field(d)
check("2 as_field keeps defender", fd["ai"] == "defender", fd)
check("3 kind field, battle_type land_sally, sally, sally_field",
      (f["kind"], f["battle_type"], f["sally"], f["sally_field"]) == ("field", "land_sally", True, True), f)
check("4 campaign fields kept", f["campaign_ai"] == "attacker" and f["campaign_kind"] == "siege"
      and f["campaign_type"] == "settlement_unfortified", f)
check("5 text says 'you attack' for the attacker, 'you defend' for the defender",
      f["text"].endswith("you attack") and fd["text"].endswith("you defend"), (f["text"], fd["text"]))
check("6 open_sally still true", BF.open_sally(f) and BF.open_sally(fd))
BF.SO1R_ON = False
check("7 [off] switch off: the old flip (attacker -> defender, defender -> attacker)",
      BF.as_field(a)["ai"] == "defender" and BF.as_field(d)["ai"] == "attacker")
BF.SO1R_ON = True

print("--- check(): log, give-up profile")
t, logs = tac(a)
ok = sally(t, logs)
check("8 check switches to a field battle, ai attacker", ok and t.battle["kind"] == "field" and t.battle["ai"] == "attacker",
      (ok, t.battle))
check("9 log says AI attacks with the SO1 fix note", any("field battle, AI attacks (SO1 fix: the campaign role stays)" in l
                                                         for l in logs), logs)
p = GU.profile(t)
check("10 give-up profile field attack", (p["kind"], p["side"]) == ("field", "attack"), p)
t2, logs2 = tac(d)
sally(t2, logs2)
check("11 defender case: log 'AI defends', give-up field defend",
      any("AI defends (SO1 fix" in l for l in logs2) and GU.profile(t2)["side"] == "defend", logs2)

print("--- posture and the defender modules")
t, logs = tac(a, power=(2.08, 1.0))
sally(t, logs)
dp = t.default_plan(scene())
check("12 PS1 at ratio 2.08: attack", dp["posture"] == "attack", dp)
check("13 DW1 inactive for the attacker (defender() False, waits False)", not DW.defender(t) and not DW.waits(t, scene()))
check("14 DEF2 gate: not the battle defender", SA.gate(t, scene())[0] is False, SA.gate(t, scene()))
t2, logs2 = tac(d, power=(2.08, 1.0))
sally(t2, logs2)
check("15 the defender keeps DW1 (defender() True)", DW.defender(t2))

print("--- full step guard (battle 4 of session 20261215_012707)")


def full_step():
    t, logs = tac(campaign("attacker"), power=(2.08, 1.0))
    sally(t, logs)
    st = scene(1, "deploy")
    t.step(st)
    return t, logs


t, logs = full_step()
check("16 [off] tac.battle ai attacker, kind field after the sally check", t.battle["ai"] == "attacker"
      and t.battle["kind"] == "field", t.battle)
check("17 plan posture attack", (t.plan or {}).get("posture") == "attack", t.plan)
check("18 no siege or village plan: battle_kind field", t.battle_kind == "field", (t.battle_kind, t.plan))
check("19 [off] the give-up profile of the step is field attack", (t.battle_kind, t.battle_side) == ("field", "attack"),
      (t.battle_kind, t.battle_side))
check("20 [off] no 'you defend' / 'AI defends' in the logs", not any("AI defends" in l or "you defend" in l for l in logs), logs)

print("RESULT so1r: %s (%d checks, %d failed)" % ("OK" if not fails else "FAILED", N[0], len(fails)))
raise SystemExit(len(fails))
