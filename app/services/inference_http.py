"""Shared HTTP conventions for external embedding and reranking services."""

from urllib.parse import quote


def model_path(model: str) -> str:
    return "/v1/models/" + quote(model, safe="/")


def auth_headers(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"} if key else {}
