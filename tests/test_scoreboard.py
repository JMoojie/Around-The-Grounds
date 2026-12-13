"""Tests with made-up teams and players (no real names in this repo)."""

import json
import os
import re
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# A made-up club, with its settings in a throwaway folder.
DATA = tempfile.TemporaryDirectory()
os.environ.update(ATG_DATA_DIR=DATA.name, ATG_CLUB_ID="11111111-2222-3333-4444-555555555555",
                  ATG_CLUB_NAME="Testville Tigers Cricket Club", ATG_TEAM_PREFIX="Testville Tigers",
                  ATG_SHORT_NAME="Tigers")

import config  # noqa: E402
import playcricket as pc  # noqa: E402
import scores  # noqa: E402
import screen  # noqa: E402
import server  # noqa: E402
import sponsor_cards  # noqa: E402
import extra_pages  # noqa: E402
import qr  # noqa: E402
import provisioning  # noqa: E402
import popups  # noqa: E402
import checkin  # noqa: E402
import notice_images  # noqa: E402

CLUB = config.get("club_id")
TODAY = date(2026, 11, 21)


def team(team_id, name, score="", overs=None, batting=False, home=False, club=False):
    return {"id": team_id, "displayName": name, "scoreText": score, "oversBowled": overs,
            "isBatting": batting, "isHome": home, "owningOrganisation": {"id": CLUB if club else "other-club"}}


def fixture(match_id, status, teams, start="2026-11-21T13:00:00.0000000+11:00", result=""):
    return {"id": match_id, "status": status, "round": {"name": "Round 7"}, "resultText": result,
            "matchSchedule": [{"matchDay": 1, "startDateTime": start}],
            "venue": {"name": "Home Ground", "playingSurface": {"name": "Oval 1"}}, "teams": teams}


OURS = config.get("team_prefix")
LIVE = fixture("live1", "LIVE", [team("r1", f"{OURS} U13 Mixed", "5-70", 24, home=True, club=True),
                                 team("o1", "Visitors U13", "0-42", 5.2, batting=True)],
               start="2026-11-21T08:30:00.0000000+11:00")
SCORECARD = {
    "status": "LIVE",
    "matchSummary": {"resultText": "Visitors U13 trails by 28",
                     "teams": [{"id": "o1", "isBatting": True}, {"id": "r1", "isBatting": False}]},
    "innings": [
        {"battingTeamId": "r1", "runsScored": 70, "numberOfWicketsFallen": 5, "oversBowled": 24,
         "inningsCloseType": "Overs Completed",
         "batting": [{"playerShortName": "D Hitter", "runsScored": 40, "ballsFaced": 50, "dismissalType": "Bowled",
                      "dismissalText": "b: E Thrower"}],
         "bowling": [{"playerShortName": "E Thrower", "oversBowled": 4, "wicketsTaken": 2, "runsConceded": 12}]},
        {"battingTeamId": "o1", "runsScored": 42, "numberOfWicketsFallen": 0, "oversBowled": 5.2,
         "inningsCloseType": "In Progress",
         "batting": [{"playerShortName": "A Batter", "runsScored": 30, "ballsFaced": 20, "isOnStrike": True,
                      "dismissalType": "Not Out"},
                     {"playerShortName": "B Batter", "runsScored": 9, "ballsFaced": 12, "isOnNonStrike": True,
                      "dismissalType": "Not Out"}],
         "bowling": [{"playerShortName": "C Bowler", "oversBowled": 1.2, "wicketsTaken": 0, "runsConceded": 8,
                      "isBowling": True}],
         "fallOfWickets": []},
    ],
}
UPCOMING = fixture("soon1", "UPCOMING", [team("r2", f"{OURS} 1st XI", club=True), team("o2", "Rivals 1st XI")])
def match_day():
    """The sample games' day (mid-morning), so tests don't depend on today's date."""
    return mock.patch.object(scores, "_now", return_value=scores._local("2026-11-21T10:00:00+11:00"))


OTHER_CLUB = fixture("other", "LIVE", [team("x1", "Somewhere U13B Gold"), team("x2", "Someone Else")])
LAST_WEEK = fixture("old", "COMPLETED", [team("r3", f"{OURS} 2nd XI", "120", 40, club=True),
                                         team("o3", "Old Rivals", "3-121", 30)],
                    start="2026-11-14T13:00:00.0000000+11:00", result="Old Rivals won by 7 wickets")
NEXT_WEEK = fixture("next", "UPCOMING", [team("r4", f"{OURS} 3rd XI", club=True), team("o4", "New Rivals")],
                    start="2026-11-28T13:00:00.0000000+11:00")


def patched(matches):
    """PlayCricket replaced by the made-up fixtures above."""
    return [
        mock.patch.object(pc, "fetch_organisation_seasons", return_value={"seasons": [{"id": "s"}]}),
        mock.patch.object(pc, "fetch_organisation_teams", return_value={"teams": [
            {"id": "r1", "name": f"{OURS} U13 Mixed", "grades": [{"id": "g1", "name": "U13"}]},
            {"id": "r2", "name": "1st XI", "grades": [{"id": "g1", "name": "U13"}]}]}),
        mock.patch.object(pc, "fetch_grade_matches", return_value={"matches": matches}),
        # Only the live game has a scorecard here; others go by their fixture record.
        mock.patch.object(pc, "fetch_match_scorecard",
                          side_effect=lambda match_id, max_age=None: SCORECARD if match_id == "live1" else {}),
    ]


def run_board(matches, today=TODAY):
    # The clock stands at 7 am on the made-up match day.
    patches = patched(matches) + [mock.patch.object(scores, "_now", return_value=scores._local(
        f"{today.isoformat()}T07:00:00+11:00"))]
    for p in patches:
        p.start()
    try:
        return scores.board(today)
    finally:
        for p in patches:
            p.stop()


class ScoresTests(unittest.TestCase):
    def test_live_game(self):
        with match_day():
            game = scores.summarise(LIVE, SCORECARD, {"r1"}, {}, "U13 Sat B", TODAY)
        self.assertEqual(game["state"], "live")
        self.assertEqual(game["team"], "U13 Mixed")
        self.assertEqual([(s["name"], s["score"], s["overs"], s["ours"]) for s in game["sides"]],
                         [("U13 Mixed", "5/70", "24", True), ("Visitors U13", "0/42", "5.2", False)])
        self.assertEqual(game["start"], "8:30 am")

    def test_match_day(self):
        result = run_board([LIVE, UPCOMING, OTHER_CLUB, LAST_WEEK])
        self.assertEqual(result["mode"], "today")
        # The other club's team isn't ours, and last week's game is over.
        self.assertEqual([(g["team"], g["state"]) for g in result["games"]],
                         [("U13 Mixed", "live"), ("1st XI", "upcoming")])

    def test_between_match_days(self):
        result = run_board([LAST_WEEK, NEXT_WEEK], today=date(2026, 11, 18))
        self.assertEqual(result["mode"], "between")
        self.assertEqual(result["results_day"], date(2026, 11, 14))
        self.assertEqual([(g["team"], g["state"], g["result"]) for g in result["results"]],
                         [("2nd XI", "done", "Old Rivals won by 7 wickets")])
        self.assertEqual([g["team"] for g in result["coming"]], ["3rd XI"])

    def test_game_nobody_is_scoring(self):
        with mock.patch.object(scores, "_now", return_value=scores._local("2026-11-21T18:00:00+11:00")):
            game = scores.summarise(UPCOMING, None, {"r2"}, {}, "Division 2", TODAY)
        self.assertEqual(game["state"], "unscored")
        self.assertIn("No live score", screen._live_card(game))
        self.assertIn("Started 1:00 pm", screen._live_card(game))

    def test_scores(self):
        self.assertEqual(scores._innings_score({"runsScored": 59, "numberOfWicketsFallen": 8,
                                                "inningsCloseType": "All Out"}), "59")
        self.assertEqual(scores._score_text("4-39"), "4/39")


class ScreenTests(unittest.TestCase):
    def test_live_page(self):
        result = run_board([LIVE, UPCOMING])
        html = screen.render_board(result)
        self.assertEqual(html.count('class="live-page'), 1)
        self.assertIn('data-title="Live scores"', html)
        self.assertIn(f"Bowling · {config.get("short_name")}", html)
        self.assertIn('<td>A Batter</td><td class="num">30*</td>', html)
        self.assertIn(f"{config.get("short_name")} 5/70</strong> (24 ov): D Hitter 40", html)
        self.assertIn('class="strip"', html)

    def test_match_day_also_shows_leaders_and_coming_up(self):
        result = run_board([LIVE, UPCOMING, NEXT_WEEK])
        self.assertEqual([g["team"] for g in result["coming"]], ["3rd XI"])
        result["leaders"] = {"season": "Summer", "runs": [("Dana Hitter", 160, "66")], "wickets": [], "catches": []}
        titles = re.findall(r'data-title="([^"]+)"', screen.render_board(result))
        self.assertEqual(titles, ["Live scores", "Season leaders · Summer", "Coming up · Saturday 28 November"])
        config.save(live_only=True)
        try:
            self.assertEqual(re.findall(r'data-title="([^"]+)"', screen.render_board(result)), ["Live scores"])
        finally:
            config.save(live_only=False)
        # The live scores, then one club page (a stats page or a notice, taking turns) after each round.
        self.addCleanup(lambda: config.save(live_mode="", notices=[], extra_key=""))
        self.addCleanup(extra_pages.clear)
        extra_pages.save({"pools": {"profiles": 1}, "pages": [
            {"title": "Career leaders", "html": "<p>leaders</p>"},
            {"title": "Club records", "html": "<p>records</p>"},
            {"title": "Player profile", "html": "<p>someone</p>", "pool": "profiles"}]})
        config.save(live_mode="break", notices=[{"id": "n1", "heading": "Presentation night", "text": "Friday 7pm"}])
        html = screen.render_board(result)
        self.assertEqual(re.findall(r'<div class="live-page[^"]*" data-title="([^"]+)"', html),
                         ["Live scores", "Career leaders"])   # the slot starts with the first club page
        self.assertEqual(html.count('class="pool-slot" data-pool="between"'), 1)
        self.assertEqual(re.findall(r'<template data-pool="between" data-title="([^"]+)"', html),
                         ["Career leaders", "Club notice", "Club records"])   # woven; profiles keep to their own pool
        self.assertNotIn("Season leaders", html)
        config.save(live_mode="live")
        self.assertEqual(re.findall(r'<div class="live-page[^"]*" data-title="([^"]+)"', screen.render_board(result)),
                         ["Live scores"])
        # Older boxes: "only live scores" ticked becomes the new club-page-between-rounds choice.
        config.save(live_mode="", live_only=True)
        self.assertEqual(config.live_mode(), "break")
        config.save(live_only=False)
        self.assertEqual(config.live_mode(), "all")
        extra_pages.clear()
        config.save(notices=[])
        # Before any game starts: today's games, then the rest.
        quiet = run_board([UPCOMING, NEXT_WEEK])
        quiet["leaders"] = result["leaders"]
        self.assertEqual(re.findall(r'data-title="([^"]+)"', screen.render_board(quiet)),
                         ["Today&#x27;s games", "Season leaders · Summer",
                          "Coming up · Saturday 28 November"])

    def test_two_day_game_after_stumps_is_coming_up_for_day_two(self):
        stumps = dict(fixture("two", "STUMPS", [team("r1", f"{OURS} U15 Mixed", "1-93", 23, club=True),
                                                  team("o1", "Visitors U15", "3-60", 21)]),
                      matchSchedule=[{"matchDay": 2, "startDateTime": "2026-11-27T17:15:00+11:00"},
                                     {"matchDay": 1, "startDateTime": "2026-11-20T17:15:00+11:00"}])
        finished = dict(stumps, id="done2", status="COMPLETED")
        board = run_board([stumps, finished, NEXT_WEEK])
        coming = {game["id"]: game for game in board["coming"]}
        self.assertNotIn("done2", coming)          # finished on day 1: no day 2 to come
        game = coming["two"]
        self.assertEqual((game["state"], game["day"], game["weekday"], game["start"]), ("upcoming", 2, "Fri", "5:15 pm"))
        self.assertEqual(board["coming_day"], date(2026, 11, 27))
        card = screen._live_card(game, with_day=True)
        self.assertIn("Day 2", card)
        self.assertIn("1/93", card)                 # the score so far

    def test_coming_up_shows_the_week_ahead(self):
        friday = fixture("fri", "UPCOMING", [team("r5", f"{OURS} U13", club=True), team("o5", "Juniors FC")],
                         start="2026-11-27T18:00:00.0000000+11:00")
        sunday = fixture("sun", "UPCOMING", [team("r6", f"{OURS} U18", club=True), team("o6", "Sunday CC")],
                         start="2026-11-29T09:00:00.0000000+11:00")
        later = fixture("dec", "UPCOMING", [team("r7", f"{OURS} 4th XI", club=True), team("o7", "Far Away")],
                        start="2026-12-05T13:00:00.0000000+11:00")
        undated = dict(fixture("tbc", "UPCOMING", [team("r8", f"{OURS} 5th XI", club=True), team("o8", "TBC")]),
                       matchSchedule=[])  # PlayCricket fixtures without a date yet
        result = run_board([LAST_WEEK, sunday, NEXT_WEEK, friday, later, undated], today=date(2026, 11, 24))
        # Friday's, Saturday's and Sunday's games, in order; the week after isn't included.
        self.assertEqual([g["team"] for g in result["coming"]], ["U13", "3rd XI", "U18"])
        html = screen.render_board(result)
        self.assertIn('data-title="Coming up · Fri 27 – Sun 29 November"', html)
        self.assertIn("Sat 1:00 pm", html)
        self.assertIn("Starts Fri 6:00 pm", html)
        # A fixture PlayCricket hasn't dated yet isn't in the week ahead.
        self.assertNotIn("Date TBC", html)
        self.assertNotIn("5th XI", html)

    def test_three_live_games_take_a_page_each(self):
        with match_day():
            game = scores.summarise(LIVE, SCORECARD, {"r1"}, {}, "U13", TODAY)
        html = screen.render_board({"mode": "today", "games": [game, dict(game, id="b"), dict(game, id="c")]})
        self.assertEqual(html.count('class="live-page'), 3)
        self.assertIn("1 of 3", html)

    def test_between_pages(self):
        html = screen.render_board(run_board([LAST_WEEK, NEXT_WEEK], today=date(2026, 11, 18)))
        self.assertIn('data-title="Latest results · Saturday 14 November"', html)
        self.assertIn('data-title="Coming up · Saturday 28 November"', html)
        self.assertIn("Old Rivals won by 7 wickets", html)

    def test_the_weekends_results_seniors_and_juniors(self):
        friday = fixture("fri", "COMPLETED", [team("r5", f"{OURS} U13 Mixed", "4-80", 20, club=True),
                                              team("o5", "Juniors FC", "78", 19.4)],
                         start="2026-11-20T17:15:00.0000000+11:00", result="Tigers won by 6 wickets")
        sunday = fixture("sun", "COMPLETED", [team("r6", f"{OURS} U18", "120", 30, club=True), team("o6", "Sunday CC", "2-121", 25)],
                         start="2026-11-22T12:00:00.0000000+11:00", result="Sunday CC won by 8 wickets")
        older = fixture("old2", "COMPLETED", [team("r7", f"{OURS} 4th XI", "99", 40, club=True), team("o7", "Long Ago", "3-100", 20)],
                        start="2026-11-07T13:00:00.0000000+11:00")
        saturday = dict(LAST_WEEK, matchSchedule=[{"matchDay": 1, "startDateTime": "2026-11-21T13:00:00.0000000+11:00"}])
        result = run_board([older, saturday, friday, sunday, NEXT_WEEK], today=date(2026, 11, 24))
        self.assertEqual([g["team"] for g in result["results"]], ["U13 Mixed", "2nd XI", "U18"])  # not the 7th
        self.assertTrue(scores.is_junior(result["results"][0]) and not scores.is_junior(result["results"][1]))
        html = screen.render_board(result)
        titles = re.findall(r'data-title="([^"]+)"', html)
        self.assertEqual(titles[:2], ["Latest results · Seniors · Fri 20 – Sun 22 November",
                                      "Latest results · Juniors · Fri 20 – Sun 22 November"])
        self.assertIn("Sat · Result", html)

    def test_top_performers_on_results(self):
        played = {"status": "COMPLETED",
                  "teams": [{"id": "r1", "players": [{"participantId": "p1", "name": "Dana Hitter"},
                                                     {"participantId": "p2", "name": "Eli Thrower"}]}],
                  "innings": [
                      {"battingTeamId": "r1", "batting": [
                          {"participantId": "p1", "runsScored": 66, "ballsFaced": 52, "dismissalType": "Caught"},
                          {"participantId": "p2", "runsScored": 66, "ballsFaced": 70, "dismissalType": "Not Out"}]},
                      {"battingTeamId": "o1", "bowling": [
                          {"participantId": "p2", "wicketsTaken": 4, "runsConceded": 14, "oversBowled": 6},
                          {"participantId": "p1", "wicketsTaken": 4, "runsConceded": 30, "oversBowled": 8}]}]}
        done = fixture("done1", "COMPLETED", [team("r1", f"{OURS} U13 Mixed", "6-150", 30, club=True),
                                              team("o1", "Visitors U13", "120", 28)], result="Tigers won by 30 runs")
        game = scores.summarise(done, played, {"r1"}, {}, "U13", TODAY)
        # Equal runs: fewer balls wins. Equal wickets: fewer runs wins.
        self.assertEqual(game["top"]["bat"], {"name": "Dana Hitter", "runs": 66, "balls": 52, "not_out": False})
        self.assertEqual(game["top"]["bowl"], {"name": "Eli Thrower", "wickets": 4, "runs": 14, "overs": "6"})
        card = screen._live_card(game, with_day=True)
        self.assertIn('<div class="game-top">Dana Hitter <strong>66</strong> (52) &nbsp;·&nbsp; '
                      'Eli Thrower <strong>4/14</strong></div>', card)
        with match_day():
            self.assertIsNone(scores.summarise(LIVE, SCORECARD, {"r1"}, {}, "U13", TODAY)["top"])  # only finished games

    def test_innings_over_shows_the_club_batting(self):
        with match_day():
            playing = scores.summarise(LIVE, SCORECARD, {"r1"}, {}, "U13", TODAY)
            closed = json.loads(json.dumps(SCORECARD))
            closed["innings"][1]["inningsCloseType"] = "All Out"
            for row in closed["innings"][1]["batting"] + closed["innings"][1]["bowling"]:
                row.update(isOnStrike=False, isOnNonStrike=False, isBowling=False)  # nobody left out there
            over = scores.summarise(LIVE, closed, {"r1"}, {}, "U13", TODAY)
        # The visitors batting: their card.
        self.assertIn("Batting · Visitors U13", screen._focus_card(playing, True, 10))
        # Their innings over, the game not yet finalised: back to our batting, theirs underneath.
        card = screen._focus_card(over, True, 10)
        self.assertIn(f"Batting · {config.get('short_name')}", card)
        self.assertIn("D Hitter", card)
        self.assertIn('<p class="earlier"><strong>Visitors U13 42</strong>', card)

    def test_juniors_bat_on_past_the_target(self):
        # The visitors pass 70 and keep batting (juniors play to the overs), 12 down
        # (unlimited wickets); PlayCricket has closed the innings and calls the game.
        chase = json.loads(json.dumps(SCORECARD))
        chase["innings"][1].update(runsScored=96, numberOfWicketsFallen=12, oversBowled=14,
                                   inningsCloseType="Target Reached")
        chase["matchSummary"] = {"resultText": "Visitors U13 won by 0 wickets",
                                 "teams": [{"id": "o1", "isBatting": False}, {"id": "r1", "isBatting": False}]}
        with match_day():
            game = scores.summarise(LIVE, chase, {"r1"}, {}, "U13", TODAY)
        self.assertEqual(game["result"], "Visitors U13 passed the target of 71 · batting on")
        visitors = next(side for side in game["sides"] if side["id"] == "o1")
        self.assertEqual((visitors["score"], visitors["batting"]), ("12/96", True))
        card = screen._focus_card(game, True, 10)
        self.assertIn("Batting · Visitors U13", card)       # still their card, not ours
        self.assertIn('<tr class="in"><td>A Batter', card)
        self.assertIn("C Bowler &bull;", card)
        # Once nobody is out there, it's an innings like any other.
        for row in chase["innings"][1]["batting"] + chase["innings"][1]["bowling"]:
            row.update(isOnStrike=False, isOnNonStrike=False, isBowling=False)
        with match_day():
            game = scores.summarise(LIVE, chase, {"r1"}, {}, "U13", TODAY)
        self.assertEqual(game["result"], "Visitors U13 won by 0 wickets")

    def test_notices_have_their_own_time(self):
        self.addCleanup(lambda: config.SETTINGS_FILE.unlink(missing_ok=True))
        self.assertEqual(config.get("notice_seconds"), 5)
        self.assertIn('data-notice="5"', screen.render_page())
        client = server.app.test_client()
        client.post("/setup/pin", data={"pin": "2468", "again": "2468"})
        page = client.get("/setup").get_data(as_text=True)
        self.assertIn('name="notice_seconds"', page)
        token = re.search(r'name="csrf" value="([^"]+)"', page).group(1)
        client.post("/setup/notices/timing", data={"csrf": token, "notice_seconds": "8"})
        self.assertEqual(config.get("notice_seconds"), 8)
        self.assertIn('data-notice="8"', screen.render_page())

    def test_yesterdays_live_game_is_not_todays(self):
        friday = fixture("u11", "LIVE", [team("r9", f"{OURS} U11 Mixed", club=True), team("o9", "Visitors U11")],
                         start="2026-12-11T17:15:00+11:00")
        at = lambda moment: mock.patch.object(scores, "_now", return_value=scores._local(moment))  # noqa: E731
        with at("2026-12-12T00:30:00+11:00"):   # never scored: gone at midnight
            self.assertFalse(scores.is_today(friday, date(2026, 12, 12)))
        playing = fixture("late", "LIVE", [team("r9", f"{OURS} U11 Mixed", "3-80", 18, club=True),
                                           team("o9", "Visitors U11", "90", 20)], start="2026-12-11T17:15:00+11:00")
        with at("2026-12-12T00:30:00+11:00"):   # being scored, still going just after midnight
            self.assertTrue(scores.is_today(playing, date(2026, 12, 12)))
        with at("2026-12-12T09:00:00+11:00"):   # left on LIVE: not one of Saturday's games
            self.assertFalse(scores.is_today(playing, date(2026, 12, 12)))

    def test_live_on_playcricket_but_not_really(self):
        # Started in the app at 5:15 pm and never scored.
        empty = fixture("u11", "LIVE", [team("r9", f"{OURS} U11 Mixed", club=True), team("o9", "Visitors U11")],
                        start="2026-12-11T17:15:00+11:00")
        at = lambda moment: mock.patch.object(scores, "_now", return_value=scores._local(moment))  # noqa: E731
        with at("2026-12-11T17:40:00+11:00"):
            self.assertEqual(scores.summarise(empty, {"status": "LIVE"}, {"r9"})["state"], "live")  # just started
        with at("2026-12-11T20:00:00+11:00"):
            game = scores.summarise(empty, {"status": "LIVE"}, {"r9"})
        self.assertEqual(game["state"], "unscored")
        self.assertIn("No live score", screen._tile(game))
        with at("2026-12-12T00:52:00+11:00"):
            self.assertEqual(scores.summarise(empty, {"status": "LIVE"}, {"r9"})["state"], "unscored")
        # Scored, but left on LIVE after its day: a result waiting to be confirmed.
        with at("2026-11-21T18:00:00+11:00"):
            self.assertEqual(scores.summarise(LIVE, SCORECARD, {"r1"})["state"], "live")
        with at("2026-11-22T09:00:00+11:00"):
            self.assertEqual(scores.summarise(LIVE, SCORECARD, {"r1"})["state"], "done")

    def test_day_game_left_on_live_finishes_at_half_past_seven(self):
        firsts = dict(LIVE, matchSchedule=[{"matchDay": 1, "startDateTime": "2026-11-21T12:30:00.0000000+11:00"}])
        def at(clock, record=firsts, card=SCORECARD):
            with mock.patch.object(scores, "_now", return_value=scores._local(f"2026-11-21T{clock}:00+11:00")):
                return scores.summarise(record, card, {"r1"}, {}, "Division 1", TODAY)
        self.assertEqual(at("19:29")["state"], "live")
        self.assertEqual((at("19:30")["state"], at("19:30")["stumps"]), ("done", 0))
        # Day one of a two-day game: stumps, with day two still to come.
        two_days = dict(firsts, matchSchedule=firsts["matchSchedule"] + [
            {"matchDay": 2, "startDateTime": "2026-11-28T12:30:00.0000000+11:00"}])
        self.assertEqual((at("19:45", two_days)["state"], at("19:45", two_days)["stumps"]), ("done", 1))
        # An evening game (started after 3 pm) keeps going.
        evening = dict(LIVE, matchSchedule=[{"matchDay": 1, "startDateTime": "2026-11-21T17:30:00.0000000+11:00"}])
        self.assertEqual(at("19:45", evening)["state"], "live")

    def test_two_day_game_between_days_shows_stumps(self):
        two_days = dict(LIVE, status="PENDING", matchSchedule=[
            {"matchDay": 1, "startDateTime": "2026-12-04T17:00:00+11:00"},
            {"matchDay": 2, "startDateTime": "2026-12-11T17:00:00+11:00"}])
        card = dict(SCORECARD, status="PENDING")
        with mock.patch.object(scores, "_now", return_value=scores._local("2026-12-08T17:00:00+11:00")):
            game = scores.summarise(two_days, card, {"r1"}, {}, "U15", date(2026, 12, 8))
        self.assertEqual((game["state"], game["stumps"]), ("done", 1))
        self.assertIn("Stumps · Day 1", screen._live_card(game))
        self.assertIn("Stumps · Day 1", screen._tile(game))
        # After the second day it's a result again, and a finished game always is.
        with mock.patch.object(scores, "_now", return_value=scores._local("2026-12-12T09:00:00+11:00")):
            self.assertEqual(scores.summarise(two_days, card, {"r1"}, {}, "U15", date(2026, 12, 12))["stumps"], 0)
        with mock.patch.object(scores, "_now", return_value=scores._local("2026-12-08T17:00:00+11:00")):
            done = scores.summarise(dict(two_days, status="COMPLETED"), dict(card, status="COMPLETED"),
                                    {"r1"}, {}, "U15", date(2026, 12, 8))
        self.assertEqual(done["stumps"], 0)
        with mock.patch.object(scores, "_now", return_value=scores._local("2026-12-08T17:00:00+11:00")):
            self.assertEqual(scores.summarise(dict(two_days, status="STUMPS"), dict(card, status="STUMPS"),
                                              {"r1"}, {}, "U15", date(2026, 12, 8))["stumps"], 1)
        self.assertIn(">Result<", screen._live_card(done))

    def test_washed_out_innings_show_no_score(self):
        washed = {"status": "ABANDONED", "innings": [
            {"battingTeamId": "r1", "runsScored": 0, "numberOfWicketsFallen": 0, "oversBowled": 0},
            {"battingTeamId": "o1", "runsScored": 0, "numberOfWicketsFallen": 0, "oversBowled": 0}]}
        off = fixture("rain", "ABANDONED", [team("r1", f"{OURS} 3rd XI", club=True), team("o1", "Rain FC")])
        game = scores.summarise(off, washed, {"r1"}, {}, "", TODAY)
        self.assertEqual([(s["score"], s["overs"]) for s in game["sides"]], [("", ""), ("", "")])

    def test_messages(self):
        self.assertIn("No games scheduled", screen.render_board(
            {"mode": "between", "results": [], "coming": [], "results_day": None, "coming_day": None}))
        self.assertIn("Trying again", screen.render_board({"error": "Couldn't reach PlayCricket"}))


STATS = {
    "batting": [{"name": "Hitter, Dana", "statistics": {"battingAggregate": 160, "battingInnings": 5,
                                                        "battingHighScore": 66, "isBattingHSNotOut": True}},
                {"name": "Nought, Ned", "statistics": {"battingAggregate": 0, "battingInnings": 2}}],
    "bowling": [{"name": "Thrower, Eli", "statistics": {"bowlingWickets": 12, "bowlingRuns": 103,
                                                        "bowlingBestInnings": "4-14"}}],
    "fielding": [{"name": "Hands, Safe", "statistics": {"fieldingTotalCatches": 8, "matches": 6}}],
}


class LeadersTests(unittest.TestCase):
    def test_season_leaders_page(self):
        def stats(club_id, kind, season_id, offset=1, max_age=None):
            return {"totalRecords": len(STATS[kind]), "participants": STATS[kind]}

        with mock.patch.object(pc, "fetch_organisation_seasons",
                               return_value={"seasons": [{"id": "s", "name": "Summer 2026/27"}]}),              mock.patch.object(pc, "fetch_participant_statistics", side_effect=stats):
            leaders = scores.season_leaders()
        self.assertEqual(leaders["runs"], [("Dana Hitter", 160, "66*")])  # nobody on 0 runs
        self.assertEqual(leaders["wickets"], [("Eli Thrower", 12, "4/14")])
        self.assertEqual(leaders["catches"], [("Safe Hands", 8, 6)])
        html = screen.render_board({"mode": "between", "results": [], "coming": [], "results_day": None,
                                    "coming_day": None, "leaders": leaders})
        self.assertIn('data-title="Season leaders · Summer 2026/27"', html)
        self.assertIn("<td>Dana Hitter</td><td class=\"num\">160</td>", html)


class ServerTests(unittest.TestCase):
    def test_routes(self):
        client = server.app.test_client()
        self.assertIn(b"AROUND THE GROUNDS", client.get("/").data)
        self.assertEqual(client.get("/health").data, b"ok")
        with mock.patch.object(scores, "live_board", return_value={"error": "Couldn't reach PlayCricket",
                                                                   "checked": "1:00 pm"}):
            data = client.get("/board").get_json()
        self.assertEqual(data["checked"], "1:00 pm")
        self.assertIn("Trying again", data["html"])


class PublicViewTests(unittest.TestCase):
    def setUp(self):
        import public_view
        self.client = public_view.app.test_client()
        public_view._cache.update(at=0.0, payload=None)
        self.addCleanup(lambda: config.SETTINGS_FILE.unlink(missing_ok=True))

    def test_sponsors_follow_the_setting(self):
        config.save(sponsors=[{"name": "Big Bank", "file": "b" * 32 + ".png"}], sponsor_every=4)
        (config.SPONSOR_DIR).mkdir(parents=True, exist_ok=True)
        (config.SPONSOR_DIR / ("b" * 32 + ".png")).write_bytes(PNG)
        with mock.patch.object(scores, "live_board", return_value={"mode": "today", "games": [], "checked": "1 pm"}):
            data = self.client.get("/board").get_json()       # on by default
            self.assertIn("Big Bank", json.dumps(data["sponsors"]))
            self.assertEqual(data["sponsor_every"], 4)
            self.assertEqual(self.client.get("/media/sponsors/" + "b" * 32 + ".png").status_code, 200)
            config.save(public_sponsors=False)
            data = self.client.get("/board").get_json()
        self.assertEqual((data["sponsors"], data["sponsor_every"]), ([], 0))
        self.assertEqual(self.client.get("/media/sponsors/" + "b" * 32 + ".png").status_code, 404)

    def test_settings_version_is_current_even_when_the_scores_are_cached(self):
        # A stale version would make every open page reload itself until the cache ran out.
        with mock.patch.object(scores, "live_board", return_value={"mode": "today", "games": [], "checked": "1 pm"}):
            self.client.get("/board")
            config.save(notice_seconds=7)
            self.assertEqual(self.client.get("/board").get_json()["version"], config.version())

    def test_new_scores_wait_for_the_page_turn(self):
        script = screen.SCRIPT
        self.assertIn("pending = board;", script)
        turn = script[script.index("const nextPage"):script.index("const remote")]
        self.assertLess(turn.index("applyPending();"), turn.index("show(page + 1);"))

    def test_only_the_scoreboard_without_popups(self):
        config.save(sponsors=[{"name": "Big Bank", "file": ""}], show_popups=True, public_sponsors=False)
        event = scores.milestones(LIVE, MILESTONE_CARD, {"r1"}, {})[0]
        board = {"mode": "today", "games": [], "events": [event], "checked": "3:00 pm"}
        self.assertIn(b"AROUND THE GROUNDS", self.client.get("/").data)
        with mock.patch.object(scores, "live_board", return_value=board) as live, \
                mock.patch.object(popups, "fresh") as fresh:
            data = self.client.get("/board").get_json()
            self.client.get("/board")
        self.assertEqual((data["sponsors"], data["popups"], data["checked"]), ([], [], "3:00 pm"))
        self.assertNotIn("Big Bank", json.dumps(data))
        fresh.assert_not_called()             # visitors never use up the TV's popups
        self.assertEqual(live.call_count, 1)  # built once for everyone, not per visitor
        for path in ("/setup", "/remote", "/media/sponsors/" + "a" * 32 + ".png"):
            self.assertEqual(self.client.get(path).status_code, 404, path)
        self.assertEqual(self.client.post("/api/pages").status_code, 404)
        self.assertEqual(self.client.post("/setup/login").status_code, 404)


class ReachTests(unittest.TestCase):
    """How many saw the scoreboard, the sponsors' slides and the notices (analytics.py)."""

    def setUp(self):
        import analytics
        import public_view
        self.analytics, self.public = analytics, public_view
        for name in ("tv", "web"):
            (config.DATA_DIR / f"reach-{name}.json").unlink(missing_ok=True)
        public_view.REACH._data = None
        server.TV_REACH._data = None
        public_view._cache.update(at=0.0, payload=None)
        self.addCleanup(lambda: config.SETTINGS_FILE.unlink(missing_ok=True))
        config.save(sponsors=[{"id": "s1", "name": "Big Bank", "file": ""}],
                    notices=[{"id": "n1", "heading": "Player sponsor: Alex Example", "text": "Thanks to Big Bank"}])

    def test_counter(self):
        counter = self.analytics.Counter("unit")
        counter._data = None
        a, b = counter.visitor("1.2.3.4", "phone"), counter.visitor("5.6.7.8", "laptop")
        self.assertNotIn("1.2.3.4", a)          # only a code, never the address
        counter.page(a, True, 0)
        counter.page(a, False, 1.0)
        counter.page(b, True, 0)
        counter.shown("notice:n1", a)
        counter.shown("notice:n1", a)
        counter.shown("sponsor:s1", None)       # the TV: no visitor
        day = next(iter(counter.days().values()))
        self.assertEqual((day["visitors"], day["opens"], day["minutes"]), (2, 2, 1.0))
        self.assertEqual(day["shown"]["notice:n1"], {"shown": 2, "people": 1})
        self.assertEqual(day["shown"]["sponsor:s1"], {"shown": 1, "people": 0})
        with mock.patch.object(self.analytics, "EVENTS_PER_VISITOR", 3):
            c = counter.visitor("7.7.7.7", "script")
            for _ in range(10):
                counter.page(c, True, 0)        # one visitor can't run the numbers up
        self.assertEqual(next(iter(counter.days().values()))["opens"], 2 + 3)
        counter.flush(force=True)
        self.assertTrue((config.DATA_DIR / "reach-unit.json").exists())
        (config.DATA_DIR / "reach-unit.json").unlink()

    def test_notice_pages_are_tagged(self):
        html = "".join(inner for _title, inner in screen._notice_pages())
        self.assertIn('data-count="notice:n1"', html)

    def test_public_website_and_tv_are_counted(self):
        web = self.public.app.test_client()
        env = {"REMOTE_ADDR": "127.0.0.1"}
        with mock.patch.object(scores, "live_board", return_value={"mode": "today", "games": [], "checked": "1 pm"}):
            data = web.get("/board?open=1", headers={"X-Forwarded-For": "9.9.9.9"}, environ_base=env).get_json()
            web.get("/board", headers={"X-Forwarded-For": "9.9.9.9"}, environ_base=env)
            web.get("/board?open=1", headers={"X-Forwarded-For": "8.8.8.8"}, environ_base=env)
        self.assertEqual(data["sponsors"][0]["id"], "s1")
        for item in ("notice:n1", "sponsor:s1", "notice:made-up"):
            web.post("/seen", json={"item": item}, headers={"X-Forwarded-For": "9.9.9.9"}, environ_base=env)
        config.save(public_sponsors=False)
        web.post("/seen", json={"item": "sponsor:s1"}, headers={"X-Forwarded-For": "8.8.8.8"}, environ_base=env)
        day = next(iter(self.public.REACH.days().values()))
        self.assertEqual((day["visitors"], day["opens"]), (2, 2))
        self.assertEqual(day["minutes"], config.get("refresh_seconds") / 60)
        self.assertEqual(set(day["shown"]), {"notice:n1", "sponsor:s1"})   # nothing made up
        self.assertEqual(day["shown"]["sponsor:s1"]["shown"], 1)           # not once switched off

        tv = server.app.test_client()
        tv.post("/seen", json={"item": "sponsor:s1", "tv": True})
        tv.post("/seen", json={"item": "sponsor:s1", "tv": False})      # a phone on :8080 isn't the TV
        self.assertEqual(next(iter(server.TV_REACH.days().values()))["shown"]["sponsor:s1"]["shown"], 1)

        # The setup page's Reach section and the download (logged in only).
        self.public.REACH.flush(force=True)
        self.assertEqual(tv.get("/setup/reach.csv").status_code, 302)
        tv.post("/setup/pin", data={"pin": "2468", "again": "2468"})
        page = tv.get("/setup").get_data(as_text=True)
        self.assertIn('id="reach"', page)
        self.assertIn("<td>Player sponsor: Alex Example</td>", page)
        self.assertIn("<th>Notice</th>", page)
        csv_text = tv.get("/setup/reach.csv").get_data(as_text=True)
        self.assertIn("Sponsor: Big Bank - shown on TV", csv_text.splitlines()[0])
        self.assertEqual(csv_text.splitlines()[1].split(",")[1:4], ["2", "2", str(round(config.get("refresh_seconds") / 3600, 2))])


PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 64


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.client = server.app.test_client()
        self.addCleanup(lambda: config.SETTINGS_FILE.unlink(missing_ok=True))

    def token(self):
        page = self.client.get("/setup").get_data(as_text=True)
        return re.search(r'name="csrf" value="([^"]+)"', page).group(1)

    def test_first_pin_then_setup(self):
        self.assertIn("Choose a setup PIN", self.client.get("/setup").get_data(as_text=True))
        self.client.post("/setup/pin", data={"pin": "12", "again": "12"})
        self.assertIn("4 to 8 digits", self.client.get("/setup").get_data(as_text=True))
        self.client.post("/setup/pin", data={"pin": "2468", "again": "2468"})
        self.assertIn("Link to your club", self.client.get("/setup").get_data(as_text=True))
        # A second visitor needs the PIN.
        other = server.app.test_client()
        self.assertIn("Enter the setup PIN", other.get("/setup").get_data(as_text=True))
        with mock.patch.object(server.time, "sleep"):
            other.post("/setup/login", data={"pin": "0000"})
        self.assertIn("isn&#x27;t right", other.get("/setup").get_data(as_text=True))
        other.post("/setup/login", data={"pin": "2468"})
        self.assertIn("Link to your club", other.get("/setup").get_data(as_text=True))
        # Changing settings without the form's token is refused.
        self.client.post("/setup/look", data={"title": "Hacked"})
        self.assertNotEqual(config.get("title"), "Hacked")

    def test_too_many_wrong_pins_lock_the_setup_page(self):
        self.addCleanup(server._wrong.update, count=0, locked_until=0.0)
        self.client.post("/setup/pin", data={"pin": "2468", "again": "2468"})
        guesser = server.app.test_client()
        with mock.patch.object(server.time, "sleep"):
            for guess in range(server.MAX_WRONG):
                guesser.post("/setup/login", data={"pin": f"{guess:04d}"})
            self.assertIn("Too many wrong PINs", guesser.get("/setup").get_data(as_text=True))
            # Even the right PIN waits until the lock ends.
            guesser.post("/setup/login", data={"pin": "2468"})
            self.assertIn("Too many wrong PINs", guesser.get("/setup").get_data(as_text=True))
            self.assertNotIn("Link to your club", guesser.get("/setup").get_data(as_text=True))
            # After the lock: in again, and the count starts over.
            server._wrong["locked_until"] = 0.0
            guesser.post("/setup/login", data={"pin": "2468"})
            self.assertIn("Link to your club", guesser.get("/setup").get_data(as_text=True))
            self.assertEqual(server._wrong["count"], 0)

    def test_club_look_and_sponsors(self):
        self.client.post("/setup/pin", data={"pin": "2468", "again": "2468"})
        found = {"club_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee", "club_name": "Riverside Cricket Club",
                 "team_prefix": "Riverside", "short_name": "Riverside", "logo_url": "", "season": "Summer", "teams": 8}
        with mock.patch.object(scores, "discover_club", return_value=found) as discover:
            self.client.post("/setup/club/find", data={
                "csrf": self.token(), "link": "https://play.cricket.com.au/club/riverside/" + found["club_id"]})
        discover.assert_called_once_with(found["club_id"])
        # A link without the club's ID explains what's missing.
        with mock.patch.object(scores, "discover_club") as never:
            self.client.post("/setup/club/find", data={
                "csrf": self.token(), "link": "https://play.cricket.com.au/club/riverside-cricket-club"})
        never.assert_not_called()
        self.assertIn("doesn&#x27;t include the club&#x27;s ID", self.client.get("/setup").get_data(as_text=True))
        with mock.patch.object(scores, "discover_club", return_value=found):
            self.client.post("/setup/club/find", data={"csrf": self.token(), "link": found["club_id"]})
        self.assertIn("Is this your club?", self.client.get("/setup").get_data(as_text=True))
        self.client.post("/setup/club/save", data={"csrf": self.token(), "club_id": found["club_id"],
                                                   "club_name": "Riverside Cricket Club", "short_name": "Rivers",
                                                   "team_prefix": "Riverside"})
        self.assertEqual((config.get("club_id"), config.get("short_name")), (found["club_id"], "Rivers"))

        self.client.post("/setup/look", data={"csrf": self.token(), "title": "Game Day", "preset": "Black and red",
                                              "title_note": "* Work in progress, not all stats accurate"})
        self.assertEqual((config.get("title"), config.get("accent")), ("Game Day", "#e03131"))
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn("GAME DAY", page)
        self.assertIn('<span class="title-note">* Work in progress, not all stats accurate</span>', page)
        self.assertIn("--accent: #e03131", page)

        from io import BytesIO
        self.client.post("/setup/sponsors/add", data={"csrf": self.token(), "name": "Local Bakery",
                                                      "image": (BytesIO(PNG), "bakery.png")},
                         content_type="multipart/form-data")
        self.client.post("/setup/sponsors/add", data={"csrf": self.token(), "image": (BytesIO(b"not an image"), "x.png")},
                         content_type="multipart/form-data")
        sponsors = config.get("sponsors")
        self.assertEqual([s["name"] for s in sponsors], ["Local Bakery"])
        self.assertEqual(self.client.get(f"/media/sponsors/{sponsors[0]['file']}").data, PNG)
        with mock.patch.object(scores, "live_board", return_value={"error": "x", "checked": "1:00 pm"}):
            data = self.client.get("/board").get_json()
        self.assertIn("Local Bakery", data["sponsors"][0]["html"])
        self.assertIn(f"/media/sponsors/{sponsors[0]['file']}", data["sponsors"][0]["html"])
        self.assertEqual(data["version"], config.version())

        # A slide made from a sponsor's website: checked and edited before it's added.
        found = {"name": "Westside Bakery", "tagline": "Fresh bread daily", "colour": "#c92a2a",
                 "web": "westsidebakery.example", "logo_url": "https://westsidebakery.example/logo.png",
                 "logo_options": ["https://westsidebakery.example/logo.png"]}
        with mock.patch.object(sponsor_cards, "from_website", return_value=found):
            self.client.post("/setup/sponsors/find", data={"csrf": self.token(), "website": "westsidebakery.example"})
        self.assertIn("Check the slide", self.client.get("/setup").get_data(as_text=True))
        with mock.patch.object(sponsor_cards, "download_logo", return_value=(PNG, "png")):
            self.client.post("/setup/sponsors/save-card", data={
                "csrf": self.token(), "name": "Westside Bakery", "tagline": "Hot pies on game day",
                "colour": "#c92a2a", "logo": "https://westsidebakery.example/logo.png"})
        card = config.get("sponsors")[1]
        self.assertEqual((card["kind"], card["tagline"], card["web"]), ("card", "Hot pies on game day", "westsidebakery.example"))
        self.assertEqual(self.client.get(f"/media/sponsors/{card['file']}").data, PNG)
        with mock.patch.object(scores, "live_board", return_value={"error": "x", "checked": "1:00 pm"}):
            html = self.client.get("/board").get_json()["sponsors"][1]["html"]
        self.assertIn('class="sponsor-card" style="background:#c92a2a;color:#ffffff"', html)
        self.assertIn("Hot pies on game day", html)
        self.assertIn("westsidebakery.example", html)

        # Edit it later: the whole description, and read the website again.
        page = self.client.get(f"/setup?sponsor={card['id']}").get_data(as_text=True)
        self.assertIn("Edit Westside Bakery", page)
        self.client.post("/setup/sponsors/edit", data={
            "csrf": self.token(), "id": card["id"], "name": "Westside Bakery & Cafe",
            "tagline": "Hot pies on game day. Fresh bread every morning, cakes for every celebration.",
            "colour": "#123456"})
        card = config.get("sponsors")[1]
        self.assertEqual((card["name"], card["colour"], card["show_name"]), ("Westside Bakery & Cafe", "#123456", False))
        self.assertIn("cakes for every celebration", card["tagline"])
        with mock.patch.object(sponsor_cards, "from_website", return_value=dict(found, tagline="The full story " * 10)):
            response = self.client.post("/setup/sponsors/reread", data={"csrf": self.token(), "id": card["id"]})
        self.assertIn(f"sponsor={card['id']}", response.headers["Location"])
        self.assertTrue(config.get("sponsors")[1]["tagline"].startswith("The full story"))
        with mock.patch.object(sponsor_cards, "from_website", return_value=dict(found, tagline="Everything, in full.")):
            self.client.post("/setup/sponsors/reread-all", data={"csrf": self.token()})
        self.assertEqual(config.get("sponsors")[1]["tagline"], "Everything, in full.")
        self.assertEqual(config.get("sponsors")[1]["name"], "Westside Bakery & Cafe")  # names kept

        for sponsor in config.get("sponsors"):
            self.client.post("/setup/sponsors/remove", data={"csrf": self.token(), "id": sponsor["id"]})
        self.assertEqual(config.get("sponsors"), [])

    def test_new_box_asks_to_be_set_up(self):
        config.save(club_id="")
        data = self.client.get("/board").get_json()
        self.assertIn("Let&#x27;s get set up", data["html"].replace("'", "&#x27;"))
        self.assertIn("/setup", data["html"])
        with mock.patch("system.hotspot", return_value={"ssid": "ATG-Setup", "password": "scoreboard",
                                                        "address": "10.42.0.1"}):
            data = self.client.get("/board").get_json()
        self.assertIn("Connect me to Wi-Fi", data["html"])
        self.assertIn("http://10.42.0.1:8080/setup", data["html"])


HOME_PAGE = b"""<html><head><title>Home | Westside Bakery</title>
<meta name="description" content="Fresh bread, pies and cakes baked every morning in Westside.">
<meta name="theme-color" content="#fc0">
<link rel="icon" sizes="16x16" href="/tiny.ico"><link rel="apple-touch-icon" href="/touch.png">
<meta property="og:image" content="https://cdn.example/banner.jpg?width=1200"></head>
<body><a class="site-logo" href="/"><img src="/img/brand.png?width=80"></a></body></html>"""


PACK = {"source": "Club archive", "published": "2026-11-22T10:00", "css": ".extra-grid[data-screen=leaders] th.num { width: 150px; }",
        "pages": [{"title": "Career leaders · Seniors", "html": "<section class='panel'><h2>Career runs</h2></section>",
                   "columns": 3, "screen": "leaders"}]}


class ExtraPagesTests(unittest.TestCase):
    def setUp(self):
        self.client = server.app.test_client()
        self.addCleanup(lambda: config.SETTINGS_FILE.unlink(missing_ok=True))
        self.addCleanup(extra_pages.clear)

    def send(self, pack, key):
        with mock.patch.object(server.time, "sleep"):
            return self.client.post("/api/pages", json=pack, headers={"Authorization": f"Bearer {key}"})

    def test_pages_from_another_program(self):
        # No key made yet: nothing is accepted.
        self.assertEqual(self.send(PACK, "").status_code, 401)
        config.save(extra_key="k" * 32)
        self.assertEqual(self.send(PACK, "wrong").status_code, 401)
        bad = {"pages": [{"title": "x", "html": "<img src=x onerror=alert(1)>"}]}
        self.assertEqual(self.send(bad, "k" * 32).status_code, 400)
        self.assertEqual(self.send({"pages": [{"title": "x", "html": "<script>1</script>"}]}, "k" * 32).status_code, 400)
        response = self.send(PACK, "k" * 32)
        self.assertEqual(response.get_json(), {"ok": True, "pages": 1, "pools": True})

        result = run_board([LAST_WEEK, NEXT_WEEK], today=date(2026, 11, 18))
        result["leaders"] = {"season": "Summer", "runs": [("Dana Hitter", 160, "66")], "wickets": [], "catches": []}
        html = screen.render_board(result)
        self.assertEqual(re.findall(r'data-title="([^"]+)"', html),
                         ["Latest results · Saturday 14 November", "Season leaders · Summer",
                          "Career leaders · Seniors", "Coming up · Saturday 28 November"])
        self.assertIn('<div class="extra-grid cols-3" data-screen="leaders"><section', html)
        self.assertIn("<style>.extra-grid[data-screen=leaders] th.num", html)
        # Turned off on the setup page: gone from the rotation.
        config.save(show_extra=False)
        self.assertNotIn("Career leaders", screen.render_board(result))
        config.save(show_extra=True)
        with mock.patch.object(server.time, "sleep"):
            self.client.delete("/api/pages", headers={"Authorization": "Bearer " + "k" * 32})
        self.assertIsNone(extra_pages.load())

    def test_spread_pages_are_mixed_in(self):
        self.assertEqual(screen._spread(list("ABCDEF"), ["1", "2"]), list("ABC1DE2F"))
        self.assertEqual(screen._spread(list("AB"), ["1", "2", "3"]), ["A", "1", "B", "2", "3"])
        self.assertEqual(screen._spread([], ["1"]), ["1"])
        # Profiles and notices are woven together, not one bunch then the other.
        self.assertEqual(screen._mix(["P1", "P2", "P3"], ["n1", "n2", "n3"]), ["P1", "n1", "P2", "n2", "P3", "n3"])
        self.assertEqual(screen._mix(["P1", "P2"], ["n1", "n2", "n3", "n4"]), ["n1", "P1", "n2", "n3", "P2", "n4"])
        self.assertEqual(screen._mix([], ["n1"]), ["n1"])
        config.save(extra_key="k" * 32)
        pack = {"pages": [{"title": "Career leaders", "html": "<p>a</p>"}, {"title": "Records", "html": "<p>b</p>"}]
                + [{"title": f"Profile {n}", "html": f"<p>{n}</p>", "spread": True} for n in (1, 2)]}
        self.assertEqual(self.send(pack, "k" * 32).status_code, 200)
        result = run_board([LAST_WEEK, NEXT_WEEK], today=date(2026, 11, 18))
        result["leaders"] = {"season": "Summer", "runs": [("Dana Hitter", 160, "66")], "wickets": [], "catches": []}
        titles = re.findall(r'data-title="([^"]+)"', screen.render_board(result))
        self.assertEqual(titles, ["Latest results · Saturday 14 November", "Season leaders · Summer", "Profile 1",
                                  "Career leaders", "Records", "Profile 2", "Coming up · Saturday 28 November"])

    def test_a_pool_takes_turns_in_its_slots(self):
        config.save(extra_key="k" * 32)
        pack = {"pools": {"profiles": 2},
                "pages": [{"title": "Career leaders", "html": "<p>a</p>"}]
                + [{"title": f"Player profile · P{n}", "html": f"<p>p{n}</p>", "pool": "profiles"} for n in range(40)]}
        response = self.send(pack, "k" * 32)
        self.assertEqual(response.status_code, 200)
        self.assertIs(response.get_json()["pools"], True)    # the archive knows this box takes pools
        result = run_board([LAST_WEEK, NEXT_WEEK], today=date(2026, 11, 18))
        html = screen.render_board(result)
        # Two slots in the rotation; all 40 pages kept aside for them to take in turn.
        self.assertEqual(html.count('class="pool-slot"'), 2)
        self.assertEqual(html.count('<template data-pool="profiles"'), 40)
        self.assertEqual(len(re.findall(r'<div class="live-page[^"]*" data-title=', html)), 5)
        self.assertNotIn("<p>p7</p></div></div>", html.split("<template")[0])
        # Pools have their own (bigger) limit; the 30-page limit is for the rest.
        self.assertEqual(self.send(dict(pack, pages=pack["pages"] * 7), "k" * 32).status_code, 400)
        bad = dict(pack, pages=[{"title": "x", "html": "<p>x</p>", "pool": "Bad Name!"}])
        self.assertEqual(self.send(bad, "k" * 32).status_code, 400)

    def test_setup_makes_a_key(self):
        self.client.post("/setup/pin", data={"pin": "2468", "again": "2468"})
        page = self.client.get("/setup").get_data(as_text=True)
        token = re.search(r'name="csrf" value="([^"]+)"', page).group(1)
        self.assertIn("No key yet", page)
        self.client.post("/setup/extra", data={"csrf": token, "action": "new-key"})
        key = config.get("extra_key")
        self.assertGreater(len(key), 20)
        self.assertIn(key, self.client.get("/setup").get_data(as_text=True))


sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "deploy" / "pi"))
import cec_remote  # noqa: E402


class RemoteTests(unittest.TestCase):
    def test_tv_remote_buttons(self):
        monitor = [
            "Received from TV to Playback Device 1 (0 to 4): USER_CONTROL_PRESSED (0x44):",
            "	ui-cmd: right (0x04)",
            "Received from TV to Playback Device 1 (0 to 4): USER_CONTROL_RELEASED (0x45)",
            "Received from TV to Playback Device 1 (0 to 4): USER_CONTROL_PRESSED (0x44):",
            "	ui-cmd: select (0x00)",
            "Received from TV to Playback Device 1 (0 to 4): USER_CONTROL_PRESSED (0x44):",
            "	ui-cmd: rewind (0x48)",
            "Received from TV to Playback Device 1 (0 to 4): USER_CONTROL_PRESSED (0x44):",
            "	ui-cmd: number-5 (0x25)",   # not used
            "Received from TV to all (0 to 15): STANDBY (0x36)",
        ]
        self.assertEqual(list(cec_remote.presses(monitor)), ["next", "pause", "previous"])

    def test_presses_reach_the_box_screen_only(self):
        client = server.app.test_client()
        start = client.get("/remote?after=-1").get_json()
        self.assertEqual(start["actions"], [])
        self.assertEqual(client.post("/api/remote", json={"action": "next"}).status_code, 200)
        self.assertEqual(client.post("/api/remote", json={"action": "pause"}).status_code, 200)
        self.assertEqual(client.post("/api/remote", json={"action": "explode"}).status_code, 400)
        # Only the box itself may press buttons (not phones on the Wi-Fi).
        outside = client.post("/api/remote", json={"action": "next"}, environ_base={"REMOTE_ADDR": "192.168.1.50"})
        self.assertEqual(outside.status_code, 403)
        pressed = client.get(f"/remote?after={start['last']}").get_json()
        self.assertEqual(pressed["actions"], ["next", "pause"])
        self.assertEqual(client.get(f"/remote?after={pressed['last']}").get_json()["actions"], [])
        page = screen.render_page()
        self.assertIn('id="paused" hidden', page)
        self.assertIn("/remote?after=", page)


class SponsorCardTests(unittest.TestCase):
    def test_reading_a_sponsors_home_page(self):
        with mock.patch.object(sponsor_cards, "_get", return_value=("https://westside.example/", HOME_PAGE, "text/html")):
            found = sponsor_cards.from_website("westside.example")
        self.assertEqual(found["name"], "Westside Bakery")
        self.assertEqual(found["tagline"], "Fresh bread, pies and cakes baked every morning in Westside.")
        self.assertEqual(found["colour"], "#ffcc00")
        self.assertEqual(found["web"], "westside.example")
        # The image inside the "logo" link first; big icons only (no 16px favicon).
        self.assertEqual(found["logo_options"], ["https://westside.example/img/brand.png?width=80",
                                                 "https://cdn.example/banner.jpg?width=1200",
                                                 "https://westside.example/touch.png"])

    def test_bot_check_pages_and_private_addresses(self):
        page = b"<html><head><title>Just a moment...</title></head></html>"
        with mock.patch.object(sponsor_cards, "_get", return_value=("https://shy.example/", page, "text/html")):
            with self.assertRaises(ValueError):
                sponsor_cards.from_website("shy.example")
        for address in ("http://127.0.0.1/", "http://192.168.1.1/", "ftp://example.org/"):
            with self.assertRaises(ValueError):
                sponsor_cards._check_public(address)

    def test_full_descriptions(self):
        long = "Fresh bread every morning. " * 12
        self.assertEqual(sponsor_cards.clip_tagline("  Pies,   cakes and bread.  "), "Pies, cakes and bread.")
        clipped = sponsor_cards.clip_tagline(long)
        self.assertLessEqual(len(clipped), sponsor_cards.TAGLINE_LIMIT)
        self.assertTrue(clipped.endswith("morning."))  # stops at a full sentence
        html = sponsor_cards.card_html({"kind": "card", "name": "A", "tagline": "x" * 200}, "")
        self.assertIn('class="sc-tag sc-tag-long"', html)
        self.assertIn('class="sc-tag"', sponsor_cards.card_html({"kind": "card", "name": "A", "tagline": "Short"}, ""))

    def test_text_colour_suits_the_background(self):
        self.assertIn("color:#111111", sponsor_cards.card_html({"kind": "card", "name": "A", "colour": "#ffec0f"}, ""))
        self.assertIn("color:#ffffff", sponsor_cards.card_html({"kind": "card", "name": "A", "colour": "#0b1424"}, ""))
        with_logo = {"kind": "card", "name": "Westside", "colour": "#ffffff", "file": "x.png"}
        self.assertNotIn("sc-name", sponsor_cards.card_html(dict(with_logo, show_name=False), "/x.png"))
        self.assertIn("sc-name", sponsor_cards.card_html(dict(with_logo, show_name=True), "/x.png"))
        self.assertEqual(sponsor_cards.image_type(b"<svg xmlns='http://www.w3.org/2000/svg'></svg>"), "svg")


class QRTests(unittest.TestCase):
    def test_codes_on_the_setup_screens(self):
        self.assertEqual(qr.wifi_text("Club;Wi-Fi", 'pa:ss"word'), 'WIFI:T:WPA;S:Club\;Wi-Fi;P:pa\:ss\\"word;;')
        self.assertIn("<path d=\"M", qr.svg("http://10.42.0.1:8080/setup"))
        hotspot = screen.render_board({"hotspot": {"ssid": "ATG-Setup", "password": "scoreboard", "address": "10.42.0.1"}})
        self.assertEqual(hotspot.count('<svg class="qr"'), 2)
        self.assertIn("1 · Join the Wi-Fi", hotspot)
        self.assertNotIn("WIFI:", hotspot)  # the code itself, not the text, is on screen
        new_box = screen.render_board({"mode": "setup", "addresses": ["aroundthegrounds.local", "192.168.20.118"]})
        self.assertEqual(new_box.count('<svg class="qr"'), 1)
        with mock.patch.dict(sys.modules, {"qrcode": None}):  # without the QR package: words only
            self.assertEqual(qr.svg("x"), "")
            self.assertNotIn("<svg", screen.render_board({"mode": "setup", "addresses": ["192.168.20.118"]}))


sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import prepare_club_card  # noqa: E402

FOUND = {"club_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee", "club_name": "Riverside Cricket Club",
         "team_prefix": "Riverside", "short_name": "Rivers", "logo_url": "https://example.org/logo.png",
         "season": "Summer 2026/27", "teams": 9}


class ClubCardTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.addCleanup(lambda: config.SETTINGS_FILE.unlink(missing_ok=True))

    def test_preparing_a_card_and_the_box_becoming_the_club(self):
        card = Path(self.folder.name) / "bootfs"
        card.mkdir()
        (card / "config.txt").write_text("# the Pi's settings")
        argv = ["prepare_club_card.py", "--card", str(card), "--club", FOUND["club_id"], "--pin", "482913",
                "--sheet-folder", self.folder.name]
        with mock.patch.object(sys, "argv", argv), mock.patch.object(scores, "discover_club", return_value=FOUND),              mock.patch("builtins.print"):
            prepare_club_card.main()
        written = json.loads((card / "aroundthegrounds.json").read_text())
        self.assertEqual(written["club"]["club_name"], "Riverside Cricket Club")
        self.assertNotIn("wifi", written)  # the club joins its own Wi-Fi with the QR codes
        self.assertNotIn("482913", json.dumps(written))  # only the PIN's hash goes on the card
        sheet = next(Path(self.folder.name).glob("Around the Grounds welcome - *.html")).read_text(encoding="utf-8")
        self.assertIn("482913", sheet)
        self.assertIn("Connect me to Wi-Fi", sheet)

        # First start-up: the box becomes the club, logo fetched once the internet is there.
        with mock.patch.object(provisioning, "threading"):
            provisioning.start(paths=[card / "aroundthegrounds.json"])
        self.assertEqual((config.get("club_id"), config.get("short_name")), (FOUND["club_id"], "Rivers"))
        self.assertEqual(config.get("logo_pending"), FOUND["logo_url"])
        from werkzeug.security import check_password_hash
        self.assertTrue(check_password_hash(config.get("pin_hash"), "482913"))
        with mock.patch.object(provisioning.requests, "get", side_effect=provisioning.requests.ConnectionError):
            self.assertFalse(provisioning.fetch_pending_logo())  # no internet yet: try again later
        response = mock.Mock(content=PNG, raise_for_status=lambda: None)
        with mock.patch.object(provisioning.requests, "get", return_value=response):
            self.assertTrue(provisioning.fetch_pending_logo())
        self.assertEqual((config.DATA_DIR / config.get("logo")).read_bytes(), PNG)
        # Changes made later on the setup page aren't undone by the next start-up.
        config.save(short_name="River Rats")
        self.assertFalse(provisioning.apply(provisioning.find([card / "aroundthegrounds.json"])))
        self.assertEqual(config.get("short_name"), "River Rats")

    def test_not_a_card(self):
        with self.assertRaises(SystemExit):
            prepare_club_card.card_folder(self.folder.name)


class NoticeTests(unittest.TestCase):
    def setUp(self):
        self.client = server.app.test_client()
        self.addCleanup(lambda: config.SETTINGS_FILE.unlink(missing_ok=True))
        self.client.post("/setup/pin", data={"pin": "2468", "again": "2468"})

    def token(self):
        return re.search(r'name="csrf" value="([^"]+)"', self.client.get("/setup").get_data(as_text=True)).group(1)

    def test_notices_come_and_go(self):
        self.client.post("/setup/notices/add", data={"csrf": self.token(), "heading": "Presentation night",
                                                    "text": "Saturday 14 March, 7pm in the clubrooms.\nAll welcome!",
                                                    "until": "2026-03-14"})
        self.client.post("/setup/notices/add", data={"csrf": self.token(), "text": "Training Tuesday 5:30"})
        self.assertIn("Presentation night", self.client.get("/setup").get_data(as_text=True))
        with mock.patch.object(scores, "_now", return_value=scores._local("2026-03-10T09:00:00+11:00")):
            pages = screen._notice_pages()
        self.assertEqual(len(pages), 2)
        self.assertIn('<h2 class="notice-heading">Presentation night</h2>', pages[0][1])
        self.assertIn("<p>All welcome!</p>", pages[0][1])
        with mock.patch.object(scores, "_now", return_value=scores._local("2026-03-15T09:00:00+11:00")):
            self.assertEqual(len(screen._notice_pages()), 1)  # the day after its end date: gone
            page = self.client.get("/setup").get_data(as_text=True)
        self.assertIn("finished, no longer shown", page)
        # Mixed in with the other pages.
        result = run_board([LAST_WEEK, NEXT_WEEK], today=date(2026, 11, 18))
        with mock.patch.object(scores, "_now", return_value=scores._local("2026-03-10T09:00:00+11:00")):
            titles = re.findall(r'data-title="([^"]+)"', screen.render_board(result))
        self.assertEqual(titles.count("Club notice"), 2)
        self.assertNotEqual(titles[0], "Club notice")
        first = config.get("notices")[0]["id"]
        self.client.post("/setup/notices/remove", data={"csrf": self.token(), "id": first})
        self.assertEqual(len(config.get("notices")), 1)


MILESTONE_CARD = {
    "status": "LIVE",
    "teams": [{"id": "r1", "players": [{"participantId": "p1", "name": "Dana Hitter"},
                                       {"participantId": "p2", "name": "Eli Thrower"}]},
              {"id": "o1", "players": [{"participantId": "q1", "name": "Visiting Batter"}]}],
    "innings": [
        {"inningsNumber": 1, "battingTeamId": "r1", "runsScored": 180, "numberOfWicketsFallen": 4,
         "batting": [{"participantId": "p1", "playerShortName": "D Hitter", "runsScored": 104, "ballsFaced": 88,
                      "dismissalType": "Not Out"},
                     {"participantId": "p2", "playerShortName": "E Thrower", "runsScored": 12, "ballsFaced": 20,
                      "dismissalType": "Bowled"}],
         "bowling": [{"participantId": "q1", "playerShortName": "V Batter", "wicketsTaken": 6, "runsConceded": 20,
                      "oversBowled": 8}]},
        {"inningsNumber": 2, "battingTeamId": "o1", "runsScored": 60, "numberOfWicketsFallen": 7,
         "batting": [{"participantId": "q1", "playerShortName": "V Batter", "runsScored": 55, "ballsFaced": 40}],
         "bowling": [{"participantId": "p2", "playerShortName": "E Thrower", "wicketsTaken": 5, "runsConceded": 18,
                      "oversBowled": 6.3, "hatTricks": 1}]},
    ],
}


class PopupTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lambda: config.SETTINGS_FILE.unlink(missing_ok=True))
        self.addCleanup(lambda: (config.DATA_DIR / "popups.json").unlink(missing_ok=True))

    def test_our_milestones_only(self):
        events = scores.milestones(LIVE, MILESTONE_CARD, {"r1"}, {})
        self.assertEqual([(e["big"], e["name"], e["detail"]) for e in events], [
            ("100", "Dana Hitter", "104* off 88 balls"),
            ("5 wickets", "Eli Thrower", "5/18 off 6.3 overs"),
            ("Hat-trick!", "Eli Thrower", "5/18 off 6.3 overs")])
        # The other side's 55 and six wickets aren't ours.
        self.assertEqual(events[0]["game"], "U13 Mixed v Visitors U13")
        self.assertIn('<p class="popup-big">100<span class="popup-what">runs</span></p>', screen.popup_html(events[0]))

    def test_each_pops_up_once_and_not_when_old(self):
        events = scores.milestones(LIVE, MILESTONE_CARD, {"r1"}, {})
        self.assertEqual(len(popups.fresh(events, now=1000)), 3)
        self.assertEqual(len(popups.fresh(events, now=1000 + 60)), 3)  # still offered: the screen shows each once
        self.assertEqual(popups.fresh(events, now=1000 + popups.POPUP_MINUTES * 60 + 1), [])
        # A new milestone later in the day is offered on its own.
        later = dict(events[0], id="match:p1:1:runs150", big="150")
        self.assertEqual([e["big"] for e in popups.fresh(events + [later], now=5000)], ["150"])

    def test_board_sends_them(self):
        client = server.app.test_client()
        event = scores.milestones(LIVE, MILESTONE_CARD, {"r1"}, {})[0]
        with mock.patch.object(scores, "live_board", return_value={"mode": "today", "games": [], "events": [event],
                                                                   "checked": "3:00 pm"}):
            data = client.get("/board").get_json()
            self.assertEqual([p["id"] for p in data["popups"]], [event["id"]])
            config.save(show_popups=False)
            self.assertEqual(client.get("/board").get_json()["popups"], [])


class CheckinTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lambda: config.SETTINGS_FILE.unlink(missing_ok=True))

    def test_box_checks_in(self):
        config.save(short_name="River Rats", club_name="Riverside Cricket Club")
        name = checkin.box_name()
        self.assertRegex(name, r"^river-rats-[0-9a-f]{6}$")
        self.assertEqual(checkin.box_name(), name)  # the same box every time
        with mock.patch.object(checkin, "URL", ""), mock.patch.object(checkin.requests, "post") as post:
            self.assertFalse(checkin.check_in())  # no address set: nothing sent
        post.assert_not_called()
        with mock.patch.object(checkin, "URL", "https://hc-ping.example/key/{box}?create=1"),              mock.patch.object(checkin.requests, "post", return_value=mock.Mock(status_code=200)) as post:
            self.assertTrue(checkin.check_in())
        url = post.call_args[0][0]
        sent = json.loads(post.call_args[1]["data"])
        self.assertEqual(url, f"https://hc-ping.example/key/{name}?create=1")
        self.assertEqual(sent["club"], "Riverside Cricket Club")
        self.assertEqual(set(sent), {"box", "club", "version", "uptime_hours", "scores"})

    def test_scores_status_reported(self):
        client = server.app.test_client()
        with mock.patch.object(scores, "live_board", return_value={"error": "Couldn't reach PlayCricket", "checked": ""}):
            client.get("/board")
        self.assertEqual(checkin.last_scores["status"], "error: Couldn't reach PlayCricket")


class SettingsTests(unittest.TestCase):
    def test_lists_are_copies(self):
        self.addCleanup(lambda: config.SETTINGS_FILE.unlink(missing_ok=True))
        config.get("notices").append({"id": "x"})  # changing what was handed out...
        self.assertEqual(config.get("notices"), [])  # ...doesn't change the settings
        self.assertEqual(config.DEFAULTS["notices"], [])


class NoticeLinkTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lambda: config.SETTINGS_FILE.unlink(missing_ok=True))

    def pages(self):
        with mock.patch.object(scores, "_now", return_value=scores._local("2026-11-24T09:00:00+11:00")):
            return screen._notice_pages()

    def test_web_addresses(self):
        self.assertEqual(screen.notice_link("Tickets at https://club.example/tickets."), "https://club.example/tickets")
        self.assertEqual(screen.notice_link("Book: www.club.example/trivia!"), "https://www.club.example/trivia")
        self.assertEqual(screen.notice_link("Training Tuesday 5:30"), "")
        text = "Saturday 14 March, 7pm.\nTickets: www.club.example/tickets"
        config.save(notices=[{"id": "q", "heading": "Night", "text": text, "until": ""},
                             {"id": "t", "heading": "Night", "text": text, "until": "", "link": "text"},
                             {"id": "b", "heading": "Night", "text": text, "until": "", "link": "both"},
                             {"id": "n", "heading": "", "text": "Training Tuesday", "until": ""}])
        qr_page, text_page, both_page, plain = (inner for _title, inner in self.pages())
        # QR code (the default): the address isn't printed, "Tickets:" tidied to "Tickets", code underneath.
        self.assertNotIn("www.club.example", qr_page)
        self.assertIn("<p>Tickets</p>", qr_page)
        self.assertLess(qr_page.index("<p>Tickets</p>"), qr_page.index("Scan for more"))
        self.assertIn("www.club.example/tickets", text_page)
        self.assertNotIn("Scan for more", text_page)
        self.assertIn("www.club.example/tickets", both_page)
        self.assertIn("Scan for more", both_page)
        self.assertNotIn("Scan for more", plain)

    def test_editing_a_notice(self):
        client = server.app.test_client()
        client.post("/setup/pin", data={"pin": "2468", "again": "2468"})
        token = lambda: re.search(r'name="csrf" value="([^"]+)"', client.get("/setup").get_data(as_text=True)).group(1)
        from io import BytesIO
        client.post("/setup/notices/add", data={"csrf": token(), "heading": "Trivia", "text": "Friday 7pm",
                                               "picture": (BytesIO(PNG), "p.png")}, content_type="multipart/form-data")
        notice = config.get("notices")[0]
        page = client.get(f"/setup?notice={notice['id']}").get_data(as_text=True)
        self.assertIn("Edit notice", page)
        self.assertIn("Friday 7pm</textarea>", page)
        client.post("/setup/notices/edit", data={"csrf": token(), "id": notice["id"], "heading": "Trivia night",
                                                "text": "Friday 4 December, 7pm. www.club.example", "link": "both",
                                                "until": "2026-12-04", "remove_picture": "1"})
        edited = config.get("notices")[0]
        self.assertEqual((edited["id"], edited["heading"], edited["link"], edited["until"], edited["picture"]),
                         (notice["id"], "Trivia night", "both", "2026-12-04", ""))
        self.assertFalse((notice_images.folder() / notice["picture"]).exists())  # the old poster is gone
        client.post("/setup/notices/edit", data={"csrf": token(), "id": notice["id"], "text": "",
                                                "heading": "Trivia night"})
        self.assertIn("Friday 4 December", config.get("notices")[0]["text"])  # refused: nothing left to show


class PosterNoticeTests(unittest.TestCase):
    def setUp(self):
        self.client = server.app.test_client()
        self.addCleanup(lambda: config.SETTINGS_FILE.unlink(missing_ok=True))
        self.client.post("/setup/pin", data={"pin": "2468", "again": "2468"})

    def token(self):
        return re.search(r'name="csrf" value="([^"]+)"', self.client.get("/setup").get_data(as_text=True)).group(1)

    def add(self, data, name, **fields):
        from io import BytesIO
        return self.client.post("/setup/notices/add", data={"csrf": self.token(), "picture": (BytesIO(data), name), **fields},
                                content_type="multipart/form-data")

    def test_poster_notices(self):
        self.add(PNG, "poster.png")  # a poster on its own
        poster = config.get("notices")[0]
        self.assertEqual(self.client.get(f"/media/notices/{poster['picture']}").data, PNG)
        self.add(PNG, "trivia.png", heading="Trivia night", text="Friday 7pm")
        with mock.patch.object(scores, "_now", return_value=scores._local("2026-11-24T09:00:00+11:00")):
            pages = screen._notice_pages()
        self.assertIn('<div class="notice-poster-only"><img class="notice-poster"', pages[0][1])
        self.assertIn('class="notice-card with-poster"', pages[1][1])
        self.assertIn("Trivia night", pages[1][1])
        self.add(b"not a poster", "x.png")
        self.assertEqual(len(config.get("notices")), 2)  # refused
        self.client.post("/setup/notices/remove", data={"csrf": self.token(), "id": poster["id"]})
        self.assertFalse((notice_images.folder() / poster["picture"]).exists())  # the picture goes too

    def test_pdf_posters(self):
        pdf = b"%PDF-1.7 a club poster"

        def fake_pdftoppm(command, **kwargs):
            Path(command[-1] + ".png").write_bytes(PNG)  # the first page, as a picture

        with mock.patch.object(notice_images.shutil, "which", return_value="/usr/bin/pdftoppm"),              mock.patch.object(notice_images.subprocess, "run", side_effect=fake_pdftoppm):
            self.add(pdf, "presentation-night.pdf")
        picture = config.get("notices")[0]["picture"]
        self.assertTrue(picture.endswith(".png"))
        self.assertEqual((notice_images.folder() / picture).read_bytes(), PNG)
        with mock.patch.object(notice_images.shutil, "which", return_value=None):
            response = self.add(pdf, "poster.pdf")
        self.client.get(response.headers["Location"])
        self.assertEqual(len(config.get("notices")), 1)
        with mock.patch.object(notice_images.shutil, "which", return_value=None):
            with self.assertRaises(ValueError) as error:
                notice_images.save(pdf)
        self.assertIn("JPEG or PNG", str(error.exception))


class DiscoverTests(unittest.TestCase):
    def test_club_from_its_playcricket_link(self):
        club = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
        self.assertEqual(scores.club_id_from(f"https://play.cricket.com.au/club/riverside-cc/{club.upper()}"), club)
        self.assertEqual(scores.club_id_from("not a link"), "")
        mine = {"id": club, "name": "Riverside Cricket Club Inc", "logoUrl": "https://example.org/logo.png"}
        matches = {"matches": [{"teams": [
            {"id": "t1", "displayName": "Riverside Rams 1st XI", "owningOrganisation": mine},
            {"id": "t9", "displayName": "Elsewhere 1st XI", "owningOrganisation": {"id": "other"}}]},
            {"teams": [{"id": "t2", "displayName": "Riverside Rams U13", "owningOrganisation": mine}]},
            {"teams": [{"id": "t3", "displayName": "Riverside Rams 2nd XI", "owningOrganisation": mine}]}]}
        with mock.patch.object(pc, "fetch_organisation_seasons", return_value={"seasons": [{"id": "s", "name": "Summer"}]}), \
             mock.patch.object(pc, "fetch_organisation_teams", return_value={"teams": [
                 {"id": "t1", "grades": [{"id": "g1"}]}, {"id": "t2", "grades": [{"id": "g2"}]}]}), \
             mock.patch.object(pc, "fetch_grade_matches", return_value=matches):
            found = scores.discover_club(club)
        self.assertEqual((found["club_name"], found["team_prefix"], found["short_name"]),
                         ("Riverside Cricket Club Inc", "Riverside Rams", "Rams"))
        self.assertEqual(found["logo_url"], "https://example.org/logo.png")
        with self.assertRaises(ValueError):
            scores.discover_club("")


if __name__ == "__main__":
    unittest.main()
