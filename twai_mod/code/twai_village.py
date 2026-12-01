"""twai_village.py - VIL1 (owner rules settlement.10, settlement.11 and common.10 in twai_dev/docs/karte): village and
fort battles, a settlement without walls (old packages D1 village model, D2 defence, D3 attack).

Why: a village battle (pb.battle_type settlement_unfortified; the campaign also says pb.seige_battle=true, so
battle_kind gives kind "siege") ran as a plain field battle (default plan: form a line, advance), because the city
model (twai_stadt.CityModel) never loaded a minor_* map: those maps have no loading_screen_radar.jpg, so CityModel
fails on all 28 of them and the radar recognition never offers them.

Parts:
  VillageModel     twai_stadt.CityModel for a minor_* map without the radar grid: the street graph of the game's AI
                   hint lines (nodes, streets, links, entries), the house blocks, the village centre (the minor capture
                   point). gaps: every entry node without wall (hint type 30) is a gap between houses or in the
                   palisade; entries closer than VIL1_MERGE_M are one gap; width from its street kerbs, else its
                   outline; out = the direction away from the village. ring: the gap points around the centre.
  pick             once after the deployment the minor map whose deployment zones hold both sides (the game deploys
                   only there), whose ring holds the defenders and whose houses hold no unit is taken, only when it
                   leads every other layout by VIL1_PICK_MARGIN (a wrong map is worse than the field step; loader
                   thread, the tick never waits). It lives in tac._vil1, never in tac.city: walled sieges, SO1, the
                   street net and the switch off stay as they were.
  defence          common.10: field check power ratio own / enemy (tac.power, as F1) >= VIL1_FIELD_RATIO 1.3: fight in
                   the open in front of the houses (settlement.11): no VIL1 group, an anchor inside the ring is moved
                   VIL1_FIELD_OUT_M in front of the outermost gap towards the enemy. Else stay and block
                   (settlement.10): the gaps ranked by threat (his power by distance), one holder each in the order
                   pikes, hoplites, spears, swords (twai_pikes.pike and label, settlement.5), the best to the gaps his
                   strongest units face; a second pike or hoplite where the gap is wider than VIL1_ONE_UNIT_M or the
                   threat is highest; one spare foot unit stays as reserve (common.10 "a spare unit for help now and
                   then"). The holder plan is fixed once; a gap whose holders fell or ran gets the best spare.
                   Holders stand VIL1_HOLD_IN_M inside, face out, fight only enemies at their gap. Missiles
                   stand behind the two most threatened gaps and shoot what is in range. The reserve and the riders
                   wait between the centre and the main gap; a reserve unit helps a gap whose holders are outnumbered,
                   reserve and riders (from the rear) attack an enemy that broke into the ring. The general stays at
                   the centre, out of the fight. The hold check (each gap holder at least "even" by
                   twai_startplan.verdict against his strongest foot) is logged.
  attack           (settlement.10 "by mass: mass on all gaps, quality through one gap"): quality when the cost per
                   man ratio is at least twai_sitprofile.QUAL_HIGH or he has more men, else mass. Mass: every gap gets
                   foot (nearest gaps first when there are more gaps than foot units). Quality: all foot through the gap
                   with the fewest of his men, the strongest first (fixed once). The groups stage VIL1_STAGE_M outside their gap
                   and all go at once (all ready, VIL1_STAGE_WAIT_S or contact), through the gap, then attack the
                   nearest enemy or walk to the centre (settlement.6: fight through to the square). Missiles shoot from
                   behind the main gap, riders lurk outside another gap and fall on the rear of an enemy that fights
                   our foot (settlement.7), the general stays behind. When less than VIL1_INSIDE_SHARE of his foot
                   stands in the ring the field step leads (he came out).
  local_plan       level easy (twai_localplan.step hook): the start plan in Claude's answer format from the same rules.
Arbiter (twai_arbclaim): a unit is taken only when may_take allows "VIL1" (class task, twai_arbiter.OWNERS row
"VIL1 "); the claims are rewritten each tick and released when VIL1 lets the unit go.
Not built (owner questions): fall back street by street (settlement.5). Fort battles (settlement.9) are twai_fort
(FORT1): it reuses the holder plan, the gap attack and the claims here with its own state (src FORT1).
Switch VIL1_ON: off, nothing changes (no group, no
claim, no log, no loader). Never raises ("VIL1 error: ..."). No import of twai_tactics. Numbers marked guessed are
guessed; VIL1_FIELD_RATIO is the owner's (common.10).
VIL1b (switch VIL1B_ON): the map pick first tries the village map remembered for the campaign region of
twai_prebattle.txt (VIL1B_FILE in twai_karten, learned from sure deployment picks; _regionen.json stays for walled
cities); the deployment must agree. A sure pick (region map the deployment agrees with, or a deployment pick that
leads every other layout by VIL1B_SURE_MARGIN) is settlement evidence for SO1 (so1_evidence, twai_battlefield.check,
also at level easy); a weak pick is not. prompt_kind: a village (siege, settlement_unfortified) gets the settlement
prompt (twai_startplan.build_system_prompt).
"""
import json
import math
import os
import sys
import threading
import time
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)

VIL1_ON = True
VIL1_BATTLE_TYPES = ("settlement_unfortified",)   # campaign battle types of a settlement without walls
VIL1_FIELD_RATIO = 1.3      # common.10 field check (owner): power own / enemy at or over this: fight in the open
VIL1_MERGE_M = 30.0         # guessed: entries closer than this are one gap
VIL1_DEFAULT_GAP_M = 20.0   # guessed: width of a gap without kerbs and outline
VIL1_ONE_UNIT_M = 30.0      # guessed: a gap wider than this gets a second holder (settlement.10: 1 to 2 per gap)
VIL1_HOLD_IN_M = 4.0        # guessed: holders stand this far inside the gap
VIL1_FIGHT_M = 30.0         # guessed: a holder fights only enemies this close to its gap (no chase out)
VIL1_MISSILE_BACK_M = 20.0  # guessed: missiles stand this far behind the holders
VIL1_RESERVE_SHARE = 0.4    # guessed: the reserve waits this share of the way from the centre to the main gap
VIL1_FIELD_OUT_M = 60.0     # guessed: settlement.11, the line forms this far in front of the outermost gap
VIL1_STAGE_M = 40.0         # guessed: attack, the staging point this far outside the gap
VIL1_STAGE_STEP_M = 15.0    # guessed: units of one gap group stand this far behind each other
VIL1_READY_M = 30.0         # guessed: a unit this close to its staging point is ready
VIL1_STAGE_WAIT_S = 60.0    # guessed: at most this long until every gap group stands ready, then all go at once
VIL1_THROUGH_M = 15.0       # guessed: a unit this close to the gap point has passed it
VIL1_NEAR_FOE_M = 150.0     # guessed: inside, attack the nearest enemy this close, else walk to the centre
VIL1_LURK_M = 60.0          # guessed: riders lurk this far outside a gap
VIL1_REAR_M = 80.0          # guessed: the attacking general waits this far behind the main staging point
VIL1_QUIET_M = 80.0         # guessed: quality, his men within this of a gap count against it
VIL1_INSIDE_SHARE = 0.5     # guessed: attack, at least this share of his foot in the ring, else the field step
VIL1_FIT_MIN = 0.6          # guessed: map pick, at least this share of the defenders in the ring
VIL1_HOUSE_MAX = 0.1        # guessed: map pick, at most this share of all units inside a house block
VIL1_ZONE_TOL_M = 10.0      # guessed: map pick, a unit this close to its deployment zone counts as inside
VIL1_ZONE_MIN = 0.9         # guessed: map pick, at least this share of all units in the deployment zone of their side
VIL1_PICK_MARGIN = 0.3      # guessed: map pick, the best map leads the next other layout by this many points
VIL1_PZ_W = 0.2             # guessed: map pick, points for a defender at the centre (capture point)
VIL1_SPREAD_M = 20.0        # units closer together than this: placeholder before the deployment (as check_city)
VIL1B_ON = True             # VIL1b: village map by the region key, a sure pick counts for SO1, settlement prompt
VIL1B_FILE = "_villages.json"   # in twai_karten: campaign region -> village map (learned from sure picks)
VIL1B_SURE_MARGIN = 0.6     # guessed: a deployment pick that leads every other layout by this many points is sure
VIL1B_WAIT_S = 20.0         # guessed: SO1 waits at most this long for the village map pick
PENDING = "pending"         # so1_evidence: the pick is still to come, SO1 looks again later

SRC = "VIL1"
MISSILE_FOOT = ("missile_inf", "javelin_inf")
RIDERS = ("shock_cav", "melee_cav")
HOLDER_WORD = ("pikes", "hoplites", "spears", "swords")
RADAR = "loading_screen_radar.jpg"
_MODELS = {}                # (karten, tile, size) -> VillageModel (minor maps load once per run)


# ---------------------------------------------------------------- small helpers

def _S():
    return sys.modules.get("twai_stadt") or __import__("twai_stadt")


def _acl():
    return sys.modules.get("twai_arbclaim") or __import__("twai_arbclaim")


def _contact():
    return float(getattr(sys.modules.get("twai_tactics"), "CONTACT", 25.0))


def _pos(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _norm(dx, dz):
    L = math.hypot(dx, dz)
    return (dx / L, dz / L) if L > 1e-6 else (0.0, 0.0)


def _add(p, v, k=1.0):
    return (p[0] + v[0] * k, p[1] + v[1] * k)


def _mean(pts):
    pts = list(pts)
    if not pts:
        return None
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def _pip(x, z, poly):
    ins = False
    n = len(poly)
    for k in range(n):
        x1, z1 = poly[k]
        x2, z2 = poly[(k + 1) % n]
        if (z1 > z) != (z2 > z) and x < (x2 - x1) * (z - z1) / ((z2 - z1) or 1e-9) + x1:
            ins = not ins
    return ins


def _segd(p, a, b):
    dx, dz = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dz * dz
    t = 0.0 if L2 <= 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / L2))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dz)


def in_zone(p, polys, tol=0.0):
    """True when p lies in a deployment zone given as polygons (even-odd: the attacker zone of a village is the whole
    map minus a hole around the houses), or within tol metres of one of its borders."""
    if sum(1 for q in polys if _pip(p[0], p[1], q)) % 2 == 1:
        return True
    return tol > 0 and any(_segd(p, q[k], q[(k + 1) % len(q)]) <= tol for q in polys for k in range(len(q)))


def state(tac):
    s = tac.__dict__.get("_vil1")
    if s is None:
        s = tac.__dict__["_vil1"] = {"model": None, "load": None, "tries": 0, "said": set(), "mine": set(),
                                     "mine_now": set(), "mode": None, "amode": None, "go": False, "t0": None,
                                     "through": {}, "open": False, "anchor_moved": False}
    return s


def _say(tac, s, key, text):
    if key not in s["said"]:
        s["said"].add(key)
        tac.log(text)


def _role(tac, u):
    try:
        return tac.db.role_of(u)
    except Exception:  # noqa
        return None


def _is_general(tac, u):
    try:
        return bool(tac.is_general(u))
    except Exception:  # noqa
        return bool(u.get("general"))


def _is_cav(tac, u):
    try:
        return bool(tac.is_cav_unit(u))
    except Exception:  # noqa
        return u.get("kind") == "cav"


def _power(tac, u):
    try:
        return float(tac.power(u))
    except Exception:  # noqa
        return float(u.get("men") or 0)


def holder_rank(tac, u):
    """0 pikes, 1 hoplites (spear phalanx), 2 spears, 3 swords (settlement.5 order), None: no block holder."""
    if _is_general(tac, u) or _is_cav(tac, u):
        return None
    r = _role(tac, u)
    try:
        PK = sys.modules.get("twai_pikes") or __import__("twai_pikes")
        if PK.pike(tac.db, u["type"]):
            return 0
        if r == "pike_inf" or PK.label(tac.db, tac.db.get(u["type"]) or {}) == "spear phalanx":
            return 1
    except Exception:  # noqa
        if r == "pike_inf":
            return 1
    return {"spear_inf": 2, "melee_inf": 3}.get(r)


def _alive(u):
    return u.get("men", 0) > 0 and not u.get("routing") and u.get("kind") != "ship"


def _his(st):
    """All his living units, also those out of sight (their last position)."""
    return [u for u in VI.units(None, st) if u.get("side") == "E" and _alive(u)]


# ---------------------------------------------------------------- village model (old D1)

class VillageModel(_S().CityModel):
    """CityModel for a minor_* map: street graph, gaps, ring, houses. No radar grid (the minor maps have no radar
    picture); is_inside answers by the gap ring. city: a loaded twai_stadt.City or a bare one (tests)."""

    def __init__(self, karten, tile, size, city=None):
        S = _S()
        self.karten, self.tile, self.size = karten, tile, size
        self.city = city if city is not None else S.City(karten, tile, size).load(S.categories())
        self.inside = None
        self._build()

    def _build(self):
        S = _S()
        c = self.city
        self.hint_lines, self.routes = {}, {}
        try:
            self._street_graph()
        except Exception:  # noqa
            self.nodes, self.streets, self.links, self.entries = {}, [], [], []
        self.walled, self.gates, self.points, self.wall_segs, self.tower_pts, self.n_towers = False, [], [], [], [], 0
        self.inside, self.free, self.inside_src = None, None, None
        bidx = {id(b): i + 1 for i, b in enumerate(c.buildings)}
        self.pieces = [{"k": bidx[id(b)], "key": b.get("key"), "cat": b.get("cat"), "pos": S.to_game(b["x"], b["y"]),
                        "map": (b["x"], b["y"])} for b in c.buildings if b.get("cat") == "fort_wall"]   # palisade
        self.n_blocks = len(c.blocks)
        self.houses = []
        for p in c.blocks:
            if len(p) > 2:
                g = [S.to_game(x, y) for x, y in p]
                xs, zs = [q[0] for q in g], [q[1] for q in g]
                self.houses.append((min(xs), max(xs), min(zs), max(zs), g))
        pts = [p for zs in (c.deploy or {}).values() for z in zs for p in z]
        if pts:
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            gx0, gz1 = S.to_game(min(xs), min(ys))
            gx1, gz0 = S.to_game(max(xs), max(ys))
            self.bounds = (gx0, gx1, gz0, gz1)
        else:
            self.bounds = (-1000.0, 1000.0, -1000.0, 1000.0)
        self.zones = {al: [[S.to_game(x, y) for x, y in q] for q in qs if len(q) >= 3]
                      for al, qs in (c.deploy or {}).items()}
        cap =[p for p in c.capture if p.get("type") == "CAPTURE_LOCATION_MINOR"] or \
              [p for p in c.capture if p.get("type") == "CAPTURE_LOCATION_MAJOR"]
        ents = [self.nodes[i]["c"] for i in self.entries if i in self.nodes]
        if cap:
            self.plaza, self.plaza_r = S.to_game(cap[0]["x"], cap[0]["y"]), 2 * (cap[0].get("radius") or 0)
        else:
            hc = _mean([((h[0] + h[1]) / 2.0, (h[2] + h[3]) / 2.0) for h in self.houses])
            self.plaza, self.plaza_r = (hc or _mean(ents) or (0.0, 0.0)), 0
        self.finish()

    def finish(self):
        """Deployment zone of the defender, gaps and ring from nodes, entries, streets, plaza and zones."""
        dz = [al for al, qs in self.zones.items() if in_zone(self.plaza, qs)]
        self.def_zone = dz[0] if len(dz) == 1 and len(self.zones) >= 2 else None   # the zone that holds the centre
        self.gaps = find_gaps(self)
        self.ring = [g["pt"] for g in sorted(self.gaps, key=lambda g: math.atan2(g["pt"][0] - self.plaza[0],
                                                                                g["pt"][1] - self.plaza[1]))]
        self.ring_r = max([g["dist"] for g in self.gaps] or [0.0])

    def is_inside(self, x, z):
        """True inside the gap ring, False outside, None without a ring (fewer than 3 gaps)."""
        if len(self.ring) < 3:
            return None
        return _pip(x, z, self.ring)

    def in_house(self, x, z):
        return any(h[0] <= x <= h[1] and h[2] <= z <= h[3] and _pip(x, z, h[4]) for h in self.houses)

    def text(self):
        L = ["VILLAGE MAP from the game data: map %s %s, no wall. Centre (capture point) at (%d,%d)." % (
            self.tile.split("/")[-1], self.size, round(self.plaza[0]), round(self.plaza[1]))]
        L.append("Gaps between the houses (the only ways in): " + "; ".join(
            "%s (%d,%d) %d m wide" % (g["name"], round(g["pt"][0]), round(g["pt"][1]), round(g["width"]))
            for g in self.gaps) + ".")
        return "\n".join(L)


def find_gaps(m):
    """The gaps of a village model: entry nodes (hint type 30), merged within VIL1_MERGE_M. Each gap: name (direction
    from the centre), pt, width, out (unit vector away from the village), inner (the next street knot inside), dist."""
    S = _S()
    edges = list(getattr(m, "streets", []) or []) + list(getattr(m, "links", []) or [])
    c = m.plaza
    raw = []
    for i in getattr(m, "entries", []) or []:
        n = m.nodes.get(i)
        if not n:
            continue
        adj = [e for e in edges if i in (e.get("a"), e.get("b"))]
        ws = [e["width"] for e in adj if e.get("width")]
        if ws:
            w = min(ws)
        else:
            poly = n.get("poly") or []
            if len(poly) >= 3:
                xs, zs = [p[0] for p in poly], [p[1] for p in poly]
                w = max(4.0, min(max(xs) - min(xs), max(zs) - min(zs)))
            else:
                w = VIL1_DEFAULT_GAP_M
        inner = None
        if adj:
            e = min(adj, key=lambda e: e.get("len") or 0.0)
            other = e["b"] if e["a"] == i else e["a"]
            inner = m.nodes.get(other, {}).get("c")
        out = _norm(n["c"][0] - inner[0], n["c"][1] - inner[1]) if inner else (0.0, 0.0)
        away = _norm(n["c"][0] - c[0], n["c"][1] - c[1])
        if out == (0.0, 0.0) or out[0] * away[0] + out[1] * away[1] < 0:
            out = away
        raw.append({"nodes": [i], "pt": tuple(n["c"]), "width": float(w), "out": out,
                    "inner": tuple(inner) if inner else tuple(c)})
    merged = []
    for g in raw:
        hit = next((h for h in merged if any(_d(g["pt"], q) < VIL1_MERGE_M for q in h["pts"])), None)
        if hit is None:
            merged.append(dict(g, pts=[g["pt"]], widths=[g["width"]], outs=[g["out"]], inners=[g["inner"]]))
        else:
            hit["nodes"] += g["nodes"]
            hit["pts"].append(g["pt"])
            hit["widths"].append(g["width"])
            hit["outs"].append(g["out"])
            hit["inners"].append(g["inner"])
    out = []
    for h in merged:
        pt = _mean(h["pts"])
        spread = max([_d(a, b) for a in h["pts"] for b in h["pts"]] or [0.0])
        o = _norm(sum(v[0] for v in h["outs"]), sum(v[1] for v in h["outs"]))
        if o == (0.0, 0.0):
            o = _norm(pt[0] - c[0], pt[1] - c[1]) or (0.0, 1.0)
        out.append({"nodes": h["nodes"], "pt": pt, "width": max(h["widths"]) + spread, "out": o,
                    "inner": _mean(h["inners"]), "dist": _d(pt, c),
                    "dir": S._dir_idx(pt[0] - c[0], pt[1] - c[1])})
    out.sort(key=lambda g: (g["dir"], g["dist"]))
    cnt = {}
    for g in out:
        cnt[g["dir"]] = cnt.get(g["dir"], 0) + 1
    seen = {}
    for g in out:
        nm = S.NAME8[g["dir"]] + " gap"
        if cnt[g["dir"]] > 1:
            seen[g["dir"]] = seen.get(g["dir"], 0) + 1
            nm += " %d" % seen[g["dir"]]
        g["name"] = nm
    return out


def minor_maps(karten):
    """(tile, size) of every minor_* settlement map in the map dump."""
    try:
        return [(t, z) for t, z in _S().all_cities(karten) if "_minor_" in t.split("/")[-1] or t.endswith("_minor")]
    except Exception:  # noqa
        return []


def load(karten, tile, size):
    key = (karten, tile, size)
    if key not in _MODELS:
        _MODELS[key] = VillageModel(karten, tile, size)
    return _MODELS[key]


def zone_share(m, defenders, attackers):
    """Share of all units inside the deployment zone of their side (the game deploys only there), None without zones."""
    dz = getattr(m, "def_zone", None)
    n_all = len(defenders) + len(attackers)
    if dz is None or not n_all:
        return None
    other = [qs for al, qs in m.zones.items() if al != dz]
    n = sum(1 for p in defenders if in_zone(p, m.zones[dz], VIL1_ZONE_TOL_M))
    n += sum(1 for p in attackers if any(in_zone(p, qs, VIL1_ZONE_TOL_M) for qs in other))
    return n / float(n_all)


def layout(m):
    """Maps with the same layout (copies under another name) count as one in the pick."""
    return (round(m.plaza[0] / 5.0), round(m.plaza[1] / 5.0), len(m.gaps))


def fit(m, defenders, attackers):
    """(score, defenders in the ring, attackers outside, units in houses, units in their deployment zone or None,
    a defender at the centre 1 or 0)."""
    if len(getattr(m, "ring", [])) < 3 or not defenders:
        return (-9.0, 0.0, 0.0, 1.0, None, 0.0)
    din = sum(1 for p in defenders if m.is_inside(*p)) / float(len(defenders))
    aout = (sum(1 for p in attackers if not m.is_inside(*p)) / float(len(attackers))) if attackers else 1.0
    allp = list(defenders) + list(attackers)
    hs = sum(1 for p in allp if m.in_house(*p)) / float(len(allp))
    zs = zone_share(m, defenders, attackers)
    pr = max(40.0, (getattr(m, "plaza_r", 0) or 0) + 20.0)
    pz = 1.0 if any(_d(p, m.plaza) <= pr for p in defenders) else 0.0
    return (din + 0.5 * aout + 2.0 * (din if zs is None else zs) + VIL1_PZ_W * pz - 2.0 * hs, din, aout, hs, zs, pz)


def rules_ok(f, need_zone=False):
    """The pick rules on a fit() tuple: defenders in the ring, few units in houses, units in their deployment zone."""
    if need_zone and f[4] is None:
        return False
    return not (f[1] < VIL1_FIT_MIN or f[3] > VIL1_HOUSE_MAX or (f[4] is not None and f[4] < VIL1_ZONE_MIN))


def pick(models, defenders, attackers, full=False):
    """(best model or None, text for the log). None when the best map breaks a rule or another layout is as good.
    full (VIL1b): (model, text, lead over the next other layout, 9.0 without one)."""
    rows = sorted(((fit(m, defenders, attackers), m) for m in models), key=lambda r: -r[0][0])
    if not rows:
        return (None, "no minor map in the map dump", 0.0) if full else (None, "no minor map in the map dump")
    f, best = rows[0]
    rival = next((r for r in rows[1:] if layout(r[1]) != layout(best)), None)
    lead = (f[0] - rival[0][0]) if rival else 9.0
    txt = "%s %s: points %.2f, defenders in the ring %.0f %%, attackers outside %.0f %%, units in their zone %s, " \
          "units in houses %.0f %%%s" % (
              best.tile.split("/")[-1], best.size, f[0], 100 * f[1], 100 * f[2],
              "?" if f[4] is None else "%.0f %%" % (100 * f[4]), 100 * f[3],
              (" (next %s %.2f)" % (rival[1].tile.split("/")[-1], rival[0][0])) if rival else "")
    if not rules_ok(f):
        best = None
    elif lead < VIL1_PICK_MARGIN:
        best, txt = None, txt + ", too close to the next map"
    return (best, txt, lead) if full else (best, txt)


def _short(m):
    return "%s %s" % (m.tile.split("/")[-1], m.size)


def recall(path, region):
    """VIL1b: the village map remembered for the campaign region ({"tile", "size", ...}) or None."""
    if not path or not region:
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        hit = d.get(region) if isinstance(d, dict) else None
        return hit if isinstance(hit, dict) and hit.get("tile") and hit.get("size") else None
    except (OSError, ValueError):
        return None


def remember(path, region, m):
    """VIL1b: remember region -> village map after a sure deployment pick (written atomically). True when written."""
    if not path or not region or m is None:
        return False
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        d = d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        d = {}
    old = d.get(region) or {}
    if (old.get("tile"), old.get("size")) == (m.tile, m.size):
        return False
    d[region] = {"tile": m.tile, "size": m.size, "seen": time.strftime("%Y-%m-%d %H:%M")}
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def choose(models, defenders, attackers, region=None, mem=None):
    """The loader result {"model", "text", "n", "sure", "lead"}. VIL1b: the map remembered for the region is taken when
    the deployment agrees with it (pick rules on that map, zones needed; sure "region"); else the pick over all maps,
    sure "deployment" when it leads every other layout by VIL1B_SURE_MARGIN (then remembered for the region)."""
    n, note = len(models), ""
    hit = recall(mem, region) if VIL1B_ON else None
    if hit:
        rm = next((m for m in models if (m.tile, m.size) == (hit["tile"], hit["size"])), None)
        f = fit(rm, defenders, attackers) if rm is not None else None
        if f is not None and rules_ok(f, need_zone=True):
            return {"model": rm, "n": n, "sure": "region", "lead": None,
                    "text": "%s from the region %s, the deployment agrees (defenders in the ring %.0f %%, units in "
                            "their zone %.0f %%, units in houses %.0f %%)" % (
                                _short(rm), region, 100 * f[1], 100 * f[4], 100 * f[3])}
        note = ", the map %s %s remembered for the region %s %s" % (
            hit["tile"].split("/")[-1], hit["size"], region,
            "does not fit the deployment" if rm is not None else "is not in the map dump")
    m, txt, lead = pick(models, defenders, attackers, full=True)
    sure = "deployment" if VIL1B_ON and m is not None and lead >= VIL1B_SURE_MARGIN else None
    if sure:
        txt += ", sure (lead %.2f)" % lead
        if region and remember(mem, region, m):
            txt += ", remembered for the region %s" % region
    return {"model": m, "text": txt + note, "n": n, "sure": sure, "lead": lead}


def _loader(s, karten, defenders, attackers, region=None):
    """Thread body: load every minor map, pick the one that fits the deployment (VIL1b: the region map first)."""
    try:
        models = []
        for tile, size in minor_maps(karten):
            try:
                models.append(load(karten, tile, size))
            except Exception:  # noqa
                continue
        s["load"] = choose(models, defenders, attackers, region, os.path.join(karten, VIL1B_FILE))
    except Exception as ex:  # noqa
        s["load"] = {"model": None, "text": "loader failed: %s: %s" % (type(ex).__name__, ex), "n": 0}


def model(tac, st, s=None):
    """The village model of this battle or None (still loading, no map fits, no map dump). Starts the loader once
    after the deployment; a model set by a test (state(tac)["model"]) is used as it is."""
    s = s or state(tac)
    if s["model"] is not None:
        return s["model"]
    ld = s.get("load")
    if isinstance(ld, dict):
        if s.get("loaded_said") is None:
            s["loaded_said"] = True
            tac.log("VIL1: village map %s (%d minor maps checked)" % (
                ("picked " + ld["text"]) if ld.get("model") else ("not found: " + ld["text"]), ld.get("n", 0)))
        s["model"] = ld.get("model")
        return s["model"]
    if ld == "running" or s["tries"]:
        return None
    gd = getattr(tac, "game_dir", None)
    if not gd:
        return None
    side = (tac.battle or {}).get("ai")
    dside = "A" if side == "defender" else "E"
    d = [_pos(u) for u in st["units"] if u.get("side") == dside and _alive(u)]
    a = [_pos(u) for u in st["units"] if u.get("side") != dside and _alive(u)]
    if len(d) < 2:
        s["placeholder"] = True    # VIL1b: the defenders may not be in the state yet (so1_evidence waits)
        return None
    xs, zs = [p[0] for p in d], [p[1] for p in d]
    if max(xs) - min(xs) < VIL1_SPREAD_M and max(zs) - min(zs) < VIL1_SPREAD_M:
        s["placeholder"] = True
        return None    # placeholder before the deployment
    import twai_paths as P
    region = _region(gd) if VIL1B_ON else None   # VIL1b: campaign region of twai_prebattle.txt
    s["tries"], s["load"] = 1, "running"
    threading.Thread(target=_loader, args=(s, P.data_path(gd, "twai_karten"), d, a, region), daemon=True).start()
    return None


def _region(gd):
    """VIL1b: region key of the settlement of this battle (twai_terrain.siege_region of twai_prebattle.txt) or None."""
    try:
        tt = sys.modules.get("twai_terrain") or __import__("twai_terrain")
        return tt.siege_region(tt.read_prebattle(gd))
    except Exception:  # noqa
        return None


def so1_evidence(tac, st, now):
    """VIL1b, SO1 hook (twai_battlefield.check): text of a sure village map pick (the region map the deployment agrees
    with, or a deployment pick far ahead of every other layout); PENDING while the pick is still to come (placeholder
    positions or loader running, at most VIL1B_WAIT_S); else None (a weak pick or none: SO1 decides as before).
    Starts the pick already in the deployment (model), so the level easy start plan finds the map."""
    if not (VIL1_ON and VIL1B_ON) or not st or not st.get("units") or not village(tac):
        return None
    s = state(tac)
    try:
        m = model(tac, st, s)
    except Exception as ex:  # noqa
        tac.log("VIL1 error: %s: %s (no village evidence for the sally check)" % (type(ex).__name__, ex))
        return None
    ld = s.get("load")
    if m is not None or isinstance(ld, dict):
        sure = ld.get("sure") if isinstance(ld, dict) and ld.get("model") is m else None
        if m is None or not sure:
            return None
        return "VIL1 village map %s %s" % (_short(m), "from the region" if sure == "region" else "sure from the deployment")
    if ld != "running" and not s.get("placeholder"):
        return None
    t0 = s.setdefault("so1_t0", now)
    if now - t0 <= VIL1B_WAIT_S:
        return PENDING
    _say(tac, s, "so1wait", "VIL1: village map pick not ready after %.0f s, the sally check decides without it"
         % VIL1B_WAIT_S)
    return None


# ---------------------------------------------------------------- gate and decisions

def village(tac):
    """True in a village or fort battle: campaign battle type settlement_unfortified (kind settlement or siege), side
    known, no sally out, no walled siege mode."""
    b = getattr(tac, "battle", None) or {}
    if b.get("battle_type") not in VIL1_BATTLE_TYPES and b.get("kind") != "settlement":
        return False
    if b.get("sally") or b.get("kind") not in ("settlement", "siege"):
        return False
    try:
        if tac.siege_def() or tac.siege_att():
            return False
    except Exception:  # noqa
        pass
    return b.get("ai") in ("defender", "attacker")


def prompt_kind(battle):
    """VIL1b, twai_startplan.build_system_prompt: the battle kind for the strategy files. A village (kind siege, battle
    type settlement_unfortified, no sally) gets "settlement" (strategy_field.md + strategy_settlement.md), not the
    siege files; everything else keeps its kind."""
    b = battle or {}
    if (VIL1_ON and VIL1B_ON and b.get("kind") == "siege" and b.get("battle_type") in VIL1_BATTLE_TYPES
            and not b.get("sally")):
        return "settlement"
    return b.get("kind")


def power_ratio(tac, st):
    own = [u for u in st["units"] if u.get("side") == "A" and _alive(u)]
    his = _his(st)
    po, ph = sum(_power(tac, u) for u in own), sum(_power(tac, u) for u in his)
    return (po / ph) if ph > 0 else 99.0


def hold_check(tac, st, gaps, holders):
    """common.10 hold check: every gap gets a holder at least "even" against his strongest foot. (yes, text)."""
    foot = [e for e in _his(st) if not _is_cav(tac, e) and _role(tac, e) not in MISSILE_FOOT]
    if not foot or not gaps:
        return True, "no enemy foot"
    top = max(foot, key=lambda e: _power(tac, e))
    try:
        SP = sys.modules.get("twai_startplan") or __import__("twai_startplan")
        good = sum(1 for u in holders if SP.verdict(tac, u, top)[0] in ("wins", "even"))
    except Exception:  # noqa
        good = 0
    return good >= len(gaps), "%d of %d gaps with a holder at least even against %s" % (
        min(good, len(gaps)), len(gaps), top["id"])


def defence_mode(tac, st, s=None):
    """"field" (settlement.11, common.10 field check) or "hold"; decided once."""
    s = s or state(tac)
    if s["mode"] is None:
        r = power_ratio(tac, st)
        s["mode"], s["ratio"] = ("field" if r >= VIL1_FIELD_RATIO else "hold"), r
    return s["mode"]


def attack_mode(tac, st, s=None):
    """"mass" (all gaps at once) or "quality" (through one gap); decided once."""
    s = s or state(tac)
    if s["amode"] is None:
        own = [u for u in st["units"] if u.get("side") == "A" and _alive(u)]
        his = _his(st)
        mo, mh = sum(u.get("men", 0) for u in own), sum(u.get("men", 0) for u in his)
        po, ph = sum(_power(tac, u) for u in own), sum(_power(tac, u) for u in his)
        cpm = ((po / mo) / (ph / mh)) if mo and mh and ph else 1.0
        try:
            qh = float(__import__("twai_sitprofile").QUAL_HIGH)
        except Exception:  # noqa
            qh = 1.25
        s["amode"] = "quality" if (cpm >= qh or mo < mh) else "mass"
        s["cpm"], s["men"] = cpm, (mo, mh)
    return s["amode"]


# ---------------------------------------------------------------- claims

def _src(s):
    """Writer name of a state dict: "VIL1", or the module that reuses this code with its own state (FORT1)."""
    return (s or {}).get("src") or SRC


def _place(s):
    return (s or {}).get("place") or "village"


def _may(tac, uid, now, src=SRC):
    try:
        return bool(_acl().may_take(tac, uid, src, now, log=True))
    except Exception:  # noqa
        return True


def _group(tac, s, out, used, uid, name, now, **g):
    g = dict(g, name=_src(s) + " " + name, units=[uid])
    out.append(g)
    used.add(uid)
    try:
        _acl().write(tac, uid, _src(s), name, now)
    except Exception:  # noqa
        pass
    s["mine_now"].add(uid)


def _release_old(tac, s):
    for uid in s["mine"] - s["mine_now"]:
        try:
            c = _acl().claim_of(tac, uid)
            if c and c.get("src") == _src(s):
                _acl().release(tac, uid)
        except Exception:  # noqa
            pass
    s["mine"] = s["mine_now"]


def _free(tac, st, used, now, src=SRC):
    return [u for u in tac.own(st) if u["id"] not in used and _may(tac, u["id"], now, src)]


def _threat(tac, his, g):
    return sum(_power(tac, e) / max(30.0, _d(_pos(e), g["pt"])) for e in his)


def _nearest(u, foes, near=None, within=1e9):
    p = near or _pos(u)
    c = [e for e in foes if _d(_pos(e), p) <= within]
    return min(c, key=lambda e: _d(_pos(e), p)) if c else None


def _range(tac, u):
    r = u.get("range")
    if not r:
        try:
            r = ((tac.db.get(u["type"]) or {}).get("missile") or {}).get("range")
        except Exception:  # noqa
            r = None
    return float(r or 120.0)


def _shoot_or_stand(tac, s, out, used, u, spot, face, foes, name, now):
    e = _nearest(u, foes, near=spot, within=_range(tac, u) * 0.95)
    if e is not None and _d(_pos(u), spot) < 25.0:
        _group(tac, s, out, used, u["id"], name + " shoot", now, task="attack", target=e["id"],
               keep_range_m=_range(tac, u) * 0.8, on_target_lost="halt")
    else:
        _group(tac, s, out, used, u["id"], name, now, task="move", to=list(spot), face=list(face), shape="line",
               run=_d(_pos(u), spot) > 60.0)


# ---------------------------------------------------------------- defence (old D2, settlement.10 and .11)

def _field_out(tac, st, s, m, his):
    """settlement.11: no VIL1 group; an anchor inside the ring goes in front of the houses towards the enemy."""
    hc = _mean(_pos(e) for e in his)
    if hc is None:
        return
    v = _norm(hc[0] - m.plaza[0], hc[1] - m.plaza[1])
    fp = _add(m.plaza, v, (m.ring_r or 100.0) + VIL1_FIELD_OUT_M)
    _say(tac, s, "field", "VIL1: mass advantage (power %.2f >= %.1f, common.10): fight in the open in front of the "
         "houses (settlement.11), the field step leads" % (s.get("ratio", 0), VIL1_FIELD_RATIO))
    a = getattr(tac, "anchor", None)
    if not s["anchor_moved"] and a is not None and (m.is_inside(*a) or _d(a, m.plaza) < (m.ring_r or 0)):
        s["anchor_moved"] = True
        tac.anchor, tac.face = (fp[0], fp[1]), (hc[0], hc[1])
        tac.log("VIL1: anchor (%d, %d) inside the houses moved in front of them to (%d, %d)" % (
            round(a[0]), round(a[1]), round(fp[0]), round(fp[1])))


def assign_holders(tac, st, gaps, units):
    """settlement.10 holder order: {gap name: [uid, ...]} and the spare/rest lists. gaps ranked by threat first."""
    his = _his(st)
    ranked = sorted(gaps, key=lambda g: -_threat(tac, his, g))
    hold = sorted([u for u in units if holder_rank(tac, u) is not None],
                  key=lambda u: (holder_rank(tac, u), -_power(tac, u), u["id"]))
    other_foot = [u for u in units if holder_rank(tac, u) is None and not _is_cav(tac, u) and not _is_general(tac, u)
                  and _role(tac, u) not in MISSILE_FOOT and _role(tac, u) not in ("artillery", "elephant", "chariot")]
    spare = []
    if not other_foot and len(hold) > 1:
        spare = [hold.pop()]          # common.10: a spare unit for help now and then
    plan = {g["name"]: [] for g in ranked}
    for g in ranked:
        if hold:
            plan[g["name"]].append(hold.pop(0))
    for i, g in enumerate(ranked):
        if hold and holder_rank(tac, hold[0]) <= 1 and (g["width"] > VIL1_ONE_UNIT_M or i == 0):
            plan[g["name"]].append(hold.pop(0))
    return ranked, plan, spare + hold


def _holder_plan(tac, st, s, m, free):
    """The gap holders, fixed once (no back and forth when he moves): (ranked gaps, {gap: [free holders]}, the free
    holder units left over). A gap whose holders all fell or ran gets the best free holder of the rest (the spare)."""
    rank = lambda u: (holder_rank(tac, u), -_power(tac, u), u["id"])
    hp = s.get("hplan")
    if hp is None:
        ranked, plan, _rest = assign_holders(tac, st, m.gaps, free)
        hp = s["hplan"] = {"ranked": [g["name"] for g in ranked], "lost": set(),
                           "plan": {k: [u["id"] for u in v] for k, v in plan.items()}}
    else:
        live = {u["id"] for u in st["units"] if u.get("side") == "A" and _alive(u)}
        for k in hp["ranked"]:
            had = hp["plan"][k]
            hp["plan"][k] = [x for x in had if x in live]
            if had and not hp["plan"][k]:
                hp["lost"].add(k)
        planned = {x for v in hp["plan"].values() for x in v}
        spare = sorted([u for u in free if u["id"] not in planned and holder_rank(tac, u) is not None], key=rank)
        for k in [k for k in hp["ranked"] if k in hp["lost"]]:
            if spare:
                u = spare.pop(0)
                hp["plan"][k].append(u["id"])
                hp["lost"].discard(k)
                tac.log("%s: the holders of the %s are gone, %s (%s) takes the gap" % (
                    _src(s), k, u["id"], HOLDER_WORD[holder_rank(tac, u)]))
    by_id = {u["id"]: u for u in free}
    gl = {g["name"]: g for g in m.gaps}
    planned = {x for v in hp["plan"].values() for x in v}
    ranked = [gl[k] for k in hp["ranked"] if k in gl]
    plan = {g["name"]: [by_id[x] for x in hp["plan"][g["name"]] if x in by_id] for g in ranked}
    rest = sorted([u for u in free if u["id"] not in planned and holder_rank(tac, u) is not None], key=rank)
    return ranked, plan, rest


def _defend(tac, st, s, m, foes, used, now):
    his = _his(st)
    if defence_mode(tac, st, s) == "field":
        _field_out(tac, st, s, m, his)
        return []
    out = []
    free = _free(tac, st, used, now)
    ranked, plan, rest = _holder_plan(tac, st, s, m, free)
    if "hold" not in s["said"]:
        ok, why = hold_check(tac, st, m.gaps, [u for v in plan.values() for u in v])
        _say(tac, s, "hold", "VIL1: village defence, power %.2f < %.1f (common.10): stay and block the gaps; hold "
             "check %s (%s)" % (s.get("ratio", 0), VIL1_FIELD_RATIO, "yes" if ok else "no", why))
        _say(tac, s, "plan", "VIL1: gap holders " + "; ".join(
            "%s %d m: %s" % (g["name"], round(g["width"]), ", ".join(
                "%s (%s)" % (u["id"], HOLDER_WORD[holder_rank(tac, u)]) for u in plan[g["name"]]) or "open")
            for g in ranked))
    cm = _contact()
    top = ranked[0] if ranked else None
    by = {g["name"]: g for g in ranked}
    fighting = {}
    for name, us in plan.items():
        g = by[name]
        lat = (g["out"][1], -g["out"][0])
        spot0 = _add(g["pt"], g["out"], -VIL1_HOLD_IN_M)
        face = _add(g["pt"], g["out"], 60.0)
        for k, u in enumerate(us):
            off = 0.0 if len(us) == 1 else (-1 if k == 0 else 1) * min(g["width"] / 4.0, 20.0)
            spot = _add(spot0, lat, off)
            e = next((e for e in foes if _d(_pos(e), _pos(u)) < cm * 1.4 and _d(_pos(e), g["pt"]) <= VIL1_FIGHT_M),
                     None)
            if e is not None:
                fighting.setdefault(name, []).append(e)
                _group(tac, s, out, used, u["id"], "hold %s %s fight" % (name, u["id"]), now, task="attack",
                       target=e["id"], on_target_lost="halt")
            else:
                _group(tac, s, out, used, u["id"], "hold %s %s" % (name, u["id"]), now, task="move", to=list(spot),
                       face=list(face), shape="line", run=_d(_pos(u), spot) > 60.0)
    if top is None:
        return out
    centre = m.plaza
    rpt = _add(centre, (top["pt"][0] - centre[0], top["pt"][1] - centre[1]), VIL1_RESERVE_SHARE)
    inside = [e for e in foes if m.is_inside(*_pos(e)) and min(_d(_pos(e), g["pt"]) for g in m.gaps) > VIL1_FIGHT_M]
    helped = set()
    left = []
    for u in rest + [u for u in free if u["id"] not in used and holder_rank(tac, u) is None]:
        if u["id"] in used:
            continue
        r = _role(tac, u)
        if _is_general(tac, u):
            _group(tac, s, out, used, u["id"], "general %s" % u["id"], now, task="move", to=list(centre),
                   face=list(top["pt"]), shape="line", run=_d(_pos(u), centre) > 80.0)
        elif r in MISSILE_FOOT:
            left.append(("m", u))
        elif r in RIDERS and _is_cav(tac, u):
            left.append(("c", u))
        elif not _is_cav(tac, u) and r not in ("artillery", "elephant", "chariot"):
            left.append(("f", u))
    mi = 0
    for kind, u in left:
        if kind == "m":
            g = ranked[min(mi % 2, len(ranked) - 1)]
            lat = (g["out"][1], -g["out"][0])
            spot = _add(_add(g["pt"], g["out"], -(VIL1_HOLD_IN_M + VIL1_MISSILE_BACK_M)), lat, (mi // 2) * 15.0)
            mi += 1
            _shoot_or_stand(tac, s, out, used, u, spot, _add(g["pt"], g["out"], 60.0), foes,
                            "missiles %s %s" % (g["name"], u["id"]), now)
            continue
        e = _nearest(u, inside)
        if e is None and kind == "f":
            for name, es in fighting.items():
                hm = sum(x["men"] for x in plan[name])
                em = sum(x["men"] for x in es)
                if name not in helped and em > hm:
                    helped.add(name)
                    e = min(es, key=lambda x: _d(_pos(x), _pos(u)))
                    break
        if e is not None:
            extra = {"attack_from": "rear"} if kind == "c" else {}
            _group(tac, s, out, used, u["id"], "%s %s on %s" % ("riders" if kind == "c" else "reserve", u["id"],
                                                                 e["id"]), now, task="attack", target=e["id"],
                   on_target_lost="halt", **extra)
        else:
            _group(tac, s, out, used, u["id"], "%s %s" % ("riders" if kind == "c" else "reserve", u["id"]), now,
                   task="move", to=list(rpt), face=list(top["pt"]), shape="line", run=_d(_pos(u), rpt) > 80.0)
    return out


# ---------------------------------------------------------------- attack (old D3, settlement.10 and .6)

def _attack_plan(tac, st, s, m, his, foot):
    """Which foot goes through which gap, fixed once (no swing when he moves): (gaps, {gap: [free foot]}, all gaps by
    distance). Mass: every gap one unit, the nearest gaps first, the rest round robin. Quality: all through the gap
    with the fewest of his men. A foot unit not in the plan (freed later) joins the main gap."""
    ap = s.get("aplan")
    if ap is None:
        mc = _mean(_pos(u) for u in foot)
        near = sorted(m.gaps, key=lambda g: _d(_add(g["pt"], g["out"], VIL1_STAGE_M), mc))
        if attack_mode(tac, st, s) == "quality":
            gs = [min(near, key=lambda g: (sum(e["men"] for e in his if _d(_pos(e), g["pt"]) <= VIL1_QUIET_M),
                                           _d(g["pt"], mc)))]
        else:
            gs = near[:len(foot)]
        want = {g["name"]: [] for g in gs}
        pool = list(foot)
        for g in gs:            # every gap one unit, the nearest
            if pool:
                u = min(pool, key=lambda u: _d(_pos(u), g["pt"]))
                pool.remove(u)
                want[g["name"]].append(u["id"])
        for k, u in enumerate(pool):          # the rest round robin, nearest gaps first
            want[gs[k % len(gs)]["name"]].append(u["id"])
        ap = s["aplan"] = {"gaps": [g["name"] for g in gs], "near": [g["name"] for g in near], "want": want}
    planned = {x for v in ap["want"].values() for x in v}
    for u in foot:
        if u["id"] not in planned:
            ap["want"][ap["gaps"][0]].append(u["id"])
    by_id = {u["id"]: u for u in foot}
    gl = {g["name"]: g for g in m.gaps}
    gs = [gl[k] for k in ap["gaps"]]
    want = {k: [by_id[x] for x in ap["want"][k] if x in by_id] for k in ap["gaps"]}
    return gs, want, [gl[k] for k in ap["near"]]


def _stage_m(s, name):
    """Staging distance of a gap: FORT2 (twai_fort2.attack_prep) puts it out of tower range, else VIL1_STAGE_M."""
    return (s.get("stage_m") or {}).get(name, VIL1_STAGE_M)


def _attack(tac, st, s, m, foes, used, now):
    his = _his(st)
    hf = [e for e in his if not _is_cav(tac, e)]
    share = (sum(1 for e in hf if m.is_inside(*_pos(e))) / float(len(hf))) if hf else 0.0
    w, pl = _src(s), _place(s)
    if s["open"] and share >= VIL1_INSIDE_SHARE + 0.1:
        s["open"] = False
        tac.log("%s: he is back in the %s (%.0f %% of his foot), the gap attack leads again" % (w, pl, 100 * share))
    elif not s["open"] and share < VIL1_INSIDE_SHARE:
        s["open"] = True
        tac.log("%s: only %.0f %% of his foot in the %s, he came out: the field step leads" % (w, 100 * share, pl))
    if s["open"]:
        return []
    free = _free(tac, st, used, now, w)
    foot = sorted([u for u in free if holder_rank(tac, u) is not None], key=lambda u: (-_power(tac, u), u["id"]))
    if not foot:
        return []
    gs, want, near = _attack_plan(tac, st, s, m, his, foot)
    mode = attack_mode(tac, st, s)
    out = []
    _say(tac, s, "amode", "%s: %s attack by %s (cost per man %.2f, men %d vs %d): %s" % (
        w, pl, mode, s.get("cpm", 0), s["men"][0], s["men"][1],
        "mass on %d gaps at once" % len(gs) if mode == "mass" else "quality through the %s" % gs[0]["name"]))
    cm = _contact()
    by = {g["name"]: g for g in gs}
    if s["t0"] is None:
        s["t0"] = now
    if not s["go"]:
        ready = all(_d(_pos(u), _add(by[n]["pt"], by[n]["out"], _stage_m(s, n) + i * VIL1_STAGE_STEP_M)) <= VIL1_READY_M
                    for n, us in want.items() for i, u in enumerate(us))
        hit = any(_nearest(u, foes, within=cm * 2.0) for u in foot)
        if ready or hit or now - s["t0"] >= VIL1_STAGE_WAIT_S:
            s["go"] = True
            tac.log("%s: all gap groups go at once (%s)" % (w, "all ready" if ready else (
                "contact" if hit else "%d s waited" % VIL1_STAGE_WAIT_S)))
    for n, us in want.items():
        g = by[n]
        for i, u in enumerate(us):
            uid = u["id"]
            stage = _add(g["pt"], g["out"], _stage_m(s, n) + i * VIL1_STAGE_STEP_M)
            e = _nearest(u, foes, within=cm * 1.4)
            if e is not None:
                _group(tac, s, out, used, uid, "%s %s fight" % (n, uid), now,
                       task="attack", target=e["id"], on_target_lost="nearest")
                continue
            if not s["go"]:
                _group(tac, s, out, used, uid, "%s %s stage" % (n, uid), now, task="move",
                       to=list(stage), face=list(g["pt"]), shape="column", run=_d(_pos(u), stage) > 80.0)
                continue
            if s["through"].get(uid) or _d(_pos(u), g["pt"]) <= VIL1_THROUGH_M:
                s["through"][uid] = True
            if not s["through"].get(uid):
                _group(tac, s, out, used, uid, "%s %s through" % (n, uid), now, task="move",
                       to=list(g["inner"]), waypoints=[list(g["pt"])], face=list(m.plaza), shape="column", run=True)
                continue
            e = _nearest(u, foes, within=VIL1_NEAR_FOE_M)
            if e is not None:
                _group(tac, s, out, used, uid, "%s %s attack" % (n, uid), now, task="attack",
                       target=e["id"], on_target_lost="nearest", run=True)
            else:
                _group(tac, s, out, used, uid, "%s %s to the centre" % (n, uid), now,
                       task="move", to=list(m.plaza), face=list(m.plaza), shape="column", run=True)
    main = gs[0]
    others = [g for g in near if g is not main] or [main]
    engaged = [e for e in foes if any(_d(_pos(e), _pos(u)) < cm * 1.4 for u in foot)]
    mi = 0
    for u in [u for u in free if u["id"] not in used]:
        r = _role(tac, u)
        if _is_general(tac, u):
            rear = _add(main["pt"], main["out"], VIL1_STAGE_M + VIL1_REAR_M)
            _group(tac, s, out, used, u["id"], "general %s" % u["id"], now, task="move", to=list(rear),
                   face=list(main["pt"]), shape="line", run=_d(_pos(u), rear) > 80.0)
        elif r in MISSILE_FOOT:
            lat = (main["out"][1], -main["out"][0])
            spot = _add(_add(main["pt"], main["out"], VIL1_STAGE_M + 25.0), lat, (mi - 0.5) * 20.0)
            mi += 1
            _shoot_or_stand(tac, s, out, used, u, spot, main["pt"], foes, "missiles %s" % u["id"], now)
        elif r in RIDERS and _is_cav(tac, u):
            e = _nearest(u, engaged, within=300.0)
            if e is not None:
                _group(tac, s, out, used, u["id"], "riders %s on %s" % (u["id"], e["id"]), now, task="attack",
                       target=e["id"], attack_from="rear", on_target_lost="halt", run=True)
            else:
                g = others[0]
                lurk = _add(g["pt"], g["out"], VIL1_LURK_M)
                _group(tac, s, out, used, u["id"], "riders %s lurk" % u["id"], now, task="move", to=list(lurk),
                       face=list(g["pt"]), shape="line", run=_d(_pos(u), lurk) > 80.0)
    return out


# ---------------------------------------------------------------- hook

def groups(tac, st, foes, used):
    """Tactician.step hook (after AM1, before the lines): VIL1 groups; their units join used."""
    if not VIL1_ON or not village(tac):
        return []
    s = state(tac)
    s["mine_now"] = set()
    out = []
    used0 = set(used)
    try:
        if st.get("phase") != "deploy":
            m = model(tac, st, s)
            if m is not None and m.gaps and foes:
                now = st.get("tick") or 0
                if (tac.battle or {}).get("ai") == "defender":
                    out = _defend(tac, st, s, m, foes, used, now)
                else:
                    out = _attack(tac, st, s, m, foes, used, now)
            elif m is not None and not m.gaps:
                _say(tac, s, "nogap", "VIL1: village map %s has no gaps, the field step leads" % m.tile)
    except Exception as ex:  # noqa
        out = []
        used.intersection_update(used0)
        tac.log("VIL1 error: %s: %s (the engine leads this tick)" % (type(ex).__name__, ex))
    _release_old(tac, s)
    return out


# ---------------------------------------------------------------- level easy (twai_localplan.step hook)

def local_plan(tac, st):
    """Start plan in Claude's answer format for a village or fort battle at level easy, or None (switch off, no
    village, no units, no village map picked yet: the default plan as today). The groups come from groups() each
    tick; the plan sets posture, anchor and face."""
    if not VIL1_ON or not village(tac):
        return None
    own = tac.own(st)
    his = _his(st)
    s = state(tac)
    m = s.get("model")
    if not own or not his or m is None or not m.gaps:
        return None
    side = (tac.battle or {}).get("ai")
    hc = _mean(_pos(e) for e in his)
    centre, rr = m.plaza, m.ring_r or 100.0
    if side == "defender":
        v = _norm(hc[0] - centre[0], hc[1] - centre[1])
        if defence_mode(tac, st, s) == "field":
            fp = _add(centre, v, rr + VIL1_FIELD_OUT_M)
            intent = ("Local plan (village, VIL1): mass advantage, power %.2f >= %.1f (common.10): fight in the open "
                      "in front of the houses (settlement.11)." % (s["ratio"], VIL1_FIELD_RATIO))
            plan = {"intent": intent, "keep_plan": False, "posture": "defend", "anchor": [fp[0], fp[1]],
                    "face": [hc[0], hc[1]], "min_reserve": 0}
        else:
            intent = ("Local plan (village, VIL1): stay and block every gap between the houses with 1 to 2 pikes or "
                      "hoplites (settlement.10), missiles and a reserve inside, the general behind; no withdraw.")
            plan = {"intent": intent, "keep_plan": False, "posture": "defend", "anchor": [centre[0], centre[1]],
                    "face": [hc[0], hc[1]], "min_reserve": 1}
    else:
        oc = _mean(_pos(u) for u in own)
        v = _norm(oc[0] - centre[0], oc[1] - centre[1])
        ap = _add(centre, v, rr + VIL1_STAGE_M + 40.0)
        mode = attack_mode(tac, st, s)
        intent = ("Local plan (village, VIL1): attack by %s (settlement.10): %s, then fight through to the centre."
                  % (mode, "mass on all gaps at once" if mode == "mass" else "quality through one gap"))
        plan = {"intent": intent, "keep_plan": False, "posture": "attack", "anchor": [ap[0], ap[1]],
                "face": [centre[0], centre[1]], "min_reserve": 0}
    return plan
