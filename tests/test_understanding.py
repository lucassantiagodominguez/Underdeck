"""What the engine understands about single cards and commanders. Each case is a bug Lucas found or a known pitfall."""
from __future__ import annotations

import pytest

from commander_builder.roles import commander_profile, is_haymaker, tag_card


def roles(db, name):
    c = db.get(name)
    assert c, name
    return tag_card(c).tags["roles"]


@pytest.mark.parametrize("name", ["Arcane Signet", "Izzet Signet", "Sol Ring", "Birds of Paradise", "Grim Monolith",
                                  "Coalition Relic", "Cultivate", "Dockside Extortionist", "Mind Stone"])
def test_ramp(db, name):
    assert "ramp" in roles(db, name)


@pytest.mark.parametrize("name", ["Arcum's Astrolabe", "Chromatic Sphere"])
def test_mana_filters_are_not_ramp(db, name):  # pay 1, get 1
    assert "ramp" not in roles(db, name)


@pytest.mark.parametrize("name", ["Sanctum Prelate", "Drannith Magistrate", "Thalia, Guardian of Thraben", "Rule of Law"])
def test_stax(db, name):  # Lucas: "¿cómo me va a recomendar sacar Sanctum Prelate?"
    assert "stax" in roles(db, name)


def test_a_one_damage_ping_is_not_removal(db):
    assert "removal" not in roles(db, "Icatian Javelineers")


def test_spellseeker_is_a_tutor_not_stax(db):
    r = roles(db, "Spellseeker")
    assert "tutor" in r and "stax" not in r


@pytest.mark.parametrize("name", ["Craterhoof Behemoth", "Overrun", "Expropriate", "Blightsteel Colossus"])
def test_haymakers(db, name):
    assert is_haymaker(db.get(name))


@pytest.mark.parametrize("name", ["Drannith Magistrate", "Sol Ring", "Hammer Mage"])
def test_not_haymakers(db, name):
    assert not is_haymaker(db.get(name))


def profile(db, *names):
    return commander_profile(*[db.get(n) for n in names])


def test_atla_puts_creatures_into_play(db):
    p = profile(db, "Atla Palani, Nest Tender")
    assert p["cheat"] and p["cheat"]["kind"] == "library"


def test_admiral_brass_is_pirate_tribal(db):
    p = profile(db, "Admiral Brass, Unsinkable")
    assert "Pirate" in p["typal"] and p["cheat"] and p["cheat"]["fixed_pt"]


@pytest.mark.parametrize("cmd,types", [("Kaalia of the Vast", {"Angel", "Demon", "Dragon"}), ("Edgar Markov", {"Vampire"}),
                                       ("Krenko, Mob Boss", {"Goblin"})])
def test_typal(db, cmd, types):
    assert types <= profile(db, cmd)["typal"]


def test_selvala_cares_about_power(db):
    assert profile(db, "Selvala, Heart of the Wilds")["themes"]["big_power"]["payoff"]


def test_judith_is_aristocrats(db):
    assert "aristocrats" in profile(db, "Judith, the Scourge Diva")["themes"]


# ------------------------------------------------------------ scores: with this commander, this card beats that one
@pytest.mark.parametrize("cmd,better,worse", [
    ("Selvala, Heart of the Wilds", "Phyrexian Soulgorger", "Kalonian Tusker"),   # 8/8 for 3 vs 3/3 for 2
    ("Atla Palani, Nest Tender", "Blightsteel Colossus", "Elvish Mystic"),         # cheated in, cost doesn't matter
    ("Admiral Brass, Unsinkable", "Malcolm, Alluring Scoundrel", "Ornithopter"),   # a Pirate in a Pirate deck
])
def test_commander_changes_card_value(engine, cmd, better, worse):
    engine.bracket = 4
    p = profile(engine.db, cmd)
    assert engine.score(engine.db.get(better), p).score > engine.score(engine.db.get(worse), p).score


def test_winota_hatebears_are_good_hits(engine):
    """Winota reveals Humans: a small stax Human (Prelate, Thalia) is a great hit, not a wasted reveal."""
    engine.bracket = 4
    p = profile(engine.db, "Winota, Joiner of Forces")
    for good in ("Sanctum Prelate", "Thalia, Guardian of Thraben"):
        assert "cheat_dud" not in engine.score(engine.db.get(good), p).reasons
        assert engine.score(engine.db.get(good), p).score > engine.score(engine.db.get("Icatian Javelineers"), p).score


def test_winota_likes_top_of_library_setup(engine):
    """Winota looks at the top six cards: Scroll Rack / Sensei's Top set up the hit (Lucas: 'acá flasheó')."""
    engine.bracket = 4
    p = profile(engine.db, "Winota, Joiner of Forces")
    for name in ("Scroll Rack", "Sensei's Divining Top"):
        assert engine.score(engine.db.get(name), p).synergy > 0


def test_never_suggest_cutting_a_card_it_doesnt_understand(engine):
    from collections import Counter
    deck = Counter({n: 1 for n in ["Winota, Joiner of Forces", "Scroll Rack", "Sanctum Prelate", "Thalia, Guardian of Thraben",
                                    "Ornithopter", "Sol Ring", "Arcane Signet", "Swords to Plowshares", "Lightning Bolt"]})
    deck["Plains"] = 10
    deck["Mountain"] = 10
    a = engine.analyze(deck, "Winota, Joiner of Forces", 4)
    outs = {w.card.name: c for w, c, *_ in a["swaps"]}
    assert "Scroll Rack" not in outs
    if "Sanctum Prelate" in outs:  # only for another (clearly better) stax piece, never for Icatian Javelineers
        assert "stax" in outs["Sanctum Prelate"].reasons


def test_snow_cost_is_penalized(engine):
    engine.bracket = 5
    p = profile(engine.db, "Thrasios, Triton Hero", "Tymna the Weaver")
    assert engine.score(engine.db.get("Arcum's Astrolabe"), p).score < engine.score(engine.db.get("Arcane Signet"), p).score


# ---- Lucas (Winota, 3/12): "me ofrece una que reduce el costo de los dinosaurios, nada que ver"
def test_type_specific_text_only_counts_for_that_type(engine):
    """Text about another creature type (or coin flips) does nothing here: no role, no value."""
    engine.bracket = 4
    winota = profile(engine.db, "Winota, Joiner of Forces")
    for name in ("Kinjalli's Caller", "Tavern Scoundrel"):
        p = engine.score(engine.db.get(name), winota)
        assert "narrow" in p.reasons and "ramp" not in p.reasons, (name, p.reasons)
    # ...but the same kind of card is ramp where its type matters
    krenko = profile(engine.db, "Krenko, Mob Boss")
    p = engine.score(engine.db.get("Goblin Warchief"), krenko)
    assert "narrow" not in p.reasons


# ---- Lucas: "Armageddon es una carta increíble en Winota: staxeás todo, rompés las tierras y Winota gana sola"
def test_armageddon_is_a_stax_haymaker_for_board_commanders(engine):
    engine.bracket = 4
    winota = profile(engine.db, "Winota, Joiner of Forces")
    arma = engine.score(engine.db.get("Armageddon"), winota)
    assert {"stax", "haymaker", "mld_board"} <= set(arma.reasons)
    for filler in ("Kinjalli's Caller", "Tavern Scoundrel", "Icatian Javelineers"):
        assert arma.score > engine.score(engine.db.get(filler), winota).score + 2
    assert not engine._allowed(engine.db.get("Armageddon"), engine.db.get("Winota, Joiner of Forces").color_identity, 3)


WINOTA_B4 = """Winota, Joiner of Forces
Sanctum Prelate
Scroll Rack
Armageddon
Ravages of War
Thalia, Guardian of Thraben
Grand Abolisher
Esper Sentinel
Ornithopter
Memnite
Gingerbrute
Bomat Courier
Sol Ring
Arcane Signet
Boros Signet
Talisman of Conviction
Swords to Plowshares
Path to Exile
Lightning Bolt
Enlightened Tutor
Gamble
Sensei's Divining Top
Ragavan, Nimble Pilferer
Goblin Bombardment
Ancient Tomb
Arid Mesa
Sacred Foundry
Plateau
16 Plains
16 Mountain"""


def test_winota_analysis_makes_sense(engine):
    """A real-ish Winota list: never cut its stax/topdeck/MLD pieces, never offer vanilla or off-type Humans."""
    from commander_builder.collection import parse_deck
    deck, _ = parse_deck(WINOTA_B4)
    for b in (4, 5):
        a = engine.analyze(deck, "Winota, Joiner of Forces", b)
        outs = {w.card.name for w, *_ in a["swaps"]}
        ins = {c.card.name for _, c, *_ in a["swaps"]}
        assert not outs & {"Scroll Rack", "Armageddon", "Ravages of War", "Thalia, Guardian of Thraben", "Bomat Courier"}, (b, outs)
        for w, c, *_ in a["swaps"]:  # in cEDH a stronger hatebear (Drannith Magistrate) may replace Prelate: same job only
            if w.card.name == "Sanctum Prelate":
                assert b == 5 and "stax" in c.reasons, (b, c.card.name)
        assert not ins & {"Icatian Javelineers", "Tavern Scoundrel", "Kinjalli's Caller"}, (b, ins)


# ---- Lucas (Tasigur, 3/12): "no sé por qué no pone Fact or Fiction" / "Henge of Ramos me la agrega siempre"
def test_fact_or_fiction_is_draw_and_fills_the_graveyard(db, engine):
    assert "draw" in roles(db, "Fact or Fiction")
    p = profile(db, "Tasigur, the Golden Fang")
    assert "graveyard" in engine.score(db.get("Fact or Fiction"), p).reasons


def test_paid_rainbow_lands_dont_fix_colors(db):
    from commander_builder.engine import free_colors
    assert free_colors(db.get("Henge of Ramos")) == {"C"}
    assert {"U", "B"} <= free_colors(db.get("Underground River"))


def test_sol_ring_beats_everflowing_chalice(db):
    from commander_builder.roles import tag_card
    from commander_builder.roles import effective_cmc
    chalice = db.get("Everflowing Chalice")
    assert effective_cmc(chalice) == 2  # it does nothing for {0}
    assert tag_card(db.get("Sol Ring")).tags["power"] > tag_card(db.get("Everflowing Chalice")).tags["power"]
    assert tag_card(db.get("Counterspell")).tags["power"] > tag_card(db.get("Mana Leak")).tags["power"]


# ---- Lucas (Mr. House, 3/12): "¿por qué Vicious Conquistador y Soulshriek?" / "decirle el theme (treasures)"
def test_mr_house_wants_treasures_and_dice(db):
    p = profile(db, "Mr. House, President and CEO")
    assert {"treasure", "dice"} <= set(p["themes"]) and "dice" in p["refs"]


def test_trivial_text_is_not_quality(db):
    from commander_builder.roles import tag_card
    assert "wincon" not in roles(db, "Vicious Conquistador")  # 1 life when it attacks is not a way to win
    shriek = tag_card(db.get("Soulshriek")).tags["power"]
    assert shriek < 7.0  # "sacrifice it at the beginning of the next end step" is a drawback, not repeated value


@pytest.mark.parametrize("name,role", [("Lightning Greaves", "protection"), ("Swiftfoot Boots", "protection"), ("Chaos Warp", "removal"),
                                       ("The One Ring", "draw"), ("Deflecting Swat", "counter"), ("Ghostly Prison", "stax"),
                                       ("Dark Ritual", "ramp")])
def test_staple_roles(db, name, role):
    assert role in roles(db, name)


def test_player_can_choose_the_themes(db, engine):
    from commander_builder.roles import apply_themes, commander_profile
    p = apply_themes(commander_profile(db.get("Mr. House, President and CEO")), ["treasure", "typal:Robot"])
    assert set(p["themes"]) == {"treasure"} and p["typal"] == {"Robot"}
    engine.bracket = 4
    assert "treasure" in engine.score(db.get("Smothering Tithe"), p).reasons


# ---- Lucas (3/12): popularidad general como peso moderado en la calidad
def test_popularity_lifts_underrated_staples_but_never_sinks_underdogs(db):
    from commander_builder.roles import power_score, tag_card, with_popularity, _text
    greaves = tag_card(db.get("Lightning Greaves"))
    assert greaves.tags["power"] > power_score(greaves, _text(greaves), greaves.tags["roles"]) + 1.5
    for name in ("Soulshriek", "Icatian Javelineers"):  # obscure: exactly what the text rules say
        c = tag_card(db.get(name))
        assert with_popularity(c, 6.0) == 6.0


def test_sol_ring_always_makes_the_deck(builds):
    for cmd in ("Atla Palani, Nest Tender", "Selvala, Heart of the Wilds", "Judith, the Scourge Diva"):
        assert "Sol Ring" in {p.card.name for p in builds(cmd, 4).picks}


# ---- Lucas (Missy, 3/12): "para pasarla de B3 a B4/B5, ¿no debería sugerirme tutores, interacción?"
def test_missy_understands_its_plan(db):
    p = profile(db, "Missy")
    assert {"aristocrats", "face_down", "villainous"} <= set(p["themes"])
    assert "removal" in roles(db, "Innocent Blood") and "ramp" not in roles(db, "Imprisoned in the Moon")


def test_upgrading_fills_missing_roles_without_cutting_the_plan(engine):
    from collections import Counter
    from commander_builder.engine import pick_roles
    names = ["Missy", "Innocent Blood", "Killing Wave", "Skirk Alarmist", "Ixidron", "By Force", "Wound Reflection",
             "Lose Focus", "Reaper from the Abyss", "Shimmer Dragon", "Sol Ring", "Arcane Signet",
             # plenty of interaction: a quota only takes from a job the deck has to spare
             "Mana Leak", "Essence Scatter", "Negate", "Lightning Bolt", "Murder", "Doom Blade", "Go for the Throat",
             "Cancel", "Annul", "Dissolve", "Terminate", "Hero's Downfall", "Dreadbore"]
    deck = Counter({n: 1 for n in names})
    deck.update({"Island": 12, "Swamp": 12, "Mountain": 12})
    a = engine.analyze(deck, "Missy", 4)
    ins = [c for _, c, *_ in a["swaps"]]
    assert any("tutor" in pick_roles(c) for c in ins), [c.card.name for c in ins]
    for w, c, *_ in a["swaps"]:
        if w.card.name in ("Innocent Blood", "Killing Wave", "Skirk Alarmist", "Ixidron"):  # Missy's engine
            assert set(w.reasons) & set(c.reasons) - {"underdog"}, (w.card.name, c.card.name)


# ---- Lucas (Xyris, 3/12): "el mazo es de wheels y el sistema no entiende cómo funcan con el commander"
def test_xyris_wants_wheels(db, engine):
    p = profile(db, "Xyris, the Writhing Storm")
    assert p["themes"]["wheels"]["payoff"]
    engine.bracket = 4
    for wheel in ("Windfall", "Wheel of Fortune", "Timetwister", "Wheel and Deal", "Game Plan"):
        pk = engine.score(db.get(wheel), p)
        assert "full_wheel" in pk.reasons and "draw" in pk.reasons, (wheel, pk.reasons)
    # a cantrip only you draw from doesn't make Snakes
    assert engine.score(db.get("Brainstorm"), p).synergy < engine.score(db.get("Windfall"), p).synergy - 2


def test_never_cut_a_wheel_from_xyris_for_something_else(engine):
    from collections import Counter
    deck = Counter({n: 1 for n in ["Xyris, the Writhing Storm", "Time Reversal", "Game Plan", "Wheel and Deal", "Windfall",
                                    "Opposition", "Vicious Shadows", "Sol Ring"]})
    deck.update({"Forest": 12, "Island": 12, "Mountain": 12})
    for b in (4, 5):
        a = engine.analyze(deck, "Xyris, the Writhing Storm", b)
        for w, c, *_ in a["swaps"]:
            if "full_wheel" in w.reasons:
                assert "full_wheel" in c.reasons, (b, w.card.name, c.card.name)


# ---- Lucas (3/12): "considerar cuando el commander ya nos da alguno de estos beneficios"
@pytest.mark.parametrize("cmd,role", [("Xyris, the Writhing Storm", "draw"), ("Selvala, Heart of the Wilds", "ramp"),
                                      ("Thrasios, Triton Hero", "draw"), ("Tasigur, the Golden Fang", "draw"),
                                      ("Mr. House, President and CEO", "ramp")])
def test_commander_counts_toward_its_roles(db, cmd, role):
    from commander_builder.engine import TARGETS, commander_targets
    t, notes = commander_targets(TARGETS[4], [db.get(cmd)])
    assert t[role] < TARGETS[4][role] and notes


def test_rowan_wants_untaps_life_loss_and_x_spells(db):
    """Lucas: the threatens in Rowan are there to untap her and use her {T} again (more mana)."""
    from commander_builder.roles import synergy
    p = profile(db, "Rowan, Scion of War")
    assert p["themes"]["untap_cmd"]["payoff"] and p["themes"]["life_loss"]["payoff"]
    assert p["themes"]["big_mana"]["enabler"]  # "cost {X} less" = big mana
    for n in ("Hijack", "Act of Treason", "Thousand-Year Elixir", "Illusionist's Bracers", "Zealous Conscripts"):
        assert "untap_cmd" in synergy(db.get(n), p)[1], n
    for n in ("Hedron Archive", "The One Ring", "Lotus Petal"):  # another {T} card doesn't untap Rowan
        assert "untap_cmd" not in synergy(db.get(n), p)[1], n
    for n in ("Fireball", "Shivan Devastator"):  # X lives in the mana cost
        assert "big_mana" in synergy(db.get(n), p)[1], n
    for n in ("Necropotence", "Toxic Deluge", "Flame Rift"):
        assert "life_loss" in synergy(db.get(n), p)[1], n
    # a commander without a {T} ability doesn't want threatens for that
    assert "untap_cmd" not in profile(db, "Atraxa, Praetors' Voice")["themes"]


def test_tournament_lists_guide_the_theme(db, engine):
    """Lucas (2026-12-04): use what tournament decks of the commander play, moderately (EDHTop16, not EDHREC)."""
    p = profile(db, "Rowan, Scion of War")
    engine.bracket = 3
    card = db.get("K'rrik, Son of Yawgmoth")
    base = engine.score(card, p)
    p2 = dict(p, tourney={"K'rrik, Son of Yawgmoth": 0.98}, tourney_rates={"K'rrik, Son of Yawgmoth": 0.98})
    boosted = engine.score(card, p2)
    assert "tournament" in boosted.reasons and "tournament" not in base.reasons
    assert 1.0 <= boosted.score - base.score <= 2.0  # moderate: a strong synergy card still beats it
    sol = db.get("Sol Ring")  # generic staples get in anyway: half the push
    assert engine.score(sol, dict(p2, tourney={"Sol Ring": 0.98})).score - engine.score(sol, p).score < 0.8


def test_the_rani_is_goad_not_voltron(db):
    """Lucas: The Rani is an "inverted voltron" — its aura goes on an opponent's creature. Wanted Disrupt Decorum,
    goad artifacts and Propaganda; got Leather Armor and Sicken instead."""
    from commander_builder.roles import synergy
    p = profile(db, "The Rani")
    assert "voltron" not in p["themes"] and p["themes"]["goad"]["payoff"]
    for n in ("Disrupt Decorum", "Kardur, Doomscourge", "Bloodthirsty Blade", "Fumiko the Lowblood", "Propaganda", "Ghostly Prison"):
        assert "goad" in synergy(db.get(n), p)[1], n
    for n in ("Leather Armor", "Sicken", "Juggernaut", "Palace Jailer"):  # own-creature auras, self-attackers, monarch
        assert "goad" not in synergy(db.get(n), p)[1], n
    # a real voltron commander keeps voltron
    assert "voltron" in profile(db, "Uril, the Miststalker")["themes"]


def test_mana_sink_commanders_win_with_infinite_mana(db):
    """Lucas: Tasigur, Thrasios… have abilities you can activate again and again: infinite mana wins by itself."""
    from commander_builder.bracket import combo_allowed
    from commander_builder.combos import Combo, with_sinks
    from commander_builder.roles import mana_sink
    assert mana_sink(db.get("Thrasios, Triton Hero")) == []
    assert mana_sink(db.get("Tasigur, the Golden Fang")) == [{"G", "U"}, {"G", "U"}]
    for n in ("Rowan, Scion of War", "Selvala, Heart of the Wilds", "The Rani"):  # {T} abilities / triggers don't loop
        assert mana_sink(db.get(n)) is None, n
    k = Combo(id="x", cards=("Dramatic Reversal", "Isochron Scepter"), produces=("Infinite colored mana",),
              mana_value_needed=4, bracket_tag="", description="")
    assert with_sinks([k], [db.get("Thrasios, Triton Hero")])[0].wins
    assert not with_sinks([k], [db.get("Rowan, Scion of War")])[0].wins and not k.wins  # the shared combo isn't touched
    c = Combo(id="y", cards=("Basalt Monolith", "Rings of Brighthearth"), produces=("Infinite colorless mana",),
              mana_value_needed=6, bracket_tag="", description="")
    assert not with_sinks([c], [db.get("Tasigur, the Golden Fang")])[0].wins  # colorless can't pay {G/U}{G/U}
    assert not combo_allowed(with_sinks([k], [db.get("Thrasios, Triton Hero")])[0], 3)  # still a 2-card infinite in B3


def test_wincons_are_real_ways_to_win(db):
    """Lucas: Gonti's Machinations (drain 3 once) and Stampede Driver (+1/+1 team) aren't wincons."""
    for n in ("Gonti's Machinations", "Stampede Driver", "Daring Saboteur"):
        assert "wincon" not in roles(db, n), n
    for n in ("Craterhoof Behemoth", "Overrun", "Gray Merchant of Asphodel", "Torment of Hailfire", "Sanguine Bond", "Exsanguinate"):
        assert "wincon" in roles(db, n), n


def test_combo_board_conditions_the_deck_can_meet(db):
    """Lucas: Priest of Titania 'with 4+ Elves' in a Tasigur deck with no Elves isn't a real line."""
    from commander_builder.combos import Combo
    from commander_builder.engine import combo_order, hard_prereqs, prereqs_ok
    elves = Combo(id="e", cards=("Priest of Titania",), produces=("Infinite green mana",), mana_value_needed=2, bracket_tag="",
                  description="", prerequisites="You have a nonland card in hand. There are at least four Elves on the battlefield.")
    assert not prereqs_ok(elves, [db.get(n) for n in ("Llanowar Elves", "Sol Ring", "Counterspell")])
    assert prereqs_ok(elves, [db.get(n) for n in ("Llanowar Elves", "Elvish Mystic", "Fyndhorn Elves", "Elvish Archdruid",
                                                  "Elvish Visionary", "Elves of Deep Shadow", "Elvish Spirit Guide", "Heritage Druid")])
    assert hard_prereqs(elves) == 1
    # same number of pieces: the cleaner line wins even if it doesn't use the commander
    a = Combo(id="a", cards=("Tasigur, the Golden Fang", "Mind Over Matter", "Sanctum Weaver"), produces=("Win the game",),
              mana_value_needed=8, bracket_tag="", description="")
    b = Combo(id="b", cards=("Demonic Consultation", "Thassa's Oracle"), produces=("Win the game",), mana_value_needed=3,
              bracket_tag="", description="")
    cmd = {"Tasigur, the Golden Fang"}
    assert combo_order(b, cmd, 10.7) < combo_order(a, cmd, 6.7)


def test_restricted_mana_is_only_ramp_where_it_can_be_spent(db, engine):
    """Lucas: Soldevi Machinist's mana only pays artifact abilities; it was ramp in every deck."""
    from commander_builder.roles import tag_card
    for n in ("Soldevi Machinist", "Mishra's Workshop"):
        c = tag_card(db.get(n))
        assert "ramp" not in c.tags["roles"] and "artifacts" in c.tags["narrow"]["needs"], n
    engine.bracket = 3
    assert "ramp" not in engine.score(db.get("Soldevi Machinist"), profile(db, "Tasigur, the Golden Fang")).reasons
    assert "ramp" in engine.score(db.get("Soldevi Machinist"), profile(db, "Urza, Lord High Artificer")).reasons
    assert "ramp" in tag_card(db.get("Sol Ring")).tags["roles"]


@pytest.mark.parametrize("name,role", [
    ("Sylvan Library", "draw"), ("Necropotence", "draw"), ("Howling Mine", "draw"), ("Animate Dead", "recursion"),
    ("Victimize", "recursion"), ("Past in Flames", "recursion"), ("Flusterstorm", "counter"), ("Snuff Out", "removal"),
    ("Fire Covenant", "removal"), ("Comet Storm", "removal"), ("Delete", "wipe"), ("Culling Ritual", "wipe"),
    ("Demonic Consultation", "tutor"), ("Simian Spirit Guide", "ramp"), ("Spirit of the Labyrinth", "stax"),
    ("Magus of the Moon", "stax"), ("Thalia, Heretic Cathar", "stax"), ("Lena, Selfless Champion", "protection"),
    ("Blade Historian", "wincon")])
def test_edhrec_audit_blind_spots(db, name, role):
    """Good cards Lucas owns that EDHREC plays a lot and the rules saw no job for (tools/edhrec_audit.py)."""
    assert role in roles(db, name)


def test_bracket_4_prefers_staples_over_weak_theme_cards(db, engine):
    """Lucas: B4 wasn't really optimized — Ghoulsteed (mill theme) beat Demonic Tutor and Rhystic Study."""
    p = profile(db, "Tasigur, the Golden Fang")
    engine.bracket = 4
    weak = engine.score(db.get("Ghoulsteed"), p).score
    for n in ("Demonic Tutor", "Rhystic Study", "Counterspell"):
        assert engine.score(db.get(n), p).score > weak, n
    engine.bracket = 3  # B3 keeps its underdogs: the theme card can still compete there
    assert engine.score(db.get("Ghoulsteed"), p).score > weak


@pytest.mark.parametrize("name", ["Heroic Intervention", "Teferi's Protection", "Blossoming Defense", "Tyvar's Stand",
                                  "Snakeskin Veil", "Loran's Escape", "Lightning Greaves", "Whispersilk Cloak", "Champion's Helm",
                                  "Undying Malice", "Feign Death", "Kaya's Ghostform", "Deflecting Swat", "Spellskite", "Silence",
                                  "Grand Abolisher", "Veil of Summer", "Slip Out the Back", "Vines of Vastwood", "Mother of Runes"])
def test_protection(db, name):
    """Lucas: "la app lee mal la categoría protection"."""
    assert "protection" in roles(db, name)


@pytest.mark.parametrize("name", ["Ertai's Familiar", "Temporal Firestorm", "Cyclonic Rift", "Counterspell"])
def test_not_protection(db, name):
    assert "protection" not in roles(db, name)


def test_typed_protection_counts_when_the_commander_has_that_type(db, engine):
    """General's Enforcer: "Legendary Humans you control have indestructible" protects Mr. House (a Human)."""
    engine.bracket = 3
    card = db.get("General's Enforcer")
    assert "protection" in engine.score(card, profile(db, "Mr. House, President and CEO")).reasons
    assert "protection" not in engine.score(card, profile(db, "Xyris, the Writhing Storm")).reasons  # a Snake


def test_pacts_cost_what_you_pay_next_turn(db):
    """Lucas: why Pact of the Titan? It looked free (cmc 0) and "repeated value" (a one-time 'next upkeep' trigger)."""
    from commander_builder.roles import effective_cmc, tag_card
    titan = tag_card(db.get("Pact of the Titan"))
    assert effective_cmc(titan) == 5 and titan.tags["power"] < 6
    assert effective_cmc(tag_card(db.get("Pact of Negation"))) == 0  # free interaction on the winning turn stays free


def test_typed_power_payoff_only_counts_that_type(db):
    # Lucas: Minn only uses the power of a dying Illusion, so a random fatty (Phyrexian Soulgorger) isn't a payoff like in Selvala
    from commander_builder.roles import synergy
    minn = profile(db, "Minn, Wily Illusionist")
    assert minn["big_power_types"] == {"Illusion"}
    assert "big_power" not in synergy(db.get("Phyrexian Soulgorger"), minn)[1]
    assert synergy(db.get("Phantasmal Image"), minn)[0] > 0
    selvala = profile(db, "Selvala, Heart of the Wilds")
    assert not selvala["big_power_types"]
    assert "big_power" in synergy(db.get("Phyrexian Soulgorger"), selvala)[1]


# families of widely played cards that used to get no role at all (audit of the 3,000 most played cards)
@pytest.mark.parametrize("name,role", [
    ("Wild Growth", "ramp"), ("Fertile Ground", "ramp"), ("Land Tax", "ramp"),            # land auras, land search to hand
    ("Mind's Dilation", "draw"), ("Charred Foyer // Warped Space", "draw"), ("Sunbird's Invocation", "draw"),  # repeated impulse
    ("Defense Grid", "stax"), ("Crawlspace", "stax"), ("No Mercy", "stax"),              # tax / pillowfort
    ("Fiery Emancipation", "wincon"), ("Grievous Wound", "wincon"), ("Archetype of Imagination", "wincon"),
])
def test_once_blind_families(db, name, role):
    assert role in roles(db, name)


@pytest.mark.parametrize("name", ["Mana Reflection", "Nyxbloom Ancient", "Omniscience", "Darksteel Monolith"])
def test_big_mana_engines(db, name):
    assert tag_card(db.get(name)).tags["themes"].get("big_mana", {}).get("enabler")


def test_divine_visitation_is_a_token_payoff(db):
    assert tag_card(db.get("Divine Visitation")).tags["themes"]["tokens"]["payoff"]


@pytest.mark.parametrize("name,wins", [("Rampaging Baloths", True), ("Blightsteel Colossus", True),
                                       ("Uro, Titan of Nature's Wrath", False), ("Sun Titan", False)])
def test_a_big_body_is_a_wincon_only_if_it_connects(db, name, wins):
    assert ("wincon" in roles(db, name)) == wins


def test_saved_tags_match_fresh_reading(db, tmp_path):
    from commander_builder import tagcache
    from commander_builder.carddb import CardDB
    sample = [db.get(n) for n in ("Sol Ring", "Phantasmal Image", "Kinjalli's Caller", "Rhystic Study", "Mishra's Workshop")]
    tagcache.save(sample, tmp_path / "t.json.gz")
    fresh = [type(c)(**{k: v for k, v in c.__dict__.items() if k != "tags" and not k.startswith("_")}) for c in sample]
    assert tagcache.load(fresh, tmp_path / "t.json.gz") == len(sample)
    assert [c.tags for c in fresh] == [c.tags for c in sample]
    other = [type(c)(**{k: v for k, v in c.__dict__.items() if k != "tags" and not k.startswith("_")}) for c in sample[:4]]
    assert tagcache.load(other, tmp_path / "t.json.gz") == 0  # another card base: read again


# Lucas: cheap cards that cash in on the whole table (Faerie Mastermind, Dark Confidant, Phantasmal Image, Volatile Stormdrake)
@pytest.mark.parametrize("name,role", [
    ("Faerie Mastermind", "draw"), ("Archivist of Oghma", "draw"),   # "you draw a card", "you gain 1 life and draw a card"
    ("Thrasios, Triton Hero", "draw"),                                # "…otherwise, draw a card"
    ("Volatile Stormdrake", "removal"), ("Control Magic", "removal"), # permanent steals
])
def test_more_draw_and_steal_wordings(db, name, role):
    assert role in roles(db, name)


def test_threaten_is_not_removal(db):
    assert "removal" not in roles(db, "Threaten")


@pytest.mark.parametrize("better,worse", [("Phantasmal Image", "Clone"), ("Dark Confidant", "Phyrexian Arena"),
                                          ("Faerie Mastermind", "Sphinx of Uthuun"), ("Orcish Bowmasters", "Goblin Bombardment")])
def test_cheap_table_engines_beat_slow_ones_in_cedh(db, better, worse):
    from commander_builder.roles import cedh_power
    assert cedh_power(db.get(better)) > cedh_power(db.get(worse))


def test_a_deck_mana_sink_turns_infinite_mana_into_a_win(db):
    # Lucas: "los mana sinks que roban o hacen daño son wincons con maná infinito" (Faerie Mastermind, Walking Ballista)
    from commander_builder.combos import Combo, with_sinks
    from commander_builder.roles import winning_sink
    blue = Combo(id="x", cards=("Dramatic Reversal", "Isochron Scepter"), produces=("Infinite blue mana",),
                 mana_value_needed=0, bracket_tag="", description="")
    colorless = Combo(id="y", cards=("Basalt Monolith", "Rings of Brighthearth"), produces=("Infinite colorless mana",),
                      mana_value_needed=0, bracket_tag="", description="")
    fm, ballista = db.get("Faerie Mastermind"), db.get("Walking Ballista")
    assert winning_sink(fm) is not None and winning_sink(ballista) is not None
    assert winning_sink(db.get("Rod of Ruin")) is None  # {T}: once a turn
    k = with_sinks([blue], [db.get("Winota, Joiner of Forces")], [fm])[0]
    assert k.wins and "Faerie Mastermind" in k.cards
    assert not with_sinks([colorless], [db.get("Winota, Joiner of Forces")], [fm])[0].wins  # {3}{U} needs blue
    assert with_sinks([colorless], [db.get("Winota, Joiner of Forces")], [ballista])[0].wins


def test_big_mana_commanders_like_win_sinks(db):
    from commander_builder.roles import synergy
    selvala = profile(db, "Selvala, Heart of the Wilds")
    assert "mana_sink" in synergy(db.get("Walking Ballista"), selvala)[1]
    assert "mana_sink" not in synergy(db.get("Walking Ballista"), profile(db, "Winota, Joiner of Forces"))[1]


def test_pingers_shine_with_untappers(db):
    # Lucas: "los pingers en mazos de untap son muy buenos"
    from commander_builder.roles import synergy
    saryth = profile(db, "Saryth, the Viper's Fang")
    assert synergy(db.get("Prodigal Sorcerer"), saryth)[0] > synergy(db.get("Birds of Paradise"), saryth)[0] > 0
    assert synergy(db.get("Prodigal Sorcerer"), profile(db, "Rowan, Scion of War"))[0] == 0  # Rowan untaps itself, not them


@pytest.mark.parametrize("cmd,card,other", [
    ("Rowan, Scion of War", "Mischievous Poltergeist", "Greed"),         # pay life for free (Lucas: "es una masa en Rowan")
    ("Judith, the Scourge Diva", "Viscera Seer", "Sakura-Tribe Elder"),  # free sac outlet vs sacrificing itself
    ("Anje Falkenrath", "Wild Mongrel", "Ichor Wellspring"),             # free discard outlet
])
def test_free_outlets_feed_the_commander(db, cmd, card, other):
    from commander_builder.roles import synergy
    p = profile(db, cmd)
    s = synergy(db.get(card), p)
    assert "free_outlet" in s[1] and s[0] > synergy(db.get(other), p)[0]
    assert "free_outlet" not in synergy(db.get(card), profile(db, "Selvala, Heart of the Wilds"))[1]


def test_hulk_and_oracle_lines_spellbook_lists_apart(engine, combos_loaded):
    # Lucas: "en mi Thrasios/Tymna había una línea con Volrath's Shapeshifter y Protean Hulk; la app no la reconoce"
    from collections import Counter
    deck = Counter({n: 1 for n in ("Thrasios, Triton Hero", "Tymna the Weaver", "Protean Hulk", "Volrath's Shapeshifter",
                                   "Cephalid Illusionist", "Nomads en-Kor", "Thassa's Oracle", "Sol Ring", "Command Tower")})
    deck.update({"Island": 30, "Forest": 30})
    r = engine.analyze(deck, "Thrasios, Triton Hero", 5, "Tymna the Weaver")
    lines = {frozenset(c.cards): c for c in r["combos"]}
    mill_win = lines.get(frozenset({"Cephalid Illusionist", "Nomads en-Kor", "Thassa's Oracle"}))
    assert mill_win and mill_win.wins  # infinite self-mill + Oracle
    hulk = lines.get(frozenset({"Volrath's Shapeshifter", "Protean Hulk", "Cephalid Illusionist", "Nomads en-Kor", "Thassa's Oracle"}))
    assert hulk and hulk.wins and "Volrath's Shapeshifter" in hulk.prerequisites


def test_thrasios_analysis_respects_the_plan(engine, combos_loaded):
    # Lucas (Thrasios/Tymna, armado medio cEDH a propósito): "que no me recomiende pavadas"
    from collections import Counter
    from commander_builder.roles import synergy, cedh_power
    cards = ("Protean Hulk", "Volrath's Shapeshifter", "Cephalid Illusionist", "Nomads en-Kor", "Thassa's Oracle",
             "Apprentice Necromancer", "Wilderness Reclamation", "Seedborn Muse", "Dark Confidant", "Memory Lapse",
             "Opposition Agent", "Notion Thief", "Collector Ouphe", "Drana and Linvala", "Sol Ring", "Mystic Remora")
    deck = Counter({n: 1 for n in cards + ("Thrasios, Triton Hero", "Tymna the Weaver")})
    deck.update({"Island": 20, "Forest": 20, "Plains": 21, "Swamp": 21})
    thr = profile(engine.db, "Thrasios, Triton Hero", "Tymna the Weaver")
    assert "sink_engine" in synergy(engine.db.get("Wilderness Reclamation"), thr)[1]  # untap lands: more Thrasios activations
    for b in (4, 5):
        r = engine.analyze(deck, "Thrasios, Triton Hero", b, "Tymna the Weaver")
        assert "Apprentice Necromancer" in r["protected"]  # brings Hulk back: part of the line
        for weak, cand, *_ in r["swaps"]:
            assert weak.card.name not in ("Apprentice Necromancer", "Wilderness Reclamation", "Seedborn Muse"), (b, weak.card.name)
            if "counter" in weak.card.tags["roles"] and "interaction" in weak.reasons:
                assert "counter" in cand.card.tags["roles"], (weak.card.name, cand.card.name)  # a counter for a counter
            if weak.card.name == "Dark Confidant":
                assert "Instant" not in cand.card.type_line and "Sorcery" not in cand.card.type_line
            if weak.card.name in ("Collector Ouphe", "Drana and Linvala", "Opposition Agent"):
                assert "stax" in cand.card.tags["roles"], (weak.card.name, cand.card.name)  # five hatebears: a chosen job
    # a free spell you can't count on (Admiral's Order: raid) isn't cEDH-grade free interaction
    assert cedh_power(engine.db.get("Admiral's Order")) < cedh_power(engine.db.get("Counterspell"))


def test_missy_keeps_its_plan_cards(db, engine):
    # Lucas (Missy): "Ixidron es un boardwipe que además funciona con Missy, Reaper from the Abyss sirve cuando hacés
    # sacrificar cosas o sacrificás cosas, Etrata lo mismo"
    from collections import Counter
    from commander_builder.roles import synergy
    missy = profile(db, "Missy")
    assert "wipe" in roles(db, "Ixidron") and "face_down" in synergy(db.get("Ixidron"), missy)[1]  # mass face-down
    assert "aristocrats" in synergy(db.get("Reaper from the Abyss"), missy)[1]  # morbid: a payoff for things dying
    engine.bracket = 4
    etrata = engine.score(db.get("Etrata, Deadly Fugitive"), missy)
    assert "face_down" in etrata.reasons and "narrow" not in etrata.reasons  # it's an Assassin: its trigger is its own
    names = ["Missy", "Ixidron", "Reaper from the Abyss", "Etrata, Deadly Fugitive", "Innocent Blood", "Killing Wave",
             "Skirk Alarmist", "Viscera Seer", "Sol Ring", "Arcane Signet"]
    deck = Counter({n: 1 for n in names})
    deck.update({"Island": 20, "Swamp": 20, "Mountain": 20})
    for b in (3, 4, 5):
        for w, c, *_ in engine.analyze(deck, "Missy", b)["swaps"]:
            if w.card.name in ("Ixidron", "Reaper from the Abyss", "Etrata, Deadly Fugitive"):
                # only for something that does the same part of the plan (another face-down wipe, another death payoff)
                assert set(w.reasons) & set(c.reasons) - {"underdog", "tournament", "interaction", "wipe", "wincon"}, (b, w.card.name, c.card.name)


def test_an_expensive_commander_wants_a_lower_curve(engine):
    # Lucas (Missy): "como Missy ya cuesta 6 maná la curva debería ser baja… el Reaper es de bracket 4"
    from collections import Counter
    from commander_builder.engine import pick_roles
    names = ["Missy", "Reaper from the Abyss", "Relic of Sauron", "Wound Reflection", "Unholy Annex // Ritual Chamber",
             "Viscera Seer", "Sol Ring", "Arcane Signet", "Innocent Blood"]
    deck = Counter({n: 1 for n in names})
    deck.update({"Island": 20, "Swamp": 20, "Mountain": 20})
    r = engine.analyze(deck, "Missy", 4)
    assert any("tu comandante ya cuesta 6" in w for w in r["weaknesses"]), r["weaknesses"]
    for w, c, why, _ in r["swaps"]:
        if w.card.name == "Reaper from the Abyss":  # an on-plan finisher earns its cost in B4: only another finisher
            assert "wincon" in pick_roles(c) and not (why and why[0].startswith("Curva alta")), c.card.name
        if why and why[0].startswith("Curva alta"):
            assert pick_roles(w) - {"wincon"} <= pick_roles(c), (w.card.name, c.card.name)  # all of its job, cheaper


def test_cedh_suggestions_are_cedh_cards(db, engine):
    # Lucas: "en cEDH me está sugiriendo Ember Swallower, que es una poronga"
    from collections import Counter
    from commander_builder.engine import pick_roles
    from commander_builder.roles import effective_cmc, cedh_power, OPPONENT_ENGINE_RE
    ember = db.get("Ember Swallower")
    assert not is_haymaker(ember) and "wipe" not in roles(db, "Ember Swallower")  # 4 + {5}{R}{R} to hit three lands
    assert is_haymaker(db.get("Armageddon")) and is_haymaker(db.get("Keldon Firebombers"))
    assert effective_cmc(db.get("Wheel of Fate")) >= 4  # no mana cost, but suspend 4: not a free spell
    assert not OPPONENT_ENGINE_RE.search(db.get("Waste Not").text)  # opponents only discard if you make them
    assert cedh_power(db.get("Waste Not")) < cedh_power(db.get("Rhystic Study"))
    keep = ["Kokusho, the Evening Star", "Back to Basics", "Opposition", "Throne of the God-Pharaoh", "Mob Rule"]
    deck = Counter({n: 1 for n in keep + ["Sol Ring", "Arcane Signet", "Counterspell", "Lightning Bolt"]})
    deck.update({"Island": 30, "Swamp": 20, "Mountain": 20, "Plains": 20})
    for cmd, prt in (("Thrasios, Triton Hero", "Tymna the Weaver"), ("Kenrith, the Returned King", None)):
        r = engine.analyze(deck, cmd, 5, prt)
        for w, c, why, _ in r["swaps"]:
            if why and why[0].startswith("Al mazo le falta"):  # a quota never costs finishers, haymakers, cards it doesn't get
                assert w.card.name not in keep, (w.card.name, c.card.name, why[:1])
            assert effective_cmc(c.card, c.card.tags["roles"]) < 5, c.card.name  # cEDH: nothing that costs 5+


def test_finishers_are_a_role_and_the_plan_matches_the_cuts(db, engine, combos_loaded):
    # Lucas: "A Craterhoof no le encuentra un rol definido y es un finisher"; "si la app distingue una carta como parte
    # de un combo en el plan del mazo, ¿por qué me dice de cambiarla?"
    from collections import Counter
    from commander_builder.engine import pick_roles
    assert "wincon" in roles(db, "Craterhoof Behemoth") and "wipe" not in roles(db, "Coat of Arms")
    deck = Counter({n: 1 for n in ["Craterhoof Behemoth", "Thassa's Oracle", "Demonic Consultation", "Sol Ring",
                                    "Llanowar Elves", "Elvish Mystic", "Counterspell", "Brainstorm"]})
    deck.update({"Island": 30, "Forest": 30, "Swamp": 31})
    for b in (3, 4, 5):
        r = engine.analyze(deck, "Thrasios, Triton Hero", b, "Tymna the Weaver")
        for w, c, why, _ in r["swaps"]:
            if w.card.name == "Craterhoof Behemoth":
                assert "wincon" in pick_roles(c), (b, c.card.name)
        for p, why in r["weakest"]:
            if p.card.name == "Craterhoof Behemoth":
                assert not any("rol claro" in x for x in why), why
        cut = {p.card.name for p, *_ in r["cuts"]}
        plan = " ".join(r["plan"]["lines"])
        for n in cut:  # B3 cuts a piece to break a combo: the plan can't still say it wins with it
            assert not any(n in c.cards and " + ".join(c.cards) in plan for c in r["combos"]), (b, n, plan)
