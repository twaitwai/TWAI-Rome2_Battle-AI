"""twai_whiteflag.py - WD3 (owner game test 20261125_203230, level easy): no white flag from evade moves while the
battle is not lost; "critical" needs the balance.

Bug: at 20:37:17 MD1 broke off A1.5's losing missile duel and SV1 ran the evade. At 20:37:19 the local review LR1
(rule 1, out of a lost duel) gave "A1.5 move to (128, -145)" and RW1 (twai_retreat.is_retreat) turned that move into
a withdraw from the field: "move 188 m farther from the enemy, battle critical, white flag". The army was winning:
the verdict said CRITICAL at balance 62:38 with 3 % losses, only because of a short loss burst (exchange -2 alone).

Rules with WD3_ON:
  A. RW1 rule 2 (a move away from the enemy is a retreat) turns a move into a withdraw only when the battle is really
     lost (tac.hopeless from CMD5c / LOST1 / the GU1 gated hopeless rule, or the verdict lost: twai_genstay.lost) or the
     unit itself is about to break (routing, or H1 level / break score at LOST1's wavering marks) and its move does not
     end behind the own line (within GW1's near distance, 250 m, of an own fighting unit). Never for a move of the
     local review (LR1) or the Python base plan (LV6) (their set_plan runs through local_set_plan). Unchanged: the
     hold profile (RW1 refuses the move), a lost battle (a move away is a real retreat, white flag), Claude's withdraw
     action. A move away in a critical battle not lost stays a move, also a far one (WD3 25.11.).
  B. LR1 rule 1 gives no directive for a unit whose evade SV1 already runs (twai_skirmevade.evading).
  C. twai_verdict: the total of the votes gives "critical" only with the balance at or below WD3_CRIT_BAL, a falling
     trend (trend vote -1) or at least WD3_CRIT_NEG core votes against us; else the level is "behind". One loss burst
     at a good balance is not critical. The "held" path (two core votes at -2) is unchanged.
Who reacts to the label: LR1 (parse_why "Battle state critical", no rule acts on it), the verdict's ask on a change
(C0r / review), CMD2 army_goal (behind and critical both give "win time"), twai_reserve ALL_IN_LEVELS (behind and
critical both), GE1 (twai_genfight: critical only), RW1 rule 2 (critical only, gated by A).
Switch WD3_ON False: everything as before. No import of twai_tactics.
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import twai_morx as MX   # MORX (e): score_off, the break score for an off-map decision
import math
import sys

WD3_ON = True            # WD3 (owner 25.11.: every new switch on)
WD3_CRIT_BAL = 50.0      # C: "critical" from the vote total needs the balance at or below this (guess: not ahead) ...
WD3_CRIT_NEG = 2         # ... or a falling trend, or this many core votes against us (one loss burst is one vote)
LOCAL_SOURCES = ("LR1", "LV6")


def _mod(name):
    m = sys.modules.get(name)
    if m is None:
        m = __import__(name)
    return m


from twai_unitq import dist_pt as _d


def local_set_plan(tac, plan, st, src):
    """LR1 / LV6: tac.set_plan with each directive marked by its local source (the key travels with a directive that
    waits in tac.directive_queue), so A never turns their moves into a withdraw. The logged answer is a copy."""
    if WD3_ON:
        for d in (plan or {}).get("directives") or []:
            if isinstance(d, dict):
                d["_wd3_src"] = src
    return tac.set_plan(plan, st)


def really_lost(tac):
    """A: the battle is lost (hopeless, verdict lost, endgame flight; twai_genstay.lost)."""
    try:
        return bool(_mod("twai_genstay").lost(tac))
    except Exception:  # noqa
        TRIP.note("T03-R4", "really_lost raised, hopeless fallback used", tac)
        return bool(getattr(tac, "hopeless", False))


def breaking(tac, u):
    """A: the unit is about to break: routing, or H1 level or break score at LOST1's wavering marks."""
    if TRIP.rt(u, "T01-604", "twai_whiteflag.breaking"):
        return True
    h1 = getattr(tac, "h1", None)
    if h1 is None:
        return False
    LC = _mod("twai_lostcheck")
    try:
        return ((h1.level(u["id"]) or 0) >= LC.LOST1_WAVER_LEVEL
                or (MX.score_off(tac, u["id"]) or 0) >= LC.LOST1_WAVER_SCORE)   # MORX (e): off-map rule, game rout signal
    except Exception:  # noqa
        return False


def behind_line(tac, u, to, own):
    """A: the target lies within GW1's near distance of an own fighting unit (not the unit itself, not withdrawn)."""
    wd = getattr(tac, "withdrawn", None) or ()
    mates = [a for a in own if a["id"] != u["id"] and a["id"] not in wd and (a.get("men") or 0) > 0
             and not TRIP.rt(a, "T01-605", "twai_whiteflag.behind_line")]
    if not mates:
        return None
    m = min(mates, key=lambda a: _d((a["x"], a["z"]), to))
    try:
        near = _mod("twai_genstay").near_m(tac)
    except Exception:  # noqa
        near = 250.0
    return m["id"] if _d((m["x"], m["z"]), to) <= near else None


def keeps_move(tac, u, d, own, foes):
    """Hook (twai_retreat.directives, retreat branch): True = this move stays a move (no white flag)."""
    if not WD3_ON:
        return False
    try:
        to = (float(d["x"]), float(d["z"]))
        src = d.get("_wd3_src")
        if src in LOCAL_SOURCES:
            why = "%s evade move" % src
        elif _mod("twai_giveup").hold_profile(tac) or really_lost(tac):
            return False     # hold: RW1 refuses the move as before; lost: a real retreat, white flag as before
        else:
            mate = behind_line(tac, u, to, own)
            if mate is not None:
                why = "battle not lost, it ends behind the own line (%s near)" % mate
            elif breaking(tac, u):
                return False
            else:
                why = "battle not lost and %s not breaking" % u["id"]
        said = tac.__dict__.setdefault("_wd3_said", set())
        key = (u["id"], round(to[0]), round(to[1]))
        if key not in said:   # once per unit and target (a queued directive comes back once more)
            said.add(key)
            tac.log("WD3: %s move to (%.0f, %.0f) stays a move, no white flag (%s)" % (u["id"], to[0], to[1], why))
        return True
    except Exception:  # noqa
        return False


def evading(tac, uid):
    """B: True while SV1 runs the evade of uid (LR1 rule 1 then gives no directive)."""
    if not WD3_ON:
        return False
    try:
        return bool(_mod("twai_skirmevade").evading(tac, uid))
    except Exception:  # noqa
        return False


def critical_ok(b, core, mod):
    """C (twai_verdict.judge, total path): True = a vote total at CRIT_TOTAL may be "critical"."""
    if not WD3_ON:
        return True
    return (b <= WD3_CRIT_BAL or (mod.get("trend") or 0) < 0
            or sum(1 for v in core.values() if v < 0) >= WD3_CRIT_NEG)
