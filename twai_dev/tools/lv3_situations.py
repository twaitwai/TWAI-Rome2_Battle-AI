"""lv3_situations.py - LV3a: parse Claude's past field battle plans (twai_plans_log.txt of every session) into a
compact test corpus twai_dev/tests/testdata/lv3_situations.json.

Each record of a plans log is one JSON line (plan, time, tick, why, briefing, answer, warnings, ...). Only field
battles are kept: the start plan (plan 1) briefing carries the line "BATTLE TYPE FIELD BATTLE"; reviews (plan 2 and
later) have no battle type line and inherit it from the last start plan of the same log. The terrain map and the
full briefing text are not stored.

Start: python twai_dev\\tools\\lv3_situations.py   (prints a summary)
"""
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEV = os.path.dirname(HERE)
SESSIONS = os.path.join(DEV, "sessions")
if not os.path.isdir(SESSIONS) and os.path.isdir(os.path.join(DEV, "sitzungen")):  # EN1: old folder name
    SESSIONS = os.path.join(DEV, "sitzungen")
OUT = os.path.join(DEV, "tests", "testdata", "lv3_situations.json")
GOLD_SESSION = "20261124_190959"

UNIT_RE = re.compile(r"^([AE]\d+\.\d+) (.*)$")
NUM = r"[-+]?\d+(?:\.\d+)?"


def _num(s):
    try:
        f = float(s)
        return int(f) if f == int(f) and "." not in s else f
    except (TypeError, ValueError):
        return None


class Problems:
    """Counts parse problems instead of crashing."""

    def __init__(self):
        self.count = 0
        self.notes = []

    def add(self, where, what):
        self.count += 1
        if len(self.notes) < 40:
            self.notes.append(where + ": " + what)


# ---------------------------------------------------------------- unit lines

def parse_unit_line(line):
    """One OWN UNITS / VISIBLE ENEMIES line -> dict. Unknown segments go to 'extra'."""
    segs = line.split(" | ")
    m = UNIT_RE.match(segs[0])
    if not m:
        return None
    u = {"id": m.group(1), "name": m.group(2).strip()}
    if len(segs) > 1:
        cls = segs[1].strip()
        u["general"] = "GENERAL" in cls or cls.startswith("general")
        u["player_general"] = "PLAYER'S GENERAL" in cls
        u["class"] = cls.split(",")[0].strip()
    extra = []
    for seg in segs[2:]:
        s = seg.strip()
        mm = re.match(r"^(\d+) men(?:, (.*))?$", s)
        if mm:
            u["men"] = int(mm.group(1))
            if mm.group(2):
                u["men_note"] = mm.group(2)
            continue
        mm = re.match(r"^\((" + NUM + r"),(" + NUM + r")\)$", s)
        if mm:
            u["pos"] = [_num(mm.group(1)), _num(mm.group(2))]
            continue
        if s.startswith("Att") and not s.startswith("Attr "):
            u["stats"] = {k: _num(v) for k, v in re.findall(r"([A-Za-z]+)(" + NUM + ")", s)}
            continue
        if s.startswith("Spd "):
            u["body"] = s
            mm = re.match(r"Spd (" + NUM + r")/(" + NUM + ")", s)
            if mm:
                u["speed"] = [_num(mm.group(1)), _num(mm.group(2))]
            continue
        mm = re.match(r"^([+-]\d+) vs cav$", s)
        if mm:
            u["vs_cav"] = int(mm.group(1))
            continue
        mm = re.match(r"^(\w+) (\d+)m ammo (" + NUM + r") acc (\d+)", s)
        if mm:
            u["missile"] = {"weapon": mm.group(1), "range": int(mm.group(2)), "ammo": _num(mm.group(3)),
                            "acc": int(mm.group(4))}
            continue
        if s.startswith("Attr "):
            u["attr"] = s[5:]
            continue
        if s.startswith("Abil "):
            u["abil"] = s[5:]
            continue
        mm = re.match(r"^tired (" + NUM + ")", s)
        if mm:
            u["tired"] = _num(mm.group(1))
            continue
        mm = re.match(r"^state (\d+) (\w+), break (\d+) (\w+)", s)
        if mm:
            u["state"] = {"code": int(mm.group(1)), "word": mm.group(2), "break": int(mm.group(3)),
                          "morale": mm.group(4)}
            continue
        if s == "standing":
            u["motion"] = {"moving": False}
            continue
        mm = re.match(r"^moving (" + NUM + r") m/s brg (" + NUM + ")", s)
        if mm:
            u["motion"] = {"moving": True, "speed": _num(mm.group(1)), "brg": _num(mm.group(2))}
            continue
        if s.startswith("melee with "):
            u["melee_with"] = re.findall(r"[AE]\d+\.\d+", s)
            continue
        if s.startswith("role "):
            u["role"] = s[5:].strip()
            continue
        if s.startswith("task: "):
            u["task"] = s[6:]
            continue
        if s.startswith("doing: "):
            u["doing"] = s[7:]
            continue
        if s.startswith("foot can catch: "):
            u["foot_can_catch"] = s[16:]
            continue
        mm = re.match(r"^([-+]\d+) men/10 s$", s)
        if mm:
            u["men_change_10s"] = int(mm.group(1))
            continue
        mm = re.match(r"^directive for (\d+) more s$", s)
        if mm:
            u["directive_left_s"] = int(mm.group(1))
            continue
        if s.startswith("IDLE for "):
            u["idle"] = s
            continue
        if s == "hidden":
            u["hidden"] = True
            continue
        extra.append(s)
    if extra:
        u["extra"] = extra
    return u


# ---------------------------------------------------------------- briefing blocks

def _line_after(lines, prefix):
    for ln in lines:
        if ln.startswith(prefix):
            return ln
    return None


def parse_battle_state(line):
    """'Battle state EVEN (...): balance of power 63:37; fighting 100 / 100; ...' -> dict."""
    if not line:
        return None
    out = {"label": None}
    mm = re.match(r"Battle state (\w+)", line)
    if mm:
        out["label"] = mm.group(1)
    body = line.split("):", 1)[1] if "):" in line else line
    for part in body.split(";"):
        p = part.strip()
        mm = re.match(r"balance of power (\d+):(\d+)", p)
        if mm:
            out["balance"] = [int(mm.group(1)), int(mm.group(2))]
            continue
        mm = re.match(r"([a-z ()]+?) (" + NUM + r") ?%? / (" + NUM + r") ?%?$", p)
        if mm:
            key = re.sub(r"\W+", "_", mm.group(1).strip()).strip("_")
            out[key] = [_num(mm.group(2)), _num(mm.group(3))]
            continue
        mm = re.match(r"general in the fight (\w+) / (\w+)", p)
        if mm:
            out["general_in_fight"] = [mm.group(1), mm.group(2)]
            continue
        if p.startswith("votes:"):
            out["votes"] = p[6:].strip()
    return out


def parse_lines(line):
    """LINES left to right ...: yours A1.5 -34, A1.1 +7 (49 m back); his E1.3 -41 ... -> dict."""
    if not line:
        return None
    body = line.split(":", 1)[1] if ":" in line else line
    out = {}
    for side in ("yours", "his"):
        mm = re.search(side + r" (.*?)(?:;|\.$|$)", body)
        if not mm:
            continue
        lst = []
        for uid, off, back in re.findall(r"([AE]\d+\.\d+) ([-+]?\d+)(?: \((\d+) m back\))?", mm.group(1)):
            d = {"unit": uid, "offset": int(off)}
            if back:
                d["back"] = int(back)
            lst.append(d)
        out[side] = lst
    return out


GRADES_RE = "wins clearly|loses clearly|wins|even|loses|never"   # EL6: 5 grades, old corpus 3 words (long first)


def parse_matchup(lines, i):
    """MATCHUP header at lines[i]; next line = enemy columns; then one row per own unit."""
    if i is None:
        return None
    cols = re.findall(r"E\d+\.\d+", lines[i + 1]) if i + 1 < len(lines) else []
    table = {}
    for ln in lines[i + 2:]:
        mm = re.match(r"^\s+(A\d+\.\d+)\s*((?:%s),.*)$" % GRADES_RE, ln)   # "A1.10loses,n": no gap
        if not mm:
            break
        cells = re.findall(r"(%s),([yn])" % GRADES_RE, mm.group(2))
        table[mm.group(1)] = {c: {"result": r, "catch": k} for c, (r, k) in zip(cols, cells)}
    return {"columns": cols, "table": table}


def parse_default_plan(line):
    if not line:
        return None
    out = {"roles": {}}
    mm = re.search(r"roles (.*?); hammer_side", line)
    if mm:
        for uid, role in re.findall(r"([AE]\d+\.\d+)=(\w+)", mm.group(1)):
            out["roles"][uid] = role
    mm = re.search(r"hammer_side (\w+)", line)
    out["hammer_side"] = mm.group(1) if mm else None
    mm = re.search(r"posture (\w+)", line)
    out["posture"] = mm.group(1) if mm else None
    return out


def parse_enemy_general(line):
    if not line:
        return None
    mm = re.match(r"ENEMY GENERAL[^:]*: (E\d+\.\d+) (.*?), (\w+), (\d+) men at \((" + NUM + r"),(" + NUM + r")\)",
                  line)
    out = {"raw": line.split(":", 1)[1].strip()}
    if mm:
        out.update({"unit": mm.group(1), "name": mm.group(2), "class": mm.group(3), "men": int(mm.group(4)),
                    "pos": [_num(mm.group(5)), _num(mm.group(6))]})
    return out


def parse_enemy_facing(line):
    if not line:
        return None
    return {uid: what.strip() for uid, what in re.findall(r"(E\d+\.\d+) ([^;.]+)", line.split(":", 1)[1])}


def parse_forces(line):
    if not line:
        return None
    body = line.split("):", 1)[1] if "):" in line else line
    out = {}
    for part in body.split(";"):
        p = part.strip().rstrip(".")
        mm = re.match(r"^([a-z ]+?) yours (.*?), his (.*)$", p)
        if not mm:
            if p:
                out.setdefault("notes", []).append(p)
            continue

        def side(s):
            if s.strip() == "none":
                return {"men": 0, "power": 0}
            m2 = re.match(r"(\d+) men \(power (\d+)\)", s.strip())
            return {"men": int(m2.group(1)), "power": int(m2.group(2))} if m2 else {"raw": s.strip()}
        out[mm.group(1).strip().replace(" ", "_")] = {"yours": side(mm.group(2)), "his": side(mm.group(3))}
    return out


def parse_plan_tasks(lines):
    i = next((k for k, ln in enumerate(lines) if ln.startswith("PLAN TASKS")), None)
    if i is None:
        return None
    out = {}
    for ln in lines[i + 1:]:
        mm = re.match(r"^\s+(A\d+\.\d+): (.*)$", ln)
        if not mm:
            break
        out[mm.group(1)] = mm.group(2)
    return out


def parse_briefing(b, prob, where):
    lines = b.split("\n")
    out = {}
    # header
    mm = re.search(r"Battle time (\d+) s\. Phase (\w+)", b)
    out["battle_time"] = int(mm.group(1)) if mm else None
    out["phase"] = mm.group(2) if mm else None
    if not mm:
        prob.add(where, "no battle time / phase")
    bt = _line_after(lines, "BATTLE TYPE")
    out["battle_type_line"] = bt
    cp = _line_after(lines, "Current plan:")
    out["current_plan"] = cp[len("Current plan:"):].strip() if cp else None
    out["battle_state"] = parse_battle_state(_line_after(lines, "Battle state "))
    cav = _line_after(lines, "CAVALRY BALANCE:")
    out["cavalry_balance"] = cav[len("CAVALRY BALANCE:"):].strip() if cav else None
    out["plan_tasks"] = parse_plan_tasks(lines)
    out["warnings_in_briefing"] = [ln for ln in lines if ln.startswith("WARNING:")] or None
    # start plan data
    if any(ln.startswith("START PLAN DATA") for ln in lines):
        try:
            mi = next((k for k, ln in enumerate(lines) if ln.startswith("MATCHUP")), None)
            dep = _line_after(lines, "DEPLOYED ORDER:")
            out["start_data"] = {
                "enemy_general": parse_enemy_general(_line_after(lines, "ENEMY GENERAL")),
                "enemy_facing": parse_enemy_facing(_line_after(lines, "ENEMY FACING:")),
                "forces": parse_forces(_line_after(lines, "FORCES by arm")),
                "lines": parse_lines(_line_after(lines, "LINES left to right")),
                "matchup": parse_matchup(lines, mi),
                "default_plan": parse_default_plan(_line_after(lines, "DEFAULT PLAN")),
                "deployed_order": dep[len("DEPLOYED ORDER:"):].strip() if dep else None,
            }
            for k, v in out["start_data"].items():
                if v is None:
                    prob.add(where, "start data block missing: " + k)
        except Exception as e:  # robust: never crash on one record
            prob.add(where, "start data: %r" % e)
            out["start_data"] = None
    else:
        out["start_data"] = None
    # units
    own, enemy, section = [], [], None
    for ln in lines:
        if ln.startswith("OWN UNITS"):
            section = own
            continue
        if ln.startswith("VISIBLE ENEMIES"):
            section = enemy
            continue
        if ln.startswith("Enemies out of sight"):
            out["out_of_sight"] = ln
            section = None
            continue
        if section is not None and UNIT_RE.match(ln):
            try:
                u = parse_unit_line(ln)
            except Exception as e:
                prob.add(where, "unit line: %r" % e)
                u = None
            if u:
                section.append(u)
    out["own_units"] = own
    out["enemy_units"] = enemy
    grp = any(ln.startswith("YOUR GROUPS") for ln in lines)   # 07.12.: since 01.12. groups, no unit lines
    if not own and not grp:
        prob.add(where, "no own units")
    return out


def side_of(bt):
    if not bt:
        return None
    if "you attack" in bt:
        return "attack"
    if "you defend" in bt:
        return "defend"
    return None


def is_field(bt):
    return bool(bt) and "FIELD BATTLE" in bt


# ---------------------------------------------------------------- driver

def build(sessions_dir=SESSIONS):
    prob = Problems()
    records = []
    stats = {"sessions": 0, "logs": 0, "records": 0, "battle_types": {}, "kept_by_type": {}, "start": 0,
             "review": 0, "skipped": 0}
    for path in sorted(glob.glob(os.path.join(sessions_dir, "*", "twai_plans_log.txt"))):
        sess = os.path.basename(os.path.dirname(path))
        pc = os.environ.get("COMPUTERNAME", "")
        if pc and sess.lower().endswith("-" + pc.lower()):   # cloud sync conflict copy of a session folder
            continue
        stats["logs"] += 1
        kept_here = 0
        bt, battle_no = None, 0
        with open(path, encoding="utf-8", errors="replace") as fh:
            for n, raw in enumerate(fh, 1):
                if not raw.strip():
                    continue
                where = "%s#%d" % (sess, n)
                stats["records"] += 1
                try:
                    r = json.loads(raw)
                except ValueError as e:
                    prob.add(where, "bad json: %s" % e)
                    continue
                b = r.get("briefing") or ""
                m = re.search(r"BATTLE TYPE[^\n]*", b)
                if r.get("plan") == 1 or m:
                    bt = m.group(0) if m else None
                    battle_no += 1
                    key = re.sub(r"\s*\(PB1:.*\)$", "", bt) if bt else "none"
                    stats["battle_types"][key] = stats["battle_types"].get(key, 0) + 1
                if not is_field(bt):
                    stats["skipped"] += 1
                    continue
                try:
                    p = parse_briefing(b, prob, where)
                except Exception as e:
                    prob.add(where, "briefing: %r" % e)
                    continue
                rec = {
                    "session": sess,
                    "battle": battle_no,
                    "plan": r.get("plan"),
                    "kind": "start" if r.get("plan") == 1 else "review",
                    "tick": r.get("tick"),
                    "asked_tick": r.get("asked_tick"),
                    "why": r.get("why"),
                    "battle_type": bt,
                    "side": side_of(bt),
                    "gold": sess == GOLD_SESSION,
                }
                p.pop("battle_type_line", None)
                rec.update(p)
                rec["answer"] = r.get("answer")
                rec["warnings"] = r.get("warnings")
                records.append(rec)
                kept_here += 1
                stats["kept_by_type"][bt] = stats["kept_by_type"].get(bt, 0) + 1
                stats["start" if rec["kind"] == "start" else "review"] += 1
        if kept_here:
            stats["sessions"] += 1
    stats["problems"] = prob.count
    stats["problem_notes"] = prob.notes
    return records, stats


def main(out=OUT):
    records, st = build()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(records, fh, ensure_ascii=False, separators=(",", ":"))
    print("logs read: %d, records: %d, skipped (not field): %d" % (st["logs"], st["records"], st["skipped"]))
    print("battle types (start plans):")
    for k, v in sorted(st["battle_types"].items()):
        print("  %3d  %s" % (v, k))
    print("sessions with field records: %d" % st["sessions"])
    print("kept per battle type:")
    for k, v in sorted(st["kept_by_type"].items()):
        print("  %3d  %s" % (v, k))
    print("start plans: %d, reviews: %d, total kept: %d" % (st["start"], st["review"], len(records)))
    print("parse problems: %d" % st["problems"])
    for note in st["problem_notes"]:
        print("  " + note)
    print("written: %s (%d KB)" % (out, os.path.getsize(out) // 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
