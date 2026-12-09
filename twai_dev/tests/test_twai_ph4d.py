"""test_twai_ph4d.py - PH4d: phalanx speed evidence corrected for slope and ground (twai_phaltruth.slowed, switch
PH4D_ON). Owner game test 20261206_000910, battle 2: hoplites A1.6 (AOR_9_Campanian_Hoplites, walk 1.25 m/s), phalanx
really off, walked 0.82 m/s up a slope (h 406.6 to 408.3); "PH4: A1.6 belief corrected to on" at 00:35:00 against our
own last toggle, so PHX1's "on" at 00:36:42 left it OFF at contact and every later toggle was inverted.
Sections: 1 `slowed` on synthetic windows, 2 evidence through twai_phalanx.unit, 3 the own-toggle guard (disjoint
windows), 4 Tactician.step guard and 6 full-step guard (real Commander on SceneSim), both up a 12 % ramp with a
simulated real phalanx flipped by every toggle line. Sections 4 and 6 run with PH4C_ON off: the scene's block marches
with A1.6, so PH4c would mute the reading (the session's 00:35:00 reading passed PH4c).
Start: python twai_dev\\tests\\test_twai_ph4d.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_scene as SC   # sets TWAI_GAME to a fresh temp folder before any runtime import
import twai_exec as X  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_phalanx as PH
import twai_phaltruth as TR
import twai_tactics as T
import twai_terrainmap as TM

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
PIKE, HOP, SWORD, GEN = "Gre_Bronze_Shield_Pike", "AOR_9_Campanian_Hoplites", "Gal_Shortswordsmen", "Rom_General"
GV = float(DB.get(HOP)["speed_walk"])   # 1.25 m/s
EFF = {"stat": {"forest": {"stat_speed": 0.7}, "scrub": {"stat_speed": 0.9}}, "move": {}, "immune": {}}
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class Src:
    """A stub TR1 source: ground by a function of the point (None: unknown)."""
    name = "game"

    def __init__(self, ground=lambda x, z: "grass"):
        self.g = ground

    def height(self, x, z):
        return None

    def slope(self, x, z):
        return None

    def ground(self, x, z):
        return self.g(x, z)

    def water(self, x, z):
        return None

    house = blocked = water

    def bounds(self):
        return None

    def crossings(self):
        return []


class FixedBT(TM.BattleTerrain):
    """The battle terrain with a fixed source (Tactician.step's TR1 update cannot replace it)."""
    src = property(lambda self: self.__dict__.get("_s"), lambda self, v: None)


def terrain(t, ground=lambda x, z: "grass"):
    bt = FixedBT()
    bt.__dict__["_s"] = Src(ground) if ground is not None else None
    t.__dict__["tr1"] = bt
    t.__dict__["_tr1_eff"] = EFF
    return t


def unit(uid, typ, x, z, men=150, alt=None):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": 25.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": alt, "ability": None}


def win(v, n=10, grade=0.0, alt=True):
    """Samples of _evidence (PH4c fields plus the PH4d height): the unit walks +z at v m/s."""
    return [(100 + k, 0.0, v * k, True, True, ("move",), False, (0.0, 50.0, True), None,
             (100.0 + grade * v * k) if alt else None) for k in range(n)]


# ------------------------------------------------------------------------------------------------ 1. slowed
print("--- 1. slowed: expected walk = walk x ground factor x slope factor")
t = terrain(T.Tactician(DB, log=lambda s: None))
U = unit("A1.6", HOP, 0, 0)
e, s = TR.slowed(t, U, win(0.69), GV)
check("1a flat grass: expected = the db walk, text flat", abs(e - GV) < 1e-6 and s == "flat", (e, s))
e, s = TR.slowed(t, U, win(0.82, grade=0.10), GV)
check("1b uphill 10 %: expected 0.8 x walk (guessed K 2.0), text 'uphill 10 %'",
      abs(e - GV * 0.8) < 1e-6 and s == "uphill 10 %", (e, s))
e, s = TR.slowed(t, U, win(0.69, grade=-0.10), GV)
e2, s2 = TR.slowed(t, U, win(0.5, grade=0.6), GV)
check("1c downhill: no speed-up assumed (expected = walk); very steep: the factor stops at PH4D_SLOPE_MIN",
      abs(e - GV) < 1e-6 and s.startswith("downhill") and abs(e2 - GV * TR.PH4D_SLOPE_MIN) < 1e-6, (e, s, e2, s2))
tf = terrain(T.Tactician(DB, log=lambda s: None), lambda x, z: "forest")
e, s = TR.slowed(tf, U, win(0.82), GV)
check("1e forest (GRD2 stat_speed 0.7): expected 0.7 x walk, text names the forest",
      abs(e - GV * 0.7) < 1e-6 and "forest 0.70" in s, (e, s))
e1 = TR.slowed(t, U, win(0.69, alt=False), GV)
e2 = TR.slowed(terrain(T.Tactician(DB, log=lambda s: None), None), U, win(0.69), GV)
e3 = TR.slowed(terrain(T.Tactician(DB, log=lambda s: None), lambda x, z: None if z > 3 else "grass"), U, win(0.69), GV)
check("1f no height, no ground source, or an unknown ground on the stretch: no expected walk",
      e1 == (None, "no height") and e2 == (None, "no ground") and e3 == (None, "no ground"), (e1, e2, e3))

# ---------------------------------------------------------------------- 2. evidence through twai_phalanx.unit
print("--- 2. evidence through twai_phalanx.unit (no bridge reading)")


def walk(v, grade=0.0, ground=lambda x, z: "grass", switch=True, field=True, ticks=24, alt=True, own=False):
    """A1.6 (hoplite, start off as attacker) walks +z at v m/s to a fixed slot 60 m ahead. own: its belief off comes
    from our own toggle at tick 150. Returns (belief, toggles, logs with the tick)."""
    TR.PH4D_ON = switch
    logs, now = [], [0]
    t = terrain(T.Tactician(DB, log=lambda s: logs.append((now[0], s))), ground)
    t.phase, t.phase_since, t.plan, t.roles = "advance", 0, {"intent": "x", "posture": "attack"}, {}
    t.anchor, t.face, t.front_ref, t.notes = (0.0, 0.0), (0.0, 300.0), None, {}
    t.battle = {"kind": "field", "ai": "attacker"}
    S, out = PH.state(t), []
    if own:
        S.belief["A1.6"], S.sure["A1.6"] = "off", True
        S.sent["A1.6"] = (150, "dylans_test_2", "on", None)
        t.ability_t["A1.6"] = 150
    try:
        for tick in range(200, 200 + ticks):
            now[0] = tick
            z = v * (tick - 200)
            u = unit("A1.6", HOP, 0.0, z, alt=(100.0 + grade * z) if alt else None)
            u["moving"] = True
            st = {"tick": tick, "units": [u, unit("E1.2", SWORD, 0, 400)], "buildings": {}, "caps": None,
                  "pa1_field": field}
            st["by_id"] = {x["id"]: x for x in st["units"]}
            g = {"name": "Line 1", "units": ["A1.6"], "task": "move", "to": [0.0, 60.0], "run": False}
            t.last_groups, t.ex_status = [g], {"A1.6": "marching to the slot"}
            t.siege_motion.update(st)
            PH.unit(t, u, {}, set(DB.get(HOP).get("active_abilities") or []), t.foes(st), st, out)
    finally:
        TR.PH4D_ON = True
    return S.belief.get("A1.6"), out, logs


def corr(r):
    return [k for k, x in r[2] if x.startswith("PH4: A1.6 belief corrected to on (speed")]


def d_logs(r):
    return [x for k, x in r[2] if x.startswith("PH4d: A1.6")]


ra = walk(0.69)
check("2a flat grass, 0.69 m/s (k 0.55): corrected to on as today, no PH4d log", ra[0] == "on" and corr(ra)
      and not d_logs(ra), ra)
rb, rb0 = walk(0.82, grade=0.10), walk(0.82, grade=0.10, switch=False)
check("2b uphill 10 %, 0.82 m/s (the session's k 0.66): not corrected, one PH4d log naming the slope",
      rb[0] == "off" and not corr(rb) and len(d_logs(rb)) == 1
      and d_logs(rb)[0].startswith("PH4d: A1.6 reading ignored (uphill 10 %, expected 1.00 m/s, walked 0.82"), rb)
check("2c the same uphill walk with the switch off: corrected to on (today's fault)", rb0[0] == "on" and corr(rb0),
      rb0)
rf = walk(0.82, ground=lambda x, z: "forest")
check("2d forest 0.82 m/s: not corrected (expected 0.88 m/s), one PH4d log naming the forest",
      rf[0] == "off" and not corr(rf) and len(d_logs(rf)) == 1 and "forest 0.70" in d_logs(rf)[0], rf)
rg = walk(GV * 0.55 * 0.9, ground=lambda x, z: "scrub")
check("2e scrub 0.62 m/s (phalanx on in scrub 0.9): still corrected to on", rg[0] == "on" and corr(rg), rg)
rh = walk(0.69, grade=-0.10)
check("2f downhill 0.69 m/s: still corrected to on", rh[0] == "on" and corr(rh), rh)
ri = walk(0.69, alt=False)
check("2g no unit height: no 'on' reading, one PH4d log 'no height'",
      ri[0] == "off" and not corr(ri) and len(d_logs(ri)) == 1 and "(no height" in d_logs(ri)[0], ri)
rj = walk(0.69, ground=None)
check("2h no ground source (live heights only): no 'on' reading, log 'no ground'",
      rj[0] == "off" and not corr(rj) and any("(no ground" in x for x in d_logs(rj)), rj)
rk = walk(0.82, grade=0.10, field=False)
check("2i not a field tick (pa1_field false): unchanged, corrected as today", rk[0] == "on" and corr(rk), rk)

# ---------------------------------------------------------------------- 3. own-toggle guard
print("--- 3. a belief our own last toggle set needs two readings with disjoint windows")
ro, ro0 = walk(0.69, own=True, ticks=30), walk(0.69, own=True, ticks=30, switch=False)
check("3a switch off: corrected PH4_READ_GAP after the first reading (overlapping windows, as today)",
      ro0[0] == "on" and corr(ro0) and corr(ro0)[0] <= 200 + 6.0 / 0.69 + TR.PH4_READ_GAP + 1, ro0)
check("3b switch on: still corrected on a long flat walk, but only after a disjoint second window",
      ro[0] == "on" and corr(ro) and corr(ro)[0] - corr(ro0)[0] >= TR.PH4_SPAN_TICKS, (corr(ro), corr(ro0)))
rs, rt = walk(0.69, own=True, ticks=16), walk(0.69, ticks=16)
check("3c switch on: a short walk (one window only) does not overturn our own toggle; without an own toggle it still "
      "corrects (start belief, as today)", rs[0] == "off" and not corr(rs) and rt[0] == "on" and corr(rt), (rs, rt))

# ------------------------------------------------------------------------------------------- 4. full-step guard
print("--- 4. Tactician.step guard: defender line marches 220 m up a ramp, the hoplites toggle off for the march")
RAMP = (40.0, 200.0, 0.12)   # z from, z to, grade


def alt_at(z):
    return 100.0 + RAMP[2] * (min(max(z, RAMP[0]), RAMP[1]) - RAMP[0])


def battle(switch):
    """Real Tactician.step each tick. Line 1 (swords A1.4, A1.5, hoplites A1.6) marches 220 m north, up a 12 % ramp
    between z 40 and 200. A1.6 really walks 0.82 m/s off and 0.45 m/s on while on the ramp (the session's slope),
    1.25 / 0.69 m/s on the flat. His foot walks in at 1 m/s. Every toggle line flips the real state.
    Returns (toggles, real at contact, logs)."""
    TR.PH4D_ON, TR.PH4C_ON = switch, False   # PH4c off: the scene's block marches with A1.6 (the session's read passed PH4c)
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.4", SWORD, -27, 0), unit("A1.6", HOP, 0, 0),
          unit("A1.5", SWORD, 27, 0), unit("E1.1", SWORD, -30, 600), unit("E1.2", SWORD, 30, 600)]
    for u in us:
        u["alt"] = alt_at(u["z"])
    st = {"tick": 60, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    logs = []
    t = terrain(T.Tactician(DB, log=logs.append))
    t.phase, t.phase_since, t.plan = "hold", 0, {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.4": "line1", "A1.5": "line1", "A1.6": "line1"}
    t.anchor, t.face, t.front_ref = (0.0, 220.0), (0.0, 520.0), None
    t.init_men, t.notes, t.tick = {u["id"]: u["men"] for u in us}, {}, 60
    t.battle = {"kind": "field", "ai": "defender"}
    real, toggles, contact = "on", [], None
    line = ("A1.4", "A1.6", "A1.5")
    try:
        for k in range(60, 420):
            st["tick"] = k
            res = t.step(st, ex_status={x: "marching to the slot" for x in line})
            for ln in (res[1] if isinstance(res, tuple) else None) or []:
                if ln.startswith("o=A1.6,ability,"):
                    real = "off" if real == "on" else "on"
                    toggles.append((k, real))
            ex = X.Executor()
            ex.set_plan({"intent": "t", "groups": [dict(g) for g in t.last_groups]}, st)
            sl = {}
            for g in ex.groups:
                sl.update(g.get("slots") or {})
            for uid in line:
                u = st["by_id"][uid]
                if uid not in sl:
                    u["moving"] = False
                    continue
                gv = float(DB.get(u["type"])["speed_walk"])
                if uid == "A1.6":
                    up = RAMP[0] <= u["z"] < RAMP[1]
                    v = (0.45 if up else gv * 0.55) if real == "on" else (0.82 if up else gv)
                else:
                    v = gv
                dx, dz = sl[uid][0] - u["x"], sl[uid][1] - u["z"]
                d = math.hypot(dx, dz)
                f = min(1.0, v / d) if d > 0 else 0.0
                u["x"], u["z"], u["moving"] = u["x"] + dx * f, u["z"] + dz * f, d > 0.2
                u["alt"] = alt_at(u["z"])
            for e in ("E1.1", "E1.2"):
                st["by_id"][e]["z"] = max(st["by_id"][e]["z"] - 1.0, 60.0)
                st["by_id"][e]["alt"] = alt_at(st["by_id"][e]["z"])
            if contact is None and st["by_id"]["E1.2"]["z"] - st["by_id"]["A1.6"]["z"] < 30.0:
                contact = real
    finally:
        TR.PH4D_ON, TR.PH4C_ON = True, True
    return toggles, contact, logs


g1, g0 = battle(True), battle(False)
false_on = [x for x in g1[2] if x.startswith("PH4: A1.6 belief corrected to on (speed")]
check("4a switch on: no speed correction to on on the ramp; one PH4d log for the climb names the slope",
      not false_on and sum(x.startswith("PH4d: A1.6 reading ignored (uphill 12 %") for x in g1[2]) == 1,
      (false_on[:2], [x for x in g1[2] if "PH4" in x][:6]))
check("4b switch on: the phalanx is really ON at contact", g1[1] == "on", (g1[0], g1[1]))
check("4c switch off: today's fault (false correction to on, OFF at contact)",
      any(x.startswith("PH4: A1.6 belief corrected to on (speed 0.8") for x in g0[2]) and g0[1] == "off",
      (g0[0], g0[1], [x for x in g0[2] if "PH4" in x][:6]))

# ------------------------------------------------------------------------------- 6. full-step guard: Commander
print("--- 6. full-step guard: real Commander on SceneSim, the block marches up a 12 % ramp")
RAMP6 = (-290.0, -100.0, 0.12)


def alt6(z):
    return 100.0 + RAMP6[2] * (min(max(z, RAMP6[0]), RAMP6[1]) - RAMP6[0])


class RampSim(SC.SceneSim):
    """A1.6 walks 0.82 m/s off and 0.45 m/s on while on the ramp (the session's slope), 1.25 / 0.69 m/s on the flat.
    Every "o=A1.6,ability," line flips the real state; every unit reports its height on the ramp (bridge 4f alt)."""
    real = "on"

    def speed(self, u, run):
        if u.id != "A1.6":
            return SC.SceneSim.speed(self, u, run)
        up = RAMP6[0] <= u.z < RAMP6[1]
        return (0.45 if up else GV * 0.55) if self.real == "on" else (0.82 if up else GV)

    def apply(self, txt):
        for line in txt.splitlines():
            if line.startswith("o=A1.6,ability,"):
                self.real = "off" if self.real == "on" else "on"
                self.toggles.append((self.tick, self.real))
        return SC.SceneSim.apply(self, txt)

    def state_text(self):
        out = []
        for line in SC.SceneSim.state_text(self).splitlines():
            if line.startswith("u="):
                p = line.split(",")
                p[18] = "%.1f" % alt6(float(p[4]))
                line = ",".join(p)
            out.append(line)
        return "\n".join(out) + "\n"


def commander(switch, ticks=260):
    """The real Commander defends (ph4c section 6 scene); PH4c off as in section 4. Returns (toggles before contact,
    (tick, real state) at contact, logs)."""
    TR.PH4D_ON, TR.PH4C_ON = switch, False
    try:
        own = [SC.unit("A1.1", GEN, 0, -330), SC.unit("A1.2", PIKE, -45, -300), SC.unit("A1.3", PIKE, 0, -300),
               SC.unit("A1.6", HOP, 45, -300), SC.unit("A1.4", SWORD, -120, -300), SC.unit("A1.5", SWORD, 120, -300)]
        his = [SC.unit("E1.1", GEN, 0, 330), SC.unit("E1.2", "Rom_Principes", -50, 250),
               SC.unit("E1.3", "Rom_Principes", 50, 250), SC.unit("E1.4", "Rom_Hastati", -150, 250),
               SC.unit("E1.5", "Rom_Hastati", 150, 250)]
        sim = RampSim(own + his)
        sim.toggles = []
        for f in os.listdir(SC.GAME_DIR):
            q = os.path.join(SC.GAME_DIR, f)
            if f != "twai_trace_off.txt" and os.path.isfile(q):
                os.remove(q)
        SC._write_prebattle("AI defender")
        logs = []
        GF.new_battle(SC.DB, logs.append, None)
        cmd = G2.Commander(G2.NoBackend(), SC.DB, SC.GAME_DIR, logs.append, G2.NullDiag())
        cmd.level = "easy"
        terrain(cmd.tac)
        seq, contact = 1000, None
        for _ in range(ticks):
            sim.step()
            lines = cmd.tick(X.parse_state(sim.state_text())) or []
            if lines:
                seq += 1
                sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
            foes = [e for e in sim.live("E") if not e.routing]
            near = min([math.dist(sim.units[b].pos(), e.pos()) for b in ("A1.2", "A1.3", "A1.6") for e in foes]
                       or [999.0])
            if contact is None and near < 40.0:
                contact = (sim.tick, sim.real)
                break
    finally:
        TR.PH4D_ON, TR.PH4C_ON = True, True
    return [x for x in sim.toggles if contact is None or x[0] <= contact[0]], contact, logs


c1, c0 = commander(True), commander(False)
false_on = [x for x in c1[2] if x.startswith("PH4: A1.6 belief corrected to on (speed")]
check("6a switch on: no speed correction to on on the ramp, a PH4d log; the block meets his foot with A1.6 really ON",
      not false_on and any(x.startswith("PH4d: A1.6 reading ignored (uphill") for x in c1[2])
      and c1[1] is not None and c1[1][1] == "on", (false_on[:2], c1[0], c1[1]))
check("6b switch off: today's fault (false correction to on, OFF at contact)",
      any(x.startswith("PH4: A1.6 belief corrected to on (speed 0.8") for x in c0[2]) and c0[1] is not None
      and c0[1][1] == "off", (c0[0], c0[1], [x for x in c0[2] if x.startswith("PH4")][:5]))

# ------------------------------------------------------------------------------------------- 5. switch, safety
print("--- 5. switch and safety")
check("5a PH4D_ON on by default; PH4_ON_K stays 0.70; the slope factor is marked guessed",
      TR.PH4D_ON is True and TR.PH4_ON_K == 0.70 and TR.PH4D_SLOPE_K == 2.0)
try:
    bad = TR._ph4d(T.Tactician(DB, log=lambda s: None), {}, PH.state(T.Tactician(DB, log=lambda s: None)),
                   {"id": "A1.6", "type": "nope", "x": 0, "z": 0}, [], 0.7, GV, "on", 5)
    check("5b broken input inside _evidence is caught by evidence()", False, bad)
except Exception:  # noqa
    tb = T.Tactician(DB, log=lambda s: None)
    TR.evidence(tb, PH.state(tb), {"id": "A1.6"}, {}, [], {"tick": 3, "pa1_field": True}, "dylans_test_2")
    check("5b broken input inside _evidence is caught by evidence()", True)

if fails:
    print("RESULT ph4d: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT ph4d: OK (0 errors)")
