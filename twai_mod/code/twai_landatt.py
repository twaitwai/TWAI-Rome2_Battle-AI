"""twai_landatt.py - LND1 fix 08.12. (6) attack: own transport ships when TWAI attacks a village or a walled city.

Why: owner rules 08.12. Until now the attacker's ships got no TWAI order (twai_landing.groups ran for the defender only,
the walled siege attack has no ship logic): the game AI sailed and landed them as it liked.

Modes (decided once, the first tick after the deployment with an own ship; log prefix "LND1a:"):
1. few: own land power (twai_cityatt.power_ratio: tac.power from men, stats, morale, fatigue) below LND1A_FEW_K times his
   land power: every ship lands at once at a safe beach near the own general (twai_landing.pick, as the LND1 defence).
2. wait (walled city, enough land troops): the ships wait in the queue (5.) out of tower range until the walls fall:
   siege phase city, or phase breach with an own land unit in melee on the ground (twai_ramkeep.in_melee, not on the
   wall) inside the walls or within LND1A_GATE_M of an open gate. Then harbour landing (4.).
3. ships (no own land unit alive): harbour landing at once; also when the land army dies while the ships wait.
4. Harbour landing: places = the landing hint lines (type 19) sampled every LND1A_SLOT_M (walled: the samples inside the
   walls when there are any), nearest to the square first. A place is free when no own ship is landing there (a job with
   that place that has not landed yet) and no land unit stands within LND1A_SLOT_FREE_M of it. Every free place takes the
   front ship of the queue, several in one tick: stage "sail" of the Z13z11b job, then Tactician.ship_handover sails it
   to the water point T.SHIP_OFF_M off the beach, hand_to_game -> twai_landing.own_start (landing probe) -> own_step
   (planner fallback under the pull guard). Never a release.
5. Queue: the waiting ships stand in a double column (two ships per row) on the ray from the first harbour place toward
   the ships' start (known water), the head at least LND1A_HEAD_M off that place and (mode wait) both head spots out of
   tower range (twai_siege ATT_TOWER_RANGE_M + ATT_STAGE_MARGIN_M from the city model's tower points, as the staging
   line); LND1A_ROW_M between rows, LND1A_COL_M between the columns. A ship gets a move only when its spot changes.
A village with enough land troops is not in the owner rules: the game AI keeps the ships there (as before).
Hooks: twai_landing.groups (field path, attacker) and Tactician.siege_attack_finish (twai_landing.attack before
SiegeAttack.step, twai_landing.attack_lines into its ability lines: the siege attack sends no extra_lines). Switch
twai_landing.LND1_ATT_ON (False: no state, no log, no ship order, as before). Needs twai_landing.LND1_OWN_ON (no release).
"""
import math
import types

LND1A_FEW_K = 1.0         # guessed: own land power below this many times his land power = few own land troops (rule 1)
LND1A_SLOT_M = 40.0       # guessed: spacing of the landing places along a harbour landing line (hint type 19)
LND1A_SLOT_FREE_M = 25.0  # guessed: a land unit this close to a landing place's beach point stands on it (not free)
LND1A_HEAD_M = 150.0      # guessed: the head of the waiting double column at least this far off the first harbour place
LND1A_ROW_M = 60.0        # guessed: distance between two rows of the waiting double column
LND1A_COL_M = 50.0        # guessed: distance between the two columns of the waiting double column
LND1A_GATE_M = 40.0       # guessed: an own unit this close to an open gate fights "at the gate" (wall fall)
LND1A_SPOT_M = 5.0        # chosen: a queue spot that moved less than this is not sent again
LND1A_STEP_M = 10.0       # chosen: search step along the ray for a head out of tower range
LND1A_MAP_M = 1000.0      # as the twai_siege staging line: queue points stay within this |x| and |z|


def _LND():
    import twai_landing as L
    return L


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _p(u):
    return (u["x"], u["z"])


def _norm(dx, dz):
    n = math.hypot(dx, dz)
    return (dx / n, dz / n) if n > 1e-9 else (0.0, 0.0)


def state(tac):
    s = tac.__dict__.get("_lnd1a")
    if s is None:
        s = tac._lnd1a = {"mode": None, "slots": None, "apps": [], "head": None, "queue": [], "spot": {},
                          "fallen": False, "said": set()}
    return s


def groups(tac, st, foes, used, capture=False):
    """Hook entry: twai_landing.groups (field path) and twai_landing.attack (siege attack, capture=True): the Z13z11b
    join groups of the landed troops. capture: the bridge lines of this step are kept for lines() and tac.extra_lines
    stays as it was (the siege attack sends no extra_lines). Never raises."""
    L = _LND()
    if not (L.LND1_ATT_ON and L.LND1_OWN_ON):
        return []
    old = None
    if capture:
        old, tac.extra_lines = tac.extra_lines, []
    try:
        return _groups(tac, st, used)
    except Exception as e:  # noqa: BLE001
        try:
            tac.log("LND1a error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa: BLE001
            pass
        return []
    finally:
        if capture:
            mine, tac.extra_lines = tac.extra_lines, old
            if mine:
                tac.__dict__.setdefault("_lnd1a_lines", []).extend(mine)


def lines(tac):
    """The bridge lines that groups(capture=True) kept this step (then empty)."""
    return tac.__dict__.pop("_lnd1a_lines", None) or []


def _ships(st):
    return sorted((u for u in st["units"] if u.get("side") == "A" and u.get("kind") == "ship" and (u.get("men") or 0) > 0
                   and not u.get("routing")), key=lambda u: u["id"])


def _groups(tac, st, used):
    import twai_village as V
    if st.get("phase") == "deploy" or (tac.battle or {}).get("ai") != "attacker":
        return []
    walled = bool(tac.siege_att())
    if walled:
        m = tac.city
    elif V.VIL1_ON and V.village(tac):
        m = V.state(tac).get("model")
    else:
        return []
    ships = _ships(st)
    if m is None or (not ships and not tac.ship_hand):
        return []
    s = state(tac)
    if s["mode"] is None:
        if not ships:
            return []
        s["mode"] = _mode(tac, st, walled)
    if s["mode"] == "none":
        return []
    if s["mode"] == "wait" and not tac.own(st):
        s["mode"] = "ships"
        tac.log("LND1a: mode wait -> ships: no own land unit is left, the ships land in the harbour now (owner rule 3)")
    by = st.get("by_id") or {u["id"]: u for u in st["units"]}
    for uid, j in tac.ship_hand.items():   # a queued ship whose troops stand on land: Z13z11b's land stage needs "sail"
        x = by.get(uid)
        if j.get("stage") == "queue" and x is not None and x.get("kind") != "ship":
            j.update(stage="sail", t=st["tick"], chk=st["tick"], p0=_p(x), pc=_p(x), off=_p(x), q=_p(x), land=_p(x),
                     n=0, far=0.0, up=0)
            tac.log("LND1a: ship %s landed by itself while it waited at (%.0f, %.0f): its troops join the army" % (
                uid, x["x"], x["z"]))
    if s["mode"] == "few":
        _few(tac, st, m, ships)
    else:
        _harbour(tac, st, m, ships, s, walled)
    known = getattr(tac, "ship_known", None)
    if known is not None and not walled:   # as LND1: the Z13z11d new-unit join is for sieges, a village keeps LATE1 / REAR1
        known.update(u["id"] for u in st["units"] if u.get("side") == "A" and u.get("kind") != "ship")
    return tac.ship_handover(st, used)


def _mode(tac, st, walled):
    """Owner rules 08.12.: few / wait / ships, or none (a village with enough land troops: the game AI as before)."""
    import twai_cityatt as CA
    n_ships = len(_ships(st))
    if not tac.own(st):
        mode, why = "ships", "no own land army"
    else:
        own_p, foe_p = CA.power_ratio(tac, st)
        why = "own land power %.0f, his %.0f, few below %.2f times his (guessed)" % (own_p, foe_p, LND1A_FEW_K)
        mode = "few" if own_p < LND1A_FEW_K * foe_p else ("wait" if walled else "none")
        L = _LND()
        m = getattr(tac, "city", None)
        if mode == "few" and walled and L.walled_model(m) and L.has_harbour(m, L.state(tac)):
            mode = "wait"   # fix 09.12. (13), owner 09.12.: a walled city with a harbour: always the harbour, no rule 1
            why += "; walled city with a harbour beach inside the walls: rule 1 does not apply (fix 09.12. (13))"
    tac.log("LND1a: mode %s for %d own ships in the %s attack: %s; %s" % (
        mode, n_ships, "walled city" if walled else "village", why, {
            "few": "they land at once at a safe beach near the own army (owner rule 1)",
            "wait": "they wait out of tower range until the walls fall, then land in the harbour (owner rule 2)",
            "ships": "they land in the harbour at once (owner rule 3)",
            "none": "not in the owner rules (village with enough land troops): the game AI keeps them as before"}[mode]))
    return mode


def _few(tac, st, m, ships):
    """Rule 1: each new ship lands at once at the beach twai_landing.pick finds for it (near the own general)."""
    L = _LND()
    now, his = st["tick"], None
    for u in ships:
        uid = u["id"]
        if uid in tac.ship_hand:
            continue
        his = L._his(tac, st) if his is None else his
        r = L.pick(tac, st, m, _p(u), his, L.state(tac), u, city=True)
        if r is None:
            tac.ship_hand[uid] = {"stage": "done", "t": now}
            tac.log("LND1a: few: ship %s finds no beach line within %d m: the game AI keeps it (as before)" % (
                uid, L._T().SIEGE_LAND_MAX_M))
            continue
        tac.ship_hand[uid] = {"stage": "sail", "t": now, "q": r["q"], "off": r["off"], "land": r["land"], "p0": _p(u),
                              "chk": now, "pc": _p(u), "n": 0, "far": 0.0, "up": 0, "lnd1a": "few"}
        tac.log("LND1a: few: ship %s lands at once at the beach (%.0f, %.0f) near the own army: %s, %.0f m walk, in all "
                "%.0f s, water point (%.0f, %.0f)" % (uid, r["q"][0], r["q"][1], "safe" if r["safe"] else
                                                      "no safe beach, the largest margin", r["walk"], r["t_total"],
                                                      r["off"][0], r["off"][1]))


def _slots(tac, m, walled):
    """Harbour landing places: the type 19 lines sampled every LND1A_SLOT_M (walled: inside the walls when any), nearest
    to the square first. [{"i", "q", "seg"}]."""
    L = _LND()
    lines_, apps = L.beach_lines(m, L.state(tac))
    pts = []
    for pl in lines_:
        for k in range(len(pl) - 1):
            a, b = tuple(pl[k]), tuple(pl[k + 1])
            n = int(_d(a, b) / LND1A_SLOT_M)
            for i in range(n + 1):
                t = 0.0 if n == 0 else i / float(n)
                q = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                if all(_d(q, x[0]) >= 0.5 * LND1A_SLOT_M for x in pts):
                    pts.append((q, (a, b)))
    where = "all"
    if walled and pts:
        hw = L.walled_model(m)
        ins = [x for x in pts if (L.harbour_in(m, x[0], x[1]) if hw else m.is_inside(x[0][0], x[0][1]) is True)]
        if ins:
            pts, where = ins, "inside the walls"
        elif L.walled_model(m):
            L.say_harbour(tac, None)
    pz = getattr(m, "plaza", None)
    goal = tuple(pz) if pz is not None else (
        (sum(x[0][0] for x in pts) / len(pts), sum(x[0][1] for x in pts) / len(pts)) if pts else (0.0, 0.0))
    pts.sort(key=lambda x: _d(x[0], goal))
    if where != "all" and L.walled_model(m):
        L.say_harbour(tac, pts[0][0], len(pts))
    tac.log("LND1a: harbour: %d landing places every %.0f m (guessed) on %d landing lines (type 19, %s), nearest to the "
            "square (%.0f, %.0f) first" % (len(pts), LND1A_SLOT_M, len(lines_), where, goal[0], goal[1]))
    return [{"i": i, "q": q, "seg": seg} for i, (q, seg) in enumerate(pts)], apps


def _head(tac, st, m, ships, s, walled):
    """Rule 5: (head point, out, lat, harbour point) of the waiting double column."""
    import twai_siege as SG
    h0 = s["slots"][0]["q"]
    pts = [_p(u) for u in ships] or [h0]
    sc = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
    out = _norm(sc[0] - h0[0], sc[1] - h0[1])
    if out == (0.0, 0.0):
        pz = getattr(m, "plaza", None) or (h0[0] - 1.0, h0[1])
        out = _norm(h0[0] - pz[0], h0[1] - pz[1]) if tuple(pz) != tuple(h0) else (1.0, 0.0)
    lat = (-out[1], out[0])
    towers = list(getattr(m, "tower_pts", None) or []) if (walled and s["mode"] == "wait") else []
    need = SG.ATT_TOWER_RANGE_M + SG.ATT_STAGE_MARGIN_M
    half = 0.5 * LND1A_COL_M

    def row0(k):
        c = (h0[0] + out[0] * k, h0[1] + out[1] * k)
        return c, [(c[0] + lat[0] * half, c[1] + lat[1] * half), (c[0] - lat[0] * half, c[1] - lat[1] * half)]

    head, k, last = None, LND1A_HEAD_M, None
    while k <= 2.0 * LND1A_MAP_M:
        c, two = row0(k)
        if max(abs(c[0]), abs(c[1])) >= LND1A_MAP_M:
            break
        last = c
        if all(_d(p, t) >= need for p in two for t in towers):
            head = c
            break
        k += LND1A_STEP_M
    ok = head is not None
    head = head or last or row0(LND1A_HEAD_M)[0]
    if towers:
        tw = "tower range %.0f m + %.0f m margin (twai_siege.ATT_TOWER_RANGE_M, owner 05.11.; no tower range in the data), " \
             "%d tower points of the city model, %s" % (SG.ATT_TOWER_RANGE_M, SG.ATT_STAGE_MARGIN_M, len(towers),
                                                       "head out of range" if ok else "NO point out of range on the ray")
    else:
        tw = "no tower check (mode %s)" % s["mode"]
    tac.log("LND1a: queue head (%.0f, %.0f), %.0f m off the harbour place (%.0f, %.0f) toward the ships' start; double "
            "column, rows %.0f m, columns %.0f m (guessed); %s" % (
                head[0], head[1], _d(head, h0), h0[0], h0[1], LND1A_ROW_M, LND1A_COL_M, tw))
    return {"head": head, "out": out, "lat": lat, "h0": h0}


def spot(hd, i):
    """Queue position i (0 = front): row i // 2, left (even) or right (odd) column."""
    r, side = i // 2, (0.5 if i % 2 == 0 else -0.5)
    return (hd["head"][0] + hd["out"][0] * LND1A_ROW_M * r + hd["lat"][0] * LND1A_COL_M * side,
            hd["head"][1] + hd["out"][1] * LND1A_ROW_M * r + hd["lat"][1] * LND1A_COL_M * side)


def _fallen(tac, st, m, s):
    """Rule 2: the walls have fallen (latched): siege phase city, or breach with an own land unit in melee on the ground
    (not on the wall) inside the walls or within LND1A_GATE_M of an open gate."""
    if s["fallen"]:
        return True
    import twai_ramkeep as RK
    sa = getattr(tac, "siege_attack", None)
    ph = getattr(sa, "phase", None)
    why = None
    if ph == "city":
        why = "the siege attack is in the city phase (half of the own foot inside the walls)"
    elif ph == "breach":
        names = set(getattr(sa, "open_gates", None) or ())
        gates = [g for g in (getattr(m, "gates", None) or []) if g.get("name") in names]
        for u in tac.own(st):
            if tac.elevated(u) is True:
                continue
            ins = m.is_inside(u["x"], u["z"]) is True
            g = None if ins else next((g for g in gates if _d(_p(u), g["pos"]) <= LND1A_GATE_M), None)
            if (ins or g is not None) and RK.in_melee(sa or types.SimpleNamespace(tac=tac), st, u):
                why = "%s fights on the ground %s" % (u["id"], "inside the walls" if ins else "at the open gate %s" % g["name"])
                break
    if why is None:
        return False
    s["fallen"] = True
    tac.log("LND1a: the walls have fallen at tick %s: %s (siege phase %s): the waiting ships land in the harbour now" % (
        st["tick"], why, ph))
    return True


def _harbour(tac, st, m, ships, s, walled):
    """Rules 2 to 5: the queue, the wall fall, the free landing places."""
    L = _LND()
    now = st["tick"]
    if s["slots"] is None:
        s["slots"], s["apps"] = _slots(tac, m, walled)
    if not s["slots"]:
        for u in ships:
            if u["id"] not in tac.ship_hand:
                tac.ship_hand[u["id"]] = {"stage": "done", "t": now}
                tac.log("LND1a: ship %s: no harbour landing line on this map: the game AI keeps it (as before)" % u["id"])
        return
    if s["head"] is None:
        s["head"] = _head(tac, st, m, ships, s, walled)
    hd = s["head"]
    new = [u for u in ships if u["id"] not in tac.ship_hand]
    for u in sorted(new, key=lambda x: (_d(_p(x), hd["head"]), x["id"])):   # the nearest new ship first
        tac.ship_hand[u["id"]] = {"stage": "queue", "t": now}
        s["queue"].append(u["id"])
    alive = {u["id"]: u for u in ships}
    s["queue"] = [x for x in s["queue"] if x in alive and (tac.ship_hand.get(x) or {}).get("stage") == "queue"]
    if s["mode"] != "wait" or _fallen(tac, st, m, s):
        free = _free(tac, st, s)
        n = len(free)
        while s["queue"] and free:
            uid, sl = s["queue"].pop(0), free.pop(0)
            u = alive[uid]
            q, off, land = L.target(_p(u), sl["q"], sl["seg"], s["apps"])
            tac.ship_hand[uid].update(stage="sail", t=now, q=q, off=off, land=land, p0=_p(u), chk=now, pc=_p(u), n=0,
                                      far=0.0, up=0, lnd1a="harbour", slot=sl["i"])
            s["spot"].pop(uid, None)
            tac.log("LND1a: ship %s lands in the harbour at place %d (%.0f, %.0f) (%d free places this tick): water point "
                    "(%.0f, %.0f), land point (%.0f, %.0f), landing probe then planner (no release)" % (
                        uid, sl["i"], q[0], q[1], n, off[0], off[1], land[0], land[1]))
    moved = []
    for i, uid in enumerate(s["queue"]):
        u, sp = alive[uid], spot(hd, i)
        old = s["spot"].get(uid)
        row, col = i // 2, "left" if i % 2 == 0 else "right"
        if old is None or _d(old, sp) > LND1A_SPOT_M:
            s["spot"][uid] = sp
            L._own_move(tac, u, sp, sp, hd["h0"])
            moved.append("%s row %d %s (%.0f, %.0f)" % (uid, row, col, sp[0], sp[1]))
        tac.notes[uid] = "ship waits in the double column (row %d %s) at (%.0f, %.0f)%s" % (
            row, col, sp[0], sp[1], " until the walls fall" if s["mode"] == "wait" and not s["fallen"] else
            " until a harbour place is free")
    if moved:
        tac.log("LND1a: queue (%s): %s" % ("waits for the wall fall" if s["mode"] == "wait" and not s["fallen"] else
                                         "moves up", ", ".join(moved)))


def _free(tac, st, s):
    """Rule 4: free landing places, nearest to the square first: no own ship landing there (job with that place, not
    landed yet), no land unit within LND1A_SLOT_FREE_M of the beach point."""
    busy = {j.get("slot") for j in tac.ship_hand.values()
            if j.get("lnd1a") == "harbour" and j.get("stage") in ("sail", "self", "game")}
    land = [u for u in st["units"] if u.get("kind") != "ship" and (u.get("men") or 0) > 0 and not u.get("routing")]
    return [sl for sl in s["slots"] if sl["i"] not in busy and all(_d(sl["q"], _p(u)) > LND1A_SLOT_FREE_M for u in land)]
