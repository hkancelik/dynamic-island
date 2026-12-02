"""Maç takibi: ESPN yanıtlarından durum çıkarma (ağsız; tests/fixtures'daki kayıtlarla)."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import football  # noqa: E402

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def load(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return json.load(f)


class ScheduleTest(unittest.TestCase):
    def test_upcoming_match(self):
        ms = football.parse_schedule(load("espn_schedule_pre.json"), "364", "uefa.champions")
        m = ms[0]
        self.assertEqual(m["state"], "pre")
        self.assertEqual(m["home"]["name"], "Fenerbahce")
        self.assertEqual(m["away"]["short"], "LIV")
        self.assertEqual(m["us"], "away")
        self.assertEqual(m["leagueName"], "Şampiyonlar Ligi")
        self.assertGreater(m["date"], 1_700_000_000_000)
        self.assertIsNone(m["home"]["score"])
        self.assertEqual(m["result"], "")


class SummaryTest(unittest.TestCase):
    def setUp(self):
        self.match, self.goals, self.lineup = football.parse_summary(
            load("espn_summary_post.json"), "364", "uefa.champions")

    def test_final_score_and_result(self):
        self.assertEqual(self.match["state"], "post")
        self.assertEqual((self.match["home"]["score"], self.match["away"]["score"]), (3, 6))
        self.assertEqual(self.match["us"], "away")
        self.assertEqual(self.match["result"], "W")

    def test_goals_are_listed_in_order(self):
        self.assertEqual(self.goals[0]["min"], "22'")
        self.assertEqual(self.goals[0]["team"], "Liverpool")
        self.assertNotIn("Goal", self.goals[0]["text"])

    def test_lineup_has_formation_rows(self):
        ours = self.lineup["away"]
        self.assertTrue(ours["ours"])
        self.assertEqual(ours["formation"], "4-2-3-1")
        self.assertEqual([len(r) for r in ours["rows"]], [1, 4, 2, 3, 1])
        self.assertEqual(sum(len(r) for r in ours["rows"]), 11)

    def test_full_backs_are_on_the_flanks(self):
        defence = self.lineup["away"]["rows"][1]
        self.assertEqual(defence[0]["pos"], "LB")
        self.assertEqual(defence[-1]["pos"], "RB")

    def test_4231_separates_holding_and_attacking_midfielders(self):
        rows = self.lineup["away"]["rows"]
        self.assertEqual([p["pos"] for p in rows[2]], ["LM", "RM"])
        self.assertEqual([p["pos"] for p in rows[3]], ["AM-L", "AM", "AM-R"])
        self.assertEqual([p["pos"] for p in rows[4]], ["F"])

    def test_no_lineup_before_it_is_published(self):
        d = load("espn_summary_post.json")
        for r in d["rosters"]:
            r["roster"] = []
        self.assertIsNone(football.parse_lineup(d, "364"))


class StandingsTest(unittest.TestCase):
    def test_table_rows(self):
        (table,) = football.parse_standings(load("espn_standings.json"))
        self.assertEqual(table["rows"][0]["rank"], 1)
        self.assertGreater(table["rows"][0]["pts"], 0)
        self.assertEqual([r["rank"] for r in table["rows"]], sorted(r["rank"] for r in table["rows"]))
        r = table["rows"][0]
        self.assertEqual(r["w"] * 3 + r["d"], r["pts"])
        self.assertTrue(r["logo"].startswith("http"))

    def test_zones_are_translated_and_colours_normalised(self):
        (table,) = football.parse_standings({"standings": {"entries": [
            {"team": {"id": "1", "displayName": "A"}, "note": {"color": "##B5E7CE", "description": "Europa League"},
             "stats": [{"name": "rank", "displayValue": "5"}]},
            {"team": {"id": "2", "displayName": "B"}, "stats": [{"name": "rank", "displayValue": "6"}]}]}})
        self.assertEqual(table["rows"][0]["zone"], "#B5E7CE")
        self.assertIn(table["rows"][0]["zoneName"], ("Avrupa Ligi", "Europa League"))     # arayüz diline göre
        self.assertEqual(table["rows"][1]["zone"], "")

    def test_signed_goal_difference(self):
        d = {"standings": {"entries": [{"team": {"id": "1", "displayName": "A"}, "stats": [
            {"name": "rank", "displayValue": "1"}, {"name": "pointDifferential", "displayValue": "-4"}]}]}}
        (table,) = football.parse_standings(d)
        self.assertEqual(table["rows"][0]["gd"], -4)


class SearchTest(unittest.TestCase):
    def test_only_top_flight_senior_teams_are_listed(self):
        items = [{"id": "1", "displayName": "Manchester United", "league": "eng.1"},
                 {"id": "2", "displayName": "Manchester United U21", "league": "eng.trophy"},
                 {"id": "3", "displayName": "Chelsea Women", "league": "eng.w.1"},
                 {"id": "4", "displayName": "Man City", "league": "uefa.champions"}]
        orig = football._get
        football._get = lambda url, timeout=8: {"items": items}
        try:
            got = football.search_teams("manchester")
        finally:
            football._get = orig
        self.assertEqual([t["id"] for t in got], ["1"])
        self.assertEqual(got[0]["leagueName"], "Premier Lig")


class LayoutTest(unittest.TestCase):
    def _rows(self, positions, formation):
        starters = [{"n": str(i), "name": "P%d" % i, "pos": p} for i, p in enumerate(positions)]
        return [[p["pos"] for p in row] for row in football.layout_rows(starters, formation)]

    def test_falls_back_to_positions_when_formation_is_odd(self):
        rows = self._rows(["G", "LB", "CD-L", "CD-R", "RB", "CM-L", "CM-R", "LM", "RM", "F", "F"], "")
        self.assertEqual([len(r) for r in rows], [1, 4, 4, 2])

    def test_4231_midfield_and_attack_order(self):
        rows = self._rows(["G", "CD-L", "CD-R", "LB", "RB", "AM", "LM", "RM", "F", "AM-L", "AM-R"], "4-2-3-1")
        self.assertEqual(rows, [["G"], ["LB", "CD-L", "CD-R", "RB"], ["LM", "RM"], ["AM-L", "AM", "AM-R"], ["F"]])

    def test_4141_keeps_dm_behind_midfield_four(self):
        rows = self._rows(["G", "CD-L", "CD-R", "DM", "LB", "RB", "CM-L", "CM-R", "LM", "RM", "F"], "4-1-4-1")
        self.assertEqual(rows, [["G"], ["LB", "CD-L", "CD-R", "RB"], ["DM"], ["LM", "CM-L", "CM-R", "RM"], ["F"]])

    def test_3142_places_sweeper_anchor_between_defence_and_midfield(self):
        rows = self._rows(["G", "CD", "CD-L", "CD-R", "SW", "CM-L", "CM-R", "LM", "RM", "CF-L", "CF-R"], "3-1-4-2")
        self.assertEqual(rows, [["G"], ["CD-L", "CD", "CD-R"], ["SW"], ["LM", "CM-L", "CM-R", "RM"], ["CF-L", "CF-R"]])

    def test_3421_and_343_distinguish_support_forwards_from_striker(self):
        pos = ["G", "CD", "CD-L", "CD-R", "CM-L", "CM-R", "LM", "RM", "F", "CF-L", "CF-R"]
        self.assertEqual(
            self._rows(pos, "3-4-2-1"),
            [["G"], ["CD-L", "CD", "CD-R"], ["LM", "CM-L", "CM-R", "RM"], ["CF-L", "CF-R"], ["F"]],
        )
        self.assertEqual(
            self._rows(pos, "3-4-3"),
            [["G"], ["CD-L", "CD", "CD-R"], ["LM", "CM-L", "CM-R", "RM"], ["CF-L", "F", "CF-R"]],
        )

    def test_3412_and_4411_and_3511_deep_forward_lines(self):
        self.assertEqual(
            self._rows(["G", "CD", "CD-L", "CD-R", "CM-L", "CM-R", "AM", "LM", "RM", "CF-L", "CF-R"], "3-4-1-2"),
            [["G"], ["CD-L", "CD", "CD-R"], ["LM", "CM-L", "CM-R", "RM"], ["AM"], ["CF-L", "CF-R"]],
        )
        self.assertEqual(
            self._rows(["G", "CD-L", "CD-R", "LB", "RB", "CM-L", "CM-R", "LM", "RM", "F", "RCF"], "4-4-1-1"),
            [["G"], ["LB", "CD-L", "CD-R", "RB"], ["LM", "CM-L", "CM-R", "RM"], ["RCF"], ["F"]],
        )
        self.assertEqual(
            self._rows(["G", "CD", "CD-L", "CD-R", "CM-L", "CM-R", "AM", "LM", "RM", "F", "RCF"], "3-5-1-1"),
            [["G"], ["CD-L", "CD", "CD-R"], ["LM", "CM-L", "AM", "CM-R", "RM"], ["RCF"], ["F"]],
        )

    def test_433_front_three_left_to_right(self):
        rows = self._rows(["G", "CD-L", "CD-R", "LB", "RB", "CM", "LM", "RM", "F", "LF", "RF"], "4-3-3")
        self.assertEqual(rows, [["G"], ["LB", "CD-L", "CD-R", "RB"], ["LM", "CM", "RM"], ["LF", "F", "RF"]])


class EventTest(unittest.TestCase):
    """Football._events: kadro, başlangıç, gol ve bitiş olayları (ağsız)."""

    def make(self):
        fb = football.Football.__new__(football.Football)
        fb._goals_seen, fb._lineup_seen, fb._live_ids = {}, set(), set()
        fb.log = []
        fb._on_event = lambda kind, data: fb.log.append((kind, data))
        return fb

    def match(self, state, h, a, mid="1"):
        side = lambda i, n, s: {"id": i, "name": n, "short": n[:3].upper(), "logo": "", "score": s}
        return {"id": mid, "state": state, "us": "away", "league": "eng.1", "leagueName": "",
                "home": side("1", "Home", h), "away": side("364", "Liverpool", a)}

    def test_lineup_is_announced_once(self):
        fb, m = self.make(), self.match("pre", None, None)
        lineup = {"away": {"team": "Liverpool", "ours": True, "formation": "4-3-3", "rows": [], "subs": []}}
        fb._events(m, [], lineup, {"id": "364"})
        fb._events(m, [], lineup, {"id": "364"})
        self.assertEqual([k for k, _ in fb.log], ["lineup"])

    def test_no_event_without_a_lineup(self):
        fb = self.make()
        fb._events(self.match("pre", None, None), [], None, {"id": "364"})
        self.assertEqual(fb.log, [])

    def test_goal_for_us_and_against_us(self):
        fb = self.make()
        fb._events(self.match("in", 0, 0), [], None, {"id": "364"})
        fb._events(self.match("in", 0, 1), [], None, {"id": "364"})
        fb._events(self.match("in", 1, 1), [], None, {"id": "364"})
        goals = [d["ours"] for k, d in fb.log if k == "goal"]
        self.assertEqual(goals, [True, False])
        self.assertEqual([k for k, _ in fb.log].count("start"), 1)

    def test_end_is_reported_after_a_live_match(self):
        fb = self.make()
        fb._events(self.match("in", 0, 0), [], None, {"id": "364"})
        fb._events(self.match("post", 0, 2), [], None, {"id": "364"})
        self.assertEqual(fb.log[-1][0], "end")
        fb.log.clear()
        fb._events(self.match("post", 0, 2), [], None, {"id": "364"})
        self.assertEqual(fb.log, [])                       # tekrar bildirilmez

    def test_focus_prefers_a_live_match_then_a_near_kickoff(self):
        fb = self.make()
        now = 1_800_000_000_000
        far = {**self.match("pre", None, None, "far"), "date": now + 3 * 86400 * 1000}
        near = {**self.match("pre", None, None, "near"), "date": now + 3600 * 1000}
        live = {**self.match("in", 1, 0, "live"), "date": now - 1800 * 1000}
        fb._fixtures = [live, near, far]
        self.assertEqual(fb._focus(now)["id"], "live")
        fb._fixtures = [near, far]
        self.assertEqual(fb._focus(now)["id"], "near")
        fb._fixtures = [far]
        self.assertIsNone(fb._focus(now))


class ActivityTest(unittest.TestCase):
    def match(self, clock="62'"):
        side = lambda n, s: {"name": n, "short": n[:3].upper(), "score": s}
        return {"home": side("Fenerbahce", 1), "away": side("Liverpool", 2), "clock": clock,
                "leagueName": "Şampiyonlar Ligi", "detail": ""}

    def test_live_card_shows_score_and_minute(self):
        ((op, msg),) = football.activity_ops("tick", {"match": self.match()}, "#d11317")
        self.assertEqual(op, "set")
        self.assertEqual(msg["id"], "football")
        self.assertEqual(msg["title"], "FEN 1–2 LIV")
        self.assertEqual(msg["value"], "1–2")
        self.assertIn("62'", msg["subtitle"])
        self.assertAlmostEqual(msg["progress"], 62 / 90)

    def test_stoppage_time_does_not_exceed_full_progress(self):
        ((_, msg),) = football.activity_ops("tick", {"match": self.match("90'+4'")}, "#d11317")
        self.assertEqual(msg["progress"], 1.0)

    def test_goal_and_lineup_and_end(self):
        goal = football.activity_ops("goal", {"match": self.match(), "ours": True,
                                              "goals": [{"text": "Salah", "min": "62'"}]}, "#fff000")
        self.assertEqual(goal[0][0], "notify")
        self.assertIn("Salah", goal[0][1]["body"])
        ln = {"team": "Liverpool", "formation": "4-3-3"}
        lineup = football.activity_ops("lineup", {"match": self.match(), "lineup": ln, "opponent": "Fenerbahce"}, "#fff000")
        self.assertIn("4-3-3", lineup[0][1]["body"])
        end = football.activity_ops("end", {"match": self.match()}, "#fff000")
        self.assertEqual(end[0][0], "end")
        self.assertEqual(football.activity_ops("start", {"match": self.match()}, "#fff000"), [])


class ConfigTest(unittest.TestCase):
    def test_football_is_a_tab_and_a_switch(self):
        import config
        self.assertIn("football", config.TABS)
        self.assertIn("football_enabled", config.SWITCHES)
        self.assertEqual(config.DEFAULTS["football"]["team"]["id"], "364")


if __name__ == "__main__":
    unittest.main()
