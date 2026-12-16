"""twai_cavhold.py - CH1 (owner 22.11., game test 20261122_133832): cavalry stays with the army while outnumbered.

Why: battle 1 MC1 sent A1.4 as cover 185 m ahead of the line, F5 counter-charged, A1.4 met E1.5, E1.6 and E1.1 alone
(90 to 49 men in 24 s). Battle 2 the HC1 hammer and the chaser fight sent A1.4 120 m ahead, three enemy riders joined.
Owner: "It would have been better to stay with the army instead of attacking while outnumbered."

Owner rules (22.11.):
R1. Own cavalry attacks enemy cavalry only with a clear superiority: all own riders together at least CH1_ARMY_R 1.3
    times the free enemy riders, or locally at the clash at least CH1_LOCAL_R 1.5 times. Otherwise it waits
    CH1_WAIT_M 40 m behind the nearest own spear, hoplite or pike unit that is not in contact ("CH1 <id> waits").
R2. Allowed while outnumbered: (a) an enemy rider bound in melee with own foot or an elephant, hit from its flank or
    rear, when no free enemy rider arrives before the impact + CH1_BOUND_S; (b) a routing target when no free enemy
    rider is within CH1_ROUT_M 150 m of it; (c) missile foot without cover (no other enemy fighter within
    CH1_COVER_M) when the escape test against all free riders passes (twai_forecast numbers: impact + FC_FIGHT_S +
    the F5 ride out); (d) local ratio at least 1.5.
R3. A rider in melee against more riders (enemy riders in contact with it, or free within CH1_NEAR_M 40 m, against
    the rider and own riders in that fight: ratio under CH1_BREAK_R 1/1.5, guessed form) breaks off and rides to the
    wait point behind the nearest own spear ("CH1 <id> breaks off", a run move: DG1 repeats it until really free).
    This replaces the F5 / cavalry.3 rule "never turn the back within 40 m" for this case only. Out of melee with a
    free enemy rider within 40 m cavalry.3 stands: CH1 leaves the order alone.
R4. Engine first. A Claude plan task (attack or shoot) on an enemy rider that CH1 holds is refused at take
    (twai_plancheck.refuse) or fails while running (twai_plancheck.failed): PT1 asks Claude again. A held "Plan:"
    group on foot or a held "Claude:" directive is asked once per hold ("Plan task broken: <uid> (cavalry
    outnumbered, ratio x)", PT1's ask).

Sides (unit stats, twai_gangpower.ratio, not cost; secs CH1_WINDOW_S 25 = FC_WINDOW_S).
- Own: riders (not the general's jobs, but he counts) not routing with at least CH1_MEN_MIN 30 % of their men;
  javelin riders with ammunition count at most CH1_JAV_CAP 0.25 (the S6 cap); the general only when the clash lies
  within GN2_RADIUS_M 100 m of his place (twai_genradius.home); elephants only within CH1_ELE_M 60 m of the clash.
- Enemy: free riders (at least 30 % men, not bound in contact with own foot, artillery or elephants; riders fighting
  own riders stay in the cavalry count, guessed reading) including his general.
- Army ratio: all own riders against all free enemy riders. Local ratio: own riders and enemy free riders that reach the
  clash within 25 s (the rider itself always, a rider target always). No enemy rider: no limit.
- Hysteresis: a running go is kept while army or local stays at least CH1_KEEP_R 1.2 (FC_GO_R) and inside
  CH1_COMMIT_M 30 m of its target (guessed); a hold lasts at least CH1_HOLD_S 10 s (guessed).

What it judges (late filter in Tactician.step right after SW1, before ARB0; field only, not the deployment, not
hopeless or endgame): own riders (not the general) out of melee in an attack on an enemy rider (any group: F5 counter,
Hammer chaser, Cover MC1, Relief SU1, F3, FE1, Pursuit, Hunt, Plan, Claude), an attack on foot of a Hammer, Flank,
Plan or Claude group, and any move whose point lies more than CH1_FWD_M 60 m ahead of the line front
(twai_anchorpace.line_ref). SK1 fire attacks of javelin riders with ammunition are left to the game's dodge (MC1 rule
A) unless they are Claude's. Left unchanged: every "Guard general" and "General" group (GE1 to GE5, GN1, GW2), the
escapes (SV1/SV2, "Escape"), exit groups (withdraw, retreat, last stand, SP2's last rider), EL2 and elephant groups,
"DW1 keep away", SW1 groups, emergency claims (ARB1c), withdrawn, retreating and hands-off units.
Hooks: twai_tactics.Tactician.step (2 lines after SW1), twai_plancheck.refuse and failed (1 line each),
twai_plancheck.brief_lines (1 line: CAVALRY BALANCE), twai_mcavcover._order (the cover attack asks cover_held).
"CH1 " in twai_front2.KEEP_PREFIX, twai_pikes.NO_RECRUIT and twai_arbiter.OWNERS (class safety, as SW1).
No import of twai_tactics at load time. Never raises ("CH1 error: ..."). Switch CH1_ON. State tac._ch1.
"""
from twai_unitq import log as _ulog   # P2b T17 M1
import math
import sys

import twai_linekeep as LK
import twai_cavbreak as BK   # BK1: no back turned to a faster rider, no straight re-charge (BK.BK1_ON)

CH1_ON = True              # owner 22.11.: new switches on; False = the engine exactly as before
CH1_ARMY_R = 1.3           # owner R1: all own riders this many times the free enemy riders: free to attack
CH1_LOCAL_R = 1.5          # owner R1 / R2d: ... or locally at the clash this many times
CH1_KEEP_R = 1.2           # owner design (FC_GO_R): a running go is kept while the ratio stays at least this
KU_CH1_ON = True           # KU1 fix 15.12.: the army, local and keep bars and the two latches come from twai_judge (goal, kind); False = the constants
CH1B_ON = True             # CH1b 22.11.: one army ratio per tick, hysteresis, javelin cap only with ammunition
CH1_ARMY_OFF_R = 1.1       # CH1b: once free, the army goes back to hold only below this
CH1_STATE_S = 20           # CH1b: an army state lasts at least this long (s)
CH1_HOLD_S = 10            # guessed: a hold lasts at least this long (hysteresis)
CH1_WINDOW_S = 25.0        # owner design (FC_WINDOW_S): units that reach the clash within this count locally
CH1_MEN_MIN = 0.3          # owner design: riders with less than this share of their men do not count
CH1_JAV_CAP = 0.25         # owner design (S6 cap SV2_ODDS_SHOOT_CAP): a javelin rider with ammunition counts at most
CH1_ELE_M = 60.0           # owner design: own elephants count only this close to the clash
CH1_WAIT_M = 40.0          # owner R1: the wait point lies this far behind the own spear unit
CH1_ATR1_ON = True         # CH1 fix 13.12. (owner, ATR1 in twai_underfire): while the army leaves his missile range
CH1_ATR1_PAD_M = 30.0      # (tac._atr1_away) the wait point lies out of every shooter's range + this (plan R5_PAD_M)
CH1_ENGAGE_M = 40.0        # owner design: engage_within of the wait group
CH1_FWD_M = 60.0           # owner design (MC1_FWD_M): a move this far ahead of the line front is judged
CH1_BOUND_S = 10.0         # owner R2a: no free enemy rider before the impact plus this
CH1_ROUT_M = 150.0         # owner R2b: no free enemy rider this close to a routing target
CH1_NEAR_M = 40.0          # owner R3 / cavalry.3: enemy riders this close count in the melee, no back turned
CH1_BREAK_R = 1.0 / 1.5    # owner R3 (guessed form of "3 riders on it"): break off under this melee ratio
CH1_FLANK_DEG = 60.0       # guessed: flank or rear = the rider outside this half angle of the target's front
CH1_COVER_M = 40.0         # guessed: missile foot is "without cover" when no other enemy fighter is this close
CH1_COMMIT_M = 30.0        # guessed: an allowed charge this close to its target is not called back
CH1_RUN_M = 60.0           # guessed: the wait move runs beyond this distance
CH1_SIDE_M = 20.0          # guessed: lateral spacing of several riders waiting behind one spear unit
CH1_SWITCH_M = 30.0        # guessed: a waiting rider changes its spear unit only for one this much nearer
CH1_BREAK_CAP_S = 30       # guessed (DG1 CAP_S): a break off ends after this
CH1_BREAK_END_M = 20.0     # guessed (DG1 FAR_M): ... or this close to its point once out of contact
CH1_SPEED = 7.0            # guessed: speed (m/s) of a unit without json speed
WAIT = "CH1 %s waits"
BREAK = "CH1 %s breaks off"
EXEMPT = ("Guard general", "General", "Escape", "Elephant", "EL2", "DW1 ", "SW1 ", "CH1 ", "Withdraw", "Retreat",
          "Last stand", "Hopeless", "Rearguard", "Fall back", "CS1 ", "EL3 ",
          "Cav group ", "FORT1 ")   # CS1: the superiority sweep (twai_cavsweep); EL3: elephant backup; CMD4: cavalry group (twai_cmdcav); FORT1: fort riders
FOOT_JUDGED = ("Hammer", "Flank", "Plan:", "Claude:")
CLAUDE = ("Plan:", "Claude:")
NEVER = ("withdraw", "rout", "keep", "release")
MISSILE_FOOT = ("missile_inf", "javelin_inf")
INF = float("inf")


from twai_unitq import mod_get as _mod


from twai_unitq import xz_float as _p


from twai_unitq import dist_pt as _d


from twai_unitq import bearing_deg as _bearing


from twai_unitq import off_deg as _off


def _r(v):
    return "none" if v == INF else "%.2f" % v


from twai_unitq import role_eff as _role


def rider(tac, u):
    """Cavalry, chariots and the mounted general by role or kind; elephants are no riders."""
    try:
        return LK.is_cav_u(tac, u) and tac.db.role_of(u) != "elephant"
    except Exception:  # noqa
        return u.get("kind") == "cav"


from twai_unitq import is_general as _general


def _javelin(tac, u):
    return _role(tac, u) == "missile_cav"


def _share_ok(tac, u):
    try:
        m0 = (getattr(tac, "init_men", None) or {}).get(u["id"], u["men"]) or u["men"] or 1
        return u["men"] >= CH1_MEN_MIN * m0
    except Exception:  # noqa
        return True


from twai_unitq import ammo_spent as _ammo_spent


def _speed(tac, u):
    try:
        v = (tac.db.get(u.get("type")) or {}).get("speed_run")
        return float(v) if v else CH1_SPEED
    except Exception:  # noqa
        return CH1_SPEED


from twai_unitq import contact_m as _contact   # P2b T07 M1


def _touch(u, units):
    try:
        return _mod("twai_noretreat").touching(u, units)
    except Exception:  # noqa
        c = _contact()
        return [e for e in units if _d(_p(u), _p(e)) <= c]


def field(tac, st, deploy_ok=False):
    """Field battle, not a siege, not hopeless, no endgame; the deployment only with deploy_ok (plan intake)."""
    try:
        if not _mod("twai_vilcmd").field(tac) or getattr(tac, "endgame", None):   # VIL3: is_field or a village
            return False
        if deploy_ok:
            return not getattr(tac, "hopeless", False) and bool(_mod("twai_pikepin").field(tac))
        return LK.gate(tac, st)
    except Exception:  # noqa
        return False


# ---------------------------------------------------------------- the two sides
class Ctx:
    """Per call: own and enemy units, free enemy riders, the general's place, the line front, a ratio cache."""

    def __init__(self, tac, st, mem=None, static=False):
        self.tac, self.st, self.now = tac, st, st.get("tick") or 0
        self.static = static   # CS1 fix 15.12.: ratios without the TR1 ground factor and the own break discount
        self.mem = mem if mem is not None else {"u": {}}
        self.by = st.get("by_id") or {u["id"]: u for u in st.get("units") or ()}
        self.own = [u for u in tac.own(st)]
        self.enemy = [u for u in st.get("units") or () if u.get("side") == "E" and u.get("kind") != "ship"
                      and (u.get("men") or 0) > 0 and u.get("visible") is not False]
        self.fight = [e for e in self.enemy if not e.get("routing")]
        self.own_nc = [o for o in self.own if not rider(tac, o)]   # own foot, artillery, elephants
        self.riders = [o for o in self.own if rider(tac, o) and _share_ok(tac, o)]
        self.eles = [o for o in self.own if _role(tac, o) == "elephant"]
        self.free = [e for e in self.fight if rider(tac, e) and _share_ok(tac, e)
                     and (not self.bound(e) or self.frees(e))]   # REPLY1 (a): bound only while his fight lasts
        try:
            self.home = _mod("twai_genradius").home(tac, st)
        except Exception:  # noqa
            self.home = None
        try:
            self.gen_m = float(_mod("twai_genradius").GN2_RADIUS_M)
        except Exception:  # noqa
            self.gen_m = 100.0
        self.fwd, self.lat = LK.axes(tac)
        self.rc, self.slot = {}, {}

    def bound(self, e):
        """Enemy e in melee with own foot, artillery or an elephant (riders fighting own riders stay free)."""
        return bool(_touch(e, self.own_nc))

    def frees(self, e):
        """REPLY1 (a): a bound rider that wins his fight within CH1_WINDOW_S threatens other clashes (he stays a
        bound charge target: bound() unchanged)."""
        RP = _mod("twai_reply")
        return RP.REPLY1_ON and RP.free_at(self.tac, self.st, e, self.own) <= CH1_WINDOW_S

    def eta(self, u, c):
        return max(0.0, _d(_p(u), c) - _contact()) / max(0.5, _speed(self.tac, u))

    def ratio(self, a, e):
        k = (a["id"], e["id"], self.static)
        if k not in self.rc:
            try:
                v = float(_mod("twai_gangpower").ratio(self.tac, a, e, static=True) if self.static
                          else _mod("twai_gangpower").ratio(self.tac, a, e))
            except Exception:  # noqa
                v = max(1, a.get("men") or 0) / float(max(1, e.get("men") or 0))
            self.rc[k] = max(1e-3, v) if v == v else 1.0
        return self.rc[k]

    def value(self, team, enemies):
        """Own team against the enemy group in units of that group (1.0 = even); javelin riders capped."""
        if not enemies:
            return INF
        s, full, fm = 0.0, 0.0, []
        for m in team:
            v = 1.0 / max(1e-6, sum(1.0 / self.ratio(m, f) for f in enemies))
            if _javelin(self.tac, m) and not (CH1B_ON and _ammo_spent(m)):
                v = min(CH1_JAV_CAP, v)
            else:
                full = full + v
                fm.append(m)
            s += v
        return s + full * (_mod("twai_gangpower").flank_u(self.tac, fm, enemies) - 1.0)   # GP2: flank, uncapped members

    def home_of(self, m):
        """GE4 fix 14.12.: the place of the general m (his own line with 2+ generals, else the one home)."""
        try:
            h = _mod("twai_genhome").point(self.tac, self.st, m) if _mod("twai_genhome").GE4_MULTI_ON else None
        except Exception:  # noqa
            h = None
        return h or self.home

    def team(self, c, u=None, local=False, no_general=False):
        out = []
        for m in self.riders:
            if _general(self.tac, m) and no_general:
                continue
            if _general(self.tac, m) and (self.home_of(m) is None or _d(self.home_of(m), c) > self.gen_m):
                continue
            if local and m is not u and self.eta(m, c) > CH1_WINDOW_S:
                continue
            out.append(m)
        out += [el for el in self.eles if _d(_p(el), c) <= CH1_ELE_M]
        if u is not None and local and all(m["id"] != u["id"] for m in out):
            out.append(u)
        return out

    def ref(self):
        """CH1b: the one fixed reference point of the army ratio (the general's home, else the anchor)."""
        return self.home or tuple(self.tac.anchor)

    def army(self, c=None, no_general=False):
        es = self.free + _mod("twai_fullarmy").hidden_riders(   # ARMY1: his hidden riders count (never their spot)
            self.tac, self.st, self.ref(), lambda e: rider(self.tac, e) and _share_ok(self.tac, e), self.free)
        if not CH1B_ON:
            return self.value(self.team(c if c is not None else self.ref()), es)
        return self.value(self.team(self.ref(), no_general=no_general), es)

    def army_tick(self):
        """CH1b: (raw army ratio, state free True/False) once per tick (cache keyed on tick and state dict)."""
        s = self.tac.__dict__.setdefault("_ch1b", {})
        key = (self.now, id(self.st))
        if s.get("key") == key:
            return s["raw"], s["free"]
        raw = self.army()
        old = s.get("free")
        ar, _l, _k, off_r, state_s, _h = bars(self.tac)   # KU1 fix 15.12.: the constants or KU1's bars and latch
        if old is None:
            free = raw >= ar
        elif self.now < s.get("t0", self.now):
            free = raw >= ar      # time went backwards: new battle
        elif self.now - s.get("t0", self.now) < state_s:
            free = old
        elif old:
            free = raw >= off_r
        else:
            free = raw >= ar
        if free != old or "t0" not in s:
            s["t0"] = self.now
            try:
                self.tac.log("CH1b: army cavalry state %s (ratio %s)" % ("free" if free else "hold", _r(raw)))
            except Exception:  # noqa
                pass
        s.update(key=key, raw=raw, free=free)
        return raw, free

    def army_free(self, c=None):
        """True when the army ratio frees the riders (hysteresis with CH1b, else the plain 1.3 test)."""
        if not CH1B_ON:
            return self.army(c) >= bars(self.tac)[0]
        return self.army_tick()[1]

    def local_es(self, c, t=None):
        es = [f for f in self.free if self.eta(f, c) <= CH1_WINDOW_S]
        if t is not None and rider(self.tac, t) and not t.get("routing") and all(f["id"] != t["id"] for f in es):
            es.append(t)
        return es

    def local(self, u, c, t=None):
        return self.value(self.team(c, u, True), self.local_es(c, t))


# ---------------------------------------------------------------- the judge
def _flank(u, t, g):
    if (g or {}).get("attack_from") in ("flank", "rear"):
        return True
    b = t.get("bearing")
    if b is None:
        return True
    return _off(float(b), _bearing(_p(t), _p(u))) >= CH1_FLANK_DEG


def _exception(ctx, u, g, t):
    """Owner R2 a to c for target t: reason text or None."""
    tac = ctx.tac
    others = [f for f in ctx.free if f["id"] != t["id"]]
    if t.get("routing"):
        if all(_d(_p(f), _p(t)) > CH1_ROUT_M for f in others):
            return "routing, no free rider within %d m" % CH1_ROUT_M
        return None
    if rider(tac, t):
        pin = _touch(t, ctx.own_nc)
        if pin and _flank(u, t, g):
            imp = ctx.eta(u, _p(t))
            if all(ctx.eta(f, _p(t)) > imp + CH1_BOUND_S for f in others):
                return "bound with %s, no free rider within %d s" % (pin[0]["id"], CH1_BOUND_S)
        return None
    if _role(tac, t) in MISSILE_FOOT:
        cover = [e for e in ctx.fight if e["id"] != t["id"] and _role(tac, e) not in MISSILE_FOOT + ("artillery",)
                 and _d(_p(e), _p(t)) <= CH1_COVER_M]
        if cover:
            return None
        vu = _speed(tac, u)
        try:
            FC, CC = _mod("twai_forecast"), _mod("twai_cavcycle")
            fight_s, out_m = float(FC.FC_FIGHT_S), float(CC.F5_OUT_M)
        except Exception:  # noqa
            fight_s, out_m = 10.0, 80.0
        t_out = ctx.eta(u, _p(t)) + fight_s + out_m / max(0.5, vu)
        if all(ctx.eta(f, _p(t)) > t_out for f in ctx.free) or all(vu > _speed(tac, f) for f in ctx.free):
            return "missile foot without cover, escape ok"
    return None


def bars(tac, kind="rider_rider"):
    """(army bar, local bar, keep bar, army off bar, army state s, hold s): the CH1 constants, or (KU1 fix 15.12., KU_CH1_ON,
    twai_judge live) T of the goal and kind, T - KU1_HYST for the running go and the army state, the hold latch capped to
    KU1_REJUDGE_S (the army state hold CH1_STATE_S stays: the judgment is made every tick, only the flip waits)."""
    KU = _mod("twai_judge")
    if not KU.is_live(KU_CH1_ON):
        return CH1_ARMY_R, CH1_LOCAL_R, CH1_KEEP_R, CH1_ARMY_OFF_R, CH1_STATE_S, CH1_HOLD_S
    T = KU.threshold(tac, kind)
    return T, T, T - KU.KU1_HYST, T - KU.KU1_HYST, CH1_STATE_S, KU.latch_s(CH1_HOLD_S)   # the 20 s army state hold stays (owner: anti-oscillation)


def judge(ctx, u, g, c, t, key):
    """(go, why, army ratio, local ratio). See the module text (R1, R2, hysteresis). KU1 (13.12.): shadow call
    with the larger of army and local ratio; the exceptions (committed charge, R2) count as the same answer. KU1 fix
    15.12.: live, the bars are KU1's (bars) and the call counts the answer used beside the old start rule."""
    res = _judge(ctx, u, g, c, t, key)
    KU = _mod("twai_judge")
    if KU.KU1_MODE in ("shadow", "live") and t is not None:
        go_, why = res[0], str(res[1])
        by_ratio = why == "not outnumbered" or why.startswith("local ")
        old = (go_ and not by_ratio) or (res[2] or 0.0) >= CH1_ARMY_R or (res[3] or 0.0) >= CH1_LOCAL_R
        KU.record(ctx.tac, ctx.st, "CH1", u, t, "rider_rider" if rider(ctx.tac, t) else KU.kind_of(
            ctx.tac, ctx.st, u, t, False, ctx.own), max(res[2] or 0.0, res[3] or 0.0), go_, old if KU.is_live(KU_CH1_ON)
            else go_, CH1_LOCAL_R, extra=lambda ok: ok or (go_ and not by_ratio), on=KU_CH1_ON)
    return res


def _judge(ctx, u, g, c, t, key):
    rec = ctx.mem["u"].get(u["id"]) or {}
    a = ctx.army_tick()[0] if CH1B_ON else ctx.army(c)
    l_ = ctx.local(u, c, t)
    keep = rec.get("st") == "go" and rec.get("key") == key
    KU = _mod("twai_judge")
    _a, lbar, kbar, _o, _s, hold_s = bars(ctx.tac, "rider_rider" if t is None or rider(ctx.tac, t) else KU.kind_of(
        ctx.tac, ctx.st, u, t, False, ctx.own))   # KU1 fix 15.12.: local, keep bars and the hold latch (the constants off)
    held = rec.get("st") == "hold" and ctx.now - rec.get("t0", ctx.now) < hold_s
    free_a = ctx.army_free(c)
    RP, WP = _mod("twai_reply"), _mod("twai_wingpic")
    pic = WP.read(ctx.tac, ctx.st, u, t) if WP.on() and not _general(ctx.tac, u) else None   # REPLY1 fix 15.12.
    cov = pic is not None and pic[1] == "cover"   # one wing picture: a cover side has its ratio only, no army state,
    hm = RP.REPLY1_ON and str(g.get("name") or "") == "Hammer %s" % u["id"]   # no local exception (decision e)
    ctx.__dict__.setdefault("pic", {}).pop(u["id"], None)   # _wait hands ARB5 this ratio and not the local one
    if pic is not None:   # the picture's ratio for every rider group (a cover side: no army state, no local exception)
        a, ctx.pic[u["id"]] = pic[0], pic[0]
        free_a = free_a and hm if cov else free_a
    if hm:   # REPLY1 (b): a wing hammer by its wing
        a = pic[0] if pic is not None else RP.wing_ratio(ctx.tac, ctx.team(c, u, True, True), ctx.local_es(c, t))   # own
        # riders there (the general keeps his own place: GE4, GN2) against the free enemy riders there
        wr = RP.REPLY1_WING_KEEP_R if keep else 1e9 if cov else RP.REPLY1_WING_R   # a running wing go keeps lower
        if a < wr and (free_a or key[0] == "h"):
            RP.say(ctx.tac, ("ch1", u["id"]), "%s no wing hammer: own riders there %.2f of the free enemy riders "
                   "there (army state %s)" % (u["id"], a, "free" if free_a else "hold"), ctx.now)
        free_a = a >= wr and (free_a or key[0] == "h")   # the arc ("h"): by the wing alone
    lx = 0.0 if cov else l_   # REPLY1 fix: on a cover side the local clash ratio frees nobody
    if free_a or lx >= lbar or (keep and max(a, lx) >= kbar):
        if not held:
            return True, "not outnumbered" if free_a else "local %s" % _r(l_), a, l_
    if keep and t is not None and _d(_p(u), _p(t)) <= CH1_COMMIT_M:
        return True, "committed charge", a, l_
    if t is not None:
        why = _exception(ctx, u, g, t)
        if why:
            return True, why, a, l_
    return False, "cavalry outnumbered", a, l_


def _ahead(ctx, pt):
    ref = None
    try:
        r = _mod("twai_anchorpace").line_ref(ctx.tac, ctx.st)
        ref = r[0] if r else None
    except Exception:  # noqa
        ref = None
    if ref is None:
        ref = LK.dot(tuple(ctx.tac.anchor), ctx.fwd)
    return LK.dot(pt, ctx.fwd) - ref


def _point(st, u, g):
    if g.get("task") == "move":
        for q in g.get("positions") or []:
            if q.get("unit") == u["id"]:
                return (float(q["x"]), float(q["z"]))
        if g.get("to"):
            return (float(g["to"][0]), float(g["to"][1]))
    return _p(u)


def _fire(tac, st, u, g):
    try:
        return bool(_mod("twai_skirmcav").missile_job(u, g, dict(st, pj2_db=getattr(tac, "db", None))))
    except Exception:  # noqa
        return False


def clash(ctx, u, g):
    """(clash point, target or None, key) when CH1 judges u's group g, else None."""
    st, name = ctx.st, str(g.get("name") or "")
    if g.get("task") == "attack":
        t = ctx.by.get(g.get("target") or "")
        if t is None or (t.get("men") or 0) <= 0 or t.get("side") != "E":
            return None
        if not rider(ctx.tac, t) and not name.startswith(FOOT_JUDGED):
            return None
        if not name.startswith(CLAUDE) and _javelin(ctx.tac, u) and _fire(ctx.tac, st, u, g):
            return None   # SK1 fire attack of a javelin rider: the game's dodge (MC1 owner rule A)
        return _p(t), t, ("t", t["id"])
    if g.get("task") == "move":
        pt = _point(st, u, g)
        if _ahead(ctx, pt) > CH1_FWD_M:
            return pt, None, ("p", round(pt[0] / 20.0), round(pt[1] / 20.0))
        if _mod("twai_reply").REPLY1_ON and name == "Hammer %s" % u["id"] and _ahead(ctx, pt) > _ahead(ctx, _p(u)):
            return pt, None, ("h",)   # REPLY1 (b): the arc out (not the way back), one key per unit, by the wing only
    return None


# ---------------------------------------------------------------- groups
def exempt(tac, st, u, g, now):
    name = str(g.get("name") or "")
    uid = u["id"]
    if name.startswith(EXEMPT) or g.get("task") in NEVER:
        return True
    if uid in (getattr(tac, "withdrawn", None) or ()) or uid in (getattr(tac, "hands_off", None) or ()) \
            or uid in (getattr(tac, "retreating", None) or {}):
        return True
    try:
        if _mod("twai_arbiter").owner_of(name)[1] == "exit":
            return True
        cl = _mod("twai_arbclaim").claim_of(tac, uid, now)
        if cl and cl.get("cls") == "emergency":
            return True
    except Exception:  # noqa
        pass
    return False


def spear_at(ctx, u, rec):
    """(wait point, spear unit or None) 40 m behind the nearest own spear, hoplite or pike unit not in contact.
    CH1 fix 13.12.: with tac._atr1_away the point is pushed out of his shooters' range (_out_of_range)."""
    pt, s = _spear_at(ctx, u, rec)
    if CH1_ATR1_ON and getattr(ctx.tac, "_atr1_away", False):
        pt = _out_of_range(ctx, pt)
    return pt, s


def _out_of_range(ctx, pt):
    """CH1 fix 13.12.: pt moved straight away from each shooter (twai_defwait.shooters, the ATR1 keep away's list)
    in whose range + CH1_ATR1_PAD_M it lies. Never raises (an error: pt)."""
    try:
        DW, GF = _mod("twai_defwait"), _mod("twai_genfire")
        p = pt
        for e in DW.shooters(ctx.tac, ctx.st):
            r = GF._reach(ctx.tac, e) + CH1_ATR1_PAD_M
            d = _d(p, _p(e))
            if d < r:
                k = r / max(d, 1.0)
                p = (e["x"] + (p[0] - e["x"]) * k, e["z"] + (p[1] - e["z"]) * k)
        return p
    except Exception as e:  # noqa: BLE001
        return __import__("twai_diag").swallow(getattr(ctx.tac, "log", None), "CH1", e, pt)   # W0


def _spear_at(ctx, u, rec):
    tac = ctx.tac
    foot = [o for o in ctx.own_nc if LK.foot(tac, o) and not o.get("routing") and not _touch(o, ctx.fight)]
    sp = [o for o in foot if LK.spear_type(tac, o)] or foot
    if not sp:
        b = tuple(tac.anchor)
        return (b[0] - ctx.fwd[0] * CH1_WAIT_M, b[1] - ctx.fwd[1] * CH1_WAIT_M), None
    s = min(sp, key=lambda o: (_d(_p(o), _p(u)), o["id"]))
    old = next((o for o in sp if o["id"] == rec.get("sp")), None)
    if old is not None and _d(_p(old), _p(u)) <= _d(_p(s), _p(u)) + CH1_SWITCH_M:
        s = old
    k = ctx.slot.get(s["id"], 0)
    ctx.slot[s["id"]] = k + 1
    side = 0.0 if k == 0 else CH1_SIDE_M * ((k + 1) // 2) * (1 if k % 2 else -1)
    q = _p(s)
    return (q[0] - ctx.fwd[0] * CH1_WAIT_M + ctx.lat[0] * side, q[1] - ctx.fwd[1] * CH1_WAIT_M + ctx.lat[1] * side), s


def _group(ctx, u, pt, brk):
    uid = u["id"]
    f = (pt[0] + ctx.fwd[0] * 100.0, pt[1] + ctx.fwd[1] * 100.0)
    g = {"name": (BREAK if brk else WAIT) % uid, "units": [uid], "task": "move", "to": [pt[0], pt[1]],
         "shape": "free", "positions": [{"unit": uid, "x": pt[0], "z": pt[1]}], "face": [f[0], f[1]],
         "run": True if brk else _d(_p(u), pt) > CH1_RUN_M}
    if not brk:
        g["engage_within_m"] = CH1_ENGAGE_M
    return g


def _say(tac, rec, key, text):
    if rec.get("said") == key:
        return
    rec["said"] = key
    _ulog(tac, text)   # P2b T17 M1


def _ask(tac, st, uid, why):
    try:
        return bool(_mod("twai_plancheck").ask(tac, st, uid, why))
    except Exception:  # noqa
        try:
            tac.ask("Plan task broken: %s (%s)" % (uid, why))
        except Exception:  # noqa
            pass
        return False


def _mem(tac, now):
    m = tac.__dict__.get("_ch1")
    if m is None or (m.get("tick") is not None and now is not None and now < m["tick"]):
        m = tac.__dict__["_ch1"] = {"u": {}, "tick": None}
    return m


def apply(tac, st, groups, foes=None):
    """Tactician.step hook (field, after SW1, before ARB0): CH1 wait and break off groups. Never raises."""
    if not CH1_ON:
        return
    try:
        now = st.get("tick")
        m = _mem(tac, now)
        if not field(tac, st):
            m["u"] = {}
            m["tick"] = now
            return
        _apply(tac, st, groups, Ctx(tac, st, m), m)
        m["tick"] = now
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "CH1", e)


def _melee_ratio(ctx, u, near):
    """(ratio, enemy riders) of the melee of rider u: enemy riders in contact with it or free within CH1_NEAR_M,
    against u and own riders in that fight (in contact with one of them or within CH1_NEAR_M of u)."""
    es = [e for e in near if rider(ctx.tac, e) and not e.get("routing")]
    ids = {e["id"] for e in es}
    es += [f for f in ctx.free if f["id"] not in ids and _d(_p(f), _p(u)) <= CH1_NEAR_M]
    if not es:
        return INF, []
    team = [u] + [o for o in ctx.riders + ctx.eles if o["id"] != u["id"] and (
        _d(_p(o), _p(u)) <= CH1_NEAR_M or _touch(o, es))]
    return ctx.value(team, es), es


def _apply(tac, st, groups, ctx, m):
    now = ctx.now
    ctx.slot = {}
    seen = set()
    for u in ctx.own:
        uid = u["id"]
        if not rider(tac, u) or _general(tac, u):
            continue
        g = next((x for x in groups if uid in (x.get("units") or ())), None)
        if g is None:
            continue
        seen.add(uid)
        rec = m["u"].setdefault(uid, {})
        if exempt(tac, st, u, g, now) or _mod("twai_cmdcav").member(tac, uid, now) \
                or _mod("twai_cs1commit").holds(tac, uid, now):   # CMD4: the cavalry group leads it; CS1 fix: a committed rider
            rec.pop("st", None)
            continue
        new = _unit(ctx, u, g, rec)
        if new is not None:
            at = next((i for i, x in enumerate(groups) if x is g), None)
            LK.put(groups, uid, new, at)
            _mod("twai_arb5rider").offer_ch1(tac, st, u, g, new, rec, ctx.now)   # ARB5 fix 14.12.: the resolver weighs
    for uid in [k for k in m["u"] if k not in seen]:
        m["u"].pop(uid, None)


def _unit(ctx, u, g, rec):
    """The CH1 group for rider u this tick, or None (its group stays)."""
    tac, st, now, uid = ctx.tac, ctx.st, ctx.now, u["id"]
    near = _touch(u, ctx.fight)
    if rec.get("st") == "brk":
        far = all(_d(_p(u), _p(e)) > CH1_NEAR_M for e in ctx.fight if e["id"] in rec.get("es", ()))
        done = now - rec["t0"] >= CH1_BREAK_CAP_S or (not near and (far or _d(_p(u), rec["pt"]) <= CH1_BREAK_END_M))
        if not done and not (BK.BK1_ON and BK.caught(ctx, u, rec)):   # BK1: caught on the run: turn (no_recharge)
            return _group(ctx, u, rec["pt"], True)
        _say(tac, rec, ("free", rec["t0"]), "CH1: %s break off over (%s)" % (
            uid, "%d s" % CH1_BREAK_CAP_S if now - rec["t0"] >= CH1_BREAK_CAP_S else "out of the melee"))
        rec.pop("st", None)
    bk = BK.no_recharge(ctx, u, g, rec, near) if BK.BK1_ON else None   # BK1: no straight re-charge after a break off
    if bk is not None:
        return bk
    if near:   # R3: in melee only the break off; otherwise NR1, F5 and the tactician own the fight
        r, es = _melee_ratio(ctx, u, near)
        if es and r < CH1_BREAK_R:
            bk = BK.check(ctx, u, es, rec) if BK.BK1_ON else None   # BK1: no back turned to a faster rider
            if bk == "keep":
                rec.pop("st", None)
                return None
            pt, s = bk or spear_at(ctx, u, rec)
            rec.update(st="brk", t0=now, pt=pt, es=[e["id"] for e in es], sp=s["id"] if s else None)
            _say(tac, rec, ("brk", now), "CH1: %s breaks off from %s (local %s): back to %s" % (
                uid, ", ".join(e["id"] for e in es), _r(r), s["id"] if s else "the line"))
            LK.note(tac, uid, "CH1: breaks off from %s (outnumbered in the melee)" % es[0]["id"])
            return _group(ctx, u, pt, True)
        rec.pop("st", None)
        return None
    close = [f for f in ctx.free if _d(_p(f), _p(u)) <= CH1_NEAR_M]
    if close:   # cavalry.3: an enemy rider within 40 m, out of melee: no back turned, the order stays
        if rec.get("st") == "hold" or g.get("task") == "attack":
            _say(tac, rec, ("near", close[0]["id"]), "CH1: %s keeps its order: free enemy rider %s within %d m "
                 "(no back turned)" % (uid, close[0]["id"], CH1_NEAR_M))
        rec.pop("st", None)
        return None
    cl = clash(ctx, u, g)
    if cl is None:
        if rec.get("st") == "hold" and now - rec["t0"] < bars(tac)[5]:
            return _wait(ctx, u, g, rec, None, None, None)   # a hold lasts at least CH1_HOLD_S (KU1 live: KU1_REJUDGE_S)
        rec.pop("st", None)
        return None
    c, t, key = cl
    go, why, a, l_ = judge(ctx, u, g, c, t, key)
    if go:
        if why not in ("not outnumbered",) or rec.get("st") == "hold":
            _say(tac, rec, ("go", key, why), "CH1: %s may %s (%s)" % (
                uid, "attack %s" % t["id"] if t is not None else "move ahead", why if why != "not outnumbered"
                else "own riders %s of his" % _r(a)))
        if rec.get("st") != "go" or rec.get("key") != key:
            rec.update(st="go", key=key, t0=now)
        return None
    return _wait(ctx, u, g, rec, key, (a, l_), t if t is not None else c)


def _wait(ctx, u, g, rec, key, rs, at):
    tac, st, now, uid = ctx.tac, ctx.st, ctx.now, u["id"]
    pr = ctx.__dict__.get("pic", {}).get(uid)   # REPLY1 fix 15.12.: a cover side hands ARB5 the picture's ratio only
    _mod("twai_arb5rider").note_ch1(rec, (pr, pr) if pr is not None and rs is not None else rs, key, now)   # ARB5 fix 14.12.
    if rec.get("st") != "hold":
        rec.update(st="hold", t0=now)
    if key is not None:
        rec["key"] = key
    lk = rec.get("key") if (rec.get("key") or ("p",))[0] == "t" else ("p",)   # log key: target, or "a move"
    pt, s = spear_at(ctx, u, rec)
    pt = _mod("twai_reply").hold_point(tac, st, u, pt, ctx.fight, now)   # REPLY1b: hold where SV1 needs no escape
    rec["sp"] = s["id"] if s else None
    if rs is not None:
        a, l_ = rs
        where = at["id"] if isinstance(at, dict) else "(%d, %d)" % (round(at[0]), round(at[1]))
        _say(tac, rec, ("hold", lk, rec["sp"]), "CH1: %s holds (cavalry outnumbered: own riders %s of his, local %s "
             "at %s): waits behind %s" % (uid, _r(a), _r(l_), where, rec["sp"] or "the line"))
        name = str(g.get("name") or "")
        if name.startswith(CLAUDE) and rec.get("asked") != lk:
            rec["asked"] = lk
            what = "plan task" if name.startswith("Plan:") else "directive"
            tac.log("CH1: %s of %s refused (cavalry outnumbered, ratio %s)" % (what, uid, _r(a)))
            _mod("twai_advtell").note(tac, uid, what, g.get("target"), "%s %s%s (cavalry outnumbered, ratio %s: CH1 "
                                      "holds the riders)" % (uid, what, (" on " + g["target"]) if g.get("target")
                                                             else "", _r(a)))   # ADV3
            _ask(tac, st, uid, "cavalry outnumbered, ratio %s" % _r(a))
    LK.note(tac, uid, "CH1: waits behind %s (cavalry outnumbered)" % (rec["sp"] or "the line"))
    return _group(ctx, u, pt, False)


# ---------------------------------------------------------------- hooks of other modules
def _single(tac, st, u, x, kind="attack"):
    """(held, army ratio) for rider u on target x outside the late filter (plan intake and check, MC1 cover)."""
    if x is None or not rider(tac, u) or _general(tac, u) or not rider(tac, x):
        return False, None
    ctx = Ctx(tac, st, tac.__dict__.get("_ch1"))
    if _touch(u, ctx.fight) or any(_d(_p(f), _p(u)) <= CH1_NEAR_M for f in ctx.free):
        return False, None   # in melee (R3) or an enemy rider within 40 m (cavalry.3): not judged here
    go, why, a, l_ = judge(ctx, u, {"task": "attack", "target": x["id"]}, _p(x), x, ("t", x["id"]))
    return not go, a


def refuse(tac, st, u, x):
    """twai_plancheck.refuse top (plan intake, also in the deployment): reason text when CH1 refuses the task of
    rider u on the enemy rider x, else None. Never raises."""
    if not CH1_ON:
        return None
    try:
        if not field(tac, st, deploy_ok=True):
            return None
        held, a = _single(tac, st, u, x)
        if not held:
            return None
        tac.log("CH1: plan task of %s refused (cavalry outnumbered, ratio %s)" % (u["id"], _r(a)))
        return "cavalry outnumbered (ratio %s)" % _r(a)
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "CH1", e)
        return None


def task_failed(tac, st, u, t, x):
    """twai_plancheck.failed hook: reason text when a running attack or shoot task of rider u on the enemy rider x is
    held by CH1 (PT1 ends it and asks Claude), else None. Never raises."""
    if not CH1_ON or x is None or (t or {}).get("kind") not in ("attack", "shoot"):
        return None
    try:
        if not field(tac, st):
            return None
        held, a = _single(tac, st, u, x)
        if not held:
            return None
        tac.log("CH1: plan task of %s refused (cavalry outnumbered, ratio %s)" % (u["id"], _r(a)))
        return "cavalry outnumbered (ratio %s)" % _r(a)
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "CH1", e)
        return None


def cover_held(tac, st, cid, e):
    """twai_mcavcover._order: True when CH1 holds the MC1 cover cid back from attacking the enemy rider e."""
    if not CH1_ON or e is None:
        return False
    try:
        c = (st.get("by_id") or {}).get(cid)
        if c is None or not field(tac, st):
            return False
        return bool(_single(tac, st, c, e)[0])
    except Exception as ex:  # noqa: BLE001
        LK.err(tac, "CH1", ex)
        return False


def brief_lines(tac, st):
    """Briefing (twai_plancheck.brief_lines): CAVALRY BALANCE, field only."""
    if not CH1_ON:
        return []
    try:
        if not field(tac, st, deploy_ok=True):
            return []
        ctx = Ctx(tac, st, tac.__dict__.get("_ch1"))
        if not ctx.free:
            return ["CAVALRY BALANCE: no free enemy riders (CH1 holds the cavalry under %.1f)" % bars(tac)[0]]
        c = ctx.home or tuple(tac.anchor)
        return ["CAVALRY BALANCE: own riders %s of his (CH1 holds the cavalry under %.1f)" % (
            _r(ctx.army_tick()[0] if CH1B_ON else ctx.army(c)), bars(tac)[0])]
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "CH1", e)
        return []


def army_ratio(tac, st):
    """CH1b public: the army cavalry ratio of this tick (all own riders with the general, one fixed reference, cached
    per tick), INF without free enemy riders. Never raises (1.0 on an error). Used by CS1."""
    try:
        return Ctx(tac, st, tac.__dict__.get("_ch1")).army_tick()[0] if CH1B_ON else (lambda x: x.army(x.ref()))(Ctx(tac, st))
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "CH1b", e)
        return 1.0


def army_ratio_static(tac, st, no_general=False):
    """CS1 fix 15.12.: the standing army cavalry ratio (twai_gangpower.ratio static=True: no TR1 height or ground factor,
    no own H1 break discount) for ENDING a running sweep. No CH1b state, no cache, no log. INF without free enemy
    riders. Never raises (1.0 on an error)."""
    try:
        return Ctx(tac, st, tac.__dict__.get("_ch1"), static=True).army(None, no_general=no_general)
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "CH1b", e)
        return 1.0


def army_ratio_without_general(tac, st):
    """CH1b public: the same formula with the general left out (CS1: superiority 2.0 without him, 2.5 with him)."""
    try:
        return Ctx(tac, st, tac.__dict__.get("_ch1")).army(None, no_general=True)
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "CH1b", e)
        return 1.0
