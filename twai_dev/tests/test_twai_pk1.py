"""test_twai_pk1.py - PK1: pikes are never fought frontally by one foot unit alone (twai_pikes.py, hooks in twai_tactics,
twai_startplan, twai_noretreat, twai_patharound, twai_exec). Synthetic states (positions in metres, bearing 0 = facing
+z), unit types from the real twai_units.json. Start: python twai_dev/tests/test_twai_pk1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import math
import os

import twai_exec as X
import twai_noretreat as NR
import twai_patharound as PA
import twai_phalanx as PH
import twai_pikepin as PP
import twai_pikes as PK
import twai_startplan as SP
import twai_tactics as T

PK.PK1_ON = True   # the package test pins the switch on
PK2_KEEP = PP.PK2_ON   # PK2 18.11.: the old-PK1 checks set PK2 off locally and restore this value
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails, done = [], []


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Hastati", "inf"), "A1.4": ("Rom_Hastati", "inf"), "A1.5": ("Rom_Equites", "cav"),
         "A1.6": ("Gre_Foot_Companions", "inf"), "E1.1": ("Gre_Royal_Cav", "cav"),
         "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.3": ("Gre_Hoplites", "inf")}
POS = {"A1.1": (0, -150, 0), "A1.2": (0, 20, 0), "A1.3": (30, 5, 0), "A1.4": (0, -20, 0), "A1.5": (-250, -60, 0),
       "A1.6": (60, 20, 0), "E1.1": (0, 450, 180), "E1.2": (0, 100, 180), "E1.3": (200, 100, 180)}


def unit(uid, x, z, b, men=150, routing=False):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": b,
            "men": men, "routing": routing, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": 40.0, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, ids, **mv):
    us = []
    for uid in ids:
        x, z, b = mv.get(uid.replace(".", "_"), POS[uid])
        us.append(unit(uid, x, z, b, routing=uid in mv.get("routing", ())))
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, roles=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -60.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack", "min_reserve": 0}
    t.roles = roles or {"A1.1": "general", "A1.2": "line1"}
    t.phase, t.phase_since = "engage", 0
    return t


def att(uid, tgt, **kw):
    g = {"name": "Line 1 %s" % uid, "units": [uid], "task": "attack", "target": tgt, "run": True}
    g.update(kw)
    return g


def tick(t, st, groups):
    """One PK1 tick on fresh copies of the base groups (the tactician rebuilds them every second)."""
    t.tick = st["tick"]
    t.observe(st)
    gs = copy.deepcopy(groups)
    PK.apply(t, st, gs, t.foes(st))
    return {u: g for g in gs for u in g["units"]}, gs


def run(t, ticks, mk, groups):
    out = None
    for k in ticks:
        st = mk(k)
        out = tick(t, st, groups(k) if callable(groups) else groups) + (st,)
    return out


def state(t, eid="E1.2"):
    return (t.__dict__.get("_pk1") or {}).get("P", {}).get(eid) or {}


# --- 1. the pike rule on the real json, verdict and label
check("pikes: Bronze Shield Pike, afr_mer_pikemen (pike phalanx ability), Foot Companions (long_pike weapon)",
      all(PK.pike(DB, k) for k in ("Gre_Bronze_Shield_Pike", "afr_mer_pikemen", "Gre_Foot_Companions")) and
      (DB.get("Gre_Foot_Companions").get("weapon") or {}).get("type") == "long_pike")
check("no pikes: Hoplites, Triarii, Pedites (role pike_inf, long_spear)",
      not any(PK.pike(DB, k) for k in ("Gre_Hoplites", "Rom_Triarii", "Rom_Pedites_Extraordinarii_Early_Allied")))
vt = tactician([])
ped, bsp = unit("A1.2", 0, 0, 0), unit("E1.2", 0, 50, 180)
has, hop = dict(unit("A1.3", 0, 0, 0)), dict(unit("E1.3", 0, 50, 180))
v1, v2 = SP.verdict(vt, ped, bsp)[0], SP.verdict(vt, has, hop)[0]
PK.PK1_ON = False
o1, o2 = SP.verdict(vt, ped, bsp)[0], SP.verdict(vt, has, hop)[0]
PK.PK1_ON = True
check("verdict Pedites vs Bronze Shield loses, Hastati vs Hoplites even (switch off: even / loses)",
      (v1, v2, o1, o2) == ("loses", "even", "even", "loses"), (v1, v2, o1, o2))
line_p, line_h = vt.unit_line(bsp), vt.unit_line(hop)
check("unit_line: pike phalanx for the Bronze Shields, spear phalanx for the Hoplites",
      "| pike phalanx |" in line_p and "| spear phalanx |" in line_h, (line_p[:60], line_h[:60]))

# --- 2. hold, free cases
IDS = ["A1.1", "A1.2", "E1.1", "E1.2", "E1.3"]
L = []
t = tactician(L)
gof, gs, st = run(t, range(1, 4), lambda k: scene(k, IDS), [att("A1.2", "E1.2")])
PP.PK2_ON = False   # PK2 18.11.: the old PK1 hold distance (30 m beyond contact) is checked with PK2 off
t0 = tactician([])
g = run(t0, range(1, 4), lambda k: scene(k, IDS), [att("A1.2", "E1.2")])[0]["A1.2"]
PP.PK2_ON = PK2_KEEP
to = g.get("to") or [0, 0]
check("lone frontal attack: HOLD, move 55 m in front facing the pikes, no engage (PK2 off)",
      g["task"] == "move" and abs(math.hypot(to[0], to[1] - 100) - 55) < 1 and g.get("face") == [0.0, 100.0]
      and not g.get("engage_within_m") and state(t0)["st"] == "HOLD", g)
nof = [x for x in L if x.startswith("PK1: no flanker for E1.2")]
check("no flanker: HOLD stays, one log line, note for Claude, missiles prefer the pikes",
      len(nof) == 1 and "no flanker" in t.notes.get("A1.2", "") and PK.missile_bonus(t, {"id": "E1.2"}) > 0, nof)
ex = X.Executor()
ex.set_plan({"intent": "t", "groups": gs}, st)
o = ex.step(st)
check("executor: the holder gets a move, no attack", o.get("A1.2", ("?",))[0] == "move", o.get("A1.2"))
free = []
for name, mv, grp in (("hoplite target", {}, att("A1.2", "E1.3")),
                      ("side attack", {"A1_2": (90, 100, 0)}, att("A1.2", "E1.2")),
                      ("routing pike", {"routing": ("E1.2",)}, att("A1.2", "E1.2"))):
    t2 = tactician([])
    gf = run(t2, (1, 2), lambda k: scene(k, IDS, **mv), [grp])[0]
    free.append((name, gf["A1.2"] == dict(grp)))
t2 = tactician([], {"A1.1": "general", "A1.6": "line1"})
gf = run(t2, (1, 2), lambda k: scene(k, ["A1.1", "A1.6", "E1.2"]), [att("A1.6", "E1.2")])[0]
free.append(("own better pike", gf["A1.6"] == att("A1.6", "E1.2")))
check("untouched: hoplite target, side attack, routing pike, own better pike", all(f[1] for f in free), free)

# --- 2b. the pikes advance: the holder gives ground, fights only when it cannot; attack dropped and retaken
L = []
t = tactician(L)
give = []
for k in (1, 2, 3):
    gof, gs, st = run(t, (k,), lambda k: scene(k, IDS, A1_2=(0, 64, 0)), [att("A1.2", "E1.2")])
    g = gof["A1.2"]
    wish = PH.want(t, st["by_id"]["A1.2"], g, set(), t.foes(st), st)[0]
    give.append(state(t)["st"] == "HOLD" and g["task"] == "move" and g.get("run") and "A1.2" in t.pk1_free
                and wish == "off")
check("the pikes walk into the holder: it gives ground (runs, pk1_free, PH1 phalanx off), no PIN", all(give), give)
PP.PK2_ON = False   # PK2 18.11.: old PK1 stuck -> PIN, checked with PK2 off (PK2: BACK, test_twai_pk2)
run(t, (4, 5), lambda k: scene(k, IDS, A1_2=(0, 64, 0)), [att("A1.2", "E1.2")])
PP.PK2_ON = PK2_KEEP
cant = [x for x in L if "cannot give ground" in x]
check("gap under 15 m for 3 s: PIN without a flanker, logged once (PK2 off)", state(t)["st"] == "PIN" and len(cant) == 1,
      cant)
L = []
t = tactician(L)
run(t, (1, 2), lambda k: scene(k, IDS), [att("A1.2", "E1.2")])
gof = run(t, (3, 4, 5), lambda k: scene(k, IDS), [{"name": "others", "units": ["A1.2"], "task": "halt"}])[0]
idle = gof["A1.2"]["task"] == "halt" and state(t).get("st") == "HOLD"
run(t, (6,), lambda k: scene(k, IDS), [att("A1.2", "E1.2")])
again = state(t).get("st") == "HOLD" and sum("frontally" in x for x in L) == 1
run(t, range(7, 19), lambda k: scene(k, IDS), [{"name": "others", "units": ["A1.2"], "task": "halt"}])
check("attack dropped and retaken within 10 s: same HOLD, no new log line; released after 10 s",
      idle and again and not state(t), (idle, again, state(t), L))

# --- 3. P turns away, flanker search and the PIN window
t = tactician([])
run(t, (1, 2), lambda k: scene(k, IDS, A1_2=(0, 45, 0)), [att("A1.2", "E1.2")])
gof = run(t, (3,), lambda k: scene(k, IDS, A1_2=(0, 45, 0), E1_2=(0, 100, 90)), [att("A1.2", "E1.2")])[0]
check("HOLD, then the pikes turn away: A1.2 attacks their side", gof["A1.2"]["task"] == "attack" and
      state(t)["st"] == "SIDE", (gof["A1.2"], state(t)))
R = {"A1.1": "general", "A1.2": "line1", "A1.4": "line2", "A1.5": "hammer_left"}
IDS2 = IDS + ["A1.4", "A1.5"]
L = []
t = tactician(L, R)
gof = run(t, (1,), lambda k: scene(k, IDS2), [att("A1.2", "E1.2"), {"name": "Hammer left waits", "units": ["A1.5"],
                                                                       "task": "move", "to": [-250, -60]}])[0]
ok1 = state(t).get("f") == "A1.5" and t.assign.get("A1.5", ("?",))[0] == "E1.2" and gof["A1.5"]["name"].startswith(
    "Hammer") and gof.get("A1.4", {}).get("task") != "attack"
far_hold = state(t)["st"] == "HOLD"
TYPES["A1.5"] = ("Gre_Prodromoi", "cav")   # javelin cavalry as the hammer is recruited too
tj = tactician([], R)
run(tj, (1,), lambda k: scene(k, IDS2), [att("A1.2", "E1.2"), {"name": "Hammer left waits", "units": ["A1.5"],
                                                                "task": "move", "to": [-250, -60]}])
TYPES["A1.5"] = ("Rom_Equites", "cav")
check("waiting hammer (shock or javelin): flank_order forced on the pikes, preferred over free line 2 foot; "
      "far away: no PIN yet", ok1 and state(tj).get("f") == "A1.5" and far_hold, (state(t), state(tj), gof["A1.5"]))
PP.PK2_ON = False   # PK2 18.11.: the old flanker-window PIN, checked with PK2 off (PK2: no PIN, test_twai_pk2)
gof = run(t, (2,), lambda k: scene(k, IDS2, A1_5=(-60, 90, 90), A1_2=(0, 45, 0)), [att("A1.2", "E1.2")])[0]
PP.PK2_ON = PK2_KEEP
check("flanker near: PIN inside the 5 s window, A1.2 attacks (PK2 off)", state(t)["st"] == "PIN" and
      gof["A1.2"]["task"] == "attack" and gof["A1.2"]["target"] == "E1.2", (state(t), gof["A1.2"]))
L = []
t = tactician(L, {"A1.1": "general", "A1.2": "line1", "A1.3": "line1"})
gof = run(t, (1,), lambda k: scene(k, IDS + ["A1.3"]), [att("A1.2", "E1.2"), att("A1.3", "E1.2")])[0]
check("second frontal attacker goes to the flank and is the flanker",
      gof["A1.3"].get("attack_from") == "flank" and state(t).get("f") == "A1.3", (gof["A1.3"], state(t)))

# --- 4. PIN, BACK, SIDE (locked), F leaves
R5 = {"A1.1": "general", "A1.2": "line1", "A1.5": "hammer_left"}
IDS5 = IDS + ["A1.5"]


def pin_scene(k, **mv):
    return scene(k, IDS5, A1_2=mv.get("A1_2", (0, 72, 0)), A1_5=mv.get("A1_5", (-25, 100, 90)),
                 E1_2=mv.get("E1_2", (0, 100, 180)))


PP.PK2_ON = False   # PK2 18.11.: the old PIN -> BACK flow (until "F leaves") is checked with PK2 off
L = []
t = tactician(L, R5)
base = [att("A1.2", "E1.2"), att("A1.5", "E1.2", name="Hammer A1.5")]
run(t, (1,), pin_scene, base)
pinned = state(t)["st"]
gof = run(t, (2, 3, 4), pin_scene, base)[0]
g = gof["A1.2"]
to = g.get("to") or [0, 0]
check("flank hit 2 s: BACK, A1.2 runs 55 m back facing the pikes, in pk1_free (PK2 off)", pinned == "PIN" and
      state(t)["st"] == "BACK" and g["task"] == "move" and g.get("run") and abs(math.hypot(to[0], to[1] - 100) - 55) < 1
      and t.pk1_free == {"A1.2"}, (pinned, state(t), g))
st = pin_scene(4)
st["by_id"]["A1.2"].update(x=0.0, z=85.0)
t.hist["A1.2"] = [(-8, 160), (4, 150)]
back = ("move", 0.0, 45.0, "run", None, None)
ok_free = NR.gate(t, X.Executor(), st, {"A1.2": back}).get("A1.2") == back
t.pk1_free = set()
held = NR.gate(t, X.Executor(), st, {"A1.2": back}).get("A1.2")
t.pk1_free = {"A1.2"}
check("NR1 gate lets the BACK move pass (without pk1_free it would hold)", ok_free and held != back, held)
L2 = list(L)
gof = run(t, range(5, 12), lambda k: pin_scene(k, A1_2=(0, 45, 0), A1_5=(-200, 0, 90)), [att("A1.2", "E1.2")])[0]
PP.PK2_ON = PK2_KEEP
check("F leaves during BACK: A1.2 holds at its back point, no lone re-pin (PK2 off)", state(t)["st"] == "BACK" and
      gof["A1.2"]["task"] == "move" and any("no lone re-pin" in x for x in L[len(L2):]), (state(t), gof["A1.2"]))
gof = run(t, (12,), lambda k: pin_scene(k, A1_2=(0, 45, 0), E1_2=(0, 100, 270)), [att("A1.2", "E1.2")])[0]
check("the pikes turn: LOCKED side attack", state(t)["st"] == "SIDE" and gof["A1.2"]["task"] == "attack", state(t))
gof = run(t, (13,), lambda k: pin_scene(k, A1_2=(0, 45, 0), E1_2=(0, 100, 270)), [att("A1.2", "E1.3")])[0]
kept = gof["A1.2"].get("target") == "E1.2" and gof["A1.2"].get("on_target_lost") == "halt"
gof = run(t, (14,), lambda k: scene(k, IDS5, routing=("E1.2",)), [att("A1.2", "E1.3")])[0]
check("LOCKED survives a retarget, released on rout", kept and gof["A1.2"]["target"] == "E1.3" and not state(t), gof)

# --- 5. Claude's directive, executor side
t = tactician([])
t.directives = {"A1.2": ({"unit": "A1.2", "action": "attack", "target": "E1.2"}, 999, 0)}
gof = run(t, (1,), lambda k: scene(k, IDS), [{"name": "Claude A1.2", "units": ["A1.2"], "task": "attack",
                                               "target": "E1.2", "run": True}])[0]
check("Claude's foot directive on a pike front: HOLD", gof["A1.2"]["task"] == "move" and state(t)["st"] == "HOLD")
est = scene(1, ["A1.2", "A1.5", "E1.2", "E1.3"], A1_2=(0, 65, 0), A1_5=(0, 65, 0))
est.update(pa1_field=True, pk1_fronts={"E1.2"}, pk1_ok=set())
a2, a5, p = est["by_id"]["A1.2"], est["by_id"]["A1.5"], est["by_id"]["E1.2"]
near = dict(a2, z=80.0)
check("may_engage: foot not into a pike front 35 m away, yes at 20 m; cavalry unchanged",
      not PA.may_engage(a2, p, est) and PA.may_engage(near, p, est) and PA.may_engage(a2, est["by_id"]["E1.3"], est))
ex = X.Executor()
ex.set_plan({"intent": "t", "groups": [att("A1.2", "E1.9", on_target_lost="nearest")]}, est)
o = ex.step(est)
tgt = ex.mem.get("A1.2", {}).get("target")
est2 = dict(est, units=[a2, p], by_id={"A1.2": a2, "E1.2": p})
ex2 = X.Executor()
ex2.set_plan({"intent": "t", "groups": [att("A1.2", "E1.9", on_target_lost="nearest")]}, est2)
o2 = ex2.step(est2).get("A1.2")
check("executor nearest retarget skips the pike front for foot, halts when only pike fronts are left",
      tgt == "E1.3" and o2[0] == "halt", (tgt, o.get("A1.2"), o2))

# --- 6. switch off, never raises
PK.PK1_ON = False
t = tactician([])
gs = [att("A1.2", "E1.2")]
gof, out, st = run(t, (1, 2), lambda k: scene(k, IDS), gs)
off_same = out == gs and "pk1_fronts" not in st and PA.may_engage(a2, p, est)
PK.PK1_ON = True
check("switch off: groups identical, no executor data, engage reflex unchanged", off_same, out)
errs = []
for what in ("siege", "hopeless", "bearing"):
    L = []
    t = tactician(L)
    if what == "hopeless":
        t.hopeless = True
    if what == "siege":
        t.battle = {"kind": "siege"}
    mv = {"E1_2": (0, 100, None)} if what == "bearing" else {}
    gof = run(t, (1, 2), lambda k: scene(k, IDS, **mv), [att("A1.2", "E1.2")])[0]
    errs.append((what, any("failed" in x for x in L), gof["A1.2"]["task"]))
check("siege, hopeless, missing bearing never raise", all(not e[1] for e in errs) and errs[1][2] == "attack" and
      errs[2][2] == "attack", errs)

print("%d checks, %d failed" % (len(done), len(fails)))
raise SystemExit(len(fails))
