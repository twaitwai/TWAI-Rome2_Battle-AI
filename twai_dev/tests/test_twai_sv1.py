"""test_twai_sv1.py - SV1: missile cavalry with ammunition always skirmishes and evades in time (twai_skirmevade.py,
hooks in Tactician.step, twai_skirmcav, twai_cavcycle._cav, twai_disengage._run). Replay of session 20261119_002450
(00:29:20 to 00:29:42): the javelin riders A1.5 (Equites Campaniae) after their plan task broke, the player's general
E1.1 (Molosson Agema) riding at them. Synthetic states (positions in metres, types from twai_units.json).
Start: python twai_dev/tests/test_twai_sv1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os
import types

import twai_cavcycle as CC
import twai_disengage as DG
import twai_exec as X
import twai_skirmevade as SV
import twai_tactics as T
__import__("twai_gen4").GEN4_ON = False   # GEN4 F5 (27.11.) evades any faster rider within 120 m: SV1's own
#   closing rules are checked here, GEN4 in test_twai_gen4.py

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON = False          # the stub below stands in for tac.h1
T.F5_ON = True
__import__("twai_skirmintent").SV2_CAV_RING = False   # SV1's own forecast rules here; the SV2 fix 19.11.
#                                                       cavalry ring is tested in test_twai_md1.py
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.3": ("Rom_Principes_Early_Allied", "inf"),
         "A1.4": ("Rom_Hastati_Early_Allied", "inf"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.3": ("GAR_Gre_Armed_Citizens", "inf")}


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


def scene(tick, us, phase="battle"):
    return {"tick": tick, "phase": phase, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "caps": {"skirmish", "fire"}, "pa1_field": True}


def rider(x=6, z=103, ammo=202.0, men=55):
    return unit("A1.5", x, z, men=men, ammo=ammo)


def own_rest():
    return [unit("A1.1", 52, -192, 75), unit("A1.3", 16, -117, 150, ammo=150.0), unit("A1.4", 55, -155, 150, ammo=150.0)]


WAIT = {"name": "Hammer right waits", "units": ["A1.5"], "task": "move", "to": [96.0, -130.0], "shape": "line",
        "face": [96.0, 170.0], "run": False, "engage_within_m": 60}


def towards(e_now, target, speed, secs):
    """Position history of an enemy that rides at target with speed m/s: [(dt ago, x, z)]."""
    dx, dz = target[0] - e_now[0], target[1] - e_now[1]
    n = (dx * dx + dz * dz) ** 0.5
    return [(s, e_now[0] - dx / n * speed * s, e_now[1] - dz / n * speed * s) for s in range(secs, -1, -1)]


def step(t, tick, us, groups, hist=None, phase="battle"):
    """One SV1 pass on a copy of groups. hist: {id: [(dt ago, x, z)]}. Returns (st, {uid: group}, groups)."""
    st = scene(tick, us, phase)
    t.tick, t.notes = tick, {}
    for uid, h in (hist or {}).items():
        t.poshist[uid] = [(tick - a, x, z) for a, x, z in h]
    gs = copy.deepcopy(groups)
    SV.apply(t, st, gs, t.foes(st))
    return st, {x: g for g in gs for x in g["units"]}, gs


# --- 1. Replay 00:29:22: plan task broken, hammer wait move; E1.1 57 m away rides at A1.5 with 8 m/s
logs = []
tac = tactician(logs)
E11 = (57.0, 129.0)
us = [rider(), unit("E1.1", *E11, men=75)] + own_rest()
st, gof, gs = step(tac, 100, us, [WAIT], {"E1.1": towards(E11, (6, 103), 8.0, 3)})
check("switch SV1_ON is on by default (owner rule 2)", SV.SV1_ON is True)
check("replay: after the plan task broke the riders stay in the skirmish list", "A1.5" in st.get("sv1_skirm", ()),
      st.get("sv1_skirm"))
g = gof.get("A1.5") or {}
check("replay: evade move before contact (57 m) at a run instead of the hammer wait walk, logged with SV1:",
      str(g.get("name")).startswith("Escape SV1") and g.get("task") == "move" and g.get("run") is True
      and any(l.startswith("SV1: A1.5 evades E1.1") for l in logs), (g, [l for l in logs if "SV1" in l]))
to = (g.get("to") or [0, 0])
away = (to[0] - 6) * (E11[0] - 6) + (to[1] - 103) * (E11[1] - 103) < 0
check("evade point leads away from E1.1 and lies behind the own spears A1.3",
      away and T.dist(to, (16, -117)) <= 45.0, to)

# --- 2. No evade: far away, or standing
tac2 = tactician([])
far = (100.0, 230.0)
st, gof, _ = step(tac2, 100, [rider(), unit("E1.1", *far, men=75)] + own_rest(), [WAIT],
                  {"E1.1": towards(far, (6, 103), 8.0, 3)})
ok_far = gof["A1.5"]["name"] == WAIT["name"]
tac3 = tactician([])
st, gof, _ = step(tac3, 100, [rider(), unit("E1.1", 40, 140, men=75)] + own_rest(), [WAIT],
                  {"E1.1": [(3, 40, 140), (2, 40, 140), (1, 40, 140), (0, 40, 140)]})
check("no evade from enemy cavalry 140 m away (closing) or 41 m away (standing)",
      ok_far and gof["A1.5"]["name"] == WAIT["name"], gof["A1.5"])

# --- 3. Claude's directive is overridden in the evade window
CLAUDE = dict(WAIT, name="Claude: A1.5", to=[35.0, -175.0], run=True)
tac4 = tactician([])
st, gof, _ = step(tac4, 100, us, [CLAUDE], {"E1.1": towards(E11, (6, 103), 8.0, 3)})
claude_ok = gof["A1.5"]["name"].startswith("Escape SV1")
st, gof, _ = step(tactician([]), 100, us, [dict(WAIT, name="DD1 delay A1.5 back", run=True)],
                  {"E1.1": towards(E11, (6, 103), 8.0, 3)})
check("Claude's move directive is replaced by the evade move; a module's own retreat (DD1 back) stays",
      claude_ok and gof["A1.5"]["name"] == "DD1 delay A1.5 back" and "A1.5" in st["sv1_skirm"], gof["A1.5"])

# --- 4. Release: E1.1 stops 60 m away; after SV1_CALM_S the rider gets its orders back, skirmish stays on
for k in range(1, 8):
    st, gof, _ = step(tac, 100 + k, [rider(), unit("E1.1", *E11, men=75)] + own_rest(), [WAIT],
                      {"E1.1": [(3, 57, 129), (2, 57, 129), (1, 57, 129), (0, 57, 129)]})
check("release: E1.1 stops closing, the hammer wait move is back", gof["A1.5"]["name"] == WAIT["name"], gof["A1.5"])
check("release: logged, the rider stays in the skirmish list", "A1.5" in st["sv1_skirm"] and any(
    l.startswith("SV1: A1.5 evade over") and "skirmish stays on" in l for l in logs), [l for l in logs if "over" in l])

# --- 5. Melee contact: the evade move goes out again every SV1_REPEAT_S (the game stops a rider attacked in melee)
tac5 = tactician([])
kicks = []
for k in range(0, 5):
    tac5.kick = set()
    st, gof, _ = step(tac5, 200 + k, [rider(), unit("E1.1", 20, 117, men=75)] + own_rest(), [WAIT],
                      {"E1.1": [(2, 20, 117), (1, 20, 117), (0, 20, 117)]})
    if "A1.5" in tac5.kick:
        kicks.append(k)
check("melee contact: evade at once and resent every 2 s", gof["A1.5"]["name"].startswith("Escape SV1") and
      kicks == [2, 4], (gof["A1.5"]["name"], kicks))

# --- 6. SK1's fire attack runs (a shoot task): the game dodges, TWAI sends no move; in contact it does
SHOOT = {"name": "Plan task A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.3", "run": True,
         "keep_range_m": 70, "on_target_lost": "nearest"}
tac6 = tactician([])
st, gof, _ = step(tac6, 100, us + [unit("E1.3", 0, 190)], [SHOOT], {"E1.1": towards(E11, (6, 103), 8.0, 3)})
check("fire attack (SK1 skirmishes): no TWAI evade before contact (owner A)", gof["A1.5"]["name"] == SHOOT["name"])
st, gof, _ = step(tac6, 101, [rider(), unit("E1.1", 20, 117, men=75), unit("E1.3", 0, 190)] + own_rest(), [SHOOT],
                  {"E1.1": [(2, 20, 117), (1, 20, 117), (0, 20, 117)]})
check("fire attack in melee contact: evade", gof["A1.5"]["name"].startswith("Escape SV1"), gof["A1.5"])

# --- 7. Foot only when closing and near
tac7 = tactician([])
f_far, f_near = (6.0, 175.0), (6.0, 143.0)
st, gof, _ = step(tac7, 100, [rider(), unit("E1.3", *f_far)] + own_rest(), [WAIT],
                  {"E1.3": towards(f_far, (6, 103), 3.5, 3)})
ok_far = gof["A1.5"]["name"] == WAIT["name"]
st, gof, _ = step(tac7, 101, [rider(), unit("E1.3", *f_near)] + own_rest(), [WAIT],
                  {"E1.3": towards(f_near, (6, 103), 3.5, 3)})
check("melee foot: no evade at 72 m, evade at 40 m when it closes", ok_far and gof["A1.5"]["name"].startswith(
    "Escape SV1"), gof["A1.5"])

# --- 8. Ordered charge, ammunition 0, general, deployment: SV1 keeps out
CHARGE = {"name": "Hammer A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.1", "run": True, "melee": True,
          "on_target_lost": "nearest"}
tac8 = tactician([])
st, gof, _ = step(tac8, 100, us, [CHARGE], {"E1.1": towards(E11, (6, 103), 8.0, 3)})
check("ordered melee charge: not in the skirmish list, the charge stays", "A1.5" not in st["sv1_skirm"] and
      gof["A1.5"]["name"] == "Hammer A1.5", (st["sv1_skirm"], gof["A1.5"]["name"]))
tac9 = tactician([])
st, gof, _ = step(tac9, 100, [rider(ammo=0.0), unit("E1.1", *E11, men=75)] + own_rest(), [WAIT],
                  {"E1.1": towards(E11, (6, 103), 8.0, 3)})
check("ammunition 0: no skirmish, no evade, F5 leads it (a melee rider now); the general is no missile rider",
      "A1.5" not in st["sv1_skirm"] and "A1.1" not in st["sv1_skirm"] and gof["A1.5"]["name"] == WAIT["name"]
      and not SV.f5_skip(tac9, st, rider(ammo=0.0), WAIT))
tac10 = tactician([])
st, gof, _ = step(tac10, 100, us, [WAIT], {"E1.1": towards(E11, (6, 103), 8.0, 3)}, phase="deploy")
check("deployment: nothing", not st["sv1_skirm"] and gof["A1.5"]["name"] == WAIT["name"])

# --- 9. F5: no counter-charge, no "stays in the melee" for the rider with ammunition; as before in a charge
def f5(t, tick, us_, groups):
    st_ = scene(tick, us_)
    t.notes = {}
    gs_ = copy.deepcopy(groups)
    CC.apply(t, st_, gs_, t.foes(st_))
    return {x: g_ for g_ in gs_ for x in g_["units"]}


back = [rider(), unit("E1.1", 40, 120, men=75)] + own_rest()
logs11 = []
tac11 = tactician(logs11)
got = f5(tac11, 100, back, [WAIT])
check("F5 does not counter-charge E1.1 with the javelin riders (owner D)", not got["A1.5"]["name"].startswith(
    "F5 counter"), got["A1.5"]["name"])
logs12 = []
tac12 = tactician(logs12)
f5(tac12, 100, [rider(), unit("E1.1", 20, 117, men=75)] + own_rest(), [WAIT])
check("F5 writes no 'stays in the melee' for the rider on a move away", not any("stays in the melee" in l
                                                                                for l in logs12), logs12)
check("F5 leads the rider in an ordered charge", not SV.f5_skip(tac12, scene(100, back), rider(), CHARGE))

# --- 10. DG1 does not repeat any move while SV1 owns the rider
def dg(t, sv_on):
    SV.SV1_ON = sv_on
    t.__dict__["_sv1"] = {"ev": {"A1.5": {"t0": 0}}, "charge": {}, "said": {}, "err": False}
    com = types.SimpleNamespace(ex=X.Executor(), tac=t, log=lambda s: None, _dis_t={}, _dis_n={}, _dis_prev={})
    o = ("move", 96.0, -130.0, "walk", 180.0, None)
    out = []
    for k in range(0, 7):
        us_ = [unit("A1.5", 6, 103 - k * 0.5, men=55 - k, ammo=202.0, width=22), unit("E1.1", 20, 117, 75, width=22)]
        lines = []
        if k == 0:
            com.ex.last["A1.5"], com.ex.sent["A1.5"] = o, 300 + k
            lines = [X.fmt("A1.5", o)]
        st_ = {"tick": 300 + k, "units": us_, "by_id": {u["id"]: u for u in us_}, "buildings": {}}
        out += [l for l in (DG.repeat(com, st_, lines, X.fmt) or []) if l.startswith("o=A1.5,")]
    SV.SV1_ON = True
    return out


check("DG1: no repeat while the rider evades", dg(tactician([]), True) == [])
check("switch off: DG1 repeats the move away as before", len(dg(tactician([]), False)) >= 2)

# --- 11. SK1 in the executor: skirmish stays on without a missile task, on for a new rider, off in a charge
class Run:
    def __init__(self, groups, sv):
        self.ex, self.sv = X.Executor(), sv
        self.set(groups, 1)

    def set(self, groups, tick):
        self.ex.set_plan({"intent": "t", "groups": groups}, self.st(tick))

    def st(self, tick):
        us_ = [rider(), unit("E1.3", 0, 190), unit("E1.1", 300, 400, men=75)]
        s = scene(tick, us_)
        s["pj2_db"] = DB
        if self.sv:
            s["sv1_skirm"] = {"A1.5"}
        return s

    def lines(self, t0, t1):
        out = []
        for t in range(t0, t1 + 1):
            s = self.st(t)
            out += [l for l in self.ex.order_lines(s, self.ex.step(s)) if l.startswith("o=A1.5,")]
        return out


def sk(sv):
    r = Run([SHOOT], sv)
    first = r.lines(1, 3)
    r.set([WAIT], 4)
    return first, r.lines(4, 10)


first, after = sk(True)
check("SK1+SV1: skirmish on for the shoot task, kept on after it ends (no 'no missile task')",
      "o=A1.5,skirmish,1" in first and "o=A1.5,skirmish,0" not in after, (first, after))
_, after_off = sk(False)
check("switch off: SK1 turns skirmish off after the task as before", "o=A1.5,skirmish,0" in after_off, after_off)
r = Run([WAIT], True)
new = r.lines(1, 2)
check("SK1+SV1: a rider on a move gets skirmish on and its move", "o=A1.5,skirmish,1" in new and any(
    ",move," in l for l in new), new)
r.set([CHARGE], 3)
s3 = r.st(3)
s3["sv1_skirm"] = set()
ch = [l for l in r.ex.order_lines(s3, r.ex.step(s3)) if l.startswith("o=A1.5,")]
check("ordered charge: skirmish off at once, melee attack", "o=A1.5,skirmish,0" in ch and any(
    ",attack,E1.1" in l for l in ch), ch)

# --- 12. Switch off: no SV1 at all
SV.SV1_ON = False
st, gof, _ = step(tactician([]), 100, us, [WAIT], {"E1.1": towards(E11, (6, 103), 8.0, 3)})
off_ok = "sv1_skirm" not in st and gof["A1.5"]["name"] == WAIT["name"]
got = f5(tactician([]), 100, back, [WAIT])
SV.SV1_ON = True
check("switch off: no skirmish list, no evade, F5 counter-charges as before", off_ok and got["A1.5"]["name"].startswith(
    "F5 counter"), got["A1.5"]["name"])

print("%d checks, %d failed" % (count[0], len(fails)))
raise SystemExit(len(fails))
