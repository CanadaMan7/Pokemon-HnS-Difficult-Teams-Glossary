# Pokémon Heart & Soul: Difficult Teams — Trainer Glossary

A visual, searchable guide to every enemy team in the **Difficult Teams** subhack of the Pokémon Heart & Soul ROM hack. Each team is shown next to what it was in vanilla Heart & Soul.

### ➜ [Open the guide](https://canadaman7.github.io/Pokemon-HnS-Difficult-Teams-Glossary/)

## What's in the guide

- **Every changed trainer team**, in the rough order you'll meet them (sorted by the highest level on each team and grouped into level ranges).
- **Full details for every Pokémon:** party icon, level, types, held item, ability, nature, IVs, EVs and moves.
- **The original Heart & Soul team** for each trainer, with the same details, under the "Show original teams" toggle.
- **Battle type labels:** every card is marked as a **First battle**, **Rematch** or **Post-Sinjoh Ruins** battle. Rematch and post-Sinjoh teams that Difficult Teams left unchanged are included too, tagged "Unchanged from HnS".
- **Teams that depend on your game** are grouped into one card with tabs:
  - Silver's team for each starter he can take.
  - Chuck, Jasmine and Pryce's teams depending on which order you beat their gyms in.
  - Will's two teams on Route 39, depending on your badge count.
- **Search and filters:** search by trainer, location, Pokémon, item or move. Filter by bosses only, battle type, or changed teams only.

Values shown in grey italics were left unset in the game data, so the game's defaults apply. For example, IVs that aren't set default to 31.

## Keeping it up to date

The guide is a single self-contained file, `index.html`. To rebuild it when a new Difficult Teams version comes out:

1. Double-click **`update_guide.bat`**.
2. It checks the [Difficult Teams releases page](https://github.com/luigipeachbowser-ai/pokemonHnS-Difficult-Teams-2.0/releases) for the latest version. If `index.html` was already built from that version, it stops there.
3. If there's a newer version, it rebuilds `index.html` from that release's data. It compares against the vanilla Heart & Soul version that release is based on.
4. Open `index.html` to check it, then commit and push to update the GitHub Pages site. The script never commits or pushes anything itself.

**Options** (run from a command prompt in this folder):

| Command | What it does |
|---|---|
| `update_guide.bat --force` | Rebuild even if the latest version was already built |
| `update_guide.bat --tag v2.0.6-1` | Build a specific release instead of the latest |

**Requirements:**
- [Python 3.8+](https://www.python.org/downloads/)
- [Git](https://git-scm.com/download/win)
- The Pillow package. The `.bat` offers to install Pillow for you if it's missing.

The first run downloads the Difficult Teams repository history into `tools/.cache/`, which can take a few minutes. Later runs only fetch what's new. `tools/.cache/` is git-ignored.

### Files

| File | Purpose |
|---|---|
| `index.html` | The guide (served by GitHub Pages) |
| `update_guide.bat` | Double-click updater |
| `tools/update_guide.py` | Rebuilds the guide from release data |
| `tools/template.html` | Page layout, styles and interactivity |
| `tools/last_build.json` | Records which release `index.html` was built from |

## How the data is gathered

- **Difficult Teams teams:** the `trainers_hns.party` file attached to each [Difficult Teams release](https://github.com/luigipeachbowser-ai/pokemonHnS-Difficult-Teams-2.0/releases).
- **Vanilla Heart & Soul teams:** the same file from the upstream Heart & Soul commit most recently merged into that release.
- **Locations, rematch rules and post-Sinjoh teams:** read from the game's map scripts and phone rematch table.
- **Types and party icons:** from the game's own species data and graphics.

## Credits

- **Difficult Teams** by [luigipeachbowser-ai](https://github.com/luigipeachbowser-ai/pokemonHnS-Difficult-Teams-2.0).
- **Pokémon Heart & Soul** by the Heart & Soul development team ([documentation and Pokédex](https://pokemonhns-development.github.io/pokehns-expansion-documentation/pokedex.html)).

This is an unofficial fan-made guide. Pokémon and all related names and images are © Nintendo / Creatures Inc. / GAME FREAK inc.
