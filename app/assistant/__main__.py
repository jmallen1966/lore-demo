import uvicorn

from ..shared import config
from .web import page

uvicorn.run(page, host=config.bind(), port=config.assistant_port())
