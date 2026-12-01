"""twai_javgeneral.py - JG1 (owner rule cavalry.19, 24.11.): javelin riders hunt his general when reachable and safe.

Owner (24.11.): missile cavalry goes for the player's general at the start of a field battle when he is within reach,
when he rides forward and also when he hides behind his own lines (ride round his army, shoot him from behind). Always
after a calculation: his cavalry (speed, strength, distance, free or bound) against the cover of the own riders and the
own general; a suicide ride does not go. All levels (easy without Claude, normal and hard with Claude), field-like
battles only. Game test 20261124_202720 (easy, lost): A1.5 charged spears and pikes (HC1), SV2 aborted, ESC1 "cannot
escape E1.1", A1.5 broke under the player's general E1.1 (a free shock rider as fast as it).

1. Who: own riders with role missile_cav (tac.eff_role, so not with the ammunition spent), ammunition unknown or above
   0, not the general, not routing, men share CH1_MEN_MIN or more, not wavering (H1 level SR1_WAVER_LEVEL), not in melee
   (NR.touching), not the plan escort, not withdrawn, hands off or retreating. A Claude or local directive
   (tac.directives, group "Claude:"), a plan task or PT1 lock ("Plan:", twai_arbclaim.pt1_locked) and every job of
   another writer win: JG1 takes a rider only out of a role default group (twai_arbiter class "role": TAKE owners), out
   of a CH1 wait (CH1 itself leaves a javelin fire attack alone) or out of its own hunt, never from a CMD4 member, and
   only when twai_arbclaim.may_take("JG1") allows (SV1/SV2 evades, ESC1, F3/FE1 gangs and exits keep the rider).
2. When: field-like battle (twai_command.field, as CMD1 to CMD9; not a settlement map or kind, not a sally, no ships),
   not in the deployment, not hopeless, no endgame. Phases form and advance with posture attack (field.5: the
   defender does not attack, so not in hold or a defend form); in engage, any posture, new hunts only for
   JG1_ENGAGE_S after it began, a running hunt goes on. His general (tac.is_general, the
   x1.1 unit first) visible, alive, not routing and not in contact with an own unit (bound: the line has him, javelins
   would hit own men). In engage an unanswered CMD3 request (tac.board msgs) at least JG1_REQ_S old blocks and ends
   hunts: the riders are needed there.
3. Reach (pure `route`): a shooting spot at the rider's keep range (CMD4 _keep_range: 0.8 times the range; else
   JG1_SPOT_M) from him, not within JG1_FRONT_M in front of an enemy spear or pike unit and no other enemy within the
   keep range of it (the executor's keep range reflex backs off from the NEAREST enemy). Straight: the fire attack
   rides at him and stops at the keep range, so the spot is that stop point and the ride keeps the keep range from
   his other units. Else round one end of his foot line to a spot, rear first, then the sides, then the front (ANGLES
   off his facing), with the hammer's arc (_hammer_route): FLANK_OUT past the end, FLANK_REAR in front of and behind
   his line; the move legs keep FE1_LANE_M from every enemy, pushed outward in 45 m steps (as Tactician.clear_path),
   the last leg the keep range. The shortest path wins. Reachable when it takes at most FE1_HUNT_REACH_S at
   speed_run.
4. Safety (pure `judge`): the rider's track = the turn loss (GE3 times, as ESC1.loss), the path at speed_run,
   JG1_SHOOT_S at the spot, a 180 deg turn and the run to the nearest own safety (ESC1.safety: own spears not in
   contact, free own shock or melee riders), else the own army centre. Threats: his free riders (rider by CH1, men
   share, no NR.CHASE_SKIP role, not in contact with an own unit, as ESC1 and tac.is_free_cav), the general included.
   A threat is harmless only when the rider is much faster (speed_run NR_FASTER times its speed_run, the NR1 and ESC1
   rule 4 value): a rider that stands and shoots loses its turn and start, and every rider charges faster than any
   rider runs (json speed_charge, executor Z15b). Game test 202720: E1.1 ran 6.5 against A1.5's 7.0 and still caught
   it on its turn. Any other threat catches the rider at the first time t when the rider is outside own safety
   (ESC1_SAFE_M) and
   d(rider at t, threat now) - CONTACT <= its speed * t (it reacts at once and rides the shortest way, ESC1.forecast on
   the whole track). No catch: escape ok. Else the cover: the rider, the own free riders and the mounted general that
   reach the first catch point by its time + CH1_BOUND_S, scored as CMD4 (twai_cmdcav.value: twai_gangpower full score,
   no javelin cap) against the catching threats. The hunt goes when that ratio reaches CMD4_SOLO_R without the general
   or CMD4_GEN_R with him; else it is a suicide ride: no hunt.
5. Order: path straight: "JG1 hunt <id> <gen>" attack on him with keep_range_m (the SK1 fire mode: added to
   st["sv1_skirm"], out of st["sv2_contact"]), run; else a free move to the next waypoint facing him, run. The side of
   a running hunt is kept (tac._jg1); waypoints drop once passed. The check runs every tick on the rest of the track: a
   failed check, a lost rider or target ends the hunt ("JG1: hunt ends"), the rider is back in its normal role, a new
   hunt only after JG1_COOL_S. Fix GH2 30.11.: a hunt started with cover keeps the start's cover members as its basis
   (need of the start, keeps down to need - JG1_KEEP_D) and holds JG1_HOLD_S against a cover dip.
6. Level easy (LV1): sit_check(sit, uid) runs the same route and judge on the plain situation dict of
   twai_localplan.situation (unit "pos", "speed", "class"; no melee at the start). It says ok only when no threat
   catches the rider: the dict has no gangpower score (power counts the cost and overrates javelin riders) and the
   places change before contact, so a ride that needs cover keeps the old task. twai_localplan.decide leaves the
   javelin rider without a start task when it says ok (JG1 drives and re-checks it live), else the old missiles-first
   task. Without speeds (LV3 corpus) it answers None.
Hook: Tactician.step after IR1, before WR1 and ESC1 (CH1 judged before; WR1, ESC1, ARB0 and CMD1 see the hunt after).
Logs "JG1: A1.5 hunts the general E1.1 (...)", "JG1: no hunt for ... (...)", "JG1: hunt ends (...)". Switch JG1_ON.
Never raises ("JG1 error: ..." once per battle, the groups stay as they were). No import of twai_tactics.
"""
import math
import sys

JG1_ON = True              # owner 24.11. (cavalry.19, new switches on); False = the groups exactly as before
JG1_SPOT_M = 70.0          # owner/brief: the rider throws from about 70 m (when its keep range is unknown)
JG1_SHOOT_S = 10.0         # guessed: seconds at the spot for the first volleys before the way back
JG1_ENGAGE_S = 60          # guessed: "early engage": new hunts this long after the engage phase began
JG1_REQ_S = 10             # guessed: an unanswered CMD3 request this old (s) needs the riders (engage)
JG1_COOL_S = 15            # guessed: after a hunt ends the rider starts no new one for this long (no flicker)
JG1_FRONT_M = 60.0         # guessed: a spot this close in front of an enemy spear or pike unit is no spot
JG1_PUSH_M = 45.0          # Tactician.clear_path step: a blocked leg's waypoint moves outward this far, 4 times
JG1_SAY_S = 30             # one "no hunt" line per rider and reason at most this often
ANGLES = (180, 135, -135, 90, -90, 45, -45, 0)   # spot directions, degrees off his facing: rear first
PHASES = ("form", "advance", "hold")   # start phases; "hold" (defend posture) since the owner answer 25.11.
JG1_DEFEND_ON = True       # owner 25.11.: the hunt on his general also starts in the defend posture (off: field.5 as before)
JG1_HOLD_S = 15            # GH2 30.11. (chosen by us): a hunt started with cover holds this long against a cover dip
JG1_KEEP_D = 0.3           # GH2 30.11. (chosen by us, as CMD4_KEEP_D): a running hunt keeps on down to its need minus this
TAKE = ("hammer", "hunt", "missiles", "flank", "line", "reserve", "others")   # role default owners (twai_arbiter)
SPEARS = ("spear", "pike", "hoplite", "phalanx")   # sit class words of a spear or pike front
PREFIX = "JG1 hunt "
SRC = "JG1"


# ---------------------------------------------------------------- small helpers
def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _val(mod, name, default):
    try:
        v = getattr(_mod(mod), name)
        return default if v is None else v
    except Exception:  # noqa: BLE001
        return default


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _unit(vx, vz):
    L = math.hypot(vx, vz)
    return (vx / L, vz / L) if L > 1e-9 else (0.0, 0.0)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _seg_d(p, a, b):
    ax, az = b[0] - a[0], b[1] - a[1]
    L2 = ax * ax + az * az
    if L2 <= 1e-9:
        return _d(p, a)
    k = max(0.0, min(1.0, ((p[0] - a[0]) * ax + (p[1] - a[1]) * az) / L2))
    return math.hypot(p[0] - a[0] - k * ax, p[1] - a[1] - k * az)


def _face(bearing):
    b = math.radians(float(bearing))
    return (math.sin(b), math.cos(b))


def _brg(v):
    return math.degrees(math.atan2(v[0], v[1]))


def _r(v):
    return "%.1f" % v if v is not None and v != float("inf") else "-"


def params():
    """The shared values (read from their modules, so a change there reaches JG1)."""
    return {"contact": _val("twai_tactics", "CONTACT", 25.0), "lane": _val("twai_farfoes", "FE1_LANE_M", 40.0),
            "reach": _val("twai_farfoes", "FE1_HUNT_REACH_S", 90.0), "out": _val("twai_tactics", "FLANK_OUT", 120.0),
            "rear": _val("twai_tactics", "FLANK_REAR", 70.0), "safe_m": _val("twai_escape", "ESC1_SAFE_M", 50.0),
            "step": _val("twai_escape", "ESC1_STEP_S", 0.5), "much": _val("twai_noretreat", "NR_FASTER", 1.4),
            "turn": _val("twai_genguard", "GE3_TURN_S", 1.5), "start": _val("twai_genguard", "GE3_START_S", 1.0),
            "bound": _val("twai_cavhold", "CH1_BOUND_S", 10.0), "solo": _val("twai_cmdcav", "CMD4_SOLO_R", 1.5),
            "gen": _val("twai_cmdcav", "CMD4_GEN_R", 2.0), "spot": JG1_SPOT_M, "shoot": JG1_SHOOT_S,
            "front": JG1_FRONT_M}


# ---------------------------------------------------------------- pure core: route
def _clear(a, b, blk, lane):
    return not any(_seg_d(q, a, b) < lane for q in blk)


def _push(a, b, blk, out, lane):
    """b moved along out in JG1_PUSH_M steps until the leg a-b is clear (as Tactician.clear_path), or None."""
    for _ in range(5):
        if _clear(a, b, blk, lane):
            return b
        b = (b[0] + out[0] * JG1_PUSH_M, b[1] + out[1] * JG1_PUSH_M)
    return None


def _spot_ok(s, foes, rad, p):
    """No other enemy within rad of the spot (the executor's keep range reflex backs off from the NEAREST enemy) and
    not within JG1_FRONT_M in front of a spear or pike unit."""
    if any(_d(s, e["pos"]) < rad for e in foes):
        return False
    return not any(e.get("front") and _d(s, e["pos"]) < p["front"] + 0.5 * (e.get("width") or 0.0)
                   and _dot((s[0] - e["pos"][0], s[1] - e["pos"][1]), e["front"]) > 0 for e in foes)


def _spots(gen, foes, fwd, rad, p):
    """[(spot, angle index)] free shooting spots rad from the general, rear first."""
    g = gen["pos"]
    f = gen.get("facing") or (-fwd[0], -fwd[1])
    b0, out = _brg(f), []
    for k, a in enumerate(ANGLES):
        s = _face(b0 + a)
        s = (g[0] + s[0] * rad, g[1] + s[1] * rad)
        if _spot_ok(s, foes, rad, p):
            out.append((s, k))
    return out


def _line(foes, fwd):
    """(centre, lateral axis, {side: lateral end}) of his foot line, or None without foot. FX2: foot marked "far"
    (check(): not in HS1's line_body, far or rallied) is no line end, unless that leaves no foot."""
    body = [e for e in foes if not e.get("rider")]
    body = [e for e in body if not e.get("far")] or body
    if not body:
        return None
    c = (sum(e["pos"][0] for e in body) / len(body), sum(e["pos"][1] for e in body) / len(body))
    lat = (fwd[1], -fwd[0])
    ends = {}
    for s in (-1, 1):
        ends[s] = max(s * _dot((e["pos"][0] - c[0], e["pos"][1] - c[1]), lat) + 0.5 * (e.get("width") or 40.0)
                      for e in body)
    return c, lat, ends


def _round(r, spot, line, s, blk, oth, rad, fwd, p):
    """Path [r, ..., spot] round end s of his line (the hammer's arc), or None when a leg stays blocked: the move legs
    keep FE1_LANE_M from every enemy, the last (fire) leg keeps rad from his other units."""
    c, lat, ends = line
    ext = ends[s] + p["out"]
    xo = (c[0] + lat[0] * s * ext, c[1] + lat[1] * s * ext)
    rd = _dot((r[0] - c[0], r[1] - c[1]), fwd)
    pts = [r]
    if rd < 0 and s * _dot((r[0] - c[0], r[1] - c[1]), lat) < ends[s] + 0.5 * p["out"]:
        pts.append((xo[0] - fwd[0] * p["rear"], xo[1] - fwd[1] * p["rear"]))   # outwards, in front of his line
    if _dot((spot[0] - c[0], spot[1] - c[1]), fwd) > 0 and rd < p["rear"]:
        pts.append((xo[0] + fwd[0] * p["rear"], xo[1] + fwd[1] * p["rear"]))   # past the end, behind his line
    out = (lat[0] * s, lat[1] * s)
    for i in range(1, len(pts)):
        q = _push(pts[i - 1], pts[i], blk, out, p["lane"])
        if q is None:
            return None
        pts[i] = q
    if not _clear(pts[-1], spot, oth, rad):
        return None
    return pts + [spot]


def _len(path):
    return sum(_d(a, b) for a, b in zip(path, path[1:]))


def route(rider, gen, foes, fwd, rad, p, side=None):
    """Pure. The shortest way of the rider to a shooting spot rad from the general: (path, how, spot) with how
    "direct" or "round his left|right", or (None, why, None). rider/gen {"pos"} (gen may carry "facing"); foes: his
    other units [{"pos", "width", "rider", "front": facing or None}] (no routers); fwd: own army towards his;
    side: keep this end of his line (a running hunt).
    Direct: the fire attack rides straight at him and stops rad off (the executor's keep range), so the spot is that
    stop point and the ride to it keeps rad from his other units. Else round his line to a free spot, rear first."""
    r, g = rider["pos"], gen["pos"]
    oth = [e["pos"] for e in foes]
    blk = oth + [g]
    u = _unit(r[0] - g[0], r[1] - g[1])
    stop = (g[0] + u[0] * rad, g[1] + u[1] * rad)
    if _d(r, g) > rad and _spot_ok(stop, foes, rad, p) and _clear(r, stop, oth, rad):
        return [r, stop], "direct", stop
    if _d(r, g) <= rad and _spot_ok(r, foes, rad, p):
        return [r, r], "direct", r   # already in range, nobody else near: shoot from here
    spots = _spots(gen, foes, fwd, rad, p)
    if not spots:
        return None, "no free spot near him", None
    line, best = _line(foes, fwd), None
    if line is None:
        return None, "no way to him", None
    for spot, k in spots:
        for s in ((side,) if side in (-1, 1) else (-1, 1)):
            pa = _round(r, spot, line, s, blk, oth, rad, fwd, p)
            if pa is None:
                continue
            key = (_len(pa), k)
            if best is None or key < best[0]:
                best = (key, pa, "round his %s" % ("left" if s < 0 else "right"), spot)
    if best is None:
        return None, "no way to him (his line blocks both ends)", None
    return best[1], best[2], best[3]


# ---------------------------------------------------------------- pure core: safety
def frames(path, vr, t0, home, p):
    """[(t, point)] key frames of the hunt: t0 lost, the path at vr, JG1_SHOOT_S at the spot, a 180 deg turn, the run
    home at vr. Returns (frames, time at the spot)."""
    fr, t = [(0.0, path[0]), (t0, path[0])], t0
    for a, b in zip(path, path[1:]):
        t += _d(a, b) / vr
        fr.append((t, b))
    t_spot = t
    t += p["shoot"]
    fr.append((t, path[-1]))
    if home is not None:
        t += p["turn"]
        fr.append((t, path[-1]))
        t += _d(path[-1], home) / vr
        fr.append((t, home))
    return fr, t_spot


def _at(fr, t):
    for (ta, a), (tb, b) in zip(fr, fr[1:]):
        if t <= tb:
            k = 0.0 if tb - ta <= 1e-9 else max(0.0, min(1.0, (t - ta) / (tb - ta)))
            return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
    return fr[-1][1]


def catch(fr, q, v, safe, p):
    """(t, point) of the first time a pursuer at q with speed v can touch the rider on its track (outside own
    safety), or None (ESC1.forecast over the whole track)."""
    t, end = 0.0, fr[-1][0]
    while t <= end + 1e-9:
        r = _at(fr, t)
        if not any(_d(r, s) <= p["safe_m"] for s in safe) and _d(r, q) - p["contact"] <= v * t:
            return t, r
        t += p["step"]
    return None


def judge(rider, threats, path, home, safe, p):
    """Pure. (danger, frames, t_spot): danger = [(threat, t, point)] of the threats that catch the rider on its track,
    first catch first. rider {"speed", "t0"}; threats [{"id", "pos", "speed"}] (speed_run; unknown: as fast as the
    rider); safe: own safety points (the rider is safe within ESC1_SAFE_M of one)."""
    vr = float(rider["speed"])
    fr, t_spot = frames(path, vr, float(rider.get("t0") or 0.0), home, p)
    danger = []
    for e in threats:
        ve = float(e.get("speed") or vr)
        if vr >= ve * p["much"]:
            continue   # the rider is much faster (NR_FASTER): it gets away even after its turn (NR1, ESC1 rule 4)
        c = catch(fr, e["pos"], ve, safe, p)
        if c is not None:
            danger.append((e, c[0], c[1]))
    danger.sort(key=lambda x: (x[1], x[0]["id"]))
    return danger, fr, t_spot


def team(cands, at, t, p):
    """The cover candidates [{"pos", "speed"}] that reach the point at by the time t + CH1_BOUND_S."""
    return [m for m in cands if m.get("speed") and _d(m["pos"], at) / float(m["speed"]) <= t + p["bound"]]


def verdict(danger, ratio, with_gen, p):
    """(go, need): no catching threat, or the cover ratio reaches CMD4_SOLO_R (CMD4_GEN_R with the general)."""
    need = p["gen"] if with_gen else p["solo"]
    return (not danger) or (ratio is not None and ratio >= need), need


def _home(safe, spot, centre):
    return min(safe, key=lambda s: _d(s, spot)) if safe else centre


def why_text(rider_id, gid, how, spot, threats, rpos, danger, ratio, need):
    """The log text of a decision."""
    near = ", ".join("%s %d m" % (e["id"], _d(e["pos"], rpos)) for e in threats) or "none"
    esc = "escape ok" if not danger else "%s catches it in %.0f s" % (danger[0][0]["id"], danger[0][1])
    cov = "" if not danger else ", cover ratio %s (need %.1f)" % (_r(ratio), need)
    sp = "" if spot is None else ", spot (%.0f, %.0f)" % spot
    return "%s on %s: path %s%s, his free riders %s, %s%s" % (rider_id, gid, how, sp, near, esc, cov)


# ---------------------------------------------------------------- level easy: the same check on the situation dict
def _sit_rider(u):
    c = str(u.get("class") or "")
    return u.get("arm") in ("cavalry", "generals") and c not in ("elephant",) and "inf" not in c \
        and "phalanx" not in c and "artillery" not in c


def _sit_front(e, facing, own_c):
    c = str(e.get("class") or "").lower()
    if not (e.get("pike") or e.get("block") or any(w in c for w in SPEARS)) or "cav" in c:
        return None
    if facing.get(e["id"]) != "faces you" or not e.get("pos"):
        return None
    return _unit(own_c[0] - e["pos"][0], own_c[1] - e["pos"][1])


def sit_check(sit, uid):
    """Pure (LV1). {"ok": True | False | None, "why"} for own javelin rider uid on his general with the plain
    situation dict of twai_localplan.situation; None when data are missing (no speed or position: LV3 corpus)."""
    try:
        return _sit_check(sit, uid)
    except Exception as e:  # noqa: BLE001
        return {"ok": None, "why": "JG1 check error %s: %s" % (type(e).__name__, e)}


def _sit_check(sit, uid):
    if not JG1_ON:
        return {"ok": False, "why": "JG1 off"}
    p = params()
    own = {u["id"]: u for u in sit.get("own") or []}
    his = {e["id"]: e for e in sit.get("his") or []}
    eg = (sit.get("enemy_general") or {}).get("unit")
    u, gen = own.get(uid), his.get(eg)
    if u is None or gen is None:
        return {"ok": None, "why": "no rider or no enemy general"}
    if not u.get("pos") or not gen.get("pos") or not u.get("speed"):
        return {"ok": None, "why": "no position or speed"}
    if u.get("ammo") is not None and u["ammo"] <= 0:
        return {"ok": False, "why": "no ammunition"}
    ow = [x for x in own.values() if x.get("pos")]
    hw = [x for x in his.values() if x.get("pos")]
    oc = (sum(x["pos"][0] for x in ow) / len(ow), sum(x["pos"][1] for x in ow) / len(ow))
    hc = (sum(x["pos"][0] for x in hw) / len(hw), sum(x["pos"][1] for x in hw) / len(hw))
    fwd = _unit(hc[0] - oc[0], hc[1] - oc[1])
    if fwd == (0.0, 0.0):
        return {"ok": None, "why": "no front"}
    facing = sit.get("enemy_facing") or {}
    foes = [{"id": e["id"], "pos": tuple(e["pos"]), "width": None, "rider": _sit_rider(e),
             "front": _sit_front(e, facing, oc)} for e in hw if e["id"] != gen["id"] and not e.get("routing")]
    gv = {"pos": tuple(gen["pos"])}
    if facing.get(gen["id"]) == "faces you":
        gv["facing"] = _unit(oc[0] - gen["pos"][0], oc[1] - gen["pos"][1])
    rpos = tuple(u["pos"])
    path, how, spot = route({"pos": rpos}, gv, foes, fwd, p["spot"], p)
    if path is None:
        return {"ok": False, "why": how}
    vr = float(u["speed"])
    if _len(path) / vr > p["reach"]:
        return {"ok": False, "why": "out of reach (%.0f s)" % (_len(path) / vr)}
    bound = set(x for e in hw for x in (e.get("melee_with") or ()))
    thr = [{"id": e["id"], "pos": tuple(e["pos"]), "speed": e.get("speed"), "power": e.get("power")}
           for e in hw if _sit_rider(e) and e.get("class") != "missile_cav" and e["id"] not in bound
           and not e.get("melee_with")]
    safe = [tuple(x["pos"]) for x in ow if x["id"] != uid and not x.get("general")
            and (_sit_front(x, {x["id"]: "faces you"}, hc) is not None
                 or x.get("class") in ("shock_cav", "melee_cav"))]
    danger, fr, _t = judge({"speed": vr, "t0": p["start"]}, thr, path, _home(safe, spot, oc), safe, p)
    # No cover at plan time: the plain dict has no gangpower score (power counts the cost, which overrates javelin
    # riders: Rome 5 vs Epirus 4 gave A1.5 + A1.1 2.0 against E1.1), and the places change before contact. A ride
    # that needs cover keeps the old task; the live check judges cover for riders without a task.
    text = why_text(uid, gen["id"], how, spot, thr, rpos, danger, None, p["solo"])
    if danger:
        text = text.split(", cover ratio")[0] + ", cover is judged live only"
    return {"ok": not danger, "why": text, "path": path, "spot": spot}


# ---------------------------------------------------------------- live: state and gates
def _mem(tac, now):
    m = tac.__dict__.get("_jg1")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # new battle: time went backwards
        m = tac.__dict__["_jg1"] = {"tick": None, "hunts": {}, "cool": {}, "said": {}, "err": False}
    m["tick"] = now
    return m


def _say(tac, m, key, now, text):
    last = m["said"].get(key)
    if last is not None and 0 <= now - last < JG1_SAY_S:
        return
    m["said"][key] = now
    tac.log(text)


def gate(tac, st):
    """(True, "") when JG1 may act in this battle and tick, else (False, why)."""
    if st.get("phase") == "deploy" or getattr(tac, "phase", None) == "deploy":
        return False, "deployment"
    b = getattr(tac, "battle", None) or {}
    sally = b.get("sally") and not _mod("twai_battlefield").open_sally(b)   # SO1b: a sally on open ground is a field
    if b.get("kind") == "settlement" or sally or getattr(tac, "city", None) is not None:
        return False, "settlement or sally"
    if any(u.get("kind") == "ship" for u in st.get("units") or ()):
        return False, "sea battle"
    if not _mod("twai_command").field(tac):
        return False, "siege or sea battle"
    if getattr(tac, "hopeless", False) or getattr(tac, "endgame", None):
        return False, "hopeless or endgame"
    return True, ""


def _his_general(tac, foes):
    gs = [e for e in foes if tac.is_general(e) and not e.get("routing") and e.get("visible") is not False
          and (e.get("men") or 0) > 0]
    return next((e for e in gs if e["id"].endswith("1.1")), None) or (gs[0] if gs else None)


def _phase(tac, now, running):
    ph = getattr(tac, "phase", None)
    if ph in PHASES:
        if ph == "hold" and not JG1_DEFEND_ON:
            return "phase hold (defend posture, JG1_DEFEND_ON off)"
        if not JG1_DEFEND_ON and ((getattr(tac, "plan", None) or {}).get("posture") or "attack") != "attack":
            return "defend posture (field.5: the defender does not attack before contact)"
        return None
    if ph == "engage":
        since = getattr(tac, "phase_since", None) or 0
        return None if running or now - since <= JG1_ENGAGE_S else "engage for %d s" % (now - since)
    return "phase %s" % ph


def _request(tac):
    """The unit of an unanswered CMD3 request at least JG1_REQ_S old, else None."""
    msgs = (getattr(tac, "board", None) or {}).get("msgs") or {}
    for r in msgs.get("requests") or ():
        if not r.get("answered") and (r.get("age") or 0) >= JG1_REQ_S:
            return r.get("unit") or "?"
    return None


def _level(tac, uid):
    f = getattr(getattr(tac, "h1", None), "level", None)
    try:
        return f(uid) if f else None
    except Exception:  # noqa: BLE001
        return None


def _group(groups, uid):
    return next((g for g in groups if uid in (g.get("units") or ())), None)


def rider_block(tac, st, u, g, foes, now):
    """None when JG1 may use own rider u (its group g this tick), else the reason (rule 1)."""
    uid, CH = u["id"], _mod("twai_cavhold")
    if tac.is_general(u) or u.get("routing") or tac.eff_role(u) != "missile_cav":
        return "no javelin rider"
    try:
        if u.get("ammo") is not None and float(u["ammo"]) <= 0:
            return "no ammunition"
    except (TypeError, ValueError):
        pass
    if not CH._share_ok(tac, u):
        return "worn"
    lv = _level(tac, uid)
    if lv is not None and lv >= _val("twai_spearring", "SR1_WAVER_LEVEL", 4.0):
        return "wavering"
    if _mod("twai_noretreat").touching(u, foes):
        return "in melee"
    if uid == (getattr(tac, "plan", None) or {}).get("escort"):
        return "the escort"
    for k in ("withdrawn", "hands_off", "retreating"):
        if uid in (getattr(tac, k, None) or ()):
            return k.replace("_", " ")
    if uid in (getattr(tac, "directives", None) or {}):
        return "a directive"
    AC = _mod("twai_arbclaim")
    if AC.pt1_locked(tac, uid, st):
        return "a plan task"
    name = str((g or {}).get("name") or "others")
    if _mod("twai_cmdcav").member(tac, uid, now):
        return "the CMD4 group"
    own, _cls = _mod("twai_arbiter").owner_of(name)
    if not (own == SRC or own in TAKE or (name.startswith("CH1 ") and name.endswith(" waits"))):
        return "job %s" % name
    if not AC.may_take(tac, uid, SRC, now, log=True):
        return "claim"
    return None


# ---------------------------------------------------------------- live: views for the pure core
def _foe_view(tac, e):
    db = tac.db.get(e["type"]) or {}
    r = tac.db.role_of(e)
    rider = _mod("twai_cavhold").rider(tac, e)
    front = None
    if not rider and _mod("twai_tactics").is_spear(db, r) and e.get("bearing") is not None:
        front = _face(e["bearing"])
    return {"id": e["id"], "pos": _p(e), "width": e.get("width"), "rider": rider, "front": front}


def _threats(tac, own, foes):
    """His free riders: rider (CH1), men share, no NR.CHASE_SKIP role, not in contact with an own unit."""
    CH, NR, ESC = _mod("twai_cavhold"), _mod("twai_noretreat"), _mod("twai_escape")
    out = []
    for e in foes:
        if e.get("routing") or not CH.rider(tac, e) or not CH._share_ok(tac, e) or tac.contacts(e, own):
            continue
        if tac.db.role_of(e) in NR.CHASE_SKIP and not _mod("twai_cavrisk").threat_rider(tac, e):   # CAV2: his
            continue                                                                           # missile cav counts
        out.append({"id": e["id"], "pos": _p(e), "speed": ESC.speed(tac, e), "u": e})
    return out


def _cover(tac, st, u, own, foes, danger, p, fixed=None, direct=False):
    """(ratio, with general, member ids) of the CMD4 score of the rider and the own free riders and mounted general that
    reach the first catch point in time, against the catching threats. fixed (GH2 30.11.): the member ids of a running
    hunt's start check, still free: the same basis as the start (the catch point moves with the rider, so a live team
    lost the general within seconds: start at 2.1 with him, end at 1.1 without him, 10 times in game test 000308)."""
    CH, ESC, NR = _mod("twai_cavhold"), _mod("twai_escape"), _mod("twai_noretreat")
    cands = []
    for m in own:
        if m["id"] == u["id"] or m.get("routing") or not CH.rider(tac, m) or not CH._share_ok(tac, m) \
                or NR.touching(m, foes):
            continue
        cands.append({"pos": _p(m), "speed": ESC.speed(tac, m), "u": m})
    c0, f0 = cands, fixed
    cands, fixed = _mod("twai_cavrisk").cover_cands(tac, u, (_his_general(tac, foes) or {}).get("id"), cands,
                                                    fixed)   # CAV2: only riders ordered along, no general left behind
    cands, fixed = _mod("twai_huntchain").cover_gen(tac, c0, f0, cands, fixed, direct)   # GH5: a free general rides
    if fixed is not None:
        tm = [u] + [x["u"] for x in cands if x["u"]["id"] in fixed]
    else:
        tm = [u] + [x["u"] for x in team(cands, danger[0][2], danger[0][1], p)]
    ctx = CH.Ctx(tac, st)
    r = _mod("twai_cmdcav").value(ctx, tm, [d[0]["u"] for d in danger])
    return r, any(tac.is_general(m) for m in tm), [m["id"] for m in tm]


def _keep(tac, st, u):
    try:
        return float(_mod("twai_cmdcav")._keep_range(tac, st, u))
    except Exception:  # noqa: BLE001
        return JG1_SPOT_M


def _far(tac, st, foes, others):
    """FX2 (DUP1): marks foot outside twai_hammerside.line_body "far" (no line end for _line). Only with HS1_ON."""
    HS = _mod("twai_hammerside")
    if not HS.HS1_ON:
        return
    ids = {o["id"] for o in others if not o.get("rider")}
    body = [e for e in foes if e["id"] in ids]
    keep = {e["id"] for e in HS.line_body(tac, st, body)}
    for o in others:
        if o["id"] in ids and o["id"] not in keep:
            o["far"] = True


def check(tac, st, u, gen, own, foes, p, side=None, hunt=None, info=None):
    """Live check for rider u on the general: (go, why, path, how, spot, side). hunt: the running hunt (GH2: its cover
    ids are the basis, its need minus JG1_KEEP_D the keep line); info (dict) gets "cover" (the member ids or None)."""
    ESC = _mod("twai_escape")
    fwd, _lat = tac.axes()
    others = [_foe_view(tac, e) for e in foes if e["id"] != gen["id"] and not e.get("routing")]
    _far(tac, st, foes, others)   # FX2: HS1's line body: far or rallied foot is no end of the arc's line
    gv = {"pos": _p(gen)}
    if gen.get("bearing") is not None:
        gv["facing"] = _face(gen["bearing"])
    rad = _keep(tac, st, u)
    path, how, spot = route({"pos": _p(u)}, gv, others, fwd, rad, p, side)
    if path is None:
        return False, how, None, how, None, side
    vr = ESC.speed(tac, u)
    if not vr:
        return False, "speed unknown", None, how, spot, side
    if _len(path) / vr > p["reach"]:
        return False, "out of reach (%.0f s)" % (_len(path) / vr), None, how, spot, side
    thr = _threats(tac, own, foes)
    thr += _threats(tac, own, _mod("twai_fullarmy").hidden_riders(   # ARMY1: his hidden riders help his general
        tac, st, _p(gen), lambda e: _mod("twai_cavhold").rider(tac, e), foes))
    safe =[q for q, _i in ESC.safety(tac, st, u, foes, own)]
    body = [x for x in own if x["id"] != u["id"]]
    centre = (sum(x["x"] for x in body) / len(body), sum(x["z"] for x in body) / len(body)) if body \
        else tuple(tac.anchor)
    danger, _fr, _t = judge({"speed": vr, "t0": ESC.loss(u, path[1])}, thr, path, _home(safe, spot, centre), safe, p)
    ratio, with_gen, ids = None, False, None
    fixed = (hunt or {}).get("cover")
    if danger:
        ratio, with_gen, ids = _cover(tac, st, u, own, foes, danger, p, fixed, len(path) <= 2)   # GH5: direct path
        if fixed is not None and not _mod("twai_cavrisk").CAV2_ON:   # CAV2: only a general who rides along
            with_gen = with_gen or bool(hunt.get("cover_gen"))
    go, need = verdict(danger, ratio, with_gen, p)
    if not go and danger and fixed is not None and ratio is not None and ratio >= need - JG1_KEEP_D:
        go = True   # keep band of a running hunt (start need, end need minus JG1_KEEP_D)
    if info is not None:
        info["cover"], info["cover_gen"], info["ratio"] = ids, with_gen, ratio   # GH6 reads the ratio
    s = side if side is not None else (-1 if how.endswith("left") else 1 if how.endswith("right") else None)
    return go, why_text(u["id"], gen["id"], how, spot, thr, _p(u), danger, ratio, need), path, how, spot, s


# ---------------------------------------------------------------- live: orders
def _order(tac, st, u, gen, path):
    uid = u["id"]
    if len(path) <= 2:
        g = {"name": PREFIX + "%s %s" % (uid, gen["id"]), "units": [uid], "task": "attack", "target": gen["id"],
             "keep_range_m": round(_keep(tac, st, u)), "run": True, "on_target_lost": "halt"}
        st.setdefault("sv1_skirm", set()).add(uid)   # SK1 keeps the skirmish mode on (a fire job, no contact)
        c = st.get("sv2_contact")
        if c:
            c.discard(uid)
        return g
    wp = path[1]
    try:
        wp = tuple(tac.clamp_to_map(wp))
    except Exception:  # noqa: BLE001
        pass
    gp = _p(gen)
    return {"name": PREFIX + "%s %s round" % (uid, gen["id"]), "units": [uid], "task": "move",
            "to": [wp[0], wp[1]], "shape": "free", "positions": [{"unit": uid, "x": wp[0], "z": wp[1]}],
            "face": [gp[0], gp[1]], "run": True}


def _end(tac, m, uid, why, now):
    h = m["hunts"].pop(uid, None)
    if h is None:
        return
    m["cool"][uid] = now
    tac.log("JG1: hunt ends (%s on %s: %s)" % (uid, h["gid"], why))
    try:
        c = _mod("twai_arbclaim").claim_of(tac, uid)
        if c and c.get("src") == SRC:
            _mod("twai_arbclaim").release(tac, uid)
    except Exception:  # noqa: BLE001
        pass


def apply(tac, st, groups, foes=None):
    """JG1 hook (Tactician.step after IR1, before WR1). Changes groups in place; never raises."""
    if not JG1_ON:
        return
    keep = list(groups)
    try:
        _apply(tac, st, groups, foes)
    except Exception as e:  # noqa: BLE001
        groups[:] = keep
        m = tac.__dict__.get("_jg1") or {}
        if not m.get("err"):
            m["err"] = True
            tac.__dict__["_jg1"] = m
            tac.log("JG1 error: %s: %s, groups unchanged this tick" % (type(e).__name__, e))
    _mod("twai_huntchain").apply(tac, st, groups, foes)   # GH5: our general's ride and the mates at his side


def _apply(tac, st, groups, foes):
    now = st.get("tick") or 0
    m = _mem(tac, now)
    ok, why = gate(tac, st)
    if not ok:
        for uid in list(m["hunts"]):
            _end(tac, m, uid, why, now)
        return
    foes = list(foes) if foes is not None else tac.foes(st)
    own = tac.own(st)
    NR = _mod("twai_noretreat")
    gen = _his_general(tac, foes)
    stop = None
    if gen is None:
        stop = "his general is dead, routs or is out of sight"
    elif NR.touching(gen, own):
        stop = "his general is bound in melee"
    elif getattr(tac, "phase", None) == "engage" and _request(tac):
        stop = "the riders are needed (CMD3 request of %s)" % _request(tac)
    p = params()
    _mod("twai_huntchain").jg1_tick(tac, st, groups, foes, None if stop else gen, now)   # GH5: our general free?
    for u in sorted(own, key=lambda x: x["id"]):
        uid = u["id"]
        if tac.eff_role(u) != "missile_cav" or tac.is_general(u):
            continue
        h = m["hunts"].get(uid)
        if stop:
            if h:
                _end(tac, m, uid, stop, now)
            continue
        if h and h["gid"] != gen["id"]:
            _end(tac, m, uid, "another general", now)
            h = None
        g = _group(groups, uid)
        block = rider_block(tac, st, u, g, foes, now)
        if block:
            if h:
                _end(tac, m, uid, "taken: %s" % block, now)
            continue
        ph = _phase(tac, now, h is not None)
        if ph:
            if h:
                _end(tac, m, uid, ph, now)
            continue
        if h is None and 0 <= now - m["cool"].get(uid, -10 ** 9) < JG1_COOL_S:
            continue
        info = {}
        go, text, path, how, spot, side = check(tac, st, u, gen, own, foes, p, h["side"] if h else None, h, info)
        if not go and h and path is not None and h.get("cover") is not None and now - h["t0"] < JG1_HOLD_S:
            go = True   # GH2: a hunt started with cover holds JG1_HOLD_S against a cover dip (no start and end in seconds)
        if not go:
            if h:
                _end(tac, m, uid, text.split(": ", 1)[-1], now)
            else:
                _say(tac, m, (uid, "no"), now, "JG1: no hunt (%s)" % text)
            continue
        if h is None:
            h = m["hunts"][uid] = {"gid": gen["id"], "side": side, "t0": now, "cover": info.get("cover"),
                                   "cover_gen": info.get("cover_gen")}
            tac.log("JG1: %s hunts the general %s (%s)" % (uid, gen["id"], text.split(": ", 1)[-1]))
        elif h["side"] is None:
            h["side"] = side   # the first ride round fixes the end of his line
        new = _order(tac, st, u, gen, path)
        _mod("twai_arbclaim").take(tac, groups, uid, new, SRC, "hunts the general %s" % gen["id"], now)
        _mod("twai_huntchain").jg1_order(tac, st, groups, uid, gen, info.get("cover"), len(path) <= 2, now)   # GH5
        tac.notes[uid] = "JG1: hunts the enemy general %s (%s)" % (gen["id"], how)
