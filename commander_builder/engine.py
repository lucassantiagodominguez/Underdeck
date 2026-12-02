"""Mode A (build a deck from the collection) and Mode B (analyze a deck and suggest upgrades)."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from . import bracket as br
from .carddb import Card, CardDB
from .collection import Collection, is_basic
from .combos import Combo, find_combos
from .roles import cedh_power, commander_profile, label, synergy, tag_card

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
MIN_LANDS = {3: 32, 4: 32, 5: 27}
MAX_TOP = {3: 6, 4: 5, 5: 2}  # cards with mana value 6+
BASIC_FOR = {"W": "Plains", "U": "Island", "B": "Swamp", "R": "Mountain", "G": "Forest"}
UNDERDOG_RANK = 3000  # global EDHREC rank above which a card is considered "under the radar"


def roles_of(card: Card) -> set[str]:
    r = set(tag_card(card).tags["roles"])
    if r & {"removal", "counter"}:
        r.add("interaction")
    return r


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

    def decklist(self) -> str:
        lines = [f"1 {c.name}" for c in self.commanders]
        lines += [f"1 {p.card.name}" for p in sorted(self.picks, key=lambda p: (p.card.is_land, p.card.cmc, p.card.name))]
        lines += [f"{n} {b}" for b, n in sorted(self.basics.items()) if n]
        return "\n".join(lines)

    @property
    def size(self) -> int:
        return len(self.commanders) + len(self.picks) + sum(self.basics.values())


class Engine:
    def __init__(self, db: CardDB, collection: Collection | None = None, log=print):
        self.bracket = 3
        self.db = db
        self.col = collection
        self.log = log

    # ------------------------------------------------------------------ scoring
    def score(self, card: Card, profile: dict) -> Pick:
        tag_card(card)
        syn, reasons = synergy(card, profile)
        roles = roles_of(card) - {"land"}
        if self.bracket >= 5:
            total = cedh_power(card) + 0.6 * syn + (0.4 if roles else 0.0)
        else:
            total = card.tags["power"] + 1.3 * syn + (0.6 if roles else 0.0)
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

    # ------------------------------------------------------------------ MODE A
    def build(self, commander: str, bracket: int = 3, partner: str | None = None, with_upgrades: bool = True) -> DeckResult:
        if self.col is None or not len(self.col):
            raise ValueError("Primero cargá tu colección.")
        self.bracket = bracket
        cmds, identity = self._commanders(commander, partner)
        profile = commander_profile(*cmds)
        rules = br.RULES[bracket]
        targets = TARGETS[bracket]
        cmd_names = {c.name for c in cmds}

        pool = [c for c in self.col.cards() if c and c.name not in cmd_names and not is_basic(c.name) and self._allowed(c, identity, bracket)]
        picks_all = {c.name: self.score(c, profile) for c in pool}
        spells = sorted((p for p in picks_all.values() if not p.card.is_land), key=lambda p: -p.score)
        lands = sorted((p for p in picks_all.values() if p.card.is_land), key=lambda p: -p.score)
        self.log(f"{len(pool)} cartas de tu colección entran en la identidad {''.join(sorted(identity)) or 'C'}.")

        chosen: dict[str, Pick] = {}
        state = {"gc": 0, "et": 0, "tutor": 0}

        def can_add(p: Pick) -> bool:
            c = p.card
            if c.name in chosen:
                return False
            if c.game_changer and state["gc"] >= rules["max_game_changers"]:
                return False
            if br.is_extra_turn(c) and state["et"] >= rules["max_extra_turn_cards"]:
                return False
            if "tutor" in c.tags["roles"] and state["tutor"] >= rules["max_tutors"]:
                return False
            return True

        def add(p: Pick, why: str):
            chosen[p.card.name] = p
            p.forced_by = p.forced_by or why
            state["gc"] += p.card.game_changer
            state["et"] += br.is_extra_turn(p.card)
            state["tutor"] += "tutor" in p.card.tags["roles"]

        # 1) combos among the best candidates
        combos: list[Combo] = []
        try:
            cand = [p.card.name for p in spells[:585]] + [p.card.name for p in lands if 'ramp' in p.card.tags['roles']][:15]
            found = find_combos(cand, [c.name for c in cmds])["included"]
            ok = [c for c in found if br.combo_allowed(c, bracket) and c.infinite]
            def combo_value(c: Combo):
                pieces = [picks_all[n] for n in c.cards if n in picks_all]
                avg = sum(p.score for p in pieces) / max(1, len(pieces))
                if bracket >= 5:  # cEDH: cheapest, most compact wins first
                    return (c.wins, -c.mana_value_needed - 2 * c.size, avg)
                return (c.wins, -c.size, avg, -c.mana_value_needed)
            ok.sort(key=combo_value, reverse=True)
            max_combos = {3: 1, 4: 2, 5: 3}[bracket]
            used = 0
            for c in ok:
                pieces = [picks_all[n] for n in c.cards if n in picks_all and n not in chosen]
                if used >= max_combos or len(pieces) > 4:
                    continue
                if all(can_add(p) for p in pieces):
                    for p in pieces:
                        add(p, "combo")
                    combos.append(c)
                    used += 1
            self.log(f"Combos encontrados en tu colección: {len(found)} (uso {len(combos)}).")
        except Exception as e:  # offline or API down: build without combos
            self.log(f"No pude consultar Commander Spellbook ({e}). Sigo sin combos.")

        # 2) land count from the expected curve
        n_lands = BASE_LANDS[bracket]

        # 3) fill role quotas
        def count(role):
            return sum(role in roles_of(p.card) for p in chosen.values())
        for role in ROLE_ORDER:
            need = targets[role] - count(role)
            if need <= 0:
                continue
            def key(p: Pick):
                bonus = 0.0
                if role == "ramp":
                    bonus = max(0, 3 - p.card.cmc) * 0.8
                elif role in ("interaction", "protection"):
                    bonus = (0.8 if "Instant" in p.card.type_line else 0) + max(0, 3 - p.card.cmc) * 0.4
                return p.score + bonus
            for p in sorted((p for p in spells if role in roles_of(p.card)), key=key, reverse=True):
                if need <= 0:
                    break
                if role in ("protection", "tutor", "wincon") and p.score < 6.5 and bracket < 5:
                    break  # don't force weak cards just to fill a minor quota
                if can_add(p):
                    add(p, ROLE_LABEL[role])
                    need -= 1

        # 4) fill remaining slots by score, watching the top of the curve
        max_top = MAX_TOP[bracket]
        slots = 100 - len(cmds) - n_lands
        def filler_value(p: Pick) -> float:
            # roles already above target are worth less (avoid 20 ramp pieces)
            over = sum(1 for r in roles_of(p.card) & set(targets) if count(r) >= targets[r] + 2)
            return p.score - 0.9 * over
        remaining = [p for p in spells if p.card.name not in chosen]
        while len(chosen) < slots and remaining:
            remaining.sort(key=filler_value, reverse=True)
            p = remaining.pop(0)
            if p.card.cmc >= 6 and sum(q.card.cmc >= 6 for q in chosen.values()) >= max_top:
                continue
            if can_add(p):
                add(p, "sinergia" if p.synergy > 0 else "calidad")
        # recompute land count with the final curve and trim/extend
        nonlands = list(chosen.values())
        avg = sum(p.card.cmc for p in nonlands) / max(1, len(nonlands))
        ramp_n = count("ramp")
        n_lands = BASE_LANDS[bracket] - (avg < 3.0) - (avg < 2.5) - (ramp_n >= 12) - (ramp_n >= 15)
        n_lands = max(MIN_LANDS[bracket], n_lands)
        slots = 100 - len(cmds) - n_lands
        while len(chosen) > slots:  # drop weakest non-forced filler
            weakest = min((p for p in chosen.values() if p.forced_by in ("sinergia", "calidad")), key=lambda p: p.score, default=None)
            if weakest is None:
                weakest = min(chosen.values(), key=lambda p: p.score)
            del chosen[weakest.card.name]
            state["gc"] -= weakest.card.game_changer
            state["et"] -= br.is_extra_turn(weakest.card)
            state["tutor"] -= "tutor" in weakest.card.tags["roles"]
        for p in spells:  # top up if we freed space
            if len(chosen) >= slots:
                break
            if can_add(p):
                add(p, "sinergia" if p.synergy > 0 else "calidad")

        # 5) mana base
        land_picks, basics = self._manabase(lands, identity, n_lands, list(chosen.values()), can_add)
        for p in land_picks:
            add(p, "tierra")
        total = len(cmds) + len(chosen) + sum(basics.values())
        if total < 100:  # not enough cards in the collection: pad with basics
            basics[self._main_basic(identity, chosen.values())] += 100 - total

        picks = list(chosen.values())
        deck_cards = [p.card for p in picks] + cmds
        res = DeckResult(
            commanders=cmds, picks=picks, basics=basics, combos=combos, bracket=bracket,
            violations=br.check_deck(deck_cards, combos, bracket),
            role_counts={r: count(r) for r in ROLE_ORDER}, targets=targets,
            curve=Counter(min(7, int(p.card.cmc)) for p in picks if not p.card.is_land),
        )
        res.role_counts["land"] = sum(p.card.is_land for p in picks) + sum(basics.values())
        for r in ROLE_ORDER:
            if res.role_counts[r] < targets[r]:
                res.notes.append(f"{ROLE_LABEL[r]}: {res.role_counts[r]}/{targets[r]}. No encontré suficientes cartas buenas de este rol en tu colección para estos colores.")
        if with_upgrades:
            res.upgrades = self.upgrades(res, profile, identity, bracket)
        return res

    def _main_basic(self, identity, picks) -> str:
        pips = Counter()
        for p in picks:
            for s in re.findall(r"\{([WUBRG])\}", p.card.mana_cost):
                pips[s] += 1
        if not identity:
            return "Wastes"
        col = max(identity, key=lambda c: pips[c])
        return BASIC_FOR[col]

    def _manabase(self, lands: list[Pick], identity, n_lands: int, spells: list[Pick], can_add):
        colors = set(identity)
        fast = self.bracket >= 4
        def land_value(p: Pick) -> float:
            c = p.card
            t = c.text
            prod = set(c.produced_mana) & colors
            utility = bool(c.tags["roles"] - {"land"}) or p.synergy > 0
            fetch = re.search(r"search your library for (a|an) [^.]*(land|plains|island|swamp|mountain|forest)", t)
            v = 0.0
            if len(colors) >= 2:
                v += 1.0 * min(len(prod), 3) - 0.7  # a basic gives ~0.3 here
                if fetch:
                    v += 1.8 if "basic" not in t else 0.0
            else:
                v += -1.0 if not utility else 0.0  # mono-color: basics are as good as most duals
            tapped = re.search(r"enters (the battlefield )?tapped", t)
            if tapped:
                v -= (0.5 if "unless" in t else 2.5) + (1.5 if fast else 0)
            if re.search(r"sacrifice it unless|return a land you control", t):
                v -= 1.5
            if re.search(r"\{1\}, \{t\}: add one mana of any color|spend this mana only", t):
                v -= 1.5  # filter lands / restricted mana
            if re.search(r"deals 1 damage to you|pay 1 life", t):
                v -= 0.2
            if utility:
                v += 1.0 + 0.6 * p.synergy
            if not prod and not fetch and not utility:
                v -= 2.0
            return v + (1.5 if c.game_changer else 0)
        ranked = sorted(lands, key=land_value, reverse=True)
        min_basics = {0: 0, 1: 14, 2: 10, 3: 6}.get(len(colors), 3)
        max_nonbasic = n_lands - min_basics
        chosen = [p for p in ranked if land_value(p) >= 1.0 and can_add(p)][:max(0, max_nonbasic)]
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
    def upgrades(self, res: DeckResult, profile: dict, identity, bracket: int, limit: int = 15) -> list[Pick]:
        """Cards you don't own that would improve the deck most (by our own score, not popularity)."""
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

    # ------------------------------------------------------------------ MODE B
    def analyze(self, deck: Counter, commander: str | None = None, bracket: int = 3, partner: str | None = None) -> dict:
        self.bracket = bracket
        names = [n for n in deck]
        resolved = {}
        unknown = []
        for n in names:
            c = self.db.get(n)
            (resolved.__setitem__(c.name, deck[n]) if c else unknown.append(n))
        if commander is None:
            commander = next((n for n in resolved if self.db.get(n).can_be_commander()), None)
            if commander is None:
                raise ValueError("Indicá cuál es el comandante.")
        cmds, identity = self._commanders(commander, partner)
        profile = commander_profile(*cmds)
        cmd_names = {c.name for c in cmds}
        cards = [self.db.get(n) for n in resolved if n not in cmd_names]
        picks = [self.score(c, profile) for c in cards if c]
        nonland = [p for p in picks if not p.card.is_land]
        targets = TARGETS[bracket]

        role_counts = {r: sum(r in roles_of(p.card) for p in nonland) for r in ROLE_ORDER}
        lands = sum(resolved[p.card.name] for p in picks if p.card.is_land)
        curve = Counter(min(7, int(p.card.cmc)) for p in nonland)
        avg = sum(p.card.cmc for p in nonland) / max(1, len(nonland))
        illegal = [p.card.name for p in picks if not p.card.color_identity <= identity or not p.card.legal]

        combos, almost = [], []
        try:
            r = find_combos([p.card.name for p in picks], list(cmd_names))
            combos = r["included"]
            owned_almost = [c for c in r["almost"] if self.col and all(self.col.owns(m) for m in c.missing)
                            and br.combo_allowed(c, bracket)]
            almost = owned_almost[:10]
        except Exception as e:
            self.log(f"No pude consultar Commander Spellbook ({e}).")

        deck_cards = [p.card for p in picks] + cmds
        violations = {b: br.check_deck(deck_cards, combos, b) for b in (3, 4)}
        est = br.estimate(deck_cards, combos)

        strengths, weaknesses = [], []
        for r in ROLE_ORDER:
            n, t = role_counts[r], targets[r]
            if n >= t + 2:
                strengths.append(f"{ROLE_LABEL[r]}: {n} (recomendado {t})")
            elif n < t - 1:
                weaknesses.append(f"{ROLE_LABEL[r]}: {n} (recomendado {t})")
        rec_lands = 36 - (avg < 3) - (avg < 2.5)
        if lands < rec_lands - 2:
            weaknesses.append(f"Pocas tierras: {lands} para una curva promedio de {avg:.2f} (recomendado ~{rec_lands})")
        elif lands > rec_lands + 2:
            weaknesses.append(f"Muchas tierras: {lands} (recomendado ~{rec_lands})")
        if avg > 3.6:
            weaknesses.append(f"Curva alta: promedio {avg:.2f}")
        on_plan = sum(p.synergy > 0 for p in nonland)
        (strengths if on_plan >= len(nonland) * 0.5 else weaknesses).append(
            f"{on_plan}/{len(nonland)} cartas trabajan con el plan del comandante ({', '.join(label(t) for t in profile['themes']) or 'sin tema claro'})")
        if combos:
            strengths.append(f"{len(combos)} combo(s) en el mazo")

        # weakest cards and replacements from the collection
        swaps = []
        if self.col:
            in_deck = set(resolved)
            gc_now = sum(c.game_changer for c in deck_cards)
            cands = [self.score(c, profile) for c in self.col.cards()
                     if c and c.name not in in_deck and not c.is_land and self._allowed(c, identity, bracket)]
            cands.sort(key=lambda p: -p.score)
            used = set()
            combo_pieces = {n for c in combos for n in c.cards}
            for weak in sorted((p for p in nonland if p.card.name not in combo_pieces), key=lambda p: p.score)[:12]:
                wr = roles_of(weak.card) - {"wincon"}
                for cand in cands:
                    if cand.card.name in used or cand.score < weak.score + 0.8:
                        continue
                    if cand.card.game_changer and not weak.card.game_changer and gc_now >= br.RULES[bracket]["max_game_changers"]:
                        continue
                    if wr and not (wr & roles_of(cand.card)):
                        continue
                    swaps.append((weak, cand))
                    used.add(cand.card.name)
                    break

        return {
            "commanders": cmds, "picks": picks, "unknown": unknown, "illegal": illegal,
            "size": sum(resolved.values()), "lands": lands, "avg_cmc": avg, "curve": curve,
            "role_counts": role_counts, "targets": targets, "profile": profile,
            "combos": combos, "almost": almost, "bracket_estimate": est, "violations": violations,
            "strengths": strengths, "weaknesses": weaknesses, "swaps": swaps,
        }
