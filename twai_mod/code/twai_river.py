"""twai_river.py - RIV1 (owner rules twai_dev/docs/karte/battle_river.md river.1 to river.10): river and bridge battles.

Why: a river battle looks like a field battle whose map has a river (river.4); the field logic walks into fords one
by one, camps at the river or sends the general alone over. RIV1 runs only until the crossing phase is over, then the
field step decides (river.7).

Detection (owner brief 25.11.): a river crossing has its own campaign pb.battle_type (LV1 logs "battle type X, maybe a
river crossing" for every type other than land_normal; the db table battle_types lists river_crossing_battle). A
candidate is a field battle with a known side whose battle type is not land_normal or land_sally. It becomes a river
battle when the TR1 terrain (twai_terrainmap, tac.tr1) knows water and crossings and the river lies between the two
armies. Sources: Claude's preview map (levels 2 and 3, crossings and river lines) or the game grid (after owner test
T1). Live unit heights show no water: RIV1 logs "crossings unknown" and the field logic leads (no ford guess from
heights). land_normal never gets a RIV1 group, also on a map with a river.
Every outcome logs the raw battle type once: "RIV1: battle type <bt>: ..." (G-RIV1 check).

Model (once per terrain source): water samples, river line (Claude's river line, else a binned fit through the water),
half width, crossings = the source's crossings plus clusters of ford samples. A game grid ford counts only when a walk
across the river along the local normal meets no deep water (river tiles have shallow banks along their length).
Pieces closer than RIV1_MERGE_M are one crossing. Per crossing: near exit (our bank), far exit (his bank), normal.

Defence (ai defender):
- quality (river.1, river.5): every crossing gets 1 to 2 blockers, pikes and hoplites first, heavy ones best (then
  spears, swords), the most threatened crossing first; a second blocker on a wide or the most threatened crossing.
  A blocker stands at the near exit and fights only enemies close to it. Help now and then: a blocker in melee gets
  one helper from the support for RIV1_HELP_S, then that block rests RIV1_HELP_REST_S. Missiles behind the blocks,
  the support and riders behind, the general further back.
- mass (river.2, river.6): the army waits RIV1_BACK_M back in the open and destroys him unit by unit as he comes
  over (conveyor belt: RIV1_GANG of ours per unit of his on our bank, nothing chases into the water); one blocker
  at the most threatened crossing only when it is at least even against his strongest foot.
- Both: units that came over past a block meet the conveyor; when RIV1_FIELD_SHARE of his army is over, one field
  battle (simple version of river.6): the field logic leads for good.
Attack (ai attacker, river.3, river.7 to river.10):
- mass: up to RIV1_MAX_CROSS crossings at once, the army split along the river; quality or one crossing: one
  crossing (an unheld one first), the strongest RIV1_FIRST_N foot cross first and hold a bridgehead, the rest
  follows after them or after RIV1_WAIT_S (river.3: never camp at the river).
- Each crossing unit gets a one unit group over the waypoints near exit and far exit (the executor shifts the
  waypoints of a multi unit group by the slot offset) to its landing slot at most RIV1_AHEAD_M beyond the far exit;
  units over hold their slot and fight only what touches them (river.8 coherence). Riders cross when RIV1_RIDER_SHARE
  of the foot is over, the general when RIV1_GEN_SHARE is over; an army of RIV1_CAV_ALL riders crosses at once.
- A held crossing (his foot at the far exit or in the crossing, river.10): the strongest unit (best verdict) attacks
  first, a second from the same side only when the first is losing, the rest waits at the staging point and the
  missiles shoot; with mass, half of the waiting units go to another crossing.
- Done when RIV1_DONE_SHARE of the crossing units is over: the anchor moves to the far bank, the field logic leads.
Level easy: local_plan(tac, st) gives a start plan in Claude's answer format (twai_localplan.step hook after VIL1).

Arbiter (twai_arbclaim): a unit is taken only when may_take allows "RIV1" (class task, twai_arbiter.OWNERS row
"RIV1 "); the claims are written and released like VIL1. Groups "RIV1 ...". Units join used. Never raises: an error
logs "RIV1 error: ..." and the engine leads that tick. Switch RIV1_ON off: no group, no plan, no log, no state.
Numbers marked guessed are guesses (owner questions); "far ahead" (river.8) is open in battle_river.md.
State tac._riv1. No import of twai_tactics.
"""
import math
import sys
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)

RIV1_ON = True
RIV1_PLAIN_TYPES = ("land_normal", "land_sally")   # never a river battle (LV1: land_normal is the plain field battle)
RIV1_SAMPLE_M = 20.0        # guessed: water sample step over the map
RIV1_SAMPLES_MAX = 120      # samples per map side at most (larger maps get a larger step)
RIV1_BIN_M = 40.0           # guessed: river line, one point per this much length along the river
RIV1_MERGE_M = 80.0         # guessed: crossing pieces closer than this are one crossing
RIV1_WALK_M = 5.0           # guessed: step of the walk across the water band (ford check)
RIV1_WALK_MAX_M = 200.0     # guessed: the walk gives up this far from the river line (no bank: no crossing)
RIV1_BANK_M = 15.0          # guessed: an exit stands this far beyond the water edge
RIV1_ONE_UNIT_M = 40.0      # guessed: a crossing wider than this gets a second blocker (river.5: 1 to 2)
RIV1_BLOCK_FIGHT_M = 60.0   # guessed: a blocker fights only enemies this close to its exit (no chase)
RIV1_CONTACT_M = 35.0       # guessed: melee contact (the tactician's CONTACT 25 m times 1.4)
RIV1_HELP_S = 30.0          # guessed: river.5 "help now and then": a helper fights this long ...
RIV1_HELP_REST_S = 30.0     # guessed: ... then that block gets no help for this long
RIV1_SUPPORT_M = 120.0      # guessed: quality defence, the support stands this far behind the blocks
RIV1_BACK_M = 250.0         # guessed: mass defence, the army waits this far back from the river (open field)
RIV1_MISSILE_BACK_M = 40.0  # guessed: missiles stand this far behind a block or before the waiting army
RIV1_OVER_M = 10.0          # guessed: a unit this far beyond the water edge has come over
RIV1_GANG = 2               # guessed: river.6, own units per enemy unit that came over
RIV1_FIELD_SHARE = 0.5      # guessed: river.6 simple version: this share of his army over: one field battle
RIV1_STAGE_M = 60.0         # guessed: attack, waiting units stand this far before the near exit
RIV1_LAND_M = 50.0          # guessed: mass attack, the landing row this far beyond the far exit
RIV1_HEAD_M = 70.0          # guessed: quality attack, the bridgehead row this far beyond the far exit
RIV1_SLOT_M = 45.0          # guessed: slot spacing along a landing row
RIV1_ROW_M = 35.0           # guessed: spacing of the landing rows
RIV1_ROW_N = 6              # guessed: units per landing row (more when the rows would reach too far)
RIV1_FIRST_N = 2            # guessed: quality attack, the strongest this many foot cross first
RIV1_AHEAD_M = 150.0        # open (battle_river.md numbers): river.8 "far ahead"; no slot deeper beyond the far exit
RIV1_WAIT_S = 45.0          # guessed: river.3, the rest waits for the first wave at most this long
RIV1_HELD_M = 70.0          # guessed: his foot this close to the far exit holds the crossing (river.10)
RIV1_LOSING_GAP = 0.1       # guessed: river.10, the first is losing when its men share is this far under his
RIV1_DONE_SHARE = 0.75      # guessed: river.7, this share of the crossing units over: the field logic takes over
RIV1_CAV_ALL = 0.75         # guessed: river.8, an army with this share of riders crosses all at once
RIV1_RIDER_SHARE = 0.3      # guessed: river.8, riders cross when this share of the foot is over
RIV1_GEN_SHARE = 0.5        # guessed: river.8, the general crosses when this share of the foot is over
RIV1_MAX_CROSS = 3          # guessed: river.9, a mass attack uses at most this many crossings
RIV1_REACH = 1.6            # guessed: river.9, crossings up to this times the nearest distance (plus 100 m) count

SRC = "RIV1"
MISSILE_FOOT = ("missile_inf", "javelin_inf")
VRANK = {"wins": 0, "even": 1, "loses": 2, "never": 3}


# ---------------------------------------------------------------- helpers

def _acl():
    return sys.modules.get("twai_arbclaim") or __import__("twai_arbclaim")


def _TM():
    return sys.modules.get("twai_terrainmap") or __import__("twai_terrainmap")


def _pos(u):
    return float(u["x"]), float(u["z"])


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _norm(dx, dz):
    n = math.hypot(dx, dz)
    return (dx / n, dz / n) if n > 1e-9 else (0.0, 0.0)


def _add(p, v, k=1.0):
    return p[0] + v[0] * k, p[1] + v[1] * k


def _mean(pts):
    pts = list(pts)
    if not pts:
        return None
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


def _median(vals):
    v = sorted(vals)
    return v[len(v) // 2] if v else 0.0


def state(tac):
    s = tac.__dict__.get("_riv1")
    if s is None:
        s = tac.__dict__["_riv1"] = {"said": set(), "mine": set(), "mine_now": set(), "key": None, "model": None,
                                     "mode": None, "done": False, "t0": None, "blocks": None, "help": {},
                                     "belt": {}, "att": None, "fight": {}, "split": set(), "anchor_moved": False}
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


def _armour(tac, u):
    try:
        d = tac.db.get(u["type"]) or {}
        return float(d.get("armour_ref") or d.get("armour") or 0)
    except Exception:  # noqa
        return 0.0


def _kind(tac, u):
    """general, artillery, rider, missile or foot."""
    if _is_general(tac, u):
        return "general"
    r = _role(tac, u)
    if r == "artillery":
        return "artillery"
    if _is_cav(tac, u):
        return "rider"
    return "missile" if r in MISSILE_FOOT else "foot"


def holder_rank(tac, u):
    """river.5 blocker order: 0 pikes, 1 hoplites (spear phalanx), 2 spears, 3 swords, None: no blocker."""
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


def _verdict(tac, u, e):
    try:
        SP = sys.modules.get("twai_startplan") or __import__("twai_startplan")
        return SP.verdict(tac, u, e)[0]
    except Exception:  # noqa
        return "even"


def _alive(u):
    return u is not None and (u.get("men") or 0) > 0 and not u.get("routing") and u.get("kind") != "ship"


def _his(st):
    """All his living units, also those out of sight (their last position)."""
    return [u for u in VI.units(None, st) if u.get("side") == "E" and _alive(u)]


def _nearest(p, units, within=1e9):
    c = [e for e in units if _d(_pos(e), p) <= within]
    return min(c, key=lambda e: _d(_pos(e), p)) if c else None


def _range(tac, u):
    r = u.get("range")
    if not r:
        try:
            r = ((tac.db.get(u["type"]) or {}).get("missile") or {}).get("range")
        except Exception:  # noqa
            r = None
    return float(r or 120.0)


# ---------------------------------------------------------------- the river model

class RiverModel:
    """River line (polyline), half width, own bank sign and the crossings of one terrain source."""

    def __init__(self, line, hw, src_name):
        self.line, self.hw, self.src = line, hw, src_name
        self.sign = 1.0
        self.crossings = []
        p, q = line[0], line[-1]
        self.dir = _norm(q[0] - p[0], q[1] - p[1])

    def _raw(self, p):
        best = None
        for a, b in zip(self.line, self.line[1:]):
            dx, dz = b[0] - a[0], b[1] - a[1]
            l2 = dx * dx + dz * dz
            t = 0.0 if l2 <= 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / l2))
            q = (a[0] + t * dx, a[1] + t * dz)
            d = _d(p, q)
            if best is None or d < best[0]:
                cr = dx * (p[1] - a[1]) - dz * (p[0] - a[0])
                best = (d, 1.0 if cr >= 0 else -1.0, q, _norm(dx, dz))
        return best

    def side(self, p):
        """Signed distance from the river line: positive on our bank, negative on his."""
        d, sg, _q, _t = self._raw(p)
        return self.sign * sg * d

    def foot(self, p):
        """(point on the river line, unit normal towards our bank)."""
        _d0, _sg, q, t = self._raw(p)
        n = (-t[1], t[0])
        if self.side(_add(q, n, 5.0)) < self.side(q):
            n = (-n[0], -n[1])
        return q, n

    def along(self, p):
        return (p[0] - self.line[0][0]) * self.dir[0] + (p[1] - self.line[0][1]) * self.dir[1]

    def crossing(self, name):
        for c in self.crossings:
            if c["name"] == name:
                return c
        return None


def _box(bt, st):
    b = None
    try:
        b = bt.bounds()
    except Exception:  # noqa
        b = None
    if b:
        return b
    us = [_pos(u) for u in st["units"] if u.get("kind") != "ship"]
    if not us:
        return None
    return (min(p[0] for p in us) - 600, max(p[0] for p in us) + 600, min(p[1] for p in us) - 600,
            max(p[1] for p in us) + 600)


def _water_points(bt, box):
    x0, x1, z0, z1 = box
    step = max(RIV1_SAMPLE_M, (x1 - x0) / RIV1_SAMPLES_MAX, (z1 - z0) / RIV1_SAMPLES_MAX)
    wet, fords = [], []
    x = x0 + step / 2
    while x < x1:
        z = z0 + step / 2
        while z < z1:
            w = bt.water(x, z)
            if w in ("ford", "deep"):
                wet.append((x, z))
                if w == "ford":
                    fords.append((x, z))
            z += step
        x += step
    return wet, fords, step


def _fit_line(pts):
    """Binned principal axis fit: one mean point per RIV1_BIN_M along the main direction of the water."""
    c = _mean(pts)
    sxx = sum((p[0] - c[0]) ** 2 for p in pts)
    szz = sum((p[1] - c[1]) ** 2 for p in pts)
    sxz = sum((p[0] - c[0]) * (p[1] - c[1]) for p in pts)
    ang = 0.5 * math.atan2(2 * sxz, sxx - szz)
    d = (math.cos(ang), math.sin(ang))
    bins = {}
    for p in pts:
        k = int(math.floor(((p[0] - c[0]) * d[0] + (p[1] - c[1]) * d[1]) / RIV1_BIN_M))
        bins.setdefault(k, []).append(p)
    line = [_mean(bins[k]) for k in sorted(bins)]
    if len(line) < 2:
        line = [_add(c, d, -100.0), _add(c, d, 100.0)]
    return line


def _vision_line(bt):
    """Claude's longest river line in game coordinates, else None."""
    src = getattr(bt, "src", None)
    ter, frame = getattr(src, "ter", None), getattr(src, "frame", None)
    if not isinstance(ter, dict) or frame is None:
        return None
    best = None
    for ln in ter.get("lines") or []:
        if ln.get("kind") != "river":
            continue
        try:
            pts = [frame.to_game(c[0], c[1]) for c in ln.get("cells") or []]
        except Exception:  # noqa
            continue
        if len(pts) >= 2 and (best is None or len(pts) > len(best)):
            best = pts
    return best


def _walk(bt, q, n, check_deep):
    """Water edge distances (towards our bank, towards his) from q along n, or None (deep water on a ford walk,
    no bank within RIV1_WALK_MAX_M, map edge)."""
    out = []
    for sg in (1.0, -1.0):
        k, dry, edge, found = 0, 0, None, False
        while k * RIV1_WALK_M <= RIV1_WALK_MAX_M:
            w = bt.water(*_add(q, n, sg * k * RIV1_WALK_M))
            if w is None:
                return None
            if w in ("ford", "deep"):
                if w == "deep" and check_deep:
                    return None
                dry, edge = 0, None
            else:
                dry += 1
                edge = k * RIV1_WALK_M if edge is None else edge
                if dry >= 2:
                    found = True
                    break
            k += 1
        if not found:
            return None
        out.append(edge)
    return out


def build(tac, st, bt):
    """(RiverModel, "") or (None, why) from the TR1 terrain bt."""
    own = [u for u in tac.own(st)]
    his = _his(st)
    if not own or not his:
        return None, "no army positions yet"
    box = _box(bt, st)
    if box is None:
        return None, "no map bounds"
    wet, fords, step = _water_points(bt, box)
    listed = []
    try:
        listed = list(bt.crossings() or [])
    except Exception:  # noqa
        listed = []
    if len(wet) < 3 and not listed:
        return None, "no water on the map"
    line = _vision_line(bt) or _fit_line(wet or [c["pos"] for c in listed])
    m = RiverModel(line, 0.0, bt.name)
    dists = sorted(m._raw(p)[0] for p in wet)
    m.hw = max(step / 2.0, dists[int(0.9 * (len(dists) - 1))] if dists else step / 2.0)
    oc = _mean(_pos(u) for u in own)
    raw = m._raw(oc)
    m.sign = raw[1]
    hs = _median([m.side(_pos(e)) for e in his])
    os_ = _median([m.side(_pos(u)) for u in own])
    if not (os_ > m.hw and hs < -m.hw):
        return None, "the river does not lie between the armies"
    trust = bt.name == "vision"   # Claude listed these crossings itself
    cands = [(c["pos"], c.get("kind") or "ford", float(c.get("width") or step), trust) for c in listed
             if c.get("pos")]
    cands += [(p, "ford", step, False) for p in fords]
    pieces = []
    for p, kind, w, tr in cands:
        q, n = m.foot(p)
        e = _walk(bt, q, n, check_deep=(kind == "ford" and not tr))
        if e is None:
            if kind == "bridge" or tr:
                e = [m.hw, m.hw]
            else:
                continue
        if kind == "bridge":
            e = [max(e[0], m.hw), max(e[1], m.hw)]   # the bridge cell itself may read as dry ground
        pieces.append({"q": q, "n": n, "kind": kind, "w": w, "e": e, "t": m.along(q)})
    pieces.sort(key=lambda x: x["t"])
    groups = []
    for pc in pieces:
        for g in groups:
            if any(_d(pc["q"], o["q"]) <= RIV1_MERGE_M for o in g):
                g.append(pc)
                break
        else:
            groups.append([pc])
    for i, g in enumerate(sorted(groups, key=lambda g: min(x["t"] for x in g))):
        kind = "bridge" if any(x["kind"] == "bridge" for x in g) else "ford"
        q = _mean(x["q"] for x in g)
        q, n = m.foot(q)
        ts = [x["t"] for x in g]
        e_own, e_his = max(x["e"][0] for x in g), max(x["e"][1] for x in g)
        m.crossings.append({"name": "%s %d" % (kind, i + 1), "kind": kind, "pos": q, "n": n,
                            "width": (max(ts) - min(ts)) + max(x["w"] for x in g), "e_own": e_own, "e_his": e_his,
                            "near": _add(q, n, e_own + RIV1_BANK_M), "far": _add(q, n, -(e_his + RIV1_BANK_M)),
                            "t": m.along(q)})
    if not m.crossings:
        return None, "water between the armies but no crossing found"
    return m, ""


# ---------------------------------------------------------------- gate, model, mode

def candidate(tac):
    """(True, battle type) for a field battle with a known side whose campaign type is not a plain one."""
    b = getattr(tac, "battle", None) or {}
    bt = b.get("battle_type") or ""
    if b.get("kind") != "field" or b.get("sally") or not bt or bt in RIV1_PLAIN_TYPES:
        return False, bt
    if b.get("ai") not in ("defender", "attacker") or getattr(tac, "city", None) is not None:
        return False, bt
    try:
        if tac.siege_def() or tac.siege_att():
            return False, bt
    except Exception:  # noqa
        pass
    return True, bt


def model(tac, st, s=None):
    """The river model of this battle or None (logged once per reason, with the raw battle type)."""
    ok, btype = candidate(tac)
    if not ok:
        return None
    s = s or state(tac)
    bt = _TM().terrain(tac)
    if bt is None:
        _say(tac, s, "off", "RIV1: battle type %s: crossings unknown (TR1 terrain switched off), the field logic "
                            "leads" % btype)
        return None
    if not bt.features():
        _say(tac, s, "live", "RIV1: battle type %s: crossings unknown (terrain source %s: unit heights show no water, "
                             "no Claude map, game grid not matched before owner test T1), the field logic leads"
             % (btype, bt.name))
        return None
    key = (bt.name, id(bt.src))
    if s["key"] != key:
        m, why = build(tac, st, bt)
        if m is None and why == "no army positions yet":
            return None
        s["key"], s["model"] = key, m
        s.update(blocks=None, att=None, fight={}, help={}, belt={}, split=set())   # plans of an old model go
        if m is None:
            _say(tac, s, "none:%s:%s" % (bt.name, why), "RIV1: battle type %s: %s (terrain source %s), the field logic "
                                                         "leads" % (btype, why, bt.name))
        else:
            _say(tac, s, "model:%s:%s" % (bt.name, len(m.crossings)),
                 "RIV1: battle type %s: river battle, %d crossings (%s) from the %s terrain, river %.0f m wide"
                 % (btype, len(m.crossings), ", ".join("%s at (%d, %d)" % (c["name"], round(c["pos"][0]),
                                                                           round(c["pos"][1])) for c in m.crossings),
                    bt.name, 2 * m.hw))
    return s["model"]


def army_mode(tac, st, s=None):
    """"quality" or "mass", decided once (the VIL1 rule: cost per man ratio at or over twai_sitprofile.QUAL_HIGH or
    fewer men: quality)."""
    s = s or state(tac)
    if s["mode"] is None:
        own = tac.own(st)
        his = _his(st)
        mo, mh = sum(u.get("men", 0) for u in own), sum(u.get("men", 0) for u in his)
        po, ph = sum(_power(tac, u) for u in own), sum(_power(tac, u) for u in his)
        cpm = ((po / mo) / (ph / mh)) if mo and mh and ph else 1.0
        try:
            qh = float(__import__("twai_sitprofile").QUAL_HIGH)
        except Exception:  # noqa
            qh = 1.25
        s["mode"] = "quality" if (cpm >= qh or mo < mh) else "mass"
        s["cpm"], s["men"] = cpm, (mo, mh)
    return s["mode"]


def _threat(tac, c, his):
    return sum(_power(tac, e) / max(30.0, _d(_pos(e), c["far"])) for e in his)


def _ranked(tac, m, his):
    return sorted(m.crossings, key=lambda c: -_threat(tac, c, his))


def _back_point(tac, m, p, n, k):
    """p + n * k, moved further back on our bank (20 m steps) while not passable."""
    bt = _TM().terrain(tac)
    q = _add(p, n, k)
    for _ in range(6):
        try:
            if bt is None or (bt.passable(*q) and m.side(q) > m.hw):
                return q
        except Exception:  # noqa
            return q
        q = _add(q, n, 20.0)
    return q


# ---------------------------------------------------------------- claims

def _may(tac, uid, now):
    try:
        return bool(_acl().may_take(tac, uid, SRC, now, log=True))
    except Exception:  # noqa
        return True


def _group(tac, s, out, used, uid, name, now, **g):
    g = dict(g, name="RIV1 " + name, units=[uid])
    out.append(g)
    used.add(uid)
    try:
        _acl().write(tac, uid, SRC, name, now)
    except Exception:  # noqa
        pass
    s["mine_now"].add(uid)


def _multi(tac, s, out, used, uids, name, now, **g):
    if not uids:
        return
    out.append(dict(g, name="RIV1 " + name, units=list(uids)))
    for uid in uids:
        used.add(uid)
        try:
            _acl().write(tac, uid, SRC, name, now)
        except Exception:  # noqa
            pass
        s["mine_now"].add(uid)


def _release_old(tac, s):
    for uid in s["mine"] - s["mine_now"]:
        try:
            c = _acl().claim_of(tac, uid)
            if c and c.get("src") == SRC:
                _acl().release(tac, uid)
        except Exception:  # noqa
            pass
    s["mine"] = s["mine_now"]


def _finish(tac, s, text):
    s["done"] = True
    _say(tac, s, "done", "RIV1: " + text)


def _shoot_or_stand(tac, s, out, used, u, post, face, foes, name, now):
    e = _nearest(post, foes, within=_range(tac, u) * 0.95)
    if e is not None and _d(_pos(u), post) < 25.0:
        _group(tac, s, out, used, u["id"], name + " shoots " + e["id"], now, task="attack", target=e["id"],
               keep_range_m=_range(tac, u) * 0.8, on_target_lost="halt")
    else:
        _group(tac, s, out, used, u["id"], name, now, task="move", to=list(post), face=list(face), shape="line",
               run=_d(_pos(u), post) > 60.0)


# ---------------------------------------------------------------- defence (river.1, river.2, river.5, river.6)

def assign_blocks(tac, st, m, units, his, mode):
    """{crossing name: [uid, ...]}: river.5 (quality) or the single strong blocker of river.6 (mass)."""
    cand = [u for u in units if _kind(tac, u) == "foot" and holder_rank(tac, u) is not None]
    cand.sort(key=lambda u: (holder_rank(tac, u), -_armour(tac, u), -_power(tac, u)))
    order = _ranked(tac, m, his)
    out = {}
    if mode == "mass":
        foot = [e for e in his if not _is_cav(tac, e) and _role(tac, e) not in MISSILE_FOOT]
        top = max(foot, key=lambda e: _power(tac, e)) if foot else None
        for u in cand:
            if holder_rank(tac, u) <= 1 and (top is None or _verdict(tac, u, top) in ("wins", "even")):
                out[order[0]["name"]] = [u["id"]]
                break
        return out
    foot_n = sum(1 for u in units if _kind(tac, u) == "foot")
    cap = max(len(order), foot_n // 2)
    for c in order:
        if cand and sum(len(v) for v in out.values()) < cap:
            out[c["name"]] = [cand.pop(0)["id"]]
    for i, c in enumerate(order):
        if c["name"] not in out or not (c["width"] > RIV1_ONE_UNIT_M or i == 0):
            continue
        if cand and holder_rank(tac, cand[0]) <= 1 and sum(len(v) for v in out.values()) < cap:
            out[c["name"]].append(cand.pop(0)["id"])
    return out


def _block_spot(c, i, n):
    if n < 2:
        return c["near"]
    if c["kind"] == "bridge" or c["width"] <= RIV1_ONE_UNIT_M:
        return _add(c["near"], c["n"], 35.0 * i)          # one behind the other
    lat = (c["n"][1], -c["n"][0])
    k = min(c["width"] / 4.0, 25.0)
    return _add(c["near"], lat, k if i == 0 else -k)      # side by side in front of the ford


def _defend(tac, st, s, m, foes, used, now):
    his = _his(st)
    by = st.get("by_id") or {u["id"]: u for u in st["units"]}
    live = [e for e in foes if not e.get("routing")]
    mode = army_mode(tac, st, s)
    order = _ranked(tac, m, his)
    main = order[0]
    own = [u for u in tac.own(st) if _kind(tac, u) != "artillery"]
    if s["blocks"] is None:
        s["blocks"] = assign_blocks(tac, st, m, own, his, mode)
        _say(tac, s, "dmode", "RIV1: defence by %s (cost per man %.2f, men %d to %d): %s" % (
            mode, s.get("cpm", 1.0), s.get("men", (0, 0))[0], s.get("men", (0, 0))[1],
            "block every crossing with 1 to 2 pikes or hoplites, help now and then (river.1, river.5)"
            if mode == "quality" else "let him cross and destroy him as he comes over, the army waits %d m back "
                                      "(river.2, river.6)" % RIV1_BACK_M))
        _say(tac, s, "blocks", "RIV1: blocks: %s" % ("; ".join("%s %s" % (k, " ".join(v))
                                                                for k, v in s["blocks"].items()) or "none"))
    # a block whose units all fell gets the best free candidate (quality only)
    taken = {x for v in s["blocks"].values() for x in v}
    if mode == "quality":
        for c in order:
            ids = s["blocks"].get(c["name"])
            if ids is not None and not any(_alive(by.get(x)) for x in ids):
                cand = [u for u in own if u["id"] not in taken and _kind(tac, u) == "foot"
                        and holder_rank(tac, u) is not None and u["id"] not in used]
                if cand:
                    nu = min(cand, key=lambda u: (holder_rank(tac, u), -_armour(tac, u), -_power(tac, u)))
                    s["blocks"][c["name"]] = [nu["id"]]
                    taken.add(nu["id"])
                    tac.log("RIV1: the block at %s fell, %s takes it" % (c["name"], nu["id"]))
    out = []
    spots = [_block_spot(c, i, len(ids)) for c in order
             for ids in [[x for x in s["blocks"].get(c["name"], []) if _alive(by.get(x))]] for i in range(len(ids))]
    over = [e for e in his if m.side(_pos(e)) > m.hw + RIV1_OVER_M
            and not any(_d(_pos(e), sp) < RIV1_BLOCK_FIGHT_M for sp in spots)]
    if len(over) >= max(2, RIV1_FIELD_SHARE * len(his)):
        _finish(tac, s, "the player is over in force (%d of %d units): one field battle (river.6), the field logic "
                        "leads" % (len(over), len(his)))
        return []
    for c in order:
        ids = [x for x in s["blocks"].get(c["name"], []) if _alive(by.get(x))]
        for i, uid in enumerate(ids):
            spot = _block_spot(c, i, len(ids))
            if uid in used or not _may(tac, uid, now):
                continue
            e = _nearest(spot, live, within=RIV1_BLOCK_FIGHT_M)
            if e is not None:
                _group(tac, s, out, used, uid, "block %s %s fights %s" % (c["name"], uid, e["id"]), now,
                       task="attack", target=e["id"], on_target_lost="halt")
            else:
                _group(tac, s, out, used, uid, "block %s %s" % (c["name"], uid), now, task="move", to=list(spot),
                       face=list(c["far"]), shape="line", run=_d(_pos(by[uid]), spot) > 60.0)
    n_main = main["n"]
    if mode == "quality":
        centre = _back_point(tac, m, _mean(spots) if spots else main["near"], n_main, RIV1_SUPPORT_M)
    else:
        centre = _back_point(tac, m, _mean(c["near"] for c in m.crossings), n_main, RIV1_BACK_M)
    a = getattr(tac, "anchor", None)
    if not s["anchor_moved"] and a is not None and m.side(a) < m.hw + RIV1_OVER_M:
        s["anchor_moved"] = True
        tac.anchor, tac.face = (centre[0], centre[1]), (main["pos"][0], main["pos"][1])
        tac.log("RIV1: anchor (%d, %d) in or beyond the river moved back to (%d, %d)" % (
            round(a[0]), round(a[1]), round(centre[0]), round(centre[1])))
    free = [u for u in own if u["id"] not in used and u["id"] not in taken and _may(tac, u["id"], now)]
    pool = [u for u in free if _kind(tac, u) in ("foot", "rider")]
    # help now and then (river.5)
    for c in order:
        ids = [x for x in s["blocks"].get(c["name"], []) if _alive(by.get(x))]
        h = s["help"].get(c["name"]) or {}
        hu = by.get(h.get("uid")) if h.get("uid") else None
        he = by.get(h.get("eid")) if h.get("eid") else None
        if h.get("uid"):
            if now < h["until"] and _alive(hu) and _alive(he) and _d(_pos(he), c["near"]) < RIV1_BLOCK_FIGHT_M + 30 \
                    and hu in pool:
                pool.remove(hu)
                _group(tac, s, out, used, hu["id"], "help %s %s vs %s" % (c["name"], hu["id"], he["id"]), now,
                       task="attack", target=he["id"], on_target_lost="halt")
                continue
            s["help"][c["name"]] = {"rest": now + RIV1_HELP_REST_S}
            tac.log("RIV1: %s back from the block at %s, next help after %d s" % (h["uid"], c["name"],
                                                                                  RIV1_HELP_REST_S))
            continue
        if not ids or now < h.get("rest", -1e9):
            continue
        fight = [e for e in live if any(_d(_pos(e), _pos(by[x])) < RIV1_CONTACT_M for x in ids)]
        helpers = [u for u in pool if _kind(tac, u) == "foot"] or pool
        if fight and helpers:
            e = max(fight, key=lambda x: _power(tac, x))
            hu = min(helpers, key=lambda u: _d(_pos(u), _pos(e)))
            pool.remove(hu)
            s["help"][c["name"]] = {"uid": hu["id"], "eid": e["id"], "until": now + RIV1_HELP_S}
            tac.log("RIV1: %s helps the block at %s against %s for %d s (river.5)" % (hu["id"], c["name"], e["id"],
                                                                                      RIV1_HELP_S))
            _group(tac, s, out, used, hu["id"], "help %s %s vs %s" % (c["name"], hu["id"], e["id"]), now,
                   task="attack", target=e["id"], on_target_lost="halt")
    # conveyor belt (river.6): his units that came over and stand away from a block
    targets = [e for e in live if m.side(_pos(e)) > m.hw + RIV1_OVER_M
               and not any(_d(_pos(e), sp) < RIV1_BLOCK_FIGHT_M for sp in spots)]
    tid = {e["id"] for e in targets}
    belt = {u: e for u, e in s["belt"].items() if e in tid and any(p["id"] == u for p in pool)}
    for e in sorted(targets, key=lambda x: _d(_pos(x), centre)):
        need = RIV1_GANG - sum(1 for v in belt.values() if v == e["id"])
        left = sorted([u for u in pool if u["id"] not in belt], key=lambda u: _d(_pos(u), _pos(e)))
        for u in left[:max(0, need)]:
            belt[u["id"]] = e["id"]
            _say(tac, s, "belt:%s:%s" % (u["id"], e["id"]), "RIV1: %s hits %s that came over (river.6)" % (
                u["id"], e["id"]))
    s["belt"] = belt
    for uid, eid in sorted(belt.items()):
        u = by[uid]
        g = dict(task="attack", target=eid, on_target_lost="halt")
        if _kind(tac, u) == "rider":
            g["attack_from"] = "rear"
        _group(tac, s, out, used, uid, "belt %s hits %s" % (uid, eid), now, **g)
    pool = [u for u in pool if u["id"] not in belt]
    # missiles behind the blocks (quality) or before the waiting army (mass)
    miss = [u for u in free if _kind(tac, u) == "missile"]
    posts = [x for c in order for x in ([_block_spot(c, 0, 1)] if s["blocks"].get(c["name"]) else [])]
    lat = (n_main[1], -n_main[0])
    for i, u in enumerate(sorted(miss, key=lambda x: x["id"])):
        if posts and mode == "quality":
            c = [c for c in order if s["blocks"].get(c["name"])][i % len(posts)]
            post = _add(_add(c["near"], c["n"], RIV1_MISSILE_BACK_M), lat, 40.0 * ((i // len(posts)) - 0.5))
            face = c["far"]
        else:
            post = _add(_add(centre, n_main, -RIV1_MISSILE_BACK_M), lat, 45.0 * (i - (len(miss) - 1) / 2.0))
            face = main["pos"]
        _shoot_or_stand(tac, s, out, used, u, post, face, live, "missiles %s" % u["id"], now)
    # the rest: support or waiting army, riders behind it, the general further back
    face = list(main["pos"])
    _multi(tac, s, out, used, [u["id"] for u in pool if _kind(tac, u) == "foot"],
           "support" if mode == "quality" else "wait", now, task="move", to=list(centre), face=face, shape="line")
    _multi(tac, s, out, used, [u["id"] for u in pool if _kind(tac, u) == "rider"], "riders", now, task="move",
           to=list(_add(centre, n_main, 60.0)), face=face, shape="line")
    for u in free:
        if _kind(tac, u) == "general" and u["id"] not in used:
            _group(tac, s, out, used, u["id"], "general %s" % u["id"], now, task="move",
                   to=list(_add(centre, n_main, 110.0)), face=face, shape="line")
    return out


# ---------------------------------------------------------------- attack (river.3, river.7 to river.10)

def _holders(tac, c, foes):
    return [e for e in foes if not e.get("routing") and _role(tac, e) not in MISSILE_FOOT
            and (_d(_pos(e), c["far"]) <= RIV1_HELD_M or _d(_pos(e), c["pos"]) <= c["width"] / 2.0 + 25.0)]


def _slots(tac, m, c, n, depth0):
    """n landing slots beyond the far exit of c, rows along the river, never deeper than RIV1_AHEAD_M (river.8)."""
    bt = _TM().terrain(tac)
    lat = (c["n"][1], -c["n"][0])
    rows = 1 + int(max(0.0, RIV1_AHEAD_M - depth0) // RIV1_ROW_M)
    per = max(RIV1_ROW_N, -(-n // rows))
    out = []
    for r in range(rows):
        depth = min(depth0 + r * RIV1_ROW_M, RIV1_AHEAD_M)
        got = 0
        for k in range(3 * per):
            if got >= per or len(out) >= n:
                break
            j = ((k + 1) // 2) * (1 if k % 2 else -1)
            p = _add(_add(c["far"], c["n"], -depth), lat, j * RIV1_SLOT_M)
            try:
                ok = (bt is None or bt.passable(*p)) and m.side(p) < -(c["e_his"] + RIV1_OVER_M)
            except Exception:  # noqa
                ok = True
            if ok:
                out.append(p)
                got += 1
    while len(out) < n:
        out.append(_add(c["far"], c["n"], -depth0))
    return out


def _order_key(tac, u):
    return ({"foot": 0, "missile": 1, "rider": 2, "general": 3}.get(_kind(tac, u), 4), -_power(tac, u))


def _assign_attack(tac, st, s, m, own, his, foes):
    oc = _mean(_pos(u) for u in own)
    ds = {c["name"]: _d(oc, c["near"]) for c in m.crossings}
    dmin = min(ds.values())
    usable = [c for c in m.crossings if ds[c["name"]] <= RIV1_REACH * dmin + 100.0]
    mode = army_mode(tac, st, s)
    if mode == "mass" and len(usable) >= 2:
        use = sorted(sorted(usable, key=lambda c: ds[c["name"]])[:RIV1_MAX_CROSS], key=lambda c: c["t"])
        amode = "broad"
    else:
        free = [c for c in usable if not _holders(tac, c, foes)] or usable
        use = [min(free, key=lambda c: ds[c["name"]])]
        amode = "head"
    units = sorted(own, key=lambda u: m.along(_pos(u)))
    cross = {}
    k = len(use)
    for i, u in enumerate(units):
        cross[u["id"]] = use[min(k - 1, i * k // max(1, len(units)))]["name"]
    gen = [u for u in own if _kind(tac, u) == "general"]
    main = min(use, key=lambda c: ds[c["name"]])
    for g in gen:
        cross[g["id"]] = main["name"]
    kinds = {u["id"]: _kind(tac, u) for u in own}
    riders = sum(1 for v in kinds.values() if v in ("rider", "general"))
    a = {"mode": amode, "cross": cross, "kind": kinds, "use": [c["name"] for c in use], "slot": {},
         "cav_army": riders >= RIV1_CAV_ALL * max(1, len(own)), "first": []}
    for c in use:
        _reslot(tac, m, a, c, {u["id"]: u for u in own})
    if amode == "head" and not a["cav_army"]:
        foot = sorted([u for u in own if kinds[u["id"]] == "foot"], key=lambda u: -_power(tac, u))
        a["first"] = [u["id"] for u in foot[:RIV1_FIRST_N]]
    _say(tac, s, "amode", "RIV1: attack by %s (cost per man %.2f, men %d to %d): %s" % (
        mode, s.get("cpm", 1.0), s.get("men", (0, 0))[0], s.get("men", (0, 0))[1],
        "cross at %s at once for a broad front (river.7, river.9)" % ", ".join(a["use"]) if amode == "broad" else
        "cross at %s, %s first, hold a bridgehead until the rest is over (river.9)" % (
            a["use"][0], " ".join(a["first"]) or "all at once")))
    return a


def _reslot(tac, m, a, c, by):
    ids = sorted([x for x, cn in a["cross"].items() if cn == c["name"] and x in by],
                 key=lambda x: _order_key(tac, by[x]))
    sl = _slots(tac, m, c, len(ids), RIV1_HEAD_M if a["mode"] == "head" else RIV1_LAND_M)
    for x, p in zip(ids, sl):
        a["slot"][x] = p


def _losing(f, me, him):
    if not _alive(me):
        return True
    if him is None:
        return False
    sf = (me.get("men") or 0) / float(max(1, f["m0"][0]))
    se = (him.get("men") or 0) / float(max(1, f["m0"][1]))
    return sf < se - RIV1_LOSING_GAP


def _route(m, c, u):
    """The waypoints still ahead of u: the near exit unless it is at the crossing already, the far exit unless out."""
    sd = m.side(_pos(u))
    wp = []
    at = _d(_pos(u), c["pos"]) < c["width"] / 2.0 + c["e_own"] + 40.0
    if not (sd < c["e_own"] and at):
        wp.append(list(c["near"]))
    if sd > -c["e_his"]:
        wp.append(list(c["far"]))
    return wp


def _attack(tac, st, s, m, foes, used, now):
    his = _his(st)
    by = st.get("by_id") or {u["id"]: u for u in st["units"]}
    own = [u for u in tac.own(st) if _kind(tac, u) != "artillery"]
    over_his = [e for e in his if m.side(_pos(e)) > m.hw + RIV1_OVER_M]
    if len(over_his) >= max(2, RIV1_FIELD_SHARE * len(his)):
        _finish(tac, s, "the player is over on our bank in force (%d of %d units), the field logic leads" % (
            len(over_his), len(his)))
        return []
    if s["att"] is None:
        s["att"] = _assign_attack(tac, st, s, m, own, his, foes)
    a = s["att"]
    live = [e for e in foes if not e.get("routing")]
    plan = [by[x] for x in a["cross"] if _alive(by.get(x))]
    if not plan:
        _finish(tac, s, "no crossing unit left, the field logic leads")
        return []

    def is_over(u):
        c = m.crossing(a["cross"][u["id"]])
        return m.side(_pos(u)) < -(c["e_his"] + RIV1_OVER_M)

    over = {u["id"] for u in plan if is_over(u)}
    hc = _mean(_pos(e) for e in his) or (0.0, 0.0)
    if len(over) >= RIV1_DONE_SHARE * len(plan):
        a0 = getattr(tac, "anchor", None)
        anc = _mean(a["slot"][x] for x in over if x in a["slot"]) or _mean(_pos(by[x]) for x in over)
        if anc is not None and (a0 is None or m.side(a0) > -m.hw):
            tac.anchor, tac.face = (anc[0], anc[1]), (hc[0], hc[1])
        a1 = getattr(tac, "anchor", None) or anc or (0.0, 0.0)
        _finish(tac, s, "crossing done (%d of %d units over), the field logic leads (river.7); anchor (%d, %d) on the "
                        "far bank" % (len(over), len(plan), round(a1[0]), round(a1[1])))
        return []
    foot = [u for u in plan if a["kind"][u["id"]] in ("foot", "missile")]
    fshare = (sum(1 for u in foot if u["id"] in over) / float(len(foot))) if foot else 1.0
    first_over = all(x in over or not _alive(by.get(x)) for x in a["first"])
    out = []
    for cname in list(a["use"]):
        c = m.crossing(cname)
        ids = [u["id"] for u in plan if a["cross"][u["id"]] == cname]
        notover = [x for x in ids if x not in over]
        holders = _holders(tac, c, live)
        fighters = []
        f = s["fight"].get(cname)
        if holders and notover:
            hid = {e["id"] for e in holders}
            if f is not None and not any(_alive(by.get(x)) for x in (f["first"], f["second"]) if x):
                f = None                                   # both fell: the next strongest goes (river.10)
            if f is None or f["eid"] not in hid:
                e = max(holders, key=lambda x: _power(tac, x))
                cand = [by[x] for x in notover if a["kind"][x] == "foot" and x not in used and _may(tac, x, now)]
                f = None
                if cand:
                    first = min(cand, key=lambda u: (VRANK.get(_verdict(tac, u, e), 1), -_power(tac, u)))
                    f = s["fight"][cname] = {"eid": e["id"], "first": first["id"], "second": None,
                                             "m0": (first.get("men") or 1, e.get("men") or 1)}
                    tac.log("RIV1: %s held by %s: %s goes first (river.10)" % (cname, e["id"], first["id"]))
                    if a["mode"] == "broad" and cname not in s["split"]:
                        s["split"].add(cname)
                        _split(tac, m, a, c, [x for x in notover if x != first["id"] and a["kind"][x] != "general"],
                               live, by)
                        ids = [u["id"] for u in plan if a["cross"][u["id"]] == cname]
                        notover = [x for x in ids if x not in over]
            if f is not None:
                e, me = by.get(f["eid"]), by.get(f["first"])
                if f["second"] is None and _losing(f, me, e):
                    cand = [by[x] for x in notover if a["kind"][x] == "foot" and x != f["first"] and x not in used
                            and _alive(by.get(x)) and _may(tac, x, now)]
                    if cand:
                        sec = max(cand, key=lambda u: _power(tac, u))
                        f["second"] = sec["id"]
                        tac.log("RIV1: %s is losing at %s, %s joins from the same side (river.10)" % (
                            f["first"], cname, sec["id"]))
                fighters = [x for x in (f["first"], f["second"]) if x and _alive(by.get(x))]
                for x in fighters:
                    if x in used or not _may(tac, x, now):
                        continue
                    _group(tac, s, out, used, x, "first %s at %s vs %s" % (x, cname, f["eid"]), now, task="attack",
                           target=f["eid"], on_target_lost="halt", run=True)
        else:
            s["fight"].pop(cname, None)
        held = bool(holders and notover and fighters)
        stage = _add(c["near"], c["n"], RIV1_STAGE_M)
        wait = []
        for x in ids:
            if x in fighters or x in used or not _may(tac, x, now):
                continue
            u, k = by[x], a["kind"][x]
            slot = a["slot"].get(x) or _add(c["far"], c["n"], -RIV1_LAND_M)
            if x in over:
                e = _nearest(_pos(u), live, within=RIV1_CONTACT_M)
                if e is not None:
                    _group(tac, s, out, used, x, "bridgehead %s fights %s" % (x, e["id"]), now, task="attack",
                           target=e["id"], on_target_lost="halt")
                else:
                    _group(tac, s, out, used, x, "bridgehead %s" % x, now, task="move", to=list(slot), face=list(hc),
                           shape="line")
                continue
            hold = held
            if not a["cav_army"]:
                hold = hold or (k == "general" and fshare < RIV1_GEN_SHARE) or (k == "rider" and
                                                                                fshare < RIV1_RIDER_SHARE)
                hold = hold or (a["mode"] == "head" and a["first"] and x not in a["first"] and not first_over
                                and now - (s["t0"] or now) < RIV1_WAIT_S)
            if hold:
                if held and k == "missile":
                    _shoot_or_stand(tac, s, out, used, u, _add(stage, c["n"], -20.0), c["far"], live,
                                    "missiles %s at %s" % (x, cname), now)
                else:
                    wait.append(x)
                continue
            _group(tac, s, out, used, x, "cross %s %s" % (x, cname), now, task="move", to=list(slot),
                   waypoints=_route(m, c, u), face=list(hc), shape="line", run=True)
        _multi(tac, s, out, used, wait, "wait %s" % cname, now, task="move", to=list(stage), face=list(c["far"]),
               shape="line")
    return out


def _split(tac, m, a, c, others, live, by):
    """river.10 with mass: half of the waiting units of a held crossing go to another crossing (unheld first)."""
    alt = [m.crossing(n) for n in a["use"] if n != c["name"]] or [x for x in m.crossings if x["name"] != c["name"]]
    if not alt or not others:
        return
    free = [x for x in alt if not _holders(tac, x, live)] or alt
    to = min(free, key=lambda x: _d(x["pos"], c["pos"]))
    move = sorted(others)[1::2] or others[:1]
    for x in move:
        a["cross"][x] = to["name"]
    if to["name"] not in a["use"]:
        a["use"].append(to["name"])
    _reslot(tac, m, a, to, by)
    tac.log("RIV1: %s held, %d units go to %s and come from another side (river.10)" % (
        c["name"], len(move), to["name"]))


# ---------------------------------------------------------------- hook

def groups(tac, st, foes, used):
    """Tactician.step hook (after VIL1, before the line lists): RIV1 groups; their units join used."""
    if not RIV1_ON:
        return []
    ok, _bt = candidate(tac)
    if not ok:
        return []
    s = state(tac)
    s["mine_now"] = set()
    out = []
    used0 = set(used)
    try:
        m = model(tac, st, s)
        if m is not None and not s["done"] and st.get("phase") != "deploy" and _his(st):   # also out of sight
            now = st.get("tick") or 0
            s["t0"] = now if s["t0"] is None else s["t0"]
            if (tac.battle or {}).get("ai") == "defender":
                out = _defend(tac, st, s, m, foes, used, now)
            else:
                out = _attack(tac, st, s, m, foes, used, now)
    except Exception as ex:  # noqa
        out = []
        used.intersection_update(used0)
        tac.log("RIV1 error: %s: %s (the engine leads this tick)" % (type(ex).__name__, ex))
    _release_old(tac, s)
    return out


# ---------------------------------------------------------------- level easy (twai_localplan.step hook)

def local_plan(tac, st):
    """Start plan in Claude's answer format for a river battle with known crossings at level easy, else None. The
    groups come from groups() each tick; the plan sets posture, anchor and face."""
    if not RIV1_ON:
        return None
    ok, _bt = candidate(tac)
    if not ok:
        return None
    try:
        s = state(tac)
        m = model(tac, st, s)
        own, his = tac.own(st), _his(st)
        if m is None or not own or not his:
            return None
        mode = army_mode(tac, st, s)
        order = _ranked(tac, m, his)
        main = order[0]
        hc = _mean(_pos(e) for e in his)
        if tac.battle.get("ai") == "defender":
            if mode == "quality":
                centre = _back_point(tac, m, main["near"], main["n"], RIV1_SUPPORT_M)
                intent = ("Local plan (river, RIV1): defence by quality: block every ford and bridge with 1 to 2 pikes "
                          "or hoplites, heavy ones first, help them now and then from the support behind (river.1, "
                          "river.5); units that come over are hit at once (river.6).")
            else:
                centre = _back_point(tac, m, _mean(c["near"] for c in m.crossings), main["n"], RIV1_BACK_M)
                intent = ("Local plan (river, RIV1): defence by mass: let him cross and destroy him unit by unit as he "
                          "comes over, the army waits %d m back in the open (river.2, river.6)." % RIV1_BACK_M)
            return {"intent": intent, "keep_plan": False, "posture": "defend", "anchor": [centre[0], centre[1]],
                    "face": [main["pos"][0], main["pos"][1]], "min_reserve": 0}
        oc = _mean(_pos(u) for u in own)
        near = sorted(m.crossings, key=lambda c: _d(oc, c["near"]))
        broad = mode == "mass" and len(near) >= 2
        c = near[0]
        ap = _add(c["far"], c["n"], -(RIV1_LAND_M if broad else RIV1_HEAD_M))
        intent = ("Local plan (river, RIV1): attack by mass: cross at %d crossings at once for a broad front, then the "
                  "field battle (river.7, river.9); no unit far ahead, the general follows the foot (river.8)."
                  % min(len(near), RIV1_MAX_CROSS) if broad else
                  "Local plan (river, RIV1): attack by quality: cross at %s, the strongest first, hold a bridgehead "
                  "until the rest is over (river.9); against a held crossing the strongest unit first (river.10)."
                  % c["name"])
        return {"intent": intent, "keep_plan": False, "posture": "attack", "anchor": [ap[0], ap[1]],
                "face": [hc[0], hc[1]], "min_reserve": 0}
    except Exception as ex:  # noqa
        tac.log("RIV1 error: %s: %s (no local river plan)" % (type(ex).__name__, ex))
        return None
