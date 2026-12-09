"""twai_ladder.py - LAD1: the post-executor gate chain as one gate-major ladder (rebuild package 8, today's orders).

Why: CRITIC_2 N1 and N4, ARCHITECTURE_TARGET section 11 R1 and R3, section 13. Six gates rewrite the executor's
orders one after the other in Commander.tick (ALN1, WS1b, NR1, MK1, TP1, RP1). The target has one reflex ladder with
a stage column (plan, executor, post). LAD1 builds the post stage as one table with a mode per row and the plan-time
registry the later rows will read (LAD2). It changes no order: with every row "live" the sent orders equal the old
chain (proof: test_twai_lad1.py over the scene sims and the kf1_replay scenes, LAD1 on vs off).

Rules (switch LAD1_ON, field battles only, st["pa1_field"]; sieges and LAD1 off run the old chain in Commander.tick):
1. `run` walks POST in today's order, gate-major (N4): each row runs its gate over all units on a frozen copy of the
   orders the previous row produced (NR1 relief reads the other units' orders of that input), as the gates do today.
   A row runs only while its gate's own switch is on (as the old chain); `ARB.mark(tac, row, orders)` after each row
   that ran (ARB0b churn per gate unchanged).
2. Row modes in LAD1_ROWS: "live" (the gate decides, as today), "log" (the gate runs on the copy, so its observe
   parts keep their state for later ticks: NR1 track, MK1 hold memory, TP1 latch, WS1b brace latch, RP1 records,
   ALN1 latches; its change is logged "LAD1: <row> log ..." and the orders pass on unchanged; the gate's ex.status,
   tac.notes and ex.last writes are restored, so an RP1 repeat is not sent), "off" (not run, no mark).
   Known couplings in "log" (ARB8 questions, Nachtrag_LAD1): ALN1 still fills its nr_free set (NR1, MK1, RP1 exempt
   that unit), NR1 still marks ARB7a as done (MK1 stays folded).
3. An error in a row: one "LAD1 error" line per row and battle, that row's input goes on (the old chain had no guard
   around NR.gate; this is the only deliberate difference, it never shows without an exception).
4. Plan-time R registry tac._rx = {uid: {src: (row, until, since)}}: PK4, FA1, MS1, SV1, SW1, ESC1 and CX1 call
   `note(tac, uid, src, row, until)` where their decision is committed. LAD1 only records it (silent; `run` logs a
   "LAD1: plan rows" summary at most every LAD1_SUM_S s); LAD2 (twai_ladrules.rx, post) reads it. An entry is
   active while the tick is at most until; modules that decide every tick note until = now (refreshed each tick),
   CX1 notes its episode end (t0 + CX1_MAX_S, ended early by a note in the past). Executor stage (EXEC): ZR1
   (twai_z15row) notes the executor's own Z15b decision the same way after ex.step.
Logs "LAD1:". State tac._lad1, tac._rx. Never raises. No import of twai_tactics at module level.
"""
import sys

LAD1_ON = True
# row mode per post row: "live" (decides, today), "log" (runs and logs, orders unchanged), "off" (not run)
LAD1_ROWS = {"ALN1": "live", "WS1b": "live", "NR1": "live", "MK1": "live", "TP1": "live", "RP1": "live"}
MODES = ("live", "log", "off")
# post stage in today's order: row, gate module, gate function, module and name of the gate's own switch
POST = (
    ("ALN1", "twai_alone", "apply", "twai_alone", "ALN1_ON"),             # rules 1 to 3 (F row); rule 4 path inside
    ("WS1b", "twai_brace", "freeze", "twai_brace", "WS1B_ON"),
    ("NR1", "twai_noretreat", "gate", "twai_tactics", "NORETREAT_ON"),    # ARB7a may_leave inside (field)
    ("MK1", "twai_meleekeep", "gate", "twai_meleekeep", "MK1_ON"),        # folded into NR1 while ARB7a ran
    ("TP1", "twai_turnchaser", "apply", "twai_turnchaser", "TP1_ON"),
    ("RP1", "twai_meleerepeat", "apply", "twai_meleerepeat", "RP1_ON"),
)
# plan stage: the R decisions each source notes in tac._rx (LAD2 reads them; LAD1 only records)
PLAN = {"PK4": ("pull",), "FA1": ("face",), "MS1": ("escort", "wait", "cover"), "SV1": ("evade",),
        "SW1": ("wait", "halt", "strike"), "ESC1": ("counter", "face", "safe"), "CX1": ("exit",)}
# executor stage: the R decisions the executor makes itself and notes in tac._rx (ZR1, twai_z15row; ZR2 decides)
EXEC = {"Z15b": ("fight", "stay")}
LAD1_LOG_N = 6   # changes named in one "log" line (the rest counted)
LAD1_SUM_S = 60  # chosen: one "LAD1: plan rows" summary line of tac._rx at most this often


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def on(st):
    """Commander.tick: True when the ladder replaces the old gate chain this tick (switch on, field battle)."""
    return bool(LAD1_ON and st and st.get("pa1_field"))


def _mem(tac, now):
    m = tac.__dict__.get("_lad1")
    if m is None or (now is not None and m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_lad1"] = {"tick": None, "said": {}, "err": set()}
    m["tick"] = now
    return m


def _log(tac, text):
    try:
        tac.log(text)
    except Exception:  # noqa: BLE001
        pass


def _err(tac, m, row, e):
    if row not in m["err"]:
        m["err"].add(row)
        _log(tac, "LAD1 error: %s %s: %s, its input goes on" % (row, type(e).__name__, e))


def mode(row):
    """Mode of a post row from LAD1_ROWS ("live" for an unknown row or value: today's behaviour)."""
    v = LAD1_ROWS.get(row, "live")
    return v if v in MODES else "live"


def changes(a, b):
    """[(uid, old, new)] for every unit whose order differs between the order dicts a and b (None: no order)."""
    a, b = a or {}, b or {}
    return [(u, a.get(u), b.get(u)) for u in sorted(set(a) | set(b)) if a.get(u) != b.get(u)]


def _copy(orders):
    return dict(orders) if isinstance(orders, dict) else orders


# ---------------------------------------------------------------- post stage

def run(tac, ex, st, orders):
    """Commander.tick hook after ex.step (field battles, LAD1_ON): the post rows ALN1 to RP1 over the orders.
    Returns the orders. Never raises."""
    now = (st or {}).get("tick")
    try:
        m = _mem(tac, now)
        prune(tac, now)
        _summary(tac, m, now)
        ARB = _mod("twai_arbiter")
    except Exception as e:  # noqa: BLE001
        _log(tac, "LAD1 error: setup %s: %s" % (type(e).__name__, e))
        return orders
    cur = orders
    for row, gm, fn, sm, sw in POST:
        md = mode(row)
        try:
            if md == "off" or not getattr(_mod(sm), sw, False):
                continue
            gate = getattr(_mod(gm), fn)
        except Exception as e:  # noqa: BLE001
            _err(tac, m, row, e)
            continue
        cur = _live(tac, ex, st, cur, row, gate, m) if md == "live" else _logrow(tac, ex, st, cur, row, gate, m)
        ARB.mark(tac, row, cur)   # ARB0b: which units this row changed (never raises)
    try:
        cur = _mod("twai_ladrules").post(tac, ex, st, cur)   # LAD2: names its rule cases, checks the plan pairs
    except Exception as e:  # noqa: BLE001
        _err(tac, m, "LAD2", e)
    return cur


def _live(tac, ex, st, cur, row, gate, m):
    try:
        out = gate(tac, ex, st, _copy(cur))   # frozen input: the row reads a copy, cur stays as the last row left it
    except Exception as e:  # noqa: BLE001
        _err(tac, m, row, e)
        return cur
    return out


def _side(tac, ex):
    """"log" rows: the gate's display and resend writes (ex.status, tac.notes, ex.last) as (dict, copy) pairs."""
    out = []
    for obj, name in ((ex, "status"), (tac, "notes"), (ex, "last")):
        d = getattr(obj, name, None)
        if isinstance(d, dict):
            out.append((name, d, dict(d)))
    return out


def _logrow(tac, ex, st, cur, row, gate, m):
    saved = _side(tac, ex)
    out = None
    try:
        out = gate(tac, ex, st, _copy(cur))   # observe parts run and keep their state for later ticks
    except Exception as e:  # noqa: BLE001
        _err(tac, m, row, e)
    resend = []
    for name, d, snap in saved:
        if name == "last":
            resend = sorted(u for u in snap if d.get(u) != snap[u])   # RP1: an attack that would go out again
        try:
            d.clear()
            d.update(snap)
        except Exception:  # noqa: BLE001
            pass
    if out is not None:
        _say_log(tac, m, row, changes(cur, out), resend)
    return cur


def _label(o):
    if o is None:
        return "none"
    try:
        return _mod("twai_arbiter").label(o)
    except Exception:  # noqa: BLE001
        return str(o[0]) if o else "none"


def _say_log(tac, m, row, diff, resend):
    """One "LAD1: <row> log" line when the would-be change of the row differs from the last one logged."""
    key = (tuple((u, _label(b)) for u, a, b in diff), tuple(resend))
    if m["said"].get(row) == key:
        return
    m["said"][row] = key
    if not diff and not resend:
        return
    parts = ["%s %s -> %s" % (u, _label(a), _label(b)) for u, a, b in diff]
    parts += ["%s sends its order again" % u for u in resend]
    more = len(parts) - LAD1_LOG_N
    _log(tac, "LAD1: %s log only, would change %s%s (orders unchanged)" % (
        row, ", ".join(parts[:LAD1_LOG_N]), " and %d more" % more if more > 0 else ""))


# ---------------------------------------------------------------- plan-time R registry (tac._rx)

def note(tac, uid, src, row, until):
    """Plan-time R decision of module src (PLAN) for unit uid, active while the tick is at most until. LAD1 only
    records it (LAD2 reads it). until before the tick: the entry ends now. Switch off: nothing. Never raises."""
    if not LAD1_ON or tac is None or uid is None:
        return
    try:
        now = getattr(tac, "tick", None)   # Tactician.step sets it first
        rx = tac.__dict__.get("_rx")
        if rx is None:
            rx = tac.__dict__["_rx"] = {}
        e = rx.setdefault(uid, {})
        old = e.get(src)
        if now is not None and until is not None and until < now:   # the module ended its decision
            e.pop(src, None)
            if not e:
                rx.pop(uid, None)
            return
        live = old is not None and old[0] == row and (now is None or (
            (old[1] is None or old[1] >= now - 1) and (old[2] is None or old[2] <= now)))   # noted last tick: goes on
        e[src] = (row, until, old[2] if live else now)   # silent: the "LAD1: plan rows" line of run() sums them up
    except Exception as ex:  # noqa: BLE001
        try:
            _err(tac, _mem(tac, getattr(tac, "tick", None)), "note", ex)
        except Exception:  # noqa: BLE001
            pass


def _summary(tac, m, now):
    """At most every LAD1_SUM_S s while tac._rx is not empty: "LAD1: plan rows t=..: FA1 face 3, SW1 wait 2"."""
    rx = tac.__dict__.get("_rx")
    if not rx or now is None or now - m.get("sum", -10 ** 9) < LAD1_SUM_S:
        return
    m["sum"] = now
    n = {}
    for e in rx.values():
        for src, ent in e.items():
            if not _gone(ent, now):
                n["%s %s" % (src, ent[0])] = n.get("%s %s" % (src, ent[0]), 0) + 1
    if n:
        _log(tac, "LAD1: plan rows t=%s (recorded, no decision yet): %s" % (
            now, ", ".join("%s %d" % (k, v) for k, v in sorted(n.items()))))


def _gone(ent, now):
    """True when a registry entry (row, until, since) is over at now: until passed, or noted later (an old battle)."""
    if now is None:
        return False
    return (ent[1] is not None and ent[1] < now) or (ent[2] is not None and ent[2] > now)


def prune(tac, now):
    """Drops the tac._rx entries that are over at now (until passed, or from an earlier battle). Never raises."""
    try:
        rx = tac.__dict__.get("_rx")
        if not rx or now is None:
            return
        for uid in list(rx):
            e = rx[uid]
            for src in [s for s, ent in e.items() if _gone(ent, now)]:
                e.pop(src, None)
            if not e:
                rx.pop(uid, None)
    except Exception:  # noqa: BLE001
        pass


def active(tac, uid, now=None):
    """[(src, row, until)] of the plan-time R decisions of uid active at now (LAD2 reads this)."""
    now = getattr(tac, "tick", None) if now is None else now
    e = (tac.__dict__.get("_rx") or {}).get(uid) or {}
    return sorted((s, ent[0], ent[1]) for s, ent in e.items() if not _gone(ent, now))
