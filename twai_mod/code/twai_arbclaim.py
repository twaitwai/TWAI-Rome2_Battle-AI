"""twai_arbclaim.py - ARB1 (plan twai_dev/docs/Plan_ARB.md, owner 20.11.): claim registry of the order arbiter.

Why: ARB0 (twai_arbiter.py) showed units that get orders from 3 or more modules within 10 s (game test 21.11.:
general emergency against line and H2 each tick). ARB1 builds the shared registry only. No module asks it yet (that
starts with ARB1a), so no order changes.

A claim per unit: tac.arb[uid] = {"src", "cls", "prio", "why", "since", "until", "seen"} (created on first use). The
class of a writer comes from the ARB0 table (twai_arbiter.OWNERS, imported, not copied): a class name, a module name or
a group name. CLASSES gives its priority and hold time (Plan_ARB.md section 4). until None means: held until released,
but only while its writer rewrites it (stale rule: gone ARB1_STALE_S after the last write, "seen").
  may_take(tac, uid, src, now)  True when the unit is free, the claim ran out, the writer is the holder itself or has
                                 a higher priority. Lower or equal waits for the hold time. Exit always may take,
                                 emergency too, except over a live exit claim (WF1 enforcement stays, section 6).
  take(tac, groups, uid, new_group, src, why, now)  the one shared move into a new group: out of the old group (an
                                 empty group is dropped), into the new one, claim written. It does not ask may_take.
  release(tac, uid), expire(tac, now), claim_of(tac, uid, now)
  pt1_locked(tac, uid, st)       PT1 adapter: exactly twai_plantask.locked (with st), else PT1's answer of this tick.
  sync_pt1(tac, now, st)         PT1 locks mirrored as class "task" claims (prio 70, until = end of task part 1).
Log lines: "ARB1: A1.4 PK1 -> H2b refused (PK1 prio 50, 4 s left)" (may_take with log=True, once per ARB1_SAY_S),
"ARB1 error: ...". Field only (twai_pikepin.field): in a siege may_take is always True and no claim is written, the
move itself works as before. Switch ARB1_ON off: the same (no claims). Never raises. No import of twai_tactics.
"""
import sys
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed

from twai_arbiter import OWNERS, owner_of

ARB1_ON = True
ARB1_SAY_S = 10     # a refused line for the same unit and writers at most this often
ARB1_STALE_S = 5    # a claim without its own end (until None) is gone this long after its last write

# class -> (priority, hold seconds). None: until released or until the caller's own time (take(until=...)).
CLASSES = {
    "exit": (100, None),       # enforced exit: withdraw, rout, hopeless (WF1, DG1, GU1, RW1): until free
    "melee": (95, None),       # melee lock: ARB3 (twai_meleeclaim), held beside the ARB1 claim, checked by may_take
    "emergency": (90, 10),     # about to break, general in danger, wrapped unit (H1 level 4, GE1, GE2, SU1)
    "directive": (80, None),   # Claude directive: its own time
    "task": (70, None),        # plan task (PT1): task time
    "safety": (60, 8),         # face a flank threat, cover missiles, escort (FA1, MS1)
    "shape": (50, 10),         # pike pin and flanker, sides, gang up (PK1, PK2, FR1, H2, H2b, F3)
    "cycle": (40, None),       # cavalry cycle and charges (F5, SP1, SP2, HC1, EL2): the cycle's own time
    "skirmish": (30, 5),       # skirmish and evade (SV1, SV2)
    "calm": (20, 0),           # calm walk, formation and ammo details (FA calm, PJ1, PJ2, MM1)
    "role": (10, 0),           # role default (line, reserve, hammer, missiles)
}
OTHER = (0, 0)              # unknown writer ("other" in ARB0): lowest, no hold
_SRC_CLS = {}               # module name -> class, first entry of OWNERS wins
for _pre, _own, _cls, *_lv in OWNERS:   # ARB5: a level column follows
    _SRC_CLS.setdefault(_own, _cls)


def _PT():
    return sys.modules.get("twai_plantask") or __import__("twai_plantask")


def _err(tac, e):
    try:
        tac.log("ARB1 error: %s: %s" % (type(e).__name__, e))
    except Exception:   # noqa: BLE001
        pass


def field(tac):
    """True in a field battle (twai_pikepin.field: no siege attack or defence)."""
    PP = sys.modules.get("twai_pikepin") or __import__("twai_pikepin")
    return PP.field(tac)


def active(tac):
    return bool(ARB1_ON) and field(tac)


def _MC():
    return sys.modules.get("twai_meleeclaim") or __import__("twai_meleeclaim")


def registry(tac):
    """tac.arb (created on first use). ARB3 on: a view of the claims in tac._prop (twai_meleeclaim.registry)."""
    if _MC().ARB3_ON:
        return _MC().registry(tac)
    d = tac.__dict__.get("arb")
    if d is None:
        d = tac.__dict__["arb"] = {}
    return d


def _meta(tac):
    m = tac.__dict__.get("_arb1")
    if m is None:
        m = tac.__dict__["_arb1"] = {"said": {}, "sync": None, "pt1t": None, "exp": None}
    return m


def cls_of(src_or_class):
    """(class, priority, hold) of a class name, a module name (OWNERS) or a group name (twai_arbiter.owner_of)."""
    s = src_or_class or ""
    if s in CLASSES:
        c = s
    elif s in _SRC_CLS:
        c = _SRC_CLS[s]
    else:
        c = owner_of(s)[1]
    prio, hold = CLASSES.get(c, OTHER)
    return c, prio, hold


def src_of(src_or_class):
    """The module name of a writer: itself for a module or class name, the owner for a group name."""
    s = src_or_class or ""
    return s if s in CLASSES or s in _SRC_CLS else owner_of(s)[0]


def _live(c, now):
    """A claim holds until its own end; one without an end (until None) only while it is rewritten (ARB1_STALE_S)."""
    if c is None:
        return False
    if now is None:
        return True
    if c.get("until") is None:
        return now - c.get("seen", c["since"]) <= SPD.window(None, ARB1_STALE_S, now)   # SPD1
    return now < c["until"]


def claim_of(tac, uid, now=None):
    """The claim of uid, or None. With now: None when the claim ran out."""
    try:
        c = registry(tac).get(uid)
        return c if (now is None or _live(c, now)) else None
    except Exception as e:   # noqa: BLE001
        _err(tac, e)
        return None


def _left(c, now):
    if c.get("until") is None:
        return "until released"
    return "%d s left" % max(0, int(round(c["until"] - now)))


def may_take(tac, uid, src_or_class, now, log=False, job=None):
    """True when the writer may give uid a new group now (see module text). job (a group or an order, optional):
    ARB3 lets an emergency take a unit held in melee only for a job that keeps it there. Never raises (on an error:
    True, the module decides as before)."""
    try:
        if not active(tac):
            return True
        _lazy(tac, now)
        cls, prio, _hold = cls_of(src_or_class)
        src = src_of(src_or_class)
        if _MC().veto(tac, uid, cls, src, now, job):   # ARB3: held foot in melee (twai_meleeclaim)
            return False
        c = claim_of(tac, uid, now)
        if c is None:
            return True
        if c.get("src") == src or cls == "exit":
            return True
        if cls == "emergency" and c.get("cls") != "exit":
            return True
        SI = sys.modules.get("twai_situation") or __import__("twai_situation")   # SIT1: weigh by the situation
        if SI.eff_new(tac, uid, cls, prio) > SI.eff_old(tac, uid, c, now):
            return True
        if log:
            m = _meta(tac)["said"]
            key = (uid, c.get("src"), src)
            if now - m.get(key, -10 ** 9) >= ARB1_SAY_S:
                m[key] = now
                tac.log("ARB1: %s %s -> %s refused (%s prio %d, %s)" % (
                    uid, c.get("src"), src, c.get("src"), c.get("prio", 0), _left(c, now)))
        return False
    except Exception as e:   # noqa: BLE001
        _err(tac, e)
        return True


def write(tac, uid, src_or_class, why, now, until=None):
    """Writes the claim of uid (no group change). until: the caller's own end, else now + hold of the class.
    The same writer keeps its "since"; "seen" is refreshed on every write (stale rule). Nothing is written when
    ARB1 is off or in a siege."""
    if not active(tac) or uid is None:
        return None
    cls, prio, hold = cls_of(src_or_class)
    src = src_of(src_or_class)
    old = registry(tac).get(uid)
    since = old["since"] if old and old.get("src") == src and _live(old, now) else now
    try:   # ARB7b live: the commitment hold replaces the hold column for held classes (twai_commit.claim_hold)
        hold = (sys.modules.get("twai_commit") or __import__("twai_commit")).claim_hold(tac, cls, src, hold)
    except Exception:   # noqa: BLE001
        pass
    if until is None and hold is not None:
        until = now + hold
    c = {"src": src, "cls": cls, "prio": prio, "why": why or "", "since": since, "until": until, "seen": now}
    registry(tac)[uid] = c
    return c


def _without(g, uid):
    ng = dict(g, units=[x for x in g.get("units") or [] if x != uid])
    if g.get("positions"):
        ng["positions"] = [p for p in g["positions"] if p.get("unit") != uid]
    return ng


def take(tac, groups, uid, new_group, src, why, now, until=None):
    """Moves uid into new_group (a group dict, or the name of a group in groups) and writes the claim.
    Every other group that holds uid is replaced by a copy without it; a copy without units is dropped. A new
    group dict that is not in groups yet is appended. groups is changed in place. Returns the new group or None."""
    try:
        if uid is None or groups is None:
            return None
        if isinstance(new_group, str):
            new_group = next((g for g in groups if g.get("name") == new_group), None)
        if not isinstance(new_group, dict):
            return None
        if active(tac) and _MC().veto(tac, uid, cls_of(src)[0], src_of(src), now, new_group):
            return None   # ARB3: an emergency does not move a unit held in melee out of it
        for i in range(len(groups) - 1, -1, -1):
            g = groups[i]
            if g is new_group or uid not in (g.get("units") or []):
                continue
            ng = _without(g, uid)
            if ng["units"]:
                groups[i] = ng
            else:
                del groups[i]
        units = new_group.setdefault("units", [])
        if uid not in units:
            units.append(uid)
        if not any(g is new_group for g in groups):
            groups.append(new_group)
        write(tac, uid, src, why, now, until)
        return new_group
    except Exception as e:   # noqa: BLE001
        _err(tac, e)
        return None


def release(tac, uid):
    """Drops the claim of uid (the unit is free). True when there was one."""
    try:
        return registry(tac).pop(uid, None) is not None
    except Exception as e:   # noqa: BLE001
        _err(tac, e)
        return False


def expire(tac, now):
    """Drops every claim that ran out. Returns their number."""
    try:
        reg = registry(tac)
        gone = [u for u, c in reg.items() if not _live(c, now)]
        for u in gone:
            del reg[u]
        _meta(tac)["exp"] = now
        return len(gone)
    except Exception as e:   # noqa: BLE001
        _err(tac, e)
        return 0


# ---- PT1 adapter (twai_plantask.py is read, never changed) ----

def _pt1_cache(tac):
    """(tick, set) of PT1's last locked() answer, or (None, set())."""
    s = tac.__dict__.get("pt1")
    lk = (s or {}).get("lock") or (None, set())
    return lk[0], set(lk[1] or ())


def pt1_set(tac, st=None):
    """PT1's locked units: twai_plantask.locked(tac, st) with st (PT1 caches it per tick), else its last answer."""
    PT = _PT()
    if not PT.PT1_ON:
        return set()
    if st is not None:
        return set(PT.locked(tac, st))
    return _pt1_cache(tac)[1]


def pt1_locked(tac, uid, st=None):
    """PT1 adapter: True when PT1 locks uid, the same answer as twai_plantask.locked (with st). Does not depend on
    ARB1_ON. Never raises (on an error: PT1's cached answer)."""
    try:
        return uid in pt1_set(tac, st)
    except Exception as e:   # noqa: BLE001
        _err(tac, e)
        try:
            return uid in _pt1_cache(tac)[1]
        except Exception:   # noqa: BLE001
            return False


def _task_end(t):
    return t.get("until") if t.get("part") == 1 else None


def sync_pt1(tac, now, st=None):
    """Mirrors PT1's locks into class "task" claims (src PT1, prio 70, until = end of task part 1 or None).
    A PT1 claim whose unit PT1 no longer locks is dropped; a live claim of a higher class is kept. With st it asks
    twai_plantask.locked; without st it reads PT1's answer of this tick and, when PT1 gave none this tick, only drops
    the claims of ended tasks (no PT1 call, so PT1's lock clocks run exactly as before). Returns the locked set."""
    try:
        if not active(tac):
            return set()
        PT = _PT()
        reg = registry(tac)
        tasks = (tac.__dict__.get("pt1") or {}).get("tasks") or {}
        tick, cached = _pt1_cache(tac)
        if not PT.PT1_ON:
            lk = set()
        elif st is not None:
            lk = set(PT.locked(tac, st))
        elif tick == now and now is not None:
            lk = cached
        else:
            lk = {u for u, c in reg.items() if c.get("src") == "PT1"
                  and (tasks.get(u) or {}).get("status", "done") != "done"}
        for u in [u for u, c in reg.items() if c.get("src") == "PT1" and u not in lk]:
            del reg[u]
        for u in lk:
            c = reg.get(u)
            if c is not None and c.get("src") != "PT1" and _live(c, now) and c.get("prio", 0) > CLASSES["task"][0]:
                continue
            t = tasks.get(u) or {}
            why = "PT1 %s %s" % (t.get("kind", "lock"), t.get("target") or "")
            end = _task_end(t)
            write(tac, u, "PT1", why.strip(), now, end if end is not None and now is not None and end > now else None)
        m = _meta(tac)
        m["sync"], m["pt1t"] = now, (now if PT.PT1_ON and (st is not None or tick == now) else None)
        return lk
    except Exception as e:   # noqa: BLE001
        _err(tac, e)
        return set()


def _lazy(tac, now):
    """On may_take, once per tick: run-out claims dropped and PT1 locks mirrored (again as soon as PT1 has answered
    in this tick). Reads PT1's cache only, never calls it."""
    m = _meta(tac)
    if m["exp"] != now:
        expire(tac, now)
    if m["sync"] != now or (m.get("pt1t") != now and _pt1_cache(tac)[0] == now):
        sync_pt1(tac, now)
