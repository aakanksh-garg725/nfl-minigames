"""NBA Deal or No Deal: shares the engine, separated from NFL by sport."""

from datetime import timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.auth import current_user
from app.core.db import get_db
from app.core.time import utcnow
from app.main import app, limited_user
from app.models import (
    DealCase,
    NFLGame,
    NFLWeek,
    Player,
    PlayerResult,
    Projection,
    ProjectionSnapshot,
    WeeklyEntry,
)
from app.providers.espn_nba import fantasy_points, per_game_projection
from app.services import game, scoring
from app.services.rules import ROUND_QUOTAS, RuleError
from app.services.sports import NBA

TEAMS = ["BOS", "NY", "LAL", "GS", "MIA", "SA", "OKC", "DEN"]
POSITIONS = [["PG"], ["SG"], ["PG", "SG"], ["SF"], ["PF"], ["SF", "PF"], ["C"], ["PF", "C"]]


@pytest.fixture
def nba_week(db):
    now = utcnow()
    week = NFLWeek(
        sport="NBA",
        season=2027,
        week=9,
        opens_at=now - timedelta(days=1),
        closes_at=now + timedelta(days=2),
        scoring_status="OPEN",
    )
    db.add(week)
    snapshot = ProjectionSnapshot(provider="espn_nba", season=2027, week=9)
    db.add(snapshot)
    db.flush()
    games = {}
    for i in range(0, len(TEAMS), 2):
        g = NFLGame(
            sport="NBA",
            provider="espn_nba",
            provider_game_id=f"g{i}",
            season=2027,
            week=9,
            home_team=TEAMS[i],
            away_team=TEAMS[i + 1],
            kickoff_at=now + timedelta(days=2, hours=i),
        )
        db.add(g)
        games[TEAMS[i]] = games[TEAMS[i + 1]] = g
    db.flush()
    for i in range(160):
        team, positions = TEAMS[i % 8], POSITIONS[i % 8]
        player = Player(
            provider="espn_nba",
            provider_player_id=f"nba{i}",
            full_name=f"Hooper {i}",
            position=positions[0],
            fantasy_positions=positions,
            team=team,
        )
        db.add(player)
        db.flush()
        db.add(
            Projection(
                snapshot_id=snapshot.id,
                player_id=player.id,
                season=2027,
                week=9,
                position=positions[0],
                team=team,
                opponent="",
                nfl_game_id=games[team].id,
                kickoff_at=games[team].kickoff_at,
                projected_ppr=Decimal(200 - i),
                raw_payload={"games": [{"id": games[team].provider_game_id, "opponent": "X"}]},
            )
        )
    week.projection_snapshot_id = snapshot.id
    db.commit()
    return week


def play_slot(db, user, slot):
    g = game.start_game(db, user, slot, sport="NBA")
    db.commit()
    g = game.act(db, user, g.id, "select", 1, g.version)
    for round_number in range(1, 5):
        for _ in range(ROUND_QUOTAS[round_number - 1]):
            closed = [
                c
                for c in game.game_cases(db, g)
                if c.status == "CLOSED" and c.case_number != g.selected_case_number
            ]
            g = game.act(db, user, g.id, "open", closed[0].case_number, g.version)
        g = game.act(db, user, g.id, "decision", (round_number, "NO_DEAL"), g.version)
    g = game.act(db, user, g.id, "final", "KEEP", g.version)
    db.commit()
    return g


def test_nba_full_lineup_respects_positions(db, user, nba_week):
    for slot in NBA.slots:
        g = play_slot(db, user, slot)
        assert g.status == "COMPLETE"
        cases = db.scalars(select(DealCase).where(DealCase.deal_game_id == g.id)).all()
        allowed = NBA.slot_positions[slot]
        for case in cases:
            positions = set(db.get(Player, case.player_id).fantasy_positions)
            assert positions & allowed, (slot, positions)
    entry = game.get_entry(db, user, nba_week)
    assert entry.game_type == "NBA_DEAL" and entry.status == "COMPLETE"
    assert [s.slot for s in game.entry_slots(db, entry)] == list(NBA.slots)
    # NFL is unaffected by the NBA entry.
    nfl_week = game.current_week(db)
    assert nfl_week.sport == "NFL"
    assert game.get_entry(db, user, nfl_week) is None


def test_nba_slot_must_belong_to_sport(db, user, nba_week):
    with pytest.raises(RuleError):
        game.start_game(db, user, "RB1", sport="NBA")
    with pytest.raises(RuleError):
        game.start_game(db, user, "G2", sport="NBA")  # slots are played in order


def test_nba_leaderboard_and_results_are_separate(db, user, nba_week):
    play_slot(db, user, "G1")
    entry = game.get_entry(db, user, nba_week)
    slot = game.entry_slots(db, entry)[0]
    db.add(
        PlayerResult(
            player_id=slot.player_id,
            season=2027,
            week=9,
            actual_ppr=Decimal("123.5"),
            provider="espn_nba",
            game_status="LIVE",
        )
    )
    db.commit()
    board = scoring.weekly_leaderboard(db, 2027, 9, "NBA")
    assert [r["score"] for r in board["rows"]] == [123.5]
    assert scoring.weekly_leaderboard(db, 2027, 9, "NFL")["rows"] == []
    season = scoring.season_leaderboard(db, 2027, "NBA")
    assert season["rows"][0]["score"] == 123.5


def test_live_week_stays_while_next_week_is_open(db, nba_week):
    now = utcnow()
    nba_week.opens_at, nba_week.closes_at = now - timedelta(days=5), now - timedelta(days=1)
    nxt = NFLWeek(
        sport="NBA",
        season=2027,
        week=10,
        opens_at=now - timedelta(hours=2),
        closes_at=now + timedelta(days=3),
    )
    db.add(nxt)
    db.commit()
    assert game.current_week(db, sport="NBA").week == 10
    assert game.live_week(db, sport="NBA").week == 9


def test_api_sport_param(db, user, nba_week):
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[current_user] = lambda: user
    app.dependency_overrides[limited_user] = lambda: user
    try:
        client = TestClient(app)
        week = client.get("/api/v1/week/current?sport=nba").json()
        assert week["sport"] == "NBA" and week["next_slot"] == "G1"
        assert week["slot_names"] == list(NBA.slots)
        created = client.post("/api/v1/deal-games?sport=nba", json={"slot": "G1"})
        assert created.status_code == 200, created.text
        player = created.json()["board"][0]
        assert player["games"] == 1
        assert client.get("/api/v1/week/current").json()["sport"] == "NFL"
        assert client.get("/api/v1/history?sport=nba").json()[0]["entry"]["week"] == 9
        assert client.get("/api/v1/history").json() == []
    finally:
        app.dependency_overrides.clear()


def test_espn_standard_points_and_blend():
    # 30 PTS, 3 3PM, 20 FGA, 11 FGM, 6 FTA, 5 FTM, 10 REB, 5 AST, 2 STL, 1 BLK, 3 TO
    stats = {
        "0": 30,
        "17": 3,
        "14": 20,
        "13": 11,
        "16": 6,
        "15": 5,
        "6": 10,
        "3": 5,
        "2": 2,
        "1": 1,
        "11": 3,
    }
    assert fantasy_points(stats) == Decimal(30 + 3 - 20 + 22 - 6 + 5 + 10 + 10 + 8 + 4 - 6)
    player = {
        "stats": [
            {
                "statSourceId": 1,
                "statSplitTypeId": 0,
                "externalId": "2027",
                "stats": {**stats, "42": 1},
            },
            {
                "statSourceId": 0,
                "statSplitTypeId": 0,
                "externalId": "2027",
                "stats": {"0": 100, "42": 5},
            },
        ]
    }
    value, _ = per_game_projection(player, 2027)
    assert value == (fantasy_points(stats) + Decimal(20)) / 2
    player["stats"][1]["stats"]["42"] = 4  # under 5 games: projection only
    assert per_game_projection(player, 2027)[0] == fantasy_points(stats)


def test_nba_entries_never_mix_with_nfl_week_entries(db, user, nba_week):
    play_slot(db, user, "G1")
    types = {e.game_type for e in db.scalars(select(WeeklyEntry))}
    assert types == {"NBA_DEAL"}
