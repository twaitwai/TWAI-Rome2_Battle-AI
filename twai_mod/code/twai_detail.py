"""twai_detail.py - DD1: defeat the enemy armies one after another (owner 18.11., switch DETAIL_ON below).

Owner rule (1000+ h DeI): two enemy groups far apart: all in on the nearest; when the other comes close first ONE
fast unit wins time, only when that is not enough the army splits. Hook in Tactician.step (field only, after PT1,
before the line lists): groups() returns "DD1 delay <id>" / "DD1 hold" groups, their units join used.
1. Groups: single linkage of the visible enemy (gap DD_GAP_M; the army prefix E1/E2 is only logged), each with
   DD_MIN_UNITS units and DD_MIN_SHARE of the power (tac.power); members fixed per pair. Near = most of Claude's
   targets (PT1 tasks, directives), else nearest. The engine's line pairing already scores by distance: DD1 changes no targets.
2. Delay: far group closing (DD_CLOSE_M in DD_CLOSE_S), its arrival (DD_HALF of its power at the nearest own foot
   unit, db speed_run) < DD_DELAY_S, near > DD_NEAR_LEFT: one free rider (missile cavalry first) skirmishes or blocks DD_BLOCK_M in front of the lead; back on danger.
3. Split: closing and arrival < DD_SPLIT_S, or within DD_SPLIT_NEAR_M: units out of melee, DD_SPLIT_SHARE of the far
   power, hold; released when the far group has not closed in for DD_STALL_S and is DD_RELEASE_M from the line.
4. Merge: near below DD_BROKEN or DD_BROKEN_ROUT routing: all back to the engine. Never a unit in used, a PT1 lock,
   a directive, a reliever, retreating, withdrawn, the general, an elephant. "DD1 " is in twai_front2.KEEP_PREFIX
   and twai_pikes.NO_RECRUIT. Log lines "DD1:". Details: Nachtrag_DD1.md.
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import twai_plantask as PT
import twai_detail2 as D2
from twai_detail2 import _T, _p, _d, _c, _toward, _r, _armies, _names   # noqa: F401

DETAIL_ON = True          # DD1 switch (owner: new switches on); False = the engine exactly as before

DD_GAP_M = 250.0          # an enemy unit farther than this from every unit of a cluster starts another group
DD_MIN_UNITS = 2          # a group needs this many units (a single stray unit is no group)
DD_MIN_SHARE = 0.15       # ... and this share of the visible enemy power
DD_DELAY_S = 90.0         # far group arrival below this: one delay unit goes out
DD_NEAR_LEFT = 0.35       # ... while the near group keeps more than this share of its start power
DD_SPLIT_S = 30.0         # far group arrival below this ...
DD_SPLIT_NEAR_M = 200.0   # ... or a far unit this close to the own army: split
DD_SPLIT_SHARE = 0.7      # the holding detachment gets this share of the far group's power
DD_BROKEN = 0.25          # near group broken below this share of its start power ...
DD_BROKEN_ROUT = 0.6      # ... or with this share of its units routing
DD_HALF = 0.5             # arrival = time until this share of the far group's power reaches the own army
DD_SPEED = 3.0            # m/s when the db has no speed_run / speed_walk
DD_BLOCK_M = 150.0        # shock cavalry stand this far in front of the far group's lead unit
DD_SKIRMISH_M = 90.0      # missile cavalry throw from this distance
DD_PREY_M = 80.0          # shock cavalry charge a missile or worn unit this close to the far group's lead
DD_SURROUND_M = 70.0      # 2 enemies this close to the delay unit: it falls back
DD_WORN = 0.5             # men share: a delay unit below this of its start falls back; an enemy below is worn
DD_AWAY = 1.5             # far group arrival above DD_DELAY_S x this: the delay unit comes back
DD_BACK_DONE_M = 120.0    # a returning delay unit is free again this close to the own army ...
DD_BACK_S = 40            # ... or after this long
DD_REUSE_S = 60           # a unit that fell back is not sent again for this long
DD_HOLD_M = 150.0         # the holding line stands this far from the own army towards the far group (at most half way)
DD_HOLD_ENGAGE = 50.0     # engage_within_m of the holding line
DD_MELEE_M = 8.0          # NR1: an enemy this close (or losses in 10 s) = in melee
DD_SAY_S = 30             # a repeated log line at most this often
DD_CLOSE_S = 10           # fix 18.11.: arrival triggers only while the far group came this much closer ...
DD_CLOSE_M = 5.0          # ... (metres) over the last DD_CLOSE_S s
DD_STALL_S = 20           # the holding line is released when the far group has not closed in for this long ...
DD_RELEASE_M = 250.0      # ... and stands farther than this from the holding line
DD1_BLOCK_FIX_ON = True   # fix 22.11. (game test 20261122_133832): the PHX1 phalanx block never joins the holding line
DD1B_ON = True            # fix 02.12.2026 (game test 20261202_003728): no pike or hoplite (twai_alone.block, also held
                          # ones) ever joins the holding line; a far group that comes close or on the near bearing rejoins
DD1B_JOIN_M = 100.0       # guessed, owner to tune: far lead this close to a near unit: one group again (sticky, no split)
DD1B_JOIN_DEG = 0.0       # 0 = off (orchestrator 02.12.: keeps DD1's own 18.11. hold line against a far group straight behind; set 30 to try); guessed, owner to tune: far lead within this of the near group's bearing from our army: no
                          # holding line (the delay rider may still go); 0 = off
DD1B_LEAVE_DEG = 40.0     # guessed: ... until the lead is more than this off that bearing (hysteresis)
                          # while enemy foot is within ENGAGE_DIST of a block member (False = as before)
FIELD =(None, "field", "ambush")
NO_UNIT_ROLES = ("general", "elephant", "chariot", "artillery")


def state(tac):
    s = tac.__dict__.get("_dd1")
    if s is None:
        s = tac._dd1 = {"pair": None, "p0": {}, "delay": None, "split": [], "split_on": False, "banned": {},
                        "merged": set(), "said": {}, "hist": [], "closed_t": None, "hold_p": None}
    return s


def say(tac, s, key, now, text):
    if s["said"].get(key) is None or now - s["said"][key] >= DD_SAY_S:
        s["said"][key] = now
        tac.log(text)


def field(tac):
    return (getattr(tac, "battle", None) or {}).get("kind") in FIELD


from twai_unitq import power as _power


def _full(tac, u):
    """Start power of a unit (fix 18.11.: as if at full men, also when first seen worn)."""
    d = tac.db.get(u["type"]) or {}
    full = max(1, tac.init_men.get(u["id"], 0), d.get("men") or 0)
    share = min(1.0, max(0, u["men"]) / float(full))
    return _power(tac, u) / share if share > 0 else _power(tac, u)


def _speed(tac, u):
    d = tac.db.get(u["type"]) or {}
    return float(d.get("speed_run") or d.get("speed_walk") or DD_SPEED)


def in_melee(tac, st, u, foes):
    lost = tac.losses(u["id"], st.get("tick") or 0, 10) > 0
    return lost or bool(tac.contacts(u, foes)) or any(_d(_p(u), _p(e)) < DD_MELEE_M for e in foes)


def _busy(tac, st, used):
    """Units another module holds this tick: used, PT1 locks, directives, reliefs, retreating, withdrawn, hands off."""
    out = set(used) | set(tac.directives or {}) | set(getattr(tac, "retreating", None) or {})
    out |= set(getattr(tac, "withdrawn", None) or ()) | set(getattr(tac, "hands_off", None) or ())
    return out | set((getattr(tac, "relief", None) or {}).values()) | PT.locked(tac, st)


def _find_pair(tac, st, s, foes, oc, now):
    pool = [e for e in foes if e["id"] not in s["merged"]]
    total = sum(_power(tac, e) for e in pool) or 1.0
    real = [c for c in D2.clusters(pool, DD_GAP_M) if len(c) >= DD_MIN_UNITS and sum(_power(tac, e) for e in c) >= DD_MIN_SHARE * total]
    if len(real) < 2:
        return None
    i, why = D2.first(tac, real, oc)
    near = real[i]
    far = min((c for j, c in enumerate(real) if j != i), key=lambda c: _d(_c(c), oc))
    s["pair"] = {"near": {e["id"] for e in near}, "far": {e["id"] for e in far}, "t0": now}
    tac.log("DD1: %d enemy groups: near %s %s (%s, %.0f m, %s), far %s %s (%.0f m); all in on the near group" % (
        len(real), _armies(s["pair"]["near"]), _names(near), why, _d(_c(near), oc), "power %.0f" % sum(
            _power(tac, e) for e in near), _armies(s["pair"]["far"]), _names(far), _d(_c(far), oc)))
    return s["pair"]


def _update_members(tac, s, foes):
    P = s["pair"]
    for e in foes:
        if e["id"] in P["near"] or e["id"] in P["far"] or e["id"] in s["merged"]:
            continue
        best = min((min((_d(_p(e), _p(x)) for x in foes if x["id"] in P[k]), default=1e9), k) for k in ("near", "far"))
        if best[0] <= DD_GAP_M:
            P[best[1]].add(e["id"])


def _share(tac, st, s, ids):
    """(power share left, routing share) of a group over its start power (dead units count as 0)."""
    p0 = sum(s["p0"].get(i, 0.0) for i in ids) or 1.0
    us = [st["by_id"].get(i) for i in ids]
    now_p = sum(_power(tac, u) for u in us if u and u["men"] > 0 and not u.get("routing"))
    rout = sum(1 for u in us if u and u["men"] > 0 and u.get("routing"))
    return now_p / p0, rout / float(len(us) or 1)


def arrival(tac, far, mine):
    """Seconds until DD_HALF of the far group's power reaches the own army (distance to the nearest own unit / db
    speed_run, so a stationary group still counts as able to come)."""
    rows = sorted((min(_d(_p(e), _p(u)) for u in mine) / max(0.5, _speed(tac, e)), _power(tac, e)) for e in far)
    total, acc = sum(p for _t, p in rows) or 1.0, 0.0
    for t, p in rows:
        acc += p
        if acc >= DD_HALF * total:
            return t
    return rows[-1][0] if rows else 1e9


def _block_near(tac, st, foes):
    """Fix 22.11.: (PHX1 block ids, nearest enemy foot, its distance) while enemy foot is within ENGAGE_DIST of a block
    member, else (empty set, None, None). The block ids come from twai_pikewall.block_ids (last PKW1 pass)."""
    try:
        import twai_pikewall as PKW
        ids = PKW.block_ids(tac, st) | (_block_all(tac, st) if DD1B_ON else set())   # DD1b: held members too
    except Exception:  # noqa
        return set(), None, None
    T, by = _T(), st.get("by_id") or {}
    mem = [by[i] for i in ids if i in by]
    foot = [e for e in foes if not TRIP.rt(e, "T01-126", "twai_detail._block_near") and not (T.is_cav(tac.db.role_of(e)) or e.get("kind") == "cav")]
    if not mem or not foot:
        return set(), None, None
    dd, e = min(((min(_d(_p(e), _p(u)) for u in mem), e) for e in foot), key=lambda x: x[0])
    if dd > getattr(T, "ENGAGE_DIST", 90.0):
        return set(), None, None
    return {u["id"] for u in mem}, e, dd


def _block_all(tac, st):
    """DD1b: every own pike and hoplite (twai_alone.block), also those the holding line or a melee keeps (PKW1's
    block_ids leaves out members the holding line holds)."""
    try:
        return {u["id"] for u in __import__("twai_alone").block(tac, st)}
    except Exception:  # noqa
        return set()


def _cands(tac, st, foes, busy):
    T, out = _T(), []
    blk, e_near, d_near = _block_near(tac, st, foes) if DD1_BLOCK_FIX_ON else (set(), None, None)
    allb = _block_all(tac, st) if DD1B_ON else set()
    skipped, never = [], []
    for u in tac.own(st):
        r = tac.db.role_of(u)
        if (u["id"] in busy or tac.is_general(u) or r in NO_UNIT_ROLES or TRIP.rt(u, "T01-127", "twai_detail._cands")
                or in_melee(tac, st, u, foes)):
            continue
        if u["id"] in blk:
            skipped.append(u["id"])
            continue
        if u["id"] in allb:   # DD1b: a pike or hoplite keeps its place and brace in the line
            never.append(u["id"])
            continue
        if __import__("twai_bracefirst").exempt(tac, st, u, False, "DD1"):   # ARB7d: a braced unit waits
            continue
        out.append((u, r, T.is_cav(r) or u.get("kind") == "cav"))
    if never and not state(tac).get("b1b_said"):
        state(tac)["b1b_said"] = True
        tac.log("DD1b: the phalanx block (%s) never joins the holding line: it stays in the line" % ", ".join(sorted(
            never)))
    if skipped:
        s = state(tac)
        if not s.get("blk_said"):
            s["blk_said"] = True
            tac.log("DD1: the phalanx block (%s) stays on the near enemy foot (%s %.0f m): not in the holding line" % (
                ", ".join(sorted(blk)), e_near["id"], d_near))
    return out


def _pick_delay(tac, st, s, foes, busy, lead, now):
    best = None
    for u, r, cav in _cands(tac, st, foes, busy):
        if not cav or tac.roles.get(u["id"]) == "reserve" or u["id"] in s["split"]:
            continue
        if now - s["banned"].get(u["id"], -1e9) < DD_REUSE_S:
            continue
        mc = tac.eff_role(u) == "missile_cav"
        key = (0 if mc else 1, -_speed(tac, u), _d(_p(u), _p(lead)))
        if best is None or key < best[0]:
            best = (key, u)
    return best[1] if best else None


def _delay_group(tac, st, u, far, lead, oc):
    T, uid = _T(), u["id"]
    name = "DD1 delay %s" % uid
    if tac.eff_role(u) == "missile_cav":
        tac.notes[uid] = "DD1: delays the far group, skirmishes %s" % lead["id"]
        return {"name": name, "units": [uid], "task": "attack", "target": lead["id"], "keep_range_m": DD_SKIRMISH_M,
                "on_target_lost": "halt"}
    bp = _toward(_p(lead), oc, min(DD_BLOCK_M, _d(_p(lead), oc)))
    prey = [e for e in far if _d(_p(e), _p(lead)) <= DD_PREY_M and not T.is_spear(tac.db.get(e["type"]) or {}, tac.db.role_of(e))
            and (T.is_missile(tac.db.role_of(e)) or e["men"] < DD_WORN * tac.init_men.get(e["id"], e["men"]))]
    if prey:
        e = min(prey, key=lambda x: _d(_p(x), _p(u)))
        tac.notes[uid] = "DD1: delays the far group, charges %s" % e["id"]
        return {"name": name, "units": [uid], "task": "attack", "target": e["id"], "run": True, "on_target_lost": "halt"}
    tac.notes[uid] = "DD1: delays the far group, blocks %.0f m in front of %s" % (_d(bp, _p(lead)), lead["id"])
    return {"name": name, "units": [uid], "task": "move", "to": _r(bp), "shape": "free", "face": _r(_p(lead)),
            "positions": [{"unit": uid, "x": bp[0], "z": bp[1]}], "run": True}


def _back_group(tac, u, oc):
    to = _toward(oc, _p(u), 40.0)
    tac.notes[u["id"]] = "DD1: delay done, back to the army"
    return {"name": "DD1 delay %s back" % u["id"], "units": [u["id"]], "task": "move", "to": _r(to), "shape": "free",
            "positions": [{"unit": u["id"], "x": to[0], "z": to[1]}], "run": True}


def _delay(tac, st, s, foes, far, lead, oc, arr, near_left, busy, closing, now):
    """Rule 3: one delay unit at a time; returns its group or None."""
    T, by, d = _T(), st["by_id"], s["delay"]
    if d:
        u = by.get(d["id"])
        if u is None or u["men"] <= 0 or u.get("routing"):
            tac.log("DD1: delay unit %s %s, a new one may go" % (d["id"], "routs" if u is not None and u["men"] > 0
                                                                  else "is lost"))
            d = s["delay"] = None
        elif u["id"] in busy:
            tac.log("DD1: delay unit %s taken by another module" % d["id"])
            d = s["delay"] = None
    want = closing and arr < DD_DELAY_S and near_left > DD_NEAR_LEFT   # fix 18.11.: only while it comes
    if d and d["mode"] == "out":
        u = by[d["id"]]
        close = [e for e in foes if _d(_p(e), _p(u)) <= DD_SURROUND_M]
        spears = [e for e in tac.contacts(u, foes) if T.is_spear(tac.db.get(e["type"]) or {}, tac.db.role_of(e))]
        why = ("%d enemies within %.0f m" % (len(close), DD_SURROUND_M) if len(close) >= 2 else
               "half its men lost" if u["men"] < DD_WORN * d["m0"] else
               "in contact with the spears %s" % spears[0]["id"] if spears else
               "the far group stays away (%.0f s)" % arr if arr > DD_DELAY_S * DD_AWAY else None)
        if why:
            d["mode"], d["tb"] = "back", now
            tac.log("DD1: delay unit %s falls back to the army (%s)" % (d["id"], why))
    if d and d["mode"] == "back":
        u = by[d["id"]]
        if _d(_p(u), oc) <= DD_BACK_DONE_M or now - d["tb"] >= DD_BACK_S:
            tac.log("DD1: delay unit %s is back with the army (%.0f s out)" % (d["id"], now - d["t0"]))
            s["banned"][d["id"]] = now
            s["delay"] = None
            return None
        return _back_group(tac, u, oc)
    if d is None and want:
        u = _pick_delay(tac, st, s, foes, busy, lead, now)
        if u is None:
            say(tac, s, "nodelay", now, "DD1: no free fast unit to delay the far group (arrival %.0f s)" % arr)
            return None
        d = s["delay"] = {"id": u["id"], "m0": max(1, u["men"]), "t0": now, "mode": "out", "tb": None}
        tac.log("DD1: delay unit %s (%s) sent against the far group (lead %s, arrival %.0f s, near group %.0f %% left)"
                % (u["id"], tac.eff_role(u), lead["id"], arr, near_left * 100))
    if d:
        return _delay_group(tac, st, by[d["id"]], far, lead, oc)
    return None


def _split(tac, st, s, foes, far, lead, oc, arr, near_left, busy, used, now):
    """Rule 4: the holding detachment (sticky, topped up to DD_SPLIT_SHARE of the far power); returns its group."""
    T, by = _T(), st["by_id"]
    far_p = sum(_power(tac, e) for e in far)
    if not s["split_on"]:
        s["split_on"] = True
        d = s["delay"]
        if d and d["id"] in by and d["id"] not in busy and by[d["id"]]["men"] > 0 and not by[d["id"]].get("routing"):
            s["split"].append(d["id"])
            tac.log("DD1: delay unit %s joins the holding line" % d["id"])
        s["delay"] = None
        tac.log("DD1: split: the far group (power %.0f) arrives (%.0f s), near group %.0f %% left" % (
            far_p, arr, near_left * 100))
    s["split"] = [i for i in s["split"] if i in by and by[i]["men"] > 0 and not by[i].get("routing")]
    gone = [i for i in s["split"] if i in busy]   # fix 18.11.: SU1, H4 ... took it: it no longer counts
    if gone:
        tac.log("DD1: holding line loses %s (taken by another module)" % ", ".join(gone))
        s["split"] = [i for i in s["split"] if i not in busy]
    if DD1_BLOCK_FIX_ON:   # fix 22.11.: block members that joined before the contact leave when enemy foot comes near
        blk, e_near, d_near = _block_near(tac, st, foes)
        left = [i for i in s["split"] if i in blk]
        if left:
            s["split"] = [i for i in s["split"] if i not in blk]
            if not s.get("blk_left_said"):
                s["blk_left_said"] = True
                tac.log("DD1: the phalanx block (%s) leaves the holding line: enemy foot %s %.0f m in front" % (
                    ", ".join(sorted(blk)), e_near["id"], d_near))
    if DD1B_ON:   # DD1b: block members that joined before (an old pass) leave the holding line
        allb = _block_all(tac, st)
        left = [i for i in s["split"] if i in allb]
        if left:
            s["split"] = [i for i in s["split"] if i not in allb]
            tac.log("DD1b: the phalanx block (%s) leaves the holding line: it stays in the line" % ", ".join(left))
    have = sum(_power(tac, by[i]) for i in s["split"])
    need = DD_SPLIT_SHARE * far_p
    hp = s["hold_p"] = _toward(oc, _p(lead), min(DD_HOLD_M, 0.5 * _d(oc, _p(lead))))
    if have < need:
        rank = {"line2": 0, "reserve": 1, "line1": 2}
        pool = [(u, r, cav) for u, r, cav in _cands(tac, st, foes, busy) if u["id"] not in s["split"]
                and not (T.is_missile(r) and not cav)]
        pool.sort(key=lambda x: (1 if x[2] else 0, rank.get(tac.roles.get(x[0]["id"]), 3), _d(_p(x[0]), hp)))
        add = []
        for u, _r_, _cav in pool:
            if have >= need:
                break
            add.append(u)
            s["split"].append(u["id"])
            have += _power(tac, u)
        if add:
            tac.log("DD1: holding line against the far group: %s (power %.0f of %.0f wanted) at (%.0f, %.0f)" % (
                _names(add), have, need, hp[0], hp[1]))
        elif not s["split"]:
            say(tac, s, "nosplit", now, "DD1: no free unit out of melee for the holding line")
    __import__("twai_alone").dd1_whole(tac, st, s, foes, busy)   # ALN1: block members only as the whole block
    units = [i for i in s["split"] if i not in busy and not in_melee(tac, st, by[i], foes)]
    if not units:
        return None
    for i in units:
        tac.notes[i] = "DD1: holds the line against the far group"
    return {"name": "DD1 hold", "units": units, "task": "move", "to": _r(hp), "shape": "line",
            "face": _r(_p(lead)), "run": True,
            "engage_within_m": __import__("twai_alone").dd1_engage(tac, st, units, DD_HOLD_ENGAGE)}   # ALN1 leash


def _merge(tac, s, near_left, rout, now):
    P = s["pair"]
    who = ([s["delay"]["id"]] if s["delay"] else []) + list(s["split"])
    tac.log("DD1: near group broken (%.0f %% power left, %.0f %% routing): all on the far group%s" % (
        near_left * 100, rout * 100, (", %s join" % ", ".join(who)) if who else ""))
    s["merged"] |= P["near"]
    s["pair"], s["delay"], s["split"], s["split_on"], s["hist"], s["closed_t"] = None, None, [], False, [], None


def _deg(a, b):
    na, nb = (a[0] ** 2 + a[1] ** 2) ** 0.5, (b[0] ** 2 + b[1] ** 2) ** 0.5
    if na < 1e-6 or nb < 1e-6:
        return 0.0
    return math.degrees(math.acos(max(-1.0, min(1.0, (a[0] * b[0] + a[1] * b[1]) / (na * nb)))))


def _rejoin(tac, s, P, foes, lead, oc):
    """DD1b: True when the far group is one with the near group again (its lead within DD1B_JOIN_M of a near unit;
    sticky for the pair): no delay unit, no holding line. Sets P["aligned"] while the lead stands within DD1B_JOIN_DEG
    of the near group's bearing from our army (until DD1B_LEAVE_DEG): no holding line then."""
    if P.get("joined"):
        return True
    nf = [e for e in foes if e["id"] in P["near"] and not TRIP.rt(e, "T01-131", "twai_detail._rejoin")]
    if not nf:
        return False
    pl, nc = _p(lead), _c(nf)
    dn = min(_d(pl, _p(e)) for e in nf)
    ang = _deg((pl[0] - oc[0], pl[1] - oc[1]), (nc[0] - oc[0], nc[1] - oc[1]))
    who = ([s["delay"]["id"]] if s["delay"] else []) + list(s["split"])
    if dn <= DD1B_JOIN_M:
        P["joined"] = True
        tac.log("DD1b: the far group (lead %s) is %.0f m from the near group: one group again, no split%s" % (
            lead["id"], dn, (" (%s back to the engine)" % ", ".join(who)) if who else ""))
        s["split"], s["split_on"], s["delay"] = [], False, None
        return True
    was = bool(P.get("aligned"))
    P["aligned"] = DD1B_JOIN_DEG > 0 and (ang <= DD1B_JOIN_DEG or (was and ang <= DD1B_LEAVE_DEG))
    if P["aligned"] and not was:
        tac.log("DD1b: the far group (lead %s) comes on the near group's bearing (%.0f deg off): no holding line%s" % (
            lead["id"], ang, (" (%s back to the engine)" % ", ".join(s["split"])) if s["split"] else ""))
        s["split"], s["split_on"] = [], False
    return False


def groups(tac, st, foes, used):
    """Tactician.step hook (field, after PT1): the DD1 delay and hold groups; their units join used."""
    if not DETAIL_ON or not field(tac) or st.get("phase") == "deploy" or tac.phase in (None, "deploy") \
            or getattr(tac, "hopeless", False):
        return []
    try:
        return _groups(tac, st, foes, used)
    except Exception as ex:  # noqa
        s = state(tac)
        say(tac, s, "err", st.get("tick") or 0, "DD1: failed (%s: %s), the engine leads this tick" % (
            type(ex).__name__, ex))
        return []


def _groups(tac, st, foes, used):
    s, now = state(tac), st["tick"]
    own = [u for u in tac.own(st) if not tac.is_general(u)] or tac.own(st)
    if not own or not foes:
        return []
    oc = _c(own)
    for e in foes:   # fix 18.11.: every visible enemy gets its start power, also before a pair exists
        s["p0"].setdefault(e["id"], _full(tac, e))
    if s["pair"] is None and _find_pair(tac, st, s, foes, oc, now) is None:
        return []
    _update_members(tac, s, foes)
    P = s["pair"]
    near_left, rout = _share(tac, st, s, P["near"])
    if near_left < DD_BROKEN or rout >= DD_BROKEN_ROUT:
        _merge(tac, s, near_left, rout, now)
        return []
    far = [e for e in foes if e["id"] in P["far"]]
    if not far:
        say(tac, s, "nofar", now, "DD1: far group out of sight, all on the near group")
        return []
    mine = D2.anchors(tac, own, set(s["split"]) | {(s["delay"] or {}).get("id")})   # fix 18.11.: no lone riders
    lead = min(far, key=lambda e: min(_d(_p(e), _p(u)) for u in mine))
    near_m = min([_d(_p(lead), oc)] + [_d(_p(lead), _p(u)) for u in mine])
    arr, busy, out = arrival(tac, far, mine), _busy(tac, st, used), []
    come = D2.closing(s, now, near_m, DD_CLOSE_S, DD_CLOSE_M)
    if DD1B_ON and _rejoin(tac, s, P, foes, lead, oc):   # DD1b: the far group closed up with the near one
        return []
    if s["split_on"] and D2.stalled(s, now, P["t0"], DD_STALL_S) and min(
            _d(_p(e), s["hold_p"] or oc) for e in far) > DD_RELEASE_M:   # fix 18.11.: the far group stays away
        tac.log("DD1: holding line released (%s back to the engine): the far group has not closed in for %d s"
                % (", ".join(s["split"]) or "nobody", DD_STALL_S))
        s["split_on"], s["split"] = False, []
    if (s["split_on"] or (come and arr < DD_SPLIT_S) or near_m < DD_SPLIT_NEAR_M) and not (DD1B_ON and P.get("aligned")):
        g = _split(tac, st, s, foes, far, lead, oc, arr, near_left, busy, used, now)
    else:
        g = _delay(tac, st, s, foes, far, lead, oc, arr, near_left, busy, come, now)
    if g:
        out.append(g)
        used |= set(g["units"])
    return out
