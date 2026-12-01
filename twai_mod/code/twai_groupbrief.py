"""twai_groupbrief.py - ADV7b: Claude's briefing in group form (ADV7_design.md section 2), behind
twai_grouporder.ADV7_ON (plain field battles). Off: the per-unit briefing, byte identical.

Start (START PLAN DATA): kept from twai_startplan.start_text by title, so they stay identical: the header, ENEMY
GENERAL, FORCES by arm, the FORT1 and DPL2 lines (TERRAIN FACTS, TERRAIN ADVICE, UNIT DATA, BATTLE TYPE and COMMANDER
come from the briefing as before). Dropped: ENEMY FACING (folded into his group lines), LINES, the N x M MATCHUP,
DEFAULT PLAN per unit, OWN UNITS and VISIBLE ENEMIES unit lines. New: GROUP MATCHUP (twai_groups.matchups, DD2 time
"estimate"), KEY MATCHUPS (at most ADV7B_KEYM_MAX), KEY UNITS (at most 8), TERRAIN OPTIONS (at most ADV7B_PLACES_MAX
named places from twai_terraintac._survey and the crossings: F forest, K cliff or impassable, W deep water, X ford or
crossing, H houses; side of our line, what the engine can do there), DEFAULT PLAN in group form.
Every briefing: YOUR GROUPS and HIS GROUPS (one line each); reviews add per group the living share, men %, sector,
melee with which of his groups, the worst H1 break score, losses per 10 s both sides since the last ask, Claude's order
and its status (twai_grouporder.status), the ENGINE GOAL line of CMD2, TIPPING (at most 3) and KEY UNITS. ENGINE
REFUSED (ADV3), PLAN TASKS (PT2) and the verdict (H6) stay as before; so do the VIS1b lines, the out-of-sight line and
ARMY1. The group model is twai_groups.compute (ADV7a), one ask per briefing; the ask Claude answers is
tac._adv7b["ask"] (twai_grouporder resolves the orders against it).
At the deployment ask the tactician may have no anchor yet: the default plan is set first (the call Tactician.step
makes on its first tick). Without a group model the old per-unit text is sent and "ADV7b: no group model" logged.
Hooks: Tactician.briefing (start line and tail, 2 lines). State tac._adv7b. Log "ADV7b: ...". Never raises."""
import math
import sys

ADV7B_KEYM_MAX = 6      # design: key matchups at most
ADV7B_PLACES_MAX = 8    # design: terrain options at most
ADV7B_SIDE_M = 20.0     # guessed: a place this far beyond the end of our line is "left / right of your line"

KIND_TAG = (("forest", "F"), ("cliff or impassable", "K"), ("deep water", "W"), ("ford", "X"), ("houses", "H"))
ARM_SHORT = {"spears and pikes": "spear/pike", "melee foot": "melee foot", "missile foot": "missile foot",
             "cavalry": "cavalry", "generals": "general", "elephants and chariots": "elephant/chariot",
             "artillery": "artillery"}
DROP = ("ENEMY FACING", "LINES left to right", "MATCHUP (", "DEFAULT PLAN")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _mem(tac, now=None):
    m = tac.__dict__.get("_adv7b")
    if m is None or (now is not None and m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_adv7b"] = {"n": 0, "ask": None, "res": None, "res_tick": None, "start": None,
                                      "men0": {}, "ever": {}, "hist": None, "places": {}, "tick": None, "err": False}
    if now is not None:
        m["tick"] = now
    return m


def _err(tac, e):
    try:
        m = _mem(tac)
        if not m["err"]:
            m["err"] = True
            tac.log("ADV7b error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def on(tac):
    return _mod("twai_grouporder").on(tac)


def _ask(tac, st, keep):
    """A new ask of the group model (ADV7a) for this briefing; None without a model."""
    m = _mem(tac, st.get("tick"))
    m["n"] += 1
    res = _mod("twai_groups").compute(tac, st, m["n"], keep_plan=keep)
    if res is not None:
        m["ask"], m["res"], m["res_tick"] = m["n"], res, st.get("tick")
        for uid in [u["id"] for u in tac.own(st) + tac.foes(st)]:
            u = st["by_id"].get(uid)
            if u is not None:
                m["men0"][uid] = max(m["men0"].get(uid, 0), u.get("men") or 0)
        for g, ids in res["own"].items():
            m["ever"].setdefault(g, set()).update(ids)
    return res


# ---------------------------------------------------------------- texts
def _k(v):
    return "%.1fk" % (v / 1000.0) if v >= 1000 else "%.0f" % v


def _desc(tac, st, ids, mc, right, facing=False):
    SP = _mod("twai_startplan")
    by = st["by_id"]
    us = [by[x] for x in ids if x in by]
    arms = {}
    for u in us:
        a = ARM_SHORT.get(SP.arm(tac, u), SP.arm(tac, u))
        arms[a] = arms.get(a, 0) + 1
    lats = [SP.lat_of(_p(u), mc, right) for u in us] or [0.0]
    parts = [", ".join("%d %s" % (n, a) for a, n in sorted(arms.items(), key=lambda kv: -kv[1])),
             "%d men" % sum(u.get("men") or 0 for u in us), "power %s" % _k(sum(tac.power(u) for u in us)),
             ("%+.0f m" % lats[0]) if len(us) == 1 else "%+.0f to %+.0f m" % (min(lats), max(lats))]
    if facing:
        fw = {}
        for u in us:
            w = SP.facing_word(u, mc).split(" (")[0]
            fw[w] = fw.get(w, 0) + 1
        parts.append(", ".join(("%s" % w) if n == len(us) else "%d %s" % (n, w) for w, n in sorted(fw.items())))
    return "%s (%s)" % (" ".join(ids), ", ".join(parts))


def _review(tac, st, m, g, ids, foe, by):
    """Review part of an own group line."""
    BU = _mod("twai_breakuse")
    GO = _mod("twai_grouporder")
    T = sys.modules.get(type(tac).__module__)
    ever = sorted(m["ever"].get(g, set()) | set(ids))
    men0 = sum(m["men0"].get(x, 0) for x in ever) or 1
    men = sum((by[x].get("men") or 0) for x in ids if x in by)
    sec = GO.sector(tac, st, ids)
    cr = getattr(T, "CONTACT", 25.0) * 1.4
    melee = [f for f, fids in foe.items() if any(x in by and y in by and _d(_p(by[x]), _p(by[y])) < cr
                                                 for x in ids for y in fids)]
    sc = [s for s in (BU.score(tac, by[x]) for x in ids if x in by) if s is not None]
    parts = ["alive %d/%d" % (len(ids), len(ever)), "men %d %%" % round(100.0 * men / men0), sec or "?",
             ("melee " + "+".join(melee)) if melee else "no melee"]
    if sc:
        parts.append("worst break %d" % max(sc))
    h = m.get("hist")
    if h and st.get("tick") and st["tick"] > h[0]:
        dt = float(st["tick"] - h[0])
        lo = sum(max(0, h[1].get(x, 0) - ((by.get(x) or {}).get("men") or 0)) for x in ever)
        his = [y for f in melee for y in foe.get(f, ())]
        lh = sum(max(0, h[1].get(y, 0) - ((by.get(y) or {}).get("men") or 0)) for y in his)
        parts.append("losses per 10 s ours %.0f%s" % (lo * 10.0 / dt, (" his %.0f" % (lh * 10.0 / dt)) if his else ""))
    o = GO.status(tac, g)
    if o:
        parts.append("order " + o)
    return " | " + ", ".join(parts)


def group_lines(tac, st, res, review):
    """YOUR GROUPS and HIS GROUPS lines."""
    SP = _mod("twai_startplan")
    m = _mem(tac)
    by = st["by_id"]
    mc, _f, right = SP.frame(tac, st)
    notes = res.get("status") or {}
    out = ["", "YOUR GROUPS (name them in orders; left and right as seen from your army; m = left - or right + of "
               "your centre):"]
    for g, ids in res["own"].items():
        line = "%s: %s" % (g, _desc(tac, st, ids, mc, right))
        ns = ["%s %s" % (x, notes[x]) for x in ids if x in notes]
        if ns:
            line += " [%s]" % "; ".join(ns)
        if review:
            line += _review(tac, st, m, g, ids, res["foe"], by)
        out.append(line)
    out.append("HIS GROUPS (left and right as seen from your army):")
    for g, ids in res["foe"].items():
        out.append("%s: %s" % (g, _desc(tac, st, ids, mc, right, facing=True)))
    return out


def matchup_lines(res):
    out = ["GROUP MATCHUP (your group against his, power weighted; ratio > 1: you are stronger; the time is an "
           "estimate):"]
    for r in res.get("matchups") or ():
        t = "%s vs %s: %s (score %+.0f, ratio %.2f)" % (r["own"], r["foe"], r["grade"], r["score"], r["ratio"])
        if r.get("first"):
            t += "; %s first in about %d s (estimate)" % ("he breaks" if r["first"] == "he" else "you break", r["t_s"])
        if "superior" in r:
            t += "; cavalry %s" % ("superior" if r["superior"] else "not superior")
        if r.get("catch"):
            t += "; can catch"
        if r.get("never"):
            t += "; never frontally: %s" % ", ".join(r["never"][:4])
        out.append("- " + t)
    return out if len(out) > 1 else []


def key_matchups(tac, st):
    """At most ADV7B_KEYM_MAX single matchups that matter (design section 2)."""
    SP, ES = _mod("twai_startplan"), _mod("twai_elstrength")
    T = sys.modules.get(type(tac).__module__)
    vf = ES.verdict if ES.EL6_ON else SP.verdict
    own, foes = tac.own(st), tac.foes(st)
    mc, _f, right = SP.frame(tac, st)
    out, seen = [], set()

    def put(key, text):
        if key not in seen and len(out) < ADV7B_KEYM_MAX:
            seen.add(key)
            out.append("- " + text)
    lat = lambda u: SP.lat_of(_p(u), mc, right)   # noqa: E731
    mine = sorted([u for u in own if tac.roles.get(u["id"]) == "line1"], key=lat)
    his = sorted([e for e in foes if not T.is_cav(tac.db.role_of(e)) and not tac.is_general(e)], key=lat)
    k = max(0, (len(his) - len(mine)) // 2)
    for a, e in zip(mine, his[k:]):
        v, _c = vf(tac, a, e)
        if v in ("never", "loses clearly") or (v == "loses" and not ES.EL6_ON):
            put((a["id"], e["id"]), "%s vs %s (deployed order): %s" % (a["id"], e["id"], v))
    PK = _mod("twai_pikes")
    for x, y in ((own, foes), (foes, own)):
        for p in [u for u in x if PK.pike(tac.db, u["type"])]:
            for el in [u for u in y if tac.db.role_of(u) == "elephant"]:
                put((p["id"], el["id"]), "%s (pikes) vs %s (elephant): pikes stop elephants frontally" % (p["id"], el["id"]))
    targets = [u for u in own if T.is_missile(tac.db.role_of(u)) and not T.is_cav(tac.db.role_of(u))]
    targets += [u for u in own if tac.is_general(u)]
    for e in [e for e in foes if T.is_cav(tac.db.role_of(e))]:
        se = (tac.db.get(e["type"]) or {}).get("speed_run") or 3.0
        for u in targets:
            su = (tac.db.get(u["type"]) or {}).get("speed_run") or 3.0
            if se * SP.CATCH_RATIO >= su:
                put((e["id"], u["id"]), "his rider %s can catch your %s %s" % (
                    e["id"], "general" if tac.is_general(u) else "missiles", u["id"]))
    for a in [u for u in own if T.is_cav(tac.db.role_of(u)) and not tac.is_general(u)]:
        for e in [e for e in foes if T.is_missile(tac.db.role_of(e)) and not T.is_cav(tac.db.role_of(e))]:
            v, c = vf(tac, a, e)
            if c == "y" and v not in ("loses", "loses clearly", "never"):
                put((a["id"], e["id"]), "your rider %s catches his missiles %s (%s)" % (a["id"], e["id"], v))
    foot = [u for u in own if tac.roles.get(u["id"]) == "line1"]
    weak = [e for e in his]
    if foot and weak:
        best = max(foot, key=lambda u: tac.power(u))
        low = min(weak, key=lambda e: (tac.db.get(e["type"]) or {}).get("morale") or 99)
        v, _c = vf(tac, best, low)
        put((best["id"], low["id"]), "your best foot %s vs his weakest morale foot %s: %s" % (best["id"], low["id"], v))
    return (["KEY MATCHUPS:"] + out) if out else []


def key_lines(tac, st, res):
    by = st["by_id"]
    own = {u["id"] for u in tac.own(st)}
    out = []
    for uid, why in res.get("key") or ():
        u = by.get(uid)
        if u is None:
            continue
        side = "yours" if uid in own else "his"
        t = "%s %s (%s) at (%.0f, %.0f)" % (uid, why, side, u["x"], u["z"])
        if why == "general":
            mates = [x for x in (tac.own(st) if uid in own else tac.foes(st)) if x["id"] != uid]
            them = tac.foes(st) if uid in own else tac.own(st)
            if mates:
                n = min(mates, key=lambda x: _d(_p(x), _p(u)))
                t += ", nearest friend %s %.0f m" % (n["id"], _d(_p(n), _p(u)))
            if them:
                n = min(them, key=lambda x: _d(_p(x), _p(u)))
                t += ", nearest enemy %s %.0f m" % (n["id"], _d(_p(n), _p(u)))
        out.append("- " + t)
    return (["KEY UNITS:"] + out) if out else []


def terrain_lines(tac, st):
    """TERRAIN OPTIONS: named places (kept in tac._adv7b["places"] for the orders)."""
    m = _mem(tac)
    TT = _mod("twai_terraintac")
    SP = _mod("twai_startplan")
    try:
        bt = TT._ctx(tac)
    except Exception:  # noqa: BLE001
        bt = None
    if bt is None or not bt.features():
        return []
    sv = TT._survey(tac, st, bt)
    mc, fwd, right = SP.frame(tac, st)
    line = [SP.lat_of(_p(u), mc, right) for u in tac.own(st) if tac.roles.get(u["id"]) == "line1"] or [0.0]
    lo, hi = min(line), max(line)
    items = []
    for kind, tag in KIND_TAG:
        for i, (c, r, _n) in enumerate((sv.get(kind) or [])[:3]):
            items.append((tag + str(i + 1), kind, c, r))
    nf = min(3, len(sv.get("ford") or []))
    for i, x in enumerate((bt.crossings() or [])[:2]):
        items.append(("X%d" % (nf + i + 1), x.get("kind") or "crossing", tuple(x["pos"]), 0.0))
    items.sort(key=lambda t: _d(t[2], mc))
    out = []
    places = {}
    for name, kind, c, r in items[:ADV7B_PLACES_MAX]:
        la = SP.lat_of(c, mc, right)
        dp = (c[0] - mc[0]) * fwd[0] + (c[1] - mc[1]) * fwd[1]
        side = ("left of your line" if la < lo - ADV7B_SIDE_M else "right of your line" if la > hi + ADV7B_SIDE_M
                else "in front of your line" if dp > 0 else "behind your line")
        can = ["hold", "avoid"]
        if kind in ("forest", "cliff or impassable", "deep water", "houses") and min(abs(la - lo), abs(la - hi)) \
                <= TT.FLANK_SEARCH_M + r:
            can.append("anchor (the engine anchors a flank by itself; your anchor order comes with ADV7t)")
        if kind == "forest":
            can.append("hide (forest detachment)")
        out.append("- %s %s at (%.0f, %.0f)%s, %s: %s" % (name, kind, c[0], c[1], (" r %.0f m" % r) if r else "",
                                                         side, ", ".join(can)))
        places[name] = (kind, (float(c[0]), float(c[1])), name, r)
    m["places"] = places
    return (["TERRAIN OPTIONS (name a place in terrain or a hide order):"] + out) if out else []


def default_plan_line(tac, st, res):
    dp = tac.default_plan(st)
    n = sum(1 for r in dp["roles"] if r["role"] in ("line2", "reserve"))
    own, foe = res["own"], res["foe"]
    pairs = ["%s vs %s" % (g, f) for g, f in (("left_wing", "foe_left"), ("centre", "foe_centre"),
                                               ("right_wing", "foe_right")) if g in own and f in foe]
    if "line" in own:
        pairs.append("line vs %s" % "+".join(f for f in ("foe_left", "foe_centre", "foe_right") if f in foe))
    return ("DEFAULT PLAN (runs until your answer): posture %s, hammer_side %s; engine pairs %s; line2 + reserve at "
            "least %d units. Give orders only where you want something else." % (
                dp.get("posture"), dp.get("hammer_side"), "; ".join(pairs) or "none", n))


def goal_line(tac):
    g = (getattr(tac, "board", None) or {}).get("goal")
    if not g:
        return None
    return "ENGINE GOAL (CMD2; agree, or correct it with orders): army %s, main %s; sectors %s; %s." % (
        g["army"], g["main"] or "none", ", ".join("%s %s" % kv for kv in g["sectors"].items()),
        ", ".join("%s %s" % kv for kv in g["formations"].items() if kv[1] != "none"))


def tipping_lines(res):
    out = []
    for x in res.get("tipping") or ():
        t = "- %s vs %s (%s): ratio %.2f, %s%s" % (x["own"] or "?", x["foe"], x["sector"], x["ratio"], x["cls"] or "?",
                                                 (" (was %s)" % x["was"]) if x.get("was") else "")
        if x.get("first"):
            t += ", %s first in about %d s (estimate)" % ("he breaks" if x["first"] == "he" else "you break", x["t_s"])
        if x.get("requests"):
            t += ", help asked by %s" % " ".join(x["requests"])
        out.append(t)
    return (["TIPPING (where the fight may turn now):"] + out) if out else []


# ---------------------------------------------------------------- hooks
def start_text(tac, st):
    """Hook Tactician.briefing: START PLAN DATA in group form ([] when off: the old text follows)."""
    if not on(tac):
        return []
    SP, PTC = _mod("twai_startplan"), _mod("twai_plancheck")
    old = SP.start_text(tac, st)
    try:
        if getattr(tac, "anchor", None) is None or getattr(tac, "face", None) is None:
            tac.set_plan(None, st)   # the deployment ask: the frame of the default plan (as Tactician.step's first tick)
        res = _ask(tac, st, keep=False)
        if res is None or not old:
            tac.log("ADV7b: no group model at the start ask: the old per-unit START PLAN DATA is sent")
            return old + PTC.start_lines(tac, st)
        m = _mem(tac)
        m["start"] = st.get("tick")
        out = [l for l in old if not l.startswith(DROP) and not l.startswith("  ")]
        out += matchup_lines(res) + key_matchups(tac, st) + key_lines(tac, st, res) + terrain_lines(tac, st)
        out.append(default_plan_line(tac, st, res))
        return out
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return old + PTC.start_lines(tac, st)


def tail(tac, st, lines, full):
    """Hook Tactician.briefing before the unit lines: group lines instead of OWN UNITS / VISIBLE ENEMIES, then the
    old end of the briefing. False (nothing added) when off or without a group model."""
    if not on(tac):
        return False
    try:
        m = _mem(tac, st.get("tick"))
        start = m.get("start") is not None and m["start"] == st.get("tick") and m.get("res_tick") == st.get("tick")
        res = m["res"] if start else _ask(tac, st, keep=_mod("twai_grouporder").keep_flag(tac))
        if res is None:
            tac.log("ADV7b: no group model: the old per-unit lines are sent")
            return False
        add = group_lines(tac, st, res, review=not start)
        if not start:
            gl = goal_line(tac)
            add += ([gl] if gl else []) + tipping_lines(res) + key_lines(tac, st, res)
            if full:   # a new conversation (SESSION_TURNS): the matchups and the place names again
                add += matchup_lines(res) + terrain_lines(tac, st)
        BS, FAR = _mod("twai_briefseen"), _mod("twai_fullarmy")
        if BS.VIS1B_ON:
            add += BS.lines(tac, st)   # VIS1b: hidden shooters, last seen enemies (ghosts)
        unseen = [u for u in st["units"] if u["side"] == "E" and u["kind"] != "ship" and u.get("visible") is False
                  and tac.alive(u)]
        add.append("Enemies out of sight: %d. Routed or destroyed: %d own, %d enemy." % (
            len(unseen), sum(1 for u in st["units"] if u["side"] == "A" and not tac.alive(u)),
            sum(1 for u in st["units"] if u["side"] == "E" and not tac.alive(u))))
        if FAR.ARMY1_ON and FAR.brief_line(tac, st):   # ARMY1: his full army
            add.append(FAR.brief_line(tac, st))
        lines += add   # all built: from here on nothing can fail half way
        if full:
            tac.briefed = {u["id"] for u in st["units"] if u.get("visible") is not False}
        else:
            tac.briefed |= {e["id"] for e in tac.foes(st) if e.get("visible") is not False}
        m["hist"] = (st.get("tick") or 0, {u["id"]: u.get("men") or 0 for u in st["units"]})
        tac.log("ADV7b: ask %s %s briefing %d characters (groups %d yours, %d his)" % (
            m["ask"], "start" if start else "review", len("\n".join(lines)), len(res["own"]), len(res["foe"])))
        return True
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return False
