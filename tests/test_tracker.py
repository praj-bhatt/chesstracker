import unittest

from scripts.update_tracker import RatingFetchError, extract_current_rating


class ExtractCurrentRatingTests(unittest.TestCase):
    def test_reads_current_rating_not_highest_or_lowest(self):
        payload = {
            "statsInfo": {"stats": {"rating": 1724}},
            "highest": {"rating": 2400},
            "lowest": {"rating": 900},
            "puzzleRush": {"score": 40},
        }
        self.assertEqual(extract_current_rating(payload), 1724)

    def test_accepts_numeric_string(self):
        self.assertEqual(extract_current_rating({"statsInfo": {"stats": {"rating": "1501"}}}), 1501)

    def test_rejects_payload_without_current_rating(self):
        with self.assertRaises(RatingFetchError):
            extract_current_rating({"statsInfo": {"stats": {"highest": {"rating": 2500}}}})

    def test_rejects_null_rating(self):
        with self.assertRaises(RatingFetchError):
            extract_current_rating({"statsInfo": {"stats": {"rating": None}}})

    def test_rejects_implausible_rating(self):
        with self.assertRaises(RatingFetchError):
            extract_current_rating({"statsInfo": {"stats": {"rating": 999999}}})

    def test_rejects_fractional_rating_instead_of_truncating_it(self):
        with self.assertRaises(RatingFetchError):
            extract_current_rating({"statsInfo": {"stats": {"rating": 1501.7}}})


class BlockedFetchTests(unittest.TestCase):
    def _run_main_with(self, error, last_sample_age_days):
        import io
        import json
        import tempfile
        from contextlib import redirect_stderr, redirect_stdout
        from datetime import datetime, timedelta, timezone
        from pathlib import Path
        from unittest import mock

        from scripts import update_tracker as t

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            latest = tmp / "latest_rating.json"
            stamp = (datetime.now(timezone.utc) - timedelta(days=last_sample_age_days))
            latest.write_text(json.dumps({"timestamp_utc": stamp.isoformat().replace("+00:00", "Z")}))
            with mock.patch.multiple(
                t,
                DATA_DIR=tmp,
                ASSETS_DIR=tmp,
                HISTORY_PATH=tmp / "h.csv",
                LATEST_PATH=latest,
                CHART_PATH=tmp / "c.png",
            ), mock.patch.object(t, "fetch_current_rating", side_effect=error), \
                    mock.patch("sys.argv", ["update_tracker.py"]), \
                    mock.patch.dict("os.environ", {"GITHUB_OUTPUT": ""}), \
                    redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                return t.main()

    def test_recent_block_is_soft_skip(self):
        from scripts.update_tracker import RatingBlockedError
        self.assertEqual(self._run_main_with(RatingBlockedError("403"), 1), 0)

    def test_long_block_fails(self):
        from scripts.update_tracker import RatingBlockedError
        self.assertEqual(self._run_main_with(RatingBlockedError("403"), 5), 1)

    def test_schema_change_still_fails_immediately(self):
        self.assertEqual(self._run_main_with(RatingFetchError("field missing"), 0.5), 1)


class ScraperApiTests(unittest.TestCase):
    def _resp(self, status, payload=None, text=""):
        from unittest import mock
        r = mock.Mock()
        r.status_code = status
        r.text = text
        if payload is None:
            import requests
            r.json.side_effect = requests.exceptions.JSONDecodeError("x", "y", 0)
        else:
            r.json.return_value = payload
        return r

    def _fetch_with(self, responses):
        from unittest import mock
        from scripts import update_tracker as t
        session = mock.MagicMock()
        session.__enter__.return_value.get.side_effect = responses
        with mock.patch.object(t, "create_http_session", return_value=session), \
                mock.patch.dict("os.environ", {"SCRAPERAPI_KEY": "k"}):
            return t.fetch_current_rating("praj-bhatt"), session.__enter__.return_value.get

    def test_standard_pool_success(self):
        (rating, _), get = self._fetch_with([self._resp(200, {"statsInfo": {"stats": {"rating": 1347}}})])
        self.assertEqual(rating, 1347)
        self.assertEqual(get.call_count, 1)

    def test_falls_back_to_premium_pool(self):
        (rating, _), get = self._fetch_with([
            self._resp(500),
            self._resp(200, {"statsInfo": {"stats": {"rating": 1350}}}),
        ])
        self.assertEqual(rating, 1350)
        self.assertEqual(get.call_args.kwargs["params"]["premium"], "true")

    def test_both_pools_blocked_is_soft_block(self):
        from scripts.update_tracker import RatingBlockedError
        with self.assertRaises(RatingBlockedError) as ctx:
            self._fetch_with([self._resp(500), self._resp(200, None)])
        self.assertNotIn("api_key", str(ctx.exception))

    def test_bad_key_is_hard_error(self):
        from scripts.update_tracker import RatingBlockedError
        with self.assertRaises(RatingFetchError) as ctx:
            self._fetch_with([self._resp(401)])
        self.assertNotIsInstance(ctx.exception, RatingBlockedError)


if __name__ == "__main__":
    unittest.main()
