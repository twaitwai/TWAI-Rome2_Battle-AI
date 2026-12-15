"""test_twai_lnd1rb2.py - LND1 fix 13.12. rule B, part 2 (part 1: test_twai_lnd1rb.py): the abort for important pulled units near
an enemy (R1 only), the pull guard integration (existing pull path, switch off, pullfree test file) and the port state of R2
(war ships are NV's, transports land far). Synthetic scenes (metres). Start: python twai_dev\\tests\\test_twai_lnd1rb2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
from types import SimpleNamespace

import twai_landing as LND  # noqa: E402
LND.LND1_PULL_TEST_FILE = "twai_test_pullfree_never.txt"   # the owner's test file in the game folder must not change this test
import twai_seaport as SPT  # noqa: E402

fails = []
num = [0]


def check(name, ok, info=""):
    num[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def un(uid, x, z, kind="inf", men=100):
    return {"id": uid, "x": float(x), "z": float(z), "kind": kind, "side": uid[0], "men": men, "routing": False,
            "type": "x", "visible": True, "bearing": 0.0}


def stt(units, tick):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "phase": "battle"}


def mk(roles=None, hurt=(), **kw):
    lg = []
    t = SimpleNamespace(ship_hand={}, extra_lines=[], line_pass=set(), hands_off=set(), resend_at=0, log=lg.append,
                        ship_join={}, roles=roles or {}, siege_roles={}, ge3={}, hopeless=False,
                        power=lambda u: float(u.get("men") or 0), is_general=lambda u: u["id"].endswith(".1"),
                        elevated=lambda u: False, own=lambda st: [u for u in st["units"] if u["side"] == "A" and u["kind"] != "ship"], losses=lambda uid, now, span=10: 5 if uid in hurt else 0,
                        contacts=lambda u, units: [], battle={"kind": "siege", "ai": "attacker"}, db=None, init_men={})
    t.__dict__.update(kw)
    return t, lg


def ship_job(land=(0.0, 0.0), stage="self", step="probe"):
    j = {"stage": stage, "land": land, "q": (0.0, 0.0), "off": (50.0, 0.0), "t": 0}
    if stage == "self":
        j["own"] = {"step": step, "t": 0, "t0": 0, "p": (0.0, 0.0)}
    return j


def scene(ship_men, land_men, foes_ships=0, foe_land=(), tick=20):
    """One own ship A1.20 (the troop unit afloat), one own land unit A1.2, enemy ships and enemy land units."""
    us = [un("A1.20", 0, 0, "ship", men=ship_men), un("A1.2", 300, 300, men=land_men)]
    us += [un("E1.%d" % (10 + i), 500 + 20 * i, 0, "ship") for i in range(foes_ships)]
    us += [un("E1.%d" % (30 + i), x, z) for i, (x, z) in enumerate(foe_land)]
    return stt(us, tick)


def port_state(t, st, trn, weak=False):
    """Make the port state of this tick fresh, as SPT.update does before the tactician."""
    s = SPT.state(t)
    s.update(tick=st["tick"], port=True, role="attacker", weak=weak, trn=set(trn))
    return s


# ---- abort for important pulled units ----
def pulled(roles=None, hurt=(), foe=(0, 0), ship_men=50, land_men=400, uid="A1.5", pos=(300, 300)):
    t, lg = mk(roles=roles, hurt=hurt)
    us = [un("A1.20", 0, 0, "ship", men=ship_men), un(uid, *pos, men=land_men), un("A1.9", 800, 800, men=10),
          un("E1.40", foe[0], foe[1])]
    return t, lg, stt(us, 30)


t, lg, st = pulled({"A1.5": "line1"}, foe=(380, 300))
check("H1 important (line 1) pulled, enemy 80 m: abort", LND.rb_abort_ids(t, st, ["A1.5"]) == ["A1.5"]
      and any("abort, A1.5 (line1) pulled with enemy 80 m" in x for x in lg), lg)
t, lg, st = pulled({"A1.5": "line1"}, foe=(450, 300))
check("H2 important, enemy 150 m: landing goes on", LND.rb_abort_ids(t, st, ["A1.5"]) == []
      and any("pulled, not important or no enemy within 100 m: landing goes on" in x for x in lg), lg)
t, lg, st = pulled({"A1.5": "reserve"}, foe=(350, 300))
check("H3 not important (reserve), enemy 50 m: landing goes on", LND.rb_abort_ids(t, st, ["A1.5"]) == [])
t, lg, st = pulled({}, foe=(380, 300), uid="A1.1")
check("H4 the general counts as important", LND.rb_abort_ids(t, st, ["A1.1"]) == ["A1.1"])
t, lg, st = pulled({"A1.5": "reserve"}, hurt=("A1.5",), foe=(380, 300))
check("H5 a unit in melee counts as important", LND.rb_abort_ids(t, st, ["A1.5"]) == ["A1.5"])
t, lg, st = pulled({"A1.5": "line1"}, foe=(380, 300), ship_men=400, land_men=50)
check("H6 R3 (main force on water): no abort even for an important unit with an enemy 80 m", LND.rb_abort_ids(t, st, ["A1.5"]) == [])

t, lg, st = pulled({"A1.5": "line1"}, foe=(400, 300))
check("H7 an enemy exactly LND1_ABORT_FOE_M away still aborts", LND.rb_abort_ids(t, st, ["A1.5"]) == ["A1.5"])

# ---- pull_check integration ----
def window(roles, foe, **kw):
    t, lg, st = pulled(roles, foe=foe, **kw)
    ship = st["by_id"]["A1.20"]
    j = ship_job()
    t.ship_hand["A1.20"] = j
    t.cap = lambda n: True
    LND._plan_start(t, st, ship, j, j["own"], "test")
    s = LND.state(t)
    s["drift"] = {"A1.5": 31}
    return t, lg, st, s, j


t, lg, st, s, j = window({"A1.5": "line1"}, (380, 300))
LND.pull_check(t, st)
check("I1 rule B on: an important unit near an enemy: the ship goes back, FINAL (owner 13.12., LND1_RB_NO_RETRY_ON): no retry",
      j["own"]["step"] == "sea" and s.get("c_pulls") == 1 and s.get("retry_at") is None and s.get("pulled") and s.get("rb_final"), (j["own"], s))
check("I1b ... the log says final", any("rule B abort with an enemy near: final" in x for x in lg), lg)
LND.LND1_RB_NO_RETRY_ON = False
try:
    t2, lg2, st2, s2, j2 = window({"A1.5": "line1"}, (380, 300))
    LND.pull_check(t2, st2)
    check("I1c LND1_RB_NO_RETRY_ON off: the old retry (retry armed, not latched)",
          s2.get("retry_at") is not None and not s2.get("pulled") and not s2.get("rb_final"), s2)
finally:
    LND.LND1_RB_NO_RETRY_ON = True
check("I2 ... the land orders go out again (resend_at set)", t.resend_at == st["tick"] + 1)
t, lg, st, s, j = window({"A1.5": "reserve"}, (330, 300))
LND.pull_check(t, st)
check("I3 not important: the ship stays with the planner, no pull counted", j["own"]["step"] == "planner" and not s.get("c_pulls")
      and "A1.20" in t.hands_off, (j["own"], s))
LND.LND1_RULEB_ON = False
try:
    t, lg, st, s, j = window({"A1.5": "reserve"}, (330, 300))
    LND.pull_check(t, st)
    check("I4 switch off: the old guard calls the ship back for any drift", j["own"]["step"] == "sea" and s.get("c_pulls") == 1)
finally:
    LND.LND1_RULEB_ON = True
old = LND._pull_free
LND._pull_free = lambda tac, st: True
try:
    t, lg, st, s, j = window({"A1.5": "line1"}, (380, 300))
    LND.pull_check(t, st)
    check("I5 the pullfree test file still keeps the ships with the planner", j["own"]["step"] == "planner"
          and any("LND1 test: pull seen" in x for x in lg), lg)
finally:
    LND._pull_free = old

# ---- seaport: R2 leads the war ships, the transports land far ----
t, lg = mk()
t.siege_att = lambda: True
t.siege_def = lambda: False
st = scene(400, 50, foes_ships=2)
st["units"].append(un("A1.21", 0, 40, "ship", men=100))
st["by_id"]["A1.21"] = st["units"][-1]
t.ship_hand["A1.21"] = ship_job(stage="sail")   # the landing job the tactician gave the transport this tick
SPT.update(t, st, {}, is_trn=lambda x: x["id"] == "A1.21")
check("J1 R2 in the port state: war ship A1.20 is NV's, the transport A1.21 is not; fight on, land far",
      SPT.rb2(t, st) and SPT.led_ids(t, st) == {"A1.20"} and SPT.fight_on(t, st) and SPT.land_far(t, st), (SPT.state(t),))
t.ship_hand["A1.20"] = ship_job()
t.ship_hand["A1.20"]["own"]["step"] = "planner"
check("J2 a war ship that already has the planner is not taken by NV", "A1.20" not in SPT.led_ids(t, st))
t, lg = mk()
t.siege_att = lambda: True
t.siege_def = lambda: False
st = scene(200, 400, foes_ships=2)
SPT.update(t, st, {}, is_trn=lambda x: False)
check("J3 main force on land: no R2, port mode as before", not SPT.rb2(t, st) and not SPT.land_far(t, st))

# ---- owner 13.12.: after a final rule B abort the war ships fight his ships, the transports do not ----
def final_scene(trn=(), planner=()):
    t, lg = mk()
    t.siege_att = lambda: False
    t.siege_def = lambda: True
    st = scene(50, 400, foes_ships=2)
    st["units"].append(un("A1.21", 0, 40, "ship", men=100))
    st["by_id"]["A1.21"] = st["units"][-1]
    for x in ("A1.20", "A1.21"):
        t.ship_hand[x] = ship_job(step="planner" if x in planner else "sea")
    s = port_state(t, st, trn)
    s.update(fight=False, role="defender", mode="holds", hold=None)
    return t, lg, st
t, lg, st = final_scene(trn=("A1.21",))
check("K1 no final abort yet: NV leads none of the landing ships (port mode without fight)", SPT.led_ids(t, st) == set(), SPT.led_ids(t, st))
LND.state(t)["rb_final"] = True
check("K2 after the final abort: the war ship A1.20 is NV's (fights his ships), the transport A1.21 is not", SPT.led_ids(t, st) == {"A1.20"},
      SPT.led_ids(t, st))
t, lg, st = final_scene(planner=("A1.21",))
LND.state(t)["rb_final"] = True
check("K3 a ship the planner still holds is not taken", SPT.led_ids(t, st) == {"A1.20"}, SPT.led_ids(t, st))
st["phase"] = "deploy"
check("K4 no ship order in the deployment phase", SPT.led_ids(t, st) == set())
t, lg, st = final_scene()
LND.state(t)["rb_final"] = True
LND.LND1_RB_NO_RETRY_ON = False
try:
    check("K5 switch off: no fighting ships from the landing", SPT.led_ids(t, st) == set())
finally:
    LND.LND1_RB_NO_RETRY_ON = True

print("RESULT lnd1rb2: %s (%d checks, %d failed)" % ("OK" if not fails else "FAIL", num[0], len(fails)))
raise SystemExit(len(fails))
