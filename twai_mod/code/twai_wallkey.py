"""twai_wallkey.py - WSC1: the wall piece of a ladder or tower assault goes to the bridge with its position and name
(owner game test 21.12., session 20261221_134418: Attila MK1212, every attack_building on a wall piece said "unknown
building 28129" and the ladders never moved).

Cause: the city map (twai_stadt) numbers a wall piece by its place in the map file (k = index + 1). The gates and towers
come first and keep their numbers, but the map file had 28146 buildings and the game 28107, and the mod puts thousands of
its own items into the game's list, so a wall piece's k is not the game's. Python cannot see the game's list (twai_mapfp
reads a sample of 150 items, no wall among them).

Fix: an assault group on a wall piece carries "at" = (x, z, name) of that piece; twai_exec writes it as the last field
,at=<x>:<z>:<name> of the attack_building line. The bridge (WSC1 in twai_battle4f.lua) keeps the game's walls (name and
position, one name read per building once per battle) and attacks the wall of that name at that spot when item k is not
it. Fix 21.12.c (owner): gates too (ram, burn and artillery groups), the bridge reads from both ends of the list.
A bridge without WSC1 ignores the field.
Switch WSC1_ON. Hooks: twai_siege (the assault group), twai_exec (order tuple and line). Never raises.
"""
import re

WSC1_ON = False   # Rome II: the map numbers of the wall pieces fit, its bridge has no WSC1
_BAD = re.compile(r"[\s,;=:]")


def clean(name):
    """The name as both sides compare it: white space and , ; = : as _ (twai_battle4f.lua WSC1 does the same)."""
    return _BAD.sub("_", str(name))


def at(tac, k):
    """[x, z, name] of the wall piece or gate k of the city model (cat fort_wall or gate; owner 21.12.: the gates too), or
    None (switch off, no model, a tower, unknown k). Never raises."""
    if not WSC1_ON:
        return None
    try:
        for p in getattr(getattr(tac, "city", None), "pieces", None) or []:
            if p.get("k") == k and p.get("cat") in ("fort_wall", "unbreachable_fort_wall", "gate"):
                return [round(float(p["pos"][0]), 1), round(float(p["pos"][1]), 1), clean(p["key"])]
    except Exception:  # noqa
        return None
    return None


def field(a):
    """The order line field for an "at" value: ",at=x:z:name", or "" when a is not a valid [x, z, name]."""
    try:
        if a and len(a) == 3:
            return ",at=%.1f:%.1f:%s" % (float(a[0]), float(a[1]), clean(a[2]))
    except Exception:  # noqa
        pass
    return ""
