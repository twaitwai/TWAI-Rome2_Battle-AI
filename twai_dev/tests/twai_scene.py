"""twai_scene.py - IV3 (Plan_IV.md section 2.2): scene runner on the simulator, a test tool (no runtime change).

Runs the real Commander (twai_general2: Tactician, Executor, NR1 gate, TP1, RP1) at level easy without Claude and
without the game through five field scenes. A Sim subclass (SceneSim) moves the units each tick and executes the order
lines like the bridge. Every tick feeds the IV1 checker (twai_dev/tools/twai_invcheck.py) and some scene measures:
line depth and gaps before contact, sideways walks of line 1 units before contact (LH1), units idle more than 15 s,
order flips per unit, losses, and scene 2's bait pike.

Start (from the TWAI_Rome2 folder):
  python twai_dev/tests/twai_scene.py                        all scenes, repo switch defaults
  python twai_dev/tests/twai_scene.py --off LH1_ON,RP1_ON    these switches False
  python twai_dev/tests/twai_scene.py --off ALL2311          every 23.11. switch False (SWITCHES_2311)
  python twai_dev/tests/twai_scene.py --compare              defaults and ALL2311 off, one table side by side
  options: --scene 1,2  --ticks 300  --out <file.json>
The sim is rough (Plan_IV section 7): it proves rules, not that the tactics win. Runs are deterministic: main re-runs
itself with PYTHONHASHSEED=0, the game folder is a fresh temp folder (TWAI_GAME), no wall clock decides anything.

SceneSim versus twai_sim.Sim: routing units run to their own edge (Sim sends them to the enemy edge), move lines with
angle and width, withdraw/rout/defend/ability lines are executed or recorded (Sim rejects them), every unit with range
and ammunition shoots (missile cavalry too), speeds come from the unit data, facing is set before a move (Sim sets it
after, 0 deg on arrival), states have 20 fields (general flag, height 0, no special ability), scripted enemy units.
"""
import atexit
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import _twaipath  # noqa: E402,F401  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)

GAME_DIR = tempfile.mkdtemp(prefix="twai_scene_")
os.environ["TWAI_GAME"] = GAME_DIR   # before any runtime import: nothing reads or writes the real game folder
open(os.path.join(GAME_DIR, "twai_trace_off.txt"), "w").close()
atexit.register(shutil.rmtree, GAME_DIR, True)

import importlib  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_arbiter as ARB  # noqa: E402
import twai_pairfront as PRF  # noqa: E402
import twai_invcheck as IV  # noqa: E402
from twai_sim import Sim, SimUnit, SPEED, SPOT_M  # noqa: E402

DB = T.UnitDB(os.path.join(_twaipath.MOD_CODE, "twai_units.json"))

# the 23.11. switches (module, name); missing ones are skipped
SWITCHES_2311 = [("twai_elchain", "EL4_ON"), ("twai_meleerepeat", "RP1_ON"), ("twai_turnchaser", "TP1_ON"),
                 ("twai_turnchaser", "TP1B_ON"), ("twai_lineintact", "LH1_ON"), ("twai_cavbreak", "BK1_ON"),
                 ("twai_cavsweep", "CS1C_ON"), ("twai_linefront", "LF1B_ON"), ("twai_escortleash", "ML1B_ON"),
                 ("twai_wingguard", "SP3C_ON"), ("twai_faceline", "FA2_ON"), ("twai_disengage2", "DG1B_ON"),
                 ("twai_encircle", "RL2_ON"), ("twai_spearwait", "SW1B_ON"), ("twai_flankfall", "FR2_ON"),
                 ("twai_idlerider", "IR1_ON"), ("twai_missilestick", "MS3_ON"), ("twai_lineintact", "LH1D_ON")]

EDGE_Z = 650.0        # a withdrawn or routing unit beyond this |z| has left the field
IDLE_S = 15           # idle measure: standing longer than this
SIDE_M = 15.0         # LH1 measure: sideways walk before contact
FLIP_WIN_S, FLIP_STORM_N = 20, 6
MELEE_M = 12.0        # in melee for the checker: an enemy this close (NR1 NR_CLOSE_M 8 m plus the sim's 10 m reach)
FIRE_MIN_M = 15.0     # a shooter this close fights in melee instead
APPROACH_M = 150.0    # line measures run from the first enemy within this of line 1 until the line's first contact
                      # (an enemy other than the scene 2 bait within T.CONTACT of a line 1 unit)


# ---------------------------------------------------------------- simulator

def _db(typ):
    return DB.get(typ)


def role_of(typ, kind):
    return DB.role_of({"type": typ, "kind": kind})


class SceneSim(Sim):
    def __init__(self, units, scripts=None):
        Sim.__init__(self, units, enemy_ai=True)
        self.scripts = scripts or {}           # eid -> script(sim, e) -> True when it set the order
        self.unknown, self.abilities, self.applied = [], [], []   # applied: (tick, uid, sig, line)
        self.events = {}                       # scene facts (bait times ...)
        for u in units:
            u.gone, u.fired, u.general = False, False, False
            u.withdrawn, u.angle = None, None
            u.general = role_of(u.type, u.kind) == "general"
            u.lost_at = []                     # ticks with own losses
            if u.side == "E" and u.bearing == 0.0:
                u.bearing = 180.0              # the enemy faces south (the own army)

    def speed(self, u, run):
        d = _db(u.type)
        v = d.get("speed_run" if run else "speed_walk")
        return float(v) if v else SPEED.get(u.kind, SPEED["other"])[1 if run else 0]

    def go(self, u, p, run):
        d = math.dist(u.pos(), p)
        if d < 1:
            return
        u.bearing = math.degrees(math.atan2(p[0] - u.x, p[1] - u.z)) % 360   # facing before the step (Sim: after)
        k = min(1.0, self.speed(u, run) / d)
        u.x += (p[0] - u.x) * k
        u.z += (p[1] - u.z) * k
        u.moving = True

    def face(self, u, t):
        u.bearing = math.degrees(math.atan2(t.x - u.x, t.z - u.z)) % 360

    def apply(self, txt):
        seq = re.search(r"seq=(\d+)", txt)
        if not seq or "\nend" not in txt or seq.group(1) == self.last_seq:
            return 0
        self.last_seq = seq.group(1)
        n = 0
        for line in txt.splitlines():
            if not line.startswith("o="):
                continue
            f = [x.strip() for x in line[2:].split(",")]
            u = self.units.get(f[0])
            if u is None or len(f) < 2:
                self.unknown.append(line)
                continue
            verb = f[1]
            try:
                if verb == "move":
                    ang = float(f[5]) if len(f) > 5 and f[5] else None
                    u.order, sig = ("move", float(f[2]), float(f[3]), f[4] == "run", ang), "move"
                    if len(f) > 6 and f[6]:
                        u.width = float(f[6])   # the bridge sets the formation width of a move with width
                elif verb == "attack":
                    u.order, sig = ("attack", f[2], f[3] if len(f) > 3 else None), "attack " + f[2]
                    if f[2] not in self.units:
                        self.unknown.append(line)
                elif verb == "halt":
                    u.order, sig = ("halt", float(f[2]) if len(f) > 2 and f[2] else None), "halt"
                elif verb == "defend":
                    u.order, sig = ("move", float(f[2]), float(f[3]), False, float(f[4]) if len(f) > 4 else None), \
                        "defend"
                elif verb in ("withdraw", "rout"):
                    u.order, sig = ("withdraw",), verb
                    if verb == "rout":
                        u.routing = True
                elif verb == "release":
                    u.ctl, u.order = False, None
                    self.applied.append((self.tick, u.id, "release", line))
                    n += 1
                    continue
                elif verb == "ability":
                    self.abilities.append((self.tick, line))
                    continue
                else:
                    self.unknown.append(line)
                    continue
            except (ValueError, IndexError):
                self.unknown.append(line)
                continue
            u.ctl = True
            u.withdrawn = True if sig in ("withdraw", "rout") else (False if u.withdrawn else u.withdrawn)
            self.applied.append((self.tick, u.id, sig, line))
            self.log.append((self.tick, line))
            n += 1
        return n

    def live(self, side=None):
        return [u for u in self.units.values() if not u.gone and u.men > 0 and (side is None or u.side == side)]

    def enemy_orders(self):
        mine = [u for u in self.live("A") if not u.routing]
        for e in self.live("E"):
            if e.routing:
                continue
            s = self.scripts.get(e.id)
            if s is not None and s(self, e):
                e.ctl = True
                continue
            if e.hidden or not mine:
                continue
            near = min(mine, key=lambda a: math.dist(a.pos(), e.pos()))
            e.order = ("attack", near.id, None) if math.dist(near.pos(), e.pos()) < 150 else (
                "move", near.x, near.z, False, None)
            e.ctl = True

    def step(self):
        self.tick += 1
        men0 = {u.id: u.men for u in self.units.values()}
        for u in self.units.values():
            u.under_fire = u.fired = False
        self.enemy_orders()
        for u in self.units.values():
            u.moving = False
            if u.gone or u.men <= 0:
                continue
            home = -EDGE_Z - 10 if u.side == "A" else EDGE_Z + 10
            if u.routing or (u.order and u.order[0] == "withdraw"):
                self.go(u, (u.x, home), True)
                if abs(u.z) >= EDGE_Z:
                    u.gone = True
                continue
            if u.side == "A" and not u.ctl:
                continue   # game AI in the simulator: stands still
            o = u.order
            if o is None:
                continue
            if o[0] == "halt":
                if o[1] is not None:
                    u.bearing = o[1] % 360
                continue
            if o[0] == "move":
                if math.dist(u.pos(), (o[1], o[2])) < 1:
                    if o[4] is not None:
                        u.bearing = o[4] % 360
                    continue
                self.go(u, (o[1], o[2]), o[3])
            elif o[0] == "attack":
                t = self.units.get(o[1])
                if t is None or t.gone or t.men <= 0:
                    continue
                d = math.dist(u.pos(), t.pos())
                if (u.rng or 0) > 0 and u.ammo > 0 and FIRE_MIN_M < d <= u.rng and o[2] != "melee" and not t.routing:
                    self.face(u, t)
                    u.fired = True
                    if self.tick % 2 == 0:
                        t.men -= 1
                        u.ammo -= 1
                    t.under_fire = True
                elif d > 10:
                    self.go(u, t.pos(), True)
                else:
                    self.face(u, t)
                    t.men -= max(1, u.men // 40)
                    u.men -= 0 if t.routing else max(1, t.men // 50)
            if u.moving and u.hidden:
                u.hidden = False
        for u in self.units.values():
            if u.men < men0[u.id]:
                u.lost_at.append(self.tick)
            if 0 < u.men < 0.35 * u.start:
                u.routing = True
            u.men = max(0, u.men)

    def state_text(self):
        out = ["tick=%d" % self.tick, "last_seq=%s" % self.last_seq, "ai=1", "phase=battle"]
        b = lambda v: "true" if v else "false"   # noqa: E731
        for u in self.units.values():
            if u.gone:
                continue
            vis = self.visible_to(u, "E" if u.side == "A" else "A")
            out.append("u=%s,%s,%s,%.1f,%.1f,%.1f,%s,%s,%s,%s,%s,%s,%s,%.0f,%.0f,%.0f,%s,%s,0,-" % (
                u.id, "inf" if u.kind == "ranged" else u.kind, u.type, u.x, u.z, u.bearing, u.men,
                b(u.routing), b(u.moving), "1" if (u.ctl and u.side == "A") else "0", b(u.hidden), b(vis),
                b(u.under_fire), u.ammo, u.rng, u.width, b(not u.moving), b(u.general)))
        out.append("end")
        return "\n".join(out) + "\n"


def unit(uid, typ, x, z, kind=None, men=None, width=None, hidden=False):
    """SimUnit from the unit data: kind, men, range and ammunition of the type."""
    d = _db(typ)
    if not d:
        raise KeyError("unit type %s not in twai_units.json" % typ)
    role = d.get("role") or ""
    if kind is None:
        kind = "cav" if T.is_cav(role) else "ranged" if role in ("missile_inf", "javelin_inf") else "inf"
    m = d.get("missile") or {}
    rng = (m.get("range") or 0) if isinstance(m, dict) else 0
    ammo = (m.get("ammo") or 0) if isinstance(m, dict) and rng else 0
    if men is None:
        men = int(d.get("men") or 160)
    if width is None:
        width = 30 if kind == "cav" else 50 if role == "pike_inf" else 40
    return SimUnit(uid, kind, typ, x, z, men, rng, ammo, width, hidden)


# ---------------------------------------------------------------- enemy scripts

def hold(reach=40.0):
    """Stands facing south; attacks an own unit that comes within `reach`."""
    def s(sim, e):
        near = [a for a in sim.live("A") if not a.routing and math.dist(a.pos(), e.pos()) <= reach]
        if near:
            e.order = ("attack", min(near, key=lambda a: math.dist(a.pos(), e.pos())).id, "melee")
        else:
            e.order = ("halt", None)
        return True
    return s


def ambush(reach=150.0):
    """Hidden until an own unit is within `reach`, then the default AI."""
    def s(sim, e):
        if any(math.dist(a.pos(), e.pos()) <= reach for a in sim.live("A")):
            e.hidden = False
            return False
        e.order = ("halt", None)
        return True
    return s


def bait(close=20.0, back=70.0, wait=6, start=160.0):
    """Stands until own foot is within `start`, walks at the nearest own line foot until `close`, waits `wait` s, runs
    `back` metres back, then holds there.
    sim.events: bait_close (tick), bait_unit (own unit it lured), bait_back (tick it turned)."""
    st = {"phase": -1, "t": None, "to": None}

    def s(sim, e):
        sim.events["bait_id"] = e.id
        foot = [a for a in sim.live("A") if a.kind == "inf" and not a.routing]
        if st["phase"] == -1:
            if not foot or min(math.dist(a.pos(), e.pos()) for a in foot) > start:
                e.order = ("halt", None)
                return True
            st["phase"] = 0
        if st["phase"] == 0 and foot:
            a = min(foot, key=lambda a: math.dist(a.pos(), e.pos()))
            if math.dist(a.pos(), e.pos()) <= close:
                st["phase"], st["t"] = 1, sim.tick
                sim.events.update(bait_close=sim.tick, bait_unit=a.id, bait_z=a.z)
            else:
                e.order = ("move", a.x, a.z, False, None)
                return True
        if st["phase"] == 1:
            e.order = ("halt", None)
            if sim.tick - st["t"] >= wait:
                st["phase"], st["to"] = 2, (e.x, e.z + back)
                sim.events["bait_back"] = sim.tick
            return True
        if st["phase"] == 2:
            if math.dist(e.pos(), st["to"]) >= 1:
                e.order = ("move", st["to"][0], st["to"][1], True, 180.0)
                return True
            st["phase"] = 3
        return hold(15.0)(sim, e)
    return s


def flank_rider(ahead=20.0, reach=150.0):
    """Waits; attacks an own foot unit that stands more than `ahead` metres before the own foot median (or anything
    within 40 m)."""
    def s(sim, e):
        foot = [a for a in sim.live("A") if a.kind == "inf" and not a.routing]
        if foot:
            zs = sorted(a.z for a in foot)
            med = zs[len(zs) // 2]
            out = [a for a in foot if a.z - med > ahead and math.dist(a.pos(), e.pos()) <= reach]
            if out:
                e.order = ("attack", min(out, key=lambda a: math.dist(a.pos(), e.pos())).id, None)
                return True
        return hold(40.0)(sim, e)
    return s


# ---------------------------------------------------------------- scenes

def scene1():
    """Standard field battle: line against line, cavalry on the wings, hidden slingers (Plan_IV 4.1)."""
    A = [unit("A1.1", "Rom_General", 0, -260), unit("A1.2", "Car_Infantry", -75, -200),
         unit("A1.3", "Car_Libyan_Spears", -25, -200), unit("A1.4", "Car_Libyan_Spears", 25, -200),
         unit("A1.5", "Car_Infantry", 75, -200), unit("A1.6", "Gre_Slingers", 0, -235),
         unit("A1.7", "Car_Cav", -170, -210), unit("A1.8", "Car_Cav", 170, -210)]
    E = [unit("E1.1", "Rom_General", 0, 260), unit("E1.2", "Rom_Hastati", -75, 200),
         unit("E1.3", "Rom_Principes", -25, 200), unit("E1.4", "Rom_Principes", 25, 200),
         unit("E1.5", "Rom_Hastati", 75, 200), unit("E1.6", "Rom_Velites", 0, 170),
         unit("E1.7", "Rom_Equites", 170, 210), unit("E1.8", "Gre_Slingers", -280, -20, hidden=True)]
    return SceneSim(A + E, {"E1.8": ambush()}), "AI attacker"


def scene2(wait=0, close=22.0):
    """Pikes and hoplites against a standing spear line, one bait unit, a rider on the flank (PK1, LH1, FR1).
    The bait comes to `close` m of a pike (PR1 contact at 25 m), turns after `wait` s and runs 70 m back."""
    # start places and widths as the PKW1 wall asks for them (pikes 122 m, hoplites 85 m wide, 2 m gaps)
    A = [unit("A1.1", "Gre_Agema_Cav_com", 0, -320), unit("A1.2", "Gre_Hoplites", -228, -260, width=85),
         unit("A1.3", "Gre_Bronze_Shield_Pike", -124, -260, width=122),
         unit("A1.4", "Gre_Bronze_Shield_Pike", 0, -260, width=122),
         unit("A1.5", "Gre_Levy_Pike", 124, -260, width=122), unit("A1.6", "Gre_Hoplites", 228, -260, width=85),
         unit("A1.7", "Gre_Royal_Cav", -330, -270), unit("A1.8", "Gre_Rhodian_Slingers", 0, -295)]
    E = [unit("E1.1", "Car_General", 0, 240), unit("E1.2", "Car_Libyan_Spears", -220, 160, width=90),
         unit("E1.3", "Car_Libyan_Spears", -110, 160, width=90), unit("E1.4", "Car_Libyan_Spears", 0, 160, width=90),
         unit("E1.5", "Car_Libyan_Spears", 110, 160, width=90), unit("E1.6", "Car_Libyan_Spears", 220, 160, width=90),
         unit("E1.7", "Car_Infantry", 0, 20), unit("E1.8", "Car_Cav", 360, 140)]
    sc = {e.id: hold() for e in E if e.id not in ("E1.7", "E1.8")}
    sc.update({"E1.7": bait(close=close, wait=wait), "E1.8": flank_rider()})
    return SceneSim(A + E, sc), "AI attacker"


def scene6():
    """Scene 2 with a bait that waits 6 s: the pike touches it (losses) before it runs (NR1d against the LH1 leash)."""
    return scene2(wait=6, close=20.0)


def scene3():
    """Cavalry against spears and the enemy general: spear fronts, a general to hunt (F5, SP2, GE1, GN1)."""
    A = [unit("A1.1", "Rom_General", 0, -220), unit("A1.2", "Car_Infantry", -40, -180),
         unit("A1.3", "Car_Infantry", 40, -180), unit("A1.4", "Car_Cav", -160, -190),
         unit("A1.5", "Gre_Royal_Cav", 160, -190), unit("A1.6", "Car_Sacred_Band_Cav", 200, -200)]
    E = [unit("E1.1", "Car_General", 60, 160), unit("E1.2", "Car_Libyan_Spears", -60, 60),
         unit("E1.3", "Car_Libyan_Spears", 0, 60), unit("E1.4", "Car_Libyan_Spears", 60, 60),
         unit("E1.5", "Car_Cav", -150, 120)]
    sc = {e.id: hold() for e in E}
    return SceneSim(A + E, sc), "AI attacker"


def scene4():
    """Missile cavalry and skirmishers against riders and foot: skirmish, evade, duel (SV1, SV2, MD1)."""
    A = [unit("A1.1", "Rom_General", 0, -230), unit("A1.2", "Gre_Prodromoi", -150, -190),
         unit("A1.3", "Eas_Horse_Archers", 150, -190), unit("A1.4", "Gre_Peltasts", 0, -170),
         unit("A1.5", "Car_Infantry", -50, -200), unit("A1.6", "Car_Infantry", 50, -200),
         unit("A1.7", "Gre_Slingers", 0, -215)]
    E = [unit("E1.1", "Car_General", 0, 230), unit("E1.2", "Car_Cav", -140, 180), unit("E1.3", "Car_Cav", 140, 180),
         unit("E1.4", "Rom_Hastati", -50, 170), unit("E1.5", "Rom_Hastati", 50, 170), unit("E1.6", "Rom_Velites", 0, 150)]
    return SceneSim(A + E), "AI attacker"


def scene5():
    """Hopeless battle: a small weak army against a large one (GU1, WF1, DG1)."""
    A = [unit("A1.1", "Rom_General", 0, -200), unit("A1.2", "Car_Citizen_Militia", -45, -150),
         unit("A1.3", "Car_Citizen_Militia", 0, -150), unit("A1.4", "Car_Citizen_Militia", 45, -150),
         unit("A1.5", "Gre_Slingers", 0, -175)]
    E = [unit("E1.1", "Car_General", 0, 220)]
    for i, (typ, x) in enumerate([("Car_Elite_Infantry", -150), ("Car_Elite_Infantry", -90), ("Car_Elite_Infantry", -30),
                                  ("Car_Elite_Infantry", 30), ("Car_Elite_Infantry", 90), ("Car_Elite_Infantry", 150),
                                  ("Car_Sacred_Band_Cav", -230), ("Car_Sacred_Band_Cav", 230)]):
        E.append(unit("E1.%d" % (i + 2), typ, x, 150))
    return SceneSim(A + E), "AI attacker"


# number: (name, builder, ticks); 2 and 6 run longer (the main lines meet only after the bait)
SCENES = {1: ("line", scene1, 300), 2: ("pikes-bait", scene2, 450), 3: ("cav-spears", scene3, 300),
          4: ("missile-cav", scene4, 300), 5: ("hopeless", scene5, 300), 6: ("bait-touch", scene6, 450)}


# ---------------------------------------------------------------- switches

def resolve(names):
    """['LH1_ON', 'twai_x.Y_ON', 'ALL2311'] -> [(module, name)]. Unknown names raise ValueError."""
    out = []
    for n in names:
        n = n.strip()
        if not n:
            continue
        if n.upper() == "ALL2311":
            out += [(m, a) for m, a in SWITCHES_2311 if hasattr(importlib.import_module(m), a)]
            continue
        if "." in n:
            m, a = n.rsplit(".", 1)
            if hasattr(importlib.import_module(m), a):
                out.append((m, a))
                continue
            raise ValueError("switch %s not found" % n)
        hit = [(m, a) for m, a in SWITCHES_2311 if a == n]
        if not hit:
            hit = sorted((k, n) for k, mod in sys.modules.items() if k.startswith("twai_") and mod is not None and
                         isinstance(getattr(mod, n, None), bool))
        if not hit:
            raise ValueError("switch %s not found in the twai modules" % n)
        out += hit
    return list(dict.fromkeys(out))


class switches_off:
    """with switches_off([(module, name)]): those switches False (or `value`), restored afterwards."""
    def __init__(self, pairs, value=False):
        self.pairs, self.old, self.value = pairs, [], value

    def __enter__(self):
        for m, a in self.pairs:
            mod = importlib.import_module(m)
            self.old.append((mod, a, getattr(mod, a)))
            setattr(mod, a, self.value)
        return self

    def __exit__(self, *exc):
        for mod, a, v in reversed(self.old):
            setattr(mod, a, v)
        return False


# ---------------------------------------------------------------- run one scene

def _kind(typ, kind):
    r = role_of(typ, kind)
    if r == "general":
        return "general"
    if T.is_cav(r):
        return "cav"
    if r == "pike_inf":
        return "pike"
    if r == "spear_inf":
        return "spear"
    if T.is_missile(r):
        return "missile"
    return "foot"


def _side(e, u):
    """Side of enemy e that own unit u hits: front, flank or rear (by e's facing)."""
    ang = IV._angle_between(e.bearing, IV._bearing(e.pos(), u.pos()))
    return "front" if ang <= 45 else "rear" if ang >= 135 else "flank"


def _line_ids(tac, st):
    """PR1's line 1 (twai_pairfront.line_units: line 1 foot plus the block members), else role line1 foot."""
    try:
        return [u["id"] for u in PRF.line_units(tac, st)]
    except Exception:  # noqa: BLE001
        return [u for u, r in (getattr(tac, "roles", {}) or {}).items() if r == "line1"]


def _fwd(tac):
    """Unit vector anchor -> face of the tactician's plan; (0, 1) (north, the enemy side) without one."""
    a, f = getattr(tac, "anchor", None), getattr(tac, "face", None)
    try:
        dx, dz = f[0] - a[0], f[1] - a[1]
        n = math.hypot(dx, dz)
        if n > 1:
            return dx / n, dz / n
    except (TypeError, IndexError):
        pass
    return 0.0, 1.0


def _write_prebattle(ai_role):
    pl = "px_player"
    att, dfn = ("ax_ai", pl) if ai_role == "AI attacker" else (pl, "ax_ai")
    with open(os.path.join(GAME_DIR, "twai_prebattle.txt"), "w", encoding="utf-8") as f:
        f.write("pb.battle_type=land_normal\nplayer_faction=%s\nattacker.faction=%s\ndefender.faction=%s\n" % (
            pl, att, dfn))


def run_scene(no, ticks=None):
    """-> metrics dict (no paths, no wall clock: equal for equal code and switches). ticks None: the scene's own."""
    name, build, dflt = SCENES[no]
    ticks = ticks or dflt
    sim, ai_role = build()
    for f in os.listdir(GAME_DIR):   # fresh game folder per scene (crash guard markers, stale files, logs)
        p = os.path.join(GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    _write_prebattle(ai_role)
    logs = []
    GF.new_battle(DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), DB, GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = "easy"
    tl = IV.Timeline()
    tl.declare("withdrawn", "pursue", "charge", "arb_events")   # covered by the builder even when nothing happens
    errors, seq = [], 1000
    hist = {}            # uid -> [(tick, sig)] order signature changes
    idle, idle_max = {}, {}
    line_info = {"depth": [], "gap": [], "contact": None, "main": None, "x0": {}, "side": {}, "side_main": {},
                 "side_raw": {},
                 "start": None, "members": set(), "first": {}}   # LA1: line 1 members of the approach, first contact
    bait = {"lead": []}
    ps1 = None
    start_men = {u.id: u.men for u in sim.units.values()}
    for _ in range(ticks):
        sim.step()
        st = X.parse_state(sim.state_text())
        try:
            lines = cmd.tick(st) or []
        except Exception as e:   # noqa: BLE001
            lines = []
            errors.append("t=%d %s: %s" % (sim.tick, type(e).__name__, str(e)[:120]))
            if len(errors) == 1:
                errors.append(traceback.format_exc().strip().splitlines()[-3][:160])
        n_before = len(sim.applied)
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
        now = sim.tick
        new = sim.applied[n_before:]
        wrote = {}
        for t, uid, sig, line in new:
            wrote.setdefault(uid, []).append((sig, line))
            h = hist.setdefault(uid, [])
            if not h or h[-1][1] != sig:
                h.append((t, sig))
        tac = cmd.tac
        if ps1 is None:
            for l in logs[-40:]:
                if l.startswith("PS1: power ratio"):
                    try:
                        ps1 = float(l.split()[3])
                    except (ValueError, IndexError):
                        ps1 = -1.0
        # ---- invariant timeline
        own = [u for u in sim.live("A")]
        foes = [e for e in sim.live("E") if sim.visible_to(e, "A")]
        owner = dict(getattr(getattr(tac, "arb0", None), "owner", {}) or {})
        enemies = {}
        for e in foes:
            k = _kind(e.type, e.kind)
            enemies[e.id] = {"pos": e.pos(), "kind": "cav" if k in ("cav", "general") else k,
                             "pike": k == "pike", "spear": k == "spear" or bool(_db(e.type).get("spear") and k != "pike"),
                             "facing": e.bearing, "routing": e.routing,
                             "free": not any(math.dist(a.pos(), e.pos()) <= T.CONTACT for a in own)}
        foot = [a for a in own if _kind(a.type, a.kind) in IV.FOOT_MELEE and not a.routing]
        fz = sorted(a.z for a in foot)
        med = fz[len(fz) // 2] if fz else None
        units = {}
        for u in own:
            k = _kind(u.type, u.kind)
            contact = [e for e in foes if math.dist(u.pos(), e.pos()) <= T.CONTACT]
            melee = any(math.dist(u.pos(), e.pos()) <= MELEE_M for e in foes) or (
                bool(contact) and any(now - t <= 3 for t in u.lost_at[-3:]))
            own_o = owner.get(u.id)
            cls = ARB.owner_of(own_o)[1] if own_o else None
            d = {"pos": u.pos(), "kind": k, "men": u.men, "routing": u.routing, "general": u.general,
                 "melee": melee, "owner": own_o, "skirmisher_cav": role_of(u.type, u.kind) == "missile_cav",
                 "ahead_m": (u.z - med) if med is not None else None, "attacking": False}
            if own_o:
                grp = next((g.get("name") for g in (cmd.ex.groups if hasattr(cmd.ex, "groups") else []) or []
                            if u.id in (g.get("units") or [])), None)
                cls = ARB.owner_of(grp)[1] if grp else cls
            d["exempt"] = cls in ("exit", "emergency")
            if u.withdrawn is not None:
                d["withdrawn"] = bool(u.withdrawn)
            mine = wrote.get(u.id, [])
            if u.general:
                d["leaves"] = False
            if any(s in ("withdraw", "rout") for s, _l in mine):
                d["withdraw_order"] = True
                d["leaves"] = u.general
            o = u.order
            if o and o[0] == "attack" and not u.routing:   # RK1: a routing own unit keeps its order but fights nobody
                t = sim.units.get(o[1])
                d["attacking"] = True
                if t is not None and t.side == "E" and not t.gone:
                    if t.routing:
                        d["pursue"] = t.id
                    else:
                        d["target"], d["target_side"] = t.id, _side(t, u)
                        d["losing"] = u.men / max(1, u.start) < t.men / max(1, t.start)
                        # owner 01.12.: ranged is not melee. A rider with a missile range and ammunition left in
                        # fire or skirmish mode (not "melee") beyond CONTACT shoots or closes to its range: no charge
                        # for I4 / I8. Melee mode, no ammunition or contact still count as a charge.
                        ranged = ((u.rng or 0) > 0 and u.ammo > 0 and o[2] != "melee" and
                                  math.dist(u.pos(), t.pos()) > T.CONTACT)
                        if (k in ("cav", "general") and not ranged and
                                any(s.startswith("attack") for s, _l in mine)):
                            d["charge"] = t.id
            if melee and contact:
                ne = min(contact, key=lambda e: math.dist(u.pos(), e.pos()))
                away = False
                for s, l in mine:
                    if s in ("withdraw", "rout"):
                        away = True
                    elif s in ("move", "defend"):
                        f = l[2:].split(",")
                        p = (float(f[2]), float(f[3]))
                        if math.dist(p, u.pos()) >= 12.0 and math.dist(p, ne.pos()) > math.dist(u.pos(), ne.pos()):
                            away = True
                d["away"] = away
                d["relieved"] = any(o2 is not u and not o2.routing and math.dist(o2.pos(), ne.pos()) <= T.CONTACT
                                    for o2 in own)
                fe = max(sim.speed(e, True) for e in contact)
                d["faster"] = sim.speed(u, True) >= 1.4 * fe
            units[u.id] = d
        ver = getattr(tac, "verdict", None)
        tk = {"army_speed": min((sim.speed(a, False) for a in foot), default=1.5), "claude": False,
              "posture": (tac.plan or {}).get("posture") if getattr(tac, "plan", None) else None,
              "role": "attacker" if ai_role == "AI attacker" else "defender",
              "verdict": getattr(ver, "level", None), "lost": bool(getattr(ver, "lost", False))}
        if ps1 is not None and "power_ratio" not in line_info:
            tk["power_ratio"] = ps1
            line_info["power_ratio"] = ps1
        tl.tick(now, units=units, enemies=enemies, **tk)
        # ---- line measures (line 1 foot): from the approach until its first contact (any enemy, the bait too);
        #      the "main" window runs on until the first contact with an enemy other than the scene 2 bait
        line = [sim.units[i] for i in _line_ids(tac, st) if i in sim.units]
        line = [u for u in line if not u.routing and not u.gone and u.men > 0]
        fx, fz = _fwd(tac)
        if line_info["start"] is None and len(line) >= 2 and any(
                math.dist(u.pos(), e.pos()) <= APPROACH_M for u in line for e in foes):
            line_info["start"] = now   # the approach: an enemy within APPROACH_M of the line
        if line_info["start"] is not None and len(line) >= 2:
            touch = [e for e in foes if any(math.dist(u.pos(), e.pos()) <= T.CONTACT for u in line)]
            if line_info["contact"] is None and touch:
                line_info["contact"] = now
            if line_info["main"] is None and [e for e in touch if e.id != sim.events.get("bait_id")]:
                line_info["main"] = now
            if line_info["main"] is None:
                line_info["members"] |= {u.id for u in line}
            for u in line:
                line_info["x0"].setdefault(u.id, u.x)
            mx = sum(u.x - line_info["x0"][u.id] for u in line) / len(line)   # mean shift of the line members
            for key, end in (("side", "contact"), ("side_main", "main")):
                if line_info[end] is not None:
                    continue
                for u in line:
                    rel = abs((u.x - line_info["x0"][u.id]) - mx)
                    line_info[key][u.id] = max(line_info[key].get(u.id, 0.0), rel)
                    if key == "side":
                        raw = abs(u.x - line_info["x0"][u.id])
                        line_info["side_raw"][u.id] = max(line_info["side_raw"].get(u.id, 0.0), raw)
            if line_info["contact"] is None:
                dep = [u.x * fx + u.z * fz for u in line]          # along the plan's facing (anchor -> face)
                lat = sorted(((u.x * fz - u.z * fx), u.width) for u in line)
                line_info["depth"].append(max(dep) - min(dep))
                line_info["gap"].append(max(b[0] - a[0] - (a[1] + b[1]) / 2.0 for a, b in zip(lat, lat[1:])))
        # ---- contact spread: first tick of each approach member within CONTACT of a foe other than the bait
        for uid in line_info["members"] - set(line_info["first"]):
            u = sim.units[uid]
            if u.men > 0 and not u.gone and any(math.dist(u.pos(), e.pos()) <= T.CONTACT for e in foes
                                                if e.id != sim.events.get("bait_id")):
                line_info["first"][uid] = now
        # ---- bait (scene 2): lead of the lured unit before the median of the other line units, along the facing
        bu = sim.events.get("bait_unit")
        if bu and sim.events.get("bait_back") is not None:
            u = sim.units[bu]
            others = sorted(o.x * fx + o.z * fz for o in line if o.id != bu)
            if others and not u.gone:
                bait["lead"].append((now - sim.events["bait_back"], u.x * fx + u.z * fz - others[len(others) // 2]))
        # ---- idle
        anyfoe = bool(foes)
        for u in own:
            busy = (u.moving or u.fired or u.routing or u.withdrawn or not anyfoe or now <= 20 or
                    any(math.dist(u.pos(), e.pos()) <= MELEE_M for e in foes))
            idle[u.id] = 0 if busy else idle.get(u.id, 0) + 1
            idle_max[u.id] = max(idle_max.get(u.id, 0), idle[u.id])
    # ---- summary
    res = IV.run(tl)
    inv = {k: (None if r.status == "no data" else r.count) for k, r in res.items()}
    inv_ex = {k: r.examples(2) for k, r in res.items() if r.count}
    flips, storms, aba = {}, [], 0
    for uid, h in hist.items():
        flips[uid] = max(0, len(h) - 1)
        ts = [t for t, _s in h[1:]]
        if any(sum(1 for t2 in ts if t <= t2 < t + FLIP_WIN_S) >= FLIP_STORM_N for t in ts):
            storms.append(uid)
        for (t1, s1), (_t2, _s2), (t3, s3) in zip(h, h[1:], h[2:]):
            if s1 == s3 and t3 - t1 <= 10:
                aba += 1
    own_ids = [u for u in sim.units.values() if u.side == "A"]
    foe_ids = [u for u in sim.units.values() if u.side == "E"]
    lost = lambda us: round(100.0 * (1 - sum(u.men for u in us) / max(1, sum(start_men[u.id] for u in us))), 1)  # noqa
    side = {u: round(v, 1) for u, v in line_info["side"].items()}
    lead = bait["lead"]
    bait_m = None
    if "bait_unit" in sim.events:
        bait_m = {"unit": sim.events["bait_unit"], "close_t": sim.events.get("bait_close"),
                  "back_t": sim.events.get("bait_back"),
                  "lead_max": round(max((v for t, v in lead if t <= 40), default=0.0), 1),
                  "lead_30": round(next((v for t, v in lead if t >= 30), lead[-1][1] if lead else 0.0), 1)}
    logged_err = sorted({l.split(":")[0][:40] for l in logs if " error" in l.lower() or l.lower().startswith("error")})
    out = {
        "scene": no, "name": name, "ticks": ticks,
        "errors": errors, "logged_errors": logged_err, "unknown_lines": len(sim.unknown),
        "unknown_examples": sim.unknown[:3], "abilities": len(sim.abilities),
        "invariants": inv, "examples": inv_ex,
        "line": {"start": line_info["start"], "contact": line_info["contact"],
                 "depth_max": round(max(line_info["depth"], default=0.0), 1),
                 "gap_max": round(max(line_info["gap"], default=0.0), 1),
                 "side_rel": side, "side_raw": {u: round(v, 1) for u, v in line_info["side_raw"].items()},
                 "side_over": sorted(u for u, v in side.items() if v > SIDE_M), "main_contact": line_info["main"],
                 "side_over_main": sorted(u for u, v in line_info["side_main"].items() if v > SIDE_M),
                 "contact_first": dict(sorted(line_info["first"].items())),
                 "contact_spread": (max(line_info["first"].values()) - min(line_info["first"].values()))
                 if line_info["first"] else None,
                 "contact_n": "%d/%d" % (len(line_info["first"]), len(line_info["members"])),
                 "lh1_closed_logs": sum(1 for l in logs if l.startswith("LH1: line closed")),
                 "lh1_logs": sum(1 for l in logs if l.startswith("LH1"))},
        "idle_over": {u: v for u, v in sorted(idle_max.items()) if v > IDLE_S},
        "flips": {"total": sum(flips.values()), "max": max(flips.values(), default=0),
                  "max_unit": max(sorted(flips), key=lambda u: flips[u]) if flips else None,
                  "storms": sorted(storms), "aba": aba,
                  "storm_seq": {u: ["%d %s" % x for x in hist[u][:16]] for u in sorted(storms)}},
        "losses": {"own_pct": lost(own_ids), "enemy_pct": lost(foe_ids),
                   "own_routed": sum(1 for u in own_ids if u.routing), "enemy_routed": sum(1 for u in foe_ids if u.routing),
                   "own_withdrawn": sum(1 for u in own_ids if u.withdrawn), "own_gone": sum(1 for u in own_ids if u.gone)},
        "bait": bait_m, "power_ratio": ps1, "phase": getattr(cmd.tac, "phase", None),
        "verdict": getattr(getattr(cmd.tac, "verdict", None), "level", None),
        "roles": dict(sorted((getattr(cmd.tac, "roles", {}) or {}).items())),
    }
    return out


def run_all(scenes=None, ticks=None, off=(), on=()):
    """Scenes with the switches in `off` False and those in `on` True (names as for resolve)."""
    pairs = resolve(off) if off else []
    with switches_off(resolve(on) if on else [], True), switches_off(pairs):
        return {"switches_off": ["%s.%s" % p for p in pairs],
                "scenes": {str(n): run_scene(n, ticks) for n in (scenes or sorted(SCENES))}}


# ---------------------------------------------------------------- output

def _inv_text(inv):
    return " ".join("%s %s" % (k, "-" if v is None else v) for k, v in inv.items())


def table(r):
    """Compact table of one scene (at most 15 lines)."""
    L = r["line"]
    out = ["Scene %d %s (%d ticks, phase %s, verdict %s, power ratio %s)" % (
        r["scene"], r["name"], r["ticks"], r["phase"], r["verdict"], r["power_ratio"])]
    out.append("  errors %d, logged errors %s, unknown lines %d, abilities %d" % (
        len([e for e in r["errors"] if e.startswith("t=")]), ", ".join(r["logged_errors"]) or "0",
        r["unknown_lines"], r["abilities"]))
    out.append("  invariants: " + _inv_text(r["invariants"]))
    for k, ex in list(r["examples"].items())[:3]:
        out.append("    %s: %s" % (k, ex[0][:100]))
    out.append("  line 1: start t=%s contact t=%s (main t=%s), depth max %.0f m, gap max %.0f m, LH1 closed logs %d, "
               "contact spread %s s (%s reached)" % (
                   L["start"], L["contact"], L["main_contact"], L["depth_max"], L["gap_max"], L["lh1_closed_logs"],
                   L["contact_spread"], L["contact_n"]))
    out.append("  sideways before contact (rel/raw m): %s; over %.0f m: %s; before main contact: %s" % (
        ", ".join("%s %.0f/%.0f" % (u, v, L["side_raw"].get(u, 0)) for u, v in L["side_rel"].items()) or "-",
        SIDE_M, ", ".join(L["side_over"]) or "none", ", ".join(L["side_over_main"]) or "none"))
    out.append("  idle > %d s: %s" % (IDLE_S, ", ".join("%s %s s (%s)" % (u, v, r["roles"].get(u, "-"))
                                                       for u, v in r["idle_over"].items()) or "none"))
    F = r["flips"]
    out.append("  order flips: total %d, max %s %d, storms %s, A-B-A in 10 s %d" % (
        F["total"], F["max_unit"], F["max"], ", ".join(F["storms"]) or "none", F["aba"]))
    S = r["losses"]
    out.append("  losses: own %.0f %%, enemy %.0f %%; routed own %d / enemy %d; withdrawn own %d, gone %d" % (
        S["own_pct"], S["enemy_pct"], S["own_routed"], S["enemy_routed"], S["own_withdrawn"], S["own_gone"]))
    if r["bait"]:
        B = r["bait"]
        out.append("  bait: lured %s at t=%s, turned t=%s; lead before the line max %.0f m, 30 s after %.0f m" % (
            B["unit"], B["close_t"], B["back_t"], B["lead_max"], B["lead_30"]))
    return "\n".join(out[:15])


KEYS = [("invariant sum", lambda r: sum(v for v in r["invariants"].values() if v)),
        ("errors", lambda r: len([e for e in r["errors"] if e.startswith("t=")]) + len(r["logged_errors"])),
        ("depth max m", lambda r: r["line"]["depth_max"]), ("gap max m", lambda r: r["line"]["gap_max"]),
        ("side >15 m", lambda r: len(r["line"]["side_over"])),
        ("side >15 main", lambda r: len(r["line"]["side_over_main"])), ("main contact", lambda r: r["line"]["main_contact"]),
        ("contact spread", lambda r: r["line"]["contact_spread"]), ("contact n", lambda r: r["line"]["contact_n"]),
        ("idle >15 s", lambda r: len(r["idle_over"])),
        ("flips", lambda r: r["flips"]["total"]), ("flip storms", lambda r: len(r["flips"]["storms"])),
        ("own loss %", lambda r: r["losses"]["own_pct"]), ("enemy loss %", lambda r: r["losses"]["enemy_pct"]),
        ("bait lead 30s", lambda r: r["bait"]["lead_30"] if r["bait"] else "-")]


def compare(a, b, la="defaults", lb="off"):
    out = ["%-14s" % "measure" + "".join(" | %-13s" % ("S%s %s/%s" % (n, la[:3], lb[:3])) for n in a["scenes"])]
    for name, f in KEYS:
        row = "%-14s" % name
        for n in a["scenes"]:
            row += " | %5s / %-5s" % (f(a["scenes"][n]), f(b["scenes"][n]))
        out.append(row)
    for n in a["scenes"]:
        ia, ib = a["scenes"][n]["invariants"], b["scenes"][n]["invariants"]
        diff = ["%s %s>%s" % (k, ia[k], ib[k]) for k in ia if ia[k] != ib[k]]
        out.append("S%s invariants %s->%s: %s" % (n, la[:3], lb[:3], ", ".join(diff) or "same"))
    return "\n".join(out)


def ensure_hashseed():
    """Re-run this process with PYTHONHASHSEED=0 (set order of unit ids decides ties). Returns only in that run."""
    if os.environ.get("PYTHONHASHSEED") == "0":
        return
    env = dict(os.environ, PYTHONHASHSEED="0")
    env.pop("TWAI_GAME", None)
    sys.exit(subprocess.call([sys.executable] + sys.argv, env=env))


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="IV3 scene runner")
    ap.add_argument("--off", default="", help="switches set False, comma list (LH1_ON, twai_x.Y_ON, ALL2311)")
    ap.add_argument("--scene", default="", help="scene numbers, comma list (default all)")
    ap.add_argument("--ticks", type=int, default=None, help="ticks per scene (default: the scene's own, 300 or 450)")
    ap.add_argument("--out", default=None, help="JSON summary file")
    ap.add_argument("--compare", action="store_true", help="defaults against ALL2311 off (or --off)")
    a = ap.parse_args(argv)
    scenes = [int(x) for x in a.scene.split(",") if x.strip()] or None
    off = [x for x in a.off.split(",") if x.strip()]
    try:
        resolve(off)
    except ValueError as e:
        print("ERROR: %s" % e)
        return 2
    if a.compare:
        r1 = run_all(scenes, a.ticks)
        r2 = run_all(scenes, a.ticks, off or ["ALL2311"])
        for n in r1["scenes"]:
            print(table(r1["scenes"][n]))
            print("  -- with %s off:" % (", ".join(off) or "ALL2311"))
            print("\n".join("  " + l for l in table(r2["scenes"][n]).splitlines()[1:]))
        print(compare(r1, r2))
        res = {"defaults": r1, "off": r2}
    else:
        res = run_all(scenes, a.ticks, off)
        print("switches off: %s" % (", ".join(res["switches_off"]) or "none (repo defaults)"))
        for n in res["scenes"]:
            print(table(res["scenes"][n]))
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=1, sort_keys=True)
        print("JSON: %s" % a.out)
    return 0


if __name__ == "__main__":
    ensure_hashseed()
    sys.exit(main())
