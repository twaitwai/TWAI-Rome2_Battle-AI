"""twai_cityshrink.py - SHR1 (owner 07.12., session 20261207_011840 battle 1, Brundisium greek_port_a, AI defends): a
weaker city defence shrinks to the street mouths of the square (victory point) once the walls fall.

Owner: "When defending a settlement or city: the worse the overall power ratio, the more the army should fall back
close to the victory point once the walls fall or the gates are taken and the block there starts to waver. It should
fight where as few units as possible can come into its back. That applies when it has fewer units and the power ratio
is under 0.8. Then simply block the few streets that are left and lead to the victory point (often only 2), and try to
hold there." In battle 1 the walls fell at 01:32:44 (West gate broken, 3 enemy foot inside, the gate block A1.4 broke 3
s before); SG1 city.7 kept "the first choke point still holds" until the end against 6000 enemy men inside.

Part of SG1 city.7 (twai_citywall2), not a parallel rule:
- Trigger (in choke_falls, only when the old Z13z9 walls-lost reason exists: wall units broke or a gate is broken with
  enemy foot inside): own MELEE units (foot and cavalry on the field, not routing; missiles and artillery left out,
  fix 07.12.: only melee units block a mouth) fewer than the enemy's melee units AND the power ratio own / enemy
  (twai_verdict power: value per man x men, routing units left out) under SHR1_RATIO AND a melee foot unit of the
  defence inside on the ground wavers (H1 level 4 wavering or 5 broken, or routing).
- Then the walls are lost at once (no "first choke point holds"), the Z13z9 fall back goes straight to the square
  (to_square, as after the city.7 walk round), and SG1 places the melee foot on the street mouths of the square: the
  streets of the street net that end on the square knot (twai_streets; greek_port_a: 2). Enemy power per mouth: the
  enemies inside whose shortest street way to the square ends through it. More mouths than melee units: the mouths
  with the most enemy power. Each mouth gets one holder, the others go where the enemy power per holder is highest;
  sticky (a holder keeps its mouth while it lives).
- A mouth holder stands at the narrow point of its street (the edge's "pt", else SHR1_MOUTH_M out of the square knot),
  side by side across the street, facing out; it attacks a ground enemy within SHR1_ENGAGE_M of its slot (SG1 last
  stand distance). Not moved: the Z13z9 rearguard while it holds, units in melee on the wall, Claude's directives.
Hooks in twai_citywall2: choke_falls (trigger), to_square, groups (mouth holders through twai_arbclaim.take, group
names "SG1 mouth A1.x", the SG1 claim row). Switch SHR1_ON. Log prefix "SHR1:". Memory tac._shr1. Never raises (old
SG1 on any error). No import of twai_tactics."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import twai_spearblock as SPR   # SPR1: a spear mouth holder holds its slot, no charge

SHR1_ON = True            # switch SHR1 (owner 17.11.: new switches default ON; only better: see test_twai_shr1)
SHR1_RATIO = 0.8          # owner value: power ratio own / enemy under this
SHR1_WAVER = 4            # H1 level: 4 wavering, 5 broken
SHR1_MOUTH_M = 40.0       # TWAI guess: mouth point this far out of the square knot when a street has no narrow point
SHR1_MOUTH_MAX_M = 90.0   # TWAI guess: a narrow point farther than this from the square is not the mouth
SHR1_ENGAGE_M = 40.0      # SG1_LAST_M: a holder attacks ground enemies this near its slot
SHR1_SLOT_M = 25.0        # twai_streets.SN_UNIT_W: one unit fights across this much street width
SHR1_AT_M = 8.0           # a holder this near its slot halts there
LBL = "SHR1: "


from twai_unitq import dist_pt as _d


from twai_unitq import xz_pos as _p


def mem(tac):
    m = getattr(tac, "_shr1", None)
    if m is None:
        m = tac._shr1 = {"on": False, "mouths": None, "hold": {}, "said": {}, "err": False}
    return m


def _err(tac, where, e):
    m = mem(tac)
    if not m["err"]:
        m["err"] = True
        tac.log(LBL + "error in %s: %s: %s (old SG1)" % (where, type(e).__name__, e))


def _say(tac, key, text):
    m = mem(tac)
    if m["said"].get(key) != text:
        m["said"][key] = text
        tac.log(LBL + text)


def _melee(tac, u):
    """Melee foot or cavalry (the general too): missiles and artillery cannot block a street mouth."""
    import twai_verdict as VD
    try:
        r = tac.db.role_of(u)
    except Exception:  # noqa: BLE001
        r = (tac.db.get(u.get("type")) or {}).get("role") or ""
    return u.get("kind") not in ("ranged", "artillery") and r not in VD.RANGED_ROLES


def _field(tac, st, side):
    return [u for u in st["units"] if u.get("side") == side and u.get("kind") != "ship" and (u.get("men") or 0) > 0
            and not u.get("routing") and _melee(tac, u)]


def numbers(tac, st):
    """(own melee units, enemy melee units, power ratio own / enemy) on the field now, routing units left out. The
    unit counts leave out missiles and artillery on both sides (SHR1 fix 07.12.: only melee units block a mouth, the
    owner's "fewer units" means too few to block everything); the power ratio counts every unit (twai_verdict)."""
    import twai_verdict as VD
    ind = VD.Verdict().measure(tac, st)
    fo = ind["foe"]["power"]
    return len(_field(tac, st, "A")), len(_field(tac, st, "E")), (ind["own"]["power"] / fo if fo > 0 else 99.0)


def wavers(tac, st):
    """Own melee foot of the defence inside on the ground that wavers (H1 level >= SHR1_WAVER) or routs."""
    import twai_citywall2 as CW
    h1, c, out = getattr(tac, "h1", None), tac.city, []
    for u in st["units"]:
        if u.get("side") != "A" or (u.get("men") or 0) <= 0 or not CW.fighter(tac, u):
            continue
        if tac.elevated(u) is True or c.is_inside(u["x"], u["z"]) is not True:
            continue
        lv = h1.level(u["id"]) if h1 is not None else None
        if u.get("routing") or (lv is not None and lv >= SHR1_WAVER):
            out.append(u["id"])
    return sorted(out)


def trigger(tac, st, foes, why):
    """Hook choke_falls: the new walls-lost reason when the army shrinks to the square, else None (old city.7)."""
    try:
        m = mem(tac)
        if m["on"]:
            return why + "; SHR1 shrink to the square mouths"
        own, foe, r = numbers(tac, st)
        if not (own < foe and r < SHR1_RATIO):
            return None
        w = wavers(tac, st)
        if not w:
            return None
        m["on"] = True
        tac.log(LBL + "the walls fell (%s), %s wavers; %d against %d melee units, power ratio %.2f (under %.1f): every block "
                "falls back to the street mouths of the square (victory point) and holds there" % (
                    why, ", ".join(w), own, foe, r, SHR1_RATIO))
        return why + "; SHR1 shrink to the square mouths"
    except Exception as e:  # noqa: BLE001
        _err(tac, "trigger", e)
        return None


def to_square(tac):
    """Hook fallback_line (through citywall2.to_square): True after a shrink."""
    return bool(mem(tac)["on"])


def _sq_node(tac, c=None):
    import twai_streets as STR
    c = c if c is not None else tac.city
    return c.node_at(c.plaza[0], c.plaza[1], near_m=STR.SN_NODE_NEAR_M)


def mouths(tac, st, foes, c=None):
    """[{"e": edge id, "n": outer knot, "pt", "face", "w", "pow"}] of the streets that end on the square knot. c: the
    street net (default tac.city; VIL4e passes its village model with foes [])."""
    import twai_forecast as FC
    import twai_streetcav as SC
    import twai_streets as STR
    c = c if c is not None else tac.city
    n0 = _sq_node(tac, c)
    if n0 is None:
        return []
    out = {}
    for e in STR.edges(c):
        if n0 not in (e["a"], e["b"]) or e["a"] == e["b"]:
            continue
        n = e["b"] if e["a"] == n0 else e["a"]
        oc, sc = tuple(c.nodes[n]["c"]), tuple(c.nodes[n0]["c"])
        pt = tuple(e["pt"]) if e.get("pt") and _d(e["pt"], c.plaza) <= SHR1_MOUTH_MAX_M else None
        if pt is None:
            L = max(1.0, _d(sc, oc))
            k = min(SHR1_MOUTH_M, L / 2.0) / L
            pt = (sc[0] + (oc[0] - sc[0]) * k, sc[1] + (oc[1] - sc[1]) * k)
        out[e["id"]] = {"e": e["id"], "n": n, "pt": pt, "face": oc, "w": float(e.get("width") or 30.0), "pow": 0.0}
    for f in foes:
        if TRIP.rt(f, "T01-068", "twai_cityshrink.mouths") or not tac.foe_in(f):
            continue
        src = SC._src(c, _p(f))[1]
        r = STR.path(c, src, n0) if src else None
        if r and r[1] and r[1][-1]["id"] in out:
            out[r[1][-1]["id"]]["pow"] += FC.power(tac, [f])
    return sorted(out.values(), key=lambda x: (-x["pow"], x["e"]))


def _plan(tac, st, foes, units):
    """Sticky holder -> mouth assignment; logs the plan when it changes."""
    m = mem(tac)
    ms = mouths(tac, st, foes)
    if not ms:
        return {}, {}
    by_e = {x["e"]: x for x in ms}
    if len(ms) > len(units):
        keep = {x["e"] for x in ms[:max(1, len(units))]}
        by_e = {k: v for k, v in by_e.items() if k in keep}
    hold = {uid: e for uid, e in m["hold"].items() if e in by_e and any(u["id"] == uid for u in units)}
    free = [u for u in sorted(units, key=lambda x: x["id"]) if u["id"] not in hold]
    for x in sorted(by_e.values(), key=lambda x: (-x["pow"], x["e"])):   # every mouth one holder, nearest first
        if free and not any(e == x["e"] for e in hold.values()):
            u = min(free, key=lambda v: (_d(_p(v), x["pt"]), v["id"]))
            hold[u["id"]] = x["e"]
            free.remove(u)
    for u in free:                                                       # the rest: most enemy power per holder
        x = max(by_e.values(), key=lambda x: (x["pow"] / (1 + sum(1 for e in hold.values() if e == x["e"])), -x["e"]))
        hold[u["id"]] = x["e"]
    m["hold"] = hold
    _say(tac, "plan", "mouths of the square: %s" % "; ".join(
        "n%d at (%.0f, %.0f), enemy power %.0f: %s" % (x["n"], x["pt"][0], x["pt"][1], x["pow"], ", ".join(
            sorted(uid for uid, e in hold.items() if e == x["e"])) or "none") for x in
        sorted(by_e.values(), key=lambda x: x["e"])))
    return hold, by_e


def groups(tac, st, foes, groups, used):
    """Hook citywall2.groups (after the Z13z9 fall back override): the mouth holders."""
    try:
        m = mem(tac)
        fb = getattr(tac, "fb", None)
        if not m["on"] or fb is None:
            return
        import twai_arbclaim as ARB
        import twai_citywall2 as CW
        now, rear = st["tick"], fb.get("rear")
        units = [u for u in tac.own(st) if CW.fighter(tac, u) and not TRIP.rt(u, "T01-069", "twai_cityshrink.groups") and u["id"] != rear
                 and not CW._directed(tac, u["id"], now)
                 and not (tac.elevated(u) is True and foes and tac.contacts(u, foes))]
        hold, by_e = _plan(tac, st, foes, units)
        ground = [e for e in foes if not TRIP.rt(e, "T01-070", "twai_cityshrink.groups") and tac.foe_in(e) and not tac.foe_on_wall(e)]
        for e_id in by_e:
            x = by_e[e_id]
            hs = sorted(uid for uid, e in hold.items() if e == e_id)
            dx, dz = x["face"][0] - x["pt"][0], x["face"][1] - x["pt"][1]
            L = max(1e-6, math.hypot(dx, dz))
            lat = (-dz / L, dx / L)
            gap = min(SHR1_SLOT_M, max(8.0, x["w"] / max(1, len(hs))))
            for k, uid in enumerate(hs):
                u = st["by_id"].get(uid)
                if u is None:
                    continue
                off = (k - (len(hs) - 1) / 2.0) * gap
                slot = (x["pt"][0] + lat[0] * off, x["pt"][1] + lat[1] * off)
                near = [f for f in ground if _d(_p(f), slot) <= SHR1_ENGAGE_M]
                name = "SG1 mouth %s" % uid
                if near:
                    f = min(near, key=lambda v: (_d(_p(v), _p(u)), v["id"]))
                    g = {"name": name, "units": [], "task": "attack", "target": f["id"], "on_target_lost": "halt"}
                    g = SPR.fix(tac, st, u, g, slot, "street mouth")   # SPR1: a spear holds the mouth
                    why = "SHR1: holds the mouth to n%d, attacks %s" % (x["n"], f["id"])
                elif _d(_p(u), slot) <= SHR1_AT_M:
                    g = {"name": name, "units": [], "task": "halt", "face": [x["face"][0], x["face"][1]]}
                    why = "SHR1: holds the mouth to n%d at (%.0f, %.0f)" % (x["n"], slot[0], slot[1])
                else:
                    g = {"name": name, "units": [], "task": "move", "to": [slot[0], slot[1]], "shape": "free",
                         "positions": [{"unit": uid, "x": slot[0], "z": slot[1]}], "run": True,
                         "face": [x["face"][0], x["face"][1]], "engage_within_m": 25}
                    why = "SHR1: to the mouth to n%d at (%.0f, %.0f)" % (x["n"], slot[0], slot[1])
                if ARB.take(tac, groups, uid, g, "SG1", why, now) is not None:
                    tac.notes[uid] = why
                    used.add(uid)
    except Exception as e:  # noqa: BLE001
        _err(tac, "groups", e)
