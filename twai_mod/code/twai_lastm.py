"""twai_lastm.py - LND1 fix 13.12. "last metre" (log prefix "LND1 last metre:", switch twai_landing.LND1_LAST_ON).

Why: no script order lands a ship (a move onto the exact landing spot stops about 8 m short, SHIP_landing.md section 10/11).
Only the game AI planner (way C) lands a ship, and while it holds a ship it re-orders the whole AI land army. Today the
hand-over comes 100 to 200 m off the beach and the planner needs about 60 s to land: the army is pulled for that whole minute.

What this does (owner idea 13.12.): before the way C hand-over TWAI sails the ship itself right up to the map's beach landing
line (hint type 19, the lines the game's own landings use), FACING THE LINE AT 90 DEGREES, and hands it over only then. The
planner has only the last few metres to make, so the pull window shrinks to seconds.
1. Slot: the point of the nearest type 19 polyline closest to the chosen beach point (twai_landing.beach_lines, the same lines
   and the same cache as the beach pick, no second map load). Ships of one landing get slots LND1_LAST_GAP_M apart along the
   line, never off its end. A walled city keeps the harbour-only rule (twai_landing.harbour_in must hold at the slot).
2. Two legs, both plain move orders with an angle (the bridge reads it like the state bearing: 0 = +z, clockwise, as
   twai_exec.bearing_of): the stage point LND1_LAST_STAGE_M out along the water side normal, then the slot (the engine stops the
   ship about 8 m short). With an enemy ship near (twai_landing.foe_near) no stage point: straight to the slot.
3. Hand-over (the existing twai_landing.way_c, unchanged): close to the slot and facing the line, or standing still near the
   slot, or LND1_LAST_MAX_S seconds in the legs.
4. Measure: the tick the planner takes the ship is kept; at the flip (Tactician.ship_handover land stage) the log says how many
   seconds the planner needed. That is the pull window.
Whether the ship may land at all stays with the harbour-only rule and rule B (a war ship that fights, an army that gave up: no last
metre). No type 19 line near the beach point, the planner busy with another landing, or the switch off: the old hand-over.
Never raises into the tactician (every public function catches and falls back to the old way).
State: twai_landing.state(tac)["lm"] (no new tactician attribute)."""
import math

import twai_exec as X
import twai_mapgate as MG   # VIL1 fix 15.12.: the one gate to the village map
import twai_beachside as BSD   # fix 14.12.: the water side of a village beach line
from twai_unitq import dist_pt as _d


def _L():
    import twai_landing as L   # lazy: twai_landing imports this module at its top
    return L


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _lm(tac):
    s = _L().state(tac)
    r = s.get("lm")
    if r is None:
        r = s["lm"] = {"slots": {}, "ships": {}, "hand": {}, "did": set(), "said": set()}
    return r


def _say(tac, key, text):
    r = _lm(tac)
    if key not in r["said"]:
        r["said"].add(key)
        tac.log("LND1 last metre: " + text)


def model(tac):
    """The map model the beach pick used: the village model, else the city model."""
    try:
        import twai_village as V
        if V.village(tac):
            m = MG.confirmed_model(tac, "LND1 last metre")   # VIL1 fix 15.12.: only VIL1's confirmed map (twai_mapgate)
            if m is not None:
                return m
    except Exception:  # noqa: BLE001
        pass
    return getattr(tac, "city", None)


# ---------------------------------------------------------------- geometry

def _norm(a, b):
    n = math.hypot(a, b)
    return (a / n, b / n) if n > 1e-9 else (0.0, 0.0)


def _length(pl):
    return sum(_d(pl[k], pl[k + 1]) for k in range(len(pl) - 1))


def nearest(lines, q):
    """(index, arclength s, point, distance) of the point on the polylines `lines` closest to q, or None."""
    best = None
    for i, pl in enumerate(lines):
        acc = 0.0
        for k in range(len(pl) - 1):
            a, b = pl[k], pl[k + 1]
            ln = _d(a, b)
            if ln > 1e-9:
                t = max(0.0, min(1.0, ((q[0] - a[0]) * (b[0] - a[0]) + (q[1] - a[1]) * (b[1] - a[1])) / (ln * ln)))
                pt = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                dd = _d(pt, q)
                if best is None or dd < best[3]:
                    best = (i, acc + t * ln, pt, dd)
            acc += ln
    return best


def at(pl, s):
    """(point, segment) at arclength s of the polyline pl (clamped to its ends)."""
    acc = 0.0
    for k in range(len(pl) - 1):
        a, b = pl[k], pl[k + 1]
        ln = _d(a, b)
        if ln > 1e-9 and (s <= acc + ln or k == len(pl) - 2):
            t = max(0.0, min(1.0, (s - acc) / ln))
            return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t), (a, b)
        acc += ln
    return pl[0], None


def water_normal(seg, p, toward):
    """Unit normal of the line segment at p that points to the water side: toward the point `toward` (the ship's water point)."""
    if seg is None:
        return _norm(toward[0] - p[0], toward[1] - p[1])
    t = _norm(seg[1][0] - seg[0][0], seg[1][1] - seg[0][1])
    n = (-t[1], t[0])
    if (toward[0] - p[0]) * n[0] + (toward[1] - p[1]) * n[1] < 0.0:
        n = (-n[0], -n[1])
    return n


def facing(n):
    """The bearing (0 = +z, clockwise, like the bridge's) of a ship that looks straight at the line: against the water normal."""
    return X.bearing_of(-n[0], -n[1])


def _grid(tac, m):
    """The radar water grid of the beach pick when it exists (never built here), else None."""
    g = _L().state(tac).get("sea")
    return g if g is not None and g.get("mid") == id(m) and g.get("fine") is not None else None


def slot(tac, m, u, j):
    """The slot of ship u: dict(p, n, ang, stage, pl, s) or None (no type 19 line near, no free place). Kept per ship."""
    L, uid = _L(), u["id"]
    r = _lm(tac)
    if uid in r["slots"]:
        return r["slots"][uid]
    lines = [pl for pl in (L.beach_lines(m, L.state(tac))[0] or []) if len(pl) >= 2]
    nr = nearest(lines, j["q"]) if lines else None
    if nr is None or nr[3] > L.LND1_LAST_NEAR_M:
        return None
    i, s0 = nr[0], nr[1]
    pl, tot, g = lines[i], _length(lines[i]), L.LND1_LAST_GAP_M
    taken = [x["p"] for k, x in r["slots"].items() if k != uid and x["pl"] == i]
    walled = L.walled_model(m)
    toward = tuple(j.get("off") or _p(u))
    for k in range(0, int(tot / g) + 2):
        for s in ((s0,) if k == 0 else (s0 + k * g, s0 - k * g)):
            if s < 0.0 or s > tot:
                continue
            p, seg = at(pl, s)
            if _d(p, j["q"]) > L.LND1_LAST_NEAR_M or any(_d(p, t) < g - 1e-6 for t in taken):
                continue
            if walled and not L.harbour_in(m, p, seg):
                continue
            n = water_normal(seg, p, toward)
            n, paired = BSD.water_n(p, seg, L.beach_lines(m, L.state(tac))[1], n)   # fix 14.12.: away from the approach path (land side)
            stage = (p[0] + n[0] * L.LND1_LAST_STAGE_M, p[1] + n[1] * L.LND1_LAST_STAGE_M)
            gr = _grid(tac, m)
            if gr is not None and not L.sea_clear(gr, stage):
                stage = None   # no open water out there: straight to the slot
            h = (p[0] + n[0] * L.LND1_LAST_STANDOFF_M, p[1] + n[1] * L.LND1_LAST_STANDOFF_M)   # where landing ships lie (measured)
            r["slots"][uid] = {"p": p, "n": n, "h": h, "ang": facing(n), "stage": stage, "pl": i, "s": s, "paired": paired}
            return r["slots"][uid]
    return None


# ---------------------------------------------------------------- the legs

def may_land(tac, st, u):
    """Read-only copy of rb_gate's "may it land at all" parts (no bundle wait, no log): the army gives up, or a war ship that fights."""
    L = _L()
    if not L.LND1_RULEB_ON:
        return True
    if getattr(tac, "hopeless", False):
        return False
    c = L.rb_mode(tac, st)
    if L.LND1_RB_CALM_ON and c["mode"] == "r1" and L.rb_calm(tac, st):
        return False   # fix 15.12.: the land situation holds the ships at sea
    return not (c["mode"] == "r2" and u["id"] not in c["trn"])


def _go(tac, u, to, sl):
    """One run move to `to`, the ship facing the line at 90 degrees (the bridge's o=ID,move,x,z,run,angle,width)."""
    n, p = sl["n"], sl["p"]
    _L()._own_move(tac, u, to, (p[0] + n[0] * 10.0, p[1] + n[1] * 10.0), p)


def start(tac, st, u, j, o, why):
    """Hook of twai_landing.own_start (before the way C block). True: the last metre runs (step "last"), the caller returns."""
    try:
        L = _L()
        if not (L.LND1_LAST_ON and u.get("kind") == "ship" and j.get("q") and j.get("land")):
            return False
        uid, now = u["id"], st["tick"]
        if not may_land(tac, st, u) or not L._plan_free(tac, j):
            return False   # rule B / the planner busy with another landing: the old way (the ship waits at its turn point)
        m = model(tac)
        if m is None:
            return False
        sl = slot(tac, m, u, j)
        if sl is None:
            _say(tac, "none" + uid, "%s: no beach landing line (type 19) within %.0f m of its beach point (%.0f, %.0f) or no free "
                 "slot: hand-over as before" % (uid, L.LND1_LAST_NEAR_M, j["q"][0], j["q"][1]))
            return False
        if sl.get("paired") and BSD.LND1_SIDE_ON and (_p(u)[0] - sl["p"][0]) * sl["n"][0] + (_p(u)[1] - sl["p"][1]) * sl["n"][1] < 0.0:
            _say(tac, "side" + uid, "LND1 side: %s is on the land side of the beach line at (%.0f, %.0f) (the approach path lies on its side): no "
                 "straight last metre over land, hand-over as before" % (uid, sl["p"][0], sl["p"][1]))   # fix 14.12. (test 20261214_005304)
            return False
        r = _lm(tac)
        near_foe = L.foe_near(tac, st, u)
        stage = None if near_foe or _d(_p(u), sl["p"]) <= L.LND1_LAST_STAGE_M else sl["stage"]
        leg = "stage" if stage else "slot"
        r["ships"][uid] = {"t0": now, "leg": leg, "sent": now, "p": _p(u), "still": 0, "resend": 0, "why": why}
        _go(tac, u, stage or sl.get("h", sl["p"]), sl)
        o.update(step="last", t=now)
        tac.notes[uid] = "ship sails the last metre to the beach landing line at (%.0f, %.0f)" % sl["p"]
        tac.log("LND1 last metre: %s sails to the beach landing line: %s slot (%.0f, %.0f) %.0f m ahead, facing the line at %.0f deg%s"
                % (uid, ("stage point (%.0f, %.0f), then the" % stage) if stage else "straight to the", sl["p"][0], sl["p"][1],
                   _d(_p(u), sl["p"]), sl["ang"], ", enemy ship near: no stage point, no wait" if near_foe else ""))
        return True
    except Exception as e:  # noqa: BLE001
        tac.log("LND1 last metre error (start): %r" % (e,))
        return False


def step(tac, st, u, j, o):
    """Hook of twai_landing.own_step for step "last": switch to the slot leg, check the three hand-over reasons, then way C."""
    L = _L()
    try:
        r = _lm(tac)
        uid, now = u["id"], st["tick"]
        rs, sl = r["ships"].get(uid), r["slots"].get(uid)
        if rs is None or sl is None:
            return L.way_c(tac, st, u, j, "last metre state lost")
        if not may_land(tac, st, u):   # the army gave up / the ship became a fighting war ship: no landing now
            o.update(step="sea", t=now, wait=True)
            return None
        p = _p(u)
        rs["still"] = rs["still"] + 1 if now - rs["sent"] >= 2 and _d(p, rs["p"]) < 1.0 else 0   # "moving" reads false one tick after an order
        rs["p"] = p
        tac.notes[uid] = "ship sails the last metre to the beach landing line at (%.0f, %.0f)" % sl["p"]
        if rs["leg"] == "stage" and sl["stage"] and (_d(p, sl["stage"]) <= L.LND1_LAST_STAGE_TOL_M or rs["still"] >= 2
                                                        or L.foe_near(tac, st, u)):
            rs.update(leg="slot", sent=now, still=0, resend=0)
            _go(tac, u, sl.get("h", sl["p"]), sl)   # fix 13.12. (test 20261213_155308): a move onto the shore line was ignored, the hand point lies on water
        d = _d(p, sl.get("h", sl["p"]))   # measured 13.12.: the hand point, LND1_LAST_STANDOFF_M off the line (the engine stops there)
        dev = X.angle_diff(u.get("bearing"), sl["ang"])   # degrees off "straight at the line" (None bearing: 180)
        why = None
        if d <= L.LND1_LAST_HAND_M and dev <= L.LND1_LAST_ANG_DEG:
            why = "close to the slot and facing the line"
        elif rs["leg"] == "slot" and rs["still"] >= 2 and d <= L.LND1_LAST_STILL_M:
            why = "stands still near the slot"
        elif BSD.stuck(rs, d, L.LND1_LAST_STILL_M):   # fix 14.12.: the game ignores a move to an unreachable point: no 60 s wait
            why = "stands still %d ticks, %.0f m from the hand point: blocked, no wait for the fallback" % (rs["still"], d)
        elif now - rs["t0"] >= L.LND1_LAST_MAX_S:
            why = "%d s in the last metre, fallback" % (now - rs["t0"])
        if why is None:
            if rs["leg"] == "slot" and rs["still"] >= 2 and rs["resend"] < 2 and now - rs["sent"] >= L.LND1_LAST_RESEND_S:
                rs.update(sent=now, resend=rs["resend"] + 1)
                _go(tac, u, sl.get("h", sl["p"]), sl)   # fix 13.12. (test 20261213_155308): a move onto the shore line was ignored, the hand point lies on water
            return None
        tac.log("LND1 last metre: %s hand-over at %.0f m from the beach line, facing %.0f deg off 90 (%s)" % (uid, _d(p, sl["p"]), dev, why))
        r["did"].add(uid)
        r["ships"].pop(uid, None)
        return L.way_c(tac, st, u, j, "has sailed the last metre, %.0f m from the beach landing line at (%.0f, %.0f)" % (
            d, sl["p"][0], sl["p"][1]))
    except Exception as e:  # noqa: BLE001
        tac.log("LND1 last metre error (step): %r" % (e,))
        try:
            return L.way_c(tac, st, u, j, "last metre failed")
        except Exception:  # noqa: BLE001
            o.update(step="sea", wait=True)   # the existing retry takes it from there
            return None


def hand(tac, st, uid):
    """Hook of twai_landing._plan_start: the planner takes ship uid now (the start of the pull window)."""
    try:
        if _L().LND1_LAST_ON:
            r = _lm(tac)
            r.get("beach", {}).pop(uid, None)   # fix 14.12.: a new hand-over starts the beaching watch afresh
            r.pop("back_said", None)
            r["hand"][uid] = st["tick"]
    except Exception:  # noqa: BLE001
        pass


def beached(tac):
    """Fix 14.12. (twai_landing.LND1_BEACH_ON): ids of the ships that beached (sticky until the next hand-over or the landing). Empty with the
    switch off. Never raises."""
    try:
        if not _L().LND1_BEACH_ON:
            return set()
        return {k for k, v in (_lm(tac).get("beach") or {}).items() if v.get("t") is not None}
    except Exception:  # noqa: BLE001
        return set()


def beach(tac, st, u, j, o):
    """Fix 14.12. (owner rule 14.12., test 20261214_005304 battle 2: the game stood the ship still ~20 s, ran it onto the beach in the last 5 s,
    TWAI saw "landed" 32 to 38 s after the hand-over and the army was pulled all that time). Hook of twai_landing._plan_step, every tick
    while the ship is with the planner. A ship that has a slot (the last metre ran) BEACHES when, all at once: its distance from the beach
    line (along the slot's water normal) is within LND1_BEACH_M, it faces the line within LND1_BEACH_ANG_DEG of "straight at it", and that
    distance fell on each of the last LND1_BEACH_TICKS ticks (LND1_BEACH_STEP_M each, LND1_BEACH_FALL_M in total). Final per ship (a
    beached ship cannot leave). Returns True when ship u has beached (now or before). Whether the army goes back to TWAI is
    twai_landing.beach_back's rule (every ship with the planner beached, none still sailing in); this logs it once. Never raises."""
    try:
        L = _L()
        r = _lm(tac)
        b = r.setdefault("beach", {})
        uid, now = u["id"], st["tick"]
        rec = b.get(uid)
        if rec is None:
            rec = b[uid] = {"h": [], "t": None}
        if rec["t"] is None:
            sl = r["slots"].get(uid)
            if sl is None or u.get("kind") != "ship":
                return False   # no last metre (no slot): the old behaviour, only the landed flip ends it
            p = _p(u)
            d = (p[0] - sl["p"][0]) * sl["n"][0] + (p[1] - sl["p"][1]) * sl["n"][1]   # metres off the line, water side positive
            h = rec["h"]
            if not h or h[-1][0] != now:
                h.append((now, d))
                del h[:-L.LND1_BEACH_TICKS]
            dev = X.angle_diff(u.get("bearing"), sl["ang"])
            falling = (len(h) >= L.LND1_BEACH_TICKS and h[-1][0] - h[0][0] <= 2 * (L.LND1_BEACH_TICKS - 1)
                       and all(h[i][1] - h[i + 1][1] >= L.LND1_BEACH_STEP_M for i in range(len(h) - 1))
                       and h[0][1] - h[-1][1] >= L.LND1_BEACH_FALL_M)
            if not (d <= L.LND1_BEACH_M and dev <= L.LND1_BEACH_ANG_DEG and falling):
                return False
            rec.update(t=now, d=d, dev=dev)
            if not L.beach_back(tac, st):
                others = sorted(k for k in L._plan_ships(tac) if k not in beached(tac)) or L._pending(tac, st, uid)
                tac.log("LND1 last metre: %s beaching at %.0f m, facing %.0f deg off 90: the army stays with the busy window until %s "
                        "beached too (%d s after the hand-over)" % (uid, d, dev, ", ".join(others) or "the other ships", now - r["hand"].get(uid, now)))
        if not r.get("back_said") and uid in L.beach_back(tac, st):
            r["back_said"] = True
            tac.resend_at = now + 1   # every land order goes out again, as after a pulled army
            tac.log("LND1 last metre: %s beaching at %.0f m, facing %.0f deg off 90: the army goes back to TWAI (%d s after the hand-over)" % (
                uid, rec["d"], rec["dev"], now - r["hand"].get(uid, now)))
        return True
    except Exception as e:  # noqa: BLE001
        tac.log("LND1 last metre error (beach): %r" % (e,))
        return False


def landed(tac, st, uid):
    """Hook of Tactician.ship_handover (the troops are on land): how long the planner needed after the hand-over."""
    try:
        r = _lm(tac)
        t = r["hand"].pop(uid, None)
        r.get("beach", {}).pop(uid, None)   # fix 14.12.
        if _L().LND1_LAST_ON and t is not None:
            tac.log("LND1 last metre: %s landed %d s after the hand-over%s" % (
                uid, st["tick"] - t, "" if uid in r["did"] else " (no last metre: handed over at the turn point)"))
    except Exception:  # noqa: BLE001
        pass
