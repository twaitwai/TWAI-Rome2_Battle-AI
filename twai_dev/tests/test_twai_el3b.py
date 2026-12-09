"""test_twai_el3b.py - EL3b: an elephant does not re-charge a target it left without backup (twai_elescort.held,
hooks in twai_elshock pick and bump). Game test 20261206_000910 battle 1: A1.9 charged bound E1.4, met free E1.6 on the
way, fought it 10 s without backup, left, charged E1.4 again and met E1.6 again (6 times). Synthetic scenes through
Tactician.step as test_twai_el4.py; section 5 is the full-step guard (real Commander, easy, over a SceneSim with
pinned positions, control run with the switch off). Start: python twai_dev\\tests\\test_twai_el3b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import
import twai_elescort as E3  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_giveup as GU  # noqa: E402
GU.GIVEUP_ON = False   # as test_twai_el2: no GU1 profiles in these small scenes

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
COUNT = [0]

ELE = "MERC_Syri_Mercenary_Elephants_Start"
TYP = {"gen": ("Rom_General", "cav"), "cit": ("GAR_Gre_Armed_Citizens", "inf"), "ele": (ELE, "ranged")}


def check(name, ok, info=""):
    COUNT[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=70, routing=False):
    t, kind = TYP[typ]
    return {"id": uid, "side": uid[0], "type": t, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": routing, "moving": False,
            "visible": True, "ammo": 400 if kind == "ranged" else None, "general": uid == "A1.1", "width": 20.0,
            "hidden": False, "under_fire": False, "range": 180.0 if typ == "ele" else None, "idle": False,
            "ctl": True, "spear": False}


def scene(tick, units):
    return {"tick": tick, "phase": "battle", "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {},
            "vehicles": {}, "caps": {"withdraw", "rout"}}


ROLES = {"A1.1": "general", "A1.7": "line2", "A1.6": "line2", "A1.5": "line2", "A1.8": "line1",
         "A1.9": "hammer_right"}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)      # we look towards +z
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = dict(ROLES)
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.caps, t.caps_told = {"withdraw", "rout"}, True
    return t


def grp(t, uid="A1.9"):
    return next((g for g in t.last_groups if uid in g["units"]), None)


GEN = unit("A1.1", "gen", 0, -250, 35)
FAR_FIGHT = [unit("A1.8", "cit", -300, 40, 90), unit("E1.9", "cit", -300, 60, 150)]   # fight_on, out of reach
E16 = unit("E1.6", "cit", 0, 177, 150)            # free enemy on the way (nobody fights it)
E14 = unit("E1.4", "cit", 80, 250, 120)           # the bound target behind it
A17 = unit("A1.7", "cit", 80, 235, 90)            # binds E1.4 (15 m), fights it: no backup for E1.6
FAR = (60, 120)                                   # off to the side: E1.4 at most 50 m farther than E1.6
NEAR = (0, 160)                                   # the elephant touches E1.6 (17 m)


def ele(p):
    return unit("A1.9", "ele", p[0], p[1], 27)


def run(t, tick, p, extra=()):
    t.step(scene(tick, [GEN, ele(p), A17, E16, E14] + list(extra) + FAR_FIGHT))
    g = grp(t)
    return g or {}


def bounce(on):
    """Charge E1.4, meet E1.6, 10 s without backup, out; then far again, charge E1.4, back at E1.6."""
    E3.EL3B_ON = on
    L = []
    t = tactician(L)
    g0 = run(t, 200, FAR)
    names, notes = [], []
    for k in range(1, 13):                             # ticks 201-212 in contact with E1.6
        g = run(t, 200 + k, NEAR)
        names.append(g.get("name"))
        notes.append(t.notes.get("A1.9"))
    r = t.eleph._r("A1.9", 212)
    ex = r.get("exit")
    note_out = None
    if ex is not None:                                 # one tick on the way out (not yet there)
        g = run(t, 213, NEAR)
        note_out = t.notes.get("A1.9")
        run(t, 214, (ex[0], ex[1]))                    # at the exit point: the exit ends
    g1 = run(t, 215, FAR)                              # far again: the next charge
    seq = []
    for k in range(6):                                 # back into contact with E1.6 (ticks 216-221)
        g = run(t, 216 + k, NEAR)
        seq.append(g.get("target"))
    return t, L, g0, names, ex, note_out, g1, seq


def meets(L):
    return [l for l in L if l.startswith("EL2: A1.9 meets E1.6")]


print("--- 1. the bounce, switch off (today): it meets E1.6 again after the no-backup exit")
t0, L0, g0, names0, ex0, note0, g10, seq0 = bounce(False)
check("off: first charge on bound E1.4", g0.get("target") == "E1.4", g0)
check("off: meets E1.6 on the way, then 'EL3: A1.9 leaves E1.6: no backup for 10 s'",
      len(meets(L0)) >= 1 and any(l.startswith("EL3: A1.9 leaves E1.6: no backup for 10 s") for l in L0),
      [l for l in L0 if l.startswith(("EL2", "EL3"))])
check("off: the exit run keeps today's note '(about to break)'",
      note0 == "Elephant EL2: out to the free side (about to break)", note0)
check("off: back at E1.6 it meets it again (the bounce)", len(meets(L0)) >= 2, meets(L0))
check("off: no EL3b line and no record", not any(l.startswith("EL3b") for l in L0)
      and not E3._mem(t0).get("nob"), [l for l in L0 if "EL3b" in l])

print("--- 2. the bounce, switch on: no re-charge of E1.6 while it has no backup")
t1, L1, g0, names1, ex1, note1, g11, seq1 = bounce(True)
check("on: first charge on bound E1.4", g0.get("target") == "E1.4", g0)
check("on: meets E1.6 once, fights it 10 s, leaves without backup",
      len(meets(L1)) == 1 and any(l.startswith("EL3: A1.9 leaves E1.6: no backup for 10 s") for l in L1),
      [l for l in L1 if l.startswith(("EL2", "EL3"))])
check("on: the exit is remembered (tac._el3['nob'] has (A1.9, E1.6))", ("A1.9", "E1.6") in E3._mem(t1).get("nob", {}),
      E3._mem(t1).get("nob"))
check("on: the exit run notes 'Elephant EL3: out, no backup' (not '(about to break)')",
      note1 == E3.EL3B_NOTE, note1)
check("on: far again it charges bound E1.4", g11.get("target") == "E1.4", g11)
check("on: back at E1.6 no 'meets E1.6' again", len(meets(L1)) == 1, meets(L1))
check("on: no 'takes the nearer E1.6'", not any(l.startswith("EL2: A1.9 takes the nearer E1.6") for l in L1),
      [l for l in L1 if "nearer" in l])
check("on: the attack stays on E1.4 every tick in contact with E1.6", all(s == "E1.4" for s in seq1), seq1)
el3b = [l for l in L1 if l.startswith("EL3b: A1.9 does not re-charge E1.6 (left without backup")]
check("on: log 'EL3b: A1.9 does not re-charge E1.6 (left without backup hh:mm:ss, no backup yet)', throttled",
      1 <= len(el3b) <= 2 and el3b[0].endswith(", no backup yet)"), el3b)
check("on: no second 'in melee with E1.6 without backup' clock",
      sum(1 for l in L1 if l.startswith("EL3: A1.9 in melee with E1.6 without backup")) == 1,
      [l for l in L1 if "without backup" in l])

print("--- 3. release: a real backup or a bound E1.6 ends the record")
A16 = unit("A1.6", "cit", 30, 140, 90)            # free line 2 citizens 47 m from E1.6: a suited EL3 backup
seq = [run(t1, 222 + k, NEAR, [A16]).get("target") for k in range(2)]
check("backup A1.6 there: log 'EL3b: A1.9 may charge E1.6 again (backup A1.6)'",
      any(l.startswith("EL3b: A1.9 may charge E1.6 again (backup A1.6)") for l in L1), [l for l in L1 if "EL3b" in l])
check("backup A1.6 there: it fights E1.6 again (meets it)", "E1.6" in seq and len(meets(L1)) == 2, (seq, meets(L1)))
check("the record is gone", ("A1.9", "E1.6") not in E3._mem(t1).get("nob", {}), E3._mem(t1).get("nob"))
L2 = []
t2 = tactician(L2)
E3._mem(t2).setdefault("nob", {})[("A1.9", "E1.6")] = (200, "00:00:00")
A15 = unit("A1.5", "cit", 10, 190, 90)            # touches E1.6: bound
st = scene(300, [GEN, ele(NEAR), A17, A15, E16, E14] + FAR_FIGHT)
own = [u for u in st["units"] if u["side"] == "A"]
foes = [u for u in st["units"] if u["side"] == "E"]
check("bound E1.6 (A1.5 fights it): held() is False, log '(bound, fights A1.5)'",
      E3.held(t2, st, ele(NEAR), E16, own, foes, set(), 25.0) is False
      and any(l.startswith("EL3b: A1.9 may charge E1.6 again (bound, fights A1.5)") for l in L2), L2)
check("an unknown pair is never held (no record): False without a log",
      E3.held(t2, st, ele(NEAR), E14, own, foes, set(), 25.0) is False and len(L2) == 1, L2)

print("--- 4. guards")
E3._mem(t2)["nob"][("A1.9", "E1.6")] = (200, "00:00:00")
check("broken input: held() returns False and logs 'EL3b error' once",
      E3.held(t2, st, None, E16, own, foes, None, 25.0) is False
      and E3.held(t2, st, None, E16, own, foes, None, 25.0) is False
      and sum(1 for l in L2 if l.startswith("EL3b error")) == 1, L2)
r = t1.eleph._r("A1.9", 230)
r.update(exit=(5.0, 5.0), exit_t=230, exit_note=((1.0, 1.0), E3.EL3B_NOTE))
run(t1, 231, NEAR)
check("an EL2 exit at another point does not inherit the EL3b note (about to break stays)",
      t1.notes.get("A1.9") == "Elephant EL2: out to the free side (about to break)", t1.notes.get("A1.9"))
print("--- 5. full step: real Commander (easy) over a SceneSim, positions pinned each tick (the game bounce)")
SW = "Gal_Shortswordsmen"
K_FAR, K_NEAR = (60.0, -40.0), (0.0, 0.0)          # the elephant aside / touching free E1.6 (17 m)


def k_run(on):
    """Charge bound E1.4, meet free E1.6, 10 s, out; far again, back at E1.6 -> (logs, notes of A1.9)."""
    E3.EL3B_ON = on
    v = S.unit
    A = [v("A1.1", "Rom_General", 0, -400), v("A1.9", ELE, 60, -40, men=27), v("A1.7", SW, 80, 75)]
    E = [v("E1.1", "Car_General", 0, 400), v("E1.6", SW, 0, 17), v("E1.4", SW, 80, 90)]   # A1.7 binds E1.4
    sim = S.SceneSim(A + E, {e.id: S.hold(0) for e in E})
    home = {x.id: (x.x, x.z, x.men) for x in A + E}
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    S._write_prebattle("AI defender")
    logs, notes, seq = [], [], 1000
    GF.new_battle(S.DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), S.DB, S.GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = "easy"
    for p in [K_FAR] * 5 + [K_NEAR] * 13 + ["EXIT"] + [K_FAR] * 3 + [K_NEAR] * 6:
        sim.step()
        for uid, (x, z, m) in home.items():          # no sim movement or losses: the scene is pinned
            su = sim.units[uid]
            su.x, su.z, su.men, su.routing = x, z, m, False
        if p == "EXIT":
            r = cmd.tac.eleph._r("A1.9", 0)
            p = tuple(r["exit"]) if r.get("exit") else K_FAR
        sim.units["A1.9"].x, sim.units["A1.9"].z = p
        lines = cmd.tick(X.parse_state(sim.state_text())) or []
        notes.append(cmd.tac.notes.get("A1.9"))
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
    return logs, notes


k_on, n_on = k_run(True)
k_off, n_off = k_run(False)
E3.EL3B_ON = True


def km(L):
    return sum(1 for l in L if l.startswith("EL2: A1.9 meets E1.6"))


check("K1 full step on: one 'meets E1.6', the EL3b line, charges E1.4 again, no '(about to break)' note, no error",
      km(k_on) == 1 and any(l.startswith("EL3b: A1.9 does not re-charge E1.6 (left without backup") for l in k_on)
      and sum(1 for l in k_on if l.startswith("EL2: A1.9 charges E1.4")) == 2 and "Elephant EL2: out to the free side (about to break)" not in n_on
      and not any(" error" in l and l.startswith(("EL2", "EL3", "EL4", "EL5")) for l in k_on),
      [l for l in k_on if l.startswith(("EL2: A1.9", "EL3", "EL4: A1.9"))])
check("K2 control, switch off: the bounce (meets E1.6 twice, a second 10 s clock, '(about to break)' exit note)",
      km(k_off) == 2 and sum(1 for l in k_off if l.startswith("EL3: A1.9 in melee with E1.6 without backup")) == 2
      and "Elephant EL2: out to the free side (about to break)" in n_off, [l for l in k_off if l.startswith(("EL2: A1.9", "EL3"))])
check("switch EL3B_ON defaults to True in the module source",
      "\nEL3B_ON = True " in open(E3.__file__, encoding="utf-8").read())

if fails:
    print("RESULT el3b: %d of %d FAILED: %s" % (len(fails), COUNT[0], "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT el3b: OK (%d checks)" % COUNT[0])
