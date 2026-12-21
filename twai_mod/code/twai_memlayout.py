# -*- coding: utf-8 -*-
"""twai_memlayout.py - DPL4: item layout of the battle deployables per game, for the read-only reader twai_dplmem.

LAYOUTS[game]["dpl"] holds the values for one build of empire.retail.dll (PE date "dll_ts"): vtable RVAs of the item
class (item_vt at O+0x00, vt2 at O+0x0c, comp at O+0x20), the offset of the key string pointer in the definition
record (def_key) and the item fields (it_*). None = no layout known: twai_dplmem then writes status "no_layout" and
does nothing else. Same file name and the same dpl() as in the Attila repo (which has more per-game values).
No TWAI import. Nothing here touches a process."""

DEFAULT_GAME = "rome2"

LAYOUTS = {
    # Rome II, Empire.Retail.dll 0x69ce2041: Nachtrag_DPL3a, game test 20261219_163739 (placed bit).
    "rome2": {
        "dpl": {
            "dll": "empire.retail.dll", "dll_ts": 0x69CE2041, "base": 0x10000000,
            "item_vt": 0x17C6A04, "vt2": 0x17C6A08, "comp": 0x178408C, "def_key": 0x44,
            "it_def": 0x10, "it_id": 0x1C, "it_flags": 0x34, "it_pos": 0x38, "it_rot": 0x5C, "it_hp": 0x84,
            "placed": 0x00010000, "prefix": "deployable_",
        },
    },
}


def dpl(game=None):
    """The deployables layout dict of the game (default Rome II), or None."""
    return (LAYOUTS.get(game or DEFAULT_GAME) or {}).get("dpl")
