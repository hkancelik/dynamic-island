import json
import os
import tempfile
import unittest

import quotas


class QuotasTest(unittest.TestCase):
    def test_parse_claude_oauth(self):
        sample = {
            "five_hour": {"utilization": 15.4, "resets_at": "2026-11-07T23:09:59.000000+00:00"},
            "seven_day": {"utilization": 92.1, "resets_at": "2026-11-10T05:59:59.000000+00:00"},
            "seven_day_sonnet": {"utilization": 40.0},
            "seven_day_opus": None,
        }
        got = quotas.parse_claude_oauth(sample, "pro", "default_claude_ai")
        self.assertTrue(got["ok"])
        self.assertEqual(got["plan"], "Pro")
        self.assertEqual(got["sessionPct"], 15)
        self.assertEqual(got["weeklyPct"], 92)
        self.assertGreater(got["sessionReset"], 0)
        self.assertGreater(got["weeklyReset"], got["sessionReset"])
        self.assertEqual(got["sonnetPct"], 40)
        self.assertEqual(got["opusPct"], -1)

    def test_scan_antigravity_transcripts(self):
        now = 1794080000.0
        with tempfile.TemporaryDirectory() as tmp:
            log_dir = os.path.join(tmp, "conv-1", ".system_generated", "logs")
            os.makedirs(log_dir)
            path = os.path.join(log_dir, "transcript.jsonl")
            rows = [
                {
                    "type": "USER_INPUT",
                    "created_at": "2026-11-07T18:00:00+00:00",
                    "content": "The user changed setting `Model Selection` from None to Gemini 4 Argon (Medium).",
                },
                {
                    "type": "PLANNER_RESPONSE",
                    "created_at": "2026-11-07T18:00:05+00:00",
                    "output_tokens": 1200,
                },
                {
                    "type": "USER_INPUT",
                    "created_at": "2026-11-05T12:00:00+00:00",
                    "content": "older request",
                },
            ]
            with open(path, "w", encoding="utf-8") as f:
                for r in rows:
                    f.write(json.dumps(r) + "\n")
            # 2026-11-07T19:00:00Z = 1794078000
            got = quotas.scan_antigravity(tmp, now=1794078000.0, limit_5h=10, limit_7d=100)
            self.assertTrue(got["ok"])
            self.assertEqual(got["plan"], "Argon")
            self.assertEqual(got["sessionUsed"], 1)
            self.assertEqual(got["sessionPct"], 10)
            self.assertEqual(got["weeklyUsed"], 2)
            self.assertEqual(got["weeklyPct"], 2)
            self.assertEqual(got["tokens5h"], 1200)


if __name__ == "__main__":
    unittest.main()
