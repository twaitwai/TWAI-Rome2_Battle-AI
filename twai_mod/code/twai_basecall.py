"""twai_basecall.py - LV6 (owner 25.11.): a Python base plan for levels normal and hard, Claude improves it.

Why: at levels normal and hard the army waits 10 to 25 s for Claude's start plan and each review, and then runs the
bare default plan if Claude is slow or fails. The local planner of level easy (LV1 twai_localplan.decide, LV2
twai_localreview.review, LV5 twai_sitprofile.profile) computes an answer in Claude's format at once. LV6 applies that
answer at once and hands it to Claude as a base he improves (terrain, unusual situations, the player's intent).

Flow (plain field battles only, LP.plain_field; levels normal and hard; Claude not given up):
  Commander.request -> before(cmdr, st, why) before the briefing is built:
    battle start: LP.situation + LP.decide, applied once per battle with tac.set_plan (a start re-ask after a Claude
      failure sends the stored block again without a second set_plan, which would reset PT1 locks and the phase).
    review: LR.situation + LR.review + LR._forecast (GN1/GN2 drops), set_plan only when it has directives.
    Returns the block text "PYTHON BASE PLAN ..." or "PYTHON BASE REVIEW ..." (JSON answer plus the LV5 profile line)
    that request appends to the briefing, or "" (nothing to add).
  Commander.collect: Claude's answer replaces the base through set_plan as before; a failed or slow Claude leaves the
    base in place. Plans log: base records carry "source": "base", Claude's "source": "claude" (with LV6_ON only).
Level easy (LV1/LV2), sieges, settlements, villages, ambushes and sea battles are unchanged. Never raises: "LV6 error"
in the log, three errors stop LV6 for the battle. Cmdr.plans is never touched (hold_s, the start re-ask and the plan
numbering read it). No import of twai_tactics or twai_general2.
"""
import json
import time

import twai_whiteflag as WD   # WD3: base plan moves never become a white flag

LV6_ON = False               # LV6: off until the owner's level 1 game test (owner decision 25.11.)
LEVELS = ("normal", "hard")
ERR_MAX = 3                  # errors in one battle before LV6 stops

HEAD_START = ("PYTHON BASE PLAN (computed by the engine, improve it where you see better; keep what is right). "
              "It already runs. Your answer replaces it as a whole, so copy what you keep. Look above all at the terrain, "
              "unusual situations and the player's intent; returning it unchanged is fine.")
HEAD_REVIEW = ("PYTHON BASE REVIEW (computed by the engine and already applied; improve it where you see better, keep "
               "what is right). Its directives run now: give only changes; a base directive you leave out keeps running "
               "for its seconds, release_to_engine ends it. keep_plan true with no directive keeps the base as it is.")


def _lp():
    import twai_localplan as LP
    return LP


def _lr():
    import twai_localreview as LR
    return LR


def _state(cmdr):
    return cmdr.__dict__.setdefault("_lv6", {"start": None, "err": 0, "off": None, "n": 0})


def gate(cmdr):
    """(True, "") when LV6 works for this battle, else (False, why)."""
    if not LV6_ON:
        return False, "switch off"
    if getattr(cmdr, "level", None) not in LEVELS:
        return False, "level %s" % getattr(cmdr, "level", None)
    if getattr(cmdr, "no_claude", False):
        return False, "no Claude"
    s = _state(cmdr)
    if s["off"]:
        return False, s["off"]
    return _lp().plain_field(cmdr.tac)


def is_start(why):
    return any(str(w).startswith("Battle start") for w in why or [])


def _profile(sit, kind):
    line, prof = __import__("twai_sitprofile").log_line(sit, kind)   # LV5 (None with LV5_ON off)
    return line, prof


def _block(head, answer, line):
    out = ["", head, json.dumps(answer, ensure_ascii=False)]
    if line and line.startswith("LV5: "):
        out.append("Engine situation " + line[5:])   # "Engine situation profile: power ..."
    return "\n".join(out)


def before(cmdr, st, why):
    """Called by Commander.request before the briefing. Computes and applies the base answer, returns the block for
    the briefing ("" when there is none). Never raises."""
    ok, _why = gate(cmdr)
    if not ok:
        return ""
    s = _state(cmdr)
    tac = cmdr.tac
    try:
        if is_start(why):
            if getattr(cmdr, "plans", 0):
                return ""            # Claude's start plan stands (a later start ask: no base)
            if s["start"] is not None:
                cmdr.log("LV6: base start plan sent again (the start is asked again; it stays applied)")
                return s["start"]
            if not tac.own(st) or not tac.foes(st):
                return ""
            sit = _lp().situation(tac, st)
            plan = _lp().decide(sit)
            answer = json.loads(json.dumps(plan))   # set_plan changes the plan it gets; the log keeps the answer
            warn = WD.local_set_plan(tac, plan, st, "LV6")   # WD3: base plan moves never become a white flag
            cmdr.log("LV6: base start plan applied: %s" % answer.get("intent", ""))
            line, prof = _profile(sit, "start")
            kind = "start"
        else:
            LR = _lr()
            sit = LR.situation(tac, st)
            ans = LR._forecast(cmdr, tac, st, LR.review(sit, why))
            answer = json.loads(json.dumps(ans))
            # an empty answer changes nothing: no set_plan (LR1: a no-op keep_plan review resets PT1 locks)
            warn = WD.local_set_plan(tac, ans, st, "LV6") if ans.get("directives") else []   # WD3
            cmdr.log("LV6: base review (%s): %s" % ("; ".join(str(w) for w in why), answer.get("intent", "")))
            for d in answer.get("directives") or []:
                cmdr.log("LV6:    " + LR._dtext(d))
            line, prof = _profile(sit, "review")
            kind = "review"
        if line:
            cmdr.log(line)
            if prof is not None:
                sit = dict(sit, profile=prof)   # the plans log record keeps the raw values
        for w in warn:
            cmdr.log("LV6:    Note: " + w)
        s["n"] += 1
        _record(cmdr, st, sit, answer, warn, why)
        text = _block(HEAD_START if kind == "start" else HEAD_REVIEW, answer, line)
        if kind == "start":
            s["start"] = text
        return text
    except Exception as ex:  # noqa: BLE001 (the base never stops Claude's ask)
        s["err"] += 1
        cmdr.log("LV6 error: %s: %s (Claude is asked without a base)" % (type(ex).__name__, ex))
        if s["err"] >= ERR_MAX:
            s["off"] = "errors"
            cmdr.log("LV6: %d errors, no more base plans in this battle" % s["err"])
        return ""


def failed(cmdr):
    """Commander.collect after a Claude failure: one log line when a base is in place."""
    s = cmdr.__dict__.get("_lv6")
    if LV6_ON and s and s.get("n"):
        cmdr.log("LV6: Claude failed, the base stays applied")


def _record(cmdr, st, sit, answer, warn, why):
    """One plans log line as Commander.collect writes it, plus source "base" and the situation. The plan number is
    the one Claude's answer to the same ask will get, asked_tick is the ask tick (pairs base and Claude)."""
    path = getattr(cmdr, "plan_log", None)
    if not path:
        return
    rec = {"plan": int(getattr(cmdr, "plans", 0) or 0) + 1, "time": time.strftime("%H:%M:%S"),
           "asked_tick": st.get("tick"), "tick": st.get("tick"), "latency": 0.0, "why": [str(w) for w in why or []],
           "briefing": "", "answer": answer, "warnings": list(warn),
           "tokens": {"cache_read_input_tokens": None, "cache_creation_input_tokens": None, "output_tokens": None},
           "source": "base", "situation": sit}
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass
