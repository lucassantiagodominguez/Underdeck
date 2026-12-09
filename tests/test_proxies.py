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


def test_only_original_duals_policy(db):
    # Lucas' table until 9/12/2026: proxies only of the original dual lands; everything else has to be real
    decks = [{"name": "A", "cards": Counter({"Underground Sea": 1, "Sol Ring": 1})},
             {"name": "B", "cards": Counter({"Underground Sea": 1, "Sol Ring": 1})}]
    r = proxy_report(db, Counter({"Sol Ring": 1}), decks, policy="duals")
    assert r["print_list"] == "2 Underground Sea" and r["total_missing"] == 2
    assert r["buy_list"] == "1 Sol Ring" and r["total_buy"] == 1
    rows = {x["name"]: x for x in r["rows"]}
    assert rows["Underground Sea"]["proxy_ok"] and not rows["Sol Ring"]["proxy_ok"]


def test_by_default_any_card_you_own_a_copy_of_can_be_a_proxy(db):
    # Lucas' table (9/12/2026): the original duals, plus any card you own at least one real copy of (to share it
    # between decks); a card you don't own at all still has to be bought
    decks = [{"name": "A", "cards": Counter({"Underground Sea": 1, "Sol Ring": 1, "Force of Will": 1})},
             {"name": "B", "cards": Counter({"Underground Sea": 1, "Sol Ring": 1, "Force of Will": 1})},
             {"name": "C", "cards": Counter({"Sol Ring": 1})}]
    r = proxy_report(db, Counter({"Sol Ring": 1}), decks)
    assert r["policy"] == "owned"
    assert sorted(r["print_list"].splitlines()) == ["2 Sol Ring", "2 Underground Sea"]
    assert r["buy_list"] == "2 Force of Will" and r["total_buy"] == 2
    assert r["by_deck"]["A"] == ["Sol Ring", "Underground Sea"] and r["by_deck"]["C"] == ["Sol Ring"]


def test_time_pirates_proxies_with_the_real_collection(db):
    """Malcolm + Tana (hand list, 9/12): Volcanic/Tropical/Taiga as proxies, and the cards whose real copy is already in
    another deck of Lucas (Force of Will, Kiki-Jiki) as proxies too; nothing he doesn't own goes to the print list."""
    import gzip
    from pathlib import Path

    from commander_builder.collection import parse_deck
    real = Path(__file__).parent / "real"
    with gzip.open(real / "coleccion.txt.gz", "rt") as f:
        owned = Counter({n: 1 for n in f.read().split("\n") if n})
    decks = [{"name": p.stem, "cards": parse_deck(p.read_text())[0]} for p in sorted(real.glob("*.txt"))]
    tp = Counter({n: 1 for n in ("Malcolm, Keen-Eyed Navigator", "Tana, the Bloodsower", "Volcanic Island", "Tropical Island",
                                 "Taiga", "Force of Will", "Kiki-Jiki, Mirror Breaker", "Glint-Horn Buccaneer")})
    r = proxy_report(db, owned, decks + [{"name": "Time Pirates", "cards": tp}])
    mine = set(r["by_deck"]["Time Pirates"])
    assert {"Volcanic Island", "Tropical Island", "Taiga", "Force of Will", "Kiki-Jiki, Mirror Breaker"} <= mine
    assert "Glint-Horn Buccaneer" not in mine  # only Time Pirates plays it: the real copy covers it
    rows = {x["name"]: x for x in r["rows"]}
    assert all(rows[n]["owned"] > 0 or n in ("Volcanic Island", "Tropical Island", "Taiga") for n in mine)
    assert all(rows[n]["owned"] == 0 for n in (r["buy_list"] and [l.split(" ", 1)[1] for l in r["buy_list"].splitlines()]))


def test_build_and_analysis_get_the_original_duals_as_proxies(db):
    from commander_builder.collection import Collection
    from commander_builder.proxies import with_proxies
    col = Collection(db)
    col.qty = Counter({"Sol Ring": 1, "Taiga": 1})
    out, extra = with_proxies(col)
    assert "Volcanic Island" in extra and out.owns("Volcanic Island") and "Taiga" not in extra
    assert not col.owns("Volcanic Island")  # the collection itself is left alone
    assert with_proxies(col, "all")[1] == extra


def test_saved_old_default_moves_to_the_new_rule():
    from commander_builder.api import AppState
    st = AppState.__new__(AppState)
    st.extra = {"proxy_policy": "duals"}  # saved by the tab before 9/12, when it was the default
    assert st.proxy_policy() == "owned"
    st.extra = {"proxy_policy": "duals", "proxy_policy_v2": True}  # chosen on purpose after the change
    assert st.proxy_policy() == "duals"
