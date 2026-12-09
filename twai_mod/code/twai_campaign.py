# -*- coding: utf-8 -*-
"""twai_campaign.py - PACK2 fix 08.12.: the name of the running campaign for the Python side.

twai_boot.lua writes twai_campaign.txt into the exchange folder on the campaign UI (UICreated "Campaign UI"): line 1
the campaign key, line 2 where it came from ("global" = the CampaignName variable, "model" = the game's own check
model:campaign_name(key) over the known keys, "path" = the campaign folder on package.path, "none"); the file time is the time.
Rome 2 has no call that returns the key: model:campaign_name(key) only answers true or false for a given key (as in
the game's lua_scripts/politics_trait_defs.lua), so the folder on package.path names a campaign outside the known list.
The commander logs "Campaign: <name> (<source>)" once at the battle start (log_line). A custom battle has no fresh
twai_prebattle.txt: the line says so and names the last campaign.
Per-campaign data: the unit data sets are keyed by the packs (twai_autobuild), not by the campaign, so campaigns never
clash there. The battle map pick (twai_battlemap) takes the terrain folder from the campaign save; only its defender
rule uses the grand campaign folder, gated by defender_ok() with one reason line for other campaigns.
"""
import os
import time

CAMPAIGN_FILE = "twai_campaign.txt"
FRESH_MAX_S = 1800.0      # same limit as twai_battlemap.FRESH_MAX_S (prebattle at most this old: a campaign battle)
PREBATTLE = "twai_prebattle.txt"
UNKNOWN = "name unknown"
DEFENDER_CAMPAIGNS = ("main_rome", "main_emperor")   # campaigns on the grand campaign map (folder main_emperor)


def read(xdir):
    """{'name', 'source', 'time', 'mtime'} of twai_campaign.txt in the exchange folder, None without the file."""
    p = os.path.join(xdir or "", CAMPAIGN_FILE)
    try:
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            lines = [x.strip() for x in f.read().splitlines()]
        mt = os.path.getmtime(p)
    except OSError:
        return None
    if not lines or not lines[0]:
        return None
    return {"name": lines[0], "source": lines[1] if len(lines) > 1 else "", "time": lines[2] if len(lines) > 2 else "",
            "mtime": mt}


def current(xdir, now=None):
    """(name or None, why): the campaign of this battle. None when the file is missing or the battle has no fresh
    twai_prebattle.txt (custom battle)."""
    c = read(xdir)
    if c is None:
        return None, "no %s (pack built before the PACK2 fix, or the campaign UI was not reached)" % CAMPAIGN_FILE
    now = time.time() if now is None else now
    try:
        pmt = os.path.getmtime(os.path.join(xdir or "", PREBATTLE))
    except OSError:
        pmt = None
    if pmt is None or now - pmt > FRESH_MAX_S:
        return None, "custom battle or no fresh %s (last campaign %s)" % (PREBATTLE, c["name"])
    return c["name"], c.get("source") or ""


def log_line(xdir, now=None):
    """The one log line of the battle start: 'Campaign: main_rome (model)' or 'Campaign: none (<why>)'."""
    try:
        name, why = current(xdir, now)
    except Exception as e:   # noqa: BLE001 - a log line must never stop the commander
        return "Campaign: none (%s)" % e
    return "Campaign: %s (%s)" % (name, why) if name else "Campaign: none (%s)" % why


def defender_ok(xdir, now=None):
    """(True, '') when the defender rule of twai_battlemap may use the grand campaign map folder: the campaign is one
    of DEFENDER_CAMPAIGNS or not known (behaviour as before). (False, reason) for another known campaign."""
    try:
        name, _why = current(xdir, now)
    except Exception:   # noqa: BLE001
        return True, ""
    if not name or name == UNKNOWN or name in DEFENDER_CAMPAIGNS:
        return True, ""
    return False, "campaign %s: the defender rule knows only the grand campaign map (no map data for it)" % name
