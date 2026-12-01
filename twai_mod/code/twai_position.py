"""twai_position.py - TERR1 (owner 26.11.): terrain position advice from the height data of the battlefield.

Owner request: TWAI reads the heights of the battlefield and tells the level 1 default plan and Claude (start plan at
levels 2 and 3) where the army stands best.

Height source: the one terrain interface of TR1 (twai_terrainmap.terrain, tac.tr1). Today that is the live heights of
the units (the bridge sends only the height of each unit, so heights are known within about 60 m of where a visible
unit stood), at levels 2 and 3 Claude's preview map when the commander read one. The game file maps are not used:
their battle frame is not solved (TR1-T1). A map source (game or vision) is used only when its heights match the live
heights: at least TERR1_FIT_MIN live cells and an rms of map minus live height of at most TERR1_FIT_RMS_M; otherwise
TERR1 falls back to the live heights alone. Heights of enemies TWAI does not see never enter (TR1 adds visible units
only).

Enemy reference (only what TWAI may know, owner rule VIS1): his visible units (and hidden shooters at the spot they
shoot from, Tactician.foes), else the VIS1 known view (ghosts at the last seen spot), else only the bearing the
default plan faces (FACE1 start face: the deployment bearing) with his line assumed TERR1_UNSEEN_DIST_M away (a guess).

Candidates: a TERR1_STEP_M grid within TERR1_SEARCH_M of the own army centre. A candidate is the centre of the first
line (line 1 width from TR1), facing his centre (the bearing without a known enemy). Rejected: line height unknown
(TR1 rule: 60 % of the line samples known), ground under the line steep (twai_mapfiles.STEEP_SLOPE), forest or
impassable ground under the line (only with a map that knows the ground), a known enemy within TERR1_FOE_M, more than
TERR1_FWD_SHARE of the way towards him, or not reached before contact: walk time of the slowest line 1 unit plus
TERR1_FORM_S above the time he needs to come within TERR1_ENGAGE_M (his walk speed, as FACE1 counts walk speeds).
Score (points, about one per metre of height; every weight is a value to confirm):
  + TERR1_RISE_W per metre the line stands above the approach (known ground 60 to 240 m in front; when too little of
    it is known: above the current default line), capped at TERR1_RISE_CAP_M
  + TERR1_FALL_W per metre the ground TERR1_FRONT_M in front lies lower (downslope towards him; minus when higher)
  + TERR1_FLANK_W per flank anchored on steep ground or an obstacle (forest, water, houses only with a map)
  - TERR1_VALLEY_W in a valley (the ground rises in front and behind, or on both sides)
  - TERR1_DIST_W per 100 m of walk
  + TERR1_MISSILE_W per metre of rise times the share of missile units (height gives range)
  - TERR1_CAV_W per cavalry wing that is not flat and open (only with own cavalry)
Uses (one choice per plan, cached while the base anchor stays within TERR1_KEEP_M; one "TERR1: ..." log line per new
choice):
  plan_anchor(tac, st, anchor, fwd, posture, roles)  Tactician.default_plan hook after TR1's default anchor: with
      TERR1_PLAN_ON, in a defence (the only default plan with a hold phase; an attack goes from form straight to
      advance, so it only gets the advice) the anchor moves to the best position when it scores TERR1_BETTER above
      the current anchor; the face then points at his visible centre (FACE1: within 40 deg).
  brief_lines(tac, st)  START PLAN DATA block "TERRAIN ADVICE" for Claude: the best position and up to TERR1_ALTS
      alternatives with height over the approach, slope, flank anchors and the time to reach them.
Plain field battles only (twai_localplan.plain_field: no ambush, river, village, siege or sea battle). Never raises
(one "TERR1 error: ..." log line). No import of twai_tactics.
"""
import math

import twai_faceguard as FG
import twai_mapfiles as M
import twai_terrainmap as TM
import twai_terraintac as TT

TERR1_ON = True            # TERR1 (owner 26.11.): position advice from the heights: log and Claude's briefing
TERR1_PLAN_ON = True       # TERR1: the default plan (level 1, and the plan before Claude answers) takes the best spot
TERR1_SEARCH_M = 360.0     # candidates within this distance of the own army centre (chosen)
TERR1_STEP_M = 30.0        # candidate grid (chosen)
TERR1_APPROACH_M = (60.0, 120.0, 180.0, 240.0)   # approach samples this far in front of a candidate (chosen)
TERR1_APPROACH_MIN = 2     # known approach samples needed, else the current default line is the reference
TERR1_RISE_W = 1.0         # points per metre the line stands above the approach (to confirm)
TERR1_RISE_CAP_M = 25.0    # rise counted up to this (DeI melee height bonus is full at 25 m: divisor 0.04; to confirm)
TERR1_FRONT_M = 50.0       # downslope: the ground this far in front of the line ...
TERR1_FALL_W = 0.5         # ... points per metre it lies lower, at most STEEP_SLOPE x TERR1_FRONT_M (to confirm)
TERR1_FLANK_W = 3.0        # points per anchored flank (to confirm)
TERR1_FLANK_M = (10.0, 30.0, 50.0)   # obstacle search beyond the line end
TERR1_FLANK_RISE_M = 12.0  # heights only: a flank is anchored when the ground 30 m beyond the line end lies this much
#                            higher or lower than the line end (0.4 rise over run, twai_mapfiles.STEEP_SLOPE)
TERR1_VALLEY_R_M = 100.0   # valley test: the ground this far in front and behind, and 50 m beyond both line ends ...
TERR1_VALLEY_M = 4.0       # ... stands this much higher than the line on both opposite sides (to confirm)
TERR1_VALLEY_W = 8.0       # points off in a valley (to confirm)
TERR1_DIST_W = 1.0         # points off per 100 m of walk (to confirm)
TERR1_MISSILE_W = 0.5      # points per metre of rise times the share of missile units (to confirm)
TERR1_CAV_M = 60.0         # cavalry wing spot this far beyond the line end
TERR1_CAV_SLOPE = 0.2      # a wing is flat below this rise over run (and open: no forest, water, houses; to confirm)
TERR1_CAV_W = 2.0          # points off per wing that is not flat and open, with own cavalry (to confirm)
TERR1_FOE_M = 120.0        # he holds a spot when a known enemy stands this close (TR1 HG_FOE_M)
TERR1_FWD_SHARE = 0.4      # never more than this share of the way towards him forward (TR1: 0.35; to confirm)
TERR1_FORM_S = 30.0        # time to form the line at the spot (chosen)
TERR1_ENGAGE_M = 90.0      # contact: he comes this close (twai_tactics.ENGAGE_DIST)
TERR1_UNSEEN_DIST_M = 500.0  # no enemy known: his line is assumed this far along the bearing (guess, to confirm)
TERR1_BETTER = 3.0         # the plan moves only when the best spot scores this much above the current anchor (to confirm)
TERR1_ALTS = 2             # alternatives in the briefing
TERR1_ALT_SEP_M = 100.0    # an alternative stands at least this far from the best and from the other alternative
TERR1_KEEP_M = 80.0        # the cached choice holds while the base anchor stays this close (TR1 ANCHOR_KEEP_M)
TERR1_FIT_MIN = 6          # map source check: live cells needed ...
TERR1_FIT_RMS_M = 8.0      # ... and the rms of map minus live height at most this (T1 brief threshold)
MISSILE_ROLES = ("missile_inf", "javelin_inf", "artillery")
CAV_ROLES = ("shock_cav", "melee_cav", "missile_cav", "chariot", "elephant")
FOOT_ROLES = ("melee_inf", "spear_inf", "pike_inf", "special")


def _err(tac, e):
    if not tac.__dict__.get("_terr1_err"):
        tac.__dict__["_terr1_err"] = True
        try:
            tac.log("TERR1 error: %s: %s (no terrain advice, plan as before)" % (type(e).__name__, e))
        except Exception:  # noqa
            pass


def _unit(dx, dz):
    n = math.hypot(dx, dz)
    return (dx / n, dz / n) if n > 1e-6 else None


def _brg(v):
    return round(math.degrees(math.atan2(v[0], v[1]))) % 360


# ---------------------------------------------------------------- 1. heights, enemy reference

class LiveOnly:
    """The live heights of a BattleTerrain alone (a map source that failed the fit check is left out)."""
    name = "live"

    def __init__(self, bt):
        self.live = bt.live

    def height(self, x, z):
        return self.live.height(x, z)

    def slope(self, x, z):
        return self.live.slope(x, z)

    def steep(self, x, z):
        s = self.slope(x, z)
        return None if s is None else s >= M.STEEP_SLOPE

    def cliff(self, x, z):
        s = self.slope(x, z)
        return None if s is None else s >= M.CLIFF_SLOPE

    @staticmethod
    def features():
        return False

    @staticmethod
    def passable(x, z):
        return True

    def ground(self, x, z):
        return None

    forest = water = road = house = blocked = ground


def gate(tac):
    """(True, "") with the switch on in a plain field battle (twai_localplan.plain_field), else (False, why)."""
    if not TERR1_ON or not TM.TR1_ON:
        return False, "switch off"
    try:
        import twai_localplan as LP
        return LP.plain_field(tac)
    except Exception:  # noqa
        return False, "battle check failed"


def source(tac):
    """(terrain, text): tac.tr1 when its map source matches the live heights (or no map source), else LiveOnly."""
    bt = TT._ctx(tac)
    if bt is None:
        return None, "no terrain"
    n = bt.live.n
    if bt.src is None:
        return bt, "live unit heights, known only within about %d m of where units stood (%d cells)" % (
            TM.LIVE_R_M, n)
    res = []
    for x, z, h in bt.live.samples():
        m = bt.src.height(x, z)
        if m is not None:
            res.append(m - h)
    label = "game map files" if bt.src.name == "game" else "Claude's preview map"
    if len(res) >= TERR1_FIT_MIN:
        rms = math.sqrt(sum(r * r for r in res) / len(res))
        if rms <= TERR1_FIT_RMS_M:
            return bt, "%s, checked against %d live cells (rms %.1f m)" % (label, len(res), rms)
        why = "rms %.1f m against %d live cells" % (rms, len(res))
    else:
        why = "only %d live cells to check it" % len(res)
    return LiveOnly(bt), "live unit heights (%d cells); %s not used (%s)" % (n, label, why)


def enemy(tac, st):
    """(list of (x, z, walk m/s), kind): visible (with hidden shooters), seen (VIS1 ghosts) or none."""
    foes = [e for e in tac.foes(st) if e.get("kind") != "ship"]
    if foes:
        return [(float(e["x"]), float(e["z"]), FG._walk(tac, e)) for e in foes], "visible"
    try:
        import twai_enemyview as VI
        if VI.VIS1_ON:
            ks = [e for e in VI.known(tac, st) if e.get("kind") != "ship" and (e.get("men") or 0) > 0
                  and not e.get("routing")]
            pts = [(float(e["x"]), float(e["z"]), FG._walk(tac, e)) for e in ks]
        else:
            pts = [(x, z, FG.FACE1_WALK_MPS) for x, z in FG.seen_points(tac, st)]
    except Exception:  # noqa
        pts = []
    return (pts, "seen earlier") if pts else ([], "none")


# ---------------------------------------------------------------- 2. scoring

def _ctx(tac, st, anchor, fwd, roles, bt):
    own = list(tac.own(st))
    by = {u["id"]: u for u in own}
    line = [by[r["unit"]] for r in roles or () if r.get("role") == "line1" and r.get("unit") in by]
    foot = line or [u for u in own if tac.db.role_of(u) in FOOT_ROLES] or own
    mc = TT._cent(TT._p(u) for u in own)
    es, kind = enemy(tac, st)
    ref = TT._cent((e[0], e[1]) for e in es) if es else TT._add(mc, fwd, TERR1_UNSEEN_DIST_M)
    if not es:
        es = [(ref[0], ref[1], FG.FACE1_WALK_MPS)]
    n = float(len(own)) or 1.0
    c = {"own": own, "line": line, "mc": mc, "lc": TT._cent(TT._p(u) for u in foot), "fwd0": fwd, "es": es,
         "kind": kind, "ref": ref, "hw": TT._half_width(line) if line else 60.0, "fav": TT._fav_forest(tac, line),
         "v": min(FG._walk(tac, u) for u in foot) if foot else FG.FACE1_WALK_MPS,
         "mis": sum(1 for u in own if tac.db.role_of(u) in MISSILE_ROLES) / n,
         "cav": any(tac.db.role_of(u) in CAV_ROLES and not tac.is_general(u) for u in own),
         "way": max(1.0, (ref[0] - mc[0]) * fwd[0] + (ref[1] - mc[1]) * fwd[1])}
    c["h0"] = TT._line_height(bt, tuple(anchor), (fwd[1], -fwd[0]), c["hw"])
    if c["h0"] is None:
        hs = [h for h in (bt.height(*TT._p(u)) for u in foot) if h is not None]
        c["h0"] = sum(hs) / len(hs) if hs else None
    return c


def _face(c, q):
    """Facing of a line at q: his centre (visible or seen), else the plan bearing."""
    if c["kind"] != "none":
        f = _unit(c["ref"][0] - q[0], c["ref"][1] - q[1])
        if f is not None:
            return f
    return c["fwd0"]


def _flank(bt, q, lat, fwd, hw, side, fav):
    if bt.features():
        for d in TERR1_FLANK_M:
            k = TT._flank_kind(bt, q, lat, fwd, side * (hw + d), fav)
            if k:
                return k
        return None
    he, ho = bt.height(*TT._add(q, lat, side * hw)), bt.height(*TT._add(q, lat, side * (hw + 30.0)))
    if he is None or ho is None or abs(ho - he) < TERR1_FLANK_RISE_M:
        return None
    return "steep rise" if ho > he else "steep drop"


def _higher(bt, h, a, b):
    ha, hb = bt.height(*a), bt.height(*b)
    return ha is not None and hb is not None and ha - h >= TERR1_VALLEY_M and hb - h >= TERR1_VALLEY_M


def score(tac, bt, c, q, check=True, rej=None):
    """Score dict of a line centred on q (None: rejected; check False: the current anchor, no reject rules).
    rej (MX4 fix): a dict that counts the reject reasons (keys of REJECT)."""
    def no(k):
        if rej is not None:
            rej[k] = rej.get(k, 0) + 1
        return None
    fwd = _face(c, q)
    lat = (fwd[1], -fwd[0])
    hw = c["hw"]
    h = TT._line_height(bt, q, lat, hw)
    if h is None:
        return no("line")
    walk = TT._d(c["lc"], q) if c["lc"] else 0.0
    t_reach = walk / max(0.1, c["v"])
    t_contact = min(max(0.0, TT._d((e[0], e[1]), q) - TERR1_ENGAGE_M) / max(0.1, e[2]) for e in c["es"])
    late = t_reach + TERR1_FORM_S > t_contact
    if check:
        sl = bt.slope(*q)
        if sl is not None and sl >= M.STEEP_SLOPE:
            return no("steep")
        if not TT._line_clear(bt, q, lat, hw, c["fav"]):
            return no("blocked")
        if c["kind"] != "none" and any(TT._d((e[0], e[1]), q) < TERR1_FOE_M for e in c["es"]):
            return no("foe")
        ahead = (q[0] - c["mc"][0]) * c["fwd0"][0] + (q[1] - c["mc"][1]) * c["fwd0"][1]
        if ahead > TERR1_FWD_SHARE * c["way"]:
            return no("forward")
        if late:
            return no("late")
    app = [bt.height(*TT._add(TT._add(q, fwd, d), lat, o)) for d in TERR1_APPROACH_M for o in (-hw / 2, 0.0, hw / 2)]
    app = [a for a in app if a is not None]
    if len(app) >= TERR1_APPROACH_MIN:
        ref_h, app_known = sum(app) / len(app), True
    else:
        ref_h, app_known = c["h0"], False
    rise = 0.0 if ref_h is None else max(-TERR1_RISE_CAP_M, min(TERR1_RISE_CAP_M, h - ref_h))
    hf = bt.height(*TT._add(q, fwd, TERR1_FRONT_M))
    cap = M.STEEP_SLOPE * TERR1_FRONT_M
    fall = None if hf is None else max(-cap, min(cap, h - hf))
    flanks = {s: _flank(bt, q, lat, fwd, hw, s, c["fav"]) for s in (-1, 1)}
    r = TERR1_VALLEY_R_M
    valley = (_higher(bt, h, TT._add(q, fwd, r), TT._add(q, fwd, -r))
              or _higher(bt, h, TT._add(q, lat, hw + r / 2), TT._add(q, lat, -hw - r / 2)))
    bad = []
    if c["cav"]:
        for s in (-1, 1):
            w = TT._add(q, lat, s * (hw + TERR1_CAV_M))
            ws = bt.slope(*w)
            if (ws is not None and ws >= TERR1_CAV_SLOPE) or TT._obstacle(bt, w[0], w[1]):
                bad.append(s)
    mis = TERR1_MISSILE_W * c["mis"] * max(0.0, rise)
    pts = (TERR1_RISE_W * rise + TERR1_FALL_W * (fall or 0.0) + TERR1_FLANK_W * sum(1 for k in flanks.values() if k)
           - (TERR1_VALLEY_W if valley else 0.0) - TERR1_DIST_W * walk / 100.0 + mis - TERR1_CAV_W * len(bad))
    return {"pos": (round(q[0], 1), round(q[1], 1)), "score": round(pts, 1), "h": h, "rise": round(rise, 1),
            "app_known": app_known, "fall": None if fall is None else round(fall, 1), "flanks": flanks,
            "valley": valley, "cav_bad": bad, "mis": round(mis, 1), "walk": round(walk), "t_reach": round(t_reach),
            "t_contact": round(t_contact), "late": late, "face": fwd}


def advise(tac, st, anchor, fwd, roles):
    """Ranked advice for this plan: {"base", "best", "alts", "cur", "src", "kind", "n"} (cached, see module text)."""
    bt, src = source(tac)
    if bt is None or not tac.own(st):
        return None
    c0 = tac.__dict__.get("_terr1")
    if (c0 and c0["srcname"] == bt.name and c0["kind_in"] == enemy(tac, st)[1]
            and TT._d(c0["base"], anchor) < TERR1_KEEP_M):
        return c0
    c = _ctx(tac, st, anchor, fwd, roles, bt)
    out = {"base": tuple(anchor), "srcname": bt.name, "src": src, "kind_in": c["kind"], "kind": c["kind"],
           "cur": score(tac, bt, c, tuple(anchor), check=False), "best": None, "alts": [], "n": 0, "said": None,
           "taken": False, "rej": {}, "known": 0}
    k = int(TERR1_SEARCH_M // TERR1_STEP_M)
    cands = []
    if c["mc"] is not None:
        for i in range(-k, k + 1):
            for j in range(-k, k + 1):
                q = (c["mc"][0] + i * TERR1_STEP_M, c["mc"][1] + j * TERR1_STEP_M)
                if TT._d(q, c["mc"]) > TERR1_SEARCH_M or bt.height(*q) is None:
                    continue
                out["known"] += 1
                s = score(tac, bt, c, q, rej=out["rej"])
                if s is not None:
                    cands.append(s)
    out["n"] = len(cands)
    cands.sort(key=lambda s: (-s["score"], s["walk"]))
    for s in cands:
        if out["best"] is None:
            out["best"] = s
        elif len(out["alts"]) < TERR1_ALTS and all(TT._d(s["pos"], p["pos"]) >= TERR1_ALT_SEP_M
                                                    for p in [out["best"]] + out["alts"]):
            out["alts"].append(s)
    tac.__dict__["_terr1"] = out
    return out


# ---------------------------------------------------------------- 3. uses

def _why(s):
    parts = ["%+.0f m over the %s" % (s["rise"], "approach" if s["app_known"] else "current line")]
    if s["fall"] is not None:
        parts.append("ground %s %.0f m over %d m towards the enemy" % (
            "falls" if s["fall"] >= 0 else "rises", abs(s["fall"]), TERR1_FRONT_M))
    fl = ["%s %s" % ("right" if k > 0 else "left", v) for k, v in sorted(s["flanks"].items()) if v]
    parts.append("flank anchors: " + (", ".join(fl) if fl else "none"))
    if s["valley"]:
        parts.append("in a valley")
    if s["cav_bad"]:
        parts.append("cavalry wing %s not flat or open" % "/".join("right" if k > 0 else "left" for k in s["cav_bad"]))
    if s["mis"] > 0:
        parts.append("missiles gain range (+%.1f)" % s["mis"])
    return parts


REJECT = (("late", "not reached before contact"), ("forward", "too far towards him"),
          ("foe", "an enemy within %d m" % TERR1_FOE_M), ("steep", "steep ground"),
          ("blocked", "forest or impassable ground"), ("line", "line heights unknown"))


def no_spot(a):
    """MX4 fix: the real reason why no position was found (was always "no position with known heights")."""
    if not a.get("known"):
        return "no position with known heights"
    rej = a.get("rej") or {}
    parts = ["%d %s" % (rej[k], t) for k, t in REJECT if rej.get(k)]
    return "no position in reach: %d spots with known heights%s" % (
        a["known"], (", rejected: " + ", ".join(parts)) if parts else "")


def plan_anchor(tac, st, anchor, fwd, posture, roles):
    """Tactician.default_plan hook after TR1: (anchor, fwd) of the plan (module text). Never raises."""
    try:
        ok, why = gate(tac)
        if not ok:
            return anchor, fwd
        a = advise(tac, st, anchor, fwd, roles)
        if a is None:
            return anchor, fwd
        best, cur = a["best"], a["cur"]
        cs = cur["score"] if cur else 0.0
        take = False
        if best is None:
            what = "%s (%s)" % (no_spot(a), a["src"])
        elif not TERR1_PLAN_ON:
            what = "plan switch off"
        elif posture != "defend":
            what = "posture %s has no hold phase (advice only)" % posture
        elif TT._d(best["pos"], anchor) < TERR1_STEP_M:
            what = "the current anchor is the best spot"
        elif cur and cur["late"]:
            take, what = True, "defend, the current anchor is out of reach before contact"
        elif best["score"] < cs + TERR1_BETTER:
            what = "not clearly better (%.1f against %.1f)" % (best["score"], cs)
        else:
            take, what = True, "defend"
        a["taken"] = take
        key = (best["pos"] if best else None, take, what.split(" (")[0])
        if a.get("said") != key:
            a["said"] = key
            if best is None:
                tac.log("TERR1: plan keeps the anchor (%.0f, %.0f): %s" % (anchor[0], anchor[1], what))
            else:
                tac.log("TERR1: %s (%.0f, %.0f) -> best (%.0f, %.0f) score %.1f (current %.1f): %s; reachable in %d s, "
                        "contact in about %d s%s; %s [%s; %d candidates, %d alternatives]" % (
                            "plan anchor" if take else "plan keeps its anchor", anchor[0], anchor[1],
                            best["pos"][0], best["pos"][1], best["score"], cs, ", ".join(_why(best)),
                            best["t_reach"], best["t_contact"], "" if a["kind"] != "none" else " (guess, no enemy seen)",
                            what, a["src"], a["n"], len(a["alts"])))
        if take:
            return best["pos"], best["face"]
    except Exception as e:  # noqa
        _err(tac, e)
    return anchor, fwd


def brief_lines(tac, st):
    """START PLAN DATA block TERRAIN ADVICE for Claude (levels 2 and 3), [] when there is nothing to say."""
    try:
        if not gate(tac)[0]:
            return []
        tac.default_plan(st)   # fills the advice of this plan (cached)
        a = tac.__dict__.get("_terr1")
        if not a:
            return []
        out = ["", "TERRAIN ADVICE (TERR1, scored from the known heights: %s; a choice for your anchor, face his "
               "centre):" % a["src"]]
        if a["best"] is None:
            out.append("- %s; keep the line where it is" % no_spot(a))
            return out
        guess = "" if a["kind"] != "none" else ", no enemy seen: contact time a guess"
        for tag, s in [("best position", a["best"])] + [("alternative", s) for s in a["alts"]]:
            out.append("- %s (%.0f, %.0f): %s, reachable in %d s (contact in about %d s%s), face bearing %d, score "
                       "%.1f" % (tag, s["pos"][0], s["pos"][1], ", ".join(_why(s)), s["t_reach"], s["t_contact"],
                                 guess, _brg(s["face"]), s["score"]))
        cur = a["cur"]
        if a.get("taken"):
            out.append("- the default plan (until your answer) already stands on the best position")
        else:
            out.append("- the current default anchor (%.0f, %.0f)%s" % (
                a["base"][0], a["base"][1], (": %s, score %.1f" % (", ".join(_why(cur)), cur["score"])) if cur
                else ": heights unknown there"))
        return out
    except Exception as e:  # noqa
        _err(tac, e)
        return []
