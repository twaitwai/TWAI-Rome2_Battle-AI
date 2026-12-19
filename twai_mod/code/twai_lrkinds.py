"""twai_lrkinds.py - level easy re-plans (fix 15.12. b of the event answers): the local re-plan entries of the battle kinds that had only a log line
(owner 15.12.: "re-plan in ALL battles on big events; at level easy ask the local planner instead of Claude; Claude's
plan, when he gives one, may always overwrite"). twai_localevent decides WHEN (events, latch, gap); this module decides
WHAT is made again, with the planner each kind already has (no second planner):

village defence   the gap holder plan s["hplan"] (twai_village._holder_plan, "fixed once") is dealt anew with
                  twai_village.assign_holders: holders in melee (an enemy within 1.4 x CONTACT) keep their gap, every
                  other holder and the new units are dealt over the gaps by the threat now. Fort defence the same with
                  the fort state (twai_fort uses _holder_plan too).
ambush, river     the start plan maker of the kind again (twai_localplan.special). Before the melee (phase not engage
fort              or pursuit) tac.set_plan takes it as the start plan did. In the melee only a big event re-plans and
                  only the plan text and the face are renewed (anchor, roles and posture stay: units in melee stay).
fort attack       the mass plan of the fort state is dropped too (twai_vilfill.replan, as the village attack).
siege attack      the assault plan is the sector (main gate, docking pieces, staging line) of SiegeAttack: chosen again
                  from the army as it stands, ONLY while the phase is "approach" (no ladder, tower or ram is in use).
                  From the assault on nothing is interrupted: the plan stays, late units are placed by LATE1s.
siege defence     the idle reserve (tac.res_sector, sticky sector per reserve unit) is dealt anew over the sectors by
                  the threat now. Blocks, wall units, missiles, the general and every reserve unit with an enemy within
                  SIEGE_RESERVE_REACT_M (it fights) keep their orders.
settlement, sally no plan object (an unwalled settlement is the village; a sally has the default plan and the siege
                  modules): no entry, twai_localevent keeps the log line.

replan(tac, st, word, big, why) returns {"ok", "how", "tail", "plan"}; claude(...) is the same for a Claude plan (levels
normal and hard: the plan that Claude gave stays, only the cached deal of the units is made again). Never raises.
Switch LR1_KINDS_ON (False: twai_localevent logs "has no local re-plan yet" as before). Log prefix "LR1 fix:"."""
import json
import sys

LR1_KINDS_ON = True
ENGAGED = ("engage", "pursuit")   # tactician phases of the melee: only the text and the face of a plan follow a big event
HOLD_CONTACT = 1.4               # chosen: the same factor as the spare rule of twai_village._holder_plan (M1)
WORDS = ("village defence", "fort", "ambush", "river", "siege attack", "siege defence")


def _V():
    return sys.modules.get("twai_village") or __import__("twai_village")


def _no(tail):
    return {"ok": False, "how": "", "tail": tail, "plan": None}


def _yes(how, plan=None):
    return {"ok": True, "how": how, "tail": "", "plan": plan}


def word_of(tac, kind):
    """The entry word of the kind word of twai_localevent.kind_of (a village attack is handled there), or None."""
    b = getattr(tac, "battle", None) or {}
    if kind == "village":
        return "village defence"
    if kind in ("fort", "ambush", "river"):
        return kind
    if str(kind).startswith("siege"):
        return {"attacker": "siege attack", "defender": "siege defence"}.get(b.get("ai"))
    return None


def replan(tac, st, word, big, why):
    """Make the plan of the kind again (see the module text). Never raises."""
    try:
        if word == "village defence":
            return _redeal(tac, st, _V().state(tac), "village")
        if word == "fort":
            return _fort(tac, st, big, why, claude=False)
        if word in ("ambush", "river"):
            return _refresh(tac, st, word, big)
        if word == "siege attack":
            return _siege_attack(tac, st)
        if word == "siege defence":
            return _siege_defence(tac, st)
    except Exception as ex:  # noqa
        return _no("error %s: %s" % (type(ex).__name__, ex))
    return _no("no plan object")


def claude(tac, st, word, why):
    """A new Claude plan arrived (levels normal and hard). The plan is set already and wins; the cached deal of the units
    around it is made again where the village attack does it. Ambush and river have no cached deal."""
    try:
        if word == "village defence":
            return _redeal(tac, st, _V().state(tac), "village")
        if word == "fort":
            return _fort(tac, st, True, why, claude=True)
        if word == "siege attack":
            return _siege_attack(tac, st)
        if word == "siege defence":
            return _siege_defence(tac, st)
    except Exception as ex:  # noqa
        return _no("error %s: %s" % (type(ex).__name__, ex))
    return _no("no cached deal of the units")


# ---------------------------------------------------------------- village and fort defence: the holder plan

def _may(tac, uid, now, src):
    try:
        acl = sys.modules.get("twai_arbclaim") or __import__("twai_arbclaim")
        return bool(acl.may_take(tac, uid, src, now, log=False))
    except Exception:  # noqa
        return True


def _redeal(tac, st, s, label):
    """Drop and rebuild the holder plan of state s: holders in melee stay at their gap, the others are dealt anew."""
    V = _V()
    hp, m = s.get("hplan"), s.get("model")
    if s.get("vil4e_latch"):   # VIL7 fault 3 (game test 20261217_134551, L938): the square entries hold, VIL4e leads
        return _no("VIL4e holds the square entries")
    if hp is None:
        return _no("no holder plan yet, it is made from the units as they stand")
    if m is None or not getattr(m, "gaps", None):
        return _no("no %s map" % label)
    now = st.get("tick") or 0
    own, his = tac.own(st), V._his(st)
    src = V._src(s)
    by_id = {u["id"]: u for u in own}
    cm = V._contact() * HOLD_CONTACT
    engaged = {}
    for k, ids in hp["plan"].items():
        for uid in ids:
            u = by_id.get(uid)
            if u is not None and V._nearest(u, his, within=cm) is not None:
                engaged[uid] = k
    pool = [u for u in own if u["id"] in engaged or _may(tac, u["id"], now, src)]
    ranked, plan, _rest = V.assign_holders(tac, st, m.gaps, pool, s)
    new = {}
    for g in ranked:
        k = g["name"]
        keep = [uid for uid, gk in engaged.items() if gk == k]
        want = [u["id"] for u in plan.get(k, [])]
        new[k] = keep + [x for x in want if x not in engaged][:max(0, len(want) - len(keep))]
    for uid, gk in engaged.items():
        if not any(uid in v for v in new.values()):
            new.setdefault(gk, []).append(uid)
    old = {k: list(v) for k, v in hp["plan"].items()}
    names = [g["name"] for g in ranked]
    names += [k for k in new if k not in names]   # VIL6: a holder in melee keeps a post the new deal dropped
    moved = sorted(x for k, v in new.items() for x in v if x not in old.get(k, []))
    if not moved and names == hp["ranked"]:
        return _no("the holders stand as the plan wants them")
    s["hplan"] = {"ranked": names, "lost": {k for k in hp.get("lost", ()) if not new.get(k)}, "plan": new}
    tac.log("LR1 fix: %s holder plan dealt anew: %s; %d holder(s) in melee stay: %s" % (
        label, "; ".join("%s: %s" % (k, ", ".join(v) or "open") for k, v in new.items()), len(engaged),
        ", ".join(sorted(engaged)) or "none"))
    return _yes("%d unit(s) dealt anew, %d in melee stay" % (len(moved), len(engaged)))


def _fort(tac, st, big, why, claude):
    """Fort: the defender deals the holders anew, the attacker drops the mass plan; the plan text follows (not for Claude)."""
    F = sys.modules.get("twai_fort") or __import__("twai_fort")
    side = (getattr(tac, "battle", None) or {}).get("fort")
    s = F.state(tac)
    parts, tails = [], []
    if side == "defender":
        r = _redeal(tac, st, s, "fort")
    else:
        VF = sys.modules.get("twai_vilfill") or __import__("twai_vilfill")
        ok = VF.replan(tac, s, why or "fort event", key="lr1k:" + (why or "")[:60], after_go=bool(big))
        r = _yes("the mass plan is dropped, the gaps are dealt anew") if ok else _no(
            "no mass plan yet" if s.get("aplan") is None else ("the groups march since the go, no big event"
                                                                if s.get("go") and not big else "already made for this event"))
    (parts if r["ok"] else tails).append(r["how"] if r["ok"] else r["tail"])
    plan = None
    if not claude:
        p = _refresh(tac, st, "fort", big)
        (parts if p["ok"] else tails).append(p["how"] if p["ok"] else p["tail"])
        plan = p["plan"]
    if parts:
        return _yes("; ".join(parts), plan)
    return _no("; ".join(tails))


# ---------------------------------------------------------------- ambush, river, fort: the start plan maker again

def _refresh(tac, st, kind, big):
    LP = sys.modules.get("twai_localplan") or __import__("twai_localplan")
    plan, k, _tag = LP.special(tac, st)
    if not plan or k != kind:
        return _no("the %s plan maker has no answer now" % kind)
    phase = getattr(tac, "phase", None)
    if phase in ENGAGED and not big:
        return _no("the melee runs (phase %s), only a big event re-plans" % phase)
    answer = json.loads(json.dumps(plan))   # set_plan changes the plan it gets; the log keeps the answer
    if phase not in ENGAGED:
        warn = tac.set_plan(plan, st)
        return _yes("full plan, as the start plan%s" % (", %d note(s)" % len(warn) if warn else ""), answer)
    if isinstance(tac.plan, dict):
        tac.plan["intent"] = answer.get("intent") or tac.plan.get("intent")
        if answer.get("face"):
            tac.plan["face"] = list(answer["face"])
            tac.face = (float(answer["face"][0]), float(answer["face"][1]))
    return _yes("melee: plan text and face only, anchor, roles and posture stay", answer)


# ---------------------------------------------------------------- siege attack: the sector, before the assault only

def _siege_attack(tac, st):
    sa = getattr(tac, "siege_attack", None)
    if sa is None or getattr(sa, "sector", None) is None:
        return _no("no assault plan yet, it is made from the units as they stand")
    if sa.phase != "approach":
        return _no("assault running (phase %s, %d jobs, %d docked pieces): not interrupted, late units are placed by "
                   "LATE1s" % (sa.phase, len(sa.jobs), len(sa.docked)))
    old = sa.sector
    sec = sa.choose_sector(st)
    if not sec:
        return _no("no gate to choose")
    sa.sector = sec
    plan = {"intent": "Local plan (siege attack, LR1 fix): assault plan made again before the assault: main gate %s (was "
                      "%s), %d docking pieces, staging line at (%.0f, %.0f)." % (
                          sec["gate"]["name"], old["gate"]["name"], len(sec["docks"]), sec["stage"][0], sec["stage"][1]),
            "keep_plan": True}
    return _yes("approach: main gate %s%s" % (sec["gate"]["name"], "" if sec["gate"] is old["gate"] else " (changed)"), plan)


# ---------------------------------------------------------------- siege defence: the idle reserve

def _siege_defence(tac, st):
    T = sys.modules.get("twai_tactics") or __import__("twai_tactics")
    res = getattr(tac, "res_sector", None)
    if not res:
        return _no("no idle reserve with a sector")
    foes = tac.foes(st)
    react = getattr(T, "SIEGE_RESERVE_REACT_M", 150.0)
    by_id = st.get("by_id") or {u["id"]: u for u in st["units"]}
    drop, keep = [], []
    for uid in sorted(res):
        u = by_id.get(uid)
        if u is None:
            continue
        near = any(((e["x"] - u["x"]) ** 2 + (e["z"] - u["z"]) ** 2) ** 0.5 < react for e in foes)
        (keep if near else drop).append(uid)
    if not drop:
        return _no("every reserve unit has an enemy near, none is idle")
    for uid in drop:
        res.pop(uid, None)
    plan = {"intent": "Local plan (siege defence, LR1 fix): the idle reserve (%s) is dealt anew over the sectors by the "
                      "threat now; blocks, wall units, missiles, the general and units with an enemy near keep their "
                      "orders." % ", ".join(drop), "keep_plan": True}
    return _yes("%d idle reserve unit(s) dealt anew, %d with an enemy near stay" % (len(drop), len(keep)), plan)
