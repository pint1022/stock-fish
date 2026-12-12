import os
from app import create_app
from app.config import Config
from app.services.graphiti_client import GraphitiClient
from flask import jsonify, request
import urllib.request

PORT = int(os.getenv("FLASK_PORT", "5001"))
app = create_app()
@app.before_request
def local_only():
    if request.host not in {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}:
        return jsonify(error="Local access only"),403
    if request.path not in {"/health","/ready"} and Config.validate():
        return jsonify(error="Graph provider is not configured"),503

@app.get("/ready")
def ready():
    if Config.validate() or Config.GRAPH_PROVIDER!="graphiti":
        return jsonify(status="not_ready"),503
    try:
        graph = GraphitiClient()
        graph.healthcheck()
        with urllib.request.urlopen(Config.NEO4J_HTTP_URL,timeout=3) as response:
            if response.status != 200:
                raise OSError("Neo4j unavailable")
        graph.cypher("RETURN 1 AS ready", {})
    except Exception:
        return jsonify(status="not_ready",provider="graphiti"),503
    return jsonify(status="ready",provider="graphiti")

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=PORT, debug=False, threaded=True)
