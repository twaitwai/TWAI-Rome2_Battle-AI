"""twai_mayleave.py - ARB7a (rebuild package 6, CRITIC_2 N3, owner answers A3, A4, B, C, D of 04.12.2026): one
predicate for a foot unit leaving a melee, may_leave(unit, reason, safe), with one reason table.

Owner rule (ARCHITECTURE_TARGET section 12, A3): a foot unit leaves a melee only with a REASON and when it is SAFE.
- Reason: it is losing, it is tired (twai_fatigue level 3 "tired" or worse, as H4 and HV1), or it has an ordered exit.
- Safe: a non-losing reliever is in contact (NR1 relievers), or it is much faster than its enemy (json speed_run 1.4 x,
  NR1 much_faster).
- Ordered exits that need no safe (B, C): RW1 withdraw and absolute flight (tac.withdrawn, hands-off, withdraw order)
  leave at once; PT1 tasks, PK1 and PK4 pike pull back (pk1_free, keeps the KNOWN_FIXES PK4 row), EL4, LH1c, ALN1
  (kept as today) and the GE1/GE3 guard and escape jobs.
- Example: fresh hastati at ratio 1.03 with principes in contact stay (no reason); tired hastati with a non-losing
  reliever in contact leave; losing foot with no reliever and not much faster stays (A4: it protects its neighbours).

REASONS lists every source of today's NR1 and MK1 exits with its mark. The result equals today's chain NR1 then MK1
except two owner deltas: "tired" is a reason (D) and GE1/GE3 jobs need no safe (C). Riders are not judged here (F5T1).
Input: NRF1's twai_noretreat.free_set() (the NR1 gate passes it). The NR1 gate calls decide() per unit in melee
(field battles only, st["pa1_field"]); MK1's gate is folded in (twai_meleekeep.gate returns the orders when may_leave
ran this tick). Sieges, streets and ARB7A_ON False: today's NR1 then MK1 chain.
One losing() for both gates returns both verdicts: the MK1 measure (losses, gangpower ratio with the 8 s hold) is the
leave reason; H4 clearly losing (twai_relief2.losing) judges helpers: such a helper is no reliever (NR1_HELP_WIN).
WV1 (section 5, no own step): fact() flags each input as fact or belief; the flags are logged, they do not decide.
One-tick lag: the gates judge this tick's orders; a plan time caller (before ex.step) would see only ex.last, the
order sent one tick ago.
Log "ARB7a:" once per melee episode. Never raises (an error: logged once, today's NR1 and MK1 path). State tac._arb7a.
"""
import sys

ARB7A_ON = True          # ARB7a: one reason table for a foot unit leaving a melee (field only)
GE_EXIT_SRC = ("GE1", "GE3")   # owner C: guard and escape jobs of these sources leave without safe

# (row, today's source, mark). Marks: "exit" = reason, safe not needed; "reason" = reason, needs safe; "safe" = the
# safe test; "safe only" = no reason needed, needs safe (as today: MK1 never judged them); "reason only" = needs a
# reason, safe given (NR1 free role); "outside" = decided before or outside may_leave, unchanged.
REASONS = (
    ("hopeless", "tac.hopeless (GU1, RW1, WF1): NR1 and MK1 return the orders", "outside"),
    ("never", "withdraw, rout, keep, release orders (RW1 withdraw at once)", "exit"),
    ("withdrawn", "tac.withdrawn (RW1, WF1, R2 hopeless cavalry)", "exit"),
    ("hands_off", "tac.hands_off (absolute flight after the withdraw line)", "exit"),
    ("PK1/PK4", "tac.pk1_free (PK1 BACK, PK4 pull back from a pike front)", "exit"),
    ("PT1", "twai_plantask.nr_free (Claude plan task)", "exit"),
    ("EL4", "twai_elchain.nr_free (elephant on to the next melee)", "exit"),
    ("LH1c", "twai_lineintact.nr_free (baited phalanx member back to its line)", "exit"),
    ("ALN1", "twai_alone.nr_free (lone block member back to its block)", "exit"),
    ("GE1/GE3", "group of GE1 or GE3 (guard general, general escapes): owner C, today NR1 needed safe", "exit"),
    ("rider", "NR1 free_role: cavalry, chariot, mounted general (F5T1 judges riders)", "outside"),
    ("skirmisher", "NR1 free_role missile_inf, javelin_inf: MK1 still needed a reason", "reason only"),
    ("foot general", "general on foot: NR1 judged it, MK1 never", "safe only"),
    ("elephant", "elephant role: NR1 judged it, MK1 never (EL4 has its own exits)", "safe only"),
    ("phalanx", "NR1d phalanx hold and PHC1 close (before may_leave)", "outside"),
    ("chase", "NR1b/NR1c chase hold (out of melee)", "outside"),
    ("wavering", "H1 level 4 or more (MK1_WAVER_LEVEL)", "reason"),
    ("claim", "exit, emergency or task claim (twai_arbclaim, MK1 FREE_CLASSES)", "reason"),
    ("group", "exit, emergency or task group class (twai_arbiter, MK1 FREE_CLASSES)", "reason"),
    ("relief", "H4 'Relief' group (MK1 FREE_GROUPS)", "reason"),
    ("losing", "losing() MK1 verdict: losses over max(3, his) in 6 s, ratio under 1.0 when not held 8 s", "reason"),
    ("tired", "tired(): twai_fatigue level 3 or more (owner D, new)", "reason"),
    ("relieved", "NR1 relievers: each enemy its own non-losing helper, 3 s in contact, half the men", "safe"),
    ("faster", "NR1 much_faster: json speed_run 1.4 x the fastest enemy in contact", "safe"),
)
OLD = ("old",)   # decide() result: use today's NR1 path for this unit


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def on(st):
    """ARB7a runs: switch on and a field battle (PA1 mark of Tactician.step)."""
    return bool(ARB7A_ON and st and st.get("pa1_field"))


def _mem(tac, now):
    m = tac.__dict__.get("_arb7a")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_arb7a"] = {"tick": None, "kept": {}, "said": set(), "done": None, "err": False}
    m["tick"] = now
    return m


def _err(tac, e):
    m = tac.__dict__.get("_arb7a") or {}
    if not m.get("err"):
        m["err"] = True
        try:
            tac.log("ARB7a error: %s: %s (NR1 and MK1 as before)" % (type(e).__name__, e))
        except Exception:  # noqa: BLE001
            pass


def fact(tac, item, uid=None):
    """WV1: "fact" or "belief" for an input of may_leave (section 5 table). Fatigue is a fact when FM1c measured it
    within twai_fatsync.STALE_S; contact, losing and relief are beliefs; men, routing and json speed are facts."""
    if item in ("men", "routing", "speed"):
        return "fact"
    if item == "fatigue":
        try:
            FS = _mod("twai_fatsync")
            m = FS.measured(uid, getattr(tac, "fatigue", None))
            return "fact" if m and m[2] is not None and m[2] <= FS.STALE_S else "belief"
        except Exception:  # noqa: BLE001
            return "belief"
    return "belief"


def tired_level():
    """The "tired" level: twai_heavyfoot.HV_TIRED (3.0, twai_fatigue label "tired"), shared with HV1."""
    try:
        return float(_mod("twai_heavyfoot").HV_TIRED)
    except Exception:  # noqa: BLE001
        return 3.0


def tired(tac, uid):
    """(tired, level or None): twai_fatigue level at least tired_level()."""
    try:
        lv = tac.fatigue.level(uid)
    except Exception:  # noqa: BLE001
        lv = None
    return (lv is not None and lv >= tired_level()), lv


def losing(tac, u, near, foes, now, kept=None):
    """One losing() for NR1 and MK1. Returns {"mk1": (bool, why), "h4": bool, "held": bool, "ratio": r}.
    mk1: MK1's measure (own losses over max(MK1_LOSS_MEN, his) in MK1_LOSS_S, or gangpower ratio under MK1_RATIO
    while not held MK1_HOLD_S after the last keep). h4: H4 clearly losing (NR1's helper test, NR._losing)."""
    MK, NR = _mod("twai_meleekeep"), _mod("twai_noretreat")
    uid = u["id"]
    mine = MK._lost(tac, uid, now)
    his = sum(MK._lost(tac, e["id"], now) for e in near)
    held = kept is not None and now - kept.get(uid, -10 ** 9) < MK.MK1_HOLD_S
    out = {"held": held, "ratio": None, "mine": mine, "his": his}
    if mine > max(MK.MK1_LOSS_MEN, his):
        out["mk1"] = (True, "losing: %d men in %d s, his %d" % (mine, MK.MK1_LOSS_S, his))
    else:
        r = MK.value(tac, u, near)
        out["ratio"] = r
        out["mk1"] = ((r < MK.MK1_RATIO and not held), "ratio %.2f, %d men in %d s%s" % (
            r, mine, MK.MK1_LOSS_S, ", held" if held else ""))
    out["h4"] = NR._losing(tac, u, foes, now)
    return out


def ctx(tac, ex, st, orders, own, foes, skip, nrmem):
    """Per tick context for decide(), built by the NR1 gate (None: off, no field battle or an error). Runs the
    observe part (hold memory and log episodes end for units out of melee)."""
    if not on(st):
        return None
    try:
        now = st["tick"]
        m = _mem(tac, now)
        NR = _mod("twai_noretreat")
        for u in own:
            near = NR.touching(u, foes)
            if not near or not NR.fighting(tac, u, now, near):
                m["kept"].pop(u["id"], None)
                m["said"] = {s for s in m["said"] if s[0] != u["id"]}
        gname = {x: str(g.get("name") or "") for g in getattr(ex, "groups", None) or () for x in g.get("units") or ()}
        m["done"] = now
        return {"tac": tac, "ex": ex, "st": st, "orders": orders, "own": own, "foes": foes, "skip": skip,
                "nrmem": nrmem, "now": now, "m": m, "gname": gname}
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


def exit_source(tac, st, uid, now):
    """The exit row of a unit in NRF1's free set (for the log)."""
    if uid in (getattr(tac, "withdrawn", None) or ()):
        return "withdrawn"
    if uid in (getattr(tac, "hands_off", None) or ()):
        return "hands_off"
    if uid in (getattr(tac, "pk1_free", None) or ()):
        return "PK1/PK4"
    for row, name, args in (("PT1", "twai_plantask", (tac, st)), ("EL4", "twai_elchain", (tac, now)),
                            ("LH1c", "twai_lineintact", (tac, st, now)), ("ALN1", "twai_alone", (tac, st, now))):
        try:
            if uid in (_mod(name).nr_free(*args) or ()):
                return row
        except Exception:  # noqa: BLE001
            pass
    return "free set"


def _say(c, uid, kind, text):
    m = c["m"]
    if (uid, kind) not in m["said"]:
        m["said"].add((uid, kind))
        try:
            c["tac"].log(text)
        except Exception:  # noqa: BLE001
            pass


def _hold(c, u, t, why, kind):
    tac, ex, uid = c["tac"], c["ex"], u["id"]
    try:
        ex.status[uid] = "stays in melee with %s (ARB7a)" % t["id"]
        tac.notes[uid] = "ARB7a: stays in melee with %s (%s); %s" % (t["id"], why, tac.notes.get(uid) or "-")
    except Exception:  # noqa: BLE001
        pass
    _say(c, uid, kind, "ARB7a: %s stays in melee with %s (%s)" % (uid, t["id"], why))
    try:   # ARB5: native proposal of the may_leave family (record only, twai_propose; nothing in "off")
        _mod("twai_propose").propose(tac, uid, "job", ("attack", t["id"], "melee"), "ARB7a", cls="melee", level="R",
                                     why=why, label="melee stay %s" % t["id"], now=c["now"], effects=(
                                         "ex.status", "tac.notes", "_arb7a.said") + (
                                         ("_arb7a.kept",) if kind == "stay reason" else ()))
    except Exception:  # noqa: BLE001
        pass
    return ("attack", t["id"], "melee")


def kind_of(tac, u):
    """Which rows judge u: "rider" (not judged here), "skirmisher" (reason only), "safe only" (foot general,
    elephant) or "foot" (reason and safe)."""
    NR, MK = _mod("twai_noretreat"), _mod("twai_meleekeep")
    free, foot = NR.free_role(tac, u), MK._foot(tac, u)
    if free:
        return "skirmisher" if foot else "rider"
    return "foot" if foot else "safe only"


def safe(c, u, near):
    """(safe, why): NR1 relievers (non-losing) or much faster."""
    NR, tac, now = _mod("twai_noretreat"), c["tac"], c["now"]
    by = NR.relievers(c["nrmem"], c["own"], u, near, now, c["orders"], c["foes"], c["skip"], tac)
    if by:
        return True, "relieved by %s" % ", ".join(by)
    fast, mine, theirs = NR.much_faster(tac, u, near)
    sp = "%s vs %s m/s, %s" % (NR._f(mine), NR._f(theirs), fact(tac, "speed"))
    return (True, "much faster: " + sp) if fast else (False, "no relief, not much faster: " + sp)


def reason(c, u, near):
    """(row or None, why): the first reason row that holds (MK1 order, then tired, then losing()'s MK1 verdict; the H4
    verdict only judges helpers, as NR1_HELP_WIN today)."""
    MK, ARB, tac, now, uid = _mod("twai_meleekeep"), _mod("twai_arbiter"), c["tac"], c["now"], u["id"]
    kept = c["m"]["kept"]
    h1 = getattr(tac, "h1", None)
    if h1 is not None and (h1.level(uid) or 0) >= MK.MK1_WAVER_LEVEL:
        return "wavering", "wavering (H1 level %s)" % h1.level(uid)
    cl = MK._claim(tac, uid, now)
    if cl in MK.FREE_CLASSES:
        return "claim", "%s claim" % cl
    gn = c["gname"].get(uid, "")
    if gn.startswith(MK.FREE_GROUPS):
        return "relief", "H4 relief group"
    if ARB.owner_of(gn)[1] in MK.FREE_CLASSES:
        return "group", "%s group %s" % (ARB.owner_of(gn)[1], gn)
    lo = losing(tac, u, near, c["foes"], now, kept)
    if lo["ratio"] is None:   # losses over the limit (MK1 rule)
        return "losing", lo["mk1"][1]
    ti, lv = tired(tac, uid)
    if ti:
        return "tired", "tired: level %.1f %s" % (lv, fact(tac, "fatigue", uid))
    if lo["mk1"][0]:
        return "losing", lo["mk1"][1]
    if not lo["held"]:
        kept[uid] = now
    return None, "not losing: %s%s" % (lo["mk1"][1], "" if lv is None else ", fatigue %.1f %s" % (
        lv, fact(tac, "fatigue", uid)))


def decide(c, u, o, near):
    """may_leave for one own unit in melee (NR1 gate, after its phalanx hold). Returns the hold order, None (the
    order goes out) or OLD (an error: today's NR1 path for this unit)."""
    if c is None or c["m"].get("err_tick") == c["now"]:
        return OLD
    try:
        return _decide(c, u, o, near)
    except Exception as e:  # noqa: BLE001
        c["m"]["err_tick"], c["m"]["done"] = c["now"], None   # MK1's own gate runs again this tick
        _err(c["tac"], e)
        return OLD


def _decide(c, u, o, near):
    NR, tac, uid = _mod("twai_noretreat"), c["tac"], u["id"]
    if not o or o[0] in NR.NEVER:
        return None   # row "never": withdraw (RW1 at once), rout, keep, release
    ids = {e["id"] for e in near}
    if not NR.leaving(o, u, ids):
        return None
    who = ", ".join(sorted(ids))
    if uid in c["skip"]:   # NRF1 free set: ordered exits without safe
        if (uid, "exit") not in c["m"]["said"]:   # the source lookup only once per episode
            _say(c, uid, "exit", "ARB7a: %s leaves the melee with %s (ordered exit %s, no safe needed)" % (
                uid, who, exit_source(tac, c["st"], uid, c["now"])))
        return None
    own, cls = _mod("twai_arbiter").owner_of(c["gname"].get(uid, ""))
    if own in GE_EXIT_SRC:   # owner C: GE1/GE3 guard and escape jobs
        _say(c, uid, "exit", "ARB7a: %s leaves the melee with %s (ordered exit %s job, no safe needed)" % (
            uid, who, own))
        return None
    k = kind_of(tac, u)
    if k == "rider":
        return None   # riders keep their own rules (F5T1)
    if k != "skirmisher":
        ok, swhy = safe(c, u, near)
        if not ok:   # NR1 held it today: MK1's hold memory is not touched
            return _hold(c, u, max(near, key=lambda e: e["men"]), swhy, "stay safe")
    else:
        swhy = "skirmisher (safe given)"
    if k == "safe only":
        _say(c, uid, "leave", "ARB7a: %s leaves the melee with %s (%s, no reason needed as today; %s)" % (
            uid, who, k, swhy))
        return None
    row, why = reason(c, u, near)
    if row is None:
        return _hold(c, u, max(near, key=lambda e: (e.get("men") or 0, e["id"])), "no reason, %s; %s" % (why, swhy),
                     "stay reason")
    c["m"]["kept"].pop(uid, None)
    _say(c, uid, "leave", "ARB7a: %s leaves the melee with %s (%s; %s)" % (uid, who, why, swhy))
    return None


def folded(tac, st):
    """MK1 hook: True when may_leave judged this tick in the NR1 gate (MK1 folded in, the orders go on unchanged)."""
    try:
        m = tac.__dict__.get("_arb7a")
        return bool(on(st) and m and m.get("done") is not None and m.get("done") == st.get("tick"))
    except Exception:  # noqa: BLE001
        return False


def table():
    """{row: mark} of REASONS."""
    return {r: k for r, _s, k in REASONS}
