"""test_twai_arb7a.py - ARB7a (rebuild package 6): may_leave, one reason table for a foot unit leaving a melee
(twai_mayleave.py, switch ARB7A_ON). Owner rule A3: a foot unit leaves only with a reason AND when safe; B: RW1 at
once; C: PT1, PK1/PK4, EL4, LH1c, GE1/GE3 need no safe; D: tired (level 3) is a reason.
Sections: T reason table, A owner examples (NR1 then MK1 gate, field), B ordered exits, C equivalence with today's
chain and fallbacks, G full step (real Commander over a SceneSim).
Start: python twai_dev\\tests\\test_twai_arb7a.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

import twai_exec as X  # noqa: E402
import twai_gangpower as GP  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_mayleave as ML  # noqa: E402
import twai_meleekeep as MK  # noqa: E402
import twai_noretreat as NR  # noqa: E402
import twai_plantask as PTX  # noqa: E402
import twai_tactics as T  # noqa: E402

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
HAS, PRI, PIKE, SWORD = "Rom_Hastati", "Rom_Principes", "Gre_Bronze_Shield_Pike", "Gal_Shortswordsmen"
FAST, SKIR, CAV = "3c_Cel_Painted_Warriors", "Rom_Velites", "AOR_9_Campanian_Cav"
LEAVE = ("move", 0.0, -60.0, "walk")   # a slot 60 m behind: out of the melee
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


class Ex:
    def __init__(self, groups=()):
        self.status, self.groups, self.last = {}, list(groups), {}


class Fat:
    def __init__(self, lv):
        self.lv = lv

    def level(self, uid, default=None):
        return self.lv.get(uid, default)


class H1:
    def __init__(self, lv):
        self.lv = lv

    def level(self, uid):
        return self.lv.get(uid, 0)


RATIO = {}
GP.ratio = lambda tac, u, e: RATIO.get(u["id"], 1.5)   # pinned gangpower ratio per own unit (MK1 measure)


def with_switch(mod, name, value, fn):
    old = getattr(mod, name)
    setattr(mod, name, value)
    try:
        return fn()
    finally:
        setattr(mod, name, old)


def chain(us, orders, ratio=1.03, lost=0, his_lost=0, tired=None, groups=(), field=True, prep=None, on=True,
          wav=None):
    """NR1 gate then MK1 gate at ticks 97 and 100 (relievers need 3 s of contact). Returns (orders at 100, logs)."""
    def run():
        RATIO.clear()
        RATIO["A1.2"] = ratio
        logs = []
        t = T.Tactician(DB, log=logs.append)
        t.notes = {}
        t.fatigue = Fat(tired or {})
        if wav:
            t.h1 = H1(wav)
        t.hist = {"A1.2": [(90, 160), (100, 160 - lost)], "E1.2": [(90, 160), (100, 160 - his_lost)]}
        if prep:
            prep(t)
        out = None
        for k in (97, 100):
            st, ex = scene(k, [dict(u) for u in us], field), Ex(groups)
            out = MK.gate(t, ex, st, NR.gate(t, ex, st, dict(orders)))
        return out, logs
    return with_switch(ML, "ARB7A_ON", on, run)


A2, E2 = unit("A1.2", HAS, 0, 0), unit("E1.2", SWORD, 0, 6)
A3 = unit("A1.3", PRI, 12, 4)   # principes in contact with E1.2 (13 m), fights it
BASE = [A2, E2]
REL = [A2, A3, E2]
ORD = {"A1.2": LEAVE, "A1.3": ("attack", "E1.2", "melee")}


def stays(o):
    return o["A1.2"][0] == "attack" and o["A1.2"][1] == "E1.2"


print("--- T. reason table")
rows = ML.table()
need = {"hopeless", "never", "withdrawn", "hands_off", "PK1/PK4", "PT1", "EL4", "LH1c", "ALN1", "GE1/GE3", "rider",
        "skirmisher", "phalanx", "chase", "wavering", "claim", "group", "relief", "losing", "tired", "relieved",
        "faster", "foot general", "elephant"}
marks = {"exit", "reason", "safe", "safe only", "reason only", "outside", "dropped"}
check("T1 every source of today's NR1 and MK1 exits has a row with a valid mark", need <= set(rows)
      and all(k in marks for k in rows.values()), (need - set(rows), rows))
src = open(os.path.join(MOD_CODE, "twai_noretreat.py"), encoding="utf-8").read()
fs = src[src.index("def free_set"):src.index("def gate")]
check("T2 NRF1 free set sources (withdrawn, hands_off, pk1_free, PT1, EL4, LH1c, ALN1) are all 'exit' rows (no safe)",
      all(w in fs for w in ("withdrawn", "hands_off", "pk1_free", "PTX.nr_free", "twai_elchain", "twai_lineintact",
                            "twai_alone"))
      and all(rows[r] == "exit" for r in ("withdrawn", "hands_off", "PK1/PK4", "PT1", "EL4", "LH1c", "ALN1", "never",
                                          "GE1/GE3")))
check("T3 switch ARB7A_ON True; losing, tired, wavering, claim, group, relief need safe; relieved and faster are the "
      "safe rows; tired level 3.0 (HV1)", ML.ARB7A_ON is True and all(rows[r] == "reason" for r in (
          "losing", "tired", "wavering", "claim", "group", "relief")) and rows["relieved"] == rows["faster"] == "safe"
      and ML.tired_level() == 3.0)

print("--- A. owner examples (field, NR1 gate then MK1 gate)")
o, lg = chain(REL, ORD)
o0, _ = chain(REL, ORD, on=False)
check("A1 fresh hastati at 1.03 with principes in contact stay and fight (no reason), as today",
      stays(o) and stays(o0) and any(x.startswith("ARB7a: A1.2 stays in melee with E1.2 (no reason") for x in lg)
      and not any(x.startswith(("NR1:", "MK1:")) for x in lg), (o, lg))
o, lg = chain(REL, ORD, tired={"A1.2": 3.2})
o0, lg0 = chain(REL, ORD, tired={"A1.2": 3.2}, on=False)
check("A2 tired (level 3.2) with a non-losing reliever in contact leaves (owner D); old chain: MK1 held it",
      o["A1.2"] == LEAVE and stays(o0) and any(x.startswith("ARB7a: A1.2 leaves the melee with E1.2 (tired: level 3.2")
                                               and "relieved by A1.3" in x for x in lg), (o, o0, lg))
real = NR._losing
NR._losing = lambda tac, v, foes, now: v["id"] == "A1.3"   # H4 scores the helper as clearly losing
try:
    o, lg = chain(REL, ORD, tired={"A1.2": 3.2})
finally:
    NR._losing = real
check("A3 tired, but the only helper is clearly losing (H4): no safe, it stays (NR1_HELP_WIN kept)", stays(o)
      and any("no relief, not much faster" in x for x in lg), (o, lg))
o, lg = chain(BASE, ORD, lost=10)
check("A4 losing (10 men in 6 s) with no reliever and not much faster (3.2 vs 3.2): stays, protects its neighbours "
      "(A4)", stays(o) and any(x.startswith("ARB7a: A1.2 stays") and "no relief" in x for x in lg), (o, lg))
o, lg = chain(REL, ORD, lost=10)
check("A5 losing with a non-losing reliever in contact: leaves", o["A1.2"] == LEAVE
      and any("losing: 10 men in 6 s" in x for x in lg), (o, lg))
fa = [unit("A1.2", FAST, 0, 0), unit("E1.2", PIKE, 0, 6)]
o, lg = chain(fa, {"A1.2": LEAVE}, lost=10)
check("A6 losing and much faster (3.8 vs 2.5 json speed_run): leaves without a reliever", o["A1.2"] == LEAVE
      and any("much faster" in x for x in lg), (o, lg))

print("--- B. ordered exits without safe (B, C)")
pk = [unit("A1.2", PRI, 0, 0), unit("E1.2", PIKE, 0, 6)]
o, lg = chain(pk, {"A1.2": LEAVE}, prep=lambda t: setattr(t, "pk1_free", {"A1.2"}))
check("B1 PK4 pull back (pk1_free) with no reliever and not faster (2.8 vs 2.5) leaves: no pike grind (KNOWN_FIXES "
      "PK4)", o["A1.2"] == LEAVE and any("ordered exit PK1/PK4, no safe needed" in x for x in lg), (o, lg))
realpt = PTX.nr_free
PTX.nr_free = lambda tac, st: {"A1.2"}
try:
    o, lg = chain(BASE, ORD)
finally:
    PTX.nr_free = realpt
el = __import__("twai_elchain")
reale = el.nr_free
el.nr_free = lambda tac, now: {"A1.2"}
try:
    oe, lge = chain(BASE, ORD)
finally:
    el.nr_free = reale
check("B2 PT1 task and EL4 release leave without safe, each named in the log", o["A1.2"] == LEAVE
      and oe["A1.2"] == LEAVE and any("ordered exit PT1" in x for x in lg) and any("ordered exit EL4" in x for x in lge),
      (o, oe, lg, lge))
li = __import__("twai_lineintact")
reall = li.nr_free
li.nr_free = lambda tac, st, now: {"A1.2"}
try:
    o, lg = chain(BASE, ORD)
finally:
    li.nr_free = reall
check("B3 LH1c release leaves without safe", o["A1.2"] == LEAVE and any("ordered exit LH1c" in x for x in lg), lg)
ge = [{"name": "Guard general GE3", "units": ["A1.2"]}]
GO = {"A1.2": ("attack", "E1.9", "melee")}   # the guard job: an enemy near our general, not in contact
o, lg = chain(BASE, GO, groups=ge)
o0, _ = chain(BASE, GO, groups=ge, on=False)
check("B4 GE3 guard job leaves without safe (owner C); old chain: NR1 held it (no relief)", o["A1.2"] == GO["A1.2"]
      and stays(o0) and any("ordered exit GE3 job" in x for x in lg), (o, o0, lg))
o, lg = chain(BASE, ORD, prep=lambda t: t.withdrawn.add("A1.2"))
ow, _ = chain(BASE, {"A1.2": ("withdraw",)})
check("B5 RW1: a withdrawn unit's move and a withdraw order leave at once", o["A1.2"] == LEAVE
      and ow["A1.2"] == ("withdraw",) and any("ordered exit withdrawn" in x for x in lg), (o, ow, lg))

print("--- C. equivalence with today's chain, riders, sieges, fallbacks")
diff = []
real = NR._losing
try:
    for h4 in (False, True):   # H4 scores A1.2 clearly losing (it only judges helpers, never a leave reason)
        NR._losing = lambda tac, v, foes, now, _h=h4: _h and v["id"] == "A1.2"
        for ratio in (0.8, 1.03):
            for lost in (0, 10):
                for us in (BASE, REL):
                    for wav in (None, {"A1.2": 4}):
                        for grp in ((), ({"name": "Relief A1.2", "units": ["A1.2"]},), ({"name": "Retreat",
                                                                                          "units": ["A1.2"]},)):
                            kw = dict(ratio=ratio, lost=lost, wav=wav, groups=grp)
                            a, b = chain(us, ORD, **kw)[0], chain(us, ORD, on=False, **kw)[0]
                            if a != b:
                                diff.append((h4, kw, len(us), a, b))
finally:
    NR._losing = real
check("C1 grid of 96 scenes (H4 verdict, ratio, losses, reliever, wavering, H4 Relief or RW1 Retreat group): same "
      "orders as the old NR1 then MK1 chain", not diff, diff[:3])


def hold_run(on):
    """MK1 hold across ticks (gt2e 3a on a field scene with a reliever): kept at 100, ratio dips at 104, 109 (9 s)."""
    def run():
        logs, res = [], []
        t = T.Tactician(DB, log=logs.append)
        t.notes, t.fatigue = {}, Fat({})
        t.hist = {"A1.2": [(90, 160), (100, 160)], "E1.2": [(90, 160), (100, 160)]}
        for k, r in ((97, 1.2), (100, 1.2), (104, 0.8), (109, 0.8)):
            RATIO.clear()
            RATIO["A1.2"] = r
            st, ex = scene(k, [dict(u) for u in REL]), Ex()
            res.append(MK.gate(t, ex, st, NR.gate(t, ex, st, dict(ORD)))["A1.2"])
        return res
    return with_switch(ML, "ARB7A_ON", on, run)


h_on, h_off = hold_run(True), hold_run(False)
check("C8 MK1 hold memory folded in: kept at 100 (ratio 1.2), ratio 0.8 at 104 still held, 109 (9 s) the leave goes "
      "out; the same as the old chain", h_on == h_off and stays({"A1.2": h_on[2]}) and h_on[3] == LEAVE, (h_on, h_off))
rid = [unit("A1.2", CAV, 0, 0), E2]
sk = [unit("A1.2", SKIR, 0, 0), E2]
o, _ = chain(rid, {"A1.2": LEAVE})
os_, lgs = chain(sk, {"A1.2": LEAVE})
os0, _ = chain(sk, {"A1.2": LEAVE}, on=False)
check("C2 riders are not judged (F5T1); a skirmisher not losing stays as today (reason only, safe given)",
      o["A1.2"] == LEAVE and stays(os_) and os_ == os0, (o, os_, os0, lgs))
o, lg = chain(REL, ORD, tired={"A1.2": 3.2}, field=False)
o0, lg0 = chain(REL, ORD, tired={"A1.2": 3.2}, field=False, on=False)
check("C3 siege or streets (no pa1_field): today's chain, no ARB7a line, MK1 logs as before", o == o0 and stays(o)
      and not any(x.startswith("ARB7a") for x in lg) and any(x.startswith("MK1: A1.2") for x in lg), (o, lg))
o, lg = chain(REL, ORD, tired={"A1.2": 3.2}, on=False)
check("C4 switch off: no ARB7a line, MK1 holds the tired unit (old path)", stays(o)
      and not any("ARB7a" in x for x in lg) and any(x.startswith("MK1: A1.2") for x in lg), lg)
realr = ML.reason
ML.reason = lambda *a: 1 / 0
try:
    o, lg = chain(REL, ORD, tired={"A1.2": 3.2})
finally:
    ML.reason = realr
check("C5 an error in may_leave: logged once ('ARB7a error'), today's NR1 and MK1 decide (MK1 holds)", stays(o)
      and sum(1 for x in lg if x.startswith("ARB7a error")) == 1 and any(x.startswith("MK1: A1.2") for x in lg), lg)
t = T.Tactician(DB)
t.notes, t.fatigue = {}, Fat({})
t.hist = {"A1.2": [(90, 160), (100, 150)], "E1.2": [(90, 160), (100, 158)]}
lo = ML.losing(t, A2, [E2], [E2], 100)
check("C6 one losing(): MK1 measure and H4 verdict in one call (10 men vs 2: mk1 losing)", lo["mk1"][0] is True
      and "h4" in lo and lo["ratio"] is None, lo)
ex = Ex()
ex.last["A1.2"] = ("attack", "E1.2", "melee")   # sent one tick ago
st = scene(100, [dict(A2), dict(E2)])
t = T.Tactician(DB)
t.notes, t.fatigue = {}, Fat({})
g = NR.gate(t, ex, st, {"A1.2": LEAVE})
check("C7 one-tick lag named: the gate judges this tick's order, not ex.last (the leave is held); docstring names "
      "ex.last; MK1 folded this tick (orders unchanged)", stays(g) and "ex.last" in ML.__doc__
      and ML.folded(t, st) and MK.gate(t, ex, st, {"A1.2": LEAVE}) == {"A1.2": LEAVE}, g)

print("--- G. full step: real Commander over a SceneSim, hastati A1.2 with principes A1.3 on E1.2; a writer wants "
      "A1.2 60 m back every tick")


def g_run(tired):
    u = S.unit
    A = [u("A1.1", "Rom_General", 0, -300), u("A1.2", HAS, 0, -20, men=150), u("A1.3", PRI, 10, -12, men=150)]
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
    step = cmd.ex.step
    cmd.ex.step = lambda st: dict(step(st), **{"A1.2": ("move", 0.0, -80.0, "walk")})
    fields = []
    for _ in range(9):   # H1 calls A1.2 wavering (a reason) from tick 11
        sim.step()
        st = X.parse_state(sim.state_text())
        fat = getattr(cmd.tac, "fatigue", None)
        if fat is not None and tired:
            lv = fat.level
            fat.level = lambda uid, default=None, _lv=lv: 3.5 if uid == "A1.2" else _lv(uid, default)
        lines = cmd.tick(st) or []
        fields.append(bool(st.get("pa1_field")))
        sent += [l for l in lines if l.startswith("o=A1.2,")]
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
    return logs, sent, fields


RATIO.clear()
RATIO.update({"A1.2": 1.03, "A1.3": 1.2})
fresh = g_run(False)
tir = g_run(True)
tir0 = with_switch(ML, "ARB7A_ON", False, lambda: g_run(True))


def moved(sent):
    return any(l.startswith("o=A1.2,move") and "-80" in l for l in sent)


check("G1 fresh hastati (ratio 1.03) with principes in contact: the 60 m move never goes out, ARB7a holds it "
      "(field path)", any(fresh[2]) and not moved(fresh[1])
      and any(x.startswith("ARB7a: A1.2 stays in melee") for x in fresh[0]), (fresh[1], [x for x in fresh[0] if
                                                                                       "A1.2" in x][:8]))
check("G2 tired (level 3.5) with the principes in contact: the move goes out, logged 'leaves ... tired'",
      moved(tir[1]) and any(x.startswith("ARB7a: A1.2 leaves the melee") and "tired" in x for x in tir[0]),
      (tir[1], [x for x in tir[0] if "ARB7a" in x][:6]))
check("G3 control switch off: the tired hastati is held by MK1 (old chain), no ARB7a line", not moved(tir0[1])
      and not any("ARB7a" in x for x in tir0[0]) and any(x.startswith("MK1: A1.2") for x in tir0[0]),
      (tir0[1], [x for x in tir0[0] if "A1.2" in x][:8]))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
