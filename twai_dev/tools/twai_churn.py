"""twai_churn.py - GT2: churn measure of a game test session (owner finding 29.11.: "a lot of chaos in both battles").

Reads only twai_trace_log.txt (own units every about 5 s: task note and executor status) and twai_general_log.txt
(grep style, line by line) of one session folder and prints per battle:
- doing changes: changes of what a unit does between two trace samples (attack target, move, stand, withdraw, skirmish),
  per unit and minute, and the A-B-A flips within 15 s (a decision undone);
- task owner changes (the module prefix of the trace task note);
- DG1 leaves ("repeat 1"), how many with 0 men lost in their first 4 s, how many ended by a new order within 12 s;
- PKW1 waits for the pike wall, MK1 keeps (GT2), ARB0 units with 3+ owners in the last summary;
- the task sources of the doing changes, most frequent first.
Usage: python twai_dev/tools/twai_churn.py <session folder>   (default: the newest folder in twai_dev/sessions)
Compare the numbers of a session before and after a change (the trace samples about every 5 s, so short flips are
undercounted the same way in both).
"""
import collections
import os
import re
import sys

DOING = re.compile(r"^(\d\d):(\d\d):(\d\d) t=\d+ (A1\.\d+) .*?\| task: (.*?) \| doing: (.*)$")
STAMP = re.compile(r"^(\d\d):(\d\d):(\d\d) (.*)$")


def sec(h, m, s):
    return int(h) * 3600 + int(m) * 60 + int(s)


def klass(doing):
    d = doing.strip()
    m = re.search(r"attacks (E\d\.\d+)", d)
    if m:
        return "atk " + m.group(1)
    if "withdraw" in d:
        return "withdraw"
    if d.startswith("holds") or "on slot" in d:
        return "stand"
    if "march" in d or "goes round" in d or "PA1" in d:
        return "move"
    if "skirmish" in d or "fire attack" in d:
        return "skirm"
    if "defends slot" in d:
        return "defend"
    return d.split("(")[0][:20]


def source(task):
    t = task.strip()
    m = re.match(r"([A-Z][A-Za-z0-9]*\d[a-z]?):", t)
    return m.group(1) if m else t.split(":")[0].split("(")[0][:18].strip()


def battles(glog):
    """[(start s, end s)] from 'new battle detected' lines of the general log."""
    starts, last = [], None
    with open(glog, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = STAMP.match(line)
            if not m:
                continue
            t = sec(*m.group(1, 2, 3))
            last = t
            if "new battle detected" in m.group(4):
                starts.append(t)
    return [(s, (starts[k + 1] - 1) if k + 1 < len(starts) else (last or s)) for k, s in enumerate(starts)]


def measure(folder):
    glog = os.path.join(folder, "twai_general_log.txt")
    tlog = os.path.join(folder, "twai_trace_log.txt")
    rows = collections.defaultdict(list)
    if os.path.exists(tlog):
        with open(tlog, encoding="utf-8", errors="replace") as f:
            for line in f:
                m = DOING.match(line.strip())
                if m:
                    rows[m.group(4)].append((sec(*m.group(1, 2, 3)), klass(m.group(6)), source(m.group(5))))
    glines = []
    with open(glog, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = STAMP.match(line.rstrip("\n"))
            if m:
                glines.append((sec(*m.group(1, 2, 3)), m.group(4)))
    out = []
    for k, (lo, hi) in enumerate(battles(glog)):
        r = {"battle": k + 1, "minutes": max(0.1, (hi - lo) / 60.0)}
        ch, flips, owners, per, by = 0, 0, 0, {}, collections.Counter()
        for u, rs in rows.items():
            rs = [x for x in rs if lo <= x[0] <= hi]
            n = 0
            for i in range(1, len(rs)):
                if rs[i][1] != rs[i - 1][1]:
                    n += 1
                    by[rs[i][2]] += 1
                    if i >= 2 and rs[i][1] == rs[i - 2][1] and rs[i][0] - rs[i - 2][0] <= 15:
                        flips += 1
                if rs[i][2] != rs[i - 1][2]:
                    owners += 1
            if rs:
                per[u] = n
            ch += n
        r.update(changes=ch, per_unit_min=ch / r["minutes"] / max(1, len(per)), flips=flips, owner_changes=owners,
                 per_unit=per, sources=by.most_common(8))
        g = [(t, s) for t, s in glines if lo <= t <= hi]
        start, nolos, undone, dg = {}, 0, 0, 0
        for t, s in g:
            m = re.match(r"DG1: (A\d\.\d+) withdraw from \S+: repeat 1 \(lost (\d+) men", s)
            if m:
                dg += 1
                nolos += m.group(2) == "0"
                start[m.group(1)] = t
                continue
            m = re.match(r"DG1: (A\d\.\d+) withdraw ended: new order", s)
            if m and m.group(1) in start and t - start[m.group(1)] <= 12:
                undone += 1
        arb = [s for t, s in g if s.startswith("ARB0 summary")]
        r.update(dg1=dg, dg1_no_loss=nolos, dg1_undone=undone,
                 pkw1_waits=sum(1 for _t, s in g if re.match(r"PKW1: A\S+ waits for the pike wall", s)),
                 mk1=sum(1 for _t, s in g if s.startswith("MK1: ")), arb0=(arb[-1] if arb else "-"))
        out.append(r)
    return out


def main(argv):
    here = os.path.dirname(os.path.abspath(__file__))
    folder = argv[1] if len(argv) > 1 else None
    if folder is None:
        base = os.path.join(os.path.dirname(here), "sessions")
        if not os.path.isdir(base) and os.path.isdir(os.path.join(os.path.dirname(here), "sitzungen")):  # EN1: old folder name
            base = os.path.join(os.path.dirname(here), "sitzungen")
        dirs = sorted((d for d in os.listdir(base) if os.path.isdir(os.path.join(base, d))), reverse=True)
        folder = os.path.join(base, dirs[0])
    print("churn of %s" % folder)
    for r in measure(folder):
        print("battle %d: %.1f min, doing changes %d (%.2f per unit-minute), A-B-A flips <= 15 s %d, task owner "
              "changes %d" % (r["battle"], r["minutes"], r["changes"], r["per_unit_min"], r["flips"],
                              r["owner_changes"]))
        print("  DG1 leaves %d (0 men lost %d, undone by a new order within 12 s %d), PKW1 waits %d, MK1 keeps %d" % (
            r["dg1"], r["dg1_no_loss"], r["dg1_undone"], r["pkw1_waits"], r["mk1"]))
        print("  per unit: %s" % ", ".join("%s %d" % kv for kv in sorted(r["per_unit"].items(), key=lambda x: -x[1])))
        print("  sources: %s" % ", ".join("%s %d" % kv for kv in r["sources"]))
        print("  %s" % r["arb0"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
