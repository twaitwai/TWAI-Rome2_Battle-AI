"""twai_streetnet.py - package SN3b (Claude reads and uses the street network), 2026-11-12. Owner 12.11.: "the tactician
AND Claude should understand street networks and use them". Session 20261112_190916 battle 2 (Brundisium): Claude saw the
city only as text, could not name a street way, and its directive "A1.2 attack E1.5" (19:33:00) was silently replaced by
the fall back order (twai_tactics.fallback_override takes every own unit).
- text(): the street net for the briefing (siege and settlement with a city model): named knots, the most relevant streets
  and passages, where the fights are, and cavalry routes of the SN3a planner (twai_streetcav.plan_route).
- check(): directives with "via" (knot ids or names, e.g. ["n23", "n40", "n20"]) or "route": "auto": the knots are resolved
  (unknown ones: the directive is rejected with a note back to Claude); siege attack gets RT's {x, z} via (twai_route).
- directive(): siege defence: the unit walks the knots one by one (twai_route.Walker), then attacks from the side it
  arrived at (attack) or halts at the last knot (move). "route": "auto": SN3a's planner picks the way.
- keep() / restore(): Claude's groups survive fallback_override; a reason that still acts (NR1 melee gate, rearguard) is
  logged instead of silently dropping the directive.
- adapt_prompt() / adapt_schema(): prompt note and schema (knot strings in via, route auto), only with the switch on.
Switch: twai_tactics.STREETNET_ON (read at call time). No import of twai_tactics (no cycle)."""
import sys

import twai_cavroute as CR
import twai_route as RT
import twai_streetcav as SC
import twai_streets as STR
from twai_unitq import say_once_m as _say_once_m   # P2b B say

SN_KNOTS_MAX = 14       # knots named in the briefing
SN_EDGES_MAX = 12       # streets and passages in the briefing
SN_FIGHTS_MAX = 6       # fights in the briefing
SN_ROUTES_MAX = 4       # cavalry route suggestions in the briefing
SN_HALT_M = 12.0        # a move over knots ends (halt) this close to its last point
PROMPT_NOTE = (
    "STREET NET (sieges and towns): the briefing names the street knots (n35 square, n20 West gate inside, ...) and the "
    "streets S<id> / narrow passages L<id> between them. Units walk only along the streets; a plain order takes the "
    "SHORTEST way, straight into the enemy front. A directive (attack or move) may carry \"via\": [{\"knot\": \"n23\"}, "
    "{\"knot\": \"n40\"}, {\"knot\": \"n20\"}] = knots to walk in this order (the engine orders one short stretch after the other, then attacks the target "
    "from the side it arrived at, or halts at the last knot for a move), or \"route\": \"auto\" on an attack (the engine "
    "picks the street way into the rear). Cavalry in a town: ride around through side streets and hit pinned enemies in "
    "the rear, then pull out along the street and charge again. Never ride into free spears or through a street they hold.")
dist, pos = STR.dist, STR.pos


def on():
    return bool(getattr(sys.modules.get("twai_tactics"), "STREETNET_ON", False))


def _mem(tac):
    if getattr(tac, "_streetnet", None) is None:
        tac._streetnet = {"rec": {}, "walker": RT.Walker(), "bad": {}, "said": set()}
    return tac._streetnet


def _say(tac, key, text):
    _say_once_m(tac, _mem(tac), key, text)


# ---------------------------------------------------------------- knots by name

def knot_name(c, i):
    """Short name of knot i: square, West gate inside, 80 m north (of the square)."""
    n = c.nodes[i]
    if getattr(c, "plaza", None) is not None and c.node_at(c.plaza[0], c.plaza[1]) == i:
        return "square"
    p = c.place_of(n["c"][0], n["c"][1])
    if p.startswith("at the ") and " gate" in p:
        return p[7:].replace(", ", " ").replace(" on the wall", "")
    if p == "at the square":
        return "at the square"
    return p.replace("in the city, ", "").replace("in front of the city, ", "outside ").replace(" of the square", "")


def resolve(c, k):
    """Node id for a knot given as "n23", "23", 23, a knot name ("square", "West gate inside"), {"knot": ..} or {x, z}."""
    nodes = getattr(c, "nodes", None) or {}
    if isinstance(k, dict):
        if k.get("knot") is not None:
            return resolve(c, k["knot"])
        if k.get("x") is None or k.get("z") is None:
            return None
        return c.node_at(float(k["x"]), float(k["z"]), near_m=RT.RT_VIA_NEAR_M)
    if isinstance(k, (int, float)) and not isinstance(k, bool):
        return int(k) if int(k) in nodes else None
    s = str(k).strip()
    t = s[1:] if s[:1] in ("n", "N") else s
    if t.isdigit():
        return int(t) if int(t) in nodes else None
    low = s.lower()
    return next((i for i in sorted(nodes) if knot_name(c, i).lower() == low), None)


# ---------------------------------------------------------------- briefing text

def fights(tac, st):
    """[(enemy, [own pinners])]: enemy units on the ground that own foot fights (within SN contact range)."""
    own = tac.own(st)
    out = []
    for e in st["units"]:
        if e["side"] != "E" or not SC._alive(e) or e.get("kind") == "ship" or tac.elevated(e) is True:
            continue
        ps = sorted(SC.pinners(tac, own, e), key=lambda a: dist(pos(a), pos(e)))
        if ps:
            out.append((e, ps))
    return out


def routes(tac, st):
    """Cavalry route suggestions of the SN3a planner: [(uid, route, target, pinner)] or (uid, None, target, "rides")."""
    c, own = tac.city, tac.own(st)
    if getattr(c, "is_inside", None) is None:
        return []
    rec = (getattr(tac, "_streetcav", None) or {}).get("rec") or {}
    tg, out = None, []
    for u in sorted(own, key=lambda x: x["id"]):
        if (tac.is_general(u) or not SC._alive(u) or tac.eff_role(u) not in SC.RIDER_ROLES
                or c.is_inside(u["x"], u["z"]) is not True or tac.elevated(u) is True):
            continue
        if u["id"] in rec and rec[u["id"]].get("tid"):
            out.append((u["id"], None, rec[u["id"]]["tid"], "rides"))
            continue
        tg = SC.targets(tac, st, own) if tg is None else tg
        for e, p in tg[:SC.SC_TRY_N]:
            rt, _why = SC.plan_route(tac, st, u, e, p)
            if rt is not None:
                out.append((u["id"], rt, e["id"], p["id"]))
                break
        if len(out) >= SN_ROUTES_MAX:
            break
    return out


def text(tac, st):
    """Street net for Claude's briefing (siege and settlement with a city model), at most ~10 lines; "" otherwise."""
    try:
        c = getattr(tac, "city", None)
        if not getattr(c, "nodes", None) or (getattr(tac, "battle", None) or {}).get("kind") not in ("siege", "settlement"):
            return ""
        att = bool(getattr(tac, "siege_att", lambda: False)())
        fs = fights(tac, st)[:SN_FIGHTS_MAX]
        rs = routes(tac, st)
        hot = [pos(e) for e, _p in fs] + [pos(u) for u in tac.own(st)] + [tuple(c.plaza)]
        want = [c.node_at(c.plaza[0], c.plaza[1])] + [STR.locate(c, pos(e)) for e, _p in fs]
        want = [k[1] if isinstance(k, tuple) and k[0] == "n" else k for k in want]
        for _u, rt, _t, _p in rs:
            want += list(rt["nodes"]) if rt else []
        rank = sorted(c.nodes, key=lambda i: min(dist(c.nodes[i]["c"], p) for p in hot))
        ks = []
        for i in [k for k in want if isinstance(k, int)] + rank:
            if i in c.nodes and i not in ks:
                ks.append(i)
        L = ["STREET NET (the game's own layout; units walk only along it). Knots: " + "; ".join(
            "n%d %s (%.0f,%.0f)" % (i, knot_name(c, i), c.nodes[i]["c"][0], c.nodes[i]["c"][1])
            for i in ks[:SN_KNOTS_MAX]) + "."]
        if not att:                            # siege attack: twai_route.text lists every street already
            on_rt = {n for _u, rt, _t, _p in rs if rt for n in rt["edges"]}
            es = sorted(STR.edges(c), key=lambda e: (SC.ename(e) not in on_rt, min(STR.edge_dist(e, p) for p in hot)))
            L.append(" Streets S / passages L (length, width): " + "; ".join("%s n%d-n%d %.0f m%s" % (
                SC.ename(e), e["a"], e["b"], e["len"], (", %.0f m wide" % e["width"]) if e.get("width") else "")
                for e in es[:SN_EDGES_MAX]) + ".")
        if fs:
            L.append(" Fights: " + "; ".join("%s vs %s at %s" % (e["id"], ", ".join(a["id"] for a in ps[:2]),
                                                                 SC.place(c, pos(e))) for e, ps in fs) + ".")
        if rs:
            L.append(" Cavalry routes (street cavalry planner): " + "; ".join(
                ("%s rides now into the rear of %s" % (uid, t)) if rt is None else
                "%s: %s, %.0f m, ~%.0f s, into the rear of %s (fights %s)" % (uid, rt["names"], rt["L"], rt["ride_s"], t, p)
                for uid, rt, t, p in rs) + ".")
        L.append(" Order a street way with \"via\": [{\"knot\": \"n23\"}, {\"knot\": \"n40\"}] (knot ids or names) on attack or move, or "
                 "\"route\": \"auto\" on an attack.")
        return "\n".join(L)
    except Exception as ex:  # noqa  (never break the briefing)
        return "(street net text failed: %r)" % (ex,)


# ---------------------------------------------------------------- directives

def check(tac, items, st, warn):
    """Hook twai_tactics.set_directives (siege): via knots resolved ({x, z, knot}), unknown knots rejected with a note;
    move without x, z goes to the last knot; siege attack: route auto = attack_from rear (twai_route finds the way)."""
    c, out = getattr(tac, "city", None), []
    for d in items:
        if not isinstance(d, dict) or not (d.get("via") or d.get("route")):
            out.append(d)
            continue
        uid, a, d2 = d.get("unit"), d.get("action"), dict(d)
        if a not in ("attack", "move") or not getattr(c, "nodes", None):
            warn.append("Directive %s %s: via / route only on attack or move in a town with a street net, ignored" % (uid, a))
            d2.pop("via", None), d2.pop("route", None)
            out.append(d2)
            continue
        via = d.get("via") or []
        ids = [resolve(c, k) for k in via]
        bad = [k for k, i in zip(via, ids) if i is None]
        if bad:
            msg = "Directive rejected (street net): %s %s via %s: unknown knot %s. Knots: %s" % (
                uid, a, via, ", ".join(str(k) for k in bad), ", ".join("n%d" % i for i in sorted(c.nodes)))
            warn.append(msg)
            tac.log(msg)
            continue
        if via:
            d2["via"] = [{"x": c.nodes[i]["c"][0], "z": c.nodes[i]["c"][1], "knot": "n%d" % i} for i in ids]
        if a == "move" and (d2.get("x") is None or d2.get("z") is None):
            if not via:
                warn.append("Directive %s move with route but without via or x, z: discarded" % uid)
                continue
            d2["x"], d2["z"] = d2["via"][-1]["x"], d2["via"][-1]["z"]
        if d.get("route") is not None and (a != "attack" or d.get("route") != "auto"):
            warn.append("Directive %s: route %r works only as \"auto\" on an attack, ignored" % (uid, d.get("route")))
            d2.pop("route", None)
        if d2.get("route") == "auto" and tac.siege_att() and not d2.get("attack_from"):
            d2["attack_from"] = "rear"
        out.append(d2)
    return out


def _path(tac, st, u, t, ids):
    """Street way of u over the knots ids: (edges, src) or (None, why)."""
    c = tac.city
    _k, src = SC._src(c, pos(u))
    if not src:
        return None, None, "the unit is not on the street net"
    avoid = set()
    if t is not None:
        bad, mine, _x = SC.closed(tac, st, t)
        avoid = set(bad) | set(mine)
    es, cur = [], src
    for n in ids:
        if cur.get(n) == 0.0:
            continue
        r = STR.path(c, cur, n, avoid) or STR.path(c, cur, n)
        if r is None:
            return None, None, "no street way to n%d" % n
        es, cur = es + r[1], {n: 0.0}
    return es, src, ""


def plan(tac, st, u, d, t):
    """Knots for Claude's directive: (knots, names, why). Attack: knots end before the target's area (as SN3a); move: at
    the last knot (and its x, z)."""
    c = tac.city
    if d.get("route") == "auto" and not d.get("via"):
        ps = SC.pinners(tac, tac.own(st), t)
        rt, why = SC.plan_route(tac, st, u, t, min(ps, key=lambda a: dist(pos(a), pos(t))) if ps else None)
        CR.note(tac, u["id"], t, rt, "Street net")
        return (rt["knots"], rt["names"], "") if rt else (None, None, why)
    ids = [resolve(c, k) for k in d.get("via") or []]
    if not ids or None in ids:
        return None, None, "unknown knot in via"
    es, src, why = _path(tac, st, u, t, ids)
    if es is None:
        return None, None, why
    kt = STR.locate(c, pos(t)) if t is not None else None
    last = not (kt is not None and kt == ("n", ids[-1]))
    first = c.nodes[es[0]["frm"]]["c"] if es and src.get(es[0]["frm"], 0.0) > RT.RT_KNOT_MIN_M else None
    K = RT.knots(c, es, first, last_node=last) if es else [tuple(c.nodes[ids[-1]]["c"])]
    if t is None and d.get("x") is not None and dist(K[-1], (d["x"], d["z"])) > RT.RT_KNOT_MIN_M:
        K = K + [(float(d["x"]), float(d["z"]))]
    nodes = ([es[0]["frm"]] + [e["to"] for e in es]) if es else ids[-1:]
    return K, "-".join("n%d" % n for n in nodes), ""


def directive(tac, st, u, d, foes):
    """Hook twai_tactics.directive_groups (siege defence): Claude's attack or move over street knots as one group per
    tick, or None (the plain directive order)."""
    try:
        return _directive(tac, st, u, d, foes)
    except Exception as ex:  # noqa  (never break the directive)
        tac.log("Street net: error %r, plain directive order" % (ex,))
        return None


def _directive(tac, st, u, d, foes):
    m, uid, now = _mem(tac), u["id"], st["tick"]
    if not getattr(tac.city, "nodes", None) or tac.elevated(u) is True:
        return None
    a = d.get("action")
    t = st["by_id"].get(d.get("target") or "") if a == "attack" else None
    if a == "attack" and t is None:
        return None
    sig = (a, d.get("target"), tuple(str(k.get("knot") if isinstance(k, dict) else k) for k in d.get("via") or []),
           d.get("route"), d.get("x"), d.get("z"))
    r = m["rec"].get(uid)
    if r is None or r["sig"] != sig:
        if m["bad"].get(uid) == sig:
            return None
        K, names, why = plan(tac, st, u, d, t)
        if K is None:
            m["bad"][uid] = sig
            tac.log("Street net: route for Claude's directive %s %s %s not possible (%s): plain directive order" % (
                uid, a, d.get("target") or "", why))
            return None
        m["walker"].drop(uid)
        r = m["rec"][uid] = {"sig": sig, "knots": K, "k": 0}
        if t is not None:
            m["walker"].start(uid, t["id"], K, now)
        tac.log("Street net: %s walks %s (%d knots) %s (Claude's directive)" % (
            uid, names, len(K), ("then attacks %s from there" % t["id"]) if t else "and halts at the end"))
    spd = STR.Spread.speed(tac, u)
    name = "Claude: %s" % uid
    if t is not None:
        own, got = tac.own(st), []
        if (d.get("route") == "auto" and not d.get("via") and tac.eff_role(u) in SC.CAV_ROLES     # SN4: replan
                and CR.replan(tac, st, u, t, r, m["walker"], "Street net") == "end"):
            m["rec"].pop(uid, None)
            m["bad"][uid] = sig
            return None
        res = m["walker"].order(tac, st, u, SC.live(tac, st), lambda g, why: got.append((g, why)), name, spd,
                                label="street net (Claude)",
                                shun=(lambda f: SC.free_spear(tac, own, f) or SC.is_foe_cav(tac, f))
                                if tac.eff_role(u) in SC.CAV_ROLES else None,
                                roll="hold" if d.get("via") else not (     # VIL5 fix: Claude's via knots stay,
                                    d.get("route") == "auto" and tac.eff_role(u) in SC.CAV_ROLES and CR.CR_ON))  # SN4 replans
        if res in ("gone", "stuck") or not got:
            m["rec"].pop(uid, None)
            m["bad"][uid] = sig
            return None
        tac.notes[uid] = "Directive: " + got[-1][1]
        return got[-1][0]
    K = r["knots"]
    while r["k"] < len(K) - 1 and dist(pos(u), K[r["k"]]) <= RT.Walker.arrive_m(spd):
        r["k"] += 1
    p = K[r["k"]]
    if r["k"] == len(K) - 1 and dist(pos(u), p) <= SN_HALT_M:
        tac.notes[uid] = "Directive: halts at the end of its street way (%.0f, %.0f)" % p
        return {"name": name, "units": [uid], "task": "halt", "engage_within_m": 40}
    tac.notes[uid] = "Directive: walks to street knot %d of %d at (%.0f, %.0f)" % (r["k"] + 1, len(K), p[0], p[1])
    return {"name": name, "units": [uid], "task": "move", "to": [p[0], p[1]], "shape": "free",
            "positions": [{"unit": uid, "x": p[0], "z": p[1]}], "run": True, "free_form": True}


# ---------------------------------------------------------------- directive survival (siege_finish)

def keep(groups):
    """Claude's groups before fallback_override (copies)."""
    return [dict(g, units=list(g["units"])) for g in groups if str(g.get("name", "")).startswith("Claude: ")]


def restore(tac, st, foes, groups, kept, used):
    """Hook siege_finish after fallback_override: Claude's groups back, their units out of the fall back groups. A reason
    that still acts later (NR1 holds a foot unit in melee) is logged."""
    ids = {x for g in kept for x in g["units"]}
    took = {x: g.get("name") for g in groups if not str(g.get("name", "")).startswith("Claude: ")
            for x in g["units"] if x in ids}
    if not took:
        return groups
    out = [dict(g, units=[x for x in g["units"] if x not in ids]) for g in groups
           if not str(g.get("name", "")).startswith("Claude: ")]
    out = [g for g in out if g["units"]] + kept
    used |= ids
    rear = (getattr(tac, "fb", None) or {}).get("rear")
    for uid in sorted(took):
        d = (getattr(tac, "directives", {}).get(uid) or ({},))[0]
        what = "%s %s" % (d.get("action") or "?", d.get("target") or "")
        _say(tac, ("keep", uid, what), "Street net: Claude's directive %s %s kept over the fall back order (%s)%s" % (
            uid, what.strip(), took[uid], ", it was the rearguard" if uid == rear else ""))
        why = _nr_holds(tac, st, foes, st["by_id"].get(uid), d)
        if why:
            _say(tac, ("nr", uid, what), "Street net: directive %s %s may be held by NR1: %s" % (uid, what.strip(), why))
        tac.notes[uid] = "Directive (kept over the fall back): " + what.strip()
    return out


def _nr_holds(tac, st, foes, u, d):
    """Why NR1 (twai_noretreat.gate) would keep foot unit u in its melee instead of the directive, or None."""
    NR = sys.modules.get("twai_noretreat")
    if u is None or NR is None or not getattr(sys.modules.get("twai_tactics"), "NORETREAT_ON", False):
        return None
    try:
        if NR.free_role(tac, u):
            return None
        near = NR.touching(u, foes)
        if not near or not NR.fighting(tac, u, st["tick"], near):
            return None
        if d.get("action") == "attack" and d.get("target") in {e["id"] for e in near}:
            return None
        return "in melee with %s (not relieved)" % ", ".join(e["id"] for e in near)
    except Exception:  # noqa
        return None


# ---------------------------------------------------------------- prompt and schema (only with the switch on)

def adapt_prompt(text, kind=None):
    """Hook build_system_prompt (twai_general2, twai_startplan): PROMPT_NOTE appended (kind given: siege, settlement)."""
    if not on() or not text or PROMPT_NOTE in text or (kind is not None and kind not in ("siege", "settlement")):
        return text
    return text.rstrip("\n") + "\n\n" + PROMPT_NOTE + "\n"


def adapt_schema(s):
    """Hook twai_startplan.schema: via items get an optional "knot" (id or name) besides x/z, "route": "auto" on a
    directive. No anyOf: the claude CLI --json-schema support for it is unproven, so the item stays one object type."""
    if not on():
        return s
    try:
        p = s["properties"]["directives"]["items"]["properties"]
    except (KeyError, TypeError):
        return s
    v = p.get("via")
    it = v.get("items") if isinstance(v, dict) else None
    if isinstance(it, dict) and isinstance(it.get("properties"), dict) and "knot" not in it["properties"]:
        it["properties"]["knot"] = {"type": "string"}
        it.pop("required", None)                     # an item is either {"knot": ..} or {x, z}
    p["route"] = {"type": "string", "enum": ["auto"]}
    return s
