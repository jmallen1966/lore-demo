import uvicorn

from ..shared import config
from .app import app

uvicorn.run(app, host=config.bind(), port=config.api_port())
