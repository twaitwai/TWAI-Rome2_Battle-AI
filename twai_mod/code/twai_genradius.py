"""twai_genradius.py: GN2 (owner 21.11., game test 20261121_202222: GN1 "2 against 1" took the general 190 m from his
place behind the centre, SU1 covered, a faster rider caught his unit and he lost 7 of 35 men). Switch GN2_ON.
Home = his GE4 slot behind the centre of line 1 (centroid(line1) - fwd * GENERAL_BACK); without GE4 or line 1 the old
slot (front_ref - GENERAL_ENGAGE_BACK with FRONT_FOLLOW, else centroid or anchor - GENERAL_BACK).
Gate (start of a GN1 job or an SU1 cover or strike): the target lies within GN2_RADIUS_M of home (plus GN2_MARGIN_M,
logged) and no free enemy
rider (as fast or faster, not the target) cuts off the way back (twai_genguard.cuts_off, GE3's time loss).
Running job: ends beyond GN2_RADIUS_M + GN2_SLACK_M from home or when a rider cuts off the way back; never while he is
in melee (GE2 rule 3c). Hooks: twai_genplus (_start, _keep) and twai_support (general). Never raises: on an error the
old rule applies. No import of twai_tactics."""
import math
import sys

GN2_ON = True
GN2_RADIUS_M = 100.0      # owner proposal 21.11.: a job starts only this far from his place behind the centre
GN2_SLACK_M = 30.0        # a running job ends this much further out
GN2_MARGIN_M = 10.0       # SPG1 30.11. (game test 20261130_151845 B3: SU1 cover refused at 106 m): a start this far
                          # over GN2_RADIUS_M is allowed and logged (0 = the hard limit as before)


from twai_unitq import dist_pt as _d


from twai_unitq import xz_pos as _xz


from twai_unitq import module_of_tac as _T
from twai_unitq import mem_get as _mem_get   # P2b B mem


def _mem(tac):
    return _mem_get(tac, "gn2", lambda: {"said": {}, "err": False})


def _say(tac, key, text):
    s = _mem(tac)["said"]
    if key not in s:
        if len(s) > 40:
            s.clear()
        s[key] = 1
        tac.log(text)


def _gh6(tac, st, who, target):   # GH6 (twai_huntleash): records the leash event; never raises
    try:
        (sys.modules.get("twai_huntleash") or __import__("twai_huntleash")).leash(tac, st, who, target)
    except Exception:  # noqa
        pass


def _field(tac):
    GE = sys.modules.get("twai_genescape") or __import__("twai_genescape")
    return GE.field(tac) and not getattr(tac, "hopeless", False)


def home(tac, st, g=None):
    """His place behind the centre of line 1, or the old slot without GE4. GE4 fix 14.12.: with g and an assigned home
    (twai_genhome, 2+ generals in the field) the place behind his own line."""
    if g is not None:
        GH = sys.modules.get("twai_genhome") or __import__("twai_genhome")
        h = GH.point(tac, st, g) if GH.GE4_MULTI_ON else None
        if h is not None:
            return h
    T = _T(tac)
    GP = sys.modules.get("twai_genpos") or __import__("twai_genpos")
    fwd = tac.axes()[0]
    back = float(getattr(T, "GENERAL_BACK", 70.0))
    ln = [u for u in tac.with_role(st, "line1") if tac.alive(u)]
    if ln and GP.on(tac):                                   # GE4: centre of line 1
        c = (sum(u["x"] for u in ln) / len(ln), sum(u["z"] for u in ln) / len(ln))
        return (c[0] - fwd[0] * back, c[1] - fwd[1] * back)
    if getattr(T, "FRONT_FOLLOW", False) and tac.front_ref is not None:     # old slot
        eb = float(getattr(T, "GENERAL_ENGAGE_BACK", back))
        return (tac.front_ref[0] - fwd[0] * eb, tac.front_ref[1] - fwd[1] * eb)
    c = (sum(u["x"] for u in ln) / len(ln), sum(u["z"] for u in ln) / len(ln)) if ln else tuple(tac.anchor)
    return (c[0] - fwd[0] * back, c[1] - fwd[1] * back)


def _cutter(tac, st, g, p, h, foes, skip, full):
    GG = sys.modules.get("twai_genguard") or __import__("twai_genguard")
    own = tac.own(st)
    for e in foes:
        if (e["id"] != skip and not e.get("routing") and e.get("visible") is not False
                and tac.is_free_cav(e, own) and GG.cuts_off(tac, g, e, p, h, full)):
            return e
    return None


def start_ok(tac, st, g, p, foes, who, skip=None):
    """True: the job on the point p may start. False: refused (logged once per change). Never raises."""
    if not GN2_ON:
        return True
    try:
        if not _field(tac):
            return True
        h = home(tac, st, g)
        d = _d(h, p)
        if d > GN2_RADIUS_M + GN2_MARGIN_M:
            _say(tac, (who, "r"), "GN2: %s refused: %.0f m from his place behind the centre (limit %.0f m)"
                 % (who, d, GN2_RADIUS_M))
            _gh6(tac, st, who, skip)   # GH6: the hunt group re-checks without the general
            return False
        if d > GN2_RADIUS_M:   # SPG1: a few metres over the limit do not refuse the job
            _say(tac, (who, "m"), "GN2: %s allowed: %.0f m from his place, within the %.0f m margin over the limit "
                 "%.0f m" % (who, d, GN2_MARGIN_M, GN2_RADIUS_M))
        e = _cutter(tac, st, g, p, h, foes, skip, True)
        if e is not None:
            _say(tac, (who, "c", e["id"]), "GN2: %s refused: %s cuts off the way back" % (who, e["id"]))
            _gh6(tac, st, who, skip)
            return False
        s = _mem(tac)["said"]
        for k in [k for k in s if k[0] == who]:
            s.pop(k)
        return True
    except Exception as ex:  # noqa
        m = _mem(tac)
        if not m["err"]:
            m["err"] = True
            tac.log("GN2: error (%s: %s), old rule" % (type(ex).__name__, ex))
        return True


def end_why(tac, st, g, foes, who):
    """Why the running job ends (text, logged once), or None. In melee it is kept."""
    if not GN2_ON:
        return None
    try:
        if not _field(tac):
            return None
        NR = sys.modules.get("twai_noretreat") or __import__("twai_noretreat")
        if NR.touching(g, foes):
            return None
        h = home(tac, st, g)
        d = _d(h, _xz(g))
        why = None
        if d > GN2_RADIUS_M + GN2_SLACK_M:
            why = "%.0f m from his place" % d
        else:
            e = _cutter(tac, st, g, _xz(g), h, foes, None, False)
            if e is not None:
                why = "%s cuts off the way back" % e["id"]
        if why:
            tac.log("GN2: %s job ends: %s" % (who, why))
            _gh6(tac, st, who, None)
        return why
    except Exception:  # noqa
        return None
