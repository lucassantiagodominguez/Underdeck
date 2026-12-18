"""Mode A (build a deck from the collection) and Mode B (analyze a deck and suggest upgrades)."""
from __future__ import annotations

import os
import re
from collections import Counter
from dataclasses import replace, dataclass, field

from . import bracket as br
from .carddb import Card, CardDB
from . import manabase as mb
from .collection import Collection, is_basic
from .combos import Combo, lines_missing, chain_lines, find_combos, is_loaded as combos_offline, with_sinks
from .gameplan import game_plan
from .motives import interpret
from .roles import net_fast_mana, HAYMAKER_RE, instant_speed, _text, is_mld, winning_sink, popular_quality, apply_themes, bomb_score, cheat_fits, narrow_ok, narrow_parts, is_haymaker, cedh_power, commander_profile, effective_cmc, label, synergy, tag_card

ROLE_ORDER = ["ramp", "interaction", "draw", "wipe", "wincon", "protection", "tutor"]
ROLE_LABEL = {
    "ramp": "Ramp", "interaction": "Interacción", "draw": "Robo", "wipe": "Board wipes",
    "wincon": "Wincons / combos", "protection": "Protección", "tutor": "Tutores", "land": "Tierras",
}
TARGETS = {
    3: {"ramp": 10, "interaction": 9, "draw": 10, "wipe": 3, "wincon": 4, "protection": 2, "tutor": 2},
    4: {"ramp": 11, "interaction": 10, "draw": 10, "wipe": 2, "wincon": 4, "protection": 3, "tutor": 4},
    5: {"ramp": 14, "interaction": 12, "draw": 8, "wipe": 0, "wincon": 3, "protection": 2, "tutor": 7},
}
BASE_LANDS = {3: 37, 4: 36, 5: 30}
CURVE_MAX = {3: 3.6, 4: 3.1, 5: 2.4}  # average mana value of the spells you pay for
MIN_LANDS = {3: 32, 4: 32, 5: 27}
MAX_TOP = {3: 6, 4: 5, 5: 2}  # cards with mana value 6+
BASIC_FOR = {"W": "Plains", "U": "Island", "B": "Swamp", "R": "Mountain", "G": "Forest"}
UNDERDOG_RANK = 3000  # global EDHREC rank above which a card is considered "under the radar"


TUTOR_CLAUSE = re.compile(r"search your library for (?:a|an|up to \w+|any number of) ([^.]*?)cards?\b([^.]*)")
TYPES = ("instant", "sorcery", "creature", "artifact", "enchantment", "planeswalker", "land", "equipment", "aura")


def tutor_finds(tutor: Card, target: Card | None) -> bool:
    """Can this tutor fetch that card? target=None asks "is it a tutor for any card?"."""
    from .carddb import CREATURE_TYPES
    for m in TUTOR_CLAUSE.finditer(tutor.text):
        what, rest = m.group(1), m.group(2)
        kinds = [t for t in TYPES if t in what]
        # a creature type (Forerunner of the Legion: "a Vampire card", Goblin Matron) only finds that type or a changeling
        subtypes = [w for w in re.findall(r"[a-z]+", what) if w.capitalize() in CREATURE_TYPES]
        if target is None:
            if not kinds and not subtypes and not re.search(r"\d|power|toughness|named|legendary|green|blue|black|red|white", what + rest[:40]):
                return True
            continue
        tl = target.type_line.lower()
        if kinds and not any(k in tl for k in kinds):
            continue
        if subtypes and not (any(re.search(rf"\b{t}\b", tl) for t in subtypes) or "Changeling" in target.keywords):
            continue
        lim = re.search(r"mana value (\d+) or less", what + rest)
        if lim and target.cmc > int(lim.group(1)):
            continue
        lim = re.search(r"power (\d+) or less", what + rest)
        if lim and (not (target.power or "").isdigit() or int(target.power) > int(lim.group(1))):
            continue
        return True
    return False


NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
PRE_RE = re.compile(r"(?:you control (?:at least )?(\w+)(?: or more)?|there (?:are|is) at least (\w+)) (?:additional |other |nontoken )?"
                    r"([a-z][a-z ,-]*?)(?: on the battlefield| you control)?\.", re.I)
PRE_SKIP = {"land", "lands", "mountain", "island", "swamp", "forest", "plains", "basic", "permanent", "permanents", "token", "tokens"}
CARD_TYPES = {"creature", "artifact", "enchantment", "planeswalker", "instant", "sorcery", "legendary", "equipment", "aura", "vehicle"}


def _singular_word(w: str) -> str:
    from .roles import IRREGULAR, _singular
    if w in IRREGULAR or _singular(w) != w:
        return _singular(w)
    for suf, rep in (("ies", "y"), ("ses", "s"), ("s", "")):  # "creatures", "sorceries"
        if w.endswith(suf) and len(w) > 3:
            return w[: -len(suf)] + rep
    return w


EASY_PRE = re.compile(r"^(you have (a|an|at least one) (nonland )?card in (your )?hand|you have at least (one|two|three) opponents?|"
                      r"you have a way to|.*can tap to produce at least \{[^}]*\}\.?$)", re.I)


def hard_prereqs(c: Combo) -> int:
    """Board conditions beyond "a card in hand" or "some mana": devotion, a 5-power creature, four enchantments…"""
    sents = [x.strip() for x in re.split(r"(?<=\.)\s+", c.prerequisites or "") if x.strip()]
    return sum(1 for x in sents if not EASY_PRE.search(x))


def prereqs_ok(c: Combo, deck: list[Card]) -> bool:
    """Can this deck meet the combo's board conditions? "There are at least four Elves on the battlefield" (Priest of
    Titania) or "four creatures with defender" needs a deck full of them: ask for about twice that many in the deck.
    Conditions we can't read (life, counters, graveyard…) are assumed met; Spellbook's own penalty still applies."""
    from .carddb import CREATURE_TYPES
    for m in PRE_RE.finditer(c.prerequisites or ""):
        n = NUM.get((m.group(1) or m.group(2) or "").lower()) or (int(m.group(1) or m.group(2)) if (m.group(1) or m.group(2) or "").isdigit() else None)
        if not n:
            continue
        words = [w for w in re.findall(r"[a-z+/-]+", m.group(3).lower()) if w not in ("with", "and", "or", "that", "untapped")]
        toks = [_singular_word(w) for w in words]
        if not toks or set(words) & PRE_SKIP or set(toks) & PRE_SKIP:
            continue
        known = CARD_TYPES | {t.lower() for t in CREATURE_TYPES} | {"defender", "flying", "haste", "trample", "vigilance", "deathtouch", "lifelink"}
        if not all(t in known for t in toks):
            continue
        have = sum(1 for k in deck if all(t in (k.type_line.lower() + " " + " ".join(k.keywords).lower()) for t in toks))
        if have < max(3, 2 * n):
            return False
    return True


def combo_pieces_ok(c: Combo, picks: dict, cmd_names) -> bool:
    """B3/B4 (reference lists, Lucas 6/12): a combo earns its slots only if its pieces are decent cards on their own.
    Skilled Animator + Conqueror's Galleon + Time Warp + Aetherflux is four dead draws; Consultation + Oracle isn't."""
    sc = [picks[n].score for n in c.cards if n not in cmd_names and n in picks]
    if sc and (min(sc) < COMBO_MIN_PIECE or sum(sc) / len(sc) < COMBO_MIN_AVG):
        return False
    # Lucas 7/12: "si me toca Thassa's Oracle en un mazo de contadores sin la otra pieza, me lo meto en el culo". Every
    # piece has to do something here when it's drawn alone: a job (ramp, draw, removal, a tutor that finds the other
    # piece) or a part in the commander's plan. Hermit Druid + Oracle in a +1/+1 counters deck is a foreign plan
    if any(n in cmd_names for n in c.cards):
        return True  # a line built on the commander IS the plan (Sharuum + Phyrexian Metamorph + Marionette Apprentice)
    return all(n in cmd_names or n not in picks or picks[n].synergy >= 1.0 or set(picks[n].reasons) & STANDALONE_JOBS
               for n in c.cards)


OFFPLAN_SHOWN = 3
OFFPLAN_GROUP = "Otra línea posible en estos colores (no sale del plan del mazo)"


def offplan(c: Combo) -> Combo:
    return replace(c, offplan=True, group=OFFPLAN_GROUP)


STANDALONE_JOBS = {"ramp", "draw", "interaction", "tutor", "protection", "recursion", "stax", "wipe"}


COMBO_MIN_PIECE, COMBO_MIN_AVG = 5.5, 6.5


def combo_pieces(c: Combo, cmd_names) -> int:
    """Cards the deck has to draw/find: the commander is always there, generic extra pieces count."""
    return sum(n not in cmd_names for n in c.cards) + len(c.requires)


COMBO_OWN_EDGE = 2.5  # blind battery 15/12: Kenrith's line was 1.3 behind Thoracle, Tasigur's 4.0


def combo_order(c: Combo, cmd_names, value: float) -> tuple:
    """Sort key (smaller first). Lucas's order: commander + 1 card, then 2 cards, then 3; winning lines first."""
    n = combo_pieces(c, cmd_names)
    on_cmd = any(x in cmd_names for x in c.cards)
    pay = bool(c.payoff) and c.payoff not in cmd_names
    loop = n - pay  # the loop itself; its payoff (Marionette Apprentice) is a support card that also works alone
    c.group = (("Comandante + 1 carta" if loop == 1 else f"Comandante + {loop} cartas") if on_cmd
               else f"{loop} cartas") + (" + payoff" if pay else "")
    # Sharuum + Metamorph + a drain is a commander + 1 line: right after the ones that need nothing else (Lucas)
    n = loop + (0.5 if on_cmd else 1.0) * pay  # elsewhere the payoff is one more card to find
    # with the same number of pieces, the commander's own line gets an edge: it's the deck's plan and it's always there
    # (Kenrith + Viscera Seer + Great Whale over Consultation + Oracle; Lucas 7/12: the win comes out of the plan, not the
    # same Thoracle in every deck). A much cleaner line still wins: Thoracle + Consultation over Tasigur + Mind Over
    # Matter + Sanctum Weaver (Lucas)
    return (not c.wins, n, -(value + COMBO_OWN_EDGE * on_cmd), not on_cmd)


def pick_alternatives(ranked: list[Combo], taken: list[Combo], cmd_names, short: int = 6, long: int = 4) -> list[Combo]:
    """Other lines to show: the best short ones (commander + 1, 2 cards) and also some 3-piece ones."""
    a = distinct_lines([c for c in ranked if combo_pieces(c, cmd_names) <= 2], taken, short)
    b = distinct_lines([c for c in ranked if combo_pieces(c, cmd_names) >= 3], taken + a, long)
    return sorted(a + b, key=lambda c: (combo_pieces(c, cmd_names), not any(x in cmd_names for x in c.cards)))


def distinct_lines(ranked: list[Combo], taken: list[Combo], n: int) -> list[Combo]:
    """The best n combos that are really different lines (not the same core with one piece swapped)."""
    shown = [frozenset(c.cards) for c in taken]
    out = []
    for c in ranked:
        key = frozenset(c.cards)
        if any(len(key & k) >= max(1, len(key) - 1) for k in shown):
            continue
        shown.append(key)
        out.append(c)
        if len(out) >= n:
            break
    return out


def combo_spares(c: Combo, ok: list[Combo], cmd_names) -> list[tuple[Combo, str]]:
    """Other lines that are this one with one non-commander piece swapped: (line, the new piece), best first."""
    mine = set(c.cards)
    out, seen = [], set()
    for d in ok:
        if d is c or len(d.cards) != len(c.cards):
            continue
        new = set(d.cards) - mine
        if len(new) != 1 or len(mine - set(d.cards)) != 1 or (mine - set(d.cards)) & set(cmd_names):
            continue
        x = next(iter(new))
        if x in seen or x in cmd_names:
            continue
        seen.add(x)
        out.append((d, x))
    return out


STAND_IN_RATE = {"torneo": 0.5, "EDHREC": 0.4}
STAND_IN_JOBS = ("tutor", "counter", "removal", "wipe", "ramp", "draw", "protection", "recursion", "stax", "wincon")
ROLE_NAME_ES = {"ramp": "ramp", "draw": "robo", "counter": "counter", "removal": "removal", "tutor": "tutor",
                "protection": "protección", "wipe": "board wipe", "wincon": "wincon", "recursion": "recursión", "stax": "stax"}


def stand_in_job(card: Card) -> set[str]:
    return roles_of(card) - {"land", "interaction"} | (card.tags["roles"] & {"counter", "removal"})


def tutor_kind(card: Card) -> str:
    """What a tutor finds: a creature (Chord, Neoform), an instant/sorcery (Mystical), an artifact, or anything."""
    m = re.search(r"search your library (?:and/or graveyard )?for ([^.]*?)cards?", card.text)
    t = m.group(1) if m else ""
    for k in ("creature", "instant", "sorcery", "artifact", "enchantment", "planeswalker", "land"):
        if k in t:
            return k if k != "sorcery" else "instant"
    from .carddb import CREATURE_TYPES
    if any(w.capitalize() in CREATURE_TYPES for w in re.findall(r"[a-z]+", t)):
        return "creature"  # Forerunners and Goblin Matron find a creature type, not anything
    return "any"


def same_kind(a: Card, b: Card) -> bool:
    """A dork for a dork, a rock for a rock, an instant for an instant (a sorcery-speed answer isn't Swan Song)."""
    def kind(c: Card) -> str:
        t = c.type_line
        for k in ("Creature", "Instant", "Artifact", "Enchantment", "Sorcery", "Planeswalker"):
            if k in t:
                return "Instant" if k == "Instant" or (k != "Creature" and "Flash" in c.keywords) else k
        return t
    return kind(a) == kind(b)


def free_colors(card: Card) -> set[str]:
    """Colors a land makes just by tapping (Henge of Ramos only makes {C} for free; its rainbow costs {2})."""
    paid_rainbow = re.search(r"\{\d\}, \{t\}: add one mana of any color", card.text)
    if not paid_rainbow:
        return set(card.produced_mana)
    out = set()
    for line in card.text.split("\n"):
        if re.match(r"\{t\}(, pay \d life)?: add", line):
            out |= {m.upper() for m in re.findall(r"\{([wubrgc])\}", line)}
            if "any color" in line:
                out |= set("WUBRG")
    return out


# a commander does these every game, even through a cost or a condition (Selvala's mana, Thrasios's draw, Missy's chaos draw)
CMD_ROLE_RE = {
    "ramp": r": add (x|\{|one|two|three|mana)|create [^.]*treasure|land[^.]*onto the battlefield|search your library for [^.]*land",
    "draw": r"draws? (a|one|two|three|that many|x) cards?|card[^.]*from your graveyard to your hand|put (it|that card|those cards) into your hand",
    "interaction": r"(destroy|exile) target|deals? (\d+|x|damage equal to [^.]*) damage to (any target|target creature)|fights? target|"
                   r"counter target|target (player|opponent) sacrifices",
    "tutor": r"search your library for (a|an) (?!basic)(?![^.]*land)",
}
CMD_ROLE_CREDIT = {"ramp": 2, "draw": 2, "interaction": 2, "tutor": 2, "protection": 1, "wipe": 1,
                   "wincon": 2}  # Lathril: "tap ten Elves: each opponent loses 10 life" is a way to win, always available


def commander_targets(targets: dict, cmds: list, profile: dict | None = None) -> tuple[dict, list[str]]:
    """The commander is always available: if it already ramps, draws, removes or tutors, the deck needs fewer
    of those (Lucas: 'considerar cuando el commander ya nos da alguno de estos beneficios')."""
    out, notes = dict(targets), []
    for c in cmds:
        has = roles_of(c) | {r for r, pat in CMD_ROLE_RE.items() if re.search(pat, c.text)}
        for r in sorted(has & set(CMD_ROLE_CREDIT)):
            if r == "draw" and draw_is_plan(profile):
                continue  # catalog N8: Kynaios draws, and drawing is the plan: the deck still wants all of it
            if out.get(r, 0) > 0:
                credit = CMD_ROLE_CREDIT[r]
                if r == "draw" and re.search(r"whenever [^.]*, (you may )?draw a card", c.text):
                    credit += 2  # Chulane draws on every creature spell: it's the deck's draw engine, not one card
                cut = min(credit, out[r])
                out[r] -= cut
                notes.append(f"{c.name.split(',')[0]} ya da {ROLE_LABEL.get(r, r).lower()}: el mazo necesita {cut} menos.")
    return out, notes


# themes that say what a deck DOES; the generic ones (being a creature, an instant, a legend) say nothing about the plan
DECK_THEMES = ("tokens", "treasure", "aristocrats", "counters", "artifacts", "artifact_tokens", "enchantments", "graveyard",
               "reanimator", "lifegain", "landfall", "blink", "voltron", "wheels", "discard", "goad", "stax", "topdeck", "big_mana")


ACTION_THEMES = {"goad"}
OPPONENT_ACTION_THEMES = {"goad", "opp_search"}


def add_deck_themes(profile: dict, cards: list) -> tuple[dict, list[str]]:
    """Themes the LIST is built around even if the commander's text doesn't say so (an existing deck has a plan of its
    own). They weigh less than the commander's own themes."""
    from .roles import tag_card as _tag
    found = []
    themes = dict(profile["themes"])
    for t in DECK_THEMES:
        if t in themes:
            continue
        pay = sum(bool((_tag(c).tags["themes"].get(t) or {}).get("payoff")) for c in cards)
        en = sum(bool((_tag(c).tags["themes"].get(t) or {}).get("enabler")) for c in cards)
        both = sum(bool(_tag(c).tags["themes"].get(t)) for c in cards)
        # a two-sided plan (makers AND payoffs: clues + what cashes them in), or an action the deck repeats (goad)
        if (pay >= 5 and en >= 2 and both >= 8) or (t in ACTION_THEMES and en >= 8):
            themes[t] = {"enabler": 0.5, "payoff": 0.75}
            found.append(t)
    if not found:
        return profile, []
    return dict(profile, themes=themes, deck_themes=found), ["Plan del mazo (además del comandante): " + ", ".join(label(t) for t in found) + "."]


KEY_SYNERGY = 0.25  # EDHREC synergy (scaled by confidence) from which a card is one of the commander's own cards
LEARN_SKIP = {"spellslinger", "creature_spells", "legends", "draw_matters", "big_power", "permanent_recast", "goad_politics"}


def learn_plan(profile: dict, db) -> tuple[dict, list[str]]:
    """The commander's plan as its players build it (Lucas 8/12: "lo online define el plan"): the themes most of its
    own cards on EDHREC (high synergy) share, when the commander's text doesn't say them (Tawnos' artifacts with
    abilities, River Song's land destruction that hands out basics). They weigh less than the commander's own text."""
    from .roles import THEMES, tag_card as _tag
    key = [c for n, w in (profile.get("edhrec") or {}).items() if w >= KEY_SYNERGY and (c := db.get(n)) and not c.is_land]
    if len(key) < 8:
        return profile, []
    themes, found = dict(profile["themes"]), []
    for t in THEMES:
        if t in themes or t in LEARN_SKIP:
            continue
        # what the card DOES for the theme, not its type: River Song's key cards are artifacts (Tomb Trawler) without
        # being an artifacts deck
        n = sum(1 for c in key if (ct := _tag(c).tags["themes"].get(t)) and (ct["payoff"] or (ct["enabler"] and not ct.get("type_only"))))
        if n >= max(5, 0.25 * len(key)):
            themes[t] = {"enabler": 0.5, "payoff": 1.0}
            found.append(t)
    if not found:
        return profile, []
    return dict(profile, themes=themes, learned_themes=found), ["Plan según los mazos de tu comandante en EDHREC: " + ", ".join(label(t) for t in found) + "."]


def draw_is_plan(profile: dict | None) -> bool:
    th = (profile or {}).get("themes", {})
    return any((th.get(t) or {}).get("payoff", 0) >= 1.5 for t in ("wheels", "draw_matters"))


def plan_targets(targets: dict, profile: dict, cards: list | None = None, cmds: list | None = None, bracket: int = 4) -> dict:
    """What the commander's plan changes in the role quotas: a goad deck that cashes in on opponents' creatures
    hitting each other (The Rani, Kardur) wants one emergency wipe, not a board that keeps dying. With the deck's
    cards (analysis, catalog N8): a low curve under a cheap commander needs little ramp (Lavinia), and a deck full of
    counterspells protects itself when the commander isn't how it wins (Zur, Kynaios)."""
    out = dict(targets)
    if cards:
        nonland = [c for c in cards if not c.is_land]
        avg = sum(effective_cmc(c) for c in nonland) / max(1, len(nonland))
        if avg <= 2.5 and max((c.cmc for c in cmds or ()), default=0) <= 3:
            out["ramp"] = min(out.get("ramp", 0), 8 if bracket < 5 else 10)
        counters = sum("counter" in c.tags["roles"] for c in nonland)
        counters += 2 * sum(bool(re.search(r"can't attack you", c.text)) for c in nonland)  # Ghostly Prison shields you too
        if counters >= 6 and not any("wincon" in roles_of(c) for c in cmds or ()):
            out["protection"] = min(out.get("protection", 0), 1)
    if (profile.get("goad_damage") or own_board_plan(profile)) and not profile.get("any_death") and out.get("wipe", 0) > 1:
        out["wipe"] = 1  # catalog F10: a deck that wins with its own board doesn't want three wraths
    return out


OWN_BOARD_THEMES = ("voltron", "tokens", "aristocrats")


def own_board_plan(profile: dict) -> bool:
    """The deck wins with its own creatures (an aura-loaded commander, a token swarm, a tribe): a wrath hits it first."""
    th = profile.get("themes", {})
    return bool(profile.get("typal")) or any((th.get(t) or {}).get("payoff", 0) >= 1.5 for t in OWN_BOARD_THEMES)


ONE_SIDED_WIPE_RE = re.compile(r"creatures? (your opponents control|you don't control)|each opponent sacrifices|"
                               r"nontoken|non-?\w+ creatures|creatures? with (power|mana value)", re.I)
CREATURE_ONLY_PROT_RE = re.compile(r"equipped creature|enchanted creature|target creature( you control)? (gains|gets|has)|"
                                   r"creatures you control (gain|get|have)", re.I)


GAP_ROLES = ["tutor", "interaction", "draw", "ramp", "protection", "wipe"]
PICK_ROLES = {"ramp", "draw", "interaction", "wipe", "tutor", "protection", "recursion", "stax", "wincon"}
DUD_REASONS = {"cheat_dud", "narrow", "needs_snow"}
MAX_SWAPS = 6       # suggestions per analysis (Lucas: conservative, the clearest ones)
MAX_GAP_SWAPS = 2   # of those, changes made only to fill a role the bracket asks for
PROVEN_RANK = 1500  # EDHREC rank: used ONLY as a brake on cutting, never to choose what goes in


REPEAT_RE = re.compile(r"\bwhenever\b|at the beginning of (your|each)", re.I)


def pick_roles(p: "Pick") -> set[str]:
    """Roles as this commander sees them (includes type-specific text that works here)."""
    r = set(p.reasons) & PICK_ROLES
    if br.is_mld(p.card):
        r = r - {"stax"} | {"mld"}  # breaking lands is its own job, not a hatebear's
    return r


STAPLE_RANK = 300
MAX_MLD = 2


def plan_of(p: "Pick") -> set[str]:
    """The commander-plan reasons of a pick (themes, tribal, full wheel…), without roles."""
    return set(p.reasons) - PICK_ROLES - {"interaction", "underdog", "narrow", "cheat_dud", "needs_snow", "anti_plan", "self_hate", "mld_offplan", "own_board", "creature_prot", "own_gy", "anti_hug", "color_hoser", "tourney_key", "tourney_absent"}


def same_job(a: "Pick", b: "Pick") -> bool:
    """Both feed the commander's plan the same way: same theme AND same side (Bomat Courier attacks for Winota,
    Riders of the Mark is what Winota finds: both 'attack', different jobs)."""
    ta, tb = a.card.tags["themes"], b.card.tags["themes"]
    for t in set(a.reasons) & set(b.reasons) & set(ta) & set(tb):
        if ta[t].get("type_only") or tb[t].get("type_only"):
            continue  # being a cheap creature for Chulane, or an artifact for Arabella, isn't a job (Heritage Druid → Soul Warden)
        if ta[t]["enabler"] == tb[t]["enabler"] and ta[t]["payoff"] == tb[t]["payoff"]:
            return True
    typal = {r for r in a.reasons if r.startswith("typal")} & set(b.reasons)
    return bool(typal) and not a.card.tags["roles"] - {"land"} and not b.card.tags["roles"] - {"land"}


CREATURE_HIT_RE = re.compile(
    r"target (non-?\w+ )?(creatures?|permanents?|nonland permanents?|artifact or creature|creature or planeswalker|"
    r"creature or vehicle|attacking creature|blocking creature|tapped creature)(?! you control)|any target|"
    r"each (non-?\w+ )?(other )?creature|all (other )?(non-?\w+ )?(creatures|nonland permanents|permanents)|"
    r"creatures? (your opponents control|you don't control)|sacrifices? (a|an|that many|x|two|three) (non-?\w+ )?(creature|nonland permanent|permanent)|"
    r"target (player|opponent) sacrifices|fights?|^enchant (creature|permanent)|face down|loses all abilities and (is|becomes)",
    re.M)


def hits_creatures(card: Card) -> bool:
    """Interaction that answers a creature (Swords, Savage Swipe, Kenrith's Transformation, a wrath) and not only an
    artifact, an enchantment or a spell (Reclamation Sage, Vandalblast, Counterspell): the two aren't the same job."""
    return bool(CREATURE_HIT_RE.search(_text(card)))


FEEDS_OPP_RE = re.compile(r"(its controller|each player|each opponent|target opponent|that player) (may )?draws? (a|an additional|two|\w+) cards?|"
                          r"its controller may (draw|put|create)|each opponent (may )?(creates?|puts? a land)|an opponent gains control of (this|~|it)\b")


def feeds_opponents(card: Card) -> bool:
    """It hands the opponents cards or resources (Selvala, Heart of the Wilds; Howling Mine): fine in a group hug or
    wheel deck, a gift to the table anywhere else."""
    return bool(FEEDS_OPP_RE.search(_text(card)))


def gifts(weak: "Pick", cand: "Pick", profile: dict) -> bool:
    return feeds_opponents(cand.card) and not feeds_opponents(weak.card) and "wheels" not in profile.get("themes", {})


def stronger(weak: "Pick", cand: "Pick", by: float = 1.0) -> bool:
    """The card that would leave is clearly the stronger card on its own (Oko for Insidious Fungus): synergy alone
    doesn't justify that trade."""
    return weak.card.tags["power"] > cand.card.tags["power"] + by


def spares_own(card: Card) -> bool:
    """A wipe that leaves your side (or your small creatures) standing."""
    return bool(ONE_SIDED_WIPE_RE.search(card.text) or re.search(r"(toughness|power) \d+ or greater", card.text))


def card_family(card: Card) -> str:
    if card.is_creature:
        return "creature"
    if re.search(r"Instant|Sorcery", card.type_line):
        return "spell"
    if "Planeswalker" in card.type_line:
        return "planeswalker"
    return "permanent"


def pw_repeats(card: Card, roles: set) -> bool:
    """A planeswalker that does this job with a + (or 0) ability does it every turn (Oko's +1); with a − ability it's
    closer to a one-shot (Liliana Vess' −2 tutor)."""
    from .roles import ROLE_PATTERNS
    plus = "\n".join(l for l in _text(card).split("\n") if re.match(r"(\+\d+|0):", l))
    pats = {"interaction": ("removal", "counter"), "wipe": ("wipe",), "draw": ("draw",), "ramp": ("ramp",), "tutor": ("tutor",),
            "protection": ("protection",), "recursion": ("recursion",), "stax": ("stax",)}
    return any(p.search(plus) for r in roles for k in pats.get(r, ()) for p in ROLE_PATTERNS.get(k, ()))


def one_shot_for_engine(weak: "Pick", cand: "Pick") -> bool:
    """A planeswalker does its thing every turn (Oko): a card that does that thing once isn't an upgrade. Same for mana:
    a permanent that makes mana every turn (a Signet, Malcolm's Treasures) isn't upgraded by a ritual (Dark Ritual)."""
    if "ramp" in pick_roles(weak) and one_shot_ramp(cand.card) and not one_shot_ramp(weak.card) \
            and not re.search(r"Instant|Sorcery", weak.card.type_line):
        return True
    return "Planeswalker" in weak.card.type_line and "Planeswalker" not in cand.card.type_line \
        and pw_repeats(weak.card, pick_roles(weak) & pick_roles(cand)) \
        and not (not re.search(r"Instant|Sorcery", cand.card.type_line) and REPEAT_RE.search(cand.card.text))


BOUNCE_RE = re.compile(r"return (target|another target|up to \w+ target|all|each)[^.]* to (its|their) owner'?s'? hands?|"
                       r"put target [^.]*on (top|the bottom) of (its owner's|their owners')? ?librar")
KEEPS_RE = re.compile(r"(destroy|exile)[^.]*target|gain control of|exchange control|sacrifices|loses all abilities|"
                      r"-\d+/-\d+|-x/-x|deals? [^.]*damage|counter target|fights?|face down")


def only_bounces(card: Card) -> bool:
    """Its answer is a bounce (Seal of Removal, Cyclonic Rift unkicked): tempo, the card comes back."""
    t = _text(card)
    return bool(BOUNCE_RE.search(t)) and not KEEPS_RE.search(BOUNCE_RE.sub(" ", t))


def answers_less(weak: "Pick", cand: "Pick") -> bool:
    """Creature removal swapped for removal that can't touch a creature, or a real answer (Hostage Taker, Swords)
    swapped for a bounce."""
    both = bool(pick_roles(weak) & {"interaction", "wipe"}) and bool(pick_roles(cand) & {"interaction", "wipe"})
    return both and ((hits_creatures(weak.card) and not hits_creatures(cand.card))
                     or (not only_bounces(weak.card) and only_bounces(cand.card)))


COUNTS_CREATURES_RE = re.compile(r"(number of|for each) (other )?(nontoken )?creatures? you control( with power (\d+) or less)?|"
                                 r"creatures you control with power (\d+) or less")


def counted_body(cmds) -> tuple[bool, int | None]:
    """The commander counts your creatures (Arabella: creatures with power 2 or less): a creature in the deck is
    worth more than what its own text does, and only another such creature takes its place."""
    for c in cmds:
        m = COUNTS_CREATURES_RE.search(_text(c))
        if m:
            cap = m.group(5) or m.group(6)
            return True, int(cap) if cap else None
    return False, None


def keeps_count(weak: "Pick", cand: "Pick", counted: tuple) -> bool:
    on, cap = counted
    if not on or not weak.card.is_creature:
        return True
    if not (cand.card.is_creature or re.search(r"create[^.]*creature tokens?", cand.card.text)):
        return False
    try:
        return cap is None or not cand.card.is_creature or int(cand.card.power) <= cap
    except (TypeError, ValueError):
        return True


def proven(card: Card) -> bool:
    return card.game_changer or (card.edhrec_rank or 99999) <= PROVEN_RANK


def staple(card: Card) -> bool:
    return card.game_changer or (card.edhrec_rank or 99999) <= STAPLE_RANK


def roles_of(card: Card) -> set[str]:
    r = set(tag_card(card).tags["roles"])
    if r & {"removal", "counter"}:
        r.add("interaction")
    return r


# cards that break YOUR deck too (Lucas, The Rani: Back to Basics with 18 nonbasic lands of our own; Grafdigger's Cage
# next to our own Reanimate). Symmetric hate is only good when it hits the others harder than you.
NONBASIC_HATE_RE = re.compile(r"nonbasic lands (don't|do not) untap|nonbasic lands are (mountains|islands|swamps|forests|plains)|"
                              r"nonbasic lands? (enter|deals?)|each nonbasic land", re.I)
GY_HATE_RE = re.compile(r"creature cards in graveyards [^.]*can't enter|players can't cast (spells|cards) from (graveyards|a graveyard)|"
                        r"if a card (or token )?would be put into a graveyard from anywhere, exile it instead|cards in graveyards can't", re.I)
OWN_GY_EXILE_RE = re.compile(r"(?<!may )(exile (your|all cards from your) graveyard|exile that card from your graveyard|"
                             r"exile each card from your graveyard)", re.I)  # "you may exile" (Currency Converter) is a choice
BASIC_TYPES = {"W": "plains", "U": "island", "B": "swamp", "R": "mountain", "G": "forest"}


def fetch_types(card: Card) -> set[str] | None:
    """Colors a fetch land can find (None if it isn't a fetch). 'basic land' / 'land card' find any color."""
    t = card.text
    m = re.search(r"search your library for (an? |up to \w+ )?([^.]*?)(cards?)?(,| and| then|\.)", t)
    if not card.is_land or not m or "land" not in m.group(2) and not any(b in m.group(2) for b in BASIC_TYPES.values()):
        return None
    found = {c for c, b in BASIC_TYPES.items() if b in m.group(2)}
    return found or set("WUBRG")


def land_condition_met(card: Card, deck: list) -> bool:
    """Utility lands whose mana depends on something the deck has to supply (Aether Hub: energy; Spire of Industry:
    artifacts). Unknown conditions count as met."""
    t = card.text
    if "{e}" in t and "get {e}" in t.replace("you get {e}", "get {e}"):
        return sum("{e}" in d.text for d in deck if d is not card) >= 4
    if re.search(r"activate (only )?if you control an artifact", t):
        return sum("Artifact" in d.type_line for d in deck if d is not card) >= 10
    return True


def cheap_mana_sources(cards) -> int:
    """Mana dorks and rocks of mana value 1-2 that stay (not one-shot rituals)."""
    return sum(not c.is_land and c.cmc <= 2 and "ramp" in c.tags["roles"] and not one_shot_ramp(c)
               and not ("Instant" in c.type_line or "Sorcery" in c.type_line) for c in cards)


def rec_land_count(bracket: int, avg: float, cards, profile: dict | None = None) -> int:
    """Recommended land count, the same for building and for analysis: the bracket's base, minus a curve discount,
    minus half a land per cheap dork/rock pair (up to 4), plus 4 for land-matters plans (landfall, Windgrace)."""
    n = BASE_LANDS[bracket] - (avg < 3.0) - (avg < 2.5) - min(4, cheap_mana_sources(cards) // 3)
    if lands_plan(profile):
        n += 4
    return max(MIN_LANDS[bracket], n)


def lands_plan(profile: dict | None) -> bool:
    th = (profile or {}).get("themes", {}).get("landfall") or {}
    return bool(th.get("payoff") or th.get("enabler", 0) >= 1.0) or "landfall" in (profile or {}).get("chosen", ())


# one-shot mana (Dark Ritual, Lotus Petal, High Tide): a storm/combo turn's fuel, not ramp a fair deck can count on
def one_shot_ramp(card: Card) -> bool:
    t = _text(card)
    if "Instant" in card.type_line or "Sorcery" in card.type_line:
        return bool(re.search(r"\badd \{|for mana[^.]*adds?", t)) and not re.search(r"treasure|search your library|\bland", t)
    return bool(re.search(r"(^|\n)(\{t\}, )?sacrifice (~|this artifact): add", t)) and "Artifact" in card.type_line


def _has_activation(c: Card) -> bool:
    return bool(re.search(r"(^|\n)[^\n:]*(\{[^}]*\}|\btap\b|sacrifice)[^\n:]*:", c.text))


def stax_victims(card: Card):
    """catalog N4: what a SYMMETRIC lock punishes, as a test over the cards of your own deck (None if it only hits
    opponents or isn't stax). Deafening Silence hits noncreature spells; Collector Ouphe, artifacts you activate
    (your mana rocks); Kataki, all your artifacts; Cursed Totem, creatures you activate; Rising Waters, spells of 3+."""
    t = card.text
    if "stax" not in card.tags.get("roles", ()) and not re.search(r"sacrifice this artifact unless", t):
        return None
    if re.search(r"opponents?|you don't control", t):
        return None
    # taxes and one-per-turn limits (Thalia, Deafening Silence) slow you a little and the table a lot: not a self-lock
    if re.search(r"activated abilities of [^.]*artifacts[^.]*can't be activated", t):
        return lambda c: "Artifact" in c.type_line and _has_activation(c)
    if re.search(r"all artifacts have \"[^\"]*sacrifice this artifact unless", t):
        return lambda c: "Artifact" in c.type_line
    if re.search(r"activated abilities of creatures[^.]*can't be activated", t):
        return lambda c: c.is_creature and _has_activation(c)
    if re.search(r"(?<!target )lands don't untap|can't untap more than", t):  # Rubble picks the opponents' lands
        return lambda c: effective_cmc(c) >= 3
    if re.search(r"can't draw more than one card", t):
        return lambda c: "draw" in c.tags.get("roles", ())
    return None


def self_conflict(card: Card, deck: list, identity, nonbasics: int | None = None) -> str:
    """Why this card would hurt the deck it goes into ('' if it doesn't). nonbasics: the deck's nonbasic land count
    when known (analysis); while building, 3+ colors means a nonbasic-heavy mana base."""
    t = card.text
    if NONBASIC_HATE_RE.search(t):
        if (nonbasics if nonbasics is not None else (99 if len(identity) >= 3 else 0)) >= 8:
            return "castiga las tierras no básicas y tu base de maná está llena de ellas"
    if GY_HATE_RE.search(t) and any("recursion" in d.tags.get("roles", ()) for d in deck if d is not card):
        return "apaga tu propia recursión/reanimación"
    victims = stax_victims(card)
    if victims is not None:
        nonland = [d for d in deck if d is not card and not d.is_land]
        share = 0.3
        if len(nonland) >= 20 and sum(map(victims, nonland)) > share * len(nonland):
            return "su candado le pega más a tu propio mazo que a la mesa"
    m = OWN_GY_EXILE_RE.search(t)
    if m:
        others = [d for d in deck if d is not card]
        recursion = sum("recursion" in d.tags.get("roles", ()) for d in others)
        # all of it breaks any recursion; only the discarded cards (Necropotence) is scored against graveyard commanders
        if recursion >= 3 and "that card" not in m.group(0):
            return "exilia tu propio cementerio y el mazo vive de recuperar cartas de ahí"
    if "recursion" in card.tags["roles"] and any(GY_HATE_RE.search(d.text) for d in deck if d is not card):
        return "el mazo tiene hate de cementerio que apaga esta carta"
    return ""


# what a card needs the deck to have so it does anything (catalog F6): Skullclamp needs creatures, Defile Swamps,
# Gray Merchant black devotion, Ayara black creatures, Waste Not opponents that discard
BASIC_TYPE_COLOR = {"plains": "W", "island": "U", "swamp": "B", "mountain": "R", "forest": "G"}
COLOR_WORD = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}


def scaling_needs(card: Card) -> list[tuple[str, str, float]]:
    """[(kind, what, minimum)] the deck must reach for this card to work."""
    t = _text(card)
    out = []
    if not card.is_land and not card.is_creature and re.search(r"(^|\n)equipped creature|^enchant creature you control", t, re.M):
        out.append(("creatures", "", 8))  # an equipment needs carriers, not a swarm (the commander counts)
    elif not card.is_land and (re.search(r"for each creature you control|number of creatures you control|creatures you control (gain [^.]*and )?(get|have)|"
                                          r"whenever (a|another) creature you control (dies|attacks|enters)|sacrifice (a|another) creature", t)):
        # a card that makes its own army (Elspeth, Sun's Champion: three soldiers a turn) needs fewer bodies around it
        out.append(("creatures", "", 8 if re.search(r"create (two|three|four|five|x|\d+) [^.]*creature tokens", t) else 15))
    if re.search(r"^enchant creature\b(?! you control)", t, re.M) and re.search(r"whenever (this|enchanted) creature deals combat damage", t):
        out.append(("creatures", "", 15))  # Curious Obsession: it rides YOUR creature
    for ty, col in BASIC_TYPE_COLOR.items():
        if re.search(rf"for each {ty} you control|number of {ty}s you control|{ty}s you control", t):
            out.append(("basic", ty, 8))
    for word, col in COLOR_WORD.items():
        if re.search(rf"devotion to {word}\b(?! and)", t):
            out.append(("devotion", col, 0.5))
        if re.search(rf"\b{word} creatures?( you control| cards?)|other {word} creatures", t):
            out.append(("color_creatures", col, 12))
    if re.search(r"has an adventure|adventurer cards?|cards? (that have|with) an adventure", t):
        out.append(("adventure", "", 8))  # Edgewall Innkeeper without adventures draws nothing
    if re.search(r"for each creature card in your graveyard|number of creature cards in your graveyard", t):
        out.append(("creatures", "", 15))  # Songs of the Damned in a spells deck adds nothing
    if re.search(r"whenever equipped creature dies", t):
        out.append(("creatures", "", 15))  # Skullclamp needs bodies to throw away, not a carrier
    if card.tags.get("roles", set()) & {"tutor"} == card.tags.get("roles", set()) and "tutor" in card.tags.get("roles", ()) \
            and not tutor_finds(card, None) and TUTOR_CLAUSE.search(card.text):  # a body or a lock with a tutor on top is fine
        out.append(("tutor_targets", card.name, 6))  # catalog N3: Mystical Tutor in a creature deck finds nothing
    if re.search(r"whenever an opponent discards|whenever a player discards", t) and not re.search(r"each opponent discards|target opponent discards", t):
        out.append(("opp_discard", "", 4))
    # a payoff for casting one kind of spell (Sram: auras, equipment or vehicles) needs a deck that casts them
    m = re.search(r"whenever you cast (?:an?|your first) ((?:(?:aura|equipment|vehicle|artifact|enchantment|instant|sorcery|noncreature|legendary|historic)"
                  r"(?:, | or |, or )?)+) spell", t)
    if m:
        kinds = tuple(k for k in re.split(r",? or |, ", m.group(1)) if k)
        out.append(("cast_types", "|".join(kinds), 8))
    return out


def deck_meets(need: tuple[str, str, float], deck: list, basics: Counter | None = None) -> bool:
    kind, what, n = need
    nonland = [c for c in deck if not c.is_land]
    if kind == "creatures":  # token makers are bodies too (an aristocrats deck's fodder)
        return sum(c.is_creature or bool(re.search(r"create[^.]*creature tokens?", c.text)) for c in nonland) >= n
    if kind == "basic":
        name = what.capitalize()
        return (basics or Counter()).get(name, 0) + sum(1 for c in deck if c.is_land and what in c.type_line.lower()) >= n
    if kind == "devotion":
        pips = Counter(x for c in nonland if not re.search(r"Instant|Sorcery", c.type_line)
                       for x in re.findall(r"\{([WUBRG])\}", c.mana_cost))
        return pips[what] >= n * max(1, sum(pips.values()))
    if kind == "color_creatures":
        return sum(1 for c in nonland if c.is_creature and what in c.color_identity) >= n
    if kind == "adventure":
        return sum(1 for c in nonland if "Adventure" in c.type_line) >= n
    if kind == "tutor_targets":
        tutor = next((c for c in deck if c.name == what), None) or _TUTOR_CACHE.get(what)
        if tutor is not None and tutor_kind(tutor) == "creature" and any(ALL_TYPES_OFF_BOARD.search(c.text) for c in deck):
            # Maskwood Nexus, Arcane Adaptation, Conspiracy: every creature card in the library is that type too
            return sum(c.is_creature for c in deck if c.name != what) >= n
        return tutor is None or sum(tutor_finds(tutor, c) for c in deck if c.name != what) >= n
    if kind == "cast_types":
        kinds = what.split("|")

        def is_kind(c):
            tl = c.type_line.lower()
            return any(k in tl or (k == "noncreature" and "creature" not in tl)
                       or (k == "historic" and ("legendary" in tl or "artifact" in tl or "saga" in tl)) for k in kinds)
        return sum(1 for c in nonland if is_kind(c)) >= n
    if kind == "opp_discard":
        return sum(1 for c in nonland if re.search(r"each opponent discards|target (opponent|player) discards|each player discards", c.text)) >= n
    return True


_TUTOR_CACHE: dict = {}
ALL_TYPES_OFF_BOARD = re.compile(r"(every creature type|the chosen (creature )?type|creature type of your choice)[^.]*\. the same is true for [^.]*creature cards you own that aren't on the battlefield")


def unmet_need(card: Card, deck: list, basics: Counter | None = None) -> str:
    labels = {"creatures": "criaturas propias", "basic": "tierras de ese tipo", "devotion": "devoción a su color",
              "color_creatures": "criaturas de su color", "opp_discard": "cartas que hagan descartar a los rivales",
              "adventure": "cartas con aventura", "tutor_targets": "cartas que pueda buscar",
              "cast_types": "hechizos del tipo que la dispara"}
    _TUTOR_CACHE[card.name] = card
    for need in scaling_needs(card):
        if not deck_meets(need, [c for c in deck if c is not card], basics):
            return labels[need[0]]
    return ""


CATEGORY_ROLES = ["draw", "ramp", "interaction", "tutor", "protection", "wipe", "wincon"]
CATEGORY_MAX_CMC = {"ramp": 4, "draw": 5, "interaction": 4, "tutor": 4, "protection": 3, "wipe": 6, "wincon": 7}
CATEGORY_MAX_CMC_CEDH = {"ramp": 3, "draw": 4, "interaction": 3, "tutor": 3, "protection": 2, "wipe": 4, "wincon": 5}
CATEGORY_POWER = 5.5   # a category is filled with good cards: at least this efficiency (Lucas: "no cosas chotas")
CATEGORY_OPTIONS = 3   # options shown for each weak card that can leave
CATEGORY_ROWS = 2      # weak cards replaced per category: one, two only when it's far short (2/10 draw)
CATEGORY_TWO_ROWS = 5
TAP_DRAW_RE = re.compile(r"\{t\}[^:]*: [^.]*\bdraws? ", re.I)


def real_draw(card: Card) -> bool:
    """Card advantage, not just a card: draws two or more at once, or keeps drawing (a trigger or a tap ability).
    Mind Stone's one card, Sensei's Top and Birgi's rummage don't count."""
    if DIG_RE.search(card.text):
        return True  # Dig Through Time, Fact or Fiction
    text = re.sub(r"\(([^)]*)\)", lambda m: m.group(0).replace(".", ","), card.text)  # reminder text belongs to its sentence
    for sent in re.split(r"(?<=\.)\s+(?!\()|\n", re.sub(r"\.\s*\(", " (", text)):
        if MORE_THAN_ONE_RE.search(sent):
            return True
        if re.search(r"\bdraws? ", sent, re.I) and (REPEAT_RE.search(sent) or TAP_DRAW_RE.search(sent)) \
                and not re.search(r"sacrifice|on top of its owner's library", sent, re.I):
            return True
    return False


LOOT_RE = re.compile(r"draw (\w+) cards?, then discard (\w+) cards?", re.I)
MORE_THAN_ONE_RE = re.compile(r"draws? (two|three|four|five|six|seven|x|that many|\w+ additional) cards|draw cards equal|"
                              r"(look at|reveal) the top (two|three|four|five|six|seven|\w+) cards[^.]*into your hand", re.I)
DIG_RE = re.compile(r"(look at|reveal) the top \w+ cards of your library[^.]*\.(\s*[^.]*\.)?\s*(you may )?put (two|three|four|one pile|all|those cards|them)[^.]*into your hand", re.I)
CATEGORY_WINCON_SYNERGY = 2.0  # a missing finisher is only offered when it's clearly a piece of this commander's plan
MAX_GAP_ROWS = 4       # ... and in all: ideas for what's missing, not the deck rebuilt


def deck_verdict(categories: list[dict], cuts: list, weaknesses: list[str], illegal: list[str], bracket: int,
                 only_optional: bool) -> dict:
    """The one-line answer: is the deck fine for this bracket, and if not, what it lacks."""
    short = [c for c in categories if c["status"] == "floja"]
    lands = [w for w in weaknesses if w.startswith(("Pocas tierras", "Muchas tierras"))]
    if not short and not cuts and not lands and not illegal:
        text = (f"Tu mazo está bien para Bracket {bracket}: tiene lo que pide el bracket en cada categoría. "
                "No hace falta cambiar nada.")
        if only_optional:
            text += " Abajo te dejo algunas mejoras opcionales de eficiencia, por si querés."
        return {"ok": True, "text": text, "short": []}
    parts = [f"{c['label'].lower()} ({c['have']} de {c['target']})" for c in short]
    text = f"Para Bracket {bracket} " + ("le falta " + ", ".join(parts) + "." if parts else "está bien en las categorías.")
    if lands:
        text += " " + lands[0] + "."
    if cuts:
        text += f" Además hay {len(cuts)} carta(s) que no entran en Bracket 3."
    if illegal:
        text += " Hay cartas fuera de identidad o ilegales."
    return {"ok": False, "text": text, "short": [c["role"] for c in short]}


@dataclass
class Pick:
    card: Card
    score: float
    synergy: float
    reasons: list[str]
    forced_by: str = ""  # role/combo that pulled it in

    @property
    def underdog(self) -> bool:
        rank = self.card.edhrec_rank
        return (rank is None or rank > UNDERDOG_RANK) and self.synergy > 0 and not self.card.is_land


@dataclass
class DeckResult:
    commanders: list[Card]
    picks: list[Pick]
    basics: Counter
    combos: list[Combo]
    bracket: int
    violations: list[str]
    role_counts: dict
    targets: dict
    curve: Counter
    upgrades: list[Pick] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    mana: list = field(default_factory=list)  # colour sources vs. what the spells want (manabase.check)
    combo_alts: list[Combo] = field(default_factory=list)  # other good combos the collection can make
    # what the builder saw, so it can explain why a card is (or isn't) in the deck
    scored: dict = field(default_factory=dict)
    profile: dict = field(default_factory=dict)
    identity: frozenset = frozenset()
    max_top: int = 99
    plan: dict = field(default_factory=dict)
    spares: list[Combo] = field(default_factory=list)  # lines that swap one piece of a combo in the deck (cEDH redundancy)
    # key cards of the commander's lists that you don't own, and what in your collection does that job (Lucas 9/12)
    stand_ins: list[dict] = field(default_factory=list)

    def decklist(self) -> str:
        lines = [f"1 {c.name}" for c in self.commanders]
        lines += [f"1 {p.card.name}" for p in sorted(self.picks, key=lambda p: (p.card.is_land, p.card.cmc, p.card.name))]
        lines += [f"{n} {b}" for b, n in sorted(self.basics.items()) if n]
        return "\n".join(lines)

    @property
    def size(self) -> int:
        return len(self.commanders) + len(self.picks) + sum(self.basics.values())


B4_DOWN = 0.8  # B4: how much a generic card's low popularity pulls it down (only cards with no synergy)
RAMP_SLACK = 3  # B3/B4 filler: generic ramp stops at the quota + this many (cEDH wants all the fast mana)
OWN_MECHANIC_THEMES = {"face_down", "villainous", "dice", "untap_cmd", "vehicles", "bottom", "opp_search"}  # mechanics, not card types
THEME_CAP, THEME_SAT = 20, 1.0  # B4: cards of one theme before more of it count less, and how much
B4_FEEDS_FLOOR, B4_CORE_FLOOR, B4_QPOP = 0.4, 0.7, 1.0  # B4 synergy scaling floors and the pull of popularity on it
STAX_CAP = 4  # B4: stax pieces in a deck whose commander doesn't pay off stax, before more of them count less
NOT_THEMES = {"tournament", "tourney_key", "tourney_absent", "edhrec", "haymaker", "big_mana_payoff", "wincon"}  # pick reasons that aren't a deck theme
B4_POPULARITY = 0.6  # on top of roles.POPULARITY_WEIGHT, only in Bracket 4
# B3 and cEDH measured against hand-built lists (Lucas 8/12, like B4 on 6/12): a generic card almost nobody plays is
# filler there too, and among a typal/theme's pieces the ones people play come first. B3 keeps its underdogs (no lift
# for staples: synergy decides); cEDH is the most solved format, so the staples people play are lifted as in B4.
POP_LIFT = {3: 0.0, 4: B4_POPULARITY, 5: 0.6}
POP_DOWN = {3: 0.8, 4: B4_DOWN, 5: 0.8}
CORE_FLOOR = {3: 0.6, 4: B4_CORE_FLOOR}  # plan pieces (typal, goad, Winota's attackers) scaled by quality, at least this
THEME_FLOOR = {3: 0.5, 4: 0.4}  # a card in a generic theme only, scaled by quality, at least this
FEEDS_FLOOR = {3: 0.7, 4: B4_FEEDS_FLOOR}  # ... or one that feeds what the commander cashes in
TOURNEY_WEIGHT = 2.0  # Lucas (2026-12-04): tournament lists of the commander guide the theme, moderately
# cEDH with a well-sampled commander (Malcolm + Tana, 100 lists; Lucas 9/12 "Time Pirates"): what most of its lists play
# is a key card of the deck (Final Fortune, Simian Spirit Guide), and a generic card none of them play (Propaganda,
# Meekstone, Suspend) isn't what the deck does. Underdogs with synergy here are never pushed down.
TOURNEY_KEY, TOURNEY_KEY_BONUS = 0.6, 1.5
TOURNEY_ABSENT, TOURNEY_ABSENT_PENALTY, TOURNEY_SURE = 0.1, 1.0, 0.8
# cEDH decks run several interchangeable pieces of their main line (four ways to make Fireweaver a Pirate): spare
# pieces of a combo already in the deck, per line and in total
COMBO_SPARES = {5: (2, 4)}


def tourney_confidence(profile: dict) -> float:
    """How much to trust the commander's tournament lists: the weights are rate × confidence."""
    w, r = profile.get("tourney") or {}, profile.get("tourney_rates") or {}
    return max((w[n] / r[n] for n in w if r.get(n)), default=0.0)


# data first (blind battery, Lucas 15/12): a commander's EDHREC page lists ~250 cards its players build with. A card
# that isn't there has only the rules' word for its synergy: it keeps part of it, less if almost nobody plays it at all
EDHREC_PAGE_MIN = 100  # cards listed on the commander's page: below this there's no page to vouch for anything
UNVETTED_RANK = 3000   # general EDHREC rank past which an off-page card is obscure
UNVETTED_KEEP = 0.5
UNVETTED_KEEP_OBSCURE = 0.25
EDHREC_WEIGHT = 3.0  # Lucas (8/12): "primero buscar online y después completar con las rules"


def edhrec_weights(cmds, bracket: int, log=None) -> tuple[dict, dict]:
    """{card: 0..1} how much more THIS commander's EDHREC decks play each card than other decks of its colors (synergy),
    scaled by how many lists exist; and the plain inclusion rates, for the explanations. Empty offline."""
    import os
    if os.environ.get("UNDERDECK_NO_TOURNEY") or os.environ.get("UNDERDECK_NO_EDHREC"):
        return {}, {}
    from .edhrec_meta import commander_cards
    try:
        if log:
            log("Mirando qué juegan los mazos de tu comandante en EDHREC…")
        d = commander_cards([c.name for c in cmds], bracket)
    except Exception:
        return {}, {}
    return {n: round(s * d["confidence"], 3) for n, s in d["synergy"].items() if s >= 0.2}, d["rates"]


# EDHREC's theme tags -> Underdeck themes. A tag that names a creature type ("myr", "vampires") is typal instead
EDHREC_TAG_THEME = {
    "mill": "mill", "self-mill": "graveyard", "dredge": "graveyard", "graveyard": "graveyard", "reanimator": "reanimator",
    "aristocrats": "aristocrats", "sacrifice": "aristocrats", "tokens": "tokens", "go-wide": "tokens", "populate": "tokens",
    "treasure": "treasure", "artifacts": "artifacts", "affinity": "artifacts", "improvise": "artifacts",
    "thopters": "artifact_tokens", "servos": "artifact_tokens", "clues": "artifact_tokens", "food": "artifact_tokens",
    "enchantress": "enchantments", "auras": "voltron", "equipment": "voltron", "voltron": "voltron",
    "plus-1-plus-1-counters": "counters", "counters-matter": "counters", "proliferate": "counters",
    "minus-1-minus-1-counters": "minus_counters", "spellslinger": "spellslinger", "prowess": "spellslinger",
    "spell-copy": "spellslinger", "storm": "storm", "landfall": "landfall", "lands-matter": "landfall", "blink": "blink",
    "etb": "blink", "lifegain": "lifegain", "lifedrain": "life_loss", "wheels": "wheels", "discard": "discard",
    "self-discard": "discard", "madness": "discard", "big-mana": "big_mana", "power-matters": "big_power",
    "topdeck": "topdeck", "infect": "infect", "planeswalkers": "superfriends", "group-slug": "group_slug",
    "vehicles": "vehicles", "die-roll": "dice", "morph": "face_down", "villainous-choice": "villainous",
    "legends": "legends", "historic": "legends", "stax": "stax", "prison": "stax", "forced-combat": "goad",
    "attack-triggers": "attack", "extra-combats": "attack",
}
TAG_PLAN_SHARE = 0.12  # a tag this share of the commander's tagged decks use is its plan (or the top tag)


def edhrec_tags(cmds, bracket: int) -> dict:
    """{tag: share} of this commander's decks on EDHREC (empty offline). Read from the same cached page."""
    import os
    if os.environ.get("UNDERDECK_NO_TOURNEY") or os.environ.get("UNDERDECK_NO_EDHREC"):
        return {}
    from .edhrec_meta import commander_cards
    try:
        return commander_cards([c.name for c in cmds], bracket).get("tags") or {}
    except Exception:
        return {}


def apply_edhrec_tags(profile: dict, tags: dict) -> tuple[dict, list[str]]:
    """Data first (Lucas 15/12): what most of the commander's players build around is its plan, even where the rules
    can't read it from the text (Phenax: mill; Urtet: Myr). A creature type the rules read from the text that its
    players never build around isn't a typal deck (Volo cares about creature types it does NOT share)."""
    from .carddb import CREATURE_TYPES
    from .roles import _singular
    if len(tags) < 5:
        return profile, []
    top = max(tags.values())
    plan = [t for t, s in tags.items() if s >= TAG_PLAN_SHARE or s == top]
    themes, typal, weight, found = dict(profile["themes"]), set(profile.get("typal") or ()), dict(profile.get("typal_weight") or {}), []
    for t in plan:
        th = EDHREC_TAG_THEME.get(t)
        ty = _singular(t.replace("-", " ").split()[-1]).capitalize()
        if th:
            old = themes.get(th) or {"enabler": 0.0, "payoff": 0.0}
            if old.get("payoff", 0) < 1.0:
                found.append(th)
            # as strong as a plan learned from the key cards, weaker than the commander's own text: the key cards
            # already get EDHREC's push, the tag only lets the rules find more of the same (blind battery)
            themes[th] = dict(old, enabler=max(old.get("enabler", 0), 0.5), payoff=max(old.get("payoff", 0), 1.0))
        elif ty in CREATURE_TYPES and "-" not in t:
            if ty not in typal:
                found.append(f"typal:{ty}")
            typal.add(ty)
            weight[ty] = max(weight.get(ty, 0), 2.0)
    tag_types = {_singular(t).capitalize() for t in tags if "-" not in t}
    for ty in list(typal):
        if ty not in tag_types:
            typal.discard(ty)
            weight[ty] = min(weight.get(ty, 0), 0.5)
    if not found and typal == set(profile.get("typal") or ()):
        return profile, []
    prof = dict(profile, themes=themes, typal=typal, typal_weight=weight, edhrec_tags=plan)
    names = [label(t) if not t.startswith("typal:") else t[6:] for t in found]
    return prof, (["Plan según los mazos de tu comandante en EDHREC: " + ", ".join(names) + "."] if names else [])


def tourney_weights(cmds, log=None) -> tuple[dict, dict]:
    """{card: 0..1} how strongly this commander's tournament decks (EDHTop16) play each card, scaled by how many lists exist."""
    import os
    if os.environ.get("UNDERDECK_NO_TOURNEY"):
        return {}, {}
    from .cedh_meta import commander_cards
    try:
        if log:
            log("Mirando qué juegan los mazos de torneo de tu comandante…")
        d = commander_cards([c.name for c in cmds])
    except Exception:
        return {}, {}
    return {n: round(r * d["confidence"], 3) for n, r in d["cards"].items() if r >= 0.15}, d["cards"]


class Engine:
    def __init__(self, db: CardDB, collection: Collection | None = None, log=print):
        self.bracket = 3
        self._profile_edhrec = {}
        self.db = db
        self.col = collection
        self.log = log

    # ------------------------------------------------------------------ scoring
    def _b4_quality(self, card, base_power: float) -> float:
        """How good a card is for scaling its synergy: its power by rules, pulled toward its general popularity in B4
        when fewer people play it than the rules think (an obscure equipment isn't a Sword of Feast and Famine)."""
        pop = popular_quality(card) if self.bracket in (3, 4) else None
        if pop is None or pop >= base_power:
            return base_power
        return base_power + B4_QPOP * (pop - base_power)

    def score(self, card: Card, profile: dict) -> Pick:
        tag_card(card)
        syn, reasons = synergy(card, profile)
        roles = roles_of(card) - {"land"}
        ident = profile.get("identity") or frozenset()
        if "wincon" in roles and len(ident) >= 3 and re.search(r"devotion to (white|blue|black|red|green)\b(?! and)", card.text):
            roles.discard("wincon")  # Gray Merchant counts one color: in three colors it drains for little
        if "ramp" in roles and self.bracket < 5 and one_shot_ramp(card) and not (
                set(profile["themes"]) & {"spellslinger", "big_mana"}):
            roles.discard("ramp")  # a ritual is a combo turn's fuel, not a land drop a fair deck can count on
        creature_prot = False
        if "protection" in roles and not profile.get("cmd_creature", True) and CREATURE_ONLY_PROT_RE.search(card.text) \
                and not re.search(r"\bpermanents?\b|planeswalker|you have|you and permanents", card.text):
            roles.discard("protection")  # catalog F8: Boots on a planeswalker commander protect nothing
            creature_prot = True
        nar = card.tags["narrow"]
        fits = narrow_ok(card, profile)
        if nar["needs"] and fits:  # its type/mechanic text works here (Goblin Recruiter in Krenko)
            roles |= nar["roles"] | ({"interaction"} if nar["roles"] & {"removal", "counter"} else set())
        elif nar["needs"]:
            reasons = reasons + ["narrow"]  # "Dinosaur spells cost {1} less" in a Human deck: that text does nothing
        base_power = nar["power"] if nar["needs"] and fits else card.tags["power"]
        if self.bracket in POP_LIFT:
            # Optimized (Lucas, 2026-12-04): proven staples (Rhystic Study, Toxic Deluge) win their slot. General
            # popularity only, never this commander's; it lifts, it never pushes an underdog down.
            pop = popular_quality(card)
            if pop is not None and pop > base_power:
                base_power += POP_LIFT[self.bracket] * (pop - base_power)
            elif pop is not None and not card.is_land:
                # a generic card (no synergy here) that almost nobody plays isn't an underdog, it's filler: Mob and
                # Nightmare's Thirst over Infernal Grasp (reference lists, Lucas 6/12: "varias cartas de mierda").
                # With synergy it's pulled half as much: a real underdog still gets in on what it does here
                down = POP_DOWN[self.bracket]
                base_power += (down if syn < 1.0 else down / 2) * (pop - base_power)
        # data first (Lucas 15/12): when this commander's EDHREC page exists and a card isn't on it, the synergy the
        # rules read is a claim its players don't back: Skullclamp, Idol of Oblivion or Mask of Memory in dozens of decks
        # that don't play them, a vanilla fatty for Kaalia, a random equipment for Sram. A real underdog keeps part of it
        rates = profile.get("edhrec_rates") or {}
        # only when building: in your own deck an off-page card is your choice, not a claim (Lucas 5/12: respect the plan)
        unvetted = profile.get("vet_offpage") and len(rates) >= EDHREC_PAGE_MIN and card.name not in rates and not card.is_land
        keep = (UNVETTED_KEEP_OBSCURE if (card.edhrec_rank or 10**6) > UNVETTED_RANK else UNVETTED_KEEP) if unvetted else 1.0
        if syn > 0:
            syn *= keep
        cheat = profile.get("cheat")
        bonus = 0.0
        big = profile["themes"].get("big_mana") or {}
        hay = is_haymaker(card)
        if hay and self.bracket < 5 and card.is_creature and not HAYMAKER_RE.search(card.text) and not is_mld(card) \
                and not cheat_fits(card, cheat) and not big.get("enabler"):
            # a big body (Void Winnower, Azor, Akroma) is a bomb only when the commander cheats it in; hard-cast in a fair
            # deck it's just an expensive creature. Craterhoof keeps it: its TEXT ends the game
            hay = False
        if hay:
            reasons = reasons + ["haymaker"]
            if self.bracket < 5:
                bonus += 1.0 * keep  # it wins or breaks the game: worth a slot even if it's expensive
        if cheat_fits(card, cheat):
            b = bomb_score(card) + (1.0 if is_haymaker(card) else 0.0)
            if cheat.get("fixed_pt"):  # it comes back as a fixed-size body: only its abilities matter
                b = 1.0 if re.search(r"when [^.]*enters|whenever [^.]*(attacks|deals combat damage)|other [^.]* you control get", card.text) else 0.3
            if card.cmc <= 3 and not is_haymaker(card):
                b *= 0.4  # small creatures are fine, but they aren't why you cheat things into play
            # the commander pays for it: give back the "expensive" penalty and reward big effects
            cmc = effective_cmc(card, card.tags["roles"])
            if self.bracket >= 5:
                paid = min(1.5, max(0.0, cmc - 3) * 0.5) if is_haymaker(card) else max(0.0, cmc - 3) * 1.1
                paid += max(0.0, cmc - 5) * 0.5  # power_score's own "expensive" penalty
            else:
                paid = max(0.0, cmc - 5) * 0.5
            bonus = round(paid + b * keep, 2)
            syn += 1.0
            if cheat.get("fixed_pt"):
                reasons = reasons + ["recur_target"]
            elif b >= 1.2 and (card.cmc >= 5 or is_haymaker(card)):
                reasons = reasons + ["cheat"]
            elif (cheat["kind"] == "library" and not roles - {"wincon"} and card.cmc <= 3
                  and not re.search(r"can't|opponents?|whenever|at the beginning|you control (get|have)|spells? cost",
                                    narrow_parts(card.text)[1] if not fits else card.text)):
                syn -= 2.0  # a small vanilla-ish creature is a wasted reveal
                reasons = reasons + ["cheat_dud"]
        if big.get("enabler") and card.cmc >= 6 and (is_haymaker(card) or roles & {"wincon", "draw"}):
            # the commander makes lots of mana (Selvala): big spells are castable. Only a game-ender gets the full bonus,
            # a big body that does little (Ancient Stone Idol) isn't better than Craterhoof just for costing more
            bonus += min(2.5 if is_haymaker(card) else 1.0, (card.cmc - 5) * 0.5)
            reasons = reasons + ["big_mana_payoff"]
        t = (profile.get("tourney") or {}).get(card.name)
        if t and not card.is_land:
            # what tournament lists of this commander actually run; generic staples get in anyway, so half for them
            # cEDH lists carry meta hate (Pyroblast) that matters less below Bracket 5
            bonus += TOURNEY_WEIGHT * (1.0 if self.bracket >= 5 else 0.75) * t * (0.5 if staple(card) else 1.0)
            reasons = reasons + ["tournament"]
            if self.bracket >= 5 and t >= TOURNEY_KEY:
                bonus += TOURNEY_KEY_BONUS
                reasons = reasons + ["tourney_key"]
        elif self.bracket >= 5 and not card.is_land and syn < 1.0 and profile.get("tourney") \
                and (profile.get("tourney_rates") or {}).get(card.name, 0.0) < TOURNEY_ABSENT \
                and profile.setdefault("tourney_conf", tourney_confidence(profile)) >= TOURNEY_SURE:
            bonus -= TOURNEY_ABSENT_PENALTY
            reasons = reasons + ["tourney_absent"]
        e = (profile.get("edhrec") or {}).get(card.name)
        if e and not (self.bracket >= 5 and profile.get("tourney")):
            # what this commander's decks play much more than other decks of its colors: the cards that ARE its plan,
            # even the ones the rules don't read (Timestream Navigator in River Song). In cEDH the tournament lists lead
            bonus += EDHREC_WEIGHT * e
            reasons = reasons + ["edhrec"]
        if "{S}" in card.mana_cost:  # snow mana: uncastable without snow lands, which the builder doesn't plan for
            bonus -= 4.0
            reasons = reasons + ["needs_snow"]
        if self.bracket >= 5:
            total = cedh_power(card) + (base_power - card.tags["power"]) + 0.6 * syn + (0.4 if roles else 0.0) + bonus
        else:
            total = bonus
            # mechanics where small cards ARE the plan (Winota's attackers, Brass's Pirates, cheat targets) count in full
            core = any(r.startswith("typal") or r in ("trigger_attacker", "cheat", "recur_target", "mld_board") for r in reasons)
            # a goad commander (The Rani, Kardur): the goad pieces ARE the deck, even if they're weak cards alone
            # same for any commander that cashes in on what the OPPONENTS do (River Song: they search, scry or surveil):
            # only the cards that make them do it turn the commander on
            core = core or any(t in reasons and (profile["themes"].get(t) or {}).get("payoff", 0) > 0 for t in OPPONENT_ACTION_THEMES)
            # a theme the player picked by hand IS the plan (catalog F12): its cards count in full, like typal
            core = core or any(t in reasons for t in profile.get("chosen", ()) if not t.startswith("typal:"))
            # a card of the commander's own mechanic that its players back (EDHREC page) is a plan piece too: Ixidor and
            # Etrata turn Missy's face-down Cybermen into the real cards (Lucas 16/12)
            core = core or bool((profile.get("edhrec") or {}).get(card.name)) and any(
                t in reasons and max(w.get("enabler", 0), w.get("payoff", 0)) >= 1.0
                for t, w in profile["themes"].items() if t in OWN_MECHANIC_THEMES)
            # overlapping themes (graveyard + reanimator both see "mill") shouldn't stack without limit
            syn_eff = syn if syn <= 2.5 or core else 2.5 + 0.5 * (syn - 2.5)
            picked = any(t in reasons for t in profile.get("chosen", ()))
            if core and not picked:  # a theme the player picked counts in full
                # even the plan's own pieces: among many goad cards or Elves, the ones people actually play first
                syn_eff *= min(1.0, max(CORE_FLOOR[self.bracket], (self._b4_quality(card, base_power) - 3.5) / 3))
            if not core:
                # Optimized: a weak card doesn't get in on a generic theme alone (Ghoulsteed over Demonic Tutor, Lucas).
                # A card that FEEDS what the commander cashes in (an equipment for Reyav, a spell for Niv-Mizzet) keeps
                # most of it: it's the engine of the plan (catalog F3)
                feeds = any((card.tags["themes"].get(t) or {}).get("enabler") and w.get("payoff", 0) >= 1.5 and t in reasons
                            for t, w in profile["themes"].items() if t not in ("spellslinger", "creature_spells", "legends", "draw_matters"))
                floor = FEEDS_FLOOR[self.bracket] if feeds else THEME_FLOOR[self.bracket]
                syn_eff *= min(1.0, max(floor, (self._b4_quality(card, base_power) - 3.5) / 3))
            # repeatable damage or drain to every opponent, fed by the plan (Guttersnipe in Niv-Mizzet): a way to win
            if syn > 0 and "wincon" not in roles and re.search(
                    r"(whenever|at the beginning)[^.]*(deals? \d+ damage to each opponent|each opponent loses \d+ life)", _text(card)):
                roles.add("wincon")
            total += base_power + (1.3 if self.bracket <= 3 else 1.0) * syn_eff + (0.6 if roles else 0.0)
            if "G" in ident and "ramp" in roles and not card.is_land and effective_cmc(card) <= 3 and re.search(
                    r"(search your library for [^.]*lands?|put (a|up to \w+) land cards?)[^.]*onto the battlefield", card.text):
                total += 0.4  # green's land ramp (Farseek, Nature's Lore): it fixes, feeds landfall and survives artifact wipes
            if len(ident) >= 2 and "ramp" in roles and "Artifact" in card.type_line and not card.is_creature \
                    and card.cmc <= 2 and len(set(card.produced_mana) & set(ident)) >= 2:
                total += 0.6  # a Talisman or Signet fixes the colors a colorless rock doesn't
            if self.bracket >= 4 and "stax" in roles and effective_cmc(card, card.tags["roles"]) <= 5:
                total += 1.2 * keep  # off this commander's page, a lock piece is a generic push (blind battery)
            if (profile["themes"].get("permanent_recast") or {}).get("payoff") and re.search(r"Instant|Sorcery", card.type_line) \
                    and not roles & {"counter", "protection", "tutor"}:
                total -= 0.5  # Muldrotha recasts permanents only: a spell is used once, a permanent again and again
            if re.search(r"target (blue|black|red|green|white) (spell|permanent)|if (it's|it is|that spell is) (blue|black|red|green|white)|"
                         r"counter target spell if it's (blue|black|red|green|white)", card.text) and not card.is_land:
                total -= 1.5  # Pyroblast, Red Elemental Blast: tournament sideboard cards; at a casual table they often do nothing
                reasons = reasons + ["color_hoser"]
            # Optimized decks win faster: a 4-5 drop has to be worth the turn it costs (Lucas: "si los mazos son
            # optimized, ¿no debería prestarle atención a la curva?"). Not for bombs the commander cheats in or pays for.
            if self.bracket == 4 and not card.is_land and not hay and not (profile.get("cheat") and cheat_fits(card, profile.get("cheat"))) \
                    and not big.get("enabler"):
                # ... unless the commander's own players pay that cost (it's on its EDHREC page with synergy): blind
                # battery 15/12, the curve didn't change and the commander's key cards stopped being cut
                total -= (0.0 if (profile.get("edhrec") or {}).get(card.name) else 0.4) * max(0.0, min(3.0, effective_cmc(card, card.tags["roles"]) - 3))
        # what works against this commander's plan, in every bracket (cEDH too: Necropotence still exiles
        # Muldrotha's graveyard)
        if "wipe" in roles and profile.get("goad_damage") or profile.get("goad_damage") and re.search(
                r"(^|\n)(all |nonland permanents and )?creatures (and \w+ )?(don't|do not) untap|creatures your opponents control (don't|do not) untap", card.text):
            total -= 1.0  # the plan needs the opponents' creatures alive and untapping (they hit each other for you)
            reasons = reasons + ["anti_plan"]
        if creature_prot:
            total -= 1.5
            reasons = reasons + ["creature_prot"]
        if (profile["themes"].get("wheels") or {}).get("payoff", 0) >= 1.5 and (profile["themes"].get("wheels") or {}).get("enabler") \
                and re.search(r"can't draw more than|draws? (no|only one) (more )?cards?", card.text):
            total -= 2.0  # catalog N4: Narset in Kynaios cuts the very draw the commander hands out
            reasons = reasons + ["anti_hug"]
        if OWN_GY_EXILE_RE.search(card.text) and any((profile["themes"].get(k) or {}).get("payoff", 0) >= 1.5
                                                      for k in ("graveyard", "reanimator", "permanent_recast")):
            total -= 2.0  # catalog F10: Necropotence in Muldrotha exiles the fuel the commander lives on
            reasons = reasons + ["own_gy"]
        if "wipe" in roles and (profile.get("cheat") or (profile["themes"].get("big_power") or {}).get("payoff")) \
                and re.search(r"creatures? with (power|mana value) \d+ or greater", card.text) and "anti_plan" not in reasons:
            total -= 1.0  # Vault 75 in Atla: it only exiles the bombs this deck puts into play
            reasons = reasons + ["anti_plan"]
        if "wipe" in roles and own_board_plan(profile) and not profile.get("any_death") and not ONE_SIDED_WIPE_RE.search(card.text) \
                and "anti_plan" not in reasons:
            total -= 1.0  # catalog F10: a symmetric wrath kills the board this deck wins with
            reasons = reasons + ["own_board"]
        if is_mld(card) and "mld_board" not in reasons:
            total -= 2.0  # breaking everyone's lands only pays off if your board wins alone (Winota): else it stops you too
            reasons = reasons + ["mld_offplan"]
        if NONBASIC_HATE_RE.search(card.text) and len(ident) >= 3:
            total -= 3.0  # three colors = a nonbasic mana base: Back to Basics locks you first
            reasons = reasons + ["self_hate"]
        return Pick(card, round(total, 2), syn, sorted(roles - {"removal", "counter"} | ({"interaction"} if "interaction" in roles else set())) + reasons)

    def _commanders(self, name: str, partner: str | None):
        cmd = self.db.get(name)
        if not cmd:
            raise ValueError(f"No encuentro el comandante «{name}» en Scryfall.")
        prt = self.db.get(partner) if partner else None
        if partner and not prt:
            raise ValueError(f"No encuentro «{partner}».")
        identity = cmd.color_identity | (prt.color_identity if prt else frozenset())
        return [c for c in (cmd, prt) if c], identity

    def _allowed(self, card: Card, identity, bracket: int) -> bool:
        if not card.legal or not card.color_identity <= identity:
            return False
        if bracket < 4 and br.is_mld(card):
            return False
        return True

    def combo_value(self, c: Combo, cmd_names, picks: dict, bracket: int) -> float:
        """How good a combo line is: wins > uses the commander (always available) > 2 cards > cheap to assemble (Lucas asked for both)."""
        cost, n_board = c.mana_value_needed, 0
        for n in c.cards:
            if n in cmd_names:
                continue
            card = picks[n].card if n in picks else self.db.get(n)
            zones = (c.zones or {}).get(n) or []
            if "campo" in zones or not zones:
                cost += effective_cmc(card) if card else 3  # has to be on the battlefield first
                n_board += 1
        on_cmd = sum(n in cmd_names for n in c.cards)
        avg = sum(picks[n].score for n in c.cards if n in picks) / max(1, sum(n in picks for n in c.cards))
        dead = sum(1 for n in c.cards if n in picks and n not in cmd_names and picks[n].score < 4.0)  # useless outside the combo
        w_cost = 0.8 if bracket >= 5 else 0.45
        return (7.0 * c.wins + 2.0 * c.infinite - 4.0 * (c.size - 2) - w_cost * cost
                + 0.35 * avg + 4.0 * on_cmd - 0.2 * max(0, n_board - 1) - 0.8 * bool(c.prerequisites.strip())
                - 1.2 * hard_prereqs(c)
                - 1.5 * len(c.requires) - 2.0 * dead)  # a generic piece we may not even run

    # ------------------------------------------------------------------ MODE A
    def build(self, commander: str, bracket: int = 3, partner: str | None = None, with_upgrades: bool = True,
              themes: list[str] | None = None, must: list[str] | None = None, never: list[str] | None = None) -> DeckResult:
        """must: cards you pin (always in, even if you don't own them); never: cards you leave out (Lucas 7/12)."""
        if self.col is None or not len(self.col):
            raise ValueError("Primero cargá tu colección.")
        self.bracket = bracket
        cmds, identity = self._commanders(commander, partner)
        profile = apply_themes(commander_profile(*cmds), themes)
        profile["identity"] = frozenset(identity)
        profile["cmd_creature"] = any("Creature" in c.type_line for c in cmds)
        profile["tourney"], profile["tourney_rates"] = tourney_weights(cmds, self.log)
        profile["edhrec"], profile["edhrec_rates"] = edhrec_weights(cmds, bracket, self.log)
        self._profile_edhrec = profile["edhrec"]
        profile["vet_offpage"] = True  # building: see score(). Analysis doesn't, your off-page cards are your choice
        if themes is None:
            profile, tagged = apply_edhrec_tags(profile, edhrec_tags(cmds, bracket))
            profile, learned = learn_plan(profile, self.db)
            for note in tagged + learned:
                self.log(note)
        rules = br.RULES[bracket]
        targets, cmd_notes = commander_targets(TARGETS[bracket], cmds, profile)
        targets = plan_targets(targets, profile)
        cmd_names = {c.name for c in cmds}

        never_set = {c.name for n in (never or []) if (c := self.db.get(n))}
        pin_notes: list[str] = []
        pinned: list[Card] = []
        for n in must or []:
            c = self.db.get(n)
            if c is None:
                pin_notes.append(f"Fijada «{n}»: no la encontré en Scryfall.")
            elif c.name in cmd_names or c.name in never_set or c in pinned:
                continue
            elif not c.legal or not c.color_identity <= identity:
                pin_notes.append(f"Fijada {c.name}: no es legal o no es de los colores del comandante, no la puse.")
            else:
                pinned.append(c)
        pool = [c for c in self.col.cards() if c and c.name not in cmd_names and c.name not in never_set
                and not is_basic(c.name) and self._allowed(c, identity, bracket)]
        pool += [c for c in pinned if c not in pool]
        picks_all = {c.name: self.score(c, profile) for c in pool}
        # a card whose own text does nothing here (Dalek Emperor in The Rani) never fills a slot; combos still see it
        spells = sorted((p for p in picks_all.values() if not p.card.is_land and not set(p.reasons) & DUD_REASONS), key=lambda p: -p.score)
        lands = sorted((p for p in picks_all.values() if p.card.is_land), key=lambda p: -p.score)
        self.log(f"{len(pool)} cartas de tu colección entran en la identidad {''.join(sorted(identity)) or 'C'}.")

        chosen: dict[str, Pick] = {}
        state = {"gc": 0, "et": 0, "tutor": 0, "mld": 0}

        # a deck that goes wide (tokens, creature spells, attack triggers): Craterhoof ends the game even hard-cast
        wide_plan = bool(profile.get("typal")) or any((profile["themes"].get(t) or {}).get("payoff")
                                                      for t in ("tokens", "creature_spells", "attack", "aristocrats", "blink"))

        def can_add(p: Pick, combo: bool = False) -> bool:
            c = p.card
            if c.name in chosen:
                return False
            if (bracket < 5 and not combo and c.is_creature and effective_cmc(c) >= 8
                    and not cheat_fits(c, profile.get("cheat")) and not (profile["themes"].get("big_mana") or {}).get("enabler")
                    and not (HAYMAKER_RE.search(c.text) and wide_plan)):
                return False  # an 8+ mana body cast from hand is too slow at an optimized table (Ulamog in Niv-Mizzet)
            if c.game_changer and state["gc"] >= rules["max_game_changers"]:
                return False
            if br.is_mld(c) and state["mld"] >= MAX_MLD:
                return False  # one or two Armageddons win; ten of them is a deck that never plays its own lands
            if br.is_extra_turn(c) and state["et"] >= rules["max_extra_turn_cards"]:
                return False
            if "tutor" in c.tags["roles"] and state["tutor"] >= rules["max_tutors"]:
                return False
            if self_conflict(c, [q.card for q in chosen.values()], identity):
                return False
            return True

        def add(p: Pick, why: str):
            chosen[p.card.name] = p
            p.forced_by = p.forced_by or why
            state["gc"] += p.card.game_changer
            state["et"] += br.is_extra_turn(p.card)
            state["tutor"] += "tutor" in p.card.tags["roles"]
            state["mld"] += br.is_mld(p.card)

        # 0) your pinned cards go in first, whatever the bracket's limits say (the violations are reported)
        for c in pinned:
            add(picks_all[c.name], "fijada")
            if not self.col.owns(c.name):
                pin_notes.append(f"Fijada {c.name}: no está en tu colección.")

        # 1) combos: search the WHOLE collection (a combo piece can be a bad card on its own, like Chain of Smog),
        #    then rank them by how cheap, compact and reliable they are, not by how good each piece is alone
        combos: list[Combo] = []
        combo_alts: list[Combo] = []
        spares: list[Combo] = []
        almost: list[Combo] = []
        ok: list[Combo] = []
        try:
            # every nonland card, also the ones whose text does nothing alone (DUD_REASONS): a "narrow" card can be a
            # piece of a combo with the commander (Wanderwine Prophets champions Inalla's token copy: infinite turns,
            # Lucas 15/12). Only the combo path can add them; they never fill a role slot
            nonland = sorted((p for p in picks_all.values() if not p.card.is_land), key=lambda p: -p.score)
            cand = [p.card.name for p in nonland] + [p.card.name for p in lands]
            if len(cand) > 600 and not combos_offline():  # the online API takes 600 cards: keep the best ones
                cand = [p.card.name for p in nonland[:585]] + [p.card.name for p in lands if 'ramp' in p.card.tags['roles']][:15]
            # mana sinks that win with infinite mana (Faerie Mastermind, Walking Ballista): the best ones in the pool
            sinks = [p.card for p in spells if winning_sink(p.card) is not None][:5]
            res_c = find_combos(cand, [c.name for c in cmds])
            almost = res_c.get("almost", [])
            found = with_sinks(res_c["included"], cmds, sinks)
            found = chain_lines(found, [p.card for p in spells], cmds)
            likely = [p.card for p in spells[:70]]  # roughly the deck we're about to build
            ok = [c for c in found if br.combo_allowed(c, bracket) and c.infinite
                  and all(n in picks_all or n in cmd_names for n in c.cards) and prereqs_ok(c, likely)]
            value = {c.id: self.combo_value(c, cmd_names, picks_all, bracket) for c in ok}
            ok.sort(key=lambda c: combo_order(c, cmd_names, value[c.id]))
            max_combos = {3: 1, 4: 2, 5: 3}[bracket]
            while len(combos) < max_combos:
                best, best_v = None, None
                for c in ok[:300]:
                    if c in combos:
                        continue
                    pieces = [picks_all[n] for n in c.cards if n in picks_all and n not in chosen]
                    if len(pieces) > 4 or not all(can_add(p, combo=True) for p in pieces):
                        continue
                    if bracket < 5 and not combo_pieces_ok(c, picks_all, cmd_names):
                        continue
                    shared = sum(n in chosen for n in c.cards if n not in cmd_names) * bool(combos)
                    # a 2nd line that shares pieces dies to the same removal: prefer a different one. One that only
                    # swaps the finisher of a line we have (Consultation + Laboratory Maniac next to Consultation +
                    # Oracle) is no second line at all: any really different line goes first (B5 lists, Lucas 8/12)
                    # cEDH: a backup line that needs a board first (five untapped creatures for Aggravated Assault +
                    # Cryptolith Rite) isn't a cEDH line; one that just works goes first (Time Pirates, Lucas 9/12)
                    board = bracket >= 5 and bool(combos) and hard_prereqs(c) > 0
                    v = (board, shared > 0) + combo_order(c, cmd_names, value[c.id] - 1.5 * shared)
                    if best_v is None or v < best_v:
                        best, best_v = c, v
                if best is None:
                    break
                for n in best.cards:
                    if n in picks_all and n not in chosen:
                        add(picks_all[n], "combo")
                combos.append(best)
            # spare pieces: the same line with one piece swapped (Maskwood Nexus or Arcane Adaptation for Volatile
            # Claws next to Malcolm + Fireweaver). cEDH lists run several, so one removal or a missing piece doesn't
            # stop the deck (Time Pirates, Lucas 9/12)
            per_line, total = COMBO_SPARES.get(bracket, (0, 0))
            # the plan's own lines: the ones on the commander (or the first one, if none uses it)
            main = [c for c in combos if any(n in cmd_names for n in c.cards)] or combos[:1]
            for c in main:
                if len(spares) >= total:
                    break
                n_line = 0
                for d, extra in sorted(combo_spares(c, ok, cmd_names), key=lambda dx: -picks_all[dx[1]].score if dx[1] in picks_all else 0):
                    if n_line >= per_line or len(spares) >= total:
                        break
                    p = picks_all.get(extra)
                    if p is None or extra in chosen or not can_add(p, combo=True):
                        continue
                    add(p, "repuesto de combo")
                    spares.append(d)
                    n_line += 1
            combo_alts = pick_alternatives([c for c in ok if c not in combos and c not in spares], combos + spares, cmd_names)
            if bracket < 5:
                # combos that don't come out of the plan aren't built in (Lucas 7/12: "que me diga, mirá, en estos colores
                # puede ir, pero que no me lo tire por default"): the best few are offered as other lines, marked
                alts = [offplan(c) if not combo_pieces_ok(c, picks_all, cmd_names) else c for c in combo_alts]
                extra = [offplan(c) for c in ok if c not in combos and c not in combo_alts
                         and all(n in picks_all or n in cmd_names for n in c.cards) and not combo_pieces_ok(c, picks_all, cmd_names)]
                combo_alts = alts + [c for c in extra if c.wins][:max(0, OFFPLAN_SHOWN - sum(c.offplan for c in alts))]
                combo_alts.sort(key=lambda c: c.offplan)  # stable: the plan's own lines first, then the other ones
            self.log(f"Combos posibles con tu colección: {len(ok)} (uso {len(combos)}).")
        except Exception as e:  # offline or API down: build without combos
            self.log(f"No pude consultar Commander Spellbook ({e}). Sigo sin combos.")

        # 2) land count from the expected curve
        n_lands = BASE_LANDS[bracket]

        max_top = MAX_TOP[bracket] + (3 if (profile["themes"].get("big_mana") or {}).get("enabler") else 0)  # Selvala-style mana pays for big spells

        def top_count():
            return sum(effective_cmc(q.card) >= 6 and not cheat_fits(q.card, profile.get("cheat")) for q in chosen.values())

        # 3) fill role quotas
        def count(role):
            # the roles the score kept (a ritual isn't ramp in a fair deck, Boots aren't protection for a planeswalker)
            return sum(role in p.reasons for p in chosen.values())
        for role in ROLE_ORDER:
            need = targets[role] - count(role)
            if role == "wincon":
                need -= sum(c.wins for c in combos)  # a winning combo is a way to win: no filler "wincons" on top
            if need <= 0:
                continue
            def key(p: Pick):
                bonus = 0.0
                if role == "ramp":
                    bonus = max(0, 3 - effective_cmc(p.card)) * 0.8
                    if re.search(r"(^|\n)\{t\}: add (\{c\}\{c\}|\{[wubrgc]\}\{[wubrgc]\}|two mana|three mana)", p.card.text):
                        bonus += 2.0  # Sol Ring, Thran Dynamo: two mana every turn, whatever the plan
                elif role in ("interaction", "protection"):
                    bonus = (0.8 if "Instant" in p.card.type_line else 0) + max(0, 3 - effective_cmc(p.card)) * 0.4
                return p.score + bonus
            for p in sorted((p for p in spells if role in p.reasons), key=key, reverse=True):
                if need <= 0:
                    break
                if role in ("protection", "tutor", "wincon") and p.score < 6.5 and bracket < 5:
                    break  # don't force weak cards just to fill a minor quota
                if (effective_cmc(p.card) >= 6 and not cheat_fits(p.card, profile.get("cheat"))
                        and top_count() >= max_top):
                    continue  # the top of the curve is full: fill the role with something cheaper
                if can_add(p):
                    add(p, ROLE_LABEL[role])
                    need -= 1

        # 4) fill remaining slots by score, watching the top of the curve
        slots = 100 - len(cmds) - n_lands
        def filler_value(p: Pick) -> float:
            # roles already above target are worth less (avoid 20 ramp pieces)
            over = sum(1 for r in set(p.reasons) & set(targets) if count(r) >= targets[r] + 2)
            v = p.score - 0.9 * over
            if bracket >= 4 and set(p.reasons) & PICK_ROLES == {"stax"} and not (profile["themes"].get("stax") or {}).get("payoff") \
                    and sum(set(q.reasons) & PICK_ROLES >= {"stax"} for q in chosen.values()) >= STAX_CAP:
                # stax that isn't the plan: a few pieces are good (Opposition Agent, Propaganda), a pile of symmetrical
                # locks (Cursed Totem, Meekstone, Ferocidon) is not what the deck does; in cEDH too (B5 lists, Lucas 8/12)
                v -= 1.5
            if bracket == 4:
                # diminishing returns on a theme (reference lists, Lucas 6/12): past THEME_CAP cards of a theme, one more
                # obscure equipment for Reyav or goad card for The Rani is worth less than a staple (Boots, a Talisman)
                th = plan_of(p) - NOT_THEMES
                # not for the commander's own cards (its EDHREC page): 20 mana rocks count as "artifacts" too, and
                # they pushed Missy's Cybermen out (Lucas 16/12)
                if th and not th & set(profile.get("chosen", ())) and not (profile.get("edhrec") or {}).get(p.card.name) and all(sum(t in q.reasons for q in chosen.values()) >= THEME_CAP for t in th):
                    v -= THEME_SAT * min(p.synergy, 3.0)
            return v
        def ramp_full(p: Pick) -> bool:
            # the ramp quota is met (+ slack): one more rock that does nothing else is a dead draw late (Missy B4 had
            # 21 ramp for 11; blind battery 16/12: 52 of 62 commanders were 6+ over). The plan's own mana cards
            # (synergy, its EDHREC page) and cards with another job still get in
            # cheap ramp stays welcome (Farseek, a Signet: the reference lists run lots of it); the cap is for the clunky
            # 3+ mana rocks that pile up as filler (Commander's Sphere, Unwinding Clock, Foundry Inspector)
            return (bracket < 5 and effective_cmc(p.card) >= 3 and "ramp" in p.reasons and count("ramp") >= targets["ramp"] + RAMP_SLACK and p.synergy < 1.0
                    and not (profile.get("edhrec") or {}).get(p.card.name)
                    and not set(p.reasons) & (PICK_ROLES - {"ramp"}))
        remaining = [p for p in spells if p.card.name not in chosen]
        while len(chosen) < slots and remaining:
            remaining.sort(key=filler_value, reverse=True)
            p = remaining.pop(0)
            free = cheat_fits(p.card, profile.get("cheat"))  # the commander puts it into play: cost doesn't clog the curve
            if effective_cmc(p.card) >= 6 and not free and sum(effective_cmc(q.card) >= 6 and not cheat_fits(q.card, profile.get("cheat"))
                                                   for q in chosen.values()) >= max_top:
                continue
            if free and p.card.cmc >= 6:
                big = [q for q in chosen.values() if q.card.cmc >= 6 and cheat_fits(q.card, profile.get("cheat"))]
                if len(big) >= (6 if bracket >= 5 else 18):
                    # full of bombs: only take this one if it beats the weakest bomb we already have
                    worst = min((q for q in big if q.forced_by not in ("combo", "fijada")), key=lambda q: q.score, default=None)
                    if worst is None or p.score <= worst.score + 0.5 or not can_add(p):
                        continue
                    del chosen[worst.card.name]
                    state["gc"] -= worst.card.game_changer
                    state["et"] -= br.is_extra_turn(worst.card)
                    state["tutor"] -= "tutor" in worst.card.tags["roles"]
                    state["mld"] -= br.is_mld(worst.card)
            if ramp_full(p):
                continue
            if can_add(p):
                add(p, "sinergia" if p.synergy > 0 else "calidad")
        # recompute land count with the final curve and trim/extend
        nonlands = [p for p in chosen.values() if not cheat_fits(p.card, profile.get("cheat"))]
        avg = sum(p.card.cmc for p in nonlands) / max(1, len(nonlands))
        n_lands = rec_land_count(bracket, avg, [p.card for p in chosen.values()], profile)
        slots = 100 - len(cmds) - n_lands
        while len(chosen) > slots:  # drop weakest non-forced filler
            weakest = min((p for p in chosen.values() if p.forced_by in ("sinergia", "calidad")), key=lambda p: p.score, default=None)
            if weakest is None:
                weakest = min((p for p in chosen.values() if p.forced_by != "fijada"), key=lambda p: p.score, default=None)
            if weakest is None:
                break
            del chosen[weakest.card.name]
            state["gc"] -= weakest.card.game_changer
            state["et"] -= br.is_extra_turn(weakest.card)
            state["tutor"] -= "tutor" in weakest.card.tags["roles"]
            state["mld"] -= br.is_mld(weakest.card)
        for p in spells:  # top up if we freed space
            if len(chosen) >= slots:
                break
            if not ramp_full(p) and can_add(p):
                add(p, "sinergia" if p.synergy > 0 else "calidad")

        # 4b) role repair: swapping bombs or trimming can leave a role short (Atla cEDH ended with 4/8 draw)
        for role in ROLE_ORDER:
            short = int(targets[role] * 0.75 + 0.999) - count(role)
            if role == "wincon":
                short -= sum(c.wins for c in combos)
            if short <= 0:
                continue
            pool_r = [p for p in spells if p.card.name not in chosen and role in roles_of(p.card)
                      and not (effective_cmc(p.card) >= 6 and not cheat_fits(p.card, profile.get("cheat")) and top_count() >= max_top)]
            for p in pool_r:
                if short <= 0 or (role in ("protection", "tutor", "wincon") and p.score < 6.5 and bracket < 5):
                    break
                out = [q for q in chosen.values() if q.forced_by in ("sinergia", "calidad")
                       and not roles_of(q.card) & {r for r in ROLE_ORDER if count(r) <= targets[r]}]
                worst = min(out, key=lambda q: q.score, default=None)
                if worst is None or not can_add(p):
                    break
                del chosen[worst.card.name]
                state["gc"] -= worst.card.game_changer
                state["et"] -= br.is_extra_turn(worst.card)
                state["tutor"] -= "tutor" in worst.card.tags["roles"]
                state["mld"] -= br.is_mld(worst.card)
                add(p, ROLE_LABEL[role])
                short -= 1

        # 5) mana base
        pre_lands = sum(p.card.is_land for p in chosen.values())  # pinned lands and combo lands are already in
        land_picks, basics = self._manabase([p for p in lands if p.card.name not in chosen], identity, n_lands - pre_lands,
                                            list(chosen.values()), can_add,
                                                 rules["max_game_changers"] - state["gc"])
        for p in land_picks:
            add(p, "tierra")
        total = len(cmds) + len(chosen) + sum(basics.values())
        if total < 100:  # not enough cards in the collection: pad with basics
            basics[self._main_basic(identity, chosen.values())] += 100 - total
        # basics follow what the spells need, not only the pip share (a {B}{B} two-drop wants ~22 black sources)
        mb.rebalance_basics([p.card for p in chosen.values()], cmds, basics, identity)

        # 5b) cards whose payoff scales with something this deck barely has (catalog F6: Skullclamp with 8 creatures,
        #     Defile with 8 Swamps, Gray Merchant in green elves): swap them for the best card that works here
        deck_now = [p.card for p in chosen.values()] + cmds
        for p in sorted(chosen.values(), key=lambda q: q.score):
            if p.card.is_land or p.forced_by in ("combo", "fijada", "repuesto de combo") or not unmet_need(p.card, deck_now, basics):
                continue
            for q in spells:
                if q.card.name in chosen or not can_add(q) or unmet_need(q.card, deck_now, basics):
                    continue
                if effective_cmc(q.card) >= 6 and top_count() >= max_top:
                    continue
                del chosen[p.card.name]
                state["gc"] -= p.card.game_changer
                state["et"] -= br.is_extra_turn(p.card)
                state["tutor"] -= "tutor" in p.card.tags["roles"]
                state["mld"] -= br.is_mld(p.card)
                add(q, p.forced_by if p.forced_by in ROLE_LABEL.values() else "calidad")
                deck_now = [x.card for x in chosen.values()] + cmds
                break

        picks = list(chosen.values())
        for c in combo_alts:  # what you'd have to add from the collection to switch to that line
            c.missing = tuple(n for n in c.cards if n not in chosen and n not in cmd_names)
        deck_cards = [p.card for p in picks] + cmds
        res = DeckResult(
            commanders=cmds, picks=picks, basics=basics, combos=combos, bracket=bracket,
            violations=br.check_deck(deck_cards, combos, bracket),
            role_counts={r: count(r) + (sum(c.wins for c in combos) if r == "wincon" else 0) for r in ROLE_ORDER}, targets=targets,
            curve=Counter(min(7, int(p.card.cmc)) for p in picks if not p.card.is_land),
            combo_alts=combo_alts, scored=picks_all, profile=profile, identity=frozenset(identity), max_top=max_top,
            spares=[d for d in spares if all(n in chosen or n in cmd_names for n in d.cards)],
        )
        res.role_counts["land"] = sum(p.card.is_land for p in picks) + sum(basics.values())
        res.plan = game_plan(picks, combos, profile, bracket, res.role_counts["land"], cmds)
        res.notes += cmd_notes + pin_notes
        res.mana = mb.check([p.card for p in picks], cmds, basics, identity)
        res.notes += mb.notes(res.mana)
        for r in ROLE_ORDER:
            if res.role_counts[r] < targets[r]:
                res.notes.append(f"{ROLE_LABEL[r]}: {res.role_counts[r]}/{targets[r]}. No encontré suficientes cartas buenas de este rol en tu colección para estos colores.")
        res.stand_ins = self.stand_ins(res, picks_all, almost, ok, cmd_names, identity, bracket)
        if with_upgrades:
            res.upgrades = self.upgrades(res, profile, identity, bracket)
        return res

    def stand_ins(self, res: DeckResult, picks_all: dict, almost: list[Combo], ok: list[Combo], cmd_names, identity,
                  bracket: int, limit: int = 15) -> list[dict]:
        """Key cards of this commander's lists (EDHTop16 in cEDH, EDHREC's own cards otherwise) that you don't own, and the
        card of your collection that does that job (Lucas 9/12: "que me sugiera piezas de relleno para lo que no tengo").

        A combo piece is covered by the card that plays the same part in the same line (Leyline of Transformation →
        Arcane Adaptation next to Malcolm + Fireweaver); anything else by the best card you own with the same job, the
        same kind of card and about the same cost. Nothing close → said so, no filler for the sake of it."""
        prof = res.profile or {}
        if bracket >= 5 and prof.get("tourney_rates"):
            src, rates = "torneo", prof["tourney_rates"]
        else:
            src, rates = "EDHREC", {n: (prof.get("edhrec_rates") or {}).get(n, 0.0) for n in (prof.get("edhrec") or {})}
        in_deck = {p.card.name for p in res.picks}
        used: set[str] = set()
        out = []
        for name, rate in sorted(rates.items(), key=lambda kv: -kv[1]):
            if len(out) >= limit or rate < STAND_IN_RATE[src]:
                break
            card = self.db.get(name)
            if card is None or card.is_land or card.name in cmd_names or (self.col and self.col.owns(card.name)) \
                    or not self._allowed(card, identity, bracket):
                continue
            sub, why = None, ""
            # 1) the same part in a combo: a line with this card, and a line of yours that's the same with one swap
            have = set(picks_all) | set(cmd_names)
            lines = lines_missing(card.name, have, list(cmd_names))
            for a in (lines if lines is not None else almost):
                if card.name not in a.cards:
                    continue
                rest = set(a.cards) - {card.name}
                for c in ok:
                    extra = set(c.cards) - rest
                    if rest <= set(c.cards) and len(extra) == 1 and len(c.cards) == len(a.cards):
                        x = next(iter(extra))
                        if x in picks_all and x not in used:
                            sub, why = picks_all[x], "hace lo mismo en el combo " + " + ".join(c.cards)
                            break
                if sub:
                    break
            # 2) the same job (its main one: Finale of Devastation is a tutor first), same kind of card, at most one
            #    mana more, fast mana for fast mana; not a card the lists play in its own slot (Sol Ring for Chrome Mox)
            fast = net_fast_mana(card)
            for job in [j for j in STAND_IN_JOBS if j in stand_in_job(card)][:1]:  # its main job only
                if job == "ramp" and bracket >= 5 and not fast:
                    continue  # slow ramp isn't why a cEDH list plays it (Biotech Specialist pings)
                cands = [p for p in picks_all.values() if p.card.name not in used and not p.card.is_land
                         and (job != "tutor" or tutor_kind(card) == tutor_kind(p.card))
                         and job in stand_in_job(p.card) and same_kind(card, p.card) and rates.get(p.card.name, 0.0) < STAND_IN_RATE[src]
                         and effective_cmc(p.card) <= effective_cmc(card) + 1 and (not fast or net_fast_mana(p.card))]
                best = max(cands, key=lambda p: (p.card.name in in_deck, p.score), default=None)
                if best is not None:
                    sub, why = best, "mismo trabajo (" + ROLE_NAME_ES.get(job, job) + ")"
                    break
            if sub is not None:
                used.add(sub.card.name)
            out.append({"missing": card, "rate": rate, "source": src, "stand_in": sub.card if sub else None,
                        "in_deck": bool(sub and sub.card.name in in_deck), "why": why})
        return out

    def _main_basic(self, identity, picks) -> str:
        pips = Counter()
        for p in picks:
            for s in re.findall(r"\{([WUBRG])\}", p.card.mana_cost):
                pips[s] += 1
        if not identity:
            return "Wastes"
        col = max(identity, key=lambda c: pips[c])
        return BASIC_FOR[col]

    def _manabase(self, lands: list[Pick], identity, n_lands: int, spells: list[Pick], can_add, gc_room: int | None = None):
        colors = set(identity)
        fast = self.bracket >= 4
        deck_spells = [p.card for p in spells]
        def land_value(p: Pick) -> float:
            c = p.card
            t = c.text
            prod = free_colors(c) & colors
            utility = bool(c.tags["roles"] - {"land"}) or p.synergy > 0
            fetch = re.search(r"search your library for (a|an) [^.]*(land|plains|island|swamp|mountain|forest)", t)
            ft = fetch_types(c)
            if ft is not None and not ft & colors and colors:
                return -5.0  # catalog F7: a Windswept Heath in mono-black finds nothing
            if not land_condition_met(c, deck_spells):
                return -3.0  # Aether Hub without energy, Spire of Industry without artifacts: a colorless land
            v = 0.0
            if len(colors) >= 2:
                v += 1.0 * min(len(prod), 3) - 0.7  # a basic gives ~0.3 here
                if fetch:
                    v += 1.8 if "basic" not in t else 0.0
                if len(set(re.findall(r"\b(Plains|Island|Swamp|Mountain|Forest)\b", c.type_line)) & {BASIC_FOR[x] for x in colors}) >= 2:
                    v += 1.0  # two basic types: fetches find it (an original dual beats a filter land or a Tainted Field)
            else:
                v += -1.0 if not utility else 0.0  # mono-color: basics are as good as most duals
            tapped = re.search(r"enters (the battlefield )?tapped", t) and not re.search(r"if you don't, (it|~) enters (the battlefield )?tapped", t)
            if tapped:
                v -= (0.5 if "unless" in t else 2.5) + (1.5 if fast else 0)
            if re.search(r"sacrifice it unless|return a land you control", t):
                v -= 1.5
            if re.search(r"\{\d\}, \{t\}: add one mana of any color|spend this mana only", t):
                v -= 1.5  # filter lands / restricted mana
            if re.search(r"deals 1 damage to you|pay 1 life", t):
                v -= 0.2
            if utility:
                v += 1.0 + 0.6 * p.synergy
            v += EDHREC_WEIGHT * (self._profile_edhrec.get(c.name) or 0.0)  # Field of Ruin in River Song
            if not prod and not fetch and not utility:
                v -= 2.0
            return v + (1.5 if c.game_changer else 0)
        ranked = sorted(lands, key=land_value, reverse=True)
        min_basics = {0: 0, 1: 14, 2: 10, 3: 6}.get(len(colors), 3)
        max_nonbasic = n_lands - min_basics
        chosen, gc_room = [], gc_room if gc_room is not None else 99
        for p in ranked:
            if len(chosen) >= max(0, max_nonbasic):
                break
            if land_value(p) < 1.0 or not can_add(p) or (p.card.game_changer and gc_room <= 0):
                continue
            gc_room -= p.card.game_changer  # Gaea's Cradle, Serra's Sanctum… count toward the Game Changer limit
            chosen.append(p)
        colorless = [p for p in chosen if not set(p.card.produced_mana) & colors]
        if len(colors) >= 3 and len(colorless) > 2:
            for p in colorless[2:]:
                chosen.remove(p)
        n_basic = n_lands - len(chosen)
        pips = Counter()
        for p in spells:
            for s in re.findall(r"\{([WUBRG])(?:/[WUBRGP])?\}", p.card.mana_cost):
                if s in colors:
                    pips[s] += 1
        basics: Counter = Counter()
        if not colors:
            basics["Wastes"] = n_basic
            return chosen, basics
        tot = sum(pips.values()) or 1
        cols = sorted(colors)
        for c in cols:
            basics[BASIC_FOR[c]] = round(n_basic * (pips[c] or tot / len(cols) * 0.3) / (tot + sum(tot / len(cols) * 0.3 for c2 in cols if not pips[c2])))
        diff = n_basic - sum(basics.values())
        main = BASIC_FOR[max(cols, key=lambda c: pips[c])]
        basics[main] += diff
        return chosen, basics

    # ------------------------------------------------------------- upgrades
    def upgrades(self, res: DeckResult, profile: dict, identity, bracket: int, limit: int = 40) -> list[Pick]:
        """Cards you don't own that would improve the deck most (by our own score, not popularity). The UI filters them
        by price (Scryfall USD), so it gets more than it shows."""
        in_deck = {p.card.name for p in res.picks} | {c.name for c in res.commanders}
        weakest = sorted((p for p in res.picks if not p.card.is_land), key=lambda p: p.score)[:15]
        floor = weakest[-1].score if weakest else 0
        out = []
        gc_now = sum(p.card.game_changer for p in res.picks)
        for c in self.db.cards:
            if c.name in in_deck or (self.col and self.col.owns(c.name)) or c.is_land or not self._allowed(c, identity, bracket):
                continue
            if c.game_changer and gc_now >= br.RULES[bracket]["max_game_changers"]:
                continue
            p = self.score(c, profile)
            if p.score > floor + 1.0 and (p.synergy > 0 or roles_of(c) - {"wincon"}):
                out.append(p)
        out.sort(key=lambda p: -p.score)
        return out[:limit]

    # ------------------------------------------------------------------ YOUR OWN CUTS
    def replacements(self, deck: Counter, card: str, commander: str | None = None, bracket: int = 3,
                     partner: str | None = None, themes: list[str] | None = None, exclude=(), n: int = 5) -> dict:
        """You chose to cut this card (Lucas 8/12: "mostrar toda la lista y ofrecerme sacar, dejar o reemplazar"): the
        best cards of your collection for its slot. The same job first (ramp for ramp, a piece of the plan for a piece
        of the plan), then the best of the rest; the bracket's limits and the deck's own needs still apply."""
        self.bracket = bracket
        resolved = {}
        for name in deck:
            c = self.db.get(name)
            if c:
                resolved[c.name] = deck[name]
        out = self.db.get(card)
        if out is None or out.name not in resolved:
            raise ValueError(f"«{card}» no está en el mazo.")
        if commander is None:
            found = self.detect_commanders(list(resolved))
            if not found:
                raise ValueError("Indicá cuál es el comandante.")
            commander, partner = found[0], (found[1] if len(found) > 1 else partner)
        cmds, identity = self._commanders(commander, partner)
        cmd_names = {c.name for c in cmds}
        cards = [self.db.get(x) for x in resolved if x not in cmd_names and x != out.name]
        profile = apply_themes(commander_profile(*cmds), themes)
        if themes is None:
            profile, _ = add_deck_themes(profile, [c for c in cards + [out] if not c.is_land])
        profile["identity"] = frozenset(identity)
        profile["cmd_creature"] = any("Creature" in c.type_line for c in cmds)
        profile["tourney"], profile["tourney_rates"] = tourney_weights(cmds, self.log)
        profile["edhrec"], profile["edhrec_rates"] = edhrec_weights(cmds, bracket, self.log)
        self._profile_edhrec = profile["edhrec"]
        if themes is None:
            profile, tagged = apply_edhrec_tags(profile, edhrec_tags(cmds, bracket))
            profile, learned = learn_plan(profile, self.db)
            for note in tagged + learned:
                self.log(note)
        p_out = self.score(out, profile)
        rules = br.RULES[bracket]
        gcs = sum(c.game_changer for c in cards)
        nonbasics = sum(1 for c in cards if c.is_land and not is_basic(c.name))
        basics_in = Counter({x: resolved[x] for x in resolved if is_basic(x)})
        taken = set(resolved) | set(exclude)
        res = []
        for c in (self.col.cards() if self.col else []):
            if not c or c.name in taken or is_basic(c.name) or c.is_land != out.is_land or not self._allowed(c, identity, bracket):
                continue
            if c.game_changer and gcs >= rules["max_game_changers"]:
                continue
            if bracket >= 5 and effective_cmc(c) >= 5 and not cheat_fits(c, profile.get("cheat")):
                continue
            q = self.score(c, profile)
            if set(q.reasons) & DUD_REASONS or self_conflict(c, cards, identity, nonbasics) or unmet_need(c, cards + cmds, basics_in):
                continue
            res.append(q)
        out_roles, out_plan = pick_roles(p_out), plan_of(p_out)
        counted = counted_body(cmds)
        def worse_trade(q):
            # the same brakes as the analysis: no Counterspell for a Snuff Out, no bounce for an answer, no gift to
            # the table, no one-shot for a planeswalker engine, no wrath of everything for a one-sided one
            return (answers_less(p_out, q) or gifts(p_out, q, profile) or one_shot_for_engine(p_out, q)
                    or ("wipe" in out_roles and spares_own(out) and not spares_own(q.card)) or not keeps_count(p_out, q, counted))
        def tier(q):
            if worse_trade(q):
                return 4
            role, plan = bool(pick_roles(q) & out_roles), bool(same_job(p_out, q) or plan_of(q) & out_plan)
            if role and (plan or not out_plan):
                return 0  # the same job, and the same part of the plan if it had one (Ixidron: a wipe that flips face down)
            if role or (plan and not out_roles):
                return 1
            return 2 if plan else 3
        main_type = lambda c: next((t for t in ("Creature", "Artifact", "Enchantment", "Planeswalker", "Instant", "Sorcery", "Land")
                                    if t in c.type_line), "")
        def closeness(q):
            # among cards doing the job, the most alike first: a rock for a rock, not a creature that makes Treasure
            taps = lambda c: bool(re.search(r"(^|\n)\{t\}[^.\n]*: add", c.text))  # a mana source, not a Treasure maker
            return (1.0 * (main_type(q.card) == main_type(out)) + 0.5 * (abs(effective_cmc(q.card) - effective_cmc(out)) <= 1)
                    + (1.5 * (taps(q.card) == taps(out)) if "ramp" in out_roles else 0.0)
                    - 0.6 * max(0, effective_cmc(q.card) - effective_cmc(out) - 1)  # not a 7-drop for a 3-drop
                    + 0.5 * bool(instant_speed(q.card)) * bool(instant_speed(out)))
        res.sort(key=lambda q: (tier(q), -(q.score + closeness(q))))
        picks = res[:n]
        def why(q):
            lines = []
            shared = sorted(pick_roles(q) & out_roles)
            if shared:
                lines.append("Hace el mismo trabajo: " + ", ".join(label(r) for r in shared) + ".")
            elif same_job(p_out, q) or plan_of(q) & out_plan:
                lines.append("Hace la misma parte del plan: " + ", ".join(label(r) for r in sorted(plan_of(q) & out_plan) or ["plan"]) + ".")
            else:
                lines.append("No hace lo mismo, pero es lo mejor de tu colección para ese lugar"
                             + (f": {', '.join(label(r) for r in sorted(pick_roles(q)))}." if pick_roles(q) else "."))
            d = q.score - p_out.score
            lines.append(f"Puntaje {q.score:.1f} contra {p_out.score:.1f} de {out.name}" + (" (más alto)." if d > 0.3 else " (más bajo)." if d < -0.3 else " (parecido)."))
            dc = effective_cmc(q.card) - effective_cmc(out)
            if abs(dc) >= 1 and not q.card.is_land:
                lines.append(f"Cuesta {abs(dc):g} {'menos' if dc < 0 else 'más'}.")
            if q.underdog:
                lines.append("⭐ Underdog: poco jugada en general, pero rinde en este mazo.")
            if worse_trade(q):
                lines.append(f"Ojo: no cubre todo lo que hacía {out.name} (por ejemplo, no mata criaturas o le da recursos a la mesa).")
            return lines
        return {"out": p_out, "options": [(q, why(q), tier(q) <= 1) for q in picks],
                "same_job": bool(picks) and tier(picks[0]) <= 1}

    # ------------------------------------------------------------------ MODE B
    def detect_commanders(self, names: list[str]) -> list[str]:
        """Guess the commander(s): the legal commander (or partner pair) whose identity covers most of the deck."""
        cards = [self.db.get(n) for n in names]
        cards = [c for c in cards if c]
        nonland = [c for c in cards if not c.is_land]
        cands = [c for c in cards if c.can_be_commander() and c.legal]
        options = [(c,) for c in cands]
        partners = [c for c in cands if "Partner" in c.keywords or "Choose a Background" in c.oracle_text or "Background" in c.type_line]
        options += [(a, b) for i, a in enumerate(partners) for b in partners[i + 1:]]
        deck_ident = frozenset().union(*(c.color_identity for c in nonland)) if nonland else frozenset()
        ends = {cards[0].name, cards[-1].name} if cards else set()  # lists usually put the commander first or last
        def fit(opt):
            ident = frozenset().union(*(c.color_identity for c in opt))
            covered = sum(c.color_identity <= ident for c in nonland)
            return (covered, ident == deck_ident, sum(c.name in ends for c in opt), -len(opt))
        best = max(options, key=fit, default=None)
        return [c.name for c in best] if best else []

    def analyze(self, deck: Counter, commander: str | None = None, bracket: int = 3, partner: str | None = None,
                keep: dict | set | None = None, themes: list[str] | None = None) -> dict:
        keep = {n: "" for n in keep} if isinstance(keep, (set, list, tuple)) else dict(keep or {})
        self.bracket = bracket
        names = [n for n in deck]
        resolved = {}
        unknown = []
        for n in names:
            c = self.db.get(n)
            (resolved.__setitem__(c.name, deck[n]) if c else unknown.append(n))
        if commander is None:
            found = self.detect_commanders(list(resolved))
            if not found:
                raise ValueError("Indicá cuál es el comandante.")
            commander, partner = found[0], (found[1] if len(found) > 1 else partner)
        cmds, identity = self._commanders(commander, partner)
        cmd_names = {c.name for c in cmds}
        cards = [self.db.get(n) for n in resolved if n not in cmd_names]
        profile = apply_themes(commander_profile(*cmds), themes)
        deck_notes = []
        if themes is None:
            # the plan is also what the deck already does (Lucas: "que identifique cuál es la temática del mazo"):
            # a theme the commander's text doesn't name but a good part of the list builds around
            profile, deck_notes = add_deck_themes(profile, [c for c in cards if c and not c.is_land])
        profile["identity"] = frozenset(identity)
        profile["cmd_creature"] = any("Creature" in c.type_line for c in cmds)
        profile["tourney"], profile["tourney_rates"] = tourney_weights(cmds, self.log)
        profile["edhrec"], profile["edhrec_rates"] = edhrec_weights(cmds, bracket, self.log)
        self._profile_edhrec = profile["edhrec"]
        if themes is None:
            profile, tagged = apply_edhrec_tags(profile, edhrec_tags(cmds, bracket))
            profile, learned = learn_plan(profile, self.db)
            for note in tagged + learned:
                self.log(note)
        picks = [self.score(c, profile) for c in cards if c]
        nonland = [p for p in picks if not p.card.is_land]
        targets, cmd_notes = commander_targets(TARGETS[bracket], cmds, profile)
        targets = plan_targets(targets, profile, [p.card for p in picks], cmds, bracket)
        cmd_notes = cmd_notes + deck_notes

        # collection alternatives (also used to answer the player's own reasons)
        cands = []
        if self.col:
            cands = [self.score(c, profile) for c in self.col.cards()
                     if c and c.name not in resolved and not c.is_land and self._allowed(c, identity, bracket)]
            cands.sort(key=lambda p: -p.score)
        by_name = {p.card.name: p for p in picks}
        notes = {n: interpret(by_name[n], r, roles_of, list(resolved), cands)
                 for n, r in keep.items() if n in by_name}
        declared = {n: x["roles"] for n, x in notes.items()}

        role_counts = {r: sum(r in (roles_of(p.card) | declared.get(p.card.name, set())) for p in nonland)
                       for r in ROLE_ORDER}
        lands = sum(resolved[p.card.name] for p in picks if p.card.is_land)
        nonbasics = sum(1 for p in picks if p.card.is_land and not is_basic(p.card.name))
        basics_in = Counter({p.card.name: resolved[p.card.name] for p in picks if p.card.is_land and is_basic(p.card.name)})
        curve = Counter(min(7, int(p.card.cmc)) for p in nonland)
        paying = [p for p in nonland if not cheat_fits(p.card, profile.get("cheat"))]  # cheated-in bombs don't count
        avg = sum(p.card.cmc for p in paying) / max(1, len(paying))
        illegal = [p.card.name for p in picks if not p.card.color_identity <= identity or not p.card.legal]

        combos, almost, almost_all = [], [], []
        try:
            r = find_combos([p.card.name for p in picks], list(cmd_names))
            sink_cmds = [self.db.get(n) for n in cmd_names]
            deck_sinks = sorted((p for p in picks if winning_sink(p.card) is not None), key=lambda p: -p.score)
            combos = chain_lines(with_sinks(r["included"], sink_cmds, [p.card for p in deck_sinks]), [p.card for p in picks], cmds)
            almost_all = with_sinks(r["almost"], sink_cmds, [p.card for p in deck_sinks])
            scored_here = {p.card.name: p for p in picks} | {p.card.name: p for p in cands}
            # B3/B4: only combos whose pieces pull their weight alone in this plan (Lucas 7/12: no Hermit Druid + Oracle
            # in a +1/+1 counters deck); cEDH plays the best line whatever it is
            owned_almost = [c if bracket >= 5 or combo_pieces_ok(c, scored_here, cmd_names) else offplan(c)
                            for c in almost_all if self.col and all(self.col.owns(m) for m in c.missing)
                            and br.combo_allowed(c, bracket)]
            owned_almost.sort(key=lambda c: c.offplan)  # the lines that come out of the plan first
            almost = owned_almost[:10]
        except Exception as e:
            self.log(f"No pude consultar Commander Spellbook ({e}).")
        collection_combos = []
        if self.col and combos_offline():
            try:
                score_of = {p.card.name: p for p in picks} | {p.card.name: p for p in cands}
                pool = list(score_of) + [c.name for c in self.col.cards() if c and c.is_land and self._allowed(c, identity, bracket)]
                have = {c.id for c in combos}
                ok = [c for c in with_sinks(find_combos(pool, list(cmd_names))["included"], [self.db.get(n) for n in cmd_names])
                      if c.id not in have and c.infinite and br.combo_allowed(c, bracket) and prereqs_ok(c, [p.card for p in picks])
                      and all(n in score_of or n in cmd_names for n in c.cards)]
                ok.sort(key=lambda c: combo_order(c, cmd_names, self.combo_value(c, cmd_names, score_of, bracket)))
                for c in pick_alternatives(ok, combos, cmd_names):
                    if bracket < 5 and not combo_pieces_ok(c, score_of, cmd_names):
                        c = offplan(c)
                    c.missing = tuple(n for n in c.cards if n not in resolved and n not in cmd_names)
                    collection_combos.append(c)
            except Exception as e:
                self.log(f"No pude buscar combos en tu colección ({e}).")

        deck_cards = [p.card for p in picks] + cmds
        violations = {b: br.check_deck(deck_cards, combos, b) for b in (3, 4)}
        est = br.estimate(deck_cards, combos)
        est_reasons = br.estimate_reasons(deck_cards, combos)

        role_counts["wincon"] += sum(c.wins for c in combos)  # a winning combo in the deck is a way to win
        strengths, weaknesses = list(cmd_notes), []
        for r in ROLE_ORDER:
            n, t = role_counts[r], targets[r]
            if n >= t + 2:
                strengths.append(f"{ROLE_LABEL[r]}: {n} (recomendado {t})")
            elif n < t - 1:
                weaknesses.append(f"{ROLE_LABEL[r]}: {n} (recomendado {t})")
        rec_lands = rec_land_count(bracket, avg, [p.card for p in picks], profile)
        if lands < rec_lands - 2:
            weaknesses.append(f"Pocas tierras: {lands} para una curva promedio de {avg:.2f} (recomendado ~{rec_lands})")
        elif lands > rec_lands + 2 and not (lands_plan(profile) and lands <= rec_lands + 5):
            weaknesses.append(f"Muchas tierras: {lands} (recomendado ~{rec_lands})")
        mana_rows = mb.check([p.card for p in picks if not is_basic(p.card.name)], cmds, basics_in, identity)
        weaknesses += mb.notes(mana_rows)
        big_mana = (profile["themes"].get("big_mana") or {}).get("enabler")
        # Lucas (Missy): "como Missy ya cuesta 6 maná la curva debería ser baja": the turns spent casting an expensive
        # commander aren't spent on the 99, so the rest of the deck has to be cheaper
        cmd_cmc = max((c.cmc for c in cmds), default=0)
        pricey_cmd = cmd_cmc >= 5 and not big_mana
        curve_max = CURVE_MAX[bracket] + (0.8 if big_mana else 0.0) - (0.2 * min(2, cmd_cmc - 4) if pricey_cmd else 0.0)
        if avg > curve_max:
            weaknesses.append(f"Curva alta para Bracket {bracket}: promedio {avg:.2f} (conviene ≤ {curve_max:.1f}"
                              + (f", tu comandante ya cuesta {cmd_cmc:g}" if pricey_cmd else "") + ")")
        on_plan = sum(p.synergy > 0 for p in nonland)
        (strengths if on_plan >= len(nonland) * 0.5 else weaknesses).append(
            f"{on_plan}/{len(nonland)} cartas trabajan con el plan del comandante ({', '.join([label(t) for t in profile['themes']] + ['tribal ' + '/'.join(sorted(profile['typal']))] * bool(profile['typal'])) or 'sin tema claro'})")
        if combos:
            strengths.append(f"{len(combos)} combo(s) en el mazo")
        cheat = profile.get("cheat")
        if cheat and cheat.get("fixed_pt"):
            who = cheat["by"].split(",")[0]
            fit = [p for p in nonland if cheat_fits(p.card, cheat)]
            kinds = "/".join(sorted(cheat["types"])) or "criaturas"
            (strengths if len(fit) >= 20 else weaknesses).append(
                f"{who} revive criaturas {kinds} del cementerio: tenés {len(fit)} en el mazo"
                + ("" if len(fit) >= 20 else " (conviene 20 o más)") + ".")
        elif cheat:
            who = cheat["by"].split(",")[0]
            fit = [p for p in nonland if cheat_fits(p.card, cheat)]
            bombs = [p for p in fit if "cheat" in p.reasons]
            duds = [p for p in fit if "cheat_dud" in p.reasons]
            msg = f"{who} pone criaturas en juego sin pagarlas: {len(bombs)} bombas"
            if cheat["kind"] == "library":
                msg += f" y {len(duds)} criaturas chicas entre {len(fit)} criaturas (cuantas más bombas y menos chicas, mejor lo que revela)"
            (strengths if len(bombs) >= 8 else weaknesses).append(msg + ".")

        # cards we never suggest cutting, and why
        protected: dict[str, str] = {n: "es tu comandante" for n in cmd_names}
        for n, reason in keep.items():
            if n not in resolved:
                continue
            protected[n] = f"tu motivo: {reason}" if reason else "marcaste que la jugás a propósito"
            for m in notes.get(n, {}).get("linked", []):
                protected.setdefault(m, f"va con {n} (según tu motivo)")
        for c in combos:
            for n in c.cards:
                protected.setdefault(n, "es pieza de un combo del mazo: " + " + ".join(c.cards))
            # what makes the combo work (Apprentice Necromancer brings Protean Hulk back to die again)
            for n in resolved:
                if n not in c.cards and len(n) > 4 and n in (c.prerequisites + "\n" + c.description):
                    protected.setdefault(n, "habilita un combo del mazo: " + " + ".join(c.cards))
        in_deck = set(resolved)
        for c in almost_all:
            present = [n for n in c.cards if n in in_deck]
            # only a line you can actually finish (the missing piece is in your collection, or there's no collection)
            if len(present) >= 2 and (not self.col or all(self.col.owns(m) for m in c.missing)):
                for n in present:
                    protected.setdefault(n, "parece parte de una línea de combo (" + " + ".join(c.cards) + ")")
        # tutors that can find a combo piece are part of the combo too (Spellseeker → Demonic Consultation)
        pieces = {n for c in combos for n in c.cards} | {n for c in almost_all for n in c.cards
                                                        if sum(m in in_deck for m in c.cards) >= 2 and n in in_deck}
        for p in nonland:
            if p.card.name in protected or "tutor" not in roles_of(p.card):
                continue
            found = [n for n in sorted(pieces) if n != p.card.name and self.db.get(n) and tutor_finds(p.card, self.db.get(n))]
            if found and not tutor_finds(p.card, None):  # generic tutors find anything: only flag restricted ones
                protected[p.card.name] = "es tutor de una pieza de combo: puede buscar " + ", ".join(found[:3])
        avg_score = sum(p.score for p in nonland) / max(1, len(nonland))
        weak_list = []
        for p in sorted((p for p in nonland if p.card.name not in protected), key=lambda p: p.score)[:10]:
            weak_list.append((p, self.why_weak(p, profile, avg_score)))

        # to play it in Bracket 3: what has to go (extra Game Changers, MLD, extra turns, 2-card infinites)
        # a replacement only if it's about as good as the deck's average card (Thrasios has 12 Game Changers to cut:
        # the 12th-best ramp spell in the collection isn't worth offering)
        cuts = self._bracket3_cuts(picks, cmds, combos, cands, floor=avg_score - 1.0) if bracket == 3 else []
        cut_names = {p.card.name for p, _, _ in cuts}
        weak_list = [(p, why) for p, why in weak_list if p.card.name not in cut_names]

        # replacements from the collection
        swaps = []
        counted = counted_body(cmds)
        if self.col:
            gc_now = sum(c.game_changer for c in deck_cards)
            used = set()
            used = {r.card.name for _, _, r in cuts if r}
            for weak, why in weak_list:
                wr = pick_roles(weak) - {"wincon"}
                if not wr and (weak.synergy <= 0 or proven(weak.card)):
                    continue  # we don't understand what it does (or a lot of people play it for a reason): ask, don't cut
                if ("haymaker" in weak.reasons or "wincon" in pick_roles(weak)) and weak.synergy > 0:
                    continue  # a finisher that fits the plan (Armageddon in Winota, Vicious Shadows in a wheel deck)
                    # is the deck's reason to exist
                # a widely played card, or one that already does a job for the plan, needs a much better reason to go:
                # the score is a heuristic, a 2-point edge between two on-plan cards is noise
                margin = 3.0 if proven(weak.card) or (wr and weak.synergy > 0) else 1.5
                for cand in cands:
                    if cand.card.name in used or cand.score < weak.score + margin:
                        continue
                    if set(cand.reasons) & DUD_REASONS:
                        continue  # never offer a card whose own text does nothing here
                    if self_conflict(cand.card, [q.card for q in picks if q.card.name != weak.card.name], identity, nonbasics):
                        continue  # never offer a card that breaks the deck it goes into (Back to Basics, Cage + Reanimate)
                    if unmet_need(cand.card, [q.card for q in picks if q.card.name != weak.card.name] + cmds, basics_in):
                        continue  # nor one that needs what this deck doesn't have (Skullclamp with 8 creatures)
                    if any(r in cand.reasons and r not in weak.reasons for r in ("anti_plan", "own_gy", "own_board", "creature_prot", "anti_hug")):
                        continue  # nor one that works against the plan (a wipe in a goad deck) for one that doesn't
                    if bracket >= 5 and effective_cmc(cand.card, cand.card.tags["roles"]) >= 5 and not cheat_fits(cand.card, profile.get("cheat")):
                        continue  # cEDH: never suggest a 5+ drop the commander doesn't put into play (Wildfire, Ember Swallower)
                    if proven(weak.card) and cand.card.tags["power"] < weak.card.tags["power"]:
                        continue  # don't trade a proven card for a weaker one that only wins on "it's a Human"
                    if stronger(weak, cand) or answers_less(weak, cand) or gifts(weak, cand, profile) or one_shot_for_engine(weak, cand):
                        continue  # Oko isn't cut for Insidious Fungus, nor Savage Swipe for Reclamation Sage
                    if "stax" in wr and stronger(weak, cand, by=0.0):
                        continue  # a lock for a weaker lock (Cursed Totem for Tomik) isn't an upgrade
                    if "wipe" in wr and (own_board_plan(profile) or counted[0]) and spares_own(weak.card) and not spares_own(cand.card):
                        continue  # Citywide Bust spares Arabella's small creatures; Path of Mettle kills them
                    if not keeps_count(weak, cand, counted):
                        continue  # Arabella counts small creatures: a Toy isn't swapped for an equipment or a Mimic Vat
                    if not wr and weak.synergy > 0 and (pick_roles(cand) - {"wincon"} or cand.synergy < weak.synergy + 0.5
                                                        or card_family(cand.card) != card_family(weak.card)
                                                        or cand.card.tags["power"] < weak.card.tags["power"] + 1.0):
                        continue  # a plan piece we can't name a job for (Skirk Alarmist in Missy, a power-2 Toy in
                        # Arabella, Michiko in Winota) only makes room for a clearly better card of the same kind and
                        # the same plan (Supreme Inquisitor → Mischievous Mystic); the rest gets asked about, not cut
                    if staple(weak.card) and not staple(cand.card):
                        continue  # Sol Ring, Swords, Top: only another staple replaces them (Mana Vault for a Signet in cEDH)
                    if "wincon" in pick_roles(weak) and "wincon" not in pick_roles(cand):
                        continue  # a finisher (Craterhoof, Reaper from the Abyss in Missy) only goes for another finisher
                    if "haymaker" in weak.reasons and "haymaker" not in cand.reasons:
                        continue  # a finisher (Armageddon in Winota) is only replaced by another finisher
                    if weak.synergy >= 1.5 and (cand.synergy <= weak.synergy or not plan_of(weak) <= set(cand.reasons)):
                        continue  # never trade a piece of the plan (a wheel in Xyris) for something that does a different part of it
                    weak_plan = plan_of(weak) - {"tournament", "edhrec", "haymaker"}
                    if wr and weak.synergy > 0 and weak_plan and not weak_plan & set(cand.reasons):
                        continue  # a card doing its job AND the plan (Ixidron in Missy) isn't traded for one doing only the job
                    if not wr and not same_job(weak, cand):
                        continue  # no role we know of: only something doing the same thing for the plan (Scroll Rack → topdeck)
                    if cand.card.game_changer and not weak.card.game_changer and gc_now >= br.RULES[bracket]["max_game_changers"]:
                        continue
                    cr = pick_roles(cand)
                    if wr and not (wr & cr):
                        continue
                    if "interaction" in wr and not wr & cr - {"interaction"} and (
                            ("counter" in weak.card.tags["roles"]) != ("counter" in cand.card.tags["roles"])):
                        continue  # a counterspell is replaced by a counterspell, a removal spell by removal
                    if "draw" in wr and REPEAT_RE.search(weak.card.text) and not REPEAT_RE.search(cand.card.text):
                        continue  # an engine (Dark Confidant) isn't upgraded by a one-shot (Brainstorm)
                    if effective_cmc(cand.card, cand.card.tags["roles"]) > effective_cmc(weak.card, weak.card.tags["roles"]) + 2 \
                            and not ("haymaker" in cand.reasons and "haymaker" in weak.reasons):
                        continue  # Dark Confidant isn't upgraded by a 6-drop: the curve is part of the plan
                    if not wr and not (set(cand.reasons) & set(weak.reasons)) and cand.synergy <= 0:
                        continue  # don't swap a card we don't understand for something unrelated
                    swaps.append((weak, cand, why, self.why_better(weak, cand)))
                    used.add(cand.card.name)
                    break

            # 1b) a curve too high for the bracket: the same job for at least 2 less mana, never a worse card
            if avg > curve_max:
                outs_c = {w.card.name for w, *_ in swaps}
                n_curve = 0
                heavy = sorted((p for p in nonland if p.card.name not in protected and p.card.name not in outs_c
                                and not is_haymaker(p.card) and p.synergy < 1.5 and not proven(p.card)
                                # an on-plan finisher (Reaper from the Abyss in Missy) earns its cost below cEDH
                                and not (bracket < 5 and "wincon" in pick_roles(p) and p.synergy > 0)
                                and not cheat_fits(p.card, profile.get("cheat"))
                                and effective_cmc(p.card, p.card.tags["roles"]) >= (4 if pricey_cmd else 5)),
                               key=lambda p: (-p.card.cmc, p.score))
                for weak in heavy:
                    if n_curve >= 3:
                        break
                    wr = pick_roles(weak) - {"wincon"}
                    wc = effective_cmc(weak.card, weak.card.tags["roles"])
                    for cand in cands:
                        if cand.card.name in used or not wr or not wr <= pick_roles(cand) or set(cand.reasons) & DUD_REASONS:
                            continue  # "the same job": all of it (Relic of Sauron ramps AND draws)
                        if self_conflict(cand.card, [q.card for q in picks], identity, nonbasics) or "anti_plan" in cand.reasons or "own_gy" in cand.reasons or "anti_hug" in cand.reasons \
                                or unmet_need(cand.card, [q.card for q in picks] + cmds, basics_in):
                            continue
                        weak_plan = plan_of(weak) - {"tournament", "edhrec", "haymaker"}
                        if weak.synergy > 0 and weak_plan and not weak_plan & set(cand.reasons):
                            continue  # cheaper, but off-plan: Ixidron (wipe that feeds Missy) isn't swapped for Cyclonic Rift
                        if effective_cmc(cand.card, cand.card.tags["roles"]) > wc - 2 or cand.score < weak.score - 0.3:
                            continue
                        if stronger(weak, cand) or answers_less(weak, cand) or gifts(weak, cand, profile) or one_shot_for_engine(weak, cand):
                            continue
                        if ("counter" in weak.card.tags["roles"]) != ("counter" in cand.card.tags["roles"]) and "interaction" in wr:
                            continue
                        if cand.card.game_changer and not weak.card.game_changer and gc_now >= br.RULES[bracket]["max_game_changers"]:
                            continue
                        msg = (f"Curva alta para Bracket {bracket} (promedio {avg:.2f}"
                               + (f", y tu comandante ya cuesta {cmd_cmc:g}" if pricey_cmd else "") + "): hace lo mismo por "
                               f"{int(wc - effective_cmc(cand.card, cand.card.tags['roles']))} maná menos.")
                        swaps.append((weak, cand, [msg], self.why_better(weak, cand)))
                        used.add(cand.card.name)
                        n_curve += 1
                        break

            # 2) the categories the deck is short on (Lucas 11/12: "que ofrezca reemplazos en las categorías flojas…
            #    solo para reemplazar cartas flojas, y con card draw bueno, no cosas chotas")
            categories, gap_swaps, dropped = self._category_offers(
                nonland, cands, role_counts, targets, protected, {w.card.name for w, *_ in swaps}, used, profile,
                identity, nonbasics, basics_in, cmds, avg_score, gc_now, counted, bracket, upgrade_swaps=swaps)
            swaps = [x for x in swaps if x[0].card.name not in dropped]
        else:
            categories, gap_swaps, _ = self._category_offers(
                nonland, [], role_counts, targets, protected, set(), set(), profile, identity, nonbasics, basics_in,
                cmds, avg_score, 0, counted, bracket)

        if len(swaps) > MAX_SWAPS:
            # Lucas: "traerme cosas que no había considerado, no rehacer mi mazo": the clearest few
            swaps = sorted(swaps, key=lambda x: -(x[1].score - x[0].score))[:MAX_SWAPS]
        # what's missing comes first; the rest are optional upgrades (Lucas: "si el mazo está bien, que lo diga y no
        # ofrezca nada, a lo sumo algo más eficiente pero como sugerencia")
        swaps = gap_swaps + swaps
        verdict = deck_verdict(categories, cuts, weaknesses, illegal, bracket, bool(swaps) and not gap_swaps)
        return {
            "commanders": cmds, "picks": picks, "unknown": unknown, "illegal": illegal,
            "size": sum(resolved.values()), "lands": lands, "avg_cmc": avg, "curve": curve,
            "role_counts": role_counts, "targets": targets, "profile": profile,
            "combos": combos, "almost": almost, "collection_combos": collection_combos, "bracket_estimate": est, "bracket_reasons": est_reasons, "violations": violations,
            "strengths": strengths, "weaknesses": weaknesses, "swaps": swaps, "cuts": cuts, "mana": mana_rows,
            "categories": categories, "verdict": verdict,
            "weakest": weak_list, "protected": protected, "keep": keep, "notes": notes, "bracket": bracket,
            # B3: the plan is what's left once the cuts break the combos it doesn't allow (else it'd praise a combo it cuts)
            "plan": game_plan(picks, [c for c in combos if bracket != 3 or not any(n in cut_names for n in c.cards)],
                              profile, bracket, lands, cmds),
        }

    def _category_offers(self, nonland: list[Pick], cands: list[Pick], role_counts: dict, targets: dict, protected: dict,
                         outs: set, used: set, profile: dict, identity, nonbasics: int, basics_in, cmds,
                         avg_score: float, gc_now: int, counted: tuple, bracket: int,
                         upgrade_swaps: list | None = None) -> tuple[list[dict], list[tuple], set]:
        """Each job the bracket and the plan ask for (robo, ramp, interacción…), how the deck stands on it and, for
        the ones it's short on, the best cards of the collection for that job, each one only in the place of a weak
        card (Lucas 11/12). Returns the categories and the swaps that fill them."""
        counts = dict(role_counts)
        deck = [q.card for q in nonland] + list(cmds)
        cheat = profile.get("cheat")
        cap = CATEGORY_MAX_CMC_CEDH if bracket >= 5 else CATEGORY_MAX_CMC
        tutors_now = counts.get("tutor", 0)
        # a card an optional upgrade already replaces can still make room for a job the deck has half or less of what
        # it needs (By Force → a tutor in a Missy with no tutors, rather than → a slightly better removal spell;
        # Star Compass → card draw in a Winota with 2 of 10, rather than → another mana creature)
        upgrades = {w.card.name: c.card.name for w, c, *_ in (upgrade_swaps or [])}
        outs, used = set(outs), set(used)
        swaps: list[tuple] = []
        dropped: set = set()

        def ecmc(c: Card) -> float:
            return effective_cmc(c, c.tags["roles"])

        def good(cand: Pick, role: str) -> bool:
            """Good for the job, not just "it draws a card": at least the deck's own level, efficient, and either a
            proven card or one that really works with this commander (an underdog with synergy)."""
            c = cand.card
            if cand.card.name in used or role not in pick_roles(cand) or set(cand.reasons) & DUD_REASONS:
                return False
            if set(cand.reasons) & {"anti_plan", "own_gy", "own_board", "creature_prot", "anti_hug", "color_hoser"}:
                return False
            if role == "wincon" and cand.synergy < CATEGORY_WINCON_SYNERGY:
                return False  # a finisher has to come out of the deck's plan (Lucas 7/12), not a generic one
            if cand.score < avg_score or c.tags["power"] < CATEGORY_POWER or not (proven(c) or cand.synergy >= 1.0):
                return False  # "card draw bueno, no cosas chotas"
            if ecmc(c) > cap[role] and not cheat_fits(c, cheat):
                return False
            if role == "draw" and not real_draw(c):
                return False  # a cantrip (Mind Stone's one card) or a rummage (Birgi) isn't what a deck short on cards needs
            if role == "draw" and (m := LOOT_RE.search(c.text)) and NUM.get(m.group(1), 0) <= NUM.get(m.group(2), 0) \
                    and not REPEAT_RE.search(c.text):
                return False  # nor a loot (Faithless Looting): it trades cards, it doesn't add them
            if feeds_opponents(c) and "wheels" not in profile.get("themes", {}):
                return False
            if c.game_changer and gc_now >= br.RULES[bracket]["max_game_changers"]:
                return False
            if "tutor" in c.tags["roles"] and tutors_now >= br.RULES[bracket]["max_tutors"]:
                return False
            others = [d for d in deck]
            return not self_conflict(c, others, identity, nonbasics) and not unmet_need(c, others, basics_in)

        def chosen_jobs() -> set:
            # a job the deck clearly chose (Lucas' Thrasios: five hatebears) isn't cut to fill another one
            return {r for r in ("stax", "tutor", "interaction", "draw", "ramp")
                    if (n := sum(r in pick_roles(q) for q in nonland if q.card.name not in outs)) >= 3
                    and n >= 2 * targets.get(r, 0)}

        def weak(p: Pick, scarce: set, jobs: set, empty: bool = False) -> bool:
            """A card that can leave to make room: below the deck's level, off-plan, and not doing a job the deck
            needs. Never the commander's plan, a finisher, a staple, a planeswalker or what you protect."""
            c, roles = p.card, pick_roles(p) - {"wincon"}
            if c.name in protected or (c.name in outs and not (c.name in upgrades and empty)) or proven(c) or c.game_changer or "Planeswalker" in c.type_line:
                return False
            if is_haymaker(c) or "wincon" in pick_roles(p) or set(p.reasons) & {"haymaker", "tournament", "edhrec", "big_mana_payoff"}:
                return False
            if p.synergy > 0 or roles & (scarce | jobs) or ("interaction" in roles and instant_speed(c)):
                return False
            # a card we don't know a job for (Bedlam in Arabella, Opposition in Xyris) gets asked about, never cut
            return bool(roles) and p.score <= avg_score - 0.75

        def pairs(out: Pick, cand: Pick) -> bool:
            if cand.score < out.score + 1.5 or stronger(out, cand) or gifts(out, cand, profile):
                return False
            if ecmc(cand.card) > ecmc(out.card) + 2:
                return False  # the curve is part of the plan (Sandstone Oracle for a 2-mana spell, even in Atla)
            if pick_roles(out) & {"interaction", "wipe"} and hits_creatures(out.card) and not hits_creatures(cand.card) \
                    and pick_roles(cand) & {"interaction", "wipe"}:
                return False
            return keeps_count(out, cand, counted)

        cats = {}
        for r in CATEGORY_ROLES:
            t, n = targets.get(r, 0), counts.get(r, 0)
            if t <= 0:
                continue
            status = "floja" if t - n >= 2 else "justa" if n < t else "bien"
            cats[r] = {"role": r, "label": ROLE_LABEL[r], "have": n, "target": t, "status": status,
                       "rows": [], "options": [], "note": ""}
        # the emptiest job first, relative to what the bracket asks (0/4 tutors before 5/10 draw); on a tie, the
        # order of GAP_ROLES (a Missy with no tutors and no draw gets the tutor first: Lucas 3/12)
        prio = GAP_ROLES + [r for r in CATEGORY_ROLES if r not in GAP_ROLES]
        order = sorted((r for r, c in cats.items() if c["status"] == "floja"),
                       key=lambda r: (-(cats[r]["target"] - cats[r]["have"]) / cats[r]["target"], prio.index(r)))
        n_rows = 0
        for r in order:
            cat = cats[r]
            deficit = cat["target"] - counts.get(r, 0)
            if deficit < 2:
                fills = [c.card.name for _, c, *_ in swaps if r in pick_roles(c)]
                cat["note"] = ("Se completa con " + ", ".join(fills) + ", que te sugiero en otra categoría.") if fills else ""
                continue
            options = [c for c in cands if good(c, r)][:8]
            cat["options"] = options[:CATEGORY_OPTIONS]
            if not options:
                cat["note"] = f"No encontré en tu colección {ROLE_LABEL[r].lower()} de calidad que entre en este mazo."
                continue
            want = 1 if deficit < CATEGORY_TWO_ROWS else CATEGORY_ROWS
            scarce = {x for x in CATEGORY_ROLES if counts.get(x, 0) <= targets.get(x, 0)}
            jobs = chosen_jobs()
            for out in sorted(nonland, key=lambda p: p.score):
                if len(cat["rows"]) >= want or n_rows >= MAX_GAP_ROWS:
                    break
                if not weak(out, scarce, jobs, empty=counts.get(r, 0) <= cat["target"] // 2):
                    continue
                fit = [c for c in options if c.card.name not in used and pairs(out, c)]
                if not fit:
                    continue
                cand = fit[0]
                if out.card.name in upgrades:
                    dropped.add(out.card.name)
                    used.discard(upgrades.pop(out.card.name))
                cat["rows"].append((out, fit[:CATEGORY_OPTIONS]))
                why = [f"Al mazo le falta {label(r)}: tiene {counts.get(r, 0)} y para Bracket {bracket} conviene {cat['target']}."]
                swaps.append((out, cand, why + self.why_weak(out, profile, avg_score),
                              [f"Aporta {label(r).lower()}, que es lo que le falta al mazo."] + self.why_better(out, cand)))
                used.add(cand.card.name)
                outs.add(out.card.name)
                n_rows += 1
                for x in pick_roles(cand):
                    counts[x] = counts.get(x, 0) + 1
                for x in pick_roles(out):
                    counts[x] = counts.get(x, 0) - 1
                gc_now += cand.card.game_changer - out.card.game_changer
                tutors_now += ("tutor" in cand.card.tags["roles"]) - ("tutor" in out.card.tags["roles"])
            if not cat["rows"]:
                cat["note"] = ("Las cartas flojas que podían salir ya van para otra categoría que está más vacía: "
                               if n_rows else "No hay cartas flojas para hacerle lugar sin tocar el plan ni otro rol que necesitás: ") \
                    + "si querés sumar, estas son las mejores de tu colección."
        return list(cats.values()), swaps, dropped

    def _bracket3_cuts(self, picks: list[Pick], cmds, combos: list[Combo], cands: list[Pick], floor: float = 0.0) -> list[tuple]:
        """Cards to take out so the deck fits Bracket 3, each with why and a replacement from the collection."""
        out: dict[str, tuple[Pick, str]] = {}
        by = {p.card.name: p for p in picks}
        gcs = sorted((p for p in picks if p.card.game_changer), key=lambda p: p.score)
        extra = len(gcs) + sum(c.game_changer for c in cmds) - br.RULES[3]["max_game_changers"]
        for p in gcs[:max(0, extra)]:
            out[p.card.name] = (p, f"Game Changer de más: Bracket 3 permite {br.RULES[3]['max_game_changers']} y tenés {len(gcs)}.")
        for p in picks:
            if br.is_mld(p.card):
                out.setdefault(p.card.name, (p, "Destrucción masiva de tierras: no se permite en Bracket 3."))
        turns = sorted((p for p in picks if br.is_extra_turn(p.card)), key=lambda p: -p.score)
        for p in turns[br.RULES[3]["max_extra_turn_cards"]:]:
            out.setdefault(p.card.name, (p, "Turno extra de más: en Bracket 3 conviene uno como máximo."))
        for c in combos:
            if br.combo_allowed(c, 3) or any(n in out for n in c.cards):
                continue
            pieces = [by[n] for n in c.cards if n in by]
            if pieces:
                p = min(pieces, key=lambda p: p.score)
                out[p.card.name] = (p, "Rompe el combo " + " + ".join(c.cards) + " (Bracket 3 no permite infinitos de 2 cartas ni turnos infinitos).")
        res, used = [], set()
        identity = set().union(*(c.color_identity for c in cmds)) if cmds else set()
        others = [q.card for q in picks if q.card.name not in out] + list(cmds)
        nonbasics = sum(1 for q in picks if q.card.is_land and not is_basic(q.card.name))
        counted = counted_body(cmds)

        def fits(p: Pick, q: Pick) -> bool:
            """The replacement does the same job as the card that has to go, at about its cost, and works here
            (not Brainstorm for Thassa's Oracle, Artisan of Kozilek for Splinter Twin, Tomik for Catastrophe)."""
            # a hatebear's or a lock's "stax" isn't matched: in Bracket 3 nobody needs another one (Kataki for Intruder Alarm)
            roles = pick_roles(p) - {"wincon", "mld", "stax"} | (roles_of(p.card) - {"wincon", "land", "stax"} if br.is_mld(p.card) else set())
            shared = roles & (pick_roles(q) | roles_of(q.card))
            if "tutor" in shared and not tutor_finds(q.card, None) and sum(tutor_finds(q.card, c) for c in others) < 6:
                shared.discard("tutor")  # Sterling Grove for Vampiric Tutor in a deck with two enchantments
            return (bool(shared) and not set(q.reasons) & DUD_REASONS and q.score >= floor
                    and keeps_count(p, q, counted)
                    and not q.card.game_changer and not br.is_mld(q.card) and not br.is_extra_turn(q.card)
                    and not set(q.reasons) & {"anti_plan", "own_gy", "anti_hug"}
                    and effective_cmc(q.card, q.card.tags["roles"]) <= effective_cmc(p.card, p.card.tags["roles"]) + 1
                    and not answers_less(p, q) and not feeds_opponents(q.card) and not one_shot_for_engine(p, q)
                    # like for like: a forced cut keeps the deck's shape (an aura for an aura, a creature for a creature)
                    and card_family(q.card) == card_family(p.card) and not stronger(p, q, by=2.0)
                    # a card of the plan (Archmage Emeritus in Kess) is replaced by one of the same plan
                    and not (p.synergy > 0 and (plan_of(p) - {"tournament", "edhrec", "haymaker"}) and not (plan_of(p) - {"tournament", "edhrec", "haymaker"}) & set(q.reasons))
                    and not ("draw" in roles and REPEAT_RE.search(p.card.text) and not REPEAT_RE.search(q.card.text)) and not (not pick_roles(p) - {"wincon"} and p.synergy > 0 and pick_roles(q) - {"wincon"})
                    and not self_conflict(q.card, others, identity, nonbasics) and not unmet_need(q.card, others))

        for p, why in out.values():
            # a land just becomes a basic; with nothing that does the same job, the cut goes without a replacement
            # (better none than a pavada: Lucas 5/12)
            rep = None if p.card.is_land else next((q for q in cands if q.card.name not in used and fits(p, q)), None)
            if rep:
                used.add(rep.card.name)
            res.append((p, why, rep))
        return res

    # ------------------------------------------------------------- explanations
    def why_weak(self, p: Pick, profile: dict, avg_score: float) -> list[str]:
        c, b = p.card, self.bracket
        roles = roles_of(c) - {"land", "removal", "counter"}
        out = []
        if "wincon" in roles_of(c) and not roles - {"wincon"}:
            out.append("Es un finisher: solo te sugiero cambiarlo por otro finisher.")
        elif not roles - {"wincon"} and plan_of(p) - {"tournament", "edhrec", "haymaker"}:
            out.append("Su trabajo es el plan del comandante (" + ", ".join(label(r) for r in sorted(plan_of(p) - {"tournament", "edhrec", "haymaker"})) + ").")
        elif not roles - {"wincon"}:
            out.append("No le detecté un rol claro (ramp, robo, interacción, tutor, stax, protección…). "
                       "Si la jugás por algo, explicámelo con «Explicar por qué la juego».")
        if p.synergy <= 0 and (profile["themes"] or profile["typal"]) and (b < 5 or not roles - {"wincon"}):
            out.append("No encaja con el plan que detecté para el comandante (" + ", ".join([label(t) for t in profile["themes"]] + ["tribal " + "/".join(sorted(profile["typal"]))] * bool(profile["typal"])) + ").")
        cmc = effective_cmc(c, c.tags["roles"])
        cheat = profile.get("cheat")
        if cheat_fits(c, cheat):
            cmc = 0  # its cost doesn't matter here
            if "cheat_dud" in p.reasons:
                out.append(f"{cheat['by'].split(',')[0]} la puede revelar y es un golpe flojo: conviene que las criaturas sean bombas.")
        if b >= 5 and cmc >= 4 and not is_haymaker(c):
            out.append(f"Cuesta {cmc:g}: en cEDH algo de 4 o más tiene que ganar la partida o cambiarla, y esta no lo hace.")
        elif cmc >= 6:
            out.append(f"Cuesta {cmc:g}, bastante para lo que hace.")
        recast = (profile["themes"].get("permanent_recast") or {}).get("payoff") and not re.search(r"Instant|Sorcery", c.type_line)
        if b >= 4 and roles & {"interaction"} and not instant_speed(c) and not recast:
            out.append("Es interacción a velocidad de conjuro.")
        if b >= 5 and "wipe" in roles:
            out.append("Los board wipes rinden poco en cEDH.")
        if re.search(r"target (blue|black|red|green|white) |if (it's|it is|that spell is) (blue|black|red|green|white)", c.text):
            out.append("Es interacción que solo sirve contra un color.")
        out.append(f"Puntaje {p.score:.1f} contra un promedio de {avg_score:.1f} en tu mazo.")
        return out

    def why_better(self, weak: Pick, cand: Pick) -> list[str]:
        out = []
        shared = (roles_of(weak.card) & roles_of(cand.card)) - {"land", "removal", "counter"}
        if shared:
            out.append("Cumple el mismo rol (" + ", ".join(label(r) for r in sorted(shared)) + ").")
        dc = effective_cmc(weak.card, weak.card.tags["roles"]) - effective_cmc(cand.card, cand.card.tags["roles"])
        if dc >= 1:
            out.append(f"Cuesta {dc:g} menos.")
        if instant_speed(cand.card) and not instant_speed(weak.card):
            out.append("Es instantánea.")
        if cand.synergy > weak.synergy:
            out.append("Trabaja mejor con tu comandante.")
        if cand.underdog:
            out.append("⭐ Es un underdog: poco jugada en general.")
        return out
