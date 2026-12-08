import uvicorn

from ..shared import config
from .server import server

uvicorn.run(server.streamable_http_app(), host="127.0.0.1", port=config.mcp_port())
