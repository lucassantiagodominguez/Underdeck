"""Pasted decklists: every export format and where the commander is."""
from commander_builder.collection import parse_deck


def test_archidekt_export():
    cards, cmds = parse_deck("1x Admiral Brass, Unsinkable (lcc) 1 [Commander{top}]\n1x Sol Ring (c21) 263 *F* [Ramp]\n"
                             "1x Opt (xln) 65 [Maybeboard{noDeck}{noPrice},Draw]\n1x Brazen Borrower // Petty Theft (eld) 39 [Interaction]\n")
    assert cmds == ["Admiral Brass, Unsinkable"]
    assert set(cards) == {"Admiral Brass, Unsinkable", "Sol Ring", "Brazen Borrower // Petty Theft"}


def test_moxfield_mtga_sections():
    cards, cmds = parse_deck("Commander\n1 Atla Palani, Nest Tender\n\nDeck\n1 Sol Ring\n1 Forest (PLST) 99 *E*\n\nSideboard\n1 Opt\n")
    assert cmds == ["Atla Palani, Nest Tender"] and "Opt" not in cards and cards["Forest"] == 1


def test_plain_list_has_no_named_commander():
    cards, cmds = parse_deck("1 Sol Ring\n1 Island\nSB: 1 Counterspell\n")
    assert cmds == [] and "Counterspell" not in cards


def test_detect_commander_from_plain_list(engine):
    names = ["Sol Ring", "Kinnan, Bonder Prodigy", "Basalt Monolith", "Thrasios, Triton Hero", "Forest", "Island",
             "Birds of Paradise", "Counterspell", "Rhystic Study"]
    assert engine.detect_commanders(names)[0] in ("Kinnan, Bonder Prodigy", "Thrasios, Triton Hero")
