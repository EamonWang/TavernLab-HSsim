"""Rotation boundaries and the saved-deck to match contract."""
import pytest

from fireplace import deck_versions as versions
from fireplace.action_log import ActionLog
from fireplace.agent_api import Action
from fireplace.controller import GameSession, decision_player
from fireplace.dsl.random_picker import RandomMinion
from fireplace.exceptions import GameOver
from fireplace.formats import HALL_OF_FAME, STANDARD, WILD
from fireplace.replay import ReplayError, replay_action_log
from fireplace.web_gui.decks import DeckService, DeckStore
from fireplace.web_gui.factory import build_saved_deck_game
from fireplace.web_gui.rooms import _build_deck_game


def pool(key, mode=STANDARD):
    return versions.pool_for(key, mode).ids


@pytest.mark.parametrize("before,after,card", [
    ("GANGS", "UNGORO", "EX1_298"),
    ("LOOTAPALOOZA", "GILNEAS", "EX1_295"),
    ("TROLL", "DALARAN", "GIL_826"),
    ("DALARAN", "DALARAN_JUL", "NEW1_004"),
    ("YEAR_OF_THE_DRAGON", "DRAGON_MAR", "EX1_116"),
])
def test_hall_of_fame(before, after, card):
    moved = HALL_OF_FAME[after]
    assert card in moved
    assert moved <= pool(before)
    assert moved.isdisjoint(pool(after))
    assert moved <= pool(after, WILD)


def test_classic_and_rotations():
    assert versions.formats_for("NAXX") == ("classic",)
    for mode in ("wild", "standard", "custom"):
        with pytest.raises(ValueError):
            versions.rules({"version": "LOE", "format": mode})
    assert "FP1_001" in pool("GANGS", WILD) - pool("GANGS")
    assert "OG_280" in pool("OG")
    assert "KAR_013" in pool("KARA")
    assert "EX1_179" in pool("BOOMSDAY_NOV") - pool("BOOMSDAY")
    assert "EX1_191" in pool("DALARAN_JUL") - pool("DALARAN")
    assert "EX1_193" in pool("DRAGON_MAR") - pool("YEAR_OF_THE_DRAGON")
    assert "GIL_826" in pool("GILNEAS")
    assert "GIL_826" not in pool("LOOTAPALOOZA", WILD)
    for key, rotated, retained in [
        ("OG", "NAXX", "BRM"), ("UNGORO", "BRM", "OG"),
        ("GILNEAS", "OG", "UNGORO"), ("DALARAN", "UNGORO", "GILNEAS"),
        ("BLACK_TEMPLE", "GILNEAS", "DALARAN"), ("default", "BOOMSDAY", "SCHOLOMANCE"),
    ]:
        sets = {versions.metadata()[cid].card_set.name for cid in pool(key)}
        assert rotated not in sets and retained in sets
    with pytest.raises(ValueError):
        versions.rules({"version": "GILNEAS", "format": STANDARD, "legacy": ["EX1_620"]})


def make_spec(mode):
    ids = sorted(cid for cid in pool("GANGS") if versions.metadata()[cid].card_class.name == "NEUTRAL")
    return dict(hero_id="HERO_01", card_ids=ids[:29] + ["EX1_084"],
                rules={"version": "GANGS", "format": mode, "legacy": ["EX1_084"]})


def test_catalog_draft_and_activation(tmp_path):
    service = DeckService(store=DeckStore(tmp_path / "decks.json"))
    assert service.catalog.list_cards(version="GANGS", game_format=STANDARD)["total"] == len(pool("GANGS"))
    spec = make_spec(STANDARD)
    spec["card_ids"][0] = "FP1_001"
    payload = dict(spec, name="Draft")
    with pytest.raises(ValueError, match="outside"):
        service.save(payload)
    deck = service.save(dict(payload, draft=True))["decks"][0]
    assert deck["card_ids"] == spec["card_ids"]
    assert not deck["valid"] and not deck["complete"]
    with pytest.raises(ValueError, match="outside"):
        service.get_complete(deck["id"])
    payload["rules"]["format"] = WILD
    updated = service.save(dict(payload, id=deck["id"], revision=deck["revision"]))["decks"][0]
    assert updated["complete"] and updated["format_label"] == "狂野模式"
    assert service.get_complete(deck["id"])["rules"]["format"] == WILD
    with pytest.raises(ValueError, match="versions"):
        _build_deck_game(2, ("A", "B"), (make_spec(WILD), make_spec(STANDARD)))


@pytest.mark.parametrize("mode", [STANDARD, WILD])
def test_autodraft_generation_and_replay(mode):
    spec = make_spec(mode)
    game, human, ai = build_saved_deck_game(seed=34, nickname="A", opponent_name="B", **spec)
    assert len(ai.starting_deck) == 30 and set(ai.starting_deck) <= pool("GANGS", mode)
    log = ActionLog(game)
    session = GameSession(game, {}, action_log=log)
    session.start()
    assert game.is_standard == (mode == STANDARD)
    assert all(player.is_standard == game.is_standard for player in game.players)
    assert set(RandomMinion().find_cards(human.hero)) <= pool("GANGS", mode)
    rotated = set(RandomMinion(is_standard=False).find_cards(human.hero))
    assert "FP1_001" in rotated and rotated <= pool("GANGS", WILD) - pool("GANGS")
    with pytest.raises(GameOver):
        session.execute(decision_player(game), Action(type="CONCEDE"))
    data = log.to_dict()
    assert replay_action_log(data).is_standard == game.is_standard
    # Creating a card mutates SETASIDE, so inspect only after the replay.
    assert human.card("EX1_298").is_standard
    assert not human.card("FP1_001").is_standard
    data["replay"]["deck_rules"]["format"] = WILD if mode == STANDARD else STANDARD
    with pytest.raises(ReplayError):
        replay_action_log(data)


def test_old_deck_upgrade_does_not_change_replay():
    raw = versions.pools()["GILNEAS"]
    old = {"version": "GILNEAS", "legacy": [],
           "digest": versions._digest("GILNEAS", raw, ())}
    assert versions.rules(old)["format"] == WILD
    assert versions.rules(old, replay=True) == old
    assert "GIL_826" not in raw.ids and "GIL_826" in pool("GILNEAS", WILD)
