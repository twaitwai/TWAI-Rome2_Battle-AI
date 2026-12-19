"""twai_marchline.py - PKW2 (game test 20261130_151845 battle 2, TWAI defends): the phalanx block marches as one line.

Why: B2 t=142-198 the WS1 slots of A1.2 jumped between two sets (40,180) / (29,106): z~106 the AP1 anchor slot, z~150 to
180 the PKW1 wait slot; PKW1 waited 5 to 7 m ahead twelve times, A1.2 x 35 -> 51 -> 29 -> 42 -> 29. Cause:
twai_pikewall._waits (AHEAD 5 m, RESUME 0 m) while all members walk the same speed: whoever waited is last the next
time, the "slowest pike" moves between members, and a waiting member leaves the Line 1 group so the executor re-centres
the rest sideways. Owner: a line advances as ONE line, no forward-back-forward; wait for units that fall behind because
they are slower; no unit overextends alone.

Rule (switch PKW2_ON; PKW1's waits are off while it is on), `march` called from twai_pikewall._march and _battle:
- One common march depth d (along the line facing) for the whole block. It advances smoothly towards the wall's target
  depth at the march speed of the slowest counted member, never more than PKW2_LAG_M ahead of the rearmost counted
  member: it stands only while a member really lags more than PKW2_LAG_M and moves on as soon as it is back within.
  A new march starts PKW2_LEAD_M ahead of the rearmost member.
- March speed per member (`speed`): its OBSERVED speed, the average over the last PKW2_OBS_S seconds of its position
  history (tac.poshist) on the steps it began with its slot more than PKW2_WALK_LAG_M ahead (it walked the whole
  second), kept per phalanx state (PH1/PH4 belief); a member standing at its slot raises its value PKW2_PROBE_K per
  second (it may be faster; GOLIVE1: also from the phalanx start value). Before a measurement: db speed_walk, x
  PKW2_PHAL_K with the phalanx on. Never above the db walk. So a block walking with the phalanx on advances at its real pace (no hold-and-go).
- Counted: members within PKW1_CHASE_M of the most advanced one (a pike joining from line 2 or the reserve walks to its
  slot but does not hold the block), and not stuck: once the block has held CO1_STUCK_S, a lagging member that gained
  less than CO1_STUCK_M in CO1_STUCK_S (twai_formation.gain) no longer holds it while it gains that little (unless
  all are stuck).
- d never goes back while the target lies at most PKW2_BACK_M behind it (no forward-back-forward); a target further
  back (the line falls back) is taken at once. d is never behind the rearmost counted member (no walk back).
- No waiting member leaves the group: the wall is laid out for the full block every time (one run, fixed order).
- Only with WS1 on (`on`): WS1 sends a wall slot again after 3 m; with the old executor tolerances (on slot 12 m) a slot
  5 to 8 m ahead never goes out (iv3 scene 6 with WS1 off stood still). WS1 off: PKW1's waits as before.
Logs "PKW2:" on a hold and its end. State tac._pkw2. Never raises (falls back to the target depth).
"""
PKW2_ON = True            # owner 17.11.: new switches on
PKW2_LAG_M = 8.0          # owner 30.11. (brief): the depth holds while any member lags more than this
PKW2_LEAD_M = 5.0         # chosen by us: a new march starts this far ahead of the rearmost member (one 5 m grid step,
                          # so the slowest member always has its slot ahead and walks without a stop)
PKW2_BACK_M = 5.0         # chosen by us: one 5 m grid step of the target behind d is no reason to step back
PKW2_OBS_S = 5            # coordinator 30.11.: the observed speed is the average over this many seconds of movement
PKW2_WALK_LAG_M = 2.5     # chosen by us: a step counts as a walk measurement while the slot lay this far ahead
PKW2_PROBE_K = 1.05       # chosen by us: a member at its slot may be faster: its speed rises 5 % per second (to the db)
PKW2_OBS_MIN = 0.1        # m/s: slower than this is no walk measurement (standing, turning)
PKW2_PHAL_K = 0.6         # chosen by us: db walk factor with the phalanx on before a measurement (PH4 reads on below
                          # 0.70 of the walk, the DeI phalanx walks at about 0.55)
PKW2_PROBE_START = True   # GOLIVE1: a member waiting at its slot also probes up from the PKW2_PHAL_K start value (else
                          # a start value below the real pace is never measured: the member never lags)
PKW2_SPEED_DEF = 1.0      # m/s walk when the db has no speed_walk (guessed, below every DeI foot walk)
PKW2_GAP_S = 10           # a pass older than this (ticks) starts a new march (phase change, battle restart)
# PKW2c (game test 20261206_000910 battle 2): A1.3 walked, slowed and stopped with its slot still ahead; the 5 s
# average sank through 0.10 m/s, that value stayed stored (readings under PKW2_OBS_MIN were dropped, the probe needed
# lag < 1 m, which the 5 m slot grid rarely gives) and the whole block marched at 0.10 m/s for minutes. Now: each 1 s
# walk segment is one reading (standing, grid waits and reforms are no walk), the march speed is an upper quantile of
# the last readings, floored at a share of the db phalanx walk unless all recent readings lie below it, and a member
# without a new reading probes up whatever its lag.
PKW2C_ON = True           # owner 17.11.: new switches on
PKW2C_N = 8               # chosen by us: walk readings (1 s segments) kept per member and phalanx state
PKW2C_Q = 0.75            # chosen by us: the march speed is this quantile of the kept readings (robust to stops)
PKW2C_MOVE_K = 0.25       # chosen by us: a segment slower than this x db walk is standing (grid wait, reform, turn)
PKW2C_FLOOR_K = 0.5       # brief 06.12.: never below this x the db phalanx walk (db x PKW2_PHAL_K, both belief keys)
PKW2C_LOG_DV = 0.15       # m/s: a march speed change of at least this is logged ("PKW2c:")


from twai_unitq import mod_import as _mod


def _mem(tac, now):
    m = tac.__dict__.get("_pkw2")
    if m is None or now < (m.get("t") if m.get("t") is not None else -1):
        m = tac.__dict__["_pkw2"] = {"d": None, "t": None, "hold": None, "stuck": set(), "said": None, "obs": {}, "wl": {}}
    return m


def on():
    """PKW2 runs only with WS1 (tight wall slots go out again after 3 m, on slot within 4 m): with the executor's old
    tolerances (on slot 12 m, resend 25 m) a slot 5 to 8 m ahead never goes out and the block would stand."""
    if not PKW2_ON:
        return False
    try:
        return bool(_mod("twai_slotwidth").WS1_ON)
    except Exception:  # noqa: BLE001
        return False


def walk_speed(tac, u):
    try:
        v = float((tac.db.get(u["type"]) or {}).get("speed_walk") or 0.0)
        v *= __import__("twai_underfire").speed_k(tac, u)   # UF2b (GT-ATT-1812b): a mobile shield formation is slower
    except Exception:  # noqa: BLE001
        v = 0.0
    return v if v > 0 else PKW2_SPEED_DEF


def _phal_on(tac, u):
    try:
        ph = getattr(tac, "_ph1", None)
        return bool(ph is not None and ph.belief.get(u["id"]) == "on")
    except Exception:  # noqa: BLE001
        return False


def _probe_start():
    """GOLIVE1: the start value probe runs only with PKW2_PROBE_START and ABL1 on, so ABL1_ON = False alone gives the
    old march. Never raises."""
    try:
        import twai_abillate
        return bool(PKW2_PROBE_START and twai_abillate.ABL1_ON)
    except Exception:  # noqa: BLE001
        return False


def observe(tac, m, u, now, lag):
    """Observed walk of u: over the last PKW2_OBS_S s of tac.poshist, the steps that started while its slot lay more
    than PKW2_WALK_LAG_M ahead (it had to walk the whole second): path / time, stored for its phalanx state. A member
    at its slot (lag under 1 m) could go faster: its stored speed rises PKW2_PROBE_K per second up to the db walk (with
    the phalanx on also from the PKW2_PHAL_K start value, GOLIVE1 PKW2_PROBE_START)."""
    uid, on = u["id"], _phal_on(tac, u)
    wl = m["wl"].setdefault(uid, {})
    wl[now] = lag > PKW2_WALK_LAG_M
    for t in [t for t in wl if now - t > 2 * PKW2_OBS_S]:
        wl.pop(t)
    key = (uid, on)
    if PKW2C_ON:
        return _observe_c(tac, m, u, now, key, wl)
    if lag < 1.0 and (key in m["obs"] or (on and _probe_start())):   # GOLIVE1: the phalanx start value probes too
        m["obs"][key] = min(walk_speed(tac, u), m["obs"].get(key, walk_speed(tac, u) * PKW2_PHAL_K) * PKW2_PROBE_K)
    ph = (getattr(tac, "poshist", None) or {}).get(uid) or []
    win = [q for q in ph if 0 <= now - q[0] <= PKW2_OBS_S]
    segs = [(a, b) for a, b in zip(win, win[1:]) if wl.get(a[0]) and b[0] > a[0]]
    if len(segs) < 3:
        return
    path = sum(((b[1] - a[1]) ** 2 + (b[2] - a[2]) ** 2) ** 0.5 for a, b in segs)   # its walk speed (a sideways walk
    # into its slot is not slower walking: the lag cap keeps the depth with it)
    v = path / float(sum(b[0] - a[0] for a, b in segs))
    if v >= PKW2_OBS_MIN:
        m["obs"][key] = v


def _observe_c(tac, m, u, now, key, wl):
    """PKW2c: readings = the 1 s segments of the last PKW2_OBS_S s of tac.poshist that began with the slot more than
    PKW2_WALK_LAG_M ahead and really walked (at least PKW2C_MOVE_K x the db walk), each counted once, the last PKW2C_N
    kept in m["rd"]. With 3 or more: march speed = their PKW2C_Q quantile, at least PKW2C_FLOOR_K x the db phalanx walk
    unless PKW2C_N readings all lie below it, never above the db walk. A step without a new reading probes the stored
    value up PKW2_PROBE_K (no lag gate: the 5 m slot grid rarely leaves a member within 1 m of the march depth)."""
    db = walk_speed(tac, u)
    rd = m.setdefault("rd", {}).setdefault(key, {})
    ph = (getattr(tac, "poshist", None) or {}).get(key[0]) or []
    win = [q for q in ph if 0 <= now - q[0] <= PKW2_OBS_S]
    new = False
    for a, b in zip(win, win[1:]):
        if a[0] in rd or not wl.get(a[0]) or b[0] <= a[0]:
            continue
        v = ((b[1] - a[1]) ** 2 + (b[2] - a[2]) ** 2) ** 0.5 / float(b[0] - a[0])
        if v >= PKW2C_MOVE_K * db:   # standing, a grid wait, a reform or a turn is no walk reading
            rd[a[0]] = v
            new = True
    for t in sorted(rd)[:-PKW2C_N]:
        rd.pop(t)
    old = m["obs"].get(key)
    if new and len(rd) >= 3:
        vals = sorted(rd.values())
        v = vals[int(round(PKW2C_Q * (len(vals) - 1)))]
        floor = PKW2C_FLOOR_K * db * PKW2_PHAL_K
        if not (len(vals) >= PKW2C_N and vals[-1] < floor):   # below the floor only when measured again and again
            v = max(v, floor)
        v = min(db, v)
        m["obs"][key] = v
        said = m.setdefault("saidc", {})
        ref = said.get(key, old if old is not None else db * (PKW2_PHAL_K if key[1] else 1.0))
        if abs(v - ref) >= PKW2C_LOG_DV:
            said[key] = v
            tac.log("PKW2c: %s march speed %.2f m/s (was %s, readings %s)" % (
                key[0], v, ("%.2f" % old) if old is not None else "none",
                " ".join("%.2f" % rd[t] for t in sorted(rd))))
    elif not new and (old is not None or (key[1] and _probe_start())):
        m["obs"][key] = min(db, (old if old is not None else db * PKW2_PHAL_K) * PKW2_PROBE_K)


def speed(tac, m, u):
    """u's march speed: observed for its phalanx state, else db walk (x PKW2_PHAL_K with the phalanx on); never above
    the db walk."""
    db = walk_speed(tac, u)
    on = _phal_on(tac, u)
    v = m["obs"].get((u["id"], on))
    if v is None:
        return db * (PKW2_PHAL_K if on else 1.0)
    return min(db, v)


def march(tac, st, m1, members, target, fwd):
    """(waits, depth): no PKW1 wait (m1["wait"] emptied) and the block's common march depth for target (dot along
    fwd). members: the block units that walk in the wall (not attacking). Never raises."""
    m1["wait"] = set()
    if not members:
        return set(), target
    try:
        return set(), _march(tac, st, members, float(target), fwd)
    except Exception as e:  # noqa: BLE001
        try:
            if not tac.__dict__.get("_pkw2_err"):
                tac.__dict__["_pkw2_err"] = True
                tac.log("PKW2 error: %s" % e)
        except Exception:  # noqa: BLE001
            pass
        return set(), target


def _march(tac, st, members, target, fwd):
    LK = _mod("twai_linekeep")
    PKW = _mod("twai_pikewall")
    CO = _mod("twai_formation")
    now = st.get("tick") or 0
    m = _mem(tac, now)
    prog = {u["id"]: LK.dot(LK.p_(u), fwd) for u in members}
    top = max(prog.values())
    counted = [u for u in members if prog[u["id"]] >= top - PKW.PKW1_CHASE_M]
    d, t0 = m.get("d"), m.get("t")
    fresh = d is not None and t0 is not None and 0 <= now - t0 <= PKW2_GAP_S
    if not fresh:
        d, m["hold"], m["stuck"] = None, None, set()
    long_hold = m.get("hold") is not None and now - m["hold"] >= CO.CO1_STUCK_S
    stuck = set()
    if d is not None:
        for u in counted:
            if not (long_hold or u["id"] in m["stuck"]):
                continue   # a new stuck member only after a hold of CO1_STUCK_S; latched while it gains too little
            g = CO.gain(tac, u["id"], now, fwd)
            if d - prog[u["id"]] > PKW2_LEAD_M and g is not None and g < CO.CO1_STUCK_M:
                stuck.add(u["id"])
        if len(stuck) >= len(counted):
            stuck = set()
    for uid in sorted(stuck - m["stuck"]):
        tac.log("PKW2: %s does not hold the block's march (gained under %d m in %d s)" % (
            uid, round(CO.CO1_STUCK_M), CO.CO1_STUCK_S))
    m["stuck"] = stuck
    if d is not None:
        for u in members:   # the observed speed of each member that had its slot ahead (it walked to it)
            observe(tac, m, u, now, d - prog[u["id"]])
    ref = [u for u in counted if u["id"] not in stuck] or counted
    rear_u = min(ref, key=lambda u: (prog[u["id"]], u["id"]))
    rear = prog[rear_u["id"]]
    v = min(speed(tac, m, u) for u in ref)
    dt = max(0, now - t0) if fresh else 0
    if d is None:
        d = min(target, rear + PKW2_LEAD_M)
    if target < d - PKW2_BACK_M:
        d = target   # the line falls back: at once
    elif target > d:
        d = max(d, min(target, d + v * dt, rear + PKW2_LAG_M))   # smooth; it stands only while one lags > LAG
    d = max(d, min(target, rear))   # never behind the rearmost counted member (no walk back)
    lag = d - rear
    if m.get("hold") is None and target > d + 0.5 and lag >= PKW2_LAG_M - 0.5:   # d stands at the lag cap
        m["hold"] = now
        tac.log("PKW2: block holds its march depth for %s (%d m behind, march %.2f m/s)" % (
            rear_u["id"], round(lag), v))
    elif m.get("hold") is not None and (lag < PKW2_LAG_M - 2.0 or target <= d + 0.5):   # log hysteresis only
        tac.log("PKW2: block marches on (%s back within %d m after %d s)" % (rear_u["id"], round(PKW2_LAG_M),
                                                                         now - m["hold"]))
        m["hold"] = None
    m["d"], m["t"] = d, now
    return d
