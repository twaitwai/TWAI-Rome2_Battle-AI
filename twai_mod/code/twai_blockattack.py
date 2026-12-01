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
Field only (twai_linekeep.gate through twai_pikewall), never raises. Switch BA1_ON.
"""
import twai_linekeep as LK

BA1_ON = True             # owner 22.11.: new switches on
BA1_FRONT_M = 250.0       # guessed: enemy foot this far beyond the block's rearmost member counts as in front of it
BA1_HOLDER_ON = True      # RT1 30.11.: the directive of a block attack holder in melee is popped too (the doc's end rule)


def _now(st):
    return st.get("tick") or 0


def _mem(tac, now):
    m = tac.__dict__.get("_ba1")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_ba1"] = {"tick": None, "rec": None, "said": {}}
    m["tick"] = now
    return m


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


def front(tac, foes, members):
    """Enemy foot in front of the block (members): laterally within its frontage, from CONTACT behind its rearmost
    member to BA1_FRONT_M beyond it, not routing; nearest along fwd first."""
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
        if le + we >= lo and le - we <= hi and base - c <= pe <= base + BA1_FRONT_M:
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


def _update(tac, st, foes, members, melee_ids):
    now = _now(st)
    m = _mem(tac, now)
    dirs = getattr(tac, "directives", None)
    if dirs is None:
        return None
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
    ahead = front(tac, foes, members)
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
    rec.update(tick=now, until=max(dirs[x][1] for x in live), by=live, front=[e["id"] for e in ahead])
    return LK.dot(LK.p_(ahead[0]), fwd)
