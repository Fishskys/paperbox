from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class SettingsPatch(BaseModel):
    model_config = ConfigDict(extra='forbid')
    revision: str
    changes: dict[str, Any] = Field(default_factory=dict)
    reset: list[str] = Field(default_factory=list)


class DeploymentConnection(BaseModel):
    model: str
    url: str
    dimension: int | None = None


class SettingField(BaseModel):
    key: str
    label: str
    group: str
    section: str = ''
    deployment: DeploymentConnection | None = None
    kind: Literal['integer', 'number', 'boolean', 'string', 'secret', 'providers', 'provider']
    options: list[str] = Field(default_factory=list)
    value: Any
    overridden: bool
    restart: bool
    pending: bool


class SettingsView(BaseModel):
    revision: str
    fields: list[SettingField]
