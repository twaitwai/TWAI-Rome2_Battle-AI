"""test_twai_ph1.py - PH1: phalanx formation by belief, no false toggles (twai_phalanx.py, switch PHALANX2_ON).
Session 20261112_190916 (siege of Brundisium, TWAI = Epirus A1 defends, the game AI deployed): TWAI's "on" for A1.3
at 19:29:08 switched the deployed phalanx OFF 23 s before the melee with E1.4; A1.5 was refused on the wall at 19:22:20
and banned for the whole battle.
Scene: testdata/ph1_state_t667.txt (own positions and heights from twai_trace_log.txt at t=667, A1.5 at (-133, 74) on
the wall as at its refusal; enemies from twai_plans_log.txt plan 5 (tick 654); E1.4 put 40 m in front of A1.3 at the
West gate, as in the investigation). Unit and ability data from twai_units.json / twai_abilities.json.
Start: python test_twai_ph1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_exec as X
import twai_phalanx as PH
import twai_pikewall as PKW
import twai_tactics as T
import twai_phaltruth as PHT
PHT.PH3_ON = False   # PH3 pin (owner 23.11.: phalanx stays on when running or charging): the old speed reading is checked here
PHT.PH4_ON = False   # PH4 pin (owner 23.11.: latch near his foot): the old march-off and rally guess are checked here

HERE = os.path.dirname(os.path.abspath(__file__))
TD = os.path.join(HERE, "testdata")
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
with open(os.path.join(TD, "ph1_state_t667.txt"), "r", encoding="utf-8") as f:
    TEXT = f.read()
KEY = "dylans_test_2"
T.PHALANX2_ON = True   # this test checks PH1 itself; the last check switches it off
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def scene(tick=667):
    st = X.parse_state(TEXT)
    st["tick"] = tick
    return st


def tactician(logs, kind="siege"):
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": kind, "ai": "defender"}
    return t


def call(t, st, uid, g, foes=None):
    """PH.unit for one unit as Tactician.abilities calls it; returns (lines, skip old code, keys left)."""
    u = st["by_id"][uid]
    keys = set(DB.get(u["type"]).get("active_abilities") or [])
    out = []
    r = PH.unit(t, u, g, keys, t.foes(st) if foes is None else foes, st, out)
    return out, r, keys


def march(t, st, uid, v, t0, t1, dx=1.0):
    """Straight march history of uid along x at v m/s from tick t0 to t1; the unit stands at the t1 point."""
    u = st["by_id"][uid]
    x0 = u["x"] - v * (t1 - t0) * dx
    t.siege_motion.h[uid] = [(k, x0 + v * (k - t0) * dx, u["z"], u.get("alt")) for k in range(t0, t1 + 1)][-40:]


ATT_E14 = {"task": "attack", "target": "E1.4"}

# P1: t=667, A1.3 holds the West gate, E1.4 40 m in front, siege defence deployed by the game AI
logs = []
t, st = tactician(logs), scene()
out, skip, keys = call(t, st, "A1.3", ATT_E14)
check("P1 A1.3 assumed on (game deployment): no toggle", out == [] and "Phalanx: A1.3 assumed on (game deployment)" in logs,
      (out, logs))
check("P1 wish on (holds the street, E1.4 in front 40 m), old code skipped, phalanx key removed, briefing shows ON",
      PH.want(t, st["by_id"]["A1.3"], ATT_E14, {KEY}, t.foes(st), st) == ("on", "holds the street, E1.4 in front 40 m")
      and skip and KEY not in keys and t.ability_on.get("A1.3") == KEY, (skip, keys, t.ability_on))
t, st = tactician([]), scene()
lines = t.abilities(st, [dict(ATT_E14, units=["A1.3"])], t.foes(st))
check("P1 through Tactician.abilities: no line for A1.3", not [l for l in lines if l.startswith("o=A1.3,")], lines)

# P2: passive speed evidence
PKW.PH2_ON = False   # PH2 pin (P2 to P4): PH1's old march-off near his foot (PH2 keeps it on, test_twai_ph2)
check("P2 0.72 m/s of walk 1.25 reads on", PH.verdict(0.72, 1.25) == "on")
check("P2 2.4 m/s of run 2.5 reads off", PH.verdict(2.4, 2.5) == "off" and PH.verdict(1.0, 1.25) is None)
logs = []
t, st = tactician(logs, "land"), scene(700)
g = {"task": "move", "to": [60.0, 78.0], "run": False}       # A1.6 walks 100 m east, no enemy within 40 m
sent = []
for k in (700, 710, 714):
    st = scene(k)
    st["by_id"]["A1.6"]["x"] = -40.0 + 0.72 * (k - 700)
    march(t, st, "A1.6", 0.72, k - 20, k)
    sent += call(t, st, "A1.6", g)[0]
check("P2 field start off, two readings 0.72 / 1.25: seen on, then exactly one off toggle for the march",
      any(l.startswith("Phalanx: A1.6 seen on") for l in logs) and sent == ["o=A1.6,ability,%s" % KEY]
      and PH.state(t).belief["A1.6"] == "off", (sent, logs))
logs = []
t = tactician(logs)
S = PH.state(t)
g = {"task": "move", "to": [200.0, 78.0], "run": True}
sent = []
for k in (700, 710, 714):
    st = scene(k)
    if k == 700:
        call(t, st, "A1.6", g)
        S.belief["A1.6"], S.why["A1.6"] = "unknown", "rout"     # after a rally: unknown, guess off
    st["by_id"]["A1.6"]["x"] = -40.0 + 2.4 * (k - 700)
    march(t, st, "A1.6", 2.4, k - 20, k)
    sent += call(t, st, "A1.6", g)[0]
check("P2 two readings 2.4 / 2.5 on a run: seen off, no toggle",
      sent == [] and S.belief["A1.6"] == "off" and S.sure["A1.6"], (sent, logs, S.belief))

# P3: A1.5 on the wall (alt 17.1 at (-133, 74)) next to E1.2
logs = []
t, st = tactician(logs), scene()
G5 = {"task": "attack", "target": "E1.2"}
out, skip, _ = call(t, st, "A1.5", G5)
check("P3 A1.5 on the wall: no order", out == [] and PH.state(t).high["A1.5"], (out, PH.state(t).high))
t.ability_refused("A1.5", KEY, "unit does not support this special ability")
check("P3 refusal on the wall: no battle ban, log 'try again on the ground'",
      ("A1.5", KEY) not in t.abil_bad and PH.state(t).ban.get("A1.5") == KEY
      and any(l.startswith("Phalanx: A1.5 refused on the wall: try again on the ground") for l in logs), logs)
st = scene(680)
st["by_id"]["A1.5"].update(x=-110.0, z=90.0, alt=2.2)
call(t, st, "A1.5", {"task": "halt"}, [])
check("P3 back on the ground at alt 2.2: the block is lifted", "A1.5" not in PH.state(t).ban
      and any(l.startswith("Phalanx: A1.5 back on the ground") for l in logs), logs)
t.ability_refused("A1.5", KEY, "unit does not support this special ability")
check("P3 refusal on the ground: the old ban for the battle", ("A1.5", KEY) in t.abil_bad, t.abil_bad)

# P4: belief on, fall back 60 m (not in melee): exactly one off toggle
logs = []
t = tactician(logs)
sent = []
for k in range(667, 680):
    st = scene(k)
    st["by_id"]["E1.4"]["x"] = -160.0                     # E1.4 77 m away, no melee
    sent += call(t, st, "A1.3", {"task": "move", "to": [-23.0, 88.0], "run": True})[0]
check("P4 fall back 60 m: exactly one off toggle, log 'off (marches 60 m)'",
      sent == ["o=A1.3,ability,%s" % KEY] and "Phalanx: A1.3 off (marches 60 m)" in logs, (sent, logs))
check("P4 the briefing no longer shows the phalanx ON", "A1.3" not in t.ability_on, t.ability_on)
PKW.PH2_ON = True

# P5: rout then rally
logs = []
t = tactician(logs)
call(t, scene(667), "A1.3", ATT_E14)
st = scene(700)
st["by_id"]["A1.3"]["routing"] = True
call(t, st, "A1.6", {"task": "halt"})                     # any unit's call sweeps the routing units
S = PH.state(t)
check("P5 rout: unknown (routs)", S.belief["A1.3"] == "unknown" and "Phalanx: A1.3 unknown (routs: the formation breaks)"
      in logs, (S.belief, logs))
out = call(t, scene(720), "A1.3", {"task": "halt"}, [])[0]
check("P5 rally, no wish: stays unknown, guess off, no toggle",
      S.belief["A1.3"] == "unknown" and PH.guess(t, S, "A1.3") == "off" and out == [], (S.belief, out))
out = call(t, scene(721), "A1.3", ATT_E14)[0]
check("P5 rally, E1.4 in front: one on toggle (guess off)", out == ["o=A1.3,ability,%s" % KEY], out)

# P6 / P7: keys from the json
check("P6 killing_spree (Short Pike Phalanx) recognised, no speed evidence (stat_speed 1.0)",
      "killing_spree" in PH.phal_keys(DB, "Gre_Foot_Companions") and PH.key_info(DB, "killing_spree") == (True, 1.0),
      PH.phal_keys(DB, "Gre_Foot_Companions"))
check("P6 form_pike_wall is a phalanx key, dylans_test_1 (Defensive Formation) is not",
      PH.key_info(DB, "form_pike_wall")[0] and not PH.key_info(DB, "dylans_test_1")[0])
check("P7 GAR_Gre_Garrisoned_Hoplites -> dylans_test_2, speed factor 0.55",
      PH.phal_keys(DB, "GAR_Gre_Garrisoned_Hoplites") == [KEY] and PH.key_info(DB, KEY) == (True, 0.55))

# P8: field battle, holding a line with the enemy in front
logs = []
t = tactician(logs, "land")
sent = []
for k in (667, 668, 680):
    sent += call(t, scene(k), "A1.3", {"task": "halt"})[0]
check("P8 field start off, holds the line with E1.4 40 m in front: exactly one on toggle",
      sent == ["o=A1.3,ability,%s" % KEY] and "Phalanx: A1.3 assumed off (battle start)" in logs
      and "Phalanx: A1.3 on (holds the line, E1.4 in front 40 m)" in logs, (sent, logs))

# P9: flanked
logs = []
t = tactician(logs)
st = scene()
st["by_id"]["E1.4"].update(x=-83.0, z=103.0)              # 15 m north of A1.3, which faces west
out = call(t, st, "A1.3", {"task": "halt"})[0]
check("P9 NR1d flanked (contact only outside +-60 deg): no toggle, it holds", out == []
      and not any("off" in l for l in logs), (out, logs))

# P10: occupy_zone takes the deployed phalanx up: one "off" with the hand-over, then the game AI leads (unknown)
logs = []
t = tactician(logs)
t.siege_def = lambda: True                                 # the scene has no city map: the way up is given
t.going_up = lambda u, g, st: True
sent = []
for k in (667, 668, 690):
    sent += call(t, scene(k), "A1.6", {"task": "zone", "to": [-120.0, 80.0]})[0]
check("P10 zone hand-over: exactly one off (goes up onto the wall), then unknown under the game AI",
      sent == ["o=A1.6,ability,%s" % KEY] and "Phalanx: A1.6 off (goes up onto the wall)" in logs
      and PH.state(t).belief["A1.6"] == "unknown" and "A1.6" in t.form_up_t, (sent, logs))

# switch off: the old code decides again (it sends the toggle that switched the deployed phalanx off)
T.PHALANX2_ON = False
t, st = tactician([]), scene()
lines = t.abilities(st, [dict(ATT_E14, units=["A1.3"])], t.foes(st))
T.PHALANX2_ON = True
check("switch off: old behaviour, A1.3 gets 'on' at t=667", "o=A1.3,ability,%s" % KEY in lines, lines)

if fails:
    print("RESULT ph1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT ph1: OK (0 errors)")
