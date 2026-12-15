"""twai_pikes.py - PK1 (owner 17.11.): no lone frontal fight of foot against pikes. Pike = json weapon long_pike or an
active ability with abilities json phase form_pike_phalanx (hoplites, spear phalanxes: no pikes). Field, not hopeless,
foot only; withdrawn, hands-off, retreating units, pikes without a bearing: untouched. Per pike P (tac._pk1): A = own
foot facing P, F = flanker. FREE: from outside P's front, on a routing P, an own better pike. HOLD: A keeps CONTACT +
PK1_OFF_M off facing P, gives ground; PIN: F comes at most PK1_PIN_S after A, or A is stuck. PIN: A attacks, other front
foot flanks; F in side contact PK1_HIT_S: BACK (runs). P turned: SIDE (attack; faced 2 s: BACK). Giving ground, BACK:
tac.pk1_free (NR1 lets go, PH1 phalanx off). Flankers: side attackers (riders first), hammer or free rider (flank_order
forced), converted front foot, free line 2 or reserve. Executor: st["pk1_fronts"], st["pk1_ok"]. PK2: twai_pikepin."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys
import twai_pikefront as PF   # PIKE1: no PK1 flanker for a wall pike BF1 may not take yet

PK1_ON = True             # PK1 (owner 17.11.: new switches on): no lone frontal fight against pikes

PK1_FRONT_DEG = 60.0      # P's front sector: an own unit less than this off P's facing stands in front of it
PK1_OFF_M = 30.0          # the holder stands this far beyond the contact distance (tactics CONTACT) from P
PK1_TIGHT_M, PK1_TIGHT_S = 15.0, 3   # gap beyond contact under this for this long: cannot give ground, fights
PK1_GIVE_M, PK1_DROP_S = 5.0, 10   # gives ground (runs, pk1_free) this far inside; state waits for a dropped attack
PK1_SIDE_M = 25.0         # HOLD to SIDE only within the hold spot plus this (farther: the side attack passes freely)
PK1_PIN_S = 5.0           # PIN when the flanker arrives at most this much later than the holder
PK1_HIT_S = 2             # the flanker in contact this long: the pinner pulls back
PK1_KEEP_S = 5            # the flanker out of contact this long: the pinner holds at its back point
PK1_F_KEEP_S = 20         # a flanker counts this long after it last attacked or touched P (F5 ride out)
PK1_FOOT_S = 40.0         # free line 2 or reserve foot must arrive within this many seconds
PK1_ENGAGE_M = 25.0       # executor: foot never engages a pike front farther than this
PK1_BONUS = 40.0          # flank_order value and missile metres for a pike that waits for a flanker
PIKE_WEAPON, PIKE_PHASE = "long_pike", "form_pike_phalanx"   # json weapon type, abilities json phase (owner rule)
FLANK, HAM = {"attack_from": "flank", "on_target_lost": "nearest"}, ("hammer_left", "hammer_right")
NO_RECRUIT = ("F5", "FE1", "F3", "General", "Retreat", "Elephant", "Withdraw", "SP2", "Relief", "Pursuit", "PK1",
              "DD1 ", "DW1 ", "SW1 ", "CH1 ", "CS1 ", "EL3 ", "Cav group ")   # EL3: elephant backup   # CS1: cavalry superiority sweep   # DD1: delay unit and holding line; DW1: keep away; SW1: spears take
#                                   the charge; CH1: riders wait behind own spears while outnumbered
PK1_SHIELD = True         # fix 19.11. (game test 20261119_113034, 11:43:07-11:43:14): the foot unit the general rides to
                          # (GE1/GE2, twai_genescape.shield) is no recruit and no kept flanker; a "Guard general" group
                          # of a kept flanker is not overwritten by its flank order
GUARD = ("Guard general",)
PK1_ARB_ON = True         # ARB1b (Plan_ARB.md): PK1 asks twai_arbclaim.may_take before it takes a unit, writes the claim
HOP1_ON = True            # HOP1 (owner 25.11.): hoplites (Triarii, json role pike_inf without a pike) are no pikes where a
#                           rule means real pikes (elephant side or rear rule, log words); off: the old role tests


def _T():
    import twai_tactics as T   # lazy: twai_tactics imports this module
    return T


def _shield(tac, now):
    """Fix 19.11. (PK1_SHIELD): the foot unit the general rides to (twai_genescape.shield; empty in a siege, with the
    switch off or on an error)."""
    if not PK1_SHIELD:
        return set()
    try:
        return set(__import__("twai_genescape").shield(tac, now))
    except Exception:  # noqa
        return set()


def _acl():
    return sys.modules.get("twai_arbclaim") or __import__("twai_arbclaim")


def _own(c):
    """A claim PK1 wrote itself: src PK1, or class safety with a "PK1 ..." why (a pike front take, see _arb_ok)."""
    return bool(c) and (c.get("src") == "PK1" or (c.get("src") == "safety" and str(c.get("why") or "").startswith("PK1")))


def _arb_ok(tac, uid, ctx, front=False):
    """ARB1b: True when PK1 may take uid now (twai_arbclaim.may_take, a refusal is logged). Off or an error: True.
    front (fix 21.11., coordinator review): the unit attacks in the front sector of a pike (_sort's fronts, the holder
    while _front): pulling it out of a pike front is a safety take (class safety, 60), so an H2 or H2b claim (shape 50)
    does not keep it there; the unit is noted in ctx["arb_safe"] and its claim is written as safety. PK1's own claims
    (either class) never block PK1."""
    try:
        if not front and __import__("twai_cmdroute").yields(tac, uid, "PK1", ctx["now"]):   # CMD8a (front: safety)
            return False
        if not PK1_ARB_ON:
            return True
        A, now = _acl(), ctx["now"]
        if _own(A.claim_of(tac, uid, now)):
            ok = True
        else:
            ok = bool(A.may_take(tac, uid, "safety" if front else "PK1", now, log=True))
        if ok and front:
            ctx.setdefault("arb_safe", set()).add(uid)
        return ok
    except Exception:  # noqa
        return True


class _ArbCC(object):
    """ARB1b: twai_cavcycle with a _put that also writes PK1's claim of the unit (every tick PK1 keeps it, so the claim
    stays fresh): class safety with why "PK1 ..." for a pike front take (ctx["arb_safe"]), else src PK1 (shape).
    Everything else is twai_cavcycle itself. A failed write leaves the put as it was."""

    def __init__(self, CC, tac, ctx):
        self._cc, self._tac, self._ctx = CC, tac, ctx

    def __getattr__(self, k):
        return getattr(self._cc, k)

    def _put(self, groups, gof, uid, new):
        self._cc._put(groups, gof, uid, new)
        try:
            why = str(new.get("name") or "PK1")
            safe = uid in (self._ctx.get("arb_safe") or ())
            _acl().write(self._tac, uid, "safety" if safe else "PK1",
                         why if why.startswith("PK1") or not safe else "PK1 " + why, self._ctx["now"])
        except Exception:  # noqa
            pass


from twai_unitq import xz_pos as _p


from twai_unitq import dist_pt as _d


def _off(p, u):
    """Angle between p's facing and the direction from p to u; None without a bearing."""
    b = p.get("bearing")
    if b is None:
        return None
    r = math.radians(b)
    v = (u["x"] - p["x"], u["z"] - p["z"])
    n = math.hypot(*v)
    if n < 1e-6:
        return 0.0
    return math.degrees(math.acos(max(-1.0, min(1.0, (math.sin(r) * v[0] + math.cos(r) * v[1]) / n))))


def _front(p, u):
    a = _off(p, u)
    return a is not None and a < PK1_FRONT_DEG


def _is_pike_d(db, d):
    w = d.get("weapon") or {}
    if isinstance(w, dict) and w.get("type") == PIKE_WEAPON:
        return True
    path = getattr(db, "abil_path", None)
    if not path or not d.get("active_abilities"):
        return False
    import twai_phalanx as PH   # the abilities json as PH1 reads it
    ab = PH._abil_file(path)
    return any(isinstance(ab.get(k), dict) and any(isinstance(ph, dict) and ph.get("phase") == PIKE_PHASE
                                                   for ph in ab[k].get("phases") or [])
               for k in d.get("active_abilities") or [])


def unk_kind(db, typ):
    """W0.2 (UNK1_SPEAR_ON): for a type WITHOUT unit data (mods) the kind guessed from its key: "pike" (pike words),
    "hoplite" (hoplites: role pike_inf, no pike) or None. Types with data and a switch off: always None."""
    try:
        T = sys.modules.get("twai_tactics")
        if T is None or not getattr(T, "UNK1_SPEAR_ON", False) or not getattr(T, "UNK1_ON", False) or db.get(typ):
            return None
        g, k = T.guess_role(typ), str(typ).lower()
        if g == "spear_inf" and "hoplit" in k and "light" not in k:
            return "hoplite"      # DeI: hoplites are role pike_inf without a pike weapon, light hoplites plain spears
        return "pike" if g == "pike_inf" else None
    except Exception:  # noqa
        return None


def pike(db, typ):
    """True for a real pike unit type (weapon long_pike or a form_pike_phalanx ability). Cached per database.
    W0.2: a type without unit data counts by its key (unk_kind)."""
    c = db.__dict__.setdefault("_pk1_pike", {})
    if typ not in c:
        try:
            c[typ] = _is_pike_d(db, db.get(typ) or {}) or unk_kind(db, typ) == "pike"
        except Exception:  # noqa
            c[typ] = False
    return c[typ]


def label(db, d):
    """unit_line: "pike phalanx" or "spear phalanx" instead of the json role pike_inf (None: keep the role)."""
    try:
        pk = PK1_ON and _is_pike_d(db, d)
        return "pike phalanx" if pk else ("spear phalanx" if PK1_ON and d.get("role") == "pike_inf" else None)
    except Exception:  # noqa
        return None


def real_pike(db, typ, old):
    """HOP1: a rule that means real pikes. On: pike(db, typ) (hoplites are no pikes); off: old, the caller's former
    role test (role pike_inf or class inf_pik, which caught every hoplite)."""
    return bool(pike(db, typ)) if HOP1_ON else bool(old)


def word(db, typ, role):
    """HOP1 log word for a spear unit: "pikes" (real pike), "hoplites" (role pike_inf without a pike), else "spears".
    Off: "pikes" for the role pike_inf (the old wording)."""
    if not HOP1_ON:
        return "pikes" if role == "pike_inf" else "spears"
    if pike(db, typ):
        return "pikes"
    return "hoplites" if role == "pike_inf" else "spears"


def better(tac, a, e):
    """Own a is a real pike at least even with the enemy pike e (matchup, current men >= 0): may meet e head on."""
    return pike(tac.db, a["type"]) and _T().matchup(tac.db, a, tac.db.role_of(a), e, tac.db.role_of(e)) >= 0


# ---------------------------------------------------------------- executor side (st only)
def _blocked(u, e, st):
    if not PK1_ON or u.get("kind") != "inf":
        return False
    st = st or {}
    if e.get("id") not in (st.get("pk1_fronts") or ()) or e.get("routing"):
        return False
    ok = st.get("pk1_ok") or ()
    return u.get("id") not in ok and (u.get("id"), e.get("id")) not in ok and _front(e, u)


def no_front(u, foes, st):
    """Executor nearest retarget: foot leaves pike fronts out; empty when only pike fronts are left."""
    try:
        return [e for e in foes if not _blocked(u, e, st)]   # only pike fronts left: none (the executor halts)
    except Exception:  # noqa
        return foes


def may_engage(u, e, st):
    """Executor engage reflex: foot never engages a pike front farther than PK1_ENGAGE_M (pinners excepted)."""
    try:
        return _d(_p(u), _p(e)) < PK1_ENGAGE_M or not _blocked(u, e, st)
    except Exception:  # noqa
        return True


def _mem(tac, now):
    m = tac.__dict__.get("_pk1")
    if m is None or (m["tick"] is not None and now < m["tick"]):   # a new battle
        m = tac._pk1 = {"P": {}, "said": set(), "tick": None}
    m["tick"] = now
    return m


def _say(tac, m, key, text):
    if key not in m["said"]:
        m["said"].add(key), tac.log(text)


def _state(tac, eid):
    return ((tac.__dict__.get("_pk1") if PK1_ON else None) or {}).get("P", {}).get(eid)


def hammer_bonus(tac, e):
    """flank_order value: a pike that waits for a flanker draws the hammer."""
    return PK1_BONUS if (_state(tac, e.get("id")) or {}).get("st") in ("HOLD", "PIN", "BACK") else 0.0


def missile_bonus(tac, e):
    """missile_groups preference (metres): a held pike without a flanker gets the missiles."""
    s = _state(tac, e.get("id")) or {}
    return PK1_BONUS if s.get("st") == "HOLD" and s.get("nof") else 0.0


def _foot(tac, u, T):
    return u.get("kind") == "inf" and not T.is_cav(tac.db.role_of(u)) and not tac.is_general(u)


def _eta(tac, u, P):
    return _d(_p(u), _p(P)) / max(0.5, (tac.db.get(u["type"]) or {}).get("speed_run") or 3.0)


def _att(name, uid, P, **kw):
    g = {"name": "PK1 %s %s" % (name, uid), "units": [uid], "task": "attack", "target": P["id"], "run": True,
         "on_target_lost": "halt"}
    g.update(kw)
    return g


def _spot(P, A, k):
    """k (CONTACT + the hold gap) from P on the line from P to A (A never walks across the pike front)."""
    v = (A["x"] - P["x"], A["z"] - P["z"])
    n = math.hypot(*v) or 1.0
    return (P["x"] + v[0] / n * k, P["z"] + v[1] / n * k)


def _cav_order(tac, st, u, P, foes):
    """flank_order forced on P (bypasses hammer_go); side by hammer role, else the rider's own wing."""
    fwd, lat = tac.axes()
    role = tac.roles.get(u["id"])
    s = -1 if role == "hammer_left" else 1 if role == "hammer_right" else (
        1 if (u["x"] - tac.anchor[0]) * lat[0] + (u["z"] - tac.anchor[1]) * lat[1] >= 0 else -1)
    s = PF.flank_side(tac, P, s, lat) if PF.PIKE1_ON else s   # PIKE1: round the free wall end
    return tac.flank_order(st, u, foes, s, fwd, lat, forced=P["id"])


def _recruit(tac, st, gof, P, foes, ctx, kind):
    """A new flanker: kind "cav" = a waiting hammer or free cavalry, "foot" = free line 2 or reserve foot."""
    out = set(ctx["skip"]) | ctx["taken"] | set(tac.directives or {}) | set(ctx["f5"]) | ctx["PT"].pk1_out(tac, st, gof, P, kind, ctx)
    out |= ctx.get("shield") or set()   # fix 19.11. (PK1_SHIELD): the general rides to it, it stays for him
    pool = []
    for u in tac.own(st):
        g = gof.get(u["id"]) or {}
        if u["id"] in out or g.get("task") == "attack" or str(g.get("name") or "").startswith(NO_RECRUIT) \
                or TRIP.rt(u, "T01-379", "twai_pikes._recruit") or tac.contacts(u, foes):
            continue
        if kind == "cav" and u.get("kind") == "cav" and not tac.is_general(u) and (
                tac.db.role_of(u) != "missile_cav" or tac.roles.get(u["id"]) in HAM):   # javelin riders: hammers only
            pool.append(u)
        elif kind == "foot" and _foot(tac, u, ctx["T"]) and tac.roles.get(u["id"]) in ("line2", "reserve") \
                and _eta(tac, u, P) <= PK1_FOOT_S:
            pool.append(u)
    if kind == "cav" and pool:
        u = next((x for x in sorted(pool, key=lambda x: (tac.roles.get(x["id"]) not in HAM, _d(_p(x), _p(P))))
                  if _arb_ok(tac, x["id"], ctx)), None)   # ARB1b: a unit another module holds is skipped
        return (u, _cav_order(tac, st, u, P, foes)) if u is not None else (None, None)
    keep = max(0, int((tac.plan or {}).get("min_reserve", 1) or 0))
    res = [u for u in pool if tac.roles.get(u["id"]) == "reserve"]
    pool = [u for u in pool if tac.roles.get(u["id"]) != "reserve" or len(res) > keep]
    u = next((x for x in sorted(pool, key=lambda x: _eta(tac, x, P)) if _arb_ok(tac, x["id"], ctx)), None)   # ARB1b
    if u is not None:
        return u, _att("flank", u["id"], P, **FLANK)
    return None, None


def _set(tac, m, s, P, A, new, why):
    s["st"], s["t"] = new, m["tick"]
    tac.log("PK1: %s on the pikes %s: %s (%s)" % (A["id"], P["id"], new, why))


def _sort(tac, P, groups, by, ctx, A_id):
    """Own attackers of P: (frontal foot, flankers). Own better pikes and skirmishers pass; A is left out."""
    T, fronts, flankers, att = ctx["T"], [], [], set()
    for g in groups:
        if g.get("task") != "attack" or g.get("target") != P["id"]:
            continue
        for uid in g.get("units") or []:
            u = by.get(uid)
            if u is None or not tac.alive(u) or uid in ctx["skip"] or uid in ctx["taken"]:
                continue
            att.add(uid)
            if uid == A_id:
                continue
            if not _foot(tac, u, T):
                if u.get("kind") == "cav" or g.get("attack_from") or not _front(P, u) or tac.contacts(u, [P]):
                    flankers.append(u)   # riders (SP1/SP2 keep them off the front), elephants from the side
            elif (uid, P["id"]) in ctx["ok"] or g.get("keep_range_m"):
                continue                 # own better pike, skirmish: free
            elif str(g.get("name") or "").startswith("Relief SU1") or g.get("attack_from") or not _front(P, u):
                flankers.append(u)       # side or rear attack, SU1 helper: free and a flanker
            else:
                fronts.append(u)
    return fronts, flankers, att


def _flanker(tac, st, groups, gof, P, foes, ctx, s, flankers, conv):
    """Keeps or finds F (search order of the owner rules); a recruited F gets its order again every tick."""
    CC, now, by = ctx["CC"], ctx["now"], ctx["by"]
    F = by.get(s["f"]) if s["f"] else None
    ids = {u["id"] for u in flankers + conv}
    if F is not None:
        if F["id"] in ids or tac.contacts(F, [P]):
            s["fs"] = now
        if not tac.alive(F) or F.get("routing") or F["id"] in ctx["skip"] | (ctx["PT"].pk1_lock(tac, st, P) - ids) or now - s["fs"] > PK1_F_KEEP_S:
            F = None
        elif F["id"] in (ctx.get("shield") or set()) - ids:   # fix 19.11.: the general rides to it (as the PT1 lock)
            tac.log("PK1: %s leaves the flank of the pikes %s: the general rides to it (GE1)" % (F["id"], P["id"]))
            F = None
    if F is None:
        rec, g = None, None
        pick = sorted(flankers, key=lambda u: (u.get("kind") != "cav", _d(_p(u), _p(P))))
        F = pick[0] if pick else None
        if F is None:
            F, g = _recruit(tac, st, gof, P, foes, ctx, "cav")
            rec = "cav" if F else None
        if F is None and conv:
            F = min(conv, key=lambda x: _d(_p(x), _p(P)))
        if F is None:
            F, g = _recruit(tac, st, gof, P, foes, ctx, "foot")
            rec = "foot" if F else None
        if F is not None and g:
            CC._put(groups, gof, F["id"], g)
            tac.log("PK1: %s flanks the pikes %s for %s (%s)" % (F["id"], P["id"], s["a"], rec))
        s["f"], s["rec"], s["fs"], s["fc"] = (F["id"] if F else None), rec, now, None
    elif s["rec"] and F["id"] not in ids and F["id"] not in ctx["f5"] and F["id"] not in (tac.directives or {}) \
            and not (PK1_SHIELD and str((gof.get(F["id"]) or {}).get("name") or "").startswith(GUARD)) \
            and _arb_ok(tac, F["id"], ctx):   # ARB1b: a recruited flanker another module took keeps that order
        g = _cav_order(tac, st, F, P, foes) if s["rec"] == "cav" else _att("flank", F["id"], P, **FLANK)
        if g:
            CC._put(groups, gof, F["id"], g)
            s["fs"] = now
    return F


def _bf1(tac, eid):
    try:
        return __import__("twai_bindfirst").owns(tac, eid)
    except Exception:  # noqa
        return False


def _one(tac, st, groups, gof, P, foes, ctx, m):
    T, CC, now, by, taken, PP = ctx["T"], ctx["CC"], ctx["now"], ctx["by"], ctx["taken"], ctx["PP"]
    if P.get("bearing") is None:
        return   # no facing known: untouched
    if _bf1(tac, P["id"]):   # BF1 (switch twai_bindfirst.BF1_ON): one binder and its flanker, PK1 yields these pikes
        m["P"].pop(P["id"], None)
        return
    s = m["P"].get(P["id"])
    fronts, flankers, att = _sort(tac, P, groups, by, ctx, s["a"] if s else None)
    fronts = [u for u in fronts if _arb_ok(tac, u["id"], ctx, True)]   # ARB1b: front attackers: a safety take
    A = by.get(s["a"]) if s else None
    if A is not None and (not tac.alive(A) or A.get("routing") or A["id"] in ctx["skip"] or A["id"] in taken
                          or not _arb_ok(tac, A["id"], ctx, _front(P, A))):   # ARB1b: taken by a higher claim
        A = None
    elif A is not None and s["st"] in ("HOLD", "PIN") and A["id"] not in att and not tac.contacts(A, [P]):
        if now - s["seen"] <= PK1_DROP_S and not fronts:
            return   # the attack dropped: the state waits for it to come back (no new log line), A is untouched
        A = None
    hold_m = T.CONTACT + PP.off()
    if A is not None and s["st"] == "HOLD" and not _front(P, A) and _d(_p(A), _p(P)) > hold_m + PK1_SIDE_M:
        A = None   # far away and P turned: a side attack, free
    if A is None:
        if s:
            _say(tac, m, ("rel", P["id"], s["a"], now), "PK1: %s leaves the pikes %s" % (s["a"], P["id"]))
            m["P"].pop(P["id"], None)
            s = None
        if not fronts:
            return
        A = min(fronts, key=lambda u: _d(_p(u), _p(P)))
        fronts.remove(A)
        s = m["P"][P["id"]] = {"a": A["id"], "f": None, "st": "HOLD", "t": now, "fs": now, "fc": None, "fl": None,
                               "clear": False, "rec": None, "nof": False, "seen": now, "tight": None}
        tac.log("PK1: %s attacks the pikes %s frontally: holds %d m off, no lone frontal fight" % (
            A["id"], P["id"], PP.off()))
    taken.add(A["id"])
    s["seen"], conv = now, []
    for u in fronts:   # extra frontal attackers go round into a flank
        CC._put(groups, gof, u["id"], _att("flank", u["id"], P, **FLANK))
        _say(tac, m, ("conv", u["id"], P["id"]), "PK1: %s attacks the pikes %s from the flank (one front only)" % (
            u["id"], P["id"]))
        conv.append(u)
        taken.add(u["id"])
    no_f = PF.PIKE1_ON and PF.no_flank(tac, st, P)   # PIKE1: middle wall pike or covered end: no flanker yet
    F = _flanker(tac, st, groups, gof, P, foes, ctx, s, flankers, conv) if s["st"] != "SIDE" and not no_f else None
    if F is not None:
        taken.add(F["id"])
    s["nof"] = F is None
    inc = bool(tac.contacts(A, [P]))
    turned = not _front(P, A)
    hit = F is not None and tac.contacts(F, [P]) and not _front(P, F)
    s["fc"] = (s["fc"] or now) if hit else None
    s["fl"] = now if hit else s["fl"]
    d = _d(_p(A), _p(P))
    s["tight"] = (s["tight"] or now) if d - T.CONTACT < PK1_TIGHT_M else None
    stuck = s["tight"] is not None and now - s["tight"] >= PK1_TIGHT_S
    if PP.PK2_ON and s["st"] in ("HOLD", "BACK"):   # PK2: no PIN, stuck runs back, BACK holds again
        PP.step(tac, m, s, P, A, turned, stuck, d, hold_m, _set, _say)
    elif s["st"] == "HOLD":
        if turned:
            _set(tac, m, s, P, A, "SIDE", "they turned away")
        elif stuck or (F is not None and _eta(tac, F, P) - _eta(tac, A, P) <= PK1_PIN_S):
            _set(tac, m, s, P, A, "PIN", "cannot give ground, fights" + (" without a flanker" if F is None else "")
                 if stuck else "%s is on its way into their side or rear" % F["id"])
    elif s["st"] == "PIN":
        if hit and now - s["fc"] >= PK1_HIT_S:
            s["clear"] = False
            _set(tac, m, s, P, A, "SIDE" if turned else "BACK", "%s hit them%s" % (
                F["id"], ", they turned" if turned else ", pulls back %d m" % PK1_OFF_M))
        elif F is None and not inc and not stuck:
            _set(tac, m, s, P, A, "HOLD", "the flanker is lost")
    elif s["st"] == "BACK":
        s["clear"] = s["clear"] or d >= T.CONTACT * 1.8
        if turned:
            _set(tac, m, s, P, A, "SIDE", "they turned away")
        elif s["clear"] and stuck:
            _set(tac, m, s, P, A, "PIN", "they followed it, it cannot give ground")
        elif F is None:
            _set(tac, m, s, P, A, "HOLD", "the flanker is gone")
        elif now - (s["fl"] or s["t"]) >= PK1_KEEP_S:
            _say(tac, m, ("wait", A["id"], P["id"], s["t"]), "PK1: %s holds at its back point: %s is out of "
                 "contact with the pikes %s (no lone re-pin)" % (A["id"], F["id"], P["id"]))
    elif s["st"] == "SIDE":   # fix 19.11.: the pikes face A again for 2 s: BACK (twai_pikepin.side_exit)
        PP.side_exit(tac, st, m, s, P, A, _set, _say)
    if s["st"] in ("HOLD", "BACK"):
        back = s["st"] == "BACK" or d < hold_m - PK1_GIVE_M   # pulls back or gives ground: runs
        CC._put(groups, gof, A["id"], CC._move("PK1 %s" % s["st"].lower(), A["id"], _spot(P, A, hold_m), _p(P), back))
        if back:
            tac.pk1_free.add(A["id"])   # NR1 lets it go, PH1 drops the phalanx
        tac.notes[A["id"]] = PP.note(P)
        if F is None:
            _say(tac, m, ("nof", P["id"], A["id"]), "PK1: no flanker for %s, %s holds %d m off" % (
                P["id"], A["id"], PP.off()))
            tac.notes[A["id"]] = "PK1: holds %d m off the pikes %s, no flanker: send one into their side or rear" % (
                PP.off(), P["id"])
    else:
        CC._put(groups, gof, A["id"], _att(s["st"].lower(), A["id"], P))
        ctx["ok"].add(A["id"])


def apply(tac, st, groups, foes):
    """One call per tick on the final field groups (between H2 and SP1). tac.pk1_free: BACK units for the NR1 gate."""
    tac.pk1_free = set()
    if not PK1_ON:
        return
    try:
        now = st.get("tick") or 0
        m = _mem(tac, now)
        pikes = [e for e in foes if pike(tac.db, e.get("type")) and tac.alive(e)]
        st["pk1_fronts"] = set(e["id"] for e in pikes if not TRIP.rt(e, "T01-382", "twai_pikes.apply"))
        st["pk1_ok"] = ok = set((a["id"], e["id"]) for a in tac.own(st) for e in pikes if better(tac, a, e))
        __import__("twai_pikepin").publish(tac, st, foes)   # PK2 (switch twai_pikepin.PK2_ON): st["pk1_pinned"]
        if st.get("phase") == "deploy" or getattr(tac, "hopeless", False):
            m["P"].clear()
            return
        for pid in list(m["P"]):
            if pid not in st["pk1_fronts"]:
                tac.log("PK1: the pikes %s rout or are gone: %s released" % (pid, m["P"].pop(pid)["a"]))
        skip = set(tac.retreating) | set(getattr(tac, "withdrawn", ()) or ()) | set(getattr(tac, "hands_off", ()) or ())
        ctx = {"T": _T(), "CC": __import__("twai_cavcycle"), "PT": __import__("twai_plantask"), "now": now, "by": st.get("by_id") or {}, "skip": skip,
               "taken": set(), "ok": ok, "PP": __import__("twai_pikepin"), "f5": set(((tac.__dict__.get("_f5") or {}).get("out") or {}).keys()),
               "shield": _shield(tac, now)}   # fix 19.11. (PK1_SHIELD)
        if PK1_ARB_ON:
            ctx["CC"] = _ArbCC(ctx["CC"], tac, ctx)   # ARB1b: every PK1 put writes the PK1 claim
        gof = ctx["CC"]._group_of(groups)
        for P in sorted(pikes, key=lambda e: (e["id"] not in m["P"], e["id"])):   # running cases first
            if not TRIP.rt(P, "T01-383", "twai_pikes.apply"):
                _one(tac, st, groups, gof, P, foes, ctx, m)
    except Exception as e:  # noqa
        try:
            tac.log("PK1: apply failed: %s" % e)
        except Exception:  # noqa
            pass
