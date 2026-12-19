"""test_twai_vilh1.py - VILH1 (design VILHIGH_1712, owner answers 17.12.): village missiles on the plaza wall and the high ground
(twai_vilhigh, hook in twai_village.missile_spot, the ONE missile spot function of VIL1 and VIL4e). Map: nordic_city_b with the
Attila dump (plateau 785 m over streets of 761 to 766 m, three type 28 wall lines, ramps S19, S46, S21), else roman_minor_city_c
(Rome II: no type 28 line and a flat map: the unchanged VIL7 spot; the wall-less height rule is proven on a synthetic plateau
laid over the model). Start: python twai_dev\\tests\\test_twai_vilh1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import inspect
import math
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_siege as SG  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402
import twai_vilhigh as VH  # noqa: E402
import twai_vilsquare as VS  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


NORDIC = any(x[0].endswith("nordic_city_b") for x in V.minor_maps(PF.KARTEN))
MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("nordic_city_b" if NORDIC else "roman_minor_city_c")][0]
VM = V.load(PF.KARTEN, *MAP)
AR, SK, SL, SP = "3c_Aux_Archers", "3c_Cel_Celtic_Skirmishers", "3c_Arm_Armenian_Slingers", "Rom_Hastati"
d = lambda a, b: math.hypot(a[0] - b[0], a[1] - b[1])   # noqa: E731
DIG = []


def world(model=None):
    """(tactician, village state, log) holding the model."""
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
    t.caps = {"zone"}   # the bridge reports the zone call (zone_ok)
    s = V.state(t)
    s["model"], s["mode"] = model or VM, "hold"
    return t, s, lg


def arch(uid="A1.11", typ=AR, p=None):
    p = p or VM.plaza
    return PF.un(uid, typ, p[0], p[1], men=120)


def wall_dist(p, m=None):
    return min(VH._line_d(p, pl) for pl in (m or VM).wall_lines)


# a street block post north of the plaza (the VIL6 hot block of the game test: the north street, about (190, -110) in nordic_city_b)
if NORDIC:
    POST = {"name": "block N", "pt": (190.0, -110.0), "out": (0.0, 1.0), "width": 30.0, "pseudo": True}
else:
    far = max(VM.gaps, key=lambda g: d(g["pt"], VM.plaza))
    POST = {"name": "block F", "pt": tuple(V._add(VM.plaza, V._norm(far["pt"][0] - VM.plaza[0], far["pt"][1] - VM.plaza[1]), 120.0)),
            "out": far["out"], "width": 30.0, "pseudo": True}
t, s, lg = world()
ents = VS.entries(t, PF.mkst([], 10), s, VM)
POSTS = [POST] + list(ents) + list(VM.gaps)

# ---- 1. the model: wall_lines, hint_lines untouched, the source rules
check("the model has hint_lines {} (no walled-city module and not twai_landing sees a wall in a village)", VM.hint_lines == {}, VM.hint_lines)
LENS = sorted(round(sum(d(pl[i], pl[i + 1]) for i in range(len(pl) - 1))) for pl in VM.wall_lines)
check("wall_lines: Attila nordic_city_b has the three type 28 lines (about 92, 244 and 248 m); a map without type 28 has none",
      (len(LENS) == 3 and all(abs(a - b) <= 12 for a, b in zip(LENS, (92, 244, 248)))) if NORDIC else VM.wall_lines == [], LENS)
check("a walled-city module sees no wall in the village: free_wall_spot on the village model gives None",
      SG.free_wall_spot(VM, POST["pt"], 152.0) is None and SG.wall_grid(VM) == [])
src_v = inspect.getsource(V.missile_spot)
check("the hook is ONE: missile_spot calls twai_vilhigh once, VIL1 _defend and VIL4e _orders pass the unit",
      src_v.count("_vhi().spot(") == 1 and "u=u" in inspect.getsource(V._defend) and "u=u" in inspect.getsource(VS._orders)
      and "twai_vilhigh" not in inspect.getsource(T) and "twai_vilhigh" not in inspect.getsource(SG), "")
check("switches: VILH1_ON default True, VILH1_ZONE_ON default True, log prefix VILH1:", VH.VILH1_ON is True and VH.VILH1_ZONE_ON is True and VH.LBL == "VILH1: ")

# ---- 2. the wall spot (Attila) or the unchanged spot (Rome II)
street = V.missile_spot(t, s, VM, POST, 0, [], u=None, now=10)
u0 = arch()
sp = V.missile_spot(t, s, VM, POST, 0, [], u=u0, now=10)
rec = s["vilh"]["rec"].get(u0["id"]) if s.get("vilh") else None
rng = V._range(t, u0)
if NORDIC:
    check("threat at the north street: the spot lies on a wall line, within 0.85 x the unit range of the street, task zone",
          rec is not None and rec["kind"] == "zone" and wall_dist(sp) < 1.0 and d(sp, POST["pt"]) <= 0.85 * rng + 1e-6 and sp != street,
          (sp, rec, round(d(sp, POST["pt"])), rng))
    at = lambda m_: dict(u0, x=sp[0] + m_, z=sp[1])   # noqa: E731
    o_far, o_5, o_25, o_40, o_52 = VH.order(s, u0, sp, t), VH.order(s, at(5), sp, t), VH.order(s, at(25), sp, t), VH.order(s, at(40), sp, t), VH.order(s, at(52), sp, t)
    t_nz = T.Tactician(PF.DB, log=[].append)   # no bridge cap zone: the walled city's plain move
    check("the order: on its way task zone with the point, within 35 m task keep, then keep until 50 m (the hold band: no zone and keep flip), no zone without the bridge cap",
          o_far == {"task": "zone", "to": [sp[0], sp[1]], "run": d(V._pos(u0), sp) > 60.0}
          and o_5 == o_25 == o_40 == {"task": "keep"} and o_52 is not None and o_52["task"] == "zone"
          and VH.order(s, u0, street, t) is None and VH.order(s, at(5), sp, t_nz) is None, (o_far, o_5, o_25, o_40, o_52))
else:
    check("Rome II (flat map, no type 28): no VILH1 spot, the spot is the VIL7 street spot", sp == street and rec is None, (sp, street, rec))
    check("Rome II: VH.order and VH.keeps stay silent without a spot", VH.order(s, u0, sp) is None and not VH.keeps(s, u0["id"]))

# ---- 3. the range comes from the database
out = []
for typ in (SK, AR, SL):
    t3, s3, _lg = world()
    u = arch("A1.12", typ)
    r = V._range(t3, u)
    p = V.missile_spot(t3, s3, VM, POST, 0, [], u=u, now=10)
    rc = s3.get("vilh", {}).get("rec", {}).get("A1.12")
    out.append((typ, r, p, rc))
rngs = [o[1] for o in out]
check("the reach is the unit's database range (skirmishers, archers, slingers: three different ranges, never a fixed number)",
      len(set(rngs)) == 3 and all(o[3] is None or d(o[2], POST["pt"]) <= 0.85 * o[1] + 1e-6 for o in out), [(o[0][:12], o[1], o[3] and round(d(o[2], POST["pt"]))) for o in out])

# ---- 4. 20 m between spots, 10 m off the ramps
t4, s4, _l = world()
spots = [V.missile_spot(t4, s4, VM, POST, k, [], u=arch("A1.%d" % (11 + k)), now=10) for k in range(4)]
rec4 = s4.get("vilh", {}).get("rec", {})
ps = [r["pt"] for r in rec4.values()]
check("several archers on one post: every wall spot is at least VILH1_TAKEN_M (20 m) from the others",
      all(d(a, b) >= 20.0 - 1e-6 for i, a in enumerate(ps) for b in ps[i + 1:]) and (len(ps) >= 2 or not NORDIC), [tuple(round(x) for x in p) for p in ps])
RAMP_IDS = (19, 21, 46) if NORDIC else ()
ramps_t = [(e["line"], e["width"] / 2.0) for e in VM.streets if e["id"] in RAMP_IDS]
every, bad = [], []
for g in POSTS + [{"name": "p%d" % k, "pt": tuple(q)} for e in VM.streets for k, q in enumerate((e.get("line") or [])[::2])]:
    t5, s5, _l = world()
    p = V.missile_spot(t5, s5, VM, g, 0, [], u=arch("A1.15"), now=10)
    if s5.get("vilh", {}).get("rec"):
        every.append(p)
        if any(VH._line_d(p, ln) < hw + 10.0 - 1e-6 for ln, hw in ramps_t):
            bad.append(p)
check("every wall spot over %d threatened places keeps 10 m off the ramp edges (S19, S46, S21: half the street width + 10 m)" % len(every),
      not bad and (len(every) >= 5 or not NORDIC), (len(every), bad[:3]))
check("VILH1 finds the three ramps S19, S46, S21 by building height (no street name in the code)",
      (not NORDIC) or sorted(round(hw * 2) for _ln, hw in VH.ramps(VM)) == sorted(round(e["width"]) for e in VM.streets if e["id"] in RAMP_IDS),
      [round(hw * 2) for _ln, hw in VH.ramps(VM)])

# ---- 5. the descent: enemy melee within VILH1_DOWN_M of the spot
t6, s6, lg6 = world()
u6 = arch("A1.11")
w1 = V.missile_spot(t6, s6, VM, POST, 0, [], u=u6, now=10)
st6 = V.missile_spot(t6, s6, VM, POST, 0, [], u=None, now=10)
foe_m = PF.un("E1.1", SP, w1[0] + 25.0, w1[1], men=100)
foe_a = PF.un("E1.2", AR, w1[0] + 25.0, w1[1], men=100)
w_a = V.missile_spot(t6, s6, VM, POST, 0, [foe_a], u=u6, now=11)
w_m = V.missile_spot(t6, s6, VM, POST, 0, [foe_m], u=u6, now=12)
w_later = V.missile_spot(t6, s6, VM, POST, 0, [], u=u6, now=12 + VH.VILH1_DOWN_S - 2)
w_up = V.missile_spot(t6, s6, VM, POST, 0, [], u=u6, now=12 + VH.VILH1_DOWN_S + 1)
if NORDIC:
    top6 = VH.height(VM, w1)
    low6 = None   # a place 25 to 38 m from the spot that lies 8 m or more below it (an assault below the rim)
    for rad in (26.0, 30.0, 34.0, 38.0):
        for ang in range(0, 360, 15):
            q = (w1[0] + rad * math.cos(math.radians(ang)), w1[1] + rad * math.sin(math.radians(ang)))
            if low6 is None and top6 is not None and VH.height(VM, q) is not None and VH.height(VM, q) <= top6 - VH.VILH1_DROP_M:
                low6 = q
    t6b, s6b, _l6 = world()
    u6b = arch("A1.11")
    w6b = V.missile_spot(t6b, s6b, VM, POST, 0, [], u=u6b, now=10)
    lowfoe = PF.un("E1.4", SP, low6[0], low6[1], men=100) if low6 else None
    w_low = V.missile_spot(t6b, s6b, VM, POST, 0, [lowfoe], u=u6b, now=11) if lowfoe else None
    check("enemy missiles near the wall spot do not send the archers down; enemy melee below the rim (8 m lower) does not either (owner: on the plateau)",
          w_a == w1 and low6 is not None and w_low == w6b, (w_a == w1, low6, w_low, w6b))
    check("enemy melee within 40 m of the spot: the archers come down, the VIL7 street spot, logged with VILH1:",
          w_m == st6 and any(x.startswith("VILH1: A1.11 comes down") for x in lg6), (w_m, st6, lg6[-2:]))
    check("they stay down for VILH1_DOWN_S (no up and down flip) and go up again after it", w_later == st6 and w_up != st6, (w_later, w_up))
    t7, s7, _l = world()
    far_foe = PF.un("E1.3", SP, w1[0] + 25.0, w1[1], men=100)
    p7 = V.missile_spot(t7, s7, VM, POST, 0, [far_foe], u=arch("A1.11"), now=10)
    check("a new spot is picked 40 m or more from enemy melee (the walled city's avoid rule)", d(p7, V._pos(far_foe)) >= VH.VILH1_DOWN_M - 1e-6 or p7 == st6, p7)
else:
    check("Rome II: no wall spot, so nothing to come down from (the street spot stays)", w_m == st6 == w1 and w_up == st6)
    check("Rome II: enemy melee leaves the unchanged spot unchanged", V.missile_spot(t6, s6, VM, POST, 0, [foe_m], u=u6, now=13) == st6)
    check("Rome II: no VILH1 log line without a spot", not any(x.startswith("VILH1:") for x in lg6))
    check("Rome II: stale records are no problem (no record made)", not s6.get("vilh", {}).get("rec"))

# ---- 6. the group orders of _shoot_or_stand
t8, s8, lg8 = world()
u8 = arch("A1.11")
sp8 = V.missile_spot(t8, s8, VM, POST, 0, [], u=u8, now=10)
o8, used8 = [], set()
V._shoot_or_stand(t8, s8, o8, used8, u8, sp8, tuple(POST["pt"]), [], "missiles A1.11", 10)
if NORDIC:
    g8 = o8[0]
    check("_shoot_or_stand: the unit on its way gets the zone group (task zone, to the wall point), none of the shooting orders",
          g8["task"] == "zone" and g8["to"] == [sp8[0], sp8[1]] and g8["name"].endswith("missiles A1.11 wall"), g8)
    u8b = dict(u8, x=sp8[0] + 3.0, z=sp8[1])
    o8b = []
    V._shoot_or_stand(t8, s8, o8b, set(), u8b, sp8, tuple(POST["pt"]), [PF.un("E1.9", SP, sp8[0] + 60, sp8[1] + 30)], "missiles A1.11", 11)
    check("_shoot_or_stand: at the wall spot task keep (the target rule of VIL4e: no order, the archers shoot at will)", o8b[0]["task"] == "keep", o8b)
    VH.VILH1_ZONE_ON = False
    t9, s9, _l = world()
    u9 = arch("A1.11")
    sp9 = V.missile_spot(t9, s9, VM, POST, 0, [], u=u9, now=10)
    o9 = []
    V._shoot_or_stand(t9, s9, o9, set(), u9, sp9, tuple(POST["pt"]), [], "missiles A1.11", 10)
    VH.VILH1_ZONE_ON = True
    check("VILH1_ZONE_ON off: a plain move to the wall point, the wall spot itself the same", o9[0]["task"] == "move" and o9[0]["to"] == [sp9[0], sp9[1]]
          and d(sp9, sp8) < 1e-6 and VH.order(s9, u9, sp9) is None, o9)
else:
    check("Rome II: the group is the normal move to the street spot", o8[0]["task"] == "move" and o8[0]["to"] == list(sp8), o8)
    check("Rome II: the shooting branch is the old one (no keep flag without a record)", not VH.keeps(s8, "A1.11"))

# ---- 7. no wall line: the height fallback (Attila: the real heights, Rome II: a synthetic plateau laid over the flat map)
m2 = copy.copy(VM)
m2.__dict__ = dict(VM.__dict__)
for k in ("_vilh_hg", "_vilh_ramps", "_vilh_walls"):
    m2.__dict__.pop(k, None)
m2.wall_lines = []
if not NORDIC:   # synthetic plateau: h 60 within 140 m of the plaza, h 37 elsewhere, one building per 15 m cell
    g2 = {}
    for i in range(-40, 41):
        for j in range(-40, 41):
            x, z = VM.plaza[0] + 15.0 * i, VM.plaza[1] + 15.0 * j
            g2.setdefault((int(x // VH.VILH1_CELL_M), int(z // VH.VILH1_CELL_M)), []).append((x, z, 60.0 if d((x, z), VM.plaza) <= 140.0 else 37.0))
    m2.__dict__["_vilh_hg"] = g2
t10, s10, lg10 = world(m2)
street10 = V.missile_spot(t10, s10, m2, POST, 0, [], u=None, now=10)
if not NORDIC:   # the street point to defend: the nearest knot 150 m or more from the plaza (off the synthetic plateau)
    fk = min((n["c"] for n in VM.nodes.values() if d(n["c"], VM.plaza) >= 150.0), key=lambda c: d(c, VM.plaza))
    POST2 = {"name": "block F", "pt": tuple(fk), "out": POST["out"], "width": 30.0, "pseudo": True}
else:
    POST2 = POST
u10 = arch("A1.11", AR)
sp10 = V.missile_spot(t10, s10, m2, POST2, 0, [], u=u10, now=10)
r10 = s10.get("vilh", {}).get("rec", {}).get("A1.11")
h_s, h_p = VH.height(m2, sp10), VH.height(m2, POST2["pt"])
check("no wall line: the height fallback, a plain move (kind high) to the highest place with at least VILH1_DROP_M drop to the street",
      r10 is not None and r10["kind"] == "high" and h_s is not None and h_p is not None and h_s - h_p >= VH.VILH1_DROP_M
      and d(sp10, POST2["pt"]) <= 0.85 * rng + 1e-6 and not m2.in_house(sp10[0], sp10[1]), (sp10, r10, h_s, h_p))
o10 = []
V._shoot_or_stand(t10, s10, o10, set(), u10, sp10, tuple(POST2["pt"]), [], "missiles A1.11", 10)
check("the fallback spot goes out as a plain move and keeps the target (VIL4e keep rule on)", o10[0]["task"] == "move" and VH.keeps(s10, "A1.11"), o10)
DIG.append(("fallback", tuple(round(x) for x in sp10)))

# ---- 8. flat and no-height cases change nothing
m3 = copy.copy(VM)
m3.__dict__ = dict(VM.__dict__)
m3.wall_lines = []
for k in ("_vilh_ramps", "_vilh_walls"):
    m3.__dict__.pop(k, None)
m3.__dict__["_vilh_hg"] = {}
t11, s11, _l = world(m3)
a11 = V.missile_spot(t11, s11, m3, POST, 0, [], u=arch("A1.11"), now=10)
b11 = V.missile_spot(t11, s11, m3, POST, 0, [], u=None, now=10)
check("no height data and no wall line: None, the VIL7 street spot exactly", a11 == b11 and not s11.get("vilh", {}).get("rec"), (a11, b11))
m4 = copy.copy(VM)
m4.__dict__ = dict(VM.__dict__)
m4.wall_lines = []
for k in ("_vilh_ramps", "_vilh_walls"):
    m4.__dict__.pop(k, None)
m4.__dict__["_vilh_hg"] = {(int(x // 20), int(z // 20)): [(x, z, 50.0)] for x in range(-600, 700, 20) for z in range(-700, 600, 20)}
t12, s12, _l = world(m4)
a12 = V.missile_spot(t12, s12, m4, POST, 0, [], u=arch("A1.11"), now=10)
check("a flat map (the same height everywhere): no drop, nothing changes", a12 == V.missile_spot(t12, s12, m4, POST, 0, [], u=None, now=10) and not s12.get("vilh", {}).get("rec"))

# ---- 9. switches off
exact = True
for g in POSTS[:8]:
    for slot in range(3):
        tx, sx, _l = world()
        VH.VILH1_ON = False
        a = V.missile_spot(tx, sx, VM, g, slot, [], u=arch("A1.1%d" % slot), now=10)
        VH.VILH1_ON = True
        exact = exact and a == V.missile_spot(tx, sx, VM, g, slot, [], u=None, now=10) and not sx.get("vilh")
check("VILH1_ON off: the VIL7 spot exactly, for %d posts and 3 slots, no state made" % len(POSTS[:8]), exact)
V.VIL7_BEHIND_ON = False
tz, sz, _l = world()
o_old = V.missile_spot(tz, sz, VM, POST, 0, [], u=arch("A1.11"), now=10)
V.VIL7_BEHIND_ON = True
exp = V._add(V._add(POST["pt"], POST["out"], -(V.VIL1_HOLD_IN_M + V.VIL1_MISSILE_BACK_M)), (POST["out"][1], -POST["out"][0]), 0.0)
check("VIL7_BEHIND_ON off: the old spot of VIL1, VILH1 sits behind that switch (it is the VIL7 extension point)", d(o_old, exp) < 1e-6 and not sz.get("vilh"), (o_old, exp))

# ---- 10. a full VIL1 defence tick: the archers' group in _defend
t13, s13, lg13 = world()
t13.anchor, t13.face = tuple(VM.plaza), (VM.plaza[0], VM.plaza[1] + 400)
t13.roles = {"A1.1": "general"}
t13.phase, t13.phase_since, t13.step_since = "engage", 0, 0
t13.gabil.avail, t13.gabil.known = {}, True
s13["ratio"] = 0.6
names = sorted(VM.gaps, key=lambda g: d(g["pt"], VM.plaza))
own13 = [PF.un("A1.1", "Rom_General", VM.plaza[0], VM.plaza[1], men=40)]
for i in range(2, 8):
    g = names[i % len(names)]
    own13.append(PF.un("A1.%d" % i, SP, g["pt"][0] - g["out"][0] * 40, g["pt"][1] - g["out"][1] * 40, men=160))
own13 += [PF.un("A1.14", AR, VM.plaza[0] + 10, VM.plaza[1]), PF.un("A1.15", AR, VM.plaza[0] - 10, VM.plaza[1])]
fg = names[-1]
foes13 = [PF.un("E1.%d" % (i + 1), SP, fg["pt"][0] + fg["out"][0] * (60 + 14 * i), fg["pt"][1] + fg["out"][1] * (60 + 14 * i), men=150) for i in range(6)]
try:
    grp = V._defend(t13, PF.mkst(own13 + foes13, 10), s13, VM, foes13, set(), 10)
    err = None
except Exception as e:  # noqa: BLE001
    grp, err = [], repr(e)
mis = [g for g in grp if g["units"][0] in ("A1.14", "A1.15")]
check("a full VIL1 defence step with VILH1 on runs and gives both archer units a group (no error line)",
      err is None and len(mis) == 2 and not any("error" in x and "VILH1" in x for x in lg13), (err, [g["name"] for g in grp][:6]))
DIG.append(("defend", sorted((g["units"][0], g["task"]) for g in mis)))

# ---- 11. determinism
DIG.append(("wall", tuple(round(x) for x in sp), tuple(round(x) for x in spots[0]) if spots[0] else None))
print("DIGEST %s" % repr(DIG))
print("RESULT vilh1: %s" % ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), "; ".join(fails))))
sys.exit(len(fails))
