"""twai_detailstrike.py - DD2 (owner 29.11.): small enemy groups out of reach of their friends are beaten in detail;
his general is hunted at long range (generalises EK1, which covers lone riders inside the CMD4 cavalry group only).

Why: game test 20261129_172557 battle 2: the player's general E1.1 and one javelin rider rode alone round TWAI's army;
DD1 dropped its strike, CMD4 only screened (EK1 now covers that case inside CMD4). Owner rules 29.11.: never pass up an
easy kill; the power ratio of the units that really take part decides; near threats first; the enemy general is never
unimportant; riders never charge pikes, hoplites or spears frontally (flank or rear only).

Rule (plain field battle only: twai_localplan.plain_field as TERR2b, not ambush, village, fort, settlement, siege, sea
or river crossing; phases hold, advance, engage; late pass after JG1, before WR1 and ESC1, so ESC1 still judges every
run; switches DD2_ON for groups, DD2G_ON for his general):
- Strikers: own melee riders (json role shock_cav, melee_cav; not the general, not routing, at least DD2_MEN_SHARE of
  their start men, not in melee) that are idle: their group is a role default or calm group (twai_arbiter classes
  role and calm) without an attack target, no CMD4 member, no PT1 task, no directive, no running VIS1e, VIS1c or SEEK1
  job (busy_riders: those run later in the step), and twai_arbclaim.may_take lets DD1's class take them. The army
  needs a rider (it stays): an enemy rider outside the target group within DD2_NEED_M of it (it screens a flank), or
  the rest of our army would hold less than min(1.0, our ratio now) against the rest of his (Tactician.power).
- Groups: his known units (VIS1 view), alive, not routing, in single linkage groups of DD2_LINK_M; a group with a unit
  in melee is part of the main fight (other rules). Targets inside a group: never a spear, hoplite or pike unit (a free
  one is never charged frontally and never flanked while free, owner rule FL1); never one in blocked (not visible:
  hidden shooters and ghosts; a VIS1c chase, VIS1e job or SEEK1 team target; a foot missile unit or artillery shooting
  at us while VIS1e owns that case: TWAI the defender in VIS1e's phases); his general first, then missile units,
  then the weakest. Ratio = sum over strikers of 1 / sum over the group of 1 / twai_gangpower.ratio (as CMD4 and
  EK1): DD2_RIDER_R against a group of mostly riders, else DD2_FOOT_R. Strikers are added nearest first (at most
  DD2_MAX) until the ratio holds; each reaches the target within DD2_REACH_S, is at least as fast as the target, and
  rides past no spear or pike front (DD2_LANE_M from the ride inside DD2_FRONT_DEG of that unit's facing).
- Alone: no other enemy unit within DD2_ALONE_M of the group and none that reaches the group before our arrival plus
  the fight (DD2_BREAK_S / (ratio - 1), between DD2_FIGHT_MIN_S and DD2_FIGHT_MAX_S).
- Near threats first: a group under DD2_SMALL of his known power whose nearest unit stands more than DD2_FAR_M from
  our foot is left alone while another enemy unit stands within DD2_NEAR_M of our foot.
- His general (DD2G_ON), escort = his units within DD2G_ESCORT_M of him, at most DD2G_ESCORT_N: never "small and far";
  ratio DD2_FOOT_R against general and escort, DD2_SPEAR_R when a spear or pike unit is in the escort; contact within
  DD2G_REACH_S (strikers faster than him, no spear or pike front on the way); no other enemy reaches the escort before
  the fight is decided (no DD2_ALONE_M radius). He goes first.
- One strike at a time: group "DD1 strike <target> DD2" (DD1's arbitration class task through twai_arbclaim.take,
  twai_front2 keep and twai_pikes no recruit), attack at a run. Re-checked every DD2_CHECK_S: it stops when the target
  is gone (next target of the group, else done), help comes, the ratio drops under its need minus DD2_KEEP_D, or a
  striker cannot catch it any more; the claims are released at once.
- DD2_MELEE_KEEP (fix 02.12.2026, test_twai_la1 scene 6): a striker in melee with the job still running keeps its
  strike order (it passes every other striker test). Before, it got no order in melee, the Hammer role default pulled
  it out, out of contact DD2 sent it back in: a flip each tick while DD2 held the claim (prio 70).
Log "DD2: ...". Never raises. No import of twai_tactics.
All values are chosen by us (owner 29.11.: decisions left to us); the owner may change them.
"""
import math
import sys

DD2_ON = True             # owner 29.11.: new switch on (he turns it off if his game test shows a problem)
DD2G_ON = True            # owner 29.11.: his general with at most 2 escorts is hunted at long range
DD2_LINK_M = 100.0        # chosen by us: his units this close (chain) support each other: one group
DD2_FOOT_R = 1.5          # chosen by us (brief): local ratio against a foot group and against his general and escort
DD2_RIDER_R = 2.0         # chosen by us: ... against a group of mostly riders (EK1 2.0)
DD2_SPEAR_R = 2.0         # owner 29.11.: ... against his general when spears or pikes are in his escort
DD2_KEEP_D = 0.2          # chosen by us: a running strike stops under its need minus this (CMD4 keep band)
DD2_REACH_S = 30.0        # chosen by us: a striker reaches a group target within this (EK1 30 s)
DD2_ALONE_M = 200.0       # chosen by us: no other enemy unit within this of the group (EK1 200 m)
DD2G_REACH_S = 45.0       # owner 29.11.: his general: contact within about this
DD2G_ESCORT_M = 80.0      # chosen by us: his units this close to his general are his escort
DD2G_ESCORT_N = 2         # owner 29.11.: at most this many escort units
DD2_BREAK_S = 30.0        # chosen by us: a small group breaks in about this / (ratio - 1) seconds ...
DD2_FIGHT_MIN_S = 20.0    # ... at least this (EK1 strike time) ...
DD2_FIGHT_MAX_S = 90.0    # ... at most this
DD2_SMALL = 0.15          # chosen by us: a group under this share of his known power is small ...
DD2_FAR_M = 250.0         # ... and far when its nearest unit stands farther than this from our army ...
DD2_NEAR_M = 250.0        # ... while another enemy unit stands this close to our army (near threats first)
DD2_LANE_M = 40.0         # chosen by us: a ride passes no spear or pike unit closer than this inside its front (FE1)
DD2_FRONT_DEG = 60.0      # chosen by us: a spear or pike unit's front: this either side of its facing (LF2 sector)
DD2_NEED_M = 150.0        # chosen by us: an enemy rider this close to our rider: it screens a flank, the army needs it
DD2_CHECK_S = 3           # chosen by us: a running strike is re-checked every this many seconds
DD2_MAX = 3               # chosen by us: at most this many strikers
DD2_MEN_SHARE = 0.5       # chosen by us: a striker has at least this share of its start men
DD2_CONTACT_M = 10.0      # contact distance in the arrival times
DD2_SPEED = 3.0           # m/s when the unit json has no speed
DD2_SAY_S = 30            # a repeated skip line at most this often
PHASES = ("hold", "advance", "engage")
STRIKE_ROLES = ("shock_cav", "melee_cav")
FREE_CLASSES = ("role", "calm")
SRC = "DD1"               # the claim class of DD1 (task): no ARB change
DD2_MELEE_KEEP = True     # fix 02.12.2026: a striker of the running job keeps its order in melee (no Hammer flip)
NAME = "DD1 strike %s DD2"


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _unit(dx, dz):
    n = math.hypot(dx, dz)
    return (dx / n, dz / n) if n > 1e-6 else None


def _ang(a, b):
    return math.degrees(math.acos(max(-1.0, min(1.0, a[0] * b[0] + a[1] * b[1]))))


def _names(us):
    return ", ".join(sorted((u["id"] for u in us), key=lambda i: (len(i), i)))


def _pw(tac, u):
    try:
        return max(0.0, float(tac.power(u)))
    except Exception:  # noqa: BLE001
        return float(u.get("men") or 0)


def _role(tac, u):
    try:
        return tac.db.role_of(u)
    except Exception:  # noqa: BLE001
        return None


def _gen(tac, u):
    try:
        return bool(tac.is_general(u))
    except Exception:  # noqa: BLE001
        return bool(u.get("general"))


def _rider(tac, u):
    try:
        return bool(_mod("twai_linekeep").is_cav_u(tac, u))
    except Exception:  # noqa: BLE001
        return u.get("kind") == "cav"


def _spear(tac, u):
    try:
        return bool(_mod("twai_linekeep").spear_type(tac, u))
    except Exception:  # noqa: BLE001
        return False


def _missile(tac, u):
    return _role(tac, u) in ("missile_inf", "javelin_inf", "missile_cav", "artillery")


def _speed(tac, u):
    try:
        d = tac.db.get(u["type"]) or {}
        return float(d.get("speed_run") or d.get("speed_walk") or DD2_SPEED)
    except Exception:  # noqa: BLE001
        return DD2_SPEED


def _eta(tac, u, p):
    return max(0.0, _d(_p(u), p) - DD2_CONTACT_M) / max(0.5, _speed(tac, u))


def _centre(us):
    us = list(us)
    return (sum(float(u["x"]) for u in us) / len(us), sum(float(u["z"]) for u in us) / len(us))


def _mem(tac, now):
    m = tac.__dict__.get("_dd2")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_dd2"] = {"tick": None, "job": None, "said": {}}
    m["tick"] = now
    return m


def _say(tac, m, key, now, text):
    if now - m["said"].get(key, -10 ** 9) >= DD2_SAY_S:
        m["said"][key] = now
        tac.log(text)


def value(tac, ours, his):
    """Local ratio: sum over ours of 1 / sum over his of 1 / twai_gangpower.ratio (CMD4's group value)."""
    GP = _mod("twai_gangpower")
    tot = 0.0
    for u in ours:
        load = sum(1.0 / max(1e-6, GP.ratio(tac, u, e)) for e in his)
        tot += 1.0 / max(1e-6, load) if load > 0 else 0.0
    return tot


def t_fight(r):
    if r <= 1.0 + 1e-6:
        return DD2_FIGHT_MAX_S
    return max(DD2_FIGHT_MIN_S, min(DD2_FIGHT_MAX_S, DD2_BREAK_S / (r - 1.0)))


def _seg_k(p, a, b):
    """(closest point to p on the segment a-b, its distance from a)."""
    ax, az = b[0] - a[0], b[1] - a[1]
    L2 = ax * ax + az * az
    k = 0.0 if L2 <= 1e-9 else max(0.0, min(1.0, ((p[0] - a[0]) * ax + (p[1] - a[1]) * az) / L2))
    return (a[0] + k * ax, a[1] + k * az), k * math.sqrt(L2)


def spear_front(tac, u, tgt, his):
    """The spear, hoplite or pike unit whose front the ride u -> tgt passes, or None: the ride comes within DD2_LANE_M
    of it, and the ride's way in (the point DD2_LANE_M before the nearest point, or the start) lies inside
    DD2_FRONT_DEG of its facing. A unit without a known facing counts as facing the rider."""
    a, b = _p(u), _p(tgt)
    L = _d(a, b)
    for s in his:
        if s["id"] == tgt["id"] or s.get("routing") or not _spear(tac, s):
            continue
        q, at = _seg_k(_p(s), a, b)
        if _d(q, _p(s)) > DD2_LANE_M:
            continue
        back = max(0.0, at - DD2_LANE_M)
        pin = (a[0] + (b[0] - a[0]) * back / L, a[1] + (b[1] - a[1]) * back / L) if L > 1e-6 else a
        f = None
        try:
            f = _mod("twai_faceguard")._vec(s.get("bearing")) if s.get("bearing") is not None else None
        except Exception:  # noqa: BLE001
            f = None
        v = _unit(pin[0] - s["x"], pin[1] - s["z"]) or _unit(a[0] - s["x"], a[1] - s["z"])
        if f is None or v is None or _ang(f, v) <= DD2_FRONT_DEG:
            return s
    return None


def plain(tac, st):
    """The field step of a plain field battle (twai_localplan.plain_field, the gate of TERR2b and LV1): no ambush,
    village, fort, settlement, siege, sea or river crossing battle and no unknown battle type."""
    try:
        return bool(_mod("twai_linekeep").gate(tac, st)) and bool(_mod("twai_localplan").plain_field(tac)[0])
    except Exception:  # noqa: BLE001
        return False


def busy_riders(tac):
    """Own units with a running job of VIS1e (far archers), VIS1c (hidden shooter chase) or SEEK1 (search teams):
    those modules run after DD2 in the step, DD2 leaves their units."""
    out = set()
    try:
        out |= set(_mod("twai_farshooter").jobs(tac))
    except Exception:  # noqa: BLE001
        pass
    out |= set(((tac.__dict__.get("_vis1c") or {}).get("chase") or {}))
    out |= set((tac.__dict__.get("_seek1") or {}).get("owned") or ())
    return out


def blocked(tac, st, his, own, now):
    """Enemy ids DD2 never targets: not visible (hidden shooters and ghosts: VIS1, VIS1c and SEEK1 handle them), the
    target of a VIS1c chase, a VIS1e job or a SEEK1 team, and a foot missile unit or artillery that can shoot at us
    (an own unit within its range + VIS1E_PAD_M, twai_farshooter.victim; no wait for VIS1's ammo drop) while VIS1e
    owns that case: TWAI the defender in VIS1e's phases, also with VIS1E_ON off (the old engine then)."""
    out = {e["id"] for e in his if e.get("visible") is False or e.get("ghost")}
    try:
        out |= set(_mod("twai_shooterfoe").chased(tac))
    except Exception:  # noqa: BLE001
        pass
    try:
        FS = _mod("twai_farshooter")
        out |= {j.get("foe") for j in FS.jobs(tac).values()}
        if FS.defender(tac) and getattr(tac, "phase", None) in FS.VIS1E_PHASES:   # its case, also with VIS1e off
            for e in his:
                if _role(tac, e) in FS.TARGET_ROLES and e["id"] not in out:
                    if FS.victim(tac, e, own) is not None:
                        out.add(e["id"])
    except Exception:  # noqa: BLE001
        pass
    try:
        out |= {t.get("target") for t in _mod("twai_seek").teams(tac) if t.get("target")}
    except Exception:  # noqa: BLE001
        pass
    return out


def strikers(tac, st, groups, foes, now, keep=()):
    """Idle own melee riders DD2 may take (see the module text). keep: striker ids that may be in melee."""
    LK, AC, ARB, C4 = (_mod("twai_linekeep"), _mod("twai_arbclaim"), _mod("twai_arbiter"), _mod("twai_cmdcav"))
    gof = LK.group_of(groups)
    off = set(getattr(tac, "directives", None) or {}) | set(getattr(tac, "retreating", None) or {}) \
        | set(getattr(tac, "withdrawn", None) or ()) | set(getattr(tac, "hands_off", None) or ()) \
        | busy_riders(tac)   # VIS1e, VIS1c and SEEK1 jobs keep their riders
    out = []
    for u in tac.own(st):
        uid = u["id"]
        if (uid in off or _gen(tac, u) or u.get("routing") or _role(tac, u) not in STRIKE_ROLES
                or (u.get("men") or 0) < DD2_MEN_SHARE * max(1, (tac.init_men or {}).get(uid) or u.get("men") or 1)
                or (uid not in keep and LK.melee(u, foes))):
            continue
        g = gof.get(uid) or {}
        name = str(g.get("name") or "")
        if not name.startswith("DD1 strike"):
            if g and (ARB.owner_of(name)[1] not in FREE_CLASSES or g.get("target") or g.get("task") == "attack"):
                continue
            try:
                if C4.member(tac, uid, now) or AC.pt1_locked(tac, uid, st) or not AC.may_take(tac, uid, SRC, now):
                    continue
            except Exception:  # noqa: BLE001
                continue
        out.append(u)
    return out


def _targets(tac, grp, gen=False, block=()):
    """Targets of a group: no spear, hoplite or pike unit, none in block (see blocked); his general first (only in
    his general's own strike, gen), then missiles, then the weakest."""
    return sorted((e for e in grp if not _spear(tac, e) and (gen or not _gen(tac, e)) and e["id"] not in block),
                  key=lambda e: (
        not _gen(tac, e), not _missile(tac, e), _pw(tac, e), e["id"]))


def _need(tac, grp, gen):
    if gen:
        return DD2_SPEAR_R if any(_spear(tac, e) for e in grp) else DD2_FOOT_R
    rp = sum(_pw(tac, e) for e in grp if _rider(tac, e))
    return DD2_RIDER_R if rp >= 0.5 * (sum(_pw(tac, e) for e in grp) or 1.0) else DD2_FOOT_R


def plan(tac, st, grp, tgt, cands, his, own, gen):
    """(strikers, why) for a strike on tgt of the group grp, or (None, reason). Pure check, no orders."""
    need = _need(tac, grp, gen)
    reach = DD2G_REACH_S if gen else DD2_REACH_S
    pt, vt = _p(tgt), _speed(tac, tgt)
    ids = {e["id"] for e in grp}
    others = [e for e in his if e["id"] not in ids]
    ok, why_not = [], None
    for u in sorted(cands, key=lambda x: (_eta(tac, x, pt), x["id"])):
        if _speed(tac, u) < vt:
            why_not = why_not or "%s slower than %s" % (u["id"], tgt["id"])
            continue
        if _eta(tac, u, pt) > reach:
            why_not = why_not or "%s reaches %s in %d s (more than %d)" % (u["id"], tgt["id"], _eta(tac, u, pt), reach)
            continue
        s = spear_front(tac, u, tgt, his)
        if s is not None:
            why_not = why_not or "the way of %s passes the front of %s" % (u["id"], s["id"])
            continue
        if any(_rider(tac, e) and _d(_p(e), _p(u)) <= DD2_NEED_M for e in others):
            why_not = why_not or "%s screens against a rider near it" % u["id"]
            continue
        ok.append(u)
    team, r = [], 0.0
    for u in ok:
        if r >= need or len(team) >= DD2_MAX:
            break
        team.append(u)
        r = value(tac, team, grp)
    if not team or r < need:
        return None, why_not or "ratio %.2f under %.1f" % (r, need)
    t_in = max(_eta(tac, u, pt) for u in team)
    t_f = t_fight(r)
    near = min((min(_d(_p(o), _p(e)) for e in grp) for o in others), default=None)
    if not gen and near is not None and near <= DD2_ALONE_M:
        return None, "not alone (nearest other enemy %d m)" % round(near)
    gc = _centre(grp)
    help_t = min((_eta(tac, o, gc) for o in others), default=None)
    if help_t is not None and help_t < t_in + t_f:
        return None, "help in %d s before the strike is over (%d s + fight %d s)" % (help_t, t_in, t_f)
    O = sum(_pw(tac, u) for u in own)
    P = _mod("twai_fullarmy").total(tac, his, lambda e: _pw(tac, e), st)   # ARMY1: his full army
    ps, pg = sum(_pw(tac, u) for u in team), sum(_pw(tac, e) for e in grp)
    if P - pg > 0 and O > 0 and (O - ps) / (P - pg) < min(1.0, O / P) - 1e-9:
        return None, "the army needs them (rest %.2f against his rest, now %.2f)" % ((O - ps) / (P - pg), O / P)
    why = "ratio %.2f, needs %.1f; %s; %s %.1f vs %.1f m/s, contact in %d s; his help %s" % (
        r, need, "nearest other enemy %s" % ("none" if near is None else "%d m" % round(near)),
        team[0]["id"], _speed(tac, team[0]), vt, round(t_in),
        "none" if help_t is None else "in %d s (strike %d s + fight %d s)" % (round(help_t), round(t_in), round(t_f)))
    return team, why


def _gen_group(tac, his):
    """(his general, escort list) for each his general with at most DD2G_ESCORT_N escort units."""
    out = []
    for g in his:
        if not _gen(tac, g):
            continue
        esc = [e for e in his if e["id"] != g["id"] and _d(_p(e), _p(g)) <= DD2G_ESCORT_M]
        if len(esc) <= DD2G_ESCORT_N:
            out.append((g, esc))
    return out


def apply(tac, st, groups, foes):
    """Tactician.step late pass hook (after JG1, before WR1 and ESC1). Changes groups in place. Never raises."""
    if not (DD2_ON or DD2G_ON):
        return
    try:
        _apply(tac, st, groups, foes)
    except Exception as e:  # noqa: BLE001
        try:
            if not tac.__dict__.get("_dd2_err"):
                tac.__dict__["_dd2_err"] = True
                tac.log("DD2 error: %s" % e)
        except Exception:  # noqa: BLE001
            pass


def _stop(tac, m, why):
    job = m["job"]
    if not job:
        return
    AC = _mod("twai_arbclaim")
    for uid in job["ids"]:
        try:
            AC.release(tac, uid)
        except Exception:  # noqa: BLE001
            pass
    tac.log("DD2: the strike on %s stops (%s): %s back to the engine" % (job["tgt"], why, ", ".join(job["ids"])))
    m["job"] = None


def _apply(tac, st, groups, foes):
    now = int(st.get("tick") or 0)
    m = _mem(tac, now)
    if not plain(tac, st) or getattr(tac, "phase", None) not in PHASES:
        _stop(tac, m, "no plain field step")
        return
    foes = tac.foes(st) if foes is None else foes
    his = [e for e in foes or () if e.get("side") == "E" and (e.get("men") or 0) > 0 and not e.get("routing")
           and e.get("kind") != "ship"]
    own = [u for u in tac.own(st) if not u.get("routing")]
    body = [u for u in own if not _gen(tac, u)] or own
    if not his or not body:
        _stop(tac, m, "no enemy seen")
        return
    cands = strikers(tac, st, groups, foes, now)
    m["block"] = blocked(tac, st, his, own, now)
    job = m["job"]
    if job:
        run_c = strikers(tac, st, groups, foes, now, set(job["ids"])) if DD2_MELEE_KEEP else cands
        _run(tac, st, groups, foes, m, job, his, own, run_c, now)
        if m["job"]:
            return
    _new(tac, st, groups, foes, m, his, own, body, cands, now)


def _groups_of(tac, his, own, block=()):
    """Candidate (group, target, is general) in order: his general first (DD2G_ON), then groups by distance."""
    out = []
    if DD2G_ON:
        for g, esc in _gen_group(tac, his):
            if g["id"] not in block:
                out.append(([g] + esc, g, True))
    if DD2_ON:
        FC = _mod("twai_frontface")
        for c in FC.clusters(list(his), DD2_LINK_M):
            if any(c2[1]["id"] in {e["id"] for e in c} for c2 in out):
                continue   # his general's group is judged as general and escort
            ts = _targets(tac, c, False, block)
            if ts:
                out.append((c, ts[0], False))
    return out


def _new(tac, st, groups, foes, m, his, own, body, cands, now):
    if not cands:
        return
    LK = _mod("twai_linekeep")
    P = sum(_pw(tac, e) for e in his) or 1.0
    foot = [u for u in body if LK.foot(tac, u)] or body   # "far from our army": from our foot, not the wing riders
    order = _groups_of(tac, his, own, m.get("block") or ())
    order.sort(key=lambda x: (not x[2], min(_d(_p(x[1]), _p(u)) for u in body), x[1]["id"]))
    for grp, tgt, gen in order:
        ids = {e["id"] for e in grp}
        if any(LK.melee(e, own) for e in grp):
            continue   # bound: part of the main fight, other rules
        if not gen:
            far = min(_d(_p(e), _p(u)) for e in grp for u in foot)
            near = [e for e in his if e["id"] not in ids and min(_d(_p(e), _p(u)) for u in foot) <= DD2_NEAR_M]
            if sum(_pw(tac, e) for e in grp) < DD2_SMALL * P and far > DD2_FAR_M and near:
                _say(tac, m, ("far", tgt["id"]), now, "DD2: %s small and far (%d m, %d %% of his power): near "
                     "threats first (%s)" % (_names(grp), round(far), round(100 * sum(_pw(tac, e) for e in grp) / P),
                                             _names(near[:3])))
                continue
        team, why = plan(tac, st, grp, tgt, cands, his, own, gen)
        if team is None:
            if gen:
                _say(tac, m, ("gen", tgt["id"], why.split(" ")[0]), now, "DD2: his general %s not hunted (%s)" % (
                    tgt["id"], why))
            continue
        m["job"] = {"tgt": tgt["id"], "grp": sorted(ids), "ids": [u["id"] for u in team], "gen": gen,
                    "t0": now, "check": now}
        if gen:
            esc = [e for e in grp if e["id"] != tgt["id"]]
            tac.log("DD2: his general %s (%s) hunted by %s (%s)" % (
                tgt["id"], "escort " + _names(esc) if esc else "alone", _names(team), why))
        else:
            tac.log("DD2: %s strike %s of the alone group %s (%s)" % (_names(team), tgt["id"], _names(grp), why))
        _orders(tac, groups, m["job"], team, tgt, now)
        return


def _run(tac, st, groups, foes, m, job, his, own, cands, now):
    by = {e["id"]: e for e in his}
    grp = [by[i] for i in job["grp"] if i in by]
    LK = _mod("twai_linekeep")
    team = [u for u in cands if u["id"] in job["ids"]]
    fight = [u for u in own if u["id"] in job["ids"] and u["id"] not in {x["id"] for x in team} and LK.melee(u, foes)]
    keep = {u["id"] for u in team} | {u["id"] for u in fight}   # in melee: fights on under F5 and the engine
    if len(keep) < len(job["ids"]):
        lost = [i for i in job["ids"] if i not in keep]
        tac.log("DD2: %s leave the strike on %s (taken by another rule)" % (", ".join(lost), job["tgt"]))
        job["ids"] = [i for i in job["ids"] if i in keep]
    if not job["ids"]:
        _stop(tac, m, "no striker left")
        return
    tgt = by.get(job["tgt"])
    if tgt is None or tgt["id"] in m["block"]:
        nxt = _targets(tac, grp, job["gen"], m["block"])
        if not nxt:
            _stop(tac, m, "%s beaten or gone" % job["tgt"])
            return
        tgt, job["tgt"], job["check"] = nxt[0], nxt[0]["id"], now - DD2_CHECK_S
        tac.log("DD2: next target %s of the group %s" % (tgt["id"], _names(grp)))
    if now - job["check"] >= DD2_CHECK_S:
        job["check"] = now
        why = _recheck(tac, grp, tgt, team + fight, his, own, job["gen"])
        if why:
            _stop(tac, m, why)
            return
    if team:
        _orders(tac, groups, job, team, tgt, now)


def _recheck(tac, grp, tgt, team, his, own, gen):
    """Reason to stop a running strike, or None."""
    if gen and len([e for e in his if e["id"] != tgt["id"] and _d(_p(e), _p(tgt)) <= DD2G_ESCORT_M]) > DD2G_ESCORT_N:
        return "his escort grew"
    need = _need(tac, grp, gen)
    r = value(tac, team, grp)
    if r < need - DD2_KEEP_D:
        return "ratio %.2f under %.1f" % (r, need - DD2_KEEP_D)
    if all(_speed(tac, u) < _speed(tac, tgt) for u in team):
        return "%s is faster" % tgt["id"]
    if all(spear_front(tac, u, tgt, his) is not None for u in team):
        return "a spear or pike front on the way"
    ids = {e["id"] for e in grp}
    others = [e for e in his if e["id"] not in ids]
    t_in = min(_eta(tac, u, _p(tgt)) for u in team)
    help_t = min((_eta(tac, o, _centre(grp)) for o in others), default=None)
    if help_t is not None and help_t < t_in + t_fight(r):
        o = min(others, key=lambda x: _eta(tac, x, _centre(grp)))
        return "his %s comes: help in %d s" % (o["id"], round(help_t))
    return None


def _orders(tac, groups, job, team, tgt, now):
    AC = _mod("twai_arbclaim")
    g = {"name": NAME % tgt["id"], "units": [], "task": "attack", "target": tgt["id"], "run": True}
    for u in team:
        AC.take(tac, groups, u["id"], g, SRC, "DD2 strike on %s" % tgt["id"], now)
        tac.notes[u["id"]] = "DD2: strikes %s%s" % (tgt["id"], " (his general)" if job["gen"] else "")
    if not g["units"]:
        groups[:] = [x for x in groups if x is not g]
