"""twai_skirmcav.py - SK1 (owner 18.11., game test 20261118_080532, Befund cav point 1): missile cavalry uses the game's
skirmish mode and ONE fire attack instead of many executor move orders.

Before: javelin cavalry with a shoot job got a new order nearly every tick (exec kiting reflex and Z15b catcher, PA1
detours, PJ2 retargets, the 8 s stuck resend), so it ran more than it threw.
Now, in field battles only (the tactician's field branch sets st["pa1_field"]; sieges and the deployment untouched):
- A unit qualifies when it is cavalry (not the general) with ammunition > 0 and a missile range (state "range", else the
  unit data via twai_pilanow.rng), and its group is an attack in fire mode: keep_range_m set (shoot task, PT1, hammer
  missile cav), or json role missile_cav in an attack that PJ1 throws (no melee flag, no attack_from, not an SP1 charge).
  R2 hopeless groups ("Hopeless cav ...") keep their own logic.
- Tick 1: the line `o=ID,skirmish,1` (bridge change_behaviour_active, only when the bridge reports cap "skirmish").
  Tick 2: one attack `("attack", target, "fire")`. Afterwards ("keep",): no line at all, so neither the kiting reflex,
  PA1, PJ2, the stuck resend nor the Commander's kick re-sends anything while the game skirmishes.
- Re-arm (one new fire attack): the target is dead, routing or unseen; the group's target id changed (a new task); or
  the unit stood still for SK1_STILL_S seconds with no enemy within its missile range. Target: the group's target when
  it is valid, else the nearest from the executor's retarget pool (SP1 / PK1 fronts left out), as the old code does.
- Ammunition spent or a charge (melee flag, attack_from, SP1 charge): `o=ID,skirmish,0` at once and the normal code
  again. Any other loss of the missile job: off after SK1_LOSE_S seconds (no on/off flicker).
- SV1 (twai_skirmevade, owner 19.11.): a rider in st["sv1_skirm"] (ammunition, no charge) keeps the skirmish mode on
  without a missile job (or gets it on), state "sv", and the normal code gives its orders. active() is False for it.
- release(tac, uid): skirmish off and the unit free (for a later melee hammer charge) until its missile job ends once.
  active(tac, uid): True while SK1 has the unit in skirmish mode.
Hooks: twai_exec (import, Executor.__init__ object, Executor.step before unit_order, order_lines end for the lines).
This module imports neither twai_exec nor twai_tactics. Never raises.
"""
import math
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed

import twai_pikes as PK
import twai_pilanow as PN
import twai_spearguard as SPG
import twai_throwfirst as TF

SK1_ON = True             # SK1 (owner 18.11.): missile cavalry skirmishes with one fire attack (False = as before SK1)

SK1_STILL_S = 8           # stood still this long (as twai_exec STUCK_TICKS) with no enemy in range: a new fire attack
SK1_STILL_M = 3.0         # moved less than this since the last tick (and not "moving"): stands
SK1_LOSE_S = 3            # missile job gone this long (not a charge, not out of ammo): skirmish off, normal code again
SK1_ROLE = "missile_cav"  # json role that throws in an attack without keep_range_m (PJ1 fire mode)
HOPELESS_PREFIX = "Hopeless cav"   # R2 (twai_hopeless_cav) groups keep their own skirmish logic

_cur = None               # the SkirmCav of the running executor (release / active from the tactician side)


def _mt():
    return __import__("twai_missiletarget")   # MTP1: his general a little in the fallback pick


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _p(u):
    return (u["x"], u["z"])


def _ammo(u):
    try:
        return float(u.get("ammo"))
    except (TypeError, ValueError):
        return None


def _role(u, st):
    db = (st or {}).get("pj2_db")   # the tactician's unit data (twai_pilanow.mark), None when unknown
    try:
        return db.role_of(u) if db is not None else None
    except Exception:  # noqa: BLE001
        return None


def _foe_ok(e):
    return e is not None and e.get("side") == "E" and (e.get("men") or 0) > 0 and not e.get("routing") \
        and e.get("visible") is not False and e.get("kind") != "ship"


def charging(u, g):
    """The group is a melee charge for this rider: skirmish off at once."""
    g = g or {}
    return g.get("task") == "attack" and bool(g.get("melee") or g.get("attack_from") or (SPG.SP1_ON and SPG.charge(u, g)))


def missile_job(u, g, st):
    """True when unit u in group g is missile cavalry with ammunition on a fire-mode attack (see the module text)."""
    g = g or {}
    if u.get("kind") != "cav" or u.get("general") or g.get("task") != "attack":
        return False
    if str(g.get("name") or "").startswith(HOPELESS_PREFIX) or charging(u, g):
        return False
    a = _ammo(u)
    if a is None or a <= 0 or not PN.rng(u, st):
        return False
    if g.get("keep_range_m"):
        return True
    return TF.PJ1_ON and _role(u, st) == SK1_ROLE


def foot_job(u, g, st):
    """SK2: missile foot in st["sk2_skirm"] (twai_skirmfoot) with ammunition and no charge: an SK1 job like a rider's."""
    if u.get("kind") == "cav" or u.get("id") not in (st.get("sk2_skirm") or ()):
        return False
    a = _ammo(u)
    return a is not None and a > 0 and not charging(u, g)


class SkirmCav:
    """Per executor (one per battle): units in skirmish mode, their fire target and the pending bridge lines."""

    def __init__(self):
        global _cur
        _cur = self
        self.on = {}       # uid -> {"tgt", "gtgt", "still", "p", "lose", "armed"}
        self.free = set()  # released by release(): left to the normal code until the missile job ends once
        self.out = []      # pending lines o=ID,skirmish,1|0
        self.log = None    # callable(text) or None (the executor's PJ2 log, set by twai_pilanow.mark)

    def _say(self, text, ex=None):
        f = self.log or getattr(getattr(ex, "pj2", None), "log", None)
        if f is not None:
            try:
                f(text)
            except Exception:  # noqa: BLE001
                pass

    def off(self, uid, why, ex=None):
        """Skirmish off for uid (line queued), state dropped."""
        if self.on.pop(uid, None) is not None:
            self.out.append("o=%s,skirmish,0" % uid)
            self._say("SK1: %s skirmish off (%s), back to the normal orders" % (uid, why), ex)

    def order(self, ex, u, m, foes, st):
        """Executor.step before unit_order: an order tuple while SK1 has the unit, else None (normal code)."""
        try:
            return self._order(ex, u, m, foes, st)
        except Exception as e:  # noqa: BLE001
            if not getattr(self, "_err", False):
                self._err = True
                self._say("SK1: error %s, unit orders unchanged" % e, ex)
            return None

    def _order(self, ex, u, m, foes, st):
        uid, now = u["id"], st.get("tick") or 0
        if not st.get("pa1_field") or st.get("phase") == "deploy":
            return None   # field battles only (sieges and the deployment as before)
        if uid in (st.get("sv2_contact") or ()):   # SV2 (twai_skirmintent): a contact task, skirmish off at once
            self.off(uid, "contact task", ex)
            return None
        g = (m or {}).get("group") or {}
        foot = foot_job(u, g, st)   # SK2 (twai_skirmfoot): missile foot the tactician lets skirmish
        job = foot or missile_job(u, g, st)
        if uid in self.free:
            if not job:
                self.free.discard(uid)
            return None
        s = self.on.get(uid)
        keep = uid in (st.get("sv1_skirm") or ())   # SV1 (twai_skirmevade): a rider with ammunition, no charge
        if not job:
            if s is not None:
                a = _ammo(u)
                if a is not None and a <= 0:
                    self.off(uid, "ammunition spent", ex)
                elif s.get("foot"):
                    self.off(uid, "SK2 condition gone", ex)   # SK2: off at once, CMD7b takes the unit back
                elif str(g.get("name") or "").startswith(HOPELESS_PREFIX):
                    self.on.pop(uid, None)   # R2 keeps the skirmish mode on (its own line): no off line
                elif charging(u, g):
                    self.off(uid, "the group charges", ex)
                elif keep:
                    s.update(lose=0, armed=False, sv=True)   # SV1: stays on, the normal code gives the orders
                else:
                    s["lose"] += SPD.dt(None, now)   # SPD1: game seconds, not Python steps
                    if s["lose"] >= SK1_LOSE_S:
                        self.off(uid, "no missile task", ex)
            elif keep and "skirmish" in (st.get("caps") or ()) and not charging(u, g):
                self.on[uid] = {"tgt": None, "gtgt": None, "still": now, "p": _p(u), "lose": 0, "armed": False,
                                "sv": True}
                self.out.append("o=%s,skirmish,1" % uid)
                self._say("SV1: %s skirmish on (missile cavalry with ammunition, no charge)" % uid, ex)
            return None
        if s is None:
            if "skirmish" not in (st.get("caps") or ()):
                return None   # the bridge cannot skirmish: the old orders
            s = self.on[uid] = {"tgt": None, "gtgt": None, "still": now, "p": _p(u), "lose": 0, "armed": False,
                                "foot": foot}
            self.out.append("o=%s,skirmish,1" % uid)
            self._say("SK1: %s skirmish on (game skirmish mode), one fire attack follows" % uid, ex)
            ex.status[uid] = "SK1: skirmish mode on"
            return ("keep",)   # the fire attack goes out next tick, after the skirmish line
        s["lose"], s["sv"] = 0, False
        here = _p(u)
        if u.get("moving") or _d(here, s["p"]) > SK1_STILL_M:
            s["still"] = now
        s["p"] = here
        by = st.get("by_id") or {}
        t = by.get(s["tgt"] or "")
        gt = (m or {}).get("target") or g.get("target")
        why = None
        if not s["armed"]:
            why = "first"
        elif not _foe_ok(t):
            why = "target gone"
        elif gt != s["gtgt"] and _foe_ok(by.get(gt or "")):
            why = "new task target %s" % gt
        elif now - s["still"] >= SK1_STILL_S and not self.in_range(u, foes, st):
            why = "stood %d s, no enemy in range" % (now - s["still"])
        if why is None:
            ex.status[uid] = "SK1: skirmishes against %s (no new order)" % s["tgt"]
            return ("keep",)
        t = self.target(u, m, g, foes, st)
        if t is None:
            s["armed"] = False
            return None   # nothing to shoot at: the normal code (it halts)
        s.update(tgt=t["id"], gtgt=gt, still=now, armed=True)
        self._say("SK1: %s fire attack on %s (%s)" % (uid, t["id"], why), ex)
        ex.status[uid] = "SK1: skirmishes, fire attack on %s" % t["id"]
        if m is not None:
            m["retreat"] = False
        return ("attack", t["id"], "fire")

    @staticmethod
    def in_range(u, foes, st):
        r = PN.rng(u, st)
        return bool(r) and any(_d(_p(u), _p(e)) <= r for e in foes or () if _foe_ok(e))

    @staticmethod
    def target(u, m, g, foes, st):
        """The group's target when valid, else the nearest of the executor's retarget pool (on_target_lost nearest)."""
        by = st.get("by_id") or {}
        for k in ((m or {}).get("target"), g.get("target")):
            e = by.get(k or "")
            if _foe_ok(e):
                return e
        if g.get("on_target_lost") != "nearest" and u.get("id") not in (st.get("sk2_skirm") or ()):
            return None   # SK2 foot: CMD7b and MS1 moves carry no target, the nearest is its fire target
        live = [e for e in foes or () if _foe_ok(e)]
        pool = PK.no_front(u, SPG.no_front(u, live, st) if SPG.SP1_ON else live, st) if live else []
        rng = PN.rng(u, st)
        return min(pool, key=lambda e: _d(_p(u), _p(e)) - _mt().general_st(u, e, st, rng)) if pool else None   # MTP1

    def lines(self, st):
        """Executor.order_lines end: the queued skirmish lines (dead or routing units dropped without a line)."""
        global _cur
        _cur = self   # the executor that sends lines is the live one (release / active act on it)
        try:
            by = st.get("by_id") or {}
            for uid in [k for k in self.on if k not in by or (by[k].get("men") or 0) <= 0 or by[k].get("routing")]:
                self.on.pop(uid, None)
            out, self.out = self.out, []
            return out
        except Exception:  # noqa: BLE001
            return []


def release(tac, uid):
    """Skirmish off for uid and the unit free for the normal code (e.g. before a melee hammer charge). The line goes out
    with the executor's next order lines. True when the unit was skirmishing."""
    c = _cur
    if c is None or uid not in c.on:
        return False
    if tac is not None and getattr(tac, "log", None) is not None and c.log is None:
        c.log = tac.log
    c.off(uid, "released")
    c.free.add(uid)
    return True


def active(tac, uid):
    """True while SK1 has uid in the game's skirmish mode on a missile task (not only kept on by SV1)."""
    c = _cur
    return c is not None and uid in c.on and uid not in c.free and not c.on[uid].get("sv")
