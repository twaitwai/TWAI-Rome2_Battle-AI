"""twai_vildef.py - VIL4h: village defence follow-ups (owner game test 07.12. midday, session 20261207_114542 battle D:
the AI defends the port village roman_minor_port_b, VIL4e holds the 4 street entries of the square). Owner: "Retreated
to the square and defended there, good. The ways to the point were sealed well." Four findings, each an extension of an
existing rule (CLAUDE.md rule 12), each behind its own switch:
(a) VIL4H_PATH_ON (lone unit, A1.3): a VIL1 reserve walking down a street to the square stood 90 s at (137, -23),
    180 m out, "PA1: goes round A1.12 (own) on the way to the slot", and was caught alone by E1.9. PA1 (field rule, live
    because a village runs the tactician's field branch) put side points 45 m beside own units that walked the same
    street. Now own units do not block the PA1 path of a unit in a VIL1 defence group (as missile foot and GN1's general
    already pass own units): st["vil4h_through"], hook in twai_village.groups, read in twai_patharound._route. Enemy
    units still block.
(b) VIL4H_LEND_ON (owner: "Hastati blocked the street where no enemies came, the Ensiferi in the east fought very,
    very tired"): H4 (twai_relief2) gets two village-defence extensions while VIL4e holds the square entries:
    - trigger: a foot unit in melee at "very tired" (fatigue VIL4H_TIRED) or worse also asks for a relief (H4's own
      "clearly losing" rule stays);
    - lender: when H4 finds no reliever, a VIL4e entry holder on a quiet street is lent: no enemy within
      VIL4H_QUIET_M of its street's outer point or VIL4H_SLOT_M of its slot, no free enemy closing in on the street
      within VIL4H_HEAD_M, every enemy within VIL4H_FAR_M bound in melee; not in melee, fresh (H4's rules), within H4's reach time. One claim: it becomes an
      ordinary H4 reliever ("Relief" group, H4's hand-over by the NR1 rule, the tired unit pulls back and rests).
    - VIL4e keeps the lent holder's entry (no refill) during the loan. The tired unit rests on the square ring behind
      the entries (rest_point, hook in Tactician.retreat_point), not at the field line-2 point.
    - Recall: the same street test fails (an enemy near the street or heading for it) ends the loan (H4 job end). Out of melee
      the holder walks back (VIL4e's sticky entry); in melee (VIL4e M1 never pulls a unit out of melee) its entry goes
      to the next free holder by VIL4e's own spare rule (logged).
(c) VIL4H_GENSIDE_ON (owner: "the general stood idle in the middle of the capture point and was attacked"): an enemy
    within VIL4H_GEN_NEAR_M of the general: he takes the spot of the capture point or of its VIL4H_SIDE_M ring with the
    fewest enemies near and the longest way to the nearest one, kept in rally reach of the wavering own units in melee
    near him (they may need his rally; sticky, hook in VIL4e's general branch). The trace confirmed: A1.1 stood at (45, -170), 6 m from the capture point
    (51, -169), "on slot" from 12:49 to 13:12, men 75 -> 38.
(d) VIL4H_ENDGAME_ON (owner: hammer over a free street): in a village defence the general is VIL4e's (VIL1 group),
    so general_groups (GE1 escape, H5, SU1 "general covers", the endgame mode) never runs for him, and SC2's endgame
    general (twai_streetcav2) runs only in the siege path: before VIL4h he never left the square. Now (VIL4e's general
    branch) a mounted general leaves through a free street entry (no enemy within VIL4H_FREE_M of its slot and of its
    outer point) and hammers an enemy bound with own foot from its rear (attack_from rear):
    - battle state lost (twai_verdict): any bound target, he goes on until the end (new target after each);
    - critical ("being lost"): fewer than VIL4H_CRIT_CROWD_N (2) other enemies within SC2_CROWD_M (40 m) of the
      target (battle D, critical from 12:53, had several enemies at every fought street: he stays), no free enemy
      cavalry near it, 50 %+ men (H5), not very tired;
    - else only when every enemy land unit is bound and the target is safe by the old strike clearance
      (Tactician.target_safe: no other enemy within 40 m: "a bound unit could break off and catch him"), no danger
      for the general (H5: free cavalry or missiles near).
    Not lost: the ride ends after VIL4H_RIDE_S without contact or when the target fails the rule; he rides back.
Memory tac._vil4h. Log prefix "VIL4h:". Never raises (old behaviour on an error). No import of twai_tactics."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys

import twai_genabil as GA   # GA3s: the general steps up for rally and inspire (no import of twai_tactics)

VIL4H_PATH_ON = True      # (a) owner 17.11.: new switches default ON (only better: see test_twai_vil4h)
VIL4H_LEND_ON = True      # (b)
VIL4H_GENSIDE_ON = True   # (c)
VIL4H_ENDGAME_ON = True   # (d)
VIL4H_BOX_KEEP_ON = True   # fix 09.12. (owner): the general guard box leaves the VIL4e entry holders in their slots
VIL4H_GEN_NORMAL_OFF_ON = True   # fix 09.12. (owner): the general starts a hammer only at battle state critical or lost
VIL4H_TIRED = 4.0         # (b) fatigue level "very tired" (twai_fatigue.LABELS[4]) or worse in melee asks for a relief
VIL4H_QUIET_M = 60.0      # (b) TWAI guess: no enemy this near the street's outer point (40 m out from the entry slot;
#                           RGL1's 100 m round the slot would reach the next entry's fight on a small square: the port
#                           village's entries lie 60 m apart) ...
VIL4H_SLOT_M = 30.0       # ... nor this near the entry slot (VIL1_FIGHT_M)
VIL4H_FAR_M = 200.0       # (b) TWAI guess: every enemy this near the street's outer point is bound ("bound or far")
VIL4H_HEAD_M = 250.0      # (b) TWAI guess: a free enemy this near that closed in on the slot ...
VIL4H_HEAD_S = 5          # ... over this many seconds ...
VIL4H_HEAD_GAIN_M = 5.0   # ... by at least this much heads for the street
VIL4H_REST_S = 30         # (b) RGL1_REST_S: a returned lender is not lent again for this long
VIL4H_FREE_S = 5          # (b) a lender out of an H4 job and out of contact this long is back: the loan ends
VIL4H_GEN_NEAR_M = 50.0   # (c) TWAI guess: an enemy this near the general's spot starts the side step
VIL4H_SIDE_M = 20.0       # (c) the side spots lie on this ring round the capture point (VIL4E_RING_M)
VIL4H_SIDE_FOE_M = 50.0   # (c) enemies this near a spot count against it ...
VIL4H_SIDE_FOE_W = 20.0   # ... this many metres of escape way each
VIL4H_SIDE_HYST_M = 10.0  # (c) a new spot must be this much better than the kept one
VIL4H_RALLY_M = 70.0      # (c) twai_genabil rally reach (INFO com_rally 75 m minus REACH_MARGIN_M 5 m) ...
VIL4H_RALLY_LEVEL = 4     # ... kept for own units in melee at this H1 level (wavering) or worse (they may need it)
VIL4H_FREE_M = 40.0       # (d) TWAI guess: a street entry is free with no enemy this near its slot and its outer point
VIL4H_OUT_M = 25.0        # (d) the general counts as out of the square this near the entry's outer point
VIL4H_RIDE_S = 90         # (d) not lost: no contact with the target this long after the start ends the ride
VIL4H_CRIT_CROWD_N = 2    # (d) critical: this many other enemies within SC2_CROWD_M (40 m) of the target keep him in the
#                           square (owner battle D: "so many of my units stood at each street that a bound one could
#                           have broken off"; D was critical from 12:53 on; SC2's own stop is 3)
VIL4H_INSIDE_ON = True    # (b) fix 09.12. (owner game test 20261209_010139: "the Hastati guarded the south street
#                           although no enemy ever came near it"): a foe already inside the square (within SB2_SQUARE_M
#                           of the capture point) does not make a street busy by the far, heading or race rules (only
#                           the near rule); the lender logs once why a holder is not lent
VIL4H_RELIEF_PATH_ON = True   # (a) fix 09.12. (same test: the H4 reliever A1.3 stood 10 min at (35, -195) "PA1: goes
#                           round A1.1 (own)"): in a VIL4e defence H4's foot relievers pass own units in PA1 too
LBL = "VIL4h: "


def _V():
    return sys.modules.get("twai_village") or __import__("twai_village")


def _VS():
    return sys.modules.get("twai_vilsquare") or __import__("twai_vilsquare")


from twai_unitq import mod_get as _mod


from twai_unitq import dist_pt as _d


from twai_unitq import xz_float as _p


def mem(tac):
    m = tac.__dict__.get("_vil4h")
    if m is None:
        m = tac.__dict__["_vil4h"] = {"lent": {}, "rest": {}, "free": {}, "side": None, "gen": None, "err": set(),
                                      "said": {}}
    return m


def _err(tac, where, e):
    m = mem(tac)
    if where not in m["err"]:
        m["err"].add(where)
        tac.log(LBL + "error in %s: %s: %s (old behaviour)" % (where, type(e).__name__, e))


def _cm():
    return _V()._contact() * _VS().VIL4E_CONTACT_K


def _live(foes):
    return [e for e in foes or () if not e.get("routing")]


def _bound(tac, e, own):
    """e is in melee with a living own unit (VIL1's fight distance)."""
    cm = _cm()
    return any(not TRIP.rt(u, "T01-587", "twai_vildef._bound") and _d(_p(u), _p(e)) < cm for u in own)


def box_drop(tac, free):
    """Fix 09.12. (VIL4H_BOX_KEEP_ON, owner: a blocking spear unit stayed not): the general guard box (Z13z7,
    general_guard_groups) takes no VIL4e entry holder out of its slot in a village defence. Never raises."""
    try:
        if not VIL4H_BOX_KEEP_ON or not defending(tac):
            return free
        hold = ((_V().state(tac).get("vil4e") or {}).get("hold")) or {}
        return [a for a in free if a["id"] not in hold]
    except Exception:  # noqa: BLE001
        return free


def defending(tac):
    """VIL4e holds the square entries of this village defence (VIL1 source, the AI defends)."""
    try:
        V = _V()
        if (tac.battle or {}).get("ai") != "defender" or not V.village(tac):
            return False
        s = V.state(tac)
        return bool(V._src(s) == V.SRC and (s.get("vil4e") or {}).get("on"))
    except Exception:  # noqa: BLE001
        return False


def _ents(tac, st):
    V = _V()
    s = V.state(tac)
    m = s.get("model")
    if m is None:
        return [], None, s
    return _VS().entries(tac, st, s, m), m, s


# ---------------------------------------------------------------- (a) street walk past own units
def through(tac, st, out):
    """Hook twai_village.groups (defence): the units of VIL1's defence groups pass own units in PA1
    (st["vil4h_through"], read in twai_patharound._route). Switch off: nothing set."""
    try:
        if VIL4H_PATH_ON and st is not None:
            ids = {uid for g in out or () for uid in g.get("units") or ()}
            if VIL4H_RELIEF_PATH_ON and defending(tac):   # fix 09.12.: H4's foot relievers walk their street too
                ids |= {j.get("rel") for j in _r2_jobs(tac).values() if j.get("rel") and not j.get("cav")}
            st["vil4h_through"] = sorted(ids)
    except Exception as e:  # noqa: BLE001
        _err(tac, "through", e)


# ---------------------------------------------------------------- (b) lend a quiet entry holder
def tired(tac, st, u):
    """H4 trigger: a very tired foot unit in melee in a village defence with VIL4e on asks for a relief too."""
    try:
        if not VIL4H_LEND_ON or not defending(tac):
            return False
        return _mod("twai_relief2")._fat(tac, u["id"]) >= VIL4H_TIRED
    except Exception as e:  # noqa: BLE001
        _err(tac, "tired", e)
        return False


def _heading(tac, e, slot, now):
    """e closed in on slot by VIL4H_HEAD_GAIN_M over VIL4H_HEAD_S (tac.poshist), within VIL4H_HEAD_M."""
    d = _d(_p(e), slot)
    if d > VIL4H_HEAD_M:
        return False
    ph = (getattr(tac, "poshist", None) or {}).get(e["id"]) or []
    old = [x for x in ph if now - x[0] >= VIL4H_HEAD_S]
    if not old:
        return False
    return _d((old[-1][1], old[-1][2]), slot) - d >= VIL4H_HEAD_GAIN_M


def threat(tac, st, x, foes, own, now, back_s=None):
    """(enemy, text) that makes the street of entry x not quiet, or None: one within VIL4H_QUIET_M of its outer point
    or VIL4H_SLOT_M of its slot, a free one within VIL4H_FAR_M of the outer point, or a free one closing in on it within
    VIL4H_HEAD_M. Fix 09.12. (VIL4H_INSIDE_ON): a foe inside the square counts by the near rule only."""
    slot = x["face"]
    ins = _inside(tac, foes)
    for e in _live(foes):
        d = _d(_p(e), slot)
        if d <= VIL4H_QUIET_M or _d(_p(e), x["slot"]) <= VIL4H_SLOT_M:
            return e, "%s %d m from it" % (e["id"], round(min(d, _d(_p(e), x["slot"]))))
        if e["id"] in ins:
            continue   # fix 09.12.: already past the entries (the square's reserve meets it), not on this street
        if back_s is not None and _mod("twai_vil5").quiet_on():
            continue   # VIL5 (point 4): the far rules give way to the race below
        if d <= VIL4H_HEAD_M and not _bound(tac, e, own):
            if d <= VIL4H_FAR_M:
                return e, "%s free %d m from it" % (e["id"], round(d))
            if _heading(tac, e, slot, now):
                return e, "%s heads for it (%d m)" % (e["id"], round(d))
    if back_s is not None and _mod("twai_vil5").quiet_on():
        return _mod("twai_vil5").race(tac, st, x, [e for e in foes if e["id"] not in ins] if ins else foes, own,
                                      back_s)
    return None


def _inside(tac, foes):
    """Fix 09.12. (VIL4H_INSIDE_ON): ids of the foes within SB2_SQUARE_M of the capture point (inside the square)."""
    try:
        if not VIL4H_INSIDE_ON:
            return set()
        m = _V().state(tac).get("model")
        if m is None:
            return set()
        R = _VS()._cp().SB2_SQUARE_M
        return {e["id"] for e in foes or () if _d(_p(e), m.plaza) <= R}
    except Exception as ex:  # noqa: BLE001
        _err(tac, "inside", ex)
        return set()


def lender(tac, st, foes, rmem, used, u, e, now):
    """H4 hook, when choose_foot found nobody: (cost, holder) of a VIL4e entry holder on a quiet street that relieves
    u against e, or None. The loan is written here (H4 makes the job and the Relief group right after)."""
    try:
        if not VIL4H_LEND_ON or not defending(tac):
            return None
        R2 = _mod("twai_relief2")
        ents, m, s = _ents(tac, st)
        if m is None:
            return None
        hold = (s.get("vil4e") or {}).get("hold") or {}
        by_e = {x["e"]: x for x in ents}
        own = tac.own(st)
        lm = mem(tac)
        busy = R2._busy(tac, rmem) | set(used) | set(tac.retreating) | set(lm["lent"])
        best = None
        for v in own:
            vid = v["id"]
            x = by_e.get(hold.get(vid))
            if x is None or vid == u["id"] or vid in busy or TRIP.rt(v, "T01-588", "twai_vildef.lender") or tac.is_general(v):
                continue
            if now - lm["rest"].get(vid, -10 ** 9) < VIL4H_REST_S or R2._resting(tac, rmem, vid, now):
                continue
            if R2._engaged(tac, v, foes) or R2._fat(tac, vid) > R2.R2_FRESH_MAX or not R2.strong(tac, v, u):
                continue
            if R2.CMDH.refuse(tac, st, v, "H4"):
                continue
            sp = R2._speed(tac, v)
            if not sp:
                continue
            t = threat(tac, st, x, foes, own, now, _d(_p(e), x["slot"]) / sp)   # VIL5: back from e
            if t is not None:
                if VIL4H_INSIDE_ON and lm["said"].get(("nolend", vid)) != t[0]["id"]:   # fix 09.12.: say why, once
                    lm["said"][("nolend", vid)] = t[0]["id"]
                    tac.log(LBL + "%s is not lent from the %s (not quiet: %s)" % (vid, x["name"], t[1]))
                continue
            eta = R2._d(v, e) / sp
            if eta > R2.R2_REACH_S:
                continue
            cost = eta + R2.R2_FAT_S * R2._fat(tac, vid) - R2.R2_MATCH_W * R2.T.matchup(
                tac.db, v, R2._role(tac, v), e, R2._role(tac, e))
            cost += R2.CA.lend_cost(tac, st, v, u, "H4", cost)
            if cost >= R2.CA.INF:
                continue
            if best is None or cost < best[0]:
                best = (cost, v, x)
        if best is None:
            return None
        cost, v, x = best
        lm["lent"][v["id"]] = {"e": x["e"], "name": x["name"], "for": u["id"], "foe": e["id"], "t0": now}
        tac.log(LBL + "%s holds the quiet %s (no enemy on it, none free or heading for it): lent to relieve %s "
                "(fatigue %.1f) against %s" % (v["id"], x["name"], u["id"], R2._fat(tac, u["id"]),
                                              e["id"]))
        return cost, v
    except Exception as ex:  # noqa: BLE001
        _err(tac, "lender", ex)
        return None


def _r2_jobs(tac):
    try:
        return _mod("twai_relief2")._mem(tac)["jobs"]
    except Exception:  # noqa: BLE001
        return {}


def recall(tac, st, job, foes):
    """H4 hook in _run_jobs: the reason text when the job's reliever is a VIL4h lender whose street is no longer quiet
    (the job ends), else None."""
    try:
        if not VIL4H_LEND_ON:
            return None
        ln = mem(tac)["lent"].get(job.get("rel"))
        if ln is None or ln.get("why") is None:
            return None
        return "VIL4h: recalled to the %s (%s)" % (ln["name"], ln["why"])
    except Exception as e:  # noqa: BLE001
        _err(tac, "recall", e)
        return None


def keep(tac, st, v, ids, holders, foes):
    """Hook VIL4e _plan: the lent holders whose entries stay theirs (ids to add). Runs the loan clock: a street that is
    no longer quiet recalls its lender (out of melee it walks back by VIL4e's sticky entry, in melee its entry goes to
    the next free holder), a lender back out of its H4 job and out of contact ends its loan."""
    out = set()
    try:
        lm = mem(tac)
        if not VIL4H_LEND_ON or not lm["lent"]:
            return out
        now = st.get("tick") or 0
        by = st.get("by_id") or {}
        own = tac.own(st)
        ents, m, s = _ents(tac, st)
        by_e = {x["e"]: x for x in ents}
        jobs = {j.get("rel") for j in _r2_jobs(tac).values()}
        cm = _cm()
        for vid, ln in list(lm["lent"].items()):
            u = by.get(vid)
            x = by_e.get(ln["e"])
            if u is None or u.get("routing") or x is None or v["hold"].get(vid) != ln["e"]:
                lm["lent"].pop(vid, None)
                continue
            contact = any(_d(_p(e), _p(u)) < cm for e in _live(foes))
            if ln.get("why") is None:
                sp = _mod("twai_noretreat").speed(tac, u)
                t = threat(tac, st, x, foes, own, now, _d(_p(u), x["slot"]) / sp if sp else None)   # VIL5: back
                if t is not None:
                    ln["why"] = t[1]
                    tac.log(LBL + "%s recalled to the %s: %s" % (vid, x["name"], t[1]) + (
                        "; it is in melee, so the street goes to the next free holder (VIL4e never pulls a unit out "
                        "of melee)" if contact else "; it walks back"))
            if ln.get("why") is not None and vid not in jobs:
                lm["lent"].pop(vid, None)
                lm["rest"][vid] = now
                if contact:
                    v["hold"].pop(vid, None)   # VIL4e's pool refills the entry (its M1 keeps the unit in its fight)
                continue
            if vid in jobs or contact:
                lm["free"].pop(vid, None)
            elif now - lm["free"].setdefault(vid, now) >= VIL4H_FREE_S:
                lm["lent"].pop(vid, None)
                lm["free"].pop(vid, None)
                lm["rest"][vid] = now
                tac.log(LBL + "%s returns to the %s (the relief is over)" % (vid, x["name"]))
                continue
            if vid not in ids:
                out.add(vid)
    except Exception as e:  # noqa: BLE001
        _err(tac, "keep", e)
    return out


def not_resting(tac, free):
    """Hook VIL4e groups: the free units without the ones pulling back to rest (tac.retreating, H4's hand-over), so
    VIL4e does not put a relieved holder straight back into its fight (its M1) and the tactician's Retreat group leads
    it to rest_point. Switch off: free unchanged."""
    try:
        if not VIL4H_LEND_ON:
            return free
        back = set(getattr(tac, "retreating", None) or ())
        return [u for u in free if u["id"] not in back] if back else free
    except Exception as e:  # noqa: BLE001
        _err(tac, "not_resting", e)
        return free


def rest_point(tac, u):
    """Hook Tactician.retreat_point: in a village defence with VIL4e on, a unit pulling back rests on the square ring
    (VIL4H_SIDE_M from the capture point, on its own side), behind the entry holders; else None (the field point)."""
    try:
        if not VIL4H_LEND_ON or not defending(tac):
            return None
        V = _V()
        m = V.state(tac).get("model")
        if m is None:
            return None
        pz = m.plaza
        n = V._norm(u["x"] - pz[0], u["z"] - pz[1])
        if n == (0.0, 0.0):
            return (float(pz[0]), float(pz[1]))
        return V._add(pz, n, VIL4H_SIDE_M)
    except Exception as e:  # noqa: BLE001
        _err(tac, "rest_point", e)
        return None


# ---------------------------------------------------------------- (c) + (d) the general at the square
def general(tac, st, s, m, g, foes, held, out, used, now):
    """Hook VIL4e _orders, general branch: True when VIL4h gave the general his group ((d) hammer over a free street,
    else (c) a side spot), False: VIL4e's capture point as before."""
    try:
        V = _V()
        if VIL4H_ENDGAME_ON:
            V5, es = _mod("twai_vil5"), _VS().entries(tac, st, s, m)   # VIL5 (b): an ended ride runs back by its street
            grp = (V5.back(tac, st, g, es, m.plaza, foes, now) or _hammer(tac, st, s, m, g, foes, now)
                   or V5.back(tac, st, g, es, m.plaza, foes, now))
            if grp is not None:
                V._group(tac, s, out, used, g["id"], grp.pop("_name"), now, **grp)
                return True
        p = GA.step_at(tac, st, g, foes, GA.ring_keep(m.plaza, [x["slot"] for x in held]))   # GA3s: rally/inspire
        if p is None and VIL4H_GENSIDE_ON:
            p = _side(tac, st, m, g, foes)
        if p is not None:
            V._group(tac, s, out, used, g["id"], "general %s" % g["id"], now, task="move", to=list(p),
                     face=list(held[0]["slot"]), run=V._d(V._pos(g), p) > 80.0 or _mod("twai_vil5").run_out(
                         tac, g, foes, _cm()), **_VS()._fp(g["id"], p))   # VIL5 (b): he runs out of contact
            return True
    except Exception as e:  # noqa: BLE001
        _err(tac, "general", e)
    return False


def _side(tac, st, m, g, foes):
    """(c) The general's side spot, or None (no enemy near: the capture point as before)."""
    lm = mem(tac)
    pz = (float(m.plaza[0]), float(m.plaza[1]))
    live = [e for e in _live(foes) if e.get("visible") is not False]
    cur = lm["side"] or pz
    if not any(_d(_p(e), _p(g)) <= VIL4H_GEN_NEAR_M or _d(_p(e), cur) <= VIL4H_GEN_NEAR_M for e in live):
        if lm["side"] is not None and not any(_d(_p(e), cur) <= VIL4H_GEN_NEAR_M + 20.0 for e in live):
            lm["side"] = None
            tac.log(LBL + "general %s back to the capture point (no enemy within %d m)" % (g["id"],
                                                                                           round(VIL4H_GEN_NEAR_M)))
        return lm["side"]
    cm = _cm()
    own = [u for u in tac.own(st) if u["id"] != g["id"] and not TRIP.rt(u, "T01-590", "twai_vildef._side")]
    h1 = getattr(tac, "h1", None)
    fight = [u for u in own if _d(_p(u), _p(g)) <= VIL4H_RALLY_M and any(_d(_p(e), _p(u)) < cm for e in live)
             and h1 is not None and (h1.level(u["id"]) or 0) >= VIL4H_RALLY_LEVEL]   # it may need his rally
    a0 = lm.get("side_a")
    if a0 is None:
        a0 = lm["side_a"] = 0.0
    spots = [pz] + [(pz[0] + VIL4H_SIDE_M * math.cos(a0 + k * math.pi / 4), pz[1] + VIL4H_SIDE_M * math.sin(
        a0 + k * math.pi / 4)) for k in range(8)]

    def score(p):
        near = sum(1 for e in live if _d(_p(e), p) <= VIL4H_SIDE_FOE_M)
        dmin = min([_d(_p(e), p) for e in live] or [999.0])
        return min(dmin, 150.0) - VIL4H_SIDE_FOE_W * near, near, dmin

    ok = [p for p in spots if all(_d(p, _p(u)) <= VIL4H_RALLY_M for u in fight)] or [cur]
    best = max(ok, key=lambda p: (score(p)[0], -_d(p, cur)))
    if _d(best, cur) > 1.0 and score(best)[0] >= score(cur)[0] + VIL4H_SIDE_HYST_M:
        b, c = score(best), score(cur)
        lm["side"] = None if _d(best, pz) < 1.0 else best
        tac.log(LBL + "general %s steps to (%d, %d), %d m from the capture point: %d enemies within %d m there (%d at "
                "his spot), nearest enemy %d m (was %d m)%s" % (
                    g["id"], round(best[0]), round(best[1]), round(_d(best, pz)), b[1], round(VIL4H_SIDE_FOE_M), c[1],
                    round(b[2]), round(c[2]), ", in rally reach of %s" % ", ".join(u["id"] for u in fight)
                    if fight else ""))
    return lm["side"]


def _mode(tac):
    lv = getattr(getattr(tac, "verdict", None), "level", None)
    return lv if lv in ("lost", "critical") else "normal"


def _gen_fit(tac, st, g, foes, own, mode):
    GS = _mod("twai_genstrike")
    if not GS.mounted(tac, g):
        return "not mounted"
    if mode == "lost":
        return None
    if GS.men_share(tac, g) < GS.H5_MEN_MIN:
        return "fewer than %d %% of his men" % round(100 * GS.H5_MEN_MIN)
    if _mod("twai_relief2")._fat(tac, g["id"]) >= VIL4H_TIRED:
        return "very tired"
    if mode == "normal" and GS.danger(tac, g, foes, own):
        return "danger near him (free cavalry or missiles)"
    return None


def _target_ok(tac, e, own, foes, mode):
    T = _mod("twai_tactics")
    SC2 = _mod("twai_streetcav2")
    if mode == "normal":
        return tac.target_safe(e, own, foes)
    others = [x for x in _live(foes) if x["id"] != e["id"]]
    if any(T.is_spear(tac.db.get(x["type"]), tac.db.role_of(x)) and not tac.contacts(x, own)
           and _d(_p(x), _p(e)) < 40.0 for x in others):
        return False
    if mode == "lost":
        return True
    if sum(1 for x in others if _d(_p(x), _p(e)) < SC2.SC2_CROWD_M) >= VIL4H_CRIT_CROWD_N:
        return False
    return not any(tac.is_free_cav(x, own, True) and _d(_p(x), _p(e)) < T.STRIKE_SAFE_CAV_M for x in others)


def _exit(ents, foes, tp):
    """The free street entry nearest to the target point tp: no enemy within VIL4H_FREE_M of its slot or its outer
    point, or None."""
    free = [x for x in ents if not any(_d(_p(e), x["slot"]) < VIL4H_FREE_M or _d(_p(e), x["face"]) < VIL4H_FREE_M
                                       for e in _live(foes))]
    return min(free, key=lambda x: _d(x["face"], tp)) if free else None


def _pick(tac, st, g, foes, own, mode, ents, skip=None):
    GS = _mod("twai_genstrike")
    line = GS.front(tac, own, g)
    h1 = getattr(tac, "h1", None)
    cands = []
    for e in _live(foes):
        if e["id"] == skip or not tac.alive(e) or e.get("visible") is False or e.get("hidden"):
            continue
        if _d(_p(e), _p(g)) >= GS.H5_RADIUS_M or not tac.contacts(e, line) or GS.EL.is_elephant(tac, e):
            continue
        if not _target_ok(tac, e, own, foes, mode):
            continue
        x = _exit(ents, foes, _p(e))
        if x is None or not _mod("twai_vil5").hammer_ok(tac, st, g, e, x["face"], mode)[0]:   # VIL5 (a): GRP1
            continue
        sc = (h1.score(e["id"]) if h1 is not None else None) or 0
        cands.append((-sc, _d(_p(e), _p(g)), e["id"], e, x))
    return min(cands)[3:] if cands else (None, None)


def _hammer(tac, st, s, m, g, foes, now):
    """(d) The general's hammer group over a free street, or None (VIL4e's place)."""
    lm = mem(tac)
    own = [u for u in tac.own(st) if not TRIP.rt(u, "T01-591", "twai_vildef._hammer")]
    mode = _mode(tac)
    ents = _VS().entries(tac, st, s, m)
    job = lm["gen"]
    by = st.get("by_id") or {}
    if job is not None:
        t = by.get(job["tid"])
        why = None
        fit = _gen_fit(tac, st, g, foes, own, mode)
        if fit:
            why = fit
        elif t is None or not tac.alive(t) or t.get("routing"):
            e, x = _pick(tac, st, g, foes, own, mode, ents, job["tid"])
            if e is None:
                why = "%s is gone or routs, no other fit target" % job["tid"]
            else:
                job.update(tid=e["id"], t0=now, ph="strike", hit=None)
                tac.log(LBL + "general %s hammers the next one: %s from its rear (battle state %s)" % (
                    g["id"], e["id"], mode))
                t = e
        elif mode != "lost" and not _target_ok(tac, t, own, foes, mode):
            why = "%s is no safe target any more (battle state %s)" % (t["id"], mode)
        else:   # VIL5 (a): a blocker he does not beat, or the whole ride no longer passes GRP1
            x0 = next((y for y in ents if y["e"] == job["exit"]), None)
            why = _mod("twai_vil5").ride_check(tac, st, g, t, job, foes, mode, x0["face"] if x0 else None)
        if why is None and t is not None:
            if _d(_p(g), _p(t)) < _cm():
                job["hit"] = now
            elif mode != "lost" and job.get("hit") is None and now - job["t0"] > VIL4H_RIDE_S:
                why = "no contact with %s in %d s" % (t["id"], VIL4H_RIDE_S)
        if why is not None:
            lm["gen"] = None
            _mod("twai_vil5").ended(tac, g, next((y for y in ents if y["e"] == job["exit"]), None), m.plaza, now)
            tac.log(LBL + "general %s ends his hammer ride (%s), back to the square" % (g["id"], why))
            return None
        x = next((y for y in ents if y["e"] == job["exit"]), None)
        to = job.get("to") or (x["face"] if x else None)   # VIL5 (c): a street detour ends at its last knot
        if job["ph"] == "out" and (x is None or _d(_p(g), to) < VIL4H_OUT_M
                                   or (not job.get("to") and _d(_p(g), m.plaza) > _d(x["face"], m.plaza) - 10.0)):
            job["ph"] = "strike"
        if job["ph"] == "out":
            return dict({"_name": "general out %s" % g["id"], "task": "move", "to": list(to), "face": list(_p(t)),
                         "run": True, "waypoints": [list(w) for w in job.get("wps") or ()]}, **_VS()._fp(g["id"], to))
        return {"_name": "general hammer %s" % g["id"], "task": "attack", "target": t["id"], "attack_from": "rear",
                "run": True, "on_target_lost": "halt"}
    if any(_d(_p(e), _p(g)) < _cm() for e in _live(foes)):
        return None                                    # in melee at the square: he fights (or steps aside)
    if _gen_fit(tac, st, g, foes, own, mode):
        return None
    if mode == "normal" and VIL4H_GEN_NORMAL_OFF_ON:
        return None                                    # owner 09.12.: no new general hammer at battle state normal
    if mode == "normal" and not _mod("twai_vil5").free_ok() and any(
            not _bound(tac, e, own) for e in _live(foes) if e.get("visible") is not False):
        return None                                    # not every enemy land unit is bound
    e, x = _pick(tac, st, g, foes, own, mode, ents)
    if e is None:
        return None
    lm["gen"] = {"tid": e["id"], "exit": x["e"], "ph": "out", "t0": now, "hit": None}
    lm["gen"].update(_mod("twai_vil5").ride_plan(tac, st, g, e))   # VIL5 (c): the street detour to his target
    lm["side"] = None
    pin = next((u["id"] for u in own if _d(_p(u), _p(e)) < _cm() and u["id"] != g["id"]), "-")
    tac.log(LBL + "general %s leaves the square via the free %s and hammers %s from its rear (bound with %s; battle "
            "state %s%s)" % (g["id"], x["name"], e["id"], pin, mode, ", until the end" if mode == "lost" else ""))
    return _hammer(tac, st, s, m, g, foes, now)
