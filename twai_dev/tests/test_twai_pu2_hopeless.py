"""test_twai_pu2_hopeless.py - PU2 fix 14.12. (owner): no TWAI rider, the general's unit included, chases ROUTING enemy
units before the battle is hopeless for the PLAYER, judged by TWAI's own hopeless rules (H6 verdict and LOST1) with the
sides swapped (twai_pursuit2.chase_ok, twai_lostcheck.mirror_lost). Evidence: session 20261214_224408, general A2.1 rode
550 m alone after the router E1.26 (AI balance 42 to 46), final writer Tactician.general_strike_target.
Hooks: routing_prey, general_strike_target, twai_genrear._easy, twai_genplus._pick_hunt, twai_pursuit2._apply / chase_for.
Set TWAI_PU2H_OFF=1 to run this file with the switch off: the guards must FAIL then.
Start: python twai_dev/tests/test_twai_pu2_hopeless.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
STR1M = __import__("twai_strength")
STR1_OLD, STR1M.STR1_ON = STR1M.STR1_ON, False   # STR1 07.12.: the GN1 scenes below were built on the old cost forecast
import copy
import json
import os

import twai_cmdcav as C4
import twai_genplus as GNP
import twai_genrear as GR3
import twai_giveup as GU
import twai_lostcheck as LC
import twai_pursuit2 as P2
import twai_tactics as T
import twai_verdict as VD

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
OFF = os.environ.get("TWAI_PU2H_OFF") == "1"
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


SAVE = (P2.PU2_ON, C4.CMD4_ON, T.H1_ON, T.H5_ON, GR3.GEN3_ON, GU.GU2_LOSS_MIN, GU.GU2_LOSS_ON, GU.GU2_CONTACT_ON)
P2.PU2_ON = C4.CMD4_ON = True
T.H1_ON = False
DEFAULT_ON = P2.PU2_PLAYER_HOPELESS_ON   # the shipped default, read before this file sets the switch
P2.PU2_PLAYER_HOPELESS_ON = not OFF


def pu2(logs):
    return [x for x in logs if x.startswith("PU2")]


# ------------------------------------------------------------------------------------------------ indicator frames
def side(fight, rout=0.0, dead=0.0, power=None, free=None, general=True):
    return {"fight": fight, "rout": rout, "rout_full": 0.0, "dead": dead, "free": fight if free is None else free,
            "body": 50.0, "coh": 60.0, "general": general, "general_had": True,
            "power": float(fight if power is None else power)}


def frame(ai, pl, bal, ro=0.0, rf=0.0, tr=0.0):
    """twai_verdict indicators (AI view: own = the AI army, foe = the player)."""
    return {"own": ai, "foe": pl, "balance": float(bal), "rate_own": ro, "rate_foe": rf, "trend": tr}


# the session (AI balance 42 / 46, the AI lost 6 to 8 %, the player 14 %): not hopeless for the player
F42 = frame(side(92, 0, 8), side(78, 8, 14), 42.0)
F46 = frame(side(94, 0, 6), side(72, 8, 20), 46.0)
FEVEN = frame(side(70, 0, 30), side(70, 0, 30), 50.0)
# H6 for him: balance 20 (at or below BAL_ROUT 25), his losses 70 % (>= loss_min 60, < LOST1_LOSS_ALL 75)
FH6 = frame(side(95, 0, 5, power=95), side(20, 20, 60, power=20), 80.0)
# LOST1 at once: his losses 76 % (balance 50: H6 does not say lost)
FALL = frame(side(80, 0, 20), side(24, 0, 76), 50.0)
# LOST1 signs: balance 40 (falling from 50), his losses 62.5 %, losses 6x the AI's, the AI's free power above all his
FSIGNS = frame(side(75, 0, 25, power=75), side(25, 25, 50, power=25), 60.0, ro=1.0, rf=6.0)
HIST = [(-100, 100.0, 100.0, 50.0)]   # (tick, own alive, foe alive, balance) of the AI view, 100 s before tick 0

P = "Rom_Principes_Early_Allied"
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": (P, "inf"), "A1.3": (P, "inf"), "A1.4": ("Rom_Equites", "cav"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "A1.6": ("AOR_9_Campanian_Cav", "cav"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": (P, "inf"), "E1.3": (P, "inf"), "E1.4": (P, "inf"),
         "E1.5": ("Gre_Bronze_Shield_Pike", "inf")}
MEN = {"A1.1": 60, "A1.2": 150, "A1.3": 150, "A1.4": 100, "A1.5": 100, "A1.6": 100, "E1.1": 60, "E1.2": 150,
       "E1.3": 40, "E1.4": 80, "E1.5": 150}


def unit(uid, x, z, men=None, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN[uid] if men is None else men,
         "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid.endswith(".1"),
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, kw=None, phase="battle"):
    kw = kw or {}
    us = [unit(k, v[0], v[1], **dict(kw.get(k, {}))) for k, v in pos.items()]
    return {"tick": tick, "phase": phase, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, battle=None, phase="engage"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.5": "hammer_left",
               "A1.6": "hammer_right"}
    t.phase, t.phase_since, t.step_since = phase, 0, 0
    t.battle = battle or {"kind": "field", "ai": "attacker"}
    t.init_men = dict(MEN)
    return t


def set_ind(t, ind, hist=(), contact=True):
    """The verdict's last indicators as the engine would hold them."""
    t.verdict.ind = copy.deepcopy(ind) if ind is not None else None
    t.verdict.hist = list(hist)
    t.verdict.contact_ok = contact


def pre_open(t, open_=True):
    t.__dict__["_pu2"] = {"tick": None, "job": {}, "err": False,
                          "ph": {"tick": None, "open": open_, "t6": None, "lost": {}, "said": None}}


def run_ticks(t, st, ind, n, first=0, hist=HIST, contact=True):
    """chase_ok for n ticks first..first+n-1 with the same indicators; returns the answers."""
    out = []
    for k in range(first, first + n):
        set_ind(t, ind, hist, contact)
        out.append(P2.chase_ok(t, dict(st, tick=k)))
    return out


# stage for the predicate: AI units A1.2 (line), E1.x the player (E1.1 his general)
PLAIN = {"A1.2": (-40, 0), "A1.3": (40, 0), "E1.1": (0, 60), "E1.5": (-60, 70)}


def stage(kw=None, pos=PLAIN):
    return scene(0, pos, kw)


# ------------------------------------------------------------------------------------------------ 1. predicate
print("--- 1. chase_ok: the player is not hopeless in the session, hopeless by H6 or LOST1 mirrored")
st = stage({"E1.1": {"men": 20}, "E1.5": {"men": 30}})   # his units are worn: no fresh veto
lg = []
t = tactician(lg)
a = run_ticks(t, st, F42, 30) + run_ticks(t, st, F46, 30, first=30)
c1 = not any(a) and not lg   # the session values (AI balance 42, then 46): closed for 60 ticks, no router, no line
lg = []
t = tactician(lg)
rt = scene(0, dict(PLAIN, **{"E1.3": (0, 200)}), {"E1.3": {"routing": True}, "E1.1": {"men": 20}, "E1.5": {"men": 30}})
a = run_ticks(t, rt, F42, 62)
say = [x for x in lg if x.startswith("PU2: no chase of routers: player not hopeless")]
check("1 the session values (AI balance 42, then 46): closed for 60 ticks; with a router in sight the 'no chase of routers' "
      "line (his balance 58, losses 18 %, level) comes every 30 s only, none without a router",
      c1 and not any(a) and len(say) == 3 and "his balance 58" in say[0] and "his losses 18 %" in say[0]
      and "his level" in say[0], (len(say), say[:1]))
lg = []
t = tactician(lg)
a14 = run_ticks(t, st, FH6, 15)
c3 = not any(a14)
a15 = run_ticks(t, st, FH6, 1, first=15)
op = [x for x in lg if x.startswith("PU2: player hopeless")]
check("2 mirrored H6 lost: 14 ticks (0 to 14) closed, at tick 15 (VD.HOLD_S in a row) open, one log line with H6, "
      "his balance 20 and his losses 70 %", c3 and a15 == [True] and VD.HOLD_S == 15 and len(op) == 1 and "(H6 lost, his balance 20, his losses 70 %)" in op[0]
      and op[0].endswith("cavalry may chase routers"), (a15, op))
a = run_ticks(t, st, FEVEN, 20, first=16)
c5 = all(a) and len([x for x in lg if x.startswith("PU2: player hopeless")]) == 1
lg = []
t = tactician(lg)
a = run_ticks(t, st, FH6, 14) + run_ticks(t, st, FEVEN, 1, first=14) + run_ticks(t, st, FH6, 14, first=15)
check("3 sticky: the player recovers (even frame), the gate stays open, no second log line; the H6 hold clock "
      "restarts when the verdict is not lost in between (14 + break + 14 ticks: closed)", c5 and not any(a), (c5, a))
lg = []
t = tactician(lg)
a = run_ticks(t, st, FALL, 1)
op = [x for x in lg if x.startswith("PU2: player hopeless")]
check("4 his losses 76 % (LOST1_LOSS_ALL 75): open at once, text says LOST1",
      a == [True] and len(op) == 1 and "(LOST1 losses 76 % at or above 75 %, his balance 50, his losses 76 %)" in op[0],
      (a, op))
lg = []
t = tactician(lg)
a44 = run_ticks(t, st, FSIGNS, 45)
c8 = not any(a44)
a45 = run_ticks(t, st, FSIGNS, 1, first=45)
op = [x for x in lg if x.startswith("PU2: player hopeless")]
check("5 three mirrored signs: held 44 s (ticks 0 to 44) closed, at 45 s (LOST1_HOLD_S) open, the log names the signs",
      c8 and a45 == [True] and LC.LOST1_HOLD_S == 45
      and len(op) == 1 and "LOST1 signs: " in op[0] and "balance 40 falling" in op[0], (a45, op))
t_s = tactician([])
set_ind(t_s, FSIGNS, HIST)
s_e = LC.signs(t_s, st, None, {"l1": {"A1.2", "A1.9"}}, 0, "lines broken (test)", "E",
               {"own": FSIGNS["foe"], "foe": FSIGNS["own"], "balance": 40.0, "rate_own": 6.0, "rate_foe": 1.0, "trend": 0.0})
check("6 sign 3 (lines broken, the AI's own CMD1 board) is skipped for him even when the AI's lines are broken; "
      "sign 1, 2, 4, 5 hold", not any("line" in x for x in s_e) and len(s_e) == 4, s_e)

print("--- 2. vetoes, profile, gates, errors")
GEN_BAL = frame(side(75, 0, 25, power=75), side(25, 25, 50, power=25), 55.0, ro=1.0, rf=6.0)   # his balance 45
lg = []
t = tactician(lg)
a = run_ticks(t, scene(0, PLAIN, {"E1.1": {"men": 75}, "E1.5": {"men": 30}}), GEN_BAL, 60, hist=())
c11 = not any(a)
t = tactician([])
a = run_ticks(t, scene(0, {"A1.2": (-40, 0), "E1.5": (-60, 70)}, {"E1.5": {"men": 30}}), GEN_BAL, 46, hist=())
check("7 mirrored general veto: his general E1.1 fights at his balance 45: closed for 60 s; the same without his general "
      "on the field (sign 7: gone): open at 45 s", c11 and a[44] is False and a[45] is True, (c11, a[44], a[45]))
FRESH = frame(side(75, 0, 25, power=75), side(25, 25, 50, power=25), 56.0, ro=1.0, rf=6.0)   # his balance 44
fresh_pos = {"A1.2": (-40, 0), "E1.5": (-60, 70)}
lg = []
t = tactician(lg)
a = run_ticks(t, scene(0, fresh_pos, {"A1.2": {"men": 30}}), FRESH, 60, hist=())
c13 = (not any(a) and LC.fresh_veto(t, scene(0, fresh_pos, {"A1.2": {"men": 30}}), "E")
      and LC.fresh_veto(t, scene(0, fresh_pos, {"E1.5": {"men": 40}}), "E") is None)
t = tactician([])
a = run_ticks(t, scene(0, fresh_pos, {"E1.5": {"men": 40}}), FRESH, 46, hist=())
check("8 mirrored fresh veto: his fresh pikes E1.5 (150 men) against the AI's worn A1.2 (ratio 0.7): closed 60 s; "
      "without a fresh unit of his (E1.5 at 40 of 150 men): open at 45 s", c13 and a[44] is False and a[45] is True,
      (c13, a[44], a[45]))
GU.GU2_LOSS_MIN = {("field", "attack"): 61.0, ("field", "defend"): 99.0}
t = tactician([], {"kind": "field", "ai": "defender"})
a = run_ticks(t, st, FH6, 16)
t2 = tactician([], {"kind": "field", "ai": "attacker"})
a2 = run_ticks(t2, st, FH6, 60)
GU.GU2_LOSS_MIN = SAVE[5]
check("9 his profile is swapped: AI defender = he attacks (loss_min 61): H6 lost at 70 %; AI attacker = he defends "
      "(loss_min 99): never", a[14] is False and a[15] is True and not any(a2), (a[14:], a2[-2:]))
t = tactician([])
a = run_ticks(t, st, FH6, 40, contact=False) + run_ticks(t, st, FALL, 40, first=40, contact=False)
c16 = not any(a)
t = tactician([], phase="setup")
a = run_ticks(t, st, FALL, 3)
c17 = not any(a)
t = tactician([], {"kind": "siege", "ai": "attacker"})
a = run_ticks(t, st, FALL, 3)
check("10 gates: closed before the first contact (GU2 contact_ok False, H6 and 76 % frames); the LOST1 side only in "
      "phase engage or pursuit; not for a player whose profile holds (the AI attacks a city, he defends)",
      c16 and c17 and not any(a), (c16, c17, a))
errs = []
for name, bad in (("None", None), ("empty", {}), ("no rates", {"own": F42["own"], "foe": F42["foe"], "balance": 42.0})):
    lg = []
    t = tactician(lg)
    try:
        a = run_ticks(t, st, bad, 3)
    except Exception as e:  # noqa: BLE001
        a = [e]
    if any(a) or any(x.startswith("PU2 error") for x in lg):
        errs.append((name, a, lg))
lg = []
t = tactician(lg)
set_ind(t, FH6, HIST)
t.verdict.broken = True
a = [P2.chase_ok(t, dict(st, tick=k)) for k in range(20)]
c19 = not errs and not any(a) and not any(x.startswith("PU2 error") for x in lg)
lg = []
t = tactician(lg)
bad = copy.deepcopy(FH6)
del bad["foe"]
bad["rate_own"] = 0.0
a = run_ticks(t, st, bad, 3)
check("11 verdict ind None, empty, without rates, or broken: closed, no exception, no error line; a malformed dict: "
      "closed, the 'PU2 error' line once", c19 and not any(a) and len([x for x in lg if x.startswith("PU2 error")]) == 1,
      (c19, a, lg))
t = tactician([])
a = run_ticks(t, st, FH6, 20)
a_back = run_ticks(t, st, F42, 3, first=2)
check("12 time goes back (a new battle): the memory is reset, the gate closed again", a[-1] is True
      and not any(a_back), (a[-1], a_back))
LC_A = LC.signs(tactician([]), st, None, {}, 0, None)
t = tactician([])
set_ind(t, FSIGNS, HIST)
check("13 LOST1 for the AI's own side is unchanged: default side == side A, _bal_then side E = 100 - side A",
      LC_A == LC.signs(tactician([]), st, None, {}, 0, None, "A") and LC._bal_then(t, 5, "A") == 50.0
      and LC._bal_then(t, 5, "E") == 50.0 and LC._bal_then(t, 5) == 50.0, LC_A)

# ------------------------------------------------------------------------------------------------ 3. the paths
print("--- 3. the paths that send riders after routers, gate closed and open")
S1 = {"A1.1": (0, -70), "A1.2": (-40, 0), "A1.3": (40, 0), "A1.4": (-100, 60), "E1.3": (-80, 150), "E1.4": (50, 250)}
KW = {"E1.3": {"routing": True}, "E1.4": {"routing": True}}
GROUPS = [{"name": "Hammer left A1.4", "units": ["A1.4"], "task": "move", "to": [-100.0, 100.0], "shape": "free",
           "positions": [{"unit": "A1.4", "x": -100.0, "z": 100.0}]},
          {"name": "General", "units": ["A1.1"], "task": "move", "to": [0.0, -70.0], "shape": "free",
           "positions": [{"unit": "A1.1", "x": 0.0, "z": -70.0}]},
          {"name": "Line 1", "units": ["A1.2", "A1.3"], "task": "halt"}]


def run_pu2(t, st):
    gs = copy.deepcopy(GROUPS)
    C4.apply(t, st, gs, t.foes(st))
    return gs


def chase(gs, uid):
    g = next((g for g in gs if uid in (g.get("units") or ())), None) or {}
    return g.get("target") if g.get("pursue") and g.get("name") == "Pursuit %s" % uid else None


lg = []
t = tactician(lg)
pre_open(t, False)
st1 = scene(100, S1, KW)
t.observe(st1)
u = st1["by_id"]["A1.4"]
p_closed = t.routing_prey(st1, u, t.foes(st1), 300)
pre_open(t, True)
p_open = t.routing_prey(st1, u, t.foes(st1), 300)
check("14 routing_prey (hammer 'Pursuit', general 'General pursues', F3): None while the gate is closed, a router when open",
      p_closed is None and p_open is not None and p_open.get("routing"), (p_closed, p_open))

GST = {"A1.1": (60, -120), "A1.2": (-150, -20), "A1.3": (-220, -20), "E1.4": (60, -60), "E1.5": (-150, 0)}
LUC = {"type": "AOR_10_Sicily_Lucanian_Light_Infantry", "kind": "ranged"}   # no spear unit: the old strike rule takes it
GKW = {"E1.4": dict(LUC, routing=True)}
T.H5_ON = GR3.GEN3_ON = False   # the old strike rules decide here (H5 and GEN3 pass); their own paths are not touched


def gen_t(open_, kw, tick=0, pos=GST):
    lgx = []
    tx = tactician(lgx)
    tx.anchor, tx.face = (20.0, -60.0), (20.0, 300.0)
    tx.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1"}
    pre_open(tx, open_)
    sx = scene(tick, pos, kw)
    tx.tick = tick
    tx.observe(sx)
    return tx, sx, lgx


tx, sx, lgx = gen_t(False, GKW)
gs_c = tx.general_strike_target(sx, sx["by_id"]["A1.1"], tx.foes(sx), tx.own(sx))
tx, sx, lgx_o = gen_t(True, GKW)
gs_o = tx.general_strike_target(sx, sx["by_id"]["A1.1"], tx.foes(sx), tx.own(sx))
tx, sx, lgx_s = gen_t(False, {"E1.4": dict(LUC, ammo=0.0)})
gs_s = tx.general_strike_target(sx, sx["by_id"]["A1.1"], tx.foes(sx), tx.own(sx))
c14 = (gs_c is None and gs_o is not None and gs_o["id"] == "E1.4" and gs_s is not None and gs_s["id"] == "E1.4"
       and not any("strike on" in x for x in lgx))

# the committed strike (a router chosen earlier) is dropped as soon as the gate is closed
tx, sx, _l = gen_t(True, GKW)
tx.general_strike_target(sx, sx["by_id"]["A1.1"], tx.foes(sx), tx.own(sx))
sx2 = scene(2, GST, GKW)
tx.tick = 2
tx.observe(sx2)
pre_open(tx, False)
keep_c = tx.general_strike_target(sx2, sx2["by_id"]["A1.1"], tx.foes(sx2), tx.own(sx2))
check("15 general_strike_target: no router while the gate is closed, the router when open, a lone skirmisher "
      "(no ammunition, not routing) still; a running strike on a router (ok_t keep path) ends when the gate closes",
      c14 and keep_c is None, (gs_c, gs_o, gs_s, keep_c))

tx, sx, _l = gen_t(False, GKW)
now = sx["tick"]
g = sx["by_id"]["A1.1"]
e_c = GR3._easy(tx, sx, g, tx.foes(sx), tx.own(sx), now)
tx, sx, _l = gen_t(True, GKW)
e_o = GR3._easy(tx, sx, sx["by_id"]["A1.1"], tx.foes(sx), tx.own(sx), now)
check("16 GEN3 _easy (the prey it yields to): None for a router while closed, the router when open",
      e_c is None and e_o is not None and e_o["id"] == "E1.4", (e_c, e_o))

HUNT = {"A1.1": (60, -120), "A1.2": (-150, -20), "A1.3": (-220, -20), "E1.4": (60, 0), "E1.5": (-150, 0)}
tx, sx, _l = gen_t(False, GKW, pos=HUNT)
h_c = GNP._pick_hunt(tx, sx, sx["by_id"]["A1.1"], tx.foes(sx), tx.own(sx), 0)
tx, sx, _l = gen_t(True, GKW, pos=HUNT)
h_o = GNP._pick_hunt(tx, sx, sx["by_id"]["A1.1"], tx.foes(sx), tx.own(sx), 0)
check("17 GN1 _pick_hunt (job 'hunt', pursue True): None while closed, the router when open",
      h_c is None and h_o is not None and h_o[0]["id"] == "E1.4", (h_c, h_o))

lg = []
t = tactician(lg, phase="pursuit")
pre_open(t, True)
st1 = scene(100, S1, KW)
gs = run_pu2(t, st1)
rides = chase(gs, "A1.4") in ("E1.3", "E1.4") and any("PU2: cavalry A1.4 rides down" in x for x in lg)
cf_o = P2.chase_for(t, scene(101, S1, KW), "A1.4")
pre_open(t, False)
t.__dict__["_pu2"]["job"] = {"A1.4": "E1.4"}
gs_c = run_pu2(t, scene(102, S1, KW))
cf_c = P2.chase_for(t, scene(103, S1, KW), "A1.4")
t2 = tactician([], phase="pursuit")
gs_c2 = run_pu2(t2, scene(104, S1, KW))
check("18 twai_pursuit2: gate open: A1.4 rides down a router (chase_for gives E1.4); gate closed: a running chase is "
      "dropped ('player not hopeless'), no Pursuit group, chase_for None",
      rides and cf_o is not None and cf_o["id"] == "E1.4" and chase(gs_c, "A1.4") is None and cf_c is None
      and chase(gs_c2, "A1.4") is None and not any(g_.get("pursue") for g_ in gs_c2)
      and any("PU2: cavalry A1.4 leaves E1.4 (player not hopeless)" in x for x in lg), (rides, cf_o, cf_c, pu2(lg)))

# attacks on NON-routing enemy riders or generals are not touched by the gate (GN1 duel and 2 against 1; CS1 itself: test_twai_cs1)
GNP_OLD = (GNP.GN1_ON, GNP.GN1F_ON, __import__("twai_genradius").GN2_ON)
GNP.GN1_ON, GNP.GN1F_ON, __import__("twai_genradius").GN2_ON = True, False, False
DUEL = {"A1.1": (60, -120), "A1.2": (-150, -20), "A1.3": (-220, -20), "E1.1": (60, -60), "E1.5": (-150, 0)}
tx, sx, _l = gen_t(False, {"E1.1": {"men": 30}, "A1.1": {"men": 75}}, pos=DUEL)
duel = GNP.general_group(tx, sx, sx["by_id"]["A1.1"], tx.foes(sx))
GNP.GN1_ON, GNP.GN1F_ON, __import__("twai_genradius").GN2_ON = GNP_OLD
check("19 GN1 duel: the general attacks the weak enemy GENERAL E1.1 (not routing) with the gate closed as before",
      duel is not None and duel.get("target") == "E1.1" and duel.get("name") == "General GN1 enemy general", duel)

# ------------------------------------------------------------------------------------------------ 4. full steps
print("--- 4. FULL STEP guard (KNOWN_FIXES: general chased routers alone at min 22, session 20261214_224408)")
FS = {"A1.1": (60, -120), "A1.2": (-150, -20), "A1.3": (-220, -20), "A1.4": (-100, 60), "E1.4": (60, -60),
      "E1.3": (-80, 150), "E1.5": (-150, 0)}
FKW = {"E1.4": {"routing": True}, "E1.3": {"routing": True}}


def steps(open_, n=4, on=True, kw=FKW, pos=FS):
    P2.PU2_PLAYER_HOPELESS_ON = on and not OFF
    lgx = []
    tx = tactician(lgx)
    tx.anchor, tx.face = (20.0, -60.0), (20.0, 300.0)
    if open_ is not None:
        pre_open(tx, open_)
    out = []
    for k in range(n):
        tx.step(scene(300 + k, pos, kw))
        out.append(json.dumps(tx.last_groups, sort_keys=True, default=str))
    P2.PU2_PLAYER_HOPELESS_ON = not OFF
    return tx, out, lgx


def chasers(tx, ids=("E1.3", "E1.4")):
    return [g_ for g_ in tx.last_groups if g_.get("task") == "attack" and g_.get("target") in ids and g_.get("pursue")]


def strikes(tx, ids=("E1.3", "E1.4")):
    return [g_ for g_ in tx.last_groups if g_.get("target") in ids and "A1.1" in (g_.get("units") or ())]


t_c, o_c, l_c = steps(None)
t_o, o_o, l_o = steps(True)
t_off, o_off, l_off = steps(None, on=False)
c30 = not chasers(t_c) and not strikes(t_c) and not any("rror" in x for x in l_c)
check("20 full step, same scene: with the gate open or the switch off (the old code) the router IS chased (the guard bites)",
      bool(chasers(t_o) or strikes(t_o)) and bool(chasers(t_off) or strikes(t_off)),
      ([g_["name"] for g_ in t_o.last_groups], [g_["name"] for g_ in t_off.last_groups]))
check("21 full step, 4 ticks, routers, gate closed (natural verdict): no group with pursue True on a routing target, "
      "no group of the general on one, no error line; the general keeps a normal job (a group of his own)",
      c30 and any("A1.1" in (g_.get("units") or ()) for g_ in t_c.last_groups),
      ([g_["name"] for g_ in t_c.last_groups], [x for x in l_c if "rror" in x][:2]))
check("22 switch off: the groups are identical, tick by tick, to the gate pre-set open (the old behaviour); no PU2 "
      "player line, no 'ph' state", o_off == o_o and not [x for x in l_off if "player" in x and x.startswith("PU2")]
      and "ph" not in (t_off.__dict__.get("_pu2") or {}), ([k for k in range(len(o_off)) if o_off[k] != o_o[k]],
                                                          pu2(l_off)[:2], t_off.__dict__.get("_pu2")))

# the full step with the rule that opens it: the player is lost for real (all of his units gone / routing)
P2.PU2_PLAYER_HOPELESS_ON = not OFF
lg = []
tz = tactician(lg)
tz.anchor, tz.face = (20.0, -60.0), (20.0, 300.0)
LOSTKW = {"E1.4": {"routing": True}, "E1.3": {"routing": True}, "E1.5": {"routing": True, "men": 30},
          "E1.2": {"routing": True}, "E1.1": {"routing": True}}
LOSTPOS = dict(FS, **{"E1.1": (-300, 300), "E1.2": (-320, 300), "E1.5": (-150, 0)})
for k in range(170):   # routing for 60 s counts as lost for good; GU2: no hopeless before first contact + 120 s
    tz.step(scene(300 + k, LOSTPOS, LOSTKW))
check("23 full step with the player's army routing: his H6 is lost, the gate opens by itself (log line once), no error",
      len([x for x in lg if x.startswith("PU2: player hopeless")]) == 1 and not any("rror" in x for x in lg),
      ([x for x in lg if x.startswith("PU2")][:3], tz.verdict.level, (tz.verdict.ind or {}).get("balance")))

# ------------------------------------------------------------------------------------------------ 5. names, switch
print("--- 5. KF1, names, defaults")
CODE = os.path.join(MOD_CODE)
bad_mod = []
for fn in sorted(os.listdir(CODE)):
    if fn.endswith(".py") and fn != "twai_pursuit2.py":
        src = open(os.path.join(CODE, fn), encoding="utf-8", errors="replace").read()
        if "PU2: player hopeless" in src or "PU2: no chase of routers" in src:
            bad_mod.append(fn)
check("24 KF1: the two new 'PU2:' lines are written by twai_pursuit2 only; default: switch on, gap 10 s, 'no chase' "
      "line every 30 s; the switch name is unique", not bad_mod and DEFAULT_ON is True and P2.PU2_PH_GAP_S == 10 and P2.PU2_PH_SAY_S == 30
      and sum(1 for fn in os.listdir(CODE) if fn.endswith(".py")
              and "PU2_PLAYER_HOPELESS_ON" in open(os.path.join(CODE, fn), encoding="utf-8", errors="replace").read()) == 1,
      (bad_mod, DEFAULT_ON))

(P2.PU2_ON, C4.CMD4_ON, T.H1_ON, T.H5_ON, GR3.GEN3_ON, GU.GU2_LOSS_MIN, GU.GU2_LOSS_ON, GU.GU2_CONTACT_ON) = SAVE
print("PU2 hopeless: %d checks, %d fails" % (count[0], len(fails)))
raise SystemExit(len(fails))
