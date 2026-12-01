"""test_twai_pkw2.py - PKW2: the phalanx block marches as ONE line at its slowest walk (twai_marchline.py).
Scene from game test 20261130_151845 battle 2 (TWAI defends), t=142-198: the WS1 slots of A1.2 jumped between the AP1
anchor slot and the PKW1 wait slot (x 35 -> 51 -> 29 -> 42 -> 29) while PKW1 waited 5 to 7 m ahead twelve times.
Synthetic: block A1.3 (pike), A1.2 (pike), A1.6 (hoplites, the slowest walk 1.25 m/s), swords beside, the line
target 70 m ahead (+z). Each tick the full Tactician.step runs and every block unit walks towards its executor slot at
its own walk speed (db speed_walk). Start: python twai_dev\\tests\\test_twai_pkw2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_exec as X
import twai_marchline as MLN
import twai_pikewall as PKW
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
PIKE, HOP, SWORD, GEN = "Gre_Bronze_Shield_Pike", "Gre_Hoplites", "Gal_Shortswordsmen", "Rom_General"
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=25.0):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": width, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.4": "line1", "A1.5": "line1"}
BLOCK = ("A1.3", "A1.2", "A1.6")


def b2_units(extra=()):
    return [unit("A1.1", GEN, 0, -80, 100), unit("A1.4", SWORD, -90, 0), unit("A1.3", PIKE, -27, 0),
            unit("A1.2", PIKE, 0, 0), unit("A1.6", HOP, 27, 0), unit("A1.5", SWORD, 90, 0),
            unit("E1.1", SWORD, -60, 600), unit("E1.2", SWORD, 60, 600)] + list(extra)


def tactician(logs, st, roles=ROLES):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = "hold", 0, {"intent": "x", "posture": "defend"}, dict(roles)
    t.anchor, t.face, t.front_ref = (0.0, 70.0), (0.0, 370.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def slots(groups, st):
    ex = X.Executor()
    ex.set_plan({"intent": "t", "groups": [dict(g) for g in groups]}, st)
    out = {}
    for g in ex.groups:
        out.update(g.get("slots") or {})
    return out


def gof(groups):
    return {u: g for g in groups for u in g["units"]}


def walk(st, sl, stop=(), only=BLOCK, vmax=None):
    for uid in only:
        u = st["by_id"][uid]
        if uid in stop or uid not in sl:
            continue
        v = vmax or float((DB.get(u["type"]) or {}).get("speed_walk") or 1.0)
        dx, dz = sl[uid][0] - u["x"], sl[uid][1] - u["z"]
        d = math.hypot(dx, dz)
        k = min(1.0, v / d) if d > 0 else 0.0
        u["x"] += dx * k
        u["z"] += dz * k


def run(t, st, t0, t1, stop=None, vmax=None):
    """Steps t0..t1; stop(tick) -> ids that do not move this tick. Returns [(tick, groups, slots)]."""
    out = []
    for k in range(t0, t1 + 1):
        st["tick"] = k
        t.step(st)
        sl = slots(t.last_groups, st)
        out.append((k, t.last_groups, sl))
        walk(st, sl, stop(k) if stop else (), vmax=vmax)
    return out


print("--- 1. B2 t=142-198: the block marches as one line, no wait slots, no forward-back-forward")
logs = []
st = scene(142, b2_units())
t = tactician(logs, st)
R = run(t, st, 142, 198)
in_wall = all(set(gof(g).get(x, {}).get("name") == PKW.WALL for x in BLOCK) == {True} for _k, g, _s in R)
check("1a: every tick the whole block is in the one 'Line 1 pike wall' group (no 'waits' group, nobody leaves it)",
      in_wall and not any(gr["name"].startswith(PKW.WALL + " waits") for _k, g, _s in R for gr in g),
      [(k, [(gr["name"], gr["units"]) for gr in g if "wall" in gr["name"]]) for k, g, _s in R[:3]])
xs = [s["A1.2"][0] for _k, _g, s in R if "A1.2" in s]
check("1b: A1.2's slot lateral stays put (x range %.1f m, the game had 22 m)" % (max(xs) - min(xs)),
      len(xs) == len(R) and max(xs) - min(xs) <= 1.0, xs[:10])
zs = [s["A1.2"][1] for _k, _g, s in R]
check("1c: A1.2's slot depth never goes back (no forward-back-forward)", all(b >= a - 0.01 for a, b in zip(zs, zs[1:])),
      zs)
check("1d: no PKW1 wait line in the log", not any(l.startswith("PKW1: ") and "waits for the pike wall" in l
                                                   for l in logs), [l for l in logs if "PKW1" in l][:5])
zz = {x: st["by_id"][x]["z"] for x in BLOCK}
check("1e: after 57 s the block stands level (depth spread %.1f m, at most %d m) and advanced 40 to 75 m (%.0f m)"
      % (max(zz.values()) - min(zz.values()), MLN.PKW2_LAG_M, min(zz.values())),
      max(zz.values()) - min(zz.values()) <= MLN.PKW2_LAG_M and 40.0 <= min(zz.values()) <= 75.0, zz)
check("1f: the march pace is the slowest walk: the hoplites A1.6 (1.25 m/s) never lag more than %d m behind the slot"
      % MLN.PKW2_LAG_M, all(s["A1.6"][1] - 0.0 >= 0 for _k, _g, s in R)
      and max(s["A1.6"][1] for _k, _g, s in R[:20]) <= 20 * 1.25 + MLN.PKW2_LEAD_M + 5.0,
      [round(s["A1.6"][1]) for _k, _g, s in R[:20]])

print("--- 2. a member that falls behind holds the block")
logs = []
st = scene(142, b2_units())
t = tactician(logs, st)
R = run(t, st, 142, 215, stop=lambda k: ("A1.6",) if 150 <= k < 160 else ())
z_hold = [s["A1.2"][1] for k, _g, s in R if 155 <= k < 160]
check("2a: A1.6 stopped for 10 s: the block's slot depth holds within one 5 m grid step (%s)" % z_hold,
      z_hold and max(z_hold) - min(z_hold) <= 5.0, z_hold)
check("2b: logged 'PKW2: block holds its march depth for A1.6'",
      any(l.startswith("PKW2: block holds its march depth for A1.6") for l in logs), [l for l in logs if "PKW2" in l])
check("2c: when A1.6 walks again the block marches on (logged)", any(l.startswith("PKW2: block marches on") for l in logs)
      and R[-1][2]["A1.2"][1] > max(z_hold) + 4.0, ([l for l in logs if "PKW2" in l], R[-1][2]["A1.2"]))
lag = max(st["by_id"]["A1.2"]["z"], st["by_id"]["A1.3"]["z"]) - st["by_id"]["A1.6"]["z"]
check("2d: nobody walks away from the slow one: the lead over A1.6 is at most %d m + one grid step (%.1f m)"
      % (MLN.PKW2_LAG_M, lag), lag <= MLN.PKW2_LAG_M + 5.0, lag)

print("--- 3. the depth rule itself (twai_marchline.march)")
logs = []
st = scene(300, b2_units())
t = tactician(logs, st)
mem = {"wait": {"A1.2"}}
mb = [st["by_id"][x] for x in BLOCK]
w, d0 = MLN.march(t, st, mem, mb, 70.0, (0.0, 1.0))
check("3a: a new march starts %d m ahead of the rearmost member, PKW1's waits are emptied"
      % MLN.PKW2_LEAD_M, abs(d0 - MLN.PKW2_LEAD_M) < 0.01 and w == set() and mem["wait"] == set(), (d0, w, mem))
st["tick"] = 301
w, d1 = MLN.march(t, st, mem, mb, 70.0, (0.0, 1.0))
check("3b: one second later it advanced by the slowest walk (1.25 m/s) at most", abs(d1 - d0) <= 1.25 + 0.01
      and d1 > d0, (d0, d1))
st["tick"] = 302
w, d2 = MLN.march(t, st, mem, mb, d1 - 3.0, (0.0, 1.0))
check("3c: the target 3 m behind (one grid jitter): the depth stays (no step back)", abs(d2 - d1) < 0.01, (d1, d2))
st["tick"] = 303
w, d3 = MLN.march(t, st, mem, mb, -30.0, (0.0, 1.0))
check("3d: the line falls back 30 m: the depth follows at once", abs(d3 + 30.0) < 0.01, d3)
st2 = scene(400, b2_units([unit("A1.7", PIKE, 0, -80)]))
t2 = tactician([], st2, dict(ROLES, **{"A1.7": "reserve"}))
mb2 = [st2["by_id"][x] for x in BLOCK + ("A1.7",)]
_w, e0 = MLN.march(t2, st2, {"wait": set()}, mb2, 70.0, (0.0, 1.0))
check("3e: a pike joining 80 m behind (from the reserve) does not hold the block", e0 >= MLN.PKW2_LEAD_M - 0.01, e0)
logs = []
st3 = scene(500, b2_units())
t3 = tactician(logs, st3)
mb3 = [st3["by_id"][x] for x in BLOCK]
mem3 = {"wait": set()}
for k in range(500, 530):
    st3["tick"] = k
    for x in ("A1.3", "A1.2"):
        st3["by_id"][x]["z"] = min(st3["by_id"][x]["z"] + 1.25, MLN.PKW2_LAG_M + 2.0 + (k - 500) * 0.0 + 6.0)
    t3.poshist.setdefault("A1.6", []).append((k, 27.0, 0.0))
    _w, dk = MLN.march(t3, st3, mem3, mb3, 70.0, (0.0, 1.0))
check("3f: A1.6 stuck (no gain) while the block held %d s: it no longer holds it, logged" % 15,
      any(l.startswith("PKW2: A1.6 does not hold the block's march") for l in logs) and dk > MLN.PKW2_LAG_M + 0.5,
      (dk, [l for l in logs if "PKW2" in l]))

print("--- 4. switch and old rule")
MLN.PKW2_ON = False
try:
    logs = []
    st = scene(142, b2_units())
    st["by_id"]["A1.2"]["z"] = 10.0
    t = tactician(logs, st)
    t.step(st)
    g_off = gof(t.last_groups).get("A1.2", {}).get("name")
finally:
    MLN.PKW2_ON = True
check("4a: PKW2_ON off: the old PKW1 wait for a pike 10 m ahead", g_off == PKW.WALL + " waits", g_off)
logs = []
st = scene(142, b2_units())
st["by_id"]["A1.2"]["z"] = 10.0
t = tactician(logs, st)
t.step(st)
check("4b: PKW2 on, the same scene: A1.2 stays in the wall group, no wait",
      gof(t.last_groups).get("A1.2", {}).get("name") == PKW.WALL and not t._pkw1.get("wait"),
      gof(t.last_groups).get("A1.2"))

print("--- 5. coordinator: the march speed comes from the observed speed (phalanx on: no hold-and-go)")
logs = []
st = scene(142, [unit("A1.1", GEN, 0, -80, 100), unit("A1.3", PIKE, -27, 0), unit("A1.2", PIKE, 0, 0),
                 unit("A1.6", HOP, 27, 0), unit("E1.1", SWORD, -60, 600), unit("E1.2", SWORD, 60, 600)])
t = tactician(logs, st, {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1"})
PHS = __import__("twai_phalanx").state(t)
for x in BLOCK:
    PHS.belief[x] = "on"
st["tick"] = 141
t.step(st)
for x, (sx, _sz) in slots(t.last_groups, st).items():   # each member starts on its slot lateral (no sideways walk)
    if x in BLOCK:
        st["by_id"][x]["x"] = sx
t._pkw2 = None
ds = []
for k in range(142, 202):
    st["tick"] = k
    for x in BLOCK:
        PHS.belief[x] = "on"
    t.step(st)
    ds.append(t._pkw2["d"])
    walk(st, slots(t.last_groups, st), vmax=0.7)   # the phalanx walks 0.7 m/s (db 1.25 to 1.5)
steps = [b - a for a, b in zip(ds[10:], ds[11:])]
check("5a: phalanx on, every member walks 0.7 m/s: no PKW2 hold in 60 s", not any(l.startswith("PKW2: block holds")
                                                                                for l in logs), [l for l in logs if "PKW2" in l])
check("5b: the depth advances every second after the first 10 s (no stand), at 0.5 to 0.9 m/s",
      steps and min(steps) > 0.3 and 0.5 <= sum(steps) / len(steps) <= 0.9, [round(x, 2) for x in steps])
zz = [st["by_id"][x]["z"] for x in BLOCK]
check("5c: the block stays level (spread %.1f m) and the depth leads the rearmost by at most %d m"
      % (max(zz) - min(zz), MLN.PKW2_LAG_M), max(zz) - min(zz) <= 2.0 and ds[-1] - min(zz) <= MLN.PKW2_LAG_M + 0.01,
      (zz, ds[-1]))
logs = []
st = scene(600, b2_units())
t = tactician(logs, st)
mb = [st["by_id"][x] for x in BLOCK]
for x in ("A1.3", "A1.2"):
    st["by_id"][x]["z"] = 30.0
st["by_id"]["A1.6"]["z"] = 20.0
t._pkw2 = {"d": 30.0, "t": 599, "hold": None, "stuck": set(), "said": None, "obs": {}, "wl": {}}
_w, h0 = MLN.march(t, st, {"wait": set()}, mb, 70.0, (0.0, 1.0))
check("5d: one member truly 10 m behind: the depth stands (hold logged)", abs(h0 - 30.0) < 0.01
      and any(l.startswith("PKW2: block holds its march depth for A1.6 (10 m") for l in logs), (h0, logs))
st["tick"] = 601
st["by_id"]["A1.6"]["z"] = 23.0
_w, h1 = MLN.march(t, st, {"wait": set()}, mb, 70.0, (0.0, 1.0))
check("5e: back within %d m (7 m): the depth moves on" % MLN.PKW2_LAG_M, h1 > 30.0, h1)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
