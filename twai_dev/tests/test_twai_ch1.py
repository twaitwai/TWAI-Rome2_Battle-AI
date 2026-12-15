"""test_twai_ch1.py - CH1: cavalry stays with the army while outnumbered (twai_cavhold.py, hook in Tactician.step
after SW1, twai_plancheck.refuse / failed / brief_lines, twai_mcavcover._order). Game test 20261122_133832 scenes
(battle 1 MC1 cover, battle 2 hammer chaser), synthetic states: line at z 0, fwd +z, the general's place (0, -70).
Equites against Equites is an even fight (gang ratio 1.0 per unit, the men ratio at equal quality).
Start: python twai_dev/tests/test_twai_ch1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os
import types

import twai_arbiter as ARB
import twai_cavhold as CH
import twai_disengage as DG
import twai_exec as X
import twai_front2 as F2
import twai_general2 as G2
import twai_gangpower as GPM
import twai_pikes as PK
import twai_plancheck as PTC
import twai_plantask as PT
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


# A1.2 principes (spear_inf), A1.3 hoplites (spear type), A1.8 axes (no spear); A1.4, A1.6 Equites (shock_cav);
# A1.5 Campanian riders (missile_cav); A1.7 elephants; E1.5, E1.6 Equites, E1.1 the enemy general; E1.7 axes;
# E1.9 peltasts (javelin foot).
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Gre_Hoplites", "inf"), "A1.4": ("Rom_Equites", "cav"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "A1.6": ("Rom_Equites", "cav"), "A1.7": ("3c_Sas_Indian_War_Elephants", "other"),
         "A1.8": ("Gal_Axewarriors", "inf"),
         "E1.1": ("Rom_General", "cav"), "E1.5": ("Rom_Equites", "cav"), "E1.6": ("Rom_Equites", "cav"),
         "E1.7": ("Gal_Axewarriors", "inf"), "E1.9": ("Gre_Peltasts", "inf")}
MEN = {"A1.1": 40, "E1.1": 40, "A1.2": 150, "A1.3": 150, "A1.8": 150, "E1.7": 150, "E1.9": 150, "A1.7": 24}


def unit(uid, x, z, men=None, **kw):
    typ, kind = TYPES.get(uid, ("no_such_unit", "cav"))
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men or MEN.get(uid, 100), "routing": False,
         "moving": False, "visible": True, "ammo": None, "general": uid.endswith(".1"), "width": None,
         "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, phase="battle", **kw):
    us = []
    for k, v in pos.items():
        us.append(unit(k, v[0], v[1], **dict(kw.get(k, {}))))
    return {"tick": tick, "phase": phase, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, kind="field"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.8": "line1", "A1.4": "hammer_left",
               "A1.5": "hammer_right", "A1.6": "hammer_left"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": kind, "ai": "attacker"}
    return t


def run(t, st, groups):
    gs = copy.deepcopy(groups)
    CH.apply(t, st, gs, t.foes(st))
    return gs


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


def att(uid, tgt, nm, **kw):
    g = {"name": nm % uid if "%s" in nm else nm, "units": [uid], "task": "attack", "target": tgt, "run": True}
    g.update(kw)
    return g


def ch(logs):
    return [x for x in logs if x.startswith("CH1")]


LINE = {"A1.1": (0, -70), "A1.2": (-60, 0), "A1.3": (60, 0)}
OLD_ON = CH.CH1_ON
CH.CH1B_ON = False   # CH1b: the army ratio ignores the clash point now; CH1 scenes pin the old numbers
CH.CH1_ON = True   # pinned on for the checks (the switch off check pins False), restored at the end

print("--- 1. owner values, tables")
check("owner values 1.3, 1.5, 1.2, 40 m, 60 m, 150 m, 10 s, cap 0.25; 'CH1 ' in KEEP_PREFIX, NO_RECRUIT, OWNERS",
      (CH.CH1_ARMY_R, CH.CH1_LOCAL_R, CH.CH1_KEEP_R, CH.CH1_WAIT_M, CH.CH1_FWD_M, CH.CH1_ROUT_M, CH.CH1_BOUND_S,
       CH.CH1_HOLD_S, CH.CH1_JAV_CAP) == (1.3, 1.5, 1.2, 40.0, 60.0, 150.0, 10.0, 10, 0.25) and CH.CH1_ON is True
      and "CH1 " in F2.KEEP_PREFIX
      and "CH1 " in PK.NO_RECRUIT and ARB.owner_of("CH1 A1.4 waits") == ("CH1", "safety"))

print("--- 2. battle 1: MC1 cover attack 185 m ahead against three riders")
logs = []
t = tactician(logs)
B1 = dict(LINE, **{"A1.5": (60, 185), "A1.4": (40, 150), "E1.5": (80, 240), "E1.6": (120, 260), "E1.1": (100, 300)})
st = scene(100, B1, **{"A1.5": {"ammo": 200.0}})
gs = run(t, st, [att("A1.4", "E1.5", "Cover MC1 A1.5")])
g = holder(gs, "A1.4")
check("the cover A1.4 waits 40 m behind the nearest spear A1.3 (engage_within 40), log own riders 0.62 of his",
      g.get("name") == "CH1 A1.4 waits" and g.get("task") == "move" and g.get("to") == [60.0, -40.0]
      and g.get("engage_within_m") == 40 and any(x.startswith("CH1: A1.4 holds (cavalry outnumbered: own riders %s of his, local "
                       % (("0.59" if __import__("twai_gangpower").GP2_ON else "0.62") if not __import__("twai_wingpic").on() else "0.76")) and   # GP2b: general +3 a third
          x.endswith("at E1.5): waits behind A1.3") for x in logs), (g, ch(logs)))
check("MC1 hook: cover_held says the cover may not attack E1.5", CH.cover_held(t, st, "A1.4", st["by_id"]["E1.5"]))

print("--- 3. battle 1: A1.5 missile task on E1.6 refused at take, shoot task fails while running")
logs = []
t = tactician(logs)
st = scene(5, dict(B1, **{"A1.5": (60, 60)}), phase="deploy", **{"A1.5": {"ammo": 200.0}})
old = PT.PT1_ON
PT.PT1_ON = True
warn = PTC.take(t, {"tasks": [{"unit": "A1.5", "action": "attack", "target": "E1.6", "then": "E1.1"}]}, st)
task = PT.state(t)["tasks"].get("A1.5") or {}
check("refused at take: lock 'refused', warning and CH1 log line",
      task.get("status") == "lock" and any("task A1.5 on E1.6 refused: cavalry outnumbered (ratio" in w for w in warn)
      and any(x.startswith("CH1: plan task of A1.5 refused (cavalry outnumbered, ratio ") for x in logs),
      (task, warn, ch(logs)))
st = scene(120, dict(B1, **{"A1.5": (60, 120)}), **{"A1.5": {"ammo": 200.0}})
why = PTC.failed(t, st, st["by_id"]["A1.5"], {"kind": "shoot", "started": None, "m0": None, "target": "E1.6"},
                 st["by_id"]["E1.6"], t.foes(st))
check("a running shoot task of the missile rider fails (PT1 then asks Claude)",
      str(why).startswith("cavalry outnumbered (ratio"), why)
PT.PT1_ON = old

print("--- 4. battle 2: hammer chaser fight on E1.5, lured to the spears; hammer on pinned E1.7")
logs = []
t = tactician(logs)
B2 = dict(LINE, **{"A1.4": (30, 120), "E1.5": (40, 170), "E1.6": (90, 200), "E1.1": (0, 230)})
gs = run(t, scene(200, B2), [att("A1.4", "E1.5", "Hammer %s")])
g = holder(gs, "A1.4")
check("chaser fight held: A1.4 rides back behind A1.3, the chasers run into the spears",
      g.get("name") == "CH1 A1.4 waits" and g.get("to") == [60.0, -40.0] and g.get("run") is True, g)
logs = []
t = tactician(logs)
B3 = dict(LINE, **{"A1.4": (150, 100), "E1.7": (60, 20), "E1.5": (120, 150), "E1.6": (160, 180), "E1.1": (100, 200)})
gs = run(t, scene(210, B3), [att("A1.4", "E1.7", "Hammer %s", attack_from="rear")])
check("HC1 hammer on the pinned E1.7 held while 3 riders are free",
      holder(gs, "A1.4").get("name") == "CH1 A1.4 waits", holder(gs, "A1.4"))
logs = []
t = tactician(logs)
B4 = dict(B3, **{"A1.8": (0, 0), "E1.5": (-60, 18), "E1.6": (0, 18), "E1.1": (60, -20)})
__import__("twai_reply").REPLY1_ON = False   # REPLY1 pin: E1.6 and E1.1 win their foot fights in 9 and 23 s (free)
gs = run(t, scene(220, B4), [att("A1.4", "E1.7", "Hammer %s", attack_from="rear")])
__import__("twai_reply").REPLY1_ON = True
check("hammer allowed when every enemy rider is bound to own foot",
      holder(gs, "A1.4").get("name") == "Hammer A1.4" and not ch(logs), (holder(gs, "A1.4"), ch(logs)))

print("--- 5. pursuit of a routing rider, R2a bound rider, local 1.5, 2 against 1, even")
logs = []
t = tactician(logs)
P = dict(LINE, **{"A1.4": (40, 150), "E1.5": (60, 200), "E1.6": (60, 380), "E1.1": (-300, 500)})
gs = run(t, scene(300, P, **{"E1.5": {"routing": True}}), [att("A1.4", "E1.5", "Pursuit %s")])
ok1 = holder(gs, "A1.4").get("name") == "Pursuit A1.4" and any(
    "CH1: A1.4 may attack E1.5 (routing, no free rider within 150 m)" == x for x in logs)
logs = []
t = tactician(logs)
gs = run(t, scene(300, dict(P, **{"E1.6": (60, 300)}), **{"E1.5": {"routing": True}}),
         [att("A1.4", "E1.5", "Pursuit %s")])
check("pursuit of the routing E1.5: allowed with no free rider within 150 m (R2b), held with one at 100 m",
      ok1 and holder(gs, "A1.4").get("name") == "CH1 A1.4 waits", (ok1, holder(gs, "A1.4")))
logs = []
t = tactician(logs)
R2A = dict(LINE, **{"A1.4": (150, 60), "E1.5": (70, 15), "E1.6": (300, 450), "E1.1": (-300, 450)})
gs = run(t, scene(310, R2A, **{"E1.5": {"bearing": 270.0}}), [att("A1.4", "E1.5", "Relief SU1 %s")])
check("R2a: E1.5 bound with A1.3, hit in its flank, no free rider in time: allowed, log",
      holder(gs, "A1.4").get("name") == "Relief SU1 A1.4" and any(
          x == "CH1: A1.4 may attack E1.5 (bound with A1.3, no free rider within 10 s)" for x in logs), ch(logs))
logs = []
t = tactician(logs)
L15 = dict(LINE, **{"A1.4": (40, 120), "A1.6": (80, 120), "E1.5": (60, 200), "E1.6": (400, 600)})
gs = run(t, scene(320, L15), [att("A1.4", "E1.5", "F5 counter %s")])
ok2 = holder(gs, "A1.4").get("name") == "F5 counter A1.4"
logs = []
t = tactician(logs)
gs = run(t, scene(321, {k: v for k, v in L15.items() if k != "E1.6"}), [att("A1.4", "E1.5", "F3 gang %s")])
check("local 2.0 at E1.5 (army 1.0): go; 2 against 1 (army 2.0): go",
      ok2 and holder(gs, "A1.4").get("name") == "F3 gang A1.4", (ok2, ch(logs)))
logs = []
t = tactician(logs)
EVEN = dict(LINE, **{"A1.4": (40, 120), "E1.5": (60, 200)})
gs = run(t, scene(330, EVEN), [att("A1.4", "E1.5", "FE1 hunt %s")])
check("1 against 1 at even (army 1.0, local 1.0): held", holder(gs, "A1.4").get("name") == "CH1 A1.4 waits",
      holder(gs, "A1.4"))

print("--- 6. who counts: general within 100 m, elephant within 60 m, javelin cap")
logs = []
t = tactician(logs)
st = scene(340, dict(LINE, **{"A1.4": (150, -20), "A1.7": (0, 30), "A1.5": (200, -40), "E1.5": (0, 400)}),
           **{"A1.5": {"ammo": 50.0}})
c = CH.Ctx(t, st)
_fl, GPM.flank = GPM.flank, lambda n, m: 1.0   # GP2: who counts, checked without the flank factor
near, far = c.army((0.0, 20.0)), c.army((0.0, 250.0))
mid = c.army((0.0, 85.0))   # 55 m from the elephant, 155 m from the general's place
GPM.flank = _fl
r_g, r_e = c.ratio(st["by_id"]["A1.1"], st["by_id"]["E1.5"]), c.ratio(st["by_id"]["A1.7"], st["by_id"]["E1.5"])
check("the general counts at a clash 90 m from his place (not 155 or 320 m), the elephant only within 60 m",
      abs((near - far) - (r_g + r_e)) < 1e-6 and abs(mid - far - r_e) < 1e-6, (near, mid, far))
v_j = c.value([st["by_id"]["A1.5"]], [st["by_id"]["E1.5"]])
st2 = scene(340, {"A1.5": (0, 0), "E1.5": (0, 400)}, **{"A1.5": {"ammo": 0.0}})
v_s = CH.Ctx(t, st2).value([st2["by_id"]["A1.5"]], [st2["by_id"]["E1.5"]])
check("a javelin rider with ammunition counts at most 0.25, spent it counts fully", v_j <= 0.25 + 1e-9 and v_s > 0.5,
      (v_j, v_s))

print("--- 7. R3: break off from 3 riders to the spears (DG1 repeats), an even melee stays")
CH.BK.BK1_ON = False   # BK1 keeps a rider fighting as fast riders (test_twai_bk1.py); this check is CH1 R3 alone
logs = []
t = tactician(logs)
M3 = dict(LINE, **{"A1.4": (40, 150), "E1.5": (40, 165), "E1.6": (55, 160), "E1.1": (25, 160)})
gs = run(t, scene(400, M3), [att("A1.4", "E1.5", "F5 stays %s")])
g = holder(gs, "A1.4")
gs = run(t, scene(402, M3), [att("A1.4", "E1.5", "F5 stays %s")])
check("A1.4 in melee with E1.5, E1.6, E1.1 breaks off: run move behind A1.3, no engage reflex, kept, one log",
      holder(gs, "A1.4") == g and len([x for x in logs if "breaks off" in x]) == 1 and g.get("name") == "CH1 A1.4 breaks off" and g.get("run") is True and g.get("to") == [60.0, -40.0]
      and "engage_within_m" not in g and any(x.startswith("CH1: A1.4 breaks off from E1.5, E1.6, E1.1 (local 0.")
                                             and x.endswith("back to A1.3") for x in logs), (g, ch(logs)))
CH.BK.BK1_ON = True
com = types.SimpleNamespace(ex=X.Executor(), tac=T.Tactician(DB, log=lambda s: None), log=lambda s: None,
                            _dis_t={}, _dis_n={}, _dis_prev={})
order = ("move", 60.0, -40.0, "run", 300.0, None)
reps = 0
for k in range(500, 508):
    us = [dict(unit("A1.4", 40, 150 - 2 * (k - 500), men=90 - 3 * (k - 500)), moving=True)] + [
        unit(e, *M3[e]) for e in ("E1.5", "E1.6", "E1.1")]
    lines = []
    if k == 500:
        com.ex.last["A1.4"] = order
        if hasattr(com.ex, "sent"):
            com.ex.sent["A1.4"] = k
        lines = [X.fmt("A1.4", order)]
    out = G2.Commander.disengage(com, {"tick": k, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}},
                                 lines)
    reps += len([x for x in out if x.startswith("o=A1.4,")]) if k > 500 else 0
check("DG1 repeats the break off move while the riders still lose men", DG.DG1_ON and reps >= 2, reps)
logs = []
t = tactician(logs)
gs = run(t, scene(410, dict(LINE, **{"A1.4": (40, 150), "E1.5": (40, 165)})), [att("A1.4", "E1.5", "F5 stays %s")])
check("an even melee (1 against 1) stays", holder(gs, "A1.4").get("name") == "F5 stays A1.4" and not ch(logs),
      ch(logs))

print("--- 8. untouched groups, directive ask, hysteresis")
logs = []
t = tactician(logs)
gs = run(t, scene(420, B1, **{"A1.5": {"ammo": 200.0}}), [
    att("A1.4", "E1.5", "Guard general GE1 %s"),
    {"name": "Escape SV1 A1.5", "units": ["A1.5"], "task": "move", "to": [60.0, 300.0]}])
check("GE and SV groups untouched", holder(gs, "A1.4").get("name") == "Guard general GE1 A1.4"
      and holder(gs, "A1.5").get("name") == "Escape SV1 A1.5" and not ch(logs), ch(logs))
logs = []
t = tactician(logs)
gs = run(t, scene(430, B2), [att("A1.4", "E1.5", "Claude: %s")])
check("Claude's directive held, refused and asked again ('Plan task broken')",
      holder(gs, "A1.4").get("name") == "CH1 A1.4 waits"
      and any(x.startswith("CH1: directive of A1.4 refused (cavalry outnumbered, ratio ") for x in logs)
      and any(r.startswith("Plan task broken: A1.4 (cavalry outnumbered, ratio ") for r in t.ask_reasons),
      (ch(logs), t.ask_reasons))
check("ADV3 (switch on): the refusal waits for Claude's next briefing (ENGINE REFUSED)",
      not __import__("twai_advtell").ADV3_ON
      or ("A1.4", "directive", "E1.5") in (t.__dict__.get("_adv3") or {}).get("pending", {}), t.__dict__.get("_adv3"))
logs = []
t = tactician(logs)
H = dict(LINE, **{"A1.4": (40, 120), "A1.6": (80, 110), "E1.5": (60, 200)})
# GP2b: start men known (the game always has them). A1.6 at 25 of 80 still counts for CH1 (0.3) but adds no flank
# (under a third): 1.25 kept; at 15 of 80 CH1 drops it: held
t.init_men.update({"A1.4": 100, "A1.6": 80, "E1.5": 100})
gs = run(t, scene(500, EVEN), [att("A1.4", "E1.5", "Hammer %s")])
gs1 = run(t, scene(505, H), [att("A1.4", "E1.5", "Hammer %s")])
gs2 = run(t, scene(511, H), [att("A1.4", "E1.5", "Hammer %s")])
gs3 = run(t, scene(512, H, **{"A1.6": {"men": 25}}), [att("A1.4", "E1.5", "Hammer %s")])
gs4 = run(t, scene(513, H, **{"A1.6": {"men": 15}}), [att("A1.4", "E1.5", "Hammer %s")])
check("hysteresis: held at 1.0, still held 5 s later at 2.0, go after 10 s, kept at 1.25, held at 1.15",
      [holder(x, "A1.4").get("name") for x in (gs, gs1, gs2, gs3, gs4)] == [
          "CH1 A1.4 waits", "CH1 A1.4 waits", "Hammer A1.4", "Hammer A1.4", "CH1 A1.4 waits"],
      [holder(x, "A1.4").get("name") for x in (gs, gs1, gs2, gs3, gs4)])

print("--- 9. siege, deployment, switch off, missing data, full step, briefing")
G = [att("A1.4", "E1.5", "Hammer %s")]
logs = []
t = tactician(logs, kind="siege")
sg = run(t, scene(600, B2), G) == G and not ch(logs)
logs = []
t = tactician(logs)
check("siege and deployment: nothing changes", sg and run(t, scene(601, B2, phase="deploy"), G) == G)
CH.CH1_ON = False
logs = []
t = tactician(logs)
same = run(t, scene(602, B2), G) == G and CH.refuse(t, scene(602, B2), scene(602, B2)["by_id"]["A1.4"],
                                                    scene(602, B2)["by_id"]["E1.5"]) is None
CH.CH1_ON = True
check("switch off: identical groups, no refusal", same and not ch(logs))
logs = []
t = tactician(logs)
st = scene(603, dict(B2, **{"A1.9": (10, 100), "E1.8": (20, 150)}))
try:
    gs = run(t, st, [att("A1.9", "E1.8", "Hammer %s"), att("A1.4", "E1.8", "Hammer %s")])
    ok = not any("CH1 error" in x for x in logs)
except Exception as e:  # noqa: BLE001
    ok = repr(e)
check("missing unit data never raises (no CH1 error)", ok is True, (ok, logs[-3:]))
logs = []
t = tactician(logs)
t.gabil.avail, t.gabil.known = {}, True
for k in (700, 701, 702):
    t.step(scene(k, B2))
check("full Tactician.step on the battle 2 scene: no CH1 error, A1.4 not ahead of the line in a chaser fight",
      not any("CH1 error" in x for x in logs) and not any(
          g.get("task") == "attack" and "A1.4" in g["units"] and g.get("target") in ("E1.5", "E1.6", "E1.1")
          and not g["name"].startswith(("Guard general", "General")) for g in t.last_groups or []),
      ([x for x in logs if "CH1" in x][-3:], [g for g in t.last_groups or [] if "A1.4" in g["units"]]))
bl = CH.brief_lines(t, scene(703, B1))
check("briefing line CAVALRY BALANCE through PTC.brief_lines", bl and bl[0].startswith("CAVALRY BALANCE: own riders ")
      and bl[0].endswith("of his (CH1 holds the cavalry under 1.3)") and bl[0] in PTC.brief_lines(t, scene(703, B1)),
      bl)

CH.CH1_ON = OLD_ON
CH.CH1B_ON = True
print("CH1: %d checks, %d fails" % (count[0], len(fails)))
raise SystemExit(len(fails))
