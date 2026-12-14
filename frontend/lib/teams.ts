import type { Sport } from "./sport";

export const teamLogo = (team: string, sport: Sport = "nfl") =>
  sport === "nba"
    ? `https://a.espncdn.com/i/teamlogos/nba/500/${team.toLowerCase()}.png`
    : `https://a.espncdn.com/i/teamlogos/nfl/500/${({ WSH: "wsh", LAR: "lar", LV: "lv" } as Record<string, string>)[team] || team.toLowerCase()}.png`;
