"""test_twai_lnd1rb.py - LND1 fix 13.12. rule B for way C (owner 13.12., test 20261212_234828: the game AI planner commands the
whole army, so the pull guard always called the ships back and way C never landed). Switch LND1_RULEB_ON (default ON):
R1 main force on land: hand-over at once (no quiet wait), the guard aborts only for an IMPORTANT pulled unit with an enemy land
unit within LND1_ABORT_FOE_M, bundle wait for ships still sailing; R2 main force on water and the player has ships: the war ships
fight (NV), the transports land far from his ships; R3 main force on water and no player ships: landing priority, no abort;
the army gives up: no new hand-over; switch off or the pullfree test file: the old guard.
Synthetic scenes (metres). Start: python twai_dev\\tests\\test_twai_lnd1rb.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
from types import SimpleNamespace

import twai_landing as LND  # noqa: E402
LND.LND1_PULL_TEST_FILE = "twai_test_pullfree_never.txt"   # the owner's test file in the game folder must not change this test
LND.LND1_EARLY_ON = False   # LND1 fix 13.12.: these checks pin the hand-over at the turn point and the bundle wait (early hand-over: test_twai_lnd1ea.py)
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


# ---- switch and constants ----
check("A0 switch on, owner values", LND.LND1_RULEB_ON and LND.LND1_WATER_SHARE == 0.5 and LND.LND1_ABORT_FOE_M == 100.0
      and LND.LND1_BUNDLE_S == 20)

# ---- R1 main force on land: hand-over at once, no quiet wait ----
t, lg = mk()
st = scene(50, 400, foe_land=[(330, 330)])
u, j = st["by_id"]["A1.20"], ship_job()
check("B1 R1: main force on land, enemy 40 m from our land unit: hand-over goes at once (no quiet wait)",
      LND.rb_mode(t, st)["mode"] == "r1" and LND.rb_gate(t, st, u, j))
check("B2 R1 logged once with the share", sum("rule B: r1" in x for x in lg) == 1 and LND.rb_gate(t, st, u, j)
      and sum("rule B: r1" in x for x in lg) == 1, lg)

# ---- bundle wait ----
t, lg = mk()
st = scene(50, 400)
t.ship_hand["A1.21"] = ship_job(stage="sail")
st["units"].append(un("A1.21", -300, 0, "ship"))
st["by_id"]["A1.21"] = st["units"][-1]
check("C1 a ship still sails to its turn point: the ready ship waits", not LND.rb_gate(t, st, st["by_id"]["A1.20"], ship_job()))
st2 = dict(st, tick=st["tick"] + LND.LND1_BUNDLE_S - 1)
check("C2 ... still waiting 1 s before the limit", not LND.rb_gate(t, st2, st["by_id"]["A1.20"], ship_job()))
st3 = dict(st, tick=st["tick"] + LND.LND1_BUNDLE_S)
check("C3 ... goes after LND1_BUNDLE_S", LND.rb_gate(t, st3, st["by_id"]["A1.20"], ship_job()))
check("C4 the wait is logged once per ship", sum("waits up to" in x for x in lg) == 1, lg)
t, lg = mk()
check("C5 no other ship sailing: no wait", LND.rb_gate(t, scene(50, 400), scene(50, 400)["by_id"]["A1.20"], ship_job()))

# ---- R3 main force on water, the player has no ships ----
t, lg = mk()
st = scene(400, 50)
check("D1 R3: main force on water, no ships of his: priority, hand-over goes", LND.rb_mode(t, st)["mode"] == "r3"
      and LND.rb_gate(t, st, st["by_id"]["A1.20"], ship_job()))

# ---- R2 main force on water, the player has ships ----
t, lg = mk()
st = scene(400, 50, foes_ships=2)
port_state(t, st, trn={"A1.21"})
check("E1 R2: war ship A1.20 is not handed over (NV fights)", LND.rb_mode(t, st)["mode"] == "r2"
      and not LND.rb_gate(t, st, st["by_id"]["A1.20"], ship_job()))
check("E2 R2 log: ship fights, main force on water, player has 2 ships", any("fights: main force on water" in x and "2 ships" in x for x in lg), lg)
st["units"].append(un("A1.21", 0, 40, "ship", men=100))
st["by_id"]["A1.21"] = st["units"][-1]
check("E3 R2: a transport (A1.21) is handed over", LND.rb_gate(t, st, st["by_id"]["A1.21"], ship_job()))
t, lg = mk()
st = scene(400, 50, foes_ships=2)
port_state(t, st, trn=set(), weak=True)
check("E4 R2 off for a weak fleet (port rule: land at once): R3", LND.rb_mode(t, st)["mode"] == "r3")
t, lg = mk()
st = scene(400, 50, foes_ships=2)
check("E5 no port state this tick: R3 (the transports are unknown)", LND.rb_mode(t, st)["mode"] == "r3")

# ---- give up ----
t, lg = mk()
t.hopeless = True
st = scene(50, 400)
check("F1 the army gives up (hopeless): no new hand-over", not LND.rb_gate(t, st, st["by_id"]["A1.20"], ship_job()))

# ---- switch off ----
LND.LND1_RULEB_ON = False
try:
    t, lg = mk()
    t.hopeless = True
    st = scene(400, 50, foes_ships=2)
    check("G1 switch off: mode off, gate always true", LND.rb_mode(t, st)["mode"] == "off"
          and LND.rb_gate(t, st, st["by_id"]["A1.20"], ship_job()))
finally:
    LND.LND1_RULEB_ON = True

print("RESULT lnd1rb: %s (%d checks, %d failed)" % ("OK" if not fails else "FAIL", num[0], len(fails)))
raise SystemExit(len(fails))
