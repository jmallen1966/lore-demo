import uvicorn

from ..shared import config
from .app import app

uvicorn.run(app, host="127.0.0.1", port=config.api_port())
