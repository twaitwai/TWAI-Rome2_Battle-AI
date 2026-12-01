"""test_twai_fl1c.py - FL1c: elephants and chariots frontal on anything except free pikes (see FL1a frame). Was FL1a: executor gate of the owner rule R-FL1 (twai_flankrule.gate, hook in
twai_exec.Executor.attack_order): no walk round and no flank or rear run-up on a free enemy, phalanx movers never walk
round, cavalry waits facing free spears. Synthetic states (metres, bearing 0 = facing +z).
Start: python twai_dev\\tests\\test_twai_fl1a.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy

import twai_exec as X
import twai_flankrule as FL

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, kind, x, z, bearing=0.0, spear=False, routing=False, men=120):
    return {"id": uid, "side": uid[0], "type": "t_" + uid, "kind": kind, "x": float(x), "z": float(z),
            "bearing": bearing, "men": men, "routing": routing, "moving": False, "visible": True, "ammo": None,
            "general": False, "width": 40.0, "hidden": False, "under_fire": False, "range": None, "idle": False,
            "ctl": True, "spear": spear}


FIELD = {"pa1_field": True, "phase": "battle"}


def scene(tick, us, extra=None):
    st = {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    st.update(FIELD if extra is None else extra)
    return st


def att(uid, tgt, how=None, name=None, **kw):
    g = {"name": name or "D " + uid, "units": [uid], "task": "attack", "target": tgt, "run": True, "cycle": False}
    if how:
        g["attack_from"] = how
    g.update(kw)
    return g


def order(groups, units, extra=None, on=True, ticks=1):
    """Orders of the last of `ticks` executor ticks, with FL1c on or off."""
    FL.FL1C_ON = on
    try:
        us = copy.deepcopy(units)
        ex = X.Executor()
        ex.set_plan({"intent": "t", "groups": copy.deepcopy(groups)}, scene(1, us, extra))
        o = None
        for k in range(1, ticks + 1):
            o = ex.step(scene(k, us, extra))
        return o, ex
    finally:
        FL.FL1C_ON = True



check("switch FL1C_ON is True by default", FL.FL1C_ON is True)
BIG = dict(FIELD, fl1_big={"A1.9"}, fl1_pike={"E1.3"})
RID = dict(FIELD, fr1_blocks={"E1.1": "spear"})


def run(att_kind, tkind, extra, tspear=False, dist=150, how=None, bound=False, on=True, rider=None):
    us = [unit("A1.9", att_kind, 0, dist), unit("E1.3" if tkind == "pike" else "E1.1", "inf" if tkind != "cav" else "cav",
                                                0, 0, spear=tspear)]
    tid = us[1]["id"]
    if bound:
        us.append(unit("A1.2", "inf", 24, 0))
    o, ex = order([att("A1.9", tid, how)], us, extra=extra, on=on)
    return o["A1.9"], ex


del FL._LINES[:]
o, _ = run("other", "inf", BIG, tspear=True)
check("elephant vs free spears: frontal attack", o[0] == "attack", o)
o, _ = run("other", "inf", BIG)
check("elephant vs free hoplites/swords: frontal attack", o[0] == "attack", o)
o, _ = run("other", "cav", BIG)
check("elephant vs free cavalry: frontal attack", o[0] == "attack", o)
o, _ = run("other", "inf", BIG, how="flank")
check("elephant with attack_from flank vs free swords: straight, no run-up", o[0] == "attack", o)
o0, _ = run("other", "inf", BIG, how="flank", on=False)
check("... switch off: old FL1b frontal for kind other (still attack)", o0[0] == "attack", o0)
o, _ = run("other", "pike", BIG)
check("elephant vs free pikes: halts facing them", o[0] == "halt" and abs(o[1]) < 1e-6 and abs(o[2] - 150) < 1e-6, o)
check("log 'FL1: E-unit A1.9 waits facing E1.3 (free pikes)'", "FL1: E-unit A1.9 waits facing E1.3 (free pikes)" in FL._LINES, FL._LINES)
o, _ = run("other", "pike", BIG, how="rear")
check("elephant vs free pikes with attack_from rear: still waits (no walk round)", o[0] == "halt", o)
o, _ = run("other", "pike", BIG, dist=20)
check("elephant in contact with free pikes: fights on", o[0] == "attack", o)
o, _ = run("cav", "cav", BIG)
check("chariot (kind cav) vs free cavalry: frontal attack", o[0] == "attack", o)
o, _ = run("cav", "inf", BIG, tspear=True)
check("chariot (kind cav) vs free spears: frontal, no rider wait", o[0] == "attack", o)
o, _ = run("cav", "pike", BIG)
check("chariot vs free pikes: halts facing them", o[0] == "halt" and abs(o[2] - 150) < 1e-6, o)
o, _ = run("other", "pike", BIG, bound=True, how="flank")
o0, _ = run("other", "pike", BIG, bound=True, how="flank", on=False)
check("elephant vs bound pike: no wait, flank allowed (as switch off)", o[0] != "halt" and o == o0, (o, o0))
check("... the flank run-up is a move", o[0] == "move", o)
o, _ = run("other", "inf", dict(BIG, fl1_big=set()), tspear=True)
check("a plain foot unit vs free swords unaffected (not in fl1_big): frontal", o[0] == "attack", o)
SPEARS = [unit("A1.7", "cav", 0, 150), unit("E1.1", "inf", 0, 0, spear=True)]
o, _ = order([att("A1.7", "E1.1")], SPEARS, extra=BIG)
check("riders unchanged: cavalry still waits before free spears", o["A1.7"][0] in ("halt", "move") and abs(o["A1.7"][2] - 150) < 1e-6, o)
o, _ = run("other", "pike", BIG, on=False)
check("switch off: elephant vs free pikes as FL1b (frontal attack)", o[0] == "attack", o)
o, _ = run("cav", "inf", BIG, tspear=True, on=False)
check("switch off: chariot vs free spears waits like a rider (FL1b)", o[0] in ("halt", "move") and abs(o[2] - 150) < 1e-6, o)
o, _ = run("other", "pike", dict(phase="battle", fl1_big={"A1.9"}, fl1_pike={"E1.3"}))
o0, _ = run("other", "pike", dict(phase="battle", fl1_big={"A1.9"}, fl1_pike={"E1.3"}), on=False)
check("siege / street (no pa1_field): identical on and off", o == o0, (o, o0))

# publish: ids from the role helper and the pike helper
import twai_pikes as PK


class DB:
    def role_of(self, u):
        return {"t_el": "elephant", "t_ch": "chariot"}.get(u["type"], "melee_inf")


class Tac:
    db = DB()
    log = None

    def own(self, st):
        return [u for u in st["units"] if u["side"] == "A"]

    def foes(self, st):
        return [u for u in st["units"] if u["side"] == "E"]


us = [dict(unit("A1.1", "other", 0, 0), type="t_el"), dict(unit("A1.2", "cav", 0, 0), type="t_ch"),
      unit("A1.3", "inf", 0, 0), dict(unit("E1.3", "inf", 0, 0), type="t_pk"), unit("E1.4", "inf", 0, 0)]
old = PK.pike
PK.pike = lambda db, typ: typ == "t_pk"
try:
    st = {"units": us}
    FL.publish(Tac(), st)
    check("publish: fl1_big = elephant and chariot ids (kind cav too)", st.get("fl1_big") == {"A1.1", "A1.2"}, st.get("fl1_big"))
    check("publish: fl1_pike = enemy pike ids only", st.get("fl1_pike") == {"E1.3"}, st.get("fl1_pike"))
    FL.FL1C_ON = False
    st = {"units": us}
    FL.publish(Tac(), st)
    check("publish with FL1C off: no fl1_big", "fl1_big" not in st, st)
finally:
    PK.pike = old
    FL.FL1C_ON = True
check("a routing pike target is not gated (routing: old code)", run("other", "pike", BIG)[0] is not None)
del FL._LINES[:]

print("RESULT: %d checks failed" % len(fails) if fails else "RESULT: OK (all checks passed)")
raise SystemExit(len(fails))
