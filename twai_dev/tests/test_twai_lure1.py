"""test_twai_lure1.py - LURE1: a chaser of our skirmishers lured far from its support is struck by free own riders
(twai_lure.py, a native task proposal for the ARB5 job resolver, twai_propose).

Checks: A data (switch, start values at the top, CMD4 ratio read live, family "lure" live); B rule parts on a real
Tactician with synthetic states (lured or not, chaser filter, ratio ladder solo 1.5 / general 2.0, chase memories,
switch, field and ARB5 mode gates); C full steps: the real Commander over a SceneSim (a javelin rider lures an enemy
foot unit 700 m from its army): the chaser is struck by a free shock rider through the resolver, the skirmisher keeps
skirmishing, only the striker's order changes, a chaser with its support near is not struck, support arriving within
100 m ends the strike in that same tick (groups, tac._prop and log), the switch off gives today's orders.
Start: python twai_dev\\tests\\test_twai_lure1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

S.ensure_hashseed()

import twai_cmdcav as C4  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_flankrule as FLR  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_lure as LU  # noqa: E402
import twai_pikefront as PF  # noqa: E402
import twai_propose as PRO  # noqa: E402
import twai_tactics as T  # noqa: E402

DB = S.DB
fails = []
N = [0]
JAV, CAV, FOOT, CHASER, SPEAR = ("AOR_9_Campanian_Cav", "Car_Cav", "Car_Infantry", "GAR_Gre_Armed_Citizens",
                                 "Rom_Principes")


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)[:500]))
    if not ok:
        fails.append(name)


class setting:
    def __init__(self, pairs):
        self.pairs, self.old = pairs, []

    def __enter__(self):
        for mod, k, v in self.pairs:
            self.old.append((mod, k, getattr(mod, k)))
            setattr(mod, k, v)

    def __exit__(self, *exc):
        for mod, k, v in reversed(self.old):
            setattr(mod, k, v)


# ---------------------------------------------------------------- A. data
print("--- A. data")
src = open(LU.__file__, encoding="utf-8").read()
check("A1 switch LURE1_ON True, prefix and state named, start values at the top of the module",
      LU.LURE1_ON is True and src.startswith('"""twai_lure.py - LURE1:') and "tac._lure1" in src
      and (LU.LURE1_ALONE_M, LU.LURE1_END_M, LU.LURE1_CLASS, LU.LURE1_LEVEL) == (150.0, 100.0, "task", "F")
      and src.index("LURE1_ON = True") < src.index("from twai_unitq import mod_get as _mod"), (LU.LURE1_ALONE_M, LU.LURE1_END_M))
check("A2 the CMD4 ratio is reused, not copied: no own ratio constant, twai_cmdcav.value and CMD4_SOLO_R/GEN_R/KEEP_D "
      "are read at run time", not any(k.endswith("_R") for k in dir(LU)) and "C4.value(" in src
      and "C4.CMD4_SOLO_R" in src and "C4.CMD4_GEN_R" in src and "C4.CMD4_KEEP_D" in src, [k for k in dir(LU)])
check("A3 family 'lure' is live in the resolver and twai_propose knows the LURE1 source",
      "lure" in PRO.ARB5_LIVE_FAM and PRO.fam({"src": "LURE1", "kind": "native"}) == "lure"
      and PRO.fam({"src": "LURE1", "kind": "claim"}) is None, (PRO.ARB5_LIVE_FAM,))


# ---------------------------------------------------------------- B. rule parts on a real Tactician
def unit(uid, typ, x, z, men=None, routing=False, general=False, visible=True):
    d = DB.get(typ) or {}
    kind = "cav" if T.is_cav(DB.role_of({"type": typ})) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": int(d.get("men") or 100) if men is None else men, "routing": routing, "moving": False,
            "visible": visible, "ammo": None, "general": general, "width": 30.0, "hidden": False, "under_fire": False,
            "range": None, "idle": False, "ctl": True, "spear": False}


BASE = {"A1.1": ("Rom_General", 0, -330), "A1.2": (FOOT, -50, -200), "A1.3": (FOOT, 0, -200),
        "A1.4": (JAV, 0, -60), "A1.6": (CAV, -60, -120), "A1.7": (CAV, -100, -120),
        "E1.1": ("Rom_General", 0, 760), "E1.2": (CHASER, 0, -20), "E1.3": (FOOT, -100, 700)}


def scene(tick, spec=None, field=True, **mod):
    us = []
    for k, v in (spec or BASE).items():
        u = unit(k, *v, general=k.endswith(".1"))
        u.update(mod.get(k) or {})
        us.append(u)
    st = {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    if field:
        st["pa1_field"] = True
    return st


def tactician():
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "missile", "A1.6": "hammer_left",
               "A1.7": "hammer_left"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "defender", "battle_type": "land_normal"}
    t.init_men, t.notes, t.tick = {}, {}, 1
    return t, logs


print("--- B. rule parts")
t, _l = tactician()
st = scene(10)
for u in st["units"]:
    t.init_men[u["id"]] = u["men"]
ok1 = LU.lured(t, st, st["by_id"]["E1.2"])
st2 = scene(10, **{"E1.3": {"x": 60.0, "z": 80.0}})
ok2 = LU.lured(t, st2, st2["by_id"]["E1.2"])
far = dict(BASE, **{"A1.2": (FOOT, -50, -900), "A1.3": (FOOT, 0, -900), "A1.6": (CAV, -60, -900),
                    "A1.7": (CAV, -100, -900), "A1.1": ("Rom_General", 0, -950), "E1.3": (FOOT, 0, 400)})
st3 = scene(10, spec=far)
ok3 = LU.lured(t, st3, st3["by_id"]["E1.2"])
check("B1 lured: alone (his support 720 m) and closer to our support; support within 150 m: not lured; closer to his "
      "support than to ours: not lured", ok1[0] and not ok2[0] and not ok3[0] and "his support E1.3" in ok2[1],
      (ok1, ok2, ok3))
own = [u for u in st["units"] if u["side"] == "A"]
sp = scene(10, **{"E1.2": {"type": SPEAR}})
check("B2 chaser filter: melee foot yes; a free spear unit, a routing unit, a hidden unit and a unit in melee with one "
      "of ours no", LU._chaser_ok(t, st, st["by_id"]["E1.2"], own, None)
      and not LU._chaser_ok(t, sp, sp["by_id"]["E1.2"], own, None)
      and not LU._chaser_ok(t, st, dict(st["by_id"]["E1.2"], routing=True), own, None)
      and not LU._chaser_ok(t, st, dict(st["by_id"]["E1.2"], visible=False), own, None)
      and not LU._chaser_ok(t, st, dict(st["by_id"]["E1.2"], x=0.0, z=-65.0), own, None))
t.__dict__["_sv1"] = {"ev": {"A1.4": {"e": "E1.2"}}}
t.ex_status = {"A1.4": "lures E1.9 away"}
t.chase = {"A1.4": ("lure", "E1.8", 99)}
sig = LU.chase_signals(t, st["by_id"]["A1.4"])
check("B3 chase memories reused: SV1 evade record, executor evade or lure status, hammer lure",
      sig.get("E1.2") == "SV1 evades it" and "lures E1.9" in sig.get("E1.9", "") and sig.get("E1.8") == "hammer lure",
      sig)
t.__dict__.pop("_sv1")
t.ex_status, t.chase = {}, {}


class Ctx:
    tac, st = t, st


rid = [st["by_id"][k] for k in ("A1.6", "A1.7", "A1.2")]
gen = st["by_id"]["A1.1"]
e2 = st["by_id"]["E1.2"]
with setting([(C4, "value", lambda ctx, team, es: 0.8 * len(team))]):
    a = LU.team_for(Ctx, rid, None, e2)
with setting([(C4, "value", lambda ctx, team, es: 0.7 * len(team))]):
    b = LU.team_for(Ctx, rid[:2], gen, e2)
with setting([(C4, "value", lambda ctx, team, es: 0.6 * len(team))]):
    c = LU.team_for(Ctx, rid[:2], gen, e2)
with setting([(C4, "value", lambda ctx, team, es: 0.8 * len(team)), (C4, "CMD4_SOLO_R", 2.4)]):
    d = LU.team_for(Ctx, rid, None, e2)
# owner 15.12.: CMD4_GEN_R 1.5 (was 2.0): the 1.8 team with the general is over the need now (B4b pins 2.0: "1.8 no")
with setting([(C4, "value", lambda ctx, team, es: 0.6 * len(team)), (C4, "CMD4_GEN_R", 2.0)]):
    c2 = LU.team_for(Ctx, rid[:2], gen, e2)
check("B4 ratio ladder (CMD4): riders nearest first until 1.5 (two of three at 0.8 each), else with the general at 1.5 "
      "(owner 15.12.: 2.1 yes, 1.8 yes); CMD4_SOLO_R is read live (2.4 needs all three)",
      a and [u["id"] for u in a[0]] == ["A1.6", "A1.7"] and a[1] is False and b and b[1] is True
      and abs(b[3] - C4.CMD4_GEN_R) < 1e-9 and c and c[1] is True and d and len(d[0]) == 3, (a, b, c, d))
check("B4b CMD4_GEN_R pinned to the old 2.0: 1.8 with the general is no team (CMD4_GEN_R is read live)", c2 is None, c2)
with setting([(C4, "value", lambda ctx, team, es: 1.4), (C4, "CMD4_KEEP_D", 0.3)]):
    r1 = LU.ratio_now(Ctx, rid[:1], e2, False)
check("B5 running strike keeps on down to need minus CMD4_KEEP_D (1.4 >= 1.2 solo, 1.7 with the general)",
      abs(r1[1] - (C4.CMD4_SOLO_R - 0.3)) < 1e-9 and r1[0] >= r1[1], r1)
t2, _l2 = tactician()
gates = (LU.on(t2, scene(10)), LU.on(t2, scene(10, field=False)))
with setting([(LU, "LURE1_ON", False)]):
    gates += (LU.on(t2, scene(10)),)
with setting([(PRO, "ARB5_MODE", "shadow")]):
    gates += (LU.on(t2, scene(10)),)
gates += (LU.on(object(), scene(10)),)
check("B6 gates: acts only with the switch on, a field battle (pa1_field), ARB5 live and a real Tactician",
      gates == (True, False, False, False, False), gates)
import twai_cavhold as CH  # noqa: E402
t4, _l4 = tactician()
st4 = scene(10, **{"A1.1": {"x": -20.0, "z": -150.0}})
for u in st4["units"]:
    t4.init_men[u["id"]] = u["men"]
gs4 = [{"name": "Hammer left waits", "units": ["A1.6", "A1.7"], "task": "move", "to": [-80.0, -120.0]},
       {"name": "Missiles A1.4", "units": ["A1.4"], "task": "attack", "target": "E1.2", "keep_range_m": 60},
       {"name": "General", "units": ["A1.1"], "task": "move", "to": [-20.0, -150.0]}]
t4.__dict__["_cmd4"] = {"tick": 10, "state": "screen", "ids": ["A1.4", "A1.6", "A1.1"], "mode": "gen", "gen": "A1.1"}
p_gen = LU.pool(CH.Ctx(t4, st4), gs4, t4.foes(st4), st4["by_id"]["E1.2"], 10)
t4.__dict__["_cmd4"] = {"tick": 10, "state": "screen", "ids": ["A1.4", "A1.6", "A1.1"], "mode": "solo", "gen": None}
p_solo = LU.pool(CH.Ctx(t4, st4), gs4, t4.foes(st4), st4["by_id"]["E1.2"], 10)
ids_gen = [u["id"] for u in p_gen[0]]
check("B8 strikers: free shock riders and CMD4's melee riders, never a skirmisher (A1.4 in the CMD4 group); the "
      "general only from a CMD4 group in mode 'gen'",
      "A1.6" in ids_gen and "A1.4" not in ids_gen and "A1.1" not in ids_gen and p_gen[1] is not None
      and p_gen[1]["id"] == "A1.1" and p_solo[1] is None and "A1.4" not in [u["id"] for u in p_solo[0]],
      (ids_gen, p_gen[1] and p_gen[1]["id"], [u["id"] for u in p_solo[0]], p_solo[1]))
t9, _l9 = tactician()
st9 = scene(10, spec=dict(BASE, **{"E1.9": ("Gre_Light_Cav", -60, -110)}))
for u in st9["units"]:
    t9.init_men[u["id"]] = u["men"]
gs9 = [{"name": "Cav group left", "units": ["A1.6", "A1.7"], "task": "move", "to": [-80.0, -120.0]}]
t9.__dict__["_cmd4"] = {"tick": 10, "state": "screen", "ids": ["A1.6", "A1.7"], "mode": "solo", "gen": None}
p9 = [u["id"] for u in LU.pool(CH.Ctx(t9, st9), gs9, t9.foes(st9), st9["by_id"]["E1.2"], 10)[0]]
t9.__dict__["_cmd4"]["state"] = "charge"
p9c = [u["id"] for u in LU.pool(CH.Ctx(t9, st9), gs9, t9.foes(st9), st9["by_id"]["E1.2"], 10)[0]]
t9.__dict__["_cmd4"] = None
t9.__dict__["_dd2"] = {"tick": 10, "job": {"tgt": "E1.3", "ids": ["A1.7"]}, "said": {}}
gs9d = [{"name": "Hammer left waits", "units": ["A1.7"], "task": "move", "to": [-80.0, -120.0]}]
p9d = [u["id"] for u in LU.pool(CH.Ctx(t9, st9), gs9d, t9.foes(st9), st9["by_id"]["E1.2"], 10)[0]]
t9.__dict__["_dd2"] = None
p9f = [u["id"] for u in LU.pool(CH.Ctx(t9, st9), gs9d, t9.foes(st9), st9["by_id"]["E1.2"], 10)[0]]
check("B9 melee rules first (A3, A4, A4b): a CMD4 rider in melee with an enemy rider is no striker, a charging CMD4 "
      "group gives none, DD2's own running striker is none (control: free without the DD2 job)",
      "A1.6" not in p9 and "A1.7" in p9 and p9c == [] and "A1.7" not in p9d and "A1.7" in p9f, (p9, p9c, p9d, p9f))
t3, _l3 = tactician()
st6 = scene(20, field=False)
t3.__dict__["_lure1"] = {"tick": 19, "s": {"E1.2": {"t0": 18, "ids": ["A1.6"], "gen": None, "r": 3.0, "s": "A1.4"}},
                         "cool": {}, "said": {}, "err": False, "n": 1}
LU.apply(t3, st6, [], [])
check("B7 not a field battle (pa1_field false): nothing recorded, the memory untouched, no proposal",
      not (t3.__dict__.get("_prop") or {}) and t3.__dict__["_lure1"]["tick"] == 19)


# ---------------------------------------------------------------- C. full Commander steps over a SceneSim
def commander():
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    del FLR._LINES[:]
    del PF._LINES[:]
    PF._SAID.clear()
    logs = []
    GF.new_battle(DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), DB, S.GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = "easy"
    return cmd, logs


def chase(target):
    """Runs at the own unit target; melee once close."""
    def s(sim, e):
        t = sim.units.get(target)
        if t is None or t.gone or t.men <= 0:
            e.order = ("halt", None)
            return True
        e.order = ("move", t.x, t.z, True, None) if math.dist(t.pos(), e.pos()) > 12 else ("attack", t.id, "melee")
        return True
    return s


def follow(lead, back):
    """Keeps `back` metres behind (north of) the enemy unit lead."""
    def s(sim, e):
        t = sim.units.get(lead)
        if t is None or t.gone:
            e.order = ("halt", None)
            return True
        e.order = ("move", t.x, t.z + back, True, None)
        return True
    return s


def sim_scene(support_near=False):
    A = [S.unit("A1.1", "Rom_General", 0, -330), S.unit("A1.2", FOOT, -50, -200), S.unit("A1.3", FOOT, 0, -200),
         S.unit("A1.4", JAV, 0, -90), S.unit("A1.6", CAV, -160, -220), S.unit("A1.7", CAV, -200, -220)]
    E = [S.unit("E1.1", "Rom_General", 0, 760), S.unit("E1.2", CHASER, 0, 40),
         S.unit("E1.3", SPEAR, -100, 700), S.unit("E1.4", SPEAR, 100, 700), S.unit("E1.5", FOOT, 600, 700)]
    sc = {e.id: S.hold(40) for e in E}
    sc["E1.2"] = chase("A1.4")
    if support_near:
        E.append(S.unit("E1.6", CHASER, 0, 160))
        sc["E1.6"] = follow("E1.2", 120.0)
    return S.SceneSim(A + E, sc)


WATCH = ("A1.4", "A1.6", "A1.7")


def lure_props(tac):
    reg = tac.__dict__.get("_prop") or {}
    return sorted(u for u, d in reg.items() if "LURE1" in (d.get("job") or {}))


def run(ticks, pairs=(), support_near=False, arrive=None):
    """One battle -> per tick dict(lines, groups of WATCH, LURE1 records, LURE1 log lines of the tick)."""
    out = []
    with setting(list(pairs)):
        sim = sim_scene(support_near)
        S._write_prebattle("AI defender")
        cmd, logs = commander()
        seq = 1000
        for k in range(ticks):
            if arrive is not None and arrive[0](out):
                e2, e5 = sim.units["E1.2"], sim.units["E1.5"]
                e5.x, e5.z = e2.x + arrive[1], e2.z
                arrive = None
            n0 = len(logs)
            sim.step()
            st = X.parse_state(sim.state_text())
            lines = cmd.tick(st) or []
            if lines:
                seq += 1
                sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
            gs = getattr(cmd.tac, "last_groups", None) or []
            out.append({"tick": st["tick"], "lines": list(lines),
                        "g": {u: next((g.get("name") for g in gs if u in (g.get("units") or ())), None)
                              for u in [x["id"] for x in st["units"] if x["side"] == "A"]},
                        "prop": lure_props(cmd.tac), "log": [x for x in logs[n0:] if x.startswith("LURE1")],
                        "mem": dict((cmd.tac.__dict__.get("_lure1") or {}).get("s") or {}),
                        "d25": math.dist(sim.units["E1.2"].pos(), sim.units["E1.5"].pos())})
        cmd.close()
    return out, logs


def first_strike(r):
    return next((i for i, x in enumerate(r) if any(str(n).startswith("LURE1 strike") for n in x["g"].values())), None)


def unit_line(x, uid):
    return [ln for ln in x["lines"] if ln.startswith("o=%s," % uid)]


print("--- C. full Commander steps over a SceneSim")
TICKS = 32
on_r, on_logs = run(TICKS)
off_r, off_logs = run(TICKS, [(LU, "LURE1_ON", False)])
k0 = first_strike(on_r)
x0 = on_r[k0] if k0 is not None else {"g": {}, "lines": [], "log": [], "prop": [], "mem": {}}
strikers = sorted(u for u, n in x0["g"].items() if str(n).startswith("LURE1 strike"))
check("C1 the lured chaser is struck through the resolver: a free shock rider's group 'LURE1 strike E1.2', its attack "
      "line on E1.2, the LURE1 start line, the record in tac._lure1 and its proposal in tac._prop",
      k0 is not None and strikers and set(strikers) <= {"A1.6", "A1.7"}
      and all(any(",attack,E1.2" in ln for ln in unit_line(x0, u)) for u in strikers)
      and any("E1.2 chases A1.4" in ln and "lured" in ln for ln in x0["log"]) and "E1.2" in x0["mem"]
      and set(strikers) <= set(x0["prop"]), (k0, strikers, x0["log"], x0["prop"], [unit_line(x0, u) for u in WATCH]))
check("C2 the skirmisher keeps skirmishing: A1.4 is never proposed nor in a LURE1 group; at the strike tick its group "
      "and its sent line equal the run with LURE1 off",
      k0 is not None and all("A1.4" not in x["prop"] and not str(x["g"].get("A1.4")).startswith("LURE1")
                             for x in on_r)
      and x0["g"].get("A1.4") == off_r[k0]["g"].get("A1.4") and unit_line(x0, "A1.4") == unit_line(off_r[k0], "A1.4"),
      (x0["g"].get("A1.4"), off_r[k0]["g"].get("A1.4") if k0 is not None else None))
same_before = k0 is not None and all(on_r[i]["lines"] == off_r[i]["lines"] for i in range(k0))
others = k0 is not None and all(n == off_r[k0]["g"].get(u) for u, n in x0["g"].items() if u not in strikers) \
    and all(ln in off_r[k0]["lines"] for ln in x0["lines"] if ln.split(",")[0][2:] not in strikers)
check("C3 only the strikers change: before the strike tick on and off send the same lines; at it every other own "
      "unit keeps its group and its line", same_before and others, (k0, same_before, others))
noop_r, noop_logs = run(TICKS, [(LU, "apply", lambda *a: None)])


def stable(logs):
    """Logs without wall clock lines (ARB0c and ARB5 go-live timings) and the once per process CLT1 attach line."""
    return [x for x in logs if not x.startswith(("ARB0c", "ARB5 go-live", "CLT1: "))]


check("C4 switch off gives today's orders: LURE1_ON False sends the same lines and logs as a run without the LURE1 "
      "call in the resolver slot (HEAD's path)", [x["lines"] for x in off_r] == [x["lines"] for x in noop_r]
      and stable(off_logs) == stable(noop_logs) and not any(x["log"] or x["prop"] for x in off_r))
near_r, near_logs = run(TICKS, support_near=True)
near_off, _nl = run(TICKS, [(LU, "LURE1_ON", False)], support_near=True)
check("C5 a chaser near its support (a second unit keeps 120 m behind it) is not struck: no LURE1 group, record or "
      "line; the sent lines equal the run with LURE1 off",
      not any(x["prop"] or x["log"] or x["mem"] for x in near_r)
      and [x["lines"] for x in near_r] == [x["lines"] for x in near_off])
def after3(out):
    """True three ticks after the first strike tick (then his support E1.5 is put 70 m from the chaser)."""
    return first_strike(out) is not None and len(out) >= first_strike(out) + 3


arr_r, arr_logs = run(TICKS + 4, arrive=(after3, 70.0))
ka = first_strike(arr_r)
kb = next((i for i, x in enumerate(arr_r) if ka is not None and i > ka and x["d25"] <= LU.LURE1_END_M), None)
xb = arr_r[kb] if kb is not None else {"g": {}, "prop": [], "log": [], "mem": {}}
check("C6 support arrives within 100 m: the strike runs the tick before and ends in that same tick (no LURE1 group, "
      "no LURE1 record in tac._prop, the end line names his support)",
      ka is not None and kb is not None and any(str(n).startswith("LURE1") for n in arr_r[kb - 1]["g"].values())
      and not any(str(n).startswith("LURE1") for n in xb["g"].values()) and not xb["prop"] and not xb["mem"]
      and any("strike on E1.2 ends (his support E1.5" in ln for ln in xb["log"]),
      (ka, kb, xb["g"], xb["prop"], xb["log"], [round(x["d25"]) for x in arr_r]))
kc = next((i for i in range(kb + 1, len(arr_r)) if any(str(n).startswith("LURE1") for n in arr_r[i]["g"].values())),
          None) if kb is not None else None
check("C7 after the end the target waits: no new strike while his support stays near",
      kb is not None and kc is None, (kb, kc))
bad = [(x["tick"], ln) for r in (on_r, arr_r) for x in r for ln in x["log"] if "LURE1 error" in ln]
check("C8 no LURE1 error line in any run", not bad and not any("LURE1 error" in x for x in on_logs + arr_logs), bad)

print("RESULT lure1: %s (%d checks, %d errors)" % ("OK" if not fails else "FAILED", N[0], len(fails)))
raise SystemExit(len(fails))
