"""twai_gatequeue.py - GQ1: siege attack, one own unit after another through an open gate; with a gate open the
waiting foot also climbs the docked towers and ladders.

Owner rule 01.12.2026 (session 20261201_154115, greek_port_a): when the West gate broke, every outside unit got a
gate-bound order, the first one got stuck against the hoplites in the gate and about ten units stood in one blob in
front of it for six minutes under arrow fire, while three docked towers stood unused.

What it does (called from SiegeAttack.step behind twai_siege.ATT_GATE_QUEUE, between update_follow and the follow
groups, only in the breach and city phases with at least one gate open):
  1. Each open gate has at most one admitted own unit (the head) in its throat (GQ_THROAT_M around the gate, both
     sides). The head keeps the old orders (street net, city_clear, way to the square). The next unit is admitted
     only when the head passed (inside the city and out of the throat) or is gone.
  2. A head in the throat without GQ_PROGRESS_M progress in GQ_STALL_S, or in melee there, jams the gate: no more
     units to that gate until the head passed, left the throat or is gone.
  3. Waiting units climb a docked tower or ladder (self.docked of the siege attack) through the existing follow
     mechanism (SiegeAttack.follow; update_follow keeps them while a gate is open), go to another open gate whose
     throat is free, or wait in a line at a hold point GQ_HOLD_M outside their gate (at the staging point while that
     gate is jammed).
  4. Outside units in melee with an enemy outside the city, out of the throat, keep their old orders (NR1: never
     leave a melee unless relieved); contact with enemies inside the city (the phalanx behind the gate) is no such melee;
     units in the throat behind the head are pulled back even when they touch an enemy (else the blob forms again).
Pure logic in Queue.decide (plain dicts, testable); step() is the adapter for twai_siege.SiegeAttack.
GQ1b (owner 01.12.2026, session 20261201_182202: "the riders went through the gate although it was not free yet"; the
street net, the cavalry block and the general's "follows to the gate" sent riders and the general into the jammed West
gate): mounted() in SiegeAttack._other_groups. Riders and the general outside the city get a gate-bound order only
while the entry gate is neither jammed nor its throat held by another unit; riders are admitted one at a time like the
foot (they become the gate's head), never over the towers; the general goes to the hold point, not into the throat.
Waiting riders and the general keep their slots outside (flank guard, behind the staging line); riders in melee with
enemies outside keep it (NR1). directive_busy(): Claude's directive that would send a waiting rider or the general to
an enemy or a point inside the city is refused / ended (SiegeAttack.crew_busy).
GQ1c (owner 21.12.2026, battle of 03:33 on eastern_port_b: "the first spear unit ran ahead alone"; switch GQW_ON): the
foot goes in as ONE WAVE. What failed: (1) the staging line (SiegeAttack._foot_groups) knew nothing about the ram: gate
health fell from 0.97 to 0.12 for two minutes while the spears stood 180 m away; (2) this queue admitted the nearest
unit, so the ram crew at the gate went in alone; (3) a jam of 15 s sent the waiting units back to the staging line, 170 m,
twice. Now:
  a. forward(): while a gate is still closed and its health falls, the waiting foot marches to the hold point so that it
     arrives when the gate breaks (time to the break from the measured fall against the marching time; it runs when it
     is late). Inside tower range only for that march. The fall stopped for GQW_FALL_LOST_S: back to the staging line.
  b. A gate opens: the outside foot in reach is the wave. Nobody is admitted until GQW_SHARE of it stands at the gate,
     its time is up, or one of it is in melee; the ram crew holds in front of the gate meanwhile. Own foot already
     fighting inside, or no second unit in reach: no waiting.
  c. Then one after another as before, but the next one follows as soon as the head is GQW_PASS_M inside. Those inside
     hold places behind the gate and fight what comes near them (at most two per enemy), until the whole wave is in.
     Then the old orders lead them (street net, city_clear, square).
     A second gate that opens (the ram crew there, twai_ramkeep.own_gate) is a second entry with its own wave (owner
     21.12.: "a second entrance is welcome"): the crew plus the foot outside nearest to it, one more from the first wave
     when that keeps two. The crew alone waits there until foot or a rider pack is with it, or the main group fights
     inside and no enemy is left behind that gate.
  d. Waiting units leave the hold point for the staging line only when a jam lasts GQW_JAM_S.
GQ1c fix 21.12. (owner rules 21.12.):
  e. teams() (switch GQP_ON): the units inside (wave_orders, twai_siege city_clear and clear_step) no longer take "at
     most two per enemy". Each enemy in priority order gets the nearest units until their power (STR1 ratio_power) is
     GQP_BEAT times his, if they can reach GQP_HOLD times his; an enemy they cannot hold waits and the units left join
     the weakest team. Can no way be held: all go onto ONE enemy (the nearest they can beat, else the weakest), then
     the next.
  g. ways() (switch GQN_ON, owner: "distinguish free and blocked streets, link the existing rules"): with a street net a
     team is counted per WAY. An enemy is a candidate only when a free way leads to him (twai_streets.sides, the streets
     of every other front closed, twai_streets.front_edges; barricades cost their break time, twai_dplroute.foot_extra;
     traps and own units do not close a street for foot). So of two enemies on one street only the first one counts, the
     next one when he is gone, and a front too strong to hold is left for another free way. attack() walks there knot by
     knot (twai_route.Walker with VIL5 walk_check: detour or hold). No net or no place on it: straight as before.
  f. supporters() (switch GQS_ON): while a gate is open, a closed gate that a second ram works on (twai_ramkeep job
     with "own") and whose health falls gets its supporters in time: the outside foot nearer to it than to the open
     gates (at least one, from a wave that keeps two), leaving when their walk takes as long as the time to the break
     plus GQW_EARLY_S, so the crew does not wait alone when it breaks.
Log prefix "GQ1:". All numbers are the named constants below."""
import math

import twai_ramkeep as RK

GQ_THROAT_M = 25.0      # gate throat: this close to the gate position (both sides of the wall)
GQ_PROGRESS_M = 3.0     # a head in the throat that moves less than this ...
GQ_STALL_S = 8          # ... within this many seconds jams the gate
GQ_HOLD_M = 45.0        # hold point of the waiting units: this far outside the gate (out of the throat)
GQ_HEAD_MAX_S = 120     # an admitted unit that does not reach the throat in this time gives its place up
GQ_TOWER_TOTAL = 6      # GQ followers sent per docked tower or ladder while a gate is open (in total)
GQ_TOWER_UNITS = 3      # at most this many followers (old and GQ) on their way up one docked piece at a time
GQ_LOG_S = 20           # "units wait" log line per gate at most this often

GQW_ON = True           # GQ1c (owner 21.12.): the foot goes through the gate as one wave
GQW_FALL_S = 40         # guessed: the fall of the gate health is measured over this many seconds (b= lines every 5 s) ...
GQW_FALL_MIN = 0.03     # guessed: ... and counts from this much (21.12.: 0.007 per second)
GQW_FALL_LOST_S = 45    # guessed: no fall for this long: the ram stopped, back to the staging line
GQW_EARLY_S = 15        # guessed: the group shall stand ready this long before the gate breaks
GQW_LOW = 0.25          # guessed: at this gate health or less it goes in any case
GQW_WALK, GQW_RUN = 1.5, 3.4    # m/s when the unit data has no speed (measured 21.12.: walk 1.5)
GQW_NEAR_M = 35.0       # guessed: this close to its hold point (or GQW_CREW_M to the gate) a unit stands ready
GQW_CREW_M = 40.0       # guessed: a unit this close in front of the gate (the ram crew) holds where it is
GQW_SHARE = 0.8         # share of the wave that must stand ready (as the approach phase of twai_siege)
GQW_WAIT_S = 75         # guessed: longest wait of a wave at an open gate; a unit farther away than this is not waited for
GQW_PASS_M = 10.0       # guessed: in a wave the next unit follows when the head is this far inside
GQW_IN_M = 35.0         # guessed: the last unit's place on the way behind the gate ...
GQW_IN_STEP_M = 14.0    # guessed: ... every earlier one this much farther in
GQW_IN_FOE_M = 60.0     # guessed: a unit of the wave inside fights an enemy this close to it
GQW_ENTER_S = 30        # guessed: seconds per unit for going in; after that the wave counts as in
GQW_JAM_S = 45          # guessed: a jam this long sends the waiting units back to the staging line
GQP_ON = True           # GQ1c fix 21.12. (owner): the units inside split over the enemies by power, not two per enemy
GQP_BEAT = 1.2          # guessed: a team with this much of the enemy's power (STR1 ratio_power) beats it ...
GQP_HOLD = 0.8          # guessed: ... and from this much it holds it; below that on every way: all onto one enemy
GQN_ON = True           # GQ1c fix 21.12. g (owner): the teams count per way on the street net, free and blocked streets
GQN_WAVE_M = 120.0      # guessed: a unit of the wave behind the gate fights an enemy only when its way there is this short
GQS_ON = True           # GQ1c fix 21.12. (owner): supporters of a second gate (RK.own_gate) arrive when it breaks
GHW1_AGE = 3            # GHW1 (switch twai_streets.GHW1_ON): a GQ1 decision older than this many ticks is ignored by waiting() (GQ1 not running any more)


from twai_unitq import dist_pt as _d


from twai_unitq import xz_pos as _p


class Queue:
    """State per open gate: {"head": uid, "since", "p0", "t0", "jam"} (stored on the SiegeAttack as _gq1)."""

    def __init__(self):
        self.gates = {}
        self.tower_sent = {}     # docked piece k -> GQ followers sent there
        self.log_t = {}          # gate name -> tick of the last "wait" line
        self.wait_n = {}         # gate name -> number of waiting units at the last "wait" line
        self.gave_up = {}        # uid -> tick it gave its place up (admitted last for GQ_HEAD_MAX_S)
        self.pass_m = {}         # GQ1c: gate name -> metres inside at which the head has passed (default GQ_THROAT_M)
        self.waves = {}          # GQ1c: gate name -> its wave (wave_step)
        self.hp = {}             # GQ1c: gate building -> [(tick, health)] of the last GQW_FALL_S
        self.fwd = {}            # GQ1c: the march to a gate that is about to break (forward)

    def _update_head(self, now, g, s, own, inside, melee, melee_out, log):
        """Head bookkeeping for one gate: passed, gone, jammed, given up."""
        name, gp = g["name"], tuple(g["pos"])
        uid = s.get("head")
        if uid is None:
            return
        u = own.get(uid)
        if u is None:
            log("GQ1: %s at %s is gone: %s" % (uid, name, "jam cleared, feeding resumes" if s.get("jam") else "next unit"))
            self.gates[name] = {}
            return
        d = _d(_p(u), gp)
        if inside(u) and d > self.pass_m.get(name, GQ_THROAT_M):
            log("GQ1: %s passed %s%s" % (uid, name, ", jam cleared, feeding resumes" if s.get("jam") else ", next unit"))
            self.gates[name] = {}
            return
        if d > GQ_THROAT_M:
            if s.get("jam"):
                log("GQ1: %s left the throat of %s: jam cleared, feeding resumes" % (uid, name))
                self.gates[name] = {}
            elif now - s["since"] >= GQ_HEAD_MAX_S or (not inside(u) and melee_out(u)):
                log("GQ1: %s did not reach %s (%s): next unit" % (
                    uid, name, "melee outside" if melee_out(u) else "%d s" % GQ_HEAD_MAX_S))
                self.gates[name] = {}
                self.gave_up[uid] = now
            return
        if s.get("p0") is None or _d(_p(u), s["p0"]) >= GQ_PROGRESS_M:
            s["p0"], s["t0"] = _p(u), now
        if not s.get("jam") and (melee(u) or now - s["t0"] >= GQ_STALL_S):
            s["jam"] = now
            log("GQ1: %s jammed: %s in the throat (%s): no more units to this gate" % (
                name, uid, "in melee" if melee(u) else "no %.0f m in %d s" % (GQ_PROGRESS_M, GQ_STALL_S)))

    def decide(self, now, gates, own, rest, inside, melee, docked, follow, no_follow=(), log=None, melee_out=None,
               hold=(), bound=None):
        """gates: open gates [{"name", "pos"}]; own: {id: unit} all own units alive; rest: outside foot without an
        order this tick; inside(u) -> bool; melee(u) -> bool (any enemy, jam test in the throat); melee_out(u) -> bool
        (enemies outside the city only, default melee: give up and NR1 exemption out of the throat); docked: {k: {"to": (x, z)}} docked towers/ladders;
        follow: {uid: {"k"}} current followers (never decided here). Returns {uid: (kind, info)} with kind
        "admit" (info = gate name, the unit keeps or gets the gate-bound order), "climb" (info = docked piece k),
        "wait" (info = gate name). Units not in the result keep their old orders (followers, melee outside).
        hold: names of gates that admit nobody this tick (GQ1c: the wave is not ready); bound: {uid: gate name} units
        that go in there and nowhere else (GQ1c: the waves)."""
        bound = bound or {}
        log = log or (lambda s: None)
        melee_out = melee_out or melee
        names = {g["name"] for g in gates}
        for n in list(self.gates):
            if n not in names:
                self.gates.pop(n)       # closed again (taken gates flicker): the queue starts anew there
        for g in sorted(gates, key=lambda g: g["name"]):
            self._update_head(now, g, self.gates.setdefault(g["name"], {}), own, inside, melee, melee_out, log)
        heads = {s["head"]: n for n, s in self.gates.items() if s.get("head")}
        out = {}
        cands = []
        for u in rest:
            if u["id"] in follow:
                continue
            if u["id"] in heads:
                out[u["id"]] = ("admit", heads[u["id"]])
                continue
            near = min((g for g in gates if g["name"] == bound.get(u["id"], g["name"])), key=lambda g: _d(_p(u), g["pos"]))
            in_throat = _d(_p(u), near["pos"]) <= GQ_THROAT_M
            if melee_out(u) and not in_throat:
                continue                # NR1: a unit in melee outside the throat keeps its old orders
            cands.append((u, near, in_throat))
        # 1. admission: one head per free gate; a unit already in a free throat first, else the nearest one
        for g in sorted(gates, key=lambda g: g["name"]):
            s = self.gates[g["name"]]
            mine = [c for c in cands if bound.get(c[0]["id"], g["name"]) == g["name"]]
            if s.get("head") or not mine or g["name"] in hold:
                continue
            pick = min(mine, key=lambda c: (now - self.gave_up.get(c[0]["id"], -99999) < GQ_HEAD_MAX_S,
                                             not (c[2] and c[1]["name"] == g["name"]), _d(_p(c[0]), g["pos"])))
            cands.remove(pick)
            u = pick[0]
            self.gates[g["name"]] = {"head": u["id"], "since": now, "p0": _p(u), "t0": now}
            out[u["id"]] = ("admit", g["name"])
            log("GQ1: %s admitted to %s (%.0f m away, throat free), %d wait" % (
                u["id"], g["name"], _d(_p(u), g["pos"]), len(cands)))
        # 2. the docked towers and ladders (existing follow mechanism), nearest waiting units first
        for k, dk in sorted(docked.items()):
            have = sum(1 for f in follow.values() if f.get("k") == k) + sum(
                1 for v in out.values() if v == ("climb", k))
            room = min(GQ_TOWER_UNITS - have, GQ_TOWER_TOTAL - self.tower_sent.get(k, 0))
            free = [c for c in cands if c[0]["id"] not in no_follow]
            free.sort(key=lambda c: _d(_p(c[0]), dk["to"]))
            for c in free[:max(0, room)]:
                cands.remove(c)
                out[c[0]["id"]] = ("climb", k)
                self.tower_sent[k] = self.tower_sent.get(k, 0) + 1
        # 3. the others wait at their gate (outside the throat)
        for u, g, _t in cands:
            out[u["id"]] = ("wait", g["name"])
        return out

    def wait_log(self, now, name, n, where, log):
        """Rate-limited "units wait" line per gate."""
        if n and (now - self.log_t.get(name, -9999) >= GQ_LOG_S or n != self.wait_n.get(name)) and \
                now - self.log_t.get(name, -9999) >= 3:
            self.log_t[name], self.wait_n[name] = now, n
            log("GQ1: %d units wait for %s at %s" % (n, name, where))


def hold_point(g, stage, is_inside=None):
    """Point GQ_HOLD_M outside the gate: along gate -> outside point, else gate -> staging point."""
    gp = tuple(g["pos"])
    o = g.get("outside")
    v = (o[0] - gp[0], o[1] - gp[1]) if o else (0.0, 0.0)
    if math.hypot(*v) < 1.0:
        v = (stage[0] - gp[0], stage[1] - gp[1])
    L = math.hypot(*v)
    if L < 1.0:
        return tuple(stage)
    p = (gp[0] + v[0] / L * GQ_HOLD_M, gp[1] + v[1] / L * GQ_HOLD_M)
    if is_inside is not None and is_inside(p[0], p[1]) is True:
        return tuple(stage)
    return p


def _queue(sa):
    q = getattr(sa, "_gq1", None)
    if q is None:
        q = sa._gq1 = Queue()
    return q


def _speeds(tac, u):
    """(walk, run) in m/s from the unit data."""
    try:
        d = tac.db.get(u["type"]) or {}
    except Exception:  # noqa
        d = {}
    return float(d.get("speed_walk") or GQW_WALK), float(d.get("speed_run") or GQW_RUN)


def _free(sa, units):
    """Foot TWAI can send: no burn job, no way up a tower, not left to the game AI (its orders are dropped)."""
    no = set((getattr(sa, "burn", None) or {}).get("units") or ()) | set(getattr(sa.tac, "hands_off", None) or ()) | set(sa.follow)
    return [u for u in units if u["id"] not in no]


def breaking(q, st, gates, now):
    """[(seconds to the break, gate)] of the closed gates whose health falls (a ram, fire or artillery at work)."""
    out = []
    for g in gates:
        h = ((st.get("buildings") or {}).get(g.get("k")) or {}).get("health")
        if h is None:
            continue
        seq = q.hp[g["k"]] = [x for x in q.hp.get(g["k"], []) if now - x[0] <= GQW_FALL_S] + [(now, float(h))]
        top = max(seq, key=lambda x: (x[1], x[0]))      # the last tick at the highest health of the window
        if h > 0 and top[1] - h >= GQW_FALL_MIN and now > top[0]:
            out.append((h * (now - top[0]) / (top[1] - h), g))
    return sorted(out, key=lambda x: x[0])


def forward(sa, st, foes, rest, stage, add):
    """GQ1c a: hook in SiegeAttack.step while no gate is open (assault, breach): the waiting foot goes to the hold point
    of the gate that is about to break. Units without an order here keep the staging line."""
    tac, now, c = sa.tac, st["tick"], sa.tac.city
    q = _queue(sa)
    due = breaking(q, st, [g for g in c.gates if g.get("k") is not None], now)
    f = q.fwd
    if f and any(g["name"] == f["gate"]["name"] for _t, g in due):
        f["seen"] = now
    elif f and now - f["seen"] > GQW_FALL_LOST_S:
        tac.log("GQ1: the health of %s does not fall any more: the foot goes back to the staging line" % f["gate"]["name"])
        q.fwd = f = {}
    units = [u for u in _free(sa, rest) if sa.kinds.get(u["id"]) not in ("tower", "ram", "engine") or u["id"] in sa.no_equip]
    units = [u for u in units if not tac.contacts(u, [e for e in foes if c.is_inside(e["x"], e["z"]) is not True])]
    if not units or not (due or f):
        return
    if not f:
        t, g = due[0]
        p = hold_point(g, stage, c.is_inside)
        need = max(_d(_p(u), p) / _speeds(tac, u)[0] for u in units)
        h = q.hp[g["k"]][-1][1]
        if t > need + GQW_EARLY_S and h > GQW_LOW:
            return
        q.fwd = f = {"gate": g, "seen": now, "run": False}
        tac.log("GQ1: %s breaks in about %d s (health %.2f): %s go to the hold point (%.0f, %.0f), %d s on foot" % (
            g["name"], t, h, ", ".join(u["id"] for u in units), p[0], p[1], need))
    g = f["gate"]
    p = hold_point(g, stage, c.is_inside)
    t = next((x for x, y in due if y["name"] == g["name"]), None)
    far = max(_d(_p(u), p) / _speeds(tac, u)[0] for u in units)
    f["run"] = far * GQW_WALK > GQW_NEAR_M and (f["run"] or (t is not None and far > t + GQW_EARLY_S))
    add({"name": "GQ ready %s" % g["name"], "units": [u["id"] for u in units], "task": "move", "to": list(p),
         "shape": "line", "face": list(g["pos"]), "run": bool(f["run"]), "engage_within_m": 40},
        "goes to %s, which is about to break (the foot goes in as one group)" % g["name"])


def _at_gate(u, g, p):
    return _d(_p(u), p) <= GQW_NEAR_M or _d(_p(u), g["pos"]) <= GQW_CREW_M


def _say_wave(tac, w, text):
    if w.get("said") != text:
        w["said"] = text
        tac.log("GQ1: " + text)


def _fighting(sa, st, own):
    c = sa.tac.city
    return [i for i, u in sorted(own.items()) if u.get("kind") == "inf" and c.is_inside(u["x"], u["z"]) is True
            and RK.in_melee(sa, st, u)]


def _new_wave(sa, st, q, g, units, own, opened, stage, entry):
    """The wave of gate g, which just opened. The first gate: the foot in reach. A further gate: the foot nearer to it than
    to the other open gates; when that is one unit alone, the nearest one of another wave that keeps two."""
    tac, now, c = sa.tac, st["tick"], sa.tac.city
    eta = lambda u, x: _d(_p(u), hold_point(x, stage, c.is_inside)) / _speeds(tac, u)[1]   # noqa: E731
    second = bool(q.waves)
    ids = {u["id"]: eta(u, g) for u in units if eta(u, g) <= GQW_WAIT_S and (
        not second or all(eta(u, g) < eta(u, x) for x in opened if x is not g))}
    if second:
        ids = {i: t for i, t in ids.items() if not any(i in w["ids"] and w["done"] is None and w["go"] is not None
                                                       for w in q.waves.values())}
        give = [(eta(own[i], g), i) for w in q.waves.values() if w["done"] is None for i in w["ids"]
                if i in own and i not in ids and i not in w["in"] and i in {u["id"] for u in units} and i not in w["crew"]
                and q.gates.get(w["gate"], {}).get("head") != i and len([x for x in w["ids"] if x in own]) > 2]
        if len(ids) == 1 and give and min(give)[0] <= GQW_WAIT_S:
            ids[min(give)[1]] = min(give)[0]
        for w in q.waves.values():
            w["ids"] -= set(ids)
    w = {"gate": g["name"], "ids": set(ids), "t0": now, "go": None, "done": None, "slot": {}, "in": {}, "second": second,
         "crew": {i for i in ids if _d(_p(own[i]), g["pos"]) <= GQW_CREW_M},
         "until": now + min(GQW_WAIT_S, max(list(ids.values()) or [0]) + GQW_EARLY_S)}
    q.waves[g["name"]] = w
    fight = _fighting(sa, st, own)
    if not ids or (not second and (fight or len(ids) < 2)):
        w["go"] = w["done"] = now
        if ids:
            _say_wave(tac, w, "no wave at %s: %s" % (g["name"], "%s fights inside already, the others follow at once" % fight[0]
                                                    if fight else "no second foot unit in reach"))
    else:
        _say_wave(tac, w, "wave at %s%s: %s go in together" % (g["name"], " (second entry)" if second else "",
                                                             ", ".join(sorted(ids))))
    return w


def _ready(sa, st, foes, w, g, own, p):
    """Why the wave may go in now, or None."""
    tac, now, c = sa.tac, st["tick"], sa.tac.city
    out = [own[i] for i in w["ids"] if i in own and i not in sa.follow]
    near = [u for u in out if _d(_p(u), p) <= GQW_NEAR_M or _d(_p(u), g["pos"]) <= GQW_CREW_M
            or c.is_inside(u["x"], u["z"]) is True]
    hit = [u["id"] for u in near if RK.in_melee(sa, st, u)]
    if hit:
        return "%s is in melee" % hit[0]
    if w["second"] and len(out) < 2:
        pack = [u["id"] for u in own.values() if u.get("kind") == "cav" and _d(_p(u), g["pos"]) <= GQW_IN_FOE_M
                and not tac.is_general(u)]
        if len(pack) >= 2:
            return "the riders %s are there" % ", ".join(sorted(pack))
        at = tuple(sa.inner_target(g))
        guard = [e["id"] for e in foes if not e.get("routing") and tac.elevated(e) is not True and _d(_p(e), at) <= GQW_IN_FOE_M]
        main = [u for u in own.values() if u.get("kind") == "inf" and u["id"] not in w["ids"]
                and c.is_inside(u["x"], u["z"]) is True]
        if not guard and len(main) >= 2:
            return "the main group is inside, nobody holds the gate"
        _say_wave(tac, w, "%s waits at %s, alone it does not go in (%s)" % (
            ", ".join(sorted(w["ids"])), g["name"], "%s behind the gate" % ", ".join(sorted(guard)) if guard
            else "the main group is not inside yet"))
        return None
    if len(near) >= GQW_SHARE * len(out):
        return "all there"
    return "time is up" if now >= w["until"] else None


def held(sa, uid):
    """Hook in SiegeAttack.gate_update: True while uid waits in front of its gate for its wave (it is no unit that
    "stays outside", a taken gate stays open)."""
    q = getattr(sa, "_gq1", None)
    return bool(GQW_ON and q is not None and any(w["go"] is None and uid in w["ids"] for w in q.waves.values()))


def waiting(sa, gate_name, now=None, exclude=()):
    """GHW1: uids of own units GQ1 keeps waiting for or admitting through gate_name in the latest decisions (GQ1 "wait" /
    "admit", GQ1c waves held in front of the gate, GQ1b riders and general). Decisions older than GHW1_AGE ticks before
    now are ignored. [] when GQ1 has no state or anything goes wrong."""
    try:
        q = getattr(sa, "_gq1", None)
        if q is None:
            return []
        out = set()
        last = getattr(q, "last", None)
        if last is not None and (now is None or now - last[0] <= GHW1_AGE):
            out |= {uid for uid, (kind, info) in last[1].items() if kind in ("wait", "admit") and info == gate_name}
            if GQW_ON:
                for w in q.waves.values():
                    if w.get("gate") == gate_name and w.get("go") is None and w.get("done") is None:
                        out |= set(w.get("ids") or ())
        mt = getattr(q, "m_t", None)
        if mt is not None and getattr(q, "m_entry", None) == gate_name and (now is None or now - mt <= GHW1_AGE):
            out |= set(getattr(q, "m_wait", None) or ())
        return sorted(out - set(exclude))
    except Exception:
        return []


def wave_step(sa, st, foes, q, opened, units, stage, entry):
    """GQ1c b: one wave per open gate. Returns (names of the gates that admit nobody this tick, {uid: its gate})."""
    tac, now, c = sa.tac, st["tick"], sa.tac.city
    by = {g["name"]: g for g in opened}
    for n in [n for n in q.waves if n not in by]:
        q.waves.pop(n)             # closed again (a taken gate flickers)
        q.pass_m.pop(n, None)
    own = {u["id"]: u for u in tac.own(st) if (u.get("men") or 0) > 0 and not u.get("routing")}
    eta = lambda u, g: _d(_p(u), hold_point(g, stage, c.is_inside)) / _speeds(tac, u)[1]   # noqa: E731
    q.seen_in = getattr(q, "seen_in", set()) | {i for i, u in own.items() if c.is_inside(u["x"], u["z"]) is True}
    units = [u for u in units if u["id"] not in q.seen_in]   # been inside: the city fight leads it (the inside test has holes)
    new = [g for g in opened if g["name"] not in q.waves]
    if not q.waves and units:      # the first gate: where most of the foot gets in time, then the entry gate
        new.sort(key=lambda g: (-sum(1 for u in units if eta(u, g) <= GQW_WAIT_S), g is not entry))
    if q.waves or units:
        for g in new:
            _new_wave(sa, st, q, g, units, own, opened, stage, entry)
    hold, bound = set(), {}
    for n, w in q.waves.items():
        if w["done"] is not None:
            continue
        g = by[n]
        if w["go"] is None:
            taken = {i for x in q.waves.values() if x["done"] is None for i in x["ids"]}
            for u in units:        # foot that comes later joins the wave that still gathers at its nearest gate
                if u["id"] not in taken and eta(u, g) <= GQW_WAIT_S and min(opened, key=lambda x: eta(u, x)) is g:
                    w["ids"].add(u["id"])
                    w["until"] = max(w["until"], now + eta(u, g) + GQW_EARLY_S) if w["second"] else w["until"]
            why = _ready(sa, st, foes, w, g, own, hold_point(g, stage, c.is_inside))
            if why is not None:
                w["go"], w["n"] = now, len([i for i in w["ids"] if i in own])
                q.pass_m[n] = GQW_PASS_M
                _say_wave(tac, w, "the wave goes in through %s (%s): %s, %d s after it opened" % (
                    n, why, ", ".join(sorted(i for i in w["ids"] if i in own)), now - w["t0"]))
            else:
                hold.add(n)
        live = {i for i in w["ids"] if i in own and i not in sa.follow}
        w["in"].update({i: now for i in live if c.is_inside(own[i]["x"], own[i]["z"]) is True and i not in w["in"]})
        left = live - set(w["in"])
        if not live or (w["go"] is not None and (now - w["go"] >= GQW_ENTER_S * max(1, w["n"]) or (
                not left and all(_d(_p(own[i]), g["pos"]) > GQW_PASS_M for i in live)))):
            w["done"] = now
            hold.discard(n)
            q.pass_m.pop(n, None)
            if live:
                _say_wave(tac, w, "the wave is in %s (%d units in %d s%s): they attack together" % (
                    n, len(set(w["in"]) & live), now - w["go"], ", still outside %s" % ", ".join(sorted(left)) if left else ""))
            continue
        bound.update({i: n for i in left})
    return hold, bound


def _place(sa, w, g, uid):
    """Place of a wave unit behind the gate: the first one farthest in."""
    i = w["slot"].setdefault(uid, len(w["slot"]))
    d = GQW_IN_M + GQW_IN_STEP_M * max(0, w.get("n", 1) - 1 - i)
    try:
        return tuple(sa.tac.inner_spot(g, d))
    except Exception:  # noqa
        return tuple(sa.inner_target(g))


def wave_orders(sa, st, foes, w, opened, res, add):
    """GQ1c c: the head of the wave goes to its place behind the gate, those inside hold their places and fight what
    comes near, until the wave is in."""
    tac, c = sa.tac, sa.tac.city
    g = next(x for x in opened if x["name"] == w["gate"])
    own = {u["id"]: u for u in tac.own(st)}
    near = [e for e in foes if not e.get("routing") and e.get("visible") is not False and e.get("kind") != "ship"
            and c.is_inside(e["x"], e["z"]) is True and tac.elevated(e) is not True]
    n = {}
    tg = None
    if GQP_ON:      # GQ1c fix 21.12. e: the units inside take the enemies near them by power, not two per enemy
        ins_u = [own[i] for i in w["ids"] if i in own and not own[i].get("routing") and (own[i].get("men") or 0)
                 and i not in sa.follow and c.is_inside(own[i]["x"], own[i]["z"]) is True and tac.elevated(own[i]) is not True]
        wok, wm = way_fn(ways(sa, st, ins_u, foes))      # the first enemy of a free, short way (not round the block)
        tg = teams(tac, ins_u, sorted(near, key=lambda e: (_d(_p(e), g["pos"]), e["id"])), way=wm,
                   ok=lambda u, e: _d(_p(e), _p(u)) <= GQW_IN_FOE_M and wok(u, e) and wm(u, e) <= GQN_WAVE_M, old=w.setdefault("tg", {}),
                   mem=w.setdefault("tm", {}), rest="near", why="behind %s" % g["name"]) if ins_u else {}
        w["tg"] = dict(tg)
    for uid in sorted(w["ids"], key=lambda i: w["slot"].get(i, 99)):
        u = own.get(uid)
        if u is None or u.get("routing") or not (u.get("men") or 0) or uid in sa.follow:
            continue
        ins = c.is_inside(u["x"], u["z"]) is True
        if not ins and res.get(uid) != ("admit", g["name"]):
            continue
        if ins and tac.elevated(u) is True:
            continue
        p = _place(sa, w, g, uid)
        if ins:
            es = sorted((e for e in near if _d(_p(e), _p(u)) <= GQW_IN_FOE_M), key=lambda e: _d(_p(e), _p(u)))
            if tg is not None:
                e = next((x for x in es if x["id"] == tg.get(uid)), None)
            else:
                e = next((e for e in es if n.get(e["id"], 0) < 2), es[0] if es else None)
            if e is not None:
                n[e["id"]] = n.get(e["id"], 0) + 1
                add({"name": "GQ in %s" % uid, "units": [uid], "task": "attack", "target": e["id"], "run": True,
                     "on_target_lost": "halt"}, "holds the inner side of %s, fights %s" % (g["name"], e["id"]))
                continue
        wps = [] if ins else [list(g["pos"])]
        if wps and g.get("outside") and _d(_p(u), g["pos"]) > GQW_CREW_M:
            wps.insert(0, list(g["outside"]))
        add({"name": "GQ in %s" % uid, "units": [uid], "task": "move", "to": list(p), "shape": "free",
             "positions": [{"unit": uid, "x": p[0], "z": p[1]}], "waypoints": wps, "run": True, "engage_within_m": 40},
            "goes in through %s with the wave, place behind the gate" % g["name"])


def step(sa, st, foes, rest, opened, stage, entry, add, cav=()):
    """Adapter for twai_siege.SiegeAttack.step (breach/city, a gate open): decides for the outside foot in rest (cav:
    the free riders, only for the supporters of a second gate, GQ1c fix f)."""
    tac, now, c = sa.tac, st["tick"], sa.tac.city
    q = _queue(sa)
    own = {u["id"]: u for u in tac.own(st)}
    burn = set((getattr(sa, "burn", None) or {}).get("units") or ())
    sent = supporters(sa, st, foes, _free(sa, rest), opened, stage, add, cav)   # GQ1c fix 21.12. f: second gate in time
    rest = [u for u in rest if u["id"] not in sent]
    hold, bound = wave_step(sa, st, foes, q, opened, _free(sa, rest), stage, entry) if GQW_ON else ((), {})
    res = q.decide(now, opened, own, _free(sa, rest) if GQW_ON else [u for u in rest if u["id"] not in burn],
                   inside=lambda u: c.is_inside(u["x"], u["z"]) is True,
                   melee=lambda u: bool(tac.contacts(u, foes)),
                   melee_out=lambda u: bool(tac.contacts(u, [e for e in foes if c.is_inside(e["x"], e["z"]) is not True])),
                   docked=sa.docked, follow=sa.follow, no_follow=sa.no_follow, log=tac.log, hold=hold, bound=bound)
    q.last = (now, dict(res))      # GHW1: the decisions of this tick, read by waiting()
    for w in [w for w in q.waves.values() if w["go"] is not None and w["done"] is None]:
        wave_orders(sa, st, foes, w, opened, res, add)
        res = {uid: v for uid, v in res.items() if not (uid in w["ids"] and v == ("admit", w["gate"]))}
    by_gate = {g["name"]: g for g in opened}
    waits = {}
    for uid, (kind, info) in sorted(res.items()):
        if kind == "climb":
            dk = sa.docked[info]
            sa.follow[uid] = {"k": info, "to": dk["to"], "since": now, "gq": True}
            tac.log("GQ1: %s sent over the docked equipment at wall piece %d (a gate is open, to (%.0f, %.0f))" % (
                uid, info, dk["to"][0], dk["to"][1]))
        elif kind == "admit" and entry is not None and info != entry["name"]:
            g = by_gate[info]
            tg = sa.inner_target(g)
            add({"name": "GQ gate %s" % uid, "units": [uid], "task": "move", "to": list(tg), "shape": "free",
                 "positions": [{"unit": uid, "x": tg[0], "z": tg[1]}], "run": True, "engage_within_m": 40,
                 "waypoints": [list(g["outside"])] if g.get("outside") else []},
                "goes in through %s (one unit after another)" % info)
        elif kind == "wait":
            waits.setdefault(info, []).append(uid)
    for name, ids in sorted(waits.items()):
        g = by_gate[name]
        jam = q.gates.get(name, {}).get("jam")
        if GQW_ON:
            jam = jam and now - jam >= GQW_JAM_S     # GQ1c d: no way back of 170 m for a jam of a few seconds
        jam = bool(jam)
        p = tuple(stage) if jam else hold_point(g, stage, c.is_inside)
        w = q.waves.get(name)
        if w is not None and w["go"] is None:      # GQ1c: the ram crew stays in front of the gate until the group is there
            for uid in [i for i in ids if _d(_p(own[i]), g["pos"]) <= GQW_CREW_M and _d(_p(own[i]), p) > GQW_NEAR_M / 2]:
                ids.remove(uid)
                add({"name": "GQ hold %s" % uid, "units": [uid], "task": "halt", "engage_within_m": 40},
                    "holds in front of %s until the group is there" % name)
            if not ids:
                continue
        add({"name": "GQ wait %s" % name, "units": ids, "task": "move", "to": list(p), "shape": "line",
             "face": list(g["pos"]), "engage_within_m": 40,
             "run": bool(w is not None and w["done"] is None and any(_d(_p(own[i]), p) > GQW_NEAR_M for i in ids))},
            "waits out of the throat of %s (one unit after another%s)" % (name, ", the gate is jammed" if jam else ""))
        q.wait_log(now, name, len(ids), "the staging point (gate jammed)" if jam else "the hold point (%.0f, %.0f)" % p,
                   tac.log)
    return res


def mounted(sa, st, foes, cav, general, entry, add):
    """GQ1b adapter for SiegeAttack._other_groups (phase city, entry gate open): returns the ids of the riders and the
    general that may get their gate-bound orders this tick (inside already, the gate's head, a newly admitted rider, the
    general while the gate is free). Riders in melee with enemies outside keep their orders (task keep). The others get
    their outside slots from the old code (ids not returned). Records the waiting ones for directive_busy."""
    tac, now, c = sa.tac, st["tick"], sa.tac.city
    q = getattr(sa, "_gq1", None)
    if q is None:
        q = sa._gq1 = Queue()
    name, gp = entry["name"], tuple(entry["pos"])
    s = q.gates.setdefault(name, {})
    out_foes = [e for e in foes if c.is_inside(e["x"], e["z"]) is not True]
    ok, wait, cands = set(), set(), []
    sup = support_ids(sa)
    for u in list(cav) + list(general):
        uid = u["id"]
        if uid in sup:
            continue                    # GQ1c fix f: kept for the second gate: outside slot until it leaves
        if c.is_inside(u["x"], u["z"]) is True or s.get("head") == uid:
            ok.add(uid)
        elif u in cav and tac.contacts(u, out_foes):
            add({"name": "GQ keep %s" % uid, "units": [uid], "task": "keep"},
                "fights outside the city: keeps its melee (GQ1b, NR1)")
        elif u in cav:
            cands.append(u)
        elif not s.get("jam") and not s.get("head"):
            ok.add(uid)                 # the general goes to the hold point, out of the throat
        else:
            wait.add(uid)
    import twai_siegecav as SCV     # SCV1: riders only once the foot holds the gate area and pins an enemy inside
    pick = SCV.fresh(sa, now, cands)    # SCV1: not again right after it gave the gate back (no free way)
    if pick and not s.get("jam") and not s.get("head") and SCV.may_admit(sa, st, foes, entry):
        u = min(pick, key=lambda v: _d(_p(v), gp))
        cands.remove(u)
        q.gates[name] = {"head": u["id"], "since": now, "p0": _p(u), "t0": now}
        ok.add(u["id"])
        tac.log("GQ1: %s (cavalry) admitted to %s (%.0f m away, throat free), %d riders wait" % (
            u["id"], name, _d(_p(u), gp), len(cands)))
    wait |= {u["id"] for u in cands}
    q.m_wait, q.m_entry, q.m_t = wait, name, now
    q.m_foes_in = {e["id"] for e in foes if c.is_inside(e["x"], e["z"]) is True}
    if wait:
        s = q.gates.get(name, {})
        q.wait_log(now, name + " (riders/general)", len(wait), "their slots outside (%s)" % (
            "the gate is jammed" if s.get("jam") else "%s is in the throat" % s.get("head") if s.get("head") else
            "the foot holds no gate area or pins no enemy yet, SCV1"), tac.log)
    return ok


def directive_busy(sa, uid):
    """GQ1b hook in SiegeAttack.crew_busy: reason why Claude's directive for a waiting rider or the general is refused
    (its enemy or point lies inside the city while the entry gate is jammed or its throat held), else None."""
    q = getattr(sa, "_gq1", None)
    if q is None or uid not in getattr(q, "m_wait", ()):
        return None
    s = q.gates.get(q.m_entry) or {}
    import twai_siegecav as SCV     # SCV1: also while the gate is closed for riders (no pinned enemy, gate area not held)
    shut = SCV.SCV1_ON and ((getattr(sa, "_scv1", None) or {}).get("open") or {}).get(q.m_entry) is False
    if not s.get("jam") and s.get("head") in (None, uid) and not shut:
        return None
    d = (getattr(sa.tac, "directives", None) or {}).get(uid)
    d = d[0] if d else None
    if not d or d.get("action") not in ("attack", "move", "assault"):
        return None
    if d.get("target") is not None:
        inner = d.get("target") in q.m_foes_in
    else:
        x, z = d.get("x"), d.get("z")
        inner = x is not None and z is not None and sa.tac.city.is_inside(x, z) is True
    if not inner:
        return None
    return "%s waits outside: %s is %s (GQ1: one unit after another through the gate, riders never climb)" % (
        uid, q.m_entry, "jammed" if s.get("jam") else "held by %s in its throat" % s.get("head") if s.get("head") not in
        (None, uid) else "closed for riders until own foot holds it and pins an enemy inside, SCV1")


# ---------------------------------------------------------------- GQ1c fix 21.12. e: teams by power (GQP_ON)
def _pw(tac, x):
    """STR1 power of a unit (ratio_power: stats with the global switch, else men); never zero."""
    try:
        import twai_strength as STR1M
        v = float(STR1M.ratio_power(tac, x) or 0.0)
    except Exception:  # noqa
        v = float(x.get("men") or 0.0)
    return max(v, 1e-6)


def ways(sa, st, units, foes, entry=None):
    """GQ1c g: {uid: {eid: way}} over the street net, only the FIRST enemy of each free way; way = {"L" metres, "K" knots
    to walk, "direct" True: no walk needed}. None: no street net (straight lines as before); a unit without a place on
    the net or without any way has no entry. Uses twai_streets (Spread.start, fronts, front_edges, sides)."""
    c = sa.tac.city
    if not GQN_ON or not getattr(c, "nodes", None):
        return None
    try:
        import twai_dplroute as DPC
        import twai_heavyfoot as HV
        import twai_route as RT
        import twai_streets as STR
        sp = getattr(sa, "spread", None) or STR.Spread()
        live = STR.Spread.live(sa, foes)
        F = STR.fronts(c, live)
        on = {f["id"] for fr in F.values() for f in fr["foes"]}
        eby = {e["id"]: e for e in STR.edges(c)}
        extra, out = DPC.foot_extra(c, None), {}
        shut = {k: STR.front_edges(c, fr) for k, fr in F.items()}
        cen = lambda n: tuple(c.nodes[n]["c"])   # noqa: E731

        def put(w, e, L, K, direct):
            if e["id"] not in w or L < w[e["id"]]["L"]:
                w[e["id"]] = {"L": L, "K": K, "direct": direct}
        for u in units:
            if sa.tac.elevated(u) is True:
                continue
            p, w, late = _p(u), {}, []
            slow = HV.on(sa) and HV.is_heavy_slow(sa.tac, u, sa)      # HV1: heavy slow foot walks no long way round
            k0, src, pre, _ref = sp.start(sa, u, entry)
            if k0 is None:
                continue
            for e in live:              # touching him, or he stands off the net: no way to plan
                if _d(p, _p(e)) <= STR.SN_CONTACT_M or e["id"] not in on:
                    put(w, e, _d(p, _p(e)), [], True)
            src, here = dict(src), F.get(k0)
            if here is not None and not pre:        # his front is on the unit's own street or area
                e = min(here["foes"], key=lambda f: (_d(p, _p(f)), f["id"]))
                put(w, e, _d(p, _p(e)), [], True)
                if here["edge"] is None:
                    out[u["id"]] = w
                    continue                        # in the same area: nothing leads past him
                for n in list(src):                 # the end of the street behind him is closed, the other one is free
                    if any(_d(_p(f), cen(n)) < _d(p, cen(n)) for f in here["foes"]):
                        src.pop(n)
            for k, fr in F.items():
                if k == k0 and not pre:
                    continue
                shut_n = {f2["node"] for k2, f2 in F.items() if k2 != k and f2["node"] is not None}
                s2 = {n: d for n, d in src.items() if n not in shut_n}
                if not s2:
                    continue
                av = {i for k2, ids in shut.items() if k2 != k for i in ids}
                opts = [dict(o) for o in STR.sides(c, fr, s2, extra, av)]
                if fr["node"] in s2:                # the front's area is next to the unit
                    opts.append({"L": s2[fr["node"]], "es": [], "end": fr["node"], "last": True})
                for o in opts:
                    es = o["es"]
                    if es and k0[0] == "e" and es[0]["id"] == k0[1] and here is not None:
                        continue                    # back along the own street through him
                    tip = tuple(es[-1]["pt"]) if es and not o["last"] else cen(o["end"])
                    e = min(fr["foes"], key=lambda f: (_d(_p(f), tip), f["id"]))
                    if es:
                        first = cen(es[0]["frm"]) if s2.get(es[0]["frm"], 0.0) > RT.RT_KNOT_MIN_M else None
                        K = RT.knots(c, es, first, last_node=o["last"])
                    else:
                        K = [cen(o["end"])] if fr["edge"] is not None and s2.get(o["end"], 0.0) > RT.RT_KNOT_MIN_M else []
                    K = [tuple(q) for q in pre] + [tuple(q) for q in K]
                    if es and slow and HV.long_detour(o["L"], _d(p, _p(e))):
                        continue
                    if es and o["L"] - _d(p, _p(e)) > STR.SN_MAX_EXTRA_M:
                        late.append((e, o["L"], K))     # as twai_streets: a way round this much longer only without another
                        continue
                    put(w, e, o["L"], K, not K)
            if not w and late:
                e, L, K = min(late, key=lambda q: q[1])
                put(w, e, L, K, False)
            if w:
                out[u["id"]] = w
        return out
    except Exception as ex:  # noqa
        sa.tac.log("GQ1: street ways: error %r, straight lines as before" % (ex,))
        return None


def way_fn(W):
    """(ok(u, e), metres(u, e)) of ways() for teams(); a unit without an entry counts straight lines."""
    def w_of(u):
        return (W or {}).get(u["id"])

    def ok(u, e):
        w = w_of(u)
        return w is None or e["id"] in w

    def m(u, e):
        w = w_of(u)
        return w[e["id"]]["L"] if w is not None and e["id"] in w else _d(_p(u), _p(e))
    return ok, m


def square_way(sa, st, u, foes, entry):
    """GQ1c g: knots of the free way of u to the square (streets of every front closed), [] when it needs none, False when
    each way there is blocked by a front, None without a street net or a place on it (the old square ways)."""
    c = sa.tac.city
    try:
        if not GQN_ON or not getattr(c, "nodes", None):
            return None
        import twai_dplroute as DPC
        import twai_route as RT
        import twai_streets as STR
        k0, src, pre, _ref = (getattr(sa, "spread", None) or STR.Spread()).start(sa, u, entry)
        dn = c.node_at(c.plaza[0], c.plaza[1], near_m=STR.SN_NODE_NEAR_M)
        if k0 is None or dn is None:
            return None
        F = STR.fronts(c, STR.Spread.live(sa, foes))
        shut = {i for fr in F.values() for i in STR.front_edges(c, fr)}
        bad = {fr["node"] for fr in F.values() if fr["node"] is not None}
        src = {n: d for n, d in src.items() if n not in bad}
        r = STR.path(c, src, dn, shut, DPC.foot_extra(c, None)) if src and dn not in bad else None
        if r is None:
            return False
        return [tuple(q) for q in pre] + ([tuple(q) for q in RT.knots(c, r[1], None, last_node=False)] if r[1] else [])
    except Exception as ex:  # noqa
        sa.tac.log("GQ1: way to the square of %s: error %r, the old way" % (u["id"], ex))
        return None


def attack(sa, st, u, e, W, foes, add, name, why):
    """GQ1c g: the order of u against e: along the street net knot by knot (twai_route.Walker, VIL5 walk_check inside),
    or the plain attack (no net, near him, or the walker gave the way up: straight for twai_streets.SN_RETRY_S)."""
    uid, now = u["id"], st["tick"]
    plain = {"name": name, "units": [uid], "task": "attack", "target": e["id"], "run": True, "on_target_lost": "halt"}
    if not GQN_ON or not getattr(sa.tac.city, "nodes", None):
        return add(plain, why)
    try:
        import twai_route as RT
        import twai_streets as STR
        m = sa.__dict__.setdefault("_gqn", {})
        if "walker" not in m:
            m["walker"] = RT.Walker()
        wk = m["walker"]
        o, bad, seen = ((W or {}).get(uid) or {}).get(e["id"]), m.setdefault("bad", {}), m.setdefault("seen", {})
        at = STR.locate(sa.tac.city, _p(e))
        r = wk.rec.get(uid)
        s = seen.get(uid) or (None, -99, None)
        if r is not None and (r["eid"] != e["id"] or now - s[1] > 3 or (s[2] != at and o is not None)):
            wk.drop(uid)               # another target, an old walk, or he went to another street: planned anew
            r = None
        if r is None and o is not None and not o["direct"] and bad.get(uid, -1) <= now:
            r = wk.start(uid, e["id"], o["K"], now)
            sa.tac.log("GQ1: %s goes to %s by the free streets (%.0f m, %d knots, straight %.0f m)" % (
                uid, e["id"], o["L"], len(o["K"]), _d(_p(u), _p(e))))
        if r is not None:
            seen[uid] = (e["id"], now, at if o is not None or s[2] is None else s[2])
            res = wk.order(sa.tac, st, u, STR.Spread.live(sa, foes), add, name, STR.Spread.speed(sa.tac, u))
            if res not in ("gone", "stuck"):
                return None
            if res == "stuck":
                bad[uid] = now + STR.SN_RETRY_S
    except Exception as ex:  # noqa
        sa.tac.log("GQ1: street walk of %s: error %r, attacks directly" % (uid, ex))
    return add(plain, why)


def teams(tac, units, order, busy=None, ok=None, old=None, mem=None, rest=None, why="inside", way=None):
    """GQ1c e (owner 21.12.): {uid: eid} for the units against the enemies in priority order.
    busy {eid: own power already on it}, ok(u, e) may u take e, old {uid: eid} kept first while it still fits, mem a dict
    of the caller (mode and focus, logged when they change), rest "near": a unit left over takes the nearest enemy it may
    take (the old fallback of clear_step and wave_orders); else it stays without target (on to the square).
    Split: each enemy gets the nearest units until GQP_BEAT x his power, if they reach GQP_HOLD x; an enemy they
    cannot hold waits (way(u, e): metres of the way, ways(); default the straight line), the units left join the team with the lowest ratio. No enemy holdable: all onto one enemy (the
    nearest they can beat, else the one with the best ratio), kept while it lives (mem), then the next."""
    ok = ok or (lambda u, e: True)
    way = way or (lambda u, e: _d(_p(u), _p(e)))
    busy, old, mem = dict(busy or {}), dict(old or {}), mem if mem is not None else {}
    order = list(order)
    free = sorted(units, key=lambda u: u["id"])
    if not order or not free:
        return {}
    pe = {e["id"]: _pw(tac, e) for e in order}
    pu = {u["id"]: _pw(tac, u) for u in free}
    got = {e["id"]: float(busy.get(e["id"], 0.0)) for e in order}
    out = {}

    def give(u, e):
        out[u["id"]] = e["id"]
        got[e["id"]] += pu[u["id"]]
        free.remove(u)

    def cand(e):
        return [u for u in free if ok(u, e)]
    skipped = []
    for e in order:
        eid = e["id"]
        if got[eid] >= GQP_BEAT * pe[eid]:
            continue
        if got[eid] + sum(pu[u["id"]] for u in cand(e)) < GQP_HOLD * pe[eid]:
            skipped.append(e)
            continue
        while got[eid] < GQP_BEAT * pe[eid]:
            c = cand(e)
            if not c:
                break
            give(min(c, key=lambda w: (old.get(w["id"]) != eid, way(w, e), w["id"])), e)
    mode = "split" if (out or any(v > 0 for v in busy.values())) else "focus"
    focus = None
    if mode == "split" and skipped:
        for u in list(free):        # too few to hold one more way alone: they strengthen the weakest team
            tm = [e for e in order if got[e["id"]] > 0 and ok(u, e)]
            if tm:
                give(u, min(tm, key=lambda e: (got[e["id"]] / pe[e["id"]], way(u, e), e["id"])))
    elif mode == "focus":
        while free:
            cs = [e for e in order if cand(e)]
            if not cs:
                break
            tot = {e["id"]: got[e["id"]] + sum(pu[u["id"]] for u in cand(e)) for e in cs}
            far = {e["id"]: sum(way(u, e) for u in cand(e)) / len(cand(e)) for e in cs}
            beat = [e for e in cs if tot[e["id"]] >= GQP_BEAT * pe[e["id"]]]
            keep = next((e for e in cs if e["id"] == mem.get("focus")), None)
            f = keep or (min(beat, key=lambda e: (far[e["id"]], e["id"])) if beat else
                         max(cs, key=lambda e: (tot[e["id"]] / pe[e["id"]], -far[e["id"]], e["id"])))
            focus = focus or f
            for u in cand(f):
                give(u, f)
    if rest == "near":
        for u in list(free):
            c = [e for e in order if ok(u, e)]
            if c:
                give(u, min(c, key=lambda e: (way(u, e), e["id"])))
    key = (mode, focus["id"] if focus else None)
    if mem.get("said") != key and (mode == "focus" or mem.get("said") is not None):
        if mode == "focus" and focus is not None:
            tac.log("GQ1: %s too few to hold the ways %s (power %.0f against %.0f of %s, hold bar %.1f guessed): all go "
                    "onto %s first, then the next" % (", ".join(sorted(out)), why, sum(pu.values()), pe[focus["id"]],
                                                      focus["id"], GQP_HOLD, focus["id"]))
        elif mode == "split":
            tac.log("GQ1: the units %s split over the ways again (each way at least %.1f x the first enemy's power, "
                    "guessed)" % (why, GQP_HOLD))
    mem["said"], mem["mode"] = key, mode
    mem["focus"] = focus["id"] if focus else None
    return out


# ---------------------------------------------------------------- GQ1c fix 21.12. f: supporters of a second gate (GQS_ON)
def support_ids(sa):
    """GQ1c f: the units kept for a second gate that is about to break (picked when its health starts to fall)."""
    q = getattr(sa, "_gq1", None)
    return {i for x in (getattr(q, "sup", None) or {}).values() for i in x.get("ids", ())}


def supporters(sa, st, foes, units, opened, stage, add, cav=()):
    """GQ1c f: hook at the start of step() (a gate open). A closed gate that a second ram works on (an own-gate job of
    twai_ramkeep) and whose health falls gets supporters: the outside foot nearer to it than to every open gate (none:
    the one nearest to it, while two others stay for a wave that still gathers; no foot at all: the two riders of cav
    nearest to it, which _ready counts as "the riders are there", owner 21.12.: "foot plus crew, or 2 riders"). They leave when their walk to its
    hold point takes as long as the time to the break plus GQW_EARLY_S (run when late) and stay there until it opens
    (then _new_wave takes them as its second entry). Returns the ids that got an order this tick."""
    if not (GQW_ON and GQS_ON):
        return set()
    tac, now, c = sa.tac, st["tick"], sa.tac.city
    q = _queue(sa)
    mem = q.__dict__.setdefault("sup", {})
    names = {g["name"] for g in opened}
    ks = {j.get("k") for j in (getattr(sa, "jobs", None) or {}).values() if j.get("own") and j.get("k") is not None}
    gates = [g for g in (getattr(c, "gates", None) or []) if g.get("k") in ks and g["name"] not in names]
    for n in [n for n in mem if n not in {g["name"] for g in gates}]:
        mem.pop(n)
    if not gates:
        return set()
    due = {g["name"]: t for t, g in breaking(q, st, gates, now)}
    busy = {i for w in q.waves.values() if w["go"] is not None and w["done"] is None for i in w["ids"]}
    seen = getattr(q, "seen_in", set())
    out_foes = [e for e in foes if c.is_inside(e["x"], e["z"]) is not True]
    pool = [u for u in units if u["id"] not in busy and u["id"] not in seen and c.is_inside(u["x"], u["z"]) is not True
            and (sa.kinds.get(u["id"]) not in ("tower", "ram", "engine") or u["id"] in sa.no_equip)
            and not tac.contacts(u, out_foes)]
    head = {s.get("head") for s in q.gates.values()}
    rid = [u for u in cav if not u.get("routing") and (u.get("men") or 0) > 0 and not u.get("general")
           and u["id"] not in head and u["id"] not in seen and c.is_inside(u["x"], u["z"]) is not True
           and u["id"] not in (getattr(tac, "hands_off", None) or ()) and not tac.contacts(u, out_foes)
           and u["id"] not in (getattr(getattr(sa, "spread", None), "plan", None) or {})]
    by = {u["id"]: u for u in pool + rid}
    walk = lambda u, g: _d(_p(u), hold_point(g, stage, c.is_inside)) / _speeds(tac, u)[0]   # noqa: E731
    sent = set()
    for g in gates:
        n = g["name"]
        m = mem.get(n)
        if n in due:
            m = mem.setdefault(n, {"ids": set(), "go": False, "seen": now})
            m["seen"] = now
        elif m is None or now - m["seen"] > GQW_FALL_LOST_S:
            mem.pop(n, None)
            continue
        ids = [i for i in m["ids"] if i in by and i not in sent]
        if not ids:
            near = [u for u in pool if u["id"] not in sent and all(walk(u, g) < walk(u, x) for x in opened)]
            if not near:
                gather = [w for w in q.waves.values() if w["go"] is None]
                left = [u for u in pool if u["id"] not in sent]
                if left and (not gather or len(left) >= 3):
                    near = [min(left, key=lambda u: (walk(u, g), u["id"]))]
            if not near and not pool and len(rid) >= 4:     # no foot left outside: two riders (the pack keeps two)
                near = sorted(rid, key=lambda u: (walk(u, g), u["id"]))[:2]
            ids = sorted(u["id"] for u in near)
            m["ids"] = set(ids)
        if not ids:
            continue
        t = due.get(n)
        need = max(walk(by[i], g) for i in ids)
        h = ((st.get("buildings") or {}).get(g.get("k")) or {}).get("health")
        if not m["go"]:
            if t is None or (t > need + GQW_EARLY_S and (h is None or h > GQW_LOW)):
                continue
            m["go"] = True
            ram = sorted(i for i, j in sa.jobs.items() if j.get("own") and j.get("k") == g.get("k"))
            tac.log("GQ1: %s breaks in about %d s (second entry, the ram of %s): %s go to its hold point, %d s on foot, "
                    "to be there %d s before it breaks" % (n, t, ", ".join(ram) or "?", ", ".join(ids), need, GQW_EARLY_S))
        for w in q.waves.values():
            if w["go"] is None:
                w["ids"] -= set(ids)
        p = hold_point(g, stage, c.is_inside)
        run = t is not None and need > t and max(_d(_p(by[i]), p) for i in ids) > GQW_NEAR_M
        add({"name": "GQ support %s" % n, "units": list(ids), "task": "move", "to": list(p), "shape": "line",
             "face": list(g["pos"]), "run": bool(run), "engage_within_m": 40},
            "goes to %s, which a second ram is about to break (arrives before it breaks, second entry)" % n)
        sent |= set(ids)
    return sent
