"""A version is a property of one saved deck, then of both seats in a match."""
import json
import pytest

from fireplace import cards, deck_versions as versions
from fireplace.action_log import ActionLog
from fireplace.agent_api import Action
from fireplace.controller import GameSession, decision_player
from fireplace.dsl.random_picker import RandomMinion
from fireplace.exceptions import GameOver
from fireplace.replay import replay_action_log, ReplayError
from fireplace.web_gui.decks import DeckService, DeckStore
from fireplace.web_gui.factory import build_saved_deck_game
from fireplace.web_gui.rooms import _build_deck_game


@pytest.fixture
def service(tmp_path):
    return DeckService(store=DeckStore(tmp_path / "decks.json"))


def example(service):
    ids = sorted(versions.pool_for("NAXX").ids)
    legal = [cid for cid in ids if versions.metadata()[cid].card_class.name == "NEUTRAL"]
    return {"name": "One", "hero_id": "HERO_01", "card_ids": legal[:29] + ["EX1_084"],
            "rules": {"version": "NAXX", "legacy": ["EX1_084"]}}


def test_versions_and_deck_validation(service):
    payload = example(service)
    saved = service.save(payload)
    spec = service.get_complete(saved["saved_id"])
    assert spec["rules"]["version"] == "NAXX"
    assert spec["rules"]["legacy"] == ["EX1_084"]
    assert saved["decks"][0]["version_label"] == "纳克萨玛斯"
    allowed = versions.pool_for("NAXX").ids
    assert service.catalog.list_cards(version="NAXX")["total"] == len(allowed)
    later = next(iter(versions.pool_for("GVG").ids - allowed))
    with pytest.raises(ValueError, match="outside"):
        service.save(dict(payload, card_ids=[later]))
    with pytest.raises(ValueError):
        service.save(dict(payload, rules={"version":"missing"}))
    with pytest.raises(ValueError):
        service.save(dict(payload, rules={"version":"NAXX","legacy":[later]}))
    with pytest.raises(ValueError):
        versions.rules({**spec["rules"], "digest":"changed"})


def test_both_seats_generation_and_replay(service):
    spec = service.get_complete(service.save(example(service))["saved_id"])
    for seed in range(12):
        game, human, ai = build_saved_deck_game(seed=seed, nickname="A", opponent_name="B", **spec)
        assert len(ai.starting_deck) == 30
        assert set(ai.starting_deck + human.starting_deck) <= versions.pool_for("NAXX").ids
    log = ActionLog(game)
    session = GameSession(game, {}, action_log=log)
    session.start()
    assert set(RandomMinion().find_cards(human.hero)) <= game.allowed_cards
    for player in game.players:
        assert versions.version_data(player.game,"EX1_084").scripts is cards.db["FIREPLACE_EX1_084"].scripts
    assert cards.db["EX1_084"].scripts is not cards.db["FIREPLACE_EX1_084"].scripts
    with pytest.raises(GameOver):
        session.execute(decision_player(game), Action(type="CONCEDE"))
    recorded = log.to_dict()
    assert replay_action_log(recorded).deck_rules == game.deck_rules
    recorded["replay"]["deck_rules"]["digest"] = "changed"
    with pytest.raises(ReplayError):
        replay_action_log(recorded)


def test_rooms_and_no_cross_game_leak(service):
    spec = service.get_complete(service.save(example(service))["saved_id"])
    other = {**spec, "rules": {}}
    game, human, opponent = _build_deck_game(4, ("A", "B"), (spec, None))
    assert set(opponent.starting_deck) <= game.allowed_cards
    with pytest.raises(ValueError, match="versions"):
        _build_deck_game(4, ("A", "B"), (spec, other))
    regular = build_saved_deck_game(seed=4, nickname="A", opponent_name="B", **other)[0]
    assert versions.version_data(regular,"EX1_084") is None
    assert versions.version_data(game,"EX1_084") is not None


def test_local_patch(tmp_path):
    path = tmp_path / "balance.json"
    path.write_text(json.dumps({"base":"NAXX", "name":"Balance", "stats":{"EX1_084":{"cost": 7}},
                                "exclude":["EX1_169"], "legacy":["EX1_084"]}))
    patch = versions._patch(path, versions.pools())
    assert "EX1_169" not in patch.ids and patch.legacy == ("EX1_084",)
    assert dict(dict(patch.stats)["EX1_084"]) == {"cost":7}
    path.write_text(json.dumps({"base":"NAXX","name":"Bad","stats":{"EX1_084":{"cost": -1}}}))
    with pytest.raises(ValueError):
        versions._patch(path, versions.pools())


def test_legacy_client_and_unavailable_version(service):
    payload = example(service)
    saved = service.save(payload)["decks"][0]
    del payload["rules"]
    payload.update(id=saved["id"], revision=saved["revision"])
    edited = service.save(payload)["decks"][0]
    assert edited["rules"] == saved["rules"]
    record = service.store.get(saved["id"])
    record["rules"]["digest"] = "changed"
    record["revision"] += 1
    service.store.put(record, expected_revision=edited["revision"])
    stale = service.list()["decks"][0]
    assert not stale["complete"] and not stale["valid"]
    assert stale["version_label"] == "版本不可用"
    with pytest.raises(ValueError, match="version changed"):
        service.get_complete(saved["id"])


def test_patch_costs_and_legacy_apply_to_each_player(service, tmp_path, monkeypatch):
    path = tmp_path / "local.json"
    path.write_text(json.dumps({
        "base": "NAXX", "name": "Local", "stats": {"EX1_084": {"cost": 7}},
        "legacy": ["EX1_005"],
    }))
    monkeypatch.setitem(versions.pools(), "patch-local", versions._patch(path, versions.pools()))
    payload = dict(example(service), rules={"version": "patch-local"})
    items = service.catalog.list_cards(version="patch-local", query="EX1_084")["items"]
    assert items[0]["cost"] == 7 and items[0]["base_stats"]["cost"] == 3
    spec = service.get_complete(service.save(payload)["saved_id"])
    game, human, ai = build_saved_deck_game(seed=4, nickname="A", opponent_name="B", **spec)
    game.start()
    for player in (human, ai):
        assert player.card("EX1_084").cost == 7
        assert player.card("EX1_005").cost == 3
        assert "EX1_084" in RandomMinion(cost=7).find_cards(player.hero)
        assert "EX1_084" not in RandomMinion(cost=3).find_cards(player.hero)
    assert cards.db["EX1_084"].cost == 3
    assert versions.variants()["EX1_005"][1]["cost"] == 3


def test_saved_deck_starts_versioned_match(service):
    from fireplace.web_gui.server import WebGameManager
    deck = service.save(example(service))["decks"][0]
    app = WebGameManager(seed=12, deck_store=service.store)
    state = app.start_match({"nickname": "Tester", "locale": "zhCN", "deck_id": deck["id"]})
    assert state["mode"] == "match"
    human = app.active.human
    assert human.game.deck_rules == deck["rules"]
    for player in human.game.players:
        assert len(player.starting_deck) == 30
        assert all(card.id in human.game.allowed_cards for card in player.starting_deck)
