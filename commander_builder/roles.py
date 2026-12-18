"""Functional tagging of cards from their Oracle text (no popularity data involved).

Every card gets:
  card.tags["roles"]  -> set of roles: land, ramp, draw, removal, counter, wipe, tutor, protection, recursion, wincon
  card.tags["themes"] -> {theme: {"enabler": bool, "payoff": bool}}
  card.tags["power"]  -> heuristic efficiency score (0..~10)
"""
from __future__ import annotations

import re

from .carddb import Card

R = lambda p: re.compile(p, re.I | re.S)  # noqa: E731

# ---------------------------------------------------------------- roles
ROLE_PATTERNS = {
    "ramp": [
        R(r"\{t\}(, [^:]*)?: add (\{[wubrgc]\}|one mana|two mana|three mana|mana|\{c\}\{c\}|an amount)"),
        R(r"search your library for (up to (two|three|x) |an? )?(basic )?(land|forest|plains|island|swamp|mountain)[^.]*?onto the battlefield"),
        R(r"you may play (an|two) additional lands?"),
        R(r"untap all (permanents|lands|artifacts) you control during each other player's untap step"),
        R(r"put (a|up to (one|two)) (basic )?land cards? from your hand onto the battlefield"),
        R(r"put (a|up to (one|two)) (basic )?land cards? from among them onto the battlefield"),  # Elvish Rejuvenator
        R(r"create (a|an|one|two|three|four|x|that many|\w+) (tapped )?treasure tokens?"),
        R(r"spells (you cast )?cost \{[12]\} less"),
        R(r"add one mana of any color"),
        R(r"(^|\n|\. )(sacrifice an? (creature|artifact)|)[: ]*add \{[wubrgc]\}\{[wubrgc]\}"),  # Ashnod's Altar, Dark Ritual
        R(r"exile (this card|~) from your hand: add"),  # Simian / Elvish Spirit Guide
        # mana that isn't "{T}: Add" word for word (Lucas 9/12, "sin rol" in his Thrasios): Bloom Tender and Faeburrow
        # Elder ("{T}: For each color …, add"), Wall of Roots (a counter as the cost), Arbor Elf (untaps a land),
        # Carpet of Flowers ("add X mana")
        R(r"(^|\n)([\w' ]+ — )?\{t\}: for each [^,\n]*, add"),  # "Vivid — {T}: …"
        R(r"(^|\n)put an? [^:\n]*counter on (this creature|~)[^:\n]*: add \{"),
        R(r"(^|\n)\{t\}: untap target (land|forest|island|swamp|mountain|plains)\b"),
        R(r"\badd x mana (of|in)\b"),
        R(r"(^|\n)tap (an?|one|two|three|four|five|x) untapped [^:\n]*you control: add"),  # Heritage Druid, Springleaf Drum-likes
        # mana doublers and land auras (Wild Growth, Mana Reflection, Nyxbloom Ancient, Mana Flare, Doubling Cube)
        R(r"is tapped for mana, its controller adds|taps? (a|an) [^.]*for mana, (that player )?adds? (an additional|one (additional )?mana)|"
          r"produces? (twice|three times) as much|double the amount of (each type of )?(unspent )?mana"),
        R(r"search your library for up to (two|three|x) basic land cards[^.]*into your hand"),  # Land Tax
        R(r"put any number of land cards [^.]*onto the battlefield under your control"),  # Oblivion Sower
        R(r"cast [^.]*spells? (from your hand )?without paying (its|their) mana costs?\.?$|you may pay \{0\} rather than pay the mana cost for"),  # Omniscience, Rooftop Storm
    ],
    "draw": [
        R(r"draws? (two|three|four|five|six|seven|x|that many) cards"),
        R(r"draws? cards equal to|draws? a card for each|draws? seven cards|draws? that many cards"),
        R(r"whenever [^.]*, ([^.,—]* — )?([^.]* and )?(you )?(may )?draw a card"),  # also "you gain 1 life and draw a card" (Archivist)  # also through a keyword action: "you recruit — draw a card"
        R(r"at the beginning of [^.]*, (you may )?draw (a|an additional) card"),
        R(r"exile the top (two|three|four|five|x|\w+) cards? of your library[^.]*\. (until [^.]*, )?you may (play|cast)"),
        R(r"look at the top (\w+) cards of your library\. put (two|three|\w+) of them into your hand"),
        R(r"(reveal|look at) the top (two|three|four|five|six|seven|eight|nine|ten|x) cards of your library[^\n]*?(put (one pile|\w+ of them|any number|all|those|the rest)[^.\n]*into your hand|into your hand)"),
        R(r"\{[^}]*\}[^:]*: draw a card|(^|\n)\{[^\n:]*:[^\n]*otherwise, (you )?draw a card"),  # Thrasios
        R(r"draws? (an|two|\w+) additional cards?"),  # Sylvan Library, Howling Mine
        R(r"pay 1 life: exile the top card of your library"),  # Necropotence
        R(r"at the beginning of your upkeep, reveal the top card of your library and put (that card|it) into your hand"),
        # repeated impulse draw, also from the opponents' libraries (Charred Foyer, Mind's Dilation, Sunbird's Invocation)
        R(r"(at the beginning of|whenever) [^.]*, (that player )?exiles? the top card of (your|their|that player's) library[^\n]*you may (play|cast)"),
        R(r"(whenever|at the beginning of) [^.]*, reveal the top x cards of your library[^.]*\. you may cast"),
        # playing off the top is card advantage (Bolas's Citadel, Future Sight, Experimental Frenzy)
        R(r"you may (play lands and )?cast [^.]*spells from the top of your library|you may play the top card of your library"),
    ],
    "removal": [
        R(r"enchanted (creature|permanent) (is|becomes) a (colorless )?(land|forest|island|swamp|mountain|plains)|enchanted creature loses all abilities and is"),
        R(r"target (artifact or creature|creature|nonland permanent) (an opponent controls )?loses all abilities and becomes"),  # Oko
        R(r"owner of target [^.]*permanent shuffles it into|put target (nonland )?permanent (on|into) [^.]*(top|bottom) of (its owner's|their) library"),
        R(r"(destroy|exile) (up to (one|two|x) |x |two |three |any number of )?target (non-?\w+ )?(creatures?|artifacts?|enchantments?|planeswalkers?|permanents?|nonland permanents?|battles?)(?![^.]*\byou (control|own)\b)(?![^.]*then return)(?! cards?)(?! blocking (it|this))"),  # not Ghostly Flicker (your own, and back)  # Reckless Spite: two targets; not Urborg Panther (only what blocks it)  # By Force: X artifacts
        R(r"deals? ([2-9]|\d\d|x|damage equal to [^.]*) damage to (any target|target creature|target (attacking|blocking) creature|target creature or planeswalker)"),
        R(r"deals? damage to (any target|target creature|target creature or planeswalker) equal to"),  # Beacon Bolt
        R(r"target (player|opponent) sacrifices"),
        R(r"damage divided as you choose among (any number of|one, two, or three|up to \w+) targets?|deals? x damage to each of (them|up to \w+ targets)"),  # Fire Covenant, Comet Storm, Jaya's
        R(r"each opponent sacrifices (a|an) (creature|nonland permanent|attacking creature)"),
        R(r"each player sacrifices (a|an) (creature|nonland permanent)"),  # edicts: in multiplayer they hit three people
        R(r"fights? (target|another target|up to one target)"),
        R(r"target creature gets -\d+/-\d+|target creature gets -x/-x"),
        R(r"turn target (creature|nonland permanent)( an opponent controls)? face down"),  # Cyber Conversion: a vanilla 2/2
        R(r"(return|put) target (nonland )?(creature|permanent|nonland permanent)(?! you control)[^.]*to (its|their) owner'?s'? (hand|library)"),
        R(r"exile target (artifact|enchantment|creature|permanent) an opponent controls"),
        # permanent steals (Volatile Stormdrake, Control Magic): a threaten "until end of turn" isn't removal
        R(r"exchange control of [^.]*target (creature|permanent|artifact)|gain control of target (creature|permanent|artifact|nonland permanent)(?![^.]*until end of turn)(?![^.]*for as long)|(^|\n)you control enchanted (creature|permanent|artifact)\.?($|\n)"),
    ],
    "counter": [R(r"counter target ([\w ]+? )?(spell|ability|activated|triggered)"),  # "instant or sorcery spell" (Flusterstorm)
                R(r"change the target of target spell|choose new targets for target spell")],  # Deflecting Swat
    "wipe": [
        R(r"(destroy|exile) all (other )?(nonland permanents|creatures|artifacts|enchantments|permanents|nonland|attacking)"),
        R(r"all (other )?creatures get -(\d+|x)/-(\d+|x)"),
        R(r"deals? (\d+|x) damage to each (creature|other creature|creature and each planeswalker)"),
        R(r"return all (nonland permanents|creatures|other creatures|nonland)[^.]* to (their|its) owners'? hands?"),
        R(r"each (player|opponent) sacrifices (all|that many|x|two|three) (?!lands\b)\w+(?! lands)"),  # not Ember Swallower's lands
        R(r"each creature (gets -|deals damage)"),  # not Coat of Arms (+1/+1)
        R(r"deals? (\d+|x) damage to each (non-?\w+ )?creature|destroy each (nonland permanent|creature|non-?\w+ creature)"),  # Delete, Culling Ritual
        R(r"(?<!goad )(each|all) (nonland permanents?|creatures?) you don't control"),  # not Disrupt Decorum: goading kills nothing
        R(r"turn all (other )?(nontoken )?creatures face down"),  # Ixidron: every creature becomes a vanilla 2/2
        R(r"chooses? (up to )?(one|two|a) creatures? (they|that player) controls?, then sacrifices the rest"),  # Archfiend of Depravity
    ],
    # not a card NAMED something (Urborg Panther) or a copy of what's in play (Mask of the Mimic): those find one card
    "tutor": [R(r"search your library (and/or graveyard |and graveyard )?for (a|an|up to (one|two)|any number of) (?!basic land|land card|plains|island|swamp|mountain|forest|basic)(?!cards? named)(?!cards? with the same name)[^.]*cards?"),
              R(r"until you reveal a card with the chosen name\. put that card into your hand")],  # Demonic Consultation, Tainted Pact
    "stax": [
        R(r"can't attack you( or planeswalkers you control)? unless"),  # Ghostly Prison, Propaganda
        R(r"spells? with [^.]*(mana value|the chosen)[^.]*can't be cast|can't be cast|spells with the chosen name (can't|costs? \{\d\} more)"),  # not Cheering Fanatic (cheaper)
        R(r"(each|your) opponents? can't|players can't|each player can't"),
        R(r"nonbasic lands are (mountains|islands|swamps|forests|plains)"),  # Blood Moon, Magus of the Moon
        R(r"(creatures|permanents|lands)[^.]*your opponents control enter tapped"),
        R(r"(?<!its )activated abilities (of (?!enchanted)[^.]*)?can't be activated|(?<!it )can't activate"),  # not Arrest: one creature
        R(r"(creatures|permanents|artifacts) (your opponents control )?(lose all abilities|have no abilities)"),
        R(r"spells your opponents cast cost|noncreature spells cost \{[12]\} more|(each spell|spells) costs? \{[1-3]\} more"),
        R(r"no more than (one|two) creatures can attack you|whenever a creature deals (combat )?damage to you, destroy it"),  # Crawlspace, No Mercy
        R(r"(players|opponents|each opponent|your opponents) can't (cast|search|draw|activate|play|gain)"),
        R(r"can't cast more than one spell|each player can't cast more than"),
        R(r"if an opponent would (search|draw|gain)|while (an opponent is|they're) searching|you control your opponents while"),
        R(r"(?<!\bit )(?<!enchanted creature )(?<!enchanted permanent )(doesn't|don't) untap during (its controller's|their controllers'|your opponents')(?! next untap step)"),  # not House Guildmage: one creature, once  # not Stitcher's Graft's drawback on your own creature
        R(r"whenever an opponent casts [^.]*(\.[^.]*)?(copy that spell|you may cast a copy|counter that spell)"),
        R(r"(enter|enters) the battlefield tapped\.?\s*$|creatures your opponents control enter tapped|artifacts and creatures enter tapped|nonland permanents enter tapped"),
        R(r"if a card (or token )?would be put into (a|an opponent's) graveyard from anywhere|cards in graveyards can't|players can't cast spells from graveyards"),
        # catalog N5: the rest of the stax family
        R(r"(entering|dying|entering or dying)[^.]*don't cause abilities to trigger"),  # Torpor Orb, Hushbringer
        R(r"can cast spells only any time they could cast a sorcery"),  # Teferi, Mage of Zhalfir
        R(r"all artifacts have \"[^\"]*sacrifice this artifact unless"),  # Kataki
        R(r"(artifacts|creatures|lands)(, (artifacts|creatures|lands))*,? and (artifacts|creatures|lands) enter tapped"),  # Root Maze
        R(r"each spell a player casts costs \{\d\} more|if a land is tapped for two or more mana"),  # Damping Sphere
    ],
    "protection": [
        # the whole board
        R(r"(creatures|permanents|other creatures|you and other creatures|legendary [a-z]+|[a-z]+s) you control( with [^.]*?)? (gain|have) [^.]*?(hexproof|indestructible|shroud|protection)"),
        R(r"\byou (have|gain) (hexproof|shroud|protection from everything)|you and (permanents|other creatures) you control (have|gain)"),
        R(r"(permanents|creatures|artifacts) you control phase out|target [^.]*you control[^.]* phases? out|you control[^.]*\. (it|they) phases? out"),
        R(r"regenerate each creature you control|prevent all damage that would be dealt to (creatures|you and )"),
        R(r"prevent all combat damage that would be dealt this turn"),  # fogs: your life total survives the big swing
        # one card: a spell or equipment that saves it (Blossoming Defense, Tyvar's Stand, Loran's Escape, Greaves, Champion's Helm)
        R(r"target (creature|permanent|artifact or creature|creature or planeswalker|nonland permanent)( you control)?( gets [^.]*? and)? gains? [^.]*?(hexproof|indestructible|protection|shroud)"),
        R(r"target creature you control[^.]*\. it gains (hexproof|indestructible|protection|shroud)|target creature can't be the target of spells or abilities your opponents control"),
        R(r"target creature[^.]*\. it phases out"),  # Slip Out the Back
        R(r"put (a|two) shield counters? on target (creature|permanent|nonland permanent)"),  # Boon of Safety
        R(r"equipped creature (has|gets [^.]* and has|can't be blocked and has) [^.]*?(shroud|hexproof|indestructible|protection)|"
          r"as long as equipped creature is legendary, it has (hexproof|indestructible)|enchanted (creature|permanent) has [^.]*?(hexproof|indestructible|shroud)"),
        R(r"your commander (has|gains) (hexproof|indestructible|protection|ward)"),
        # it dies and comes back (Undying Malice, Feign Death, Kaya's Ghostform)
        R(r"gains \"when this creature dies, return it to the battlefield|when enchanted [^.]* dies or is put into exile, return (that card|it) to the battlefield"),
        # your spells resolve (Deflecting Swat, Spellskite, Silence, Grand Abolisher, Veil of Summer)
        R(r"choose new targets for target spell|change the target of target spell|change a target of target spell or ability to|spells you control can't be countered|"
          r"your opponents can't cast spells (this turn|during your turn)|during your turn, your opponents can't cast|target player can't cast spells this turn"),
    ],
    "recursion": [
        R(r"return (target|up to \w+ target|a|all) [^.]*cards? from your graveyard to (your hand|the battlefield)"),
        R(r"from (your|a) graveyard (to|onto) the battlefield"),
        R(r"you may (cast|play) [^.]* from your graveyard"),
        R(r"return the chosen cards? to the battlefield|return enchanted creature card to the battlefield|cards? in your graveyard gains? flashback"),  # Victimize, Animate Dead, Past in Flames
    ],
    "wincon": [
        R(r"you win the game"),
        # draining wins when it repeats or scales; a one-shot "each opponent loses 3 life" (Gonti's Machinations) doesn't
        R(r"(whenever|at the beginning)[^.]*(each|target) opponent loses ([2-9]|\d\d|x) life"),  # 1 life a turn isn't a way to win
        R(r"(each|target) opponent loses (\d\d|[5-9]|x|that much|half)( their)? life"),
        R(r"repeat the following process x times[^.]*\. each opponent loses"),  # Torment of Hailfire
        R(r"each opponent loses life equal"),
        R(r"(deals?|that much) damage to each opponent"),
        R(r"double (the damage|the power|all damage)|deals double|deals? (triple|double|twice|three times) that damage"),  # Fiery Emancipation
        R(r"(whenever|at the beginning)[^.]*deals? ([3-9]|\d\d|x) damage to each opponent"),  # Reaver Titan
        R(r"whenever [^.]*deal damage to (target player|target opponent|each opponent) equal to"),  # Vicious Shadows in a wheel deck
        R(r"(that player|they) loses? half (their|his or her) life"),  # Grievous Wound
        R(r"creatures you control have flying\.\s*creatures your opponents control lose flying"),
        R(r"additional combat phase"),
        R(r"creatures you control (gain [^.]*? and )?get \+([2-9]|x)/\+(\d+|x)( and gain [^.]*|, where x [^.]*)? until end of turn"),  # +1/+1 (Stampede Driver) isn't an Overrun
        R(r"whenever [^.]*creatures? [^.]*(dies|die)[^.]*(loses? \d+ life|deals? \d+ damage)"),
        R(r"\binfect\b|poison counter"),
        R(r"creatures you control (gain [^.]*? and )?(can't be blocked|gain [^.]*can't be blocked)"),
        R(r"(attacking )?creatures you control (have|gain) double strike"),  # Blade Historian  # the whole team, not one sneaky body
    ],
}


# ---------------------------------------------------------------- themes (enabler, payoff)
THEMES = {
    "tokens": (r"create (a|an|one|two|three|four|five|x|that many|\w+) [^.]*tokens?|populate|amass",
               r"whenever (one or more|a|another) (nontoken )?(creature|token)s? (you control )?enters?|for each creature you control(?! with)|creatures you control get \+|tokens? you control|twice that many|tokens would be created|"
               r"if you would create (one or more|a) (creature )?tokens?"),
    # enablers: sacrificing, and fodder that comes back (undying, persist, "when this dies, return/create": Yawgmoth's engine).
    # A wrath isn't one: Blood Money and Decree of Pain kill your own board too
    "aristocrats": (r"sacrifice (a|another|x|one or more) (creature|permanent|artifact)|: sacrifice|each player sacrifices|"
                    r"its controller sacrifices it|sacrifices the rest|\bundying\b|\bpersist\b|"
                    r"when (~|this creature) dies, (return|create)|you may cast (~|this card) from your graveyard|return (~|this card) from your graveyard to the battlefield|"
                    r"at the beginning of [^.]*create [^.]*creature tokens?|whenever [^.]*, create [^.]*1/1 [^.]*creature tokens?",
                    r"whenever [^.]*?(a|another|one or more) (nontoken |nonartifact |non-?\w+ )?creatures?( you control| an opponent controls)? (dies|die|is put into a graveyard)|whenever you sacrifice|morbid|if (a|another) creature died this turn|"
                    r"creature dying causes a triggered ability"),  # Teysa Karlov: every death trigger twice
    "counters": (r"\+1/\+1 counters? on|enters with (\w+ )?\+1/\+1 counter|proliferate|adapt|bolster|support|outlast|evolve",
                 r"for each \+1/\+1 counter|with a \+1/\+1 counter on it|whenever (one or more )?(\+1/\+1 )?counters? (is|are) put|proliferate|double the number of|that many plus one|twice that many"),
    "minus_counters": (r"put (a|an|one|two|three|four|x|that many|\w+) -1/-1 counters? on|-1/-1 counters? on (each|target|up to)|\bwither\b|\binfect\b|\bpersist\b|proliferate",
                       r"whenever (you put )?(one or more )?-1/-1 counters? (is |are )?(put|placed)|whenever you put one or more -1/-1 counters|for each -1/-1 counter|with a -1/-1 counter on it"),
    "spellslinger": (r"^(?!.*creature).*$",  # placeholder, real check done via type line
                     r"whenever (you|a player|each player|an opponent) casts? (an|your first|their first|a) (instant|sorcery|noncreature)|instant and sorcery spells you cast|magecraft|prowess|copy target (instant|sorcery)|"
                     r"cast (target |an? )?instant or sorcery (spell|card)[^.]* from your graveyard|instant (and|or) sorcery (spells|cards) from your graveyard"),  # Kess, Goblin Dark-Dwellers
    "creature_spells": (r"^$",  # enabler = being a creature, checked via type line
                        r"whenever you cast a (\w+ )?creature spell|creature spells you cast cost|whenever you cast a (\w+ )?creature|creature spells you cast have"),
    "legends": (r"^$",  # enabler = being legendary, checked via type line
                r"legendary (creature|permanent|spell)s? (you control|card)|other legendary|for each [^.]*legendary|\bhistoric\b|legendary permanent card"),
    "graveyard": (r"mill|surveil|put the top [^.]* cards? of your library into your graveyard|discard|dredge|self-mill|"
                  r"(the other|the rest|other pile|rest)[^.]* into your graveyard",
                  r"from your graveyard|cards? in your graveyard|flashback|escape|unearth|delve|embalm|eternalize|disturb|threshold|whenever [^.]* (is put into|leaves?) your graveyard"),  # Teval's Judgment: "cards leave"
    "reanimator": (r"mill|discard|entomb|put [^.]* into your graveyard",
                   r"return target creature card from (a|your) graveyard to the battlefield|put target creature card from a graveyard onto the battlefield|reanimate"),
    # enablers by text are only artifact TOKENS: being an artifact is read from the type line, and a card that just names
    # the word (Disenchant, Dispeller's Capsule) isn't one (reference lists, Sharuum)
    "artifacts": (r"create [^.]*(treasure|clue|food|blood|map|powerstone|thopter|servo|construct|artifact) tokens?",
                  r"whenever (an|one or more|another) artifacts? (you control )?(enters|is put into|leaves)|for each artifact you control|artifacts you control|affinity for artifacts|improvise|metalcraft|"
                  r"artifact spells (you cast )?cost|whenever you cast an artifact spell|artifact creatures? you control|if you control an artifact"),
    "enchantments": (r"create [^.]*enchantment tokens?",
                     r"whenever (an|another) enchantment (you control )?enters|constellation|for each enchantment you control|enchantments you control|whenever you cast an enchantment|"
                     r"enchantment spells (you cast )?cost|for each aura|enchanted by"),
    "lifegain": (r"you gain (\d+|x|that much) life|lifelink|gain life equal",
                 r"whenever you gain life|if you would gain life|for each 1 life you gained|life total becomes"),
    "landfall": (r"play an additional land|search your library for [^.]*(lands?|forests?|plains|islands?|swamps?|mountains?)( cards?)?[^.]*battlefield|put (a|up to \w+) land cards?[^.]*onto the battlefield|return (up to \w+ )?(target|a) land cards?|play lands from your graveyard|(return|put) all land cards from your graveyard",
                 r"landfall|whenever a land (you control )?enters|for each land you control|lands you control"),
    "blink": (r"exile (another )?target [^.]*(creature|permanent)[^.]* you control[^.]*return (it|that card)|exile (this creature|~|it), then return (it|that card) to the battlefield|flicker|blink|return (another )?target (nonland )?(creature|permanent) you control to its owner's hand",
              r"when [^.]* enters|whenever (a|another) (creature|nontoken creature) (you control )?enters"),
    "voltron": (r"equip|\baura\b|equipped creature|enchanted creature|double strike",
                r"(enchanted|equipped)( or (enchanted|equipped))? attacks|that's (enchanted|equipped)( or (enchanted|equipped))?|"
                r"equipped creature gets|enchanted creature gets|commander damage|for each (aura|equipment) attached|whenever (an aura|an equipment) (you control )?(enters|becomes attached)|attach"),
    "attack": (r"haste|myriad|melee|battle cry|additional combat",
               r"whenever (one or more (non-?\w+ )?creatures|an? (non-?\w+ )?creature|~|this creature|you) (you control )?attacks?|whenever you attack|whenever [^.]* deals combat damage to (a|an opponent|a player)"),
    "topdeck": (r"on top of (your|their owner's) library in any order|put [^.]*from your hand on top of your library|"
                r"look at the top card of your library any time|scry \d|rearrange|top of your library in any order|put them back in any order|"
                r"reveal the top card of your library\. if it's|shuffle your library, then put (that card|it) on top",
                r"(look at|reveal) the top (\w+ )?cards? of your library\.?[^.]*(onto the battlefield|you may (cast|play|put))|"
                r"whenever [^.]*attacks, look at the top"),
    # River Song ("Spoilers"): opponents searching, scrying or surveilling is the trigger, so what MAKES them do it
    # (Field of Ruin, Ghost Quarter, Path to Exile, "each player scries") is the plan. Your own fetches aren't.
    "opp_search": (r"(controllers?|owners?|that player|each player|each opponent|target (player|opponent)|defending player)( may)? "
                   r"(searches|search|scries|scry|surveils|surveil)\b",
                   r"whenever (an|each) opponent [^.]*\b(scries|surveils|searches)\b|whenever a player [^.]*\b(scries|surveils|searches)\b|"
                   r"causes a player to (search|shuffle)|whenever a player shuffles"),
    # River Song ("Meet in Reverse"): it draws from the BOTTOM, so what puts chosen cards there (scry, a card from your
    # graveyard or hand tucked under the library, Spell Crumple) sets up the next draws. "The rest on the bottom" of a
    # dig spell doesn't: those are the cards you passed on, and you'd draw them next.
    "bottom": (r"\bscry (\d|x)\b|put [^.]*(from (your|a) graveyard|from your hand|~|this card)[^.]* on the bottom of (your|its owner's|their owner's|their) library|"
               r"put [^.]*on the bottom of your library in any order(?<!the rest on the bottom of your library in any order)",
               r"draws? cards from the bottom of your library|from the bottom of your library rather than|(look at|play|cast) [^.]*the bottom card of your library"),
    # storm: many spells in one turn (rituals, spells that cost less) for what counts them (Grapeshot, Aetherflux)
    "storm": (r"add \{[wubrgc]\}\{[wubrgc]\}\{[wubrgc]\}|instant and sorcery spells (you cast )?cost \{\d\} less|"
              r"(instant|sorcery) spells you cast cost \{\d\} less|untap (up to )?(two|three|four|five|x) lands|copy target instant or sorcery",
              r"\bstorm\b|for each (other )?spell (cast|you've cast) (before it )?this turn|number of (other )?(instant and sorcery )?spells (you've cast|cast) this turn|"
              r"whenever you cast your (second|third|fourth|fifth)"),
    # milling the opponents out (not self-mill: that's "graveyard")
    "mill": (r"(target (player|opponent)|each opponent|each player|that player|defending player) (may )?mills?\b|"
             r"target (player|opponent) puts the top [^.]* into (their|his or her) graveyard",
             r"whenever (an opponent|a player) mills|cards? (in|from) (an opponent's|your opponents'|each opponent's) graveyards?|"
             r"whenever one or more cards are put into (an opponent's|a) graveyard from (their|a) library|cards in (that player's|their) graveyard"),
    "infect": (r"\binfect\b|\btoxic \d|poison counters?|proliferate",
               r"gets? (a|an|one|two|\w+) poison counters?|for each poison counter|poisoned|\binfect\b|\btoxic \d"),
    # superfriends: planeswalkers (the type is read from the type line, like artifacts and enchantments)
    "superfriends": (r"^$",
                     r"loyalty abilit|planeswalkers? you control|loyalty counters? on (each|target)|planeswalker spells"),
    # group slug: damage or life loss to EVERY opponent, and what doubles or rewards it
    "group_slug": (r"deals? (\d+|x) damage to each opponent|each opponent loses (\d+|x|that much) life|deals? (\d+|x) damage to each player",
                   r"whenever an opponent (loses life|is dealt damage)|if a source you control would deal damage to an opponent|"
                   r"whenever a player loses life|whenever an opponent loses"),
    "vehicles": (r"\bcrew \d|\bvehicles?\b",
                 r"vehicles? you control|whenever [^.]*\bcrews?\b|\bcrewed\b|vehicle spells"),
    "treasure": (r"create [^.]*treasure tokens?",
                 r"treasures? you control|sacrifice (a|an|x|two|three|\w+) treasures?|whenever [^.]*treasure|for each treasure|"
                 r"mana from treasures?|treasures? (spent|you sacrificed)|number of treasures?"),
    "dice": (r"roll (a|one or more|two|\w+) ([\w-]+ )?(d\d+|dice|die)|\bd20\b",
             r"whenever you roll|if you would roll|reroll|roll (a|one or more|two|\w+) additional"),
    "face_down": (r"face[- ]down|\bmanifest|\bcloak|\bdisguise|\bmorph",
                  r"face-down creatures?|turn (target|it|that creature) face (up|down)|turned face up|number of face-down"),
    "villainous": (r"faces? a villainous choice", r"faces? a villainous choice"),
    # commanders with a {T} ability (Rowan, Selvala): untapping them = using it again (threatens, Thousand-Year Elixir, Bracers)
    "untap_cmd": (r"untap (target|that|another target|up to one target) (creature|permanent|artifact or creature|nonland permanent)|"
                  r"untap that creature|gain control of target [^.]*\. untap (it|that)|untap all creatures you control|untap equipped creature|untap enchanted creature|"
                  r"copy (target|that) activated ability|activate an ability[^\n]*copy (it|that ability)|"
                  r"ability of equipped creature is activated[^\n]*copy|\{q\}|untap all nonland permanents you control",
                  r"^\{t\}(, [^:]*)?: |\n\{t\}(, [^:]*)?: "),
    # commanders that care about the life you lose (Rowan: "X is the amount of life you lost this turn")
    "life_loss": (r"you lose (\d+|x|that much|two|three) life|pay (\d+|x|any amount of) life|deals? \d+ damage to (you|each player)|"
                  r"(\{[wubrg]/p\})|you lose life equal|draws? [^.]*and loses? (\d+|x|two|three) life",
                  r"life you('ve)? lost this turn|whenever you lose life|for each 1 life you lost"),
    "draw_matters": (r"draws? (two|three|seven|x|an additional|a) cards?|wheel|each player draws",
                     r"whenever (you|a player) draws? (a|your second|one or more) cards?|for each card in your hand|no maximum hand size"),
    # wheels: make OPPONENTS draw (Xyris, Nekusar, Notion Thief…). Cards that only make you draw don't count.
    "wheels": (r"each player (discards|shuffles) [^.]*(hand|graveyard)[^.]*(draws|then draws)|each player draws|each opponent( who [^.]*)? draws|"
               r"each player may (put|play) (a|an additional) land|"
               r"each other player draws|target (player|opponent) draws|that player draws|players? (draws?|draw) (an additional|two|three|seven)|"
               r"\bwheel\b|you and (that player|target opponent|each opponent) each draw|opponents? each discards? [^.]*draws?",
               r"whenever an opponent draws|whenever a player draws|opponent draws a card except|whenever (a player|an opponent) draws|"
               r"each opponent who drew|for each card (an opponent|that player) drew"),
    "discard": (r"discards?|madness|wheel|each player discards",
                r"whenever (a player|an opponent|you) discards?|madness|for each card discarded"),
    "big_power": (r"^$",  # enabler = a creature with high power for its cost, checked via power/cmc
                  r"greatest power|highest power|power (\d+|x) or greater|with (the )?greatest power|equal to (its|that creature's|the sacrificed creature's|the exiled creature's) power|"
                  r"total power|ferocious|power is greater than|x is (its|that creature's) power|mana equal to [^.]*power"),
    "big_mana": (r"add \{c\}\{c\}|double the (mana|amount of mana)|untap all lands|add x mana|add an amount of|cost \{x\} less|"
                 r"produces? (twice|three times) as much|for mana, (its controller |that player )?adds? (an )?additional|"
                 r"spells? (from your hand )?without paying (its|their) mana costs?\.?$|pay \{0\} rather than pay the mana cost for",
                 r"\{x\}|costs? \{x\}|spend only|activate only as a sorcery"),
    "stax": (r"spells your opponents cast cost|players can't|opponents can't|each opponent can't|don't untap|doesn't untap|enters tapped",
             r"spells your opponents cast cost|players can't"),
    # goad: make opponents' creatures attack each other (Disrupt Decorum, Kardur, The Rani's aura)
    # forced attacks only count when they can't come at you: Kardur ("a player other than you") yes, Bident of Thassa
    # ("attack this turn if able", you included) no. War's Toll makes a whole board swing every time one creature does.
    "goad": (r"\bgoad|(creatures? (your opponents|target opponent|defending player|that player|an opponent|each opponent) controls?|"
             r"target creature an opponent controls)[^.]*attacks? (each combat|during [^.]*) if able|attacks? a player other than you|"
             r"all creatures (that player|that opponent) controls? attack if able|"
             r"can't attack you( or (a )?planeswalkers? you control)?( unless|\.|$)|creatures can't attack you|no more than (one|two) creatures can attack you|"
             r"whenever a creature deals (combat )?damage to you, destroy it|"  # pillowfort: the attacks go elsewhere
             r"whenever a creature attacks you[^.]*(controller loses|deals? \d+ damage to)",
             r"goaded|whenever a creature (an opponent controls|you don't control) attacks(?!, it gets -)|attacks one of your opponents|"
             r"attacking (one of )?your opponents|creatures? (your opponents control|you don't control) deals? combat damage"),
    # permanents worth recasting from the graveyard (Muldrotha, Karador, Lurrus): ETB/LTB/dies value or self-sacrifice
    "permanent_recast": (r"when (~|this \w+) (enters|dies|leaves)|whenever (~|this \w+) (enters|dies|leaves)|"
                         r"(^|\n)(\{[^}]*\}, )*sacrifice (~|this \w+)[^:\n]*:|\bevoke\b|\bmill|\bsurveil",
                         r"cast (a|one) (permanent|creature|artifact|enchantment)[^.]* spells?[^.]*from your graveyard|"
                         r"cast (permanent|creature) spells from your graveyard|cast a permanent spell of each permanent type from your graveyard"),
    # clues and other artifact tokens (The Rani investigates): what turns them into more than "{2}: draw a card"
    "artifact_tokens": (r"\binvestigate|create [^.]*\b(clue|food|treasure|blood|map|junk|powerstone|gold|incubator)\b[^.]*tokens?",
                        r"sacrifice (a|an|another|one or more|x|two|three) (\w+ )?(artifacts?|clues?|foods?|treasures?|tokens?)\b|"
                        r"whenever you sacrifice (a|an|another|one or more) (permanent|artifact|clue|food|treasure|token)|"
                        r"(artifacts?|artifact or creature|creature or artifact) you control (is|are) put into a graveyard from the battlefield|"
                        r"whenever you create or sacrifice a token|whenever (a|one or more) tokens? you control leaves?|"
                        r"whenever (an|one or more|another) artifacts? (you control )?enters?|clues? you control|whenever you investigate"),
    "goad_politics": (r"monarch|initiative|\bvote|council's dilemma|each opponent may",
                      r"monarch|\bvote"),
}
THEMES_RE = {t: (R(e), R(p)) for t, (e, p) in THEMES.items()}

CREATURE_TYPE_RE = re.compile(r"—\s*([^/]+)")


def creature_types(card: Card) -> set[str]:
    m = CREATURE_TYPE_RE.search(card.type_line.split("//")[0])
    return set(m.group(1).split()) if m and "Creature" in card.type_line else set()


def _keep_action_reminder(m: re.Match) -> str:
    """Reminder text goes, except after a triggered or activated ability: there it explains a keyword action the
    rules may not know by name (The Queen of Dale: "you recruit. (Draw a card, then discard…, create a 1/1 …)"),
    while after a static keyword (Flying, Ward, Kicker) it only repeats the rules."""
    line = m.string[m.string.rfind("\n", 0, m.start()) + 1: m.start()]
    if not re.match(r"\s*(When|Whenever|At)\b|[^(]*:", line):
        return m.group(1)
    # kept inside the sentence it explains, so a narrow sentence stays narrow with its explanation
    # (Tavern Scoundrel: "whenever you win a coin flip, create two Treasures (… add one mana …)" is still coin-only)
    return " — " + m.group(2).strip().rstrip(".").replace(". ", "; ") + m.group(1)


def _text(card: Card) -> str:
    # remove reminder text, replace card name with ~ so patterns about "this" match
    t = re.sub(r"(\.?)\s*\(([^)]*)\)", _keep_action_reminder, card.oracle_text)
    for part in card.name.split(" // "):
        t = t.replace(part, "~")
        short = part.split(",")[0]
        if short != part and len(short) >= 4:
            t = t.replace(short, "~")  # "Lathril deals combat damage" on Lathril, Blade of the Elves
    return normalize_text(t.lower())


def normalize_text(t: str) -> str:
    """Same meaning, fewer spellings, so the patterns don't need a case per card (catalog F4):
    "another target" → "target"; "nonartifact, nonblack creature" → "nonartifact creature";
    "until end of turn, creatures you control get…" → "creatures you control get… until end of turn";
    "each other player" → "each opponent"."""
    t = re.sub(r"\banother target\b", "target", t)
    t = re.sub(r"\b(non-?[a-z]+)(?:(?:,| or| and),? non-?[a-z]+)+", r"\1", t)
    t = re.sub(r"(^|\n|\. )until end of turn, (creatures you control [^.\n]*)\.", r"\1\2 until end of turn.", t)
    t = t.replace("each other player sacrifices", "each opponent sacrifices")
    return t


PAID_MANA_RE = re.compile(r"(?:^|\n|\. )([^:\n.]*\{t\}[^:\n.]*|[^:\n.]*):\s*add ([^.\n]*)")


def _really_ramps(text: str) -> bool:
    """False when every mana ability costs as much mana as it makes (filters), and nothing else ramps."""
    abilities = PAID_MANA_RE.findall(text)
    if not abilities:
        return True
    for cost, made in abilities:
        paid = sum(int(n) for n in re.findall(r"\{(\d+)\}", cost)) + len(re.findall(r"\{[wubrgcs]\}", cost))
        produced = 2 if re.search(r"two|three|\}\{|for each|an amount|x ", made) else 1
        if produced > paid:
            return True
    rest = PAID_MANA_RE.sub(" ", text)  # anything else that ramps (treasure, land search, cost reduction…)?
    return any(p.search(rest) for p in ROLE_PATTERNS["ramp"])


def big_for_cost(card: Card) -> float:
    """How much power a creature brings for its cost (Selvala, Kogla, fling, Garruk's Uprising…). 0 = nothing special."""
    try:
        pw = int(card.power)
    except (TypeError, ValueError):
        return 0.0
    if pw < 5 or re.search(r"gets? -x/-x", card.oracle_text, re.I):
        return 0.0  # Death's Shadow shrinks with your life; that power isn't real
    return max(0.0, min(3.0, (pw - card.cmc) / 2 + (1.0 if pw >= 8 else 0.0)))


TYPE_THEMES = {"artifacts": "Artifact", "enchantments": "Enchantment", "superfriends": "Planeswalker"}


def has_flash(card: Card) -> bool:
    return any(k.lower() == "flash" for k in card.keywords) or bool(re.search(r"(^|\n)flash\b", card.oracle_text.lower()))


def instant_speed(card: Card) -> bool:
    """Interaction you can use on someone else's turn (catalog N2): an instant, a flash card (Cast Out), or an activated
    ability without "activate only as a sorcery" (Glen Elendra Archmage)."""
    if "Instant" in card.type_line or has_flash(card):
        return True
    t = card.oracle_text.lower()
    for line in t.split("\n"):
        if re.match(r"[^:\n]*(\{[^}]*\}|sacrifice|tap)[^:\n]*:", line) and "only as a sorcery" not in line and re.search(
                r"(destroy|exile|counter|return) target|deals? (\d+|x) damage to (any target|target)", line):
            return True
    return False


def theme_tags(card: Card, text: str) -> dict:
    """{theme: {enabler, payoff}} of a card, read from `text` (its normalized Oracle text, or the part of a commander's
    text that is its plan)."""
    themes = {}
    type_only = set()
    for t, (en, pay) in THEMES_RE.items():
        if t == "spellslinger":
            e = "Instant" in card.type_line or "Sorcery" in card.type_line
            if e:
                type_only.add(t)  # Predict is an instant too: being one is a small plus for Niv-Mizzet, not a reason
        elif t == "legends":
            e = "Legendary" in card.type_line.split("//")[0]
        elif t == "creature_spells":
            e = card.is_creature and card.cmc <= 4
            if e:
                type_only.add(t)  # being a cheap creature is a weak plus for Hamza, not a plan
        elif t == "big_power":
            # a big body for its cost, or what makes power big (Exponential Growth for Selvala)
            e = (card.is_creature and big_for_cost(card) > 0) or bool(re.search(
                r"double (target creature's|its|that creature's|the) power|gets \+x/\+0|power (is|becomes) (doubled|equal to)", text))
        elif t == "stax":
            # every lock of the stax family is a stax enabler (catalog N5), not only the few the theme regex names
            e = not card.is_land and any(p.search(text) for p in ROLE_PATTERNS["stax"])
        elif t in TYPE_THEMES:
            # catalog N1: an enchantment IS an enchantment for Zur even if its text never says so (Battle Mastery)
            by_text = bool(en.search(text))
            e = TYPE_THEMES[t] in card.type_line or by_text
            if e and not by_text:
                type_only.add(t)
        elif t == "permanent_recast":
            # a permanent that's worth casting again from the graveyard: it does something entering, dying or leaving,
            # or it sacrifices itself (Muldrotha, Karador, Lurrus)
            e = (not card.is_land and not re.search(r"Instant|Sorcery", card.type_line)
                 and bool(en.search(text)))
            if e:
                type_only.add(t)  # any permanent with an ETB is "recastable": a weak plus, not a plan
        else:
            e = bool(en.search(text))
        p = bool(pay.search(text))
        if t == "big_mana" and "{X}" in card.mana_cost and not card.is_land:
            p = True  # Fireball, Shivan Devastator: the X lives in the cost, not the text
        if t == "bottom" and e and not re.sub(r"\bscry (\d|x)\b", "", text) == text and not en.search(re.sub(r"\bscry (\d|x)\b", "", text)):
            type_only.add(t)  # a scry stacks the bottom a little; what tucks chosen cards under the library is the plan
        if e or p:
            themes[t] = {"enabler": e, "payoff": p}
            if t in type_only and not p:
                themes[t]["type_only"] = True
    return themes


def tag_card(card: Card) -> Card:
    if card.tags:
        return card
    text = _text(card)
    roles = set()
    if card.is_land:
        roles.add("land")
        # lands that ramp (Ancient Tomb, Cabal Coffers…) or draw (utility lands)
        if re.search(r"add \{c\}\{c\}|add \{[wubrg]\} for each|add \{b\} for each", text):
            roles.add("ramp")
    else:
        for role, pats in ROLE_PATTERNS.items():
            if any(p.search(text) for p in pats):
                roles.add(role)
        if re.search(r"choose one at random", text):
            # Cult of Skaro: drawing is one of four random outcomes, not a job you can count on
            sure = re.sub(r"(^|\n)•[^\n]*", "\n", text)
            roles = {r for r in roles if any(p.search(sure) for p in ROLE_PATTERNS[r])}
        if "Overload" in card.keywords and roles & {"removal"}:
            roles.add("wipe")
        if "ramp" in roles and re.search(r"^enchant (creature|permanent|nonland permanent)", text, re.M) and "removal" in roles:
            roles.discard("ramp")  # Imprisoned in the Moon: the land it makes is the opponent's
        if "ramp" in roles and card.cmc > 5:
            roles.discard("ramp")
        if "ramp" in roles and not _really_ramps(text):
            roles.discard("ramp")  # "{1}, {T}: Add one mana of any color" only filters mana (Arcum's Astrolabe)
        evasive = re.search(r"\b(flying|trample|haste|menace|double strike|infect|annihilator|shadow|horsemanship|can't be blocked)\b", text)
        if card.power and card.power.isdigit() and card.is_creature and (int(card.power) >= 10 and (evasive or card.cmc <= 7)
                                                                         or int(card.power) >= 6 and evasive):
            roles.add("wincon")  # a big body only ends games if it connects (Rampaging Baloths, yes; Uro, Sun Titan or a 9-mana vanilla Void Winnower, no)
        if is_mld(card):
            roles.add("stax")  # Armageddon: nobody can cast anything for turns
        # what only a planeswalker's ultimate does (Nahiri's -8 tutor) or an activation that costs a life total
        # (Aetherflux Reservoir's 50 life) isn't a job the card does in a normal game
        # nor exiling a creature that comes back at the next end step (Mistmeadow Witch), nor "ramp" that pays a land
        # for a land (Crop Rotation)
        far = re.compile(r"(^|\n)[−-]([6-9]|\d\d): [^\n]*|(^|\n)[^:\n]*pay ([1-9]\d+) life[^:\n]*: [^\n]*|"
                         r"exile (another )?target [^.]*\. return (that card|it|the exiled card|that creature)[^.]* to the battlefield[^.]*\.")
        if re.search(r"as an additional cost to cast this spell, sacrifice a land", text):
            roles.discard("ramp")
        # removal that only happens when this creature dies (Sinister Concierge) isn't an answer you can cast; a tutor
        # that does is still one (Academy Rector, Arena Rector): a sac outlet or a chump block cashes it in when you want
        dies = re.compile(far.pattern + r"|(^|\n)when (this creature|~) dies[^\n]*")
        for role in ("tutor", "removal", "wipe"):
            cut = far if role == "tutor" else dies
            if role in roles and cut.search(text) and not any(p.search(cut.sub("\n", text)) for p in ROLE_PATTERNS[role]):
                roles.discard(role)
    themes = theme_tags(card, text)
    # text that only works for one creature type or a niche mechanic (Kinjalli's Caller: "Dinosaur spells cost {1} less",
    # Tavern Scoundrel: "whenever you win a coin flip"): its roles and value only count if the commander cares about that
    needs, general = narrow_parts(text, creature_types(card) if card.is_creature else ())
    narrow_roles = set()
    if needs and (not card.is_land or needs & {"artifacts", "spellslinger", "big_mana"}):  # Mishra's Workshop too
        keep = {r for r, pats in ROLE_PATTERNS.items() if any(p.search(general) for p in pats)}
        narrow_roles = roles - keep - {"tutor", "wincon", "land"}  # tutors always count for the bracket's tutor limit
        roles -= narrow_roles
    card.tags = {"roles": roles, "themes": themes,
                 "power": with_popularity(card, power_score(card, general if needs else text, roles)),
                 "types": creature_types(card), "narrow": {"needs": needs, "roles": narrow_roles,
                                                           "power": with_popularity(card, power_score(card, text, roles | narrow_roles))}}
    return card


# a card that triggers on these only works if something else flips coins / rolls dice (the commander, usually)
NICHE_RE = {"coin": r"whenever you (win|lose) a coin flip|whenever you flip|if you win the flip", "dice": r"whenever you roll|if you would roll"}
NICHE_SOURCE_RE = {"coin": r"flip (a|two|\w+) coins?|coin flip", "dice": r"roll (a|one or more|two|\w+) ([\w-]+ )?(d\d+|dice|die)|\bd20\b"}


def _type_ref_re(t: str) -> str:
    """How a card's text 'cares about' a creature type (t is a plural-aware regex from _plural_re)."""
    return (rf"\b{t} you control|other {t}|\b{t} (creature )?(spells?|cards?)|non-?{t}\b|number of {t}|"
            rf"each {t}\b|target {t}\b|an? {t} you control|whenever (an?|one or more) (other )?{t}|"
            rf"\b{t} (get|gets|have|has|gain|deal|attack)|"
            rf"\b{t}(,|,? or|,? and) [a-z, /]*?(creature )?(cards?|spells?|you control|creatures)\b|"
            rf"sacrifice an? {t}\b|\b{t} offering|amass {t}|(was|is) an? {t}\b|number of [a-z, /]*\b{t}")


LAND_TYPES = {"Forest", "Island", "Mountain", "Plains", "Swamp", "Desert", "Gate", "Cave", "Town", "Sphere", "Lair", "Locus"}


def referenced_types(text: str) -> set[str]:
    """Creature types a line only works with ("Dinosaur spells cost…", "for each Elf", "whenever a Dragon enters").
    "non-Human" is the opposite (works with almost everything), so it doesn't count."""
    from .carddb import CREATURE_TYPES
    out = set()
    for word in set(re.findall(r"[a-z]+", text)):
        ty = _singular(word).capitalize()
        if ty not in CREATURE_TYPES or ty in LAND_TYPES or len(ty) < 3:
            continue
        t = _plural_re(ty.lower())
        if re.search(rf"(?<!non-)(?<!non)\b{t} (creature )?(spells?|cards?)\b|(?<!non-)\b{t} (creatures )?you control|"
                     rf"(?<!non-)other {t}\b|whenever (an?|one or more) (other )?{t}\b|sacrifice an? {t}\b|"
                     rf"(?<!non-)\b{t} (get|gets|have|has|gain)\b|for each {t}\b|number of {t}\b", text):
            out.add(ty)
    return out


def narrow_parts(text: str, own_types=()) -> tuple[set[str], str]:
    """(conditions, text without the narrow sentences). Conditions are creature types or niche mechanics (coin, dice).
    own_types: the card's own creature types. "Whenever an Assassin you control deals combat damage" on an Assassin
    (Etrata) triggers on itself, so it works in any deck."""
    needs, keep = set(), []
    for line in re.split(r"\n|(?<=\.) ", text):
        cond = referenced_types(line) | {k for k, pat in NICHE_RE.items() if re.search(pat, line)}
        # it counts or triggers on itself: Malcolm is a Pirate ("whenever one or more Pirates you control deal damage"),
        # Priest of Titania an Elf ("add {G} for each Elf on the battlefield")
        if cond and own_types and cond <= set(own_types) and re.search(
                r"^whenever (a|an|one or more) [\w-]+ you control|for each [\w-]+ (you control|on the battlefield)", line):
            cond = set()
        rm = restricted_mana(line)
        if rm and keep and re.search(r"\badd\b", keep[-1]):
            keep.pop()  # "{T}: Add {C}{C}." belongs to the restriction that follows it
        cond |= rm
        if cond and not re.search(r"choose a creature type|creature type of your choice|chosen type", line):
            needs |= cond
        else:
            keep.append(line)
    return needs, "\n".join(keep)


def restricted_mana(line: str) -> set[str]:
    """Mana you can only spend on one kind of thing (Soldevi Machinist: artifact abilities; Mishra's Workshop: artifact
    spells; Pentad Prism-like "instant or sorcery" mana): it's only ramp in a deck built around that kind of thing.
    Creature types ("Elemental spells") are already caught as narrow text."""
    m = re.search(r"spend this mana only (?:to|on) ([^.]*)|can't be spent to cast non(\w+)", line)
    if not m:
        return set()
    what = (m.group(1) or m.group(2) or "").lower()
    out = set()
    if "artifact" in what:
        out.add("artifacts")
    if re.search(r"instant|sorcery", what) and "creature" not in what:
        out.add("spellslinger")
    if "{x}" in what:
        out.add("big_mana")
    return out


def narrow_ok(card: Card, profile: dict) -> bool:
    """Does the commander care about what this card's narrow text needs (its creature type, coin flips, dice, or the
    one kind of spell its mana can pay for)?"""
    needs = card.tags["narrow"]["needs"]
    if not needs or needs & (set(profile.get("typal", ())) | set(profile.get("refs", ())) | set(profile.get("themes", {}))):
        return True
    # "Legendary Humans you control have indestructible" (General's Enforcer) protects a Human commander (Mr. House)
    return card.tags["narrow"]["roles"] <= {"protection"} and bool(card.tags["narrow"]["roles"]) and needs <= profile.get("cmd_types", set())


def effective_cmc(card: Card, roles: set | None = None) -> float:
    """X spells are never really cheap (count X as 2); useful free spells (Force of Will…) count as 1."""
    roles = roles if roles is not None else (card.tags.get("roles") or set())
    paid_alt = re.search(r"you may pay ((?:\{[^}]+\})+) rather than pay (this spell's|its) mana cost", card.oracle_text, re.I)
    if paid_alt and not CONDITIONAL_FREE_RE.search(card.oracle_text):
        return float(min(card.cmc, _mana_count(paid_alt.group(1))))  # Fervent Mastery: {2}{R}{R} instead of five, not free
    if roles - {"wincon"} and re.search(r"rather than pay (this spell's|its) mana cost", card.oracle_text, re.I) \
            and not CONDITIONAL_FREE_RE.search(card.oracle_text):
        return min(card.cmc, 1.0)
    if re.search(r"(this spell|it) costs \{1\} less to cast for each|costs \{x\} less to cast, where x|^convoke|\bdelve\b|\bimprovise\b|affinity for",
                 card.oracle_text, re.I | re.M) or "Convoke" in card.keywords or "Delve" in card.keywords or "Affinity" in card.keywords:
        return max(min(card.cmc, 2.0), card.cmc - 5)  # usually much cheaper in a real game
    pact = re.search(r"at the beginning of your next upkeep, pay ((?:\{[^}]+\})+)\. if you don't, you lose the game", card.oracle_text, re.I)
    if pact and not roles & {"counter", "tutor", "removal", "protection"}:
        # Pact of the Titan: free today, five mana tomorrow (or you lose). Free interaction/tutors (Pact of Negation,
        # Slaughter Pact) are the exception: you cast them on the turn you win or to survive one
        return float(sum(int(x) if x.isdigit() else 1 for x in re.findall(r"\{([^}]+)\}", pact.group(1))))
    susp = re.search(r"suspend (\d+)\s*[—-]\s*((?:\{[^}]+\})*)", card.oracle_text, re.I)
    if susp and not card.mana_cost and not card.is_land:
        # Wheel of Fate, Ancestral Vision, Lotus Bloom: no mana cost, but you wait N turns. Not a free spell.
        return float(int(susp.group(1)) + sum(int(x) if x.isdigit() else 1 for x in re.findall(r"\{([^}]+)\}", susp.group(2))))
    # a cheaper way to cast it that keeps what the card is played for (catalog F5): evoke on an ETB creature
    # (Mulldrifter, Shriekmaw), flashback on a spell you'll loot away first (Echo of Eons; +1 for getting it there)
    alt = []
    ev = re.search(r"(?:^|\n)evoke ((?:\{[^}]+\})+)", card.oracle_text, re.I)
    if ev and re.search(r"when (this creature|~|[^.]*) enters", card.oracle_text, re.I):
        alt.append(_mana_count(ev.group(1)))
    if re.search(r"(?:^|\n)evoke—exile an? \w+ card from your hand", card.oracle_text, re.I):
        alt.append(1)  # Solitude, Fury: pitch-evoke, free (it costs a card)
    fb = re.search(r"(?:^|\n)flashback ((?:\{[^}]+\})+)", card.oracle_text, re.I)
    if fb and card.cmc >= 5:
        alt.append(_mana_count(fb.group(1)) + 1)
    if alt and min(alt) < card.cmc and "{X}" not in card.mana_cost:
        return float(min(alt))
    kick = re.search(r"(?:multi)?kicker \{(\d+)\}", card.oracle_text, re.I)
    if card.cmc == 0 and kick and not card.is_land:
        return float(kick.group(1))  # Everflowing Chalice does nothing for {0}
    act = re.search(r"(?:^|\n)\{(\d+)\}[^:\n]*: (destroy|exile|draw|search|(it|~|this \w+) deals?|counter|return)", card.oracle_text, re.I)
    if act and int(act.group(1)) >= 3 and not card.is_creature and not card.is_land:
        return float(card.cmc + int(act.group(1)))  # Universal Solvent: {1} to cast, {7} to do anything
    halves = card.mana_cost.split(" // ")
    if len(halves) == 2 and all(halves) and not card.is_creature and "Adventure" not in card.type_line:
        # a split card or a Room (Wax // Wane, Unholy Annex // Ritual Chamber): you cast one half, not the sum
        return float(min(_mana_count(h) for h in halves))
    return card.cmc + 2 * card.mana_cost.count("{X}")


def _mana_count(cost: str) -> int:
    return sum(int(x) if x.isdigit() else (0 if x in ("X", "x") else 1) for x in re.findall(r"\{([^}]+)\}", cost))


POPULARITY_WEIGHT = 0.6  # Lucas (3/12/2026): "sí, como un peso moderado"


def popular_quality(card: Card) -> float | None:
    """What all of Commander thinks of the card (EDHREC rank across every deck, NOT this commander's): 0..10."""
    rank = card.edhrec_rank
    if not rank or card.is_land:
        return None
    import math
    return max(2.0, min(10.0, 10.0 - 1.25 * math.log10(rank)))  # #1 → 10, #100 → 7.5, #1000 → 6.25, #10000 → 5


def with_popularity(card: Card, heuristic: float) -> float:
    """Moderate weight: lifts cards that everyone plays and the text rules underrate (Lightning Greaves, Chaos Warp);
    never pushes down an obscure card, so underdogs still win on synergy."""
    pop = popular_quality(card)
    if pop is None or pop <= heuristic:
        return heuristic
    return round(heuristic + POPULARITY_WEIGHT * (pop - heuristic), 2)


CLONE_RE = re.compile(r"(enter|enters) as a copy of (a|an|any|target) (artifact or )?creature|becomes? a copy of (target|another target) creature", re.I)
OPPONENT_ENGINE_RE = re.compile(r"whenever (an|each) opponent (casts|draws|searches|activates|plays|attacks)[^.]*,"  # not "discards": Waste Not needs you to make them
                                r"[^.]*(draw|create|recruit|connive|add |treasure|scry|surveil|gain control|loses? \d+ life|deals? \d+ damage|amass)", re.I)


def power_score(card: Card, text: str, roles: set) -> float:
    """Card quality heuristic from what the card does and what it costs (0..10). No popularity."""
    if card.is_land:
        return 5.0
    s = 4.0
    cmc = effective_cmc(card, roles)
    s += max(0.0, 3.0 - cmc) * 0.6          # cheap is good
    s -= max(0.0, cmc - 5) * 0.5            # expensive needs to be worth it
    if instant_speed(card):
        s += 0.8
    if re.search(r"\bwhenever\b|at the beginning of (?!(the|your) next)", re.sub(r"(sacrifice|exile|destroy) (it|that creature|that token|them)[^.]*at the beginning of the next end step|at the beginning of the next end step, (sacrifice|exile)", "", text)):
        s += 0.8                             # repeatable value
    if CLONE_RE.search(text):
        s += 0.6                             # copies the best creature at the table, or a combo piece
    if OPPONENT_ENGINE_RE.search(text):
        s += 1.0                             # fed by three opponents' turns (Rhystic Study, Esper Sentinel, The Queen of Dale)
    if re.search(r"for each|\bx\b|double", text):
        s += 0.5                             # scales in multiplayer
    if re.search(r"each opponent|each other player", text):
        s += 0.5
    if re.search(r"draw (two|three|four|x)", text):
        s += 0.6
    if re.search(r"choose (one|two)|choose one or more", text):
        s += 0.4
    if re.search(r"you may pay \{0\}|without paying its mana cost|free", text):
        s += 0.4
    s += 0.35 * len(roles - {"wincon"})       # multi-role cards are efficient
    if "Planeswalker" in card.type_line:
        s += 1.0                             # a loyalty ability every turn is repeated value
    if "ramp" in roles:
        # net mana: Sol Ring / Mana Crypt tap for two for free; a 2-mana rock that fixes is the normal bar
        if re.search(r"(^|\n)\{t\}: add (\{c\}\{c\}|\{[wubrgc]\}\{[wubrgc]\}|two mana|three mana)", text):
            s += 1.5
        elif cmc <= 2 and re.search(r"(^|\n)\{t\}: add one mana of any color|(^|\n)\{t\}: add \{[wubrg]\} or \{[wubrg]\}", text):
            s += 0.5
    if cmc <= 3 and re.search(r"^counter target spell\.?$|(destroy|exile) target (creature|nonland permanent|permanent|artifact or enchantment)\.|"
                              r"owner of target permanent shuffles it into", text, re.M) \
            and not re.search(r"unless its controller pays|target (creature|spell) with (mana value|power)", text):
        s += 1.0  # cheap, unconditional answer (Counterspell, Swords to Plowshares, Beast Within)
    if "wincon" in roles:
        s += 1.0
    if card.game_changer:
        s += 1.5
    if re.search(r"target (blue|black|red|green|white) |if (it's|it is|that spell is) (blue|black|red|green|white)|target (nonblack|nonartifact) creature with", text):
        s -= 1.2  # narrow / color-hoser interaction
    if re.search(r"\bdefender\b|can't attack or block|enters tapped", text) and not card.is_land:
        s -= 0.5
    return round(max(0.0, min(10.0, s)), 2)


# --------------------------------------------------------- commander profile
def apply_themes(profile: dict, themes: list[str] | None) -> dict:
    """The player picks the plan (Lucas: 'decirle el theme'): replaces the detected themes and tribes.
    Entries are theme keys ("treasure", "tokens") or "typal:Robot"."""
    if themes is None:
        return profile
    prof = {}
    for t in themes:
        if t.startswith("typal:"):
            continue
        prof[t] = profile["themes"].get(t) or {"enabler": 1.0, "payoff": 1.5}
        prof[t] = {"enabler": max(prof[t]["enabler"], 1.0), "payoff": max(prof[t]["payoff"], 1.5)}  # chosen = it matters
    typal = {t[6:] for t in themes if t.startswith("typal:")}
    weight = {t: max(profile.get("typal_weight", {}).get(t, 0), 2.0) for t in typal}
    return dict(profile, themes=prof, typal=typal, typal_weight=weight, chosen=list(themes))


PICKABLE_THEMES = ["tokens", "treasure", "aristocrats", "counters", "minus_counters", "spellslinger", "creature_spells", "artifacts", "enchantments",
                   "graveyard", "reanimator", "lifegain", "landfall", "blink", "voltron", "attack", "draw_matters", "wheels", "discard",
                   "big_mana", "big_power", "topdeck", "bottom", "opp_search", "storm", "mill", "infect", "superfriends", "group_slug", "vehicles", "dice", "face_down", "untap_cmd", "life_loss", "villainous", "legends", "stax", "goad", "goad_politics", "artifact_tokens", "permanent_recast"]


def plan_text(card: Card) -> str:
    """The part of a commander's text that is its plan (catalog F1): not what it's protected from ("protection from
    Humans" isn't a Human deck), not what it pays (a discard or life COST doesn't need discard payoffs), not a
    planeswalker's ultimate (Windgrace's −11 Cat Warriors), not the life it gains on the side of a drain."""
    t = _text(card)
    t = re.sub(r"(protection|hexproof) from [^.\n]*", " ", t)
    t = re.sub(r"(^|\n)[−-](\d+):[^\n]*", lambda m: m.group(0) if int(m.group(2)) < 7 else m.group(1), t)
    lines = []
    for line in t.split("\n"):
        m = re.match(r"([^:]*\{[^:]*|[^:]*(pay|discard|sacrifice|tap)[^:]*):(.*)$", line)
        if m and not line.startswith(("when", "whenever", "at ")):
            cost = re.sub(r"(,\s*)?(discard (a|two|\w+) cards?|pay (\d+|x|one|two) life)", "", m.group(1))
            line = cost + ":" + m.group(3)
        lines.append(line)
    t = "\n".join(lines)
    t = re.sub(r"(loses? (\d+|x|that much) life) and you gain (\d+|x|that much) life", r"\1", t)
    return t


def enabler_text(t: str) -> str:
    """The part of a commander's plan text that says what YOU do: not what opponents do to trigger it ("whenever an
    opponent scries, surveils, or searches" isn't a self-mill plan: River Song), not its own keywords (Tawnos' haste
    isn't an attack plan)."""
    t = re.sub(r"whenever (an|each) opponent (\w+, )*(\w+,? (or|and) )?[^,.]*,", "whenever,", t)
    t = re.sub(r"(^|\n)((flying|haste|vigilance|trample|menace|reach|deathtouch|lifelink|first strike|double strike|ward \{[^}]*\}|"
               r"hexproof|indestructible|defender|flash|partner)(, )?)+(?=\n|$)", r"\1", t)
    return t


def commander_profile(commander: Card, partner: Card | None = None) -> dict:
    """What the commander wants: themes with weights and whether it is an enabler or payoff."""
    prof: dict[str, dict] = {}
    for c in filter(None, (commander, partner)):
        tag_card(c)
        pt = plan_text(c)
        own = theme_tags(c, enabler_text(pt))
        for t, v in theme_tags(c, pt).items():
            en = v["enabler"] and (own.get(t) or {}).get("enabler")
            if not en and not v["payoff"]:
                continue
            p = prof.setdefault(t, {"enabler": 0.0, "payoff": 0.0})
            p["enabler"] = max(p["enabler"], 1.0 if en else 0.0)
            p["payoff"] = max(p["payoff"], 1.5 if v["payoff"] else 0.0)
    # damage or a bonus equal to the commander's OWN power (River Song's Spoilers) grows with counters on it, not with
    # big creatures elsewhere in the deck
    if "big_power" in prof:
        own_power = [bool(re.search(r"(^|\. |then |, )~ [^.]*equal to its power|equal to ~'s power", sent))
                     for c in filter(None, (commander, partner)) for sent in re.split(r"(?<=[.\n])\s*", plan_text(c))
                     if THEMES_RE["big_power"][1].search(sent)]
        if own_power and all(own_power):
            prof.pop("big_power")
    # it copies or uses abilities of artifacts (Tawnos, Urza's Apprentice; Rings of Brighthearth on a stick): an
    # artifact with a real activated or triggered ability is the plan, a plain rock or a vanilla artifact isn't
    for c in filter(None, (commander, partner)):
        if re.search(r"abilit(y|ies)[^.]*(from|of) (an|target|each)? ?artifacts?( source)?|artifact sources?", plan_text(c)):
            a = prof.setdefault("artifacts", {"enabler": 0.0, "payoff": 0.0})
            a["payoff"] = max(a["payoff"], 1.5)
            a["abilities"] = True
    # a token payoff that counts creatures entering (Purphoros, Impact Tremors-style) gets nothing from Treasures or Clues
    if "tokens" in prof and prof["tokens"]["payoff"]:
        pts = " ".join(plan_text(c) for c in filter(None, (commander, partner)))
        if re.search(r"(creature|token)s? (you control )?enters?|creature tokens?|creatures you control", pts) and not re.search(
                r"tokens? you control(?! enter)|if you would create (one or more|a) tokens?|treasure|food|clue", pts):
            prof["tokens"]["creature_only"] = True
    # an artifact CAST trigger (Sai, Master Thopterist): Treasures and Clues aren't cast, so only artifact cards feed it,
    # and a cheap one is a spell that brings a body with it (B3 lists, Lucas 8/12)
    if (prof.get("artifacts") or {}).get("payoff"):
        pts = " ".join(plan_text(c) for c in filter(None, (commander, partner)))
        if re.search(r"whenever you cast an artifact spell", pts) and not re.search(
                r"whenever (an|one or more|another) artifacts? (you control )?(enters|is put into|leaves)|for each artifact you control|"
                r"artifacts you control (get|have)|affinity for artifacts|improvise|metalcraft", pts):
            prof["artifacts"]["cast_only"] = True
    # it counts artifact CREATURES (Missy: "each artifact creature you control deals 1 damage"): a mana rock or a
    # Treasure is no Cyberman. Before (Lucas 16/12) 20 rocks read as Missy's plan and pushed her Cybermen out
    if (prof.get("artifacts") or {}).get("payoff"):
        pts = " ".join(plan_text(c) for c in filter(None, (commander, partner)))
        if re.search(r"artifact creatures? you control", pts) and not re.search(
                r"whenever (an|one or more|another) artifacts? (you control )?(enters|is put into|leaves)|for each artifact you control|"
                r"(?<!creature )(?<!creatures )artifacts you control|affinity for artifacts|improvise|metalcraft|artifact spells? (you cast )?cost|"
                r"whenever you cast an artifact spell|if you control an artifact\b", pts):
            prof["artifacts"]["creature_only"] = True
    # "inverted voltron" (The Rani): the aura/equipment it hands out goads the creature it buffs, which is an
    # opponent's: that's goad, not a reason to load your own creatures with auras
    for c in filter(None, (commander, partner)):
        if "voltron" in prof and re.search(r"(enchanted|equipped) creature [^.]*(is goaded|attacks each combat)", c.text):
            prof.pop("voltron")
            g = prof.setdefault("goad", {"enabler": 0.0, "payoff": 0.0})
            g["enabler"], g["payoff"] = 1.0, max(g["payoff"], 1.5)
    # an aura TOKEN the commander puts on another creature (Mark of the Rani) isn't a tokens or enchantments plan:
    # nothing of yours gets wider and no enchantment of yours stays. Only if the rest of its text doesn't ask for them.
    for c in filter(None, (commander, partner)):
        tx = _text(c)
        if not re.search(AURA_TOKEN_RE, tx):
            continue
        rest = re.sub(AURA_TOKEN_RE, " ", tx)
        for t in ("tokens", "enchantments"):
            en, pay = THEMES_RE[t]
            if t in prof and not prof[t]["payoff"] and not en.search(rest) and not any(
                    THEMES_RE[t][0].search(_text(o)) or THEMES_RE[t][1].search(_text(o)) for o in filter(None, (commander, partner)) if o is not c):
                prof.pop(t)
    # a repeatable sacrifice outlet as commander (Yawgmoth, Korvold-style "sacrifice another creature:") cashes in on
    # every body that dies or comes back: it's the PAYOFF of aristocrats fodder
    for c in filter(None, (commander, partner)):
        if re.search(r"(^|\n)[^:\n]*sacrifice (another|a) (creature|permanent|nontoken creature)[^:\n]*:", _text(c)):
            a = prof.setdefault("aristocrats", {"enabler": 0.0, "payoff": 0.0})
            a["payoff"] = max(a["payoff"], 1.5)
    # a commander that fetches or brings back a card type (Zur: enchantments; Sharuum: artifacts) cashes in on that type
    for c in filter(None, (commander, partner)):
        for ty, theme in (("artifact", "artifacts"), ("enchantment", "enchantments")):
            if re.search(rf"(search your library for|return|put) (an?|target|up to \w+ target|up to \w+) ({ty}|[^.]{{0,20}}{ty}) cards?", plan_text(c)):
                a = prof.setdefault(theme, {"enabler": 0.0, "payoff": 0.0})
                a["payoff"] = max(a["payoff"], 1.5)
    # a stax commander (Lavinia, Grand Arbiter): the deck is more locks, so stax pieces are its plan
    for c in filter(None, (commander, partner)):
        if "stax" in c.tags.get("roles", ()):
            a = prof.setdefault("stax", {"enabler": 0.0, "payoff": 0.0})
            a["enabler"], a["payoff"] = 1.0, max(a["payoff"], 1.5)
    # recursion of ONE card type is that type's plan, not a graveyard deck (Windgrace: lands; Sharuum: artifacts):
    # Reanimate or Victimize don't help them
    for c in filter(None, (commander, partner)):
        pt = plan_text(c)
        m = re.findall(r"return (?:up to \w+ )?(?:target |an? )?(\w+) cards? from your graveyard", pt)
        if m and "graveyard" in prof and not re.search(r"(creature|permanent|nonland) cards? (from|in) your graveyard|cast [^.]*from your graveyard|play [^.]*from your graveyard", pt):
            kinds = set(m)
            if kinds <= {"land", "artifact", "enchantment"}:
                prof.pop("graveyard", None)
                prof.pop("reanimator", None)
                if "land" in kinds:
                    a = prof.setdefault("landfall", {"enabler": 0.0, "payoff": 0.0})
                    a["enabler"], a["payoff"] = max(a["enabler"], 1.0), 1.5
    # group hug (catalog N7: Kynaios, Phelddagrif): what it hands to every player IS the plan, so the deck wants more of
    # it (Howling Mine, wheels) and what cashes in on it (Smothering Tithe)
    for c in filter(None, (commander, partner)):
        if re.search(r"each (player|opponent)( who [^.]*)?( may)? (draws?|puts?|creates?|gains?|untaps?)|"
                     r"target opponent (may )?(draws?|creates?|gains?)", plan_text(c)):
            a = prof.setdefault("wheels", {"enabler": 0.0, "payoff": 0.0})
            a["enabler"], a["payoff"] = 1.0, max(a["payoff"], 1.5)
    # spellslinger "enabler" for a commander just means it's an instant: ignore
    for t in ("spellslinger", "creature_spells", "legends", "big_power", "permanent_recast"):
        if t in prof and not prof[t]["payoff"]:
            prof.pop(t)
    # typal: commander that cares about its own creature types
    typal: set[str] = set()
    weight: dict[str, float] = {}
    from .carddb import CREATURE_TYPES
    # -1/-1 counters (Yawgmoth) aren't a +1/+1 counters plan, even if it proliferates
    if "counters" in prof and all(re.search(r"-1/-1 counter", _text(c)) and not re.search(r"\+1/\+1", _text(c))
                                  for c in filter(None, (commander, partner)) if THEMES_RE["counters"][0].search(plan_text(c))
                                  or THEMES_RE["counters"][1].search(plan_text(c))):
        prof.pop("counters")
    for c in filter(None, (commander, partner)):
        tx = plan_text(c)
        # 1) the commander's own types, when its text talks about them
        for ty in creature_types(c):
            if re.search(rf"\b{re.escape(ty.lower())}s?\b", tx) or "creature type" in c.text:
                weight[ty] = 2.0
        # 2) any creature type the text cares about ("Rabbits you control", "other Dogs", "Pirate spells")
        for word in set(re.findall(r"[a-z]+", tx)):
            ty = _singular(word).capitalize()
            if ty not in CREATURE_TYPES or len(ty) < 3:
                continue
            t = _plural_re(ty.lower())
            if re.search(_type_ref_re(t), tx):
                weight[ty] = max(weight.get(ty, 0), 2.0)
            elif re.search(rf"create [^.]*\b{t}\b[^.]*?creature tokens?", tx):
                weight[ty] = max(weight.get(ty, 0), 0.5)  # makes them, doesn't care (Jinnie's Cats and Dogs: catalog F1)
    typal = {t for t, w in weight.items() if w >= 1.0}
    refs = {k for c in filter(None, (commander, partner)) for k, pat in NICHE_SOURCE_RE.items() if re.search(pat, _text(c))}
    # Winota: "whenever a non-Human creature you control attacks" -> cheap non-Humans are the triggers, Humans are the hits
    attack_not = {m.capitalize() for c in filter(None, (commander, partner))
                  for m in re.findall(r"whenever (?:a|one or more) non-?(\w+) creatures? you control attacks?", _text(c))}
    # Minn: "whenever an Illusion you control dies ... that creature's power" -> only big Illusions count, not any fatty
    big_types: set[str] = set()
    if "big_power" in prof:
        for c in filter(None, (commander, partner)):
            for sent in re.split(r"(?<=[.\n])\s*", _text(c)):
                if not THEMES_RE["big_power"][1].search(sent):
                    continue
                for word in re.findall(r"[a-z]+", sent):
                    ty = _singular(word).capitalize()
                    if ty in CREATURE_TYPES and len(ty) >= 3 and ty not in ("Creature",):
                        big_types.add(ty)
    texts = " ".join(_text(c) for c in filter(None, (commander, partner)))
    return {"themes": prof, "typal": typal, "typal_weight": weight, "commander": commander.name, "refs": refs,
            # it cashes in on opponents' creatures hitting each other (The Rani's clues, Kardur's drain): pumping a goaded
            # creature is more damage between them, never at you
            "goad_damage": "goad" in prof and bool(re.search(GOAD_DAMAGE_RE, texts)),
            # it pays off "goaded" creatures specifically: real goad beats "attacks if able"
            "goaded_payoff": bool(re.search(r"\bgoaded creatures?\b", texts)),
            # it cashes in on ANY creature dying, the opponents' too (Missy steals them, Syr Konrad and Elenda grow on
            # them): a symmetric wrath is fuel, not a hit on its own board (Lucas 16/12, Missy)
            "any_death": bool(re.search(r"whenever (another |a )?(non-?\w+ |nontoken )*creature dies", texts)),
            "big_power_types": big_types,
            "attack_not": {_singular(t.lower()).capitalize() for t in attack_not},
            "cheat": cheat_profile([c for c in (commander, partner) if c]),
            "cmd_types": {t for c in filter(None, (commander, partner)) for t in creature_types(c)},
            "sink": any(mana_sink(c) is not None for c in filter(None, (commander, partner))),
            # it makes creature tokens again and again (Krenko, Sai, Bitterblossom-style): spare bodies are fodder, so
            # a free sac outlet that turns them into damage or cards (Goblin Bombardment) is a payoff (B3 lists, 8/12)
            "fodder": any(re.search(r"((^|\n)[^:\n]*\{t\}[^:\n]*:|whenever|at the beginning)[^.\n]*create [^.]*creature tokens?", _text(c))
                          for c in filter(None, (commander, partner)))}


AURA_TOKEN_RE = r"create [^.]*\baura enchantment token[^.]*attached to (another )?(target )?(creature|permanent)[^.]*\.?"
GOAD_DAMAGE_RE = (r"goaded creatures? [^.]*deals? (combat )?damage|creatures? (your opponents control|you don't control|an opponent controls) "
                  r"[^.]*deals? combat damage|whenever an attacking creature dies|attacks one of your other opponents")
# auras and tricks for SOMEONE ELSE's creature: +X/+X on an enchanted/target creature, double strike, "can't attack you"
PUMP_OTHER_RE = re.compile(r"(^|\n)enchant creature\b(?![^\n]*you control)[\s\S]*enchanted creature (gets \+\d|has double strike|[^.]*can't attack you)|"
                           r"(?<!you control )\b(two )?target creatures? (each )?(gets? \+\d+/\+\d+|gains double strike)(?! [^.]*you control)", re.I)


IRREGULAR = {"elves": "elf", "dwarves": "dwarf", "wolves": "wolf", "werewolves": "werewolf", "fungi": "fungus",
             "mice": "mouse", "octopi": "octopus", "djinn": "djinn", "sphinxes": "sphinx", "foxes": "fox",
             "allies": "ally", "zombies": "zombie", "faeries": "faerie"}


def _singular(w: str) -> str:
    if w in IRREGULAR:
        return IRREGULAR[w]
    from .carddb import CREATURE_TYPES
    for cut in (0, 1, 2):
        base = w[:-cut] if cut else w
        if cut and not w.endswith("s"):
            break
        if base.capitalize() in CREATURE_TYPES:
            return base
    return w


def _plural_re(t: str) -> str:
    plurals = {t, t + "s", t + "es"} | {k for k, v in IRREGULAR.items() if v == t}
    return "(?:" + "|".join(sorted(map(re.escape, plurals), key=len, reverse=True)) + ")"


# ------------------------------------------------- commanders that put creatures into play for free
CHEAT_PATTERNS = [
    ("library", r"until you reveal an? (?:nonlegendary |nonland )?((?:\w+ )*?)creature card[^.]*\.\s*(?:you may )?put (?:that card|it) onto the battlefield"),
    ("library", r"look at the top \w+ cards[^.]*\.\s*you may put an? ((?:\w+ )*?)creature card( with power \d+ or greater)? from among them onto the battlefield"),
    ("hand", r"put an? ((?:[\w,]+ )*?)creature card( with [^.]*?)? from your hand onto the battlefield"),
    ("graveyard", r"(?:put|return) target ((?:\w+ )*?)creature card from (?:a|your) graveyard (?:onto|to) the battlefield"),
]


def cheat_profile(cmds: list) -> dict | None:
    """How the commander gets creatures into play without casting them, and any limits (types, power)."""
    for c in cmds:
        t = c.text
        for kind, pat in CHEAT_PATTERNS:
            m = re.search(pat, t)
            if not m:
                continue
            if re.search(r"mana value (is )?(less than|\d+ or less)", t[m.start(): m.end() + 80]):
                continue  # Meren-style: only cheap things, no "bomb" plan
            words = re.findall(r"[a-z]+", m.group(1) or "")
            types = {w.capitalize() for w in words if w not in ("a", "an", "or", "and", "non", "nonland", "nonlegendary", "legendary")}
            pw = re.search(r"power (\d+) or greater", m.group(0))
            fixed = bool(re.search(r"base power and toughness \d+/\d+", t[m.start(): m.end() + 160]))
            return {"kind": kind, "by": c.name, "types": types, "min_power": int(pw.group(1)) if pw else 0, "fixed_pt": fixed}
    return None


def cheat_fits(card: Card, cheat: dict | None) -> bool:
    if not cheat or not card.is_creature or card.is_land:
        return False
    if cheat["types"] and not (creature_types(card) & cheat["types"]) and "Changeling" not in card.keywords:
        return False
    if cheat["min_power"] and not ((card.power or "").isdigit() and int(card.power) >= cheat["min_power"]):
        return False
    return True


HAYMAKER_RE = re.compile(r"you win the game|take an extra turn|extra turn after this one|each opponent loses (half|\d{2}|x)|"
                         r"(destroy|exile) all (nonland )?(permanents|creatures|artifacts)|gain control of all|"
                         r"annihilator|"
                         r"creatures you control (gain [^.]*? and )?get \+x/\+x[^.]*where x is the number of|"  # Craterhoof, Overwhelming Stampede
                         r"creatures you control get \+(\d+)/\+\d+ and gain (trample|double strike)|"
                         r"each opponent sacrifices (two|three|half|\w+ permanents)|double (the damage|your life)")


def is_mld(card: Card) -> bool:
    v = card.__dict__.get("_mld")  # cached: the commander ranking asks ~2 million times
    if v is None:
        from .bracket import is_mld as _mld
        v = card.__dict__["_mld"] = not card.is_land and _mld(card)
    return v


def is_haymaker(card: Card) -> bool:
    """A card that wins or breaks the game when it resolves (Craterhoof, Blightsteel, Expropriate, Armageddon…)."""
    v = card.__dict__.get("_haymaker")
    if v is None:
        v = card.__dict__["_haymaker"] = _is_haymaker(card)
    return v


ALT_WIN_RE = re.compile(r"(if|as long as) (you control|there are) [^.]*(\w+) or more[^.]*you win the game|"
                        r"you win the game if you control|while your library has no cards in it, you win the game|greater than or equal to the number of cards in your library, you win the game|if [^.]*(twenty|\d{2}|eight|ten|seven) or more [^.]*you win the game")


def _is_haymaker(card: Card) -> bool:
    if card.is_land:
        return False
    if ALT_WIN_RE.search(card.text) and not re.search(r"take an extra turn|each opponent loses (half|\d{2})", card.text):
        return False  # Revel in Riches, Mechanized Production: a slow alt-win you build towards, not a game-ender;
        # Laboratory Maniac, Thassa's Oracle: combo pieces, they win only with what empties your library
    if is_mld(card) and card.cmc >= 3 and card.cmc + activation_mana(card) <= 7:
        return True  # with your board already out, nobody else gets to play the game (not Ember Swallower: 4 + 7 for it)
    if HAYMAKER_RE.search(card.text) and (card.cmc >= 4 or re.search(r"win the game|extra turn", card.text)):
        return True
    return card.is_creature and card.cmc >= 6 and bomb_score(card) >= 2.4


def activation_mana(card: Card) -> float:
    """Extra mana to pay before the card does its big thing: a monstrosity / activated ability that carries the effect
    (Ember Swallower: {5}{R}{R} to make everyone sacrifice three lands). 0 when it happens on cast or on entering."""
    text = card.oracle_text.lower()
    if re.search(r"^when [^.]*enters|^when you cast", text, re.M) or re.search(r"Instant|Sorcery", card.type_line):
        return 0.0
    best = 0.0
    for line in text.split("\n"):
        m = re.match(r"((?:\{[^}]+\}\s*,?\s*)+):\s*(monstrosity|adapt)?", line)
        if m and (m.group(2) or re.search(r"sacrifices?|destroy|lands", line)):
            best = max(best, sum(int(x) if x.isdigit() else (0 if x in ("t", "q", "x") else 1)
                                 for x in re.findall(r"\{([^}]+)\}", m.group(1))))
    return best


def bomb_score(card: Card) -> float:
    """How much a creature is worth when its mana cost doesn't matter (0..4)."""
    t = card.text
    pw = int(card.power) if (card.power or "").isdigit() else 0
    s = 0.0
    s += 0.8 if pw >= 6 else 0.0
    s += 0.7 if pw >= 10 else 0.0
    kw = {k.lower() for k in card.keywords}
    s += 0.4 * len(kw & {"trample", "flying", "indestructible", "annihilator", "infect", "double strike", "hexproof", "shroud", "ward"})
    if re.search(r"when [^.]*enters|whenever [^.]*attacks|at the beginning of", t):
        s += 0.8
    if re.search(r"each opponent|all (other )?creatures|each player|extra turn|wins? the game|destroy all|exile all", t):
        s += 0.6
    s += min(1.0, max(0.0, card.cmc - 5) * 0.25)  # what you're skipping paying
    if "infect" in kw and pw >= 10:
        s += 1.5  # one hit kills a player
    return round(min(4.0, s), 2)


# an ability worth copying: a trigger, or an activation that isn't just mana ({T}: Add {C} can't be copied)
ARTIFACT_ABILITY_RE = re.compile(r"(^|\n)(when|whenever|at the beginning)\b|(^|\n)[^:\n]*(\{[^}]*\}|sacrifice|tap)[^:\n]*: (?!add\b)", re.I)

THEME_FAMILY = {"artifacts": "artifacts", "artifact_tokens": "artifacts", "treasure": "artifacts",
                "graveyard": "graveyard", "reanimator": "graveyard"}


def synergy(card: Card, profile: dict) -> tuple[float, list[str]]:
    """How well a card plugs into the commander's plan. Returns (score, reasons)."""
    tag_card(card)
    score = 0.0
    reasons = []
    fam_scores: dict[str, list[float]] = {}
    attack_not = profile.get("attack_not") or set()
    for t, w in profile["themes"].items():
        ct = card.tags["themes"].get(t)
        if not ct:
            continue
        if t == "attack" and card.tags["types"] & attack_not:
            continue  # a Human attacking doesn't trigger Winota
        if t == "tokens" and w.get("creature_only") and not ct["payoff"] and not re.search(
                r"creature tokens?|\d+/\d+ [^.]*tokens?|populate|amass|token that's a copy of [^.]*creature", _text(card)):
            continue  # a Treasure isn't a creature entering for Purphoros
        if t == "artifacts" and w.get("cast_only") and not ct["payoff"] and "Artifact" not in card.type_line:
            continue  # a Treasure maker isn't an artifact spell for Sai
        if t == "artifacts" and w.get("creature_only") and not (
                ct["payoff"] and re.search(r"artifact creature|whenever (an|one or more|another) artifacts? (you control )?"
                                           r"(enters|is put into|leaves|dies)|sacrifice (an|another) artifact", _text(card))
                or ct["enabler"] and (card.is_creature and "Artifact" in card.type_line
                                      or re.search(r"artifact creature|(thopter|servo|construct|golem|myr|cyberman|dalek)[^.]*tokens?", _text(card)))):
            # Missy counts artifact CREATURES: a rock, a Treasure or an artifact-spell payoff (Storm-Kiln Artist) is no Cyberman
            continue  # a rock isn't an artifact creature for Missy
        if t == "big_power" and profile.get("big_power_types") and not ct["payoff"] \
                and not (card.tags["types"] & profile["big_power_types"] or "Changeling" in card.keywords):
            continue  # Minn only cares about the power of its Illusions
        # enablers feed a payoff commander, payoffs reward an enabler commander
        s = 0.0
        if ct["enabler"]:
            # just being an artifact for Sharuum (Meekstone) is a small plus, not a reason to play the card: the deck
            # is full of artifacts anyway (reference lists, Lucas 6/12)
            k = 1.0
            if ct.get("type_only"):
                # a cast trigger (Chulane, Niv-Mizzet) pays per spell: a cheap one is a card that replaces itself
                k = 0.7 if (t in ("creature_spells", "spellslinger") or w.get("cast_only")) and card.cmc <= 2 else 0.4
                if t == "artifacts" and w.get("abilities") and ARTIFACT_ABILITY_RE.search(_text(card)):
                    k = 1.0  # Tawnos copies it: an artifact whose ability does something (Clock of Omens, Spellbombs, Myr Battlesphere)
            s += (w["payoff"] + 0.4 * w["enabler"]) * k
        if ct["payoff"] and (t != "untap_cmd" or w["enabler"]):  # another {T} card doesn't help untap Rowan; it does with Saryth
            s += w["enabler"] + 0.6 * w["payoff"]
        if t == "untap_cmd" and ct["payoff"] and w["enabler"] and PINGER_RE.search(card.text):
            s += 1.0  # a pinger untapped again and again (Saryth, Ioreth, Pemmin's Aura): damage every untap
        if t == "face_down" and w["enabler"] and re.search(r"face-down creatures you control (have|get|gain)", card.text, re.I):
            s += 1.5  # every face-down body the commander makes gets this ability (Etrata: cast the real card for free)
        if t == "big_power" and ct["enabler"] and w["payoff"]:
            s += big_for_cost(card)  # a 7-power 3-drop is worth far more here than a 5-power 5-drop
        if s:
            fam = THEME_FAMILY.get(t, t)
            fam_scores.setdefault(fam, []).append(s)
            reasons.append(t)
    # themes that read the same text (a Treasure maker is "artifacts", "artifact_tokens" and "treasure"; a self-mill
    # card is "graveyard" and "reanimator") pay once in full, the overlap a little (Sai's Treasure makers over its
    # cheap artifacts, Syr Konrad's Ghoulsteed: B3 lists, Lucas 8/12)
    for v in fam_scores.values():
        score += max(v) + 0.3 * (sum(v) - max(v))
    g = profile["themes"].get("goad") or {}
    if g and profile.get("goaded_payoff") and re.search(r"\bgoad|is goaded", _text(card)) and "goad" in reasons:
        score += 0.5  # the commander pays off GOADED creatures: forced attacks (Kardur, War's Toll) don't count for it
        reasons.append("goad_true")
    if profile.get("goad_damage") and PUMP_OTHER_RE.search(_text(card)) and not re.search(
            r"gets -\d|enchanted creature gets [^.]*-\d|whenever (this|enchanted) creature deals combat damage|if you didn't attack", _text(card)):
        score += 1.2
        reasons.append("pump_goaded")
    if g.get("payoff") and re.search(r"you become the monarch", _text(card)):
        score += 1.0  # with the table goaded nobody can attack you to take the crown: an extra card every turn
        reasons.append("monarch_safe")
    if profile.get("goad_damage") and re.search(r"gain control of (all creatures|(up to \w+ )?target creatures?)[^.]*until end of turn|untap (all|target) creatures? and gain control of (them|it) until end of turn", _text(card)):
        score += 1.0  # the opponents' creatures your goad pieces pumped are a finisher once you borrow them (Mob Rule)
        reasons.append("steal_goaded")
    free = [t for t in free_outlets(card) if (profile["themes"].get(t) or {}).get("payoff")
            or (t == "aristocrats" and profile.get("fodder"))]
    if free:
        score += 1.5  # a free outlet turns every spare creature / card / life point into the commander's payoff, at instant speed
        reasons.append("free_outlet")
    if profile.get("sink") and MANA_ENGINE_RE.search(card.text) and not card.is_land:
        score += 1.5
        reasons.append("sink_engine")
    bm = profile["themes"].get("big_mana") or {}
    if bm.get("enabler") and not card.is_land and winning_sink(card) is not None:
        score += 1.0  # the commander makes a lot of mana: a mana sink that draws or deals damage turns it into a win
        reasons.append("mana_sink")
    w = profile["themes"].get("wheels") or {}
    if w.get("payoff") and FULL_WHEEL_RE.search(card.text):
        score += 1.0  # a full wheel: every opponent draws seven (Xyris: 21 Snakes)
        reasons.append("full_wheel")
    if attack_not and card.is_creature and not card.tags["types"] & attack_not and "Changeling" not in card.keywords \
            and effective_cmc(card, card.tags["roles"]) <= 3:
        score += 1.0 + 0.5 * bool(re.search(r"haste|flying|can't be blocked|menace", card.text))
        reasons.append("trigger_attacker")
    if is_mld(card) and (any((profile["themes"].get(t) or {}).get("payoff", 0) >= 1.5 for t in ("attack", "stax"))
                         or profile.get("cheat")):
        score += 2.0  # Winota/voltron/tokens: you win from the board, so breaking everyone's lands breaks only them
        reasons.append("mld_board")
    if profile["typal"]:
        typ = profile["typal"]
        own = card.tags["types"] & typ
        tw = profile.get("typal_weight", {})
        if own or (card.is_creature and ("Changeling" in card.keywords or "all creature types" in card.text)):
            score += max((tw.get(t, 2.0) for t in (own or typ)), default=2.0)
            reasons.append("typal:" + "/".join(sorted(own or typ)))
        elif any(re.search(rf"\b(non-?)?{re.escape(t.lower())}s?\b", _text(card)) for t in typ):
            score += 1.8 if max(tw.values(), default=2.0) >= 2 else 0.8  # "Pirates you control get…", "isn't a Pirate"
            reasons.append("typal:" + "/".join(sorted(typ)))
        elif TYPAL_SUPPORT_RE.search(card.text):
            score += 1.5 if max(tw.values(), default=2.0) >= 2 else 0.5  # Herald's Horn, Kindred Dominance…
            reasons.append("typal_support")
    return round(score, 2), reasons


FULL_WHEEL_RE = re.compile(r"draws? seven|discards? (their|his or her|your) hands?[^.]*(then )?draws?|"
                           r"shuffles? (their|his or her|your) hand[^.]*draws?|draws? cards equal to the (greatest|number of cards)")

BOARD_THEMES = {"attack", "voltron", "tokens", "stax", "counters"}

TYPAL_SUPPORT_RE = re.compile(r"choose a creature type|creature type of your choice|chosen (creature )?type|"
                              r"share a creature type|shares a creature type")


THEME_LABEL = {
    "tokens": "tokens", "aristocrats": "sacrificio", "counters": "contadores +1/+1", "minus_counters": "contadores -1/-1", "spellslinger": "spellslinger (instants y sorceries)",
    "creature_spells": "castear criaturas", "legends": "legendarias", "graveyard": "cementerio", "reanimator": "reanimación", "artifacts": "artefactos",
    "enchantments": "encantamientos", "lifegain": "ganar vida", "landfall": "landfall", "blink": "ETB/blink",
    "voltron": "voltron", "treasure": "treasures", "dice": "dados", "face_down": "boca abajo", "untap_cmd": "untapear a tu comandante (repite su habilidad de {T})", "life_loss": "perder vida (tu comandante la cobra)", "wheels": "wheels y robo para todos (group hug)", "villainous": "villainous choice", "attack": "ataque", "draw_matters": "robar cartas", "discard": "descarte", "big_mana": "maná grande", "topdeck": "acomodar el tope del mazo (tu comandante lo usa)", "storm": "storm (muchos hechizos en un turno)", "mill": "mill a los rivales", "infect": "veneno / infect", "superfriends": "planeswalkers (superfriends)", "group_slug": "daño a todos los rivales (group slug)", "vehicles": "vehículos", "bottom": "acomodar el fondo del mazo (tu comandante roba de abajo)", "opp_search": "hacer que los rivales busquen, scryeen o surveileen (tu comandante lo cobra)", "big_power": "mucho poder (tu comandante lo usa)", "big_mana_payoff": "tu comandante genera maná de sobra para pagarla",
    "stax": "stax", "goad": "goad (que los rivales se ataquen entre ellos)", "goad_politics": "política (monarca, votos)",
    "permanent_recast": "permanentes que vale la pena volver a castear desde el cementerio",
    "artifact_tokens": "clues y tokens de artefacto (sacrificarlos para algo)", "pump_goaded": "pumpea a una criatura goadeada (más daño entre ellos, no a vos)",
    "goad_true": "goadea de verdad (tu comandante cobra por criaturas goadeadas)", "self_hate": "te rompe tu propio mazo (tus tierras no básicas o tu reanimación)",
    "mld_offplan": "rompe las tierras de todos y tu mazo no gana desde la mesa",
    "monarch_safe": "monarca seguro: con la mesa goadeada nadie te ataca para sacarte la corona",
    "steal_goaded": "se lleva por un turno las criaturas rivales que tu plan agrandó",
    "anti_plan": "va contra el plan: mata o traba las criaturas rivales que tu comandante usa",
    "ramp": "ramp", "draw": "robo", "interaction": "interacción", "wipe": "board wipe", "wincon": "wincon",
    "protection": "protección", "tutor": "tutor", "recursion": "recursión", "stax": "stax",
    "cheat": "la pone en juego tu comandante", "edhrec": "propia de tu comandante en EDHREC", "tournament": "la juegan sus mazos de torneo", "tourney_key": "carta clave de sus mazos de torneo", "tourney_absent": "casi ninguna lista de torneo la juega (relleno genérico)", "typal_support": "apoyo tribal", "recur_target": "tu comandante la revive", "haymaker": "haymaker", "cheat_dud": "mal golpe para tu comandante", "narrow": "su texto es para otro tipo o mecánica (acá no hace nada)", "trigger_attacker": "criatura barata que ataca y dispara a tu comandante", "full_wheel": "wheel completo: todos los rivales roban 7", "mld_board": "rompe las tierras y tu mazo gana con lo que ya tiene en mesa", "needs_snow": "necesita maná de nieve", "sink_engine": "endereza o multiplica tu maná: más activaciones de tu comandante", "free_outlet": "outlet gratis (sacrificar, descartar o pagar vida sin maná) para lo que cobra tu comandante", "mana_sink": "mana sink: con todo el maná de tu comandante roba o hace daño (con maná infinito, gana)",
}


def label(tag: str) -> str:
    if tag.startswith("typal:"):
        return "tribal " + tag[6:]
    return THEME_LABEL.get(tag, tag)


FAST_MANA_RE = re.compile(r"add \{[wubrgc]\}\{[wubrgc]\}|add three mana|add (one|two|three) mana of any|add \{[wubrgc]\}\{[wubrgc]\}\{[wubrgc]\}", re.I)
# a free cost that needs something a cEDH deck can't count on (Admiral's Order: "if you attacked this turn")
CONDITIONAL_FREE_RE = re.compile(r"(raid|if you attacked this turn|if you control (a|an) (?!commander|plains|island|swamp|mountain|forest)\w+(?<!s)\b(?! card)|"
                                 r"metalcraft|if a creature died this turn|if you gained life)[^.]*(rather than pay|you may cast|costs? [^.]*less)", re.I)
FREE_RE = re.compile(r"rather than pay (this spell's|its) mana cost|without paying (its|their) mana cost|you may pay \{0\}|if you control (a|an) [^,]*, you may cast", re.I)


def is_fast_mana(card: Card) -> bool:
    """Mana that accelerates on turns 1-2: 0-1 mana rocks/dorks/rituals, 2-mana rocks making 2+, ramping lands."""
    tag_card(card)
    if "ramp" not in card.tags["roles"]:
        return False
    if card.is_land:
        return True
    if card.cmc <= 1:
        return True
    return card.cmc == 2 and "Artifact" in card.type_line and bool(re.search(r"add \{[wubrgc]\}\{[wubrgc]\}|add (two|three) mana", card.text))


MANA_COST_RE = re.compile(r"\{(\d+|[wubrgcs])\}")
AURA_RAMP_RE = re.compile(r"enchanted (land|forest|island|swamp|mountain|plains) is tapped for mana, its controller adds")


def net_fast_mana(card: Card) -> bool:
    """cEDH acceleration (catalog B5 1): mana the turn it lands, for less than it costs. Sol Ring, dorks, Talismans,
    Lotus Petal, Dark Ritual, Simian Spirit Guide, Utopia Sprawl. Not Wayfarer's Bauble ({2} to use it), Goldhound or
    Strike It Rich (one mana once, for one mana), Prying Blade (needs combat damage) or High Tide (only with Islands)."""
    t = _text(card)
    if card.is_land:
        return False
    if AURA_RAMP_RE.search(t) or re.search(r"exile ~ from your hand: add", t):
        return True
    for cost, made in PAID_MANA_RE.findall(t):
        if MANA_COST_RE.search(cost):
            continue  # a filter or an activation you pay for
        if "sacrifice" in cost and card.cmc >= 1:
            continue  # one mana once, for one mana (Goldhound, Treasure makers)
        return True
    if re.search(r"Instant|Sorcery", card.type_line):
        m = re.search(r"\badd ((?:\{[wubrgc]\})+)", t)
        if m and len(re.findall(r"\{", m.group(1))) > card.cmc:
            return True  # a ritual that nets mana: Dark Ritual, Cabal Ritual, Culling the Weak
    return False


# creature-only removal that kills only small ones (Shock, Disfigure, Fungal Infection, Ghastly Demise): in cEDH the
# cheap interaction that matters stops a combo piece of any size, or a noncreature engine
SMALL_REMOVAL_RE = re.compile(r"deals? [1-3] damage to (target creature|any target|target creature or planeswalker|up to)|"
                              r"target creature [^.]*gets? -[1-3]/-[1-3]|gets? -x/-x|toughness is less than or equal to|"
                              r"with (power|toughness|mana value) [1-3] or less|deals? damage equal to [^.]*to target creature")


def narrow_cheap_removal(card: Card) -> bool:
    t = _text(card)
    if "removal" not in card.tags["roles"] or "counter" in card.tags["roles"]:
        return False
    if re.search(r"deals? [12] damage to any target", t) and not re.search(r"artifact|enchantment", t):
        return True  # Shock: Lightning Bolt (3) still kills most combo creatures and finishes a player
    return bool(SMALL_REMOVAL_RE.search(t)) and not re.search(
        r"artifact|enchantment|planeswalker|nonland permanent|any target", t.replace("target creature or planeswalker", ""))


def cedh_power(card: Card) -> float:
    """Efficiency for cEDH: speed and card quality matter more than synergy."""
    tag_card(card)
    t = card.text
    roles = card.tags["roles"]
    s = card.tags["power"]
    if card.is_land:
        return s + (2.0 if "ramp" in roles else 0)
    cmc = effective_cmc(card)
    fast = "ramp" in roles and net_fast_mana(card)
    if roles - {"land"} and not (roles - {"land"} <= {"ramp"} and not fast):
        # cheap matters for a card that does something now: Ornithopter or Spellbook alone don't, and a Bauble that
        # wants {2} more to make a land isn't a 1-drop
        s += max(0.0, 2 - cmc) * 0.9
    # a haymaker (wins or breaks the game on resolution) is worth its cost, up to a point
    s -= min(1.5, max(0.0, cmc - 3) * 0.5) if is_haymaker(card) else max(0.0, cmc - 3) * 1.1
    if FREE_RE.search(t) and not CONDITIONAL_FREE_RE.search(t):
        s += 2.0 if roles - {"wincon"} else -1.0  # free is only good if the card does something relevant
    if "tutor" in roles:
        s += 1.5 if cmc <= 2 else 0.6
    if "ramp" in roles and cmc <= 1:
        s += 2.0 if fast else 0.5  # a Bauble or a Treasure maker isn't a Mox
    elif "ramp" in roles and cmc == 2:
        s += 1.0 if fast else 0.3
    if FAST_MANA_RE.search(t) and "Sorcery" not in card.type_line:
        s += 0.8
    if ("counter" in roles or "removal" in roles) and cmc <= 2 and instant_speed(card) and not narrow_cheap_removal(card):
        s += 1.2
    if "stax" in roles:
        s += 1.8  # stax / hate pieces are core in cEDH
    if cmc <= 2 and "draw" in roles and re.search(r"(\bwhenever\b|at the beginning of (your|each))[^.]*"
                                                  r"(\bdraws? |into your hand|connive|investigate)", _text(card)):
        s += 1.0  # a cheap repeated source of cards (Dark Confidant, Ledger Shredder, Tymna)
    if cmc <= 2 and CLONE_RE.search(_text(card)):
        s += 1.5  # a 1-2 mana copy of the best creature on the table, or of a combo piece (Phantasmal Image)
    if cmc <= 2 and OPPONENT_ENGINE_RE.search(_text(card)):
        s += 1.0  # cheap engines that cash in on the opponents' spells (Esper Sentinel, The Queen of Dale, Mystic Remora)
    if "wipe" in roles:
        s -= 1.0
    if card.game_changer:
        s += 2.0  # WotC's list of the most powerful cards: exactly what cEDH wants
    return round(s, 2)


SINK_LINE_RE = re.compile(r"^((?:\{[^}]+\})+)((?:, [^:]+)?): (.+)$", re.M)
KEYWORD_ONLY_RE = re.compile(r"^[^.]* gains? (flying|haste|hexproof|indestructible|trample|first strike|vigilance|menace|lifelink|deathtouch|shroud)"
                             r"( and \w+)? until end of turn\.?$|^regenerate", re.I)


def mana_sink(card: Card) -> list[set[str]] | None:
    """A commander whose mana ability you can activate again and again (Thrasios, Tasigur, Kenrith): with infinite
    mana it wins by itself. Returns the colored symbols the cheapest such ability needs (each a set of colors that
    can pay it, for hybrid), or None. Tap/sacrifice costs, once-per-turn and keyword-only abilities don't count."""
    best = None
    for m in SINK_LINE_RE.finditer(card.oracle_text or ""):
        cost, extra, effect = m.groups()
        if "{T}" in cost or "{Q}" in cost or extra or re.search(r"activate (only|this ability only) once", effect, re.I):
            continue
        syms = re.findall(r"\{([^}]+)\}", cost)
        if not any(re.fullmatch(r"\d+|X|[WUBRGC]|[WUBRG2]/[WUBRGP]|[WUBRG]/P", s) for s in syms):
            continue
        if KEYWORD_ONLY_RE.search(effect.strip()) and not re.search(r"[+-]\d|\bgets?\b|deals?|draws?|create|counter|search", effect):
            continue
        need = [set(s.replace("P", "").split("/")) - {"", "2"} or {"any"} for s in syms
                if not s.isdigit() and s != "X" and s != "C"]
        need = [n for n in need if n != {"any"}]
        if best is None or len(need) < len(best):
            best = need
    return best


WIN_SINK_RE = re.compile(r"draws? (a|two|three|x|\w+) cards?|deals? (\d+|x) damage to (any target|each opponent|target (player|opponent)|each player)|"
                         r"(each opponent|target (player|opponent)) loses (\d+|x) life|mills? (\d+|x|a)|puts? the top (\w+ )?cards? of (their|target player's) library into", re.I)


def winning_sink(card: Card) -> list[set[str]] | None:
    """A card of the deck that turns infinite mana into a win (Lucas: "mana sinks que roban o hacen daño"): an ability
    you can activate over and over for mana only, that draws, deals damage, drains or mills (Faerie Mastermind,
    Walking Ballista, Staff of Domination). Returns the colors it needs, like mana_sink, or None."""
    if "_win_sink" in card.__dict__:
        return card.__dict__["_win_sink"]
    best = None
    for m in SINK_LINE_RE.finditer(card.oracle_text or ""):
        cost, extra, effect = m.groups()
        if "{T}" in cost or "{Q}" in cost or extra or re.search(r"activate (only|this ability only)", effect, re.I):
            continue
        if not WIN_SINK_RE.search(effect) and not (re.search(r"\+1/\+1 counters? on", effect, re.I) and re.search(
                r"remove (a|an|x) \+1/\+1 counters?[^:\n]*: [^\n]*deals? (\d+|x) damage", card.oracle_text or "", re.I)):
            continue  # Walking Ballista: pump with mana, then shoot the counters
        syms = re.findall(r"\{([^}]+)\}", cost)
        need = [set(x.replace("P", "").split("/")) - {"", "2"} for x in syms if not x.isdigit() and x not in ("X", "C")]
        need = [n for n in need if n]
        if best is None or len(need) < len(best):
            best = need
    card.__dict__["_win_sink"] = best
    return best


FREE_OUTLET_RE = {
    "aristocrats": re.compile(r"(^|\n)sacrifice (a|an|another) (creature|permanent|artifact or creature|nontoken creature)[^:{\n]*:", re.I),
    "discard": re.compile(r"(^|\n)discard (a|an|one|two) (\w+ )?cards?[^:{\n]*:", re.I),
    "life_loss": re.compile(r"(^|\n)pay (\d+|x|one|two) life[^:{\n]*:", re.I),
}


def free_outlets(card: Card) -> set[str]:
    """Themes this card is a FREE, repeatable outlet for (Lucas: "free sac outlets, free discard outlets…"): an ability
    whose whole cost is sacrificing another creature (Viscera Seer, Ashnod's Altar), discarding (Wild Mongrel) or paying
    life (Mischievous Poltergeist for Rowan, Necropotence). No mana, no {T}, not sacrificing itself."""
    t = _text(card)
    return {k for k, r in FREE_OUTLET_RE.items() if r.search(t)}


MANA_ENGINE_RE = re.compile(r"untap all (lands|permanents|nonland permanents|artifacts|creatures) you control|"
                            r"produces? (twice|three times) as much|for mana, (its controller |that player )?adds? (an )?additional|"
                            r"double the amount of (each type of )?(unspent )?mana|cost(s)? \{[12]\} less to activate", re.I)


PINGER_RE = re.compile(r"(^|\n)[^:\n]*\{t\}[^:\n]*: [^\n]*deals? (\d+|x) damage to (any target|target (player|opponent|creature or player)|each opponent)", re.I)


def mana_pays(produces: tuple[str, ...], need: list[set[str]]) -> bool:
    """Does a combo's infinite mana pay this cost?"""
    color = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}
    for p in produces:
        p = p.lower()
        if "infinite" not in p or "mana" not in p or "spent" in p and "abilit" not in p:
            continue
        if "colorless" in p:
            if not need:
                return True
            continue
        m = re.search(r"infinite (white|blue|black|red|green) mana", p)
        if m:
            if all(color[m.group(1)] in n for n in need):
                return True
            continue
        return True  # colored / any color / "mana creatures you control can produce"
    return False
