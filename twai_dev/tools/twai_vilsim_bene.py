"""twai_vilsim_bene.py - MEASURE the AI attack in the village of the owner's game test 20261209_103058 (Beneventum,
village map roman_minor_city_c minor_c, the AI rom_epirus attacks, the player's Rome defends) with the real Commander
over the scene simulator (tests\\twai_scene.SceneSim + run loop of test_twai_kf1_replay.run_sim).

One command (from any folder):
  python twai_dev\\tools\\twai_vilsim_bene.py [--ticks 600] [--out <folder>] [--runs new,old,mass]
Runs (each in its own process, PYTHONHASHSEED=0, 600 s):
  new   all switches as they are (defaults)
  old   the fixes of 09.12. off: twai_village VIL4D_UNITS_ON, VIL4A_COL_ON, VIL4G_TEAM_ON, VIL1_EARLY_ON, VIL4D_KNOT_ON;
        twai_vil5 VIL5_WAY_ALL_ON; twai_vilpush NRP1_VIL_ON; SCV1_GEN_ON (twai_siegecav), CA_SET_ON (twai_cavapproach),
        FX1_SET_ON (twai_advhint), SP2_SET_ON (twai_cavspear), EL2_SET_ON (twai_elshock)
  mass  defaults, but the AI has 6 more melee units (16 units, more melee units than the garrison)
Prints a table per run and writes into the session folder twai_dev\\sessions\\20261209_103058 (or --out):
  sim_<run>.json (all measures), sim_<run>_tracks.csv (t,uid,x,z), sim_<run>_log.txt (Commander log),
  sim_tracks_<run>.png (twai_hintmap.py --tracks; sim_tracks_new.png / sim_tracks_old.png / sim_tracks_mass.png).
Scene: AI start positions and men from the session's twai_heights_log.txt / twai_trace_log.txt at tick 49, the defender
positions from the heights log. The unit TYPES of the AI are chosen from the variant data to fit the logged men and
roles (the log names only A1.1 Gre_Royal_Cav and A1.9 MERC_Syri_Mercenary_Elephants_Start); the defender types are
plausible DeI Roman garrison units (the logs hold none). Men are the logged ones (75 % of the 100 % unit size).
Limits of the scene (houses, walls, terrain, game AI of the garrison) are listed in the report text, see LIMITS."""
import argparse
import json
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
TESTS = os.path.join(ROOT, "twai_dev", "tests")
SESSION = os.path.join(ROOT, "twai_dev", "sessions", "20261209_103058")

# (id, type, x, z, men) tick 49 of the session (twai_heights_log.txt, men from twai_trace_log.txt)
AI = [
    ("A1.1", "Gre_Royal_Cav", 404.5, 115.2, 75),
    ("A1.2", "Gre_Bronze_Shield_Pike", 429.8, 16.9, 192),
    ("A1.3", "Gre_Hoplites_Epirus", 424.6, 34.9, 150),
    ("A1.4", "Gre_Colchis_Scout_Cav", 446.9, -43.1, 90),
    ("A1.5", "Gre_Aspis_Companion_Cav", 451.7, -71.3, 75),
    ("A1.6", "Gre_Hoplites_Epirus", 420.0, 53.0, 150),
    ("A1.7", "Gre_Epirus_Tribal_Spears", 413.5, 84.6, 225),
    ("A1.8", "Gre_Epirus_Levies", 437.0, -13.0, 225),
    ("A1.9", "MERC_Syri_Mercenary_Elephants_Start", 401.1, -22.1, 27),
    ("A1.10", "Gre_Helot_Javelinmen", 418.9, -17.5, 132),
]
AI_MASS = [   # run mass: six more melee units behind the line
    ("A1.11", "Gre_Epirus_Infantry", 460.0, 10.0, 150),
    ("A1.12", "Gre_Epirus_Infantry", 462.0, 30.0, 150),
    ("A1.13", "Gre_Epirus_Infantry", 458.0, 50.0, 150),
    ("A1.14", "Gre_Epirus_Levies", 475.0, 0.0, 225),
    ("A1.15", "Gre_Epirus_Levies", 477.0, 25.0, 225),
    ("A1.16", "Gre_Epirus_Levies", 473.0, 55.0, 225),
]
DEF = [   # plausible DeI Roman garrison, 11 units, 1593 men (the log: 1596)
    ("E1.1", "GAR_Ita_Town_Guard", -134.4, -176.1, 150),
    ("E1.2", "GAR_Ita_Town_Guard", -55.1, -186.1, 150),
    ("E1.3", "Rom_Vigiles", -52.9, -195.1, 150),
    ("E1.4", "GAR_Ita_Garrisoned_Swordsmen", -53.5, -178.5, 150),
    ("E1.5", "GAR_Ita_Armed_Citizens", -110.6, -132.5, 150),
    ("E1.6", "GAR_Ita_Armed_Citizens", -110.3, -151.2, 150),
    ("E1.7", "Rom_Plebs", -109.2, -169.1, 150),
    ("E1.8", "GAR_Ita_Armed_Citizens", -108.1, -187.3, 150),
    ("E1.9", "GAR_Ita_Citizen_Javelinmen", -87.6, -189.6, 131),
    ("E1.10", "GAR_Ita_Citizen_Javelinmen", -86.8, -200.6, 131),
    ("E1.11", "GAR_Gre_Local_Archers_Roman", -88.8, -178.6, 131),
]
# VIL4d fix 14.12. (owner test 20261214_005304): the player holds the NORTH gap with spears and the EAST gap only with missile
# units. TWAI_VILSIM_DEF=gaps moves the garrison so (positions guessed from the gap points of the model, types as DEF).
DEF_GAPS = {"E1.1": (-50.0, 0.0), "E1.2": (-30.0, -10.0), "E1.3": (-70.0, 10.0), "E1.4": (-45.0, -25.0),
            "E1.9": (160.0, -140.0), "E1.10": (175.0, -150.0), "E1.11": (150.0, -125.0)}
OLD = [("twai_village", "VIL4D_UNITS_ON"), ("twai_village", "VIL4A_COL_ON"), ("twai_village", "VIL4G_TEAM_ON"),
       ("twai_village", "VIL1_EARLY_ON"), ("twai_village", "VIL4D_KNOT_ON"), ("twai_vil5", "VIL5_WAY_ALL_ON"),
       ("twai_vilpush", "NRP1_VIL_ON"), ("twai_siegecav", "SCV1_GEN_ON"), ("twai_cavapproach", "CA_SET_ON"),
       ("twai_advhint", "FX1_SET_ON"), ("twai_cavspear", "SP2_SET_ON"), ("twai_elshock", "EL2_SET_ON")]
HIDE_GARRISON = os.environ.get("TWAI_VILSIM_FOG", "1") == "1"   # the garrison is seen only within SPOT_M (150 m) like in the log ("vs 0" at the start)
MELEE_M = 15.0        # in melee: a live enemy this close
FIRST_FIGHT_M = 20.0  # first fight: an enemy this close
REV_DEG, REV_STEP_S, REV_MIN_M = 120.0, 4, 4.0
STACK_M, STACK_S = 10.0, 5
IDLE_S, IDLE_V = 60, 0.25
ORDER_SHIFT_M = 20.0

LIMITS = ("LIMITS of the scene: no houses (units walk straight lines between the waypoints of the orders, they never "
          "stop at a house), no terrain or cliffs, no collision between own units (only the stack measure sees it), "
          "no formation, no morale from flanking, melee and fire are the sim's flat formulas, the garrison is the "
          "sim's 'hold' script (stands, hits what comes within 40 m, no sally, no retreat), the garrison is fully "
          "visible to the AI (no fog), the unit types are fitted to the log, the Commander runs level easy (no Claude).")


# ---------------------------------------------------------------- one run (own process)

def run_one(name, ticks, out):
    sys.path.insert(0, TESTS)
    import _twaipath  # noqa: F401,E402
    import twai_scene as S  # noqa: E402
    import twai_exec as X  # noqa: E402
    import twai_general2 as G2  # noqa: E402
    import twai_genfind as GF  # noqa: E402
    import twai_village as V  # noqa: E402
    import importlib
    for mod, sw in (OLD if name == "old" else []):
        setattr(importlib.import_module(mod), sw, False)
    for item in [x for x in os.environ.get("TWAI_VILSIM_OFF", "").split(",") if "." in x]:   # extra A/B: mod.SWITCH,...
        setattr(importlib.import_module(item.split(".")[0]), item.split(".")[1], False)
    ai = AI + (AI_MASS if name == "mass" else [])
    units = []
    gaps_def = os.environ.get("TWAI_VILSIM_DEF") == "gaps"
    for uid, typ, x, z, men in ai + DEF:
        if gaps_def and uid in DEF_GAPS:
            x, z = DEF_GAPS[uid]
        u = S.unit(uid, typ, x, z, men=men)
        u.bearing = 270.0 if uid.startswith("A") else 90.0
        u.hidden = uid.startswith("E") and HIDE_GARRISON
        units.append(u)
    sim = S.SceneSim(units, {u.id: S.hold(40.0) for u in units if u.id.startswith("E")})
    sim.tick = 48
    pb = open(os.path.join(SESSION, "twai_prebattle.txt"), encoding="utf-8").read()
    if name == "mass":
        pb = pb.replace("attacker.units=10", "attacker.units=%d" % len(ai))
    with open(os.path.join(S.GAME_DIR, "twai_prebattle.txt"), "w", encoding="utf-8") as f:
        f.write(pb)
    logs = []
    log = lambda m: logs.append("[t=%d] %s" % (sim.tick, m))   # noqa: E731  (the tick of every log line)
    GF.new_battle(S.DB, log, None)
    cmd = G2.Commander(G2.NoBackend(), S.DB, S.GAME_DIR, log, G2.NullDiag())
    cmd.level = "easy"
    tac = cmd.tac
    # the sure VIL1 pick of the game test (roman_minor_city_c): done here by hand like test_twai_vil4a_fix, because the
    # game picked it in the deployment phase (other positions) and remembered it for the region, the sim has neither
    import twai_paths as P
    karten = P.data_path(P.game_dir(), "twai_karten")
    cand = [(t, z) for t, z in V.minor_maps(karten) if t.split("/")[-1] == "roman_minor_city_c"]
    dpos = [(u.x, u.z) for u in units if u.side == "E"]
    apos = [(u.x, u.z) for u in units if u.side == "A"]
    ld = V.choose([V.load(karten, *cand[0])], dpos, apos, None, None, V.defender_block(tac, dpos))
    V.state(tac)["load"] = ld
    rec = {"pos": {}, "men": {}, "grp": {}, "ord": {}, "rout": {}}   # per tick
    seq = 1000
    for i in range(ticks):
        sim.step()
        st = X.parse_state(sim.state_text())
        lines = cmd.tick(st) or []
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
        t = sim.tick
        rec["pos"][t] = {u.id: (round(u.x, 1), round(u.z, 1)) for u in sim.units.values() if u.men > 0 and not u.gone}
        rec["men"][t] = {u.id: u.men for u in sim.units.values()}
        rec["rout"][t] = [u.id for u in sim.units.values() if u.routing or u.order and u.order[0] == "withdraw"]
        rec["grp"][t] = {x: g.get("name", "") for g in (getattr(tac, "last_groups", None) or [])
                         for x in g.get("units") or []}
        multi = {}
        for g in (getattr(tac, "last_groups", None) or []):
            for x in g.get("units") or []:
                multi.setdefault(x, []).append((g.get("name", ""), g.get("task"), g.get("to")))
        rec.setdefault("gd", {})[t] = {x: {k: v for k, v in g.items() if k in ("name", "task", "to", "why", "target", "waypoints", "units")
                                           and k != "units"} for g in (getattr(tac, "last_groups", None) or [])
                                       for x in g.get("units") or [] if x.startswith("A")}
        rec.setdefault("multi", {})[t] = {x: v for x, v in multi.items() if len(v) > 1}   # a unit in two groups
        rec["ord"][t] = {u.id: (u.order[0], u.order[1], u.order[2]) if u.order and u.order[0] == "move" else
                         ((u.order[0], u.order[1] if len(u.order) > 1 else None, None) if u.order else None)
                         for u in sim.units.values() if u.side == "A"}
    m = V.state(tac).get("model")
    model = None
    if m is not None:
        model = {"tile": m.tile, "gaps": [{"name": g["name"], "pt": list(g["pt"]), "inner": list(g["inner"])}
                                          for g in m.gaps],
                 "plaza": list(m.plaza), "nodes": {str(k): list(v["c"]) for k, v in (m.nodes or {}).items()},
                 }
    roles = {u: S.role_of(sim.units[u].type, sim.units[u].kind) for u in sim.units}
    json.dump({"name": name, "rec": rec, "logs": logs, "model": model, "roles": roles,
               "types": {u.id: u.type for u in units}, "start": {u.id: u.start for u in units},
               "end": {u.id: u.men for u in units}, "applied": [(a, b, c, d) for a, b, c, d in sim.applied],
               "unknown": sim.unknown[:20]}, open(out, "w"))


# ---------------------------------------------------------------- measures (main process)

def d2(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def heading(a, b):
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360


def angdiff(a, b):
    d = abs(a - b) % 360
    return min(d, 360 - d)


def load_model_objects():
    sys.path.insert(0, TESTS)
    import _twaipath  # noqa: F401
    import twai_scene  # noqa: F401  (temp game folder)
    import twai_village as V
    import twai_streets as SN
    import twai_paths as P
    karten = P.data_path(P.game_dir(), "twai_karten")
    cand = [(t, z) for t, z in V.minor_maps(karten) if t.split("/")[-1] == "roman_minor_city_c"]
    return V.load(karten, *cand[0]), SN


def street_ref(m, SN, p0, p1):
    """Shortest street-net way (m) from p0 to p1: straight when p1 lies outside the ring, else p0 -> the best gap
    (straight) -> net path from the node nearest the gap's inner point to the node nearest p1 -> p1."""
    if m.is_inside(p1[0], p1[1]) is not True:
        return d2(p0, p1), "straight"
    nodes = {k: v["c"] for k, v in m.nodes.items()}
    near = lambda p: min(nodes, key=lambda k: d2(nodes[k], p))   # noqa: E731
    n1 = near(p1)
    best = None
    for g in m.gaps:
        n0 = near(g["inner"])
        r = SN.path(m, {n0: 0.0}, n1)
        if r is None:
            continue
        tot = d2(p0, g["pt"]) + d2(g["pt"], g["inner"]) + d2(g["inner"], nodes[n0]) + r[0] + d2(nodes[n1], p1)
        if best is None or tot < best:
            best = tot
    return (best, "net") if best is not None else (d2(p0, p1), "straight")


def measure(res, m, SN, ticks_from=49):
    rec = res["rec"]
    T = sorted(int(t) for t in rec["pos"])
    rout = {t: set(rec["rout"][str(t)]) for t in T}
    pos = {t: {u: p for u, p in rec["pos"][str(t)].items() if u not in rout[t]} for t in T}   # a routing unit is gone
    men = {t: rec["men"][str(t)] for t in T}
    grp = {t: rec["grp"][str(t)] for t in T}
    ordr = {t: rec["ord"][str(t)] for t in T}
    ai = [u for u in res["types"] if u.startswith("A")]
    foes = [u for u in res["types"] if u.startswith("E")]

    def in_melee(u, t):
        p = pos[t].get(u)
        return p is not None and any(e in pos[t] and men[t].get(e, 0) > 0 and d2(p, pos[t][e]) <= MELEE_M for e in foes)

    out = {}
    for u in ai:
        tr = [(t, pos[t][u]) for t in T if u in pos[t] and men[t].get(u, 0) > 0]
        r = {"type": res["types"][u], "start_men": res["start"][u], "end_men": res["end"][u]}
        if len(tr) < 2:
            out[u] = r
            continue
        ft = next((t for t, p in tr if any(e in pos[t] and men[t].get(e, 0) > 0 and d2(p, pos[t][e]) <= FIRST_FIGHT_M
                                         for e in foes)), None)
        r["first_fight_t"] = ft
        walk, upto = 0.0, ft if ft is not None else tr[-1][0]
        for (t0, p0), (t1, p1) in zip(tr, tr[1:]):
            if t1 <= upto:
                walk += d2(p0, p1)
        r["walked_m"] = round(walk)
        if ft is not None:
            pf = pos[ft][u]
            ref, kind = street_ref(m, SN, tr[0][1], pf)
            r["fight_pos"] = pf
            r["ref_m"], r["ref_kind"] = round(ref), kind
            r["ratio"] = round(walk / max(ref, 1.0), 2)
        # reversals: heading change > 120 deg between consecutive REV_STEP_S samples, not in melee
        revs, last_h, prev = [], None, tr[0]
        for t, p in tr[::REV_STEP_S]:
            if d2(prev[1], p) >= REV_MIN_M:
                h = heading(prev[1], p)
                if last_h is not None and angdiff(h, last_h) > REV_DEG and not in_melee(u, t):
                    revs.append(t)
                last_h, prev = h, (t, p)
        r["reversals"], r["reversal_t"] = len(revs), revs[:8]
        # orders: sequence of (verb, target); change = verb change or point shift > 20 m or other attack target
        seqs, last = [], None
        for t in T:
            o = ordr[t].get(u)
            if o is None:
                continue
            if o[0] == "move" and isinstance(o[1], (int, float)):
                cur = ("move", (o[1], o[2]))
            else:
                cur = (o[0], o[1])
            if last is None or cur[0] != last[0] or (cur[0] == "move" and d2(cur[1], last[1]) > ORDER_SHIFT_M) or (
                    cur[0] == "attack" and cur[1] != last[1]):
                seqs.append((t, cur))
            last = cur
        pts, flips = [], 0
        for t, c in seqs:
            if c[0] == "move" and not any(d2(c[1], q) <= ORDER_SHIFT_M for q in pts):
                pts.append(c[1])
        mv = [(t, c) for t, c in seqs if c[0] == "move"]
        for a, b, c in zip(mv, mv[1:], mv[2:]):   # A-B-A within 30 s: returns to the point two changes ago
            if c[0] - a[0] <= 30 and d2(a[1][1], c[1][1]) <= ORDER_SHIFT_M and d2(a[1][1], b[1][1]) > ORDER_SHIFT_M:
                flips += 1
        r["targets"], r["order_changes"], r["flips"] = len(pts), max(0, len(seqs) - 1), flips
        # idle > IDLE_S not in melee (speed < IDLE_V m/s), not routing
        idle, run0 = [], None
        for (t0, p0), (t1, p1) in zip(tr, tr[1:]):
            v = d2(p0, p1) / max(1, t1 - t0)
            if v < IDLE_V and not in_melee(u, t1):
                run0 = t0 if run0 is None else run0
            else:
                if run0 is not None and t0 - run0 >= IDLE_S:
                    idle.append((run0, t0, [round(p0[0]), round(p0[1])]))
                run0 = None
        if run0 is not None and tr[-1][0] - run0 >= IDLE_S:
            idle.append((run0, tr[-1][0], [round(tr[-1][1][0]), round(tr[-1][1][1])]))
        r["idle"] = idle
        r["names"] = _runs([grp[t].get(u, "") for t in T], T)
        out[u] = r
    # stack events: two own units within STACK_M for > STACK_S s, neither in melee
    ev, runs = [], {}
    for t in T:
        for i, a in enumerate(ai):
            for b in ai[i + 1:]:
                if a in pos[t] and b in pos[t] and d2(pos[t][a], pos[t][b]) <= STACK_M and not in_melee(a, t) \
                        and not in_melee(b, t):
                    runs.setdefault((a, b), []).append(t)
    for (a, b), ts in runs.items():
        s0, prev = ts[0], ts[0]
        for t in ts[1:] + [None]:
            if t is None or t != prev + 1:
                if prev - s0 + 1 > STACK_S:
                    ev.append((a, b, s0, prev, [round(v) for v in pos[s0][a]]))
                if t is not None:
                    s0 = t
            prev = t if t is not None else prev
    for u in ai:
        out[u]["stack_events"] = sum(1 for a, b, *_ in ev if u in (a, b))
        out[u]["arb0b"] = sum(1 for ln in res["logs"] if "ARB0b: %s sent" % u in ln)
    return out, ev


def _runs(names, T):
    """[(first tick, name)] where the group name changes (the VIL1 group a unit is in)."""
    res, last = [], None
    for t, n in zip(T, names):
        if n != last:
            res.append((t, n))
            last = n
    return res


def tracks_csv(res, path, step=2):
    rec = res["rec"]
    with open(path, "w", encoding="utf-8") as f:
        f.write("t,uid,x,z\n")
        for t in sorted(int(k) for k in rec["pos"]):
            if t % step:
                continue
            for u, p in rec["pos"][str(t)].items():
                if u.startswith("A") and u not in rec["rout"][str(t)]:
                    f.write("%d,%s,%.1f,%.1f\n" % (t, u, p[0], p[1]))


def grep_logs(res, words, limit=40):
    return [ln for ln in res["logs"] if any(w in ln for w in words)][:limit]


def attack_facts(res, m, meas):
    """Mode (VIL4d line), gaps of the through groups, arrival spread, row spacing."""
    mode = grep_logs(res, ["VIL1: village attack", "VIL4d", "VIL4D"], 6)
    rec = res["rec"]
    T = sorted(int(t) for t in rec["pos"])
    gp = {g["name"]: g["pt"] for g in res["model"]["gaps"]} if res.get("model") else {}
    arr, gapof = {}, {}
    for t in T:
        for u, n in rec["grp"][str(t)].items():
            if not u.startswith("A") or "VIL1" not in n:
                continue
            for gname in gp:
                if gname in n:
                    gapof.setdefault(u, {}).setdefault(gname, t)
    for u, gs in gapof.items():
        gname = min(gs, key=gs.get)   # first gap the unit was grouped to
        for t in T:
            p = rec["pos"][str(t)].get(u)
            if p and t >= gs[gname] and d2(p, gp[gname]) <= 40.0:
                arr.setdefault(gname, {})[u] = t
                break
    rows = {}
    for gname, us in arr.items():
        t_last = max(us.values())
        ps = sorted((rec["pos"][str(t_last)][u] for u in us if u in rec["pos"][str(t_last)]))
        rows[gname] = {"units": us, "spread_s": max(us.values()) - min(us.values()),
                       "gap_to_gap_m": [round(d2(a, b)) for a, b in zip(ps, ps[1:])]}
    return mode, rows


def rider_facts(res, meas):
    """Riders and elephants: first positions, groups, first contact and what they hit, holds from VIL5 / SCV1."""
    rec = res["rec"]
    T = sorted(int(t) for t in rec["pos"])
    out = {}
    for u, ty in res["types"].items():
        if not u.startswith("A") or res["roles"].get(u) not in ("general", "shock_cav", "missile_cav", "elephant", "cav"):
            if not any(k in ty for k in ("Cav", "Elephant")):
                continue
        ft = meas[u].get("first_fight_t")
        hit = None
        if ft is not None:
            p = rec["pos"][str(ft)][u]
            near = sorted(((d2(p, q), e) for e, q in rec["pos"][str(ft)].items() if e.startswith("E")))
            if near:
                hit = (near[0][1], res["types"][near[0][1]], res["roles"].get(near[0][1]), round(near[0][0]))
        names = meas[u].get("names", [])
        out[u] = {"type": ty, "first_fight_t": ft, "first_hit": hit, "end_men": res["end"][u],
                  "start_men": res["start"][u], "groups": names[:14],
                  "owner_changes": len(names) - 1,
                  "wait_pos": [rec["pos"][str(t)][u] for t in (100, 200, 300) if str(t) in rec["pos"] and
                               u in rec["pos"][str(t)]]}
    return out


def losses(res):
    ai = sum(res["start"][u] - res["end"][u] for u in res["types"] if u.startswith("A"))
    he = sum(res["start"][u] - res["end"][u] for u in res["types"] if u.startswith("E"))
    return ai, he


def report(res, m, SN, outdir):
    name = res["name"]
    meas, stack = measure(res, m, SN)
    mode, rows = attack_facts(res, m, meas)
    rid = rider_facts(res, meas)
    la, lh = losses(res)
    L = ["", "=" * 100, "RUN %s: own lost %d of %d, his lost %d of %d (600 s)" % (
        name, la, sum(res["start"][u] for u in res["types"] if u.startswith("A")), lh,
        sum(res["start"][u] for u in res["types"] if u.startswith("E"))),
         "%-6s %-26s %5s %6s %6s %5s %4s %4s %4s %4s %5s %s" % (
             "unit", "type", "men", "walk", "ref", "ratio", "rev", "tgt", "chg", "flip", "stack", "idle>60s")
         + " arb0b"]
    for u, r in meas.items():
        L.append("%-6s %-26s %5s %6s %6s %5s %4s %4s %4s %4s %5s %s | %s" % (
            u, r["type"][:26], "%d>%d" % (r["start_men"], r["end_men"]), r.get("walked_m", "-"), r.get("ref_m", "-"),
            r.get("ratio", "-"), r.get("reversals", "-"), r.get("targets", "-"), r.get("order_changes", "-"),
            r.get("flips", "-"), r.get("stack_events", "-"),
            ";".join("%d-%d@%s,%s" % (i[0], i[1], i[2][0], i[2][1]) for i in r.get("idle", [])) or "-", r.get("arb0b", "-")))
    ms = list(meas.values())
    L.append("TOTAL: path ratio over %d units with a fight: mean %.2f, detours (>1.5) %d; reversals %d; order changes %d; flips (A-B-A in 30 s) %d; "
             "ARB0b churn lines %d; stack events %d (%d pairs); idle>60 s intervals %d" % (
                 sum(1 for r in ms if "ratio" in r), sum(r["ratio"] for r in ms if "ratio" in r) / max(1, sum(1 for r in ms if "ratio" in r)),
                 sum(1 for r in ms if r.get("ratio", 0) > 1.5), sum(r.get("reversals", 0) for r in ms),
                 sum(r.get("order_changes", 0) for r in ms), sum(r.get("flips", 0) for r in ms),
                 sum(r.get("arb0b", 0) for r in ms), sum(r.get("stack_events", 0) for r in ms) // 2, len(stack),
                 sum(len(r.get("idle", [])) for r in ms)))
    L.append("first fight tick: " + ", ".join("%s %s" % (u, r.get("first_fight_t")) for u, r in meas.items()))
    L.append("mode / attack lines: " + " | ".join(x[:170] for x in mode))
    for g, v in rows.items():
        L.append("gap %s: arrivals %s spread %d s, spacing %s m" % (g, v["units"], v["spread_s"], v["gap_to_gap_m"]))
    L.append("ARB0 summaries: " + " | ".join(x[:110] for x in grep_logs(res, ["ARB0 summary", "ARB0b summary"], 3)))
    L.append("stack events (pair, from, to, at): %s" % (stack[:12],))
    for u, r in rid.items():
        L.append("rider %s %s first fight %s hit %s men %s>%s groups %s" % (
            u, r["type"][:24], r["first_fight_t"], r["first_hit"], r["start_men"], r["end_men"], r["groups"][:6]))
    json.dump({"name": name, "losses": {"own": la, "his": lh}, "units": meas, "stack": stack, "gaps": rows,
               "riders": rid, "mode": mode}, open(os.path.join(outdir, "sim_%s.json" % name), "w"), default=str)
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ticks", type=int, default=600)
    ap.add_argument("--out", default=SESSION)
    ap.add_argument("--runs", default="new,old,mass")
    ap.add_argument("--one")      # internal: run one scene in this process
    ap.add_argument("--raw")      # internal: its raw json
    a = ap.parse_args()
    if a.one:
        return run_one(a.one, a.ticks, a.raw)
    os.makedirs(a.out, exist_ok=True)
    env = dict(os.environ, PYTHONHASHSEED="0")
    m, SN = load_model_objects()
    for name in a.runs.split(","):
        raw = os.path.join(a.out, "sim_%s_raw.json" % name)
        subprocess.run([sys.executable, os.path.abspath(__file__), "--one", name, "--ticks", str(a.ticks), "--raw", raw],
                       env=env, check=True)
        res = json.load(open(raw))
        print(report(res, m, SN, a.out))
        open(os.path.join(a.out, "sim_%s_log.txt" % name), "w", encoding="utf-8").write("\n".join(res["logs"]))
        csv = os.path.join(a.out, "sim_%s_tracks.csv" % name)
        tracks_csv(res, csv)
        subprocess.run([sys.executable, os.path.join(HERE, "twai_hintmap.py"), a.out, "roman_minor_city_c", "--tracks", csv,
                        "--out", os.path.join(a.out, "sim_tracks_%s.png" % name), "--title",
                        "Beneventum village sim, run %s (600 s): tracks of the AI units, dot start, square end, tick/min"
                        % name], check=True)
    print("\n" + LIMITS)


if __name__ == "__main__":
    main()
