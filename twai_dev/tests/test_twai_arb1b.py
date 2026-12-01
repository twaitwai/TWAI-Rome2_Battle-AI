"""test_twai_arb1b.py - ARB1b: PK1 asks the claim registry before it takes a unit (holder, extra frontal attacker,
recruited flanker) and writes its claims (twai_pikes.py switch PK1_ARB_ON, registry twai_arbclaim.py). Scenes of
test_twai_pk1.py (metres, bearing 0 = facing +z, types from twai_units.json). Claims of other modules are written by
hand (H2, H2b, GE3). The last check runs the simulator battle of test_twai_tactics with two enemy pike units through
Tactician.step. Start: python twai_dev\\tests\\test_twai_arb1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import contextlib
import copy
import inspect
import io
import os

import twai_arbclaim as ACL
import twai_pikes as PK
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
DEFAULT = PK.PK1_ARB_ON
PK.PK1_ON, PK.PK1_ARB_ON, ACL.ARB1_ON = True, True, True
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Hastati", "inf"), "A1.4": ("Rom_Hastati", "inf"), "A1.5": ("Rom_Equites", "cav"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.3": ("Gre_Hoplites", "inf")}
POS = {"A1.1": (0, -150, 0), "A1.2": (0, 20, 0), "A1.3": (30, 5, 0), "A1.4": (0, -20, 0), "A1.5": (-250, -60, 0),
       "E1.1": (0, 450, 180), "E1.2": (0, 100, 180), "E1.3": (200, 100, 180)}
IDS = ["A1.1", "A1.2", "E1.1", "E1.2", "E1.3"]


def unit(uid, x, z, b, men=150):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": b,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": 40.0, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, ids):
    us = [unit(uid, *POS[uid]) for uid in ids]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, roles=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -60.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack", "min_reserve": 0}
    t.roles = roles or {"A1.1": "general", "A1.2": "line1"}
    t.phase, t.phase_since = "engage", 0
    return t


def att(uid, tgt, **kw):
    g = {"name": "Line 1 %s" % uid, "units": [uid], "task": "attack", "target": tgt, "run": True}
    g.update(kw)
    return g


def tick(t, k, ids, groups):
    """One PK1 tick on fresh copies of the base groups (the tactician rebuilds them every second)."""
    st = scene(k, ids)
    t.tick = k
    t.observe(st)
    gs = copy.deepcopy(groups)
    PK.apply(t, st, gs, t.foes(st))
    return {u: g for g in gs for u in g["units"]}


def run(t, ticks, ids, groups):
    out = None
    for k in ticks:
        out = tick(t, k, ids, groups)
    return out


def state(t, eid="E1.2"):
    return (t.__dict__.get("_pk1") or {}).get("P", {}).get(eid) or {}


def cl(t, uid):
    return (t.__dict__.get("arb") or {}).get(uid)


def refused(logs, uid, holder, src="PK1"):
    """ARB1 refused lines; a pike front take asks as class safety, so its line names "safety" as the writer."""
    return [x for x in logs if x.startswith("ARB1: %s %s -> %s refused" % (uid, holder, src))]


def case(setup=None, ticks=(1,), ids=IDS, groups=None, roles=None):
    logs = []
    t = tactician(logs, roles)
    if setup:
        setup(t)
    out = run(t, ticks, ids, groups or [att("A1.2", "E1.2")])
    return t, out, logs


# --- 1. the holder (a pike front take is class safety, 60; fix 21.11. after the coordinator review)
t, out, logs = case()
c = cl(t, "A1.2")
check("P1 lone frontal attack on the pikes: HOLD as before ('PK1 hold A1.2'); claim src and class safety, prio 60, "
      "until +8, why 'PK1 hold A1.2'", state(t).get("st") == "HOLD" and out["A1.2"]["name"] == "PK1 hold A1.2" and c
      and (c["src"], c["cls"], c["prio"], c["until"], c["why"]) == ("safety", "safety", 60, 9, "PK1 hold A1.2"),
      (out["A1.2"], c))
t, out, logs = case(ticks=(1, 2, 3))
c = cl(t, "A1.2")
check("P2 PK1 keeps A1.2: its own safety claim never blocks it, refreshed every tick (since 1, seen 3, until 11)",
      state(t).get("st") == "HOLD" and c and (c["since"], c["seen"], c["until"]) == (1, 3, 11)
      and not [x for x in logs if x.startswith("ARB1:")], (c, logs))
t, out, logs = case(lambda t: ACL.write(t, "A1.2", "H2", "H2 side job", 1))
check("P3 an H2-held frontal attacker on the pikes is taken by PK1 at once (HOLD at tick 1, no refused line)",
      state(t).get("st") == "HOLD" and out["A1.2"]["name"] == "PK1 hold A1.2" and cl(t, "A1.2")["src"] == "safety"
      and not refused(logs, "A1.2", "H2"), (out["A1.2"], logs))
check("P4 then H2 cannot take it back (safety 60 over shape 50): no H2 <-> PK1 ping-pong",
      ACL.may_take(t, "A1.2", "H2", 2) is False and ACL.may_take(t, "A1.2", "H2b", 2) is False)
R5 = {"A1.1": "general", "A1.2": "line1", "A1.5": "hammer_left"}
HAM = {"name": "Hammer left waits", "units": ["A1.5"], "task": "move", "to": [-250, -60]}
t, out, logs = case(lambda t: ACL.write(t, "A1.5", "H2", "H2 job", 1), ids=IDS + ["A1.5"],
                    groups=[att("A1.2", "E1.2"), HAM], roles=R5)
f1 = state(t).get("f")
out = run(t, (6,), IDS + ["A1.5"], [att("A1.2", "E1.2"), HAM])
f6 = state(t).get("f")
check("P5 a non-front H2 unit (the waiting hammer A1.5) is refused for the 10 s hold: no flanker at 1 and 6, "
      "log 'ARB1: A1.5 H2 -> PK1 refused (H2 prio 50, 10 s left)'", f1 is None and f6 is None
      and refused(logs, "A1.5", "H2") == ["ARB1: A1.5 H2 -> PK1 refused (H2 prio 50, 10 s left)"], (f1, f6, logs))
out = run(t, (12,), IDS + ["A1.5"], [att("A1.2", "E1.2"), HAM])
check("P6 at 12 (H2 stopped at 1): A1.5 is recruited, its flanker claim is PK1 (shape 50), not safety",
      state(t).get("f") == "A1.5" and cl(t, "A1.5")["src"] == "PK1" and cl(t, "A1.5")["prio"] == 50,
      (state(t), cl(t, "A1.5")))
IDS3 = IDS + ["A1.3"]
R3 = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1"}
t, out, logs = case(lambda t: ACL.write(t, "A1.2", "GE3", "guard", 1, until=11), ids=IDS3,
                    groups=[att("A1.2", "E1.2"), att("A1.3", "E1.2")], roles=R3)
check("P7 next candidate: A1.2 held by GE3 (90 over safety), A1.3 (also frontal) becomes the holder; A1.2 untouched",
      state(t).get("a") == "A1.3" and out["A1.3"]["name"] == "PK1 hold A1.3"
      and out["A1.2"]["name"] == "Line 1 A1.2"
      and refused(logs, "A1.2", "GE3", "safety") == ["ARB1: A1.2 GE3 -> safety refused (GE3 prio 90, 10 s left)"],
      (out, state(t), logs))
t, out, logs = case(lambda t: ACL.write(t, "A1.3", "H2", "H2 job", 1), ids=IDS3,
                    groups=[att("A1.2", "E1.2"), att("A1.3", "E1.2")], roles=R3)
check("P8 a second frontal attacker held by H2 is converted to the flank at once ('PK1 flank A1.3', safety claim)",
      out["A1.3"]["name"] == "PK1 flank A1.3" and state(t).get("a") == "A1.2" and cl(t, "A1.3")["src"] == "safety"
      and cl(t, "A1.3")["why"] == "PK1 flank A1.3", (out["A1.3"], cl(t, "A1.3")))

# --- 2. recruited flankers
R = {"A1.1": "general", "A1.2": "line1", "A1.4": "line2", "A1.5": "hammer_left"}
IDS2 = IDS + ["A1.4", "A1.5"]
t, out, logs = case(ids=IDS2, groups=[att("A1.2", "E1.2"), HAM], roles=R)
check("P9 the waiting hammer A1.5 is recruited as flanker (as before) and gets the PK1 claim",
      state(t).get("f") == "A1.5" and state(t).get("rec") == "cav" and cl(t, "A1.5")["src"] == "PK1", state(t))
t, out, logs = case(lambda t: ACL.write(t, "A1.5", "GE3", "guard", 1, until=11), ids=IDS2,
                    groups=[att("A1.2", "E1.2"), HAM], roles=R)
check("P10 A1.5 held by GE3: not recruited (log), free line 2 A1.4 is the flanker ('PK1 flank A1.4')",
      state(t).get("f") == "A1.4" and out["A1.4"]["name"] == "PK1 flank A1.4" and out["A1.5"]["name"] == HAM["name"]
      and refused(logs, "A1.5", "GE3"), (state(t), out["A1.4"], logs))
t, out, logs = case(ids=IDS2, groups=[att("A1.2", "E1.2"), HAM], roles=R)
ACL.write(t, "A1.5", "GE3", "guard", 2, until=12)
out = run(t, (2,), IDS2, [att("A1.2", "E1.2"), HAM])
check("P11 the kept flanker A1.5 is taken by GE3: PK1 does not put its flank order again (the group stays)",
      out["A1.5"]["name"] == HAM["name"] and cl(t, "A1.5")["src"] == "GE3", (out["A1.5"], cl(t, "A1.5")))

# --- 3. emergencies and H2
t, out, logs = case(ticks=(1, 2))
ge = [ACL.may_take(t, "A1.2", s, 3) for s in ("GE3", "GE1")]
h2 = [ACL.may_take(t, "A1.2", "H2", 3), ACL.may_take(t, "A1.2", "H2", 13)]
check("P12 an emergency takes PK1's holder (GE3, GE1: yes); H2 waits for the hold (3: no, 13 after PK1 stopped: yes)",
      ge == [True, True] and h2 == [False, True], (ge, h2))
G = {"name": "Guard general GE3 A1.2", "units": ["A1.2"], "task": "attack", "target": "E1.1", "run": True}
ACL.write(t, "A1.2", "GE3", "guard on E1.1", 3, until=13)
out = run(t, (3,), IDS, [G])
check("P13 after GE3's take PK1 releases A1.2 ('PK1: A1.2 leaves the pikes E1.2') and leaves the guard group alone",
      out["A1.2"]["name"] == G["name"] and not state(t) and cl(t, "A1.2")["src"] == "GE3"
      and any(x.startswith("PK1: A1.2 leaves the pikes E1.2") for x in logs), (out["A1.2"], logs[-4:]))

# --- 4. switches, gate, errors
PK.PK1_ARB_ON = False
t, out, logs = case(lambda t: ACL.write(t, "A1.2", "GE3", "guard", 1, until=11))
PK.PK1_ARB_ON = True
check("P14 PK1_ARB_ON False: the old behaviour (A1.2 taken into HOLD over a GE3 claim, the claim stays GE3, no line)",
      state(t).get("st") == "HOLD" and cl(t, "A1.2")["src"] == "GE3" and not refused(logs, "A1.2", "GE3"),
      cl(t, "A1.2"))


def hand_claim(uid, src):
    return lambda t: t.__dict__.setdefault("arb", {}).update(
        {uid: {"src": src, "cls": "emergency", "prio": 90, "why": "x", "since": 1, "until": 11, "seen": 1}})


ACL.ARB1_ON = False
t, out, logs = case(hand_claim("A1.2", "GE3"))
ACL.ARB1_ON = True
check("P15 ARB1_ON False: the old behaviour (HOLD, no PK1 claim written)",
      state(t).get("st") == "HOLD" and cl(t, "A1.2")["src"] == "GE3", cl(t, "A1.2"))
t, out, logs = case(lambda t: (hand_claim("A1.2", "GE3")(t), setattr(t, "siege_def", lambda: True)))
check("P16 siege (gate twai_pikepin.field): unchanged, HOLD, no PK1 claim, no ARB1 line",
      state(t).get("st") == "HOLD" and cl(t, "A1.2")["src"] == "GE3" and not [x for x in logs if "ARB1" in x], logs)
keep = (ACL.may_take, ACL.write)


def boom(*a, **k):
    raise RuntimeError("boom")


ACL.may_take = ACL.write = boom
try:
    t, out, logs = case(ids=IDS2, groups=[att("A1.2", "E1.2"), HAM], roles=R)
    raised = None
except Exception as e:  # noqa: BLE001
    raised = e
ACL.may_take, ACL.write = keep
check("P17 registry errors never raise: HOLD and the recruited A1.5 as before, no 'PK1: apply failed'",
      raised is None and state(t).get("st") == "HOLD" and state(t).get("f") == "A1.5"
      and not [x for x in logs if "apply failed" in x], (raised, logs))


def groups_of(on, **kw):
    PK.PK1_ARB_ON = on
    try:
        t, out, logs = case(**kw)
        return sorted((g["name"], tuple(g["units"]), g.get("task"), g.get("target")) for g in
                      {id(g): g for g in out.values()}.values()), state(t).get("st")
    finally:
        PK.PK1_ARB_ON = True


kws = [dict(ticks=(1, 2, 3)), dict(ids=IDS2, groups=[att("A1.2", "E1.2"), HAM], roles=R, ticks=(1, 2)),
       dict(ids=IDS3, groups=[att("A1.2", "E1.2"), att("A1.3", "E1.2")], roles=R3)]
same = [groups_of(True, **k) == groups_of(False, **k) for k in kws]
check("P18 without claims of other modules the groups and states equal the switch-off result (3 scenes)",
      same == [True, True, True], same)
src = inspect.getsource(PK)
check("P19 switch on by default; hooks: fronts asked, holder asked, kept flanker asked, both recruits asked, "
      "claims through the _ArbCC put", DEFAULT is True and src.count("_arb_ok(tac, ") - src.count("def _arb_ok(tac, ") == 5
      and 'ctx["CC"] = _ArbCC(ctx["CC"], tac, ctx)' in src, DEFAULT)

# --- one simulator battle with two enemy pike units through Tactician.step (test_twai_tactics)
import test_twai_tactics as TT  # noqa: E402
foe0 = list(TT.FOE)
TT.FOE[2] = TT.FOE[3] = "Gre_Bronze_Shield_Pike"
srcs, w0 = {}, ACL.write


def spy(tac, uid, s, why, now, until=None):
    srcs[s] = srcs.get(s, 0) + 1
    return w0(tac, uid, s, why, now, until)


res = {}
try:
    for on in (True, False):
        PK.PK1_ARB_ON = on
        ACL.write = spy if on else w0
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            r = TT.run(os.path.join(MOD_CODE, "twai_units.json"), True)
        lines = buf.getvalue().splitlines()
        res[on] = (r["own_alive"], r["foe_alive"], sum(x.startswith("ARB0: ") for x in lines),
                   sum(x.startswith("ARB1: ") for x in lines),
                   [x for x in lines if x.startswith(("ARB1 error", "PK1: apply failed"))],
                   [x for x in lines if x.startswith("ARB1: ")])
finally:
    TT.FOE[:] = foe0
    ACL.write = w0
    PK.PK1_ARB_ON = True
check("P20 pike simulator through Tactician.step: PK1 claims written (pike fronts as safety), no error line, "
      "refusals in the ARB1 format", srcs.get("safety", 0) > 0 and not res[True][4] and all(" refused (" in x for x in res[True][5]), (srcs, res))
print("      pike simulator (own, foe, ARB0 lines, ARB1 refused lines): on %s, off %s, writes %s" % (
    res[True][:4], res[False][:4], srcs))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
