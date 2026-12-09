"""test_twai_h4.py - H4: relieve clearly losing foot (twai_relief2.py, switch RELIEF2_ON in twai_tactics.py).
Synthetic scene (metres, bearing 0 = facing +z): own Hastati A1.3 at (0, 0) in melee with Principes E1.4 at (0, 15);
line 1 neighbour A1.4 at (40, 0), line 2 Principes A1.7 at (0, -40), reserve Principes A1.9 at (20, -60), far line 2
A1.8 at (0, -400), cavalry Equites A1.12 (hammer_left) at (60, -20). Types and speeds from twai_units.json.
Losses by hand in tac.hist (two entries 30 s apart). The NR1 gate (twai_noretreat.gate) runs on the same ticks.
Start: python test_twai_h4.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_exec as X
import twai_giveup as GU
import twai_noretreat as NR
import twai_relief2 as R2
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.RELIEF2_ON = True          # this test sets the switch itself (default off)
T.NORETREAT_ON = True
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.3": "Rom_Hastati", "A1.4": "Rom_Hastati", "A1.7": "Rom_Principes", "A1.8": "Rom_Principes",
         "A1.9": "Rom_Principes", "A1.10": "Rom_Principes", "A1.12": "Rom_Equites",
         "E1.4": "Rom_Principes_Early_Allied", "E1.5": "Rom_Principes_Early_Allied"}
ROLES = {"A1.3": "line1", "A1.4": "line1", "A1.7": "line2", "A1.8": "line2", "A1.9": "reserve", "A1.10": "line2",
         "A1.12": "hammer_left"}
POS = {"A1.3": (0, 0, 80), "A1.4": (40, 0, 150), "A1.7": (0, -40, 150), "A1.8": (0, -400, 150),
       "A1.9": (20, -60, 150), "A1.12": (60, -20, 90), "E1.4": (0, 15, 140)}


def unit(uid, x, z, men):
    kind = "cav" if T.is_cav(DB.role_of({"type": TYPES[uid]})) else "inf"
    return {"id": uid, "side": uid[0], "type": TYPES[uid], "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": False, "width": None, "hidden": False, "under_fire": False,
            "range": None, "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, drop=(), extra=None):
    pos = dict(POS)
    pos.update(extra or {})
    us = [unit(k, *v) for k, v in pos.items() if k not in drop]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}}


def tactician(logs, min_reserve=0, fat=None):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.plan, t.roles = "engage", {"min_reserve": min_reserve}, dict(ROLES)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), (0.0, 0.0)
    t.init_men = {k: 120 if k == "A1.3" else v[2] for k, v in POS.items()}
    t.fatigue.level = lambda uid, default=None: (fat or {}).get(uid, default)
    return t


def hurt(t, st, own_lost=20, foe_lost=2):
    """Losses in the last 30 s: own loser A1.3 and its enemy E1.4."""
    now = st["tick"]
    for uid, lost in (("A1.3", own_lost), ("E1.4", foe_lost)):
        m = st["by_id"][uid]["men"]
        t.hist[uid] = [(now - 30, m + lost), (now, m)]


def run(t, st):
    used = set()
    return R2.groups(t, st, [u for u in st["units"] if u["side"] == "E"], used), used


def start(logs, ticks=(100, 101, 102, 103), **kw):
    t = tactician(logs, **kw.pop("tac", {}))
    out = None
    for k in ticks:
        st = scene(k, **kw)
        hurt(t, st)
        out = run(t, st)
    return t, out


# --- clearly losing: positive and negative
logs = []
t = tactician(logs, fat={"A1.3": 3.0})
st = scene(100)
hurt(t, st)
bad, s, f = R2.losing(t, st["by_id"]["A1.3"], [st["by_id"]["E1.4"]], 100)
check("L1 20 vs 2 men lost, 80 vs 140 men, tired 3: clearly losing", bad and s >= R2.R2_SCORE, (s, f))
# STR1b 09.12.: stats measure (owner): men is the ratio_power ratio (tired hastati against principes 0.39; head count 0.57)
check("L1 facts: losses 48 vs 3 %/min, men ratio from ratio_power", round(f["own"]) == 48 and round(f["foe"]) == 3
      and abs(f["men"] - R2.STR1M.ratio_power(t, st["by_id"]["A1.3"]) / R2.STR1M.ratio_power(t, st["by_id"]["E1.4"])) < 0.01, f)
hurt(t, st, own_lost=20, foe_lost=20)
bad, s, f = R2.losing(t, st["by_id"]["A1.3"], [st["by_id"]["E1.4"]], 100)
check("L2 even trade (20 vs 20 men lost): not clearly losing", not bad, (s, f))
hurt(t, st, own_lost=0, foe_lost=9)
bad, s, f = R2.losing(t, st["by_id"]["A1.3"], [st["by_id"]["E1.4"]], 100)
check("L3 winning unit (0 vs 9, session 20261111_182324 A1.6): not losing", not bad, (s, f))

# --- hold time, reliever choice
logs = []
t, (g, used) = start(logs, ticks=(100, 101))
check("C1 losing for 1 s only: no relief yet", not t._h4["jobs"] and not g, (t._h4, g))
logs = []
t, (g, used) = start(logs)
job = t._h4["jobs"].get("A1.3")
check("C2 after 3 s with min_reserve 0: the reserve A1.9 relieves (RS1 preferred)", job and job["rel"] == "A1.9", job)
check("C2 group: A1.9 attacks E1.4 and is used", g and g[0]["units"] == ["A1.9"] and g[0]["target"] == "E1.4"
      and "A1.9" in used, (g, used))
check("C2 log line", any(x.startswith("H4: A1.3 clearly losing vs E1.4 (score ") and x.endswith(": A1.9 relieves")
                         for x in logs), logs)
logs = []
t, _ = start(logs, tac={"min_reserve": 1})
check("C3 min_reserve 1 with one reserve unit: the reserve stays, line 2 A1.7 relieves",
      t._h4["jobs"].get("A1.3", {}).get("rel") == "A1.7", t._h4["jobs"])
logs = []
t, _ = start(logs, drop=("A1.9",), extra={"A1.10": (10, -50, 150)}, tac={"fat": {"A1.7": 2.0}})
check("C4 fresh A1.10 preferred over the winded A1.7 (nearer)", t._h4["jobs"].get("A1.3", {}).get("rel") == "A1.10",
      t._h4["jobs"])
logs = []
t, _ = start(logs, drop=("A1.9", "A1.10"), tac={"fat": {"A1.7": 3.0}})
t2, _ = start([], drop=("A1.9", "A1.10"), extra={"A1.7": (0, -40, 60)})     # 60 of 150 men: worn down
check("C5 a tired (3) or worn-down (60 of 150 men) reliever is not taken",
      t._h4["jobs"].get("A1.3", {}).get("rel") != "A1.7" and t2._h4["jobs"].get("A1.3", {}).get("rel") != "A1.7",
      (t._h4["jobs"], t2._h4["jobs"]))
logs = []
t, _ = start(logs, drop=("A1.7", "A1.9", "A1.12"))
check("C6 only line 1 A1.4 (40 m) and far A1.8 (400 m) free: no relief (key line unit, too far)",
      not t._h4["jobs"] and any(x.endswith(": no reliever free") for x in logs), (t._h4["jobs"], logs))
logs = []
t, _ = start(logs, ticks=(100, 101, 102, 103, 104, 105))
check("C7 one start line per relief (no second job while the first runs)",
      len([x for x in logs if x.startswith("H4: A1.3 clearly losing")]) == 1, logs)

# --- hand-over with the NR1 gate on the same ticks
logs = []
t = tactician(logs)
ex = X.Executor()
gated = {}
back = None
for k in range(100, 112):
    near = {"A1.9": (5, 25, 150)} if k >= 104 else {}
    st = scene(k, extra=near)
    hurt(t, st)
    run(t, st)
    back = back or ("move", 0.0, -40.0, "run", None, None)
    o = NR.gate(t, ex, st, {"A1.3": back})
    gated[k] = o["A1.3"][0]
    if "A1.3" in t.retreating:
        break
check("H1 before the reliever's 3 s of contact (ticks 100-106): A1.3 is gated and stays",
      all(gated.get(k) == "attack" for k in range(100, 107)), gated)
check("H2 hand-over at tick 107 (3 s contact): A1.3 pulls back (old retreat) and the gate releases it",
      t.retreating.get("A1.3") == 107 and gated.get(107) == "move", (t.retreating, gated))
check("H3 log: handed over after 3 s, falls back to a point",
      any(x.startswith("H4: A1.3 handed over to A1.9 after 3 s, falls back to (") for x in logs), logs)
check("H4 the reliever takes the line 1 slot and the pairing", t.roles.get("A1.9") == "line1"
      and t.assign.get("A1.9", (None,))[0] == "E1.4" and "A1.3" not in t._h4["jobs"], (t.roles, t.assign))
st = scene(130, extra={"A1.3": (0, -60, 80), "A1.9": (5, 25, 150)}, drop=("A1.7", "A1.10"))
t.roles["A1.3"], t.roles["A1.4"] = "line2", "line1"
t.retreating.pop("A1.3", None)
t.hist["A1.4"] = [(100, 160), (130, 140)]
st["by_id"]["A1.4"].update(x=0.0, z=30.0, men=90)            # A1.4 now loses against E1.4
st["by_id"]["E1.4"].update(x=0.0, z=40.0)
free = [v["id"] for v in R2._free(t, st, [st["by_id"]["E1.4"]], t._h4, set(), R2.FOOT_FROM, R2.FOOT_ROLES, 130)]
st["tick"] = 160
free2 = [v["id"] for v in R2._free(t, st, [st["by_id"]["E1.4"]], t._h4, set(), R2.FOOT_FROM, R2.FOOT_ROLES, 160)]
check("H5 the relieved A1.3 rests (no reliever 23 s later), back as a fresh reliever after 45 s",
      "A1.3" not in free and "A1.3" in free2, (free, free2, t._h4["rest"]))

# --- cavalry flank relief
logs = []
t, (g, used) = start(logs, drop=("A1.7", "A1.9"))
job = t._h4["jobs"].get("A1.3") or {}
check("K1 no foot free, rear of E1.4 open: cavalry A1.12 charges its rear", job.get("rel") == "A1.12" and job.get("cav")
      and g and g[0].get("attack_from") == "rear", (job, g))
for k in range(104, 120):
    st = scene(k, drop=("A1.7", "A1.9"), extra={"A1.12": (0, 30, 90)})
    hurt(t, st)
    run(t, st)
check("K2 the losing unit stays (no pull back) while the cavalry fights", "A1.3" not in t.retreating, t.retreating)
logs = []
t, _ = start(logs, drop=("A1.7", "A1.9"), extra={"E1.5": (0, 50, 140)})
check("K3 another enemy behind E1.4: no cavalry charge", not t._h4["jobs"], t._h4["jobs"])

# --- hold profile, hopeless, switch
old = GU.hold_profile
GU.hold_profile = lambda tac: True
logs = []
t, _ = start(logs)
GU.hold_profile = old
check("P1 hold profile (GU1): relief still runs (the pull back stays on the field)", "A1.3" in t._h4["jobs"],
      t._h4["jobs"])
logs = []
t = tactician(logs)
t.hopeless = True
for k in (100, 101, 102, 103):
    st = scene(k)
    hurt(t, st)
    g, _ = run(t, st)
check("P2 hopeless battle: no relief (the withdraw rules decide)", not g and not t._h4["jobs"], g)


def step_lines(on):
    """One real Tactician.step on the tactics test scene: which line 1 the old handle_relief gets."""
    import test_twai_tactics as TT
    T.RELIEF2_ON = on
    tac = T.Tactician(DB, log=lambda s: None)
    sim, seen = TT.Sim(DB), []
    orig = tac.handle_relief
    tac.handle_relief = lambda st, l1, l2, foes: (seen.append([R2.is_foot(tac, u) for u in l1]),
                                                  orig(st, l1, l2, foes))
    ex = X.Executor()
    for _ in range(3):
        st = sim.state()
        plan, _ = tac.step(st, ex.status)
        if plan:
            ex.set_plan(plan, st)
        sim.step(ex.step(st))
    T.RELIEF2_ON = True
    return tac, seen


tac, seen = step_lines(False)
check("S1 switch off: the old relief gets the whole line 1 (foot too), H4 never runs",
      any(any(s) for s in seen) and getattr(tac, "_h4", None) is None, seen)
tac, seen = step_lines(True)
check("S2 switch on: the old relief gets no foot, H4 runs without error",
      seen and not any(any(s) for s in seen) and getattr(tac, "_h4", None) is not None
      and not tac.__dict__.get("h4_broken"), seen)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
