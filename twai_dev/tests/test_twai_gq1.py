"""test_twai_gq1.py - GQ1: siege attack gate queue (twai_gatequeue.py). One own unit after another through an open
gate, jam detection, waiting units over docked towers/ladders, to another open gate or at a hold point; full step
through SiegeAttack on greek_port_a (owner session 20261201_154115) with the switch on and off.
Start: python twai_dev\\tests\\test_twai_gq1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

import twai_gatequeue as GQ
import twai_paths as P
import twai_siege as SG
import twai_exec as X
import twai_tactics as T

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- A. pure logic (gate W at (0, 0), outside is x < 0)
print("--- A. queue logic with plain dicts")
GW = {"name": "W", "pos": (0.0, 0.0), "outside": (-10.0, 0.0)}
GS = {"name": "S", "pos": (0.0, -200.0), "outside": (-10.0, -200.0)}


def u(uid, x, z):
    return {"id": uid, "x": float(x), "z": float(z)}


def inside(v):
    return v["x"] > 0.0


MELEE = set()


def melee(v):
    return v["id"] in MELEE


def run(q, now, gates, units, rest_ids=None, docked=None, follow=None, no_follow=(), log=None):
    own = {v["id"]: v for v in units}
    rest = [v for v in units if not inside(v) and (rest_ids is None or v["id"] in rest_ids)]
    return q.decide(now, gates, own, rest, inside, melee, docked or {}, follow or {}, no_follow, log)


LA = []
q = GQ.Queue()
us = [u("A1.2", -60, 0), u("A1.3", -80, 5), u("A1.4", -100, -5)]
r = run(q, 10, [GW], us, log=LA.append)
adm = [k for k, v in r.items() if v[0] == "admit"]
check("one gate open, three units outside: exactly one admitted, the nearest (%s), the other two wait" % adm,
      adm == ["A1.2"] and r.get("A1.3") == ("wait", "W") and r.get("A1.4") == ("wait", "W"), r)
us[0].update(x=-20.0)
r = run(q, 12, [GW], us, log=LA.append)
check("next tick, head in the throat and moving: still one admitted (the head keeps its order)",
      [k for k, v in r.items() if v[0] == "admit"] == ["A1.2"], r)
us[0].update(x=40.0)
r = run(q, 14, [GW], us, log=LA.append)
check("head passed (inside, out of the throat): the next one is admitted (%s)" % (r.get("A1.3"),),
      r.get("A1.3") == ("admit", "W") and r.get("A1.4") == ("wait", "W"), r)
check("log: GQ1 passed / admitted", any("GQ1: A1.2 passed W" in s for s in LA) and any("GQ1: A1.3 admitted" in s for s in LA), LA)
us[1].update(x=-5.0, z=0.0)
for t in range(15, 15 + GQ.GQ_STALL_S + 2):
    r = run(q, t, [GW], us, log=LA.append)
check("head in the throat without %.0f m in %d s: gate jammed" % (GQ.GQ_PROGRESS_M, GQ.GQ_STALL_S),
      bool(q.gates["W"].get("jam")) and any("GQ1: W jammed" in s for s in LA), q.gates)
check("... no admission while jammed (A1.4 waits)", r.get("A1.4") == ("wait", "W") and r.get("A1.3") == ("admit", "W"), r)
us.pop(1)    # the head in the gate is destroyed
r = run(q, 30, [GW], us, log=LA.append)
check("jam clears when the head is gone: A1.4 admitted", r.get("A1.4") == ("admit", "W") and not q.gates["W"].get("jam"), r)
check("log: jam cleared, feeding resumes", any("jam cleared" in s for s in LA), LA[-3:])

q2, LM = GQ.Queue(), []
us2 = [u("A1.2", -10, 0), u("A1.3", -60, 0)]
run(q2, 10, [GW], us2, log=LM.append)
MELEE.add("A1.2")
run(q2, 11, [GW], us2, log=LM.append)
check("head in melee in the throat: gate jammed at once", bool(q2.gates["W"].get("jam")) and "in melee" in " ".join(LM), LM)
us2[0].update(x=-60.0, z=30.0)
MELEE.discard("A1.2")
r = run(q2, 12, [GW], us2, log=LM.append)
check("jam clears when the head left the throat; the next one is admitted",
      not q2.gates["W"].get("jam") and any(v[0] == "admit" for v in r.values()), (q2.gates, r))

q3 = GQ.Queue()
us3 = [u("A1.2", -50, 0), u("A1.3", -70, 0), u("A1.4", -90, 0), u("A1.5", -95, 0), u("A1.6", -120, 0), u("A1.7", -130, 0)]
DK = {21: {"to": (-5.0, 60.0)}}
r = run(q3, 10, [GW], us3, docked=DK, follow={"A1.7": {"k": 21}}, no_follow={"A1.6"})
climb = sorted(k for k, v in r.items() if v[0] == "climb")
check("docked tower and a gate open: waiting units go over the tower, max %d with the old follower (%s)" % (GQ.GQ_TOWER_UNITS, climb),
      len(climb) == GQ.GQ_TOWER_UNITS - 1 and "A1.2" not in climb, r)
check("... a follower gets no GQ decision, a no_follow unit does not climb", "A1.7" not in r and r.get("A1.6") == ("wait", "W"), r)
fol = {"A1.%d" % i: {"k": 21} for i in range(30, 30 + GQ.GQ_TOWER_UNITS)}
q3.tower_sent[21] = GQ.GQ_TOWER_TOTAL
r = run(q3, 11, [GW], us3, docked=DK, follow={})
r2 = run(GQ.Queue(), 11, [GW], us3, docked=DK, follow=fol)
check("no more climbers at the tower total cap GQ_TOWER_TOTAL %d or with %d followers on the way" % (GQ.GQ_TOWER_TOTAL, GQ.GQ_TOWER_UNITS),
      not any(v[0] == "climb" for v in list(r.values()) + list(r2.values())), (r, r2))

q4 = GQ.Queue()
us4 = [u("A1.2", -5, 0), u("A1.3", -60, -150), u("A1.4", -60, 10)]
for t in range(10, 10 + GQ.GQ_STALL_S + 2):
    r = run(q4, t, [GW, GS], us4)
check("two gates, W jammed: one waiting unit admitted to the other open gate S (%s)" % r,
      q4.gates["W"].get("jam") and list(r.values()).count(("admit", "S")) == 1, (q4.gates, r))

q5 = GQ.Queue()
us5 = [u("A1.9", 8, 0), u("A1.2", -70, 0), u("A1.3", -90, 0)]
r = run(q5, 10, [GW], us5)
check("own unit inside next to the gate (holder) does not block: the nearest outside unit is admitted",
      r.get("A1.2") == ("admit", "W"), r)
us5b = [u("A1.2", -10, 0), u("A1.3", -15, 3), u("A1.4", -80, 0), u("A1.5", -60, 40)]
q6 = GQ.Queue()
run(q6, 10, [GW], us5b)
MELEE.update({"A1.3", "A1.5"})
r = run(q6, 11, [GW], us5b)
check("behind the head in the throat, even in contact: pulled back (wait); in melee outside the throat: old orders",
      r.get("A1.3") == ("wait", "W") and "A1.5" not in r, r)
MELEE.clear()
# Fix 01.12.: contact only with enemies inside the city (his phalanx behind the gate, CONTACT 25 x 1.4 = 35 m reach) is
# no "melee outside": the head out of the throat keeps its place and a waiting unit is not exempt from the queue
q8, L8 = GQ.Queue(), []
us8 = [u("A1.2", -28, 0), u("A1.3", -40, 5)]
run(q8, 10, [GW], us8)
r = q8.decide(11, [GW], {v["id"]: v for v in us8}, us8, inside, lambda v: True, {}, {}, (), L8.append, melee_out=lambda v: False)
check("contact only with enemies inside the city: head 28 m out keeps its place, the next one still waits",
      r.get("A1.2") == ("admit", "W") and r.get("A1.3") == ("wait", "W") and not any("did not reach" in s for s in L8), (r, L8))
q7, L7 = GQ.Queue(), []
us7 = [u("A1.2", -100, 0), u("A1.3", -110, 0)]
run(q7, 10, [GW], us7, log=L7.append)
r = run(q7, 10 + GQ.GQ_HEAD_MAX_S, [GW], us7, log=L7.append)
check("head that does not reach the throat in %d s gives its place up" % GQ.GQ_HEAD_MAX_S,
      r.get("A1.3") == ("admit", "W") and any("did not reach" in s for s in L7), (r, L7))
run(q7, 200, [GS], us7)
check("a gate that closes again drops its queue state", "W" not in q7.gates, q7.gates)
hp = GQ.hold_point(GW, (-300.0, 0.0))
check("hold point %s: %.0f m outside the gate, out of the throat" % (hp, GQ.GQ_HOLD_M),
      abs(hp[0] + GQ.GQ_HOLD_M) < 0.1 and abs(hp[1]) < 0.1 and GQ.GQ_HOLD_M > GQ.GQ_THROAT_M, hp)

# ---------------------------------------------------------------- B. full step through SiegeAttack (greek_port_a)
GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json")) if os.path.exists(p)), None)
if not os.path.isdir(KARTEN) or not UNITS:
    print("SKIP  part B (no twai_karten in %s or no twai_units.json)" % KARTEN)
else:
    print("--- B. full step: West gate broken, eight foot units outside (owner session 20261201_154115)")
    import twai_stadt as S
    DB = T.UnitDB(UNITS)
    CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
    city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")

    def un(uid, typ, x, z, men=150, width=20.0, alt=2.4, kind="inf"):
        t = typ.lower()
        return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
                "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
                "ammo": None, "range": 0, "width": width, "idle": False, "alt": alt, "bearing": 0.0,
                "general": uid == "A1.1", "spear": any(w in t for w in X.SPEAR_WORDS)}

    def sto(units, tick, gate_h=0.0):
        st = {"tick": tick, "phase": "battle", "units": [dict(v) for v in units], "buildings": {65: {"health": gate_h, "owner": 1.0}},
              "vehicles": {}, "caps": set(CAPS)}
        st["by_id"] = {v["id"]: v for v in st["units"]}
        return st

    SPEAR = "Rom_Hastati"
    ATT = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
    arm = [un("A1.1", "Rom_General", -423, 338, 48, kind="cav"), un("A1.6", SPEAR, -359, 128, 144, 9.0)]
    arm += [un("A1.%d" % i, SPEAR, -410 - 3 * (i - 7), 278 - 30 * (i - 7), 144, 30.0) for i in range(7, 14)]
    foe = [un("E1.1", "Rom_General", 136, 37, 60, kind="cav"), un("E1.2", SPEAR, 140, 60, 150, 30.0)]
    foot_out = {v["id"] for v in arm if v["id"] != "A1.1"}
    wdock = SG.walk_point(city, -160.0, 46.0)

    def fresh(logs, follow=None, docked=None):
        t = T.Tactician(DB, log=logs.append)
        t.battle, t.city, t.city_ok, t.place_fn = ATT, city, True, city.place_of
        t.step(sto(arm + foe, 1))
        s = t.siege_attack
        s.phase, s.phase_t = "city", 300
        s.docked = docked or {}
        s.follow = follow or {}
        return s

    def gate_bound(gs):
        out = []
        for g in gs:
            if g["name"].startswith(("GQ wait", "Follow", "Carrier", "Crew", "Stage")):
                continue
            out += [x for x in g["units"] if x in foot_out]
        return out

    LB = []
    sb = fresh(LB)
    gs = sb.step(sto(arm + foe, 301), foe, set())
    gs2 = sb.step(sto(arm + foe, 302), foe, set())
    nb = len(sb.open_gates)
    check("switch on: at most one outside foot unit per open gate gets a gate-bound order (%s, %d open)" % (
        gate_bound(gs), nb), 1 <= len(gate_bound(gs)) <= nb and len(gate_bound(gs2)) <= nb, [g["name"] for g in gs])
    check("... the others wait in a line out of the throat (GQ wait), log GQ1",
          any(g["name"].startswith("GQ wait") and len(g["units"]) >= 5 for g in gs) and any(s.startswith("GQ1:") for s in LB),
          [s for s in LB if "GQ1" in s][:3])
    LC = []
    DKB = {21: {"pos": (-144.0, 68.0), "to": wdock, "since": 290, "by": "A1.5", "sent": 2 * SG.ATT_FOLLOW_UNITS}}
    sc = fresh(LC, follow={"A1.13": {"k": 21, "to": wdock, "since": 300}}, docked=DKB)
    gs = sc.step(sto(arm + foe, 301), foe, set())
    fol = sorted(x for g in gs if g["name"].startswith("Follow") for x in g["units"])
    check("switch on, tower docked at wall piece 21 (old quota used up): waiting units go up over it (%s)" % fol,
          len(fol) >= 2 and "A1.13" in fol and any("sent over the docked equipment at wall piece 21" in s for s in LC), LC[-4:])
    SG.ATT_GATE_QUEUE = False
    keep = GQ.step
    GQ.step = None   # never called with the switch off
    LD = []
    sd = fresh(LD, follow={"A1.13": {"k": 21, "to": wdock, "since": 300}}, docked=dict(DKB))
    try:
        gs = sd.step(sto(arm + foe, 301), foe, set())
        err = None
    except TypeError as e:
        err = e
    check("switch off: GQ not called, old orders: several outside units gate-bound (%s)" % (err or len(gate_bound(gs))),
          err is None and len(gate_bound(gs)) > nb and not any(g["name"].startswith("GQ") for g in gs), err)
    check("... and the far follower is dropped when the gate opens (old Z13v rule)", "A1.13" not in sd.follow, sd.follow)
    GQ.step = keep
    SG.ATT_GATE_QUEUE = True

    # ------------------------------------------------------------ C. GQ1b: riders and the general (session 20261201_182202)
    print("--- C. GQ1b: riders and the general only through a free gate, one at a time")
    import twai_siegecav as SCV
    SCV_OLD, SCV.SCV1_ON = SCV.SCV1_ON, False   # SCV1 on: no enemy inside is pinned, so no rider is admitted (2 of 11 checks red, "gate free ... one rider admitted")
    RID = [un("A1.20", "Rom_Equites", -300, 150, 80, kind="cav"), un("A1.21", "Rom_Equites", -320, 170, 80, kind="cav")]
    INF = [un("A1.6", SPEAR, -46, 124, 144, 9.0)]          # the foot is inside already: no foot waits at the gate
    arm2 = [arm[0]] + INF + RID
    WG = {g["name"]: g for g in city.gates}["West gate"]

    def fresh2(logs):
        t = T.Tactician(DB, log=logs.append)
        t.battle, t.city, t.city_ok, t.place_fn = ATT, city, True, city.place_of
        t.step(sto(arm2 + foe, 1))
        s2 = t.siege_attack
        s2.phase, s2.phase_t = "city", 300
        s2.docked, s2.follow = {}, {}
        return s2

    def why_of(gs, uid):
        return [g for g in gs if uid in g["units"]]

    def inward(gs, uid):
        """A gate-bound order: a street-net or 'follows the foot' cavalry order, or the general's gate point."""
        return any(g["name"].startswith(("Cavalry", "Street", "SN", "Route", "Lurk")) and "to" in g and city.is_inside(
            *g["to"]) is True for g in why_of(gs, uid))

    LE = []
    se = fresh2(LE)
    se.step(sto(arm2 + foe, 301), foe, set())
    q = se._gq1
    HEAD = [un("A1.9", SPEAR, -110, 110, 144, 9.0)]       # the jammed head stands in the throat
    q.gates["West gate"] = {"head": "A1.9", "since": 290, "p0": (-110.0, 110.0), "t0": 290, "jam": 299}
    gs = se.step(sto(arm2 + HEAD + foe, 302), foe, set())
    check("gate jammed: no rider gets a gate-bound order (%s)" % [(g["name"], g.get("to")) for g in gs if g["units"][0] in
          ("A1.20", "A1.21")], not inward(gs, "A1.20") and not inward(gs, "A1.21")
          and all(why_of(gs, x) and why_of(gs, x)[0]["name"].startswith("Cavalry") for x in ("A1.20", "A1.21")), gs[-4:])
    gen = why_of(gs, "A1.1")
    check("gate jammed: the general stays behind the staging line (not at the gate)",
          gen and math.dist(gen[0]["to"], WG.get("outside") or WG["pos"]) > 60.0, gen)
    q.gates["West gate"] = {"head": "A1.9", "since": 290, "p0": (-110.0, 110.0), "t0": 302}
    gs = se.step(sto(arm2 + HEAD + foe, 303), foe, set())
    check("throat held by another unit (not jammed): still no rider and no general to the gate",
          not inward(gs, "A1.20") and not inward(gs, "A1.21") and why_of(gs, "A1.1")
          and math.dist(why_of(gs, "A1.1")[0]["to"], WG["pos"]) > 60.0, gs[-4:])
    # directive path: Claude sends a waiting rider at an enemy inside the city
    se.tac.directives = {"A1.20": ({"unit": "A1.20", "action": "attack", "target": "E1.2"}, 400, 300)}
    w1 = se.crew_busy("A1.20")
    se.tac.directives = {"A1.20": ({"unit": "A1.20", "action": "move", "x": -400.0, "z": 150.0}, 400, 300)}
    w2 = se.crew_busy("A1.20")
    check("directive into the city for a waiting rider is refused (%s), one to a point outside is not" % w1,
          w1 and "waits outside" in w1 and w2 is None, (w1, w2))
    q.gates["West gate"] = {}
    LE[:] = []
    gs = se.step(sto(arm2 + foe, 304), foe, set())
    adm = [x for x in ("A1.20", "A1.21") if q.gates.get("West gate", {}).get("head") == x]
    check("gate free, no foot waiting: exactly one rider admitted as the gate's head (%s), log GQ1 (cavalry) admitted" % adm,
          len(adm) == 1 and any("(cavalry) admitted to West gate" in x for x in LE), [x for x in LE if "GQ1" in x])
    other = "A1.21" if adm == ["A1.20"] else "A1.20"
    check("... the other rider keeps its outside slot (%s)" % [g["name"] for g in why_of(gs, other)],
          not inward(gs, other) and why_of(gs, other) and why_of(gs, other)[0]["name"].startswith("Cavalry"), why_of(gs, other))
    gen = why_of(gs, "A1.1")
    check("gate free: the general follows to the hold point out of the throat (%s)" % (gen and gen[0].get("to")),
          gen and GQ.GQ_THROAT_M < math.dist(gen[0]["to"], WG["pos"]) <= GQ.GQ_HOLD_M + 1.0, gen)
    hd = adm[0] if adm else "A1.20"
    se.tac.directives = {x: ({"unit": x, "action": "attack", "target": "E1.2"}, 400, 300) for x in (hd, other)}
    w3, w4 = se.crew_busy(hd), se.crew_busy(other)
    check("the admitted rider's directive into the city is not refused (it is the head); the other rider's is, while "
          "the head is in the throat (%s)" % w4, w3 is None and w4 and "held by %s" % hd in w4, (w3, w4))
    se.tac.directives = {}
    DK = {21: {"pos": (-144.0, 68.0), "to": wdock, "since": 290, "by": "A1.5", "sent": 0}}
    se.docked = DK
    gs = se.step(sto(arm2 + foe, 305), foe, set())
    check("riders never climb: no rider is sent over the docked tower", not any(x in se.follow for x in ("A1.20", "A1.21"))
          and not any(g["name"].startswith("Follow") and set(g["units"]) & {"A1.20", "A1.21"} for g in gs), se.follow)
    melee_foe = un("E1.9", SPEAR, -300, 155, 120, 20.0)
    q.gates["West gate"] = {"head": "A1.9", "since": 300, "p0": (-110.0, 110.0), "t0": 300, "jam": 301}
    gs = se.step(sto(arm2 + HEAD + foe + [melee_foe], 306), foe + [melee_foe], set())
    check("a rider in melee with an enemy outside keeps fighting it (sally fight or task keep, NR1), no gate order",
          any((g["task"] == "keep" or g.get("target") == "E1.9") and "A1.20" in g["units"] for g in gs)
          and not inward(gs, "A1.20"), why_of(gs, "A1.20"))
    SG.ATT_GATE_QUEUE = False
    LF = []
    sf = fresh2(LF)
    sf.step(sto(arm2 + foe, 301), foe, set())
    gs = sf.step(sto(arm2 + foe, 302), foe, set())
    check("switch off: both riders get the old gate-bound orders and the general the gate's outside point",
          inward(gs, "A1.20") and inward(gs, "A1.21") and why_of(gs, "A1.1")
          and math.dist(why_of(gs, "A1.1")[0]["to"], WG.get("outside") or WG["pos"]) < 1.0, gs[-4:])
    SG.ATT_GATE_QUEUE = True
    SCV.SCV1_ON = SCV_OLD

if fails:
    print("RESULT gq1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(1)
print("RESULT gq1: OK (0 errors)")
