English version: GUIDE.md

# Anleitung: TWAI spielen und mit Claude Code weiterbauen

TWAI führt in Rome 2 die KI-Armee in der Schlacht. Läuft mit Vanilla-Rome-II und mit Overhaul- und Einheiten-Mods (die Einheitenwerte werden bei jedem Start aus deinen aktiven Mods gelesen), funktioniert mit laufenden Spielständen, gemacht für und getestet mit Divide et Impera (DeI). Python entscheidet jede Sekunde, Claude macht auf Stufe 2 und 3 den Plan. Diese Datei ist für den Besitzer dieses Repos und für jeden, der TWAI auf einem anderen PC spielen will.

## Teil 1: Sicherheitskopie

Git sichert nur den Code. Diese Dinge sind **nicht** in Git und brauchen eine eigene Kopie:
- das Pack `TWAI_Claude_Rome2.pack` im Ordner `data` des Spiels,
- deine Spielstände (`%APPDATA%\The Creative Assembly\Rome2\save_games`),
- die gebauten Einheiten-Daten in `TWAI_Rome2\twai_mod\data` (`twai_units_*.json`).

So machst du die Kopie (vor jedem größeren Update, vor einem neuen Pack, vor neuen Mods):
1. Rome 2 beenden.
2. Im Windows-Explorer den Ordner `TWAI_Rome2` und die Pack-Datei kopieren.
3. Auf einem anderen Laufwerk oder in `Dokumente` einfügen, mit Datum im Namen, zum Beispiel `twai_KOPIE_2026-11-18`.
4. Diese Kopie nicht mehr anfassen. Sie ist dein Notfallknopf.

## Teil 2: Einmal einrichten (neuer PC)

**Das brauchst du:**
- Total War: Rome II über Steam. DeI ist nicht nötig: TWAI liest die Einheitenwerte bei jedem Start aus deinen aktiven Mods und baut fehlende Einheitendaten selbst aus den installierten Packs. Entwickelt und getestet mit **Divide et Impera (DeI)**. Der Kampagnenstart über das TWAI-Pack ohne DeI ist neu und noch nicht im Spiel getestet.
- Python 3.10 oder neuer (kostenlos). Der Installer installiert es, wenn es fehlt (er fragt vorher).
- TWAI: die Release-ZIP. Die Pack-Datei `TWAI_Claude_Rome2.pack` ist darin, daneben das Bild `TWAI_Claude_Rome2.png` für den Mod-Manager.
- Nur für Stufe 2 und 3: Claude Code und ein bezahltes Claude-Abo (Pro oder Max). **Ohne Claude spielst du Stufe 1.** Das ist derselbe Download, du brauchst keine eigene Version.

> TWAI ist ein inoffizieller Mod, der mit Rome II mit oder ohne Mods läuft, auch mit DeI und DeI-Submods. Er liefert keine Dateien von DeI mit. Reihenfolge im Mod-Manager: TWAI über DeI.

**Schritte:**
1. **Rome 2 (und DeI, wenn du DeI spielst):** Rome 2 über Steam installieren. Wer DeI spielt, abonniert es im Steam Workshop. Das Spiel einmal starten und wieder beenden.
2. **Python (von Hand nur falls nötig):** Fehlt Python, fragt Schritt 5 "Jetzt installieren?" und installiert es mit winget für deinen Benutzer. Von Hand: Auf https://www.python.org/downloads/ Python 3 laden und starten. Unten den Haken bei "Add python.exe to PATH" setzen, dann "Install Now". Wer PowerShell mag: `winget install -e --id Python.Python.3.12`.
3. **TWAI auspacken:** Den Ordner `TWAI_Rome2` irgendwohin legen, zum Beispiel nach `Dokumente`. Kam er als ZIP aus dem Internet: vor dem Auspacken Rechtsklick auf die ZIP, "Eigenschaften", Haken bei "Zulassen", OK. Sonst warnt Windows bei jedem Knopf.
4. **Das Pack:** Es liegt in der Release-ZIP (`TWAI_Rome2\twai_mod\pack\`). Der Installer kopiert es ins Spiel. Nur wenn es dort fehlt, `TWAI_Claude_Rome2.pack` in diesen Ordner legen.
5. **Installer:** Doppelklick auf `1 Install TWAI.bat`. Er
   - prüft Python (fehlt es, fragt er "Jetzt installieren?" und installiert es mit winget, sonst sagt er dir, was zu tun ist),
   - installiert die Python-Pakete,
   - sucht den Spielordner (auch in anderen Steam-Bibliotheken) und schreibt ihn in `twai_mod\config.json`,
   - baut das Pack aus deinen eigenen Spieldateien (passend zu deiner Spielversion und deinen Kampagnen) und kopiert es in den Ordner `data` des Spiels. Ein anderes, älteres Pack ersetzt er unter demselben Namen (das alte wird als `TWAI_Claude_Rome2.pack.bak_<Datum>` gesichert, nur eine Sicherung). Läuft Rome II noch, meldet er es: Spiel schließen, Installer nochmal starten. Dazu das Bild `TWAI_Claude_Rome2.png`: dann zeigt der Mod-Manager das TWAI-Bild,
   - holt einmal die Kartendaten aus dem Spiel (ein paar Minuten, etwa 230 MB),
   - baut einmal die Einheitendaten aus deinem installierten Spiel und deinen Mods (etwa 1 Minute; TWAI liefert keine Werte aus dem Spiel oder aus DeI mit),
   - fragt, ob er Claude Code installieren soll. Ohne Claude: `n` tippen und Enter. Das ist kein Fehler,
   - gibt dem Ordner das TWAI-Logo und fragt nach einem Desktop-Symbol,
   - zeigt am Ende eine Liste: `OK` ist da, `MISSING` fehlt (mit Hinweis), `missing (optional)` darf fehlen.

   Zeigt Windows "Der Computer wurde durch Windows geschützt": "Weitere Informationen", dann "Trotzdem ausführen".
6. **Mod-Manager:** Rome 2 über Steam starten. Im Launcher den Mod-Manager öffnen und **TWAI_Claude_Rome2** anhaken (und **DeI**, wenn du DeI spielst).

   Reihenfolge: **TWAI_Claude_Rome2 über DeI** (TWAI steht in der Liste weiter oben).
7. **Claude Code (nur Stufe 2 und 3):** Der Installer fragt "Install Claude Code now?". Tippe `y` und Enter. Dann fragt er "Log in now?". Tippe wieder `y`. Ein Browserfenster geht auf, dort loggst du dich mit deinem Claude-Konto ein. Geht kein Browser auf, drück `c` und füg den Link im Browser ein. Am Ende stellt er Claude eine kurze Testfrage. Von Hand geht es auch: PowerShell öffnen, `irm https://claude.ai/install.ps1 | iex`, dann in einem neuen Fenster `claude auth login`. Claude kannst du auch später nachholen: einfach `1 Install TWAI.bat` noch einmal starten.

## Teil 3: Spielen

1. Doppelklick auf `2 Start TWAI.bat` im Ordner `TWAI_Rome2` (oder auf das TWAI-Symbol auf dem Desktop).
2. Das Fenster prüft, ob Claude Code da und eingeloggt ist. Das kostet nichts.
   - **Ohne Claude** (oder nicht eingeloggt): TWAI startet sofort auf Stufe 1 und sagt dir, wie du später Stufe 2 und 3 bekommst.
   - **Mit Claude:** Stufe wählen: `1` standard, `2` advisor (Berater), `3` strategist (Stratege). Enter wählt 3. Im Menü stehen die englischen Namen.
3. Es zeigt eine Prüfliste. Enter drücken.
   - Gibt es auf GitHub eine neuere TWAI-Version, fragt das Fenster vorher: `j` installiert sie, Enter lässt alles, wie es ist. Deine `config.json` bleibt, alte Dateien liegen danach in `_update_backup`. Danach `2 Start TWAI.bat` neu starten.
   - Ohne Internet wird die Prüfung einfach übersprungen.
   - Das TWAI-Pack wird auf deinem PC aus deinen eigenen Spieldateien gebaut (Installer und Startknopf). Bei jedem Start prüft das Fenster, ob es noch zu deinem Spiel passt: nach einem Spiel-Update (auch der Beta "Pantheon"), mit anderen Kampagnen-Packs oder nach einem TWAI-Update baut es das Pack neu und zeigt eine Zeile `PACK2: pack rebuilt ...`. Die Einheitendaten baut TWAI dann auch neu (etwa 1 Minute). Läuft Rome II dabei schon, schließ es und starte TWAI neu.
4. Frage nach der Anzeige: Enter heißt nein (im Vollbild sieht man sie sowieso nicht).
5. Rome 2 startet über Steam. Startest du Rome II über einen anderen Launcher, starte es dort wie immer: TWAI wartet bis zu 10 Minuten. Lade deine Kampagne und kämpfe. Lass das TWAI-Fenster offen und schließe es nicht von Hand.
6. Sobald Rome 2 läuft, kann Windows nach dem Admin-Recht für den Leser von Müdigkeit und Moral fragen (er liest sie aus dem Spielspeicher und ändert nichts). Die Frage kann hinter dem Spiel liegen: mit Alt+Tab nachsehen. "Ja" ist besser, "Nein" geht auch (dann schätzt TWAI Müdigkeit und Moral selbst).
7. Wenn du Rome 2 beendest, beendet TWAI alles selbst und schließt sein Fenster nach ein paar Sekunden.

**Die Stufen:**
- **1 standard:** nur Python, ohne Claude, kostet nichts.
- **2 advisor (Berater):** Claude plant die Schlacht am Anfang und prüft sie zwischendurch.
- **3 strategist (Stratege):** Claude plant und prüft öfter, mit einem stärkeren Modell. Das braucht mehr von deinem Abo.
- Antwortet Claude in der Schlacht nicht (Internet weg, Abo-Grenze, Anmeldung abgelaufen), führt TWAI nach zwei Fehlversuchen allein weiter wie auf Stufe 1. In der nächsten Schlacht versucht er es wieder.

**Mods an- und abschalten:** Das machst du wie immer im Mod-Manager. TWAI merkt beim Start selbst, welche Kampf-Mods aktiv sind (Einheiten, Waffen, Geschosse).
- Gibt es für die Kombination schon Einheiten-Daten, nimmt er sie.
- Ist ein Kampf-Mod neu oder hat er ein Update, liest TWAI ihn im Hintergrund aus und baut neue Daten (Name `auto_...`). Bis dahin spielt er mit den nächstpassenden Daten.
- Grafik-, Sound- und Kartenmods spielen keine Rolle.
- Von Hand geht es weiter mit `twai_dev\tools\twai_packdump.bat` und danach `twai_dev\tools\twai_units_build.bat <NAME>`.

**Was TWAI auf deinem PC schreibt:**
- Im Spielordner: Dateien, die mit `twai_` beginnen (`twai_state.txt`, `twai_orders.txt`, `twai_log.txt`, `twai_general_log.txt`, `twai_errors.txt`, `twai_error_report.txt` und andere). Darüber reden Spiel und TWAI. Kann das Spiel dort nicht schreiben, nimmt es `C:\Users\Public`.
- Im Ordner `TWAI_Rome2`: Kartendaten und Einheiten-Daten in `twai_mod\data`, eine Kopie jeder Sitzung in `twai_dev\sessions`, alte Logs in `twai_dev\archive\twai_alt`.
- Das Pack in `<Spiel>\data`, das Symbol `TWAI` auf dem Desktop (wenn du ja gesagt hast).
- Deine Spielstände fasst TWAI nicht an.

## Teil 4: Mit Claude Code weiterbauen

1. PowerShell öffnen und in den Ordner wechseln (mit Anführungszeichen, wegen der Leerzeichen):
   `cd "C:\Program Files (x86)\Steam\steamapps\common\Total War Rome II\TWAI_Rome2"` (liegt dein Ordner woanders, nimm dessen Pfad)
2. `claude` eingeben. Claude liest dann `CLAUDE.md` mit den Projektregeln. Du musst nichts erklären.
3. Claude fragt vor Befehlen und Dateiänderungen "Erlauben?". Lies kurz, was es tun will. Bei Unklarem schreib: "Erkläre mir das in einfachen Worten, bevor ich erlaube."
4. Neues Paket: zum Beispiel `Mach Paket H1. Die Beschreibung steht in twai_dev/docs/STAND.md.`
5. Für jedes Paket ein neues Gespräch mit `/clear`. Das spart Token.
6. Altes Gespräch weiterführen: `claude --continue` (das letzte) oder `claude --resume` (Liste zum Auswählen).
7. Am Ende schreibt Claude den Nachtrag und macht einen Commit.

## Teil 5: Wenn etwas schiefgeht

**Beim Einrichten und Starten:**
- **"Python 3.10 oder neuer fehlt"** oder beim Tippen von `python` geht der Microsoft Store auf: Python wie in Teil 2 Schritt 2 installieren (Haken bei "Add python.exe to PATH"). Danach ein neues Fenster öffnen.
- **"Der Computer wurde durch Windows geschützt":** "Weitere Informationen", dann "Trotzdem ausführen". Oder vor dem Auspacken die ZIP freigeben (Teil 2 Schritt 3).
- **"Game folder not found":** In `TWAI_Rome2\twai_mod\config.json` den Spielordner eintragen, mit doppelten Backslashes, zum Beispiel `{"game_dir": "D:\\SteamLibrary\\steamapps\\common\\Total War Rome II"}`. Dann `1 Install TWAI.bat` noch einmal starten.
- **Das Pack fehlt im Mod-Manager:** Prüfe, ob `TWAI_Claude_Rome2.pack` im Ordner `data` des Spiels liegt. Launcher neu starten.
- **In der Schlacht passiert nichts:** Ist TWAI (und DeI, wenn du DeI spielst) im Mod-Manager angehakt? Ist das Fenster von `2 Start TWAI.bat` noch offen? Nach der ersten Schlacht muss die Prüfliste bei "Campaign script loaded" und "Bridge 4 loaded" OK zeigen.
- **Stufe 2 und 3 werden nicht angeboten:** Claude Code fehlt oder ist nicht eingeloggt. Doppelklick auf `1 Install TWAI.bat`: Er installiert Claude Code und hilft beim Einloggen.
- **Auf Stufe 2 oder 3 antwortet Claude nicht mehr:** Die Anmeldung hält einige Wochen. Doppelklick auf `1 Install TWAI.bat`: Er prüft die Anmeldung und hilft beim neuen Einloggen. Bis dahin führt TWAI allein weiter.
- **"Zugriff verweigert" beim Schreiben** (der Ordner liegt in `Program Files (x86)`): PowerShell einmal mit Rechtsklick "Als Administrator ausführen" starten.

**Meldungen im Spiel oder Log (E101, E602, E603 ...):** In `twai_general_log.txt` im Spielordner steht der Grund. Die Liste aller Codes ist in `twai_mod\code\twai_diag.py`.
- E101: Claude Code nicht gefunden. TWAI spielt Stufe 1.
- E107: Claude hat zweimal nicht geantwortet. TWAI führt diese Schlacht allein weiter.
- E602: Für die aktiven Kampf-Mods gab es keine passenden Einheiten-Daten. TWAI baut sie meist selbst (siehe Teil 3).
- E603: Der automatische Bau ging schief. Der Grund steht in `twai_mod\data\twai_autobuild_log.txt`. TWAI spielt mit den nächstpassenden Daten weiter.
- E604: Die Einheiten-Datei für die aktiven Mods fehlte oder war kaputt. TWAI spielt mit den letzten guten Daten weiter und baut sie im Hintergrund neu.

**Beim Weiterbauen mit Claude Code:**
- **Etwas wurde falsch geändert:** Schreib Claude "Mach die letzte Änderung rückgängig". Dank Git geht das. Im Notfall gibt es die Kopie aus Teil 1.
- **Das Spiel läuft plötzlich anders:** Nicht selbst basteln. Schreib Claude "Vergleiche mit dem letzten guten Commit und finde die Ursache."
- **Ein Modul macht Ärger:** Jedes Modul hat einen Schalter (`..._ON = True`). Claude kann ihn auf `False` setzen, dann ist das Verhalten aus.
- **Das Pack soll geändert werden:** Das macht nur der Besitzer, mit RPFM oder `twai_dev\tests\testtools\pack_replace.py`. Claude fragt vorher.
- **Claude Code hängt:** `Esc` stoppt es. Dann `/clear` und die Aufgabe neu stellen.

**TWAI entfernen:**

Mit dem Knopf (am einfachsten):
1. Schließe Rome 2. Solange das Spiel läuft, macht der Knopf nichts.
2. Doppelklick auf `3 Uninstall TWAI.bat` im Ordner `TWAI_Rome2`.
3. Lies die Liste. Sie zeigt alles, was TWAI auf deinen PC gebracht hat: das Pack und das Bild im Ordner `data` des Spiels, die `twai_`-Dateien im Spielordner, das Desktop-Symbol `TWAI` und den Ordner `TWAI_Rome2`. Liegen in diesem Ordner auch fremde Dateien, bleibt er stehen: dann löschst du die TWAI-Dateien darin von Hand.
4. Antworte `j`. Alles kommt in den Papierkorb. Von dort kannst du es zurückholen, bis du ihn leerst.
5. Hast du TWAI im Steam Workshop abonniert, kündige das Abo dort. Sonst behält Steam seine Kopie.
6. Python, Claude Code, deine Spielstände und das Spiel bleiben.

Ohne den Knopf (von Hand):
1. Im Mod-Manager `TWAI_Claude_Rome2` abhaken.
2. Im Ordner `data` des Spiels die Dateien `TWAI_Claude_Rome2.pack` und `TWAI_Claude_Rome2.png` löschen.
3. Im Spielordner die Dateien löschen, die mit `twai_` beginnen (nur diese).
4. Den Ordner `TWAI_Rome2` und das Desktop-Symbol `TWAI` löschen.
5. Python und Claude Code darfst du behalten. Python entfernst du in den Windows-Einstellungen unter "Apps". Für Claude Code steht der Weg auf https://code.claude.com/docs/en/setup.

## Teil 6: Kleines Wörterbuch

- **Terminal / PowerShell:** Fenster, in dem du Befehle als Text eingibst.
- **`cd`:** Du sagst dem Terminal, in welchem Ordner es arbeiten soll.
- **Git:** Programm, das jeden Stand deiner Dateien speichert.
- **Repo:** Ein Ordner, den Git beobachtet.
- **Commit:** Ein Speicherpunkt mit Beschreibung. Zu jedem kann man zurück.
- **Push:** Commits zu GitHub hochladen.
- **`.gitignore`:** Liste von Dateien, die Git nicht speichern soll (zum Beispiel riesige Logs).
- **Schalter:** Eine Zeile im Code wie `AUTOBUILD_ON = True`. Damit schaltet man ein Modul an oder aus.
- **Slash-Befehl:** Befehl im Claude-Chat, der mit `/` beginnt, zum Beispiel `/model` oder `/clear`.

## Was in diesem Ordner liegt

- `CLAUDE.md`: Projektregeln für Claude Code.
- `ANLEITUNG.md`: diese Datei.
- `GUIDE.md`: die englische Fassung dieser Anleitung.
- `1 Install TWAI.bat`, `2 Start TWAI.bat` und `3 Uninstall TWAI.bat`: die drei Knöpfe. Zum Spielen brauchst du nur die ersten zwei. Der dritte entfernt TWAI wieder.
- `twai_mod\`: alles, was die Knöpfe zum Spielen brauchen (`code\`, `data\`, `start\` mit den Skripten hinter den Knöpfen und dem Logo, `config.json`, `pack\`).
- `twai_dev\`: alles zum Entwickeln (`tests\`, `tools\`, `docs\`, `sessions\` mit den Logs der Spieltests, `archive\` mit altem Code).
- `twai_dev\docs\STAND.md`: Stand der Arbeit, Schalter, offene Pakete.
- `twai_dev\docs\Einstieg_kurz.md`: technischer Kurzeinstieg (State-Dict, Befehlsformat, Hooks, Tests).
