"""twai_beachside.py - LND1 fix 14.12. (owner test 20261214_005304 battle 1): the water side of a village beach line.

Why: the AI defended the port village greek_minor_port_c and sent two ships from the west sea. The beach pick put the water point
and the hand point of the last metre on the ship's side of the beach line (type 19), 27 m off the line. On this map that side is
LAND: the line lies on the east coast of a peninsula and the western ships were on the town side of it. The game ignored the
move (the ship only turned to the ordered facing, `ordered=` stayed at the old turn point), the ship stood 61 s at its turn
point until the fallback hand-over, and the game AI planner then sailed it to the nearest water 160 m from the beach. A village
map has no radar picture (twai_karten minor_*), so the water grid of a city pick does not exist here.

Map data that does tell the sides (measured on greek_minor_port_c / roman_minor_port_b, which share the hint lines): the beach to
town approach path (hint type 36) runs a few metres INLAND of its beach line (type 19). The three ships that landed (sessions
20261213_155308, 20261213_172343, 20261214_005304 battle 2) sailed in on the side AWAY from that path (stage points 40 to 60 m
out, the path side negative), the two that failed (battle 1) came from the path side.

Rules (all behind switches, default ON, off = exactly the old code, never raises):
- LND1_SIDE_ON: a beach point whose approach path lies within LND1_SIDE_PAIR_M of it and on the ship's side is a LAND-side
  approach for that ship: the pick skips it (twai_landing._pick). If no beach is left, the old pick runs again (one log line).
  The last metre's water normal (twai_lastm.slot) points away from the approach path; a ship that stands on the land side of its
  slot line does no last metre (twai_lastm.start returns False: the old hand-over at the turn point, no 60 s idle).
- LND1_STUCK_ON: a ship in the slot leg of the last metre that stands still LND1_STUCK_TICKS ticks while still farther than
  LND1_LAST_STILL_M from its hand point is blocked (the game ignores a move to an unreachable point): hand-over at once, no wait
  for the 60 s fallback (twai_lastm.step).
Log prefix "LND1 side:". No state."""
import math

LND1_SIDE_ON = True        # owner 17.11.: new switches default ON; False = the old pick and the old last metre
LND1_SIDE_PAIR_M = 30.0    # guessed: an approach path (type 36) this close to a beach point is "its" path (measured pairs 5 to 13 m)
LND1_SIDE_MIN_M = 1.0      # guessed: the path must lie at least this far off the line (across the normal) to tell the side
LND1_STUCK_ON = True       # fix 14.12.: a blocked last metre hands over at once
LND1_STUCK_TICKS = 8       # guessed: ticks standing still after the order (the count restarts with a resend after 10 s: it must stay below)


def _norm(x, z):
    n = math.hypot(x, z)
    return (x / n, z / n) if n > 1e-9 else (0.0, 0.0)


def _closest(a, b, p):
    dx, dz = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dz * dz
    t = 0.0 if L2 <= 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / L2))
    return (a[0] + dx * t, a[1] + dz * t)


def land_sign(q, seg, apps):
    """+1 / -1: the approach path (type 36 lines `apps`) lies on the + / - side of seg's left normal (-dz, dx) seen from the beach
    point q; None: no path within LND1_SIDE_PAIR_M, or it is not clearly to one side, or seg is a point."""
    try:
        if seg is None or math.hypot(seg[1][0] - seg[0][0], seg[1][1] - seg[0][1]) <= 0.5:
            return None
        t = _norm(seg[1][0] - seg[0][0], seg[1][1] - seg[0][1])
        n = (-t[1], t[0])
        best = None
        for pl in apps or ():
            for a, b in zip(pl, pl[1:]):
                c = _closest(a, b, q)
                d = math.hypot(c[0] - q[0], c[1] - q[1])
                if d <= LND1_SIDE_PAIR_M and (best is None or d < best[0]):
                    best = (d, (c[0] - q[0]) * n[0] + (c[1] - q[1]) * n[1])
        if best is None or abs(best[1]) < LND1_SIDE_MIN_M:
            return None
        return 1.0 if best[1] > 0 else -1.0
    except Exception:  # noqa: BLE001
        return None


def water_n(q, seg, apps, n):
    """The unit normal n (any side) turned to point away from the approach path; (n, True) when the pair is known, else (n, False)."""
    s = land_sign(q, seg, apps)
    if s is None or not LND1_SIDE_ON:
        return n, False
    t = _norm(seg[1][0] - seg[0][0], seg[1][1] - seg[0][1])
    left = (-t[1], t[0])
    return (-left[0] * s, -left[1] * s), True


def ship_on_land_side(ship, q, seg, apps):
    """True when the ship stands on the approach path's side of the beach line at q (a straight run to the beach goes over land)."""
    if not LND1_SIDE_ON:
        return False
    s = land_sign(q, seg, apps)
    if s is None:
        return False
    t = _norm(seg[1][0] - seg[0][0], seg[1][1] - seg[0][1])
    left = (-t[1], t[0])
    return ((ship[0] - q[0]) * left[0] + (ship[1] - q[1]) * left[1]) * s > 0.0


def stuck(rs, d, still_m):
    """LND1_STUCK_ON: the slot leg stands still long enough, still farther than still_m from the hand point."""
    return bool(LND1_STUCK_ON and rs.get("leg") == "slot" and rs.get("still", 0) >= LND1_STUCK_TICKS and d > still_m)
