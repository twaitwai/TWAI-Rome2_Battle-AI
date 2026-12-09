"""test_twai_cmd7c.py - CMD7c (twai_cmdshoot.py): in the stand-off the missile leader shoots from a covered spot.
Full Tactician.step scenes (positions in metres, types from twai_units.json); the army goal is pinned to
"break the stand-off" (twai_cmdgoal.army_goal) as in game test 20261206_000910 battle 2.
Start: python twai_dev\\tests\\test_twai_cmd7c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_alone as AL
import twai_cmdgoal as CG
import twai_cmdroute as R8
import twai_cmdshoot as CM7C
import twai_escortleash as ML
import twai_mcover as MC
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# A1.1 general; A1.2 to A1.4 principes (line 1, 60 m apart); A1.10 Lucanian javelin foot (javelin_inf, 85 m) behind
# the centre; E1.1 Gre_Light_Cav (a free enemy rider 330 m off, inside MC_THREAT_CAV_M); E1.2 his foot 130 m ahead
# (out of reach from any covered spot); E1.3 Gallic swordsmen 30 m ahead of our left wing, beyond the line end.
TYPES = {"A1.1": "Rom_General", "A1.2": "Rom_Principes_Early_Allied", "A1.3": "Rom_Principes_Early_Allied",
         "A1.4": "Rom_Principes_Early_Allied", "A1.10": "AOR_10_Sicily_Lucanian_Light_Infantry",
         "E1.1": "Gre_Light_Cav", "E1.2": "Aux_Ita_Socii_Extraordinarii", "E1.3": "Gal_Shortswordsmen"}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.10": "missile"}
POS = {"A1.1": (0, -80), "A1.2": (-60, 0), "A1.3": (0, 0), "A1.4": (60, 0), "A1.10": (0, -30),
       "E1.1": (150, 300), "E1.2": (0, 130), "E1.3": (-170, 30)}
T.H1_ON = False   # the H1 level store needs a live game (stub below), as test_twai_cmd7b


class H1:
    def score(self, uid):
        return None
    level = score

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def unit(uid, x, z, ammo=600.0):
    typ = TYPES[uid]
    kind = "cav" if T.is_cav(DB.role_of({"type": typ})) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 100, "routing": False, "moving": False,
            "visible": True, "ammo": ammo if uid == "A1.10" else None, "general": uid == "A1.1", "width": None,
            "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def walker(rider_at=None):
    """A1.10 walks 15 m a tick towards its move target; the rider E1.1 jumps to rider_at = (tick, pos)."""
    def mv(k, P, tt):
        out = {}
        g = next((x for x in (getattr(tt, "last_groups", None) or []) if "A1.10" in x["units"]), None)
        if g and g.get("task") == "move" and g.get("to"):
            x, z = P["A1.10"]
            tx, tz = g["to"]
            d = math.hypot(tx - x, tz - z)
            s = min(1.0, 15.0 / d) if d > 0 else 0.0
            out["A1.10"] = (x + (tx - x) * s, z + (tz - z) * s)
        if rider_at and k >= rider_at[0]:
            out["E1.1"] = rider_at[1]
        return out
    return mv


def run(on, ticks=12, pos=None, standoff=True, move=None, phase="hold", ammo=600.0):
    old, keep = CM7C.CMD7C_ON, CG.army_goal
    CM7C.CMD7C_ON = on
    if standoff:
        CG.army_goal = lambda tac, now, board=None: ("break the stand-off", "test stand-off")
    lg, out = [], []
    try:
        tt = T.Tactician(DB, log=lg.append)
        tt.anchor, tt.face, tt.front_ref = (0.0, 0.0), (0.0, 300.0), None
        tt.plan, tt.roles = {"intent": "x", "posture": "attack"}, dict(ROLES)
        tt.phase, tt.phase_since, tt.battle = phase, 0, {"kind": "field", "ai": "attacker"}
        tt.init_men = {k: 100 for k in POS}
        tt.gabil.avail, tt.gabil.known, tt.h1 = {}, True, H1()
        P = dict(POS, **(pos or {}))
        for k in range(ticks):
            if move:
                P.update(move(k, P, tt))
            us = [unit(uid, x, z, ammo) for uid, (x, z) in P.items()]
            tt.step({"tick": 300 + k, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us},
                     "buildings": {}})
            g = next((x for x in tt.last_groups if "A1.10" in x["units"]), None) or {}
            out.append({"name": g.get("name"), "task": g.get("task"), "target": g.get("target"), "to": g.get("to"),
                        "keep": g.get("keep_range_m"), "pos": P["A1.10"], "tick": 300 + k,
                        "miss": ((tt.board or {}).get("goal") or {}).get("formations", {}).get("missiles")})
    finally:
        CM7C.CMD7C_ON, CG.army_goal = old, keep
    return tt, out, lg


def c7(lg):
    return [x for x in lg if x.startswith("CMD7c")]


# ---------------------------------------------------------------- 1. board and defaults
check("1 board: the stand-off gives the missiles 'shoot <main>', other goals keep 'support'",
      CM7C.task("break the stand-off", "left", "support left") == "shoot left"
      and CM7C.task("break the stand-off", None, "support centre") == "shoot centre"
      and CM7C.task("attack", "left", "support left") == "support left")
CM7C.CMD7C_ON = False
off_task = CM7C.task("break the stand-off", "left", "support left")
CM7C.CMD7C_ON = True
check("2 board: switch off keeps 'support'", off_task == "support left", off_task)
check("3 defaults", (CM7C.CMD7C_ON, CM7C.CMD7C_END_M, CM7C.CMD7C_PAD_M, CM7C.CMD7C_AT_M, CM7C.CMD7C_RUN_M,
                     CM7C.CMD7C_KEEP_S, CM7C.CMD7C_FRESH_S, CM7C.CMD7C_SAY_S)
      == (True, 25.0, 10.0, 15.0, 60.0, 10, 2, 30))

# ---------------------------------------------------------------- 2. switch off: the idle missiles of battle 2
t_off, o_off, l_off = run(False)
check("4 off: ML1 keeps A1.10 covered behind the foot every tick, it never shoots (battle 2)",
      all(o["name"] == "Missiles covered A1.10" and o["task"] != "attack" for o in o_off[1:]),
      [(o["name"], o["task"]) for o in o_off])
check("5 off: board task 'support', no CMD7c line, no CMD7c memory",
      o_off[-1]["miss"].startswith("support") and not c7(l_off) and "cmd7c" not in (t_off._cmd1 or {}),
      (o_off[-1]["miss"], c7(l_off)))

# ---------------------------------------------------------------- 3. switch on: walk to the line end, then shoot
t_on, o_on, l_on = run(True, ticks=16, move=walker())
first = next((o for o in o_on if o["name"] == "Missiles shoot A1.10"), {})
check("6 on: board task 'shoot', A1.10 walks to the left line end (move, after ML1's ML1B_HOLD_S hold)",
      o_on[-1]["miss"].startswith("shoot") and first.get("task") == "move" and first["to"] is not None
      and first["to"][0] < -60 - CM7C.CMD7C_END_M + 1 and abs(first["to"][1]) <= 10
      and first["tick"] - 300 <= ML.ML1B_HOLD_S + 2, first)
check("7 on: log 'walks to the left end to shoot E1.3'",
      any("A1.10 walks to the left end to shoot E1.3" in x for x in l_on), c7(l_on))
shot = [o for o in o_on if o["task"] == "attack" and o["target"] == "E1.3"]
check("8 on: at the spot it shoots E1.3 (attack, keep_range_m 70; the engine's own order is kept there)",
      bool(shot) and shot[-1] is o_on[-1] and shot[-1]["keep"] == 70
      and (shot[-1]["name"] or "").startswith("Missiles"), o_on[-1])
sp = shot[-1]["pos"] if shot else (0.0, 0.0)
cover = min(math.hypot(sp[0] - x, sp[1] - z) for x, z in (POS["A1.2"], POS["A1.3"], POS["A1.4"]))
check("9 on: the spot is covered (own line 1 foot within MC_COVER_M) and in range of E1.3",
      cover <= MC.MC_COVER_M and math.hypot(sp[0] - POS["E1.3"][0], sp[1] - POS["E1.3"][1])
      <= DB.get(TYPES["A1.10"])["missile"]["range"], (sp, cover))
check("10 ML1 respected: with E1.1 free the spot lies no further ahead than ML1's tolerance",
      sp[1] <= ML.ML1_TOL_M - ML.ML1B_HYST_M + 0.5, sp)
check("11 no ML1 'covered' order after it reached the line end",
      not any(o["name"] == "Missiles covered A1.10" for o in o_on if o["tick"] >= shot[0]["tick"]) if shot else False,
      [o["name"] for o in o_on])
now = o_on[-1]["tick"]
check("12 CMD8a: H2 yields A1.10 to the missile leader (CMD7c shoots E1.3)",
      R8.holder(t_on, "A1.10", "H2", now) == ("missiles", "CMD7c shoots E1.3"), R8.holder(t_on, "A1.10", "H2", now))
check("13 CMD7b: no pull back while it shoots from its spot (twai_cmdshoot.spot is the firing spot)",
      CM7C.spot(t_on, "A1.10", now) is not None and not any((o["name"] or "").startswith("Missiles back")
                                                            for o in o_on), CM7C.spot(t_on, "A1.10", now))

# ---------------------------------------------------------------- 4. an enemy rider comes near: hands off, ML1 covers
t_r, o_r, l_r = run(True, ticks=22, move=walker((16, (-200, 60))))
check("14 rider near: CMD7c gives the unit up ('no covered shot ... E1.1 near, hands off')",
      any("A1.10 no covered shot" in x and "E1.1 near, hands off" in x for x in l_r), c7(l_r))
check("15 rider near: ML1 takes it behind the foot again ('Missiles covered A1.10'), no CMD7c group",
      o_r[-1]["name"] == "Missiles covered A1.10" and CM7C.held(t_r, "A1.10", o_r[-1]["tick"]) is None,
      o_r[-1])

# ---------------------------------------------------------------- 5. ALN1 and ammunition
t_a, o_a, l_a = run(True, ticks=8, pos={"E1.3": (-140, 55)})
check("16 ALN1 respected: E1.3 55 m ahead of the line front at no local value is not shot at",
      not any(o["name"] == "Missiles shoot A1.10" for o in o_a) and any("no covered shot" in x for x in l_a)
      and AL.ALN1_AHEAD_M < 55, ([o["name"] for o in o_a], c7(l_a)))
t_z, o_z, l_z = run(True, ticks=8, move=walker(), ammo=0.0)
check("17 no ammunition: no CMD7c group, no CMD7c pick",
      not any(o["name"] == "Missiles shoot A1.10" for o in o_z) and CM7C.held(t_z, "A1.10", o_z[-1]["tick"]) is None,
      [o["name"] for o in o_z])

# ---------------------------------------------------------------- 6. phase, goal, full step guards
t_e, o_e, l_e = run(True, ticks=6, phase="engage")
check("18 phase engage: CMD7c stays out (CMD7a's phase)", not c7(l_e)
      and not any(o["name"] == "Missiles shoot A1.10" for o in o_e), c7(l_e))
t_n1, o_n1, l_n1 = run(True, ticks=10, standoff=False, move=walker())
t_n0, o_n0, l_n0 = run(False, ticks=10, standoff=False, move=walker())
check("19 no stand-off goal: switch on and off give the same groups for 10 ticks",
      [(o["name"], o["task"], o["target"], o["to"]) for o in o_n1]
      == [(o["name"], o["task"], o["target"], o["to"]) for o in o_n0] and not c7(l_n1))
errs = [x for x in l_on + l_r + l_a + l_e if " error" in x.split(":")[0]]
check("20 full Tactician.step on: no error line of any module", not errs, errs[:3])
off_attrs = set(vars(t_off)) ^ set(vars(t_on))
check("21 full Tactician.step: switch on adds no tactician attribute (memory nested in tac._cmd1)",
      not off_attrs and "cmd7c" in t_on._cmd1, off_attrs)


bl = []
b = T.Tactician(DB, log=bl.append)   # a board without its formations: twai_cmdmiss._members raises
b.phase, b.battle = "hold", {"kind": "field", "ai": "attacker"}
b.board = {"goal": {"army": "break the stand-off", "formations": {"missiles": "shoot left"}}, "tick": 5}
b._cmd1 = {}   # a fresh board means CMD1 ran: its memory exists
for _ in range(3):
    CM7C.shoot(b, {"tick": 5}, {"id": "A1.10"}, [], [], 85.0, (0.0, 1.0), (1.0, 0.0))
check("22 never raises: a broken tactician gives one 'CMD7c error' line per battle",
      sum(1 for x in bl if x.startswith("CMD7c error")) == 1, bl)

if fails:
    print("RESULT cmd7c: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT cmd7c: OK (0 errors)")
