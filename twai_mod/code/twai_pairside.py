"""twai_pairside.py - PR2 (owner foot.14, 22.11.): after contact several own units may attack the same enemy.

Owner rule (field battles only): "one more unit on the same side as an own unit that wavers (relief); otherwise one from
each flank and one from the rear. Not all units: some must stay in the reserve." PR1 (twai_pairfront) pairs line 1 one
to one at the first contact; a unit left without a pair holds its fixed place level with the fight. PR2 sends such free
units to the sides of the enemies that already fight.

Who: own line 1 and line 2 foot units in a role group of the line ("Line 1", "Line 2", LC1's line groups, "others"),
without a PR1 pair, not in melee for a new job (NR1 touching; a kept job holds in melee), not retreating, withdrawn,
hands off or a reliever. Never the role reserve (RS1 keeps it), missile foot, cavalry, the general, elephants, pikes
and hoplites (the PKW1/PHX1 block fights frontally). Exit, directive, plan, guard and escort jobs are other groups,
so they are never touched.
Where, in this order, each slot with the nearest free unit first (distance to the slot), each unit one job:
  (a) relief: an enemy foot unit that fights an own unit at H1 level PR2_WAVER_LEVEL or more ("wavering") gets one
      more unit on the side of that own unit (front: straight in, else its flank or rear);
  (b) flanks and rear: an enemy foot unit in melee with an own unit gets at most one more own unit per side (left,
      right, rear). Sides are H2's (twai_front2._Ctx: front towards the own unit fighting it, 60 degrees): a side is
      taken by an own unit in melee on it, an attack group coming from it, an H2 side walk to it or a PR2 job; it must
      be open (no other enemy within H2_CLEAR_M of its side point). A flank only for a unit on that side of the enemy
      (paths never cross the front), the rear for any.
  LC1/LC2: a line 1 unit only when twai_linekeep.may_side says yes (within LC1_NEAR_M of the enemy); others within
  PR2_REACH_M. A job is kept while the unit stays free (or in melee from it), the enemy fights another own unit and
the side stays free of others; a relief while its unit stays at PR2_WAVER_KEEP or more.
How: "PR2 side <uid>" attack group, attack_from flank or rear (the executor's run-up, FR1 for pikes and phalanx
targets), class shape (twai_arbiter OWNERS), the claim written by twai_arbclaim.take after may_take. A unit H2 took
this tick is in an H2 group, so PR2 never overrides it. Log once per change: "PR2: A1.7 attacks E1.3 from its left
flank (A1.2 holds the front)", "PR2: A1.8 relieves A1.3 against E1.2 (A1.3 wavers), same side".
Hook: end of twai_pairfront.late while PR1 owns the pairing and is in contact (late pass, before PKW1 and CO1; CO1 never
touches shape groups). Field only (twai_linekeep.gate: no siege, deployment or hopeless battle), engage phase only.
Never raises. Switch PR2_ON.
"""
import twai_cmdhelp as CMDH   # CMD5a: a unit on another writer's loan is no PR2 pick
import twai_linekeep as LK
from twai_arbiter import tag_same as _tag_same   # ARB0 fix b: FX3 "by" tag, same owner as the name prefix
from twai_unitq import mem_tick as _mem_tick   # P2b B mem

PR2_ON = True             # owner 22.11.: new switches on
PR2_WAVER_LEVEL = 4       # H1 combat state "wavering" (twai_combatstate.LABELS); H2b's "losing" holder is level 3
PR2_WAVER_KEEP = 3        # a relief is kept while its unit stays at this level or more (H1's burst rule flickers 4-3)
PR2_REACH_M = 150.0       # a free unit takes a side of an enemy at most this far away (H2_REACH_M)
SIDES = ("left", "right", "rear")
FROM_OWNERS = ("line", "others")   # twai_arbiter owners (class role) a free unit may be taken from
NAME = "PR2 side"


def _F2():
    return LK._mod("twai_front2")


def _ACL():
    return LK._mod("twai_arbclaim")


def _PRF():
    return LK._mod("twai_pairfront")


def _mem(tac, now):
    return _mem_tick(tac, "_pr2", now, lambda: {"tick": None, "job": {}, "said": {}})


def jobs(tac):
    """PR2's jobs of the last tick {uid: (kind, enemy id, side)}."""
    m = tac.__dict__.get("_pr2") or {}
    return {u: (j["kind"], j["t"], j["side"]) for u, j in (m.get("job") or {}).items()}


def apply(tac, st, groups, foes, pr1):
    """PR2 on the final field groups (end of PR1's late pass). pr1: PR1's memory. Never raises."""
    if not PR2_ON:
        return
    try:
        m = _mem(tac, st.get("tick") or 0)
        if not (pr1 or {}).get("contact") or getattr(tac, "phase", None) != "engage" or not LK.gate(tac, st):
            _drop_all(tac, m)
            return
        _apply(tac, st, groups, foes, pr1, m)
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "PR2", e)


def _drop(tac, m, uid):
    m["job"].pop(uid, None)
    m["said"].pop(uid, None)
    try:
        if (_ACL().claim_of(tac, uid) or {}).get("src") == "PR2":
            _ACL().release(tac, uid)   # a dropped job does not block H2 or others for the hold time
    except Exception:  # noqa
        pass


def _drop_all(tac, m):
    for uid in list(m["job"]):
        _drop(tac, m, uid)


def _level(tac, uid):
    h1 = getattr(tac, "h1", None)
    try:
        return h1.level(uid) if h1 is not None else None
    except Exception:  # noqa
        return None


def _group(uid, e, side):
    g = {"name": "%s %s" % (NAME, uid), "units": [uid], "task": "attack", "target": e["id"], "run": True,
         "on_target_lost": "nearest"}
    _tag_same(g)
    if side in ("left", "right"):
        g["attack_from"] = "flank"
    elif side == "rear":
        g["attack_from"] = "rear"
    return g


class _Tick(object):
    """What PR2 knows this tick: H2's context (sides, occupancy), the fought enemies, the free units."""

    def __init__(self, tac, st, groups, foes, pr1):
        F2 = _F2()
        self.tac, self.st, self.groups, self.now = tac, st, groups, st.get("tick") or 0
        self.c = c = F2._Ctx(tac, st, groups, foes)
        self.by = st.get("by_id") or {}
        self.ff = {e["id"]: e for e in foes if not LK.mounted(tac, e)}   # enemy foot
        self.fought = {}   # enemy foot id -> own units touching it
        for u in c.own:
            for e in c.touch.get(u["id"]) or []:
                if e["id"] in self.ff:
                    self.fought.setdefault(e["id"], []).append(u)
        self.gof = LK.group_of(groups)
        self.pairs = dict((pr1 or {}).get("pairs") or {})
        PRF = _PRF()
        blk = PRF._block_ids(tac, st)
        self.free, self.held = {}, {}   # free: new jobs (not in melee); held: a kept job also in melee (NR1)
        for u in c.own:
            uid = u["id"]
            g = self.gof.get(uid)
            if (tac.roles or {}).get(uid) not in ("line1", "line2") or uid in self.pairs or uid in c.skip \
                    or uid in blk or g is None or tac.is_general(u) or not LK.foot(tac, u) \
                    or PRF._missile(tac, u) or PRF._phalanx(tac, u):
                continue
            own, cls = LK.owner(g)
            if cls == "role" and own in FROM_OWNERS or str(g.get("name") or "").startswith(NAME):
                self.held[uid] = u
                if not c.touch.get(uid):
                    self.free[uid] = u
        self._occupy(F2)

    def _occupy(self, F2):
        c = self.c
        for eid, us in self.fought.items():
            for u in us:
                c.add(eid, c.side(self.ff[eid], LK.p_(u)), u["id"])
        for g in self.groups:
            us = g.get("units") or []
            if g.get("task") != "attack" or len(us) != 1 or g.get("target") not in self.ff \
                    or str(g.get("name") or "").startswith(NAME):
                continue
            u = self.by.get(us[0])
            if u is None or c.touch.get(u["id"]) or g.get("keep_range_m") or c.role(u) in F2.NO_HELP:
                continue
            c.add(g["target"], c.come_side(g, u, self.ff[g["target"]]), u["id"])
        for uid, job in ((self.tac.__dict__.get("_h2") or {}).get("job") or {}).items():   # H2 side walks (move)
            g = self.gof.get(uid)
            if g is not None and g.get("name") == "H2 %s" % uid and g.get("task") == "move" \
                    and job.get("t") in self.ff and job.get("side"):
                c.add(job["t"], job["side"], uid)

    def others(self, eid, side, but=()):
        return [x for x in self.c.occ.get(eid, {}).get(side, []) if x not in but]

    def waverers(self, level=None):
        """(own unit, enemy, side) for each own unit at level (PR2_WAVER_LEVEL) or more fighting enemy foot (its nearest
        enemy)."""
        out = []
        ret = getattr(self.tac, "retreating", None) or {}
        for eid, us in self.fought.items():
            for w in us:
                if w["id"] in ret or (_level(self.tac, w["id"]) or 0) < (level or PR2_WAVER_LEVEL):
                    continue
                near = min((e for e in self.c.touch.get(w["id"]) or [] if e["id"] in self.ff),
                           key=lambda e: (LK.d_(LK.p_(w), LK.p_(e)), e["id"]))
                if near["id"] == eid:
                    out.append((w, self.ff[eid], self.c.side(self.ff[eid], LK.p_(w))))
        return sorted(out, key=lambda r: r[0]["id"])

    def reach(self, u, e, side):
        """Distance to the slot when u may take it (place, LC2, lateral side), else None."""
        if LK.d_(LK.p_(u), LK.p_(e)) > PR2_REACH_M or not LK.may_side(self.tac, self.st, u, e):
            return None
        if side in ("left", "right") and self.c.lateral(e, LK.p_(u)) != side:
            return None
        p = LK.p_(e) if side == "front" else self.c.point(e, side)   # the real rear point: a unit in front is farther
        return LK.d_(LK.p_(u), p)


def _apply(tac, st, groups, foes, pr1, m):
    k = _Tick(tac, st, groups, foes, pr1)
    wav = {w["id"]: (w, e, s) for w, e, s in k.waverers()}
    done = {}    # uid -> job of this tick
    keep = {w["id"]: (w, e, s) for w, e, s in k.waverers(PR2_WAVER_KEEP)}
    _keep(k, m, done, keep, "relief")   # (a) relief first: kept, then new (a side job unit may become a reliever)
    rel = []
    for wid, (w, e, s) in sorted(wav.items()):
        if not any(j["kind"] == "relief" and j["w"] == wid for j in done.values()):
            rel += [(d, uid, e["id"], s, wid) for uid, d in _dists(k, done, e, s)]
    _pick(k, m, done, rel, "relief")
    _keep(k, m, done, wav, "side")     # (b) flanks and rear: kept, then new
    side = []
    for eid in sorted(k.fought):
        for s in SIDES:
            if k.c.can(k.ff[eid], s):
                side += [(d, uid, eid, s, None) for uid, d in _dists(k, done, k.ff[eid], s)]
    _pick(k, m, done, side, "side")
    for uid in [x for x in m["job"] if x not in done]:
        _drop(tac, m, uid)
    for uid, job in sorted(done.items()):
        m["job"][uid] = job
        e = k.ff[job["t"]]
        g = LK._mod("twai_shieldwait").fix_id(tac, st, uid, _group(uid, e, job["side"]))   # UF2c: a waiting shield unit
        _ACL().take(tac, groups, uid, g, "PR2", "PR2 %s %s" % (job["kind"], e["id"]), k.now)
        _say(tac, k, m, uid, job, e)


def _dists(k, done, e, side):
    out = []
    for uid, u in sorted(k.free.items()):
        d = None if uid in done else k.reach(u, e, side)
        if d is not None:
            out.append((uid, d))
    return out


def _keep(k, m, done, wav, kind):
    """Kept jobs of this kind: the unit is still free or in melee from its job (NR1: it keeps its enemy, a line 2 unit
    would else walk back to its slot), its enemy still fights another own unit, the side free of others (relief: its
    own unit still wavers on that side of that enemy)."""
    for uid, job in sorted(m["job"].items()):
        if job["kind"] != kind or uid in done:
            continue
        e = k.ff.get(job["t"])
        ok = uid in k.held and e is not None and any(x["id"] != uid for x in k.fought.get(e["id"], []))
        if ok and kind == "relief":
            w = wav.get(job["w"])
            ok = w is not None and w[1]["id"] == e["id"] and not k.others(e["id"], w[2], (job["w"], uid)) \
                and not any(j["kind"] == "relief" and j["w"] == job["w"] for j in done.values())
            if ok:
                job["side"] = w[2]
        elif ok:
            ok = not k.others(e["id"], job["side"], (uid,))
        if ok:
            done[uid] = job
            if uid not in k.others(e["id"], job["side"]):
                k.c.add(e["id"], job["side"], uid)


def _pick(k, m, done, cands, kind):
    """New jobs: the nearest free unit for each free slot (distance order), each unit one job, each waverer one
    reliever; twai_arbclaim.may_take asked before the take (a refused unit is skipped)."""
    refused, served = set(), set()
    for d, uid, eid, s, wid in sorted(cands, key=lambda r: (r[0], r[1], r[2], r[3])):
        if uid in done or uid in refused or (wid is not None and wid in served):
            continue
        if (k.others(eid, s, (wid,)) if kind == "relief" else not k.c.free(eid, s)):
            continue
        if CMDH.lent(k.tac, uid, "PR2") or not _ACL().may_take(k.tac, uid, "PR2", k.now, log=True):   # CMD5a book
            refused.add(uid)
            continue
        if wid is not None:
            served.add(wid)
        if uid in m["job"] and m["job"][uid]["kind"] != kind:
            m["said"].pop(uid, None)
        done[uid] = {"kind": kind, "t": eid, "side": s, "w": wid, "t0": k.now}
        k.c.add(eid, s, uid)


def _holder(k, e):
    """(holder id, its side) of an enemy: an own unit fighting it on its front, else the nearest one fighting it."""
    us = k.fought.get(e["id"]) or []
    front = [u for u in us if k.c.side(e, LK.p_(u)) == "front"]
    h = min(front or us, key=lambda u: (LK.d_(LK.p_(u), LK.p_(e)), u["id"]))
    return h["id"], k.c.side(e, LK.p_(h))


def _say(tac, k, m, uid, job, e):
    if job["kind"] == "relief":
        LK.note(tac, uid, "PR2: relieves %s against %s" % (job["w"], e["id"]))
        LK.say(tac, m["said"], uid, ("relief", e["id"], job["w"]),
               "PR2: %s relieves %s against %s (%s wavers), same side" % (uid, job["w"], e["id"], job["w"]))
        return
    where = "its rear" if job["side"] == "rear" else "its %s flank" % job["side"]
    hid, hs = _holder(k, e)
    held = "the front" if hs == "front" else "its rear" if hs == "rear" else "its %s flank" % hs
    LK.note(tac, uid, "PR2: attacks %s from %s" % (e["id"], where))
    LK.say(tac, m["said"], uid, ("side", e["id"], job["side"]), "PR2: %s attacks %s from %s (%s holds %s)" % (
        uid, e["id"], where, hid, held))
