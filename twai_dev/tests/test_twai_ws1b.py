"""test_twai_ws1b.py - WS1b/DD1b/PR1b/SPG1b (owner report 02.12.2026, game test 20261202_003728): pikes keep spot,
facing and front foe before the impact; DD1 never takes the block and merges close groups; pikes never chase the
general.
WS1b (twai_brace.py, switch WS1B_ON): a block member braced against a closing enemy within 60 m in front keeps one
order until melee (late pass in twai_general2.Commander.tick, PHX1 phalanx kept on). PR1b (twai_pairfront.PR1B_ON):
a block member keeps the enemy in front of its slot. DD1b (twai_detail.DD1B_ON): no pike or hoplite in the holding
line, the pair rejoins within 100 m or on the near bearing. SPG1b (twai_spearsongen.SPG1B_ON): no pike on the general.
Synthetic positions in metres (the line faces +z). Section E runs the real Commander over a SceneSim (full step).
Section F (BA2c, fix 05.12.2026, game test 20261205_130221, twai_blocktarget.BA2C_ON): full step, the hoplite A1.6
beside the pike is never braced against an enemy walking in 32 m beside its slot edge (BA2 gives it the one ahead).
Start: python twai_dev\\tests\\test_twai_ws1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

S.ensure_hashseed()

import twai_blocktarget as BT  # noqa: E402
import twai_brace as BRC  # noqa: E402
import twai_detail as DD  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_pairfront as PRF  # noqa: E402
import twai_pikewall as PKW  # noqa: E402
import twai_spearsongen as SPG  # noqa: E402
import twai_tactics as T  # noqa: E402

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
PIKE, SWORD, HOPL, GEN = "Gre_Bronze_Shield_Pike", "Gal_Shortswordsmen", "Gre_Hoplites", "Car_General"
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=30.0, moving=False, bearing=None):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": (0.0 if uid[0] == "A" else 180.0) if bearing is None else bearing, "men": men,
            "routing": False, "moving": moving, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": width, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False, "alt": None, "ability": None}


def scene(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}, "phase": "battle"}


def tactician(logs, st, roles=None):
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "field", "ai": "defender"}
    t.phase, t.phase_since, t.plan = "engage", 0, {"intent": "x", "posture": "defend"}
    t.roles = dict(roles or {"A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line2"})
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


class Ex:
    def __init__(self, last=None):
        self.last = dict(last or {})


def with_switch(mod, name, value, fn):
    old = getattr(mod, name)
    setattr(mod, name, value)
    try:
        return fn()
    finally:
        setattr(mod, name, old)


def own(extra=()):
    return [unit("A1.1", "Rom_General", 0, -200), unit("A1.2", PIKE, 0, 0), unit("A1.3", PIKE, 40, 0),
            unit("A1.4", SWORD, -60, 0), unit("A1.5", SWORD, 0, -40)] + list(extra)


def brace_run(e_steps, extra=(), t=None, logs=None):
    """Ticks 10, 11, ...: E1.2 at the given (x, z, moving) each tick; returns (tac, logs, braced per tick, last st)."""
    logs = [] if logs is None else logs
    out, st = [], None
    for k, (x, z, mv) in enumerate(e_steps):
        st = scene(10 + k, own() + [unit("E1.2", SWORD, x, z, moving=mv)] + list(extra))
        if t is None:
            t = tactician(logs, st)
        t.tick = st["tick"]
        out.append(BRC.braced(t, st, "A1.2"))
    return t, logs, out, st


print("--- A. WS1b: the brace of a block member against a closing enemy in front")
t, lg, b, st = brace_run([(0, 75, True), (0, 66, True), (0, 58, True)])
check("A1: E1.2 closes from 75 m to 58 m straight ahead: A1.2 braced against E1.2 inside 60 m only, logged",
      b == [None, None, "E1.2"] and any(l.startswith("WS1b: A1.2 braced against E1.2 (58 m, closing)") for l in lg),
      (b, lg))
_t, _l, b2, _s = brace_run([(0, 62, False), (0, 55, False)])
_t, _l, b3, _s = brace_run([(0, -70, True), (0, -55, True)])
check("A2: an enemy reported standing at 55 m, or closing from behind (outside the front arc): no brace",
      b2 == [None, None] and b3 == [None, None], (b2, b3))
_t, _l, b4, _s = brace_run([(-60, 70, True), (-60, 55, True)])
check("A3: E1.2 closing 55 m in front of the swordsmen A1.4 (no block member): A1.4 is never braced",
      BRC.braced(_t, _s, "A1.4") is None, b4)
pre = {"A1.2": ("move", 45.0, 0.0, "walk", 0.0, None)}
o = BRC.freeze(t, Ex({"A1.2": ("halt",)}), st, dict(pre))
check("A5: a new wall slot 45 m sideways for the braced, standing A1.2 is dropped: it keeps its halt, logged",
      o["A1.2"] == ("halt",) and any(l.startswith("WS1b: A1.2 keeps its brace against E1.2") for l in lg), (o, lg))
o2 = BRC.freeze(t, Ex(), st, {"A1.2": ("attack", "E1.2", "melee"), "A1.4": ("move", 1.0, 2.0, "walk", None, None)})
o4 = BRC.freeze(t, Ex(), st, {"A1.2": ("withdraw",)})
check("A6: an attack on its front foe and a withdraw pass; other units' orders untouched",
      o2 == {"A1.2": ("attack", "E1.2", "melee"), "A1.4": ("move", 1.0, 2.0, "walk", None, None)}
      and o4["A1.2"] == ("withdraw",), (o2, o4))
o3 = BRC.freeze(t, Ex(), st, {"A1.2": ("attack", "E1.16", None)})
check("A7: a BA2/PR1 re-target to E1.16 is dropped: the attack on E1.2 stays", o3["A1.2"] == ("attack", "E1.2", "melee"),
      o3)
lg5 = []
t5, _l, _b, st5 = brace_run([(15, 75, True), (15, 55, True)], logs=lg5)
st5["by_id"]["A1.2"].update(moving=True, bearing=90.0)
o5 = BRC.freeze(t5, Ex({"A1.2": ("move", 45.0, 0.0, "walk", 90.0)}), st5, {"A1.2": ("move", 45.0, 0.0, "walk", 90.0)})
check("A8: A1.2 walking sideways to its slot when braced: a straight attack on E1.2 instead (no halt facing sideways)",
      o5["A1.2"][:2] == ("attack", "E1.2"), o5)
wish = PKW.phalanx_wish(t, st["by_id"]["A1.2"], {}, [st["by_id"]["E1.2"]], st)
check("A9: PHX1 keeps the phalanx of the braced A1.2 on", wish is not None and wish[0] == "on"
      and "WS1b" in wish[1], wish)
lg11 = []
t11, _l, b11, _s = brace_run([(0, 75, True), (0, 58, True), (0, 30, True), (0, 7, True)], logs=lg11)
check("A10: the brace ends at melee (E1.2 within 8 m): NR1 takes over, logged", b11[1:] == ["E1.2", "E1.2", None]
      and any(l.startswith("WS1b: A1.2 brace against E1.2 ends (melee") for l in lg11), (b11, lg11))
lg12 = []
t12, _l, b12, _s = brace_run([(0, 75, True), (0, 58, True)] + [(0, 57.5, True)] * 11, logs=lg12)
check("A11: E1.2 stops at 57 m: the brace ends after %d s (stopped), logged" % BRC.WS1B_STALL_S,
      b12[1] == "E1.2" and b12[-1] is None and any("stopped" in l for l in lg12 if l.startswith("WS1b:")), (b12, lg12))
b13 = with_switch(BRC, "WS1B_ON", False, lambda: brace_run([(0, 75, True), (0, 58, True)])[2])
o13 = with_switch(BRC, "WS1B_ON", False, lambda: BRC.freeze(t, Ex(), st, dict(pre)))
check("A12 control: switch off: no brace, orders unchanged", b13 == [None, None] and o13 == pre, (b13, o13))

print("--- B. PR1b: a block member keeps the enemy in front of its slot")
lgb = []
stb = scene(50, own() + [unit("E1.2", SWORD, 0, 40), unit("E1.16", SWORD, 60, 40)])
tb = tactician(lgb, stb)
mine = [stb["by_id"][i] for i in ("A1.2", "A1.3", "A1.4")]
foes = [stb["by_id"]["E1.2"], stb["by_id"]["E1.16"]]
out = PRF._front_keep(tb, stb, mine, foes, {"A1.2": "E1.16", "A1.3": "E1.2"})
check("B1: PR1 by distance gave A1.2 E1.16 (72 m) while E1.2 stands straight ahead (40 m): A1.2 keeps E1.2, logged",
      out.get("A1.2") == "E1.2" and any(l.startswith("PR1b: A1.2 keeps E1.2 in front of its slot (PR1 by distance "
                                                       "wanted E1.16)") for l in lgb), (out, lgb))
check("B2: A1.3 (E1.16 straight ahead of it) gets E1.16, the swordsmen A1.4 are not touched",
      out.get("A1.3") == "E1.16" and "A1.4" not in out, out)
outb = with_switch(PRF, "PR1B_ON", False, lambda: PRF._front_keep(tb, stb, mine, foes, {"A1.2": "E1.16"}))
check("B3 control: switch off: the PR1 pair stays", outb == {"A1.2": "E1.16"}, outb)
stc = scene(51, own() + [unit("E1.2", SWORD, 0, 40), unit("A1.6", SWORD, 5, 25)])
tc = tactician([], stc)
outc = PRF._front_keep(tc, stc, [stc["by_id"]["A1.2"]], [stc["by_id"]["E1.2"]], {"A1.2": "E1.9"})
check("B4: the enemy in front already fights another own unit (A1.6): not taken from it", outc == {"A1.2": "E1.9"}, outc)

print("--- C. DD1b: the holding line never takes the block; the pair rejoins")
lgc = []
stc = scene(60, own() + [unit("E1.8", SWORD, 0, 600), unit("E1.9", SWORD, 30, 610)])
tcc = tactician(lgc, stc)
ids = [u["id"] for u, _r, _c in DD._cands(tcc, stc, [stc["by_id"]["E1.8"]], set())]
check("C1: no enemy near: the pikes A1.2, A1.3 are no holding line candidates, the swordsmen are, logged once",
      "A1.2" not in ids and "A1.3" not in ids and "A1.4" in ids
      and sum(1 for l in lgc if l.startswith("DD1b: the phalanx block (A1.2, A1.3) never joins")) == 1, (ids, lgc))
ids_off = with_switch(DD, "DD1B_ON", False, lambda: [u["id"] for u, _r, _c in DD._cands(
    tactician([], stc), stc, [stc["by_id"]["E1.8"]], set())])
check("C2 control: DD1B_ON off: the pikes are candidates again", "A1.2" in ids_off and "A1.3" in ids_off, ids_off)


def rejoin(lead_xz, near_xz, split=("A1.4",)):
    lg = []
    us = own() + [unit("E1.2", SWORD, near_xz[0], near_xz[1]), unit("E1.3", SWORD, near_xz[0] + 30, near_xz[1]),
                  unit("E1.15", SWORD, lead_xz[0], lead_xz[1])]
    st = scene(70, us)
    t = tactician(lg, st)
    s = DD.state(t)
    s["pair"] = {"near": {"E1.2", "E1.3"}, "far": {"E1.15"}, "t0": 0}
    s["split"], s["split_on"] = list(split), True
    foes = [st["by_id"][i] for i in ("E1.2", "E1.3", "E1.15")]
    r = DD._rejoin(t, s, s["pair"], foes, st["by_id"]["E1.15"], (0.0, -20.0))
    return r, s, lg


r1, s1, l1 = rejoin((30, 225), (0, 180))
check("C3: the far lead 45 m behind the near group: one group again, the hold line goes back to the engine, logged",
      r1 and s1["split"] == [] and not s1["split_on"] and s1["pair"].get("joined")
      and any(l.startswith("DD1b: the far group (lead E1.15) is 45 m from the near group: one group again") for l in l1),
      (r1, s1, l1))
_jd, DD.DD1B_JOIN_DEG = DD.DD1B_JOIN_DEG, 30.0   # the bearing rule is off by default since 02.12.; tested at 30
r2, s2, l2 = rejoin((60, 450), (0, 180))
DD.DD1B_JOIN_DEG = _jd
check("C4: (DD1B_JOIN_DEG 30) the far lead 270 m behind on the near bearing (8 deg off): no holding line (aligned), the pair stays",
      not r2 and s2["pair"].get("aligned") and s2["split"] == [] and any("near group's bearing" in l for l in l2),
      (r2, s2, l2))
r3, s3, l3 = rejoin((450, 0), (0, 180))
check("C5: the far lead 450 m on the right flank (about 90 deg off): the split stays", not r3 and not s3["pair"].get(
    "aligned") and s3["split"] == ["A1.4"] and s3["split_on"], (r3, s3, l3))

print("--- D. SPG1b: pikes never attack his general")
std = scene(80, own([unit("A1.7", HOPL, 80, 0)]) + [unit("E1.1", GEN, 20, 50)])
tdd = tactician([], std)
g = std["by_id"]["E1.1"]
fr = [SPG._free(tdd, std, [], [g], std["by_id"][i], g, 80, set()) for i in ("A1.2", "A1.7")]
fr_off = with_switch(SPG, "SPG1B_ON", False, lambda: SPG._free(tdd, std, [], [g], std["by_id"]["A1.2"], g, 80, set()))
check("D1: the pike A1.2 is no candidate against his general, the hoplites A1.7 still are; switch off: the pike is",
      fr == [False, True] and fr_off is True, (fr, fr_off))

print("--- E. full step: real Commander over a SceneSim (three pikes, his swordsmen walk in from 130 m)")


def run_sim(sim, ticks, ai_role, probe=None):
    """Real Commander (easy, no Claude) over a SceneSim (frame of test_twai_aln1stay.run_sim) -> logs."""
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
    for _i in range(ticks):
        sim.step()
        st = X.parse_state(sim.state_text())
        lines = cmd.tick(st) or []
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
        if probe:
            probe(sim)
    return logs


def e_run():
    u = S.unit
    A = [u("A1.1", "Rom_General", 0, -300), u("A1.2", PIKE, -55, -100), u("A1.3", PIKE, 0, -100),
         u("A1.4", PIKE, 55, -100), u("A1.5", SWORD, -120, -110), u("A1.6", SWORD, 120, -110)]
    E = [u("E1.1", "Car_General", 0, 400), u("E1.2", SWORD, 20, 30), u("E1.3", SWORD, -60, 40),
         u("E1.4", SWORD, 80, 40)]
    sim = S.SceneSim(A + E)
    rec = {}

    def probe(sim):
        for p in ("A1.2", "A1.3", "A1.4"):
            a = sim.units[p]
            d = min(math.dist(a.pos(), e.pos()) for e in sim.live("E") if not e.routing and e.id != "E1.1")
            rec.setdefault(p, []).append((sim.tick, a.x, a.z, a.bearing, d))
    logs = run_sim(sim, 45, "AI defender", probe)
    res = {}
    for p, rows in rec.items():
        win = [r for r in rows if 8.0 < r[4] <= 55.0]   # inside 55 m (one tick to see him closing) until melee
        if not win:
            res[p] = None
            continue
        t0, t1 = win[0][0], win[-1][0]
        mv = sum(1 for t, uid, sig, _l in sim.applied if uid == p and t0 <= t <= t1 and sig == "move")
        after = sum(1 for t, uid, sig, _l in sim.applied if uid == p and t1 < t <= t1 + 5 and sig == "move")
        turn = max(min(abs(r[3] - win[0][3]) % 360, 360 - abs(r[3] - win[0][3]) % 360) for r in win)
        res[p] = {"moves": mv, "turn": round(turn), "after": after}
    return res, logs


r_on, l_on = e_run()
r_off, l_off = with_switch(BRC, "WS1B_ON", False, e_run)
ok_on = all(v is not None for v in r_on.values())
check("E1: switch on: no move line for any pike between 55 m and melee, logged 'WS1b: ... braced'",
      ok_on and all(v["moves"] == 0 for v in r_on.values())
      and sum(1 for l in l_on if l.startswith("WS1b:") and "braced against" in l) == 3, (r_on, [
          l for l in l_on if l.startswith("WS1b")]))
check("E2: switch on: no pike turns more than 15 deg in that window (no re-forming before the impact)",
      ok_on and all(v["turn"] <= 15 for v in r_on.values()), r_on)
check("E3: switch on: no move line in the first 5 s of the melee either (NR1 holds it)",
      ok_on and all(v["after"] == 0 for v in r_on.values()), r_on)
check("E4 control: switch off: the old fault, the pikes get move lines and turn (realign) inside 55 m",
      all(v is not None for v in r_off.values()) and sum(v["moves"] for v in r_off.values()) >= 3
      and max(v["turn"] for v in r_off.values()) >= 45, r_off)

print("--- F. full step BA2c: an enemy walks in beside the block's flank (game test 20261205_130221)")


def lane_walk(x, reach=20.0):
    """E1.6 walks straight down its lane past the block; attacks an own unit that comes within reach."""
    def s(sim, e):
        near = [a for a in sim.live("A") if not a.routing and math.dist(a.pos(), e.pos()) <= reach]
        e.order = ("attack", min(near, key=lambda a: math.dist(a.pos(), e.pos())).id, "melee") if near else (
            "move", x, -400.0, False, None)
        return True
    return s


def f_run():
    """Block A1.6 (hoplite), A1.2 (pike), A1.3 (hoplite) in BO1 order, A1.8 beside it, A1.7 behind. E1.4, E1.3, E1.7
    stand in front of the slots; E1.6 walks in 32 m beyond A1.6's slot edge (BA2: A1.6 on E1.4). Returns (outward
    drift of A1.6 from E1.6 within 75 m until its first melee, logs)."""
    u = S.unit
    lane = -78.0 - 18.7 - 32.0
    A = [u("A1.1", "Rom_General", 0, -300), u("A1.6", HOPL, -26.35, -100, width=21.5),
         u("A1.2", PIKE, 0, -100, width=31.2), u("A1.3", HOPL, 26.35, -100, width=21.5), u("A1.8", SWORD, 60, -100),
         u("A1.7", SWORD, 0, -140)]
    E = [u("E1.1", "Car_General", 0, 400), u("E1.6", "Rom_Hastati", lane, 250, width=26),
         u("E1.4", "Rom_Hastati", -78, 60, width=26), u("E1.3", "Rom_Hastati", -20, 60, width=26),
         u("E1.7", "Rom_Hastati", 38, 60, width=26)]
    sim = S.SceneSim(A + E, {"E1.6": lane_walk(lane), "E1.4": S.hold(30), "E1.3": S.hold(30), "E1.7": S.hold(30)})
    rows = []

    def probe(sim):
        a, e6 = sim.units["A1.6"], sim.units["E1.6"]
        melee = min(math.dist(a.pos(), e.pos()) for e in sim.live("E") if not e.routing) <= 12.0
        rows.append((a.x, math.dist(a.pos(), e6.pos()), melee))
    logs = run_sim(sim, 160, "AI defender", probe)
    k0 = next((k for k, r in enumerate(rows) if r[1] <= 75.0), None)
    if k0 is None:
        return None, logs
    k1 = next((k for k in range(k0, len(rows)) if rows[k][2]), len(rows) - 1)
    return rows[k0][0] - min(r[0] for r in rows[k0:k1 + 1]), logs


d_on, lf_on = f_run()
d_off, lf_off = with_switch(BT, "BA2C_ON", False, f_run)
check("F1: switch on: A1.6 is not braced against E1.6 beside its slot, 'BA2c: A1.6 does not take E1.6 (WS1b brace)' "
      "logged, it walks at most 5 m outward before its melee (2 m)", d_on is not None and d_on <= 5.0
      and not any(l.startswith("WS1b: A1.6 braced against E1.6") for l in lf_on)
      and any(l.startswith("BA2c: A1.6 does not take E1.6 (WS1b brace)") for l in lf_on),
      (d_on, [l for l in lf_on if l.startswith(("BA2", "WS1b: A1.6"))]))
check("F2 control: BA2C_ON off: the game fault, A1.6 braced against E1.6 walks at least 15 m outward (22 m, gap "
      "beside the pike)", d_off is not None and d_off >= 15.0
      and any(l.startswith("WS1b: A1.6 braced against E1.6") for l in lf_off),
      (d_off, [l for l in lf_off if l.startswith(("BA2", "WS1b: A1.6"))]))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
