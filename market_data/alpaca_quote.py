import re, json, urllib.request, urllib.error
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
from dotenv import dotenv_values
from flask import jsonify

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_opener = urllib.request.build_opener(_NoRedirect())


def alpaca_quote(symbol):
    symbol = symbol.upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,11}", symbol):
        return jsonify(error="Enter a U.S. stock symbol, for example NVDA."), 400
    legacy = os.getenv("STOCKFISH_ALPACA_ENV_FILE")
    d = dotenv_values(Path(legacy).expanduser()) if legacy else {}
    key = os.getenv("STOCKFISH_ALPACA_KEY_ID") or d.get("ALPACA_API_PAPER_TRADE_KEY")
    secret = os.getenv("STOCKFISH_ALPACA_SECRET_KEY") or d.get("ALPACA_API_PAPER_TRADE_SECRET_KEY")
    headers = { "APCA-API-KEY-ID":key,
                "APCA-API-SECRET-KEY":secret }
    if not all(headers.values()):
        return jsonify(error="Alpaca market-data credentials are unavailable."), 503
    now = datetime.now(timezone.utc)
    def data(path, **params):
        from urllib.parse import urlencode
        url = "https://data.alpaca.markets/v2/stocks/" + path + "?" + urlencode({"symbols":symbol,"feed":"iex",**params})
        with _opener.open(urllib.request.Request(url, headers=headers), timeout=6) as response:
            return json.load(response)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            q = pool.submit(data, "quotes/latest")
            b = pool.submit(data, "bars", timeframe="1Day", start=(now-timedelta(days=22)).date().isoformat(), limit=25)
            quote = q.result().get("quotes",{}).get(symbol)
            bars = b.result().get("bars",{}).get(symbol,[])
    except (OSError, ValueError, KeyError):
        return jsonify(error="Alpaca IEX is unavailable. No simulated prices were substituted."), 503
    if not quote and not bars:
        return jsonify(error="No Alpaca IEX data for this U.S. symbol."), 404
    return jsonify(symbol=symbol,source="Alpaca IEX",quote={k:quote.get(k) for k in ("t","bp","ap")} if quote else None,bars=[{k:b.get(k) for k in ("t","o","h","l","c","v")} for b in bars])
