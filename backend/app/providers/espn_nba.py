"""ESPN NBA adapter (unofficial endpoints), used by NBA Deal or No Deal.

ESPN has no per-game NBA projections, only full-season projections. A player's
per-game projection is 50% ESPN's season projection per game and 50% their
actual average this season (once they have played 5+ games). The weekly
projection is that per-game value times the team's games in the week.
"""

import json
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from app.core.time import EASTERN, utcnow
from app.providers.base import GameData, PlayerData, ProjectionData, ProviderError, ResultData
from app.providers.espn import ESPNProvider
from app.services.sports import NBA_SEASON_LAST_DAY, NBA_SEASON_WEEK1_MONDAY

TEAMS = {
    1: "ATL",
    2: "BOS",
    3: "NO",
    4: "CHI",
    5: "CLE",
    6: "DAL",
    7: "DEN",
    8: "DET",
    9: "GS",
    10: "HOU",
    11: "IND",
    12: "LAC",
    13: "LAL",
    14: "MIA",
    15: "MIL",
    16: "MIN",
    17: "BKN",
    18: "NY",
    19: "ORL",
    20: "PHI",
    21: "PHX",
    22: "POR",
    23: "SAC",
    24: "SA",
    25: "OKC",
    26: "UTAH",
    27: "WSH",
    28: "TOR",
    29: "MEM",
    30: "CHA",
}
# ESPN lineup slot ids 0-4 are the five real positions.
SLOT_POSITIONS = {0: "PG", 1: "SG", 2: "SF", 3: "PF", 4: "C"}
DEFAULT_POSITIONS = {1: "PG", 2: "SG", 3: "SF", 4: "PF", 5: "C"}
# ESPN standard points: PTS +1, 3PM +1, FGA -1, FGM +2, FTA -1, FTM +1,
# REB +1, AST +2, STL +4, BLK +4, TO -2.
POINT_WEIGHTS = {
    "0": Decimal(1),  # points
    "17": Decimal(1),  # 3-pointers made
    "14": Decimal(-1),  # field goals attempted
    "13": Decimal(2),  # field goals made
    "16": Decimal(-1),  # free throws attempted
    "15": Decimal(1),  # free throws made
    "6": Decimal(1),  # rebounds
    "3": Decimal(2),  # assists
    "2": Decimal(4),  # steals
    "1": Decimal(4),  # blocks
    "11": Decimal(-2),  # turnovers
}
GAMES_PLAYED = "42"
MIN_GAMES_FOR_BLEND = 5
# Players ruled out are left out of the case pools until their status changes.
UNAVAILABLE = {"OUT", "INJURY_RESERVE", "SUSPENSION"}
FANTASY = "https://lm-api-reads.fantasy.espn.com/apis/v3/games/fba/seasons/{season}/segments/0/leaguedefaults/1"
SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"


def fantasy_points(stats: dict) -> Decimal:
    return sum(
        (Decimal(str(stats.get(key) or 0)) * weight for key, weight in POINT_WEIGHTS.items()),
        Decimal(0),
    )


def week_monday(season: int, week: int) -> date:
    return NBA_SEASON_WEEK1_MONDAY[season] + timedelta(weeks=week - 1)


def week_number(season: int, day: date) -> int:
    return (day - NBA_SEASON_WEEK1_MONDAY[season]).days // 7 + 1


def week_opens_at(season: int, week: int) -> datetime:
    # The Thursday 9 AM Eastern before the week's Monday.
    thursday = week_monday(season, week) - timedelta(days=4)
    return datetime.combine(thursday, time(9), EASTERN).astimezone(UTC)


def season_for(day: date) -> int:
    for season, start in sorted(NBA_SEASON_WEEK1_MONDAY.items()):
        if start - timedelta(days=7) <= day <= NBA_SEASON_LAST_DAY[season]:
            return season
    raise ProviderError("No NBA season is configured for the current date.")


def round3(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def season_record(player: dict, season: int, source: int):
    return next(
        (
            s
            for s in player.get("stats", [])
            if s.get("statSourceId") == source
            and s.get("statSplitTypeId") == 0
            and str(s.get("externalId")) == str(season)
        ),
        None,
    )


def per_game_projection(player: dict, season: int) -> tuple[Decimal | None, dict]:
    projected, actual = season_record(player, season, 1), season_record(player, season, 0)
    detail = {}
    values = []
    for label, record in (("projection", projected), ("season", actual)):
        if not record or not record.get("stats"):
            continue
        games = Decimal(str(record["stats"].get(GAMES_PLAYED) or 0))
        minimum = 1 if label == "projection" else MIN_GAMES_FOR_BLEND
        if games >= minimum:
            value = fantasy_points(record["stats"]) / games
            detail[f"{label}_per_game"] = str(round3(value))
            detail[f"{label}_games"] = int(games)
            values.append(value)
    if not values:
        return None, detail
    return sum(values, Decimal(0)) / len(values), detail


def parse_player(data: dict) -> PlayerData | None:
    team = TEAMS.get(data.get("proTeamId"))
    if not team:
        return None
    eligible = [SLOT_POSITIONS[s] for s in data.get("eligibleSlots", []) if s in SLOT_POSITIONS]
    primary = DEFAULT_POSITIONS.get(data.get("defaultPositionId"))
    if not primary and not eligible:
        return None
    positions = list(dict.fromkeys(eligible or [primary]))
    return PlayerData(
        str(data["id"]),
        data["fullName"],
        team,
        primary or positions[0],
        data.get("active", True),
        {"injury_status": data.get("injuryStatus"), "positions": positions},
    )


def status_of(event: dict) -> str:
    kind = event.get("status", {}).get("type", {})
    if kind.get("completed"):
        return "FINAL"
    if kind.get("state") == "in":
        return "LIVE"
    if kind.get("name") in {"STATUS_POSTPONED", "STATUS_CANCELED"}:
        return "POSTPONED"
    return "NOT_STARTED"


class ESPNNBAProvider(ESPNProvider):
    name = "espn_nba"
    sport = "NBA"

    def get_state(self, now: datetime | None = None) -> tuple[int, int]:
        """The week users play: the next week once Thursday 9 AM ET has passed."""
        now = now or utcnow()
        today = now.astimezone(EASTERN).date()
        season = season_for(today)
        week = max(1, week_number(season, today))
        if now >= week_opens_at(season, week + 1):
            week += 1
        return season, week

    def get_schedule(self, season: int, week: int) -> list[GameData]:
        games = {}
        monday = week_monday(season, week)
        for offset in range(7):
            day = monday + timedelta(days=offset)
            data = self._get(SCOREBOARD, params={"dates": day.strftime("%Y%m%d")}, ttl=60)
            if not isinstance(data, dict) or "events" not in data:
                raise ProviderError("ESPN NBA scoreboard format changed.")
            for event in data["events"]:
                competition = event["competitions"][0]
                teams = {}
                for side in competition["competitors"]:
                    teams[side["homeAway"]] = TEAMS.get(
                        int(side["team"]["id"]), side["team"]["abbreviation"]
                    )
                games[str(event["id"])] = GameData(
                    str(event["id"]),
                    teams["home"],
                    teams["away"],
                    datetime.fromisoformat(event["date"].replace("Z", "+00:00")),
                    status_of(event),
                )
        return sorted(games.values(), key=lambda g: (g.kickoff_at, g.id))

    def _nba_players(self, season: int, extra: dict, ttl=120) -> list[dict]:
        players, seen = [], set()
        for offset in range(0, 5000, 500):
            filters = {
                "players": {
                    "limit": 500,
                    "offset": offset,
                    "sortPercOwned": {"sortPriority": 1, "sortAsc": False},
                    **extra,
                }
            }
            data = self._get(
                FANTASY.format(season=season),
                params={"view": "kona_player_info"},
                headers={"x-fantasy-filter": json.dumps(filters)},
                ttl=ttl,
            )
            if not isinstance(data, dict) or not isinstance(data.get("players"), list):
                raise ProviderError("ESPN NBA fantasy player format changed.")
            batch = data["players"]
            for item in batch:
                pid = item.get("player", item)["id"]
                if pid in seen:
                    raise ProviderError(
                        "ESPN pagination repeated a player; refusing a partial set."
                    )
                seen.add(pid)
                players.append(item.get("player", item))
            if len(batch) < 500:
                break
        if not players:
            raise ProviderError("ESPN returned an empty NBA player pool.")
        return players

    def get_week_projections(self, season, week, schedule=None) -> list[ProjectionData]:
        schedule = schedule if schedule is not None else self.get_schedule(season, week)
        by_team: dict[str, list[GameData]] = {}
        for game in schedule:
            if game.status == "POSTPONED":
                continue
            by_team.setdefault(game.home, []).append(game)
            by_team.setdefault(game.away, []).append(game)
        players = self._nba_players(
            season,
            {
                "filterStatsForSourceIds": {"value": [0, 1]},
                "filterStatsForSplitTypeIds": {"value": [0]},
            },
        )
        rows = []
        for data in players:
            player = parse_player(data)
            if not player or player.metadata.get("injury_status") in UNAVAILABLE:
                continue
            games = by_team.get(player.team, [])
            per_game, detail = per_game_projection(data, season)
            if not games or per_game is None or per_game <= 0:
                continue
            raw = {
                **detail,
                "per_game": str(round3(per_game)),
                "games": [
                    {
                        "id": g.id,
                        "opponent": g.away if g.home == player.team else g.home,
                        "home": g.home == player.team,
                        "tip_at": g.kickoff_at.isoformat(),
                    }
                    for g in games
                ],
            }
            rows.append(ProjectionData(player, round3(per_game * len(games)), raw))
        if not rows:
            raise ProviderError("ESPN has no NBA projections for the requested week.")
        return rows

    def get_week_results(self, season, week, schedule=None) -> list[ResultData]:
        schedule = schedule if schedule is not None else self.get_schedule(season, week)
        game_ids = {g.id for g in schedule}
        last_day = week_monday(season, week) + timedelta(days=6)
        recent = utcnow().astimezone(EASTERN).date() - last_day <= timedelta(days=5)
        # Each player's last 10 games covers a recent week; older weeks need every game.
        extra = (
            {"filterStatsForTopScoringPeriodIds": {"value": 10, "additionalValue": [f"00{season}"]}}
            if recent
            else {
                "filterStatsForSourceIds": {"value": [0]},
                "filterStatsForSplitTypeIds": {"value": [5]},
            }
        )
        rows = []
        for data in self._nba_players(season, extra, ttl=60):
            if not TEAMS.get(data.get("proTeamId")):
                continue
            lines = [
                s
                for s in data.get("stats", [])
                if s.get("statSourceId") == 0
                and s.get("statSplitTypeId") == 5
                and str(s.get("externalId")) in game_ids
                and s.get("stats")
            ]
            total = sum((fantasy_points(s["stats"]) for s in lines), Decimal(0))
            rows.append(
                ResultData(
                    str(data["id"]),
                    total,
                    {
                        "games": {
                            str(s["externalId"]): str(fantasy_points(s["stats"])) for s in lines
                        }
                    },
                )
            )
        if not rows:
            raise ProviderError("ESPN has not published NBA results for the requested week.")
        return rows
