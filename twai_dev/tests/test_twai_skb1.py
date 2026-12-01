"""test_twai_skb1.py - SKB1: one unit binds a free skirmisher that alone keeps the LH1 line closed (twai_skirmbind.py,
owner report 01.12., battle 3: his slingers stood in front of our closed line for minutes, our swords stood idle).
Full Tactician.step scenes in metres, the line faces +z from the anchor (0, 0), types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_skb1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os

import twai_arbiter as ARB
import twai_bindsafe as SKV
import twai_skirmbind as SKB
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
SWORD, CAV, GEN, SLING, JAV = "Gal_Shortswordsmen", "Gal_Medium_Cav", "Rom_General", "Gre_Slingers", \
    "Gal_Karian_Skirmishers"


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


def scene(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}


def tactician(logs, roles, st):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = "engage", 0, {"intent": "x", "posture": "defend"}, dict(roles)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def gof(groups):
    return {u: g for g in groups for u in g["units"]}


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1"}


def base(extra=(), e11=None, line=("A1.2", "A1.3", "A1.4", "A1.5")):
    """Line A1.2..A1.5 at x -120, -40, 40, 120 (swords), our general 80 m behind. His slingers E1.11 stand 50 m out at
    x -75, outside every lane (as in the owner's battle: nobody may take them)."""
    xs = {"A1.2": -120, "A1.3": -40, "A1.4": 40, "A1.5": 120}
    us = [unit("A1.1", GEN, 0, -80, 100)] + [unit(i, SWORD, xs[i], 0) for i in line]
    us.append(e11 if e11 is not None else unit("E1.11", SLING, -75, 50, width=10.0))
    return us + list(extra)


def run(ticks, on=True, roles=ROLES, pt1=None):
    """ticks: [(tick, units)] stepped in order on one tactician. Returns logs, tactician, [(state, groups by unit)]."""
    SKB.SKB1_ON = on
    logs, out, t = [], [], None
    try:
        for tick, us in ticks:
            st = scene(tick, us)
            if t is None:
                t = tactician(logs, roles, st)
            t.step(st)
            out.append((st, gof(t.last_groups or [])))
    finally:
        SKB.SKB1_ON = True
    return logs, t, out


def skb(gs):
    return {u: g for u, g in gs.items() if str(g.get("name") or "").startswith("SKB1 ")}


print("--- 1. no free rider, no line 2: the line member with the nearest lane binds the slingers")
logs, t, out = run([(10, base())])
st, gs = out[0]
g = gs.get("A1.3") or {}
check("1a: A1.3 'SKB1 bind A1.3' attacks E1.11 (run, on_target_lost halt) after the full step, it left LH1's line "
      "for the job (lh1_line A1.2, A1.4, A1.5), the general is never the binder",
      g.get("name") == "SKB1 bind A1.3" and g.get("task") == "attack" and g.get("target") == "E1.11"
      and g.get("run") is True and g.get("on_target_lost") == "halt"
      and st.get("lh1_line") == ["A1.2", "A1.4", "A1.5"] and list(skb(gs)) == ["A1.3"], (g, st.get("lh1_line")))
check("1b: logged 'SKB1: A1.3 binds skirmisher E1.11 (line, 61 m)'",
      "SKB1: A1.3 binds skirmisher E1.11 (line, 61 m)" in logs, [l for l in logs if "SKB1" in l])
logs0, t0, out0 = run([(10, base())], on=False)
st0, gs0 = out0[0]
check("1d: switch off (old): no SKB1 group or log, A1.3 holds in the line, the line stays closed with A1.3",
      not skb(gs0) and not any("SKB1" in l for l in logs0) and "A1.3" in (st0.get("lh1_line") or [])
      and str((gs0.get("A1.3") or {}).get("name")).startswith("Line 1"), (gs0.get("A1.3"), st0.get("lh1_line")))

print("--- 2. tiers: a free rider first, then line 2, a busy rider is skipped")
R2 = dict(ROLES, **{"A1.6": "hammer_left"})
logs, t, out = run([(10, base([unit("A1.6", CAV, -200, -30)]))], roles=R2)
st, gs = out[0]
check("2a: the free rider A1.6 binds E1.11 (rider, 148 m), the line stays whole (A1.3 in lh1_line)",
      list(skb(gs)) == ["A1.6"] and (gs["A1.6"].get("target") == "E1.11")
      and "SKB1: A1.6 binds skirmisher E1.11 (rider, 148 m)" in logs and "A1.3" in (st.get("lh1_line") or []),
      (skb(gs), [l for l in logs if "SKB1" in l], st.get("lh1_line")))
logs, t, out = run([(10, base([unit("A1.6", CAV, -200, -30), unit("E1.3", SWORD, -200, -10)]))], roles=R2)
st, gs = out[0]
check("2b: a rider in melee (E1.3 touches A1.6) is not taken: the line member A1.3 binds instead",
      list(skb(gs)) == ["A1.3"], (skb(gs), [l for l in logs if "SKB1" in l]))
logs, t, out = run([(10, base([unit("A1.6", CAV, -200, -30), unit("E1.3", SWORD, -140, 10)]))], roles=R2)
check("2e: the rider's way to E1.11 passes 30 m from his swords E1.3 (bound by A1.2): not taken, A1.3 binds",
      list(skb(out[0][1])) == ["A1.3"], (skb(out[0][1]), [l for l in logs if "SKB1" in l]))
R3 = dict(ROLES, **{"A1.7": "line2"})
logs, t, out = run([(10, base([unit("A1.7", SWORD, -40, -40)]))], roles=R3)
st, gs = out[0]
check("2c: no rider: the line 2 unit A1.7 binds E1.11 ('line 2, 97 m'), A1.3 stays in the line; the group has the "
      "arbiter class task (CO1, BF1 and CMD6b leave it alone)",
      list(skb(gs)) == ["A1.7"] and "SKB1: A1.7 binds skirmisher E1.11 (line 2, 97 m)" in logs
      and "A1.3" in (st.get("lh1_line") or []) and ARB.owner_of("SKB1 bind A1.7") == ("SKB1", "task"),
      (skb(gs), [l for l in logs if "SKB1" in l]))

print("--- 3. tiers of the trigger: only skirmishers free (line member too), other enemies free (battle 3)")
far = unit("E1.5", SWORD, 120, 150)
logs, t, out = run([(10, base([far]))])
l_off, t_off, out_off = run([(10, base([far]))], on=False)
check("3a: battle 3 (slingers 50 m in front, his free spears E1.5 elsewhere), only line members: no line member "
      "leaves, the final groups equal those with SKB1 off",
      not skb(out[0][1]) and not any("SKB1" in l for l in logs)
      and json.dumps(t.last_groups, sort_keys=True) == json.dumps(t_off.last_groups, sort_keys=True), skb(out[0][1]))
logs, t, out = run([(10, base([far, unit("A1.7", SWORD, -40, -40)]))], roles=R3)
st, gs = out[0]
check("3h: battle 3 with a line 2 unit: A1.7 binds E1.11 ('line 2, 97 m, other enemies free'), all 4 line members "
      "stay in lh1_line", list(skb(gs)) == ["A1.7"] and st.get("lh1_line") == ["A1.2", "A1.3", "A1.4", "A1.5"]
      and "SKB1: A1.7 binds skirmisher E1.11 (line 2, 97 m, other enemies free)" in logs,
      (skb(gs), st.get("lh1_line"), [l for l in logs if "SKB1" in l]))
R4 = dict(R3, **{"A1.6": "hammer_left"})
SKV.SKV1_ON = False   # SKV1 (01.12.) sends no foot binder with this rider near (test_twai_skv1.py 4a); here SKB1 alone
try:
    logs, t, out = run([(10, base([far, unit("A1.7", SWORD, -40, -40), unit("A1.6", CAV, -200, -30),
                                   unit("E1.9", CAV, -75, 140)]))], roles=R4)
    i90 = list(skb(out[0][1]))
    logs115, t, out115 = run([(10, base([far, unit("A1.7", SWORD, -40, -40), unit("A1.6", CAV, -200, -30),
                                         unit("E1.9", CAV, -75, 165)]))], roles=R4)
finally:
    SKV.SKV1_ON = True
check("3i: battle 3 with a free enemy rider E1.9 90 m (and, FX2 start hysteresis, 115 m: under SKB1_CAV_START_M "
      "130 m) from the slingers: our rider A1.6 is not sent, A1.7 (line 2) binds (SKV1 off)",
      i90 == ["A1.7"] and list(skb(out115[0][1])) == ["A1.7"], (i90, skb(out115[0][1]), [l for l in logs115 if "SKB1" in l]))
logs, t, out = run([(10, base([far, unit("A1.7", SWORD, -40, -40), unit("A1.6", CAV, -200, -30),
                               unit("E1.9", CAV, -75, 140)]))], roles=R4)
check("3k: the same with SKV1 on: no binder at all (A1.7 could not get back before E1.9)", not skb(out[0][1])
      and any(l.startswith("SKV1: A1.7 not sent on E1.11") for l in logs), (skb(out[0][1]), [l for l in logs if "SKV1" in l]))
logs, t, out = run([(10, base([far, unit("A1.7", SWORD, -40, -40)], e11=unit("E1.11", SLING, -75, 95, width=10.0)))],
                   roles=R3)
check("3j: battle 3 with the slingers 95 m in front (over 80 m): no binder while other enemies are free",
      not skb(out[0][1]), (skb(out[0][1]), [l for l in logs if "SKB1" in l]))
logs, t, out = run([(10, base(e11=unit("E1.11", JAV, -75, 50, width=10.0)))])
check("3c: javelin foot (javelin_inf) counts as a skirmisher: A1.3 binds it", list(skb(out[0][1])) == ["A1.3"],
      skb(out[0][1]))
logs, t, out = run([(10, base([unit("E1.12", SLING, 75, 70, width=10.0)]))])
gs = out[0][1]
check("3d: two skirmishers: one job only, on the nearer E1.11",
      len(skb(gs)) == 1 and list(skb(gs).values())[0].get("target") == "E1.11", skb(gs))
logs, t, out = run([(10, base(line=("A1.2", "A1.3")))], roles={"A1.1": "general", "A1.2": "line1", "A1.3": "line1"})
check("3e: a line of 2 gives no member away (no binder)", not skb(out[0][1]), skb(out[0][1]))
logs, t, out = run([(10, base(e11=unit("E1.11", SLING, -75, -60, width=10.0)))])
check("3g: slingers behind the line: no line member turns round for them (no binder without a rider)",
      not skb(out[0][1]), skb(out[0][1]))

print("--- 4. the job holds in contact, ends: line open, routs, runs off, free melee enemy, 40 s (then a pause)")
logs, t, out = run([(10, base()), (11, base(e11=unit("E1.11", SLING, -40, 20, width=10.0)))])
check("4a: A1.3 touches E1.11, the last free enemy: the line dissolves, 'SKB1: A1.3 stops binding E1.11 (line "
      "open)', no SKB1 group", "SKB1: A1.3 stops binding E1.11 (line open)" in logs and not skb(out[1][1])
      and "LH1: line dissolves (every enemy land unit is bound)" in logs,
      [l for l in logs if "SKB1" in l or "LH1" in l])
E12 = unit("E1.12", SLING, 75, 70, width=10.0)
logs, t, out = run([(10, base([E12])), (11, base([E12], e11=unit("E1.11", SLING, -40, 20, width=10.0)))])
check("4j: A1.3 touches E1.11 while E1.12 keeps the line closed: the bind holds (no pull out, no ping-pong)",
      (out[1][1].get("A1.3") or {}).get("name") == "SKB1 bind A1.3" and not any("stops" in l for l in logs
                                                                                if l.startswith("SKB1")),
      [l for l in logs if "SKB1" in l])
E2 = unit("E1.2", SWORD, 40, 22)   # bound by A1.4: his foot stays near, PR1 keeps the line order
logs, t, out = run([(10, base([E2])), (11, base([E2], e11=unit("E1.11", SLING, -75, 50, width=10.0, routing=True)))])
check("4b: E1.11 routs: 'stops binding E1.11 (routs)'", "SKB1: A1.3 stops binding E1.11 (routs)" in logs,
      [l for l in logs if "SKB1" in l])
logs, t, out = run([(10, base([E2])), (11, base([E2], e11=unit("E1.11", SLING, -75, 190, width=10.0)))])
check("4c: E1.11 runs 195 m from the line: 'stops binding E1.11 (runs off 195 m from the line)', A1.3 back in it",
      "SKB1: A1.3 stops binding E1.11 (runs off 195 m from the line)" in logs and not skb(out[1][1])
      and "A1.3" in (out[1][0].get("lh1_line") or []), [l for l in logs if "SKB1" in l])
logs, t, out = run([(10, base()), (11, base(e11=unit("E1.11", SLING, -75, 190, width=10.0))), (12, base())])
check("4h: PR1 lets go of the line for a tick (his foot 193 m away): no SKB1 group then, but the pairing attacks "
      "E1.11 itself, so the job counts as kept: SKB1 group again next tick, one start line, no end line",
      not skb(out[1][1]) and skb(out[2][1]) and [l for l in logs if l.startswith("SKB1")]
      == ["SKB1: A1.3 binds skirmisher E1.11 (line, 61 m)"], [l for l in logs if "SKB1" in l])
logs, t, out = run([(k, base()) for k in range(10, 40, 3)])
check("4k: fast game speed (3 ticks per step): the job holds every step, one start line, no end line",
      all(skb(gs) for _s, gs in out) and [l for l in logs if l.startswith("SKB1")]
      == ["SKB1: A1.3 binds skirmisher E1.11 (line, 61 m)"], [l for l in logs if "SKB1" in l])
logs, t, out = run([(10, base()), (11, base([far]))])
check("4d: a free melee enemy shows up: the line binder goes back (lost: free melee or cavalry enemy E1.5)",
      "SKB1: A1.3 stops binding E1.11 (lost: free melee or cavalry enemy E1.5)" in logs and not skb(out[1][1]),
      [l for l in logs if "SKB1" in l])
A6 = unit("A1.6", CAV, -200, -30)
logs, t, out = run([(10, base([A6])), (11, base([A6, far, unit("E1.9", CAV, -75, 165)])),
                    (12, base([A6, far, unit("E1.9", CAV, -75, 145)]))], roles=R2)
sk = [l for l in logs if l.startswith("SKB1")]
check("4i: a rider binder keeps its job when a free melee enemy shows up and while his free rider E1.9 stands 115 m "
      "from E1.11 (FX2: ends at SKB1_CAV_M 100 m, not at the 130 m start); at 95 m it ends",
      (out[1][1].get("A1.6") or {}).get("name") == "SKB1 bind A1.6" and not any("stops" in l for l in sk[:-1])
      and sk[-1] == "SKB1: A1.6 stops binding E1.11 (lost: enemy rider E1.9 95 m from E1.11)", sk)
logs, t, out = run([(k, base()) for k in range(10, 72)])
ends = [l for l in logs if l.startswith("SKB1: A1.3 stops")]
check("4e: after 40 s: 'SKB1: A1.3 stops binding E1.11 (40 s)' once by tick 50; until then A1.3 is out of lh1_line "
      "every tick (LH1 never pulls it back)", ends == ["SKB1: A1.3 stops binding E1.11 (40 s)"] and not skb(out[40][1])
      and skb(out[39][1]) and all("A1.3" not in (s.get("lh1_line") or []) for s, _g in out[:40]),
      (ends, [l for l in logs if "SKB1" in l]))
check("4f: retry pause 20 s: no binder at ticks 51 to 69, a new one at tick 70",
      not any(skb(gs) for _st, gs in out[41:60]) and bool(skb(out[60][1]))
      and logs.count("SKB1: A1.3 binds skirmisher E1.11 (line, 61 m)") == 2, [l for l in logs if "SKB1" in l])

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
