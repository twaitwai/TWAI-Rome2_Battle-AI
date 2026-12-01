"""lv3_adapter.py - LV2 (and LV3b): one record of the LV3a corpus (twai_dev/tests/testdata/lv3_situations.json, made
by lv3_situations.py from Claude's plans logs) as a situation dict in the LV1/LV2 schema (twai_localplan.situation
plus the live keys of twai_localreview), so the local start plan (LP.decide) and the local review (LR.review) can be
run on the situations Claude answered and compared with his answers.

  from_corpus(rec, start=None, db=None, records=None) -> situation dict
  start_of(records, rec) -> the start record of the same session and battle (or None)
  load(path=CORPUS)      -> the corpus records

Review records have no start_data (FORCES, LINES, MATCHUP, DEFAULT PLAN): they come from the battle's start record
(same session and battle), so the matchup is the one of the start men. The briefing has no per unit power: with a
unit database (twai_tactics.UnitDB) it is estimated by unit name (recruitment cost times the share of men left, as
tac.power), else it stays None and LP.decide falls back to men. LV5: speed is the run value of the briefing's Spd,
battle_state carries lost_per_minute (percent of each army per minute, as twai_verdict rate_own / rate_foe). Routing units are not in the briefing (routing
stays empty), the general's abilities neither (abilities None: the review orders none).
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
CORPUS = os.path.join(os.path.dirname(HERE), "tests", "testdata", "lv3_situations.json")

CLASS_ARM = {"pike phalanx": "spears_and_pikes", "spear phalanx": "spears_and_pikes", "spear_inf": "spears_and_pikes",
             "pike_inf": "spears_and_pikes", "melee_inf": "melee_foot", "missile_inf": "missile_foot",
             "javelin_inf": "missile_foot", "shock_cav": "cavalry", "melee_cav": "cavalry", "missile_cav": "cavalry",
             "general": "cavalry", "chariot": "elephants_and_chariots", "elephant": "elephants_and_chariots",
             "artillery": "artillery"}
MOUNTED = ("shock_cav", "melee_cav", "missile_cav", "general", "chariot")
MISSILE = ("missile_inf", "missile_cav", "javelin_inf", "artillery")
ID_RE = re.compile(r"[AE]\d+\.\d+")
IDLE_RE = re.compile(r"(\d+)\s*s")
_CACHE = {}
_INDEX = {}


def load(path=CORPUS):
    if path not in _CACHE:
        with open(path, encoding="utf-8") as f:
            _CACHE[path] = json.load(f)
    return _CACHE[path]


def start_of(records, rec):
    """The start record of rec's battle (rec itself for a start record)."""
    if rec.get("kind") == "start":
        return rec
    same = [r for r in records or [] if r.get("session") == rec.get("session") and r.get("battle") == rec.get("battle")
            and r.get("kind") == "start" and (r.get("plan") or 0) <= (rec.get("plan") or 0)]
    return max(same, key=lambda r: r.get("plan") or 0) if same else None


def _index(db):
    k = id(db)
    if k not in _INDEX:
        ix = {}
        for typ, d in (getattr(db, "data", None) or {}).items():
            if isinstance(d, dict) and d.get("name"):
                ix.setdefault(d["name"], typ)
        _INDEX[k] = ix
    return _INDEX[k]


def power(db, name, men):
    """tac.power by unit name: cost times the share of men left (json men as the full size), None without data."""
    if db is None or not name:
        return None
    typ = _index(db).get(name)
    d = db.get(typ) if typ else None
    if not d or not d.get("cost"):
        return None
    full = max(1, int(d.get("men") or 0), int(men or 0))
    return round(float(d["cost"]) * min(1.0, float(men or 0) / full), 1)


def _directive(u):
    """Running directive from the task text ("Directive: ...") and directive_left_s; target = first enemy id."""
    left = u.get("directive_left_s")
    task = str(u.get("task") or "")
    if left is None and not task.startswith("Directive"):
        return None
    ids = [x for x in ID_RE.findall(task + " " + str(u.get("doing") or "")) if x[0] != u["id"][0]]
    action = "move" if "marches" in task or "moves to" in task else ("attack" if ids else None)
    return {"action": action, "target": ids[0] if action == "attack" else None,
            "left_s": int(left or 0), "age_s": None}


def _unit(u, db):
    cls = u.get("class")
    gen = bool(u.get("general")) or u.get("role") == "general"   # LV3b: a general unit of class shock_cav (Epirus)
    miss = u.get("missile") or {}
    d = {"id": u["id"], "name": u.get("name"), "class": cls,
         "arm": "generals" if gen else CLASS_ARM.get(cls, "melee_foot"), "men": int(u.get("men") or 0),
         "power": power(db, u.get("name"), u.get("men")), "pos": list(u["pos"]) if u.get("pos") else None,
         "general": gen, "missile": cls in MISSILE, "ammo": miss.get("ammo"), "pike": cls == "pike phalanx",
         "block": cls in ("pike phalanx", "spear phalanx"), "mounted": cls in MOUNTED,
         "melee_with": list(u.get("melee_with") or [])}
    sp = u.get("speed")     # LV5: the briefing's "Spd walk/run": speed_run as in twai_localplan.situation
    d["speed"] = sp[-1] if isinstance(sp, (list, tuple)) and sp else sp
    if u.get("state"):
        d["state"] = {k: u["state"].get(k) for k in ("word", "break", "morale")}
    if u.get("motion"):
        d["motion"] = dict(u["motion"])
    if u.get("role"):
        d["role"] = u["role"]
    if u.get("idle"):
        m = IDLE_RE.search(str(u["idle"]))
        d["idle"] = int(m.group(1)) if m else 0
    dv = _directive(u)
    if dv:
        d["directive"] = dv
    return d


def _tasks(plan_tasks):
    """opposite {own: enemy} and the escort from the PLAN TASKS lines (released or ended entries do not count)."""
    opp, esc = {}, None
    for uid, text in (plan_tasks or {}).items():
        parts = [p.strip() for p in str(text).split("|")]
        head, status = parts[0], " ".join(parts[1:])
        if status.startswith(("released", "ended")):
            continue
        if head.startswith("opposite"):
            ids = ID_RE.findall(head)
            if ids:
                opp[uid] = ids[0]
        elif head.startswith("escort"):
            esc = uid
    return opp, esc


def from_corpus(rec, start=None, db=None, records=None):
    """Situation dict (LV1 schema plus the LV2 keys) from one corpus record."""
    if start is None:
        start = start_of(records if records is not None else load(), rec)
    sd = (start or {}).get("start_data") or rec.get("start_data") or {}
    own = [_unit(u, db) for u in sorted(rec.get("own_units") or [], key=lambda u: u["id"])]
    his = [_unit(u, db) for u in sorted(rec.get("enemy_units") or [], key=lambda u: u["id"])]
    eg = sd.get("enemy_general")
    g = next((e for e in his if e["general"]), None)
    if g is not None:
        eg = {"unit": g["id"], "name": g["name"], "class": g["class"], "men": g["men"], "pos": g["pos"]}
    elif eg:
        eg = {k: eg.get(k) for k in ("unit", "name", "class", "men", "pos")}
    dp = dict(sd.get("default_plan") or {})
    bs = rec.get("battle_state") or {}
    opp, esc = _tasks(rec.get("plan_tasks"))
    return {"version": 1, "kind": "field" if "FIELD BATTLE" in str(rec.get("battle_type") or "") else None,
            "side": rec.get("side"), "own": own, "his": his, "enemy_general": eg,
            "enemy_facing": dict(sd.get("enemy_facing") or {}),
            "forces": {k: v for k, v in (sd.get("forces") or {}).items() if k != "notes"},
            "lines": sd.get("lines") or {"yours": [], "his": []},
            "matchup": sd.get("matchup") or {"columns": [], "table": {}},   # EL6: 3 or 5 grade words, both read
            "default_plan": {"roles": dict(dp.get("roles") or {}), "hammer_side": dp.get("hammer_side"),
                             "posture": dp.get("posture"), "min_reserve": int(dp.get("min_reserve") or 0)},
            "tick": rec.get("tick"), "phase": rec.get("phase"),
            "battle_state": {"label": str(bs.get("label") or "").lower() or None, "balance": bs.get("balance"),
                             "lost_per_minute": bs.get("lost_per_minute")},
            "opposite": opp, "escort": esc, "abilities": None, "routing": {"own": [], "his": []}}
