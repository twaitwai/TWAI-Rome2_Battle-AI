"""test_twai_vil2j.py - VIL2j: Claude gets the VILLAGE MAP block and names village places in "via" (twai_vilbrief).
Consentia replay of session 20261206_185149 (testdata/vil2d_deployments.json, the AI attacks the player's village) on
the real map roman_minor_city_a (map dump twai_karten): the block names gaps, square, knots and streets; every name
resolves to its printed point, off the houses; a Claude directive with a village name becomes the move group to that
place (also through a real Commander with a fake Claude and VIL1 in the same step); no map = no block; the VIL2h
late map ask carries the block; switch off = the old briefing byte for byte. Without the map dump the test FAILS.
Start: python twai_dev\\tests\\test_twai_vil2j.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import re
import shutil
import tempfile

import twai_battlefield as BF
import twai_general2 as G2
import twai_paths as P
import twai_quickask as QA
import twai_tactics as T
import twai_vilbrief as VB
import twai_village as V
import twai_vilrecheck as VR
import twai_vilreplan as VRP

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
DEFAULTS = (VB.VIL2J_ON, VRP.VIL2H_ON, QA.QUICKASK_ON, BF.FIELD_CHECK_ON, VR.VIL2I_ON, V.VIL2D_ON, V.VIL2E_ON,
            V.VIL2D_RESUME, V.VIL1B_FILE)
TMP = tempfile.mkdtemp(prefix="twai_vil2j_")
QA.QUICKASK_ON = False          # no real quick claude process in a test
BF.FIELD_CHECK_ON = False       # the village stays a village (no SO1 sally check on the temp folder)
VR.VIL2I_ON = False             # the map is set by the test, not by a recheck thread
V.VIL2D_ON = V.VIL2E_ON = False   # no save read
V.VIL2D_RESUME = os.path.join(TMP, "resume")
V.VIL1B_FILE = os.path.join(TMP, "_villages.json")
DATA = json.load(open(os.path.join(HERE, "testdata", "vil2d_deployments.json"), encoding="utf-8"))
CONS = "20261206_185149_consentia"
VILLAGE = {"kind": "siege", "ai": DATA[CONS]["ai"], "battle_type": "settlement_unfortified",
           "text": "BATTLE TYPE VILLAGE TEST."}
PLAN = {"intent": "Claude holds", "posture": "defend", "keep_plan": False}
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def scene(tick):
    us = []
    for r in DATA[CONS]["units"]:
        us.append({"id": r[0], "side": r[0][0], "type": r[1], "kind": r[2], "x": float(r[4]), "z": float(r[5]),
                   "bearing": 90.0 if r[0][0] == "A" else 270.0, "men": r[3], "routing": False, "moving": False,
                   "visible": True, "ammo": None, "general": r[0] == "A1.1", "width": 30.0, "hidden": False,
                   "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False, "alt": None,
                   "ability": None})
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "caps": None, "phase": "battle", "last_seq": None}


class Fake(object):
    model, exe, usage, tokens = "opus", None, None, None

    def __init__(self, answer=None):
        self.answer, self.err, self.asked = dict(answer or PLAN), None, []

    def start(self):
        pass

    def stop(self):
        pass

    def restart(self):
        pass

    def ask(self, text, timeout=None):
        self.asked.append(text)
        return json.loads(json.dumps(self.answer)), self.err


def commander(level, backend=None, known=True):
    lg = []
    be = backend if backend is not None else Fake()
    c = G2.Commander(be, DB, TMP, lg.append, G2.NullDiag(), None, os.path.join(TMP, "plans_%s.txt" % level))
    c.level = level
    c.setup_done = True
    c.tac.battle = dict(VILLAGE)
    c.tac.gabil.avail = {}
    c.tac.gabil.known = True
    s = V.state(c.tac)
    s["tries"], s["load"] = 1, {"model": RA if known else None, "text": "test pick", "n": 0, "sure": None}
    return c, be, lg


def run(c, k0, k1, at=None):
    for k in range(k0, k1 + 1):
        if at is not None and k == at:
            ld = V.state(c.tac)["load"]
            ld["model"], ld["late"] = RA, "battle start"
        c.tick(scene(k))
        if c.pending:
            c.pending[0].join(5)


def tactician(known=True):
    lg = []
    t = T.Tactician(DB, log=lg.append)
    t.battle = dict(VILLAGE)
    s = V.state(t)
    s["tries"], s["load"] = 1, {"model": RA if known else None, "text": "test pick", "n": 0, "sure": None}
    return t, lg


def block_of(text):
    L = text.split("\n")
    i = next((k for k, x in enumerate(L) if x.startswith("VILLAGE MAP")), None)
    if i is None:
        return []
    j = i + 1
    while j < len(L) and L[j].startswith(" "):
        j += 1
    return L[i:j]


try:
    KARTEN = P.data_path(P.game_dir(), "twai_karten")
    RA = next((V.load(KARTEN, tl, sz) for tl, sz in V.minor_maps(KARTEN) if tl.endswith("roman_minor_city_a")), None)
except Exception:  # noqa
    RA = None
SAMPLE = "A1.8"   # Greek colonist levies (spears, line1); not the pikes A1.2 (PKW1 drops pike directives)

try:
    # ------------------------------------------------------------ A. switch, map present
    check("switch VIL2J_ON default True; the Consentia map roman_minor_city_a is in the map dump",
          VB.VIL2J_ON is True and RA is not None and RA.tile.endswith("roman_minor_city_a"), RA)

    # ------------------------------------------------------------ B. the block
    t, lg = tactician()
    st = scene(5)
    B = VB.lines(t, st)
    txt = "\n".join(B)
    check("block: first line is the VillageModel header 'VILLAGE MAP ... roman_minor_city_a', at most 25 lines and "
          "under 2600 characters", B and B[0].startswith("VILLAGE MAP from the game data: map roman_minor_city_a")
          and len(B) <= 25 and len(txt) < 2600, (len(B), len(txt)))
    check("block names all 7 gaps with width, the square (capture point) and the street knot of the square",
          all(("%s (" % g["name"]) in txt for g in RA.gaps) and len(RA.gaps) == 7 and "name \"square\"" in txt
          and "street knot n2" in txt, txt[:400])
    check("block lists streets S<id> / passages L<id> between named places with lengths (S9 square-South gap 100 m)",
          "S9 square-South gap 100 m" in txt and re.search(r"L\d+ n\d+-", txt) is not None, txt)
    check("block says where both armies stand and which gaps lie toward the enemy (AI attacks: the ways in nearest "
          "the own army: Northwest gap first)", "Your army: 10 units" in txt and "Enemy: 11 units seen" in txt
          and "in the village" in txt and "Gaps toward the enemy (nearest your army, your ways in): Northwest gap" in txt,
          txt)
    check("log 'VIL2j: village map block sent' once", sum(1 for x in lg if x.startswith("VIL2j: village map block sent"))
          == 1 and VB.lines(t, st) and sum(1 for x in lg if x.startswith("VIL2j:")) == 1, lg)

    # ------------------------------------------------------------ C. every name resolves to its printed point
    pairs = re.findall(r"([A-Z][a-z]+(?:east|west)? gap) \((-?\d+),(-?\d+)\)", txt)
    pairs += re.findall(r"\b(n\d+) \((-?\d+),(-?\d+)\)", txt)
    pairs += [("square",) + re.search(r"\"square\", at \((-?\d+),(-?\d+)\)", txt).groups()]
    bad = [(n, x, z, VB.point(RA, n)) for n, x, z in pairs
           if VB.point(RA, n) is None or abs(VB.point(RA, n)[1][0] - int(x)) > 3 or abs(VB.point(RA, n)[1][1] - int(z)) > 3]
    check("every printed gap, knot and the square resolves to its printed point within 3 m (%d names)" % len(pairs),
          len(pairs) >= 15 and not bad, bad)
    streets = re.findall(r"(?:: |; )([SL]\d+) ", next(x for x in B if x.startswith(" Streets")))
    x0, x1, z0, z1 = RA.bounds
    allp = [VB.point(RA, n) for n, _x, _z in pairs] + [VB.point(RA, s) for s in streets]
    check("every name of the block (%d, with %d streets) resolves, lies inside the map bounds and not in a house"
          % (len(allp), len(streets)), len(streets) == 16 and all(
              p and x0 <= p[1][0] <= x1 and z0 <= p[1][1] <= z1 and not RA.in_house(*p[1]) for p in allp), allp)
    check("names are case free, a knot id as number and an SN3b knot name ('100 m west' = n0) resolve too",
          VB.point(RA, "north GAP")[1] == VB.point(RA, "North gap")[1] and VB.point(RA, 4)[0] == "n4"
          and VB.point(RA, {"knot": "100 m west"})[0] == "n0" and VB.point(RA, "Atlantis") is None)

    # ------------------------------------------------------------ D. directive check and the group order
    t, lg = tactician()
    st = scene(5)
    warn = []
    out = VB.check(t, [{"unit": SAMPLE, "action": "move", "via": [{"knot": "North gap"}]},
                       {"unit": "A1.1", "action": "move", "via": [{"knot": "S14"}, {"knot": "square"}]}], st, warn)
    ng = VB.point(RA, "North gap")[1]
    check("check: a move via North gap gets x, z = the gap point, the via as points and the vil2j mark",
          out[0]["x"] == ng[0] and out[0]["z"] == ng[1] and out[0]["vil2j"] is True
          and out[0]["via"] == [{"x": ng[0], "z": ng[1], "knot": "North gap"}] and not warn, (out, warn))
    check("check: via S14 then square: two points in order, the move ends at the square (capture point)",
          [v["knot"] for v in out[1]["via"]] == ["S14", "square"] and (out[1]["x"], out[1]["z"]) == tuple(RA.plaza),
          out[1])
    warn = []
    out = VB.check(t, [{"unit": SAMPLE, "action": "attack", "target": "E1.2", "via": [{"knot": "Middle gap"}]}], st, warn)
    check("check: an unknown place rejects the directive, the warning lists the names, log 'VIL2j:'",
          out == [] and warn and "unknown place" in warn[0] and "North gap" in warn[0] and "S14" in warn[0]
          and any(x.startswith("VIL2j: Directive rejected (village map)") for x in lg), (out, warn))
    t.roles[SAMPLE] = "line1"
    w = t.set_directives([{"unit": SAMPLE, "action": "move", "via": [{"knot": "North gap"}]}], st)
    check("set_directives: a named move of a line1 unit is kept (a post, not a line move)",
          SAMPLE in t.directives and t.directives[SAMPLE][0].get("vil2j") and not w, (w, t.directives.get(SAMPLE)))
    t2, _lg2 = tactician()
    t2.roles[SAMPLE] = "line1"
    w2 = t2.set_directives([{"unit": SAMPLE, "action": "move", "x": ng[0], "z": ng[1]}], st)
    check("set_directives: a plain x, z move of one line1 unit is still ignored (old line rule unchanged)",
          SAMPLE not in t2.directives and any("ignored" in x for x in w2), w2)
    u = st["by_id"][SAMPLE]
    g = VB.directive(t, st, u, t.directives[SAMPLE][0], t.foes(st))
    check("directive: the unit gets the move group 'Claude: <id>' to the North gap point",
          g and g["name"] == "Claude: %s" % SAMPLE and g["task"] == "move" and tuple(g["to"]) == ng, g)
    u2 = dict(u, x=ng[0] + 3.0, z=ng[1])
    check("directive: at the gap (within 12 m) the walk is done, the plain directive follows (None)",
          VB.directive(t, st, u2, t.directives[SAMPLE][0], t.foes(st)) is None)

    # ------------------------------------------------------------ E. real Commander: answer -> group order, VIL1 too
    ans = dict(PLAN, directives=[{"unit": SAMPLE, "action": "move", "via": [{"knot": "North gap"}], "seconds": 90}])
    c, be, lg = commander("normal", Fake(ans))
    run(c, 1, 6)
    grp = next((gg for gg in (c.tac.last_groups or []) if SAMPLE in gg.get("units", ())), None)
    check("Commander: the start ask carries the VILLAGE MAP block (map known at the start)",
          be.asked and "VILLAGE MAP" in be.asked[0] and "North gap" in be.asked[0], len(be.asked))
    check("Commander: Claude's 'move via North gap' becomes the group 'Claude: %s' move to the gap point after the "
          "VIL1 groups ran in the same step" % SAMPLE, grp and grp["name"] == "Claude: %s" % SAMPLE
          and grp["task"] == "move" and abs(grp["to"][0] - ng[0]) < 1.0 and abs(grp["to"][1] - ng[1]) < 1.0, grp)

    # owner 07.12.: in a village Claude may post pikes at a named gap (move only); an attack stays dropped
    ans = dict(PLAN, directives=[{"unit": "A1.2", "action": "move", "via": [{"knot": "North gap"}], "seconds": 90}])
    c, be, lg = commander("normal", Fake(ans))
    run(c, 1, 6)
    gp = next((gg for gg in (c.tac.last_groups or []) if "A1.2" in gg.get("units", ())), None)
    check("Commander: pikes A1.2 'move via North gap' is kept (PKW1 lets the village post through), group 'Claude: A1.2'",
          gp and gp["name"] == "Claude: A1.2" and not any("directive for pikes A1.2 dropped" in x for x in lg), (gp, [x for x in lg if "A1.2" in x][:4]))
    fk = type("T", (), {})()
    fk.directives = {"A1.2": ({"action": "attack", "vil2j": True}, 99, 1), "A1.3": ({"action": "move"}, 99, 1),
                     "A1.4": ({"action": "move", "vil2j": True}, 99, 1)}
    VB.VIL2J_PIKE_ON = False
    off = VB.pike_post(fk, "A1.4")
    VB.VIL2J_PIKE_ON = True
    check("pike_post: a village move yes; an attack, a move without village names, the switch off: no",
          VB.pike_post(fk, "A1.4") and not VB.pike_post(fk, "A1.2") and not VB.pike_post(fk, "A1.3") and not off
          and not VB.pike_post(fk, "A1.9"))

    # ------------------------------------------------------------ F. no map, late map (VIL2h)
    c, be, lg = commander("normal", known=False)
    run(c, 1, 3)
    check("no village map: the start ask has no VILLAGE MAP block", be.asked and "VILLAGE MAP" not in be.asked[0],
          len(be.asked))
    run(c, 4, 30, at=5)
    late = [x for x in be.asked if "village map found late" in x]
    check("VIL2h late map: the new start plan ask carries the VILLAGE MAP block with the gaps",
          len(late) == 1 and "VILLAGE MAP" in late[0] and "Northwest gap" in late[0], len(late))

    # ------------------------------------------------------------ G. switch off = old briefing, step guard
    t_on, _a = tactician()
    t_off, _b = tactician()
    s1 = scene(5)
    on = t_on.briefing(s1, ["Battle start"], None, None, full=True)
    VB.VIL2J_ON = False
    off = t_off.briefing(scene(5), ["Battle start"], None, None, full=True)
    blk = block_of(on)
    check("switch off: the briefing is the old one byte for byte (the on briefing minus the block)",
          blk and on.replace("\n".join(blk) + "\n", "", 1) == off and "VILLAGE MAP" not in off, (len(on), len(off)))
    t3, _c = tactician()
    w3 = t3.set_directives([{"unit": SAMPLE, "action": "move", "via": [{"knot": "North gap"}]}], scene(5))
    check("switch off: a named move without x, z is discarded as before (no VIL2j resolve)",
          SAMPLE not in t3.directives and any("move without x,z" in x for x in w3), w3)
    VB.VIL2J_ON = True
    t_nm, _d = tactician(known=False)
    VB.VIL2J_ON = False
    t_nm2, _e = tactician(known=False)
    off2 = t_nm2.briefing(scene(5), ["Battle start"], None, None, full=True)
    VB.VIL2J_ON = True
    check("no map: briefing on equals briefing off (no block)",
          t_nm.briefing(scene(5), ["Battle start"], None, None, full=True) == off2)
    ok = {}
    for sw in (True, False):
        VB.VIL2J_ON = sw
        c, be, lg = commander("normal", Fake(ans))
        try:
            run(c, 1, 8)
            ok[sw] = not any("VIL2j error" in x for x in lg) and c.tac.last_groups is not None
        except Exception as ex:  # noqa
            ok[sw] = repr(ex)
    VB.VIL2J_ON = True
    check("full Commander/Tactician step guard: 8 ticks with the switch on and off, no exception, no 'VIL2j error'",
          ok.get(True) is True and ok.get(False) is True, ok)
finally:
    (VB.VIL2J_ON, VRP.VIL2H_ON, QA.QUICKASK_ON, BF.FIELD_CHECK_ON, VR.VIL2I_ON, V.VIL2D_ON, V.VIL2E_ON,
     V.VIL2D_RESUME, V.VIL1B_FILE) = DEFAULTS
    shutil.rmtree(TMP, ignore_errors=True)
print("RESULT %d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
