"""twai_wallshift.py - WSH1: the wall piece numbers of the map shifted to the game's numbers (owner test 20261221_182558,
Attila MK1212, european capital with river 1).

Cause: the game reads the same map files as twai_stadt and lists the escalation buildings first and then building_list, but at
load time it drops 39 items (and moves a block of houses), so its count is 28107 against the map's 28146. From map item about
25336 on everything lines up again with game = map - 39, and the wall pieces are the last items (map 28070 to 28146). Every
wall piece order therefore went to a wrong number ("unknown building 28129", or a wall 40 m away, or an unbreachable bastion).
Gates and towers sit in the escalation block (first items) and keep their numbers.

Rule: s = map count - game count (twai_mapfp), usable when 0 < s <= SHIFT_MAX. The 150 item sample of the game (name, spot) is
matched to the map by name and spot (ANCHOR_M, exactly one hit, the repeated filler item ignored). Guards: game item 1 is an
anchor with offset 0, the anchor with the highest game number has offset s, the trailing run of anchors with offset s holds
at least TAIL_MIN anchors (tail_from = its smallest map number), and every wall piece behind the escalation block lies at or
after tail_from. Then a wall piece k >= tail_from goes to the bridge as k - s. Python keeps the map's k everywhere (jobs,
groups, logs); only the outgoing order carries the game's number (twai_exec.unit_order) with the spot and name (at=), which
the bridge checks (kind wallcheck in twai_battle4f.lua). No plan (s <= 0: the game may use another escalation file, or a
count far off): everything as before, LG1 hands ladders and towers to the game AI.
Switch WSH1_ON. State: module level _ST (one plan per battle). Log "WSH1:". Never raises.
"""
import os
import time

import twai_wallkey as WK

WSH1_ON = True
LBL = "WSH1: "
SHIFT_MAX = 200      # chosen: the most items the game may drop (this map: 39)
ANCHOR_M = 0.5       # chosen: a sample item matches a map item of the same name within this (real matches sit within 0.4 m)
TAIL_MIN = 2         # chosen: anchors in the trailing run with offset s (this map: 3)
REPEAT_MAX = 2       # a (name, spot) seen more often in the sample is a filler (atilla_dead_body_04), no anchor
RETRY_S = 3.0        # the fingerprint is read again at most this often while it is not there yet
WALLS = ("fort_wall", "unbreachable_fort_wall")

_ST = {"key": None, "plan": None, "tac": None, "said": set(), "wait": 0.0}


def _say(tac, text, once=None):
    try:
        if once is not None:
            if once in _ST["said"]:
                return
            _ST["said"].add(once)
        tac.log(LBL + text)
    except Exception:  # noqa
        pass


def _stamp():
    """Change time of this battle's fingerprint file (None: not there). One stat call."""
    try:
        import twai_mapfp as F
        import twai_paths as P
        return os.path.getmtime(F._path(P.game_dir()))
    except Exception:  # noqa
        return None


def _read():
    """The fingerprint dict of this battle or a reason text."""
    import twai_mapfp as F
    import twai_paths as P
    return F.read(P.game_dir())


def reset():
    """Forget the plan (a new battle, tests)."""
    _ST.update({"key": None, "plan": None, "tac": None, "said": set(), "wait": 0.0})


def _wall_at(p):
    return [round(float(p["pos"][0]), 1), round(float(p["pos"][1]), 1), WK.clean(p["key"])]


def _make(tac, fp):
    """(plan or None, reason). The plan: {"s", "tail_from", "n", "mine", "esc", "anchors", "pieces": {k: [x, z, name]}}."""
    import twai_stadt as S
    model = getattr(tac, "city", None)
    city = getattr(model, "city", None)
    blds = getattr(city, "buildings", None) or []
    mine = len(blds)
    n = fp.get("count") if isinstance(fp, dict) else None
    if not (mine and n):
        return None, "no building count (map %s, game %s)" % (mine, n)
    s = mine - n
    if s <= 0:
        return None, "the game lists %d buildings, the map %d: no shift to make (another escalation level?)" % (n, mine)
    if s > SHIFT_MAX:
        return None, "the game lists %d buildings, the map %d: %d is more than the %d I trust" % (n, mine, s, SHIFT_MAX)
    esc = getattr(city, "esc_n", None)
    if not isinstance(esc, int) or esc < 0:
        return None, "the map model does not say how many escalation buildings it lists first"
    items = [it for it in fp.get("items") or [] if it[3] and (it[1] or it[2])]
    seen = {}
    for it in items:
        key = (it[3], it[1] or it[2])
        seen[key] = seen.get(key, 0) + 1
    items = [it for it in items if seen[(it[3], it[1] or it[2])] <= REPEAT_MAX]
    by = {}
    for i, b in enumerate(blds):
        by.setdefault(WK.clean(b.get("key")), []).append((i + 1, S.to_game(b["x"], b["y"])))
    anchors = []   # (game k, map k)
    for gk, p, c, name in items:
        px, pz = p or c
        hit = [mk for mk, g in by.get(WK.clean(name), ()) if abs(g[0] - px) <= ANCHOR_M and abs(g[1] - pz) <= ANCHOR_M
               and (g[0] - px) ** 2 + (g[1] - pz) ** 2 <= ANCHOR_M ** 2]
        if len(hit) == 1:
            anchors.append((gk, hit[0]))
    anchors.sort()
    if not anchors or anchors[0][0] != 1 or anchors[0][1] != 1:
        return None, "game item 1 is not item 1 of the map (escalation level differs)"
    if anchors[-1][1] - anchors[-1][0] != s:
        return None, "the last anchor (game %d, map %d) is off by %d, not by %d" % (
            anchors[-1][0], anchors[-1][1], anchors[-1][1] - anchors[-1][0], s)
    tail = []
    for gk, mk in reversed(anchors):
        if mk - gk != s:
            break
        tail.append(mk)
    if len(tail) < TAIL_MIN:
        return None, "only %d anchor(s) show the shift of %d at the list end (%d needed)" % (len(tail), s, TAIL_MIN)
    tail_from = min(tail)
    pieces = {}
    for p in getattr(model, "pieces", None) or []:
        if p.get("cat") in WALLS and p["k"] > esc:
            if p["k"] < tail_from:
                return None, "wall piece %d lies before the shifted tail (map %d on)" % (p["k"], tail_from)
            pieces[p["k"]] = _wall_at(p)
    return {"s": s, "tail_from": tail_from, "n": n, "mine": mine, "esc": esc, "anchors": len(anchors), "tail": len(tail),
            "pieces": pieces}, ""


def plan(tac):
    """The plan of this battle (computed once per battle: the key is the city model's list and the fingerprint file's stamp)
    or None. Never raises."""
    if not WSH1_ON:
        return None
    try:
        city = getattr(getattr(tac, "city", None), "city", None)
        key = (id(getattr(city, "buildings", None)), _stamp())
        if _ST["key"] == key:
            _ST["tac"] = tac
            return _ST["plan"]
        _ST["plan"], _ST["tac"] = None, None   # another battle: the old plan is no plan until this one is computed
        if time.time() < _ST["wait"]:
            return None
        fp = _read()
        if not isinstance(fp, dict):   # not written yet: ask again in RETRY_S
            _ST["wait"] = time.time() + RETRY_S
            return None
        _ST["key"], _ST["said"], _ST["tac"], _ST["wait"] = key, set(), tac, 0.0
        p, why = _make(tac, fp)
        _ST["plan"] = p
        if p:
            _say(tac, "the game lists %d buildings, the map %d: it drops %d before the walls (%d tail anchors from map %d), "
                 "wall pieces go as map k - %d" % (p["n"], p["mine"], p["s"], p["tail"], p["tail_from"], p["s"]))
        else:
            _say(tac, "no wall shift: %s" % why)
        return p
    except Exception:  # noqa
        _ST["plan"] = None
        return None


def sure(tac):
    """True when a plan exists: the wall numbers are known (LG1 then does not hand the carriers to the game AI)."""
    return plan(tac) is not None


def game_k(tac, k):
    """The number for the order line: k - s for a wall piece at or after tail_from when there is a plan, else k."""
    p = plan(tac)
    if p and k in p["pieces"]:
        return k - p["s"]
    return k


def at(tac, k):
    """[x, z, cleaned name] of wall piece k of the city model (independent of WSC1_ON), or None. Never raises."""
    try:
        p = _ST["plan"] if _ST["tac"] is tac else None
        if p and k in p["pieces"]:
            return list(p["pieces"][k])
        for q in getattr(getattr(tac, "city", None), "pieces", None) or []:
            if q.get("k") == k and q.get("cat") in WALLS:
                return _wall_at(q)
    except Exception:  # noqa
        pass
    return None


def out(k, a):
    """(order number, at) of an outgoing building order from the plan of this battle: a shifted wall piece goes with the
    game's number and its spot and name for the bridge; everything else comes back unchanged. Never raises."""
    try:
        tac, p = _ST["tac"], _ST["plan"]
        if not WSH1_ON or not p or tac is None or k not in p["pieces"]:
            return k, a
        gk = k - p["s"]
        _say(tac, "wall piece map %d = game %d" % (k, gk), once=("k", k))
        return gk, (a or p["pieces"][k])
    except Exception:  # noqa
        return k, a
