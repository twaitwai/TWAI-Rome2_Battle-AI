"""test_twai_sts1.py - STS1 (owner siege test 21.12. 07:06): waiting places of the siege attack, side by side and out of
reach (twai_stageslot.py; hooks in twai_siege, twai_siegemiss, twai_siegecav). The battle: eastern_port_b, nine riders on
two points, archers 209 m from a stone tower of 220 m range. Synthetic city with the real tower points, no map data.
Start: python twai_dev\\tests\\test_twai_sts1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math

import twai_siege as SG
import twai_siegecav as SCV
import twai_siegemiss as SGM
import twai_stageslot as STS

fails, count = [], [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:600]))
    if not ok:
        fails.append(name)


TOWERS = [(537, -453), (577, -453), (557, -14), (597, -14), (357, -54), (397, -54), (172, -408), (362, -413), (668, -26)]
GATE = {"name": "Northeast gate", "pos": (577.0, -4.0), "outside": (577.0, 20.0), "k": 10}
MK = {"att_arrow_tower_stone_normal": [220, 0, 30, 5, 0, 0], "att_arrow_tower_wooden_normal": [200, 0, 30, 5, 0, 0],
      "arrow_tower_upgraded": [190, 0, 1, 1, 0, 0], "att_arrow_fighting_tower_heavy": [350, 0, 1, 1, 0, 0],
      "att_rock_normal_bastion": [350, 0, 1, 1, 0, 0], "mk_tower_arrow_nav": [400, 0, 1, 1, 0, 0]}
PROJ = {"proj": MK}
SG.ammo_json = lambda: PROJ


class City:
    def __init__(self):
        self.tower_pts = [tuple(map(float, t)) for t in TOWERS]
        self.pieces = [{"k": i + 1, "cat": "fort_tower", "pos": t} for i, t in enumerate(self.tower_pts)]
        self.gates, self.plaza, self.water = [GATE], (483.0, -228.0), None
        self.wall_segs = [((157.0, -44.0), (697.0, -4.0))]

    def is_inside(self, x, z):
        return 157 < x < 697 and -463 < z < -4

    def _cell(self, mx, my):
        x, z = 2 * mx - 1024.0, 1024.0 - 2 * my
        return (x, z), 0

    @property
    def free(self):
        c = self

        class F:
            def __getitem__(self, k):
                x, z = k[1]
                w = c.water
                return not (w and w[0] < x < w[1] and w[2] < z < w[3])
        return F()


class DB:
    def get(self, typ):
        return {"missile": {"range": {"archer": 140, "xbow": 185, "onager": 400}.get(typ)}}

    def role_of(self, u):
        return {"onager": "artillery"}.get(u["type"], "missile_inf")


class Tac:
    def __init__(self):
        self.city, self.db, self.logs = City(), DB(), []

    def log(self, s):
        self.logs.append(s)

    def own(self, st):
        return st["own"]

    def elevated(self, e):
        return bool(e.get("up"))

    def foe_role(self, e):
        return self.db.role_of(e)

    def is_general(self, u):
        return u["id"] == "A1.1"


def U(uid, x, z, w, kind="cav", typ="horse", **k):
    return dict({"id": uid, "type": typ, "kind": kind, "x": float(x), "z": float(z), "width": w, "men": 80}, **k)


ARMY = [("A1.1", 661, 277, 48, "cav", "horse"), ("A1.2", 650, 278, 9, "inf", "spear"), ("A1.3", 620, 295, 9, "inf", "spear"),
        ("A1.4", 690, 300, 32, "inf", "spear"), ("A1.5", 660, 300, 32, "inf", "spear"),
        ("A1.6", 715, 284, 78, "inf", "archer"), ("A1.7", 680, 290, 78, "inf", "archer"), ("A1.8", 640, 300, 78, "inf", "archer")]
WIDTH = {9: 32, 10: 30, 11: 58, 12: 56, 13: 66, 14: 66, 15: 58, 16: 58, 17: 42}      # the trace widths
START = {9: 520, 10: 600, 11: 560, 12: 664, 13: 700, 14: 760, 15: 640, 16: 729, 17: 986}


class Battle:
    def __init__(self, phase="approach", n=9):
        self.tac = Tac()
        self.sa = SG.SiegeAttack(self.tac)
        self.sa.phase = phase
        self.sa.on_wall = lambda st: []
        self.own = [U(*a[:4], kind=a[4], typ=a[5]) for a in ARMY]
        self.own += [U("A1.%d" % i, START[i], 330, WIDTH[i]) for i in list(range(9, 18))[:n]]
        self.tick, self.stage = 100, self.sa.stage_point(GATE, (665.0, 269.0))
        self.blds = {}

    def step(self, foes=(), dt=1, move=False):
        self.tick += dt
        st = {"tick": self.tick, "own": self.own, "vehicles": {}, "buildings": self.blds}
        by = {u["id"]: u for u in self.own}
        s = self.stage
        n = math.dist(s, GATE["pos"])
        fwd = ((GATE["pos"][0] - s[0]) / n, (GATE["pos"][1] - s[1]) / n)
        lat = (-fwd[1], fwd[0])
        groups, used = [], set()

        def add(g, why):
            g["why"] = why
            groups.append(g)
            used.update(g["units"])
        for i in ("A1.2", "A1.3"):
            add({"name": "Ram " + i, "units": [i], "task": "halt"}, "ram")
        foot = [by[i] for i in ("A1.4", "A1.5") if i in by]
        self.sa._foot_groups(None, foot, add, used, s, fwd, GATE, [], self.tac, None, st, list(foes), self.tac.city)
        self.sa._other_groups({"docks": [], "gate": GATE, "stage": s}, list(foes), self.tac,
                              [u for u in self.own if u["type"] == "archer"], used, s, fwd, lat, add, GATE, self.tac.city, [],
                              st, [], None, [u for u in self.own if u["kind"] == "cav" and u["id"] != "A1.1"], [by["A1.1"]], groups)
        import twai_exec as EX
        out = {}
        for g in groups:
            if g["task"] == "move":
                for i, p in EX.compute_slots(dict(g, gap=6.0), {"by_id": by}).items():
                    out[i] = (tuple(p), by[i])
        if move:
            for i, (p, u) in out.items():
                u["x"], u["z"] = p
        self.fwd, self.lat, self.groups = fwd, lat, groups
        return out


def touching(b, o):
    """Pairs whose fronts overlap sideways and stand less than 13 m apart in depth."""
    bad, ids = [], sorted(o)
    for i, a in enumerate(ids):
        for c in ids[i + 1:]:
            (p, u), (q, v) = o[a], o[c]
            dx, dz = p[0] - q[0], p[1] - q[1]
            if (abs(dx * b.lat[0] + dz * b.lat[1]) < (u["width"] + v["width"]) / 2.0
                    and abs(dx * b.fwd[0] + dz * b.fwd[1]) < 13.0):
                bad.append((a, c))
    return bad


def reach(o, pts, R):
    """Units with any part of the front nearer than R to one of pts."""
    bad = []
    for i, (p, u) in o.items():
        n = math.dist(p, GATE["pos"])
        l = (-(GATE["pos"][1] - p[1]) / n, (GATE["pos"][0] - p[0]) / n)
        for k in range(-5, 6):
            q = (p[0] + l[0] * u["width"] * k / 10.0, p[1] + l[1] * u["width"] * k / 10.0)
            if any(math.dist(q, t) < R for t in pts):
                bad.append((i, round(p[0]), round(p[1])))
                break
    return bad


RID = ["A1.%d" % i for i in range(9, 18)]
print("--- 1. the reach of the towers")
b = Battle()
check("the tower range comes from the loaded data (220 m), not from the Rome II constant; siege towers, ships and bastions "
      "do not count", STS.tower_range(b.sa) == (220.0, "unit data"), STS.tower_range(b.sa))
PROJ.clear()
check("no data: a safe guessed value", STS.tower_range(b.sa) == (STS.STS1_TOWER_M, "guessed"), STS.tower_range(b.sa))
PROJ["proj"] = {"arrow_tower": [155], "arrow_tower_upgraded": [190]}
check("Rome II data: 190 m as the owner said", STS.tower_range(b.sa)[0] == 190.0, STS.tower_range(b.sa))
PROJ["proj"] = MK
check("the place of A1.6 in the battle, (686,182), is in reach now; the old rule called it safe",
      not STS.clear(b.sa, (686.0, 182.0), 39.0, GATE["pos"]) and min(math.dist((686, 182), t) for t in TOWERS) > 205)

print("--- 2. the owner bugs: the whole army at the staging line, approach and assault phase")
for ph in ("approach", "assault"):
    b = Battle(ph)
    o = b.step()
    check("%s: every foot, missile, rider unit and the general has a place" % ph, len(o) == 15, sorted(o))
    check("%s: the nine riders have nine places, no unit stands on another one" % ph,
          len({o[i][0] for i in RID}) == 9 and not touching(b, o), touching(b, o))
    check("%s: no part of any unit is in reach of a tower (220 m)" % ph, not reach(o, TOWERS, 220.0), reach(o, TOWERS, 220.0))
la = {i: (o[i][0][0] - b.stage[0]) * b.lat[0] + (o[i][0][1] - b.stage[1]) * b.lat[1] for i in o}
check("riders stand on both flanks beside the foot line, 4 and 5", sorted([sum(la[i] > 60 for i in RID), sum(la[i] < -60 for i in RID)]) == [4, 5], la)
de = {i: (b.stage[0] - o[i][0][0]) * b.fwd[0] + (b.stage[1] - o[i][0][1]) * b.fwd[1] for i in o}
check("riders stand next to each other: at least two in a row on each side, never in front of the staging line",
      min(de[i] for i in RID) > 0 and all(max(sum(abs(de[i] - de[j]) < 20 for j in RID if la[i] * la[j] > 0) for i in RID
                                              if la[i] * s > 0) >= 2 for s in (1, -1)), de)

print("--- 3. the places stay")
p0 = {i: v[0] for i, v in o.items()}
moved = []
for k in range(30):
    o = b.step(move=True)
    moved += [i for i in o if math.dist(o[i][0], p0[i]) > 1.0]
check("30 ticks, the units march and arrive: no place changes", not moved, moved[:6])
b.own = [u for u in b.own if u["id"] not in ("A1.11", "A1.4")]
o = b.step()
check("two units die: the other riders keep their places", all(math.dist(o[i][0], p0[i]) < 1.0 for i in RID if i in o), None)

print("--- 4. enemy missile units, ground, destroyed towers")
foe = U("E1.14", 640, 150, 30, kind="inf", typ="xbow")
b = Battle("assault")
o = b.step([foe])
check("an enemy crossbow unit outside (185 m): the whole army waits out of its reach and out of the towers' reach",
      not reach(o, [(640, 150)], 185.0) and not reach(o, TOWERS, 220.0) and not touching(b, o),
      (reach(o, [(640, 150)], 185.0), reach(o, TOWERS, 220.0), touching(b, o)))
b2 = Battle("assault")
a, c = b2.step(), b2.step([dict(foe, type="onager"), dict(foe, id="E1.2", routing=True), dict(foe, id="E1.3", visible=False)])
check("artillery, routing and unseen enemy units do not move the army", all(a[i][0] == c[i][0] for i in a))
b = Battle("assault")
s = b.stage
b.tac.city.water = (s[0] + 90, s[0] + 230, s[1] - 60, s[1] + 90)
o = b.step()
wet = [i for i in RID + ["A1.6", "A1.7", "A1.8", "A1.1"] if not SG.walkable(b.tac.city, o[i][0])]
check("water or houses beside the line: nobody is sent there, still nobody on another one", not wet and not touching(b, o), (wet, touching(b, o)))
b = Battle("assault")
b.step()
b.blds = {i: {"health": 0.0} for i in range(1, 10)}
b.step()
check("destroyed towers reach nothing", STS.towers(b.sa) == [] and SGM.tower_ok(b.sa, (577.0, 60.0)))

print("--- 5. the riders' spots outside an open gate (SCV1)")
b = Battle("city")
sp = [SCV.spot(b.sa, GATE, u["id"], u) for u in b.own if u["id"] in RID]
SCV.STS.gate_step(b.sa, b.own, SCV.SCV1_SPOT_SIDE_M)
sp = [SCV.spot(b.sa, GATE, i) for i in RID]
near = [(i, j) for i in range(9) for j in range(i) if math.dist(sp[i], sp[j]) < 40.0]
check("nine spots, none nearer than 40 m to another, all outside", not near and not any(b.tac.city.is_inside(*p) for p in sp), (near, sp))
print("--- 6. missiles that cover an assault")
b = Battle("assault")
pl = []
for i in range(3):
    pl.append(SGM.spot_for(b.sa, (577.0, -4.0), 140, (640.0 + 30 * i, 250.0), b.stage, pl[:], 86.0)[0])
check("three 78 m wide units get three covering spots 60 m or more apart", min(math.dist(pl[i], pl[j]) for i in range(3) for j in range(i)) >= 60.0, pl)

print("--- 7. guard: with the switch off both owner bugs come back; errors never stop the orders")
STS.STS1_ON = False
b = Battle("assault")
o = b.step()
check("off: the riders stand on two points and a unit is in reach of a tower", len({o[i][0] for i in RID}) == 2
      and reach(o, TOWERS, 220.0), (len({o[i][0] for i in RID}), reach(o, TOWERS, 220.0)))
STS.STS1_ON = True
b = Battle("assault")
keep, STS.place = STS.place, None
try:
    o = b.step()
finally:
    STS.place = keep
check("an error in the search: the old points and a log line", len(o) == 15 and any("STS1: error" in s for s in b.tac.logs), b.tac.logs[-3:])
print("RESULT sts1: %s (%d checks, %d failures)" % ("OK" if not fails else "FAILED", count[0], len(fails)))
raise SystemExit(len(fails))
