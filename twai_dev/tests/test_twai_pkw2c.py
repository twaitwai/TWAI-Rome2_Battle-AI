"""test_twai_pkw2c.py - PKW2c: one slow reading no longer becomes the block's march speed (twai_marchline.py).
Game test 20261206_000910 battle 2: A1.3 walked ~0.7 m/s (t=514-529), slowed and stood at (216,-29) with its slot ahead;
the 5 s average sank through 0.10 m/s, stayed stored (readings under PKW2_OBS_MIN dropped, the probe needed lag < 1 m)
and the block marched at "0.10 m/s" for minutes (A1.2 53 m in 164 s). Replays of that reading pattern on
twai_marchline.observe, then the full Tactician.step with a stop-and-go member (switch on and off).
Start: python twai_dev\\tests\\test_twai_pkw2c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_exec as X
import twai_marchline as MLN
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


class Tac(object):
    def __init__(self):
        self.db, self.poshist, self.logs = DB, {}, []

    def log(self, s):
        self.logs.append(s)


WALK = float((DB.get(HOP) or {}).get("speed_walk") or 1.0)
FLOOR = MLN.PKW2C_FLOOR_K * WALK * MLN.PKW2_PHAL_K


def replay(speeds, lag=10.0, on=True, start=500):
    """A1.3 (hoplites, phalanx belief off) walks speeds[i] m/s in second i, its slot `lag` m ahead each step. Returns
    (tac, mem, stored speed after each step)."""
    MLN.PKW2C_ON = on
    tac, m = Tac(), {"d": None, "t": None, "hold": None, "stuck": set(), "said": None, "obs": {}, "wl": {}}
    u = {"id": "A1.3", "type": HOP}
    z, out = 0.0, []
    for i, v in enumerate([0.0] + list(speeds)):
        z += v
        tac.poshist.setdefault("A1.3", []).append((start + i, 216.0, -z))
        MLN.observe(tac, m, u, start + i, lag if not callable(lag) else lag(i))
        out.append(m["obs"].get(("A1.3", False)))
    MLN.PKW2C_ON = True
    return tac, m, out


# 1. the game case: walk 0.7, slow down, stand with the slot ahead
GAME = [0.7] * 10 + [0.45, 0.3, 0.2, 0.12, 0.05] + [0.0] * 20
_t, _m, old = replay(GAME, on=False)
check("1a: switch off (old code): the stop locks the march speed near the 0.10 floor (%.2f)" % old[-1],
      old[-1] is not None and old[-1] <= 0.3, old[-6:])
tac, m, new = replay(GAME)
check("1b: PKW2c: after the stop the march speed stays at the walk (%.2f >= 0.6)" % new[-1],
      new[-1] is not None and new[-1] >= 0.6, new[-6:])
check("1c: standing seconds give no reading (all kept readings >= %.2f)" % (MLN.PKW2C_MOVE_K * WALK),
      all(v >= MLN.PKW2C_MOVE_K * WALK for v in m["rd"][("A1.3", False)].values()), m["rd"])
check("1d: at most %d readings kept" % MLN.PKW2C_N, len(m["rd"][("A1.3", False)]) <= MLN.PKW2C_N, m["rd"])
lg = [l for l in tac.logs if l.startswith("PKW2c: A1.3 march speed")]
check("1e: one 'PKW2c: A1.3 march speed ... (was ..., readings ...)' line, no spam",
      1 <= len(lg) <= 2 and "(was " in lg[0] and "readings " in lg[0], tac.logs)
check("1f: the PH4c walk marks (wl) are still kept", bool(m["wl"].get("A1.3")), m["wl"])

# 2. a single slow second among walking seconds
_t, _m, v2 = replay([0.65] * 6 + [0.12] + [0.65] * 6)
check("2a: one slow reading (0.12) does not become the march speed (%.2f)" % v2[-1], v2[-1] >= 0.6, v2)
check("2b: fewer than 3 readings: no measured speed yet", v2[2] is None, v2[:4])

# 3. the 5 m slot grid: walk 2 s, stand 3 s, the march depth always more than 2.5 m ahead
GRID = ([0.65] * 2 + [0.0] * 3) * 6
_t, _m, o3 = replay(GRID, on=False)
_t, _m, n3 = replay(GRID)
check("3a: switch off: stop-and-go sinks the stored speed (%.2f < 0.4)" % o3[-1], o3[-1] < 0.4, o3[-8:])
check("3b: PKW2c: stop-and-go keeps the real walk pace (%.2f >= 0.6)" % n3[-1], n3[-1] >= 0.6, n3[-8:])

# 4. the floor: slow readings just above the moving share, below the floor
SLOW = MLN.PKW2C_MOVE_K * WALK + 0.02
_t, _m, f4 = replay([SLOW] * 5)
check("4a: few slow readings (%.2f): the floor %.2f holds" % (SLOW, FLOOR), abs(f4[-1] - FLOOR) < 0.01, f4)
_t, _m, f5 = replay([SLOW] * (MLN.PKW2C_N + 4))
check("4b: %d readings all below the floor: the measured pace is taken (%.2f)" % (MLN.PKW2C_N, f5[-1]),
      abs(f5[-1] - SLOW) < 0.01, f5[-4:])
_t, _m, f6 = replay([3.0] * 6)
check("4c: never above the db walk (%.2f)" % WALK, f6[-1] is not None and f6[-1] <= WALK + 1e-9, f6)

# 5. recovery without the 1 m gate: a member standing 4 m behind its march depth probes up
_t, m5, p5 = replay([0.45] * 5 + [0.0] * 6, lag=4.0)
v_meas = max(MLN.PKW2C_FLOOR_K * WALK * MLN.PKW2_PHAL_K, 0.45)
check("5a: standing 4 m behind (no reading): the speed probes up (%.2f > %.2f)" % (p5[-1], v_meas),
      p5[-1] > v_meas * 1.1, p5)
_t, _m, q5 = replay([0.45] * 5 + [0.0] * 6, lag=4.0, on=False)
check("5b: switch off: no probe at 4 m (old gate lag < 1 m)", q5[-1] <= 0.46, q5)
check("5c: speed() with an empty PKW2 state (RN1 / formrun callers) gives the db walk",
      abs(MLN.speed(Tac(), {"obs": {}}, {"id": "A1.3", "type": HOP}) - WALK) < 1e-9)


# 6. full Tactician.step: the block (as in test_twai_pkw2) marches 70 m; A1.3 walks 2 s and stands 3 s
def unit(uid, typ, x, z, men=150, width=25.0):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": width, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.4": "line1", "A1.5": "line1"}
BLOCK = ("A1.3", "A1.2", "A1.6")


def full(on, t1=560, stop=lambda k: k % 5 in (2, 3, 4)):
    MLN.PKW2C_ON = on
    units = [unit("A1.1", GEN, 0, -80, 100), unit("A1.4", SWORD, -90, 0), unit("A1.3", PIKE, -27, 0),
             unit("A1.2", PIKE, 0, 0), unit("A1.6", HOP, 27, 0), unit("A1.5", SWORD, 90, 0),
             unit("E1.1", SWORD, -60, 600), unit("E1.2", SWORD, 60, 600)]
    st = {"tick": 500, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = "hold", 0, {"intent": "x", "posture": "defend"}, dict(ROLES)
    t.anchor, t.face, t.front_ref = (0.0, 70.0), (0.0, 370.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, 500
    vmin = None
    for k in range(500, t1 + 1):
        st["tick"] = k
        t.step(st)
        ex = X.Executor()
        ex.set_plan({"intent": "t", "groups": [dict(g) for g in t.last_groups]}, st)
        sl = {}
        for g in ex.groups:
            sl.update(g.get("slots") or {})
        for uid in BLOCK:
            u = st["by_id"][uid]
            if uid not in sl or (uid == "A1.3" and stop(k)):
                continue
            v = float((DB.get(u["type"]) or {}).get("speed_walk") or 1.0)
            dx, dz = sl[uid][0] - u["x"], sl[uid][1] - u["z"]
            d = math.hypot(dx, dz)
            f = min(1.0, v / d) if d > 0 else 0.0
            u["x"] += dx * f
            u["z"] += dz * f
        if k >= 530 and (t.__dict__.get("_pkw2") or {}).get("d") is not None:
            v3 = MLN.speed(t, t._pkw2, st["by_id"]["A1.3"])
            vmin = v3 if vmin is None else min(vmin, v3)
    MLN.PKW2C_ON = True
    return t, st, logs, vmin


STALL = (lambda k: 512 <= k < 540)   # the game case: A1.3 walks, then stands 28 s with its slot ahead, then walks on
t_on, st_on, logs_on, vmin_on = full(True, t1=600, stop=STALL)
t_off, st_off, logs_off, vmin_off = full(False, t1=600, stop=STALL)
check("6a: Tactician.step runs 101 ticks with PKW2c on, no 'PKW2 error'",
      not any("PKW2 error" in l for l in logs_on), [l for l in logs_on if "error" in l][:3])
pw = MLN.walk_speed(t_on, st_on["by_id"]["A1.3"])
check("6b: switch off: the stall locks A1.3's march speed low (min %.2f < 0.5)" % (vmin_off or -1),
      vmin_off is not None and vmin_off < 0.5, vmin_off)
check("6c: on: A1.3's march speed stays at its walk through the stall (min %.2f >= %.2f)" % (vmin_on or -1, 0.8 * pw),
      vmin_on is not None and vmin_on >= 0.8 * pw, vmin_on)
z_on = min(st_on["by_id"][x]["z"] for x in BLOCK)
z_off = min(st_off["by_id"][x]["z"] for x in BLOCK)
check("6d: on: the block marches past 60 m and closes up after the stall (rear %.1f m, off %.1f m)"
      % (z_on, z_off), z_on >= 60.0 and z_on >= z_off - 0.5, (z_on, z_off))
check("6e: the switch constant PKW2C_ON is on by default", MLN.PKW2C_ON is True)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
