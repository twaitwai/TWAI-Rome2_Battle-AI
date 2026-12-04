# twai_start3.ps1 - starts the commander with the tactics core (M2), terrain map, display and Rome 2.
# New compared to twai_start2.ps1: twai_general2.py (Claude makes the battle plan, twai_tactics.py carries it out).
# Layout twai_mod: this script is in start\, the Python files in ..\code, the data in ..\data, config.json in ..\
# Start: double-click "2 Start TWAI.bat" in the TWAI folder (the parent of twai_mod)

$ErrorActionPreference = "Continue"
$mod = Split-Path $PSScriptRoot -Parent
$code = Join-Path (Split-Path $PSScriptRoot -Parent) "code"
$inst1 = Join-Path $PSScriptRoot "twai_inst1.py"
# INST1: Python 3.10+ from the PATH ("python"), else the Python launcher ("py -3"). The Windows Store stub "python" fails the test.
$py = $null; $pyPre = @()
$pyTest = "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 3)"
if (Get-Command python -ErrorAction SilentlyContinue) { & python -c $pyTest *> $null; if ($LASTEXITCODE -eq 0) { $py = "python" } }
if (-not $py -and (Get-Command py -ErrorAction SilentlyContinue)) { & py -3 -c $pyTest *> $null; if ($LASTEXITCODE -eq 0) { $py = "py"; $pyPre = @("-3") } }
$pu = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"   # INST2: per-user winget install
if (-not $py -and (Test-Path $pu)) { & $pu -c $pyTest *> $null; if ($LASTEXITCODE -eq 0) { $py = $pu } }
if (-not $py) {
    Write-Host "DE: Python 3.10 oder neuer fehlt. Installiere Python von https://www.python.org/downloads/" -ForegroundColor Red
    Write-Host "    (Haken bei 'Add python.exe to PATH'), dann '1 Install TWAI.bat' doppelklicken." -ForegroundColor Red
    Write-Host "EN: Python 3.10 or newer is missing. Install Python from https://www.python.org/downloads/" -ForegroundColor Red
    Write-Host "    (tick 'Add python.exe to PATH'), then double click '1 Install TWAI.bat'." -ForegroundColor Red
    Read-Host "Press Enter to exit"; exit 1
}
$pyw = if ($py -eq "py") { "pyw" } elseif ($py -like "*python.exe") { Join-Path (Split-Path $py -Parent) "pythonw.exe" } else { "pythonw" }
# Game folder: INST1 asks twai_paths (TWAI_GAME, config.json, Steam libraries) and the Steam folder in the registry.
# Fallback: ..\config.json ({"game_dir": "..."}), else the Steam default folder
$game = $null
if (Test-Path $inst1) { $found = "$((& $py @pyPre $inst1 game) | Select-Object -Last 1)".Trim(); if ($found) { $game = $found } }
if (-not $game) {
    $game = "C:\Program Files (x86)\Steam\steamapps\common\Total War Rome II"
    $cfg = Join-Path $mod "config.json"
    if (Test-Path $cfg) {
        try { $c = Get-Content $cfg -Raw | ConvertFrom-Json; if ($c.game_dir) { $game = $c.game_dir } }
        catch { Write-Host "config.json not readable, using the Steam default folder: $cfg" -ForegroundColor Yellow }
    }
}

Write-Host ""
Write-Host "TWAI - commander with tactics core" -ForegroundColor Yellow
Write-Host ""

foreach ($f in "twai_general2.py", "twai_general.py", "twai_tactics.py", "twai_exec.py", "twai_report.py", "twai_terrain.py", "twai_diag.py", "twai_overlay.py", "twai_paths.py", "twai_unitset.py", "twai_map_legend.json", "rules.md", "strategy.md") {
    if (-not (Test-Path (Join-Path $code $f))) { Write-Host "Missing in folder $code`: $f" -ForegroundColor Red; Read-Host "Press Enter to exit"; exit 1 }
}
if (-not (Test-Path $game)) { Write-Host "Game folder not found: $game" -ForegroundColor Red; Read-Host "Press Enter to exit"; exit 1 }
# REL2: TWAI ships no unit data; AB1 builds it on this PC from the game and the mods in used_mods.txt.
# The message shows once per start: now (mod list changed since the last build) or when Rome 2 is up (launcher list).
$ab = Join-Path $code "twai_autobuild.py"
$abShown = $false
$abMsg = { param($w) if (-not $abShown -and ($w -eq "changed" -or $w -eq "new")) {
    Write-Host "EN: Unit data is being rebuilt for your new mod list (about 1 minute, TWAI waits for it)." -ForegroundColor Yellow
    Write-Host "DE: Die Einheitendaten werden fuer deine neue Mod-Liste neu gebaut (etwa 1 Minute, TWAI wartet darauf)." -ForegroundColor Yellow
    $true } else { $abShown } }
if (Test-Path $ab) { $abShown = & $abMsg "$((& $py @pyPre $ab status --dir "$game") | Select-Object -Last 1)".Trim() }
$claudeDirs = @("$env:USERPROFILE\.local\bin", "$env:APPDATA\npm", "$env:LOCALAPPDATA\Programs\claude", "$env:USERPROFILE\.claude\local")
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
    foreach ($d in $claudeDirs) {
        if ((Test-Path "$d\claude.exe") -or (Test-Path "$d\claude.cmd")) { $env:Path = "$d;$env:Path"; Write-Host "Claude Code found in $d" -ForegroundColor Green; break }
    }
}
& $py @pyPre -c "import PIL" *> $null
if ($LASTEXITCODE -ne 0) { Write-Host "Pillow missing. Installing ..." -ForegroundColor Yellow; & $py @pyPre -m pip install pillow }
& $py @pyPre -c "import dxcam, cv2" *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host "dxcam or opencv missing. Installing ..." -ForegroundColor Yellow
    & $py @pyPre -m pip install dxcam opencv-python
}

# INST1: Claude check without a prompt (claude --version, claude auth status). Not ready: level 1 at once with a
# message how to get levels 2 and 3. Ready: the player picks the level.
$level = $null; $backend = $null
if (Test-Path $inst1) {
    $res = "$((& $py @pyPre $inst1 level) | Select-Object -Last 1)".Trim() -split " "
    if ($res.Count -ge 2 -and ($res[0] -in "easy", "normal", "hard")) { $level = $res[0]; $backend = $res[1] }
}
if (-not $level) {
    $backend = "claude"
    if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
        Write-Host "Claude Code ('claude') not found. The tactician leads alone with the default plan." -ForegroundColor Yellow
        $backend = "rules"
    }
    Write-Host "Difficulty:"
    Write-Host "  1  easy     (without Claude, default plan of the tactician only)"
    Write-Host "  2  normal"
    Write-Host "  3  hard"
    $choice = Read-Host "Choice [3]"
    $level = switch ($choice) { "1" { "easy" } "2" { "normal" } default { "hard" } }
}
Write-Host "Level: $level, planner: $backend" -ForegroundColor Green

Write-Host "Pre-check ..."
# INST1: the short Claude test question only on levels 2 and 3. Level 1 shows no Claude lines.
if ($backend -eq "claude") { & $py @pyPre "$code\twai_diag.py" check --dir "$game" --online }
else { & $py @pyPre "$code\twai_diag.py" check --dir "$game" --no-claude }
# UPD1: update check (twai_update.py). Exit code 3 = update installed, the player starts again.
$upd = Join-Path $PSScriptRoot "twai_update.py"
if (Test-Path $upd) {
    & $py @pyPre $upd --root (Split-Path $mod -Parent) --game "$game"
    if ($LASTEXITCODE -eq 3) { Read-Host "Press Enter to exit"; exit 0 }
}
$weiter = Read-Host "Continue? [Y/n]"
if ($weiter -eq "n") { exit 0 }
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
# twai folder = parent folder of twai_mod. Only files that the game (Lua) has to reach stay in the game folder.
$twaiRoot = Split-Path $mod -Parent
# Logs of the previous session are moved to <twai folder>\twai_dev\archive\twai_alt\<start time> (they are the logs of the session BEFORE this start)
$alt = Join-Path $twaiRoot ("twai_dev\archive\twai_alt\" + $stamp)
# Session copy: at the end of the session logs and interface files are copied to <twai folder>\twai_dev\sitzungen\<start time>,
# so that everything is in the twai folder
$sitzung = Join-Path $twaiRoot ("twai_dev\sitzungen\" + $stamp)
foreach ($f in "twai_log.txt", "twai_errors.txt", "twai_general_log.txt", "twai_terrain_log.txt", "twai_overlay_log.txt", "twai_fehlerbericht.txt", "twai_plans_log.txt", "twai_probe_log.txt", "twai_record_log.txt", "twai_trace_log.txt", "twai_heights_log.txt") {
    $src = Join-Path $game $f
    if (Test-Path $src) { New-Item -ItemType Directory -Force $alt | Out-Null; Move-Item $src $alt -Force }
}

$mitAnzeige = Read-Host "Show the display (invisible in fullscreen)? [y/N]"

$gen = Start-Process $py -ArgumentList ($pyPre + @("`"$code\twai_general2.py`"", "--dir", "`"$game`"", "--level", $level, "--backend", $backend)) -WindowStyle Minimized -PassThru
# Z13z7: at level easy Claude never reads a map image (the city recognition still runs, 0 tokens)
$terArgs = $pyPre + @("`"$code\twai_terrain.py`"", "watch", "--dir", "`"$game`"")
if ($level -eq "easy") { $terArgs += "--no-claude" }
$ter = Start-Process $py -ArgumentList $terArgs -WindowStyle Minimized -PassThru
# FM1b: fatigue reader from game memory, elevated (UAC prompt). It ends by itself when Rome 2 ends.
try {
    Start-Process $py -Verb RunAs -WindowStyle Minimized -ErrorAction Stop -ArgumentList ($pyPre + @("`"$code\twai_fatmem.py`"", "--dir", "`"$game`""))
} catch {
    Write-Host "Fatigue reader not started (no admin). TWAI uses the fatigue calculation." -ForegroundColor Yellow
}
$ovl = $null
if ($mitAnzeige -eq "y" -or $mitAnzeige -eq "j") {
    $ovl = Start-Process $pyw -ArgumentList ($pyPre + @("`"$code\twai_overlay.py`"", "--dir", "`"$game`"")) -PassThru
}
Start-Process "steam://rungameid/214950"
Write-Host "Commander and terrain map are running. Waiting for Rome 2 ..."

$p = $null
for ($i = 0; $i -lt 300 -and -not $p; $i++) { Start-Sleep 2; $p = Get-Process Rome2 -ErrorAction SilentlyContinue }
if ($p) {
    Write-Host "Rome 2 is running. Keep this window open; it ends everything with the game."
    if (Test-Path $ab) { $abShown = & $abMsg "$((& $py @pyPre $ab status --dir "$game") | Select-Object -Last 1)".Trim() }
    $weg = 0
    while ($weg -lt 30) {
        Start-Sleep 5
        if (Get-Process Rome2 -ErrorAction SilentlyContinue) { $weg = 0 } else { $weg += 5 }
    }
} else {
    Write-Host "Rome 2 not found. Enter ends everything." -ForegroundColor Red
    Read-Host | Out-Null
}
foreach ($proc in $gen, $ter, $ovl) { if ($proc -and -not $proc.HasExited) { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue } }
Get-CimInstance Win32_Process -Filter "Name like 'claude%'" -ErrorAction SilentlyContinue |
    Where-Object { $_.ParentProcessId -eq $gen.Id } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
& $py @pyPre "$code\twai_diag.py" report --dir "$game" | Out-Null
$bericht = Join-Path $game "twai_fehlerbericht.txt"
if (Test-Path $bericht) { Start-Process notepad $bericht }
# copy of the session into the twai folder (after the error report so that it is included)
$kopiert = 0
foreach ($f in "twai_log.txt", "twai_errors.txt", "twai_general_log.txt", "twai_terrain_log.txt", "twai_overlay_log.txt", "twai_fehlerbericht.txt", "twai_plans_log.txt", "twai_probe_log.txt", "twai_naval_log.txt", "twai_prebattle.txt", "twai_state.txt", "twai_orders.txt", "twai_fight.txt", "twai_stadt_ziele.txt", "twai_record_log.txt", "twai_trace_log.txt", "twai_heights_log.txt") {
    $src = Join-Path $game $f
    if (Test-Path $src) {
        New-Item -ItemType Directory -Force $sitzung | Out-Null
        Copy-Item $src $sitzung -Force
        $kopiert++
    }
}
Write-Host "Finished. Error report: $bericht"
Write-Host "Session copy ($kopiert files): $sitzung"
