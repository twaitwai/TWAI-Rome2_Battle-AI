"""test_twai_ph2.py - PH2 (game test 20261122_194728): the phalanx stays on for every pike and hoplite near his foot.
Battle 3 had 41 phalanx lines: the block membership of the last PKW1 pass counted only 2 ticks, the bridge ran 3+ ticks
per Python step (fast-forward), so PH1's own march rule switched the block off and on (GL1547 to GL1567). Battle 2:
PT1 opposite locks exempted members ("task" class) and PH1 switched them off (GL577 to GL608).
Synthetic scenes in metres, the line faces +z from the anchor (0, 0), types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_ph2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_pairfront as PRF
import twai_phalanx as PH
import twai_pikewall as PKW
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
PIKE, HOP, SWORD, GEN, CAV = ("Gre_Bronze_Shield_Pike", "AOR_9_lucanian_hoplites", "Gal_Shortswordsmen",
                              "Rom_General", "Rom_Equites")


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=40.0):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": width, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}


def tactician(logs, roles, st, phase="advance", posture="attack"):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = phase, 0, {"intent": "x", "posture": posture}, dict(roles)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.7": "line1"}


def units(tick, ez=120.0, bz=0.0, extra=()):
    """Block A1.3 (hoplite), A1.2 (pike), A1.6 (hoplite), sword A1.7; his foot E1.1, E1.2 ez ahead."""
    us = [unit("A1.1", GEN, 0, bz - 80, 100), unit("A1.3", HOP, -42, bz), unit("A1.2", PIKE, 0, bz),
          unit("A1.6", HOP, 42, bz), unit("A1.7", SWORD, 84, bz), unit("E1.1", SWORD, -20, ez),
          unit("E1.2", SWORD, 40, ez)] + list(extra)
    return scene(tick, us)


def line1(depth):
    return [{"name": "Line 1", "units": ["A1.3", "A1.2", "A1.6", "A1.7"], "task": "move", "to": [0, depth],
             "shape": "line", "face": [0, depth + 300], "run": False}]


def late(t, st, groups):
    """One late pass with PR1 off (as test_twai_phx1)."""
    PRF.PR1_ON = False
    try:
        PKW.apply(t, st, groups, t.foes(st))
    finally:
        PRF.PR1_ON = True
    return groups


def march(uid, depth, name=None, x=0.0):
    return {"name": name or "Line 1", "units": [uid], "task": "move", "to": [x, depth], "shape": "line"}


def wish(t, st, uid, g):
    u = st["by_id"][uid]
    return PH.want(t, u, g, set(PH.phal_keys(DB, u["type"])), t.foes(st), st)


print("--- 1. block membership over fast-forward tick jumps (PKW1_FRESH_TICKS)")
logs = []
st = units(100)
t = tactician(logs, ROLES, st)
late(t, st, line1(100))
ids = {"A1.2", "A1.3", "A1.6"}
check("1a: the pass at tick 100 makes A1.2, A1.3, A1.6 block members", PKW.block_ids(t, st) == ids,
      PKW.block_ids(t, st))
check("1b: tick jumps of 3, 4 and 6 keep the membership",
      all(PKW.block_ids(t, units(100 + k)) == ids for k in (3, 4, 6)),
      [PKW.block_ids(t, units(100 + k)) for k in (3, 4, 6)])
check("1c: a pass 7 ticks old is stale (no membership)", PKW.block_ids(t, units(107)) == set(),
      PKW.block_ids(t, units(107)))
PKW.PH2_ON = False
old3 = PKW.block_ids(t, units(103))
PKW.PH2_ON = True
check("1d: switch off: the old 2 ticks (a jump of 3 loses the membership)", old3 == set(), old3)
check("1e: PH1 gives no speed evidence for the block member 4 ticks after the pass (twai_phalanx._held)",
      PH._held(t, "A1.2", units(104)) == "block", PH._held(t, "A1.2", units(104)))

print("--- 2. the session case: on within 150 m on a march, no 'off (marches 103 m)'")
st4 = units(104)
w = wish(t, st4, "A1.3", march("A1.3", 103, x=-42))
check("2a: tick jump of 4, the hoplite marches 103 m with his foot 120 m away: phalanx on", w[0] == "on", w)
PKW.PH2_ON = False
w0 = wish(t, st4, "A1.3", march("A1.3", 103, x=-42))
PKW.PH2_ON = True
check("2b: switch off: the old PH1 march rule ('marches 103 m', off)", w0[0] == "off"
      and w0[1].startswith("marches 103"), w0)
far = units(104, ez=300.0)
wf = wish(t, far, "A1.3", march("A1.3", 103, x=-42))
check("2c: his foot 300 m away: the march beyond 150 m switches off as before", wf[0] == "off"
      and wf[1].startswith("marches"), wf)

print("--- 3. jobs: a PT1 lock and a Claude directive keep it on, exit groups, routing and hands-off do not")
logs = []
st = units(200)
t = tactician(logs, ROLES, st)
pt = march("A1.3", 103, "Plan: A1.3", x=-42)
pt.update(target="E1.1")
late(t, st, [pt] + [dict(line1(100)[0], units=["A1.2", "A1.6", "A1.7"])])
check("3a: the PT1-locked hoplite is no block member (task class keeps its job)",
      "A1.3" not in PKW.block_ids(t, st), PKW.block_ids(t, st))
w = wish(t, st, "A1.3", pt)
check("3b: ... but its phalanx stays on 120 m from his foot (by unit type)", w[0] == "on" and "PH2" not in w[1]
      and "phalanx line" in w[1], w)
cl = march("A1.3", 103, "Claude: A1.3", x=-42)
check("3c: a Claude directive march keeps it on too", wish(t, st, "A1.3", cl)[0] == "on", wish(t, st, "A1.3", cl))
wd = wish(t, st, "A1.3", march("A1.3", 103, "Withdraw A1.3", x=-42))
check("3d: a withdraw (exit) group: PH1's own march rule, off", wd[0] == "off", wd)
st_r = units(200)
st_r["by_id"]["A1.3"]["routing"] = True
check("3e: a routing hoplite gets no PH2 wish", PKW.ph2_wish(t, st_r["by_id"]["A1.3"], pt, t.foes(st_r), st_r) is None)
t.hands_off.add("A1.3")
check("3f: a hands-off hoplite gets no PH2 wish", PKW.ph2_wish(t, st["by_id"]["A1.3"], pt, t.foes(st), st) is None)
t.hands_off.discard("A1.3")
cav = scene(200, [u for u in units(200, ez=600.0)["units"]] + [unit("E1.5", CAV, 0, 100)])
check("3g: only his cavalry within 150 m: no PH2 wish (enemy foot only)",
      PKW.ph2_wish(t, cav["by_id"]["A1.3"], pt, t.foes(cav), cav) is None)
beh = scene(200, [u for u in units(200, ez=600.0)["units"]] + [unit("E1.5", SWORD, -42, -60)])
check("3i: his foot 60 m behind the hoplite: no PH2 wish (front only, test_twai_z15b)",
      PKW.ph2_wish(t, beh["by_id"]["A1.3"], pt, t.foes(beh), beh) is None)
check("3h: a sword unit gets no PH2 wish", PKW.ph2_wish(t, st["by_id"]["A1.7"], march("A1.7", 103), t.foes(st), st)
      is None)

print("--- 4. 60 s of a scripted advance with fast-forward tick jumps: no flicker")


def advance(on):
    """His foot walks from 200 m towards the block at 2 m per tick, the bridge jumps 1 to 5 ticks per Python step.
    Per step: PH1 (Tactician.abilities, last pass membership) first, then the late pass. Returns toggles per unit."""
    PKW.PH2_ON = on
    logs = []
    tick, ez = 300, 200.0
    st = units(tick, ez=ez)
    t = tactician(logs, ROLES, st)
    groups = late(t, st, line1(ez - 30))
    sent = {}
    jumps = [1, 4, 2, 5, 3]
    k = 0
    try:
        while tick < 360:
            j = jumps[k % len(jumps)]
            k += 1
            tick += j
            ez -= 2.0 * j
            st = units(tick, ez=ez)
            gof = {u: g for g in groups for u in g["units"]}
            out = []
            for uid in ("A1.2", "A1.3", "A1.6"):
                u = st["by_id"][uid]
                g = dict(gof.get(uid) or march(uid, ez - 30), to=[u["x"], ez - 30])   # a march towards his foot
                PH.unit(t, u, g, set(DB.get(u["type"]).get("active_abilities") or []), t.foes(st), st, out)
            for o in out:
                uid = o.split("=", 1)[1].split(",", 1)[0]
                sent[uid] = sent.get(uid, 0) + 1
            groups = late(t, st, line1(ez - 30))
    finally:
        PKW.PH2_ON = True
    return sent, PH.state(t).belief, logs


s_on, b_on, l_on = advance(True)
import twai_phaltruth as PHT
_ph3 = PHT.PH3_ON
PHT.PH3_ON = False   # PH3 pin (owner 23.11.: phalanx latch near his foot) for the old flicker scene only
s_off, b_off, l_off = advance(False)
PHT.PH3_ON = _ph3
check("4a: PH2 on: each block member toggles exactly once (on near his foot) over 60 s",
      all(s_on.get(x) == 1 for x in ("A1.2", "A1.3", "A1.6")) and all(b_on.get(x) == "on" for x in ("A1.2", "A1.3")),
      (s_on, b_on, [l for l in l_on if l.startswith("Phalanx")]))
check("4b: switch off: the old flicker (more toggles, 'off (marches' lines)",
      sum(s_off.values()) > sum(s_on.values()) and any("off (marches" in l for l in l_off),
      (s_off, [l for l in l_off if l.startswith("Phalanx")]))

print("--- 5. errors, switch")
try:
    bad = {"id": "A1.3", "type": HOP, "x": None, "z": None}
    ok = PKW.phalanx_wish(t, bad, {}, [unit("E1.1", SWORD, 0, 50)], units(200)) is None
except Exception as e:  # noqa
    ok = False
check("5a: broken input never raises (no wish); switch on by default, 6 ticks",
      ok and PKW.PH2_ON is True and PKW.PKW1_FRESH_TICKS == 6)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
