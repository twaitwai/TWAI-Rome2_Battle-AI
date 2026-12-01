# Ohne Claude (Stufe 1)

English: [without_claude.md](without_claude.md) | Zurück: [README](../../README_de.md)

Stufe 1 ist die Python-Engine allein. Sie braucht kein Claude, kein Login und kein Internet. Sie ist auch der Notnagel, wenn Claude fehlt oder ausfällt. Jede Regel läuft auch ohne Claude.

## So entscheidet der Taktiker

Einmal pro Sekunde liest der Taktiker den Stand der Schlacht und berechnet neue Befehle für jede Einheit.

```mermaid
flowchart TD
    A["Stand lesen"] --> B["Bekannte Feinde"]
    B --> C["Schlachtart"]
    C --> D["Gruppen und Rollen"]
    D --> E{"Kräfteverhältnis prüfen"}
    E -->|"gut"| F["Angreifen"]
    E -->|"gleich"| G["Halten"]
    E -->|"schlecht"| H["Rückzug"]
    F --> I["Befehle"]
    G --> I
    H --> I
```

- Bekannte Feinde: nur das, was ein Spieler sehen könnte. Versteckte Schützen und der letzte gesehene Ort eines verlorenen Feindes werden extra behandelt.
- Die Engine hält den Plan zwischen den Sekunden stabil. Einheiten im Nahkampf verlassen ihn nicht, außer sie werden abgelöst oder sind viel schneller (kein Weglaufen aus dem Kampf).

## Die Kernregel

Das Kräfteverhältnis der Einheiten, die wirklich teilnehmen, entscheidet jeden Angriff, Ausfall oder Schirm. TWAI macht nie einen riskanten Zug bei schlechtem Verhältnis. Beispiele im Code: Die Starthaltung einer Feldschlacht folgt dem Verhältnis (über 1,0 rückt das Heer vor, bei 1,0 oder darunter hält es), ein Verteidiger kann zum Angriff wechseln, wenn das Verhältnis kippt, und Ausfälle der Reiter aus einem Fort richten sich nach dem Reiterverhältnis.

## Rollen der Einheiten

Die Rolle kommt aus den Einheitendaten deiner Mod-Mischung, nicht aus festen Zahlen im Code.

| Rolle | Was die Engine damit macht |
|---|---|
| Speere und Piken | Halten die Linie, binden den Feind, nutzen die Phalanx, wenn der Kampf es braucht |
| Schwere Infanterie | Kämpft in der Linie, löst müde oder unterlegene Einheiten ab |
| Fernkämpfer | Schießen hinter der Linie, werden von eigenem Fußvolk gedeckt, laufen nicht in den Nahkampf |
| Schockreiter | Treffen Flanke und Rücken, reiten dann heraus und greifen neu an |
| Nahkampfreiter | Bleiben im Nahkampf |
| Fernkampfreiter | Plänkeln und halten ihre Reichweite |
| General | Führt, kann einen schwachen Feind von hinten treffen, meidet Pikenreichweite |
| Elefanten und Streitwagen | Kämpfen im Nahkampf und dienen als Hammer |

## Schlachtarten

- Feldschlachten, Angriff und Verteidigung, auch als Hinterhalt.
- Belagerungen: Angriff und Verteidigung, Straßenkampf, Rammen, Leitern, Türme und Tore.
- Dorfschlachten (Siedlung ohne Mauer).
- Fort-Schlachten (Lagerpalisade, Ausfälle nach dem Kräfteverhältnis).
- Fluss- und Brückenschlachten (Übergänge aus den Geländedaten).
- Seeschlachten: Schiffe rammen, Bogenschützen-Schiffe schießen Feuerpfeile, außer bei Regen.

Mehrere davon sind neu und warten auf Spieltests.

## Gelände

In einer Kampagnen-Feldschlacht hängt TWAI die eigene Höhenkarte des Spiels an. Der Standardplan nutzt hohes Gelände und lehnt eine Flanke an Wald, Klippe oder Wasser. Der Angreifer kann einen guten Hügel auf dem Weg nehmen, wenn er rechtzeitig dort ist, und umgeht steiles Gelände.

## Was es nicht tut

- Es spielt die Kampagnenkarte nicht.
- Es liest keine Gedanken: Es sieht nur, was das Spiel einem Spieler zeigt.
- Es macht keine Pläne, die mehr Geländeurteil brauchen als seine Geländedaten hergeben. Hier kann Claude auf Stufe 2 und 3 etwas dazugeben.
- Manche Lagen haben nur einfache Regeln, ein Plan auf Stufe 1 kann deshalb schlicht sein.

## Schlachtbeginn

```mermaid
flowchart TD
    S["Schlacht beginnt"] --> K{"Schlachtart"}
    K -->|"Feld"| F["Feld-Aufstellung"]
    K -->|"Belagerung"| G["Belagerungs-Aufstellung"]
    K -->|"Dorf"| V["Dorf-Lücken"]
    K -->|"Fort"| R["Fort-Karte zuordnen"]
    K -->|"See"| N["Flottenstart"]
    F --> P["Standardplan"]
    G --> P
    V --> P
    R --> P
    N --> P
```
