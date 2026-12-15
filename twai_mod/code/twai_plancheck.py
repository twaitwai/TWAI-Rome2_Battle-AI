"""twai_plancheck.py - PT2 and PT3 (18.11.): plan task check, ask, briefing lines and answer schema.

PT2: after all post-passes (Tactician.step, after FA1) every open plan task is compared with the unit's final group.
Same target (side, angle, cycle of H2, F3, F5, SP1, SP2), its own "Plan:" group, PK1's holder on the task target and the
emergencies (guard, escape, withdraw, hopeless, a directive) are fine; an SU1 rescue is fine while the task has not
started (owner 18.11.). Anything else: log "PT1: <module> took <uid> off its plan task"; after PT1_OFF_S Claude is asked
"Plan task broken: <uid> (<module>, <time>)", at most once per PT1_ASK_GAP_S. The ask gap counts from the answer tick
(twai_general2.Commander.collect hook `answered`); broken reasons of units the answer gave a new task or directive drop.
Briefing: "PLAN TASKS" lines (task, status, the module that holds the unit) and the crossing warning once.
PT3: answer schema field "tasks" and a START PLAN DATA line on the deployed order.
Intake (`take`, set_plan hook): tasks of an answer, lock-only entries for opposite and escort, and the deployed order
(owner 18.11.: crossing opposite pairs are re-paired in the deployed order, the next briefing warns). Switch
twai_plantask.PT1_ON."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys
import time

import twai_advlock as AL  # ADV2: briefing row of a hint (opposite, refused)
import twai_cavhold as CH  # CH1: cavalry outnumbered (refuse, failed, briefing)
import twai_pikes as PK
import twai_plantask as PT
import twai_ridercast as PF  # PF1: forecast before a rider task on free enemy cavalry (PF.PF1_ON)
from twai_unitq import db_range   # owner 12.12.: the database range counts first

PT1_OFF_S = 5            # a unit off its task this long without an emergency is reported to Claude
PT1_ASK_GAP_S = 60       # at most one "Plan task broken" ask per this
PT1_FAIL_LOSS = 0.25     # sanity layer: a task fails when its unit lost this share of its men since the task began
PT1_FC_M = 1000.0        # sanity layer: the forecast is asked for a melee rider this close to its target (all the way)
PT1_NEIGH_M, PT1_PIN_S = 100.0, 5   # fix 18.11.: holder neighbours this close; a pin (PK2 map or melee) for 5 s
PT1_OPP_FREE_S = 20      # fix 18.11. (befund P9a): an opposite lock ends after this without contact with its target (engage)
PT1_COMMIT_M, PT1_COMMIT_DEG = 60.0, 45.0   # fix 18.11. (owner): charging (moving, target within 45 deg) within 60 m
ASK_WHY = "Plan task broken"   # starts with an entry of twai_tactics.OBJ_REASONS (asked at once under objectives)
MODS = (("PK1", "PK1"), ("Relief SU1", "SU1"), ("General SU1", "SU1"), ("Relief", "H4"), ("H2", "H2"), ("F3", "F3"),
        ("F5", "F5"), ("SP2", "SP2"), ("FE1", "FE1"), ("General GN1", "GN1"), ("Guard general", "guard"),
        ("Escape", "escape"), ("General escapes", "escape"), ("General evades", "escape"), ("Withdraw", "withdraw"),
        ("Retreat", "withdraw"), ("General retreat", "withdraw"), ("Fall back", "withdraw"), ("Rearguard", "withdraw"),
        ("Last stand", "hopeless"), ("Claude:", "directive"), ("Pair", "line pairs"), ("Line", "line"),
        ("Hammer", "hammer"), ("Spear", "spears"), ("Missiles", "missiles"), ("Escort", "escort"), ("others", "hold"))
ALLOWED = ("guard", "escape", "withdraw", "hopeless", "directive")
CYCLE = ("F5", "SP2")    # ride-outs and run-ups of the cavalry cycle (move groups without a target)


def module(g):
    n = str((g or {}).get("name") or "")
    return next((m for p, m in MODS if n.startswith(p)), n.split(" ")[0] or "?")


def ask(tac, st, uid, why):
    """Claude is asked: "Plan task broken: <uid> (<why>, <time>)", at most once per PT1_ASK_GAP_S. True when asked."""
    s, now = PT.state(tac), st.get("tick") or 0
    if s["ask_t"] is not None and now - s["ask_t"] < PT1_ASK_GAP_S:
        return False
    s["ask_t"] = now
    tac.ask("%s: %s (%s, %s)" % (ASK_WHY, uid, why, time.strftime("%H:%M:%S")))
    s["asked"].append(uid)
    return True


def _ok(tac, uid, t, g):
    """Is the unit's final group on its task (or an allowed override)? (ok, module)."""
    cur, m = PT.current(t), module(g)
    if str(g.get("name") or "").startswith("Plan:") or (g.get("target") and g.get("target") == cur):
        return True, "PT1" if str(g.get("name") or "").startswith("Plan:") else m
    if m in ALLOWED or (not g.get("target") and m in CYCLE):
        return True, m
    pk = ((tac.__dict__.get("_pk1") or {}).get("P") or {}).get(cur) or {}
    if (m == "PK1" and pk.get("a") == uid) or pk.get("f") == uid:
        return True, "PK1"   # PK1 holds it 30 m off its task target (the pike), or it is the planned flanker
    if m == "SU1" and (t["started"] is None or t.get("rescue")):
        t["rescue"] = True   # owner 18.11.: a rescue that began before the task started runs to its end
        return True, "SU1 rescue"
    t["rescue"] = False
    return False, m


def check(tac, st, groups):
    """Tactician.step hook after the last post-pass (FA1). Never raises."""
    if not PT.PT1_ON:
        return
    try:
        _check(tac, st, groups)
    except Exception as ex:  # noqa
        tac.log("PT1: check failed (%s: %s)" % (type(ex).__name__, ex))


def _check(tac, st, groups):
    s, now = PT.state(tac), st["tick"]
    gof = {u: g for g in groups for u in g.get("units") or ()}
    for uid, t in s["tasks"].items():
        if not t["group"] or t["status"] not in ("running", "then", "held") or PT.AH.unlocked(tac, st, uid, t):   # ADV45
            s["off"].pop(uid, None)
            continue
        g = gof.get(uid)
        if g is None:
            continue
        ok, m = _ok(tac, uid, t, g)
        t["holder"] = m
        if m != "SU1 rescue":
            t["rescue"] = False
        if ok:
            s["off"].pop(uid, None)
            if m == "SU1 rescue":
                PT.say(tac, ("rescue", uid), now, "PT1: SU1 took %s for a rescue (its task %s had not started)" % (
                    uid, PT.current(t)))
            continue
        o = s["off"].get(uid)
        if o is None or o["mod"] != m:
            o = s["off"][uid] = {"mod": m, "t": now, "asked": False}
            tac.log("PT1: %s took %s off its plan task %s (%s)" % (m, uid, PT.current(t), g.get("name")))
        if not o["asked"] and now - o["t"] >= PT1_OFF_S:
            o["asked"] = ask(tac, st, uid, m)


def answered(tac, st):
    """Commander.collect hook after set_plan: the ask gap counts from the answer; reasons of retasked units drop."""
    if not PT.PT1_ON:
        return
    try:
        if getattr(tac, "last_ask", None) is not None:
            tac.last_ask = st["tick"]
        s = PT.state(tac)
        fresh = {u for u, t in s["tasks"].items() if t["group"] and t["src"] == "plan %d" % s["plan"]}
        fresh |= set(getattr(tac, "directives", None) or {})
        tac.ask_reasons = [r for r in tac.ask_reasons if not (
            r.startswith(ASK_WHY) and r[len(ASK_WHY) + 2:].split(" ")[0] in fresh)]
    except Exception as ex:  # noqa
        tac.log("PT1: answered failed (%s: %s)" % (type(ex).__name__, ex))


def brief_lines(tac, st):
    """Briefing after "Current plan": one line per plan task with status and holder; the crossing warning once."""
    if not PT.PT1_ON:
        return []
    try:
        s, now = PT.state(tac), st["tick"]
        rows = []
        for uid, t in sorted(s["tasks"].items()):
            if not t["group"]:
                what = {"opposite": "opposite %s" % t["target"], "escort": "escort"}.get(
                    t["kind"], "task on %s refused, keeps its role" % t["target"])
                lk = uid in PT.locked(tac, st)
                free = AL.BRIEF if AL.hint(tac, t) else "free (his cavalry is bound, routed or far from your general)"   # ADV2
                rows.append("  %s: %s | %s" % (uid, what, "locked" if lk else ("released (%s)" % t["why"]) if t.get(
                    "why") else free))
                continue
            rows.append((sys.modules.get("twai_planbrief") or __import__("twai_planbrief")).row(tac, st, uid, t, now))   # fix 19.11.
        out = (["PLAN TASKS (one task per unit, as the engine runs them):"] + rows) if rows else []
        out += ["WARNING: " + w for w in s["warn"]]
        s["warn"] = []
        return out + CH.brief_lines(tac, st)   # CH1: CAVALRY BALANCE line
    except Exception as ex:  # noqa
        tac.log("PT1: brief_lines failed (%s: %s)" % (type(ex).__name__, ex))
        return []


def start_lines(tac, st):
    """START PLAN DATA: the deployed order rule (owner 18.11.: the line keeps the deployed order)."""
    if not PT.PT1_ON:
        return []
    return ["DEPLOYED ORDER: your line keeps its deployed left to right order. Pair line1 units with his units in the "
            "same left to right order; crossing opposite pairs are re-paired by the engine in this order."]


def schema(s):
    """Answer schema field "tasks" (PT3): one task per unit with an optional "then". Also with PT1 off (then the tasks
    are ignored): the prompt examples use the field and an answer must never fail the schema."""
    s["properties"]["tasks"] = {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["unit", "action", "target"],
        "properties": {"unit": {"type": "string"}, "action": {"type": "string", "enum": list(PT.ACTIONS)},
                       "target": {"type": "string"}, "then": {"type": "string"},
                       "then_from": {"type": "string", "enum": list(PT.FROMS)}, "seconds": {"type": "number"}}}}
    return s


def _uncross(tac, st, sp):
    """Owner 18.11.: the line keeps the deployed order. Claude's crossing pairs are re-paired in that order."""
    SP = sys.modules.get("twai_startplan") or __import__("twai_startplan")
    by = st["by_id"]
    pairs = sorted((u, e) for u, e in (sp.get("opposite") or {}).items() if u in by and e in by)
    if len(pairs) < 2:
        return None
    mc, _f, right = SP.frame(tac, st)
    lat = lambda x: SP.lat_of(PT._p(by[x]), mc, right)   # noqa: E731
    cross = ["%s/%s" % (b, a) for a, ea in pairs for b, eb in pairs if lat(a) < lat(b) and lat(ea) > lat(eb)]
    if not cross:
        return None
    us, es = sorted((u for u, _ in pairs), key=lat), sorted((e for _, e in pairs), key=lat)
    sp["opposite"], sp["order"] = dict(zip(us, es)), None
    tac.log("PT1: pairs cross your deployed order (%s): the engine pairs by deployed order %s" % (
        ", ".join(cross), ", ".join("%s-%s" % ue for ue in zip(us, es))))
    return "pairs cross your deployed order: %s (re-paired: %s)" % (
        ", ".join(cross), ", ".join("%s-%s" % ue for ue in zip(us, es)))


def take(tac, plan, st, keep=False):
    """set_plan hook: tasks of an answer (keep_plan adds or replaces per unit), lock-only entries. Returns warnings."""
    if not PT.PT1_ON or not plan:
        return []
    try:
        return _take(tac, plan, st, keep)
    except Exception as ex:  # noqa
        tac.log("PT1: take failed (%s: %s)" % (type(ex).__name__, ex))
        return []


def _take(tac, plan, st, keep):
    s, now, warn = PT.state(tac), st.get("tick") or 0, []
    tasks = s["tasks"]
    s["plan"] += 1
    if not keep:
        tasks.clear()
    for k in [k for k, t in tasks.items() if not t["group"]]:
        tasks.pop(k)
    foes = PT._alive_foes(tac, st)
    own = {u["id"] for u in tac.own(st)}
    for i, d in enumerate(plan.get("tasks") or []):
        uid, a, tg = d.get("unit"), d.get("action"), d.get("target")
        then, frm, sec = d.get("then") or None, d.get("then_from") or None, d.get("seconds")
        if uid not in own or a not in PT.ACTIONS or tg not in foes:
            warn.append("task %s %s %s discarded: %s" % (uid, a, tg, "no own fighting unit" if uid not in own else
                        "unknown action" if a not in PT.ACTIONS else "%s is no fighting enemy unit" % tg))
            continue
        if then is not None and (then not in foes or then == tg):
            warn.append("task %s: then %s dropped (no other fighting enemy unit)" % (uid, then))
            then = None
        u = st["by_id"][uid]
        bad = refuse(tac, st, u, foes[tg]) if a == "attack" else None
        short = None
        if bad is None and PF.PF1_ON:   # PF1: forecast before a rider task on free enemy cavalry starts
            bad, short = PF.take(tac, st, u, foes[tg], a, plan)
        if bad is None and then and PF.PF1_ON and (pb := PF.then_bad(tac, st, u, foes[then], a, plan)):
            _told(tac, s, warn, "then %s of %s dropped: %s" % (then, uid, pb))
            then = None
        if bad is None and then and frm not in PT.FROMS and not PK.pike(tac.db, foes[then].get("type")):
            nb = refuse(tac, st, u, foes[then])
            if nb:
                _told(tac, s, warn, "then %s of %s dropped: %s frontally" % (then, uid, nb))
                then = None
        if bad:
            _told(tac, s, warn, "task %s on %s refused: %s" % (uid, tg, bad))
            tasks[uid] = _lock("refused", tg, s)
            continue
        t = tasks[uid] = {"kind": a, "target": tg, "then": then, "then_from": frm if frm in PT.FROMS else None,
                          "prio": i, "until": now + float(sec) if isinstance(sec, (int, float)) and sec > 0 else None,
                          "src": "plan %d" % s["plan"], "t0": now, "t1": now, "status": "waiting", "group": True,
                          "part": 1, "started": None}
        if short:
            t["pf1"] = short   # PF1: a shortened shoot task ends at PF1_AMMO_END of these javelins
        tac.log("PT1: %s (plan %d)" % (PT._text(uid, t), s["plan"]))
    sp = getattr(tac, "sp", None) or {}
    if not keep and plan.get("opposite") and sp.get("opposite"):   # only the answer that set the pairs
        w = _uncross(tac, st, sp)
        if w:
            warn.append(w)
            s["warn"].append(w)
    for u, e in (sp.get("opposite") or {}).items():
        tasks.setdefault(u, _lock("opposite", e, s))
    if sp.get("escort"):
        tasks.setdefault(sp["escort"], _lock("escort", None, s))
    s["lock"] = (None, set())
    return warn


def _told(tac, s, warn, text):   # a refusal: logged, returned, and in the next briefing
    tac.log("PT1: " + text)
    warn.append(text)
    s["warn"].append(text)


def _lock(kind, target, s):
    return {"kind": kind, "target": target, "then": None, "then_from": None, "prio": 99, "until": None,
            "src": "plan %d" % s["plan"], "t0": None, "t1": None, "status": "lock", "group": False, "part": 1,
            "started": None}


def blocked(tac, st, u, x):
    """True when every route (straight, or a dogleg round a pike block) passes within PT1_PIKE_M of a pike front."""
    PK = sys.modules.get("twai_pikes") or __import__("twai_pikes")
    _p, _d, PT1_PIKE_M = PT._p, PT._d, PT.PT1_PIKE_M
    pikes = [e for e in tac.foes(st) if e["id"] != x["id"] and not TRIP.rt(e, "T01-392", "twai_plancheck.blocked") and e.get("bearing") is not None
             and PK.pike(tac.db, e.get("type"))]
    if not pikes:
        return False

    def bad(a, b):
        n = max(1, int(_d(a, b) / 5.0))
        for k in range(n + 1):
            q = {"x": a[0] + (b[0] - a[0]) * k / n, "z": a[1] + (b[1] - a[1]) * k / n}
            for P in pikes:
                if _d(_p(q), _p(P)) <= PT1_PIKE_M + (P.get("width") or 40.0) / 2.0 and PK._front(P, q):
                    return True
        return False
    a, b = _p(u), _p(x)
    if not bad(a, b):
        return False
    for P in pikes:
        r = math.radians(P["bearing"])
        side = (math.cos(r), -math.sin(r))
        off = (P.get("width") or 40.0) / 2.0 + PT1_PIKE_M + PT.PT1_PIKE_SIDE_M
        for sg in (1, -1):
            w = (P["x"] + sg * side[0] * off, P["z"] + sg * side[1] * off)
            if not bad(a, w) and not bad(w, b):
                return False
    return True


def fire_blocked(tac, st, u, x, t=None):
    """Fix 18.11. (owner, field): a shooter needs a route to a firing point within its range round x (else blocked)."""
    T, r = PT._T(), tac.eff_role(u)
    rng = float(db_range(tac.db, u) or u.get("range") or 0)
    if not (PT.field(tac) and rng and (r == "missile_cav" or (T.is_missile(r) and not T.is_cav(r)))):
        return blocked(tac, st, u, x)
    if t is not None and PT._d(PT._p(u), PT._p(x)) <= rng:
        t["inrange"] = x["id"]   # once in range x stays reachable (the kiting reflex moves it out to keep_range + 30)
    if (t or {}).get("inrange") == x["id"] or PT._d(PT._p(u), PT._p(x)) <= rng or not blocked(tac, st, u, x):
        return False
    a0 = math.atan2(u["z"] - x["z"], u["x"] - x["x"])   # firing points every 45 deg on the range circle, near side first
    return all(blocked(tac, st, u, {"id": x["id"], "x": x["x"] + rng * math.cos(a), "z": x["z"] + rng * math.sin(a)})
               for a in (a0 + k * math.pi / 4.0 for k in (0, 1, -1, 2, -2, 3, -3, 4)))


def loose(tac, st, uid, t):
    """Fix 18.11. (owner, field): why a lock or part 1 hold_off binds uid no longer (see _loose), else None."""
    try:
        return _loose(tac, st, uid, t)
    except Exception as ex:  # noqa
        PT.say(tac, ("loose", uid), st.get("tick") or 0, "PT1: loose failed (%s: %s)" % (type(ex).__name__, ex))


def _loose(tac, st, uid, t):
    by, now, own, tasks = st.get("by_id") or {}, st.get("tick") or 0, tac.own(st), PT.state(tac)["tasks"]
    gone = lambda v: v is None or not tac.alive(v) or v.get("routing")   # noqa: E731
    if gone(by.get(uid)):
        return "the unit routs or is gone"
    u, x, foes, esc = by[uid], by.get(t["target"]), tac.foes(st), (getattr(tac, "sp", None) or {}).get("escort")
    if not t["group"]:
        p = next((g for g in own if tac.is_general(g)), None) if t["kind"] == "escort" else x
        if gone(p) or t["kind"] != "opposite" or tac.phase not in ("engage", "pursuit"):
            return ("%s routs or is gone" % ("the general" if t["kind"] == "escort" else t["target"])) if gone(p) else None
        t["c0"] = now if t.get("c0") is None or tac.contacts(u, [x]) else t["c0"]   # P9a: own clock, not tac.idle_for
        return ("no contact with %s for %d s" % (x["id"], PT1_OPP_FREE_S)) if now - t["c0"] >= PT1_OPP_FREE_S else None
    if t["kind"] != "hold_off" or t["part"] != 1 or uid in (getattr(getattr(tac, "su1", None), "jobs", None) or {}):
        return None if t["kind"] != "hold_off" or t["part"] != 1 else "SU1 needs it as a helper"
    d0 = t.setdefault("done0", {k for k, r in tasks.items() if r["status"] == "done"})   # ended before: no reason
    rider = [k for k, r in tasks.items() if k not in d0 and r["group"] and r["then"] == t["target"] and r["status"] == "done"]
    if rider:   # P9b: the unit whose "then" is this target is done or failed
        return "the task of %s (then %s) ended" % (rider[0], t["target"])
    side = [v for v in st.get("units") or () if v.get("side") == "A" and v.get("kind") != "ship"]   # routing ones too
    r0 = t.setdefault("rout0", {v["id"] for v in side if v.get("routing")})   # routed before the hold: no reason
    R2 = sys.modules.get("twai_relief2") or __import__("twai_relief2")
    for v in side:
        if v["id"] in r0 or v["id"] == uid or PT._d(PT._p(v), PT._p(u)) > PT1_NEIGH_M or (
                tac.roles.get(v["id"]) not in ("line1", "line2") and v["id"] != esc):
            continue
        near = tac.contacts(v, foes)
        if v.get("routing") or near and (PT._level(tac, v["id"]) >= PT.PT1_BREAK_LEVEL or R2.losing(tac, v, near, now)[0]):
            return "neighbour %s %s" % (v["id"], "routs" if v.get("routing") else "is losing")
    pin = x is not None and ((__import__("twai_pikepin").pinned(st, tac).get(x["id"]) or uid) != uid or any(   # PK2 map
        v["id"] != uid and PT._d(PT._p(v), PT._p(x)) <= PT._T().CONTACT for v in own))   # or in melee with another
    t["pin0"] = (now if t.get("pin0") is None else t["pin0"]) if pin else None
    return "%s pinned by another own unit" % x["id"] if pin and now - t["pin0"] >= PT1_PIN_S else None


def release(tac, st, uid, t, cur, alive, now):
    """Fix 18.11. (owner, field): a hold_off ends for good on loose(); a pinned target hands over to "then"."""
    why = loose(tac, st, uid, t)
    if why and "pinned" in why and t["then"] in alive and not alive[t["then"]].get("routing"):
        tac.log("PT1: %s hold on %s released (%s), then %s" % (uid, cur, why, t["then"]))
        t["part"], t["t1"] = 2, now
        return t["then"]
    return PT._end(tac, uid, t, "hold released, " + why) if why else cur


def refuse(tac, st, u, x):
    """Sanity layer on take (coordinator 18.11.): a melee unit attacking x frontally where it "loses" or "never"
    (twai_startplan.verdict). Shooters: never. A "loses" target bound in melee with an own unit: allowed."""
    T = PT._T()
    if ch := CH.refuse(tac, st, u, x):   # CH1 (owner 22.11.): a rider on an enemy rider while outnumbered
        return ch
    if T.is_missile(tac.eff_role(u)):
        return None
    v = (sys.modules.get("twai_startplan") or __import__("twai_startplan")).verdict(tac, u, x)[0]
    if v == "loses" and tac.contacts(x, tac.own(st)):
        return None
    return v if v in ("loses", "never") else None


def failed(tac, st, u, t, x, foes):
    """Sanity layer while running (coordinator 18.11.): lost PT1_FAIL_LOSS of its men, H1 level 4, or (melee cavalry)
    the GN1 forecast lost while it can get away (before contact always, in contact with escape). Text or None."""
    if t.get("m0") and u["men"] < (1.0 - PT1_FAIL_LOSS) * t["m0"]:
        return "lost %d %% of its men" % round(100 * (1 - u["men"] / float(t["m0"])))
    if pf := PF.failed(tac, st, u, t, x):   # PF1: a shortened shoot task on free enemy cavalry ends with javelins left
        return pf
    if md := (sys.modules.get("twai_missileduel") or __import__("twai_missileduel")).lost(tac, u["id"], t):
        return md   # MD1 (owner F1, F1a): the missile duel is lost or avoided (losses relative to the men at its start)
    if PT._level(tac, u["id"]) >= PT.PT1_BREAK_LEVEL:
        return "about to break"
    if ch := CH.task_failed(tac, st, u, t, x):   # CH1 (owner 22.11.): missile riders too, cavalry outnumbered
        return ch
    T = PT._T()
    role = tac.eff_role(u)
    if x is None or t["kind"] == "hold_off" or not T.is_cav(role) or T.is_missile(role)             or PT._d(PT._p(u), PT._p(x)) > PT1_FC_M:
        return None
    a = PK._off(u, x)
    if PT.field(tac) and (t.get("commit") == x["id"] or (u.get("moving") and a is not None and a <= PT1_COMMIT_DEG
                                                        and PT._d(PT._p(u), PT._p(x)) <= PT1_COMMIT_M)):
        t["commit"] = x["id"]   # fix 18.11. (owner): a committed charge is not called back by the forecast
        return None
    FC =sys.modules.get("twai_forecast") or __import__("twai_forecast")
    tac.__dict__["_fc_esc"] = False
    go, r = FC.decide(tac, st, u, x, foes, tac.own(st), who="PT1")
    if go or not (tac.__dict__.get("_fc_esc") or not tac.contacts(u, [x])):
        return None   # before contact it can always still turn away; in contact only with the forecast's escape
    return "forecast lost (ratio %.1f), it can still get away" % r
