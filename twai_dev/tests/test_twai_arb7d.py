"""test_twai_arb7d.py - ARB7d: brace before re-slot (twai_bracefirst.py, switch ARB7D_MODE, rebuild package 16).
ARCHITECTURE_TARGET 2.4 example 4: a braced unit (WS1b pike or hoplite, SW1 plain spear, a front foe closing within
60 m) keeps one order until impact; the F planners PR1 (contact pairs), DD1 (holding line) and SPG1 (spears on his
general) read one precondition and plan no re-slot. Today's private rules PR1b, DD1b and SPG1b stay. Owner G: a
faster rider from behind within 20 m still makes TP1 turn a braced unit.
A. data and hooks. B. the precondition. C. the call sites. D. owner G (TP1). E. full steps: the WS1b section E scene
(one order until impact, phalanx on), a braced spear and his general (SPG1 waits), scenes 1 to 6 (shadow equals off).
Synthetic positions in metres (the line faces +z).
Start: python twai_dev\\tests\\test_twai_arb7d.py   (re-runs itself with PYTHONHASHSEED=0)"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_pursuit2 as _P2PIN   # noqa: E402
_P2PIN.PU2_PLAYER_HOPELESS_ON = False   # PU2 fix 14.12.: this file expects riders that chase routers; the gate itself is tested in test_twai_pu2_hopeless.py
import math
import os
import re

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

S.ensure_hashseed()

import twai_bracefirst as BF  # noqa: E402
import twai_brace as BRC  # noqa: E402
import twai_detail as DD  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_flankrule as FLR  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_ladder as LAD  # noqa: E402
import twai_ladrules as LR  # noqa: E402
import twai_pairfront as PRF  # noqa: E402
import twai_pikefront as PF  # noqa: E402
import twai_pikewall as PKW  # noqa: E402
import twai_spearsongen as SPG  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_turnchaser as TC  # noqa: E402

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
PIKE, SWORD, SPEAR, GEN = "Gre_Bronze_Shield_Pike", "Gal_Shortswordsmen", "Car_Libyan_Spears", "Car_General"
LANCER = "3c_Ala_Armoured_Steppe_Lancers"
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)[:500]))
    if not ok:
        fails.append(name)


def with_switch(mod, name, value, fn):
    old = getattr(mod, name)
    setattr(mod, name, value)
    try:
        return fn()
    finally:
        setattr(mod, name, old)


def md(value, fn):
    return with_switch(BF, "ARB7D_MODE", value, fn)


def unit(uid, typ, x, z, men=150, width=30.0, moving=False, bearing=None):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": (0.0 if uid[0] == "A" else 180.0) if bearing is None else bearing, "men": men,
            "routing": False, "moving": moving, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": width, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False, "alt": None, "ability": None}


def scene(tick, units, field=True):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}, "phase": "battle",
            "pa1_field": field}


def tactician(logs, st, roles=None):
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "field", "ai": "defender"}
    t.phase, t.phase_since, t.plan = "engage", 0, {"intent": "x", "posture": "defend"}
    t.roles = dict(roles or {"A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line2", "A1.6": "line1"})
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def own(extra=()):
    """A1.2, A1.3 pikes, A1.4 swordsmen, A1.6 plain spears (Libyan spears), the line faces +z."""
    return [unit("A1.1", "Rom_General", 0, -200), unit("A1.2", PIKE, 0, 0), unit("A1.3", PIKE, 40, 0),
            unit("A1.4", SWORD, -60, 0), unit("A1.5", SWORD, 0, -40), unit("A1.6", SPEAR, 100, 0)] + list(extra)


def sw1_wait(t, uid, eid, state="wait"):
    """The SW1 record of a plain spear that takes the charge of eid standing (twai_spearwait._unit)."""
    t.__dict__["_sw1"] = {"prev": {}, "rec": {uid: {"state": state, "eid": eid, "face": (0.0, 0.0), "kind": "cavalry",
                                                    "t0": 1}}, "pin": {}, "rule": None, "tick": t.tick}


print("--- A. data and hooks")
src = {m: open(os.path.join(MOD_CODE, m + ".py"), encoding="utf-8").read()
       for m in ("twai_pairfront", "twai_detail", "twai_spearsongen", "twai_tactics", "twai_turnchaser",
                 "twai_ladrules", "twai_bracefirst")}
calls = {m: len(re.findall(r"twai_bracefirst\"\)\.exempt\(", src[m])) for m in ("twai_pairfront", "twai_detail",
                                                                              "twai_spearsongen")}
check("A1: ARB7D_MODE 'live' (owner 04.12.), modes off/shadow/live; one exempt call per site (PR1, DD1, SPG1); no "
      "tactician line; TP1 and LAD2 never read twai_bracefirst (owner G stays in tp1_braced)",
      BF.ARB7D_MODE == "live" and BF.MODES == ("off", "shadow", "live") and calls == {
          "twai_pairfront": 1, "twai_detail": 1, "twai_spearsongen": 1}
      and "twai_bracefirst" not in src["twai_tactics"] + src["twai_turnchaser"] + src["twai_ladrules"]
      and "_arb7d" in src["twai_bracefirst"], calls)

print("--- B. the precondition not_braced")
lg = []
stb = scene(50, own() + [unit("E1.3", LANCER, 100, 45), unit("E1.4", LANCER, 100, -45), unit("E1.5", LANCER, 100, 75)])
tb = tactician(lg, stb)
sw1_wait(tb, "A1.6", "E1.3")
real_braced = BRC.braced
BRC.braced = lambda tac_, st, uid: "E1.9" if uid == "A1.2" else None
try:
    nb = [BF.not_braced(tb, u, stb) for u in ("A1.2", "A1.3", "A1.4", "A1.6")]
    nb_off = md("off", lambda: [BF.not_braced(tb, u, stb) for u in ("A1.2", "A1.6")])
    nb_sh = md("shadow", lambda: [BF.not_braced(tb, u, stb) for u in ("A1.2", "A1.6")])
    nb_siege = [BF.not_braced(tb, u, scene(50, stb["units"], field=False)) for u in ("A1.2", "A1.6")]
finally:
    BRC.braced = real_braced
check("B1: live: the WS1b braced pike A1.2 and the SW1 spear A1.6 (rider E1.3 45 m in front) are braced; the free pike "
      "A1.3 and the swordsmen A1.4 are not", nb == [False, True, True, False], nb)
check("B2: off, shadow and a siege (pa1_field false): never braced (today)",
      nb_off == [True, True] and nb_sh == [True, True] and nb_siege == [True, True], (nb_off, nb_sh, nb_siege))
res = []
for eid, state in (("E1.4", "wait"), ("E1.5", "wait"), ("E1.3", "hit")):
    sw1_wait(tb, "A1.6", eid, state)
    res.append(BF.not_braced(tb, "A1.6", stb))
check("B3: the spear is not braced with its foe behind it (E1.4), 75 m away (over WS1B_M 60) or after the impact "
      "(SW1 'hit': the brace ends at melee)", res == [True, True, True], res)
seen = []
BRC.braced = lambda tac_, st, uid: seen.append(uid) or "E1.9"
try:
    ex_off = md("off", lambda: [BF.exempt(tb, stb, stb["by_id"]["A1.2"], v, "SPG1") for v in (True, False)])
    ex_short = BF.exempt(tb, stb, stb["by_id"]["A1.2"], True, "SPG1")
finally:
    BRC.braced = real_braced
check("B4: exempt: off returns today's rule exactly and never reads the brace; live with today's rule true needs no "
      "brace either (short circuit)", ex_off == [True, False] and ex_short is True and not seen, (ex_off, seen))
lg2 = []
tb2 = tactician(lg2, stb)
sw1_wait(tb2, "A1.6", "E1.3")
sh = md("shadow", lambda: BF.exempt(tb2, stb, stb["by_id"]["A1.6"], False, "SPG1"))
BRC.braced = lambda tac_, st, uid: 1 / 0
try:
    er = [BF.exempt(tb2, stb, stb["by_id"]["A1.2"], False, "PR1"), BF.exempt(tb2, stb, stb["by_id"]["A1.3"], False, "PR1")]
finally:
    BRC.braced = real_braced
check("B5: shadow logs 'ARB7d shadow: A1.6 braced against E1.3 (45 m): SPG1 would wait' and keeps today's rule; an "
      "error gives today's rule and one 'ARB7d error' line",
      sh is False and any(x.startswith("ARB7d shadow: A1.6 braced against E1.3 (45 m): SPG1 would wait") for x in lg2)
      and er == [False, False] and sum(1 for x in lg2 if x.startswith("ARB7d error")) == 1, (sh, er, lg2))

print("--- C. the call sites (PR1, DD1, SPG1)")
stc = scene(60, own() + [unit("E1.3", SWORD, 100, 45), unit("E1.9", SWORD, 160, 40), unit("E1.1", GEN, 120, 60)])


def spg(mode_):
    lgx = []
    t = tactician(lgx, stc)
    sw1_wait(t, "A1.6", "E1.3")
    g = stc["by_id"]["E1.1"]
    return md(mode_, lambda: [SPG._free(t, stc, [], [g], stc["by_id"][i], g, 80, set()) for i in ("A1.2", "A1.6")]), lgx


(s_live, s_lg), (s_off, _) = spg("live"), spg("off")
check("C1 SPG1: the braced spear A1.6 is no candidate against his general E1.1 (live, logged 'ARB7d: A1.6 braced "
      "against E1.3 (45 m): SPG1 waits'); off: it is; the pike A1.2 stays out in both (SPG1b kept)",
      s_live == [False, False] and s_off == [False, True]
      and any(x.startswith("ARB7d: A1.6 braced against E1.3 (45 m): SPG1 waits, no re-slot until impact")
              for x in s_lg), (s_live, s_off, s_lg))


def dd1(mode_, ws=True):
    t = tactician([], stc)
    sw1_wait(t, "A1.6", "E1.3")
    return md(mode_, lambda: with_switch(DD, "DD1B_ON", ws, lambda: [u["id"] for u, _r, _c in DD._cands(
        t, stc, [stc["by_id"]["E1.9"]], set())]))


d_live, d_off, d_nob = dd1("live"), dd1("off"), dd1("live", ws=False)
check("C2 DD1: live the braced spear A1.6 joins no holding line, the swordsmen A1.4 still do; off: A1.6 does; the "
      "pikes stay out in both (DD1b kept)", "A1.6" not in d_live and "A1.4" in d_live and "A1.6" in d_off
      and not ({"A1.2", "A1.3"} & set(d_live + d_off)), (d_live, d_off))
check("C3 DD1: DD1B_ON off and ARB7d live: the pikes are candidates again (no WS1b brace here), the braced spear not "
      "(the private rule and the precondition are separate)", "A1.2" in d_nob and "A1.6" not in d_nob, d_nob)


def pr1(mode_):
    t = tactician([], stc)
    sw1_wait(t, "A1.6", "E1.3")
    mine = [stc["by_id"][i] for i in ("A1.2", "A1.4", "A1.6")]
    foes = [stc["by_id"][i] for i in ("E1.3", "E1.9")]
    return md(mode_, lambda: PRF._front_keep(t, stc, mine, foes, {"A1.6": "E1.9", "A1.4": "E1.3"}))


p_live, p_off = pr1("live"), pr1("off")
check("C4 PR1: live the braced spear A1.6 keeps E1.3 in front (PR1 by distance wanted E1.9); off: the pair stays; the "
      "swordsmen A1.4 never get a front keep", p_live.get("A1.6") == "E1.3" and p_off.get("A1.6") == "E1.9"
      and p_off.get("A1.4") == "E1.3", (p_live, p_off))


def pr1_pair(mode_, eid):
    """A spear A1.7 (first in mine, SW1 braced against eid) and the pike A1.2 share the foot enemy E1.2 in front."""
    us = own([unit("A1.7", SPEAR, 25, 0)]) + [unit("E1.2", SWORD, 12, 40), unit("E1.3", LANCER, 25, 45),
                                              unit("E1.16", SWORD, 90, 60)]
    s = scene(61, us)
    t = tactician([], s, {"A1.2": "line1", "A1.7": "line1"})
    sw1_wait(t, "A1.7", eid)
    mine = [s["by_id"]["A1.7"], s["by_id"]["A1.2"]]
    foes = [s["by_id"][i] for i in ("E1.2", "E1.3", "E1.16")]
    return md(mode_, lambda: PRF._front_keep(t, s, mine, foes, {"A1.7": "E1.16", "A1.2": "E1.16"}))


pp = [pr1_pair("live", "E1.3"), pr1_pair("off", "E1.3"), pr1_pair("live", "E1.2")]
check("C6 PR1: a braced spear first in the list never takes the pike's front foe: braced against the rider E1.3 its "
      "pair stays (PR1 pairs foot); braced against E1.2 both keep E1.2; the pike A1.2 keeps E1.2 as with ARB7d off",
      pp[0] == pp[1] == {"A1.7": "E1.16", "A1.2": "E1.2"} and pp[2] == {"A1.7": "E1.2", "A1.2": "E1.2"}, pp)
st_s = scene(60, stc["units"], field=False)
ts = tactician([], st_s)
sw1_wait(ts, "A1.6", "E1.3")
g_s = st_s["by_id"]["E1.1"]
check("C5 siege (pa1_field false): the spear is a SPG1 candidate as today",
      SPG._free(ts, st_s, [], [g_s], st_s["by_id"]["A1.6"], g_s, 80, set()) is True)

print("--- D. owner G: a faster rider from behind within 20 m still makes TP1 turn a braced unit")
TC.TP1_ON, TC.TP1B_ON = True, True
BRACE = ("attack", "E1.1", None)


def tp1(order, z, field=True, braced=True):
    t = T.Tactician(DB, log=[].append)
    t.poshist["E1.2"] = [(300 - a, 0.0, z - a * 7.0) for a in (5, 2, 1, 0)]
    us = [unit("A1.2", SWORD, 0, 0, moving=True), unit("E1.1", SWORD, 0, 50), unit("E1.2", LANCER, 0, z, moving=True)]
    BRC.braced = (lambda tac_, st, uid: "E1.1" if uid == "A1.2" else None) if braced else real_braced
    try:
        return with_switch(LAD, "LAD1_ON", True, lambda: TC.apply(t, X.Executor(), scene(300, us, field),
                                                                   {"A1.2": order}))["A1.2"]
    finally:
        BRC.braced = real_braced


g_live = [tp1(BRACE, -18.0), tp1(BRACE, 18.0), tp1(("halt", None), -18.0, braced=False)]
g_off = md("off", lambda: [tp1(BRACE, -18.0), tp1(BRACE, 18.0)])
TURN = ("attack", "E1.2", "melee")
check("D1: ARB7d live: a braced unit (brace attack on its front foe) with a lancer 18 m behind and closing turns on it "
      "(TP1, owner G); the rider from the front: the brace wins; same as off",
      g_live[:2] == [TURN, BRACE] and g_off == [TURN, BRACE], (g_live, g_off))
check("D2: ARB7d live: a halting unit (the SW1 spear halt) caught from behind within 20 m turns too",
      g_live[2] == TURN, g_live)

print("--- E. full steps: real Commander over a SceneSim")


def run_sim(sim, ticks, ai_role, probe=None):
    """Real Commander (easy, no Claude) over a SceneSim (frame of test_twai_ws1b.run_sim) -> (logs, sent per tick)."""
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    del FLR._LINES[:]   # module level line memories (as test_twai_arb7c.scene_run)
    del PF._LINES[:]
    PF._SAID.clear()
    S._write_prebattle(ai_role)
    logs, sent = [], []
    GF.new_battle(S.DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), S.DB, S.GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = "easy"
    seq = 1000
    for _i in range(ticks):
        sim.step()
        st = X.parse_state(sim.state_text())
        lines = cmd.tick(st) or []
        sent.append(list(lines))
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
        if probe:
            probe(sim, cmd, st)
    cmd.close()
    return logs, sent


def e_run():
    """test_twai_ws1b section E: three pikes, his swordsmen walk in from 130 m."""
    u = S.unit
    A = [u("A1.1", "Rom_General", 0, -300), u("A1.2", PIKE, -55, -100), u("A1.3", PIKE, 0, -100),
         u("A1.4", PIKE, 55, -100), u("A1.5", SWORD, -120, -110), u("A1.6", SWORD, 120, -110)]
    E = [u("E1.1", "Car_General", 0, 400), u("E1.2", SWORD, 20, 30), u("E1.3", SWORD, -60, 40),
         u("E1.4", SWORD, 80, 40)]
    sim = S.SceneSim(A + E)
    rec, phx = {}, {}

    def probe(sim, cmd, st):
        for p in ("A1.2", "A1.3", "A1.4"):
            a = sim.units[p]
            d = min(math.dist(a.pos(), e.pos()) for e in sim.live("E") if not e.routing and e.id != "E1.1")
            rec.setdefault(p, []).append((sim.tick, a.x, a.z, a.bearing, d))
            if 8.0 < d <= 55.0 and BRC.braced(cmd.tac, st, p):
                w = PKW.phalanx_wish(cmd.tac, st["by_id"][p], None, [], st)
                phx.setdefault(p, []).append((w or ("none",))[0])
    logs, _sent = run_sim(sim, 45, "AI defender", probe)
    res = {}
    for p, rows in rec.items():
        win = [r for r in rows if 8.0 < r[4] <= 55.0]
        if not win:
            res[p] = None
            continue
        t0, t1 = win[0][0], win[-1][0]
        mv = sum(1 for t, uid, sig, _l in sim.applied if uid == p and t0 <= t <= t1 and sig == "move")
        turn = max(min(abs(r[3] - win[0][3]) % 360, 360 - abs(r[3] - win[0][3]) % 360) for r in win)
        res[p] = {"moves": mv, "turn": round(turn)}
    return res, phx, logs


r_on, phx_on, l_on = md("live", e_run)
ok = all(v is not None for v in r_on.values())
check("E1: WS1b section E with ARB7d live: no move line for any pike between 55 m and melee, no turn over 15 deg "
      "(one order until impact)", ok and all(v["moves"] == 0 and v["turn"] <= 15 for v in r_on.values()), r_on)
check("E2: phalanx on: every braced pike wishes phalanx 'on' (PHX1 via WS1b) on every tick of the window; no ARB7d "
      "error", len(phx_on) == 3 and all(v and all(w == "on" for w in v) for v in phx_on.values())
      and not any("ARB7d error" in x for x in l_on), phx_on)


def walker(tx, tz):
    def s(sim, e):
        e.order = ("move", tx, tz, False, None)
        return True
    return s


def stand(sim, e):
    e.order = ("halt", None)
    return True


def spear_run(mode_):
    """Two plain spears; his lancers E1.3 walk at A1.2 from 59 m in front; his general E1.1 stands 67 m to its left."""
    u = S.unit
    A = [u("A1.1", "Rom_General", 0, -300), u("A1.2", SPEAR, 0, -100), u("A1.3", SPEAR, -60, -100),
         u("A1.5", SWORD, 120, -110)]
    E = [u("E1.1", GEN, -45, -50), u("E1.3", LANCER, 25, -45)]
    sim = S.SceneSim(A + E, {"E1.1": stand, "E1.3": walker(0, -100)})
    logs, sent = md(mode_, lambda: run_sim(sim, 20, "AI defender"))
    moves = [k + 1 for k, lines in enumerate(sent) for x in lines if x.startswith("o=A1.2,") and k > 0]
    return logs, moves


ls_off, mv_off = spear_run("off")
ls_on, mv_on = spear_run("live")
check("E3 control: ARB7d off: the spear A1.2 taking the charge of E1.3 (SW1) leaves for his general (SPG1 attacks, "
      "new move lines while E1.3 closes)", any(x.startswith("SPG1: A1.2 attacks his general E1.1") for x in ls_off)
      and any(x.startswith("SW1: A1.2 takes the charge of E1.3") for x in ls_off) and len(mv_off) >= 2,
      (mv_off, [x for x in ls_off if x.startswith(("SPG1", "SW1"))]))
check("E4: ARB7d live: A1.2 keeps its one order until impact (no SPG1 job, no order line after the first tick), "
      "logged 'ARB7d: A1.2 braced against E1.3 ... SPG1 waits'",
      not any(x.startswith("SPG1: A1.2 attacks") for x in ls_on) and not mv_on
      and any(x.startswith("ARB7d: A1.2 braced against E1.3") and "SPG1 waits" in x for x in ls_on),
      (mv_on, [x for x in ls_on if x.startswith(("SPG1", "ARB7d"))]))


def scene_run(no, mode_):
    name, build, ticks = S.SCENES[no]
    sim, role = build()
    logs, sent = md(mode_, lambda: run_sim(sim, ticks, role))
    return sent, [re.sub(r"\b\d\d:\d\d:\d\d\b", "hh:mm:ss", x) for x in logs   # GOLIVE1: PT1 ask wall clock
                  if not x.startswith(("ARB7d shadow", "ARB5", "ARB0c", "CLT1"))], logs


diff, used, errs = [], 0, 0
for no in sorted(S.SCENES):
    off, sh, lv = scene_run(no, "off"), scene_run(no, "shadow"), scene_run(no, "live")
    if off[0] != sh[0] or off[1] != sh[1]:
        diff.append(no)
    used += sum(1 for x in lv[2] if x.startswith("ARB7d: "))
    errs += sum(1 for x in lv[2] + sh[2] if "ARB7d error" in x)
check("E5: scenes 1 to 6: shadow equals off (the same sent orders every tick, the same log lines apart from 'ARB7d "
      "shadow' and timing lines); live and shadow without 'ARB7d error' (%d ARB7d lines live)" % used,
      not diff and errs == 0, (diff, errs))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
