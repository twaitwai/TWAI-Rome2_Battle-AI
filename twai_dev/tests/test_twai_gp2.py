"""test_twai_gp2.py - GP2: gangpower factors (defence like attack, stats 1/3, charge 1/4, general bonus as cavalry)
and flank 1.2 by unit count. GP2b: charge 1/4 only cavalry against cavalry, spear pair terms 0, other matchup terms
1/3, flank only for units with a third of their start men (twai_gangpower.py, switch GP2_ON; flank used by twai_cavhold, twai_cmdcav, twai_gangup,
twai_farfoes, twai_evadeodds, twai_stayin, twai_support). Real DeI unit values (twai_units_dei.json), a tiny fake tac.
Owner's custom battle (75 men each): Rom_General + AOR_9_Campanian_Cav beat Gre_Royal_Cav clearly.
GP2b owner test: Gre_Royal_Cav 75 beat 150 Gre_Light_Hoplites_Epirus with 45 men left (about even, 0.85 to 1.2).
Start: python twai_dev\\tests\\test_twai_gp2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_gangpower as GP
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(os.path.dirname(MOD_CODE), "data", "twai_units_dei.json"))
fails = []
GP2_FILE = GP.GP2_ON


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class Tac:
    def __init__(self, scores=None, init_men=None):
        self.db = DB
        self.scores = scores or {}
        self.h1 = self
        self.init_men = init_men or {}

    def eff_role(self, u):
        return DB.role_of(u)

    def score(self, uid):
        return self.scores.get(uid)


def unit(uid, typ, men=75):
    return {"id": uid, "type": typ, "men": men, "kind": "cav", "side": uid[0]}


TAC = Tac()
GEN, CAMP = unit("A1.1", "Rom_General"), unit("A1.2", "AOR_9_Campanian_Cav")
ROY, ROY37 = unit("E1.1", "Gre_Royal_Cav"), unit("E1.2", "Gre_Royal_Cav", 37)
HOP = unit("E1.3", "Gre_Hoplites")
EPI, GAL = unit("E2.1", "Gre_Light_Hoplites_Epirus", 150), unit("E2.2", "3c_Gal_Gallic_Legionaries", 120)
ARC = unit("E2.3", "3c_Arm_Armenian_Archers", 120)


def r(a, e, tac=TAC):
    return GP.ratio(tac, a, e)


def stat_rest(a, e):
    """matchup minus the old stat part: whatever is not pa - pe (men, spear and cavalry rules, general +3, mass)."""
    ra, re_ = TAC.eff_role(a), TAC.eff_role(e)
    return T.matchup(DB, a, ra, e, re_) - GP.stat(DB, a, ra, e, re_, False)


# --- 1. data the package relies on ---------------------------------------------------------------------------------
check("DeI json: Rom_General is role general with category cavalry (mounted)",
      DB.get("Rom_General").get("role") == "general" and DB.get("Rom_General").get("category") == "cavalry",
      DB.get("Rom_General").get("category"))
check("DeI json: Gre_Hoplites is a spear unit", T.is_spear(DB.get("Gre_Hoplites"), DB.role_of(HOP)))

# --- 2. old_stat reproduces matchup's pa - pe exactly ---------------------------------------------------------------
check("old stat exact: General vs Royal (equal men, no rule) leaves 0", abs(stat_rest(GEN, ROY)) < 1e-9,
      stat_rest(GEN, ROY))
check("old stat exact: Royal vs General leaves the general +3", abs(stat_rest(ROY, GEN) - 3.0) < 1e-9,
      stat_rest(ROY, GEN))
check("old stat exact: Royal 75 vs Royal 37 leaves the men term", abs(stat_rest(ROY, ROY37) - 6 * math.log(75 / 37.))
      < 1e-9, stat_rest(ROY, ROY37))


def path_gap(a, e):
    """matchup minus (old stat + men term + GP.rps terms + mass bonus): 0 when GP2b reproduces every term."""
    ra, re_ = TAC.eff_role(a), TAC.eff_role(e)
    da, de = DB.get(a["type"]), DB.get(e["type"])
    men = 6 * math.log(a["men"] * (da.get("hp") or 60) / float(e["men"] * (de.get("hp") or 60)))
    mass = T.LG.mass_bonus(da, ra, de, re_) if T.LARGE_ON else 0
    return T.matchup(DB, a, ra, e, re_) - (GP.stat(DB, a, ra, e, re_, False) + men + sum(GP.rps(da, ra, de, re_)) + mass)


gaps = [path_gap(a, e) for a, e in ((ROY, EPI), (EPI, ROY), (ROY, ARC), (GAL, ARC), (ROY, GEN), (ROY, HOP))]
check("GP2b old path exact: stat + men + rps (spear, missile, general) + mass equals matchup for 6 pairs",
      max(abs(x) for x in gaps) < 1e-9 and GP.rps(DB.get("Gre_Royal_Cav"), "shock_cav", DB.get(EPI["type"]),
                                                    TAC.eff_role(EPI))[0] == -15, gaps)

# --- 3. GP2 on: the owner's battle ----------------------------------------------------------------------------------
GP.GP2_ON = True
g, c = r(GEN, ROY), r(CAMP, ROY)
grp = (g + c) * GP.flank(2, 1)
print("      GP2 on: General %.3f, Campanian %.3f, group %.3f" % (g, c, grp))
check("GP2: Rom_General vs Gre_Royal_Cav 75v75 in 0.95..1.15", 0.95 <= g <= 1.15, g)
check("GP2: AOR_9_Campanian_Cav vs Gre_Royal_Cav 75v75 in 0.62..0.80", 0.62 <= c <= 0.80, c)
check("GP2: group (sum x flank 2v1) at least 2.0 (owner: the general joins the cavalry group)", grp >= 2.0, grp)
DB2 = T.UnitDB(data={"G": dict(DB.get("Rom_General")), "Gf": dict(DB.get("Rom_General"), category="inf_melee"),
                     "R": dict(DB.get("Gre_Royal_Cav"))})
wr = DB.get("Gre_Royal_Cav")["weapon"]
d_mount = GP.stat(DB2, {"type": "G"}, "general", {"type": "R"}, "shock_cav", True)     - GP.stat(DB2, {"type": "Gf"}, "general", {"type": "R"}, "shock_cav", True)
check("GP2: against a mounted general the attacker's v_cav applies (foot general keeps v_inf)",
      abs(d_mount - (wr.get("v_inf", 0) - wr.get("v_cav", 0))) < 1e-9, d_mount)
check("GP2: men term intact (same unit 75 vs 37 men about x2)", 1.9 <= r(ROY, ROY37) <= 2.1, r(ROY, ROY37))
ep, ga = r(ROY, EPI), r(ROY, GAL)
print("      GP2b on: Royal vs Epirus light hoplites 150 %.3f, vs Gallic legionaries 120 %.3f" % (ep, ga))
check("GP2b owner test: Royal 75 vs Gre_Light_Hoplites_Epirus 150 in 0.80..1.25", 0.80 <= ep <= 1.25, ep)
check("GP2b: Royal 75 vs 3c_Gal_Gallic_Legionaries 120 above 1.5 (rider beats non-spear foot)", ga > 1.5, ga)
DB3 = T.UnitDB(data={"R": dict(DB.get("Gre_Royal_Cav")), "R10": dict(DB.get("Gre_Royal_Cav"),
                     charge=DB.get("Gre_Royal_Cav")["charge"] + 10), "F": dict(DB.get(GAL["type"]))})
T3 = Tac()
T3.db, T3.eff_role = DB3, lambda u: DB3.role_of(u)
d_foot = GP.edge(T3, {"id": "x", "type": "R10", "men": 75}, {"id": "y", "type": "F", "men": 120})     - GP.edge(T3, {"id": "x", "type": "R", "men": 75}, {"id": "y", "type": "F", "men": 120})
d_cav = GP.edge(T3, {"id": "x", "type": "R10", "men": 75}, {"id": "y", "type": "R", "men": 75})     - GP.edge(T3, {"id": "x", "type": "R", "men": 75}, {"id": "y", "type": "R", "men": 75})
check("GP2b charge: +10 charge is +1.2 against foot (0.12) and +0.3 against cavalry (0.03)",
      abs(d_foot - 1.2) < 1e-9 and abs(d_cav - 0.3) < 1e-9, (d_foot, d_cav))
check("GP2: H1 break discount intact (enemy at score 100 doubles the ratio)",
      abs(r(GEN, ROY, Tac({"E1.1": 100})) - 2 * g) < 1e-6, r(GEN, ROY, Tac({"E1.1": 100})))

# --- 4. flank by unit count -----------------------------------------------------------------------------------------
check("flank: 1v1 = 1.0, 2v1 = 1.2, 3v1 = 1.2, 3v2 = 1.1, 1v2 = 1/1.2 (symmetric)", GP.flank(1, 1) == 1.0
      and abs(GP.flank(2, 1) - 1.2) < 1e-9 and abs(GP.flank(3, 1) - 1.2) < 1e-9 and abs(GP.flank(3, 2) - 1.1) < 1e-9
      and abs(GP.flank(1, 2) - 1 / 1.2) < 1e-9, (GP.flank(2, 1), GP.flank(3, 1), GP.flank(3, 2), GP.flank(1, 2)))
check("flank: bad counts give 1.0", GP.flank(0, 1) == 1.0 and GP.flank(2, 0) == 1.0 and GP.flank(None, 1) == 1.0)
WEAK = unit("A1.3", "AOR_9_Campanian_Cav", 15)
TW = Tac(init_men={"A1.1": 75, "A1.3": 75, "E1.1": 75})
check("GP2b flank minimum: a rider at 15 of 75 start men does not count (General + weak rider vs Royal 1.0)",
      GP.count(TW, [GEN, WEAK]) == 1 and GP.flank_u(TW, [GEN, WEAK], [ROY]) == 1.0
      and abs(GP.flank_u(TW, [GEN, dict(WEAK, men=25)], [ROY]) - 1.2) < 1e-9
      and abs(GP.flank_u(TW, [GEN, CAMP], [dict(ROY, men=10)]) - 1.2) < 1e-9,
      (GP.count(TW, [GEN, WEAK]), GP.flank_u(TW, [GEN, WEAK], [ROY])))


class Ctx:
    def ratio(self, a, e):
        return GP.ratio(TAC, a, e)


CM = __import__("twai_cmdcav")
v = CM.value(Ctx(), [GEN, CAMP], [ROY])
check("CMD4a group value: General + Campanian vs Royal at least 2.0 with GP2", v >= 2.0, v)

# --- 5. GP2 off: exactly as before ----------------------------------------------------------------------------------
GP.GP2_ON = False
g0, c0 = r(GEN, ROY), r(CAMP, ROY)
print("      GP2 off: General %.3f, Campanian %.3f" % (g0, c0))
check("GP2 off: General 0.65 (+-0.02) as before", abs(g0 - 0.65) <= 0.02, g0)
check("GP2 off: Campanian 0.32 (+-0.02) as before", abs(c0 - 0.32) <= 0.02, c0)
check("GP2 off: flank is 1.0 for every count, count() is len", GP.flank(2, 1) == 1.0 and GP.flank(1, 3) == 1.0
      and GP.count(TW, [GEN, WEAK]) == 2)
old = (T.matchup(DB, GEN, "general", ROY, "shock_cav") + 0.12 * (DB.get("Rom_General")["charge"]
       - DB.get("Gre_Royal_Cav")["charge"]) + 0.1 * (DB.get("Rom_General")["morale"] - DB.get("Gre_Royal_Cav")["morale"]))
check("GP2 off: edge equals matchup + charge 0.12 + morale (old formula)", abs(GP.edge(TAC, GEN, ROY) - old) < 1e-9,
      (GP.edge(TAC, GEN, ROY), old))
check("GP2 off: CMD4a group value is the plain sum", abs(CM.value(Ctx(), [GEN, CAMP], [ROY]) - (g0 + c0)) < 1e-9)
GP.GP2_ON = GP2_FILE

if fails:
    print("RESULT gp2: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(1)
print("RESULT gp2: OK (0 errors)")
