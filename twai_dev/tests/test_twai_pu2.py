"""test_twai_pu2.py - PU2: the cavalry leader rides down routers (twai_pursuit2.py, called by twai_cmdcav.apply).
Frame of test_twai_cmd4.py. Owner 24.11. (game test 20261124_000650): routers with more men first, then the nearer
ones; riders out of javelins count; a rider keeps its router until it is done, then takes the next; a rallied router
is a normal enemy. Synthetic states: line 1 at z 0, fwd +z, lat +x.
Start: python twai_dev/tests/test_twai_pu2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_pursuit2 as _P2PIN   # noqa: E402
_P2PIN.PU2_PLAYER_HOPELESS_ON = False   # PU2 fix 14.12.: this file expects riders that chase routers; the gate itself is tested in test_twai_pu2_hopeless.py
import copy
import json
import os

import twai_cmdcav as C4
import twai_pursuit2 as P2
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# A1.1 general; A1.2, A1.3 line 1; A1.4 Equites (shock_cav); A1.5, A1.6 Campanian (missile_cav, A1.5 out of javelins);
# E1.1 Gre_Royal_Cav (enemy shock rider); E1.2 to E1.4 principes routers; E1.5 a pike block.
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Equites", "cav"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "A1.6": ("AOR_9_Campanian_Cav", "cav"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Rom_Principes_Early_Allied", "inf"),
         "E1.3": ("Rom_Principes_Early_Allied", "inf"), "E1.4": ("Rom_Principes_Early_Allied", "inf"),
         "E1.5": ("Gre_Bronze_Shield_Pike", "inf")}
MEN = {"A1.1": 60, "A1.2": 150, "A1.3": 150, "A1.4": 100, "A1.5": 100, "A1.6": 100, "E1.1": 60, "E1.2": 150,
       "E1.3": 40, "E1.4": 80, "E1.5": 150}
INIT = dict(MEN)
AMMO = {"A1.5": 0.0, "A1.6": 100.0}


def unit(uid, x, z, men=None, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN[uid] if men is None else men,
         "routing": uid in ("E1.2", "E1.3", "E1.4"), "moving": False, "visible": True, "ammo": AMMO.get(uid),
         "general": uid.endswith(".1"), "width": None, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, **kw):
    us = [unit(k, v[0], v[1], **dict(kw.get(k, {}))) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, phase="pursuit"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.5": "hammer_left",
               "A1.6": "hammer_right"}
    t.phase, t.phase_since, t.step_since = phase, 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.init_men = dict(INIT)
    return t


def mv(name, uid, x, z):
    return {"name": name, "units": [uid], "task": "move", "to": [x, z], "shape": "free",
            "positions": [{"unit": uid, "x": x, "z": z}]}


GROUPS = [mv("Hammer left A1.4", "A1.4", -100.0, 100.0), mv("Hammer left A1.5", "A1.5", -60.0, 100.0),
          mv("Hammer right A1.6", "A1.6", 60.0, 100.0), mv("General", "A1.1", 0.0, -70.0),
          {"name": "Line 1", "units": ["A1.2", "A1.3"], "task": "halt"}]
LINE = {"A1.1": (0, -70), "A1.2": (-40, 0), "A1.3": (40, 0)}


def run(t, st, groups=None):
    gs = copy.deepcopy(GROUPS if groups is None else groups)
    gs = [g for g in gs if all(u in st["by_id"] for u in g["units"])]
    C4.apply(t, st, gs, t.foes(st))
    return gs


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


def chase(gs, uid):
    g = holder(gs, uid)
    return g.get("target") if g.get("pursue") and g.get("name") == "Pursuit %s" % uid else None


def pu2(logs):
    return [x for x in logs if x.startswith("PU2")]


OLD = (P2.PU2_ON, C4.CMD4_ON)
P2.PU2_ON = C4.CMD4_ON = True

print("--- 1. priority: men left first, then nearness")
lg = []
t = tactician(lg)
S1 = dict(LINE, **{"A1.4": (-100, 60), "E1.3": (-80, 150), "E1.4": (50, 250)})
gs = run(t, scene(100, S1))
check("1 one rider, near E1.3 (40 men) and far E1.4 (80 men): it rides down E1.4 (more men first)",
      chase(gs, "A1.4") == "E1.4" and holder(gs, "A1.4").get("run") and holder(gs, "A1.4").get("task") == "attack",
      holder(gs, "A1.4"))
check("2 log in CMD style with men, distance and the next router",
      "PU2: cavalry A1.4 rides down E1.4 (80 men left, 242 m), next E1.3" in lg, pu2(lg))
t = tactician([])
gs = run(t, scene(100, S1, **{"E1.3": {"men": 80}}))
check("3 equal men (80, 80): the nearer router E1.3 first", chase(gs, "A1.4") == "E1.3", holder(gs, "A1.4"))

print("--- 2. riders out of javelins, one pursuer per router, a second for a router with many men")
lg = []
t = tactician(lg)
S2 = dict(S1, **{"A1.5": (-60, 60)})
gs = run(t, scene(100, S2))
check("4 missile rider A1.5 without ammunition pursues (no SR1 ammunition exclusion for routers)",
      chase(gs, "A1.5") in ("E1.3", "E1.4") and not any("A1.5" in x and "ammunition" in x for x in lg),
      (holder(gs, "A1.5"), lg))
check("5 two riders, two routers: one pursuer each", {chase(gs, "A1.4"), chase(gs, "A1.5")} == {"E1.3", "E1.4"},
      (holder(gs, "A1.4"), holder(gs, "A1.5")))
t = tactician([])
S3 = dict(S2, **{"A1.6": (20, 60)})
gs = run(t, scene(100, S3, **{"E1.4": {"men": 130}}))
tg = [chase(gs, u) for u in ("A1.4", "A1.5", "A1.6")]
check("6 three riders: the left over rider is the second on E1.4 (130 men > 100 of its rider), not on E1.3 (40)",
      tg.count("E1.4") == 2 and tg.count("E1.3") == 1, tg)

print("--- 3. sticky chase, then the next router")
lg = []
t = tactician(lg)
run(t, scene(100, S1))
gs = run(t, scene(101, dict(S1, **{"E1.2": (-90, 120)})))
check("7 a bigger router E1.2 (150 men) appears: A1.4 keeps E1.4 until it is done", chase(gs, "A1.4") == "E1.4",
      holder(gs, "A1.4"))
gs = run(t, scene(102, dict(S1, **{"E1.2": (-90, 120)}), **{"E1.4": {"men": 0}}))
check("8 E1.4 destroyed: A1.4 takes the next by men (E1.2, 150) and says why it left E1.4",
      chase(gs, "A1.4") == "E1.2" and any(x.startswith("PU2: cavalry A1.4 leaves E1.4 (destroyed)") for x in lg),
      (holder(gs, "A1.4"), pu2(lg)))
gs = run(t, scene(103, S1, **{"E1.4": {"men": 0}}))
check("9 E1.2 left the map (gone from the state): A1.4 takes E1.3 instead of riding home",
      chase(gs, "A1.4") == "E1.3", holder(gs, "A1.4"))

print("--- 4. rallied routers and spear fronts")
lg = []
t = tactician(lg)
run(t, scene(100, S1))
gs = run(t, scene(101, S1, **{"E1.4": {"routing": False}}))
check("10 E1.4 rallies: no pursuit order on it any more, A1.4 takes E1.3, log 'rallied'",
      chase(gs, "A1.4") == "E1.3" and not any(g.get("target") == "E1.4" and g.get("pursue") for g in gs)
      and "PU2: cavalry A1.4 leaves E1.4 (rallied)" in lg, (holder(gs, "A1.4"), pu2(lg)))
t = tactician([])
gs = run(t, scene(100, dict(S1, **{"E1.5": (60, 220)})))
check("11 a rallied pike block E1.5 40 m from router E1.4: no chase into it, A1.4 takes E1.3",
      chase(gs, "A1.4") == "E1.3" and not any(g.get("target") in ("E1.4", "E1.5") for g in gs), holder(gs, "A1.4"))
t = tactician([])
gs = run(t, scene(100, dict(S1, **{"E1.5": (-100, 120)}), **{"E1.4": {"men": 0}}))
check("12 the only router E1.3 beside a free pike block: no pursuit at all, the hammer order stays",
      holder(gs, "A1.4").get("name") == "Hammer left A1.4", holder(gs, "A1.4"))
t = tactician([])
gs = run(t, scene(100, dict(S1, **{"E1.1": (60, 420)})))
check("13 a fresh enemy shock rider E1.1 within 250 m of E1.4: A1.4 takes E1.3", chase(gs, "A1.4") == "E1.3",
      holder(gs, "A1.4"))

print("--- 5. leash (old pick 350 m ahead, a running chase holds to 500 m)")
t = tactician([])
gs = run(t, scene(100, dict(S1, **{"A1.4": (40, 200), "E1.4": (50, 400)})))
check("14 a new chase not beyond 350 m ahead of the line (E1.4 at 400 m): A1.4 takes E1.3",
      chase(gs, "A1.4") == "E1.3", holder(gs, "A1.4"))
lg = []
t = tactician(lg)
run(t, scene(100, dict(S1, **{"A1.4": (40, 200), "E1.4": (50, 300)}), **{"E1.3": {"men": 0}}))
gs = run(t, scene(101, dict(S1, **{"A1.4": (40, 380), "E1.4": (50, 460)}), **{"E1.3": {"men": 0}}))
ok_in = chase(gs, "A1.4") == "E1.4"
gs = run(t, scene(102, dict(S1, **{"A1.4": (40, 460), "E1.4": (50, 520)}), **{"E1.3": {"men": 0}}))
check("15 a running chase holds at 460 m ahead (old limit 350) and stops at 520 m (leash 500)",
      ok_in and chase(gs, "A1.4") is None and any("more than 500 m ahead" in x for x in lg), (ok_in, pu2(lg)))

print("--- 6. owner rules: Claude, exits, CMD4 members, the general")
t = tactician([])
gx = [g for g in GROUPS if g["name"] not in ("Hammer left A1.4", "Hammer left A1.5", "Hammer right A1.6")] + [
    {"name": "Claude: A1.4 move", "units": ["A1.4"], "task": "move", "to": [-100.0, 0.0]},
    mv("Escape SV1 A1.5", "A1.5", -60.0, 0.0), mv("Cav group A1.6 screens E1.1", "A1.6", 20.0, 100.0)]
gs = run(t, scene(100, S3), gx)
check("16 a Claude directive, an SV1 escape and a CMD4 group member keep their riders",
      [holder(gs, u).get("name") for u in ("A1.4", "A1.5", "A1.6")] ==
      ["Claude: A1.4 move", "Escape SV1 A1.5", "Cav group A1.6 screens E1.1"],
      [holder(gs, u).get("name") for u in ("A1.4", "A1.5", "A1.6")])
t = tactician([])
gx = copy.deepcopy(GROUPS) + [{"name": "General pursues", "units": ["A1.1"], "task": "attack", "target": "E1.4",
                               "run": True, "pursue": True, "on_target_lost": "halt"}]
gx = [g for g in gx if g["name"] != "General"]
gs = run(t, scene(100, dict(S1, **{"A1.1": (20, 200)})), gx)
check("17 the general is never ordered by PU2, his pursuit of E1.4 counts: A1.4 takes E1.3",
      holder(gs, "A1.1").get("name") == "General pursues" and chase(gs, "A1.4") == "E1.3", holder(gs, "A1.4"))
t = tactician([], phase="engage")
gs = run(t, scene(100, dict(S1, **{"E1.2": (-100, 160)}), **{"E1.2": {"routing": False}}))
check("18 phase engage, a standing enemy within 150 m of the rider: no pursuit (old hammer gate)",
      chase(gs, "A1.4") is None, holder(gs, "A1.4"))
t = tactician([], phase="engage")
gs = run(t, scene(100, S1))
waits = chase(gs, "A1.4") is None
t.hammer_go = {"hammer_left": True}
gs = run(t, scene(101, S1))
check("19 phase engage: a hammer still waiting for contact stays, a started hammer rides down E1.4",
      waits and chase(gs, "A1.4") == "E1.4", holder(gs, "A1.4"))
lg = []
t = tactician(lg)
run(t, scene(100, S1))
t.board = {"goal": {"army": "save the army"}}
gs = run(t, scene(101, S1))
check("20 goal 'save the army': the chase ends, no pursuit group", chase(gs, "A1.4") is None and
      any("leaves E1.4 (goal save the army)" in x for x in lg), pu2(lg))
t = tactician([])
t._f3 = {"claim": {}}
run(t, scene(100, S1))
check("21 PU2's chase goes into F3's claim table (hammers and the general skip E1.4 next tick)",
      t._f3["claim"].get("E1.4") == "A1.4", t._f3)

print("--- 7. full steps, switch on and off")


def steps(on, pos, ticks=4, kw=None):
    P2.PU2_ON = on
    lgx = []
    tx = tactician(lgx)
    out = []
    for k in range(ticks):
        sx = scene(300 + k, pos, **(kw or {}))
        tx.step(sx)
        out.append(json.dumps(tx.last_groups, sort_keys=True, default=str))
    P2.PU2_ON = True
    return tx, out, lgx


tn, out_n, lg_n = steps(True, S2)
check("22 full step on: after CH1, IR1, WR1, ESC1 the riders still ride down E1.4 and E1.3, no error",
      {chase(tn.last_groups, "A1.4"), chase(tn.last_groups, "A1.5")} == {"E1.3", "E1.4"}
      and not any("error" in x for x in lg_n), ([(u, holder(tn.last_groups, u)) for u in ("A1.4", "A1.5")],
                                                [x for x in lg_n if "error" in x][:3]))
tf_, out_f, lg_f = steps(False, S2)
check("23 full step off: no PU2 line, no PU2 state, the waiting hammers wait as before (no pursuit group)",
      not pu2(lg_f) and "_pu2" not in vars(tf_) and not chase(tf_.last_groups, "A1.4")
      and not chase(tf_.last_groups, "A1.5"), (pu2(lg_f)[:2], holder(tf_.last_groups, "A1.4")))
S0 = dict(LINE, **{"A1.4": (-100, 60), "A1.5": (-60, 60), "E1.2": (-40, 300)})
_a, o_on, _l1 = steps(True, S0, kw={"E1.2": {"routing": False}})
_b, o_off, _l2 = steps(False, S0, kw={"E1.2": {"routing": False}})
check("24 no routers: switch on and off give identical groups every tick", o_on == o_off,
      [k for k in range(len(o_on)) if o_on[k] != o_off[k]])
check("25 defaults: switch on, pick 350 / 300 m, leash 500 / 400 m, enemy rider 250 m, second over 1.0 x its rider's men",
      OLD[0] is True and (P2.PU2_PICK_FWD_M, P2.PU2_PICK_M, P2.PU2_LEASH_FWD_M, P2.PU2_KEEP_M, P2.PU2_CAV_M,
                          P2.PU2_MANY_R, P2.PU2_MAX) == (350.0, 300.0, 500.0, 400.0, 250.0, 1.0, 2), OLD)

P2.PU2_ON, C4.CMD4_ON = OLD
print("PU2: %d checks, %d fails" % (count[0], len(fails)))
raise SystemExit(len(fails))
