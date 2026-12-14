export type Sport = "nfl" | "nba";

export type SportConfig = {
  key: Sport;
  label: string;
  league: string;
  slots: readonly string[];
  slotLabels: Record<string, string>;
  /** Short unit for points, e.g. "PPR" or "FPTS". */
  unit: string;
  /** Scoring system name in a sentence, e.g. "full-PPR". */
  scoring: string;
  maxWeek: number;
  day: string;
  topbar: string;
  closedNotice: string;
  lockRule: string;
};

export const SPORTS: Record<Sport, SportConfig> = {
  nfl: {
    key: "nfl",
    label: "NFL",
    league: "nfl",
    slots: ["RB1", "RB2", "WR1", "WR2", "TE", "FLEX"],
    slotLabels: {},
    unit: "PPR",
    scoring: "full-PPR",
    maxWeek: 18,
    day: "Sunday",
    topbar: "FANTASY FOOTBALL",
    closedNotice:
      "This week’s lineup window is closed. New contests open Tuesday at 9 AM ET.",
    lockRule: "Sunday’s 1 PM Eastern lineup lock",
  },
  nba: {
    key: "nba",
    label: "NBA",
    league: "nba",
    slots: ["G1", "G2", "F1", "F2", "C", "6TH"],
    // Display names only: PG and SG both accept any guard, SF and PF any forward.
    slotLabels: { G1: "PG", G2: "SG", F1: "SF", F2: "PF", "6TH": "6th Man" },
    unit: "FPTS",
    scoring: "ESPN fantasy",
    maxWeek: 36,
    day: "week",
    topbar: "FANTASY BASKETBALL",
    closedNotice:
      "This week’s lineups are locked. Next week’s contest opens Thursday at 9 AM ET.",
    lockRule: "Monday’s first-tip lineup lock",
  },
};

let current: Sport = "nfl";

export function readStoredSport(): Sport {
  try {
    const value = localStorage.getItem("sport");
    return value === "nba" ? "nba" : "nfl";
  } catch {
    return "nfl";
  }
}

export function setCurrentSport(sport: Sport) {
  current = sport;
  try {
    localStorage.setItem("sport", sport);
  } catch {
    /* storage unavailable: the choice lasts for this page view */
  }
}

/** Used by the API client so every request carries the selected sport. */
export const currentSport = () => current;

export const slotLabel = (config: SportConfig, slot: string) =>
  config.slotLabels[slot] ?? slot;
