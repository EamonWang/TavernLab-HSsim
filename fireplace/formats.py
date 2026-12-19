"""Constructed rotation checkpoints for the bundled card data.

An expansion preset describes its release. Standalone checkpoints for changes
between expansions keep the preceding release playable. See docs/deck-versions.md.
"""
from __future__ import annotations

from dataclasses import dataclass

CLASSIC, STANDARD, WILD = "classic", "standard", "wild"
LABELS = {
    CLASSIC: ("经典环境", "Classic era"),
    STANDARD: ("标准模式", "Standard"),
    WILD: ("狂野模式", "Wild"),
}
# At each annual rotation, exclude expansions up to and including this set.
ROTATIONS = {
    "OG": "GVG",
    "UNGORO": "LOE",
    "GILNEAS": "GANGS",
    "DALARAN": "LOOTAPALOOZA",
    "BLACK_TEMPLE": "TROLL",
}
PROMOS = frozenset(("EX1_062", "EX1_112", "NEW1_016", "PRO_001"))
ODD_EVEN = frozenset(("GIL_130", "GIL_530", "GIL_692", "GIL_826", "GIL_837", "GIL_838"))
HALL_OF_FAME = {
    "OG": PROMOS,
    "UNGORO": {"EX1_016", "EX1_298", "EX1_284", "EX1_316", "CS2_031", "EX1_128"},
    "GILNEAS": {"EX1_050", "EX1_295", "EX1_620"},
    "DALARAN": ODD_EVEN | {"EX1_161", "EX1_310", "EX1_349"},
    "DALARAN_JUL": {"NEW1_004", "DS1_233"},
    "DRAGON_MAR": {
        "EX1_007", "EX1_048", "EX1_085", "EX1_105", "EX1_116",
        "CS2_235", "CS2_236", "EX1_350", "EX1_591", "EX1_624", "EX1_625",
    },
}
# Basic and Classic replacements have no expansion-specific set in CardDefs.
ADDITIONS = {
    "BOOMSDAY_NOV": {f"EX1_{n}" for n in range(179, 183)},
    "DALARAN_JUL": {f"EX1_{n}" for n in range(183, 193)},
    "DRAGON_MAR": {f"EX1_{n}" for n in range(193, 199)},
}


@dataclass(frozen=True)
class Environment:
    wild: frozenset[str]
    standard: frozenset[str] | None


def timeline(eras, pools, metadata):
    """Recover original set membership before applying each year's rotation."""
    original = pools["classic"].ids
    evergreen = set(original) | PROMOS
    expansions = set()
    retired = set()
    removed = set()
    previous = original
    result = {}
    for key, _, _ in eras:
        current = pools[key].ids
        expansions.update(current - previous)
        previous = current
        # The frozen 2016 file is an Arena pool. Constructed also includes
        # the cards it excluded (notably the C'Thun package).
        if key in ("OG", "KARA"):
            expansions.update(cid for cid, card in metadata.items()
                              if card.collectible and card.card_set.name == key)
        if key == "GILNEAS":
            expansions.update(ODD_EVEN)
        if key == "BLACK_TEMPLE":
            evergreen.update(cid for cid, card in metadata.items() if cid.startswith("BT_")
                             and card.collectible and card.card_set.name == "BASIC")
        evergreen.update(ADDITIONS.get(key, ()))
        removed.update(HALL_OF_FAME.get(key, ()))
        if key in ROTATIONS:
            retired = result[ROTATIONS[key]].wild - evergreen
        wild = frozenset(evergreen | expansions)
        result[key] = Environment(wild, wild - retired - removed if retired else None)

    # The default bundled release includes the Scholomance overlay.
    latest = result["BLACK_TEMPLE"]
    sch = {cid for cid, card in metadata.items()
           if card.collectible and card.card_set.name == "SCHOLOMANCE"}
    result["default"] = Environment(latest.wild | sch, latest.standard | sch)
    return result
