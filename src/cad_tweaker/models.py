"""Pydantic models for cad-coworker (REST / WebSocket / parser outputs)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ParamType = Literal["float", "int", "bool", "enum", "str"]
ParamValue = float | int | bool | str


class ParamSpec(BaseModel):
    """A single parameter extracted from a CadQuery script."""

    name: str
    label: str
    type: ParamType
    value: ParamValue
    min: float | None = None
    max: float | None = None
    step: float | None = None
    unit: str | None = None
    group: str = "default"
    choices: list[str] | None = None
    hidden: bool = False
    raw_directives: dict[str, str | bool] = Field(default_factory=dict)


class ScriptInfo(BaseModel):
    """Metadata for a single discoverable script file."""

    id: str
    name: str
    path: str
    error: str | None = None


class MeshData(BaseModel):
    """Tessellated mesh sent to the browser viewer.

    `indices` は冗長な連番 (0,1,2,3,4,5,...) で頂点共有しない実装でも問題ない。
    フォーマットは three-cad-viewer 側の都合で T3.3 / M4 中に再確認する。
    """

    vertices: list[float]  # [x0,y0,z0, x1,y1,z1, ...]
    indices: list[int]
    normals: list[float]   # [nx0,ny0,nz0, ...]
    bbox: dict[str, list[float]]  # {"min": [x,y,z], "max": [x,y,z]}


# ---- WebSocket messages (design.md 3.3) ----

Quality = Literal["draft", "high"]


class BuildRequest(BaseModel):
    type: Literal["build"] = "build"
    request_id: str
    script_id: str
    params: dict[str, ParamValue]
    quality: Quality = "draft"


class BuildAccepted(BaseModel):
    type: Literal["accepted"] = "accepted"
    request_id: str


class BuildResultMessage(BaseModel):
    type: Literal["result"] = "result"
    request_id: str
    # three-cad-viewer 形式の dict（adapter 経由）。MeshData ではない。
    mesh: dict[str, object]
    elapsed_ms: int
    cache_hit: bool


class BuildErrorMessage(BaseModel):
    type: Literal["error"] = "error"
    request_id: str
    message: str
    traceback: str | None = None


class BuildCancelledMessage(BaseModel):
    type: Literal["cancelled"] = "cancelled"
    request_id: str
