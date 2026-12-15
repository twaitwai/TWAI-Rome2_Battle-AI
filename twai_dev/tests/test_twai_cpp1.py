"""test_twai_cpp1.py - CPP1: cavalry ping-pong (twai_ridehold.py, hooks in twai_cavsweep, twai_commit, twai_support).

Checks: A data (switch, start values at the top, CS1 not in ARB7b's ADAPTERS, hooks short); B rules on a stub
Tactician: the CS1 proof lets ARB7b keep a CS1 rider against a lower competitor (off: "job gone", today), CS1's own
stop ends the job at once, a hunt (attack) is never held, an enemy rider within 60 m breaks the hold, no sweep gives
no proof, old last seen spot and wing hysteresis rules, the general on a GEN3 strike gets nothing from CS1 (CMD8 then
lets GEN3 go on) and SU1 starts no general strike, no field step unchanged; C full steps: the real Commander over a
SceneSim (our general and two riders, four foot; the enemy general E1.1 hovers 30 m around the middle of our foot
under spear cover, then hides): CPP1 off reproduces the wing flips and the endless ride ahead, CPP1 on sends fewer
rider orders per 10 s, keeps one wing and lets the riders go 15 s after the last sighting; off equals HEAD's path.
Start: python twai_dev\\tests\\test_twai_cpp1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import collections
import math
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

S.ensure_hashseed()

import twai_cavhold as CH  # noqa: E402
import twai_cavsweep as CSW  # noqa: E402
import twai_cmdroute as CR  # noqa: E402
import twai_commit as CM  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_flankrule as FLR  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_pikefront as PF  # noqa: E402
import twai_propose as PRO  # noqa: E402
import twai_ridehold as CPP  # noqa: E402
import twai_support as SUP  # noqa: E402
import twai_tactics as T  # noqa: E402

DB = S.DB
fails = []
N = [0]
ROY, TAR, CMP, LCV, HAS, PRI, HOP, CAR = ("Gre_Royal_Cav", "Gre_Tarantine_Cav", "AOR_9_Campanian_Cav", "Gre_Light_Cav",
                                          "Rom_Hastati", "Rom_Principes", "Gre_Hoplites", "Car_Infantry")


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)[:500]))
    if not ok:
        fails.append(name)


class setting:
    def __init__(self, pairs):
        self.pairs, self.old = pairs, []

    def __enter__(self):
        for mod, k, v in self.pairs:
            self.old.append((mod, k, getattr(mod, k)))
            setattr(mod, k, v)

    def __exit__(self, *exc):
        for mod, k, v in reversed(self.old):
            setattr(mod, k, v)


OFF = [(CPP, "CPP1_ON", False)]

# ---------------------------------------------------------------- A. data
print("--- A. data")
src = open(CPP.__file__, encoding="utf-8").read()
check("A1 switch CPP1_ON True, start values at the top (seen 15 s, wing 40 m, charge 60 m), log prefix and state named",
      CPP.CPP1_ON is True and src.index("CPP1_ON = True") < src.index("from twai_unitq import mod_get as _mod") and CPP.CPP1_SEEN_S == 15
      and CPP.CPP1_SIDE_M == 40.0 and CPP.CPP1_CHARGE_M == 60.0 and '"CPP1: "' in src and '"_cpp1"' in src)
hooks = {}
for mod in (CSW, CM, SUP):
    s = open(mod.__file__, encoding="utf-8").read()
    hooks[mod.__name__] = sum(1 for ln in s.splitlines() if "CPP." in ln or "twai_ridehold" in ln)
check("A2 hooks stay small (cavsweep, commit, support: at most 10 lines each); CS1 is not in ARB7b's ADAPTERS, so the "
      "ARB1 hold column of CS1 stays (claim_hold 8 -> 8)",
      all(0 < n <= 10 for n in hooks.values()) and "CS1" not in CM.ADAPTERS
      and CM.claim_hold(None, "safety", "CS1", 8) == 8, hooks)


# ---------------------------------------------------------------- B. rules on a stub Tactician
def unit(uid, typ, x, z, men=None, routing=False, general=False):
    kind = "cav" if T.is_cav(DB.role_of({"type": typ})) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": 100 if men is None else men, "routing": routing, "moving": False, "visible": True, "ammo": None,
            "general": general, "width": 30.0, "hidden": False, "under_fire": False, "range": None, "idle": False,
            "ctl": True, "spear": False}


SPEC = {"A1.1": (ROY, 0, -300), "A1.2": (HAS, -40, -200), "A1.3": (HAS, 0, -200), "A1.4": (TAR, -80, -20),
        "E1.5": (LCV, -300, 300), "E1.8": (PRI, 200, 200)}


def scene(tick, spec=SPEC, field=True, **mod):
    us = []
    for k, v in spec.items():
        u = unit(k, *v, general=(k == "A1.1"))
        u.update(mod.get(k) or {})
        us.append(u)
    st = {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    if field:
        st["pa1_field"] = True
    return st


def tactician():
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker", "battle_type": "land_normal"}
    t.init_men, t.notes, t.tick = {}, {}, 1
    return t, logs


def run(t, st, groups):
    for u in st["units"]:
        t.init_men.setdefault(u["id"], u["men"])
    t.tick = st["tick"]
    CM.apply(t, st, groups, t.foes(st))
    return groups


def mv(name, uid, x=-60.0, z=-40.0, task="move", target=None):
    g = {"name": name, "units": [uid], "task": task, "to": [x, z], "shape": "free"}
    if target:
        g["target"] = target
    return g


def owner(gs, uid):
    return next((g["name"] for g in gs if uid in (g.get("units") or ())), None)


def cs1_take(pairs=(), wrote=True, task="move", mod=None, mode="A"):
    """CS1 takes A1.4 at tick 100; at 103 F5 (cycle, lower class) writes it after CS1: the final owner and the logs."""
    with setting(list(pairs)):
        t, logs = tactician()
        g0 = mv("CS1 ahead A1.4", "A1.4", task=task, target="E1.5" if task == "attack" else None)
        t.__dict__["_cs1"] = {"mode": mode, "tick": 100, "u": {"A1.4": ("ahead",)}, "seen": {}}
        CPP.cs1_wrote(t, [g0], 100)
        run(t, scene(100), [g0])
        t.__dict__["_cs1"]["tick"] = 103
        CPP.cs1_wrote(t, [mv("CS1 ahead A1.4", "A1.4")] if wrote else [], 103)
        gs = run(t, scene(103, **(mod or {})), [mv("F5 out A1.4", "A1.4", 50.0, -150.0)])
        return owner(gs, "A1.4"), [x for x in logs if x.startswith(("ARB7b", "CPP1"))]


print("--- B. rules")
on_o, on_l = cs1_take()
off_o, off_l = cs1_take(OFF)
check("B1 CS1 proof: CS1 drove A1.4 this tick, F5 (lower class) took it 3 s after CS1's take: ARB7b keeps it in CS1's "
      "job (10 s, 'CS1 still has it'); CPP1 off: 'job gone', F5 keeps it (today)",
      on_o == "CS1 ahead A1.4" and any("stays with CS1" in x and "of 10 s" in x for x in on_l)
      and off_o == "F5 out A1.4" and not off_l, (on_o, on_l, off_o, off_l))
st_o, st_l = cs1_take(wrote=False)
check("B2 CS1's own stop (the sweep runs but did not drive A1.4 this tick): the job ends at once, F5 takes it",
      st_o == "F5 out A1.4" and any("leaves CS1 ahead A1.4 at once (CS1 ended its job (own stop))" in x for x in st_l),
      (st_o, st_l))
hu_o, hu_l = cs1_take(task="attack")
nm_o, nm_l = cs1_take(mode=None)
check("B3 a CS1 hunt (attack job) is never held (owner rule A5); no sweep (mode None) gives no proof (MX2 path, "
      "job gone): F5 takes it in both", hu_o == "F5 out A1.4" and nm_o == "F5 out A1.4", (hu_o, hu_l, nm_o, nm_l))
ch_o, ch_l = cs1_take(mod={"E1.5": {"x": -80.0, "z": 25.0}})
check("B4 an enemy rider 45 m from the held rider breaks the hold: F5 takes it, one 'CPP1: A1.4 free from its hold' "
      "line", ch_o == "F5 out A1.4" and any(x.startswith("CPP1: A1.4 free from its hold: enemy rider E1.5 45 m")
                                            for x in ch_l), (ch_o, ch_l))
t0, _l0 = tactician()
cs = {"seen": {"E1.1": (10.0, 300.0, 100)}}
check("B5 old last seen spot: a rider in sight gives no stop; seen 15 s ago rides on; seen 16 s ago or never seen: "
      "nobody rides ahead; off: never",
      CPP.stale(t0, cs, [{"id": "E1.1"}], {"E1.1"}, 130) is None and CPP.stale(t0, cs, [], {"E1.1"}, 115) is None
      and CPP.stale(t0, cs, [], {"E1.1"}, 116)[1] == 16 and CPP.stale(t0, {"seen": {}}, [], {"E1.1"}, 116)[1] is None
      and CPP.stale(t0, cs, [], {"E1.2"}, 116) is not None)
with setting(OFF):
    off_stale = CPP.stale(t0, cs, [], {"E1.1"}, 200)
check("B5b CPP1 off: stale() is None (the ride ahead as today)", off_stale is None)
t1, l1 = tactician()
w = [CPP.wing(t1, -1, -20.0, 1), CPP.wing(t1, 1, 30.0, 2), CPP.wing(t1, 1, 41.0, 3), CPP.wing(t1, -1, -10.0, 4)]
with setting(OFF):
    w_off = CPP.wing(t1, 1, 5.0, 5)
check("B6 wing hysteresis: the old wing stays while the last seen spot lies within 40 m beyond the middle on the "
      "other side, it changes beyond; off: the raw side",
      w == [-1, -1, 1, 1] and w_off == 1 and any("keeps its ride-ahead wing" in x for x in l1)
      and any("wing changes" in x for x in l1), (w, w_off, l1))
with setting([(CPP, "CPP1_WING_ON", False)]):
    w_sub = CPP.wing(t1, -1, -5.0, 6)
check("B6b CPP1_WING_ON off (fx1 pin): the raw side, the kept wing only with it on",
      w_sub == -1 and CPP.wing(t1, -1, -5.0, 7) == 1, w_sub)


def gen_case(pairs=()):
    """The general A1.1 with a running GEN3 strike job: CS1's ride check, its cover and CMD8's sweep proof."""
    with setting(list(pairs)):
        t, logs = tactician()
        st = scene(200)
        for u in st["units"]:
            t.init_men.setdefault(u["id"], u["men"])
        t.tick = 200
        t.__dict__["gen3"] = {"job": {"tid": "E1.8", "t0": 195, "seen": 200, "hit": None}}
        m = CSW._mem(t, 200)
        m.update(mode="B", tick=200)
        m["u"]["A1.1"] = ("ahead", "last seen", 0, 0)
        ctx = CH.Ctx(t, st)
        g = st["by_id"]["A1.1"]
        ride = CSW._gen_may_ride(ctx, m, g, {"name": "General", "units": ["A1.1"]}, (0.0, -200.0))
        sweep = CR._sweep(t, "A1.1", 200)
        cover = CSW._cover(ctx, m, g, {"name": "CS1 ahead A1.1", "units": ["A1.1"]})
        return ride, sweep, cover, [x for x in logs if x.startswith("CPP1")]


g_on, g_off = gen_case(), gen_case(OFF)
check("B7 general on a GEN3 strike: CS1 does not ride him and sends no cover move, his CS1 key leaves CMD8's sweep keys "
      "(GEN3 is no longer held for the sweep), one CPP1 line; off: CS1's ride check and cover run as today",
      g_on[0] == (False, "GEN3 strike") and g_on[1] is None and g_on[2] is None
      and any("leaves the general A1.1 to his GEN3 strike on E1.8" in x for x in g_on[3])
      and g_off[0] != (False, "GEN3 strike") and g_off[2] is not None and not g_off[3], (g_on, g_off))


def su1_case(pairs=(), gen3=True):
    with setting(list(pairs)):
        t, logs = tactician()
        st = scene(300)
        for u in st["units"]:
            t.init_men.setdefault(u["id"], u["men"])
        t.tick = 300
        if gen3:
            t.__dict__["gen3"] = {"job": {"tid": "E1.8", "t0": 295, "seen": 300, "hit": None}}
        s = SUP.Support()
        picks = []
        s._gen_pick = lambda *a: picks.append(a[2]["id"]) or None
        s.general(t, st, st["by_id"]["A1.1"], t.foes(st))
        return picks, [x for x in logs if x.startswith("CPP1")]


su_on, su_off, su_free = su1_case(), su1_case(OFF), su1_case(gen3=False)
check("B8 SU1 starts no general strike while his GEN3 strike runs (no pick, one CPP1 line); off or no GEN3 job: SU1 "
      "picks as today", su_on[0] == [] and any("SU1 starts no general strike" in x for x in su_on[1])
      and su_off[0] == ["A1.1"] and su_free[0] == ["A1.1"], (su_on, su_off, su_free))
t2, l2 = tactician()
g_nf = [mv("CS1 ahead A1.4", "A1.4")]
t2.__dict__["_cs1"] = {"mode": "A", "tick": 100, "u": {}, "seen": {}}
CPP.cs1_wrote(t2, g_nf, 100)
PRO.resolve(t2, scene(100, field=False), g_nf, [])
t2.__dict__["_cs1"]["tick"] = 103
CPP.cs1_wrote(t2, [mv("CS1 ahead A1.4", "A1.4")], 103)
g_nf2 = [mv("F5 out A1.4", "A1.4", 50.0, -150.0)]
PRO.resolve(t2, scene(103, field=False), g_nf2, [])
check("B9 no field step (pa1_field false): the resolver slot and so the CS1 proof do not run, F5 keeps the rider",
      owner(g_nf2, "A1.4") == "F5 out A1.4" and not [x for x in l2 if x.startswith(("ARB7b", "CPP1"))], l2)

# ---------------------------------------------------------------- C. full Commander steps over a SceneSim
print("--- C. full Commander steps over a SceneSim")
RIDERS = ("A1.1", "A1.4", "A1.5")
HIDE, TICKS = 80, 150


def commander():
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    del FLR._LINES[:]
    del PF._LINES[:]
    PF._SAID.clear()
    logs = []
    GF.new_battle(DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), DB, S.GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = "easy"
    return cmd, logs


def hover(t0, z, amp=30.0, period=12):
    """E1.1 runs 30 m left and right of the middle of our foot behind his spears; from t0 on it hides and stands."""
    def s(sim, e):
        if sim.tick >= t0:
            e.hidden = True
            e.order = ("halt", None)
            return True
        foot = [u for u in sim.live("A") if u.kind != "cav"]
        mx = sum(u.x for u in foot) / len(foot) if foot else 0.0
        e.order = ("move", mx + (amp if (sim.tick // period) % 2 == 0 else -amp), z, True, None)
        return True
    return s


def sim_scene():
    A = [S.unit("A1.1", ROY, 0, -220), S.unit("A1.2", HOP, -60, -100), S.unit("A1.3", HOP, 0, -100),
         S.unit("A1.6", HOP, 60, -100), S.unit("A1.7", CAR, 0, -150), S.unit("A1.4", TAR, 160, -130),
         S.unit("A1.5", CMP, -160, -130)]
    E = [S.unit("E1.1", "Rom_General", 0, 290, men=40), S.unit("E1.2", HAS, -60, 250), S.unit("E1.3", PRI, 0, 250),
         S.unit("E1.4", HAS, 60, 250), S.unit("E1.5", PRI, 120, 250)]
    sc = {e.id: S.hold(40) for e in E[1:]}
    sc["E1.1"] = hover(HIDE, 290)
    sim = S.SceneSim(A + E, sc)
    sim.units["A1.1"].general = True
    return sim


def full(pairs=()):
    out = []
    with setting(list(pairs)):
        sim = sim_scene()
        S._write_prebattle("AI defender")
        cmd, logs = commander()
        seq = 1000
        for _k in range(TICKS):
            n0 = len(logs)
            sim.step()
            st = X.parse_state(sim.state_text())
            lines = cmd.tick(st) or []
            if lines:
                seq += 1
                sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
            gs = getattr(cmd.tac, "last_groups", None) or []
            foot = [u for u in st["units"] if u["side"] == "A" and u["kind"] != "cav"]
            mx = sum(u["x"] for u in foot) / len(foot) if foot else 0.0
            out.append({"tick": st["tick"], "mx": mx, "lines": list(lines),
                        "g": {u: next((g for g in gs if u in (g.get("units") or ())), None) for u in RIDERS},
                        "log": logs[n0:]})
        cmd.close()
    return out, logs


def rider_lines(r):
    return [(x["tick"], ln) for x in r for ln in x["lines"] if ln[2:].split(",")[0] in RIDERS]


def per10(r):
    c = collections.Counter((t // 10, ln[2:].split(",")[0]) for t, ln in rider_lines(r))
    return sum(1 for v in c.values() if v >= 3), max(c.values()) if c else 0


def flips(r):
    """Wing changes of the CS1 ride-ahead points of A1.4 and A1.5 (left or right of the middle of our foot)."""
    n = 0
    for uid in ("A1.4", "A1.5"):
        last = None
        for x in r:
            g = x["g"].get(uid)
            if g and str(g.get("name") or "") == "CS1 ahead " + uid and g.get("to"):
                side = 1 if g["to"][0] >= x["mx"] else -1
                n += 1 if last is not None and side != last else 0
                last = side
    return n


def ahead_after(r, t):
    return sum(1 for x in r if x["tick"] >= t for uid in RIDERS
               if str((x["g"].get(uid) or {}).get("name") or "").startswith("CS1 ahead"))


def stable(logs):
    return [x for x in logs if not x.startswith(("ARB0c", "ARB5 go-live", "CLT1: "))]


cx, _cl = commander()
cx.ex.last["A1.1"] = ("move", 220.0, 75.0, "run", 6.0)
small = cx.ex.changed("A1.1", ("move", 240.0, 85.0, "run", 6.0), None, 10)
big = cx.ex.changed("A1.1", ("move", 255.0, -70.0, "run", 6.0), None, 10)
cx.close()
check("B10 the existing executor filter (not built twice): a move 22 m from the last sent one with the same gait and "
      "facing is not sent again (RESEND_MOVE %d m), a 145 m jump is" % X.RESEND_MOVE,
      X.RESEND_MOVE == 25.0 and small is False and big is True, (small, big))
on_r, on_logs = full()
off_r, off_logs = full(OFF)
noop = [(CPP, "cs1_wrote", lambda *a: None), (CPP, "adapter", lambda o: None), (CPP, "charged", lambda *a: None),
        (CPP, "stale", lambda *a: None), (CPP, "wing", lambda tac, side, v, now=None: side),
        (CPP, "cs1_leaves_gen", lambda *a: False), (CPP, "su1_blocked", lambda *a: False)]
noop_r, noop_logs = full(noop)
lo, ln = rider_lines(off_r), rider_lines(on_r)
(wo, mo), (wn, mn) = per10(off_r), per10(on_r)
fo, fn = flips(off_r), flips(on_r)
late = HIDE + CPP.CPP1_SEEN_S + 3
check("C1 off reproduces the ping-pong: the ride-ahead wing of A1.4 and A1.5 flips at least twice while E1.1 hovers "
      "and the riders still ride ahead for the hidden E1.1 at the end (%d rider lines, %d windows with 3+ in 10 s)"
      % (len(lo), wo), fo >= 2 and ahead_after(off_r, late) > 0, (fo, ahead_after(off_r, late)))
check("C2 on: fewer rider orders, fewer 10 s windows with 3 or more orders per rider than off (%d vs %d lines, "
      "%d vs %d windows, max %d vs %d)" % (len(ln), len(lo), wn, wo, mn, mo),
      len(ln) < len(lo) and wn < wo and mn <= mo, (len(ln), len(lo), wn, wo))
check("C3 on: the ride-ahead wing stays while E1.1 hovers within 40 m of the middle (%d vs %d flips), the keep is "
      "logged" % (fn, fo), fn < fo and fn <= 1 and any("CPP1: CS1 keeps its ride-ahead wing" in x for x in on_logs),
      (fn, fo))
check("C4 on: %d s after the last sighting nobody rides ahead (no CS1 ahead group from tick %d), one 'rides nobody "
      "ahead' line names E1.1; off: CS1 ahead groups go on" % (CPP.CPP1_SEEN_S, late),
      ahead_after(on_r, late) == 0 and ahead_after(off_r, late) > 0
      and sum(1 for x in on_logs if x.startswith("CPP1: CS1 rides nobody ahead: enemy riders E1.1 last seen")) == 1,
      (ahead_after(on_r, late), [x for x in on_logs if "rides nobody" in x]))
vis_on = sum(1 for x in on_r if x["tick"] < HIDE for u in ("A1.4", "A1.5")
             if str((x["g"].get(u) or {}).get("name") or "").startswith("CS1 "))
vis_off = sum(1 for x in off_r if x["tick"] < HIDE for u in ("A1.4", "A1.5")
              if str((x["g"].get(u) or {}).get("name") or "").startswith("CS1 "))
early = [x["tick"] for x in on_r for ln in x["log"] if ln.startswith("CPP1: CS1 rides nobody ahead")]
check("C5 on: while E1.1 is in sight under spear cover the old-spot rule never fires (first 'rides nobody ahead' "
      "not before the hide tick + 15 s) and the sweep still drives the riders in most ticks (CS1 rider ticks %d vs %d "
      "off; MC1 cover takes A1.4 in a few other ticks)" % (vis_on, vis_off),
      early and min(early) >= HIDE + CPP.CPP1_SEEN_S and vis_off > 0 and vis_on >= 0.8 * vis_off,
      (early, vis_on, vis_off))
a0 = lambda logs: sum(1 for x in logs if x.startswith("ARB0b: A1.") and x.split()[1] in RIDERS)  # noqa: E731
check("C6 on: ARB0b churn lines of the riders not higher than off (%d vs %d)" % (a0(on_logs), a0(off_logs)),
      a0(on_logs) <= a0(off_logs))
check("C7 switch off gives today's orders: CPP1_ON False sends the same lines and logs as a run with every CPP1 hook "
      "neutral (HEAD's path), and logs no CPP1 line",
      [x["lines"] for x in off_r] == [x["lines"] for x in noop_r] and stable(off_logs) == stable(noop_logs)
      and not any(x.startswith("CPP1") for x in off_logs))
bad = [x for x in on_logs + off_logs if "error" in x and x.split(":")[0] in ("CPP1", "CS1", "ARB7b", "SU1")]
check("C8 no error line of CPP1, CS1, ARB7b or SU1 in any run", not bad, bad)

# fix 05.12. (review): the CS1 stay line during a GEN3 strike is logged once, not every step
import twai_cavsweep as CSWS  # noqa: E402


class _SpamTac:
    def __init__(self):
        self.lines, self.gen3 = [], {"job": {"tid": "E1.8"}}

    def log(self, s):
        self.lines.append(s)


_st, _m = _SpamTac(), {"u": {"A1.1": ("hunt", "E1.2", False)}}
for _t in range(5):
    if CPP.cs1_leaves_gen(_st, _m, "A1.1", _t):
        CSWS._say(_st, _m, "A1.1", ("stay", "GEN3 strike"), "CS1: general A1.1 does not ride (GEN3 strike)")
check("C9 a GEN3 strike over 5 steps: 'does not ride (GEN3 strike)' logged once, the CS1 key is no CMD8 key",
      sum("does not ride" in x for x in _st.lines) == 1 and _m["u"]["A1.1"][0] not in ("hunt", "ahead", "cover", "strike"),
      (_st.lines, _m["u"]))

print("RESULT cpp1: %s (%d checks, %d errors)" % ("OK" if not fails else "FAILED", N[0], len(fails)))
raise SystemExit(len(fails))
