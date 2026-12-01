"""twai_pilanow.py - PJ2 (owner rule 18.11., session 20261117_235505): pila and javelins fly as soon as an enemy is in
range, not only on an attack order.

Game 18.11.: A1.3 (Principes, ammo 150) walked a PA1 detour round E1.2 from 00:16:05 to 00:16:21 close to enemies and
threw only at 00:16:26, when its attack order reached E1.3. PJ1 (twai_throwfirst) throws only at the attack target.

Rule: a thrower (kind inf or cav with ammo > 0, as PJ1; not kind "ranged") that has an enemy within its range attacks
it in fire mode, so it stands and throws: while holding or marching to its line slot, on a PA1 detour or a flank run-up,
while PK1 holds it 30 m off pikes, before its own attack target is in range. Target: its attack target when that is in
range and free, else the nearest enemy in range that is not in melee with own units (no throw into a melee). The target
sticks until it is STICK_M beyond the range, gets into melee, routs, or takes no pila for STALL_S seconds. As soon as
nothing is in range or the ammo is spent the executor's own order goes out again (unit_order recomputes it every tick).

No throw: in its own melee (an enemy within CONTACT_M, as PJ1), last CHARGE_LAST_M of the charge on its attack target
(edge gap: centre distance minus half the two widths),
withdraw (DG1 record, tac.pk1_free, tac.withdrawn via st["pj2_skip"]; groups named in NO_THROW; a move that leads
AWAY_M away from the nearest enemy in range), routing, the general, keep_range_m (kiting), the melee flag, SP1
cavalry charges, sieges and deployment (st["pa1_field"]). Cavalry throws only while it holds or stands on its slot:
hammer runs, cycles and ride outs keep their timing.

PJ1 stall rule with PJ2 on (twai_throwfirst.stalled): ammo unchanged STALL_S seconds while the target is in range and
no other enemy in range is free of melee. With a free enemy left, PJ2 throws at it instead.

Hooks: twai_exec.Executor.__init__ (self.pj2), Executor.step after PJ1's adjust (adjust); twai_general2.Commander.tick
before ex.step (mark: skip set, unit database, log); twai_throwfirst.ThrowFirst.stalled (12 s rule). Switch PJ2_ON.
Imports no TWAI module (no twai_exec, no twai_tactics, no twai_throwfirst: no cycle)."""
import math

PJ2_ON = True          # owner rule 18.11.: throw at any enemy in range (False = PJ1 exactly as before)

CONTACT_M = 25.0       # = twai_exec.CYCLE_CONTACT (PJ1's contact): an enemy this close (centres) = in melee
STALL_S = 12          # seconds without a falling ammo count in range: the throw target counts as stalled
CHARGE_LAST_M = 10.0   # no throw when the edge gap to the own attack target is at most this (last metres of a charge)
STICK_M = 5.0          # a throw target is kept until it stands this far beyond the range
AWAY_M = 20.0          # a move whose point lies this much farther from the nearest enemy in range is a withdraw
BLOCK_S = 30           # a stalled throw target is not taken again for this many seconds
CALM_S = 5             # after a stop for melee or the charge no new throw for this many seconds (no order flapping)
SLOT_M = 12.0          # = twai_exec.SLOT_REACHED: a unit this close to its last route point stands on its slot
NO_THROW = ("Retreat", "Withdraw", "Escape", "Fall back", "F5 out", "Elephant out", "PK1 back")
KINDS = ("inf", "cav")


def _d(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def _half(u, e):
    """Half the two unit widths in metres (0 for a missing or bad width), as twai_disengage._half."""
    s = 0.0
    for v in (u.get("width"), e.get("width")):
        try:
            s += max(0.0, float(v or 0.0))
        except (TypeError, ValueError):
            pass
    return s / 2.0


def _ammo(u):
    try:
        return float(u.get("ammo"))
    except (TypeError, ValueError):
        return None


def rng(u, st):
    """Throwing range in metres: state field "range", else the unit database (st["pj2_db"]); None = unknown."""
    try:
        r = float(u.get("range") or 0)
    except (TypeError, ValueError):
        r = 0.0
    if r > 0:
        return r
    db = (st or {}).get("pj2_db")
    try:
        r = float(((db.get(u.get("type")) or {}).get("missile") or {}).get("range") or 0) if db is not None else 0.0
    except (TypeError, ValueError, AttributeError):
        r = 0.0
    return r if r > 0 else None


def _foes(st, seen=True):
    return [e for e in (st or {}).get("units") or [] if e.get("side") == "E" and (e.get("men") or 0) > 0
            and not e.get("routing") and e.get("kind") != "ship" and not (seen and e.get("visible") is False)]


def engaged(e, st):
    """Enemy e is in melee with an own unit (centres within CONTACT_M, as PJ1's in_contact)."""
    return any(x.get("side") == "A" and (x.get("men") or 0) > 0 and not x.get("routing") and _d(x, e) < CONTACT_M
               for x in (st or {}).get("units") or [])


def free_in_range(u, st, exclude=None):
    """PJ1 stall rule (PJ2 on): an enemy other than `exclude` within u's range that is not in melee with own units."""
    r = rng(u, st)
    return bool(r) and any(e.get("id") != exclude and _d(u, e) <= r and not engaged(e, st) for e in _foes(st))


def mark(com, st):
    """Commander.tick right before ex.step: st["pj2_skip"] (DG1 withdraw records, PK1 runs back, withdrawn units),
    st["pj2_db"] (range fallback) and the general log for the executor's PJ2 lines. Never raises."""
    try:
        tac = getattr(com, "tac", None)
        skip = set(((getattr(com, "_dg1", None) or {}).get("rec") or {}).keys())
        skip |= set(getattr(tac, "pk1_free", None) or ())
        skip |= set(getattr(tac, "withdrawn", None) or ())
        st["pj2_skip"] = skip
        st["pj2_db"] = getattr(tac, "db", None)
        pj = getattr(getattr(com, "ex", None), "pj2", None)
        if pj is not None:
            pj.log = getattr(com, "log", None)
    except Exception:   # noqa: BLE001  (a missing piece only means fewer exclusions)
        pass


class PilaNow:
    """Per executor (one per battle): current throw target per unit, its stall clock and the log memory."""

    def __init__(self):
        self.active = {}    # uid -> (enemy id, "stall" when it replaced a stalled attack target else "")
        self.clock = {}     # uid -> (enemy id, last ammo, tick of the last drop)
        self.block = {}     # (uid, enemy id) -> tick until which this enemy is no throw target
        self.logged = set()  # (uid, enemy id) with a start line already written
        self.ended = set()   # (uid, enemy id, reason) with an end line already written
        self.log = None     # callable(text) or None (twai_general2 sets the general log via mark)

    def _say(self, text):
        if self.log is not None:
            try:
                self.log(text)
            except Exception:   # noqa: BLE001
                pass

    def context(self, u, m, o, st):
        """Situation text when u may throw now, or None."""
        g = m.get("group") or {}
        task, name = g.get("task"), str(g.get("name") or "")
        if not st.get("pa1_field") or st.get("phase") == "deploy" or not o:
            return None
        if u.get("kind") not in KINDS or u.get("general") or u.get("routing") or not (_ammo(u) or 0) > 0:
            return None
        if g.get("keep_range_m") or g.get("melee") or g.get("free_form") or m.get("retreat"):
            return None
        if name.startswith(NO_THROW) or u.get("id") in (st.get("pj2_skip") or ()):
            return None
        cav = u.get("kind") == "cav"
        if cav and (g.get("attack_from") or u.get("sp1_charge")):
            return None   # SP1: a cavalry charge does not throw
        route = m.get("route") or []
        on_slot = len(route) == 1 and math.hypot(u["x"] - route[0][0], u["z"] - route[0][1]) < SLOT_M
        if name.startswith("PK1 hold"):
            return "while it holds 30 m off the pikes"
        if o[0] == "halt" and len(o) >= 4 and task in ("halt", "move"):
            return "while it holds its place"
        if o[0] == "move" and len(o) >= 5 and task == "move":
            return "while it holds its slot" if on_slot else (None if cav else "while marching to its slot")
        if cav:
            return None
        if o[0] == "move" and len(o) >= 5 and task == "attack":
            return "on its way to %s" % m.get("target")
        if o[0] == "attack" and task in ("attack", "move", "halt"):
            return "before it reaches %s" % o[1]
        return None

    @staticmethod
    def _withdraws(u, o, near):
        """A line move whose point lies AWAY_M farther from the nearest enemy in range than the unit (not used for an
        attack task: its flank point or detour may lie away)."""
        if o[0] != "move" or near is None:
            return False
        return math.hypot(o[1] - near["x"], o[2] - near["z"]) - _d(u, near) >= AWAY_M

    def _pick(self, ex, u, m, o, cands, tick):
        """(enemy, reason) to throw at, (None, "") = leave the order, ("keep", "") = PJ1's attack order stands."""
        uid = u["id"]
        task = (m.get("group") or {}).get("task")
        tid = m.get("target") if task == "attack" else (o[1] if o[0] == "attack" else None)
        ids = {e["id"]: e for e in cands}
        cur = self.active.get(uid)
        if cur and cur[1] == "stall" and cur[0] in ids:
            return ids[cur[0]], "stall"
        if tid in ids:
            c = getattr(getattr(ex, "pj1", None), "clock", {}).get(uid)
            if o[0] == "attack" and o[1] == tid:
                others = [e for e in cands if e["id"] != tid]
                if c and c[0] == tid and c[2] is not None and tick - c[2] >= STALL_S and others:
                    return min(others, key=lambda e: _d(u, e)), "stall"   # no pila on the target: a free one
                return "keep", ""
            return ids[tid], ""
        if cur and cur[0] in ids:
            return ids[cur[0]], ""
        return (min(cands, key=lambda e: _d(u, e)), "") if cands else (None, "")

    def _stalled(self, uid, eid, a, tick):
        c = self.clock.get(uid)
        if c is None or c[0] != eid or a < c[1]:
            self.clock[uid] = (eid, a, tick)
            return False
        return tick - c[2] >= STALL_S

    def _stop(self, u, o, why, tick=None):
        uid = u["id"]
        cur = self.active.pop(uid, None)
        self.clock.pop(uid, None)
        if cur is not None and why in ("in melee", "charges") and tick is not None:
            self.block[(uid, None)] = tick + CALM_S
        if cur is not None and (uid, cur[0], why) not in self.ended:
            self.ended.add((uid, cur[0], why))
            if not (_ammo(u) or 0) > 0:
                what = "pila" if u.get("kind") == "inf" else "javelins"
                self._say("PJ2: %s %s spent, back to its order" % (uid, what))
            else:
                self._say("PJ2: %s stops throwing at %s (%s), back to its order" % (uid, cur[0], why))
        return o

    def adjust(self, ex, u, m, o, st):
        """Order o (after PJ1) for unit u with executor memory m; returns o or ("attack", enemy, "fire").
        Never raises."""
        try:
            return self._adjust(ex, u, m, o, st)
        except Exception as e:   # noqa: BLE001
            if not getattr(self, "_err", False):
                self._err = True
                self._say("PJ2: error %s, unit orders unchanged" % e)
            return o

    def _adjust(self, ex, u, m, o, st):
        uid, tick = u["id"], st.get("tick") or 0
        ctx = self.context(u, m, o, st)
        if ctx is None:
            return self._stop(u, o, "no throw now")
        if any(_d(u, e) < CONTACT_M for e in _foes(st, seen=False)):
            return self._stop(u, o, "in melee", tick)
        r = rng(u, st)
        if not r:
            return self._stop(u, o, "range unknown")
        by = st.get("by_id") or {}
        task = (m.get("group") or {}).get("task")
        t = by.get(m.get("target") or "") if task == "attack" else (by.get(o[1]) if o[0] == "attack" else None)
        if t is not None and _d(u, t) - _half(u, t) <= CHARGE_LAST_M:
            return self._stop(u, o, "charges", tick)
        if self.block.get((uid, None), -1) >= tick:
            return o   # CALM_S after a melee or charge stop
        cur =(self.active.get(uid) or (None,))[0]
        latch = getattr(getattr(ex, "pj1", None), "latch", {}).get(uid)
        foes = _foes(st)
        inr = [e for e in foes if _d(u, e) <= r + (STICK_M if e["id"] == cur else 0.0)]
        if task != "attack" and self._withdraws(u, o, min(inr, key=lambda e: _d(u, e)) if inr else None):
            return self._stop(u, o, "withdraws")
        cands = [e for e in inr if e["id"] != latch and self.block.get((uid, e["id"]), -1) < tick
                 and not engaged(e, st)]
        e, why = self._pick(ex, u, m, o, cands, tick)
        if e is not None and e != "keep" and self._stalled(uid, e["id"], _ammo(u), tick):
            self.block[(uid, e["id"])] = tick + BLOCK_S
            self._say("PJ2: %s stops throwing at %s (no throw in %d s)" % (uid, e["id"], STALL_S))
            self.active.pop(uid, None)
            cands = [c for c in cands if c["id"] != e["id"]]
            e, why = self._pick(ex, u, m, o, cands, tick)
        if e is None or e == "keep":
            return self._stop(u, o, "the attack target is in range" if e == "keep" else "nothing in range")
        if cur != e["id"]:
            self.clock[uid] = (e["id"], _ammo(u), tick)
        self.active[uid] = (e["id"], why)
        d = _d(u, e)
        if (uid, e["id"]) not in self.logged:
            self.logged.add((uid, e["id"]))
            self._say("PJ2: %s throws at %s (%.0f m, in range) %s" % (uid, e["id"], d, ctx))
        ex.status[uid] = "PJ2: throws at %s (%.0f m) %s" % (e["id"], d, ctx)
        return ("attack", e["id"], "fire")
