"""test_twai_fld7.py - FLD7: more mass lengthens the line beyond his line ends and wraps a wing (twai_widenline.py,
owner rule field.7, called from twai_convexline.more_mass).
Full Tactician.step scenes (PR1, PKW1, LH1, CO1, FC1, FC3 run before FLD7): the overlap of one or two units beyond his
ends, the line 2 first and the reserve's min_reserve kept, never his guards (GE4, GE1, MS1), a line already wider pulls
nobody, an anchored flank and a river spot get no overlap, the wrap from flank and rear once his end unit is bound
(line 1 only as LC1 may_side allows), a held side not doubled, no wrap into a pike front, his riders near the wing,
less mass stays with FC3, the switch off gives today's groups, errors.
Synthetic scenes in metres (x east, z north), types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_fld7.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os

import twai_arbiter as ARBT
import twai_arbclaim as AC
import twai_convexline as CV
import twai_tactics as T
import twai_widenline as WL

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
PIKE, HOP, SWORD, CAV = "Gre_Bronze_Shield_Pike", "AOR_9_lucanian_hoplites", "Gal_Shortswordsmen", "Car_Cav"


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=40.0, bearing=None):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": (0.0 if uid[0] == "A" else 180.0) if bearing is None else bearing, "men": men,
            "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": width, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False, "alt": None, "ability": None}


def scene(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}


def tactician(logs, st, phase="hold", roles=None, posture="attack"):
    t = T.Tactician(DB, log=logs.append)
    own = [u["id"] for u in st["units"] if u["side"] == "A"]
    t.phase, t.phase_since, t.plan = phase, 0, {"intent": "x", "posture": posture}
    t.roles = dict({uid: "line1" for uid in own}, **(roles or {}))
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def run(st, t):
    t.tick = st["tick"]
    t.step(st)
    return t.last_groups


def named(groups, prefix):
    return {g["units"][0]: g for g in groups if str(g.get("name") or "").startswith(prefix) and len(g["units"]) == 1}


def spot(g):
    q = (g.get("positions") or [{}])[0]
    return (q.get("x", (g.get("to") or [0, 0])[0]), q.get("z", (g.get("to") or [0, 0])[1]))


def line(n=6, z=0.0, typ=SWORD):
    return [unit("A1.%d" % (k + 2), typ, -23.0 * (n - 1) + 46.0 * k, z) for k in range(n)]


def foes(n=5, z=450.0, typ=None, dx=50.0):
    return [unit("E1.%d" % (k + 2), typ or (HOP if k in (n // 2,) else SWORD), -dx * (n - 1) / 2.0 + dx * k, z)
            for k in range(n)]


def back(spec):
    """Line 2 and reserve: [(uid, type, x, z, role)]."""
    return [unit(uid, typ, x, z) for uid, typ, x, z, _r in spec], {uid: r for uid, _t, _x, _z, r in spec}


def fld7_logs(lg):
    return [x for x in lg if x.startswith("FLD7")]


SUPPORT = [("A1.21", SWORD, -60, -60, "line2"), ("A1.22", SWORD, 60, -60, "line2"),
           ("A1.23", SWORD, 0, -130, "reserve"), ("A1.24", SWORD, 40, -130, "reserve")]

print("--- 1. more mass: the line overlaps his ends by one unit per side, line 2 first")
lg = []
sup, roles = back(SUPPORT)
st = scene(100, line() + sup + foes())
t = tactician(lg, st, roles=roles)
gr = run(st, t)
ov = named(gr, "FLD7 overlap ")
check("1a: power ratio over 1, two overlap units (line 2: A1.21 left, A1.22 right), one FLD7 log line",
      (t._fc3.get("ratio") or 0) >= 1.0 and sorted(ov) == ["A1.21", "A1.22"] and len(fld7_logs(lg)) == 1,
      (t._fc3.get("ratio"), sorted(ov), fld7_logs(lg)))
xs = {u: spot(g)[0] for u, g in ov.items()}
check("1b: each overlap unit stands beyond his line end (his edge 120 m) next to our end unit, level with the line",
      xs.get("A1.22", 0) > 120 and xs.get("A1.21", 0) < -120 and all(abs(x) < 200 for x in xs.values())
      and all(abs(spot(g)[1]) <= 5.0 for g in ov.values()), {u: spot(g) for u, g in ov.items()})
check("1c: the overlap faces the line facing (north), free move groups; arbiter OWNERS row FLD7 (shape), claim src FLD7",
      all(g["task"] == "move" and g["shape"] == "free" and abs(g["face"][0] - spot(g)[0]) <= 5 and g["face"][1] > 200
          for g in ov.values())
      and ARBT.owner_of("FLD7 overlap A1.22") == ("FLD7", "shape") and (AC.claim_of(t, "A1.22") or {}).get("src") == "FLD7",
      ([(g["name"], g.get("face")) for g in ov.values()], ARBT.owner_of("FLD7 overlap A1.22"), AC.claim_of(t, "A1.22")))
pos = {u["id"]: (u["x"], u["z"]) for u in st["units"]}
pos.update({u: spot(g) for u, g in ov.items()})
moved = 0.0
for tick in range(101, 104):
    us = [dict(u, x=pos[u["id"]][0], z=pos[u["id"]][1]) for u in st["units"]]
    gr2 = run(scene(tick, us), t)
    ov2 = named(gr2, "FLD7 overlap ")
    moved = max([moved] + [abs(spot(ov2[u])[0] - pos[u][0]) + abs(spot(ov2[u])[1] - pos[u][1]) for u in ov2])
check("1e: the overlap holds over ticks (same units, spots within the dead band)",
      sorted(ov2) == ["A1.21", "A1.22"] and moved <= WL.FLD7_SPOT_M + 0.1, (sorted(ov2), moved))

print("--- 2. units: a line already wider pulls nobody, two units when one is short, the last reserve stays")
lw = []
sup2, roles2 = back(SUPPORT)
st2 = scene(100, line(9) + sup2 + foes())
t2 = tactician(lw, st2, roles=roles2)
gr2 = run(st2, t2)
check("2a: our line already overlaps both ends: no line 2 or reserve unit pulled, log 'line 1 overlaps'",
      not named(gr2, "FLD7 ") and any("line 1 overlaps" in x for x in fld7_logs(lw)), (named(gr2, "FLD7 "), fld7_logs(lw)))
l2 = []
sup3, roles3 = back(SUPPORT)
st3 = scene(100, line() + sup3 + foes(6))
t3 = tactician(l2, st3, roles=roles3)
ov3 = named(run(st3, t3), "FLD7 overlap ")
x3 = sorted(spot(g)[0] for g in ov3.values())
check("2b: his line 25 m wider each side than ours: two units on one side are needed, at most 2 in all",
      len(ov3) <= WL.FLD7_UNITS and len(ov3) >= 1 and (x3[-1] > 145 or x3[0] < -145), (sorted(ov3), x3, fld7_logs(l2)))
l4 = []
sup4, roles4 = back([("A1.23", SWORD, 0, -130, "reserve")])
st4 = scene(100, line() + sup4 + foes())
gr4 = run(st4, tactician(l4, st4, roles=roles4))
check("2c: only one free reserve unit: it stays the reserve (no overlap)", not named(gr4, "FLD7 "),
      [g["name"] for g in gr4])
l5 = []
sup5, roles5 = back([("A1.21", PIKE, 0, -60, "line2"), ("A1.23", SWORD, 0, -130, "reserve")])
st5 = scene(100, line() + sup5 + foes())
gr5 = run(st5, tactician(l5, st5, roles=roles5))
check("2d: a pike in line 2 is never pulled into the overlap (blocks fight frontally)",
      "A1.21" not in named(gr5, "FLD7 "), [g["name"] for g in gr5])

l6 = []
sup6b, roles6b = back(SUPPORT)
st6b = scene(100, line() + sup6b + foes())
t6b = tactician(l6, st6b, roles=roles6b)
k6 = WL._Tick(t6b, st6b, [{"name": "Reserve reinforces A1.23", "units": ["A1.23"], "task": "attack", "target": "E1.2"},
                          {"name": "Reserve", "units": ["A1.24"], "task": "move", "to": [20.0, -130.0]}],
              t6b.foes(st6b), {})
check("2e: a committed reserve unit (Reserve reinforces) is never taken, the idle Reserve group's unit may be",
      not k6.ok_unit(st6b["by_id"]["A1.23"]) and k6.ok_unit(st6b["by_id"]["A1.24"]))
RES3 = [("A1.23", SWORD, -40, -130, "reserve"), ("A1.24", SWORD, 0, -130, "reserve"), ("A1.25", SWORD, 40, -130, "reserve")]
ovr = {}
for mr in (1, 2):
    l7 = []
    sup7, roles7 = back(RES3)
    st7 = scene(100, line() + sup7 + foes())
    t7 = tactician(l7, st7, roles=roles7)
    t7.plan["min_reserve"] = mr
    ovr[mr] = sorted(named(run(st7, t7), "FLD7 overlap "))
check("2f: three free reserve units, no line 2: min_reserve 1 lets two overlap, the plan's min_reserve 2 only one "
      "(the reserve rule's keep)", len(ovr[1]) == 2 and len(ovr[2]) == 1, ovr)
import twai_startplan as SPL  # noqa: E402
sup8, roles8 = back(SUPPORT)
st8g = scene(100, line() + sup8 + foes())
t8g = tactician([], st8g, roles=roles8)
t8g.battle = {"kind": "field", "ai": "attacker"}
SPL.state(t8g)["escort"] = "A1.21"
t8g.ge4, t8g.gen_guard, t8g.mc_escort = {"need": True}, {"A1.22": "E1.2"}, {"A1.30": "A1.23"}
k8 = WL._Tick(t8g, st8g, [], t8g.foes(st8g), {})
held8 = [u for u in ("A1.21", "A1.22", "A1.23", "A1.24") if not k8.ok_unit(st8g["by_id"][u])]
t8g.ge4["need"] = False
check("2g: never his guards: GE4's bound escort A1.21, the GE1 guard A1.22, the MS1 escort A1.23 (A1.24 free); "
      "the escort without a threat is free again (GE4: back to its role)",
      held8 == ["A1.21", "A1.22", "A1.23"] and k8.ok_unit(st8g["by_id"]["A1.21"]), held8)

print("--- 3. terrain: an anchored flank needs no overlap, no overlap into a river")
la = []
sup6, roles6 = back(SUPPORT)
st6 = scene(100, line() + sup6 + foes())
t6 = tactician(la, st6, roles=roles6)
t6.__dict__["_tr1_anchor"] = {"flank": ("right", "forest"), "anchor": (0.0, 0.0), "why": ["test"]}
ov6 = named(run(st6, t6), "FLD7 overlap ")
check("3a: right flank anchored on forest: no overlap there, the left still overlaps; log names the anchor",
      ov6 and all(spot(g)[0] < 0 for g in ov6.values()) and any("right flank anchored on forest" in x for x in fld7_logs(la)),
      ({u: spot(g) for u, g in ov6.items()}, fld7_logs(la)))


class _River(object):
    """Battle terrain stub with ground knowledge: a river (ford) east of x = 150, flat open ground elsewhere."""

    def features(self):
        return True

    def water(self, x, z):
        return "ford" if x > 150 else "none"

    def __getattr__(self, name):
        return lambda *a, **k: None


import twai_terraintac as TTAC  # noqa: E402
lr = []
sup7, roles7 = back(SUPPORT)
st7 = scene(100, line() + sup7 + foes())
t7 = tactician(lr, st7, roles=roles7)
old_ctx, TTAC._ctx = TTAC._ctx, (lambda tac: _River())
try:
    ov7 = named(run(st7, t7), "FLD7 overlap ")
finally:
    TTAC._ctx = old_ctx
check("3b: the right overlap spot lies in a river: no overlap there (log 'no overlap into river'), the left overlaps",
      ov7 and all(spot(g)[0] < 0 for g in ov7.values()) and any("no overlap into river" in x for x in fld7_logs(lr)),
      ({u: spot(g) for u, g in ov7.items()}, fld7_logs(lr)))

print("--- 4. the wrap once his end unit is bound in front")


def bound_scene(tick, extra=(), his=None, z=15.0):
    """Our line 1 at z 0, his line at z (15: touching); A1.8 (line 2) stands at the overlap spot beyond his right
    end, reserves behind."""
    us = line() + [unit("A1.8", SWORD, 160, 0), unit("A1.9", SWORD, 175, -50), unit("A1.10", SWORD, 0, -130),
                   unit("A1.11", SWORD, 40, -130)]
    return scene(tick, us + (his(z) if his else foes(5, z=z)) + list(extra))


WROLES = {"A1.8": "line2", "A1.9": "reserve", "A1.10": "reserve", "A1.11": "reserve"}


def engage(logs, extra=(), his=None, roles=None):
    """Tick 199 before contact (his line 200 m off): FLD7 places the overlap; tick 200 his line touches ours."""
    s0 = bound_scene(199, extra, his, z=200.0)
    tt = tactician(logs, s0, phase="advance", roles=dict(WROLES, **(roles or {})))
    g0 = run(s0, tt)
    s1 = bound_scene(200, extra, his)
    tt.phase = "engage"
    return tt, g0, s1, run(s1, tt)


lb = []
t8, gr0, st8, gr8 = engage(lb)
wr = named(gr8, "FLD7 wrap ")
jobs = t8._fld7.get("jobs") or {}
check("4a: before contact A1.8 is the right overlap; his right end E1.6 bound: A1.8 takes its outer flank, a free "
      "reserve unit its rear; the log names the wrap",
      "A1.8" in named(gr0, "FLD7 overlap ") and jobs.get("A1.8", {}).get("e") == "E1.6"
      and jobs["A1.8"]["side"] in ("left", "right")
      and any(j["e"] == "E1.6" and j["side"] == "rear" for u, j in jobs.items() if u != "A1.8")
      and any("A1.8 wraps E1.6 from its" in x and "flank" in x for x in fld7_logs(lb)),
      (jobs, [x for x in lb if "FLD7" in x or "PR2" in x]))
check("4b: at most FLD7_WRAP_MAX wrappers per wing, each on a wing that overlaps his end",
      all(sum(1 for j in jobs.values() if j["wing"] == w) <= WL.FLD7_WRAP_MAX for w in (1, -1)), jobs)
g8 = wr.get("A1.8") or {}
check("4c: A1.8 walks to the flank point first (outside his frontage, beside E1.6), facing E1.6",
      g8.get("task") == "move" and spot(g8)[0] > 125 and abs(spot(g8)[1] - 15) <= 15, g8)
st9 = bound_scene(201)
st9["by_id"]["A1.8"]["x"], st9["by_id"]["A1.8"]["z"] = spot(g8) if g8 else (0, 0)
g9 = named(run(st9, t8), "FLD7 wrap ").get("A1.8") or {}
check("4d: at the flank point: attack E1.6 attack_from flank, on_target_lost halt, run",
      g9.get("task") == "attack" and g9.get("target") == "E1.6" and g9.get("attack_from") == "flank"
      and g9.get("on_target_lost") == "halt" and g9.get("run"), g9)
lc = []
tlc, _g0, _s1, glc = engage(lc, extra=[unit("A1.12", SWORD, 165, 5)], roles={"A1.12": "line1"})
jlc = tlc._fld7.get("jobs") or {}
nlc = {u: g["name"] for g in glc for u in g["units"]}
check("4e: LC1: line 1 A1.12 beyond his end but 67 m from E1.6 (LC1_NEAR_M 40): may_side says no, it holds in "
      "'Line 1', a reserve unit wraps instead",
      "A1.12" not in jlc and nlc.get("A1.12") == "Line 1" and any(j["e"] == "E1.6" for j in jlc.values()), (jlc, nlc))

print("--- 5. sides held by others, pikes, riders")
lh = []
t10, _g, st10, gr10 = engage(lh, extra=[unit("A1.12", SWORD, 122, 15)], roles={"A1.12": "reserve"})
j10 = t10._fld7.get("jobs") or {}
check("5a: E1.6's outer flank already held by A1.12 (touching): no FLD7 unit doubles it, A1.8 takes the rear",
      not any(j["e"] == "E1.6" and j["side"] in ("left", "right") for j in j10.values())
      and j10.get("A1.8", {}).get("side") == "rear", j10)
lp = []
t11, _g, st11, gr11 = engage(lp, his=lambda z: foes(4, z=z) + [unit("E1.6", PIKE, 100, z, bearing=90.0)])
j11 = t11._fld7.get("jobs") or {}


def in_pike_front(p, e=(100.0, 15.0)):
    """Inside the front of the east facing pike block E1.6 (60 m ahead, half width 20 plus 10 m)."""
    return 0.0 < p[0] - e[0] <= 60.0 and abs(p[1] - e[1]) <= 30.0


w11 = named(gr11, "FLD7 wrap ")
check("5b: his end unit a pike block turned towards our overlap: no FLD7 unit walks into its front, A1.8 (standing "
      "in that front) gets no job on it",
      "A1.8" not in j11 and not any(g.get("task") == "move" and in_pike_front(spot(g)) for g in w11.values())
      and not any(g.get("target") == "E1.6" and in_pike_front((st11["by_id"][u]["x"], st11["by_id"][u]["z"]))
                  for u, g in w11.items()), (j11, {u: (g.get("task"), spot(g)) for u, g in w11.items()}))
lc = []
far = [unit("A1.%d" % (13 + j), SWORD, -400 + 40 * j, -400) for j in range(4)]   # more mass against his rider
t12, _g, st12, gr12 = engage(lc, extra=[unit("E2.1", CAV, 320, 120)] + far,
                             roles={"A1.%d" % (13 + j): "reserve" for j in range(4)})
check("5c: his free rider near the right wing: no wrap on that wing, the overlap guards the flank (log 'wrap waits')",
      not any(j["wing"] == 1 for j in (t12._fld7.get("jobs") or {}).values())
      and any("right wrap waits: his riders E2.1" in x for x in fld7_logs(lc)), fld7_logs(lc))

print("--- 6. less mass stays with FC3, switch off, errors")
lm = []
st13 = scene(100, line() + foes(12))
gr13 = run(st13, tactician(lm, st13, posture="defend"))
check("6a: less mass (ratio under 1): FC3 convex line, no FLD7 group, no FLD7 log",
      named(gr13, "Line 1 FC3 ") and not named(gr13, "FLD7 ") and not fld7_logs(lm), [g["name"] for g in gr13])


def dump(groups):
    return json.dumps(groups, sort_keys=True, default=str)


def plain(fn):
    lq = []
    s1, r1 = back(SUPPORT)
    sq = scene(100, line() + s1 + foes())
    return dump(run(sq, tactician(lq, sq, roles=r1))), lq


old_mm = CV.more_mass
CV.more_mass = lambda tac, st, groups, foes, ratio: None   # the FC3 stub before FLD7
try:
    stub, _ = plain(None)
finally:
    CV.more_mass = old_mm
WL.FLD7_ON = False
try:
    off, loff = plain(None)
finally:
    WL.FLD7_ON = True
check("6b: switch off: the groups are byte-identical to the FC3 stub (today's line), no FLD7 log",
      off == stub and "FLD7" not in off and not fld7_logs(loff), (len(off), len(stub)))
le = []
te = tactician(le, st)
te.own = None   # broken tactician
WL.apply(te, st, [], [], 1.5)
WL.apply(te, st, [], [], 1.5)
check("6c: an error never raises, one 'FLD7 error' line ever", sum(1 for x in le if x.startswith("FLD7 error")) == 1, le)
ln = []
tn = tactician(ln, st)
check("6d: his army not seen (ratio None): nothing", WL.apply(tn, st, [], [], None) is None and not fld7_logs(ln), ln)

if fails:
    print("RESULT fld7: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT fld7: OK (0 errors)")
