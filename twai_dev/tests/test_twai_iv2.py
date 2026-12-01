"""test_twai_iv2.py - IV2: the session checker twai_dev\tools\twai_sessioncheck.py on small fake session folders in a
temp dir (no real session). Start: python twai_dev\tests\test_twai_iv2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import tempfile

import twai_invcheck as IC
import twai_sessioncheck as SC

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def trace_line(sec, t, uid, name, x, z, men=100, task="Line 1", routing=False):
    return "10:%02d:%02d t=%d %s %s (%d,%d) h=390.0 w=6 men=%d ammo=0.0%s | task: %s | doing: holds (halt)\n" % (
        sec // 60, sec % 60, t, uid, name, x, z, men, " ROUTING" if routing else "", task)


def make(root, name, trace=None, general=None):
    d = os.path.join(root, name)
    os.makedirs(d)
    if trace is not None:
        with open(os.path.join(d, "twai_trace_log.txt"), "w", encoding="utf-8") as f:
            f.writelines(trace)
    if general is not None:
        with open(os.path.join(d, "twai_general_log.txt"), "w", encoding="utf-8") as f:
            f.writelines(g + "\n" for g in general)
    return d


def base_trace(withdraw_from=None, cancel_at=None):
    lines = []
    for i in range(6):
        t = 10 + 5 * i
        for uid, name in (("A1.1", "general"), ("A1.2", "line1")):
            task = "Line 1"
            if uid == "A1.2" and withdraw_from is not None and i >= withdraw_from:
                task = "Withdraw A1.2" if not (cancel_at is not None and i >= cancel_at) else "Line 1"
            lines.append(trace_line(t, t, uid, name, 10, 20 + i, task=task))
    return lines


with tempfile.TemporaryDirectory() as root:
    # trace parsing
    d = make(root, "20260101_000001", trace=base_trace(), general=["10:00:22 Battle state EVEN (percent ...)"])
    ticks, clock, gens = SC.read_trace(os.path.join(d, "twai_trace_log.txt"))
    check("trace: 6 ticks, 2 units, general id A1.1", len(ticks) == 6 and len(ticks[10]) == 2 and gens == {"A1.1"},
          (len(ticks), gens))
    check("trace: position and men parsed", ticks[15]["A1.2"]["pos"] == (10, 21) and ticks[15]["A1.2"]["men"] == 100)
    tl, info = SC.build_timeline(d)
    check("timeline: 6 ticks with trace and general log", len(tl.ticks) == 6 and info["trace"] and info["general"])
    check("verdict is carried to the ticks after the line", tl.ticks[1].get("verdict") is None and
          tl.ticks[2].get("verdict") == "even" and tl.ticks[5].get("verdict") == "even")

    # I1 from ARB0 lines
    gen = ["10:00:12 ARB0: A1.2 3 owners in 10 s: line, flank, pair",
           "10:00:22 ARB0: A1.1 ping-pong guard <-> missiles, 4 switches in 20 s",
           "10:00:30 ARB0 summary t=30: 1 units with 3+ owners (A1.2 x1), 1 ping-pong"]
    d1 = make(root, "20260101_000002", trace=base_trace(), general=gen)
    res = IC.run(SC.build_timeline(d1)[0])
    check("I1: two ARB0 events counted, the summary line is not an event", res["I1"].count == 2, res["I1"].count)
    check("I1 example names the unit and the clock time", "A1.2" in res["I1"].examples()[0] and
          "10:00:12" in res["I1"].examples()[0], res["I1"].examples())
    d2 = make(root, "20260101_000003", trace=base_trace(), general=["10:00:12 ARB0 summary t=12: 0 units with 3+ owners"])
    check("I1: only summaries means zero violations, not no data", IC.run(SC.build_timeline(d2)[0])["I1"].status == "ok")
    d3 = make(root, "20260101_000004", trace=base_trace(), general=["10:00:12 Commander: something"])
    check("I1: general log without any ARB0 line is no data", IC.run(SC.build_timeline(d3)[0])["I1"].status == "no data")

    # I12 from Withdraw lines
    wd = ["10:00:20 Battle state CRITICAL (percent ...)", "10:00:25 Withdraw: A1.1 leaves the battlefield (Claude: move 70 m, white flag)"]
    d4 = make(root, "20260101_000005", trace=base_trace(), general=wd)
    r12 = IC.run(SC.build_timeline(d4)[0])["I12"]
    check("I12: general leaves in a critical battle is a violation", r12.count == 1 and r12.hits[0][1] == ["A1.1"], r12.hits)
    wd2 = ["10:00:20 Battle state LOST (percent ...)", "10:00:25 Withdraw: A1.1 leaves the battlefield (battle hopeless)"]
    d5 = make(root, "20260101_000006", trace=base_trace(), general=wd2)
    check("I12: general leaves in a lost battle is clean", IC.run(SC.build_timeline(d5)[0])["I12"].count == 0)
    wd3 = ["10:00:20 Battle state EVEN (percent ...)", "10:00:25 Withdraw: A1.2 leaves the battlefield (x)"]
    d6 = make(root, "20260101_000007", trace=base_trace(), general=wd3)
    check("I12: another unit leaving is clean", IC.run(SC.build_timeline(d6)[0])["I12"].count == 0)
    d7 = make(root, "20260101_000008", trace=base_trace(), general=["10:00:25 Withdraw: A1.1 leaves the battlefield (x)"])
    check("I12: no verdict line at all is no data", IC.run(SC.build_timeline(d7)[0])["I12"].status == "no data")
    # GW2 (general.9): the last resort leave is counted apart, never a violation
    lr = ["10:00:20 Battle state EVEN (percent ...)", "10:00:25 GW2 WARNING: no way to save the general A1.1 from "
          "E1.9 (no foot in time, no spears, no cavalry, no helper in time, counter-charge ratio 0.2): he leaves the "
          "field; the AI failed to protect him", "10:00:26 Withdraw: A1.1 leaves the battlefield (x)"]
    r12 = IC.run(SC.build_timeline(make(root, "20260101_000008b", trace=base_trace(), general=lr))[0])["I12"]
    check("GW2: a WARNING line plus the leave in an even battle: 0 violations, 1 general lost to the AI (last resort)",
          r12.count == 0 and len(r12.last) == 1 and IC.row(r12).endswith("1 general lost to the AI (last resort)"),
          (r12.hits, r12.last, IC.row(r12)))
    d9 = make(root, "20260101_000008c", trace=base_trace(), general=lr[:1] + lr[2:] + [lr[1].replace(":25", ":45")])
    r12 = IC.run(SC.build_timeline(d9)[0])["I12"]
    check("GW2: a leave before any WARNING stays a violation, the later WARNING counts apart; report line shows both",
          r12.count == 1 and len(r12.last) == 1 and any(x.startswith("I12  1 violation ") and "1 general lost to the AI"
                                                         in x for x in SC.report_lines(d9)), (r12.hits, r12.last))

    # I2 from the trace task
    d8 = make(root, "20260101_000009", trace=base_trace(withdraw_from=1, cancel_at=3))
    check("I2: withdraw task replaced by another task is a violation", IC.run(SC.build_timeline(d8)[0])["I2"].count == 1)
    d9 = make(root, "20260101_000010", trace=base_trace(withdraw_from=1))
    check("I2: withdraw task kept to the end is clean", IC.run(SC.build_timeline(d9)[0])["I2"].status == "ok")

    # missing logs
    dm = make(root, "20260101_000011")
    tlm, infom = SC.build_timeline(dm)
    check("empty folder: all invariants no data", all(r.status == "no data" for r in IC.run(tlm).values()) and
          not infom["trace"] and not infom["general"])
    dg = make(root, "20260101_000012", general=["10:00:12 ARB0: A1.2 3 owners in 10 s: a, b, c"])
    check("general log without trace still builds a timeline", IC.run(SC.build_timeline(dg)[0])["I1"].count == 1)

    # report
    lines = SC.report_lines(d1)
    check("report: at most 40 lines, one row per invariant", len(lines) <= 40 and sum(
        1 for x in lines if x[:2] in ("I1", "I2", "I3", "I4", "I5", "I6", "I7", "I8", "I9")) >= 9, len(lines))
    check("report: no data and pending are written out", any(x.startswith("I9") and "no data (pending)" in x for x in lines) and
          any("Failed (active): I1" in x for x in lines), lines[-3:])
    big = make(root, "20260101_000013", trace=base_trace(), general=[
        "10:00:%02d ARB0: A1.%d 3 owners in 10 s: a, b, c" % (i % 60, i) for i in range(30)])
    check("report: many violations still stay within 40 lines", len(SC.report_lines(big)) <= 40, len(SC.report_lines(big)))

    # newest session
    old = SC.SESSIONS
    SC.SESSIONS = root
    check("newest session is the last folder by name", os.path.basename(SC.newest_session()) == "20260101_000013",
          SC.newest_session())
    SC.SESSIONS = old
    check("main: a missing folder gives exit code 2", SC.main(["x", os.path.join(root, "nope")]) == 2)

print("\n%d failures" % len(fails))
raise SystemExit(len(fails))
