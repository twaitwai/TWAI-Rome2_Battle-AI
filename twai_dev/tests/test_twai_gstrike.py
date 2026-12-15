"""GSTRIKE (session 20261110_173138, owner: "the general's charge on the missile troops was always broken off a few
metres before the impact; he should arrive and stay 10 s, everything else as it is"): tests for GENERAL_STRIKE_COMMIT.
A strike on missile foot is carried through (no STRIKE_S timer, no re-check on the way), the melee escape ignores the
target, 10 s after the impact the strike ends. Free enemy cavalry still sends him away; other strikes keep the old rules.
Run: PYTHONPATH=. python3 test_twai_gstrike.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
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


import twai_exec as X     # noqa: E402
import twai_tactics as T  # noqa: E402

UNITS = os.path.join(MOD_CODE, "twai_units.json")
if not os.path.exists(UNITS):
    print("SKIP  (no twai_units.json)")
    sys.exit(0)
DB = T.UnitDB(UNITS)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}


def un(uid, typ, x, z, men=150, width=20.0, kind="inf", ammo=None, rng=0, bearing=0.0, routing=False):
    t = typ.lower()
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": routing, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": ammo, "range": rng, "width": width, "idle": False, "alt": 2.4, "bearing": bearing,
            "general": uid == "A1.1", "spear": any(w in t for w in X.SPEAR_WORDS)}


def mkst(units, tick):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
          "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def grp_of(groups, uid):
    return next((g for g in (groups or []) if uid in (g.get("units") or [])), None)


def tac(logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2", "A1.5": "hammer_left"}
    t.phase, t.phase_since = "engage", 0
    return t


OWN = [un("A1.1", "Rom_General", 20, 120, 75, kind="cav"), un("A1.2", "Rom_Hastati", -20, 200),
       un("A1.3", "Rom_Hastati", 20, 200), un("A1.4", "Rom_Triarii", 0, 140)]
FIGHT = [un("E1.2", "Gre_Hoplites", -20, 214, bearing=180.0), un("E1.3", "Gre_Hoplites", 20, 214, bearing=180.0)]
SKIRM = dict(un("E1.7", "Gre_Peltasts", 170, 160, 120, ammo=0, rng=80))


def run(commit=True, skirm_speed=4.0, gen_speed=9.0, secs=70, event=None, skirm=SKIRM, extra=()):
    """General rides to the skirmisher with the group order of the tactician; the skirmisher runs east. Returns the
    per-tick list (tick, group name, target, distance, cycle) and the log."""
    T.GENERAL_STRIKE_COMMIT = commit
    L = []
    t = tac(L)
    gp, sp = [20.0, 120.0], [skirm["x"], skirm["z"]]
    rows, extra_units = [], list(extra)
    for k in range(secs):
        gen = un("A1.1", "Rom_General", gp[0], gp[1], 75, kind="cav")
        sk = dict(skirm, x=sp[0], z=sp[1])
        units = [gen] + OWN[1:] + FIGHT + [sk] + extra_units
        if event:
            units = event(k, units, gp, sp)
        t.step(mkst(units, 400 + k), {})
        g = grp_of(t.last_groups, "A1.1")
        d = math.hypot(gp[0] - sp[0], gp[1] - sp[1])
        rows.append((k, g and g["name"], g and g.get("target"), d, g and g.get("cycle")))
        if g and g.get("task") == "attack":
            tgt = next((u for u in units if u["id"] == g.get("target")), None)
            if tgt:
                dd = math.hypot(tgt["x"] - gp[0], tgt["z"] - gp[1])
                if dd > 10.0:      # does not pass through the target
                    gp[0] += (tgt["x"] - gp[0]) / dd * min(gen_speed, dd - 10.0)
                    gp[1] += (tgt["z"] - gp[1]) / dd * min(gen_speed, dd - 10.0)
        elif g and g.get("task") == "move" and g.get("to"):
            to = g["to"]
            dd = math.hypot(to[0] - gp[0], to[1] - gp[1])
            if dd > 1.0:
                gp[0] += (to[0] - gp[0]) / dd * min(gen_speed, dd)
                gp[1] += (to[1] - gp[1]) / dd * min(gen_speed, dd)
        sp[0] += skirm_speed          # the skirmisher runs east
    T.GENERAL_STRIKE_COMMIT = True
    return rows, L


def strike_ticks(rows, tid="E1.7"):
    """Ticks of the FIRST continuous strike on tid."""
    out = []
    for r in rows:
        if r[1] == "General strike" and r[2] == tid:
            out.append(r[0])
        elif out:
            break
    return out


print("--- 1. skirmisher that runs away: the strike lasts longer than STRIKE_S and ends at the impact + hold")
rows, L = run()
st_ = strike_ticks(rows)
check("a strike on E1.7 starts (%s)" % (st_[:3],), bool(st_), rows[:5])
first = st_[0] if st_ else 0
imp = next((r[0] for r in rows if r[0] >= first and r[3] < T.CONTACT), None)
check("the general reaches the skirmisher (impact at tick %s, strike began %s)" % (imp, first), imp is not None, rows[-3:])
check("... the impact comes after STRIKE_S=%d s (old rule would have stopped him before: %s s)" % (T.STRIKE_S, imp and imp - first),
      imp is not None and imp - first > T.STRIKE_S, (first, imp))
check("on the way in he never turns away from his own target (no 'General evades' before the impact)",
      imp is not None and not any(r[1] in ("General evades", "General escapes") for r in rows if first <= r[0] < imp),
      [r[1] for r in rows if first <= r[0] < (imp or 99)])
if imp is not None:
    held = [r for r in rows if imp <= r[0] < imp + T.STRIKE_HOLD_S]
    check("... in the %d s after the impact the order stays 'General strike' on E1.7 (%d of %d ticks)" % (
        T.STRIKE_HOLD_S, sum(1 for r in held if r[1] == "General strike"), len(held)),
          all(r[1] == "General strike" and r[2] == "E1.7" for r in held), held)
    check("... the melee escape does not take him out of the melee with the target (no 'General escapes' while he holds)",
          not any(r[1] == "General escapes" for r in held), held)
    after = [r for r in rows if r[0] >= imp + T.STRIKE_HOLD_S + 1][:3]
    check("... after the hold the strike is over (%s)" % [r[1] for r in after], bool(after) and all(r[1] != "General strike" for r in after), after)
    check("... and he does not flee the battlefield because of the struck skirmisher (no 'Withdraw' in the 10 s after)",
          not any((r[1] or "").startswith("Withdraw") for r in rows if imp + T.STRIKE_HOLD_S <= r[0] <= imp + T.STRIKE_HOLD_S + 10),
          [r[1] for r in rows if imp + T.STRIKE_HOLD_S <= r[0] <= imp + T.STRIKE_HOLD_S + 10])
    check("log: impact on E1.7, stays 10 s", any("impact on E1.7" in s for s in L), L[-4:])
check("the strike group has cycle=False (the executor does not pull him out after 8 s)",
      any(r[4] is False for r in rows if r[1] == "General strike"), [r for r in rows if r[1] == "General strike"][:2])

print("--- 2. old rule (GENERAL_STRIKE_COMMIT off) shows the fault of 20261110_173138")
# old G13w6 rule, GW2 (owner 22.11. general.9) replaces it: the check scans all 70 s, and it passed only because Z13z7
# took the lone general off the field at the impact of his SECOND strike (tick 55, the slower peltasts in contact);
# with GW2 he stays (counter-charge ratio 1.8) and that strike reaches contact. The first strike is the same on and off.
import twai_genstay as _GW  # noqa: E402
_gw2, _GW.GW2_ON = _GW.GW2_ON, False
rowso, Lo = run(commit=False)
_GW.GW2_ON = _gw2
sto = strike_ticks(rowso)
check("old: the strike is cut off after STRIKE_S s without impact (%s ticks, %s)" % (len(sto), sto[:1]),
      bool(sto) and len(sto) <= T.STRIKE_S + 1 and not any(r[3] < T.CONTACT for r in rowso if r[1] == "General strike"), rowso[:3])

print("--- 3. a foot unit comes up beside the skirmisher on the way: the strike goes on")


def foot_arrives(k, units, gp, sp):
    if k >= 8:
        units = units + [un("E1.9", "Gre_Hoplites", sp[0] - 30, sp[1] + 20, 150, bearing=90.0)]
    return units


rows3, _ = run(event=foot_arrives)
rows3o, _ = run(commit=False, event=foot_arrives)
check("new: the strike on E1.7 lasts %d ticks despite E1.9 beside it" % len(strike_ticks(rows3)),
      len(strike_ticks(rows3)) > len(strike_ticks(rows3o)) + 5, (len(strike_ticks(rows3)), len(strike_ticks(rows3o))))
check("old: the strike broke off when E1.9 came (%d ticks)" % len(strike_ticks(rows3o)),
      len(strike_ticks(rows3o)) < 14, len(strike_ticks(rows3o)))

print("--- 4. free enemy cavalry comes at him: he still evades (safety unchanged)")


def cav_arrives(k, units, gp, sp):
    if k >= 6:
        units = units + [un("E1.1", "Gre_Royal_Cav", gp[0] + 60, gp[1] - 40, 60, kind="cav", bearing=270.0)]
    return units


rows4, _ = run(event=cav_arrives)
check("after E1.1 appears the general evades (%s)" % sorted({r[1] for r in rows4 if r[0] >= 8}),
      any(r[1] in ("General evades", "General escapes") for r in rows4 if r[0] >= 6), rows4[6:12])
check("... and does not keep striking (no strike ticks after the evade)",
      not any(r[1] == "General strike" for r in rows4 if r[0] >= next((x[0] for x in rows4 if x[1] == "General evades"), 999) + 2), rows4[6:14])

print("--- 5. another (non-target) enemy catches him during the hold: the escape works, the strike ends")
rows5, _ = None, None


def hoplite_on_him(k, units, gp, sp):
    # when the general is within 40 m of the target, a hoplite unit appears 12 m from him
    if math.hypot(gp[0] - sp[0], gp[1] - sp[1]) < 40:
        units = units + [un("E1.9", "Gre_Hoplites", gp[0] + 12, gp[1] - 2, 150, bearing=0.0)]
    return units


rows5, L5 = run(event=hoplite_on_him)
check("with E1.9 on him the general escapes (%s)" % sorted({r[1] for r in rows5}), any(r[1] == "General escapes" for r in rows5), rows5[-5:])

print("--- 6. the skirmisher is as fast as the general: no impact, the strike ends after STRIKE_COMMIT_MAX_S")
rows6, _ = run(skirm_speed=9.0, gen_speed=9.0, secs=75)
s6 = strike_ticks(rows6)
check("strike ticks %d, at most STRIKE_COMMIT_MAX_S=%d (+2)" % (len(s6), T.STRIKE_COMMIT_MAX_S),
      bool(s6) and T.STRIKE_S + 5 < len(s6) <= T.STRIKE_COMMIT_MAX_S + 2, len(s6))

print("--- 7. routing target (not missile foot): the old rules, no cycle=False from the commit")
rowsr, _ = run(skirm=un("E1.7", "Gal_Axewarriors", 150, 150, 120, routing=True), skirm_speed=3.0)
gr = [r for r in rowsr if r[1] in ("General strike", "General pursues")]
check("a fleeing unit is hunted as before (%s)" % sorted({r[1] for r in gr}), bool(gr), rowsr[:3])
check("... without cycle=False from the commit on a 'General strike' (%s)" % sorted({r[4] for r in gr if r[1] == "General strike"}),
      not any(r[1] == "General strike" and r[4] is False for r in gr) or any(r[1] == "General pursues" for r in gr)
      or T.GENERAL_ONLY_ROUTING, gr[:3])   # Z13z6: routing prey gets pursue with cycle=False itself; the commit never acts on it

print("--- 8. general_strike_target: target gone ends the strike at once")
T.GENERAL_STRIKE_COMMIT = True
Lg = []
tg = tac(Lg)
tg.step(mkst([OWN[0]] + OWN[1:] + FIGHT + [SKIRM], 400), {})
started = tg.gen_strike is not None
tg.step(mkst([OWN[0]] + OWN[1:] + FIGHT, 401), {})     # skirmisher no longer in the state
# Owner rule general.10 (GEN3, 25.11.): the general may then strike the rear of the bound hoplites at once, so a new
# strike on another target is fine; only the gone skirmisher must be dropped.
check("strike started (%s), after the target is gone the strike on E1.7 is cleared (%s)" % (started, tg.gen_strike),
      started and (tg.gen_strike is None or tg.gen_strike[0] != "E1.7"), tg.gen_strike)

print()
print("RESULT gstrike: %s (%d errors)" % ("OK" if not FAILS else "FAILED", len(FAILS)))
sys.exit(len(FAILS))
