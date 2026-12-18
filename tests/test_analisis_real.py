"""Analysis mode measured on Lucas' real decks (Lucas 7/12: "Dale" a medir el modo análisis).

tests/real/*.txt are his 14 Archidekt decks (folder 480969) and tests/real/coleccion.txt.gz the card names of his
collection (Archidekt 339484 + Deckbox 2638296), so the suggestions here are the ones he sees. Each suggestion the
analysis made on 7/12 was reviewed by hand as an experienced player and graded:
  bueno   a change a good player would actually make,
  dudoso  defensible, but not clearly better (Lucas: "mejor no sugerir nada que algo dudoso"),
  malo    a bad suggestion ("pavada"): cuts the plan, a stronger card, or brings a card that doesn't do the job.
The malos must never come back; the buenos are a floor, so the brakes don't end up suggesting nothing at all.
The general rules behind each fix are tested on every deck and bracket (test_*_invariant)."""
from __future__ import annotations

import gzip
import json
import re
from collections import Counter
from pathlib import Path

import pytest

from commander_builder.collection import Collection, parse_deck

REAL = Path(__file__).parent / "real"
DECKS = json.loads((REAL / "mazos.json").read_text())
FOLDER_BRACKET = {"Casual": 3, "High Power": 4, "cEDH": 5}

# (deck, bracket, sale, entra) -> verdict. "corte" = a Bracket 3 cut with its replacement.
VARA = {
    # Kess (B4): the commander recasts instants and sorceries: those are its plan
    ("kess", 4, "Cyclops Electromancer", "Bitter Triumph"): "bueno",
    ("kess", 4, "Barter in Blood", "Toxic Deluge"): "bueno",
    ("kess", 4, "Chain Lightning", "Swiftfoot Boots"): "malo",       # a cheap sorcery Kess recasts, for a quota
    ("kess", 4, "Glen Elendra Archmage", "Lightning Greaves"): "malo",
    # Admiral Brass (B3)
    ("admiral_brass", 3, "Evacuation", "Spiteful Banditry"): "dudoso",
    ("admiral_brass", 3, "Spell Pierce", "Foil"): "dudoso",
    ("admiral_brass", 3, "Rakdos Charm", "Liliana, Waker of the Dead"): "dudoso",
    ("admiral_brass", 3, "The Grim Captain's Locker", "Gamble"): "malo",  # pirate recursion for a random-discard tutor
    # Missy (B3)
    ("missy", 3, "By Force", "Urborg Panther"): "malo",              # Panther only kills a blocker, only finds one named card
    ("missy", 3, "Cyber Conversion", "Decadent Dragon // Expensive Taste"): "malo",
    ("missy", 3, "Unholy Annex // Ritual Chamber", "Cult of Skaro"): "malo",  # a sure draw engine for a random trigger
    ("missy", 3, "Nightscape Familiar", "Storm-Kiln Artist"): "dudoso",
    ("missy", 3, "Lose Focus", "Force of Will"): "bueno",
    ("missy", 3, "Skirk Alarmist", "Unable to Scream"): "malo",      # Missy's engine
    # Arabella (B3): counts creatures with power 2 or less
    ("arabella", 3, "Ragged Playmate", "Prying Blade"): "malo",      # a creature that counts, for an equipment
    ("arabella", 3, "Splitskin Doll", "Captain Lannery Storm"): "dudoso",
    ("arabella", 3, "Helping Hand", "Nahiri, the Harbinger"): "malo",  # Nahiri only tutors with her -8
    # Xavier Sal (B3)
    ("xavier_sal", 3, "Liliana Vess", "Urborg Panther"): "malo",
    ("xavier_sal", 3, "Regrowth", "Trading Post"): "dudoso",
    ("xavier_sal", 3, "Kenrith's Transformation", "Flaxen Intruder // Welcome Home"): "malo",  # creature removal for artifact removal
    ("xavier_sal", 3, "Costly Plunder", "Sharp-Eyed Rookie"): "dudoso",
    ("xavier_sal", 3, "Eviscerator's Insight", "Ulvenwald Mysteries"): "dudoso",
    ("xavier_sal", 3, "Golgari Signet", "Ashnod's Altar"): "bueno",
    ("xavier_sal", 3, "Simic Signet", "Pitiless Plunderer"): "dudoso",
    ("xavier_sal", 3, "Tip the Scales", "Mask of the Mimic"): "malo",  # Mask only finds a copy of a creature
    # Thrasios + Tymna (cEDH)
    ("thrasios", 5, "Wandering Archaic // Explore the Vastlands", "Narset, Parter of Veils"): "bueno",
    ("thrasios", 5, "Drana and Linvala", "Drannith Magistrate"): "bueno",
    ("thrasios", 5, "Memory Lapse", "Foil"): "dudoso",
    ("thrasios", 5, "Collector Ouphe", "Dauthi Voidwalker"): "dudoso",
    # Atla Palani (B4)
    ("atla_palani", 4, "Sweltering Suns", "Blasphemous Act"): "bueno",
    ("atla_palani", 4, "Rolling Earthquake", "Vandalblast"): "malo",  # a creature wipe for an artifact wipe
    ("atla_palani", 4, "Pyroclasm", "Wrath of God"): "dudoso",
    ("atla_palani", 4, "Wax // Wane", "Swords to Plowshares"): "bueno",
    ("atla_palani", 4, "Compost", "Sram, Senior Edificer"): "malo",  # no auras or equipment to cast
    ("atla_palani", 4, "Guttural Response", "Combustible Gearhulk"): "dudoso",
    ("atla_palani", 4, "Ancient Animus", "Sandstone Oracle"): "malo",  # a 7-drop for a 2-mana spell, to fill a quota
    ("atla_palani", 4, "Blossoming Defense", "Garruk's Horde"): "malo",
    # Winota (B4)
    ("winota", 4, "Blacksmith's Skill", "Swiftfoot Boots"): "bueno",
    ("winota", 4, "Marble Diamond", "Keeper of the Accord"): "dudoso",
    ("winota", 4, "Star Compass", "Captain Lannery Storm"): "bueno",
    ("winota", 4, "Boon of Safety", "Charming Prince"): "malo",      # protection for a value creature
    # Muldrotha (B4)
    ("muldrotha", 4, "Recycle", "Rhystic Study"): "bueno",
    ("muldrotha", 4, "Angel of Suffering", "Codex Shredder"): "dudoso",
    ("muldrotha", 4, "Alexi's Cloak", "Swiftfoot Boots"): "bueno",
    ("muldrotha", 4, "Life // Death", "Tortured Existence"): "bueno",
    ("muldrotha", 4, "Diplomatic Immunity", "Lightning Greaves"): "bueno",
    ("muldrotha", 4, "Teval's Judgment", "Mind Stone"): "malo",      # a graveyard engine, for a quota short by one
    # Chulane (B4)
    ("chulane", 4, "Abundance", "Solemn Simulacrum"): "dudoso",
    ("chulane", 4, "Mystical Dispute", "Counterspell"): "bueno",
    ("chulane", 4, "Force Spike", "Arcane Denial"): "bueno",
    ("chulane", 4, "Heritage Druid", "Sakura-Tribe Elder"): "dudoso",
    ("chulane", 4, "Capsize", "Path to Exile"): "bueno",
    ("chulane", 4, "Spell Snare", "An Offer You Can't Refuse"): "bueno",
    ("chulane", 4, "Oko, Thief of Crowns", "Insidious Fungus"): "malo",
    ("chulane", 4, "Winds of Abandon", "Aura Shards"): "malo",
    ("chulane", 4, "Reflector Mage", "The One Ring"): "malo",        # Chulane already draws: an on-plan creature for a quota
    ("chulane", 4, "Giant Killer // Chop Down", "Uro, Titan of Nature's Wrath"): "malo",
    # Azami (B4)
    ("azami", 4, "Supreme Inquisitor", "Mischievous Mystic"): "bueno",
    ("azami", 4, "Mystical Dispute", "Arcane Denial"): "bueno",
    ("azami", 4, "Capsize", "Aether Channeler"): "dudoso",
    ("azami", 4, "Long-Term Plans", "Mystical Tutor"): "bueno",
    ("azami", 4, "Blue Sun's Zenith", "Archmage Emeritus"): "dudoso",
    ("azami", 4, "Syncopate", "An Offer You Can't Refuse"): "bueno",
    ("azami", 4, "Helm of Awakening", "Swiftfoot Boots"): "malo",
    # Selvala (B4)
    ("selvala", 4, "Savage Swipe", "Reclamation Sage"): "malo",       # creature removal for artifact removal
    ("selvala", 4, "Exponential Growth", "Metalwork Colossus"): "dudoso",
    ("selvala", 4, "Back to Nature", "Chord of Calling"): "dudoso",
    ("selvala", 4, "Skullwinder", "Fierce Empath"): "dudoso",
    # Rowan (B4, big mana)
    ("rowan", 4, "Portent of Betrayal", "Aggravated Assault"): "dudoso",
    ("rowan", 4, "Goatnap", "Captivating Crew"): "bueno",
    ("rowan", 4, "Reckless Spite", "Aetherflux Reservoir"): "malo",   # two-for-one removal for a 50-life wincon
    ("rowan", 4, "Molten Collapse", "Vampiric Tutor"): "bueno",
    ("rowan", 4, "Bitter Reunion", "Hoarding Broodlord"): "malo",
    ("rowan", 4, "Apex of Power", "Rune-Scarred Demon"): "malo",
    ("rowan", 4, "Supernatural Stamina", "Toxic Deluge"): "dudoso",
    ("rowan", 4, "Grab the Prize", "Thran Dynamo"): "bueno",
    # Xyris (B4)
    ("xyris", 4, "Vicious Shadows", "Captain Lannery Storm"): "malo",  # the wheel deck's finisher
    ("xyris", 4, "Moss Diamond", "Sakura-Tribe Elder"): "bueno",
    ("xyris", 4, "Primal Amulet // Primal Wellspring", "Thought Vessel"): "dudoso",
    ("xyris", 4, "Ravenform", "Prismari Command"): "bueno",
    ("xyris", 4, "Fists of Flame", "Howling Mine"): "dudoso",
    ("xyris", 4, "Flood of Recollection", "Mystical Tutor"): "bueno",
    # second round (what came up once the first malos were gone)
    ("kess", 4, "Cecily, Haunted Mage", "Mystic Remora"): "dudoso",
    ("kess", 4, "Beacon Bolt", "Final Fortune"): "malo",             # removal for an extra turn that loses the game
    ("kess", 4, "Izzet Chemister", "Underworld Breach"): "bueno",
    ("kess", 4, "Judith, Carnage Connoisseur", "Firebrand Archer"): "dudoso",
    ("missy", 3, "By Force", "Furnace Celebration"): "dudoso",
    ("missy", 3, "Unholy Annex // Ritual Chamber", "Sai, Master Thopterist"): "dudoso",
    ("arabella", 3, "Ragged Playmate", "Bomat Courier"): "dudoso",
    ("arabella", 3, "Splitskin Doll", "Mimic Vat"): "malo",          # a creature Arabella counts, for an artifact
    ("arabella", 3, "Helping Hand", "Swords to Plowshares"): "bueno",
    ("xavier_sal", 3, "Eviscerator's Insight", "Benthic Biomancer"): "dudoso",
    ("xavier_sal", 3, "Liliana Vess", "Diabolic Intent"): "bueno",
    ("atla_palani", 4, "Rolling Earthquake", "Wrath of God"): "dudoso",
    ("atla_palani", 4, "Compost", "Growing Rites of Itlimoc // Itlimoc, Cradle of the Sun"): "bueno",
    ("muldrotha", 4, "Angel of Suffering", "Golgari Thug"): "dudoso",
    ("chulane", 4, "Abundance", "Selvala, Heart of the Wilds"): "malo",  # hands the opponents cards
    ("chulane", 4, "Heritage Druid", "Soul Warden"): "malo",          # both are "a cheap creature", nothing more
    ("rowan", 4, "Molten Collapse", "Chaos Warp"): "bueno",
    ("rowan", 4, "Bitter Reunion", "Vampiric Tutor"): "bueno",
    ("rowan", 4, "Apex of Power", "Hoarding Broodlord"): "malo",
    ("xyris", 4, "Vicious Shadows", "Mimic Vat"): "malo",
    ("xyris", 4, "Fists of Flame", "Selvala, Heart of the Wilds"): "dudoso",  # Xyris makes Snakes when opponents draw
    # third round
    ("kess", 4, "Goblin Dark-Dwellers", "Victimize"): "malo",       # Kess' spell recursion, for creature reanimation
    ("missy", 3, "Mana Leak", "Pact of Negation"): "bueno",
    ("atla_palani", 4, "Pyroclasm", "Vault 75: Middle School"): "malo",  # exiles the bombs Atla puts into play
    ("muldrotha", 4, "Frogify", "Plaguecrafter"): "bueno",
    ("chulane", 4, "Force Spike", "An Offer You Can't Refuse"): "bueno",
    ("chulane", 4, "Oko, Thief of Crowns", "Beast Within"): "malo",
    ("chulane", 4, "Spell Snare", "Negate"): "dudoso",
    ("chulane", 4, "Abundance", "Malcolm, Alluring Scoundrel"): "dudoso",
    ("azami", 4, "Mystical Dispute", "An Offer You Can't Refuse"): "bueno",
    ("azami", 4, "Syncopate", "Force of Will"): "bueno",
    ("rowan", 4, "Supernatural Stamina", "Hoarding Broodlord"): "malo",
    ("xyris", 4, "Vicious Shadows", "Hissing Iguanar"): "malo",
    ("kess", 4, "Glen Elendra Archmage", "Swiftfoot Boots"): "malo",
    ("xavier_sal", 3, "Kenrith's Transformation", "Final Vengeance"): "bueno",
    ("atla_palani", 4, "Pyroclasm", "Winds of Abandon"): "dudoso",
    ("chulane", 4, "Winds of Abandon", "Beast Within"): "dudoso",
}
# the other two brackets of each deck (what Lucas sees when he picks another target bracket), reviewed the same way
VARA.update({
    ('admiral_brass', 4, 'Coastal Piracy', 'Glint-Horn Buccaneer'): 'dudoso',
    ('admiral_brass', 4, 'Evacuation', 'Spiteful Banditry'): 'dudoso',
    ('admiral_brass', 5, 'Bident of Thassa', 'Mask of Memory'): 'dudoso',
    ('admiral_brass', 5, 'Coastal Piracy', 'Daring Saboteur'): 'dudoso',
    ('admiral_brass', 5, 'Evacuation', 'Force of Despair'): 'dudoso',
    ('admiral_brass', 5, "The Grim Captain's Locker", 'Liliana, Waker of the Dead'): 'dudoso',
    ('arabella', 4, 'Doomed Artisan', 'Adeline, Resplendent Cathar'): 'dudoso',
    ('arabella', 5, "Boss's Chauffeur", 'Rally for the Throne'): 'dudoso',
    ('arabella', 5, 'Citywide Bust', 'Path of Mettle // Metzali, Tower of Triumph'): 'malo',
    ('arabella', 5, 'Siege-Gang Commander', 'Akroan Crusader'): 'dudoso',
    ('atla_palani', 3, 'Ancient Animus', 'Swords to Plowshares'): 'bueno',
    ('atla_palani', 3, 'Ashes of the Abhorrent', 'Flamescroll Celebrant // Revel in Silence'): 'dudoso',
    ('atla_palani', 3, 'Guttural Response', 'Brown Ouphe'): 'dudoso',
    ('atla_palani', 3, 'Pyroclasm', 'Blasphemous Act'): 'bueno',
    ('atla_palani', 3, 'Rolling Earthquake', 'Spiteful Banditry'): 'dudoso',
    ('atla_palani', 3, 'Sweltering Suns', 'Path of Mettle // Metzali, Tower of Triumph'): 'dudoso',
    ('atla_palani', 5, 'Compost', 'The Queen of Dale'): 'dudoso',
    ('atla_palani', 5, "Kenrith's Transformation", 'Swords to Plowshares'): 'bueno',
    ('atla_palani', 5, 'Pyroclasm', 'Inflame'): 'dudoso',
    ('atla_palani', 5, 'Rolling Earthquake', 'Fire Magic'): 'dudoso',
    ('atla_palani', 5, 'Sweltering Suns', 'Path of Mettle // Metzali, Tower of Triumph'): 'dudoso',
    ('azami', 3, 'Capsize', 'Sinister Concierge'): 'malo',
    ('azami', 3, 'Disallow', 'Malevolent Hermit // Benevolent Geist'): 'dudoso',
    ('azami', 3, 'Helm of Awakening', 'Deranged Assistant'): 'dudoso',
    ('azami', 3, 'Long-Term Plans', 'Trophy Mage'): 'dudoso',
    ('azami', 3, 'Mystical Dispute', 'Cursecatcher'): 'dudoso',
    ('azami', 3, 'Prismatic Lens', 'Pillar of Origins'): 'dudoso',
    ('azami', 5, "Blue Sun's Zenith", 'Ingenious Mastery'): 'dudoso',
    ('azami', 5, 'Capsize', 'Suspend'): 'dudoso',
    ('azami', 5, 'Disallow', 'Foil'): 'dudoso',
    ('azami', 5, 'Mystical Dispute', 'Force of Will'): 'bueno',
    ('azami', 5, 'Supreme Inquisitor', 'Mischievous Mystic'): 'bueno',
    ('azami', 5, 'Syncopate', 'Force of Negation'): 'bueno',
    ('chulane', 3, 'Abundance', 'Ice-Fang Coatl'): 'dudoso',
    ('chulane', 3, 'Capsize', 'Volatile Stormdrake'): 'dudoso',
    ('chulane', 3, 'Mystical Dispute', 'Counterspell'): 'bueno',
    ('chulane', 3, 'Oko, Thief of Crowns', 'Aether Channeler'): 'malo',
    ('chulane', 3, 'Weathered Runestone', "Kataki, War's Wage"): 'dudoso',
    ('chulane', 3, 'Winds of Abandon', 'Mistmeadow Witch'): 'malo',
    ('chulane', 5, 'Capsize', 'Path to Exile'): 'bueno',
    ('chulane', 5, 'Linvala, Keeper of Silence', 'Drannith Magistrate'): 'dudoso',
    ('chulane', 5, 'Mystical Dispute', 'Force of Will'): 'bueno',
    ('chulane', 5, 'Oko, Thief of Crowns', 'Universal Solvent'): 'malo',
    ('chulane', 5, 'Tatyova, Benthic Druid', 'Mystic Remora'): 'dudoso',
    ('chulane', 5, 'Winds of Abandon', 'Suspend'): 'dudoso',
    ('kess', 3, 'Barter in Blood', 'Sickening Dreams'): 'dudoso',
    ('kess', 3, 'Beacon Bolt', 'Wail of the Forgotten'): 'dudoso',
        ('kess', 5, 'Academy Elite', 'Necropotence'): 'dudoso',
    ('kess', 5, 'Barter in Blood', 'Fire Magic'): 'dudoso',
    ('kess', 5, 'Cyclops Electromancer', 'Necrotic Wound'): 'dudoso',
    ('kess', 5, 'Glen Elendra Archmage', 'Force of Will'): 'bueno',
    ('kess', 5, 'Izzet Chemister', 'Underworld Breach'): 'bueno',
    ('kess', 5, 'Judith, Carnage Connoisseur', 'Monastery Swiftspear'): 'malo',
    ('missy', 4, 'By Force', 'Chaos Warp'): 'bueno',
    ('missy', 4, 'Lose Focus', 'Counterspell'): 'bueno',
    ('missy', 4, 'Relic of Sauron', 'Deadly Dispute'): 'bueno',
    ('missy', 4, 'Shimmer Dragon', 'Plumb the Forbidden'): 'dudoso',
    ('missy', 5, 'Archfiend of Depravity', 'Ashnod, Flesh Mechanist'): 'malo',
    ('missy', 5, 'By Force', 'Suspend'): 'dudoso',
    ('missy', 5, 'Ensnared by the Mara', 'Davros, Dalek Creator'): 'dudoso',
    ('missy', 5, 'Reaper from the Abyss', "Betrayer's Bargain"): 'dudoso',
    ('missy', 5, 'Relic of Sauron', 'Deadly Dispute'): 'bueno',
    ('missy', 5, 'Shimmer Dragon', 'Orcish Bowmasters'): 'dudoso',
    ('muldrotha', 3, 'Diplomatic Immunity', 'Swiftfoot Boots'): 'bueno',
    ('muldrotha', 3, 'Eaten by Piranhas', 'Throne of the Grim Captain // The Grim Captain'): 'dudoso',
    ('muldrotha', 3, 'Frogify', 'Liliana, Waker of the Dead'): 'dudoso',
    ('muldrotha', 3, 'Memory Lapse', 'Foil'): 'dudoso',
    ('muldrotha', 3, 'Recycle', 'Search for Azcanta // Azcanta, the Sunken Ruin'): 'bueno',
    ('muldrotha', 5, 'Diplomatic Immunity', 'Mystical Tutor'): 'bueno',
    ('muldrotha', 5, 'Frogify', 'Vampiric Tutor'): 'bueno',
    ('muldrotha', 5, 'Hostage Taker', 'Universal Solvent'): 'malo',
    ('muldrotha', 5, 'Recycle', 'Necropotence'): 'malo',
    ('muldrotha', 5, 'Underrealm Lich', 'Bag of Holding'): 'malo',
    ('rowan', 3, 'Apex of Power', "Bolas's Citadel"): 'dudoso',
    ('rowan', 3, 'Bitter Reunion', 'Demonic Tutor'): 'bueno',
    ('rowan', 3, 'Light Up the Stage', 'The One Ring'): 'dudoso',
    ('rowan', 3, 'Molten Collapse', 'Electrodominance'): 'dudoso',
    ('rowan', 3, 'Pestilence', 'Toxic Deluge'): 'dudoso',
    ('rowan', 3, 'The Lord of Pain', 'Vampiric Tutor'): 'bueno',
    ('rowan', 5, 'Apex of Power', "Bolas's Citadel"): 'bueno',
    ('rowan', 5, 'Defiler of Flesh', 'Killing Wave'): 'dudoso',
    ('rowan', 5, 'Malevolent Whispers', 'Captivating Crew'): 'bueno',
    ('rowan', 5, 'Pestilence', 'Force of Despair'): 'dudoso',
    ('rowan', 5, 'Portent of Betrayal', 'Aggravated Assault'): 'dudoso',
    ('rowan', 5, 'The Lord of Pain', 'Vampiric Tutor'): 'bueno',
    ('selvala', 3, 'Back to Nature', 'Flaxen Intruder // Welcome Home'): 'dudoso',
    ('selvala', 5, 'Acidic Slime', 'Reclamation Sage'): 'bueno',
    ('selvala', 5, 'Back to Nature', 'Chord of Calling'): 'dudoso',
    ('selvala', 5, 'Exponential Growth', 'Hero of Leina Tower'): 'malo',
    ('thrasios', 3, 'Delay', 'Dissolve'): 'dudoso',
    ('thrasios', 3, 'Drana and Linvala', 'Azor, the Lawbringer'): 'dudoso',
    ('thrasios', 3, 'Memory Lapse', 'Counterspell'): 'bueno',
    ('thrasios', 4, 'Delay', 'Negate'): 'dudoso',
    ('thrasios', 4, 'Drana and Linvala', 'Propaganda'): 'dudoso',
    ('thrasios', 4, 'Memory Lapse', 'Counterspell'): 'bueno',
    ('winota', 3, 'Cursed Totem', 'Tomik, Distinguished Advokist'): 'malo',
    ('winota', 3, 'Fire Diamond', 'Captain Lannery Storm'): 'bueno',
    ('winota', 3, 'Marble Diamond', 'Keeper of the Accord'): 'dudoso',
    ('winota', 3, 'Rest in Peace', 'Tocatli Honor Guard'): 'dudoso',
    ('winota', 3, 'Star Compass', 'Brazen Freebooter'): 'dudoso',
    ('winota', 3, 'Wheel of Misfortune', 'The Queen of Dale'): 'dudoso',
    ('winota', 5, 'Marble Diamond', 'Lotus Petal'): 'bueno',
    ('winota', 5, 'Michiko Konda, Truth Seeker', 'Inquisitive Puppet'): 'dudoso',
    ('winota', 5, 'Star Compass', 'Giant Killer // Chop Down'): 'bueno',
    ('winota', 5, 'Wheel of Misfortune', 'The Queen of Dale'): 'dudoso',
    ('xavier_sal', 4, 'Bramble Sovereign', 'Blasting Station'): 'dudoso',
    ('xavier_sal', 4, 'Liliana Vess', "Tamiyo's Journal"): 'dudoso',
    ('xavier_sal', 4, 'Noosegraf Mob', 'Clown Car'): 'dudoso',
    ('xavier_sal', 4, 'Rite of Belzenlok', 'The Raven Man'): 'dudoso',
    ('xavier_sal', 4, 'Sinister Concierge', 'Grave Pact'): 'dudoso',
    ('xavier_sal', 5, 'Altered Ego', 'Clown Car'): 'dudoso',
    ('xavier_sal', 5, 'Liliana Vess', 'Fauna Shaman'): 'bueno',
    ('xavier_sal', 5, 'Nemata, Primeval Warden', 'Sharp-Eyed Rookie'): 'dudoso',
    ('xavier_sal', 5, 'Noosegraf Mob', 'Venser, Corpse Puppet'): 'dudoso',
    ('xavier_sal', 5, 'Persistent Constrictor', 'Nest of Scarabs'): 'dudoso',
    ('xavier_sal', 5, 'Rite of Belzenlok', "Sorcerer's Broom"): 'dudoso',
    ('xyris', 3, 'Moss Diamond', 'Captain Lannery Storm'): 'dudoso',
    ('xyris', 3, 'Primal Amulet // Primal Wellspring', 'Sakura-Tribe Elder'): 'bueno',
    ('xyris', 3, 'Ravenform', 'Scalding Viper // Steam Clean'): 'dudoso',
    ('xyris', 3, 'Sky Diamond', 'Prying Blade'): 'dudoso',
    ('xyris', 5, 'Flood of Recollection', 'Mystical Tutor'): 'bueno',
    ('xyris', 5, 'Primal Amulet // Primal Wellspring', 'Crop Rotation'): 'malo',
    ('xyris', 5, 'Ravenform', 'Suspend'): 'dudoso',
})
VARA.update({  # fourth round
    ('kess', 3, 'Izzet Chemister', 'Songs of the Damned'): 'dudoso',
    ('kess', 5, 'Judith, Carnage Connoisseur', 'Firebrand Archer'): 'dudoso',
    ('kess', 5, 'Academy Elite', 'Fervent Mastery'): 'dudoso',
    ('missy', 5, 'Shimmer Dragon', 'Davros, Dalek Creator'): 'dudoso',
    ('missy', 5, 'Relic of Sauron', "Bolas's Citadel"): 'dudoso',
    ('missy', 5, 'Toxic Deluge', 'Cyclonic Rift'): 'dudoso',
    ('missy', 5, 'By Force', 'Mystical Tutor'): 'bueno',
    ('arabella', 5, 'Citywide Bust', 'Blazing Volley'): 'dudoso',
    ('xavier_sal', 3, 'Liliana Vess', "Tamiyo's Journal"): 'dudoso',
    ('xavier_sal', 5, 'Bramble Sovereign', 'Blasting Station'): 'dudoso',
    ('atla_palani', 5, 'Rolling Earthquake', 'Blazing Volley'): 'dudoso',
    ('atla_palani', 5, 'Pyroclasm', 'Fire Magic'): 'dudoso',
    ('winota', 3, 'Cursed Totem', 'Cheering Fanatic'): 'malo',
    ('winota', 3, 'Rest in Peace', 'Aven Mindcensor'): 'dudoso',
    ('muldrotha', 5, 'Recycle', 'Rhystic Study'): 'bueno',
    ('muldrotha', 5, 'Underrealm Lich', 'Search for Azcanta // Azcanta, the Sunken Ruin'): 'dudoso',
    ('muldrotha', 5, 'Hostage Taker', 'Explosive Apparatus'): 'malo',
    ('chulane', 3, 'Winds of Abandon', 'Aether Channeler'): 'dudoso',
    ('chulane', 5, 'Abundance', 'Opt'): 'dudoso',
    ('azami', 3, 'Capsize', 'Aether Channeler'): 'dudoso',
    ('azami', 5, 'Sower of Temptation', 'Ingenious Prodigy'): 'dudoso',
    ('selvala', 4, 'Ravaging Riftwurm', 'Ancient Stone Idol'): 'dudoso',
    ('rowan', 5, 'Defiler of Flesh', 'Aetherflux Reservoir'): 'dudoso',
    ('xyris', 5, 'Primal Amulet // Primal Wellspring', 'Birds of Paradise'): 'bueno',
})
VARA.update({  # fifth round
    ('kess', 5, 'Academy Elite', 'Search for Azcanta // Azcanta, the Sunken Ruin'): 'dudoso',
    ('xavier_sal', 4, 'Liliana Vess', 'Diabolic Intent'): 'bueno',
    ('xavier_sal', 5, 'Liliana Vess', 'Mystical Tutor'): 'bueno',
    ('winota', 3, 'Cursed Totem', 'Aven Mindcensor'): 'dudoso',
    ('winota', 3, 'Rest in Peace', 'Rampaging Ferocidon'): 'dudoso',
    ('muldrotha', 5, 'Hostage Taker', 'Seal of Removal'): 'malo',
    ('azami', 5, "Blue Sun's Zenith", 'Skullclamp'): 'dudoso',
})
VARA.update({  # sixth round
    ('kess', 3, 'Beacon Bolt', "Liliana's Triumph"): 'dudoso',
    ('muldrotha', 5, 'Hostage Taker', 'Throne of the Grim Captain // The Grim Captain'): 'dudoso',
    ('chulane', 3, 'Winds of Abandon', 'Path to Exile'): 'dudoso',
})
VARA.update({  # seventh round
    # a role-less plan piece for one that only shares the word "graveyard" (Kess recasts spells; Ashnod eats creatures)
    ("kess", 5, "Izzet Chemister", "Ashnod, Flesh Mechanist"): "malo",
    ("missy", 4, "Shimmer Dragon", "Cult of Skaro"): "dudoso",
    ("missy", 5, "Shimmer Dragon", "Cult of Skaro"): "dudoso",
    ("xavier_sal", 4, "Noosegraf Mob", "Venser, Corpse Puppet"): "dudoso",
    # a quota never costs the deck a planeswalker
    ("chulane", 5, "Oko, Thief of Crowns", "Lotus Petal"): "malo",
    ("rowan", 3, "Molten Collapse", "Vampiric Tutor"): "dudoso",
    ("rowan", 3, "The Lord of Pain", "Demonic Tutor"): "dudoso",
    ("rowan", 4, "Bitter Reunion", "Demonic Tutor"): "dudoso",
    ("missy", 3, "By Force", "Tamiyo's Journal"): "dudoso",
    ("missy", 4, "By Force", "Diabolic Intent"): "bueno",  # an off-plan sorcery for a sacrifice tutor in an aristocrats deck
})
VARA.update({  # eighth round (8/12): B3 and cEDH measured against hand-built lists moved the B3/B5 proposals
    ("admiral_brass", 3, "Coastal Piracy", "Glint-Horn Buccaneer"): "dudoso",
    ("arabella", 3, "Doomed Artisan", "Adeline, Resplendent Cathar"): "dudoso",
    ("arabella", 5, "Citywide Bust", "Gamble"): "dudoso",
    ("atla_palani", 3, "Ashes of the Abhorrent", "Silence"): "dudoso",
    ("atla_palani", 3, "Compost", "Growing Rites of Itlimoc // Itlimoc, Cradle of the Sun"): "dudoso",
    ("atla_palani", 3, "Pyroclasm", "Winds of Abandon"): "dudoso",
    ("atla_palani", 3, "Rolling Earthquake", "Blasphemous Act"): "bueno",
    ("atla_palani", 3, "Sweltering Suns", "Spiteful Banditry"): "dudoso",
    ("atla_palani", 3, "Wax // Wane", "Swords to Plowshares"): "bueno",
    ("atla_palani", 5, "Ancient Animus", "Lightning Bolt"): "dudoso",
    ("atla_palani", 5, "Pyroclasm", "Winds of Abandon"): "dudoso",
    ("atla_palani", 5, "Rolling Earthquake", "Path of Mettle // Metzali, Tower of Triumph"): "dudoso",
    ("atla_palani", 5, "Sweltering Suns", "Blazing Volley"): "dudoso",
    ("azami", 3, "Helm of Awakening", "Hedron Archive"): "dudoso",
    ("azami", 3, "Supreme Inquisitor", "Mischievous Mystic"): "dudoso",
    ("azami", 3, "Syncopate", "An Offer You Can't Refuse"): "bueno",
    ("chulane", 3, "Force Spike", "An Offer You Can't Refuse"): "bueno",
    ("chulane", 3, "Spell Snare", "Siren Stormtamer"): "dudoso",
    ("chulane", 5, "Capsize", "Cyclonic Rift"): "bueno",
    ("chulane", 5, "Winds of Abandon", "Path to Exile"): "bueno",
    ("kess", 5, "Academy Elite", "Windfall"): "bueno",
    ("kess", 5, "Barter in Blood", "Toxic Deluge"): "bueno",
    ("kess", 5, "Cyclops Electromancer", "Bitter Triumph"): "bueno",
    ("missy", 3, "By Force", "Diabolic Intent"): "bueno",
    ("missy", 3, "Lose Focus", "Counterspell"): "bueno",
    ("missy", 5, "Reaper from the Abyss", "Bone Shards"): "dudoso",
    ("muldrotha", 3, "Alexi's Cloak", "Swiftfoot Boots"): "bueno",
    ("muldrotha", 3, "Diplomatic Immunity", "Lightning Greaves"): "bueno",
    ("muldrotha", 3, "Eaten by Piranhas", "Plaguecrafter"): "dudoso",
    ("muldrotha", 3, "Life // Death", "Nyx Weaver"): "dudoso",
    ("muldrotha", 5, "Alexi's Cloak", "Vampiric Tutor"): "dudoso",
    ("rowan", 3, "Apex of Power", "The One Ring"): "dudoso",
    ("rowan", 5, "Bitter Reunion", "Demonic Tutor"): "dudoso",
    ("rowan", 5, "Molten Collapse", "Vendetta"): "dudoso",
    ("thrasios", 3, "Collector Ouphe", "Ranger-Captain of Eos"): "dudoso",
    ("thrasios", 3, "Drana and Linvala", "Silence"): "dudoso",
    ("thrasios", 5, "Drana and Linvala", "Narset, Parter of Veils"): "dudoso",
    ("thrasios", 5, "Golgari Signet", "Dark Ritual"): "dudoso",  # a rock for a one-shot
    ("thrasios", 5, "Simic Signet", "Wild Growth"): "bueno",
    # 9/12: Malcolm now reads as ramp (a Pirate that makes its own Treasures), so the weakest mana piece changed
    ("thrasios", 5, "Golgari Signet", "Utopia Sprawl"): "bueno",  # same family as Simic Signet → Wild Growth
    ("thrasios", 5, "Simic Signet", "Utopia Sprawl"): "bueno",
    ("thrasios", 5, "Golgari Signet", "Wild Growth"): "bueno",
    ("thrasios", 5, "Malcolm, Keen-Eyed Navigator", "Wild Growth"): "dudoso",  # he may play it on purpose
    ("thrasios", 5, "Malcolm, Keen-Eyed Navigator", "Dark Ritual"): "malo",  # repeatable mana for a one-shot
    ("thrasios", 5, "Wandering Archaic // Explore the Vastlands", "Silence"): "dudoso",
    ("winota", 3, "Blacksmith's Skill", "Mother of Runes"): "bueno",
    ("winota", 5, "Blacksmith's Skill", "Path to Exile"): "dudoso",
    ("winota", 5, "Star Compass", "Deflecting Swat"): "dudoso",
    ("xavier_sal", 3, "Costly Plunder", "Sai, Master Thopterist"): "dudoso",
    ("xavier_sal", 3, "Eviscerator's Insight", "Deadly Dispute"): "bueno",
    ("xavier_sal", 5, "Liliana Vess", "Vampiric Tutor"): "bueno",
    ("xyris", 3, "Fire Diamond", "Captain Lannery Storm"): "dudoso",
    ("xyris", 3, "Primal Amulet // Primal Wellspring", "Phyrexian Altar"): "dudoso",
    ("xyris", 3, "Ravenform", "Prismari Command"): "dudoso",
    ("xyris", 4, "Moss Diamond", "Phyrexian Altar"): "dudoso",
    ("xyris", 4, "Primal Amulet // Primal Wellspring", "Sakura-Tribe Elder"): "bueno",
})
VARA.update({  # ninth round (11/12): weak categories (Lucas: "que ofrezca reemplazos en las categorías flojas… solo
    # para reemplazar cartas flojas, y con card draw bueno, no cosas chotas"). What's missing now comes before an
    # optional upgrade of the same weak card (Star Compass → card draw in a Winota with 2 of 10, not → Lannery Storm)
    ("admiral_brass", 4, "Evacuation", "Swiftfoot Boots"): "dudoso",
    ("admiral_brass", 5, "Evacuation", "Swiftfoot Boots"): "dudoso",
    ("atla_palani", 3, "Sweltering Suns", "Vanquisher's Banner"): "dudoso",
    ("atla_palani", 3, "Rolling Earthquake", "The Queen of Dale"): "bueno",
    ("atla_palani", 4, "Sweltering Suns", "Ohran Frostfang"): "dudoso",     # Atla doesn't attack much
    ("atla_palani", 4, "Rolling Earthquake", "Idol of Oblivion"): "bueno",  # Atla makes an Egg token every turn
    ("atla_palani", 5, "Sweltering Suns", "The One Ring"): "bueno",
    ("winota", 3, "Star Compass", "Paladin Elizabeth Taggerdy"): "bueno",
    ("winota", 3, "Blacksmith's Skill", "Skullclamp"): "bueno",
    ("winota", 4, "Blacksmith's Skill", "The Queen of Dale"): "bueno",
    ("winota", 4, "Star Compass", "Skullclamp"): "bueno",
    ("azami", 3, "Helm of Awakening", "Laboratory Maniac"): "bueno",       # Azami draws a card per Wizard
    ("azami", 4, "Long-Term Plans", "Laboratory Maniac"): "bueno",
    ("rowan", 3, "The Lord of Pain", "Toxic Deluge"): "bueno",
    ("rowan", 5, "Pestilence", "Vampiric Tutor"): "bueno",
    ("rowan", 5, "The Lord of Pain", "Gamble"): "dudoso",
    ("winota", 4, "Blacksmith's Skill", "Path to Exile"): "bueno",         # 2 of 10 interaction
    ("winota", 4, "Star Compass", "Giant Killer // Chop Down"): "bueno",   # a Human that removes
    # a cantrip or a rummage offered as card draw would be "cosas chotas"
    ("atla_palani", 4, "Sweltering Suns", "Mind Stone"): "malo",
    ("atla_palani", 4, "Rolling Earthquake", "Birgi, God of Storytelling // Harnfel, Horn of Bounty"): "malo",
    ("atla_palani", 4, "Sweltering Suns", "Faithless Looting"): "malo",
    # a card we don't know a job for isn't cut for a quota (Bedlam is Arabella's plan, Opposition is Xyris')
    ("arabella", 3, "Bedlam", "Gamble"): "malo",
    ("xyris", 4, "Opposition", "Mystical Tutor"): "malo",
    ("winota", 4, "Raise the Alarm", "The Queen of Dale"): "malo",
})
# Bracket 3 cuts: the cut is required, the replacement offered with it has to make sense too
VARA_CORTES = {
    ("kess", "Archmage Emeritus", "Daretti, Scrap Savant"): "malo",
    ("thrasios", "Thassa's Oracle", "Brainstorm"): "malo",
    ("thrasios", "Notion Thief", "House Guildmage"): "malo",
    ("thrasios", "Cyclonic Rift", "Charming Prince"): "malo",
    ("thrasios", "Mystical Tutor", "Mask of the Mimic"): "malo",
    ("thrasios", "Vampiric Tutor", "Tamiyo's Journal"): "malo",
    ("thrasios", "Opposition Agent", "Azor, the Lawbringer"): "malo",
    ("atla_palani", "Gamble", "Protean Hulk"): "malo",
    ("atla_palani", "Kiki-Jiki, Mirror Breaker", "It That Betrays"): "malo",
    ("atla_palani", "Splinter Twin", "Artisan of Kozilek"): "malo",
    ("winota", "Catastrophe", "Tomik, Distinguished Advokist"): "malo",
    ("muldrotha", "The Gitrog Monster", "Search for Azcanta // Azcanta, the Sunken Ruin"): "dudoso",  # both dig and fill the graveyard
    ("muldrotha", "Hermit Druid", "Liliana, Waker of the Dead"): "malo",
    ("chulane", "Intruder Alarm", "Azor, the Lawbringer"): "malo",
    ("azami", "Back to Basics", "Vedalken Humiliator"): "malo",
    ("azami", "Isochron Scepter", "Benthic Biomancer"): "malo",
    ("azami", "Dramatic Reversal", "Sinister Concierge"): "malo",
    ("azami", "Ghostly Flicker", "Laboratory Maniac"): "malo",
    ("xyris", "Brallin, Skyshark Rider", "Seshiro the Anointed"): "malo",
    ("xyris", "Curiosity", "Gallia of the Endless Dance"): "malo",
    ("kess", "Archmage Emeritus", "Professor Onyx"): "dudoso",
    ("thrasios", "Opposition Agent", "House Guildmage"): "malo",
    ("thrasios", "Notion Thief", "Azor, the Lawbringer"): "malo",
    ("thrasios", "Demonic Tutor", "Chord of Calling"): "dudoso",
    ("thrasios", "Cyclonic Rift", "Perilous Voyage"): "bueno",
    ("thrasios", "Smothering Tithe", "Treasure Map // Treasure Cove"): "dudoso",
    ("thrasios", "Mystical Tutor", "Whir of Invention"): "dudoso",
    ("thrasios", "Worldly Tutor", "Wishclaw Talisman"): "malo",
    ("thrasios", "Rhystic Study", "Brainstorm"): "dudoso",
    ("thrasios", "Vampiric Tutor", "Sterling Grove"): "malo",
    ("thrasios", "The One Ring", "Ingenious Mastery"): "dudoso",
    ("atla_palani", "Gamble", "Ranger-Captain of Eos"): "bueno",
    ("muldrotha", "Demonic Consultation", "Divining Witch"): "dudoso",
    ("chulane", "Seedborn Muse", "Solemn Simulacrum"): "dudoso",
    ("chulane", "Intruder Alarm", "Kataki, War's Wage"): "malo",
    ("azami", "Ghostly Flicker", "Sinister Concierge"): "malo",
    ("xyris", "Keen Sense", "Ophidian"): "dudoso",
    ("xyris", "Curiosity", "Archmage's Charm"): "dudoso",
    ("kess", "Archmage Emeritus", "Desperate Ravings"): "malo",      # a draw engine for a one-shot
    ("atla_palani", "Gamble", "Fauna Shaman"): "bueno",
    ("muldrotha", "Demonic Consultation", "Traverse the Ulvenwald"): "bueno",
    ("xyris", "Keen Sense", "Bitter Reunion"): "dudoso",
    ("xyris", "Curiosity", "Sharp-Eyed Rookie"): "malo",
    ("xyris", "Keen Sense", "Sharp-Eyed Rookie"): "malo",
    ("xyris", "Curiosity", "Curious Obsession"): "bueno",
    ("thrasios", "Rhystic Study", "Demonic Lore"): "dudoso",
    ("thrasios", "The One Ring", "Search for Azcanta // Azcanta, the Sunken Ruin"): "dudoso",
    ("kess", "Archmage Emeritus", "Jeskai Elder"): "dudoso",
    ("thrasios", "The One Ring", "They Came from the Pipes"): "malo",
    ("xyris", "Keen Sense", "Curious Obsession"): "bueno",
    ("muldrotha", "The Gitrog Monster", "Taigam, Sidisi's Hand"): "dudoso",
    ("xyris", "Curiosity", "Mask of Memory"): "dudoso",
    ("thrasios", "The One Ring", "Skullclamp"): "dudoso",
    ("xyris", "Keen Sense", "Mask of Memory"): "dudoso",
}
MIN_BUENOS = 58  # measured 61 (11/12, weak categories; 8/12 also 61, on newer card data 58), minus a small margin
MAX_SWAPS = 6   # optional upgrades. Lucas: "traerme cosas que no había considerado, no rehacer mi mazo"
MAX_GAP_SWAPS = 4  # changes that fill a weak category (engine.MAX_GAP_ROWS)


@pytest.fixture(scope="module")
def lucas(db, combos_loaded):
    from commander_builder.engine import Engine
    col = Collection(db)
    with gzip.open(REAL / "coleccion.txt.gz", "rt") as f:
        col.add(Counter({n: 1 for n in f.read().split("\n") if n}))
    return Engine(db, col, log=lambda m: None)


@pytest.fixture(scope="module")
def analyses(db, lucas):
    out = {}
    for key in DECKS:
        deck, named = parse_deck((REAL / f"{key}.txt").read_text())
        named = [db.get(n).name for n in named if db.get(n)]
        cmd, partner = (named + [None, None])[:2]
        for b in (3, 4, 5):
            out[key, b] = lucas.analyze(deck, cmd, b, partner)
    return out


def _bracket(key):
    return FOLDER_BRACKET.get(DECKS[key]["folder"], 4)


def suggested(analyses):
    s = {}
    for (key, b), a in analyses.items():
        for w, c, *_ in a["swaps"]:
            s[key, b, w.card.name, c.card.name] = True
    return s


def test_no_bad_swaps(analyses):
    s = suggested(analyses)
    back = [k for k, v in VARA.items() if v == "malo" and k in s]
    assert not back, back


def test_no_bad_cut_replacements(analyses):
    back = []
    for key in DECKS:
        for p, why, rep in analyses[key, 3]["cuts"]:
            if rep and VARA_CORTES.get((key, p.card.name, rep.card.name)) == "malo":
                back.append((key, p.card.name, rep.card.name))
    assert not back, back


def test_good_swaps_kept(analyses):
    s = suggested(analyses)
    kept = [k for k, v in VARA.items() if v == "bueno" and k in s]
    print("BUENOS", len(kept), "de", sum(v == "bueno" for v in VARA.values()))
    assert len(kept) >= MIN_BUENOS, sorted(set(k for k, v in VARA.items() if v == "bueno") - set(kept))


# ---- general rules, on every deck and every bracket ---------------------------------------------------------------
def test_every_swap_says_why_the_new_card(analyses):
    for (key, b), a in analyses.items():
        for w, c, why, better in a["swaps"]:
            assert better and all(better), (key, b, w.card.name, c.card.name)


def test_few_swaps_and_few_quota_swaps(analyses):
    for (key, b), a in analyses.items():
        gap = [(w, c) for w, c, why, _ in a["swaps"] if why and why[0].startswith("Al mazo le falta")]
        assert len(a["swaps"]) - len(gap) <= MAX_SWAPS, (key, b, len(a["swaps"]))
        assert len(gap) <= MAX_GAP_SWAPS, (key, b, [(w.card.name, c.card.name) for w, c in gap])
        for w, c in gap:
            assert w.synergy <= 0, (key, b, w.card.name, "on-plan card cut for a quota")


def test_swaps_keep_the_curve_and_what_removal_hits(analyses):
    from commander_builder.engine import effective_cmc, hits_creatures, pick_roles
    for (key, b), a in analyses.items():
        for w, c, why, _ in a["swaps"]:
            ctx = (key, b, w.card.name, c.card.name)
            if not ("haymaker" in w.reasons and "haymaker" in c.reasons):
                assert effective_cmc(c.card, c.card.tags["roles"]) <= effective_cmc(w.card, w.card.tags["roles"]) + 2, ctx
            if pick_roles(w) & {"interaction", "wipe"} and hits_creatures(w.card):
                assert hits_creatures(c.card) or not pick_roles(c) & {"interaction", "wipe"}, ctx
            assert w.card.tags["power"] <= c.card.tags["power"] + 1.0, ctx  # a clearly stronger card isn't cut for synergy


def test_role_less_plan_pieces_only_go_for_plan_pieces(analyses):
    # Skirk Alarmist (Missy), Ragged Playmate (Arabella), Vicious Shadows (Xyris): no role we know of, but they are
    # the plan. They only make room for another card of the plan, never for a generic ramp or removal spell.
    from commander_builder.engine import card_family, pick_roles
    for (key, b), a in analyses.items():
        for w, c, why, _ in a["swaps"]:
            if why and why[0].startswith("Al mazo le falta"):
                continue
            if not pick_roles(w) - {"wincon"} and w.synergy > 0:
                assert not pick_roles(c) - {"wincon"}, (key, b, w.card.name, c.card.name)
                assert card_family(c.card) == card_family(w.card) and c.synergy >= w.synergy + 0.5, (key, b, w.card.name, c.card.name)


def test_cut_replacements_do_the_same_job(analyses):
    from commander_builder.engine import card_family, effective_cmc, roles_of
    for key in DECKS:
        for p, why, rep in analyses[key, 3]["cuts"]:
            if not rep:
                continue
            ctx = (key, p.card.name, rep.card.name)
            assert roles_of(p.card) - {"wincon", "land", "stax"} & roles_of(rep.card), ctx
            assert effective_cmc(rep.card, rep.card.tags["roles"]) <= effective_cmc(p.card, p.card.tags["roles"]) + 1, ctx
            assert card_family(rep.card) == card_family(p.card), ctx


# ---- what each card does --------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["Urborg Panther", "Mask of the Mimic", "Nahiri, the Harbinger"])
def test_narrow_or_ultimate_searches_are_not_tutors(db, name):
    # a card NAMED Spirit of the Night, a copy of a creature, or a -8 ultimate don't tutor for the deck
    from commander_builder.roles import tag_card
    assert "tutor" not in tag_card(db.get(name)).tags["roles"]


def test_killing_only_a_blocker_is_not_removal(db):
    from commander_builder.roles import tag_card
    assert "removal" not in tag_card(db.get("Urborg Panther")).tags["roles"]


def test_flickering_your_own_is_not_removal(db):
    from commander_builder.roles import tag_card
    assert "removal" not in tag_card(db.get("Ghostly Flicker")).tags["roles"]


@pytest.mark.parametrize("name", ["Reckless Spite", "Cyber Conversion"])
def test_removal_read_right(db, name):
    from commander_builder.roles import tag_card
    assert "removal" in tag_card(db.get(name)).tags["roles"]


def test_fifty_life_cannon_is_not_removal(db):
    from commander_builder.roles import tag_card
    assert "removal" not in tag_card(db.get("Aetherflux Reservoir")).tags["roles"]


def test_tapping_elves_for_mana_is_ramp(db):
    from commander_builder.roles import tag_card
    c = tag_card(db.get("Heritage Druid"))
    assert "ramp" in c.tags["roles"] | c.tags["narrow"]["roles"]  # ramp only where Elves are the plan


def test_shield_counter_is_protection(db):
    from commander_builder.roles import tag_card
    assert "protection" in tag_card(db.get("Boon of Safety")).tags["roles"]


def test_kess_is_a_spells_commander(db):
    from commander_builder.roles import commander_profile
    assert (commander_profile(db.get("Kess, Dissident Mage"))["themes"].get("spellslinger") or {}).get("payoff")


def test_cards_leaving_your_graveyard_is_a_graveyard_payoff(db):
    from commander_builder.roles import tag_card
    assert tag_card(db.get("Teval's Judgment")).tags["themes"].get("graveyard", {}).get("payoff")


def test_damage_equal_to_is_removal_and_repeated_damage_wins(db):
    from commander_builder.roles import tag_card
    assert "removal" in tag_card(db.get("Beacon Bolt")).tags["roles"]
    assert "wincon" in tag_card(db.get("Vicious Shadows")).tags["roles"]


def test_rooms_and_split_cards_cost_one_half(db):
    from commander_builder.roles import effective_cmc
    assert effective_cmc(db.get("Unholy Annex // Ritual Chamber")) == 3
    assert effective_cmc(db.get("Wax // Wane")) == 1


def test_commander_that_counts_small_creatures(db):
    from commander_builder.engine import counted_body
    assert counted_body([db.get("Arabella, Abandoned Doll")]) == (True, 2)
    assert counted_body([db.get("Muldrotha, the Gravetide")]) == (False, None)


def test_tapping_one_creature_once_is_not_stax(db):
    from commander_builder.roles import tag_card
    assert "stax" not in tag_card(db.get("House Guildmage")).tags["roles"]


def test_gifts_to_the_table(db):
    from commander_builder.engine import feeds_opponents
    assert feeds_opponents(db.get("Selvala, Heart of the Wilds")) and feeds_opponents(db.get("Howling Mine"))
    assert feeds_opponents(db.get("Wishclaw Talisman"))
    assert not feeds_opponents(db.get("Rhystic Study")) and not feeds_opponents(db.get("Phyrexian Arena"))


@pytest.mark.parametrize("name,role", [("Mistmeadow Witch", "removal"), ("Crop Rotation", "ramp")])
def test_temporary_or_even_trades_are_not_the_job(db, name, role):
    from commander_builder.roles import tag_card
    assert role not in tag_card(db.get(name)).tags["roles"]


def test_against_the_plan_also_in_cedh(lucas, db):
    # Necropotence exiles Muldrotha's graveyard in Bracket 5 too
    from commander_builder.roles import commander_profile
    lucas.bracket = 5
    p = lucas.score(db.get("Necropotence"), dict(commander_profile(db.get("Muldrotha, the Gravetide")), identity=frozenset("UBG"),
                                                 cmd_creature=True, tourney={}, tourney_rates={}))
    assert "own_gy" in p.reasons


def test_more_cards_read_right(db):
    from commander_builder.roles import effective_cmc, tag_card
    assert "removal" not in tag_card(db.get("Sinister Concierge")).tags["roles"]  # only when it dies
    assert tag_card(db.get("Archfiend of Depravity")).tags["roles"] & {"removal", "wipe"}
    assert tag_card(db.get("Exponential Growth")).tags["themes"].get("big_power", {}).get("enabler")
    assert effective_cmc(db.get("Universal Solvent")) >= 7


def test_paid_alternative_cost_is_not_free(db):
    from commander_builder.roles import effective_cmc
    assert effective_cmc(db.get("Fervent Mastery")) == 4
    assert effective_cmc(db.get("Explosive Apparatus")) >= 4


def test_cost_reduction_is_not_stax(db):
    from commander_builder.roles import tag_card
    assert "stax" not in tag_card(db.get("Cheering Fanatic")).tags["roles"]


def test_bounce_is_not_a_real_answer(db):
    from commander_builder.engine import only_bounces
    assert only_bounces(db.get("Seal of Removal")) and only_bounces(db.get("Capsize"))
    assert not only_bounces(db.get("Hostage Taker")) and not only_bounces(db.get("Swords to Plowshares"))


def test_random_mode_is_not_a_job(db):
    from commander_builder.roles import tag_card
    assert "draw" not in tag_card(db.get("Cult of Skaro")).tags["roles"]  # one of four random outcomes


def test_cast_trigger_payoff_needs_those_spells(db):
    from commander_builder.engine import unmet_need
    creatures = [db.get(n) for n in ("Llanowar Elves", "Birds of Paradise", "Elvish Mystic", "Grizzly Bears", "Swords to Plowshares")]
    assert unmet_need(db.get("Sram, Senior Edificer"), creatures)


def test_blinking_your_own_creature_is_not_removal(db):
    from commander_builder.roles import tag_card
    assert "removal" not in tag_card(db.get("Charming Prince")).tags["roles"]


def test_creature_removal_vs_artifact_removal(db):
    from commander_builder.engine import hits_creatures
    for n in ("Savage Swipe", "Kenrith's Transformation", "Rolling Earthquake", "Winds of Abandon", "Swords to Plowshares"):
        assert hits_creatures(db.get(n)), n
    for n in ("Reclamation Sage", "Vandalblast", "Aura Shards", "Flaxen Intruder // Welcome Home", "Counterspell"):
        assert not hits_creatures(db.get(n)), n


# ---- weak categories (Lucas 11/12) --------------------------------------------------------------------------------
def test_weak_categories_only_good_cards_for_weak_ones(analyses):
    """A category the deck is short on is filled with good cards ("no cosas chotas"), each in the place of a weak card
    that does a job we know and that the deck doesn't need: never the plan, a staple or a card we don't understand."""
    from commander_builder.engine import CATEGORY_POWER, pick_roles, proven, real_draw
    for (key, b), a in analyses.items():
        nonland = [p for p in a["picks"] if not p.card.is_land]
        avg = sum(p.score for p in nonland) / len(nonland)
        for cat in a["categories"]:
            for out, opts in cat["rows"]:
                ctx = (key, b, cat["role"], out.card.name)
                assert cat["status"] == "floja", ctx
                assert pick_roles(out) - {"wincon"} and out.synergy <= 0 and not proven(out.card), ctx
                assert out.card.name not in a["protected"] and out.score <= avg - 0.75, ctx
                assert opts and len(opts) <= 3, ctx
                for o in opts:
                    assert cat["role"] in pick_roles(o), (ctx, o.card.name)
                    assert o.score >= avg and o.card.tags["power"] >= CATEGORY_POWER, (ctx, o.card.name)
                    assert proven(o.card) or o.synergy >= 1.0, (ctx, o.card.name)
                    assert cat["role"] != "draw" or real_draw(o.card), (ctx, o.card.name)


def test_a_fine_deck_says_so_and_offers_nothing_it_lacks(analyses):
    """Lucas: "si el mazo está bien, que lo diga y no ofrezca nada, a lo sumo algo más eficiente pero como sugerencia"."""
    for (key, b), a in analyses.items():
        v, short = a["verdict"], [c for c in a["categories"] if c["status"] == "floja"]
        gap = [x for x in a["swaps"] if x[2][0].startswith("Al mazo le falta")]
        assert v["text"], (key, b)
        if v["ok"]:
            assert not short and not gap and not a["cuts"], (key, b)
            assert "está bien" in v["text"], (key, b)
        if short:
            assert not v["ok"] and all(c["label"].lower() in v["text"] for c in short), (key, b)
        for c in short:  # something to say about every weak category: the changes, or why there are none
            assert c["rows"] or c["note"], (key, b, c["role"])
        # the gap swaps are exactly the categories' rows, first option each
        assert sorted((w.card.name, c.card.name) for w, c, *_ in gap) == \
            sorted((o.card.name, opts[0].card.name) for cat in a["categories"] for o, opts in cat["rows"]), (key, b)


def test_muldrotha_is_fine_in_its_bracket(analyses):
    a = analyses["muldrotha", 4]
    assert a["verdict"]["ok"] and "No hace falta cambiar nada" in a["verdict"]["text"]


def test_winota_short_on_draw_gets_real_draw(analyses):
    a = analyses["winota", 4]
    draw = next(c for c in a["categories"] if c["role"] == "draw")
    assert draw["status"] == "floja" and (draw["rows"] or draw["note"])
    offered = {o.card.name for _, opts in draw["rows"] for o in opts} | {o.card.name for o in draw["options"]}
    assert offered & {"The Queen of Dale", "Skullclamp"}, offered
    assert not offered & {"Mind Stone", "Sensei's Divining Top", "Faithless Looting"}, offered


@pytest.mark.parametrize("name,real", [
    ("Rhystic Study", True), ("Skullclamp", True), ("Night's Whisper", True), ("The Queen of Dale", True),
    ("Dig Through Time", True), ("Fact or Fiction", True), ("Sylvan Library", True), ("Esper Sentinel", True),
    ("Mind Stone", False), ("Sensei's Divining Top", False), ("Opt", False), ("Impulse", False),
    ("Birgi, God of Storytelling // Harnfel, Horn of Bounty", False), ("Glint-Horn Buccaneer", False),
])
def test_real_card_draw(db, name, real):
    from commander_builder.engine import real_draw
    assert real_draw(db.get(name)) is real


# Lucas 18/12: "los forerunners (Forerunner of the Legion) son tutores, y Academy Rector también"
@pytest.mark.parametrize("name", ["Academy Rector", "Arena Rector", "Forerunner of the Legion", "Forerunner of the Coalition",
                                  "Forerunner of the Heralds", "Forerunner of the Empire", "Goblin Matron"])
def test_death_and_creature_type_searches_are_tutors(db, name):
    # dying is a cost you choose (a sac outlet, a chump block); a creature-type search still finds a card
    from commander_builder.roles import tag_card
    assert "tutor" in tag_card(db.get(name)).tags["roles"]


def test_creature_type_tutor_finds_only_that_type(db):
    from commander_builder.engine import tutor_finds, tutor_kind
    from commander_builder.roles import tag_card
    fore = tag_card(db.get("Forerunner of the Coalition"))
    assert tutor_kind(fore) == "creature" and not tutor_finds(fore, None)  # not "any card": only Pirates
    assert tutor_finds(fore, db.get("Admiral Beckett Brass")) and tutor_finds(fore, db.get("Changeling Outcast"))
    assert not tutor_finds(fore, db.get("Llanowar Elves"))
    assert tutor_kind(tag_card(db.get("Academy Rector"))) == "enchantment"
    assert tutor_kind(tag_card(db.get("Arena Rector"))) == "planeswalker"


def test_dying_removal_still_is_not_removal(db):
    from commander_builder.roles import tag_card
    assert "removal" not in tag_card(db.get("Sinister Concierge")).tags["roles"]


def test_creature_type_tutor_with_all_types_enabler(db):
    # Forerunner of the Legion in a non-Vampire deck: Maskwood Nexus makes every creature card in the library a Vampire
    from commander_builder.engine import deck_meets as needs_met
    from commander_builder.roles import tag_card
    fore = tag_card(db.get("Forerunner of the Legion"))
    bodies = [tag_card(db.get(n)) for n in ("Llanowar Elves", "Elvish Mystic", "Fyndhorn Elves", "Wall of Roots",
                                             "Sakura-Tribe Elder", "Eternal Witness", "Craterhoof Behemoth")]
    assert not needs_met(("tutor_targets", fore.name, 6), [fore] + bodies)
    assert needs_met(("tutor_targets", fore.name, 6), [fore] + bodies + [tag_card(db.get("Maskwood Nexus"))])


def test_atla_forerunner_and_rector_tutor_combo_pieces(analyses):
    # Lucas' Atla line: Forerunner of the Legion finds Mirror Entity (a changeling), Academy Rector finds Impact Tremors
    prot = analyses["atla_palani", 4]["protected"]
    assert "Mirror Entity" in prot.get("Forerunner of the Legion", "")
    assert "Impact Tremors" in prot.get("Academy Rector", "")
