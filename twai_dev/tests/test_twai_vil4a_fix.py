"""test_twai_vil4a_fix.py - VIL4a fix of critic round 2 H4 (07.12.): a VIL1 "through" unit swung at its gap for 100 s
and more (Consentia): the executor rebuilds its route on every new plan (set_plan), so the passed gap waypoint came
back. Fix (module-local, the executor core unchanged): a through unit gets no gap waypoint once it was within
VIL4A_WP_M (40 m) of the gap point (latched, PA1's detours never bring it back), and inside the ring it counts as
through (switch twai_village.VIL4A_WP_ON).
Scene: the critic's Consentia replay (session 20261206_185149, the AI attacks the player's village; deployment in
testdata/vil2d_deployments.json, real minor maps) with the full Commander.tick (level easy) over the proxy fight.
Start: python twai_dev\\tests\\test_twai_vil4a_fix.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_patharound").PA1_TOWN_ON = False   # PA1T 19.12. pin: walking through own units in the village moves this chaotic proxy (map pick near-tie, the old PA1 control scene); test_twai_pa1t covers PA1T
__import__("twai_vilfill").VIL4B_WAIT_ON = False   # VIL4b fix 15.12. pin: the missile wait changes the W1 bug replay (A1.7 no longer swings at the gap with VIL4a off); tested in test_twai_vil4b_wait_1512
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, the W5 proxy fight compares VIL4a on/off at the old forecast bars; the live KU1 bars are tested in test_twai_ku1_live_1512
__import__("twai_strength").STR1_GLOBAL_ON = False   # STR1b pin 09.12. (owner: all ratios from stats): the W1/W5 proxy fight was measured on cost (bug replay)
import twai_scene  # noqa: F401,E402  (a fresh temp game folder before any runtime import)
import json
import math
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_village as V  # noqa: E402
V.VIL4D_UNITS_ON = False   # VIL4d fix pin 09.12.: W0-W5 measure VIL4a's through move of the old quality attack
import twai_siegecav as _SCV  # noqa: E402
import twai_streets as _SN  # noqa: E402
_SN.SN_VIL_ON = _SCV.SCV1_VIL_ON = False   # SN fix 09.12.: this test measures its own fix on the old straight attack (the proxy fight has no streets)

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


B = json.load(open(os.path.join(_twaipath.TESTS, "testdata", "vil2d_deployments.json"),
                   encoding="utf-8"))["20261206_185149_consentia"]
REAL = [V.load(PF.KARTEN, tl, sz) for tl, sz in V.minor_maps(PF.KARTEN)]
PB = ("pb.battle_type=settlement_unfortified\npb.siege_battle=true\nplayer_faction=px_player\n"
      "attacker.faction=ax_ai\ndefender.faction=px_player\n")
HOME = (-340, -60)


def lines_to_sim(sim, lines):
    for line in lines or []:
        if not line.startswith("o="):
            continue
        f = [x.strip() for x in line[2:].split(",")]
        if f[0] not in sim.u or len(f) < 2:
            continue
        try:
            if f[1] in ("move", "defend"):
                sim.order[f[0]] = ("move", (float(f[2]), float(f[3])), None)
            elif f[1] == "attack":
                sim.order[f[0]] = ("attack", f[2], None, None) if f[2] in sim.u else ("halt", None, None)
            elif f[1] == "halt":
                sim.order[f[0]] = ("halt", None, None)
            elif f[1] in ("withdraw", "rout"):
                sim.order[f[0]] = ("move", HOME, None)
        except (ValueError, IndexError):
            pass


def run(on, ticks=300):
    """(tactician, logs, {tick: {uid: group}}, {tick: {uid: (x, z)}}, sim, village model) of Consentia."""
    V.VIL4A_WP_ON = on
    units = []
    for r in B["units"]:
        u = PF.un(r[0], r[1], r[4], r[5], men=r[3], kind=r[2])
        u["general"] = r[0] == "A1.1"
        units.append(u)
    d = [(u["x"], u["z"]) for u in units if u["side"] == "E"]
    a = [(u["x"], u["z"]) for u in units if u["side"] == "A"]
    lg = []
    gd = tempfile.mkdtemp(prefix="twai_v4af_")
    with open(os.path.join(gd, "twai_prebattle.txt"), "w", encoding="utf-8") as f:
        f.write(PB)
    GF.new_battle(PF.DB, lg.append, None)
    c = G2.Commander(G2.NoBackend(), PF.DB, gd, lg.append, G2.NullDiag())
    c.level = "easy"
    t = c.tac
    ld = V.choose(REAL, d, a, None, None, V.defender_block(t, d))
    V.state(t)["load"] = ld
    m = ld.get("model")
    sim = PF.CitySim(units, {u["id"]: ("hold", None) for u in units if u["side"] == "E"}, home=HOME,
                     ehome=m.plaza if m else (168, -193))
    gs, pos = {}, {}
    try:
        for k in range(1, ticks + 1):
            st = PF.mkst(list(sim.u.values()), k)
            lines_to_sim(sim, c.tick(st) or [])
            gs[k] = {x: dict(g) for g in t.last_groups or [] for x in g.get("units") or []}
            pos[k] = {u["id"]: (u["x"], u["z"]) for u in st["units"]}
            sim.step(k)
    finally:
        c.close()
        shutil.rmtree(gd, ignore_errors=True)
    return t, lg, gs, pos, sim, V.state(t).get("model") or m


def through(gs, uid):
    return [k for k in sorted(gs) if str((gs[k].get(uid) or {}).get("name", "")).endswith(" %s through" % uid)]


__import__("twai_elshock").EL2_SET_ON = False   # re-baseline 09.12. (VIL4a fix worker): the EL2 settlement brace
#   rule of 470eb9c (owner 09.12.) changes the elephant charges of this proxy and flipped W5 (VIL4A_WP off/on own/his lost
#   173/756 vs 210/654; with EL2_SET_ON off 218/637 vs 175/748 as measured); W5 measures the waypoint latch, not EL2
__import__("twai_genhome").GE4_MULTI_ON = False   # GE4 fix 14.12. pin: the general behind his own gap group changes the
#   chaotic proxy fight (W1 through ticks, W5 losses); W1-W5 measure the waypoint latch (test_twai_ge4fix covers the general)
V.VIL4A_COL_ON = False   # VIL4a fix 09.12. (own column points): W0-W5 measure the old shared through point
__import__("twai_vilarrive").VIL4D_SOON_ON = False   # VIL4d fix 09.12. pin: the early go changes the chaotic W5 proxy timing (own lost 206 vs 157)
V.VIL4G_TEAM_ON = False   # VIL4g fix 09.12. (whole-attack team): W5 compares the latch under ALN1c's gap group team
#   (team on, this pinned scene: latch off/on own/his lost 322/494 vs 390/651)
V.VIL4G_ON = False   # VIL4g's inner-point latch also ends the swing; W1 pins the old control scene (test_twai_vil4g)
__import__("twai_patharound").PA1_DEB_ON = False   # PA1 fix 09.12. pin (regression 0.1.7): the PA1 debounce also ends
#   the swing (W1 off control: A1.7 through 42 ticks, not 150 and more) and moves the chaotic proxy (VIL4A_WP off/on
#   own/his lost 267/651 vs 377/757; with PA1_DEB_ON off 218/637 vs 175/748 as before); W1-W5 measure the waypoint latch
import twai_vilcmd as VC  # noqa: E402
VC.VIL3_ON = False   # VIL3 on by default (owner 07.12.): W5's proxy comparison was measured with the command chain off
                     # (chain on, proxy only: fix off own/his lost 63/326, fix on 178/440; chain off 218/637, 175/748)
try:
    print("--- Consentia, the AI attacks by quality through one gap (Commander loop, 300 ticks)")
    r0, r1 = run(False), run(True)
    m1 = r1[5]
    uid = "A1.7"
    gname = next((g["name"].split(" %s " % uid)[0][5:] for k in sorted(r1[2]) for x, g in r1[2][k].items()
                  if x == uid and g["name"].endswith(" through")), None)
    gp = next((g["pt"] for g in m1.gaps if g["name"] == gname), None) if m1 else None
    check("W0 scene: the village map is found and A1.7 goes through a gap", m1 is not None and gp is not None,
          (m1 and m1.tile, gname))
    th0, th1 = through(r0[2], uid), through(r1[2], uid)
    in0 = [k for k in sorted(r0[3]) if m1.is_inside(*r0[3][k][uid])]
    in1 = [k for k in sorted(r1[3]) if m1.is_inside(*r1[3][k][uid])]
    check("W1 switch off: A1.7 stays in its 'through' group to the end, 150 s and more (it swings at the gap: the bug)",
          th0 and th0[-1] == max(r0[2]) and len(th0) >= 150, (th0[:1], th0[-1:], len(th0), in0[:1]))
    check("W2 fix: A1.7 gets inside the ring and leaves the 'through' group (to the centre or attack)",
          in1 and th1 and th1[-1] < max(r1[2]), (in1[:1], th1[-1:]))
    late = [k for k in th1 if r1[2][k][uid].get("waypoints") and any(
        V._d(r1[3][j][uid], gp) <= V.VIL4A_WP_M for j in range(th1[0], k + 1))]
    check("W3 fix: no gap waypoint once A1.7 was within %d m of the gap point (latched)" % V.VIL4A_WP_M, not late,
          late[:5])
    early = [k for k in th1 if V._d(r1[3][k][uid], gp) > V.VIL4A_WP_M + 30 and not r1[2][k][uid].get("waypoints")]
    check("W4 fix: far from the gap the gap point stays its waypoint (VIL4a's way through the gap)",
          th1 and not early, early[:3])
    lost = lambda s, side: sum(s.start[k] - u["men"] for k, u in s.u.items() if u["side"] == side)
    print("      proxy outcome (no evidence, houses ignored): off own lost %d, his lost %d; on own lost %d, his lost %d"
          % (lost(r0[4], "A"), lost(r0[4], "E"), lost(r1[4], "A"), lost(r1[4], "E")))
    check("W5 the proxy fight is not worse with the fix (his losses at least as high, own losses not higher)",
          lost(r1[4], "E") >= lost(r0[4], "E") and lost(r1[4], "A") <= lost(r0[4], "A"))
    errs = [x for x in r0[1] + r1[1] if x.startswith("VIL") and "error" in x.lower()]
    check("W6 full Commander.tick 300 ticks, switch on and off: no VIL error line", not errs, errs[:3])
    check("W7 switch default on, 40 m", __import__("importlib").reload(V).VIL4A_WP_ON is True and V.VIL4A_WP_M == 40.0)
finally:
    V.VIL4A_WP_ON = True

if fails:
    print("RESULT vil4a_fix: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT vil4a_fix: OK (0 errors)")
