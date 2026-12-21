"""twai_vilattr.py - VIL4d fix (owner 09.12.): the village attack mode by melee units and stats quality.

Game test 20261209_103058 (Beneventum, 1341 vs 1596 men with the townsfolk): VIL4d took one gap by men alone although
STR1 gave a 2.7 stats edge. The owner's rule for the AI attacker of a settlement without walls (VIL1 only, FORT1 keeps
the old rule):
  1. Count the MELEE units of each side (foot and mounted melee, the general's unit, elephants, chariots; no missile
     unit: twai_tactics.is_missile on the json role). His count is his whole garrison, hidden units too (VIL4d's
     _garrison: units and value only, never a hidden position). Units, not men.
  2. Quality = the men-weighted mean STR1 power per man of the melee units (sum of tac.power / sum of men; tac.power is
     STR1's unit_value with STR1_GLOBAL_ON: men, stats, fatigue, morale; cost only as STR1's fallback). The per-man
     mean is independent of the count, so count and quality are two separate questions.
  3. As many or more melee units: "mass" (VIL4d's mass plan on 2 to 3 gaps), whatever the quality.
     Fewer, quality better or equal: "attrition" through ONE gap (the gap with the least of his known stats power
     within VIL1_QUIET_M), one unit fights at the front, the others wait in a column behind it along the street; a tired
     or wavering front unit (HV1 needs_help, H4 losing score, H4 wavering) is relieved by the next fresh queued unit;
     the hand-over waits for NR1's relievers() (the NR1 gate lets the relieved unit go then); the relieved unit walks
     back to the END of the queue.
     Fewer and worse quality: "withdraw" through the existing hopeless path (tac.hopeless as CMD5c sets it, the per-unit
     branch of Tactician.hopeless_groups: wd_group / WF1 for units out of melee or not surrounded, last stand else);
     not with a GU1 hold profile or without the bridge's withdraw cap (then attrition).
  4. Decided every tick until the go (VIL4d), then re-checked every VIL4D_RECHECK_S with VIL4D_HYST margins on count
     and quality; a withdraw that has started is final.
Owner addition 09.12.: the attrition moves (queue walk, the reliever moving in, the relieved unit walking back) go
through twai_vil5.way() (blockers on the street net beaten at VIL5_BLOCK_R, else a detour, else stay); None (no street
net there, outside the ring): the plain point.
Owner addition 09.12. (switch twai_village.VIL4D_KNOT_ON): in attrition (after the go) riders and elephants take no part
in the queue and the relief; each waits by a street knot near the attrition gap, out of the fight and off the spears
(knot()), and strikes from there by the existing paths (VIL1 rider strike, SCV1 vil_riders, EL2: knot_wait() keeps
EL2 from its follow or halt only while the elephant has no target). The mode count keeps them.
Hooks (twai_village, switch VIL4D_UNITS_ON): attack_mode, _attack_plan (one gap), _attack (withdraw, attrition). State
only in the VIL1 state dict (keys va, va_t, va_wd, va_nowd, va_units, va_q). Log prefix "VIL4d:". Never raises into the
caller (an error: today's orders)."""
import math
import sys

VIL4D_RECHECK_S = 30        # owner 09.12.: after the go the mode is checked again this often
VIL4D_Q_FIRST_M = 30.0      # guessed: the first queued unit stands this far behind the front unit (out of its melee)
VIL4D_Q_MIN_M = 10.0        # owner 09.12.: no two queued units closer than this (never stacked on one point)
VIL4D_Q_MOVE_M = 5.0        # chosen: the column is laid anew when the front unit moved this far (under ALN1_AHEAD_M
#                             minus VIL4D_Q_FIRST_M: ALN1c clamps a lone front 40 m ahead of its queue, the queue follows)
VIL4D_Q_MARCH_FIRST_M = 10.0   # chosen: front not in contact (march): the first queued unit follows this close (ALN1c
VIL4D_Q_MARCH_MOVE_M = 20.0    # lets the front go 40 - 10 = 30 m on) and the column is laid anew every 20 m (over 15 m:
#                                the executor repeats a standing unit's order after STUCK_TICKS); in contact the queue
#                                steps back to VIL4D_Q_FIRST_M
VIL4D_WAY_M = 20.0          # chosen: a queued unit nearer than this to its slot gets the plain point (no way check)
VIL4D_KNOT_MAX_M = 150.0    # chosen (owner 09.12. "near the attrition gap"): a mounted unit's knot lies this close to the gap
VIL4D_KNOT_FREE_M = 80.0    # chosen (ALN1_R_M): no known enemy this close to the knot (out of the fight)
VIL4D_KNOT_RETRY_S = 30     # chosen: EL2 yielded an elephant but VIL1 gave it no order: EL2 keeps it this long
VIL4D_KNOT_EDGE_M = 40.0    # SN_VIL_OUT_M: a knot at most ring_r plus this from the plaza counts as the village edge
VIL4D_KNOT_WAYS_ON = True   # VIL4d fix 09.12. (owner): a lurk knot is any street-net node (crossing or yard alike) with at
VIL4D_KNOT_MIN_WAYS = 3     # least this many streets or links (ways to ride out); off: every node as before
VIL4D_KNOT_FIRE_ON = True   # VIL4d fix 09.12. (owner): no lurk knot within the range of a known enemy missile unit
VIL4D_KNOT_FIRE_PAD_M = 15.0   # chosen: margin on top of his range (he steps forward a little before he shoots)
VIL4D_PR_ON = True          # VIL4d fix 13.12. (owner, player report "withdrew before the attack"): the whole army's STR1
VIL4D_MASS_PR = 1.3         # power counts too: mass at this power ratio (own / his garrison, every unit) or more units
VIL4D_WD_ON = False         # owner 13.12.: no withdraw mode (the army withdraws only through GU1); True: the 09.12. rule
VIL4D_WEAK_ON = True        # VIL4d fix 14.12. (owner game test 20261214_005304): the mass gap ranking counts how strong the
VIL4D_WEAK_M = 300.0        # holders of each gap are (melee by stats power, missile units at VIL4D_WEAK_MSL): all of his foot
VIL4D_WEAK_MSL = 0.25       # on one gap costs this much way (guessed: about the north way 137 against the east way 278 m plus
                            # the walk), a missile-held gap costs a quarter of that. Off: twai_streets.vil_hold_m as before.
VIL4D_GROW_ON = True        # VIL4d fix 15.12. (session 20261215_083702): mass is not left for attrition while the picture still
VIL4D_GROW_S = 60.0         # grows (own reinforcements enter, his hidden units are seen): the last change of either count must
                            # lie this long back (chosen). Off: the count of that moment decides, as before.
VIL4D_WEAK_RIDER_ON = True  # VIL4d fix 14.12.: the riders lurk at the weakest held gap of the plan, not the nearest other gap
REASON = {"mass": "as many or more melee units: several gaps",
          "attrition": "fewer melee units (13.12.: and army power under VIL4D_MASS_PR): one gap, relief by turns",
          "withdraw": "fewer melee units, worse quality: the army withdraws (hopeless path)"}


from twai_unitq import mod_get as _m


def _v():
    return _m("twai_village")


from twai_unitq import dist_pt as _d


def _say(s, tac, key, text):
    a = s.setdefault("va", {})
    said = a.setdefault("said", set())
    if key not in said:
        said.add(key)
        tac.log(text)


# ---------------------------------------------------------------- mode

def melee(tac, u):
    """True for a melee unit (foot or mounted, the general, elephants, chariots), False for missile units by the json
    role (twai_tactics.is_missile: archers, slingers, javelins, horse archers, artillery)."""
    try:
        r = tac.db.role_of(u)
    except Exception:  # noqa
        r = None
    if r is None:
        return u.get("kind") not in ("ranged", "ship")
    return not _m("twai_tactics").is_missile(r)


def side(tac, units):
    """(melee units, their men, their STR1 power, power per man) of a list of units."""
    V = _v()
    ms = [u for u in units if melee(tac, u)]
    men = sum(u.get("men") or 0 for u in ms)
    pw = sum(V._power(tac, u) for u in ms)
    return len(ms), men, pw, (pw / men if men else 0.0)


def attack_mode(tac, st, s):
    """"mass", "attrition" or "withdraw" for the VIL1 attack (state dict s); see the module head."""
    V = _v()
    now = st.get("tick") or 0
    cur = s.get("amode")
    if cur == "withdraw" and s.get("va_wd"):
        return cur
    if cur is not None and s.get("go") and now - s.get("va_t", now) < VIL4D_RECHECK_S:
        return cur
    s["va_t"] = now
    own = [u for u in st["units"] if u.get("side") == "A" and V._alive(u)]
    no, mo, _, qo = side(tac, own)
    nh, mh, _, qh = side(tac, V._garrison(st))
    hy = V.VIL4D_HYST
    kn = hy if cur == "mass" else (1.0 / hy if cur in ("attrition", "withdraw") else 1.0)
    pr = None
    if VIL4D_PR_ON:   # VIL4d fix 13.12.: the power of the whole army (missiles and riders too) against his garrison
        ph = sum(V._power(tac, e) for e in V._garrison(st))
        pr = (sum(V._power(tac, u) for u in own) / ph) if ph > 0 else 99.0
    if no * kn >= nh or (pr is not None and pr * kn >= VIL4D_MASS_PR):
        mode = "mass"
    else:
        kq = hy if cur == "attrition" else (1.0 / hy if cur == "withdraw" else 1.0)
        wd_ok = VIL4D_WD_ON or not VIL4D_PR_ON   # VIL4d fix 13.12.: no withdraw mode (GU1 decides a withdraw)
        mode = "attrition" if qo * kq >= qh or s.get("va_nowd") or not wd_ok else "withdraw"
    if grow_hold(tac, s, now, cur, mode, len(own), len(V._garrison(st))):
        mode = "mass"   # VIL4d fix 15.12.: the count is still moving (reinforcements, hidden units seen): no flip to attrition
    s["va_pr"] = pr
    s["cpm"], s["men"] = (qo / qh if qh else 1.0), (mo, mh)
    s["va_units"], s["va_q"] = (no, nh), (qo, qh)
    if mode != cur:
        if cur is not None:   # a new mode: plan anew (before the go also the stage and the go timer)
            if not s.get("bleed"):   # BLG1: a bleeding army keeps plan and clock
                s["aplan"] = None
            if not s.get("go") and not s.get("bleed"):
                s["t0"] = None
                s.pop("stage_m", None)
                s.pop("wait_s", None)
            s["said"].discard("amode")
            if cur == "attrition":
                s.pop("va", None)
        tac.log("VIL4d: mode %s: melee units %d vs %d, quality %.2f vs %.2f%s (%s; men %d vs %d%s%s)" % (
            mode, no, nh, qo, qh, ", army power ratio %.2f" % pr if pr is not None else "", REASON[mode], mo, mh,
            ", was %s" % cur if cur else "", ", after the go" if s.get("go") else ""))
    s["amode"] = mode
    return mode


def grow_hold(tac, s, now, cur, mode, n_own, n_his):
    """VIL4d fix 15.12.: True when the mode would drop from mass to attrition while the picture still changes: the own
    army or his known garrison grew within VIL4D_GROW_S (the game test: 12 units of his became 21 as hidden ones were
    seen, our 19 against 21 flipped the plan for 12 s, then 26 against 23 flipped back). The first sighting is no
    growth. Withdraw is not held. Switch VIL4D_GROW_ON. Never raises."""
    try:
        if not VIL4D_GROW_ON:
            return False
        last = s.get("va_cnt")
        s["va_cnt"] = (n_own, n_his)
        if last is not None and (n_own > last[0] or n_his > last[1]):
            s["va_grow"] = now
        held = bool(cur == "mass" and mode == "attrition" and s.get("va_grow") is not None
                    and now - s["va_grow"] < VIL4D_GROW_S)
        if held and not s.get("va_hold_said"):
            s["va_hold_said"] = True
            tac.log("VIL4d: mode stays mass: own %d and his %d units counted, the count grew %d s ago (still %d s to settle)"
                    % (n_own, n_his, round(now - s["va_grow"]), round(VIL4D_GROW_S - (now - s["va_grow"]))))
        if not held:
            s.pop("va_hold_said", None)
        return held
    except Exception:  # noqa
        return False


def gap(tac, his, near, mc):
    """The attrition gap: the least of his known stats power within VIL1_QUIET_M (the quality plan's pick with men
    replaced by STR1 power, the measure of twai_streets.vil_hold_m), then the nearest to our foot. his: known units
    only (visible or last seen), never a hidden position."""
    V = _v()

    def held(g):
        return sum(V._power(tac, e) for e in his if _d(V._pos(e), g["pt"]) <= V.VIL1_QUIET_M)
    return min(near, key=lambda g: (held(g), _d(g["pt"], mc), g["name"]))


def holders(tac, his, g, near_m):
    """VIL4d fix 14.12.: (melee power, missile power) of his known foot within near_m of gap g (the gap holders _prep_hold
    uses): stats power (tac.power), split by the json role. Known units only (visible or last seen), never a hidden
    position. Never raises: (0, 0)."""
    try:
        V = _v()
        mel = msl = 0.0
        for e in his:
            if _d(V._pos(e), g["pt"]) <= near_m:
                p = V._power(tac, e)
                if melee(tac, e):
                    mel += p
                else:
                    msl += p
        return mel, msl
    except Exception:  # noqa
        return 0.0, 0.0


def weak_share(tac, his, g, near_m):
    """VIL4d fix 14.12.: the share of his foot's stats power that holds gap g, missile units counted VIL4D_WEAK_MSL. 0 when
    he has no known foot (an unseen gap is not a weak gap, it just costs nothing extra, as before)."""
    try:
        V = _v()
        tot = sum(V._power(tac, e) for e in his) or 0.0
        if tot <= 0.0:
            return 0.0
        mel, msl = holders(tac, his, g, near_m)
        return min(1.0, (mel + VIL4D_WEAK_MSL * msl) / tot)
    except Exception:  # noqa
        return 0.0


def weak_cost(tac, s, his, g, near_m):
    """VIL4d fix 14.12.: extra way (m) of gap g in the mass ranking: VIL4D_WEAK_M x the weak_share, scaled by the share of
    his garrison men that is known (s["men"][1]; fewer known units, less trust in an empty gap). Replaces
    twai_streets.vil_hold_m (60 m at most, it never beat a 141 m way difference). Also kept in s["va"]["hold"]."""
    try:
        sh = weak_share(tac, his, g, near_m)
        known = sum((e.get("men") or 0) for e in his)
        gar = (s.get("men") or (0, 0))[1] or 0
        trust = min(1.0, known / float(gar)) if gar > 0 else 1.0
        s.setdefault("va", {}).setdefault("hold", {})[g["name"]] = sh
        t = tac.__dict__.setdefault("_vil_hold", {})   # read by twai_siegecav._wait_entry (the riders' wait gap)
        t[g["name"]] = sh
        return VIL4D_WEAK_M * sh * trust
    except Exception:  # noqa
        return 0.0


def rider_gap(s, gs, others, main):
    """VIL4d fix 14.12.: the gap the riders lurk at: the weakest held of the gaps that have an own foot group (gs: the
    plan's gaps, the share kept by weak_cost, missile-held counts a quarter), so the foot opens it for them (SCV1); ties
    and no data: the old pick (the nearest other gap, others[0]). Never raises."""
    try:
        h = (s.get("va") or {}).get("hold") or {}
        if not VIL4D_WEAK_RIDER_ON or not h or not gs or max(h.get(g["name"], 0.0) for g in gs) <= 0.0:
            return others[0] if others else main   # no holder known on a planned gap: nothing to prefer
        return min(gs, key=lambda g: (round(h.get(g["name"], 0.0), 3), gs.index(g)))
    except Exception:  # noqa
        return others[0] if others else main


def mode_text(mode, gap):
    """VIL4d fix text 09.12.: the VIL1 attack line of a non-mass mode (quality as before)."""
    if mode == "attrition":
        return "attrition through the %s (one unit fights, the others queue behind it and relieve it by turns)" % gap
    if mode == "withdraw":
        return "withdraw (fewer melee units, worse quality: the attack is given up)"
    return "quality through the %s" % gap


def plan_text(mode):
    """VIL4d fix text 09.12.: the level easy plan intent for attrition and withdraw; None for mass and quality."""
    if mode == "attrition":
        return ("Local plan (village, VIL1): attack by attrition (settlement.10): %s; one unit fights at the front, the "
                "others queue behind it along the street, then fight through to the centre." % REASON[mode])
    if mode == "withdraw":
        return ("Local plan (village, VIL1): no attack (VIL4d): %s; units out of melee leave the battlefield, surrounded "
                "units make a last stand." % REASON[mode])
    return None


# ---------------------------------------------------------------- mounted units in attrition (owner 09.12.)

def _ways(m):
    """{node id: number of streets and links that end at it} (cached on the model): the ways to ride out of a node."""
    c = m.__dict__.get("_va_ways")
    if c is None:
        c = {}
        for e in list(getattr(m, "streets", None) or []) + list(getattr(m, "links", None) or []):
            for k in (e.get("a"), e.get("b")):
                if k is not None:
                    c[k] = c.get(k, 0) + 1
        m.__dict__["_va_ways"] = c
    return c


def _shooters(tac, his):
    """[(enemy, reach)]: his known missile units (not routing) and their range plus VIL4D_KNOT_FIRE_PAD_M."""
    out = []
    T = sys.modules.get("twai_tactics")
    for e in his:
        try:
            role = tac.eff_role(e) if hasattr(tac, "eff_role") else tac.db.role_of(e)
            if T is None or not T.is_missile(role):
                continue
            r = (tac.db.get(e["type"]).get("missile") or {}).get("range") or e.get("range") or 120
            out.append((e, float(r) + VIL4D_KNOT_FIRE_PAD_M))
        except Exception:  # noqa
            continue
    return out


def knot(tac, st, s, m, foes, mode, u):
    """VIL4d fix (owner 09.12.): in attrition after the go riders and elephants take no part in the queue and the relief;
    each waits at a street knot of the village (inside the ring or at its edge: ring_r + VIL4D_KNOT_EDGE_M) near
    the attrition gap (VIL4D_KNOT_MAX_M), out of the fight (no known enemy within VIL4D_KNOT_FREE_M), not faced by a
    free enemy spear (SN4b's twai_cavapproach.facing), off the queue and the foot's street in (VIL4D_Q_FIRST_M) and VIL4D_Q_MIN_M
    from another mounted unit's knot (a taken knot: VIL1_STAGE_STEP_M beside it). Their strikes stay with the existing paths (VIL1 rider strike with VIL3's force
    check, SCV1 vil_riders over the street net with the SCV1/SN4b checks, EL2 for elephants). The knot is kept while it
    stays valid. Returns (x, z), or None (other mode, before the go, switch off, no knot: the old lurk point)."""
    V = _v()
    if not (V.VIL4D_UNITS_ON and V.VIL4D_KNOT_ON and mode == "attrition" and s.get("go") and V._src(s) == V.SRC):
        return None
    try:
        a = s.setdefault("va", {})
        g = next((x for x in m.gaps if x["name"] == a.get("gap")), None)
        if g is None or not getattr(m, "nodes", None):
            return None
        by = st.get("by_id") or {}
        his = [e for e in V._his(st, tac) if not e.get("routing")]
        qf = [V._pos(by[x]) for x in a.get("order") or [] if x in by]
        kn = a.setdefault("knot", {})
        others = [p for x, p in kn.items() if x != u["id"] and x in by and V._alive(by[x])]
        CA, SD = _m("twai_cavapproach"), _m("twai_streets")._seg_d
        way = _m("twai_vilpush")._line(tac, s, m, g)[0]   # the foot's way in: out -> gap -> inner -> plaza
        shooters = _shooters(tac, his) if VIL4D_KNOT_FIRE_ON else []

        def ok(p):
            if not (m.is_inside(*p) or _d(p, m.plaza) <= (m.ring_r or 0.0) + VIL4D_KNOT_EDGE_M):
                return False
            if _d(p, g["pt"]) > VIL4D_KNOT_MAX_M or any(_d(p, V._pos(e)) < VIL4D_KNOT_FREE_M for e in his):
                return False
            if any(_d(p, q) < VIL4D_Q_FIRST_M for q in qf) or any(_d(p, q) < VIL4D_Q_MIN_M for q in others):
                return False
            if any(SD(p, a_, b_) < VIL4D_Q_FIRST_M for a_, b_ in zip(way, way[1:])):
                return False   # never on the foot's street in (the queue and the front walk there)
            if any(_d(p, V._pos(e)) <= r for e, r in shooters):
                return False   # VIL4d fix (owner): not under his missile fire
            return CA.facing(tac, st, {"id": u["id"], "x": p[0], "z": p[1]}, his) is None
        cur = kn.get(u["id"])
        if cur is not None and ok(cur):
            if foes is not None:
                a.setdefault("kgroup", {})[u["id"]] = st.get("tick") or 0
            return cur
        st_m = V.VIL1_STAGE_STEP_M   # a knot taken: VIL1_STAGE_STEP_M beside it (exact knots first)
        ways = _ways(m)
        cs = sorted(((k, (n["c"][0] + dx * st_m, n["c"][1] + dz * st_m)) for n in m.nodes.values()
                     if not VIL4D_KNOT_WAYS_ON or ways.get(n["id"], 0) >= VIL4D_KNOT_MIN_WAYS
                     for k, (dx, dz) in enumerate(((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)))),
                    key=lambda kp: (kp[0] > 0, _d(kp[1], g["inner"]), kp[1]))
        cs = [q for _, q in cs]
        p = next((q for q in cs if ok(q)), None)
        if p is None:
            kn.pop(u["id"], None)
            return None
        kn[u["id"]] = p
        if foes is not None:   # VIL1's own call (knot_wait passes None): VIL1 gives the order this tick
            a.setdefault("kgroup", {})[u["id"]] = st.get("tick") or 0
        _say(s, tac, ("knot", u["id"], p), "VIL4d: %s (%s) waits by the street net at (%.0f, %.0f) near the %s, out of the "
             "fight, for a strike (no part in the queue or the relief)" % (u["id"], V._role(tac, u), p[0], p[1], g["name"]))
        return p
    except Exception as ex:  # noqa
        _say(s, tac, "knoterr", "VIL4d: knot error %s: %s (the old lurk point)" % (type(ex).__name__, ex))
        return None


def knot_wait(tac, st, u):
    """EL2 hook (twai_elshock, an elephant without a target): True when the VIL1 attack is in attrition after the go and
    the elephant has its street knot (knot()); EL2 then gives no follow or halt, VIL1 sends it to the knot. A target
    keeps EL2's strike with its checks. A yield that VIL1 did not follow with an order (he came out, another rule took
    the elephant) gives it back to EL2 for VIL4D_KNOT_RETRY_S. Never raises (False)."""
    try:
        s = tac.__dict__.get("_vil1")
        if not s or s.get("model") is None or (getattr(tac, "battle", None) or {}).get("ai") == "defender":
            return False
        a, now, uid = s.setdefault("va", {}), st.get("tick") or 0, u["id"]
        y, g, b = (a.setdefault(k, {}) for k in ("kyield", "kgroup", "kblock"))
        if now < b.get(uid, -1):
            return False
        if uid in y and y[uid] < now and g.get(uid, -1) < y[uid]:   # yielded last time, VIL1 gave no order
            b[uid] = now + VIL4D_KNOT_RETRY_S
            y.pop(uid)
            _say(s, tac, ("kback", uid, now), "VIL4d: %s got no knot order from VIL1, EL2 keeps it %d s" % (
                uid, VIL4D_KNOT_RETRY_S))
            return False
        if knot(tac, st, s, s["model"], None, s.get("amode"), u) is None:
            return False
        y[uid] = now
        return True
    except Exception:  # noqa
        return False


# ---------------------------------------------------------------- withdraw

def withdraw_now(tac, st, s):
    """True when the VIL1 attack (switch VIL4D_UNITS_ON, after the go) is in withdraw mode and the withdraw is possible:
    the bridge has the withdraw call and the give-up profile (GU1) is not hold; else the mode turns to attrition for
    good ("VIL4d: mode attrition: withdraw not possible ..."). Never raises (an error: False)."""
    V = _v()
    try:
        plan = _m("twai_vilpush").plan_withdraw(s)   # VIL1 fix 09.12.: after the early approach: at the plan
        if not (V.VIL4D_UNITS_ON and V._src(s) == V.SRC and (s.get("go") or plan)) or V.attack_mode(tac, st, s) != "withdraw":
            return False
        if s.get("va_wd"):
            return True
        if not _m("twai_giveup").contact_ok(tac, st):   # GU2 (owner 13.12.): never before the first contact + 120 s
            return False
        no = "the bridge has no withdraw" if not tac.cap("withdraw") else (
            "the give-up profile says hold" if _m("twai_giveup").hold_profile(tac) else None)
        if no:
            s["va_nowd"], s["amode"] = True, "attrition"
            tac.log("VIL4d: mode attrition: withdraw not possible (%s), the attack goes on through one gap" % no)
            return False
        return True
    except Exception as ex:  # noqa
        _say(s, tac, "wderr", "VIL4d: withdraw check error %s: %s (the attack orders go on)" % (type(ex).__name__, ex))
        return False


def withdraw(tac, st, s, foes, used):
    """The withdraw groups of this tick (after withdraw_now). Reuses the hopeless path: tac.hopeless (sticky, as CMD5c
    sets it; Tactician.hopeless_groups takes over in phase engage) and its per-unit branch (wd_group with WF1's check,
    last stand when surrounded). Never raises (an error: no group this tick)."""
    V = _v()
    try:
        GU = _m("twai_giveup")
        if not s.get("va_wd"):
            s["va_wd"] = True
            tac.hopeless = True
            (no_, nh), (qo, qh) = s.get("va_units", (0, 0)), s.get("va_q", (0.0, 0.0))
            tac.log("VIL4d: withdraw: melee units %d vs %d, quality %.2f vs %.2f: the village attack is given up, units "
                    "out of melee withdraw, surrounded units make a last stand" % (no_, nh, qo, qh))
            try:
                tac.ask("Village attack given up (VIL4d): fewer melee units (%d vs %d) and worse quality (%.2f vs %.2f); "
                        "the army withdraws" % (no_, nh, qo, qh))
            except Exception:  # noqa
                pass
        out = []
        for u in tac.own(st):
            uid = u["id"]
            if uid in used:
                continue
            g = (GU.unit_group(   # P2b M1: the hopeless per-unit branch (wd_group with WF1's check, last stand)
                tac, st, u, foes, used, tac.contacts(u, foes), "VIL4d: village attack given up",
                lambda uid, u, c: "VIL4d: withdraw: %s leaves the battlefield%s" % (uid, " (in melee, not surrounded)" if c else ""),
                lambda f: _d(V._pos(f), V._pos(u)), "VIL4d: last stand against %s (cannot get away)"))
            if g is not None:   # None: a phalanx without contact stays (owner 12.12.)
                out.append(g)
        return out
    except Exception as ex:  # noqa
        _say(s, tac, "wderr2", "VIL4d: withdraw error %s: %s (no group this tick)" % (type(ex).__name__, ex))
        return []


# ---------------------------------------------------------------- attrition

def tired(tac, u, near, now):
    """Why the front unit needs relief (HV1 needs_help: fatigue level >= HV_TIRED or men <= HV_WEAK_SHARE; H4: losing
    score >= R2_SCORE with its rates, or wavering, the morale estimate), else None."""
    why = []
    try:
        h = _m("twai_heavyfoot").needs_help(tac, u)
        if h:
            why.append(h)
    except Exception:  # noqa
        pass
    try:
        R2 = _m("twai_relief2")
        lo, sc, f = R2.losing(tac, u, near, now)
        if lo:
            why.append("H4 score %.2f" % sc)
        if R2.wavering(tac, u, now):
            why.append("wavering (morale)")
    except Exception:  # noqa
        pass
    return ", ".join(why) or None


def _fat(tac, uid):
    try:
        return float(_m("twai_relief2")._fat(tac, uid))
    except Exception:  # noqa
        return 0.0


def busy(tac, u, foes, now):
    """u fights (NR1's melee evidence: an enemy in contact and within NR_CLOSE_M or own losses): the VIL1 orders lead."""
    NR = _m("twai_noretreat")
    near = NR.touching(u, foes)
    return bool(near) and NR.fighting(tac, u, now, near)


def fresh(tac, a, v, front, foes, cm, now):
    """v may relieve the front unit: not in melee, fatigue at most H4's R2_FRESH_MAX, at least NR1's NR_RELIEF_MEN of
    the front unit's men (else NR1 does not count it), not relieved itself within H4's R2_REST_S, not in need itself."""
    R2, NR = _m("twai_relief2"), _m("twai_noretreat")
    if busy(tac, v, foes, now):
        return False
    if _fat(tac, v["id"]) > R2.R2_FRESH_MAX or v["men"] < NR.NR_RELIEF_MEN * front["men"]:
        return False
    if now - a.setdefault("rest", {}).get(v["id"], -1e9) < R2.R2_REST_S:
        return False
    return tired(tac, v, [], now) is None


def _way(tac, st, u, dst, **kw):
    """twai_vil5.way (owner addition 09.12.): {"how", "pts", ...} or None (no street net there, switch off, error)."""
    try:
        return _m("twai_vil5").way(tac, st, u, tuple(dst), **kw)
    except Exception:  # noqa
        return None


def _wps(u, w):
    """Street points of a way result between the unit and its end point (the unit's own spot left out)."""
    p = (float(u["x"]), float(u["z"]))
    return [list(q) for q in (w.get("pts") or [])[:-1] if _d(q, p) > 10.0]


def _column(tac, m, g, fp):
    """The queue line from the front unit's spot fp back along the street to the gap and out along the gap axis."""
    V = _v()
    pts = [tuple(fp)]
    if m.is_inside(*fp):
        try:
            V5, STR, RT = _m("twai_vil5"), _m("twai_streets"), _m("twai_route")
            src, dn = V5._src(m, fp), V5._dst(m, g["inner"])
            r = STR.path(m, src, dn) if src and dn is not None else None
            if r:
                pts += [tuple(p) for p in RT.knots(m, r[1])]
        except Exception:  # noqa
            pass
        if _d(fp, g["pt"]) > _d(g["inner"], g["pt"]):
            pts.append(tuple(g["inner"]))
        pts.append(tuple(g["pt"]))
    pts.append(tuple(V._add(g["pt"], g["out"], 600.0)))
    return pts


def _at(pts, d):
    for a, b in zip(pts, pts[1:]):
        L = _d(a, b)
        if d <= L and L > 0:
            k = d / L
            return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
        d -= L
    return pts[-1]


def slots(pts, n, first=None, step=None):
    """n queue points along the line pts: from VIL4D_Q_FIRST_M behind its start, VIL1_STAGE_STEP_M apart, never two
    within VIL4D_Q_MIN_M (a bend: the next point moves on)."""
    first = VIL4D_Q_FIRST_M if first is None else first
    step = _v().VIL1_STAGE_STEP_M if step is None else step
    total = sum(_d(a, b) for a, b in zip(pts, pts[1:]))
    out, d = [], first
    while len(out) < n and d <= total:
        p = _at(pts, d)
        if all(_d(p, q) >= VIL4D_Q_MIN_M for q in out) and _d(p, pts[0]) >= VIL4D_Q_MIN_M:
            out.append(p)
            d += step
        else:
            d += 5.0
    if len(out) < n:   # the line is used up (never with 600 m outside): further out along its last leg
        a, b = (pts[-2], pts[-1]) if len(pts) > 1 else ((pts[0][0], pts[0][1] - 1.0), pts[0])
        L = _d(a, b) or 1.0
        ux, uz = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        q = out[-1] if out else b
        while len(out) < n:
            q = (q[0] + ux * step, q[1] + uz * step)
            out.append(q)
    return out


def attrition(tac, st, s, m, foes, used, out, now, gs, want, mode):
    """Hook of twai_village._attack: (ids ordered here, want without them for the street walk _vwalk). Active for the
    VIL1 attack in mode attrition after the go (switch VIL4D_UNITS_ON); else (set(), want)."""
    V = _v()
    if not (V.VIL4D_UNITS_ON and mode == "attrition" and s.get("go") and V._src(s) == V.SRC and gs):
        return set(), want
    got = _attrition(tac, st, s, m, foes, used, out, now, gs[0], want.get(gs[0]["name"]) or [])
    return got, {k: [u for u in v if u["id"] not in got] for k, v in want.items()}


def _attrition(tac, st, s, m, foes, used, out, now, g, us):
    """Attrition through gap g after the go: the queue order, the relief job and the column. us: the gap's foot in plan
    order. The front unit gets no order here (the VIL1 orders and the street walk lead it). Returns the ids that got an
    order here. Never raises (an error: the VIL1 orders as before)."""
    V = _v()
    got = set()
    try:
        NR = _m("twai_noretreat")
        name = g["name"]
        a = s.setdefault("va", {})
        if a.get("gap") != name:
            a.update(gap=name, order=[], job=None, back={}, anchor=None)
        by = {u["id"]: u for u in us}
        order = [x for x in a.get("order") or [] if x in by] + [u["id"] for u in us if u["id"] not in (a.get("order") or [])]
        a["order"] = order
        if not order:
            return got
        cm = V._contact()
        front = by[order[0]]
        near = NR.touching(front, foes)
        job = a.get("job")
        if job is not None:
            why = None
            if job["from"] != front["id"] or any(x not in by for x in job["rel"]):
                why = "the unit or its reliever is gone"
            elif not near:
                why = "no enemy in contact any more"
            elif now - job["t0"] > 2 * _m("twai_relief2").R2_JOB_S:
                why = "no hand-over in %d s" % (now - job["t0"])
            if why:
                tac.log("VIL4d: relief %s -> %s at gap %s ended (%s)" % (job["from"], "+".join(job["rel"]), name, why))
                a["job"] = job = None
        if job is None and near:
            why = tired(tac, front, near, now)
            if why:
                pool = [by[x] for x in order[1:] if x not in a["back"] and fresh(tac, a, by[x], front, foes, cm, now)]
                rel, foe = [], []
                for e in sorted(near, key=lambda x: (-x["men"], x["id"])):   # NR1b: one reliever per enemy in contact
                    for v in sorted(pool, key=lambda v: (_d(V._pos(v), V._pos(e)), v["id"])):
                        w = _way(tac, st, v, V._pos(e), target=e["id"], who="VIL4d relief")
                        if w is not None and w["how"] == "stay":
                            continue
                        pool.remove(v)
                        rel.append(v["id"])
                        foe.append(e["id"])
                        break
                if rel and len(rel) == len(near):
                    a["job"] = job = {"from": front["id"], "rel": rel, "foe": foe, "t0": now, "why": why}
                    tac.log("VIL4d: relief %s -> %s at gap %s (%s)" % (front["id"], "+".join(rel), name, why))
                else:
                    _say(s, tac, ("nofresh", front["id"]), "VIL4d: %s at gap %s needs relief (%s): no fresh queued unit "
                         "%s" % (front["id"], name, why, "(none free)" if not rel else "for each of his %d units" % len(near)))
        # the column behind the front unit (laid anew when the front moved VIL4D_Q_MOVE_M)
        fp = V._pos(front)
        march = not near
        if march != a.get("march"):
            a["march"], a["anchor"] = march, None
        if a.get("anchor") is None or _d(a["anchor"], fp) > (VIL4D_Q_MARCH_MOVE_M if march else VIL4D_Q_MOVE_M):
            a["anchor"] = fp
        first = VIL4D_Q_MARCH_FIRST_M if march else VIL4D_Q_FIRST_M
        rel = set(job["rel"]) if job else set()
        pts = _column(tac, m, g, a["anchor"])
        if job is not None:   # the relievers move in; the hand-over waits for NR1's relievers()
            by_all = st["by_id"]
            for rid, eid in zip(job["rel"], job["foe"]):
                v, e = by[rid], by_all.get(eid)
                if e is None or not V._alive(e) or e["id"] not in {x["id"] for x in near}:
                    e = max(near, key=lambda x: x["men"])
                w = _way(tac, st, v, V._pos(e), target=e["id"], who="VIL4d relief")
                if w is not None and w["how"] == "detour" and len(w["pts"]) >= 3:
                    V._group(tac, s, out, used, rid, "%s %s through" % (name, rid), now, task="move",
                             to=list(w["pts"][-2]), waypoints=[list(p) for p in w["pts"][1:-2]], run=True)
                else:
                    V._group(tac, s, out, used, rid, "%s %s fight" % (name, rid), now, task="attack",
                             target=e["id"], on_target_lost="nearest", run=True)
                tac.notes[rid] = "VIL4d: relieves %s at gap %s against %s" % (front["id"], name, e["id"])
                got.add(rid)
            rl = NR.relievers(NR._mem(tac), tac.own(st), front, near, now, {}, foes, NR.free_set(tac, st), tac)
            if rl and set(job["rel"]) & set(rl):
                new = job["rel"] + [x for x in order if x not in rel and x != front["id"]] + [front["id"]]
                k = len(new) - 2
                slot = slots(_column(tac, m, g, V._pos(by[job["rel"][0]])), k + 1)[k]
                w = _way(tac, st, front, slot, fight=False, target=job["foe"][0], who="VIL4d back to the queue")
                if w is not None and w["how"] == "stay":
                    _say(s, tac, ("backstay", front["id"], now // 10), "VIL4d: relief %s -> %s at gap %s waits: no way "
                         "back to the queue end (%s)" % (front["id"], "+".join(job["rel"]), name, w.get("why")))
                else:
                    held = NR.NR_PHALANX_HOLD and NR.phalanx(tac, front) and not st.get("pa1_field")
                    note = "" if not held else (" (NRP1 fix: the phalanx leaves too)" if _m("twai_vilpush").NRP1_VIL_ON
                                                else " (NR1d holds a phalanx in melee)")
                    tac.log("VIL4d: relief %s -> %s at gap %s: handed over after %d s (NR1 relievers: %s), %s walks back "
                            "to the queue end%s" % (front["id"], "+".join(job["rel"]), name, now - job["t0"],
                                                    ", ".join(rl), front["id"], note))
                    a["order"] = order = new
                    a["back"][front["id"]] = now
                    a.setdefault("rest", {})[front["id"]] = now
                    s["through"].pop(front["id"], None)
                    s.setdefault("nowp", set()).discard(front["id"])
                    a["job"] = job = None
                    a["anchor"] = V._pos(by[order[0]])
                    rel = set()
                    pts = _column(tac, m, g, a["anchor"])
        waiting = [x for x in order[1:] if x not in rel]
        sl = slots(pts, len(waiting), first)
        for i, uid in enumerate(waiting):
            u, p = by[uid], sl[i]
            back = uid in a["back"]
            if back and (_d(V._pos(u), p) <= V.VIL1_READY_M or now - a["back"][uid] > 2 * _m("twai_relief2").R2_REST_S):
                a["back"].pop(uid, None)
                back = False
            if not back and busy(tac, u, foes, now):
                continue   # a queued unit in melee: the VIL1 orders fight it (NR1 holds it anyway)
            kw = {}
            if _d(V._pos(u), p) > VIL4D_WAY_M:
                w = _way(tac, st, u, p, fight=not back, who="VIL4d %s" % ("back to the queue" if back else "queue"))
                if w is not None and w["how"] == "stay" and not back:
                    p = V._pos(u)   # no way there: it holds where it stands
                elif w is not None and w["how"] in ("direct", "detour"):
                    kw["waypoints"] = _wps(u, w)
            V._group(tac, s, out, used, uid, "%s %s stage" % (name, uid), now, task="move", to=list(p),
                     face=list(a["anchor"]), run=back or _d(V._pos(u), p) > 80.0, **dict(V._pt(uid, p), **kw))
            tac.notes[uid] = "VIL4d: %s at gap %s, place %d in the queue" % (
                "walks back" if back else "waits", name, i + 1)
            got.add(uid)
        return got
    except Exception as ex:  # noqa
        _say(s, tac, "atterr", "VIL4d: attrition error %s: %s (the VIL1 orders go on)" % (type(ex).__name__, ex))
        return got
