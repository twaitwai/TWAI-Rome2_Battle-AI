"""test_twai_h2b.py - H2b: the rest of H2 (twai_front2b.py inside twai_front2.apply, switch H2B_ON in twai_tactics.py).
Synthetic scenes (metres, bearing 0 = facing +z, types from twai_units.json): own A1.2 fights E1.2 at the front, A1.3
comes up behind it (stacked). J = jobs of the stacked unit (cover, general, reserve for H4), L = joins the line beside
the holder, F = flank fill, M = missile foot never walks into melee, C = Claude's attacks, S = switch and safety.
Losses by hand in tac.hist mark melee as the NR1 rule does. Start: python test_twai_h2b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_front2 as F2
import twai_front2b as F2B
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
DEFAULT_ON, DEFAULT_WALK = T.H2B_ON, F2.H2_SIDE_WALK
T.FRONT2_ON = True
fails = []
N = [0]

FOOT, FOOT2, CAV, ARCH, GEN = ("Rom_Hastati_Early_Allied", "Rom_Principes_Early_Allied", "3c_Ala_Armoured_Steppe_Lancers",
                               "3c_Aux_Archers", "Rom_General")


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, bearing=None, width=None, moving=False, ammo=None):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": (0.0 if uid[0] == "A" else 180.0) if bearing is None else bearing, "men": men,
            "routing": False, "moving": moving, "visible": True, "ammo": ammo, "general": typ == GEN,
            "width": width, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False, "alt": None, "ability": None}


def scene(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}}


def tactician(roles, st, min_reserve=1, melee=("A1.2",)):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.plan, t.roles = "engage", {"min_reserve": min_reserve}, dict(roles)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), (0.0, 0.0)
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.h1 = None
    hurt(t, st, melee)
    return t, logs


def hurt(t, st, melee):
    for uid in melee:
        m = st["by_id"][uid]["men"]
        t.hist[uid] = [(st["tick"] - 10, m + 4), (st["tick"], m)]


def attack(uid, eid, name=None, **kw):
    g = {"name": name or "Pair %s" % uid, "units": [uid], "task": "attack", "target": eid, "run": True,
         "on_target_lost": "nearest"}
    g.update(kw)
    return g


def line(name, uids, to=(0, -40)):
    return {"name": name, "units": list(uids), "task": "move", "to": list(to), "shape": "line", "face": [0, 300]}


def run(t, st, groups):
    F2.apply(t, st, groups, t.foes(st))
    return {u: g for g in groups for u in g["units"]}


class H1:
    def __init__(self, lev):
        self.lev = lev

    def level(self, uid):
        return self.lev.get(uid)

    def score(self, uid):
        return None


def base(extra=(), a3=(0, -15)):
    return [unit("A1.2", FOOT, 0, 0, width=30), unit("A1.3", FOOT2, a3[0], a3[1], width=30),
            unit("E1.2", FOOT2, 0, 15, width=30)] + list(extra)


def tick_run(t, tick, units, groups_fn):
    st = scene(tick, [dict(u) for u in units])
    hurt(t, st, ("A1.2",))
    return run(t, st, groups_fn()), st


ROLES = {"A1.2": "line1", "A1.3": "line1", "A1.6": "line2", "A1.7": "reserve"}
G0 = lambda: [attack("A1.2", "E1.2"), attack("A1.3", "E1.2")]   # noqa: E731

# --- J1/J2: cover a flank against cavalry coming round (after H2B_THREAT_S), not at first sight
us = base([unit("E1.9", CAV, -90, -20, 80)])
t, logs = tactician(ROLES, scene(100, us))
first, _st = tick_run(t, 100, us, G0)
for k in range(1, 4):
    out, _st = tick_run(t, 100 + k, us, G0)
check("J1 a threat at first sight gives no job yet (A1.3 not covering)",
      not first["A1.3"]["name"].startswith("H2b cover"), first["A1.3"])
g = out["A1.3"]
check("J2 after %d s: A1.3 covers the flank against cavalry E1.9 (30 m from A1.2 towards it, engage), log" % F2B.H2B_THREAT_S,
      g["name"] == "H2b cover A1.3" and g["task"] == "move" and g.get("engage_within_m") == F2B.H2B_ENGAGE_M
      and g["face"] == [-90.0, -20.0] and any("A1.3 stacked behind A1.2 vs E1.2: covers the" in x and "E1.9" in x
                                               for x in logs)
      and abs((g["to"][0] ** 2 + g["to"][1] ** 2) ** 0.5 - 30.0) < 0.5 and g["to"][0] < -25, (g, logs))

# --- J4: a standing enemy foot unit beside the line is H2's matter (no waiting for it)
us = base([unit("E1.9", FOOT, -90, -20)])
t, logs = tactician(ROLES, scene(100, us))
for k in range(5):
    out, _st = tick_run(t, 100 + k, us, G0)
check("J4 standing enemy foot beyond the line end: no cover job", not out["A1.3"]["name"].startswith("H2b cover"),
      out["A1.3"])

# --- J5/J6: cover the general
us = base([unit("A1.1", GEN, 0, -60, 60), unit("E1.9", FOOT, 60, -80)])
t, logs = tactician(ROLES, scene(100, us))
out, _st = tick_run(t, 100, us, G0)
g = out["A1.3"]
check("J5 general A1.1 alone with E1.9 63 m from him: A1.3 covers him (15 m towards E1.9, engage)",
      g["name"] == "H2b general A1.3" and g.get("engage_within_m") and abs(g["to"][1] + 60 - (-20 * 15 / 63.2)) < 1.0
      and any("covers the general A1.1 against E1.9" in x for x in logs), (g, logs))
t, logs = tactician(dict(ROLES, **{"A1.6": "line2"}), scene(100, us + [unit("A1.6", FOOT, 50, -50)]))
out, _st = tick_run(t, 100, us + [unit("A1.6", FOOT, 50, -50)],
                    lambda: G0() + [attack("A1.6", "E1.9", name="Guard general A1.6")])
check("J6 a Guard general group exists already: no second guard from the stack", out["A1.3"]["name"] != "H2b general A1.3",
      out["A1.3"])

# --- J7..J10: reserve behind a losing holder, handed to H4
R2ROLES = dict(ROLES, **{"A1.3": "line2"})
t, logs = tactician(R2ROLES, scene(100, base()))
t.h1 = H1({"A1.2": 3})
out, _st = tick_run(t, 100, base(), G0)
g = out["A1.3"]
check("J7 holder A1.2 worn (H1 level 3), A1.3 line 2: waits 35 m behind A1.2 facing E1.2, no attack, log",
      g["name"] == "H2b reserve A1.3" and g["task"] == "move" and abs(g["to"][0]) < 0.1 and abs(g["to"][1] + 35) < 0.1
      and any("waits behind losing A1.2 as reliever for H4" in x for x in logs), (g, logs))
check("J8 no Relief group from H2b (H4 alone hands over)", not any(n["name"].startswith("Relief") for n in out.values()),
      list(out.values()))
t, logs = tactician(ROLES, scene(100, base()))
t.h1 = H1({"A1.2": 4})
out, _st = tick_run(t, 100, base(), G0)
ok1 = out["A1.3"]["name"] != "H2b reserve A1.3"
t, logs = tactician(R2ROLES, scene(100, base()))
t.h1, t._h4 = H1({"A1.2": 4}), {"jobs": {"A1.2": {"rel": "A1.6"}}}
out, _st = tick_run(t, 100, base(), G0)
check("J9 no reserve wait for a line 1 unit (H4 takes line 2 / reserve only) or when H4 already relieves A1.2",
      ok1 and out["A1.3"]["name"] != "H2b reserve A1.3", out["A1.3"])
t, logs = tactician(R2ROLES, scene(100, base()))
t.h1 = H1({"A1.2": 2})
out, _st = tick_run(t, 100, base(), G0)
check("J10 holder only engaged (level 2): no reserve wait", out["A1.3"]["name"] != "H2b reserve A1.3", out["A1.3"])

# --- L: no job, no side, no free enemy: join the line beside the holder
F2.H2_SIDE_WALK = False
wide = [unit("A1.2", FOOT, 0, 0, width=30), unit("A1.3", FOOT2, 0, -15, width=30), unit("E1.2", FOOT2, 0, 15, width=80)]
t, logs = tactician(ROLES, scene(100, wide))
out, _st = tick_run(t, 100, wide, G0)
g1 = out["A1.3"]
out, _st = tick_run(t, 100 + F2B.H2B_BESIDE_S, wide, G0)
g2 = out["A1.3"]
check("L1 E1.2 is 80 m wide (holder 30 m): A1.3 walks to the slot 34 m beside A1.2, log",
      g1["name"] == "H2b beside A1.3" and g1["task"] == "move" and abs(abs(g1["to"][0]) - 34.0) < 0.1
      and any("joins the line beside A1.2 against E1.2 (twice as wide)" in x for x in logs), (g1, logs))
check("L2 after %d s on the way it attacks E1.2 from the slot" % F2B.H2B_BESIDE_S,
      g2["task"] == "attack" and g2["target"] == "E1.2", g2)
nb = base([unit("E1.7", FOOT2, 40, 15), unit("A1.8", CAV, 40, 60)])
t, logs = tactician(ROLES, scene(100, nb))
out, _st = tick_run(t, 100, nb, lambda: G0() + [attack("A1.8", "E1.7", attack_from="rear")])
g = out["A1.3"]
check("L3 normal width, neighbour E1.7 faced only from its rear: A1.3 joins the line against E1.7",
      g["name"] == "H2b beside A1.3" and any("joins the line beside A1.2 against E1.7" in x for x in logs), (g, logs))
t, logs = tactician(ROLES, scene(100, nb))
out, _st = tick_run(t, 100, nb, lambda: [attack("A1.2", "E1.2"), attack("A1.3", "E1.2", name="Claude: A1.3"),
                                          attack("A1.8", "E1.7", attack_from="rear")])
check("L4 Claude's unit keeps its target (no beside on another enemy)", out["A1.3"]["name"] == "Claude: A1.3"
      and out["A1.3"]["target"] == "E1.2", out["A1.3"])
F2.H2_SIDE_WALK = DEFAULT_WALK

# --- F: flank fill
fl = [unit("A1.2", FOOT, 0, 0), unit("E1.2", FOOT2, 0, 15), unit("E1.8", FOOT2, 20, 2, bearing=270.0),
      unit("A1.6", FOOT, 10, -50)]
t, logs = tactician(ROLES, scene(100, fl))
out, _st = tick_run(t, 100, fl, lambda: [attack("A1.2", "E1.2"), line("Line 2", ["A1.6"])])
g = out["A1.6"]
check("F1 E1.8 hits A1.2 in its right flank, nobody faces it: idle line 2 A1.6 attacks it, log",
      g["name"] == "H2b flank A1.6" and g["target"] == "E1.8"
      and any("H2b: E1.8 hits A1.2 in the flank, nobody faces it: A1.6 takes it" in x for x in logs), (g, logs))
t, logs = tactician(ROLES, scene(100, fl + [unit("A1.5", FOOT, 60, 0)]))
out, _st = tick_run(t, 100, fl + [unit("A1.5", FOOT, 60, 0)],
                    lambda: [attack("A1.2", "E1.2"), attack("A1.5", "E1.8"), line("Line 2", ["A1.6"])])
check("F2 an own unit already on the way to E1.8: no fill", out["A1.6"]["name"] == "Line 2", out["A1.6"])
flr = [u if u["id"] != "A1.6" else unit("A1.7", FOOT, 10, -50) for u in fl]
t, logs = tactician(ROLES, scene(100, flr))
out, _st = tick_run(t, 100, flr, lambda: [attack("A1.2", "E1.2"), line("Reserve", ["A1.7"])])
check("F3 the only idle unit is the reserve with min_reserve 1: it stays", out["A1.7"]["name"] == "Reserve", out["A1.7"])

# --- F4-F10 fix 19.11. (game test 20261119_113034, 11:43:10-11:43:14: A1.4 got PK1, H2b and GE1 jobs within 4 s)
gb = [unit("A1.3", FOOT, 0, 0, bearing=180.0), unit("E1.2", FOOT2, 0, 20), unit("A1.6", FOOT, 10, -50)]


def run_gb(melee, real=True):
    """A1.3 runs back from E1.2 (back turned, 20 m): a flank hit only when A1.3 is in melee (losses)."""
    F2B.H2B_REAL_HIT = real
    try:
        st = scene(100, [dict(u) for u in gb])
        t, lg = tactician(ROLES, st, melee=melee)
        return run(t, st, [line("Line 1", ["A1.3"]), line("Line 2", ["A1.6"])]), lg
    finally:
        F2B.H2B_REAL_HIT = True


out, lg = run_gb(())
check("F4 A1.3 gives ground from E1.2 (back turned, no losses, 20 m): no flank fill, A1.6 stays in Line 2",
      out["A1.6"]["name"] == "Line 2" and not any("H2b: E1.2 hits" in x for x in lg), (out["A1.6"], lg))
out, lg = run_gb((), real=False)
out2, lg2 = run_gb(("A1.3",))
check("F5 H2B_REAL_HIT off: the same scene is a flank hit (17.11. rule); A1.3 in melee (losses): flank fill as before",
      out["A1.6"]["name"] == "H2b flank A1.6" and out2["A1.6"]["name"] == "H2b flank A1.6"
      and any("H2b: E1.2 hits A1.3 in the flank, nobody faces it: A1.6 takes it" in x for x in lg2), (out, out2))


def run_fl(setup, groups=None, units=None):
    us_ = [dict(u) for u in (units or fl)]
    st = scene(100, us_)
    t, lg = tactician(ROLES, st)
    setup(t)
    return run(t, st, (groups or (lambda: [attack("A1.2", "E1.2"), line("Line 2", ["A1.6"])]))()), lg


def ride(foot):
    return lambda t: setattr(t, "ge1", {"job": {"gen": "A1.1", "chaser": "E1.1", "t0": 95, "far": None, "foot": foot,
                                                "fight": False, "seen": 100}, "tick": 100, "said": {}, "broken": False})


def pk1(a, f, tick=99, rec="foot"):
    return lambda t: setattr(t, "_pk1", {"P": {"E1.5": {"a": a, "f": f, "rec": rec, "st": "HOLD"}}, "said": set(),
                                         "tick": tick})


out, lg = run_fl(ride("A1.6"))
F2B.H2B_BUSY = False
off, _lg = run_fl(ride("A1.6"))
F2B.H2B_BUSY = True
check("F6 the general rides to A1.6 (GE1 shield): no flank fill from it; H2B_BUSY off: fill as before",
      out["A1.6"]["name"] == "Line 2" and not any("A1.6 takes it" in x for x in lg)
      and off["A1.6"]["name"] == "H2b flank A1.6", (out["A1.6"], off["A1.6"]))
out, lg = run_fl(pk1("A1.9", "A1.6"))
check("F7 A1.6 is PK1's recruited foot flanker: it stays for PK1 (no H2b flank job)", out["A1.6"]["name"] == "Line 2",
      out["A1.6"])
out, lg = run_fl(pk1("A1.9", "A1.6", tick=40))
check("F8 PK1's memory 60 ticks old (PK1 stopped): A1.6 is free again, flank fill as before",
      out["A1.6"]["name"] == "H2b flank A1.6", out["A1.6"])
gs = base([unit("A1.1", GEN, 0, -60, 60), unit("E1.9", FOOT, 60, -80)])
out, lg = run_fl(pk1("A1.3", None), G0, gs)
check("F9 the stacked A1.3 is PK1's holder: no H2b job (11:45:31 'covers the general' while PK1 kept it), order kept",
      out["A1.3"]["name"] == "Pair A1.3" and not any("covers the general" in x for x in lg), (out["A1.3"], lg))
check("F10 fix switches on by default", F2B.H2B_BUSY is True and F2B.H2B_REAL_HIT is True)

# --- M: missile foot never walks into melee
ms = base([unit("A1.10", ARCH, 25, -30, 120, ammo=20), unit("A1.11", FOOT, -30, -40)])
for label, gs, want in (("M1 lone attack", [attack("A1.10", "E1.2")], 70),
                        ("M2 Claude's attack (owner: H2 may veto it)", [attack("A1.10", "E1.2", name="Claude: A1.10")], 70),
                        ("M3 melee flag (Claude wants melee)", [attack("A1.10", "E1.2", melee=True)], None)):
    t, logs = tactician(ROLES, scene(100, ms))
    out, _st = tick_run(t, 100, ms, lambda: [attack("A1.2", "E1.2")] + gs)
    check("%s of archers A1.10 (ammo 20) on E1.2: keep_range_m %s" % (label, want),
          out["A1.10"].get("keep_range_m") == want and out["A1.10"]["target"] == "E1.2", (out["A1.10"], logs))
ms0 = [u if u["id"] != "A1.10" else unit("A1.10", ARCH, 25, -30, 120, ammo=0) for u in ms]
t, logs = tactician(ROLES, scene(100, ms0))
out, _st = tick_run(t, 100, ms0, lambda: [attack("A1.2", "E1.2"), attack("A1.10", "E1.2", name="Flank A1.10",
                                                                           attack_from="flank")])
check("M4 no ammunition, Z13z6 flank job: untouched", out["A1.10"]["name"] == "Flank A1.10"
      and not out["A1.10"].get("keep_range_m"), out["A1.10"])
t, logs = tactician(ROLES, scene(100, ms))
out, _st = tick_run(t, 100, ms, lambda: [attack("A1.2", "E1.2"),
                                         {"name": "others", "units": ["A1.10", "A1.11"], "task": "halt",
                                          "engage_within_m": 40}])
check("M5 'others' with engage 40 and E1.2 near: A1.10 holds in its own group without engage, A1.11 stays",
      out["A1.10"]["name"] == "H2b hold A1.10" and not out["A1.10"].get("engage_within_m")
      and out["A1.11"]["name"] == "others" and any("veto A1.10 walk into melee" in x for x in logs), (out, logs))

# --- C: Claude's lone attack on a clearly stronger group is vetoed (owner: H2 may veto Claude)
cl = [unit("A1.2", FOOT, 0, 0, 60), unit("E1.4", FOOT2, 0, 80, 200), unit("E1.5", FOOT2, 30, 85, 200),
      unit("E1.6", FOOT2, -30, 85, 200)]
t, logs = tactician(ROLES, scene(100, cl), melee=())
out, _st = tick_run(t, 100, cl, lambda: [attack("A1.2", "E1.4", name="Claude: A1.2")])
check("C1 Claude's lone attack on 3 x its power: H2 holds it (halt), log", out["A1.2"]["task"] == "halt"
      and any("H2: veto A1.2 attack on E1.4" in x for x in logs), (out["A1.2"], logs))

# --- S: switch and safety
T.H2B_ON = False
us = base([unit("A1.1", GEN, 0, -60, 60), unit("E1.9", FOOT, 60, -80)])
t, logs = tactician(ROLES, scene(100, us))
out, _st = tick_run(t, 100, us, G0)
T.H2B_ON = True
check("S1 H2B_ON False: no H2b group, no H2b log", not any(g["name"].startswith("H2b") for g in out.values())
      and not any(x.startswith("H2b") for x in logs), (out["A1.3"], logs))
real = F2B._flank_fill
F2B._flank_fill = lambda c, mem: 1 / 0
t, logs = tactician(ROLES, scene(100, fl))
out, _st = tick_run(t, 100, fl, lambda: [attack("A1.2", "E1.2"), line("Line 2", ["A1.6"])])
F2B._flank_fill = real
check("S2 an H2b error: logged once, H2b changes undone, H2 still ran (no h2_broken)",
      t.__dict__.get("h2b_broken") and not t.__dict__.get("h2_broken") and out["A1.6"]["name"] == "Line 2"
      and any(x.startswith("H2b: error") for x in logs), (out["A1.6"], logs))
check("S3 switches on by owner decision (H2B_ON, H2_SIDE_WALK are True)", DEFAULT_ON is True and DEFAULT_WALK is True,
      (DEFAULT_ON, DEFAULT_WALK))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
