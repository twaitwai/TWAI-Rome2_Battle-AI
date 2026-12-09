"""twai_abillate.py - ABL1: the ability block of Tactician.step runs after the last group writers (owner answer A7a).

Before ABL1 the block (Tactician.abilities, Z24 ammunition lines, the R2 extra lines) ran right after the plan dict, so
a unit re-slotted by a later group writer (SW1 halt, PKW1 wall, LH1, CO1, ...) got its phalanx or formation toggle one
tick late. BR1's Reform the Line lines were added in the middle of the late writers (`abil += BRC.lines(self)`).
Now, in field ticks (st["pa1_field"]), the whole block runs as one unit after the ARB0 meter and after the slot of the
future ARB5 resolver, before rounding and the signature: abilities, ammunition, extra lines, BR1 lines (same order as
before). Moving only the abilities() call would raise a NameError at the BR1 line (CRITIC_2, the A7a trap).
Today's phalanx rule stays (orchestrator for the owner, 04.12.2026: on only near the enemy, PHX1 150 m):
- `march_need`: PH1 and PHX1 measure a move against the goal of the group before the late writers too (the larger
  need wins), so the 5 m step target of a PKW1 wall or CO1 advance is no "holds". Snapshot `tac._abl1_need`.
- `ba1_far`: PHX1's "block attack (BA1)" rule stays out (BA1 stamps its run inside PKW1, after today's ability spot,
  so the rule never fired before ABL1); near the enemy PHX1's distance rule puts the phalanx on.
BR1 (twai_bracecharge.reform inside SW1) reads ability_on and reform_t before abilities() of the tick:
- `reconcile`: a queued Reform the Line on a unit on which abilities() switched a non-phalanx formation on in the same
  tick is dropped; the charge keeps its reform (rec["ref"] cleared, reform_t of this tick removed) for a later tick.
- `_retry`: when abilities() switched a non-phalanx formation off in the tick in which BR1 refused the reform because
  of it, BR1's reform check runs again on the fresh state (same tick, as before ABL1). Snapshot `tac._abl1_ref`.
PKW2 (twai_marchline via PKW1 and RN1) still reads the PH1 phalanx belief before this tick's toggle (one tick).
Switch off or no field tick: the old position runs, exactly today's code. Sieges and naval keep their own paths.
With the switch on, a unit that PKW1 pulls from an attack into the wall gets PHX1's distance rule instead of PH4's
"on before the melee" of the attack (seen in test_twai_la1 scene 2 and the BR1 scene of test_twai_abl1).
Never raises in the late spot: an error is logged once ("ABL1 error") and the lines collected so far go out.
"""
import twai_bracecharge as BRC

ABL1_ON = True    # owner answer A7a (04.12.2026), on since GOLIVE1 (owner 04.12. "everything on and live"); PKW2 takes
#                  PKW2 probes up from its phalanx start value (twai_marchline.PKW2_PROBE_START, only while this is on)


def on(st):
    """True when the block runs late this tick (switch on and a field tick)."""
    return bool(ABL1_ON and (st or {}).get("pa1_field"))


def _block(tac, st, groups, foes):
    """Today's four lines: abilities, Z24 ammunition, the R2 extra lines (emptied)."""
    abil = tac.abilities(st, groups, foes)
    abil += tac.ammo.lines(tac, st, groups, tac.carriers)
    abil += tac.extra_lines
    tac.extra_lines = []
    return abil


def early(tac, st, groups, foes):
    """Old spot (right after the plan dict): today's block when ABL1 is off or the tick is no field tick, else []
    (extra_lines stay for the late block) and the march need of every unit on the groups of this spot."""
    if on(st):
        try:
            by, need = st.get("by_id") or {}, {}
            for g in groups:
                for uid in g.get("units") or ():
                    if uid in by and uid not in need:
                        need[uid] = tac.job_need(by[uid], g, st)
            tac._abl1_need = (st.get("tick"), need)
        except Exception as e:  # noqa: BLE001
            tac._abl1_need = None
            _err(tac, e)
        return []
    return _block(tac, st, groups, foes)


def march_need(tac, u, g, st):
    """Tactician.job_need for PH1/PHX1. With ABL1 on, a move also counts the goal of the group before the late
    writers (the larger need wins): a wall or advance step of 5 m is no "holds" while the real goal is far."""
    n = tac.job_need(u, g or {}, st)
    if not on(st) or (g or {}).get("task") != "move":
        return n
    rec = tac.__dict__.get("_abl1_need")
    if not rec or rec[0] != st.get("tick"):
        return n
    return max(n, rec[1].get(u["id"], 0.0))


def ba1_far(st):
    """PHX1: may the "block attack (BA1)" rule put the phalanx on regardless of the distance? Only with ABL1 off
    (there it never fires in the field: BA1 stamps its run after today's ability spot)."""
    return not on(st)


def _uid(line):
    return line[2:].split(",", 1)[0] if line.startswith("o=") else None


def reconcile(tac, st, lines):
    """BR1 lines checked against the ability state of this tick: a Reform the Line for a unit on which abilities()
    switched a non-phalanx formation on in this tick is dropped (BR1's available() refused that case before ABL1);
    the charge keeps its reform: rec["ref"] cleared, the reform_t of this tick removed (any older one was over the
    gap, else BR1 would not have queued it)."""
    now = st.get("tick")
    on_ = getattr(tac, "ability_on", None) or {}
    t_ = getattr(tac, "ability_t", None) or {}
    recs = (tac.__dict__.get("_sw1") or {}).get("rec") or {}
    out = []
    for line in lines or []:
        uid = _uid(line)
        f = on_.get(uid)
        if uid and f and f not in BRC.PHALANX and t_.get(uid) == now:
            if uid in recs:
                recs[uid]["ref"] = False
            if (getattr(tac, "reform_t", None) or {}).get(uid) == now:
                tac.reform_t.pop(uid, None)
            tac.log("ABL1: %s Reform the Line dropped, %s switched on in the same tick (kept for later)" % (uid, f))
            continue
        out.append(line)
    return out


def _retry(tac, st, pre_on):
    """BR1 refused a reform this tick because of a non-phalanx formation that abilities() then switched off in the
    same tick: BR1's reform check runs again on the fresh state (as before ABL1, where abilities() ran first)."""
    m = tac.__dict__.get("_sw1") or {}
    snap = tac.__dict__.get("_abl1_ref") or {}
    prev, now, by = snap.get("ref") or {}, st.get("tick"), st.get("by_id") or {}
    on_, t_ = getattr(tac, "ability_on", None) or {}, getattr(tac, "ability_t", None) or {}
    for uid, rec in list((m.get("rec") or {}).items()):
        was = pre_on.get(uid)
        if (not rec.get("ref") or prev.get(uid) or rec.get("state") != "wait" or not was or was in BRC.PHALANX
                or on_.get(uid) or t_.get(uid) != now or (getattr(tac, "reform_t", None) or {}).get(uid) == now):
            continue
        u, e = by.get(uid), by.get(rec.get("eid"))
        if u is None or e is None:
            continue
        rec["ref"] = False
        tac.log("ABL1: %s Reform the Line checked again, %s switched off in the same tick" % (uid, was))
        BRC.reform(tac, u, e, rec, dict(m, prev=snap.get("prev") or {}), now)   # SW1 closing speed from the last tick


def _snap(tac, st):
    """End of the late block: BR1 ref flags and SW1's enemy positions of this tick, for the next tick's _retry."""
    m = tac.__dict__.get("_sw1") or {}
    tac._abl1_ref = {"tick": st.get("tick"), "prev": m.get("prev") or {},
                     "ref": {k: bool(r.get("ref")) for k, r in (m.get("rec") or {}).items()}}


def _err(tac, e):
    if not tac.__dict__.get("_abl1_err"):
        tac._abl1_err = True
        tac.log("ABL1 error: %s (the lines collected so far go out)" % e)


def late(tac, st, groups, foes, abil):
    """New spot (after the ARB0 meter and the resolver slot, before rounding): abil plus the block and the BR1 lines
    when ABL1 runs late this tick, else abil unchanged."""
    if not on(st):
        return abil
    out = []
    try:
        pre_on = dict(getattr(tac, "ability_on", None) or {})   # what BR1 read inside SW1 this tick
        out += tac.abilities(st, groups, foes)
        out += tac.ammo.lines(tac, st, groups, tac.carriers)
        out += tac.extra_lines
        tac.extra_lines = []
        if BRC.BR1_ON:   # BR1: Reform the Line lines of the bracing units, after the abilities of this tick
            _retry(tac, st, pre_on)
            out += reconcile(tac, st, BRC.lines(tac))
            _snap(tac, st)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
    return list(abil or []) + out
