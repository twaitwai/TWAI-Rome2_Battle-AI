"""test_twai_nrp1.py - NRP1: a relieved phalanx may leave the melee (twai_noretreat.gate, switch NRP1_ON).
Game test 05.12. battle 2 (field, TWAI defends): hoplites A1.3 fought E1.2 and E1.3 22 m ahead of the line. H4 handed
it over to A1.7 ("falls back"), PH3 switched the phalanx off, but the NR1d branch ran before relievers(), so the trace
showed "pulls back to recover | doing: phalanx holds in melee (NR1d)" for 45 s until A1.3 routed.
Rule: a phalanx with a leaving order that passes relievers() (own reliever for every enemy, NR_ONE_EACH, 3 s contact,
help-win rule) leaves; every other NR1d case still holds.
Synthetic states (positions in metres, bearing 0 = facing +z). Section G runs the real Commander over a SceneSim.
Start: python test_twai_nrp1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

import twai_exec as X  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_noretreat as NR  # noqa: E402
import twai_tactics as T  # noqa: E402

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
HOP, SWORD = "AOR_9_lucanian_hoplites", "Gal_Shortswordsmen"   # the game test's A1.3; a plain foot reliever
BACK = ("move", 0.0, -120.0, "run", None, None)                  # H4 "falls back" (100 m behind)
ATT2, ATT3 = ("attack", "E1.2", "melee"), ("attack", "E1.3", "melee")
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, bearing=None, men=150):
    return {"id": uid, "side": uid[0], "type": typ, "kind": "inf", "x": float(x), "z": float(z),
            "bearing": (0.0 if uid[0] == "A" else 180.0) if bearing is None else bearing, "men": men,
            "routing": False, "moving": False, "visible": True, "ammo": None, "general": False, "width": 30.0,
            "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def with_switch(mod, name, value, fn):
    old = getattr(mod, name)
    setattr(mod, name, value)
    try:
        return fn()
    finally:
        setattr(mod, name, old)


def scene(tick, a2_far=False, field=True, a3=HOP):
    """A1.3 in melee with E1.2 / E1.3 (6 m); A1.7 and A1.2 in contact with both (A1.2 far away with a2_far)."""
    us = [unit("A1.3", a3, 0, 0), unit("A1.7", SWORD, -10, 8), unit("A1.2", SWORD, 200, 0) if a2_far
          else unit("A1.2", SWORD, 12, 8), unit("E1.2", SWORD, -3, 6), unit("E1.3", SWORD, 5, 6)]
    st = {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "phase": "battle"}
    if field is not None:
        st["pa1_field"] = field
    return st


def run(orders, a2_far=False, field=True, a3=HOP, ticks=(100, 104, 105), logs=None, tac=None):
    """The gate on the same scene at each tick (the relievers' contact clock runs); returns (outputs, logs, ex)."""
    logs = [] if logs is None else logs
    t = tac or T.Tactician(DB, log=logs.append)
    ex, outs = X.Executor(), []
    for k in ticks:
        outs.append(NR.gate(t, ex, scene(k, a2_far, field, a3), dict(orders)))
    return outs, logs, ex


REL = {"A1.3": BACK, "A1.7": ATT2, "A1.2": ATT3}
nrp1 = lambda ls: [l for l in ls if l.startswith("NRP1: A1.3")]   # noqa: E731
nr1d = lambda ls: [l for l in ls if l.startswith("NR1d: A1.3")]   # noqa: E731

print("--- S. switch and module")
check("S1 switch NRP1_ON defined True in twai_noretreat", getattr(NR, "NRP1_ON", None) is True)
check("S2 A1.3 (AOR_9_lucanian_hoplites) is a phalanx for NR1d, the reliever is not",
      NR.phalanx(T.Tactician(DB, log=lambda m: None), unit("A1.3", HOP, 0, 0))
      and not NR.phalanx(T.Tactician(DB, log=lambda m: None), unit("A1.7", SWORD, 0, 0)))
check("S3 module stays at most 400 lines (test_twai_nr1b B-check)",
      sum(1 for _ in open(NR.__file__, encoding="utf-8")) <= 400)

print("--- R. relieved phalanx leaves")
outs, logs, ex = run(REL)
check("R1 first tick (reliever contact 0 s): NR1d still holds", outs[0]["A1.3"] == ("keep",) and nr1d(logs), outs[0])
check("R2 after %d s contact of A1.7 (E1.2) and A1.2 (E1.3): the fall back order goes" % NR.NR_RELIEF_S,
      outs[1]["A1.3"] == BACK and outs[2]["A1.3"] == BACK, outs)
check("R3 log once per episode: 'NRP1: A1.3 phalanx leaves the melee with E1.2, E1.3 (relieved by A1.2, A1.7)'",
      nrp1(logs) == ["NRP1: A1.3 phalanx leaves the melee with E1.2, E1.3 (relieved by A1.2, A1.7)"], nrp1(logs))
check("R4 no NR1d status left on the leaving tick", ex.status.get("A1.3") != "phalanx holds in melee (NR1d)"
      or outs[2]["A1.3"] == BACK, ex.status.get("A1.3"))
check("R5 the relievers keep their orders", outs[2]["A1.7"] == ATT2 and outs[2]["A1.2"] == ATT3, outs[2])

print("--- H. not relieved: NR1d hold as before")
outs, logs, _ = run({"A1.3": BACK, "A1.7": ATT2, "A1.2": ATT3}, a2_far=True)
check("H1 one reliever (A1.7) for two enemies (NR_ONE_EACH): keep, no NRP1 line",
      outs[2]["A1.3"] == ("keep",) and not nrp1(logs) and nr1d(logs), (outs[2], logs))
outs, logs, _ = run({"A1.3": BACK, "A1.7": ATT2, "A1.2": BACK})
check("H2 a reliever that leaves itself (A1.2 falls back too) does not count: keep", outs[2]["A1.3"] == ("keep",)
      and not nrp1(logs), outs[2])
outs, logs, _ = run(REL, ticks=(100, 101))
check("H3 reliever contact under NR_RELIEF_S: keep", outs[1]["A1.3"] == ("keep",) and not nrp1(logs), outs[1])
outs, logs, _ = with_switch(NR, "_losing", lambda tac, v, foes, now: True, lambda: run(REL))
check("H4 relievers H4 scores as clearly losing (NR1 help-win) do not count: keep",
      outs[2]["A1.3"] == ("keep",) and not nrp1(logs), outs[2])
outs, logs, _ = run({"A1.3": ATT3, "A1.7": ATT2, "A1.2": ATT3})
check("H5 relieved, but an attack on an enemy in contact is no leaving order: NR1d keep as before",
      outs[2]["A1.3"] == ("keep",) and not nrp1(logs), outs[2])
outs, _, _ = run({"A1.3": ("withdraw",), "A1.7": ATT2, "A1.2": ATT3})
check("H6 withdraw untouched", outs[2]["A1.3"] == ("withdraw",), outs[2])

print("--- O. switch off = today's hold; other units unchanged")
outs, logs, _ = with_switch(NR, "NRP1_ON", False, lambda: run(REL))
check("O1 NRP1_ON off: the relieved phalanx holds (keep, NR1d log, no NRP1)",
      all(o["A1.3"] == ("keep",) for o in outs) and nr1d(logs) and not nrp1(logs), outs)
outs, logs, _ = with_switch(NR, "NR_PHALANX_HOLD", False, lambda: run(REL))
check("O2 NR_PHALANX_HOLD off: the normal NR1 path, unchanged (no NRP1 line)", not nrp1(logs), logs)
on = run({"A1.3": BACK, "A1.7": ATT2, "A1.2": ATT3}, a3=SWORD)
off = with_switch(NR, "NRP1_ON", False, lambda: run({"A1.3": BACK, "A1.7": ATT2, "A1.2": ATT3}, a3=SWORD))
check("O3 non-phalanx A1.3 (swordsmen): same orders and logs with the switch on and off, no NRP1 line",
      on[0] == off[0] and on[1] == off[1] and not nrp1(on[1]), (on[0], off[0]))
on = run(REL, field=False)
off = with_switch(NR, "NRP1_ON", False, lambda: run(REL, field=False))
check("O4 pa1_field false (siege): unchanged, the relieved phalanx holds as with the switch off",
      on[0] == off[0] and on[0][2]["A1.3"] == ("keep",) and not nrp1(on[1]), (on[0][2], off[0][2]))
outs, _, _ = with_switch(T, "NORETREAT_ON", False, lambda: run(REL))
check("O5 NORETREAT_ON off: orders untouched", outs[2]["A1.3"] == BACK, outs[2])

print("--- G. full step: real Commander over a SceneSim, H4's fall back order injected into the gate from tick 4")


def g_run(a2_far=False):
    u = S.unit
    A = [u("A1.1", "Rom_General", 0, -300), u("A1.3", HOP, 0, -20, men=600), u("A1.7", SWORD, -12, -14),
         u("A1.2", SWORD, 250, -150) if a2_far else u("A1.2", SWORD, 12, -14)]
    E = [u("E1.1", "Car_General", 0, 320), u("E1.2", SWORD, -3, -15), u("E1.3", SWORD, 4, -15)]
    sim = S.SceneSim(A + E, {e.id: S.hold(40) for e in E})
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    S._write_prebattle("AI defender")
    logs, sent, seq = [], [], 1000
    GF.new_battle(S.DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), S.DB, S.GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = "easy"
    gate, first = NR.gate, [None]

    def inject(tac, ex, st, orders):
        if first[0] is None:
            first[0] = st["tick"]
        if st["tick"] - first[0] >= 4:
            orders = dict(orders)
            orders["A1.3"] = BACK
        return gate(tac, ex, st, orders)
    NR.gate = inject
    try:
        for _ in range(20):
            sim.step()
            st = X.parse_state(sim.state_text())
            lines = cmd.tick(st) or []
            u3, by = st["by_id"]["A1.3"], st["by_id"]
            both = all(not by[e]["routing"] and NR._d(NR._p(u3), NR._p(by[e])) <= T.CONTACT for e in ("E1.2", "E1.3"))
            sent += [l for l in lines if l.startswith("o=A1.3,") and both and not u3["routing"]]   # both still fight
            if lines:
                seq += 1
                sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
    finally:
        NR.gate = gate
    return logs, sent


gl_on, gs_on = g_run()
gl_off, gs_off = with_switch(NR, "NRP1_ON", False, g_run)
gl_far, gs_far = g_run(a2_far=True)
moves = lambda s: [l for l in s if l.startswith("o=A1.3,move")]   # noqa: E731
check("G1 switch on, relieved: NRP1 logs and A1.3's fall back move is sent while E1.2 and E1.3 both fight",
      nrp1(gl_on) and moves(gs_on), (nrp1(gl_on), gs_on, nr1d(gl_on)))
after = gs_on[gs_on.index(moves(gs_on)[0]):] if moves(gs_on) else []
check("G1b after the first fall back move no attack is sent to A1.3 while both still fight (no RP1p push back)",
      bool(after) and not [l for l in after if l.startswith("o=A1.3,attack")], gs_on)
check("G2 switch off: the old fault, NR1d holds, no fall back move while both fight", nr1d(gl_off) and not nrp1(gl_off)
      and not moves(gs_off), (gs_off, nrp1(gl_off)))
check("G3 not relieved (A1.2 far away): NR1d holds, no fall back move while E1.2 and E1.3 both fight",
      nr1d(gl_far) and not [l for l in nrp1(gl_far) if "E1.2, E1.3" in l] and not moves(gs_far), (gs_far, nrp1(gl_far)))
check("G4 no gate error line in any run", not [l for l in gl_on + gl_off + gl_far if "Traceback" in l], "-")

print("%d checks, %d failed" % (N[0], len(fails)))
print("RESULT nrp1: " + ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails))))
raise SystemExit(len(fails))
