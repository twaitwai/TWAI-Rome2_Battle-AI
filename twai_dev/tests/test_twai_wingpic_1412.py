"""test_twai_wingpic_1412.py - REPLY1 fix 15.12. (cavalry leader design, step 2): one wing picture (twai_wingpic.py).
Scene of game test 20261214_224408, right flank: A2.4 and A2.5 against the free enemy riders E1.1 (general) and E1.17,
the left riders 600 m away. Unit values are chosen so that both enemies out-number the two riders (ratio under 1.0)
and the general alone does not (ratio over 1.5). 20 ticks: E1.17 walks in and out of CH1's local radius at the clash
(E1.1), but always reaches the centre of the two riders in time. The rider group alternates "Hammer A2.4" and an F3
group. Before (switch off): CH1 sees a different ratio per tick, may go (local), F3 gangs on E1.1, FE1 hunts him, CS1
counts the riders as hunters. After: the wing is "cover" all 20 ticks, one ratio, CH1 holds, no F3, FE1 or CS1 group.
Start: python twai_dev\\tests\\test_twai_wingpic_1412.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_cavsweep").CS1_PACK_ON = False   # CS1 fix 16.12. pin: the scene tests the wing picture on CH1, F3 and the old sweep with riders that jump between two spots every tick; the pack gathers both wings first (its tests: test_twai_cs1_pack_1512)
import copy
import os

import twai_arb5rider as A5R
import twai_cavhold as CH
import twai_cavsweep as CS
import twai_farfoes as FE
import twai_gangup as GU
import twai_reply as RP
import twai_tactics as T
import twai_wingpic as WP

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails, done = [], []
T.H1_ON = False   # the stub below stands in for tac.h1
T.F3_ON = T.FE1_ON = True
__import__("twai_flankrule").FL1_ON = __import__("twai_flankrule").FL1B_ON = False   # old walk-round scenes, as test_twai_f3
OLD = (CS.CS1_ON, CH.CH1_ON, CH.CH1B_ON, WP.REPLY1_PIC_ON, RP.REPLY1_ON)
CS.CS1_ON = CH.CH1_ON = CH.CH1B_ON = True


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


EQ, GEN = ("Rom_Equites", "cav"), ("Rom_General", "cav")
TYPES = {"A1.1": GEN, "A1.2": ("Rom_Principes_Early_Allied", "inf"), "A1.3": ("Gre_Hoplites", "inf"),
         "A2.4": EQ, "A2.5": EQ, "A1.4": EQ, "A1.6": EQ, "E1.1": GEN, "E1.17": EQ}
MEN = {"A1.1": 75, "A1.2": 150, "A1.3": 150, "A2.4": 60, "A2.5": 60, "A1.4": 100, "A1.6": 100, "E1.1": 55, "E1.17": 100}


def unit(uid, x, z, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN[uid], "routing": False, "moving": False,
         "visible": True, "ammo": None, "general": uid.endswith(".1"), "width": None, "hidden": False,
         "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


class H1:
    def score(self, uid):
        return None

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
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)      # army faces +z, right = +x
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.6": "hammer_left",
               "A2.4": "hammer_right", "A2.5": "hammer_right"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


NEAR, FAR = (250.0, 215.0), (250.0, -120.0)   # E1.17: next to E1.1 (inside the clash radius) or behind the riders


def scene(tick, e17=NEAR, e1=(250.0, 170.0), no_e17=False, over=None, **men):
    pos = {"A1.1": (0, -70), "A1.2": (-60, 0), "A1.3": (60, 0), "A2.4": (250, 0), "A2.5": (270, 10),
           "A1.4": (-350, 0), "A1.6": (-380, 0), "E1.1": e1}
    if not no_e17:
        pos["E1.17"] = e17
    pos.update(over or {})
    us = [unit(k, v[0], v[1], **({"men": men[k]} if k in men else {})) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def mv(name, uid, x, z):
    return {"name": name, "units": [uid], "task": "move", "to": [x, z], "shape": "free",
            "positions": [{"unit": uid, "x": x, "z": z}]}


def att(uid, tgt, name):
    return {"name": name % uid if "%s" in name else name, "units": [uid], "task": "attack", "target": tgt, "run": True,
            "on_target_lost": "nearest"}


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


REC = []
_judge = CH.judge


def judge_rec(ctx, u, g, c, t, key):
    res = _judge(ctx, u, g, c, t, key)
    REC.append((ctx.now, u["id"], str(g.get("name")), res))
    return res


CH.judge = judge_rec


def play(on, ticks=20, t0=400, alt_names=True):
    """The 20 ticks of the scene; returns the per-tick facts."""
    WP.REPLY1_PIC_ON, RP.REPLY1_ON = on, True
    logs, out = [], []
    t = tactician(logs)
    for i in range(ticks):
        tick = t0 + i
        pos = NEAR if i % 2 == 0 else FAR
        st = scene(tick, pos)
        t.tick, t.notes = tick, {}
        foes = t.foes(st)
        rider_name = "Hammer %s" if (i % 4) < 2 else "F3 gang %s"   # the rider group alternates Hammer and F3 group
        # CH1 judges the two riders on E1.1
        del REC[:]
        gs = [att("A2.4", "E1.1", rider_name), att("A2.5", "E1.1", rider_name)]
        CH.apply(t, st, gs, foes)
        ch = {u: (holder(gs, u).get("name"), [r for r in REC if r[1] == u]) for u in ("A2.4", "A2.5")}
        # F3 and FE1 on free hammers (riders not yet attacking E1.1)
        g3 = [att("A2.4", "E1.17", "Hammer %s"), att("A2.5", "E1.17", "Hammer %s")]
        FE.hunt(t, st, g3, foes)
        GU.apply(t, st, g3, foes)
        f3 = {u: holder(g3, u).get("name") for u in ("A2.4", "A2.5")}
        # CS1 on the riders of a hammer waiting group
        gc = [mv("Hammer left waits", "A1.4", -350.0, 0.0), mv("Hammer left waits A1.6", "A1.6", -380.0, 0.0),
              mv("Hammer right waits", "A2.4", 250.0, 0.0), mv("Hammer right waits A2.5", "A2.5", 270.0, 10.0),
              mv("General", "A1.1", 0.0, -70.0), {"name": "Line 1", "units": ["A1.2", "A1.3"], "task": "halt"}]
        CS.apply(t, st, gc, foes)
        cs = {u: holder(gc, u).get("name") for u in ("A2.4", "A2.5")}
        out.append({"tick": tick, "ch": ch, "f3": f3, "cs": cs, "state": WP.state_of(t, st, "right"),
                    "ratio": WP.picture(t, st)["side"]["right"]["ratio"] if WP.picture(t, st) else None})
    return out, logs, t


def ch_ratios(out):
    return [round(r[3][2], 3) for o in out for r in o["ch"]["A2.4"][1]]


def first(out, key, uid="A2.4"):
    return [o[key][uid] for o in out]


# ---------------------------------------------------------------------------------------------------------------------
print("--- 0. hysteresis helper (pure)")
adv = lambda rec, r, now: WP.advance(rec, r, now, 1.0, 1.2, 10.0)   # noqa: E731
rec = adv(None, 0.9, 0)
for n in range(1, 10):
    rec = adv(rec, 1.25, n)
check("hysteresis: first sight 0.95 cover / 1.05 free; 1.1 stays cover; 1.25 stays cover until 10 s of cover, then free",
      adv(None, 0.95, 0)["state"] == "cover" and adv(None, 1.05, 0)["state"] == "free"
      and adv(adv(None, 0.95, 0), 1.1, 30)["state"] == "cover" and rec["state"] == "cover"
      and adv(rec, 1.25, 10)["state"] == "free", rec)
check("free: a ratio under 1.0 goes cover at once; time going backwards (new battle) is first sight again",
      adv({"state": "free", "t0": 0}, 0.99, 5)["state"] == "cover" and adv({"state": "cover", "t0": 50}, 1.3, 3)["state"] == "free")

# ---------------------------------------------------------------------------------------------------------------------
print("--- 1. the scene, switch OFF (before)")
off, logs_off, t_off = play(False)
rat_off = ch_ratios(off)
check("before: CH1's ratio differs between ticks and a local ratio of 1.5 or more lets a rider go",
      len(set(rat_off)) > 1 and any(r[3][0] for o in off for r in o["ch"]["A2.4"][1]), rat_off)
check("before: F3 or FE1 forms a group on E1.1, CS1 counts a wing rider as hunter, no picture exists", any(
      str(n).startswith(("F3 gang", "FE1 hunt")) for o in off for n in o["f3"].values()) and any(
      str(n).startswith("CS1") for o in off for n in o["cs"].values()) and all(o["state"] is None for o in off),
      (first(off, "f3"), first(off, "cs")))

# ---------------------------------------------------------------------------------------------------------------------
print("--- 2. the scene, switch ON (after)")
on, logs_on, t_on = play(True)
rat_on = ch_ratios(on)
check("after: the wing is cover in all 20 ticks", all(o["state"] == "cover" for o in on), [o["state"] for o in on])
check("after: the picture ratio is the same every tick (under 1.0, E1.17 reaches the riders from both places)",
      all(o["ratio"] is not None for o in on) and len({round(o["ratio"], 4) for o in on}) == 1 and on[0]["ratio"] < 1.0, [o["ratio"] for o in on][:4])
check("after: CH1 sees that one ratio in every tick, Hammer and F3 group alike",
      len(rat_on) == 20 and len(set(rat_on)) == 1 and on[0]["ratio"] is not None
      and abs(rat_on[0] - round(on[0]["ratio"], 3)) < 1e-3, rat_on[:6])
check("after: CH1 holds both riders in every tick (local 1.5 or more frees nobody)",
      all(str(o["ch"][u][0]).startswith("CH1 ") and not any(r[3][0] for r in o["ch"][u][1]) for o in on
          for u in ("A2.4", "A2.5")), [(o["tick"], o["ch"]["A2.4"]) for o in on][:3])
check("after: the local ratio at the clash alone would have freed the rider (the old exception is what is dropped)",
      any(r[3][3] >= CH.CH1_LOCAL_R for o in on for r in o["ch"]["A2.4"][1]), [r[3] for o in on for r in o["ch"]["A2.4"][1]][:4])
check("after: no F3 gang, no FE1 hunt and no CS1 hunter on the wing riders", not any(
      str(n).startswith(("F3 gang", "FE1 hunt", "CS1")) for o in on for k in ("f3", "cs") for n in o[k].values()),
      (first(on, "f3"), first(on, "cs")))
check("after: one log line for the state change, not 20", sum(1 for x in logs_on if x.startswith("REPLY1: wing right")) == 1
      and any("REPLY1: wing right cover own A2.4+A2.5 vs E1.1+E1.17 ratio " in x for x in logs_on),
      [x for x in logs_on if "REPLY1: wing" in x])
rec = (t_on.__dict__.get("_ch1") or {}).get("u", {}).get("A2.4") or {}
check("after: ARB5 gets the picture ratio and not the local one (rec arb5r[0] = picture ratio)",
      bool(rec.get("arb5r")) and on[-1]["ratio"] is not None and abs(rec["arb5r"][0] - on[-1]["ratio"]) < 1e-6,
      rec.get("arb5r"))
st = scene(419)
check("ratio_for: the same number for the rider with and without the target E1.1 (one side)",
      abs(WP.ratio_for(t_on, st, "A2.4", "E1.1") - WP.ratio_for(t_on, st, "A2.4", None)) < 1e-9
      and WP.ratio_for(t_on, st, "A2.4", "E1.1") < 1.0)



def f3_only(sw):
    """F3 alone (no FE1 pass before it): the gang names of the two riders over 6 ticks with E1.17 away from E1.1."""
    WP.REPLY1_PIC_ON, RP.REPLY1_ON = sw, True
    t = tactician([])
    names = []
    for i in range(6):
        st = scene(700 + i, FAR)
        t.tick, t.notes = 700 + i, {}
        gs = [att("A2.4", "E1.17", "Hammer %s"), att("A2.5", "E1.17", "Hammer %s")]
        GU.apply(t, st, gs, t.foes(st))
        names += [holder(gs, "A2.4").get("name"), holder(gs, "A2.5").get("name")]
    return names


nm_off, nm_on = f3_only(False), f3_only(True)
check("F3 alone: switch off a gang forms on E1.1 (E1.17 away), switch on none (cover wing)",
      any(str(n).startswith("F3 gang") for n in nm_off) and not any(str(n).startswith("F3 gang") for n in nm_on), (nm_off, nm_on))

# ---------------------------------------------------------------------------------------------------------------------
print("--- 3. other sides, the board veto, the free state")
WP.REPLY1_PIC_ON, RP.REPLY1_ON = True, True
lg = []
t = tactician(lg)
st = scene(500, no_e17=True)
st2 = scene(500, no_e17=True, E1_1=None) if False else st
pic = WP.picture(t, st)
check("left side: two own riders against no free enemy rider is free", pic["side"]["left"]["state"] == "free"
      and pic["side"]["left"]["ratio"] == float("inf"), pic["side"]["left"])
check("right side, E1.1 alone: 1.5 or more and free", pic["side"]["right"]["state"] == "free"
      and pic["side"]["right"]["ratio"] >= 1.5, pic["side"]["right"])
check("CMD2 reads the picture: wing_ok on the right is True while free", RP.wing_ok(t, st, {}, "right") is True)
st = scene(501)
WP.picture(t, st)
check("E1.17 joins: cover; wing_ok says False (the board's cover task) and a lone attack on E1.1 is vetoed",
      RP.wing_ok(t, st, {}, "right") is False and WP.veto(t, st, None, st["by_id"]["E1.1"])
      and WP.cover(t, st, st["by_id"]["A2.4"]))
check("the left riders are no hunters of a cover wing: their side is free", not WP.cover(t, st, st["by_id"]["A1.4"]))
st = scene(502, no_e17=True)
check("E1.17 gone for one tick: still cover (hysteresis), E1.1 stays vetoed", WP.state_of(t, st, "right") == "cover"
      and WP.veto(t, st, None, st["by_id"]["E1.1"]))
for n in range(503, 513):
    WP.picture(t, scene(n, no_e17=True))
check("E1.17 gone for 10 s more: free again", WP.state_of(t, scene(513, no_e17=True), "right") == "free")
t = tactician(lg)
SHIFT = {"A2.4": (100, 0), "A2.5": (115, 10), "E1.1": (120, 170)}   # the wing next to the centre band (x under 40)
st = scene(520, e17=(0.0, 1400.0), over=SHIFT)
pic = WP.picture(t, st)["side"]["right"]
check("a centre enemy rider that cannot reach the riders in 25 s does not count: free, E1.1 alone",
      pic["state"] == "free" and pic["enemy"] == ["E1.1"], pic)
t = tactician(lg)
st = scene(530, e17=(10.0, 40.0), over=SHIFT)
pic = WP.picture(t, st)["side"]["right"]
check("a centre enemy rider that reaches the riders within 25 s counts with the wing: cover, E1.1 + E1.17",
      pic["state"] == "cover" and pic["enemy"] == ["E1.1", "E1.17"], pic)
WP.REPLY1_PIC_ON = False
check("switch off: no picture, no veto, wing_ok falls back to the board code (True without a board)",
      WP.picture(t, scene(521)) is None and not WP.veto(t, scene(521), None, scene(521)["by_id"]["E1.1"])
      and not WP.cover(t, scene(521), scene(521)["by_id"]["A2.4"]) and WP.ratio_for(t, scene(521), "A2.4", "E1.1") is None)
WP.REPLY1_PIC_ON, RP.REPLY1_ON = True, False
check("REPLY1 off: the picture is off too", WP.picture(t, scene(522)) is None)
WP.REPLY1_PIC_ON, RP.REPLY1_ON = True, True
check("broken input never raises", WP.picture(t, {"tick": 1}) is None and WP.read(None, {}, None) is None
      and WP.veto(None, None, None, {}) is False and WP.cover(t, None, None) is False)

# a pair split by the border of the centre band is one wing (A1.4 at the border, A1.6 right of it)
t = tactician([])
st = scene(540, no_e17=True, over={"A2.4": (40, 0), "A2.5": (80, 10), "E1.1": (60, 100)})
pic = WP.picture(t, st)["side"]["right"]
check("a pair split by the band border counts together: both riders in the right wing picture, not cover on one rider",
      sorted(pic["own"]) == ["A2.4", "A2.5"] and pic["state"] == "free", pic)

# ---------------------------------------------------------------------------------------------------------------------
print("--- 4. full step guard (Tactician.step, both switch states)")
bad = []
for sw in (False, True):
    WP.REPLY1_PIC_ON = sw
    lg = []
    t = tactician(lg)
    for i in range(6):
        st = scene(600 + i, NEAR if i % 2 == 0 else FAR)
        t.tick = 600 + i
        try:
            t.observe(st)
            t.step(st)
        except Exception as ex:  # noqa
            bad.append((sw, repr(ex)))
            break
    bad += [(sw, x) for x in lg if "REPLY1" in x and "error" in x]
check("full step 6 ticks, wingpic off and on: no exception, no REPLY1 error line", not bad, bad[:3])

CS.CS1_ON, CH.CH1_ON, CH.CH1B_ON, WP.REPLY1_PIC_ON, RP.REPLY1_ON = OLD
CH.judge = _judge
print("wingpic_1412: %d checks, %d fails" % (len(done), len(fails)))
raise SystemExit(len(fails))
