"""Track a unique newly appeared hero across a verified battle boundary."""
from collections import Counter
from dataclasses import dataclass

MAX_OBSERVATION = 1.5
MAX_REFRESH_WAIT = 2.5


def shop_row(shop):
    """Confirmed full row, so not seeing a hero is evidence of absence."""
    slots = shop.get("slots") or ()
    if len(slots) != 4 or {r.get("slot") for r in slots} != {1,2,3,4}:
        return None
    if any(r.get("state") != "recognized" or not r.get("name") for r in slots):
        return None
    return tuple(r["name"] for r in sorted(slots,key=lambda r:r["slot"]))



def heroes(bench):
    """Return complete hero counts, or None if a hidden slot could be a hero."""
    slots = bench.get("slots")
    if (bench.get("state") not in ("confirmed","empty") or not isinstance(slots,list)
            or bench.get("slot_count") != len(slots)):
        return None
    counts = Counter()
    for card in slots:
        category = card.get("category")
        if card.get("state") != "recognized" or category not in {
                "hero","effect","equipment","talent","secret"}:
            return None
        if category == "hero":
            name = card.get("name")
            if not name or card.get("disabled"):
                return None
            counts[name] += 1
    return counts


@dataclass
class AfterBattle:
    battle_round: int
    start: float
    baseline: Counter | None = None
    prep_since: float | None = None
    candidate: str | None = None
    stage: str = "detect"
    sent_stamp: float = -1.
    buy_before: int = 0
    buy_name: str = "李元芳"
    free_before: int | None = None
    shop_before: tuple | None = None
    combat_pending: int = 0

    def refresh_sent(self, count, row, stamp):
        self.stage, self.sent_stamp = "refresh_wait", stamp
        self.free_before, self.shop_before = count, row

    def refresh_confirmed(self, shop, stamp):
        if stamp <= self.sent_stamp:
            return False
        ref = shop.get("refresh") or {}
        count = ref.get("remaining")
        kind = ref.get("kind")
        decreased = ((kind == "free" and type(count) is int and
                      0 <= count < self.free_before)
                     or (kind in ("paid","temporary") and self.free_before == 1))
        row = shop_row(shop)
        if shop.get("state") == "open" and decreased and row is not None and row != self.shop_before:
            self.stage = "shop"
            return True
        if stamp - self.sent_stamp >= MAX_REFRESH_WAIT:
            self.stage = "end"
        return False

    def sample(self, counts, stamp):
        # Use the first readable battle inventory, not a late frame that
        # might already contain the award. Empty is a valid known inventory.
        if (counts is not None and self.baseline is None and self.prep_since is None
                and self.start <= stamp <= self.start+2.5):
            self.baseline = Counter(counts)

    def identify(self, counts, stamp):
        """Accept one clear prep frame with exactly one new identifiable hero."""
        if self.prep_since is None:
            self.prep_since = stamp
        if self.baseline is None:
            self.stage = "end"
            return None
        if counts is not None:
            added = counts - self.baseline
            if self.baseline - counts or sum(added.values()) > 1:
                self.stage = "end"
                return None
            if sum(added.values()) == 1:
                name = next(iter(added))
                if counts[name] != 1:  # cannot tell the new copy from the old copy
                    self.stage = "end"
                    return None
                self.candidate = name
                self.stage = "deploy"
                return name
        if stamp - self.prep_since >= MAX_OBSERVATION:
            self.stage = "end"
        return None
