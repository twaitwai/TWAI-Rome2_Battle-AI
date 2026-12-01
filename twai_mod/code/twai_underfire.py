"""twai_underfire.py - UF1: under missile fire the defence ends when several units without testudo are hit
(owner rule karte field.8, interview 20.11., detail 22.11.).

Field battles only (twai_engineposture.is_field); sieges and sea battles never change.
Units that have a shield formation (twai_tactics.SHIELD in their json active_abilities) use it: that is the
existing branch in Tactician.abilities (on when under fire, not attacking, not in melee, no enemy foot close).
UF1 only counts the units WITHOUT such an ability. A unit counts once the bridge flag under_fire was true for at
least UF1_FIRE_S ticks within the last UF1_WINDOW_S ticks (short gaps are allowed). When UF1_MIN_UNITS units count
while the posture is defend, the whole army attacks: posture attack, phase advance (as DW1 does; DW1 keeps it).
Both battle sides, also when the defend posture came from Claude, and it overrides the DW1 wait. Only defence to
attack, once per battle.
Hook: top of Tactician.update_phase (the history must be updated every tick, also in the form phase).
The module gets tac as an argument (no import of twai_tactics at load time: no cycle).
"""
import twai_engineposture as PS
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)

UF1_ON = True          # UF1 switch (owner: new switches on); False = the engine exactly as before
UF1_MIN_UNITS = 2      # guessed: "several" units without testudo under fire
UF1_FIRE_S = 15        # guessed: seconds under fire (per unit) within the window
UF1_WINDOW_S = 30      # guessed: length of the window
PHASES = ("form", "hold")   # the switch happens before the line fights; the history runs in every phase
_FALLBACK_SHIELD = ("form_testudo", "form_shield_wall", "form_testudo_defensive", "form_shield_screen",
                    "form_cavalry_testudo")


def state(tac):
    s = tac.__dict__.get("_uf1")
    if s is None:
        s = tac._uf1 = {"hits": {}, "done": False, "said": set()}
    return s


def _tmod():
    try:
        import twai_tactics
        return twai_tactics
    except Exception:
        return None


def shield_keys():
    m = _tmod()
    return tuple(getattr(m, "SHIELD", _FALLBACK_SHIELD))


def _contact():
    return float(getattr(_tmod(), "CONTACT", 25.0))


def has_shield(tac, u):
    keys = set((tac.db.get(u["type"]) or {}).get("active_abilities") or [])
    return any(k in keys for k in shield_keys())


def _is_art(tac, u):
    return tac.db.role_of(u) == "artillery"


def _in_melee(u, foes, contact):
    return any(((e["x"] - u["x"]) ** 2 + (e["z"] - u["z"]) ** 2) ** 0.5 < contact for e in foes)


def attack(tac, st):
    """Called every tick. Updates the under fire history; True = the defence became attack (posture attack and
    phase advance set), the caller returns."""
    if not UF1_ON:
        return False
    s = tac.__dict__.get("_uf1")
    if s is not None and s["done"]:
        return False
    if not PS.is_field(tac) or tac.posture() != "defend":
        return False
    s = state(tac)
    now = st["tick"]
    foes = [e for e in VI.units(tac, st) if e["side"] == "E" and e["kind"] != "ship" and tac.alive(e)]
    contact = _contact()
    hit = []
    for u in tac.own(st):
        uid = u["id"]
        if u.get("under_fire") is not True:
            continue
        if tac.is_general(u) or _is_art(tac, u):
            continue
        if has_shield(tac, u):
            if uid not in s["said"]:
                s["said"].add(uid)
                tac.log("UF1: %s under fire, has testudo: stays in testudo" % uid)
            continue
        if _in_melee(u, foes, contact):
            continue
        h = s["hits"].setdefault(uid, [])
        if not h or h[-1] != now:
            h.append(now)
        hit.append(uid)
    for uid, h in list(s["hits"].items()):
        s["hits"][uid] = [t for t in h if now - t < UF1_WINDOW_S]
    if tac.phase not in PHASES:
        return False
    alive = {u["id"] for u in tac.own(st)}
    cnt = sorted(uid for uid, h in s["hits"].items() if uid in alive and len(h) >= UF1_FIRE_S)
    cnt = [uid for uid in cnt if uid in hit]   # still hit this tick (not in melee, not routing)
    if len(cnt) < UF1_MIN_UNITS:
        return False
    s["done"] = True
    tac.log("UF1: %d units without testudo under fire for %d s (%s): defence becomes attack" % (
        len(cnt), UF1_FIRE_S, ", ".join(cnt)))
    tac.plan["posture"] = "attack"
    tac.set_phase("advance", st)
    return True
