"""cs1sim.py - a small rider fight simulation for the CS1 pack and pair tests (full Tactician.step every tick).

How simple it is (read a picture of it with that in mind):
- movement: a unit moves in a straight line at its json speed_run (speed_charge within CHARGE_M of its attack target); no
  acceleration, no turning time, no collision, no terrain; the facing is the direction of its last move;
- own riders follow the final group of the tick (attack: ride at the target and stop in contact; move: ride to the point);
- his riders follow ONE rule in every run, whatever the switches: ride at HIS_SPEED straight at the nearest own rider that is
  alive and stop in contact (no break off, no regroup, no reaction to the pack);
- melee: every pair within CONTACT_M loses LOSS men a tick per opponent in contact (no charge bonus, no flank bonus, no morale,
  no routing); a unit with no men left vanishes.
"""
import math
import os

import twai_tactics as T

CONTACT_M = 25.0
CHARGE_M = 60.0
LOSS = 1.5
HIS_SPEED = 7.0
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
EQ, GEN, FOOT = ("Rom_Equites", "cav"), ("Rom_General", "cav"), ("Rom_Principes_Early_Allied", "inf")


class H1:
    def __init__(self):
        self.sc = {}

    def score(self, uid):
        return self.sc.get(uid)

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


def tactician(logs, own_ids, face=(-300.0, 0.0), general="A1.1"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), face
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {general: "general", "A1.2": "line1", "A1.3": "line1"}
    t.roles.update({k: "hammer_left" for k in own_ids})
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def unit(uid, x, z, typ, kind, men, bearing, moving=False, general=False):
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": bearing,
            "men": int(round(men)), "routing": False, "moving": moving, "visible": True, "ammo": None, "general": general,
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def speed(typ, key="speed_run"):
    return float((DB.get(typ) or {}).get(key) or 7.0)


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


class Scene:
    """own / his: {uid: (x, z)}; general: the own general id (type Rom_General) or None; foot: {uid: (x, z)} own foot (stands)."""

    def __init__(self, own, his, general=None, foot=None, own_men=100, his_men=100, face=(-300.0, 0.0), roles_extra=None):
        self.logs = []
        self.general = general
        self.own = {k: [float(v[0]), float(v[1])] for k, v in own.items()}
        self.his = {k: [float(v[0]), float(v[1])] for k, v in his.items()}
        self.foot = {k: [float(v[0]), float(v[1])] for k, v in (foot or {}).items()}
        self.men = {k: own_men for k in self.own}
        self.men.update({k: his_men for k in self.his})
        self.men.update({k: 150 for k in self.foot})
        self.bear = {k: (270.0 if k[0] == "A" else 90.0) for k in list(self.own) + list(self.his) + list(self.foot)}
        self.moving = {}
        self.t = tactician(self.logs, list(self.own), face, general or "A1.1")
        if roles_extra:
            self.t.roles.update(roles_extra)
        self.tick = 300
        self.rows, self.hist = [], []

    def types(self, uid):
        if uid in self.foot:
            return FOOT
        if uid == self.general:
            return GEN
        return EQ

    def units(self):
        us = []
        for k, p in list(self.foot.items()) + list(self.own.items()) + list(self.his.items()):
            ty, kd = self.types(k)
            us.append(unit(k, p[0], p[1], ty, kd, self.men[k], self.bear[k], self.moving.get(k, False), k == self.general))
        return us

    def step(self):
        us = self.units()
        st = {"tick": self.tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
        t = self.t
        t.tick, t.notes = self.tick, {}
        t.observe(st)
        t.step(st)
        gs = t.last_groups
        pk = (t.__dict__.get("_cs1") or {}).get("pk")
        dec = pk["dec"] if pk and 0 <= self.tick - pk.get("t", -99) <= 1 else ""
        rec = {}
        for u in us:
            g = holder(gs, u["id"]) if u["side"] == "A" else {}
            rec[u["id"]] = g
            self.rows.append((self.tick, u["id"], u["side"], round(u["x"], 1), round(u["z"], 1), round(u["bearing"], 0),
                              u["men"], str(g.get("name") or ""), str(g.get("target") or "") if g.get("task") == "attack" else "",
                              dec if u["side"] == "A" else ""))
        self.hist.append((self.tick, {k: tuple(v) for k, v in self.own.items()}, {k: tuple(v) for k, v in self.his.items()},
                          rec, dec))
        self._move(rec)
        self._melee()
        self.tick += 1
        return rec

    def _go(self, k, p, tgt, sp):
        dx, dz = tgt[0] - p[0], tgt[1] - p[1]
        d = math.hypot(dx, dz)
        self.moving[k] = False
        if d <= 1e-6:
            return
        self.bear[k] = math.degrees(math.atan2(dx, dz)) % 360.0
        s = min(sp, d)
        p[0] += dx / d * s
        p[1] += dz / d * s
        self.moving[k] = s > 0.5

    def _in_contact(self, k):
        p = self.own.get(k) or self.his.get(k)
        others = self.his if k in self.own else self.own
        return any(math.hypot(p[0] - q[0], p[1] - q[1]) <= CONTACT_M for q in others.values())

    def _move(self, rec):
        for k, p in self.own.items():
            g = rec.get(k) or {}
            ty = self.types(k)[0]
            run, chg = speed(ty), speed(ty, "speed_charge")
            tgt, sp = None, run
            if g.get("task") == "attack" and g.get("target") in self.his:
                q = self.his[g["target"]]
                tgt = tuple(q)
                d = math.hypot(q[0] - p[0], q[1] - p[1])
                sp = chg if d <= CHARGE_M + CONTACT_M + 20.0 else run
                if d <= CONTACT_M:
                    tgt = None
            elif g.get("task") == "move":
                for pos in g.get("positions") or []:
                    if pos.get("unit") == k:
                        tgt = (pos["x"], pos["z"])
                if tgt is None and g.get("to"):
                    tgt = tuple(g["to"])
                if tgt is not None and math.hypot(tgt[0] - p[0], tgt[1] - p[1]) <= 3.0:
                    tgt = None
            if tgt is None or self._in_contact(k):
                self.moving[k] = False
                continue
            self._go(k, p, tgt, sp)
        for k, p in self.his.items():
            if not self.own or self._in_contact(k):
                self.moving[k] = False
                continue
            q = min(self.own.values(), key=lambda o: math.hypot(o[0] - p[0], o[1] - p[1]))
            d = math.hypot(q[0] - p[0], q[1] - p[1])
            self._go(k, p, tuple(q), speed(EQ[0], "speed_charge") if d <= CHARGE_M + CONTACT_M + 20.0 else HIS_SPEED)

    def _melee(self):
        dmg = {}
        for a, p in self.own.items():
            for b, q in self.his.items():
                if math.hypot(p[0] - q[0], p[1] - q[1]) <= CONTACT_M:
                    dmg[a] = dmg.get(a, 0.0) + LOSS
                    dmg[b] = dmg.get(b, 0.0) + LOSS
        for k, d in dmg.items():
            self.men[k] -= d
            if self.men[k] < 1.0:   # round(men) would be 0: gone
                (self.own if k in self.own else self.his).pop(k, None)

    def run(self, ticks):
        for _ in range(ticks):
            self.step()
            if not self.his or not any(k != self.general for k in self.own):
                break
        return self

    def csv(self, path):
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write("t,uid,side,x,z,facing,men,task,target,decision\n")
            for r in self.rows:
                f.write(",".join(str(x).replace(",", ";") for x in r) + "\n")
