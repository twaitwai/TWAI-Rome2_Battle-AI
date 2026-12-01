"""test_twai_def2.py - DEF2 (owner 30.11., twai_supattack.py): a superior battle defender in a plain field battle
attacks at 2.5 or more after 20 s (strong); from 1.6 it holds Claude's position while he closes and attacks when he
has not closed for 60 s (he waits); under 1.3 Claude's posture comes back; sieges, villages, ambushes, river crossings,
the attacker side and a bound line are untouched. Synthetic states (metres), types from twai_units.json (frame of
test_twai_z24.py). Start: python twai_dev\\tests\\test_twai_def2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_defwait as DW
import twai_posture as PO
import twai_supattack as SA
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
PIKE, HOP, TAR, RGEN = "Gre_Bronze_Shield_Pike", "Gre_Hoplites", "Gre_Tarantine_Cav", "Gre_Royal_Cav"
HAS, PRI, GEN = "Rom_Hastati", "Rom_Principes", "Rom_General"


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


OWN = {"A1.1": (RGEN, 0, -60), "A1.2": (PIKE, -35, 0), "A1.3": (PIKE, 0, 0), "A1.4": (PIKE, 35, 0),
       "A1.5": (HOP, -20, -40), "A1.6": (HOP, 20, -40), "A1.7": (TAR, -90, -20), "A1.8": (TAR, 90, -20)}


def unit(uid, typ, x, z, men=None):
    d = DB.get(typ) or {}
    kind = "cav" if T.is_cav(DB.role_of({"type": typ})) or typ == GEN else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men or d.get("men") or 100, "routing": False,
            "moving": False, "visible": True, "ammo": None, "general": typ in (GEN, RGEN), "width": 30.0,
            "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def his(n, z):
    """His army: general plus n foot units (hastati, principes) on a line at z."""
    out = {"E1.1": (GEN, 0, z + 40)}
    for i in range(n):
        out["E1.%d" % (i + 2)] = (HAS if i % 2 == 0 else PRI, -90 + 45 * i, z)
    return out


def scene(tick, foe, drop=()):
    us = [unit(k, *v) for k, v in OWN.items() if k not in drop] + [unit(k, *v) for k, v in foe.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(ai="defender", kind="field", btype="land_normal", phase="hold"):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "Hold the high ground with the pike block.", "posture": "defend"}
    t.phase, t.phase_since, t.step_since = phase, 0, 0
    t.battle = {"kind": kind, "ai": ai, "battle_type": btype}
    t.init_men = {}
    return t, logs


def step(t, st):
    for u in st["units"]:
        t.init_men.setdefault(u["id"], u["men"])
    return SA.update(t, st, t.foes(st))


def ratio(t, st):
    for u in st["units"]:
        t.init_men.setdefault(u["id"], u["men"])
    return PO.ratio(t, st)


def say(logs, word):
    return [x for x in logs if x.startswith("DEF2: " + word)]


MID, WEAK, STRONG = 4, 8, 1     # his foot units: ratio about 2, about 1.2, about 4
print("--- 1. switch and values")
check("1a: DEF2_ON on; strong 2.5 for 20 s, superior 1.6, he waits 60 s, closing 0.5 m/s over 20 s, contact 120 s, "
      "back under 1.3", SA.DEF2_ON is True and (SA.DEF2_STRONG, SA.DEF2_HOLD_S, SA.DEF2_RATIO, SA.DEF2_WAIT_S,
                                               SA.DEF2_CLOSE_MS, SA.DEF2_RATE_S, SA.DEF2_CONTACT_S, SA.DEF2_BACK_R)
      == (2.5, 20, 1.6, 60, 0.5, 20, 120, 1.3))

print("--- 2. superior (1.6 to 2.5): hold while he closes, attack when he waits 60 s")
t, logs = tactician()
r_mid = ratio(t, scene(100, his(MID, 400)))
for k in range(0, 40):   # he walks in at 1.5 m/s for 40 s: 400 m -> 340 m
    step(t, scene(100 + k, his(MID, 400 - 1.5 * k)))
check("2a: ratio %.2f; he closes at 1.5 m/s for 40 s: posture defend, phase hold, log 'DEF2: he closes ... hold "
      "Claude's position'" % r_mid, 1.6 <= r_mid < 2.5 and t.posture() == "defend" and t.phase == "hold"
      and say(logs, "he closes") and "hold Claude's position" in say(logs, "he closes")[0], (r_mid, logs))
k, w0 = 40, None
while w0 is None and k < 80:   # he stops at 340 m; the 20 s window sees his walk fade out
    step(t, scene(100 + k, his(MID, 340)))
    w0 = t._def2["wait"]
    k += 1
while 100 + k < w0 + 59:
    step(t, scene(100 + k, his(MID, 340)))
    k += 1
check("2b: he stopped (no closing from tick %s): 59 s later still defend (DW1's timer wait goes on), log 'DEF2: he "
      "does not close'" % w0, w0 is not None and t.posture() == "defend" and t.phase == "hold"
      and DW.waits(t, scene(100 + k, his(MID, 340))) and say(logs, "he does not close"), (w0, t.posture(), logs[-3:]))
ch = step(t, scene(w0 + 60, his(MID, 340)))
check("2c: 60 s without closing: attack, phase advance, log 'DEF2: he waits: ... becomes attack'",
      ch and t.posture() == "attack" and t.phase == "advance" and say(logs, "he waits")
      and not DW.waits(t, scene(w0 + 61, his(MID, 340))), (t.posture(), t.phase, logs[-3:]))
t2, logs2 = tactician()
for k in range(0, 55):   # he walks in slowly (0.45 m/s) from 50 m: contact within 120 s counts as closing
    step(t2, scene(100 + k, his(MID, 50 - 0.45 * k)))
check("2d: a slow walk (0.45 m/s, under 0.5) whose contact comes within 120 s counts as closing: hold, no attack",
      t2.posture() == "defend" and say(logs2, "he closes") and not say(logs2, "he does not close"),
      (t2.posture(), logs2[-3:]))

t3, logs3 = tactician()
for k in range(0, 45):   # he stands 45 s ...
    step(t3, scene(100 + k, his(MID, 400)))
w1 = t3._def2["wait"]
for k in range(45, 75):   # ... then comes on at 1.5 m/s: the wait count starts again
    step(t3, scene(100 + k, his(MID, 400 - 1.5 * (k - 45))))
check("2e: he stood 45 s, then comes on: the 60 s count is reset, defend stays", w1 is not None
      and t3._def2["wait"] is None and t3.posture() == "defend", (w1, t3._def2["wait"], logs3[-2:]))

print("--- 3. strong (2.5 or more): attack after 20 s even while he closes")
t, logs = tactician()
r_st = ratio(t, scene(100, his(STRONG, 400)))
for k in range(0, 19):
    step(t, scene(100 + k, his(STRONG, 400 - 2.0 * k)))
check("3a: ratio %.2f, 19 s: not yet" % r_st, r_st >= 2.5 and t.posture() == "defend", (r_st, logs))
ch = step(t, scene(120, his(STRONG, 360)))
check("3b: 20 s at 2.5 or more: attack, phase hold -> advance, log 'DEF2: strong: ...'", ch and t.posture() == "attack"
      and t.phase == "advance" and say(logs, "strong"), logs[-3:])
t, logs = tactician(phase="form")
for k in range(0, 22):
    step(t, scene(100 + k, his(STRONG, 400)))
check("3c: in form the line still forms at Claude's anchor (phase form, anchor kept), the posture is attack",
      t.posture() == "attack" and t.phase == "form" and t.anchor == (0.0, 0.0), (t.posture(), t.phase))

print("--- 4. not superior, back, new plan")
t, logs = tactician()
r_w = ratio(t, scene(100, his(WEAK, 400)))
for k in range(0, 150):
    step(t, scene(100 + k, his(WEAK, 400)))
check("4a: ratio %.2f under 1.6, he stands 150 s: defend stays, no DEF2 line" % r_w, r_w < 1.6
      and t.posture() == "defend" and not say(logs, ""), (r_w, logs))
t, logs = tactician()
for k in range(0, 21):
    step(t, scene(100 + k, his(STRONG, 400)))
t.plan = {"intent": "Review: hold the hill.", "posture": "defend"}   # Claude's review says defend again
step(t, scene(122, his(STRONG, 400)))
check("4b: a new plan says defend again while DEF2 holds: the attack stays, log 'the plan says defend again'",
      t.posture() == "attack" and say(logs, "the plan says defend again"), logs[-2:])
drop = ("A1.2", "A1.3", "A1.4", "A1.5", "A1.6", "A1.7")
r_b = ratio(t, scene(123, his(MID, 400), drop=drop))
t.set_phase("advance", scene(123, his(MID, 400)))
step(t, scene(123, his(MID, 400), drop=drop))
check("4c: the ratio falls to %.2f (under 1.3): Claude's posture defend comes back, phase advance -> hold" % r_b,
      r_b < 1.3 and t.posture() == "defend" and t.phase == "hold" and say(logs, "power ratio"), logs[-2:])

print("--- 5. untouched: battle kinds, attacker, bound line, switch off")
ok = []
for ai, kind, bt in (("attacker", "field", "land_normal"), ("defender", "siege", "settlement_unfortified"),
                     ("defender", "ambush", "land_normal"), ("defender", "field", "river_crossing_battle"),
                     ("defender", "field", "land_sally")):
    t, logs = tactician(ai, kind, bt)
    for k in range(0, 30):
        step(t, scene(100 + k, his(STRONG, 400)))
    ok.append(t.posture() == "defend" and not say(logs, ""))
check("5a: attacker, siege, village, ambush, river crossing, sally: no DEF2 at 4x", all(ok), ok)
t, logs = tactician(phase="engage")
bound = dict(his(STRONG, 400), **{"E1.2": (HAS, 0, 20)})   # his hastati bound with our pikes
for k in range(0, 30):
    step(t, scene(100 + k, bound))
check("5b: his foot is bound with our line (main contact): DEF2 starts nothing, the normal rules run",
      t.posture() == "defend" and not say(logs, ""), logs)
SA.DEF2_ON = False
try:
    t, logs = tactician()
    res = [step(t, scene(100 + k, his(STRONG, 400))) for k in range(30)]
    check("5c: DEF2_ON False: nothing changes", t.posture() == "defend" and not any(res) and not logs, logs)
finally:
    SA.DEF2_ON = True

print("--- 6. the hook in Tactician.update_phase")
t, logs = tactician()
for k in range(0, 21):
    st = scene(100 + k, his(STRONG, 400))
    for u in st["units"]:
        t.init_men.setdefault(u["id"], u["men"])
    line1 = [u for u in st["units"] if u["id"] in ("A1.2", "A1.3", "A1.4")]
    t.update_phase(st, line1, t.foes(st), 400.0, {})
check("6a: through update_phase (before DA1 and DW1): strong at 20 s, posture attack, phase advance",
      t.posture() == "attack" and t.phase == "advance" and say(logs, "strong"), [x for x in logs if "DEF2" in x
                                                                                  or "DA1" in x or "DW1" in x][-4:])

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
