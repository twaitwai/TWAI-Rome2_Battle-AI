"""test_twai_cmd4e.py - CMD4e (twai_cmdharass.py): in the stand-off the cavalry leader sends its missile riders out to
throw and back to their slot. Full Tactician.step scenes (positions in metres, types from twai_units.json); the army
goal is pinned to "break the stand-off" (twai_cmdgoal.army_goal) as in game test 20261206_000910 battle 2.
Start: python twai_dev\\tests\\test_twai_cmd4e.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, this scene asserts the old CS1 bar 2.0; the live KU1 bars are tested in test_twai_ku1_live_1512
import math
import os

import twai_cmdcav as C4
import twai_cmdgoal as CG
import twai_cmdharass as HX
import twai_cmdroute as R8
import twai_easykill as EK
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# A1.1 general; A1.2, A1.3 line 1; A1.7 line 2; A1.5, A1.6 Campanian riders (missile_cav, javelins, ammo 100) and
# A1.4 Equites (shock_cav) wait on the left (hammer_left); E1.2, E1.3 his hoplites 200 m ahead (the stand-off);
# E1.6 Gre_Light_Cav far off (900 m), later near.
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Gre_Hoplites", "inf"), "A1.4": ("Rom_Equites", "cav"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "A1.6": ("AOR_9_Campanian_Cav", "cav"), "A1.7": ("Rom_Principes_Early_Allied", "inf"),
         "E1.2": ("Gre_Hoplites", "inf"), "E1.3": ("Gre_Hoplites", "inf"), "E1.6": ("Gre_Light_Cav", "cav")}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.5": "hammer_left",
         "A1.6": "hammer_left", "A1.7": "line2"}
POS = {"A1.1": (0, -70), "A1.2": (-40, 0), "A1.3": (40, 0), "A1.7": (0, -30), "A1.4": (-140, 0), "A1.5": (-110, 0),
       "A1.6": (-80, 0), "E1.2": (-40, 200), "E1.3": (40, 200), "E1.6": (500, 700)}
RIDERS = ("A1.5", "A1.6")
T.H1_ON = False   # the H1 level store needs a live game (stub below), as test_twai_cmd7b
EK.EK1_ON = False   # GT2 EK1 would charge a lone enemy rider; these scenes test the stand-off sorties (as test_twai_cmd4)


class H1:
    def score(self, uid):
        return None
    level = score

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def unit(uid, x, z, men=None, ammo=100.0):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": (men or {}).get(uid, 100), "routing": False,
            "moving": False, "visible": True, "ammo": ammo if uid in RIDERS else None, "general": uid == "A1.1",
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def mover(rider_at=None):
    """A1.5 and A1.6 ride 20 m a tick to their move target or up to 60 m (inside javelin range) of their attack target;
    the enemy rider E1.6 jumps to rider_at = (tick, pos)."""
    def mv(k, P, tt):
        out = {}
        for uid in RIDERS:
            g = next((x for x in (getattr(tt, "last_groups", None) or []) if uid in x["units"]), None)
            tgt, stop = None, 0.0
            if g and g.get("task") == "move" and g.get("to"):
                tgt = g["to"]
            elif g and g.get("task") == "attack" and g.get("target") in P:
                tgt, stop = P[g["target"]], 60.0
            if tgt:
                x, z = P[uid]
                d = math.hypot(tgt[0] - x, tgt[1] - z)
                if d > stop:
                    s = min(1.0, min(20.0, d - stop) / d)
                    out[uid] = (x + (tgt[0] - x) * s, z + (tgt[1] - z) * s)
        if rider_at and k >= rider_at[0]:
            out["E1.6"] = rider_at[1]
        return out
    return mv


def run(on, ticks=12, pos=None, standoff=True, move=None, men=None, ammo=100.0):
    old, keep = HX.CMD4E_ON, CG.army_goal
    HX.CMD4E_ON = on
    if standoff:
        CG.army_goal = lambda tac, now, board=None: ("break the stand-off", "test stand-off")
    lg, out = [], []
    try:
        tt = T.Tactician(DB, log=lg.append)
        tt.anchor, tt.face, tt.front_ref = (0.0, 0.0), (0.0, 300.0), None
        tt.plan, tt.roles = {"intent": "x", "posture": "attack"}, dict(ROLES)
        tt.phase, tt.phase_since, tt.battle = "hold", 0, {"kind": "field", "ai": "attacker"}
        tt.init_men = {k: 100 for k in POS}
        tt.gabil.avail, tt.gabil.known, tt.h1 = {}, True, H1()
        P = dict(POS, **(pos or {}))
        for k in range(ticks):
            if move:
                P.update(move(k, P, tt))
            us = [unit(uid, x, z, men, ammo) for uid, (x, z) in P.items()]
            st = {"tick": 300 + k, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
            tt.step(st)
            row = {"tick": 300 + k, "cav": ((tt.board or {}).get("goal") or {}).get("formations", {}).get("cavalry"),
                   "ans": C4.answers(tt, "E1.6", 300 + k)}
            for uid in RIDERS + ("A1.4",):
                g = next((x for x in tt.last_groups if uid in x["units"]), None) or {}
                row[uid] = {"name": g.get("name"), "task": g.get("task"), "target": g.get("target"), "to": g.get("to"),
                            "keep": g.get("keep_range_m"), "melee": g.get("melee"), "pos": P[uid]}
            out.append(row)
    finally:
        HX.CMD4E_ON, CG.army_goal = old, keep
    return tt, out, lg


def c4e(lg):
    return [x for x in lg if x.startswith("CMD4e")]


def names(out, uid):
    return [o[uid]["name"] for o in out]


# ---------------------------------------------------------------- 1. board and defaults
by = {u["id"]: u for u in [unit(k, *v) for k, v in POS.items()]}
tb = T.Tactician(DB, log=lambda s: None)
F = {"members": ["A1.4", "A1.5", "A1.6"]}
check("1 board: the stand-off gives a cavalry formation with a missile rider 'skirmish <main>', else unchanged",
      HX.task(tb, {"by_id": by}, F, "break the stand-off", "left", "hammer left") == "skirmish left"
      and HX.task(tb, {"by_id": by}, F, "attack", "left", "hammer left") == "hammer left"
      and HX.task(tb, {"by_id": by}, {"members": ["A1.4"]}, "break the stand-off", "left", "wait") == "wait")
by0 = {k: dict(v, ammo=0.0) if k in RIDERS else v for k, v in by.items()}
HX.CMD4E_ON = False
off_task = HX.task(tb, {"by_id": by}, F, "break the stand-off", "left", "hammer left")
HX.CMD4E_ON = True
check("2 board: no ammunition or switch off keeps the old task",
      HX.task(tb, {"by_id": by0}, F, "break the stand-off", "left", "hammer left") == "hammer left"
      and off_task == "hammer left", off_task)
check("3 defaults", (HX.CMD4E_ON, HX.CMD4E_SAFE_M, HX.CMD4E_ABORT_M, HX.CMD4E_REACH_M, HX.CMD4E_PAD_M,
                     HX.CMD4E_FIRE_S, HX.CMD4E_OUT_S, HX.CMD4E_REST_S, HX.CMD4E_AT_M, HX.CMD4E_BACK_S,
                     HX.CMD4E_FRESH_S)
      == (True, 250.0, 150.0, 400.0, 10.0, 20, 60, 15, 30.0, 40, 2))

# ---------------------------------------------------------------- 2. switch off: the riders wait (battle 2)
t_off, o_off, l_off = run(False, ticks=14, move=mover())
check("4 off: the missile riders wait in 'Hammer left waits' every tick (battle 2)",
      all(n == "Hammer left waits" for uid in RIDERS for n in names(o_off, uid)),
      {uid: sorted(set(names(o_off, uid))) for uid in RIDERS})
check("5 off: no 'skirmish' task, no CMD4e line, no CMD4e memory",
      not str(o_off[-1]["cav"]).startswith("skirmish") and not c4e(l_off) and "_cmd4e" not in vars(t_off),
      (o_off[-1]["cav"], c4e(l_off)))

# ---------------------------------------------------------------- 3. switch on: ride out, throw, ride back, rest
t_on, o_on, l_on = run(True, ticks=56, move=mover())
out1 = o_on[1]["A1.5"]
check("6 on: board task 'skirmish', A1.5 rides out on E1.2 (CMD4 attack with keep_range_m: SK1 fire mode)",
      str(o_on[-1]["cav"]).startswith("skirmish") and out1["name"] == "Cav group A1.5 skirmishes E1.2"
      and out1["task"] == "attack" and out1["target"] == "E1.2" and out1["keep"] and not out1["melee"], out1)
check("7 on: log 'rides out on E1.2 (no free enemy rider within 250 m)'",
      any(x == "CMD4e: A1.5 rides out on E1.2 (no free enemy rider within 250 m)" for x in l_on), c4e(l_on)[:3])
check("8 on: the Equites (shock_cav) make no sortie (they wait, or MC1 sends them as the riders' cover)",
      not any(x.startswith("CMD4e: A1.4") for x in l_on)
      and set(names(o_on, "A1.4")) <= {"Hammer left waits", "Cover MC1 A1.5", "Cover MC1 A1.6"},
      sorted(set(names(o_on, "A1.4"))))
back = next((o for o in o_on if o["A1.5"]["name"] == "Cav group A1.5 rides back"), None)
check("9 on: after CMD4E_FIRE_S in range it rides back to its slot ('volleys done')",
      back is not None and back["A1.5"]["task"] == "move"
      and any("CMD4e: A1.5 rides back (volleys done (20 s in range))" == x for x in l_on), c4e(l_on))
check("10 on: back at the slot it rests, then (CMD4E_REST_S later) rides out again",
      any(x == "CMD4e: A1.5 rests at its slot" for x in l_on)
      and sum(1 for x in l_on if x.startswith("CMD4e: A1.5 rides out")) == 2, c4e(l_on))
now = 300 + 12
t_h, o_h, l_h = run(True, ticks=13, move=mover())
check("11 CMD8a: H2 yields A1.5 to the cavalry leader while it is out (CMD4e sortie on E1.2)",
      R8.holder(t_h, "A1.5", "H2", now) == ("cavalry", "CMD4e sortie on E1.2"), R8.holder(t_h, "A1.5", "H2", now))

# ---------------------------------------------------------------- 4. an enemy rider comes near: abort, ride back
strong = {"E1.6": 400}   # too strong to screen (CMD4 stays in hold): CMD4e must abort on its own
t_r, o_r, l_r = run(True, ticks=20, move=mover((8, (-150, 150))), men=strong)
check("12 rider near: A1.5 aborts and rides back ('rides back (E1.6 88 m)')",
      any(x.startswith("CMD4e: A1.5 rides back (E1.6 ") for x in l_r), c4e(l_r))
after = [o for o in o_r if o["tick"] >= 308]
check("13 rider near: no sortie order after the abort (ride back, SV1 escape or wait only)",
      not any((o["A1.5"]["name"] or "").startswith("Cav group A1.5 skirmishes") for o in after),
      names(after, "A1.5"))
t_s, o_s, l_s = run(True, ticks=20, move=mover(), pos={"E1.6": (-150, 150)}, men=strong)
check("14 rider within CMD4E_SAFE_M from the start: no sortie at all",
      not any(x.startswith("CMD4e: A1.5 rides out") for x in l_s), c4e(l_s))
check("15 ML1 respected: a CMD4e sortie never counts as CMD4's answer to E1.6 (ML1 keeps protecting missile foot)",
      not any(o["ans"] for o in o_r + o_on), [o["ans"] for o in o_r])
weak = run(True, ticks=14, move=mover((8, (-150, 150))))
check("16 a weak rider near: CMD4a screens it, CMD4e hands its riders over ('leaves the skirmish')",
      any("cavalry group screens against E1.6" in x for x in weak[2])
      and any(x.startswith("CMD4e: A1.5 leaves the skirmish") for x in weak[2]), c4e(weak[2]))

# ---------------------------------------------------------------- 5. ammunition, goal, full step guards
t_z, o_z, l_z = run(True, ticks=10, move=mover(), ammo=0.0)
check("17 no ammunition: no 'skirmish' task, no sortie",
      not c4e(l_z) and not str(o_z[-1]["cav"]).startswith("skirmish"), (o_z[-1]["cav"], c4e(l_z)))
t_n1, o_n1, l_n1 = run(True, ticks=10, standoff=False, move=mover())
t_n0, o_n0, l_n0 = run(False, ticks=10, standoff=False, move=mover())
check("18 no stand-off goal: switch on and off give the same groups for 10 ticks",
      [[o[u] for u in RIDERS + ("A1.4",)] for o in o_n1] == [[o[u] for u in RIDERS + ("A1.4",)] for o in o_n0]
      and not c4e(l_n1))
errs = [x for x in l_on + l_r + l_s + weak[2] if " error" in x.split(":")[0]]
check("19 full Tactician.step on: no error line of any module", not errs, errs[:3])
extra = set(vars(t_on)) - set(vars(t_off))
check("20 full Tactician.step: switch on adds only its memory tac._cmd4e", extra == {"_cmd4e"}, extra)
bl = []
b = T.Tactician(DB, log=bl.append)
b.board = {"goal": {"army": "break the stand-off", "formations": {"cavalry": "skirmish left"}}, "tick": 5}
b._cmd4 = {"state": "hold"}
for _ in range(3):   # no field ctx: twai_cavhold.Ctx on an empty state raises inside _apply
    HX.apply(b, {"tick": 5}, None, None)
check("21 never raises: a broken call gives one 'CMD4e error' line per battle",
      sum(1 for x in bl if x.startswith("CMD4e error")) == 1, bl)

if fails:
    print("RESULT cmd4e: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT cmd4e: OK (0 errors)")
