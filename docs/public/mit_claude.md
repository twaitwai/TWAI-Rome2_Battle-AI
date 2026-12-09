# Mit Claude (Stufe 2 und 3)

English: [with_claude.md](with_claude.md) | Zurück: [README](../../README_de.md)

Auf Stufe 2 und 3 fragt TWAI Claude nach einem Plan. Die Engine von [Stufe 1](ohne_claude.md) bleibt für jeden Befehl zuständig.

## Was Claude dazugibt

- **Startplan.** Am Anfang schickt TWAI Claude eine Lagebeschreibung. Claude antwortet mit einem Plan: Welche eigene Einheit kämpft gegen welche feindliche, wer begleitet den General, welche Feinde zuerst, wo die Linie steht und welche Haltung gilt. Die Engine nimmt das als Werte in ihre eigenen Entscheidungen.
- **Prüfungen in der Schlacht.** Claude wird bei wichtigen Anlässen wieder gefragt (Verstärkung, durchbrochene Linie, General fällt oder zieht ab, Feind im Rücken, festgefahrene Phase), sonst höchstens alle paar Minuten.
- **Stufe 2 (advisor)** nutzt das Modell Sonnet mit mittlerem Aufwand und weniger Prüfungen.
- **Stufe 3 (strategist)** nutzt das Modell Opus mit hohem Aufwand und prüft öfter. Das verbraucht mehr von deinem Abo.

## Was bei der Engine bleibt

- Die Befehle jeder Sekunde kommen vom Python-Taktiker, nie direkt von Claude.
- Claude verbessert nur den Standard. Der Standardplan ist immer zuerst da, und die Engine läuft auch ohne Claude.
- Die Sicherheitsregeln bleiben an: kein Verlassen eines Nahkampfs ohne Ablösung, kein riskanter Zug bei schlechtem Kräfteverhältnis, Rückzug nur nach den Regeln der Engine.

## Was an Claude geschickt wird

Eine Textzusammenfassung der Schlacht: Einheitentypen und Stärken aus den Einheitendaten, Stellung beider Linien, die Gegenüberstellung, Fähigkeiten und Eigenschaften der Feldherren, der Geländehinweis und der Standardplan der Engine. Es sind nur Schlachtdaten. TWAI fügt keine Kontodaten und keine persönlichen Daten deines PCs hinzu.

## Kosten

TWAI ruft die Claude-Code-CLI auf deinem PC auf (`claude -p`). Das nutzt dein eigenes Claude-Abo und dessen Nutzungslimits. Es gibt keinen extra Dienst und keinen Schlüssel, den du weitergeben musst. Stufe 3 braucht mehr als Stufe 2. Der Startknopf prüft das Login ohne Anfrage, das kostet nichts.

## Wenn Claude ausfällt

Antwortet Claude nicht (kein Internet, Limit erreicht, Login abgelaufen), versucht TWAI es ein zweites Mal. Nach zwei Fehlern spielt es in dieser Schlacht allein weiter wie Stufe 1 und versucht es in der nächsten Schlacht wieder. Die Einheiten gehen nie zurück an die Spiel-KI.

## Ablauf

```mermaid
sequenceDiagram
    participant P as Python-Engine
    participant C as Claude
    P->>C: Lagebeschreibung zum Schlachtbeginn
    C-->>P: Startplan
    Note over P: Engine gibt jede Sekunde Befehle
    P->>C: Prüfung, Stufe 2 seltener, Stufe 3 öfter
    C-->>P: Neuer Plan
    P-xC: Claude fällt zweimal aus
    Note over P: Verhalten wie Stufe 1 geht weiter
```

## Startmenü

```mermaid
flowchart TD
    B["Startknopf"] --> Q{"Claude installiert und angemeldet?"}
    Q -->|"nein"| L1["Sofort Stufe 1"]
    Q -->|"ja"| M["Menü 1, 2 oder 3"]
    M -->|"Enter"| L3["Stufe 3"]
    M --> L2["Stufe 2"]
    M --> L1b["Stufe 1"]
```
