"""twai_sim.py - rough battle simulator for testing without the game.

Writes states exactly in the format of twai_battle4.lua and executes order lines the way the bridge does
(move, attack, halt, release). Movement, combat and visibility are heavily simplified. It only checks
that the executor, the situation report and replanning work correctly from a technical point of view,
not whether the tactics are any good in the game.
"""

import math
import re

SPEED = {"inf": (2.2, 4.5), "ranged": (2.3, 4.5), "cav": (4.0, 9.0), "other": (2.0, 4.0)}
# 2026-11-04 night: move with 6th field angle (degrees), attack with 4th field melee|fire (bridge 4b)
ORDER_RE = re.compile(r"^o=A\d+\.\d+,(move,-?\d+(\.\d+)?,-?\d+(\.\d+)?,(run|walk)(,-?\d+(\.\d+)?)?"
                      r"|attack,E\d+\.\d+(,(melee|fire))?|halt(,-?\d+(\.\d+)?)?|release)$")
SPOT_M = 150.0


class SimUnit:
    def __init__(self, uid, kind, typ, x, z, men, rng=0, ammo=0, width=40, hidden=False):
        self.id, self.kind, self.type = uid, kind, typ
        self.x, self.z, self.men, self.start = float(x), float(z), men, men
        self.rng, self.ammo, self.width, self.hidden = rng, ammo, width, hidden
        self.order = None     # ('move', x, z, run) / ('attack', id) / ('halt',)
        self.ctl = False
        self.moving = False
        self.under_fire = False
        self.routing = False
        self.bearing = 0.0

    @property
    def side(self):
        return self.id[0]

    def pos(self):
        return (self.x, self.z)


class Sim:
    def __init__(self, units, enemy_ai=True):
        self.units = {u.id: u for u in units}
        self.tick = 0
        self.last_seq = ""
        self.enemy_ai = enemy_ai
        self.bad_lines = []
        self.log = []

    # --- orders as the bridge executes them
    def apply(self, txt):
        seq = re.search(r"seq=(\d+)", txt)
        if not seq or "\nend" not in txt or seq.group(1) == self.last_seq:
            return 0
        self.last_seq = seq.group(1)
        n = 0
        for line in txt.splitlines():
            if not line.startswith("o="):
                continue
            if not ORDER_RE.match(line):
                self.bad_lines.append(line)
                continue
            f = line[2:].split(",")
            u = self.units.get(f[0])
            if u is None:
                self.bad_lines.append(line)
                continue
            n += 1
            if f[1] == "release":
                u.ctl, u.order = False, None
            elif f[1] == "move":
                u.ctl, u.order = True, ("move", float(f[2]), float(f[3]), f[4] == "run")
            elif f[1] == "attack":
                if f[2] not in self.units:
                    self.bad_lines.append(line)
                u.ctl, u.order = True, ("attack", f[2])
            elif f[1] == "halt":
                u.ctl, u.order = True, ("halt",)
            self.log.append((self.tick, line))
        return n

    # --- one one-second tick
    def visible_to(self, u, side):
        if not u.hidden or u.men <= 0:
            return True
        return any(o.side == side and o.men > 0 and math.dist(o.pos(), u.pos()) < SPOT_M for o in self.units.values())

    def step(self):
        self.tick += 1
        for u in self.units.values():
            u.under_fire = False
        if self.enemy_ai:
            self.enemy_orders()
        for u in self.units.values():
            if u.men <= 0 or u.routing:
                u.moving = False
                if u.routing and u.men > 0:
                    self.go(u, (u.x, u.z + (300 if u.side == "A" else -300) * 0.01), True)
                continue
            if u.side == "A" and not u.ctl:
                u.moving = False  # game AI in the simulator: stands still
                continue
            o = u.order
            u.moving = False
            if o is None or o[0] == "halt":
                continue
            if o[0] == "move":
                self.go(u, (o[1], o[2]), o[3])
            elif o[0] == "attack":
                t = self.units.get(o[1])
                if t is None or t.men <= 0 or t.routing:
                    continue
                d = math.dist(u.pos(), t.pos())
                if u.kind == "ranged" and u.ammo > 0 and d <= u.rng:
                    if self.tick % 2 == 0:
                        t.men -= 1
                        u.ammo -= 1
                    t.under_fire = True
                elif d > 10:
                    self.go(u, t.pos(), True)
                else:
                    t.men -= max(1, u.men // 40)
                    u.men -= max(1, t.men // 50)
            if u.moving and u.hidden:
                u.hidden = False  # a unit that moves gives itself away
        for u in self.units.values():
            if u.men > 0 and u.men < 0.35 * u.start:
                u.routing = True
            u.men = max(0, u.men)

    def go(self, u, p, run):
        d = math.dist(u.pos(), p)
        if d < 1:
            return
        s = SPEED.get(u.kind, SPEED["other"])[1 if run else 0]
        k = min(1.0, s / d)
        u.x += (p[0] - u.x) * k
        u.z += (p[1] - u.z) * k
        u.moving = True
        u.bearing = math.degrees(math.atan2(p[0] - u.x, p[1] - u.z)) % 360

    def enemy_orders(self):
        mine = [u for u in self.units.values() if u.side == "A" and u.men > 0 and not u.routing]
        if not mine:
            return
        for e in self.units.values():
            if e.side != "E" or e.men <= 0 or e.routing or e.hidden:
                continue
            near = min(mine, key=lambda a: math.dist(a.pos(), e.pos()))
            if math.dist(near.pos(), e.pos()) < 150:
                e.order = ("attack", near.id)
            else:
                e.order = ("move", near.x, near.z, False)
            e.ctl = True

    # --- state as written by twai_battle4.lua
    def state_text(self):
        out = ["tick=%d" % self.tick, "last_seq=%s" % self.last_seq, "ai=1"]
        b = lambda v: "true" if v else "false"
        for u in self.units.values():
            vis = self.visible_to(u, "E" if u.side == "A" else "A")
            out.append("u=%s,%s,%s,%.1f,%.1f,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s" % (
                u.id, "inf" if u.kind == "ranged" else u.kind, u.type, u.x, u.z, "%.1f" % u.bearing, u.men,
                b(u.routing), b(u.moving), "1" if (u.ctl and u.side == "A") else "0", b(u.hidden), b(vis),
                b(u.under_fire), "%.0f" % u.ammo, "%.0f" % u.rng, "%.0f" % u.width, b(not u.moving)))
        out.append("end")
        return "\n".join(out) + "\n"


def standard_battle(hidden_enemy=True):
    """AI (A) in the south at z=-300, player (E) in the north at z=+300."""
    A = [SimUnit("A1.1", "inf", "Gre_Hoplites", -120, -300, 160, 0, 0, 44),
         SimUnit("A1.2", "inf", "Gre_Hoplites", -60, -300, 160, 0, 0, 44),
         SimUnit("A1.3", "inf", "Gre_Thureophoroi", 0, -300, 160, 85, 2, 40),
         SimUnit("A1.4", "inf", "Gre_Thureophoroi", 60, -300, 160, 85, 2, 40),
         SimUnit("A1.5", "ranged", "Gre_Cretan_Archers", -40, -340, 120, 160, 30, 50),
         SimUnit("A1.6", "ranged", "Gre_Slingers", 40, -340, 120, 130, 40, 50),
         SimUnit("A1.7", "cav", "Gre_Xystophoroi", -250, -310, 80, 0, 0, 30),
         SimUnit("A1.8", "cav", "Gre_General_Cav", 250, -310, 60, 0, 0, 25)]
    E = [SimUnit("E1.1", "inf", "Rom_Hastati", -80, 300, 160, 85, 2, 40),
         SimUnit("E1.2", "inf", "Rom_Principes", 0, 300, 160, 85, 2, 40),
         SimUnit("E1.3", "inf", "Rom_Hastati", 80, 300, 160, 85, 2, 40),
         SimUnit("E1.4", "ranged", "Rom_Velites", 0, 260, 120, 85, 6, 50),
         SimUnit("E1.5", "cav", "Rom_Equites", 220, 300, 80, 0, 0, 30),
         SimUnit("E1.6", "ranged", "Rom_Leves_Sling", -300, 0, 120, 120, 30, 50, hidden=hidden_enemy)]
    return Sim(A + E)
