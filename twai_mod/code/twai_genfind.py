"""twai_genfind.py - NG1: armies without a general (settlement garrison), owner 12.11., session 20261112_154020.

The bug: the AI side had no general, only the settlement garrison (unit keys GAR_...). The bridge never marks a general
(field 18 of the u= lines is nil), so Python took unit 1 of every army as the general: Claude gave A1.1 the role general,
rally and inspire were refused by the game ("perform_special_ability on bad self"), the verdict said "general in the
fight yes" and the endgame mode of the general ran with a garrison unit.

Decision per army (parse_state, once per battle: cached by the army's unit list):
  a. a unit with the bridge general flag, json role "general" or "general" in its key: that unit is the general;
  b. else every unit key starts with GAR_ (any case): the army has NO general (owner rule: by key prefix, no json rebuild);
  c. else the old fallback: unit X.1 is the general.
Each decided unit gets "gen_set" = True; twai_tactics.is_general then trusts its "general" flag instead of guessing X.1.
When the TWAI army has no general: no general role, no general abilities, no endgame mode of the general, no personality
text, the briefing line BRIEF_LINE, verdict "general in the fight none", prompt text about unit 1 made conditional.
Hooks (all behind NOGEN_ON): twai_exec.parse_state, twai_tactics.is_general / set_plan / briefing, twai_startplan.schema,
twai_verdict.Verdict.line, twai_general2 (new battle, Commander.setup), twai_diag.report. No import of twai_tactics.
"""

import os

NOGEN_ON = True     # NG1 switch for the whole package (owner 12.11.: on for his game test)

GAR_PREFIX = "gar_"
BRIEF_LINE = "NO GENERAL: settlement garrison only; no general role, no general abilities."
PROMPT_NOTE = ("NO GENERAL: your army is a settlement garrison without a general in this battle. No unit gets the role "
               "general, there are no general abilities and no endgame mode of the general; rules about your own general "
               "do not apply.")
ROLE_TEXTS = ("general = the general's unit (always unit 1).", "general = the general's unit (unit 1).")
ROLE_NONE = "general = not used: your army has NO general in this battle (settlement garrison)."
REFUSED = ("does not support this special ability",)

_db = None          # unit data (twai_tactics.UnitDB) for the json role "general"
_log = None         # log function of twai_general2 (twai_general_log.txt)
_cache = {}         # army key -> (signature, set of general ids, how, unit data used)
_seen = {}          # army key -> set of general ids logged in this battle
_now = [None, set()]   # id of the state marked last, army keys logged for it
LOG = []            # lines logged (also without a log function, for tests)


def army_of(uid):
    return uid.rsplit(".", 1)[0]


def _say(s):
    LOG.append(s)
    if _log:
        try:
            _log(s)
        except Exception:  # noqa
            pass


def new_battle(db=None, log=None, st=None):
    """Hook twai_general2 main: new battle detected (st = its first state, already parsed). Forgets the decisions;
    lines already logged for st stay (one log line per army and battle)."""
    global _db, _log
    keep = _now[1] if st is not None and _now[0] == id(st) and _log is not None else set()
    for k in [k for k in _seen if k not in keep]:
        del _seen[k]
    _cache.clear()
    if db is not None:
        _db = db
    if log is not None:
        _log = log


def _role_general(u):
    if _db is None:
        return False
    try:
        return (_db.get(u["type"]) or {}).get("role") == "general"
    except Exception:  # noqa
        return False


def decide(key, us, raw):
    """(set of general ids, how) for one army; raw = bridge/name general flag by id (before this module touched it)."""
    gens = {u["id"] for u in us if raw.get(u["id"]) or "general" in u["type"].lower() or _role_general(u)}
    if gens:
        return gens, "general unit"
    if us and all(u["type"].lower().startswith(GAR_PREFIX) for u in us):
        return set(), "garrison"
    x1 = key + ".1"
    return ({x1} if any(u["id"] == x1 for u in us) else set()), "unit 1 (fallback)"


def _note(key, us, gens, how):
    if not gens:
        _say("General: %s has none (%s)" % (key, "settlement garrison only" if how == "garrison" else "no unit 1"))
        return
    by = {u["id"]: u for u in us}
    gid = key + ".1" if key + ".1" in gens else sorted(gens)[0]
    _say("General: %s = %s (%s; %s)" % (key, gid, by[gid]["type"], how))


def mark(st):
    """Hook twai_exec.parse_state (instead of the X.1 fallback): sets "general" and "gen_set" on every unit and
    st["nogen_armies"] (army keys without a general)."""
    raw = st.setdefault("gen_raw", {u["id"]: bool(u.get("general")) for u in st["units"]})
    if _now[0] != id(st):
        _now[:] = [id(st), set()]
    armies = {}
    for u in st["units"]:
        armies.setdefault(army_of(u["id"]), []).append(u)
    none = set()
    for key, us in armies.items():
        sig = tuple((u["id"], u["type"], raw.get(u["id"], False)) for u in us)
        hit = _cache.get(key)
        if hit is None or hit[0] != sig or hit[3] is not _db:
            gens, how = decide(key, us, raw)
            hit = _cache[key] = (sig, gens, how, _db)
        if _seen.get(key) != hit[1]:
            _seen[key] = hit[1]
            _now[1].add(key)
            _note(key, us, hit[1], hit[2])
        for u in us:
            u["general"] = u["id"] in hit[1]
            u["gen_set"] = True
        if not hit[1]:
            none.add(key)
    st["nogen_armies"] = sorted(none)
    return st


def side_without_general(st, side="A"):
    """True when every army of the side was decided and none has a general (None/missing data: False)."""
    if not st or "nogen_armies" not in st:
        return False
    keys = {army_of(u["id"]) for u in st["units"] if u["side"] == side}
    return bool(keys) and keys <= set(st["nogen_armies"])


def no_general(tac, st=None):
    """The TWAI army (side A) has no general (switch on only): from the state when it was marked, else tac.nogen."""
    if not NOGEN_ON:
        return False
    if st and "nogen_armies" in st:
        return side_without_general(st, "A")
    return bool(getattr(tac, "nogen", False))


def drop_general_roles(plan):
    """Hook twai_tactics.set_plan: removes Claude's role general (the default role is given instead). Warnings."""
    rs = plan.get("roles") or []
    bad = [r for r in rs if isinstance(r, dict) and r.get("role") == "general"]
    if bad:
        plan["roles"] = [r for r in rs if r not in bad]
    return ["Role discarded: %s (your army has no general)" % r for r in bad]


def strip_schema(s):
    """Hook twai_startplan.schema: no role general in the answer schema."""
    try:
        e = s["properties"]["roles"]["items"]["properties"]["role"]["enum"]
        e[:] = [r for r in e if r != "general"]
    except (KeyError, TypeError):
        pass
    return s


def adapt_prompt(text):
    """System prompt for an army without a general: the role text about unit 1 replaced, PROMPT_NOTE appended."""
    if not text or PROMPT_NOTE in text:
        return text
    for t in ROLE_TEXTS:
        text = text.replace(t, ROLE_NONE)
    return text.rstrip("\n") + "\n\n" + PROMPT_NOTE + "\n"


def prebattle_evidence(game_dir, ai):
    """Campaign values of the AI side that fit a garrison (logged only, not used for the decision)."""
    kv = {}
    try:
        with open(os.path.join(game_dir, "twai_prebattle.txt"), "r", encoding="utf-8", errors="replace") as f:
            for l in f:
                k, _, v = l.strip().partition("=")
                kv[k] = v
    except (OSError, TypeError):
        return None
    if ai not in ("attacker", "defender"):
        return None
    vals = [(n, kv.get("%s.%s" % (ai, n))) for n in ("rank", "number_of_traits", "has_garrison_residence")]
    return "%s %s" % (ai, ", ".join("%s %s" % (n, v) for n, v in vals if v is not None) or "no values")


def setup(tac, st, log=None, game_dir=None):
    """Hook twai_general2.Commander.setup (after the general abilities, before the start plan schema): sets tac.nogen;
    without a general: no abilities, no probes, no fighting spirit text; logs the campaign evidence."""
    if not NOGEN_ON:
        return False
    tac.nogen = side_without_general(st, "A")
    if not tac.nogen:
        return False
    g = getattr(tac, "gabil", None)
    if g is not None:
        g.avail, g.probe = {}, set()
    tac.personality = None
    ev = prebattle_evidence(game_dir, (getattr(tac, "battle", None) or {}).get("ai")) if game_dir else None
    msg = "General: TWAI army has no general: no general role, no general abilities, no endgame mode%s" % (
        "; campaign data (logged only): " + ev if ev else "")
    LOG.append(msg)
    if log:
        log(msg)
    return True


def adapt_backend(tac, backend):
    """Hook twai_general2.Commander.setup (after setup_s): prompt text about unit 1 conditional."""
    if NOGEN_ON and getattr(tac, "nogen", False) and getattr(backend, "system_prompt", None):
        backend.system_prompt = adapt_prompt(backend.system_prompt)


def gen_word(rec):
    """Hook twai_verdict.Verdict.line: 'none' for an army that never had a general, else yes / no."""
    if NOGEN_ON and not rec.get("general_had"):
        return "none"
    return "yes" if rec.get("general") else "no"


def game_refused(line):
    """Hook twai_diag.report: a bridge log line where the GAME refused an ability order (TWAI's mistake, not the
    bridge's)."""
    if any(t in line for t in REFUSED):
        return True
    return "perform_special_ability" in line and "bad self" in line
