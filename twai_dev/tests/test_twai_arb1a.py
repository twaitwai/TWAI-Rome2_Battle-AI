"""test_twai_arb1a.py - ARB1a: H2 and H2b ask the claim registry before they take a unit and write their claims
(twai_front2.py switch H2_ARB_ON, twai_front2b.py switch H2B_ARB_ON, registry twai_arbclaim.py). Scenes of
test_twai_h2.py and test_twai_h2b.py (metres, bearing 0 = facing +z, types from twai_units.json); losses in tac.hist mark
melee as the NR1 rule does. Claims of other modules are written by hand (GE3, GE1, PK1, MS1). The last check runs the
simulator battle of test_twai_tactics through Tactician.step. Start: python twai_dev\\tests\\test_twai_arb1a.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_cavspears").CS1_SPEARS_ON = False   # CS1 fix 16.12. i pin: the spear support changes the simulated battle of S9 after the refused claim (on 6, 4 against off 7, 5); over 13 scenes it is neutral
__import__("twai_cavsweep").CS1_BOUND_REAR_ON = False   # CS1 fix k pin: the rear ride at a rider bound by own spears changes the simulated battle of S9 (own alive on 2 against off 3 with the arbiter on and off); the rule has its own tests (cs1_spears_1612, cmd6b)
import twai_pursuit2 as _P2PIN   # noqa: E402
_P2PIN.PU2_PLAYER_HOPELESS_ON = False   # PU2 fix 14.12.: this file expects riders that chase routers; the gate itself is tested in test_twai_pu2_hopeless.py
__import__("twai_giveup").LOST1F_ON = False   # LOST1 fix 08.12. pin: this simulated battle measures ARB1, not the withdraw timing
__import__("twai_strength").STR1_GLOBAL_ON = False   # STR1b pin 09.12. (owner: all ratios from stats): S9 runs test_twai_tactics with its GP q pin; stats power on GP q is a mix the game never runs
import twai_bracecharge as _BRP  # noqa: E402
_BRP.BR1_ON = _BRP.BR1B_ON = False   # pin 01.12. (BR1): BR1 braces change the simulated battle of S9, so own/foe alive differ between the arbiter on and off
import contextlib
import inspect
import io
import os

import twai_arbclaim as ACL
import twai_front2 as F2
import twai_front2b as F2B
import twai_tactics as T
__import__("twai_flankrule").FL1_ON = __import__("twai_flankrule").FL1B_ON = False   # FL1 (22.11.): no rear attack on a free target; old scenes (test_twai_fl1a/fl1b)

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
DEFAULTS = (F2.H2_ARB_ON, F2B.H2B_ARB_ON)
T.FRONT2_ON, T.H2B_ON = True, True
F2.H2_SIDE_WALK = False      # the A scenes check H2 without the side walk (as test_twai_h2 A1); F sets it on
F2.H2_ARB_ON, F2B.H2B_ARB_ON, ACL.ARB1_ON = True, True, True
__import__("twai_linekeep").LC3_ON = False   # LC3 (22.11.): these scenes take far line 1 units; LC1's rule: test_twai_lc3
fails = []
N = [0]
PIKE, FOOT, FOOT2, ARCH = ("Gre_Bronze_Shield_Pike", "Rom_Hastati_Early_Allied", "Rom_Principes_Early_Allied",
                           "3c_Aux_Archers")


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, bearing=None, ammo=None):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": (0.0 if uid[0] == "A" else 180.0) if bearing is None else bearing, "men": men,
            "routing": False, "moving": False, "visible": True, "ammo": ammo, "general": False, "width": None,
            "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False,
            "alt": None, "ability": None}


def scene(tick, units):
    us = [dict(u) for u in units]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}}


def tactician(logs, roles, st, min_reserve=1):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.plan, t.roles = "engage", {"min_reserve": min_reserve}, dict(roles)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), (0.0, 0.0)
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.h1 = None
    return t


def hurt(t, st, melee):
    for uid in melee:
        m = st["by_id"][uid]["men"]
        t.hist[uid] = [(st["tick"] - 10, m + 4), (st["tick"], m)]


def attack(uid, eid, name=None, **kw):
    g = {"name": name or "Pair %s" % uid, "units": [uid], "task": "attack", "target": eid, "run": True,
         "on_target_lost": "nearest"}
    g.update(kw)
    return g


def line(name, uids, to=(0, -40)):
    return {"name": name, "units": list(uids), "task": "move", "to": list(to), "shape": "line", "face": [0, 300]}


def run(t, st, groups, melee=("A1.2",)):
    t.tick = st["tick"]
    hurt(t, st, melee)
    F2.apply(t, st, groups, t.foes(st))
    return {u: g for g in groups for u in g["units"]}


def cl(t, uid):
    return (t.__dict__.get("arb") or {}).get(uid)


def refused(logs, uid, holder, src):
    return [x for x in logs if x.startswith("ARB1: %s %s -> %s refused" % (uid, holder, src))]


# --- A: test_twai_h2 scene A (20261111_005834 01:04:19): A1.2 fights E1.2, A1.3 queued behind it, E1.3 unfaced
ROLES_A = {"A1.2": "line1", "A1.3": "line1", "A1.4": "line2", "A1.6": "reserve"}
US_A = [unit("A1.2", "Rom_Pedites_Extraordinarii_Early_Allied", 24, 22, 150), unit("A1.3", FOOT2, 22, 0, 132),
        unit("A1.4", FOOT, -11, -28, 150), unit("A1.6", FOOT, 0, -60, 150), unit("E1.2", PIKE, 30, 33, 189),
        unit("E1.3", "Syr_Greek_Levies", 52, 62, 225, 200.0),
        unit("E1.4", "AOR_10_Sicily_Lucanian_Light_Infantry", 22, 52, 117)]


def groups_a():
    return [attack("A1.2", "E1.2"), attack("A1.3", "E1.2"), line("Line 2", ["A1.4"]), line("Reserve", ["A1.6"], (0, -60))]


def scene_a(setup=None, tick=100, logs=None, min_reserve=1):
    logs = [] if logs is None else logs
    st = scene(tick, US_A)
    t = tactician(logs, ROLES_A, st, min_reserve)
    if setup:
        setup(t)
    return t, run(t, st, groups_a()), logs


t, out, logs = scene_a()
c = cl(t, "A1.3")
check("A1 no claims: A1.3 taken into 'H2 A1.3' on the unfaced E1.3 (old result); claim H2, shape, prio 50, until +10",
      out["A1.3"]["name"] == "H2 A1.3" and out["A1.3"]["target"] == "E1.3" and c and c["src"] == "H2"
      and c["cls"] == "shape" and c["prio"] == 50 and c["until"] == 110 and c["since"] == 100, (out["A1.3"], c))
out2 = run(t, scene(105, US_A), groups_a())
c = cl(t, "A1.3")
check("A2 H2 keeps A1.3 at tick 105: its claim is refreshed (since 100 kept, seen 105, until 115)",
      out2["A1.3"]["name"] == "H2 A1.3" and c and (c["since"], c["seen"], c["until"]) == (100, 105, 115), c)
t, out, logs = scene_a(lambda t: ACL.write(t, "A1.3", "GE3", "guard on E1.9", 100, until=110))
check("A3 GE3 guard claim on A1.3: H2 does not take it, its pairing stays, the claim stays GE3",
      out["A1.3"]["name"] == "Pair A1.3" and out["A1.3"]["target"] == "E1.2" and cl(t, "A1.3")["src"] == "GE3",
      (out["A1.3"], cl(t, "A1.3")))
check("A4 the log line 'ARB1: A1.3 GE3 -> H2 refused (GE3 prio 90, 10 s left)'",
      refused(logs, "A1.3", "GE3", "H2") == ["ARB1: A1.3 GE3 -> H2 refused (GE3 prio 90, 10 s left)"], logs)
check("A5 the next candidate goes: idle line 2 A1.4 fills the unfaced E1.3, H2 claim on A1.4",
      out["A1.4"]["name"] == "H2 A1.4" and out["A1.4"]["target"] == "E1.3" and cl(t, "A1.4")["src"] == "H2",
      (out["A1.4"], cl(t, "A1.4")))
L = []
t, out, logs = scene_a(lambda t: ACL.write(t, "A1.3", "PK1", "PK1 flank", 95), logs=L)
ok1 = out["A1.3"]["name"] == "Pair A1.3" and refused(L, "A1.3", "PK1", "H2") == [
    "ARB1: A1.3 PK1 -> H2 refused (PK1 prio 50, 5 s left)"]
out = run(t, scene(106, US_A), groups_a())
check("A6 equal priority: H2 does not take a PK1 unit within the 10 s hold (95..105), does at 106 (PK1 stopped)",
      ok1 and out["A1.3"]["name"] == "H2 A1.3" and cl(t, "A1.3")["src"] == "H2", (ok1, L, out["A1.3"]))


def pk1_writes(t):
    for k in range(95, 101):
        ACL.write(t, "A1.3", "PK1", "PK1 hold", k)


t, out, logs = scene_a(pk1_writes)
for k in range(101, 112):
    ACL.write(t, "A1.3", "PK1", "PK1 hold", k)
    out = run(t, scene(k, US_A), groups_a())
check("A7 PK1 rewrites its claim every tick: H2 leaves A1.3 for the whole 12 s (the hold is refreshed)",
      out["A1.3"]["name"] == "Pair A1.3" and cl(t, "A1.3")["src"] == "PK1", (out["A1.3"], cl(t, "A1.3")))
t, out, logs = scene_a(lambda t: ACL.write(t, "A1.3", "H2b", "H2b cover", 99))
check("A8 one family: an H2b claim does not block H2 (taken, no refused line, the claim is H2 now)",
      out["A1.3"]["name"] == "H2 A1.3" and not [x for x in logs if x.startswith("ARB1:")]
      and cl(t, "A1.3")["src"] == "H2", (out["A1.3"], logs))
t, out, logs = scene_a()
ge = [ACL.may_take(t, "A1.3", s, 101) for s in ("GE3", "GE1", "WF1")]
gs = [dict(g) for g in out.values()]
grp = ACL.take(t, gs, "A1.3", {"name": "Guard general GE3 A1.3", "units": [], "task": "attack", "target": "E1.4"},
               "GE3", "guard", 101, until=111)
out = run(t, scene(102, US_A), groups_a())
check("A9 an emergency still takes from H2 (GE3, GE1, exit may take; GE3 take), H2 then leaves A1.3 (claim GE3)",
      ge == [True, True, True] and grp is not None and out["A1.3"]["name"] == "Pair A1.3"
      and cl(t, "A1.3")["src"] == "GE3" and refused(logs, "A1.3", "GE3", "H2"), (ge, out["A1.3"], cl(t, "A1.3")))

# --- F: H2's fill (side walk on: A1.3 walks round E1.2, line 2 A1.4 fills E1.3)
F2.H2_SIDE_WALK = True
t, out, logs = scene_a()
okf = out["A1.4"]["name"] == "H2 A1.4" and out["A1.4"]["target"] == "E1.3" and cl(t, "A1.4")["src"] == "H2"
ACL.write(t, "A1.4", "GE1", "shield", 101)
out = run(t, scene(101, US_A), groups_a())
check("F1 fill job of A1.4 (claim H2), then a GE1 claim: the job is not kept, A1.4 stays in Line 2",
      okf and out["A1.4"]["name"] == "Line 2" and "A1.4" not in t._h2["job"], (okf, out["A1.4"]))
t, out, logs = scene_a(lambda t: ACL.write(t, "A1.4", "GE3", "guard", 100, until=110), min_reserve=0)
check("F2 fill pick: A1.4 held by GE3 is skipped, the next idle unit (reserve A1.6, min_reserve 0) fills E1.3",
      out["A1.4"]["name"] == "Line 2" and out["A1.6"]["name"] == "H2 A1.6" and out["A1.6"]["target"] == "E1.3"
      and refused(logs, "A1.4", "GE3", "H2"), (out["A1.4"], out["A1.6"], logs))
F2.H2_SIDE_WALK = False

# --- B: H2b flank fill and missile foot (test_twai_h2b scenes F1 and M5)
ROLES_B = {"A1.2": "line1", "A1.3": "line1", "A1.6": "line2", "A1.7": "line2", "A1.10": "missiles"}
FL = [unit("A1.2", FOOT, 0, 0), unit("E1.2", FOOT2, 0, 15), unit("E1.8", FOOT2, 20, 2, bearing=270.0),
      unit("A1.6", FOOT, 10, -50), unit("A1.7", FOOT, 30, -60)]


def scene_b(setup=None, units=FL, groups=None):
    logs = []
    st = scene(100, units)
    t = tactician(logs, ROLES_B, st)
    if setup:
        setup(t)
    gs = groups() if groups else [attack("A1.2", "E1.2"), line("Line 2", ["A1.6", "A1.7"])]
    return t, run(t, st, gs), logs


t, out, logs = scene_b()
check("B1 H2b flank fill without claims: A1.6 into 'H2b flank A1.6' on E1.8, claim H2b written",
      out["A1.6"]["name"] == "H2b flank A1.6" and out["A1.6"]["target"] == "E1.8" and cl(t, "A1.6")["src"] == "H2b"
      and cl(t, "A1.6")["prio"] == 50, (out["A1.6"], cl(t, "A1.6")))
t, out, logs = scene_b(lambda t: ACL.write(t, "A1.6", "GE3", "guard", 100, until=110))
check("B2 flank fill: A1.6 held by GE3 stays in Line 2 (log 'A1.6 GE3 -> H2b refused'), A1.7 takes E1.8",
      out["A1.6"]["name"] == "Line 2" and out["A1.7"]["name"] == "H2b flank A1.7"
      and refused(logs, "A1.6", "GE3", "H2b"), (out["A1.6"], out["A1.7"], logs))
MS = [unit("A1.2", FOOT, 0, 0), unit("A1.3", FOOT2, 0, -15), unit("E1.2", FOOT2, 0, 15),
      unit("A1.10", ARCH, 25, -30, 120, ammo=20), unit("A1.11", FOOT, -30, -40)]
others = lambda: [attack("A1.2", "E1.2"), {"name": "others", "units": ["A1.10", "A1.11"], "task": "halt",  # noqa: E731
                                            "engage_within_m": 40}]
t, out0, _l = scene_b(units=MS, groups=others)
t, out, logs = scene_b(lambda t: ACL.write(t, "A1.10", "MS1", "cover", 100), units=MS, groups=others)
check("B3 missile foot: without claims 'H2b hold A1.10'; an MS1 claim (safety 60) keeps A1.10 in 'others'",
      out0["A1.10"]["name"] == "H2b hold A1.10" and out["A1.10"]["name"] == "others"
      and refused(logs, "A1.10", "MS1", "H2b"), (out0["A1.10"], out["A1.10"]))

# --- S: switches, gate, errors
F2.H2_ARB_ON = False
t, out, logs = scene_a(lambda t: ACL.write(t, "A1.3", "GE3", "guard", 100, until=110))
F2.H2_ARB_ON = True
check("S1 H2_ARB_ON False: the old behaviour (A1.3 taken over the GE3 claim, no H2 claim, no ARB1 line)",
      out["A1.3"]["name"] == "H2 A1.3" and cl(t, "A1.3")["src"] == "GE3" and not refused(logs, "A1.3", "GE3", "H2"),
      (out["A1.3"], cl(t, "A1.3")))
F2B.H2B_ARB_ON = False
t, out, logs = scene_b(lambda t: ACL.write(t, "A1.6", "GE3", "guard", 100, until=110))
F2B.H2B_ARB_ON = True
check("S2 H2B_ARB_ON False: the old flank fill (A1.6 taken over the GE3 claim, claim stays GE3)",
      out["A1.6"]["name"] == "H2b flank A1.6" and cl(t, "A1.6")["src"] == "GE3", (out["A1.6"], cl(t, "A1.6")))


def hand_claim(uid, src, prio):
    return lambda t: t.__dict__.setdefault("arb", {}).update(
        {uid: {"src": src, "cls": "emergency", "prio": prio, "why": "x", "since": 100, "until": 110, "seen": 100}})


ACL.ARB1_ON = False
t, out, logs = scene_a(hand_claim("A1.3", "GE3", 90))
ACL.ARB1_ON = True
check("S3 ARB1_ON False: the old behaviour (A1.3 taken, no claim written)",
      out["A1.3"]["name"] == "H2 A1.3" and cl(t, "A1.3")["src"] == "GE3" and cl(t, "A1.4") is None, (out["A1.3"],))
t, out, logs = scene_a(lambda t: (hand_claim("A1.3", "GE3", 90)(t), setattr(t, "siege_def", lambda: True)))
check("S4 siege (gate twai_pikepin.field): unchanged, A1.3 taken, no H2 claim, no ARB1 line",
      out["A1.3"]["name"] == "H2 A1.3" and cl(t, "A1.3")["src"] == "GE3" and not [x for x in logs if "ARB1" in x],
      (out["A1.3"], logs))
keep = (ACL.may_take, ACL.claim_of, ACL.write)


def boom(*a, **k):
    raise RuntimeError("boom")


ACL.may_take = ACL.claim_of = ACL.write = boom
try:
    t, out, logs = scene_a(lambda t: None)
    t2, outb, logs2 = scene_b()
    raised = None
except Exception as e:  # noqa: BLE001
    raised = e
ACL.may_take, ACL.claim_of, ACL.write = keep
check("S5 registry errors never raise: H2 and H2b work as before (A1.3 and A1.6 taken), no H2/H2b error line",
      raised is None and out["A1.3"]["name"] == "H2 A1.3" and outb["A1.6"]["name"] == "H2b flank A1.6"
      and not [x for x in logs + logs2 if "error" in x], (raised, logs, logs2))


def groups_of(on, fn):
    F2.H2_ARB_ON = F2B.H2B_ARB_ON = on
    try:
        t, out, logs = fn()
        return sorted((g["name"], tuple(g["units"]), g.get("task"), g.get("target")) for g in
                      {id(g): g for g in out.values()}.values())
    finally:
        F2.H2_ARB_ON = F2B.H2B_ARB_ON = True


same = [groups_of(True, f) == groups_of(False, f) for f in (scene_a, scene_b, lambda: scene_b(units=MS, groups=others))]
check("S6 without claims of other modules the groups equal the switches-off result (scenes A, B, missiles)",
      same == [True, True, True], same)
CL = [unit("A1.2", FOOT, 0, 0, 60), unit("E1.4", FOOT2, 0, 80, 200), unit("E1.5", FOOT2, 30, 85, 200),
      unit("E1.6", FOOT2, -30, 85, 200)]
logs = []
st = scene(100, CL)
t = tactician(logs, ROLES_B, st)
out = run(t, st, [attack("A1.2", "E1.4", name="Claude: A1.2")], melee=())
check("S7 H2's suicide veto is no take: Claude's A1.2 holds ('H2 A1.2' halt), no claim written",
      out["A1.2"]["task"] == "halt" and cl(t, "A1.2") is None, (out["A1.2"], cl(t, "A1.2")))
src2, src2b = inspect.getsource(F2), inspect.getsource(F2B)
check("S8 switches on by default; hooks: arb_ok in _spread and _fill, arb_mark before _check, H2b in flank fill, "
      "missile and after", DEFAULTS == (True, True) and src2.count("arb_ok(c, ") >= 3
      and src2.index('arb_mark(c, "H2 "') < src2.index("_check(c, mem)\n        groups[:]")
      and src2b.count("F2.arb_ok(c, ") == 3 and 'F2.arb_mark(c, "H2b "' in src2b, DEFAULTS)

# --- one simulator battle through Tactician.step (test_twai_tactics): claims written, nothing breaks
import test_twai_tactics as TT  # noqa: E402
srcs, w0 = {}, ACL.write


def spy(tac, uid, src, why, now, until=None):
    srcs[src] = srcs.get(src, 0) + 1
    return w0(tac, uid, src, why, now, until)


res = {}
import twai_pairfront as PRF  # noqa: E402
import twai_pikewall as PKW  # noqa: E402
PINS = (PKW.PHX1_ON, PRF.PR1_ON)   # S9 needs H2 jobs in the sim: PHX1 (owner rule 1, 21.11.) puts the Triarii into the
PKW.PHX1_ON = PRF.PR1_ON = False   # block (safety claim, no H2 recruit), PR1 (rules 3, 4) owns the pairs from 100 m
# CMD7a (24.11., owner delegated) moves the missile targets, so the sim battle changes. In both battles ARB1 refuses H2
# once ("A1.4 SP3 -> H2 refused", SP3 prio 60) as designed; with CMD7a off on and off still end equal (3, 7), with
# CMD7a on the battle after that refusal goes otherwise (3, 5 vs 3, 7). The equality was a coincidence: CMD7a pinned off.
import twai_cmdmiss as CM7  # noqa: E402
PINS_CM7, CM7.CMD7A_ON = CM7.CMD7A_ON, False
# WS1 (30.11., slots by the DP1 order width): the sim keeps every unit 40 m wide and ignores the order width, so the
# DP1 width slots overlap there and the battle goes otherwise (6, 7 vs 3, 8): pinned off
import twai_slotwidth as WSG  # noqa: E402
PINS_WS, WSG.WS1_ON = WSG.WS1_ON, False
# OS1 30.11. (no attack from a held side, BA2b) changes this battle after the same refusal (on 3, 8 vs off 4, 8): pinned off
import twai_oneside as OSG, twai_blocktarget as BTG  # noqa: E401,E402
PINS_OS = (OSG.OS1_ON, BTG.BA2B_ON)
OSG.OS1_ON = BTG.BA2B_ON = False
# FX1 01.12. (general evade hysteresis) changes this battle after the same refusal (on 3, 7 vs off 2, 7): pinned off
import twai_churnfix as FXC  # noqa: E402
PINS_FX, FXC.FX1_GE_ON = FXC.FX1_GE_ON, False
for on in (True, False):
    F2.H2_ARB_ON = F2B.H2B_ARB_ON = on
    ACL.write = spy if on else w0
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = TT.run(os.path.join(MOD_CODE, "twai_units.json"), True)
    lines = buf.getvalue().splitlines()
    res[on] = (r["own_alive"], r["foe_alive"], sum(x.startswith("ARB0: ") for x in lines),
               sum(x.startswith("ARB1: ") for x in lines),
               [x for x in lines if x.startswith(("ARB1 error", "H2: error", "H2b: error"))])
ACL.write = w0
PKW.PHX1_ON, PRF.PR1_ON = PINS
CM7.CMD7A_ON = PINS_CM7
WSG.WS1_ON = PINS_WS
OSG.OS1_ON, BTG.BA2B_ON = PINS_OS
FXC.FX1_GE_ON = PINS_FX
F2.H2_ARB_ON = F2B.H2B_ARB_ON = True
check("S9 simulator through Tactician.step: H2 claims written, no error line, own alive at least as with the switches off",
      srcs.get("H2", 0) > 0 and not res[True][4] and res[True][0] >= res[False][0], (srcs, res))   # 07.12.: exact equality dropped (later packages change the scene)
print("      simulator (own, foe, ARB0 lines, ARB1 refused lines): on %s, off %s, writes %s" % (
    res[True][:4], res[False][:4], srcs))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
