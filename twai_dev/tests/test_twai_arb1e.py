"""test_twai_arb1e.py - ARB1e: the SV1 evade writes its claim in the registry and yields only to an exit or emergency
claim of another module (twai_skirmevade.py switch SV1_ARB_ON, registry twai_arbclaim.py). Scene of test_twai_sv1.py
(replay 20261119_002450: the javelin riders A1.5, the player's general E1.1 riding at them). Claims of other modules
are written by hand (GE1, WF1 exit, H2, F5, PT1, F3). Start: python twai_dev\\tests\\test_twai_arb1e.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_arbclaim as ACL
import twai_skirmevade as SV
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON = False
T.F5_ON = True
__import__("twai_skirmintent").SV2_CAV_RING = False   # as test_twai_sv1: SV1's own forecast rules
DEFAULT = (SV.SV1_ARB_ON, SV.SV1_ARB_CLS)
SV.SV1_ARB_ON, ACL.ARB1_ON = True, True
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.3": ("Rom_Principes_Early_Allied", "inf"),
         "A1.4": ("Rom_Hastati_Early_Allied", "inf"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "E1.1": ("Gre_Royal_Cav", "cav")}


def unit(uid, x, z, men=100, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
         "men": men, "routing": False, "moving": True, "visible": True, "ammo": None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (5.0, -100.0), (0.0, 255.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.3": "line1", "A1.4": "line2", "A1.5": "hammer_right"}
    t.phase, t.phase_since = "advance", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "caps": {"skirmish", "fire"}, "pa1_field": True}


WAIT = {"name": "Hammer right waits", "units": ["A1.5"], "task": "move", "to": [96.0, -130.0], "shape": "line",
        "face": [96.0, 170.0], "run": False, "engage_within_m": 60}
LINE = {"name": "Line", "units": ["A1.3"], "task": "halt"}
E11, FAR = (57.0, 129.0), (100.0, 230.0)


def towards(e_now, target, speed, secs):
    dx, dz = target[0] - e_now[0], target[1] - e_now[1]
    n = (dx * dx + dz * dz) ** 0.5
    return [(s, e_now[0] - dx / n * speed * s, e_now[1] - dz / n * speed * s) for s in range(secs, -1, -1)]


def units(e=E11):
    return [unit("A1.5", 6, 103, men=55, ammo=202.0), unit("E1.1", *e, men=75), unit("A1.1", 52, -192, 75),
            unit("A1.3", 16, -117, 150, ammo=150.0), unit("A1.4", 55, -155, 150, ammo=150.0)]


def step(t, tick, us, groups, charge=True):
    st = scene(tick, us)
    t.tick, t.notes = tick, {}
    e = st["by_id"]["E1.1"]
    t.poshist["E1.1"] = [(tick - a, x, z) for a, x, z in (towards((e["x"], e["z"]), (6, 103), 8.0, 3) if charge
                                                          else [(3, e["x"], e["z"]), (0, e["x"], e["z"])])]
    gs = copy.deepcopy(groups)
    SV.apply(t, st, gs, t.foes(st))
    return {x: g for g in gs for x in g["units"]}, gs


def evading(g):
    return str((g.get("A1.5") or {}).get("name")).startswith("Escape SV1")


check("switches on by default: SV1_ARB_ON, evade claim class safety", DEFAULT == (True, "safety"), DEFAULT)

# --- 1. claim written and refreshed
logs = []
tac = tactician(logs)
g, _ = step(tac, 100, units(), [WAIT, LINE])
c = ACL.claim_of(tac, "A1.5", 100) or {}
check("evade from the charging general: Escape SV1 group as before", evading(g), g.get("A1.5"))
check("claim written: src safety, class safety, prio 60, why 'SV1 evades E1.1'",
      (c.get("src"), c.get("cls"), c.get("prio"), c.get("why")) == ("safety", "safety", 60, "SV1 evades E1.1"), c)
g, _ = step(tac, 101, units(), [WAIT, LINE])
c = ACL.claim_of(tac, "A1.5", 101) or {}
check("kept evade: claim refreshed (seen 101, since 100)", evading(g) and c.get("seen") == 101 and c.get("since") == 100, c)
check("an H2 take asks may_take and is refused while the rider evades (shape 50 < safety 60)",
      not ACL.may_take(tac, "A1.5", "H2", 101), ACL.claim_of(tac, "A1.5"))
check("an emergency (GE1) still may take the evading rider", ACL.may_take(tac, "A1.5", "GE1", 101))
check("no claim for units SV1 does not move (line A1.3)", ACL.claim_of(tac, "A1.3") is None)

# --- 2. claim released when the evade ends (no threat for SV1_CALM_S after SV1_MIN_S)
for k in range(102, 109):
    g, _ = step(tac, k, units(FAR), [WAIT, LINE], charge=False)
check("evade over: back to the wait move, claim released",
      not evading(g) and "A1.5" not in tac._sv1["ev"] and ACL.claim_of(tac, "A1.5") is None,
      (g.get("A1.5"), ACL.claim_of(tac, "A1.5"), [x for x in logs if "SV1" in x][-3:]))

# --- 3. higher claims block
logs = []
tac = tactician(logs)
ACL.write(tac, "A1.5", "GE1", "General GE1 help", 99)
g, _ = step(tac, 100, units(), [WAIT, LINE])
check("GE1 emergency claim (90): no evade, the group stays", not evading(g) and g["A1.5"]["name"] == WAIT["name"],
      g.get("A1.5"))
check("refusal logged 'ARB1: A1.5 GE1 -> SV1 refused'", any(x.startswith("ARB1: A1.5 GE1 -> SV1 refused") for x in logs),
      logs)
check("the GE1 claim stays untouched", (ACL.claim_of(tac, "A1.5") or {}).get("src") == "GE1", ACL.claim_of(tac, "A1.5"))
tac = tactician([])
ACL.write(tac, "A1.5", "exit", "Withdraw WF1", 99)
g, _ = step(tac, 100, units(), [WAIT, LINE])
check("exit claim (100): no evade", not evading(g), g.get("A1.5"))

# --- 4. lower and other higher claims are overridden
res = {}
for src in ("H2", "F3", "F5", "PT1", "directive"):
    lg = []
    tac = tactician(lg)
    ACL.write(tac, "A1.5", src, "%s job" % src, 99)
    g, _ = step(tac, 100, units(), [WAIT, LINE])
    res[src] = (evading(g), (ACL.claim_of(tac, "A1.5") or {}).get("why"), any("-> SV1 overridden" in x for x in lg))
check("shape claims H2 and F3 (50) are overridden: evade, claim now SV1's",
      res["H2"][:2] == (True, "SV1 evades E1.1") and res["F3"][:2] == (True, "SV1 evades E1.1"), res)
check("cycle claim F5 (40) overridden without a note", res["F5"] == (True, "SV1 evades E1.1", False), res)
check("plan task PT1 (70) and Claude directive (80): evade anyway, noted 'ARB1: ... -> SV1 overridden'",
      res["PT1"] == (True, "SV1 evades E1.1", True) and res["directive"] == (True, "SV1 evades E1.1", True), res)

# --- 5. an emergency claim arrives mid-evade
logs = []
tac = tactician(logs)
step(tac, 100, units(), [WAIT, LINE])
ACL.write(tac, "A1.5", "GE1", "General GE1 help", 101)
g, _ = step(tac, 101, units(), [WAIT, LINE])
check("GE1 takes the rider mid-evade: the evade ends ('taken by a higher claim'), GE1's claim stays",
      not evading(g) and "A1.5" not in tac._sv1["ev"] and (ACL.claim_of(tac, "A1.5") or {}).get("src") == "GE1"
      and any("taken by a higher claim" in x for x in logs), (g.get("A1.5"), logs))

# --- 6. other modules' claims survive SV1's per-unit _end
tac = tactician([])
ACL.write(tac, "A1.3", "H2", "H2 A1.3", 100)
step(tac, 100, units(), [WAIT, LINE])
check("an H2 claim of a non-rider (A1.3) stays after the SV1 pass", (ACL.claim_of(tac, "A1.3") or {}).get("src") == "H2")


# --- 7. switch off, ARB1 off, siege
def run(sv_on, arb_on, ge1=False, siege=False):
    SV.SV1_ARB_ON, ACL.ARB1_ON = sv_on, arb_on
    try:
        lg = []
        t = tactician(lg)
        if siege:
            t.siege_def = lambda: True
        if ge1:
            ACL.registry(t)["A1.5"] = {"src": "GE1", "cls": "emergency", "prio": 90, "why": "x", "since": 99,
                                      "until": 200, "seen": 99}
        _g, gs = step(t, 100, units(), [WAIT, LINE])
        return gs, dict(t.__dict__.get("arb") or {}), [x for x in lg if x.startswith("SV1")]
    finally:
        SV.SV1_ARB_ON, ACL.ARB1_ON = True, True


on, off = run(True, True), run(False, True)
check("switch off: same groups and SV1 log lines as on (no claim conflict), no claim written",
      on[0] == off[0] and on[2] == off[2] and off[1] == {}, (on, off))
off_ge = run(False, True, ge1=True)
check("switch off with a GE1 claim: evades as before 19.11. (SV1 last writer), GE1 claim untouched",
      evading({x: g for g in off_ge[0] for x in g["units"]}) and off_ge[1]["A1.5"]["src"] == "GE1", off_ge)
arb_off = run(True, False, ge1=True)
check("ARB1_ON off: no gate (evade), no claim written",
      evading({x: g for g in arb_off[0] for x in g["units"]}) and arb_off[1]["A1.5"]["src"] == "GE1", arb_off)
sg = run(True, True, ge1=True, siege=True)
check("siege: no gate, no claim (twai_arbclaim field gate)",
      evading({x: g for g in sg[0] for x in g["units"]}) and sg[1]["A1.5"]["src"] == "GE1", sg)

# --- 8. robustness: a broken registry never stops the evade
tac = tactician([])
tac.arb = "broken"
g, _ = step(tac, 100, units(), [WAIT, LINE])
check("broken registry: the evade still goes out, no raise", evading(g), g.get("A1.5"))

print("%d checks, %d failed%s" % (count[0], len(fails), (": " + "; ".join(fails)) if fails else ""))
raise SystemExit(len(fails))
