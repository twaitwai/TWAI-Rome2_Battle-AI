"""twai_forestdeploy.py - FD2 (design twai_dev/docs/FA_forest_detachment_design.md option 1 "start in the forest",
owner approved; follows FD1): the forest detachment deploys hidden in forest during the deployment.

Why: FD1 (twai_forestdet) walks units into forest after the start, but in most battles our units are seen at the start,
so FD1 rarely starts. In the deployment the bridge takes teleport orders (Z26a: o=ID,teleport,x,z[,angle[,width]]).
Rules (Claude advises, TWAI executes; every level):
- When: bridge phase=deploy with the call teleport on, a plain field battle (twai_localplan.plain_field), not at night,
  VIS1 on, the TR1 terrain knows ground types, FD1_ON, every enemy unit visible (twai_startplan.all_seen: his ways must
  be complete). Checked every FD2_EVERY_T ticks.
- Plan (FD1's planning functions, not re-implemented): Claude's hint (FD1 _hint: ambush role units, ambush_point or a
  key_terrain "hide" point), the member pool and its order (FD1 SELF_ROLES, ROLE_PREF, _free without the unseen rule:
  the unit is put into the forest, FD1's spotting check after FD1_HIDE_S covers it at the start), the rest ratio
  (FD1 _rest, FD1_REST_R), his ways to our line (FD1 ways) and the hidden wait cells (FD1 _wait_cells: deep in forest,
  safe from his ways, within FD1_STRIKE_M of our front, at most FD1_BACK_M behind it), FD1 spacing and group rules.
  Never an elephant (FD1 can_hide). FD1's reach: a member's deployment place lies within FD1_OPEN_MAX_M of forest and
  its cell within FD1_OPEN_MAX_M + FD1_PATH_MAX_M of it (riders + FD1_CAV_FOREST_M), so a far wing is not stripped.
  Without roles yet (level easy, no start plan): the default plan's roles.
- Our deployment zone: the game gives no zone for a campaign field battle (only city and village maps have one), so it
  is guessed from where the game deployed our army: the box of our units in the army axes (forward = our centre to his
  centre), FD2_ZONE_SIDE_M to each side, FD2_ZONE_BACK_M back, FD2_ZONE_FWD_M forward. A test may give the zone as a
  polygon (tac._fd2_zone). A wait cell outside the zone is never taken. No forest in the zone: nothing happens.
- Orders: one teleport per member onto its wait cell, facing his army, at most FD2_WIDTH_M wide (the men stay inside the
  forest ring). Landing checked FD2_CHECK_T ticks later (state lag, Z13z4): sent again FD2_RESEND times, then dropped.
  Plan again (at most FD2_MAX_PLANS) when a wait cell is no longer hidden (he redeployed) or Claude's plan changed;
  a unit no longer in the detachment is teleported back to its deployment place.
- Start: FD1 takes over in its "waits hidden" phase (FD1 groups calls handover() once, behind FD2_ON): members that
  stand on their cell in forest and are still free become an FD1 job in state "wait"; FD1 strikes or aborts as usual.
Log "FD2: ...". Never raises ("FD2 error: ..."). No import of twai_tactics (lazy). Switch FD2_ON: off, no teleport, no
handover, no log, no state. All numbers below are guessed (Nachtrag_FD2).
"""
import math
import sys

import twai_enemyview as VI     # VIS1: his known units
import twai_forestdet as FD     # FD1: the planning functions and the job

FD2_ON = True
FD2_EVERY_T = 5            # deployment ticks between two checks
FD2_ZONE_SIDE_M = 150.0    # guessed zone: our deployed army's box, this far to each side ...
FD2_ZONE_BACK_M = 150.0    # ... this far back ...
FD2_ZONE_FWD_M = 0.0       # ... and never in front of our foremost unit
FD2_LAND_M = 15.0          # landed: this close to its cell (FD1_AT_SPOT_M)
FD2_CHECK_T = 8            # landing checked this many ticks after the teleport (Z13z4: the state lags up to 8 ticks)
FD2_RESEND = 1             # a teleport that did not land is sent again this often
FD2_MAX_PLANS = 4          # plans in one deployment
FD2_WIDTH_M = 32.0         # teleport width at most (the forest ring of the wait cell: 2 x FD1_WAIT_RING cells)


# ---------------------------------------------------------------- helpers

def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _err(tac, e):
    if not tac.__dict__.get("_fd2_err"):
        tac.__dict__["_fd2_err"] = True
        tac.log("FD2 error: %s" % e)


def _mem(tac):
    m = tac.__dict__.get("_fd2")
    if m is None:
        m = tac.__dict__["_fd2"] = {"home": {}, "sent": {}, "team": None, "plans": 0, "next": 0, "said": set(),
                                    "plan_id": None, "handed": False, "forest": {}, "last": None, "bad": set(),
                                    "off": False, "ever": set(), "droles": None}
    return m


def _say(tac, m, key, text):
    if key not in m["said"]:
        m["said"].add(key)
        tac.log(text)


def _his(tac, st):
    return [e for e in VI.known(tac, st) if e.get("kind") != "ship" and FD._alive(e)]


def _cen(pts):
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def _fake(st, now):
    """FD1 memory for _free without the unseen rule (the unit is put into the forest, FD1 checks the spotting later)."""
    return {"unseen": {u["id"]: now - FD.FD1_UNSEEN_S for u in st["units"] if u.get("side") == "A"}}


def _in_poly(p, q):
    inside, j = False, len(q) - 1
    for i in range(len(q)):
        (xi, zi), (xj, zj) = q[i], q[j]
        if (zi > p[1]) != (zj > p[1]) and p[0] < (xj - xi) * (p[1] - zi) / ((zj - zi) or 1e-9) + xi:
            inside = not inside
        j = i
    return inside


class _Roles:
    """tac.roles for the plan: the roles there, else the default plan's (level easy in the deployment; worked out once
    per deployment, it runs the TR1 and TERR planners); put back after."""

    def __init__(self, tac, st, m):
        self.tac, self.st, self.m, self.old = tac, st, m, None

    def __enter__(self):
        self.old = getattr(self.tac, "roles", None)
        if not self.old:
            if self.m.get("droles") is None:
                try:
                    self.m["droles"] = {r["unit"]: r["role"] for r in self.tac.default_plan(self.st)["roles"]}
                except Exception:  # noqa: BLE001
                    self.m["droles"] = {}
            self.tac.roles = dict(self.m["droles"])
        return self.tac.roles

    def __exit__(self, *a):
        self.tac.roles = self.old if self.old is not None else {}
        return False


# ---------------------------------------------------------------- gate, axes, zone

def _gate(tac, st):
    """None when FD2 may plan now, else (key, text or None) of the reason (text None: silent)."""
    if st.get("phase") != "deploy":
        return ("phase", None)
    if "teleport" not in (st.get("caps") or set()):
        return ("cap", "FD2: bridge call teleport off (twai_teleport_off.txt or pack older than Z26a), no forest "
                       "deployment")
    if not FD.FD1_ON or not VI.VIS1_ON:
        return ("off", None)
    try:
        if not _mod("twai_localplan").plain_field(tac)[0]:
            return ("plain", None)   # no plain field battle: silent
    except Exception:  # noqa: BLE001
        return ("plain", None)
    if "Night battle" in str((getattr(tac, "battle", None) or {}).get("text") or ""):
        return ("night", "FD2: night battle, off until tested (owner 30.11.)")
    if FD._terrain(tac) is None:   # Tactician.step (TR1 update) does not run in the deployment: the terrain source here
        _mod("twai_terrainmap").update(tac, st)
    if FD._terrain(tac) is None:
        return ("terrain", "FD2: the terrain knows no ground types yet (no forest), no forest deployment until it does")
    if not _mod("twai_startplan").all_seen(st):
        return ("seen", None)   # wait until every enemy unit is visible
    return None


def _home_pts(st, m):
    """Our units where the game deployed them (members at their deployment place, not at the wait cell)."""
    return [m["home"].get(u["id"]) or (u["x"], u["z"], 0.0) for u in st["units"]
            if u.get("side") == "A" and u.get("kind") != "ship" and FD._alive(u)]


def _axes(tac, st, m, his):
    mine = [(h[0], h[1]) for h in _home_pts(st, m)]
    if not mine or not his:
        return None, None
    c, e = _cen(mine), _cen([FD._p(x) for x in his])
    L = _d(c, e)
    fwd = ((e[0] - c[0]) / L, (e[1] - c[1]) / L) if L > 1e-6 else (0.0, 1.0)
    return fwd, (fwd[1], -fwd[0])


def zone(tac, st, m, fwd, lat):
    """In-zone test (point -> bool): tac._fd2_zone (polygon of game points) or the guessed box of our deployed army."""
    q = tac.__dict__.get("_fd2_zone")
    if q:
        return lambda p: _in_poly(p, q)
    pts = [(h[0], h[1]) for h in _home_pts(st, m)]
    fs = [p[0] * fwd[0] + p[1] * fwd[1] for p in pts]
    ls = [p[0] * lat[0] + p[1] * lat[1] for p in pts]
    f0, f1 = min(fs) - FD2_ZONE_BACK_M, max(fs) + FD2_ZONE_FWD_M
    l0, l1 = min(ls) - FD2_ZONE_SIDE_M, max(ls) + FD2_ZONE_SIDE_M

    def inside(p):
        f, s = p[0] * fwd[0] + p[1] * fwd[1], p[0] * lat[0] + p[1] * lat[1]
        return f0 <= f <= f1 and l0 <= s <= l1
    return inside


# ---------------------------------------------------------------- the plan

def plan(tac, st, m, now):
    """([{"uid", "spot", "hint"}], pref, pname, None) or ([], None, None, why): who is put onto which hidden cell."""
    grid = FD.Grid(FD._terrain(tac), m["forest"])
    his = _his(tac, st)
    fwd, lat = _axes(tac, st, m, his)
    if fwd is None:
        return [], None, None, "no enemy known"
    inz = zone(tac, st, m, fwd, lat)
    with _Roles(tac, st, m) as roles:
        front = FD._front(tac, st)
        if not front:
            return [], None, None, "no own line"
        pref, pname, nonf, hint_units = FD._hint(tac, st, grid)
        own = [u for u in tac.own(st) if FD._alive(u)]
        fk = _fake(st, now)
        if pref is not None and hint_units:
            pool = [u for u in hint_units if FD._free(tac, st, u, m["bad"], his, now, fk)]
        else:
            pool = [u for u in own if roles.get(u["id"]) in FD.SELF_ROLES
                    and FD._free(tac, st, u, m["bad"], his, now, fk)]
        if not pool:
            return [], None, None, "no unit that can hide in forest"
        pool.sort(key=lambda u: (FD.ROLE_PREF.get(roles.get(u["id"]), 3), FD._rider(tac, u),
                                 -(FD._num(FD._json(tac, u).get("charge")) or 0.0), len(u["id"]), u["id"]))
        wys = FD.ways(tac, his, front)
        team, taken, why_not, cache = [], [], None, {}
        for u in pool:
            if len(team) >= FD.FD1_MAX_UNITS:
                break
            if FD._rest(tac, st, own, his, taken + [u]) < FD.FD1_REST_R:
                why_not = why_not or "the army needs %s (rest ratio under %.1f)" % (u["id"], FD.FD1_REST_R)
                continue
            home = m["home"].get(u["id"]) or (u["x"], u["z"])
            if not _near_forest(grid, (home[0], home[1])):   # FD1's reach: a forest entry within FD1_OPEN_MAX_M
                why_not = why_not or "%s: no forest within %d m of its deployment place" % (u["id"], FD.FD1_OPEN_MAX_M)
                continue
            reach = FD.FD1_OPEN_MAX_M + (FD.FD1_CAV_FOREST_M if FD._rider(tac, u) else FD.FD1_PATH_MAX_M)
            hs = FD._hs(tac, u)
            if hs not in cache:
                cache[hs] = [(k, near) for k, near in FD._wait_cells(grid, wys, hs, front, fwd, pref)
                             if inz(FD._cen(k))]
            first = team[0]["spot"] if team else None
            got = None
            for k, near in cache[hs]:
                p = FD._cen(k)
                if any(_d(p, t["spot"]) < FD.FD1_SPACING_M for t in team) or (first and _d(p, first) > FD.FD1_GROUP_M)                         or _d(p, (home[0], home[1])) > reach:
                    continue
                got = {"uid": u["id"], "spot": p, "hint": near}
                break
            if got is None:
                why_not = why_not or "no hidden forest cell in our deployment zone within %d m of our line" % (
                    FD.FD1_STRIKE_M)
                continue
            team.append(got)
            taken.append(u)
        if not team:
            return [], None, None, why_not or "no member"
        return team, pref, pname, None


def _near_forest(grid, p):
    """A forest cell within FD1_OPEN_MAX_M of p (FD1 takes a unit only with a forest entry that near)."""
    k0, n = FD._key(p), int(FD.FD1_OPEN_MAX_M / FD.FD1_CELL_M) + 1
    return any(grid.forest((k0[0] + i, k0[1] + j)) and _d(FD._cen((k0[0] + i, k0[1] + j)), p) <= FD.FD1_OPEN_MAX_M
               for i in range(-n, n + 1) for j in range(-n, n + 1))


def _still_good(tac, st, m):
    """True when every member's cell is still hidden from his ways (he may redeploy) and the member still alive."""
    his = _his(tac, st)
    with _Roles(tac, st, m):
        front = FD._front(tac, st)
    if not his or not front:
        return False
    wys = FD.ways(tac, his, front)
    for uid, t in m["team"].items():
        u = st["by_id"].get(uid)
        if u is None or not FD._alive(u) or not FD.safe(t["spot"], wys, FD._hs(tac, u)):
            return False
    return True


# ---------------------------------------------------------------- orders

def _line(uid, p, angle, width):
    return _mod("twai_deploy").teleport_line(uid, p, angle, width)


def _face(tac, st, p):
    his = _his(tac, st)
    if not his:
        return 0.0
    return _mod("twai_tactics").bearing_to(p, _cen([FD._p(e) for e in his])) or 0.0


def _send(tac, st, m, uid, spot, now):
    u = st["by_id"][uid]
    w = min(float(u.get("width") or FD2_WIDTH_M), FD2_WIDTH_M)
    s = m["sent"].get(uid)
    m["sent"][uid] = {"spot": spot, "tick": now, "tries": (s["tries"] + 1) if s and s["spot"] == spot else 1,
                      "ok": None}
    m["ever"].add(uid)
    return _line(uid, spot, _face(tac, st, spot), w)


def _landing(tac, st, m, now):
    """Teleports checked FD2_CHECK_T ticks later: landed, sent again, or dropped."""
    lines = []
    for uid, s in list(m["sent"].items()):
        if s["ok"] is not None or m["team"] is None or uid not in m["team"]:
            continue
        u = st["by_id"].get(uid)
        if u is None:
            continue
        off = _d(_p(u), s["spot"])
        if off <= FD2_LAND_M:
            s["ok"] = True
            tac.log("FD2: %s landed hidden in forest at (%.0f, %.0f)" % (uid, s["spot"][0], s["spot"][1]))
        elif now - s["tick"] >= FD2_CHECK_T:
            if s["tries"] <= FD2_RESEND:
                tac.log("FD2: %s not at its forest cell (%.0f m off), teleport again" % (uid, off))
                lines.append(_send(tac, st, m, uid, s["spot"], now))
            else:
                s["ok"] = False
                m["team"].pop(uid, None)
                m["bad"].add(uid)
                tac.log("FD2: %s did not land at its forest cell (%.0f m off), not in the detachment" % (uid, off))
                if not m["team"]:
                    m["team"] = None
                    if not any(x["ok"] for x in m["sent"].values()):   # no teleport of this deployment landed
                        m["off"] = True
                        tac.log("FD2: no teleport landed, no more forest deployment in this battle")
    return lines


def deploy(tac, st):
    """Teleport order lines of the forest detachment in the deployment. Hook in Commander.deploy."""
    if not FD2_ON:
        return []
    try:
        m = _mem(tac)
        now = st.get("tick") or 0
        if m["last"] is not None and now < m["last"]:   # a new deployment on the same tactician
            tac.__dict__.pop("_fd2", None)
            m = _mem(tac)
        m["last"] = now
        for u in st["units"]:   # where the game deployed our units (never updated after our first teleport of it)
            if u.get("side") == "A" and u["id"] not in m["ever"]:
                m["home"][u["id"]] = (float(u["x"]), float(u["z"]), float(u.get("bearing") or 0.0))
        lines = _landing(tac, st, m, now)
        if now < m["next"]:
            return lines
        m["next"] = now + FD2_EVERY_T
        why = ("off", None) if m["off"] else _gate(tac, st)
        if why is not None:
            if why[1]:
                _say(tac, m, why[0], why[1])
            return lines
        pid = id(getattr(tac, "plan", None))
        if m["team"] is not None and pid == m["plan_id"] and _still_good(tac, st, m):
            return lines
        if m["plans"] >= FD2_MAX_PLANS:
            _say(tac, m, "max", "FD2: %d plans made, the deployment stays as it is" % FD2_MAX_PLANS)
            return lines
        redo = m["team"] is not None
        m["plans"] += 1
        m["plan_id"] = pid
        team, pref, pname, why = plan(tac, st, m, now)
        old = m["team"] or {}
        new = {t["uid"]: t for t in team}
        for uid in old:
            if uid not in new:
                h = m["home"].get(uid)
                if h is not None and uid in st["by_id"]:
                    lines.append(_line(uid, (h[0], h[1]), h[2], None))
                    tac.log("FD2: %s back to its deployment place (%.0f, %.0f)" % (uid, h[0], h[1]))
                m["sent"].pop(uid, None)
        for uid, t in new.items():
            if uid not in old or _d(old[uid]["spot"], t["spot"]) > 1.0:
                m["sent"].pop(uid, None)
                lines.append(_send(tac, st, m, uid, t["spot"], now))
            else:
                new[uid] = old[uid]
        m["team"] = new or None
        m["pref"], m["pname"] = pref, pname
        if new:
            hint = pref is not None and any(t["hint"] for t in new.values())
            sp = team[0]["spot"]
            tac.log("FD2: %s deploy hidden in forest at (%.0f, %.0f) (%s%s), his nearest unit %d m" % (
                FD._names(new), sp[0], sp[1], ("Claude's %s" % pname) if hint else "TWAI's choice",
                ", plan again" if redo else "",
                round(min(_d(FD._p(e), t["spot"]) for e in _his(tac, st) for t in new.values()))))
        else:
            _say(tac, m, "no " + "".join(c for c in why if not c.isdigit()), "FD2: no forest deployment: %s" % why)
        return lines
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return []


# ---------------------------------------------------------------- the start: FD1 takes over

def handover(tac, st, foes, used, now):
    """Called once by FD1 groups in the battle: the FD1 job (state "wait") of the members that stand hidden on their
    forest cell, else None (FD1 plans as usual)."""
    if not FD2_ON:
        return None
    try:
        m = tac.__dict__.get("_fd2")
        if not m or m["handed"] or st.get("phase") == "deploy":
            return None
        m["handed"] = True
        if not m["team"]:
            return None
        grid = FD.Grid(FD._terrain(tac), m["forest"]) if FD._terrain(tac) is not None else None
        fk = _fake(st, now)
        members = {}
        for uid, t in m["team"].items():
            u = st["by_id"].get(uid)
            why = None
            if u is None or not FD._alive(u):
                why = "lost"
            elif _d(_p(u), t["spot"]) > FD2_LAND_M or grid is None or not grid.at(_p(u)):
                why = "not on its forest cell"
            elif not FD._free(tac, st, u, used, foes, now, fk):
                why = "taken or not free"
            if why:
                tac.log("FD2: %s does not wait hidden at the start (%s)" % (uid, why))
                continue
            members[uid] = {"uid": uid, "path": [t["spot"]], "spot": t["spot"], "open": 0.0, "forest": 0.0,
                            "eta": 0.0, "eta_w": 0.0, "hint": t["hint"], "idx": 0, "in_forest": None, "said": False}
        if not members:
            tac.log("FD2: nobody waits hidden at the start, FD1 plans as usual")
            return None
        pref = m.get("pref")
        job = {"state": "wait", "t0": now, "since": now, "members": members, "deadline": now,
               "hint": bool(pref is not None and any(t["hint"] for t in members.values())), "pref": pref,
               "pname": m.get("pname"), "bound_since": None, "target": None, "front": FD._front(tac, st)}
        tac.log("FD2: %s wait hidden in forest since the deployment, FD1 takes over" % FD._names(members))
        return job
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None
