import os
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from flask import Flask
from market_data.alpaca_quote import _opener, alpaca_quote


class TestAlpacaPanel(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.add_url_rule("/quote/<symbol>", view_func=alpaca_quote)
        self.client = app.test_client()

    def test_missing_keys_and_invalid_symbol(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(_opener, "open") as network:
            self.assertEqual(self.client.get("/quote/NVDA").status_code, 503)
            self.assertEqual(self.client.get("/quote/@NVDA").status_code, 400)
            network.assert_not_called()

    def test_supported_market_data_endpoint_only(self):
        import io
        endpoints = set()

        def send(req, timeout):
            url = urlparse(req.full_url)
            self.assertEqual((url.scheme, url.hostname), ("https", "data.alpaca.markets"))
            self.assertEqual(parse_qs(url.query)["feed"], ["iex"])
            self.assertEqual(parse_qs(url.query)["symbols"], ["NVDA"])
            endpoints.add(url.path)
            if url.path.endswith("/quotes/latest"):
                return io.BytesIO(b'{"quotes":{"NVDA":{"bp":101,"ap":102,"t":"2026-12-11T21:00:00Z"}}}')
            return io.BytesIO(b'{"bars":{"NVDA":[{"c":100}]}}')

        with patch.dict(os.environ, {"STOCKFISH_ALPACA_KEY_ID":"test-key","STOCKFISH_ALPACA_SECRET_KEY":"test-secret"}, clear=True):
            with patch.object(_opener, "open", side_effect=send):
                result = self.client.get("/quote/nvda")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json["quote"]["bp"], 101)
        self.assertEqual(result.json["bars"][0]["c"], 100)
        self.assertEqual(endpoints, {"/v2/stocks/quotes/latest", "/v2/stocks/bars"})
        self.assertNotIn(b"test-secret", result.data)

    def test_network_error_never_uses_mock_data(self):
        with patch.dict(os.environ, {"STOCKFISH_ALPACA_KEY_ID":"test-key","STOCKFISH_ALPACA_SECRET_KEY":"test-secret"}, clear=True):
            with patch.object(_opener, "open", side_effect=OSError("test-secret")):
                result = self.client.get("/quote/NVDA")
        self.assertEqual(result.status_code, 503)
        self.assertNotIn(b"test-secret", result.data)
