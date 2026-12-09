"""test_twai_vil5c.py - VIL5 fix 08.12. (owner game test 20261208_005524, village defence): every attacking unit
twitched (attack, run away, attack). A1.11 went on slot, "OS1 holds (no free side)", attacks E1.12, on slot inside
5 s: VIL1 picked its reserve targets anew every tick and OS1 judged them every tick by a holder's "losing" that flips.
Fix (twai_vil5.reserve_pick, twai_oneside.side_for, switch twai_vil5.VIL5_KEEP_ON): OS1's verdict is asked where VIL1
picks (no free side: the next enemy inside or the reserve point), the pick is kept. Scenes: the real village map of
test_twai_vil4h / test_twai_vil5b (roman_minor_port_b, VIL4e square), scene 1 of test_twai_os1, and the W5 proxy of
test_twai_vil4a_fix (Consentia, the AI attacks). Start: python twai_dev\\tests\\test_twai_vil5c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import importlib
import os
import subprocess
import sys

import twai_oneside as OS
import twai_paths as P
import twai_relief2 as R2
import twai_tactics as T
import twai_vil5 as V5
import twai_village as V
import twai_vilsquare as VS

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
KARTEN = P.data_path(P.game_dir(), "twai_karten")
HOP, SWORD, PIKE = "Gre_Hoplites", "Rom_Legionaries", "Gre_Bronze_Shield_Pike"
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(KARTEN) if x[0].endswith("roman_minor_port_b")][0]
VM = V.load(KARTEN, *MAP)
PZ = VM.plaza


def unit(uid, x, z, men=150, typ=None, width=None, bearing=0.0):
    gen = uid == "A1.1"
    typ = typ or ("Ita_Noble_Cav" if gen else "Rom_Hastati")
    role = DB.role_of({"type": typ})
    return {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if T.is_cav(role) else "inf", "x": float(x),
            "z": float(z), "bearing": bearing, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": gen, "gen_set": True, "width": width, "hidden": False, "under_fire": False,
            "range": None, "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, pos):
    us = [unit(k, x, z) for k, (x, z) in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (PZ[0], PZ[1]), (300.0, -170.0)
    t.plan = {"intent": "Local plan (village, VIL1): stay.", "posture": "defend", "min_reserve": 0}
    t.roles = {"A1.1": "general"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    s = V.state(t)
    s["model"] = VM
    s["vil4e_latch"] = True
    s["mode"], s["ratio"] = "hold", 0.6
    t.verdict.level = "even"
    t.verdict.update = lambda *a, **k: t.verdict.level
    t.fatigue.level = lambda uid, default=None: 0.0
    return t


ENT = {x["name"]: x for x in VS.entries(T.Tactician(DB), scene(1, {}), {}, VM)}
SLOT = {k: x["slot"] for k, x in ENT.items()}
RES = {"A1.9": (125, -160), "A1.10": (125, -175), "A1.11": (130, -168), "A1.12": (135, -158), "A1.13": (135, -180)}


def mode(g):
    n = str(g.get("name", ""))
    if g.get("task") == "attack":
        return "attack " + str(g.get("target"))
    return "hold" if "holds" in n or g.get("task") == "halt" else "slot"


def flips(seq):
    """(changes, most changes inside any 10 s window) of [(tick, mode)]."""
    ch = [seq[i][0] for i in range(1, len(seq)) if seq[i][1] != seq[i - 1][1]]
    return len(ch), max([sum(1 for c in ch if a <= c < a + 10) for a in range(seq[0][0], seq[-1][0] + 1)] or [0])


def jitter_scene(keep):
    """The 01:12 scene: E1.12 broke in and fights the East street holder A1.4, five reserves come from A1.4's side,
    the holder's losing verdict flips every 2 s (as in the game: 01:12:02 no, :04 yes, :06 no)."""
    V5.VIL5_KEEP_ON = keep
    lose = [False]
    old = R2.losing
    R2.losing = lambda tac, h, near, now: (lose[0], 0.6)
    try:
        lg = []
        t = tactician(lg)
        pos = {"A1.1": PZ, "A1.4": SLOT["East street"], "A1.5": SLOT["Northeast street"],
               "A1.8": SLOT["Northwest street"], "A1.7": SLOT["Southwest street"]}
        t.step(scene(10, dict(pos, **{"E1.50": (PZ[0] + 600, PZ[1] - 400)})))
        by_e = {x["e"]: x for x in ENT.values()}
        for uid, e in V.state(t)["vil4e"]["hold"].items():
            pos[uid] = by_e[e]["slot"]
        pos.update(RES)
        pos["E1.12"], pos["E1.50"] = (96.0, -169.0), (PZ[0] + 600, PZ[1] - 400)
        seq, first = {u: [] for u in RES}, {}
        for k in range(40):
            lose[0] = (k % 4) in (2, 3)
            t.step(scene(30 + k, pos))
            gs = {u: g for g in t.last_groups for u in g["units"]}
            for u in RES:
                seq[u].append((30 + k, mode(gs.get(u) or {})))
            if k == 0:
                first = {u: dict(gs.get(u) or {}) for u in RES}
        return seq, first, lg, t
    finally:
        R2.losing = old
        V5.VIL5_KEEP_ON = True


def errors(lg):
    return [x for x in lg if "VIL5: error" in x or "VIL1 error" in x or "OS1: error" in x or "VIL4e: error" in x]


try:
    print("--- 1. the 01:12 scene (full Tactician.step, VIL4e square, holder losing flips every 2 s, 40 s)")
    s_off, f_off, lg_off, _ = jitter_scene(False)
    s_on, f_on, lg_on, t_on = jitter_scene(True)
    w_off = {u: flips(s) for u, s in s_off.items()}
    w_on = {u: flips(s) for u, s in s_on.items()}
    check("switch off: the game's twitch is reproduced (a reserve changes attack / hold / slot more than once in 10 s)",
          max(w[1] for w in w_off.values()) > 1, w_off)
    check("fix: no reserve changes attack / hold / slot more than once in any 10 s window (at most once in 40 s)",
          max(w[1] for w in w_on.values()) <= 1 and max(w[0] for w in w_on.values()) <= 1, w_on)
    holds = [u for u, s in s_on.items() for k, m in s if m == "hold"]
    check("fix: no 'OS1 holds' stand for a VIL1 reserve (VIL1 does not send it at that enemy at all)", not holds,
          holds[:5])
    check("fix: the refusal is logged once ('is not sent at E1.12 (OS1: no free side')",
          any("is not sent at E1.12 (OS1: no free side" in x for x in lg_on),
          [x for x in lg_on if x.startswith("VIL5:")][:3])
    sent = {u: g for u, g in f_on.items() if g.get("task") == "attack"}
    check("fix: the reserves sent at the first tick carry the kept mark (OS1's apply leaves them)",
          sent and all(g.get("vil5_kept") for g in sent.values()), f_on)
    sides = [g.get("attack_from") for g in sent.values()]
    check("fix: the reserves sent take different sides (OS1's one per side, decided at the pick)",
          len(sides) == len(set(sides)) and 1 <= len(sides) <= 3, sides)
    refused = [u for u, g in f_on.items() if g.get("task") != "attack"]
    check("fix: the refused reserves wait at the reserve point (a real hold, a move group of VIL1)",
          refused and all(str(f_on[u].get("name", "")).startswith("VIL1 reserve ") for u in refused), f_on)
    check("full Tactician.step on and off: no VIL5 / VIL1 / VIL4e / OS1 error", not errors(lg_on + lg_off),
          errors(lg_on + lg_off)[:3])

    print("--- 2. reserve_pick: kept, released, next enemy, refusal memory")
    lg = []
    t = tactician(lg)
    pos = {"A1.9": (0, 0), "E1.1": (70, 0), "E1.2": (-60, 0), "E1.3": (0, 45)}
    st = scene(100, pos)
    by = st["by_id"]
    calls = []
    old_sf, old_note = OS.side_for, OS.note
    verdict = {"E1.1": (True, None), "E1.2": (False, None), "E1.3": (True, "flank")}
    OS.side_for = lambda tac, st_, u, e, how, foes: (calls.append(e["id"]) or verdict[e["id"]])
    OS.note = lambda *a, **k: None
    try:
        s = {}
        u, foes = by["A1.9"], [by[x] for x in ("E1.1", "E1.2", "E1.3")]
        e, how = V5.reserve_pick(t, st, s, u, by["E1.1"], foes, foes, None, lambda x: True, 100)
        check("a free enemy (OS1 go) is picked", e is by["E1.1"] and how is None, (e and e["id"], how))
        e, how = V5.reserve_pick(t, st, s, u, None, [], foes, None, lambda x: True, 104)
        check("kept inside VIL5_KEEP_S although VIL1 no longer proposes it (it left the inside set)",
              e is by["E1.1"], e and e["id"])
        e, how = V5.reserve_pick(t, st, s, u, None, [], foes, None, lambda x: True, 112)
        check("released after VIL5_KEEP_S when no longer a candidate and not in contact: the reserve point",
              e is None, e and e["id"])
        n0 = len(calls)
        e, how = V5.reserve_pick(t, st, s, u, by["E1.2"], foes, foes, None, lambda x: True, 113)
        check("OS1 refuses VIL1's pick (no free side): the nearest other enemy inside, with OS1's side",
              e is by["E1.3"] and how == "flank" and calls[n0:] == ["E1.2", "E1.3"], (e and e["id"], how, calls[n0:]))
        s2 = {}
        V5.reserve_pick(t, st, s2, u, by["E1.2"], [by["E1.2"]], foes, None, lambda x: True, 120)
        n1 = len(calls)
        e, how = V5.reserve_pick(t, st, s2, u, by["E1.2"], [by["E1.2"]], foes, None, lambda x: True, 125)
        check("a refused enemy is not asked again inside VIL5_KEEP_S (no hold / attack flip on a losing flicker)",
              e is None and len(calls) == n1, (e and e["id"], calls[n1:]))
        V5.reserve_pick(t, st, s2, u, by["E1.2"], [by["E1.2"]], foes, None, lambda x: True, 131)
        check("after VIL5_KEEP_S the refused enemy is judged again", len(calls) == n1 + 1, calls[n1:])
        s3 = {}
        V5.reserve_pick(t, st, s3, u, by["E1.1"], foes, foes, None, lambda x: True, 200)
        dead = dict(by["E1.1"], routing=True)
        e, how = V5.reserve_pick(t, st, s3, u, by["E1.3"], [by["E1.3"]], [dead, by["E1.3"]], None,
                                 lambda x: True, 201)
        check("a routing target ends the kept pick at once (a real change): the new pick", e is by["E1.3"],
              e and e["id"])
        s5 = {}
        V5.reserve_pick(t, st, s5, u, by["E1.1"], foes, foes, None, lambda x: True, 400)
        near = dict(by["E1.3"], x=5.0, z=0.0)
        e, how = V5.reserve_pick(t, st, s5, u, near, [by["E1.1"], near], [by["E1.1"], near], None,
                                 lambda x: True, 402)
        check("contact with another enemy ends the kept pick at once (never walk out of melee): VIL1's new pick",
              e is near, e and e["id"])
        s4 = {}
        e, how = V5.reserve_pick(t, st, s4, u, by["E1.2"], foes, foes, "rear", lambda x: False, 300)
        check("a rider: another enemy needs VIL3's rider check too (refused: the reserve point)", e is None,
              e and e["id"])
    finally:
        OS.side_for, OS.note = old_sf, old_note

    print("--- 3. side_for and OS1's apply (scene 1 of test_twai_os1: A1.3 holds E1.7, A1.6 comes from its side)")
    S1 = {"A1.3": (-9, 52), "A1.2": (0, 0), "A1.6": (40, 74), "E1.7": (-29, 49)}

    def s1(tick=100):
        st_ = scene(tick, S1)
        for x in st_["units"]:
            x["width"] = 40.0
            x["type"] = {"A1.3": HOP, "A1.2": PIKE, "A1.6": HOP, "E1.7": SWORD}[x["id"]]
        st_["by_id"]["E1.7"]["men"], st_["by_id"]["E1.7"]["bearing"] = 200, 90.0
        t_ = T.Tactician(DB, log=[].append)
        t_.phase, t_.phase_since, t_.plan = "engage", 0, {"intent": "x", "posture": "attack"}
        t_.roles = {"A1.2": "line1", "A1.3": "line1", "A1.6": "line1"}
        t_.anchor, t_.face, t_.front_ref = (0.0, 0.0), (0.0, 300.0), None
        t_.init_men = {x["id"]: x["men"] for x in st_["units"]}
        t_.notes, t_.tick = {}, st_["tick"]
        return t_, st_

    t1, st1 = s1()
    go, how = OS.side_for(t1, st1, st1["by_id"]["A1.6"], st1["by_id"]["E1.7"], None, t1.foes(st1))
    check("side_for: a holder (not losing) on its side and a free side: go from the flank or the rear",
          go and how in ("flank", "rear"), (go, how))
    q = OS._mem(t1, 100)["q"][1]
    check("side_for: the side taken counts for the next unit this tick", len(q.used.get("E1.7", [])) == 1, q.used)
    old_pick = OS._pick
    OS._pick = lambda *a, **k: None
    try:
        t1, st1 = s1()
        res = OS.side_for(t1, st1, st1["by_id"]["A1.6"], st1["by_id"]["E1.7"], None, t1.foes(st1))
        check("side_for: no free side: (False, None), VIL1 does not send it", res == (False, None), res)
        oldl = R2.losing
        R2.losing = lambda tac, h, near, now: (True, 0.9)
        try:
            t1, st1 = s1()
            res = OS.side_for(t1, st1, st1["by_id"]["A1.6"], st1["by_id"]["E1.7"], None, t1.foes(st1))
        finally:
            R2.losing = oldl
        check("side_for: the holder is losing: go as it is (the owner's exception)", res == (True, None), res)
    finally:
        OS._pick = old_pick
    g = {"name": "VIL1 reserve A1.6 on E1.7", "units": ["A1.6"], "task": "attack", "target": "E1.7"}
    check("os1_takes: a kept VIL1 reserve group is left to the pick, an unkept one still passes OS1",
          not V5.os1_takes(dict(g, vil5_kept=True)) and V5.os1_takes(g))
    t1, st1 = s1()
    gs = [copy.deepcopy(dict(g, vil5_kept=True))]
    OS.apply(t1, st1, gs, t1.foes(st1))
    check("OS1's apply leaves a kept VIL1 group as it is (one owner: the pick)",
          len(gs) == 1 and gs[0].get("task") == "attack" and gs[0].get("attack_from") is None, gs)

    print("--- 4. W5 proxy (test_twai_vil4a_fix, Consentia, the AI attacks; VIL3 on): the fix is neutral there")
    code = ("import sys, os; sys.path.insert(0, os.getcwd()); g = {'__name__': 'w5', '__file__': 'test_twai_vil4a_fix.py'}"
            "\nexec(open('test_twai_vil4a_fix.py', encoding='utf-8').read().split('V.VIL4G_ON = False')[0], g)"
            "\nimport twai_vil5 as V5; V = g['V']; V.VIL4G_ON = False; V5.VIL5_KEEP_ON = sys.argv[1] == '1'"
            "\nsim = g['run'](True)[4]\nl = lambda side: sum(sim.start[k] - u['men'] for k, u in sim.u.items() "
            "if u['side'] == side)\nprint('W5', l('A'), l('E'))")
    here = os.path.dirname(os.path.abspath(__file__))
    w5 = {}
    for k in ("1", "0"):
        r = subprocess.run([sys.executable, "-c", code, k], cwd=here, capture_output=True, text=True)
        w5[k] = next((tuple(int(x) for x in ln.split()[1:]) for ln in r.stdout.splitlines() if ln.startswith("W5 ")),
                     None)
    print("      W5 own / his lost, VIL3 on: fix on %s, fix off %s" % (w5["1"], w5["0"]))
    check("W5: the fix does not change the attack proxy (no VIL1 reserve there; own lost not higher, his not lower)",
          w5["1"] and w5["0"] and w5["1"][0] <= w5["0"][0] and w5["1"][1] >= w5["0"][1], w5)
    check("switch defaults: VIL5_KEEP_ON on, VIL5_KEEP_S 10 s",
          importlib.reload(V5).VIL5_KEEP_ON is True and V5.VIL5_KEEP_S == 10)
except Exception as ex:  # noqa
    import traceback
    traceback.print_exc()
    fails.append("exception %s" % ex)

print("RESULT vil5c: %s (%d errors)" % ("OK" if not fails else "FAIL", len(fails)))
raise SystemExit(len(fails))
