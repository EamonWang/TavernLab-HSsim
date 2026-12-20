"""Deck code exchange uses account authentication but never writes during preview."""

import base64
from collections import Counter

import pytest
from hearthstone.deckstrings import Deck
from hearthstone.enums import FormatType

from fireplace import deck_versions as versions
from fireplace.web_gui.decks import DeckService, DeckStore
from test_web_gui_accounts_http import Browser, account_server


CODE = "AAECAf0EAt++A+C+Aw7HuAPJuAPzuwP0uwP3uwP4uwPWvgPXvgPYvgPZvgPcvgPdvgPevgOzxAMAAA=="


@pytest.fixture
def service(tmp_path):
    return DeckService(store=DeckStore(tmp_path / "decks.json"))


def preview(service, code):
    return service.deck_code({"text": code}, importing=True)


def test_plain_and_full_roundtrip(service):
    deck = preview(service, CODE)
    assert deck["hero_id"] == "HERO_08" and len(deck["card_ids"]) == 30
    assert set(deck["matches"]) == {"BLACK_TEMPLE", "default"}
    assert deck["rules"]["format"] == "standard"
    assert not service.store.path.exists()
    deck["name"] = "我的法师"
    deck["rules"] = {"version": "BLACK_TEMPLE", "format": "standard"}
    share = service.deck_code(deck, importing=False)
    assert share["code"] == CODE
    assert "### 我的法师" in share["text"] and "# 2x" in share["text"]
    imported = preview(service, share["text"].replace("\n", "\r\n"))
    assert imported["name"] == deck["name"]
    assert imported["rules"] == versions.rules(deck["rules"])
    assert not imported["rules_unavailable"]
    assert Counter(imported["card_ids"]) == Counter(deck["card_ids"])
    assert service.get_complete(service.save(imported)["saved_id"])["rules"] == imported["rules"]
    # Older clients omit the empty sideboard byte.
    old = base64.b64encode(base64.b64decode(CODE)[:-1]).decode()
    assert preview(service, old)["card_ids"] == deck["card_ids"]


@pytest.mark.parametrize("version, mode, encoded", [
    ("NAXX", "classic", FormatType.FT_CLASSIC),
    ("default", "wild", FormatType.FT_WILD),
])
def test_legacy_and_version_roundtrip(service, version, mode, encoded):
    cards = versions.metadata()
    pool = versions.pool_for("NAXX").ids
    ids = sorted(cid for cid in pool if cards[cid].card_class.name == "NEUTRAL")[:30]
    body = dict(name="Old", hero_id="HERO_01", card_ids=ids, locale="enUS",
                rules={"version": version, "format": mode, "legacy": ["EX1_084"]})
    result = service.deck_code(body, importing=False)
    assert Deck.from_deckstring(result["code"]).format == encoded
    assert preview(service, result["text"])["rules"] == versions.rules(body["rules"])
    stale = result["text"].replace("TavernLab-Digest: ", "TavernLab-Digest: bad")
    assert preview(service, stale)["rules_unavailable"]
    assert preview(service, result["code"])["rules"]["legacy"] == []


@pytest.mark.parametrize("text", ["", None, "# just comments", "AAEC", CODE + "\n" + CODE,
                                  "a" * 33000, "### test\n$" + CODE,
                                  "# TavernLab-Format: wild\n" + CODE])
def test_bad_codes_rejected(service, text):
    with pytest.raises(ValueError):
        preview(service, text)
    assert not service.store.path.exists()


def test_missing_and_unsupported_cards(service):
    deck = Deck.from_deckstring(CODE)
    deck.cards[0] = (99999999, 2)
    parsed = preview(service, deck.as_deckstring)
    assert parsed["missing"] == [{"dbf_id": 99999999, "count": 2}]
    assert parsed["matches"] == [] and len(parsed["card_ids"]) == 28
    with pytest.raises(ValueError):
        service.deck_code(dict(parsed, name="Incomplete"), importing=False)
    deck.cards[0] = (99999999, 1000000)
    with pytest.raises(ValueError):
        preview(service, deck.as_deckstring)
    deck.cards = [(versions.metadata()["CS2_029"].dbf_id, 1)]
    deck.heroes = [versions.metadata()["HERO_01"].dbf_id]
    with pytest.raises(ValueError, match="CS2_029"):
        preview(service, deck.as_deckstring)
    deck.sideboards = [(123, 1, 456)]
    with pytest.raises(ValueError, match="备牌"):
        preview(service, deck.as_deckstring)


def test_unavailable_patch_and_out_of_pool_draft(service):
    stale = preview(service, "# TavernLab-Version: patch-missing\n" + CODE)
    assert stale["rules_unavailable"] and stale["rules"]["version"] == "default"
    draft = preview(service, "# TavernLab-Version: OG\n" + CODE)
    assert draft["rules"]["version"] == "OG" and "OG" not in draft["matches"]
    draft.update(name="Draft", draft=True)
    saved = service.save(draft)
    assert not saved["decks"][0]["complete"]
    with pytest.raises(ValueError, match="outside"):
        service.get_complete(saved["saved_id"])
    with pytest.raises(ValueError, match="outside"):
        service.deck_code(draft, importing=False)


def test_exchange_http_is_authenticated_and_non_mutating(tmp_path):
    with account_server(tmp_path) as base:
        client = Browser(base)
        payload = {"text": CODE}
        assert client.request("/api/decks/import", payload)[0] == 401
        client.register("DeckCodeUser")
        assert client.request("/api/decks/export", {}, origin=False)[0] == 403
        assert client.request("/api/decks/import", {"text": "AAE"})[0] == 400
        status, deck = client.request("/api/decks/import", payload)
        assert status == 200
        deck["name"] = "HTTP"
        status, result = client.request("/api/decks/export", deck)
        assert status == 200 and result["code"] == CODE
        assert client.request("/api/decks")[1]["decks"] == []
        assert client.request("/api/decks/save", deck)[0] == 200
