"""test_twai_kf1_replay.py - KF1: full-step replay guards for owner bugs that were fixed (twai_dev/docs/KNOWN_FIXES.md).

A module test checks its module alone; these checks run the real Commander (twai_general2, level easy, no Claude) with
the Tactician step, update_phase and every hook, so a later package that breaks an old fix is caught here.

R1 to R4, sally out on a field map (SO1/SO2, session 20261130_151845 battle 3): the session's prebattle file
(testdata/kf1_sally_prebattle.txt: seige_battle=true, settlement_unfortified, has_contested_garrison=true, defender
in_settlement=true, AI defender) and an open map (no buildings, no city or terrain map). The map evaluation still runs
for the first ticks (as in the session: "Battle plan waits for the terrain map (evaluation running)"), so the sally
check is decided only after several Tactician steps. The battle must end as a field battle in which the AI attacks.
In the session it stayed a siege: the GT24b stand-off breaker (twai_standoff, also called SO1) writes tac._so1 in
update_phase and the sally check stops at a set tac._so1. SO1b (own sally decision in twai_battlefield) fixed it: R1 passes.
R5 to R11, IV3 scenes (twai_scene.py, simulator): cavalry never frontal into pikes or spears (I4), the general never
charges free pikes (I8), one own unit per enemy side (OS1, I7), no general withdraw while the battle is not lost (I12).
R12 to R21, SceneSim scenes run through the real Commander (run_sim, tick based, no wall clock): ARMY1 (one enemy seen of
six: the posture ratio is the full army's), PKW2 (the pike block marches without PKW1 hold-and-go waits), ALN1 (no lone
foot advance over 40 m before the line), SPG1 (spears go for his mounted general), GE6 (the guard in melee near the
general holds). Each has a control run with the switch off that must show the old fault, so the check can bite.
Start: python twai_dev\\tests\\test_twai_kf1_replay.py   (re-runs itself with PYTHONHASHSEED=0, about 1 min)"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys
import time

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import
__import__("twai_strength").STR1_GLOBAL_ON = False   # pinned (STR1b 09.12.): R12 replays a cost-era log line (PS1 ratio on cost)

S.ensure_hashseed()

import twai_battlefield as BF  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_standoff as SO  # noqa: E402
import twai_alone as AL  # noqa: E402
import twai_fullarmy as FAR  # noqa: E402
import twai_guardhold as GH  # noqa: E402
import twai_marchline as ML  # noqa: E402
import twai_posture as PO  # noqa: E402
import twai_spearsongen as SG  # noqa: E402
import twai_terrain  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PREBATTLE = os.path.join(HERE, "testdata", "kf1_sally_prebattle.txt")
fails = []
N = [0]
PENDING_TICKS = 5          # map evaluation still running for these ticks (session: about 17 s)
TICKS = 25


def check(name, ok, info="", expected_fail=None):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)
        if expected_fail:
            print("      EXPECTED FAIL until %s" % expected_fail)


def sally_sim():
    """Open field: the AI (side A, battle defender with 10 units, as defender.units) south, the player (side E,
    attacker with 4 units) 300 m north. No buildings, no hidden units."""
    u = S.unit
    A = [u("A1.1", "Rom_General", 0, -260), u("A1.2", "Car_Libyan_Spears", -60, -200),
         u("A1.3", "Car_Libyan_Spears", -20, -200), u("A1.4", "Car_Libyan_Spears", 20, -200),
         u("A1.5", "Car_Libyan_Spears", 60, -200), u("A1.6", "Car_Infantry", -100, -200),
         u("A1.7", "Car_Infantry", 100, -200), u("A1.8", "Gre_Slingers", 0, -230),
         u("A1.9", "Car_Cav", -170, -210), u("A1.10", "Car_Cav", 170, -210)]
    E = [u("E1.1", "Rom_General", 0, 160), u("E1.2", "Rom_Hastati", -40, 100),
         u("E1.3", "Rom_Principes", 0, 100), u("E1.4", "Rom_Hastati", 40, 100)]
    return S.SceneSim(A + E, {"E1.%d" % i: S.hold() for i in range(1, 5)})


def run_sally(pending_ticks=PENDING_TICKS, ticks=TICKS, buildings=None):
    """Real Commander over the sally scene -> (tac, logs). pending_ticks: twai_terrain.map_pending is True for these
    ticks (the map evaluation after the click on Attack); then one wait of RECHECK_S wall seconds (the sally check
    looks again at most every RECHECK_S seconds) and the remaining ticks. buildings: b= entries for the state."""
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    with open(PREBATTLE, "r", encoding="utf-8") as src, \
            open(os.path.join(S.GAME_DIR, "twai_prebattle.txt"), "w", encoding="utf-8") as dst:
        dst.write(src.read())
    sim = sally_sim()
    logs = []
    GF.new_battle(S.DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), S.DB, S.GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = "easy"
    pend = [True]
    old = twai_terrain.map_pending
    twai_terrain.map_pending = lambda game_dir, now=None: pend[0]
    seq = 1000
    try:
        for i in range(ticks):
            if i == pending_ticks:
                pend[0] = False
                time.sleep(BF.RECHECK_S + 0.2)
            sim.step()
            st = X.parse_state(sim.state_text())
            if buildings:
                st["buildings"] = dict(buildings)
            lines = cmd.tick(st) or []
            if lines:
                seq += 1
                sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
        # the VIL1b village map loader runs in the background; under load it can still run after the last tick, so
        # tick on (wall clock, as in the game) until the sally check decided or VIL1B_WAIT_S + 10 s passed
        import twai_village as VLG
        t_end = time.time() + getattr(VLG, "VIL1B_WAIT_S", 20.0) + 10.0
        while not BF._decided(cmd.tac) and time.time() < t_end:
            time.sleep(0.5)
            sim.step()
            st = X.parse_state(sim.state_text())
            if buildings:
                st["buildings"] = dict(buildings)
            lines = cmd.tick(st) or []
            if lines:
                seq += 1
                sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
    finally:
        twai_terrain.map_pending = old
    return cmd.tac, logs


def kind(tac):
    b = getattr(tac, "battle", None) or {}
    return b.get("kind"), b.get("ai")


# R1-R2: the session case, full step path
tac, logs = run_sally()
# SO1 fix 15.12. (owner): a sally keeps the campaign role; here the AI defended in the campaign, so it stays defender
check("R1 sally out on a field map ends as a field battle, the AI keeps its campaign role (defender) (full step, map evaluation running first)",
      kind(tac) == ("field", "defender") and tac.battle.get("sally") is True,
      "%s, tac._so1=%r, log %s" % (kind(tac), getattr(tac, "_so1", None),
                                   [l[:120] for l in logs if "SO1" in l or "ally" in l][-6:]), expected_fail="SO1b")
check("R2 the battle started as the campaign said (siege, settlement_unfortified, AI defender)",
      any(l.startswith("BATTLE TYPE SIEGE") for l in logs) and
      (tac.battle or {}).get("campaign_type", (tac.battle or {}).get("battle_type")) == "settlement_unfortified",
      [l for l in logs if "BATTLE TYPE" in l][:2])

# R3: control: with the stand-off breaker off the same replay is a field battle (the clash is the cause)
SO.SO1_ON = False
try:
    tac3, logs3 = run_sally()
finally:
    SO.SO1_ON = True
check("R3 control: GT24b stand-off breaker off -> the same replay ends as a field battle",
      kind(tac3) == ("field", "defender") and any(l.startswith("Sally out:") for l in logs3), kind(tac3))   # SO1 fix 15.12.: role kept

# R4: real settlement evidence (b= buildings in the state) keeps the siege, decided at the first tick
tac4, logs4 = run_sally(pending_ticks=0, ticks=4, buildings={"b1": {"x": 0.0, "z": 0.0}})
check("R4 buildings in the state: the battle type stays (no field battle from the sally check)",
      kind(tac4)[0] == "siege" and any(l.startswith("Sally check:") and "stays" in l for l in logs4),
      (kind(tac4), [l for l in logs4 if l.startswith("Sally")][:2]))

# R5-R11: IV3 scenes, full Commander on the simulator
r3 = S.run_scene(3)
inv3 = r3["invariants"]
check("R5 scene cav-spears ran without errors", not r3["errors"] and not r3["logged_errors"],
      (r3["errors"][:2], r3["logged_errors"]))
check("R6 cavalry never frontal: no cavalry charge into a pike or spear front (I4, scene cav-spears)",
      inv3.get("I4") == 0, (inv3.get("I4"), r3["examples"].get("I4")))
check("R7 the general never charges free pikes (I8, scene cav-spears)", inv3.get("I8") == 0,
      (inv3.get("I8"), r3["examples"].get("I8")))
if inv3.get("I7"):
    print("INFO  scene cav-spears I7 (OS1 side rule): %s" % r3["examples"].get("I7"))
r2 = S.run_scene(2)
inv2 = r2["invariants"]
check("R8 scene pikes-bait ran without errors", not r2["errors"] and not r2["logged_errors"],
      (r2["errors"][:2], r2["logged_errors"]))
check("R9 cavalry never frontal into the pike front (I4, scene pikes-bait)", inv2.get("I4") == 0,
      (inv2.get("I4"), r2["examples"].get("I4")))
check("R10 one own unit per enemy side unless it loses (OS1, I7, scene pikes-bait)", inv2.get("I7") == 0,
      (inv2.get("I7"), r2["examples"].get("I7")))
check("R11 no general withdraw while the battle is not lost (I12, scenes pikes-bait and cav-spears)",
      inv2.get("I12") == 0 and inv3.get("I12") == 0, (inv2.get("I12"), inv3.get("I12")))


# ---------------------------------------------------------------- R12 to R21: scenes, real Commander, tick based
def run_sim(sim, ticks, ai_role="AI attacker", probe=None):
    """Real Commander (easy, no Claude) over a SceneSim for `ticks` ticks -> (cmd, logs). probe(i, sim, cmd, st)."""
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    S._write_prebattle(ai_role)
    logs = []
    GF.new_battle(S.DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), S.DB, S.GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = "easy"
    seq = 1000
    for i in range(ticks):
        sim.step()
        st = X.parse_state(sim.state_text())
        lines = cmd.tick(st) or []
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
        if probe:
            probe(i, sim, cmd, st)
    return cmd, logs


def with_switch(mod, name, value, fn):
    old = getattr(mod, name)
    setattr(mod, name, value)
    try:
        return fn()
    finally:
        setattr(mod, name, old)


def army1_scene():
    """ARMY1 (session 20261130_151845 battle 2 start): 6 of his units, only E1.2 seen, the others hidden far back."""
    u = S.unit
    A = [u("A1.1", "Rom_General", 0, -260), u("A1.2", "Car_Infantry", -75, -200), u("A1.3", "Car_Libyan_Spears", -25, -200),
         u("A1.4", "Car_Libyan_Spears", 25, -200), u("A1.5", "Car_Infantry", 75, -200), u("A1.6", "Car_Cav", -170, -210),
         u("A1.7", "Car_Cav", 170, -210)]
    E = [u("E1.1", "Rom_General", 0, 360), u("E1.2", "Rom_Hastati", -75, 300)]
    for i, x in enumerate((-40, 0, 40, 80, -80)):
        E.append(u("E1.%d" % (i + 3), "Rom_Principes", x, 420, hidden=True))
    return S.SceneSim(A + E, {e.id: S.hold() for e in E})


def army1_run():
    seen = []

    def probe(i, sim, cmd, st):
        if i == 10:
            seen.append(PO.ratio(cmd.tac, st))
    cmd, logs = run_sim(army1_scene(), 25, "AI attacker", probe)
    ps1 = [l for l in logs if l.startswith("PS1: power ratio")]
    return seen[0], ps1[0] if ps1 else ""


r_on, l_on = army1_run()
r_off, l_off = with_switch(FAR, "ARMY1_ON", False, army1_run)
check("R12 ARMY1: one enemy seen of six, the PS1 posture ratio is the full army's (%.2f, log: %s)" % (r_on, l_on[:60]),
      r_on < 1.3 and "default posture defend" in l_on, (r_on, l_on))
check("R13 ARMY1 control: switch off, the same scene reads %.2f from the one unit seen (the old fault)" % r_off,
      r_off > 2.0 and "default posture attack" in l_off, (r_off, l_off))

# R14-R15: PKW2, the pike block marches as one line (scene pikes-bait, the three pikes A1.3 to A1.5)
PIKES = ("A1.3", "A1.4", "A1.5")


def pkw2_run():
    rows = []

    def probe(i, sim, cmd, st):
        us = [sim.units[k] for k in PIKES]
        near = min(math.dist(a.pos(), e.pos()) for a in us for e in sim.live("E"))
        rows.append(([a.moving for a in us], [a.z for a in us], near))
    sim, role = S.scene2()
    cmd, logs = run_sim(sim, 200, role, probe)
    far = [r for r in rows if r[2] > 80]
    mixed = sum(1 for r in far if any(r[0]) and not all(r[0]))
    waits = [l for l in logs if l.startswith("PKW1:") and "waits for the pike wall" in l]
    adv = max(r[1][1] for r in far) - min(r[1][1] for r in far)
    return len(waits), mixed, len([l for l in logs if l.startswith("PKW2")]), adv


w_on, mixed_on, n2_on, adv_on = pkw2_run()
w_off, mixed_off, n2_off, _adv = with_switch(ML, "PKW2_ON", False, pkw2_run)
check("R14 PKW2: the pike block marches without PKW1 hold-and-go waits (%d waits, %d split ticks, %d PKW2 lines)" % (
    w_on, mixed_on, n2_on), w_on == 0 and n2_on > 0 and adv_on > 60.0 and mixed_on < mixed_off,
      (w_on, mixed_on, n2_on, adv_on, mixed_off))
check("R15 PKW2 control: switch off the same march waits %d times (%d split ticks)" % (w_off, mixed_off),
      w_off > 5 and n2_off == 0, (w_off, mixed_off, n2_off))


# R16-R17: ALN1, no lone foot advance over 40 m before the line (FLD7 overlap unit, AI defender, his foot 400 m away)
def aln1_scene():
    u = S.unit
    A = [u("A1.1", "Rom_General", 0, -300)] + [u("A1.%d" % (k + 2), "Gal_Shortswordsmen", -100 + 50 * k, -200, width=40)
                                               for k in range(5)]
    A += [u("A1.7", "Gal_Shortswordsmen", 160, -260, width=40), u("A1.8", "Car_Cav", -200, -230),
          u("A1.9", "Car_Cav", 200, -230)]
    E = [u("E1.1", "Car_General", 0, 320)] + [u("E1.%d" % (k + 2), "Gal_Shortswordsmen", -125 + 50 * k, 200, width=40)
                                              for k in range(6)]
    return S.SceneSim(A + E, {e.id: S.hold(30) for e in E}), "AI defender"


def aln1_run():
    worst = [(-999, "")]

    def probe(i, sim, cmd, st):
        foot = [a for a in sim.live("A") if a.kind == "inf" and not a.general]
        zs = sorted(a.z for a in foot)
        med = zs[len(zs) // 2]
        for a in foot:
            if min(math.dist(a.pos(), e.pos()) for e in sim.live("E")) > 40.0 and a.z - med > worst[0][0]:
                worst[0] = (a.z - med, a.id)
    sim, role = aln1_scene()
    cmd, logs = run_sim(sim, 150, role, probe)
    return worst[0], len([l for l in logs if l.startswith("ALN1:")])


(a_on, id_on), n_on = aln1_run()
(a_off, id_off), n_off = with_switch(AL, "ALN1_ON", False, aln1_run)
check("R16 ALN1: no foot unit more than %d m ahead of the line before contact (worst %s %.0f m, %d ALN1 lines)" % (
    AL.ALN1_AHEAD_M, id_on, a_on, n_on), a_on <= AL.ALN1_AHEAD_M and n_on > 0, (a_on, id_on, n_on))
check("R17 ALN1 control: switch off the FLD7 overlap unit %s walks %.0f m ahead of the line (the old fault)" % (
    id_off, a_off), a_off > AL.ALN1_AHEAD_M and n_off == 0, (a_off, id_off, n_off))


# R18-R19: SPG1, spears are the answer to his mounted general standing in front of our foot
def spg1_run():
    first = {}

    def probe(i, sim, cmd, st):
        for a in sim.live("A"):
            o = a.order
            if o and o[0] == "attack" and o[1] == "E1.1" and a.type == "Car_Libyan_Spears":
                first.setdefault(a.id, i)
    u = S.unit
    A = [u("A1.1", "Rom_General", 0, -300), u("A1.2", "Car_Libyan_Spears", -60, -200),
         u("A1.3", "Car_Libyan_Spears", 0, -200), u("A1.4", "Car_Libyan_Spears", 60, -200),
         u("A1.5", "Car_Cav", -160, -215), u("A1.6", "Car_Infantry", 120, -200), u("A1.7", "Gre_Slingers", 0, -235)]
    E = [u("E1.1", "Car_General", 20, -140), u("E1.2", "Rom_Hastati", -60, 300), u("E1.3", "Rom_Hastati", 0, 300),
         u("E1.4", "Rom_Hastati", 60, 300)]
    cmd, logs = run_sim(S.SceneSim(A + E, {e.id: S.hold(40) for e in E}), 35, "AI attacker", probe)
    return first, [l for l in logs if l.startswith("SPG1: ") and "attacks his general" in l]


# owner 15.12.: CMD4_GEN_R 1.5 (was 2.0): GH2 masses his general with ours earlier and E1.1 routs before the spears start, so
# the control scene runs with the old need of 2.0 (the SPG1 spear rule is the test, not the cavalry timing)
import twai_cmdcav as CMDC  # noqa: E402
f_on, sl_on = with_switch(CMDC, "CMD4_GEN_R", 2.0, spg1_run)
f_off, sl_off = with_switch(CMDC, "CMD4_GEN_R", 2.0, lambda: with_switch(SG, "SPG1_ON", False, spg1_run))
check("R18 SPG1: free spears attack his mounted general 60 m before our foot (%s)" % sorted(f_on),
      len(f_on) >= 1 and bool(sl_on), (f_on, sl_on[:1]))
check("R19 SPG1 control: switch off no spear unit goes for him in the same ticks", not f_off and not sl_off,
      (f_off, sl_off))


# R20-R21: GE6, a guard in melee near our general holds (GE3 guard on his rider, his second rider beside)
def ge6_run():
    u = S.unit
    A = [u("A1.1", "Rom_General", 60, -235), u("A1.2", "Car_Libyan_Spears", -60, -200),
         u("A1.3", "Car_Libyan_Spears", 0, -200), u("A1.4", "Car_Libyan_Spears", 60, -200),
         u("A1.5", "Car_Infantry", -30, -235), u("A1.6", "Car_Cav", -160, -215), u("A1.7", "Car_Infantry", 30, -235)]
    E = [u("E1.1", "Car_General", 0, 300), u("E1.2", "Car_Cav", 110, -175), u("E1.3", "Car_Cav", 125, -150),
         u("E1.4", "Rom_Hastati", -60, 300), u("E1.5", "Rom_Hastati", 60, 300)]
    sc = {"E1.1": S.hold(40), "E1.4": S.hold(40), "E1.5": S.hold(40)}
    sim = S.SceneSim(A + E, sc)
    cmd, logs = run_sim(sim, 100, "AI attacker")
    return [l for l in logs if l.startswith("GE6: ")], sim.units["A1.4"].routing


g_on, rout = ge6_run()
g_off, _rout = with_switch(GH, "GE6_ON", False, ge6_run)
check("R20 GE6: the guard A1.4 in melee with his rider near our general holds ('GE6: ... guard holds' logged)",
      bool(g_on) and "guard holds on E1.2" in g_on[0] and not rout, (g_on[:1], rout))
check("R21 GE6 control: switch off no GE6 line", not g_off, g_off[:1])

print("RESULT: %s (%d of %d checks)" % ("OK" if not fails else "FAILED (%d)" % len(fails), N[0] - len(fails), N[0]))
sys.exit(len(fails))
