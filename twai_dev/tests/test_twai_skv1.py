import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
"""test_twai_skv1.py - SKV1: an SKB1 foot binder goes out only while no enemy rider can catch it before it is back
behind our line, and runs back in time, also from a rider that approaches at an angle (twai_bindsafe.py, owner
condition 01.12. on the SKB1 values). Our own missile foot is guarded too (MS1/ML1 rule 3, no SKV1 hook).
Full Tactician.step scenes in metres over many ticks: our units and the enemy rider move between the steps (the binder
runs at its json speed_run when its final group runs, else walks), the line faces +z from the anchor (0, 0).
Start: python twai_dev\\tests\\test_twai_skv1.py"""
import json
import math
import os

import twai_arbiter as ARB
import twai_bindsafe as SKV
import twai_skirmbind as SKB
import twai_tactics as T
import twai_propose as PRO  # noqa: E402
PRO.ARB5_MODE = "shadow"   # pin 05.12. (GOLIVE1): live, ARB3's melee claim (reflex) beats the run back while the
# binder touches the slinger (may_leave: no relief, not faster); SKV1 then ends its run "taken by melee" (2b to 2f,
# 3a). Owner question in Nachtrag_GOLIVE1.

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
SWORD, CAV, GEN, SLING, JAV = "Gal_Shortswordsmen", "Gal_Medium_Cav", "Rom_General", "Gre_Slingers", \
    "Gal_Karian_Skirmishers"
XS = {"A1.2": -120, "A1.3": -40, "A1.4": 40, "A1.5": 120}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1", "A1.7": "line2"}
OBL = (-607.0, 308.0, -27.6)   # the oblique rider: start x, z and heading (deg from +x toward +z), aimed 20 m in front
#                                of the slingers E1.11 (-75, 50) at (-75, 30): it passes them about 18 m off


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=40.0, **kw):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
         "ammo": None, "general": uid == "A1.1", "width": width, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}
    u.update(kw)
    return u


def sim(ticks, mover, mtype, mstart, rider=None, rtype=CAV, extra=(), roles=ROLES, phase="engage", skv=True,
        slinger=True, rspeed=7.0):
    """Steps ticks 10.. on one tactician; mover moves by its final group, the rider (x, z, heading deg or None for
    standing) rides straight at rspeed. Returns logs, rows [(tick, mover pos, rider pos, final group of the mover)]."""
    SKV.SKV1_ON = skv
    logs, rows, t = [], [], None
    b, mb, mm = list(mstart), 0.0, False
    vb = float((DB.get(mtype) or {}).get("speed_run") or 3.0)
    rng = float(((DB.get(mtype) or {}).get("missile") or {}).get("range") or 0.0) \
        if T.is_missile(DB.role_of({"type": mtype})) else 0.0   # melee units close in (pila do not stop them)
    rp = list(rider[:2]) if rider else None
    hd = None if not rider or rider[2] is None else (math.cos(math.radians(rider[2])), math.sin(math.radians(rider[2])))
    try:
        for tick in range(10, 10 + ticks):
            us = [unit("A1.1", GEN, 0, -80, 100)] + [unit(i, SWORD, XS[i], 0) for i in XS]
            if slinger:
                us.append(unit("E1.11", SLING, -75, 50, width=10.0))
            us += [unit("E1.5", SWORD, 120, 300)] + list(extra)
            us.append(unit(mover, mtype, b[0], b[1], bearing=mb, moving=mm, ammo=30 if rng else None))
            if rp:
                rb = math.degrees(math.atan2(hd[0], hd[1])) % 360 if hd else 180.0
                us.append(unit("E1.9", rtype, rp[0], rp[1], bearing=rb, moving=hd is not None))
            st = {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
            if t is None:
                t = T.Tactician(DB, log=logs.append)
                t.phase, t.phase_since, t.plan, t.roles = phase, 0, {"intent": "x", "posture": "defend"}, dict(roles)
                t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
                t.init_men = {u["id"]: u["men"] for u in us}
                t.notes, t.tick = {}, tick
            t.step(st)
            g = next((g for g in t.last_groups or [] if mover in g["units"]), None)
            rows.append((tick, tuple(b), tuple(rp) if rp else None, g))
            tgt = b
            if g and g.get("task") == "attack":
                e = st["by_id"].get(g.get("target"))
                if e is not None:
                    de = math.hypot(e["x"] - b[0], e["z"] - b[1])
                    k = max(0.0, (de - rng + 5) / de) if rng and de > 0 else 1.0
                    tgt = (b[0] + (e["x"] - b[0]) * k, b[1] + (e["z"] - b[1]) * k)
            elif g and g.get("positions"):
                p = next((p for p in g["positions"] if p.get("unit") == mover), None)
                tgt = (p["x"], p["z"]) if p else (g.get("to") or b)
            elif g and g.get("to"):
                tgt = g["to"]
            dx, dz = tgt[0] - b[0], tgt[1] - b[1]
            n = math.hypot(dx, dz)
            mm = n > 1
            if mm:
                sp = min(vb if g.get("run") else 1.5, n)
                mb = math.degrees(math.atan2(dx, dz)) % 360
                b = [b[0] + dx / n * sp, b[1] + dz / n * sp]
            if hd:
                rp = [rp[0] + hd[0] * rspeed, rp[1] + hd[1] * rspeed]
    finally:
        SKV.SKV1_ON = True
    return logs, rows


def name(g):
    return str((g or {}).get("name") or "")


def first(rows, pred):
    return next((r for r in rows if pred(r)), None)


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


print("--- 1. finding (SKV1 off): an oblique rider rides into the line 2 binder that holds its bind")
h = (math.cos(math.radians(OBL[2])), math.sin(math.radians(OBL[2])))
cpa = min(dist((OBL[0] + h[0] * s, OBL[1] + h[1] * s), (-75.0, 50.0)) for s in range(0, 800))
check("1a: the scene rider does not head for the binder's stand at the slingers: its straight track passes it %.0f m "
      "off (under 30 m, not 0)" % cpa, 10.0 < cpa < 30.0, cpa)
logs0, rows0 = sim(100, "A1.7", SWORD, (-40, -40), OBL, skv=False)
hit = first(rows0, lambda r: dist(r[1], r[2]) <= 30.0)
check("1b: without SKV1 the bind holds until the rider is within 30 m of A1.7 (ends 'in melee with another enemy' or "
      "later), no run back", hit is not None and name(rows0[hit[0] - 10 - 1][3]).startswith("SKB1 ")
      and not any("SKV1" in name(r[3]) for r in rows0), (hit and (hit[0], name(rows0[hit[0] - 11][3]))))

print("--- 2. SKV1 on: the same oblique rider, the binder runs back behind the line in time")
logs, rows = sim(80, "A1.7", SWORD, (-40, -40), OBL)
st0 = first(rows, lambda r: name(r[3]).startswith("SKB1 "))
check("2a: the bind starts as before while the rider is far (620 m)", st0 is not None and st0[0] == 10
      and "SKB1: A1.7 binds skirmisher E1.11 (line 2, 97 m, other enemies free)" in logs, st0 and st0[0])
bk = first(rows, lambda r: name(r[3]) == "SKV1 back A1.7")
check("2b: SKV1 ends the bind 'lost: enemy rider E1.9 (SKV1)' while the rider is still over 200 m away",
      bk is not None and dist(bk[1], bk[2]) > 200.0
      and "SKB1: A1.7 stops binding E1.11 (lost: enemy rider E1.9 (SKV1))" in logs,
      (bk and round(dist(bk[1], bk[2])), [x for x in logs if "SKV1" in x]))
g = bk[3] if bk else {}
check("2c: its group 'SKV1 back A1.7' runs (move, run True) to 25 m behind the gap A1.2/A1.3 (x -80, z -25)",
      g.get("task") == "move" and g.get("run") is True and abs(g["to"][0] + 80) < 1 and abs(g["to"][1] + 25) < 1
      and any("runs back behind the gap A1.2/A1.3" in x for x in logs), g)
ahead = [r for r in rows if r[1][1] > 0.0 and r[0] >= (bk[0] if bk else 0)]
check("2d: from the run on, A1.7 is never ahead of the line while the rider is within 150 m of it (ESC1 range)",
      bk is not None and all(dist(r[1], r[2]) > 150.0 for r in ahead), [(r[0], r[1], round(dist(r[1], r[2])))
                                                                        for r in ahead][-3:])
home = first(rows, lambda r: r[0] > (bk[0] if bk else 0) and r[1][1] <= 0.0)
check("2e: A1.7 is behind the line while the rider is still over 200 m away; the run ends 'behind the line'",
      home is not None and dist(home[1], home[2]) > 200.0 and "SKV1: A1.7 run back ends (behind the line)" in logs,
      home and (home[0], round(dist(home[1], home[2]))))
check("2f: no ESC1 'faces' and no SKB1 job while A1.7 stands ahead of the line after the run started",
      not any(name(r[3]).startswith(("ESC1", "SKB1 ")) for r in ahead), [(r[0], name(r[3])) for r in ahead])
check("2g: the run group has the arbiter class safety", ARB.owner_of("SKV1 back A1.7") == ("SKV1", "safety"),
      ARB.owner_of("SKV1 back A1.7"))

print("--- 3. a straight approach and a far or departing rider")
logs3, rows3 = sim(60, "A1.7", SWORD, (-40, -40), (-75.0, 700.0, -90.0))
b3 = first(rows3, lambda r: name(r[3]) == "SKV1 back A1.7")
check("3a: a rider coming straight at the binder from the front triggers the run back too (over 200 m away)",
      b3 is not None and dist(b3[1], b3[2]) > 200.0, b3 and (b3[0], round(dist(b3[1], b3[2]))))
logs4, rows4 = sim(30, "A1.7", SWORD, (-40, -40), (-75.0, 330.0, 90.0))
check("3b: a rider that rides away from 280 m on: no run back; after its first tick (no history yet: counted, no "
      "start) the bind starts and holds", all(name(r[3]).startswith("SKB1 ") for r in rows4[1:])
      and not any("runs back" in x for x in logs4),
      ([name(r[3]) for r in rows4][-3:], [x for x in logs4 if "SKV1" in x]))
logs5, rows5 = sim(20, "A1.7", SWORD, (-40, -40), (-300.0, 520.0, None))
check("3c: a standing rider about 520 m from the slingers: the bind holds",
      all(name(r[3]).startswith("SKB1 ") for r in rows5), [name(r[3]) for r in rows5][-3:])

print("--- 4. start gate (rule 4)")
logs6, rows6 = sim(1, "A1.7", SWORD, (-40, -40), (-75.0, 240.0, None))
logs6o, rows6o = sim(1, "A1.7", SWORD, (-40, -40), (-75.0, 240.0, None), skv=False)
check("4a: a standing free rider 190 m from the slingers: no foot binder ('SKV1: A1.7 not sent on E1.11'); SKV1 off: "
      "A1.7 binds as before (SKB1 3i)", not name(rows6[0][3]).startswith("SKB1 ")
      and any(x.startswith("SKV1: A1.7 not sent on E1.11: enemy rider E1.9") for x in logs6)
      and name(rows6o[0][3]) == "SKB1 bind A1.7", (name(rows6[0][3]), name(rows6o[0][3])))
logs7, rows7 = sim(1, "A1.7", SWORD, (-40, -40), (-260.0, 150.0, -10.0))
check("4b: a rider that shows up first at 200 m riding past (no position history: counted, as SV2's ring): no "
      "foot binder",
      not name(rows7[0][3]).startswith("SKB1 ") and any("not sent" in x for x in logs7), name(rows7[0][3]))

print("--- 5. unchanged: no free rider, tier A, rider binders")
R1 = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1"}
la, ra = sim(3, "A1.6", CAV, (-200, -30), None, roles=dict(R1, **{"A1.6": "hammer_left"}))
lb, rb = sim(3, "A1.6", CAV, (-200, -30), None, roles=dict(R1, **{"A1.6": "hammer_left"}), skv=False)
check("5a: a rider binder without enemy riders: the same final groups with SKV1 on and off (A1.6 binds)",
      [json.dumps(r[3], sort_keys=True) for r in ra] == [json.dumps(r[3], sort_keys=True) for r in rb]
      and name(ra[0][3]) == "SKB1 bind A1.6", [name(r[3]) for r in ra])
lc, rc = sim(3, "A1.7", SWORD, (-40, -40), None)
ld, rd = sim(3, "A1.7", SWORD, (-40, -40), None, skv=False)
check("5b: the line 2 binder without an enemy rider: the same final groups with SKV1 on and off",
      [json.dumps(r[3], sort_keys=True) for r in rc] == [json.dumps(r[3], sort_keys=True) for r in rd]
      and name(rc[0][3]) == "SKB1 bind A1.7" and not any("SKV1" in x for x in lc), [name(r[3]) for r in rc])
le, re_ = sim(3, "A1.6", CAV, (-200, -30), (-75.0, 240.0, None), roles=dict(ROLES, **{"A1.6": "hammer_left"}))
lf, rf = sim(3, "A1.6", CAV, (-200, -30), (-75.0, 240.0, None), roles=dict(ROLES, **{"A1.6": "hammer_left"}),
             skv=False)
check("5c: the rider tier keeps SKB1's own rider check: A1.6 binds with an enemy rider 190 m off, SKV1 on and off",
      name(re_[0][3]) == "SKB1 bind A1.6" and name(rf[0][3]) == "SKB1 bind A1.6", (name(re_[0][3]), name(rf[0][3])))

print("--- 6. the way back (rule 1) and safety")
tac = T.Tactician(DB, log=lambda s: None)
tac.anchor, tac.face = (0.0, 0.0), (0.0, 300.0)
line = [unit(i, SWORD, XS[i], 0) for i in XS]
p1 = SKV.back_spot(tac, unit("A1.7", SWORD, -200, 60), line)
check("6a: a binder out on the left wing goes behind the left line end (x -155, z -25: edge -140, 15 m out)",
      p1 is not None and abs(p1[1][0] + 155) < 1 and abs(p1[1][1] + 25) < 1 and p1[2] == "line end at A1.2", p1)
tight = [unit("A1.2", SWORD, -40, 0), unit("A1.3", SWORD, 0, 0), unit("A1.4", SWORD, 40, 0)]
p2 = SKV.back_spot(tac, unit("A1.7", SWORD, 0, 60), tight)
check("6b: a closed line (units 40 m wide, 40 m apart) has no gap: the nearest line end", p2 is not None
      and p2[2].startswith("line end at"), p2)
old = SKV.back_spot
SKV.back_spot = lambda *a: 1 / 0
try:
    lg, rg = sim(1, "A1.7", SWORD, (-40, -40), (-75.0, 240.0, None))
finally:
    SKV.back_spot = old
check("6c: an error inside SKV1 is logged once and SKB1 goes on as before (A1.7 binds)",
      name(rg[0][3]) == "SKB1 bind A1.7" and any(x.startswith("SKV1 error: ZeroDivisionError") for x in lg),
      (name(rg[0][3]), [x for x in lg if "error" in x]))

print("--- 7. guard: our own missile foot pulls back to the line in time from the oblique rider (MS1/ML1 rule 3)")
RM = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1", "A1.8": "missile"}
for tag, typ, ph in (("7a", SLING, "hold"), ("7b", JAV, "engage")):
    lm, rm = sim(40, "A1.8", typ, (-40, 50), (OBL[0] + h[0] * 380, OBL[1] + h[1] * 380, OBL[2]), roles=RM, phase=ph,
                 slinger=False)
    ah = [r for r in rm if r[1][1] > 0.0]
    check("%s: %s 50 m in front (%s) with the oblique rider 250 m off: back at the line while the rider is over 100 m "
          "away (MS1/ML1, run)" % (tag, typ, ph), rm[-1][1][1] <= 0.0 and all(dist(r[1], r[2]) > 100.0 for r in ah)
          and any(name(r[3]).startswith("Missiles covered") for r in rm),
          [(r[0], [round(v) for v in r[1]], round(dist(r[1], r[2])), name(r[3])) for r in ah][-2:])

print("RESULT %d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
