"""test_twai_nrf1.py - NRF1: RP1 (twai_meleerepeat._skip) takes NR1's full free set (twai_noretreat.free_set: EL4,
LH1c and ALN1 releases too) in field battles (st["pa1_field"]), switch twai_noretreat.NRF1_ON. TP1 stays unchanged.
Scene 00:54:29 (game test 20261202_003728): ALN1 released pike A1.2 from its melee with E1.3 and sent it back, TP1
turned it on its pursuer, and RP1 kept pushing the attack again, so the released unit was driven back into the melee.
Synthetic states (positions in metres, bearing 0 = facing +z). Section G runs the real Commander over a SceneSim.
Start: python twai_dev\\tests\\test_twai_nrf1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

S.ensure_hashseed()

import twai_alone as AL  # noqa: E402
import twai_elchain as EC  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_meleerepeat as MR  # noqa: E402
import twai_noretreat as NR  # noqa: E402
import twai_tactics as T  # noqa: E402

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SWORD, PIKE = "Gal_Shortswordsmen", "Gre_Bronze_Shield_Pike"
MR.RP1_ON, MR.RP1_ATTACK_S = True, 10   # pinned: RP1 on, 10 s repeat (owner 01.12.)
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


def scene(tick, us, field=True):
    st = {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "phase": "battle"}
    if field is not None:
        st["pa1_field"] = field
    return st


def with_switch(mod, name, value, fn):
    old = getattr(mod, name)
    setattr(mod, name, value)
    try:
        return fn()
    finally:
        setattr(mod, name, old)


def free_aln1(t, now, ids=("A1.2",)):
    t.__dict__["_aln1"] = {"tick": now, "free": set(ids)}


def free_el4(t, now, ids=("A1.2",)):
    EC._mem(t)["free"].update({i: now + 5 for i in ids})


def free_lh1c(t, now, ids=("A1.2",)):
    t.__dict__["_lh1"] = {"tick": now, "closed": True, "slot": set(ids), "drop": {i: 1 for i in ids}, "back": set()}


ATT = {"A1.2": ("attack", "E1.2", "melee")}


def repeat_run(typ=SWORD, free=None, field=True, logs=None):
    """A1.2 attacks E1.2 at 6 m at t=100 and again at t=110 (RP1 repeat due). free(t, now) marks A1.2 released at
    t=110. Returns the order lines of t=110."""
    t, ex = T.Tactician(DB, log=(logs if logs is not None else []).append), X.Executor()
    st = scene(100, [unit("A1.2", typ, 0, 0), unit("E1.2", SWORD, 0, 6)], field)
    ex.order_lines(st, MR.apply(t, ex, st, ATT))
    st = scene(110, [unit("A1.2", typ, 0, 0), unit("E1.2", SWORD, 0, 6)], field)
    if free:
        free(t, 110)
    return [l for l in ex.order_lines(st, MR.apply(t, ex, st, ATT)) if l.startswith("o=A1.2")]


REP = ["o=A1.2,attack,E1.2,melee"]

print("--- B. the shared free set (twai_noretreat.free_set)")
t = T.Tactician(DB)
t.withdrawn, t.hands_off, t.pk1_free = {"A1.9"}, {"A1.8"}, {"A1.7"}
st = scene(100, [unit("A1.2", PIKE, 0, 0), unit("E1.2", SWORD, 0, 6)])
free_aln1(t, 100, ("A1.4",))
free_el4(t, 100, ("A1.5",))
free_lh1c(t, 100, ("A1.2",))
base = NR.free_set(t, st, added=False)
check("B1 free_set without the added sets = RP1's old skip set (withdrawn, hands-off, pk1_free, PT1)",
      base == {"A1.9", "A1.8", "A1.7"} and with_switch(NR, "NRF1_ON", False, lambda: MR._skip(t, st)) == base, base)
full = NR.free_set(t, st)
check("B2 free_set adds EL4 A1.5, LH1c A1.2 (pike touching, calm), ALN1 A1.4", full == base | {"A1.5", "A1.2", "A1.4"},
      full)
off3 = with_switch(EC, "EL4_ON", False, lambda: with_switch(AL, "ALN1_ON", False, lambda: with_switch(
    __import__("twai_lineintact"), "LH1C_ON", False, lambda: NR.free_set(t, st))))
check("B3 EL4, LH1c and ALN1 switches off: free_set = the base set", off3 == base, off3)
check("B4 RP1's skip set in the field with NRF1 on = free_set", MR._skip(t, st) == full, MR._skip(t, st))

print("--- R. RP1 repeat of a released unit")
logs = []
l_on = repeat_run(free=free_aln1, logs=logs)
check("R1 ALN1 released A1.2, field, switch on: RP1 does not push its attack again", l_on == [], l_on)
check("R2 log 'NRF1: A1.2 released (EL4, LH1c or ALN1), RP1 leaves it alone'",
      logs.count("NRF1: A1.2 released (EL4, LH1c or ALN1), RP1 leaves it alone") == 1, logs)
l_off = with_switch(NR, "NRF1_ON", False, lambda: repeat_run(free=free_aln1))
check("R3 control switch off: today's behaviour, the attack is pushed again", l_off == REP, l_off)
l_siege = repeat_run(free=free_aln1, field=False)
l_none = repeat_run(free=free_aln1, field=None)
check("R4 pa1_field false or missing (siege, streets): unchanged, the attack is pushed again",
      l_siege == REP and l_none == REP, (l_siege, l_none))
check("R5 not released: the repeat stays (RP1 untouched)", repeat_run() == REP, repeat_run())
l_el4 = repeat_run(free=free_el4)
check("R6 EL4 released unit: no push; switch off pushes",
      l_el4 == [] and with_switch(NR, "NRF1_ON", False, lambda: repeat_run(free=free_el4)) == REP, l_el4)
l_lh = repeat_run(PIKE, free=free_lh1c)
check("R7 LH1c baited phalanx (pike) back to its line: no push; switch off pushes",
      l_lh == [] and with_switch(NR, "NRF1_ON", False, lambda: repeat_run(PIKE, free=free_lh1c)) == REP, l_lh)

# log once per release episode
logs = []
t, ex = T.Tactician(DB, log=logs.append), X.Executor()
for now, rel in ((100, True), (101, True), (102, False), (103, True)):
    st = scene(now, [unit("A1.2", SWORD, 0, 0), unit("E1.2", SWORD, 0, 6)])
    if rel:
        free_aln1(t, now)
    MR.apply(t, ex, st, ATT)
check("R8 one NRF1 line per release episode (released 100-101, free 102, released again 103: two lines)",
      sum(1 for l in logs if l.startswith("NRF1: A1.2")) == 2, logs)


print("--- E. RP1 retarget of a released unit")


def retarget(free=None):
    """A1.2 fought E1.2; at t=103 E1.2 is 40 m away, E1.4 in contact, A1.2 losing: RP1 turns it on E1.4."""
    t, ex = T.Tactician(DB), X.Executor()
    st = scene(100, [unit("A1.2", SWORD, 0, 0), unit("E1.2", SWORD, 0, 6), unit("E1.4", SWORD, 30, 30)])
    ex.order_lines(st, MR.apply(t, ex, st, ATT))
    t.hist["A1.2"] = [(91, 160), (103, 150)]
    st = scene(103, [unit("A1.2", SWORD, 0, 0), unit("E1.2", SWORD, 0, 40), unit("E1.4", SWORD, 5, 4)])
    if free:
        free(t, 103)
    return MR.apply(t, ex, st, ATT)["A1.2"]


r_ctl = retarget()
r_el4 = retarget(free_el4)
r_off = with_switch(NR, "NRF1_ON", False, lambda: retarget(free_el4))
check("E1 control: not released, RP1 turns A1.2 on E1.4 in contact", r_ctl == ("attack", "E1.4", "melee"), r_ctl)
check("E2 EL4 released: no turn, the order stays; switch off turns it (today's behaviour)",
      r_el4 == ATT["A1.2"] and r_off == ("attack", "E1.4", "melee"), (r_el4, r_off))

print("--- N. NR1 gate result unchanged, TP1 unchanged, errors, hopeless")


def gate_run():
    t, ex = T.Tactician(DB), X.Executor()
    st = scene(100, [unit("A1.2", SWORD, 0, 0), unit("A1.3", SWORD, 60, 0), unit("E1.2", SWORD, 0, 6),
                     unit("E1.3", SWORD, 60, 6)], field=False)
    t.hist["A1.2"] = t.hist["A1.3"] = [(95, 160), (100, 150)]
    free_aln1(t, 100)
    back = {"A1.2": ("move", 0.0, -80.0), "A1.3": ("move", 60.0, -80.0)}
    return NR.gate(t, ex, st, back)


g_on = gate_run()
g_off = with_switch(NR, "NRF1_ON", False, gate_run)
check("N1 NR1 gate: ALN1 released A1.2 marches back, A1.3 is held in its melee (also in a siege)",
      g_on["A1.2"] == ("move", 0.0, -80.0) and g_on["A1.3"][0] == "attack", g_on)
check("N2 NR1 gate result identical with NRF1 on and off", g_on == g_off, (g_on, g_off))
tc_src = open(os.path.join(MOD_CODE, "twai_turnchaser.py"), encoding="utf-8").read()
check("N3 TP1 unchanged: twai_turnchaser uses neither free_set nor NRF1", "free_set" not in tc_src
      and "NRF1" not in tc_src)
real = NR.free_set
NR.free_set = lambda *a, **k: 1 / 0
try:
    logs = []
    l_err = repeat_run(free=free_aln1, logs=logs)
finally:
    NR.free_set = real
check("N4 free_set raising: RP1 falls back to its base set, the repeat goes on, no RP1 error",
      l_err == REP and not any("RP1: error" in l for l in logs), (l_err, logs))
t, ex = T.Tactician(DB), X.Executor()
t.hopeless = True
st = scene(100, [unit("A1.2", SWORD, 0, 0), unit("E1.2", SWORD, 0, 6)])
free_aln1(t, 100)
check("N5 hopeless battle: RP1 returns the orders untouched", MR.apply(t, ex, st, ATT) is ATT)
check("N6 switch NRF1_ON defined True in twai_noretreat", getattr(NR, "NRF1_ON", None) is True)

print("--- G. full step: scene 00:54:29, real Commander over a SceneSim (lone pike A1.4 released by ALN1, TP1 turns "
      "it on its pursuer)")


def g_run():
    """Lone pike A1.4 in contact with E1.2 / E1.3, its block 130 m behind. ALN1_STAY_ON off brings back the ALN1
    release of the game test. After every tick A1.4's last send is aged (as if the attack had stood RP1_ATTACK_S),
    so RP1's repeat is due whenever its order is the same attack. Returns (logs, A1.4 lines per tick)."""
    u = S.unit
    A = [u("A1.1", "Rom_General", 0, -300), u("A1.2", PIKE, -60, -150), u("A1.3", PIKE, 0, -150),
         u("A1.4", PIKE, 0, -20, men=600)]
    E = [u("E1.1", "Car_General", 0, 320), u("E1.2", SWORD, 0, -14), u("E1.3", SWORD, 25, -5)]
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
    for _ in range(30):
        sim.step()
        st = X.parse_state(sim.state_text())
        lines = cmd.tick(st) or []
        sent += [(st["tick"], l) for l in lines if l.startswith("o=A1.4,")]
        if "A1.4" in cmd.ex.sent:
            cmd.ex.sent["A1.4"] = -100
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
    return logs, sent


def g_both():
    return g_run(), with_switch(NR, "NRF1_ON", False, g_run)


(gl_on, gs_on), (gl_off, gs_off) = with_switch(AL, "ALN1_STAY_ON", False, lambda: with_switch(
    MR, "RP1X_ON", False, g_both))


def rp1(ls):
    return [l for l in ls if l.startswith("RP1") and " A1.4 " in l]


def att_repeats(sent):
    return sum(1 for (k, l), (k0, l0) in zip(sent[1:], sent)
               if l == l0 and l.startswith("o=A1.4,attack") and k == k0 + 1)


check("G1 switch on: ALN1 releases A1.4, NRF1 logs it, RP1 never touches A1.4 (no repeat line, no attack resent "
      "on the next tick)", any(l.startswith("ALN1: A1.4") and "released" in l for l in gl_on)
      and any(l.startswith("NRF1: A1.4") for l in gl_on) and not rp1(gl_on) and att_repeats(gs_on) == 0,
      (rp1(gl_on), gs_on))
check("G2 control switch off: the old fault, RP1 pushes the released A1.4 back into the melee (attack resent)",
      any("RP1: A1.4 attack" in l and "repeated" in l for l in gl_off) and att_repeats(gs_off) >= 2,
      (rp1(gl_off), gs_off))
check("G3 TP1 unchanged: the same TP1 lines for A1.4 with the switch on and off",
      [l for l in gl_on if l.startswith("TP1: A1.4")] == [l for l in gl_off if l.startswith("TP1: A1.4")]
      and any(l.startswith("TP1: A1.4") for l in gl_on), [l for l in gl_on if l.startswith("TP1")])

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
