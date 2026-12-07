"""Proxies tab: copies owned vs. copies the decks use (Lucas: "para imprimir proxies")."""
from collections import Counter

from commander_builder.proxies import proxy_report


def test_missing_copies_count_every_deck(db):
    owned = Counter({"Sol Ring": 1, "Cyclonic Rift": 2, "Plains": 40, "Kokusho, the Evening Star": 1})
    decks = [{"name": "A", "cards": Counter({"Sol Ring": 1, "Cyclonic Rift": 1, "Plains": 30, "Kokusho, the Evening Star": 1})},
             {"name": "B", "cards": Counter({"Sol Ring": 1, "Cyclonic Rift": 1, "Plains": 30})},
             {"name": "C", "cards": Counter({"Sol Ring": 1})}]
    r = proxy_report(db, owned, decks, policy="all")
    rows = {x["name"]: x for x in r["rows"]}
    assert rows["Sol Ring"]["missing"] == 2 and rows["Sol Ring"]["decks"] == ["A", "B", "C"]
    assert rows["Cyclonic Rift"]["missing"] == 0
    assert "Plains" not in rows  # basics are never proxied
    assert "Kokusho, the Evening Star" not in rows or rows["Kokusho, the Evening Star"]["staple"]  # one-deck non-staple: not listed
    assert r["print_list"].splitlines()[0] == "2 Sol Ring" and r["total_missing"] == 2


def test_minimum_copies_of_staples(db):
    r = proxy_report(db, Counter({"Sol Ring": 1}), [], min_staple=3)
    rows = {x["name"]: x for x in r["rows"]}
    assert rows["Sol Ring"]["missing"] == 2


def test_a_card_you_dont_own_in_one_deck_is_listed(db):
    r = proxy_report(db, Counter(), [{"name": "A", "cards": Counter({"Collector Ouphe": 1})}])
    assert {x["name"]: x["missing"] for x in r["rows"]}["Collector Ouphe"] == 1
    r = proxy_report(db, Counter({"Collector Ouphe": 1}), [{"name": "A", "cards": Counter({"Collector Ouphe": 1})}])
    assert "Collector Ouphe" not in {x["name"] for x in r["rows"]}


def test_only_original_duals_are_proxies_by_default(db):
    # Lucas' table (7/12/2026): proxies only of the original dual lands; everything else has to be real
    decks = [{"name": "A", "cards": Counter({"Underground Sea": 1, "Sol Ring": 1})},
             {"name": "B", "cards": Counter({"Underground Sea": 1, "Sol Ring": 1})}]
    r = proxy_report(db, Counter({"Sol Ring": 1}), decks)
    assert r["print_list"] == "2 Underground Sea" and r["total_missing"] == 2
    assert r["buy_list"] == "1 Sol Ring" and r["total_buy"] == 1
    rows = {x["name"]: x for x in r["rows"]}
    assert rows["Underground Sea"]["proxy_ok"] and not rows["Sol Ring"]["proxy_ok"]
