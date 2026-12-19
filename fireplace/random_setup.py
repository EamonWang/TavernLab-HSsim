"""Random class and deck selection used by match construction entry points."""

from __future__ import annotations

import random

from hearthstone.enums import CardClass, CardType


def random_draft(card_class: CardClass, exclude=[], include=[], game=None):
    """Return a deck of 30 random cards for the ``card_class``."""

    from . import cards
    from .deck import Deck

    deck = list(include)
    collection = []

    allowed = getattr(game, "allowed_cards", None)
    for card in cards.db.keys():
        if allowed is not None and card not in allowed:
            continue
        if card in exclude:
            continue
        cls = cards.db[card]
        if not cls.collectible:
            continue
        if cls.type == CardType.HERO:
            # Heroes are collectible...
            continue
        classes = set(cls.classes)
        if len(classes) > 1:
            classes.discard(CardClass.NEUTRAL)
        if card_class not in classes and CardClass.NEUTRAL not in classes:
            continue
        collection.append(cls)

    if allowed is not None and any(cid not in allowed for cid in deck):
        raise ValueError("Included card outside selected version")
    if allowed is not None and sum(
        max(0, c.max_count_in_deck - deck.count(c.id)) for c in collection
    ) < Deck.MAX_CARDS - len(deck):
        raise ValueError("Not enough legal cards for this version")
    while len(deck) < Deck.MAX_CARDS:
        if game:
            card = game.random.choice(collection)
        else:
            card = random.choice(collection)
        if deck.count(card.id) < card.max_count_in_deck:
            deck.append(card.id)

    return deck


def random_class(game=None):
    if game:
        return CardClass(game.random.randint(2, 10))
    return CardClass(random.randint(2, 10))


__all__ = ["random_class", "random_draft"]
