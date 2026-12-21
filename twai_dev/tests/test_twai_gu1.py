"""test_twai_gu1.py - GU1: give-up profile per battle type and side (twai_giveup.py), session 20261112_144449: TWAI
defended a village at 25:75 with 3 % losses, the verdict said lost from the balance alone and the whole army was forced
off the field. Synthetic situations (positions in metres, types from twai_units.json). Start: python test_twai_gu1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_giveup as _GU2_PIN   # noqa: E402  GU2 (13.12.2026) pinned off: this file checks the rules at the 09.12. values;
_GU2_PIN.GU2_CONTACT_ON = _GU2_PIN.GU2_LOSS_ON = False   # GU2 itself: test_twai_w1_1312.py
import os

import twai_giveup as GU
import twai_tactics as T
import twai_verdict as V
import twai_withdraw as WF
import twai_withdrawaway as _WAFX
_WAFX.WAF1_ON = False   # WAF1 off here (static units: this file checks the GU1 profiles with the plain withdraw line)

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]

TYP = {"gen": ("Rom_General", "cav"), "hop": ("AOR_9_lucanian_hoplites", "inf"), "hast": ("Rom_Hastati", "inf")}


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=120, bearing=None):
    t, kind = TYP[typ]
    side = uid[0]
    return {"id": uid, "side": side, "type": t, "kind": kind, "x": float(x), "z": float(z),
            "bearing": (0.0 if side == "A" else 180.0) if bearing is None else bearing, "men": men, "routing": False,
            "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1", "width": 20.0, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick, units):
    return {"tick": tick, "phase": "battle", "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {},
            "vehicles": {}, "caps": {"withdraw", "rout"}}


def tactician(logs, battle=None, roles=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = dict(roles or {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1"})
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.caps, t.caps_told = {"withdraw", "rout"}, True
    t.battle = battle
    return t


def kv(bt, siege="false", naval="false", ai="defender"):
    d = {"pb.battle_type": bt, "pb.seige_battle": siege, "pb.naval_battle": naval, "player_faction": "rom_rome",
         "attacker.faction": "rom_rome" if ai == "defender" else "x", "defender.faction": "x" if ai == "defender" else "rom_rome"}
    return T.battle_kind(kv=d)


def ind(balance, rout, dead, rate=0.0, coh=95.0, free=96.0, strong=False):
    own = {"fight": 100.0 - rout - dead, "rout": rout, "dead": dead, "free": free, "body": 60.0, "coh": coh,
           "general": True, "general_had": True, "power": 1.0}
    foe = {"fight": 100.0, "rout": 0.0, "dead": 0.0, "free": 100.0 if not strong else 17.0, "body": 60.0,
           "coh": 100.0 if not strong else 67.0, "general": True, "general_had": True, "power": 1.0}
    if strong:
        own["fight"], own["coh"] = 46.0, 24.0
    return {"own": own, "foe": foe, "balance": balance, "rate_own": rate if not strong else 18.1,
            "rate_foe": 0.0 if not strong else 5.2, "trend": 0.0}


VILLAGE_DEF = kv("settlement_unfortified", siege="true", ai="defender")
FIELD_DEF = kv("land_normal", ai="defender")

print("--- detection of kind and side")
check("field (land_normal, AI defends): field defend", GU.battle_profile(FIELD_DEF)[:2] == ("field", "defend"),
      GU.battle_profile(FIELD_DEF))
check("bug battle (settlement_unfortified, seige true, AI defends): settlement defend, hold",
      GU.battle_profile(VILLAGE_DEF)[:2] == ("settlement", "defend") and GU.battle_profile(VILLAGE_DEF)[2]["after"] == "hold",
      GU.battle_profile(VILLAGE_DEF))
k, s, p = GU.battle_profile(kv("settlement_standard", siege="true", ai="attacker"))
check("walled siege (settlement_standard, AI attacks): city attack 20 / 40, withdraw (%s %s)" % (k, s),
      (k, s, p["bal_max"], p["loss_min"], p["after"]) == ("city", "attack", 20.0, 40.0, "withdraw"), p)
k, s, p = GU.battle_profile(kv("naval_normal", naval="true", ai="attacker"))
check("naval: naval attack 25 / 35 (%s %s)" % (k, s), (k, s, p["bal_max"], p["loss_min"]) == ("naval", "attack", 25.0, 35.0), p)
k1, s1, p1 = GU.battle_profile(None)
k2, s2, p2 = GU.battle_profile({"kind": "siege", "ai": "unknown", "battle_type": "settlement_standard"})
check("unknown battle and unknown side: field profile, marked unknown", (k1, k2, p1["known"], p2["known"], p1["bal_max"],
      p1["loss_min"]) == ("field", "field", False, False, 25.0, 40.0), (k1, s1, p1, k2, s2, p2))

print("--- threshold edges of every profile (balance <= bal_max AND own losses >= loss_min)")
for kind in ("field", "settlement", "city", "naval"):
    bad = []
    for side in ("attack", "defend"):
        bal, loss, after = GU.PROFILES[(kind, side)]
        p = {"bal_max": bal, "loss_min": loss}
        if not GU.allows(p, ind(bal, loss / 2, loss / 2)):
            bad.append((side, "edge not allowed"))
        if GU.allows(p, ind(bal + 0.5, loss / 2, loss / 2)):
            bad.append((side, "balance above allowed"))
        if GU.allows(p, ind(bal, (loss - 0.5) / 2, (loss - 0.5) / 2)):
            bad.append((side, "losses below allowed"))
    check("%s: at the edge allowed, 0.5 above / below not" % kind, not bad, bad)

print("--- bug replay (verdict): settlement defend, balance 25:75, routing 1 %, dead 3 %, 0 % per minute")
vd = V.Verdict()
vd.giveup = GU.battle_profile(VILLAGE_DEF)[2]
lvl = vd.judge(ind(25.0, 1.0, 3.0))[0]
check("switch on: not lost (%s)" % lvl, lvl != "lost", lvl)
GU.GIVEUP_ON = False
lvl = vd.judge(ind(25.0, 1.0, 3.0))[0]
GU.GIVEUP_ON = True
check("switch off: lost as before (%s)" % lvl, lvl == "lost", lvl)
vd.giveup = GU.battle_profile(FIELD_DEF)[2]
lvl1 = vd.judge(ind(30.0, 10.0, 10.0, free=5.0, strong=True))[0]
lvl2 = vd.judge(ind(25.0, 10.0, 30.0,  # owner 08.12.: field loss_min 40
                      free=5.0, strong=True))[0]
check("field, lost by votes: 30:70 with 20 %% losses only critical (%s); 25:75 with 40 %% lost (%s)" % (lvl1, lvl2),
      lvl1 == "critical" and lvl2 == "lost", (lvl1, lvl2))

print("--- the tactician's own hopeless rule (HOPELESS_RATIO, VERDICT_ON off) is gated too")
vo, T.VERDICT_ON = T.VERDICT_ON, False
res = []
for on in (True, False):
    GU.GIVEUP_ON = on
    t = tactician([], FIELD_DEF, {"A1.2": "line1", "A1.3": "line1", "A1.5": "line1", "A1.6": "line1"})
    st = scene(500, [unit("A1.2", "hop", 0, 0, 50), unit("A1.3", "hop", 40, 0, 50)] +
               [unit("E1.%d" % i, "hast", -60 + 40 * i, 300, 160) for i in range(2, 5)])
    t.hopeless_groups(st, [u for u in st["units"] if u["side"] == "E"], set())
    res.append(getattr(t, "hopeless", False))
GU.GIVEUP_ON, T.VERDICT_ON = True, vo
check("100 men against 480, two first-line units gone, but 0 %% own losses: on not hopeless, off hopeless (%s)" % res,
      res == [False, True], res)

print("--- hold profile (settlement defend): no withdraw, no rout")
L = []
t = tactician(L, VILLAGE_DEF)
GU.setup(t)
check("log line at battle start", any(l == "Give-up profile: settlement defend: hopeless at balance <= 20 and own losses "
                                          ">= 50 %, then hold" for l in L), L)
check("overlay attributes: tac.battle_kind / battle_side", (t.battle_kind, t.battle_side) == ("settlement", "defend"))
t.verdict.lost = True
allg = []
for k in range(30):
    us = [unit("A1.1", "gen", 0, -80), unit("A1.2", "hop", 0, 0), unit("A1.3", "hop", 100, 0),
          unit("E1.2", "hast", 0, 20, 160), unit("E1.3", "hast", 0, -20, 160), unit("E1.4", "hast", 100, 300, 160)]
    st = scene(600 + k, us)
    t.wd_pass, t.kick = set(), set()
    allg += t.hopeless_groups(st, [u for u in us if u["side"] == "E"], set())
check("hopeless, but no withdraw / rout group in 30 s and nobody withdrawn",
      t.hopeless and not any(g["task"] == "withdraw" for g in allg) and not t.withdrawn and not t.wdf.rec, allg[:3])
check("the surrounded unit makes the usual last stand", any(g["name"] == "Last stand A1.2" for g in allg), allg[:3])
check("log says hold", any("says hold" in l for l in L), L)


def wd_run(speed, ticks, units=("A1.3",), foes=None):
    Lw = []
    t = tactician(Lw, FIELD_DEF, {"A1.1": "general", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1", "A1.6": "line1"})
    t.hopeless = True
    z = {u: 0.0 for u in units}
    res = {u: [] for u in units}
    for k in range(ticks):
        t.wd_pass, t.kick = set(), set()
        for j, uid in enumerate(units):
            z[uid] -= speed(k)
            u = unit(uid, "hop", 80 * j, z[uid])
            f = foes(u) if foes else [unit("E1.%d" % i, "hast", -60 + 30 * i, 300, 160) for i in range(2, 5)]
            t.withdrawn.add(uid)
            g = t.wd_group(scene(1000 + k, [u] + f), u, f, "battle hopeless")
            res[uid].append(bool(g.get("force")))
    return t, Lw, res


print("--- withdraw profile (field): forced rout only for a single unit that did not obey")
t, Lw, res = wd_run(lambda k: 0.0, 20)
first = [k for k, f in enumerate(res["A1.3"]) if f]
check("a standing withdrawn unit is forced after %d s (%s)" % (WF.WDF_CHECK_S, first[:1]), first[:1] == [WF.WDF_CHECK_S], first)
t, Lw, res = wd_run(lambda k: 0.0, 40, foes=lambda u: [unit("E1.2", "hast", u["x"], u["z"] + 20, 160),
                                                       unit("E1.3", "hast", u["x"], u["z"] - 20, 160)])
check("a surrounded withdrawn unit is never forced", not any(res["A1.3"]), res["A1.3"])
t, Lw, res = wd_run(lambda k: 0.0, 14, units=("A1.3", "A1.4", "A1.5"))
u = unit("A1.6", "hop", 300, 0)
t.withdrawn.add("A1.6")
g = t.wd_group(scene(1100, [u]), u, [], "battle hopeless")
check("three units did not obey: each forced on its own, no 'force every further unit at once'",
      all(r[12] for r in res.values()) and not t.wdf.dead and not g.get("force")
      and not any("no effect in this battle" in l for l in Lw), (t.wdf.dead, g, Lw))

print("--- the general is treated like the other units")
out = {}
for on in (True, False):
    GU.GIVEUP_ON = on
    t = tactician([], FIELD_DEF)
    t.verdict.lost = True
    us = [unit("A1.1", "gen", 0, 0), unit("A1.2", "hast", 200, 0), unit("A1.3", "hast", 400, 0),   # swords: a phalanx stays since 12.12.
          unit("E1.2", "hast", 0, 20, 160), unit("E1.3", "hast", 0, -20, 160), unit("E1.4", "hast", 400, 20, 160)]
    gs = t.hopeless_groups(scene(700, us), [x for x in us if x["side"] == "E"], set())
    out[on] = {g["units"][0]: g["task"] for g in gs}
GU.GIVEUP_ON = True
check("switch on: surrounded general last stand like a surrounded foot unit, free unit withdraws (%s)" % out[True],
      out[True].get("A1.1") == "attack" and out[True].get("A1.2") == "withdraw", out)
check("switch off: the old special flight of the general (%s)" % out[False], out[False].get("A1.1") == "withdraw", out)

# 12.12. (owner: a phalanx does not flee): the same scene with hoplites, through hopeless_groups (None group handled)
GU.GIVEUP_ON = True
t = tactician([], FIELD_DEF)
t.verdict.lost = True
us = [unit("A1.1", "gen", 0, 0), unit("A1.2", "hop", 200, 0), unit("A1.3", "hop", 400, 0),
      unit("E1.2", "hast", 0, 20, 160), unit("E1.3", "hast", 0, -20, 160), unit("E1.4", "hast", 400, 20, 160)]
gs = t.hopeless_groups(scene(700, us), [x for x in us if x["side"] == "E"], set())
out_ph = {g["units"][0]: g["task"] for g in gs}
check("phalanx: the free hoplites get no group, the one in melee makes the last stand, the general as before (%s)" % out_ph,
      "A1.2" not in out_ph and out_ph.get("A1.3") == "attack" and out_ph.get("A1.1") == "attack", out_ph)

print("%d checks, %d FAIL" % (N[0], len(fails)))
raise SystemExit(len(fails))
