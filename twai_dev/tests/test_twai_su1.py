"""test_twai_su1.py: SU1, early support, job lock and the general's cover (twai_support.py, hooks in Tactician.step,
general_groups and twai_relief2.choose_foot). Scene of the game 17.11. 21:11:23 to 21:11:58 (positions in metres,
types from twai_units.json). H1 is a stub here. Start: python test_twai_su1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
# REPLY1 pin: E1.1 finishes the 26 men A1.3 next door and joins in 21 s (rule 3b and the hopping scene measure the
# old forecast without that joiner)
__import__("twai_reply").REPLY1_ON = False
import os

import twai_genplus as GNP
import twai_noretreat as NR
import twai_relief2 as R2
import twai_support as SU
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False           # the stub below stands in for tac.h1
import twai_genrescue2 as _G5  # noqa: E402
__import__("twai_flankrule").FL1_ON = __import__("twai_flankrule").FL1B_ON = False   # FL1 22.11.: old walk-round scenes pinned (R-FL1 in test_twai_fl1a/b)
__import__("twai_strikelane").GS1_ON = False   # GS1 23.11.: old rear strike group (strike lanes in test_twai_gs1)
SWITCH = T.SU1_ON         # the regression may run this file with the switch off: the package checks pin it on
T.SU1_ON = True


CHECKS = [0]


def check(name, ok, info=""):
    CHECKS[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "E1.1": ("Gre_Royal_Cav", "cav"),
         "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.3": ("Syr_Greek_Levies", "inf"),
         "E1.4": ("AOR_10_Sicily_Lucanian_Light_Infantry", "ranged"), "A1.6": ("AOR_9_Campanian_Cav", "cav")}
# 21:11:23: A1.3 wrapped by the wider levies E1.3, E1.1 at its left side, javelins from E1.4; A1.5 faces E1.3
BASE = {"A1.1": (66, -134, 75), "A1.2": (36, -17, 150), "A1.3": (-14, -28, 143, 26), "A1.4": (70, -96, 150),
        "A1.5": (2, -1, 75, None, 220.0), "E1.1": (-20, -28, 75), "E1.2": (37, -7, 192),
        "E1.3": (-8, -13, 214, 40), "E1.4": (-62, -5, 132)}


def unit(uid, x, z, men, width=None, bearing=0.0, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": bearing,
         "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
         "width": width, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


def scene(tick, pos=None, kw=None, drop=()):
    pos, kw = dict(BASE, **(pos or {})), kw or {}
    us = [unit(k, *v, **kw.get(k, {})) for k, v in pos.items() if k not in drop]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def __init__(self, scores=None, levels=None, lost=None):
        self.scores, self.levels, self.lost = scores or {}, levels or {}, lost or {}

    def score(self, uid):
        return self.scores.get(uid)

    def level(self, uid):
        return self.levels.get(uid)

    def facts(self, uid):
        return {"lost": self.lost[uid]} if uid in self.lost else {}

    def note(self, uid):
        return ""


def tactician(logs=None, **h1):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (20.0, -60.0), (20.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2", "A1.5": "hammer_left",
               "A1.6": "hammer_right"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1(**h1)
    return t


def tick(t, st, h4=False):
    """One tactician tick of SU1 (and H4 after it, as in Tactician.step): (groups, used)."""
    t.tick = st["tick"]
    t.observe(st)
    foes, used = t.foes(st), set()
    out = SU.groups(t, st, foes, used)
    return out + (R2.groups(t, st, foes, used) if h4 else []), used


def run(t, ticks, fn, h4=False):
    got = None
    for k in ticks:
        st = fn(k)   # GP2 23.11.: one scene object per tick (a second copy made E1.3 its own helper in SU1's gang)
        got = tick(t, st, h4) + (st,)
    return got


def spots(t, st):
    own, foes = t.own(st), t.foes(st)
    touch = {u["id"]: NR.touching(u, foes) for u in own}
    touch.update({e["id"]: NR.touching(e, own) for e in foes})
    return {s["u"]["id"]: s for s in t.__dict__.setdefault("su1", SU.Support())._spots(t, st, foes, own, touch, st["tick"])}


def main(k, pos=None, kw=None):     # A1.3 loses 2 men per s from 165 (143 at k = 11)
    return scene(k, dict({"A1.3": (-14, -28, 165 - 2 * k, 26)}, **(pos or {})), kw)


def hist(t, fn, n=12):
    """Spots after n ticks of history (loss rates need 10 s)."""
    for k in range(n):
        t.observe(fn(k))
    return spots(t, fn(n - 1))


def fl(t, st):
    """A1.3's flankers this tick (the flanker rule alone, without the spot gate)."""
    s, u, foes = t.__dict__.setdefault("su1", SU.Support()), st["by_id"]["A1.3"], t.foes(st)
    return s._flankers(t, u, NR.touching(u, foes), foes, st["tick"])


def by(groups, uid):
    return next((g for g in groups if uid in g["units"]), None)


# ---- spots: sides, wrap, fire, rear
s = hist(tactician(scores={"A1.3": 40}), main)
check("A1.3 (12 s left): E1.1 at its left side, wrapped by the wider levies E1.3 (40 vs 26 m, 214 vs 143 men), javelins of E1.4: "
      "env 3, foe E1.3", "A1.3" in s and s["A1.3"]["env"] == 3 and s["A1.3"]["wrap"]["id"] == "E1.3", s.get("A1.3"))
s = hist(tactician(scores={"A1.3": 82}), lambda k: main(k, {"A1.2": (14, -28, 150), "E1.4": (-62, 120, 132)}))
f = hist(tactician(scores={"A1.3": 82}), lambda k: main(k, {"E1.1": (-60, -60, 75), "E1.3": (-14, -13, 214)}, {"E1.4": {"ammo": 0}}))
check("gate: a neighbour abreast on the overhung side (no wrap), E1.4 out of range: only the side contact E1.1 "
      "(env 1, served); E1.1 gone, E1.3 straight ahead, E1.4 without ammunition: plain frontal fight, no spot (H4)",
      s.get("A1.3", {}).get("wrap", 1) is None and s["A1.3"]["env"] == 1 and "A1.3" not in f, (s.get("A1.3"), f))
s = hist(tactician(scores={"A1.2": 81}), lambda k: main(k, {"E1.1": (36, -38, 75)}))
check("E1.1 behind A1.2 (rear contact, break score 81): env = 1 side + 2 x rear = 3",
      s.get("A1.2", {}).get("env") == 3, s.get("A1.2"))

# ---- time left
t = tactician(scores={"A1.3": 40})
run(t, range(0, 12), main)
slow = t.su1.tleft.get("A1.3")
t = tactician(scores={"A1.3": 40})
for k in range(0, 12):
    t.h1.scores["A1.3"] = 40 + 3 * k
    tick(t, main(k))
fast = t.su1.tleft.get("A1.3")
check("t_left: 2 men/s down to its break line 124 gives about 10 s; a break score rising 3/s to 73 gives about 6 s",
      slow is not None and 8 <= slow <= 12 and fast is not None and 4 <= fast <= 7, (slow, fast))

# ---- early flanker trigger (rule 1): E1.4 runs at A1.2's right flank; A1.2 and A1.3 both fight E1.2
R1 = {"A1.2": (0, 0, 150), "A1.3": (30, 0, 143), "E1.2": (15, 12, 192), "E1.3": (-200, 300, 214),
      "E1.1": (-300, 300, 75), "A1.4": (75, -31, 150, None, 180.0), "A1.5": (58, -78, 75, None, 0.0)}   # A1.4 faces back


def flank(k, vx=-3.0, vz=0.0, x0=98.0, z0=5.0):
    return scene(k, dict(R1, **{"E1.4": (x0 + vx * k, z0 + vz * k, 132)}))


t = tactician()
seen = [(k, bool(fl(t, flank(k)))) for k in range(0, 5) if t.observe(flank(k)) or True]
first = next((k for k, f in seen if f), None)
check("closing 3 m/s at 90 deg off A1.3's front: motion known at tick 2, counted from tick 3 (seen 2 s in a row)",
      first == 3, seen)
quiet = []
for fn in (lambda k: flank(k, 0.0), lambda k: flank(k, 3.0), lambda k: flank(k, -1.0, -2.9, 70.0, 50.0)):
    t = tactician()
    quiet.append(any(fl(t, fn(k)) for k in range(0, 6) if t.observe(fn(k)) or True))
check("no flanker: standing, moving away, or heading 70 deg off the bearing to A1.3", quiet == [False] * 3, quiet)
logs = []
t = tactician(logs)
gs, used, st = run(t, range(0, 6), flank)
g = next((g for g in gs if g["name"].startswith("Relief SU1")), None)
check("rule 1: a third unit steps in while the flanker is still about 60 m out (no contact yet)",
      g is not None and g["target"] == "E1.4" and T.dist(T.pos(st["by_id"]["E1.4"]), (30, 0)) > 25, (gs, logs))
etas = [t.su1._eta(t, st["by_id"][x], st["by_id"]["E1.4"]) for x in ("A1.4", "A1.5")]
check("cavalry preferred for a flanker job: A1.5 rides although foot A1.4 has the shorter eta, log 'intercepts'",
      g is not None and g["units"] == ["A1.5"] and any("A1.5 intercepts" in x for x in logs) and etas[0] < etas[1],
      (logs, etas))

# ---- A1.4 too late for A1.3: the general covers
logs = []
t = tactician(logs, scores={"A1.3": 40})
gs, used, st = run(t, range(0, 12), main)
gen = SU.general_group(t, st, st["by_id"]["A1.1"], t.foes(st))
check("A1.4 needs about 44 s for A1.3 (12 s left): A1.3 flagged late, 'no helper in time ... general covers'",
      "A1.3" in t.su1.late and not by(gs, "A1.4") and any("no helper in time for A1.3" in x for x in logs), (gs, logs))
check("... the general strikes E1.3 from the rear ('General SU1 rear strike', run, halt, cycle False)",
      gen and gen["name"] == "General SU1 rear strike" and gen["target"] == "E1.3" and gen["attack_from"] == "rear"
      and gen["cycle"] is False and gen["on_target_lost"] == "halt", gen)


# ---- free riders A1.6: in time for A1.2 (wrapped by the pikes, under fire, break score 81; the pikes shaken, 80), not for A1.3
def two(k, a16=(95, -35)):
    return scene(k, {"A1.6": a16 + (75,), "A1.3": (-14, -28, 165 - 2 * k, 26), "E1.2": (37, -7, 192, 50)},
                 {"A1.2": {"under_fire": True}})


logs = []
t = tactician(logs, scores={"A1.3": 40, "A1.2": 81, "E1.2": 80})
order = list(hist(tactician(scores={"A1.3": 70, "A1.2": 81, "E1.2": 80}), two))
for k in range(0, 30):     # H4 measures losses over 25 s
    t.h1.scores["A1.3"] = min(85, 40 + 3 * k)
    gs, used = tick(t, two(k), h4=True)
check("urgency: A1.3 (env 3, faster) before A1.2 (env 2)", order[:2] == ["A1.3", "A1.2"], order)
g = by(gs, "A1.6")
check("A1.6 relieves A1.2 against E1.2 (from the rear) while A1.3 is left to the general; line foot and the far "
      "A1.4 are no helpers", g and g["name"] == "Relief SU1 A1.6" and g["target"] == "E1.2"
      and g.get("attack_from") == "rear" and "A1.3" in t.su1.late and set(t.su1.jobs) == {"A1.6"},
      (gs, t.su1.late.keys(), t.su1.jobs))
check("H4 (run after SU1 every tick, A1.3 clearly losing) never takes the locked A1.6, one group for A1.6 only",
      sum("A1.6" in g["units"] for g in gs) == 1 and not any(j["rel"] == "A1.6" for j in t._h4["jobs"].values())
      and any(x.startswith("H4: A1.3 clearly losing") for x in logs), (gs, [x for x in logs if "H4" in x]))
jobs = dict(t.su1.jobs)
for k in range(30, 34):
    tick(t, two(k), h4=True)
check("no preemption: A1.6 keeps its job on E1.2 (t0 unchanged); 'no helper in time for A1.3' logged once",
      t.su1.jobs.get("A1.6", {}).get("t0") == jobs.get("A1.6", {}).get("t0", -1)
      and sum("no helper in time for A1.3" in x for x in logs) == 1, (t.su1.jobs, [x for x in logs if "SU1" in x]))

# ---- the full step: H2b, escort and the spear reflex leave the SU1 group alone
TYPES["E1.6"] = ("Gre_Royal_Cav", "cav")


def full(on):
    T.SU1_ON = on
    t = tactician(scores={"A1.3": 40, "A1.2": 81, "E1.2": 80})
    t.sp = {"opposite": {}, "escort": "A1.6", "focus": [], "hunt": "none", "order": None, "told": set()}
    for k in range(0, 14):
        st = two(k)
        if k >= 12:      # free enemy riders 40 m from A1.6
            st["units"].append(unit("E1.6", 120, -65, 75))
            st["by_id"]["E1.6"] = st["units"][-1]
        t.step(st)
    T.SU1_ON = True
    return [g["name"] for g in t.last_groups if "A1.6" in g["units"]]


on, off = full(True), full(False)
check("full step, free riders 40 m from the escort A1.6: switch off it gets another job, on only 'Relief SU1 A1.6'",
      (on == ["Relief SU1 A1.6"] if not __import__("twai_gangpower").GP2_ON or __import__("twai_cmdhelp").CMD5A_ON
       else len(on) == 1 and on[0].startswith("Cav group A1.6"))   # GP2: CMD4 took A1.6 (2.11); CMD5a: on SU1 loan
      and off and not off[0].startswith("Relief SU1"), (on, off))

# ---- spot routs, adoption, release rules
t = tactician(scores={"A1.3": 40, "A1.2": 81, "E1.2": 80})
run(t, range(0, 12), two)
tick(t, scene(12, {"A1.6": (60, -20, 75), "E1.2": (37, -7, 192, 50)}, {"A1.2": {"routing": True}}))
kept = "A1.6" in t.su1.jobs
tick(t, scene(13, {"A1.6": (95, -35, 75), "E1.2": (37, -7, 192, 50)}, {"A1.2": {"routing": True}}))
check("A1.2 routs: A1.6 (26 m from E1.2) keeps fighting it; at 64 m the job ends", kept and "A1.6" not in t.su1.jobs,
      t.su1.jobs)
logs = []
t = tactician(logs, scores={"A1.3": 40})
tick(t, main(0))
t._h4 = {"pair": {}, "jobs": {"A1.3": {"rel": "A1.4", "foe": "E1.3", "t0": 0, "cav": False}}, "rest": {}, "over": {},
         "said": set()}
gs, used = tick(t, scene(1, kw={"A1.3": {"routing": True}}))
check("H4 relief of A1.3 by A1.4 and A1.3 routs: SU1 adopts A1.4 on E1.3 ('keeps fighting')",
      t.su1.jobs.get("A1.4", {}).get("kind") == "adopt" and by(gs, "A1.4") and by(gs, "A1.4")["target"] == "E1.3"
      and any("A1.4 keeps fighting E1.3" in x for x in logs), (t.su1.jobs, logs))
ends = []
for how in ("rout", "level", "directive", "idle"):
    logs = []
    t = tactician(logs, scores={"A1.3": 40, "A1.2": 81, "E1.2": 80})
    run(t, range(0, 12), two)
    kw = {"E1.2": {"routing": True}} if how == "rout" else {}
    if how == "level":
        t.h1.levels["A1.6"] = 4
    if how == "directive":
        t.directives["A1.6"] = ({"unit": "A1.6", "action": "hold"}, 999, 3)
    if how == "idle":
        t.su1.jobs["A1.6"]["seen"] = -100
    tick(t, scene(12, {"A1.6": (95, -35, 75), "E1.2": (37, -7, 192, 50)}, kw))
    ends.append(any(x.startswith("SU1: A1.6 ends its job") for x in logs))   # it may get a new job at once
check("job ends: foe routs, helper H1 level 4, a Claude directive, 90 s without contact", ends == [True] * 4, ends)
t = tactician()
run(t, range(0, 6), flank)
hid = next(iter(t.su1.jobs), None)
calm = []
for k in range(6, 20):
    tick(t, scene(k, dict(R1, **{"E1.4": (300, 5, 132)})))
    calm.append(hid in t.su1.jobs)
check("flanker job ends 8 s after the flanker stops closing beyond 1.3 x its radius", hid and calm[0] and not calm[-1]
      and calm.index(False) >= 7, (hid, calm))

# ---- the general: rule 3b and the no-go cases
import twai_genradius as GR  # noqa: E402
SW_GN2 = GR.GN2_ON
# old GN1/SU1 reach, GN2 (owner 21.11.) limits it
GR.GN2_ON = False
logs = []
t = tactician(logs, scores={"A1.3": 40})
b3 = {"E1.4": (-2, 14, 132)}     # E1.4 in A1.5's rear (A1.5 faces E1.3)
st = run(t, range(0, 4), lambda k: scene(k, b3))[2]
gen = SU.general_group(t, st, st["by_id"]["A1.1"], t.foes(st))
check("rule 3b: E1.4 and E1.3 on own cavalry A1.5: the general strikes E1.4 (no spears) in the rear, cycle False",
      gen and gen["target"] == "E1.4" and gen["attack_from"] == "rear" and gen["cycle"] is False
      and any("general strikes E1.4 in the rear (A1.5 flanked)" in x for x in logs), (gen, logs))
free = {"A1.5": (60, 60, 75, None, 220.0)}     # A1.5 out of contact
hops = []
for k, pos in ((5, free), (19, free), (25, b3), (50, b3)):   # the strike started at tick 3
    tick(t, scene(k, pos))
    hops.append(bool(SU.general_group(t, scene(k, pos), scene(k, pos)["by_id"]["A1.1"], t.foes(scene(k, pos)))))
check("no hopping: A1.5 free after 2 s keeps the strike, after 16 s it ends; 30 s rest, then a new one",
      hops == [True, False, False, True], hops)
GR.GN2_ON = SW_GN2
nogo = []
for how in ("men", "withdraw", "endgame", "melee"):
    t = tactician(scores={"A1.3": 40}, lost={"A1.1": 0.55} if how == "men" else None)
    pos = dict(b3, **({"E1.2": (66, -120, 192)} if how == "melee" else {}))
    st = run(t, range(0, 4), lambda k: scene(k, pos))[2]
    t.update_endgame = lambda *a: None
    if how == "withdraw":
        t.general_withdraw = lambda *a: {"name": "Withdraw A1.1", "units": ["A1.1"], "task": "withdraw"}
    if how == "endgame":
        t.endgame, t.endgame_group = True, lambda *a: {"name": "General endgame", "units": ["A1.1"], "task": "halt"}
    gg = t.general_groups(st, t.foes(st), t.with_role(st, "line1"), t.anchor, *t.axes(), set())
    nogo.append(not any(g["name"] == "General SU1 rear strike" for g in gg))
check("the general does not strike at 45 % men, in withdraw, in endgame or in melee with another enemy",
      nogo == [True] * 4, nogo)

# ---- late_cost, switch off, robustness
t = tactician(scores={"A1.3": 40})
st = run(t, range(0, 12), main)[2]
b = st["by_id"]
lc = [t.su1.late_cost(t, b["A1.4"], b["A1.3"], b["E1.3"], 5.0), t.su1.late_cost(t, b["A1.4"], b["A1.3"], b["E1.3"], 30.0)]
t.su1.free = [dict(b["E1.4"], x=30.0, z=-60.0)]
lc.append(t.su1.late_cost(t, b["A1.4"], b["A1.3"], b["E1.3"], 30.0))
T.SU1_ON = False
lc.append(t.su1.late_cost(t, b["A1.4"], b["A1.3"], b["E1.3"], 30.0))
check("late_cost: 0 in time, +100 late, +200 late with a blocked lane, 0 with the switch off", lc == [0, 100, 200, 0], lc)
t = tactician(scores={"A1.3": 40})
WG3, _G5.SP3_WING_ON = _G5.SP3_WING_ON, False   # SP3b (22.11.): the wing guard would take A1.4 against the riders
GN1, GNP.GN1_ON = GNP.GN1_ON, False   # GN1 (18.11.): with GN1 the general joins A1.5 on E1.1 here (no H2b need)
for k in range(0, 12):
    t.step(main(k))
GNP.GN1_ON = GN1
_G5.SP3_WING_ON = WG3
check("switch off: no SU1 group, no tac.su1, A1.4 gets its old job (H2b flank fill, as in the game)",
      not any("SU1" in g["name"] for g in t.last_groups) and "su1" not in t.__dict__
      and by(t.last_groups, "A1.4")["name"].startswith("H2b"), [g["name"] for g in t.last_groups])
T.SU1_ON = True
logs = []
t = tactician(logs)
t.h1 = None
for k in range(0, 6):
    st = scene(k, {"A1.3": (-14, -28, 165 - 2 * k), "E1.3": (-8, -13, 214)}, {"A1.3": {"bearing": None}})
    tick(t, st)
    SU.general_group(t, st, st["by_id"]["A1.1"], t.foes(st))
check("missing width, bearing and tac.h1: no error", not any("SU1: error" in x for x in logs), logs)

# ---- fix 18.11. (owner): a holder off a pike front without contact is a helper (last resort); sieges unchanged
PTX = __import__("twai_plantask")
PTC = __import__("twai_plancheck")
OFF = ("A1.3", "A1.5", "E1.1", "E1.3", "E1.4")


def pool(t, st):
    t.tick = st["tick"]
    t.observe(st)
    own, foes = t.own(st), t.foes(st)
    touch = {u["id"]: NR.touching(u, foes) for u in own}
    return {v["id"] for v in SU.Support()._pool(t, st, foes, own, set(), touch, st["tick"])}


hs = scene(500, {"A1.2": (37, 48, 150, None, 180.0)}, drop=OFF)   # line1 A1.2 55 m in front of the pike E1.2
hc = scene(501, {"A1.2": (37, 15, 150, None, 180.0)}, drop=OFF)   # the same unit in contact (22 m)
t = tactician()
p0 = pool(t, hs)
t._pk1 = {"P": {"E1.2": {"a": "A1.2", "st": "HOLD"}}, "said": set(), "tick": None}
p1, cost, pc = pool(t, hs), PTX.spare_cost(t, hs, "A1.2"), pool(t, hc)
t.battle = {"kind": "siege", "ai": "defender"}
ps = pool(t, hs)
t2 = tactician()
PTC.take(t2, {"intent": "x", "tasks": [{"unit": "A1.2", "action": "hold_off", "target": "E1.2"}]}, hs)
p2 = pool(t2, hs)
check("fix 18.11.: a line1 PK1 holder or PT1 hold_off unit 55 m off the pike front is an SU1 helper at +1000 cost; "
      "not without the hold, not in contact, not in a siege (unchanged)", "A1.2" not in p0 and "A1.2" in p1
      and cost == PTX.PT1_SPARE_COST and "A1.2" not in pc and "A1.2" not in ps and "A1.2" in p2, (p0, p1, cost, pc, ps, p2))

T.SU1_ON = SWITCH
print("%d checks, %d failed" % (CHECKS[0], len(fails)))
raise SystemExit(len(fails))
