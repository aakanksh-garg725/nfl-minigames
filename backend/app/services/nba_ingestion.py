"""NBA week, schedule, projection and result ingestion.

Weeks run Monday-Sunday. A week opens Thursday 9 AM ET before it and closes at
the week's first tip-off. Each projection is the player's whole-week total.
"""

from collections import Counter
from datetime import UTC, datetime, time, timedelta

from sqlalchemy import select

from app.core.time import EASTERN, aware, utcnow
from app.models import (
    LineupSlot,
    NFLGame,
    NFLWeek,
    Player,
    PlayerResult,
    Projection,
    ProjectionSnapshot,
    WeeklyEntry,
)
from app.providers.base import ProviderError
from app.providers.espn_nba import week_monday, week_opens_at
from app.services.rules import MIN_POOL_SIZE, is_playable_projection
from app.services.scoring import recompute
from app.services.sports import NBA


def week_status(games: list[NFLGame]) -> str:
    states = {g.status for g in games if g.status != "POSTPONED"}
    if not states or states == {"NOT_STARTED"}:
        return "NOT_STARTED"
    return "FINAL" if states == {"FINAL"} else "LIVE"


def sync_nba_schedule(db, provider, season, week, schedule=None):
    schedule = schedule if schedule is not None else provider.get_schedule(season, week)
    opens = week_opens_at(season, week)
    playable = [g for g in schedule if g.status != "POSTPONED"]
    if playable:
        closes = min(g.kickoff_at for g in playable)
    else:
        closes = datetime.combine(week_monday(season, week), time(19), EASTERN).astimezone(UTC)
    nba_week = db.scalar(
        select(NFLWeek).where(
            NFLWeek.sport == NBA.code, NFLWeek.season == season, NFLWeek.week == week
        )
    )
    if not nba_week:
        nba_week = NFLWeek(sport=NBA.code, season=season, week=week, opens_at=opens)
        db.add(nba_week)
    # Never move the deadline once it has passed, even if ESPN reschedules a game.
    if nba_week.closes_at is None or utcnow() < aware(nba_week.closes_at):
        nba_week.closes_at = closes
    games = []
    for source in schedule:
        game = db.scalar(
            select(NFLGame).where(
                NFLGame.provider == provider.name, NFLGame.provider_game_id == source.id
            )
        )
        if not game:
            game = NFLGame(
                sport=NBA.code,
                provider=provider.name,
                provider_game_id=source.id,
                season=season,
                week=week,
                home_team=source.home,
                away_team=source.away,
            )
            db.add(game)
        game.kickoff_at, game.status = source.kickoff_at, source.status
        games.append(game)
    db.flush()
    if nba_week.scoring_status != "FINAL":
        now = utcnow()
        nba_week.scoring_status = (
            "UPCOMING"
            if now < aware(nba_week.opens_at)
            else "OPEN"
            if now < aware(nba_week.closes_at)
            else "LIVE"
        )
    return nba_week, games


def upsert_nba_player(db, provider, source):
    player = db.scalar(
        select(Player).where(Player.provider == provider, Player.provider_player_id == source.id)
    )
    if not player:
        player = Player(provider=provider, provider_player_id=source.id)
        db.add(player)
    player.full_name, player.team, player.position = source.name, source.team, source.position
    player.first_name, _, player.last_name = source.name.partition(" ")
    player.fantasy_positions = source.metadata.get("positions") or [source.position]
    player.active, player.provider_metadata = source.active, source.metadata
    db.flush()
    return player


def sync_nba_projections(db, provider, season, week):
    schedule = provider.get_schedule(season, week)
    data = provider.get_week_projections(season, week, schedule)
    nba_week, games = sync_nba_schedule(db, provider, season, week, schedule)
    by_id = {g.provider_game_id: g for g in games}
    valid = [
        r
        for r in data
        if r.projected_ppr.is_finite() and all(g["id"] in by_id for g in r.raw["games"])
    ]
    counts = Counter()
    for row in valid:
        if is_playable_projection(row.projected_ppr, NBA.min_projection) and row.player.active:
            for position in row.player.metadata.get("positions") or [row.player.position]:
                counts[position] += 1
    for slot, positions in NBA.slot_positions.items():
        if sum(counts[p] for p in positions) < MIN_POOL_SIZE:
            raise ProviderError(f"NBA projection snapshot has too few players for the {slot} slot.")
    snapshot = ProjectionSnapshot(provider=provider.name, season=season, week=week)
    db.add(snapshot)
    db.flush()
    for row in valid:
        player = upsert_nba_player(db, provider.name, row.player)
        first = min((by_id[g["id"]] for g in row.raw["games"]), key=lambda g: g.kickoff_at)
        db.add(
            Projection(
                snapshot_id=snapshot.id,
                player_id=player.id,
                season=season,
                week=week,
                position=player.position,
                team=player.team,
                opponent="",
                # The player's first game this week: they lock when it tips.
                nfl_game_id=first.id,
                kickoff_at=first.kickoff_at,
                projected_ppr=row.projected_ppr,
                raw_payload=row.raw,
            )
        )
    nba_week.projection_snapshot_id = snapshot.id
    db.flush()
    return {"snapshot_id": snapshot.id, "players": len(valid)}


def sync_nba_results(db, provider, season, week):
    schedule = provider.get_schedule(season, week)
    nba_week, games = sync_nba_schedule(db, provider, season, week, schedule)
    if not any(aware(g.kickoff_at) <= utcnow() for g in games):
        return {"results": 0}
    data = provider.get_week_results(season, week, schedule)
    team_games: dict[str, list[NFLGame]] = {}
    for game in games:
        team_games.setdefault(game.home_team, []).append(game)
        team_games.setdefault(game.away_team, []).append(game)
    players = {
        p.provider_player_id: p
        for p in db.scalars(select(Player).where(Player.provider == provider.name))
    }
    existing = {
        r.player_id: r
        for r in db.scalars(
            select(PlayerResult).where(PlayerResult.season == season, PlayerResult.week == week)
        )
    }
    count = 0
    for row in data:
        player = players.get(row.player_id)
        if not player:
            continue
        result = existing.get(player.id)
        if not result:
            result = PlayerResult(player_id=player.id, season=season, week=week)
            db.add(result)
        result.actual_ppr, result.provider = row.actual_ppr, provider.name
        result.game_status = week_status(team_games.get(player.team, []))
        result.raw_payload, result.fetched_at = row.raw, utcnow()
        count += 1
    # A rostered player missing from ESPN's feed (e.g. waived) scored nothing this week.
    rostered = db.scalars(
        select(Player)
        .join(LineupSlot, LineupSlot.player_id == Player.id)
        .join(WeeklyEntry, WeeklyEntry.id == LineupSlot.entry_id)
        .where(
            WeeklyEntry.game_type == NBA.game_type,
            WeeklyEntry.season == season,
            WeeklyEntry.week == week,
        )
    ).all()
    seen = {p.id for p in players.values() if p.provider_player_id in {r.player_id for r in data}}
    for player in rostered:
        if player.id in seen or player.id in existing:
            continue
        db.add(
            PlayerResult(
                player_id=player.id,
                season=season,
                week=week,
                actual_ppr=0,
                provider=provider.name,
                game_status=week_status(team_games.get(player.team, [])),
            )
        )
    db.flush()
    recompute(db, season, week, NBA.code)
    return {"results": count}


def nba_week_done(db, nba_week) -> bool:
    games = db.scalars(
        select(NFLGame).where(
            NFLGame.sport == NBA.code,
            NFLGame.season == nba_week.season,
            NFLGame.week == nba_week.week,
        )
    ).all()
    last_day = week_monday(nba_week.season, nba_week.week) + timedelta(days=6)
    return (
        bool(games)
        and all(g.status in {"FINAL", "POSTPONED"} for g in games)
        and utcnow().astimezone(EASTERN).date() > last_day
    )
