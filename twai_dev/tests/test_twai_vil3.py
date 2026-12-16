"""test_twai_vil3.py - VIL3: the commander, the cavalry leader and the force checks also run in settlements (villages
without walls) (twai_vilcmd.py). The village gate is true for a village (kind siege, settlement_unfortified, no wall)
and false for a walled siege, a discarded walled map, a sally and a field battle; the CMD1 board, CMD2 goal, CMD4 and
CH1 run in a village scene; CMD8a holds VIL1 foot groups (not against Claude's PT1); VIL1 rider strikes pass the
force check (twai_forecast.decide, SCV1 rule); walled sieges give the same orders on and off; switch off = today.
Synthetic village scenes as test_twai_vil1 (positions in metres, types from twai_units.json), a real walled city
(greek_port_a, as test_twai_scv1) and the 231709 replay (as test_twai_vil2) when the map dump is there.
Start: python twai_dev\\tests\\test_twai_vil3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_vilrider").VIL4D_RIDER_SIDES_ON = False   # SCV1 fix 15.12. pin: the two-side village riders keep the rider lurking in the VIL3-off control too (the check wants the old ride-in as its control); test_twai_vilrider_sides.py covers the new rule
__import__("twai_strength").STR1_GLOBAL_ON = False   # STR1b pin 09.12. (owner: all ratios from stats): the VIL1 hold scene (gap holders); on stats it fights in the open (see the STR1b flip list)
import json
import os
import tempfile
import types

import twai_arbclaim as AC
import twai_cavhold as CH
import twai_cmdcav as C4
import twai_cmdroute as CR
import twai_command as CMD
import twai_engineposture as EP
import twai_forecast as FC
import twai_paths as P
import twai_stadt as S
import twai_tactics as T
import twai_village as V
import twai_vilcmd as VC

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
TMP = tempfile.mkdtemp(prefix="twai_vil3_")
V.VIL1B_FILE = os.path.join(TMP, "_villages.json")        # no write to the real map folder
ON = VC.VIL3_ON
VC.VIL3_ON = True   # pinned for the rule checks: default off since the proxy sim (own lost off/on B 7393/7743, D 5159/5343)
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


PIKE, HOPL, SPEAR, SWORD = "Gre_Bronze_Shield_Pike", "Gre_Hoplites", "Car_Libyan_Spears", "3c_Ala_Alani_Axemen"
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": (PIKE, "inf"), "A1.3": (PIKE, "inf"), "A1.4": (HOPL, "inf"),
         "A1.5": (HOPL, "inf"), "A1.6": (SPEAR, "inf"), "A1.7": (SWORD, "inf"), "A1.8": ("3c_Aux_Archers", "ranged"),
         "A1.9": ("3c_Ala_Armoured_Steppe_Lancers", "cav"), "A1.10": (HOPL, "inf"), "A1.11": ("Gre_Skirm_Cav", "cav"),
         "E1.11": ("Gal_Medium_Cav", "cav")}
for _i in range(1, 11):
    TYPES["E1.%d" % _i] = ("Rom_Principes_Early_Allied" if _i % 2 else SWORD, "inf")
OWN = ["A1.%d" % i for i in range(1, 11)]
HOLDERS = ("A1.2", "A1.3", "A1.4", "A1.5", "A1.6", "A1.7", "A1.10")


def unit(uid, x, z, typ=None, men=150):
    t, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ or t, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": 20 if uid in ("A1.8", "A1.11") else None, "general": uid == "A1.1", "width": None,
            "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick, pos, men=None):
    men = men or {}
    us = [unit(k, x, z, None, men.get(k, 150)) for k, (x, z) in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def square(c, r):
    return [(c[0] - r, c[1] - r), (c[0] + r, c[1] - r), (c[0] + r, c[1] + r), (c[0] - r, c[1] + r)]


def fake_model(gaps, centre=(0.0, 0.0), zone_r=220.0, tile="settlement_test/test_minor_city_a"):
    """A village model by hand (as test_twai_vil1): gaps [(x, z, width)], a street per entry, deployment zones."""
    m = V.VillageModel.__new__(V.VillageModel)
    m.tile, m.size, m.houses, m.plaza, m.plaza_r = tile, "minor_a", [], centre, 20
    m.nodes, m.streets, m.links, m.entries = {}, [], [], []
    for i, (x, z, w) in enumerate(gaps):
        inner = (centre[0] + (x - centre[0]) * 0.6, centre[1] + (z - centre[1]) * 0.6)
        m.nodes[100 + i] = {"id": 100 + i, "kind": "entry", "c": (x, z), "poly": []}
        m.nodes[200 + i] = {"id": 200 + i, "kind": "area", "c": inner, "poly": []}
        m.entries.append(100 + i)
        m.streets.append({"a": 100 + i, "b": 200 + i, "width": w, "len": V._d((x, z), inner)})
    m.zones = {0: [square((0, 0), 950), square(centre, zone_r)], 1: [square(centre, zone_r)]}
    m.finish()
    return m


VM = fake_model([(0, 150, 40), (150, 0, 20), (0, -150, 20), (-150, 0, 20)])


def tactician(ai="defender", logs=None, kind="siege", bt="settlement_unfortified", model=VM):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "Default plan: form a line.", "posture": "defend" if ai == "defender" else "attack"}
    t.roles = {"A1.1": "general", "A1.8": "missile", "A1.9": "hammer_left", "A1.11": "hammer_right"}
    t.roles.update({u: ("line1" if i % 2 else "line2") for i, u in enumerate(HOLDERS)})
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": kind, "ai": ai, "battle_type": bt} if kind else None
    t.gabil.avail = {}
    t.gabil.known = True
    if model is not None:
        V.state(t)["model"] = model
    return t


def by_unit(t):
    return {x: g for g in t.last_groups for x in g["units"]}


def sig(t):
    return json.dumps(sorted(t.last_groups or [], key=lambda g: g["name"]), sort_keys=True, default=str)


def holders_of(t):
    out = {}
    for g in t.last_groups:
        p = g["name"].split()
        if p[0] == "VIL1" and p[1] == "hold":
            out.setdefault(" ".join(p[2:4]), []).append(g["units"][0])
    return out


def switch(on):
    VC.VIL3_ON = on


DEF = {"A1.1": (0, -20), "A1.2": (-30, 0), "A1.3": (-10, 0), "A1.4": (10, 0), "A1.5": (30, 0), "A1.6": (-30, -15),
       "A1.7": (-10, -15), "A1.8": (10, -15), "A1.9": (30, -15), "A1.10": (0, 15)}
ENEMY_N = {"E1.%d" % i: (-200 + 40 * i, 450 if i < 9 else 350) for i in range(1, 11)}
ENEMY_N["E1.9"], ENEMY_N["E1.10"] = (330, 120), (360, 60)

# ---------------------------------------------------------------- 1. the village gate
print("--- 1. the village gate")
check("defaults: VIL3_ON True (owner 07.12.: on by default), pin 30 m (SCV1 SN_CONTACT_M), mates 120 m "
      "(SCV1_MATE_M), PT1 never held", ON is True and VC.VIL3_PIN_M == 30.0 and VC.VIL3_MATE_M == 120.0 and VC.FREE_WRITERS == ("PT1",))
st0 = scene(10, dict(DEF, **ENEMY_N))
lg = []
tv = tactician(logs=lg)
check("village (kind siege, settlement_unfortified, no wall): the command gate is true (CMD1 field, CH1 field), "
      "is_field itself stays false (DW1, SW1, DA1 unchanged), one 'VIL3:' line",
      VC.on(tv) and CMD.field(tv) and CH.field(tv, st0) and not EP.is_field(tv) and VC.field(tv)
      and sum(1 for x in lg if x.startswith("VIL3: village battle")) == 1, lg)
tw = tactician()
tw.city = types.SimpleNamespace(walled=True, inside=object(), pieces=[1], tile="t")
td = tactician(bt="settlement_standard", model=None)            # walled city, map discarded (no city model)
ts = tactician()
ts.battle["sally"] = True
tf = tactician(kind="field", bt="land_normal")
check("walled siege (city model with walls), discarded walled map (settlement_standard, no model), sally: the gate "
      "stays false as today; a field battle keeps its own gate (is_field)",
      not VC.on(tw) and not CMD.field(tw) and not VC.on(td) and not CMD.field(td) and not VC.on(ts)
      and not CMD.field(ts) and not VC.on(tf) and CMD.field(tf))
switch(False)
check("switch off: a village is no field battle for the command family (today), no 'VIL3' state",
      not VC.on(tactician()) and not CMD.field(tactician()) and not CH.field(tactician(), st0))
switch(True)

# ---------------------------------------------------------------- 2. board, goal, CMD4, CH1 and PS1 in a village
print("--- 2. board, goal, cavalry leader, CH1, PS1")


def rider_scene(on, logs=None):
    """Village defence (VIL1 hold) with a missile rider A1.11 and a weak enemy rider E1.11 near the village."""
    switch(on)
    try:
        t = tactician(logs=logs)
        pos = dict(DEF, **ENEMY_N)
        pos["A1.11"], pos["E1.11"] = (40, -30), (100, 130)
        for k in range(10, 22):
            t.step(scene(k, pos, men={"E1.11": 40}))
        return t
    finally:
        switch(True)


lg_on, lg_off = [], []
t_on, t_off = rider_scene(True, lg_on), rider_scene(False, lg_off)
b = getattr(t_on, "board", None) or {}
check("village scene, on: the CMD1 board and the CMD2 goal exist (CMD1 and CMD2 lines); off: no board (today)",
      bool(b.get("sectors")) and bool((b.get("goal") or {}).get("army")) and any(x.startswith("CMD1:") for x in lg_on)
      and any(x.startswith("CMD2: goal") for x in lg_on) and getattr(t_off, "board", None) is None
      and not any(x.startswith(("CMD1:", "CMD2:")) for x in lg_off), (b.get("goal"), getattr(t_off, "board", None)))
g_on, g_off = by_unit(t_on), by_unit(t_off)
# KU1 fix 15.12. (KU1_MODE live): the weak enemy rider is judged by the KU1 bar of the goal (rider fight T 1.30), not by CS1 2.0 /
# CMD4 1.5: the rider sweep (CS1 hunt) or the cavalry leader (CMD4 charge) takes the VIL1 rider and the missile rider
check("village scene, on: the cavalry leader (CMD4) or the CS1 hunt takes the VIL1 rider and the missile rider against the weak "
      "enemy rider; off: VIL1 rider waits, CMD4 holds (today)",
      g_on["A1.9"]["name"].startswith(("Cav group ", "CS1 hunt ")) and g_on["A1.11"]["name"].startswith(("Cav group ", "CS1 hunt "))
      and g_off["A1.9"]["name"] == "VIL1 riders A1.9"
      and (t_off.__dict__.get("_cmd4") or {}).get("state") == "hold",
      ({u: g_on[u]["name"] for u in ("A1.9", "A1.11")}, {u: g_off[u]["name"] for u in ("A1.9", "A1.11")}))
check("village scene, on: CH1 judges the riders (CH1b army state line, tac._ch1); off: CH1 does not run (today)",
      any(x.startswith("CH1b: army cavalry state") for x in lg_on) and "_ch1" in t_on.__dict__
      and not any(x.startswith("CH1") for x in lg_off), [x for x in lg_on if x.startswith("CH1")][:2])
check("the VIL1 gap holders keep their gaps on and off (the board and the leaders pull no holder)",
      holders_of(t_on) == holders_of(t_off) and len(holders_of(t_on)) == 4, (holders_of(t_on), holders_of(t_off)))
stp = scene(10, dict(DEF, **{"E1.1": (0, 450), "E1.2": (40, 450)}))
tp = tactician()
switch(False)
p_off = EP.posture(tp, stp, "men")
switch(True)
p_on = EP.posture(tp, stp, "men")
check("PS1 in a village: the power ratio sets the default posture (on: %s), off: the men rule stays (%s)" % (p_on, p_off),
      p_on in ("attack", "defend") and p_off == "men")

# ---------------------------------------------------------------- 3. CMD8a: VIL1 foot groups are held
print("--- 3. CMD8a holds VIL1 foot groups")
th = tactician()
th.step(scene(10, dict(DEF, **ENEMY_N)))
hd = holders_of(th)
h0 = hd["North gap"][0]
now = 10
check("a VIL1 gap holder (%s, North gap) is held by 'village' against H2, GN1, PK1 and the hunt; the missiles and the "
      "reserve too" % h0,
      all(CR.yields(th, h0, w, now) == "village" for w in ("H2", "GN1", "PK1", "Hunt"))
      and CR.yields(th, "A1.8", "H2", now) == "village" and CR.yields(th, "A1.7", "H2b", now) == "village"
      and "VIL1 hold North gap" in (CR.holder(th, h0, "H2", now) or ("", ""))[1],
      [CR.holder(th, u, "H2", now) for u in (h0, "A1.8", "A1.7")])
check("not held: Claude's plan task (PT1) keeps priority, a VIL1 rider and the VIL1 general stay free for their "
      "own rules", CR.yields(th, h0, "PT1", now) is None and CR.yields(th, "A1.9", "H2", now) is None
      and CR.yields(th, "A1.1", "GN1", now) is None, [CR.yields(th, u, "H2", now) for u in ("A1.9", "A1.1")])
switch(False)
check("switch off: CMD8a holds no VIL1 unit (today: a village is no field battle for the leaders' holdings)",
      CR.yields(th, h0, "H2", now) is None and CR.holder(th, h0, "H2", now) is None)
switch(True)

# ---------------------------------------------------------------- 4. the rider force check (SCV1 rule)
print("--- 4. VIL1 riders strike only after the force check")
LONE = dict(DEF, **ENEMY_N)
LONE["E1.2"], LONE["E1.4"] = (50, -70), (75, -75)           # two broke in, far from every gap and from our foot


def rider_order(on, pos, men=None, ai="defender", ticks=(11,), logs=None, model=VM):
    switch(on)
    try:
        t = tactician(ai=ai, logs=logs, model=model)
        for k in ticks:
            t.step(scene(k, pos, men=men))
        return t, by_unit(t)
    finally:
        switch(True)


lgr = []
WORN = {"A1.9": 70}                                         # the rider lost more than half its men
tr_on, gr_on = rider_order(True, LONE, men=WORN, logs=lgr)
tr_off, gr_off = rider_order(False, LONE, men=WORN)
check("lone rider: the intruders are not pinned and fresh (two side by side, the rider worn): the force check refuses (ratio under "
      "2.0 alone), the rider waits at VIL1's point; off: it rides at him (today) (on: %s, off: %s)" % (gr_on["A1.9"]["name"],
                                                                                gr_off["A1.9"]["name"]),
      gr_on["A1.9"]["name"] == "VIL1 riders A1.9" and gr_on["A1.9"]["task"] == "move"
      and gr_off["A1.9"]["name"] == "VIL1 riders A1.9 on E1.2" and gr_off["A1.9"]["task"] == "attack"
      and any(x.startswith("VIL3: A1.9 does not strike E1.2") for x in lgr)
      and any(x.startswith("VIL3: forecast A1.9 vs E1.2") for x in lgr), [x for x in lgr if "VIL3" in x][:3])
PIN = dict(DEF, **ENEMY_N)
PIN["E1.2"], PIN["A1.7"] = (60, -80), (60, -60)            # the reserve pins the worn intruder
lgp = []
tp_on, gp_on = rider_order(True, PIN, men={"E1.2": 50}, logs=lgp)
check("pinned enemy: the reserve A1.7 pins the worn intruder, the force check counts it as mate: the rider strikes "
      "(%s)" % gp_on["A1.9"]["name"],
      gp_on["A1.9"]["name"] == "VIL1 riders A1.9 on E1.2" and gp_on["A1.9"].get("attack_from") == "rear"
      and any(x.startswith("VIL3: forecast A1.9 vs E1.2: own A1.9+A1.7") and x.endswith("go") for x in lgp),
      [x for x in lgp if "VIL3" in x][:3])
calls = []
_dec = FC.decide


def counted(*a, **k):
    if k.get("who") == "VIL3":
        calls.append(a[2]["id"])
    return _dec(*a, **k)


FC.decide = counted
try:
    switch(True)
    st12 = scene(12, PIN, men={"E1.2": 50})
    tp_on.step(st12)
    kept = by_unit(tp_on)["A1.9"]
    n_kept = len(calls)
    near = dict(PIN, **{"A1.9": (62, -70)})                   # the rider reached him: in contact
    tc = tactician()
    tc.step(scene(11, near, men={"E1.2": 50}))
    n_contact = len(calls) - n_kept
finally:
    FC.decide = _dec
check("a go is kept on the way (no new forecast next tick, same strike) and a rider in contact keeps its fight "
      "without a forecast (never pulled out of melee)",
      kept["name"] == "VIL1 riders A1.9 on E1.2" and n_kept == 0 and n_contact == 0
      and by_unit(tc)["A1.9"]["task"] == "attack", (kept["name"], n_kept, n_contact))
ATT = {u: (-120 + 25 * i, -420) for i, u in enumerate(OWN)}
INSIDE = {"E1.%d" % i: (-50 + 20 * i, 10) for i in range(1, 7)}
FIGHT = dict(ATT, **INSIDE)
FIGHT["A1.2"], FIGHT["E1.1"] = (0, -160), (0, -175)             # his foot fights our foot at the south gap
FIGHT.update({"E1.3": (15, -185), "E1.5": (-15, -185)})         # his helpers right beside him
lga = []
ta_on, ga_on = rider_order(True, FIGHT, ai="attacker", logs=lga)
ta_off, ga_off = rider_order(False, FIGHT, ai="attacker")
# KU1 fix 15.12. (KU1_MODE live, owner: riders strike defenders bound by own foot): the force check ratio 0.94 against the bound
# enemy (his helpers beside him) is a go at the KU1 bar T 0.90 (rider_foot_bound at goal attack); it was a "no" at FC_GO_R 1.2.
# The rider still lurks here: SCV1's ride-line veto (the spears E1.1 stand on the way) stays in front of the force check.
check("village attack: the force check goes at ratio 0.94 (KU1 T 0.90, bound enemy: VIL3 line 'go', one 'KU1:' line); the rider "
      "still lurks (SCV1 spears on the ride line), off: it rides in (today) (on: %s, off: %s)" % (
          ga_on["A1.9"]["name"], ga_off["A1.9"]["name"]),
      ga_on["A1.9"]["name"] == "VIL1 riders A1.9 lurk" and ga_off["A1.9"]["name"].startswith("VIL1 riders A1.9 on E1.")
      and any(x.startswith("VIL3: forecast A1.9 vs E1.3") and x.endswith("go") for x in lga)
      and any(x.startswith("KU1: VIL3 A1.9 -> E1.3 go ratio 0.94") for x in lga)
      and any(x.startswith("SCV1: A1.9 does not strike E1.3") for x in lga), [x for x in lga if "VIL3" in x][:3])

# ---------------------------------------------------------------- 5. switch off, walled sieges, full step guard
print("--- 5. switch off, walled sieges, full step")


def village_run(on, pos, ai="defender", men=None, ticks=(10, 11, 15)):
    switch(on)
    try:
        lg_ = []
        t = tactician(ai=ai, logs=lg_)
        err = None
        try:
            for k in ticks:
                t.step(scene(k, pos, men=men))
        except Exception as ex:  # noqa
            err = repr(ex)
        return t, lg_, err
    finally:
        switch(True)


off_t, off_lg, off_err = village_run(False, LONE)
check("switch off: no VIL3 line, no tac._vil3, no board, VIL1 groups as today (the lone rider rides at him)",
      off_err is None and not any("VIL3" in x for x in off_lg) and "_vil3" not in off_t.__dict__
      and getattr(off_t, "board", None) is None and by_unit(off_t)["A1.9"]["name"] == "VIL1 riders A1.9 on E1.2")
res = {}
for on in (True, False):
    for ai, pos in (("defender", LONE), ("attacker", FIGHT)):
        t, l_, e_ = village_run(on, pos, ai=ai)
        res[(on, ai)] = (e_, [x for x in l_ if "error" in x.lower()], set(by_unit(t)))
check("full Tactician step in a village (defence and attack), on and off: no exception, no error line, every own "
      "unit ordered", all(r[0] is None and not r[1] and all(u in r[2] for u in OWN) for r in res.values()),
      {k: (v[0], v[1][:2]) for k, v in res.items()})

GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten") if GAME else None
city = None
try:
    city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
except Exception:  # noqa
    city = None


def un(uid, typ, x, z, men=150, kind="inf"):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": 2.4, "bearing": 0.0, "general": uid == "A1.1"}


WALL_U = [un("A1.1", "Rom_General", -423, 338, 48, kind="cav"), un("A1.2", "Rom_Triarii", -50, 78),
          un("A1.3", "Rom_Triarii", -58, 84), un("A1.20", "Rom_Equites", -300, 150, 80, kind="cav"),
          un("E1.1", "Gre_Hoplites", -35, 75), un("E1.2", "Gre_Hoplites", -30, 68), un("E1.3", "Gre_Hoplites", -27, 80),
          un("E1.7", "Gre_Cretan_Archers", 411, 83, 120, kind="ranged")]


def walled(on, ai, bt):
    switch(on)
    try:
        t = T.Tactician(DB, log=lambda s: None)
        t.battle = {"kind": "siege", "ai": ai, "battle_type": bt, "text": "BATTLE TYPE SIEGE"}
        t.city, t.city_ok, t.place_fn = city, True, city.place_of
        units = WALL_U if ai == "attacker" else [dict(u, side="E" if u["side"] == "A" else "A",
                                                       id=("E" if u["side"] == "A" else "A") + u["id"][1:])
                                                  for u in WALL_U]
        out = []
        for k in range(1, 5):
            st = {"tick": k, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
                  "caps": {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}}
            st["by_id"] = {u["id"]: u for u in st["units"]}
            t.step(st)
            out.append(sig(t))
        return out, VC.on(t), CMD.field(t)
    finally:
        switch(True)


if city is not None:
    same = all(walled(True, ai, bt)[0] == walled(False, ai, bt)[0]
               for ai in ("attacker", "defender") for bt in ("settlement_standard", "settlement_unfortified"))
    gates = [walled(True, ai, "settlement_standard")[1:] for ai in ("attacker", "defender")]
else:
    same, gates = True, [(False, False)]
check("walled siege (real city greek_port_a, attack and defence, battle type standard or unfortified): the same "
      "orders with VIL3 on and off, the village gate and CMD1 field false", same and all(g == (False, False)
                                                                                    for g in gates), gates)

# ---------------------------------------------------------------- 6. the 231709 replay (Beneventum, the AI attacks)
DATA = json.load(open(os.path.join(HERE, "testdata", "vil2_deployments.json"), encoding="utf-8"))
try:
    REAL = [V.load(KARTEN, tl, sz) for tl, sz in V.minor_maps(KARTEN)] if KARTEN else []
except Exception:  # noqa
    REAL = []
got = {}
if REAL:
    import twai_terrain as TT
    _nm = TT.newest_map
    TT.newest_map = lambda game_dir, now=None, pattern="*_terrain.json": None
    b9 = DATA["20261130_231709"]
    try:
        for on in (True, False):
            switch(on)
            lg9 = []
            t = T.Tactician(DB, log=lg9.append)
            t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified", "text": "x"}
            t.game_dir = None
            us = [dict(un(r[0], r[1], r[4], r[5], r[3], kind=r[2]), bearing=0.0) for r in b9["units"]]
            d = [(u["x"], u["z"]) for u in us if u["side"] == "E"]
            a = [(u["x"], u["z"]) for u in us if u["side"] == "A"]
            V.state(t)["load"] = V.choose(REAL, d, a, None, None, V.defender_block(t, d))
            t.anchor, t.face = (430.0, 20.0), (-112.0, -165.0)
            t.plan = {"intent": "Default plan: form a line.", "posture": "attack"}
            t.roles = {u["id"]: ("general" if u["id"] == "A1.1" else "line1") for u in us if u["side"] == "A"}
            t.phase, t.phase_since, t.step_since = "form", 0, 0
            t.gabil.avail, t.gabil.known = {}, True
            st9 = {"tick": 30, "phase": "battle", "units": us, "buildings": {}}
            st9["by_id"] = {u["id"]: u for u in us}
            t.step(st9)
            got[on] = (sorted(g["name"] for g in t.last_groups if g["name"].startswith("VIL1 ")),
                       getattr(t, "board", None) is not None, [x for x in lg9 if "error" in x.lower()])
    finally:
        TT.newest_map = _nm
        switch(True)
check("231709 full step (Beneventum, the AI attacks): the same VIL1 gap attack groups on and off, the board only on, "
      "no error line", not REAL or (got[True][0] == got[False][0] and any(x.endswith(" stage") for x in got[True][0])
                                    and got[True][1] and not got[False][1] and not got[True][2] and not got[False][2]),
      {k: (v[0][:3], v[1], v[2][:2]) for k, v in got.items()})

VC.VIL3_ON = ON
try:
    os.remove(V.VIL1B_FILE)
except OSError:
    pass
if fails:
    print("RESULT vil3: %d of %d FAILED: %s" % (len(fails), N[0], "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT vil3: OK (%d checks)" % N[0])
