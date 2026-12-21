"""twai_dplthru.py - DPL6: a rider-heavy army rides THROUGH traps when no way round exists (owner 21.12.).

Owner rule 21.12.: armies that consist mainly of riders must ride through traps (spikes, stakes, caltrops) when no way round is
possible, just as a rider-heavy army already rides at fronts the foot rules would keep it from (SCV1 fix 12.12., twai_siegecav.rh).
Before this, DPL3c (twai_dplroute) closed every street with a trap for riders in both directions and PA1 held a rider in front of
a trap for good, so a rider army whose only way ran over a trap stood still. Barricades are unchanged. Everything else keeps the
DPL3c rule: an army that is not rider-heavy never rides through a trap.

The rider-heavy test is the SCV1 one (twai_siegecav.rh(...)["on"]: rider share of the men-weighted power at least SCV1_RH_SHARE, or no
fit melee foot left while riders live; latched). No second definition. Switch DPL6_ON (default ON); off: DPL3c as before.

Streets (siege riders, village riders, street cavalry): the search runs as before with the trap streets closed. Only when it finds
no way for a rider of a rider-heavy army, it runs once more inside twai_dplroute.lift(): the trap streets stay open and cost
THRU_EXTRA_M metres per trap item, and the pick takes the way with the fewest trap items, else the cheapest (shortest). Hooks:
twai_streets.Spread._cav_step, twai_streetcav.plan_route, twai_siegecav._pack_way (rider pack), twai_cavroute.pick (fewest traps
first) and twai_cavroute.replan (a ride planned through traps is not ended for "trap on the way", twai_dplroute.thru_ok).

Field (PA1): publish() puts st["dpl6_rh"] for the executor (the executor has no tactician). A rider of such an army that finds no free
side (PA1 tried the wide point too) in front of a trap goes straight through it: field_thru() marks (unit, target) and field_dp()
takes the trap blockers out of PA1's list while the mark holds (the same target, the goal moved less than the PA1 reach).

Log (once per unit and trap set, "DPL6:"): "DPL6: rider army, no way round the traps: <unit> rides through <trap ids>". The field line
is queued by field_thru and written by publish (the executor has no log). State lives in twai_dplroute (no tactician attribute).
Never raises: any error gives the DPL3c behaviour."""
import twai_dplroute as DPC

DPL6_ON = True              # DPL6 (owner 21.12.): a rider-heavy army with no way round the traps rides through them (off: DPL3c as before)


def heavy(tac, st):
    """True when the rule applies now: DPL6 and DPL3c on, a trap is known, the army is rider-heavy (SCV1 rh test, no log line)."""
    try:
        if not (DPL6_ON and DPC.DPL3C_ON) or tac is None:
            return False
        if not any(i["cls"] == "trap" for i in DPC.items()):
            return False
        import twai_siegecav as SCV
        return bool(SCV.rh(tac, st, say=False)["on"])
    except Exception:  # noqa
        return False


def say(tac, uid, ids):
    """Log once per (unit, trap ids)."""
    try:
        key = (uid, tuple(ids))
        if key in DPC._SAID or not ids:
            return
        DPC._SAID.add(key)
        tac.log("DPL6: rider army, no way round the traps: %s rides through %s" % (uid, ", ".join(ids)))
    except Exception:  # noqa
        pass


def note(tac, st, uid, c, es, ids=None):
    """A rider's way es (edge dicts, or the trap item ids ids) was planned through traps: mark the ride (replan), log. Returns
    the trap ids on it."""
    try:
        ids = list(ids) if ids is not None else DPC.trap_on(c, es)
        if ids:
            DPC.thru_mark(uid, st.get("tick") or 0)
            say(tac, uid, ids)
        return ids
    except Exception:  # noqa
        return []


def key(c, q, thru):
    """Pick key of a street way q = (cost, edges, ...): fewest trap items first when thru (lift pass), then the cost."""
    try:
        return (len(DPC.trap_on(c, q[1])) if thru else 0, q[0])
    except Exception:  # noqa
        return (0, q[0])


def pen(c):
    """_cav_step's score penalty for the lift pass: 1e6 per trap item on the way (fewest traps first), else 0."""
    return lambda es: 1.0e6 * len(DPC.trap_on(c, es))


def extra(c):
    """round_way's extra metres for the lift pass (the trap metres of cav_net), None outside lift()."""
    try:
        return DPC.cav_net(c, (), None)[1] if DPC._LIFT["on"] else None
    except Exception:  # noqa
        return None


# ---------------------------------------------------------------- field (PA1)
def publish(tac, st):
    """Tactician.step, field branch (right after st["pa1_field"]): st["dpl6_rh"] = the rule applies; writes the queued field lines."""
    try:
        if not (DPL6_ON and DPC.DPL3C_ON):
            st.pop("dpl6_rh", None)
            return
        st["dpl6_rh"] = heavy(tac, st)
        while DPC._FQ:
            uid, ids = DPC._FQ.pop(0)
            say(tac, uid, ids)
    except Exception:  # noqa
        st.pop("dpl6_rh", None)


def field_dp(mem, uid, tid, goal, dp, tol):
    """PA1 _route: the blockers dp without the traps while uid's ride-through mark holds (same target, the goal within tol of
    the marked one); the mark follows a goal that creeps. Else dp itself."""
    try:
        th = mem.get("thru", {}).get(uid)
        if th is None:
            return dp
        if th[0] != tid or ((goal[0] - th[1][0]) ** 2 + (goal[1] - th[1][1]) ** 2) ** 0.5 > tol:
            mem["thru"].pop(uid, None)
            return dp
        mem["thru"][uid] = (tid, (float(goal[0]), float(goal[1])))
        return [b for b in dp if b.get("dpl") != "trap"]
    except Exception:  # noqa
        return dp


def field_thru(mem, st, u, tid, goal, block, wide):
    """PA1 _route, no free side: True when rider u of a rider-heavy army (st["dpl6_rh"]) is held by a trap and PA1 tried the wide
    point (wide): the traps stop blocking it for this target (mark in mem["thru"]) and the line is queued. Else False."""
    try:
        if not (DPL6_ON and DPC.DPL3C_ON and wide and (st or {}).get("dpl6_rh") and DPC.mounted(u)):
            return False
        ids = sorted({e[2]["id"] for e in block if e[2].get("dpl") == "trap"})
        if not ids:
            return False
        mem.setdefault("thru", {})[u["id"]] = (tid, (float(goal[0]), float(goal[1])))
        DPC._FQ.append((u["id"], ids))
        return True
    except Exception:  # noqa
        return False
