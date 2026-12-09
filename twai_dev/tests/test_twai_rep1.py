"""test_twai_rep1.py - REP1 (owner 05.12.): the closing error report (twai_error_report.txt, twai_diag.py report and the
notepad window) runs only in the owner's working copy, never in a released copy. Marker: twai_dev\\docs\\STAND.md, which
the release builder never ships. Reads the start script, runs its marker line in PowerShell on two temp folders.
Start: python twai_dev\\tests\\test_twai_rep1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import shutil
import subprocess
import sys
import tempfile

import twai_release as REL

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PS1 = os.path.join(ROOT, "twai_mod", "start", "twai_start3.ps1")
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


src = open(PS1, encoding="utf-8").read()
lines = src.splitlines()
marker = [l for l in lines if l.startswith("$devCopy = ")]
check("one marker line $devCopy in the start script", len(marker) == 1, marker)
check("the marker is twai_dev\\docs\\STAND.md under the twai folder",
      marker and 'Join-Path $twaiRoot "twai_dev\\docs\\STAND.md"' in marker[0], marker)
i_dev = src.find("$devCopy = ")
i_rep = src.find("twai_diag.py\" report")
i_note = src.find("Start-Process notepad $bericht")
check("the report call comes after the marker", 0 <= i_dev < i_rep, (i_dev, i_rep))
block = src[src.find("if ($devCopy) {"):]
block = block[:block.find("\n}\n") + 3]
check("report and notepad sit inside the if ($devCopy) block",
      "twai_diag.py\" report" in block and "Start-Process notepad $bericht" in block, block)
check("exactly one report call and one notepad call in the script",
      src.count("twai_diag.py\" report") == 1 and src.count("Start-Process notepad") == 1)
check("the final line names the report only in the working copy",
      'if ($devCopy) { Write-Host "Finished. Error report: $bericht" } else { Write-Host "Finished." }' in src)
check("the session copy still runs for everyone (not inside the REP1 block)",
      "$kopiert = 0" in src and "$kopiert = 0" not in block)
check("$twaiRoot is set before the marker", 0 <= src.find("$twaiRoot = Split-Path $mod -Parent") < i_dev)

# release builder: twai_dev/docs is never shipped, so a released copy has no marker
check("release excludes twai_dev/docs/STAND.md", REL.excluded("twai_dev/docs/STAND.md"))
check("release excludes twai_dev/docs at any depth", REL.excluded("twai_dev/docs/nachtraege/Nachtrag_HC1c.md"))
check("the start script itself is released", not REL.excluded("twai_mod/start/twai_start3.ps1"))
check("twai_dev/docs is not a public folder", not any(p.startswith("twai_dev/docs") for p in REL.PUBLIC_DIRS))
check("the working copy has the marker", os.path.isfile(os.path.join(ROOT, "twai_dev", "docs", "STAND.md")))

# run the marker line in PowerShell on a copy with and without STAND.md
ps = shutil.which("pwsh") or shutil.which("powershell")
if not ps or not marker:
    check("PowerShell found", False, ps)
else:
    tmp = tempfile.mkdtemp(prefix="twai_rep1_")
    try:
        dev, pub = os.path.join(tmp, "dev"), os.path.join(tmp, "pub")
        os.makedirs(os.path.join(dev, "twai_dev", "docs"))
        os.makedirs(os.path.join(pub, "twai_dev", "tests"))
        open(os.path.join(dev, "twai_dev", "docs", "STAND.md"), "w").write("x")

        def run(root):
            cmd = "$twaiRoot = '%s'; %s; Write-Output $devCopy" % (root.replace("'", "''"), marker[0])
            r = subprocess.run([ps, "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True,
                               text=True, timeout=60)
            return r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr
        check("working copy (STAND.md present): report on", run(dev) == "True", run(dev))
        check("released copy (no twai_dev\\docs): report off", run(pub) == "False", run(pub))
        os.makedirs(os.path.join(pub, "twai_dev", "docs"))
        check("released copy with an empty twai_dev\\docs: still off", run(pub) == "False", run(pub))
        r = subprocess.run([ps, "-NoProfile", "-NonInteractive", "-Command",
                            "$e=$null; [void][System.Management.Automation.Language.Parser]::ParseFile('%s',[ref]$null,"
                            "[ref]$e); Write-Output $e.Count" % PS1.replace("'", "''")],
                           capture_output=True, text=True, timeout=60)
        check("the start script parses without errors", r.stdout.strip() == "0", (r.stdout, r.stderr))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
