# How TWAI decides

Deutsch: [entscheidungen.md](entscheidungen.md)

TWAI decides once a second, from the top (the whole army) down to the single unit. Claude is optional: without Claude the local planner makes the plan, and the engine always gives every order itself.

```mermaid
flowchart TD
    subgraph CMD["Commander (the general's staff)"]
        P1["Plan at the start and on important events<br/>Claude on levels 2 and 3, else the local planner"]
        P2["Posture: attack, hold or delay<br/>by the power ratio of both armies"]
        P3["Roles: line 1, line 2, phalanx block,<br/>reserve, hammer cavalry, missiles, general"]
        P1 --> P2 --> P3
    end

    subgraph SEE["Situation picture"]
        S1["Units, enemies, visibility, hidden shooters"]
        S2["Terrain and heights of the battle map"]
        S3["Morale, fatigue, battle state, combat state"]
    end

    subgraph ARMY["Army level"]
        A1["Phase: deploy, form, hold, advance, engage, pursue"]
        A2["Battle line: centre, facing, width"]
        A3["Special cases: second front, enemy armies one after another,<br/>ambush, river, village, fort, siege, sea"]
    end

    subgraph LINES["Formations and lines"]
        L1["Line 1 and phalanx block hold one wall"]
        L2["Line 2 and reserve relieve and plug gaps"]
        L3["Cavalry: hammer, flanks, pursuit"]
        L4["Missiles: targets, skirmish line"]
        L5["Board and loan book: who helps where"]
    end

    subgraph UNIT["Single unit"]
        U1["Target, pair and path"]
        U2["Run or walk, phalanx on or off"]
    end

    subgraph SAFE["Last checks before an order goes out"]
        G1["Never leave a melee unless relieved or much faster"]
        G2["Pikes keep their brace in the last metres"]
        G3["No back turned to a faster enemy"]
    end

    CMD --> ARMY
    SEE --> ARMY
    ARMY --> LINES --> UNIT --> SAFE
    SAFE -->|"orders"| GAME["Rome II through the Lua bridge"]
    GAME -->|"battle state every second"| SEE
```

**From top to bottom:**
- **Commander:** sets the plan, the posture and every unit's role. With Claude it asks at the start and when something important happens (reinforcements, the line breaks, the general falls). Without Claude the local planner does the same.
- **Situation picture:** what TWAI knows: positions, what it can see, the terrain, morale and fatigue (read from the game memory when the admin reader runs, else estimated).
- **Army level:** the phase of the battle and where the battle line stands and faces. Special maps and situations have their own builders.
- **Formations and lines:** each formation acts on its role. The board and the loan book decide which unit may help another formation.
- **Single unit:** its target, its way, its pace and its formation.
- **Last checks:** unit reflexes that keep units alive. They may overrule the orders above.
