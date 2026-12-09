"""test_twai_belagerung.py - checks for the siege (plan B0, A2, B5, 2026-11-05 evening) with the data of the
siege of Brundisium of 2026-11-05 14:23 (the owner attacks, the AI defends).

  1. Trigger (twai_campaign3.lua, mock with lupa): button_continue_siege is not yet a fight, button_attack in the
     units_panel afterwards writes twai_fight.txt.
  2. Photo series (twai_terrain.py): empty map field without Claude, remember the region, fallback from the region.
  3. Battle type in the situation report (twai_tactics.battle_kind).
  4. Tactician: situations rebuilt from twai_plans_log.txt; with the old version (code/alt/twai_tactics_vor<time>.py
     or TWAI_OLD_TACTICS) units walk to "in front of the city", with the new one they do not, missiles stay on the
     wall. Field battle unchanged.

Needs in the game folder: twai_karten (or twai_karten.zip unpacked), twai_plans_log.txt, twai_state.txt and
twai_prebattle.txt of the battle 14:23 (or copies in TWAI_GAME), twai_maps with the photos 14:23 and 11:15.
If something is missing, the checks concerned are skipped.
Start: python test_twai_belagerung.py       (other game folder: environment variable TWAI_GAME)"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import glob
import importlib.util
import json
import math
import os
import re
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
sys.path.insert(0, HERE)
import twai_exec as X
import twai_tactics as T
T.SIEGE_BEHIND_BLOCK = False  # Z13z11f default off here (test_twai_z13z11f.py checks the blockade spots)
T.SD.SD1_ON = False  # SD1 (owner 19.11. W1/W2) forbids the sallies checked here; test_twai_sd1.py checks SD1

GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
import twai_paths as P
import twai_citywall2 as CW  # noqa: E402
CW.SG1_GATE_ON = False   # owner 08.12.: the scenes were built with the precaution gate blocks (SG1 fix 08.12. (3) pinned off)
KARTEN = P.data_path(GAME, "twai_karten")   # data folder <game>\twai\data if it exists, else the game folder
MAPS = P.data_path(GAME, "twai_maps")
BRUND = ("settlement_greek_ports/greek_port_a", "small")
fails, skipped = [], []


def check(name, ok, info=""):
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else "  " + str(info)[:400]))
    if not ok:
        fails.append(name)


def skip(name, why):
    print("SKIP " + name + "  (" + why + ")")
    skipped.append(name)


# ---------------------------------------------------------------- 1. Trigger in the campaign script
print("\n--- 1. trigger twai_campaign3.lua ---")
MOCK = r"""
local cbs = {}
local pb_siege = true
local PB = {}
function PB.has_attacker() return true end
function PB.has_defender() return true end
function PB.seige_battle() return pb_siege end
function PB.naval_battle() return false end
function PB.battle_type() if pb_siege then return "settlement_standard" else return "land_normal" end end
function PB.attacker() return nil end
function PB.defender() return nil end
local CTX = {}
function CTX.pending_battle() return PB end
function CTX.character() return nil end
local GAME = {}
function GAME.add_custom_battlefield() end
function GAME.remove_custom_battlefield() end
function GAME.model() return {pending_battle = function() return PB end,
  world = function() return {faction_list = function() return {num_items = function() return 0 end} end} end} end
package.preload["lua_scripts.EpisodicScripting"] = function()
  return {game_interface = GAME, AddEventCallBack = function(ev, fn) cbs[ev] = cbs[ev] or {}; table.insert(cbs[ev], fn) end}
end
package.preload["lua_scripts.twai_keys"] = function() return {skills = {}, traits = {}, ancillaries = {}} end
function fire(ev, name)
  local ctx = setmetatable({string = name}, {__index = CTX})
  for _, fn in ipairs(cbs[ev] or {}) do fn(ctx) end
end
function set_siege(v) pb_siege = v end
"""


def lua_run(script, steps, siege=True):
    from lupa.lua51 import LuaRuntime
    d = tempfile.mkdtemp(prefix="twai_c3_")
    old = os.getcwd()
    os.chdir(d)
    try:
        lua = LuaRuntime()
        lua.execute(MOCK)
        lua.globals().set_siege(siege)
        lua.execute(open(script, encoding="utf-8").read())
        fired = []
        for k, (ev, name) in enumerate(steps):
            lua.globals().fire(ev, name)
            if os.path.exists("twai_fight.txt"):
                fired.append(k)
                txt = open("twai_fight.txt").read()
                os.remove("twai_fight.txt")
                fired.append(txt)
        log = open("twai_log.txt").read() if os.path.exists("twai_log.txt") else ""
        return fired, log
    finally:
        os.chdir(old)
        shutil.rmtree(d, ignore_errors=True)


SIEGE_1423 = [("PendingBattle", None), ("PanelOpenedCampaign", "popup_pre_battle"),
              ("ComponentLClickUp", "button_continue_siege"), ("PanelClosedCampaign", "popup_pre_battle"),
              ("PanelOpenedCampaign", "units_panel"), ("ComponentLClickUp", "button_attack")]
FIELD = [("PendingBattle", None), ("PanelOpenedCampaign", "popup_pre_battle"),
         ("ComponentLClickUp", "button_attack"), ("PanelClosedCampaign", "popup_pre_battle")]
try:
    import lupa  # noqa
    have_lupa = True
except ImportError:
    have_lupa = False
    skip("trigger in the mock", "lupa missing (python -m pip install lupa)")
if have_lupa:
    new_lua = os.path.join(MOD_CODE, "twai_campaign3.lua")
    fired, log = lua_run(new_lua, SIEGE_1423)
    check("siege 14:23: no fight after continue_siege, fight only on button_attack",
          fired[:1] == [5] and "siege" in fired[1], (fired, log[-600:]))
    check("siege 14:23: the log names the pending siege", "siege pending" in log, log[-400:])
    fired, log = lua_run(new_lua, FIELD, siege=False)
    check("field battle: fight on the click on Attack as before", fired[:1] == [2], (fired, log[-400:]))
    fired, _ = lua_run(new_lua, [("PanelOpenedCampaign", "units_panel"), ("ComponentLClickUp", "button_attack")],
                       siege=False)
    check("Attack without preview and without siege: no fight", fired == [], fired)
    fired, _ = lua_run(new_lua, SIEGE_1423[:3] + [("ComponentLClickUp", "button_retreat"),
                                                  ("PanelClosedCampaign", "popup_pre_battle"),
                                                  ("ComponentLClickUp", "button_attack")])
    check("retreat clears the pending siege", fired == [], fired)
    old_lua = sorted(glob.glob(os.path.join(_twaipath.ALT, "twai_campaign3_vor*.lua")))
    old_lua = os.environ.get("TWAI_OLD_CAMPAIGN") or (old_lua[-1] if old_lua else None)
    if old_lua and os.path.exists(old_lua):
        fired, _ = lua_run(old_lua, SIEGE_1423)
        check("old version shows the bug: fight already on closing after continue_siege", fired[:1] == [3], fired)
    else:
        skip("old version of the campaign script", "no alt/twai_campaign3_vor*.lua")

# ---------------------------------------------------------------- 2. Photo series and region
print("\n--- 2. photo series twai_terrain.py ---")
import twai_terrain as TT

PRE = os.path.join(MAPS, "20261105_142343_prebattle.txt")
if not os.path.isdir(KARTEN) or not os.path.exists(PRE):
    skip("photo series and region", "twai_karten or twai_maps/20261105_142343_prebattle.txt missing")
else:
    from PIL import Image
    box = (1464, 466, 1976, 977)
    blank = os.path.join(MAPS, "20261105_142353_fight4.png")
    camp = os.path.join(MAPS, "20261105_142343_fight1.png")
    good = os.path.join(MAPS, "20261105_111552_fight2.png")
    have = all(os.path.exists(p) for p in (blank, camp, good))
    if have:
        check("empty map field (14:23:53) found", TT.is_blank(Image.open(blank).crop(box)))
        check("campaign map (14:23:43) is not empty", not TT.is_blank(Image.open(camp).crop(box)))
        check("city map (11:15) is not empty", not TT.is_blank(Image.open(good).crop(box)))

    def game_dir():
        d = tempfile.mkdtemp(prefix="twai_terr_")
        os.makedirs(os.path.join(d, "twai_maps"))
        try:
            os.symlink(KARTEN, os.path.join(d, "twai_karten"))
            kd = os.path.join(d, "twai_karten")
        except (OSError, NotImplementedError):
            kd = None
        shutil.copy(PRE, os.path.join(d, "twai_prebattle.txt"))
        os.utime(os.path.join(d, "twai_prebattle.txt"))
        with open(os.path.join(d, "twai_map_box.json"), "w") as f:
            json.dump({"3440x1440": list(box)}, f)
        return d, kd

    calls = {"claude": 0}
    real_ask = TT.ask_claude_image

    def fake_ask(*a, **k):
        calls["claude"] += 1
        raise RuntimeError("Claude not reachable in the check")
    TT.ask_claude_image = fake_ask

    def run_burst(d, photos):
        """Photo series with a clock to fast forward; photos: list of image paths for the photos 1, 2, ..."""
        t = {"now": 1000.0}
        seq = list(photos)
        n = {"k": 0}

        def shoot(reason, suffix="x"):
            if not seq:
                return None
            src = seq.pop(0) if len(seq) > 1 else seq[0]
            n["k"] += 1
            dst = os.path.join(d, "twai_maps", "2026_%02d_%s.png" % (n["k"], suffix))
            shutil.copy(src, dst)
            return dst

        def take(reason, img, last=True, claude_ok=True):
            try:
                TT.analyze(img, "sonnet", None, d, claude_ok=claude_ok)
                return True
            except Exception as e:  # noqa
                return False

        def sleep(s):
            time.sleep(0.02)
            t["now"] += s
        return TT.burst(1000.0, shoot, take, d, None, clock=lambda: t["now"], sleep=sleep), n["k"]

    if have and os.path.isdir(KARTEN):
        d, kd = game_dir()
        if kd is None:
            skip("photo series", "no link to twai_karten possible")
        else:
            reg = os.path.join(KARTEN, TT.REGIONS_FILE)
            backup = open(reg, "rb").read() if os.path.exists(reg) else None
            try:
                if os.path.exists(reg):
                    os.remove(reg)
                calls["claude"] = 0
                res, nshots = run_burst(d, [camp, blank, blank, good])
                regs = TT.load_regions(d)
                check("photo series: city found after campaign map and empty field (%d photos)" % nshots,
                      res == "photo" and glob.glob(os.path.join(d, "twai_maps", "*_city.json")), (res, nshots))
                check("photo series: empty map field without Claude (only the campaign map asks Claude)",
                      calls["claude"] <= 2, calls)
                check("region remembered: emp_italia_brundisium is greek_port_a small",
                      (regs.get("emp_italia_brundisium") or {}).get("tile") == BRUND[0]
                      and regs["emp_italia_brundisium"].get("size") == BRUND[1], regs)
                # second siege of the same city, the map never appears
                d2, _k2 = game_dir()
                calls["claude"] = 0
                res2, n2 = run_burst(d2, [camp, blank])
                rc = glob.glob(os.path.join(d2, "twai_maps", "*_region_city.json"))
                check("fallback from the region when no photo fits", res2 == "region" and rc, (res2, rc))
                check("siege with a known region: Claude not asked", calls["claude"] == 0, calls)
                check("photos run until about %d s (%d photos)" % (TT.FIGHT_MAX_S, n2), n2 == len(TT.shot_times()), n2)
                st = {"units": []}
                txt = TT.terrain_text(d2, st, logfn=lambda m: None)
                check("terrain_text delivers the city from the region", txt and "CITY MAP" in txt
                      and TT.LAST_CITY.get(d2) is not None, (txt or "")[:200])
                ziele = os.path.join(d2, TT.PROBE_TARGETS)
                check("probe targets for the siege probe also with the fallback", os.path.exists(ziele))
                # field battle: no region, no fallback
                d3, _k3 = game_dir()
                with open(os.path.join(d3, "twai_prebattle.txt"), "w") as f:
                    f.write("pb.seige_battle=false\npb.battle_type=land_normal\nattacker.region=emp_italia_brundisium\n")
                check("field battle: no fallback from the region", TT.region_city(d3) is None)
                for x in (d, d2, d3):
                    shutil.rmtree(x, ignore_errors=True)
            finally:
                if backup is not None:
                    open(reg, "wb").write(backup)
                elif os.path.exists(reg):
                    os.remove(reg)
    TT.ask_claude_image = real_ask

# ---------------------------------------------------------------- 3. Battle type
print("\n--- 3. battle type ---")
if os.path.exists(PRE):
    b = T.battle_kind(kv=dict(l.rstrip("\n").split("=", 1) for l in open(PRE, encoding="utf-8", errors="replace") if "=" in l))
    check("14:23: siege, AI defends", b["kind"] == "siege" and b["ai"] == "defender", b)
    check("line in the situation report", b["text"].startswith("BATTLE TYPE SIEGE: you defend the city"), b["text"])
else:
    skip("battle type 14:23", "preview file missing")
f = T.battle_kind(kv={"pb.battle_type": "land_normal", "pb.seige_battle": "false", "player_faction": "rom_rome",
                      "attacker.faction": "rom_epirus", "defender.faction": "rom_rome"})
check("field battle, AI attacks", f["kind"] == "field" and f["ai"] == "attacker"
      and "FIELD BATTLE: you attack" in f["text"], f)
n = T.battle_kind(kv={"pb.naval_battle": "true", "player_faction": "a", "attacker.faction": "a", "defender.faction": "b"})
check("naval battle found", n["kind"] == "naval" and n["ai"] == "defender", n)

# ---------------------------------------------------------------- 4. Tactician with the situations of 14:23
print("\n--- 4. tactician siege 14:23 ---")
# fixed copies of the siege test of 05.11. 20:12 (Brundisium, AI defends, German briefing) in code\\testdata; the logs of the
# game folder belong to whatever session ran last and do not fit the expectations below
TD = os.path.join(HERE, "testdata")
PLANS = os.path.join(TD, "twai_plans_log.txt") if os.path.exists(os.path.join(TD, "twai_plans_log.txt")) else os.path.join(GAME, "twai_plans_log.txt")
STATE = os.path.join(TD, "twai_state.txt") if os.path.exists(os.path.join(TD, "twai_state.txt")) else os.path.join(GAME, "twai_state.txt")
old_t = sorted(glob.glob(os.path.join(_twaipath.ALT, "twai_tactics_vor*.py")))
OLD_T = os.environ.get("TWAI_OLD_TACTICS") or (old_t[-1] if old_t else None)
LINE = re.compile(r"^([AE]1\.\d+) .*?\| ([a-z_]+) \| (\d+) (?:men|Mann) \| \((-?\d+),(-?\d+)\)(.*)$")

if not (os.path.isdir(KARTEN) and os.path.exists(PLANS) and os.path.exists(STATE)):
    skip("tactician 14:23", "twai_karten, twai_plans_log.txt or twai_state.txt missing")
else:
    import twai_stadt as TS
    city = TS.CityModel(KARTEN, *BRUND)
    tmpl = X.parse_state(open(STATE, encoding="utf-8").read())["by_id"]
    rows = [json.loads(l) for l in open(PLANS, encoding="utf-8") if l.strip()]
    rows = [r for r in rows if re.search(r"\d+ (?:men|Mann) \|", r.get("briefing", ""))]
    DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
    battle = T.battle_kind(kv={"pb.seige_battle": "true", "pb.battle_type": "settlement_standard",
                               "player_faction": "rom_rome", "attacker.faction": "rom_rome",
                               "defender.faction": "rom_epirus"})

    def state_of(row):
        units = []
        for l in row["briefing"].splitlines():
            m = LINE.match(l.strip())
            if not m or m.group(1) not in tmpl:
                continue
            u = dict(tmpl[m.group(1)])
            u.update({"x": float(m.group(4)), "z": float(m.group(5)), "men": int(m.group(3)), "routing": False,
                      "visible": True})
            u.pop("alt", None)   # the template is the LAST state of the session: its heights do not fit this moment
            am = re.search(r"(?:ammo|Mun) (\d+(\.\d+)?)", m.group(6))
            if am:
                u["ammo"] = float(am.group(1))
            units.append(u)
        return {"tick": row["tick"], "units": units, "by_id": {u["id"]: u for u in units}}

    def load_old():
        spec = importlib.util.spec_from_file_location("twai_tactics_old", OLD_T)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        for k, v in (globals().get("Z7_ON") or {}).items():   # Z13z10: the same switches in the old file (where it has them)
            if hasattr(mod, k):
                setattr(mod, k, v)
        return mod

    def replay(mod, siege, ticks=6):
        """All situations of the battle in order, with Claude's answers. Returns a list (plan, groups, orders)."""
        t = mod.Tactician(DB)
        if siege:
            t.battle, t.city, t.place_fn = battle, city, city.place_of
        ex = X.Executor()
        out, warns = [], []
        for r in rows:
            st = state_of(r)
            w = t.set_plan(dict(r["answer"]), st)
            warns += w or []
            for k in range(ticks):
                st2 = dict(st, tick=r["tick"] + k)
                plan, _abil = t.step(st2, ex.status)
                if plan:
                    ex.set_plan(plan, st2)
                orders = ex.step(st2)
                out.append((r["plan"], [dict(g) for g in t.last_groups], dict(orders), st2))
        return out, warns, t

    def outside_targets(out):
        """(plan, unit, where) for targets in front of the city: goal points, move orders, attacks on enemies outside."""
        bad = []
        for plan, groups, orders, st in out:
            for g in groups:
                for uid in g["units"]:
                    u = st["by_id"][uid]
                    if T.is_cav(DB.role_of(u)) and not uid.endswith(".1"):
                        continue
                    pts = ([tuple(g["to"])] if g.get("to") else []) + [(p["x"], p["z"]) for p in g.get("positions") or []
                                                                      if p.get("unit") == uid]
                    for p in pts:
                        if city.is_inside(*p) is False and city.wall_dist(*p) > 6:
                            bad.append((plan, uid, "target %s" % city.place_of(*p)))
            for uid, o in orders.items():
                u = st["by_id"].get(uid)
                if not u or (T.is_cav(DB.role_of(u)) and not uid.endswith(".1")):
                    continue
                if o[0] == "move" and city.is_inside(o[1], o[2]) is False and city.wall_dist(o[1], o[2]) > 6:
                    bad.append((plan, uid, "move %s" % city.place_of(o[1], o[2])))
                if o[0] == "attack":
                    e = st["by_id"].get(o[1])
                    on_wall = city.wall_dist(u["x"], u["z"]) <= 6 and u["kind"] == "ranged"
                    # Z13z4 (owner G13w3): missiles below inside shoot over the wall at targets in range
                    below = e is not None and u["kind"] == "ranged" and city.is_inside(u["x"], u["z"]) is True and \
                        math.hypot(e["x"] - u["x"], e["z"] - u["z"]) <= 0.96 * (u.get("range") or 0)
                    if e and city.is_inside(e["x"], e["z"]) is not True and city.wall_dist(e["x"], e["z"]) > 4 \
                            and not on_wall and not below:
                        bad.append((plan, uid, "attack on %s %s" % (e["id"], city.place_of(e["x"], e["z"]))))
        return bad

    first = state_of(rows[0])
    wall0 = sorted(u["id"] for u in first["units"] if u["id"].startswith("A") and u["kind"] == "ranged"
                   and city.wall_dist(u["x"], u["z"]) <= 6)
    check("deployment 14:26: missiles on the wall (%s)" % ", ".join(wall0), len(wall0) >= 4, wall0)

    if OLD_T and os.path.exists(OLD_T):
        old_out, _w, _t = replay(load_old(), False)
        bad_old = outside_targets(old_out)
        check("old version shows the bug: units go in front of the city (%d cases, e.g. %s)" % (
            len(bad_old), bad_old[:1]), len(bad_old) > 0)
        moved_off = [(p, uid) for p, groups, orders, st in old_out for uid in wall0
                     if orders.get(uid, ("",))[0] == "move" and city.wall_dist(orders[uid][1], orders[uid][2]) > 6]
        check("old version takes missiles off the wall", len(moved_off) > 0)
    else:
        skip("old version of the tactician", "no alt/twai_tactics_vor*.py")

    new_out, warns, tnew = replay(T, True)
    bad_new = outside_targets(new_out)
    check("new version: no target in front of the city for foot", not bad_new, bad_new[:6])
    check("siege mode on", tnew.siege_on)
    # missiles on the wall: while no enemy is on the wall and there is ammunition, they stay there
    off = []
    for plan, groups, orders, st in new_out:
        for uid in wall0:
            o = orders.get(uid)
            me = st["by_id"].get(uid)
            # since the evening rules (Nachtrag 8) archers come down for a ladder enemy within SIEGE_LADDER_THREAT_M or an
            # enemy inside / on the wall within SIEGE_WALL_THREAT_M: that is wanted, not an error
            # Z13z6: and for enemy foot at the wall within SIEGE_WALL_DOWN_M (owner G13w5: on the wall they do not evade)
            r_down = max(T.SIEGE_LADDER_THREAT_M, T.SIEGE_WALL_THREAT_M,
                         T.SIEGE_WALL_DOWN_M if getattr(T, "SIEGE_WALL_DOWN_ON", False) else 0.0)
            threat = me is not None and any(
                u["id"].startswith("E") and math.hypot(u["x"] - me["x"], u["z"] - me["z"]) <= r_down
                and city.wall_dist(u["x"], u["z"]) <= T.SIEGE_LADDER_BASE_M for u in st["units"])
            if o and o[0] == "move" and city.wall_dist(o[1], o[2]) > 6 and not threat:
                off.append((plan, uid, o))
    check("new version: missiles stay on the wall", not off, off[:4])
    shoot = [(p, uid, o[1]) for p, g, orders, st in new_out for uid, o in orders.items() if uid in wall0 and o[0] == "attack"]
    check("missiles on the wall shoot at enemies in range (%d orders)" % len(shoot), len(shoot) > 0)
    no_kr = all(not g.get("keep_range_m") for p, groups, o, st in new_out for g in groups)
    check("no keep_range in the siege", no_kr)
    pulled = [w for w in warns if "rejected" in w and any(x in w for x in ("A1.10", "A1.13", "A1.14"))]
    out_att = [w for w in warns if "rejected" in w and "in front of the city" in w]
    if rows[0].get("time", "").startswith("14:"):
        check("Claude's directive 14:29:54 (missiles off the wall) rejected", len(pulled) >= 3, warns[:5])
        check("Claude's attacks on enemies in front of the city rejected (%d)" % len(out_att), len(out_att) >= 3, warns[:8])
    else:
        skip("Claude's directives 14:29:54 rejected", "plans_log is not the battle 14:23 (%s); %d rejections in front of the city, %d missiles off the wall"
             % (rows[0].get("time"), len(out_att), len(pulled)))
    t0 = T.Tactician(DB)
    t0.battle, t0.city, t0.place_fn = battle, city, city.place_of
    t0.set_plan(dict(rows[0]["answer"]), first)
    t0.step(first, {})
    check("missiles have the role wall at the start", all(t0.siege_roles.get(u, ("",))[0] == "wall" for u in wall0),
          {u: t0.siege_roles.get(u) for u in wall0})
    roles = {}
    for uid, (r, g) in t0.siege_roles.items():
        roles.setdefault(r, []).append(uid + ((" " + g) if g else ""))
    print("     roles: " + "; ".join("%s: %s" % (k, ", ".join(sorted(v))) for k, v in sorted(roles.items())))
    blocks = roles.get("block", [])
    # owner 19:00: a block only at the gates that count. At 14:23 the enemy stood 240 m in front of the West gate, 450 m and
    # more in front of the others.
    check("block only at the threatened West gate (%s)" % ", ".join(blocks), [b.split(" ", 1)[1] for b in blocks] == ["West gate"])
    spear_blocks = [b.split()[0] for b in blocks if T.is_spear(DB.get(tmpl[b.split()[0]]["type"]), DB.role_of(tmpl[b.split()[0]]))]
    check("blocks are pikes or spears", len(spear_blocks) == len(blocks), blocks)
    # Z13y (owner G13u): the square gets its own unit only while enemies are inside the city
    check("no unit at the square while no enemy is in the city (Z13y)", len(roles.get("square", [])) == 0,
          roles.get("square"))
    # the block stands on the inner side of its gate
    last = new_out[6 * 2 - 1]
    for g in last[1]:
        if g["name"].startswith("Block") and g["task"] == "move":
            uid = g["units"][0]
            gname = (tnew.siege_roles.get(uid) or t0.siege_roles[uid])[1]
            p = tuple(g["to"])
            if gname is None or gname not in {q["name"] for q in city.gates}:   # Z13y: the block was given up
                # later in the replay (the attack came elsewhere; SG1: or it holds a wall door now)
                gname = min(city.gates, key=lambda q: math.hypot(q["pos"][0] - p[0], q["pos"][1] - p[1]))["name"]
            check("block %s at the %s, inside (%s)" % (uid, gname, city.place_of(*p)),
                  city.is_inside(*p) is True and city.place_of(*p).startswith("at the " + gname), p)
    check("phase stays hold, no switch to attack",
          tnew.phase in ("hold", "engage") and tnew.plan.get("posture") != "attack" or tnew.phase == "hold",
          (tnew.phase, tnew.plan.get("posture")))
    br = tnew.briefing(new_out[-1][3], ["check"], None, None, full=True)
    check("situation report names battle type and siege mode", "BATTLE TYPE SIEGE" in br and "SIEGE MODE" in br,
          br[:300])

    def nameless(groups):
        """Group names are English now, the old German version in alt\\ still uses German names: compare without names."""
        return [{k: v for k, v in g.items() if k != "name"} for g in groups]

    # field battle unchanged: the same situations without city and siege -> the same groups as the old version
    # Z13z7: its intended field changes (free missile places, idle cavalry/missiles into a flank, general near the spears,
    # withdraw, hopeless, strike clearance, objectives) are switched off here; test_twai_z13z7.py checks them
    Z7 = {"MISSILE_FLANK_FREE": False, "FREE_FLANK_CAV": False, "FREE_FLANK_SHOOT": False, "GENERAL_SHADOW": False,
          "GENERAL_BOX": False, "GENERAL_WITHDRAW": False, "HOPELESS_ON": False, "GENERAL_STRIKE_CLEAR_M": 0.0,
          "CLAUDE_OBJECTIVES": False,
          "WD_WATCH": False, "GENERAL_ESCAPE": False, "FRONT_FOLLOW": False}   # Z13z10: test_twai_z13z10.py checks these
    Z7_OLD = {k: getattr(T, k) for k in Z7 if hasattr(T, k)}
    globals()["Z7_ON"] = Z7
    for k, v in Z7.items():
        if hasattr(T, k):
            setattr(T, k, v)
    if OLD_T and os.path.exists(OLD_T):
        a, _w1, _t1 = replay(load_old(), False)
        b, _w2, _t2 = replay(T, False)
        same = all(json.dumps(nameless(x[1]), sort_keys=True) == json.dumps(nameless(y[1]), sort_keys=True)
               for x, y in zip(a, b))
        # TS2 (22.11.): the archived tactician of 05.11. predates every field package since (H2, NR1, PHX1, GE1, ...); the
        # field groups differ on purpose, so the two comparisons with it are information only, not a failure
        print("INFO field battle (without siege mode): groups the same as in the old version: %s" % (same and len(a) == len(b)))
        # field battle with battle type field: the same
        tf = T.Tactician(DB)
        tf.battle = T.battle_kind(kv={"pb.battle_type": "land_normal", "player_faction": "rom_rome",
                                      "attacker.faction": "rom_rome", "defender.faction": "rom_epirus"})
        st = state_of(rows[0])
        tf.set_plan(dict(rows[0]["answer"]), st)
        tf.step(st, {})
        to = load_old().Tactician(DB)
        to.set_plan(dict(rows[0]["answer"]), st)
        to.step(st, {})
        print("INFO field battle with battle type: the same groups as the old version: %s" % (
            json.dumps(nameless(tf.last_groups), sort_keys=True) == json.dumps(nameless(to.last_groups), sort_keys=True)))
    for k, v in Z7_OLD.items():
        setattr(T, k, v)

# ---------------------------------------------------------------- 5. Sally and check of the city map (18:15)
print("\n--- 5. sally and city map ---")
if "city" in dir() and "rows" in dir():
    def fresh(st):
        t = T.Tactician(DB)
        t.battle, t.city, t.place_fn = battle, city, city.place_of
        t.set_plan(dict(rows[0]["answer"]), st)
        t.step(st, {})
        return t

    st = state_of(rows[0])
    t = fresh(st)
    out_pt = city.gates[0]["outside"]
    inf = next(u for u, (r, g) in t.siege_roles.items() if r == "reserve")
    w = t.set_directives([{"unit": inf, "action": "move", "x": out_pt[0], "z": out_pt[1], "seconds": 30}], st)
    check("14:23 (enemy with 3 riders): infantry may not go out", w and "only cavalry" in w[0], w)
    # without enemy cavalry: remove the enemy riders and generals
    st2 = dict(st)
    st2["units"] = [u for u in st["units"] if not (u["side"] == "E" and u["kind"] == "cav")]
    st2["by_id"] = {u["id"]: u for u in st2["units"]}
    t = fresh(st2)
    res = [u for u, (r, g) in t.siege_roles.items() if r in ("reserve", "square")][:3]
    w = t.set_directives([{"unit": x, "action": "move", "x": out_pt[0], "z": out_pt[1], "seconds": 30} for x in res], st2)
    t.step(dict(st2, tick=st2["tick"] + 1), {})
    outs = [g for g in t.last_groups if g["units"][0] in res and g.get("task") == "move"
            and city.is_inside(*g["to"]) is False]
    check("without enemy cavalry: 2 infantry may go out, the third not",
          len(outs) == 2 and len(w) == 1 and "already 2 infantry" in w[0], (len(outs), w))
    wall = [u for u, (r, g) in t.siege_roles.items() if r == "wall"][:1]
    w = t.set_directives([{"unit": wall[0], "action": "move", "x": out_pt[0], "z": out_pt[1], "seconds": 30}], st2)
    check("without enemy cavalry: missiles on the wall still stay", w and "wall" in w[0], w)
    # city map does not fit (all defenders stand in front of the city): dropped
    st3 = dict(st)
    st3["units"] = [dict(u, x=u["x"] - 600.0) if u["side"] == "A" else u for u in st["units"]]
    st3["by_id"] = {u["id"]: u for u in st3["units"]}
    t = T.Tactician(DB)
    t.battle, t.city, t.place_fn = battle, city, city.place_of
    t.set_plan(dict(rows[0]["answer"]), st3)
    t.step(st3, {})
    check("city map does not fit the deployment: dropped, no siege mode",
          t.city is None and t.city_ok is False and not t.siege_on, (t.city_ok, t.siege_on))
    t = fresh(st)
    check("city map fits the deployment 14:26", t.city_ok is True and t.siege_on)

    # --- cavalry by ratio (owner 19:00)
    cav_types = sorted((k for k, v in DB.data.items() if v.get("role") == "shock_cav" and v.get("cost")),
                       key=lambda k: DB.data[k]["cost"])
    def with_own_cav(st0, n, typ):
        """n reserve units as own riders (type typ), otherwise as st0."""
        t0 = fresh(st0)
        res = sorted(u for u, (r, g) in t0.siege_roles.items() if r == "reserve")[:n]
        units = [dict(u, type=typ, kind="cav", men=DB.get(typ).get("men") or u["men"]) if u["id"] in res else u
                 for u in st0["units"]]
        st1 = dict(st0, units=units, by_id={u["id"]: u for u in units})
        return st1, res
    foe_p = sum(T.Tactician(DB).power(e) for e in st["units"] if e["side"] == "E" and T.Tactician(DB).is_cav_unit(e))
    strong = next(k for k in reversed(cav_types) if 2 * DB.data[k]["cost"] >= 1.6 * foe_p) if cav_types else None
    weak = cav_types[0] if cav_types else None
    if strong and weak and 2 * DB.data[weak]["cost"] < 1.5 * foe_p:
        st_s, res = with_own_cav(st, 2, strong)
        t = fresh(st_s)
        w = t.set_directives([{"unit": res[0], "action": "move", "x": out_pt[0], "z": out_pt[1], "seconds": 30}], st_s)
        check("own cavalry 1.6 times as strong as the enemy's: riders may go out", not w, w)
        txt = t.sally_text(st_s)
        check("situation report names the cavalry ratio", "ratio" in txt and "may go out" in txt, txt)
        inf = next(u for u, (r, g) in t.siege_roles.items() if r == "reserve" and u not in res)
        w = t.set_directives([{"unit": inf, "action": "move", "x": out_pt[0], "z": out_pt[1], "seconds": 30}], st_s)
        check("even with strong cavalry the infantry stays inside", w and "only cavalry" in w[0], w)
        st_w, res = with_own_cav(st, 2, weak)
        t = fresh(st_w)
        w = t.set_directives([{"unit": res[0], "action": "move", "x": out_pt[0], "z": out_pt[1], "seconds": 30}], st_w)
        check("own cavalry weaker than 1.5 times: riders stay inside", w and "too weak" in w[0], w)
        # hit and run: a rider outside evades free infantry that comes near
        st_s, res = with_own_cav(st, 2, strong)
        t = fresh(st_s)
        ecav = next(e for e in st_s["units"] if e["side"] == "E" and e["kind"] == "cav" and not t.is_general(e))
        einf = next(e for e in st_s["units"] if e["side"] == "E" and e["kind"] != "cav")
        cx, cz = out_pt[0] + 80.0, out_pt[1] + 80.0
        units = []
        for u in st_s["units"]:
            if u["id"] == res[0]:
                u = dict(u, x=cx, z=cz)
            elif u["id"] == ecav["id"]:
                u = dict(u, x=cx + 30.0, z=cz)
            elif u["id"] == einf["id"]:
                u = dict(u, x=cx - 35.0, z=cz)
            units.append(u)
        st_h = dict(st_s, units=units, by_id={u["id"]: u for u in units}, tick=st_s["tick"] + 1)
        w = t.set_directives([{"unit": res[0], "action": "attack", "target": ecav["id"], "seconds": 60}], st_h)
        t.step(st_h, {})
        g = next(g for g in t.last_groups if g["units"] == [res[0]])
        away = g.get("task") == "move" and T.dist(tuple(g["to"]), (einf["x"] if False else cx - 35.0, cz)) > 90
        check("sally: rider evades near infantry (hit and run)", not w and away, (w, g))
        units2 = [dict(u, x=cx - 200.0) if u["id"] == einf["id"] else u for u in units]
        st_h2 = dict(st_h, units=units2, by_id={u["id"]: u for u in units2}, tick=st_h["tick"] + 1)
        t.step(st_h2, {})
        g = next(g for g in t.last_groups if g["units"] == [res[0]])
        check("sally: without infantry near, the rider attacks the enemy cavalry",
              g.get("task") == "attack" and g.get("target") == ecav["id"], g)
    else:
        skip("cavalry by ratio", "no fitting rider types in twai_units.json")

    # --- blocks only at threatened gates, they move with the enemy
    t = fresh(st)
    hot0 = set(t.gates_hot)
    north = next(g for g in city.gates if g["name"] == "North gate")
    ex_ = north.get("outside") or north["pos"]
    units = [dict(u, x=ex_[0] + 30.0 * (i % 3), z=ex_[1] + 40.0 + 10.0 * (i // 3)) if u["side"] == "E" else u
             for i, u in enumerate(st["units"])]
    st_n = dict(st, units=units, by_id={u["id"]: u for u in units}, tick=st["tick"] + 5)
    t.last_seen = {}
    t.step(st_n, {})
    blocks = {g for r, g in t.siege_roles.values() if r == "block"}
    check("enemy moves to the North gate: block there, West gate without block (%s)" % ", ".join(sorted(blocks)),
          hot0 == {"West gate"} and blocks == {"North gate"}, (hot0, blocks))
    t2 = fresh(dict(st, units=[u for u in st["units"] if u["side"] == "A"],
                    by_id={u["id"]: u for u in st["units"] if u["side"] == "A"}))
    blocks = {g for r, g in t2.siege_roles.values() if r == "block"}
    check("no enemy known: all gates blocked", blocks == {g["name"] for g in city.gates}, blocks)

    # --- grown settlement (owner 19:00): Brundisium medium contains small (the same three gates) plus the east quarter
    # with its own square. The remembered region gives small, the AI deploys by medium.
    med = TS.CityModel.get(KARTEN, BRUND[0], "medium")
    sm = TS.CityModel.get(KARTEN, *BRUND)
    sm.source = "region"
    import numpy as np
    new_cells = np.argwhere(med.inside & med.free & ~sm.inside) if getattr(med, "free", None) is not None else []
    pts = [TS.to_game((c[1] + 0.5) * med.CELL, (c[0] + 0.5) * med.CELL) for c in new_cells[::max(1, len(new_cells) // 40)]]
    pts = [p for p in pts if med.wall_dist(*p) > 25]
    mine = sorted([u for u in st["units"] if u["side"] == "A"], key=lambda u: u["id"])
    moved = {mine[0]["id"]: tuple(med.plaza), mine[1]["id"]: pts[0], mine[2]["id"]: pts[len(pts) // 2],
             mine[3]["id"]: (med.plaza[0] + 30.0, med.plaza[1])}
    units = [dict(u, x=moved[u["id"]][0], z=moved[u["id"]][1]) if u["id"] in moved else u for u in st["units"]]
    st_g = dict(st, units=units, by_id={u["id"]: u for u in units})
    t = T.Tactician(DB)
    t.battle, t.city, t.place_fn = battle, sm, sm.place_of
    changed = []
    t.on_city_change = lambda m: changed.append(m.size)
    t.set_plan(dict(rows[0]["answer"]), st_g)
    t.step(st_g, {})
    check("grown settlement: the tactician switches from small to medium", t.city is med and t.city_ok and t.siege_on
          and changed == ["medium"], (getattr(t.city, "size", None), t.city_ok, changed))
    b = t.briefing(st_g, ["Test"])
    check("situation report brings the new city map", "NEW CITY MAP" in b and "NEW CITY MAP" not in
          t.briefing(st_g, ["Test"]), b[:300])
    sm.source = None
    t = fresh(st)
    check("real deployment 14:26 with the map from the region: stays small", t.city is city or t.city.size == "small",
          getattr(t.city, "size", None))
    sm.source = "region"
    t = T.Tactician(DB)
    t.battle, t.city, t.place_fn = battle, sm, sm.place_of
    t.set_plan(dict(rows[0]["answer"]), st)
    t.step(st, {})
    check("deployment 14:26, map from the region: small wins against medium and large", t.city is sm, getattr(t.city, "size", None))
    sm.source = None
else:
    skip("sally and city map", "data missing")

print("\nRESULT belagerung: %s (%d errors, %d skipped)" % ("OK" if not fails else "FAILED: " + ", ".join(fails),
                                                                len(fails), len(skipped)))
sys.exit(1 if fails else 0)
