"""twai_enemyview.py - VIS1 (owner 26.11.): TWAI uses only enemies it knows, never positions it cannot see.

Owner rules: an enemy is known when
  a. it is visible now (state field "visible" is not False): counted at its real position;
  b. it is hidden but shoots: counted at its real position while it shoots (VIS1_SHOOT_HOLD_S after the last shot);
  c. it was seen (or caught shooting) before and is out of sight now: a ghost at its LAST SEEN position, with the men,
     type and routing flag as last seen, until it is seen again;
  d. never seen: not known, not counted anywhere;
  e. a ghost is dropped when an own living land unit comes within VIS1_REVEAL_M of its spot and it is not visible.
A ghost is also dropped when the state lists its unit with no men or no longer lists it (it died; no position used).

Shooting (Python only): the bridge reads "ammo" (ammo_left) every 5 ticks per unit (EXTRA_EVERY in the Lua bridge).
ammo scales with the men (pila foot: ammo == men), so a drop counts as a shot only when it is more than the casualties
explain: (old ammo - ammo) - (old men - men) * (old ammo / old men) > max(1, old ammo / old men). Without the extra
fields (twai_noextra.txt, ammo None) no shooter is found. Own units' under_fire is not used (matching it to a hidden
enemy would need the hidden position).

Views (the original state dicts for visible units, copies for ghosts and shooters; st["units"] and the unit dicts
are never changed; update caches the view of the tick in st["vis1"] = {"tick", "units", "by_id"}, so code without tac
passes tac=None and still gets it; tac None and no cache: the visible-only view):
  known(tac, st)  -> the known enemies of this tick: visible E units (any men, ships too), hidden shooters (copy,
                     "shooting": True) and ghosts (copy, "ghost": True, "visible": False, "moving": False,
                     "seen_tick"). Never-seen hidden enemies are not in it.
  units(tac, st)  -> st["units"] with each side E unit replaced by its known view (hidden unknown ones left out);
                     order kept. Off (VIS1_ON False): st["units"] itself (old behaviour).
  vis_units(tac, st) -> st["units"] without side E units that are not visible (for attack pickers: never a ghost).
  by_id(tac, st)  -> {id: unit} over units(tac, st). get(tac, st, uid) -> the known view of one unit or None.
Attack orders never go to a ghost: pickers use visible units (tac.foes, vis_units); the executor also drops attacks
on targets that are not visible (twai_exec.normalize_plan), so a hidden shooter is counted but not attacked.
update(tac, st) runs once per state (Tactician.step hook at its start); every view calls it too, so the Commander's
code before Tactician.step (start plan, local plan, reviews) sees the same memory. Memory tac._vis1, reset when the
tick goes back (a new battle). Logs "VIS1: ..." at most once per VIS1_LOG_S per enemy and kind. Never raises.
"""
import math

VIS1_ON = True
VIS1_REVEAL_M = 40.0      # e.: an own unit this near a ghost's spot that does not see it there drops the ghost. tac.db
                          # has no spotting distance in metres (only "spot" average/good/excellent_scouting and
                          # hiding_scalar); 40 m proposed by Claude, owner to confirm.
VIS1_SHOOT_HOLD_S = 8     # b.: a hidden shooter stays known at its real position this long after its last shot
                          # (ammo is read every 5 ticks, plus margin; chosen)
VIS1_LOG_S = 20           # at most one log line per enemy and kind in this many game seconds


def _now(st):
    try:
        return int(st.get("tick") or 0)
    except (TypeError, ValueError):
        return 0


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _alive_land(u):
    return u.get("kind") != "ship" and (u.get("men") or 0) > 0 and not u.get("routing")


def _mem(tac, now):
    m = tac.__dict__.setdefault("_vis1", {})
    if m.get("tick") is not None and now < m["tick"]:   # a new battle
        m.clear()
    m["tick"] = now
    for k in ("seen", "ammo", "shot", "said"):
        m.setdefault(k, {})
    m.setdefault("ghost", set())
    return m


def _say(tac, m, uid, kind, now, text):
    k = (uid, kind)
    if now - m["said"].get(k, -10 ** 9) < VIS1_LOG_S:
        return
    m["said"][k] = now
    try:
        tac.log(text)
    except Exception:  # noqa: BLE001
        pass


def _shot(prev, ammo, men):
    """True when the ammo drop since prev (ammo, men) is more than the casualties explain."""
    a0, n0 = prev[0], prev[1]
    if a0 is None or ammo is None or ammo >= a0:
        return False
    per = a0 / n0 if n0 and n0 > 0 else 1.0
    lost = max(0.0, (n0 or 0) - (men or 0))
    if lost <= 0:   # no men lost: every drop is a shot (artillery fires one shot per read, owner 26.11.)
        return a0 - ammo >= 1
    return (a0 - ammo) - lost * per > max(1.0, per)


def update(tac, st):
    """One tick of memory (once per state object). Returns the known list. Never raises."""
    if not VIS1_ON or st is None:
        return None
    if st.get("units") is None:   # a partial state (tests, stubs): no memory change
        return []
    try:
        now = _now(st)
        m = _mem(tac, now)
        if m.get("done") == (now, id(st)) and (st.get("vis1") or {}).get("tick") == st.get("tick"):
            return m["known"]
        return _update(tac, st, m, now)
    except Exception as e:  # noqa: BLE001
        try:
            m = tac.__dict__.setdefault("_vis1", {})
            if not m.get("err"):
                m["err"] = True
                tac.log("VIS1 error: %s" % e)
        except Exception:  # noqa: BLE001
            pass
        m = tac.__dict__.get("_vis1") or {}
        return m.get("known") or [u for u in st.get("units") or () if u.get("side") == "E"
                                  and u.get("visible") is not False]


def _update(tac, st, m, now):
    units = st.get("units") or []
    enemies = [u for u in units if u.get("side") == "E"]
    present = {u["id"]: u for u in enemies}
    known, kid = [], set()
    for e in enemies:
        uid = e["id"]
        ammo, men = _num(e.get("ammo")), _num(e.get("men"))
        prev = m["ammo"].get(uid)
        if ammo is not None:
            if prev is not None and _shot(prev, ammo, men):
                m["shot"][uid] = (now, prev[0], ammo)
            if prev is None or prev[0] != ammo or prev[1] != men:
                m["ammo"][uid] = (ammo, men, now)
        vis = e.get("visible") is not False
        sh = m["shot"].get(uid)
        shooting = not vis and sh is not None and now - sh[0] <= VIS1_SHOOT_HOLD_S and e.get("kind") != "ship"
        if not (vis or shooting):
            continue
        if (e.get("men") or 0) <= 0:   # dead and seen: nothing to remember
            m["seen"].pop(uid, None)
            m["ghost"].discard(uid)
            if vis:
                known.append(e)
                kid.add(uid)
            continue
        if e.get("kind") != "ship":
            m["seen"][uid] = dict(e, seen_tick=now)
        if shooting:
            v = dict(e, shooting=True)
            _say(tac, m, uid, "shoot", now, "VIS1: hidden %s shoots (ammo %d -> %d), counted at its position (%d, %d)"
                 % (uid, round(sh[1]), round(sh[2]), round(float(e["x"])), round(float(e["z"]))))
        else:
            v = e
        if uid in m["ghost"]:
            m["ghost"].discard(uid)
        known.append(v)
        kid.add(uid)
    own = [u for u in units if u.get("side") == "A" and _alive_land(u)]
    for uid in list(m["seen"]):
        if uid in kid:
            continue
        g = m["seen"][uid]
        real = present.get(uid)
        if real is None or (real.get("men") or 0) <= 0:   # it died out of sight (no position used)
            m["seen"].pop(uid)
            m["ghost"].discard(uid)
            continue
        gp = (float(g["x"]), float(g["z"]))
        near = min(own, key=lambda u: math.hypot(float(u["x"]) - gp[0], float(u["z"]) - gp[1]), default=None)
        dn = math.hypot(float(near["x"]) - gp[0], float(near["z"]) - gp[1]) if near is not None else None
        if dn is not None and dn <= VIS1_REVEAL_M:
            m["seen"].pop(uid)
            m["ghost"].discard(uid)
            _say(tac, m, uid, "drop", now, "VIS1: %s not found at its last seen spot (%d, %d), %s %d m away, memory "
                 "dropped" % (uid, round(gp[0]), round(gp[1]), near["id"], round(dn)))
            continue
        if uid not in m["ghost"]:
            m["ghost"].add(uid)
            _say(tac, m, uid, "ghost", now, "VIS1: %s out of sight, counted at its last seen spot (%d, %d), %d men "
                 "(seen tick %d)" % (uid, round(gp[0]), round(gp[1]), g.get("men") or 0, g.get("seen_tick", now)))
        known.append(dict(g, ghost=True, visible=False, moving=False, shooting=False))
        kid.add(uid)
    m["known"] = known
    m["done"] = (now, id(st))
    kn = {e["id"]: e for e in known}
    vu = [kn[u["id"]] if u.get("side") == "E" else u for u in units if u.get("side") != "E" or u["id"] in kn]
    st["vis1"] = {"tick": st.get("tick"), "units": vu, "by_id": {u["id"]: u for u in vu}}
    return known


def _view(tac, st):
    """(units, by_id) of the known view of this state, cached in st["vis1"] by update; tac None and no cache: the
    visible-only view (never a hidden position)."""
    c = st.get("vis1")
    if (c is None or c.get("tick") != st.get("tick")) and tac is not None:
        update(tac, st)
        c = st.get("vis1")
    if c is not None and c.get("tick") == st.get("tick"):
        return c["units"], c["by_id"]
    us = vis_units(tac, st)
    return us, {u["id"]: u for u in us}


def known(tac, st):
    """Known enemies of this tick (see the module docstring). Off: every side E unit of the state (old view)."""
    if not VIS1_ON:
        return [u for u in (st or {}).get("units") or () if u.get("side") == "E"]
    if st is None:
        return []
    return [u for u in _view(tac, st)[0] if u.get("side") == "E"]


def units(tac, st):
    """st["units"] with side E units replaced by their known view; hidden unknown ones left out. Off: st["units"]."""
    if not VIS1_ON or st is None:
        return (st or {}).get("units") or []
    return _view(tac, st)[0]


def vis_units(tac, st):
    """st["units"] without hidden side E units (attack pickers: never a ghost or a hidden unit). Off: st["units"]."""
    us = (st or {}).get("units") or []
    if not VIS1_ON:
        return us
    return [u for u in us if u.get("side") != "E" or u.get("visible") is not False]


def by_id(tac, st):
    """{id: unit} over units(tac, st). Off: st["by_id"]."""
    if not VIS1_ON or st is None:
        return (st or {}).get("by_id") or {}
    if "units" not in st:   # a partial state (by_id only): own units and visible enemies
        return {k: u for k, u in (st.get("by_id") or {}).items() if u.get("side") != "E" or u.get("visible") is not False}
    return _view(tac, st)[1]


def get(tac, st, uid):
    """The known view of one unit (own units as they are), None for an unknown enemy. Off: st["by_id"].get(uid)."""
    return by_id(tac, st).get(uid)


def is_ghost(u):
    return bool(u and u.get("ghost"))


def ghosts(tac, st):
    """The ghosts of this tick (empty when off)."""
    return [e for e in known(tac, st) if e.get("ghost")] if VIS1_ON else []
