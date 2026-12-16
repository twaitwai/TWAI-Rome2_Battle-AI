"""twai_localevent.py - LR1 fix 15.12.: level easy answers the events that ask Claude at levels normal and hard, in every
battle kind (owner 15.12.: "Re-plan in ALL battles on big events. Since Claude is asked anyway, at level 1 ask the local
planner instead. Only Claude's plan, when he gives one, may ALWAYS overwrite").

What existed: Tactician.want_claude lists the events (OBJ_REASONS: reinforcements of his, two first line units lost, own
general lost, battle state, own reinforcements (LATE1), map and siege events; plus the timed review). At level easy the
Commander never asks. Plain field battles are answered by twai_localreview (LR1, LV2). Every other battle kind (village,
fort, ambush, river, sally, siege, sea port) took the LP1 special path once and then nobody read the events.

step(cmdr, st)   called by twai_localplan.step after the local start plan (level easy, not a plain field battle).
    Takes the events of tac.ask_reasons as want_claude would (tac.last_ask stays untouched; a timed review is no event). Never raises.
    village, attacker:  twai_vilfill.replan drops the mass plan, the next tick deals the gaps anew from where the units
                        stand. After the go only a big event does it (own reinforcements of BIG_UNITS or a new army, his
                        BIG_UNITS new units within BIG_WINDOW_S = a relief army, own general lost). Latched per event,
                        at most one re-plan per REPLAN_GAP_S (events inside the gap wait and go together). The plan text
                        (tac.plan intent) and the plans log record follow a re-plan and a VIL4d mode change.
    village defence, fort, ambush, river, siege attack, siege defence (LR1 fix 15.12. b): the kind's own planner again
                        through twai_lrkinds (holder plan dealt anew, plan maker again, assault sector before the assault,
                        idle reserve dealt anew), the same latch, gap and "after the commit only a big event" rules.
                        Every re-plan writes a plans log record (source local). twai_lrkinds.LR1_KINDS_ON off: one log
                        line per kind and event prefix ("has no local re-plan yet"), as before.
    settlement, sally:  no plan object: one log line per kind and event prefix.
    sea: Commander.tick returns to twai_naval2 before this module (no tactician events exist there).
claude_plan(cmdr, st, plan)   twai_general2.Commander.collect hook (levels normal and hard): a new Claude plan (keep_plan
    false) in a village defence, fort, siege attack or siege defence makes the cached deal of the units again
    (twai_lrkinds.claude, once per plan number, the same gap clock); in a village attack it drops the mass plan (after the go too, key per plan number, one per REPLAN_GAP_S), so the gaps
    are dealt anew around the units Claude's directives took. A review (plan stays) does nothing. Claude's directives and
    plan tasks are claimed before the VIL1 groups (Tactician.step: directive_groups, PT.groups, then VIL.groups), so they
    always win; VIL1 reads neither posture, roles nor intent (open question to the owner).
State: cmdr.__dict__["_lr1e"]. Log prefix "LR1 fix:". Switch LR1_EVENT_ON."""
import re
import sys
import time

LR1_EVENT_ON = True
REPLAN_GAP_S = 30.0     # chosen: longer than the arrival window of the go (VIL4D_GO_WINDOW_S 25 s) and the ask gap of
#                         the tactician (8 s), half the stage wait (VIL1_STAGE_WAIT_S 60 s): groups never re-deal twice
#                         while they are still walking to their stage points
BIG_UNITS = 4           # chosen: one unit for each side of a big mass (VIL4D_BIG_GAPS_MAX 4); fewer arrivals after the go
#                         are joined to a gap by VIL4d late_gap without a new plan
BIG_WINDOW_S = 60.0     # chosen: his units that appear within this time count as one relief army
PEND_MAX = 8            # events waiting for the end of the gap (older ones go first)

_ID = re.compile(r"[AE]\d+\.\d+")
_N_UNITS = re.compile(r"\((\d+) units?")
IGNORED = ("Battle start", "Review of the objectives")   # the start is answered by LP1, a timed review is no event


def _V():
    return sys.modules.get("twai_village") or __import__("twai_village")


def _LP():
    return sys.modules.get("twai_localplan") or __import__("twai_localplan")


def _st(cmdr):
    g = cmdr.__dict__.get("_lr1e")
    if g is None:
        g = cmdr.__dict__["_lr1e"] = {"said": set(), "pend": [], "last": None, "mode": None, "ask_t": None,
                                      "foe": [], "own": [], "done": set(), "cl": set()}
    return g


def kind_of(tac):
    """The battle kind word of a battle that is no plain field battle: village, siege, settlement, fort, ambush, river,
    sally or the battle kind with its type."""
    b = getattr(tac, "battle", None) or {}
    try:
        if _V().village(tac):
            return "village"
    except Exception:  # noqa
        pass
    bt = str(b.get("battle_type") or "")
    if b.get("fort"):
        return "fort"
    if "ambush" in bt:
        return "ambush"
    if "river" in bt:
        return "river"
    if b.get("sally") or "sally" in bt:
        return "sally"
    try:
        if tac.siege_att() or tac.siege_def() or getattr(tac, "city", None) is not None:
            return "siege"
    except Exception:  # noqa
        pass
    k = str(b.get("kind") or "unknown")
    return "%s (%s)" % (k, bt) if bt else k


def _prefix(r):
    return r.split(":", 1)[0][:40]


def classify(r, now, s):
    """(kind word, big, key) of one want_claude reason for a village attack, or None for a reason that is no event."""
    if r.startswith(IGNORED):
        return None
    if r.startswith("Enemy reinforcements"):
        s["foe"] = [x for x in s["foe"] if now - x[0] <= BIG_WINDOW_S] + [(now, i) for i in _ID.findall(r)]
        return "his reinforcements", len({i for _t, i in s["foe"]}) >= BIG_UNITS, r
    if r.startswith("Own reinforcements"):
        m = _N_UNITS.search(r)
        s["own"] = [x for x in s["own"] if now - x[0] <= BIG_WINDOW_S] + [(now, int(m.group(1)) if m else 1)]
        return "own reinforcements", sum(n for _t, n in s["own"]) >= BIG_UNITS or "new army" in r, r
    if r.startswith(("own general", "General A")):
        return "own general lost", True, r
    if r.startswith("two units of the first line"):
        return "first line lost", False, r
    if r.startswith(("Battle state", "Battle hopeless")):
        return "battle state", False, r
    return "other", False, r


def _say(cmdr, s, key, text):
    if key in s["said"]:
        return
    s["said"].add(key)
    cmdr.log("LR1 fix: " + text)


def _take(tac, s, now):
    """The events of tac.ask_reasons as want_claude would hand them to Claude (OBJ_REASONS only, at most one batch per
    ASK_GAP_S, the reasons wait in the tactician until then) and clear the list. tac.last_ask stays as it is (None at
    level easy outside a plain field battle): twai_terrrecheck and others read it, and nobody was asked."""
    T = sys.modules.get("twai_tactics") or __import__("twai_tactics")
    if not tac.ask_reasons or (s["ask_t"] is not None and now - s["ask_t"] < T.ASK_GAP_S):
        return []
    got, tac.ask_reasons, s["ask_t"] = list(tac.ask_reasons), [], now
    return [r for r in got if not r.startswith(IGNORED) and (not T.CLAUDE_OBJECTIVES or r.startswith(T.OBJ_REASONS))]


def step(cmdr, st):
    """Hook of twai_localplan.step (see the module text). True when a local re-plan was made."""
    if not LR1_EVENT_ON or getattr(cmdr, "level", None) != "easy":
        return False
    s = _st(cmdr)
    try:
        return _step(cmdr, st, s)
    except Exception as ex:  # noqa
        _say(cmdr, s, "err", "error: %s: %s (no local re-plan)" % (type(ex).__name__, ex))
        return False


def _step(cmdr, st, s):
    tac = cmdr.tac
    if _LP().plain_field(tac)[0]:   # plain field battle: twai_localreview (LR1) answers the events
        return False
    now = st.get("tick") or 0
    kind = kind_of(tac)
    if kind == "village" and (tac.battle or {}).get("ai") == "attacker":
        _watch_mode(cmdr, st, s)
    reasons = _take(tac, s, now)
    attacker = (tac.battle or {}).get("ai") == "attacker"
    word = None if (kind == "village" and attacker) else _LK().word_of(tac, kind)
    if word and _LK().LR1_KINDS_ON:   # LR1 fix 15.12. b: the kind's own planner again (twai_lrkinds)
        return _village(cmdr, st, s, reasons, now, word, lambda *a: _kind_replan(*a, word=word))
    if kind != "village":
        for r in reasons:
            extra = "; LATE1s places late units in a siege" if kind.startswith("siege") and r.startswith("Own reinf") else ""
            _say(cmdr, s, kind + _prefix(r), "%s has no local re-plan yet: %s%s" % (kind, r[:160], extra))
        return False
    if not attacker:
        for r in reasons:
            _say(cmdr, s, "def" + _prefix(r), "village defence has no local re-plan yet (the holder plan is fixed "
                 "once): %s" % r[:160])
        return False
    return _village(cmdr, st, s, reasons, now)


def _village(cmdr, st, s, reasons, now, label="village", fn=None):
    """The events of one tick: classify, latch, gap. fn(cmdr, st, s, ev, now) makes the re-plan (default: village attack)."""
    tac = cmdr.tac
    ev = list(s["pend"])
    for r in reasons:
        c = classify(r, now, s)
        if c is None:
            continue
        if c[0] == "other":
            _say(cmdr, s, "oth" + _prefix(r), "%s has no local re-plan for this event: %s" % (label, r[:160]))
            continue
        if c[2] not in s["done"] and all(c[2] != e[2] for e in ev):
            ev.append(c)
    s["pend"] = []
    if not ev:
        return False
    if s["last"] is not None and now - s["last"] < REPLAN_GAP_S:
        s["pend"] = ev[-PEND_MAX:]   # one re-plan per gap: the events wait and go together
        return False
    return (fn or _replan)(cmdr, st, s, ev, now)


def _kind_replan(cmdr, st, s, ev, now, word):
    """One local re-plan of a battle kind other than the village attack (twai_lrkinds.replan): latched per event (the
    events are done after the call, also when nothing was made), the clock REPLAN_GAP_S starts when a plan was made."""
    big = [e for e in ev if e[1]]
    why = "; ".join(e[2][:120] for e in ev[:3])
    for e in ev:
        s["done"].add(e[2])
    r = _LK().replan(cmdr.tac, st, word, bool(big), why)
    if not r["ok"]:
        cmdr.log("LR1 fix: %s plan stays (%s): %s" % (word, r["tail"], why))
        return False
    s["last"] = now
    cmdr.log("LR1 fix: %s re-plan (%s event, %s): %s" % (word, "big" if big else "small", r["how"], why))
    plan = r.get("plan")
    if plan is None and word == "village defence":
        try:
            plan = _V().local_plan(cmdr.tac, st)   # the defence text of VIL1 (needs the village map)
        except Exception:  # noqa
            plan = None
    plan = plan or {"intent": "Local plan (%s, LR1 fix): made again: %s" % (word, r["how"]), "keep_plan": True}
    _text(cmdr, st, s, [e[2] for e in ev][:3] or [why], kind=word, plan=plan)
    return True


def _replan(cmdr, st, s, ev, now):
    tac = cmdr.tac
    vs = _V().state(tac)
    big = [e for e in ev if e[1]]
    head = big[0] if big else ev[0]
    why = "; ".join(e[2][:120] for e in ev[:3])
    for e in ev:
        s["done"].add(e[2])
    ok = _vf().replan(tac, vs, why, key="lr1e:" + head[2], after_go=bool(big))
    if not ok:
        if vs.get("aplan") is None:
            tail = "no mass plan yet, it is made from the units as they stand"
        elif vs.get("go"):
            tail = "the groups march since the go, no big event"
        else:
            tail = "already made for this event"
        cmdr.log("LR1 fix: village mass plan stays (%s): %s" % (tail, why))
        return False
    s["last"] = now
    cmdr.log("LR1 fix: village re-plan (%s event): %s" % ("big" if big else "small", why))
    _text(cmdr, st, s, [e[2] for e in ev][:3] or [why])
    return True


def _LK():
    return sys.modules.get("twai_lrkinds") or __import__("twai_lrkinds")


def _vf():
    return sys.modules.get("twai_vilfill") or __import__("twai_vilfill")


def _text(cmdr, st, s, why, kind="village", plan=None):
    """The plan text of the local plan again (tac.plan intent only, no set_plan: anchor and directives stay) and one plans
    log record, so the overlay shows the plan that leads now. plan: the text of the kind's re-plan (twai_lrkinds); none:
    the village plan maker."""
    tac = cmdr.tac
    plan = plan or _V().local_plan(tac, st)
    if not plan:
        return
    if isinstance(tac.plan, dict) and plan.get("intent"):
        tac.plan["intent"] = plan["intent"]
    lp = cmdr.__dict__.setdefault("_lp1", {"done": True, "t0": None, "n": 0})
    lp["n"] = lp.get("n", 0) + 1
    path = getattr(cmdr, "plan_log", None)
    if not path:
        return
    from twai_unitq import append_json_line
    rec = {"plan": lp["n"], "time": time.strftime("%H:%M:%S"), "asked_tick": st.get("tick"), "tick": st.get("tick"),
           "latency": 0.0, "why": [str(w)[:200] for w in why], "briefing": "", "answer": plan, "warnings": [],
           "tokens": {"cache_read_input_tokens": None, "cache_creation_input_tokens": None, "output_tokens": None},
           "source": "local", "situation": {"kind": kind, "ai": (tac.battle or {}).get("ai")}}
    append_json_line(path, rec)


def _watch_mode(cmdr, st, s):
    """VIL4d changes the attack mode before the go (twai_village.attack_mode): the plan text follows."""
    mode = _V().state(cmdr.tac).get("amode")
    old, s["mode"] = s["mode"], mode
    if old is not None and mode is not None and mode != old:
        cmdr.log("LR1 fix: village attack mode %s now (was %s): the plan text is made again" % (mode, old))
        _text(cmdr, st, s, ["VIL4d attack mode now %s" % mode])


def claude_plan(cmdr, st, plan):
    """Commander.collect hook, levels normal and hard: Claude's plan arrived (see the module text). True when the village
    mass plan was dropped. Never raises."""
    if not LR1_EVENT_ON:
        return False
    try:
        tac = cmdr.tac
        if not _V().village(tac) or (tac.battle or {}).get("ai") != "attacker":
            return _claude_kind(cmdr, st, plan)   # LR1 fix 15.12. b: the other kinds with a cached deal of the units
        if plan.get("keep_plan"):
            return False   # a review (plan stays): its directives win by themselves, the groups march on
        s, now = _st(cmdr), st.get("tick") or 0
        if s["last"] is not None and now - s["last"] < REPLAN_GAP_S:
            return False   # one re-deal per gap (the same clock as the local re-plans)
        n = int(getattr(cmdr, "plans", 0) or 0)
        ok = _vf().replan(tac, _V().state(tac), "Claude's plan %d arrived, his directives and tasks take their units" % n,
                          key="claude%d" % n, after_go=True)
        if ok:
            s["last"] = now
            cmdr.log("LR1 fix: Claude plan %d overrides the local plan: the village mass plan is made again" % n)
        return ok
    except Exception as ex:  # noqa
        try:
            cmdr.log("LR1 fix: error: %s: %s (Claude's plan stays as it is)" % (type(ex).__name__, ex))
        except Exception:  # noqa
            pass
        return False


def _claude_kind(cmdr, st, plan):
    """claude_plan for village defence, fort, siege attack and siege defence (twai_lrkinds.claude): the cached deal of the
    units is made again once per plan number and per REPLAN_GAP_S. Ambush and river have none. True when it was."""
    tac = cmdr.tac
    LK = _LK()
    word = LK.word_of(tac, kind_of(tac))
    if not LK.LR1_KINDS_ON or word is None or word in ("ambush", "river") or plan.get("keep_plan"):
        return False
    s, now = _st(cmdr), st.get("tick") or 0
    n = int(getattr(cmdr, "plans", 0) or 0)
    if n in s["cl"] or (s["last"] is not None and now - s["last"] < REPLAN_GAP_S):
        return False
    s["cl"].add(n)
    r = LK.claude(tac, st, word, "Claude's plan %d arrived" % n)
    if not r["ok"]:
        return False
    s["last"] = now
    cmdr.log("LR1 fix: Claude plan %d overrides the local plan: the %s is dealt anew (%s)" % (n, word, r["how"]))
    return True
