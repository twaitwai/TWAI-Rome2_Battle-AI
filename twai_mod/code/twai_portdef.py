"""twai_portdef.py - VIL fix 14.12. (owner test 20261214_005304 battle 1): the village defence near the water meets enemy ships.

Why: the AI defended a port village while the player's ships lay at the jetty. Owner: "The AI land units all stood within missile
range of my ships (the ships shot them). Better stand further back in the village, towards the beaches, and block the streets from
the beaches in advance." VIL1 (twai_village) ignores ships completely: _his() drops them, so no gap was ranked by them and the
slots were chosen without any reach.

Two small extensions of the existing VIL1 groups, each behind its own switch (default ON, off = exactly the old code):
(a) PORTDEF_ON, reach: every move slot of a single own land unit in a VIL1 defence group (gap holder, missiles, reserve, general,
    riders) that lies within the missile reach of a living enemy ship (its position + the missile range of its unit type from
    the unit data, twai_unitq.db_range, + PORTDEF_MARGIN_M) is moved to the nearest point out of every ship's reach that lies inside
    the village ring: first straight away from the nearest ship, then towards the plaza (back in the village), at most
    PORTDEF_SHIFT_MAX_M. No such point: the slot stays (logged once). Attack groups (a unit in contact) are never touched.
    Hook: twai_village.groups right after the defence groups are built.
(b) PORTDEF_GAP_ON, beach gaps: a gap of the village ring that lies within PORTDEF_BEACH_M of a beach landing line (type 19) is a
    street out of the beaches. While the enemy has ships, VIL1's gap ranking (twai_village._threat) adds the power of those ships
    for such a gap (power / distance, as for a land unit), so the holders go to the beach exits before his men step ashore.
Log prefix "PORTDEF:". Memory tac._portdef (check test_twai_kf1_names). Never raises: on an error the old groups stay."""
import math

import twai_mapgate as MG   # VIL1 fix 15.12.: the one gate to the village map

PORTDEF_ON = True          # owner 17.11.: new switches default ON
PORTDEF_GAP_ON = True
PORTDEF_MARGIN_M = 30.0    # guessed: the reach is the missile range plus this (a ship moves and rows)
PORTDEF_RANGE_FALLBACK_M = 120.0   # guessed: a ship type without a missile range in the unit data (the tactician's own fallback is 120)
PORTDEF_SHIFT_MAX_M = 150.0        # guessed: a slot is moved at most this far out of the reach
PORTDEF_STEP_M = 10.0
PORTDEF_BEACH_M = 120.0    # guessed: a ring gap this close to a beach landing line is a beach exit
LBL = "PORTDEF: "


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _mem(tac):
    s = tac.__dict__.get("_portdef")
    if s is None:
        s = tac._portdef = {"tick": -1, "ships": [], "said": set(), "mid": None, "beach_gaps": set()}
    return s


def _say(tac, key, text):
    s = _mem(tac)
    if key in s["said"]:
        return
    s["said"].add(key)
    try:
        tac.log(LBL + text)
    except Exception:  # noqa: BLE001
        pass


def reach_of(tac, e):
    """Missile reach of an enemy ship: its type's missile range from the unit data (twai_unitq.db_range) else the guessed
    fallback, plus the margin."""
    try:
        import twai_unitq as Q
        r = Q.db_range(tac.db, e)
    except Exception:  # noqa: BLE001
        r = None
    return float(r or PORTDEF_RANGE_FALLBACK_M) + PORTDEF_MARGIN_M


def prepare(tac, st, m):
    """Once per tick before the village groups: the living enemy ships (id, position, reach, power) and the beach gaps of m."""
    try:
        s = _mem(tac)
        now = st.get("tick") or 0
        ships = []
        if PORTDEF_ON or PORTDEF_GAP_ON:
            for e in st.get("units") or ():
                if (e.get("side") == "E" and e.get("kind") == "ship" and (e.get("men") or 0) > 0 and not e.get("routing")
                        and e.get("visible") is not False):
                    try:
                        import twai_unitq as Q
                        pw = Q.power(tac, e)
                    except Exception:  # noqa: BLE001
                        pw = float(e.get("men") or 0)
                    ships.append({"id": e["id"], "p": (e["x"], e["z"]), "reach": reach_of(tac, e), "power": max(0.0, pw)})
        s["tick"], s["ships"] = now, ships
        m = MG.confirmed_for(tac, m, "PORTDEF beach gaps", st)   # VIL1 fix 15.12.: only VIL1's confirmed map (twai_mapgate)
        if m is None:
            s["mid"], s["beach_gaps"] = None, set()   # no map: no beach gaps (an earlier map was withdrawn)
        elif ships and s["mid"] != id(m):
            s["mid"] = id(m)
            s["beach_gaps"] = beach_gaps(m)
    except Exception as ex:  # noqa: BLE001
        _say(tac, "perr", "error (prepare): %r" % (ex,))


def beach_gaps(m):
    """Names of the ring gaps of the village model m within PORTDEF_BEACH_M of a beach landing line (type 19)."""
    out = set()
    try:
        import twai_landing as L
        lines = L.beach_lines(m, None)[0]
        pts = [q for pl in lines for q, _seg in L._samples(pl)]
        for g in getattr(m, "gaps", None) or ():
            if pts and min(_d(g["pt"], q) for q in pts) <= PORTDEF_BEACH_M:
                out.add(g.get("name"))
    except Exception:  # noqa: BLE001
        pass
    return out


def gap_bonus(tac, g):
    """twai_village._threat addend: the power of his ships per distance to a beach gap (0 for every other gap or no ships)."""
    try:
        if not PORTDEF_GAP_ON:
            return 0.0
        s = tac.__dict__.get("_portdef")
        if not s or not s["ships"] or g.get("name") not in s["beach_gaps"]:
            return 0.0
        return sum(x["power"] / max(30.0, _d(x["p"], g["pt"])) for x in s["ships"])
    except Exception:  # noqa: BLE001
        return 0.0


def in_reach(p, ships):
    return [x for x in ships if _d(p, x["p"]) <= x["reach"]]


def _inside(poly, p):
    c, n = False, len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]:
            c = not c
    return c


def safe_point(p, ships, m):
    """The nearest point to p out of every ship's reach and inside the village ring: straight away from the nearest ship, then
    towards the plaza; at most PORTDEF_SHIFT_MAX_M. None: no such point."""
    ring = [tuple(x) for x in (getattr(m, "ring", None) or ())]
    near = min(ships, key=lambda x: _d(p, x["p"]))
    away = (p[0] - near["p"][0], p[1] - near["p"][1])
    dirs = []
    n = math.hypot(*away)
    if n > 1e-6:
        dirs.append((away[0] / n, away[1] / n))
    pl = getattr(m, "plaza", None)
    if pl is not None and _d(p, pl) > 1.0:
        dirs.append(((pl[0] - p[0]) / _d(p, pl), (pl[1] - p[1]) / _d(p, pl)))
    best = None
    for dv in dirs:
        k = PORTDEF_STEP_M
        while k <= PORTDEF_SHIFT_MAX_M + 1e-6:
            c = (p[0] + dv[0] * k, p[1] + dv[1] * k)
            if not in_reach(c, ships) and (len(ring) < 3 or _inside(ring, c)):
                if best is None or k < best[0]:
                    best = (k, c)
                break
            k += PORTDEF_STEP_M
    return best[1] if best else None


def apply(tac, st, m, out):
    """Hook of twai_village.groups after the defence groups: move slots out of the ships' reach. Returns out (same list)."""
    try:
        s = tac.__dict__.get("_portdef")
        if not PORTDEF_ON or not s or s["tick"] != (st.get("tick") or 0) or not s["ships"] or m is None:
            return out
        m = MG.confirmed_for(tac, m, "PORTDEF stand-back", st)   # VIL1 fix 15.12.: unconfirmed: no ring, no plaza (safe_point needs none)
        by = st.get("by_id") or {u["id"]: u for u in st.get("units") or ()}
        for g in out:
            us = g.get("units") or ()
            to = g.get("to")
            if g.get("task") != "move" or not to or len(us) != 1:
                continue
            u = by.get(us[0])
            if u is None or u.get("side") != "A" or u.get("kind") == "ship":
                continue
            hit = in_reach(to, s["ships"])
            if not hit:
                continue
            sp = safe_point(to, s["ships"], m)
            if sp is None:
                _say(tac, "no" + us[0], "%s: its slot (%.0f, %.0f) is within the reach of ship %s, no point out of reach inside the village: "
                     "the slot stays" % (us[0], to[0], to[1], hit[0]["id"]))
                continue
            _say(tac, "mv%s_%d_%d" % (us[0], round(sp[0] / 20.0), round(sp[1] / 20.0)),
                 "%s: its slot (%.0f, %.0f) is %.0f m from ship %s (reach %.0f m): it stands back at (%.0f, %.0f)" % (
                     us[0], to[0], to[1], _d(to, hit[0]["p"]), hit[0]["id"], hit[0]["reach"], sp[0], sp[1]))
            g["to"] = [sp[0], sp[1]]
            for ps in g.get("positions") or ():
                if ps.get("unit") == us[0]:
                    ps["x"], ps["z"] = sp[0], sp[1]
    except Exception as ex:  # noqa: BLE001
        _say(tac, "aerr", "error (apply): %r" % (ex,))
    return out
