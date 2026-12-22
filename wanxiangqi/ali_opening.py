"""Single-action, confirm-before-continuing script for Ali round one."""
from dataclasses import dataclass, field

HEROES = ("桑启", "李元芳")
MAPLE = "枫叶舞"


@dataclass(frozen=True)
class Move:
    kind: str
    name: str = ""
    row: dict | None = None


@dataclass
class Opening:
    owned: set = field(default_factory=set)
    sold_slots: set = field(default_factory=set)
    refreshed: bool = False
    shopping_done: bool = False
    maple_done: bool = False
    launched: bool = False
    waiting: tuple | None = None
    last_stamp: float | None = None
    energy_ceiling: int | None = None

    @staticmethod
    def names(shop):
        return tuple((r.get("slot"), r.get("name")) for r in shop.get("slots") or ()
                     if r.get("state") == "recognized")

    @staticmethod
    def refresh_proof(shop, energy):
        ref = shop.get("refresh") or {}
        return (ref.get("kind"), ref.get("remaining"), energy, Opening.names(shop))

    def plan(self, *, shop, energy, bench, on_board, bench_clean, stamp, bench_counts=None, can_buy=None):
        """bench contains confirmed visible targets; clean is required to prove absence."""
        if self.launched or (self.last_stamp is not None and stamp <= self.last_stamp):
            return None, None
        confirmed = None
        if type(energy) is int and self.energy_ceiling is not None:
            if energy <= self.energy_ceiling:
                self.energy_ceiling = None
            else:
                energy = self.energy_ceiling
        if self.waiting:
            move, previous = self.waiting
            ref = shop.get("refresh") or {}
            if move.kind == "buy":
                if bench_counts is None:
                    if move.name not in bench:
                        return None, None
                elif bench_counts.get(move.name,0) <= (previous or 0):
                    return None, None
                if move.name in HEROES:
                    self.owned.add(move.name)
                self.sold_slots.add(move.row["slot"])
            elif move.kind == "refresh":
                old_kind, old_remaining, old_energy, old_names = previous
                new_remaining = ref.get("remaining")
                reduced = (type(old_remaining) is int and
                           ((ref.get("kind") == old_kind and type(new_remaining) is int
                             and new_remaining < old_remaining)
                            or (old_remaining == 1 and ref.get("kind") == "paid")))
                paid = (old_kind == "paid" and type(old_energy) is int and type(energy) is int
                        and old_energy - energy == move.row.get("cost_energy"))
                names_now = self.names(shop)
                changed = (len(names_now) == 4
                           and any(dict(old_names).get(i) not in (None, name) for i, name in names_now))
                if shop.get("state") != "open" or not (reduced or paid or changed):
                    return None, None
                self.sold_slots.clear()
            elif move.kind == "deploy":
                if move.name not in on_board or move.name in bench:
                    return None, None
            elif move.kind == "maple":
                if MAPLE in bench or not bench_clean or "桑启" not in on_board:
                    return None, None
                self.maple_done = True
            self.waiting = None
            confirmed = move

        self.owned.update(n for n in HEROES if n in bench or n in on_board)
        wanted = set(HEROES) if can_buy is None else {n for n in HEROES if can_buy(n)}
        if wanted <= self.owned:
            self.shopping_done = True
        if not self.shopping_done:
            if shop.get("state") == "closed":
                return Move("open"), confirmed
            if shop.get("state") != "open":
                return None, confirmed
            rows = shop.get("slots") or ()
            if {r.get("slot") for r in rows} != {1,2,3,4}:
                return None, confirmed
            unaffordable = set()
            for name in HEROES:
                if name in self.owned or name not in wanted:
                    continue
                row = next((r for r in rows if r.get("name") == name and
                            r.get("state") == "recognized" and r.get("kind") == "英雄"), None)
                if row is not None:
                    cost = row.get("price")
                    if type(cost) is not int or cost <= 0 or type(energy) is not int:
                        return None, confirmed
                    if cost <= energy:
                        # Existing hand must be known, not simply invisible.
                        return (Move("buy", name, row) if bench_clean else None), confirmed
                    unaffordable.add(name)
            # Already-bought slots may be blank; an unrelated unread slot is
            # never proof that one of the two heroes is missing.
            if any(r.get("state") != "recognized" and
                   r["slot"] not in self.sold_slots for r in rows):
                return None, confirmed
            missing = wanted - self.owned - unaffordable
            if not self.refreshed and missing:
                ref = shop.get("refresh") or {}
                kind, left, cost = ref.get("kind"), ref.get("remaining"), ref.get("cost_energy")
                # Respect locked just as a hard veto; ambiguous lock state is not permission.
                if shop.get("locked") is not False:
                    return None, confirmed
                free = kind in ("free","temporary") and type(left) is int and left > 0
                paid = kind == "paid" and type(cost) is int and cost > 0 and type(energy) is int
                if free or (paid and energy - cost >= 3 and not unaffordable):
                    return Move("refresh", row=ref), confirmed
                if not paid:  # unknown means wait, not proceed or spend blindly
                    return None, confirmed
            self.shopping_done = True

        for name in HEROES:
            if name not in self.owned:
                continue
            if name not in on_board:
                return (Move("deploy", name, bench[name]) if name in bench else None), confirmed
            if name == "桑启" and not self.maple_done:
                return (Move("maple", MAPLE, bench[MAPLE]) if MAPLE in bench else None), confirmed
        if self.owned and self.owned <= on_board:
            return Move("fight"), confirmed
        return None, confirmed

    def sent(self, move, stamp, *, shop=None, energy=None, bench_counts=None):
        self.last_stamp = stamp
        if ((move.kind == "buy" or move.kind == "refresh") and type(energy) is int
                and self.energy_ceiling is not None):
            energy = min(energy, self.energy_ceiling)
        if move.kind == "buy" and type(energy) is int:
            self.energy_ceiling = max(0, energy - move.row["price"])
        if move.kind == "fight":
            self.launched = True
        elif move.kind == "refresh":
            self.refreshed = True
            self.waiting = move, self.refresh_proof(shop, energy)
        elif move.kind != "open":
            self.waiting = move, ((bench_counts or {}).get(move.name,0) if move.kind=="buy" else None)
