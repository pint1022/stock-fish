# Local Stock Fish with Graphiti and Alpaca

The local stack is Stock Fish → MiroFish → Graphiti → Neo4j. MiroFish and Graphiti run against an OpenAI-compatible Ollama endpoint. Zep Cloud is not required. The Alpaca IEX quote panel is independent: it reads public market quotes and bars with your Alpaca credentials. It never sends orders or reads your portfolio. Set STOCK_BACKEND=alpaca for U.S. analysis and simulation inputs based on IEX trades and daily bars. Missing data stops the analysis; no mock price is substituted. The quote panel separately displays bid and ask. U.S. index presets use dated ETF holdings snapshots, not real-time membership.

## Install

Tested on Ubuntu with Java 21, Neo4j Community 5.26.20, Python 3.12 for Stock Fish and Graphiti, and Python 3.11 for MiroFish (OASIS). Install Git, [uv](https://docs.astral.sh/uv/getting-started/installation/), and Ollama or have access to a trusted Ollama server. Use separate checkouts and environments.

```bash
git clone https://github.com/pint1022/stock-fish.git
git clone https://github.com/pint1022/MiroFish.git
git clone https://github.com/pint1022/graphiti.git
ROOT="$PWD"
git -C "$ROOT/MiroFish" checkout --detach 4f7410fb3a2ff5c32b424397879bdc06232bdbdf
git -C "$ROOT/graphiti" checkout --detach c1dd4ae1301822adb9372f540b033f65478e3a45
git -C "$ROOT/graphiti" apply "$ROOT/stock-fish/deploy/graphiti-ollama.patch"

uv venv --python 3.12 "$ROOT/stock-fish/.venv"
uv pip install --python "$ROOT/stock-fish/.venv/bin/python" -r "$ROOT/stock-fish/requirements.txt"
uv venv --python 3.11 "$ROOT/MiroFish/backend/.venv"
uv pip install --python "$ROOT/MiroFish/backend/.venv/bin/python" \
  -r "$ROOT/MiroFish/backend/requirements.txt" \
  -c "$ROOT/stock-fish/deploy/mirofish-requirements.txt"

uv venv --python 3.12 "$ROOT/graphiti/.venv"
uv pip install --python "$ROOT/graphiti/.venv/bin/python" \
  "$ROOT/graphiti/server" 'graphiti-core==0.32.1'

install -m 600 "$ROOT/stock-fish/deploy/stock-fish.env.example" "$ROOT/stock-fish/.env"
install -m 600 "$ROOT/stock-fish/deploy/mirofish.env.example" "$ROOT/MiroFish/.env"
install -m 600 "$ROOT/stock-fish/deploy/graphiti.env.example" "$ROOT/graphiti/.env"
install -m 644 "$ROOT/stock-fish/deploy/mirofish_graphiti.py" "$ROOT/MiroFish/backend/run_local_graphiti.py"
```

Use the `install` commands on **new checkouts only**; they would overwrite existing configuration files. Edit the three files locally. Set both `NEO4J_PASSWORD` fields to the password you set on Neo4j; never paste it into chat or commit it. The value `ollama` in the LLM key fields is a dummy for a local Ollama server that does not require authentication. Change the Ollama URLs in all three files if Ollama runs on a different computer. Pull the models on the Ollama host:

```bash
ollama pull llama3.2:latest
ollama pull mxbai-embed-large:latest
```

Configure Neo4j via its [installation guide](https://neo4j.com/docs/operations-manual/current/installation/) and set the initial password before the first start. In `conf/neo4j.conf` set:

```ini
server.default_listen_address=127.0.0.1
server.bolt.listen_address=127.0.0.1:7687
server.http.listen_address=127.0.0.1:7474
```

## Start in order

Run each command in a separate terminal after setting `ROOT` to the parent directory of the three repos.

1. Neo4j: `$NEO4J_HOME/bin/neo4j console` (set `JAVA_HOME` to Java 21 if necessary).
2. Graphiti: `cd "$ROOT/graphiti" && set -a && source .env && set +a && .venv/bin/uvicorn graph_service.main:app --host 127.0.0.1 --port 6100`
3. MiroFish: `cd "$ROOT/MiroFish/backend" && .venv/bin/python run_local_graphiti.py`
4. Stock Fish: `cd "$ROOT/stock-fish" && .venv/bin/python serve_local.py`

Open `http://127.0.0.1:8925/`. These internal services should remain loopback-only. To allow Stock Fish on a trusted LAN, set `STOCKFISH_BIND` to its specific LAN IP, `STOCKFISH_ALLOWED_HOSTS` to the hostname/IP with port, and `STOCKFISH_ALLOWED_NETWORKS` to authorized CIDRs. This is not authentication. Do not expose it to the public internet. For persistent installs use four user systemd units with these exact executable paths and working directories; the start commands can also be run manually. Order them Neo4j, Graphiti, MiroFish, Stock Fish. Readiness needs HTTP checks even when the processes are active.

## Alpaca IEX quotes

Set `STOCKFISH_ALPACA_KEY_ID` and `STOCKFISH_ALPACA_SECRET_KEY` in Stock Fish's owner-only `.env` using market-data credentials. Alternatively, point `STOCKFISH_ALPACA_ENV_FILE` to a private local file holding `ALPACA_API_PAPER_TRADE_KEY` and `ALPACA_API_PAPER_TRADE_SECRET_KEY`. Restart Stock Fish and click **Get Alpaca data**. Only the server receives credentials. Requests are sent to `https://data.alpaca.markets` with `feed=iex`. IEX is not the full consolidated SIP feed. Read the quote timestamp outside market hours. The panel returns an error rather than replacing a failed quote with a mock price.

## Verify and troubleshoot

```bash
curl -fsS http://127.0.0.1:6100/healthcheck
curl -fsS http://127.0.0.1:5001/ready
curl -fsS http://127.0.0.1:8925/api/config
curl -fsS http://127.0.0.1:8925/api/alpaca/NVDA
```

- MiroFish readiness should say `{"provider":"graphiti","status":"ready"}`; Stock Fish should show `mirofish_available: true`. This is a connectivity check, not a prediction or report test. Enable **智能推演** for a small test and verify that graph creation, simulation, and the report all finish.
- If the simulation exits, read the full `backend/uploads/simulations/<simulation-id>/simulation.log`. A CUDA warning alone does not identify what caused exit 1. An error importing `FastMCP` is resolved by the included MCP 1.24.0 constraint. A CPU simulation can complete despite a CUDA warning; this release makes no GPU driver changes.
- If Graphiti returns an Ollama 404 on structured chat or asks for `text-embedding-3-small`, confirm the supplied compatibility patch was applied before installation and the configured embedding model is present on the Ollama host.
- The report agent can make at most five evidence tool calls per section in the pinned MiroFish. That is separate from simulated agents and rounds.
