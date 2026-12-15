"""test_twai_cmd4c.py - CMD4c: the cavalry leader keeps the general on a member in melee (twai_cmdstay.stay, hook in
twai_cmdcav._apply before the fall back, switch twai_cmdstay.CMD4C_ON).
Scene of game test 20261206_000910 battle 2 (00:40:11): A1.5 AOR_9_Campanian_Cav in melee with E1.1 Gre_Royal_Cav,
the general A1.1 charges E1.1 with the CMD4 group (mode gen), the hammer takes A1.5 ("core A1.5 under Hammer A1.5").
Real DeI unit values (twai_units_dei.json). Line 1 at z 0, fwd +z; the general is about 190 m from his place behind the
centre (GN2 limit 100 m, as in the game).
Start: python twai_dev/tests/test_twai_cmd4c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import math
import os

import twai_arbclaim as AC
import twai_cmdcav as C4
import twai_cmdhelp as CH
import twai_cmdroute as CR
import twai_cmdstay as CS
import twai_genradius as GR
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(os.path.dirname(MOD_CODE), "data", "twai_units_dei.json"))
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Gre_Hoplites", "inf"), "A1.4": ("AOR_9_Campanian_Cav", "cav"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Royal_Cav", "cav")}
MEN = {"A1.1": 75, "A1.2": 150, "A1.3": 150, "A1.4": 75, "A1.5": 75, "E1.1": 75, "E1.2": 75}
# A1.5 in melee with E1.1 (12 m), the general 56 m from E1.1 charging it, E1.2 far away on the other wing
S = {"A1.1": (-80, 110), "A1.2": (-40, 0), "A1.3": (40, 0), "A1.5": (-100, 150), "E1.1": (-100, 162),
     "E1.2": (300, 400)}


def unit(uid, x, z, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN[uid], "routing": False, "moving": False,
         "visible": True, "ammo": 100.0 if uid in ("A1.4", "A1.5") else None, "general": uid.endswith(".1"),
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos=None, kw=None):
    us = [unit(k, v[0], v[1], **dict((kw or {}).get(k, {}))) for k, v in (pos or S).items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.5": "hammer_right"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.init_men = dict(MEN)
    return t


def seed(t, now, ids=("A1.5", "A1.1")):
    """Last tick's CMD4 group: charge on E1.1 in mode gen with the general, core A1.5."""
    m = C4._mem(t, now - 1)
    m.update(tick=now - 1, state="charge", t0=now - 10, was=True, mode="gen", core="A1.5", gen="A1.1",
             ids=list(ids), ans=["E1.1"], tgt="E1.1", r=2.3)
    return m


def groups(a5="Hammer A1.5 confronts chaser E1.1", pos=None):
    p = pos or S
    gx, gz = float(p["A1.1"][0]), float(p["A1.1"][1])
    return [{"name": "General", "units": ["A1.1"], "task": "move", "to": [gx, gz], "shape": "free",
             "positions": [{"unit": "A1.1", "x": gx, "z": gz}]},
            {"name": a5, "units": ["A1.5"], "task": "attack", "target": "E1.1", "run": True}]


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


def run(now=500, pos=None, kw=None, gs=None, on=True, ticks=1, t=None, lg=None, ids=("A1.5", "A1.1"), exit5=True):
    """Direct twai_cmdcav.apply over ticks (seeded group). exit5: A1.5 holds an exit claim (game: ARB7c exit for SPG1
    through E1.1), so it is no CMD4 candidate ("core A1.5 under Hammer A1.5"). Returns (tactician, logs, groups)."""
    CS.CMD4C_ON = on
    __import__("twai_reply").REPLY1_ON = on   # REPLY1 pin: the off scenes reproduce the game test lines (before REPLY1)
    lg = [] if lg is None else lg
    if t is None:
        t = tactician(lg)
        seed(t, now, ids)
    g = None
    for k in range(ticks):
        st = scene(now + k, pos, kw)
        if exit5:
            AC.write(t, "A1.5", "exit", "SPG1 exit through E1.1", now + k, until=now + k + 20)
        g = copy.deepcopy(gs or groups(pos=pos))
        C4.apply(t, st, g, t.foes(st))
    CS.CMD4C_ON = True
    __import__("twai_reply").REPLY1_ON = True
    return t, lg, g


def has(lg, s):
    return any(s in x for x in lg)


OLD = (C4.CMD4_ON, C4.CMD4B_ON, CS.CMD4C_ON)
C4.CMD4_ON = C4.CMD4B_ON = True
# owner 15.12.: CMD4_GEN_R 1.5 (was 2.0). This test checks the stay in melee with the ratio bands of the game scene (the
# keep value 1.7, checks 12 and 14 fall back under it), so it runs with the old need of 2.0; check 21 names the default.
GEN_DEFAULT, C4.CMD4_GEN_R = C4.CMD4_GEN_R, 2.0

print("--- 1. the scene: the general helps A1.5 in melee, far from his place")
st0 = scene(500)
t0 = tactician([])
hm = GR.home(t0, st0)
dh = math.hypot(S["A1.1"][0] - hm[0], S["A1.1"][1] - hm[1])
check("1 the general is beyond GN2's 100 m from his place behind the centre (as in the game, 150 m)", dh > 110, dh)

print("--- 2. switch on: the hammer takes the core in melee, the general stays")
t2, lg2, g2 = run()
m2 = t2._cmd4
gg2 = holder(g2, "A1.1")
check("2 log: CMD4c: A1.1 stays with A1.5 in melee with E1.1 (no fall back for the general)",
      has(lg2, "CMD4c: A1.1 stays with A1.5 in melee with E1.1 (no fall back for the general)"), lg2)
check("3 no fall back: no 'falls back' and no 'rides back to his slot' line",
      not has(lg2, "falls back") and not has(lg2, "rides back"), [x for x in lg2 if x.startswith("CMD4")])
check("4 the general keeps attacking E1.1 (CMD4 group order, melee)",
      gg2.get("task") == "attack" and gg2.get("target") == "E1.1" and gg2.get("melee") is True, gg2)
check("5 the group stays in charge on E1.1, mode gen, only the general a member, ratio 2.0 or more",
      m2["state"] == "charge" and m2["mode"] == "gen" and m2["ids"] == ["A1.1"] and m2["tgt"] == "E1.1"
      and m2["r"] >= C4.CMD4_GEN_R, m2)
check("6 A1.5 (under the hammer) is no CMD4 member or core: CH1 and CMD8 do not hold it for CMD4",
      not C4.member(t2, "A1.5", 500) and CH._core(t2, "A1.5", "GN1", 500) is None, CH._core(t2, "A1.5", "GN1", 500))
h6 = CR.holder(t2, "A1.1", "GN1", 500)
check("7 CMD8: no yield of the general to a 'CMD4 group fall'; he is held by a real CMD4 charge",
      h6 is not None and "fall" not in h6[1] and "charge" in h6[1], h6)
st7 = scene(501)
check("8 next tick the CMD4b hold carries him (no escape, SU1, GN1 job, so GN2 is not asked)",
      C4.holds_general(t2, st7, st7["by_id"]["A1.1"], t2.foes(st7)), (m2, t2._cmd4c))

print("--- 3. persistence over three ticks")
t3, lg3, g3 = run(ticks=3)
check("9 three ticks: he still attacks E1.1, still no fall back, the CMD4c line once",
      holder(g3, "A1.1").get("target") == "E1.1" and not has(lg3, "falls back")
      and sum(1 for x in lg3 if x.startswith("CMD4c: A1.1 stays")) == 1, lg3)

print("--- 4. the melee ends: today's fall back")
lg4 = []
t4, _l, _g = run(lg=lg4)
pos4 = dict(S, **{"E1.1": (-100, 260)})   # E1.1 broke off: 110 m from A1.5
run(now=501, pos=pos4, t=t4, lg=lg4)
check("10 melee over: 'CMD4c: A1.1 stay with A1.5 ends (melee over)' and the group falls back as today",
      has(lg4, "CMD4c: A1.1 stay with A1.5 ends (melee over)") and has(lg4, "cavalry group falls back")
      and t4._cmd4["state"] == "fall", lg4)

print("--- 5. core not in melee: today's fall back")
pos5 = dict(S, **{"E1.1": (-100, 260)})
t5, lg5, g5 = run(pos=pos5)
check("11 core A1.5 not in melee: 'falls back (core A1.5 under Hammer A1.5 ...)', no CMD4c line",
      has(lg5, "cavalry group falls back (core A1.5 under Hammer A1.5") and not has(lg5, "CMD4c") and
      t5._cmd4["state"] == "fall", lg5)

print("--- 6. real danger wins")
pos6 = dict(S, **{"E1.2": (-80, 122)})   # another enemy rider at the general (12 m)
t6, lg6, g6 = run(pos=pos6)
check("12 another enemy rider within GENERAL_ESC_CONTACT_M of him: no stay, today's fall back",
      not has(lg6, "CMD4c: A1.1 stays") and has(lg6, "cavalry group falls back") and t6._cmd4["state"] == "fall", lg6)
gs7 = groups()
gs7[0]["name"] = "General escapes GE1"
t7, lg7, g7 = run(gs=gs7)
check("13 a safety rule has him (GE1 escape group): no stay, today's fall back, his escape group kept",
      not has(lg7, "CMD4c: A1.1 stays") and has(lg7, "cavalry group falls back")
      and holder(g7, "A1.1").get("name") == "General escapes GE1", (lg7, holder(g7, "A1.1")))
t8, lg8, g8 = run(kw={"A1.5": {"men": 8}})
check("14 together under the keep value 1.7 (A1.5 at 8 men): no stay, today's fall back",
      not has(lg8, "CMD4c: A1.1 stays") and has(lg8, "cavalry group falls back"), lg8)
t8g, lg8g, g8g = run(kw={"A1.5": {"men": 70}})
check("14b game numbers (A1.5 at 70 men at the fall): the general stays", has(lg8g, "CMD4c: A1.1 stays with A1.5")
      and holder(g8g, "A1.1").get("target") == "E1.1", lg8g)
t8b, lg8b, g8b = run(kw={"A1.1": {"men": 20}})
check("15 a worn general (20 men): no stay, today's fall back",
      not has(lg8b, "CMD4c: A1.1 stays") and has(lg8b, "cavalry group falls back"), lg8b)

print("--- 7. switch off: today's lines")
t9, lg9, g9 = run(on=False)
check("16 off: 'falls back (core A1.5 under Hammer A1.5 ...)' and the general rides back, no CMD4c line",
      has(lg9, "cavalry group falls back (core A1.5 under Hammer A1.5") and has(lg9, "general A1.1 rides back")
      and not has(lg9, "CMD4c") and t9._cmd4["state"] == "fall", lg9)
h9 = CR.holder(t9, "A1.1", "GN1", 500)
check("17 off: CMD8 holds the general for the 'CMD4 group fall' (the game test line)", h9 is not None
      and "fall" in h9[1], h9)

print("--- 8. the core-evades path: another member in melee")
pos10 = dict(S, **{"A1.4": (-60, 150), "E1.2": (-60, 160), "E1.1": (400, 900)})
gs10 = groups(a5="Escape SV1 A1.5", pos=pos10)
gs10[1].update(task="move", to=[-100.0, 100.0])
gs10.append({"name": "Hammer left waits A1.4", "units": ["A1.4"], "task": "move", "to": [-60.0, 150.0]})
t10, lg10, g10 = run(pos=pos10, gs=gs10, ids=("A1.5", "A1.4", "A1.1"), exit5=False)
check("18 core A1.5 evades while A1.4 is in melee with E1.2 near the general: he stays on E1.2",
      has(lg10, "CMD4c: A1.1 stays with A1.4 in melee with E1.2") and holder(g10, "A1.1").get("target") == "E1.2"
      and not has(lg10, "falls back"), lg10)

print("--- 9. full-step guard (real Tactician.step)")


def full(on, n=4, men=None):
    CS.CMD4C_ON = on
    __import__("twai_reply").REPLY1_ON = on   # REPLY1 pin: the off run reproduces the game test lines (before REPLY1)
    lg = []
    t = tactician(lg)
    out = []
    for k in range(n):
        kw = {"A1.5": {"ammo": 0.0}}   # javelins spent: no SV1 evade, no skirmisher core
        if men and k in men:
            kw["A1.5"]["men"] = men[k]
        st = scene(600 + k, kw=kw)
        if k == 0:
            seed(t, 600)
        t.step(st)
        out.append(holder(t.last_groups, "A1.1"))
    CS.CMD4C_ON = True
    __import__("twai_reply").REPLY1_ON = True
    return t, lg, out


tf, lgf, outf = full(True)
check("19 full step on: the CMD4c line once, the general's final order attacks E1.1 in all 4 steps, no fall back, "
      "no CMD8 yield to a 'CMD4 group fall', no error",
      sum(1 for x in lgf if x.startswith("CMD4c: A1.1 stays with A1.5 in melee with E1.1")) == 1
      and all(o.get("task") == "attack" and o.get("target") == "E1.1" for o in outf)
      and not has(lgf, "falls back") and not has(lgf, "rides back") and not has(lgf, "(CMD4 group fall)")
      and not has(lgf, "CMD4 error") and not has(lgf, "CMD4c error"),
      ([x for x in lgf if x.startswith(("CMD4", "CMD8", "GN2", "SU1", "GEN3"))], [o.get("name") for o in outf]))
tn, lgn, outn = full(False)
check("20 full step off: the game test lines (falls back, rides back to his slot, CMD8 GN1 yields to the fall back)",
      not has(lgn, "CMD4c") and has(lgn, "CMD4: cavalry group falls back") and has(lgn, "general A1.1 rides back")
      and has(lgn, "CMD8: GN1 yields A1.1 to cavalry (CMD4 group fall)") and not has(lgn, "CMD4 error"),
      [x for x in lgn if x.startswith(("CMD4", "CMD8"))])
tb, lgb, outb = full(True, n=6, men={2: 45, 3: 45, 4: 45, 5: 45})
check("20b full step, A1.5 bleeds to 45 men (ratio between 1.7 and 2.0, no CMD4b hold): he still attacks E1.1 in "
      "all 6 steps, no fall back, no yield to a 'CMD4 group fall'",
      all(o.get("task") == "attack" and o.get("target") == "E1.1" for o in outb) and 1.7 <= (tb._cmd4.get("r") or 0) < 2.0
      and not has(lgb, "cavalry group falls back") and not has(lgb, "(CMD4 group fall)") and not has(lgb, "CMD4c error"),
      ([x for x in lgb if x.startswith(("CMD4", "CMD8", "GN2", "SU1", "GE", "GN1"))], [o.get("name") for o in outb],
       tb._cmd4.get("r")))
check("21 defaults: CMD4C_ON on, CMD4C_HELP_M 80 m, CMD4 thresholds unchanged (CMD4_GEN_R 1.5, owner 15.12.)",
      OLD == (True, True, True) and CS.CMD4C_HELP_M == 80.0 and GEN_DEFAULT == 1.5 and C4.CMD4_KEEP_D == 0.3, OLD)

C4.CMD4_ON, C4.CMD4B_ON, CS.CMD4C_ON = OLD
C4.CMD4_GEN_R = GEN_DEFAULT
print("CMD4c: %d checks, %d fails" % (count[0], len(fails)))
raise SystemExit(len(fails))
