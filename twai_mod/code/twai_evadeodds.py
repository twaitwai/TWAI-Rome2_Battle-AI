"""twai_evadeodds.py - SV2 fix 19.11. (owner S6): a missile rider evades enemy cavalry only without clear superiority.

Before SV1/SV2 evade a cavalry threat (SV1's closing forecast or twai_skirmintent.ring) or an unwanted melee contact,
and before the SV2 hammer abort: the force ratio with twai_gangpower.strength (as F3, FE1 and SD1 W1a).
Fix 19.11. (game test 20261119_113034, owner: foot no longer counts with its strength against riders):
- A helper joins only when it reaches the rider no later than the threat's contact time (the "contact in X s" of the
  SV1/SV2 threat text, 0 in melee contact) plus SV2_ODDS_SLACK_S, at its charge or run speed. Enemy helpers alike.
- Own side: the rider plus own CAVALRY that joins in time, each with its gang strength against the threat and the
  enemy helpers. Own foot never adds melee strength. A shooter that does not join (foot or cav) adds at most
  SV2_ODDS_SHOOT_CAP. Units in melee with another enemy do not count.
- Enemy side: every free enemy unit that joins the rider in time or can shoot it (in the strength load, conservative).
Ratio >= SV2_ODDS_R: no evade from that threat, the rider keeps its task (logged). Below: evade as before.
Used by twai_skirmevade._apply (hold) and twai_skirmintent.abort_start. Never raises (SV.apply catches).
"""
import math
import re
import sys

SV2_ODDS_ON = True         # SV2 fix 19.11. (owner S6): no evade from a threat the rider's side clearly beats
SV2_ODDS_R = 1.5           # owner S6 (as SD1 W1a): own side this many times the enemy side: no evade
SV2_ODDS_PAD_M = 10.0      # a shooter can hit the other side within its range + this
SV2_ODDS_SLACK_S = 1.0     # fix 19.11.: a helper counts when it reaches the rider within the threat's contact time + this
SV2_ODDS_SHOOT_CAP = 0.25  # fix 19.11.: a shooter that does not join in melee adds at most this much
SHOOTERS = ("missile_inf", "missile_cav", "javelin_inf")
_TTC = re.compile(r"contact in ([0-9.]+) s")


def _T():
    return sys.modules.get("twai_tactics") or __import__("twai_tactics")


def _SV():
    return sys.modules.get("twai_skirmevade") or __import__("twai_skirmevade")


def _p(u):
    return (u["x"], u["z"])


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _ok(u):
    return u is not None and (u.get("men") or 0) > 0 and not u.get("routing") and u.get("visible") is not False


def _speed(tac, x):
    d = tac.db.get(x.get("type")) or {}
    return float(d.get("speed_charge") or d.get("speed_run") or 5.0)


def shoots(tac, x, tgt):
    """x can shoot tgt now: missile role, ammunition, range + SV2_ODDS_PAD_M."""
    a = x.get("ammo")
    if (a is not None and float(a) <= 0) or tac.db.role_of(x) not in SHOOTERS:
        return False
    r = float(x.get("range") or ((tac.db.get(x.get("type")) or {}).get("missile") or {}).get("range") or 0)
    return r > 0 and _d(_p(x), _p(tgt)) <= r + SV2_ODDS_PAD_M


def ttc(tac, t):
    """Seconds until threat t reaches the rider: 0 in melee contact, else the "contact in X s" of its text, else
    (distance - contact) / the enemy's charge speed."""
    why = str(t[2] or "")
    if why == "in melee contact":
        return 0.0
    m = _TTC.search(why)
    if m:
        return float(m.group(1))
    return max(0.0, float(t[1] or 0.0) - _T().CONTACT) / max(1.0, _speed(tac, t[0]))


def joins(tac, x, u, secs):
    """x reaches melee with rider u within secs at its charge or run speed."""
    return _d(_p(x), _p(u)) <= _T().CONTACT + (secs + SV2_ODDS_SLACK_S) * _speed(tac, x)


def sides(tac, st, u, e, foes, secs):
    """(own cavalry that joins, own shooters that do not join, enemy helpers of e) for the fight u against e."""
    T, SV = _T(), _SV()
    own = [x for x in tac.own(st) if x["id"] != u["id"] and _ok(x)]
    others = [f for f in foes or () if f.get("side") == "E" and f["id"] != e["id"] and _ok(f)]
    free = [x for x in own if not any(_d(_p(x), _p(f)) < T.CONTACT for f in others)]
    cav = [x for x in free if T.is_cav(SV._role(tac, x)) and joins(tac, x, u, secs)]
    shot = [x for x in free if x not in cav and shoots(tac, x, e)]
    helpers = [f for f in others if not any(_d(_p(f), _p(x)) < T.CONTACT for x in own)
               and (joins(tac, f, u, secs) or shoots(tac, f, u))]
    return cav, shot, helpers


def ratio(tac, st, u, e, foes, secs):
    """(force ratio, team, helpers): the rider and joining own cavalry with full gang strength, other shooters capped."""
    GP = sys.modules.get("twai_gangpower") or __import__("twai_gangpower")
    cav, shot, helpers = sides(tac, st, u, e, foes, secs)
    k = sum(GP.strength(tac, m, e, helpers) for m in [u] + cav) * GP.flank_u(tac, [u] + cav, [e] + helpers)   # GP2
    k += sum(min(SV2_ODDS_SHOOT_CAP, GP.strength(tac, m, e, helpers)) for m in shot)
    return k, [u] + cav + shot, helpers


def hold(tac, st, u, t, foes, now):
    """SV1 threat t, or None when the rider's side beats a cavalry threat or an unwanted melee contact by
    SV2_ODDS_R (logged: the rider keeps its task)."""
    if not SV2_ODDS_ON or t is None:
        return t
    SV, T, e = _SV(), _T(), t[0]
    if not (t[2] == "in melee contact" or T.is_cav(SV._role(tac, e))):
        return t
    secs = ttc(tac, t)
    k, team, helpers = ratio(tac, st, u, e, foes, secs)
    if k < SV2_ODDS_R:
        return t
    SV._say(tac, ("sv2odds", u["id"], e["id"], tuple(x["id"] for x in team)), "SV2: %s keeps its task against %s "
            "(%s): own %s x %s ratio %.1f (S6, %.1f needed, helpers within %.1f s), no evade" % (
                u["id"], e["id"], t[2], "+".join(x["id"] for x in team),
                "+".join([e["id"]] + [f["id"] for f in helpers]), k, SV2_ODDS_R, secs + SV2_ODDS_SLACK_S))
    return None
