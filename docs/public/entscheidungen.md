# Wie TWAI entscheidet

English: [decisions.md](decisions.md)

TWAI entscheidet einmal pro Sekunde, von oben (die ganze Armee) nach unten bis zur einzelnen Einheit. Claude ist freiwillig: Ohne Claude macht der lokale Planer den Plan, und die Engine gibt jeden Befehl immer selbst.

```mermaid
flowchart TD
    subgraph CMD["Feldherr (Stab)"]
        P1["Plan beim Start und bei wichtigen Ereignissen<br/>Claude auf Stufe 2 und 3, sonst der lokale Planer"]
        P2["Haltung: Angriff, Halten oder Verzögern<br/>nach dem Kräfteverhältnis beider Armeen"]
        P3["Rollen: Linie 1, Linie 2, Phalanx-Block,<br/>Reserve, Hammer-Reiterei, Fernkampf, General"]
        P1 --> P2 --> P3
    end

    subgraph SEE["Lagebild"]
        S1["Einheiten, Gegner, Sicht, versteckte Schützen"]
        S2["Gelände und Höhen der Schlachtkarte"]
        S3["Moral, Ermüdung, Schlachtstand, Kampfzustand"]
    end

    subgraph ARMY["Armee"]
        A1["Phase: Aufstellen, Formieren, Halten, Vorrücken, Kampf, Verfolgen"]
        A2["Schlachtlinie: Mitte, Blickrichtung, Breite"]
        A3["Sonderfälle: zweite Front, Feindarmeen nacheinander,<br/>Hinterhalt, Fluss, Dorf, Fort, Belagerung, See"]
    end

    subgraph LINES["Verbände und Linien"]
        L1["Linie 1 und Phalanx-Block halten eine Wand"]
        L2["Linie 2 und Reserve lösen ab und schließen Lücken"]
        L3["Reiterei: Hammer, Flanken, Verfolgung"]
        L4["Fernkampf: Ziele, Plänklerlinie"]
        L5["Lagebrett und Leihbuch: wer hilft wo"]
    end

    subgraph UNIT["Einzelne Einheit"]
        U1["Ziel, Gegner und Weg"]
        U2["Rennen oder Gehen, Phalanx an oder aus"]
    end

    subgraph SAFE["Letzte Prüfungen vor jedem Befehl"]
        G1["Nie aus dem Nahkampf, außer abgelöst oder viel schneller"]
        G2["Piken halten auf den letzten Metern still"]
        G3["Nie den Rücken zu einem schnelleren Gegner"]
    end

    CMD --> ARMY
    SEE --> ARMY
    ARMY --> LINES --> UNIT --> SAFE
    SAFE -->|"Befehle"| GAME["Rome II über die Lua-Brücke"]
    GAME -->|"Schlachtstand jede Sekunde"| SEE
```

**Von oben nach unten:**
- **Feldherr:** setzt Plan, Haltung und die Rolle jeder Einheit. Mit Claude fragt er beim Start und wenn etwas Wichtiges passiert (Verstärkung, die Linie bricht, der General fällt). Ohne Claude macht der lokale Planer dasselbe.
- **Lagebild:** was TWAI weiß: Positionen, was es sehen kann, das Gelände, Moral und Ermüdung (aus dem Spielspeicher gelesen, wenn der Admin-Leser läuft, sonst geschätzt).
- **Armee:** die Phase der Schlacht und wo die Schlachtlinie steht und wohin sie schaut. Besondere Karten und Lagen haben eigene Bausteine.
- **Verbände und Linien:** jeder Verband handelt nach seiner Rolle. Lagebrett und Leihbuch entscheiden, welche Einheit einem anderen Verband helfen darf.
- **Einzelne Einheit:** ihr Ziel, ihr Weg, ihr Tempo und ihre Formation.
- **Letzte Prüfungen:** Reflexe der Einheit, die sie am Leben halten. Sie dürfen die Befehle von oben überstimmen.
