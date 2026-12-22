"""twai_streets.py - package SN (street net), 2026-11-11. Siege attack inside the town: the army splits over the game's
street net (twai_stadt.CityModel) instead of all taking the shortest way to the nearest enemy (finding
claude/Befund_Stadtnetz_Angriff_1111.md). Enemies on the same node or street are one front. A street side takes only as
many units as its width allows; those attack at once with the old orders (owner 11.11.), the fastest of the rest walk
round by other streets to the front's other side, what is left keeps the old orders ("not all"). Cavalry never rides
frontally into spears: missiles and the general first, then the rear of a pinned front, else the square. capture gate
(owner 11.11.): one unit stands or fights at a gate until it is taken AND no enemy is within SN_GATE_FREE_M.
Hooks: twai_siege.SiegeAttack.step, switch twai_siege.ATT_SPREAD. No import of twai_tactics / twai_siege (no cycle)."""
import heapq
import math
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed
import twai_throat as THR      # THR1: spears in the gate throat close it for riders (switch THR.THR1_ON)

import twai_heavyfoot as HV   # HV1: heavy slow foot, no long ways round (switch HV.HEAVYFOOT_ON)
import twai_dplroute as DPC   # DPL3c: streets with a trap are closed for riders (switch DPC.DPL3C_ON)
import twai_dplthru as DPT    # DPL6: a rider-heavy army with no way round the traps rides through them (switch DPT.DPL6_ON)

SN_UNIT_W = 25.0          # one unit fights across this much street width
SN_BEHIND = 1             # ... plus this many units behind the fighting ones, per side of a front
SN_NODE_W = 50.0          # width taken for a front on a node (an open area)
SN_CONTACT_M = 30.0       # an own unit this close to an enemy of the front is in the fight (it is never pulled out)
SN_REACH_M = 200.0        # a unit belongs to the nearest front within this distance
SN_MAX_EXTRA_M = 450.0    # a way round may be this much longer than the direct way (Brundisium West gate: 443 against 42 m)
SN_NEAR_M = 45.0          # at the end of the way round: attack from this distance
SN_ENGAGE_M = 25.0        # on the way round a unit fights only what comes this close
SN_SLACK = 2.0            # time limit of a way round = length / run speed * SN_SLACK + 20 s, then the old direct orders
SN_RETRY_S = 60           # ... and no new way round for that unit for this long
SN_FOE_COST_M = 300.0     # a street with other enemies on it counts this much longer (closed for cavalry if spears)
SN_NODE_NEAR_M = 80.0     # a point on no node and no street: the nearest node centre within this distance
SN_ROUTE_SHARE = 0.5      # RT: at most this share of the foot walks a route at the same time (the rest fights in front)
SN_GATE_FREE_M = 40.0     # capture gate: until the gate is taken and no enemy is this close to it (owner 11.11.)
SN_GATE_PASS_M = 70.0     # a way round that passes this close to a closed gate's inner side sends one unit to capture it
SN_GATE_AT_M = 30.0       # the capturer stands at the gate within this distance
SN_CAP_MAX_S = 150        # a second gate not taken this long after the capturer arrived is given up
GHW1_ON = True          # GHW1 21.12. (owner): the holder of a taken gate stays while own units still wait outside for it
SN_VIL_ON = True          # SN fix 09.12. (owner): TWAI attacks a village: the foot inside the ring walks the street net like in a
#                           walled city (VilAttack, Spread), the village has no wall: the entries are all its gaps (VIL1)
SN_VIL_OUT_M = 40.0       # a gap's "outside" point lies this far out along its outward direction (the riders' spots)
SN_VIL_HOLD_M = 60.0      # chosen: mass attack gap ranking: a gap his whole foot holds costs this much way more (stats share)


from twai_unitq import dist_pt as dist


from twai_unitq import xz_pos as pos


def edges(c):
    return list(getattr(c, "streets", None) or []) + list(getattr(c, "links", None) or [])


def _seg_d(p, a, b):
    dx, dz = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / ((dx * dx + dz * dz) or 1e-9)))
    return dist(p, (a[0] + t * dx, a[1] + t * dz))


def edge_dist(e, p):
    ln = e.get("line") or []
    if e.get("kind") != "street" or len(ln) < 2:
        return dist(p, e["pt"])
    return min(_seg_d(p, ln[k], ln[k + 1]) for k in range(len(ln) - 1))


def locate(c, p):
    """Place of a point on the street net: ("n", node id) inside a node outline, ("e", edge id) on a street (within half
    its width + 10 m of its centre line), else the nearest node centre within SN_NODE_NEAR_M, else None."""
    n = c.node_at(p[0], p[1])
    if n is not None:
        return ("n", n)
    es = edges(c)
    if es:
        e = min(es, key=lambda x: edge_dist(x, p))
        if edge_dist(e, p) <= max(15.0, (e.get("width") or 30.0) / 2.0 + 10.0):
            return ("e", e["id"])
    n = c.node_at(p[0], p[1], near_m=SN_NODE_NEAR_M)
    return ("n", n) if n is not None else None


def path(c, src, dst, avoid=(), extra=None):
    """Shortest way from the start nodes src {node: metres already walked} to node dst over streets and connection edges.
    avoid: edge ids left out; extra: {edge id: metres added}. Returns (metres, [edge dicts with frm, to]) or None."""
    adj = {}
    for e in edges(c):
        if e["id"] in avoid:
            continue
        adj.setdefault(e["a"], []).append((e["b"], e))
        adj.setdefault(e["b"], []).append((e["a"], e))
    best, prev, q = dict(src), {}, [(d, n) for n, d in src.items()]
    heapq.heapify(q)
    while q:
        d, n = heapq.heappop(q)
        if n == dst:
            break
        if d > best.get(n, 1e18):
            continue
        for m, e in adj.get(n, []):
            nd = d + e["len"] + ((extra or {}).get(e["id"], 0.0))
            if nd < best.get(m, 1e18):
                best[m], prev[m] = nd, (n, e)
                heapq.heappush(q, (nd, m))
    if dst not in best:
        return None
    out, n = [], dst
    while n in prev:
        p, e = prev[n]
        out.append(dict(e, frm=p, to=n))
        n = p
    return best[dst], list(reversed(out))


def fronts(c, foes):
    """Enemies grouped by the node or street they stand on: {key: {key, foes, c (centre), edge, node, width}}."""
    eby = {e["id"]: e for e in edges(c)}
    out = {}
    for f in foes:
        k = locate(c, pos(f))
        if k is None:
            continue
        fr = out.setdefault(k, {"key": k, "foes": [], "edge": eby.get(k[1]) if k[0] == "e" else None,
                                "node": k[1] if k[0] == "n" else None})
        fr["foes"].append(f)
    for fr in out.values():
        fr["c"] = (sum(f["x"] for f in fr["foes"]) / len(fr["foes"]), sum(f["z"] for f in fr["foes"]) / len(fr["foes"]))
        fr["width"] = (fr["edge"].get("width") if fr["edge"] else None) or SN_NODE_W
    return out


def capacity(fr):
    """Own units per side of a front: as many as fight across the street width, plus SN_BEHIND."""
    return max(1, int(round(fr["width"] / SN_UNIT_W))) + SN_BEHIND


def front_edges(c, fr):
    """Edge ids a front stands on: its street, or every edge at its node."""
    if fr["edge"] is not None:
        return {fr["edge"]["id"]}
    return {e["id"] for e in edges(c) if fr["node"] in (e["a"], e["b"])}


def round_way(c, fr, p, src, key, avoid=(), extra=None):
    """Way round to the other side of the front fr for a unit at p (start nodes src, own place key). Returns
    {"L1" direct metres, "L2" metres round, "pts" street points} or None (no other side, or the unit stands in it)."""
    fc = fr["c"]
    if fr["edge"] is not None:
        E = fr["edge"]
        A, B = E["a"], E["b"]
        ca, cb = c.nodes[A]["c"], c.nodes[B]["c"]
        av = set(avoid) | {E["id"]}
        if key == fr["key"]:      # on the same street: the far end is the one behind the enemy
            side = lambda q: dist(q, ca) - dist(q, cb)
            near, far = (A, B) if side(p) < side(fc) else (B, A)
            src, L1 = {near: dist(p, c.nodes[near]["c"])}, dist(p, fc)
        else:
            ra, rb = path(c, src, A, av, extra), path(c, src, B, av, extra)
            la = ra[0] + dist(ca, fc) if ra else None
            lb = rb[0] + dist(cb, fc) if rb else None
            if la is None and lb is None:
                return None
            near, far = (A, B) if (lb is None or (la is not None and la <= lb)) else (B, A)
            L1 = la if near == A else lb
        r = path(c, src, far, av, extra)
        if r is None:
            return None
        cf = c.nodes[far]["c"]
        return {"L1": L1, "L2": r[0] + dist(cf, fc), "pts": [tuple(e["pt"]) for e in r[1]] + [tuple(cf)], "es": r[1],
                "end": far, "last": True, "src": src}
    N = fr["node"]
    if src.get(N) == 0.0:
        return None               # in the same open area: nothing to walk round
    r1 = path(c, src, N, set(avoid), extra)
    if not r1 or not r1[1]:
        return None
    r2 = path(c, src, N, set(avoid) | {r1[1][-1]["id"]}, extra)
    if not r2 or not r2[1]:
        return None
    return {"L1": r1[0], "L2": r2[0], "pts": [tuple(e["pt"]) for e in r2[1]], "es": r2[1], "end": -1 - r2[1][-1]["id"],
            "last": False, "src": src}


def sides(c, fr, src, extra=None, avoid=()):
    """RT: every side a front can be reached from: [{"L" metres, "es" edges, "end", "last"}]. A front on a street: its two
    ends, each without walking through that street; a front in an area: the shortest way and the shortest one that arrives
    by another street. "end" names the side (node id, or -1 - edge id of the last street into an area). avoid: edge ids
    never walked (streets other enemies stand on)."""
    out = []
    if fr["edge"] is not None:
        E = fr["edge"]
        for n in (E["a"], E["b"]):
            r = path(c, src, n, set(avoid) | {E["id"]}, extra)
            if r is not None:
                out.append({"L": r[0] + dist(c.nodes[n]["c"], fr["c"]), "es": r[1], "end": n, "last": True})
        return out
    N, av = fr["node"], set(avoid)
    if src.get(N) == 0.0:
        return out
    for _i in range(2):
        r = path(c, src, N, av, extra)
        if r is None or not r[1]:
            break
        out.append({"L": r[0], "es": r[1], "end": -1 - r[1][-1]["id"], "last": False})
        av = av | {r[1][-1]["id"]}
    return out


class Spread:
    """One per SiegeAttack. plan: uid -> way round; cap: gate name -> capturer; block: uid -> tick (no way round before)."""

    def __init__(self, walker=None):
        self.plan, self.cap, self.block, self.cap_done = {}, {}, {}, set()
        self.ghw_seen = set()     # GHW1: gates whose "holder stays" line was logged for the current wait
        import twai_route as RT      # here, not at the top: twai_route imports this module
        import twai_cavroute as CR   # SN4: cavalry ways by score (switch twai_cavroute.CR_ON)
        import twai_cavapproach as CA   # SN4b: final approach, lurk (switch twai_cavapproach.CA_ON)
        import twai_siegecav as SCV     # SCV1: riders never ahead alone (switch twai_siegecav.SCV1_ON)
        self.RT, self.CR, self.CA, self.walker, self.cl_bad = RT, CR, CA, walker or RT.Walker(), {}
        import twai_cavloose as LO      # SCV1 fix 22.12.: free missiles are a target too (switch twai_cavloose.LOOSE_ON)
        self.SCV, self.LO = SCV, LO
        self.block_lo = {}        # as block, for rides at free missiles only (a stuck ride elsewhere does not bar them)

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def live(sa, foes):
        """Enemies inside on the ground that fight (not routing, visible, no ships, not on the wall)."""
        tac, c = sa.tac, sa.tac.city
        return [e for e in foes if not e.get("routing") and e.get("visible") is not False and e.get("kind") != "ship"
                and c.is_inside(e["x"], e["z"]) is True and tac.elevated(e) is not True]

    @staticmethod
    def spear(tac, e):
        """Enemy with spears or pikes (unit data, type name or role): no frontal cavalry attack."""
        d = tac.db.get(e["type"]) if e.get("type") is not None else {}
        return bool(e.get("spear") or d.get("spear") or tac.foe_role(e) in ("spear_inf", "pike_inf"))

    @staticmethod
    def speed(tac, u):
        return (tac.db.get(u["type"]).get("speed_run") or (7.0 if u.get("kind") == "cav" else 3.0))

    def start(self, sa, u, entry):
        """(own place key, start nodes, points before the net, reference point) of an own unit; outside the walls the
        net starts at the node inside the open gate. (None, {}, [], p) when it has no place."""
        c, p = sa.tac.city, pos(u)
        if c.is_inside(p[0], p[1]) is True:
            k = locate(c, p)
            if k is not None and k[0] == "n":
                return k, {k[1]: 0.0}, [], p
            e = next((x for x in edges(c) if k is not None and x["id"] == k[1]), None)
            if e is not None:
                return k, {e["a"]: dist(p, c.nodes[e["a"]]["c"]), e["b"]: dist(p, c.nodes[e["b"]]["c"])}, [], p
            return None, {}, [], p
        tg = sa.inner_target(entry) if entry is not None else None
        n = c.node_at(tg[0], tg[1], near_m=120.0) if tg is not None else None
        if n is None:
            return None, {}, [], p
        return ("n", n), {n: dist(p, tg)}, [tuple(q) for q in sa.way_in(entry)[:2]], tuple(tg)

    @staticmethod
    def march(add, name, uid, to, wps, why, engage=SN_ENGAGE_M):
        add({"name": name, "units": [uid], "task": "move", "to": list(to), "shape": "free",
             "positions": [{"unit": uid, "x": to[0], "z": to[1]}], "waypoints": [list(q) for q in wps], "run": True,
             "engage_within_m": engage}, why)

    def launch(self, sa, u, key, foes, w, pre, src, now, cav=False):
        """RT: a new way round for u to the side w (round_way / sides) of the front `key`: the street knots are remembered,
        the unit walks them one after the other (twai_route.Walker) and attacks the enemy of the front nearest to that
        side at the end (owner 11.11. 19:59)."""
        c, RT = sa.tac.city, self.RT
        es = w["es"]
        first = c.nodes[es[0]["frm"]]["c"] if es and src.get(es[0]["frm"], 0.0) > RT.RT_KNOT_MIN_M else None
        K = [tuple(q) for q in pre] + RT.knots(c, es, first, last_node=w["last"])
        tip = K[-1] if K else pos(u)
        order = sorted(foes, key=lambda f: dist(pos(f), tip))
        self.walker.start(u["id"], order[0]["id"], K, now, [f["id"] for f in order[1:]])
        L = w.get("L2", w.get("L"))
        r = self.plan[u["id"]] = {"key": key, "end": w["end"], "eids": [f["id"] for f in foes], "t": now, "cav": cav,
                                  "limit": int(L / max(1.0, self.speed(sa.tac, u)) * SN_SLACK + 20), "knots": K}
        return r

    def go(self, sa, st, u, r, live, add):
        """The order of a unit on its way round (one short stretch per order). Returns the walker's result."""
        tac = sa.tac
        shun = (lambda f: self.spear(tac, f)) if r.get("cav") else None
        scv = bool(r.get("cav")) and self.SCV.SCV1_ON     # SCV1: no way through a blockade, strike only near and in force
        return self.walker.order(tac, st, u, live, add, ("Cavalry %s" if r.get("cav") else "Round %s") % u["id"],
                                 self.speed(tac, u), shun=self.LO.shun(self, sa, st, u, r, live, self.SCV.shun(tac, st, u, shun, r.get("eids"))) if scv else shun,
                                 final=self.CA.final if r.get("cav") else None, guard=self.SCV.guard(self, sa) if scv else None)

    def keep(self, sa, st, cand, by, add, cav=False):
        """Running ways round go on; returns {(front key, side): units on that side}. Ended: target gone, the time is up,
        or the unit does not get on (then the old direct orders, and no new way for SN_RETRY_S)."""
        tac, now, count = sa.tac, st["tick"], {}
        live = list(by.values())
        for uid, r in list(self.plan.items()):
            if bool(r.get("cav")) != cav:
                continue
            u, alive = cand.get(uid), [by[i] for i in r["eids"] if i in by]
            if u is None and r.get("claude") and now - r.get("seen", -99) <= SPD.window(tac, 3) and alive:   # SPD1
                key = locate(tac.city, pos(alive[0]))     # Claude's directive walks it this tick (twai_route.directive)
                count[(key, r.get("end"))] = count.get((key, r.get("end")), 0) + 1
                continue
            strike = (self.walker.rec.get(uid) or {}).get("strike")
            if u is None or not alive or (not strike and now - r["t"] > r["limit"]):
                if u is not None and alive:
                    tac.log("Siege attack: street net: %s did not get round in %d s, attacks directly" % (uid, r["limit"]))
                    self.block[uid] = now + SN_RETRY_S
                    if r.get("loose"):
                        self.block_lo[uid] = now + SN_RETRY_S
                self.plan.pop(uid)
                self.walker.drop(uid)
                continue
            if cav and (self.LO.drop(self, sa, st, u, r, by) or self.CA.drop(self, tac, st, u, r, by)):    # SN4: arrival forbidden now (SN4b: then lurk)
                self.plan.pop(uid)
                self.walker.drop(uid)
                continue
            res = self.go(sa, st, u, r, live, add)
            if res in ("gone", "stuck"):
                if res == "stuck":
                    self.block[uid] = now + SN_RETRY_S
                    if r.get("loose"):
                        self.block_lo[uid] = now + SN_RETRY_S
                self.plan.pop(uid)
                continue
            key = locate(tac.city, pos(alive[0]))     # the front its enemies stand on now
            count[(key, r.get("end"))] = count.get((key, r.get("end")), 0) + 1
            cand.pop(uid)
        return count

    # ---------------------------------------------------------------- capture gate
    def gate_step(self, sa, st, foes, units, used, add, gate, entry, team):
        """One unit per gate with the task "capture gate": the main gate's taker while no gate is open; a taken gate while
        an enemy is within SN_GATE_FREE_M of it; a second gate chosen by step(). It stands at the gate's inner side or
        fights the enemies at the gate, and is free again when the gate is taken and no enemy is that close."""
        tac, c, now = sa.tac, sa.tac.city, st["tick"]
        live = [e for e in foes if not e.get("routing") and e.get("kind") != "ship" and e.get("visible") is not False]
        by = {u["id"]: u for u in units}
        for g in c.gates:
            nm, r = g["name"], self.cap.get(g["name"])
            th = [e for e in live if dist(pos(e), g["pos"]) <= SN_GATE_FREE_M]
            taken = sa.gate_open(st, g)
            if sa.gate_broken(st, g):
                self.cap.pop(nm, None)        # a broken gate is open for everyone: nothing to capture
                continue
            if entry is None and g is gate:
                t = getattr(sa, "gate_taker", None) if team else None
                if t is not None and (r is None or r["uid"] != t):
                    r = self.cap[nm] = {"uid": t, "t": now, "arr": None}
            elif taken:
                if not th:
                    if not (r is not None and self.ghw_keep(sa, nm, r, now)):     # GHW1: units still wait outside: stay
                        if r is not None:
                            tac.log("Siege attack: capture gate: %s is taken and no enemy is within %d m, %s joins the fight "
                                    "again (owner rule)" % (nm, SN_GATE_FREE_M, r["uid"]))
                            self.cap.pop(nm)
                        continue
                if r is None and g is entry:
                    t = (sa.holder[0] if sa.holder else None) or getattr(sa, "gate_taker", None)
                    if t not in by and t not in used:
                        own = [u for u in units if c.is_inside(u["x"], u["z"]) is True and tac.elevated(u) is not True]
                        t = min(own, key=lambda u: dist(pos(u), g["pos"]))["id"] if own else None
                    if t is not None:
                        r = self.cap[nm] = {"uid": t, "t": now, "arr": None}
            if r is None:
                continue
            uid, u = r["uid"], by.get(r["uid"])
            if u is None or uid in used or tac.elevated(u) is True:
                if uid in used and not str(tac.notes.get(uid, "")).startswith("capture gate"):
                    tac.notes[uid] = "capture gate %s: %s" % (nm, tac.notes.get(uid, ""))   # holder / on the wall: label
                elif uid not in used and u is None and g is not gate and g is not entry:
                    self.cap.pop(nm)          # the capturer of a second gate is gone
                continue
            tg = sa.inner_target(g)
            if r["arr"] is None and dist(pos(u), tg) <= SN_GATE_AT_M:
                r["arr"] = now
            if not taken and g is not gate and r["arr"] is not None and now - r["arr"] > SN_CAP_MAX_S:
                tac.log("Siege attack: capture gate: %s not taken %d s after %s arrived, given up" % (nm, SN_CAP_MAX_S, uid))
                self.cap.pop(nm)
                self.cap_done.add(nm)
                continue
            if th:
                e = min(th, key=lambda f: dist(pos(u), pos(f)))
                add({"name": "Capture gate %s" % nm, "units": [uid], "task": "attack", "target": e["id"], "run": True,
                     "on_target_lost": "halt"}, "capture gate %s: fights %s at the gate" % (nm, e["id"]))
            else:
                self.march(add, "Capture gate %s" % nm, uid, tg, [],
                           "capture gate %s: stands at its inner side until it is taken" % nm, 35)

    def ghw_keep(self, sa, nm, r, now):
        """GHW1: True while own units wait outside for gate nm (twai_gatequeue.waiting): the holder keeps its order."""
        try:
            import twai_gatequeue as GQ
            w = GQ.waiting(sa, nm, now, exclude=(r["uid"],)) if GHW1_ON else []
        except Exception:
            w = []
        if not w:
            self.ghw_seen.discard(nm)
        elif nm not in self.ghw_seen:
            self.ghw_seen.add(nm)
            sa.tac.log("Siege attack: GHW1: %s keeps %s (%d units still wait outside for it)" % (r["uid"], nm, len(w)))
        return bool(w)

    def pass_gate(self, sa, st, ref, pts):
        """A closed gate without a capturer whose inner side the way (ref, pts) passes within SN_GATE_PASS_M, or None."""
        way = [tuple(ref)] + [tuple(q) for q in pts]
        for g in sa.tac.city.gates:
            if g["name"] in self.cap or g["name"] in self.cap_done or sa.gate_open(st, g):
                continue
            tg = sa.inner_target(g)
            if any(_seg_d(tg, way[k], way[k + 1]) <= SN_GATE_PASS_M for k in range(len(way) - 1)):
                return g
        return None

    # ---------------------------------------------------------------- foot
    def step(self, sa, *a):
        """Hook before clear_step (foot). An error here never stops the siege attack: the old orders go on."""
        try:
            self._step(sa, *a)
        except Exception as ex:  # noqa
            sa.tac.log("Siege attack: street net: error %r, the old orders go on" % (ex,))

    def cav_step(self, sa, *a):
        """Hook in the cavalry block (phase city, a gate open)."""
        try:
            self._cav_step(sa, *a)
        except Exception as ex:  # noqa
            sa.tac.log("Siege attack: street net: error %r (cavalry), the old orders go on" % (ex,))

    def _step(self, sa, st, foes, units, used, add, gate, entry, team):
        """units: own foot on the wall, inside and (with a gate open) outside, not used yet."""
        tac, c, now = sa.tac, sa.tac.city, st["tick"]
        if not getattr(c, "nodes", None):
            return
        self.gate_step(sa, st, foes, units, used, add, gate, entry, team)
        live = self.live(sa, foes)
        by = {e["id"]: e for e in live}
        cand = {u["id"]: u for u in units if u["id"] not in used and not u.get("routing") and tac.elevated(u) is not True
                and u["id"] not in (team or ()) and (c.is_inside(u["x"], u["z"]) is True or entry is not None)}
        n_all = len(cand)
        count = self.keep(sa, st, cand, by, add)
        hv_n = HV.keep(self, sa, st, cand, live, add, count) if HV.on(sa) else 0   # HV1: refused heavy foot keeps its job
        F = fronts(c, live)
        if not F or not cand:
            return
        own_front, info, left = {}, {}, []
        for uid, u in cand.items():
            info[uid] = self.start(sa, u, entry)
            fr = min(F.values(), key=lambda f: dist(info[uid][3], f["c"]))
            if dist(info[uid][3], fr["c"]) <= SN_REACH_M:
                own_front.setdefault(fr["key"], []).append(u)
        for key, mine in own_front.items():
            fr, cap = F[key], capacity(F[key])
            d_fr = lambda u: min(dist(pos(u), pos(f)) for f in fr["foes"])
            contact = [u for u in mine if d_fr(u) <= SN_CONTACT_M]
            others = sorted((u for u in mine if u not in contact),
                            key=lambda u: dist(info[u["id"]][3], fr["c"]) + (self.speed(tac, u) - 2.5) * 40.0)
            surplus = others[max(0, cap - len(contact)):]     # the heavy and near ones attack at once (old orders)
            extra = {i: SN_FOE_COST_M for k2, f2 in F.items() if k2 != key for i in front_edges(c, f2)}
            gate_done = False
            for u in sorted(surplus, key=lambda u: -self.speed(tac, u)):
                uid = u["id"]
                k0, src, pre, ref = info[uid]
                if k0 is None or self.block.get(uid, -1) > now:
                    continue
                w = round_way(c, fr, ref, src, k0, extra=extra)
                if w is None or w["L2"] - w["L1"] > SN_MAX_EXTRA_M:
                    left.append((u, key))
                    continue
                if count.get((key, w["end"]), 0) >= cap:
                    # the far side is full: one more unit captures a closed gate the way round passes from inside (it
                    # must stand there, owner); the others look for another front below, else the old orders
                    g2 = self.pass_gate(sa, st, ref, w["pts"]) if not gate_done else None
                    if g2 is not None:
                        gate_done = True
                        self.cap[g2["name"]] = {"uid": uid, "t": now, "arr": None}
                        tac.log("Siege attack: capture gate: %s goes to %s from inside (on the way round) and stands "
                                "there until it is taken" % (uid, g2["name"]))
                        self.march(add, "Capture gate %s" % g2["name"], uid, sa.inner_target(g2), pre,
                                   "capture gate %s: stands at its inner side until it is taken" % g2["name"], 35)
                    else:
                        left.append((u, key))
                    continue
                if HV.on(sa) and HV.veto(self, sa, st, u, HV.metres(w, "L2", extra), live, add, pre, (key, w["end"])):
                    count[(key, w["end"])] = count.get((key, w["end"]), 0) + 1   # as if it went (gate capture stays)
                    hv_n += 1
                    continue      # HV1: heavy slow foot attacks directly or waits as reserve
                r = self.launch(sa, u, key, fr["foes"], w, pre, w["src"], now)
                count[(key, w["end"])] = count.get((key, w["end"]), 0) + 1
                tac.log("Siege attack: street net: %s goes round by another street to the other side of %s (%.0f m instead "
                        "of %.0f m over %d street knots, one stretch per order; the %.0f m wide way takes %d units per "
                        "side, %d attack in front)" % (uid, ", ".join(r["eids"]), w["L2"], w["L1"], len(r["knots"]),
                                                      fr["width"], cap, len(mine) - len(surplus)))
                self.go(sa, st, u, r, live, add)
        # RT (owner 11.11. 19:59: other ways, even much longer ones, for another angle): what is still left over goes
        # to another front that has a free side, over the street knots; without one it keeps the old orders
        for u, key in sorted(left, key=lambda x: -self.speed(tac, x[0])):
            uid = u["id"]
            if uid in used or len([1 for r in self.plan.values() if not r.get("cav")]) >= int(n_all * SN_ROUTE_SHARE):
                continue
            if hv_n and len([1 for r in self.plan.values() if not r.get("cav")]) + hv_n >= int(n_all * SN_ROUTE_SHARE):
                continue      # HV1: the share is full with refused ways (they count as if walked)
            k0, src, pre, ref = info[uid]
            d0, best = dist(ref, F[key]["c"]) + min(src.values()), None      # the direct way incl. the approach from outside
            for k2, f2 in F.items():
                if k2 == key or k0 == k2:
                    continue
                # never through a street or area another enemy stands on: that would be a frontal attack on the way
                av2 = {i for k3, f3 in F.items() if k3 != k2 for i in front_edges(c, f3)}
                for w in sides(c, f2, src, avoid=av2):
                    if count.get((k2, w["end"]), 0) < capacity(f2) and (best is None or w["L"] < best[0]["L"]):
                        best = (w, k2, f2)
            if best is None or best[0]["L"] - d0 > SN_MAX_EXTRA_M:
                continue
            w, k2, f2 = best
            if HV.on(sa) and HV.veto(self, sa, st, u, w["L"], live, add, pre, (k2, w["end"])):
                count[(k2, w["end"])] = count.get((k2, w["end"]), 0) + 1
                hv_n += 1
                continue      # HV1: heavy slow foot attacks directly or waits as reserve
            r = self.launch(sa, u, k2, f2["foes"], w, pre, src, now)
            count[(k2, w["end"])] = count.get((k2, w["end"]), 0) + 1
            tac.log("Siege attack: street net: %s finds no free side at the nearest enemy and walks %.0f m over %d street "
                    "knots to %s (another street, another angle)" % (uid, w["L"], len(r["knots"]), ", ".join(r["eids"])))
            self.go(sa, st, u, r, live, add)

    # ---------------------------------------------------------------- cavalry
    def _cav_step(self, sa, st, foes, cav, used, add, entry):
        """Never frontally at spears or pikes: 1. enemy missiles
        and the general on a front without spears, by a way without spears; 2. the rear of a front that own units pin;
        3. the square by a way without enemies, else wait inside the gate."""
        tac, c, now = sa.tac, sa.tac.city, st["tick"]
        if not getattr(c, "nodes", None) or entry is None:
            return
        live = self.live(sa, foes)
        by = {e["id"]: e for e in live}
        cand = {u["id"]: u for u in cav if u["id"] not in used and not u.get("routing")}
        add = THR.guard_add(sa, st, foes, add)    # THR1: a rider in melee takes no move through the enemy
        self.keep(sa, st, cand, by, add, cav=True)
        F = fronts(c, live)
        sp = {k: any(self.spear(tac, f) for f in fr["foes"]) for k, fr in F.items()}
        closed = {i for k, fr in F.items() if sp[k] for i in front_edges(c, fr)}
        allf = {i for fr in F.values() for i in front_edges(c, fr)}
        foot = [u for u in tac.own(st) if u.get("kind") == "inf" and not u.get("routing")]
        pinned = [fr for fr in F.values() if any(dist(pos(u), pos(f)) <= SN_CONTACT_M for u in foot for f in fr["foes"])]
        pinned = self.SCV.rh_pinned(sa, st, F, pinned)               # SCV1 fix 12.12.: rider army, no fit foot: every front
        pinned = self.CA.fit(self, tac, st, pinned, bool(cand))     # SN4b: spears pinned 5 s and still
        scv, pk = self.SCV.SCV1_ON, {fr["key"] for fr in pinned}    # SCV1: blockades closed, class 1 only when pinned
        closed |= self.SCV.blockade(tac, st, F) if scv else set()
        loose = self.LO.targets(sa, st, live, F) if scv else {}     # SCV1 fix 22.12.: free missiles, no free spear near them
        rh = self.SCV.bypass(sa, st)    # SCV1 fix 12.12.: a rider army (no fit foot) may ride at any front without spears
        from_role = lambda e: tac.foe_role(e) in ("missile_inf", "javelin_inf", "artillery") or e.get("general") or rh

        def find(uid, src, k0, ref, pen=None, extra=None, lo=False):
            """The best way (score, way, foes, why, src) for rider uid, or None. closed plus the trap streets (DPL3c: never ridden,
            both ways; none inside DPC.lift()). DPL6 lift pass: pen(edges) is added to the score (fewest traps first), extra to
            round_way's metres. lo: only the free missiles of `loose`, near enough for SCV1's ride time (SCV1 fix 22.12.)."""
            best, cl0, pen = None, closed | DPC.trap_ids(c), pen or (lambda es: 0.0)
            if (self.block_lo if lo else self.block).get(uid, -1) <= now:
                for k, fr in F.items():       # 1. soft targets on a front without spears
                    soft = self.CA.pick(self, uid, loose.get(k, []) if lo else [f for f in fr["foes"] if from_role(f)], by, now)
                    if not soft or (not lo and (sp[k] or (scv and k not in pk))):
                        continue
                    cl = cl0 - front_edges(c, fr) if scv else cl0
                    if lo:      # no way through a street or area another front fights in: round it, or the rider waits
                        cl = cl | {i for k2, f2 in F.items() if k2 != k for i in front_edges(c, f2)}
                    ends = [fr["node"]] if fr["edge"] is None else [fr["edge"]["a"], fr["edge"]["b"]]
                    rs = self.CR.front_ways(tac, st, fr, soft, src, cl) if self.CR.CR_ON else [
                        (r[0], r[0], r[1], fr["edge"] is not None) for r in (path(c, src, n, cl) for n in ends) if r]
                    rs = [r for r in rs if not lo or self.LO.near(tac, cand[uid], r[1])]
                    if rs:                    # (score, metres, edges, last node); SN4: score = ride + side penalties
                        S, L, es, last = min(rs, key=lambda r: r[0] + pen(r[2]))
                        S += pen(es)
                        if best is None or S < best[0]:
                            best = (S, {"L": L, "es": es, "end": None, "last": last}, soft,
                                    self.LO.WHY if lo else "missiles and the general", src)
                if best is None and not lo:
                    for fr in [x for x in pinned if self.CA.pick(self, uid, x["foes"], by, now)]:  # 2. the rear of a
                        # pinned front, round by streets without spears
                        w = round_way(c, fr, ref, src, k0, avoid=cl0 - front_edges(c, fr), extra=extra)
                        if w and w["L2"] - w["L1"] <= SN_MAX_EXTRA_M and (best is None or w["L2"] + pen(w["es"]) < best[0]) and (
                                not self.CR.bad_way(tac, st, w, fr["foes"])):
                            best = (w["L2"] + pen(w["es"]), w, fr["foes"], "the rear of the pinned enemy", w["src"])
            return best
        for uid, u in sorted(cand.items()):
            if self.CA.lurk(self, tac, st, u, by, add):    # SN4b: lurks after a dropped way
                continue
            k0, src, pre, ref = self.start(sa, u, entry)
            if k0 is None or (pre and THR.block(sa, st, u, foes, entry, add)):    # THR1: spears in the gate throat: it waits
                continue
            best = find(uid, src, k0, ref) or (find(uid, src, k0, ref, lo=True) if loose else None)
            if best is None and DPT.heavy(tac, st):    # DPL6: a rider army, no way round the traps: once more with them open
                with DPC.lift():
                    best = find(uid, src, k0, ref, DPT.pen(c), DPT.extra(c))
                if best is not None:
                    DPT.note(tac, st, uid, c, best[1].get("es"))
            if self.CA.lurk(self, tac, st, u, by, add, best):    # SN4b: no route yet: lurks on
                continue
            if best is not None:
                r = self.launch(sa, u, ("cav", uid), best[2], best[1], pre, best[4], now, cav=True)
                r["loose"] = best[3] == self.LO.WHY
                ok = not scv or self.SCV.ride_ok(self, sa, st, u, live)     # SCV1: force check before the ride
                b2 = find(uid, src, k0, ref, lo=True) if not ok and loose and not r["loose"] else None
                if b2 is not None:            # SCV1 fix 22.12.: too strong there, the free missiles instead
                    best = b2
                    r = self.launch(sa, u, ("cav", uid), best[2], best[1], pre, best[4], now, cav=True)
                    r["loose"], ok = True, self.SCV.ride_ok(self, sa, st, u, live)
                if not ok:
                    self.plan.pop(uid, None)
                    self.walker.drop(uid)
                    self.SCV.wait(sa, st, u, entry, add, "force check", foes)
                    continue
                tac.log("Siege attack: street net: cavalry %s rides by the streets at %s (%s, %.0f m over %d street knots, "
                        "no spears on the way)" % (uid, ", ".join(r["eids"]), best[3], best[1].get("L2", best[1].get("L")),
                                                     len(r["knots"])))
                if self.go(sa, st, u, r, live, add) in ("gone", "stuck"):
                    self.plan.pop(uid, None)
                continue
            if scv:                           # SCV1: no open way to a pinned enemy: waits (no ride to the square)
                self.SCV.wait(sa, st, u, entry, add, "no open way to a pinned enemy", foes)
                continue
            out = c.is_inside(u["x"], u["z"]) is not True
            wps = [q for q in pre if out and dist(pos(u), q) > 20.0]
            n_sq = c.node_at(c.plaza[0], c.plaza[1], near_m=120.0)
            r = path(c, src, n_sq, allf) if n_sq is not None else None
            if r is not None:                 # 3. the square by a way without enemies
                dsq = dist(pos(u), c.plaza)
                wps += [tuple(e["pt"]) for e in r[1] if out or dist(e["pt"], c.plaza) < dsq - 10.0]
                self.march(add, "Cavalry %s" % uid, uid, c.plaza, wps, "street net: to the square by streets without enemies")
            else:
                self.march(add, "Cavalry %s" % uid, uid, sa.inner_target(entry), wps, "street net: waits inside %s (every "
                           "street ahead is held by spears or blocked)" % entry["name"])


# ---------------------------------------------------------------- SN fix 09.12.: village attack (twai_village._attack)
class _TacView:
    """The Tactician as the street net sees it in a village attack: the same object, but tac.city is the village model
    (the Tactician has no city map there) and the log lines say "VIL1 attack" instead of "Siege attack". Attribute reads,
    writes, tac.__dict__ and vars(tac) all go to the real Tactician (SPD1, forecast and CMD memories live there)."""
    __slots__ = ("_t", "city")

    def __init__(self, tac, m):
        object.__setattr__(self, "_t", tac)
        object.__setattr__(self, "city", m)

    def __getattr__(self, k):
        return getattr(self._t, k)

    def __setattr__(self, k, v):
        setattr(self._t, k, v)

    @property
    def __dict__(self):
        return self._t.__dict__

    def log(self, msg, *a):
        return self._t.log(str(msg).replace("Siege attack:", "VIL1 attack:", 1), *a)


class VilAttack:
    """The `sa` of Spread, SCV1 and HV1 for a village attack (no SiegeAttack, no gates). Entries are the village's gaps
    (gap_entry), not gates: the units come in from every side. One per battle (vil_adapter)."""
    village = True

    def __init__(self, tac, m):
        self.tac, self.m, self.spread = _TacView(tac, m), m, Spread()
        if getattr(m, "gates", None) is None:
            m.gates = []       # a village has none (some maps carry no attribute): Spread.gate_step loops over them
        self.holder, self.gate_taker, self.sector = None, None, None
        nodes = getattr(m, "nodes", None) or {}
        self.ok = bool(nodes) and all("c" in n for n in nodes.values()) and all(
            all(k in e for k in ("id", "a", "b", "len", "pt")) and e["a"] in nodes and e["b"] in nodes for e in edges(m))

    def inner_target(self, entry):
        return tuple(entry["inner"])

    def way_in(self, entry):
        return [tuple(entry["pos"]), tuple(entry["inner"])]

    def gate_open(self, st, g):
        return True

    def gate_broken(self, st, g):
        return False


def vil_adapter(tac, m):
    """The VilAttack of this battle and village map (kept on the Tactician, new when the map changes)."""
    a = tac.__dict__.get("_vilsa")
    if a is None or a.m is not m:
        a = tac.__dict__["_vilsa"] = VilAttack(tac, m)
    return a


def gap_entry(m, g):
    """A gap as the entry dict Spread and SCV1 know from a gate: name, pos (gap point), outside (SN_VIL_OUT_M out),
    inner (the gap's inner point when it lies inside the ring, else the nearest point inward that does)."""
    pt, out = tuple(g["pt"]), g["out"]
    inner = tuple(g["inner"])
    if m.is_inside(inner[0], inner[1]) is not True:
        inner = next(((pt[0] - out[0] * k, pt[1] - out[1] * k) for k in (25.0, 15.0, 5.0)
                      if m.is_inside(pt[0] - out[0] * k, pt[1] - out[1] * k) is True), pt)
    return {"name": g["name"], "pos": pt, "outside": (pt[0] + out[0] * SN_VIL_OUT_M, pt[1] + out[1] * SN_VIL_OUT_M),
            "inner": inner}


def vil_foot(tac, m, st, foes, units, used, add):
    """Village attack, foot inside the ring: the street net's foot step (Spread.step, no gate, no entry): enemies on the
    same street or area are one front, a side takes as many units as the width allows, the surplus walks round by other
    streets knot by knot (HV1: heavy slow foot not far). Returns the ids that got an order (the rest keeps VIL1's old
    attack orders). add(group, why) writes one group."""
    got = set()

    def add2(g, why):
        got.update(g["units"])
        add(g, why)
    sa = vil_adapter(tac, m)
    if not sa.ok:
        return got        # a map without a usable street net (test or broken map): the old attack orders
    sa.spread.step(sa, st, foes, units, used, add2, None, None, None)
    return got


def vil_hold_m(his, g, power, near_m):
    """Mass attack gap ranking: SN_VIL_HOLD_M x the share of his foot (by stats, power(unit)) that stands within near_m
    of gap g (near_m = VIL1_QUIET_M). A gap he holds is a longer way in. 0 when SN_VIL_ON is off or he has no foot."""
    if not SN_VIL_ON or not his:
        return 0.0
    tot = sum(power(e) for e in his) or 1.0
    return SN_VIL_HOLD_M * sum(power(e) for e in his if dist(pos(e), g["pt"]) <= near_m) / tot
