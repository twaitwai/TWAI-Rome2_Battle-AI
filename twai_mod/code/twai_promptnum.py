"""twai_promptnum.py - SYSMAP P3: numbers in Claude's prompt files that are engine constants.

The prompt files (rules_common.md, strategy_field.md, strategy_siege_def.md) write such a number as {{NAME}}. When the
system prompt is built (twai_startplan.build_system_prompt, right after the parts are joined) `fill` replaces each
placeholder with the live value of the constant, so a retune of the constant reaches Claude without a second edit.
The value is written as %g (12, 1.3, 8). REG gives the module and the constant; the last item is the text the prompt
had before P3 and is used only when the module is not loaded (a module is never imported here: an import would change other prompt
notes that look at the loaded modules) or the constant cannot be read. Never raises. Standard library only.
"""
import re
import sys

REG = {
    "DIRECTIVE_CALM_S": ("twai_tactics", "DIRECTIVE_CALM_S", "12"),
    "CH1_ARMY_R": ("twai_cavhold", "CH1_ARMY_R", "1.3"),
    "CH1_LOCAL_R": ("twai_cavhold", "CH1_LOCAL_R", "1.5"),
    "ATTACK_AT": ("twai_posture", "ATTACK_AT", "1.3"),
    "DEFEND_AT": ("twai_posture", "DEFEND_AT", "0.8"),
    "SIEGE_WALL_HEIGHT_M": ("twai_tactics", "SIEGE_WALL_HEIGHT_M", "8"),
    "SIEGE_WALL_THREAT_M": ("twai_tactics", "SIEGE_WALL_THREAT_M", "25"),
    "SIEGE_LADDER_THREAT_M": ("twai_tactics", "SIEGE_LADDER_THREAT_M", "45"),
    "SIEGE_LADDER_BASE_M": ("twai_tactics", "SIEGE_LADDER_BASE_M", "30"),
    "SIEGE_LADDER_NEAR_M": ("twai_tactics", "SIEGE_LADDER_NEAR_M", "12"),
    "SIEGE_FOE_MIN_M": ("twai_tactics", "SIEGE_FOE_MIN_M", "25"),
    "SIEGE_ZONE_UP_S": ("twai_tactics", "SIEGE_ZONE_UP_S", "90"),
    "SIEGE_WALLDEF_HOLD_S": ("twai_tactics", "SIEGE_WALLDEF_HOLD_S", "40"),
    "SIEGE_WALL_SETTLE_S": ("twai_tactics", "SIEGE_WALL_SETTLE_S", "20"),
}
_PAT = re.compile(r"\{\{([A-Z0-9_]+)\}\}")


def value(name):
    """The live value of constant `name` as prompt text (%g), the pre-P3 text when it cannot be read."""
    mod, attr, old = REG[name]
    try:
        return "%g" % float(getattr(sys.modules[mod], attr))   # a module that is not loaded is not imported here
    except Exception:  # noqa: BLE001
        return old


def fill(text):
    """text with every known {{NAME}} replaced by its value; an unknown name stays as it is."""
    return _PAT.sub(lambda m: value(m.group(1)) if m.group(1) in REG else m.group(0), text)
