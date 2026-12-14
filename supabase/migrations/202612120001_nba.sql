-- NBA Deal or No Deal: a sport dimension on shared tables. Existing rows stay NFL.
ALTER TABLE public.nfl_weeks ADD COLUMN sport varchar(8) NOT NULL DEFAULT 'NFL';
ALTER TABLE public.nfl_weeks DROP CONSTRAINT nfl_weeks_season_week_key;
ALTER TABLE public.nfl_weeks ADD CONSTRAINT nfl_weeks_sport_season_week_key UNIQUE (sport, season, week);
ALTER TABLE public.nfl_weeks DROP CONSTRAINT week_valid;
ALTER TABLE public.nfl_weeks ADD CONSTRAINT week_valid CHECK (
  opens_at < closes_at
  AND ((sport = 'NFL' AND week BETWEEN 1 AND 18) OR (sport = 'NBA' AND week BETWEEN 1 AND 60))
);

ALTER TABLE public.nfl_games ADD COLUMN sport varchar(8) NOT NULL DEFAULT 'NFL';
CREATE INDEX ix_nfl_games_sport_season_week ON public.nfl_games(sport, season, week);

ALTER TABLE public.lineup_slots DROP CONSTRAINT slot_valid;
ALTER TABLE public.lineup_slots ADD CONSTRAINT slot_valid CHECK (
  slot IN ('RB1','RB2','WR1','WR2','TE','FLEX','G1','G2','F1','F2','C','6TH')
);

ALTER TABLE public.rivalries ADD COLUMN sport varchar(8) NOT NULL DEFAULT 'NFL';
ALTER TABLE public.rivalries DROP CONSTRAINT rivalries_season_user_low_user_high_key;
ALTER TABLE public.rivalries ADD CONSTRAINT rivalries_sport_season_users_key UNIQUE (sport, season, user_low, user_high);
ALTER TABLE public.rivalries DROP CONSTRAINT rivalries_start_week_check;
ALTER TABLE public.rivalries ADD CONSTRAINT rivalries_start_week_check CHECK (start_week IS NULL OR start_week BETWEEN 1 AND 60);
ALTER TABLE public.rivalry_matchups DROP CONSTRAINT rivalry_matchups_week_check;
ALTER TABLE public.rivalry_matchups ADD CONSTRAINT rivalry_matchups_week_check CHECK (week BETWEEN 1 AND 60);
