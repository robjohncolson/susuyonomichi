# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Susuyomichi (煤夜道) is a perfume formulation project containing lab tools and formula documentation for creating an animalic leather chypre/aromatic fougère fragrance.

## Files

| File | Description |
|------|-------------|
| `pipette_tracker.html` | Single-file web app for tracking pipette tip locations in two 96-well boxes |
| `susuyomichi_current.tex` | LaTeX formula document with ingredients by category |
| `src/tip-tracker.js` | Testable core logic for tip management |
| `src/pong-game.js` | Testable core logic for Pong game |
| `docs/STATE_MACHINES.md` | State machine documentation for all components |

## Development

### Pipette Tracker
No build step. Open `pipette_tracker.html` directly in a browser. Data persists via localStorage.

**Two Storage Boxes:**
- **10µL box**: Rows A-H, Columns 1-12 (coord format: `A1`, `H12`)
- **100µL box**: Columns A-L, Rows 1-8 (coord format: `A1`, `L8`)

The same coordinate (e.g., `D8`) can exist in both boxes since they're separate physical storage.

**Pong Mini-game**: Reward system for cataloging tips. Every 5 tips added earns 1 game token. Click "Play Pong!" to play against a challenging AI (first to 5 wins). Uses W/S or Arrow keys.

### Running Tests
```bash
npm install
npm test              # Run all tests
npm run test:watch    # Watch mode
```

### Formula Document
Compile with any LaTeX distribution:
```bash
pdflatex susuyomichi_current.tex
```
Requires packages: array, booktabs, longtable, geometry, xcolor, fancyhdr.

## Architecture

### Coordinate System
The grid is 8 rows × 12 columns physically, but labeled differently per box:

```
10µL:  Row (A-H) + Column (1-12)  → "D8" means row D, column 8
100µL: Column (A-L) + Row (1-8)   → "D8" means column D, row 8
```

Both map to the same physical grid positions; the app transposes 100µL entries when rendering.

### State Persistence (localStorage)
- `pipetteTips` - Array of tip objects
- `pongTokens` - Current game token count
- `tipsAddedCount` - Lifetime tips added (for token calculation)

### Key Functions
- `addTip()` - Validates, checks for duplicates within same box, saves, awards tokens
- `deleteTip(coord, tipSize)` - Removes tip from specific box
- `renderGrid()` - Draws 8×12 grid, looks up tips by both conventions
- `updateCoordLabels()` - Swaps Row/Column labels when tip size changes

### Pong Game Phases
1. **countdown** - 3-2-1-GO display
2. **playing** - Active game loop with physics
3. **finished** - Result display, token consumed, auto-close

See `docs/STATE_MACHINES.md` for detailed state transition diagrams.

## Testing

Test files in `tests/`:
- `tip-tracker.test.js` - Coordinate parsing, tip CRUD, token system
- `pong-game.test.js` - Physics, collision detection, game flow

Run specific test:
```bash
npx vitest run tests/tip-tracker.test.js
```

<!-- gitnexus:start -->
# GitNexus — Code Intelligence

This project is indexed by GitNexus as **susuyonomichi** (143 symbols, 168 relationships, 0 execution flows). Use the GitNexus MCP tools to understand code, assess impact, and navigate safely.

> If any GitNexus tool warns the index is stale, run `npx gitnexus analyze` in terminal first.

## Always Do

- **MUST run impact analysis before editing any symbol.** Before modifying a function, class, or method, run `gitnexus_impact({target: "symbolName", direction: "upstream"})` and report the blast radius (direct callers, affected processes, risk level) to the user.
- **MUST run `gitnexus_detect_changes()` before committing** to verify your changes only affect expected symbols and execution flows.
- **MUST warn the user** if impact analysis returns HIGH or CRITICAL risk before proceeding with edits.
- When exploring unfamiliar code, use `gitnexus_query({query: "concept"})` to find execution flows instead of grepping. It returns process-grouped results ranked by relevance.
- When you need full context on a specific symbol — callers, callees, which execution flows it participates in — use `gitnexus_context({name: "symbolName"})`.

## Never Do

- NEVER edit a function, class, or method without first running `gitnexus_impact` on it.
- NEVER ignore HIGH or CRITICAL risk warnings from impact analysis.
- NEVER rename symbols with find-and-replace — use `gitnexus_rename` which understands the call graph.
- NEVER commit changes without running `gitnexus_detect_changes()` to check affected scope.

## Resources

| Resource | Use for |
|----------|---------|
| `gitnexus://repo/susuyonomichi/context` | Codebase overview, check index freshness |
| `gitnexus://repo/susuyonomichi/clusters` | All functional areas |
| `gitnexus://repo/susuyonomichi/processes` | All execution flows |
| `gitnexus://repo/susuyonomichi/process/{name}` | Step-by-step execution trace |

## CLI

| Task | Read this skill file |
|------|---------------------|
| Understand architecture / "How does X work?" | `.claude/skills/gitnexus/gitnexus-exploring/SKILL.md` |
| Blast radius / "What breaks if I change X?" | `.claude/skills/gitnexus/gitnexus-impact-analysis/SKILL.md` |
| Trace bugs / "Why is X failing?" | `.claude/skills/gitnexus/gitnexus-debugging/SKILL.md` |
| Rename / extract / split / refactor | `.claude/skills/gitnexus/gitnexus-refactoring/SKILL.md` |
| Tools, resources, schema reference | `.claude/skills/gitnexus/gitnexus-guide/SKILL.md` |
| Index, status, clean, wiki CLI commands | `.claude/skills/gitnexus/gitnexus-cli/SKILL.md` |

<!-- gitnexus:end -->
