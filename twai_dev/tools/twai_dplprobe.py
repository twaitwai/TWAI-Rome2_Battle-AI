"""twai_dplprobe.py - DPL1: table of the deployables probe lines of the battle bridge (twai_battle4f.lua, 30.11.).

The bridge writes every item of bm:buildings() into twai_log.txt as lines "DPL1 <label> i=<k> key=value ...":
label baseline (count at the first tick), start or start_nophase (battle start) and plus10s (10 s later), plus one count
line per dump, a getter line, a functions line and "call" lines for found list functions. This tool reads only those
lines (grep style) and prints per battle (a battle starts at the line "twai_battle4f.lua loaded"):
- the probe state, the baseline count and the count line of every dump;
- the getters the buildings have and the deployable or obstacle functions the game offers;
- the items that look like deployables (like=1: stake, spike, caltrop, barricade, trap, sharp_stone, brimstone,
  fireball, fire_pit, deployable, pavis in name or object text), the items above the baseline count (appeared during the
  deployment) and the items that changed between start and plus10s (health, destroyed, position, owner);
- the most frequent names.
owner is alliance_owner_id as the game gives it; the count line names ai_alliance (TWAI) and player_alliance (indexes of
bm:alliances()), so compare the two by eye until a game test shows how they map.
Usage: python twai_dev/tools/twai_dplprobe.py [session folder | twai_log.txt] [--all] [--csv <file>]
       (default: the newest folder in twai_dev/sessions; --all prints every item; --csv writes every item)
"""
import collections
import csv
import os
import re
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
SESSIONS = os.path.join(os.path.dirname(TOOLS), "sessions")
if not os.path.isdir(SESSIONS) and os.path.isdir(os.path.join(os.path.dirname(TOOLS), "sitzungen")):  # EN1: old folder name
    SESSIONS = os.path.join(os.path.dirname(TOOLS), "sitzungen")
MARK = "DPL1 "
LOADED = re.compile(r"twai_battle4f\.lua loaded")
ITEM = re.compile(r"^(\w+) i=(\d+)(?: (.*))?$")
COUNT = re.compile(r"^(\w+) count=(\S+)(?: (.*))?$")
KV = re.compile(r"(\w+)=(\S*)")
DUMPS = ("start", "start_nophase", "plus10s")
COLS = ("battle", "label", "i", "name", "x", "z", "y", "owner", "health", "destroyed", "like", "str")


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _vec(v):
    """'x/z/y' of the bridge -> (x, z, y) floats (None where missing)."""
    if not v or "/" not in v:
        return None, None, None
    p = (v.split("/") + [None, None, None])[:3]
    return _num(p[0]), _num(p[1]), _num(p[2])


def item_of(fields, label, i):
    """One item line as a dict with the common columns plus every raw field."""
    x, z, y = _vec(fields.get("position"))
    if x is None:
        x, z, y = _vec(fields.get("central_position"))
    return {"label": label, "i": i, "name": fields.get("name", ""), "x": x, "z": z, "y": y,
            "owner": fields.get("alliance_owner_id", ""), "health": _num(fields.get("health")),
            "destroyed": fields.get("is_destroyed", ""), "like": fields.get("like") == "1",
            "str": fields.get("str", ""), "raw": fields}


def _battle(n):
    return {"n": n, "state": [], "baseline": None, "counts": {}, "items": collections.OrderedDict(), "getters": "",
            "functions": "", "calls": [], "likes": {}, "notes": []}


def parse_lines(lines):
    """Lines of twai_log.txt -> list of battles (only battles with DPL1 lines are kept)."""
    battles, cur = [], None
    for raw in lines:
        line = raw.rstrip("\r\n")
        if LOADED.search(line):
            cur = _battle(len(battles) + 1)
            battles.append(cur)
            continue
        k = line.find(MARK)
        if k < 0 and "DPL1:" not in line:
            continue
        if cur is None:
            cur = _battle(1)
            battles.append(cur)
        if k < 0:                                      # "DPL1: deployables probe on/off ..." and guard lines
            cur["state"].append(line[line.find("DPL1:"):])
            continue
        body = line[k + len(MARK):]
        if body.startswith("getters "):
            cur["getters"] = body
            continue
        if body.startswith("functions "):
            cur["functions"] = body
            continue
        if body.startswith("call "):
            cur["calls"].append(body)
            continue
        m = ITEM.match(body)
        if m:
            fields = dict(KV.findall(m.group(3) or ""))
            cur["items"].setdefault(m.group(1), []).append(item_of(fields, m.group(1), int(m.group(2))))
            continue
        m = COUNT.match(body)
        if m:
            fields = dict(KV.findall(m.group(3) or ""))
            fields["count"] = m.group(2)
            if m.group(1) == "baseline":
                cur["baseline"] = fields
            else:
                cur["counts"][m.group(1)] = fields
            continue
        m = re.match(r"^(\w+) like: (.*)$", body)
        if m:
            cur["likes"][m.group(1)] = m.group(2)
            continue
        cur["notes"].append(body)
    return [b for b in battles if b["baseline"] or b["counts"] or b["items"] or b["state"]]


def parse_file(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return parse_lines(f)


def changed(a, b):
    """Items of dump a and dump b with the same index whose health, destroyed, owner or position differ."""
    by = {it["i"]: it for it in b}
    out = []
    for it in a:
        o = by.get(it["i"])
        if o is None:
            continue
        moved = (it["x"] is not None and o["x"] is not None
                 and (abs(it["x"] - o["x"]) > 0.5 or abs(it["z"] - o["z"]) > 0.5))
        if moved or it["health"] != o["health"] or it["destroyed"] != o["destroyed"] or it["owner"] != o["owner"]:
            out.append((it, o))
    return out


def _cell(v):
    if v is None:
        return "-"
    if isinstance(v, float):
        return "%.1f" % v if abs(v - round(v)) > 1e-9 or abs(v) >= 10 else "%g" % v
    return str(v) if v != "" else "-"


def _row(it, mark=""):
    return "  %-8s %5d  %-34s %8s %8s %6s  owner=%-4s health=%-6s destroyed=%-5s %s" % (
        it["label"], it["i"], (it["name"] or it["str"])[:34], _cell(it["x"]), _cell(it["z"]), _cell(it["y"]),
        _cell(it["owner"]), _cell(it["health"]), _cell(it["destroyed"]), mark)


def report(battles, all_items=False):
    """Text lines of the table."""
    out = []
    if not battles:
        return ["no DPL1 lines (bridge older than 30.11., probe off, or no battle in this log)"]
    for b in battles:
        out.append("=== battle %d" % b["n"])
        for s in b["state"]:
            out.append("  " + s)
        base = b["baseline"]
        base_n = int(_num(base.get("count")) or 0) if base else None
        out.append("  baseline count=%s (tick %s, phase %s)" % (
            base.get("count") if base else "-", base.get("tick", "-") if base else "-", base.get("phase", "-") if base else "-"))
        for lab, c in b["counts"].items():
            out.append("  %-13s count=%s listed=%s like=%s tick=%s phase=%s ai_alliance=%s player_alliance=%s ms=%s%s" % (
                lab, c.get("count"), c.get("listed", "-"), c.get("like", "-"), c.get("tick", "-"), c.get("phase", "-"),
                c.get("ai_alliance", "-"), c.get("player_alliance", "-"), c.get("ms", "-"),
                (" cut=" + c["cut"]) if "cut" in c else ""))
            if lab in b["likes"]:
                out.append("                like: " + b["likes"][lab])
        if b["getters"]:
            out.append("  " + b["getters"])
        if b["functions"]:
            out.append("  " + b["functions"])
        for c in b["calls"]:
            out.append("  " + c)
        for n in b["notes"]:
            out.append("  note: " + n)
        dumps = [d for d in DUMPS if d in b["items"]]
        if all_items:
            out.append("  every item:")
            for d in dumps:
                out.extend(_row(it, "like" if it["like"] else "") for it in b["items"][d])
        else:
            likes = [it for d in dumps for it in b["items"][d] if it["like"]]
            out.append("  deployable-like items: %d" % len(likes))
            out.extend(_row(it, "like") for it in likes)
            if base_n is not None:
                new = [it for d in dumps for it in b["items"][d] if it["i"] > base_n]
                out.append("  items above the baseline count %d (appeared during the deployment): %d" % (base_n, len(new)))
                out.extend(_row(it, "new") for it in new)
        first = next((d for d in ("start", "start_nophase") if d in b["items"]), None)
        if first and "plus10s" in b["items"]:
            ch = changed(b["items"][first], b["items"]["plus10s"])
            out.append("  changed between %s and plus10s: %d" % (first, len(ch)))
            for a, c in ch[:40]:
                out.append(_row(a, "before"))
                out.append(_row(c, "after"))
        if dumps:
            names = collections.Counter(it["name"] or it["str"] for it in b["items"][dumps[0]])
            out.append("  most frequent names (%s): %s" % (dumps[0], ", ".join(
                "%s x%d" % (n or "-", c) for n, c in names.most_common(15))))
    return out


def write_csv(battles, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(COLS)
        for b in battles:
            for d, items in b["items"].items():
                for it in items:
                    w.writerow([b["n"], d, it["i"], it["name"], it["x"], it["z"], it["y"], it["owner"], it["health"],
                                it["destroyed"], int(it["like"]), it["str"]])


def newest_session():
    if not os.path.isdir(SESSIONS):
        return None
    dirs = sorted(d for d in os.listdir(SESSIONS) if os.path.isfile(os.path.join(SESSIONS, d, "twai_log.txt")))
    return os.path.join(SESSIONS, dirs[-1]) if dirs else None


def main(argv):
    args = list(argv[1:])
    all_items = "--all" in args
    if all_items:
        args.remove("--all")
    csv_path = None
    if "--csv" in args:
        k = args.index("--csv")
        csv_path = args[k + 1] if k + 1 < len(args) else None
        del args[k:k + 2]
        if not csv_path:
            print("--csv needs a file name")
            return 2
    src = args[0] if args else newest_session()
    if not src:
        print("no session folder with twai_log.txt in %s" % SESSIONS)
        return 1
    path = os.path.join(src, "twai_log.txt") if os.path.isdir(src) else src
    if not os.path.isfile(path):
        print("no file %s" % path)
        return 1
    battles = parse_file(path)
    print("DPL1 deployables probe: %s" % path)
    for line in report(battles, all_items):
        print(line)
    if csv_path:
        write_csv(battles, csv_path)
        print("csv: %s" % csv_path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
