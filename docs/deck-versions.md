[简体中文](deck-versions.zh_CN.md)

# Deck versions

Choose the version and format in the collection editor. Expand Available sets to inspect the pool. New decks start in Scholomance Standard. Save 30 legal cards and select the deck in the lobby. The AI or a random seat inherits its version, format and legacy choices. Two saved decks in a room must match on all three settings.

- Through League of Explorers the format is locked to Classic era.
- From Old Gods onward, Standard applies annual rotations and Hall of Fame changes. Wild includes all cards released up to the selected version. Standard decks can use legacy scripts for legal cards.
- Rotated cards stay in the editor marked in red. Save as a draft, replace the cards before playing, or switch back to a compatible format.
- Older decks use Classic era or Wild depending on release. Unversioned decks use the default full pool. Older replays keep their original pools.
- Ordinary random picks use the match pool. An effect that explicitly requests a rotated card can select only previously released cards outside that period's Standard pool. Arena is independent.

### Import and share decks

In Collection, select **Import deck** and paste one Hearthstone deckstring or a full list with a `###` title and `#` comments. Preview the cards and choose an era. Import opens a new editor and only **Save deck** writes to the collection. If clipboard access was granted earlier, **New** also checks for a code and asks before sending it to the local server. Manual paste remains available.

With 30 legal cards, select **Share deck**. **Copy code** gives you a standard deckstring without a year. **Copy full deck** includes the list, era, legacy choices and rules digest. Players using local patches need the same patch installed separately.

Single-hero decks from the nine original classes support up to 30 cards without sideboards. The preview lists missing DBF IDs and counts. Import the recognized cards as a draft or change eras to resolve rotated cards marked in red. The current official client may have different legality rules.

### Timeline

[Standard began in the Year of the Kraken](https://hearthstone.blizzard.com/en-us/news/19995505/a-new-way-to-play). Later rotations follow the announcements for the [Mammoth](https://hearthstone.blizzard.com/en-us/news/20475356/a-year-of-mammoth-proportions-2-16-2017), [Raven](https://hearthstone.blizzard.com/en-gb/news/21694420/update-11-0-april-10-enter-the-witchwood), [Dragon](https://hearthstone.blizzard.com/en-us/news/22912682) and [Phoenix](https://hearthstone.blizzard.com/en-us/news/23319441) years.

Expansion presets use launch pools. Separate checkpoints for [November 2018](https://hearthstone.blizzard.com/en-us/news/22483774), [July 2019](https://hearthstone.blizzard.com/en-us/news/23037180/hearthstone-update-july-1-preparing-for-saviors-of-uldum) and [March 26, 2020](https://hearthstone.blizzard.com/en-us/news/23357896) cover Basic, Classic and Hall of Fame changes. Presets share the current engine, heroes and default balance. They do not reproduce every time-limited event, staged release, balance patch or historical resolution order. Card images and printed descriptions can reflect the default card.

## Local patches

Save a JSON file such as `~/.config/tavernlab/patches/example.json` and restart the web service. Set `TAVERNLAB_PATCH_DIR` to use another directory. File stems must contain 1–48 ASCII letters, digits, underscores or hyphens. The following example demonstrates the format with arbitrary balance values.

```json
{
  "name": "Local test",
  "base": "NAXX",
  "include": [],
  "exclude": ["EX1_169"],
  "legacy": ["EX1_084"],
  "stats": {"EX1_084": {"cost": 7}}
}
```

Only name and base are required. See ERAS in [deck_versions.py](../fireplace/deck_versions.py) for base IDs. Include and exclude use existing collectible IDs, with exclusions applied last. Standard still enforces rotation and Hall of Fame restrictions from the base release. Keep enough neutral cards to draft a full deck. Legacy lists default choices from the editor, which players can change. Numeric overrides take precedence over the selected scripts' base stats. Cost and attack allow integers from 0 to 999, health and durability from 1 to 999.

An edited or missing profile can invalidate a deck. Choose the version again, check your cards and save. Keep old files under their original names for replays and use a new filename for each revision. Replays verify the pool and effective overrides as well as engine compatibility.
