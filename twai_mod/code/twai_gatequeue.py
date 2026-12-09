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
Log prefix "GQ1:". All numbers are the named constants below."""
import math

GQ_THROAT_M = 25.0      # gate throat: this close to the gate position (both sides of the wall)
GQ_PROGRESS_M = 3.0     # a head in the throat that moves less than this ...
GQ_STALL_S = 8          # ... within this many seconds jams the gate
GQ_HOLD_M = 45.0        # hold point of the waiting units: this far outside the gate (out of the throat)
GQ_HEAD_MAX_S = 120     # an admitted unit that does not reach the throat in this time gives its place up
GQ_TOWER_TOTAL = 6      # GQ followers sent per docked tower or ladder while a gate is open (in total)
GQ_TOWER_UNITS = 3      # at most this many followers (old and GQ) on their way up one docked piece at a time
GQ_LOG_S = 20           # "units wait" log line per gate at most this often


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _p(u):
    return (u["x"], u["z"])


class Queue:
    """State per open gate: {"head": uid, "since", "p0", "t0", "jam"} (stored on the SiegeAttack as _gq1)."""

    def __init__(self):
        self.gates = {}
        self.tower_sent = {}     # docked piece k -> GQ followers sent there
        self.log_t = {}          # gate name -> tick of the last "wait" line
        self.wait_n = {}         # gate name -> number of waiting units at the last "wait" line
        self.gave_up = {}        # uid -> tick it gave its place up (admitted last for GQ_HEAD_MAX_S)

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
        if inside(u) and d > GQ_THROAT_M:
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

    def decide(self, now, gates, own, rest, inside, melee, docked, follow, no_follow=(), log=None, melee_out=None):
        """gates: open gates [{"name", "pos"}]; own: {id: unit} all own units alive; rest: outside foot without an
        order this tick; inside(u) -> bool; melee(u) -> bool (any enemy, jam test in the throat); melee_out(u) -> bool
        (enemies outside the city only, default melee: give up and NR1 exemption out of the throat); docked: {k: {"to": (x, z)}} docked towers/ladders;
        follow: {uid: {"k"}} current followers (never decided here). Returns {uid: (kind, info)} with kind
        "admit" (info = gate name, the unit keeps or gets the gate-bound order), "climb" (info = docked piece k),
        "wait" (info = gate name). Units not in the result keep their old orders (followers, melee outside)."""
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
            near = min(gates, key=lambda g: _d(_p(u), g["pos"]))
            in_throat = _d(_p(u), near["pos"]) <= GQ_THROAT_M
            if melee_out(u) and not in_throat:
                continue                # NR1: a unit in melee outside the throat keeps its old orders
            cands.append((u, near, in_throat))
        # 1. admission: one head per free gate; a unit already in a free throat first, else the nearest one
        for g in sorted(gates, key=lambda g: g["name"]):
            s = self.gates[g["name"]]
            if s.get("head") or not cands:
                continue
            pick = min(cands, key=lambda c: (now - self.gave_up.get(c[0]["id"], -99999) < GQ_HEAD_MAX_S,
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


def step(sa, st, foes, rest, opened, stage, entry, add):
    """Adapter for twai_siege.SiegeAttack.step (breach/city, a gate open): decides for the outside foot in rest."""
    tac, now, c = sa.tac, st["tick"], sa.tac.city
    q = getattr(sa, "_gq1", None)
    if q is None:
        q = sa._gq1 = Queue()
    own = {u["id"]: u for u in tac.own(st)}
    burn = set((getattr(sa, "burn", None) or {}).get("units") or ())
    res = q.decide(now, opened, own, [u for u in rest if u["id"] not in burn],
                   inside=lambda u: c.is_inside(u["x"], u["z"]) is True,
                   melee=lambda u: bool(tac.contacts(u, foes)),
                   melee_out=lambda u: bool(tac.contacts(u, [e for e in foes if c.is_inside(e["x"], e["z"]) is not True])),
                   docked=sa.docked, follow=sa.follow, no_follow=sa.no_follow, log=tac.log)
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
        jam = bool(q.gates.get(name, {}).get("jam"))
        p = tuple(stage) if jam else hold_point(g, stage, c.is_inside)
        add({"name": "GQ wait %s" % name, "units": ids, "task": "move", "to": list(p), "shape": "line",
             "face": list(g["pos"]), "engage_within_m": 40},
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
    for u in list(cav) + list(general):
        uid = u["id"]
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
    q.m_wait, q.m_entry = wait, name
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
