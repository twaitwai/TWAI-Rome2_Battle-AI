# TWAI

English: [README.md](README.md)

TWAI ist ein inoffizieller Mod für Total War: Rome II. Läuft mit Vanilla-Rome-II und mit Overhaul- und Einheiten-Mods: TWAI liest bei jedem Start die Einheitenwerte aus deinen aktiven Mods. Funktioniert mit laufenden Spielständen (keine neue Kampagne nötig). Gemacht für und getestet mit Divide et Impera (DeI). Eine Python-KI führt das KI-Heer in deinen Schlachten. Sie liest einmal pro Sekunde den Stand der Schlacht und gibt jeder Einheit Befehle. Optional macht Claude (über die Claude-Code-CLI) am Anfang den Schlachtplan und prüft ihn während der Schlacht.

> Inoffizielle Fan-Mod. Nicht verbunden mit Creative Assembly, SEGA oder dem DeI-Team. TWAI enthält keine Spieldateien und keine DeI-Dateien. Siehe [NOTICE.md](NOTICE.md).

## Voraussetzungen

- Windows
- Total War: Rome II auf Steam (mit oder ohne Mods; entwickelt und getestet mit Divide et Impera (DeI))
- Python 3.10 oder neuer (der Installer installiert es, wenn es fehlt, und fragt vorher)
- Optional, nur für Stufe 2 und 3: ein Claude-Abo und die Claude-Code-CLI

## Schnellstart

1. Lade die Release-ZIP herunter und entpacke sie. Rechtsklick auf die ZIP, "Eigenschaften", "Zulassen" anhaken, sonst warnt Windows bei jedem Knopf.
2. Doppelklick auf `1 Install TWAI.bat`. Es prüft Python (und bietet die Installation an, wenn es fehlt), sucht den Spielordner, kopiert das TWAI-Pack ins Spiel, baut einmal die Einheitendaten aus deinem installierten Spiel und deinen Mods (etwa 1 Minute) und bietet an, Claude Code zu installieren (antworte `n`, um ohne Claude zu spielen).
   Das TWAI-Pack gibt es auch im Steam Workshop: [TWAI im Workshop](https://steamcommunity.com/sharedfiles/filedetails/?id=3849355481). Es ist dasselbe Pack, das der Installer in den data-Ordner des Spiels kopiert; den Programmordner aus der ZIP braucht man in jedem Fall.
3. Doppelklick auf `2 Start TWAI.bat`. Rome II startet über Steam. Lass das CMD-Fenster mit TWAI offen.
4. Der Rome-II-Launcher öffnet automatisch (nicht selbst öffnen) und öffne den Mod-Manager. Hake `TWAI_Claude_Rome2` an (und DeI, wenn du DeI spielst). TWAI steht über DeI.
5. Lade deine Kampagne und kämpfe. Viel Spaß!

Zum Entfernen schließe Rome II und doppelklicke `3 Uninstall TWAI.bat`. Es zeigt, was TWAI auf deinen PC gebracht hat, und verschiebt es in den Papierkorb, wenn du mit `j` antwortest (Details: [ANLEITUNG.md](ANLEITUNG.md), "TWAI entfernen").

## Zwei Wege zu spielen

**Ohne Claude (Stufe 1).** Die Python-Engine führt das Heer allein. Das ist gratis und braucht kein Login. Fehlt Claude Code oder bist du nicht angemeldet, startet TWAI von selbst auf Stufe 1. Mehr: [docs/public/ohne_claude.md](docs/public/ohne_claude.md) (Englisch: [without_claude.md](docs/public/without_claude.md)).

**Mit Claude (Stufe 2 und 3).** Claude macht am Anfang einen Plan und wird in der Schlacht wieder gefragt. Die Engine gibt trotzdem jeden Befehl. Fällt Claude aus, spielt die Engine allein weiter. Mehr: [docs/public/mit_claude.md](docs/public/mit_claude.md) (Englisch: [with_claude.md](docs/public/with_claude.md)).

## So funktioniert es

```mermaid
flowchart LR
    G["Rome II Spiel"] --> L["Lua-Brücke im TWAI-Pack"]
    L -->|"jede Sekunde"| S["twai_state.txt"]
    S --> T["Python-Taktiker"]
    T --> O["twai_orders.txt"]
    O --> L
    L --> U["Einheiten"]
    C["Claude, Stufe 2 und 3"] -->|"Plan"| T
```

Die Lua-Brücke im Spiel schreibt einmal pro Sekunde den Stand der Schlacht in eine Datei und liest Befehle aus einer anderen. Der Python-Taktiker entscheidet jede Sekunde. Claude ist ein Seitenast: Er gibt Pläne, die Engine führt sie aus. Wie die Entscheidungen vom Feldherrn bis zur einzelnen Einheit laufen: [docs/public/entscheidungen.md](docs/public/entscheidungen.md).

## Schlachtarten

Feldschlachten, Belagerungen (Angriff und Verteidigung, Straßenkampf), Dorfschlachten, Fort-Schlachten, Fluss- und Brückenschlachten, Hinterhalte und Seeschlachten. Manches davon ist neu und wartet auf weitere Spieltests.

## Stand und Grenzen

- TWAI ist ein Hobbyprojekt in Entwicklung. Vieles ist neu und noch in Spieltests.
- Es führt das KI-Heer einer Kampagnenschlacht. Die Kampagnenkarte spielt es nicht.
- DeI ist nicht nötig. Die Einheitenwerte werden bei jedem Start aus deinen aktiven Mods gelesen, und TWAI baut fehlende Einheitendaten selbst aus den installierten Packs. Der Kampagnenstart über das TWAI-Pack ohne DeI ist neu und noch nicht im Spiel getestet.
- Stufe 2 und 3 verbrauchen dein Claude-Nutzungslimit.

## Ganze Anleitung

Einrichten, Spielen und Hilfe bei Problemen: [ANLEITUNG.md](ANLEITUNG.md) (Deutsch), [GUIDE.md](GUIDE.md) (Englisch).
