"use client";
import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Trophy } from "lucide-react";
import { api, points } from "@/lib/api";
import type { Leaderboard } from "@/lib/types";
import { useAuth, useSport, useWeek } from "@/components/providers";
import { Empty, ErrorNotice, Loading, PageTitle } from "@/components/ui";

export default function LeaderboardPage() {
  const current = useWeek();
  const auth = useAuth();
  const { config } = useSport();
  // NBA: the week being scored stays on the board while next week is open.
  const live = current.data?.live_week ?? current.data;
  const [tab, setTab] = useState("weekly");
  const [season, setSeason] = useState<number | null>(null);
  const [week, setWeek] = useState<number | null>(null);
  const year = season ?? live?.season;
  const selectedWeek = week ?? live?.week;
  const canViewLineups =
    tab === "weekly" &&
    [current.data, live].some(
      (w) => w && year === w.season && selectedWeek === w.week,
    );
  const query = useQuery({
    queryKey: ["leaderboard", tab, year, selectedWeek],
    queryFn: () =>
      api<Leaderboard>(
        `/leaderboards/${tab}?season=${year}${tab === "weekly" ? `&week=${selectedWeek}` : ""}`,
      ),
    enabled: !!year && !!selectedWeek,
    refetchInterval: 30_000,
  });
  return (
    <>
      <PageTitle
        eyebrow="THE PROVING GROUND"
        title="Let the points talk."
        aside={<Trophy className="title-trophy" size={48} />}
      >
        Six players. Real performances. A place among the best.
      </PageTitle>
      <div className="leaderboard-controls">
        <div
          className="tab-group"
          role="tablist"
          aria-label="Leaderboard period"
        >
          <button
            role="tab"
            aria-selected={tab === "weekly"}
            className={tab === "weekly" ? "active" : ""}
            onClick={() => setTab("weekly")}
          >
            Weekly
          </button>
          <button
            role="tab"
            aria-selected={tab === "season"}
            className={tab === "season" ? "active" : ""}
            onClick={() => setTab("season")}
          >
            Season
          </button>
        </div>
        <div className="filter-group">
          <label>
            Season{" "}
            <input
              aria-label="Season"
              type="number"
              min={2020}
              max={2100}
              value={year || new Date().getFullYear()}
              onChange={(e) => setSeason(Number(e.target.value))}
            />
          </label>
          {tab === "weekly" && (
            <label>
              Week{" "}
              <select
                aria-label="Week"
                value={selectedWeek || 1}
                onChange={(e) => setWeek(Number(e.target.value))}
              >
                {Array.from({ length: config.maxWeek }, (_, i) => (
                  <option key={i + 1} value={i + 1}>
                    {i + 1}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
      </div>
      <ErrorNotice
        error={current.error || query.error}
        retry={() => {
          current.refetch();
          query.refetch();
        }}
      />
      {!current.error &&
        !query.error &&
        (query.isPending ? (
          <Loading label="Checking the standings…" />
        ) : !query.data?.rows.length ? (
          <Empty
            title="The top spot is up for grabs"
            href="/play"
            action="Build your lineup"
          >
            {tab === "season"
              ? "Users appear after completing at least one Deal or No Deal pick this season. Empty slots and weeks without a lineup score zero."
              : "Users appear after completing at least one Deal or No Deal pick this week. Empty roster spots score zero."}
          </Empty>
        ) : (
          <div className="panel leaderboard-panel">
            <div className="leaderboard-header">
              <h2>
                {tab === "weekly"
                  ? `Week ${selectedWeek} standings`
                  : `${year} season standings`}
              </h2>
              <span
                className={`status-pill ${query.data.status === "LIVE" ? "open" : ""}`}
              >
                <span />
                {tab === "season" ? "CUMULATIVE POINTS" : query.data.status}
              </span>
            </div>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>RANK</th>
                    <th>PLAYER</th>
                    {tab === "weekly" && (
                      <th className="align-right">PROJECTED {config.unit}</th>
                    )}
                    {tab === "season" && (
                      <>
                        <th>WEEKS</th>
                        <th>AVG. {config.unit}</th>
                      </>
                    )}
                    <th className="align-right">
                      {tab === "weekly"
                        ? `ACTUAL ${config.unit}`
                        : `SEASON TOTAL ${config.unit}`}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {query.data.rows.map((row) => (
                    <tr
                      key={row.user_id}
                      className={
                        row.user_id === auth.user?.id ? "your-row" : ""
                      }
                    >
                      <td>
                        <span className={`table-rank rank-${row.rank}`}>
                          {row.rank <= 3 ? <Trophy size={17} /> : null}
                          {row.rank}
                        </span>
                      </td>
                      <td>
                        <div className="leaderboard-user">
                          <span className="avatar">
                            {(row.display_name || row.username)
                              .slice(0, 2)
                              .toUpperCase()}
                          </span>
                          <div>
                            {canViewLineups ? (
                              <Link
                                className="leaderboard-lineup-link"
                                href={`/leaderboard/${year}/${selectedWeek}/${encodeURIComponent(row.user_id)}`}
                                aria-label={`View @${row.username}'s Week ${selectedWeek} lineup`}
                              >
                                <strong>
                                  {row.display_name || row.username}
                                </strong>
                                <span>View lineup ↗</span>
                              </Link>
                            ) : (
                              <strong>
                                {row.display_name || row.username}
                              </strong>
                            )}
                            <small>@{row.username}</small>
                          </div>
                        </div>
                      </td>
                      {tab === "season" && (
                        <>
                          <td>{row.weeks_played}</td>
                          <td>{points(row.average)}</td>
                        </>
                      )}
                      {tab === "weekly" && (
                        <td className="align-right">
                          {points(row.projected_score)}
                        </td>
                      )}
                      <td className="align-right table-score">
                        {points(row.score)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="panel-foot">
              <span>
                {canViewLineups
                  ? "Select a player to view their current-week lineup, including any empty slots."
                  : "Equal points share the same rank."}
              </span>
              <span>
                {tab === "season"
                  ? `${config.label} · ${config.scoring} · Total points across rostered players`
                  : `${config.label} · ${config.scoring} · Ranked by actual points`}
              </span>
            </div>
          </div>
        ))}
    </>
  );
}
