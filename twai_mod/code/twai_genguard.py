"""twai_genguard.py: GE3 (owner 21.11., game test 20261121_101943: the general A1.1 was caught twice by the faster
rider E1.5 and stood 85 s alone in melee with it), switch GE3_ON. Field only (twai_genescape.on); nothing while
tac.hopeless is set. One hook: Tactician.step right after general_groups, before "others" (apply).
Part A, sticky guard. Every unit of a "Guard general*" group (the box, GE1 and GE2 help) is remembered in tac.ge3 as
  {uid: {"eid", "since", "seen"}} (seen = the last tick a guard group held it). The box drops a guard that touches
  its own rider, GE1 and GE2 drop their foot unit on a fight switch or at "caught by". A remembered unit that is in no
  guard group is taken back as "Guard general GE3 <uid>" (attack the rider at a run) through twai_arbclaim.take
  (class emergency, until now + GE3_HOLD_S; a local move when ARB1 is off or missing) and added to used. Kept while
  the rider lives and does not rout, the unit is in melee with it (Tactician.contacts) or within GE3_KEEP_M of the
  general, touches no other enemy and is under H1 level GE3_LEVEL. Not in melee: at most GE3_HOLD_S after "seen".
  In melee: at most GE3_MAX_S after "since". Re-takes not in melee plus box guards on one rider: at most
  GENERAL_BOX_N; a guard in melee with its rider is always kept and does not count (the box refills). The unit
  that caught the chaser when a GE1 or GE2 job ends, and the old foot unit on a fight switch (within GE1_HELP_M of the
  chaser), are remembered the same way.
Part B, keep-away. Only while no GE1 or GE2 job runs and only on the general's slot groups ("General", "General
  evades"). A danger is a rider that catches him (twai_genescape.catches) within GE3_SEE_M that is free, or is the
  chaser of the last escape (tac.gen_esc_last) within GE3_COOL_S. A point is unsafe when it lies within GE3_SLOT_M of a
  danger, the straight way to it comes within GE3_PASS_M of it (and nearer than he stands now), GE2's time test
  (twai_genfight.times) says he is caught on the way, or the danger is nearer to it than any own foot unit. An unsafe
  slot becomes the first safe GE1 point behind own foot (twai_genescape._foot and _point, same tests), else a halt.
  The choice is kept GE3_ALT_S unless it turns unsafe ("General GE3 keeps off", "General GE3 holds").
  Time loss (owner 21.11.): before he rides at speed he turns (GE3_TURN_S for 180 deg, scaled by the angle between
  his bearing and the way) and starts (GE3_START_S, 0 while he moves). The danger test and the "caught on the way"
  test (_times, GE2's times with the loss) count it: a faster rider is a danger; an equally fast one unless his loss
  on the way straight away from it is under GE3_LOSS_S; a slower one when it reaches him during the loss.
  Rescue (owner 21.11., GE3_RESCUE_ON) instead of the halt: the nearest free own spears or pikes (not in melee, not
  routing, not withdrawn) whose GE1 point he reaches before every danger ("General GE3 to spears <uid>", kept
  GE3_ALT_S unless it fails); else the nearest free own cavalry (not in melee, no F5 pull out, not in an exit or guard
  group, ARB1 allows): both ride to the middle between them, shifted along their line off any melee within
  GE3_CALM_M (none calm: the rider's own spot) ("General GE3 meets <uid>", "Guard general GE3 rescue <uid>", the
  rider taken through twai_arbclaim as emergency). Once the chaser is within GE3_JOIN_M of either, both attack it.
  Over when the chaser routs, is gone or is beyond GE3_SEE_M, after GE3_RESCUE_S, or when the rider fails. Else the
  halt.
Never raises ("GE3 error: ..."). No import of twai_tactics."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys

import twai_genescape as GE
import twai_cmdcav as CMD4   # CMD4: no keep-away from a rider the cavalry group with the general answers
import twai_guardhold as GH6   # GE6: a guard in melee near the general is not released
import twai_advhint as ADH   # ADV45 review fix: no sticky guard of a rider without javelins on spears
import twai_arb5b as B5B     # ARB5b: the job group of a GE3 claim for the resolver (B5B.ARB5B_ON)
import twai_genhome as GHM   # GE4 fix 14.12.: 2+ generals in the field, guards per general (GHM.GE4_MULTI_ON)

GE3_ON = True            # GE3 (owner 21.11.): sticky guards on the rider at the general, keep-away from faster riders
GE3_HOLD_S = 10          # A: a guard not in melee stays this long after its last guard group
GE3_KEEP_M = 60.0        # A: ... while it is within this of the general (in melee: any distance)
GE3_MAX_S = 60           # A: a guard in melee stays this long at most after it became a guard
GE3_LEVEL = 4            # A: released at this H1 level (PT1_BREAK_LEVEL: about to break)
GE3_COOL_S = 30          # B: the chaser of the last escape counts this long even when it is in melee
GE3_SEE_M = 200.0        # B: dangers within this of the general
GE3_SLOT_M = 80.0        # B: a point this close to a danger is unsafe
GE3_PASS_M = 60.0        # B: a way passing this close to a danger is unsafe
GE3_ALT_S = 10           # B: the chosen point (or the halt) is kept this long unless it turns unsafe
GE3_TURN_S = 1.5         # B: his time loss for a 180 deg turn before he rides off (scaled by the angle)
GE3_START_S = 1.0        # B: his time loss to start from standing (0 while he moves)
GE3_LOSS_S = 0.5         # B: an equally fast rider is no danger while his loss on the way away from it is under this
GE3_RESCUE_ON = True     # B (owner 21.11.): instead of the halt to free spears, else meet own cavalry and fight together
GE3_CALM_M = 80.0        # B rescue: the meeting point keeps this far from any melee
GE3_JOIN_M = 60.0        # B rescue: the general and the rider attack the chaser once it is this close to one of them
GE3_RESCUE_S = 60        # B rescue: a cavalry rescue ends after this long at the latest
GE3_FAR_M = 150.0        # PU2b (owner 24.11., switch twai_pursuit2.PU2B_ON): a guard rider gives way to a big router
                         # when the rider it guards against is farther than this from the general (or CMD4 answers it)
GUARD = "Guard general"
RESCUE = "Guard general GE3 rescue %s"
NAME = "Guard general GE3 %s"
SLOT_NAMES = ("General", "General evades")     # the general's slot moves in Tactician.general_groups
EXIT = ("Withdraw", "Retreat", "Last stand", "Hopeless cav", "General endgame", "Claude:")   # never taken from these


from twai_unitq import dist_pt as _d


from twai_unitq import xz_pos as _xz


from twai_unitq import seg_dist as _seg   # P2b T11 M1
from twai_unitq import err_msg as _err_msg   # P2b B err


def _NR():
    return sys.modules.get("twai_noretreat") or __import__("twai_noretreat")


def _GX():
    return sys.modules.get("twai_genfight") or __import__("twai_genfight")


def _acl():
    try:
        return sys.modules.get("twai_arbclaim") or __import__("twai_arbclaim")
    except Exception:  # noqa
        return None


def on(tac):
    return bool(GE3_ON) and GE.on(tac) and not getattr(tac, "hopeless", False)


def _meta(tac, now):
    m = tac.__dict__.get("_ge3")
    if m is None or (m["tick"] is not None and now < m["tick"]):   # a new battle: fresh memory
        m = tac.__dict__["_ge3"] = {"tick": None, "said": {}, "job": None, "alt": None, "err": set()}
        tac.__dict__["ge3"] = {}
    tac.__dict__.setdefault("ge3", {})
    m["tick"] = now
    return m


def _err(tac, ex):
    m = tac.__dict__.get("_ge3")
    _err_msg(tac, m["err"] if isinstance(m, dict) and isinstance(m.get("err"), set) else set(), "GE3 error: %s", ex)


from twai_unitq import say_changed as _say
from twai_unitq import detach as _detach   # P2b B detach


def apply(tac, st, groups, foes, used):
    """Hook in Tactician.step after general_groups: Part A (sticky guards) and Part B (keep-away). Changes groups and
    used in place. Never raises."""
    if not GE3_ON:
        return
    try:
        if not on(tac):
            return
        now = st["tick"]
        m = _meta(tac, now)
        g = next((u for u in tac.own(st) if tac.is_general(u)), None)
        gens = GHM.guard_gens(tac, st) if GHM.GE4_MULTI_ON else []
        if len(gens) >= 2:   # GE4 fix 14.12.: every assigned general has his own guards (nearest own units)
            _extra_box(tac, st, groups, foes, used, m, g, gens, now)
            for k, gg in enumerate(gens):
                _guards(tac, st, groups, foes, used, m, gg, now, gens, k == 0)
        else:
            _guards(tac, st, groups, foes, used, m, g, now)
        if g is not None:
            _keepaway(tac, st, groups, foes, used, m, g, now)
    except Exception as ex:  # a running battle must not stop because of one rule
        _err(tac, ex)


# ---------------------------------------------------------------- Part A: sticky guard
def _extra_box(tac, st, groups, foes, used, m, first, gens, now):
    """GE4 fix 14.12.: the tactician's guard box (Z13z7) serves the first general only. Every other assigned general with
    an enemy within GENERAL_BOX_THREAT_M gets up to GENERAL_BOX_N guards (free own units within GENERAL_BOX_M, units of
    his own home group first, spears and heavy foot before the rest); the guards then live on in GE3's memory."""
    T = GE._T(tac)
    cap, thr, rad = int(T.GENERAL_BOX_N), float(T.GENERAL_BOX_THREAT_M), float(T.GENERAL_BOX_M)
    ACL, mem = _acl(), tac.ge3
    for g in gens:
        if first is not None and g["id"] == first["id"]:
            continue
        threats = [e for e in foes if _d(_xz(e), _xz(g)) < thr]
        have = sum(1 for uid in mem if GHM.guard_owner(tac, st, uid, gens) == g["id"])
        if not threats or have >= cap:
            continue
        ids = set((GHM.home(tac, st, g) or {}).get("ids") or ())
        free = [a for a in tac.own(st) if _free(tac, st, groups, foes, g, a) and a["id"] not in mem
                and not _hname(groups, a["id"]).startswith(GUARD) and _d(_xz(a), _xz(g)) < rad
                and GHM.guard_owner(tac, st, a["id"], gens) == g["id"]]
        free.sort(key=lambda a: (0 if a["id"] in ids else 1, _d(_xz(a), _xz(g)), a["id"]))
        for a in free:
            if have >= cap:
                break
            ok = ADH.box_free(tac, a, threats)
            if not ok:
                continue
            e = min(ok, key=lambda f: _d(_xz(f), _xz(g)))
            if ACL is not None and not ACL.may_take(tac, a["id"], "GE3", now, log=True, job=("attack", e["id"])):
                continue
            grp = {"name": "%s %s" % (GUARD, a["id"]), "units": [a["id"]], "task": "attack", "target": e["id"],
                   "run": True, "on_target_lost": "nearest"}
            _move(tac, ACL, groups, a["id"], grp, now, "guard box of general %s on %s" % (g["id"], e["id"]))
            used.add(a["id"])
            mem[a["id"]] = {"eid": e["id"], "since": now, "seen": now}
            tac.notes[a["id"]] = "guards the general %s: attacks %s" % (g["id"], e["id"])
            tac.log("GE3: %s guards general %s against %s (%.0f m from him, GE4 fix)" % (
                a["id"], g["id"], e["id"], _d(_xz(a), _xz(g))))
            have += 1


def _box(name):
    """The tactician's own box group "Guard general <uid>" (not GE1, GE2 or GE3)."""
    return name.startswith(GUARD + " ") and not name[len(GUARD) + 1:].startswith(("GE1", "GE2", "GE3"))


def _adopt(tac, st, mem, m, now):
    """The unit that caught the chaser when a GE1 / GE2 job ended, and the old foot unit when the job switched to a
    fight (within GE1_HELP_M of the chaser), are remembered as guards on the chaser."""
    j = GE.job(tac, now)
    cur = (j["gen"], j["chaser"], j.get("foot")) if j is not None else None
    prev, m["job"] = m.get("job"), cur
    if not prev:
        return
    gen, eid, foot = prev
    by = st["by_id"]
    c = by.get(eid)
    if not GE._alive(c):
        return
    new = []
    if cur is None or cur[1] != eid:      # the job ended: the unit holding the chaser stays on it
        h = next((a for a in tac.own(st) if a["id"] != gen and not TRIP.rt(a, "T01-218", "twai_genguard._adopt") and _NR().touching(a, [c])), None)
        if h is not None:
            new.append(h["id"])
    elif foot and cur[2] is None:         # a fight switch: the old foot unit stays on the chaser
        a = by.get(foot)
        if GE._alive(a) and math.hypot(a["x"] - c["x"], a["z"] - c["z"]) <= GE.GE1_HELP_M:
            new.append(foot)
    for uid in new:
        r = mem.get(uid)
        if uid != gen and not (r and r["eid"] == eid):
            mem[uid] = {"eid": eid, "since": now, "seen": now}


def _why_not(tac, st, foes, g, uid, r, now):
    """(reason to release or None, in melee with the rider)."""
    by = st["by_id"]
    u, c = by.get(uid), by.get(r["eid"])
    if not GE._alive(u) or u.get("side") != "A":
        return "%s routs or is gone" % uid, False
    if uid in (getattr(tac, "withdrawn", None) or ()) or uid in (getattr(tac, "retreating", None) or {}):
        return "%s pulls back" % uid, False
    if ADH.set_hold(tac, u, by.get(r["eid"])):   # GE3 FX1 fix 09.12.: settlement, no rider or elephant held on spears
        return "a spear or pike unit in a settlement (FX1)", False
    if GH6.GE6_ON and GH6.hold(tac, st, foes, g, u, r, now):   # GE6: a guard in melee at the general holds
        return None, True
    if not GE._alive(c):
        return ("routs" if c is not None and c.get("routing") else "gone"), False
    other = [e for e in _NR().touching(u, foes) if e["id"] != c["id"]]
    if other:
        return "fights %s" % other[0]["id"], False
    lv = GE._level(tac, uid)
    if lv >= GE3_LEVEL:
        return "H1 level %d" % lv, False
    melee = bool(tac.contacts(u, [c]))
    if not melee and ADH.ge3_spear(tac, u, c):   # ADV45 review fix (iv3 scene 4, I4): no melee hold on spears
        return "a spear or pike unit (ADV45)", False
    dg = _d(_xz(u), _xz(g))
    if not melee and dg > GE3_KEEP_M:
        return "%.0f m from the general" % dg, False
    if melee and now - r["since"] > GE3_MAX_S:
        return "%d s" % GE3_MAX_S, True
    if not melee and now - r["seen"] > GE3_HOLD_S:
        return "%d s" % GE3_HOLD_S, False
    return None, melee


def _PU():
    """twai_pursuit2 when PU2 and PU2b are on (PU2B_ON is read there), else None."""
    try:
        P = sys.modules.get("twai_pursuit2") or __import__("twai_pursuit2")
    except Exception:  # noqa
        return None
    return P if P.PU2_ON and getattr(P, "PU2B_ON", False) else None


def _give_way(tac, st, groups, foes, used, m, mem, g, now, ACL, P, mine=None):
    """PU2b: in phase pursuit or goal pursue a guard rider (tactician box or GE3 memory) gives way to a PU2 chase on a
    router with P.PU2B_MEN men or more (P.chase_for) when CMD4 answers the rider it guards against or that rider is
    more than GE3_FAR_M from the general. The unit leaves its box group and `used`, so PU2 can take it this tick."""
    by = st["by_id"]
    pairs = [(uid, x.get("target")) for x in groups if _box(str(x.get("name") or ""))
             for uid in x.get("units") or () if uid != g["id"]]
    pairs += [(uid, r["eid"]) for uid, r in mem.items() if uid != (m.get("resc") or {}).get("uid")]
    if mine is not None:   # GE4 fix 14.12.: only the guards of this general
        pairs = [(uid, eid) for uid, eid in pairs if mine(uid)]
    for uid, eid in pairs:
        c = by.get(eid or "")
        if c is None or uid not in by or not (CMD4.answers(tac, eid, now) or _d(_xz(c), _xz(g)) > GE3_FAR_M):
            continue
        e = P.chase_for(tac, st, uid, foes)
        if e is None:
            continue
        for i in range(len(groups) - 1, -1, -1):
            x = groups[i]
            if _box(str(x.get("name") or "")) and uid in (x.get("units") or ()):
                nx = dict(x, units=[v for v in x["units"] if v != uid])
                if x.get("positions"):
                    nx["positions"] = [p for p in x["positions"] if p.get("unit") != uid]
                if nx["units"]:
                    groups[i] = nx
                else:
                    del groups[i]
        used.discard(uid)
        if mem.pop(uid, None) is not None:
            m["said"].pop(("keep", uid), None)
            cl = ACL.claim_of(tac, uid) if ACL is not None else None
            if cl is not None and cl.get("src") == "GE3":
                ACL.release(tac, uid)
        _say(tac, m, ("way", uid), "GE3: %s guard on %s gives way to PU2 (%s, %d men left)" % (
            uid, eid, e["id"], e.get("men") or 0))


def _drop(tac, m, mem, uid, why, ACL):
    r = mem.pop(uid, None)
    if r is None:
        return
    m["said"].pop(("keep", uid), None)
    tac.log("GE3: %s guard on %s over (%s)" % (uid, r["eid"], why))
    if ACL is not None:
        c = ACL.claim_of(tac, uid)
        if c is not None and c.get("src") == "GE3":
            ACL.release(tac, uid)


def _move(tac, ACL, groups, uid, grp, now, why):
    """The unit out of every other group and into grp: twai_arbclaim.take, or a local move when ARB1 is off."""
    B5B.note(tac, uid, "GE3", grp, now)   # ARB5b: GE3's job group of this tick for the resolver
    if ACL is not None and getattr(ACL, "ARB1_ON", False):
        if ACL.take(tac, groups, uid, grp, "GE3", why, now, until=now + GE3_HOLD_S) is not None:
            return True
    _detach(groups, uid, grp)
    if not any(x is grp for x in groups):
        groups.append(grp)
    return True


def _guards(tac, st, groups, foes, used, m, g, now, gens=None, first=True):
    mem = tac.ge3
    mine = None   # GE4 fix 14.12.: with several generals a guard belongs to the nearest one (unknown unit: the first)
    if gens is not None and g is not None:
        mine = lambda uid: GHM.guard_owner(tac, st, uid, gens) in (g["id"], None if first else g["id"])  # noqa: E731
    inguard, box_on = set(), {}
    for x in groups:
        nm = str(x.get("name") or "")
        if not nm.startswith(GUARD):
            continue
        eid = x.get("target")
        for uid in x.get("units") or []:
            inguard.add(uid)
            if eid is None or (g is not None and uid == g["id"]):
                continue
            r = mem.get(uid)
            mem[uid] = {"eid": eid, "since": r["since"] if r and r["eid"] == eid else now, "seen": now}
            if _box(nm):
                box_on[eid] = box_on.get(eid, 0) + 1
    if first:
        _adopt(tac, st, mem, m, now)
    ACL = _acl()
    if g is None:
        for uid in list(mem):
            _drop(tac, m, mem, uid, "the general is gone", ACL)
        return
    P = _PU()
    if P is not None:
        _give_way(tac, st, groups, foes, used, m, mem, g, now, ACL, P, mine)
    cands = []
    rid = (m.get("resc") or {}).get("uid")
    for uid, r in list(mem.items()):
        if uid in inguard or uid == rid:          # the rider of a running rescue: Part B holds it
            continue
        if mine is not None and not mine(uid):    # GE4 fix 14.12.: another general's guard
            continue
        why, melee = _why_not(tac, st, foes, g, uid, r, now)
        if why:
            _drop(tac, m, mem, uid, why, ACL)
        else:
            cands.append((0 if melee else 1, r["since"], uid, melee))
    cap = GE._T(tac).GENERAL_BOX_N
    on_rider = dict(box_on)
    for _, _, uid, melee in sorted(cands):
        r = mem[uid]
        eid = r["eid"]
        if not melee and on_rider.get(eid, 0) >= cap:   # a guard in melee with its rider is always kept
            _say(tac, m, ("cap", uid), "GE3: %s not kept on %s (%d guards on it already)" % (uid, eid, cap))
            continue
        m["said"].pop(("cap", uid), None)
        holder = next((x for x in groups if uid in (x.get("units") or [])), None)
        hn = str((holder or {}).get("name") or "")
        if hn.startswith(EXIT):
            _drop(tac, m, mem, uid, "taken by %s" % hn, ACL)
            continue
        if ACL is not None and not ACL.may_take(tac, uid, "GE3", now, log=True, job=("attack", eid)):   # ARB3: job
            continue
        how = "in melee with it" if melee else "%.0f m from the general" % _d(_xz(st["by_id"][uid]), _xz(g))
        grp = {"name": NAME % uid, "units": [uid], "task": "attack", "target": eid, "run": True,
               "on_target_lost": "halt"}
        _move(tac, ACL, groups, uid, grp, now, "guard on %s, the rider at the general" % eid)
        used.add(uid)
        if not melee:                                 # the cap counts box guards and re-takes not in melee
            on_rider[eid] = on_rider.get(eid, 0) + 1
        tac.notes[uid] = "GE3: stays on %s, the rider at the general" % eid
        if m["said"].get(("keep", uid)) != eid:
            m["said"][("keep", uid)] = eid
            tac.log("GE3: %s stays on %s (guard, %s)" % (uid, eid, how))


# ---------------------------------------------------------------- Part B: keep-away
def _loss(g, p):
    """(turn s, start s): his time loss before he rides at speed to p (owner 21.11.)."""
    q = _xz(g)
    b = g.get("bearing")
    dx, dz = p[0] - q[0], p[1] - q[1]
    ang = 0.0
    if b is not None and (abs(dx) > 1e-6 or abs(dz) > 1e-6):
        ang = abs((math.degrees(math.atan2(dx, dz)) - float(b) + 180.0) % 360.0 - 180.0)
    return GE3_TURN_S * ang / 180.0, (0.0 if g.get("moving") else GE3_START_S)


def _speeds(tac, g, e):
    NR = _NR()
    return NR.speed(tac, g) or 0.0, NR.speed(tac, e) or 0.0


def _away(g, e):
    """A point 100 m straight away from e."""
    vx, vz = g["x"] - e["x"], g["z"] - e["z"]
    n = math.hypot(vx, vz) or 1.0
    return g["x"] + vx / n * 100.0, g["z"] + vz / n * 100.0


def _danger(tac, g, e):
    """Rider e catches him with his time loss: faster (twai_genescape.catches); as fast while his loss on the way
    straight away from it is GE3_LOSS_S or more; slower when it closes the gap to contact during the loss."""
    if GE.catches(tac, g, e):
        vg, ve = _speeds(tac, g, e)
        return not vg or ve > vg + 1e-6 or sum(_loss(g, _away(g, e))) >= GE3_LOSS_S
    if not GE._cav(tac, e):
        return False
    ve = _speeds(tac, g, e)[1]
    return bool(ve) and ve * sum(_loss(g, _away(g, e))) >= _d(_xz(e), _xz(g)) - GE._T(tac).CONTACT


def _times(tac, g, c, p):
    """twai_genfight.times with his time loss: (his time to p, the time c catches him on the way or else reaches p,
    caught on the way, turn s)."""
    turn, start = _loss(g, p)
    vg, vc = _speeds(tac, g, c)
    if not vg:
        return GE.INF, 0.0, True, turn
    cont = GE._T(tac).CONTACT
    q0 = _xz(g)
    L = _d(q0, p)
    n = max(1, int(L / _GX().GE2_STEP_M))
    for k in range(1, n + 1):
        q = (q0[0] + (p[0] - q0[0]) * k / n, q0[1] + (p[1] - q0[1]) * k / n)
        tg = L * k / n / vg + turn + start
        tc = max(0.0, _d(q, _xz(c)) - cont) / vc if vc else GE.INF
        if tc <= tg:
            return L / vg + turn + start, tg, True, turn
    tc = max(0.0, _d(p, _xz(c)) - cont) / vc if vc else GE.INF
    return L / vg + turn + start, tc, False, turn


def cuts_off(tac, g, e, p, q, full_turn=True):
    """GN2: rider e (as fast as he or faster) reaches a point of the way p to q before he does, with his time loss
    (a full turn and the start when he stands at p in melee, else _loss from where he is). Never raises."""
    try:
        vg, ve = _speeds(tac, g, e)
        if not ve or (vg and ve < vg - 1e-6):
            return False
        turn, start = (GE3_TURN_S, GE3_START_S) if full_turn else _loss(g, q)
        cont, L = GE._T(tac).CONTACT, _d(p, q)
        n = max(1, int(L / _GX().GE2_STEP_M))
        for k in range(1, n + 1):
            s = (p[0] + (q[0] - p[0]) * k / n, p[1] + (q[1] - p[1]) * k / n)
            if max(0.0, _d(s, _xz(e)) - cont) / ve <= (L * k / n / vg if vg else GE.INF) + turn + start:
                return True
        return False
    except Exception:  # noqa
        return False


def _dangers(tac, st, g, foes, now):
    """[(rider, seconds since the escape from it or None)]: riders that catch him (_danger) within GE3_SEE_M, free
    or the last escape's chaser within GE3_COOL_S."""
    own = [a for a in tac.own(st) if a["id"] != g["id"]]
    k = getattr(tac, "gen_esc_last", None)
    out = []
    for e in foes:
        if not GE._alive(e) or _d(_xz(e), _xz(g)) > GE3_SEE_M or not _danger(tac, g, e):
            continue
        if CMD4.covers_general(tac, e["id"], now):   # CMD4: he rides in the cavalry group that answers this rider
            continue
        ago = now - k[1] if k and k[0] == e["id"] and now - k[1] <= GE3_COOL_S else None
        if ago is None and tac.contacts(e, own):
            continue
        out.append((e, ago))
    return sorted(out, key=lambda t: _d(_xz(t[0]), _xz(g)))


def _foot_units(tac, st, g):
    return [a for a in tac.own(st) if a["id"] != g["id"] and GE._alive(a) and not GE._cav(tac, a)
            and not tac.is_general(a) and tac.db.role_of(a) not in ("artillery", "elephant", "chariot")]


def _unsafe(tac, g, p, dangers, foot):
    """(danger, why) for the first test that fails on point p, else (None, None)."""
    q = _xz(g)
    for e, _ in dangers:
        ep = _xz(e)
        d = _d(p, ep)
        if d < GE3_SLOT_M:
            return e, "%.0f m from it" % d
        s = _seg(ep, q, p)
        if s < GE3_PASS_M and s < _d(q, ep) - 1.0:
            return e, "way passes %.0f m from it" % s
        if _times(tac, g, e, p)[2]:
            return e, "caught on the way"
        if not foot or min(_d(p, _xz(a)) for a in foot) >= d:
            return e, "it is nearer to it than any own foot"
    return None, None


def _choose(tac, st, g, c, dangers, foot, keep):
    """(foot unit, point) of the first safe GE1 point behind own foot (the kept unit first), else (None, None)."""
    for a, _ in sorted(GE._foot(tac, st, g, c), key=lambda t: (t[0]["id"] != keep, t[1])):
        p = GE._point(tac, a, c, g)
        if _unsafe(tac, g, p, dangers, foot)[0] is None:
            return a, p
    return None, None


def _keepaway(tac, st, groups, foes, used, m, g, now):
    if GE.job(tac, now) is not None:
        return
    i = next((k for k, x in enumerate(groups) if g["id"] in (x.get("units") or [])), None)
    grp = groups[i] if i is not None else None
    if grp is None or grp.get("name") not in SLOT_NAMES or grp.get("task") != "move" or not grp.get("to"):
        return
    dangers = _dangers(tac, st, g, foes, now)
    if m.get("resc") is not None and _resc_run(tac, st, groups, foes, used, m, g, i, dangers, now):
        return                                     # a running rescue keeps the general (and its rider)
    alt = m.get("alt")
    keep = (alt or {}).get("foot")
    if alt is not None and (now - alt["t"] > GE3_ALT_S or (alt["to"] is None and not dangers)):
        alt = m["alt"] = None
    slot = (float(grp["to"][0]), float(grp["to"][1]))
    if not dangers and alt is None:
        _back(tac, m, g, slot)
        return
    foot = _foot_units(tac, st, g)
    if alt is not None and alt["to"] is not None and _unsafe(tac, g, alt["to"], dangers, foot)[0] is None:
        _emit(tac, groups, i, g, alt["to"])        # hysteresis: the chosen point stays while it is safe
        return
    e, why = _unsafe(tac, g, slot, dangers, foot)
    if e is None and alt is None:
        _back(tac, m, g, slot)
        return
    if e is None:                                  # the kept choice turned unsafe or is a halt: the nearest danger
        e, why = dangers[0][0], "kept away"
    ago = next((a for x, a in dangers if x["id"] == e["id"]), None)
    a, p = _choose(tac, st, g, e, dangers, foot, keep)
    if a is None and GE3_RESCUE_ON and _rescue(tac, st, groups, foes, used, m, g, i, e, dangers, now):
        m["alt"] = None                            # owner 21.11.: a rescue instead of the halt
        return
    if a is None and alt is not None and alt["to"] is None:
        _halt(tac, groups, i, g)                   # still no safe point: the halt stays
        return
    m["alt"] = {"to": p, "foot": a["id"] if a else None, "t": now, "eid": e["id"]}
    what = ("escape %d s ago" % ago) if ago is not None else "free, %.0f m" % _d(_xz(e), _xz(g))
    if a is None:
        _sayb(tac, m, (e["id"], None), "GE3: general %s holds: every way passes %s" % (g["id"], e["id"]))
        _halt(tac, groups, i, g)
        return
    _sayb(tac, m, (e["id"], a["id"]), "GE3: general %s keeps off %s (%s): slot (%.0f, %.0f) unsafe (%s), to (%.0f, "
          "%.0f) behind %s" % (g["id"], e["id"], what, slot[0], slot[1], why, p[0], p[1], a["id"]))
    _emit(tac, groups, i, g, p)


def _back(tac, m, g, slot):
    if m["said"].pop("b", None) is not None:
        tac.log("GE3: general %s back to his slot (%.0f, %.0f)" % (g["id"], slot[0], slot[1]))


def _sayb(tac, m, tok, text):
    if m["said"].get("b") != tok:          # once per (danger, foot unit or halt)
        m["said"]["b"] = tok
        tac.log(text)


def _emit(tac, groups, i, g, p):
    groups[i] = {"name": "General GE3 keeps off", "units": [g["id"]], "task": "move", "to": [p[0], p[1]],
                 "shape": "free", "positions": [{"unit": g["id"], "x": p[0], "z": p[1]}], "run": True}
    tac.notes[g["id"]] = "GE3: keeps off a faster rider, behind own foot"


def _halt(tac, groups, i, g):
    groups[i] = {"name": "General GE3 holds", "units": [g["id"]], "task": "halt"}
    tac.notes[g["id"]] = "GE3: holds, every way passes a faster rider"


# ---------------------------------------------------------------- Part B: rescue instead of the halt (owner 21.11.)
def _hname(groups, uid):
    return str((next((x for x in groups if uid in (x.get("units") or [])), None) or {}).get("name") or "")


def _off(tac):
    return set(getattr(tac, "withdrawn", None) or ()) | set(getattr(tac, "retreating", None) or {})


def _free(tac, st, groups, foes, g, a):
    """Own unit a is free for the rescue: alive, not the general, not in melee, not pulled back, in no exit group."""
    return (a["id"] != g["id"] and GE._alive(a) and a.get("side") == "A" and a.get("kind") != "ship"
            and not tac.is_general(a) and a["id"] not in _off(tac) and not tac.contacts(a, foes)
            and not _hname(groups, a["id"]).startswith(EXIT))


def _caught(tac, g, c, p, dangers):
    """He is caught on the way to p by c or by any other danger (with his time loss)."""
    return any(_times(tac, g, x, p)[2] for x in [c] + [y for y, _ in dangers if y["id"] != c["id"]])


def _spear_pick(tac, st, groups, foes, g, e, dangers, margin=0.0, max_d=None):
    """(unit, point, times against e) of the nearest free own spears or pikes whose GE1 point (behind it, away from
    e) he reaches before every danger, else (None, None, None)."""
    T = GE._T(tac)
    sp = [a for a in tac.own(st) if _free(tac, st, groups, foes, g, a) and not GE._cav(tac, a)
          and T.is_spear(tac.db.get(a["type"]) or {}, tac.db.role_of(a))
          and (max_d is None or _d(_xz(a), _xz(g)) <= max_d)]   # GE5: GE2's rescue stays within GENERAL_ALONE_M
    R5 = __import__("twai_genrescue2")   # GE5 (owner 21.11.): spears and hoplites first, pikes only within 15 m
    for a in (R5.order(tac, g, sp) if (R5.GE5_ON or R5.SP3_ON) else sorted(sp, key=lambda u: _d(_xz(u), _xz(g)))):
        p = GE._point(tac, a, e, g)
        if not _caught(tac, g, e, p, dangers):
            tt = _times(tac, g, e, p)
            if tt[0] + margin <= tt[1]:               # GE5: GE2's rescue needs GE1_SAFE_S; GE3's own margin is 0
                return a, p, tt
    return None, None, None


def _cav_pick(tac, st, groups, foes, g, now):
    """The nearest free own cavalry: no F5 pull out, in no guard group, ARB1 lets GE3 take it; else None."""
    ACL = _acl()
    f5 = (tac.__dict__.get("_f5") or {}).get("out") or {}
    out = []
    for a in tac.own(st):
        if not _free(tac, st, groups, foes, g, a) or not GE._cav(tac, a) or a["id"] in f5:
            continue
        if tac.db.role_of(a) in ("chariot", "elephant", "general") or _hname(groups, a["id"]).startswith(GUARD):
            continue
        if ACL is not None and not ACL.may_take(tac, a["id"], "GE3", now):
            continue
        out.append(a)
    return min(out, key=lambda u: _d(_xz(u), _xz(g))) if out else None


def _melees(tac, st, foes):
    """Spots of units in melee (own units touching an enemy, and those enemies)."""
    pts = []
    for a in tac.own(st):
        hit = _NR().touching(a, foes)
        if hit:
            pts.append(_xz(a))
            pts.extend(_xz(x) for x in hit)
    return pts


def _meet(tac, st, foes, g, a):
    """(meeting point, how): the middle between the general and rider a; with a melee within GE3_CALM_M the nearest
    calm point on their line; none calm: the rider's own spot."""
    pts = _melees(tac, st, foes)
    q, c = _xz(g), _xz(a)
    mid = ((q[0] + c[0]) / 2.0, (q[1] + c[1]) / 2.0)

    def calm(p):
        return all(_d(p, x) >= GE3_CALM_M for x in pts)

    if calm(mid):
        return mid, "no fight within %.0f m" % GE3_CALM_M
    n = max(1, int(_d(q, c) / 5.0))
    best = None
    for k in range(n + 1):
        p = (q[0] + (c[0] - q[0]) * k / n, q[1] + (c[1] - q[1]) * k / n)
        if calm(p) and (best is None or _d(p, mid) < _d(best, mid)):
            best = p
    if best is not None:
        return best, "shifted, no fight within %.0f m" % GE3_CALM_M
    return c, "at %s, fights all along the way" % a["id"]


def _go(tac, groups, i, g, p, nm, note):
    groups[i] = {"name": nm, "units": [g["id"]], "task": "move", "to": [p[0], p[1]], "shape": "free",
                 "positions": [{"unit": g["id"], "x": p[0], "z": p[1]}], "run": True}
    tac.notes[g["id"]] = note


def _rescue(tac, st, groups, foes, used, m, g, i, e, dangers, now):
    """No safe GE1 point: a rescue (free spears, else own cavalry). True when one runs."""
    a, p, tt = _spear_pick(tac, st, groups, foes, g, e, dangers)
    if a is not None:
        m["resc"] = {"kind": "sp", "uid": a["id"], "eid": e["id"], "t0": now, "join": False}
        _sayb(tac, m, ("sp", a["id"], e["id"]), "GE3: general %s rescue: to free spears %s (%.0f, %.0f), %s needs "
              "%.0f s, he %.0f s with turn %.1f s" % (g["id"], a["id"], p[0], p[1], e["id"], tt[1], tt[0], tt[3]))
        return _resc_run(tac, st, groups, foes, used, m, g, i, dangers, now)
    a = _cav_pick(tac, st, groups, foes, g, now)
    if a is not None:
        m["resc"] = {"kind": "cav", "uid": a["id"], "eid": e["id"], "t0": now, "join": False}
        p, how = _meet(tac, st, foes, g, a)
        _sayb(tac, m, ("cav", a["id"], e["id"]), "GE3: general %s rescue: meets %s at (%.0f, %.0f) (%s), both "
              "against %s" % (g["id"], a["id"], p[0], p[1], how, e["id"]))
        return _resc_run(tac, st, groups, foes, used, m, g, i, dangers, now)
    return False


def _resc_end(tac, m, groups, r, why):
    """Ends the rescue; why None: silent (the spears' hold time ran out, Part B chooses again this tick)."""
    m["resc"] = None
    if why is not None:
        tac.log("GE3: rescue over (%s)" % why)
        m["said"].pop("b", None)
    ACL = _acl()
    uid = r["uid"]
    if r["kind"] == "cav" and ACL is not None and not _hname(groups, uid).startswith(GUARD):
        c = ACL.claim_of(tac, uid)
        if c is not None and c.get("src") == "GE3":
            ACL.release(tac, uid)


def _resc_fail(tac, st, groups, foes, g, a, c, r, dangers):
    """Why the rescue unit fails now, or None."""
    uid = r["uid"]
    if not GE._alive(a) or a.get("side") != "A":
        return "%s routs or is gone" % uid
    if uid in _off(tac):
        return "%s pulls back" % uid
    hn = _hname(groups, uid)
    if hn.startswith(EXIT):
        return "%s taken by %s" % (uid, hn)
    if r["kind"] == "sp":
        if tac.contacts(a, foes):
            return "%s in melee" % uid
        if _caught(tac, g, c, GE._point(tac, a, c, g), dangers):
            return "caught on the way to %s" % uid
        return None
    other = [x for x in _NR().touching(a, foes) if x["id"] != c["id"]]
    if other:
        return "%s fights %s" % (uid, other[0]["id"])
    ACL = _acl()
    if ACL is not None and not ACL.may_take(tac, uid, "GE3", st["tick"], log=True):
        return "%s taken by another order" % uid
    return None


def _resc_run(tac, st, groups, foes, used, m, g, i, dangers, now):
    """The running rescue this tick. True while it holds the general; False when it ended (the rest of Part B
    decides this tick)."""
    r = m["resc"]
    by = st["by_id"]
    c, a = by.get(r["eid"]), by.get(r["uid"])
    cav = r["kind"] == "cav"
    if c is not None and c.get("routing"):
        why = "%s routs" % r["eid"]
    elif not GE._alive(c):
        why = "%s gone" % r["eid"]
    elif _d(_xz(c), _xz(g)) > GE3_SEE_M:
        why = "%s %.0f m away" % (r["eid"], _d(_xz(c), _xz(g)))
    elif cav and now - r["t0"] > GE3_RESCUE_S:
        why = "%d s" % GE3_RESCUE_S
    else:
        why = _resc_fail(tac, st, groups, foes, g, a, c, r, dangers)
    if why:
        _resc_end(tac, m, groups, r, why)
        return False
    if not cav:
        if now - r["t0"] > GE3_ALT_S or not dangers:   # hold time over or no danger: Part B decides again
            _resc_end(tac, m, groups, r, None)
            return False
        _go(tac, groups, i, g, GE._point(tac, a, c, g), "General GE3 to spears %s" % a["id"],
            "GE3: rides to free spears %s, away from %s" % (a["id"], c["id"]))
        return True
    if not r["join"] and min(_d(_xz(c), _xz(g)), _d(_xz(c), _xz(a))) <= GE3_JOIN_M:
        r["join"] = True
        tac.log("GE3: rescue %s attacks %s with the general" % (a["id"], c["id"]))
    if r["join"]:
        groups[i] = {"name": "General GE3 meets %s" % a["id"], "units": [g["id"]], "task": "attack",
                     "target": c["id"], "run": True, "on_target_lost": "halt"}
        tac.notes[g["id"]] = "GE3: attacks %s together with %s" % (c["id"], a["id"])
        grp = {"name": RESCUE % a["id"], "units": [a["id"]], "task": "attack", "target": c["id"], "run": True,
               "on_target_lost": "halt"}
    else:
        p, _ = _meet(tac, st, foes, g, a)
        _go(tac, groups, i, g, p, "General GE3 meets %s" % a["id"], "GE3: meets %s, both against %s"
            % (a["id"], c["id"]))
        grp = {"name": RESCUE % a["id"], "units": [a["id"]], "task": "move", "to": [p[0], p[1]], "shape": "free",
               "positions": [{"unit": a["id"], "x": p[0], "z": p[1]}], "run": True}
    _move(tac, _acl(), groups, a["id"], grp, now, "rescue of the general from %s" % c["id"])
    used.add(a["id"])
    tac.notes[a["id"]] = "GE3: rescues the general from %s" % c["id"]
    return True
