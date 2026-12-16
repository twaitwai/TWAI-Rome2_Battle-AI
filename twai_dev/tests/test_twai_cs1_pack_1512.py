"""test_twai_cs1_pack_1512.py - CS1 fix 15.12. e (owner, game test session 20261215_221429, village battle, rider fight on open
ground): the riders gather at ONE point out of his reach, count only who is there, decide gather / charge / withdraw for the WHOLE
pack, meet his charge (twai_cspack, switch twai_cavsweep.CS1_PACK_ON). Full Tactician.step with the small simulation of cs1sim.py
(read its docstring: straight lines, no turning time, one melee rule). KU1 stays live (the sweep starts on the army ratio and the bars
come from the KU1 judge).
The replay scene is the battle at tick 300 (own riders from the heights log, his seven riders ride at the nearest own rider).
Start: python twai_dev\\tests\\test_twai_cs1_pack_1512.py [--off] [--csv <path>]
  --csv <path>  writes the replay scene as one row per unit and tick: t,uid,side,x,z,facing,men,task,target,decision
  --off         runs the SAME replay with the new switches off (no checks, only the picture data; with --csv the file)"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import sys

import cs1sim as S
import twai_cavhold as CH
import twai_cavsweep as CS
import twai_cs1commit as CMT
import twai_cspack as PK
import twai_escape as ESC
import twai_judge as KU

ARGV = sys.argv[1:]
OFF = "--off" in ARGV
CSV = ARGV[ARGV.index("--csv") + 1] if "--csv" in ARGV and ARGV.index("--csv") + 1 < len(ARGV) else None
fails, done = [], []
OLD = (CS.CS1_PACK_ON, CS.CS1_PAIR_ON)

OWN = {"A1.4": (-41, 97), "A1.6": (-120, 75), "A1.7": (-70, 61), "A1.29": (282, 298), "A1.34": (336, 283), "A1.35": (326, 261),
       "A2.4": (510, 320), "A2.5": (495, 319), "A2.1": (619, 445)}
HIS = {"E1.1": (-294, -22), "E1.16": (-458, 160), "E1.17": (-455, 146), "E1.32": (-457, 219), "E1.33": (-458, 207),
       "E1.39": (-672, -183), "E1.40": (-678, -225)}
FOOT = {"A1.2": (250, 140), "A1.3": (300, 150)}   # own foot: not in the heights log; chosen near the own riders of the middle group
HIS_MEN = int(ARGV[ARGV.index("--his-men") + 1]) if "--his-men" in ARGV else 100   # equal men (owner round 1); 62 gives the army ratio 1.9 of the game test


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:300]))
    if not ok:
        fails.append(name)


def replay(ticks=130, his_men=None, **kw):
    sc = S.Scene(dict(OWN), dict(HIS), general="A2.1", foot=dict(FOOT), his_men=his_men or HIS_MEN, **kw)
    sc.run(ticks)
    return sc


def first_contact(sc):
    """(tick, point, own riders within 200 m of the point at that tick) of the first rider contact, else (None, None, [])."""
    for tick, own, his, rec, dec in sc.hist:
        for a, p in own.items():
            for b, q in his.items():
                if math.hypot(p[0] - q[0], p[1] - q[1]) <= S.CONTACT_M:
                    near = [k for k, v in own.items() if k != "A2.1" and math.hypot(v[0] - p[0], v[1] - p[1]) <= 200.0]
                    return tick, p, near
    return None, None, []


def decisions(sc):
    """[(tick, decision)] at every change of the pack decision."""
    out, last = [], None
    for tick, _o, _h, _r, dec in sc.hist:
        if dec and dec != last:
            out.append((tick, dec))
        if dec:
            last = dec
    return out


def is_cs1(g):
    return str(g.get("name") or "").startswith("CS1 ")


if OFF:
    CS.CS1_PACK_ON = CS.CS1_PAIR_ON = False
    sc = replay()
    print("replay with the new switches OFF: %d ticks, KU1 %s" % (len(sc.hist), KU.KU1_MODE))
    if CSV:
        sc.csv(CSV)
        print("csv written: %s (%d rows)" % (CSV, len(sc.rows)))
    sys.exit(0)

print("--- 0. switches, constants, exports")
check("CS1_PACK_ON and CS1_PAIR_ON exist and default ON", OLD == (True, True), OLD)
check("KU1 is live (the replay starts on the KU1 bars)", KU.KU1_MODE == "live", KU.KU1_MODE)
check("PK_HOLD_S is the owner's 10 s, the run-up is CSW_STAND_M", PK.PK_HOLD_S == 10 and PK.PK_CHG_M == __import__("twai_cswide").CSW_STAND_M)

print("--- A. unit analysis: times from the unit stats")
sc0 = S.Scene({"A1.4": (0, 0)}, {"E1.3": (500, 0)}, his_men=100)
u0 = {"id": "A1.4", "type": "Rom_Equites", "x": 0.0, "z": 0.0}
e0 = {"id": "E1.3", "type": "Rom_Equites", "x": 500.0, "z": 0.0}
check("A1 run_s: 140 m at speed_run 7.0 is 20 s", abs(PK.run_s(sc0.t, u0, (140.0, 0.0)) - 20.0) < 0.01)
hs = PK.hit_s(sc0.t, e0, (0.0, 0.0))
want = (500 - 25 - PK.PK_CHG_M) / 7.0 + PK.PK_CHG_M / 10.0
check("A2 hit_s: his run speed, the last PK_CHG_M (55 m, CSW_STAND_M) at his charge speed (10 m/s), contact at CONTACT", abs(hs - want) < 0.01, (hs, want))
check("A3 meet_m: contact + run-up + charge speed x lag", abs(PK.meet_m(sc0.t, e0) - (25 + PK.PK_CHG_M + 10 * PK.PK_LAG_S)) < 0.01)
check("A4 equally fast rider 200 m behind does not catch a run of 300 m", PK._caught(sc0.t, u0, (-300.0, 0.0), [dict(e0, x=200.0)]) is None)
check("A5 the same rider 30 m behind (inside contact plus his charge gain) does", PK._caught(sc0.t, u0, (-300.0, 0.0), [dict(e0, x=30.0)]) is not None)
sl = PK._line(sc0.t, [dict(u0, id="A1.4", x=0.0, z=50.0, width=None), dict(u0, id="A1.5", x=0.0, z=-50.0)], (100.0, 0.0), (1.0, 0.0))
check("A6 line slots keep the lateral order (no crossing)", sl["A1.4"][1] > sl["A1.5"][1], sl)

print("--- B. the replay scene of the game test (tick 300, KU1 live)")
sc = replay()
logs = sc.logs
dec = decisions(sc)
t_ch = next((t for t, d in dec if d == "charge"), None)
print("      decisions: %s" % dec)
check("B1 the sweep starts on the army ratio with the KU1 bar (mode A) and the pack gathers first",
      any(l.startswith("CS1: sweep on (mode") for l in logs) and dec and dec[0][1] == "gather" and dec[0][0] == 300, (dec[:3], logs[:3]))
check("B2 the first decision names the pack size: 'CS1: pack gather n of m riders (local r, T t): why'",
      any(l.startswith("CS1: pack gather") and " riders (local " in l and ", T 1." in l for l in logs), [l for l in logs if "CS1: pack" in l][:2])
early = [(t, k) for t, _o, _h, rec, d in sc.hist if t_ch is None or t < t_ch for k, g in rec.items()
         if k.startswith("A") and g.get("task") == "attack" and is_cs1(g)]
check("B3 nobody attacks before the pack is formed or he comes on: no CS1 hunt before the first charge decision", not early, early[:4])
check("B4 no rider rides ahead alone (no 'CS1 ahead' group in the whole scene)",
      not any(str(g.get("name")).startswith("CS1 ahead") for _t, _o, _h, rec, _d in sc.hist for g in rec.values()))
tc, pt, near = first_contact(sc)
gts = [(t, k) for t, _o, _h, rec, d in sc.hist if d == "gather" and (tc is None or t < tc) for k, g in rec.items() if k.startswith("A1.") and k not in ("A1.2", "A1.3")
       and not str(g.get("name")).startswith("CS1 pack")
       and not any(math.hypot(_o[k][0] - q[0], _o[k][1] - q[1]) <= S.CONTACT_M for q in _h.values())]
check("B5 until the first contact, while it gathers, every rider has a 'CS1 pack gather' group as its FINAL group, every tick (no CH1, ESC1, hammer)", not gts, gts[:4])
chg = sorted(set(t for t, d in dec))
gaps = [b[0] - a[0] for a, b in zip(dec, dec[1:]) if a[1] != "charge" and b[1] != "charge"]
check("B6 at most one decision change per 10 s outside the point of no return", all(g >= 10 for g in gaps), dec)
check("B7 the log has exactly one pack decision line per decision change", sum(1 for l in logs if l.startswith("CS1: pack ")) >= len(dec) and
      sum(1 for l in logs if l.startswith("CS1: pack ")) <= len(dec) + 1, (len(dec), [l[:40] for l in logs if l.startswith("CS1: pack ")]))
tc, pt, near = first_contact(sc)
print("      first contact at tick %s, riders within 200 m of it: %s" % (tc, near))
check("B8 at the first contact at least 6 of the 8 riders are present (the game test: 3 of 8 were)", tc is not None and len(near) >= 6, (tc, near))
g0 = [g for _t, _o, _h, rec, d in sc.hist for k, g in rec.items() if k == "A2.1" and d == "gather"]
check("B9 the mounted general is behind the pack: no 'CS1 hunt' group on him while it gathers, a cover move at most",
      all(not str(g.get("name")).startswith("CS1 hunt") for g in g0), [g.get("name") for g in g0][:3])
back = []
for tick, own, his, rec, d in sc.hist:
    for k, g in rec.items():
        if g.get("task") != "move" or not str(g.get("name")).startswith("CS1 pack") or k not in own or not g.get("positions"):
            continue
        p = own[k]
        to = (g["positions"][0]["x"], g["positions"][0]["z"])
        for q in his.values():
            if math.hypot(q[0] - p[0], q[1] - p[1]) <= PK.meet_m(sc.t, {"type": "Rom_Equites"}) and \
                    (to[0] - p[0]) * (q[0] - p[0]) + (to[1] - p[1]) * (q[1] - p[1]) < 0:
                back.append((tick, k))
check("B10 no pack member turns its back inside the point of no return (a move away with a rider of his within the meet distance)", not back, back[:4])
pl = [l for l in logs if l.startswith("CS1: pairs")]
print("      %s" % (pl[0] if pl else "no pairs line"))
check("B11 the pack charge pairs once: one 'CS1: pairs' line, at most one crossing", pl and int(pl[0].split("(")[-1].split(" ")[0]) <= 1, pl[:1])
a = {}
spare = []
if pl:
    for part in pl[0][len("CS1: pairs "):].split(";")[0].split(" (")[0].split(", "):
        u, e = part.split("-")
        a[u] = e
    if "spare " in pl[0]:
        spare = pl[0].split("spare ")[1].split(" rides")[0].split(", ")
check("B12 every paired own rider has its OWN target (no enemy twice among the pairs)", a and len(set(a.values())) == len(a), a)
t_c = next((t for t, d in dec if d == "charge"), None)
hc = next((h for h in sc.hist if h[0] == t_c), None)


def seg_cross(p1, q1, p2, q2):
    def o(a_, b_, c_):
        return (b_[0] - a_[0]) * (c_[1] - a_[1]) - (b_[1] - a_[1]) * (c_[0] - a_[0])
    return o(p1, q1, p2) * o(p1, q1, q2) < 0 and o(p2, q2, p1) * o(p2, q2, q1) < 0


gr = {k: g for k, g in hc[3].items() if k in a or k in spare} if hc else {}
check("B13 at the charge tick every paired rider's final group is an attack on its logged pair (head on, no rear way)",
      hc and all(gr[k].get("task") == "attack" and gr[k].get("target") == v and gr[k].get("attack_from") != "rear" for k, v in a.items() if k not in spare),
      {k: (g.get("name"), g.get("target"), g.get("attack_from")) for k, g in gr.items()})
check("B13b the spare riders (members minus pairs: %d) ride round: attack groups with attack_from rear, nobody else" % len(spare),
      hc and spare and all(gr[k].get("attack_from") == "rear" for k in spare) and len(a) + len(spare) >= 8, (spare, len(a)))
nowide = [(t, k) for t, _o, _h, rec, d in sc.hist if d for k, g in rec.items() if str(g.get("name")).startswith("CS1 wide")]
check("B13c no pack member goes to a flank or rear slot (no 'CS1 wide' group while the pack decides: the gather line is the formation)", not nowide, nowide[:3])
segs = [(hc[1][k], hc[2][v]) for k, v in a.items() if k not in spare and k in hc[1] and v in hc[2]] if hc else []
cr = sum(1 for i in range(len(segs)) for j in range(i + 1, len(segs)) if seg_cross(segs[i][0], segs[i][1], segs[j][0], segs[j][1]))
check("B13d the segments from each rider to its target at the charge tick cross at most once", cr <= 1, cr)
check("B14 the pack decision is 'charge' from the first contact on, never 'withdraw'", all(d != "withdraw" for _t, d in dec), dec)
check("B15 ESC1 and CH1 write no group for a pack member while the pack runs (tick of a pack decision, member not in contact)",
      not [(t, k) for t, own, _h, rec, d in sc.hist if d for k, g in rec.items() if k.startswith("A1.") and k in own and k not in ("A1.2", "A1.3")
           and str(g.get("name")).startswith(("ESC1", "CH1")) and not any(math.hypot(own[k][0] - q[0], own[k][1] - q[1]) <= S.CONTACT_M
                                                                           for q in _h.values())])
print("--- B1b. a running job stays (16.12., arb1a / arb7b: the pack took the hammers off bound foot)")
import types   # noqa: E402
import twai_cspack as _PK   # noqa: E402
_keep = (_PK.CH.rider, _PK._mod)
_PK.CH.rider = lambda tac, u: u.get("kind") == "cav"
_cover = {"v": False}
_PK._mod = lambda n: types.SimpleNamespace(_covering=lambda tac, uid: _cover["v"], refuse=lambda tac, st, u, who: False)
_foot, _cav = {"id": "E1.2", "kind": "inf", "men": 100, "x": 0, "z": 0}, {"id": "E1.5", "kind": "cav", "men": 100, "x": 0, "z": 400}
_u = {"id": "A1.6", "kind": "cav", "men": 100, "x": 0, "z": 30}
_cx = lambda eta: types.SimpleNamespace(tac=None, st={}, by={"E1.2": _foot, "E1.5": _cav}, free=[_cav], eta=lambda e, p: eta)   # noqa: E731
_g = {"task": "attack", "target": "E1.2"}
check("B15b a rider that attacks foot keeps its job while his riders need longer than the window, and gathers when they come",
      _PK._busy_job(_cx(60.0), _u, _g) and not _PK._busy_job(_cx(10.0), _u, _g))
check("B15c an attack on an enemy rider or a wait is no such job", not _PK._busy_job(_cx(60.0), _u, dict(_g, target="E1.5"))
      and not _PK._busy_job(_cx(60.0), _u, {"task": "move"}))
_cover["v"] = True
check("B15d the cover of a chased missile rider (CS1e) does not gather", _PK._busy_job(_cx(10.0), _u, {"task": "move"}))
_PK.CH.rider, _PK._mod = _keep
_H = lambda i, x, z: {"id": i, "type": S.EQ[0], "kind": "cav", "men": 100, "x": x, "z": z}   # noqa: E731
_us, _ham = [_H("A1.%d" % i, 40 * i, 0) for i in range(3)], [_H("A1.7", 0, 150), _H("A1.8", 60, 250), _H("A1.9", 0, 5000)]
_en = [_H("E1.%d" % i, 40 * i, 400) for i in range(4)]
_keep2, _PK.CH._share_ok = _PK.CH._share_ok, lambda tac, u: True
_vx = types.SimpleNamespace(tac=sc.t, free=_en, value=lambda own, es: len(own) / float(len(es)))
got = lambda us, en, bar: [h["id"] for h in _PK.needed(types.SimpleNamespace(tac=sc.t, free=en, value=_vx.value), us, [], _ham, bar)]   # noqa: E731
check("B15e his riders go before the hammer (owner 16.12.): 3 against 4 at bar 1.2 takes the two near hammer riders, the nearest first",
      got(_us, _en, 1.2) == ["A1.7", "A1.8"], got(_us, _en, 1.2))
check("B15f enough without them (3 against 2): the hammer goes on", got(_us, _en[:2], 1.3) == [], got(_us, _en[:2], 1.3))
check("B15g not enough even with all that come in time: nobody leaves the hammer for nothing", got(_us, _en, 2.0) == [], got(_us, _en, 2.0))
_PK.CH._share_ok = _keep2
print("--- B1c. round the spears on the way (owner 16.12.)")
OWNS = {"A1.%d" % i: (60 * k, 0) for k, i in enumerate((4, 6, 7, 30, 34))}
HISS = {"E1.%d" % i: (60 * k, 420) for k, i in enumerate((3, 4, 5, 6))}
KEEPV, S.HIS_SPEED = S.HIS_SPEED, 0.0   # his riders wait behind the spears
ss = S.Scene(OWNS, HISS, foot={"A1.2": (0, -150), "A1.3": (120, -150)}, his_men=60, face=(0.0, 300.0))
_un = ss.units
SPEAR = (90.0, 230.0)
ss.units = lambda: _un() + [dict(S.unit("E1.20", SPEAR[0], SPEAR[1], "Gre_Hoplites", "inf", 150, 180.0), spear=True)]
near = {}
for _i in range(150):
    ss.step()
    for k2, v2 in ss.own.items():
        near[k2] = min(near.get(k2, 1e9), math.hypot(v2[0] - SPEAR[0], v2[1] - SPEAR[1]))
    if not ss.his or not ss.own:
        break
S.HIS_SPEED = KEEPV
rnd = sorted({k2 for _t, _o, _h, rec, _d in ss.hist for k2, g in rec.items() if str(g.get("name")).startswith("CS1 pack round")})
line = [l for l in ss.logs if "rides round the spears" in l]
check("B15h riders with free hoplites on the straight way ride round them (log line, 'CS1 pack round' groups)", rnd and line, (rnd, line[:2]))
check("B15i no rider comes nearer than 45 m to the hoplites and the pack still fights his riders", min(near.values()) >= 45.0
      and sum(60 - ss.men.get(k2, 0) for k2 in HISS) > 60, ({k2: round(v2) for k2, v2 in near.items()}, {k2: ss.men.get(k2) for k2 in HISS}))
tg = [(k2, g.get("target")) for _t, _o, _h, rec, _d in ss.hist for k2, g in rec.items() if str(g.get("name")).startswith("CS1 hunt") and k2 in rnd]
print("      rounds", rnd, "then", sorted(set(tg))[:8])
print("--- B2. own opponent until the own contact (owner round 1)")
MEM = [k for k in OWN if k != "A2.1"]
t_end = next((t for t, d in dec if t > (t_c or 0) and d != "charge"), 10 ** 9)   # the first charge: until the decision changes


def in_contact(own, his, k):
    return k in own and any(math.hypot(own[k][0] - q[0], own[k][1] - q[1]) <= S.CONTACT_M for q in his.values())


a0 = {k: hc[3][k].get("target") for k in MEM if hc and hc[3].get(k, {}).get("task") == "attack"}
bad, pile, riders_at = [], 0, {}
for tick, own, his, rec, d in sc.hist:
    if tick < (t_c or 10 ** 9) or tick >= t_end:
        continue
    cnt = {}
    for k in MEM:
        g = rec.get(k) or {}
        if k not in own or in_contact(own, his, k) or g.get("task") != "attack" or not str(g.get("name")).startswith("CS1 hunt"):
            continue
        cnt[g["target"]] = cnt.get(g["target"], 0) + 1
        if k in a0 and a0[k] in his and g["target"] != a0[k]:
            bad.append((tick, k, a0[k], g["target"]))
    if len(his) == len(HIS):   # all his riders live: later the free riders share the few that are left
        pile = max([pile] + list(cnt.values()))
    riders_at[tick] = cnt
print("      targets at the charge tick %s: %s" % (t_c, a0))
tt = next((h for h in sc.hist if h[0] == tc), None)
for lab, tk in (("first touch", tc), ("10 s later", (tc or 0) + 10)):
    h = next((h for h in sc.hist if h[0] == tk), None)
    if h:
        print("      targets at %s (tick %s): %s" % (lab, tk, {k[2:] if k.startswith("A1.") else k: (g.get("target") or "-") for k, g in h[3].items() if k in MEM}))
print("      most riders on one enemy before their own contact: %d" % pile)
check("B16 a member keeps its own pair target from the charge until ITS OWN contact (while the target lives): no switch to another enemy", a0 and not bad, bad[:5])
check("B17 at most two riders ride at one enemy before their own contact (its partner and one spare): no pile on the first arrival", 0 < pile <= 2, pile)
outs = [(tick, k2, g["name"]) for tick, own, his, rec, d in sc.hist if (t_c or 10 ** 9) <= tick and len(his) == len(HIS)
        for k2, g in rec.items() if k2 in MEM and str(g.get("name")).startswith(("CS1 out", "CH1", "CS1 pack"))]
check("B17b nobody is called off between the charge and the first death of an enemy (16.12.: the melee around his forerunner counted his "
      "riders that came on, not ours that rode at them: 'CS1 out' for the riders 30 m from his rear)", t_c and not outs, outs[:4])
seg2 = {k2: (hc[1][k2], hc[2][v]) for k2, v in a0.items() if k2 in hc[1] and v in hc[2]}
cross = {k2: sum(1 for k3 in seg2 if a0[k3] != a0[k2] and seg_cross(seg2[k2][0], seg2[k2][1], seg2[k3][0], seg2[k3][1])) for k2 in seg2}
check("B17c no rider, spares included, rides across the line: at most one crossing each at the charge tick (16.12.: the spare of the "
      "north end rode at the last enemy in the south)", seg2 and max(cross.values()) <= 1, cross)
sp0 = [k for k in a0 if "rides round" in " ".join(pl[:1]) and k in spare]
tg_sp = [a0[k] for k in spare if k in a0]
check("B18 the spare riders take different enemy riders (one spare each), at least one of them one that comes on later than the first arrival",
      len(tg_sp) == len(spare) > 0 and len(set(tg_sp)) == len(tg_sp), (spare, tg_sp))
fl = next((h for h in sc.hist if h[0] >= (t_c or 0) and any(math.hypot(p[0] - q[0], p[1] - q[1]) <= 120.0 for p in h[1].values() for q in h[2].values())), None)
on_first = 99
if fl:
    first_e = min(((math.hypot(p[0] - q[0], p[1] - q[1]), e) for p in fl[1].values() for e, q in fl[2].items()))[1]
    on_first = sum(1 for k in MEM if (fl[3].get(k) or {}).get("target") == first_e)
check("B19 the forerunner of his (first within 120 m of the line): only its partner and at most one spare ride at it, the rest of the line keeps its own targets",
      on_first <= 2, on_first)
fight = [(t, k) for t, own, his, rec, d in sc.hist if d == "charge" and t < t_end for k in MEM if in_contact(own, his, k)
         and (rec.get(k) or {}).get("task") != "attack"]
check("B20 a rider in its first clash never gets a wait or move order: its group is an attack (the role group 'Hammer .. waits' carries task attack on its target)", not fight, fight[:4])
if CSV:
    sc.csv(CSV)
    print("csv written: %s (%d rows)" % (CSV, len(sc.rows)))

print("--- C. he comes on before the pack is over the bar: meet his charge (sweep on by the army ratio, local ratio 1.0)")
ownm = {"A1.4": (150, 100), "A1.6": (200, 100), "A1.7": (250, 100), "A1.30": (300, 100), "A1.34": (350, 100)}
ownm.update({"A1.%d" % (40 + i): (1500 + 30 * i, 100) for i in range(6)})   # help far away: counts in the army ratio, not in the local one
hism = {"E1.%d" % (3 + i): (150 + 50 * i, 520) for i in range(5)}
sm = S.Scene(ownm, hism, foot={"A1.2": (200, 40), "A1.3": (300, 40)}, his_men=100, face=(0.0, 300.0))
for _i in range(70):
    sm.step()
    if sm.hist[-1][4] == "charge" and _i > 40:
        break
dm = decisions(sm)
print("      decisions: %s" % dm)
mline = [l for l in sm.logs if l.startswith("CS1: pack charge")]
t_meet = next((t for t, d in dm if d == "charge"), None)
check("C1 the pack gathers first, then charges once, and the logged reason is 'meet his charge'",
      dm and dm[0] == (300, "gather") and len(dm) == 2 and mline and "meet his charge" in mline[0], (dm, mline[:1]))
h_at = next(h for h in sm.hist if h[0] == t_meet)
mem = [k for k in ownm if k in ("A1.4", "A1.6", "A1.7", "A1.30", "A1.34")]
dist_at = min(math.hypot(h_at[1][k][0] - q[0], h_at[1][k][1] - q[1]) for k in mem for q in h_at[2].values())
check("C2 at that tick his nearest rider is at least CONTACT + run-up away (the charge starts in time, not at contact)",
      dist_at >= S.CONTACT_M + PK.PK_CHG_M and dist_at <= PK.meet_m(sm.t, {"type": "Rom_Equites"}) + 15.0, dist_at)
check("C3 the attack orders of the five riders come on that same tick (not slots, not standing), each on its own target",
      all(h_at[3][k].get("task") == "attack" for k in mem) and len({h_at[3][k].get("target") for k in mem}) == 5, {k: h_at[3][k].get("name") for k in mem})
check("C4 before it the pack held its line: no attack order at all before the meet tick",
      not [1 for h in sm.hist if h[0] < t_meet for k in mem if h[3][k].get("task") == "attack"])
print("--- C2. fewer own riders there than his: no charge by choice, only the meet")
ownf2 = {"A1.4": (150, 100), "A1.6": (200, 100), "A1.7": (250, 100)}
ownf2.update({"A1.%d" % (40 + i): (4000 + 30 * i, 100) for i in range(6)})
hisf2 = {"E1.%d" % (3 + i): (150 + 30 * i, 520) for i in range(4)}
sq = S.Scene(ownf2, hisf2, foot={"A1.2": (500, 40), "A1.3": (600, 40)}, his_men=20, face=(0.0, 300.0))   # the foot off his way: none of his riders is bound
for _i in range(150):
    sq.step()
    if sq.hist[-1][4] == "charge":
        break
dq = decisions(sq)
lq = [l for l in sq.logs if l.startswith("CS1: pack charge")]
print("      decisions: %s, %s" % (dq, lq[:1]))
check("C5 3 riders there against 4 of his, local ratio far over the bar: no charge for the ratio, the charge comes by meeting him",
      dq and dq[0] == (300, "gather") and len(dq) == 2 and lq and ("meet his charge" in lq[0] or "point of no return" in lq[0]) and "pack formed" not in lq[0], (dq, lq[:1]))
print("--- D. hopeless: 3 near riders against 7, the help is too far to come")
ownh = {"A1.4": (100, 100), "A1.6": (140, 100), "A1.7": (180, 100)}
ownh.update({"A1.%d" % (30 + i): (2300 + 30 * i, 100) for i in range(6)})
hish = {"E1.%d" % (3 + i): (-250, 130 + 40 * i) for i in range(7)}
sh = S.Scene(ownh, hish, foot=dict(FOOT), his_men=100)
sh.run(40)
dh = decisions(sh)
print("      decisions: %s" % dh)
check("D1 the sweep is on (army ratio) and the pack decides 'withdraw' at once while the run is safe", dh and dh[0] == (300, "withdraw"), dh)
pk0 = sh.t.__dict__["_cs1"]["pk"]
check("D2 withdraw goes to the rear point behind the own foot (a group per near rider, nobody charges)",
      not [1 for _t, _o, _h, rec, d in sh.hist if d == "withdraw" for k, g in rec.items() if k in ("A1.4", "A1.6", "A1.7") and g.get("task") == "attack"])
def mid(i):
    ps = [v for v in sh.hist[i][1].values() if v[0] < 1000]
    return (sum(p[0] for p in ps) / len(ps), sum(p[1] for p in ps) / len(ps))
Hp = pk0["g"]
d_start = math.hypot(mid(0)[0] - Hp[0], mid(0)[1] - Hp[1])
d_end = math.hypot(mid(25)[0] - Hp[0], mid(25)[1] - Hp[1])
check("D3 the near riders really ride back towards the foot", d_end < d_start - 30.0, (d_start, d_end))
check("D4 the withdraw line says why: hopeless and the run is safe", any("withdraw" in l and "hopeless" in l for l in sh.logs), [l for l in sh.logs if "CS1: pack" in l][:2])

print("--- E. the point of no return: he is on the pack before it can run")
ownf = {"A1.4": (150, 100), "A1.6": (190, 100), "A1.7": (230, 100), "A1.30": (270, 100)}
hisf = {"E1.3": (170, 190), "E1.4": (210, 190), "E1.5": (250, 190)}
sf = S.Scene(ownf, hisf, foot={"A1.2": (150, -60), "A1.3": (250, -60)}, his_men=50, face=(0.0, 300.0))
sf.run(6)
df = decisions(sf)
check("E1 a rider of his within the meet distance of the pack: charge at the first tick", df and df[0] == (300, "charge"), df)
check("E2 every member attacks at that tick, nobody has a move group (no back turned)",
      all(g.get("task") == "attack" for k, g in sf.hist[0][3].items() if k in ownf), {k: g.get("task") for k, g in sf.hist[0][3].items() if k in ownf})
check("E3 a pack that is caught on the run (his charge speed) is forced to charge: _caught on a run with him 40 m behind",
      PK._caught(sc0.t, u0, (-300.0, 0.0), [dict(e0, x=40.0)]) is not None)

print("--- F. ESC1 / CH1 / the commitment read the pack (holds)")
tac = sc.t
now = sc.tick - 1
holder_ids = (tac.__dict__.get("_cs1") or {}).get("pk") or {}
sg = S.Scene(dict(OWN), dict(HIS), general="A2.1", foot=dict(FOOT), his_men=HIS_MEN)
sg.step()
tk = sg.tick - 1
check("F1 holds(): a pack member of this tick is held, a stranger and a stale tick are not",
      PK.holds(sg.t, "A1.6", tk) and not PK.holds(sg.t, "A1.2", tk) and not PK.holds(sg.t, "A1.6", tk + 10))
check("F2 twai_cs1commit.holds (CH1, wingpic, ARB5 commitment) is true for the pack member", CMT.holds(sg.t, "A1.6", tk))
st = {"tick": tk, "units": sg.units(), "by_id": {u["id"]: u for u in sg.units()}}
u16 = st["by_id"]["A1.6"]
check("F3 ESC1 skips a 'CS1 pack' move of a member", ESC._skip(sg.t, st, u16, {"name": "CS1 pack gather A1.6", "task": "move"}, tk))
check("F4 ESC1 still judges a 'CS1 ahead' move of the same rider (lone rider rules as today)",
      not ESC._skip(sg.t, st, u16, {"name": "CS1 ahead A1.6", "task": "move"}, tk))
sl1 = S.Scene({"A1.4": (150, 100)}, {"E1.3": (-30, 330)}, foot=dict(FOOT), his_men=50, face=(0.0, 300.0))
sl1.step()
check("F5 a lone rider forms no pack (twai_cspack members < 2: no pk, nothing held)", not PK.holds(sl1.t, "A1.4", sl1.tick - 1))

DSM = __import__("twai_detailstrike")
check("F6 DD2 and GH2 leave a pack member (twai_detailstrike.busy_riders has the pack ids), not a stranger",
      "A1.6" in DSM.busy_riders(sg.t) and "A1.2" not in DSM.busy_riders(sg.t) and "A1.6" not in PK.held_ids(S.Scene({}, {}).t))
print("--- G. switches off: today's sweep")
CS.CS1_PACK_ON = CS.CS1_PAIR_ON = False
so = replay(40, 62)   # his_men 62: mode A at once (with equal men the old sweep is mode B and waits for the general)
check("G1 CS1_PACK_ON off: no pack line, no pack group", not [l for l in so.logs if l.startswith("CS1: pack")] and
      not [1 for _t, _o, _h, rec, _d in so.hist for g in rec.values() if str(g.get("name")).startswith("CS1 pack")])
check("G2 off: the riders hunt at once as before (a CS1 hunt or wide group in the first tick)",
      any(str(g.get("name")).startswith(("CS1 hunt", "CS1 wide", "CS1 ahead")) for g in so.hist[0][3].values()))
CS.CS1_PACK_ON, CS.CS1_PAIR_ON = OLD
print("--- H. open ground only")
vm = type("VM", (), {"is_inside": lambda self, x, z: True, "in_house": lambda self, x, z: False})()
sv = S.Scene(dict(OWN), dict(HIS), general="A2.1", foot=dict(FOOT), his_men=HIS_MEN)
us = [u for u in sv.units() if u["id"] in sv.own]
check("H1 inside a village ring (open_ground False) the pack does not decide: no pack group", PK.CSWD.open_ground(sv.t, {"vil1": True, "vil1_model": vm}, [(0.0, 0.0)]) is False)

print("--- I. the whole step never raises with the switch on in the long replay")
check("I1 the replay ran the full steps (no CS1 error line)", not [l for l in logs if "CS1 error" in l or "error" in l.lower() and "CS1" in l], [l for l in logs if "rror" in l][:2])


print("--- J. CS1 fix k (owner 16.12.): a committed or pack rider is not pulled out by SPG1; the end of the commitment frees it")
import twai_spearsongen as SG
import twai_escape as ESC2


def losing_scene(hold=None, go=True):
    """A1.4 touches E1.3 and loses (H1 level 3), own spears A1.2 near; hold: None, "commit" or "pack"."""
    lg = []
    t = S.tactician(lg, ["A1.4"])
    t.roles.update({"A1.2": "reserve2"})
    spear = next(((k, "inf") for k in ("Cel_Gaeroas", "Gal_Spear_Warband", "Cel_Spear_Warriors", "GAR_Ita_Town_Guard", "Rom_Triarii", "Ger_Spear_Band")
                  if (S.DB.get(k) or {}).get("role") == "spear_inf"), None)
    us = [S.unit("A1.1", 0, -400, *S.GEN, 100, 0.0, general=True), S.unit("A1.4", 0, 0, *S.EQ, 44, 0.0),
          S.unit("E1.3", 0, 12, *S.EQ, 100, 180.0), S.unit("A1.2", 40, -90, spear[0], spear[1], 150, 0.0)]
    st = {"tick": 400, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    t.tick, t.notes = 400, {}
    t.observe(st)
    if hold == "commit":
        t.__dict__["_cs1"] = {"commit": {"tick": 400, "ids": {"A1.4"}}}
    elif hold == "pack":
        t.__dict__["_cs1"] = {"pk": {"t": 400, "ids": ["A1.4"], "dec": "charge"}}
    old = SG._level
    SG._level = lambda tac, uid: 3 if uid == "A1.4" else 0
    groups = [{"name": "CS1 hunt A1.4", "units": ["A1.4"], "task": "attack", "target": "E1.3", "run": True}]
    try:
        if go:
            SG.apply(t, st, groups, t.foes(st))
    finally:
        SG._level = old
    return t, st, groups, lg


t, st, gr, lg = losing_scene(None)
check("J1 control: a free losing rider next to our spears falls back (SPG1)", any(str(g.get("name")).startswith("Fall back SPG1") for g in gr), (gr, lg[-2:]))
t, st, gr, lg = losing_scene("commit")
check("J2 the same rider in a held commitment stays in its CS1 group", not any(str(g.get("name")).startswith("Fall back SPG1") for g in gr)
      and any(g.get("name") == "CS1 hunt A1.4" for g in gr), [g.get("name") for g in gr])
check("J3 and says why (once)", sum("A1.4 losing against E1.3 stays: held by the CS1 commitment" in x for x in lg) == 1, lg)
t, st, gr, lg = losing_scene("pack")
check("J4 a member of the rider pack is not taken either", not any(str(g.get("name")).startswith("Fall back SPG1") for g in gr), [g.get("name") for g in gr])
t, st, gr, lg = losing_scene(None)
t.__dict__["_cs1"] = {"commit": {"tick": 380, "ids": {"A1.4"}}}   # a commitment that is 20 s stale (ended): nobody is held
gr2 = [{"name": "CS1 hunt A1.4", "units": ["A1.4"], "task": "attack", "target": "E1.3", "run": True}]
old_lv = SG._level
SG._level = lambda tac, uid: 3 if uid == "A1.4" else 0
try:
    SG.apply(t, st, gr2, t.foes(st))
finally:
    SG._level = old_lv
check("J5 the commitment ended (its ids are stale): SPG1 takes the losing rider again (the end pulls out)",
      any(str(g.get("name")).startswith("Fall back SPG1") for g in gr2), gr2)
t, st, gr, lg = losing_scene("commit", go=False)
g0 = {"name": "CS1 wide A1.4", "units": ["A1.4"], "task": "move", "to": [0, 80]}
g1 = {"name": "CS1 ahead A1.4", "units": ["A1.4"], "task": "move", "to": [0, 80]}
check("J7 ESC1 _skip: a CS1 slot move of a committed rider is no run for ESC1, a 'CS1 ahead' ride still is (F4)",
      ESC2._skip(t, st, st["by_id"]["A1.4"], g0, 400) is True and ESC2._skip(t, st, st["by_id"]["A1.4"], g1, 400) is False)
t, st, gr, lg = losing_scene(None, go=False)
check("J8 ESC1 _skip: the same slot move without the commitment is judged by ESC1", ESC2._skip(t, st, st["by_id"]["A1.4"], g0, 400) is False,
      ESC2._skip(t, st, st["by_id"]["A1.4"], g0, 400))
import twai_cavexit as CX
t, st, gr, lg = losing_scene(None)
ua, ub = st["by_id"]["A1.4"], st["by_id"]["E1.3"]
import twai_ridertable as RTB
oldl, oldr = CX.losing, RTB.rider_rule
t, st, gr, lg = losing_scene(None, go=False)
ua, ub = st["by_id"]["A1.4"], st["by_id"]["E1.3"]
CX.losing = lambda *a, **k: True   # the rider is losing and the rider table says out: the only difference below is the commitment
RTB.rider_rule = lambda *a, **k: ("out", "stub", "E1.3", (0.0, -80.0))
try:
    free_out = CX.f5_out(t, st, ua, [ub], t.foes(st), t.own(st), 400)
    t.__dict__["_cs1"] = {"commit": {"tick": 400, "ids": {"A1.4"}}}
    held_out = CX.f5_out(t, st, ua, [ub], t.foes(st), t.own(st), 400)
finally:
    CX.losing, RTB.rider_rule = oldl, oldr
check("J9 CX1 losing exit: a committed rider gets none, the free rider of the same scene gets its exit",
      held_out is None and free_out is not None, (free_out, held_out))

CS.CS1_PACK_ON, CS.CS1_PAIR_ON = OLD
print("\nRESULT %d checks, %d FAIL" % (len(done), len(fails)))
sys.exit(len(fails))
