"""twai_missloose.py - LSF1 (owner 21.12., game test 20261221_171647): missiles outside the walls always in loose formation.

Owner: missiles outside always in "loose formation". The bridge line o=ID,loose,1|0 sets the game behaviour
change_formation_spacing (fix 21.12.b: a land unit has no loose_formation) under the crash guard "loose" (cap loose). LSF1 sends
loose 1 for every own missile foot unit (twai_misscrew.missile) of a siege attack outside the city, loose 0 once it is
inside the walls; the same value again every LSF1_REPEAT_S (the call sets, it does not toggle). A unit that carries a
tower or ladder (crew of a vehicle, or narrow) gets nothing; owner 21.12.b: once it dropped it (MSC1), it gets loose at
once. Lines go out with the
GAL1 line channel (twai_galdrop._mem(sa)["lines"], written by GD.lines in the tactician).

Hook: twai_siege.SiegeAttack._other_groups before return groups (with MWD1). Switch LSF1_ON. State sa._lsf1. Never raises.
"""
LSF1_ON = True
LSF1_REPEAT_S = 30
LBL = "LSF1: "


def _narrow():
    try:
        return __import__("twai_siege").EQUIP_WIDTH_M
    except Exception:  # noqa
        return 10.0


def step(sa, st):
    if not LSF1_ON:
        return
    try:
        tac = sa.tac
        if not (getattr(tac, "cap", None) and tac.cap("loose")):
            return
        import twai_galdrop as GD
        import twai_misscrew as MC
        now, c = st["tick"], tac.city
        m = sa.__dict__.setdefault("_lsf1", {})
        lines = GD._mem(sa)["lines"]
        for u in tac.own(st):
            if u.get("kind") == "cav" or not MC.missile(tac, u) or u.get("routing"):
                continue
            inside = c is not None and c.is_inside(u["x"], u["z"]) is True
            want = 0 if (inside or tac.elevated(u) is True) else 1
            if u["id"] in (getattr(sa, "veh_crew", None) or {}).values() or (u.get("width") or 99) < _narrow():
                m.pop(u["id"], None)   # fix 21.12.b: a carrier now, loose again at once after its drop
                continue
            r = m.get(u["id"])
            if r is not None and r[0] == want and now - r[1] < LSF1_REPEAT_S:
                continue
            lines.append("o=%s,loose,%d" % (u["id"], want))
            if r is None or r[0] != want:
                tac.log(LBL + "%s %s" % (u["id"], "loose formation outside the walls" if want else
                                         "close formation again (inside the walls or on the wall)"))
            m[u["id"]] = (want, now)
    except Exception as ex:  # noqa
        try:
            sa.tac.log(LBL + "error %r" % (ex,))
        except Exception:  # noqa
            pass
