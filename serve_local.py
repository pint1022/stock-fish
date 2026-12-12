import ipaddress
import json
import os
import urllib.request
from werkzeug.serving import run_simple
os.environ["STOCKFISH_DISABLE_CORS"] = "1"
from app import app
from config import settings
from flask import abort, jsonify, request

BIND = os.getenv("STOCKFISH_BIND", "127.0.0.1")
PORT = int(os.getenv("STOCKFISH_PORT", "8925"))
HOSTS = {host.strip().lower() for host in os.getenv(
    "STOCKFISH_ALLOWED_HOSTS", f"127.0.0.1:{PORT},localhost:{PORT}"
).split(",") if host.strip()}
NETWORKS = tuple(ipaddress.ip_network(cidr.strip()) for cidr in os.getenv(
    "STOCKFISH_ALLOWED_NETWORKS", "127.0.0.0/8"
).split(",") if cidr.strip())

@app.before_request
def sequoia_access():
    if request.host.lower() not in HOSTS:
        abort(403)
    if not request.remote_addr or not any(ipaddress.ip_address(request.remote_addr) in network for network in NETWORKS):
        abort(403)
    if request.method not in {"GET","HEAD"}:
        if request.headers.get("Origin") not in {None, "http://"+request.host}:
            abort(403)
        if request.path == "/api/predict":
            try:
                with urllib.request.urlopen(f"http://{settings.MIROFISH_HOST}:{settings.MIROFISH_PORT}/ready",timeout=5) as r:
                    if json.load(r) != {"provider": "graphiti", "status": "ready"}:
                        raise ValueError("Graphiti not ready")
            except (OSError, ValueError):
                return jsonify(error="Local Graphiti is not ready."),503
        if request.path == "/api/qlib/infer":
            return jsonify(error="Qlib is disabled in the local Graphiti deployment."), 503
        if request.path not in {"/api/analyze","/api/batch/analyze","/api/predict"} or not request.is_json:
            abort(403)

if __name__ == "__main__":
    run_simple(BIND, PORT, app, threaded=True, use_reloader=False, use_debugger=False)
