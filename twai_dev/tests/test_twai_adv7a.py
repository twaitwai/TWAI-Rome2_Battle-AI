"""test_twai_adv7a.py - ADV7a: group model for the group-level Claude interface (twai_groups.py), measure only.
Scene armies of the IV3 runner (twai_scene: simulator and commander at level easy, a temp game folder) plus odd armies
(all riders, 2 units): groups and members, freeze per ask, key units, group matchups, tipping, and the proof that the
model changes nothing (same orders with and without compute calls, no tactician attribute but tac._adv7a).
Start: python twai_dev\\tests\\test_twai_adv7a.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_scene as SC   # sets TWAI_GAME to a temp folder before the runtime imports
import twai_exec as X
import twai_general2 as G2
import twai_genfind as GF
import twai_elstrength as ES
import twai_groups as GR

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def run(build, ticks, hook=None):
    """(commander, last state, order lines per tick, logs) after `ticks` simulator ticks."""
    sim, ai_role = build()
    for f in os.listdir(SC.GAME_DIR):
        p = os.path.join(SC.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    SC._write_prebattle(ai_role)
    logs, orders, seq, st = [], [], 1000, None
    GF.new_battle(SC.DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), SC.DB, SC.GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = "easy"
    for i in range(ticks):
        sim.step()
        st = X.parse_state(sim.state_text())
        lines = cmd.tick(st) or []
        if hook:
            hook(cmd.tac, st, i)
        orders.append(list(lines))
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
    return cmd, st, orders, logs


def members(groups):
    return [x for v in groups.values() for x in v]


def all_riders():
    A = [SC.unit("A1.1", "Rom_General", 0, -230), SC.unit("A1.2", "Car_Cav", -120, -200),
         SC.unit("A1.3", "Car_Cav", -60, -200), SC.unit("A1.4", "Gre_Royal_Cav", 60, -200),
         SC.unit("A1.5", "Eas_Horse_Archers", 120, -200)]
    E = [SC.unit("E1.1", "Car_General", 0, 230), SC.unit("E1.2", "Car_Libyan_Spears", -60, 170),
         SC.unit("E1.3", "Car_Infantry", 0, 170), SC.unit("E1.4", "Car_Libyan_Spears", 60, 170),
         SC.unit("E1.5", "Gre_Slingers", 0, 140), SC.unit("E1.6", "Car_Cav", 200, 200)]
    return SC.SceneSim(A + E), "AI attacker"


def two_units():
    A = [SC.unit("A1.1", "Rom_General", 0, -230), SC.unit("A1.2", "Car_Infantry", 0, -200)]
    E = [SC.unit("E1.1", "Car_General", 0, 230), SC.unit("E1.2", "Rom_Hastati", -40, 170),
         SC.unit("E1.3", "Rom_Hastati", 40, 170), SC.unit("E1.4", "3c_Sas_Armoured_Indian_War_Elephants", 0, 300)]
    return SC.SceneSim(A + E), "AI attacker"


def wide():
    A = [SC.unit("A1.1", "Rom_General", 0, -260)] + [
        SC.unit("A1.%d" % (i + 2), "Car_Infantry", x, -200) for i, x in enumerate((-200, -120, -40, 40, 120, 200))]
    E = [SC.unit("E1.1", "Rom_General", 0, 260)] + [
        SC.unit("E1.%d" % (i + 2), "Rom_Hastati", x, 200) for i, x in enumerate((-160, -60, 60, 160))]
    return SC.SceneSim(A + E), "AI attacker"


WATCH = ("board", "roles", "sp", "_cmd1", "_esc_h", "_pkw1", "_cmd4", "_cmd5", "last_groups", "plan", "phase")

print("--- scene 1 (line): groups, members, matchups")
cmd, st, _o, logs = run(SC.scene1, 15)
tac = cmd.tac
before = {k: copy.deepcopy(tac.__dict__.get(k)) for k in WATCH}
keys0 = set(tac.__dict__)
r = GR.compute(tac, st, 1)
own, foe = (r or {}).get("own", {}), (r or {}).get("foe", {})
alive = sorted(u["id"] for u in tac.own(st))
check("1 every living own unit in exactly one group", r is not None and sorted(members(own)) == alive, (alive, own))
check("2 general group, riders split by side, slingers in missiles", "A1.1" in own.get("general", []) and
      own.get("cavalry_left") == ["A1.7"] and own.get("cavalry_right") == ["A1.8"] and own.get("missiles") == ["A1.6"],
      own)
check("3 three line 1 units form wings by sector (fix 01.12.: fewer than 3 = one group line), the start plan escort "
      "joins the general",
      [x for k in ("left_wing", "centre", "right_wing") for x in own.get(k, [])] == ["A1.2", "A1.3", "A1.5"]
      and "line" not in own and tac.sp.get("escort") == "A1.4" and own.get("general") == ["A1.1", "A1.4"], own)
known = sorted(e["id"] for e in tac.foes(st))
check("4 every known enemy in exactly one foe group", sorted(members(foe)) == known, (known, foe))
check("5 his general and riders and missiles", "E1.1" in foe.get("foe_general", []) and foe.get("foe_riders") ==
      ["E1.7"] and "E1.6" in foe.get("foe_missiles", []), foe)
rows = r["matchups"] if r else []
ok = bool(rows) and all(x["grade"] in ES.GRADES and 20 <= x["t_s"] <= 90 and x["first"] in ("he", "we", None)
                        for x in rows)
check("6 matchup rows: grades from twai_elstrength, DD2 time clamped 20 to 90 s", ok, rows)
check("7 cavalry against his riders carries the superiority flag", any(x["own"].startswith("cavalry") and
      x["foe"] == "foe_riders" and "superior" in x for x in rows), rows)
check("8 pure: watched tactician state unchanged, only tac._adv7a added",
      all(before[k] == tac.__dict__.get(k) for k in WATCH) and set(tac.__dict__) - keys0 == {"_adv7a"},
      [k for k in WATCH if before[k] != tac.__dict__.get(k)] + sorted(set(tac.__dict__) - keys0))
check("9 log lines with prefix ADV7a", any(x.startswith("ADV7a: ask 1 groups formed") for x in logs) and
      any(x.startswith("ADV7a: key") for x in logs) and not any("ADV7a error" in x for x in logs),
      [x for x in logs if "ADV7a" in x])
key = dict(r["key"]) if r else {}
check("10 key units: both generals, at most 8", key.get("A1.1") == "general" and key.get("E1.1") == "general" and
      len(r["key"]) <= GR.ADV7A_KEY_MAX, r and r["key"])

print("--- freeze per ask")
r2 = GR.compute(tac, st, 2, keep_plan=True)
check("11 keep_plan: same membership, not re-formed, stored per ask", r2["own"] == own and not r2["formed"] and
      set(tac._adv7a["groups"]) == {1, 2} and tac._adv7a["groups"][1]["own"] == own, r2 and r2["own"])
saved = dict(tac.roles)
tac.roles["A1.5"], tac.roles["A1.3"] = "line2", "reserve"   # the engine moves units: membership stays
st3 = copy.deepcopy(st)
st3["by_id"]["A1.4"]["routing"] = True   # a unit routs: it only leaves
r3 = GR.compute(tac, st3, 3, keep_plan=True)
want = {k: [x for x in v if x != "A1.4"] for k, v in own.items()}
check("12 between asks units only leave (role changes ignored, routed unit gone)", r3["own"] == want and
      not r3["formed"], r3["own"])
r4 = GR.compute(tac, st3, 4, keep_plan=False)
check("13 keep_plan false: re-formed from the current roles", r4["formed"] and r4["own"].get("line2") == ["A1.5"]
      and r4["own"].get("reserve") == ["A1.3"] and r4["own"].get("line") == ["A1.2"], r4["own"])
tac.roles = saved
st5 = copy.deepcopy(st)
st5["by_id"]["A1.6"]["men"] = 0   # the only missile unit dies: its group is empty
GR.compute(tac, st, 5, keep_plan=False)
r5 = GR.compute(tac, st5, 6, keep_plan=True)
check("14 an empty group re-forms the model", r5["formed"] and "missiles" not in r5["own"], r5["own"])

print("--- no behaviour change: the same orders with and without compute at every tick (scene 1, 120 s)")
_c, _s, plain, _l = run(SC.scene1, 120)
cmdt, stt, hooked, lg = run(SC.scene1, 120, hook=lambda t, s, i: GR.compute(t, s, i, keep_plan=i % 7 != 0))
check("15 orders identical over 120 ticks (contact included) with compute at every tick", plain == hooked and
      sum(1 for x in lg if x.startswith("ADV7a: ask")) == 120, sum(1 for a, b in zip(plain, hooked) if a != b))

print("--- scene 2 (pikes): the block stays in centre")
cmd2, st2, _o, _l = run(SC.scene2, 25)
blk = SC.importlib.import_module("twai_pikewall").block_ids(cmd2.tac, st2)
r = GR.compute(cmd2.tac, st2, 1)
check("16 PKW1 block members all in the centre group", bool(blk) and r is not None and
      blk <= set(r["own"].get("centre", [])), (blk, r and r["own"]))

cmdw, stw, _o, _l = run(wide, 15)
tw = cmdw.tac
r = GR.compute(tw, stw, 1)
l1 = sorted((u for u in tw.own(stw) if tw.roles.get(u["id"]) == "line1"), key=lambda u: u["x"])
ow = (r or {}).get("own", {})
check("24 more than ADV7A_LINE_MAX line 1 units: wings by CMD1 sector, leftmost left, rightmost right",
      len(l1) > GR.ADV7A_LINE_MAX and "line" not in ow and l1[0]["id"] in ow.get("left_wing", []) and
      l1[-1]["id"] in ow.get("right_wing", []) and sorted(members(ow)) == sorted(u["id"] for u in tw.own(stw)),
      (tw.roles, ow))

print("--- tipping after contact (the hooked run above)")
tp = (GR.compute(cmdt.tac, stt, 999) or {}).get("tipping", [])
check("25 tipping: at most 3 sectors in contact, a class change first, a time for each, side from the ratio",
      0 < len(tp) <= GR.ADV7A_TIP_MAX and all(x["sector"] in ("left", "centre", "right") and x["t_s"] for x in tp) and
      [x["was"] is None for x in tp] == sorted(x["was"] is None for x in tp) and
      all((x["first"] == "he") == (x["ratio"] > 1.0) for x in tp), tp)

print("--- odd armies")
cmd3, st3, _o, lg3 = run(all_riders, 15)
r = GR.compute(cmd3.tac, st3, 1)
ok = r is not None and sorted(members(r["own"])) == sorted(u["id"] for u in cmd3.tac.own(st3))
check("17 all riders: every unit grouped, no line group, riders split by side", ok and not any(
      k in r["own"] for k in ("line", "left_wing", "centre", "right_wing")) and
      ("cavalry_left" in r["own"] or "cavalry" in r["own"]), r and r["own"])
check("18 all riders: cavalry rows against his missiles (catch) and spears never", any(
      x["foe"] == "foe_missiles" and x["catch"] for x in r["matchups"]) and not any("ADV7a error" in x for x in lg3),
      r and r["matchups"])
cmd4, st4, _o, lg4 = run(two_units, 10)
r = GR.compute(cmd4.tac, st4, 1)
check("19 two units: general and one line group, line meets his sectors",
      r is not None and r["own"] == {"general": ["A1.1"], "line": ["A1.2"]} and
      any(x["own"] == "line" for x in r["matchups"]), r and (r["own"], r["matchups"]))
key = dict(r["key"]) if r else {}
check("20 key units: his elephant named", key.get("E1.4") == "elephant", r and r["key"])

print("--- group matchup")
cmd5, st5, _o, _l = run(SC.scene5, 5)
t5 = cmd5.tac
mil = [u for u in t5.own(st5) if u["type"] == "Car_Citizen_Militia"]
eli = [e for e in t5.foes(st5) if e["type"] == "Car_Elite_Infantry"][:3]
m = GR.matchup(t5, mil, eli)
check("21 militia against elite foot: loses, we break first, ratio under 1", m["grade"] in ES.LOSE and
      m["first"] == "we" and m["ratio"] < 1.0, m)
cav = [u for u in cmd.tac.own(st) if u["id"] == "A1.7"]
spear = [e for e in tac.foes(st) if e["id"] == "E1.3"]
m2 = GR.matchup(tac, cav, spear)
check("22 a rider against foot: the pair is graded, empty side gives None", m2 is not None and
      GR.matchup(tac, [], spear) is None, m2)

print("--- switch and frame")
GR.ADV7A_ON = False
off = GR.compute(tac, st, 9)
GR.ADV7A_ON = True
a0 = tac.anchor
tac.anchor = None
noframe = GR.compute(tac, st, 10)
tac.anchor = a0
check("23 switch off or no frame: None, nothing stored", off is None and noframe is None and
      9 not in tac._adv7a["groups"] and 10 not in tac._adv7a["groups"])

print("RESULT: %s (%d)" % ("OK" if not fails else "FAILED", len(fails)))
raise SystemExit(len(fails))
