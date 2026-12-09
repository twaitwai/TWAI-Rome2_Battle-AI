"""test_twai_ph4c.py - PH4c: phalanx speed evidence only from a unit that walks freely to a fixed point
(twai_phaltruth.paced, switch PH4C_ON). Owner game test 20261205_130221: A1.6 (AOR_9_Campanian_Hoplites, walk
1.25 m/s) started on, was toggled off for a 215 m march, then walked 0.85 m/s behind the PKW2 block that held its depth
for it; k 0.68 corrected the belief to on, the next two toggles left the phalanx off at the melee with the Principes.
Sections: 1 `paced` on synthetic windows, 2 PKW2 membership freshness, 3 evidence through twai_phalanx.unit,
4 Tactician.step guard (PKW2 block, a simulated real phalanx flipped by every toggle line), 6 full-step guard
(real Commander on SceneSim, the same real phalanx).
Start: python twai_dev\\tests\\test_twai_ph4c.py"""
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

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
PIKE, HOP, SWORD, GEN = "Gre_Bronze_Shield_Pike", "AOR_9_Campanian_Hoplites", "Gal_Shortswordsmen", "Rom_General"
KEY = "dylans_test_2"
GV = float(DB.get(HOP)["speed_walk"])   # 1.25 m/s
BLOCK = ("A1.3", "A1.2", "A1.6")
TR.slowed = lambda tac, u, w, gv: (gv, "flat")   # PH4d pin: these scenes are flat open ground (no alt, no map)
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=25.0):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": width, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def win(v, n=10, slot=lambda k: (0.0, 50.0), pk=lambda k: None, step=lambda k: None):
    """Samples of _evidence: the unit walks +z at v m/s for n ticks (step(k) may override the position)."""
    out = []
    for k in range(n):
        x, z = step(k) or (0.0, v * k)
        out.append((100 + k, x, z, True, True, ("move",), False, slot(k), pk(k)))
    return out


# ------------------------------------------------------------------------------------------------ 1. paced windows
print("--- 1. paced: only a free walk to a fixed point counts")
check("1a free walk at 0.69 m/s to a fixed point 50 m ahead: counts", TR.paced(win(0.69), GV) is None,
      TR.paced(win(0.69), GV))
r = TR.paced(win(0.85, pk=lambda k: (100 + k, 8.0 + 0.85 * k, True)), GV)
check("1b PKW2 block held its march in the window (session 13:06:42 to 13:07:14): no evidence",
      r == "the phalanx block held its march", r)
r = TR.paced(win(0.85, slot=lambda k: (0.0, 8.0 + 0.85 * k), pk=lambda k: (100 + k, 8.0 + 0.85 * k, False)), GV)
check("1c PKW2 depth marching 0.85 m/s (the slot moves with the unit): no evidence",
      r is not None and r.startswith("the phalanx block marched 0.85"), r)
r = TR.paced(win(0.69, slot=lambda k: (0.0, 8.0 + 0.69 * k)), GV)
check("1d slot moving 0.69 m/s, no PKW2 data: no evidence",
      r is not None and r.startswith("its slot moved 0.69"), r)
r = TR.paced(win(0.85, slot=lambda k: (0.0, 30.0 + 1.25 * k)), GV)
check("1e slot moving at the walk (1.25 m/s, Commander run: re-sent slot, unit 0.85 m/s): only a fixed point counts",
      r is not None and r.startswith("its slot moved 1.25"), r)
r = TR.paced(win(0.69, step=lambda k: (0.0, 0.69 * min(k, 4) + 0.69 * max(0, k - 6))), GV)
check("1f a stop of two ticks in the window: no evidence", r == "it stopped", r)
r = TR.paced(win(0.69, step=lambda k: (0.0, 0.69 * k) if k < 7 else (0.69 * (k - 6), 0.69 * 6)), GV)
check("1g a turn in the window: no evidence", r == "it turned", r)
r = TR.paced(win(0.69, slot=lambda k: (60.0, 0.0)), GV)
check("1h walked away from its fixed point: no evidence", r == "it did not walk to its point", r)
check("1i samples without the PH4c fields (old history): no evidence",
      TR.paced([p[:7] for p in win(0.69)], GV) == "no order point")

# ------------------------------------------------------------------------------------- 2. PKW2 membership, fresh
print("--- 2. PKW2 membership only while fresh")
t = T.Tactician(DB, log=lambda s: None)
t._pkw2 = {"d": 40.0, "t": 200, "hold": 195, "stuck": set(), "said": None, "obs": {}, "wl": {"A1.6": {199: True, 200: True}}}
ok_now = TR._pkw2_info(t, "A1.6", 201) == (200, 40.0, True)
stale = TR._pkw2_info(t, "A1.6", 260) is None
other = TR._pkw2_info(t, "A1.3", 201) is None
t._pkw2 = None
none_ok = TR._pkw2_info(t, "A1.6", 201) is None
check("2a member observed this step: (tick, depth, holds); an old block state, a non-member, no block: None",
      ok_now and stale and other and none_ok, (ok_now, stale, other, none_ok))


# ---------------------------------------------------------------------- 3. evidence through twai_phalanx.unit
print("--- 3. evidence through twai_phalanx.unit (no bridge reading)")


def walk(v, slot_v=0.0, pkw2=None, switch=True, field=True, ticks=24, wing=False):
    """A1.6 (hoplite, start off as attacker) walks +z at v m/s to its slot (moving slot_v m/s); pkw2(tick) sets a
    PKW2 block state. Returns (belief, toggles, logs)."""
    TR.PH4C_ON = switch
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = "advance", 0, {"intent": "x", "posture": "attack"}, {}
    t.anchor, t.face, t.front_ref, t.notes = (0.0, 0.0), (0.0, 300.0), None, {}
    t.battle = {"kind": "field", "ai": "attacker"}
    out = []
    try:
        for tick in range(200, 200 + ticks):
            u = unit("A1.6", HOP, 42.0 if wing else 0.0, v * (tick - 200))
            u["moving"] = True
            st = {"tick": tick, "units": [u, unit("E1.2", SWORD, 0, 400)], "buildings": {}, "caps": None,
                  "pa1_field": field}
            st["by_id"] = {x["id"]: x for x in st["units"]}
            g = {"name": "Line 1", "units": ["A1.3", "A1.6"] if wing else ["A1.6"], "task": "move",
                 "to": [0.0, (20.0 if wing else 60.0) + slot_v * (tick - 200)], "run": False}
            t.last_groups, t.ex_status = [g], {"A1.6": "marching to the slot"}
            t.siege_motion.update(st)
            if pkw2:
                t._pkw2 = pkw2(tick)
            PH.unit(t, u, {}, set(DB.get(HOP).get("active_abilities") or []), t.foes(st), st, out)
    finally:
        TR.PH4C_ON = True
    return PH.state(t).belief.get("A1.6"), out, logs


def corrected(r):
    return any(x.startswith("PH4: A1.6 belief corrected to on (speed") for x in r[2])


ra = walk(0.69)
check("3a free walk 0.69 m/s to a fixed point: corrected to on, no toggle (PH4 unchanged)",
      ra[0] == "on" and ra[1] == [] and corrected(ra), ra)
rb, rb0 = walk(0.85, slot_v=0.85), walk(0.85, slot_v=0.85, switch=False)
check("3b slot moving with the unit at 0.85 m/s: no correction, one PH4c log; switch off: corrected as today",
      rb[0] == "off" and not corrected(rb) and sum(x.startswith("PH4c: A1.6") for x in rb[2]) == 1
      and rb0[0] == "on" and corrected(rb0), (rb, rb0[0]))


def held(tick):
    return {"d": 8.0 + 0.85 * (tick - 200), "t": tick, "hold": 201, "stuck": set(), "said": None, "obs": {},
            "wl": {"A1.6": {tick: True}}}


rc, rc0 = walk(0.85, pkw2=held), walk(0.85, pkw2=held, switch=False)
check("3c PKW2 member while the block holds for it, slot fixed: no correction; switch off: corrected as today",
      rc[0] == "off" and not corrected(rc) and any("the phalanx block held its march" in x for x in rc[2])
      and rc0[0] == "on" and corrected(rc0), (rc, rc0[0]))
re_ = walk(0.69, wing=True)
check("3e wing member of a two-unit line group without positions (its point is the line centre 42 m aside): "
      "a straight free walk at 0.69 m/s is still corrected to on", re_[0] == "on" and corrected(re_), re_)
rd = walk(0.85, slot_v=0.85, field=False)
check("3d not a field tick (pa1_field false): unchanged, corrected as today", rd[0] == "on" and corrected(rd), rd)

# ------------------------------------------------------------------------------------------- 4. full-step guard
print("--- 4. full-step guard: start on, off for the march, block-paced slow walk, on at 150 m")


def battle(switch):
    """Real Tactician.step each tick; PKW2 block A1.3, A1.2 (pikes) and A1.6 (hoplites) march about 220 m; his foot
    walks in at 1 m/s. A1.6 really walks 0.55 x walk with the phalanx on and 0.85 m/s with it off (the session's
    slow walk behind the block). Every toggle line flips the real state. Returns (toggles, real at contact, logs)."""
    TR.PH4C_ON = switch
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.3", PIKE, -27, 0), unit("A1.2", PIKE, 0, 0), unit("A1.6", HOP, 27, 0),
          unit("E1.1", SWORD, -30, 600), unit("E1.2", SWORD, 30, 600)]
    st = {"tick": 60, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan = "hold", 0, {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1"}
    t.anchor, t.face, t.front_ref = (0.0, 220.0), (0.0, 520.0), None
    t.init_men, t.notes, t.tick = {u["id"]: u["men"] for u in us}, {}, 60
    t.battle = {"kind": "field", "ai": "defender"}
    real, toggles, contact = "on", [], None
    try:
        for k in range(60, 420):
            st["tick"] = k
            res = t.step(st, ex_status={x: "marching to the slot" for x in BLOCK})
            for line in (res[1] if isinstance(res, tuple) else None) or []:
                if line.startswith("o=A1.6,ability,"):
                    real = "off" if real == "on" else "on"
                    toggles.append((k, real))
            ex = X.Executor()
            ex.set_plan({"intent": "t", "groups": [dict(g) for g in t.last_groups]}, st)
            sl = {}
            for g in ex.groups:
                sl.update(g.get("slots") or {})
            for uid in BLOCK:
                u = st["by_id"][uid]
                if uid not in sl:
                    u["moving"] = False
                    continue
                gv = float(DB.get(u["type"])["speed_walk"])
                v = (gv * 0.55 if real == "on" else 0.85) if uid == "A1.6" else gv
                dx, dz = sl[uid][0] - u["x"], sl[uid][1] - u["z"]
                d = math.hypot(dx, dz)
                f = min(1.0, v / d) if d > 0 else 0.0
                u["x"], u["z"], u["moving"] = u["x"] + dx * f, u["z"] + dz * f, d > 0.2
            for e in ("E1.1", "E1.2"):
                st["by_id"][e]["z"] = max(st["by_id"][e]["z"] - 1.0, 60.0)
            if contact is None and st["by_id"]["E1.2"]["z"] - st["by_id"]["A1.6"]["z"] < 30.0:
                contact = real
    finally:
        TR.PH4C_ON = True
    return toggles, contact, logs


g1, g0 = battle(True), battle(False)
false_on = [x for x in g1[2] if x.startswith("PH4: A1.6 belief corrected to on (speed")]
check("4a switch on: no speed correction to on while the block paces A1.6", not false_on, false_on[:3])
check("4b switch on: two toggles, off for the march and on at about 150 m",
      len(g1[0]) == 2 and g1[0][0][1] == "off" and g1[0][1][1] == "on"
      and any(x.startswith("Phalanx: A1.6 on (phalanx block") for x in g1[2]), g1[0])
check("4c switch on: the phalanx is really ON at contact", g1[1] == "on", g1[1])
check("4d switch off: today's behaviour reproduces the session (false correction, more toggles, OFF at contact)",
      g0[1] == "off" and len(g0[0]) > 2
      and any(x.startswith("PH4: A1.6 belief corrected to on (speed 0.85") for x in g0[2]), (g0[0], g0[1]))

# ------------------------------------------------------------------------------------------- 5. switch, safety
print("--- 5. switch and safety")
check("5a PH4C_ON on by default; PH4_ON_K stays 0.70 (DeI x0.55 reads 0.55, margin 0.15)",
      TR.PH4C_ON is True and TR.PH4_ON_K == 0.70 and PH.key_info(DB, KEY)[1] == 0.55, PH.key_info(DB, KEY))
try:
    bad = [TR.paced([], GV) == "no order point", TR._slot(None, "A1.6") is None, TR._pkw2_info(object(), "A1.6", 5) is None]
    check("5b broken input never raises", all(bad), bad)
except Exception as e:  # noqa
    check("5b broken input never raises", False, e)


# ------------------------------------------------------------------------------- 6. full-step guard: Commander
print("--- 6. full-step guard: real Commander on SceneSim (engine only), pikes A1.2, A1.3 and hoplites A1.6")


class PhalSim(SC.SceneSim):
    """A1.6 walks 0.55 x walk with the real phalanx on. Off: 0.85 m/s for PACE ticks after its order point moved
    (the session's slow walk to a slot that moves with the block), else its free walk 1.25 m/s. Every
    "o=A1.6,ability," line flips the real state."""
    PACE = 8
    real, moved, last = "on", -99, None

    def speed(self, u, run):
        if u.id != "A1.6":
            return SC.SceneSim.speed(self, u, run)
        if self.real == "on":
            return GV * 0.55
        return 0.85 if self.tick - self.moved <= self.PACE else GV

    def go(self, u, p, run):
        if u.id == "A1.6":
            if self.last is None or math.dist(self.last, p) > 0.5:
                self.moved = self.tick
            self.last = p
        return SC.SceneSim.go(self, u, p, run)

    def apply(self, txt):
        for line in txt.splitlines():
            if line.startswith("o=A1.6,ability,"):
                self.real = "off" if self.real == "on" else "on"
                self.toggles.append((self.tick, self.real))
        return SC.SceneSim.apply(self, txt)


def commander(switch, ticks=260):
    """The real Commander defends; his Principes and Hastati walk in and meet the block at about t=200. Returns
    (toggles before contact, real state at contact, logs)."""
    TR.PH4C_ON = switch
    try:
        own = [SC.unit("A1.1", GEN, 0, -330), SC.unit("A1.2", PIKE, -45, -300), SC.unit("A1.3", PIKE, 0, -300),
               SC.unit("A1.6", HOP, 45, -300), SC.unit("A1.4", SWORD, -120, -300), SC.unit("A1.5", SWORD, 120, -300)]
        his = [SC.unit("E1.1", GEN, 0, 330), SC.unit("E1.2", "Rom_Principes", -50, 250),
               SC.unit("E1.3", "Rom_Principes", 50, 250), SC.unit("E1.4", "Rom_Hastati", -150, 250),
               SC.unit("E1.5", "Rom_Hastati", 150, 250)]
        sim = PhalSim(own + his)
        sim.toggles = []
        for f in os.listdir(SC.GAME_DIR):
            p = os.path.join(SC.GAME_DIR, f)
            if f != "twai_trace_off.txt" and os.path.isfile(p):
                os.remove(p)
        SC._write_prebattle("AI defender")
        logs = []
        GF.new_battle(SC.DB, logs.append, None)
        cmd = G2.Commander(G2.NoBackend(), SC.DB, SC.GAME_DIR, logs.append, G2.NullDiag())
        cmd.level = "easy"
        seq, contact = 1000, None
        for _ in range(ticks):
            sim.step()
            lines = cmd.tick(X.parse_state(sim.state_text())) or []
            if lines:
                seq += 1
                sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
            foes = [e for e in sim.live("E") if not e.routing]
            near = min([math.dist(sim.units[b].pos(), e.pos()) for b in BLOCK for e in foes] or [999.0])
            if contact is None and near < 40.0:
                contact = (sim.tick, sim.real)
                break
    finally:
        TR.PH4C_ON = True
    return [x for x in sim.toggles if contact is None or x[0] <= contact[0]], contact, logs


c1, c0 = commander(True), commander(False)
false_on = [x for x in c1[2] if x.startswith("PH4: A1.6 belief corrected to on (speed")]
check("6a switch on: no speed correction to on before the melee; two toggles (off for the march, on near 150 m)",
      not false_on and [x[1] for x in c1[0]] == ["off", "on"], (false_on[:2], c1[0]))
check("6b switch on: the block meets his foot and A1.6's phalanx is really ON", c1[1] is not None and c1[1][1] == "on",
      c1[1])
check("6c switch off: today's behaviour shows the fault (false corrections to on, a toggle storm before the melee)",
      any(x.startswith("PH4: A1.6 belief corrected to on (speed 0.8") for x in c0[2]) and len(c0[0]) > 4,
      (c0[0], c0[1]))

if fails:
    print("RESULT ph4c: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT ph4c: OK (0 errors)")
