"""test_twai_cs1_wide_1512.py - CS1 fix 15.12. (owner, game test 20261215_193043, 19:38:52): the own riders ride WIDE at his rider
pack, each its own slot (front line; with more riders than his also both flanks and the rear), then charge together
(twai_cswide, switch twai_cavsweep.CS1_SPREAD_ON). The CS1 offers carry the sweep ratio into the ARB5 value (pack), so a superior
pack outvalues a weaker job (the VIL1 "riders lurk" wait of the game test). Full Tactician.step with a small ride simulation
(each rider rides 10 m a tick to its ordered point or target). Run with the argument "off": the guards flip.
Start: python twai_dev\\tests\\test_twai_cs1_wide_1512.py [off]"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 pinned to shadow: this scene asserts the old CS1 bars 2.0 / 2.5 (written scene reason)
import math
import os
import sys

import twai_cavhold as CH
import twai_cavsweep as CS
import twai_cs1commit as CMT
import twai_exec as X
import twai_escape as ESC
import twai_groundfx as GX
import twai_tactics as T
import twai_cswide as WD

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SWITCH = "off" not in sys.argv[1:]
fails, done = [], []
T.H1_ON = False
OLD = (CS.CS1_ON, CH.CH1_ON, CH.CH1B_ON, CS.CS1_COMMIT_ON, CS.CS1_WRAP_ON, GX.pair_factor, ESC.can_escape)
CS.CS1_ON = CH.CH1_ON = CH.CH1B_ON = CS.CS1_COMMIT_ON = True


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:300]))
    if not ok:
        fails.append(name)


EQ, GEN, MIS = ("Rom_Equites", "cav"), ("Rom_General", "cav"), ("AOR_9_Campanian_Cav", "cav")
OWN = ["A1.4", "A1.6", "A1.7", "A1.30", "A1.34", "A1.35", "A2.4", "A2.5"]
HIS = ["E1.%d" % i for i in range(3, 10)]
ENG = ["A1.6", "A1.34", "A1.35", "A2.4"]
MATES = ["A1.7", "A1.30"]
TYPES = {"A1.1": GEN, "A1.2": ("Rom_Principes_Early_Allied", "inf"), "A1.3": ("Gre_Hoplites", "inf")}
TYPES.update({k: EQ for k in OWN + HIS})
MEN = {k: 100 for k in OWN}
MEN.update({k: 50 for k in HIS})
MEN.update({"A1.1": 75, "A1.2": 150, "A1.3": 150})
XS = {"A1.4": 150, "A1.6": 190, "A1.7": 230, "A1.30": 270, "A1.34": 310, "A1.35": 350, "A2.4": 390, "A2.5": 430}


def unit(uid, x, z, types, men, **kw):
    typ, kind = types[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men.get(uid, 100), "routing": False, "moving": False,
         "visible": True, "ammo": None, "general": uid.endswith(".1"), "width": None, "hidden": False,
         "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


class H1:
    def __init__(self):
        self.sc = {}

    def score(self, uid):
        return self.sc.get(uid)

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.6": "hammer_left",
               "A1.7": "hammer_left", "A1.30": "hammer_left", "A1.34": "hammer_right", "A1.35": "hammer_right",
               "A2.4": "hammer_right", "A2.5": "hammer_right"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t




OWN10 = OWN + ["A1.8", "A1.9"]
for _k in OWN10[8:]:
    TYPES[_k] = EQ
    MEN[_k] = 100
CS.CS1_ON = CH.CH1_ON = CH.CH1B_ON = CS.CS1_COMMIT_ON = CS.CS1_WRAP_ON = True
OLD_SPREAD = CS.CS1_SPREAD_ON
CS.CS1_PACK_ON = CS.CS1_PAIR_ON = False   # scene reason (CS1 fix 15.12. e, pack): these scenes assert the wide approach that starts 200 m from his pack and the targets nearest first; with the pack module the riders gather first and charge by the pairs (test_twai_cs1_pack_1512, test_twai_cs1_pair_1512)


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


def sim(n_own, n_en, ticks=50, spread=True, own_z=100.0, his_men=50, mover=0.0, extra=None, own_types=None, foot_at=None):
    """n_own riders in a row at z=own_z (x 150 to 430) against n_en riders in a pack at z=330 (40 m apart). Each rider rides
    10 m a tick to the point or the target of its group. mover: the pack rides towards us this many m a tick. Returns
    (logs, hist, t); hist = [(tick, {uid: (x, z)}, {uid: group})]."""
    CS.CS1_SPREAD_ON = spread and SWITCH
    own, his = OWN10[:n_own], HIS[:n_en]
    TY = dict(TYPES, **(own_types or {}))
    mn = dict(MEN)
    mn.update({k: his_men for k in his})
    logs = []
    t = tactician(logs)
    t.roles.update({k: "hammer_left" for k in own})
    pos = {k: [150 + (280.0 / max(1, n_own - 1)) * i, own_z] for i, k in enumerate(own)}
    hp = {k: [240.0 + 40 * i, 330.0] for i, k in enumerate(his)}
    hist = []
    for tick in range(500, 500 + ticks):
        us = [unit("A1.1", 280, -70, TY, mn), unit("A1.2", -60, 0, TY, mn), unit("A1.3", 60, 0, TY, mn)]
        us += [unit(k, pos[k][0], pos[k][1], TY, mn) for k in own] + [unit(k, hp[k][0], hp[k][1], TY, mn) for k in his]
        if foot_at is not None:   # an own foot unit in melee with the enemy rider foot_at (it is bound)
            TY["A1.5"] = ("Gre_Hoplites", "inf")
            us.append(unit("A1.5", hp[foot_at][0], hp[foot_at][1] - 20.0, TY, mn))
        st = {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
        st.update(extra or {})
        t.tick, t.notes = tick, {}
        t.observe(st)
        t.step(st)
        rec = {}
        for k in own:
            g = holder(t.last_groups, k)
            rec[k] = g
            tg = None
            if g.get("task") == "move" and g.get("to"):
                tg = g["to"]
            elif g.get("task") == "attack" and g.get("target") in hp:
                tg = hp[g["target"]]
            if tg:
                dx, dz = tg[0] - pos[k][0], tg[1] - pos[k][1]
                d = math.hypot(dx, dz)
                if d > 1:
                    s_ = min(d, 10.0)
                    pos[k][0] += dx / d * s_
                    pos[k][1] += dz / d * s_
        if mover:
            for k in his:
                hp[k][1] -= mover
        hist.append((tick, {k: (pos[k][0], pos[k][1]) for k in own}, rec))
    return logs, hist, t


def wlog(logs):
    return [x for x in logs if x.startswith("CS1: wide approach")]


def names_at(hist, i):
    return {k: str(g.get("name")) for k, g in hist[i][2].items()}


def counts(line):
    """{'front': n, ...} from 'CS1: wide approach 8 riders on E1.4 (pack ...): front A1.30 A1.34, left A1.4, right ..., rear none'."""
    tail = line.split("): ", 1)[1]
    out = {}
    for part in tail.split(", "):
        sd, ids = part.split(" ", 1)
        out[sd] = 0 if ids.strip() == "none" else len(ids.split())
    return out


def charge_tick(hist):
    """First index at which a rider's group is a hunt again after wide groups."""
    seen = False
    for i, (_t, _p, rec) in enumerate(hist):
        wide = [k for k, g in rec.items() if str(g.get("name")).startswith("CS1 wide")]
        if wide:
            seen = True
        elif seen:
            return i
    return None


print("--- 0. switch and constants")
check("switch CS1_SPREAD_ON exists, default ON", OLD_SPREAD is True)
check("the slot spacing is the unit width plus the executor DEFAULT_GAP plus CSW_GAP_M (small gaps, no new width)",
      abs(WD._gap() - (X.DEFAULT_GAP + WD.CSW_GAP_M)) < 1e-9 and WD.CSW_GAP_M > 0)
check("sides(): own riders at most as many as his: all front, no envelopment", WD.sides(5, 7) == (5, 0, 0, 0) and WD.sides(7, 7) == (7, 0, 0, 0))
check("sides(): 8 against 7 two leave the line (left, right), 10 against 7 three (left, right, rear)",
      WD.sides(8, 7) == (6, 1, 1, 0) and WD.sides(10, 7) == (7, 1, 1, 1), (WD.sides(8, 7), WD.sides(10, 7)))

print("--- A. 8 own against 7 riders: slots spread, front and both flanks, a joint charge")
logs, hist, t = sim(8, 7)
wl = wlog(logs)
check("A1 one log line 'CS1: wide approach 8 riders on <tid> (pack ...): front ..., left ..., right ..., rear ...'",
      len(wl) == 1 and wl[0].startswith("CS1: wide approach 8 riders on E1.") and "front " in wl[0] and "rear " in wl[0], wl)
cn = counts(wl[0]) if wl else {}
check("A2 front 6, left 1, right 1, rear none", cn == {"front": 6, "left": 1, "right": 1, "rear": 0}, cn)
w0 = next((i for i, h in enumerate(hist) if any(str(g.get("name")).startswith("CS1 wide") for g in h[2].values())), None)
check("A3 the wide groups start (a 'CS1 wide <uid>' move for every rider)", w0 is not None and
      all(str(g.get("name")).startswith("CS1 wide") for g in hist[w0][2].values()), names_at(hist, w0) if w0 is not None else None)
tos = {k: g.get("to") for k, g in hist[w0][2].items()}
fids = wl[0].split("front ")[1].split(", left")[0].split() if wl else []
fl = sorted(fids, key=lambda k: tos[k][0])
wd = float(__import__("twai_linekeep").width({"width": None}))
dists = [math.hypot(tos[a][0] - tos[b][0], tos[a][1] - tos[b][1]) for a, b in zip(fl, fl[1:])]
check("A4 the six front slots are spaced by at least the unit width plus the gap (no clump)",
      len(fl) == 6 and min(dists) >= wd + WD._gap() - 7.0, (dists, wd))   # the engine rounds a point to 5 m
ci = charge_tick(hist)
check("A6 the charge: every rider's group is a hunt again, all at the same tick", ci is not None and all(
    str(g.get("name")).startswith("CS1 hunt") or str(g.get("name")).startswith("CS1 ") and "wide" not in str(g.get("name"))
    for g in hist[ci][2].values()), names_at(hist, ci) if ci is not None else None)
check("A7 ... and no rider returns to a wide group afterwards (the state is latched)", ci is not None and not any(
    str(g.get("name")).startswith("CS1 wide") for h in hist[ci:] for g in h[2].values()))
check("A5 the flank riders end outside the pack's edge: left of its leftmost (x 240), right of its rightmost (x 480) rider",
      hist[ci - 1][1]["A1.4"][0] < 240.0 - 10.0 and hist[ci - 1][1]["A2.5"][0] > 480.0 + 10.0,
      (hist[ci - 1][1]["A1.4"], hist[ci - 1][1]["A2.5"]))
mind = min(math.hypot(p[a][0] - p[b][0], p[a][1] - p[b][1]) for _t, p, _r in hist[:ci] for a in p for b in p if a < b)
check("A8 no own rider comes within 15 m of another on the way to its slot (outer slots led round, not through own riders)",
      mind > 15.0, mind)
check("A9 the flank riders (left A1.4, right A2.5) take an outer way: their x ends outside the pack's x range at the charge",
      hist[ci - 1][1]["A1.4"][0] < 240.0 and hist[ci - 1][1]["A2.5"][0] > 240.0 + 240.0, (hist[ci - 1][1]["A1.4"], hist[ci - 1][1]["A2.5"]))
check("A10 the 'wide' groups run (run True)", all(g.get("run") is True for g in hist[w0][2].values()), hist[w0][2]["A1.4"])
n_first = sum(1 for h in hist if any(str(g.get("name")).startswith("CS1 wide") for g in h[2].values()))
check("A11 the wide approach lasts several ticks (no one tick flash)", n_first >= 5, n_first)

print("--- B. 5 own riders against 7 (sweep on by their men): front line only")
logs5, hist5, _t5 = sim(5, 7, his_men=20)
w5 = wlog(logs5)
check("B1 a wide approach log line 'wide approach 5 riders': front 5, no flank, no rear",
      len(w5) == 1 and counts(w5[0]) == {"front": 5, "left": 0, "right": 0, "rear": 0}, (w5, [x for x in logs5 if "sweep" in x][:2]))
tw = [g.get("to") for g in next(h for h in hist5 if any(str(g.get("name")).startswith("CS1 wide") for g in h[2].values()))[2].values()]
pcx = (240.0 + 240.0 + 40 * 6) / 2.0
dc = [math.hypot(v[0] - pcx, v[1] - 330.0) for v in tw]
sx = sorted(tw)
col = max(abs((v[0] - sx[0][0]) * (sx[-1][1] - sx[0][1]) - (v[1] - sx[0][1]) * (sx[-1][0] - sx[0][0])) / math.hypot(sx[-1][0] - sx[0][0], sx[-1][1] - sx[0][1]) for v in sx)
check("B2 all five slots lie on one straight line (the front line), all in front of the pack (below its edge)", len(tw) == 5 and col < 3.0 and all(
    v[1] < 330.0 for v in tw), (tw, col))
check("B3 the line is centred on the pack: the middle slot is on the way from its centre to us, the ends equally far from it",
      abs(dc[0] - dc[4]) < 3.0 and abs(dc[1] - dc[3]) < 3.0 and min(dc) >= 55.0, dc)

print("--- C. 10 own against 7: front, left, right and one rider round to the rear")
logs10, hist10, _t10 = sim(10, 7, ticks=110)
w10 = wlog(logs10)
check("C1 front 7, left 1, right 1, rear 1", len(w10) == 1 and counts(w10[0]) == {"front": 7, "left": 1, "right": 1, "rear": 1}, w10)
wi = next(i for i, h in enumerate(hist10) if any(str(g.get("name")).startswith("CS1 wide") for g in h[2].values()))
rear_id = [x for x in w10[0].split("rear ")[1].split()][0] if w10 else None
rz = max(h[1][rear_id][1] for h in hist10 if rear_id in h[1])
check("C2 the rear rider rides past the pack: its z goes beyond the pack (z over 330)", rz > 340.0, (rear_id, rz))
ci10 = charge_tick(hist10)
mind10 = min(math.hypot(p[a][0] - p[b][0], p[a][1] - p[b][1]) for _t, p, _r in hist10[:ci10 or len(hist10)] for a in p for b in p if a < b)
check("C3 the rear rider's way crosses no own rider (min distance over the approach over 15 m)", mind10 > 15.0, mind10)

print("--- D. he moves to contact: everybody charges at once")
logsm, histm, _tm = sim(8, 7, mover=6.0, ticks=40)
cim = charge_tick(histm)
check("D1 the pack rides at us: the wide approach ends in a charge before all slots are reached, all riders at once",
      cim is not None and not any(str(g.get("name")).startswith("CS1 wide") for g in histm[cim][2].values()) and
      cim < (charge_tick(hist) or 99), (cim, charge_tick(hist)))

print("--- E. the offers carry the sweep ratio (ARB5 value of a superior pack)")
import twai_arb5rider as AR
import twai_jobvalue as JV
calls = []
_off = AR.offer
AR.offer = lambda *a, **k: (calls.append((a, k)), _off(*a, **k))[1]
sim(8, 7, ticks=12)
AR.offer = _off
packs = [c[0][10] if len(c[0]) > 10 else c[1].get("pack") for c in calls if c[0][2] == "CS1"]
check("E1 every CS1 offer carries pack = the sweep ratio (2.35 without the general)", packs and all(p is not None and abs(p - 2.35) < 0.05 for p in packs), packs[:4])
OLDJ = JV._m
check("E2 twai_jobvalue.ratio_of takes the larger of the wing ratio and the pack ratio",
      JV.ratio_of.__doc__ is not None and "pack" in open(JV.__file__, encoding="utf-8").read())
import inspect
check("E3 arb5rider.offer has the optional pack parameter and _descr hands it on", "pack" in inspect.signature(AR.offer).parameters
      and AR._descr({"src": "CS1", "rdr": {"gen": True, "job": "attack", "tid": "E1.1", "pack": 2.3}}, "A1.1")["pack"] == 2.3)
class _T:
    def __getattr__(self, n):
        raise AttributeError(n)
_fc = type("FC", (), {"eta": staticmethod(lambda *a, **k: 5.0)})
_wp = type("WP", (), {"ratio_for": staticmethod(lambda *a, **k: 0.9)})
_o = JV._m
JV._m = lambda n: {"twai_forecast": _fc, "twai_wingpic": _wp}.get(n) or _o(n)
try:
    ru = {"id": "A1.4", "x": 0.0, "z": 0.0}
    rt = {"id": "E1.1", "x": 0.0, "z": 100.0, "kind": "cav", "type": "Rom_Equites"}
    r_no, _ = JV.ratio_of(T.Tactician(DB), {}, ru, rt, {"src": "CS1", "mates": ()}, [], [])
    r_pk, _ = JV.ratio_of(T.Tactician(DB), {}, ru, rt, {"src": "CS1", "mates": (), "pack": 2.35}, [], [])
finally:
    JV._m = _o
check("E4 without pack the wing ratio 0.9 stays, with pack 2.35 the job counts 2.35 (above the KU1 bar 1.3)",
      r_no is not None and abs(r_no - 0.9) < 1e-6 and abs(r_pk - 2.35) < 1e-6, (r_no, r_pk))


class Ring:
    """village model stub (st["vil1_model"]): a gap ring of radius r round (cx, cz); houses: z over hz."""

    def __init__(self, cx, cz, r, hz=None):
        self.c, self.r, self.hz = (cx, cz), r, hz

    def is_inside(self, x, z):
        return math.hypot(x - self.c[0], z - self.c[1]) < self.r

    def in_house(self, x, z):
        return self.hz is not None and z > self.hz


def vil(model):
    return {"vil1": True, "vil1_model": model}


def wide_names(hist):
    return [str(g.get("name")) for h in hist for g in h[2].values() if str(g.get("name")).startswith("CS1 wide")]


print("--- G. open ground only: a village outside its ring, inside the ring, a slot in a house, a city")
check("G1 open_ground: no village tick (a field battle) is open", WD.open_ground(t, {}, [(0.0, 0.0)]) is True)
check("G2 open_ground: a city map (tac.city set, a siege) is not open ground for the wide approach", (lambda tt: (setattr(tt, "city", object()), WD.open_ground(tt, {}, [(0.0, 0.0)]))[1])(T.Tactician(DB)) is False)
logs_o, hist_o, _t = sim(8, 7, ticks=40, extra=vil(Ring(360.0, 1200.0, 300.0)))
check("G3 a village battle, the rider fight on open ground north of the ring (the game test): the wide approach runs",
      len(wlog(logs_o)) == 1 and wide_names(hist_o), wlog(logs_o))
logs_i, hist_i, _t = sim(8, 7, ticks=40, extra=vil(Ring(360.0, 330.0, 200.0)))
check("G4 the same fight inside the village ring: no wide approach, the old one-clump hunt", not wlog(logs_i) and not wide_names(hist_i), wlog(logs_i))
check("G5 ... the riders hunt as before inside the ring (CS1 hunt)", all(str(g.get("name")).startswith("CS1 hunt") for g in hist_i[3][2].values()), names_at(hist_i, 3))
logs_h, hist_h, _t = sim(10, 7, ticks=40, extra=vil(Ring(360.0, 1200.0, 300.0, hz=345.0)))
check("G6 a slot or waypoint in a house (the rear slot behind the pack lies in houses): no wide approach at all, the old hunt",
      not wlog(logs_h) and not wide_names(hist_h), wlog(logs_h))
logs_s, hist_s, _t = sim(8, 7, ticks=40, extra={"vil1": True})
check("G7 a village tick without a model: open ground (the model is not read), wide approach as in the field", len(wlog(logs_s)) == 1)


print("--- H. several riders on a foot or missile pack on open ground (any writer's attack group)")
def footscene(own_type=None, n_own=3, etype=("Gal_Axewarriors","inf"), n_en=4, own_z=150.0, extra=None, bound=False, gname="Hammer %s", spear=False, skirm=False):
    CS.CS1_SPREAD_ON=True
    own=OWN10[:n_own]; his=["E1.%d"%(20+i) for i in range(n_en)]
    ty=dict(TYPES); ty.update({k:etype for k in his}); ty["A1.5"]=("Gre_Hoplites","inf")
    if own_type is not None:
        ty.update({k: own_type for k in own})
    mn=dict(MEN); mn.update({k:120 for k in his}); mn["A1.5"]=150
    logs=[]; t=tactician(logs); t.roles.update({k:"hammer_left" for k in own})
    us=[unit("A1.1",280,-70,ty,mn),unit("A1.2",-60,0,ty,mn),unit("A1.3",60,0,ty,mn)]
    us+=[unit(k,200+60.0*i,own_z,ty,mn) for i,k in enumerate(own)]
    us+=[unit(k,300.0+45*i,330.0,ty,mn,bearing=180.0,spear=spear) for i,k in enumerate(his)]
    if bound: us.append(unit("A1.5",300.0,310.0,ty,mn))
    st={"tick":500,"phase":"battle","units":us,"by_id":{u["id"]:u for u in us},"buildings":{}}
    st.update(extra or {})
    t.tick,t.notes=500,{}
    t.observe(st)
    groups=[{"name":gname%k,"units":[k],"task":"attack","target":his[i%len(his)],"run":True,"on_target_lost":"nearest",
             **({"keep_range_m":60} if skirm else {})} for i,k in enumerate(own)]
    m=CS._mem(t,500)
    CS._foot_wide(t,st,groups,m,500)
    return logs,groups,t,st

SPEAR = ("Gre_Hoplites", "inf")
lg, gr, tt, stt = footscene()
check("H1 three riders (Hammer groups) on the same enemy foot pack: a 'CS1: wide approach 3 riders' line, all three in 'CS1 wide' moves",
      any(x.startswith("CS1: wide approach 3 riders") for x in lg) and all(g["name"].startswith("CS1 wide") for g in gr), (lg[-1:], [g["name"] for g in gr]))
tos_ = [g["to"] for g in gr]
dd = [math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(tos_, tos_[1:])]
check("H2 the three slots are spaced by at least the unit width plus the gap and lie in front of the pack (z below 330)",
      min(dd) >= wd + WD._gap() - 7.0 and all(v[1] < 330.0 for v in tos_), (dd, tos_))
lg, gr, tt, stt = footscene(n_own=8, n_en=4)
c8 = [x for x in lg if x.startswith("CS1: wide approach 8 riders")]
check("H3 eight riders on a four-unit foot pack: front 4 and the rest on the flanks and rear (more riders than his: all sides)",
      bool(c8) and counts(c8[0])["front"] == 4 and counts(c8[0])["left"] + counts(c8[0])["right"] + counts(c8[0])["rear"] == 4, c8)
lg, gr, tt, stt = footscene(spear=True, etype=SPEAR)
check("H4 a spear pack: untouched (SP2 / HS1 own its front and rear way), the Hammer groups stay", not [x for x in lg if "wide approach" in x]
      and all(g["name"].startswith("Hammer") for g in gr), [g["name"] for g in gr])
lg, gr, tt, stt = footscene(bound=True)
check("H5 a pack bound by own foot (A1.5 in melee with it): the pin gate, no wide approach", not [x for x in lg if "wide approach" in x]
      and all(g["name"].startswith("Hammer") for g in gr), [g["name"] for g in gr])
lg, gr, tt, stt = footscene(skirm=True)
check("H6 missile skirmisher groups (keep_range_m) are not taken", all(g["name"].startswith("Hammer") for g in gr) and not [x for x in lg if "wide approach" in x])
lg, gr, tt, stt = footscene(gname="Claude: attack %s")
check("H7 Claude's own attack groups are not taken", all(g["name"].startswith("Claude") for g in gr) and not [x for x in lg if "wide approach" in x])
lg, gr, tt, stt = footscene(n_own=1)
check("H8 one rider alone: no wide approach (nothing to spread)", not [x for x in lg if "wide approach" in x] and gr[0]["name"].startswith("Hammer"))
lg, gr, tt, stt = footscene(extra=vil(Ring(360.0, 330.0, 200.0)))
check("H9 the foot pack inside a village ring: no wide approach", not [x for x in lg if "wide approach" in x] and all(g["name"].startswith("Hammer") for g in gr))
lg, gr, tt, stt = footscene(extra=vil(Ring(360.0, 1200.0, 300.0)))
check("H10 the foot pack outside the ring (open ground of a village battle): wide approach", any("wide approach 3 riders" in x for x in lg))
CS.CS1_SPREAD_ON = False
lg, gr, tt, stt = footscene()
CS.CS1_SPREAD_ON = True
CS._foot_wide.__doc__ and None
check("H11 the foot pass belongs to the switch: with CS1_SPREAD_ON False the apply hook does not call it (source check)",
      "if CS1_SPREAD_ON:\n            _foot_wide" in open(CS.__file__, encoding="utf-8").read())
lg, gr, tt, stt = footscene(extra={}, n_own=3)
tt.city = object()
gr2 = [{"name": "Hammer %s" % k, "units": [k], "task": "attack", "target": "E1.20", "run": True} for k in ("A1.4", "A1.6", "A1.7")]
CS._foot_wide(tt, stt, gr2, CS._mem(tt, 500), 500)
check("H12 a siege (tac.city set): nothing outside the field branch changes, no wide approach (CS1 does not run in a siege: report in Nachtrag_CS1)",
      all(g["name"].startswith("Hammer") for g in gr2))


print("--- I. bound targets and missile cavalry are left alone (bk1, cmd4f)")
logs_b, hist_b, _t = sim(8, 7, ticks=40, foot_at="E1.3")
wb = wlog(logs_b)
check("I1 an enemy rider already bound in melee with own foot (E1.3) is no part of the wide pack: the pack line names the other six",
      len(wb) == 1 and "E1.3" not in wb[0].split("(pack ")[1].split(")")[0], wb)
logs_b1, hist_b1, _t = sim(8, 1, ticks=40, foot_at="E1.3")
check("I2 a lone bound enemy rider: no wide approach at all, the riders hunt it at once (BK1: help kill it)",
      not wlog(logs_b1) and not wide_names(hist_b1) and any(str(g.get("name")).startswith("CS1 hunt") for g in hist_b1[3][2].values()),
      (wlog(logs_b1), names_at(hist_b1, 3)))
MISS = ("AOR_9_Campanian_Cav", "cav")
logs_m, hist_m, _t = sim(8, 7, ticks=40, own_types={k: MISS for k in ("A1.4", "A1.6", "A1.7")})
wm = wide_names(hist_m)
check("I3 missile cavalry (javelin riders) get no wide slot: their CS1 hunt keeps its keep range",
      not any(n.endswith(("A1.4", "A1.6", "A1.7")) for n in wm) and any(str(g.get("name")).startswith("CS1 hunt A1.") for g in hist_m[3][2].values()),
      sorted(set(wm)))
lg, gr, tt, stt = footscene(own_type=MISS)
check("I4 the foot pass leaves missile cavalry groups alone (Hammer / Hunt groups of javelin riders: CMD4e / CMD8a sorties)",
      all(g["name"].startswith("Hammer") for g in gr) and not [x for x in lg if "wide approach" in x], [g["name"] for g in gr])
lgc, grc, ttc, stc = footscene()
check("I5 shock riders on a free foot pack still get the wide slots (control)", all(g["name"].startswith("CS1 wide") for g in grc))

print("--- F. switch off: one clump as before")
logsf, histf, _tf = sim(8, 7, spread=False)
check("F1 switch off: no wide group, no wide log line", not wlog(logsf) and not any(
    str(g.get("name")).startswith("CS1 wide") for h in histf for g in h[2].values()))
check("F2 switch off: the riders hunt from the first tick (CS1 hunt)", all(
    str(g.get("name")).startswith("CS1 hunt") for g in histf[3][2].values()), names_at(histf, 3))
logsn, histn, _tn = sim(8, 7, own_z=-250.0, ticks=4)
check("F3 pack still beyond CSW_FROM_M (580 m): no wide approach yet, the old hunt", not wlog(logsn), wlog(logsn))

CS.CS1_SPREAD_ON = OLD_SPREAD
print("")
print("cs1_wide_1512: %d checks, %d fails" % (len(done), len(fails)))
raise SystemExit(len(fails) if SWITCH else 0)
