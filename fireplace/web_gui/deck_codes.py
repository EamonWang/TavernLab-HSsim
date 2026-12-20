"""Translate Hearthstone deckstrings without changing saved decks or game state."""

from __future__ import annotations

import base64
from collections import Counter
from functools import lru_cache

from hearthstone.deckstrings import Deck
from hearthstone.enums import FormatType

from .. import deck_versions as versions
from ..arena.rules import HERO_IDS


FORMATS = {
    versions.CLASSIC: FormatType.FT_CLASSIC,
    versions.STANDARD: FormatType.FT_STANDARD,
    versions.WILD: FormatType.FT_WILD,
}


@lru_cache(maxsize=1)
def _dbf_index():
    return {card.dbf_id: cid for cid, card in versions.metadata().items() if card.dbf_id}


def _unpack(text, lang):
    invalid = ("套牌代码无效，请粘贴一份完整的代码或分享文本。",
               "Paste one complete deck code or shared deck list.")[lang]
    if not isinstance(text, str) or len(text) > 32768:
        raise ValueError(invalid)
    name, tags, codes = "", {}, []
    for line in text.lstrip("\ufeff").splitlines():
        line = line.strip()
        if not line:
            continue
        if not line.startswith("#"):
            codes.append(line)
        elif line.startswith("###") and not name:
            name = line[3:].strip()[:48]
        elif line.startswith("# TavernLab-"):
            key, sep, value = line.removeprefix("# TavernLab-").partition(":")
            if not sep or key in tags:
                raise ValueError(invalid)
            tags[key] = value.strip()
    if len(codes) != 1 or len(codes[0]) > 1024:
        raise ValueError(invalid)
    code = codes[0]
    code += "=" * (-len(code) % 4)
    try:
        raw = base64.b64decode(code, validate=True)
        deck = Deck.from_deckstring(code)
    except (ValueError, TypeError, EOFError, OverflowError) as exc:
        raise ValueError(invalid) from exc
    if deck.sideboards:
        raise ValueError(("暂不支持带备牌的套牌。", "Sideboards are not supported.")[lang])
    mode = next((key for key, value in FORMATS.items() if value == deck.format), None)
    if not mode:
        raise ValueError(("暂不支持此对战模式。", "Unsupported deck format.")[lang])
    # Bound counts before expanding them. Older deckstrings omit the final
    # no-sideboard byte. The library otherwise accepts arbitrary trailing data.
    if (len(deck.heroes) != 1 or not 0 < deck.heroes[0] <= 0xffffffff or not deck.cards
            or any(not 0 < cid <= 0xffffffff or not 1 <= n <= 2 for cid, n in deck.cards)
            or sum(n for _, n in deck.cards) > 30
            or len(dict(deck.cards)) != len(deck.cards)):
        raise ValueError(("仅支持单英雄、最多 30 张的构筑套牌。",
                          "Use a single-hero constructed deck with up to 30 cards.")[lang])
    size = len(base64.b64decode(deck.as_deckstring))
    if len(raw) != size - 1 and not (len(raw) == size and raw.endswith(b"\0")):
        raise ValueError(invalid)
    return deck, mode, name, tags


def _rules(mode, tags, card_ids, lang):
    key = tags.get("Version")
    if key == "SCHOLOMANCE":
        key = versions.DEFAULT
    if tags.get("Format", mode) != mode:
        raise ValueError(("分享文本与代码中的模式不一致。", "Conflicting deck formats.")[lang])
    # Prefer built-in presets. A local patch requires an explicit selection.
    candidates = []
    for era, pool in versions.pools().items():
        if mode not in versions.formats_for(era):
            continue
        allowed = versions.pool_for(era, mode).ids
        outside = sum(1 for cid in card_ids if allowed is not None and cid not in allowed)
        candidates.append((outside, era, bool(pool.base)))
    matches = [era for count, era, _ in candidates if not count]
    builtins = [item for item in candidates if not item[2]]
    fallback = min(builtins, key=lambda item: item[0])[1]
    rules = {"format": mode, "version": key or fallback}
    if "Legacy" in tags:
        rules["legacy"] = tags["Legacy"].split(",") if tags["Legacy"] else []
    if "Digest" in tags:
        rules["digest"] = tags["Digest"]
    try:
        return versions.rules(rules), matches, False
    except (KeyError, ValueError):
        # The other player may not have the same patch installed. Drop all
        # overrides together and require an explicit choice in the preview.
        return versions.rules({"format": mode, "version": fallback}), matches, True


def preview(service, text, locale):
    lang = int(locale == "enUS")
    deck, mode, name, tags = _unpack(text, lang)
    index = _dbf_index()
    hero = index.get(deck.heroes[0])
    if hero not in HERO_IDS and hero and hero.startswith("HERO_"):
        cls = versions.metadata()[hero].card_class
        hero = next((cid for cid, value in HERO_IDS.items() if cls == value), None)
    if hero not in HERO_IDS:
        raise ValueError(("此英雄尚未收录，仅支持九个经典职业。",
                          "Only heroes from the nine original classes are supported.")[lang])
    ids, missing = [], []
    for dbf, count in deck.cards:
        cid = index.get(dbf)
        if not cid:
            missing.append({"dbf_id": dbf, "count": count})
        else:
            ids.extend([cid] * count)
    # Allow rotated cards in a draft, while still enforcing class and copy limits.
    try:
        service._validate_cards(hero, ids, draft=True)
    except ValueError as exc:
        if lang:
            raise
        raise ValueError("卡牌职业、类型或携带数量不符合组牌规则：" + str(exc).split(": ")[-1]) from exc
    rules, matches, changed = _rules(mode, tags, ids, lang)
    return {
        "name": name, "hero_id": hero, "rules": rules, "card_ids": ids,
        "cards": [service._metadata(cid, locale) for cid in dict.fromkeys(ids)],
        "matches": [] if missing else matches, "missing": missing,
        "rules_unavailable": changed,
    }


def _line(value):
    return " ".join(str(value).splitlines()).strip()


def export(service, body, locale):
    lang = int(locale == "enUS")
    name = service._name(body.get("name"))
    rules = versions.rules(body.get("rules")) or versions.rules(
        {"version": versions.DEFAULT, "format": versions.WILD}
    )
    hero = body.get("hero_id")
    ids = service._validate_cards(hero, body.get("card_ids"), rules)
    if len(ids) != 30:
        raise ValueError(("请先补齐 30 张合法卡牌。", "Complete a legal 30-card deck first.")[lang])
    cards = versions.metadata()
    counts = Counter(ids)
    deck = Deck()
    deck.heroes = [cards[hero].dbf_id]
    deck.format = FORMATS[rules["format"]]
    deck.cards = [(cards[cid].dbf_id, n) for cid, n in counts.items()]
    code = deck.as_deckstring
    pool = versions.pool_for(rules["version"], rules["format"])
    lines = [
        f"### {_line(name)}",
        "# " + ("英雄：", "Hero: ")[lang] + _line(service._metadata(hero, locale)["name"]),
        "# " + ("版本：", "Version: ")[lang] + _line(pool.names[lang]),
        "# " + ("模式：", "Format: ")[lang] + versions.LABELS[rules["format"]][lang],
        f"# TavernLab-Version: {rules['version']}",
        f"# TavernLab-Format: {rules['format']}",
        f"# TavernLab-Legacy: {','.join(rules['legacy'])}",
        f"# TavernLab-Digest: {rules['digest']}",
        "#",
    ]
    overrides = {cid: dict(values) for cid, values in pool.stats}

    def cost(cid):
        legacy = versions.variants()[cid][1] if cid in rules["legacy"] else {}
        return overrides.get(cid, {}).get("cost", legacy.get("cost", cards[cid].cost))

    for cid in sorted(counts, key=lambda cid: (cost(cid), cid)):
        card = service._metadata(cid, locale)
        lines.append(f"# {counts[cid]}x ({cost(cid)}) {_line(card['name'])}")
    return {"code": code, "text": "\n".join([*lines, "#", code])}
