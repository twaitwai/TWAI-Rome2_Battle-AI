# With Claude (levels 2 and 3)

Deutsch: [mit_claude.md](mit_claude.md) | Back: [README](../../README.md)

On levels 2 and 3 TWAI asks Claude for a plan. The engine of [level 1](without_claude.md) stays in charge of every order.

## What Claude adds

- **Start plan.** At the start TWAI sends Claude a briefing. Claude answers with a plan: which of our units fights which enemy unit, who escorts the general, which enemies to focus, where the line stands and what the posture is. The engine uses these as values in its own decisions.
- **Reviews during the battle.** Claude is asked again on important occasions (reinforcements, a broken line, the general falls or withdraws, an enemy in the rear, a stalled phase) and otherwise at most every few minutes.
- **Level 2 (advisor)** uses the Sonnet model with medium effort and fewer reviews.
- **Level 3 (strategist)** uses the Opus model with high effort and checks more often. It uses more of your plan.

## What stays with the engine

- Every second's orders come from the Python tactician, never from Claude directly.
- Claude only improves on the default. The default plan is always there first, and the engine works without Claude.
- Safety rules stay on: no leaving a melee without relief, no risky move with a bad power ratio, withdraw only as the engine rules allow.

## What is sent to Claude

A text summary of the battle: unit types and strengths from the unit data, positions of both lines, the matchup table, the commanders' skills and traits, the terrain advice, and the engine's default plan. It is battle data only. TWAI adds no account data and no personal data of your PC.

## Cost

TWAI calls the Claude Code CLI on your PC (`claude -p`). It uses your own Claude subscription and its usage limits. There is no extra service and no key to hand over. Level 3 uses more than level 2. The start button checks the login without sending a prompt, so it costs nothing.

## Fallback

If Claude does not answer (no internet, usage limit, login expired), TWAI tries a second time. After two failures it plays on alone like level 1 for that battle and tries again in the next battle. The units never go back to the game AI.

## Sequence

```mermaid
sequenceDiagram
    participant P as Python engine
    participant C as Claude
    P->>C: Briefing at battle start
    C-->>P: Start plan
    Note over P: Engine gives orders every second
    P->>C: Review request, level 2 fewer, level 3 more
    C-->>P: Updated plan
    P-xC: Claude fails twice
    Note over P: Level 1 behaviour continues
```

## Start menu

```mermaid
flowchart TD
    B["Start button"] --> Q{"Claude installed and logged in?"}
    Q -->|"no"| L1["Level 1 at once"]
    Q -->|"yes"| M["Menu 1, 2 or 3"]
    M -->|"Enter"| L3["Level 3"]
    M --> L2["Level 2"]
    M --> L1b["Level 1"]
```
