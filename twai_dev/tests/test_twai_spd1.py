"""test_twai_spd1.py - SPD1 (owner 22.11.): TWAI works at every battle speed (pause, slow, normal, fast, very fast).
One tick is one game second (the bridge timer runs in battle time); Python steps once per new tick and real second, so
fast-forward gives several ticks per step (session 20261122_194728 battle 3: 30 ticks in 7 to 13 s). Rules with
"seen within 2 ticks" or "a contact gap over 3 s" restarted every step there. twai_gamespeed measures the ticks per
Python step; the rules use its step windows. Scenes at 1, 3 and 6 ticks per step, a pause (the same tick 20 times) and
a double step on one tick. Synthetic scenes in metres, types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_spd1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_arbclaim as AC
import twai_breakuse as BU
import twai_gamespeed as SPD
import twai_genescape as GE
import twai_hammercharge as HC
import twai_pikewall as PKW
import twai_rearguard as RG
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


def unit(uid, typ, x, z, men=150):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": 40.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, ez=160.0):
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", PIKE, 0, 0), unit("A1.3", HOP, -42, 0),
          unit("A1.4", SWORD, 42, 0), unit("A1.5", CAV, 120, -20), unit("E1.1", SWORD, -20, ez),
          unit("E1.2", SWORD, 40, ez), unit("E1.3", CAV, 160, ez + 20)]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "phase": "battle"}


def stepped(k, n=6, start=100):
    """A tactician whose last n Python steps came k ticks apart (only the SPD1 hook runs)."""
    t = T.Tactician(DB, log=lambda s: None)
    for i in range(n):
        SPD.update(t, {"tick": start + i * k})
    return t


print("--- 1. twai_gamespeed: ticks per Python step")
t1, t3, t6 = stepped(1), stepped(3), stepped(6)
check("1a: 1 tick per step: window 2 = 2, window 3 = 3, dt 1 (old behaviour)",
      (SPD.window(t1, 2), SPD.window(t1, 3), SPD.dt(t1)) == (2, 3, 1),
      (SPD.window(t1, 2), SPD.window(t1, 3), SPD.dt(t1)))
check("1b: 3 ticks per step: window 2 = 6, dt 3", (SPD.window(t3, 2), SPD.dt(t3)) == (6, 3),
      (SPD.window(t3, 2), SPD.dt(t3)))
check("1c: 6 ticks per step: window 2 = 12, window 5 = 30", (SPD.window(t6, 2), SPD.window(t6, 5)) == (12, 30),
      (SPD.window(t6, 2), SPD.window(t6, 5)))
before = (SPD.window(t6, 2), SPD.dt(t6), list(t6._spd1["ticks"]))
for _ in range(20):
    SPD.update(t6, {"tick": 130})
check("1d: pause (tick 130 twenty times): nothing measured, repeated() true",
      (SPD.window(t6, 2), SPD.dt(t6), t6._spd1["ticks"]) == before and SPD.repeated(t6),
      (SPD.window(t6, 2), SPD.dt(t6), t6._spd1["ticks"]))
tj = stepped(1)
SPD.update(tj, {"tick": 105 + SPD.SPD1_MAX_STEP + 1})
tb = stepped(4)
SPD.update(tb, {"tick": 3})
check("1e: a jump over SPD1_MAX_STEP or a tick going back (new battle) restarts: window 2 = 2",
      (SPD.window(tj, 2), SPD.window(tb, 2)) == (2, 2), (SPD.window(tj, 2), SPD.window(tb, 2)))
t4 = stepped(4)
check("1f: without tac: the last tactician's steps when now is its tick, else plain",
      (SPD.window(None, 3, 120), SPD.window(None, 3, 121), SPD.dt(None, 120)) == (12, 3, 4),
      (SPD.window(None, 3, 120), SPD.window(None, 3, 121), SPD.dt(None, 120)))
WAS = SPD.SPD1_ON   # the run with the switch off (regression) keeps it off below
SPD.SPD1_ON = False
off = (SPD.window(t6, 2), SPD.dt(t6), SPD.window(None, 3, 120))
SPD.SPD1_ON = WAS
check("1g: switch off: plain n and dt 1", off == (2, 1, 3), off)
check("1h: no history (unit tests calling a rule directly): plain n", SPD.window(T.Tactician(DB), 2) == 2)


print("--- 2. rules at 1, 3 and 6 ticks per step give the same decision")


def per_k(fn):
    return {k: fn(k) for k in (1, 3, 6)}


def ge_job(k):
    """GE1 escape job seen at the previous step: still running at this step (job() before its refresh)."""
    t = stepped(k, 4)
    now = t._spd1["ticks"][-1]
    t.__dict__["ge1"] = {"job": {"gen": "A1.1", "seen": now - k}}
    return GE.job(t, now) is not None


r = per_k(ge_job)
check("2a: GE1 job of the previous step goes on at every speed", all(r.values()), r)
SPD.SPD1_ON = False
r_off = per_k(ge_job)
SPD.SPD1_ON = WAS
check("2b: switch off: the job is lost at 3 and 6 ticks per step (the bug)", r_off == {1: True, 3: False, 6: False}, r_off)


def hc_charge(k):
    """HC1: a rear charge recorded step by step keeps its first cone and counts as running before its refresh."""
    t = stepped(k, 1, 200)
    cones, running = [], []
    for i in range(5):
        now = 200 + i * k
        SPD.update(t, {"tick": now})
        running.append(HC._rec(t, "A1.5", now) is not None)
        HC.attacked(t, "A1.5", "E1.1", 170.0 if i == 0 else 40.0, 80.0 - 10 * i, now)
        cones.append(HC._mem(t)["att"]["A1.5"]["cone"])
    return running[1:] == [True] * 4 and len(set(cones)) == 1


r = per_k(hc_charge)
check("2c: HC1 charge record keeps its rear cone and runs at every speed", all(r.values()), r)


def rg_held(k):
    """RG1: the rear guard hold of the previous step counts for PH1 (held_by) before the new pass."""
    t = stepped(k, 4)
    now = t._spd1["ticks"][-1]
    t._rg = {"held": {"A1.2": ("E1.1", now - k)}}
    return RG.held_by(t, "A1.2", now) == "E1.1"


r = per_k(rg_held)
check("2d: RG1 hold of the previous step counts at every speed", all(r.values()), r)


def b2b_start(k):
    """B2b: first line contact for 24 game seconds starts the hammer (START_AFTER_S 20) at every speed."""
    t = stepped(k, 1, 300)
    t.h1 = object()
    res = None
    for i in range(24 // k + 1):
        now = 300 + i * k
        SPD.update(t, {"tick": now})
        res = BU.hammer_start(t, {"tick": now}, "hammer_left", True, [], [])
    return res


r = per_k(b2b_start)
check("2e: B2b 20 s contact clock starts the hammer at every speed", all(r.values()), r)
SPD.SPD1_ON = False
r_off = per_k(b2b_start)
SPD.SPD1_ON = WAS
check("2f: switch off: the contact clock restarts every step at 6 ticks per step (the bug)", r_off[6] is False, r_off)


def claim_live(k):
    """ARB1: a claim without its own end, rewritten at the previous step, still holds (stale rule 5 s)."""
    t = stepped(k, 4)
    now = t._spd1["ticks"][-1]
    return AC._live({"since": now - 3 * k, "seen": now - k, "until": None}, now)


r = per_k(claim_live)
check("2g: ARB1 claim of the previous step holds at every speed (also 6 > ARB1_STALE_S)", all(r.values()), r)


def wall(k, age):
    t = stepped(k, 4)
    now = t._spd1["ticks"][-1]
    t._pkw1 = {"mt": now - age, "phal": ["A1.2"]}
    return bool(PKW.block_ids(t, {"tick": now}))


check("2h: PKW1 block membership 8 ticks old counts at 8 ticks per step (very fast), PH2's 6 ticks at 1 per step",
      (wall(8, 8), wall(1, 6), wall(1, 7)) == (True, True, False), (wall(8, 8), wall(1, 6), wall(1, 7)))


print("--- 3. the whole tactician at 1, 3, 6 ticks per step, a pause and a double step")


def run(k, game_s=36, pause_at=None, double=False):
    t = T.Tactician(DB, log=lambda s: None)
    err = None
    tick = 100
    try:
        while tick <= 100 + game_s:
            reps = 20 if pause_at is not None and tick == pause_at else (2 if double else 1)
            for _ in range(reps):
                t.step(scene(tick))
            tick += k
    except Exception as e:  # noqa
        err = repr(e)
    groups = sorted((g.get("name"), g.get("task"), g.get("target")) for g in (t.last_groups or []))
    return err, groups, dict(t.roles)


base = run(1)
check("3a: 1 tick per step runs without an exception", base[0] is None and base[1], base[0])
for k in (3, 6):
    res = run(k)
    check("3b: %d ticks per step: no exception, same groups and roles as 1 tick per step" % k,
          res[0] is None and res[1:] == base[1:], (res[0], res[1] if res[1:] != base[1:] else ""))
res = run(1, pause_at=110)
check("3c: pause (tick 110 twenty times): no exception, same groups and roles", res[0] is None and res[1:] == base[1:],
      (res[0], res[1]))
res = run(1, double=True)
check("3d: double step on every tick: no exception, same groups and roles", res[0] is None and res[1:] == base[1:],
      (res[0], res[1]))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
