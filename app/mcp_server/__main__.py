import uvicorn
from mcp.server.transport_security import TransportSecuritySettings

from ..shared import config
from .server import server

# The SDK guards against DNS rebinding by accepting only localhost Host headers. Inside a container network the
# assistant reaches this server by another name, so that name is allowed by setting, and nothing else.
hosts = config.mcp_allowed_hosts()
security = TransportSecuritySettings(enable_dns_rebinding_protection=True, allowed_hosts=hosts) if hosts else None
uvicorn.run(server.streamable_http_app(host=config.bind(), transport_security=security),
            host=config.bind(), port=config.mcp_port())
