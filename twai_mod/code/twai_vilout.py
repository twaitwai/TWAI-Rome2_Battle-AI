"""twai_vilout.py - VILO1: a defender on the gaps of a village has not come out of it.

Player report 16.12. (Rome II): all ways into the village blocked by pikes or hoplites in phalanx, TWAI stopped attacking.
Cause: the VIL1 attack counted only his foot inside the gap ring. The ring runs through the gap points, so a unit that
blocks a gap stands on the line, half of them outside: "he came out", the gap attack was dropped (also in the middle of the
fight). The field step then led from the anchor of the battle start, far behind: one unit of line 1 walked back to its
slot there and CO1 let all the others wait for it.

1. in_village(m, p): inside the ring or within VILO1_GAP_M of a gap point. A field line in front of the houses
   (settlement.11, VIL1_FIELD_OUT_M 60 m) still counts as out.
2. reanchor(tac, st, his): when he really comes out, the field line starts where our foot stands, not at the old anchor.
3. must_attack(...): owner rule 16.12.: the attacker must attack when the defender does not come out. While the field step
   leads, a clock runs (not while the line forms); it starts anew on melee contact of our foot and on every VILO1_GAIN_M our foot comes nearer to him.
   After VILO1_STALL_S the gap attack leads and keeps the lead for the rest of the battle (the stand-off rule SO1 / CMD6b
   works in field battles only).

Used by twai_village._attack (VIL1 and FORT1). Log prefix "VILO1:". Switch VILO1_ON."""
import math

VILO1_ON = True
VILO1_GAP_M = 50.0      # guessed: a blocker stands in or just before the gap; the field line stands 60 m out
VILO1_STALL_S = 60.0    # guessed: no contact and no metre gained for this long: the field step does not attack
VILO1_GAIN_M = 10.0     # guessed: this much nearer to him counts as coming on
VILO1_ANCHOR_M = 60.0   # an anchor nearer than this to our foot stays (set_plan's own limit for a new anchor)


def in_village(m, p):
    """True when the point is inside the gap ring or at one of the gaps."""
    if m.is_inside(*p):
        return True
    return VILO1_ON and any(math.hypot(g["pt"][0] - p[0], g["pt"][1] - p[1]) <= VILO1_GAP_M for g in m.gaps)


def reanchor(tac, foot, his):
    """He came out: anchor and face of the field line to the middle of our foot (positions) and of his. Never raises."""
    try:
        a = getattr(tac, "anchor", None)
        if not VILO1_ON or a is None or not foot or not his:
            return False
        c, h = ((sum(p[0] for p in ps) / len(ps), sum(p[1] for p in ps) / len(ps)) for ps in (foot, his))
        if math.hypot(c[0] - a[0], c[1] - a[1]) <= VILO1_ANCHOR_M or math.hypot(c[0] - h[0], c[1] - h[1]) < 1.0:
            return False
        tac.anchor, tac.face = c, h
        tac.log("VILO1: field line starts at our foot (%d, %d), before (%d, %d)" % (
            round(c[0]), round(c[1]), round(a[0]), round(a[1])))
        return True
    except Exception as ex:  # noqa
        tac.log("VILO1 error: %s: %s" % (type(ex).__name__, ex))
        return False


def must_attack(tac, s, foot, foes, contact_m, now):
    """True once the field step stands still before the village (s: the VIL1 state, foot and foes: positions, foes without
    routing units). Sets s["forced"]. Never raises."""
    try:
        if not VILO1_ON or s.get("forced") or not s.get("open") or not foot or not foes:
            return False
        d = min(math.hypot(a[0] - b[0], a[1] - b[1]) for a in foot for b in foes)
        c = s.get("vo_clock")
        if c is None or getattr(tac, "phase", None) == "form" or d <= contact_m or d <= c[1] - VILO1_GAIN_M:
            s["vo_clock"] = (now, d)
            return False
        if now - c[0] < VILO1_STALL_S:
            return False
        s["forced"], s["open"] = True, False
        tac.log("VILO1: no contact and no ground gained for %d s, he does not come on (%d m): the attacker must attack, "
                "the gap attack leads" % (now - c[0], round(d)))
        return True
    except Exception as ex:  # noqa
        tac.log("VILO1 error: %s: %s" % (type(ex).__name__, ex))
        return False
