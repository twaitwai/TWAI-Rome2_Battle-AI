"""twai_rearlend.py - RGL1 (owner 07.12., session 20261207_011840 battle 1, Brundisium greek_port_a, 01:29:04): RG1
lends a quiet blockade holder when no free spear is there.

Scene: Roman foot came down from the south wall and got behind the West gate blockade (A1.4 + A1.6, in melee). RG1
logged "no free spear or pike unit to block the way of E1.12": the reserve was on the wall or routing, and the hoplite
A1.5 stood idle on the quiet passage at the square (85, 46), almost next to the intruder, but RG1 never takes a
blockade holder. The owner: the reserve phalanx should attack them or catch them at the nearest choke point.

Rule (only inside RG1's own case, an intruder RG1 already found BEHIND a blockade):
- RG1 picks a free spear or pike first (unchanged). When there is none, RGL1 lends a holder of ANOTHER blockade before
  RG1 falls back to the general: siege role "block" or "choke" (never the square holder), pike, hoplite or spear
  (twai_citywall2.kind), on the ground inside, not the general, not in melee, no Claude directive, not withdrawn.
- Quiet and alone: no enemy but the intruder (on the ground or on the wall) within RGL1_QUIET_M of any unit of its
  blockade, nor of the intruder. An enemy in front of a post keeps the holder there, and an intruder with fresh enemies
  right behind it lends nobody (the CTY1b bait scenes S7/S8: only a lone intruder behind a blockade starts a loan).
- Reach: its street arrival time at the intruder (street net at json run speed) is at most RGL1_WINDOW_S.
- The lent holder attacks the intruder when that one is in melee with an own unit or within RGL1_STRIKE_M of the
  holder; else RG1 places it as any interceptor (block point behind the blockade, brace, attack at the rear).
- The loan ends when the RG1 episode ends, the post is no longer quiet, the holder fights another enemy, or after
  RGL1_MAX_S. Then the holder rests RGL1_REST_S from new loans; its siege role never changed, so the siege
  assignment sends it back to its post.
Hooks: twai_rearguard.foot (pick, keep, strike), behind RGL1_ON. Log prefix "RGL1:". Memory tac._rgl. Never raises
(old RG1 behaviour on any error). No import of twai_tactics.
RGL1 fix 09.12. (owner decision 09.12.): also in the village defence (switch RGL1_VIL_ON; RG1 runs there through
twai_vilcity): a quiet VIL1 gap holder (role "block") may be lent; the VIL4e square entry holders ("square") never
(VIL4h lends those to H4 reliefs, so the two lends never take the same unit); after the loan VIL1 sends it back."""
import math

RGL1_ON = True            # switch RGL1 (owner 17.11.: new switches default ON; only better: see test_twai_rgl1)
RGL1_VIL_ON = True        # RGL1 fix 09.12.: a quiet VIL1 gap holder may be lent in the village defence too
RGL1_ROLES = ("block", "choke")   # lendable siege roles (never "square": the last post at the victory point)
RGL1_KINDS = ("pike", "hoplite", "spear")
RGL1_QUIET_M = 100.0      # TWAI guess: no other enemy this near the lender's blockade (RG1 rear radius 80 m + 20 m)
RGL1_WINDOW_S = 25.0      # the forecast window (twai_forecast.FC_WINDOW_S, CTY1b's lender window)
RGL1_STRIKE_M = 60.0      # TWAI guess: an intruder this near the lent holder is attacked at once
RGL1_MAX_S = 60           # TWAI guess: a loan lasts at most this long
RGL1_REST_S = 30          # TWAI guess: a returned holder lends no more for this long (CTY1B_REST_S)
LBL = "RGL1: "


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _p(u):
    return (u["x"], u["z"])


def mem(tac):
    m = getattr(tac, "_rgl", None)
    if m is None:
        m = tac._rgl = {"lent": {}, "rest": {}, "err": False}
    return m


def _err(tac, where, e):
    m = mem(tac)
    if not m["err"]:
        m["err"] = True
        tac.log(LBL + "error in %s: %s: %s (old RG1 behaviour)" % (where, type(e).__name__, e))


def _RG():
    import twai_rearguard as RG
    return RG


def _role(tac, u):
    return ((getattr(tac, "siege_roles", None) or {}).get(u["id"]) or (None, None))[0]


def _kind_ok(tac, u):
    import twai_citywall2 as CW
    try:
        return CW.kind(tac, u) in RGL1_KINDS
    except Exception:  # noqa: BLE001
        return False


def _group(tac, st, u):
    return next((g for g in _RG().blockades(tac, st) if any(x["id"] == u["id"] for x in g)), [u])


def quiet(tac, st, u, foes, e):
    """True: no enemy but the intruder e within RGL1_QUIET_M of any unit of u's blockade (its post is quiet) or of e
    (the intruder is alone: no fresh enemies right behind it lure the holder into a bait)."""
    grp = _group(tac, st, u) + [e]
    return not any(f["id"] != e["id"] and not f.get("routing") and any(_d(_p(f), _p(x)) <= RGL1_QUIET_M for x in grp)
                   for f in foes)


def street_s(tac, u, e):
    """Street arrival time of u at e (street net at json run speed); straight line when one is off the net."""
    import twai_streetcav as SC
    import twai_streets as STR
    c = tac.city
    src, se = SC._src(c, _p(u))[1], SC._src(c, _p(e))[1]
    best = None
    for n, d0 in (se or {}).items():
        r = STR.path(c, src, n) if src else None
        if r is not None:
            L = r[0] + d0
            best = L if best is None else min(best, L)
    if best is None:
        best = _d(_p(u), _p(e))
    return best / max(0.5, STR.Spread.speed(tac, u))


def lendable(tac, st, u, e, B, foes, now):
    """u may be lent against the intruder e (B: the blockade e is behind)."""
    RG = _RG()
    if any(x["id"] == u["id"] for x in B) or _role(tac, u) not in RGL1_ROLES or tac.is_general(u):
        return False
    if u.get("kind") in ("cav", "ship") or u.get("routing") or not RG._ground(tac, u) or not _kind_ok(tac, u):
        return False
    if any(u["id"] in (getattr(tac, k, None) or ()) for k in ("withdrawn", "hands_off")):
        return False
    d = (getattr(tac, "directives", None) or {}).get(u["id"])
    if d and len(d) > 1 and d[1] is not None and d[1] >= now:
        return False
    if RG._melee(u, foes) or mem(tac)["rest"].get(u["id"], -1) > now:
        return False
    return quiet(tac, st, u, foes, e) and street_s(tac, u, e) <= RGL1_WINDOW_S


def pick(tac, st, e, B, own, foes, taken, pt):
    """Hook RG.foot: a quiet blockade holder for the intruder e, or None (then RG1 goes on as before)."""
    try:
        m, now = mem(tac), st["tick"]
        if not RGL1_VIL_ON and __import__("twai_vilcity").inside(tac):   # RGL1 fix 09.12.: village switch
            return None
        c = [u for u in own if u["id"] not in taken and lendable(tac, st, u, e, B, foes, now)]
        if not c:
            return None
        u = min(c, key=lambda x: (_d(_p(x), _p(e)), x["id"]))
        m["lent"][u["id"]] = (e["id"], now)
        tac.log(LBL + "%s (%s, quiet post) is lent to RG1 against %s behind the blockade of %s (%.0f s by street)" % (
            u["id"], _role(tac, u), e["id"], "+".join(x["id"] for x in B), street_s(tac, u, e)))
        return u
    except Exception as ex:  # noqa: BLE001
        _err(tac, "pick", ex)
        return None


def _end(tac, uid, why, now):
    m = mem(tac)
    if m["lent"].pop(uid, None) is not None:
        m["rest"][uid] = now + RGL1_REST_S
        tac.log(LBL + "%s goes back to its post (%s)" % (uid, why))


def keeps(tac, st, u, e, foes):
    """Hook RG.foot: True while the lent holder u stays on the job against e."""
    try:
        m, now = mem(tac), st["tick"]
        ln = m["lent"].get(u["id"])
        if ln is None:
            return False
        if ln[0] != e["id"] or u.get("routing") or not _RG()._ground(tac, u):
            _end(tac, u["id"], "the intruder changed or the holder is down", now)
            return False
        if now - ln[1] > RGL1_MAX_S:
            _end(tac, u["id"], "loan over %d s" % RGL1_MAX_S, now)
            return False
        if not quiet(tac, st, u, foes, e):
            _end(tac, u["id"], "another enemy comes to its post or to %s" % e["id"], now)
            return False
        return True
    except Exception as ex:  # noqa: BLE001
        _err(tac, "keeps", ex)
        return False


def tidy(tac, st):
    """Ends loans whose RG1 job is gone (episode over, intruder dead or gone)."""
    try:
        m, jobs = mem(tac), _RG()._mem(tac)["job"]
        for uid, (eid, _t) in list(m["lent"].items()):
            if jobs.get(eid) != uid:
                _end(tac, uid, "%s is no longer behind the blockade" % eid, st["tick"])
    except Exception as ex:  # noqa: BLE001
        _err(tac, "tidy", ex)


def strike(tac, st, u, e, own, out):
    """Hook RG.foot: the lent holder attacks the intruder when it fights an own unit or is near; True = order written."""
    try:
        if u["id"] not in mem(tac)["lent"]:
            return False
        RG = _RG()
        busy = RG._melee(e, [x for x in own if x["id"] != u["id"]])
        if not (busy or _d(_p(u), _p(e)) <= RGL1_STRIKE_M):
            return False
        out[u["id"]] = RG._g(u["id"], "attack", target=e["id"], run=True, on_target_lost="halt")
        tac.notes[u["id"]] = "RGL1: lent from its quiet post, attacks %s behind the blockade" % e["id"]
        return True
    except Exception as ex:  # noqa: BLE001
        _err(tac, "strike", ex)
        return False
