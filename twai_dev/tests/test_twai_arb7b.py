"""test_twai_arb7b.py - ARB7b: commitment, the first live resolver family (twai_commit.py, rebuild package 14).

A. module data: modes, holds S 20 / F 10 / U 8 s, challenger 1.2, the ARB1 hold column in live and off.
B. the pass on a stub tactician (MX2's cases 2b to 2f ported to the commitment): hold 10 s, lower class waits, role
   default releases, MX2 exemptions, attack and gone one-unit jobs, a valid reflex, same-class urgency and ties.
C. owner example 2: a DD2 striker in melee keeps its live job against the role default; F5, CX1, DD2's own stop and
   a routing target take it.
D. CMD6b settle runs again after the resolver when a line 1 unit changed.
E. off, shadow and siege: off gives today's orders (MX2 and the meter as before), shadow changes nothing, no field.
F. the nine premise cases of the owner (04.12.) as full steps: the real Commander over a SceneSim, the holder job
   and the competitor written by an injected late writer (after SEEK1, before MX2, the meter and ARB5's slot).
   Each: positive control (the competitor waits, "ARB7b: ... stays with"), then the premise breaks or the owner
   stops and the unit leaves the job in the same tick ("ARB7b: ... leaves ... at once"); off is run for comparison.
G. scenes 1 to 6 live vs off: ARB0 churn not higher, no keep or put-back into a job whose target is gone.
Start: python twai_dev\\tests\\test_twai_arb7b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_cavsweep").CS1_PACK_ON = False   # CS1 fix 16.12. pin: the F scenes test ARB7b commitments of jobs that start from waiting groups; with his two riders in reach the pack gathers those riders first (its tests: test_twai_cs1_pack_1512)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, E3 compares ARB7b shadow with off by log lines; KU1 live adds a judgment line (783 against 784); the live KU1 bars are tested in test_twai_ku1_live_1512
__import__("twai_strength").STR1_ON = False   # STR1 07.12.: scene 1 shadow equals off; with STR1 the scene shows one CPP1 log line only in shadow (latent ARB7b) (re-baseline in STR1b)
import copy
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import
S.ensure_hashseed()

import twai_arbclaim as ACL  # noqa: E402
import twai_arbhold as AH  # noqa: E402
import twai_arbiter as ARB  # noqa: E402
import twai_cmdlead as LD  # noqa: E402
import twai_commit as CM  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_flankrule as FLR  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_pikefront as PF  # noqa: E402
import twai_propose as PRO  # noqa: E402
import twai_seek as SK  # noqa: E402
import twai_tactics as T  # noqa: E402

DB = S.DB
fails = []
N = [0]
TAR, LCV, HAS, CAV, SPR, SLG = ("Gre_Tarantine_Cav", "Gre_Light_Cav", "Rom_Hastati", "Car_Cav", "Car_Libyan_Spears",
                                "Gre_Slingers")
ELE = "3c_Sas_Armoured_Indian_War_Elephants"


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)[:400]))
    if not ok:
        fails.append(name)


class setting:
    def __init__(self, pairs):
        self.pairs, self.old = pairs, []

    def __enter__(self):
        for mod, k, v in self.pairs:
            self.old.append((mod, k, getattr(mod, k)))
            setattr(mod, k, v)

    def __exit__(self, *exc):
        for mod, k, v in reversed(self.old):
            setattr(mod, k, v)


# ---------------------------------------------------------------- stub tactician (B to E)
def unit(uid, typ, x, z, men=None, routing=False, general=False):
    d = DB.get(typ) or {}
    kind = "cav" if T.is_cav(DB.role_of({"type": typ})) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": 100 if men is None else men, "routing": routing, "moving": False, "visible": True, "ammo": None,
            "general": general, "width": 30.0, "hidden": False, "under_fire": False, "range": None, "idle": False,
            "ctl": True, "spear": False}


SPEC = {"A1.1": (TAR, 0, -300), "A1.2": (HAS, -40, -200), "A1.3": (HAS, 0, -200), "A1.4": (TAR, -80, -20),
        "A1.7": (TAR, -60, -20), "E1.5": (LCV, -300, 300), "E1.9": (LCV, -300, 320)}


def scene(tick, spec=SPEC, field=True, **mod):
    us = []
    for k, v in spec.items():
        u = unit(k, *v)
        u.update(mod.get(k) or {})
        us.append(u)
    st = {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    if field:
        st["pa1_field"] = True
    return st


def tactician():
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.7": "hammer_left"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker", "battle_type": "land_normal"}
    t.init_men, t.notes, t.tick = {}, {}, 1
    return t, logs


def run(t, st, groups):
    for u in st["units"]:
        t.init_men.setdefault(u["id"], u["men"])
    t.tick = st["tick"]
    CM.apply(t, st, groups, t.foes(st))
    return groups


def mv(name, units, x=-60.0, z=-40.0, task="move", target=None):
    units = [units] if isinstance(units, str) else list(units)
    g = {"name": name, "units": units, "task": task, "to": [x, z], "shape": "free"}
    if target:
        g["target"] = target
    return g


def owner(gs, uid):
    return next((g["name"] for g in gs if uid in (g.get("units") or ())), None)


def cg(*units):
    return mv("Cav group left", units)


def cmd4_mem(t, now, ids):
    t.__dict__["_cmd4"] = {"tick": now, "state": "screen", "ids": list(ids), "tgt": None, "ans": []}


# ---------------------------------------------------------------- A. data
print("--- A. module data")
check("A1: ARB7B_MODE 'live' (owner 04.12.), modes off/shadow/live; holds S 20, F 10, U 8 s, reflex holders 8 s "
      "(MX2 today), challenger 1.2; MX2's exemption constants are used as they are",
      CM.ARB7B_MODE == "live" and CM.MODES == ("off", "shadow", "live") and CM.ARB7B_HOLD_S == {"S": 20, "F": 10, "U": 8}
      and CM.hold_for("R") == 8 and CM.hold_for("F") == 10 and CM.ARB7B_CHALLENGE == 1.2
      and AH.HELD == ("safety", "shape", "cycle", "skirmish") and AH.MX2_HOLD_S == 8,
      (CM.ARB7B_MODE, CM.ARB7B_HOLD_S))
t, logs = tactician()
st = scene(100)
live = [ACL.write(t, "A1.4", "CMD4", "x", 100)["until"], ACL.write(t, "A1.7", "JG1", "x", 100)["until"],
        ACL.write(t, "A1.2", "MS1", "x", 100)["until"], ACL.write(t, "A1.3", "GE1", "x", 100)["until"],
        ACL.write(t, "A1.1", "F5", "x", 100)["until"], ACL.write(t, "A1.8", "SP3", "x", 100)["until"]]
with setting([(CM, "ARB7B_MODE", "off")]):
    t2, _ = tactician()
    off = [ACL.write(t2, "A1.4", "CMD4", "x", 100)["until"], ACL.write(t2, "A1.7", "JG1", "x", 100)["until"]]
check("A2: the ARB1 hold column gives way to the commitment in live for owners whose memory proves their jobs: CMD4 "
      "safety F 8 -> 10 s, JG1 skirmish F 5 -> 10 s; MS1 (reflex) 8 s, GE1 emergency 10 s, F5 cycle (own time) and SP3 "
      "(no memory adapter) 8 s unchanged; off: the column (108, 105)",
      live == [110, 110, 108, 110, None, 108] and off == [108, 105], (live, off))

# ---------------------------------------------------------------- B. the pass (MX2 cases ported)
print("--- B. commitment against competitors (stub tactician)")
t, logs = tactician()
cmd4_mem(t, 100, ["A1.4", "A1.7"])
run(t, scene(100), [cg("A1.7", "A1.4")])
res = []
for tick in (103, 109, 110):
    cmd4_mem(t, tick, ["A1.4", "A1.7"])
    res.append(owner(run(t, scene(tick), [cg("A1.4"), mv("JG1 A1.7", "A1.7", -100, 50)]), "A1.7"))
check("B1: CMD4's 'Cav group left' (safety F) took A1.4 + A1.7 at 100; JG1 (lower class) takes A1.7: it goes back at "
      "103 and 109 (MX2 would free it at 108), JG1 gets it at 110 (F 10 s); log 'ARB7b: A1.7 stays with CMD4'",
      res == ["Cav group left", "Cav group left", "JG1 A1.7"]
      and any(x.startswith("ARB7b: A1.7 stays with CMD4") and "JG1 waits" in x for x in logs), (res, logs[-3:]))
t, logs = tactician()
cmd4_mem(t, 100, ["A1.4", "A1.7"])
run(t, scene(100), [cg("A1.7", "A1.4")])
cmd4_mem(t, 102, ["A1.4", "A1.7"])
g1 = run(t, scene(102), [cg("A1.4"), mv("F5 out A1.7", "A1.7", -60, -20)])
cmd4_mem(t, 103, ["A1.4", "A1.7"])
g2 = run(t, scene(103), [cg("A1.4"), mv("Hammer left waits", "A1.7", -60, -20)])
cmd4_mem(t, 104, ["A1.4"])
t3, _ = tactician()
cmd4_mem(t3, 100, ["A1.4", "A1.7"])
run(t3, scene(100), [cg("A1.7", "A1.4")])
cmd4_mem(t3, 102, ["A1.4"])
g3 = run(t3, scene(102), [cg("A1.4"), mv("F5 out A1.7", "A1.7", -60, -20)])
check("B2: F5 (cycle, lower) waits; a role default is a release (CMD4 has no KEEP_ROLE memory); CMD4 dropping A1.7 "
      "from its ids is its own stop: F5 takes it at once ('leaves ... own stop')",
      owner(g1, "A1.7") == "Cav group left" and owner(g2, "A1.7") == "Hammer left waits"
      and owner(g3, "A1.7") == "F5 out A1.7", (g1, g2, g3))
ok = []
for name, extra, task in (("ESC1 A1.7", {}, "move"), ("Escape SV1 A1.7", {}, "move"), ("GH2 mass on E1.1", {}, "move"),
                          ("Line 1 pike wall", {}, "move"), ("SW1 A1.7 waits", {}, "halt"),
                          ("JG1 A1.7", {"E1.9": (LCV, -60, -5)}, "move")):
    t, logs = tactician()
    cmd4_mem(t, 100, ["A1.4", "A1.7"])
    run(t, scene(100), [cg("A1.7", "A1.4")])
    cmd4_mem(t, 102, ["A1.4", "A1.7"])
    gs = run(t, scene(102, dict(SPEC, **extra)), [cg("A1.4"), mv(name, "A1.7", -60, 0, task=task)])
    ok.append(owner(gs, "A1.7") == name)
check("B3: always free within the hold: ESC1, an SV1 escape, a higher class (GH2 task), the pike wall, a valid reflex "
      "(SW1, brace) and any writer while the unit is in melee contact", all(ok), ok)
res = []
for first, then in ((mv("Cav group A1.7 charges", ["A1.7", "A1.4"], task="attack", target="E1.9"),
                     [mv("Cav group A1.7 charges", "A1.4", task="attack", target="E1.9"), mv("JG1 A1.7", "A1.7")]),
                    (mv("ESC1 A1.7 to spears", "A1.7"), [mv("CH1 A1.7 waits", "A1.7")])):
    t, logs = tactician()
    run(t, scene(100), [copy.deepcopy(first)])
    gs = run(t, scene(102), copy.deepcopy(then))
    res.append(owner(gs, "A1.7") == then[-1]["name"])
check("B4: never held: an attack job (its writer ended it for a reason) and a one-unit job that is gone without "
      "holder memory (no copy of the ESC1 job)", all(res), res)
t, logs = tactician()
run(t, scene(100), [mv("Spear guard SP3 left", ["A1.7", "A1.4"])])
r = []
for tick in (101, 102):
    gs = run(t, scene(tick), [mv("Spear guard SP3 left", "A1.4"), mv("CS1 sweep A1.7", "A1.7")])
    r.append(owner(gs, "A1.7"))
ties = [x for x in logs if x.startswith("ARB7b: tie A1.7 SP3 vs CS1")]
t2, _ = tactician()
run(t2, scene(100), [mv("Spear guard SP3 left", ["A1.7", "A1.4"])])
out = []
for urg_h, urg_c in ((0.4, 0.45), (0.4, 0.5)):
    t2.__dict__["_prop"] = {"A1.7": {"job": {"SP3": {"urgency": urg_h}, "CS1": {"urgency": urg_c}}}}
    gs = run(t2, scene(101), [mv("Spear guard SP3 left", "A1.4"), mv("CS1 sweep A1.7", "A1.7")])
    out.append(owner(gs, "A1.7"))
check("B5: same class (SP3 vs CS1, safety): urgency 0 vs 0 is a tie, the holder keeps it, the tie is logged once over "
      "two ticks; urgency 0.45 vs 0.4 (under 1.2 x) still waits, 0.5 vs 0.4 takes",
      r == ["Spear guard SP3 left"] * 2 and len(ties) == 1
      and out == ["Spear guard SP3 left", "CS1 sweep A1.7"], (r, ties, out))

t, logs = tactician()
run(t, scene(100), [mv("Spear guard SP3 left", ["A1.7", "A1.4"])])
r = [owner(run(t, scene(tick), [mv("Spear guard SP3 left", "A1.4"), mv("F5 out A1.7", "A1.7")]), "A1.7")
     for tick in (107, 108)]
check("B6: premise rule: SP3 has no memory adapter (an owner dropping one member looks like a competitor take), so its "
      "window stays MX2's 8 s: F5 waits at 107, takes at 108", r == ["Spear guard SP3 left", "F5 out A1.7"], r)

# ---------------------------------------------------------------- C. example 2
print("--- C. owner example 2: a live DD2 job against the role default")
DD = "DD1 strike E1.5 DD2"
CX = {"E1.5": (LCV, -60, -5)}   # the strike target in contact with A1.7


def dd2(t, ids, tgt="E1.5"):
    t.__dict__["_dd2"] = {"tick": t.tick, "job": {"ids": list(ids), "tgt": tgt} if ids else None, "said": {}}


res = {}
for case, then, ids, extra in (("role", mv("Hammer left waits", "A1.7"), ["A1.7"], {}),
                               ("F5", mv("F5 out A1.7", "A1.7"), ["A1.7"], {}),
                               ("CX1", mv("CX1 exit A1.7", "A1.7"), ["A1.7"], {}),
                               ("stop", mv("Hammer left waits", "A1.7"), [], {}),
                               ("rout", mv("Hammer left waits", "A1.7"), ["A1.7"], {"E1.5": {"routing": True}})):
    t, logs = tactician()
    t.tick = 100
    dd2(t, ["A1.7"])
    run(t, scene(100, dict(SPEC, **CX)), [mv(DD, "A1.7", task="attack", target="E1.5")])
    t.tick = 101
    dd2(t, ids)
    gs = run(t, scene(101, dict(SPEC, **CX), **extra), [copy.deepcopy(then)])
    res[case] = (owner(gs, "A1.7"), [x for x in logs if x.startswith("ARB7b")])
check("C1: the striker A1.7 in melee with its target E1.5, DD2 still has it in its job: the Hammer role default does not "
      "take it ('keeps its live job'); F5 and CX1's exit take it; DD2's own stop and a routing target end it at once",
      res["role"][0] == DD and any("keeps its live job" in x for x in res["role"][1])
      and res["F5"][0] == "F5 out A1.7" and res["CX1"][0] == "CX1 exit A1.7"
      and res["stop"][0] == "Hammer left waits" and res["rout"][0] == "Hammer left waits"
      and any("E1.5 routs" in x for x in res["rout"][1]), res)

# ---------------------------------------------------------------- D. CMD6b settle again
print("--- D. CMD6b settle runs again after the resolver")
calls = []
_SET = LD.settle
LD.settle = lambda tac, st, groups, foes: calls.append(sorted(owner(groups, u) or "" for u in ("A1.2", "A1.3")))
try:
    t, logs = tactician()
    run(t, scene(100), [mv("H2 E1.9", ["A1.2", "A1.3"])])
    run(t, scene(101), [mv("H2 E1.9", ["A1.2", "A1.3"])])
    n0 = len(calls)
    run(t, scene(102), [mv("H2 E1.9", "A1.2"), mv("F5 out A1.3", "A1.3")])
finally:
    LD.settle = _SET
check("D1: a line 1 unit put back (A1.3 into 'H2 E1.9', F5 waits) re-runs CMD6b settle on the committed groups; a tick "
      "without a change does not", n0 == 0 and calls == [["H2 E1.9", "H2 E1.9"]], (n0, calls))

# ---------------------------------------------------------------- E. off, shadow, siege
print("--- E. off, shadow and no field battle")
res = []
for md in ("off", "shadow"):
    with setting([(CM, "ARB7B_MODE", md)]):
        t, logs = tactician()
        cmd4_mem(t, 100, ["A1.4", "A1.7"])
        run(t, scene(100), [cg("A1.7", "A1.4")])
        cmd4_mem(t, 103, ["A1.4", "A1.7"])
        gs = run(t, scene(103), [cg("A1.4"), mv("JG1 A1.7", "A1.7", -100, 50)])
        st = scene(103)
        mx = [cg("A1.4"), mv("JG1 A1.7", "A1.7", -100, 50)]
        t.__dict__["_mx2"] = {"own": {"A1.7": {"owner": "CMD4", "cls": "safety", "since": 100,
                                               "name": "Cav group left"}}, "said": {}}
        AH.apply(t, st, mx, t.foes(st))
        res.append((md, owner(gs, "A1.7"), owner(mx, "A1.7"), CM.replaces(st),
                    any(x.startswith("ARB7b shadow: would") for x in logs)))
st_live = scene(103)
check("E1: off: no ARB7b pass, MX2 holds as today (MX2 runs, replaces() False); shadow: groups unchanged, "
      "'ARB7b shadow: would' logged, MX2 still runs; live: replaces() True (MX2 and the meter step aside)",
      res == [("off", "JG1 A1.7", "Cav group left", False, False), ("shadow", "JG1 A1.7", "Cav group left", False, True)]
      and CM.replaces(st_live), res)
t, logs = tactician()
sg = scene(103, field=False)
mx = [cg("A1.4"), mv("JG1 A1.7", "A1.7", -100, 50)]
before = copy.deepcopy(mx)
PRO.resolve(t, sg, mx, t.foes(sg))
check("E2: no field battle (pa1_field false, siege): replaces() False, ARB5's slot and ARB7b do nothing, groups as "
      "they were, MX2 and the meter keep their own calls", not CM.replaces(sg) and mx == before
      and "_arb7b" not in t.__dict__, (mx, t.__dict__.get("_arb7b")))

# ---------------------------------------------------------------- full Commander runs
INJ = {"fn": None, "n": 0}
_SEEK = SK.apply


def seek_wrap(tac, st, groups, foes):
    _SEEK(tac, st, groups, foes)
    if INJ["fn"] is not None:
        INJ["n"] += 1
        INJ["fn"](tac, st, groups)


SK.apply = seek_wrap


def put(groups, g):
    """g takes its units out of every other group (a late writer)."""
    ids = set(g["units"])
    for x in list(groups):
        if ids & set(x.get("units") or ()):
            x["units"] = [u for u in x["units"] if u not in ids]
            if x.get("positions"):
                x["positions"] = [p for p in x["positions"] if p.get("unit") not in ids]
            if not x["units"]:
                groups.remove(x)
    groups.append(copy.deepcopy(g))


def commander():
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    del FLR._LINES[:]
    del PF._LINES[:]
    PF._SAID.clear()
    logs = []
    GF.new_battle(DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), DB, S.GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = "easy"
    return cmd, logs


EVENTS_BAD = []


def target_probe(cmd, st):
    """G1: every keep or put-back of this tick has a live, not routing target (when its job names one)."""
    m = cmd.tac.__dict__.get("_arb7b") or {}
    by = st.get("by_id") or {}
    for (tk, uid, verdict, name, tgt) in m.get("events") or ():
        if tk != st["tick"]:
            continue
        for x in ([tgt] if tgt else []) + [i for i in CM._ID.findall(str(name)) if i != uid]:
            v = by.get(x)
            if v is None or (v.get("men") or 0) <= 0 or v.get("routing"):
                EVENTS_BAD.append((tk, uid, verdict, name, x))


def guard_scene():
    A = [S.unit("A1.1", "Rom_General", 0, -330), S.unit("A1.2", "Car_Infantry", -50, -200),
         S.unit("A1.3", "Car_Infantry", 0, -200), S.unit("A1.4", SPR, 50, -200), S.unit("A1.5", SLG, 0, -240),
         S.unit("A1.6", CAV, -200, -260), S.unit("A1.7", CAV, -240, -260), S.unit("A1.8", "Car_Infantry", 0, -260),
         S.unit("A1.9", TAR, 200, -260), S.unit("A1.10", ELE, 120, -230), S.unit("A1.11", ELE, 160, -230),
         S.unit("A1.12", SLG, 50, -240)]
    E = [S.unit("E1.1", "Rom_General", 0, 760), S.unit("E1.2", "Rom_Hastati", 0, -175),
         S.unit("E1.3", "Rom_Principes", -100, 700), S.unit("E1.4", "Rom_Principes", 100, 700),
         S.unit("E1.5", "Rom_Equites", 300, 720)]
    return S.SceneSim(A + E, {e.id: S.hold(40) for e in E})


def guard(case, md, warm=4):
    """One premise case at mode md -> (group of the unit after k=1, after k=2, ARB7b lines)."""
    uid = case["uid"]
    with setting([(CM, "ARB7B_MODE", md)] + case.get("pairs", [])):
        sim = guard_scene()
        S._write_prebattle("AI defender")
        cmd, logs = commander()
        seq, seen = 1000, []
        INJ["fn"], INJ["n"] = None, 0
        for k in range(-warm, 3):
            if k == 2:
                case["brk"](sim, None)
            kk = k

            def fn(tac, st, groups, kk=kk):
                case["mem"](tac, st, kk)
                if kk >= 0:
                    for g in case["hold"](kk):
                        put(groups, g)
                if kk >= 1:
                    put(groups, case["comp"])
            INJ["fn"] = fn if k >= 0 else None
            sim.step()
            st = X.parse_state(sim.state_text())
            lines = cmd.tick(st) or []
            if lines:
                seq += 1
                sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
            target_probe(cmd, st)
            seen.append(owner(getattr(cmd.tac, "last_groups", None) or [], uid))
        INJ["fn"] = None
        cmd.close()
    return seen[-2], seen[-1], [x for x in logs if x.startswith("ARB7b")], INJ["n"]


def cmd4(tac, st, ids):
    """CMD4's memory as its pass leaves it (twai_cmdcav._mem layout): a charging group on his general E1.1."""
    tac.__dict__["_cmd4"] = {"tick": st["tick"], "state": "charge", "t0": st["tick"] - 1, "was": False, "mode": None,
                             "core": None, "gen": None, "gen_out": None, "ids": list(ids), "ans": [], "tgt": "E1.1",
                             "cnt": None, "err": False, "r": None, "said": None}


def mem_none(tac, st, k):
    pass


def rout(*ids):
    def f(sim, _):
        for i in ids:
            sim.units[i].routing = True
    return f


CASES = [
    {"no": 1, "what": "general hunt with leash: GN2 pulls our general A1.1 out of CMD4's hunt on E1.1, GH6 re-checks "
                      "without him and CMD4 lets A1.6 go, A1.7 keeps the hunt", "uid": "A1.6",
     "why": "CMD4 ended its job",
     "mem": lambda tac, st, k: cmd4(tac, st, ["A1.1", "A1.6", "A1.7"] if k < 2 else ["A1.7"]),
     "hold": lambda k: [mv("Cav group hunt E1.1", ["A1.1", "A1.6", "A1.7"] if k < 2 else ["A1.7"], 0, 300)],
     "comp": mv("F5 out A1.6", "A1.6", -300, -100), "brk": lambda sim, _: None},
    {"no": 2, "what": "rider partner flees: A1.7 of the joint CS1 job routs, A1.6 alone", "uid": "A1.6",
     "why": "partner A1.7", "mem": mem_none,
     "hold": lambda k: [mv("CS1 sweep E1.5", ["A1.6", "A1.7"], 200, 600, target="E1.5")],
     "comp": mv("F5 out A1.6", "A1.6", -300, -100), "brk": rout("A1.7")},
    {"no": 3, "what": "elephant escort lost: A1.10's EL3 backup A1.2 is taken by the line", "uid": "A1.10",
     "why": "backup A1.2", "mem": lambda tac, st, k: tac.__dict__.__setitem__("_el3", {"jobs": {
         "A1.10": {"t": "E1.3", "b": "A1.2", "lost": None, "since": 0}}, "said": {}, "broken": False}),
     "hold": lambda k: [mv("Elephant EL2 charge E1.3", ["A1.10", "A1.11"], -100, 600)]
     + ([mv("EL3 backup A1.10", "A1.2", -100, 600, task="attack", target="E1.3")] if k < 2
        else [mv("Line 1 holds", "A1.2", -50, -200)]),
     "comp": mv("JG1 hunt A1.10", "A1.10", 300, -100), "brk": lambda sim, _: None},
    {"no": 4, "what": "hammer without anvil: PR2 riders on E1.2's rear, our A1.3 binding E1.2 routs", "uid": "A1.6",
     "why": "no anvil on E1.2", "mem": lambda tac, st, k: tac.__dict__.__setitem__("_pr2", {
         "tick": st["tick"], "job": {"A1.6": {"kind": "side"}, "A1.7": {"kind": "side"}}, "said": {}}),
     "hold": lambda k: [mv("PR2 side E1.2", ["A1.6", "A1.7"], 0, -150, target="E1.2")],
     "comp": mv("F5 out A1.6", "A1.6", -300, -100), "brk": rout("A1.3")},
    {"no": 5, "what": "target gone: the target E1.4 of the H2 job routs", "uid": "A1.6", "why": "E1.4 ",
     "mem": mem_none, "hold": lambda k: [mv("H2 side E1.4", ["A1.6", "A1.7"], 100, 600, target="E1.4")],
     "comp": mv("F5 out A1.6", "A1.6", -300, -100), "brk": rout("E1.4")},
    {"no": 6, "what": "reliever for a lost cause: A1.8 walks to relieve A1.3 (MX1), A1.3 routs", "uid": "A1.8",
     "why": "A1.3 routs", "mem": lambda tac, st, k: tac.__dict__.__setitem__("_mx1", {
         "idle": {}, "jobs": {"A1.8": "A1.3"}, "melee": {}, "said": set()}),
     "hold": lambda k: [mv("Relief MX1 A1.3", "A1.8", 0, -215)],
     "comp": mv("SP2 A1.8", "A1.8", 0, -300), "brk": rout("A1.3")},
    {"no": 7, "what": "missiles lose their screen: A1.4 ('Escort of A1.5') is pulled into the line", "uid": "A1.5",
     "why": "screen of A1.5", "mem": mem_none,
     "hold": lambda k: [mv("Missiles covered A1.5", ["A1.5", "A1.12"], 0, -250)]
     + ([mv("Escort of A1.5", "A1.4", 0, -230)] if k < 2 else [mv("Line 1 holds", "A1.4", 50, -200)]),
     "comp": mv("H2 side A1.5", "A1.5", 0, -300), "brk": lambda sim, _: None},
    {"no": 8, "what": "ammunition empty: javelin rider A1.9 under its MC1 cover runs dry", "uid": "A1.9",
     "why": "no ammunition", "mem": mem_none,
     "hold": lambda k: [mv("Cover MC1 A1.9", ["A1.9", "A1.7"], 200, -150)],
     "comp": mv("F5 out A1.9", "A1.9", 300, -100),
     "brk": lambda sim, _: setattr(sim.units["A1.9"], "ammo", 0)},
    {"no": 9, "what": "bodyguard without general: our general A1.1 routs, his GE4 escort", "uid": "A1.6",
     "why": "our general dead or routing", "mem": mem_none,
     "hold": lambda k: [mv("Guard general GE4 escort A1.6", ["A1.6", "A1.7"], 0, -320)],
     "comp": mv("Spear guard SP3 A1.6", "A1.6", -300, -100), "brk": rout("A1.1")},
]

print("--- F. the nine premise cases (full Commander steps over a SceneSim)")
for case in CASES:
    l1, l2, lines, n = guard(case, "live")
    o1, o2, _olines, _n = guard(case, "off")
    old = case["hold"](1)[0]["name"]
    stay = any(x.startswith("ARB7b: %s stays with" % case["uid"]) for x in lines)
    leave = [x for x in lines if x.startswith("ARB7b: %s leaves" % case["uid"]) and case["why"] in x]
    check("F%d: %s: control (competitor waits, back in '%s') then the job ends in the same tick ('%s'); off (MX2, today) at the "
          "break: %s" % (case["no"], case["what"], old, case["why"], o2),
          n > 0 and l1 == old and stay and l2 == case["comp"]["name"] and bool(leave),
          (l1, l2, lines[-4:], n, o1, o2))

# ---------------------------------------------------------------- G. scenes 1 to 6
print("--- G. scenes 1 to 6, live vs off")
SK.apply = _SEEK


def scene_run(no, md):
    name, build, ticks = S.SCENES[no]
    with setting([(CM, "ARB7B_MODE", md)]):
        sim, role = build()
        S._write_prebattle(role)
        cmd, logs = commander()
        seq, sent = 1000, []
        for _ in range(ticks):
            sim.step()
            st = X.parse_state(sim.state_text())
            lines = cmd.tick(st) or []
            sent.append(list(lines))
            if lines:
                seq += 1
                sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
            target_probe(cmd, st)
        cmd.close()
    return sum(1 for x in logs if x.startswith("ARB0: ") and "owners in" in x), \
        sum(1 for x in logs if "ARB7b error" in x), sent,         [x for x in logs if not x.startswith(("ARB7b shadow", "ARB5", "ARB0c", "CLT1", "CPP1: "))]   # CMD4 fix 15.12.: the job book asks CPP1's wing hold, whose say line can fire one tick apart; the sent orders are compared and equal


tab = {}
for no in sorted(S.SCENES):
    tab[no] = (scene_run(no, "off"), scene_run(no, "live"))
churn_off = sum(v[0][0] for v in tab.values())
churn_live = sum(v[1][0] for v in tab.values())
check("G1: scenes 1 to 6: ARB0 churn lines live %d <= off %d (the meter counts after the commitment), no ARB7b error; "
      "no keep or put-back into a job whose target is gone (here and in the F runs)" % (churn_live, churn_off),
      churn_live <= churn_off and all(v[1][1] == 0 for v in tab.values()) and not EVENTS_BAD,
      ({k: (v[0][:2], v[1][:2]) for k, v in tab.items()}, EVENTS_BAD))
sh = scene_run(1, "shadow")
check("E3: scene 1 full run, shadow equals off: the same sent orders every tick, the same log lines apart from "
      "'ARB7b shadow' and the timing lines ARB5, ARB0c, CLT1 (shadow never changes a group, MX2 and the meter keep "
      "their calls)",
      sh[2] == tab[1][0][2] and sh[3] == tab[1][0][3] and sh[1] == 0,
      (sum(len(x) for x in sh[2]), sum(len(x) for x in tab[1][0][2]), len(sh[3]), len(tab[1][0][3])))

print("%d checks" % N[0])
if fails:
    print("RESULT arb7b: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT arb7b: OK (0 errors)")
