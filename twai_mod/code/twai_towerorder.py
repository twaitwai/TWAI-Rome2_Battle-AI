"""twai_towerorder.py - TWX1: towers go to their wall pieces side by side, they do not cross (owner game test 20261221_195615).

Finding: the two northern towers crossed and got in each other's way. A1.5's tower at (272,-402) went to wall piece 28120
at (52,-346); A1.3's tower at (276,-424), south of it, went to 28079 at (58,-307), north of it. Each crew's piece is picked
greedily in twai_siege._new_jobs when its job starts (nearest free dock to the crew); a take-over crew (MSC1: the missile crew
never had a job) gets a fresh pick after another tower already holds the piece that fits it.

TWX1, towers on vehicles only (ladders and the rest keep the greedy pick):
1. pick(sa, st, u, free_docks): the towers of st["vehicles"] (crewless ones too) and the docks of the sector are put in order
   along the dock line (the principal direction of the docks, never a fixed map axis). The order-keeping assignment with the
   least total distance (a small DP) gives the dock of this crew's tower.
2. That dock is free: it is picked. It is held by another tower's job that has not set off (TS1 holds it or it gained under
   TWX1_SET_OFF_M): the two jobs swap (job and veh_job), one log line. It is held by a tower that set off, or anything else
   is unclear: no answer (None), the greedy pick stays.
Hook: twai_siege._new_jobs at the dock pick (one line). Switch TWX1_ON. State: none (the jobs are changed). Log "TWX1:".
Never raises.
"""
import math

TWX1_ON = True
TWX1_SET_OFF_M = 10.0   # a tower that gained this much towards its wall piece has set off and is never swapped
LBL = "TWX1: "


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def axis(pts):
    """Unit vector of the principal direction of the points (closed form for 2x2), or None for fewer than 2 distinct points."""
    n = len(pts)
    if n < 2:
        return None
    mx, mz = sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
    sxx = sum((p[0] - mx) ** 2 for p in pts)
    szz = sum((p[1] - mz) ** 2 for p in pts)
    sxz = sum((p[0] - mx) * (p[1] - mz) for p in pts)
    if sxx + szz < 1e-6:
        return None
    a = 0.5 * math.atan2(2.0 * sxz, sxx - szz)
    return (math.cos(a), math.sin(a))


def assign(towers, docks):
    """towers [(id, (x, z))], docks [(k, (x, z))] -> {tower id: dock k}. Both are ordered along the dock line; the towers
    keep that order on the docks and the total distance is the least. None when there are more towers than docks or no axis."""
    n, m = len(towers), len(docks)
    ax = axis([p for _k, p in docks])
    if ax is None or n < 1 or n > m:
        return None
    ts = sorted(towers, key=lambda t: (t[1][0] * ax[0] + t[1][1] * ax[1], str(t[0])))
    ds = sorted(docks, key=lambda q: (q[1][0] * ax[0] + q[1][1] * ax[1], q[0]))
    inf = float("inf")
    f = [[inf] * (m + 1) for _ in range(n + 1)]
    for j in range(m + 1):
        f[0][j] = 0.0
    for i in range(1, n + 1):
        for j in range(i, m + 1):
            f[i][j] = min(f[i][j - 1], f[i - 1][j - 1] + _d(ts[i - 1][1], ds[j - 1][1]))
    out, j = {}, m
    for i in range(n, 0, -1):
        while f[i][j] == f[i][j - 1]:
            j -= 1
        out[ts[i - 1][0]] = ds[j - 1][0]
        j -= 1
    return out


def _crew_vehicle(sa, uid):
    return next((i for i, c in (getattr(sa, "veh_crew", None) or {}).items() if c == uid), None)


def _unset(sa, st, uid, j):
    """The tower of job j has not set off: no game AI, not docked or up, under TWX1_SET_OFF_M gained."""
    if j.get("game") or j.get("docked") or j.get("up") or j.get("what") != "wall piece" or j.get("walk") is not None:
        return False
    u = next((x for x in sa.tac.own(st) if x["id"] == uid), None)
    if u is None:
        return False
    return j.get("ts1") or (j.get("start_d") or 0.0) - _d((u["x"], u["z"]), j["pos"]) < TWX1_SET_OFF_M


def pick(sa, st, u, free_docks):
    """_new_jobs: (piece, front) for the tower of u, or None (the greedy pick of the caller stays). May swap two jobs."""
    if not TWX1_ON or not free_docks or (getattr(sa, "kinds", None) or {}).get(u["id"]) != "tower":
        return None
    try:
        veh = st.get("vehicles") or {}
        i = _crew_vehicle(sa, u["id"])
        if i is None or i not in veh:
            i = sa.vehicle_of(st, u)
        if i is None or i not in veh:
            return None
        towers = [(k, (v["x"], v["z"])) for k, v in veh.items()
                  if k == i or (getattr(sa, "veh_kind", None) or {}).get(k) == "tower"]
        alld = [(p["k"], tuple(p["pos"])) for p, _f in (sa.sector or {}).get("docks") or []]
        if len(towers) < 2 or len(alld) < 2:
            return None
        want = (assign(towers, alld) or {}).get(i)
        if want is None:
            return None
        by_k = {p["k"]: (p, f) for p, f in (sa.sector or {}).get("docks") or []}
        greedy = min(free_docks, key=lambda pf: _d((u["x"], u["z"]), pf[1]))
        if want == greedy[0]["k"]:
            return greedy
        free = next((pf for pf in free_docks if pf[0]["k"] == want), None)
        if free is not None:
            sa.tac.log(LBL + "tower %d takes wall piece %d, not %d (side by side with the other towers, no crossing)" % (
                i, want, greedy[0]["k"]))
            return free
        # the wanted piece is held by another tower's job: swap the two when that tower has not set off
        o_uid = next((x for x, j in sa.jobs.items() if j.get("k") == want and j.get("what") == "wall piece"), None)
        o_i = _crew_vehicle(sa, o_uid) if o_uid else None
        if o_uid is None or o_i is None or sa.kinds.get(o_uid) != "tower" or not _unset(sa, st, o_uid, sa.jobs[o_uid]):
            return None
        oj, now = sa.jobs[o_uid], int(getattr(sa.tac, "tick", 0) or 0)
        ou = next(x for x in sa.tac.own(st) if x["id"] == o_uid)
        gp, gf = greedy
        oj.update(k=gp["k"], pos=tuple(gp["pos"]), start_d=_d((ou["x"], ou["z"]), gp["pos"]))
        oj.pop("pushed", None)
        if o_i in sa.veh_job:
            sa.veh_job[o_i] = dict(oj)
        free_docks.remove(greedy)
        free_docks.append(by_k[want])   # the caller takes it out again
        sa.tac.log(LBL + "towers %d and %d swap wall pieces %d and %d (side by side, no crossing)" % (
            i, o_i, gp["k"], want))
        return by_k[want]
    except Exception as ex:  # noqa
        try:
            sa.tac.log(LBL + "error %r" % (ex,))
        except Exception:  # noqa
            pass
        return None
