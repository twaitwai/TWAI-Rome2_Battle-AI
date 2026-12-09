"""twai_vilbrief.py - VIL2j: Claude reads the village street net and names its places in the answer, 2026-12-06.
Owner 06.12.: "Claude must know exactly what the street net looks like and answer so that it is clear what he means,
where what should go." Before, a village battle (settlement_unfortified, battle kind siege) gave Claude no map at all:
no village line in the briefing, START PLAN DATA is off for kind siege, and SN3b's STREET NET needs tac.city (walled
cities only; the village model lives in tac._vil1).
- lines(): the VILLAGE MAP block for a full briefing (start, new conversation, VIL2h late map): the first line of
  twai_village.VillageModel.text(), the square, the gaps (compass name, point, width), the knots n<id> and streets
  S<id> / passages L<id> of the game's street net (SN3b names: twai_streetnet.knot_name, twai_streetcav.ename),
  where both armies stand and which gaps lie toward the enemy. No village map (or a fort battle: FORT1 has its own
  text): no block.
- check(): hook twai_tactics.set_directives: the SN3b directive format ("via": [{"knot": ...}] on a move or attack)
  with village names: gap names ("North gap"), "square" (the capture point), knots n<id> (or an SN3b knot name),
  streets S<id> / L<id> (the middle of that street). The via is resolved to points; a move without x, z ends at the
  last one; unknown names reject the directive with the list of names. A named move is a post, not a line move (the
  line rule of set_directives skips it: d["vil2j"]).
- directive(): hooks in the attack and move paths: the unit walks the via points in order (one move group at a time),
  then the plain directive (attack or halt at x, z) follows.
Switch: VIL2J_ON. State: tac._vil2j. Log prefix "VIL2j:". No import of twai_tactics (no cycle)."""
import math

import twai_streetcav as SC
import twai_streetnet as SNN
import twai_streets as STR

VIL2J_ON = True          # owner 06.12. asked for it
VIL2J_PIKE_ON = True     # owner 07.12.: in a village Claude may send pikes (and hoplites) to a named place (move only)
VIL2J_KNOTS_MAX = 14     # knots listed in the block
VIL2J_EDGES_MAX = 16     # streets and passages listed in the block
VIL2J_TOWARD_N = 3       # gaps named "toward the enemy"
VIL2J_HALT_M = 12.0      # a via point counts as reached this close (SN3b SN_HALT_M)
VIL2J_DANGER_M = 200.0   # a walk runs with an enemy this close (as the plain move directive)
DIR8 = ("north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest")


def _V():
    import twai_village
    return twai_village


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _mem(tac):
    return tac.__dict__.setdefault("_vil2j", {"said": set(), "via": {}})


def _say(tac, key, text):
    m = _mem(tac)
    if key not in m["said"]:
        m["said"].add(key)
        tac.log(text)


def model(tac):
    """The village model when VIL2j acts: switch on, a village battle (no fort), the map known; else None."""
    if not VIL2J_ON:
        return None
    try:
        V = _V()
        if not V.village(tac):
            return None
        import twai_fort as FT
        if FT.fort(tac) is not None:
            return None        # FORT1 sends its own map text
        import twai_vilreplan as VRP
        m = VRP.vil_model(tac)
        return m if getattr(m, "nodes", None) else None
    except Exception:  # noqa
        return None


# ---------------------------------------------------------------- names

def _dir(m, p):
    k = int(round(math.degrees(math.atan2(p[0] - m.plaza[0], p[1] - m.plaza[1])) / 45.0)) % 8
    return DIR8[k]


def _knot_label(m, i):
    """Name of knot i in the block: its gap name, "square" (the knot at the capture point) or n<id>."""
    for g in m.gaps:
        if i in g["nodes"]:
            return g["name"]
    if m.node_at(m.plaza[0], m.plaza[1]) == i:
        return "square"
    return "n%d" % i


def _mid(m, e):
    """Middle of street e (on its line when it has one)."""
    ln = e.get("line") or []
    if len(ln) >= 2:
        segs = [(_d(ln[k], ln[k + 1]), ln[k], ln[k + 1]) for k in range(len(ln) - 1)]
        half, run = sum(s[0] for s in segs) / 2.0, 0.0
        for L, a, b in segs:
            if run + L >= half and L > 0:
                f = (half - run) / L
                return (a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1]))
            run += L
    if e.get("pt"):
        return tuple(e["pt"])
    a, b = m.nodes[e["a"]]["c"], m.nodes[e["b"]]["c"]
    return ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)


def places(m):
    """{lower name: (name, (x, z))}: gaps, square, knots n<id>, streets S<id> / L<id>."""
    out = {}
    for g in m.gaps:
        out[g["name"].lower()] = (g["name"], (float(g["pt"][0]), float(g["pt"][1])))
    out["square"] = ("square", (float(m.plaza[0]), float(m.plaza[1])))
    for i, n in m.nodes.items():
        out["n%d" % i] = ("n%d" % i, (float(n["c"][0]), float(n["c"][1])))
    for e in STR.edges(m):
        nm = SC.ename(e)
        out[nm.lower()] = (nm, _mid(m, e))
    return out


def point(m, k):
    """(name, (x, z)) of a village place given as a name, {"knot": name}, a knot id or {x, z}; None if unknown."""
    if isinstance(k, dict):
        if k.get("knot") is not None:
            return point(m, k["knot"])
        if k.get("x") is None or k.get("z") is None:
            return None
        return ("(%.0f,%.0f)" % (float(k["x"]), float(k["z"])), (float(k["x"]), float(k["z"])))
    if isinstance(k, bool):
        return None
    s = ("n%d" % int(k)) if isinstance(k, (int, float)) else str(k).strip()
    if s.isdigit():
        s = "n" + s
    hit = places(m).get(s.lower())
    if hit:
        return hit
    i = SNN.resolve(m, s)          # an SN3b knot name ("100 m west")
    if i is not None and i in m.nodes:
        return ("n%d" % i, (float(m.nodes[i]["c"][0]), float(m.nodes[i]["c"][1])))
    return None


# ---------------------------------------------------------------- briefing block

def _where(m, p):
    ins = m.is_inside(p[0], p[1])
    dp = _d(p, m.plaza)
    if dp <= max(40.0, (m.plaza_r or 0) + 20):
        return "at the square"
    w = {True: "in the village, ", False: "outside, ", None: ""}[ins]
    return "%s%d m %s of the square" % (w, int(round(dp / 10.0) * 10), _dir(m, p))


def _centre(us):
    if not us:
        return None
    return (sum(u["x"] for u in us) / len(us), sum(u["z"] for u in us) / len(us))


def lines(tac, st):
    """The VILLAGE MAP block (list of lines) or [] (switch off, no village, no map)."""
    m = model(tac)
    if m is None:
        return []
    try:
        L = [m.text().split("\n")[0] + " North is high z, east is high x. (VIL2j)"]
        pn = m.node_at(m.plaza[0], m.plaza[1])
        L.append(" Square = the capture point, name \"square\", at (%d,%d)%s%s. Houses are closed: units walk only "
                 "along the streets and through the gaps." % (
                     round(m.plaza[0]), round(m.plaza[1]), (", radius %d m" % m.plaza_r) if m.plaza_r else "",
                     (", street knot n%d" % pn) if pn is not None else ""))
        L.append(" Gaps (the only ways in): " + "; ".join(
            "%s (%d,%d) %d m wide, %d m from the square%s" % (
                g["name"], round(g["pt"][0]), round(g["pt"][1]), round(g["width"]), round(g["dist"]),
                (" (knot%s %s)" % ("s" if len(g["nodes"]) > 1 else "", ", ".join("n%d" % i for i in g["nodes"])))
                if g["nodes"] else "") for g in m.gaps) + ".")
        gapn = {i for g in m.gaps for i in g["nodes"]}
        ks = sorted((i for i in m.nodes if i not in gapn and i != pn), key=lambda i: _d(m.nodes[i]["c"], m.plaza))
        L.append(" Knots: " + "; ".join("n%d (%d,%d) %s" % (i, round(m.nodes[i]["c"][0]), round(m.nodes[i]["c"][1]),
                                                            SNN.knot_name(m, i)) for i in ks[:VIL2J_KNOTS_MAX]) + ".")
        es = sorted(STR.edges(m), key=lambda e: _d(_mid(m, e), m.plaza))
        L.append(" Streets S / passages L (from-to, length, width): " + "; ".join(
            "%s %s-%s %d m%s" % (SC.ename(e), _knot_label(m, e["a"]), _knot_label(m, e["b"]), round(e.get("len") or 0),
                                 (", %d m wide" % round(e["width"])) if e.get("width") else "")
            for e in es[:VIL2J_EDGES_MAX]) + ".")
        own = [u for u in tac.own(st) if u.get("kind") != "ship"]
        foes = [e for e in tac.foes(st) if e.get("visible") is not False and e.get("kind") != "ship"]
        co, cf = _centre(own), _centre(foes)
        if co:
            L.append(" Your army: %d units, centre (%d,%d) %s." % (len(own), round(co[0]), round(co[1]), _where(m, co)))
        L.append((" Enemy: %d units seen, centre (%d,%d) %s." % (len(foes), round(cf[0]), round(cf[1]), _where(m, cf)))
                 if cf else " Enemy: none seen yet.")
        defend = (tac.battle or {}).get("ai") == "defender"
        ref = cf if defend else co
        if ref and m.gaps:
            near = sorted(m.gaps, key=lambda g: _d(g["pt"], ref))[:VIL2J_TOWARD_N]
            L.append(" Gaps toward the enemy (nearest %s): %s." % (
                "his army" if defend else "your army, your ways in",
                ", ".join("%s %d m" % (g["name"], round(_d(g["pt"], ref))) for g in near)))
        L.append(" Name these places in your answer: \"via\": [{\"knot\": \"North gap\"}] on a move or attack (gap "
                 "names, \"square\", knots n<id>, streets S<id>/L<id> = the middle of that street), walked in this "
                 "order; a move without x, z ends at the last one. Hold a gap, block a street or take the square = "
                 "a move there; attack through a gap = an attack with \"via\" over that gap.")
        _say(tac, "block", "VIL2j: village map block sent (%s, %d gaps, %d knots, %d streets)" % (
            m.tile.split("/")[-1], len(m.gaps), len(m.nodes), len(STR.edges(m))))
        return L
    except Exception as ex:  # noqa  (never break the briefing)
        _say(tac, "err", "VIL2j error: block failed: %r" % (ex,))
        return []


# ---------------------------------------------------------------- directives

def check(tac, items, st, warn):
    """Hook twai_tactics.set_directives: via with village names -> points (d["vil2j"] = True); unknown: rejected."""
    m = model(tac)
    if m is None:
        return items
    out = []
    for d in items:
        if not isinstance(d, dict) or not d.get("via"):
            out.append(d)
            continue
        uid, a, d2 = d.get("unit"), d.get("action"), dict(d)
        if a not in ("attack", "move"):
            warn.append("Directive %s %s: via only on attack or move, ignored" % (uid, a))
            d2.pop("via", None)
            out.append(d2)
            continue
        via = d["via"] if isinstance(d["via"], list) else [d["via"]]
        pts = [point(m, k) for k in via]
        bad = [k for k, p in zip(via, pts) if p is None]
        if bad:
            msg = "Directive rejected (village map): %s %s via %s: unknown place %s. Places: %s" % (
                uid, a, via, ", ".join(str(k) for k in bad), ", ".join(
                    [g["name"] for g in m.gaps] + ["square"] + ["n%d" % i for i in sorted(m.nodes)]
                    + [SC.ename(e) for e in STR.edges(m)]))
            warn.append(msg)
            tac.log("VIL2j: " + msg)
            continue
        d2["via"] = [{"x": p[1][0], "z": p[1][1], "knot": p[0]} for p in pts]
        d2["vil2j"] = True
        if a == "move" and (d2.get("x") is None or d2.get("z") is None):
            d2["x"], d2["z"] = d2["via"][-1]["x"], d2["via"][-1]["z"]
        tac.log("VIL2j: %s %s %svia %s" % (uid, a, (d.get("target") + " ") if d.get("target") else "",
                                            " > ".join("%s (%.0f,%.0f)" % (p[0], p[1][0], p[1][1]) for p in pts)))
        out.append(d2)
    return out


def pike_post(tac, uid):
    """Owner 07.12.: True when uid's Claude directive is a village move with named places (d["vil2j"]): PKW1/PHX1 let
    it through (hold or block a gap); an attack directive for pikes stays dropped as before."""
    try:
        d = (getattr(tac, "directives", None) or {}).get(uid) or {}
        d = d[0] if isinstance(d, tuple) else d   # tac.directives: uid -> (directive, valid until, issued)
        return bool(VIL2J_ON and VIL2J_PIKE_ON and d.get("vil2j") and d.get("action") == "move")
    except Exception:  # noqa
        return False


def directive(tac, st, u, d, foes):
    """Hook of the attack and move paths: a move group to the next via point not reached yet, None when all are
    reached (the plain directive follows: attack, or the move to x, z)."""
    try:
        if not VIL2J_ON or not d.get("vil2j") or not d.get("via"):
            return None
        uid = u["id"]
        issued = (getattr(tac, "directives", {}).get(uid) or (None, None, None))[2]
        rec = _mem(tac)["via"].get(uid)
        if rec is None or rec[0] != issued:
            rec = _mem(tac)["via"][uid] = [issued, 0]
        via, p = d["via"], (u["x"], u["z"])
        while rec[1] < len(via) and _d(p, (via[rec[1]]["x"], via[rec[1]]["z"])) <= VIL2J_HALT_M:
            rec[1] += 1
        if rec[1] >= len(via):
            return None
        v = via[rec[1]]
        danger = any(_d((e["x"], e["z"]), p) < VIL2J_DANGER_M for e in foes)
        tac.notes[uid] = "Directive: walks via %s (%.0f, %.0f), %d of %d (VIL2j)" % (
            v.get("knot"), v["x"], v["z"], rec[1] + 1, len(via))
        return {"name": "Claude: %s" % uid, "units": [uid], "task": "move", "to": [v["x"], v["z"]], "shape": "free",
                "positions": [{"unit": uid, "x": v["x"], "z": v["z"]}],
                "run": bool(danger or _d(p, (v["x"], v["z"])) < 120)}
    except Exception as ex:  # noqa
        _say(tac, "derr", "VIL2j error: walk failed: %r" % (ex,))
        return None
