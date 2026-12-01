"""twai_pikepin.py - PK2 (owner 18.11.): pikes are pinned by standing free in front of them, not by fighting them.
Owner: a free own unit near and in front of the pikes is enough; they cannot turn away without opening their flank,
so they are busy and we lose no men. Called from twai_pikes (PK1); switch PK2_ON (off: PK1 exactly as before).
1. PK1 holder: stands PK2_OFF_M beyond contact (tactics CONTACT) in front of the pike P, out of pike reach and inside
   PK1_PIN_M. HOLD never becomes PIN any more (no "flanker within 5 s" attack, no fight when stuck): stuck runs back
   (BACK, pk1_free) and holds again once the gap is restored. SIDE (P turned) stays as in PK1 (with the exit of 3.).
2. pinned(): enemy spear or pike unit S -> own pinner id. Pinner: an own unit (not routing) in melee with S (within
   CONTACT, as twai_noretreat.touching), or a free own unit (in melee with no enemy) at most PK1_PIN_M beyond contact
   inside S's front sector (twai_pikes._front, PK1_FRONT_DEG). Foot is preferred, then free front units, then the
   nearest. Published by twai_pikes.apply as st["pk1_pinned"] (field battles only; read by SP2 and the forecast).
3. SIDE exit (fix 19.11., owner: pikes are never fought frontally; switch PK1_SIDE_EXIT_ON, works with PK2 on or off):
   A in SIDE stands in P's front sector again (P turned back to it) for PK1_SIDE_BACK_S, i.e. on the third tick in
   front: BACK (runs back to the hold spot, pk1_free: NR1 lets it go, PH1 drops the phalanx), then HOLD as usual and
   the flanker search runs again. Only exception: A stays in while P's H1 break score is PK1_SIDE_STAY_AT or more
   (near break). A flanker in contact does not keep A in (PK2: the holder never fights the front, the flanker works).
   A routing P is released by twai_pikes.apply anyway.
Distances "beyond contact" are gaps: unit centres CONTACT (25 m) plus the gap. Never raises."""
import math
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)

PK2_ON = True          # PK2 (owner 18.11.: new behaviour on): pin pikes by standing free in front of them
PK1_PIN_M = 25.0       # owner 18.11.: a free own unit at most this far beyond contact in front of a pike pins it
PK2_OFF_M = 22.0       # the PK1 holder stands this far beyond contact (inside PK1_PIN_M, out of pike reach)
PK1_SIDE_EXIT_ON = True   # fix 19.11. (owner: never fight pikes frontally): SIDE ends when the pikes face A again
PK1_SIDE_BACK_S = 2       # A in P's front sector this long (ticks are seconds, no flicker): SIDE -> BACK
PK1_SIDE_STAY_AT = 70     # ... unless P's H1 break score is this or more (band "near break", twai_breakuse)


def _PK():
    import twai_pikes as PK   # lazy: twai_pikes imports this module
    return PK


def _contact():
    import twai_tactics as T   # lazy: twai_tactics imports twai_pikes
    return T.CONTACT


def _d(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def off():
    """The holder's gap beyond contact: PK2_OFF_M, or PK1_OFF_M with the switch off."""
    return PK2_OFF_M if PK2_ON else _PK().PK1_OFF_M


def note(P):
    """tac.notes text for the PK1 holder (HOLD or BACK)."""
    if not PK2_ON:
        return "PK1: shows the pikes %s a front %d m off, closes only with a flanker on its way" % (
            P["id"], _PK().PK1_OFF_M)
    return "PK2: pins the pikes %s from the front %d m off, never fights their front; a flanker hits their side" % (
        P["id"], PK2_OFF_M)


def step(tac, m, s, P, A, turned, stuck, d, hold_m, set_, say):
    """PK1 states HOLD and BACK with the switch on: SIDE when P turned, stuck HOLD runs back, BACK holds again."""
    if turned:
        set_(tac, m, s, P, A, "SIDE", "they turned away")
    elif s["st"] == "HOLD" and stuck:
        set_(tac, m, s, P, A, "BACK", "too close, runs back out of pike reach (PK2: no frontal fight)")
    elif s["st"] == "BACK" and s["tight"] is None and d >= hold_m - _PK().PK1_GIVE_M:
        s["st"], s["t"] = "HOLD", m["tick"]
        say(tac, m, ("pk2hold", P["id"], A["id"]), "PK2: %s holds in front of the pikes %s again and pins them" % (
            A["id"], P["id"]))


def _brk(tac, eid):
    """H1 break score of eid (0 fresh, 100 breaks) or None (H1 off, unknown unit), as twai_cavcycle._h1."""
    f = getattr(getattr(tac, "h1", None), "score", None)
    try:
        return f(eid) if f else None
    except Exception:  # noqa
        return None


def side_exit(tac, st, m, s, P, A, set_, say):
    """PK1 state SIDE (module text 3.): P faces A again for PK1_SIDE_BACK_S -> BACK, unless P is near break (then A
    stays in, logged once per SIDE entry). st is kept for the hook signature (twai_pikes._one)."""
    if not PK1_SIDE_EXIT_ON:
        return
    now = m["tick"]
    if not _PK()._front(P, A):
        s["sb"] = None
        return
    if s.get("sb") is None:
        s["sb"] = now
    if now - s["sb"] < PK1_SIDE_BACK_S:
        return
    sc = _brk(tac, P["id"])
    if sc is not None and sc >= PK1_SIDE_STAY_AT:
        say(tac, m, ("sidestay", P["id"], A["id"], s["t"]), "PK1: %s stays in on the pikes %s although they face it "
            "again: they are near break (H1 %d)" % (A["id"], P["id"], sc))
        return
    s["sb"], s["clear"], s["tight"] = None, False, None   # fresh BACK: no PIN or stuck from the melee clocks
    set_(tac, m, s, P, A, "BACK", "they face it again, runs back out of pike reach (no frontal fight)")


def field(tac):
    """False in a siege (attack or defence on a city map): PK2 changes nothing there."""
    try:
        return not (callable(getattr(tac, "siege_def", None)) and (tac.siege_def() or tac.siege_att()))
    except Exception:  # noqa
        return False


def _spear(tac, e):
    if e.get("spear"):
        return True
    PK = _PK()
    if PK.pike(tac.db, e.get("type")):
        return True
    import twai_spearguard as SPG
    return bool(SPG.spear_db(tac, e))


def compute(st, tac):
    """Enemy spear or pike id -> own pinner id from the positions of this tick (pure, see the module text)."""
    C, front = _contact(), _PK()._front
    units = VI.vis_units(tac, st)
    live = [u for u in units if u.get("kind") != "ship" and (u.get("men") or 0) > 0 and not u.get("routing")]
    own = [u for u in live if u.get("side") == "A"]
    foes = [u for u in live if u.get("side") == "E"]
    free = {u["id"] for u in own if not any(_d(u, e) <= C for e in foes)}
    out = {}
    for S in foes:
        if not _spear(tac, S):
            continue
        best = None
        for X in own:
            d = _d(X, S)
            if d <= C:
                k = (X.get("kind") == "cav", 1, d)        # in melee with S
            elif X["id"] in free and d <= C + PK1_PIN_M and front(S, X):
                k = (X.get("kind") == "cav", 0, d)        # free in front of S
            else:
                continue
            if best is None or k < best[0]:
                best = (k, X["id"])
        if best is not None:
            out[S["id"]] = best[1]
    return out


def pinned(st, tac=None):
    """The pinned map of this tick: st["pk1_pinned"] when published, else computed (never written here); {} with the
    switch off, in a siege or without a tactician."""
    if not PK2_ON:
        return {}
    try:
        got = (st or {}).get("pk1_pinned")
        if got is not None:
            return got
        if tac is None or not field(tac):
            return {}
        return compute(st, tac)
    except Exception:  # noqa
        return {}


def publish(tac, st, foes=None):
    """twai_pikes.apply: st["pk1_pinned"] every field tick (switch on). Never raises."""
    if not PK2_ON:
        return
    try:
        if field(tac):
            st["pk1_pinned"] = compute(st, tac)
    except Exception as e:  # noqa
        st["pk1_pinned"] = {}
        try:
            tac.log("PK2: pinned set failed: %s" % e)
        except Exception:  # noqa
            pass
