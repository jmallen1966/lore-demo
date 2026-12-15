"""An argument that names a schema type carries the schema's names in its description, so a model never guesses the
spelling: the first evaluation run (2026-12-15) saw a search for type line_of_business fail before LineOfBusiness
was tried. Used at registration, where the schema is known."""
from __future__ import annotations

from pydantic import BaseModel, Field, create_model

from ..schema import Schema


def naming_types(model: type[BaseModel], schema: Schema, *, field: str = "type", relationship: bool = False) -> type[BaseModel]:
    """The input model with `field`'s description extended by the schema's entity (or relationship) type names."""
    fld = model.model_fields[field]
    names = ", ".join(schema.relationship_types if relationship else schema.entity_types)
    description = f"{(fld.description or '').rstrip('.')}. The types are {names}, spelled exactly so."
    default = ... if fld.is_required() else fld.default
    return create_model(model.__name__, __base__=model, **{field: (str, Field(default=default, description=description))})
