"""twai_brace.py - WS1b (owner report 02.12.2026, game test 20261202_003728): pikes and hoplites keep their brace.

Why: shortly before the impact the pike A1.2 got a new wall slot about 45 m sideways ("WS1: slots", "PA1 goes round
A1.21 on the way to the slot"), PR1 paired it by distance with E1.16 at 67 m while E1.2 stood in front, and BA2 changed
its target five times in 20 s. In Rome 2 a pike unit that moves or re-forms raises its pikes: the enemy did not run
into the pikes and attacked them frontally. The earlier good battle (20261201_182202): one straight attack on E1.3 from
59 m, no target change.

Rule (switch WS1B_ON, field battles only, twai_linekeep.gate):
- Brace: a PKW1/PHX1 block member (twai_alone.block: all own pikes and hoplites), not routing, not withdrawn, gets a
  brace when a non-routing enemy within WS1B_M lies in its front arc (WS1B_ARC_DEG around the army forward axis or its
  own facing) and came at least WS1B_CLOSE_M closer since the last tick (and is not reported standing). The nearest
  such enemy is its front foe. The brace ends at real melee (NR1 touching and fighting: NR1 takes over), when the front
  foe is gone or routs (another closing enemy in front takes over), is farther than WS1B_KEEP_M, or has not come
  WS1B_STALL_M closer for WS1B_STALL_S (he stopped: the engine leads again).
- braced(tac, st, uid): the front foe id while braced, else None. Computed once per tick (memo on st["tick"]), so the
  tactician (PHX1 phalanx wish) and the late order pass see the same brace.
- freeze(tac, ex, st, orders): late pass in twai_general2.Commander.tick right after ALN1, before NR1. A braced unit
  keeps one order until the brace ends: an attack on its front foe goes through; every other move, halt or attack
  (new wall slot, PA1 detour, ESC1 face, ALN1 close-up, BA2/PR1 re-target, DP1 width re-form) is replaced by the
  order fixed at the brace start: its last attack on the front foe, else (standing with the foe in its front arc) its
  last halt or a pure halt, else a straight attack on the front foe. withdraw, rout, keep and release pass.
- front_foe(tac, st, u, foes, reach): shared with PR1b (twai_pairfront), never an enemy that fights another own unit:
  the braced front foe, else the BA2 target of the last ticks in the front arc, else the nearest enemy of foes straight
  ahead in its lane (half width + WS1B_LANE_M) within reach.
- PHX1 (twai_pikewall.phalanx_wish): a braced member keeps the phalanx on.
- BA2c (fix 05.12.2026, twai_blocktarget.walks_off, own switch BA2C_ON): a block member is never braced against, and
  front_foe never gives it, an enemy that would walk it off the block's front. A latched brace stays until impact (a
  wall slot that moves under it is the WS1b case). Riders as before (A2b).
- WS1b fix 09.12. (switch WS1B_SET_ON, owner game test 20261209_010139: village blocks turned their back shortly before
  the impact; VIL4e wait_face re-faced on every new charger and back to the street, VIL5 brace re-formed to the
  enemy's angle, ESC1 faced, VIL4e moved to the slot): in a village or city defence (AI defends) every own melee foot
  unit on the ground that is no block member and not in a fall back group is braced too when it stands with a known
  facing and a closing enemy within WS1B_SET_M lies in its own front arc. Its order is not even an attack on the
  front foe: no new order until NR1 touching and fighting plus twai_spearwait.SW1_STRIKE_S (owner value, 5 s); then
  the brace ends and the modules' attack and RP1 rhythm follow.
Logs: "WS1b: A1.2 braced against E1.2 (55 m, closing): keeps its spot, facing and target until contact", "WS1b: A1.2
keeps its brace against E1.2 (48 m): move order dropped, keeps halt", "WS1b: A1.2 brace against E1.2 ends (...)".
State tac._ws1b. Never raises ("WS1b error: ..." once).
"""
import math
import sys

WS1B_ON = True           # owner 17.11.: new switches on (the owner turns it off if his game test shows a problem)
WS1B_M = 60.0            # guessed, owner to tune: a closing enemy this close in front of a block member braces it
WS1B_KEEP_M = 75.0       # guessed, owner to tune: the brace ends when the front foe is farther than this (hysteresis)
WS1B_ARC_DEG = 60.0      # front arc around the army forward axis or the unit's facing (PK1_FRONT_DEG)
WS1B_CLOSE_M = 0.3       # guessed: closing = the enemy came at least this much closer since the last tick
WS1B_STALL_M = 1.0       # guessed: the brace waits while the front foe comes at least this much closer ...
WS1B_STALL_S = 10        # guessed, owner to tune: ... within this many seconds; else he stopped and the brace ends
WS1B_LANE_M = 20.0       # PR1b lane: lateral offset within the half width + this (PG1_LANE_M)
WS1B_SET_ON = True       # WS1b fix 09.12. (game test 20261209_010139): village and city defence blocks absorb a charge
WS1B_SET_CLOSE_M = 2.0   # WS1b fix 09.12. (2), guessed: a settlement brace needs a run or charge (this much closer per
                         # tick, about 2 m/s), not any approach: a walking enemy passing in front froze reserves
WS1B_SET_M = 40.0        # guessed (brief): a closing enemy this close in a settlement block's own front arc braces it
NEVER = ("withdraw", "rout", "keep", "release")
FB_NAMES = ("Fall back ", "SG1 mouth ", "Rearguard ")   # RG1 FB_PREFIX: the walls-lost fall back always goes out


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return float(u["x"]), float(u["z"])


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _deg(v, w):
    nv, nw = math.hypot(*v), math.hypot(*w)
    if nv < 1e-6 or nw < 1e-6:
        return 0.0
    c = (v[0] * w[0] + v[1] * w[1]) / (nv * nw)
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


def _now(st):
    return int(st.get("tick") or 0)


def _mem(tac, now):
    m = tac.__dict__.get("_ws1b")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_ws1b"] = {"tick": None, "done": None, "lat": {}, "prev": {}, "said": {}, "err": False}
    m["tick"] = now
    return m


def _err(tac, where, e):
    try:
        m = tac.__dict__.get("_ws1b") or {}
        if not m.get("err"):
            m["err"] = True
            tac.log("WS1b error: %s: %s: %s" % (where, type(e).__name__, e))
    except Exception:  # noqa
        pass


def _say(tac, m, uid, key, text):
    if m["said"].get(uid) != key:
        m["said"][uid] = key
        tac.log(text)


def in_front(tac, u, e, fwd=None):
    """e lies within WS1B_ARC_DEG of the army forward axis or of u's facing, seen from u."""
    v = (float(e["x"]) - float(u["x"]), float(e["z"]) - float(u["z"]))
    fwd = fwd or _mod("twai_linekeep").axes(tac)[0]
    if _deg(fwd, v) <= WS1B_ARC_DEG:
        return True
    b = u.get("bearing")
    if b is None:
        return False
    r = math.radians(float(b))
    return _deg((math.sin(r), math.cos(r)), v) <= WS1B_ARC_DEG


def _ahead(u, e):
    """WS1b fix: e lies within WS1B_ARC_DEG of u's own facing (no army axis in a settlement)."""
    b = u.get("bearing")
    if b is None:
        return False
    r = math.radians(float(b))
    return _deg((math.sin(r), math.cos(r)), (float(e["x"]) - float(u["x"]), float(e["z"]) - float(u["z"]))) \
        <= WS1B_ARC_DEG


def settle(tac, st):
    """WS1b fix: True in the battle step of a village or city defence (the AI defends). Never raises."""
    if not WS1B_SET_ON or st.get("phase") == "deploy" or getattr(tac, "hopeless", False):
        return False
    try:
        if callable(getattr(tac, "siege_def", None)) and tac.siege_def():
            return True
        return bool(_mod("twai_village").village(tac)) and (getattr(tac, "battle", None) or {}).get("ai") == "defender"
    except Exception:  # noqa
        return False


def _set_units(tac, st, skip, bid):
    """WS1b fix: own melee foot on the ground (no rider, missile unit, general, wall unit, block member)."""
    FA, out = _mod("twai_faceflank"), []
    for u in st.get("units") or ():
        if u.get("side") != "A" or u.get("kind") != "inf" or u.get("general") or u.get("routing") \
                or (u.get("men") or 0) <= 0 or u["id"] in skip or u["id"] in bid:
            continue
        if FA._role(tac, u) in FA.MISSILE_ROLES + ("general",):
            continue
        el = getattr(tac, "elevated", None)
        if callable(el) and el(u) is True:
            continue
        out.append(u)
    return out


def _strike():
    try:
        return float(_mod("twai_spearwait").SW1_STRIKE_S)   # owner value: strike back this long after the impact
    except Exception:  # noqa
        return 5.0


def _update(tac, st):
    """The brace records {uid: {"foe", "t0", "best", "bt", "order"}} of this tick (computed once per tick)."""
    now = _now(st)
    m = _mem(tac, now)
    if m["done"] == now:
        return m["lat"]
    m["done"] = now
    fld = WS1B_ON and _mod("twai_linekeep").gate(tac, st)
    setl = WS1B_ON and settle(tac, st)   # WS1b fix 09.12.
    if not (fld or setl):
        m["lat"], m["prev"] = {}, {}
        return m["lat"]
    AL, NR, BT = _mod("twai_alone"), _mod("twai_noretreat"), _mod("twai_blocktarget")
    foes = AL.his(tac, st)
    fby = {e["id"]: e for e in foes}
    fwd = _mod("twai_linekeep").axes(tac)[0] if fld else None
    skip = set(getattr(tac, "withdrawn", None) or ()) | set(getattr(tac, "hands_off", None) or ())
    skip |= set(getattr(tac, "retreating", None) or {})
    lat, prev, newprev = m["lat"], m["prev"], {}
    blk = [u for u in AL.block(tac, st) if not u.get("routing") and u["id"] not in skip
           and (u.get("men") or 0) > 0] if fld else []
    sset = _set_units(tac, st, skip, {u["id"] for u in blk}) if setl else []
    sids = {u["id"] for u in sset}
    for uid in [x for x in lat if x not in {u["id"] for u in blk} | sids]:
        lat.pop(uid, None)
    for u in blk + sset:
        uid, here = u["id"], _p(u)
        dist = {e["id"]: _d(here, _p(e)) for e in foes}
        newprev[uid] = {k: v for k, v in dist.items() if v <= WS1B_KEEP_M + 30.0}
        near = NR.touching(u, foes)
        L = lat.get(uid)
        if near and NR.fighting(tac, u, now, near) and L and L.get("set"):   # WS1b fix: contact + SW1_STRIKE_S
            hit = L.setdefault("hit", now)
            if now - hit < _strike():
                _say(tac, m, uid, ("hit", L["foe"]), "WS1b: %s takes the charge of %s standing (contact): no new "
                     "order for %.0f s" % (uid, L["foe"], _strike()))
                continue
            lat.pop(uid, None)
            _say(tac, m, uid, ("end", L["foe"]), "WS1b: %s brace against %s ends (contact %.0f s ago: the attack "
                 "rhythm starts)" % (uid, L["foe"], now - hit))
            continue
        if near and NR.fighting(tac, u, now, near):
            if L:
                lat.pop(uid, None)
                _say(tac, m, uid, ("end", L["foe"]), "WS1b: %s brace against %s ends (melee with %s: NR1 takes over)"
                     % (uid, L["foe"], ", ".join(e["id"] for e in near)))
            continue
        if L:
            e = fby.get(L["foe"])
            why = None
            if e is None:
                why = "%s gone or routing" % L["foe"]
            elif dist[e["id"]] > WS1B_KEEP_M:
                why = "%s %.0f m away" % (L["foe"], dist[e["id"]])
            elif dist[e["id"]] < L["best"] - WS1B_STALL_M:
                L["best"], L["bt"] = dist[e["id"]], now
            elif now - L["bt"] >= WS1B_STALL_S:
                why = "%s stopped %.0f m away for %d s" % (L["foe"], dist[e["id"]], WS1B_STALL_S)
            if why is None:
                continue
            lat.pop(uid, None)
            _say(tac, m, uid, ("end", L["foe"]), "WS1b: %s brace against %s ends (%s)" % (uid, L["foe"], why))
        old = prev.get(uid) or {}
        if uid in sids:   # WS1b fix 09.12.: a standing settlement block, the charger in its own front arc
            if u.get("moving") or u.get("bearing") is None:
                continue
            cands = [e for e in foes if dist[e["id"]] <= WS1B_SET_M and e.get("moving") is not False
                     and e["id"] in old and old[e["id"]] - dist[e["id"]] >= WS1B_SET_CLOSE_M and _ahead(u, e)]
            if cands:
                e = min(cands, key=lambda x: (dist[x["id"]], x["id"]))
                lat[uid] = {"foe": e["id"], "t0": now, "best": dist[e["id"]], "bt": now, "order": None, "set": True}
                _say(tac, m, uid, ("on", e["id"]), "WS1b: %s braced against %s (%.0f m, closing, settlement block): "
                     "stands, no new order until contact + %.0f s" % (uid, e["id"], dist[e["id"]], _strike()))
            continue
        cands = [e for e in foes if dist[e["id"]] <= WS1B_M and e.get("moving") is not False
                 and e["id"] in old and old[e["id"]] - dist[e["id"]] >= WS1B_CLOSE_M and in_front(tac, u, e, fwd)]
        cands = BT.keep_front(tac, st, uid, cands, "WS1b brace")   # BA2c (own switch): never a foe off its slot
        if not cands:
            continue
        e = min(cands, key=lambda x: (dist[x["id"]], x["id"]))
        lat[uid] = {"foe": e["id"], "t0": now, "best": dist[e["id"]], "bt": now, "order": None}
        _say(tac, m, uid, ("on", e["id"]), "WS1b: %s braced against %s (%.0f m, closing): keeps its spot, facing and "
             "target until contact" % (uid, e["id"], dist[e["id"]]))
    m["prev"] = newprev
    return lat


def braced(tac, st, uid):
    """The front foe id of a braced block member this tick, else None. Never raises."""
    if not WS1B_ON:
        return None
    try:
        return (_update(tac, st).get(uid) or {}).get("foe")
    except Exception as e:  # noqa: BLE001
        _err(tac, "braced", e)
        return None


def front_foe(tac, st, u, foes, reach):
    """Shared with PR1b: the enemy in front of block member u, never one that touches another own unit (PG1b): its
    braced front foe, else its BA2 target of the last ticks in the front arc within reach, else the nearest enemy of
    foes straight ahead in its lane (lateral offset along the army axes within its half width + WS1B_LANE_M) within
    reach (None)."""
    NR = _mod("twai_noretreat")
    others = [a for a in tac.own(st) if a["id"] != u["id"]]
    ids = {e["id"]: e for e in foes if not any(NR.touching(a, [e]) for a in others)}   # bound to another own unit: no
    b = braced(tac, st, u["id"])
    if b in ids:
        return b
    LK = _mod("twai_linekeep")
    (fwd, lat), here = LK.axes(tac), _p(u)
    x, BT = (((tac.__dict__.get("_ba2") or {}).get("map")) or {}).get(u["id"]), _mod("twai_blocktarget")
    if x in ids and BT.held(tac, u["id"], _now(st)) and _d(here, _p(ids[x])) <= reach \
            and in_front(tac, u, ids[x], fwd) and not BT.walks_off(tac, st, u["id"], ids[x]):   # BA2c (own switch)
        return x
    half = 0.5 * LK.width(u) + WS1B_LANE_M
    c = []
    for e in ids.values():
        v = (float(e["x"]) - here[0], float(e["z"]) - here[1])
        if e.get("routing") or _d(here, _p(e)) > reach or v[0] * fwd[0] + v[1] * fwd[1] <= 0.0 \
                or abs(v[0] * lat[0] + v[1] * lat[1]) > half or BT.walks_off(tac, st, u["id"], e):   # BA2c
            continue
        c.append(e)
    return min(c, key=lambda e: (_d(here, _p(e)), e["id"]))["id"] if c else None


def _first(tac, ex, u, foe, o, fby):
    """The order a unit keeps from the brace start: its last attack on the front foe, else (standing with the foe in
    its facing arc) its last halt or a pure halt, else a straight attack on the front foe."""
    prev = (getattr(ex, "last", None) or {}).get(u["id"])
    if prev and prev[0] == "attack" and len(prev) > 1 and prev[1] == foe:
        return prev
    e = fby.get(foe)
    b = u.get("bearing")
    facing = e is not None and b is not None and _deg(
        (math.sin(math.radians(float(b))), math.cos(math.radians(float(b)))),
        (float(e["x"]) - float(u["x"]), float(e["z"]) - float(u["z"]))) <= WS1B_ARC_DEG
    if not u.get("moving") and facing:
        return prev if prev and prev[0] == "halt" else ("halt",)
    return ("attack", foe, o[2] if o and o[0] == "attack" and len(o) > 2 else None)


def freeze(tac, ex, st, orders):
    """twai_general2.Commander.tick hook right after ALN1: a braced block member keeps its order until contact.
    Returns the orders. Never raises."""
    if not WS1B_ON or not orders:
        return orders
    try:
        lat = _update(tac, st)
        if not lat:
            return orders
        m = _mem(tac, _now(st))
        by = st.get("by_id") or {}
        fby = {e["id"]: e for e in _mod("twai_alone").his(tac, st)}
        out = dict(orders)
        for uid, L in lat.items():
            o, u = orders.get(uid), by.get(uid)
            if not o or u is None or o[0] in NEVER:
                continue
            foe = L["foe"]
            if L.get("set") and str((((getattr(ex, "mem", None) or {}).get(uid) or {}).get("group") or {}).get(
                    "name") or "").startswith(FB_NAMES):
                continue   # WS1b fix: the walls-lost fall back outranks the brace
            if o[0] == "attack" and len(o) > 1 and o[1] == foe and not L.get("set"):   # fix: settlement: no new order
                L["order"] = o
                continue
            if L.get("order") is None:
                L["order"] = _first(tac, ex, u, foe, o, fby)
            if o != L["order"]:
                out[uid] = L["order"]
                d = _d(_p(u), _p(fby[foe])) if foe in fby else 0.0
                _say(tac, m, uid, ("keep", foe),"WS1b: %s keeps its brace against %s (%.0f m): %s order dropped, "
                     "keeps %s" % (uid, foe, d, o[0], "attack on %s" % L["order"][1] if L["order"][0] == "attack"
                                   else L["order"][0]))
        return out
    except Exception as e:  # noqa: BLE001
        _err(tac, "freeze", e)
        return orders
