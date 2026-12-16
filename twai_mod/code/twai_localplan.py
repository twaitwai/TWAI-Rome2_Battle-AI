"""twai_localplan.py - LV1 (owner list 24.11.): a local start plan for level easy, in Claude's answer format.

Why: the same custom battle (Rome 5 units against Epirus 4) was won 73:27 on hard with Claude's start plan
(session 20261124_190959, plan 1) and lost 34:66 on easy with the default plan (20261124_202720): the hoplite block
went on the pikes, the general rode with the cavalry group into the levies, the javelin riders charged spears and
pikes, and nobody attacked the bound pikes. Level easy never asks Claude, so this module builds the start plan from
the same engine data Claude reads (START PLAN DATA of twai_startplan.start_text) and hands it to Tactician.set_plan
exactly as Commander.collect does with Claude's answer. Owner rule common.7: every rule works without Claude.

Parts:
  situation(tac, st) -> plain JSON dict (schema below), the START PLAN DATA values from live data.
  decide(sit)        -> plan dict in Claude's answer format (pure function of the situation, no tactician).
  step(cmdr, st)     -> the hook body in Commander.tick: once per battle at level easy in a plain field battle.
Switch LP1_ON. Never raises ("LP1 error: ..." in the log, the default plan stays). No import of twai_tactics.

Situation schema (version 1; LV3 builds the same dict from a parsed briefing, so the keys follow the LV3a corpus
start_data where it has them; decide reads only keys marked [d], all of which the briefing text gives):
  version        1
  kind           battle kind of twai_prebattle.txt ("field" here, the gate allows nothing else)
  side           "attack" | "defend" | None: the AI side in the battle (BATTLE TYPE line)
  own, his       list of units, sorted by id:
     id [d], name, class [d] (briefing class: "pike phalanx", "spear phalanx" or the json role, e.g. spear_inf,
     missile_cav, shock_cav, general), arm [d] (FORCES arm: spears_and_pikes, melee_foot, missile_foot, cavalry,
     generals, elephants_and_chariots, artillery), men [d], power [d] (recruitment cost times the share of men
     left: the strongest own foot and his weakest foot; the briefing has no per unit power, so LV3 must estimate it:
     without power decide falls back to men, which ranks many cheap levies as strong), pos [d] [x, z] (escort
     nearest to the general; without pos the line offsets), general [d] (bool),
     missile [d] (missile unit or javelin rider by role, not by pila), ammo (number or None),
     pike [d] (real pike, class "pike phalanx"), block [d] (pike or hoplite phalanx, class "pike phalanx" or
     "spear phalanx")
  enemy_general  {"unit", "name", "class", "men", "pos"} or None (ENEMY GENERAL)
  enemy_facing   {enemy id: "faces you" | "back to you" | "side to you (...)" | "facing unknown"} (ENEMY FACING)
  forces         {arm: {"yours": {"men", "power"}, "his": {"men", "power"}}} for the arms present (FORCES by arm)
  lines [d]      {"yours": [{"unit", "offset" (m, - left, + right of the own centre), "back" (only when > 40 m)}],
                  "his": [...]}, left to right as seen from the own army (LINES)
  matchup [d]    {"columns": [enemy ids left to right], "table": {own id: {enemy id: {"result": wins clearly | wins |
                  even | loses | loses clearly | never, "catch": "y" | "n"}}}} (MATCHUP, EL6 twai_elstrength.verdict;
                  old records 3 words; LV1 ranks both win grades alike)
  default_plan [d] {"roles": {own id: role}, "hammer_side", "posture" (PS1 power ratio, owner field.3),
                  "min_reserve", "anchor", "face"} (DEFAULT PLAN; anchor and face only from live data, LV3 may omit)
"""
from twai_unitq import append_json_line   # P2b T17 M7
import json
import time

import twai_enemyview as VI   # VIS1: known enemies only

LP1_ON = True               # LV1 (owner wish: every new switch on)
LP1_SEEN_WAIT_S = 10        # guessed: wait at most this many game seconds for every enemy unit to be visible
WHY = "Battle start (local plan, level easy)"

FOOT_ARMS = ("spears_and_pikes", "melee_foot")
RIDER_TASK = ("missile_cav", "shock_cav", "melee_cav")      # own riders that get a task (not the general)
SHOCK = ("shock_cav", "melee_cav", "general", "chariot")    # his shock riders: an escort for the own general
GOOD = ("wins clearly", "wins", "even")   # EL6: 5 grades (old 3 word records too)
BAD_CAV = ("never", "loses", "loses clearly")
WIN = ("wins clearly", "wins")


# ---------------------------------------------------------------- helpers

def _es():
    import twai_elstrength as ES   # EL6
    return ES


def _sp():
    import twai_startplan as SP
    return SP


def _pk():
    import twai_pikes as PK
    return PK


def _arm_key(a):
    return a.replace(" ", "_")


# ---------------------------------------------------------------- 1. situation from live data

def situation(tac, st):
    """The START PLAN DATA values as a plain dict (schema in the module docstring)."""
    SP, PK = _sp(), _pk()
    T = SP._T(tac)
    db = tac.db
    own = sorted(tac.own(st), key=lambda u: u["id"])
    foes = sorted(tac.foes(st), key=lambda u: u["id"])
    alle = [e for e in VI.units(tac, st) if e["side"] == "E" and e["kind"] != "ship" and tac.alive(e)]   # VIS1
    mc, fwd, right = SP.frame(tac, st)

    def unit(u):
        d = db.get(u["type"]) or {}
        role = db.role_of(u)
        cls = PK.label(db, d) or role
        pike = bool(PK.pike(db, u["type"])) if PK.PK1_ON else role == "pike_inf"
        return {"id": u["id"], "name": d.get("name") or u["type"], "class": cls, "arm": _arm_key(SP.arm(tac, u)),
                "men": int(u["men"]), "power": round(float(tac.power(u)), 1),
                "pos": [round(float(u["x"]), 1), round(float(u["z"]), 1)], "general": bool(tac.is_general(u)),
                "missile": bool(T.is_missile(role)), "ammo": u.get("ammo"), "pike": pike,
                "block": pike or cls in ("pike phalanx", "spear phalanx"),
                "speed": d.get("speed_run"),   # JG1: speed_run for twai_javgeneral.sit_check (not in the briefing)
                "mounted": role in ("shock_cav", "melee_cav", "missile_cav", "general", "chariot")}   # LV5 profile

    gen = next((e for e in alle if tac.is_general(e) and e["id"].endswith("1.1")), None) or next(
        (e for e in alle if tac.is_general(e)), None)
    eg = None
    if gen is not None:
        g = unit(gen)
        eg = {"unit": g["id"], "name": g["name"], "class": g["class"], "men": g["men"], "pos": g["pos"]}
    forces = {}
    full = __import__("twai_fullarmy").all_his(st, alle)   # ARMY1 rule: men and power of his whole army
    for a in SP.ARMS:
        mine = [u for u in own if SP.arm(tac, u) == a]
        his = [e for e in full if SP.arm(tac, e) == a]
        if mine or his:
            forces[_arm_key(a)] = {k: {"men": int(sum(u["men"] for u in us)), "power": int(round(sum(tac.power(u)
                                                                                                    for u in us)))}
                                   for k, us in (("yours", mine), ("his", his))}

    def row(units):
        c = SP._cent(units)
        out = []
        for u in sorted(units, key=lambda u: SP.lat_of(SP._pos(u), mc, right)):
            dp_ = (u["x"] - c[0]) * fwd[0] + (u["z"] - c[1]) * fwd[1]
            d = {"unit": u["id"], "offset": int(round(SP.lat_of(SP._pos(u), mc, right)))}
            if dp_ < -40:
                d["back"] = int(round(-dp_))
            out.append(d)
        return out
    es = sorted(foes, key=lambda e: SP.lat_of(SP._pos(e), mc, right))
    table = {}
    for a in own:
        table[a["id"]] = {}
        for e in es:
            r, k = _es().verdict(tac, a, e) if _es().EL6_ON else SP.verdict(tac, a, e)   # EL6: 5 grades
            table[a["id"]][e["id"]] = {"result": r, "catch": k}
    dp = tac.default_plan(st)   # PS1 posture inside (owner field.3: without Claude the power ratio decides)
    ai = (tac.battle or {}).get("ai")
    sit = {"version": 1, "kind": (tac.battle or {}).get("kind"),
           "side": "attack" if ai == "attacker" else "defend" if ai == "defender" else None,
           "own": [unit(u) for u in own], "his": [unit(e) for e in foes], "enemy_general": eg,
           "enemy_facing": {e["id"]: SP.facing_word(e, mc) for e in foes}, "forces": forces,
           "lines": {"yours": row(own), "his": row(foes)},
           "matchup": {"columns": [e["id"] for e in es], "table": table},
           "default_plan": {"roles": {r["unit"]: r["role"] for r in dp["roles"]}, "hammer_side": dp.get("hammer_side"),
                            "posture": dp.get("posture"), "min_reserve": int(dp.get("min_reserve") or 0),
                            "anchor": [round(float(v), 1) for v in dp["anchor"]],
                            "face": [round(float(v), 1) for v in dp["face"]]}}
    import twai_terrainmap as TM
    import twai_terraintac as TT
    if TM.TR1_ON:   # TR1: the terrain facts of START PLAN DATA for the local planner and the LV5 profile
        sit["terrain"] = TT.situation(tac, st)
    return sit


# ---------------------------------------------------------------- 2. decide: the plan from the situation

def _jg1_ok(sit, uid):
    """JG1: True when twai_javgeneral.sit_check (pure) finds his general reachable and no rider of his catches it."""
    try:
        import twai_javgeneral as JG
        return JG.sit_check(sit, uid).get("ok") is True
    except Exception:  # noqa: BLE001
        return False


def _profile(sit):
    """LV5: the situation profile (twai_sitprofile.profile), None with LV5_ON off (decide as before LV5)."""
    import twai_sitprofile as SPF
    return SPF.profile(sit) if SPF.LV5_ON else None


def _strength(u):
    """Power when the situation has it (live data), else men (a rough fallback for a situation from text)."""
    p = u.get("power")
    return float(p) if p is not None else float(u.get("men") or 0)


def decide(sit):
    """Start plan in Claude's answer format from a situation dict. Pure function: same situation, same plan."""
    own = {u["id"]: u for u in sit.get("own") or []}
    his = {e["id"]: e for e in sit.get("his") or []}
    dp = sit.get("default_plan") or {}
    roles = dict(dp.get("roles") or {})
    posture = dp.get("posture") or "attack"   # owner field.3 (PS1): the engine's posture stays
    table = (sit.get("matchup") or {}).get("table") or {}
    off = {}
    for side in ("yours", "his"):
        for d in (sit.get("lines") or {}).get(side) or []:
            off[d["unit"]] = float(d.get("offset") or 0.0)

    def o(x):
        return off.get(x if isinstance(x, str) else x["id"], 0.0)

    def res(a, e):
        return ((table.get(a) or {}).get(e) or {}).get("result")

    def foot(u):
        return u.get("arm") in FOOT_ARMS and not u.get("general")

    pairs, tasks, tasked = {}, [], set()
    pf = _profile(sit)      # LV5: the whole battle on scales; it weighs only inside the owner rules below
    import twai_sitprofile as SPF

    def crosses(a, e):
        """Owner 18.11. (PT1 _uncross): the line keeps its deployed left to right order; a crossing pair would be
        re-paired by the engine (and could put the block on the pikes)."""
        return any((o(a) - o(b)) * (o(e) - o(f)) < 0 for b, f in pairs.items())

    # 0. LV3b, spears.13: plain spears guard the general. He has shock riders and line 2 holds no plain spear unit:
    #    the plain spear unit of line 1 nearest our general swaps roles with the line 2 foot unit nearest to it (the
    #    escort below then takes it; Claude moved a line 1 spear unit to line 2 as escort in all 14 such plans).
    gen = next((u for u in own.values() if u.get("general")), None)
    shock = sorted((e for e in his.values() if e.get("class") in SHOCK), key=lambda e: (not e.get("general"), e["id"]))

    def gap(a, b):
        if a.get("pos") and b.get("pos"):
            return abs(a["pos"][0] - b["pos"][0]) + abs(a["pos"][1] - b["pos"][1])
        return abs(o(a) - o(b))

    def plain(u):
        return foot(u) and u.get("arm") == "spears_and_pikes" and not u.get("block") and not u.get("pike")
    back = [u for u in own.values() if foot(u) and not u.get("block") and roles.get(u["id"]) == "line2"]
    front = [u for u in own.values() if plain(u) and roles.get(u["id"]) == "line1"]
    if shock and gen is not None and back and front and not any(plain(u) for u in back):
        s = min(front, key=lambda u: (gap(u, gen), u["id"]))
        w = min(back, key=lambda u: (gap(u, s), u["id"]))
        roles[s["id"]], roles[w["id"]] = "line2", "line1"

    # his foot for opposite pairs: spears, pikes and melee foot. His missile foot is left to the cavalry and focus.
    his_foot = sorted((e for e in his.values() if foot(e)), key=lambda e: e["id"])
    line1 = sorted((u for u in own.values() if foot(u) and roles.get(u["id"]) == "line1"), key=lambda u: u["id"])

    # 1. The block (pike or hoplite phalanx), else the strongest own foot, goes to his weakest foot it wins against
    #    or is even with; never on pikes (spears.5 PK1: no foot frontally on pikes; LV1: block never on a pike front).
    blocks = [u for u in line1 if u.get("block")]
    b = max(blocks or line1, key=lambda u: (_strength(u), u["id"])) if line1 else None
    bt = None
    if b is not None:
        cand = [e for e in his_foot if not e.get("pike") and res(b["id"], e["id"]) in GOOD]
        if cand:
            bt = min(cand, key=lambda e: (_strength(e), abs(o(b) - o(e)), e["id"]))["id"]
            pairs[b["id"]] = bt

    # 2. Pikes no own unit wins against: one own foot unit holds them off (PT1 hold_off: pins them by presence 22 m
    #    beyond contact, spears.6 PK2) and is paired opposite them; nobody attacks the pike front (spears.5). This is
    #    the only pair against an enemy the unit loses against. Line 1 first (opposite needs line1), else line 2.
    def winner(p):
        return any(res(a, p["id"]) in WIN for a in own)
    for p in sorted((e for e in his_foot if e.get("pike") and not winner(e)), key=lambda e: (-_strength(e), e["id"])):
        free1 = [u for u in line1 if u["id"] not in pairs and not u.get("block") and not crosses(u["id"], p["id"])]
        if free1:
            h = min(free1, key=lambda u: (abs(o(u) - o(p)), u["id"]))
            pairs[h["id"]] = p["id"]
        else:
            spare = [u for u in own.values() if foot(u) and not u.get("block") and u["id"] not in tasked
                     and roles.get(u["id"]) in ("line2", "reserve")]
            if not spare:
                continue
            h = min(spare, key=lambda u: (roles.get(u["id"]) != "line2", abs(o(u) - o(p)), u["id"]))
        tasks.append({"unit": h["id"], "action": "hold_off", "target": p["id"]})
        tasked.add(h["id"])

    # 3. The other line 1 foot: wins first, then even, the nearest first; never a "loses" pair, no block on pikes,
    #    no crossing pair (common.9: one own unit per enemy side, the engine flanks with the rest).
    cands = []
    for u in line1:
        if u["id"] in pairs:
            continue
        for e in his_foot:
            r = res(u["id"], e["id"])
            if r in GOOD and not (e.get("pike") and u.get("block")):
                cands.append((0 if r in WIN else 1, abs(o(u) - o(e)), u["id"], e["id"]))   # EL6: both win grades first
    for _r, _d, a, e in sorted(cands):
        if a not in pairs and e not in pairs.values() and not crosses(a, e):
            pairs[a] = e

    # 4. Escort: he has shock riders (cavalry or his mounted general) and own spare foot exists: one line 2 (else
    #    reserve) foot unit shields the own general (set_plan takes only line2 or reserve). Spears first (escort
    #    spears on the wing of his cavalry, battle_field), then the nearest to the general. No block unit (PKW1).
    esc = None
    if shock and gen is not None:   # LV5: no profile weighing here (spears.13: plain spears guard the general)
        spare = [u for u in own.values() if foot(u) and not u.get("block") and u["id"] not in tasked
                 and roles.get(u["id"]) in ("line2", "reserve")]
        if spare:
            def near(u):
                if u.get("pos") and gen.get("pos"):
                    return abs(u["pos"][0] - gen["pos"][0]) + abs(u["pos"][1] - gen["pos"][1])
                return abs(o(u) - o(gen))
            esc = min(spare, key=lambda u: (roles.get(u["id"]) != "line2", u.get("arm") != "spears_and_pikes",
                                            near(u), u["id"]))["id"]

    # 5. Cavalry tasks (posture attack only, field.5: the defender does not attack): missile and shock riders attack
    #    his missile foot first, then the rear of the unit the block fights (then_from rear). Never a task into a
    #    spear or pike front (cavalry.4, SP1): no missile foot to hit, no task (the hammer and HC1 lead them).
    mis = sorted((e for e in his.values() if e.get("arm") == "missile_foot"), key=lambda e: (-_strength(e), e["id"]))
    riders = sorted((u for u in own.values() if u.get("arm") == "cavalry" and not u.get("general")
                     and u.get("class") in RIDER_TASK), key=lambda u: (o(u), u["id"]))
    first = {}
    if posture == "attack" and mis and not (pf and SPF.riders_held(pf)):   # LV5: his riders clearly outclass ours
        for i, r in enumerate(riders):
            if r.get("class") == "missile_cav" and _jg1_ok(sit, r["id"]):
                continue   # JG1 (cavalry.19): his general first; no task, twai_javgeneral drives and re-checks it
            ok = [e for e in mis if res(r["id"], e["id"]) not in BAD_CAV]
            if not ok:
                continue
            t = ok[i % len(ok)]["id"]
            task = {"unit": r["id"], "action": "attack", "target": t}
            if bt and bt != t:
                task.update({"then": bt, "then_from": "rear"})
            tasks.append(task)
            first[r["id"]] = t

    # 6. Focus (LV4, owner field.11): his general first, then his missiles, the unit the block fights, the other foot
    #    (weakest first), the pikes, the rest. Focus is a score bonus only: the hammer pool holds bound or easy targets
    #    (flank_order pick), missile picks stay in range, line foot reads only the opposite pairs.
    eg = (sit.get("enemy_general") or {}).get("unit")
    focus = [eg] if eg in his else sorted(e["id"] for e in his.values() if e.get("general"))[:1]
    focus += [e["id"] for e in mis if e["id"] not in focus]
    if bt and bt not in focus:
        focus.append(bt)
    focus += [e["id"] for e in sorted((e for e in his_foot if not e.get("pike") and e["id"] not in focus),
                                      key=lambda e: (_strength(e), e["id"]))]
    focus += [e["id"] for e in sorted((e for e in his_foot if e.get("pike") and e["id"] not in focus),
                                      key=lambda e: (_strength(e), e["id"]))]
    focus += sorted(e["id"] for e in his.values() if e["id"] not in focus)

    # 7. general_hunt "missiles" with own missile units or javelin riders; hammer_side the side of the cavalry.
    hunt = "missiles" if any(u.get("missile") for u in own.values()) else "none"
    cav = [u for u in own.values() if u.get("arm") == "cavalry" and not u.get("general")]
    hs = ("left" if cav and all(o(u) < 0 for u in cav) else "right" if cav and all(o(u) > 0 for u in cav)
          else dp.get("hammer_side") or "both")
    if pf:   # LV5: with his riders clearly stronger and all on one wing, the hammer goes to the other wing
        hs = SPF.hammer_side(pf, hs, [o(e) for e in his.values() if SPF.rider(e) and e["id"] in off])

    # 8. LV5: hold back when weaker (PS1 posture stays, field.3): min_reserve counts units of role reserve, so without
    #    one the line 2 foot unit nearest the centre (no block, not the escort, no task) becomes the reserve.
    nres = int(dp.get("min_reserve") or 0)
    if pf:
        want = SPF.reserve(pf, sum(1 for u in own.values() if foot(u)), nres)
        have = sum(1 for r in roles.values() if r == "reserve")
        cand = sorted((u for u in own.values() if foot(u) and not u.get("block") and roles.get(u["id"]) == "line2"
                       and u["id"] != esc and u["id"] not in tasked), key=lambda u: (abs(o(u)), u["id"]))
        for u in cand[:max(0, want - have)]:
            roles[u["id"]] = "reserve"
        nres = min(want, have + len(cand))
    plan = {"intent": _intent(pairs, tasks, b, bt, esc, shock, first, posture), "keep_plan": False, "posture": posture}
    for k in ("anchor", "face"):
        if dp.get(k):
            plan[k] = [float(v) for v in dp[k]]
    plan["roles"] = [{"unit": u, "role": r} for u, r in sorted(roles.items())]
    plan["hammer_side"] = hs
    plan["min_reserve"] = nres
    plan["opposite"] = [{"unit": a, "enemy": e} for a, e in sorted(pairs.items())]
    if esc:
        plan["escort"] = esc
    plan["focus"] = focus
    plan["general_hunt"] = hunt
    plan["tasks"] = tasks
    return plan


def _intent(pairs, tasks, b, bt, esc, shock, first, posture):
    """One short English sentence like Claude's intent."""
    parts = []
    if b is not None and bt:
        s = "%s breaks %s" % (b["id"], bt)
        rider = next((t for t in tasks if t["action"] == "attack" and t.get("then") == bt), None)
        if rider:
            s += " with %s in its rear after it attacks %s" % (rider["unit"], rider["target"])
        parts.append(s)
    for t in tasks:
        if t["action"] == "attack" and not (bt and t.get("then") == bt):
            parts.append("%s attacks %s first" % (t["unit"], t["target"]))
    for t in tasks:
        if t["action"] == "hold_off":
            parts.append("%s holds off the pikes %s without attacking" % (t["unit"], t["target"]))
    held = {t["unit"] for t in tasks if t["action"] == "hold_off"}
    for a, e in sorted(pairs.items()):
        if a not in held and not (b is not None and a == b["id"]):
            parts.append("%s takes %s" % (a, e))
    if esc:
        parts.append("%s shields the general against %s" % (esc, ", ".join(e["id"] for e in shock[:2])))
    if not parts:
        return "Local plan: form a line and %s." % ("advance and attack" if posture == "attack" else "hold the position")
    return "; ".join(parts) + "."


# ---------------------------------------------------------------- 3. hook body (Commander.tick, level easy)

def plain_field(tac):
    """(True, "") in a plain field battle, else (False, why). Kind "field" from twai_prebattle.txt only (not ambush,
    settlement or village, siege, naval, not unknown), no city, village or fort model, no siege known or detected and
    no sea battle (twai_command.field, as CMD1 to CMD9). Fix 24.11.: only pb.battle_type "land_normal" (the only
    campaign type of plain field battles in all sessions). Tactician.battle_kind maps any unknown battle_type to kind
    "field", and a river crossing has its own type (db battle_types: river_crossing_battle), so any other type is
    skipped and step logs the real string. A sally out (SO1 turns a siege or settlement on open ground into a field
    battle, common.3, battle_type "land_sally") is skipped too: a village whose houses the engine does not know looks
    like open ground (battle_settlement), so it is no plain field battle for LV1."""
    b = tac.battle or {}
    if b.get("kind") != "field":
        return False, "battle kind %s" % (b.get("kind") or "unknown")
    if b.get("fort"):   # FORT1: a fort battle (fortify stance) has its own plan
        return False, "a fort battle"
    sally_open = __import__("twai_battlefield").open_sally(b)   # SO1b: a sally on open ground is a plain field battle
    if (b.get("sally") or b.get("campaign_kind") not in (None, "field")) and not sally_open:
        return False, "a sally out, the campaign said %s" % (b.get("campaign_kind") or "?")
    if b.get("battle_type") != "land_normal" and not sally_open:
        return False, "battle type %s, maybe a river crossing" % (b.get("battle_type") or "unknown")
    if getattr(tac, "city", None) is not None:
        return False, "a settlement map"
    try:
        import twai_command as CMD
        if not CMD.field(tac):
            return False, "a siege or sea battle"
    except Exception:  # noqa
        return False, "battle type check failed"
    return True, ""


def special(tac, st):
    """The local start plan of a battle that is no plain field battle: (plan, kind, tag) for an ambush (AM1), a village
    (VIL1), a fort (FORT1) or a river battle with known crossings (RIV1), in this order; (None, None, None) when none
    fits (sieges, sea battles: the default plan and the siege module lead). Used by step (level easy) and LV6b."""
    amp = __import__("twai_ambush2").local_plan(tac, st)   # AM1: an ambush battle gets its own start plan
    if amp:
        return amp, "ambush", "AM1"
    vp = __import__("twai_village").local_plan(tac, st)   # VIL1: a village battle, own plan
    if vp:
        return vp, "village", "VIL1"
    fp = __import__("twai_fort").local_plan(tac, st)   # FORT1: a fort battle, own plan
    if fp:
        return fp, "fort", "FORT1"
    rp = __import__("twai_river").local_plan(tac, st)   # RIV1: a river battle with known crossings: own plan
    if rp:
        return rp, "river", "RIV1"
    return None, None, None


def step(cmdr, st):
    """Once per battle at level easy: situation, decide, tac.set_plan, log, plan log record. True when a plan was set.
    The gate is the level, not no_claude: level hard after two Claude failures stays as it was."""
    if not LP1_ON or getattr(cmdr, "level", None) != "easy":
        return False
    s = cmdr.__dict__.setdefault("_lp1", {"done": False, "t0": None, "n": 0})
    if s["done"]:
        if s.get("set"):   # LV2: local reviews after the local start plan (twai_localreview.py, switch LR1_ON)
            __import__("twai_localreview").step(cmdr, st)
        else:   # LR1 fix 15.12.: no plain field battle (village, siege, fort ...): the events answered locally
            __import__("twai_localevent").step(cmdr, st)
        return False
    tac = cmdr.tac
    try:
        if tac.plan is None or not tac.own(st) or not tac.foes(st):
            return False    # the tactician steps once first (start men for the power values, default plan)
        now = st.get("tick") or 0
        s["t0"] = now if s["t0"] is None else s["t0"]
        if not _sp().all_seen(st) and now - s["t0"] < LP1_SEEN_WAIT_S:
            return False
        s["done"] = True
        ok, why = plain_field(tac)
        if not ok:
            cmdr.log("LP1: no local start plan (%s), the default plan leads" % why)
            sp, kind, tag = special(tac, st)   # AM1, VIL1, FORT1, RIV1 (LV6b reuses it at levels normal and hard)
            if sp:
                answer = json.loads(json.dumps(sp))
                warn = tac.set_plan(sp, st)
                s["n"] += 1
                cmdr.log("LP1: local %s start plan (%s): %s" % (kind, tag, answer["intent"]))
                _record(cmdr, st, {"kind": kind, "ai": (tac.battle or {}).get("ai")}, answer, warn, s["n"])
                return True
            return False
        sit = situation(tac, st)
        plan = decide(sit)
        answer = json.loads(json.dumps(plan))   # set_plan changes the plan it gets; the log keeps the answer
        warn = tac.set_plan(plan, st)
        s["n"] += 1
        cmdr.log("LP1: local start plan: %s" % answer.get("intent", ""))
        line, prof = __import__("twai_sitprofile").log_line(sit, "start")   # LV5
        if line:
            cmdr.log(line)
            sit = dict(sit, profile=prof)   # the plans log record keeps the raw values
        for w in warn:
            cmdr.log("LP1:    Note: " + w)
        _record(cmdr, st, sit, answer, warn, s["n"])
        s["set"] = True    # LV2: from the next tick on the local reviews run (done branch above)
        return True
    except Exception as ex:  # noqa
        s["done"] = True
        cmdr.log("LP1 error: %s: %s (the default plan leads)" % (type(ex).__name__, ex))
        return False


def _record(cmdr, st, sit, answer, warn, n):
    """One plans log line as Commander.collect writes it, plus source "local" and the situation."""
    path = getattr(cmdr, "plan_log", None)
    if not path:
        return
    rec = {"plan": n, "time": time.strftime("%H:%M:%S"), "asked_tick": st.get("tick"), "tick": st.get("tick"),
           "latency": 0.0, "why": [WHY], "briefing": "", "answer": answer, "warnings": list(warn),
           "tokens": {"cache_read_input_tokens": None, "cache_creation_input_tokens": None, "output_tokens": None},
           "source": "local", "situation": sit}
    append_json_line(path, rec)   # P2b T17 M7
