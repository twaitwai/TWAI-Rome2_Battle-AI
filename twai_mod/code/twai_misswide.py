"""twai_misswide.py - MWD1 (owner game test 20261221_171647): missiles outside the walls stand wide with a few ranks.

Finding: the crossbows that had pushed towers (A1.7, A1.8) kept their 7 m wide push column after the drop and stood very
deep at their missile places. Owner: "rather wider, not too wide, a few ranks should stay". The siege missile move orders
had no width, so the bridge kept the unit's current width. MWD1 gives every single-unit move order of a "Missiles" group
outside the city a width of the unit's own rank depth from the unit data (rank_depth ranks of spacing metres, the unit's
standard formation: 130 crossbows, 3 ranks, 1.8 m = 77 m); MWD1_RANKS when the data has none.

Hook: twai_siege.SiegeAttack._other_groups before return groups. Switch MWD1_ON. Never raises.
"""
import math

MWD1_ON = True
MWD1_RANKS = 4         # guessed: ranks when the unit data has no rank depth
MWD1_SPACING_M = 1.5   # guessed: file spacing when the unit data has none
MWD1_MIN_M = 15.0


def width(tac, u):
    """Width in metres for u in rank_depth ranks, or None."""
    d = (tac.db.get(u.get("type")) or {}) if getattr(tac, "db", None) is not None else {}
    ranks = d.get("rank_depth") or MWD1_RANKS
    sp = d.get("spacing") or [MWD1_SPACING_M]
    s = sp[0] if isinstance(sp, (list, tuple)) and sp else sp
    men = u.get("men") or d.get("men") or 0
    if not men or not ranks or not s:
        return None
    return round(max(MWD1_MIN_M, math.ceil(float(men) / ranks) * float(s)), 1)


def widen(sa, st, groups):
    if not MWD1_ON:
        return
    try:
        tac, c = sa.tac, sa.tac.city
        by = st.get("by_id") or {u["id"]: u for u in st.get("units") or []}
        for g in groups:
            if g.get("task") != "move" or not str(g.get("name", "")).startswith("Missiles ") or len(g.get("units") or []) != 1:
                continue
            if g.get("width") or not g.get("face") or g.get("free_form"):
                continue
            u = by.get(g["units"][0])
            to = g.get("to")
            if u is None or not to or (c is not None and c.is_inside(to[0], to[1]) is True):
                continue
            w = width(tac, u)
            if w:
                g["width"] = w
    except Exception as ex:  # noqa
        try:
            sa.tac.log("MWD1: error %r" % (ex,))
        except Exception:  # noqa
            pass
