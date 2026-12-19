"""twai_blockattack.py - BA1 (owner 22.11.): when Claude orders a pike or hoplite unit (a PHX1 block member) to attack,
the WHOLE block attacks together straight ahead; no single unit ever leaves the block. Replaces the owner rule of 21.11.
("a Claude directive for one pike unit is dropped").

Why: game test 20261122_133832. Claude asked six times to "break the enemy foot with our idle phalanx units"; PKW1
dropped every directive ("PHX1: directive for A1.3 dropped, the phalanx block stays").

Hooks only in twai_pikewall (no tactician hook): `_sort` asks `wants` for a Claude group of a block member (True: the
directive is kept, the member stays in the block), `_apply` calls `update` after the members are sorted (the target
depth of a running block attack, or None), `_battle` takes that depth for the wall, `phalanx_wish` asks `running`.
- Start: an attack directive of a block member (tac.directives, action attack) and enemy foot in front of the block
  (laterally within the block's frontage, not more than CONTACT behind its rearmost member, at most BA1_FRONT_M beyond
  it, not routing). Log "BA1: Claude ordered A1.3 to attack E1.2: the whole block advances straight into the enemy in
  front (E1.7, E1.2)". No enemy foot in front: the directive is popped, "BA1: no enemy foot in front of the block:
  directive for A1.3 ignored".
- While it runs: the block walks as one wall along fwd to the depth of the nearest enemy foot in front (it never wheels
  to a side target, Claude's target is only the trigger); each member attacks by PKW1/PHX1's rules (the PR1 contact
  pair, else the enemy in front of its slot); the AHEAD wait and the safety claims stay; the phalanx stays on. The rest
  of line 1 keeps its own place.
- The record keeps the latest end time of the member directives (directive_groups extends an attack directive while
  its target fights). End: a block member in melee ("BA1: block in contact: normal block fight", the directives are
  popped) or no attack directive left ("BA1: Claude's directive ended: the block attack stops").
  RT1 fix 30.11. (switch BA1_HOLDER_ON): a directive holder of the running attack that reaches melee is exempt from the
  wall (PKW1 "melee"), so it is no member any more; its directive is popped with the others ("block in contact").
  Before, BA1 logged "directive ended" and the directive lived on as a lone "Claude:" attack that chased a running
  bait until DIRECTIVE_MAX_S (scene 2 of test_twai_iv3: 43 m ahead of the line, out of LH1's bait leash).
  GT-ATT-1812 fix 18.12. (switch BA1_HOLD_ON, game test 20261218_151431): SO1's attack on his crossbow line 285 m away
  was dropped 3 s later ("no enemy foot in front") and the next one ended after 94 s (DIRECTIVE_MAX_S) 140 m short of
  him. Now a running attack keeps its directives at least BA1_HOLD_S ahead (until contact, at most BA1_HOLD_MAX_S), and
  an empty front window for up to BA1_GRACE_S keeps the walk to the last depth ("BA1: the enemy foot left the front
  window: ...").
  GT-ATT-1812 fix (owner: the best order wins, safety first): every tick, before the hold, a member that routs, a
  battle given up, a live exit, emergency or safety claim of another writer, or a free enemy shock rider within
  BA1_CAV_M at its flank or rear ends that member's directive at once ("BA1: safety first, ..."); the hold keeps the
  attack only against lower jobs (line re-slotting, role defaults).
  GT-ATT-1812b (twai_standoff.SO1F_ON): a block attack the stand-off started (why "SO1 ..." or "CMD6b ...") uses a front
  window of max(BA1_FRONT_M, SO1_MAX_M) (reach): his foot 250 to 300 m away under fire no longer runs the stand-off clock
  without an attack. Claude's directives and every other use keep BA1_FRONT_M.
Field only (twai_linekeep.gate through twai_pikewall), never raises. Switch BA1_ON.
"""
import twai_linekeep as LK

BA1_ON = True             # owner 22.11.: new switches on
BA1_FRONT_M = 250.0       # guessed: enemy foot this far beyond the block's rearmost member counts as in front of it
BA1_HOLDER_ON = True      # RT1 30.11.: the directive of a block attack holder in melee is popped too (the doc's end rule)
BA1_HOLD_ON = True        # GT-ATT-1812: a running block attack holds its order until contact; False = as before
BA1_HOLD_S = 10           # chosen: while it runs, the directive's end is kept at least this far ahead
BA1_HOLD_MAX_S = 300      # guessed: at most this long after its start (safety: no endless walk)
BA1_CAV_M = 80.0          # guessed: a free enemy shock rider this close, coming at the flank or rear, is a safety case
BA1_CAV_DEG = 60.0        # guessed: more than this off the member's facing is its flank or rear
BA1_GRACE_S = 10          # guessed: a running attack whose front window is empty walks on to its last depth this long


from twai_unitq import tick_or0 as _now
from twai_unitq import mem_tick as _mem_tick   # P2b B mem


def _mem(tac, now):
    return _mem_tick(tac, "_ba1", now, lambda: {"tick": None, "rec": None, "said": {}})


def _attack(rec):
    """True for a tac.directives record (directive, until, issued) of an attack."""
    try:
        return rec is not None and rec[0].get("action") == "attack" and bool(rec[0].get("target"))
    except Exception:  # noqa
        return False


def wants(tac, st, uid, g):
    """twai_pikewall._sort hook for the Claude group g of block member uid: True keeps the directive (BA1 decides in
    update), False lets PKW1 drop it as before (switch off, no attack directive). Never raises."""
    try:
        if not BA1_ON or (g or {}).get("task") != "attack":
            return False
        return _attack((getattr(tac, "directives", None) or {}).get(uid))
    except Exception:  # noqa
        return False


def running(tac, st):
    """True while a block attack runs this tick (twai_pikewall.phalanx_wish: the phalanx stays on)."""
    m = tac.__dict__.get("_ba1")
    return bool(BA1_ON and m and m.get("rec") and m["rec"].get("tick") == _now(st))


SO1_TAGS = ("SO1 ", "CMD6b ")   # GT-ATT-1812b: the "why" of a block attack the stand-off started (SO1, CMD6b's advance)


def reach(dirs=None, ids=()):
    """GT-ATT-1812b (SO1F_ON): the depth of the front window. A block attack the stand-off started (SO1 or CMD6b's
    stand-off advance; dirs None: the caller is SO1 itself) sees as far as the stand-off, max(BA1_FRONT_M, SO1_MAX_M);
    Claude's directives and every other BA1 use keep BA1_FRONT_M (an attack at his foot 280 m away under fire is no
    longer dropped). Never raises."""
    try:
        SO = LK._mod("twai_standoff")
        if not SO.SO1F_ON:
            return BA1_FRONT_M
        if dirs is not None and not any(str(((dirs.get(x) or (None,))[0] or {}).get("why") or "").startswith(SO1_TAGS)
                                        for x in ids):
            return BA1_FRONT_M
        return max(BA1_FRONT_M, float(SO.SO1_MAX_M))
    except Exception:  # noqa: BLE001
        return BA1_FRONT_M


def front(tac, foes, members, depth=None):
    """Enemy foot in front of the block (members): laterally within its frontage, from CONTACT behind its rearmost
    member to BA1_FRONT_M (depth: GT-ATT-1812b reach) beyond it, not routing; nearest along fwd first."""
    depth = BA1_FRONT_M if depth is None else depth
    fwd, lat = LK.axes(tac)
    a = tuple(getattr(tac, "anchor", None) or (0.0, 0.0))
    lo_of = lambda u: LK.dot((u["x"] - a[0], u["z"] - a[1]), lat)   # noqa: E731
    lo = min(lo_of(u) - LK.width(u) / 2.0 for u in members)
    hi = max(lo_of(u) + LK.width(u) / 2.0 for u in members)
    base = min(LK.dot(LK.p_(u), fwd) for u in members)
    c = LK.T().CONTACT
    out = []
    for e in foes:
        if e.get("routing") or not LK.foot(tac, e):
            continue
        le, pe, we = lo_of(e), LK.dot(LK.p_(e), fwd), LK.width(e) / 2.0
        if le + we >= lo and le - we <= hi and base - c <= pe <= base + depth:
            out.append(e)
    return sorted(out, key=lambda e: (LK.dot(LK.p_(e), fwd), e["id"]))


def update(tac, st, foes, members, melee_ids=()):
    """twai_pikewall._apply hook, once per tick after the members are sorted: the target depth (along fwd) of a running
    block attack, or None (no block attack: PKW1/PHX1 as before). Never raises."""
    if not BA1_ON or not members:
        return None
    try:
        return _update(tac, st, foes, members, set(melee_ids or ()))
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "BA1", e)
        return None


def _drop(tac, dirs, uids):
    for uid in uids:
        dirs.pop(uid, None)


def _safety(tac, st, foes, u, now):
    """GT-ATT-1812 fix (owner 18.12.: the best order wins, safety first): why the block attack must let member u go
    now, or None. Rout; the battle given up (GUA1, tac.hopeless); a live twai_arbclaim claim of class exit, emergency
    or safety by another writer than the wall (PKW1) or REAR1; a free enemy shock rider within BA1_CAV_M coming at its
    flank or rear (more than BA1_CAV_DEG off its facing)."""
    if u.get("routing"):
        return "rout"
    if getattr(tac, "hopeless", False):
        return "the battle is given up"
    try:
        ACL = LK._mod("twai_arbclaim")
        c = ACL.claim_of(tac, u["id"], now)
        if c and c.get("cls") in ("exit", "emergency", "safety") \
                and not str(c.get("why") or "").startswith(("PKW1", "REAR1", "BA1")):
            return "%s claim of %s" % (c.get("cls"), c.get("src"))
    except Exception:  # noqa
        pass
    fv = LK._mod("twai_unitq").facing_vec(u.get("bearing"))
    own = tac.own(st)
    for e in foes:
        if not callable(getattr(tac, "is_free_cav", None)) or not tac.is_free_cav(e, own, True):
            continue
        d = LK.d_(LK.p_(u), LK.p_(e))
        if d > BA1_CAV_M or d < 1.0 or fv is None or not tac.approaching(e, u):
            continue
        dx, dz = (e["x"] - u["x"]) / d, (e["z"] - u["z"]) / d
        if fv[0] * dx + fv[1] * dz < LK._mod("math").cos(LK._mod("math").radians(BA1_CAV_DEG)):
            return "enemy rider %s comes at its flank or rear (%d m)" % (e["id"], round(d))
    return None


def _safety_first(tac, st, foes, members, dirs, m, now):
    for u in members:
        if not _attack(dirs.get(u["id"])):
            continue
        why = _safety(tac, st, foes, u, now)
        if why:
            dirs.pop(u["id"], None)
            LK.say(tac, m["said"], u["id"], ("safety", why.split(" ")[0]),
                   "BA1: safety first, %s leaves the block attack (%s)" % (u["id"], why))


def _update(tac, st, foes, members, melee_ids):
    now = _now(st)
    m = _mem(tac, now)
    dirs = getattr(tac, "directives", None)
    if dirs is None:
        return None
    if BA1_HOLD_ON:   # GT-ATT-1812 fix: safety first, a member whose safety fires leaves the held attack at once
        _safety_first(tac, st, foes, members, dirs, m, now)
    live = sorted(u["id"] for u in members if _attack(dirs.get(u["id"])))
    rec = m["rec"]
    held = sorted(x for x in melee_ids if x in (rec or {}).get("by", ()) and _attack(dirs.get(x))) \
        if BA1_HOLDER_ON else []   # RT1: holders of the running attack now in melee (exempt, so no members)
    if not live and not held:
        if rec is not None:
            m["rec"] = None
            tac.log("BA1: Claude's directive ended: the block attack stops")
        return None
    keys = tuple((uid, dirs[uid][2]) for uid in live + held)
    if melee_ids or any(LK.melee(u, foes) for u in members):
        _drop(tac, dirs, live + held)
        m["rec"] = None
        LK.say(tac, m["said"], "contact", keys, "BA1: block in contact: normal block fight")
        return None
    ahead = front(tac, foes, members, reach(dirs, live))   # GT-ATT-1812b: a stand-off attack sees as far as SO1
    if not ahead and BA1_HOLD_ON and rec is not None and rec.get("depth") is not None and live \
            and now - rec.get("seen", now) <= BA1_GRACE_S:
        # GT-ATT-1812: a running attack loses its front for a moment (frontage or depth window at the edge): it walks on
        LK.say(tac, m["said"], "grace", rec["start"], "BA1: the enemy foot left the front window: the block walks on to "
               "its last depth for up to %d s" % BA1_GRACE_S)
        rec.update(tick=now, until=max(dirs[x][1] for x in live), by=live)
        return rec["depth"]
    if not ahead:
        for uid in live:
            LK.say(tac, m["said"], uid, ("ignored", dirs[uid][2]),
                   "BA1: no enemy foot in front of the block: directive for %s ignored" % uid)
        _drop(tac, dirs, live)
        m["rec"] = None
        return None
    if rec is None:
        rec = m["rec"] = {"start": now, "logged": set()}
    ids = ", ".join(e["id"] for e in ahead[:4])
    for uid in live:
        d, _until, t0 = dirs[uid]
        key = (uid, d.get("target"), t0)
        if key not in rec["logged"]:
            rec["logged"].add(key)
            tac.log("BA1: Claude ordered %s to attack %s: the whole block advances straight into the enemy in front "
                    "(%s)" % (uid, d.get("target"), ids))
    fwd = LK.axes(tac)[0]
    if BA1_HOLD_ON and now - rec["start"] <= BA1_HOLD_MAX_S:
        # GT-ATT-1812: the order holds until contact (the walk of 200 m and more outlasted the 60 to 90 s directive)
        for uid in live:
            d, until, t0 = dirs[uid]
            if until < now + BA1_HOLD_S:
                dirs[uid] = (d, now + BA1_HOLD_S, t0)
    depth = LK.dot(LK.p_(ahead[0]), fwd)
    rec.update(tick=now, until=max(dirs[x][1] for x in live), by=live, front=[e["id"] for e in ahead], depth=depth,
               seen=now)
    return depth
