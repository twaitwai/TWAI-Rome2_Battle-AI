"""test_twai_w1_1312.py - Welle 1 (owner 13.12.2026): GU2 (later withdraw, first contact + 120 s), VIL4d without the
withdraw mode (army power ratio), UF1 losses + ATR1 attrition rule, DW1 keep away for ATR1, PS3 missile balance, GE1 fix
(general under fire). Stub tactician only: no unit data (twai_units.json) needed.
Start: python twai_dev\\tests\\test_twai_w1_1312.py"""
import _twaipath  # noqa: F401  (twai_mod\code on sys.path)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, this scene asserts the old KU1 shadow counters and lines at the default mode; the live KU1 bars are tested in test_twai_ku1_live_1512
import sys
import types

import twai_tactics  # noqa: F401  (loaded before the twai_village stub below)
import twai_giveup as G
import twai_vilattr as VA
import twai_underfire as U
import twai_defwait as DW
import twai_engineposture as P
import twai_genfire as F
import twai_terrainmap as TM

RES = []


def check(name, ok, got=None):
    RES.append(bool(ok))
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- %r" % (got,)))


class Tac:
    """Minimal tactician for the rules under test."""

    def __init__(self, units, battle=None):
        self.units = units
        self.battle = battle or {"kind": "field", "ai": "defender", "battle_type": "land_normal"}
        self.lines, self.hist, self.plan, self.phase = [], {}, {"posture": "defend"}, "hold"
        self.notes, self.map_bounds, self.roles = {}, (-1000, -1000, 1000, 1000), {}
        self.db = types.SimpleNamespace(get=lambda t: {}, role_of=lambda u: u.get("role", "melee_inf"))

    def log(self, t):
        self.lines.append(t)

    def own(self, st):
        return [u for u in st["units"] if u["side"] == "A" and u["men"] > 0]

    def foes(self, st):
        return [u for u in st["units"] if u["side"] == "E" and u["men"] > 0]

    def contacts(self, u, others):
        return [e for e in others if ((e["x"] - u["x"]) ** 2 + (e["z"] - u["z"]) ** 2) ** 0.5 < 25]

    def posture(self):
        return self.plan["posture"]

    def set_phase(self, p, st):
        self.phase = p

    def alive(self, u):
        return u["men"] > 0

    def is_general(self, u):
        return bool(u.get("general"))

    def eff_role(self, u):
        return u.get("role", "melee_inf")

    def power(self, u):
        return float(u["men"]) * u.get("q", 1.0)

    def losses(self, uid, now, span=10):
        h = self.hist.get(uid) or []
        old = [m for t, m in h if now - t >= span]
        return max(0, old[-1] - h[-1][1]) if old and h else 0

    def with_role(self, st, *roles):
        return [u for u in self.own(st) if u.get("role_plan") in roles]

    def axes(self):
        return (0.0, 1.0), (1.0, 0.0)

    def siege_known_def(self):
        return False

    def siege_known_att(self):
        return False


def unit(uid, side, x, z, men=100, **kw):
    d = {"id": uid, "side": side, "x": x, "z": z, "men": men, "kind": "inf", "routing": False, "type": "t"}
    d.update(kw)
    return d


# ---------------------------------------------------------------- 1. GU2 profile and contact gate
print("--- 1. GU2")
for kind, side, want in (("land_normal", "attacker", 60.0), ("land_normal", "defender", 60.0),
                         ("settlement_unfortified", "attacker", 60.0), ("settlement_standard", "attacker", 40.0),
                         ("settlement_unfortified", "defender", 50.0)):
    p = G.battle_profile({"kind": "field" if kind.startswith("land") else "siege", "ai": side, "battle_type": kind})[2]
    check("profile %s %s: loss_min %.0f" % (kind, side, want), p["loss_min"] == want, p["loss_min"])
_sv97 = G.GU2_LOSS_ON
G.GU2_LOSS_ON = False
p = G.battle_profile({"kind": "field", "ai": "attacker", "battle_type": "land_normal"})[2]
check("GU2_LOSS_ON off: field loss_min 40 as before", p["loss_min"] == 40.0, p["loss_min"])
G.GU2_LOSS_ON = _sv97

a, e = unit("A1.1", "A", 0, 0), unit("E1.1", "E", 0, 300)
st = {"tick": 10, "units": [a, e]}
t = Tac(st["units"])
check("no contact yet: contact_ok False", G.contact_ok(t, st) is False)
e["z"] = 20
st["tick"] = 50
check("melee at t=50: first contact remembered", G.track_contact(t, st) == 50, getattr(t, "_gu2_contact", None))
st["tick"] = 169
check("t=169 (119 s after): not yet", G.contact_ok(t, st) is False)
st["tick"] = 170
check("t=170 (120 s after): allowed", G.contact_ok(t, st) is True)
check("one 'GU2: first contact' log line", sum(1 for x in t.lines if x.startswith("GU2:")) == 1, t.lines)
t2 = Tac(st["units"])
e["z"] = 300
st2 = {"tick": 30, "units": st["units"]}
ind = {"own": {"dead": 0.5, "rout": 0.6}, "foe": {"dead": 0.0, "rout": 0.0}}
check("losses 1.1 % (no melee) count as contact", G.track_contact(t2, st2, ind) == 30)
_sv119 = G.GU2_CONTACT_ON
G.GU2_CONTACT_ON = False
check("GU2_CONTACT_ON off: always allowed", G.contact_ok(Tac(st["units"]), {"tick": 0, "units": st["units"]}) is True)
G.GU2_CONTACT_ON = _sv119
st3 = {"tick": 5, "units": st["units"]}
check("new battle (tick went back): contact forgotten", G.track_contact(t, st3) is None and getattr(t, "_gu2_contact", "unset") is None)

# ---------------------------------------------------------------- 2. VIL4d without the withdraw mode
print("--- 2. VIL4d")
vstub = types.ModuleType("twai_village")
vstub.VIL4D_HYST = 1.1
vstub._alive = lambda u: u["men"] > 0
vstub._power = lambda tac, u: float(u["men"]) * u.get("q", 1.0)
GARRISON = []
vstub._garrison = lambda st: GARRISON
real_v = sys.modules.get("twai_village")
sys.modules["twai_village"] = vstub
try:
    own = [unit("A1.%d" % i, "A", 0, 0, men=100, q=2.0) for i in range(4)] + [unit("A1.9", "A", 0, 0, men=100,
                                                                                    role="missile_inf", q=2.0)]
    GARRISON[:] = [unit("E1.%d" % i, "E", 0, 0, men=100, q=1.0) for i in range(8)]
    tv = Tac(own)
    s = {"amode": None, "go": False, "said": set()}
    m = VA.attack_mode(tv, {"tick": 1, "units": own}, s)
    check("4 vs 8 melee units, army power 1000 vs 800 (1.25): attrition, never withdraw", m == "attrition", m)
    for u in GARRISON:
        u["q"] = 3.0
    s = {"amode": None, "go": False, "said": set()}
    m = VA.attack_mode(tv, {"tick": 1, "units": own}, s)
    check("worse quality, power 0.42: attrition (no withdraw mode)", m == "attrition", (m, s.get("va_pr")))
    for u in GARRISON:
        u["q"] = 0.5
    s = {"amode": None, "go": False, "said": set()}
    m = VA.attack_mode(tv, {"tick": 1, "units": own}, s)
    check("fewer units but army power 2.5: mass", m == "mass", (m, s.get("va_pr")))
    check("the mode line names the army power ratio", any("army power ratio" in x for x in tv.lines), tv.lines[-1:])
    for u in GARRISON:
        u["q"] = 3.0
    _sv156 = VA.VIL4D_PR_ON
    VA.VIL4D_PR_ON = False
    s = {"amode": None, "go": False, "said": set()}
    m = VA.attack_mode(tv, {"tick": 1, "units": own}, s)
    check("VIL4D_PR_ON off: the 09.12. rule (withdraw)", m == "withdraw", m)
    VA.VIL4D_PR_ON = _sv156
finally:
    if real_v is not None:
        sys.modules["twai_village"] = real_v
    else:
        sys.modules.pop("twai_village", None)

# ---------------------------------------------------------------- 3. UF1 losses + ATR1
print("--- 3. UF1 / ATR1")
U.VI.units = lambda tac, st: st["units"]
RATIO = [0.9]
U.PO.ratio = lambda tac, st: RATIO[0]
SHOOT = [True]
DW.shooters = lambda tac, st: [e for e in st["units"] if e["side"] == "E" and e.get("role") == "missile_inf"] \
    if SHOOT[0] else []


def scene(ratio, flag=False, can_leave=True):
    RATIO[0], SHOOT[0] = ratio, can_leave
    own = [unit("A1.%d" % i, "A", i * 30.0, 0, role_plan="line1") for i in range(4)]
    his = [unit("E1.%d" % i, "E", i * 30.0, 140, role="missile_inf") for i in range(3)]
    ta = Tac(own + his)
    ta.phase = "hold"
    for now in range(0, 80):
        for u in own:   # each own unit loses 1 man every 3 s at range; he loses nothing
            if now % 3 == 0 and now > 0:
                u["men"] -= 1
            u["under_fire"] = flag
            ta.hist.setdefault(u["id"], []).append((now, u["men"]))
        for e2 in his:
            ta.hist.setdefault(e2["id"], []).append((now, e2["men"]))
        if U.attack(ta, {"tick": now, "units": own + his}):
            return ta, now
    return ta, None


ta, when = scene(0.9)
check("no bridge flag, losses at range, ratio 0.9: the defence becomes attack (UF1 losses)",
      ta.posture() == "attack" and when is not None, (ta.posture(), when, ta.lines[-2:]))
_sv199 = U.UF1_LOSS_ON
U.UF1_LOSS_ON = False
ta, when = scene(0.9)
check("UF1_LOSS_ON off: no flag, nothing before 60 s; ATR1 balance attacks after 60 s",
      when is not None and when >= 60, (when, ta.lines[-1:]))
U.UF1_LOSS_ON = _sv199
ta, when = scene(0.5)
check("ratio 0.5: no attack, the army leaves his range (tac._atr1_away)", when is None and getattr(ta, "_atr1_away", None) is True,
      (when, ta.lines[-2:]))
check("ATR1 log line names the ratio", any(x.startswith("ATR1:") and "0.50" in x for x in ta.lines), ta.lines[-2:])
ta, when = scene(0.5, can_leave=False)
check("ratio 0.5 but no shooter known for the keep away: it attacks (no waiting in his range)",
      ta.posture() == "attack" and any("cannot leave" in x for x in ta.lines[-1:]), ta.lines[-1:])
_sv211 = U.ATR1_ON
U.ATR1_ON = False
ta, when = scene(0.5)
check("ATR1_ON off: UF1 attacks whatever the ratio (as 09.12.)", ta.posture() == "attack", ta.lines[-1:])
U.ATR1_ON = _sv211

# ---------------------------------------------------------------- 4. DW1 keep away for ATR1
print("--- 4. DW1 / ATR1")
own = [unit("A1.1", "A", 0, 0, role_plan="line1")]
his = [unit("E1.1", "E", 0, 140, role="missile_inf"), unit("E1.2", "E", 50, 140)]
st = {"tick": 10, "units": own + his}
DW.PO.enemies = lambda tac, st: [e for e in st["units"] if e["side"] == "E"]
td = Tac(own + his, battle={"kind": "field", "ai": "attacker", "battle_type": "land_normal"})
ok, why, _ = DW.condition(td, st)
check("attacker without ATR1: no keep away (as before)", not ok and why == "not the battle defender", why)
td._atr1_away = True
ok, why, _ = DW.condition(td, st)
check("attacker with ATR1 away: keep away allowed, reason ATR1", ok and why == "ATR1", (ok, why))
td.phase = "engage"
ok, why, _ = DW.condition(td, st)
check("ATR1 but the fight started: no keep away", not ok, why)

# ---------------------------------------------------------------- 5. PS3 missile balance
print("--- 5. PS3")
_sv234 = TM.TR1_ON
TM.TR1_ON = False
P.PO.ratio = lambda tac, st: 0.85
P.PO.enemies = lambda tac, st: [e for e in st["units"] if e["side"] == "E"]
own = [unit("A1.1", "A", 0, 0), unit("A1.2", "A", 0, 0, role="missile_inf", men=50)]
his = [unit("E1.1", "E", 0, 300), unit("E1.2", "E", 0, 300, role="missile_inf", men=200)]
tp = Tac(own + his)
check("ratio 0.85, missiles 50 vs 200: posture attack (PS3)", P.posture(tp, {"units": own + his}, "defend") == "attack",
      tp.lines)
his[1]["men"] = 60
tp = Tac(own + his)
check("missiles 50 vs 60 (0.83): defend as before", P.posture(tp, {"units": own + his}, "defend") == "defend")
_sv245 = P.PS3_ON
P.PS3_ON = False
his[1]["men"] = 200
tp = Tac(own + his)
check("PS3_ON off: defend as before", P.posture(tp, {"units": own + his}, "defend") == "defend")
P.PS3_ON = _sv245
TM.TR1_ON = _sv234

# ---------------------------------------------------------------- 6. GE1 fix
print("--- 6. GE1 fix")
check("V2 values: window 30 s, 8 men / 8 %, hard 15 / 15 %, max 30 s",
      (F._c("GF_LOSS_S"), F._c("GF_LOSS_MEN"), F._c("GF_LOSS_SHARE"), F._c("GF_HARD_MEN"), F._c("GF_MAX_S"))
      == (30, 8, 0.08, 15, 30))
_sv256 = F.GE1_FIRE_V2_ON
F.GE1_FIRE_V2_ON = False
check("switch off: the 09.12. values", (F._c("GF_LOSS_S"), F._c("GF_LOSS_MEN"), F._c("GF_MAX_S")) == (10, 3, 60))
F.GE1_FIRE_V2_ON = _sv256
gen = unit("A1.0", "A", 0, -70, general=True, kind="cav")
ln = [unit("A1.%d" % i, "A", i * 30.0 - 30, 0, role_plan="line1") for i in range(3)]
tg = Tac([gen] + ln)
home = F._home(tg, {"units": [gen] + ln})
_foe = unit("E1.1", "E", 0, 10, kind="inf")   # 80 m from the general at z -70
_grp = [{"name": "strike", "units": ["A1.0"], "task": "attack", "target": "E1.1"}]
_tk = Tac([gen, _foe] + ln)
_tk.init_men = {}
_tk.gf_hist = {}
try:
    _keep = F._strike_keep(_tk, {"tick": 10, "units": [gen, _foe]}, _grp, gen, [_foe], 10)
except Exception as _e:  # noqa: BLE001
    _keep = _e
check("GE1 V2: a strike that hits in 20 s (80 m at speed 4) is kept (window 25 s)", _keep is True, _keep)
_sv_k = F.GE1_FIRE_V2_ON
F.GE1_FIRE_V2_ON = False
try:
    _keep_off = F._strike_keep(_tk, {"tick": 10, "units": [gen, _foe]}, _grp, gen, [_foe], 10)
except Exception as _e:  # noqa: BLE001
    _keep_off = _e
F.GE1_FIRE_V2_ON = _sv_k
check("GE1 switch off: the same strike (20 s) is not kept (window 6 s as on 09.12.)", _keep_off is False, _keep_off)
_far = unit("E1.2", "E", 0, 400, kind="inf")
_grp2 = [{"name": "strike", "units": ["A1.0"], "task": "attack", "target": "E1.2"}]
_tk.init_men = {}
check("GE1 negative: a strike that needs 100 s is not kept", F._strike_keep(_tk, {"tick": 10, "units": [gen, _far]}, _grp2, gen, [_far], 10) is False)
check("home: 70 m behind the centre of line 1", home is not None and abs(home[0]) < 1e-6 and abs(home[1] + 70) < 1e-6,
      home)

# ---------------------------------------------------------------- 7. UNK1 unknown unit types
print("--- 7. UNK1")
import twai_tactics as TT
for typ, kind, want in (("Gre_Hoplites", "inf", "spear_inf"), ("Mac_Pezhetairoi", "inf", "pike_inf"),
                        ("Rom_Hastati", "inf", None), ("Rom_Velites", "ranged", "javelin_inf"),
                        ("Cre_Archers", "ranged", "missile_inf"), ("Thr_Horse_Archers", "cav", "missile_cav"),
                        ("Gal_Cav_Spear", "cav", None), ("Rom_Equites", "cav", None),
                        ("MERC_Syri_Mercenary_Elephants_Start", "inf", "elephant"), ("Bal_Slingers", "ranged",
                                                                                     "missile_inf")):
    g = TT.guess_role(typ, kind)
    check("guess_role %s (%s): %s" % (typ, kind, want), g == want, g)
db = TT.UnitDB(data={"Rom_Hastati": {"role": "melee_inf"}})
check("role_of known type: its data", db.role_of({"type": "Rom_Hastati", "kind": "inf"}) == "melee_inf")
check("role_of unknown spear type: spear_inf", db.role_of({"type": "Pan_Hoplitai", "kind": "inf"}) == "spear_inf")
check("role_of unknown cavalry: shock_cav as before", db.role_of({"type": "Pan_Hippeis", "kind": "cav"}) == "shock_cav")
check("role_of ship without data stays a ship (archer key)",
      db.role_of({"type": "Afr_Archers_Five", "kind": "ship"}) == "ship")
check("role_of ship without data stays a ship (scorpion key)",
      db.role_of({"type": "3c_Rom_Scorpion_Trireme", "kind": "ship"}) == "ship")
_sv285 = TT.UNK1_ON
TT.UNK1_ON = False
check("UNK1_ON off: the old fallback", db.role_of({"type": "Pan_Hoplitai", "kind": "inf"}) == "melee_inf")
TT.UNK1_ON = _sv285
tu = TT.Tactician(db, log=lambda t: None)
logs = []
tu.log = logs.append
st = {"tick": 1, "units": [unit("A1.1", "A", 0, 0, type="Rom_Hastati"), unit("A1.2", "A", 0, 0, type="Pan_Hoplitai"),
                           unit("E1.1", "E", 0, 300, type="Pan_Hippeis", kind="cav")]}
tu.unk1_check(st)
tu.unk1_check(dict(st, tick=2))
check("UNK1 logs each side once with the guessed roles and a warning at 50 %",
      len(logs) == 2 and "Pan_Hoplitai=spear_inf" in logs[0] and "WARNING" in logs[0], logs)
db_all = TT.UnitDB(data={"Rom_Hastati": {"role": "melee_inf"}, "Pan_Hoplitai": {"role": "spear_inf"},
                        "Pan_Hippeis": {"role": "shock_cav"}})
tn = TT.Tactician(db_all, log=lambda t: None)
logs_n = []
tn.log = logs_n.append
tn.unk1_check(st)
check("UNK1 negative: every type has unit data, no line", not logs_n, logs_n)

# ---------------------------------------------------------------- 8. KU1 Kampfurteil (shadow)
print("--- 8. KU1")
import twai_judge as KU
tk = Tac([])
tk.plan["posture"] = "attack"
check("T attack rider_rider = 1.3, lone = 1.5, bound foot = 0.9, general = 1.4",
      [round(KU.threshold(tk, k), 2) for k in ("rider_rider", "lone", "rider_foot_bound", "general")]
      == [1.3, 1.5, 0.9, 1.4])
tk.board = {"goal": {"army": "hold"}}
check("goal hold from the board: rider_rider 1.6", round(KU.threshold(tk, "rider_rider"), 2) == 1.6)
tk.board = {"goal": {"army": "save the army"}}
check("save the army: never a go", KU.go(tk, "A1", "E1", "rider_foot", 9.0, 1)[0] is False)
tk.board = {"goal": {"army": "attack"}}
check("risk 0.8 raises T by 0.4", round(KU.threshold(tk, "rider_foot", 0.8), 2) == 1.7)
g1 = KU.go(tk, "A1", "E1", "rider_rider", 1.35, 2)[0]
g2 = KU.go(tk, "A1", "E1", "rider_rider", 1.2, 3)[0]
g3 = KU.go(tk, "A1", "E1", "rider_rider", 1.1, 4)[0]
check("hysteresis: go at 1.35, kept at 1.2, ends at 1.1", (g1, g2, g3) == (True, True, False), (g1, g2, g3))
tk.lines = []
a1, e1 = unit("A1.4", "A", 0, 0, kind="cav"), unit("E1.6", "E", 0, 50, kind="cav")
for now in range(10, 75):
    KU.shadow(tk, {"tick": now, "units": [a1, e1]}, "CH1", a1, e1, "rider_rider", 1.4, False, 1.5)
n = KU.summary(tk).get("CH1")
check("shadow: 65 calls, KU1 would attack each time (1.4 >= 1.3), caller held", n == [65, 0, 65, 0], n)
check("shadow logs a line at most every 30 s and one summary per 60 s",
      sum(1 for x in tk.lines if x.startswith("KU1 shadow:")) == 3
      and sum(1 for x in tk.lines if x.startswith("KU1 shadow summary")) == 1, tk.lines)
_svku = KU.KU1_MODE
KU.KU1_MODE = "off"
tk2 = Tac([])
KU.shadow(tk2, {"tick": 1, "units": []}, "CH1", a1, e1, "rider_rider", 1.4, False)
check("KU1_MODE off: nothing", not tk2.lines and not KU.summary(tk2))
KU.KU1_MODE = _svku

n = sum(RES)
print("RESULT: %s (%d of %d checks)" % ("OK" if n == len(RES) else "FAILED (%d)" % (len(RES) - n), n, len(RES)))
