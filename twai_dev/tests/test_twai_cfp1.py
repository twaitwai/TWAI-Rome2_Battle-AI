"""test_twai_cfp1.py - CFP1 (twai_cityfp): the walled city map from the game's buildings, the same on every screen size and at
every level (player report on 0.1.9: level 1, ladder crews in a field line). Guards: all walled maps of the dump are named,
straight and turned; turned gates and walls lie right; SO1 waits and keeps the siege; the Commander hook puts the map in; full
Tactician steps: the ladder crews become carriers, with the switch off they go into Line 1 (the old fault). Dump checks print
PASS with SKIP without the map dump."""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import tempfile
import time

import twai_battlefield as BF
import twai_cityfp as C
import twai_mapfp as F
import twai_paths as P
import twai_stadt as S
import twai_tactics as T
import twai_terrain as TR

fails = []
KARTEN = P.data_path(P.game_dir(), "twai_karten")
DB = T.UnitDB(next(p for p in (os.path.join(os.path.dirname(os.path.abspath(P.__file__)), "twai_units.json"),
                               P.data_path(P.game_dir(), "twai_units_vanilla.json")) if os.path.isfile(p)))
HAS = {w: next((t for t in ts if DB.get(t)), ts[0]) for w, ts in (
    ("foot", ("Gre_Hoplites", "att_ger_germanic_levy")), ("gen", ("Rom_General", "att_ger_germanic_nobles")))}


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:500]))
    if not ok:
        fails.append(name)


def write(gd, m, xf=None, off=0):
    """twai_buildings_map.txt as the bridge writes it for map m (turned by xf, off: buildings the game counts less)."""
    pts = F.points(m)
    n = len(pts)
    ix = [round(i * (n - 1) / 149) for i in range(150)]
    rows = []
    for i in ix:
        x, z = pts[i][0], pts[i][1]
        if xf:
            x, z = S.xf_game(xf, x, z)
        rows.append("b=%d,%.1f,%.1f,%.1f,%.1f,%s\n" % (i + 1, x, z, x, z, pts[i][2]))
    with open(os.path.join(gd, F.MAPFP_FILE), "w", encoding="utf-8") as f:
        f.write("count=%d\ngetters=name position central_position\n%send=%d\n" % (n - off, "".join(rows), len(rows)))


def like(r, m):
    """The same map, or a copy under another name (Attila: western, christian and muslim cities): as many buildings (one more
    or less) on the same places."""
    if (r.tile, r.size) == (m.tile, m.size):
        return True
    if abs(len(r.city.buildings) - len(m.city.buildings)) > 1:
        return False
    base = next(c for c in CANDS if (c.tile, c.size) == (r.tile, r.size))
    a, b = ({(round(p[0]), round(p[1])) for p in F.points(x)} for x in (base, m))
    return len(a & b) >= 0.9 * len(b)


class Cmd:
    """The parts of the Commander the hook uses."""

    def __init__(self, gd, battle, city=None):
        self.dir, self.logs = gd, []
        self.log = self.logs.append
        self.tac = T.Tactician(DB, log=self.log)
        self.tac.battle, self.tac.city, self.tac.game_dir = battle, city, gd
        self.city_changed = None


ATT = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_standard", "text": "x"}
check("switch on by default", C.CFP1_ON is True)
check("village maps are not asked", C.is_walled("a/greek_city_a", "small") and not C.is_walled("a/greek_minor_city_a", "small")
      and not C.is_walled("a/nordic_city_b", "minor"))
W = Cmd(tempfile.mkdtemp(), dict(ATT)).tac
check("wants: campaign siege, attack and defence", C.wants(W) and not C.wants(type("X", (), {"battle": None})))
W.battle = dict(ATT, battle_type="settlement_unfortified")
check("wants: not in a village battle", not C.wants(W))
W.battle = dict(ATT, kind="field", sally=True)
check("wants: not in a field battle or sally", not C.wants(W))

# ---------------------------------------------------------------- SO1 without a dump: wait, then the building count decides
E = tempfile.mkdtemp()
c = Cmd(E, dict(ATT))
c.tac._cfp1 = type("J", (), {"result": None, "t0": time.time(), "count": None, "applied": False})()
check("SO1 waits while the search runs", BF.check(c.tac, game_dir=E, log=c.log, pending=False, t0=time.time()) is False
      and c.tac.battle["kind"] == "siege", c.logs)
c.tac._cfp1.result, c.tac._cfp1.count, c.tac._so1_next = (None, "no match"), 5505, 0.0
check("SO1: 5505 buildings keep the siege without a match", BF.check(c.tac, game_dir=E, log=c.log, pending=False,
      t0=time.time()) is False and c.tac.battle["kind"] == "siege" and "lists 5505" in c.logs[-1], c.logs)
c = Cmd(E, dict(ATT))
c.tac._cfp1 = type("J", (), {"result": (None, "no match"), "t0": time.time(), "count": 4, "applied": False})()
check("SO1: 4 buildings (open ground) still make a field battle", BF.check(c.tac, game_dir=E, log=c.log, pending=False,
      t0=time.time()) is True and c.tac.battle["kind"] == "field", c.logs)

c = Cmd(E, dict(ATT))
check("SO1 does not wait without the file of the bridge (old pack)", C.so1_evidence(c.tac, E) is None and c.tac.__dict__.get("_cfp1") is None)

CANDS = C.candidates(KARTEN) if os.path.isdir(KARTEN) else []
if not CANDS:
    print("PASS  SKIP: no map dump on this PC, the map checks are left out")
else:
    G = tempfile.mkdtemp()
    for name, xf, off in (("straight", None, 0), ("the game counts 3 buildings less", None, 3), ("turned by 180 deg", (180.0, 0.0, 0.0), 0),
                          ("turned by 90 deg and moved", (90.0, 12.0, -8.0), 0)):
        bad = []
        for m in CANDS:
            write(G, m, xf, off)
            r, txt = C.find(CANDS, G)
            if r is None or not like(r, m) or (r.xf is None) != (xf is None):
                bad.append((m.tile, m.size, txt[:80]))
        check("all %d walled maps named: %s" % (len(CANDS), name), not bad, (len(bad), bad[:3]))
    WALLED = [m for m in CANDS if any(b.get("cat") == "gate" for b in m.city.buildings) and m.city.file("loading_screen_radar.jpg")]
    M = min(WALLED, key=lambda m: len(m.city.buildings))
    a, xf = C.build(M), (90.0, 12.0, -8.0)
    b = C.build(M.turned(xf))
    err = max(min(math.dist(S.xf_game(xf, *p["pos"]), q["pos"]) for q in b.pieces) for p in a.pieces)
    pts = [(x, z) for x in range(-600, 600, 40) for z in range(-600, 600, 40)]
    same = sum(bool(a.is_inside(*p)) == bool(b.is_inside(*S.xf_game(xf, *p))) for p in pts) / len(pts)
    check("turned city: gates, walls and square lie right", err < 0.5 and len(a.gates) == len(b.gates)
          and math.dist(S.xf_game(xf, *a.plaza), b.plaza) < 1.0 and same > 0.95, (err, same))
    # CITY-ATT: base game maps only; a mod map may have an open wall (MK1212 frankfurt large: two wall blocks, no ring)
    nr = [m for m in CANDS if not m.city.file("loading_screen_radar.jpg")
          and any(os.sep + p + os.sep in (m.city.file("building_list") or "") for p in S.PACKS)]
    walls = [m for m in nr if any(b.get("cat") == "gate" for b in m.city.buildings)]
    check("walled maps without a radar picture load too (%d)" % len(walls), all(
        C.build(m).walled and C.build(m).inside is not None for m in walls), [(m.tile, m.size) for m in walls])

    # the hook: no map known (a player's screen size) -> the map of the game; a wrong map -> replaced; the right one -> confirmed
    def hook(city, battle=ATT, xf=None):
        g = tempfile.mkdtemp()
        write(g, M, xf)
        cmd = Cmd(g, dict(battle), city)
        cmd.tac._cfp1 = C.Job(g, KARTEN, sync=True)
        C.step(cmd)
        C.step(cmd)
        return cmd, g
    c1, g1 = hook(None)
    check("no map before: the city map is there", c1.tac.city is not None and (c1.tac.city.tile, c1.tac.city.size) == (M.tile, M.size)
          and c1.tac.siege_att(), c1.logs)
    check("one log line, gate targets for the bridge written", sum(x.startswith("CFP1:") for x in c1.logs) == 1
          and os.path.isfile(os.path.join(g1, TR.PROBE_TARGETS)), c1.logs)
    O = C.build(next(m for m in WALLED if m.tile != M.tile))
    c2, _ = hook(O)
    check("a wrong map is replaced", c2.tac.city.tile == M.tile and "instead of" in c2.logs[-1], c2.logs)
    c3, _ = hook(a, dict(ATT, ai="defender"))
    check("the right map is confirmed (defence)", c3.tac.city is a and c3.tac.city_ok is True and "confirmed" in c3.logs[-1], c3.logs)
    c4, _ = hook(None, ATT, (180.0, 0.0, 0.0))
    check("a turned city is put in turned", getattr(c4.tac.city, "xf", None) is not None and c4.tac.siege_att(), c4.logs)

    # ------------------------------------------------------------ full steps: three ladder crews outside the wall
    def ladders(on):
        C.CFP1_ON = on
        try:
            cmd, _ = hook(None)
        finally:
            C.CFP1_ON = True
        t = cmd.tac
        inside = [p for p in pts if a.is_inside(*p)]
        cx, south = sum(p[0] for p in inside) / len(inside), min(p[1] for p in inside)
        us = []
        for i in range(1, 11):
            us.append(("A1.%d" % i, cx - 200 + 40 * i, south - 260.0, 5.0 if i in (3, 5, 7) else 25.0))
        for i in range(1, 7):
            us.append(("E1.%d" % i, a.plaza[0] - 60 + 20 * i, a.plaza[1], 25.0))
        us = [{"id": k, "side": k[0], "type": HAS["gen"] if k[2:] == "1" else HAS["foot"], "kind": "cav" if k[2:] == "1" else "inf",
               "x": float(x), "z": float(z), "bearing": 0.0, "men": 160, "routing": False, "moving": False, "visible": True,
               "ammo": None, "range": None, "general": k[2:] == "1", "width": w, "hidden": False, "under_fire": False,
               "idle": False, "ctl": True, "spear": True, "alt": 0.0} for k, x, z, w in us]
        t.anchor, t.face = (cx, south - 260.0), (cx, a.plaza[1])
        t.plan, t.phase, t.phase_since, t.step_since = {"intent": "x", "posture": "attack"}, "form", 0, 0
        t.gabil.avail, t.gabil.known = {}, True
        for tick in range(5, 12):
            t.step({"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {}})
        return {i: g["name"] for g in t.last_groups for i in g.get("units") or () if i in ("A1.3", "A1.5", "A1.7")}
    off = ladders(False)
    check("control (switch off): the ladder crews stand in the field line", any(n.startswith("Line") for n in off.values()), off)
    on = ladders(True)
    check("full step: the ladder crews are carriers, none in a field line", len(on) == 3
          and all(n.startswith(("Carrier", "Assault")) for n in on.values()), on)

if fails:
    print("RESULT cfp1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT cfp1: OK (0 errors)")
