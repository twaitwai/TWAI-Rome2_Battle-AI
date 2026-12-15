"""twai_meleeclaim.py - ARB3: melee claim at plan time (rebuild package 13, class melee 95, claims live in tac._prop).

Why: ARCHITECTURE_TARGET sections 12 and 13 (owner A3, C), CRITIC_1 S3 and S4, CRITIC_2. An emergency (class 90) may
take any unit that holds no exit claim (twai_arbclaim.may_take), so GE1, GE3, FC2, FC3, SU1 and SPG1f could pull a
foot unit out of a melee that may_leave (ARB7a) would hold. Their group class is a may_leave reason (MK1
FREE_CLASSES) and a GE1/GE3 job even needs no safe (owner C), so the NR1 gate let the unit go.

1. Storage (no second registry, CRITIC_2): with ARB3_ON the ARB1 claims live in tac._prop (the ARB5 registry of
   twai_propose) under the slot CLAIM ("claim") of each unit: tac._prop[uid]["claim"]["ARB1"] is the ARB1 claim,
   tac._prop[uid]["claim"]["ARB3"] the melee claim. tac.arb becomes a view (ArbView) of the ARB1 claims, so every
   reader of tac.arb and the whole ARB1 API answer exactly as before. A plain dict found in tac.arb is moved in on
   first use; any other value stays (today's error path). ARB3_ON False: tac.arb is today's plain dict.
2. Claims (update, Tactician.step at the ARB5 slot, after every group writer; field only): an own foot unit in
   melee (twai_noretreat touching and fighting) with no may_leave exit holds a melee claim (src ARB3, class melee
   95). may_leave is asked without side effects (twai_mayleave kind_of, safe, reason on a copy of its memory; no
   orders are known at plan time, so a helper in contact counts as staying: fewer claims). Exits: tac.hopeless,
   NRF1's base free set (withdrawn, hands_off, pk1_free, PT1), reason AND safe for foot, reason for skirmishers, safe
   for a foot general or elephant. A GE1/GE3 job is no exit here (the asker's own job would free every unit). Riders
   are never claimed (F5T1 owns rider melee).
3. Life (CRITIC_1 S3): the claim is rewritten each tick while the trigger lasts with its own end (now + ARB3_TTL_S
   in SPD1 ticks) and released at once when the contact ends, the unit leaves by an exit, turns rider, routs or
   dies. A claim nobody renews runs out after ARB3_TTL_S.
4. Veto (veto, called by twai_arbclaim.may_take and take): an asker of class emergency gets a held unit only for a
   job that keeps it in its melee (twai_noretreat.leaving is False for the job's order: attack an enemy in contact,
   halt, or a move within NR_LEAVE_M), or when the unit has a may_leave exit (then it holds no claim). An emergency
   that asks without its job is refused. Exit always takes. Other classes are not vetoed: their groups are no
   may_leave reason, so the NR1 gate holds the unit as today (CRITIC_1 S4 conservative scope, owner question).
Logs "ARB3: A1.4 held in melee with E1.2 (...)" once per episode, "ARB3: A1.4 melee claim ends (...)", "ARB3: A1.4
held in melee with E1.2 -> GE3 refused (...)" at most once per ARB3_SAY_S per unit and asker, "ARB3 error" once.
State tac._arb3. Never raises. No import of twai_tactics.
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import sys
try:
    from collections.abc import MutableMapping
except ImportError:   # noqa: pragma: no cover
    from collections import MutableMapping

import twai_gamespeed as SPD   # SPD1: the claim end in ticks at every battle speed

ARB3_ON = True       # ARB3: melee claims of held foot (class melee 95), ARB1 claims served from tac._prop
ARB3_TTL_S = 3       # a melee claim nobody renews runs out this long after its last write (SPD1 window)
ARB3_SAY_S = 10      # a refused line for the same unit and asker at most this often
CLAIM = "claim"      # the claim slot of a unit in tac._prop (twai_propose skips it in _prune)
K_ARB1, K_ARB3 = "ARB1", "ARB3"
SRC = "ARB3"


from twai_unitq import mod_get as _mod


def _meta(tac, now=None):
    m = tac.__dict__.get("_arb3")
    if m is None or (now is not None and m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_arb3"] = {"tick": None, "said": {}, "held": set(), "err": False, "n": 0}
    if now is not None:
        m["tick"] = now
    return m


def _err(tac, where, e):
    try:
        m = _meta(tac)
        if not m.get("err"):
            m["err"] = True
            tac.log("ARB3 error: %s %s: %s (today's claims)" % (where, type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------- storage: tac.arb as a view of tac._prop

def _prop(tac, create=False):
    """tac._prop (looked up on every access: ARB5 empties it at a new battle). create: through twai_propose."""
    r = tac.__dict__.get("_prop")
    if r is None and create:
        r = _mod("twai_propose").registry(tac)
    return r


def _slot(tac, uid, create=False):
    r = _prop(tac, create)
    if r is None:
        return None
    if not create:
        return (r.get(uid) or {}).get(CLAIM)
    return r.setdefault(uid, {}).setdefault(CLAIM, {})


def _drop_slot(tac, uid, key):
    r = _prop(tac)
    d = (r or {}).get(uid)
    s = (d or {}).get(CLAIM)
    if not s or key not in s:
        return None
    c = s.pop(key)
    if not s:
        d.pop(CLAIM, None)
        if not d:
            r.pop(uid, None)
    return c


class ArbView(MutableMapping):
    """tac.arb with ARB3_ON: {uid: ARB1 claim} read from and written to tac._prop[uid]["claim"]["ARB1"]."""

    def __init__(self, tac):
        self._tac = lambda t=tac: t   # a callable: a state dump sees no second path into the tactician

    @property
    def tac(self):
        return self._tac()

    def __getitem__(self, uid):
        c = (_slot(self.tac, uid) or {}).get(K_ARB1)
        if c is None:
            raise KeyError(uid)
        return c

    def __setitem__(self, uid, c):
        _slot(self.tac, uid, True)[K_ARB1] = c

    def __delitem__(self, uid):
        if _drop_slot(self.tac, uid, K_ARB1) is None:
            raise KeyError(uid)

    def __iter__(self):
        r = _prop(self.tac) or {}
        return iter([u for u, d in list(r.items()) if K_ARB1 in (d.get(CLAIM) or {})])

    def __len__(self):
        return sum(1 for _ in self)

    def __repr__(self):
        return "ArbView(%r)" % dict(self.items())


def registry(tac):
    """twai_arbclaim.registry with ARB3_ON: the view in tac.arb (a plain dict found there is moved into tac._prop);
    any other value of tac.arb is returned as it is (today's error path)."""
    d = tac.__dict__.get("arb")
    if isinstance(d, ArbView) and d.tac is tac:
        return d
    if d is not None and not isinstance(d, dict):
        return d
    v = ArbView(tac)
    for uid, c in list((d or {}).items()):
        v[uid] = c
    tac.__dict__["arb"] = v
    return v


# ---------------------------------------------------------------- the melee claim

def melee_claim(tac, uid, now=None):
    """The live ARB3 claim of uid, or None (with now: None when it ran out)."""
    try:
        c = (_slot(tac, uid) or {}).get(K_ARB3)
        if c is None or (now is not None and c.get("until") is not None and now >= c["until"]):
            return None
        return c
    except Exception as e:  # noqa: BLE001
        _err(tac, "melee_claim", e)
        return None


def _release(tac, uid, why, m):
    if _drop_slot(tac, uid, K_ARB3) is not None and uid in m["held"]:
        m["held"].discard(uid)
        try:
            tac.log("ARB3: %s melee claim ends (%s)" % (uid, why))
        except Exception:  # noqa: BLE001
            pass


def _ctx(tac, st, own, foes, groups, now):
    """A may_leave context without side effects (twai_mayleave.ctx would mark its gate as run this tick)."""
    ML, NR = _mod("twai_mayleave"), _mod("twai_noretreat")
    mm = tac.__dict__.get("_arb7a") or {}
    gname = {x: str(g.get("name") or "") for g in groups or () for x in g.get("units") or ()}
    return {"tac": tac, "ex": None, "st": st, "orders": {}, "own": own, "foes": foes,
            "skip": NR.free_set(tac, st, now, added=False), "nrmem": NR._mem(tac), "now": now,
            "m": {"kept": dict(mm.get("kept") or {}), "said": set(), "done": None, "err": False},
            "gname": gname, "_ml": ML}


def exit_of(c, u, near):
    """(exit, why) of may_leave for an own unit in melee at plan time; exit None: a rider (never claimed)."""
    ML, tac, uid = c["_ml"], c["tac"], u["id"]
    if uid in c["skip"]:
        return True, "ordered exit (NRF1 free set)"
    k = ML.kind_of(tac, u)
    if k == "rider":
        return None, "rider (F5T1)"
    if k == "skirmisher":
        ok, swhy = True, "skirmisher (safe given)"
    else:
        ok, swhy = ML.safe(c, u, near)
    if k == "safe only":
        return ok, swhy
    row, why = ML.reason(c, u, near)
    if row is None:
        return False, "no reason, %s; %s" % (why, swhy)
    return ok, "%s; %s" % (why, swhy)


def update(tac, st, groups, foes):
    """Tactician.step hook at the ARB5 slot: writes, renews and releases the melee claims (field only)."""
    if not ARB3_ON or not (st and st.get("pa1_field")):
        return
    try:
        _update(tac, st, groups, foes)
    except Exception as e:  # noqa: BLE001
        _err(tac, "update", e)


def _update(tac, st, groups, foes):
    ACL, NR = _mod("twai_arbclaim"), _mod("twai_noretreat")
    now = st["tick"]
    m = _meta(tac, now)
    r = _prop(tac) or {}
    had = {u for u, d in list(r.items()) if K_ARB3 in (d.get(CLAIM) or {})}
    if not ACL.active(tac) or getattr(tac, "hopeless", False):
        for uid in had:
            _release(tac, uid, "hopeless battle" if ACL.active(tac) else "ARB1 off", m)
        return
    own = [u for u in st.get("units") or () if u.get("side") == "A" and u.get("kind") != "ship"
           and u.get("men", 0) > 0 and not u.get("routing")]
    foes = [e for e in foes or () if e.get("side") == "E" and e.get("kind") != "ship" and e.get("men", 0) > 0
            and not TRIP.rt(e, "T01-328", "twai_meleeclaim._update")]
    c, seen = None, set()
    for u in own:
        uid = u["id"]
        near = NR.touching(u, foes)
        if not near or not NR.fighting(tac, u, now, near):
            if uid in had:
                _release(tac, uid, "contact over", m)
            seen.add(uid)
            continue
        if c is None:
            c = _ctx(tac, st, own, foes, groups, now)
        ex, why = exit_of(c, u, near)
        seen.add(uid)
        if ex is None or ex:
            if uid in had:
                _release(tac, uid, why, m)
            continue
        ids = sorted(e["id"] for e in near)
        old = melee_claim(tac, uid)
        until = now + SPD.window(tac, ARB3_TTL_S, now)
        _slot(tac, uid, True)[K_ARB3] = {
            "src": SRC, "cls": "melee", "prio": ACL.CLASSES["melee"][0], "why": why,
            "since": old["since"] if old else now, "until": until, "seen": now, "with": ids,
            "x": float(u["x"]), "z": float(u["z"])}
        if uid not in m["held"]:
            m["held"].add(uid)
            m["n"] += 1
            tac.log("ARB3: %s held in melee with %s (%s)" % (uid, ", ".join(ids), why))
    for uid in had - seen:
        _release(tac, uid, "unit gone or routing", m)


# ---------------------------------------------------------------- the veto (twai_arbclaim.may_take and take)

def _job_order(job, uid):
    """The order a job gives uid: an order tuple as it is; a group: its attack target, the unit's position or "to"."""
    if isinstance(job, (tuple, list)):
        return tuple(job)
    if not isinstance(job, dict):
        return None
    t = job.get("task")
    if t == "attack":
        return ("attack", job.get("target"))
    for p in job.get("positions") or ():
        if p.get("unit") == uid:
            return ("move", p.get("x"), p.get("z"))
    to = job.get("to")
    if to:
        return (t if t in ("halt", "zone", "defend") else "move", to[0], to[1])
    if t in ("halt", "hold"):
        return ("halt",)
    return None


def keeps(c, uid, job):
    """True when the job keeps uid in its melee (twai_noretreat.leaving is False for the job's order)."""
    o = _job_order(job, uid)
    if not o or o[0] is None:
        return False
    if o[0] == "attack":
        return o[1] in (c.get("with") or ())
    NR = _mod("twai_noretreat")
    return not NR.leaving(o, {"id": uid, "x": c["x"], "z": c["z"]}, set(c.get("with") or ()))


def veto(tac, uid, cls, src, now, job=None, log=True):
    """True when ARB3 refuses: an emergency asks for a unit held in melee and its job does not keep the melee.
    Never raises (an error: False, the ARB1 rules decide as today)."""
    if not ARB3_ON or cls != "emergency" or src == SRC:
        return False
    try:
        c = melee_claim(tac, uid, now)
        if c is None or (job is not None and keeps(c, uid, job)):
            return False
        if log:
            m = _meta(tac)
            key = (uid, src)
            if now - m["said"].get(key, -10 ** 9) >= ARB3_SAY_S:
                m["said"][key] = now
                tac.log("ARB3: %s held in melee with %s -> %s refused (%s)" % (
                    uid, ", ".join(c.get("with") or ()), src,
                    "no job given" if job is None else "the job leaves the melee"))
        return True
    except Exception as e:  # noqa: BLE001
        _err(tac, "veto", e)
        return False
