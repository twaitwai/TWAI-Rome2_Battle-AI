"""twai_vilarrive.py - the village mass attack deals the gaps by ARRIVAL time and never lets units idle or stand alone.
This is the "VIL4d fix" of 09.12. (owner; the VIL4d package is twai_vilattr / twai_village), its own module and switches.

Measured in the Beneventum scene (twai_dev/tools/twai_vilsim_bene.py, run mass): the go waited 180 s for the far East gap
group while about 8 units stood idle at their gaps, and one unit stood alone at the East gap for 155 s. Three parts,
each behind its own switch (all default True, off = the old deal and the old go):
- VIL4D_ARRIVE_ON  prune(): a non-main gap whose group arrives more than VIL4D_SPREAD_S after the fastest group, or
  holds fewer than VIL4D_PER_GAP units, gets no group; its units are dealt to the other gaps (no unit stands alone).
- VIL4D_SOON_ON    soon(): the go does not wait for units that arrive within VIL4D_GO_WINDOW_S anyway.
- VIL4D_PACE_ON    pace(): a unit that would arrive early walks its stage move (arrives with the slowest, no idle).
The start stacks of the scene were not BO2/PKW1 (orders were VIL1's from tick 49; VIL4f plan_owned and twai_front2 skip
exempt VIL1 groups already): the three named ones involved the far Southwest group and are gone with prune() (others of the packed mass start remain).
Pure functions over plain data, no import of twai_tactics / twai_village (no cycle). Log prefix "VIL4d:"."""

VIL4D_ARRIVE_ON = True
VIL4D_SOON_ON = True
VIL4D_PACE_ON = True         # VIL4d fix: a unit that would wait at its gap walks to the stage instead of running (no idle)
VIL4D_PACE_K = 1.0           # it walks while its walk time is below this share of the slowest unit's run time
VIL4D_SPREAD_S = 60.0        # guessed: a group arriving this much later than the fastest one is not waited for
VIL4D_GO_WINDOW_S = 25.0     # guessed: the go does not wait for units arriving within this


def prune(tac, gs, redo, eta, min_units=2, keep=None):
    """gs: the gap dicts (main first), redo(gs) -> {gap name: [unit dict]} (stage match and deal for that list),
    eta(unit, gap) -> seconds to its staging point. Returns (gs, want): the worst non-main gap whose group arrives later
    than the fastest group + VIL4D_SPREAD_S, or holds fewer than min_units, is dropped and the units are dealt again.
    keep(g, gs) (VIL4d fix 15.12., owner: attack from several sides): True exempts g from the late-arrival rule (the
    only gap on its side of a big mass); fewer than min_units still drops it."""
    gs = list(gs)
    want = redo(gs)
    while VIL4D_ARRIVE_ON and len(gs) > 1:
        t = {g["name"]: max([eta(u, g) for u in want[g["name"]]] or [0.0]) for g in gs}
        fast = min(t[g["name"]] for g in gs if want[g["name"]]) if any(want[g["name"]] for g in gs) else 0.0
        bad = [g for g in gs[1:] if (t[g["name"]] > fast + VIL4D_SPREAD_S and not (keep and keep(g, gs)))
               or len(want[g["name"]]) < min_units]
        if not bad:
            break
        g = max(bad, key=lambda x: (t[x["name"]], x["name"]))
        gs.remove(g)
        tac.log("VIL4d: %s gets no group: it arrives in %d s, the fastest group in %d s (%d unit%s), the units go to "
                "the other gaps" % (g["name"], round(t[g["name"]]), round(fast), len(want[g["name"]]),
                                    "" if len(want[g["name"]]) == 1 else "s"))
        want = redo(gs)
    return gs, want


def soon(etas):
    """True when every unit that is not at its staging point yet arrives within VIL4D_GO_WINDOW_S: the go need not wait."""
    return bool(VIL4D_SOON_ON and etas and max(etas) <= VIL4D_GO_WINDOW_S)


def pace(s, uid, dist, v_walk, tmax):
    """True when the unit should walk its stage move: it arrives (walking) within VIL4D_PACE_K x the slowest unit's run
    time tmax anyway, so running only makes it wait idle at its gap (and tires it). Once it runs (the slow ones came
    close), it keeps running (latch in s["pace_run"]). tmax None or no walk speed: no pacing."""
    if not VIL4D_PACE_ON or tmax is None or v_walk <= 0.3:
        return False
    run = s.setdefault("pace_run", set())
    if uid in run:
        return False
    if dist / v_walk <= VIL4D_PACE_K * tmax:
        return True
    run.add(uid)
    return False
