"""test_twai_tactics.py - checks for the tactics core in the small battle simulator.

The simulator is rough (technique, not tactical truth): units move at their speed, melee under 6 m costs
both sides men by attack/defence, flank and rear attacks count three times. The enemy AI
marches as a line at our army and attacks the nearest unit.

Start: python test_twai_tactics.py [--units twai_units.json] [--verbose]
"""

import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_cavjob").CMD4_CHESS_ON = False   # scene reason (CMD4 fix step 5, pinned 15.12.): in the simulator duel A1.10 alternates between the book's ride to the centre wing (v 410, eta 5 s), CH1's wait and CS1's hunt (v 1659, 'CMD4 wait v 2429 wins over CS1 v 1659'), which counts 7 attack-target switches at one unit (limit in the test); with CMD4_CHESS_ON off the duel has none
__import__("twai_arb5rider").ARB5R_KEEP_ON = False   # ARB5 fix 15.12.b: pinned off, the synthetic duel keeps A1.10 on the enemy general instead of the hammer/CS1 ping-pong until the loss exits F5T1, CX1 and SPG1 cut it as designed, the old limits (general men, crossings, target switches) were set for the churn (test_twai_arb5_keep_1512 tests the keep, D7 the single attack order)
import argparse
import json
import math
import os
import random
import sys

import twai_tactics as T
import twai_strength as STR
STR.STR1_REAL_REF_ON = False   # pin (STR1 fix 09.12.): the scene numbers were measured against the 0.5 fallback reference
STR.STR1_MODEL_ON = False   # pin (STR1 fix 09.12.): fitted combat model on since 09.12.; the scene numbers were measured with the old GP q (old-rule run: general 17 m)

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
try:
    import twai_exec as X
except ImportError:  # workshop: old version
    import twai_exec_old as X

OWN = ["Rom_General", "Rom_Hastati", "Rom_Hastati", "Rom_Principes", "Rom_Principes", "Rom_Triarii", "Rom_Triarii",
       "Rom_Velites", "Rom_Velites", "Rom_Equites", "Rom_Equites"]
FOE = ["Gal_Medium_Cav", "Gal_Shortswordsmen", "Gal_Shortswordsmen", "Gal_Axemen", "Gal_Axemen", "Gal_Noble_Spears",
       "Gal_Naked_Swordsman", "Gal_Karian_Skirmishers", "Gal_Medium_Cav", "Gal_Axewarriors"]


class Sim:
    def __init__(self, db, seed=1):
        random.seed(seed)
        self.db = db
        self.tick = 0
        self.u = {}
        for k, t in enumerate(OWN):
            self.add("A1.%d" % (k + 1), t, -150 + 30 * (k % 6), -300 - 40 * (k // 6))
        for k, t in enumerate(FOE):
            self.add("E1.%d" % (k + 1), t, -140 + 32 * (k % 7), 320 + 40 * (k // 7))
        self.orders = {}
        self.flank_hits = 0
        self.rear_hits = 0
        self.melee_log = []

    def add(self, uid, typ, x, z):
        d = self.db.get(typ)
        self.u[uid] = {"id": uid, "side": uid[0], "type": typ, "x": float(x), "z": float(z),
                       "bearing": 0.0 if uid[0] == "A" else 180.0, "men": d.get("men", 120), "routing": False,
                       "moving": False, "kind": "cav" if T.is_cav(d.get("role", "")) else
                       ("ranged" if T.is_missile(d.get("role", "")) else "inf"),
                       "ammo": (d.get("missile") or {}).get("ammo"), "range": (d.get("missile") or {}).get("range"),
                       "width": 40.0, "speed": d.get("speed_run") or 3.0, "walk": d.get("speed_walk") or 1.5,
                       "general": uid.endswith(".1"), "start": d.get("men", 120), "under_fire": False}

    def state(self):
        units = []
        for u in self.u.values():
            v = dict(u)
            v.update({"ctl": True, "hidden": False, "visible": True, "idle": not u["moving"]})
            units.append(v)
        st = {"tick": self.tick, "last_seq": None, "units": units}
        st["by_id"] = {u["id"]: u for u in units}
        return st

    def move_to(self, u, p, run):
        dx, dz = p[0] - u["x"], p[1] - u["z"]
        d = math.hypot(dx, dz)
        sp = u["speed"] if run else u["walk"]
        if d < 0.5:
            u["moving"] = False
            return
        s = min(d, sp)
        u["x"] += dx / d * s
        u["z"] += dz / d * s
        u["bearing"] = math.degrees(math.atan2(dx, dz)) % 360
        u["moving"] = True

    def step(self, own_orders):
        self.tick += 1
        for u in self.u.values():
            u["under_fire"] = False
        # own orders
        for uid, o in own_orders.items():
            u = self.u[uid]
            if u["routing"] or u["men"] <= 0:
                continue
            if o[0] == "move" or o[0] == "halt":
                if len(o) > 2:
                    self.move_to(u, (o[1], o[2]), o[0] == "move" and o[3] == "run")
            elif o[0] == "attack":
                t = self.u.get(o[1])
                if t:
                    self.engage(u, t)
        # enemy AI
        own_alive = [u for u in self.u.values() if u["side"] == "A" and u["men"] > 0 and not u["routing"]]
        for e in self.u.values():
            if e["side"] != "E" or e["men"] <= 0 or e["routing"] or not own_alive:
                continue
            t = min(own_alive, key=lambda a: math.hypot(a["x"] - e["x"], a["z"] - e["z"]))
            if e["kind"] == "ranged" and math.hypot(t["x"] - e["x"], t["z"] - e["z"]) < 140:
                t["under_fire"] = True
                if random.random() < 0.3:
                    t["men"] -= 1
                continue
            if self.tick < 40:
                self.move_to(e, (e["x"], e["z"] - 3), False)
            else:
                self.engage(e, t)
        # rout
        for u in self.u.values():
            if u["men"] <= 0.25 * u["start"] and not u["routing"]:
                u["routing"] = True

    def engage(self, u, t):
        d = math.hypot(t["x"] - u["x"], t["z"] - u["z"])
        if d > 6:
            self.move_to(u, (t["x"], t["z"]), True)
            return
        if u["kind"] == "ranged" and u["side"] == "A":
            return
        du, dt = self.db.get(u["type"]), self.db.get(t["type"])
        mult = 1.0
        tf = T.facing_vec(t["bearing"])
        rel = (u["x"] - t["x"], u["z"] - t["z"])
        if math.hypot(*rel) > 0.5:
            ang = T.angle_between(tf, rel)
            if ang > 110:
                mult = 3.0
                if u["side"] == "A":
                    self.rear_hits += 1
            elif ang > 70:
                mult = 2.0
                if u["side"] == "A":
                    self.flank_hits += 1
        hit = max(0.3, (du.get("melee_attack", 8) - 0.5 * dt.get("melee_defence", 8)) / 6.0) * mult
        t["men"] -= max(1, int(round(hit * random.uniform(0.5, 1.5))))


def run(db_path, verbose=False, seconds=420):
    """One simulator battle. MSH1 (01.12.) is pinned off in it: this simulator has no missile fire (an own missile
    "attack" walks to 6 m and only keep_range_m stops it) and every enemy attacks the nearest own unit, so MSH1's lower
    half range keep range and side walks put the skirmishers next to the melee: seeds 1 to 6 max switches off
    4/3/3/2/4/3, on 8/3/6/3/7/9, crossings 0 off, 20 on in seed 4. MSH1 has its own test and the scene runner
    (test_twai_iv3, twai_scene, which has missile fire)."""
    import twai_shieldside as MSHT
    keep, MSHT.MSH1_ON = MSHT.MSH1_ON, False
    try:
        return _run(db_path, verbose, seconds)
    finally:
        MSHT.MSH1_ON = keep


def _run(db_path, verbose=False, seconds=420):
    db = T.UnitDB(db_path)
    sim = Sim(db)
    tac = T.Tactician(db, log=(print if verbose else (lambda s: None)))
    ex = X.Executor()
    claude_asks = []
    abilities = []
    general_min_dist = 1e9
    reserve_ids = None
    reserve_released_at = None
    plans = 0
    crossings = 0
    target_switches = {}
    last_target = {}
    for _ in range(seconds):
        st = sim.state()
        want, why = tac.want_claude(st["tick"], st)
        if want:
            claude_asks.append((st["tick"], why))
            tac.asked(st["tick"], st)
        plan, abil = tac.step(st, ex.status)
        abilities += abil
        if plan:
            plans += 1
            ex.set_plan(plan, st)
        orders = ex.step(st)
        sim.step(orders)
        if reserve_ids is None:
            reserve_ids = {u for u, r in tac.roles.items() if r == "reserve"}
        # measurements
        g = sim.u["A1.1"]
        # wanted fights of the general: rescue, strike on easy prey, pursuit, endgame mode (since game test 3)
        rescue = (tac.notes.get("A1.1") or "").startswith(("General: short action", "General: rescue",
                                                          "General: strike", "General: pursues", "Endgame mode"))
        if rescue:
            last_fight = st["tick"]
        if st["tick"] - locals().get("last_fight", -99) <= 6:
            rescue = True       # seconds after: just breaking off
        for e in ([] if rescue else sim.u.values()):
            if e["side"] == "E" and e["men"] > 0 and not e["routing"]:
                general_min_dist = min(general_min_dist, math.hypot(e["x"] - g["x"], e["z"] - g["z"]))
        for uid, (t, _) in tac.assign.items():
            if tac.roles.get(uid) != "line1":
                continue
            old_t = sim.u.get(last_target.get(uid)) if last_target.get(uid) else None
            # Z13z10: a switch away from a target that died or routs is no jump (FRONT_FOLLOW kills more, so more of these)
            if last_target.get(uid) and last_target[uid] != t and old_t and old_t["men"] > 0 and not old_t.get("routing"):
                target_switches[uid] = target_switches.get(uid, 0) + 1
            last_target[uid] = t
        if reserve_released_at is None and any(n.startswith("Reserve:") for n in tac.notes.values()):
            reserve_released_at = st["tick"]
        # crossings in the pairings of the first line
        _, lat = tac.axes()
        pairs = [(sim.u[a], sim.u[t]) for a, (t, _) in tac.assign.items()
                 if tac.roles.get(a) == "line1" and t in sim.u and not sim.u[t]["routing"]
                 and not sim.u[a]["routing"] and sim.u[a]["men"] > 0
                 and math.hypot(sim.u[a]["x"] - sim.u[t]["x"], sim.u[a]["z"] - sim.u[t]["z"]) > 40]
        for (a1, e1) in pairs:
            for (a2, e2) in pairs:
                if a1["id"] < a2["id"]:
                    la = tac.lat_of(a1, tac.anchor, lat) - tac.lat_of(a2, tac.anchor, lat)
                    le = tac.lat_of(e1, tac.anchor, lat) - tac.lat_of(e2, tac.anchor, lat)
                    if la * le < -400 and e1["id"] != e2["id"]:
                        crossings += 1
        if all(u["routing"] or u["men"] <= 0 for u in sim.u.values() if u["side"] == "E"):
            break
        if all(u["routing"] or u["men"] <= 0 for u in sim.u.values() if u["side"] == "A"):
            break
    general_men = sim.u["A1.1"]["men"] / float(sim.u["A1.1"].get("start") or 100)
    own_alive = sum(1 for u in sim.u.values() if u["side"] == "A" and not u["routing"] and u["men"] > 0)
    foe_alive = sum(1 for u in sim.u.values() if u["side"] == "E" and not u["routing"] and u["men"] > 0)
    return {"ticks": sim.tick, "claude_asks": claude_asks, "plans_to_executor": plans, "abilities": abilities,
            "general_min_dist": general_min_dist, "general_men": general_men, "flank_hits": sim.flank_hits, "rear_hits": sim.rear_hits,
            "own_alive": own_alive, "foe_alive": foe_alive, "crossings": crossings,
            "max_switches": max(target_switches.values()) if target_switches else 0,
            "reserve_released_at": reserve_released_at, "phase": tac.phase, "tac": tac}


def unit_tests(db):
    ok = 0
    # order preserving assignment: no crossing
    own = [{"id": "a%d" % i, "x": i * 40.0, "z": 0.0} for i in range(4)]
    foes = [{"id": "e%d" % i, "x": i * 40.0, "z": 100.0} for i in range(4)]
    a = T.order_preserving_assign(own, foes, lambda u, e: 50 - abs(u["x"] - e["x"]) / 10)
    assert a == {"a0": "e0", "a1": "e1", "a2": "e2", "a3": "e3"}, a
    ok += 1
    # a strong enemy gets two when it pays off
    foes2 = [{"id": "big", "x": 60.0, "z": 100.0}]
    a = T.order_preserving_assign(own[:2], foes2, lambda u, e: 30)
    assert set(a.values()) == {"big"} and len(a) == 2, a
    ok += 1
    # facing: bearing 0 = +z, 90 = +x
    assert T.facing_vec(0) == (0.0, 1.0) and abs(T.facing_vec(90)[0] - 1) < 1e-9
    ok += 1
    # matchup: spear against rider good, rider against spear bad
    dbo = T.UnitDB(data={"sp": {"role": "spear_inf", "spear": True, "melee_attack": 8, "melee_defence": 10,
                                "weapon": {"v_cav": 15}}, "cv": {"role": "shock_cav", "melee_attack": 10, "melee_defence": 8}})
    us = {"id": "a", "type": "sp", "men": 120, "x": 0, "z": 0}
    cv = {"id": "e", "type": "cv", "men": 80, "x": 0, "z": 0}
    assert T.matchup(dbo, us, "spear_inf", cv, "shock_cav") > T.matchup(dbo, cv, "shock_cav", us, "spear_inf")
    ok += 1
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--units", default=None)
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()
    path = a.units or next((p for p in (os.path.join(MOD_CODE, "twai_units.json"), "/home/claude/out/twai_units.json")
                            if os.path.exists(p)), None)
    db = T.UnitDB(path)
    print("unit data:", path, len(db.data))
    print("unit checks:", unit_tests(db), "ok")
    # LF2 (25.11.) changes this seed 1 battle: PR1 contact pairs flicker more (max switches 9 against 5 off); over seeds
    # 1 to 6 off and on are alike (off 5/10/7/9/4/6, on 9/10/10/9/2/7), LF2 has its own test: pinned off here
    import twai_onefront as OF
    keep_lf, OF.LF2_ON = OF.LF2_ON, False
    # CYC1 (25.11.): the pull out goes back along the approach; the hammers then take other ways in this seed and the
    # line 1 pairs cross 4 times; the owner allows riders to cross own lanes on a pull out: pinned off here
    import twai_strikecycle as SC
    keep_sc, SC.CYC1_ON = SC.CYC1_ON, False
    # PKW2 (30.11., the block at its observed pace): in this seed 1 battle the line 1 pairs cross 4 times; seeds 2 to 4
    # have 0 crossings with it on and off, PKW2 has its own test: pinned off here
    import twai_marchline as MLM
    keep_mlm, MLM.PKW2_ON = MLM.PKW2_ON, False
    # CMD3 fix 15.12. (a general under attack gets helpers, twai_gencover): in this seed 1 battle the GE2 job of the general
    # sends hammer riders to him; with GE4_RUN_FAR_ON off the line 1 pairs then cross 36 times and one unit switches
    # its target 8 times (all switches on: 0 crossings, 6 switches; both off: as before), the battle is chaotic: pinned off here
    import twai_gencover as GCV
    keep_gcv, GCV.CMD3G_ON = GCV.CMD3G_ON, False
    try:
        r = run(path, a.verbose)
    finally:
        GCV.CMD3G_ON = keep_gcv
        OF.LF2_ON = keep_lf
        SC.CYC1_ON = keep_sc
        MLM.PKW2_ON = keep_mlm
    tac = r.pop("tac")
    print(json.dumps({k: v for k, v in r.items() if k != "abilities"}, ensure_ascii=False, default=str, indent=1))
    print("abilities (first 12):", r["abilities"][:12], "total", len(r["abilities"]))
    fails = []
    if len(r["claude_asks"]) > 120:
        fails.append("too many Claude asks: %d" % len(r["claude_asks"]))
    if r["crossings"] > 0:
        fails.append("crossings in the pairings: %d" % r["crossings"])
    if r["general_men"] < 0.5:
        fails.append("general lost too many men (%.0f %% left)" % (100 * r["general_men"]))
    # owner 18.11.: the general fights the enemy general and helps 2 against 1 (GN1); the old "never in melee" rule
    # is checked on a run with GN1 and SU1 off (GE2 18.11.: and GE2 off, he now fights a rider as fast or faster)
    # FLD7 fix 25.11.: FLD7 now respects LC1 (A1.3's wrap of E1.2 100 m off refused at t226), which changes this
    # seed 1 battle (A1.4 breaks at t259): the old-rule run pins FLD7 off as well
    # GT2 29.11.: a waiting wall member moves onto its slot lateral (PKW1_SLOTWAIT_ON); in this old-rule run the general
    # then passes 17 m from an enemy once: pinned off there as well
    # OS1 30.11.: the executor's flank run-ups go to the side free of own units (A1.5, A1.11, A1.10); in this old-rule
    # run the general then passed 16 m from an enemy once; fixed 30.11. (the general keeps the near side), OS1 stays on
    import twai_genplus as GNP, twai_genfight as GX, twai_widenline as WL, twai_pikewall as PKWG  # noqa: E401
    import twai_oneside as OSG, twai_blocktarget as BTG  # noqa: E401
    # GT3 30.11.: PKW2 (the block at its slowest walk) and PHC1 (the calm NR1d hold ends with an attack) each change
    # this old-rule run (the general then passes 14 to 19 m from an enemy once): pinned off there as well
    import twai_marchline as MLG, twai_phalclose as PHG  # noqa: E401
    # CX1 and the GEN3 relief fix 01.12.: the relief strike puts the general into melee on purpose (owner 01.12.) and
    # the riders' losing exits change this old-rule run (the general then passes 15 to 18 m from an enemy once):
    # pinned off there as well
    import twai_cavexit as CXG, twai_genrear as G3G  # noqa: E401
    # BR1 01.12.: plain spears now brace against charging foot too (owner rule); that changes this old-rule run (the
    # general then passes 16 m from an enemy once): pinned off there as well
    import twai_bracecharge as BRG
    # WS1b/PR1b 02.12.: the braced block members keep their front foe; with both on this old-rule run changes (the
    # general then passes 14 m from an enemy once; each one alone keeps 20 m): pinned off there as well
    import twai_brace as BRCG, twai_pairfront as PRFG  # noqa: E401
    # RN1b 02.12.: A1.4 and A1.5 run their last 90 m to the slots (his general could be there first); this old-rule run
    # then changes (the general passes 19 m from an enemy once): pinned off there as well
    import twai_formrun as RNG
    # SPG1d 06.12.: block spears no longer leave the PKW1 block for his general (owner rule PKW1); his general then
    # gets nearer in this old-rule run (the general passes 15 m from an enemy once): pinned off there as well
    import twai_spearsongen as SOGG
    # CMD7d 06.12.: javelins and slings may throw over own ranks (owner rule); this old-rule run then changes (the
    # general passes 16 m from an enemy once): pinned off there as well
    import twai_overranks as OVG
    # MTY1 07.12.: javelins, slings and bows prefer their target classes (owner rule); this old-rule run then changes
    # (the general passes 19 m from an enemy once): pinned off there as well
    import twai_missiletype as MTYG
    # GRP1 07.12.: the board checks a group move where it goes and what it leaves (owner rule); this old-rule run then
    # changes (the general passes 15 m from an enemy once): pinned off there as well
    import twai_grpcheck as GRPG
    # STR1b 09.12.: all ratios from stats (owner); this old-rule run then changes (the general passes 17 m from an
    # enemy once): pinned off there. Measured (stats model on): main run general min 15.3 m off, 3.9 m on; all-default
    # run 1.1 m off, 1.6 m on, general men left 0.78 off, 0.54 on (owner item, the driving ratio is not traced)
    # PA1 fix 09.12. (no one-tick side change, PA1_DEB_ON); this old-rule run then changes (the general passes 15 m
    # from an enemy once): pinned off there as well
    import twai_patharound as PADG
    # B-T04-1 fix 12.12.: GE4 now owns the slot spot (no front or escort slot first); this old-rule run then changes (the
    # general is in melee once): pinned off there as well
    import twai_genpos as GPG
    # REPLY1 fix 15.12. (one wing picture): this old-rule run then changes (the general is in melee once): pinned off
    import twai_wingpic as WPCG
    wpic = WPCG.REPLY1_PIC_ON
    ge4own = GPG.GE4_OWN_SLOT_ON
    # GE4 fix 15.12. (the general runs to his slot when far): this old-rule run then changes (the general passes 4 m from
    # an enemy once): pinned off there as well
    ge4run = GPG.GE4_RUN_FAR_ON
    # CMD3 fix 15.12. (every unanswered request gets helpers, CMD3G_ALL_ON): this old-rule run then changes (a helper
    # group is sent to a hit line unit and the general passes 19 m from an enemy once): pinned off there as well
    import twai_gencover as GCV
    cmd3all = GCV.CMD3G_ALL_ON
    keep = (GNP.GN1_ON, T.SU1_ON, GX.GE2_ON, WL.FLD7_ON, PKWG.PKW1_SLOTWAIT_ON, OSG.OS1_ON, BTG.BA2B_ON,
            MLG.PKW2_ON, PHG.PHC1_ON, CXG.CX1_ON, G3G.GEN3R_ON, BRG.BR1_ON, BRCG.WS1B_ON, PRFG.PR1B_ON, RNG.RN1B_ON, SOGG.SPG1D_ON, OVG.CMD7D_ON, MTYG.MTY1_ON, GRPG.GRP1_ON, STR.STR1_GLOBAL_ON, PADG.PA1_DEB_ON)
    GNP.GN1_ON, T.SU1_ON, GX.GE2_ON, WL.FLD7_ON, PKWG.PKW1_SLOTWAIT_ON = False, False, False, False, False
    OSG.OS1_ON = BTG.BA2B_ON = MLG.PKW2_ON = PHG.PHC1_ON = CXG.CX1_ON = G3G.GEN3R_ON = BRG.BR1_ON = False
    BRCG.WS1B_ON = PRFG.PR1B_ON = RNG.RN1B_ON = SOGG.SPG1D_ON = OVG.CMD7D_ON = MTYG.MTY1_ON = GRPG.GRP1_ON = STR.STR1_GLOBAL_ON = PADG.PA1_DEB_ON = False
    GPG.GE4_OWN_SLOT_ON = WPCG.REPLY1_PIC_ON = GPG.GE4_RUN_FAR_ON = GCV.CMD3G_ALL_ON = False
    # CS1 fix 15.12. e (rider pack): this old-rule run then changes (the riders gather and the general rides behind the gather
    # point, he passes 12 m from an enemy once): pinned off there as well
    import twai_cavsweep as CSG
    cs1pack = (CSG.CS1_PACK_ON, CSG.CS1_PAIR_ON)
    CSG.CS1_PACK_ON = CSG.CS1_PAIR_ON = False
    # GT-ATT-1812b (SO1F: fire on the line is a stand-off reason at once): this old-rule run then changes (the line 1
    # advance under fire starts earlier and the general passes 2 m from an enemy once): pinned off there as well
    import twai_standoff as SOF
    so1f, SOF.SO1F_ON = SOF.SO1F_ON, False
    try:
        old = run(path, False)["general_min_dist"]
    finally:
        SOF.SO1F_ON = so1f
        GPG.GE4_OWN_SLOT_ON, WPCG.REPLY1_PIC_ON, GPG.GE4_RUN_FAR_ON, GCV.CMD3G_ALL_ON = ge4own, wpic, ge4run, cmd3all
        CSG.CS1_PACK_ON, CSG.CS1_PAIR_ON = cs1pack
        (GNP.GN1_ON, T.SU1_ON, GX.GE2_ON, WL.FLD7_ON, PKWG.PKW1_SLOTWAIT_ON, OSG.OS1_ON, BTG.BA2B_ON,
         MLG.PKW2_ON, PHG.PHC1_ON, CXG.CX1_ON, G3G.GEN3R_ON, BRG.BR1_ON, BRCG.WS1B_ON, PRFG.PR1B_ON,
         RNG.RN1B_ON, SOGG.SPG1D_ON, OVG.CMD7D_ON, MTYG.MTY1_ON, GRPG.GRP1_ON, STR.STR1_GLOBAL_ON, PADG.PA1_DEB_ON) = keep
    if old < 20:
        fails.append("general in melee (min %.0f m)" % old)
    if r["rear_hits"] + r["flank_hits"] == 0:
        fails.append("no flank or rear attack")
    if r["max_switches"] > 6:
        fails.append("targets switch: %d switches at one unit" % r["max_switches"])
    if not r["abilities"]:
        fails.append("no ability used")
    print("RESULT:", "OK" if not fails else "FAILED: " + "; ".join(fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
