"""test_twai_waf1.py - WAF1: a unit that gets the withdraw first runs about 100 m away from his units, then withdraws
(twai_withdrawaway.py). Owner 21.12. after siege test 20261221_212014: at 21:39:53 ten units got the withdraw at once
and the game's route led them along his shooters. Scene A: positions of that moment (twai_heights_log TR1, tick 797).
Scene B: the whole chain (tactician, executor, commander) with moving units. Start: python test_twai_waf1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import shutil
import tempfile

import twai_exec as X
import twai_general2 as G2
import twai_giveup as GU
import twai_tactics as T
import twai_withdraw as WF
import twai_withdrawaway as WA

GU.GIVEUP_ON = False   # GU1 off: this file checks WAF1 with the hopeless flag only
HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
ARCH, HAST, GEN, JAV = "GAR_Gre_Local_Archers", "Rom_Hastati", "Rom_General", "AOR_10_Sicily_Lucanian_Light_Infantry"


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=70, kind="inf", width=30.0, **kw):
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "men": men,
         "bearing": 0.0 if uid[0] == "A" else 180.0, "routing": False, "moving": False, "visible": True,
         "ammo": 300 if kind == "ranged" else None, "general": uid == "A1.1", "width": width, "hidden": False,
         "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, us):
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "vehicles": {}, "caps": {"withdraw", "rout"}, "pa1_field": True}


def tactician(logs, roles=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = dict(roles or {})
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.caps, t.caps_told = {"withdraw", "rout"}, True
    t.map_bounds = (-500.0, 500.0, -800.0, 300.0)
    return t


# ---------------------------------------------------------------- scene A: the log of 21:39:53 (tick 797, TR1 positions)
LOGPOS = {"A1.1": (374, -451), "A1.7": (156, -347), "A1.8": (142, -415), "A1.9": (122, -424), "A1.10": (149, -314),
          "A1.11": (119, -275), "A1.12": (308, -608), "A1.13": (354, -284), "A1.14": (359, -238)}
FOE = {"E1.2": (14, -403, ARCH, "ranged"), "E1.3": (30, -359, ARCH, "ranged"), "E1.4": (14, -457, HAST, "inf"),
       "E1.6": (29, -357, JAV, "ranged"), "E1.7": (14, -387, HAST, "inf"), "E1.8": (13, -426, HAST, "inf"),
       "E1.17": (28, -379, HAST, "inf"), "E1.19": (42, -418, HAST, "inf"), "E1.20": (50, -361, HAST, "inf")}


def logscene(tick=797):
    us = [unit(k, GEN if k == "A1.1" else HAST, x, z, 70, "cav" if k == "A1.1" else "inf", 35.0 if k != "A1.9" else 60.0)
          for k, (x, z) in LOGPOS.items()]
    us += [unit(k, t, x, z, 120, kd) for k, (x, z, t, kd) in FOE.items()]
    return scene(tick, us)


print("--- A. the away point in the scene of the log")
L = []
tac = tactician(L)
st = logscene()
foes = WA._enemies(st)
sh = WA.shooters(tac, foes)
check("his shooters are known from the unit data (3 or more with a range over 40 m)", len(sh) >= 3, [(e["id"], r) for e, r in sh])
others = []
for uid in ("A1.8", "A1.9", "A1.7", "A1.10", "A1.11"):
    u = st["by_id"][uid]
    q, info = WA.pick(tac, st, u, foes)
    here = (u["x"], u["z"])
    d_here = min(math.hypot(here[0] - e["x"], here[1] - e["z"]) for e, _r in sh)
    d_q = min(math.hypot(q[0] - e["x"], q[1] - e["z"]) for e, _r in sh)
    rng = max(r for _e, r in sh)
    perp = []
    for s in (1, -1):
        # a parallel run: 100 m along his line (the line runs north-south, the unit stands east of it)
        p = (here[0], here[1] + s * WA.WAF1_AWAY_M)
        perp.append(min(math.hypot(p[0] - e["x"], p[1] - e["z"]) for e, _r in sh))
    if uid == "A1.8":
        check("A1.8: the point is %d m away, inside the map, with bearing and nearest enemies in its info" % WA.WAF1_AWAY_M,
              abs(math.hypot(q[0] - here[0], q[1] - here[1]) - 100.0) < 1.0 and -460 <= q[0] <= 460 and -760 <= q[1] <= 260
              and "E1." in info["ids"] and 0 <= info["bearing"] < 360, (q, info))
        check("A1.8: farther from his shooters than the unit (%.0f m, was %.0f m) and than a parallel run (%.0f / %.0f m)" % (
            d_q, d_here, perp[0], perp[1]), d_q > d_here + 40 and d_q > max(perp) + 20, (d_q, d_here, perp))
        check("A1.8: out of reach of his shooters (range %.0f m)" % rng, d_q > rng, (d_q, rng))
    else:
        others.append((uid, d_q > d_here and d_q >= max(perp) - 1.0, (d_q, d_here, perp)))
check("A1.7, A1.9, A1.10, A1.11: farther from his shooters than the unit and than a parallel run", all(o[1] for o in others), others)
q1, _ = WA.pick(tac, st, st["by_id"]["A1.1"], foes)
check("the general: the point is away from all his units (more than now)",
      min(math.hypot(q1[0] - e["x"], q1[1] - e["z"]) for e in foes) > min(math.hypot(374 - e["x"], -451 - e["z"]) for e in foes), q1)
# a unit at the east map edge: no point beyond the map
tac.map_bounds = (-500.0, 500.0, -800.0, 300.0)
st2 = logscene()
st2["by_id"]["A1.13"].update(x=455.0)
q2, _ = WA.pick(tac, st2, st2["by_id"]["A1.13"], WA._enemies(st2))
check("near the map edge the point stays inside the map (margin kept)", q2 is None or q2[0] <= 500 - 40 + 1e-6, q2)


class City:   # stub of the siege city model: wall along x = 0, the city inside (x < 0), he holds it
    walled = True

    @staticmethod
    def wall_dist(x, z):
        return abs(x)

    @staticmethod
    def is_inside(x, z):
        return x < 0


tacs = tactician([])
tacs.city, tacs.siege_att = City(), (lambda: True)
sts = scene(10, [unit("A1.5", HAST, 150, 0), unit("E1.2", ARCH, -30, 160, 100, "ranged"), unit("E1.3", HAST, -30, -160, 100)])
qs, _ = WA.pick(tacs, sts, sts["by_id"]["A1.5"], WA._enemies(sts))
check("siege attack: the point is not nearer to the walls and not inside the city (%.0f, %.0f)" % qs,
      qs[0] >= 150.0 - 1.0 and not City.is_inside(*qs), qs)
sts2 = scene(10, [unit("A1.5", HAST, 60, 0), unit("E1.2", ARCH, 400, 0, 100, "ranged")])   # his only unit stands far east
qs2, _ = WA.pick(tacs, sts2, sts2["by_id"]["A1.5"], WA._enemies(sts2))
check("siege attack: even with his unit on the far side the point stays outside (walls count as his side)",
      not City.is_inside(*qs2) and qs2[0] >= 60.0 - 1.0, qs2)
tacs.logs = []
tacs.log, tacs.elevated = tacs.logs.append, (lambda u: False)
sts3 = scene(10, [unit("A1.6", HAST, -80, 0), unit("E1.2", ARCH, -300, 0, 100, "ranged")])   # A1.6 inside the city
check("siege attack: a unit inside the walls gets no pre-move (the game's way out by the gate), one log line",
      WA.pre(tacs, sts3, sts3["by_id"]["A1.6"], [], "x", {"name": "w", "units": ["A1.6"], "task": "withdraw"}) is None
      and "WAF1: A1.6 is inside or on the walls: withdraw at once" in tacs.logs, tacs.logs)

# ---------------------------------------------------------------- scene B: the whole chain
print("--- B. the chain: tactician, executor, commander (units move)")
T.STARTPLAN_ON, _sp = False, T.STARTPLAN_ON


def chain(ticks, foes_of, speed=8.0, hopeless_at=3, move=True, start=(150.0, 0.0), rout_on=False, on=True, extra=None,
          typ=HAST, kind="inf"):
    """One own foot unit A1.3 at `start`, his units from foes_of(k). Returns (lines per tick, logs, commander, positions)."""
    X.ROUT_ON, WA.WAF1_ON = rout_on, on
    gdir = tempfile.mkdtemp(prefix="twai_waf1_")
    LC = []
    cm = G2.Commander(G2.NoBackend(), DB, gdir, LC.append, G2.NullDiag())
    cm.started, cm.no_claude = True, True
    pos = list(start)
    lines, ps = [], []
    try:
        for k in range(ticks):
            us = [unit("A1.1", GEN, 400, 0, 35, "cav"), unit("A1.3", typ, pos[0], pos[1], 70, kind)] + foes_of(k)
            if extra:
                us += extra(k)
            st = scene(300 + k, us)
            st["by_id"]["A1.3"]["moving"] = False
            if k == 0:
                cm.tick(st)
                cm.tac.map_bounds = (-1000.0, 1000.0, -1000.0, 1000.0)
                cm.tac.set_phase("engage", st) if hasattr(cm.tac, "set_phase") else setattr(cm.tac, "phase", "engage")
            if k == hopeless_at:
                cm.tac.hopeless = True
            out = cm.tick(st)
            mine = [l for l in out if l.startswith("o=A1.3,")]
            lines.append(mine)
            ps.append(tuple(pos))
            for l in mine:
                f = l.split(",")
                if f[1] == "move" and move:
                    cm._tgt = (float(f[2]), float(f[3]))
            tg = getattr(cm, "_tgt", None)
            if move and tg and not any(l.endswith(",withdraw") or l.endswith(",rout") for l in sum(lines, [])):
                d = math.hypot(tg[0] - pos[0], tg[1] - pos[1])
                if d > 0.1:
                    s = min(speed, d)
                    pos[0] += (tg[0] - pos[0]) / d * s
                    pos[1] += (tg[1] - pos[1]) / d * s
    finally:
        shutil.rmtree(gdir, ignore_errors=True)
    return lines, LC, cm, ps


def foes_west(k):   # his archers and hastati 150 m west of the unit, out of contact
    return [unit("E1.2", ARCH, 0, 0, 100, "ranged"), unit("E1.3", HAST, 0, 40, 100), unit("E1.4", HAST, 0, -40, 100)]


lines, LC, cm, ps = chain(40, foes_west)
flat = [(k, l) for k, ls in enumerate(lines) for l in ls]
first = [(k, l) for k, l in flat if k >= 3]
check("the first line after the withdraw call is a run move, not the withdraw (%s)" % (first[:1],),
      bool(first) and first[0][1].startswith("o=A1.3,move,") and first[0][1].endswith(",run"), first[:2])
mv = first[0][1].split(",")
tx, tz = float(mv[2]), float(mv[3])
k_wd = next((k for k, l in flat if l in ("o=A1.3,withdraw", "o=A1.3,rout")), None)
check("the move leads away from his units (east of 150: %.0f, %.0f), 100 m long" % (tx, tz),
      tx > 150.0 + 60.0 and abs(math.hypot(tx - 150.0, tz) - 100.0) < 2.0, (tx, tz))
check("the withdraw line follows within %d m of the point (tick %s), log: the pre-move line and the 'at its point' line"
      % (WA.WAF1_ARRIVE_M, k_wd), k_wd is not None and k_wd > 3
      and math.hypot(ps[k_wd][0] - tx, ps[k_wd][1] - tz) <= WA.WAF1_ARRIVE_M + 1e-6 and any(l.startswith("WAF1: A1.3 moves 100 m away from E1.") and "before it withdraws" in l for l in LC)
      and "WAF1: A1.3 at its point: withdraw" in LC, [l for l in LC if "WAF1" in l])
pre_logs = [l for l in LC if l.startswith("Withdraw: A1.3 is sent off")]
ids_after = [l for k, l in flat if k_wd is not None and k > k_wd]
check("hands_off and the 'sent off' line only with the withdraw line; after it nothing else goes out (WF1 unchanged)",
      len(pre_logs) == 1 and "A1.3" in cm.tac.hands_off and all(l in ("o=A1.3,withdraw", "o=A1.3,rout") for l in ids_after) and all(not l.startswith("o=A1.3,move") for k, l in flat if k_wd is not None and k >= k_wd), flat)
WA.WAF1_ON = True
check("a second call for the same unit gives no second pre-move",
      WA.pre(cm.tac, scene(999, foes_west(0) + [unit("A1.3", HAST, 0, 400)]), unit("A1.3", HAST, 0, 400), [], "x", {"name": "w", "units": ["A1.3"], "task": "withdraw"}) is None)

# a rider (the owner's case: riders in the siege attack): the move first, then the withdraw, no gate in between
lr, LCr, cmr, psr = chain(40, foes_west, typ="Gre_Royal_Cav", kind="cav", speed=14.0)
fr = [(k, l) for k, ls in enumerate(lr) for l in ls if k >= 3]
kr = next((k for k, l in fr if l in ("o=A1.3,withdraw", "o=A1.3,rout")), None)
check("a rider (cav) gets the same: run move first, then the withdraw line, nothing else between",
      fr[0][1].startswith("o=A1.3,move,") and kr is not None and all(l.startswith("o=A1.3,move,") for k, l in fr if k < kr)
      and "A1.3" in cmr.tac.withdrawn, (fr[:4], kr))

# the unit never moves (a point off the map, a blocked way): the withdraw after WAF1_STUCK_S (fix 21.12.)
lines, LC, cm, ps = chain(30, foes_west, move=False)
flat = [(k, l) for k, ls in enumerate(lines) for l in ls]
k_wd = next((k for k, l in flat if l in ("o=A1.3,withdraw", "o=A1.3,rout")), None)
check("stuck: a unit that does not move gets the withdraw %d s after the pre-move (tick %s), with its log line" % (WA.WAF1_STUCK_S, k_wd),
      k_wd == 3 + WA.WAF1_STUCK_S and "WAF1: A1.3 did not move in %d s: withdraw" % WA.WAF1_STUCK_S in LC, (k_wd, [l for l in LC if "WAF1" in l]))

# a slow unit (2 m/s, gains more than WAF1_STUCK_M in WAF1_STUCK_S, not there in WAF1_MAX_S): timeout
lines, LC, cm, ps = chain(70, foes_west, speed=2.0)
flat = [(k, l) for k, ls in enumerate(lines) for l in ls]
k_wd = next((k for k, l in flat if l in ("o=A1.3,withdraw", "o=A1.3,rout")), None)
check("timeout: the withdraw line goes out %d s after the pre-move (tick %s), with its log line" % (WA.WAF1_MAX_S, k_wd),
      k_wd == 3 + WA.WAF1_MAX_S and "WAF1: A1.3 after %d s: withdraw" % WA.WAF1_MAX_S in LC, (k_wd, [l for l in LC if "WAF1" in l]))
k_rout = next((k for k, l in flat if l == "o=A1.3,rout"), None)
check("WF1 forces by the rout line WDF_CHECK_S after the withdraw line, not after the pre-move (%s vs %s)" % (k_rout, k_wd),
      k_wd is not None and k_rout == k_wd + WF.WDF_CHECK_S, (k_wd, k_rout))

# contact at the start: at once
near = lambda k: [unit("E1.2", HAST, 150, 40, 100), unit("E1.3", HAST, 150, -40, 100)]   # 40 m centre, 30 m width: contact
lines, LC, cm, ps = chain(10, near)
flat = [(k, l) for k, ls in enumerate(lines) for l in ls]
check("in contact at the start: the withdraw line at once, no pre-move, log line", [l for k, l in flat if k >= 3][:1] == ["o=A1.3,withdraw"]
      and any(l.startswith("WAF1: A1.3 enemy in contact") for l in LC), (flat[:4], [l for l in LC if "WAF1" in l]))

# contact during the pre-move
late = lambda k: foes_west(k) + ([unit("E1.5", HAST, ps_now[0] + 20, ps_now[1], 100)] if k >= 8 else [])
ps_now = [150.0, 0.0]
lines, LC, cm, ps = chain(14, lambda k: foes_west(k) + ([unit("E1.5", HAST, 150 + 8.0 * (k - 3) + 25, 0, 100)] if k >= 6 else []))
flat = [(k, l) for k, ls in enumerate(lines) for l in ls]
k_wd = next((k for k, l in flat if l in ("o=A1.3,withdraw", "o=A1.3,rout")), None)
check("an enemy comes into contact during the pre-move: the withdraw goes out at once (tick %s), log line" % k_wd,
      k_wd is not None and k_wd <= 9 and any(l.startswith("WAF1: A1.3 enemy in contact") for l in LC), (flat, [l for l in LC if "WAF1" in l]))

# no enemy known (the hook itself: with nothing in sight there is no direction to run from)
tn = tactician([])
LN = []
tn.log = LN.append
un = unit("A1.3", HAST, 0, 0)
check("no enemy in sight: no pre-move, the withdraw at once (and a log line)",
      WA.pre(tn, scene(50, [un]), un, [], "x", {"name": "w", "units": ["A1.3"], "task": "withdraw"}) is None
      and "WAF1: A1.3 no enemy known: withdraw at once" in LN, LN)

# rout variant
lines, LC, cm, ps = chain(40, foes_west, rout_on=True)
flat = [(k, l) for k, ls in enumerate(lines) for l in ls]
check("rout variant (ROUT_ON): the move first, then the rout line", flat and flat[0][1].startswith("o=A1.3,move,")
      and any(l == "o=A1.3,rout" for k, l in flat) and not any(l == "o=A1.3,withdraw" for k, l in flat), flat[:3])

# switch off
lines, LC, cm, ps = chain(10, foes_west, on=False)
flat = [(k, l) for k, ls in enumerate(lines) for l in ls]
check("switch off: the old withdraw tuple at once, no WAF1 line", [l for k, l in flat if k >= 3][:1] == ["o=A1.3,withdraw"]
      and not any("WAF1" in l for l in LC), (flat[:3], [l for l in LC if "WAF1" in l]))

# error guard
orig = WA.pick
WA.pick = lambda *a, **k: (_ for _ in ()).throw(ValueError("boom"))
lines, LC, cm, ps = chain(8, foes_west)
WA.pick = orig
flat = [(k, l) for k, ls in enumerate(lines) for l in ls]
check("an error inside WAF1: the plain withdraw, one error line", [l for k, l in flat if k >= 3][:1] == ["o=A1.3,withdraw"]
      and sum(1 for l in LC if l.startswith("WAF1 error")) == 1, (flat[:3], [l for l in LC if "WAF1" in l]))
T.STARTPLAN_ON = _sp
X.ROUT_ON, WA.WAF1_ON = False, True

print("%d checks, %d FAIL" % (N[0], len(fails)))
print("RESULT waf1: %s" % ("OK (%d checks)" % N[0] if not fails else "FAIL %s" % fails))
raise SystemExit(len(fails))
