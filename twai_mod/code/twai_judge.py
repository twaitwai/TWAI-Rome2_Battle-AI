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
- "shadow" (now): the callers keep their own decision and call shadow(...) with their ratio and their answer; KU1
  logs where it would have decided otherwise ("KU1 shadow: ...", at most once per unit, target and caller per
  KU1_SAY_S) and a summary every KU1_SUM_S ("KU1 shadow summary ..."). No order changes.
- "live" (later, owner decision after reading the shadow numbers): the callers ask go(...) instead of their constants,
  switched one by one (KU_<ID>_ON in the caller).
Hooks in shadow (13.12.): twai_forecast._decide (the forecast go of 29 modules: GN1, H5, GEN3, DD2, PT1 ...),
twai_cavhold.judge (CH1). W2.1 (13.12.): CS1 (cavsweep), CMD4 (cmdcav), CMD4F (cmdbait), F3 (gangup), SL (sally), ALN1
(alone, the advance clamp), SEEK1 (seek), SPG1 (spearsongen): each has a small _ku1() next to its own decision; the end
of the battle logs "KU1 shadow total" (end_summary, called in Commander.close). The ratio of the caller is used (V1:
thresholds); one measure per level (plan 10.11) comes with live. Never raises. Log prefix "KU1". State tac._ku1."""
import math

KU1_MODE = "shadow"          # owner 13.12.: "off" | "shadow" | "live"
T_GOAL = {"pursue": 0.8, "break the stand-off": 1.0, "attack": 1.2, "hold": 1.5, "win time": 1.8,
          "save the army": math.inf}   # owner 13.12.: attack 1.2
KIND_OFF = {"line": 0.0, "rider_foot_bound": -0.3, "rider_foot": 0.1, "rider_rider": 0.1, "lone": 0.3,
            "general": 0.2, "elephant": 0.0, "missile_hunt": -0.2}
KINDS = tuple(KIND_OFF)
K_RISK = 0.5                 # risk 1.0 raises T by this
KU1_HYST = 0.15              # a running go is kept down to T - this
KU1_SAY_S = 30               # one shadow line per unit, target and caller per this many seconds
KU1_SUM_S = 60               # a summary line every this many seconds (only when there was a shadow call)


def _mem(tac, now):
    m = tac.__dict__.get("_ku1")
    if m is None or now < m.get("t", -1):
        m = tac._ku1 = {"t": now, "keep": {}, "said": {}, "n": {}, "sum": now, "err": False}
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


def go(tac, uid, tid, kind, ratio, now, risk=0.0, who="", keep_key=None):
    """(go, T, goal) for unit uid against target tid with the caller's ratio; hysteresis per (uid, tid, who)."""
    m = _mem(tac, now)
    gl = goal(tac)
    t = threshold(tac, kind, risk, gl)
    k = keep_key or (uid, tid, who)
    was = m["keep"].get(k)
    ok = ratio is not None and (ratio >= t or (was is True and ratio >= t - KU1_HYST))
    m["keep"][k] = ok
    return ok, t, gl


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


def shadow(tac, st, who, u, x, kind, ratio, gate_go, gate_t=None, risk=0.0, extra=None):
    """Shadow mode: count and log where KU1 would decide otherwise. extra(ok) -> bool: the caller's other
    conditions (escape, urgent) applied to KU1's ratio test. Never raises, never changes anything."""
    if KU1_MODE != "shadow" or u is None or x is None:
        return
    try:
        now = st.get("tick") or 0
        m = _mem(tac, now)
        ok, t, gl = go(tac, u["id"], x["id"], kind, ratio, now, risk, who, ("shadow", u["id"], x["id"], who))
        if extra is not None:
            ok = bool(extra(ok))
        n = m["n"].setdefault(who, [0, 0, 0, 0])   # calls, same, KU1 would go (gate no), KU1 would hold (gate go)
        n[0] += 1
        if ok == bool(gate_go):
            n[1] += 1
        else:
            n[2 if ok else 3] += 1
            key = (u["id"], x["id"], who)
            if now - m["said"].get(key, -10 ** 9) >= KU1_SAY_S:
                m["said"][key] = now
                tac.log("KU1 shadow: %s %s -> %s kind %s ratio %.2f: caller %s%s, KU1 %s (T %.2f, goal %s%s)" % (
                    who, u["id"], x["id"], kind, ratio if ratio is not None else -1.0, "go" if gate_go else "no",
                    " (T %.2f)" % gate_t if gate_t is not None else "", "go" if ok else "no", t, gl,
                    ", risk %.1f" % risk if risk else ""))
        if now - m["sum"] >= KU1_SUM_S:
            m["sum"] = now
            tac.log("KU1 shadow summary t=%d: %s" % (now, "; ".join(
                "%s %d calls, %d same, KU1 would attack %d, would hold %d" % (w, v[0], v[1], v[2], v[3])
                for w, v in sorted(m["n"].items()))))
    except Exception as e:  # noqa: BLE001
        m = tac.__dict__.get("_ku1") or {}
        if not m.get("err") or __import__("twai_diag").strict():   # W0: once per battle, strict always raises
            m["err"] = True
            __import__("twai_diag").swallow(getattr(tac, "log", None), "KU1", e)


def summary(tac):
    """The counters {caller: [calls, same, ku1_go, ku1_hold]} (for tools and tests)."""
    return dict((tac.__dict__.get("_ku1") or {}).get("n") or {})


def end_summary(tac):
    """End of battle (twai_general2.Commander.close): one line "KU1 shadow total: CALLER calls/disagree ..." with the
    totals of the whole battle per caller (the per-60-s line has the same counters). Nothing when no shadow call ran.
    Returns the line. Never raises."""
    try:
        n = summary(tac)
        if not n:
            return None
        line = "KU1 shadow total: " + "; ".join(
            "%s %d calls/%d disagree (KU1 would attack %d, would hold %d)" % (w, v[0], v[2] + v[3], v[2], v[3])
            for w, v in sorted(n.items()))
        tac.log(line)
        return line
    except Exception as e:  # noqa: BLE001
        return __import__("twai_diag").swallow(getattr(tac, "log", None), "KU1", e)
