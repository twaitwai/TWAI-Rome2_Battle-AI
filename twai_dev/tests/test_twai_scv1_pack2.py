"""test_twai_scv1_pack2.py - SCV1 fix 21.12. part 2 (owner answers 21.12., game test 20261221_011021: A1.4 was "about to
rout" for 40 s and A1.5 stood 371 m from the gate, both counted as fit foot, 9 riders waited). 1. A foot unit about to rout
or broken (H1) or farther than SCV1_FOOT_FAR_M from the sector gate is no fit foot. 2. The rider pack attacks from the
ratio SCV1_PACK_R 0.9 (not FC's bar), safety (no escape) stays. 3. Two "no" and SCV1_PACK_FREE_S of assault: withdraw
without contact. Stub tactician and siege attack: runs without map data.
Start: python twai_dev\\tests\\test_twai_scv1_pack2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import sys

import twai_cityatt as CAT
import twai_siegecav as SCV

fails = []
ALLLOGS = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:400]))
    if not ok:
        fails.append(name)


SCV.STR1M.ratio_power = lambda tac, u: float(u.get("men") or 0)
SCV.CA.is_spear = lambda tac, e: e.get("role") == "spear_inf"
DEC = {"go": True, "r": 1.5, "esc": None, "calls": 0}


def fake_decide(tac, st, u, x, foes, own, mates=(), who="", **k):
    DEC["calls"] += 1
    tac.__dict__["_fc_esc"] = DEC["esc"]
    return DEC["go"], DEC["r"]


SCV.FC.decide = fake_decide
GU = {"ok": True}
__import__("twai_giveup").contact_ok = lambda tac, st: GU["ok"]


def un(uid, x, z, men=100, kind="inf", role="melee_inf"):
    return {"id": uid, "side": uid[0], "kind": kind, "x": float(x), "z": float(z), "men": men, "routing": False,
            "visible": True, "role": role, "general": uid == "A1.1"}


class City:
    plaza = (0.0, 200.0)
    gates = [{"name": "Northwest gate", "k": 7, "pos": (0.0, 100.0)}]

    def is_inside(self, x, z):
        return z > 100


class H1:
    def __init__(self):
        self.lv, self.sc = {}, {}

    def level(self, uid):
        return self.lv.get(uid)

    def score(self, uid):
        return self.sc.get(uid)


class Tac:
    def __init__(self, units):
        self.units, self.logs, self.city, self.withdrawn = units, [], City(), set()
        self.h1 = H1()

    def own(self, st):
        return [u for u in st["units"] if u["side"] == "A"]

    def is_cav_unit(self, u):
        return u["kind"] == "cav"

    def eff_role(self, u):
        return u["role"]

    def elevated(self, e):
        return False

    def contacts(self, u, foes):
        return []

    def cap(self, c):
        return True

    def log(self, s):
        self.logs.append(s)
        ALLLOGS.append(s)

    def wd_group(self, st, u, foes, why):
        return {"name": "Withdraw %s" % u["id"], "units": [u["id"]], "task": "withdraw"}


class SA:
    def __init__(self, tac, phase="assault", opened=True, phase_t=0):
        self.tac, self.phase, self.phase_t = tac, phase, phase_t
        self.sector = {"gate": City.gates[0], "stage": (0.0, 0.0)}
        self.open_gates = {"Northwest gate"} if opened else set()
        self.kinds, self.jobs, self.reocc, self.no_equip, self.veh_crew, self.veh_kind = {}, {}, {}, set(), {}, {}
        self.docked, self.burn, self.follow, self.burn_done = {}, None, {}, set()
        tac.siege_attack = self


GEN = un("A1.1", 0, -50, 40, "cav", "general")
RID = [un("A1.%d" % (6 + i), -40 + 10 * i, 40, 130 - i, "cav", "melee_cav") for i in range(9)]
SP4, SP5 = un("A1.4", 0, 60, 120, role="spear_inf"), un("A1.5", 10, 60, 120, role="spear_inf")
FOES = [un("E1.6", 0, 120, 120, role="spear_inf"), un("E1.8", 5, 125, 100, role="melee_inf")]
ARMY = [GEN] + RID + [SP4, SP5]


def st_of(units, tick):
    return {"tick": tick, "units": [dict(u) for u in units], "vehicles": {}}


def scene(units, **kw):
    ta = Tac(units)
    return ta, SA(ta, **kw)


def fit(ta, units, tick=1):
    return SCV.rh(ta, st_of(units + FOES, tick))


def step(ta, sa, units, tick):
    st = st_of(units + FOES, tick)
    gs = []
    res = CAT.step(sa, st, [u for u in st["units"] if u["side"] == "A"], [u for u in st["units"] if u["side"] == "E"],
                   lambda g, why: gs.append(g))
    return res, gs


# ---------------------------------------------------------------- E. foot that is no gate foot
print("--- E. broken and far foot")
ta, sa = scene(ARMY)
check("E0 baseline: two spears at 60 m are fit", fit(ta, ARMY)["fit"] == 2)
ta, sa = scene(ARMY)
ta.h1.sc["A1.4"], ta.h1.lv["A1.4"] = 92, 4
r = fit(ta, ARMY)
check("E1 A1.4 about to rout (break 92): not fit, A1.5 still is, no bypass", r["fit"] == 1 and not r["bypass"], r)
check("E2 logged once: 'A1.4 is no gate foot (about to rout)'", sum("A1.4 is no gate foot (about to rout)" in s
                                                                      for s in ta.logs) == 1, ta.logs)
ta, sa = scene(ARMY)
ta.h1.sc["A1.4"], ta.h1.lv["A1.4"] = 89, 4
check("E3 break 89 (near break), wavering: still fit", fit(ta, ARMY)["fit"] == 2)
ta, sa = scene(ARMY)
ta.h1.sc["A1.4"], ta.h1.lv["A1.4"] = 50, 5
check("E4 combat state 5 broken: not fit", fit(ta, ARMY)["fit"] == 1)
far = [un("A1.4", 0, -260, 120, role="spear_inf"), un("A1.5", 10, 60, 120, role="spear_inf")]
ta, sa = scene([GEN] + RID + far)
r = fit(ta, [GEN] + RID + far)
check("E5 A1.4 360 m from the gate: not fit, logged '... m from the gate'", r["fit"] == 1 and any(
    "A1.4 is no gate foot (360 m from the gate)" in s for s in ta.logs), (r, ta.logs))
ta, sa = scene(ARMY)
ta.h1.sc["A1.4"] = 95
ta.h1.sc["A1.5"] = 95
r = fit(ta, ARMY)
check("E6 both spears out (the game test): no fit foot, the bypass is on", r["fit"] == 0 and r["on"] and r["bypass"], r)
b = [dict(SP4, z=-99.0), dict(SP5)]
ta, sa = scene([GEN] + RID + b)
fit(ta, [GEN] + RID + b)
check("E7 199 m fit, 201 m out, back at 190 m still out (hysteresis), at 170 m fit again",
      (SCV.foot_out(ta, {}, dict(SP4, z=-100.0)) == "" and SCV.foot_out(ta, {}, dict(SP4, z=-102.0)) != ""
       and SCV.foot_out(ta, {}, dict(SP4, z=-90.0)) != "" and SCV.foot_out(ta, {}, dict(SP4, z=-70.0)) == ""))
ta, sa = scene(ARMY)
ta.__dict__["_vilsa"] = object()
check("E8 village attack: no distance rule (no sector gate), break rule only", SCV.foot_out(ta, {}, dict(SP4, z=900.0)) == "")
SCV.SCV1_RH_PACK_ON = False
ta, sa = scene(ARMY)
ta.h1.sc["A1.4"] = 95
r = fit(ta, ARMY)
SCV.SCV1_RH_PACK_ON = True
check("E9 switch off: a unit about to rout counts as before", r["fit"] == 2, r)
ta, sa = scene(ARMY, phase="breach", opened=False)
ta.h1.sc["A1.4"] = ta.h1.sc["A1.5"] = 95
sa.kinds = {"A1.4": "ram"}
SCV.rh_burn(sa, st_of(ARMY + FOES, 5), [dict(SP4), dict(SP5)], [dict(u) for u in RID])
check("E10 rh_burn: the broken foot does not take the gate, the strongest melee riders do", sa.burn is not None and all(
    i.startswith("A1.") and i not in ("A1.4", "A1.5") for i in sa.burn["units"]), sa.burn)

# ---------------------------------------------------------------- F. the pack bar 0.9
print("--- F. the pack ratio bar")
NOFOOT = [GEN] + RID
DEC.update(go=False, r=0.95, esc=True)
ta, sa = scene(NOFOOT)
res, gs = step(ta, sa, NOFOOT, 10)
check("F1 ratio 0.95, FC's own bar says no: the pack attacks the gate area, the log shows ratio and bar", len(gs) == 9 and any(
    "ratio 0.95 (bar 0.90)" in s and "the pack takes the gate" in s for s in ta.logs), (gs, ta.logs))
DEC.update(go=True, r=0.85)
ta, sa = scene(NOFOOT)
res, gs = step(ta, sa, NOFOOT, 10)
check("F2 ratio 0.85, FC's bar says go: no pack orders (a no decision)", not gs and any("too weak" in s for s in ta.logs), ta.logs)
DEC.update(go=False, r=0.9)
ta, sa = scene(NOFOOT)
res, gs = step(ta, sa, NOFOOT, 10)
check("F3 ratio exactly 0.9: the pack goes", len(gs) == 9, gs)
DEC.update(go=True, r=1.5, esc=False)
ta, sa = scene(NOFOOT)
res, gs = step(ta, sa, NOFOOT, 10)
check("F4 safety: ratio 1.5 but no escape: no pack orders, 'no escape' logged", not gs and any("no escape" in s for s in ta.logs),
      ta.logs)

# ---------------------------------------------------------------- G. withdraw without contact
print("--- G. no-contact withdraw")
DEC.update(go=False, r=0.4, esc=True)
GU["ok"] = False
ta, sa = scene(NOFOOT, phase="assault", phase_t=100)
res = [step(ta, sa, NOFOOT, t)[0] for t in (200, 210, 219)]
check("G1 two 'no', GU2 not passed, assault only 110 s old: no withdraw", res == [False, False, False], res)
res, gs = step(ta, sa, NOFOOT, 220)
check("G2 120 s of assault: the army withdraws without any contact (SG1 path)", res is True and len(gs) == len(NOFOOT) and all(
    g["task"] == "withdraw" for g in gs), (res, gs))
ta, sa = scene(NOFOOT, phase="approach")
step(ta, sa, NOFOOT, 10)
sa.phase, sa.phase_t = "assault", 300
res = [step(ta, sa, NOFOOT, t)[0] for t in (400, 410, 419)]
check("G3 the clock runs from the start of the assault phase, not from the approach", res == [False, False, False], res)
ta, sa = scene(NOFOOT, phase="assault", phase_t=0)
DEC.update(go=False, r=0.4)
step(ta, sa, NOFOOT, 200)
DEC.update(go=True, r=1.2)
step(ta, sa, NOFOOT, 210)
DEC.update(go=False, r=0.4)
res = [step(ta, sa, NOFOOT, t)[0] for t in (220, 225)]
res.append(step(ta, sa, NOFOOT, 230)[0])
check("G4 a 'go' between breaks the row: no withdraw at 220 and 225 (new first 'no' 220), at 230 two 'no' in a row",
      res == [False, False, True], res)
GU["ok"] = True
ta, sa = scene(NOFOOT, phase="assault", phase_t=190)
step(ta, sa, NOFOOT, 200)
res, gs = step(ta, sa, NOFOOT, 210)
check("G5 GU2 passed: the old rule still withdraws after two 'no' (10 s apart), no 120 s wait", res is True, res)
check("G6 no error line in any run", not any("error" in x for x in ALLLOGS), [x for x in ALLLOGS if "error" in x])

print("RESULT scv1_pack2: %s (%d failures)" % ("OK" if not fails else "FAIL", len(fails)))
sys.exit(len(fails))
