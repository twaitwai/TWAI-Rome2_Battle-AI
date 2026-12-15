"""twai_citycmd.py - CTY1 (owner 06.12.): the commander's city board in walled sieges, measure only.

CMD1 (twai_command) builds no board in sieges (field() is False there). CTY1 builds one for the walled city, per tick, in
both siege directions, and writes compact "CTY1:" log lines. It never changes groups, orders, roles, claims or any other
tactician state: it reads the near final groups and writes only its own memory tac._cty1 (board under "board").

Board (tac._cty1["board"]):
  side      "defence" or "attack"
  sectors   one per street front (twai_streets.fronts of the enemies inside on the ground, keyed by knot or street):
            enemy ids and power, own units within CTY1_NEAR_M of them (each own unit in its nearest sector), own power,
            ratio class (twai_command.ratio_class: strong >= 1.5, weak <= 0.67), contact (an own unit within the
            tactician's contact distance of an enemy there), street metres to the main square (twai_rearguard.net_d)
  blocks    defence: the street blockades of RG1 (twai_rearguard.blockades: gate block, passage, square, fall back
            line), with the enemy power within CTY1_NEAR_M, own power, pressure (enemy >= SB1_RATIO x own, the SB1 rule),
            contact and street metres to the square
  gates     attack: gates with own or enemy units within CTY1_NEAR_M
  goal      defence: "hold the walls" (no enemy inside on the ground), "hold the square" (the fall back reached the
            square), "win time" (walls lost and own power inside under 0.67 x the enemy's), "hold the blockades";
            attack: "take the gate" (no own foot inside on the ground), "pin and flank" (an own unit in contact on a
            front and an own rider inside free), "take the square" (no own unit at the square or an enemy there),
            "hold the square"; extensions may set "counter-attack" (CTY1b, twai_citycounter)
Log: the goal and every sector and blockade line at the first board and every CTY1_LOG_S game seconds; a goal change
that held CTY1_HOLD_S game seconds logs the goal line, a held change of a sector class, contact or a blockade's pressure
the sector and block lines (front keys flicker when enemies move between knots and streets, so the two parts have their
own hysteresis). At most CTY1_MAX_LINES sector lines and as many block lines.
Hooks: Tactician.siege_finish right before SD1 (SD1 stays the last order writer) and Tactician.siege_attack_finish right
after SX1. Switch CTY1_ON. Never raises ("CTY1: error ..." once per battle). No import of twai_tactics (no cycle).
CTY1 fix 09.12. (owner decision 09.12.): the board also in the village defence (twai_vilcity lends the village model,
hook twai_vilcity.finish; switch CTY1_VIL_ON). A village has no wall: one sector per gap of the ring (all gaps, also
the quiet ones; enemies at or through a gap, the street fronts of those deeper inside as in the city), own units of a
gap sector are the holders on its way to the square (twai_vilcity.cover) and those near it; a gap with enemies and no
holder on its way is a rear threat ("rear yes"). Goals: "hold the ring" (no enemy at the village), "cover the rear",
"hold the square" (VIL4e holds the square's street entries), "hold the blockades"; never "the walls"."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import importlib
import sys

import twai_blockhold as SB
import twai_command as CMD
import twai_rearguard as RG
import twai_streetcav as SC
import twai_streets as STR
import twai_vilcity as VC   # CTY1 fix 09.12.: the village model for the board in the village defence

CTY1_ON = True            # switch CTY1 (owner 06.12.: new switches on)
CTY1_VIL_ON = True        # CTY1 fix 09.12.: the board in the village defence (ring sectors per gap, no wall goals)
CTY1_LOG_S = 60           # periodic board log (as CMD1_FORM_LOG_S)
CTY1_HOLD_S = 5           # a changed goal or sector class is logged after holding this long (as CMD1_CLS_HOLD_S)
CTY1_NEAR_M = RG.RG_REAR_M   # own units this near a front's enemies belong to its sector; SB1's "near a blockade" (80 m)
CTY1_SQUARE_M = 60.0      # "at the square": the square unit's reach (twai_tactics.SIEGE_SQUARE_REACT_M)
CTY1_MAX_LINES = 6        # sector lines and block lines per log (each)
EXTENSIONS = ("twai_citycounter",)   # CTY1b; modules with view(tac, st, board), called after the board is built
LBL = "CTY1: "

pos, dist = STR.pos, STR.dist
_EXT = {}


def _mem(tac):
    m = getattr(tac, "_cty1", None)
    if m is None:
        m = {"board": None, "stable": None, "cand": None, "last_log": None, "sq": {}, "err": False}
        tac._cty1 = m
    return m


def _ext(name):
    if name not in _EXT:
        try:
            _EXT[name] = sys.modules.get(name) or importlib.import_module(name)
        except ImportError:
            _EXT[name] = None
    return _EXT[name]


def _power(tac, us):
    """tac.power summed (cost x men share), pure: no ground factor cache, no log."""
    return sum(float(tac.power(u)) for u in us)


def _ground_in(tac, u):
    c = tac.city
    return u.get("men", 0) > 0 and not TRIP.rt(u, "T01-062", "twai_citycmd._ground_in") and c.is_inside(u["x"], u["z"]) is True \
        and tac.elevated(u) is not True


def _sq_m(tac, m, key, p):
    """Street metres from p to the main square, cached per front or block key (None off the net)."""
    if key not in m["sq"]:
        try:
            m["sq"][key] = RG.net_d(tac, p)
        except Exception:  # noqa: BLE001
            m["sq"][key] = None
    return m["sq"][key]


def _ids(us):
    return [u["id"] for u in us]


def sectors(tac, st, foes_in, own_in, m):
    """One sector per street front of the enemies inside on the ground (see the module text)."""
    c = tac.city
    frs = STR.fronts(c, foes_in)
    near = {}
    for u in own_in:
        best = None
        for k, fr in frs.items():
            d = min(dist(pos(u), pos(e)) for e in fr["foes"])
            if d <= CTY1_NEAR_M and (best is None or d < best[0]):
                best = (d, k)
        if best is not None:
            near.setdefault(best[1], []).append(u)
    out = []
    for k, fr in frs.items():
        mine = near.get(k, [])
        ep, op = _power(tac, fr["foes"]), _power(tac, mine)
        contact = any(tac.contacts(e, own_in) for e in fr["foes"])
        name = SC.place(c, fr["c"])
        out.append({"key": k, "name": name, "kind": "front", "foes": _ids(fr["foes"]), "own": _ids(mine),
                    "ep": ep, "op": op, "cls": CMD.ratio_class(op, ep), "contact": contact,
                    "c": fr["c"], "sq_m": _sq_m(tac, m, ("f", k), fr["c"])})
    out.sort(key=lambda s: (-s["ep"], s["name"]))
    return out


def ring(tac, st, foes_in, own_in, m):
    """CTY1 fix 09.12., village: one sector per gap (see the module text) plus the street fronts of the enemies deeper
    inside (sectors())."""
    c, by = tac.city, st["by_id"]
    at, deep = {}, []
    for e in foes_in:
        g = min(c.gaps, key=lambda x: dist(pos(e), x["pt"]))
        if dist(pos(e), g["pt"]) <= CTY1_NEAR_M:
            at.setdefault(g["name"], []).append(e)
        else:
            deep.append(e)
    cov = VC.cover(tac)
    out = sectors(tac, st, deep, own_in, m)
    for g in c.gaps:
        es, hs = at.get(g["name"], []), [x for x in cov.get(g["name"], []) if x in by]
        mine = [by[x] for x in hs] + [u for u in own_in if u["id"] not in hs and dist(pos(u), g["pt"]) <= CTY1_NEAR_M]
        ep, op = _power(tac, es), _power(tac, mine)
        out.append({"key": ("g", g["name"]), "name": g["name"], "kind": "gap", "foes": _ids(es), "own": _ids(mine),
                    "ep": ep, "op": op, "cls": CMD.ratio_class(op, ep),
                    "contact": any(tac.contacts(e, own_in) for e in es), "c": tuple(g["pt"]),
                    "sq_m": _sq_m(tac, m, ("g", g["name"]), tuple(g["pt"])), "cover": hs, "rear": bool(es) and not hs})
    out.sort(key=lambda x: (not x.get("rear"), -x["ep"], x["name"]))
    return out


def blocks(tac, st, foes_in, m):
    """Defence: RG1's street blockades with enemy power near them and SB1's pressure."""
    c, out = tac.city, []
    for g in RG.blockades(tac, st):
        near = [e for e in foes_in if any(dist(pos(e), pos(u)) <= CTY1_NEAR_M for u in g)]
        ep, op = _power(tac, near), _power(tac, g)
        key = SC.place(c, pos(g[0]))
        out.append({"key": key, "units": _ids(g), "foes": _ids(near), "ep": ep, "op": op,
                    "pressure": bool(near) and SB.over(ep, op), "contact": any(tac.contacts(u, foes_in) for u in g),
                    "sq_m": _sq_m(tac, m, ("b", key), pos(g[0]))})
    return out


def gates(tac, st, foes, own):
    """Attack: gates with own or enemy units near them."""
    out = []
    for g in getattr(tac.city, "gates", None) or []:
        gp = tuple(g["pos"])
        mine = [u for u in own if dist(pos(u), gp) <= CTY1_NEAR_M]
        his = [e for e in foes if dist(pos(e), gp) <= CTY1_NEAR_M]
        if mine or his:
            out.append({"name": g.get("name") or "gate", "own": _ids(mine), "foes": _ids(his)})
    return out


def _rider(tac, u):
    return u.get("kind") == "cav" and not tac.is_general(u)


def goal_vil(tac, foes_in, own_in, secs, blks):
    """CTY1 fix 09.12.: the village defence goal (no wall, see the module text)."""
    rear = [x for x in secs if x.get("rear")]
    ep, op = _power(tac, foes_in), _power(tac, own_in)
    if not foes_in:
        return {"goal": "hold the ring", "sector": None, "why": "no enemy at the village, %d gaps, %d covered" % (
            len([x for x in secs if x.get("kind") == "gap"]), len([x for x in secs if x.get("cover")]))}
    if rear:
        return {"goal": "cover the rear", "sector": rear[0]["name"], "why": "enemy %s at the %s, no holder on its way "
                "to the square" % ("+".join(rear[0]["foes"]), rear[0]["name"])}
    if VC.vil4e(tac):
        return {"goal": "hold the square", "sector": "square", "why": "VIL4e holds the street entries of the square, "
                "own %.0f vs enemy %.0f at the village" % (op, ep)}
    hot = [b for b in blks if b["pressure"]]
    return {"goal": "hold the blockades", "sector": hot[0]["key"] if hot else None, "why": "gap blockades %d, under "
            "pressure %d, own %.0f vs enemy %.0f at the village" % (len(blks), len(hot), op, ep)}


def goal_def(tac, st, foes, foes_in, own_in, secs, blks):
    fb = getattr(tac, "fb", None)
    fr = (fb or {}).get("line")
    if not foes_in:
        wall = len([e for e in foes if tac.foe_on_wall(e)]) if foes else 0
        return {"goal": "hold the walls", "sector": None, "why": "no enemy inside on the ground, %d on the wall" % wall}
    if fb is not None and fb.get("n") and fr is None:
        return {"goal": "hold the square", "sector": "square", "why": "the fall back reached the square"}
    ep, op = _power(tac, foes_in), _power(tac, own_in)
    if fb is not None and CMD.ratio_class(op, ep) == "weak":
        return {"goal": "win time", "sector": None, "why": "walls lost, own %.0f vs enemy %.0f inside" % (op, ep)}
    hot = [b for b in blks if b["pressure"]]
    return {"goal": "hold the blockades", "sector": hot[0]["key"] if hot else None,
            "why": "blockades %d, under pressure %d, own %.0f vs enemy %.0f inside" % (len(blks), len(hot), op, ep)}


def goal_att(tac, st, foes_in, own_in, secs):
    c = tac.city
    foot = [u for u in own_in if u.get("kind") != "cav" and not tac.is_general(u)]
    if not foot:
        return {"goal": "take the gate", "sector": None, "why": "no own foot inside on the ground"}
    hot = [s for s in secs if s["contact"]]
    free = [u for u in own_in if _rider(tac, u) and not tac.contacts(u, foes_in)]
    if hot and free:
        s = max(hot, key=lambda x: (x["op"] / max(1e-6, x["ep"]), x["name"]))
        return {"goal": "pin and flank", "sector": s["name"],
                "why": "own foot pins %s, riders %s free" % ("+".join(s["foes"]), "+".join(_ids(free)))}
    sq = tuple(c.plaza)
    at = [u for u in own_in if dist(pos(u), sq) <= CTY1_SQUARE_M]
    his = [e for e in foes_in if dist(pos(e), sq) <= CTY1_SQUARE_M]
    if not at or his:
        return {"goal": "take the square", "sector": "square",
                "why": "own %d, enemy %d at the square" % (len(at), len(his))}
    return {"goal": "hold the square", "sector": "square", "why": "own %s at the square" % "+".join(_ids(at))}


def build(tac, st, foes, groups=None):
    """The city board of this tick (see the module text). Pure apart from the street metre cache in tac._cty1."""
    m = _mem(tac)
    vil = VC.inside(tac)   # CTY1 fix 09.12.: village defence (twai_vilcity scope)
    defence = bool(VC.defends(tac, CTY1_VIL_ON))
    foes_in = SC.live(tac, st)
    own = tac.own(st)
    own_in = [u for u in own if _ground_in(tac, u)]
    secs = ring(tac, st, foes_in, own_in, m) if vil else sectors(tac, st, foes_in, own_in, m)
    board = {"tick": st.get("tick", 0), "side": "defence" if defence else "attack", "sectors": secs,
             "blocks": [], "gates": [], "counter": None}
    if defence:
        board["blocks"] = blocks(tac, st, foes_in, m)
        board["goal"] = (goal_vil(tac, foes_in, own_in, secs, board["blocks"]) if vil else
                         goal_def(tac, st, foes, foes_in, own_in, secs, board["blocks"]))
    else:
        board["gates"] = gates(tac, st, foes, own)
        board["goal"] = goal_att(tac, st, foes_in, own_in, secs)
    for name in EXTENSIONS:
        mod = _ext(name)
        if mod is not None:
            mod.view(tac, st, board)
    return board


def sector_line(s):
    return "sector %s: enemy %s (%.0f), own %s (%.0f), ratio %s %s, contact %s, square %s" % (
        s["name"], "+".join(s["foes"]) or "-", s["ep"], "+".join(s["own"]) or "-", s["op"],
        ("%.1f" % (s["op"] / s["ep"])) if s["ep"] > 0 else "-", s["cls"], "yes" if s["contact"] else "no",
        ("%.0f m" % s["sq_m"]) if s["sq_m"] is not None else "off the net") + (
        (", rear %s" % ("yes" if s["rear"] else "no")) if s.get("kind") == "gap" else "")   # CTY1 fix 09.12.: village


def block_line(b):
    return "block %s %s: enemy %.0f vs own %.0f within %.0f m, pressure %s, contact %s, square %s" % (
        b["key"], "+".join(b["units"]), b["ep"], b["op"], CTY1_NEAR_M, "yes" if b["pressure"] else "no",
        "yes" if b["contact"] else "no", ("%.0f m" % b["sq_m"]) if b["sq_m"] is not None else "off the net")


def goal_line(board):
    g = board["goal"]
    return "goal %s (%s%s): %s" % (g["goal"], board["side"], (", sector %s" % g["sector"]) if g.get("sector") else "",
                                  g["why"])


def _sig(board):
    """(goal part, sector part) of the change signature."""
    return ((board["goal"]["goal"], board["goal"].get("sector")),
            (tuple(sorted((s["name"], s["cls"], s["contact"], bool(s.get("rear"))) for s in board["sectors"])),
             tuple(sorted((b["key"], b["pressure"]) for b in board["blocks"]))))


def _held(m, k, sig, now):
    """True when sig (part k) differs from the stable one and held CTY1_HOLD_S; then it becomes the stable one."""
    if sig == m["stable"][k]:
        m["cand"][k] = None
        return False
    if m["cand"][k] is None or m["cand"][k][0] != sig:
        m["cand"][k] = (sig, now)
        return False
    if now - m["cand"][k][1] < CTY1_HOLD_S:
        return False
    m["stable"][k], m["cand"][k] = sig, None
    return True


def _log(tac, board, m):
    now = board["tick"]
    sig = _sig(board)
    if m["stable"] is None:
        m["stable"], m["cand"] = list(sig), [None, None]
        goal = secs = True
    else:
        goal, secs = _held(m, 0, sig[0], now), _held(m, 1, sig[1], now)
    if m["last_log"] is None or now - m["last_log"] >= CTY1_LOG_S:
        goal = secs = True
    if not (goal or secs):
        return
    if goal and secs:
        m["last_log"] = now
    if goal:
        tac.log(LBL + goal_line(board))
    if not secs:
        return
    for s in board["sectors"][:CTY1_MAX_LINES]:
        tac.log(LBL + sector_line(s))
    for b in board["blocks"][:CTY1_MAX_LINES]:
        tac.log(LBL + block_line(b))
    if board.get("gates"):
        tac.log(LBL + "gates: " + "; ".join("%s own %s, enemy %s" % (g["name"], "+".join(g["own"]) or "-",
                                                                      "+".join(g["foes"]) or "-")
                                            for g in board["gates"]))


def update(tac, st, foes, groups=None):
    """Hook (siege_finish before SD1, siege_attack_finish after SX1): build the board, log it. Never raises."""
    if not CTY1_ON:
        return None
    m = _mem(tac)
    try:
        if getattr(tac, "city", None) is None:
            return None
        board = build(tac, st, foes, groups)
        m["board"] = board
        _log(tac, board, m)
        return board
    except Exception as ex:  # noqa: BLE001
        if not m["err"]:
            m["err"] = True
            tac.log(LBL + "error %s: %s, no city board" % (type(ex).__name__, ex))
        return None


def board(tac):
    """The last city board or None (readers: CTY1b, tests)."""
    m = getattr(tac, "_cty1", None)
    return m.get("board") if m else None
