"""Read-only Alpaca IEX prices and split-adjusted daily bars. Never mock."""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from math import isfinite
from pathlib import Path
import os
import re
from urllib.parse import urlencode
from urllib.request import Request, HTTPRedirectHandler, build_opener
from zoneinfo import ZoneInfo

from dotenv import dotenv_values
from .a_stock_provider import BaseStockBackend, Quote, TechnicalIndicatorCalculator

class MarketDataUnavailable(Exception):
    pass

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

_opener = build_opener(NoRedirect())
_et = ZoneInfo("America/New_York")

def company_name(symbol):
    # Verified aliases; unknown names stay as tickers, not model guesses.
    return {"SPCX": "SpaceX"}.get(symbol, symbol)

def _read(path, **params):
    if path not in {"trades/latest", "bars"}:
        raise ValueError("Unsupported market-data endpoint")
    env = dotenv_values(Path(os.getenv("STOCKFISH_ALPACA_ENV_FILE", str(Path.home()/"dev/.env"))).expanduser())
    key = os.getenv("STOCKFISH_ALPACA_KEY_ID") or env.get("ALPACA_API_PAPER_TRADE_KEY")
    secret = os.getenv("STOCKFISH_ALPACA_SECRET_KEY") or env.get("ALPACA_API_PAPER_TRADE_SECRET_KEY")
    if not key or not secret:
        raise MarketDataUnavailable("Alpaca market-data credentials are not configured.")
    url = "https://data.alpaca.markets/v2/stocks/" + path + "?" + urlencode({"feed":"iex", **params})
    try:
        with _opener.open(Request(url, headers={"APCA-API-KEY-ID":key,"APCA-API-SECRET-KEY":secret}), timeout=9) as r:
            return json.load(r)
    except (OSError, ValueError) as e:
        raise MarketDataUnavailable("Alpaca IEX is unavailable; no mock prices were used.") from e

def _utc(value):
    t = datetime.fromisoformat(value.replace("Z","+00:00"))
    if t.tzinfo is None:
        raise ValueError("Timestamp has no zone")
    return t.astimezone(timezone.utc)

class AlpacaMarketBackend(BaseStockBackend):
    def get_historical(self, symbol, days=120):
        now = datetime.now(timezone.utc)
        data = _read("bars", symbols=symbol, timeframe="1Day", adjustment="split",
                     start=(now-timedelta(days=days)).date().isoformat(), limit=500)
        return sorted([{"date":_utc(b["t"]).astimezone(_et).date().isoformat(),
                        "symbol":symbol,"open":float(b["o"]), "high":float(b["h"]),
                        "low":float(b["l"]), "close":float(b["c"]), "volume":float(b["v"])}
                       for b in data.get("bars",{}).get(symbol,[])],
                      key=lambda b:b["date"])

    def _pair(self, symbol):
        if not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,11}", symbol):
            raise MarketDataUnavailable("Enter a U.S. stock ticker such as NVDA.")
        try:
            with ThreadPoolExecutor(max_workers=2) as pool:
                trade = pool.submit(_read, "trades/latest", symbols=symbol)
                history = pool.submit(self.get_historical, symbol)
                tr = trade.result().get("trades",{}).get(symbol)
                bars = history.result()
            if not tr or len(bars) < 20:
                raise MarketDataUnavailable("Alpaca IEX did not return a trade and enough daily bars for this symbol.")
            now=datetime.now(timezone.utc)
            p = float(tr["p"])
            when = _utc(tr["t"])
            if not isfinite(p) or p <= 0 or when > now+timedelta(minutes=1):
                raise ValueError("Invalid latest trade")
            day = when.astimezone(_et).date().isoformat()
            past = [b for b in bars if b["date"] < day]
            if not past:
                raise ValueError("No preceding bar")
            bar = next((b for b in bars if b["date"] == day), None)
            prior = past[-1]["close"]
            if not isfinite(prior) or prior <= 0:
                raise ValueError("Invalid prior close")
            q = Quote(symbol, company_name(symbol), p, round(p-prior,4), round(100*(p/prior-1),4),
                      bar["volume"] if bar else None, None, bar["high"] if bar else None,
                      bar["low"] if bar else None, bar["open"] if bar else None, prior,
                      timestamp=when.isoformat(), source="Alpaca IEX", currency="USD",
                      price_kind="latest_trade", stale=now-when>timedelta(minutes=15))
            # Daily technical indicators use completed sessions, never today's partial bar.
            today = now.astimezone(_et).date().isoformat()
            return q, [b for b in bars if b["date"] < today]
        except (ValueError, TypeError, KeyError, AttributeError) as e:
            raise MarketDataUnavailable("Alpaca IEX returned incomplete market data; no mock prices were used.") from e

    def get_quote(self, symbol):
        return self._pair(symbol)[0]

    def get_all_market_data(self, symbol):
        quote, bars = self._pair(symbol)
        ti = TechnicalIndicatorCalculator.compute(bars).to_dict() if len(bars) >= 20 else None
        return {"symbol":symbol, "name":quote.name, "data_source":"alpaca-iex", "quote":quote.to_dict(),
                "technical_indicators":ti, "financial_summary":None, "news":[], "guba_posts":[],
                "macro_context":{}, "industry_context":{}}

    def get_financials(self, symbol):
        return None

    def get_news(self, symbol):
        return []

    def get_guba(self, symbol):
        return []
