"""Per-match card pools. Never mutate the process-wide card registry."""
from __future__ import annotations

import ast
import hashlib
import json
import logging
import os
import re
from copy import copy
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from hearthstone.enums import CardType, GameTag

from .card_data import load_card_data
from .formats import CLASSIC, STANDARD, WILD, LABELS, timeline

# Cutoffs describe pool membership, not historical rules or balance patches.
ERAS = (
    ("classic", "经典", "Classic"),
    ("NAXX", "纳克萨玛斯", "Naxxramas"),
    ("GVG", "地精大战侏儒", "Goblins vs Gnomes"),
    ("BRM", "黑石山", "Blackrock Mountain"),
    ("TGT", "冠军的试炼", "The Grand Tournament"),
    ("LOE", "探险者协会", "League of Explorers"),
    ("OG", "上古之神", "Old Gods"),
    ("KARA", "卡拉赞", "Karazhan"),
    ("GANGS", "加基森", "Gadgetzan"),
    ("UNGORO", "安戈洛", "Un'Goro"),
    ("ICECROWN", "冰封王座", "Frozen Throne"),
    ("LOOTAPALOOZA", "狗头人与地下世界", "Kobolds & Catacombs"),
    ("GILNEAS", "女巫森林", "The Witchwood"),
    ("BOOMSDAY", "砰砰计划", "Boomsday"),
    ("BOOMSDAY_NOV", "砰砰计划 · 2018 年 11 月", "Boomsday · Nov 2018"),
    ("TROLL", "拉斯塔哈的大乱斗", "Rastakhan's Rumble"),
    ("DALARAN", "暗影崛起", "Rise of Shadows"),
    ("DALARAN_JUL", "暗影崛起 · 2019 年 7 月", "Rise of Shadows · Jul 2019"),
    ("ULDUM", "奥丹姆", "Uldum"),
    ("DRAGONS", "巨龙降临", "Descent of Dragons"),
    ("YEAR_OF_THE_DRAGON", "迦拉克隆的觉醒", "Galakrond's Awakening"),
    ("DRAGON_MAR", "迦拉克隆的觉醒 · 2020 年 3 月 26 日", "Galakrond’s Awakening · Mar 26, 2020"),
    ("BLACK_TEMPLE", "外域的灰烬", "Ashes of Outland"),
)
DEFAULT = "default"
POOL_FILE = Path(__file__).parent / "arena/data/wild_2016_09_02/pool.json"
STAT_TAGS = {"cost": GameTag.COST, "attack": GameTag.ATK, "health": GameTag.HEALTH,
             "durability": GameTag.DURABILITY}


@dataclass(frozen=True)
class Pool:
    names: tuple[str, str]
    ids: frozenset[str] | None = None
    stats: tuple = ()
    legacy: tuple = ()
    base: str | None = None
    exclusions: frozenset[str] = frozenset()


@lru_cache(maxsize=1)
def metadata():
    return load_card_data(locale="zhCN")[0]


@lru_cache(maxsize=1)
def variants():
    # Only use existing, explicitly registered test variants with a matching
    # collectible base. Helpers, tokens and enchantments are not choices.
    # Read literal stats without executing any scripts in the web catalog.
    fields = {tag.name: name for name, tag in STAT_TAGS.items()}
    result = {}
    for path in sorted((Path(__file__).parent / "cards/custom").glob("*.py")):
        for node in ast.parse(path.read_text(encoding="utf8")).body:
            if not isinstance(node, ast.ClassDef) or not any(
                isinstance(d, ast.Name) and d.id == "custom_card" for d in node.decorator_list
            ):
                continue
            base = node.name.removeprefix("VAN_").removeprefix("FIREPLACE_")
            if base != node.name and base in metadata() and metadata()[base].collectible:
                stats = {}
                for stmt in node.body:
                    if not isinstance(stmt, ast.Assign) or not isinstance(stmt.value, ast.Dict):
                        continue
                    if not any(isinstance(t, ast.Name) and t.id == "tags" for t in stmt.targets):
                        continue
                    for tag, val in zip(stmt.value.keys, stmt.value.values):
                        if (isinstance(tag, ast.Attribute) and tag.attr in fields
                                and isinstance(val, ast.Constant) and type(val.value) is int):
                            stats[fields[tag.attr]] = val.value
                result[base] = (node.name, stats)
    return result


def _legacy(value, pool):
    if not isinstance(value, list) or any(
        not isinstance(cid, str) or cid not in variants()
        or (pool is not None and cid not in pool) for cid in value
    ):
        raise ValueError("Invalid legacy card for this pool")
    return tuple(sorted(set(value)))


def _patch(path, pools):
    raw = json.loads(path.read_text(encoding="utf8"))
    if not isinstance(raw, dict) or set(raw) - {"name", "base", "include", "exclude", "stats", "legacy"}:
        raise ValueError("Invalid patch fields")
    name, base = raw.get("name"), raw.get("base")
    if not isinstance(name, str) or not name.strip() or len(name) > 60 or base not in {key for key, _, _ in ERAS}:
        raise ValueError("Provide a patch name and a built-in era")
    ids = set(pools[base].ids)
    for key in ("include", "exclude"):
        values = raw.get(key, [])
        if not isinstance(values, list) or any(
            not isinstance(cid, str) or cid not in metadata() or not metadata()[cid].collectible
            or cid.startswith("HERO_") for cid in values
        ):
            raise ValueError("Invalid card list")
        if key == "include":
            ids.update(values)
        else:
            ids.difference_update(values)
    if sum(metadata()[cid].max_count_in_deck for cid in ids
           if metadata()[cid].type != CardType.HERO and metadata()[cid].card_class.name == "NEUTRAL") < 30:
        raise ValueError("Not enough neutral cards to draft a deck")
    stats = raw.get("stats", {})
    if not isinstance(stats, dict):
        raise ValueError("Invalid stats")
    for cid, changes in stats.items():
        if cid not in ids or not isinstance(changes, dict) or not changes or any(
            k not in STAT_TAGS or type(n) is not int or not (0 if k in ("cost", "attack") else 1) <= n <= 999
            for k, n in changes.items()
        ):
            raise ValueError("Invalid stat override")
    return Pool((name, name), frozenset(ids),
                tuple((cid, tuple(sorted(v.items()))) for cid, v in sorted(stats.items())),
                _legacy(raw.get("legacy", []), ids), base, frozenset(raw.get("exclude", [])))


@lru_cache(maxsize=1)
def pools():
    result = {DEFAULT: Pool(("默认 · 通灵学园", "Default · Scholomance"))}
    # Retain classic cards later moved to the Hall of Fame by using the
    # repository's frozen early set assignments through Karazhan.
    early = json.loads(POOL_FILE.read_text(encoding="utf8"))["cards"]
    available = set()
    later = False
    for key, zh, en in ERAS:
        if key == "GANGS":
            later = True
        sets = {"BASIC", "EXPERT1"} if key == "classic" else {key}
        if key == "BLACK_TEMPLE":
            sets.add("DEMON_HUNTER_INITIATE")
        if later:
            available.update(cid for cid, c in metadata().items()
                             if c.collectible and c.card_set.name in sets)
        else:
            available.update(c["id"] for c in early if c["card_set"] in sets)
        result[key] = Pool((zh, en), frozenset(available))
    folder = Path(os.environ.get("TAVERNLAB_PATCH_DIR", "~/.config/tavernlab/patches")).expanduser()
    for path in sorted(folder.glob("*.json")):
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", path.stem):
            continue
        try:
            result["patch-" + path.stem] = _patch(path, result)
        except (ValueError, OSError, TypeError) as exc:
            logging.getLogger(__name__).warning("Skipping patch %s: %s", path, exc)
    return result


def _original_pool(key):
    if not isinstance(key, str) or key not in pools():
        raise ValueError("Unknown game version")
    return pools()[key]


@lru_cache(maxsize=1)
def _timeline():
    return timeline(ERAS, pools(), metadata())


def formats_for(key):
    base = _original_pool(key).base or key
    return (CLASSIC,) if _timeline()[base].standard is None else (WILD, STANDARD)


def pool_for(key, mode=None):
    raw = _original_pool(key)
    modes = formats_for(key)
    if mode is None:
        mode = modes[0]
    if mode not in modes:
        raise ValueError("Invalid format for this game version")
    env = _timeline()[raw.base or key]
    ids = env.standard if mode == STANDARD else env.wild
    if raw.base:
        # An include may extend a local Wild pool, never bypass rotation.
        if mode != STANDARD:
            ids = ids | raw.ids
        ids = ids - raw.exclusions
    elif key == DEFAULT and mode == WILD:
        return raw
    return replace(raw, ids=ids, legacy=tuple(cid for cid in raw.legacy if cid in ids))


@lru_cache(maxsize=128)
def _expansion_names(ids, lang):
    # CardDefs assigns some older cards to HOF. Use the release order, not
    # the XML set on individual cards, for the human-readable summary.
    ids = ids if ids is not None else _timeline()[DEFAULT].wild
    names = [("基础与经典", "Basic & Classic")[lang]]
    sets = {metadata()[cid].card_set.name for cid in ids}
    names.extend((zh, en)[lang] for key, zh, en in ERAS if key in sets and key != "classic")
    if "SCHOLOMANCE" in sets:
        names.append(("通灵学园", "Scholomance")[lang])
    return ("、" if not lang else ", ").join(names)


def options(locale):
    lang = int(locale == "enUS")
    result = []
    previous = {}
    for key in pools():
        modes = []
        for mode in formats_for(key):
            pool = pool_for(key, mode)
            ids = pool.ids or frozenset()
            prior = previous.get(mode, frozenset())
            modes.append({
                "id": mode, "label": LABELS[mode][lang], "legacy": list(pool.legacy),
                "added": sorted(ids - prior), "removed": sorted(prior - ids),
                "unlimited": pool.ids is None, "sets": _expansion_names(pool.ids, lang),
            })
            previous[mode] = ids
        pool = pool_for(key)
        result.append({
            "id": key, "label": pool.names[lang], "formats": modes,
            "stats": {cid: dict(values) for cid, values in pool.stats},
            "choices": [
                {"id": cid, "stats": variants()[cid][1],
                 "name": metadata()[cid].strings[GameTag.CARDNAME].get(locale) or cid}
                for cid in sorted(variants()) if pool.ids is None or cid in pool.ids
            ],
        })
    return result


def _digest(key, pool, old, mode=None):
    fields = [key, sorted(pool.ids or ()), pool.stats, old]
    if mode:
        fields.append(mode)
    signature = json.dumps(fields, separators=(",", ":"))
    return hashlib.sha256(signature.encode()).hexdigest()


def rules(value, *, replay=False):
    if value is None:
        return {}
    if not isinstance(value, dict) or set(value) - {"version", "legacy", "digest", "format"}:
        raise ValueError("Invalid deck rules")
    key = value.get("version", DEFAULT)
    if key == DEFAULT and value.get("legacy", []) == [] and not ({"digest", "format"} & value.keys()):
        return {}
    mode = value.get("format", formats_for(key)[0])
    if not isinstance(mode, str):
        raise ValueError("Invalid game format")
    pool = pool_for(key, mode)
    old = _legacy(value.get("legacy", list(pool.legacy)), pool.ids)
    digest = _digest(key, pool, old, mode)
    if "format" not in value and "digest" in value:
        # Old replays keep their exact card pool, RNG path and state shape.
        # Old saved decks upgrade on read, only after validating the old digest.
        if value["digest"] != _digest(key, _original_pool(key), old):
            raise ValueError("Game version changed. Review and save the deck again.")
        if replay:
            return {"version": key, "legacy": list(old), "digest": value["digest"]}
    elif value.get("digest", digest) != digest:
        raise ValueError("Game version changed. Review and save the deck again.")
    return {"version": key, "format": mode, "legacy": list(old), "digest": digest}


def bind(game, value, *, replay=False):
    config = rules(value, replay=replay)
    if not config:
        return
    key = config["version"]
    mode = config.get("format")
    pool = pool_for(key, mode) if mode else _original_pool(key)
    if pool.ids is not None:
        for player in game.players:
            if any(cid not in pool.ids for cid in player.starting_deck):
                raise ValueError("Deck contains a card outside its game version or format")
    game.deck_rules = config
    game.allowed_cards = pool.ids
    if mode:
        game.standard_cards = pool_for(key, STANDARD).ids if STANDARD in formats_for(key) else frozenset()
        # A few scripts explicitly ask for a rotated card. Even these effects
        # can only draw from sets already released at this checkpoint.
        game.released_cards = pool_for(key).ids
        for player in game.players:
            player.is_standard = mode == STANDARD


@lru_cache(maxsize=256)
def _variant_data(cid, old, stats):
    from .cards import db
    base = db[cid]
    result = copy(base)
    result.tags = dict(base.tags)
    if old:
        variant = db[variants()[cid][0]]
        result.scripts = variant.scripts
        result.requirements = variant.requirements
        result.choose_cards = variant.choose_cards
        result.entourage = variant.entourage
        result.tags.update(variant.tags)
        result.strings = dict(base.strings)
        result.strings[GameTag.CARDNAME] = {k: f"{v} (Old)" for k, v in base.strings[GameTag.CARDNAME].items()}
        result.strings[GameTag.CARDTEXT_INHAND] = {"enUS": "Legacy variant", "zhCN": "旧版效果"}
    for field, n in stats:
        result.tags[STAT_TAGS[field]] = n
    return result


@lru_cache(maxsize=128)
def _stats_for(key):
    return dict(pool_for(key).stats)


def filter_overrides(game):
    cfg = game.deck_rules
    changed = set(cfg["legacy"]).union(_stats_for(cfg["version"]))
    return {cid: version_data(game, cid) for cid in changed}


def version_data(game, cid):
    cfg = getattr(game, "deck_rules", None)
    if not cfg:
        return None
    old = cid in cfg["legacy"]
    stats = _stats_for(cfg["version"]).get(cid, ())
    return _variant_data(cid, old, stats) if old or stats else None
