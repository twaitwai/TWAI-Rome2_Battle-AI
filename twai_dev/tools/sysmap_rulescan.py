"""SYSMAP rule quality scan: lists rules that look pasted from code.

Usage: python twai_dev/tools/sysmap_rulescan.py <batch> [--all]
Prints a count and, with --all, every flagged rule (fn id, rule n, when, does).
A flagged rule must be rewritten in battle words (see WORKER_BRIEF.md, rule quality).
"""
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CODE = re.compile(r"[=!<>]=|\.get\(|\bnot \w+_ON\b|\w+\(\w*\)|\band\b.*\(|'\w+'")
AUTO = re.compile(r"^(returns|nested branch|return|continue|break)")


def flagged(rule):
    return bool(CODE.search(str(rule.get("when", ""))) or AUTO.match(str(rule.get("does", ""))))


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    path = os.path.join(ROOT, "twai_dev", "docs", "sysmap", "work", argv[1], "functions.jsonl")
    total = bad = 0
    fns = set()
    for line in open(path, encoding="utf-8"):
        if not line.strip():
            continue
        rec = json.loads(line)
        for rule in rec.get("rules") or []:
            total += 1
            if flagged(rule):
                bad += 1
                fns.add(rec.get("id"))
                if "--all" in argv:
                    print("%s #%s | when: %s | does: %s" % (rec.get("id"), rule.get("n"),
                                                           rule.get("when"), rule.get("does")))
    print("batch %s: rules %d, code-like %d in %d functions" % (argv[1], total, bad, len(fns)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
