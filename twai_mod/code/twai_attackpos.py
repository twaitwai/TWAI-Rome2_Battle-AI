"""twai_attackpos.py - TERR2b (owner rule 28.11.): the attacker's choice of hill or flat way.

Owner rule: an attacker first takes the best position if it gets there before the player, waits there a short time
and then advances normally; if the player would be there first (or no position is better than the current approach),
it attacks on the flattest way. Unknown heights count as flat. The power ratio decides as always: this rule only
changes WHERE the army goes, never whether it attacks (PS1 posture), and a strong army never waits longer than
TERR2B_WAIT_S.

When: plain field battle (twai_localplan.plain_field), TWAI is the battle attacker (tac.battle ai "attacker", as
SEEK1), the plan posture is attack, no contact yet (no own unit within TERR2B_REACH_M of a known enemy, phase not
engage or pursuit). Enemy positions only as TWAI knows them (VIS1 rule, twai_position.enemy: visible units and hidden
shooters, else VIS1 ghosts). No enemy known: no choice yet; the advance asks again at each step until he is seen.
Heights: TERR1's source (twai_position.source: tac.tr1 with the TERR2a game map or Claude's map when they fit the live
heights, else the live unit heights).

Choice (once per battle, at the first attack plan or at the first advance step with a known enemy):
  1. Best position: TERR1's score (twai_position.score, not duplicated) on a TERR2B_COARSE_M grid (then TERR1_STEP_M
     round the TERR2B_REFINE best) within TERR2B_SIDE_M sideways of the straight line from the army centre to his
     centre, from the army up to TERR1_FOE_M short of him.
     Rejected like TERR1: line height unknown, steep ground under the line centre, forest or impassable ground under
     the line (only with a map), a known enemy within TERR1_FOE_M. It must score TERR1_BETTER above the current anchor.
  2. Take: lead = his time to come within TERR1_ENGAGE_M of it (his walk speed) minus the walk of the slowest line 1
     unit (both from TERR1's score). lead >= TERR2B_LEAD_S: the default plan anchor goes onto it, facing his centre.
     TERR2c (owner 29.11., part switch TERR2C_RUN): the lead counts march time only (no forming time) against HIS
     RUN (json speed_run of each known enemy, his first one counts): walk lead = his run time minus our walk time,
     at least TERR2B_LEAD_S: the army walks there. Else run lead = his run time minus the run of the slowest line 1
     unit: at least TERR2B_LEAD_S and no line unit tired (twai_fatigue.WALK_ABOVE_LEVEL, the RN1/B1b guard): the
     army runs to the hill ("TERR2b: runs to the hill (walk lead x s, run lead y s)"; run_groups, after RN1, sets
     "run" on the move groups of untired units until the arrival, then they walk again). Else the player is first.
     The form phase lasts until the line is formed there (or walk + TERR1_FORM_S), then the line waits at most
     TERR2B_WAIT_S (less when an enemy comes within TERR2B_REACH_M of the line or a known enemy reaches the spot),
     then the normal advance goes on (straight, as today).
  3. Flat way: (player first, or no better position) a route from the anchor to his centre that avoids STEEP ground
     only (TR1 classification: twai_mapfiles.STEEP_SLOPE through bt.steep; unknown heights = flat), on a TERR2B_CELL_M
     grid, at most TERR2B_DETOUR times the straight way; the last TERR2B_STOP_M before him do not count (the advance
     stops there anyway). The straight way crosses no steep ground, or no way within the cap: straight. The advance
     steps of Tactician.update_phase aim at the waypoints one after the other (the aim point lies TERR2B_STOP_M behind
     the waypoint, so the step logic of the tactician reaches it); a waypoint is passed within TERR2B_PASS_M, dropped
     when it lies farther from his current centre than the anchor does (he moved) or when the step would stall.
Claude (levels 2 and 3): only the default plan is changed; a plan with Claude's own anchor overrides it (the hooks
act only while the plan in force is the default plan or keeps the TERR2b anchor). The start briefing gets one line.
Height bonus: always the kv rules of the top loaded mod (twai_terrainmap.effects, twai_groundfx.melee_height and
missile_height; DeI: melee 10 % at 25 m, missiles 10 % at 20 m); it is shown in the log and the briefing, the
scoring weights stay TERR1's.
Hooks (twai_tactics.py): Tactician.default_plan after TERR1 (plan_anchor), Tactician.update_phase before the form ->
advance switch (hold) and in the advance step (step_to), the START PLAN DATA after TERRAIN ADVICE (brief_lines),
Tactician.step after RN1 (run_groups, TERR2c).
Logs "TERR2b: takes hill at ...", "TERR2b: player first, flat way ...", "TERR2b: no better position, flat way ...",
"TERR2b: straight (...)" and the runtime lines (on the hill, advance, waypoint, flat way done). Never raises
("TERR2b error: ..."). No import of twai_tactics.
"""
import heapq
import math

import twai_faceguard as FG
import twai_groundfx as GFX
import twai_mapfiles as M
import twai_position as TP
import twai_terrainmap as TM
import twai_terraintac as TT

TERR2B_ON = True           # TERR2b (owner 28.11.): attacker takes the best hill when first, else the flat way
TERR2B_SIDE_M = 400.0      # candidates at most this far sideways of the straight line to him (owner brief)
TERR2B_LEAD_S = 10.0       # take the hill only when the slowest line unit is there this much before him (owner brief)
TERR2B_WAIT_S = 60.0       # wait on the hill at most this long, then advance (owner brief)
TERR2B_DETOUR = 1.3        # flat way at most this many times the straight way (owner brief)
TERR2B_COARSE_M = 60.0     # candidate grid first (chosen: two TERR1 steps; keeps the choice near 0.3 s) ...
TERR2B_REFINE = 3          # ... then TERR1_STEP_M around this many best candidates
TERR2B_CELL_M = 50.0       # route grid (research plan)
TERR2B_SAMPLE_M = 25.0     # steep check along a route segment every this many metres (chosen: half a cell)
TERR2B_STOP_M = 130.0      # advance stop in front of him (twai_tactics.ADVANCE_STOP): no route check there
TERR2B_PASS_M = 45.0       # a waypoint is passed when the anchor comes this close (one ADVANCE_STEP of 40 m plus 5)
TERR2C_RUN = True          # TERR2c part switch (owner 29.11.): leads against his run, run to the hill when walking is late
TERR2C_RUN_K = 2.0         # guessed: run = this x walk when the unit json has no speed_run (DeI foot 1.25/2.5, 1.5/2.8)
TERR2B_REACH_M = 150.0     # contact: an enemy this close to the line (twai_tactics ENGAGE_DIST + 60: advance engage)


def _err(tac, e):
    if not tac.__dict__.get("_terr2b_err"):
        tac.__dict__["_terr2b_err"] = True
        try:
            tac.log("TERR2b error: %s: %s (plan as before)" % (type(e).__name__, e))
        except Exception:  # noqa
            pass


def gate(tac, posture):
    """(True, "") when the rule applies (module text), else (False, why)."""
    if not TERR2B_ON or not TM.TR1_ON:
        return False, "switch off"
    if posture != "attack":
        return False, "posture %s" % posture
    if (tac.battle or {}).get("ai") != "attacker":
        return False, "not the attacker"
    try:
        import twai_localplan as LP
        return LP.plain_field(tac)
    except Exception:  # noqa
        return False, "battle check failed"


def _state(tac, st):
    s = tac.__dict__.get("_terr2b")
    if s is not None and st.get("tick", 0) < s.get("tick", 0):
        s = tac.__dict__["_terr2b"] = None   # the tick went back: a new battle
    return s


def _ours(tac, s):
    """The plan in force is the default plan or keeps the TERR2b anchor (Claude's own anchor overrides TERR2b)."""
    p = tac.plan or {}
    if str(p.get("intent") or "").startswith("Default plan"):
        return True
    a = p.get("anchor")
    return bool(a) and any(TT._d(a, b) < 1.0 for b in s.get("anchors", ()))


def _bonus(tac, dh):
    """(melee %, missile %) of the load order's height rules for dh metres, or None when no rule is readable."""
    eff = TM.effects(tac)
    if not eff or not eff.get("height"):
        return None
    return GFX.melee_height(eff, dh) * 100.0, GFX.missile_height(eff, dh) * 100.0


def _bonus_txt(tac, dh):
    b = _bonus(tac, dh)
    if b is None:
        return "height bonus unknown (no load order rules)"
    return "melee %+.0f %%, missiles %+.0f %% (load order)" % b


def _foe_near(tac, st, es):
    own = [TT._p(u) for u in tac.own(st)]
    return any(TT._d(p, (e[0], e[1])) <= TERR2B_REACH_M for p in own for e in es)


# ---------------------------------------------------------------- 1. best position in the corridor

def _cand(tac, bt, c, q):
    """TERR1's score of a line centred on q with TERR1's rejects (not the forward share, not the reach time)."""
    if bt.height(*q) is None:
        return None
    sl = bt.slope(*q)
    if sl is not None and sl >= M.STEEP_SLOPE:
        return None
    f = TP._face(c, q)
    if not TT._line_clear(bt, q, (f[1], -f[0]), c["hw"], c["fav"]):
        return None
    if any(TT._d((e[0], e[1]), q) < TP.TERR1_FOE_M for e in c["es"]):
        return None
    return TP.score(tac, bt, c, q, check=False)


def _best(tac, st, bt, c):
    """Best scored position in the corridor: a TERR2B_COARSE_M grid, then TERR1_STEP_M around the best few."""
    mc, ref = c["mc"], c["ref"]
    ax = TP._unit(ref[0] - mc[0], ref[1] - mc[1])
    if ax is None:
        return None, 0
    lat = (ax[1], -ax[0])
    way = TT._d(mc, ref)
    step = TERR2B_COARSE_M
    ns = int(TERR2B_SIDE_M // step)
    got, n = [], 0
    a = 0.0
    while a <= way - TP.TERR1_FOE_M:
        for j in range(-ns, ns + 1):
            s = _cand(tac, bt, c, TT._add(TT._add(mc, ax, a), lat, j * step))
            if s is not None:
                got.append((a, j * step, s))
        a += step
    n = len(got)
    got.sort(key=lambda g: (-g[2]["score"], g[2]["walk"]))
    best = got[0][2] if got else None
    fine = TP.TERR1_STEP_M
    for a0, l0, _ in got[:TERR2B_REFINE]:
        for da in (-fine, 0.0, fine):
            for dl in (-fine, 0.0, fine):
                if (da or dl) and abs(l0 + dl) <= TERR2B_SIDE_M and 0.0 <= a0 + da <= way - TP.TERR1_FOE_M:
                    s = _cand(tac, bt, c, TT._add(TT._add(mc, ax, a0 + da), lat, l0 + dl))
                    if s is not None:
                        n += 1
                        if (s["score"], -s["walk"]) > (best["score"], -best["walk"]):
                            best = s
    return best, n


# ---------------------------------------------------------------- 2. flat way

def _steep(bt, p):
    return bt.steep(p[0], p[1]) is True


def _clear(bt, a, b, start, goal):
    """No steep sample on the segment a-b (the start cell and the last TERR2B_STOP_M before him do not count)."""
    n = max(1, int(math.ceil(TT._d(a, b) / TERR2B_SAMPLE_M)))
    for k in range(n + 1):
        p = (a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n)
        if TT._d(p, goal) <= TERR2B_STOP_M or TT._d(p, start) < TERR2B_CELL_M:
            continue
        if _steep(bt, p):
            return False
    return True


def route(bt, start, goal):
    """(waypoints, ratio, why): waypoints [] = straight (why says why), else the flat way round steep ground."""
    L = TT._d(start, goal)
    if L <= TERR2B_STOP_M:
        return [], 1.0, "he is already close"
    if _clear(bt, start, goal, start, goal):
        return [], 1.0, "no steep slope on the straight way"
    ax = TP._unit(goal[0] - start[0], goal[1] - start[1])
    lat = (ax[1], -ax[0])
    cell = TERR2B_CELL_M
    na = int(math.ceil(L / cell)) + 1
    half = L / 2.0
    ns = int(math.ceil(math.sqrt(max(0.0, (TERR2B_DETOUR * half) ** 2 - half ** 2)) / cell))
    cap = TERR2B_DETOUR * L

    def pt(i, j):
        return TT._add(TT._add(start, ax, i * cell), lat, j * cell)

    memo = {}

    def free(i, j):
        k = (i, j)
        if k not in memo:
            p = pt(i, j)
            memo[k] = (TT._d(p, start) < cell or TT._d(p, goal) <= TERR2B_STOP_M or not _steep(bt, p))
        return memo[k]

    moves = [(di, dj) for di in (-2, -1, 0, 1, 2) for dj in (-2, -1, 0, 1, 2)
             if (di, dj) != (0, 0) and math.gcd(abs(di), abs(dj)) == 1]
    dist0 = {(0, 0): 0.0}
    prev = {}
    heap = [(L, 0.0, (0, 0))]
    best_t, best_k = None, None
    while heap:
        f, g, k = heapq.heappop(heap)
        if best_t is not None and f >= best_t:
            break
        if g > dist0.get(k, 1e18) + 1e-6:
            continue
        p = pt(*k)
        dg = TT._d(p, goal)
        if dg <= TERR2B_STOP_M:
            t = g + dg
            if best_t is None or t < best_t:
                best_t, best_k = t, k
            continue
        for di, dj in moves:
            i, j = k[0] + di, k[1] + dj
            if i < -1 or i > na or abs(j) > ns or not free(i, j):
                continue
            q = pt(i, j)
            if not _clear(bt, p, q, start, goal):
                continue
            g2 = g + TT._d(p, q)
            h2 = TT._d(q, goal)
            if g2 + h2 > cap or g2 >= dist0.get((i, j), 1e18) - 1e-6:
                continue
            dist0[(i, j)] = g2
            prev[(i, j)] = k
            heapq.heappush(heap, (g2 + h2, g2, (i, j)))
    if best_k is None:
        return [], 1.0, "no way round the steep ground within %.1f x the straight way" % TERR2B_DETOUR
    path = [best_k]
    while path[-1] in prev:
        path.append(prev[path[-1]])
    pts = [start] + [pt(*k) for k in reversed(path[:-1])] + [goal]
    out, i = [start], 0
    while i < len(pts) - 1:   # string pulling: the farthest point the segment reaches without steep ground
        j = len(pts) - 1
        while j > i + 1 and not _clear(bt, pts[i], pts[j], start, goal):
            j -= 1
        out.append(pts[j])
        i = j
    length = sum(TT._d(out[k], out[k + 1]) for k in range(len(out) - 1))
    ratio = length / L
    if ratio > TERR2B_DETOUR + 1e-6:
        return [], 1.0, "no way round the steep ground within %.1f x the straight way" % TERR2B_DETOUR
    wps = [(round(p[0], 1), round(p[1], 1)) for p in out[1:-1]]
    return wps, ratio, "round steep ground"


# ---------------------------------------------------------------- 3. the choice

def _wps_txt(wps):
    return " ".join("(%.0f, %.0f)" % w for w in wps)


# ---------------------------------------------------------------- 2b. walk and run leads (TERR2c)

def _run_v(tac, u):
    """Run speed m/s from the unit json (speed_run), else TERR2C_RUN_K x the walk."""
    try:
        v = float((tac.db.get(u.get("type")) or {}).get("speed_run") or 0.0)
    except Exception:  # noqa
        v = 0.0
    return v if v > 0 else TERR2C_RUN_K * FG._walk(tac, u)


def _his_run(tac, st):
    """(x, z, run m/s) of the enemies TWAI knows, the same set as twai_position.enemy (VIS1 rule)."""
    foes = [e for e in tac.foes(st) if e.get("kind") != "ship"]
    if foes:
        return [(float(e["x"]), float(e["z"]), _run_v(tac, e)) for e in foes]
    try:
        import twai_enemyview as VI
        if VI.VIS1_ON:
            return [(float(e["x"]), float(e["z"]), _run_v(tac, e)) for e in VI.known(tac, st)
                    if e.get("kind") != "ship" and (e.get("men") or 0) > 0 and not e.get("routing")]
        return [(x, z, TERR2C_RUN_K * FG.FACE1_WALK_MPS) for x, z in FG.seen_points(tac, st)]
    except Exception:  # noqa
        return []


def _tired(tac, us):
    """A unit above twai_fatigue.WALK_ABOVE_LEVEL (the B1b and RN1 guard: tired units walk), or None."""
    fat = getattr(tac, "fatigue", None)
    if fat is None:
        return None
    try:
        import twai_fatigue as FA
        return next((u["id"] for u in us if (fat.level(u["id"], 0.0) or 0.0) > FA.WALK_ABOVE_LEVEL), None)
    except Exception:  # noqa
        return None


def leads(tac, st, c, q):
    """(his run time, our walk time, our run time or None when a line unit is tired) to the line centred on q: march
    time only (owner 29.11.), his first unit within TERR1_ENGAGE_M, our slowest line 1 unit (TERR1's foot set)."""
    foot = c["line"] or [u for u in c["own"] if tac.db.role_of(u) in TP.FOOT_ROLES] or c["own"]
    way = TT._d(c["lc"], q) if c["lc"] else 0.0
    his = _his_run(tac, st) or [(e[0], e[1], TERR2C_RUN_K * e[2]) for e in c["es"]]
    t_his = min(max(0.0, TT._d((e[0], e[1]), q) - TP.TERR1_ENGAGE_M) / max(0.1, e[2]) for e in his)
    vr = min(_run_v(tac, u) for u in foot) if foot else FG.FACE1_WALK_MPS * TERR2C_RUN_K
    t_run = None if _tired(tac, foot) else way / max(0.1, vr)
    return t_his, way / max(0.1, c["v"]), t_run


def decide(tac, st, anchor, fwd, roles, mid=False):
    """The TERR2b choice for this battle (stored in tac._terr2b): mode take, flat, straight or wait (no enemy)."""
    prev = tac.__dict__.get("_terr2b")
    s = {"tick": st.get("tick", 0), "anchors": [tuple(anchor)], "mid": mid}
    tac.__dict__["_terr2b"] = s
    es, kind = TP.enemy(tac, st)
    if not es:
        if (prev or {}).get("mode") == "wait":
            s["said"] = prev.get("said")   # one wait line per battle
        s.update(mode="wait", why="no enemy known yet; decides when he is seen")
        return s
    if tac.phase in ("engage", "pursuit") or _foe_near(tac, st, es):
        s.update(mode="straight", why="contact before the choice")
        return s
    bt, src = TP.source(tac)
    if bt is None:
        s.update(mode="straight", why="no terrain")
        return s
    c = TP._ctx(tac, st, anchor, fwd, roles, bt)
    s.update(src=src, ref=c["ref"])
    best, n = _best(tac, st, bt, c)
    cur = TP.score(tac, bt, c, tuple(anchor), check=False)
    cs = cur["score"] if cur else 0.0
    s.update(best=best, cur=cs, n=n)
    first = None
    if best is not None and TT._d(best["pos"], anchor) >= TP.TERR1_STEP_M and best["score"] >= cs + TP.TERR1_BETTER:
        if TERR2C_RUN:   # TERR2c: his run against our walk, else our run (owner 29.11.)
            t_his, t_w, t_r = leads(tac, st, c, tuple(best["pos"]))
            lw, lr = t_his - t_w, (None if t_r is None else t_his - t_r)
            s.update(lead_w=lw, lead_r=lr, t_his=round(t_his))
            gait = "walk" if lw >= TERR2B_LEAD_S else ("run" if lr is not None and lr >= TERR2B_LEAD_S else None)
            lead, t_reach = (lr, round(t_r)) if gait == "run" else (lw, round(t_w))
        else:
            lead, t_reach = best["t_contact"] - best["t_reach"], best["t_reach"]
            gait = "walk" if lead >= TERR2B_LEAD_S else None
        s["lead"] = lead
        if gait:
            s.update(mode="take", pos=tuple(best["pos"]), face=tuple(best["face"]), rise=best["rise"],
                     t_reach=t_reach, t0=None, arr=None, done=False, gait=gait)
            s["anchors"].append(s["pos"])
            return s
        if TERR2C_RUN:
            first = "player first at (%.0f, %.0f) (walk lead %d s, run lead %s)" % (
                best["pos"][0], best["pos"][1], lw, "%d s" % lr if lr is not None else "none, the line is tired")
        else:
            first = "player first at (%.0f, %.0f) (lead %d s)" % (best["pos"][0], best["pos"][1], lead)
    else:
        first = ("no position better than the current approach" if best is not None
                 else "no position with known heights (unknown heights count as flat)")
    wps, ratio, why = route(bt, tuple(anchor), c["ref"])
    s["first"] = first
    if wps:
        s.update(mode="flat", wps=list(wps), wps0=list(wps), ratio=ratio, done=False)
    else:
        s.update(mode="straight", why="%s; %s" % (first, why))
    return s


def _say(tac, s):
    if s.get("said"):
        return
    s["said"] = True
    m = s["mode"]
    if m == "take":
        tac.log("TERR2b: takes hill at (%.0f, %.0f) %+.0f m, lead %d s (we %d s, he %d s), score %.1f (current %.1f), "
                "%s; waits there at most %d s, then advances [%s; %d candidates]" % (
                    s["pos"][0], s["pos"][1], s["rise"], s["lead"], s["t_reach"],
                    s.get("t_his", s["best"]["t_contact"]), s["best"]["score"], s["cur"], _bonus_txt(tac, s["rise"]),
                    TERR2B_WAIT_S, s["src"], s["n"]))
        if s.get("gait") == "run":
            tac.log("TERR2b: runs to the hill (walk lead %d s, run lead %d s)" % (s["lead_w"], s["lead_r"]))
    elif m == "flat":
        tac.log("TERR2b: %s, flat way via %s, %.2f x the straight way (steep ground avoided) [%s]" % (
            "player first" if s["first"].startswith("player") else "no better position",
            _wps_txt(s["wps"]), s["ratio"], s["first"]))
    else:
        tac.log("TERR2b: straight (%s)" % s["why"])


def plan_anchor(tac, st, anchor, fwd, posture, roles):
    """Tactician.default_plan hook after TERR1: (anchor, fwd) of the default plan. Never raises."""
    try:
        if not gate(tac, posture)[0]:
            return anchor, fwd
        s = _state(tac, st)
        if s is None or s["mode"] == "wait":
            s = decide(tac, st, anchor, fwd, roles)
            _say(tac, s)
        if s["mode"] == "take" and not s.get("done"):
            return s["pos"], s["face"]
    except Exception as e:  # noqa
        _err(tac, e)
    return anchor, fwd


def hold(tac, st, formed, front):
    """Tactician.update_phase hook before form -> advance: True keeps the form phase on the hill. Never raises."""
    try:
        s = _state(tac, st)
        if (not TERR2B_ON or not s or s.get("mode") != "take" or s.get("done") or tac.phase != "form"
                or tac.anchor is None or TT._d(tac.anchor, s["pos"]) > 1.0 or not _ours(tac, s)):
            return False
        now = st["tick"]
        if s.get("t0") is None:
            s["t0"] = tac.phase_since
        es, _ = TP.enemy(tac, st)
        if any(TT._d((e[0], e[1]), s["pos"]) < TP.TERR1_FOE_M for e in es):
            return _end(tac, s, "a known enemy reached the hill first")
        if s.get("arr") is None:
            if formed or now - s["t0"] >= s["t_reach"] + TP.TERR1_FORM_S:
                s["arr"] = now
                tac.log("TERR2b: on the hill (%.0f, %.0f)%s, waits at most %d s" % (
                    s["pos"][0], s["pos"][1], "" if formed else " (walk time over)", TERR2B_WAIT_S))
            else:
                return True
        if front is not None and front <= TERR2B_REACH_M:
            return _end(tac, s, "an enemy within %d m after %d s" % (TERR2B_REACH_M, now - s["arr"]))
        if now - s["arr"] >= TERR2B_WAIT_S:
            return _end(tac, s, "waited %d s" % (now - s["arr"]))
        return True
    except Exception as e:  # noqa
        _err(tac, e)
        return False


def run_groups(tac, st, groups, foes):
    """Tactician.step hook after RN1 (TERR2c): while the army runs to the hill (gait run, form phase, not arrived),
    every move group runs, except groups with a tired unit (twai_fatigue.WALK_ABOVE_LEVEL, as RN1 and B1b); after
    the arrival the groups are left as they are (walk). Returns the number of groups set. Never raises."""
    try:
        s = _state(tac, st)
        if (not TERR2B_ON or not TERR2C_RUN or not s or s.get("mode") != "take" or s.get("gait") != "run"
                or s.get("done") or s.get("arr") is not None or tac.phase != "form" or tac.anchor is None
                or TT._d(tac.anchor, s["pos"]) > 1.0 or not _ours(tac, s)):
            return 0
        by = st.get("by_id") or {u["id"]: u for u in st.get("units") or []}
        n = 0
        for g in groups:
            us = [by[x] for x in g.get("units") or [] if x in by]
            if g.get("task") not in ("move", None) or g.get("run") or not us or _tired(tac, us):
                continue
            g["run"] = True
            n += 1
        return n
    except Exception as e:  # noqa
        _err(tac, e)
        return 0


def _end(tac, s, why):
    s["done"] = True
    tac.log("TERR2b: advance from the hill (%s)" % why)
    return False


def step_to(tac, st, fc):
    """Tactician.update_phase advance step hook: the point the anchor steps towards (fc, or the next waypoint's aim
    point of the flat way). A choice still open (no enemy known at the plan) is made here. Never raises."""
    try:
        if not TERR2B_ON:
            return fc
        s = _state(tac, st)
        if s is not None and s["mode"] == "wait" and gate(tac, tac.posture())[0] and _ours(tac, s):
            fwd, _ = tac.axes()
            roles = [{"unit": u, "role": r} for u, r in (tac.roles or {}).items()]
            s = decide(tac, st, tac.anchor, fwd, roles, mid=True)
            if s["mode"] != "wait":
                _say(tac, s)
            if s["mode"] == "take":
                s["anchors"].append(tuple((tac.plan or {}).get("anchor") or ()))
                tac.anchor = s["pos"]
                tac.face = TT._add(s["pos"], s["face"], 300.0)
                tac.set_phase("form", st)
                return tac.anchor   # no step this tick: the form phase walks to the hill
        if s is None or s.get("mode") != "flat" or s.get("done") or not _ours(tac, s):
            return fc
        a = tac.anchor
        fwd, _ = tac.axes()
        while s["wps"]:
            w = s["wps"][0]
            why = None
            if TT._d(a, w) <= TERR2B_PASS_M:
                why = "reached"
            elif TT._d(w, fc) >= TT._d(a, fc):
                why = "dropped (he moved)"
            else:
                leg = TP._unit(w[0] - a[0], w[1] - a[1])
                aim = TT._add(w, leg, TERR2B_STOP_M)
                if (aim[0] - a[0]) * fwd[0] + (aim[1] - a[1]) * fwd[1] > TERR2B_STOP_M + 1.0:
                    return aim
                why = "dropped (too sharp a turn)"
            s["wps"].pop(0)
            tac.log("TERR2b: waypoint (%.0f, %.0f) %s" % (w[0], w[1], why))
        s["done"] = True
        tac.log("TERR2b: flat way done, straight at him")
        return fc
    except Exception as e:  # noqa
        _err(tac, e)
        return fc


def brief_lines(tac, st):
    """One START PLAN DATA line for Claude about the chosen hill or flat way ([] when the rule does not apply)."""
    try:
        s = _state(tac, st)
        if s is None:
            tac.default_plan(st)   # makes the choice when the rule applies
            s = _state(tac, st)
        if s is None or not gate(tac, (tac.plan or {}).get("posture") or "attack")[0]:
            return []
        head = "TERRAIN ATTACK (TERR2b, the default plan; your own anchor overrides it): "
        m = s["mode"]
        if m == "take":
            txt = ("take the hill at (%.0f, %.0f) first%s, %+.0f m over the approach (%s), there %d s before him; "
                   "wait there at most %d s, then advance" % (s["pos"][0], s["pos"][1],
                                                             " at a run" if s.get("gait") == "run" else "", s["rise"],
                                                             _bonus_txt(tac, s["rise"]), s["lead"], TERR2B_WAIT_S))
        elif m == "flat":
            txt = "%s; the advance goes round steep ground via %s, %.2f x the straight way" % (
                s["first"], _wps_txt(s["wps0"]), s["ratio"])
        elif m == "wait":
            txt = "no enemy known yet; the engine chooses hill or flat way when he is seen"
        else:
            txt = "straight at him (%s)" % s["why"]
        return [head + txt]
    except Exception as e:  # noqa
        _err(tac, e)
        return []
