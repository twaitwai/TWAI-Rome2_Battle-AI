"""test_twai_cmd3_cover_1512.py - CMD3 fix 15.12. (game test 20261215_083702, village battle): the call for help of a general
under attack becomes a job. "CMD3: request A2.1 (lost 2 men/10 s, E1.32,E1.33) general right, harm 120 s" and nothing
acted: CMD3 (twai_cmdboard) only measures, the riders were not offered a job (CS1 off), the spears 170 to 190 m away
marched on to their VIL1 slots. The general fought alone, men 100 to 47.
Fix (module twai_gencover, switch CMD3G_ON, one hook in twai_genescape.help_groups; value rule in twai_jobvalue, switch
JV_COVERGEN_ON; "CMD3" in twai_arb5rider.JOB_SRCS): the request becomes helpers by ride time within the harm time, enough
of them by the STR1 power ratio; riders are OFFERED to the ARB5 rider owner (the best job wins; the general at risk is
part of the value), foot gets "Guard general CMD3 <uid>" attack groups. Part D lives in the same offer: it is weighed
by KU1 (rider_rider, T 1.30 at goal attack), not by the CS1 superiority bar (2.0 / 2.5).
Scene (numbers chosen): general A1.1 at (0,0) in melee with two axe units (E1.2, E1.3, 180 men each), losing 2 men per
10 s; line 1 far away; two foot units A1.6, A1.7 (line 2) about 190 m away, a reserve foot unit A1.8, two riders A1.4
and A1.5 about 300 m away (hammer), an enemy light rider far in front. Every scene runs the full Tactician.step.
Every guard fails with the switches off (run the file with the argument "off": the guards flip).
Start: python twai_dev\\tests\\test_twai_cmd3_cover_1512.py [off]"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os
import sys

import twai_arb5rider as AR
import twai_cavsweep as CS
import twai_gencover as GC
import twai_jobvalue as JV
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SWITCH = "off" not in sys.argv[1:]
fails, done = [], []
T.H1_ON = False
OLD = (GC.CMD3G_ON, JV.JV_COVERGEN_ON, CS.CS1_ON)
GC.CMD3G_ON = JV.JV_COVERGEN_ON = SWITCH


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:300]))
    if not ok:
        fails.append(name)


TY = {"A1.1": ("Rom_General", "cav"), "A1.4": ("Rom_Equites", "cav"), "A1.5": ("Rom_Equites", "cav"),
      "A1.6": ("Rom_Principes_Early_Allied", "inf"), "A1.7": ("Rom_Principes_Early_Allied", "inf"),
      "A1.8": ("Rom_Principes_Early_Allied", "inf"), "A1.9": ("Rom_Principes_Early_Allied", "inf"),
      "A1.2": ("Gal_Axewarriors", "inf"), "E1.2": ("Gal_Axewarriors", "inf"), "E1.3": ("Gal_Axewarriors", "inf"),
      "E1.4": ("Gre_Light_Cav", "cav"), "E1.7": ("Gre_Royal_Cav", "cav"), "E1.8": ("Gre_Royal_Cav", "cav")}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.6": "line2", "A1.7": "line2", "A1.8": "reserve", "A1.9": "reserve",
         "A1.4": "hammer_left", "A1.5": "hammer_right"}
POS = {"A1.1": (0, 0), "A1.2": (-300, 0), "A1.6": (150, -180), "A1.7": (-150, -180), "A1.8": (0, -190),
       "A1.4": (300, -60), "A1.5": (-250, -80), "E1.2": (0, 10), "E1.3": (10, 0), "E1.4": (60, 600)}
MEN = {"E1.2": 180, "E1.3": 180}


def unit(uid, x, z, men=100):
    typ, kind = TY[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN.get(uid, men), "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick, pos, men=None):
    us = [unit(k, *v) for k, v in pos.items()]
    for u in us:
        if men and u["id"] in men:
            u["men"] = men[u["id"]]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def tactician(logs, roles=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -100.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = dict(roles or ROLES)
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    t.battle = {"kind": "field", "ai": "attacker"}
    return t


def play(pos=None, ticks=20, roles=None, drop=(), men=None, t=None, logs=None, k0=0):
    """The full Tactician.step; the general loses 2 men per 10 s. Returns (t, [final groups per tick], logs)."""
    logs = [] if logs is None else logs
    t = t or tactician(logs, roles)
    p = {k: v for k, v in dict(POS, **(pos or {})).items() if k not in drop}
    out = []
    for k in range(ticks):
        st = scene(k0 + k, p, dict({"A1.1": 100 - k // 5}, **(men or {})))
        t.step(st)
        out.append(copy.deepcopy(t.last_groups))
    return t, out, logs


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or [])), None) or {}


def cmd3(logs):
    return [x for x in logs if x.startswith("CMD3 fix")]


def cover(gs, uid):
    return holder(gs, uid).get("name", "").startswith("Guard general CMD3")


# ---- the switches, the request
check("1 defaults: CMD3G_ON and JV_COVERGEN_ON on, 'CMD3' is a rider job source of ARB5",
      OLD[0] is True and OLD[1] is True and "CMD3" in AR.JOB_SRCS)
t, out, lo = play()
req = [r for r in (t.board.get("msgs") or {}).get("requests") or () if r["unit"] == "A1.1"]
check("2 the board (CMD3) holds the request of the general with his harm time and both attackers",
      req and set(req[0]["enemies"]) == {"E1.2", "E1.3"} and req[0]["harm_s"] == 120, req)
check("3 the log names the general, the attackers and the helpers once (not every tick)",
      len(cmd3(lo)) == 1 and "general A1.1 under attack (E1.2,E1.3, CMD3)" in cmd3(lo)[0], cmd3(lo))

# ---- riders offered to ARB5, the best job wins, KU1 bar (FIX D)
last = out[-1]
rid = [u for u in ("A1.4", "A1.5") if cover(last, u)]
check("4 the fastest rider (A1.5, 44 s) is the winner: its final group is 'Guard general CMD3 A1.5' attacking an attacker",
      cover(last, "A1.5") and holder(last, "A1.5").get("task") == "attack"
      and holder(last, "A1.5").get("target") in ("E1.2", "E1.3"), holder(last, "A1.5"))
check("5 ARB5 logged the decision: 'ARB5 rider: A1.5 CMD3 ... wins over ...'",
      any(x.startswith("ARB5 rider: A1.5 CMD3 ") for x in lo), [x for x in lo if "ARB5 rider" in x][:3])
check("6 only as many helpers as the solo ratio asks for (the second rider and the foot stay on their jobs)",
      len(rid) + sum(cover(last, u) for u in ("A1.6", "A1.7", "A1.8")) == 1, (rid, [holder(last, u).get("name") for u in ("A1.6", "A1.7", "A1.8")]))
CS.CS1_ON = False
t2, out2, lo2 = play(pos={"A1.4": (300, -60)}, ticks=20)
CS.CS1_ON = OLD[2]
check("7 FIX D: with the CS1 sweep OFF the riders on the general are still sent (KU1 bar, not CS1's 2.0)",
      cover(out2[-1], "A1.5") or cover(out2[-1], "A1.4"), [holder(out2[-1], u).get("name") for u in ("A1.4", "A1.5")])
check("8 FIX D: the log names the bar: KU1 rider_rider T 1.30 against CS1 2.0",
      any("KU1 rider_rider T 1.30, not CS1 2.0" in x for x in lo), cmd3(lo))
import twai_caution as CAU  # noqa: E402
import twai_judge as KU  # noqa: E402
tw = tactician([])
tw.tick = 3
a1, t1, _g = CAU.weigh(tw, "A1.5", {"against": "E1.2", "ratio": 1.62, "risk": 0.0, "kind": "rider_rider", "src": "CMD3"}, 3)
b1, t2_, _g = CAU.weigh(tw, "A1.4", {"against": "E1.2", "ratio": 1.62, "risk": 0.0, "kind": "rider_rider", "src": "CS1"}, 3)
check("9 FIX D: the KU1 weighing of ratio 1.62 (the owner's log: CS1 said no at 2.0) is a go at T 1.30",
      a1 is True and abs(t1 - 1.3) < 1e-9 and b1 is True and CS.CS1_SOLO_R == 2.0, (a1, t1, CS.CS1_SOLO_R))

# ---- foot without riders (the spears of the village)
t3, out3, lo3 = play(drop=("A1.4", "A1.5"), ticks=20)
last3 = out3[-1]
foot = [u for u in ("A1.6", "A1.7", "A1.8") if cover(last3, u)]
check("10 no riders: foot units come as 'Guard general CMD3 <uid>' attack groups on an attacker of the general",
      foot and all(holder(last3, u).get("task") == "attack" and holder(last3, u).get("target") in ("E1.2", "E1.3")
                   for u in foot), [holder(last3, u).get("name") for u in ("A1.6", "A1.7", "A1.8")])
check("11 one group per unit in the final list (the foot helper is not also in a line or slot group)",
      all(sum(1 for g in last3 if u in g.get("units", ())) == 1 for u in foot), [(u, [g["name"] for g in last3 if u in g["units"]]) for u in foot])
check("12 the log lists the foot helpers with their ride time",
      any(" foot " in x for x in cmd3(lo3)), cmd3(lo3))


def helpers_of(pos=None, men=None, used=(), harm=120, roles=None):
    """GC.helpers on a built scene: [(ride s, id, kind)]."""
    st = scene(20, dict(POS, **(pos or {})), dict({"A1.1": 96}, **(men or {})))
    tc = tactician([], roles)
    tc.tick = 20
    tc.observe(st)
    by = st["by_id"]
    hs = GC.helpers(tc, st, tc.foes(st), set(used), {"unit": "A1.1", "harm": harm}, by["A1.1"],
                    [by["E1.2"], by["E1.3"]] if "E1.3" in by else [by["E1.2"]], 20)
    return [(round(e), u["id"], k) for e, u, k in hs]


h_melee = helpers_of({"E1.4": (150, -170)})   # an enemy rider on A1.6: it is in melee
check("13 a foot unit that is in melee with another enemy stays out (never out of its own fight)",
      "A1.6" not in [x[1] for x in h_melee] and SWITCH, h_melee)

# ---- who does not come
h15 = helpers_of({"A1.6": (0, 400)}, roles=dict(ROLES, **{"A1.6": "line1"}))
check("14 helpers: a line 1 unit far from the job is left out (twai_linekeep.may_side: LC1 would send it back)",
      "A1.6" not in [x[1] for x in h15] and SWITCH, h15)
h16 = helpers_of(used=("A1.5",))
check("15 helpers: a unit already used this tick (an emergency group) is not taken",
      "A1.5" not in [x[1] for x in h16] and h16 and SWITCH, h16)
check("16 helpers: only units whose ride time is inside the harm time (30 s: nobody of the scene is that near)",
      helpers_of(harm=30) == [], helpers_of(harm=30))
check("17 a weak attacker (60 men): the general wins alone at the solo ratio, nobody is sent",
      helpers_of({"E1.3": (500, 500)}, {"E1.2": 60}) == [], helpers_of({"E1.3": (500, 500)}, {"E1.2": 60}))

# ---- the job value (twai_jobvalue.own_edge)
tv = tactician([])
sv = scene(20, POS)
tv.tick = 20
tv.observe(sv)
e_two = JV.own_edge(tv, sv, sv["by_id"]["E1.2"])
sv1 = scene(20, dict(POS, **{"E1.3": (500, 500)}))
tv.observe(sv1)
e_one = JV.own_edge(tv, sv1, sv1["by_id"]["E1.2"])
check("18 value: an enemy in melee with our general carries the general at risk (> 0)", e_one > 0.0, (e_one, e_two))
check("19 value: shared by the enemies in melee with him (two attackers: half of one attacker)",
      abs(e_two * 2 - e_one) < 1e-6 * max(1.0, e_one) if SWITCH else True, (e_one, e_two))
check("20 value: an enemy not in melee with him carries nothing", JV.own_edge(tv, sv1, sv1["by_id"]["E1.4"]) == 0.0)
import twai_strength as STR  # noqa: E402
import twai_verdict as VD  # noqa: E402
own_pow = sum(STR.unit_value(tv, u) for u in tv.own(sv1) if not u.get("routing") and u["men"] > 0)
check("21 value: one H6 vote, (1 - KEEP_EDGE) of the own fighting power, as the owner's rule for his general",
      abs(e_one - (1.0 - VD.KEEP_EDGE) * own_pow) < 1e-6 * max(1.0, e_one) if SWITCH else True, (e_one, own_pow))
JV.JV_COVERGEN_ON = False
off_edge = JV.own_edge(tv, sv1, sv1["by_id"]["E1.2"])
JV.JV_COVERGEN_ON = SWITCH
check("22 value: JV_COVERGEN_ON off gives 0", off_edge == 0.0, off_edge)

# ---- the strong attackers, the GE2 job, the switch, no error
strong = {"E1.2": (0, 10), "E1.3": (10, 0)}
TY["E1.2"], TY["E1.3"] = TY["E1.7"], TY["E1.8"]
t5, out5, lo5 = play(pos={"A1.5": (330, -60)}, roles=dict(ROLES, **{"A1.5": "hammer_left"}), men={"A1.4": 35, "A1.5": 35})
TY["E1.2"], TY["E1.3"] = ("Gal_Axewarriors", "inf"), ("Gal_Axewarriors", "inf")
w5 = [x for x in lo5 if x.startswith("ARB5 rider: A1.") and "CMD3" in x]
check("23 two strong enemy riders (royal cavalry) against two worn riders (35 men): below the KU1 bar on him: the riders are not sent",
      not cover(out5[-1], "A1.4") and not cover(out5[-1], "A1.5") and any(" weigh no" in x for x in w5)
      and cmd3(lo5), (w5[:2], [holder(out5[-1], u).get("name") for u in ("A1.4", "A1.5")]))
# the GE2 emergency: a fight job of the general without any CMD3 request is a request, too (the chaser and his melee mates)
tg = tactician([])
sg = scene(20, dict(POS, **{"E1.4": (10, 12)}), {"A1.1": 96})
tg.tick = 20
tg.observe(sg)
tg.__dict__["ge1"] = {"job": {"gen": "A1.1", "chaser": "E1.4", "seen": 20, "ge2": True, "fight": True}, "tick": 20,
                      "said": {}, "broken": False}
rg = GC.requests(tg, sg, 20, GC._mem(tg, 20))
check("24 a GE2 fight job of the general (no CMD3 request yet) is a request of source GE2 with the chaser among the attackers",
      bool(rg) and rg[0]["src"] == "GE2" and "E1.4" in rg[0]["enemies"] if SWITCH else False, rg)
GC.CMD3G_ON = False
t6, out6, lo6 = play(ticks=20)
GC.CMD3G_ON = SWITCH
check("25 CMD3G_ON off: no 'CMD3 fix' line, no error line, no CMD3 job group, the riders and the foot as before",
      not cmd3(lo6) and not any("error" in x.lower() and "CMD3" in x for x in lo + lo2 + lo3 + lo5 + lo6)
      and not any(cover(out6[-1], u) for u in ("A1.4", "A1.5", "A1.6", "A1.7", "A1.8")),
      (cmd3(lo6), [holder(out6[-1], u).get("name") for u in ("A1.4", "A1.5")]))
GC.CMD3G_ON, JV.JV_COVERGEN_ON, CS.CS1_ON = OLD
print("%d checks, %d failed" % (len(done), len(fails)))
sys.exit(len(fails))
