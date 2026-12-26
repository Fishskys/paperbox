"""Named connections for the existing embedding and rerank HTTP contracts."""
from typing import Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, SecretStr, field_validator


class Provider(BaseModel):
    model_config = ConfigDict(extra='forbid', hide_input_in_errors=True)

    name: str = Field(pattern=r'^\S+$')
    url: AnyHttpUrl
    model: str = Field(pattern=r'^\S+$')
    api_key: SecretStr = Field(default=SecretStr(''), repr=False)

    @field_validator('url')
    @classmethod
    def _base_url(cls, url: AnyHttpUrl) -> AnyHttpUrl:
        if url.username or url.password or url.query is not None or url.fragment is not None:
            raise ValueError('Use a service base URL without credentials, query or fragment')
        return url


class EmbeddingProvider(Provider):
    dimension: int = Field(gt=0, strict=True)
    health_mode: Literal['container', 'openai_compatible'] = 'container'
    send_title: bool = True


def select_provider[T: Provider](providers: list[T], name: str, kind: str) -> T | None:
    names = {item.name: item for item in providers}
    if len(names) != len(providers):
        raise ValueError(f'{kind}_PROVIDERS contains duplicate names')
    if name and name not in names:
        raise ValueError(f'{kind}_PROVIDER must name an entry in {kind}_PROVIDERS')
    return names.get(name)
