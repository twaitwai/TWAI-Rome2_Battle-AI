"""twai_elephant.py - E1: elephants fight by their own rules, not by the cavalry hammer cycle (2026-11-11).

Session 20261111_143422: the elephant A1.9 ran the hammer cycle of the cavalry for 4.5 minutes ("outwards around",
"past outside", "pulls chaser", 7 attack samples of 54), never stayed in a melee and then chased a cavalry general for
75 s on a directive. Rules from owner (11.11. 15:38):
  1. Elephants may attack every unit from every direction.
  2. Pikes and every unit whose bonus against elephants is above EL_BONUS_MAX (weapon v_large in the unit data) only
     from the side or the rear.
  3. Once in a melee they stay in until another own unit is in melee with the same enemy. Then they leave towards the
     free side and charge another enemy, or the same one again when there is no other.
  4. They are slow: they never chase cavalry, and a run that takes too long or goes too far is given up (like the
     spear units against cavalry).

One record per elephant unit: target, since when, in melee since when, way out. groups() is called by the tactician in
the fight before the roles are served (an elephant with the role hammer, reserve or line is taken here); update() runs
every tick after observe and turns Claude's attack directives for elephants into targets of these rules (or drops them:
free cavalry, pikes from the front). No import of twai_tactics.
"""
import math

import twai_elshock as ES   # EL2: shock doctrine (switch ES.ELSHOCK_ON)

EL_BONUS_MAX = 14       # bonus against elephants (weapon v_large) above this: only from the side or the rear (rule 2)
EL_BONUS_RULE_ON = False   # owner 25.11. (large.3): the bonus rule is gone; only pikes are never charged from the front, like for everyone
EL_PIKE_ROLES = ("pike_inf",)
EL_SIDE_DEG = 60.0      # "from the side or the rear": at least this far off the target's facing
EL_STAY_S = 10          # in a melee at least this long before it leaves (a charge into a bound enemy would end at once)
EL_EXIT_M = 60.0        # way out: this far to the free side ...
EL_EXIT_S = 14          # ... at most this long, then the next charge
EL_REACH_M = 350.0      # no target farther away than this (too far to run)
EL_CHASE_S = 25         # no contact after this long plus 1.5 times the running time for the distance: given up ...
EL_BAR_S = 60           # ... and that enemy is no target for this long
EL_CAV_NEAR_M = 40.0    # free cavalry is a target only this close and slower than EL_CAV_SLOW_MS (it stands)
EL_CAV_SLOW_MS = 2.0
EL_START_M = 80.0       # before the first own unit is in melee an elephant only charges an enemy this close
CONTACT_K = 1.4
CAV_ROLES = ("shock_cav", "melee_cav", "missile_cav", "general", "chariot")
MISSILE_ROLES = ("missile_inf", "javelin_inf", "artillery")


def _d(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def _facing(bearing):
    if bearing is None:
        return None
    r = math.radians(bearing)
    return (math.sin(r), math.cos(r))


def _angle(a, b):
    na, nb = math.hypot(*a), math.hypot(*b)
    if na < 1e-6 or nb < 1e-6:
        return 0.0
    c = max(-1.0, min(1.0, (a[0] * b[0] + a[1] * b[1]) / (na * nb)))
    return math.degrees(math.acos(c))


def touching(u, e, reach):
    """In melee: centres within reach, or within half of both formation widths plus 12 m (an elephant unit that fights
    at the end of a wide enemy line is farther from its centre than the tactician's contact distance)."""
    w = 0.5 * (float(u.get("width") or 0) + float(e.get("width") or 0)) + 12.0
    return _d(u, e) < max(reach, w)


def is_elephant(tac, u):
    try:
        return tac.db.role_of(u) == "elephant"
    except Exception:
        return False


def bonus_vs_elephants(tac, e):
    d = tac.db.get(e["type"]) or {}
    return float((d.get("weapon") or {}).get("v_large") or 0)


def anti_elephant(tac, e):
    """Rule 2: pikes (owner 25.11.: the bonus clause only with EL_BONUS_RULE_ON, off). HOP1 (twai_pikes.HOP1_ON): only
    real pikes; hoplites (Triarii, role pike_inf without a pike) are normal targets (large.3)."""
    d = tac.db.get(e["type"]) or {}
    return (is_pike(tac, e, d) or (EL_BONUS_RULE_ON and bonus_vs_elephants(tac, e) > EL_BONUS_MAX))


def is_pike(tac, e, d=None):
    """Large.3: e is pikes no elephant charges from the front. HOP1 on: twai_pikes.pike (weapon long_pike or the pike
    phalanx ability); off or on an error: the old test, role pike_inf or class inf_pik (every hoplite too)."""
    d = d if d is not None else (tac.db.get(e["type"]) or {})
    old = tac.db.role_of(e) in EL_PIKE_ROLES or d.get("class") == "inf_pik"
    try:
        import twai_pikes as PK   # lazy, as twai_river: no import of twai_tactics at load
        return PK.real_pike(tac.db, e.get("type"), old)
    except Exception:  # noqa
        return old


def pike_or_hoplite(tac, e):
    """HOP1: pikes or hoplites (role pike_inf or class inf_pik, the old test), for rules that keep hoplites out with the
    pikes, e.g. the CMD9b chariot pool (riders never charge a spear front, cavalry.20). Independent of HOP1_ON."""
    d = tac.db.get(e.get("type")) or {}
    return tac.db.role_of(e) in EL_PIKE_ROLES or d.get("class") == "inf_pik"


def _word(tac, e):
    """HOP1: "pikes", "hoplites" or "spears" for the charge log (old wording on an error)."""
    try:
        import twai_pikes as PK
        return PK.word(tac.db, e.get("type"), tac.db.role_of(e))
    except Exception:  # noqa
        return "pikes" if tac.db.role_of(e) in EL_PIKE_ROLES else "spears"


def beside(u, e):
    """True when u stands at the side or in the rear of e (EL_SIDE_DEG off its facing)."""
    f = _facing(e.get("bearing"))
    if f is None:
        return False
    return _angle(f, (u["x"] - e["x"], u["z"] - e["z"])) >= EL_SIDE_DEG


class Elephants:
    def __init__(self):
        self.rec = {}

    def _r(self, uid, now):
        return self.rec.setdefault(uid, {"t": None, "since": now, "limit": EL_CHASE_S, "melee_t": None, "exit": None,
                                         "exit_t": None, "bar": {}, "last": None, "from": None})

    # ------------------------------------------------------------------ rules
    def allowed(self, tac, st, u, e, own, reach):
        """(ok, attack_from, reason). attack_from None = straight in, "flank" / "rear" = round to the side first."""
        if ES.ELSHOCK_ON:   # EL2: pikes only from outside their front, no cavalry (also Claude's directives)
            return ES.allowed(tac, u, e, own, reach)
        mates = [a for a in own if a["id"] != u["id"] and not is_elephant(tac, a) and _d(a, e) < reach]
        if tac.db.role_of(e) in CAV_ROLES or e.get("kind") == "cav":
            if not mates:
                mv = tac.motion(e["id"]) if hasattr(tac, "motion") else None
                if not (_d(u, e) < EL_CAV_NEAR_M and (mv is None or mv[0] < EL_CAV_SLOW_MS)):
                    return False, None, "free cavalry, elephants do not chase it"
        if anti_elephant(tac, e):
            if beside(u, e):
                return True, "flank", ""
            if mates:
                return True, "rear", ""      # its front is busy: round it and into the back
            return False, None, "pikes or bonus %d against elephants, only from the side or the rear" % bonus_vs_elephants(tac, e)
        return True, None, ""

    def pick(self, tac, st, u, foes, own, r, reach):
        now = st["tick"]
        best, bv, bfrom = None, -1e18, None
        for e in foes:
            d = _d(u, e)
            if d > EL_REACH_M or r["bar"].get(e["id"], -1) > now:
                continue
            ok, frm, _why = self.allowed(tac, st, u, e, own, reach)
            if not ok:
                continue
            bound = any(a["id"] != u["id"] and _d(a, e) < reach for a in own)
            v = -d / 40.0 + (8.0 if bound else 0.0) - (6.0 if frm else 0.0) - bonus_vs_elephants(tac, e) / 5.0
            if tac.db.role_of(e) in MISSILE_ROLES:
                v += 4.0
            if e["id"] == r["last"]:
                v -= 12.0                     # rule 3: another enemy first, the same one only when there is no other
            if v > bv:
                best, bv, bfrom = e, v, frm
        return best, bfrom

    def exit_point(self, tac, u, t, foes):
        """Rule 3: the point EL_EXIT_M away on the free side: far from every enemy, no enemy on the way."""
        best, bv = None, -1e18
        for k in range(12):
            a = math.radians(30.0 * k)
            dx, dz = math.sin(a), math.cos(a)
            p = (u["x"] + dx * EL_EXIT_M, u["z"] + dz * EL_EXIT_M)
            v = 0.0
            for e in foes:
                ex, ez = e["x"] - u["x"], e["z"] - u["z"]
                along = ex * dx + ez * dz
                off = abs(ex * dz - ez * dx)
                if 0.0 < along < EL_EXIT_M + 20.0 and off < 22.0:
                    v -= 200.0                # an enemy unit on the way out
                v -= max(0.0, 90.0 - math.hypot(e["x"] - p[0], e["z"] - p[1]))
            if t is not None:
                v += 0.2 * (dx * (u["x"] - t["x"]) + dz * (u["z"] - t["z"]))   # rather away from the old target
            if v > bv:
                best, bv = p, v
        try:
            best = tac.clamp_to_map(best, margin=40.0)
        except Exception:
            pass
        return best

    # ------------------------------------------------------------------ per tick
    def update(self, tac, st):
        """Claude's attack directives for elephants become targets of these rules, or are dropped. Never raises."""
        try:
            self._update(tac, st)
        except Exception as e:      # a running battle must not stop because of one rule
            self._fault(tac, e)

    def _fault(self, tac, e):
        if not getattr(self, "broken", False):
            self.broken = True
            tac.log("Elephant rules: error (%s: %s), the roles lead the elephants this tick" % (type(e).__name__, e))

    def _update(self, tac, st):
        now = st["tick"]
        own = None
        for uid, rec in list(getattr(tac, "directives", {}).items()):
            d = rec[0]
            u = st["by_id"].get(uid)
            if u is None or d.get("action") != "attack" or not is_elephant(tac, u):
                continue
            e = st["by_id"].get(d.get("target") or "")
            tac.directives.pop(uid, None)
            if e is None or not tac.alive(e):
                continue
            own = own if own is not None else tac.own(st)
            ok, frm, why = self.allowed(tac, st, u, e, own, 25.0 * CONTACT_K)
            r = self._r(uid, now)
            if ok and r["t"] != e["id"] and r["melee_t"] is None and r["exit"] is None:
                r.update(t=e["id"], since=now, limit=self._limit(tac, u, e), **{"from": frm})
                tac.log("Elephant %s: Claude's target %s taken over by the elephant rules%s" % (
                    uid, e["id"], " (from the %s)" % ("rear" if frm == "rear" else "side") if frm else ""))
            elif not ok:
                tac.log("Elephant %s: Claude's directive attack %s dropped (%s)" % (uid, e["id"], why))

    @staticmethod
    def _limit(tac, u, e):
        sp = (tac.db.get(u["type"]) or {}).get("speed_run") or 4.0
        return EL_CHASE_S + 1.5 * _d(u, e) / max(sp, 1.0)    # 1.5: the way round to the side or the rear is longer

    def groups(self, tac, st, foes, used, contact=25.0):
        """Groups for the elephants in the fight; units taken are added to used. Never raises."""
        mark = set(used)
        try:
            return self._groups(tac, st, foes, used, contact)
        except Exception as e:
            self._fault(tac, e)
            used.intersection_update(mark)
            return []

    def _groups(self, tac, st, foes, used, contact):
        out = []
        if tac.phase not in ("engage", "pursuit") or not foes:
            return out
        own = tac.own(st)
        reach = contact * CONTACT_K
        fight_on = any(not is_elephant(tac, a) and any(_d(a, e) < reach for e in foes) for a in own)
        if ES.ELSHOCK_ON:   # EL2 (twai_elshock.py): stays in the melee, helpers on the same enemy
            return ES.groups(self, tac, st, foes, own, reach, fight_on, used)
        for u in own:
            uid = u["id"]
            if uid in used or uid in getattr(tac, "withdrawn", ()) or not is_elephant(tac, u):
                continue
            g = self.one(tac, st, u, foes, own, reach, fight_on)
            if g is not None:
                out.append(g)
                used.add(uid)
        return out

    def one(self, tac, st, u, foes, own, reach, fight_on):
        uid, now = u["id"], st["tick"]
        r = self._r(uid, now)
        # way out to the free side
        if r["exit"] is not None:
            if math.hypot(u["x"] - r["exit"][0], u["z"] - r["exit"][1]) < 15.0 or now - r["exit_t"] >= EL_EXIT_S:
                r["exit"] = None
            else:
                tac.notes[uid] = "Elephant: out to the free side, then the next charge"
                return {"name": "Elephant out %s" % uid, "units": [uid], "task": "move", "to": list(r["exit"]),
                        "shape": "free", "positions": [{"unit": uid, "x": r["exit"][0], "z": r["exit"][1]}], "run": True}
        t = st["by_id"].get(r["t"] or "")
        if t is not None and (not tac.alive(t) or t.get("visible") is False):
            t = None
            r.update(t=None, melee_t=None)
        if t is not None:
            if touching(u, t, reach):
                if r["melee_t"] is None:
                    r["melee_t"] = now
                mates = [a for a in own if a["id"] != uid and not is_elephant(tac, a) and _d(a, t) < reach]
                if mates and now - r["melee_t"] >= EL_STAY_S:
                    p = self.exit_point(tac, u, t, foes)
                    r.update(exit=p, exit_t=now, last=t["id"], t=None, melee_t=None)
                    tac.log("Elephant %s leaves the melee with %s (%s fights it now): out to the free side at (%.0f, %.0f), "
                            "then the next charge" % (uid, t["id"], mates[0]["id"], p[0], p[1]))
                    tac.notes[uid] = "Elephant: out to the free side, then the next charge"
                    return {"name": "Elephant out %s" % uid, "units": [uid], "task": "move", "to": list(p),
                            "shape": "free", "positions": [{"unit": uid, "x": p[0], "z": p[1]}], "run": True}
                tac.notes[uid] = "Elephant: stays in the melee with %s%s" % (
                    t["id"], "" if mates else " until another own unit fights it")
                return self._attack(uid, t, r)
            r["melee_t"] = None
            ok, _frm, why = self.allowed(tac, st, u, t, own, reach)
            if not ok or now - r["since"] > r["limit"]:
                r["bar"][t["id"]] = now + EL_BAR_S
                tac.log("Elephant %s gives up %s (%s)" % (uid, t["id"], why if not ok else
                                                          "no contact after %d s, too long or too far" % (now - r["since"])))
                t = None
                r["t"] = None
        if t is None:
            t, frm = self.pick(tac, st, u, foes, own, r, reach)
            if t is not None and not fight_on and _d(u, t) > EL_START_M:
                return None                    # the fight has not begun: it keeps its place in the plan
            if t is None:
                tac.notes[uid] = "Elephant: no target it may attack, holds"
                return {"name": "Elephant holds %s" % uid, "units": [uid], "task": "halt"}
            r.update(t=t["id"], since=now, limit=self._limit(tac, u, t), melee_t=None, **{"from": frm})
            tac.log("Elephant %s charges %s%s" % (uid, t["id"], "" if not frm else (
                " from the %s (%s, bonus %d against elephants)" % (
                    "rear" if frm == "rear" else "side",
                    _word(tac, t), bonus_vs_elephants(tac, t)))))
        tac.notes[uid] = "Elephant: charges %s%s" % (t["id"], " from the %s" % ("rear" if r["from"] == "rear" else "side")
                                                     if r["from"] else "")
        return self._attack(uid, t, r)

    @staticmethod
    def _attack(uid, t, r):
        g = {"name": "Elephant %s" % uid, "units": [uid], "task": "attack", "target": t["id"], "run": True,
             "melee": True, "on_target_lost": "halt"}
        if r["from"]:
            g["attack_from"] = r["from"]
        return g
