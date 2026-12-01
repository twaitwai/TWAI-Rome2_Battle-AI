"""test_twai_wd3.py - WD3 (owner game test 20261125_203230, level easy): no white flag from evade moves while the
battle is not lost; "critical" needs the balance (twai_whiteflag.py, hooks in twai_retreat.directives,
twai_verdict.judge, twai_localreview.situation / r1_escape / step, twai_basecall). Scene: MD1 broke off A1.5's
missile duel, LR1 rule 1 moved it to (128, -145), RW1 made that a withdraw at "critical" 62:38. Also: a real lost
battle still turns a far move into a withdraw, a breaking unit, the hold profile, the verdict label, switch off.
Synthetic scenes, types from twai_units.json. Start: python test_twai_wd3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_genclaude as GC
import twai_localreview as LR
import twai_tactics as T
import twai_verdict as VD
import twai_whiteflag as WD

GC.GW3_ON = False   # GW3 (Claude's withdraw of the general) has its own test

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
SWITCH = WD.WD3_ON


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def kind(bt="land_normal"):
    return T.battle_kind(kv={"pb.battle_type": bt, "pb.seige_battle": "false", "pb.naval_battle": "false",
                             "player_faction": "rom_rome", "attacker.faction": "rom_rome", "defender.faction": "x"})


FIELD, VILLAGE = kind(), kind("settlement_unfortified")
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.3": ("Rom_Principes_Early_Allied", "inf"),
         "A1.4": ("Gal_Axewarriors", "inf"), "A1.5": ("Gre_Light_Cav", "cav"),
         "E1.3": ("Syr_Greek_Levies", "inf"), "E1.6": ("Gre_Light_Cav", "cav")}
CAPS = {"withdraw", "rout", "shot", "fire", "skirmish", "guard"}
# the line A1.3 / A1.4 at z = 0, the enemy line E1.3 at z = 22; A1.5 on the right wing 70 m from the rider E1.6
POS = {"A1.1": (0, -70), "A1.3": (-30, 0), "A1.4": (30, 0), "A1.5": (200, 100), "E1.3": (0, 22), "E1.6": (250, 150)}
EVADE = {"unit": "A1.5", "action": "move", "x": 128, "z": -145, "seconds": 30}   # LR1 rule 1 in 203230
FAR = {"unit": "A1.5", "action": "move", "x": 600, "z": -600, "seconds": 60}     # off the field, no own unit near


def unit(uid, x, z, men=120):
    typ, kd = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kd, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": 20.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick=99):
    us = [unit(k, *v) for k, v in POS.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "vehicles": {}, "caps": set(CAPS)}


def tac(level="critical", battle=FIELD, logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.3": "line1", "A1.4": "line1", "A1.5": "hammer_right"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.caps, t.caps_told = set(CAPS), True
    t.battle = battle
    t.verdict.level, t.verdict.lost = level, level == "lost"
    t.verdict.update = lambda *a, **kw: None
    return t


def lr1(t, d):
    """LR1's path: a keep_plan review through WD.local_set_plan (as twai_localreview.step)."""
    return WD.local_set_plan(t, {"intent": "Local review", "keep_plan": True, "directives": [dict(d)]}, scene(), "LR1")


def claude(t, d):
    return t.set_directives([dict(d)], scene())


def kept(t, uid="A1.5"):
    return uid not in t.withdrawn and (t.directives.get(uid) or ({},))[0].get("action") == "move"


class H1:
    def __init__(self, lvl, score):
        self.lvl, self.sc = lvl, score

    def level(self, uid):
        return self.lvl if uid == "A1.5" else 1

    def score(self, uid):
        return self.sc if uid == "A1.5" else 0


def ind(bal, ro, rf, coh_own=100.0, trend=0.0):
    side = {"fight": 97.0, "rout": 0.0, "dead": 3.0, "free": 97.0, "body": 60.0, "coh": coh_own, "general": True,
            "general_had": True, "power": 1000.0}
    foe = dict(side, fight=100.0, dead=0.0, free=100.0, coh=100.0)
    return {"own": side, "foe": foe, "balance": bal, "rate_own": ro, "rate_foe": rf, "trend": trend}


def duel_sit(evading):
    a15 = {"id": "A1.5", "class": "missile_cav", "arm": "cavalry", "pos": [200, 100], "men": 68, "melee_with": [],
           "missile": True, "role": "hammer_right"}
    if evading:
        a15["evading"] = True
    own = [{"id": "A1.3", "class": "melee_inf", "arm": "melee_foot", "pos": [-30, 0], "men": 120, "melee_with": []},
           {"id": "A1.4", "class": "melee_inf", "arm": "melee_foot", "pos": [30, 0], "men": 120, "melee_with": []}, a15]
    his = [{"id": "E1.3", "class": "melee_inf", "arm": "melee_foot", "pos": [0, 22], "men": 120, "melee_with": []},
           {"id": "E1.4", "class": "missile_inf", "arm": "missile_foot", "pos": [280, 160], "men": 132,
            "melee_with": []}]
    return {"own": own, "his": his, "opposite": {}, "matchup": {"table": {}}, "phase": "engage"}


WHY = ["Plan task broken: A1.5 (E1.4 failed: avoids the missile duel of A1.5 with E1.4, 20:37:18)"]

try:
    WD.WD3_ON = True
    print("--- 1. the 203230 scene: LR1 moves A1.5 out of the lost duel, battle critical 62:38")
    L = []
    t = tac("critical", logs=L)
    w = lr1(t, EVADE)
    check("LR1 evade move at critical: A1.5 is not withdrawn and keeps the move, no 'is a retreat' note",
          kept(t) and not any("is a retreat" in x for x in w), (t.withdrawn, w))
    check("... log 'WD3: A1.5 move to (128, -145) stays a move, no white flag (LR1 evade move)'",
          any(x.startswith("WD3: A1.5 move to (128, -145) stays a move") and "LR1 evade move" in x for x in L), L[-3:])
    t = tac("critical")
    claude(t, EVADE)
    check("Claude's same move at critical stays a move (it ends behind the own line)", kept(t), t.withdrawn)
    t = tac("critical")
    claude(t, FAR)
    check("Claude's far move at critical, battle not lost, unit not breaking: stays a move", kept(t), t.withdrawn)

    print("--- 2. a real lost battle keeps the white flag")
    t = tac("lost")
    w = claude(t, FAR)
    check("verdict lost: the far move becomes a withdraw (warning 'is a retreat')",
          "A1.5" in t.withdrawn and any("is a retreat" in x for x in w), (t.withdrawn, w))
    t = tac("critical")
    t.hopeless = True
    claude(t, EVADE)
    check("hopeless (LOST1 / CMD5c): even the move behind the line is a real retreat, withdraw", "A1.5" in t.withdrawn,
          t.withdrawn)
    t = tac("lost")
    lr1(t, EVADE)
    first = kept(t)
    t.set_directives([dict(t.directives["A1.5"][0])], scene(130)) if first else None   # a queue replay (Z15b)
    check("lost battle, LR1 evade move: never a white flag, also when it comes back from the directive queue",
          first and kept(t), t.withdrawn)

    print("--- 3. the unit about to break, the hold profile")
    t = tac("critical")
    t.h1 = H1(4, 75)
    claude(t, FAR)
    check("A1.5 wavering (H1 level 4, break 75), far move at critical: withdraw", "A1.5" in t.withdrawn, t.withdrawn)
    t = tac("critical")
    t.h1 = H1(4, 75)
    claude(t, EVADE)
    check("A1.5 wavering, move behind the own line: stays a move (it rallies behind the line)", kept(t), t.withdrawn)
    t = tac("critical", VILLAGE)
    w = claude(t, FAR)
    check("hold profile: the move away is refused as before (no withdraw, no directive, 'hold' note)",
          "A1.5" not in t.withdrawn and "A1.5" not in t.directives and any("hold" in x for x in w), (t.withdrawn, w))

    print("--- 4. verdict label and LR1 rule 1")
    v = VD.Verdict()
    check("62:38, losses per minute 2.5 against 0.0 (one loss burst): 'behind', not critical",
          v.judge(ind(62.0, 2.5, 0.0))[0] == "behind", v.judge(ind(62.0, 2.5, 0.0)))
    check("the same burst at balance 45 (the balance) or at 62:38 with a falling trend of -12 points: critical",
          v.judge(ind(45.0, 2.5, 0.0))[0] == "critical" and v.judge(ind(62.0, 2.5, 0.0, trend=-12.0))[0] == "critical")
    check("58:42 with losses 25.6 / 11.4 and the line 63 % against 97 %: critical (two votes against us)",
          v.judge(ind(58.0, 25.6, 11.4, coh_own=63.0))[0] == "critical", v.judge(ind(58.0, 25.6, 11.4, coh_own=63.0)))
    a_on = LR.review(duel_sit(True), WHY)
    a_free = LR.review(duel_sit(False), WHY)
    check("LR1 rule 1: SV1 evades A1.5 already: no directive; not evading: the escape move as before",
          not [d for d in a_on["directives"] if d["unit"] == "A1.5"]
          and [d for d in a_free["directives"] if d["unit"] == "A1.5" and d["action"] == "move"], (a_on, a_free))

    print("--- 5. switch off: as before (the bug)")
    WD.WD3_ON = False
    t = tac("critical")
    w = lr1(t, EVADE)
    off_label = v.judge(ind(62.0, 2.5, 0.0))[0]
    a_off = LR.review(duel_sit(True), WHY)
    check("WD3 off: the LR1 move withdraws A1.5 (white flag), 62:38 burst is critical, LR1 moves the evading A1.5",
          "A1.5" in t.withdrawn and any("is a retreat" in x for x in w) and off_label == "critical"
          and [d for d in a_off["directives"] if d["unit"] == "A1.5"], (t.withdrawn, off_label, a_off))
finally:
    WD.WD3_ON = SWITCH

if fails:
    print("RESULT wd3: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT wd3: OK (0 errors)")
