"""test_twai_sv3b.py - SV3b: no evade loop in front of closing pikes (twai_evadeturn.hold, hook in
twai_skirmevade._apply). The scene of session 20261124_190959 (19:13:45, as test_twai_sv3.py): the javelin riders A1.5
at (-5, 52) throw at the missile foot E1.4 (PT1 plan task, keep 70 m) while the pikes E1.2 walk up at 2.5 m/s.
60 s of simulated ticks: the rider moves to its group's point (move) or to the 70 m spot of its target (attack), the
pikes walk on. Synthetic states, types from twai_units.json. Start: python twai_dev/tests/test_twai_sv3b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import math
import os

import twai_arbclaim as A
import twai_escape as ESC
import twai_evadeturn as TV
import twai_skirmevade as SV
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON = False          # the stub below stands in for tac.h1
__import__("twai_skirmintent").SV2_CAV_RING = False   # E1.1 stands still (as test_twai_sv3)
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Gre_Bronze_Shield_Pike", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "E1.1": ("Gre_Royal_Cav", "cav"),
         "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.3": ("3c_Ala_Alani_Axemen", "inf"),
         "E1.4": ("3c_Aux_Archers", "inf")}
HEAD = 373.6
HERE = (-5.0, 52.0)
PLAN = {"name": "Plan task: shoots E1.4 then E1.3", "units": ["A1.5"], "task": "attack", "target": "E1.4",
        "keep_range_m": __import__("twai_plantask").PT1_KEEP_M, "on_target_lost": "halt"}   # as twai_plantask builds it


def unit(uid, x, z, men=150, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
         "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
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
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2", "A1.5": "hammer_left"}
    t.phase, t.phase_since = "advance", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def own_rest():
    return [unit("A1.1", 7, -260, 75), unit("A1.2", -7, -195), unit("A1.3", 14, -218, ammo=150.0),
            unit("A1.4", 18, -170, ammo=150.0)]


def toward(a, b, step):
    d = math.hypot(b[0] - a[0], b[1] - a[1])
    if d <= step or d <= 1e-6:
        return (b[0], b[1]), d
    return (a[0] + (b[0] - a[0]) / d * step, a[1] + (b[1] - a[1]) / d * step), step


def sim(secs=60, vel=lambda k: (0.0, -2.5), extra=(), plan=PLAN, vis=lambda k: True, hook=None):
    """60 ticks of SV1 + SV3 + SV3b. Returns (logs, rows [(tick, group, rider point, pike point)], tac)."""
    logs = []
    t = tactician(logs)
    rp, head, pk = HERE, HEAD, (-5.0, 110.0)
    v0 = vel(0)
    t.poshist["E1.2"] = [(100 - s, pk[0] - v0[0] * s, pk[1] - v0[1] * s) for s in (3, 2, 1)]
    rows, vr = [], ESC.speed(t, unit("A1.5", 0, 0, men=75)) or 8.0
    for k in range(secs):
        tick = 100 + k
        if k:
            v = vel(k)
            pk = (pk[0] + v[0], pk[1] + v[1])
        t.poshist["E1.2"] = (t.poshist["E1.2"] + [(tick, pk[0], pk[1])])[-6:]
        fixed = [unit("E1.4", 20, 150), unit("E1.1", 70, 20, men=75)] + [copy.deepcopy(e) for e in extra]
        for e in fixed:
            t.poshist[e["id"]] = [(tick - s, e["x"], e["z"]) for s in (3, 2, 1, 0)]
        pike = unit("E1.2", pk[0], pk[1], bearing=180.0, visible=vis(k), moving=vel(k) != (0.0, 0.0))
        r = unit("A1.5", rp[0], rp[1], men=75, ammo=227.0, bearing=head, moving=bool(rows) and rows[-1][4])
        us = [r, pike] + fixed + own_rest()
        st = {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
              "caps": {"skirmish", "fire"}, "pa1_field": True}
        t.tick, t.notes = tick, {}
        if hook:
            hook(t, tick)
        gs = [copy.deepcopy(plan)]
        SV.apply(t, st, gs, t.foes(st))
        g = next(x for x in gs if "A1.5" in x["units"])
        if g.get("task") == "attack":   # a fire attack: ride to the shooting spot of its target
            x = st["by_id"][g["target"]]
            xp, d = (x["x"], x["z"]), math.hypot(x["x"] - rp[0], x["z"] - rp[1])
            keep = g.get("keep_range_m") or 70.0
            dest = rp if d <= keep else (xp[0] + (rp[0] - xp[0]) / d * keep, xp[1] + (rp[1] - xp[1]) / d * keep)
            spd = vr
        else:
            wps = g.get("waypoints") or []
            dest = tuple(wps[0][:2]) if wps and math.hypot(wps[0][0] - rp[0], wps[0][1] - rp[1]) > 25 else \
                tuple(g["to"])
            spd = vr if g.get("run") else vr * 0.5
        new, moved = toward(rp, dest, spd)
        if moved > 0.5:
            head = math.degrees(math.atan2(new[0] - rp[0], new[1] - rp[1]))
        rows.append((tick, copy.deepcopy(g), rp, pk, moved > 0.5))
        rp = new
    return logs, rows, t


def evades(logs):
    return [x for x in logs if x.startswith("SV1: A1.5 evades")]   # one line per evade start (not rate limited)


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


RAD = TV.SV3_KEEP_M + TV.SV3_PIKE_FLOOR_M   # the pikes' evade radius (turn margin floor 45 m)

# --- 1. The 190959 scene over 60 s: one evade, then no ride back in front of the pikes
check("switch SV3B_ON is on by default", TV.SV3B_ON is True and TV.SV3_ON is True)
logs, rows, tac = sim()
ev = evades(logs)
check("60 s, pikes closing all the time: exactly one evade from E1.2", len(ev) == 1 and "E1.2" in ev[0], ev)
end = next((i for i, r in enumerate(rows) if i and str(rows[i - 1][1].get("name")).startswith("Escape SV1")
            and not str(r[1].get("name")).startswith("Escape SV1")), None)
after = [dist(r[2], r[3]) for r in rows[end:]] if end else []
check("after the evade the rider never comes back into the pikes' radius (70 m)",
      after and min(after) > RAD, (end, min(after) if after else None))
hold = [x for x in logs if x.startswith("SV3b: A1.5 holds the fire attack on E1.4 (E1.2 closing, ")]
check("log 'SV3b: A1.5 holds the fire attack on E1.4 (E1.2 closing, N m of M m), S s, waits at (x, z)'",
      hold and " m of " in hold[0] and ", waits at (" in hold[0], [x for x in logs if x.startswith("SV3")])
waits = [r for r in rows[end:]] if end else []
check("while the pikes close: no fire attack, a walk to SV1's evade point behind the own spears",
      waits and all(r[1].get("name") == "SV3b wait A1.5" and r[1]["task"] == "move" and r[1]["run"] is False
                    for r in waits) and dist(waits[0][1]["to"], (-7, -195)) < 80,
      [(r[0], r[1].get("name"), r[1].get("to")) for r in waits[:3]])

# --- 2. A target it reaches from outside the radius is still shot
logs2, rows2, _t2 = sim(extra=[unit("E1.3", 170, -120)])
tg = [r[1].get("target") for r in rows2 if r[1].get("task") == "attack" and r[0] > rows2[0][0]]
near = min(dist(r[2], (170, -120)) for r in rows2)
check("flank target E1.3 outside the radius: shoots it instead (one evade, rider reaches its 70 m spot)",
      len(evades(logs2)) == 1 and tg and set(tg) == {"E1.3"} and near < 75 and
      any(", shoots E1.3 instead" in x for x in logs2), (evades(logs2), set(tg), near))
check("the other target stays the same (no flip between targets, one SV3b group name)",
      len({r[1].get("name") for r in rows2 if str(r[1].get("name")).startswith("SV3b")}) == 1,
      {r[1].get("name") for r in rows2})
logs3, rows3, _t3 = sim(plan=dict(PLAN, name="Plan task: shoots E1.3", target="E1.3"), extra=[unit("E1.3", 170, -120)])
check("a plan target outside the radius is not touched (no hold line, plan group after the evade)",
      not any(x.startswith("SV3b: A1.5 holds") for x in logs3) and rows3[-1][1].get("name") == "Plan task: shoots E1.3",
      ([x for x in logs3 if x.startswith("SV3")], rows3[-1][1].get("name")))

# --- 3. The cool-down ends when the pikes stop, turn away or stay unseen
logs4, rows4, _t4 = sim(vel=lambda k: (0.0, -2.5) if k < 25 else (0.0, 0.0))
over = [x for x in logs4 if x.startswith("SV3b: A1.5 cool-down on E1.2 over (E1.2 stops)")]
back = [r for r in rows4 if r[0] >= 130 and r[1].get("name") == PLAN["name"]]
first = next((r for r in rows4 if r[0] >= 127 and not str(r[1].get("name")).startswith("Escape")), None)
check("pikes stop at 25 s: 'cool-down on E1.2 over (E1.2 stops)', then the plan fire attack on E1.4 again",
      over and back and first is not None and first[1].get("name") == PLAN["name"],
      (over, len(back), first and first[1].get("name")))
logs5, rows5, _t5 = sim(vel=lambda k: (0.0, -2.5) if k < 25 else (0.0, 2.0))
logs6, _r6, _t6 = sim(vis=lambda k: k < 25)
r128 = next(r for r in rows5 if r[0] == 128)
check("pikes turn back at 25 s: cool-down over within 3 s; pikes unseen: over SV3B_COOL_S after last seen closing",
      any(x.startswith("SV3b: A1.5 cool-down on E1.2 over (E1.2 ") for x in logs5) and
      not str(r128[1].get("name")).startswith("SV3b") and
      any("over (E1.2 not seen closing for %d s)" % TV.SV3B_COOL_S in x for x in logs6),
      ([x for x in logs5 if "over" in x], [x for x in logs6 if "over" in x]))

# --- 4. Arbiter: an exit claim is never held
logs7, rows7, _t7 = sim(hook=lambda t, tick: A.write(t, "A1.5", "exit", "test exit", tick))
check("an exit claim (ARB1) on the rider: SV3b holds nothing", not any(x.startswith("SV3b: A1.5 holds") for x in logs7)
      and all(not str(r[1].get("name")).startswith("SV3b") for r in rows7),
      [x for x in logs7 if x.startswith("SV3b")][:3])

# --- 5. Switch off: the SV3 loop of the brief's risk (evade, ride back to shoot, evade again)
TV.SV3B_ON = False
logs8, rows8, _t8 = sim()
TV.SV3B_ON = True
check("SV3B_ON = False: SV3 as before, at least two evades from E1.2 in 60 s and no SV3b line",
      len(evades(logs8)) >= 2 and not any(x.startswith("SV3b") for x in logs8), evades(logs8))

print("%d checks, %d failed" % (count[0], len(fails)))
raise SystemExit(len(fails))
