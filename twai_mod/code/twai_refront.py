"""twai_refront.py - RF1 (GT2, game test 20261129_172557 battle 2): a new main threat from another side gets a new front.

Why: TWAI defended facing south; the player's reinforcements (Triarii, Hastati, Principes and a second general) came
from the north east. FC1 turned the line 125 deg to them, FACE1b capped it 38 deg off the centre of all visible units
(his general and a rider far in the south pulled that centre between both threats). In engage nothing changes the plan
facing any more (FC1 and FACE1 work only before contact), so when his foot went round both ends of the phalanx block
LF2 called it a flank threat 81 to 83 deg off the line facing ("LC1: A1.2 back into the line"), and the block (406 men,
never in melee) marched along the old front for 2 minutes while line 2, the reserve and the riders fought alone.
Owner rules: the line facing stays within 40 deg of the enemy (FACE1), and a new main threat from another side must
allow a new front, not only a 40 deg turn.

Rule (field battle, twai_linekeep.gate; phases form, hold, advance, engage; not pursuit, not hopeless):
- His near foot: his known units (VIS1 view through Tactician.foes: visible ones and hidden shooters) of the foot roles
  (melee, spear, pike, special), not routing, within RF1_NEAR_M of a living line 1 unit.
- Off the front: the share of their power (Tactician.power) that lies more than RF1_SECTOR_DEG (LF2's front sector) off
  the line facing, seen from the line 1 centre, is at least RF1_SHARE, and their power weighted centre itself lies more
  than RF1_SECTOR_DEG off the facing. No line 1 unit is in melee (a bound line keeps its front; LF2 lets a unit hit from
  the side turn by itself).
- Held RF1_HOLD_S game seconds in a row, at most once per RF1_MIN_S: the anchor goes to the line 1 centre and the face
  points from there at that weighted centre (any angle). LA1's kept facing and FACE1's cap memory follow the new face,
  so they do not turn it back; BO2 adopts a turned face by itself.
Log "RF1: new front at his main foot E1.4, E1.5, E1.6 (bearing 63 -> 175, 112 deg off; 100 % of his near foot power
off the front)". Never raises. Switch RF1_ON. No import of twai_tactics.
"""
import math
import sys

RF1_ON = True            # GT2: new switch on (owner 29.11.: build it, the owner turns it off if his test shows a problem)
RF1_SECTOR_DEG = 60.0    # chosen by us: the line 1 front sector of LF2 (LF2_FRONT_DEG); beyond it a threat is off front
RF1_SHARE = 0.6          # chosen by us: this share of his near foot power off the front makes it his new main threat
RF1_NEAR_M = 300.0       # chosen by us: his foot this close to a line 1 unit counts (FACE1/LF2 reach about 250-300 m)
RF1_HOLD_S = 4           # chosen by us: the condition holds this many game seconds in a row (no flicker)
RF1_MIN_S = 20           # chosen by us: at most one new front per this many game seconds (no churn)
PHASES = ("form", "hold", "advance", "engage")
FOOT_ROLES = ("melee_inf", "spear_inf", "pike_inf", "special")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _unit(dx, dz):
    n = math.hypot(dx, dz)
    return (dx / n, dz / n) if n > 1e-6 else None


def _ang(a, b):
    return math.degrees(math.acos(max(-1.0, min(1.0, a[0] * b[0] + a[1] * b[1]))))


def _brg(v):
    try:
        return _mod("twai_exec").bearing_of(v[0], v[1])
    except Exception:  # noqa: BLE001
        return 0.0


def _mem(tac, now):
    m = tac.__dict__.get("_rf1")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_rf1"] = {"tick": None, "over": None, "last": None, "n": 0}
    m["tick"] = now
    return m


def _power(tac, u):
    try:
        return max(0.0, float(tac.power(u)))
    except Exception:  # noqa: BLE001
        return float(u.get("men") or 0)


def near_foot(tac, line1, foes):
    """His foot units (not routing, alive) within RF1_NEAR_M of a line 1 unit."""
    out = []
    for e in foes or ():
        if e.get("side") != "E" or e.get("routing") or not (e.get("men") or 0) > 0 or e.get("kind") == "ship":
            continue
        try:
            if tac.db.role_of(e) not in FOOT_ROLES:
                continue
        except Exception:  # noqa: BLE001
            continue
        if any(math.hypot(e["x"] - u["x"], e["z"] - u["z"]) <= RF1_NEAR_M for u in line1):
            out.append(e)
    return out


def evaluate(tac, line1, foes):
    """(off share, weighted centre, direction from the line 1 centre, angle off the facing, foot ids) or None."""
    if not line1 or tac.anchor is None or tac.face is None:
        return None
    foot = near_foot(tac, line1, foes)
    if not foot:
        return None
    c = (sum(u["x"] for u in line1) / len(line1), sum(u["z"] for u in line1) / len(line1))
    fwd = tac.axes()[0]
    tot = off = 0.0
    for e in foot:
        w = _power(tac, e)
        v = _unit(e["x"] - c[0], e["z"] - c[1])
        tot += w
        if v is not None and _ang(fwd, v) > RF1_SECTOR_DEG:
            off += w
    if tot <= 0:
        return None
    wc = (sum(e["x"] * _power(tac, e) for e in foot) / tot, sum(e["z"] * _power(tac, e) for e in foot) / tot)
    v = _unit(wc[0] - c[0], wc[1] - c[1])
    if v is None:
        return None
    return off / tot, wc, v, _ang(fwd, v), [e["id"] for e in foot], c


def update(tac, st, line1, foes):
    """Tactician.step hook right after FACE1. Returns True on a new front. Never raises."""
    if not RF1_ON:
        return False
    try:
        return _update(tac, st, line1, foes)
    except Exception as e:  # noqa: BLE001
        try:
            if not tac.__dict__.get("_rf1_err"):
                tac.__dict__["_rf1_err"] = True
                tac.log("RF1 error: %s" % e)
        except Exception:  # noqa: BLE001
            pass
        return False


def _update(tac, st, line1, foes):
    now = int(st.get("tick") or 0)
    m = _mem(tac, now)
    LK = _mod("twai_linekeep")
    if not LK.gate(tac, st) or getattr(tac, "phase", None) not in PHASES \
            or ((getattr(tac, "battle", None) or {}).get("kind") == "naval"):
        m["over"] = None
        return False
    l1 = [u for u in line1 or () if (u.get("men") or 0) > 0 and not u.get("routing")]
    if not l1 or any(LK.melee(u, foes) for u in l1):
        m["over"] = None
        return False
    ev = evaluate(tac, l1, foes)
    if ev is None or ev[0] < RF1_SHARE or ev[3] <= RF1_SECTOR_DEG:
        m["over"] = None
        return False
    if m["over"] is None:
        m["over"] = now
    if now - m["over"] < RF1_HOLD_S or (m["last"] is not None and now - m["last"] < RF1_MIN_S):
        return False
    share, wc, v, off, ids, c = ev
    old = tac.axes()[0]
    tac.anchor = (round(c[0], 1), round(c[1], 1))
    tac.face = (tac.anchor[0] + v[0] * 300.0, tac.anchor[1] + v[1] * 300.0)
    la = tac.__dict__.get("_la1")
    if la and la.get("n") is not None:
        la["n"] = v   # LA1 keeps the new facing
    f1 = tac.__dict__.get("_face1")
    if f1:
        f1.pop("cap", None)   # FACE1b: the old cap is void, the new front is measured afresh
        f1["over"] = None
    m["last"], m["over"] = now, None
    m["n"] += 1
    tac.log("RF1: new front at his main foot %s (bearing %d -> %d, %d deg off; %d %% of his near foot power off the "
            "front)" % (", ".join(ids), round(_brg(old) or 0), round(_brg(v) or 0), round(off), round(100 * share)))
    return True
