"""twai_terraintac.py - TR1c and TR1d (Plan_TR.md section 5; owner rules karte field.6, field.7, field.9; owner 25.11.):
terrain tactics on every level from the one terrain interface (twai_terrainmap.terrain, switch TR1_ON there).

  default_anchor(tac, st, anchor, fwd, posture, roles)  Tactician.default_plan (the level 1 default plan, the LV1 local
      plan that copies its anchor, and Claude's plan only when Claude leaves the anchor out; a Claude anchor stays):
      1. high ground (field.6, field.9): the best spot within HG_REACH_M whose line stands at least HG_MIN_GAIN_M above
         the default line, scored by the rise, the fall of the ground in front (a charge uphill is weaker) and the
         extra way; not where he stands, never more than HG_FWD_SHARE of the way towards him, reached before him
         (attack: only forward or sideways, then the advance starts from there).
      2. a flank on forest, a cliff or steep slope, deep water or houses (field.7): the line end where the pikes or the
         phalanx stand in the line (the deployed order stays, PT3) goes first; shift at most FLANK_SHIFT_MAX.
      3. the line does not stand in forest or on impassable ground (except units the ground effects favour).
      Cached per battle and source; one log line per new choice ("TR1: default anchor ...").
  uphill(tac, st, step, fc)   advance branch next to AP1: no step uphill into his line when he stands UPHILL_MIN_M
      higher and the power ratio with the height (twai_groundfx.posture_factor) stays under UPHILL_NEED_R; the line
      stops UPHILL_STOP_M before him and goes anyway after UPHILL_WAIT_S ("without need" is a guess: owner question).
  apply(tac, st, groups, foes)  post-pass on role, shape and cycle groups only (twai_arbiter.owner_of; the arbiter's
      higher claims are never touched): missile foot "Missiles front" slots move to a nearby cliff edge or the high side
      of a steep slope where the ground in front stops a frontal attack, within MIS_COVER_M of own line foot (MS1);
      single cavalry moves get the next corner of a way round forest, steep ground, deep water and houses as their
      point, recomputed every tick (cost by the cavalry speed factor; forest is no obstacle when the ground effects
      favour cavalry there).
  brief_lines(tac, st)  START PLAN DATA lines (heights, engine line, obstacles, hills, ground effects, ground under
      units): Claude on levels 2 and 3 reads the facts the engine uses.
  situation(tac, st)    the same facts as a plain dict for the LV1 situation (twai_localplan) and the LV5 profile.
Grounds and obstacles need the game or vision source; with live heights only, high ground and the uphill rule work.
Never raises. No import of twai_tactics.
"""
import heapq
import math
import sys

import twai_groundfx as GX
import twai_mapfiles as M
import twai_planside as HSD   # HSD1: attack anchor sideways cap (HSD.HSD1_ON)
import twai_terrainmap as TM
import twai_terrhints as TH   # HINT1: game AI hint lines of the battle tiles (TH.HINT1_ON)

HG_REACH_M = 250.0     # high ground search radius round the default anchor (guessed)
HG_STEP_M = 25.0       # candidate grid
HG_MIN_GAIN_M = 5.0    # high ground: the line stands this much above the default line (over PEAK_MIN_RISE_M 3 m)
HG_DIST_W = 1.5        # metres of rise that 100 m of extra way cost
HG_SLOPE_W = 0.5       # bonus per metre the ground falls HG_FRONT_M in front of the line
HG_FRONT_M = 50.0
HG_FOE_M = 120.0       # he holds a spot when one of his units stands this close
HG_FWD_SHARE = 0.35    # never more than this share of the way towards his army forward
HG_LINE_KNOWN = 0.6    # share of the line samples that need a known height
LINE_STEP_M = 20.0     # line samples along the line
UNIT_W_M = 40.0        # width of a line unit without a bridge width (twai_exec.DEFAULT_WIDTH) ...
UNIT_GAP_M = 6.0       # ... and the gap between two units (twai_exec.DEFAULT_GAP)
FLANK_SEARCH_M = 120.0  # obstacle search beyond the line end
FLANK_GAP_M = 8.0      # the line end stands this far from the obstacle
FLANK_SHIFT_MAX = 120.0
FLANK_DROP_M = 3.0     # anchoring a flank may cost this much line height at most
ANCHOR_KEEP_M = 80.0   # the cached choice holds while the engine's base anchor stays this close
UPHILL_MIN_M = 6.0     # he stands this much higher than line 1 (guessed)
UPHILL_STOP_M = 220.0  # the line waits this far before his line (outside his charge and most bows, guessed)
UPHILL_WAIT_S = 120    # after this long the line goes uphill anyway (the battle has to go on, guessed)
MIS_SEARCH_M = 75.0    # missile edge search round the slot
MIS_COVER_M = 70.0     # MS1: own line foot within this distance
MIS_AHEAD_M = 60.0     # the edge may stand at most this far ahead of the anchor (MISSILE_FRONT 35 + 25)
MIS_DROP_M = 8.0       # high side of a steep slope: the ground 30 m in front lies this much lower
MIS_EVERY_S = 5        # re-check an edge choice this often
CAV_CELL_M = 20.0      # cavalry way: grid of the search
CAV_MARGIN_M = 200.0   # search box round the unit and its goal
CAV_FOREST_W = 3.0     # cost weight of forest for cavalry (on top of the speed factor)
CAV_STEEP_W = 3.0      # cost weight of steep ground
CAV_SAMPLE_M = 10.0
CAV_MIN_M = 30.0       # no way search for goals closer than this
CAV_KEEP_S = 4         # a way is reused this long while the goal stays put
CAV_FREE_FOREST = 0.95  # forest is no obstacle for cavalry with a speed factor of at least this there (and no malus)
EDIT_CLASSES = ("role", "shape", "cycle")   # arbiter classes whose group points TR1 may adjust
SURVEY_STEP_M = 25.0
SURVEY_MAX_CELLS = 6000


def _T(tac):
    return sys.modules[type(tac).__module__]


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _p(u):
    return (u["x"], u["z"])


def _add(p, v, k):
    return (p[0] + v[0] * k, p[1] + v[1] * k)


def _cent(pts):
    pts = list(pts)
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)) if pts else None


def _ctx(tac):
    """The battle terrain in a field-like battle with the switch on, else None."""
    if not TM.TR1_ON or not TM._field(tac):
        return None
    return TM.terrain(tac)


# ---------------------------------------------------------------- line helpers

def _half_width(units):
    w = sum(float(u.get("width") or UNIT_W_M) for u in units) + UNIT_GAP_M * max(0, len(units) - 1)
    return max(UNIT_W_M, w / 2.0)


def _line_pts(p, lat, hw):
    n = max(2, int(round(2 * hw / LINE_STEP_M)) + 1)
    return [_add(p, lat, -hw + 2 * hw * i / (n - 1)) for i in range(n)]


def _line_height(bt, p, lat, hw):
    hs = [bt.height(x, z) for x, z in _line_pts(p, lat, hw)]
    k = [h for h in hs if h is not None]
    return (sum(k) / len(k)) if k and len(k) >= HG_LINE_KNOWN * len(hs) else None


def _obstacle(bt, x, z, fav_forest=False):
    """Kind of obstacle at a point (only with a source that knows the ground), else None."""
    if not bt.features():
        return None
    if bt.house(x, z):
        return "houses"
    if bt.water(x, z) == "deep":
        return "deep water"
    if bt.blocked(x, z):
        return "impassable ground"
    if bt.cliff(x, z):
        return "cliff"
    if bt.steep(x, z):
        return "steep slope"
    if bt.forest(x, z) and not fav_forest:
        return "forest"
    return None


def _flank_kind(bt, p, lat, fwd, off, fav):
    """Obstacle kind at lateral offset `off` from p (on the line, 15 m in front or behind it), else None."""
    kinds = [_obstacle(bt, *_add(_add(p, lat, off), fwd, f), fav_forest=fav) for f in (0.0, -15.0, 15.0)]
    return next((x for x in kinds if x), None)


def _line_clear(bt, p, lat, hw, fav_forest):
    if not bt.features():
        return True
    for x, z in _line_pts(p, lat, hw):
        if not bt.passable(x, z) or (bt.forest(x, z) and not fav_forest):
            return False
    return True


def _fav_forest(tac, units):
    """All line units favoured in forest by the ground effects (e.g. a mod's bonus for foot there)."""
    return bool(units) and all(GX.favoured(tac, u, "forest") for u in units)


def _pike_side(tac, units, lat):
    """+1 when the pikes or the phalanx stand on the right half of the line, -1 left, 0 none (the deployed order)."""
    try:
        import twai_pikes as PK
        c = _cent(_p(u) for u in units)
        blk = [u for u in units if PK.pike(tac.db, u["type"]) or PK.label(tac.db, tac.db.get(u["type"]) or {})
               or tac.db.role_of(u) == "pike_inf"]
        if not blk or c is None:
            return 0
        s = sum((u["x"] - c[0]) * lat[0] + (u["z"] - c[1]) * lat[1] for u in blk)
        return 1 if s > 0 else -1 if s < 0 else 0
    except Exception:  # noqa
        return 0


# ---------------------------------------------------------------- 1. default anchor

def take_cache(tac):
    """MX4 fix 08.12.: hands out the cached default anchor choice and drops it, so the next default_anchor call
    chooses again with the battle map (this module stays the only writer of tac._tr1_anchor)."""
    c = tac.__dict__.get("_tr1_anchor")
    tac.__dict__["_tr1_anchor"] = None
    return c


def default_anchor(tac, st, anchor, fwd, posture, roles):
    """The engine's default anchor, moved to high ground, a flank anchored, the line out of forest (module text)."""
    try:
        bt = _ctx(tac)
        if bt is None:
            return anchor
        c = tac.__dict__.get("_tr1_anchor")
        if c and c["src"] == bt.name and c["posture"] == posture and _d(c["base"], anchor) < ANCHOR_KEEP_M:
            return c["anchor"] if c["why"] else anchor   # no terrain choice: the engine's anchor of this tick
        res = _choose(tac, st, bt, tuple(anchor), fwd, posture, roles)
        tac.__dict__["_tr1_anchor"] = res
        if res["why"]:
            tac.log("TR1: default anchor (%.0f, %.0f) -> (%.0f, %.0f): %s [source %s]" % (
                anchor[0], anchor[1], res["anchor"][0], res["anchor"][1], "; ".join(res["why"]), bt.name))
        return res["anchor"]
    except Exception as e:  # noqa
        TM._err(tac, e)
        return anchor


def _choose(tac, st, bt, anchor, fwd, posture, roles):
    lat = (fwd[1], -fwd[0])
    own = [u for u in tac.own(st)]
    foes = tac.foes(st)
    by = {u["id"]: u for u in own}
    ids = [r["unit"] for r in roles if r.get("role") == "line1" and r["unit"] in by]
    line = [by[i] for i in ids]
    hw = _half_width(line) if line else 60.0
    fav = _fav_forest(tac, line)
    res = {"base": anchor, "anchor": anchor, "posture": posture, "src": bt.name, "why": [], "gain": None,
           "flank": None, "hw": hw}
    oc = _cent(_p(u) for u in own)
    fc = _cent(_p(e) for e in foes) if foes else None
    p = anchor
    h0 = _line_height(bt, anchor, lat, hw)
    cap, box = HSD.lat_cap(posture, hw), {}   # HSD1: attack: the anchor stays in front of the army
    # 1. high ground
    if h0 is not None and fc is not None and oc is not None:
        way = max(1.0, (fc[0] - anchor[0]) * fwd[0] + (fc[1] - anchor[1]) * fwd[1])
        best = None
        k = int(HG_REACH_M // HG_STEP_M)
        for i in range(-k, k + 1):
            for j in range(-k, k + 1):
                q = (anchor[0] + i * HG_STEP_M, anchor[1] + j * HG_STEP_M)
                dq = _d(q, anchor)
                if dq > HG_REACH_M or dq < 1.0:
                    continue
                ahead = (q[0] - anchor[0]) * fwd[0] + (q[1] - anchor[1]) * fwd[1]
                if ahead > HG_FWD_SHARE * way or (posture == "attack" and ahead < -30.0):
                    continue
                if any(_d(_p(e), q) < HG_FOE_M for e in foes):
                    continue   # he stands on it (field.6: attack from good ground unless he holds it)
                if _d(oc, q) > (0.8 if posture == "attack" else 1.0) * _d(fc, q):
                    continue   # he gets there first
                h = _line_height(bt, q, lat, hw)
                if h is None or h - h0 < HG_MIN_GAIN_M or not _line_clear(bt, q, lat, hw, fav):
                    continue
                hf = bt.height(*_add(q, fwd, HG_FRONT_M))
                drop = max(0.0, h - hf) if hf is not None else 0.0
                score = (h - h0) + HG_SLOPE_W * drop - HG_DIST_W * dq / 100.0
                if HSD.cut(box, cap, anchor, lat, q, score):
                    continue   # HSD1: too far sideways of the line from our centre to his
                if score > 0 and (best is None or score > best[0]):
                    best = (score, q, h - h0)
        if best is not None:
            p = best[1]
            res["gain"] = round(best[2], 1)
            res["why"].append("high ground, the line %.0f m above the default line" % best[2])
    # 2. a flank on an obstacle, the pike or phalanx side first
    hp = _line_height(bt, p, lat, hw)
    if bt.features() and line:
        ps = _pike_side(tac, line, lat)
        cands = []
        for s in ((ps, -ps) if ps else (1, -1)):
            for dd in range(int(hw - 20), int(hw + FLANK_SEARCH_M) + 1, 10):
                kind = _flank_kind(bt, p, lat, fwd, s * dd, fav)
                if kind:
                    dd = next((d2 for d2 in range(dd - 8, dd, 2) if _flank_kind(bt, p, lat, fwd, s * d2, fav)), dd)
                    for gap in (FLANK_GAP_M, FLANK_GAP_M + 5, FLANK_GAP_M + 10, FLANK_GAP_M + 15):   # grid edges
                        shift = s * (dd - gap - hw)
                        q = _add(p, lat, shift)
                        if abs(shift) > FLANK_SHIFT_MAX or HSD.beyond(cap, anchor, lat, q) or not _line_clear(bt, q, lat, hw, fav):
                            continue
                        hq = _line_height(bt, q, lat, hw)
                        if hp is None or hq is None or hq >= hp - FLANK_DROP_M:
                            cands.append((0 if (ps and s == ps) else 1, abs(shift), q, s, kind))
                        break
                    break
        if cands:
            cands.sort(key=lambda c: (c[0], c[1]))
            _r, _a, q, s, kind = cands[0]
            p = q
            res["flank"] = ("right" if s > 0 else "left", kind)
            res["why"].append("%s flank on %s%s" % (res["flank"][0], kind, " (pikes or phalanx side)" if ps == s else ""))
    # 3. the line out of forest and impassable ground
    if bt.features() and not _line_clear(bt, p, lat, hw, fav):
        tries = sorted(((sl, sf) for sl in range(-160, 161, 20) for sf in (0.0, -30.0, 30.0) if sl or sf),
                       key=lambda t: (abs(t[0]) + abs(t[1]), t[1], t[0]))
        q = next((_add(_add(p, lat, sl), fwd, sf) for sl, sf in tries
                  if _line_clear(bt, _add(_add(p, lat, sl), fwd, sf), lat, hw, fav)), None)
        if q is not None:
            res["why"].append("line moved %.0f m out of forest or impassable ground" % _d(p, q))
            p = q
        else:
            res["why"].append("no clear line place found nearby (stays)")
    res["anchor"] = (round(p[0], 1), round(p[1], 1)) if p != anchor else anchor
    HSD.cut_log(tac, box, anchor, cap, res["anchor"], lat)   # HSD1: one line when the cap changed the choice
    return res


# ---------------------------------------------------------------- 2. no attack uphill without need

def uphill(tac, st, step, fc):
    """Advance step (after AP1): 0 or a shorter step below a stronger line on higher ground (module text)."""
    try:
        if not TM.TR1_ON or step <= 0 or not TM._field(tac) or tac.posture() != "attack":
            return step
        T = _T(tac)
        line = [u for u in tac.with_role(st, "line1") if u.get("alt") is not None]
        his = [e for e in tac.foes(st) if e.get("alt") is not None and not T.is_cav(tac.db.role_of(e))]
        if not line or not his:
            return step
        dh = sum(e["alt"] for e in his) / len(his) - sum(u["alt"] for u in line) / len(line)
        fwd, _lat = tac.axes()
        ahead = (fc[0] - tac.anchor[0]) * fwd[0] + (fc[1] - tac.anchor[1]) * fwd[1]
        s = tac.__dict__.setdefault("_tr1_up", {"since": None, "said": None})
        if dh < UPHILL_MIN_M or ahead - step > UPHILL_STOP_M:
            if dh < UPHILL_MIN_M:
                s["since"] = None
            return step
        import twai_posture as PO
        r = PO.ratio(tac, st)
        rh = (r or 0.0) * GX.posture_factor(tac, st)
        now = st.get("tick") or 0
        if r is None or rh >= PO.ATTACK_AT:
            return step
        s["since"] = now if s["since"] is None else s["since"]
        if now - s["since"] >= UPHILL_WAIT_S:
            if s["said"] != "go":
                s["said"] = "go"
                tac.log("TR1: line 1 goes uphill after %d s below his line (the battle has to go on)" % UPHILL_WAIT_S)
            return step
        if s["said"] != "wait":
            s["said"] = "wait"
            tac.log("TR1: line 1 waits %.0f m below his line: he stands %.0f m higher, power ratio %.2f with the height "
                    "(under %.1f), no attack uphill without need (at most %d s)" % (
                        ahead, dh, rh, PO.ATTACK_AT, UPHILL_WAIT_S))
        return max(0.0, ahead - UPHILL_STOP_M)
    except Exception as e:  # noqa
        TM._err(tac, e)
        return step


# ---------------------------------------------------------------- 3. post-pass: missiles on edges, cavalry round forest

def apply(tac, st, groups, foes):
    """Missile edges and cavalry ways on the final role, shape and cycle groups (module text)."""
    try:
        bt = _ctx(tac)
        if bt is None or not bt.features():
            return
        _missiles(tac, st, groups, foes, bt)
        _cavalry(tac, st, groups, foes, bt)
    except Exception as e:  # noqa
        TM._err(tac, e)


def _cls(name):
    try:
        import twai_arbiter as ARB
        return ARB.owner_of(name)[1]
    except Exception:  # noqa
        return "other"


def _goal(g):
    ps = g.get("positions") or []
    if ps and ps[0].get("x") is not None:
        return (float(ps[0]["x"]), float(ps[0]["z"]))
    t = g.get("to")
    return (float(t[0]), float(t[1])) if t else None


def _set_goal(tac, g, uid, p, face=None):
    g["to"] = [p[0], p[1]]
    g["positions"] = [{"unit": uid, "x": p[0], "z": p[1]}]
    if face is not None:
        g["face"] = [face[0], face[1]]


def _protected(bt, p, fwd):
    """(True, why) when the ground in front stops a frontal attack: cliff, deep water, impassable, or a steep drop."""
    for d in (15.0, 25.0, 35.0, 45.0):
        q = _add(p, fwd, d)
        if bt.water(*q) == "deep":
            return True, "deep water in front"
        if not bt.passable(*q) or bt.cliff(*q):
            return True, "cliff in front"
    h, hf = bt.height(*p), bt.height(*_add(p, fwd, 30.0))
    if h is not None and hf is not None and h - hf >= MIS_DROP_M and bt.steep(*_add(p, fwd, 15.0)):
        return True, "steep slope in front"
    return False, ""


def _missiles(tac, st, groups, foes, bt):
    if tac.phase in ("engage", "pursuit"):
        return
    T = _T(tac)
    fwd, lat = tac.axes()
    now = st.get("tick") or 0
    mem = tac.__dict__.setdefault("_tr1_mis", {})
    foot = [u for u in tac.with_role(st, "line1") if not T.is_cav(tac.db.role_of(u))]
    if not foot:
        return
    near_foe = [e for e in foes if e.get("alt") is not None]
    for g in groups:
        if not str(g.get("name", "")).startswith("Missiles front ") or g.get("task") != "move" or len(g["units"]) != 1:
            continue
        uid = g["units"][0]
        u = st["by_id"].get(uid)
        if u is None or tac.db.role_of(u) not in ("missile_inf", "javelin_inf"):
            continue
        slot = _goal(g)
        if slot is None:
            continue
        m = mem.get(uid)
        if m and now - m["t"] < MIS_EVERY_S and _d(m["slot"], slot) < 40.0:
            spot = m["spot"]
        else:
            spot, why = _edge(tac, bt, u, slot, fwd, foot, near_foe)
            if spot is not None and (not m or m.get("spot") is None or _d(m["spot"], spot) > 15.0):
                tac.log("TR1: %s missiles on the edge at (%.0f, %.0f) (%s), slot was (%.0f, %.0f)" % (
                    uid, spot[0], spot[1], why, slot[0], slot[1]))
            mem[uid] = {"t": now, "slot": slot, "spot": spot}
        if spot is not None:
            _set_goal(tac, g, uid, spot, _add(spot, fwd, 100.0))
            tac.notes[uid] = "TR1: on the edge in front of the line"


def _edge(tac, bt, u, slot, fwd, foot, foes):
    best, hs = None, bt.height(*slot)
    for r in (0.0, 15.0, 30.0, 45.0, 60.0, 75.0):
        for k in range(1 if r == 0 else 12):
            a = 2 * math.pi * k / 12.0
            p = (slot[0] + r * math.cos(a), slot[1] + r * math.sin(a))
            if r > MIS_SEARCH_M or not bt.passable(*p) or bt.forest(*p) or bt.water(*p) in ("deep", "ford"):
                continue
            ahead = (p[0] - tac.anchor[0]) * fwd[0] + (p[1] - tac.anchor[1]) * fwd[1]
            if ahead > MIS_AHEAD_M or ahead < -40.0 or min(_d(p, _p(f)) for f in foot) > MIS_COVER_M:
                continue
            ok, why = _protected(bt, p, fwd)
            if not ok:
                continue
            h = bt.height(*p)
            if h is not None and foes:
                e = min(foes, key=lambda f: _d(_p(f), p))
                if h < e["alt"] - 2.0:
                    continue   # never below him
            score = (0.0 if h is None or hs is None else h - hs) - r / 10.0
            if best is None or score > best[0]:
                best = (score, p, why)
    return (best[1], best[2]) if best else (None, "")


def _cav_cost(tac, bt, eff, free_forest, x, z):
    """Cost factor of a point for cavalry (None: impassable)."""
    if not bt.passable(x, z):
        return None
    g = bt.ground(x, z)
    c = 1.0 / max(0.05, GX.speed(eff, "cavalry", g))
    if g == "forest" and not free_forest:
        c *= CAV_FOREST_W
    if bt.steep(x, z):
        c *= CAV_STEEP_W
    return c


def _seg_bad(tac, bt, eff, free_forest, a, b, skip_m=CAV_SAMPLE_M):
    L = _d(a, b)
    n = max(1, int(L / CAV_SAMPLE_M))
    for i in range(1, n + 1):
        t = i / float(n)
        if t * L < skip_m:
            continue
        c = _cav_cost(tac, bt, eff, free_forest, a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
        if c is None or c > 1.6:
            return True
    return False


def _astar(tac, bt, eff, free_forest, a, b):
    """Grid way from a to b (list of points, a first), None when there is none."""
    x0 = min(a[0], b[0]) - CAV_MARGIN_M
    z0 = min(a[1], b[1]) - CAV_MARGIN_M
    nx = int((max(a[0], b[0]) + CAV_MARGIN_M - x0) / CAV_CELL_M) + 1
    nz = int((max(a[1], b[1]) + CAV_MARGIN_M - z0) / CAV_CELL_M) + 1
    if nx * nz > 40000:
        return None

    def cen(i, j):
        return (x0 + (i + 0.5) * CAV_CELL_M, z0 + (j + 0.5) * CAV_CELL_M)

    def cell(p):
        return (min(nx - 1, max(0, int((p[0] - x0) / CAV_CELL_M))), min(nz - 1, max(0, int((p[1] - z0) / CAV_CELL_M))))
    s, t = cell(a), cell(b)
    cost = {}

    def cc(k):
        if k not in cost:
            cost[k] = 1.0 if k in (s, t) else _cav_cost(tac, bt, eff, free_forest, *cen(*k))
        return cost[k]
    hmin = 1.0 / 1.25
    best = {s: 0.0}
    prev = {}
    q = [(0.0, s)]
    while q:
        f, k = heapq.heappop(q)
        if k == t:
            break
        g0 = best[k]
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                if not di and not dj:
                    continue
                n = (k[0] + di, k[1] + dj)
                if not (0 <= n[0] < nx and 0 <= n[1] < nz):
                    continue
                c = cc(n)
                if c is None:
                    continue
                g1 = g0 + CAV_CELL_M * math.hypot(di, dj) * c
                if g1 < best.get(n, 1e18):
                    best[n] = g1
                    prev[n] = k
                    heapq.heappush(q, (g1 + hmin * CAV_CELL_M * math.hypot(t[0] - n[0], t[1] - n[1]), n))
    if t not in best:
        return None
    path, k = [], t
    while k != s:
        path.append(cen(*k))
        k = prev[k]
    path.reverse()
    return [a] + path[:-1] + [b]


def _cavalry(tac, st, groups, foes, bt):
    eff = TM.effects(tac)
    now = st.get("tick") or 0
    mem = tac.__dict__.setdefault("_tr1_cav", {})
    for g in groups:
        if g.get("task") != "move" or len(g.get("units") or ()) != 1 or _cls(g.get("name")) not in EDIT_CLASSES:
            continue
        uid = g["units"][0]
        u = st["by_id"].get(uid)
        if u is None or GX.category(tac, u) != "cavalry":
            continue
        goal = _goal(g)
        if goal is None or _d(_p(u), goal) < CAV_MIN_M:
            continue
        free = GX.speed(eff, "cavalry", "forest") >= CAV_FREE_FOREST and not (
            GX._unit_ground_factor(tac, u, "forest") < 1.0 - GX.FAVOUR_EPS)
        here = _p(u)
        if not _seg_bad(tac, bt, eff, free, here, goal):
            mem.pop(uid, None)
            continue
        m = mem.get(uid)
        if m and _d(m["goal"], goal) < 30.0 and now - m["t"] < CAV_KEEP_S:
            path = m["path"]
        else:
            path = _astar(tac, bt, eff, free, here, goal)
            if m is None or _d(m["goal"], goal) >= 30.0:
                tac.log("TR1: %s rides round forest or steep ground to (%.0f, %.0f)%s" % (
                    uid, goal[0], goal[1], "" if path else ": no way round found, goes straight"))
            mem[uid] = {"goal": goal, "t": now, "path": path}
        if not path:
            continue
        nxt = next((v for v in reversed(path[1:]) if not _seg_bad(tac, bt, eff, free, here, v)), path[1])
        if _d(nxt, goal) > 1.0:
            _set_goal(tac, g, uid, nxt)
            tac.notes[uid] = (tac.notes.get(uid) or "") + " (TR1: round forest or steep ground)"


# ---------------------------------------------------------------- 4. briefing and LV1 situation

def _survey(tac, st, bt):
    """Obstacle clusters near both armies: {kind: [(centre, radius m)]} biggest first; cached per source and 30 s."""
    now = st.get("tick") or 0
    c = tac.__dict__.get("_tr1_survey")
    if c and c[0] == bt.name and now - c[1] < 30:
        return c[2]
    units = [u for u in st.get("units") or () if u.get("kind") != "ship"]
    out = {}
    if units and bt.features():
        xs, zs = [u["x"] for u in units], [u["z"] for u in units]
        box = [min(xs) - 250, max(xs) + 250, min(zs) - 250, max(zs) + 250]
        b = bt.bounds()
        if b:
            box = [max(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), min(box[3], b[3])]
        step = SURVEY_STEP_M
        while ((box[1] - box[0]) / step) * ((box[3] - box[2]) / step) > SURVEY_MAX_CELLS:
            step *= 1.5
        nx, nz = max(1, int((box[1] - box[0]) / step)), max(1, int((box[3] - box[2]) / step))
        grid = {}
        for i in range(nx):
            for j in range(nz):
                x, z = box[0] + (i + 0.5) * step, box[2] + (j + 0.5) * step
                w = bt.water(x, z)
                k = ("houses" if bt.house(x, z) else "deep water" if w == "deep" else "ford" if w == "ford"
                     else "cliff or impassable" if (bt.blocked(x, z) or bt.cliff(x, z)) else "forest" if bt.forest(x, z)
                     else None)
                if k:
                    grid[(i, j)] = k
        seen = set()
        for k0, kind in grid.items():
            if k0 in seen:
                continue
            stack, cells = [k0], []
            seen.add(k0)
            while stack:
                k = stack.pop()
                cells.append(k)
                for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    n = (k[0] + di, k[1] + dj)
                    if n not in seen and grid.get(n) == kind:
                        seen.add(n)
                        stack.append(n)
            cx = box[0] + (sum(k[0] for k in cells) / len(cells) + 0.5) * step
            cz = box[2] + (sum(k[1] for k in cells) / len(cells) + 0.5) * step
            out.setdefault(kind, []).append(((cx, cz), math.sqrt(len(cells) * step * step / math.pi), len(cells)))
        for kind in out:
            out[kind].sort(key=lambda t: -t[2])
    tac.__dict__["_tr1_survey"] = (bt.name, now, out)
    return out


def _heights(tac, st):
    T = _T(tac)

    def mean(us):
        hs = [u["alt"] for u in us if u.get("alt") is not None]
        return sum(hs) / len(hs) if hs else None
    own, his = tac.own(st), tac.foes(st)
    fo = [u for u in own if not T.is_cav(tac.db.role_of(u))] or own
    fh = [e for e in his if not T.is_cav(tac.db.role_of(e))] or his
    return mean(fo), mean(fh)


def brief_lines(tac, st):
    """START PLAN DATA: the terrain facts the engine uses (short lines)."""
    try:
        bt = _ctx(tac)
        if bt is None:
            return []
        eff = TM.effects(tac)
        out = ["TERRAIN FACTS (TR1, the engine uses them; source %s: %s):" % (bt.name, bt.why)]
        ho, hh = _heights(tac, st)
        if ho is not None and hh is not None:
            dh = hh - ho
            h = GX.melee_height(eff, -dh) if eff else 0.0
            out.append("- Heights (bridge): your foot %.0f m, his foot %.0f m (%s)%s." % (
                ho, hh, "he stands %.0f m higher" % dh if dh >= 1 else "you stand %.0f m higher" % -dh if dh <= -1
                else "level", "; melee damage by height: yours %+.0f %%, his %+.0f %% (kv rules of the load order)" % (
                    100 * h, -100 * h) if h else ""))
        c = tac.__dict__.get("_tr1_anchor")
        if c and c.get("why"):
            out.append("- Engine default line: anchor (%.0f, %.0f): %s." % (c["anchor"][0], c["anchor"][1], "; ".join(c["why"])))
        if bt.features():
            sv = _survey(tac, st, bt)
            parts = ["%s %s" % (k, ", ".join("(%.0f, %.0f) r %.0f m" % (p[0], p[1], r) for p, r, _n in sv[k][:3]))
                     for k in ("forest", "cliff or impassable", "deep water", "ford", "houses") if sv.get(k)]
            cr = bt.crossings()
            if cr:
                parts.append("crossings " + ", ".join("%s (%.0f, %.0f)" % (x["kind"], x["pos"][0], x["pos"][1]) for x in cr[:4]))
            out.append("- Ground near the armies: " + ("; ".join(parts) if parts else "open ground, no forest, water or cliffs") + ".")
            under = ["%s %s" % (u["id"], bt.ground(u["x"], u["z"])) for u in sorted(tac.own(st) + tac.foes(st),
                                                                                    key=lambda u: u["id"])
                     if bt.ground(u["x"], u["z"]) not in (None, "grass")]
            if under:
                out.append("- Ground under units now: " + ", ".join(under[:12]) + ".")
        else:
            out.append("- Ground types unknown (only unit heights): forest, water and cliffs are not known to the engine.")
        if eff:
            st_ = eff.get("stat") or {}
            combat = sorted({k for g in st_.values() for k in g if k != "stat_speed"})
            out.append("- Ground effects (%s): forest speed %.2f (cavalry %.2f), road %.2f, shallow water %.2f; combat "
                       "stats per ground: %s." % (", ".join((eff.get("from") or {}).get("ground_type_to_stat_effects")
                                                            or ["?"]), M.ground_factor(eff, "forest"),
                                                  GX.speed(eff, "cavalry", "forest"), M.ground_factor(eff, "road"),
                                                  M.ground_factor(eff, "shallow_water"), ", ".join(combat) or "none"))
        if TH.HINT1_ON:   # HINT1: the map maker's hint lines near the armies (at most TH.TEXT_MAX_LINES lines)
            out += TH.brief_lines(tac, st)
        out.append("- Engine rules: default line on high ground when found, a flank on forest, cliff, water or houses "
                   "(pike side first), never in forest; missiles on cliff edges; cavalry round forest and steep ground; "
                   "no step uphill into a stronger line for up to %d s." % UPHILL_WAIT_S)
        return out
    except Exception as e:  # noqa
        TM._err(tac, e)
        return []


def situation(tac, st):
    """LV1 situation key "terrain" (the same facts as brief_lines); the LV5 profile reads high_ground, forest, river."""
    try:
        bt = _ctx(tac)
        if bt is None:
            return None
        ho, hh = _heights(tac, st)
        c = tac.__dict__.get("_tr1_anchor") or {}
        out = {"source": bt.name, "heights": {"yours": None if ho is None else round(ho, 1),
                                              "his": None if hh is None else round(hh, 1)},
               "high_ground": c.get("gain"), "anchor": list(c["anchor"]) if c.get("anchor") else None,
               "flank": " ".join(c["flank"]) if c.get("flank") else None, "forest": None, "river": None}
        if bt.features():
            sv = _survey(tac, st, bt)
            out["forest"] = len(sv.get("forest") or [])
            out["river"] = len(bt.crossings() or sv.get("ford") or [])
        return out
    except Exception as e:  # noqa
        TM._err(tac, e)
        return None
