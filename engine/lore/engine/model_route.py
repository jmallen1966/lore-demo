"""The model route (DESIGN.md, "The AI framework"): how Lore reaches the AI models, chosen by a setting, never code.

LORE_MODEL_ROUTE picks the route; every job keeps the model chosen for it (the job's own setting), and the route
only changes how that model is reached. Each route is a LangChain chat model, so the AI framework sees one kind of
thing whichever way a call goes.

- anthropic (the default): the Anthropic API, with LORE_ANTHROPIC_API_KEY.
- bedrock: Amazon Bedrock, with the AWS account's own credentials and LORE_BEDROCK_REGION. Bedrock names models its
  own way, so LORE_BEDROCK_MODELS maps each model Lore uses to its Bedrock model ID or inference profile, as JSON
  ({"claude-opus-5-5": "..."}); a model with no mapping is refused, never guessed. Needs the `bedrock` extra
  (langchain-aws). Built, not yet run: the demo has no AWS account.

Azure AI Foundry and Google Vertex AI would be routes the same way.
"""
from __future__ import annotations

import json
from typing import Any

from .. import config

ROUTES = ("anthropic", "bedrock")
PROVIDER = {"anthropic": "anthropic", "bedrock": "aws.bedrock"}   # gen_ai.provider.name, for traces


class RouteError(RuntimeError):
    pass


def name() -> str:
    r = config.env("LORE_MODEL_ROUTE", "anthropic").lower()
    if r not in ROUTES:
        raise RouteError(f"LORE_MODEL_ROUTE={r} is not one of {', '.join(ROUTES)}")
    return r


def provider() -> str:
    return PROVIDER[name()]


def bedrock_model(model: str) -> str:
    try:
        table = json.loads(config.env("LORE_BEDROCK_MODELS", "{}"))
    except json.JSONDecodeError as e:
        raise RouteError(f"LORE_BEDROCK_MODELS is not JSON: {e}") from None
    if model not in table:
        raise RouteError(f"no Bedrock model ID for {model}: add it to LORE_BEDROCK_MODELS")
    return table[model]


def chat_model(model: str, max_tokens: int, output_config: dict[str, Any] | None = None, stream: bool = False):
    """The chat model for one call on the current route. Effort and the reply format go in `output_config`, sent as
    given; nothing else is set (no sampling parameters, no thinking settings), so the request is the one Lore has
    always sent."""
    common = {"max_tokens": max_tokens, "max_retries": 8, "timeout": 300.0, "streaming": stream,
              "output_config": output_config or None}
    r = name()
    if r == "anthropic":
        from langchain_anthropic import ChatAnthropic
        key = config.api_key()
        if not key:
            from .gateway import NoApiKey
            raise NoApiKey("Set LORE_ANTHROPIC_API_KEY (or ANTHROPIC_API_KEY).")
        return ChatAnthropic(model=model, api_key=key, **common)
    try:
        from langchain_aws import ChatAnthropicBedrock
    except ImportError:
        raise RouteError("the bedrock route needs langchain-aws: pip install -e 'engine[bedrock]'") from None
    region = config.env("LORE_BEDROCK_REGION") or None
    return ChatAnthropicBedrock(model=bedrock_model(model), region_name=region, **common)
