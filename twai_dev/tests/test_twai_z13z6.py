# -*- coding: utf-8 -*-
"""Z13z6 (sessions 20261109_002416 and 20261109_014721 = G13w5, Brundisium defence twice, one field battle; the owner's
notes of 09.11. 08:27).
1. Field, cavalry (log "Hammer A1.5: target E1.3 is guarded by E1.3", owner: it rides round its target, charges and
   turns away a few metres before the impact): foot that shows its back or side is no chaser; never "guarded by itself".
2. Field, general (owner rule: never frontally into spears, only into fleeing units; G13w5 "General: strike on E1.2"):
   no strike on a spear unit in melee, a strike on a routing unit; the endgame mode keeps its old targets.
3. Field, free units (owner rule: triarii stood idle in the background; light infantry into the flanks): an idle second
   line, an idle reserve (only while no free enemy is near) and light foot without ammunition fall into the side of an
   enemy in melee (attack_from flank).
4. Siege defence (owner rule: on the wall the archers do not evade, not even in skirmish mode; send them down when enemy foot
   comes near, below they evade): missiles on the wall come down when enemy foot on the wall is within SIEGE_WALL_DOWN_M,
   also while they skirmish; never a "keep" on the wall with enemy foot on the wall 25-60 m away.
5. Siege attack (owner rule: the engines turned round before they rolled, maybe a march order to their own place; just
   occupy and then the dock order without a march order): waiting carriers get the bridge's pure halt (no move line); a
   known crew's first assault order is occupy, then one attack_building; the ram rams by attack_building on the gate
   (melee) and goes to the game AI only when it does not get on.
Parts 4-5 need the maps (TWAI_GAME with twai\\data\\twai_karten) and twai_units.json.
Run: PYTHONPATH=. python3 test_twai_z13z6.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_towersync as _TS  # noqa: E402
_TS.TS1_ON = False   # TS1 (21.12.) holds towers for each other; this older scenario checks other rules
import twai_pursuit2 as _P2PIN   # noqa: E402
_P2PIN.PU2_PLAYER_HOPELESS_ON = False   # PU2 fix 14.12.: this file expects riders that chase routers; the gate itself is tested in test_twai_pu2_hopeless.py
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
sys.path.insert(0, HERE)
FAILS = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   -> %s" % (info,)))
    if not ok:
        FAILS.append(name)


import twai_paths as P    # noqa: E402
import twai_siege as SG   # noqa: E402
import twai_exec as X     # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_citywall2 as CW  # noqa: E402
CW.SG1_WALLFIRE_ON = False   # SG1 city.5/6 off here: this simulator walks every attack order to its target (test_twai_sg1.py W7)
__import__("twai_flankrule").FL1_ON = __import__("twai_flankrule").FL1B_ON = False   # FL1 (22.11.): no rear attack on a free target; old scenes (test_twai_fl1a/fl1b)
SG.RAMKEEP_ON = False     # RM1 (on since 16.11.) has its own test (test_twai_rm1.py): this test pins the old ram rules
SG.ATT_RAM_HANDS_OFF, SG.ATT_OCCUPY_HELD, SG.ATT_STAY_UP = False, True, False   # Z13z7 defaults off (old ram/occupy/pincer rules)
T.GENERAL_NO_SPEAR_STRIKE = False   # Z13z8 defaults off (old rules checked here)

GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json")) if os.path.exists(p)), None)
if not UNITS:
    print("SKIP  (no twai_units.json)")
    sys.exit(0)
DB = T.UnitDB(UNITS)

TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Rom_Hastati_Early_Allied", "inf"), "A1.4": ("Rom_Triarii", "inf"),
         "A1.5": ("Gre_Royal_Cav", "cav"), "A1.6": ("AOR_10_Sicily_Lucanian_Light_Infantry", "ranged"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Bronze_Shield_Pike", "inf"),
         "E1.3": ("AOR_10_Greek_Colonist_Levies", "inf"), "E1.4": ("Gre_Bronze_Shield_Pike", "inf")}


def fu(uid, x, z, men=150, bearing=0.0, ammo=None, routing=False):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": bearing,
            "men": men, "routing": routing, "moving": False, "visible": True, "ammo": ammo, "general": uid == "A1.1",
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def fst(units, tick):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}}


def field_tac(roles, logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(roles)
    t.phase, t.phase_since = "engage", 0
    t.hammer_go = {"hammer_left": True}
    return t


def grp_of(t, uid):
    return next((g for g in (t.last_groups or []) if uid in (g.get("units") or [])), None)


# ---------------------------------------------------------------- 1. cavalry: no chaser in the back
print("--- 1. cavalry: an enemy that shows its back is prey, not a chaser")


def cav_scene(bearing_e2, front_on=True):
    T.HAMMER_CHASER_FRONT = front_on
    LG = []
    t = field_tac({"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_left"}, LG)
    # own line at z 0 fights E1.3 and E1.4; the pike block E1.2 stands free 60 m behind its line (z 130), the cavalry
    # A1.5 has ridden round it and comes from the north (behind it when it faces south, bearing 180)
    t.assign = {"A1.5": ("E1.2", 0), "A1.2": ("E1.3", 0), "A1.3": ("E1.4", 0)}
    notes = []
    for k in range(12):
        st = fst([fu("A1.1", 0, -80), fu("A1.2", -20, 0), fu("A1.3", 20, 0), fu("A1.5", -10, 185 - 4 * k),
                  fu("E1.3", -20, 20, bearing=180.0), fu("E1.4", 20, 20, bearing=180.0),
                  fu("E1.2", 0, 130, bearing=bearing_e2)], 100 + k)
        t.step(st, {})
        notes.append(t.notes.get("A1.5"))
    return t, LG, notes


t1, L1, n1 = cav_scene(180.0)
g1 = grp_of(t1, "A1.5")
check("pike block faces away, cavalry behind it: A1.5 attacks it (%s)" % n1[-1],
      g1 is not None and g1["task"] == "attack" and g1.get("target") == "E1.2", g1)
check("... it is never lured back as a 'chaser' (%s)" % [n for n in n1 if n and "chaser" in n][:2],
      not any(n and "chaser" in n for n in n1), n1)
check("no 'guarded by' log line", not any("guarded" in s for s in L1), [s for s in L1 if "guarded" in s])
t2, L2, n2 = cav_scene(180.0, front_on=False)
if T.F5_ON:   # F5 (17.11.): chaser_threat of twai_cavcycle replaces the facing rule, HAMMER_CHASER_FRONT has no say
    check("F5 rule (HAMMER_CHASER_FRONT off has no effect): the target is no chaser, A1.5 attacks it (%s)" % n2[-1],
          not any(n and "chaser E1.2" in n for n in n2) and any(n and "attack E1.2" in n for n in n2), n2)
else:
    check("old rule (HAMMER_CHASER_FRONT off) shows the G13w5 fault: the target itself is a chaser (%s)" % n2[-1],
          any(n and "chaser E1.2" in n for n in n2), n2)
check("... and the self guard is gone even then (no 'guarded by E1.2' for target E1.2)",
      not any("target E1.2 is guarded by E1.2" in s for s in L2), [s for s in L2 if "guarded" in s])
t3, L3, n3 = cav_scene(0.0)
if T.F5_ON:   # F5: a slower pike block is no chaser; the rider rides round it and never charges its front
    check("pike block faces the cavalry: no chaser (F5), A1.5 rides round it and never charges its front (%s)" % n3[-1],
          not any(n and ("chaser E1.2" in n or "attack E1.2" in n) for n in n3)
          and any(n and ("around E1.2" in n or "from behind" in n) for n in n3), n3)   # later rules: it may take a pinned E1.4 from behind
else:
    check("pike block faces the cavalry: it is a chaser, A1.5 does not charge its front (%s)" % n3[-1],
          any(n and "chaser E1.2" in n for n in n3), n3)
T.HAMMER_CHASER_FRONT = True

# ---------------------------------------------------------------- 2. general
print("--- 2. general: only into fleeing units, never into the front of spears")


def gen_scene(routing_e3=False, only=True):
    T.GENERAL_ONLY_ROUTING = only
    t = field_tac({"A1.1": "general", "A1.2": "line1", "A1.3": "line1"})
    t.assign = {"A1.2": ("E1.2", 0), "A1.3": ("E1.3", 0)}
    notes = []
    for k in range(8):
        e3 = fu("E1.3", 30, 60, men=40, bearing=0.0, routing=True) if routing_e3 else fu("E1.3", 20, 18, bearing=180.0)
        st = fst([fu("A1.1", 0, -70), fu("A1.2", -20, 0), fu("A1.3", 20, 0),
                  fu("E1.2", -20, 18, men=90, bearing=180.0), e3], 200 + k)
        t.step(st, {})
        notes.append(t.notes.get("A1.1"))
    return t, notes


tg, ng = gen_scene(only=False)
check("old rule: strike on the spear block in melee with A1.2 (the G13w5 fault) (%s)" % ng[-1],
      any(n and "strike on E1.2" in n for n in ng), ng)
tg, ng = gen_scene()
check("new rule: no strike on a spear unit in melee (%s)" % ng[-1], not any(n and "strike" in n for n in ng), ng)
tg, ng = gen_scene(routing_e3=True)
gg = grp_of(tg, "A1.1")
check("a routing unit near the general: strike (pursuit) on E1.3 (%s)" % ng[-1],
      gg is not None and gg["task"] == "attack" and gg.get("target") == "E1.3", gg)
check("rescue charges off by default", T.GENERAL_RESCUE_ON is False)
T.GENERAL_ONLY_ROUTING = True

# ---------------------------------------------------------------- 3. free units into a flank
print("--- 3. idle second line, reserve and light foot without ammunition fall into a flank")


def free_scene(role4, extra=None, ammo6=None, seconds=60, on=True):
    T.FREE_FLANK_ON = on
    LG = []
    roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": role4, "A1.6": "missile"}
    t = field_tac(roles, LG)
    t.assign = {"A1.2": ("E1.2", 0), "A1.3": ("E1.3", 0)}
    hist = []
    for k in range(seconds):
        u = [fu("A1.1", 0, -90), fu("A1.2", -20, 0, men=120), fu("A1.3", 20, 0), fu("A1.4", 0, -60),
             fu("A1.6", 60, -40, ammo=ammo6), fu("E1.2", -20, 18, bearing=180.0), fu("E1.3", 20, 18, bearing=180.0)]
        u += [dict(x) for x in (extra or [])]
        t.step(fst(u, 300 + k), {})
        hist.append((k, grp_of(t, "A1.4"), grp_of(t, "A1.6")))
    return t, LG, hist


# PHX1 (owner 21.11.) puts the triarii (DeI role pike_inf, "spear phalanx") into the block in line 1, so this old
# idle second line and reserve scene runs with PHX1 off (owner 22.11.: they count as hoplites and join the block; this scene keeps testing the old rule)
import twai_pikewall as _PKW  # noqa: E402
_phx, _PKW.PHX1_ON = _PKW.PHX1_ON, False
# BF1 (owner 24.11.: one unit binds a spear or pike front, no second frontal attacker) is off for this old scene too:
# E1.2 is pikes and A1.2 binds it; the triarii count as hoplites (owner 22.11.), so BF1's one front rule turns their
# Free flank attack into "BF1 wait" beside the binder (a phalanx never walks round). Its rules: test_twai_bf1.
import twai_bindfirst as _BF  # noqa: E402
_bf1, _BF.BF1_ON = _BF.BF1_ON, False
# CMD6a (24.11., owner delegated): an idle line 2 in a strong main sector wraps after CMD6_WRAP_IDLE_S 12 s, not 30 s
# (hidden behind BF1 before). Its rules: test_twai_cmd6.
import twai_cmdline as _CL  # noqa: E402
_cmd6, _CL.CMD6A_ON = _CL.CMD6A_ON, False
tf, LF, hf = free_scene("line2")
fl = [(k, g) for k, g, _m in hf if g and g["name"].startswith("Flank")]
check("idle second line (triarii) falls into the side of E1.2 or E1.3 after %d s (first at %s)" % (
    T.FREE_IDLE_S["line2"], fl[0][0] if fl else None),
      fl and T.FREE_IDLE_S["line2"] - 1 <= fl[0][0] <= T.FREE_IDLE_S["line2"] + 3
      and fl[-1][1].get("attack_from") == "flank" and fl[-1][1].get("target") in ("E1.2", "E1.3"), fl[:1])
check("log: Free flank ... falls into the side", any("Free flank: A1.4" in s for s in LF), LF[-3:])
tf, LF, hf = free_scene("line2", on=False)
check("FREE_FLANK_ON off: the second line stands idle (the G13w5 fault)",
      not any(g and g["name"].startswith("Flank") for _k, g, _m in hf))
cav_free = [fu("E1.1", 250, 150, bearing=270.0)]
TYPES["E1.1"] = ("Gre_Royal_Cav", "cav")
tf, LF, hf = free_scene("reserve", extra=cav_free)
check("reserve stays while free enemy cavalry is near the army",
      not any(g and g["name"].startswith("Flank") for _k, g, _m in hf), [g for _k, g, _m in hf][-1])
tf, LF, hf = free_scene("reserve")
fl = [(k, g) for k, g, _m in hf if g and g["name"].startswith("Flank")]
check("reserve with no free enemy near falls into a flank after %d s (first at %s)" % (
    T.FREE_IDLE_S["reserve"], fl[0][0] if fl else None), fl and fl[0][0] >= T.FREE_IDLE_S["reserve"] - 1, fl[:1])
tf, LF, hf = free_scene("line2", ammo6=0.0, seconds=20)
fm = [(k, m) for k, _g, m in hf if m and m["name"].startswith("Flank")]
check("light foot without ammunition falls into a flank (first at %s)" % (fm[0][0] if fm else None),
      fm and fm[0][0] <= T.FREE_IDLE_S["missile"] + 3, [m for _k, _g, m in hf][-1])
import twai_shieldside as _MSH   # noqa: E402  MSH1 (owner 01.12.): with ammunition and a shield facing it, the flank
_msh, _MSH.MSH1_ON = _MSH.MSH1_ON, False   # shot comes at once (no idle wait): Z13z6's old rule is checked with it off
tf, LF, hf = free_scene("line2", ammo6=20.0, seconds=20)
check("... with ammunition it shoots (no flank job)",
      not any(m and m["name"].startswith("Flank") for _k, _g, m in hf), [m for _k, _g, m in hf][-1])
_MSH.MSH1_ON = True
tf, LF, hf = free_scene("line2", ammo6=20.0, seconds=20)
check("... MSH1 on: with ammunition and a shield facing it, the flank shot at once (Flank, keep range)",
      any(m and m["name"].startswith("Flank") and m.get("keep_range_m") for _k, _g, m in hf), [m for _k, _g, m in hf][-1])
_MSH.MSH1_ON = _msh
T.FREE_FLANK_ON = True
_PKW.PHX1_ON = _phx
_BF.BF1_ON = _bf1
_CL.CMD6A_ON = _cmd6

if not os.path.isdir(KARTEN):
    print("SKIP  parts 4-5 (no twai_karten in %s)" % KARTEN)
    print("\nRESULT %s: %d errors" % ("OK" if not FAILS else "FAILED", len(FAILS)))
    sys.exit(1 if FAILS else 0)
import twai_stadt as S  # noqa: E402
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner"}


# ---------------------------------------------------------------- 4. wall archers come down before the melee
def defence_scene(down_on=True, climb_at=190, ticks=300):
    """As test_twai_z13z.defence_scene (G13u2-like: two towers at the West wall of Brundisium, a ram at the South gate):
    from climb_at the tower men stand on the wall at their docks and walk along the walkway to the nearest archers;
    missiles with skirmish on step away from enemies within 60 m only when they are below the wall (owner G13w5: on the
    wall they do not evade)."""
    T.SIEGE_WALL_DOWN_ON = down_on

    def un(uid, typ, x, z, men=150, width=20.0, alt=2.4, kind="inf"):
        return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
                "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
                "ammo": 2000 if "Archers" in typ else None, "range": 155 if "Archers" in typ else 0, "width": width,
                "idle": False, "alt": alt, "bearing": 270.0, "general": uid == "A1.1", "spear": "Militia" in typ}
    ow = SG.outward(city, (-160.0, 46.0))
    os_ = SG.outward(city, SG.walk_point(city, 56, -232))
    own = [un("A1.1", "GAR_Gre_Garrisoned_Hoplites", 118, 39), un("A1.10", "GAR_Gre_Local_Archers", -158, 45, 132, 11, 17.1),
           un("A1.11", "GAR_Gre_Local_Archers", -119, 90, 132, 11, 17.1), un("A1.12", "GAR_Gre_Local_Archers", -64, 146, 132, 37),
           un("A1.13", "GAR_Gre_Local_Archers", -162, 24, 132, 11, 17.1), un("A1.14", "GAR_Gre_Local_Archers", -94, 116, 39, 9, 17.1),
           un("A1.2", "GAR_Gre_Citizen_Militia", -94, 72), un("A1.3", "GAR_Gre_Citizen_Militia", -81, 85),
           un("A1.4", "GAR_Gre_Citizen_Militia", 44, 33), un("A1.5", "GAR_Gre_Armed_Citizens", -61, 74),
           un("A1.6", "GAR_Gre_Armed_Citizens", 65, 214), un("A1.7", "GAR_Gre_Armed_Citizens", -72, 103),
           un("A1.8", "GAR_Gre_Armed_Citizens", 26, 11), un("A1.9", "GAR_Gre_Armed_Citizens", -56, 110, 45)]
    d1, d2, gsp = (-160.0, 46.0), (-140.0, 66.0), (56.0, -232.0)

    def at(p, o, k):
        return (p[0] + o[0] * k, p[1] + o[1] * k)
    foes = [(un("E1.3", "Rom_Principes", *at(d1, ow, 230), width=7.0), at(d1, ow, 25)),
            (un("E1.2", "Rom_Triarii", *at(d2, ow, 240), width=7.0), at(d2, ow, 25)),
            (un("E1.4", "Rom_Hastati", *at(gsp, os_, 300), width=9.0), at(gsp, os_, 8)),
            (un("E1.5", "Rom_Hastati", *at(d1, ow, 290), width=25.0), at(d1, ow, 60)),
            (un("E1.6", "Rom_Hastati", *at(d2, ow, 290), width=25.0), at(d2, ow, 60)),
            (un("E1.7", "Rom_Hastati", *at(gsp, os_, 350), width=25.0), at(gsp, os_, 60)),
            (un("E1.1", "Rom_General", -380, 160, 75, 20.0, 2.4, "cav"), (-380.0, 160.0))]
    log, cur = [], [0]
    tt = T.Tactician(DB, log=lambda s: log.append((cur[0], s)))
    tt.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE: you defend the city"}
    tt.city, tt.city_ok, tt.place_fn = city, True, city.place_of
    exx = X.Executor()
    now_o, skirm, bad = {}, set(), []
    for tick in range(1, ticks):
        for u in own:
            near = [e for e, _p in foes if e["men"] > 0 and math.hypot(e["x"] - u["x"], e["z"] - u["z"]) < 60.0]
            if u["id"] in skirm and near and u["alt"] < 10:
                e = near[0]   # the game's skirmish below the wall: away from the enemy
                dx, dz = u["x"] - e["x"], u["z"] - e["z"]
                L = math.hypot(dx, dz) or 1.0
                u["x"], u["z"] = u["x"] + 3.0 * dx / L, u["z"] + 3.0 * dz / L
                continue
            o = now_o.get(u["id"])
            if not o or o[0] not in ("move", "zone", "attack"):
                continue
            if o[0] == "attack":
                tgt = next((e for e, _p in foes if e["id"] == o[1]), None)
                if tgt is None:
                    continue
                tx, tz = tgt["x"], tgt["z"]
            else:
                tx, tz = o[1], o[2]
            v = 2.5 if "Militia" in u["type"] or "Hoplites" in u["type"] else 4.0
            dx, dz = tx - u["x"], tz - u["z"]
            d = math.hypot(dx, dz)
            if d > 1.0:
                u["x"], u["z"] = u["x"] + dx * min(d, v) / d, u["z"] + dz * min(d, v) / d
            if o[0] == "zone":
                u["alt"] = 17.1 if math.hypot(u["x"] - tx, u["z"] - tz) < 6.0 else 2.4
            elif city.wall_dist(u["x"], u["z"]) > 6 or o[0] == "move":
                u["alt"] = 2.4
        for e, p in foes:
            dx, dz = p[0] - e["x"], p[1] - e["z"]
            d = math.hypot(dx, dz)
            if d > 0.5 and e["id"] != "E1.1" and not (tick >= climb_at and e["id"] in ("E1.2", "E1.3")):
                e["x"], e["z"] = e["x"] + dx * min(d, 1.35) / d, e["z"] + dz * min(d, 1.35) / d
            if tick == climb_at and e["id"] in ("E1.2", "E1.3"):
                e["x"], e["z"] = (-140.0, 66.0) if e["id"] == "E1.2" else (-160.0, 46.0)
                e["alt"], e["width"] = 17.1, 20.0
            if tick > climb_at and e["id"] in ("E1.2", "E1.3"):
                arch = [u for u in own if "Archers" in u["type"] and u["alt"] > 10]
                if arch:
                    a = min(arch, key=lambda u: math.hypot(u["x"] - e["x"], u["z"] - e["z"]))
                    dx, dz = a["x"] - e["x"], a["z"] - e["z"]
                    L = math.hypot(dx, dz)
                    if L > 3.0:
                        w = SG.walk_point(city, e["x"] + 1.35 * dx / L, e["z"] + 1.35 * dz / L) or (e["x"], e["z"])
                        e["x"], e["z"] = w
        sx = {"tick": tick, "units": [dict(u) for u in own] + [dict(e) for e, _p in foes if e["men"] > 0],
              "buildings": {}, "vehicles": {}, "caps": CAPS}
        sx["by_id"] = {u["id"]: u for u in sx["units"]}
        cur[0] = tick
        plan, abil = tt.step(sx)
        if plan:
            exx.set_plan(plan, sx)
        ords = exx.step(sx)
        for uid, o in ords.items():
            if o[0] != "keep":
                now_o[uid] = o
        for l in exx.order_lines(sx, ords) + abil:
            uid = l.split(",")[0][2:]
            if l.endswith(",skirmish,1"):
                skirm.add(uid)
            elif l.endswith(",skirmish,0"):
                skirm.discard(uid)
        # the fault: a missile unit on the wall that TWAI leaves alone ("keep") while enemy foot on the wall comes near
        for u in own:
            if "Archers" not in u["type"] or u["alt"] < 10:
                continue
            g = next((g for g in (tt.last_groups or []) if u["id"] in (g.get("units") or [])), None)
            dn = min((math.hypot(e["x"] - u["x"], e["z"] - u["z"]) for e, _p in foes
                      if e["men"] > 0 and e["alt"] > 10), default=1e9)
            if g is not None and g.get("task") == "keep" and T.SIEGE_WALL_THREAT_M <= dn <= T.SIEGE_WALL_DOWN_M:
                bad.append((tick, u["id"], round(dn)))
    T.SIEGE_WALL_DOWN_ON = True
    return tt, log, bad


print("--- 4. siege defence: missiles on the wall come down when enemy foot on the wall comes near")
tw, WL, WB = defence_scene()
down = [(tk, s) for tk, s in WL if "skirmish does not keep them out" in s]
check("missiles on the wall come down for enemy foot on the wall (%s)" % (down[:1],), down, [s for _t, s in WL if "come down" in s][:4])
check("no missile unit on the wall is left alone ('keep') with enemy foot on the wall 25-60 m away (%d ticks)" % len(WB),
      not WB, WB[:4])
tw0, WL0, WB0 = defence_scene(down_on=False)
check("old rule (SIEGE_WALL_DOWN_ON off) shows the G13w5 fault: archers kept on the wall while the enemy comes (%d ticks)"
      % len(WB0), len(WB0) > 0, WB0[:3])
upagain = [(tk, s) for tk, s in WL if "go up onto the wall" in s and tk > (down[0][0] if down else 9999)]
check("after coming down they are not sent up again while the enemy is on the wall (%s)" % upagain[:1], not upagain, upagain[:2])

# ---------------------------------------------------------------- 5. siege attack: carriers, direct dock, ram
print("--- 5. siege attack: carriers wait without a march order, occupy then dock, the ram by attack_building")
WALL_ALT, GROUND = 17.1, 2.4


def un(uid, typ, x, z, men=150, width=20.0, alt=GROUND, kind="inf", ammo=None, rng=0):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": ammo, "range": rng, "width": width, "idle": False, "alt": alt, "bearing": 0.0,
            "general": uid == "A1.1"}


def mkst(units, tick=3, phase="battle", vehicles=None, buildings=None):
    st = {"tick": tick, "phase": phase, "units": units, "buildings": buildings or {}, "vehicles": vehicles or {},
          "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in units}
    return st


LA = []
ta = T.Tactician(DB, log=LA.append)
ta.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
ta.city, ta.city_ok, ta.place_fn = city, True, city.place_of
SPEAR = "Rom_Hastati"
arm = [un("A1.1", "Rom_General", -423, 338, 48, kind="cav"), un("A1.6", SPEAR, -359, 128, 144, 9.0),
       un("A1.5", SPEAR, -380, 60, 144, 7.0)]
arm += [un("A1.%d" % i, SPEAR, -410 - 3 * (i - 7), 278 - 30 * (i - 7), 144, 30.0) for i in range(7, 14)]
foe = [un("E1.1", "Rom_General", 136, 37, 60, kind="cav"), un("E1.2", SPEAR, 140, 60, 150, 30.0)]
VEH = {4: {"x": -362.0, "z": 145.0}, 5: {"x": -383.0, "z": 77.0}}


def sto(units, tick, gate_h=1.0):
    return mkst([dict(u) for u in units], tick, vehicles=VEH, buildings={65: {"health": gate_h, "owner": 1.0}})


ta.step(sto(arm + foe, 1))
sa = ta.siege_attack
gate = sa.sector["gate"]
sa.kinds = dict(sa.kinds, **{"A1.6": "ram", "A1.5": "tower"})
sa.veh_crew, sa.veh_kind = {4: "A1.6", 5: "A1.5"}, {4: "ram", 5: "tower"}
sa.phase, sa.phase_t = "approach", 1
ga = sa.step(sto(arm + foe, 2), foe, set())
c6 = next((g for g in ga if "A1.6" in g["units"]), None)
c5 = next((g for g in ga if "A1.5" in g["units"]), None)
check("approach: carriers get the pure halt, not the free-form halt (a march to their own spot) (%s / %s)" % (
    c6 and c6["task"], c5 and c5["task"]), c6 and c5 and c6["task"] == "halt" and c6.get("pure") and c5.get("pure"), (c6, c5))
ex = X.Executor()
s2 = sto(arm + foe, 2)
ex.set_plan({"groups": ga}, s2)
l2 = [l for l in ex.order_lines(s2, ex.step(s2)) if l.startswith(("o=A1.6,", "o=A1.5,"))]
check("bridge lines for the carriers: 'halt' only, no move line (%s)" % l2,
      l2 and all(l.endswith(",halt") for l in l2), l2)
# the assault starts: the first order of each known crew is occupy
sa.phase, sa.phase_t = "assault", 10
first = {}
seq = []
for tk in range(10, 60):
    for u in arm:
        if u["id"] == "A1.6":
            u["x"], u["z"] = -360.0 + 0.0 * (tk - 10), 140.0   # the ram does not move (attack_building did nothing)
    gs = sa.step(sto(arm + foe, tk), foe, set())
    for uid in ("A1.5", "A1.6"):
        g = next((g for g in gs if uid in g["units"]), None)
        if g:
            first.setdefault(uid, g["task"])
            mine = [x for x in seq if x[0] == uid]
            if not mine or mine[-1][1] != g["task"]:
                seq.append((uid, g["task"]))
check("assault: the tower crew's first order is occupy, then assault (attack_building) (%s)" % [s for s in seq if s[0] == "A1.5"],
      first.get("A1.5") == "occupy" and ("A1.5", "assault") in seq and ("A1.5", "move") not in seq, seq)
check("the ram crew: occupy, then attack_building on the gate, no move order (%s)" % [s for s in seq if s[0] == "A1.6"][:4],
      first.get("A1.6") == "occupy" and ("A1.6", "assault") in seq and ("A1.6", "move") not in seq, seq)
check("log: occupies ... first, then directly the dock order", any("then directly the dock order" in s for s in LA)
      and any("then directly the ram order" in s for s in LA), [s for s in LA if "first" in s][-3:])
check("the ram that does not move in %d s goes to the game AI (release) (%s)" % (SG.ATT_RAM_DIRECT_S, seq[-1:]),
      ("A1.6", "release") in seq and sa.jobs["A1.6"].get("game"), [s for s in LA if "A1.6" in s][-2:])
# at the gate, ramming: it stays with TWAI while the gate's health falls
LA.clear()
sa.jobs["A1.6"] = {"what": "gate", "k": 65, "pos": tuple(gate["pos"]), "since": 60, "start_d": 280.0, "claimed": True,
                   "direct": 60}
for u in arm:
    if u["id"] == "A1.6":
        u["x"], u["z"] = gate["pos"][0] - 10.0, gate["pos"][1]
hs = []
for tk in range(61, 130):
    h = max(0.1, 1.0 - 0.01 * (tk - 61))
    gs = sa.step(sto(arm + foe, tk, gate_h=h), foe, set())
    g = next((g for g in gs if "A1.6" in g["units"]), None)
    hs.append(g and g["task"])
check("a ram that rams (gate health falling) stays with TWAI's attack_building (%s)" % sorted(set(hs)),
      set(hs) == {"assault"}, sorted(set(hs)))
sa.jobs["A1.6"] = {"what": "gate", "k": 65, "pos": tuple(gate["pos"]), "since": 130, "start_d": 280.0, "claimed": True,
                   "direct": 130}
hs = []
for tk in range(131, 175):
    gs = sa.step(sto(arm + foe, tk, gate_h=1.0), foe, set())
    g = next((g for g in gs if "A1.6" in g["units"]), None)
    hs.append(g and g["task"])
check("a ram at the gate that does not ram for %d s goes to the game AI (%s)" % (SG.ATT_RAM_GATE_S, hs[-1]),
      hs[-1] == "release" and any("stood %d s at the gate" % SG.ATT_RAM_GATE_S in s for s in LA), hs[-3:])

# ---------------------------------------------------------------- 6. record: the game AI deploys the defence
print("--- 6. record 09.11. 08:47 (game AI defends Brundisium): it deploys at the start, TWAI keeps that")
import twai_deploy as DP  # noqa: E402
rtxt = open(os.path.join(HERE, "testdata", "g13r2_record_def.txt"), encoding="utf-8").read()
rt = []
for b in rtxt.split("\n# "):
    b = b.split("\n", 1)[1] if "\n" in b else ""
    sx = X.parse_state(b if b.endswith("\n") else b + "\n")
    if sx:
        sx["caps"] = set(CAPS) | {"teleport", "sa"}
        rt.append(sx)
dep = [x for x in rt if x.get("phase") == "deploy"]
bat = [x for x in rt if x.get("phase") == "battle"]
arch = ("A1.10", "A1.11", "A1.12", "A1.13", "A1.14")
check("in the deployment the defenders stand in a placeholder block on the ground (%d ticks)" % len(dep),
      dep and all((dep[-1]["by_id"][a].get("alt") or 0) < 5 for a in arch))
up0 = [a for a in arch if (bat[0]["by_id"][a].get("alt") or 0) > 10]
check("at the first battle tick the game has put every archer unit on the wall (%s)" % up0, len(up0) == len(arch), up0)
LD = []
td = T.Tactician(DB, log=LD.append)
td.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE: you defend the city"}
td.city, td.city_ok, td.place_fn = city, True, city.place_of
dpl = DP.Deployer(td, None, LD.append)
dl = [l for x in dep for l in dpl.step(x)]
check("DEPLOY_SIEGE_GAME: TWAI gives no deployment order (%s)" % dl[:2], DP.DEPLOY_SIEGE_GAME and not dl, dl[:3])
check("log says why", any("the game AI deploys the defence" in s for s in LD), LD[:2])
exr = X.Executor()
moved = []
for x in bat[:25]:
    plan, abil = td.step(x)
    if plan:
        exr.set_plan(plan, x)
    for l in exr.order_lines(x, exr.step(x)):
        uid, cmd = l[2:].split(",")[:2]
        if uid in arch and cmd in ("move", "zone") and ",44" not in l and ",13" not in l:
            u = x["by_id"][uid]
            near = min(math.hypot(u["x"] + 160.0, u["z"] - 46.0), math.hypot(u["x"] + 140.0, u["z"] - 66.0))
            if near < 160.0:
                moved.append((x["tick"], l))
check("the archers the game put on the wall near the attack keep their places (no march or zone order except the "
      "long line) (%s)" % moved[:2], not moved, moved[:3])

print("\nRESULT %s: %d errors" % ("OK" if not FAILS else "FAILED", len(FAILS)))
sys.exit(1 if FAILS else 0)
