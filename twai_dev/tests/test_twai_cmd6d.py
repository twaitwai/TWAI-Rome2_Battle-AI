"""test_twai_cmd6d.py - CMD6d (fix 06.12.2026, game test 20261206_000910 battle 1): the line 1 leader's book binds
(twai_linebook.py, switch CMD6D_ON, hook in twai_cmdlead._commit). Synthetic scenes in metres (the line faces +z from
the anchor (0, 0), lateral = x), types from twai_units.json. Section A is the game case at the CMD6b settle point: the
block flank A1.6 has its slot target E1.5 in the book; PR1 pairs it by distance with E1.7 beside the block (a walk
off), LH1 puts it back on E1.5. Switch off the book follows the last writer (the game fault "CMD6b: A1.6 book E1.7 ->
E1.5 (Line 1 LH1 A1.6)"); on the book holds E1.5. Section B: the release rules 1 to 6 and what the book leaves alone.
Section C: switch off, errors and the full Tactician.step battle of test_twai_tactics (seed 1) on and off.
Start: python twai_dev\\tests\\test_twai_cmd6d.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_cavsweep").CS1_PAIR_ON = False   # CS1 fix 16.12. pin: C3 pins exact battles of seed 1 in an old switch setup; measured over 16 seeds in that setup the pairs are neutral (own 442 against 355 men, his 1135 against 1012)
import twai_pursuit2 as _P2PIN   # noqa: E402
_P2PIN.PU2_PLAYER_HOPELESS_ON = False   # PU2 fix 14.12.: this file expects riders that chase routers; the gate itself is tested in test_twai_pu2_hopeless.py
__import__("twai_genpos").GE4_RUN_FAR_ON = __import__("twai_gencover").CMD3G_ON = False   # GE4 fix and CMD3 fix 15.12. pin: the general runs to his slot and the riders and foot come to a general under attack; these pinned seed 1 battles change (their exact numbers are checked)
__import__("twai_strength").STR1_GLOBAL_ON = False   # STR1b pin 09.12. (owner: all ratios from stats): C3/C4 pin the exact seed 1 battles of 06.12. (cost); on stats with the model (LF2, CYC1, PKW2 off) CMD6d on gives 10 pairing crossings, off 0 (own alive 6 on, 5 off): CMD6d item under stats
# REPLY1 pin: C3 compares CMD6d on and off with the 06.12. numbers of seed 1 (REPLY1 changes that battle)
__import__("twai_reply").REPLY1_ON = False
__import__("twai_overranks").CMD7D_ON = False   # this test pins exact simulated battles measured before CMD7d (CMD7d on: C3 flank 137, own 5/4 vs the pinned 173, own 6, foe 4)
__import__("twai_bracecharge").BR1_ON = False   # BR1 fix 09.12. pin (BR1 on by default now): C3/C4 pin the exact seed 1 battles measured with BR1 off
import copy
import os

import twai_cmdlead as LD
import twai_linebook as LB
import twai_pairfront as PRF
import twai_pikewall as PKW
import twai_tactics as T
import test_twai_tactics as TT

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
PIKE, HOP, SWORD, GEN, CAV = ("Gre_Bronze_Shield_Pike", "AOR_9_lucanian_hoplites", "Gal_Shortswordsmen", "Rom_General",
                              "Gre_Royal_Cav")
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=40.0, **kw):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
         "ammo": None, "general": uid == "A1.1", "width": width, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}
    u.update(kw)
    return u


def scene(tick, units):
    return {"tick": tick, "phase": "battle", "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}


def tactician(logs, st, roles):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = "engage", 0, {"intent": "x", "posture": "attack"}, dict(roles)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.battle = {"kind": "field", "ai": "attacker"}
    t.notes, t.tick = {}, st["tick"]
    return t


def board(tick, own):
    """A hand board of the CMD1 shape with a CMD2 goal "attack", every sector "pin" (own: sector -> ids)."""
    secs = {s: {"own": list(own.get(s, ())), "enemy": [], "contact": 0, "cls_stable": "even", "ratio": 1.0, "lost": 0}
            for s in ("left", "centre", "right")}
    units = {uid: {"sector": s} for s in own for uid in own[s]}
    return {"tick": tick, "sectors": secs, "goal": {"army": "attack", "main": None, "formations": {},
                                                    "sectors": {"left": "pin", "centre": "pin", "right": "pin"}},
            "formations": {"line1": {"members": sorted(units), "units": units, "contact": 0, "held": []}}}


BROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1"}
BOWN = {"left": ["A1.3"], "centre": ["A1.2"], "right": ["A1.6"]}


def block_scene(tick, move=None, extra=()):
    """Block A1.3 (hoplite), A1.2 (pike), A1.6 (hoplite) at z 0, slots -42, 0, 42. E1.5 in front of A1.6's slot,
    E1.7 53 m beside it (beyond the block frontage and its margin: a walk off)."""
    move = move or {}
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.3", HOP, -42, 0), unit("A1.2", PIKE, 0, 0), unit("A1.6", HOP, 42, 0)]
    for eid, x, z in (("E1.2", -42, 40), ("E1.4", 0, 40), ("E1.5", 42, 45), ("E1.7", 95, 25)):
        x, z = move.get(eid, (x, z))
        us.append(unit(eid, SWORD, x, z))
    return scene(tick, us + list(extra))


def block_tick(t, st, groups):
    """One field tick at the settle point: PKW1's late pass (BA2 geometry for BA2c), then the writer groups of the
    tick replace A1.6's group, then CMD6b settle. Returns the groups."""
    t.tick = st["tick"]
    for u in st["units"]:
        t.poshist.setdefault(u["id"], []).append((st["tick"], u["x"], u["z"]))
    gs = [{"name": "Line 1", "units": ["A1.3", "A1.2", "A1.6"], "task": "move", "to": [0, 0], "shape": "line",
           "face": [0, 300], "run": False}]
    keep, PRF.PR1_ON = PRF.PR1_ON, False
    try:
        PKW.apply(t, st, gs, t.foes(st))
    finally:
        PRF.PR1_ON = keep
    ids = {x for g in groups for x in g["units"]}
    gs = [dict(g, units=[x for x in g["units"] if x not in ids]) for g in gs]
    gs = [g for g in gs if g["units"]] + copy.deepcopy(groups)
    t.board = board(st["tick"], BOWN)
    LD.settle(t, st, gs, t.foes(st))
    return gs


def atk(name, uid, target, units=None):
    return {"name": name, "units": list(units or [uid]), "task": "attack", "target": target, "run": True}


def gof(groups):
    return {x: g for g in groups for x in g["units"]}


def book(t, uid):
    return ((t.__dict__.get("_cmd6b") or {}).get("book", {}).get(uid) or {}).get("target")


def case(writer, move=None, extra=(), pre=None, uid="A1.6", first=("Line 1 pike wall A1.6", "E1.5")):
    """Tick 10: the first writer books; tick 11: writer (name, target). Returns (tac, groups of tick 11, logs)."""
    logs = []
    st = block_scene(10)
    t = tactician(logs, st, BROLES)
    block_tick(t, st, [atk(first[0], uid, first[1])])
    if pre:
        pre(t)
    st = block_scene(11, move, extra)
    gs = block_tick(t, st, [writer] if isinstance(writer, dict) else writer)
    return t, gs, logs


GAME = [("Line 1 pike wall A1.6", "E1.5"), ("Pair A1.6", "E1.7"), ("Pair A1.6", "E1.7"), ("Line 1 LH1 A1.6", "E1.5"),
        ("Pair A1.6", "E1.7"), ("Line 1 LH1 A1.6", "E1.5")]


def game(on):
    LB.CMD6D_ON = on
    try:
        logs, rows = [], []
        st = block_scene(10)
        t = tactician(logs, st, BROLES)
        for k, (name, tg) in enumerate(GAME):
            gs = block_tick(t, block_scene(10 + k), [atk(name, "A1.6", tg)])
            rows.append((gof(gs)["A1.6"].get("target"), book(t, "A1.6")))
        return t, rows, logs
    finally:
        LB.CMD6D_ON = True


print("--- A. the game case (00:18:24 to 00:18:50): PR1 and LH1 take turns on the block flank A1.6")
t_off, r_off, l_off = game(False)
t_on, r_on, l_on = game(True)
flips = lambda rows: sum(1 for a, b in zip(rows, rows[1:]) if a[1] != b[1])  # noqa: E731
check("A1 switch off (the game fault): the book follows the last writer, 4 flips, 'CMD6b: A1.6 book E1.5 -> E1.7 "
      "(Pair A1.6)' logged", flips(r_off) == 4 and "CMD6b: A1.6 book E1.5 -> E1.7 (Pair A1.6)" in l_off,
      (r_off, [x for x in l_off if x.startswith("CMD6")]))
check("A2 switch off: A1.6 attacks E1.7 beside the block on ticks 11, 12 and 14 (the walk off goes out)",
      [r[0] for r in r_off] == ["E1.5", "E1.7", "E1.7", "E1.5", "E1.7", "E1.5"], r_off)
check("A3 switch on: book and group target E1.5 on every tick (no flip)", all(r == ("E1.5", "E1.5") for r in r_on), r_on)
check("A4 switch on: tac.assign keeps the booked target and its time (E1.5 since tick 10)",
      t_on.assign.get("A1.6") == ("E1.5", 10), t_on.assign.get("A1.6"))
want = ("CMD6d: A1.6 keeps E1.5 (book), Pair A1.6 wanted E1.7 (it would walk 53 m off its slot, 13 m beyond the block "
        "frontage and its 20 m margin)")
check("A5 switch on: '%s' logged once (one line per key per 30 s)" % want, l_on.count(want) == 1,
      [x for x in l_on if x.startswith("CMD6")])
check("A6 switch on: no 'CMD6b: A1.6 book' change line, the leader counted 3 kept requests",
      not any(x.startswith("CMD6b: A1.6 book") for x in l_on) and t_on.__dict__["_cmd6d"]["kept"] == 3,
      ([x for x in l_on if x.startswith("CMD6")], t_on.__dict__.get("_cmd6d")))

print("--- B. release rules and what the book leaves alone")
t, gs, lg = case(atk("Pair A1.6", "A1.6", "E1.7"), move={"E1.7": (55, 18)})
check("B1 rule 2: A1.6 touches E1.7 (20 m): the new enemy wins (a melee is never refused)",
      gof(gs)["A1.6"]["target"] == "E1.7" and book(t, "A1.6") == "E1.7", (gof(gs)["A1.6"], book(t, "A1.6")))
t, gs, lg = case(atk("Pair A1.6", "A1.6", "E1.4"), move={"E1.5": (42, 20)})
check("B2 rule 1: A1.6 touches its booked E1.5 (20 m): the book stays against PR1's E1.4, logged '(its melee)'",
      gof(gs)["A1.6"]["target"] == "E1.5" and any(x.startswith("CMD6d: A1.6 keeps E1.5") and x.endswith("(its melee)")
                                                  for x in lg), (gof(gs)["A1.6"], [x for x in lg if "CMD6d" in x]))
logs3 = []
s10 = block_scene(10)
t3 = tactician(logs3, s10, BROLES)
block_tick(t3, s10, [atk("Line 1 pike wall A1.6", "A1.6", "E1.5")])
s11 = block_scene(11)
s11["by_id"]["E1.5"]["routing"] = True
g3 = gof(block_tick(t3, s11, [atk("Pair A1.6", "A1.6", "E1.7")]))
check("B3 rule 3: the booked E1.5 routs: the writer's E1.7 is booked", g3["A1.6"]["target"] == "E1.7"
      and book(t3, "A1.6") == "E1.7", (g3["A1.6"], book(t3, "A1.6")))
t, gs, lg = case(atk("Pair A1.6", "A1.6", "E1.7"), pre=lambda t: t.__dict__.setdefault("_lh1", {}).setdefault(
    "drop", {}).update({"A1.6": ("E1.5", 10)}))
t2, gs2, _l2 = case(atk("Pair A1.6", "A1.6", "E1.7"), pre=lambda t: t.block.update({("A1.6", "E1.5"): 40}))
check("B4 rule 3: LH1 dropped E1.5 as bait, or E1.5 is blocked for A1.6: the writer's E1.7 is booked",
      gof(gs)["A1.6"]["target"] == "E1.7" and gof(gs2)["A1.6"]["target"] == "E1.7", (gof(gs)["A1.6"], gof(gs2)["A1.6"]))
t, gs, lg = case(atk("Line 1 LH1 A1.6", "A1.6", "E1.8"), move={"E1.5": (100, 40)},
                 extra=[unit("E1.8", SWORD, 45, 50)])
check("B5 rule 4: the booked E1.5 moved 58 m beside the slot (walk off), the writer's E1.8 lies in front of it: "
      "E1.8 is booked, logged 'CMD6d: A1.6 book E1.5 -> E1.8 (it would walk ...)'",
      gof(gs)["A1.6"]["target"] == "E1.8" and book(t, "A1.6") == "E1.8"
      and any(x.startswith("CMD6d: A1.6 book E1.5 -> E1.8 (it would walk") for x in lg),
      (gof(gs)["A1.6"], [x for x in lg if "CMD6" in x]))

LROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1"}
LOWN = {"left": ["A1.2"], "right": ["A1.3"]}


def line_case(e_new, e_old=(40, 70), other=None, tick0=10):
    """Two sword units A1.2 (-40, 0) and A1.3 (40, 0); A1.3 booked on E1.3, then a Pair writer wants E1.4."""
    logs = []
    us = lambda k: scene(k, [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", SWORD, -40, 0),   # noqa: E731
                             unit("A1.3", SWORD, 40, 0), unit("E1.2", SWORD, -40, 60),
                             unit("E1.3", SWORD, e_old[0], e_old[1]), unit("E1.4", SWORD, e_new[0], e_new[1])])
    st = us(tick0)
    t = tactician(logs, st, LROLES)
    for k, tg in ((tick0, "E1.3"), (tick0 + 1, "E1.4")):
        s = us(k)
        t.tick = k
        t.board = board(k, LOWN)
        if other:
            t.assign["A1.2"] = (other, tick0)
        gs = [atk("Pair A1.2", "A1.2", other or "E1.2"), atk("Pair A1.3", "A1.3", tg)]
        LD.settle(t, s, gs, t.foes(s))
    return gof(gs)["A1.3"]["target"], logs


near20, _l = line_case((40, 50))
near10, l10 = line_case((40, 60))
check("B6 rule 5 (owner PR1 switch 15 m): both in A1.3's lane, E1.4 20 m nearer: E1.4; 10 m nearer: the book keeps "
      "E1.3, logged '10 m nearer only'", near20 == "E1.4" and near10 == "E1.3"
      and any(x.endswith("(10 m nearer only)") for x in l10), (near20, near10, [x for x in l10 if "CMD6d" in x]))
cross, lc = line_case((55, 70), e_old=(25, 70), other="E1.4")   # A1.2 on E1.4 (55, 70), A1.3 booked E1.3 (25, 70)
check("B7 rule 7: keeping the book would cross A1.2's pair: the writer's enemy wins (paths never cross)",
      cross == "E1.4" and not any("CMD6d: A1.3 keeps" in x for x in lc), (cross, [x for x in lc if "CMD6" in x]))
t, gs, lg = case(atk("Pair A1.6", "A1.6", "E1.7"), move={"E1.5": (42, 130), "E1.7": (80, 20)})
check("B11 rule 6: the booked E1.5 is 130 m away, the writer's E1.7 (a walk off) 43 m: more than CMD6D_FAR_M farther, "
      "the book lets E1.7 in (no long walk for a book; 20 seeds: own units lost without it)",
      gof(gs)["A1.6"]["target"] == "E1.7" and not any("CMD6d: A1.6 keeps" in x for x in lg),
      (gof(gs)["A1.6"], [x for x in lg if "CMD6" in x]))
t, gs, lg = case(atk("Line 1 two", "A1.6", "E1.4", units=["A1.2", "A1.6"]))
g = gof(gs)
check("B8 a group of several on A1.2's slot target E1.4 (a walk into A1.2 for A1.6): A1.6 alone into 'Line 1 CMD6b "
      "A1.6' on its book E1.5, A1.2 (booked E1.4) stays in the group",
      g["A1.6"]["name"] == "Line 1 CMD6b A1.6" and g["A1.6"]["target"] == "E1.5" and g["A1.6"]["units"] == ["A1.6"]
      and g["A1.2"]["name"] == "Line 1 two" and g["A1.2"]["target"] == "E1.4" and g["A1.2"]["units"] == ["A1.2"],
      {u: (g[u]["name"], g[u]["target"], g[u]["units"]) for u in ("A1.2", "A1.6")})
t, gs, lg = case(atk("Pair A1.6", "A1.6", "E1.9"), extra=[unit("E1.9", CAV, 60, 50, 60, 30.0)])
check("B9 a rider target (A2b: the brace against riders wins) is left alone: A1.6 attacks E1.9, the book row stays",
      gof(gs)["A1.6"]["target"] == "E1.9" and book(t, "A1.6") == "E1.5", (gof(gs)["A1.6"], book(t, "A1.6")))
t, gs, lg = case(atk("Relief SU1 A1.6", "A1.6", "E1.7"))
check("B10 another writer's group (SU1 relief) is left alone and the book row drops (CMD6b rule 1, as before)",
      gof(gs)["A1.6"]["target"] == "E1.7" and gof(gs)["A1.6"]["name"] == "Relief SU1 A1.6" and book(t, "A1.6") is None,
      (gof(gs)["A1.6"], book(t, "A1.6")))

print("--- C. switch off, errors, full Tactician.step battle")
check("C1 switch off: ask returns the writer's enemy, no tac._cmd6d, no CMD6d line",
      "_cmd6d" not in t_off.__dict__ and not any(x.startswith("CMD6d") for x in l_off), t_off.__dict__.get("_cmd6d"))
le = []
te = tactician(le, block_scene(10), BROLES)
te.__dict__["_cmd6d"] = {"tick": 0, "said": {}, "kept": 0, "err": False}
e7 = block_scene(10)["by_id"]["E1.7"]
got = LB.ask(te, {"tick": 10, "by_id": None}, [], {}, {"id": "A1.6"}, {"target": "E1.5"}, e7, 10)
got2 = LB.ask(te, {"tick": 11, "by_id": None}, [], {}, {"id": "A1.6"}, {"target": "E1.5"}, e7, 11)
check("C2 broken input: the writer's enemy, never raises, one 'CMD6d error' line",
      got is e7 and got2 is e7 and sum(1 for x in le if x.startswith("CMD6d error")) == 1, le)


def battle(on, pinned):
    """test_twai_tactics seed 1 (real Tactician.step every second); pinned: LF2, CYC1 and PKW2 off as in its main."""
    import twai_marchline as MLM
    import twai_onefront as OF
    import twai_strikecycle as SC
    keep = (LB.CMD6D_ON, OF.LF2_ON, SC.CYC1_ON, MLM.PKW2_ON)
    LB.CMD6D_ON = on
    if pinned:
        OF.LF2_ON = SC.CYC1_ON = MLM.PKW2_ON = False
    try:
        return TT.run(os.path.join(MOD_CODE, "twai_units.json"))
    finally:
        LB.CMD6D_ON, OF.LF2_ON, SC.CYC1_ON, MLM.PKW2_ON = keep


nums = lambda r: (r["flank_hits"], r["rear_hits"], r["own_alive"], r["foe_alive"], r["max_switches"],  # noqa: E731
                  r["crossings"])
p_on, p_off = battle(True, True), battle(False, True)
check("C3 full step guard (test_twai_tactics seed 1 as its main runs it): on and off the same battle (06.12.: flank "
      "173, rear 9, own 6, foe 4, max switches 4, no crossing), no CMD6d error", nums(p_on) == nums(p_off)
      and p_on["crossings"] == 0 and not (p_on["tac"].__dict__.get("_cmd6d") or {}).get("err"), (nums(p_on), nums(p_off)))
b_on, b_off = battle(True, False), battle(False, False)
print("      seed 1, all switches on, CMD6d on:  flank %d, rear %d, own alive %d, foe alive %d, max switches %d, "
      "crossings %d" % nums(b_on))
print("      seed 1, all switches on, CMD6d off: flank %d, rear %d, own alive %d, foe alive %d, max switches %d, "
      "crossings %d" % nums(b_off))
check("C4 full step, every default switch (LF2, CYC1, PKW2 on): the battle runs to the end on and off, no CMD6d "
      "error, no crossing on, not more own units lost (06.12.: own alive 8 on, 3 off; 20 seeds in the Nachtrag)",
      b_on["ticks"] == b_off["ticks"] == 420 and b_on["crossings"] == 0 and b_on["own_alive"] >= b_off["own_alive"]
      and not (b_on["tac"].__dict__.get("_cmd6d") or {}).get("err"), (nums(b_on), nums(b_off)))

if fails:
    print("RESULT cmd6d: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT cmd6d: OK (0 errors)")
