"""twai_withdraw.py - WF1: the flight is the game's withdraw again, and it is enforced (2026-11-11).

Owner 11.11. 15:42: "from now on withdraw is used, but forced when ordered". Reason (the game's withdraw button):
a withdrawing unit keeps its morale and stays an order state, it leaves the field alive and counts as saved; any later
move, halt or attack order cancels the withdrawal. A rout (R1) breaks the unit and shakes its neighbours.

Enforced means three things:
  1. Nothing cancels it. After the withdraw line the commander lets only withdraw / rout lines through for the unit
     (no escape leg, no disengage march, no directive, no ability). The old legs of WD_WATCH / WD_EDGE are not used:
     each leg was a move order and ended the game's withdraw.
  2. It is checked. A unit that moved less than WDF_STUCK_M in WDF_CHECK_S after the line and is not routing did not
     obey. Sessions: as the attacker one line was enough (20261110_204300, the general ran 500 m off the field); as the
     defender the same accepted line had no effect in four battles (20261109_154950, 20261111_005834, _023630: archers
     kept shooting, reserves kept walking to their old target, 40 retries changed nothing).
  3. It is forced. A unit that did not obey gets the rout line (bridge cap rout, R1, proven in 20261111_143422) when
     WDF_ROUT is on; without the cap the withdraw line again every WDF_RESEND_S. After WDF_LEARN such units the battle
     is marked "withdraw has no effect here" and every later unit is forced at once (no 12 s standing per unit).

The tactician calls group() from wd_group for every withdrawn unit and every tick. No import of twai_tactics.
"""
import math

import twai_giveup as GU   # GU1: forced rout only for a single unit that did not obey; no mass escalation

WDF_CHECK_S = 12      # seconds after the withdraw line until the first check
WDF_STUCK_M = 8.0     # moved less than this since the last check = did not obey
WDF_ROUT = True       # a unit that did not obey is forced off the field by the rout line (needs bridge cap rout)
WDF_LEARN = 3         # this many units that did not obey: withdraw has no effect in this battle, force at once
WDF_RESEND_S = 15     # a forced unit that still stands gets its line again this often


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


class Forced:
    def __init__(self):
        self.rec = {}        # id -> {"chk": tick, "p": (x, z), "force": bool, "n": lines sent again}
        self.stuck = 0       # units that did not obey the withdraw line
        self.dead = False    # withdraw has no effect in this battle

    @staticmethod
    def _grp(uid, force):
        g = {"name": "Withdraw %s" % uid, "units": [uid], "task": "withdraw"}
        if force:
            g["force"] = True      # the executor sends o=ID,rout instead of o=ID,withdraw
        return g

    def group(self, tac, st, u, foes, why):
        """Never raises: on an error the plain withdraw group."""
        try:
            return self._group(tac, st, u, foes, why)
        except Exception as e:
            if not getattr(self, "broken", False):
                self.broken = True
                tac.log("Withdraw watch: error (%s: %s), plain withdraw line" % (type(e).__name__, e))
            return self._grp(u["id"], False)

    def _group(self, tac, st, u, foes, why):
        """The group for a withdrawn unit this tick. The first line passes the commander as the start of the flight; when
        the line must go out again the unit is put into tac.kick and tac.wd_pass for that tick (the commander then lets
        its withdraw / rout line through, nothing else)."""
        uid, now, here = u["id"], st["tick"], (u["x"], u["z"])
        can_rout = bool(WDF_ROUT and tac.cap("rout"))
        r = self.rec.get(uid)
        if r is None:
            force = self.dead and can_rout
            self.rec[uid] = r = {"chk": now, "p": here, "force": force, "n": 0}
            if force:
                tac.log("Withdraw: %s is forced off the field at once (%s; withdraw has no effect in this battle)" % (uid, why))
            return self._grp(uid, force)
        if u.get("routing"):
            return self._grp(uid, r["force"])
        if now - r["chk"] >= (WDF_RESEND_S if r["force"] else WDF_CHECK_S):
            moved = _d(here, r["p"])
            span = now - r["chk"]
            r.update(chk=now, p=here)
            if moved < WDF_STUCK_M:
                r["n"] += 1
                tac.kick.add(uid)          # the executor sends the line again ...
                tac.wd_pass.add(uid)       # ... and the commander lets it through (only this tick, only withdraw / rout)
                if not r["force"] and can_rout and GU.may_force(tac, u, foes):   # GU1: never surrounded / last stand / hold
                    r["force"] = True
                    self.stuck += 1
                    tac.log("Withdraw: %s moved %.0f m in %d s after the withdraw order (%s): it did not obey, forced off "
                            "the field (rout)" % (uid, moved, span, why))
                    if self.stuck >= WDF_LEARN and not self.dead and GU.mass_escalation():   # GU1: off = no mass rout
                        self.dead = True
                        tac.log("Withdraw: %d units did not obey the withdraw order: it has no effect in this battle, every "
                                "further unit is forced off the field at once" % self.stuck)
                elif r["n"] <= 3 or r["n"] % 10 == 0:
                    tac.log("Withdraw: %s moved %.0f m in %d s (%s): %s line again (time %d)" % (
                        uid, moved, span, why, "rout" if r["force"] else "withdraw", r["n"]))
        return self._grp(uid, r["force"])
