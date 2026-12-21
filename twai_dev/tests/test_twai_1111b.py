"""test_twai_1111b.py - packages of 2026-11-11 15:45 from session 20261111_143422:
WF1 enforced withdraw (twai_withdraw.py), HL1 hopeless threshold (twai_verdict.py), E1 elephants (twai_elephant.py),
RS1 reserve (twai_reserve.py), MS1 missile cover (twai_mcover.py).
Synthetic situations, positions in metres, types from twai_units.json. Start: PYTHONPATH=. python3 test_twai_1111b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys

import twai_elephant as EL
import twai_exec as X
import twai_mcover as MC
import twai_reserve as RS
import twai_tactics as T
import twai_verdict as V
import twai_withdraw as WF
import twai_giveup as GU
GU.GIVEUP_ON = False   # GU1 off here (WF1 mass escalation and HL1 balance-only lost; test_twai_gu1.py checks the profiles)
import twai_withdrawaway as WAFX
WAFX.WAF1_ON = False   # WAF1 off here (static units: this file checks the plain WF1 withdraw line; test_twai_waf1.py checks WAF1)
import twai_elshock as ES
ES.ELSHOCK_ON = False   # EL2 off here: this file checks the E1 rules (test_twai_el2.py checks EL2)

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
ALL = []     # every log line of every tactician here (the new modules swallow errors and log them)

ELE = "MERC_Syri_Mercenary_Elephants_Start"
TYP = {"gen": ("Gre_Royal_Cav", "cav"), "pike": ("Gre_Bronze_Shield_Pike", "inf"), "hop": ("AOR_9_lucanian_hoplites", "inf"),
       "cit": ("GAR_Gre_Armed_Citizens", "inf"), "mil": ("GAR_Gre_Citizen_Militia", "inf"), "arch": ("GAR_Gre_Local_Archers", "ranged"),
       "jav": ("AOR_10_Sicily_Lucanian_Light_Infantry", "ranged"), "ele": (ELE, "ranged"),
       "hast": ("Rom_Hastati", "inf"), "tri": ("Rom_Triarii", "inf"), "lev": ("Rom_Leves", "ranged"),
       "rgen": ("Rom_General", "cav"), "ecit": ("GAR_Gre_Armed_Citizens", "inf")}


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=70, bearing=None, ammo=None, routing=False):
    t, kind = TYP[typ]
    side = uid[0]
    return {"id": uid, "side": side, "type": t, "kind": kind, "x": float(x), "z": float(z),
            "bearing": (0.0 if side == "A" else 180.0) if bearing is None else bearing, "men": men, "routing": routing,
            "moving": False, "visible": True, "ammo": (400 if kind == "ranged" else None) if ammo is None else ammo,
            "general": uid == "A1.1", "width": 20.0, "hidden": False, "under_fire": False,
            "range": 180.0 if typ == "ele" else (155.0 if typ == "arch" else (85.0 if typ in ("jav", "lev") else None)),
            "idle": False, "ctl": True, "spear": False}


def scene(tick, units):
    return {"tick": tick, "phase": "battle", "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {},
            "vehicles": {}, "caps": {"withdraw", "rout"}}


def tactician(roles, logs, phase="engage"):
    t = T.Tactician(DB, log=lambda l: (ALL.append(l), logs.append(l)))
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)      # we look towards +z
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = dict(roles)
    t.phase = phase
    t.phase_since = 0
    t.gabil.avail = {}
    t.gabil.known = True
    t.caps, t.caps_told = {"withdraw", "rout"}, True
    return t


def grp(t, uid):
    for g in t.last_groups:
        if uid in g["units"]:
            return g
    return None


# =====================================================================================================================
print("--- WF1.1 executor: withdraw is the withdraw line again, rout only when forced")
check("default ROUT_ON is False", X.ROUT_ON is False)
us = [unit("A1.2", "cit", 0, 0), unit("A1.3", "cit", 40, 0), unit("E1.2", "hast", 0, 200)]
for force, want in ((False, "withdraw"), (True, "rout")):
    ex = X.Executor()
    st = scene(10, us)
    g = {"name": "Withdraw A1.2", "units": ["A1.2"], "task": "withdraw"}
    if force:
        g["force"] = True
    ex.set_plan({"intent": "t", "groups": [g, {"name": "h", "units": ["A1.3"], "task": "halt"}]}, st)
    o = ex.step(st)
    check("force %s -> %s line" % (force, want), o.get("A1.2") == (want,), o.get("A1.2"))
ex = X.Executor()
st = scene(10, us)
st["caps"] = {"withdraw"}
ex.set_plan({"intent": "t", "groups": [{"name": "w", "units": ["A1.2"], "task": "withdraw", "force": True}]}, st)
check("forced but the bridge has no rout: withdraw line", ex.step(st).get("A1.2") == ("withdraw",))


def wd_run(speed, ticks, caps=("withdraw", "rout"), units=("A1.3",)):
    L = []
    t = tactician({"A1.1": "general", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1", "A1.6": "line1"}, L)
    t.caps = set(caps)
    t.hopeless = True
    foes = [unit("E1.%d" % i, "hast", -60 + 30 * i, 300, 160) for i in range(2, 5)]
    z = {u: 0.0 for u in units}
    res = {u: [] for u in units}
    for k in range(ticks):
        t.wd_pass, t.kick = set(), set()
        for j, uid in enumerate(units):
            z[uid] -= speed(k)
            u = unit(uid, "hop", 80 + 40 * j, z[uid], 120)
            t.withdrawn.add(uid)
            g = t.wd_group(scene(1000 + k, [u] + foes), u, foes, "battle hopeless")
            res[uid].append((g["task"], bool(g.get("force")), uid in t.wd_pass, uid in t.kick))
    return t, L, res


print("--- WF1.2 the unit obeys (session 20261110_204300: one line, it runs off)")
t, L, res = wd_run(lambda k: 0.0 if k < 5 else 3.0, 90)
r = res["A1.3"]
check("every group is withdraw, never a move (no leg cancels it)", all(x[0] == "withdraw" for x in r))
check("never forced", not any(x[1] for x in r))
check("never sent again (no kick)", not any(x[3] for x in r))
check("no line is let through again (wd_pass stays empty: an idle resend cannot reach it)", not any(x[2] for x in r))

print("--- WF1.3 the unit stands (sessions 20261111_023630, _005834: the accepted line had no effect)")
t, L, res = wd_run(lambda k: 0.0, 60)
r = res["A1.3"]
first = [k for k, x in enumerate(r) if x[1]]
check("forced after WDF_CHECK_S = %d s (%s)" % (WF.WDF_CHECK_S, first[:1]), first[:1] == [WF.WDF_CHECK_S], first[:3])
check("the forced group is still task withdraw, with force (executor sends rout)", r[first[0]][0] == "withdraw")
check("the line goes out again at that tick (kick) and passes the commander (wd_pass)", r[first[0]][3] and r[first[0]][2])
check("still no move group at any time", all(x[0] == "withdraw" for x in r))
check("log says it did not obey", any("did not obey" in l and "A1.3" in l for l in L), L)
kicks = [k for k, x in enumerate(r) if x[3]]
check("a forced unit that still stands gets the rout line again every %d s (%s)" % (WF.WDF_RESEND_S, kicks),
      kicks[:3] == [12, 27, 42], kicks)

print("--- WF1.4 a slow unit (8 m and more per check) is not forced")
t, L, res = wd_run(lambda k: 0.8, 60)
check("0.8 m/s: never forced", not any(x[1] for x in res["A1.3"]))

print("--- WF1.5 three units did not obey: withdraw has no effect in this battle")
t, L, res = wd_run(lambda k: 0.0, 14, units=("A1.3", "A1.4", "A1.5"))
check("flag set after %d units" % WF.WDF_LEARN, t.wdf.dead and t.wdf.stuck == 3, (t.wdf.dead, t.wdf.stuck))
u = unit("A1.6", "hop", 200, 0, 120)
t.withdrawn.add("A1.6")
g = t.wd_group(scene(1100, [u]), u, [], "battle hopeless")
check("the next unit is forced with its first line", g.get("force") is True and g["task"] == "withdraw", g)
check("log names it", any("no effect in this battle" in l for l in L), L)

print("--- WF1.6 bridge without rout: the withdraw line again, never forced")
t, L, res = wd_run(lambda k: 0.0, 40, caps=("withdraw",))
r = res["A1.3"]
check("never forced", not any(x[1] for x in r))
check("withdraw line again after 12 s", [k for k, x in enumerate(r) if x[3]][:2] == [12, 24], [k for k, x in enumerate(r) if x[3]])

print("--- WF1.7 nothing cancels it: no directive, the commander passes no move")
L = []
t = tactician({"A1.1": "general", "A1.3": "line1"}, L)
us = [unit("A1.1", "gen", 0, -80), unit("A1.3", "hop", 0, 0, 120), unit("E1.2", "hast", 0, 200, 160)]
st = scene(50, us)
t.withdrawn.add("A1.3")
t.directives["A1.3"] = ({"unit": "A1.3", "action": "attack", "target": "E1.2"}, 200, 50)
used = set()
gs = t.directive_groups(st, t.foes(st), used)
check("directive for a withdrawn unit is dropped", gs == [] and "A1.3" not in t.directives and "A1.3" not in used, gs)
src = open(os.path.join(MOD_CODE, "twai_general2.py"), encoding="utf-8").read()
check("commander: with WD_FORCE_ON only withdraw / rout lines pass for a withdrawn unit",
      '(("withdraw", "rout") if getattr(T, "WD_FORCE_ON", False)' in src)
T.WD_FORCE_ON = False
t2 = tactician({"A1.3": "line1"}, [])
t2.withdrawn.add("A1.3")
t2.hopeless = True
g = t2.wd_group(scene(1, [us[1]]), us[1], [], "x")
check("switch off: the old code (wd record of WD_ONCE)", "A1.3" in t2.wd and "A1.3" not in t2.wdf.rec)
T.WD_FORCE_ON = True

print("--- WF1.8 whole chain: tactician, executor, commander (static units = withdraw without effect)")
import shutil      # noqa: E402
import tempfile    # noqa: E402
import twai_general2 as G2   # noqa: E402
gdir = tempfile.mkdtemp(prefix="twai_1111b_")
try:
    LC = []
    cm = G2.Commander(G2.NoBackend(), DB, gdir, LC.append, G2.NullDiag())
    cm.started = True
    cm.no_claude = True
    sp_old, T.STARTPLAN_ON = T.STARTPLAN_ON, False
    lines = []
    for k in range(45):
        us = [unit("A1.1", "gen", 0, -60, 35), unit("A1.2", "pike", -20, 0, 90), unit("A1.3", "hast", 30, 0, 70),  # swords: a phalanx stays since 12.12.
              unit("A1.24", "arch", 60, -30, 62), unit("E1.2", "hast", -20, 20, 160), unit("E1.3", "hast", 150, 200, 160),
              unit("E1.4", "hast", -150, 200, 160)]
        st = scene(300 + k, us)
        if k == 0:
            cm.tick(st)                                  # default plan, roles
            cm.tac.set_phase("engage", st) if hasattr(cm.tac, "set_phase") else setattr(cm.tac, "phase", "engage")
        if k == 2:
            cm.tac.directives["A1.3"] = ({"unit": "A1.3", "action": "attack", "target": "E1.3"}, 400, 300)
        if k == 3:
            cm.tac.hopeless = True
        if k == 20:
            cm.tac.directives["A1.3"] = ({"unit": "A1.3", "action": "attack", "target": "E1.3"}, 400, 300)
        out = cm.tick(st)
        lines.append([l for l in out if l.startswith("o=A1.3,") or l.startswith("o=A1.24,")])
    T.STARTPLAN_ON = sp_old
    flat = [(k, l) for k, ls in enumerate(lines) for l in ls if k >= 3]
    a3 = [(k, l) for k, l in flat if l.startswith("o=A1.3,")]
    a24 = [(k, l) for k, l in flat if l.startswith("o=A1.24,")]
    check("A1.3 (free foot): first line after 'hopeless' is withdraw (%s)" % a3[:1], a3[:1] == [(3, "o=A1.3,withdraw")], a3[:3])
    check("then nothing for %d s: no move, no attack, no ability, no directive" % WF.WDF_CHECK_S,
          [l for k, l in a3 if 3 < k < 3 + WF.WDF_CHECK_S] == [], a3)
    check("it did not move: the rout line goes out at tick %d (%s)" % (3 + WF.WDF_CHECK_S, a3[1:2]),
          a3[1:2] == [(3 + WF.WDF_CHECK_S, "o=A1.3,rout")], a3)
    check("and again %d s later while it still stands" % WF.WDF_RESEND_S,
          (3 + WF.WDF_CHECK_S + WF.WDF_RESEND_S, "o=A1.3,rout") in a3, a3)
    check("only withdraw and rout lines ever reach A1.3 and A1.24 after the order",
          all(l.split(",")[1] in ("withdraw", "rout") for k, l in a3 + a24), (a3, a24))
    check("the archers get the same (session 023630: A1.24 kept shooting after withdraw)",
          a24[:1] == [(3, "o=A1.24,withdraw")] and any(l == "o=A1.24,rout" for k, l in a24), a24)
    check("log: sent off, did not obey", any("absolute flight" in l for l in LC) and any("did not obey" in l for l in LC))
finally:
    shutil.rmtree(gdir, ignore_errors=True)

# =====================================================================================================================
print("--- HL1 hopeless threshold")


def ind(balance, free, strength, rate_own, rate_foe, coh_own, coh_foe, gen=True):
    own = {"fight": 46.0 if strength else 80.0, "rout": 0.0, "dead": 0.0, "free": free, "body": 60.0, "coh": coh_own,
           "general": gen, "general_had": True, "power": 1.0}
    foe = {"fight": 60.0 if strength else 80.0, "rout": 0.0, "dead": 0.0, "free": 17.0, "body": 60.0, "coh": coh_foe,
           "general": True, "general_had": True, "power": 1.0}
    return {"own": own, "foe": foe, "balance": balance, "rate_own": rate_own, "rate_foe": rate_foe, "trend": 0.0}


vd = V.Verdict()
lvl, core, mod = vd.judge(ind(46.0, 9.0, True, 18.1, 5.2, 24.0, 67.0, gen=False))
check("session 143422 at 15:01:20 (46:54, exchange -2, coherence -2, general gone): critical, not lost (%s)" % lvl,
      lvl == "critical" and core["exchange"] == -2 and core["coherence"] == -2, (lvl, core, mod))
lvl, core, mod = vd.judge(ind(33.0, 5.0, True, 18.1, 5.2, 24.0, 67.0))
check("33:67 and 5 %% free power: lost (%s)" % lvl, lvl == "lost", (lvl, core))
lvl, core, mod = vd.judge(ind(33.0, 20.0, True, 18.1, 5.2, 24.0, 67.0))
check("33:67 but 20 %% of the army not yet in contact: critical (%s)" % lvl, lvl == "critical", (lvl, core))
lvl, core, mod = vd.judge(ind(36.0, 5.0, True, 18.1, 5.2, 24.0, 67.0))
check("36:64, no free power: critical (balance above %d) (%s)" % (V.LOST_BAL_MAX, lvl), lvl == "critical", (lvl, core))
lvl, core, mod = vd.judge(ind(24.0, 30.0, True, 3.0, 3.0, 80.0, 80.0))
check("24:76 alone stays lost (%s)" % lvl, lvl == "lost", lvl)
lvl, core, mod = vd.judge(ind(50.0, 40.0, False, 1.0, 1.0, 90.0, 90.0, gen=False))
check("general gone, everything else even: not lost and not critical (%s)" % lvl, lvl in ("behind", "even"), (lvl, mod))
V.HL1_ON = False
lvl, core, mod = vd.judge(ind(46.0, 9.0, True, 18.1, 5.2, 24.0, 67.0, gen=False))
check("switch off: the old rule calls 46:54 lost (%s)" % lvl, lvl == "lost", lvl)
V.HL1_ON = True

# =====================================================================================================================
print("--- E1 elephants")
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.9": "hammer_right"}


def el_scene(tick, foes, ele=(60, 0), line=((0, 40), (-40, 40)), extra=()):
    us = [unit("A1.1", "gen", 0, -120, 35), unit("A1.2", "pike", line[0][0], line[0][1], 90),
          unit("A1.3", "pike", line[1][0], line[1][1], 90), unit("A1.9", "ele", ele[0], ele[1], 13)]
    return scene(tick, us + list(foes) + list(extra))


L = []
t = tactician(ROLES, L)
foes = [unit("E1.2", "hast", 0, 60, 160), unit("E1.3", "ecit", 100, 90, 150), unit("E1.4", "rgen", 150, 40, 60)]
st = el_scene(100, foes)
t.step(st)
g = grp(t, "A1.9")
# large.3 (owner 25.11., EL_BONUS_RULE_ON False): Hastati (bonus 17) are a normal target, so the elephant takes the
# nearer foot E1.2 that the own pike line holds. E1 sends it straight in; F3's angle rule (two attackers never from one
# side) may add attack_from "flank" because A1.2 already fights E1.2 from the same side. That is the E1 fallback with
# EL2 off (this file); EL2 groups ("Elephant EL2 ...") are in twai_front2.KEEP_PREFIX and keep their angle.
check("rule 1: charges the nearest foot (Hastati E1.2, large.3) in melee, E1 straight in (%s)" % (g and g.get("target")),
      g is not None and g["task"] == "attack" and g["target"] == "E1.2" and g.get("melee") and g.get("run")
      and t.eleph.rec["A1.9"]["from"] is None, (g, t.eleph.rec.get("A1.9")))
check("rule 1: no detour: no attack_from, or only F3's flank on a target the own line holds (%s)" % (g and g.get("attack_from")),
      g is not None and (not g.get("attack_from") or (g["attack_from"] == "flank"
                                                      and t.notes.get("A1.9") == "F3: E1.2 attacks from the flank"))
      and "walks round" not in (t.notes.get("A1.9") or ""), (g, t.notes.get("A1.9")))
check("it is led by the elephant rules, not the hammer cycle", g["name"].startswith("Elephant"), g["name"])
check("rule 4: the free cavalry general 90 m away is not its target", g["target"] != "E1.4")
check("log: Elephant A1.9 charges E1.2 (no 'from the' side or rear)",
      any(l.startswith("Elephant A1.9 charges E1.2") and " from the " not in l for l in L), L[-3:])

L = []
t = tactician(ROLES, L)
hast = unit("E1.2", "hast", 0, 60, 160)
st = el_scene(100, [hast])
ok_h = t.eleph.allowed(t, st, st["by_id"]["A1.9"], hast, [u for u in st["units"] if u["side"] == "A"], 35.0)
check("rule 2 (large.3): Hastati (bonus 17) are a normal target: no anti-elephant, E1 allows them straight in (%s)" % (ok_h,),
      not EL.anti_elephant(t, hast) and ok_h[0] and ok_h[1] is None, ok_h)
st = el_scene(100, [unit("E1.4", "rgen", 150, 40, 60), unit("E1.2", "pike", 0, 60, 160)], line=((0, 40), (-40, 40)))
t.step(st)
g = grp(t, "A1.9")
check("rule 2: pikes bound by the own line: from the rear (%s)" % (g and g.get("attack_from")),
      g is not None and g.get("target") == "E1.2" and g.get("attack_from") == "rear", g)

L = []
t = tactician(ROLES, L)
st = el_scene(100, [unit("E1.5", "tri", 60, 70, 200, bearing=180.0), unit("E1.4", "rgen", 200, 100, 60)],
              line=((-200, 40), (-240, 40)))
t.step(st)
g = grp(t, "A1.9")
check("rule 2 (HOP1): free Triarii facing it are hoplites, no pikes: charged head on (%s)" % (g and g["task"]),
      g is not None and g["task"] == "attack" and g.get("target") == "E1.5" and g.get("attack_from") is None, g)
check("anti_elephant: pikes with bonus 14 count, citizens do not",
      EL.anti_elephant(t, unit("E1.6", "pike", 0, 0)) and not EL.anti_elephant(t, unit("E1.7", "ecit", 0, 0)))

L = []
t = tactician(ROLES, L)
st = el_scene(100, [unit("E1.5", "tri", 60, 70, 200, bearing=90.0)], line=((-200, 40), (-240, 40)))   # it faces +x, we stand behind its left side
t.step(st)
g = grp(t, "A1.9")
check("rule 2 (HOP1): Triarii seen from the side: allowed, straight in (%s)" % (g and g.get("attack_from")),
      g is not None and g["task"] == "attack" and g.get("target") == "E1.5" and g.get("attack_from") is None, g)

print("--- E1 rule 3: stays in, leaves when another own unit fights the same enemy")
L = []
t = tactician(ROLES, L)
# large.3: a Hastati at (0, 60) held by the own line would now be the better target, so E1.2 is a pike block there
# (only from the side or rear, behind the melee E1.3 in the score): the elephant is alone in the melee with E1.3.
foe = [unit("E1.3", "ecit", 60, 20, 150), unit("E1.6", "ecit", 200, 30, 150), unit("E1.2", "pike", 0, 60, 160)]
tasks = []
for k in range(40):
    st = el_scene(100 + k, foe, ele=(60, 0), line=((0, 40), (-40, 40)))
    t.step(st)
    g = grp(t, "A1.9")
    tasks.append((g["task"], g.get("target")))
check("40 s alone in the melee with E1.3: it stays in (attack E1.3 every tick)", set(tasks) == {("attack", "E1.3")}, set(tasks))
check("no 'outwards', 'pulls chaser' or 'past outside' notes", "Elephant: stays in the melee with E1.3" in t.notes.get("A1.9", ""),
      t.notes.get("A1.9"))
helper = unit("A1.4", "cit", 80, 30, 70)
t.roles["A1.4"] = "line2"
seq = []
for k in range(40, 75):
    st = el_scene(100 + k, foe, ele=(60, 0), extra=[helper])
    t.step(st)
    g = grp(t, "A1.9")
    seq.append((g["task"], g.get("target"), g["name"]))
out = [i for i, s in enumerate(seq) if s[0] == "move"]
check("another own unit joins: it leaves (move 'Elephant out')", bool(out) and seq[out[0]][2].startswith("Elephant out"), seq[:3])
gm = None
st = el_scene(100 + 40, foe, ele=(60, 0), extra=[helper])
p = t.eleph.exit_point(t, st["by_id"]["A1.9"], st["by_id"]["E1.3"], t.foes(st))
check("the way out goes to the free side (away from E1.3 at z 20 and E1.2): z below 0 (%.0f, %.0f)" % p, p[1] < -20, p)
check("way out is %d m" % EL.EL_EXIT_M, abs(((p[0] - 60) ** 2 + p[1] ** 2) ** 0.5 - EL.EL_EXIT_M) < 1.0, p)
after = [s for s in seq[out[-1] + 1:] if s[0] == "attack"]
check("after the way out it charges another enemy (%s)" % (after[:1],), bool(after) and after[0][1] != "E1.3", seq[-4:])
check("log: leaves the melee", any("leaves the melee with E1.3" in l for l in L), L[-4:])

L = []
t = tactician(dict(ROLES, **{"A1.4": "line2"}), L)
foe = [unit("E1.3", "ecit", 60, 20, 150)]
seq = []
for k in range(60):
    st = el_scene(100 + k, foe, ele=(60, 0), line=((-300, 40), (-340, 40)), extra=[unit("A1.4", "cit", 80, 30, 70)])
    t.step(st)
    g = grp(t, "A1.9")
    seq.append((g["task"], g.get("target")))
moves = [i for i, s in enumerate(seq) if s[0] == "move"]
again = [s for s in seq[moves[0]:] if s[0] == "attack"] if moves else []
check("only one enemy: after the way out it charges the same one again", bool(again) and again[0][1] == "E1.3", seq[8:30])
check("it stays at least EL_STAY_S = %d s in before it leaves (%s)" % (EL.EL_STAY_S, moves[:1]),
      bool(moves) and EL.EL_STAY_S <= moves[0] <= EL.EL_STAY_S + 1, moves[:2])

print("--- E1 rule 4: too long or too far")
L = []
t = tactician(ROLES, L)
foe = [unit("E1.3", "ecit", 60, 150, 150), unit("E1.2", "hast", 0, 60, 160)]
seq = []
for k in range(75):
    st = el_scene(100 + k, foe, ele=(60, -40))       # the elephant never gets nearer (blocked)
    t.step(st)
    g = grp(t, "A1.9")
    seq.append(g.get("target"))
lim = EL.EL_CHASE_S + int(1.5 * ((60 ** 2 + 100 ** 2) ** 0.5) / 5.6)
gave = [i for i, x in enumerate(seq) if x != "E1.2"]
check("no contact with E1.2 after %d s + the time for the way (%d s): given up at %s, next target %s" % (
    EL.EL_CHASE_S, lim, gave[:1], seq[-1]), seq[0] == "E1.2" and bool(gave) and lim <= gave[0] <= lim + 3 and seq[-1] == "E1.3"
    and any("gives up E1.2" in l and "too long or too far" in l for l in L), (seq[::6], gave[:2]))
check("the given-up enemy is barred for %d s" % EL.EL_BAR_S, t.eleph.rec["A1.9"]["bar"].get("E1.2", 0) >= 100 + gave[0] + EL.EL_BAR_S - 1)
L = []
t = tactician(ROLES, L)
st = el_scene(100, [unit("E1.3", "ecit", 60, 500, 150), unit("E1.2", "hast", 0, 60, 160, bearing=180.0)], ele=(300, 0))
t.step(st)
g = grp(t, "A1.9")
check("enemy 500 m away is too far (reach %d m)" % EL.EL_REACH_M, g is None or g.get("target") != "E1.3", g)

check("in melee also at the end of a wide enemy line (centres 50 m apart, widths 20 and 80)",
      EL.touching({"x": 0, "z": 0, "width": 20.0}, {"x": 50, "z": 0, "width": 80.0}, 35.0)
      and not EL.touching({"x": 0, "z": 0, "width": 20.0}, {"x": 50, "z": 0, "width": 20.0}, 35.0))

print("--- E1 Claude's directives go through the rules")
L = []
t = tactician(ROLES, L)
foes = [unit("E1.4", "rgen", 150, 40, 60), unit("E1.3", "ecit", 100, 90, 150), unit("E1.6", "ecit", 60, 120, 150),
        unit("E1.2", "hast", 0, 60, 160)]
st = el_scene(100, foes)
t.directives["A1.9"] = ({"unit": "A1.9", "action": "attack", "target": "E1.4"}, 200, 100)
t.step(st)
g = grp(t, "A1.9")
check("directive 'attack the free cavalry general' is dropped (session 143422: 75 s behind E1.10)",
      "A1.9" not in t.directives and g.get("target") != "E1.4" and any("dropped" in l and "free cavalry" in l for l in L), (g, L[-3:]))
L = []
t = tactician(ROLES, L)
st = el_scene(100, foes)
t.directives["A1.9"] = ({"unit": "A1.9", "action": "attack", "target": "E1.6"}, 200, 100)
t.step(st)
g = grp(t, "A1.9")
check("directive 'attack E1.6' (citizens) becomes its target", g.get("target") == "E1.6" and g["name"].startswith("Elephant"), g)

print("--- E1 before the fight and switch off")
L = []
t = tactician(ROLES, L)
st = el_scene(100, [unit("E1.3", "ecit", 60, 200, 150), unit("E1.2", "hast", 0, 200, 160)])
t.step(st)
g = grp(t, "A1.9")
check("nobody in melee yet, enemy 200 m away: it keeps its place in the plan (%s)" % (g and g["name"]),
      g is not None and not g["name"].startswith("Elephant"), g)
T.ELEPHANT_ON = False
L = []
t = tactician(ROLES, L)
foes = [unit("E1.2", "hast", 0, 60, 160), unit("E1.3", "ecit", 100, 90, 150)]
t.step(el_scene(100, foes))
g = grp(t, "A1.9")
check("switch off: the hammer leads it as before (%s)" % (g and g["name"]), g is not None and not g["name"].startswith("Elephant"), g)
T.ELEPHANT_ON = True

# =====================================================================================================================
print("--- RS1 reserve")
RR = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.17": "reserve", "A1.19": "reserve", "A1.21": "reserve"}


def rs_scene(tick, line_z, res_z, foes, men=None):
    men = men or {}
    us = [unit("A1.1", "gen", 0, line_z - 60, 35), unit("A1.2", "pike", -20, line_z, men.get("A1.2", 90)),
          unit("A1.3", "pike", 30, line_z, men.get("A1.3", 90)),
          unit("A1.17", "cit", -40, res_z), unit("A1.19", "cit", 0, res_z), unit("A1.21", "cit", 40, res_z)]
    return scene(tick, us + list(foes))


L = []
t = tactician(RR, L)
st = rs_scene(100, 230, -130, [unit("E1.2", "ecit", -20, 250, 150), unit("E1.3", "ecit", 30, 250, 150)])
t.step(st)
g = grp(t, "A1.19")
check("the fight is 230 m ahead of the anchor: the reserve line is %d m behind the real front, not at -130 (%s)" % (
    RS.RS_BACK_M, g and g.get("to")), g is not None and g["name"] == "Reserve" and abs(g["to"][1] - 160.0) <= 5.0, g)
check("it runs there (far away)", g.get("run") is True, g)
c = RS.slot_center(t, st, (0.0, 0.0), (0.0, 1.0), 130.0)
check("slot_center = front - %d m" % RS.RS_BACK_M, abs(c[1] - 160.0) < 1.0 and abs(c[0] - 5.0) < 1.0, c)
t2 = tactician(RR, [], phase="advance")
st2 = rs_scene(100, 150, -130, [unit("E1.2", "ecit", -20, 500, 150)])
c = RS.slot_center(t2, st2, (0.0, 0.0), (0.0, 1.0), 130.0)
check("before contact, first line 150 m ahead of the anchor: 130 m behind the line (z 20), not behind the anchor (%.0f)" % c[1],
      abs(c[1] - 20.0) < 1.0, c)
st2 = rs_scene(100, 10, -130, [unit("E1.2", "ecit", -20, 500, 150)])
c = RS.slot_center(t2, st2, (0.0, 0.0), (0.0, 1.0), 130.0)
check("first line at the anchor: unchanged (z -130)", abs(c[1] + 130.0) < 1.0, c)

L = []
t = tactician(RR, L)
st = rs_scene(100, 40, -40, [unit("E1.2", "ecit", -20, 60, 150), unit("E1.3", "ecit", 30, 60, 150)])
t.step(st)
gs = [grp(t, u) for u in ("A1.17", "A1.19", "A1.21")]
check("even fight, nobody outnumbered or losing: the reserve stays (%s)" % [g["name"] for g in gs],
      all(g["name"] == "Reserve" for g in gs), gs)

L = []
t = tactician(RR, L)
foes = [unit("E1.2", "ecit", -20, 60, 150), unit("E1.3", "ecit", 30, 60, 150), unit("E1.4", "ecit", 60, 50, 150)]
st = rs_scene(100, 40, -40, foes)
t.step(st)
gs = {u: grp(t, u) for u in ("A1.17", "A1.19", "A1.21")}
goers = [u for u, g in gs.items() if g["name"].startswith("Reserve reinforces")]
check("A1.3 fights two enemies: reserve goes in from the side (%s)" % goers,
      len(goers) == 2 and all(gs[u]["task"] == "attack" and gs[u].get("attack_from") == "flank" for u in goers), gs)
check("one unit is kept back (min_reserve 1, state even)", len(goers) == 2 and len(gs) - len(goers) == 1)
check("log: reinforces the line", any("reinforces the line" in l for l in L), L[-3:])
st = rs_scene(101, 40, -40, foes)
t.step(st)
check("the job is kept the next tick (same targets)",
      all(grp(t, u)["name"].startswith("Reserve reinforces") and grp(t, u)["target"] == gs[u]["target"] for u in goers))

L = []
t = tactician(RR, L)
t.verdict.level = "critical"
t.verdict.broken = True      # keep the level set here
st = rs_scene(100, 40, -40, [unit("E1.2", "ecit", -20, 60, 150), unit("E1.3", "ecit", 30, 60, 150)])
t.step(st)
goers = [u for u in ("A1.17", "A1.19", "A1.21") if grp(t, u)["name"].startswith("Reserve reinforces")]
check("battle state critical: every reserve unit goes in, none kept back (%s)" % goers, len(goers) == 3, goers)

L = []
t = tactician(RR, L)
st = rs_scene(100, 40, -40, [unit("E1.2", "ecit", -20, 60, 150), unit("E1.3", "ecit", 30, 60, 150)], men={"A1.3": 40})
t.init_men["A1.3"] = 90
t.step(st)
goers = [u for u in ("A1.17", "A1.19", "A1.21") if grp(t, u)["name"].startswith("Reserve reinforces")]
check("A1.3 is down to 40 of 90 men: help comes (%s)" % goers, len(goers) >= 1, goers)

T.RESERVE_ON = False
import twai_widenline as WL  # noqa: E402
WL_WAS, WL.FLD7_ON = WL.FLD7_ON, False   # pinned: this check tests RS1's switch-off slot; FLD7 (more mass) legitimately
try:                                     # puts one of three idle reserve units beside E1.4 (it keeps min_reserve 1)
    L = []
    t = tactician(RR, L)
    st = rs_scene(100, 230, -130, [unit("E1.2", "ecit", -20, 250, 150), unit("E1.3", "ecit", 30, 250, 150), unit("E1.4", "ecit", 60, 240, 150)])
    t.step(st)
finally:
    WL.FLD7_ON = WL_WAS
g = grp(t, "A1.19")
check("switch off: old slot 130 m behind the anchor, nobody reinforces",
      g["name"] == "Reserve" and abs(g["to"][1] + 130.0) <= 5.0 and not any("reinforces" in l for l in L), g)
T.RESERVE_ON = True

# =====================================================================================================================
print("--- MS1 missile cover")
import twai_escortleash as ML  # noqa: E402
ML1_WAS, ML.ML1_ON = ML.ML1_ON, False   # pinned (ML1, owner 22.11.): these MS1 scenes send javelins and a reserve escort
#                                         ahead while enemy cavalry is free; ML1 puts them behind the foot (test_twai_ml1)
MR = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.12": "missile", "A1.17": "reserve"}


def ms_scene(tick, jav, foes, reserve=(0, -260), line_z=0, jtyp="jav"):
    us = [unit("A1.1", "gen", 0, line_z - 60, 35), unit("A1.2", "pike", -20, line_z, 90), unit("A1.3", "pike", 30, line_z, 90),
          unit("A1.12", jtyp, jav[0], jav[1], 62), unit("A1.17", "hop", reserve[0], reserve[1], 70)]
    return scene(tick, us + list(foes))


L = []
t = tactician(MR, L, phase="advance")
foes = [unit("E1.2", "hast", 0, 300, 160), unit("E1.6", "rgen", 150, 320, 60)]
st = ms_scene(100, (0, 90), foes)                 # javelins 90 m in front of the line, target 210 m away
t.step(st)
g = grp(t, "A1.12")
check("javelins 90 m ahead, free cavalry 270 m from them, no escort free: back behind the line (%s)" % (g and g["name"]),
      g is not None and g["name"].startswith("Missiles covered") and g["task"] == "move" and g["to"][1] <= 0.0, g)
check("log names the reason", any("no own melee unit within" in l and "A1.12" in l for l in L), L[-3:])

L = []
t = tactician(MR, L, phase="advance")
st = ms_scene(100, (0, -20), [unit("E1.2", "hast", 0, 60, 160), unit("E1.6", "rgen", 150, 320, 60)])
t.step(st)
g = grp(t, "A1.12")
check("target in range from behind the line: it shoots (attack %s)" % (g and g.get("target")),
      g is not None and g["task"] == "attack" and g["target"] in ("E1.2", "E1.6"), g)

L = []
t = tactician(MR, L, phase="advance")
st = ms_scene(100, (0, 90), [unit("E1.2", "lev", 0, 700, 100)])
import twai_missiletarget as MT  # noqa: E402
MTP1_WAS, MT.MTP1_ON = MT.MTP1_ON, False   # pinned (MTP1, owner 06.12.): javelins 90 m ahead without a threat go back to 55 m from the foot
t.step(st)
MT.MTP1_ON = MTP1_WAS
g = grp(t, "A1.12")
check("no cavalry within %d m and no foot within %d m of the firing place: free as before (%s)" % (
    MC.MC_THREAT_CAV_M, MC.MC_THREAT_FOOT_M, g and g["name"]), g is not None and not g["name"].startswith("Missiles covered"), g)

import twai_pikewall as PKW  # noqa: E402
import twai_cmdskirm as CM7B  # noqa: E402
CM7B_WAS, CM7B.CMD7B_ON = CM7B.CMD7B_ON, False   # MS1 escort flow alone: CMD7b would pull the javelins 180 m ahead
# of the line back by design (enemy foot 120 m away, eta shorter than the way back); restored below
PHX1_WAS, PKW.PHX1_ON = PKW.PHX1_ON, False   # the MS1 escort by reserve hoplites (up to the release below); PHX1 (owner
L = []                                       # rule 1, 21.11.) puts every hoplite, a reserve one too, into the block
t = tactician(MR, L, phase="advance")
foes = [unit("E1.2", "hast", 0, 300, 160), unit("E1.6", "rgen", 150, 320, 60)]
st = ms_scene(100, (0, 40), foes, reserve=(20, -40))      # reserve hoplites 80 m from the javelins
t.step(st)
ge, gj = grp(t, "A1.17"), grp(t, "A1.12")
check("a free reserve spear unit within %d m goes with them as escort (%s)" % (MC.MC_ESCORT_REACH_M, ge and ge["name"]),
      ge is not None and ge["name"] == "Escort of A1.12" and ge["task"] == "move" and ge.get("engage_within_m") == 40, ge)
check("the escort's place lies ahead of the line, towards the threat (z %.0f)" % ge["to"][1], ge["to"][1] > 60.0, ge)
check("the javelins wait (covered by the line) until the escort is near (%s)" % gj["name"],
      gj["name"].startswith("Missiles wait") or gj["name"].startswith("Missiles covered"), gj)
check("log: goes with it as escort", any("as escort" in l for l in L), L[-3:])
st = ms_scene(101, (0, 180), foes, reserve=(10, 200))      # escort arrived next to the firing place
t.step(st)
ge, gj = grp(t, "A1.17"), grp(t, "A1.12")
check("escort there: the javelins shoot at range from their target (%s)" % gj["name"],
      gj["task"] == "attack" and ge["name"] == "Escort of A1.12", (gj, ge))
st = ms_scene(102, (0, 180), foes, reserve=(10, 200), line_z=170)     # the line has come up
t.step(st)
ge = grp(t, "A1.17")
check("the line covers the place now: the escort is released (%s)" % ge["name"], ge["name"] != "Escort of A1.12", ge)
PKW.PHX1_ON = PHX1_WAS
CM7B.CMD7B_ON = CM7B_WAS

L = []
t = tactician(dict(MR, **{"A1.12": "missile"}), L)
st = ms_scene(100, (95, 10), [unit("E1.2", "hast", -20, 25, 160), unit("E1.3", "hast", 30, 25, 160), unit("E1.6", "rgen", 250, 200, 60)],
              jtyp="arch")
t.step(st)
g = grp(t, "A1.12")
check("archers on the flank place beside the line end (65 m from A1.3) shooting into the melee: unchanged (%s)" % g["name"],
      g["task"] == "attack" and not g["name"].startswith("Missiles covered"), g)

T.MCOVER_ON = False
L = []
t = tactician(MR, L, phase="advance")
st = ms_scene(100, (0, 90), [unit("E1.2", "hast", 0, 300, 160), unit("E1.6", "rgen", 150, 320, 60)])
t.step(st)
g = grp(t, "A1.12")
check("switch off: as before (%s)" % g["name"], not g["name"].startswith("Missiles covered"), g)
T.MCOVER_ON = True
ML.ML1_ON = ML1_WAS

print("--- guards")
bad = [l for l in ALL if "error (" in l]
check("no new module ran into its error guard in any situation above", not bad, bad[:3])
L = []
t = tactician(MR, L, phase="advance")
old = MC._cover_groups
MC._cover_groups = lambda *a, **k: 1 / 0
st = ms_scene(100, (0, 90), [unit("E1.2", "hast", 0, 300, 160), unit("E1.6", "rgen", 150, 320, 60)])
plan, _ = t.step(st)
MC._cover_groups = old
check("an error inside a module is logged once and the tick still gives a plan",
      plan is not None and grp(t, "A1.12") is not None and sum(1 for l in L if "Missile cover: error" in l) == 1, L[-2:])

print("\n%d checks, %d FAIL" % (sum(1 for _ in open(__file__, encoding="utf-8") if _.lstrip().startswith("check(")), len(fails)))
sys.exit(len(fails))
