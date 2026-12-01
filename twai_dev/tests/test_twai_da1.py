"""test_twai_da1.py - DA1: with clear superiority the waiting army attacks (twai_defattack.py, hook in
Tactician.update_phase before the engage/pursuit return). Battle 2 of game test G-FX23 (session 20261122_231325):
TWAI battle defender, Claude plan defend, power ratio 2.17, foot 1.09. Synthetic scenes in metres (the line faces +z,
types from twai_units.json), power set per unit. Start: python test_twai_da1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_defattack as DA
import twai_defwait as DW
import twai_pikewall as PKW
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": "Rom_General", "A1.2": "Gre_Bronze_Shield_Pike", "A1.3": "AOR_9_lucanian_hoplites",
         "A1.4": "3c_Ala_Armoured_Steppe_Lancers", "E1.2": "Gal_Shortswordsmen", "E1.3": "AOR_9_lucanian_hoplites"}   # E1.1 would be his general
# battle 2: power 2.17 in all, foot 1.09 (own foot A1.2 + A1.3 = 1.09 against his foot 1.0)
POWER = {"A1.1": 0.50, "A1.2": 0.60, "A1.3": 0.49, "A1.4": 0.58, "E1.2": 0.50, "E1.3": 0.50}
CLAUDE = "Hold with the pike block and let him attack."


def unit(uid, x, z, men=150):
    typ = TYPES[uid]
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": 30.0, "hidden": False, "under_fire": False,
            "range": None, "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, ez):
    pos = {"A1.1": (0, -60), "A1.2": (-16, 0), "A1.3": (16, 0), "A1.4": (70, -20), "E1.2": (-20, ez), "E1.3": (20, ez)}
    us = [unit(k, x, z) for k, (x, z) in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, posture="defend", intent=CLAUDE, phase="hold", power=None, ai="defender", kind="field"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": intent, "posture": posture}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_right"}
    t.phase, t.phase_since, t.step_since = phase, 0, 0
    t.battle = {"kind": kind, "ai": ai}
    pw = dict(POWER, **(power or {}))
    t.power = lambda u: pw.get(u["id"], 0.0)
    return t


def tick(t, k, ez, phase_keep=False):
    st = scene(k, ez)
    line1 = [u for u in t.own(st) if u["id"] in ("A1.2", "A1.3")]
    foes = t.foes(st)
    front = t.front_dist(line1, foes, t.axes()[0])
    if phase_keep:   # engage scene: keep the phase engage as the game had it (the engage switch is not tested here)
        t.phase = "engage"
    t.update_phase(st, line1, foes, front, {})
    return st


def run(t, ticks, ez_of, **kw):
    """Ticks in order; returns the first tick with posture attack (None: never)."""
    for k in ticks:
        tick(t, k, ez_of(k), **kw)
        if t.posture() == "attack":
            return k
    return None


def attack_line(logs):
    return [s for s in logs if "defence becomes attack" in s]


print("--- 1. battle 2: his foot closes, then stands")
logs = []
t = tactician(logs)
closing = lambda k: 400.0 - 1.0 * (k - 100)   # noqa: E731  1 m/s towards us, tick 100 to 199
first = run(t, range(100, 200), closing)
check("1a: his foot closes at 1 m/s for 100 s: posture defend, phase hold (we keep waiting)",
      first is None and t.phase == "hold", (first, attack_line(logs)))
check("1b: DW1 re-check does not attack at 2.17 while DA1 waits (no 'DW1: power ratio' line)",
      not any("DW1: power ratio" in s for s in logs), [s for s in logs if "DW1" in s])
check("1c: log 'DA1: his foot closes at 1.0 m/s: we keep waiting'",
      any(s == "DA1: his foot closes at 1.0 m/s: we keep waiting" for s in logs), [s for s in logs if "DA1" in s])
stop = 300.0
first = run(t, range(200, 300), lambda k: stop)
check("1d: he stands at 300 m: attack after the 30 s stand (tick 230 to 245)", first is not None and 230 <= first <= 245,
      first)
check("1e: log 'DA1: superiority 2.17 (foot 1.09): defence becomes attack'",
      "DA1: superiority 2.17 (foot 1.09): defence becomes attack" in logs, attack_line(logs))
check("1f: posture attack, phase advance", t.posture() == "attack" and t.phase == "advance", (t.posture(), t.phase))

print("--- 2. standoff within 300 m and the phases advance and engage")
logs = []
t = tactician(logs)
# he closes at 0.5 m/s from 290 m for 92 s (within 300 m from the start), then stops
first = run(t, range(100, 260), lambda k: 290.0 - 0.5 * min(k - 100, 92))
check("2a: after 90 s of standoff within 300 m the check comes before the 30 s stand (attack < tick 222)",
      first is not None and first < 222, first)
logs = []
t = tactician(logs, phase="engage")
first = run(t, range(100, 200), lambda k: 140.0, phase_keep=True)
check("2b: phase engage before the main contact (he stands at 140 m): DA1 attacks too, phase advance",
      first is not None and first <= 145 and t.phase == "advance", (first, t.phase, logs[-3:]))
logs = []
t = tactician(logs, phase="advance")
t.step_since = 10 ** 6   # no anchor step in this scene
first = run(t, range(100, 200), lambda k: 300.0)
check("2c: phase advance with posture defend: DA1 attacks too", first is not None, logs[-3:])

print("--- 3. no superiority: never")
logs = []
t = tactician(logs, power={"A1.4": 0.0, "A1.1": 0.0, "A1.2": 0.45, "A1.3": 0.45})   # 0.9, foot 0.9
first = run(t, range(100, 400), lambda k: 300.0)
check("3a: ratio 0.9: never attacks in 300 s", first is None and not attack_line(logs), attack_line(logs))
check("3b: log 'defence goes on' with the numbers",
      any(s.startswith("DA1: power 0.90 (foot 0.90), needs at least 1.3") for s in logs), [s for s in logs if "DA1" in s])
logs = []
t = tactician(logs, power={"A1.2": 0.45, "A1.3": 0.45, "A1.4": 1.27})   # 2.17 in all, foot 0.9
first = run(t, range(100, 300), lambda k: 300.0)
check("3c: ratio 2.17 but foot 0.90: no attack", first is None, attack_line(logs))
logs = []
t = tactician(logs, power={"A1.1": 0.0, "A1.4": 0.11})   # 1.2, foot 1.09
first = run(t, range(100, 300), lambda k: 300.0)
check("3d: Claude plan at 1.20: no attack (needs 1.3)", first is None, attack_line(logs))
logs = []
t = tactician(logs, intent="Default plan: form a line, hold the position.", power={"A1.1": 0.0, "A1.4": 0.0})
first = run(t, range(100, 300), lambda k: 300.0)
check("3e: default plan at 1.09 over 1.0 attacks, gets the attack intent",
      first is not None and t.plan["intent"].startswith("Default plan: form a line, advance and attack"),
      (first, t.plan))

print("--- 4. main contact, other postures, sieges, switch off")
logs = []
t = tactician(logs)
first = run(t, range(100, 200), lambda k: 20.0, phase_keep=True)
check("4a: own foot in melee (main contact): no DA1 attack, 'DA1: main contact' once",
      first is None and sum(s.startswith("DA1: main contact") for s in logs) == 1, [s for s in logs if "DA1" in s])
logs = []
t = tactician(logs, posture="attack", phase="hold")
run(t, range(100, 200), lambda k: 300.0)
check("4b: posture attack: no DA1 line", not any(s.startswith("DA1") for s in logs))
logs = []
t = tactician(logs, kind="siege")
first = run(t, range(100, 200), lambda k: 300.0)
check("4c: siege: no DA1 line, no attack", first is None and not any(s.startswith("DA1") for s in logs))
DA.DA1_ON = False
logs = []
t = tactician(logs)
first = run(t, range(100, 200), closing)
DA.DA1_ON = True
check("4d: switch off: the old engine (DW1 re-check attacks at 2.17 after 10 s while he closes), no DA1 line",
      first == 110 and any("DW1: power ratio 2.17" in s for s in logs) and not any(s.startswith("DA1") for s in logs),
      (first, logs))
logs = []
t = tactician(logs)
t.posture = lambda: 1 / 0
check("4e: an error is caught ('DA1 error'), update returns False",
      DA.update(t, scene(100, 300.0), []) is False and any(s.startswith("DA1 error") for s in logs), logs)

print("--- 5. block attack and the briefing")
logs = []
t = tactician(logs)
t._pkw1 = {"mt": 0, "phal": ["A1.2", "A1.3"]}
k0 = None
for k in range(100, 200):
    t._pkw1["mt"] = k
    tick(t, k, 200.0)
    if t.posture() == "attack":
        k0 = k
        break
rec = t.directives.get("A1.2") or t.directives.get("A1.3")
check("5a: the block gets one attack directive on the enemy foot in front (BA1 moves the whole block)",
      k0 is not None and rec and rec[0]["action"] == "attack" and rec[0]["target"] in ("E1.2", "E1.3")
      and len([u for u in ("A1.2", "A1.3") if u in t.directives]) == 1
      and any(s.startswith("DA1: the block attacks as one (BA1)") for s in logs), (k0, t.directives, logs[-4:]))
t = tactician([])
txt = DA.brief(t)
check("5b: briefing suffix with posture defend names the rule (waits while he closes, 1.3, foot)",
      "Engine rule DA1" in txt and "1.3" in txt and "closes" in txt and "foot" in txt, txt)
t.battle["text"] = "BATTLE TYPE FIELD BATTLE: you defend, the player attacks."
cur = [s for s in t.briefing(scene(100, 300.0), "test").split("\n") if s.startswith("Current plan")]
check("5b2: the briefing line 'Current plan ... (posture defend ...)' carries the rule",
      len(cur) == 1 and "(posture defend, anchor [0, 0]) Engine rule DA1" in cur[0], cur)
t.plan["posture"] = "attack"
check("5c: no suffix with posture attack", DA.brief(t) == "")
t.plan["posture"] = "defend"
DA.DA1_ON = False
check("5d: no suffix with the switch off", DA.brief(t) == "")
DA.DA1_ON = True
check("5e: switch and constants: on by default, 0.3 m/s, 30 s, 90 s, 300 m, 10 s, foot 1.0",
      DA.DA1_ON is True and (DA.DA1_CLOSE_MS, DA.DA1_STAND_S, DA.DA1_STANDOFF_S, DA.DA1_STANDOFF_M, DA.DA1_CHECK_S,
                             DA.DA1_FOOT_MIN) == (0.3, 30, 90, 300.0, 10, 1.0) and DW.DW1_ON and PKW.PKW1_ON)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
