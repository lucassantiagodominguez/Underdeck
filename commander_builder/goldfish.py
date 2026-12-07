"""Goldfish: play the deck alone many times and measure how it starts (no opponents, no interaction).

Per game (Monte Carlo with a fixed seed, so the numbers don't jump between runs):
- opening hand with London mulligans (multiplayer Commander: the first one is free): keep 2-5 lands, after two
  mulligans keep anything; the extra cards go to the bottom keeping the land/spell balance,
- one land per turn (a tapped land makes mana from the next turn), cheap ramp (rocks, dorks, land spells up to 3)
  cast as soon as there's mana for it,
- the turn the commander comes down (colours count: {B}{B} needs two black sources),
- screw (fewer than 3 lands on turn 4) and flood (9+ lands among the first 17 cards),
- the turn you've seen every piece of the deck's combos, alone and counting a tutor as the one piece missing.
Half the games are on the draw (in a 4-player pod you're rarely first). It's a guide, not a game: it doesn't cast
draw spells or tutors for value, so real decks see a bit more.
"""
from __future__ import annotations

import random
import re
from collections import Counter

N_GAMES = 1000
TURNS = 8
PIP_RE = re.compile(r"\{([WUBRG])\}")
TAP_ADD = re.compile(r"\{t\}[^.\n]*: add")
LAND_RAMP = re.compile(r"search your library for [^.]*lands?\b[^.]*(onto the battlefield|put (it|them|one) onto)|"
                       r"you may put (a|an additional) land card from your hand onto the battlefield", re.I)


def _mana_of(card) -> set[str]:
    from .engine import free_colors
    return set(free_colors(card)) or {"C"}


def _ramp_kind(card) -> str:
    """'rock' (a source from next turn on), 'land' (an extra tapped land) or '' for a card the goldfish doesn't cast."""
    if card.is_land or card.cmc > 3:
        return ""
    t = card.text or ""
    if TAP_ADD.search(t):
        return "rock"
    if LAND_RAMP.search(t):
        return "land"
    return ""


def _enters_tapped(card) -> bool:
    t = card.text or ""
    return bool(re.search(r"enters (the battlefield )?tapped", t)) and "unless" not in t and "you may pay" not in t


def castable(cost: str, cmc: float, sources: list[set[str]]) -> bool:
    """Can these sources pay the cost? Coloured pips first, each on the least flexible source that makes it."""
    if len(sources) < cmc:
        return False
    pool = sorted(sources, key=len)
    used = [False] * len(pool)
    for p in sorted(PIP_RE.findall(cost or ""), key=lambda x: sum(x in s for s in pool)):
        for i, s in enumerate(pool):
            if not used[i] and p in s:
                used[i] = True
                break
        else:
            return False
    return True


def simulate(cards: list, commanders: list, combos: list | None = None, games: int = N_GAMES, seed: int = 7) -> dict:
    """cards: the 99, one Card per copy (basics included). combos: the deck's Combo objects."""
    rnd = random.Random(seed)
    lib0 = [c for c in cards if c is not None]
    if len(lib0) < 40:
        return {}
    land = [c.is_land for c in lib0]
    ramp = [_ramp_kind(c) for c in lib0]
    tapped_land = [c.is_land and _enters_tapped(c) for c in lib0]
    colors = [_mana_of(c) if c.is_land or ramp[i] == "rock" else set() for i, c in enumerate(lib0)]
    tutor = ["tutor" in ((getattr(c, "tags", None) or {}).get("roles") or ()) for c in lib0]
    cmd_names = {c.name for c in commanders}
    cmd = max(commanders, key=lambda c: c.cmc) if commanders else None
    combo_sets = [s for cb in (combos or []) if (s := {n for n in cb.cards if n not in cmd_names})][:3]

    mull, screw, flood, mana_t3 = 0, 0, 0, 0
    land_on, cmd_by, seen_by, tut_by = Counter(), Counter(), Counter(), Counter()
    cmd_turns = []
    for g in range(games):
        on_draw = g % 2 == 1
        order = list(range(len(lib0)))
        mulls = 0
        while True:
            rnd.shuffle(order)
            hand = order[:7]
            if 2 <= sum(land[i] for i in hand) <= 5 or mulls >= 2:
                break
            mulls += 1
        mull += mulls > 0
        library = order[7:]
        bottom = max(0, mulls - 1)  # the first mulligan is free
        if bottom:
            many_lands = sum(land[i] for i in hand) > 3
            hand.sort(key=lambda i: (not land[i]) if many_lands else land[i])
            library += hand[:bottom]
            hand = hand[bottom:]
        flood += sum(land[i] for i in (hand + library)[:17]) >= 9
        seen = set(hand)
        board: list[set] = []      # mana sources that can tap this turn
        coming: list[set] = []     # sources that tap from next turn on (tapped lands, dorks)
        cmd_turn = None
        got_combo, got_tut = False, False
        for turn in range(1, TURNS + 1):
            board += coming
            coming = []
            if (turn > 1 or on_draw) and library:
                i = library.pop(0)
                hand.append(i)
                seen.add(i)
            lands_in_hand = sorted((i for i in hand if land[i]), key=lambda i: (tapped_land[i], -len(colors[i])))
            if lands_in_hand:
                i = lands_in_hand[0]
                hand.remove(i)
                (coming if tapped_land[i] else board).append(colors[i])
                land_on[turn] += 1
            spent = 0
            for i in sorted((i for i in hand if ramp[i]), key=lambda i: lib0[i].cmc):
                c = lib0[i]
                if spent + c.cmc <= len(board) and castable(c.mana_cost, c.cmc, board):
                    spent += c.cmc
                    hand.remove(i)
                    if ramp[i] == "rock" and not c.is_creature and c.cmc <= 2:
                        board.append(colors[i])  # Sol Ring, a Signet: taps right away (close enough)
                    else:
                        coming.append(colors[i] if ramp[i] == "rock" else {"W", "U", "B", "R", "G"})
            if cmd and cmd_turn is None and castable(cmd.mana_cost, cmd.cmc + spent, board):
                cmd_turn = turn
            if turn == 3 and len(board) + len(coming) >= 4:
                mana_t3 += 1
            if turn == 4 and sum(land[i] for i in seen) - sum(land[i] for i in hand) < 3:
                screw += 1
            if combo_sets:
                names = {lib0[i].name for i in seen}
                has_tutor = any(tutor[i] for i in seen)
                got_combo = got_combo or any(s <= names for s in combo_sets)
                got_tut = got_tut or got_combo or (has_tutor and any(len(s - names) <= 1 for s in combo_sets))
                seen_by[turn] += got_combo
                tut_by[turn] += got_tut
        cmd_turns.append(cmd_turn or TURNS + 1)
        for t in range(1, TURNS + 1):
            cmd_by[t] += (cmd_turn or 99) <= t

    def pct(n):
        return round(100 * n / games)
    cmd_turns.sort()
    out = {
        "games": games,
        "mulligan": pct(mull),
        "land_drops": [pct(land_on[t]) for t in range(1, 6)],
        "mana4_t3": pct(mana_t3),
        "screw": pct(screw), "flood": pct(flood),
        "commander": {"name": cmd.name, "cmc": cmd.cmc, "median_turn": cmd_turns[len(cmd_turns) // 2],
                      "by_turn": {t: pct(cmd_by[t]) for t in range(1, TURNS + 1)}} if cmd else None,
    }
    if combo_sets:
        out["combo"] = {"seen": {t: pct(seen_by[t]) for t in (4, 6, 8)}, "with_tutor": {t: pct(tut_by[t]) for t in (4, 6, 8)}}
    return out


def summary(g: dict) -> list[str]:
    """Plain-Spanish lines for the UI and the report."""
    if not g:
        return []
    out = [f"Mulligan en {g['mulligan']}% de las manos; {g['screw']}% de las partidas con menos de 3 tierras en el turno 4"
           f" y {g['flood']}% con 9 o más tierras entre las primeras 17 cartas."]
    out.append(f"4 o más fuentes de maná en el turno 3: {g['mana4_t3']}%.")
    c = g.get("commander")
    if c:
        t = c["median_turn"]
        out.append(f"{c['name']} (cuesta {c['cmc']:g}) baja en la mitad de las partidas para el turno {t}" if t <= TURNS
                   else f"{c['name']} (cuesta {c['cmc']:g}) no baja antes del turno {TURNS} en la mitad de las partidas")
    cb = g.get("combo")
    if cb:
        out.append(f"Ver todas las piezas de un combo: {cb['seen'][6]}% para el turno 6, {cb['with_tutor'][6]}% contando un tutor"
                   f" ({cb['with_tutor'][8]}% para el turno 8).")
    return out
