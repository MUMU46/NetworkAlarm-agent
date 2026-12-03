"""Versioned text references. SOP identities remain backward compatible."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TextRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["text"] = "text"
    index_version: str
    parent_id: str
    library: str
    content_hash: str
    knowledge_version: str
    source_path: str
    section: str
    child_ids: list[str] = Field(default_factory=list)
