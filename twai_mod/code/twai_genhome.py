"""twai_genhome.py: GE4 fix 14.12. (owner decision 14.12., game test 20261214_185420, village attack). Switch GE4_MULTI_ON.
All AI armies stay ONE army on the commander board. Every own general gets a HOME: one line, one detachment or one gap
group, and runs the normal general behaviour (position behind his group, cover, guards, withdraw) for it. Before, every
general shared one spot (field: behind the centre of line 1; village attack: one VIL1 rear point behind the main gap)
and stood far from his own troops.
assign(tac, st) -> {general id: home}; home = {"kind": "line"|"gap", "key", "ids", "pt", "back"}.
Field (twai_genescape.field, not hopeless, 2+ generals): candidates line 1 (centre), line 2, reserve; with only line 1:
its centre third, then the stronger wing, then the other wing. Village attack (VIL1 published its gap groups this tick,
1+ generals): the main gap first, then by foot count. The strongest general (tac.power) takes the first candidate.
point(tac, st, g): field = centroid(home units) - fwd * GENERAL_BACK; gap = centroid(home units still outside the ring)
+ out * VIL1_REAR_M. A free point (no MX3 shift). Readers: Tactician.general_groups (spot), twai_genpos._slot, GN2
twai_genradius.home, CS1 cover, GE3 guards. A home stays HOLD_S seconds (its last point, when its group is gone) and
while a member lives and 25 % of its power at assignment is left; the set of generals changing reassigns all. Never raises: on an error: {} (today's code runs).
Fewer than 2 generals in the field: {} (nothing changes); a village defence: {} (VIL1 _defend as before). No import of twai_tactics or twai_village at load."""
import math
import sys

GE4_MULTI_ON = True        # owner 14.12.: generals distributed over lines, detachments and gap groups
GE4H_HOLD_S = 20           # a home stays at least this long (no flip)
GE4H_KEEP_SHARE = 0.25     # a home stays while this share of its power at assignment is left
GE4H_STALE_S = 10          # VIL1 skipped its attack step (open, no foot): the last gap groups count this long
GE4H_WING_SPLIT = 3        # one line only: its lateral sectors (centre, wing, wing)


from twai_unitq import dist_pt as _d
from twai_unitq import module_of_tac as _T


def _mem(tac, now):
    m = tac.__dict__.get("ge4h")
    if not isinstance(m, dict) or (m.get("tick") is not None and now < m["tick"]):   # a new battle: fresh memory
        m = tac.__dict__["ge4h"] = {"tick": None, "pub": None, "homes": {}, "gens": (), "cache": None, "said": {},
                                    "err": False}
    m["tick"] = now
    return m


def _err(tac, m, ex):
    if not m.get("err"):
        m["err"] = True
        tac.log("GE4 fix: error (%s: %s), old rule" % (type(ex).__name__, ex))


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def generals(tac, st):
    """Alive own generals, the strongest first (tac.power, then id)."""
    gs = [u for u in tac.own(st) if tac.is_general(u)]
    return sorted(gs, key=lambda u: (-tac.power(u), u["id"]))


def _alive(tac, st, ids):
    by = st["by_id"]
    return [by[i] for i in ids if i in by and tac.alive(by[i]) and not tac.is_general(by[i])]


def _cen(us):
    return (sum(u["x"] for u in us) / len(us), sum(u["z"] for u in us) / len(us))


def publish_gaps(tac, s, gs, want, now):
    """VIL1 (twai_village._attack) tells the gap groups of this tick: the main gap first, then by foot count."""
    m = None
    try:
        if not GE4_MULTI_ON:
            return
        rows = [{"name": g["name"], "pt": tuple(g["pt"]), "out": tuple(g["out"]),
                 "ids": [u["id"] for u in (want.get(g["name"]) or ())]} for g in gs]
        rows = ([rows[0]] + sorted([r for r in rows[1:] if r["ids"]], key=lambda r: (-len(r["ids"]), r["name"]))
                if rows else [])
        m = _mem(tac, now)
        m["pub"] = {"tick": now, "rows": [r for r in rows if r["ids"]]}
        m["cache"] = None
    except Exception as ex:  # noqa
        _err(tac, m if isinstance(m, dict) else tac.__dict__.setdefault("ge4h", {"err": False}), ex)


def published(tac):
    """The gap groups VIL1 published last (publish_gaps): {"tick", "rows"} or None (VIL4d fix 15.12.: twai_vilfill.leads)."""
    m = tac.__dict__.get("ge4h")
    return m.get("pub") if isinstance(m, dict) else None


def _field_cands(tac, st):
    """[(key, ids)] of the field: line 1, line 2, reserve; with only line 1 its lateral sectors (centre first)."""
    roles = {k: [u for u in tac.with_role(st, k) if not tac.is_general(u)] for k in ("line1", "line2", "reserve")}
    full = [(k, [u["id"] for u in us]) for k, us in roles.items() if us]
    if len(full) >= 2:
        return full
    l1 = roles["line1"]
    if len(l1) < GE4H_WING_SPLIT:
        return []
    lat = tac.axes()[1]
    srt = sorted(l1, key=lambda u: u["x"] * lat[0] + u["z"] * lat[1])
    n = len(srt)
    a, b = n // 3, n - n // 3
    left, centre, right = srt[:a], srt[a:b], srt[b:]
    wings = sorted([("line1l", left), ("line1r", right)], key=lambda kv: -sum(tac.power(u) for u in kv[1]))
    return [(k, [u["id"] for u in us]) for k, us in [("line1c", centre)] + wings if us]


def _gap_cands(tac, st, pub):
    return [(r["name"], list(r["ids"])) for r in pub["rows"]]


def _power(tac, st, ids):
    return sum(tac.power(u) for u in _alive(tac, st, ids))


def _attacker(tac):
    """True in a village attack (VIL1 attacker side)."""
    return bool(_mod("twai_village").village(tac) and (getattr(tac, "battle", None) or {}).get("ai") == "attacker")


def _compute(tac, st, now, m):
    gens = generals(tac, st)
    pub = m.get("pub")
    village = bool(pub and pub.get("rows") and (pub.get("tick") == now or (
        0 <= now - pub["tick"] <= GE4H_STALE_S and _attacker(tac))))   # a skipped VIL1 tick must not flip line and gap
    if village:
        mode, cands = "gap", _gap_cands(tac, st, pub)
        if not gens or not cands:
            return {}
    else:
        GE = _mod("twai_genescape")
        if (len(gens) < 2 or not GE.field(tac) or getattr(tac, "hopeless", False)
                or (_mod("twai_village").village(tac) and (getattr(tac, "battle", None) or {}).get("ai") == "defender")):
            m["homes"], m["gens"] = {}, ()
            return {}
        mode, cands = "line", _field_cands(tac, st)
        if len(cands) < 2:
            return {}
    live = {k: [i for i in ids if _alive(tac, st, [i])] for k, ids in cands}
    live = {k: v for k, v in live.items() if v}
    order = [k for k, _ in cands if k in live]
    if not order or (mode == "line" and len(order) < 2):
        return {}
    gset = tuple(sorted(u["id"] for u in gens))
    if gset != m["gens"]:
        m["homes"], m["gens"] = {}, gset      # the set of generals changed: reassign all
    homes = m["homes"]
    for g in gens:
        h = homes.get(g["id"])
        if h is not None and h["kind"] != mode:
            homes.pop(g["id"])
            h = None
        if h is not None:
            ids = live.get(h["key"])
            pw = _power(tac, st, ids) if ids else 0.0
            gone = not ids
            if (gone or pw < GE4H_KEEP_SHARE * h["power0"]) and now - h["t"] >= GE4H_HOLD_S:
                homes.pop(g["id"])
                h = None
            else:
                h["frozen"] = gone   # gone inside the hold time: the last point stays (no run to another group)
    taken = {h["key"] for h in homes.values()}
    free = [k for k in order if k not in taken]
    for i, g in enumerate(gens):
        if g["id"] in homes:
            continue
        key = free.pop(0) if free else order[i % len(order)]
        homes[g["id"]] = {"kind": mode, "key": key, "t": now, "power0": _power(tac, st, live[key])}
    out = {}
    for g in gens:
        h = homes[g["id"]]
        ids = live.get(h["key"]) or []
        if h.get("frozen") and h.get("last"):
            out[g["id"]] = dict(h["last"])
            continue
        out[g["id"]] = {"kind": mode, "key": h["key"], "ids": list(ids), "pt": None, "back": 0.0}
        _fill(tac, st, out[g["id"]], pub)
        if out[g["id"]]["pt"] is not None:
            h["last"] = dict(out[g["id"]])
        if m["said"].get(g["id"]) != h["key"]:
            m["said"][g["id"]] = h["key"]
            tac.log("GE4 fix: %s home %s (%d units, power %.0f)" % (
                g["id"], h["key"], len(ids), h["power0"]))
    return out


def _fill(tac, st, home, pub):
    """The home point and the back distance of one home."""
    us = _alive(tac, st, home["ids"])
    if home["kind"] == "line":
        T = _T(tac)
        back = float(getattr(T, "GENERAL_BACK", 70.0))
        fwd = tac.axes()[0]
        c = _cen(us) if us else None
        home["back"] = back
        home["pt"] = tac.clamp_to_map((c[0] - fwd[0] * back, c[1] - fwd[1] * back)) if c else None
        return
    V = _mod("twai_village")
    rear = float(getattr(V, "VIL1_REAR_M", 80.0))
    row = next((r for r in (pub or {}).get("rows") or () if r["name"] == home["key"]), None)
    if row is None:
        return
    vm = _mod("twai_mapgate").confirmed_model(tac, "GE4 home")   # GE4 fix 15.12.: the village model only through the one map gate
    out_ = [u for u in us if not (vm is not None and vm.is_inside(u["x"], u["z"]))]
    c = _cen(out_) if out_ else row["pt"]
    home["back"] = rear
    home["pt"] = tac.clamp_to_map((c[0] + row["out"][0] * rear, c[1] + row["out"][1] * rear))


def assign(tac, st):
    """{general id: home} of this tick, {} when the old code applies. Never raises."""
    if not GE4_MULTI_ON:
        return {}
    m = None
    try:
        now = st["tick"]
        m = _mem(tac, now)
        c = m.get("cache")
        if c is not None and c[0] == (now, id(st)):
            return c[1]
        res = _compute(tac, st, now, m)
        m["cache"] = ((now, id(st)), res)
        return res
    except Exception as ex:  # noqa
        _err(tac, m if isinstance(m, dict) else tac.__dict__.setdefault("ge4h", {"err": False}), ex)
        return {}


def home(tac, st, g):
    """The home of the general g (unit dict or id), or None."""
    gid = g["id"] if isinstance(g, dict) else g
    return assign(tac, st).get(gid)


def point(tac, st, g):
    """His home point (x, z), or None (the caller keeps its own point)."""
    h = home(tac, st, g)
    return tuple(h["pt"]) if h and h.get("pt") else None


def vil_skip(tac, st, u):
    """VIL1 (_attack): True = the general gets no VIL1 group or claim, the general behaviour of the tactician leads him."""
    try:
        return bool(GE4_MULTI_ON and tac.roles.get(u["id"]) == "general")
    except Exception:  # noqa
        return False


def guard_gens(tac, st):
    """GE3: the generals with a home when 2 or more are assigned (field lines or village gap groups), else []."""
    a = assign(tac, st)
    if len(a) < 2:
        return []
    by = st["by_id"]
    return [by[i] for i in a if i in by]


def guard_owner(tac, st, uid, gens):
    """The general of gens (assigned) who is nearest to the own unit uid."""
    u = st["by_id"].get(uid)
    if u is None or not gens:
        return None
    return min(gens, key=lambda g: (_d((u["x"], u["z"]), (g["x"], g["z"])), g["id"]))["id"]
