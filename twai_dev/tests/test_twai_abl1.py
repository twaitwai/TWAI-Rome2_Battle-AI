"""test_twai_abl1.py - ABL1 (twai_abillate.py, owner answer A7a): the ability block of Tactician.step (abilities, Z24
ammunition, R2 extra lines, BR1 lines) runs after the last group writers and the ARB0 meter, field ticks only.
A: module on fake tacticians. B: full Tactician.step (BR1 hoplite scene of test_twai_br1) and a real Commander over a
SceneSim. C: hook placement, sieges and naval untouched.
Start: python twai_dev\\tests\\test_twai_abl1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

S.ensure_hashseed()

import twai_abillate as ABLL  # noqa: E402
import twai_bracecharge as BRC  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_spearwait as SWT  # noqa: E402
import twai_tactics as T  # noqa: E402

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


class Ammo(object):
    def lines(self, tac, st, groups, carriers):
        tac.calls.append("ammo")
        return ["o=A1.7,ammo,flaming"]


class Fake(object):
    """Just the attributes the ability block touches."""

    def __init__(self):
        self.calls, self.logs = [], []
        self.ammo, self.carriers = Ammo(), {}
        self.extra_lines = ["o=A1.5,skirmish,1"]
        self.ability_on, self.ability_t, self.reform_t = {}, {}, {}

    def abilities(self, st, groups, foes):
        self.calls.append("abilities")
        return ["o=A1.2,ability,shield_wall"]

    def log(self, s):
        self.logs.append(s)


FIELD, SIEGE = {"tick": 40, "pa1_field": True}, {"tick": 40}
KEEP = (ABLL.ABL1_ON, BRC.BR1_ON, BRC.BR1B_ON)
_KEEP_REF = BRC.BR1_REFORM_ON
BRC.BR1_REFORM_ON = True   # BR1 fix 09.12.: owner, no reform by default; the checks below measure the reform line itself
REF3 = "o=A1.3,ability,steady_retreat"

print("--- A. module (fake tactician)")
dflt = (ABLL.ABL1_ON, BRC.BR1_ON, ABLL.on(FIELD))
ABLL.ABL1_ON = True   # the checks below set the switch they need; A2 to A8 run with it on
check("A1 defaults ABL1_ON True (GOLIVE1, owner 04.12.) and BR1 on (BR1 fix 09.12.: owner, without its reform line); switch on: on() "
      "only in field ticks; no module globals that hold battle state (MULTI1c)", dflt == (True, True, True)
      and ABLL.on(FIELD) and not ABLL.on(SIEGE) and not ABLL.on({"tick": 1, "pa1_field": False}) and not ABLL.on(None)
      and not [k for k, v in vars(ABLL).items() if not k.startswith("__") and isinstance(v, (list, dict, set))], dflt)

f = Fake()
ABLL.ABL1_ON = False
try:
    got = ABLL.early(f, FIELD, [], [])
    same = ABLL.late(f, FIELD, [], [], got)
finally:
    ABLL.ABL1_ON = True
check("A2 switch off: the old spot gives today's block (abilities, ammo, extra), extra_lines emptied, late adds nothing",
      got == ["o=A1.2,ability,shield_wall", "o=A1.7,ammo,flaming", "o=A1.5,skirmish,1"] and same == got
      and f.extra_lines == [] and f.calls == ["abilities", "ammo"], (got, same, f.calls))

f = Fake()
got = ABLL.early(f, FIELD, [], [])
check("A3 switch on, field tick: the old spot gives [] and leaves extra_lines for the late block",
      got == [] and f.calls == [] and f.extra_lines == ["o=A1.5,skirmish,1"], (got, f.calls))

BRC.BR1_ON = True
f._br1_lines = ["o=A1.3,ability,steady_retreat"]
out = ABLL.late(f, FIELD, [], [], got)
BRC.BR1_ON = KEEP[1]
check("A4 late block: order abilities, ammunition, extra lines, BR1 lines (as before); BR1 queue and extra emptied",
      out == ["o=A1.2,ability,shield_wall", "o=A1.7,ammo,flaming", "o=A1.5,skirmish,1", REF3]
      and f.extra_lines == [] and "_br1_lines" not in f.__dict__, out)

f = Fake()
f.ability_on = {"A1.3": "shield_wall", "A1.4": "form_hoplite_phalanx", "A1.6": "shield_wall"}
f.ability_t = {"A1.3": 40, "A1.4": 40, "A1.6": 31}
f.reform_t = {"A1.3": 40}
f._sw1 = {"rec": {"A1.3": {"state": "wait", "eid": "E1.1", "ref": True}}}
lines = [REF3, "o=A1.4,ability,steady_retreat", "o=A1.6,ability,steady_retreat", "o=A1.8,ability,steady_retreat"]
kept = ABLL.reconcile(f, FIELD, lines)
check("A5 reconcile: Reform the Line dropped only where abilities() switched a non-phalanx formation on this tick; "
      "the charge keeps it (rec ref cleared, reform_t of the tick removed)", kept == lines[1:]
      and len([x for x in f.logs if x.startswith("ABL1: A1.3 Reform the Line dropped")]) == 1
      and f._sw1["rec"]["A1.3"]["ref"] is False and "A1.3" not in f.reform_t, (kept, f.logs, f._sw1, f.reform_t))


class Boom(Fake):
    def abilities(self, st, groups, foes):
        raise ValueError("test")


b = Boom()
r1 = ABLL.late(b, FIELD, [], [], ["o=X,ability,y"])
r2 = ABLL.late(b, dict(FIELD, tick=41), [], [], [])
check("A6 an error in the late block never raises: one 'ABL1 error' line, the lines before it still go out",
      r1 == ["o=X,ability,y"] and r2 == [] and len([x for x in b.logs if x.startswith("ABL1 error:")]) == 1, b.logs)

f = Fake()
e1 = ABLL.early(f, SIEGE, [], [])
e2 = ABLL.late(f, SIEGE, [], [], e1)
check("A7 no field tick (pa1_field missing): old spot runs once, late spot adds nothing",
      e2 == e1 and len(e1) == 3 and f.calls == ["abilities", "ammo"], (e1, e2, f.calls))
calls = []
real_reform = BRC.reform
BRC.reform = lambda tac, u, e, rec, m, now: calls.append((u["id"], e["id"], rec.get("ref"), m.get("prev"), now))
try:
    st9 = {"tick": 40, "pa1_field": True, "by_id": {"A1.3": {"id": "A1.3"}, "A1.4": {"id": "A1.4"}, "E1.1": {"id": "E1.1"}}}
    f = Fake()
    f.ability_t = {"A1.3": 40, "A1.4": 40}
    f._sw1 = {"prev": {"E1.1": (40, 0.0, 50.0)}, "rec": {"A1.3": {"state": "wait", "eid": "E1.1", "ref": True},
                                                       "A1.4": {"state": "wait", "eid": "E1.1", "ref": True}}}
    f._abl1_ref = {"tick": 39, "prev": {"E1.1": (39, 0.0, 60.0)}, "ref": {"A1.3": False, "A1.4": True}}
    ABLL._retry(f, st9, {"A1.3": "shield_wall", "A1.4": "shield_wall"})
finally:
    BRC.reform = real_reform
check("A8 BR1 refused this tick because of a formation abilities() then switched off: the reform check runs again "
      "(ref cleared, SW1 positions of the last tick); a ref from an earlier tick stays",
      calls == [("A1.3", "E1.1", False, {"E1.1": (39, 0.0, 60.0)}, 40)]
      and f._sw1["rec"]["A1.4"]["ref"] is True, (calls, f._sw1))

print("--- B. full Tactician.step (BR1 hoplite scene) and a real Commander")
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.3": ("Gre_Hoplites", "inf"), "A1.6": ("Gal_Axewarriors", "inf"),
         "E1.1": ("Gre_Light_Cav", "cav"), "E1.2": ("Gal_Axewarriors", "inf")}
HALT3 = "SW1 A1.3 takes the charge"


def unit(uid, x, z, men=150):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": uid[0] == "E",
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(pos, tick):
    us = [unit(k, x, z) for k, (x, z) in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician():
    t = T.Tactician(DB, log=None)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "Default plan: form a line, hold.", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.3": "line1", "A1.6": "line1"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.power = lambda u: 1.4 if u["side"] == "A" else 1.0
    t.gabil.avail, t.gabil.known = {}, True
    return t


ZS = (95, 85, 75, 65, 55, 45, 35, 22, 20, 20, 20, 20, 20, 20)


def full(abl1, br1=True):
    """BR1 scene of test_twai_br1 through Tactician.step. Returns groups per tick, ability lines, what abilities() saw
    for A1.3 per tick, the call order of SW1/PKW1/RN1 against abilities(), reform_t, error text."""
    ABLL.ABL1_ON, BRC.BR1_ON = abl1, br1
    t = tactician()
    seen, order, out, lines, err = {}, [], [], [], None
    real_ab = t.abilities

    def spy(st, groups, foes):
        g = next((x for x in groups if "A1.3" in (x.get("units") or ())), {})
        seen[st["tick"]] = g.get("name")
        order.append((st["tick"], "abilities"))
        return real_ab(st, groups, foes)
    t.abilities = spy
    wrapped = {}
    for mod, nm in ((SWT, "SWT"), (T.PKW, "PKW"), (T.RN, "RN")):
        wrapped[mod] = mod.apply

        def w(tac, st, *a, _f=mod.apply, _n=nm, **k):
            order.append((st["tick"], _n))
            return _f(tac, st, *a, **k)
        mod.apply = w
    try:
        for i, z in enumerate(ZS):
            st = scene({"A1.1": (0, -300), "A1.3": (0, 0), "A1.6": (-60, 0), "E1.1": (0, z),
                        "E1.2": (-60, 160)}, 100 + i)
            plan, abil = t.step(st, {})
            out.append([x["name"] for x in (plan or {}).get("groups", [])])
            lines += [(100 + i, x) for x in abil or []]
    except Exception as ex:  # noqa: BLE001
        err = "%s: %s" % (type(ex).__name__, ex)
    finally:
        for mod, fn in wrapped.items():
            mod.apply = fn
        ABLL.ABL1_ON, BRC.BR1_ON = KEEP[0], KEEP[1]
    return out, lines, seen, order, dict(t.reform_t), err


g_on, l_on, s_on, o_on, r_on, e_on = full(True)
g_off, l_off, s_off, o_off, r_off, e_off = full(False)
check("B1 BR1 on, ABL1 on and off: no NameError or other error in 14 full steps (the A7a trap)",
      e_on is None and e_off is None, (e_on, e_off))
refs_on = [tk for tk, x in l_on if x == REF3]
refs_off = [tk for tk, x in l_off if x == REF3]
check("B2 one Reform the Line in the same tick with ABL1 on and off (SW1 brace, no second reform by the melee rule)",
      len(refs_on) == 1 and refs_on == refs_off and any(HALT3 in g for g in g_on), (refs_on, refs_off))
check("B3 BR1 reads reform_t of the same tick: reform_t of A1.3 is the reform tick in both orders",
      r_on.get("A1.3") == refs_on[0] == r_off.get("A1.3") if refs_on else False, (r_on, r_off, refs_on))
brace = [100 + i for i, g in enumerate(g_on) if HALT3 in g]
tk = brace[0] if brace else None
check("B4 abilities() sees the final groups: on the first brace tick A1.3 is in SW1's halt group (ABL1 on)",
      tk is not None and s_on.get(tk) == HALT3, (tk, s_on))
check("B5 control, switch off: abilities() saw A1.3 still in its earlier group on that tick (the one-tick lag)",
      tk is not None and s_off.get(tk) not in (None, HALT3), (tk, s_off.get(tk)))
ph_on = [tk for tk, x in l_on if x.endswith("dylans_test_2")]
ph_off = [tk for tk, x in l_off if x.endswith("dylans_test_2")]
check("B6 BR1 scene: the same ability lines on and off; the phalanx of A1.3 (pulled from its pair attack into the "
      "wall) comes at most one tick later with ABL1 on (PHX1 'holds' instead of PH4 'on before the melee')",
      sorted(x for _, x in l_on) == sorted(x for _, x in l_off) and len(ph_on) == len(ph_off) == 1
      and 0 <= ph_on[0] - ph_off[0] <= 1, (l_on, l_off))


def seq(order, tick):
    return [n for t_, n in order if t_ == tick]


so, sf = seq(o_on, 101), seq(o_off, 101)
check("B7 call order pinned: ABL1 on, SW1, PKW1 and RN1 run before abilities() (they read the PH1 belief and BR1 "
      "state of the last tick, Nachtrag_ABL1); off: abilities() first",
      so and so[-1] == "abilities" and sf and sf[0] == "abilities"
      and {"SWT", "PKW", "RN"} <= set(so) and {"SWT", "PKW", "RN"} <= set(sf), (so, sf))


def stub_step(abl1):
    """Stubbed abilities and ammunition, prefilled extra and BR1 lines, no charge: line order and the unchanged
    signature path."""
    ABLL.ABL1_ON, BRC.BR1_ON = abl1, True
    t = tactician()
    t.abilities = lambda st, groups, foes: ["o=A1.6,ability,AB"]
    t.ammo = Ammo()
    t.calls = []
    res = []
    try:
        for _ in range(2):
            st = scene({"A1.1": (0, -300), "A1.3": (0, 0), "A1.6": (-60, 0), "E1.1": (0, 400), "E1.2": (-60, 400)},
                       200)
            t.extra_lines = t.extra_lines + ["o=A1.6,skirmish,0"]
            t._br1_lines = ["o=A1.3,ability,steady_retreat"]
            res.append(t.step(st, {}))
    finally:
        ABLL.ABL1_ON, BRC.BR1_ON = KEEP[0], KEEP[1]
    return res


WANT = ["o=A1.6,ability,AB", "o=A1.7,ammo,flaming", "o=A1.6,skirmish,0", REF3]
r_on, r_off = stub_step(True), stub_step(False)
check("B8 line order abilities, ammunition, extra lines, BR1 lines, the same with ABL1 on and off",
      r_on[0][1] == WANT and r_off[0][1] == WANT, (r_on[0][1], r_off[0][1]))
check("B9 an unchanged signature (plan None) still returns the ability lines, ABL1 on and off",
      r_on[1][0] is None and r_on[1][1] == WANT and r_off[1][0] is None and r_off[1][1] == WANT,
      (r_on[1], r_off[1]))


def run_sim(n=8, ticks=24):
    for fn in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, fn)
        if fn != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    S._write_prebattle("AI defender")
    u = S.unit
    A = [u("A1.1", "Rom_General", 0, -360)] + [u("A1.%d" % (i + 2), ty, (i - 3) * 50, -300) for i, ty in enumerate(
        ["Gre_Hoplites", "Gre_Hoplites", "Car_Libyan_Spears", "Gre_Slingers", "Car_Infantry", "Car_Cav"])]
    E = [u("E1.1", "Rom_General", 0, 360)] + [u("E1.%d" % (i + 2), ty, (i - 3) * 50, 120) for i, ty in enumerate(
        ["Rom_Hastati", "Rom_Principes", "Rom_Hastati", "Rom_Velites", "Rom_Equites", "Rom_Equites"])]
    sim = S.SceneSim(A + E, {})
    logs, sent = [], []
    GF.new_battle(S.DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), S.DB, S.GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = "easy"
    seq_ = 1000
    for _ in range(ticks):
        sim.step()
        st = X.parse_state(sim.state_text())
        lines_ = cmd.tick(st) or []
        sent.append(sorted(lines_))
        if lines_:
            seq_ += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq_, "\n".join(lines_)))
    cmd.close()
    return sent, logs


ABLL.ABL1_ON = True
c_on, cl_on = run_sim()
ABLL.ABL1_ON = False
try:
    c_off, cl_off = run_sim()
finally:
    ABLL.ABL1_ON = KEEP[0]
ab_on = sum(1 for t_ in c_on for x in t_ if ",ability," in x)
bad = [x for x in cl_on if "ABL1 error" in x or "Traceback" in x or "NameError" in x]
check("B10 real Commander over a SceneSim (BR1 as configured), ABL1 on: ability lines reach the wire, no error line",
      ab_on > 0 and not bad, (ab_on, bad[:2]))
diff = [i for i, (a, b) in enumerate(zip(c_on, c_off)) if a != b]
print("      SceneSim: %d of %d ticks differ between ABL1 on and off (ability lines on %d)" % (len(diff), len(c_on), ab_on))
moves_eq = [[x for x in a if ",ability," not in x] for a in c_on] == [[x for x in b if ",ability," not in x] for b in c_off]


def first_tick(ticks):
    out = {}
    for i, t_ in enumerate(ticks):
        for x in t_:
            if ",ability," in x:
                out.setdefault(x, i)
    return out


f_on, f_off = first_tick(c_on), first_tick(c_off)
check("B11 real Commander: unit orders identical with ABL1 on and off; every ability line comes in the same or an "
      "earlier tick with ABL1 on (the phalanx with the order)", moves_eq and set(f_on) == set(f_off)
      and all(f_on[k] <= f_off[k] for k in f_off), (moves_eq, f_on, f_off))

print("--- C. hook placement; sieges and naval untouched")
step_src = inspect.getsource(T.Tactician.step)
hook = [x for x in step_src.splitlines() if "ABLL" in x or "ABL1" in x]
check("C1 Tactician.step hook: at most 10 lines (early, BR1 gate, resolver slot, late)", 0 < len(hook) <= 10, hook)
p_meter, p_late = step_src.find("ARB.meter(self).update"), step_src.find("ABLL.late(")
p_round, p_pa2 = step_src.find("for g in groups:\n            for k in (\"to\", \"face\")"), step_src.find("PAD.mark(")
p_slot = step_src.find("# ARB5 resolver slot")
check("C2 order: PA2 mark < ARB0 meter < ARB5 resolver slot < ABL1 late block < rounding",
      -1 < p_pa2 < p_meter < p_slot < p_late < p_round, (p_pa2, p_meter, p_slot, p_late, p_round))
p_sa, p_sd = step_src.find("return self.siege_attack_finish("), step_src.find("return self.siege_finish(")
p_early, p_field = step_src.find("ABLL.early("), step_src.find('st["pa1_field"] = True')
check("C3 every ABL1 call is in the field branch (after both siege returns and after pa1_field is set)",
      -1 < p_sa < p_field < p_early and p_sd < p_field, (p_sa, p_sd, p_field, p_early))
sieges = inspect.getsource(T.Tactician.siege_attack_finish) + inspect.getsource(T.Tactician.siege_finish)
users = sorted(fn for fn in os.listdir(MOD_CODE) if fn.endswith(".py") and fn != "twai_abillate.py"
               and "twai_abillate" in open(os.path.join(MOD_CODE, fn), encoding="utf-8").read())
check("C4 siege paths unchanged (their own abilities() calls, no ABL1 call); users: the tactician hook, PH1, PHX1, PH5 and the PKW2 probe gate (GOLIVE1)",
      "ABLL" not in sieges and sieges.count("self.abilities(st, groups, foes)") == 2
      and users == ["twai_marchline.py", "twai_phalanx.py", "twai_phaloff.py", "twai_pikewall.py", "twai_tactics.py"],
      users)
tick_src = inspect.getsource(G2.Commander.tick)
check("C5 naval battles return (NV.tick) before Tactician.step", -1 < tick_src.find("return NV.tick")
      < tick_src.find("self.tac.step("))

print("--- D. IV3 scene 2 (test_twai_la1): today's phalanx rule with the final groups (on only near the enemy)")


def scene2_phalanx(abl1):
    import twai_phalanx as PH
    real, sent = PH._send, []

    def spy(tac, S_, uid, key, wish, why, out, now):
        sent.append((now, uid, wish, why))
        return real(tac, S_, uid, key, wish, why, out, now)
    ABLL.ABL1_ON, PH._send = abl1, spy
    try:
        S.run_scene(2)
    finally:
        ABLL.ABL1_ON, PH._send = KEEP[0], real
    return [x for x in sent if x[2] == "on"]


p_on, p_off = scene2_phalanx(True), scene2_phalanx(False)
check("D1 ABL1 on: no phalanx on at the far BA1 advance start or on a 5 m wall step (march_need, ba1_far): the "
      "first phalanx-on comes near the enemy (PHX1 150 m), later than with ABL1 off",
      p_on and p_off and not [x for x in p_on + p_off if x[3] == "block attack (BA1)" or "block holds" in x[3]]
      and p_on[0][0] > p_off[0][0] and "phalanx block" in p_on[0][3], (p_on[:3], p_off[:3]))

ABLL.ABL1_ON, BRC.BR1_ON, BRC.BR1B_ON = KEEP
BRC.BR1_REFORM_ON = _KEEP_REF
print("\n%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
