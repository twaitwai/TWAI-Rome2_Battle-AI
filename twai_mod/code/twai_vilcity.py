"""twai_vilcity.py - the walled-city defence modules in the village DEFENCE (owner decision 09.12.).
Part of the CTY1 fix 09.12. (with the SB1, RG1, RGL1 and SN3a fixes of the same day).

The city board (CTY1, twai_citycmd) with CTY1b's counter-attack choice (twai_citycounter), the street blockade hold (SB1,
twai_blockhold), the rear cover (RG1, twai_rearguard) with its lend (RGL1, twai_rearlend) and the street cavalry (SN3a,
twai_streetcav, with SN5a, twai_cavdefence) read tac.city (a walled twai_stadt.CityModel) and tac.siege_roles. A village
battle runs the field path: tac.city stays None (the VillageModel lives in tac._vil1) and siege_roles is empty. This
module lends them the village for the length of one call (scope): tac.city is a View of the VillageModel and
tac.siege_roles the village roles, both restored afterwards (also on an error). No module is routed through the walled
siege defender branch, and none of the wall or gate logic (SD1, GQ1, WDR1, SG1) runs in a village.

Village defence (model()): VIL1 village battle (twai_village.village), the AI defends, a picked map with at least three
gaps, VIL1 decided to hold (defence mode "hold"; the field fight in front of the houses has no blockades), and a street net
the city modules can walk (every street and passage with id, ends, point and line, as every minor map in twai_karten).
View: the VillageModel with one change: is_inside is True inside the gap ring or within VC_GAP_M of a gap point. A
village has no wall, so an enemy at any gap is at the village (an enemy just passing a gap point is still outside the
ring polygon, and a holder 4 m inside a concave gap may test outside).
Roles (the siege_roles format {uid: (role, place)}): the VIL4e square entry holders are "square" (as the city square:
RGL1 never lends them, VIL4h lends them to H4), else the VIL1 gap holders "block" (RGL1 may lend a quiet one); other
units VIL1 commands: the general "general", riders "cav", missiles "inner_missile", other foot "reserve" (CTY1b).
Cover: which holders stand on each gap's way to the square (gap holders, or the VIL4e entry its ways end through).
Hook: Tactician.step field path after HC1c (finish: SN3a, RG1, SN5a, then CTY1b's counter (a lent VIL1 reserve group
attacks the target, as the siege reserve reaction) and the CTY1 board, the order of siege_finish).
Switches: one per module (CTY1_VIL_ON, CTY1B_VIL_ON, SB1_VIL_ON, RG1_VIL_ON, RGL1_VIL_ON, SN3A_VIL_ON, CD_VIL_ON).
No import of twai_tactics (no cycle). Never raises; writes only tac._vilcity."""
import contextlib
import math
import sys

NET_KEYS = ("id", "a", "b", "pt", "line")   # what the street modules read of a street or passage
VC_GAP_M = 40.0   # a point this near a gap point is at the village (TWAI guess: VIL1_FIGHT_M 30 m + 10 m)


from twai_unitq import mod_get as _mod
from twai_unitq import mem_get as _mem_get   # P2b B mem


def _V():
    return _mod("twai_village")


class View:
    """The VillageModel as the city modules read tac.city (every attribute of the model; is_inside see the module)."""

    def __init__(self, m):
        self.__dict__["model"] = m

    def __getattr__(self, k):
        return getattr(self.__dict__["model"], k)

    def is_inside(self, x, z):
        m = self.__dict__["model"]
        r = m.is_inside(x, z)
        if r is None:
            return None
        return r is True or any(math.hypot(x - g["pt"][0], z - g["pt"][1]) <= VC_GAP_M for g in m.gaps)


def _mem(tac):
    return _mem_get(tac, "_vilcity", lambda: {"view": None, "depth": 0})


def model(tac):
    """The VillageModel of a village defence that holds (see the module text), else None."""
    try:
        V = _V()
        if getattr(tac, "city", None) is not None or not V.VIL1_ON or not V.village(tac):
            return None
        if (getattr(tac, "battle", None) or {}).get("ai") != "defender":
            return None
        s = V.state(tac)
        m = s.get("model")
        if m is None or not getattr(m, "gaps", None) or len(getattr(m, "ring", ()) or ()) < 3 or s.get("mode") != "hold":
            return None
        es = list(getattr(m, "streets", None) or []) + list(getattr(m, "links", None) or [])
        if not es or any(not all(k in e for k in NET_KEYS) for e in es):
            return None   # no usable street net (a hand-made test model): the city modules stay out
        return m
    except Exception:  # noqa: BLE001
        return None


def view(tac, m):
    mem = _mem(tac)
    if mem["view"] is None or mem["view"].__dict__["model"] is not m:
        mem["view"] = View(m)
    return mem["view"]


def inside(tac):
    """True while a scope lends the village to the city modules (their village case)."""
    m = tac.__dict__.get("_vilcity")
    return bool(m and m["depth"] > 0)


def defends(tac, on=True):
    """The city modules' defence test: the walled siege defence, or (switch on) a village defence scope."""
    return bool(tac.siege_def()) or (bool(on) and inside(tac))


def vil4e(tac):
    """True when VIL4e holds the square's street entries (the village blockades are the entry holders)."""
    v = _V().state(tac).get("vil4e") or {}
    return bool(v.get("on"))


def roles(tac, st=None):
    """The village roles in the siege_roles format (see the module text)."""
    V = _V()
    s = V.state(tac)
    out = {}
    v = s.get("vil4e") or {}
    if v.get("on"):
        for uid, e in sorted((v.get("hold") or {}).items()):
            out[uid] = ("square", e)
    else:
        for gap, us in sorted(((s.get("hplan") or {}).get("plan") or {}).items()):
            for uid in us:
                out[uid] = ("block", gap)
    by = (st or {}).get("by_id") or {}
    for uid in sorted(set(s.get("mine") or ()) | set(s.get("mine_now") or ())):
        u = by.get(uid)
        if uid in out or u is None:
            continue
        if tac.is_general(u):
            out[uid] = ("general", None)
        elif u.get("kind") == "cav":
            out[uid] = ("cav", None)
        elif V._role(tac, u) in V.MISSILE_FOOT:
            out[uid] = ("inner_missile", None)
        else:
            out[uid] = ("reserve", None)
    return out


def cover(tac):
    """{gap name: [holder ids]}: the holders on each gap's way to the square (VIL4e: the holders of the entry the gap's
    ways end through; else the gap's own VIL1 holders). A gap missing here is open."""
    s = _V().state(tac)
    v = s.get("vil4e") or {}
    out = {}
    if v.get("on"):
        hold = v.get("hold") or {}
        for x in v.get("entries") or ():
            hs = sorted(u for u, e in hold.items() if e == x["e"])
            for g in (x.get("gaps") or ()) if hs else ():
                lst = out.setdefault(g, [])
                lst += [h for h in hs if h not in lst]
        return out
    pseudo = (s.get("vil6") or {}).get("pseudo") or {}   # VIL6b: the holders of a street block cover the gaps it replaces
    for gap, us in ((s.get("hplan") or {}).get("plan") or {}).items():
        for k in (pseudo.get(gap) or {}).get("covers") or [gap]:
            if us:
                out.setdefault(k, [])
                out[k] += [x for x in us if x not in out[k]]
    return out


@contextlib.contextmanager
def scope(tac, on, st=None):
    """with scope(tac, SWITCH, st) as ok: inside, a village defence is lent to the city modules (ok True); a no-op
    (ok False) with the switch off, outside a village defence, or with tac.city already set (walled siege, or an
    outer scope)."""
    m = model(tac) if on else None
    if m is None:
        yield inside(tac) and bool(on)
        return
    mem = _mem(tac)
    old_r = tac.__dict__.get("siege_roles")
    tac.city = view(tac, m)
    if not old_r:
        tac.siege_roles = roles(tac, st)
    mem["depth"] += 1
    try:
        yield True
    finally:
        mem["depth"] -= 1
        tac.city = None
        if not old_r:
            tac.siege_roles = old_r if old_r is not None else {}


def counter(tac, st, groups):
    """CTY1b in the village (CTY1B_ON and CTY1B_VIL_ON): a VIL1 reserve the board lends takes the counter-attack target,
    as twai_citycounter.react gives it to the siege reserve reaction (its VIL1 reserve group gets the attack). Returns
    the groups (unchanged without a running counter-attack)."""
    CB = _mod("twai_citycounter")
    if not (CB.CTY1B_ON and CB.CTY1B_VIL_ON):
        return groups
    if not CB.current(tac, st):   # the choice of this tick (the board's view reads it), None: nothing lent
        return groups
    by, out = st["by_id"], []
    live = _mod("twai_streetcav").live(tac, st)
    for g in groups:
        us = g.get("units") or []
        if len(us) == 1 and str(g.get("name", "")).startswith(_V().SRC + " reserve ") and by.get(us[0]) is not None:
            c = CB.react(tac, st, by[us[0]], "reserve", [], live)
            if c:
                g = dict(g, task="attack", target=c[0]["id"], on_target_lost="halt")
                for k in ("to", "face", "shape", "run"):
                    g.pop(k, None)
        out.append(g)
    return out


def finish(tac, st, foes, groups, used, streetcav_on=True):
    """Hook Tactician.step (field path, village defence, after HC1c): SN3a street riders, RG1 rear cover (with RGL1),
    SN5a's rider gate and the CTY1 board, each behind its module switch and in a scope. Returns the groups."""
    if model(tac) is None:
        return groups
    SC, RG, CD, CTY = (_mod(n) for n in ("twai_streetcav", "twai_rearguard", "twai_cavdefence", "twai_citycmd"))
    if streetcav_on and SC.SN3A_VIL_ON:
        with scope(tac, True, st):
            groups = SC.groups(tac, st, foes, groups, used)
    if RG.RG_ON and RG.RG1_VIL_ON:
        with scope(tac, True, st):
            groups = RG.groups(tac, st, foes, groups, used)
    if CD.CD_ON and CD.CD_VIL_ON:
        with scope(tac, True, st):
            groups = CD.gate(tac, st, foes, groups, used)
    if CTY.CTY1_ON and CTY.CTY1_VIL_ON:
        with scope(tac, True, st):
            groups = counter(tac, st, groups)   # CTY1b (off by default): the lent VIL1 reserve attacks the target
            CTY.update(tac, st, foes, groups)
    return _mod("twai_vrider").keep(tac, st, foes, groups, used)   # VRIDER (last): a committed rider keeps its charge
