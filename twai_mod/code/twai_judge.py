"""twai_judge.py - KU1: one engagement judgment ("Kampfurteil") for every "attack or not" question (13.12.2026).

Why (plan TWAI_Schiedsrichter_Umbau.md, 6a V1/V2/V10): 31 modules carry their own go thresholds (1.2 to 2.5), none
reads the commander's goal; the same situation is judged with six strength measures. The players' reports ("the AI
plays far too safe", "cavalry only strikes with a clear edge") follow from that stack.

KU1 gives one threshold for a go:
    T = T_GOAL[goal] + KIND_OFF[kind] + K_RISK * risk
goal = the CMD2 army goal (tac.board["goal"]["army"]); without a board: "attack" for posture attack, else "hold".
kind = what is asked (KINDS). A go needs ratio >= T, a running go is kept while ratio >= T - KU1_HYST (per unit and
target). "save the army": never a go (urgent self defence stays the caller's).

Mode KU1_MODE:
- "off": nothing.
- "shadow": the callers keep their own decision and call shadow(...) with their ratio and their answer; KU1
  logs where it would have decided otherwise ("KU1 shadow: ...", at most once per unit, target and caller per
  KU1_SAY_S) and a summary every KU1_SUM_S ("KU1 shadow summary ..."). No order changes.
- "live" (now, owner 15.12.: "engagement judgments shall always be live, or at least every 5 seconds"): every caller
  with a hook asks decide(...) (one go(...) call) instead of its own constants, each behind its own KU_<ID>_ON switch
  in the caller (default ON; off: the caller's old constants, counted as in shadow). The caller's own safety vetoes
  (escape, spears, hopeless, "save the army") stay in front. A judgment is re-made at least every KU1_REJUDGE_S: the
  callers' own latches are capped to it (latch_s; exempt, owner 15.12.: CH1b army state hold 20 s, CS1 state lock 15 s), a running go is kept down to T - KU1_HYST and forgotten when it
  was not judged for KU1_KEEP_S. Log "KU1: <caller> <uid> -> <tid> go|no ratio r (T t, goal g)" at most once per unit,
  target and caller per KU1_SAY_S, and "KU1 live summary" every KU1_SUM_S; the counters keep the old answer of the
  caller beside the live one (same / KU1 attacks where the caller said no / KU1 holds where the caller said go).
Hooks in shadow (13.12.): twai_forecast._decide (the forecast go of 29 modules: GN1, H5, GEN3, DD2, PT1 ...),
twai_cavhold.judge (CH1). W2.1 (13.12.): CS1 (cavsweep), CMD4 (cmdcav), CMD4F (cmdbait), F3 (gangup), SL (sally), ALN1
(alone, the advance clamp), SEEK1 (seek), SPG1 (spearsongen): each has a small _ku1() next to its own decision; the end
of the battle logs "KU1 shadow total" (end_summary, called in Commander.close). The ratio of the caller is used (V1:
thresholds); one measure per level (plan 10.11) comes with live. Never raises. Log prefix "KU1". State tac._ku1."""
import math

KU1_MODE = "live"            # "off" | "shadow" | "live". Owner 15.12.: live (was "shadow" since 13.12.)
T_GOAL = {"pursue": 0.8, "break the stand-off": 1.0, "attack": 1.2, "hold": 1.5, "win time": 1.8,
          "save the army": math.inf}   # owner 13.12.: attack 1.2
KIND_OFF = {"line": 0.0, "rider_foot_bound": -0.3, "rider_foot": 0.1, "rider_rider": 0.1, "lone": 0.3,
            "general": 0.2, "elephant": 0.0, "missile_hunt": -0.2}
KINDS = tuple(KIND_OFF)
K_RISK = 0.5                 # risk 1.0 raises T by this
KU1_HYST = 0.15              # a running go is kept down to T - this
KU1_SAY_S = 30               # one shadow line per unit, target and caller per this many seconds
KU1_SUM_S = 60               # a summary line every this many seconds (only when there was a shadow or live call)
KU1_REJUDGE_S = 5            # owner 15.12.: every judgment is re-made at least this often (like the street path check)
KU1_KEEP_S = 10              # a running go that was not judged for this long is forgotten (no stale hysteresis)


def _mem(tac, now):
    m = tac.__dict__.get("_ku1")
    if m is None or now < m.get("t", -1):
        m = tac._ku1 = {"t": now, "keep": {}, "jt": {}, "said": {}, "n": {}, "sum": now, "err": False}
    m["t"] = now
    return m


def goal(tac):
    """The CMD2 army goal, else attack/hold by the posture."""
    try:
        g = ((getattr(tac, "board", None) or {}).get("goal") or {}).get("army")
        if g in T_GOAL:
            return g
        return "attack" if tac.posture() == "attack" else "hold"
    except Exception as e:  # noqa: BLE001
        return __import__("twai_diag").swallow(getattr(tac, "log", None), "KU1", e, "hold")   # W0: logged, strict re-raises


def threshold(tac, kind, risk=0.0, gl=None):
    """T for kind (KINDS) and risk 0..1 under the goal gl (default: goal(tac))."""
    gl = gl or goal(tac)
    return T_GOAL.get(gl, T_GOAL["hold"]) + KIND_OFF.get(kind, 0.0) + K_RISK * max(0.0, min(1.0, float(risk or 0.0)))


def go(tac, uid, tid, kind, ratio, now, risk=0.0, who="", keep_key=None, forget=False):
    """(go, T, goal) for unit uid against target tid with the caller's ratio; hysteresis per (uid, tid, who). forget (live
    decide() only): a running go that was not judged for KU1_KEEP_S is forgotten (the shadow and other callers: as before)."""
    m = _mem(tac, now)
    gl = goal(tac)
    t = threshold(tac, kind, risk, gl)
    k = keep_key or (uid, tid, who)
    was = m["keep"].get(k)
    if forget and was is True and now - m["jt"].get(k, now) > KU1_KEEP_S:
        was = None   # a go that was not judged for KU1_KEEP_S is not running any more
    ok = ratio is not None and (ratio >= t or (was is True and ratio >= t - KU1_HYST))
    m["keep"][k] = ok
    m["jt"][k] = now
    return ok, t, gl


def is_live(on=True):
    """True when KU1 decides (mode live) and the caller's own switch (KU_<ID>_ON) is on."""
    return KU1_MODE == "live" and bool(on)


def latch_s(s, on=True):
    """A caller's own latch (minimum hold, state time) in seconds: capped to KU1_REJUDGE_S while KU1 is live for it,
    so the judgment is re-made at least that often (owner 15.12.)."""
    return min(s, KU1_REJUDGE_S) if is_live(on) else s


def kind_of(tac, st, u, x, alone=False, own=()):
    """The kind of a unit-against-target question (general, lone, rider_rider, missile_hunt, rider_foot_bound,
    rider_foot, elephant, line)."""
    try:
        T = __import__("twai_tactics")
        if tac.is_general(u):
            return "general"
        if alone:
            return "lone"
        ru, rx = tac.eff_role(u), tac.eff_role(x)
        if ru == "elephant":
            return "elephant"
        if not T.is_cav(ru):
            return "line"
        if T.is_cav(rx):
            return "rider_rider"
        if T.is_missile(rx):
            return "missile_hunt"
        if own and tac.contacts(x, [o for o in own if o["id"] != u["id"]]):
            return "rider_foot_bound"
        return "rider_foot"
    except Exception as e:  # noqa: BLE001
        return __import__("twai_diag").swallow(getattr(tac, "log", None), "KU1", e, "line")   # W0


def _count(tac, st, who, u, x, kind, ratio, old_go, old_t, ok, t, gl, risk, live):
    """The counters, the log line and the summary of one judgment: ok = the KU1 answer, old_go = the caller's own.
    Shadow: a line only where they differ ("KU1 shadow: ..."). Live: a line per unit, target and caller every
    KU1_SAY_S ("KU1: ...")."""
    now = st.get("tick") or 0
    m = _mem(tac, now)
    n = m["n"].setdefault(who, [0, 0, 0, 0])   # calls, same, KU1 would go (caller no), KU1 would hold (caller go)
    n[0] += 1
    same = ok == bool(old_go)
    if same:
        n[1] += 1
    else:
        n[2 if ok else 3] += 1
    key = (u["id"], x["id"], who)
    if (live or not same) and now - m["said"].get(key, -10 ** 9) >= KU1_SAY_S:
        m["said"][key] = now
        if live:
            tac.log("KU1: %s %s -> %s %s ratio %.2f (T %.2f, goal %s, kind %s%s)%s" % (
                who, u["id"], x["id"], "go" if ok else "no", ratio if ratio is not None else -1.0, t, gl, kind,
                ", risk %.1f" % risk if risk else "",
                "" if same else ": caller said %s%s" % ("go" if old_go else "no",
                                                        " (T %.2f)" % old_t if old_t is not None else "")))
        else:
            tac.log("KU1 shadow: %s %s -> %s kind %s ratio %.2f: caller %s%s, KU1 %s (T %.2f, goal %s%s)" % (
                who, u["id"], x["id"], kind, ratio if ratio is not None else -1.0, "go" if old_go else "no",
                " (T %.2f)" % old_t if old_t is not None else "", "go" if ok else "no", t, gl,
                ", risk %.1f" % risk if risk else ""))
    if now - m["sum"] >= KU1_SUM_S:
        m["sum"] = now
        live = KU1_MODE == "live"
        tac.log("KU1 %s summary t=%d: %s" % ("live" if live else "shadow", now, "; ".join(
            ("%s %d calls, %d same, KU1 attacks %d (caller no), holds %d (caller go)" if live else
             "%s %d calls, %d same, KU1 would attack %d, would hold %d") % (w, v[0], v[1], v[2], v[3])
            for w, v in sorted(m["n"].items()))))


def _fail(tac, e):
    m = tac.__dict__.get("_ku1") or {}
    if not m.get("err") or __import__("twai_diag").strict():   # W0: once per battle, strict always raises
        m["err"] = True
        __import__("twai_diag").swallow(getattr(tac, "log", None), "KU1", e)


def shadow(tac, st, who, u, x, kind, ratio, gate_go, gate_t=None, risk=0.0, extra=None):
    """Shadow mode: count and log where KU1 would decide otherwise. extra(ok) -> bool: the caller's other
    conditions (escape, urgent) applied to KU1's ratio test. Never raises, never changes anything."""
    if KU1_MODE != "shadow" or u is None or x is None:
        return
    _shadow(tac, st, who, u, x, kind, ratio, gate_go, gate_t, risk, extra)


def _shadow(tac, st, who, u, x, kind, ratio, gate_go, gate_t=None, risk=0.0, extra=None):
    try:
        now = st.get("tick") or 0
        ok, t, gl = go(tac, u["id"], x["id"], kind, ratio, now, risk, who, ("shadow", u["id"], x["id"], who))
        if extra is not None:
            ok = bool(extra(ok))
        _count(tac, st, who, u, x, kind, ratio, gate_go, gate_t, ok, t, gl, risk, False)
    except Exception as e:  # noqa: BLE001
        _fail(tac, e)


def decide(tac, st, who, u, x, kind, ratio, old_go, old_t=None, risk=0.0, extra=None, on=True, key=None):
    """The answer the caller uses (bool). Live and on (the caller's KU_<ID>_ON): KU1's own judgment (go(): ratio >= T,
    a running go kept down to T - KU1_HYST), then extra(ok) for the caller's other conditions (escape, urgent). Shadow, or
    live with the caller's switch off: the caller's old answer old_go (shadow: counted and logged as before). Off: old_go.
    key: the keep key of a caller that judges a group by a changing pair (default per unit, target and caller).
    Never raises (an error: the caller's old answer)."""
    old_go = bool(old_go)
    if KU1_MODE == "off" or u is None or x is None:
        return old_go
    if KU1_MODE == "shadow" or not on:
        _shadow(tac, st, who, u, x, kind, ratio, old_go, old_t, risk, extra)
        return old_go
    if KU1_MODE != "live":
        return old_go
    try:
        now = st.get("tick") or 0
        ok, t, gl = go(tac, u["id"], x["id"], kind, ratio, now, risk, who, key or ("live", u["id"], x["id"], who), True)
        if extra is not None:
            ok = bool(extra(ok))
        _count(tac, st, who, u, x, kind, ratio, old_go, old_t, ok, t, gl, risk, True)
        return ok
    except Exception as e:  # noqa: BLE001
        _fail(tac, e)
        return old_go


def record(tac, st, who, u, x, kind, ratio, used_go, old_go, old_t=None, risk=0.0, extra=None, on=True):
    """For a caller that keeps its own state machine (CH1, CS1, CMD4): count and log the answer it used (used_go,
    reached with KU1's bars through bar()) beside its old answer old_go. Shadow or switch off: shadow(...) as before
    (the caller's old answer is used). Never raises."""
    if KU1_MODE == "off" or u is None or x is None:
        return
    if KU1_MODE == "shadow" or not on:
        return _shadow(tac, st, who, u, x, kind, ratio, old_go, old_t, risk, extra)
    try:
        now = st.get("tick") or 0
        _mem(tac, now)
        _count(tac, st, who, u, x, kind, ratio, old_go, old_t, bool(used_go), threshold(tac, kind, risk), goal(tac),
               risk, True)
    except Exception as e:  # noqa: BLE001
        _fail(tac, e)


def bar(tac, kind, keep=False, risk=0.0, old=None, on=True):
    """The ratio bar of kind under the goal: T (keep: T - KU1_HYST, for a running go) while KU1 is live for the caller,
    else old (the caller's own constant)."""
    if not is_live(on):
        return old
    return threshold(tac, kind, risk) - (KU1_HYST if keep else 0.0)


def summary(tac):
    """The counters {caller: [calls, same, ku1_go, ku1_hold]} (for tools and tests)."""
    return dict((tac.__dict__.get("_ku1") or {}).get("n") or {})


def end_summary(tac):
    """End of battle (twai_general2.Commander.close): one line "KU1 live total: CALLER calls/disagree ..." ("KU1 shadow
    total" in shadow) with the totals of the whole battle per caller (the per-60-s line has the same counters). Nothing
    when no call ran. Returns the line. Never raises."""
    try:
        n = summary(tac)
        if not n:
            return None
        live = KU1_MODE == "live"
        line = "KU1 %s total: " % ("live" if live else "shadow") + "; ".join(
            ("%s %d calls/%d disagree (KU1 attacks %d, holds %d against the caller)" if live else
             "%s %d calls/%d disagree (KU1 would attack %d, would hold %d)") % (w, v[0], v[2] + v[3], v[2], v[3])
            for w, v in sorted(n.items()))
        tac.log(line)
        return line
    except Exception as e:  # noqa: BLE001
        return __import__("twai_diag").swallow(getattr(tac, "log", None), "KU1", e)
