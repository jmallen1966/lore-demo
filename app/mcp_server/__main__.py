from ..shared import config
from .server import server

server.run("streamable-http", host="127.0.0.1", port=config.mcp_port())
