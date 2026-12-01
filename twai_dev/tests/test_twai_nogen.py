"""test_twai_nogen.py - NG1: armies without a general (settlement garrison, twai_genfind.py). The state of session
20261112_154020 (testdata/nogen_state.txt: TWAI defends with GAR_ units only, the enemy has Rom_General) and synthetic
states. Start: python twai_dev\\tests\\test_twai_nogen.py (any folder). Exit code = number of failures."""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_grouporder as _GO   # ADV7b/c/p: this test checks the per-unit Claude interface
_GO.ADV7_ON = False
import os
import tempfile

import twai_diag as D
import twai_exec as X
import twai_general2 as G2
import twai_genfind as GF
import twai_startplan as SP
import twai_tactics as T

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
with open(os.path.join(HERE, "testdata", "nogen_state.txt"), "r", encoding="utf-8") as f:
    STATE = f.read()
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def state_text(units, tick=100):
    """units: (id, kind, type, x, z); the other fields like the bridge (field 18, the general flag, nil)."""
    ls = ["tick=%d" % tick, "phase=battle"]
    for uid, kind, typ, x, z in units:
        ls.append("u=%s,%s,%s,%.1f,%.1f,0,120,false,false,1,false,true,false,0,0,20,false,nil,10.0,nil" % (
            uid, kind, typ, x, z))
    return "\n".join(ls) + "\nend\n"


def tactician():
    logs = []
    t = T.Tactician(DB, log=logs.append)
    return t, logs


# ---------------------------------------------------------------- 1. the session state (garrison against Rom_General)
GF.LOG[:] = []
GF.new_battle(DB)
st = X.parse_state(STATE)
check("garrison: A1.1 (GAR_Ita_Garrisoned_Swordsmen) is not the general", not T.Tactician.is_general(st["by_id"]["A1.1"]),
      st["by_id"]["A1.1"])
check("garrison: no unit of A1 is a general", not any(T.Tactician.is_general(u) for u in st["units"] if u["side"] == "A"))
check("enemy: E1.1 (Rom_General) is the general", T.Tactician.is_general(st["by_id"]["E1.1"])
      and not T.Tactician.is_general(st["by_id"]["E1.2"]))
check("log: one line per army", "General: A1 has none (settlement garrison only)" in GF.LOG
      and any(l.startswith("General: E1 = E1.1 (Rom_General") for l in GF.LOG), GF.LOG)
X.parse_state(STATE)
check("log: the same battle is not logged again", len(GF.LOG) == 2, GF.LOG)

t, logs = tactician()
dp = t.default_plan(st)
roles = {r["unit"]: r["role"] for r in dp["roles"]}
check("default plan: no role general, A1.1 gets a fighting role", "general" not in roles.values()
      and roles.get("A1.1") in ("line1", "line2", "reserve"), roles)

t.gabil.set_assumed()
t.personality = {"text": "Fighting spirit 5"}
t.battle = {"kind": "settlement", "ai": "defender", "text": "Settlement battle"}
tmp = tempfile.mkdtemp(prefix="twai_nogen_")
with open(os.path.join(tmp, "twai_prebattle.txt"), "w", encoding="utf-8") as f:
    f.write("defender.rank=0\ndefender.number_of_traits=0\ndefender.has_garrison_residence=true\n")
glog = []
ok = GF.setup(t, st, glog.append, tmp)
check("setup: no general abilities, no probes, no fighting spirit", ok and t.nogen and t.gabil.avail == {}
      and not t.gabil.probe and t.personality is None, (t.gabil.avail, t.gabil.probe, t.personality))
check("setup: campaign evidence only logged", glog and "rank 0" in glog[0] and "has_garrison_residence true" in glog[0],
      glog)
s = SP.schema(t)
d = s["properties"]["directives"]["items"]["properties"]
check("schema: no ability action", "ability" not in d and "ability" not in d["action"]["enum"], d["action"]["enum"])
check("schema: no role general", "general" not in s["properties"]["roles"]["items"]["properties"]["role"]["enum"])
plan = {"intent": "test", "posture": "defend", "anchor": [-400.0, 0.0], "face": [-400.0, 200.0],
        "roles": [{"unit": "A1.1", "role": "general"}, {"unit": "A1.4", "role": "line1"}]}
warn = t.set_plan(plan, st)
check("Claude's role general on a garrison unit is dropped", t.roles.get("A1.1") != "general"
      and "general" not in t.roles.values() and any("no general" in w for w in warn), (t.roles, warn))
br = t.briefing(st, ["test"])
check("briefing: NO GENERAL line", GF.BRIEF_LINE in br, br[:400])
t.verdict.update(t, st)
vl = t.verdict.line()
check("verdict text: general in the fight none / yes", "general in the fight none / yes" in vl, vl[-160:])

be = type("B", (), {})()
be.system_prompt = G2.build_system_prompt("normal", os.path.join(MOD_CODE, "rules_common.md"), "")
sp_prompt = SP.build_system_prompt("normal", t.battle, MOD_CODE)[0]
GF.adapt_backend(t, be)
check("prompt: 'unit 1' role text replaced, note added (general2 and start plan prompt)",
      "(unit 1)" not in be.system_prompt and GF.PROMPT_NOTE in be.system_prompt
      and "(always unit 1)" not in GF.adapt_prompt(sp_prompt) and GF.ROLE_NONE in GF.adapt_prompt(sp_prompt))

# ---------------------------------------------------------------- 2. field armies
GF.new_battle(DB)
fst = X.parse_state(state_text([("A1.1", "inf", "Rom_Hastati", 0, 0), ("A1.2", "inf", "Rom_Principes", 20, 0),
                                ("A1.3", "cav", "CiG_Rome_Legatus", 0, -60), ("E1.1", "inf", "Rom_Hastati", 0, 300),
                                ("E1.2", "inf", "Rom_Principes", 20, 300)]))
check("field: the json role general unit A1.3 is the general, not A1.1", T.Tactician.is_general(fst["by_id"]["A1.3"])
      and not T.Tactician.is_general(fst["by_id"]["A1.1"]), [(u["id"], u["general"]) for u in fst["units"]])
check("field: no role general and no GAR_ units: fallback E1.1", T.Tactician.is_general(fst["by_id"]["E1.1"])
      and not T.Tactician.is_general(fst["by_id"]["E1.2"]) and fst["nogen_armies"] == [])
mst = X.parse_state(state_text([("A1.1", "inf", "gar_Ita_Town_Guard", 0, 0), ("A1.2", "inf", "Rom_Hastati", 20, 0),
                                ("A2.1", "inf", "Gar_Ita_Town_Guard", 0, 50), ("E1.1", "inf", "Rom_Hastati", 0, 300)]))
check("mixed GAR_ and field unit: fallback A1.1; GAR_ any case: A2 has none", mst["by_id"]["A1.1"]["general"]
      and mst["nogen_armies"] == ["A2"] and not GF.side_without_general(mst, "A"), mst["nogen_armies"])
hand = {"id": "A1.1", "side": "A", "general": False}
check("hand-built unit without gen_set: old rule (unit 1)", T.Tactician.is_general(hand))

# ---------------------------------------------------------------- 3. error report
LOGTXT = ("15:46:30 [battle4f] goto_location_angle_width works (first order A1.2 angle 0 width 25)\n"
          "15:50:44 [battle4f] order A1.1,ability,com_rally: ability failed: [string \"twai/twai_battle4f.lua\"]:810: "
          "calling 'perform_special_ability' on bad self (error: unit '1' does not support this special ability)\n")
with open(os.path.join(tmp, "twai_log.txt"), "w", encoding="utf-8") as f:
    f.write(LOGTXT)


def sections(rep):
    br_, gm_ = rep.split("ORDER PROBLEMS OF THE BRIDGE")[-1], ""
    if "ORDERS THE GAME REFUSED (TWAI side)" in rep:
        br_, gm_ = br_.split("ORDERS THE GAME REFUSED (TWAI side)")
    return br_, gm_


br_part, gm_part = sections(D.report(tmp))
check("diag: the game's refusal is in the new section, not blamed on the bridge", "com_rally" in gm_part
      and "com_rally" not in br_part and "goto_location_angle_width" in br_part, (br_part, gm_part))

# ---------------------------------------------------------------- 4. switch off: old behaviour
GF.NOGEN_ON = False
ost = X.parse_state(STATE)
check("switch off: A1.1 is the general again (unit 1 fallback)", ost["by_id"]["A1.1"]["general"]
      and T.Tactician.is_general(ost["by_id"]["A1.1"]) and "nogen_armies" not in ost)
t2, _ = tactician()
r2 = {r["unit"]: r["role"] for r in t2.default_plan(ost)["roles"]}
t2.set_plan(None, ost)
check("switch off: role general for A1.1, no NO GENERAL line", "general" in r2.values()
      and GF.BRIEF_LINE not in t2.briefing(ost, ["test"]) and not GF.no_general(t2, ost), r2)
t2.gabil.set_assumed()
check("switch off: setup keeps the abilities, schema keeps the role general", not GF.setup(t2, ost, None, tmp)
      and t2.gabil.avail and "general" in SP.schema(t2)["properties"]["roles"]["items"]["properties"]["role"]["enum"])
br_part, gm_part = sections(D.report(tmp))
check("switch off: the refusal stays under ORDER PROBLEMS OF THE BRIDGE", "com_rally" in br_part and not gm_part)
check("switch off: verdict yes / no", GF.gen_word({"general": False, "general_had": False}) == "no")
GF.NOGEN_ON = True
__import__("shutil").rmtree(tmp, ignore_errors=True)

if fails:
    print("RESULT nogen: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT nogen: OK (0 errors)")
