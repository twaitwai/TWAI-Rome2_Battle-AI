"""twai_planside.py - HSD1: the default plan keeps its line in front of the army, faces his army and gives each hammer
the wing it already stands on (game test 06.12., battle 2: a 9 minute stand-off before contact).

Causes in that test: TR1 moved the attack anchor 264 m sideways to a hill (twai_terraintac._choose allowed any
sideways spot within HG_REACH_M plus a flank shift), the default plan gave the hammer sides by list order (A1.4 stood
on the right wing, got hammer_left and crossed the whole army, PA1 had to walk A1.6 round it) and the face point was
anchor + fwd * 300 with fwd from the own centre, so a shifted anchor faced beside his army.

Reused, not duplicated: TR1's high ground and flank search (twai_terraintac._choose calls lat_cap, cut, beyond and
cut_log), the default plan roles (Tactician.default_plan, hammer_left / hammer_right). Same axes as the CMD1 board
(twai_command.sector_of) and Tactician.hammer_groups: lat = (fwd[1], -fwd[0]), left is negative. Chariots: CMD9b
(twai_cmdchar) still picks their side at runtime; HSD1 only sets the starting role.

  lat_cap(posture, hw)            attack only: the TR1 anchor stays at most hw (half the line 1 width) + HSD1_LAT_MARGIN_M
                                  sideways of the straight line from our centre to his centre (the engine's base anchor
                                  lies on it).
  beyond(cap, base, lat, q)       True when q stands farther sideways than the cap (high ground and flank shift both).
  cut(box, cap, base, lat, q, s)  high ground candidate beyond the cap: skipped (best skipped and kept scores kept).
  cut_log(tac, box, base, cap, p) one "HSD1:" line per new decision when the cap changed TR1's choice.
  plan(tac, st, anchor, fwd, fc, roles)  Tactician.default_plan hook after TR1, TERR1 and TERR2b: returns the plan's
                                  fwd from the final anchor to his centre (the face point is anchor + fwd * 300) and
                                  sets the hammer roles in place by side: riders and the heavy hammers (chariots,
                                  elephants) apart, each sorted by its sideways position on the planned front, split at
                                  the middle (balanced: at most one more on a side); an odd middle unit goes to the side
                                  of the line 1 centre it stands on. A side given once in this battle stays (sticky, no
                                  flip at a later LV1 re-plan); a new battle (the tick goes back) starts fresh.
Logs "HSD1: ..." once per decision. State: tac._hsd1 (this module only). Never raises. No import of twai_tactics.
"""
import math
import sys

HSD1_ON = True               # HSD1 (game test 06.12.): default plan line in front, face at him, hammer sides by position
HSD1_LAT_MARGIN_M = 80.0     # attack: the TR1 anchor stays half the line width plus this sideways of the centre line (guessed;
#                              the game case was 264 m; the test_twai_tr1 attack scene keeps hill and forest flank at 128 m)
HSD1_FACE_DEG = 5.0          # a face change under this is not logged
HSD1_FACE_MAX_DEG = 90.0     # fix 06.12.: a turn beyond this (anchor beyond his centre) keeps the own centre bearing
HEAVY = ("chariot", "elephant")
HAMMERS = ("hammer_left", "hammer_right")


def _err(tac, e):
    try:
        n = tac.__dict__.setdefault("_hsd1", {}).setdefault("errs", 0)
        tac.__dict__["_hsd1"]["errs"] = n + 1
        if n < 3:
            tac.log("HSD1 error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        print("HSD1 error: %s" % e, file=sys.stderr)


def _mem(tac, st):
    now = (st or {}).get("tick") or 0
    m = tac.__dict__.get("_hsd1")
    if not isinstance(m, dict) or m.get("tick") is None or now < m["tick"]:   # a new battle
        m = tac.__dict__["_hsd1"] = {"tick": now, "sides": {}, "said": {}, "errs": (m or {}).get("errs", 0)
                                     if isinstance(m, dict) else 0}
    m["tick"] = now
    return m


def _lat_of(q, base, lat):
    return (q[0] - base[0]) * lat[0] + (q[1] - base[1]) * lat[1]


# ---------------------------------------------------------------- (a) TR1 sideways cap

def lat_cap(posture, hw):
    """Sideways cap of the TR1 anchor in metres (attack only), else None."""
    if not HSD1_ON or posture != "attack":
        return None
    return float(hw) + HSD1_LAT_MARGIN_M


def beyond(cap, base, lat, q):
    return cap is not None and abs(_lat_of(q, base, lat)) > cap


def cut(box, cap, base, lat, q, score):
    """True when q is beyond the cap (the caller skips it); the best skipped and the best kept score are in box."""
    out = beyond(cap, base, lat, q)
    k = "best" if out else "kept"
    if score > 0 and (box.get(k) is None or score > box[k][0]):
        box[k] = (score, q)
    return out


def cut_log(tac, box, base, cap, p, lat):
    """One line per decision when the cap skipped a better scored high ground spot."""
    try:
        b, kept = box.get("best"), box.get("kept")
        if b is None or (kept is not None and kept[0] >= b[0]):
            return   # the cap changed nothing: the best spot lies inside it anyway
        m = tac.__dict__.setdefault("_hsd1", {"tick": None, "sides": {}, "said": {}, "errs": 0})
        key = (round(b[1][0] / 25.0), round(b[1][1] / 25.0), round(p[0] / 25.0), round(p[1] / 25.0))
        if m.setdefault("said", {}).get("cap") == key:
            return
        m["said"]["cap"] = key
        tac.log("HSD1: attack anchor stays in front of the army: high ground (%.0f, %.0f) %.0f m sideways of the centre "
                "line skipped (cap %.0f m = half line + %.0f), TR1 takes (%.0f, %.0f)" % (
                    b[1][0], b[1][1], abs(_lat_of(b[1], base, lat)), cap, HSD1_LAT_MARGIN_M, p[0], p[1]))
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


# ---------------------------------------------------------------- (b) + (d) plan face and hammer sides

def _split(units, s_of, ref):
    """(left ids, right ids): sorted by the sideways position, split at the middle, an odd middle unit by its side."""
    us = sorted(units, key=lambda u: (s_of(u), u["id"]))
    n = len(us)
    nl = sum(1 for u in us if s_of(u) < ref)
    nl = min(max(nl, n // 2), n - n // 2)
    return [u["id"] for u in us[:nl]], [u["id"] for u in us[nl:]]


def plan(tac, st, anchor, fwd, fc, roles):
    """The plan's fwd (from the anchor to his centre); hammer roles in place by side (module text). Never raises."""
    try:
        m = _mem(tac, st)
        new = fwd
        if fc is not None:
            dx, dz = fc[0] - anchor[0], fc[1] - anchor[1]
            n = math.hypot(dx, dz)
            if n > 1.0:
                new = (dx / n, dz / n)
        turn = math.degrees(math.acos(max(-1.0, min(1.0, new[0] * fwd[0] + new[1] * fwd[1]))))
        if turn > HSD1_FACE_MAX_DEG:   # the anchor lies beyond his centre: never turn the army round
            if m["said"].get("face") != "kept":
                m["said"]["face"] = "kept"
                tac.log("HSD1: face kept on the own centre bearing (anchor (%.0f, %.0f) beyond his centre, %.0f deg)"
                        % (anchor[0], anchor[1], turn))
            new, turn = fwd, 0.0
        if turn >= HSD1_FACE_DEG:
            key = (round(anchor[0] / 25.0), round(anchor[1] / 25.0), round(turn / 5.0))
            if m["said"].get("face") != key:
                m["said"]["face"] = key
                tac.log("HSD1: plan face at his centre (%.0f, %.0f), %.0f deg from the own centre bearing (anchor %.0f, %.0f)"
                        % (fc[0], fc[1], turn, anchor[0], anchor[1]))
        _sides(tac, st, m, anchor, new, roles)
        return new
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return fwd


def _sides(tac, st, m, anchor, fwd, roles):
    by = st.get("by_id") or {u["id"]: u for u in st.get("units") or []}
    lat = (fwd[1], -fwd[0])   # right when looking along fwd (Tactician.axes, twai_command.sector_of)
    ham = [r for r in roles if r.get("role") in HAMMERS and r.get("unit") in by]
    if not ham:
        return
    before = {r["unit"]: r["role"] for r in ham}
    line = [by[r["unit"]] for r in roles if r.get("role") == "line1" and r.get("unit") in by]
    pts = [(u["x"], u["z"]) for u in line] or [(by[r["unit"]]["x"], by[r["unit"]]["z"]) for r in ham]
    ref = sum(_lat_of(p, anchor, lat) for p in pts) / len(pts)

    def s_of(u):
        return _lat_of((u["x"], u["z"]), anchor, lat)

    def heavy(u):
        try:
            return tac.db.role_of(u) in HEAVY
        except Exception:  # noqa: BLE001
            return False
    side = {}
    free = []
    for r in ham:
        old = m["sides"].get(r["unit"])
        if old in HAMMERS:
            side[r["unit"]] = old
        else:
            free.append(by[r["unit"]])
    for grp in ([u for u in free if not heavy(u)], [u for u in free if heavy(u)]):
        left, right = _split(grp, s_of, ref)
        side.update({uid: "hammer_left" for uid in left})
        side.update({uid: "hammer_right" for uid in right})
    for r in ham:
        r["role"] = side[r["unit"]]
        m["sides"][r["unit"]] = side[r["unit"]]
    key = tuple(sorted(side.items()))
    if m["said"].get("sides") != key:
        m["said"]["sides"] = key
        moved = ["%s %s" % (u, side[u][7:]) for u in sorted(side) if side[u] != before[u]]
        tac.log("HSD1: hammer sides by where the riders stand: %s%s" % (
            ", ".join("%s %s (%+.0f m)" % (u, side[u][7:], s_of(by[u])) for u in sorted(side, key=lambda i: s_of(by[i]))),
            ("; list order had " + ", ".join("%s %s" % (u, before[u][7:]) for u in sorted(before) if side[u] != before[u]))
            if moved else ""))
