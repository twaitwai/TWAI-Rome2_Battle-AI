"""test_twai_arb3.py - ARB3 (rebuild package 13): melee claim at plan time (twai_meleeclaim.py, switch ARB3_ON).
A foot unit in melee with no may_leave exit holds a melee claim (class 95, src ARB3) in tac._prop; the ARB1 claims are
served from tac._prop too (tac.arb is a view). An emergency (GE1, GE3, FC2, FC3, SU1, SPG1f) takes a held unit only
for a job that keeps it in its melee, or by a may_leave exit. Riders are not claimed. The claim ends with the contact.
Sections: A storage (tac.arb view), B claims and veto, C full step (real Commander over a SceneSim).
Start: python twai_dev\\tests\\test_twai_arb3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

import twai_arbclaim as ACL  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_gangpower as GP  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_meleeclaim as MC  # noqa: E402
import twai_noretreat as NR  # noqa: E402
import twai_propose as PRO  # noqa: E402
import twai_tactics as T  # noqa: E402

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
HAS, PRI, SWORD, CAV = "Rom_Hastati", "Rom_Principes", "Gal_Shortswordsmen", "AOR_9_Campanian_Cav"
EMERG = ("GE1", "GE3", "FC2", "FC3", "SU1", "SPG1f")
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150):
    kind = "cav" if T.is_cav(DB.role_of({"type": typ})) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": False, "width": 30.0, "hidden": False, "under_fire": False,
            "range": None, "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, us, field=True):
    st = {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    if field:
        st["pa1_field"] = True
    return st


class Fat:
    def __init__(self, lv):
        self.lv = lv

    def level(self, uid, default=None):
        return self.lv.get(uid, default)


RATIO = {}
GP.ratio = lambda tac, u, e: RATIO.get(u["id"], 1.5)   # pinned gangpower ratio per own unit (MK1 measure)


class switch:
    def __init__(self, mod, name, value):
        self.mod, self.name, self.value = mod, name, value

    def __enter__(self):
        self.old = getattr(self.mod, self.name)
        setattr(self.mod, self.name, self.value)

    def __exit__(self, *a):
        setattr(self.mod, self.name, self.old)


def tac(logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else (lambda s: None)))
    t.notes = {}
    t.fatigue = Fat({})
    t.hist = {"A1.2": [(90, 160), (100, 160)], "E1.2": [(90, 160), (100, 160)]}
    return t


def run(us, ticks=(100,), prep=None, field=True, ratio=1.03):
    """MC.update at each tick (foes from the scene). Returns (tactician, logs)."""
    RATIO.clear()
    RATIO["A1.2"] = ratio
    logs = []
    t = tac(logs)
    if prep:
        prep(t)
    for k in ticks:
        st = scene(k, [dict(u) for u in us], field)
        foes = [u for u in st["units"] if u["side"] == "E"]
        NR.track(NR._mem(t), [u for u in st["units"] if u["side"] == "A"], foes, k)   # the gate's contact clock
        MC.update(t, st, [], foes)
    return t, logs


A2, E2 = unit("A1.2", HAS, 0, 0), unit("E1.2", SWORD, 0, 6)
A3 = unit("A1.3", PRI, 12, 4)   # principes in contact with E1.2, a non-losing reliever
BACK = {"name": "Guard general GE3 A1.2", "units": ["A1.2"], "task": "move", "to": [0.0, -60.0]}
STAY = {"name": "Guard general GE3 A1.2", "units": ["A1.2"], "task": "attack", "target": "E1.2"}

# ---------------------------------------------------------------- A. storage
print("--- A. storage: ARB1 claims in tac._prop, tac.arb a view")
with switch(MC, "ARB3_ON", False):
    t0 = tac()
    ACL.write(t0, "A1.4", "H2", "line", 100)
    off_reg = type(t0.__dict__.get("arb"))
check("A1 switch off: tac.arb is today's plain dict, no tac._prop", off_reg is dict and "_prop" not in t0.__dict__,
      off_reg)


def grid():
    """may_take answers over holder classes x askers x times (no melee claim)."""
    out = []
    for hold in ("H2", "FA1", "PT1", "GE1", "WF1", "F5"):
        t = tac()
        ACL.write(t, "A1.4", hold, "x", 100)
        for asker in ("H2", "MS1", "GE3", "FC2", "WF1", "F3", "JG1"):
            for now in (100, 104, 112):
                out.append((hold, asker, now, ACL.may_take(t, "A1.4", asker, now)))
    return out


with switch(MC, "ARB3_ON", False):
    g_off = grid()
g_on = grid()
t1 = tac()
c1 = ACL.write(t1, "A1.4", "H2", "line", 100)
check("A2 ARB3 on: the ARB1 claim lives in tac._prop[uid]['claim']['ARB1'], tac.arb is a view of it; may_take "
      "answers over %d holder, asker and time cases equal ARB3 off" % len(g_on),
      g_on == g_off and t1._prop["A1.4"]["claim"]["ARB1"] is c1 and isinstance(t1.arb, MC.ArbView)
      and t1.arb.get("A1.4") is c1 and dict(t1.arb) == {"A1.4": c1}, [x for x, y in zip(g_on, g_off) if x != y][:4])
t2 = tac()
t2.arb = {"A1.5": {"src": "FA1", "cls": "safety", "prio": 60, "why": "x", "since": 99, "until": 108, "seen": 99}}
moved_ok = ACL.claim_of(t2, "A1.5", 100)["src"] == "FA1" and "A1.5" in t2._prop
lg3 = []
t3 = tac(lg3)
t3.arb = "broken"
check("A3 a plain dict in tac.arb is moved into tac._prop on first use; a broken tac.arb stays today's error path "
      "(may_take True, 'ARB1 error')", moved_ok and isinstance(t2.arb, MC.ArbView)
      and ACL.may_take(t3, "A1.5", "H2", 100) is True and any(x.startswith("ARB1 error") for x in lg3), lg3)
t4 = tac()
ACL.write(t4, "A1.4", "H2", "line", 100)
PRO._meta(t4, 100)   # ARB5's first call keeps the claims
PRO._prune(PRO.registry(t4), 100)   # ARB5's per tick prune skips the claim slot
grp = [{"name": "Line 1", "units": ["A1.4", "A1.6"]}]
kept = ACL.claim_of(t4, "A1.4", 100) is not None
ACL.take(t4, grp, "A1.6", {"name": "Pair A1.6", "units": []}, "PR2", "pair", 100)
rel = ACL.release(t4, "A1.4") and ACL.claim_of(t4, "A1.4") is None
gone = ACL.expire(t4, 200) == 1 and "A1.6" not in t4._prop
check("A4 ARB5's first meta call and its prune keep the claims; take, release and expire work through tac._prop "
      "(an empty slot is dropped)", kept and rel and gone and [g["name"] for g in grp] == ["Line 1", "Pair A1.6"],
      (kept, rel, gone, grp))

# ---------------------------------------------------------------- B. claims and veto
print("--- B. claims from may_leave, the emergency veto, life of a claim")
t, lg = run([A2, E2])
c = MC.melee_claim(t, "A1.2", 100)
check("B1 fresh hastati alone in melee (no relief, not much faster, ratio 1.03): melee claim src ARB3, class "
      "melee 95, own end, with E1.2; logged once", c is not None and (c["src"], c["cls"], c["prio"]) == (
          "ARB3", "melee", 95) and c["until"] > 100 and c["with"] == ["E1.2"]
      and sum(x.startswith("ARB3: A1.2 held in melee with E1.2") for x in lg) == 1, (c, lg))
check("B2 GE1, GE3, FC2, FC3, SU1, SPG1f cannot take the held unit (no job given); 'ARB3: ... refused' logged",
      not any(ACL.may_take(t, "A1.2", s, 100) for s in EMERG)
      and any(x.startswith("ARB3: A1.2 held in melee with E1.2 -> GE3 refused") for x in lg), lg[-3:])
with switch(MC, "ARB3_ON", False):
    off_all = all(ACL.may_take(t, "A1.2", s, 100) for s in EMERG)
check("B3 switch off: every emergency takes it as today", off_all)
keep_ok = (ACL.may_take(t, "A1.2", "GE3", 100, job=STAY) and ACL.may_take(t, "A1.2", "FC2", 100, job=("attack", "E1.2"))
           and ACL.may_take(t, "A1.2", "FC2", 100, job={"name": "FC2 A1.2", "task": "move", "to": [3.0, 2.0]}))
check("B4 a job that keeps it in its melee may take it (attack E1.2, a move within NR_LEAVE_M); a job that leaves "
      "may not", keep_ok and not ACL.may_take(t, "A1.2", "GE3", 100, job=BACK))
groups = [{"name": "Line 1", "units": ["A1.2"]}]
r_back = ACL.take(t, groups, "A1.2", dict(BACK), "GE3", "guard", 100)
same = [g["name"] for g in groups] == ["Line 1"]
r_stay = ACL.take(t, groups, "A1.2", dict(STAY), "GE3", "guard", 100)
check("B5 take: an emergency group that leaves is refused (None, groups unchanged); one that attacks the contact "
      "enemy moves the unit", r_back is None and same and r_stay is not None
      and [g["name"] for g in groups] == ["Guard general GE3 A1.2"], groups)
t6, _ = run([A2, E2])   # held, no ARB1 claim (B5 left a GE3 claim on t)
check("B6 exit always takes (WF1, RW1); the other classes are not vetoed (H2, FA1, PT1 as with ARB3 off)",
      MC.melee_claim(t6, "A1.2") is not None and ACL.may_take(t6, "A1.2", "WF1", 100)
      and ACL.may_take(t6, "A1.2", "RW1", 100) and all(ACL.may_take(t6, "A1.2", s, 100) for s in (
          "H2", "FA1", "PT1", "MS1")))
tw, _ = run([A2, E2], prep=lambda x: setattr(x, "withdrawn", {"A1.2"}))
tp, _ = run([A2, E2], prep=lambda x: setattr(x, "pk1_free", {"A1.2"}))
check("B7 may_leave ordered exits (RW1 withdrawn, PK1/PK4 pull back): no claim, every emergency may take",
      MC.melee_claim(tw, "A1.2") is None and MC.melee_claim(tp, "A1.2") is None
      and all(ACL.may_take(tp, "A1.2", s, 100) for s in EMERG))
tr, lr = run([A2, A3, E2], ticks=(95, 98, 100), ratio=0.5)   # losing (ratio 0.5), principes 5 s in contact
tl, _ = run([A2, E2], ratio=0.5)   # losing with no reliever: reason, not safe
check("B8 reason and safe (losing, a non-losing reliever in contact 5 s): no claim; losing alone (no reliever): "
      "claimed", MC.melee_claim(tr, "A1.2") is None and MC.melee_claim(tl, "A1.2") is not None,
      ([x for x in lr if "ARB3" in x], MC.melee_claim(tr, "A1.2")))
tc, _ = run([unit("A1.2", CAV, 0, 0), E2])
check("B9 riders are not claimed (F5T1 owns rider melee)", MC.melee_claim(tc, "A1.2") is None
      and all(ACL.may_take(tc, "A1.2", s, 100) for s in EMERG))
te, le = run([A2, E2], ticks=(100, 101))
far = dict(E2, z=60.0)
st = scene(102, [dict(A2), far])
MC.update(te, st, [], [far])
check("B10 the claim ends with the contact (released at the next tick, logged); the emergency may take again",
      MC.melee_claim(te, "A1.2") is None and any(x.startswith("ARB3: A1.2 melee claim ends (contact over)")
                                                  for x in le) and ACL.may_take(te, "A1.2", "GE3", 102), le)
tt, _ = run([A2, E2])
ttl = MC.melee_claim(tt, "A1.2")["until"]
check("B11 a claim nobody renews runs out after ARB3_TTL_S (CRITIC_1 S3): live at 101, gone at its end %s" % ttl,
      MC.melee_claim(tt, "A1.2", 101) is not None and MC.melee_claim(tt, "A1.2", ttl) is None
      and ACL.may_take(tt, "A1.2", "FC3", ttl) and ttl - 100 == MC.ARB3_TTL_S)
tf, _ = run([A2, E2], field=False)
with switch(MC, "ARB3_ON", False):
    to, lo = run([A2, E2])
check("B12 pa1_field false (siege, streets) and switch off: no claim, no ARB3 line, no tac._prop",
      MC.melee_claim(tf, "A1.2") is None and MC.melee_claim(to, "A1.2") is None
      and not any("ARB3" in x for x in lo) and "_prop" not in to.__dict__ and "_prop" not in tf.__dict__)
lb = []
tb = tac(lb)
MC.update(tb, scene(100, [dict(A2), dict(E2)]), [], [None])
MC.update(tb, scene(101, [dict(A2), dict(E2)]), [], [None])
check("B13 an error never raises: 'ARB3 error' once, no claim", sum(x.startswith("ARB3 error") for x in lb) == 1
      and MC.melee_claim(tb, "A1.2") is None, lb)
src_g = inspect.getsource(__import__("twai_genguard"))
src_t = inspect.getsource(T.Tactician.step)
check("B14 hooks: Tactician.step calls MC.update right after the ARB5 slot (field path, before ABL1); GE3 passes "
      "its guard job to may_take; may_take and take ask MC.veto", src_t.index("PRO.resolve(") < src_t.index(
          "MCL.update(") < src_t.index("ABLL.late(") and 'job=("attack", eid)' in src_g
      and inspect.getsource(ACL.may_take).count("_MC().veto(") == 1 and inspect.getsource(ACL.take).count(
          "_MC().veto(") == 1 and MC.ARB3_ON is True)

# ---------------------------------------------------------------- C. full step
print("--- C. full step: real Commander over a SceneSim, hastati A1.2 alone in melee with E1.2; an injected GE3 "
      "guard job (run after Tactician.step, so after the ARB3 hook) wants A1.2 80 m back every tick")


def g_run(inject):
    u = S.unit
    A = [u("A1.1", "Rom_General", 0, -300), u("A1.2", HAS, 0, -20, men=150)]
    E = [u("E1.1", "Car_General", 0, 320), u("E1.2", SWORD, 0, -14, men=160)]
    sim = S.SceneSim(A + E, {e.id: S.hold(40) for e in E})
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    S._write_prebattle("AI defender")
    logs, sent, seq = [], [], 1000
    GF.new_battle(S.DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), S.DB, S.GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = "easy"
    real = cmd.tac.step

    def step(st, status=None):
        plan, abil = real(st, status)
        if inject and plan and st.get("pa1_field"):
            grp = {"name": "Guard general GE3 A1.2", "units": [], "task": "move", "to": [0.0, -100.0], "run": True}
            if ACL.may_take(cmd.tac, "A1.2", "GE3", st["tick"], log=True):
                ACL.take(cmd.tac, plan["groups"], "A1.2", grp, "GE3", "guard test", st["tick"])
        return plan, abil
    cmd.tac.step = step
    for _ in range(9):
        sim.step()
        st = X.parse_state(sim.state_text())
        lines = cmd.tick(st) or []
        sent += [x for x in lines if x.startswith("o=A1.2,")]
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
    return logs, sent


RATIO.clear()
RATIO["A1.2"] = 1.03
on = g_run(True)
with switch(MC, "ARB3_ON", False):
    off = g_run(True)
    off_plain = g_run(False)
on_plain = g_run(False)


def moved(sent):
    """A move order of A1.2 to a point 70 m or more behind its melee (z -20)."""
    return any(x.startswith("o=A1.2,move,") and float(x.split(",")[3]) <= -90.0 for x in sent)


check("C1 ARB3 on: the GE3 guard job never takes A1.2 out of its melee (no move goes out, it attacks E1.2), "
      "'ARB3: A1.2 held' and '-> GE3 refused' logged", not moved(on[1])
      and any(x.startswith("o=A1.2,attack,E1.2") for x in on[1]) and any(x.startswith("ARB3: A1.2 held in melee") for x in on[0])
      and any("-> GE3 refused" in x for x in on[0]), (on[1], [x for x in on[0] if "A1.2" in x][:8]))
check("C2 control ARB3 off: the GE3 job pulls A1.2 out (ARB7a lets a GE3 job leave without safe), no ARB3 line",
      moved(off[1]) and not any(x.startswith("ARB3") for x in off[0]),
      (off[1], [x for x in off[0] if "A1.2" in x][:8]))
check("C3 without an emergency the sent orders are the same with ARB3 on and off", on_plain[1] == off_plain[1]
      and on_plain[1], (on_plain[1], off_plain[1]))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
