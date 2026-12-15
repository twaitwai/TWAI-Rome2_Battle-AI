"""twai_startplan.py - Package S (2026-11-10): Claude sets the battle order at the start of a field battle.

Behind twai_tactics.STARTPLAN_ON (default True; level easy never uses it). Parts:
  1. Prompt: one system prompt per battle type and side from rules_common.md + strategy_<type>.md (build_system_prompt).
  2. Start briefing: START PLAN DATA (enemy general, facing, forces by arm, both lines left to right, matchup table,
     default plan) - start_text.
  3. Start answer: opposite, escort, focus, general_hunt (schema, apply) and their use as plan values only:
     order of the first line (line_order), pairing bonus (pair_bonus), focus bonus for hammer and missiles
     (focus_bonus, missile_focus_m), escort place (escort_groups, general_spot, escort_pref), never fewer line2 and
     reserve units than the default plan (apply).
The module gets the tactician as an argument (no import of twai_tactics: no cycle).
"""

import twai_tripwire as TRIP   # P2b tripwires (log only)
import copy
import math
import os

import twai_posture as PO   # F1: start posture by power ratio
import twai_groundfx as GX   # TR1: ground and height in the matchup verdict (switch twai_terrainmap.TR1_ON)
import twai_terrainmap as TM
import twai_genfind as GF   # NG1: armies without a general (settlement garrison)
import twai_retreat as RW   # RW1: leave the field only by withdraw (prompt note, schema action)
import twai_streetnet as SNN   # SN3b: street net prompt note and schema (via knots, route auto)
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)
import twai_grouporder as GO   # ADV7c: group answer schema (switch GO.ADV7_ON)
import twai_groupprompt as GPR   # ADV7p: group system prompt (switch twai_grouporder.ADV7_ON)
import twai_promptnum as PN   # P3: engine constants written as {{NAME}} in the prompt files

FIELD_KINDS = (None, "field", "ambush", "settlement")
HUNTS = ("missiles", "cavalry_first", "none")
PAIR_BONUS = 25.0          # update_assign: score bonus for Claude's opposite pair (the base score is about -30 .. +60)
FOCUS_HAMMER = (40.0, 28.0, 18.0, 10.0)   # flank_order pick: bonus for focus rank 1, 2, 3, 4 and later
FOCUS_MISSILE_M = (80.0, 55.0, 35.0, 20.0)  # missile targets: metres taken off the distance for focus rank 1 ...
HUNT_HAMMER = 45.0         # general_hunt cavalry_first: bonus for his bound cavalry (E1.1 last)
HUNT_MISSILE_M = 90.0      # general_hunt missiles / cavalry_first: E1.1 for missiles and javelin cavalry
ESCORT_BACK_M = 30.0       # the general stands this far behind the escort, away from the enemy cavalry
ESCORT_OUT_M = 15.0        # the escort stands this far outside the end of the first line, at the depth of line 2
ESCORT_BOUND_S = 5         # fix 18.11. (field): the escort is released after all enemy cavalry is bound this long ...
ESCORT_BACK_S = 10         # ... and returns to its slot after enemy cavalry has been free this long
VERDICT_WIN = 8.0          # matchup score above: wins, below -VERDICT_WIN: loses, between: even
CATCH_RATIO = 1.2          # can catch: the enemy runs at most this many times as fast (twai_tactics.CHASE_SPEED_RATIO)
WAIT_S = 25.0              # the army holds its deployment place at most this long after battle start for the start plan
PROMPT3_ON = True          # PROMPT3 (owner 25.11.): a prompt line is sent once (both siege files); escort check in apply

LEVEL_TEXT = {
    "normal": "Level normal: at the start you set the battle order (START PLAN DATA); later you are asked at big events "
              "and for a review about every 4 minutes.",
    "hard": "Level hard: at the start take a few seconds for the estimate of the situation (five questions) and give a "
            "complete start plan; later you are asked at big events and for a review about every 4 minutes.",
}

INSTRUCTIONS = """You are the commander of one army in a real-time battle of Total War: Rome II with the mod Divide et Impera.
Your units have ids starting with A, the player's with E. Each message gives you the situation in English: every unit with
its real stats, the commanders' skills and traits, and sometimes a terrain map. You give a battle plan; a tactical engine
carries it out. Answer every message in the required JSON format. Keep the intent short."""


# ---------------------------------------------------------------- 1. prompt

def prompt_lines(path):
    """'## ' titles and '- ' lines of a prompt file ('* ' lines and all other lines are not sent)."""
    out = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            for l in f:
                l = l.rstrip()
                if l.startswith("## "):
                    out += ["", l[3:].strip().upper() + ":"]
                elif l.startswith("- "):
                    out.append(l)
    except OSError:
        return []
    return out


def _no_empty_titles(lines):
    """prompt_lines output without the titles (and their blank line) that no '- ' line follows any more."""
    out = []
    for i, l in enumerate(lines):
        if l and not l.startswith("- "):
            nxt = next((x for x in lines[i + 1:] if x), None)
            if nxt is None or not nxt.startswith("- "):
                if out and out[-1] == "":
                    out.pop()
                continue
        out.append(l)
    return out


def strategy_files(kind, ai):
    """Strategy files for the battle type and side (kind from twai_tactics.battle_kind, None = unknown: field)."""
    if kind == "siege":
        return {"defender": ["strategy_siege_def.md"], "attacker": ["strategy_siege_att.md"]}.get(
            ai, ["strategy_siege_def.md", "strategy_siege_att.md"])
    if kind == "naval":
        return ["strategy_naval.md"]
    if kind in ("ambush", "settlement"):
        return ["strategy_field.md", "strategy_%s.md" % kind]
    if kind == "fort":   # FORT1: a fort is held and taken like a village, plus the fort note
        return ["strategy_field.md", "strategy_settlement.md", "strategy_fort.md"]
    return ["strategy_field.md"]


def build_system_prompt(level, battle, here):
    """System prompt of package S: short instructions, the level block, rules_common.md and the strategy files of the
    battle type. battle = twai_tactics.battle_kind() result or None."""
    kind = (battle or {}).get("kind")
    ai = (battle or {}).get("ai")
    parts = [INSTRUCTIONS, "", LEVEL_TEXT.get(level, LEVEL_TEXT["normal"]), "", "GAME RULES (always true):"]
    parts += prompt_lines(os.path.join(here, "rules_common.md"))
    files = strategy_files(__import__("twai_fort").prompt_kind(battle), ai)   # VIL1b village: settlement prompt; FORT1 fort
    parts += ["", "TACTICAL ADVICE (%s):" % ", ".join(f[:-3] for f in files)]
    seen = set()
    for f in files:
        lines = prompt_lines(os.path.join(here, f))
        if PROMPT3_ON and seen:   # PROMPT3: a line an earlier strategy file already sent is not sent again
            lines = _no_empty_titles([l for l in lines if l not in seen])
        seen.update(l for l in lines if l.startswith("- "))
        parts += lines
    text = SNN.adapt_prompt(RW.adapt_prompt(PN.fill("\n".join(parts) + "\n")), kind)   # RW1: withdraw only; SN3b: streets
    return GPR.adapt_prompt(text, battle, here), files   # ADV7p: group prompt (twai_grouporder.ADV7_ON)


def _no_escort(tac, u):
    """PROMPT3: cavalry, pikes and hoplites (spear phalanx) never escort the general (cavalry.9, spears.13)."""
    try:
        if _T(tac).is_cav(tac.db.role_of(u)):
            return True
        import twai_pikes as PK
        return bool(PK.pike(tac.db, u["type"]) or PK.label(tac.db, tac.db.get(u["type"]) or {}) == "spear phalanx")
    except Exception:  # noqa
        return False


def is_field(tac):
    """Start plan only in field-like battles (field, ambush, unknown); not in sieges and villages (a village is a village,
    kind siege or settlement alike, owner 12.12.; the prompt files still follow the kind, see strategy_files)."""
    return ((tac.battle or {}).get("kind") in FIELD_KINDS and not (tac.siege_known_def() or tac.siege_known_att())
            and not __import__("twai_engineposture").village_kind(tac))


# ---------------------------------------------------------------- helpers (no import of twai_tactics)

def _T(tac):
    """The tactician's module (twai_tactics) without importing it here."""
    import sys
    return sys.modules[type(tac).__module__]


from twai_unitq import xz_pos as _pos


from twai_unitq import dist_pt as _dist


def _norm(dx, dz):
    d = math.hypot(dx, dz)
    return (dx / d, dz / d) if d > 1e-6 else (0.0, 1.0)


def _cent(units):
    us = list(units)
    if not us:
        return (0.0, 0.0)
    return (sum(u["x"] for u in us) / len(us), sum(u["z"] for u in us) / len(us))


def frame(tac, st):
    """(own centre, forward unit vector to the enemy, right unit vector) as seen from the own army."""
    own = tac.own(st)
    foes = [e for e in VI.units(tac, st) if e["side"] == "E" and e["kind"] != "ship" and tac.alive(e)]   # VIS1
    mc = _cent(own)
    fc = _cent(foes) if foes else (mc[0], mc[1] + 300.0)
    fwd = _norm(fc[0] - mc[0], fc[1] - mc[1])
    return mc, fwd, (fwd[1], -fwd[0])


from twai_unitq import lat_of as lat_of   # P2b T15 M6


def arm(tac, u):
    """Arm of a unit for FORCES."""
    T = _T(tac)
    r = tac.db.role_of(u)
    if tac.is_general(u):
        return "generals"
    if r in ("elephant", "chariot"):
        return "elephants and chariots"
    if r == "artillery":
        return "artillery"
    if T.is_cav(r):
        return "cavalry"
    if r in ("missile_inf", "javelin_inf"):
        return "missile foot"
    if T.is_spear(tac.db.get(u["type"]), r):
        return "spears and pikes"
    return "melee foot"


ARMS = ("spears and pikes", "melee foot", "missile foot", "cavalry", "generals", "elephants and chariots", "artillery")


def verdict(tac, a, e):
    """(wins | even | loses | never, can catch y | n) of own unit a frontally against enemy e."""
    T = _T(tac)
    db = tac.db
    ra, re_ = db.role_of(a), db.role_of(e)
    da, de = db.get(a["type"]), db.get(e["type"])
    s = T.matchup(db, a, ra, e, re_)
    if TM.TR1_ON:   # TR1: ground under both and the height difference (START PLAN DATA and LV1 MATCHUP)
        s += GX.delta(tac, a, e)
    if (T.is_cav(ra) or tac.is_general(a)) and T.is_spear(de, re_) and not T.is_cav(re_):
        v = "never"            # cavalry and the general never into the front of spears or pikes
    else:
        v = "wins" if s > VERDICT_WIN else ("loses" if s < -VERDICT_WIN else "even")
        import twai_pikes as PK   # PK1: real pikes by weapon or pike phalanx ability, not the role pike_inf
        pk_a, pk_e = (PK.pike(db, a["type"]), PK.pike(db, e["type"])) if PK.PK1_ON else (
            ra == "pike_inf", re_ == "pike_inf")
        if pk_e and not T.is_cav(ra):
            # a pike phalanx is almost unbeatable from the front (rules_common.md, strategy.md "Phalanx and pike armies")
            v = "even" if (pk_a and v != "loses") else "loses"
    sa, se = da.get("speed_run") or 3.0, de.get("speed_run") or 3.0
    return v, "y" if sa * CATCH_RATIO >= se else "n"


def facing_word(e, mc):
    b = e.get("bearing")
    if b is None:
        return "facing unknown"
    r = math.radians(b)
    f = (math.sin(r), math.cos(r))
    to = _norm(mc[0] - e["x"], mc[1] - e["z"])
    c = max(-1.0, min(1.0, f[0] * to[0] + f[1] * to[1]))
    ang = math.degrees(math.acos(c))
    if ang <= 45:
        return "faces you"
    if ang >= 135:
        return "back to you"
    side = f[0] * to[1] - f[1] * to[0]
    return "side to you (%s flank towards you)" % ("right" if side > 0 else "left")


# ---------------------------------------------------------------- 2. start briefing

def start_text(tac, st):
    """START PLAN DATA for the first briefing of a field battle (list of lines)."""
    T = _T(tac)
    own = tac.own(st)
    foes = tac.foes(st)
    alle = [e for e in VI.units(tac, st) if e["side"] == "E" and e["kind"] != "ship" and tac.alive(e)]   # VIS1
    if not own or not foes:
        return []
    mc, fwd, right = frame(tac, st)
    out = ["", "START PLAN DATA (computed by the engine; left and right as seen from your army looking at the enemy):"]
    gen = next((e for e in alle if tac.is_general(e) and e["id"].endswith("1.1")), None) or next(
        (e for e in alle if tac.is_general(e)), None)
    if gen is None:
        out.append("ENEMY GENERAL: not on the field (routed, dead or not yet arrived).")
    else:
        d = tac.db.get(gen["type"])
        others = [e for e in alle if e["id"] != gen["id"]]
        near = min(others, key=lambda e: _dist(_pos(e), _pos(gen))) if others else None
        line = [e for e in foes if e["id"] != gen["id"]]
        fc = _cent(line) if line else _pos(gen)
        depth = (gen["x"] - fc[0]) * fwd[0] + (gen["z"] - fc[1]) * fwd[1]
        ls = sorted(lat_of(_pos(e), mc, right) for e in foes)
        gl = lat_of(_pos(gen), mc, right)
        where = ("%.0f m behind his line" % depth if depth > 40 else "%.0f m in front of his line" % -depth if depth < -40
                 else "left end of his line" if gl <= ls[0] + 1 else "right end of his line" if gl >= ls[-1] - 1
                 else "inside his line")
        mis = [u for u in own if T.is_missile(tac.db.role_of(u))]
        mt = ", ".join("%s (%s %s m)" % (u["id"], (tac.db.get(u["type"]).get("missile") or {}).get("type") or "missile",
                                         (tac.db.get(u["type"]).get("missile") or {}).get("range") or u.get("range") or "?")
                       for u in mis) or "none"
        out.append("ENEMY GENERAL (the player's general): %s %s, %s, %d men at (%.0f,%.0f), %s; nearest other enemy %s; "
                   "nearest own unit %s %.0f m. Your missile units and javelin cavalry: %s." % (
                       gen["id"], d.get("name") or gen["type"], tac.db.role_of(gen), gen["men"], gen["x"], gen["z"], where,
                       ("%s %.0f m" % (near["id"], _dist(_pos(near), _pos(gen)))) if near else "none",
                       min(own, key=lambda u: _dist(_pos(u), _pos(gen)))["id"],
                       min(_dist(_pos(u), _pos(gen)) for u in own), mt))
    out.append("ENEMY FACING: " + "; ".join("%s %s" % (e["id"], facing_word(e, mc)) for e in sorted(foes, key=lambda u: u["id"])) + ".")
    fl = []
    for a in ARMS:
        mine = [u for u in own if arm(tac, u) == a]
        his = [e for e in alle if arm(tac, e) == a]
        if mine or his:
            def side(us):
                return ("%d men (power %.0f)" % (sum(u["men"] for u in us), sum(tac.power(u) for u in us))) if us else "none"
            fl.append("%s yours %s, his %s" % (a, side(mine), side(his)))
    pm = sum(tac.power(u) for u in own if arm(tac, u) in ("cavalry", "generals"))
    ph = sum(tac.power(e) for e in alle if arm(tac, e) in ("cavalry", "generals"))
    fl.append("cavalry with generals: your power %.1f times his" % (pm / ph) if ph else "cavalry with generals: he has none")
    out.append("FORCES by arm (power = %s): " % __import__("twai_strength").words() + "; ".join(fl) + ".")   # STR1b
    out += __import__("twai_fort").start_lines(tac, st)   # FORT1: palisade, gaps and the engine's fort play
    out += __import__("twai_deployables").start_lines(tac, st)   # DPL2: kinds and counts of deployables of both sides

    def row(units):
        c = _cent(units)
        parts = []
        for u in sorted(units, key=lambda u: lat_of(_pos(u), mc, right)):
            dp = (u["x"] - c[0]) * fwd[0] + (u["z"] - c[1]) * fwd[1]
            parts.append("%s %+.0f%s" % (u["id"], lat_of(_pos(u), mc, right), (" (%.0f m back)" % -dp) if dp < -40 else ""))
        return ", ".join(parts)
    out.append("LINES left to right (metres left - or right + of the centre of your army): yours %s; his %s." % (
        row(own), row(foes)))
    es = sorted(foes, key=lambda e: lat_of(_pos(e), mc, right))
    import twai_elstrength as ES   # EL6: 5 grades (wins clearly ... loses clearly), wider cells; off = as before
    vf, cw = (ES.verdict, "%-16s") if ES.EL6_ON else (verdict, "%-10s")
    out.append("MATCHUP (your unit frontally against his: %s, never = never frontally; can catch him y or n):" % (
        "wins clearly, wins, even, loses, loses clearly" if ES.EL6_ON else "wins, even, loses"))
    out.append("       " + "".join(cw % e["id"] for e in es))
    for a in sorted(own, key=lambda u: u["id"]):
        out.append("  %-5s" % a["id"] + "".join(cw % ("%s,%s" % vf(tac, a, e)) for e in es))
    dp = tac.default_plan(st)
    if PO.F1_ON:
        PO.apply(tac, st, dp)   # F1: posture of the DEFAULT PLAN by power ratio (never Claude's plan)
    n = sum(1 for r in dp["roles"] if r["role"] in ("line2", "reserve"))
    out.append("DEFAULT PLAN (runs until your answer; line2 + reserve at least %d): roles %s; hammer_side %s; posture %s." % (
        n, ", ".join("%s=%s" % (r["unit"], r["role"]) for r in sorted(dp["roles"], key=lambda r: r["unit"])),
        dp.get("hammer_side"), dp.get("posture")))
    return out


# ---------------------------------------------------------------- 3. start answer: schema and plan values

def state(tac):
    """Plan values of the start plan on the tactician (created on first use)."""
    sp = getattr(tac, "sp", None)
    if sp is None:
        sp = tac.sp = {"opposite": {}, "escort": None, "focus": [], "hunt": "none", "order": None, "told": set()}
    return sp


def ability_names(tac):
    """Ability names (as Claude says them) the general really has."""
    import sys
    GA = sys.modules[type(tac.gabil).__module__]
    return sorted(n for n, keys in GA.NAMES.items() if any(k in tac.gabil.avail for k in keys))


def schema(tac):
    """Answer schema of package S: BATTLEPLAN_SCHEMA plus opposite, escort, focus, general_hunt; abilities only those
    the general has (none: no ability action)."""
    T = _T(tac)
    s = copy.deepcopy(T.BATTLEPLAN_SCHEMA)
    p = s["properties"]
    p["opposite"] = {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                "required": ["unit", "enemy"],
                                                "properties": {"unit": {"type": "string"}, "enemy": {"type": "string"}}}}
    p["escort"] = {"type": "string"}
    p["focus"] = {"type": "array", "items": {"type": "string"}}
    p["general_hunt"] = {"type": "string", "enum": list(HUNTS)}
    d = p["directives"]["items"]["properties"]
    names = ability_names(tac)
    if names:
        d["ability"]["enum"] = names
    else:
        d.pop("ability", None)
        d["action"]["enum"] = [a for a in d["action"]["enum"] if a != "ability"]
    if GF.no_general(tac):   # NG1: army without a general: no role general in the schema
        GF.strip_schema(s)
    s = __import__("twai_plancheck").schema(SNN.adapt_schema(RW.adapt_schema(s)))   # RW1 withdraw; SN3b via; PT3 tasks
    return GO.schema(tac, s)   # ADV7c: the group answer schema (twai_grouporder.ADV7_ON, plain field battles)


def apply(tac, plan, st, roles):
    """New plan (keep_plan false or the default plan): take over opposite, escort, focus, general_hunt and keep at least
    as many line2 and reserve units as the default plan. Changes roles in place. Returns warnings for Claude."""
    T = _T(tac)
    warn = []
    sp = state(tac)
    by = st["by_id"]
    dflt = {r["unit"]: r["role"] for r in tac.default_plan(st)["roles"]}
    need = sum(1 for r in dflt.values() if r in ("line2", "reserve"))
    have = sum(1 for r in roles.values() if r in ("line2", "reserve"))
    if have < need:
        back = [u for u, r in roles.items() if r == "line1" and dflt.get(u) in ("line2", "reserve")]
        if len(back) < need - have:
            inf = sorted((u for u, r in roles.items() if r == "line1" and u not in back),
                         key=lambda u: (tac.db.get(by[u]["type"]).get("melee_attack", 8)
                                        + tac.db.get(by[u]["type"]).get("melee_defence", 8)))
            back += inf[:need - have - len(back)]
        for u in back[:need - have]:
            roles[u] = dflt.get(u) if dflt.get(u) in ("line2", "reserve") else "line2"
            warn.append("%s back to %s: the plan may not have fewer line2 and reserve units than the default plan (%d)"
                        % (u, roles[u], need))
    if plan.get("opposite") is None and plan.get("escort") is None and plan.get("focus") is None \
            and plan.get("general_hunt") is None:
        return warn            # default plan or an old-style answer: the start values stay as they are
    foes = {e["id"]: e for e in VI.units(tac, st) if e["side"] == "E" and e["kind"] != "ship" and tac.alive(e)}   # VIS1
    opp = {}
    for p in plan.get("opposite") or []:
        u, e = p.get("unit"), p.get("enemy")
        if roles.get(u) != "line1":
            warn.append("opposite %s-%s discarded: %s is not in line1" % (u, e, u))
        elif e not in foes:
            warn.append("opposite %s-%s discarded: %s is no fighting enemy unit" % (u, e, e))
        elif e in opp.values():
            warn.append("opposite %s-%s discarded: %s already has an opposite" % (u, e, e))
        else:
            opp[u] = e
    esc = plan.get("escort")
    if esc in (None, "", "none"):
        esc = None
    elif esc not in by or by[esc]["side"] != "A" or not tac.alive(by[esc]) or roles.get(esc) not in ("line2", "reserve"):
        warn.append("escort %s discarded: it must be an own line2 or reserve unit" % esc)
        esc = None
    elif PROMPT3_ON and _no_escort(tac, by[esc]):
        warn.append("escort %s discarded: the escort is a plain spear unit, never cavalry, pikes or hoplites" % esc)
        esc = None
    focus = []
    for e in plan.get("focus") or []:
        if e in foes and e not in focus:
            focus.append(e)
        elif e not in foes:
            warn.append("focus %s discarded: no fighting enemy unit" % e)
    hunt = plan.get("general_hunt") if plan.get("general_hunt") in HUNTS else "none"
    sp.update(opposite=opp, escort=esc, focus=focus, hunt=hunt, order=None)
    tac.log("Start plan: opposite %s | escort %s | focus %s | general_hunt %s" % (
        ", ".join("%s-%s" % kv for kv in sorted(opp.items())) or "-", esc or "-", ", ".join(focus) or "-", hunt))
    return warn


def line_order(tac, g, st):
    """Order of the first line (left to right) from the lateral places of Claude's opposite enemies, taken once at the
    first battle step after the plan came (late moves of the player do not change it). Sets g["order"] for
    twai_exec.compute_slots; units without a pair keep their places."""
    sp = state(tac)
    if not sp["opposite"]:
        return
    if sp["order"] is None:
        _, lat = tac.axes()
        by = st["by_id"]
        pairs = [(u, e) for u, e in sp["opposite"].items() if u in by and e in by]
        pairs.sort(key=lambda ue: tac.lat_of(by[ue[1]], tac.anchor, lat))
        sp["order"] = [u for u, _e in pairs]
        tac.log("Start plan: first line left to right %s (opposite %s)" % (
            ", ".join(sp["order"]), ", ".join("%s-%s" % ue for ue in pairs)))
    order = [u for u in sp["order"] if u in g["units"]]
    if len(order) >= 2:
        g["order"] = order


def pair_bonus(tac, u, e):
    """update_assign: bonus for Claude's opposite pair."""
    return PAIR_BONUS if state(tac)["opposite"].get(u["id"]) == e["id"] else 0.0


def _rank(sp, eid, table):
    if eid not in sp["focus"]:
        return 0.0
    k = sp["focus"].index(eid)
    return table[min(k, len(table) - 1)]


def _enemy_general(tac, e):
    return e["side"] == "E" and tac.is_general(e)


def focus_bonus(tac, u, e, foes):
    """Hammer (flank_order pick): bonus for focus ids and, with general_hunt cavalry_first, his cavalry first
    (E1.1 once his other cavalry is gone); with general_hunt missiles, javelin cavalry goes for E1.1 first.
    The pick pool still holds only bound or easy targets."""
    sp = state(tac)
    v = _rank(sp, e["id"], FOCUS_HAMMER)
    v += __import__("twai_advhint").hammer_v(tac, u, e)   # ADV45: javelin riders, Claude's target as a hint
    hunt = sp["hunt"]
    if hunt == "cavalry_first" and tac.is_cav_unit(e):
        others = [x for x in foes if x["id"] != e["id"] and tac.is_cav_unit(x) and not _enemy_general(tac, x)]
        if not _enemy_general(tac, e) or not others:
            v += HUNT_HAMMER
    elif hunt == "missiles" and _enemy_general(tac, e) and tac.db.role_of(u) == "missile_cav":
        v += HUNT_HAMMER
    return v + __import__("twai_missiletarget").general_v(tac, u, e, hunt)   # MTP1: missile riders, his general a little


def missile_focus_m(tac, u, e, foes=None):
    """Missile targets: metres taken off the distance for focus ids and, with general_hunt missiles or cavalry_first,
    for the enemy general within reach; EL6: fire arrows on an elephant among his units (needs foes)."""
    sp = state(tac)
    m = _rank(sp, e["id"], FOCUS_MISSILE_M)
    m -= __import__("twai_shieldside").pick_pen(tac, u, e)   # MSH1: a shield facing the shooter counts as metres more
    m += __import__("twai_missiletype").type_m(tac, u, e)   # MTY1: javelin, sling, bow prefer their classes
    if foes:
        import twai_elstrength as ES   # EL6 (switch ES.EL6_ON inside fire_m)
        m += ES.fire_m(tac, u, e, foes)
        m += __import__("twai_slingele").sling_m(tac, u, e, foes)   # SLE1: slings on free elephants
        m += __import__("twai_advhint").missile_m(tac, u, e)   # ADV45: Claude's target as a hint
    if sp["hunt"] in ("missiles", "cavalry_first") and _enemy_general(tac, e):
        rng = (tac.db.get(u["type"]).get("missile") or {}).get("range") or u.get("range") or 120
        if _dist(_pos(u), _pos(e)) <= rng + 40:
            m += HUNT_MISSILE_M
    return m + __import__("twai_missiletarget").general_m(tac, u, e, sp["hunt"])   # MTP1: his general in range a little


def _escort(tac, st, foes):
    """(escort unit, enemy cavalry) while the escort has a job, else (None, [])."""
    sp = state(tac)
    uid = sp["escort"]
    u = st["by_id"].get(uid) if uid else None
    if u is None or not tac.alive(u) or tac.roles.get(uid) not in ("line2", "reserve"):
        return None, []
    cav = [e for e in foes if tac.is_cav_unit(e)]
    if cav and __import__("twai_plantask").field(tac):   # fix 18.11. (owner, field): no job while his cavalry is
        own, now = tac.own(st), st.get("tick") or 0      # bound in melee, routs or is gone (free for H2b, SU1, line 2)
        by = __import__("twai_plantask").binders(tac, own)   # fix 19.11.: a rider only on the general is not bound
        free = [e for e in cav if not TRIP.rt(e, "T01-506", "twai_startplan._escort") and not tac.contacts(e, by)]
        h = tac.__dict__.setdefault("_esc_h", {"off": False, "t": now})   # hysteresis: released?, since when steady
        if bool(free) != h["off"]:
            h["t"] = now     # the current state still holds
        elif now - h["t"] >= (ESCORT_BACK_S if h["off"] else ESCORT_BOUND_S):
            h["off"], h["t"] = not h["off"], now
        cav = [] if h["off"] else (free or cav)
    return (u, cav) if cav else (None, [])


def escort_groups(tac, st, foes, line1, fwd, lat, used):
    """The escort stands on the wing of his cavalry at the depth of the second line, facing his cavalry. Not while it
    is in melee, relieves, retreats or has a job already (used): then the tactician's reflexes lead it."""
    u, cav = _escort(tac, st, foes)
    if u is None or u["id"] in used or u["id"] in tac.relief.values() or u["id"] in tac.retreating \
            or tac.contacts(u, foes):
        return []
    cc = _cent(cav)
    s = 1.0 if tac.lat_of({"x": cc[0], "z": cc[1]}, tac.anchor, lat) >= 0 else -1.0
    half = tac.line_halfwidth(line1, tac.anchor, lat)
    T = _T(tac)
    base = tac.front_ref if (tac.phase in ("engage", "pursuit") and tac.front_ref is not None) else tac.anchor
    back = T.LINE2_ENGAGE_BACK if base is not tac.anchor else T.LINE2_BACK
    spot = (base[0] + lat[0] * s * (half + ESCORT_OUT_M) - fwd[0] * back,
            base[1] + lat[1] * s * (half + ESCORT_OUT_M) - fwd[1] * back)
    g = tac.line_group("Escort %s" % u["id"], [u], spot, 40.0)
    g["face"] = [cc[0], cc[1]]
    tac.notes[u["id"]] = "Escort: shields the general on the %s wing against %s" % (
        "right" if s > 0 else "left", ", ".join(e["id"] for e in cav[:3]))
    used.add(u["id"])
    return [g]


def general_spot(tac, st, g, foes, spot):
    """The general's spot behind the line moves behind the escort (away from his cavalry) while the escort has a job and
    is not in melee. All of the general's reflexes (evade, shadow, escape, withdraw, guard) stay as they are."""
    u, cav = _escort(tac, st, foes)
    if u is None or tac.contacts(u, foes):
        return spot
    cc = _cent(cav)
    away = _norm(u["x"] - cc[0], u["z"] - cc[1])
    return (u["x"] + away[0] * ESCORT_BACK_M, u["z"] + away[1] * ESCORT_BACK_M)


def escort_pref(tac, a):
    """general_shadow: the escort comes first among the units the general stands behind."""
    return 200.0 if a["id"] == state(tac)["escort"] else 0.0


# ---------------------------------------------------------------- 4. timing, model, directive life

MODEL = {"normal": "sonnet", "hard": "opus"}          # model per level (--model on the command line wins)
EFFORT = {"normal": "medium", "hard": "high"}         # --effort per level, only if the claude version has it
DIRECTIVE_MIN_S, DIRECTIVE_MAX_S, DIRECTIVE_DEFAULT_S = 30.0, 90.0, 60.0
DIRECTIVE_LOSS = 0.3       # a directive ends early when its unit lost this share of its men since the directive began
_EFFORT_OK = {}


def effort_supported(exe):
    """True if 'claude --help' lists --effort (checked once per program run)."""
    if exe not in _EFFORT_OK:
        import subprocess
        try:
            r = subprocess.run([exe, "--help"], capture_output=True, text=True, timeout=20, encoding="utf-8",
                               errors="replace")
            _EFFORT_OK[exe] = "--effort" in (r.stdout or "") + (r.stderr or "")
        except Exception:  # noqa
            _EFFORT_OK[exe] = False
    return _EFFORT_OK[exe]


def directive_secs(d):
    """Life of a directive in package S: 30 to 90 s, default 60."""
    try:
        v = float(d.get("seconds") or DIRECTIVE_DEFAULT_S)
    except (TypeError, ValueError):
        v = DIRECTIVE_DEFAULT_S
    return max(DIRECTIVE_MIN_S, min(DIRECTIVE_MAX_S, v))


def directive_lost(tac, uid, u, t0):
    """True when the unit lost DIRECTIVE_LOSS of the men it had when the directive began (it loses badly)."""
    h = tac.hist.get(uid) or []
    m0 = next((m for t, m in h if t >= t0), None)
    return bool(m0) and u["men"] < (1.0 - DIRECTIVE_LOSS) * m0


def hold_plan(tac, st):
    """Executor plan while the army waits for the start plan: every own unit holds where it stands."""
    ids = [u["id"] for u in tac.own(st)]
    return {"intent": "waiting for the start plan", "groups": [
        {"name": "Waits for the start plan", "units": ids, "task": "halt", "pure": True}] if ids else []}


def all_seen(st):
    """The situation is complete: own units and enemy units are there and every enemy unit is visible."""
    es = [e for e in st["units"] if e["side"] == "E" and e["kind"] != "ship" and e["men"] > 0]
    return bool(es) and any(u["side"] == "A" for u in st["units"]) and all(e.get("visible") is not False for e in es)
