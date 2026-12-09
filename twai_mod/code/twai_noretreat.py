"""twai_noretreat.py - NR1: a unit in melee never leaves it unless it is relieved or much faster.

Owner (12.11.): "When the phalanx wanted to pull back, it was attacked in the rear and destroyed. Never pull back
unless relieved, or unless much faster (cavalry or skirmishers excepted)."
Session 20261112_190916 (siege of Brundisium, TWAI defends): the fall back rearguard A1.3 was released after 45 s and
marched to the next line while E1.4 was on it (disengage repeated the march every 2 s); it routed 27 s later. A1.6 the same.
One central gate after the executor (twai_general2.Commander.tick, between ex.step and order_lines), so every source of
orders passes it (fall back, relief, keep_range, missiles stepping back, general escape, Claude's directives, slot
changes). The gated order lands in ex.last, so the disengage repeat stops by itself. Rules (NORETREAT_ON, tactics):
1. Contact: a living, not routing enemy within T.CONTACT with a height gap of at most NR_ALT_M, and evidence of melee:
   own losses in the last NR_LOSS_S s or an enemy within NR_CLOSE_M (a unit that only stands near an enemy is free).
2. Leaving order: move or halt to a point more than NR_LEAVE_M away, zone or defend at such a point, occupy,
   attack_building, an attack on an enemy that is not in contact.
3. Allowed: cavalry and skirmishers by role (FREE_ROLES, unit json), relieved (for every enemy in contact another own unit with at least NR_RELIEF_MEN of the men, which does not
   leave itself, has been in contact with it for NR_RELIEF_S s), much faster (own speed_run at least NR_FASTER times the
   fastest enemy in contact, speeds from the unit json), withdrawn / hands-off units, the hopeless battle. Withdraw, rout,
   keep and release orders are never touched.
4. Else the order becomes ("attack", <enemy in contact with most men>, "melee"); one log line per melee episode.
NR1b (session 20261113_012904): A1.3 left a gate fight with three enemies "relieved by A1.5" and routed 14 s later;
A1.5 then marched to the passage at once and was hit in its left rear by E1.7 / E1.9 from the wall. So:
5. Relieved needs its own reliever for every enemy in contact (NR_ONE_EACH, a matching of distinct units).
6. Chase guard for foot out of melee: no march away (move/halt/zone/defend over NR_LEAVE_M) while a free enemy that
   charges (not pinned by another own unit, not a missile role) closes in within NR_CHASE_M outside the front cone
   NR_CHASE_DEG of the march, unless much faster. Instead the unit holds where it stands and faces it.
NR1 help-win fix (game test 20261202_003728: A1.21 left E1.4 relieved by two helpers H4 rated clearly losing): with
NR1_HELP_WIN_ON a helper that H4 scores as clearly losing now (twai_relief2.losing) is no reliever in the gate.
NRF1 (rebuild plan row 1, scene 00:54:29 A1.2 / E1.3): free_set() is NR1's exemption set in one place. The gate uses it
whole; RP1 (twai_meleerepeat._skip) takes its added sets (EL4, LH1c, ALN1) in field battles (st["pa1_field"]) with
NRF1_ON, so a released unit is not pushed back into its old melee. TP1 is unchanged.
ARB7a (twai_mayleave.ARB7A_ON, field only): after the phalanx hold the gate asks twai_mayleave.decide (one reason table,
reason AND safe, MK1 folded in); sieges and the switch off keep the rule below.
NRP1 (test 05.12., NRP1_ON, field): a phalanx in the NR1d hold whose leaving order passes relievers() leaves ("NRP1:").
"""
import math

import twai_tactics as T
import twai_plantask as PTX   # PT1: tasked units leave a melee for their task
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)
import twai_phalclose as PHC   # PHC1: a calm NR1d hold ends with one melee attack (switch PHC.PHC1_ON)
import twai_mayleave as ML   # ARB7a: may_leave, one reason table for a foot unit leaving a melee (ML.ARB7A_ON)

NR_LEAVE_M = 12.0       # a move to a point this far from the unit takes it out of the melee
NR_ALT_M = 5.0          # height gap above this: wall against street, no melee
NR_LOSS_S = 10          # own losses within this span: in melee
NR_CLOSE_M = 8.0        # ... or an enemy this close (unit centres): in melee
NR_RELIEF_S = 3         # a reliever has been in contact with the enemy this long
NR_RELIEF_MEN = 0.5     # ... and has at least this share of the men of the unit it relieves
NR_FASTER = 1.4         # much faster: own speed_run at least this many times the fastest enemy in contact
NR_ONE_EACH = True      # NR1b: every enemy in contact needs its own reliever (False: one reliever may cover all)
NR1_HELP_WIN_ON = True  # ALN1 fix 02.12.: a helper that H4 scores as clearly losing is no reliever (gate only)
NR_PHALANX_HOLD = True  # NR1d: a phalanx in melee gets no order (one attack to stop a running march)
NRP1_ON = True         # NRP1 (test 05.12., field): a phalanx with a leaving order that passes relievers() leaves the melee
NR_PH_LATCH_S = 15     # NR1d: the hold lasts while an enemy stays in contact, this long after the last hold
NR_CHASE_M = 30.0       # NR1c (NR1b: 60) chase guard: free enemies this close count (0 = guard off)
NR_CHASE_DEG = 60.0     # ... outside this half angle around the march direction (beside or behind the march)
NR_CLOSING_S = 5        # ... closing: at least NR_CLOSING_M nearer than NR_CLOSING_S s ago (no history: not closing)
NR_CLOSING_M = 4.0
NR_CHASE_HOLD_S = 10    # ... the hold lasts this long after the last closing reading while the enemy stays there
CHASE_SKIP = ("missile_inf", "javelin_inf", "missile_cav", "artillery")   # enemy roles that do not run a unit down

FREE_ROLES = ("shock_cav", "melee_cav", "missile_cav", "chariot", "missile_inf", "javelin_inf")   # owner: cavalry
#                                     and skirmishers excepted (roles of the unit json); a "general" on a horse as well
NEVER = ("withdraw", "rout", "keep", "release")
NRF1_ON = True   # NRF1: RP1 skips NR1's full free set (EL4, LH1c, ALN1 releases) in field battles
PROMPT_NOTE = ("\nMELEE: a unit in melee never steps back or marches away unless it is relieved by a unit that has taken "
               "over the fight, or it is much faster than its enemy (cavalry, skirmishers). The engine turns any other "
               "order for it into an attack on the enemy in contact.\n")


def _p(u):
    return (u["x"], u["z"])


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _alive(u):
    return u["men"] > 0 and not u["routing"]


def _alt_ok(a, b):
    if a.get("alt") is None or b.get("alt") is None:
        return True
    return abs(a["alt"] - b["alt"]) <= NR_ALT_M


def touching(u, foes):
    """Enemies within contact range on the same level."""
    return [e for e in foes if _d(_p(u), _p(e)) <= T.CONTACT and _alt_ok(u, e)]


def fighting(tac, u, now, near):
    """Evidence of melee: an enemy of `near` within NR_CLOSE_M, or own losses in the last NR_LOSS_S s."""
    if any(_d(_p(u), _p(e)) <= NR_CLOSE_M for e in near):
        return True
    try:
        return tac.losses(u["id"], now, NR_LOSS_S) > 0
    except Exception:  # noqa
        return False


def free_role(tac, u):
    """Cavalry (a mounted general too) and skirmishers / missile foot may always leave a melee (owner rule)."""
    try:
        r = tac.db.role_of(u)
        return r in FREE_ROLES or (r == "general" and (tac.db.get(u["type"]) or {}).get("category") == "cavalry")
    except Exception:  # noqa
        return False


def leaving(o, u, near_ids):
    """True when the order takes the unit away from the enemies in contact (near_ids)."""
    k = o[0]
    try:
        if k in ("move", "halt", "zone", "defend"):
            return len(o) > 2 and o[1] is not None and _d((float(o[1]), float(o[2])), _p(u)) > NR_LEAVE_M
    except (TypeError, ValueError):
        return False
    if k in ("occupy", "attack_building"):
        return True
    if k == "attack":
        return o[1] not in near_ids
    return False


def speed(tac, u):
    """speed_run from the unit json (None if unknown)."""
    try:
        v = (tac.db.get(u["type"]) or {}).get("speed_run")
        return float(v) if v else None
    except Exception:  # noqa
        return None


def _mem(tac):
    m = getattr(tac, "_nr", None)
    if m is None:
        m = tac._nr = {"pair": {}, "said": set()}
    return m


def track(mem, own, foes, now):
    """Since when every own unit has been in contact with every enemy (pairs out of contact are forgotten)."""
    old, new = mem["pair"], {}
    for a in own:
        for e in touching(a, foes):
            new[(a["id"], e["id"])] = old.get((a["id"], e["id"]), now)
    mem["pair"] = new


def stays(v, o, foes, skip):
    """v keeps fighting: no order of its own (game AI) or one that does not take it away."""
    if v["id"] in skip or (o and o[0] in ("withdraw", "rout")):
        return False
    return not o or not leaving(o, v, {e["id"] for e in touching(v, foes)})


def _matched(cand):
    """NR1b: True when every enemy (list of candidate reliever ids per enemy) gets a reliever of its own."""
    owner = {}

    def take(i, seen):
        for v in cand[i]:
            if v not in seen:
                seen.add(v)
                if v not in owner or take(owner[v], seen):
                    owner[v] = i
                    return True
        return False
    return all(take(i, set()) for i in range(len(cand)))


def _losing(tac, v, foes, now):
    """NR1_HELP_WIN_ON: H4 scores helper v as clearly losing now (twai_relief2.losing); any error: not losing."""
    try:
        return bool(__import__("twai_relief2").losing(tac, v, touching(v, foes), now)[0])
    except Exception:  # noqa
        return False


def relievers(mem, own, u, near, now, orders, foes, skip, tac=None):
    """Own units that took over the fight with every enemy in contact with u (None if one enemy has nobody, or with
    NR_ONE_EACH if the enemies cannot each have a reliever of their own). All candidates are returned (H4 checks
    its reliever among them). With tac and NR1_HELP_WIN_ON a helper that H4 scores as clearly losing does not count."""
    cand = []
    for e in near:
        ok = [v["id"] for v in own if v["id"] != u["id"] and v["men"] >= NR_RELIEF_MEN * u["men"]
              and now - mem["pair"].get((v["id"], e["id"]), now) >= NR_RELIEF_S
              and stays(v, orders.get(v["id"]), foes, skip)
              and not (tac is not None and NR1_HELP_WIN_ON and _losing(tac, v, foes, now))]
        if not ok:
            return None
        cand.append(ok)
    if NR_ONE_EACH and not _matched(cand):
        return None
    return sorted({v for ok in cand for v in ok})


def _say(tac, mem, uid, kind, text):
    if (uid, kind) not in mem["said"]:
        mem["said"].add((uid, kind))
        try:
            tac.log(text)
        except Exception:  # noqa
            pass


def _f(v):
    return "%.1f" % v if v else "?"


def closing(tac, e, here, now):
    """NR1b: e came at least NR_CLOSING_M nearer to here within NR_CLOSING_S s (no history: False)."""
    ph = (getattr(tac, "poshist", None) or {}).get(e["id"]) or []
    old = [p for p in ph if now - p[0] >= NR_CLOSING_S]
    if not old:
        return False
    d = _d(_p(e), here)
    mid = [p for p in ph if 1 <= now - p[0] < NR_CLOSING_S]      # NR1c: steady, not one jump
    return _d((old[-1][1], old[-1][2]), here) - d >= NR_CLOSING_M         and all(_d((p[1], p[2]), here) > d for p in mid[-2:])


def chasers(tac, mem, u, o, own, foes, now):
    """NR1b: free enemies that would hit u in the flank or rear if it marched away with order o (nearest first)."""
    if not NR_CHASE_M or not o or o[0] not in ("move", "halt", "zone", "defend") or u.get("kind") != "inf" \
            or free_role(tac, u) or not leaving(o, u, set()):
        return []
    here, mine = _p(u), speed(tac, u)
    way = (float(o[1]) - here[0], float(o[2]) - here[1])
    held = mem.setdefault("chase", {}).get(u["id"])
    out = []
    for e in foes:
        d = _d(here, _p(e))
        if d > NR_CHASE_M or not _alt_ok(u, e):
            continue
        try:
            if tac.db.role_of(e) in CHASE_SKIP:
                continue
        except Exception:  # noqa
            pass
        if d > 0.5 and T.angle_between(way, (e["x"] - here[0], e["z"] - here[1])) <= NR_CHASE_DEG:
            continue                       # ahead: the march faces it
        if any(v["id"] != u["id"] and _d(_p(v), _p(e)) <= T.CONTACT and _alt_ok(v, e) for v in own):
            continue                       # pinned by another own unit
        theirs = speed(tac, e)
        if not (mine and theirs and theirs > mine):
            continue                       # NR1c: only a faster enemy can catch u
        if not closing(tac, e, here, now) and not (held and held[0] == e["id"] and now - held[1] <= NR_CHASE_HOLD_S):
            continue
        out.append((d, e))
    return [e for d, e in sorted(out, key=lambda de: de[0])]


def chase_hold(tac, ex, mem, u, o, own, foes, now):
    """NR1b: ("halt", x, z, facing) where u stands, facing the nearest chaser, or None (the march may go)."""
    uid = u["id"]
    ch = __import__("twai_reliefhold").chase(tac, u, own, foes, now, chasers(tac, mem, u, o, own, foes, now))   # H4c
    if not ch:
        mem.setdefault("chase", {}).pop(uid, None)
        mem["said"].discard((uid, "chase"))
        return None
    import twai_exec as X
    e, here = ch[0], _p(u)
    old = mem["chase"].get(uid)
    if not old or old[0] != e["id"] or closing(tac, e, here, now):
        mem["chase"][uid] = (e["id"], now)
    off = T.angle_between((float(o[1]) - here[0], float(o[2]) - here[1]), (e["x"] - here[0], e["z"] - here[1]))
    why = "%s closes in %.0f m %s" % (e["id"], _d(here, _p(e)), "behind it" if off >= 120.0 else "beside it")
    try:
        ex.status[uid] = "faces %s (NR1c)" % e["id"]
        tac.notes[uid] = "NR1c: faces %s, no march away (%s); %s" % (e["id"], why, tac.notes.get(uid) or "-")
    except Exception:  # noqa
        pass
    _say(tac, mem, uid, "chase", "NR1c: %s does not march away, %s (faster): holds and faces it, no attack" % (uid, why))
    return ("halt", u["x"], u["z"], X.bearing_towards(here, _p(e)), None)


def much_faster(tac, u, near):
    """(u is much faster than every enemy in near, its speed_run, the fastest enemy speed_run): own speed_run at least
    NR_FASTER times the fastest; an unknown speed is never much faster (NR1 gate, ALN1 lone rule)."""
    mine = speed(tac, u)
    fast = [speed(tac, e) for e in near]
    theirs = max(fast) if fast and None not in fast else None
    return bool(mine and theirs and mine >= NR_FASTER * theirs), mine, theirs


def phalanx(tac, u):
    """NR1d: u has a phalanx ability (PH1)."""
    try:
        import twai_phalanx as PH
        return bool(PH.phal_keys(tac.db, u["type"]))
    except Exception:  # noqa
        return False


def phalanx_hold(tac, ex, mem, u, o, near, now):
    """NR1d: ("keep",) for a phalanx in melee; ("attack", front enemy) only while a sent march may still run."""
    uid, ids = u["id"], {e["id"] for e in near}
    last = (getattr(ex, "last", None) or {}).get(uid)
    fv = T.facing_vec(u.get("bearing"))
    front = min(near, key=lambda e: T.angle_between(fv, (e["x"] - u["x"], e["z"] - u["z"])) if fv else 0.0)
    first = now - mem.setdefault("ph", {}).get(uid, -999) > NR_PH_LATCH_S
    mem["ph"][uid] = now
    stop = first and last is not None and not (last[0] == "attack" and last[1] in ids) and last[0] not in NEVER
    h = ("attack", front["id"], "melee") if stop else ("keep",)
    try:
        ex.status[uid] = "phalanx holds in melee (NR1d)"
    except Exception:  # noqa
        pass
    _say(tac, mem, uid, "gate", "NR1d: %s phalanx in melee with %s: holds, no move (was %s%s)" % (
        uid, ", ".join(sorted(ids)), o[0], ", stops the march: attack %s" % front["id"] if stop else ""))
    return h


def held_by(tac, uid, now):
    """NR1c: id of the enemy u holds against (chase hold), else None (PH1 asks this)."""
    h = (getattr(tac, "_nr", None) or {}).get("chase", {}).get(uid)
    return h[0] if h and now - h[1] <= NR_CHASE_HOLD_S else None


def free_set(tac, st, now=None, added=True):
    """NRF1: NR1's exemption set (ids). Base: withdrawn, hands-off, PK1 pull back (pk1_free), PT1 tasked units. With
    added: EL4 released elephants, LH1c baited phalanx members, ALN1 lone block members of this tick."""
    now = st["tick"] if now is None else now
    skip = set(getattr(tac, "withdrawn", None) or ()) | set(getattr(tac, "hands_off", None) or ())
    skip |= set(getattr(tac, "pk1_free", None) or ())   # PK1 (twai_pikes.PK1_ON): a pinner pulls back (BACK)
    skip |= PTX.nr_free(tac, st)   # PT1 (switch PTX.PT1_ON): a tasked unit goes to its task (not on E1/E2)
    if added:
        skip |= __import__("twai_elchain").nr_free(tac, now)   # EL4 (switch EL4_ON): an elephant on to the next melee
        skip |= __import__("twai_lineintact").nr_free(tac, st, now)   # LH1c (LH1C_ON): a baited phalanx to its line
        skip |= __import__("twai_alone").nr_free(tac, st, now)   # ALN1 (ALN1_ON): a lone block member to its block
    return skip


def gate(tac, ex, st, orders):
    """NR1 hook (twai_general2.Commander.tick): returns the orders with every melee-leaving order replaced."""
    if not getattr(T, "NORETREAT_ON", False) or not orders:
        return orders
    now = st["tick"]
    mem = _mem(tac)
    own = [u for u in st["units"] if u["side"] == "A" and u["kind"] != "ship" and _alive(u)]
    foes = [u for u in VI.vis_units(tac, st) if u["side"] == "E" and u["kind"] != "ship" and _alive(u)]
    track(mem, own, foes, now)
    if getattr(tac, "hopeless", False):
        return orders          # GU1/RW1/WF1: the hopeless battle has its own rules
    skip = free_set(tac, st, now)   # NRF1: the exemption set, shared with RP1
    ml = ML.ctx(tac, ex, st, orders, own, foes, skip, mem)   # ARB7a: may_leave context (None: off, siege, error)
    out = dict(orders)
    for u in own:
        uid = u["id"]
        near = touching(u, foes)
        latch = NR_PHALANX_HOLD and near and now - mem.setdefault("ph", {}).get(uid, -999) <= NR_PH_LATCH_S             and uid not in skip and phalanx(tac, u)       # NR1d: a winning phalanx loses no men, it still holds
        if not near or not (latch or fighting(tac, u, now, near)):
            mem["said"] = {s for s in mem["said"] if s[0] != uid or s[1] == "chase"}   # the melee episode is over
            h = None if uid in skip else chase_hold(tac, ex, mem, u, orders.get(uid), own, foes, now)   # NR1b
            if h:
                out[uid] = h
            continue
        o = orders.get(uid)
        if NR_PHALANX_HOLD and o and uid not in skip and o[0] not in NEVER and phalanx(tac, u):   # NR1d
            by = NRP1_ON and (st.get("pa1_field") or __import__("twai_vilpush").handed(tac, uid)) and leaving(o, u, {e["id"] for e in near}) and relievers(mem, own, u, near, now, orders, foes, skip, tac)
            if by:   # NRP1: a relieved phalanx leaves like any other unit
                _say(tac, mem, uid, "nrp1", "NRP1: %s phalanx leaves the melee with %s (relieved by %s)" % (uid, ", ".join(e["id"] for e in near), ", ".join(by)))
                continue
            out[uid] = PHC.close(tac, ex, mem, u, o, near, now) or phalanx_hold(tac, ex, mem, u, o, near, now)   # PHC1
            continue
        if ml is not None:   # ARB7a: a foot unit leaves only with a reason AND safe (twai_mayleave)
            h = ML.decide(ml, u, o, near)
            if h is not ML.OLD:
                if h:
                    out[uid] = h
                continue
        if not o or uid in skip or o[0] in NEVER or free_role(tac, u) or not leaving(o, u, {e["id"] for e in near}):
            continue
        by = relievers(mem, own, u, near, now, orders, foes, skip, tac)
        if by:
            _say(tac, mem, uid, "relief", "NR1: %s leaves the melee with %s (relieved by %s)" % (
                uid, ", ".join(e["id"] for e in near), ", ".join(by)))
            continue
        fast, mine, theirs = much_faster(tac, u, near)
        if fast:
            continue
        t = max(near, key=lambda e: e["men"])
        out[uid] = ("attack", t["id"], "melee")
        why = "no relief; %s vs %s m/s" % (_f(mine), _f(theirs))
        try:
            ex.status[uid] = "stays in melee with %s (NR1)" % t["id"]
            tac.notes[uid] = "NR1: stays in melee with %s (%s); %s" % (t["id"], why, tac.notes.get(uid) or "-")
        except Exception:  # noqa
            pass
        _say(tac, mem, uid, "gate", "NR1: %s stays in melee with %s (%s)" % (uid, t["id"], why))
    return out


def adapt_prompt(text):
    """NR1: the melee rule for Claude's system prompt (only with the switch on)."""
    if not getattr(T, "NORETREAT_ON", False) or PROMPT_NOTE.strip() in text:
        return text
    return text.rstrip("\n") + "\n" + PROMPT_NOTE
