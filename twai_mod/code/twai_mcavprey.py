"""twai_mcavprey.py - MCP1 (owner rule 20.12., approved matrix; player report: "javelin cavalry was constantly going
for my horse archers and instantly retreating, they did nothing until they were dead"): which enemy missile rider M
(role missile_cav: horse archers, javelin riders) an own rider R chases in the hammer's pre-contact missile hunt
(Tactician.hammer_groups, group "Hunt <uid>").

Why: the hunt took any enemy missile unit within 220 m of the hammer's WAIT POINT, with no speed check. His horse
archers kite back past 220 m, the prey list empties, R rides back to its wait, M comes again: ping-pong until R dies.
In the wait group R is no contact task, so MD1 avoids the duel and bans M, but the hunt never read that ban.

One decision per (R, M), `decide` (pure: the hunt stays the only writer, no new order source):
1. R faster (speed_run at least MCP_FAST_MPS more) and stronger in melee (local value >= the KU1 rider bar) -> chase,
   melee (the old contact hunt).
2. R faster and stronger at range (R shoots as far as M, or MD1's forecast favours R) and MD1 would not avoid the
   duel -> chase, fire attack (keep_range_m: skirmish on, MD1 judges the duel).
3. Otherwise (R slower, or faster but stronger in neither): only when M is pinned (in melee with own units, or within
   MCP_PIN_NEAR_M of his melee foot that own units fight) AND own support (pack member, melee unit, a rider latched
   on M) reaches M not later than R and not later than his support, and the local value reaches the bar -> melee.
4. R slower, R shoots and M out-ranges R (M has ammunition and shoots farther) -> never (MCP_R4_PIN off: no pinned
   exception). A pure melee R (no missiles) is no missile duel: it goes to rule 3.
5. Both sides' support counts: his free riders, melee foot and elephants that reach M within CH1_WINDOW_S of R count
   in the value; when his first support reaches M before R and before own support, R does not go in.
Local value: R and own support arriving within CH1_WINDOW_S of R against M and his support (twai_cavhold Ctx ratio,
harmonic sum as Ctx.value, without its javelin cap: rule 1 asks the melee strength of the javelin rider itself).
Arrival: own units Ctx.eta (run speed), his units twai_cspack.hit_s (run, charge speed on the last stretch); pack
members from twai_cspack.held_ids. Leash: M at most MCP_LEASH_M from R (relative to R, not to the wait point).
A rejected M, an M that MD1 banned for R (lost or avoided duel) and an M lost by the leash are excluded for MCP_EXCL_S:
R takes other prey or keeps its wait. A chase is latched until M dies, routs, breaks the leash or (fire) MD1 bans it.
Prey that is no missile rider, and a hammer that is no rider (elephant), keep the old rule (nearest). Never raises into the caller: an error gives the old pick.
Log lines start with "MCP1:". State tac._mcp1. MCP_* values are guessed unless marked.
"""
import twai_cavhold as CH
import twai_cspack as CSP
import twai_missileduel as MD
from twai_unitq import dist_pt as _d
from twai_unitq import enemy_range as _erng
from twai_unitq import has_ammo as _has_ammo
from twai_unitq import log as _ulog
from twai_unitq import mem_get as _mem_get
from twai_unitq import mod_get as _mod
from twai_unitq import xz_float as _p

MCP1_ON = True             # MCP1 (owner rule 20.12.): the missile rider matrix in the hammer hunt (False = as before)

MCP_FAST_MPS = 0.5         # guessed (owner: "margin about 0.5 m/s"): R is faster when its run speed beats M's by this
MCP_LEASH_M = 400.0        # guessed (owner: "max chase distance about 400 m"): M at most this far from R
MCP_EXCL_S = 30            # guessed (owner: "e.g. 30 s", as MD_BAN_S): a rejected or lost M is excluded this long
MCP_PIN_NEAR_M = 40.0      # guessed: M this close to his melee foot that fights own units is pinned
MCP_KEEP_F = 0.9           # guessed: the fire attack (rule 2) keeps this share of R's range ...
MCP_KEEP_MIN_M = 40.0      # guessed: ... at least this many metres
MCP_STALE_S = 3            # a latch not renewed this long is dropped (R left the hunt)
MCP_R4_PIN = False         # open owner question: True lets rule 3 (pinned + support) override rule 4
MCP_SPEAR_M = 60.0         # = the hunt's own spear check in Tactician.hammer_groups (a latched M near his spears drops)
PREY_ROLE = "missile_cav"
OWN_SUP_ROLES = ("melee_inf", "spear_inf", "pike_inf", "shock_cav", "melee_cav", "general", "chariot", "elephant")
HIS_SUP_ROLES = OWN_SUP_ROLES + ("missile_cav",)
FOOT_ROLES = ("melee_inf", "spear_inf", "pike_inf")


def _mem(tac):
    return _mem_get(tac, "_mcp1", lambda: {"latch": {}, "excl": {}, "said": {}, "ctx": None, "ctx_t": None,
                                           "err": False})


def _role(tac, u):
    try:
        return tac.db.role_of(u)
    except Exception:  # noqa: BLE001
        return None


def _speed(tac, u):
    """(run speed m/s, known): the unit json speed_run, else CH1_SPEED (guessed fallback, flagged)."""
    try:
        v = (tac.db.get(u.get("type")) or {}).get("speed_run")
    except Exception:  # noqa: BLE001
        v = None
    return (float(v), True) if v else (float(CH.CH1_SPEED), False)


def _range(tac, u):
    """Missile range while u has ammunition, else 0."""
    try:
        return float(_erng(tac, u) or 0.0) if _has_ammo(u) else 0.0
    except Exception:  # noqa: BLE001
        return 0.0


def _alive(u):
    return u is not None and (u.get("men") or 0) > 0 and not u.get("routing")


def _now(tac, st):
    return st.get("tick") if st.get("tick") is not None else (getattr(tac, "tick", 0) or 0)


def _ctx(tac, st, now):
    m = _mem(tac)
    if m["ctx"] is None or m["ctx_t"] != now or m["ctx"].st is not st:
        m["ctx"], m["ctx_t"] = CH.Ctx(tac, st), now   # once per tick (ratio cache shared by all riders)
    return m["ctx"]


def _ratio(ctx, a, e):
    return ctx.ratio(a, e)


def value(ctx, team, his):
    """Own team against his group in units of that group (harmonic sum as twai_cavhold Ctx.value, no javelin cap)."""
    if not his:
        return float("inf")
    return sum(1.0 / max(1e-6, sum(1.0 / max(1e-3, _ratio(ctx, a, f)) for f in his)) for a in team)


def _touch(u, units):
    try:
        return _mod("twai_noretreat").touching(u, units)
    except Exception:  # noqa: BLE001
        c = CH._contact()
        return [x for x in units if _d(_p(u), _p(x)) <= c]


def pinned(tac, st, e, own, his):
    """Reason when his missile rider e cannot kite: in melee with own units, or beside his melee foot in melee with
    own units; else None."""
    if _touch(e, own):
        return "in melee with own units"
    for x in his:
        if x["id"] != e["id"] and _role(tac, x) in FOOT_ROLES and _d(_p(x), _p(e)) <= MCP_PIN_NEAR_M and _touch(x, own):
            return "beside his foot %s in melee" % x["id"]
    return None


def arrivals(tac, st, u, e, foes, ctx):
    """(t_r, own support [(unit, s)], his support [(unit, s)]): R's ride to M, own units that reach M within
    CH1_WINDOW_S of R (melee units, pack members, riders latched on M, units already in melee with M) and his free
    support that reaches M in the same window (riders, melee foot, elephants not in melee with own units)."""
    pe, own = _p(e), [x for x in tac.own(st) if _alive(x)]
    t_r, win = ctx.eta(u, pe), CH.CH1_WINDOW_S
    pack, latch = CSP.held_ids(tac), _mem(tac)["latch"]
    ours = []
    for x in own:
        if x["id"] == u["id"]:
            continue
        if _touch(x, [e]):
            ours.append((x, 0.0))
            continue
        lt = latch.get(x["id"])
        if not (_role(tac, x) in OWN_SUP_ROLES or x["id"] in pack or (lt and lt["e"] == e["id"])) or _touch(x, foes):
            continue
        s = ctx.eta(x, pe)
        if s <= t_r + win:
            ours.append((x, s))
    his = []
    for f in foes:
        if f["id"] == e["id"] or not _alive(f) or _role(tac, f) not in HIS_SUP_ROLES or _touch(f, own):
            continue
        s = CSP.hit_s(tac, f, pe)
        if s <= t_r + win:
            his.append((f, s))
    return t_r, ours, his


def _excluded(m, uid, eid, now):
    until = (m["excl"].get(uid) or {}).get(eid)
    return until is not None and until > now


def _md1_banned(tac, uid, eid, now):
    try:
        return ((MD._mem(tac)["ban"]).get(uid) or {}).get(eid, -1) >= now
    except Exception:  # noqa: BLE001
        return False


def _duel_ok(tac, st, u, e, foes, rr, re_):
    """Rule 2: R shoots as far as M or MD1's forecast favours R, and MD1's forecast would not avoid the duel."""
    if rr <= 0:
        return False, "no missiles"
    own, their = 0.0, 1.0
    if MD.MD1_ON:
        try:
            own, their = MD.forecast(tac, u, [u] + MD.partners(tac, st, u, [e], foes), [e])
        except Exception:  # noqa: BLE001
            own, their = 0.0, 1.0
        if MD.MD_FC_ON and own >= MD.MD_FC_R * max(their, 1e-9):
            return False, "MD1 forecast avoids the duel (%.1f x)" % (own / max(their, 1e-9))
    if rr >= re_ or own <= their:
        return True, "range %.0f m against %.0f m, forecast %.2f x" % (rr, re_, own / max(their, 1e-9))
    return False, "out-ranged (%.0f m against %.0f m), forecast %.2f x" % (rr, re_, own / max(their, 1e-9))


def decide(tac, st, u, e, foes, now=None):
    """(mode, rule, why) for own rider u against his missile rider e: mode "melee" or "fire" (chase), None (do not)."""
    now = _now(tac, st) if now is None else now
    ctx = _ctx(tac, st, now)
    (vr, kr), (ve, ke) = _speed(tac, u), _speed(tac, e)
    rr, re_ = _range(tac, u), _range(tac, e)
    faster = vr >= ve + MCP_FAST_MPS
    sp = "speed %.1f against %.1f m/s%s" % (vr, ve, "" if kr and ke else " (speed unknown: %.1f guessed)" % CH.CH1_SPEED)
    t_r, ours, his = arrivals(tac, st, u, e, foes, ctx)
    val = value(ctx, [u] + [x for x, _s in ours], [e] + [f for f, _s in his])
    bar = float(CH.bars(tac, "rider_rider")[1])
    our1 = min([s for _x, s in ours] or [float("inf")])
    his1 = min([s for _f, s in his] or [float("inf")])
    vt = "value %.2f (bar %.2f, %d own support, %d his)" % (val, bar, len(ours), len(his))
    if his1 < t_r and his1 < our1:
        return None, 5, "his support reaches it in %.0f s, before R (%.0f s) and own support; %s" % (his1, t_r, vt)
    if faster:
        if val >= bar:
            return "melee", 1, "faster, stronger in melee; %s, %s" % (sp, vt)
        ok, dw = _duel_ok(tac, st, u, e, foes, rr, re_)
        if ok:
            return "fire", 2, "faster, stronger at range (%s); %s" % (dw, sp)
    elif 0 < rr < re_ and not MCP_R4_PIN:   # rule 4 for a shooting R; a pure melee R goes to rule 3 (pinned + support)
        return None, 4, "slower and out-ranged (%.0f m against %.0f m); %s" % (re_, rr, sp)
    pin = pinned(tac, st, e, [x for x in tac.own(st) if _alive(x)], foes)
    if pin and our1 <= t_r and our1 <= his1 and val >= bar:
        return "melee", 3, "pinned (%s), own support in %.0f s; %s, %s" % (pin, our1, sp, vt)
    return None, 3, "%s, %s; %s, %s" % ("faster but stronger in neither" if faster else "slower",
                                         ("pinned but support late or too weak (%s)" % pin) if pin else "not pinned",
                                         sp, vt)


def _say(tac, uid, eid, key, text):
    m = _mem(tac)
    if m["said"].get((uid, eid)) != key:
        m["said"][(uid, eid)] = key
        _ulog(tac, "MCP1: %s on %s: %s" % (uid, eid, text))


def _exclude(tac, uid, eid, now, why):
    m = _mem(tac)
    m["excl"].setdefault(uid, {})[eid] = now + MCP_EXCL_S
    m["latch"].pop(uid, None) if (m["latch"].get(uid) or {}).get("e") == eid else None
    _say(tac, uid, eid, ("excl", why[:12]), "%s: excluded %d s, takes other prey or keeps its wait" % (why, MCP_EXCL_S))


def _is_prey(tac, e):
    return _role(tac, e) == PREY_ROLE


def _spear_near(tac, e, foes):
    T = _mod("twai_tactics")
    try:
        return any(T.is_spear(tac.db.get(x["type"]), tac.db.role_of(x)) and _d(_p(x), _p(e)) < MCP_SPEAR_M
                   for x in foes)
    except Exception:  # noqa: BLE001
        return False


def prey(tac, st, units, prey_list, foes):
    """Hook before PIKE1 in the hunt: the old prey plus each missile rider latched by one of the hammer riders while
    it stays within MCP_LEASH_M of that rider (the leash is on R, not on the wait point). Never raises."""
    try:
        m, now = _mem(tac), _now(tac, st)
        by, out = st.get("by_id") or {}, list(prey_list)
        ids = {e["id"] for e in out}
        for u in units:
            lt = m["latch"].get(u["id"])
            if not lt or now - lt["t"] > MCP_STALE_S or lt["e"] in ids:
                continue
            e = by.get(lt["e"])
            if _alive(e) and _d(_p(u), _p(e)) > MCP_LEASH_M:
                _exclude(tac, u["id"], e["id"], now, "leash broken (%.0f m > %.0f m)" % (_d(_p(u), _p(e)), MCP_LEASH_M))
            elif _alive(e) and not _spear_near(tac, e, foes):
                out.append(e)
                ids.add(e["id"])
        return out
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return prey_list


def _err(tac, ex):
    m = _mem(tac)
    if not m["err"]:
        m["err"] = True
        _ulog(tac, "MCP1 error (old hunt rule): %r" % (ex,))


def _keep_m(tac, u):
    return round(max(MCP_KEEP_MIN_M, MCP_KEEP_F * _range(tac, u)))


def _latched(tac, st, u, e, now):
    """(mode or None, why) of a running chase of u on e: kept, or ended (leash, MD1 ban, gone) with an exclusion."""
    m, uid = _mem(tac), u["id"]
    lt = m["latch"].get(uid)
    if not lt or lt["e"] != e["id"] or now - lt["t"] > MCP_STALE_S:
        return None, None
    if _d(_p(u), _p(e)) > MCP_LEASH_M:
        _exclude(tac, uid, e["id"], now, "leash broken (%.0f m > %.0f m)" % (_d(_p(u), _p(e)), MCP_LEASH_M))
        return None, "ended"
    if lt["mode"] == "fire" and _md1_banned(tac, uid, e["id"], now):
        _exclude(tac, uid, e["id"], now, "MD1 gave up the duel")
        return None, "ended"
    lt["t"] = now
    return lt["mode"], "latched"


def pick(tac, st, u, prey_list, foes):
    """(target, keep_range_m or None) for hammer rider u: the nearest prey it may take; a missile rider only by the
    matrix (decide), within MCP_LEASH_M of u and not excluded. (None, None): no prey, u keeps its wait. Never raises:
    an error gives the old pick (nearest prey)."""
    try:
        m, now, uid = _mem(tac), _now(tac, st), u["id"]
        if not CH.rider(tac, u):   # an elephant or foot in the hammer role: the old rule (the matrix is for riders)
            return min(prey_list, key=lambda x: _d(_p(x), _p(u))), None
        for e in sorted(prey_list, key=lambda x: _d(_p(x), _p(u))):
            if not _is_prey(tac, e):
                return e, None   # no missile rider: the old rule
            mode, how = _latched(tac, st, u, e, now)
            if how == "ended":
                continue
            if mode is None:
                if _d(_p(u), _p(e)) > MCP_LEASH_M:
                    continue
                if _md1_banned(tac, uid, e["id"], now):
                    _exclude(tac, uid, e["id"], now, "MD1 banned it (lost or avoided duel)")
                    continue
                if _excluded(m, uid, e["id"], now) and not pinned(tac, st, e, [x for x in tac.own(st) if _alive(x)],
                                                                  foes):
                    continue
                mode, rule, why = decide(tac, st, u, e, foes, now)
                if mode is None:
                    _exclude(tac, uid, e["id"], now, "rule %d: %s" % (rule, why))
                    continue
                m["latch"][uid] = {"e": e["id"], "mode": mode, "t": now}
                _say(tac, uid, e["id"], ("go", mode), "rule %d, chases (%s): %s" % (rule, mode, why))
            return e, (_keep_m(tac, u) if mode == "fire" else None)
        m["latch"].pop(uid, None)
        return None, None
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return min(prey_list, key=lambda x: _d(_p(x), _p(u))), None
