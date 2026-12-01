# Without Claude (level 1)

Deutsch: [ohne_claude.md](ohne_claude.md) | Back: [README](../../README.md)

Level 1 is the Python engine alone. It needs no Claude, no login and no internet. It is also the fallback when Claude is missing or fails. Every rule works without Claude.

## How the tactician decides

Once a second the tactician reads the battle state and works out new orders for every unit.

```mermaid
flowchart TD
    A["Read state"] --> B["Known enemies"]
    B --> C["Battle kind"]
    C --> D["Groups and roles"]
    D --> E{"Power ratio check"}
    E -->|"good"| F["Attack"]
    E -->|"even"| G["Hold"]
    E -->|"bad"| H["Withdraw"]
    F --> I["Orders"]
    G --> I
    H --> I
```

- Known enemies: only what a player could see. Hidden shooters and the last seen spot of a lost enemy are handled separately.
- The engine keeps the plan stable between ticks. Units in melee do not leave it unless relieved or much faster (no running away from a fight).

## The core rule

The power ratio of the units that really take part decides every attack, sortie or screen. TWAI never makes a risky move with a bad ratio. Examples in the code: the start posture of a field battle follows the ratio (over 1.0 the army advances, 1.0 or under it holds), a defender may turn to attack when the ratio turns, and fort sorties by riders are judged by the rider ratio.

## Unit roles

The role of a unit comes from the unit data of your mod set, not from fixed numbers in the code.

| Role | What the engine does with it |
|---|---|
| Spears and pikes | Hold the line, pin the enemy, use the phalanx formation when the fight needs it |
| Heavy foot | Fight in the line, relieve tired or losing units |
| Missiles | Shoot from behind the line, are covered by own foot, do not walk into melee |
| Shock cavalry | Hits flanks and rear, then rides out and charges again |
| Melee cavalry | Stays in the melee |
| Missile cavalry | Skirmishes and keeps its range |
| General | Leads, can strike a weak enemy from the rear, avoids pike reach |
| Elephants and chariots | Fight in melee and are used as a hammer |

## Battle kinds

- Field battles, attack and defence, with an ambush variant.
- Sieges: attack and defence, street fights, rams, ladders, towers and gates.
- Village battles (settlement without walls).
- Fort battles (encampment palisade, sorties by the power ratio).
- River and bridge battles (crossings from the terrain data).
- Sea battles: ships ram, archer ships shoot fire arrows unless it rains.

Several of these are new and wait for game tests.

## Terrain

On a campaign field battle TWAI attaches the game's own battle height map. The default plan uses high ground and anchors a flank on forest, cliff or water. The attacker may take a good hill on its way if it gets there in time, and walks round steep ground.

## What it does not do

- It does not play the campaign map.
- It does not read minds: it sees only what the game shows a player.
- It makes no plan that needs map judgement beyond its terrain data. That is where Claude can add something on levels 2 and 3.
- Some situations have only simple rules, so a level 1 plan can be plain.

## Battle start

```mermaid
flowchart TD
    S["Battle starts"] --> K{"Battle kind"}
    K -->|"field"| F["Field deployment"]
    K -->|"siege"| G["Siege deployment"]
    K -->|"village"| V["Village gaps"]
    K -->|"fort"| R["Fort tile match"]
    K -->|"naval"| N["Fleet start"]
    F --> P["Default plan"]
    G --> P
    V --> P
    R --> P
    N --> P
```
