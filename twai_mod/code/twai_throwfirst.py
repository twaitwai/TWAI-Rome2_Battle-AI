"""twai_throwfirst.py - PJ1 (owner rule F4, 2026-11-17): pila and javelins are always thrown before a melee charge.

Units with throwing weapons (pila infantry, javelin foot that the bridge reports as kind "inf", javelin cavalry) attack
in fire mode while they have ammunition: the bridge line `o=ID,attack,E,fire` turns melee mode off, so the unit throws
first. When the ammunition runs out, the same attack goes out once more with mode "melee" (the executor resends an
attack line only when target or mode change, see twai_exec.Executor.changed), so the unit charges.

Detection only from the state dict, never from unit keys: a unit of kind "inf" or "cav" with ammo > 0 is a thrower.
Units the bridge already marks as "ranged" (archers, slingers, javelin foot by name or range) keep their behaviour.
Groups with keep_range_m (javelin cavalry kiting, Z15b catcher turn) and groups with the flag "melee" (an explicit charge)
are left alone.

Hook: twai_exec.Executor.__init__ (object) and Executor.step after unit_order (adjust). Switch PJ1_ON below.
The module imports neither twai_exec nor twai_tactics.
"""

import twai_spearguard as SPG   # SP1: cavalry with attack_from charges, it does not throw
import twai_pilanow as PN   # PJ2: 12 s stall rule while no other enemy in range is free (switch PN.PJ2_ON)
import twai_hammercharge as HC   # HC1: missile cavalry in a hammer charge throws on the run-in (switch HC.HC1_ON)

PJ1_ON = True        # owner rule F4: throw before the charge (False = executor modes as before PJ1)

THROW_KINDS = ("inf", "cav")
STALL_S = 8          # Fix 17.11. (coordinator review): ammo unchanged this many seconds in throwing range -> charge


def _dist(a, b):
    return ((a["x"] - b["x"]) ** 2 + (a["z"] - b["z"]) ** 2) ** 0.5


def _ammo(u):
    a = u.get("ammo")
    try:
        return None if a is None else float(a)
    except (TypeError, ValueError):
        return None


class ThrowFirst:
    """Per executor (one per battle): remembers which units were seen with throwing ammunition."""

    def __init__(self):
        self.seen = set()      # unit ids seen as throwers (kind inf/cav with ammo > 0)
        self.switched = set()  # unit ids that got the melee switch (ammo spent or fallback)
        self.latch = {}        # Fix 17.11.: unit id -> target id of a melee fallback (sticks for this target)
        self.clock = {}        # Fix 17.11.: unit id -> (target id, last ammo, tick of the last drop or clock start)

    def applies(self, u, g):
        """True when PJ1 may change this unit's attack mode."""
        if u.get("kind") not in THROW_KINDS:
            return False
        if SPG.SP1_ON and SPG.charge(u, g):   # SP1: a cavalry charge goes in melee (no throw status)
            return self.seen.discard(u.get("id"))
        if g.get("keep_range_m") or g.get("melee"):
            return False
        return _ammo(u) is not None

    def stalled(self, u, tid, st):
        """Fix 17.11.: True when the ammo has not dropped for STALL_S seconds while the target is in throwing range.
        Without a range in the state the clock starts with the first throw against this target."""
        uid, a, tick = u.get("id"), _ammo(u), (st or {}).get("tick")
        t = ((st or {}).get("by_id") or {}).get(tid)
        if tick is None or t is None:
            return False
        c = self.clock.get(uid)
        if c is None or c[0] != tid:
            self.clock[uid] = (tid, a, None)
            return False
        rng = u.get("range") or 0
        if a < c[1]:
            self.clock[uid] = (tid, a, tick)   # it threw: clock restarts
            return False
        if c[2] is None:
            if rng > 0 and _dist(u, t) <= rng:
                self.clock[uid] = (tid, a, tick)   # target in range: clock starts
            return False
        if PN.PJ2_ON:   # PJ2: 12 s, and only while no other enemy in range is free of melee
            return tick - c[2] >= PN.STALL_S and not PN.free_in_range(u, st, tid)
        return tick - c[2] >= STALL_S

    @staticmethod
    def in_contact(u, tid, st, contact):
        """Fix 17.11.: unit u within contact of any enemy, or its target within contact of any own unit."""
        units = [x for x in (st or {}).get("units") or [] if (x.get("men") or 0) > 0 and not x.get("routing")]
        t = ((st or {}).get("by_id") or {}).get(tid)
        for x in units:
            if x.get("side") != u.get("side") and _dist(u, x) < contact:
                return True
            if t is not None and x.get("side") == u.get("side") and _dist(x, t) < contact:
                return True
        return False

    def mode(self, u, g, base, tid=None, st=None, contact=None):
        """Attack mode for unit u in group g; base = the executor's own mode (None, "melee" or "fire")."""
        if HC.HC1_ON:   # HC1: fire while more than HC_MELEE_M out, then one latched melee resend (before the SP1 skip)
            hc = HC.mode(self, u, g, tid, st)
            if hc is not None:
                return hc
        if not self.applies(u, g):
            return base
        a = _ammo(u)
        uid = u.get("id")
        if a > 0:
            self.seen.add(uid)
            if self.latch.get(uid) == tid and tid is not None:
                return "melee"
            if st is not None and tid is not None and (
                    (contact and self.in_contact(u, tid, st, contact)) or self.stalled(u, tid, st)):
                self.latch[uid] = tid
                self.switched.add(uid)
                return "melee"
            self.switched.discard(uid)
            return "fire"
        if uid in self.seen:
            self.switched.add(uid)
            return "melee"
        return base

    def adjust(self, u, g, o, st=None, contact=None):
        """Order tuple o from Executor.unit_order; returns it with the PJ1 mode for attack orders.
        st and contact (the executor's melee contact distance) enable the melee fallback (Fix 17.11.)."""
        if not o or o[0] != "attack":
            self.clock.pop(u.get("id"), None)
            return o
        base = o[2] if len(o) > 2 else None
        new = self.mode(u, g or {}, base, o[1], st, contact)
        if new == base:
            return o
        return (o[0], o[1], new) + tuple(o[3:])

    def status(self, u):
        """Short status suffix for the situation report, or ""."""
        uid = u.get("id")
        if uid in self.switched:
            return " (javelins spent, charges)" if not (_ammo(u) or 0) > 0 else " (stops throwing, charges)"
        if uid in self.seen and (_ammo(u) or 0) > 0:
            return " (throws first)"
        return ""
