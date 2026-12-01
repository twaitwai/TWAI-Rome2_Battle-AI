"""test_twai_adv3.py - ADV3: engine refusals reach Claude's next briefing once; LH1-held units are not offered as idle
or free (twai_advtell.py). Scene of test_twai_lh1b.py: sword line A1.2..A1.5 (z 0), enemy line at z 70, a free enemy
E1.6 far out on the right wing, so LH1 closes the line. Full Tactician.step and Tactician.briefing.
Start: python twai_dev\\tests\\test_twai_adv3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_grouporder as _GO   # ADV7b/c/p: this test checks the per-unit Claude interface
_GO.ADV7_ON = False
import os

import twai_advtell as ADV
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
CAV, GEN, SWORD, PIKE = "Gal_Medium_Cav", "Rom_General", "Gal_Shortswordsmen", "Gre_Bronze_Shield_Pike"
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1",
         "A1.6": "hammer_right"}


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=40.0):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": width, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick):
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", SWORD, -120, 0), unit("A1.3", SWORD, -40, 0),
          unit("A1.4", SWORD, 40, 0), unit("A1.5", SWORD, 120, 0), unit("A1.6", CAV, 220, -20),
          unit("E1.2", PIKE, -120, 70), unit("E1.3", PIKE, -40, 70), unit("E1.4", PIKE, 40, 70),
          unit("E1.5", PIKE, 120, 70), unit("E1.6", PIKE, 320, 80)]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, st):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = "engage", 0, {"intent": "x", "posture": "attack"}, dict(ROLES)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def refused(text):
    return [x for x in text.split("\n") if x.startswith("ENGINE REFUSED")]


def run(on):
    """Claude's directive A1.2 -> E1.6 (beside its lane) is refused by LH1b; three briefings, a re-issue, warns."""
    ADV.ADV3_ON = on
    try:
        logs, r = [], {}
        st = scene(10)
        t = tactician(logs, st)
        t.step(st)
        t.directives["A1.2"] = ({"unit": "A1.2", "action": "attack", "target": "E1.6"}, 400, 10)
        for k in (11, 12):
            st = scene(k)
            t.step(st)
        r["lh1b"] = any(x.startswith("LH1b: A1.2 directive attack E1.6 refused") for x in logs)
        r["b1"] = refused(t.briefing(st, ["Review"], None, None, full=False))
        st = scene(13)
        t.step(st)
        r["b1x"] = refused(t.briefing(st, ["Review"], None, None, full=False))   # the call of b1 failed: no answer
        ADV.after_plan(t, {"intent": "x", "directives": []}, [])   # a valid answer to that briefing
        st = scene(14)
        t.step(st)
        r["b2"] = refused(t.briefing(st, ["Review"], None, None, full=False))
        ADV.after_plan(t, {"directives": [{"unit": "A1.2", "action": "attack", "target": "E1.6"}]},
                       ["Directive refused: A1.3 cannot catch E1.6 (too fast); it keeps its place in the line.",
                        "task A1.4 on E1.6 refused: cavalry outnumbered", "Role discarded: x"])
        st = scene(15)
        t.step(st)
        r["b3"] = refused(t.briefing(st, ["Review"], None, None, full=False))
        ADV.after_plan(t, {"intent": "x"}, [])   # answered
        st = scene(16)
        t.step(st)
        r["b4"] = refused(t.briefing(st, ["Review"], None, None, full=False))
        # (b) A1.3: line member, idle for long, its pairing gone
        r["held3"], r["held6"] = ADV.held(t, "A1.3", 16), ADV.held(t, "A1.6", 16)
        t.idle_since.pop("A1.4", None)
        r["line4"] = t.unit_line(st["by_id"]["A1.4"])
        t.idle_since["A1.3"] = 16 - 100
        t.assign.pop("A1.3", None)
        t.idle_asked.pop("A1.3", None)
        t.ask_reasons = []
        t.handle_idle(st, t.foes(st))
        r["idle_ask"] = [x for x in t.ask_reasons if x.startswith("idle: A1.3")]
        r["line3"] = t.unit_line(st["by_id"]["A1.3"])
        # free nearby: A1.2 outnumbered; A1.3 (80 m) is the only non-general own unit within 150 m
        two = [st["by_id"]["E1.2"], st["by_id"]["E1.3"]]
        t.contacts = lambda u, foes: two if u["id"] == "A1.2" else []
        t.outnum_asked, t.outnum_last, t.ask_reasons = {}, -9999, []
        t.observe_idle(st)
        r["outnum"] = [x for x in t.ask_reasons if x.startswith("Outnumbered: A1.2")]
        r["outnum_last"] = t.outnum_last
        r["t"], r["st"] = t, st
        return r
    finally:
        ADV.ADV3_ON = True


print("--- 1. switch on: the LH1b refusal reaches the next briefing exactly once")
r = run(True)
check("1a: LH1b refused Claude's directive A1.2 attack E1.6 (closed line)", r["lh1b"])
check("1b: briefing 1 has one ENGINE REFUSED line for A1.2 attack E1.6 with LH1's reason",
      len(r["b1"]) == 1 and r["b1"][0].startswith("ENGINE REFUSED: A1.2 attack E1.6 (line closed: LH1 keeps the line, "
                                                  "free enemy E1.6)"), r["b1"])
check("1c: the line tells Claude not to repeat it", r["b1"] and r["b1"][0].endswith(ADV.TAIL), r["b1"])
check("1i: no answer to briefing 1 (failed call): the next briefing shows the refusal again",
      r["b1x"] == r["b1"] and len(r["b1x"]) == 1, r["b1x"])
check("1d: briefing 2 (still refused each tick) has no ENGINE REFUSED line", r["b2"] == [], r["b2"])
check("1e: a new plan re-issues A1.2's directive: briefing 3 tells it again",
      any(x.startswith("ENGINE REFUSED: A1.2 attack E1.6") for x in r["b3"]), r["b3"])
check("1f: the set_plan note 'Directive refused: A1.3 cannot catch' is in briefing 3",
      any(x.startswith("ENGINE REFUSED: A1.3 cannot catch E1.6") for x in r["b3"]), r["b3"])
check("1g: PT1 intake refusal and other notes are not taken (PT1 tells them as WARNING lines)",
      not any("A1.4" in x or "Role" in x for x in r["b3"]), r["b3"])
check("1h: briefing 4 has no ENGINE REFUSED line (all told once)", r["b4"] == [], r["b4"])

print("--- 2. switch on: an LH1-held unit is not offered as idle or free")
check("2a: A1.3 is held (closed line member), the rider A1.6 is not", r["held3"] and not r["held6"],
      (r["held3"], r["held6"]))
check("2b: no 'idle: A1.3' ask for the held unit", r["idle_ask"] == [], r["idle_ask"])
check("2c: idle A1.3's unit line says 'IDLE for' and 'held in the closed line (LH1), not free for directives'",
      ADV.HELD_TEXT in r["line3"] and "IDLE for" in r["line3"], r["line3"])
check("2f: a held member that is not idle (A1.4) gets no held text", ADV.HELD_TEXT not in r["line4"], r["line4"])
check("2d: no 'Outnumbered ... free nearby: A1.3' ask (the only free unit is held)", r["outnum"] == [], r["outnum"])
check("2e: the outnumbered gap was not spent (outnum_last untouched)", r["outnum_last"] == -9999, r["outnum_last"])

print("--- 3. switch off: the old texts")
r0 = run(False)
check("3a: LH1b still refuses (unchanged)", r0["lh1b"])
check("3b: no ENGINE REFUSED line in any briefing", not (r0["b1"] or r0["b2"] or r0["b3"] or r0["b4"]),
      (r0["b1"], r0["b3"]))
check("3c: the idle ask for A1.3 is made", len(r0["idle_ask"]) == 1, r0["idle_ask"])
check("3d: A1.3's unit line says 'IDLE for'", "IDLE for" in r0["line3"] and ADV.HELD_TEXT not in r0["line3"],
      r0["line3"])
check("3e: the outnumbered ask offers A1.3 as free nearby", len(r0["outnum"]) == 1 and "free nearby: A1.3" in
      r0["outnum"][0], r0["outnum"])

print("--- 4. memory rules")
t = r["t"]
t.__dict__["_lh1"]["closed"] = False
check("4a: a dissolved line holds nobody", not ADV.held(t, "A1.3", 16))
t.__dict__["_lh1"]["closed"] = True
check("4b: LH1 memory older than ADV3_HELD_S does not hold", not ADV.held(t, "A1.3", 16 + ADV.ADV3_HELD_S + 1))
for i in range(ADV.ADV3_MAX_LINES + 2):
    ADV.note(t, "A1.%d" % (i + 2), "attack", "E1.9", "A1.%d attack E1.9 (test)" % (i + 2))
b = []
for _ in range(2):
    b.append(refused(t.briefing(r["st"], ["Review"], None, None, full=False)))
    ADV.after_plan(t, {"intent": "x"}, [])   # answered
check("4c: at most ADV3_MAX_LINES lines per briefing, the rest in the next one",
      len(b[0]) == ADV.ADV3_MAX_LINES and len(b[1]) == 2, (len(b[0]), len(b[1])))
t.tick = 1
ADV.note(t, "A1.2", "attack", "E1.6", "A1.2 attack E1.6 (new battle)")
check("4d: a new battle (tick back) forgets what was sent: the same key is told again",
      len(refused(t.briefing(r["st"], ["Review"], None, None, full=False))) == 1)

print("%d checks, %d failed%s" % (N[0], len(fails), (": " + ", ".join(fails)) if fails else ""))
raise SystemExit(len(fails))
