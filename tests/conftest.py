import os
import socket
import threading
import time

import pytest
import uvicorn

os.environ["LORE_LOAD_DOTENV"] = "0"            # the repo's .env stays out: the suite sees only these pins
os.environ["LORE_MCP_URL"] = ""                   # never a running MCP server; the mcp_url fixture starts its own
os.environ["LORE_ENV"] = "development"           # the development sign-in; production is the default
os.environ["LORE_ASSISTANT_PROVIDER"] = "fake"   # the service under test never calls a real model
os.environ["LORE_OBJECT_STORE"] = "fake"        # never the real lake
os.environ["LORE_GRAPH_STORE"] = "fake"         # never the real graph
os.environ["LORE_VECTOR_STORE"] = "fake"        # never the real index
os.environ["LORE_EMBEDDER"] = "trigram"         # the lexical embedder in code: no model, the same on every run
os.environ["LORE_AUDIT_SINK"] = "fake"          # never the running audit log


@pytest.fixture(scope="session")
def mcp_url():
    """The MCP server, generated from the registry, on a free port for the test session."""
    from app.mcp_server.server import server
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    http = uvicorn.Server(uvicorn.Config(server.streamable_http_app(), host="127.0.0.1", port=port,
                                         log_level="warning"))
    threading.Thread(target=http.run, daemon=True).start()
    for _ in range(50):
        if http.started:
            break
        time.sleep(0.1)
    yield f"http://127.0.0.1:{port}/mcp"
    http.should_exit = True
