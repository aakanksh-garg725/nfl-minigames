"""Additive upgrades for existing local practice databases."""

from sqlalchemy import inspect


def upgrade_practice_schema(engine):
    if engine.dialect.name != "sqlite":
        raise ValueError("Practice migrations require SQLite.")
    columns = {column["name"] for column in inspect(engine).get_columns("profiles")}
    if "favorite_team" not in columns:
        with engine.begin() as connection:
            connection.exec_driver_sql("ALTER TABLE profiles ADD COLUMN favorite_team VARCHAR(3)")
    for table in ("nfl_weeks", "nfl_games", "rivalries"):
        names = {column["name"] for column in inspect(engine).get_columns(table)}
        if "sport" not in names:
            with engine.begin() as connection:
                connection.exec_driver_sql(
                    f"ALTER TABLE {table} ADD COLUMN sport VARCHAR(8) NOT NULL DEFAULT 'NFL'"
                )
