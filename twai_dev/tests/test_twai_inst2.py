"""test_twai_inst2.py - INST2: Python auto install in "1 Install TWAI.bat" (asks first, winget per user, fallback hint)
and the per-user Python path in twai_start3.ps1. Reads the bat text only, nothing is run or installed.
Start: python twai_dev\tests\test_twai_inst2.py"""
import _twaipath  # noqa: F401,E402
import os
import sys

ROOT = os.path.dirname(os.path.dirname(_twaipath.TESTS))
fails = []


def check(name, ok, info=""):
    print("PASS" if ok else "FAIL", name, "" if ok else info)
    if not ok:
        fails.append(name)


def read(p):
    with open(p, encoding="utf-8", errors="replace") as f:
        return f.read()


bat = read(os.path.join(ROOT, "1 Install TWAI.bat"))
ps = read(os.path.join(ROOT, "twai_mod", "start", "twai_start3.ps1"))
lines = [ln.strip() for ln in bat.splitlines()]
WIN = "winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements"
check("question in English only", "Python fehlt" not in bat   # owner 09.12.: English only
      and "Python is missing. Install now? (y/n)" in bat)
check("the answer is read with set /p", "set /p " in bat)
check("winget line with --scope user and both accept flags", WIN in lines)
check("winget only after yes: label doinstall, both j and y jump there",
      'if /i "%ANS%"=="j" goto doinstall' in lines and 'if /i "%ANS%"=="y" goto doinstall' in lines)
i_ask, i_inst = bat.index("set /p"), bat.index(WIN)
check("the question comes before the install line", i_ask < i_inst)
check("any other answer goes to the hint", lines[lines.index('if /i "%ANS%"=="y" goto doinstall') + 1] == "goto nopython")
check("the install line is only reachable through the doinstall label",
      bat.index(":doinstall") < i_inst and bat.count("--scope user") == 1)
check("no winget: fallback to the hint", "where winget >nul 2>&1 || goto nopython" in lines)
check("no python after the install: hint", "if not defined TWAIPY goto nopython" in lines)
check("per-user path searched without a new console",
      r'%LOCALAPPDATA%\Programs\Python\Python312\python.exe' in bat and bat.count("call :findpy") == 2)
check("the search runs python, then py -3, then the per-user path",
      bat.index('set "TWAIPY=python"') < bat.index('set "TWAIPY=py -3"') < bat.index("Python312"))
check("hint text stays (python.org, PATH tick)", "https://www.python.org/downloads/" in bat and "Add python.exe to PATH" in bat)
check("installer still started with the found python", "%TWAIPY% twai_install.py %*" in lines)
check("start script searches the per-user path too", r"Programs\Python\Python312\python.exe" in ps and "$LOCALAPPDATA" in ps.replace("$env:LOCALAPPDATA", "$LOCALAPPDATA"))
check("start script finds pythonw next to a full python path", "pythonw.exe" in ps)

print("\nRESULT inst2: %s" % ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), "; ".join(fails))))
sys.exit(len(fails))
