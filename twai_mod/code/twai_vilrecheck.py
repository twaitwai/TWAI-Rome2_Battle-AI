"""twai_vilrecheck.py - VIL2i: a second village map check at the battle start (owner 06.12. "ja").
The VIL1 pick (twai_village._loader) runs once, early in the deployment, on the game's start positions. A player who
defends places his units later in the gaps and streets of the true village: on a wrong map they stand in houses.
When the pick is still undecided (no model) at the battle start, the same pick chain runs once more in a thread on the
final positions: VIL2e family, VIL1/VIL2 fit and defender block, VIL1b region memory (twai_village.choose), then VIL2g
heights (twai_vilheight.refine) with the unit heights of the battle start. It reuses twai_village._loader itself on a
shadow state, so the rules are exactly the ones of the first pick.

step(tac, st, s)   twai_village.groups hook (each tick after the deployment, before VIL2f). Never raises.
    First tick after the deployment: snapshot of the positions (defenders, attackers, block, unit heights). Nothing
    to do when a map is already chosen (never overturned) or the first pick has not started yet (it then runs on these
    positions anyway). Once the first pick is done without a map the thread starts on the snapshot. Its result is
    applied in the main thread only while there is still no map (VIL2f may have picked meanwhile):
    a map: s["load"]["model"] is set (the village groups start now), ld["late"] = "battle start" (VIL2h reads a late
    map), ld["sure"] = "battle start" only when the recheck itself was sure; no map: VIL2f's candidate layouts are
    narrowed to the ones the recheck still keeps (at least two, else unchanged) and VIL2f keeps running on them.
One "VIL2i:" log line per battle. State: tac._vil2i. Switch VIL2I_ON (off: no snapshot, no thread, as before)."""
import sys
import threading

VIL2I_ON = True


def _V():
    return sys.modules.get("twai_village") or __import__("twai_village")


def _st(tac):
    g = tac.__dict__.get("_vil2i")
    if g is None:
        g = tac.__dict__["_vil2i"] = {"done": False, "snap": None, "run": False, "res": None, "tick": None}
    return g


def step(tac, st, s):
    """twai_village.groups hook (see the module text)."""
    if not VIL2I_ON:
        return
    g = _st(tac)
    if g["done"]:
        return
    try:
        _step(tac, st, s, g)
    except Exception as ex:  # noqa
        g["done"] = True
        tac.log("VIL2i error: %s: %s (pick unchanged)" % (type(ex).__name__, ex))


def snapshot(tac, st, s):
    """(defenders, attackers, block, (live heights, game folder)) of the positions now, as twai_village.model reads
    them, or None (fewer than two defenders, no game folder)."""
    V = _V()
    gd = getattr(tac, "game_dir", None)
    if not gd:
        return None
    dside = "A" if (tac.battle or {}).get("ai") == "defender" else "E"
    d = [V._pos(u) for u in st["units"] if u.get("side") == dside and V._alive(u)]
    a = [V._pos(u) for u in st["units"] if u.get("side") != dside and V._alive(u)]
    if len(d) < 2:
        return None
    live = [(u["x"], u["z"], u["alt"]) for u in st["units"] if V._alive(u) and u.get("alt") is not None
            and u.get("kind") != "ship"]
    return d, a, V.defender_block(tac, d), (live, gd)


def _run(g, s, gd, snap, region):
    """Thread body: twai_village._loader on a shadow state (the first pick's VIL2d save read and the new heights)."""
    V = _V()
    import twai_paths as P
    d, a, block, live = snap
    s2 = {"vil2d": s.get("vil2d"), "vil2g_live": live}
    try:
        V._loader(s2, P.data_path(gd, "twai_karten"), d, a, region, block)
        g["res"] = s2.get("load") if isinstance(s2.get("load"), dict) else {"model": None, "text": "no result"}
    except Exception as ex:  # noqa
        g["res"] = {"model": None, "text": "recheck failed: %s: %s" % (type(ex).__name__, ex)}


def _step(tac, st, s, g):
    ld = s.get("load")
    if g["snap"] is None:                              # first tick after the deployment: the battle start
        g["tick"] = st.get("tick")
        if s.get("model") is not None or (isinstance(ld, dict) and ld.get("model") is not None):
            g["done"] = True                           # a chosen map is never re-picked
            return
        if not s.get("tries") or ld is None:
            g["done"] = True                           # the first pick starts on these positions anyway
            return
        g["snap"] = snapshot(tac, st, s)
        if g["snap"] is None:
            g["done"] = True
            return
    if not isinstance(ld, dict):
        return                                         # the first pick still runs: wait for it
    if not g["run"]:
        if ld.get("model") is not None:
            g["done"] = True                           # the first pick found a map: nothing to recheck
            return
        g["run"] = True
        vf = ld.get("vil2f") if isinstance(ld.get("vil2f"), dict) else {}
        V = _V()
        region = vf.get("region") if vf else (V._region(g["snap"][3][1]) if V.VIL1B_ON else None)
        threading.Thread(target=_run, args=(g, s, g["snap"][3][1], g["snap"], region), daemon=True).start()
        return
    r = g["res"]
    if r is None:
        return                                         # the recheck still runs
    g["done"] = True
    _apply(tac, s, ld, r, g)


def _apply(tac, s, ld, r, g):
    V = _V()
    head = "VIL2i: village map recheck on the positions of the battle start (tick %s)" % g["tick"]
    m = r.get("model")
    if ld.get("model") is not None or s.get("model") is not None:
        cur = ld.get("model") or s.get("model")
        tac.log("%s: the map %s was chosen meanwhile, the recheck (%s) is dropped" % (
            head, V._short(cur), V._short(m) if m is not None else "no map"))
        return
    if m is not None:
        ld["model"], ld["late"], ld["lead"] = m, "battle start", r.get("lead")
        ld["sure"] = "battle start" if r.get("sure") else None
        ld["text"] = "%s, VIL2i: %s" % (ld.get("text", ""), V._short(m))
        extra = "; %s" % r["vil2g"] if r.get("vil2g") else ""
        tac.log("%s: village map picked %s%s%s; the village groups start now (VIL2f watches it)" % (
            head, r.get("text", ""), "" if r.get("sure") else ", not sure", extra))
        return
    vf, nf = ld.get("vil2f"), r.get("vil2f")
    note = ""
    if isinstance(vf, dict) and vf.get("cands") and isinstance(nf, dict) and nf.get("cands") is not None:
        keep = set(c["lay"] for c in nf["cands"])
        left = [c for c in vf["cands"] if c["lay"] in keep]
        if 2 <= len(left) < len(vf["cands"]):
            vf["cands"] = left
            note = ", VIL2f keeps %d layouts (%s)" % (len(left), ", ".join(V._short(c["model"]) for c in left))
    tac.log("%s: still no village map (%s)%s" % (head, r.get("text", ""), note))
