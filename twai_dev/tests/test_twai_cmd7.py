"""test_twai_cmd7.py - CMD7a (twai_cmdmiss.py): the missile leader shoots and stands for the sector goal (Plan_CMD7.md
section 4). Hand-built CMD1 boards and a small fake tactician for the rules (positions in metres, the line faces +z
from the anchor (0, 0), +x is the right, the engine line ends at x -130 and +130), the real Tactician for the switch.
Start: python twai_dev\tests\test_twai_cmd7.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import sys

import twai_cmdmiss as CM7
import twai_command as CMD
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SAVE = (CM7.CMD7A_ON, CMD.CMD1_ON, T.H1_ON)
CM7.CMD7A_ON = CMD.CMD1_ON = True   # pinned on (the regression runs it off too), restored at the end
T.H1_ON = False   # the stub H1 below stands in for tac.h1
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- fake tactician and hand boards
class Tac:
    def __init__(self, kind="field"):
        self.anchor, self.face, self.phase = (0.0, 0.0), (0.0, 300.0), "engage"
        self.battle, self.siege, self.db, self.board, self.logs = {"kind": kind}, False, DB, None, []
        self.roles = {}
        self.__dict__["_cmd1"] = {}   # CMD.update creates it; CM7.update is called directly here

    def log(self, s):
        self.logs.append(s)

    @staticmethod
    def alive(u):
        return u["men"] > 0 and not u.get("routing")

    def eff_role(self, u):
        return self.db.role_of(u)

    def axes(self):
        return (0.0, 1.0), (1.0, 0.0)

    def siege_known_def(self):
        return self.siege

    siege_known_att = siege_def = siege_att = lambda self: False


TYPES = {"A1.2": "Rom_Principes_Early_Allied", "A1.3": "Rom_Principes_Early_Allied", "A1.4": "Rom_Principes_Early_Allied",
         "A1.5": "Rom_Principes_Early_Allied", "A1.10": "Rom_Velites", "A1.11": "GAR_Gre_Local_Archers",
         "A1.12": "Rom_Scorpion", "A1.13": "AOR_9_Campanian_Cav", "E1.1": "Gre_Light_Cav",
         "E1.2": "Gal_Shortswordsmen", "E1.3": "Gal_Shortswordsmen", "E1.4": "Gal_Shortswordsmen",
         "E1.5": "Gal_Shortswordsmen", "E1.6": "Gal_Shortswordsmen", "E1.7": "AOR_9_Campanian_Cav"}
BASE = {"A1.2": (-80, 0), "A1.3": (0, 0), "A1.4": (80, 0), "A1.10": (-140, 20), "A1.11": (130, 10),
        "E1.3": (-80, 22), "E1.5": (-110, 50), "E1.4": (80, 60), "E1.6": (150, 80), "E1.2": (0, 20)}
SEC = {"A1.2": "left", "A1.3": "centre", "A1.4": "right", "A1.5": "left", "A1.10": "left", "A1.11": "right",
       "A1.12": "centre", "A1.13": "left", "E1.1": "left", "E1.2": "centre", "E1.3": "left", "E1.4": "right",
       "E1.5": "centre", "E1.6": "right", "E1.7": "left"}
L1 = ("A1.2", "A1.3", "A1.4")
MIS = ("A1.10", "A1.11", "A1.12", "A1.13")
LEFT, RIGHT, C = (-130.0, 10.0), (130.0, 10.0), (0.0, 0.0)


def unit(uid, x, z, **kw):
    typ = TYPES[uid]
    r = DB.role_of({"type": typ})
    u = {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if T.is_cav(r) else "ranged" if T.is_missile(r)
         else "inf", "x": float(x), "z": float(z), "men": 100, "routing": False, "visible": True,
         "ammo": ((DB.get(typ) or {}).get("missile") or {}).get("ammo") if uid in MIS else None}
    u.update(kw)
    return u


def st_at(tick, pos=None, kw=None):
    pos, kw = dict(BASE if pos is None else pos), kw or {}
    us = [unit(k, x, z, **kw.get(k, {})) for k, (x, z) in pos.items()]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}}


def sec(s, cls="even", contact=0, ratio=1.0, riders=()):
    own = [u for u in L1 + MIS + ("A1.5",) if SEC[u] == s]
    return {"own": own, "enemy": [e for e in SEC if e[0] == "E" and SEC[e] == s], "routing": [], "hidden": [],
            "ratio": ratio, "cls": cls, "cls_stable": cls, "contact": contact, "lost": 0,
            "free_riders": [{"id": r, "near": None, "dist": None} for r in riders]}


def board(tick, left=None, centre=None, right=None, main="right", tasks=None, army="hold", stance=None):
    st_ = stance or {"left": "hold", "centre": "pin", "right": "break"}
    return {"tick": tick, "band": [-40, 40],
            "sectors": {"left": left or sec("left"), "centre": centre or sec("centre"), "right": right or sec("right")},
            "formations": {"line1": {"members": list(L1), "units": {u: {"sector": SEC[u]} for u in L1}},
                           "missiles": {"members": list(MIS), "units": {u: {"sector": SEC[u]} for u in MIS}}},
            "goal": {"army": army, "main": main, "sectors": st_, "formations": {}}, "tasks": list(tasks or ())}


def prime(tac, make, t0, n, pos=None):
    """CM7.update on n ticks from t0 with the board make(tick); the hooks then run at t0 + n."""
    for k in range(n):
        b = make(t0 + k)
        tac.board = b
        CM7.update(tac, st_at(t0 + k, pos), b)
    return tac.board


def pk(tac, st, uid, t, spot=LEFT, rng=None):
    u = st["by_id"][uid]
    foes = [e for e in st["units"] if e["side"] == "E"]
    return CM7.pick(tac, st, u, st["by_id"].get(t), spot, foes, rng, C)


def tid(r):
    return (r[0] or {}).get("id") if isinstance(r, tuple) else (r or {}).get("id")


WEAKL = dict(left=sec("left", "weak", 1, 0.55))
print("--- 1 switch off: the engine as before")
TYPES1 = {"A1.1": "Rom_General", "A1.2": "Rom_Principes_Early_Allied", "A1.3": "Rom_Principes_Early_Allied",
          "A1.4": "Gal_Axewarriors", "A1.7": "Rom_Velites", "A1.8": "GAR_Gre_Local_Archers",
          "E1.2": "Gre_Bronze_Shield_Pike", "E1.3": "Syr_Greek_Levies", "E1.5": "Gal_Shortswordsmen"}
ROLES1 = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.7": "missile", "A1.8": "missile"}
POS1 = {"A1.1": (0, -80), "A1.2": (-60, 0), "A1.3": (0, 0), "A1.4": (60, 0), "A1.7": (-40, -40), "A1.8": (40, -40),
        "E1.2": (60, 40), "E1.3": (0, 160), "E1.5": (-60, 200)}


class H1:
    def score(self, uid):
        return None

    level = score

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def run(on, ident=False, ticks=14):
    CM7.CMD7A_ON = on
    keep = (CM7.pick, CM7.guard, CM7.update)
    if ident:   # the engine alone: hooks and extension do nothing
        CM7.pick, CM7.guard, CM7.update = (lambda tac, st, u, t, spot, *a: (t, spot)), (
            lambda tac, st, u, t, spot: t), (lambda tac, st, b: None)
    lg = []
    tt = T.Tactician(DB, log=lg.append)
    tt.anchor, tt.face, tt.front_ref = (0.0, 0.0), (0.0, 300.0), None
    tt.plan, tt.roles = {"intent": "x", "posture": "attack"}, dict(ROLES1)
    tt.phase, tt.phase_since, tt.battle = "engage", 0, {"kind": "field", "ai": "attacker"}
    tt.init_men = {k: 100 for k in POS1}
    tt.gabil.avail, tt.gabil.known, tt.h1 = {}, True, H1()
    out = []
    for k in range(ticks):
        us = []
        for uid, (x, z) in POS1.items():
            r = DB.role_of({"type": TYPES1[uid]})
            us.append({"id": uid, "side": uid[0], "type": TYPES1[uid], "kind": "cav" if T.is_cav(r) else "ranged"
                       if T.is_missile(r) else "inf", "x": float(x), "z": float(z - (10 * k if uid[0] == "E" else 0)),
                       "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 100, "routing": False, "moving": False,
                       "visible": True, "ammo": 10 if uid in ("A1.7", "A1.8") else None, "general": uid == "A1.1",
                       "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False,
                       "ctl": True, "spear": False})
        tt.step({"tick": 300 + k, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us},
                 "buildings": {}})
        out.append((json.dumps(tt.last_groups, sort_keys=True, default=str), json.dumps(tt.notes, sort_keys=True)))
    CM7.pick, CM7.guard, CM7.update = keep
    CM7.CMD7A_ON = True
    return tt, out, lg


t_off, out_off, lg_off = run(False)
t_eng, out_eng, lg_eng = run(True, ident=True)
t_on, out_on, lg_on = run(True)
check("1 switch off: 14 Tactician.step ticks give the same groups and notes as the engine alone",
      out_off == out_eng and any("Missiles" in g for g, _ in out_off),
      [k for k in range(len(out_off)) if out_off[k] != out_eng[k]])
# LAD1 fix 04.12.: tac._rx is LAD1's plan-row registry, filled by MS1/FA1/SW1 and others on what CMD7 changes (no CMD7 state)
attrs = lambda tt: sorted(k for k in vars(tt) if k not in ("board", "_rx") and not k.startswith("_cmd"))   # noqa: E731
check("2 off: no cmd7 memory, no board['missiles'], no CMD7 line; on: board['missiles'] and no new attribute",
      "cmd7" not in (t_off.__dict__.get("_cmd1") or {}) and "missiles" not in (t_off.board or {}) and
      not any(l.startswith("CMD7") for l in lg_off) and "missiles" in (t_on.board or {}) and
      attrs(t_on) == attrs(t_off) and not any(l.startswith("CMD7 error") for l in lg_on),
      (sorted(set(attrs(t_on)) ^ set(attrs(t_off))), [l for l in lg_on if l.startswith("CMD7")][:3]))

print("--- 2 gates: the hooks return their input")
st = st_at(111)
ta = Tac()
r_nob = pk(ta, st, "A1.10", "E1.5")
prime(ta, lambda k: board(k, **WEAKL), 100, 9)       # last update at 108: 3 ticks old at 111
r_old = pk(ta, st, "A1.10", "E1.5")
g_old = CM7.guard(ta, st, st["by_id"]["A1.10"], st["by_id"]["E1.2"], LEFT)
ts = Tac()
prime(ts, lambda k: board(k, **WEAKL), 100, 11)
ts.siege = True
r_sg = pk(ts, st, "A1.10", "E1.5")
check("3 no board, a board 3 ticks old, a siege: pick and guard return the input",
      r_nob == (st["by_id"]["E1.5"], LEFT) and r_old == (st["by_id"]["E1.5"], LEFT) and g_old is st["by_id"]["E1.2"]
      and r_sg == (st["by_id"]["E1.5"], LEFT), (tid(r_nob), tid(r_old), tid(g_old), tid(r_sg)))
res = []
for army, phase in (("pursue", "engage"), ("save the army", "engage"), ("hold", "pursuit")):
    tg = Tac()
    tg.phase = phase
    prime(tg, lambda k: board(k, army=army, **WEAKL), 100, 11)
    res.append((tid(pk(tg, st, "A1.10", "E1.5")), tid(CM7.guard(tg, st, st["by_id"]["A1.10"], st["by_id"]["E1.2"],
                                                                 LEFT))))
check("4 goal 'pursue', 'save the army', phase pursuit: pick and guard return the input",
      res == [("E1.5", "E1.2")] * 3, res)
tf = Tac()
tf.__dict__["_spd1"] = {"ticks": [94, 99, 104, 108]}   # fast forward: 4 to 5 ticks per Python step
prime(tf, lambda k: board(k, **WEAKL), 104, 5)          # last update at 108: 4 ticks old at 112
st112 = st_at(112)
r_ff = pk(tf, st112, "A1.10", "E1.5")
tn = Tac()
prime(tn, lambda k: board(k, **WEAKL), 104, 5)
r_nf = pk(tn, st112, "A1.10", "E1.5")
check("5 fast forward (SPD1 window, as CMD6a): a board 4 ticks old is used; without the step history it is stale",
      tid(r_ff) == "E1.3" and tid(r_nf) == "E1.5", (tid(r_ff), tid(r_nf)))

print("--- 3 to 5 target tiers")
t3 = Tac()
prime(t3, lambda k: board(k, **WEAKL), 100, 11)
r3 = pk(t3, st, "A1.10", "E1.5")
check("6 weak left, line 1 A1.2 in melee with E1.3, the engine takes E1.5 nearer in the centre: tier 1 picks E1.3",
      tid(r3) == "E1.3" and r3[1] == LEFT and any("A1.10 shoots E1.3 (relieve left, weak 0.55)" in l for l in t3.logs),
      (tid(r3), t3.logs[-2:]))
BF1 = [{"by": "BF1", "formation": "line1", "task": "bind", "enemy": "E1.4", "binder": "A1.4", "flankers": [],
        "state": "binding"}]
STANCE_PIN = {"left": "hold", "centre": "pin", "right": "pin"}
t4 = Tac()
prime(t4, lambda k: board(k, tasks=BF1, stance=STANCE_PIN), 100, 11)
r4 = pk(t4, st, "A1.11", "E1.6", RIGHT)
t4b = Tac()
prime(t4b, lambda k: board(k, stance=STANCE_PIN), 100, 11)
t4b.__dict__["_ba2"] = {"tick": 110, "map": {"A1.4": "E1.4", "A1.3": None}}
r4b = pk(t4b, st, "A1.11", "E1.6", RIGHT)
check("7 BF1 binds E1.4 in a pin sector: tier 2 takes E1.4 instead of the engine's E1.6",
      tid(r4) == "E1.4" and (t4.__dict__["_cmd1"]["cmd7"]["units"]["A1.11"]["tier"] == 2), (tid(r4), t4.logs[-2:]))
check("8 only a BA2 block target E1.4 (map 1 tick old) in a pin sector: tier 2", tid(r4b) == "E1.4", tid(r4b))
t5 = Tac()
prime(t5, lambda k: board(k), 100, 11)
r5 = pk(t5, st_at(111, dict(BASE, **{"E1.6": (140, 60)})), "A1.11", "E1.5", RIGHT)   # E1.6 nearest the right end
check("9 main right, E1.6 free there, the engine takes E1.5: tier 3 picks E1.6",
      tid(r5) == "E1.6" and any("A1.11 shoots E1.6 (main right, 1.0)" in l for l in t5.logs), (tid(r5), t5.logs[-2:]))

print("--- 6, 7 friendly fire and corridor")


def grd(tac, pos_u, uid="A1.10", target="E1.2", extra=None):
    p = dict(BASE)
    p[uid] = pos_u
    p.update(extra or {})
    s = st_at(111, p)
    return CM7.guard(tac, s, s["by_id"][uid], s["by_id"][target], LEFT)


t6 = Tac()
prime(t6, lambda k: board(k), 100, 11)
check("10 straight behind own A1.3 in melee with E1.2: guard returns None and logs the refusal",
      grd(t6, (0, -40)) is None and any("A1.10 refuses E1.2 (own A1.3 in the line of fire), to the flank" in l
                                         for l in t6.logs), t6.logs[-2:])


def fresh():   # a refused target rests per shooter: each geometry gets its own leader memory
    tx = Tac()
    prime(tx, lambda k: board(k), 100, 11)
    return tx


check("11 from the line end side (90 degrees) E1.2 passes", tid(grd(fresh(), (-60, 20))) == "E1.2")
tk = fresh()
tk.__dict__["_cmd1"]["cmd7"]["shot"]["A1.11"] = (110, "E1.2")   # the last step shot E1.2: keep angle 65
check("12 from the rear (180 degrees) E1.2 passes; at 70 degrees a new shot is refused, the target already shot kept",
      tid(grd(fresh(), (0, 70))) == "E1.2" and grd(fresh(), (47, 3), uid="A1.11") is None and
      tid(grd(tk, (47, 3), uid="A1.11")) == "E1.2")
SIDE = {"A1.5": (-40, 28)}   # own unit 8 m beside the line of fire, outside the melee
__import__("twai_overranks").CMD7D_ON = False   # CMD7d off: measures CMD7a's 12 m corridor (A1.5 8 m beside the line)
check("13 corridor: own A1.5 8 m beside the line of fire: the javelin is refused",
      grd(fresh(), (-60, 20), extra=SIDE) is None)
__import__("twai_overranks").CMD7D_ON = True
check("14 corridor: bows arc over, the same place passes for the archer",
      tid(grd(t6, (-60, 20), uid="A1.11", extra=SIDE)) == "E1.2")

print("--- 8 to 10 safety and ammunition")
RID = dict(left=sec("left", "weak", 1, 0.55, riders=("E1.1",)))
P8 = dict(BASE, **{"E1.1": (-140, 140)})   # 120 m from A1.10
t8 = Tac()
prime(t8, lambda k: board(k, **RID), 100, 11, P8)
s8 = st_at(111, P8)
r8 = pk(t8, s8, "A1.10", "E1.5")
b8 = prime(t8, lambda k: board(k, **RID), 111, 1, P8)
asks = (b8.get("missiles") or {}).get("asks") or []
check("15 unanswered free rider E1.1 120 m away: pick and spot unchanged, the ask is recorded",
      r8 == (s8["by_id"]["E1.5"], LEFT) and any(a.get("text") == "A1.10 needs cover from E1.1" for a in asks),
      (tid(r8), asks))
got = []
for how in ("cmd4", "escort", "loan"):
    ta8 = Tac()
    prime(ta8, lambda k: board(k, **RID), 100, 11, P8)
    if how == "cmd4":
        ta8.__dict__["_cmd4"] = {"tick": 110, "state": "screen", "ans": {"E1.1"}}
    elif how == "escort":
        ta8.__dict__["mc_escort"] = {"A1.10": "A1.2"}
    else:
        ta8.__dict__["_cmd5"] = {"loans": {"A1.4": {"unit": "A1.4", "to": "A1.10", "threat": "E1.1"}}}
    got.append(tid(pk(ta8, s8, "A1.10", "E1.5")))
check("16 the rider answered by CMD4, an MS1 escort or a CMD5 loan: the leader acts (tier 1 E1.3)",
      got == ["E1.3"] * 3, got)
t9 = Tac()
prime(t9, lambda k: board(k), 100, 11)
pk(t9, st, "A1.11", "E1.5", RIGHT)                                     # 18 arrows seen
prime(t9, lambda k: board(k), 111, 1)
r9 = pk(t9, st_at(112, kw={"A1.11": {"ammo": 5}}), "A1.11", "E1.5", RIGHT)   # 28 %
check("17 ammunition below a third: tier 3 does not replace the engine pick", tid(r9) == "E1.5", tid(r9))
t9b = Tac()
prime(t9b, lambda k: board(k, **WEAKL), 100, 11)
pk(t9b, st, "A1.10", "E1.5")                                           # 6 javelins seen
prime(t9b, lambda k: board(k, **WEAKL), 111, 1)
r9b = pk(t9b, st_at(112, kw={"A1.10": {"ammo": 1}}), "A1.10", "E1.5")   # 17 %
check("18 ammunition below a third: tier 1 still relieves the weak left (E1.3)", tid(r9b) == "E1.3", tid(r9b))
P10 = dict(BASE, **{"E1.7": (-120, 60), "A1.12": (0, -60), "A1.13": (-160, -20)})
t10 = Tac()
prime(t10, lambda k: board(k, **WEAKL), 100, 11, P10)
s10 = st_at(111, P10)
r10 = pk(t10, s10, "A1.10", "E1.7")
check("19 an engine target that is an enemy missile rider (E1.7) is kept although tier 1 has E1.3",
      tid(r10) == "E1.7", tid(r10))
check("20 own artillery and an own missile rider are untouched", pk(t10, s10, "A1.12", "E1.5") ==
      (s10["by_id"]["E1.5"], LEFT) and pk(t10, s10, "A1.13", "E1.5") == (s10["by_id"]["E1.5"], LEFT) and
      CM7.guard(t10, s10, s10["by_id"]["A1.13"], s10["by_id"]["E1.2"], LEFT) is s10["by_id"]["E1.2"])

print("--- 11 focus and firing spot")
P11 = dict(BASE, **{"A1.10": (-130, 10)})


def walk(tac, t0, t1, make, pos, sp=LEFT):
    """Update and pick tick by tick; returns {tick: (target id, spot)}."""
    out = {}
    for k in range(t0, t1):
        s = st_at(k, pos)
        if k > t0:
            out[k] = (tid(pk(tac, s, "A1.10", "E1.5", sp)), tuple(round(v) for v in pk(tac, s, "A1.10", "E1.5", sp)[1]))
        tac.board = make(k)
        CM7.update(tac, s, tac.board)
    return out


t11 = Tac()
w1 = walk(t11, 100, 113, lambda k: board(k), P11)   # main right from 100: focus used at 110 (hook at 111)
near = dict(P11, **{"A1.10": (100, 10)})
w2 = walk(t11, 113, 116, lambda k: board(k), near)
w3 = walk(t11, 116, 140, lambda k: board(k, main="left"), near)
foc = t11.board["missiles"]["focus"]
check("21 focus right: the spot moves to the right end after 10 s, no target until 40 m from it, focus kept 20 s",
      w1[105][1] == (-130, 10) and w1[111] == (None, (130, 10)) and w1[112][0] is None and w2[114][0] is not None
      and w2[114][1] == (130, 10) and any("focus right (main" in l for l in t11.logs) and foc == "left" and
      t11.__dict__["_cmd1"]["cmd7"]["used"][1] >= 130, (w1.get(105), w1.get(111), w1.get(112), w2.get(114), foc))
t11b = Tac()
wb = walk(t11b, 100, 113, lambda k: board(k, centre=sec("centre", contact=2)), P11)
check("22 centre contact 2: no side change (the spot stays at the left end)", wb[112][1] == (-130, 10), wb[112])
P11c = dict(P11, **{"E1.1": (130, 310)})   # 300 m from the right end, 397 m from A1.10
t11c = Tac()
wc = walk(t11c, 100, 113, lambda k: board(k, right=sec("right", riders=("E1.1",))), P11c)
check("23 an unanswered free rider 300 m from the right end: no side change", wc[112][1] == (-130, 10), wc[112])

print("--- 12 log, error and board")
t12 = Tac()
prime(t12, lambda k: board(k, **WEAKL), 100, 11)
for k in range(111, 116):
    s = st_at(k)
    pk(t12, s, "A1.10", "E1.5")
    t12.board = board(k, **WEAKL)
    CM7.update(t12, s, t12.board)
b12 = t12.board.get("missiles") or {}
bad = st_at(116)
bad["by_id"]["A1.10"] = {"id": "A1.10", "type": "Rom_Velites"}   # no position: an error inside
e1, e2 = pk(t12, bad, "A1.10", "E1.5"), pk(t12, bad, "A1.10", "E1.5")
check("24 one 'shoots' line per key in 30 s, one 'CMD7 error' line with the input back, board['missiles'] filled",
      sum("A1.10 shoots E1.3" in l for l in t12.logs) == 1 and sum(l.startswith("CMD7 error") for l in t12.logs) == 1
      and e1 == e2 == (bad["by_id"]["E1.5"], LEFT) and b12.get("focus") == "left" and
      (b12.get("units") or {}).get("A1.10", {}).get("tier") == 1, (t12.logs[-3:], b12))

print("--- 13 no flip after a refusal")
t13 = Tac()
prime(t13, lambda k: board(k, main=None), 100, 11)
P13 = dict(BASE, **{"A1.10": (0, -40)})   # straight behind A1.3: the engine's E1.2 fails the friendly fire test
seq = []
for k in range(111, 117):
    s13 = st_at(k, P13 if k < 116 else dict(BASE, **{"A1.10": (-60, 20)}))   # at 116 the E1.2 shot would pass
    r = pk(t13, s13, "A1.10", "E1.2")
    g = CM7.guard(t13, s13, s13["by_id"]["A1.10"], s13["by_id"]["E1.2"], LEFT)   # MS3 hands E1.2 back
    seq.append((tid(r), tid(g)))
    t13.board = board(k, main=None)
    CM7.update(t13, s13, t13.board)
check("25 a refused engine target rests: the same replacement every tick, guard returns it for MS3's kept E1.2, "
      "also when the E1.2 shot would pass again", seq == [("E1.5", "E1.5")] * 6 and
      sum("A1.10 refuses E1.2" in l for l in t13.logs) == 1, (seq, [l for l in t13.logs if "refuses" in l]))

CM7.CMD7A_ON, CMD.CMD1_ON, T.H1_ON = SAVE
print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
