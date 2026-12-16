"""test_twai_cmd4b.py - CMD4b: the general stays in a holding cavalry group (twai_cmdcav.holds_general / hold_general,
hook in Tactician.general_groups after withdraw and endgame, switch twai_cmdcav.CMD4B_ON).
Scene of game test 20261124_000650 (A1.1 Rom_General and A1.5 AOR_9_Campanian_Cav against E1.1 Gre_Royal_Cav, 75 men
each), real DeI unit values (twai_units_dei.json). Line 1 at z 0, fwd +z. E1.1 rides at the group and the general.
Start: python twai_dev/tests/test_twai_cmd4b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, this scene asserts the old CMD4 general bar 2.0 (keep 1.7); the live KU1 bars are tested in test_twai_ku1_live_1512
import copy
import os

import twai_cmdcav as C4
import twai_gangpower as GP
import twai_genescape as GE
import twai_tactics as T
__import__("twai_gen4").GEN4_ON = False   # GEN4 (27.11.) changes this scene on purpose (early evade of A1.5,
#   safe screen slot, slot instead of 'own orders'): CMD4b's own rules are checked here, GEN4 in test_twai_gen4.py

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(os.path.dirname(MOD_CODE), "data", "twai_units_dei.json"))
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Gre_Hoplites", "inf"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "A1.7": ("Rom_Principes_Early_Allied", "inf"), "E1.1": ("Gre_Royal_Cav", "cav"),
         "E1.2": ("Gre_Royal_Cav", "cav")}
MEN = {"A1.1": 75, "A1.2": 150, "A1.3": 150, "A1.5": 75, "A1.7": 150, "E1.1": 75, "E1.2": 75}
S = {"A1.1": (-60, 60), "A1.2": (-40, 0), "A1.3": (40, 0), "A1.7": (0, -30), "A1.5": (-100, 80), "E1.1": (-90, 230)}
# E1.1 rides at the group: screen at 230 to 170 m, closing at 30 m/s (GE2 threat), charge from 140 m, stops 32 m off him
RIDE = [(-90, 230), (-90, 200), (-90, 170), (-80, 140), (-70, 120), (-66, 100), (-64, 92), (-64, 92)]


def unit(uid, x, z, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN[uid], "routing": False, "moving": False,
         "visible": True, "ammo": 100.0 if uid == "A1.5" else None, "general": uid.endswith(".1"),
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, kw=None):
    us = [unit(k, v[0], v[1], **dict((kw or {}).get(k, {}))) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_left", "A1.7": "line2"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.init_men = dict(MEN)
    return t


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


def ride(on, ride=RIDE, at=None, extra=None):
    """Full Tactician.step over the ride. at: {tick index: callable(t) or {uid: unit fields}} from that tick on.
    Returns (tactician, logs, [(general's group name, A1.5's group name, CMD4 state, holds)] per tick)."""
    C4.CMD4B_ON = on
    lg = []
    t = tactician(lg)
    kw, out = {}, []
    for k, e in enumerate(ride):
        if at and k in at:
            if callable(at[k]):
                at[k](t)
            else:
                kw.update(copy.deepcopy(at[k]))
        pos = dict(S, **{"E1.1": e}, **(extra or {}))
        st = scene(300 + k, pos, kw)
        t.step(st)
        gs = t.last_groups
        out.append((str(holder(gs, "A1.1").get("name")), str(holder(gs, "A1.5").get("name")), t._cmd4["state"],
                    C4.holds_general(t, st, st["by_id"]["A1.1"], t.foes(st))))
    C4.CMD4B_ON = True
    return t, lg, out


def gp(st, ids, eids):
    t = tactician([])
    by = st["by_id"]
    s = sum(1.0 / sum(1.0 / GP.ratio(t, by[a], by[e]) for e in eids) for a in ids)
    return s * GP.flank_u(t, [by[a] for a in ids], [by[e] for e in eids])


def leaves(lg):
    return [x for x in lg if "leaves the cavalry group" in x]


OLD = (C4.CMD4_ON, C4.CMD4B_ON)
C4.CMD4_ON = True
# owner 15.12.: CMD4_GEN_R 1.5 (was 2.0). This test checks the hold mechanics at the need and its keep value 1.7 with
# the ratio bands of the game scene, so it runs with the old need of 2.0; checks 8b and 20 cover the new default.
GEN_DEFAULT, C4.CMD4_GEN_R = C4.CMD4_GEN_R, 2.0

print("--- 1. the scene of the game test")
st0 = scene(100, S)
r_g, r_s = gp(st0, ("A1.1", "A1.5"), ("E1.1",)), gp(st0, ("A1.5",), ("E1.1",))
r_w = gp(scene(100, S, {"A1.5": {"men": 40}}), ("A1.1", "A1.5"), ("E1.1",))
check("1 DeI values: general + A1.5 against E1.1 at 2.0 or more, A1.5 alone under 1.5, A1.5 at 40 men under 2.0",
      r_g >= C4.CMD4_GEN_R and r_s < C4.CMD4_SOLO_R and r_w < C4.CMD4_GEN_R, (r_g, r_s, r_w))

print("--- 2. switch on: the group holds 2.0, no escape pulls him")
t_on, lg_on, o_on = ride(True)
check("2 the general joins the group (ratio with him 2.0 or more) and rides in it every tick of the ride",
      any("general A1.1 joins the cavalry group" in x for x in lg_on)
      and all(o[0].startswith("Cav group A1.1") for o in o_on), [o[0] for o in o_on])
check("3 no GE1/GE2 ride, no leave line, the group charges E1.1 with him",
      not any(x.startswith("GE1: general A1.1 rides") for x in lg_on) and not leaves(lg_on)
      and o_on[-1][2] == "charge" and o_on[-1][0] == "Cav group A1.1 charges E1.1", (leaves(lg_on), o_on[-1]))
check("4 holds_general True once the group runs with him, ratio stored 2.0 or more",
      o_on[0][3] and all(o[3] for o in o_on) and t_on._cmd4["r"] >= C4.CMD4_GEN_R, (o_on, t_on._cmd4.get("r")))
check("5 one CMD4b log line, no CMD4 error",
      len([x for x in lg_on if x.startswith("CMD4b: general A1.1 stays")]) == 1
      and not any("error" in x for x in lg_on), [x for x in lg_on if "CMD4b" in x or "error" in x])

print("--- 3. switch off: the old behaviour (as in the game)")
t_off, lg_off, o_off = ride(False)
check("6 switch off: GE1/GE2 rides him to own foot, he leaves (General escapes GE1), the group falls back",
      any(x.startswith("GE1: general A1.1 rides from E1.1") for x in lg_off)
      and any("leaves the cavalry group (General escapes GE1)" in x for x in lg_off)
      and o_off[-1][0].startswith("General escapes") and o_off[-1][2] == "fall", (o_off[-1], leaves(lg_off)))
check("7 switch off: holds_general False and no CMD4b line",
      not any(o[3] for o in o_off) and not any(x.startswith("CMD4b") for x in lg_off), o_off)

print("--- 3b. contact: E1.1 rides into the general (12 m), the Z13z7 guard box takes A1.5")
CONTACT = RIDE[:6] + [(-62, 75), (-62, 72), (-62, 72), (-62, 72)]
t_c, lg_c, o_c = ride(True, ride=CONTACT)
_t, lg_c2, o_c2 = ride(False, ride=CONTACT)
check("21 contact, switch on: the group still charges E1.1 with him, A1.5 guards on E1.1 as a member (no fall back); "
      "off: GE1/GE2 have him and the group falls back",
      all(o[2] == "charge" and o[0] == "Cav group A1.1 charges E1.1" for o in o_c[6:])
      and o_c[-1][1] == "Guard general A1.5" and C4.member(t_c, "A1.5", 309) and not leaves(lg_c)
      and o_c2[-1][0].startswith("General GE2") and o_c2[-1][2] == "fall",
      ([o[:3] for o in o_c[6:]], o_c2[-1]))

print("--- 4. the group drops under 2.0 (above its keep value 1.7): GE1 may act")
t_w, lg_w, o_w = ride(True, at={3: {"A1.5": {"men": 55}}})
check("8 A1.5 down to 55 men (ratio 1.7 to 2.0): the group keeps him that tick, holds_general False from then on",
      o_w[2][3] and not any(o[3] for o in o_w[3:]) and o_w[3][0].startswith("Cav group A1.1")
      and 1.7 <= gp(scene(0, S, {"A1.5": {"men": 55}}), ("A1.1", "A1.5"), ("E1.1",)) < 2.0,
      [(o[0], o[2], o[3]) for o in o_w])
check("9 ... GE1 rides him out and he leaves the group (General escapes GE1)",
      any(x.startswith("GE1: general A1.1 rides from E1.1") for x in lg_w)
      and any("leaves the cavalry group (General escapes GE1)" in x for x in lg_w), leaves(lg_w))

C4.CMD4_GEN_R = GEN_DEFAULT   # owner 15.12.: the same scene with the new need 1.5: 1.7 to 2.0 is over it
t_w2, lg_w2, o_w2 = ride(True, at={3: {"A1.5": {"men": 55}}})
C4.CMD4_GEN_R = 2.0
check("8b owner 15.12.: with CMD4_GEN_R %.1f the 55-men group (ratio 1.7 to 2.0) keeps him: holds_general every tick, "
      "no GE1 ride, no leave line" % GEN_DEFAULT,
      all(o[3] for o in o_w2) and all(o[0].startswith("Cav group A1.1") for o in o_w2)
      and not any(x.startswith("GE1: general A1.1 rides") for x in lg_w2) and not leaves(lg_w2),
      [(o[0], o[2], o[3]) for o in o_w2])

print("--- 5. his own wavering or a worn general: the safety rules decide")


def waver(t):
    real = t.h1.level
    t.h1.level = lambda uid: 4 if uid == "A1.1" else real(uid)   # H1 combat state 4 (wavering) for the general


t_v, lg_v, o_v = ride(True, at={3: waver})
check("10 the general wavering (H1 level 4): holds_general False, he is out of the group",
      o_v[2][3] and not any(o[3] for o in o_v[3:]) and not o_v[-1][0].startswith("Cav group"),
      [(o[0], o[3]) for o in o_v])
check("11 ... the escape rules take him (GE1/GE2 group, a leave line)",
      o_v[-1][0].startswith("General escapes") or o_v[-1][0].startswith("General GE"),
      (o_v[-1], leaves(lg_v)))
t_m, lg_m, o_m = ride(True, at={3: {"A1.1": {"men": 25}}})
check("12 the general worn (men share under GN1_END_MEN): holds_general False from then on",
      o_m[2][3] and not any(o[3] for o in o_m[3:]) and GE.worn(t_m, scene(0, S, {"A1.1": {"men": 25}})["by_id"]["A1.1"]),
      [(o[0], o[3]) for o in o_m])

print("--- 6. a different enemy (not in the group sum) on him")
st6 = scene(307, dict(S, **{"E1.1": RIDE[7]}))
g6 = st6["by_id"]["A1.1"]
other = unit("E1.2", g6["x"] + 8.0, g6["z"] + 10.0)
foes6 = t_on.foes(st6)
check("13 the group's own target E1.1 near him: holds; E1.2 touching him (not answered by the group): no hold",
      C4.holds_general(t_on, st6, g6, foes6) and not C4.holds_general(t_on, st6, g6, foes6 + [other]),
      (t_on._cmd4.get("ans"), t_on._cmd4.get("tgt")))

print("--- 7. SU1 / GN1 do not take him from a holding group")
calls = []
REAL = GE.general_group


def su1(tac, st, g, foes, su_on):
    calls.append(st["tick"])
    return {"name": "General SU1 rear strike", "units": [g["id"]], "task": "attack", "target": "E1.1", "run": True,
            "on_target_lost": "halt"}


def patch(_t):
    GE.general_group = su1   # from the third tick on (the group runs with him): SU1 always has a rear strike for him


try:
    t_s, lg_s, o_s = ride(True, ride=RIDE[:3] + [(-90, 170)] * 3, at={2: patch})
    n_on = len(calls)
    GE.general_group = REAL
    del calls[:]
    t_s2, lg_s2, o_s2 = ride(False, ride=RIDE[:3] + [(-90, 170)] * 3, at={2: patch})
finally:
    GE.general_group = REAL
check("14 switch on: SU1/GN1 (GE.general_group) is not asked while the group holds him, he stays in the group",
      n_on == 0 and all(o[0].startswith("Cav group A1.1") for o in o_s), (n_on, [o[0] for o in o_s]))
check("15 switch off: SU1 takes him (General SU1 rear strike) and he leaves the group",
      calls and o_s2[-1][0] == "General SU1 rear strike"
      and any("leaves the cavalry group (General SU1 rear strike)" in x for x in lg_s2), (o_s2[-1], leaves(lg_s2)))

print("--- 8. hook gates")
st8 = scene(307, dict(S, **{"E1.1": RIDE[7]}))
g8 = st8["by_id"]["A1.1"]
f8 = t_on.foes(st8)
hg = C4.hold_general(t_on, st8, g8, f8)
check("16 hold_general: the plain slot group \"General\" at his place (CMD4 accepts and orders it)",
      hg is not None and hg["name"] == "General" and hg["units"] == ["A1.1"] and hg["to"] == [g8["x"], g8["z"]], hg)
C4.CMD4B_ON = False
off_b = (C4.holds_general(t_on, st8, g8, f8), C4.hold_general(t_on, st8, g8, f8))
C4.CMD4B_ON, C4.CMD4_ON = True, False
off_a = C4.holds_general(t_on, st8, g8, f8)
C4.CMD4_ON = True
stale = C4.holds_general(t_on, dict(st8, tick=320), g8, f8)
check("17 holds_general False with CMD4B_ON off, with CMD4_ON off, and on a stale group state (older than 2 s)",
      off_b == (False, None) and off_a is False and stale is False, (off_b, off_a, stale))
mm = t_on._cmd4
keep = dict(mm)
mm["state"] = "fall"
f_fall = C4.holds_general(t_on, st8, g8, f8)
mm.update(keep, mode="solo")
f_solo = C4.holds_general(t_on, st8, g8, f8)
mm.update(keep, r=1.8)
f_keep = C4.holds_general(t_on, st8, g8, f8)
mm.update(keep)
check("18 no hold in a fall back, in mode solo, or at a ratio between the keep value 1.7 and 2.0",
      not f_fall and not f_solo and not f_keep and C4.holds_general(t_on, st8, g8, f8), (f_fall, f_solo, f_keep))
C4.CMD4_GEN_R = GEN_DEFAULT   # owner 15.12.: with CMD4_GEN_R 1.5 the keep value is 1.2, a stored ratio of 1.8 holds him
mm.update(keep, r=1.8)
f_keep15 = C4.holds_general(t_on, st8, g8, f8)
mm.update(keep, r=1.1)
f_low15 = C4.holds_general(t_on, st8, g8, f8)
mm.update(keep)
C4.CMD4_GEN_R = 2.0
check("18b owner 15.12.: with CMD4_GEN_R 1.5 a ratio of 1.8 holds him (over the keep value 1.2), 1.1 does not",
      f_keep15 is True and not f_low15, (f_keep15, f_low15))

print("--- 9. the 00:15:00 fall back: the core went to Claude")
lg9 = []
t9 = tactician(lg9)
st9 = scene(400, dict(S, **{"E1.1": RIDE[0]}))
gs9 = [{"name": "General", "units": ["A1.1"], "task": "move", "to": [-60.0, 60.0], "shape": "free",
        "positions": [{"unit": "A1.1", "x": -60.0, "z": 60.0}]},
       {"name": "Hammer left waits A1.5", "units": ["A1.5"], "task": "move", "to": [-100.0, 80.0], "shape": "free",
        "positions": [{"unit": "A1.5", "x": -100.0, "z": 80.0}]}]
C4.apply(t9, st9, copy.deepcopy(gs9), t9.foes(st9))
st9b = scene(401, dict(S, **{"E1.1": RIDE[0]}))
gs9b = copy.deepcopy(gs9)
gs9b[1]["name"] = "Claude: A1.5"
C4.apply(t9, st9b, gs9b, t9.foes(st9b))
check("19 Claude takes the core A1.5: the group falls back, the log names the cause (no ammunition question)",
      any(x.startswith("CMD4: cavalry group falls back (core A1.5 under Claude: A1.5): ") for x in lg9)
      and t9._cmd4["state"] == "fall" and any("general A1.1 rides back on his own orders" in x for x in lg9),
      [x for x in lg9 if x.startswith("CMD4")])
check("20 defaults: CMD4B_ON on, CMD4_ON on, thresholds unchanged (1.5 with the general, owner 15.12., was 2.0)",
      OLD == (True, True) and GEN_DEFAULT == 1.5 and C4.CMD4_KEEP_D == 0.3, (OLD, GEN_DEFAULT))

C4.CMD4_ON, C4.CMD4B_ON, C4.CMD4_GEN_R = OLD + (GEN_DEFAULT,)
print("CMD4b: %d checks, %d fails" % (count[0], len(fails)))
raise SystemExit(len(fails))
