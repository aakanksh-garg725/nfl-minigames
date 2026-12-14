"""Per-sport rules. Everything sport-specific in the shared engine is looked up here."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.services.rules import RuleError


@dataclass(frozen=True)
class SportConfig:
    code: str
    game_type: str
    slots: tuple[str, ...]
    slot_positions: dict[str, frozenset[str]]
    # Smallest projection a player may have to appear in a case or offer.
    min_projection: Decimal
    max_week: int


NFL = SportConfig(
    code="NFL",
    game_type="DEAL",
    slots=("RB1", "RB2", "WR1", "WR2", "TE", "FLEX"),
    slot_positions={
        "RB1": frozenset({"RB"}),
        "RB2": frozenset({"RB"}),
        "WR1": frozenset({"WR"}),
        "WR2": frozenset({"WR"}),
        "TE": frozenset({"TE"}),
        "FLEX": frozenset({"RB", "WR", "TE"}),
    },
    min_projection=Decimal("3.0"),
    max_week=18,
)

# 2 guards, 2 forwards, 1 center and a 6th man from any position.
NBA = SportConfig(
    code="NBA",
    game_type="NBA_DEAL",
    slots=("G1", "G2", "F1", "F2", "C", "6TH"),
    slot_positions={
        "G1": frozenset({"PG", "SG"}),
        "G2": frozenset({"PG", "SG"}),
        "F1": frozenset({"SF", "PF"}),
        "F2": frozenset({"SF", "PF"}),
        "C": frozenset({"C"}),
        "6TH": frozenset({"PG", "SG", "SF", "PF", "C"}),
    },
    # Weekly total (per-game projection x games that week).
    min_projection=Decimal("25.0"),
    max_week=60,
)

SPORTS = {"NFL": NFL, "NBA": NBA}
BY_GAME_TYPE = {s.game_type: s for s in SPORTS.values()}

# NBA weeks run Monday-Sunday, numbered from the Monday on or before opening night.
NBA_SEASON_WEEK1_MONDAY = {2027: date(2026, 10, 19)}
NBA_SEASON_LAST_DAY = {2027: date(2027, 6, 25)}


def sport(code: str | None) -> SportConfig:
    config = SPORTS.get((code or "NFL").upper())
    if not config:
        raise RuleError("Unknown sport.", 422)
    return config


def for_game_type(game_type: str) -> SportConfig:
    return BY_GAME_TYPE.get(game_type, NFL)


def nba_last_week(season: int) -> int:
    start, last = NBA_SEASON_WEEK1_MONDAY[season], NBA_SEASON_LAST_DAY[season]
    return (last - start).days // 7 + 1
