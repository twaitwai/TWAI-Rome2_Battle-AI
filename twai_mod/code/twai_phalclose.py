"""twai_phalclose.py - PHC1 (game test 20261130_151845 battle 1, TWAI attacks): the phalanx closes the last metres.

Why: B1 phase b (t=619-717) the block stood ragged in front of his line, trace "phalanx holds in melee (NR1d)": A1.2
14 to 20 m from E1.2 for 100 s, lost 6 men, PR1/PA2/RP1 attack orders were replaced by "keep". twai_noretreat.gate
latches a phalanx while any enemy is within T.CONTACT (25 m) and phalanx_hold refreshes the latch every tick, so the
hold never ended. Phase a: BA2 slot targets flipped every ~8 s, PH3 switched the phalanx off ("disengage") when H2
sent a block member back to its line slot at contact.

Rules (switch PHC1_ON):
1. `close` (hook in twai_noretreat.gate before phalanx_hold): a held phalanx with no enemy within NR_CLOSE_M (8 m) and
   no losses on either side (the unit and every enemy within contact) for PHC1_CALM_S gets ONE ("attack", enemy,
   "melee"): the enemy of its own attack order when that one is in contact, else the enemy in front (NR1d's pick).
   Again at the earliest after PHC1_REARM_S. Only at a value (MK1's unit ratio against the enemies in contact) of at
   least PHC1_MIN_R, else NR1d's hold as before. The NR1d latch stays set (the next tick keeps the attack running).
2. `wish` (hook in twai_phaltruth._adjust): the phalanx is on for PHC1_ON_S after such an attack (owner: on before the
   melee, never off for the attack).
3. `keeps_slot` (hook in twai_phaltruth._adjust): a block member whose group is a "Line 1..." move (its line or wall
   slot) does not pull out of the melee: PH3 does not switch its phalanx off ("disengage").
4. `ba2_keep` (hook in twai_blocktarget._assign): a BA2 slot target is kept at least PHC1_BA2_KEEP_S while that enemy
   is still in front of the block, in the member's lane (BA2b, when on) and not held by a member in melee; a member
   whose new target is a kept one holds its slot.
Logs "PHC1:". State tac._phc1. Never raises. No import of twai_tactics at module level.
"""
import math

PHC1_ON = True            # owner 17.11.: new switches on
PHC1_CALM_S = 6           # brief: no enemy within 8 m and no losses on either side for this long
PHC1_REARM_S = 15         # chosen by us: a second closing attack at the earliest after this long (NR_PH_LATCH_S)
PHC1_ON_S = 15            # chosen by us: the phalanx wish "on" lasts this long after the closing attack
PHC1_MIN_R = 1.0          # chosen by us (MK1_RATIO): the unit's value against the enemies in contact for the attack
PHC1_BA2_KEEP_S = 20      # brief: a BA2 slot target is kept at least this long
LINE = "Line 1"


def _mod(name):
    return __import__(name)


def _now(st):
    return (st or {}).get("tick") or 0


def _mem(tac, now):
    m = tac.__dict__.get("_phc1")
    if m is None or now < m.get("tick", -1):   # a new battle
        m = tac.__dict__["_phc1"] = {"tick": now, "calm": {}, "sent": {}, "on": {}, "ba2": {}, "said": {}}
    m["tick"] = now
    return m


def _p(u):
    return (u["x"], u["z"])


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _log(tac, m, key, text):
    if m["said"].get(key[0]) == key:
        return
    m["said"][key[0]] = key
    try:
        tac.log(text)
    except Exception:  # noqa: BLE001
        pass


def _err(tac, where, e):
    try:
        if not tac.__dict__.get("_phc1_err"):
            tac.__dict__["_phc1_err"] = True
            tac.log("PHC1 error (%s): %s" % (where, e))
    except Exception:  # noqa: BLE001
        pass


def _lost(tac, uid, now):
    try:
        return int(tac.losses(uid, now, PHC1_CALM_S) or 0)
    except Exception:  # noqa: BLE001
        return 0


# ---------------------------------------------------------------- 1. the closing attack (NR1d hold)

def close(tac, ex, mem, u, o, near, now):
    """twai_noretreat.gate hook before phalanx_hold: ("attack", eid, "melee") that ends a calm NR1d hold, else None."""
    if not PHC1_ON or not near:
        return None
    try:
        return _close(tac, ex, mem, u, o, near, now)
    except Exception as e:  # noqa: BLE001
        _err(tac, "close", e)
        return None


def _close(tac, ex, mem, u, o, near, now):
    NR = _mod("twai_noretreat")
    m = _mem(tac, now)
    uid = u["id"]
    hot = any(_d(_p(u), _p(e)) <= NR.NR_CLOSE_M for e in near)
    hot = hot or _lost(tac, uid, now) > 0 or any(_lost(tac, e["id"], now) > 0 for e in near)
    if hot:
        m["calm"].pop(uid, None)
        return None
    since = m["calm"].setdefault(uid, now)
    if now - since < PHC1_CALM_S or now - m["sent"].get(uid, -10 ** 9) < PHC1_REARM_S:
        return None
    ids = {e["id"]: e for e in near}
    if o and o[0] == "attack" and len(o) > 1 and o[1] in ids:
        t = ids[o[1]]
    else:
        T = _mod("twai_tactics")
        fv = T.facing_vec(u.get("bearing"))
        t = min(near, key=lambda e: (T.angle_between(fv, (e["x"] - u["x"], e["z"] - u["z"])) if fv else 0.0, e["id"]))
    r = _mod("twai_meleekeep").value(tac, u, near)
    if r < PHC1_MIN_R:
        _log(tac, m, (uid, "low", t["id"]), "PHC1: %s stays in the NR1d hold before %s (value %.2f under %.1f)" % (
            uid, t["id"], r, PHC1_MIN_R))
        return None
    m["sent"][uid] = now
    m["on"][uid] = (now, t["id"])
    mem.setdefault("ph", {})[uid] = now   # the NR1d latch goes on: the next tick keeps this attack running
    try:
        ex.status[uid] = "closes on %s (PHC1)" % t["id"]
    except Exception:  # noqa: BLE001
        pass
    _log(tac, m, (uid, "go", now), "PHC1: %s ends the NR1d hold: no enemy within %d m, no losses for %d s: attacks %s "
         "in melee, phalanx on (value %.2f)" % (uid, round(NR.NR_CLOSE_M), now - since, t["id"], r))
    return ("attack", t["id"], "melee")


# ---------------------------------------------------------------- 2./3. phalanx state (twai_phaltruth)

def wish(tac, u, st):
    """twai_phaltruth._adjust hook: ("on", reason) for PHC1_ON_S after a closing attack, else None."""
    if not PHC1_ON:
        return None
    try:
        m = tac.__dict__.get("_phc1") or {}
        h = (m.get("on") or {}).get(u["id"])
        if h and 0 <= _now(st) - h[0] <= PHC1_ON_S:
            return "on", "closes on %s (PHC1: phalanx on in the melee attack)" % h[1]
    except Exception as e:  # noqa: BLE001
        _err(tac, "wish", e)
    return None


def keeps_slot(tac, u, g, st):
    """twai_phaltruth._adjust hook: True when the block member u goes to its own line or wall slot (a "Line 1..."
    move): no pull-out, PH3 keeps the phalanx on."""
    if not PHC1_ON or not g or g.get("task") != "move" or not str(g.get("name") or "").startswith(LINE):
        return False
    try:
        PKW = _mod("twai_pikewall")
        return u["id"] in set(PKW.block_ids(tac, st)) or u["id"] in set(
            ((tac.__dict__.get("_pkw1") or {}).get("members")) or ())
    except Exception as e:  # noqa: BLE001
        _err(tac, "keeps_slot", e)
        return False


# ---------------------------------------------------------------- 4. BA2 slot targets kept

def ba2_keep(tac, st, units, out, ahead, held, why, lane=None):
    """twai_blocktarget._assign hook: out {uid: enemy} with each member's target kept PHC1_BA2_KEEP_S (units in slot
    order, ahead the enemies in front, held {eid: member in melee}, why {uid: text} updated, lane(u, e) BA2b's lane
    test or None). Never raises."""
    if not PHC1_ON:
        return out
    try:
        return _ba2_keep(tac, st, units, out, ahead, held, why, lane)
    except Exception as e:  # noqa: BLE001
        _err(tac, "ba2_keep", e)
        return out


def _ba2_keep(tac, st, units, out, ahead, held, why, lane):
    now = _now(st)
    m = _mem(tac, now)
    prev = m["ba2"]
    live = {e["id"]: e for e in ahead}
    ids = [u["id"] for u in units]
    byu = {u["id"]: u for u in units}
    res = dict(out)
    keep = {}
    for uid in ids:
        p = prev.get(uid)
        new = res[uid]["id"] if uid in res else None
        if p and p[0] is not None and p[0] != new and p[0] in live and p[0] not in held \
                and 0 <= now - p[1] < PHC1_BA2_KEEP_S and (lane is None or lane(byu[uid], live[p[0]])):
            keep[uid] = p[0]
    kept = set(keep.values())
    for uid in ids:
        if uid in keep:
            res[uid] = live[keep[uid]]
            why[uid] = "on %s (PHC1: kept %d s, at least %d s)" % (keep[uid], now - prev[uid][1], PHC1_BA2_KEEP_S)
            _log(tac, m, (uid, "ba2", keep[uid]), "PHC1: BA2 target of %s stays %s (%d s old, kept %d s)" % (
                uid, keep[uid], now - prev[uid][1], PHC1_BA2_KEEP_S))
        elif uid in res and res[uid]["id"] in kept:
            holder = next(x for x, e in keep.items() if e == res[uid]["id"])
            why[uid] = "holds its slot (PHC1: %s keeps %s)" % (holder, res[uid]["id"])
            res.pop(uid)
    for uid in ids:
        tgt = res[uid]["id"] if uid in res else None
        if not (prev.get(uid) and prev[uid][0] == tgt):
            prev[uid] = (tgt, now)
    for uid in list(prev):
        if uid not in ids:
            prev.pop(uid)
    return res
