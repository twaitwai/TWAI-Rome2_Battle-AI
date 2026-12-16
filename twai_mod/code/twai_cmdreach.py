"""twai_cmdreach.py - a sector's own power counts a unit by its reach (the CMD1 fix of 15.12., no own ID; game test
20261215_083702, village battle), so "strong" means local strength.

Why: the left sector read "own 18 (...) 15488 vs 4 (...) 1777 strong" while A1.2 stood held in melee ("ARB3: A1.2 held in
melee ... no relief" 14 times between 08:45:22 and 08:47:53, CMD2 "line2 relieve"). The "strong" units were columns 300 to
450 m away (A1.10 at (398, 12), A1.19 at (453, 110) at 08:46:01): the sum of CMD1 counted every own unit of the lateral
band, wherever it stood. They could not arrive in time, so no relief came and the class said nothing was wrong.

What (switch CMD1R_ON, one call in twai_command.build): in a sector where a fight is going on (an enemy within CONTACT of
an own unit of the sector) every own unit that is not in contact counts with a weight by its ride time to the nearest
fighting enemy (distance / speed_run of the unit json, the same measure as the CMD3 offers):
  weight 1 up to REACH_FULL_S (30 s = CMD5_HARM_S, the harm time of a request with unknown loss), falling in a straight
  line to 0 at REACH_ZERO_S (120 s = CMD3_HARM_CAP, the longest harm window: a helper later than that comes for nothing).
A unit in contact counts 1, a unit without a speed counts 1 (unknown reach is not cut), a sector without a fight counts
every unit 1 (before the first contact nobody is "far": the approach is unchanged).
The board sector keeps "own_power" (the plain sum: twai_cmdassign and twai_cmdbig subtract single units from it) and adds
"reach_power" (the weighted sum) and "far" ([[uid, eta_s, weight], ...] of the units with a weight under 1, nearest
first: the units a relief can ask for are the ones missing there). "ratio" and "cls" (and so cls_stable, CMD2's goal,
the reserve commit) are taken from "reach_power". The sector log line adds ", reach N (far A1.10 49 s, ...)" only when
the two sums differ. Switch off: reach_power = own_power, far empty, the line as before.
Never raises (the plain sum on an error). No import of twai_tactics.
"""
import twai_cmdboard as CB
import twai_cmdhelp as CH
from twai_unitq import dist_pt as _d
from twai_unitq import xz_float as _p

CMD1R_ON = True
REACH_FULL_S = CH.CMD5_HARM_S    # 30: weight 1 up to this ride time
REACH_ZERO_S = CB.CMD3_HARM_CAP  # 120: weight 0 from this ride time
FAR_LOG = 4                      # units named in the log line


def weight(eta):
    """1 up to REACH_FULL_S, 0 from REACH_ZERO_S, a straight line between; None (no speed) counts 1."""
    if eta is None or eta <= REACH_FULL_S:
        return 1.0
    if eta >= REACH_ZERO_S:
        return 0.0
    return (REACH_ZERO_S - eta) / float(REACH_ZERO_S - REACH_FULL_S)


def ride_s(tac, u, pts):
    """Seconds the unit needs to the nearest of the points (distance / speed_run), None without a speed."""
    sp = (tac.db.get(u.get("type")) or {}).get("speed_run") if u.get("type") else None
    if not sp or not pts:
        return None
    p = _p(u)
    return min(_d(p, q) for q in pts) / float(sp)


def sector(tac, mine, foes, in_contact, contact):
    """(reach power, far list) of the own units `mine` against the enemies `foes` of one sector."""
    full = sum(tac.power(u) for u in mine)
    if not CMD1R_ON or not mine or not foes:
        return full, []
    try:
        fight = [_p(e) for e in foes if any(_d(_p(e), _p(u)) < contact for u in mine)]
        if not fight:
            return full, []
        total, far = 0.0, []
        for u in mine:
            w, eta = 1.0, None
            if u["id"] not in in_contact:
                eta = ride_s(tac, u, fight)
                w = weight(eta)
            total += w * tac.power(u)
            if w < 1.0:
                far.append([u["id"], round(eta), round(w, 2)])
        far.sort(key=lambda f: (f[1], f[0]))
        return total, far
    except Exception:  # noqa: BLE001
        return full, []


def line_part(S):
    """The log suffix of a sector line: empty when the reach power is the plain sum."""
    rp = S.get("reach_power")
    if rp is None or rp == S.get("own_power") or not S.get("far"):
        return ""
    return ", reach %d (far %s%s)" % (rp, ", ".join("%s %d s" % (f[0], f[1]) for f in S["far"][:FAR_LOG]),
                                      ", ..." if len(S["far"]) > FAR_LOG else "")
