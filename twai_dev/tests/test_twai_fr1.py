"""test_twai_fr1.py - FR1: flank and rear attacks on pikes and phalanx units walk round first (twai_flankround.py, hook in
twai_exec.Executor.attack_order). Synthetic states (metres, bearing 0 = facing +z), unit kinds from the real
twai_units.json. Start: python twai_dev/tests/test_twai_fr1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_exec as X
import twai_flankround as FR
import twai_patharound as PA
import twai_tactics as T
__import__("twai_flankrule").FL1_ON = __import__("twai_flankrule").FL1B_ON = False   # FL1 22.11.: old walk-round scenes pinned (R-FL1 in test_twai_fl1a/b)

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
PIKE, PHAL, SPEAR = "Gre_Bronze_Shield_Pike", "inv_roman_Pedites_Extraordinarii_Early_Allied", "Rom_Hastati"
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, kind, x, z, typ=None, width=40.0, bearing=0.0, men=120):
    return {"id": uid, "side": uid[0], "type": typ or "t_" + uid, "kind": kind, "x": float(x), "z": float(z),
            "bearing": bearing, "men": men, "routing": False, "moving": False, "visible": True, "ammo": None,
            "general": False, "width": width, "hidden": False, "under_fire": False, "range": None, "idle": False,
            "ctl": True, "spear": False}


FIELD = {"pa1_field": True, "phase": "battle", "fr1_blocks": {"E1.2": "pike"}}


def scene(tick, us, extra=None):
    st = {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    st.update(FIELD if extra is None else extra)
    return st


def att(uid, tgt, how=None, name=None, **kw):
    g = {"name": name or "D " + uid, "units": [uid], "task": "attack", "target": tgt, "run": True, "cycle": False}
    if how:
        g["attack_from"] = how
    g.update(kw)
    return g


def walk(groups, units, extra=None, ticks=80, speed=5.0, turn=None):
    """Executor loop: each tick a mover goes speed metres toward its move point. Returns per unit the list of
    (tick, order kind, angle off the block's facing, distance to the block)."""
    ex = X.Executor()
    by = {u["id"]: u for u in units}
    ex.set_plan({"intent": "t", "groups": groups}, scene(1, units, extra))
    log = {u: [] for g in groups for u in g["units"]}
    for tick in range(1, ticks + 1):
        if turn:
            turn(tick, by)
        st = scene(tick, units, extra)
        o = ex.step(st)
        for uid in log:
            u, e = by[uid], by[[g for g in groups if uid in g["units"]][0]["target"]]
            od = o.get(uid) or ("none",)
            log[uid].append((tick, od[0], FR.angle(e, u), math.hypot(u["x"] - e["x"], u["z"] - e["z"])))
            if od[0] == "move":
                dx, dz = od[1] - u["x"], od[2] - u["z"]
                n = math.hypot(dx, dz)
                if n > 1e-6:
                    k = min(speed, n) / n
                    u["x"], u["z"] = u["x"] + dx * k, u["z"] + dz * k
    return log, ex


def first_attack(rows):
    return next((r for r in rows if r[1] == "attack"), None)


def front_ok(rows):
    """Never closer to the block while in its 60 deg front sector, and never across its front (sign of the angle)."""
    for a, b in zip(rows, rows[1:]):
        if abs(a[2]) < FR.FR1_FRONT_DEG and b[3] < a[3] - 0.5 and a[1] == "move":
            return False
        if a[1] == "move" and b[1] == "move" and abs(a[2]) < 90 and abs(b[2]) < 90 and a[2] * b[2] < 0:
            return False
    return True


def pike(bearing=0.0):
    return unit("E1.2", "inf", 0, 0, typ=PIKE, width=60.0, bearing=bearing)


# --- A. kinds from the real json, publish
check("kind: Chalkaspides pike, Pedites Extraordinarii phalanx, Hastati none",
      (FR.kind_db(DB, PIKE), FR.kind_db(DB, PHAL), FR.kind_db(DB, SPEAR)) == ("pike", "phalanx", None),
      (FR.kind_db(DB, PIKE), FR.kind_db(DB, PHAL), FR.kind_db(DB, SPEAR)))


class Tac:
    def __init__(self):
        self.db, self.lines = DB, []
        self.log = self.lines.append


tac, st0 = Tac(), {}
FR._LINES[:] = ["FR1: test line"]
FR.publish(tac, st0, [unit("E1.2", "inf", 0, 0, typ=PIKE), unit("E1.3", "inf", 50, 0, typ=PHAL),
                      unit("E1.4", "inf", 90, 0, typ=SPEAR)])
check("publish: st['fr1_blocks'] for the executor, pending lines to tac.log",
      st0.get("fr1_blocks") == {"E1.2": "pike", "E1.3": "phalanx"} and tac.lines == ["FR1: test line"] and not FR._LINES,
      (st0, tac.lines))

# --- B. 21 m in front, directive attack_from flank (battle 2, A1.2)
FR._LINES[:] = []
U = [pike(), unit("A1.2", "inf", 3, 21)]
rows, ex = walk([att("A1.2", "E1.2", "flank")], U)
r = rows["A1.2"]
check("21 m in front, flank: no attack at once, a move outward (status FR1)",
      r[0][1] == "move" and r[1][3] > r[0][3], (r[:3], ex.status.get("A1.2")))
fa = first_attack(r)
check("21 m flank: attacks from its own (right) flank, never at 90 deg or less (D1)",
      fa is not None and fa[2] > 90 and ex.mem["A1.2"]["fr1"]["key"] == "right" and
      all(abs(x[2]) > 90 for x in r if x[1] == "attack"), fa)
check("21 m flank: never closer in the front sector, never across the front", front_ok(r), r[:12])
fwd = [(x[3] * math.cos(math.radians(x[2])), x) for x in r if x[1] == "move" and abs(x[2]) < FR.FR1_FRONT_DEG
       and abs(x[3] * math.sin(math.radians(x[2]))) < 30.0 + 5.0]   # in front of the 60 m wide block
check("21 m flank: in front of the block it leaves outward (forward distance never falls), not along the pike tips",
      all(b[0] >= a[0] - 0.5 for a, b in zip(fwd, fwd[1:])) and len(fwd) >= 2, [(round(a), b[2]) for a, b in fwd])
lines = FR.flush(None)
check("log: one FR1 line per decision (goes round, attacks), not one per tick",
      2 <= len(lines) <= 4 and all(s.startswith("FR1: A1.2") for s in lines) and any("goes round" in s for s in lines)
      and any("attacks the pikes E1.2" in s for s in lines), lines)

# --- C. 35 m in front, directive attack_from rear (battle 2, A1.4)
U = [pike(), unit("A1.4", "inf", -8, 35)]
rows, ex = walk([att("A1.4", "E1.2", "rear")], U, ticks=120)
r = rows["A1.4"]
fa = first_attack(r)
check("35 m in front, rear: a move first, attacks only from the rear (over FR1_REAR_GO_DEG)",
      r[0][1] == "move" and fa is not None and abs(fa[2]) > FR.FR1_REAR_GO_DEG, (r[:2], fa))
check("35 m rear: never closer in the front sector, never across the front", front_ok(r), r[:12])

# --- D. no FLANK_TIMEOUT straight attack: the pike faces the walker all the time (keeps turning)
U = [pike(), unit("A1.2", "inf", 3, 21)]


def face_it(tick, by):
    a, e = by["A1.2"], by["E1.2"]
    e["bearing"] = math.degrees(math.atan2(a["x"] - e["x"], a["z"] - e["z"])) % 360.0


rows, ex = walk([att("A1.2", "E1.2", "flank")], U, ticks=70, turn=face_it)
check("pike always facing the walker, 70 s: never an attack (no 35 m shortcut, no 40 s timeout)",
      first_attack(rows["A1.2"]) is None, rows["A1.2"][-3:])

# --- E. switch off, normal spears, siege and deployment: old behaviour (attack at once at 21 m)


def first_order(groups, units, extra=None):
    rows, ex = walk(groups, units, extra, ticks=1)
    return rows[groups[0]["units"][0]][0][1], ex


FR.FR1_ON = False
o_off, _ = first_order([att("A1.2", "E1.2", "flank")], [pike(), unit("A1.2", "inf", 3, 21)])
FR.FR1_ON = True
check("switch off: 21 m flank attack at once (old FLANK_CONTACT)", o_off == "attack", o_off)
sp = dict(FIELD, fr1_blocks={})
o_sp, _ = first_order([att("A1.2", "E1.2", "flank")], [unit("E1.2", "inf", 0, 0, typ=SPEAR), unit("A1.2", "inf", 3, 21)],
                      sp)
check("normal spear target (Hastati, no phalanx): attack at once as now", o_sp == "attack", o_sp)
o_sg, _ = first_order([att("A1.2", "E1.2", "flank")], [pike(), unit("A1.2", "inf", 3, 21)],
                      {"phase": "battle", "fr1_blocks": {"E1.2": "pike"}})
o_dp, _ = first_order([att("A1.2", "E1.2", "flank")], [pike(), unit("A1.2", "inf", 3, 21)],
                      dict(FIELD, phase="deploy"))
check("siege / street (no field flag) and deployment: unchanged (attack at once)", o_sg == "attack" and o_dp == "attack",
      (o_sg, o_dp))
o_pk, ex = first_order([att("A1.2", "E1.2", "flank")], [pike(), unit("A1.2", "inf", 3, 21)],
                       {"pa1_field": True, "phase": "battle", "pk1_fronts": {"E1.2"}})
check("without fr1_blocks the PK1 pike ids count (st['pk1_fronts'])", o_pk == "move" and
      ex.status["A1.2"].startswith("FR1: goes round the pikes E1.2"), (o_pk, ex.status.get("A1.2")))
o_ph, ex = first_order([att("A1.2", "E1.2", "flank")], [unit("E1.2", "inf", 0, 0, typ=PHAL), unit("A1.2", "inf", 3, 21)],
                       dict(FIELD, fr1_blocks={"E1.2": "phalanx"}))
check("phalanx target walks round too", o_ph == "move" and "the phalanx E1.2" in ex.status["A1.2"], ex.status)
o_gd, _ = first_order([att("A1.2", "E1.2", "flank", name="Guard general A1.1")], [pike(), unit("A1.2", "inf", 3, 21)])
o_no, _ = first_order([att("A1.2", "E1.2")], [pike(), unit("A1.2", "inf", 3, 21)])
check("guard general helpers and attacks without attack_from: unchanged (attack at once)",
      o_gd == "attack" and o_no == "attack", (o_gd, o_no))

# --- F. two own units never on one side
FR._LINES[:] = []
U = [pike(), unit("A1.2", "inf", 30, 40), unit("A1.4", "inf", 40, 30)]
rows, ex = walk([att("A1.2", "E1.2", "flank"), att("A1.4", "E1.2", "flank")], U, ticks=2)
k2, k4 = ex.mem["A1.2"]["fr1"]["key"], ex.mem["A1.4"]["fr1"]["key"]
check("two walkers on one side: the second takes another side (rear)", k2 == "right" and k4 == "rear", (k2, k4))
U = [pike(), unit("A1.3", "inf", -35, -12), unit("A1.2", "inf", -40, 50)]
rows, ex = walk([att("A1.2", "E1.2", "flank")], U, ticks=1)
k = ex.mem["A1.2"]["fr1"]["key"]
check("own unit in melee on the left flank: the walker takes the rear, not that flank", k == "rear", k)
check("pick: rear order prefers the rear, then the near flank; far flank via the own side",
      FR.pick("rear", 30, {})[0] == "rear" and FR.pick("rear", 30, {"rear": "A1.9"})[0] == "right" and
      FR.pick("flank", -30, {"left": "A1.9", "rear": "A1.8"}) == ("right", -1, False),
      (FR.pick("rear", 30, {}), FR.pick("rear", 30, {"rear": "A1.9"})))

# --- G. in melee from the side stays; before contact the attack stops when the block turns to it
U = [pike(), unit("A1.2", "inf", 38, -8)]   # about 102 deg on its right, in contact (half width 30 + 15)


def turn_to(tick, by):
    if tick >= 3:
        by["E1.2"]["bearing"] = 80.0   # faces the attacker


rows, ex = walk([att("A1.2", "E1.2", "flank")], U, ticks=6, turn=turn_to, speed=0.0)
check("in melee from the side: attacks and stays when the block turns to it", all(x[1] == "attack" for x in rows["A1.2"]),
      rows["A1.2"])
U = [pike(), unit("A1.2", "inf", 90, -60)]   # 124 deg, 108 m: not in contact
rows, ex = walk([att("A1.2", "E1.2", "flank")], U, ticks=4, turn=turn_to, speed=0.0)
r = rows["A1.2"]
check("before contact: attack at 124 deg, back to the walk when the block turns (D1: never at 90 deg or less)",
      r[0][1] == "attack" and r[-1][1] == "move" and abs(r[-1][2]) <= 90, r)

# --- H. hold: no way to an angle in FR1_MAX_S, outside the front sector only
U = [pike(), unit("A1.2", "inf", 70, 0)]   # 90 deg on its right


def chase(tick, by):
    if tick >= 2:
        face_it(tick, by)
        by["E1.2"]["bearing"] = (by["E1.2"]["bearing"] + 70.0) % 360.0   # turns along so the walker stays at 70 deg


rows, ex = walk([att("A1.2", "E1.2", "flank")], U, ticks=FR.FR1_MAX_S + 5, turn=chase, speed=0.0)
check("no angle after FR1_MAX_S: holds outside the front (halt, status FR1 holds), never attacks",
      rows["A1.2"][-1][1] == "halt" and ex.status["A1.2"].startswith("FR1: holds") and first_attack(rows["A1.2"]) is None,
      (rows["A1.2"][-2:], ex.status.get("A1.2")))

# --- H2. another enemy block beside the near side (orchestrator 19.11., E1.3 in the gap): the other way round or hold
U = [pike(), unit("E1.3", "inf", -44, 8, width=40.0), unit("A1.5", "cav", -30, 80)]
rows, ex = walk([att("A1.5", "E1.2", "rear")], U, ticks=90, speed=8.0)
r = rows["A1.5"]
fr = ex.mem["A1.5"]["fr1"]
check("near side blocked by E1.3: takes the rear the other way round (wide), attacks from the rear only",
      fr["dir"] == 1 and first_attack(r) is not None and abs(first_attack(r)[2]) > FR.FR1_REAR_GO_DEG, (fr, first_attack(r)))
U = [pike(), unit("E1.3", "inf", -44, 8, width=40.0), unit("E1.4", "inf", 44, 8, width=40.0), unit("A1.5", "cav", -30, 80)]
rows, ex = walk([att("A1.5", "E1.2", "rear")], U, ticks=3, speed=8.0)
check("both ways blocked (E1.3 and E1.4 beside the pikes): holds, never a frontal attack",
      all(x[1] == "halt" for x in rows["A1.5"]) and ex.status["A1.5"].startswith("FR1: holds, both ways"),
      (rows["A1.5"], ex.status.get("A1.5")))

# --- I. missile cavalry in fire mode: untouched
U = [pike(), unit("A1.5", "cav", 3, 21)]
o_mc, _ = first_order([att("A1.5", "E1.2", "flank", keep_range_m=120)], U)
check("missile cavalry with keep_range (fire mode): not FR1", FR.order(X.Executor(), U[1], {"group": att(
    "A1.5", "E1.2", "flank", keep_range_m=120)}, U[0], [U[0]], scene(1, U), "run") is None, o_mc)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
