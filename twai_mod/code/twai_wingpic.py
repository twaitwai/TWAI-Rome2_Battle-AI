"""twai_wingpic.py - the one cavalry wing picture (REPLY1 fix 15.12., cavalry leader design step 2) for every rider reader.

Why: in the game test 20261214_224408 the right wing (A2.4, A2.5 against E1.1 and E1.17) was judged by four modules with
four different numbers (CH1 wing ratio for a "Hammer" group, CH1 army ratio and local ratio for any other group, F3 and
FE1 and CS1 with no wing number at all), so the ratio flipped 0.42 -> 1.73 -> 0.42 between two ticks and a lone attack
won. Last writer wins, no module was wrong in itself.

The picture, once per tick and per side of twai_command.SECTORS (left, centre, right):
- own riders = the cavalry formation units of that side (twai_command._formation), alive, not routing, never the general
  (GE4 keeps his home, as twai_reply.wing_ok), plus own riders of another side that reach their centre within
  CH1_WINDOW_S (a pair split by the border of the centre band is one wing; code fact, the design had the side only);
- enemies = the known free enemy riders of that side (the CMD1 board rule: not in melee, or winning it within
  REPLY1_BOARD_S, twai_reply.free_at) plus every free enemy rider of another side that reaches the centre of the own
  riders within CH1_WINDOW_S (twai_reply.free_cav, twai_reply._reach: always measured from that centre, never from a
  clash point, so a rider walking in and out of CH1's local radius does not change the picture);
- ratio = twai_reply.wing_ratio (STR1 strength x GP flank).
State per side with hysteresis: "cover" the moment the ratio is under REPLY1_WING_R (1.0); back to "free" only at
CH1_KEEP_R (1.2) or more and after CH1_HOLD_S (10 s, the CH1 hold) of cover. First sight: under 1.0 cover, else free.
Log "REPLY1: wing <side> <state> own <ids> vs <ids> ratio r" on a state change only.

Readers (each a hook of a few lines behind REPLY1_ON and REPLY1_PIC_ON): twai_cavhold._judge (a cover side: the
picture's ratio, no local CH1_LOCAL_R exception, no army state; a free side: as before, a Hammer uses the picture ratio),
twai_arb5rider.note_ch1 (stores the picture ratio), twai_gangup._target_ok and twai_farfoes._hunt (no gang or hunt on a
free rider or general of a cover side), twai_cavsweep._apply (a rider of a cover side is no hunter), twai_reply.wing_ok
(CMD2 cover task and CMD4f bait read the state). The picture is built from the state of the tick and not from tac.board,
because the board is rebuilt after CH1, F3, FE1 and CS1 have run (their board would be one tick old).
No tactics hook. Switch off: every reader behaves as before. Never raises (no picture = no veto).
"""
import twai_tripwire as TRIP   # noqa: F401  (P2b tripwires, log only)

from twai_unitq import mod_get as _m

REPLY1_PIC_ON = True      # REPLY1 fix 15.12.: one wing picture for CH1, ARB5, F3, FE1, CS1 and the CMD2 cover task


def on():
    """Both switches (REPLY1 and the picture)."""
    try:
        return bool(REPLY1_PIC_ON and _m("twai_reply").REPLY1_ON)
    except Exception:  # noqa
        return False


def advance(rec, r, now, win_r, keep_r, hold_s):
    """Pure hysteresis step. rec = None or {"state", "t0"}; returns the new rec (a copy).
    First sight: r under win_r cover, else free. Free: r under win_r goes cover at once. Cover: free again only when
    r is at keep_r or more and the cover has lasted hold_s (the CH1 hold: a hold lasts at least that long)."""
    if rec is None or now < rec["t0"]:
        return {"state": "cover" if r < win_r else "free", "t0": now}
    if rec["state"] == "free":
        return {"state": "cover", "t0": now} if r < win_r else dict(rec)
    return {"state": "free", "t0": now} if r >= keep_r and now - rec["t0"] >= hold_s else dict(rec)


def _consts():
    RP, CH = _m("twai_reply"), _m("twai_cavhold")
    return RP, RP.REPLY1_WING_R, CH.CH1_KEEP_R, float(CH.CH1_HOLD_S), float(CH.CH1_WINDOW_S)


def _fmt(ids):
    return "+".join(sorted(ids)) or "none"


def _build(tac, st):
    """{"side": {side: {"state", "ratio", "own", "enemy"}}, "frame": (anchor, lat, band)} of this tick, or None."""
    RP, win_r, keep_r, hold_s, window = _consts()
    CMD = _m("twai_command")
    T = _m("twai_tactics")
    now = st.get("tick") or 0
    fwd, lat = tac.axes()
    anchor = tuple(tac.anchor)
    band = CMD.centre_band(tac, st, anchor, lat)
    sec = lambda u: CMD.sector_of((float(u["x"]), float(u["z"])), anchor, lat, band)   # noqa: E731
    land = [u for u in st.get("units") or () if u.get("kind") != "ship"]
    alive = [u for u in land if u.get("side") == "A" and tac.alive(u)]
    riders = {s: [] for s in CMD.SECTORS}
    for u in alive:
        if (not u.get("routing") and not tac.is_general(u) and CMD._formation(tac, u, T) == "cavalry"):
            riders[sec(u)].append(u)
    for uid, to in _m("twai_cavjob").riding(tac, now).items():   # CMD4 fix 15.12.: a rider riding over counts where it rides to
        mv = next((u for s in CMD.SECTORS for u in riders[s] if u["id"] == uid), None)
        if mv is not None and to in riders and sec(mv) != to:
            riders[sec(mv)].remove(mv)
            riders[to].append(mv)
    his = [e for e in _m("twai_enemyview").known(tac, st) if e.get("kind") != "ship" and (e.get("men") or 0) > 0
           and not e.get("routing") and CMD._rider(tac, e, T)]
    free = {s: [] for s in CMD.SECTORS}
    for e in his:
        if tac.contacts(e, alive) and not RP.free_at(tac, st, e, alive) <= RP.REPLY1_BOARD_S:   # the CMD1 board rule
            continue
        free[sec(e)].append(e)
    mem = tac.__dict__.setdefault("_wpic", {})
    if now < mem.get("now", now):   # time went backwards: a new battle
        mem.clear()
    side_rec = mem.setdefault("side", {})
    out = {}
    for s in CMD.SECTORS:
        own, es = list(riders[s]), list(free[s])
        if own:
            cx = sum(float(u["x"]) for u in own) / len(own)
            cz = sum(float(u["z"]) for u in own) / len(own)
            mine = {u["id"] for u in own}
            for o in CMD.SECTORS:   # an own rider of another side that reaches the rider centre in time fights with it
                own += [u for u in riders[o] if o != s and u["id"] not in mine and RP._reach(tac, u, (cx, cz), window)]   # (a
                # pair split by the border of the centre band is one wing, not two lone riders)
            ids = {e["id"] for e in es}
            for o in CMD.SECTORS:   # a free rider of another side that reaches the rider centre in time counts too
                for e in free[o]:
                    if o != s and e["id"] not in ids and RP.free_cav(tac, st, e, alive, window) and RP._reach(
                            tac, e, (cx, cz), window):
                        es.append(e)
                        ids.add(e["id"])
        r = RP.wing_ratio(tac, own, es)
        old = side_rec.get(s)
        new = advance(old, r, now, win_r, keep_r, hold_s)
        if new["state"] == "cover" and _m("twai_cs1commit").wing_held(tac, now, [u["id"] for u in own]):
            new = {"state": "free", "t0": now}   # CS1 fix 15.12.: a wing in a held rider melee is not "cover"
        if old is None or new["state"] != old["state"]:
            RP.say(tac, ("wing", s, new["state"], now), "wing %s %s own %s vs %s ratio %s" % (
                s, new["state"], _fmt(u["id"] for u in own), _fmt(e["id"] for e in es),
                "inf" if r == float("inf") else "%.2f" % r), now)
        side_rec[s] = new
        out[s] = {"state": new["state"], "ratio": r, "own": [u["id"] for u in own], "enemy": [e["id"] for e in es]}
    mem["now"] = now
    return {"side": out, "frame": (anchor, lat, band), "sector": sec}


def picture(tac, st):
    """The wing picture of this tick (memo on tick and state dict), or None (off, no anchor, error)."""
    if not on() or not isinstance(st, dict):
        return None
    try:
        mem = tac.__dict__.setdefault("_wpic", {})
        key = (st.get("tick") or 0, id(st))
        if mem.get("key") == key and "pic" in mem:
            return mem["pic"]
        pic = _build(tac, st)
        mem = tac.__dict__.setdefault("_wpic", {})
        mem["key"], mem["pic"] = key, pic
        return pic
    except Exception:  # noqa
        return None


def bound_for(tac, st, side):
    """CMD4 fix 15.12.: ids of the own riders riding over to `side` (their ride-over offer won within 3 s): the picture counts
    them at that side's wing. No picture or no ride: []."""
    try:
        return sorted(u for u, s in _m("twai_cavjob").riding(tac, (st or {}).get("tick")).items() if s == side)
    except Exception:  # noqa
        return []


def side_of(tac, st, u):
    """Side (left, centre, right) of unit u by this tick's frame, or None."""
    pic = picture(tac, st)
    if pic is None or u is None:
        return None
    try:
        return pic["sector"](u)
    except Exception:  # noqa
        return None


def read(tac, st, u, t=None):
    """(ratio, state, side) of the side of the target t, or None. The target's side counts only for an enemy rider or
    general on a side that has own riders; else (no target, a foot target, a side without own riders) the rider u's own
    side: a rider that attacks foot is judged where it stands (design said "the target's side", the code facts: the
    threat to a rider is the free riders of its own wing, test_twai_reply1 foot target)."""
    pic = picture(tac, st)
    if pic is None:
        return None
    side = None
    if t is not None:
        try:
            CMD, T = _m("twai_command"), _m("twai_tactics")
            if CMD._rider(tac, t, T) or tac.is_general(t):
                side = side_of(tac, st, t)
                if not (pic["side"].get(side) or {}).get("own"):
                    side = None
        except Exception:  # noqa
            side = None
    if side is None:
        side = side_of(tac, st, u)
    rec = pic["side"].get(side)
    return None if rec is None else (rec["ratio"], rec["state"], side)


def ratio_for(tac, st, uid, target=None):
    """The wing ratio of the target's side (the rider's side when there is no target), or None."""
    by = (st or {}).get("by_id") or {x["id"]: x for x in (st or {}).get("units") or ()}
    t = by.get(target) if isinstance(target, str) else target
    r = read(tac, st, by.get(uid), t)
    return None if r is None else r[0]


def state_of(tac, st, side):
    """"cover" or "free" of a side (twai_reply.wing_ok), or None without a picture."""
    pic = picture(tac, st)
    rec = (pic or {}).get("side", {}).get(side)
    return None if rec is None else rec["state"]


def cover(tac, st, u, t=None):
    """True when the side of t (else of u) is "cover". No picture: False."""
    r = read(tac, st, u, t)
    return bool(r is not None and r[1] == "cover")


def veto(tac, st, u, e):
    """True when a gang or hunt on the enemy e must not start or go on: e is a rider or a general and it is an enemy of
    a "cover" wing (it stands on a cover side, or a cover wing counts it: it reaches those riders in time)."""
    if not on():
        return False
    try:
        CMD, T = _m("twai_command"), _m("twai_tactics")
        if not (CMD._rider(tac, e, T) or tac.is_general(e)):
            return False
        pic = picture(tac, st)
        if pic is None:
            return False
        if any(r["state"] == "cover" and e["id"] in r["enemy"] for r in pic["side"].values()):
            return True
        return cover(tac, st, u, e)
    except Exception:  # noqa
        return False
