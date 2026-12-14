"use client";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { PageTitle } from "@/components/ui";
import { useSport } from "@/components/providers";

const NBA_RULES = [
  [
    "01",
    "Build your six",
    "Play one game for each slot in order: PG, SG, SF, PF, C, and 6th Man. The PG and SG slots take any guard (PG or SG), the SF and PF slots take any forward (SF or PF), and the 6th Man can be any position. Players can fill every slot their ESPN position eligibility allows. A player can only appear once in your lineup.",
  ],
  [
    "02",
    "Choose your case",
    "Players projected for at least 25 points this week are ranked by their total projected points for the week and split into 10 tiers. Each tier contributes one player, plus two extras: one from tier 1 or 2 and one from tier 3 or 4, for 12 jerseys. Pick one case to keep sealed.",
  ],
  [
    "03",
    "Open. Consider. Decide.",
    "Open 4 cases, then hear the first offer. Say NO DEAL to open 3 more, then 2, then 1. After each round, the Dealer offers a real player. A DEAL immediately locks that player into your slot.",
  ],
  [
    "04",
    "Keep it or swap it",
    "Turn down all four offers and two cases remain. Keep your original case or swap for the other. The player in your final case joins your lineup.",
  ],
  [
    "05",
    "Beat the clock",
    "Weeks run Monday to Sunday. Next week’s contest opens Thursday at 9 AM ET and locks at the week’s first tip-off (usually Monday night). Your lineup is set for the whole week.",
  ],
  [
    "06",
    "Every game counts",
    "Your players score ESPN fantasy points in every game they play that week, so a player with four games can outscore a star with two. Your score is the sum of your six players’ weekly totals. Ties share a rank.",
  ],
];

export default function RulesPage() {
  const { sport } = useSport();
  if (sport === "nba") return <NbaRules />;
  return (
    <>
      <PageTitle
        eyebrow="THE PLAYBOOK"
        title="A good lineup starts with a good call."
      >
        Everything you need to know before opening your first case.
      </PageTitle>
      <div className="rules-grid">
        {[
          [
            "01",
            "Build your six",
            "Play one game for each slot: RB1, RB2, WR1, WR2, TE, and FLEX, in that order. FLEX can be an RB, WR, or TE. A player can only appear once in your lineup.",
          ],
          [
            "02",
            "Choose your case",
            "Players projected for at least 3.0 points are ranked and split into 10 tiers. Each tier contributes one player, plus two extra unique players: one from tier 1 or 2 and one from tier 3 or 4, for 12 jerseys total. Pick one numbered case to keep sealed. Only the server knows who is inside.",
          ],
          [
            "03",
            "Open. Consider. Decide.",
            "Open 4 cases, then hear the first offer. Say NO DEAL to open 3 more, then 2, then 1. After each round, the Dealer offers a real player. A DEAL immediately locks that player into your slot.",
          ],
          [
            "04",
            "Keep it or swap it",
            "Turn down all four offers and two cases remain. Keep your original case or swap for the other. The player in your final case joins your lineup.",
          ],
          [
            "05",
            "Beat the clock",
            "The weekly contest opens Tuesday at 9 AM ET and closes Sunday at 1 PM ET. Players become unavailable at their real NFL kickoff. In-progress games expire at the earliest relevant kickoff; unfinished slots can restart before the weekly deadline.",
          ],
          [
            "06",
            "Let football settle it",
            "Projections set the board and value Dealer offers. Your leaderboard score is the sum of your six players’ actual full-PPR points. Finish all six slots to qualify. Ties share a rank. Season standings sum finalized weeks.",
          ],
        ].map(([number, title, text]) => (
          <section className="panel rule-card" key={number}>
            <span>{number}</span>
            <h2>{title}</h2>
            <p>{text}</p>
          </section>
        ))}
      </div>
      <div className="rules-fine panel">
        <h2>A few things worth knowing</h2>
        <p>
          Both jerseys and Dealer offers require at least 3.0 projected full-PPR
          points. The Dealer can select from the full eligible pool across all
          10 tiers. Every player on your board is unique.
        </p>
        <p>
          Starting a game freezes its projections. A later injury or projection
          update does not change your board. The Dealer may offer a player who
          isn’t on your board—or one whose case has already been opened. A
          declined player won’t be offered again in that game.
        </p>
        <p>
          Full-PPR scoring: 1 point per reception, 0.1 per rushing/receiving
          yard, 6 per rushing/receiving touchdown, 4 per passing touchdown, 0.04
          per passing yard, −2 per interception or lost fumble, 2 per two-point
          conversion, and 6 per return touchdown. Stat corrections may change
          scores.
        </p>
        <Link href="/play" className="button primary">
          I’m ready. Let’s play.
          <ArrowRight size={17} />
        </Link>
      </div>
    </>
  );
}

function NbaRules() {
  return (
    <>
      <PageTitle
        eyebrow="THE PLAYBOOK · NBA"
        title="A good lineup starts with a good call."
      >
        Everything you need to know before opening your first case.
      </PageTitle>
      <div className="rules-grid">
        {NBA_RULES.map(([number, title, text]) => (
          <section className="panel rule-card" key={number}>
            <span>{number}</span>
            <h2>{title}</h2>
            <p>{text}</p>
          </section>
        ))}
      </div>
      <div className="rules-fine panel">
        <h2>A few things worth knowing</h2>
        <p>
          Projections are for the whole week: a per-game projection times the
          number of games the player’s team plays. The per-game number blends
          ESPN’s season projection (50%) with the player’s actual average this
          season (50%, once they have played 5 games). Players ruled out,
          suspended or on injured reserve are left out of the case pools.
        </p>
        <p>
          Starting a game freezes its projections. Projections refresh daily at
          9 AM ET, plus Sunday night and Monday afternoon for late injury news.
          The Dealer may offer any eligible player, even one outside your board.
        </p>
        <p>
          ESPN standard scoring: points +1, 3-pointers made +1, field goals
          attempted −1, field goals made +2, free throws attempted −1, free
          throws made +1, rebounds +1, assists +2, steals +4, blocks +4,
          turnovers −2. Stat corrections may change scores.
        </p>
        <Link href="/play" className="button primary">
          I’m ready. Let’s play.
          <ArrowRight size={17} />
        </Link>
      </div>
    </>
  );
}
