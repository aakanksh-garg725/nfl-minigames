"""Single local worker. PostgreSQL advisory locking prevents duplicate workers."""

import asyncio
import logging
import time

from sqlalchemy import select, text

from app.core.db import SessionLocal
from app.core.time import EASTERN, aware, utcnow
from app.models import NFLGame, NFLWeek, ProjectionSnapshot
from app.providers.espn import ESPNProvider
from app.providers.espn_nba import ESPNNBAProvider
from app.services.ingestion import run_sync, sync_schedule
from app.services.nba_ingestion import nba_week_done, sync_nba_schedule
from app.services.scoring import finalize

log = logging.getLogger(__name__)


class SyncWorker:
    def __init__(self):
        self.provider = ESPNProvider()
        self.nba = ESPNNBAProvider()
        self.last_projection = 0

    def tick(self):
        with SessionLocal() as db:
            # Session-level lock remains held on this dedicated connection through commits.
            with db.bind.connect() as connection:
                postgres = connection.dialect.name == "postgresql"
                if postgres and not connection.scalar(
                    text("select pg_try_advisory_lock(72803419)")
                ):
                    return
                try:
                    for run in (self._run, self._run_nba):
                        try:
                            run(db)
                        except Exception as error:
                            db.rollback()
                            log.error(
                                "sync_worker_step_failed: %s %s",
                                run.__name__,
                                type(error).__name__,
                            )
                finally:
                    if postgres:
                        connection.execute(text("select pg_advisory_unlock(72803419)"))

    def _run(self, db):
        season, week = self.provider.get_nfl_state()
        now = utcnow()
        sync_schedule(db, self.provider, season, week)
        db.commit()
        current = db.scalar(
            select(NFLWeek).where(
                NFLWeek.sport == "NFL", NFLWeek.season == season, NFLWeek.week == week
            )
        )
        if now < aware(current.closes_at) and time.monotonic() - self.last_projection > 1800:
            run_sync(db, self.provider, "projections", season, week)
            self.last_projection = time.monotonic()
        weeks = db.scalars(
            select(NFLWeek).where(NFLWeek.sport == "NFL", NFLWeek.scoring_status != "FINAL")
        ).all()
        for nfl_week in weeks:
            games = db.scalars(
                select(NFLGame).where(
                    NFLGame.sport == "NFL",
                    NFLGame.season == nfl_week.season,
                    NFLGame.week == nfl_week.week,
                )
            ).all()
            if games and any(aware(g.kickoff_at) <= now for g in games):
                run_sync(db, self.provider, "results", nfl_week.season, nfl_week.week)
                # At the following Tuesday opening, finalize only if all games/results are final.
                from datetime import timedelta

                if now >= aware(nfl_week.opens_at).astimezone(EASTERN) + timedelta(days=7):
                    finalize(db, nfl_week.season, nfl_week.week)
                    db.commit()

    def _run_nba(self, db):
        now = utcnow()
        season, week = self.nba.get_state(now)
        play_week, _ = sync_nba_schedule(db, self.nba, season, week)
        db.commit()
        snapshot = (
            db.get(ProjectionSnapshot, play_week.projection_snapshot_id)
            if play_week.projection_snapshot_id
            else None
        )
        if aware(play_week.opens_at) <= now < aware(play_week.closes_at) and (
            not snapshot or aware(snapshot.fetched_at) < nba_refresh_boundary(now)
        ):
            run_sync(db, self.nba, "projections", season, week)
        weeks = db.scalars(
            select(NFLWeek).where(NFLWeek.sport == "NBA", NFLWeek.scoring_status != "FINAL")
        ).all()
        for nba_week in weeks:
            if now < aware(nba_week.closes_at):
                continue
            run_sync(db, self.nba, "results", nba_week.season, nba_week.week)
            if nba_week_done(db, nba_week):
                finalize(db, nba_week.season, nba_week.week, sport="NBA")
                db.commit()


# Projection refreshes (Eastern): daily 9 AM, plus Sunday 9 PM and Monday 3 PM for
# late injury news before Monday's first tip.
NBA_REFRESH_TIMES = [(None, 9), (6, 21), (0, 15)]


def nba_refresh_boundary(now):
    from datetime import datetime, time, timedelta

    local = now.astimezone(EASTERN)
    latest = None
    for back in range(0, 8):
        day = local.date() - timedelta(days=back)
        for weekday, hour in NBA_REFRESH_TIMES:
            if weekday is not None and day.weekday() != weekday:
                continue
            moment = datetime.combine(day, time(hour), EASTERN)
            if moment <= local and (latest is None or moment > latest):
                latest = moment
        if latest:
            return latest
    return local


async def worker_loop():
    worker = SyncWorker()
    while True:
        try:
            await asyncio.to_thread(worker.tick)
        except Exception as error:
            log.error("sync_worker_failed: %s", type(error).__name__)
        await asyncio.sleep(180)


if __name__ == "__main__":
    asyncio.run(worker_loop())
