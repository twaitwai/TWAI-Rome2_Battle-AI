"""twai_bindfirst.py - BF1 (owner 24.11., game test 20261124_000650): one unit binds a spear or pike front, the next
walks round. A first piece of the CMD6 line leader (Plan_CMD.md): line 1 binds, line 2 (or a free line 1 neighbour)
walks round.

Owner: "At the end TWAI should not have hesitated so long and not have sent 2 units frontally against my spears.
Better one frontally and then the next one walks round." Session: from 00:20:38 to 00:24:40 the rallied pikes E1.2
stood free. PK1 made A1.3 the holder 22 m off, but LF1 (late pass, after PK1) pulled it back level with the phalanx
block, so nobody pinned E1.2, FL1 kept the hammer A1.5 waiting ("not bound") and PK1 dropped the holder after 10 s.
At the end A1.3 and A1.4 stood side by side in front of E1.2/E1.3.

Case (stateful, per enemy E that is spear or pike, not routing, visible, field battle, phase engage or pursuit):
  opens when E is free (no own unit within Tactician.contacts) and an own melee foot unit attacks a pike E from its
  front or holds it for PK1, or an own melee foot unit has stood idle BF1_IDLE_S in front of E (E its nearest enemy,
  within BF1_REACH_M); or when an own foot unit already fights E's front (it is the binder, whatever its group) and
  another own foot unit attacks or holds that front. Never when a side or rear attack on E already landed.
  Binder: exactly one own melee foot unit (never a rider, never the general) from those in E's front sector: CMD1
  formation line1 first (tac.board; without a board every unit ranks the same), then a phalanx (it can never walk
  round, FL1), then men x freshness minus distance. Flanker(s), at most BF1_FLANK_MAX: units already attacking E from
  a side or the rear, else CMD1 line2, reserve (above min_reserve), a line 1 neighbour (no phalanx), cavalry last
  (no board: by arrival time). A second flanker only from an extra frontal attacker or a unit idle in front of E,
  through the same pool filter (CMD6a line 1 gate, reserve floor, no CMD5a loan).
  Timing (plain spears): the binder attacks at once (foot against spear foot is a normal fight); a flanker walks to
  its waiting point beside the binder (BF1_STAGE_M) until E is bound (twai_flankrule.bound: melee or a PK2 pin), then
  foot attacks from the flank (the executor walks round, FR1/PA1) and a rider gets PK1's forced hammer order (arc).
  Timing (pikes, my choice): the binder first walks to the PK2 pin spot (contact + twai_pikepin.off(), out of pike
  reach). Standing there pins E (st["pk1_pinned"]), which counts as bound for FL1, so the flanker may start its walk
  round. The binder goes in when the flanker has started and its way round (BF1_SIDE_M beside E, then in) ends at
  most BF1_LEAD_S (= PK1_PIN_S) after the binder's contact, or at the latest BF1_BIND_MAX_S after the flanker started:
  bind and flank land close in time, no long lone fight. A binder already in melee stays while a flanker comes. No
  flanker free: the binder goes in alone only on pikes at H1 level BF1_WAVER_LEVEL or more, or with at most
  1/BF1_WEAK_RATIO of its power (tac.power; twai_tactics.matchup ignores the pike front); else it pins from the spot
  (PK2), runs back out of reach when it is closer. An own better
  pike (twai_pikes.better) binds at once. The bind pair goes into st["pk1_ok"] (executor: foot may meet that front).
  Done: an own unit other than the binder in contact with E from outside E's front sector for PK1_HIT_S (the flank
  landed), or E routs or is gone. Then BF1 lets go (claims released) and PK1 resumes for pikes (its 17.11. rule pulls
  the binder back out of pike reach once the flank landed). A binder lost: the next one, else the case ends.
One front (stateless, every spear or pike enemy): at most one own foot unit attacks E from its front sector (not yet
  in contact; a unit with attack_from counts as frontal while E is not bound for it, FL1 makes it frontal). The one
  allowed: the case binder, else an own foot unit in contact in E's front, else the best ranked attacker. Every other
  becomes a flanker (bound: attack_from flank) or waits beside the front (not bound, or a phalanx: it cannot walk
  round). Exit, directive, task, emergency, safety, cycle and skirmish groups are never touched.
Idle: binder, flankers and waiting units leave tac.idle_since (they have a job, no pairing block, no idle ask).
Board (CMD1 extension point update(tac, st, board), twai_command.EXTENSIONS): board["tasks"] = one formation task per
  case {"by": "BF1", "formation", "task": "bind", "enemy", "binder", "flankers", "state": binding|flanking|done};
  a finished case stays BF1_DONE_S. Log lines in the CMD style on every change, e.g. "BF1: line1 A1.3 binds E1.2,
  A1.4 walks round".
Claims: twai_arbclaim class "shape" (twai_arbiter.OWNERS row "BF1 ", same class as PK1, H2, PR2: no new class). A unit
  is taken when twai_arbclaim.may_take allows it or PK1 holds it (PK1 yields to BF1).
Yields behind BF1_ON: twai_pikes._one skips a pike BF1 owns (owns), twai_linefront.candidates skips BF1 units and PK1
  groups (owned). Hook: Tactician.step right after the late pass (LC1, PKW1/LF1, LH1, CO1), so BF1 sees what PR2,
  Free flank, H2, LH1 and CO1 decided. Never raises ("BF1 error: ..." once per battle). No import of twai_tactics at
  load time. Switch BF1_ON (False: no case, no change, the yields are off).
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
from twai_arbiter import tag_same as _tag_same   # ARB0 fix b: FX3 "by" tag, same owner as the name prefix
import sys
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)
import twai_pikefront as PF   # PIKE1: wall end cases, rider floor, pin from the outer side (PF.PIKE1_ON)

BF1_ON = True              # owner 17.11.: new switches on
BF1_REACH_M = 150.0        # guessed: binder or flanker candidates this close to E (session: E1.2 45 to 130 m off)
BF1_IDLE_S = 8             # an own foot unit idle this long in front of a free spear or pike is taken (IDLE_KICK_S)
BF1_LEAD_S = 5.0           # pikes: the binder goes in when the flanker arrives at most this later (PK1_PIN_S)
BF1_BIND_MAX_S = 15        # pikes: ... or at the latest this long after the flanker started (owner: no idle 15 s)
BF1_WAVER_LEVEL = 4        # H1 "wavering" (PR2_WAVER_LEVEL): the binder goes into such pikes at once
BF1_WEAK_RATIO = 2.0       # guessed: pikes with at most half the binder's power (tac.power) are "weaker" (lone bind)
BF1_FOOT_S = 40.0          # a foot flanker must reach E within this many seconds (PK1_FOOT_S)
BF1_STAGE_M = 40.0         # guessed: a foot flanker waits this far beside the binder until E is bound
BF1_FLANK_MAX = 2          # owner: "the next free unit(s) walk round"; the second only from idle or extra front units
BF1_DONE_S = 10            # a finished case stays on the board this long
BF1_HIT_S = 2              # the flank landed after this long in contact (PK1_HIT_S)
BF1_SIDE_M = 45.0          # a flanker's way round: to a point this far beside E, then in (twai_exec.FLANK_OFFSET)
BF1_RUN_M = 30.0           # the binder runs to the pin spot while it is more than this beyond it
BF1_FRESH_S = 2            # the CMD1 board may be this old (CMD6_FRESH_S), at fast forward the last 2 steps (SPD1)
BF1_OWN_FOE_ON = True      # fix 01.12. (game test 20261201_220837): a unit with its own front foe is never E's binder,
#                            the binder is the unit that fights E, a front another module attacks gets no second binder
NAME = "BF1 %s %s"         # "BF1 bind A1.3", "BF1 pin A1.3", "BF1 flank A1.4", "BF1 wait A1.4"
KEEP_CLS = ("exit", "directive", "task", "emergency", "safety", "cycle", "skirmish")   # never touched
FREE_CLS = ("role", "other", "calm")   # a free unit's group class (plus PK1 and BF1 groups)
FORM_B = {"line1": 0, "line2": 1, "reserve": 2}               # binder rank by CMD1 formation
FORM_F = {"line2": 0, "reserve": 1, "line1": 2, "cavalry": 3}  # flanker rank by CMD1 formation
HAM = ("hammer_left", "hammer_right")


# ---------------------------------------------------------------- small helpers
from twai_unitq import mod_get as _mod


from twai_unitq import xz_pos as _p


from twai_unitq import dist_xz as _d


def _mem(tac, now):
    m = tac.__dict__.get("_bf1")
    if m is None or (m["tick"] is not None and now < m["tick"]):   # a new battle
        m = tac._bf1 = {"tick": None, "cases": {}, "done": {}, "said": {}, "err": False, "units": set()}
    m["tick"] = now
    return m


from twai_unitq import say_changed as _say


def owns(tac, eid):
    """twai_pikes._one yield: True while a BF1 case runs on enemy eid (switch on)."""
    if not BF1_ON:
        return False
    c = ((tac.__dict__.get("_bf1") or {}).get("cases") or {}).get(eid)
    return bool(c) and c.get("st") != "done"


def owned(tac, uid):
    """twai_linefront yield: True while uid is a BF1 binder, flanker or waiting unit (switch on)."""
    return BF1_ON and uid in ((tac.__dict__.get("_bf1") or {}).get("units") or ())


def _cls(g):
    try:
        return _mod("twai_arbiter").owner_of(str((g or {}).get("name") or ""))
    except Exception:  # noqa
        return ("?", "other")


def _may(tac, uid, now):
    """ARB1: may BF1 (class shape) give uid a new group? A PK1 claim yields (PK1 hands its pikes to BF1)."""
    ARB = _mod("twai_arbclaim")
    if ARB.may_take(tac, uid, "BF1", now):
        return True
    c = ARB.claim_of(tac, uid, now) or {}
    return c.get("src") in ("PK1", "BF1") or str(c.get("why") or "").startswith(("PK1 ", "BF1 "))   # PK1 front: safety


def _foot(tac, u, T):
    return (u.get("kind") == "inf" and not T.is_cav(tac.db.role_of(u)) and not T.is_missile(tac.db.role_of(u))
            and not tac.is_general(u))


def _board(tac, now):
    """CMD1 formations of the last tick ({name: {"members": [...]}}) or None (no board, CMD1 off or stale).
    Freshness as twai_cmdline._snap: at most BF1_FRESH_S ticks old, at fast forward the last 2 steps (SPD1 window)."""
    b = getattr(tac, "board", None)
    if not isinstance(b, dict) or not isinstance(b.get("formations"), dict):
        return None
    if not 0 <= now - (b.get("tick") or -99) <= _mod("twai_gamespeed").window(tac, BF1_FRESH_S, now):
        return None
    return b["formations"]


def _form(forms, uid, roles):
    if forms is None:
        return None
    for f, F in forms.items():
        if uid in (F.get("members") or ()):
            return f
    return ""


def _label(forms, uid, tac):
    f = _form(forms, uid, None)
    return f or tac.roles.get(uid) or "unit"


def _fat(tac, u):
    try:
        return float(tac.fatigue.level(u["id"], 0.0) or 0.0)
    except Exception:  # noqa
        return 0.0


def _level(tac, eid):
    try:
        return tac.h1.level(eid) or 0
    except Exception:  # noqa
        return 0


def _eta(tac, u, e):
    return _d(u, e) / max(0.5, (tac.db.get(u["type"]) or {}).get("speed_run") or 3.0)


def _eta_round(tac, f, E):
    """A flanker's arrival: to the flank point on its side (BF1_SIDE_M beside E, across E's facing), then in."""
    if f.get("kind") != "cav" and not _mod("twai_pikes")._front(E, f):
        return _eta(tac, f, E)   # already beside or behind E
    b = math.radians(E.get("bearing") or 0.0)
    lx, lz = math.cos(b), -math.sin(b)   # E's right hand (facing (sin b, cos b))
    side = 1.0 if (f["x"] - E["x"]) * lx + (f["z"] - E["z"]) * lz >= 0 else -1.0
    p = {"x": E["x"] + lx * side * BF1_SIDE_M, "z": E["z"] + lz * side * BF1_SIDE_M}
    return (_d(f, p) + BF1_SIDE_M) / max(0.5, (tac.db.get(f["type"]) or {}).get("speed_run") or 3.0)


def _put(tac, groups, gof, uid, g, why, now):
    ARB = _mod("twai_arbclaim")
    new = ARB.take(tac, groups, uid, g, "BF1", why, now)
    if new is None:   # ARB1 off or an error: the plain move
        _mod("twai_cavcycle")._put(groups, gof, uid, g)
        new = g
    gof[uid] = new
    return new


def _stage(E, B, F, PK, hold):
    """Waiting point of a foot flanker: the binder's spot moved BF1_STAGE_M sideways towards the flanker's side."""
    sx, sz = PK._spot(E, B, hold)
    vx, vz = B["x"] - E["x"], B["z"] - E["z"]
    n = math.hypot(vx, vz) or 1.0
    lx, lz = -vz / n, vx / n
    side = 1.0 if (F["x"] - E["x"]) * lx + (F["z"] - E["z"]) * lz >= 0 else -1.0
    return (sx + lx * side * BF1_STAGE_M, sz + lz * side * BF1_STAGE_M)


# ---------------------------------------------------------------- per tick
def apply(tac, st, groups, foes):
    """Tactician.step hook after the late pass. Never raises."""
    if not BF1_ON:
        return
    try:
        now = st.get("tick") or 0
        m = _mem(tac, now)
        m["units"] = set()
        PP = _mod("twai_pikepin")
        if not PP.field(tac) or tac.phase not in ("engage", "pursuit") or getattr(tac, "hopeless", False):
            _end_all(tac, m, now, "no field fight")
            return
        _apply(tac, st, groups, foes, m, now)
    except Exception as e:  # noqa: BLE001
        try:
            m = tac.__dict__.get("_bf1") or {}
            if not m.get("err"):
                m["err"] = True
                tac.log("BF1 error: %s" % e)
        except Exception:  # noqa: BLE001
            pass


def _end_all(tac, m, now, why):
    for eid in list(m["cases"]):
        _done(tac, m, eid, now, why)


def _done(tac, m, eid, now, why):
    c = m["cases"].pop(eid, None)
    if not c:
        return
    c["st"] = "done"
    m["done"][eid] = (now, c)
    ARB = _mod("twai_arbclaim")
    for uid in [x for x in [c["b"]] + list(c["f"]) if x]:
        c0 = ARB.claim_of(tac, uid) or {}
        if c0.get("src") == "BF1":
            ARB.release(tac, uid)
    tac.log("BF1: %s done (%s)" % (eid, why))


def _apply(tac, st, groups, foes, m, now):
    T, PK, PP, FL = _mod("twai_tactics"), _mod("twai_pikes"), _mod("twai_pikepin"), _mod("twai_flankrule")
    by = VI.by_id(tac, st)
    own = [u for u in tac.own(st) if not TRIP.rt(u, "T01-013", "twai_bindfirst._apply")]
    gof = _mod("twai_cavcycle")._group_of(groups)
    forms = _board(tac, now)
    spears = [e for e in foes if not TRIP.rt(e, "T01-014", "twai_bindfirst._apply") and e.get("bearing") is not None and PP._spear(tac, e)]
    ids = {e["id"] for e in spears}
    for eid in list(m["cases"]):
        if eid not in ids:
            _done(tac, m, eid, now, "routs or is gone")
    for eid in list(m["done"]):
        if now - m["done"][eid][0] > BF1_DONE_S:
            m["done"].pop(eid, None)
    skip = set(getattr(tac, "retreating", None) or ()) | set(getattr(tac, "withdrawn", None) or ()) \
        | set(getattr(tac, "hands_off", None) or ()) | set(getattr(tac, "directives", None) or {})
    ctx = {"T": T, "PK": PK, "PP": PP, "FL": FL, "by": by, "own": own, "gof": gof, "forms": forms, "skip": skip,
           "taken": set(), "ordered": set(), "hold": T.CONTACT + PP.off(), "foes": foes}
    cs = PF.bf1_spears(tac, st, spears, m["cases"]) if PF.PIKE1_ON else spears   # PIKE1: one case per wall, end
    for E in sorted(cs, key=lambda e: (e["id"] not in m["cases"], e["id"])):   # running cases first
        _case(tac, st, groups, E, ctx, m, now)
    for E in spears:
        _one_front(tac, st, groups, E, ctx, m, now)
    for uid in ctx["ordered"] | ctx["taken"]:
        getattr(tac, "idle_since", {}).pop(uid, None)   # a job: no idle kick, no pairing block
    m["units"] = set(ctx["ordered"] | ctx["taken"])


def _frontal(tac, st, E, ctx):
    """Own foot units attacking E from its front sector, not in contact yet (attack_from counts while E is not
    bound for the unit: the FL1 gate makes it frontal)."""
    T, PK, FL, out = ctx["T"], ctx["PK"], ctx["FL"], []
    for u in ctx["own"]:
        g = ctx["gof"].get(u["id"]) or {}
        if g.get("task") != "attack" or g.get("target") != E["id"] or not _foot(tac, u, T):
            continue
        if not PK._front(E, u) or tac.contacts(u, [E]):
            continue
        mates = set(g.get("units") or ()) - {u["id"]}
        if g.get("attack_from") and not FL.phalanx(tac, u) and FL.bound(st, E, u["id"], mates):
            continue   # bound: the executor walks it round
        out.append(u)
    return out


def _free(tac, u, ctx, now, E=None):
    """u may get a BF1 order: alive, not skipped or taken, its group free (or PK1/BF1), ARB allows it."""
    if u["id"] in ctx["skip"] or u["id"] in ctx["taken"] or u.get("routing"):
        return False
    if _mod("twai_cmdlead").advancing(tac, u["id"]):   # SO1 fix 15.12.: CMD6b advances the whole line 1: no bind, pin, wait
        return False
    g = ctx["gof"].get(u["id"])
    own_, cls = _cls(g)
    if cls in KEEP_CLS:
        return False
    if cls not in FREE_CLS and own_ not in ("PK1", "BF1") and not (E is not None and (g or {}).get("target") == E["id"]):
        return False
    return _may(tac, u["id"], now)


def _other_foe(tac, u, E, ctx, now):
    """BF1_OWN_FOE_ON: the id of u's own front foe when it is another enemy than E, else None. Own front foe: the BA2
    slot target of the last ticks, an attack group on an enemy u stands in front of, or an enemy u touches that is
    nearer than E and has u in its front (game test 20261201_220837: pike A1.2 beside E1.2 fought E1.3)."""
    if not BF1_OWN_FOE_ON:
        return None
    PK, by, eid = ctx["PK"], ctx["by"], E["id"]
    x = (((tac.__dict__.get("_ba2") or {}).get("map")) or {}).get(u["id"])
    if x and x != eid and x in by and _mod("twai_blocktarget").held(tac, u["id"], now):
        return x
    g = ctx["gof"].get(u["id"]) or {}
    x = g.get("target")
    if g.get("task") == "attack" and x and x != eid and x in by and PK._front(by[x], u):
        return x
    de = _d(u, E)
    x = next((e for e in tac.contacts(u, ctx["foes"]) if e["id"] != eid and _d(u, e) < de and PK._front(e, u)), None)
    return x["id"] if x else None


def _near(ctx, u, E):
    """Fix 01.12.: order of units touching E's front: those sent at E first, then the nearest."""
    return ((ctx["gof"].get(u["id"]) or {}).get("target") != E["id"], _d(u, E))


def _idle_front(tac, E, ctx, now):
    """Own foot units idle BF1_IDLE_S or more in E's front sector, E their nearest enemy, within reach."""
    T, PK, out = ctx["T"], ctx["PK"], []
    for u in ctx["own"]:
        if not _foot(tac, u, T) or not PK._front(E, u) or _d(u, E) > BF1_REACH_M:
            continue
        try:
            idle = tac.idle_for(u["id"])
        except Exception:  # noqa
            idle = 0
        if idle < BF1_IDLE_S or tac.contacts(u, ctx["foes"]):
            continue
        near = min(ctx["foes"], key=lambda e: _d(u, e), default=None)
        if near is not None and near["id"] == E["id"]:
            out.append(u)
    return out


def _bkey(tac, u, E, ctx):
    FL = ctx["FL"]
    f = _form(ctx["forms"], u["id"], tac.roles)
    rank = 0 if f is None else FORM_B.get(f, 3)
    score = (u.get("men") or 0) * (1.0 - 0.1 * min(5.0, _fat(tac, u))) - 0.5 * _d(u, E)
    return (rank, not FL.phalanx(tac, u), -score)


def _fkey(tac, u, E, ctx):
    f = _form(ctx["forms"], u["id"], tac.roles)
    rank = 0 if f is None else FORM_F.get(f, 4)
    return (rank, _eta(tac, u, E))


def _rider_ok(tac, u):
    return (u.get("kind") == "cav" and not tac.is_general(u)
            and (tac.db.role_of(u) != "missile_cav" or tac.roles.get(u["id"]) in HAM)   # javelin riders: hammers
            and (not PF.PIKE1_ON or PF.rider_fit(tac, u)))   # PIKE1: men, H1 break, no pike front contact


def _case(tac, st, groups, E, ctx, m, now):
    T, PK, FL, by = ctx["T"], ctx["PK"], ctx["FL"], ctx["by"]
    eid = E["id"]
    c = m["cases"].get(eid)
    touch = [u for u in ctx["own"] if tac.contacts(u, [E])]
    if BF1_OWN_FOE_ON:   # fix 01.12.: a unit beside E that fights its own foe is no part of E's fight
        touch = sorted((u for u in touch if _other_foe(tac, u, E, ctx, now) is None), key=lambda u: _near(ctx, u, E))
    pike = PK.pike(tac.db, E.get("type"))
    fronts = [u for u in _frontal(tac, st, E, ctx) if _free(tac, u, ctx, now, E)]
    idle = [u for u in _idle_front(tac, E, ctx, now) if _free(tac, u, ctx, now)]
    s = PK._state(tac, eid) if pike else None   # PK1's running case on these pikes: BF1 takes it over
    held = []
    if s and s.get("a") in by:
        a = by[s["a"]]
        if tac.alive(a) and PK._front(E, a) and _free(tac, a, ctx, now, E):
            held = [a]
    cands = []
    for u in fronts + held + idle:
        if u["id"] not in {x["id"] for x in cands}:
            cands.append(u)
    busy = []   # fix 01.12.: own foot another module sends at E's front (no BF1 order): E is bound, no second binder
    if BF1_OWN_FOE_ON:
        cands = [u for u in cands if _other_foe(tac, u, E, ctx, now) is None]
        fids = {u["id"] for u in fronts}
        busy = [u for u in _frontal(tac, st, E, ctx) if u["id"] not in fids and _other_foe(tac, u, E, ctx, now) is None]
    if c is None:
        if eid in m["done"] or any(not PK._front(E, u) for u in touch):
            return   # just finished, or a side or rear attack already landed
        fb = [u for u in touch if _foot(tac, u, T) and PK._front(E, u)]
        if fb:   # an own unit already fights its front: it is the binder, other front units walk round
            if not [u for u in cands if u["id"] not in {x["id"] for x in fb}]:
                return
        elif not cands or not (pike or idle) or busy:   # plain spears: only when an own unit stands idle in front
            return
        pf = [s["f"]] if s and s.get("f") in by and not tac.is_general(by[s["f"]]) else []
        c = m["cases"][eid] = {"e": eid, "b": fb[0]["id"] if fb else None, "f": pf, "frec": set(pf),
                               "st": "binding", "go": False, "fs": None, "hit": None, "t": now, "pike": pike,
                               "why": ""}
    # the flank landed: done
    hit = [u for u in touch if u["id"] != c["b"] and not PK._front(E, u)]
    c["hit"] = (c["hit"] or now) if hit else None
    if c["hit"] is not None and now - c["hit"] >= BF1_HIT_S:
        _done(tac, m, eid, now, "%s hit its flank" % hit[0]["id"])
        return
    # binder
    B = by.get(c["b"]) if c["b"] else None
    if B is not None and (not tac.alive(B) or B["id"] in ctx["skip"] or B["id"] in ctx["taken"]
                          or not (tac.contacts(B, [E]) or (PK._front(E, B) and _free(tac, B, ctx, now, E)))
                          or _other_foe(tac, B, E, ctx, now) is not None):
        B = None   # a binder in melee with E stays, whatever its group (not when it fights its own foe, fix 01.12.)
    fight = [u for u in touch if _foot(tac, u, T) and PK._front(E, u) and u["id"] != c["b"]
             and u["id"] not in ctx["taken"]] if BF1_OWN_FOE_ON else []
    if B is None and fight and c["b"] in by and _other_foe(tac, by[c["b"]], E, ctx, now) is not None:
        B = fight[0]   # fix 01.12.: the unit that fights E's front takes over from a binder with its own foe
        c["b"], c["go"] = B["id"], False
        c["f"] = [f for f in c["f"] if f != B["id"]]
    if B is None:
        cands = [u for u in cands if u["id"] not in c["f"]] or cands
        if not cands or busy or any(u["id"] != c["b"] and _foot(tac, u, T) and PK._front(E, u) for u in touch):
            _done(tac, m, eid, now, "no binder" if not cands else "another unit binds it")
            return
        B = min(cands, key=lambda u: _bkey(tac, u, E, ctx))
        c["b"], c["go"] = B["id"], False
        c["f"] = [f for f in c["f"] if f != B["id"]]
    c["own"] = _free(tac, B, ctx, now, E)   # False: a binder in melee that another module holds (no BF1 order)
    ctx["taken"].add(B["id"])
    F = _flankers(tac, st, groups, E, B, c, ctx, fronts, now)
    bound_f = [f for f in F if FL.bound(st, E, f["id"], ())]
    if c["fs"] is None and bound_f:
        c["fs"] = now   # the walk round starts
    c["st"] = "flanking" if c["fs"] is not None else "binding"
    _binder(tac, st, groups, E, B, F, c, ctx, m, now, pike)
    for f in F:
        if f["id"] in c["frec"]:
            _flank_order(tac, st, groups, E, B, f, ctx, now)
    names = ", ".join(f["id"] for f in F)
    walk = "%s %s round" % (names, "walks" if len(F) == 1 else "walk")
    lab = _label(ctx["forms"], B["id"], tac)
    if pike and not c["go"]:
        text = "BF1: %s %s pins the pikes %s %d m off, %s" % (
            lab, B["id"], eid, ctx["PP"].off(), walk if F else "no flanker free (no lone frontal fight)")
    elif pike and not F:
        text = "BF1: %s %s binds the pikes %s alone (%s)" % (lab, B["id"], eid, c.get("why") or "free")
    else:
        text = "BF1: %s %s binds %s, %s" % (lab, B["id"], eid, walk if F else "no flanker free")
    _say(tac, m, ("case", eid), text)
    tac.notes[B["id"]] = "BF1: binds %s frontally%s" % (eid, (" (%s walks round)" % names) if F else "")


def _flankers(tac, st, groups, E, B, c, ctx, fronts, now):
    """Keeps or finds the flankers (at most BF1_FLANK_MAX). Returns the unit list."""
    T, PK, FL, by = ctx["T"], ctx["PK"], ctx["FL"], ctx["by"]
    keep = []
    for fid in c["f"]:
        u = by.get(fid)
        if u is None or not tac.alive(u) or fid in ctx["skip"] or fid in ctx["taken"] or fid == B["id"]:
            continue
        if any(e["id"] != E["id"] for e in tac.contacts(u, ctx["foes"])):
            continue   # fights another enemy
        if _foot(tac, u, T) and FL.phalanx(tac, u):
            continue   # a phalanx never walks round (FL1)
        if PF.PIKE1_ON and u.get("kind") == "cav" and not _rider_ok(tac, u):
            continue   # PIKE1: a weak, wavering or pike front rider is no flanker
        if fid in c["frec"] and not _free(tac, u, ctx, now, E):
            continue   # a higher claim took it
        if fid not in c["frec"] and (ctx["gof"].get(fid) or {}).get("target") != E["id"]:
            continue   # an own flank attack that ended
        keep.append(u)
    c["frec"] = {f for f in c["frec"] if f in {u["id"] for u in keep}}
    # units that already attack E from a side or the rear count as flankers (no BF1 order)
    for u in ctx["own"]:
        if len(keep) >= BF1_FLANK_MAX:
            break
        g = ctx["gof"].get(u["id"]) or {}
        if u["id"] in {x["id"] for x in keep} or u["id"] == B["id"] or u["id"] in ctx["taken"] \
                or g.get("task") != "attack" or g.get("target") != E["id"]:
            continue
        side = (u.get("kind") == "cav" and not (PF.PIKE1_ON and PF.in_front(E, u))) or not PK._front(E, u) or (   # PIKE1
            g.get("attack_from") and not FL.phalanx(tac, u) and FL.bound(st, E, u["id"], ()))
        if side and (u.get("kind") != "cav" or _rider_ok(tac, u)):
            keep.append(u)
    if not keep:
        pool = _pool(tac, st, E, B, ctx, fronts, now)
        if pool:
            u = min(pool, key=lambda x: _fkey(tac, x, E, ctx))
            keep.append(u)
            c["frec"].add(u["id"])
    if len(keep) < BF1_FLANK_MAX:   # the second: an extra frontal attacker or a unit idle in front of E, in the pool
        ok = {u["id"] for u in _pool(tac, st, E, B, ctx, fronts, now)} - {x["id"] for x in keep}
        extra = [u for u in fronts + _idle_front(tac, E, ctx, now) if u["id"] in ok]
        if extra:
            u = min(extra, key=lambda x: _fkey(tac, x, E, ctx))
            keep.append(u)
            c["frec"].add(u["id"])
    c["f"] = [u["id"] for u in keep]
    for u in keep:
        ctx["taken"].add(u["id"])
    return keep


def _pool(tac, st, E, B, ctx, fronts, now):
    """New flanker candidates: extra frontal foot, free line 2 / reserve / line 1 foot (no phalanx) within
    BF1_FOOT_S, free riders (javelin riders only as hammers). Units that attack another enemy keep that job."""
    T, FL = ctx["T"], ctx["FL"]
    keep_res = max(0, int((tac.plan or {}).get("min_reserve", 1) or 0))
    res = [u for u in ctx["own"] if tac.roles.get(u["id"]) == "reserve"]
    out = []
    for u in ctx["own"]:
        uid = u["id"]
        if uid == B["id"] or tac.is_general(u) or _d(u, E) > BF1_REACH_M or tac.contacts(u, ctx["foes"]):
            continue
        g = ctx["gof"].get(uid) or {}
        if g.get("task") == "attack" and g.get("target") != E["id"]:
            continue
        if _mod("twai_village").holder_taken(tac, uid, g):
            continue   # VIL6 guard (VIL4F_BF1_ON): a live VIL1 gap holder is no flanker (game test 20261217_115610: A1.3)
        if not _free(tac, u, ctx, now, E) or uid in ((tac.__dict__.get("_cmd5") or {}).get("loans") or ()):
            continue   # CMD5a: a unit on loan keeps its helper job
        if _foot(tac, u, T):
            if FL.phalanx(tac, u) or _eta(tac, u, E) > BF1_FOOT_S:
                continue
            CL = _mod("twai_cmdline")   # CMD6a: a line 1 unit walks round only in a pin or break sector
            if CL.CMD6A_ON and not CL.bf1_line1_ok(tac, st, u, E):
                continue
            if tac.roles.get(uid) == "reserve" and len(res) <= keep_res:
                continue
            out.append(u)
        elif _rider_ok(tac, u):
            out.append(u)
    return out


def _binder(tac, st, groups, E, B, F, c, ctx, m, now, pike):
    T, PK, eid = ctx["T"], ctx["PK"], E["id"]
    better = pike and PK.better(tac, B, E)
    if not pike or better:
        c["go"], c["why"] = True, "an even or better own pike" if better else ""
    else:
        weak = _level(tac, eid) >= BF1_WAVER_LEVEL
        try:   # matchup ignores the pike front (PK1), so "weaker" is a clear power margin
            weaker = tac.power(E) * BF1_WEAK_RATIO <= tac.power(B)
        except Exception:  # noqa
            weaker = False
        c["why"] = "wavering" if weak else "weaker than %s" % B["id"] if weaker else ""
        if F:
            eta_b = _eta(tac, B, E) * max(0.0, _d(B, E) - T.CONTACT) / max(1.0, _d(B, E))   # to contact
            soon = min(_eta_round(tac, f, E) for f in F) - eta_b <= BF1_LEAD_S
            c["go"] = c["go"] or weak or bool(tac.contacts(B, [E])) or (   # in melee with a flanker coming: it stays
                c["fs"] is not None and (soon or now - c["fs"] >= BF1_BIND_MAX_S))
        else:
            c["go"] = weak or weaker   # no flanker free: a lone bind only on wavering or clearly weaker pikes
    if PF.PIKE1_ON and pike and PF.no_go(tac, E, better):
        c["go"], c["why"] = False, "PIKE1: pins from the wall end"   # PIKE1: the pinner never goes in
    if c["go"]:
        g = {"name": NAME % ("bind", B["id"]), "units": [B["id"]], "task": "attack", "target": eid, "run": True,
             "on_target_lost": "halt"}
        _tag_same(g)
        st.setdefault("pk1_ok", set()).add((B["id"], eid))   # executor: this foot unit may meet the pike front
    else:
        hold = ctx["hold"]
        back = _d(B, E) < hold - ctx["PK"].PK1_GIVE_M
        run = back or _d(B, E) > hold + BF1_RUN_M   # no long walk while the flanker waits for the pin
        spot = PK._spot(E, B, hold)
        spot = PF.pin_spot(tac, E, B, hold, spot) if PF.PIKE1_ON else spot   # PIKE1: wall end, outer side angle
        g = _mod("twai_cavcycle")._move("BF1 pin", B["id"], spot, _p(E), run)
        if back and c.get("own", True):
            fr = getattr(tac, "pk1_free", None)
            if isinstance(fr, set):
                fr.add(B["id"])   # NR1 lets it go
        tac.notes[B["id"]] = ctx["PP"].note(E)
    if c.get("own", True):
        _put(tac, groups, ctx["gof"], B["id"], g, "binds %s" % eid, now)
        ctx["ordered"].add(B["id"])


def _flank_order(tac, st, groups, E, B, f, ctx, now):
    """Order of a flanker BF1 recruited: until E is bound it walks to its waiting point beside the binder (no walk
    round, FL1; fix 24.11.: a rider no longer halts far off), then riders get PK1's forced hammer order and foot the
    flank attack."""
    PK, FL = ctx["PK"], ctx["FL"]
    bound = FL.bound(st, E, f["id"], ())
    if f.get("kind") == "cav" and bound:
        g = PK._cav_order(tac, st, f, E, ctx["foes"])
        if not g:
            return
        g = dict(g, name=NAME % ("flank", f["id"]))
    elif bound:
        g = {"name": NAME % ("flank", f["id"]), "units": [f["id"]], "task": "attack", "target": E["id"],
             "attack_from": "flank", "run": True, "on_target_lost": "halt"}
        _tag_same(g)
    else:
        to = _stage(E, B, f, PK, ctx["hold"])
        to = PF.stage(tac, E, B, f, ctx["hold"], to, BF1_STAGE_M) if PF.PIKE1_ON else to   # PIKE1: outer side
        g = _mod("twai_cavcycle")._move("BF1 wait", f["id"], to, _p(E), _d(f, {"x": to[0], "z": to[1]}) > 60)
    _put(tac, groups, ctx["gof"], f["id"], g, "flanks %s" % E["id"], now)
    ctx["ordered"].add(f["id"])
    tac.notes[f["id"]] = "BF1: walks round %s (%s binds it)" % (E["id"], B["id"])


def _one_front(tac, st, groups, E, ctx, m, now):
    """At most one own foot unit attacks E from its front sector; the others walk round or wait beside it."""
    T, PK, FL = ctx["T"], ctx["PK"], ctx["FL"]
    eid = E["id"]
    fronts = [u for u in _frontal(tac, st, E, ctx) if u["id"] not in ctx["ordered"]
              and _other_foe(tac, u, E, ctx, now) is None]   # fix 01.12.: BF1 leaves a unit with its own foe alone
    c = m["cases"].get(eid)
    keep = ctx["by"].get(c["b"]) if c else None
    if keep is None:
        near = [u for u in ctx["own"] if _foot(tac, u, T) and PK._front(E, u) and tac.contacts(u, [E])
                and _other_foe(tac, u, E, ctx, now) is None]
        if BF1_OWN_FOE_ON:
            near.sort(key=lambda u: _near(ctx, u, E))
        keep = near[0] if near else None
    if keep is None:
        if len(fronts) <= 1:
            return
        keep = min(fronts, key=lambda u: _bkey(tac, u, E, ctx))
    for u in fronts:
        if u["id"] == keep["id"]:
            continue
        g = ctx["gof"].get(u["id"]) or {}
        if _cls(g)[1] in KEEP_CLS or u["id"] in ctx["skip"]:
            continue
        if not FL.phalanx(tac, u) and FL.bound(st, E, u["id"], ()):
            ng = {"name": NAME % ("flank", u["id"]), "units": [u["id"]], "task": "attack", "target": eid,
                  "attack_from": "flank", "run": True, "on_target_lost": "halt"}
            _tag_same(ng)
            what = "turns from the front of %s to its flank (%s binds it)" % (eid, keep["id"])
        else:
            to = _stage(E, keep, u, PK, ctx["hold"])
            ng = _mod("twai_cavcycle")._move("BF1 wait", u["id"], to, _p(E), False)
            what = "waits beside the front of %s (%s binds it%s)" % (
                eid, keep["id"], ", a phalanx never walks round" if FL.phalanx(tac, u) else " first")
        _put(tac, groups, ctx["gof"], u["id"], ng, "one front on %s" % eid, now)
        ctx["ordered"].add(u["id"])
        tac.notes[u["id"]] = "BF1: " + what
        _say(tac, m, ("one", u["id"]), "BF1: %s %s" % (u["id"], what))


# ---------------------------------------------------------------- board (CMD1 extension point)
def update(tac, st, board):
    """twai_command.update: board["tasks"] gets one formation task per BF1 case (running and just done)."""
    if not BF1_ON or not isinstance(board, dict):
        return
    try:
        m = tac.__dict__.get("_bf1")
        if not m:
            return
        forms = board.get("formations") if isinstance(board.get("formations"), dict) else None
        tasks = board.setdefault("tasks", [])
        rows = [(c, c["st"]) for c in m["cases"].values()] + [(c, "done") for _t, c in m["done"].values()]
        for c, state in rows:
            tasks.append({"by": "BF1", "formation": _form(forms, c["b"], None) or tac.roles.get(c["b"]) or "",
                          "task": "bind", "enemy": c["e"], "binder": c["b"], "flankers": list(c["f"]),
                          "state": state})
    except Exception as e:  # noqa: BLE001
        try:
            tac.log("BF1 error: board %s" % e)
        except Exception:  # noqa: BLE001
            pass
