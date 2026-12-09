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
HILL1 (owner 07.12., switch HILL1_ON, runs first in decide): the highest ground between the line and his centre that
stands TT.UPHILL_MIN_M over our line is the crest; its width is the ground within HILL1_TOP_M of the top. Race: each
unit's march to the crest segment (own: json run, or walk when it would arrive above twai_fatigue.WALK_ABOVE_LEVEL;
his: json run). Won when our foot is stronger than his foot at every one of his foot arrivals up to our last foot
arrival (riders are logged, not gated), his missiles are not clearly more (HILL1_MIS_K) unless ours arrive with the
foot, and (HILL1_CATCH_ON, PLR3 item 1) none of his units can catch a marching own foot unit before the crest line.
Won: the anchor goes onto the crest mid at once (also under Claude's plan, briefing only), line 1 as wide as the
crest (the rest line 2), ALN1 exempt until the arrival, no wait, the advance stops HILL1_BEYOND_M beyond the crest for
HILL1_HOLD_S. Lost: TERR2b as before. On any take's march: an enemy on our side within TERR2B_REACH_M of a marching foot
unit, or one that can catch it, ends the take: the army forms where it stands. Logs "HILL1: ...".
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
HILL1_ON = True            # HILL1 (owner 07.12.): power race to the crest between the armies; won: anchor on the crest
HILL1_CATCH_ON = True      # PLR3 item 1 (player report 0.1.5): a take ends when he can catch a marching foot unit
HILL1_GRID_M = 16.0        # chosen: crest search grid (then 8 m climb steps)
HILL1_TOP_M = 4.0          # chosen: the crest is the ground within this much of the top (line width on top)
HILL1_MIN_LINE = 2         # chosen: at least this many line 1 units stay on the crest
HILL1_BEYOND_M = 30.0      # owner 07.12.: fight at most about this far beyond the crest
HILL1_HOLD_S = 120         # chosen (TR1 UPHILL_WAIT_S): the line waits beyond the crest this long, then advances
HILL1_MIS_K = 1.5          # chosen: "clearly more missiles" = his missile power this many times ours
HILL1_ZONE_M = 30.0        # chosen: a foot unit this close before the crest line has arrived (no catch check)
HILL1_CATCH_STEP_M = 25.0  # chosen: the catch check samples the remaining way every this many metres
HILL1_FALL_MIN = 0.08      # fix 07.12. (owner: a slope must be worth taking), guessed: mean fall of the ground
HILL1_FALL_M = 50.0        # ... over this many metres in front of the crest line toward him (TERR1_FRONT_M)
HILL1_TRY = 8              # fix 07.12.: crest points tried (highest first) when one is too steep or not worth it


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
    if s.get("hill") and not s.get("done"):
        return True   # HILL1: a won race moves the anchor to the crest even under Claude's plan (he is informed)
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


# ---------------------------------------------------------------- 2c. HILL1: the power race to the crest

def _pw(tac, u):
    try:
        return float(tac.power(u))
    except Exception:  # noqa
        return float(u.get("men") or 0)


def _cls(tac, u):
    r = tac.db.role_of(u)
    if tac.is_general(u) or r in TP.CAV_ROLES:
        return "cav"
    if r in TP.MISSILE_ROLES:
        return None if r == "artillery" else "mis"
    return "foot"


def _his_units(tac, st):
    foes = [e for e in tac.foes(st) if e.get("kind") != "ship"]
    if foes:
        return foes
    try:
        import twai_enemyview as VI
        return [e for e in VI.known(tac, st) if e.get("kind") != "ship" and (e.get("men") or 0) > 0
                and not e.get("routing")] if VI.VIS1_ON else []
    except Exception:  # noqa
        return []


def _seg(p, mid, lat, hw):
    """Nearest point of the crest segment (mid +- hw along lat) to p."""
    k = max(-hw, min(hw, (p[0] - mid[0]) * lat[0] + (p[1] - mid[1]) * lat[1]))
    return TT._add(mid, lat, k)


def _crest(bt, c):
    """Crest points [(top, height)], highest first: the HILL1_TRY highest grid points between the line and his
    centre (16 m grid), each climbed in 8 m steps, at least 30 m apart; [] when none."""
    lc = c["lc"] or c["mc"]
    ax = TP._unit(c["ref"][0] - lc[0], c["ref"][1] - lc[1])
    if ax is None:
        return None
    lat, way = (ax[1], -ax[0]), TT._d(lc, c["ref"])
    side = min(TERR2B_SIDE_M, c["hw"] + 60.0)
    pts, a = [], HILL1_GRID_M
    while a < way:
        j = -side
        while j <= side:
            p = TT._add(TT._add(lc, ax, a), lat, j)
            h = bt.height(*p)
            if h is not None:
                pts.append((p, h))
            j += HILL1_GRID_M
        a += HILL1_GRID_M
    pts.sort(key=lambda x: -x[1])
    out = []
    for best in pts[:HILL1_TRY * 6]:
        for _ in range(40):
            nb = [TT._add(best[0], (dx, dz), 8.0) for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7071, 0.7071),
                                                                (0.7071, -0.7071), (-0.7071, 0.7071), (-0.7071, -0.7071))]
            up = max(((q, bt.height(*q)) for q in nb if bt.height(*q) is not None), key=lambda x: x[1], default=None)
            if up is None or up[1] <= best[1] + 0.05:
                break
            best = up
        if (0.0 < (best[0][0] - lc[0]) * ax[0] + (best[0][1] - lc[1]) * ax[1] < way
                and all(TT._d(best[0], o[0]) >= 30.0 for o in out)):
            out.append(best)
        if len(out) >= HILL1_TRY:
            break
    out.sort(key=lambda x: -x[1])
    return out


def _caught(tac, his, u, v, q, hold=None, face=None):
    """(enemy id, metres) when one of his units (run speed) reaches the way of u to q before u does, else None. An
    enemy beyond the crest line (q, face) counts only before `hold` (our first foot holds the crest then)."""
    p0 = TT._p(u)
    way = TT._d(p0, q)
    if way <= HILL1_ZONE_M:
        return None
    d = TP._unit(q[0] - p0[0], q[1] - p0[1])
    s = 0.0
    while s < way - HILL1_ZONE_M:
        p = TT._add(p0, d, s)
        t_u = s / max(0.1, v)
        for e in his:
            t_e = TT._d(TT._p(e), p) / max(0.1, _run_v(tac, e))
            far = face is not None and (e["x"] - q[0]) * face[0] + (e["z"] - q[1]) * face[1] > 0
            if t_e <= t_u and (not far or hold is None or t_e < hold):
                return e["id"], round(s)
        s += HILL1_CATCH_STEP_M
    return None


def _crest_ok(bt, c, top, htop):
    """(face, lat, mid, width, hw) of a crest point that is worth taking and reachable, else the reason (fix 07.12.,
    owner: a clear gradient toward him; no steep ground (twai_mapfiles.STEEP_SLOPE via bt.steep, TR1 and the TERR2b
    route) or impassable ground (TT._line_clear) under the spot, the line slots or the way up)."""
    face = TP._unit(c["ref"][0] - top[0], c["ref"][1] - top[1]) or c["fwd0"]
    lat = (face[1], -face[0])
    ext = {}
    for sg in (-1, 1):
        k = 8.0
        while k <= 300.0:
            h = bt.height(*TT._add(top, lat, sg * k))
            if h is None or h < htop - HILL1_TOP_M:
                break
            k += 8.0
        ext[sg] = k - 8.0
    mid = TT._add(top, lat, (ext[1] - ext[-1]) / 2.0)
    width = ext[1] + ext[-1]
    hw = max(width / 2.0, 8.0)
    h1, h2 = TT._line_height(bt, mid, lat, hw), TT._line_height(bt, TT._add(mid, face, HILL1_FALL_M), lat, hw)
    if h1 is None or h2 is None or (h1 - h2) / HILL1_FALL_M < HILL1_FALL_MIN:
        return "ground in front falls under %d %%" % round(HILL1_FALL_MIN * 100)
    if any(_steep(bt, p) for p in TT._line_pts(mid, lat, hw)) or not TT._line_clear(bt, mid, lat, hw, c["fav"]):
        return "steep or impassable ground on the crest"
    lc = c["lc"] or c["mc"]
    n = max(1, int(math.ceil(TT._d(lc, mid) / TERR2B_SAMPLE_M)))
    if any(_steep(bt, (lc[0] + (mid[0] - lc[0]) * k / n, lc[1] + (mid[1] - lc[1]) * k / n)) for k in range(1, n + 1)):
        return "steep ground on the way up"
    return face, lat, mid, width, hw


def hill_race(tac, st, bt, c):
    """HILL1 race (module text of decide): dict with won, why and the race data, or None (no hill between)."""
    hs = [x for x in (bt.height(*TT._p(u)) for u in (c["line"] or c["own"])) if x is not None]
    h0 = sum(hs) / len(hs) if hs else c["h0"]   # where the line stands now (the anchor may already be up: TR1 HG)
    tops = [t for t in _crest(bt, c) if h0 is not None and t[1] - h0 >= TT.UPHILL_MIN_M]
    if not tops:
        return None
    no = []
    for top, htop in tops:   # fix 07.12.: the highest crest point that is worth it and not too steep
        r = _crest_ok(bt, c, top, htop)
        if isinstance(r, str):
            no.append(r)
            continue
        face, lat, mid, width, hw = r
        break
    else:
        return {"won": False, "top": tops[0][0], "pos": (round(tops[0][0][0], 1), round(tops[0][0][1], 1)),
                "rise": round(tops[0][1] - h0, 1), "width": 0, "why": "no crest point to take (%s)" % "; ".join(
                    sorted(set(no)))}
    line = sorted(c["line"], key=lambda u: abs((u["x"] - mid[0]) * lat[0] + (u["z"] - mid[1]) * lat[1]))
    keep, w = [], -TT.UNIT_GAP_M
    for u in line:
        w += float(u.get("width") or TT.UNIT_W_M) + TT.UNIT_GAP_M
        if w <= width or len(keep) < HILL1_MIN_LINE:
            keep.append(u["id"])
    h = {"won": False, "top": (round(top[0], 1), round(top[1], 1)), "pos": (round(mid[0], 1), round(mid[1], 1)),
         "face": face, "rise": round(htop - h0, 1), "width": round(width), "keep": keep, "walkers": []}
    import twai_fatigue as FA
    fat = getattr(tac, "fatigue", None)
    ev, gait = [], {}
    for u in c["own"]:
        k = _cls(tac, u)
        if k is None or tac.is_general(u):
            continue   # the general does not race (GE rules keep him safe); artillery stays
        q = _seg(TT._p(u), mid, lat, hw)
        dd = TT._d(TT._p(u), q)
        v = _run_v(tac, u)
        lvl = (fat.level(u["id"], 0.0) or 0.0) if fat is not None else 0.0
        data = tac.db.get(u.get("type")) or {}
        rate = FA.dei_rate(FA.run_key(data), "fatigue_res" in FA.attrs_of(data))
        if lvl + dd / max(0.1, v) * rate / 20.0 > FA.WALK_ABOVE_LEVEL:   # would arrive tired: walks
            v = FG._walk(tac, u)
            h["walkers"].append(u["id"])
        gait[u["id"]] = (v, q)
        ev.append((dd / max(0.1, v), "A", k, _pw(tac, u)))
    his = _his_units(tac, st)
    for e in his:
        k = _cls(tac, e)
        if k is not None:
            dd = TT._d(TT._p(e), _seg(TT._p(e), mid, lat, hw))
            ev.append((dd / max(0.1, _run_v(tac, e)), "E", k, _pw(tac, e)))
    ev.sort(key=lambda x: x[0])
    own_f = [x for x in ev if x[1] == "A" and x[2] == "foot"]
    his_f = [x for x in ev if x[1] == "E" and x[2] == "foot"]
    if not own_f:
        h["why"] = "no own foot to hold the crest"
        return h
    t_end = own_f[-1][0]
    h["t_end"] = t_end

    def at(t, side, k):
        return sum(x[3] for x in ev if x[0] <= t + 1e-6 and x[1] == side and x[2] == k)
    steps, t = [], 10.0
    while t < t_end + 10.0:
        steps.append("%ds %.0f/%.0f (riders %.0f/%.0f)" % (t, at(t, "A", "foot"), at(t, "E", "foot"), at(t, "A", "cav"),
                                                          at(t, "E", "cav")))
        t += 10.0
    h["steps"] = steps
    h["t_own"], h["t_his"] = own_f[0][0], (his_f[0][0] if his_f else None)
    h["lead"] = round((his_f[0][0] if his_f else t_end + TERR2B_LEAD_S) - own_f[0][0])
    lost = next((x[0] for x in his_f if x[0] <= t_end and at(x[0], "A", "foot") <= at(x[0], "E", "foot")), None)
    if lost is not None:
        h["why"] = "his foot on the crest at %d s with %.0f power against our %.0f" % (
            lost, at(lost, "E", "foot"), at(lost, "A", "foot"))
        return h
    hm, om = sum(x[3] for x in ev if x[1] == "E" and x[2] == "mis"), [x for x in ev if x[1] == "A" and x[2] == "mis"]
    if hm > HILL1_MIS_K * sum(x[3] for x in om) and (not om or om[-1][0] > t_end):
        h["why"] = "his missiles clearly more (%.0f against %.0f), ours not along" % (hm, sum(x[3] for x in om))
        return h
    if HILL1_CATCH_ON:   # PLR3 item 1: no own foot unit may be caught on the way
        for u in c["own"]:
            if u["id"] in gait and _cls(tac, u) in ("foot", "mis"):
                ct = _caught(tac, his, u, gait[u["id"]][0], gait[u["id"]][1], own_f[0][0], face)
                if ct:
                    h["why"] = "%s can catch %s %d m along its way to the crest" % (ct[0], u["id"], ct[1])
                    return h
    h["won"] = True
    h["why"] = "our foot first (%d s, his first foot %s) and stronger at every moment" % (
        own_f[0][0], "%d s" % his_f[0][0] if his_f else "none")
    h["runners"] = [x for x in gait if x not in h["walkers"]]
    return h


def _trim(tac, s, roles):
    """HILL1: line 1 units that do not fit on the crest go to line 2 (behind), in the roles list and tac.roles."""
    keep = set(s.get("keep") or ())
    n = 0
    for r in roles or ():
        if r.get("role") == "line1" and r.get("unit") not in keep:
            r["role"] = "line2"
            n += 1
    for uid, r in list((tac.roles or {}).items()):
        if r == "line1" and uid not in keep:
            tac.roles[uid] = "line2"
            n += 1
    if n and not s.get("trim_said"):
        s["trim_said"] = True
        tac.log("HILL1: the crest is %d m wide: line 1 on top %s, the rest behind in line 2" % (
            s.get("crest_w", 0), ", ".join(sorted(keep))))


def hill_units(tac):
    """Unit ids on the HILL1 race (ALN1 exemption: the group is the whole hill), else an empty set."""
    s = tac.__dict__.get("_terr2b") or {}
    if HILL1_ON and s.get("hill") and not s.get("done") and s.get("arr") is None:
        return set((tac.roles or {}).keys())
    return set()


def _march_catch(tac, st, s):
    """PLR3 item 1: why the take ends on the march (he can catch or is within TERR2B_REACH_M of a marching foot
    unit), else None."""
    his = _his_units(tac, st)
    if not his:
        return None
    face = s["face"]
    foot = [u for u in tac.own(st) if _cls(tac, u) == "foot" and not tac.is_general(u)]
    hold = min((max(0.0, (s["pos"][0] - u["x"]) * face[0] + (s["pos"][1] - u["z"]) * face[1] - HILL1_ZONE_M)
                / max(0.1, _run_v(tac, u)) for u in foot), default=None)   # our first foot holds the crest line then
    for u in tac.own(st):
        if _cls(tac, u) not in ("foot", "mis") or tac.is_general(u):
            continue
        ahead = (s["pos"][0] - u["x"]) * face[0] + (s["pos"][1] - u["z"]) * face[1]
        if ahead <= HILL1_ZONE_M:
            continue   # on the crest line already
        side = [e for e in his if (s["pos"][0] - e["x"]) * face[0] + (s["pos"][1] - e["z"]) * face[1] > 0]
        near = min(side, key=lambda e: TT._d(TT._p(e), TT._p(u))) if side else None   # on our side of the crest line
        if near is not None and TT._d(TT._p(near), TT._p(u)) <= TERR2B_REACH_M:
            return "%s within %d m of the marching %s" % (near["id"], TERR2B_REACH_M, u["id"])
        run = s.get("gait") == "run" and u["id"] not in (s.get("walkers") or ())
        v = _run_v(tac, u) if run else FG._walk(tac, u)
        ct = _caught(tac, his, u, v, TT._add(TT._p(u), face, ahead), hold, face)
        if ct:
            return "%s can catch the marching %s %d m before the crest line" % (ct[0], u["id"], round(ahead) - ct[1])
    return None


def _catch_end(tac, st, s, why):
    s["done"] = True
    line = [u for u in tac.with_role(st, "line1")] or tac.own(st)
    a = TT._cent(TT._p(u) for u in line)
    his = _his_units(tac, st)
    f = TP._unit(*((lambda h: (h[0] - a[0], h[1] - a[1]))(TT._cent(TT._p(e) for e in his)))) if his else None
    f = f or s["face"]
    tac.anchor = (round(a[0], 1), round(a[1], 1))
    tac.face = TT._add(tac.anchor, f, 300.0)
    s["caught_at"] = (tac.anchor, f)   # a later default plan keeps this spot (TR1's high ground would walk on)
    tac.set_phase("form", st)
    tac.log("HILL1: the take ends on the march (%s): the army forms where it stands (%.0f, %.0f) and fights there" % (
        why, tac.anchor[0], tac.anchor[1]))
    return False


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
    h = hill_race(tac, st, bt, c) if HILL1_ON else None
    if h is not None:
        s["hill1"] = h
        if h["won"]:   # HILL1: the anchor goes to the crest at once, the line on top no wider than the crest
            s.update(mode="take", hill=True, pos=h["pos"], face=tuple(h["face"]), rise=h["rise"], t_reach=round(h["t_end"]),
                     t0=None, arr=None, done=False, gait="run" if h["runners"] else "walk", lead=h["lead"],
                     walkers=h["walkers"], keep=h["keep"], crest_w=h["width"], best={"score": 0.0, "t_contact": 0},
                     cur=0.0, n=0)
            s["anchors"].append(s["pos"])
            _trim(tac, s, roles)
            return s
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
    h = s.get("hill1")
    if h:
        tac.log("HILL1: race to the crest (%.0f, %.0f) +%.0f m, %d m wide: %s (%s)" % (
            h["pos"][0], h["pos"][1], h["rise"], h["width"], "won" if h["won"] else "lost", h["why"]))
        if h.get("steps"):
            tac.log("HILL1: power on the crest, own foot/his foot per 10 s: %s" % "; ".join(h["steps"]))
        if s.get("hill"):
            tac.log("HILL1: anchor on the crest, %s, then the line fights at most %d m beyond it%s" % (
                "runs (%d walk: would arrive tired)" % len(s["walkers"]) if s["gait"] == "run" else "walks",
                HILL1_BEYOND_M, "" if not s["walkers"] else " (walkers %s)" % ", ".join(s["walkers"])))
            return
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
        if s.get("caught_at"):
            return s["caught_at"]   # PLR3 item 1: the army fights where the take ended
        if s["mode"] == "take" and not s.get("done"):
            if s.get("hill"):
                _trim(tac, s, roles)   # HILL1: every new default plan keeps line 1 as wide as the crest
            return s["pos"], s["face"]
    except Exception as e:  # noqa
        _err(tac, e)
    return anchor, fwd


def hold(tac, st, formed, front):
    """Tactician.update_phase hook before form -> advance: True keeps the form phase on the hill. Never raises."""
    try:
        s = _state(tac, st)
        if s and s.get("hill") and not s.get("done") and tac.phase == "form" and tac.anchor is not None:
            if TT._d(tac.anchor, s["pos"]) > 1.0 and s.get("arr") is None:   # HILL1: Claude's anchor is overridden
                tac.anchor = s["pos"]
                tac.face = TT._add(s["pos"], s["face"], 300.0)
                tac.log("HILL1: the won race keeps the anchor on the crest (%.0f, %.0f); the plan is informed" % s["pos"])
            if s.get("trim") != id(tac.plan):
                s["trim"] = id(tac.plan)
                _trim(tac, s, None)
        if (not TERR2B_ON or not s or s.get("mode") != "take" or s.get("done") or tac.phase != "form"
                or tac.anchor is None or TT._d(tac.anchor, s["pos"]) > 1.0 or not _ours(tac, s)):
            return False
        now = st["tick"]
        if s.get("t0") is None:
            s["t0"] = tac.phase_since
        es, _ = TP.enemy(tac, st)
        thr = 2 * HILL1_ZONE_M if s.get("hill") else TP.TERR1_FOE_M   # HILL1: the race decided; he is first ON it
        if any(TT._d((e[0], e[1]), s["pos"]) < thr for e in es):
            return _end(tac, s, "a known enemy reached the hill first")
        if s.get("arr") is None:
            why = _march_catch(tac, st, s) if HILL1_CATCH_ON else None
            if why:
                return _catch_end(tac, st, s, why)
            if formed or now - s["t0"] >= s["t_reach"] + TP.TERR1_FORM_S:
                s["arr"] = now
                tac.log("%s (%.0f, %.0f)%s, waits at most %d s" % (
                    "HILL1: on the crest" if s.get("hill") else "TERR2b: on the hill", s["pos"][0], s["pos"][1],
                    "" if formed else " (walk time over)", HILL1_HOLD_S if s.get("hill") else TERR2B_WAIT_S))
            else:
                return True
        if s.get("hill"):
            return False   # HILL1: no wait in the form phase; the advance steps to the crest + HILL1_BEYOND_M and holds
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
            if (g.get("task") not in ("move", None) or g.get("run") or not us or _tired(tac, us)
                    or any(u["id"] in (s.get("walkers") or ()) for u in us)):   # HILL1: would arrive tired: walks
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
        if s is not None and s.get("hill") and not s.get("done") and s.get("arr") is not None:
            if st["tick"] - s["arr"] >= HILL1_HOLD_S:   # HILL1: he did not come up: the normal advance goes on
                _end(tac, s, "HILL1: waited %d s beyond the crest" % HILL1_HOLD_S)
                return fc
            return TT._add(s["pos"], s["face"], HILL1_BEYOND_M + TERR2B_STOP_M)   # the step stops 30 m beyond it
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
        if m == "take" and s.get("hill"):
            return ["TERRAIN ATTACK (HILL1, the engine keeps this even under your plan; you are only informed): race "
                    "to the crest at (%.0f, %.0f) won, %+.0f m over our line, our foot there first (%s); the anchor "
                    "goes onto the crest at once, line 1 on top only %d m wide (the rest behind), the line fights at "
                    "most %d m beyond the crest, downhill" % (s["pos"][0], s["pos"][1], s["rise"],
                                                              s["hill1"]["why"], s["crest_w"], HILL1_BEYOND_M)]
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
