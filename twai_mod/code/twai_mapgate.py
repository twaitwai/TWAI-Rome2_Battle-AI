"""twai_mapgate.py - the village map gate (VIL1 fix 15.12.): one gate between the village map and every consumer that lands ships or defends a port.

Why (owner game test 20261214_005304, battle 1, port village, AI defends): VIL1 found no village map (greek_minor_port_a, too
close to port_c, the region memory port_c is no barbarian map, the main building is barbarian). Then VIL2f's movement pick
took greek_minor_port_c anyway ("from the movement", sure "movement": the barbarian family had no map passing the pick
rules, so VIL2e's family filter fell back to all rows). LND1 and LND1a took that map's type 19 landing lines, sent the
ships to water points that are houses on the real battlefield, the game ignored the moves and nothing landed.

What: confirmed_model(tac, consumer, st) returns the village model only when it is VIL1's confirmed map of this battle:
  1. the pick is sure (twai_village state load["sure"]: buildings, region, deployment, movement, heights, battle start), a model set
     without a loader result (a test or a hand made model) counts as set on purpose;
  2. its map family agrees with the main building of the battle setup when that is known (VIL2e, owner 06.12.: the map
     follows the main building). A map of another family is never confirmed, however it was picked, except a map from the
     game's buildings (sure "buildings", twai_mapfp, fix 15.12.): the buildings decide, one log line names the disagreement;
  3. (switch VIL1_MAP_SHIPS_ON, default OFF) no ship has stood inside a house of the map for MAPGATE_SHIP_HITS ticks (live
     proof the map is not the battlefield: ships sail on water). Sticky for the battle. The ship jobs of the landing are
     handed back to the game AI once. Off by default: on the real tracks of 20261214_005304 a quay sample can touch a house.
Else None and one log line per consumer and reason: "VIL1 map gate: no confirmed village map (<reason>): <consumer> runs
without map data". A remembered, rejected or best candidate map is never returned. Every consumer asks here: twai_landing
(LND1 beach pick, last metre via twai_lastm, side rule via the pick), twai_landatt (LND1a harbour places), twai_seaport
(SEA port harbour spots), twai_portdef (beach gaps; its stand-back from ship range needs no map). Without a map they run as
before the map existed: the game AI keeps the ships, no type 19 line, no last metre. test_twai_mapgate_1415 scans the code
so that a consumer that reads the village model past this gate fails the test.

Switches VIL1_MAP_GATE_ON (default ON, off = the model as VIL1 holds it, the old behaviour) and VIL1_MAP_SHIPS_ON (point 3
only). Memory tac._mapgate. Never raises.
"""
VIL1_MAP_GATE_ON = True   # fix 15.12.: off = every consumer gets the model VIL1 holds, confirmed or not
VIL1_MAP_SHIPS_ON = True  # owner 15.12.: point 3 on (a ship 3 ticks inside a house withdraws the map)
MAPGATE_SHIP_HITS = 3     # guessed: ticks with a ship inside a house of the map before it is withdrawn (battle 2 map: 0 of 106 samples)

LBL = "VIL1 map gate: "


def _mem(tac):
    return tac.__dict__.setdefault("_mapgate", {"said": set(), "hits": 0, "tick": None, "bad": None, "released": False})


def _short(m):
    try:
        return str(m.tile).replace("\\", "/").split("/")[-1]
    except Exception:  # noqa: BLE001
        return "?"


def _say(tac, consumer, why):
    r = _mem(tac)
    key = (consumer, why)
    if key not in r["said"]:
        r["said"].add(key)
        tac.log("%sno confirmed village map (%s): %s runs without map data" % (LBL, why, consumer))


def _note(tac, text):
    r = _mem(tac)
    if text not in r["said"]:
        r["said"].add(text)
        tac.log(LBL + text)


def _ships_in_houses(m, st):
    """(unit id, x, z) of the first living ship inside a house of m, else None."""
    for u in (st or {}).get("units") or ():
        try:
            if u.get("kind") == "ship" and (u.get("men") or 0) > 0 and m.in_house(u["x"], u["z"]):
                return u["id"], u["x"], u["z"]
        except Exception:  # noqa: BLE001
            continue
    return None


def _watch(tac, m, st):
    """Live proof: a ship inside a house of m for MAPGATE_SHIP_HITS ticks. Once per tick; the result is sticky."""
    r = _mem(tac)
    if not VIL1_MAP_SHIPS_ON or r["bad"] or st is None or st.get("tick") == r["tick"]:
        return
    r["tick"] = st.get("tick")
    hit = _ships_in_houses(m, st)
    r["hits"] = r["hits"] + 1 if hit else 0
    if hit and r["hits"] >= MAPGATE_SHIP_HITS:
        r["bad"] = "ship %s stands inside a house of the map %s at (%.0f, %.0f) in %d ticks, so it is not the battlefield" % (
            hit[0], _short(m), hit[1], hit[2], r["hits"])
        _release(tac, st)


def _release(tac, st):
    """The map is withdrawn: every landing job still under TWAI goes back to the game AI (plain release, as
    Tactician.hand_to_game does), once. Stage land stays."""
    r = _mem(tac)
    if r["released"]:
        return
    r["released"] = True
    now = st.get("tick") or 0
    for uid, j in list((getattr(tac, "ship_hand", None) or {}).items()):
        if j.get("stage") not in ("sail", "near", "wait", "self"):
            continue
        line = "o=%s,release" % uid
        try:
            tac.extra_lines.append(line)
            tac.line_pass.add(line)
            tac.hands_off.add(uid)
            tac.resend_at = now + 1
        except Exception:  # noqa: BLE001
            pass
        j.update(stage="game", t=now, how="release")
        tac.log("%sship %s: the landing job is handed back to the game AI (the village map is withdrawn)" % (LBL, uid))


def _why_not(tac, V, s, m, st):
    """None when m is VIL1's confirmed map, "" when there is no map yet (loading, silent), else the reason text."""
    if m is None:
        ld = s.get("load")
        if isinstance(ld, dict) and not ld.get("model"):
            return "VIL1 found no village map"
        return ""
    ld = s.get("load")
    if isinstance(ld, dict):   # a loader result: m must be its model and the pick sure (a model set without one is set on purpose)
        if ld.get("model") is not m:
            return "the map %s is not the model of VIL1's loader result" % _short(m)
        if not ld.get("sure"):
            return "the map %s was picked but VIL1 is not sure of it" % _short(m)
    try:
        fam, fm = V.setup_family(s.get("vil2d")), V.family(m)
        if fam and fm and not V.fam_in(fm, fam):
            if isinstance(ld, dict) and ld.get("sure") == "buildings":   # VIL1 fix 15.12.: the game's buildings decide
                _note(tac, "the map %s from the game's buildings is a %s map, the main building of the battle setup is %s: "
                           "the buildings decide" % (_short(m), fm, fam))
            else:
                return "the map %s is a %s map, the main building of the battle setup is %s" % (_short(m), fm, fam)
    except Exception:  # noqa: BLE001
        pass
    _watch(tac, m, st)
    return _mem(tac)["bad"]


def confirmed_model(tac, consumer="?", st=None):
    """The village model of this battle when VIL1 confirmed it (module text), else None (one log line per consumer and reason)."""
    try:
        import twai_village as V
        s = V.state(tac)
        m = s.get("model")
        if not VIL1_MAP_GATE_ON:
            return m
        why = _why_not(tac, V, s, m, st)
        if why is None:
            return m
        if why:
            _say(tac, consumer, why)
        return None
    except Exception as ex:  # noqa: BLE001
        try:
            _say(tac, consumer, "gate error %s" % type(ex).__name__)
        except Exception:  # noqa: BLE001
            pass
        return None


def confirmed_for(tac, m, consumer="?", st=None):
    """m for a consumer that is handed a model: the confirmed village model when m is the village model of this battle,
    None when VIL1 does not confirm it, any other model (a walled city, a test model) unchanged."""
    try:
        import twai_village as V
        if m is None or V.state(tac).get("model") is not m:
            return m
        return confirmed_model(tac, consumer, st)
    except Exception:  # noqa: BLE001
        return None
