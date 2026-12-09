"""A LangChain document loader over Webcite document extraction."""

from __future__ import annotations

import os
import warnings
from collections.abc import Iterator, Mapping
from typing import Any, Literal

from langchain_core.document_loaders import BaseLoader
from langchain_core.documents import Document
from webcite import Webcite, WebciteError
from webcite.types import ExtractResponse


class WebciteExtractionError(WebciteError):
    """Webcite answered, and the document could not be read.

    ``code`` is the API's stable classification (for example ``source_encrypted`` or
    ``unsupported_format``), ``reason`` its free-text cause, ``state`` the extraction state
    and ``operation_id`` the identifier to quote to support.
    """

    def __init__(self, source: str, response: Mapping[str, Any]) -> None:
        self.state = response.get("state")
        self.reason = response.get("reason")
        self.operation_id = response.get("operation_id")
        code = response.get("code")
        super().__init__(
            f"Webcite could not read {source}: state={self.state}, code={code}, "
            f"reason={self.reason}, operation_id={self.operation_id}",
            code=code,
            doc_url="https://webcite.co/api-docs/extraction",
            body=dict(response),
        )


def _present(**fields: Any) -> dict[str, Any]:
    return {key: value for key, value in fields.items() if value is not None}


def _lost_parts(response: Mapping[str, Any]) -> str:
    parts = [
        f"{part.get('kind')} {part.get('index')} ({part.get('code') or part.get('reason')})"
        for part in response.get("lost") or []
    ]
    return ", ".join(parts) or str(response.get("reason") or response.get("code"))


class WebciteLoader(BaseLoader):
    """Load a PDF, scan, image, spreadsheet or office file through Webcite as Documents.

    ``file_path`` is a local path or a direct URL. A local file is uploaded first (free) and
    read by its asset id; a URL is read by Webcite directly. Extraction is one request that
    returns when every page is read, charged per page (https://webcite.co/pricing).

    ``split="page"`` gives one Document per page or sheet. ``split="element"`` gives one
    Document per block on the page (text, title, table, picture, ...) with its ``bbox``.

    Metadata on every Document: ``source``, the unit's ``provenance`` (``page`` is the
    1-based page number, ``sheet`` the workbook tab), ``kind``, ``index``,
    ``extraction_method`` and the document ``state``; ``content_sha256``, ``page_type``,
    ``mode`` and ``operation_id`` when the API returns them; ``asset_id`` and
    ``source_version_id`` for an uploaded file. The full response of the last read, with the
    ``usage`` receipt, is kept on ``last_response``.
    """

    def __init__(
        self,
        file_path: str | os.PathLike[str],
        *,
        api_key: str | None = None,
        client: Webcite | None = None,
        mode: Literal["standard", "lite"] | None = None,
        split: Literal["page", "element"] = "page",
    ) -> None:
        self.file_path = os.fspath(file_path)
        self.client = client if client is not None else Webcite(api_key)
        self.mode = mode
        self.split = split
        self.last_response: ExtractResponse | None = None

    def _extract(self) -> tuple[ExtractResponse, dict[str, Any]]:
        if self.file_path.startswith(("http://", "https://")):
            return self.client.extract(asset_url=self.file_path, mode=self.mode), {}
        asset = self.client.upload(self.file_path)["data"]
        stored = _present(
            asset_id=asset.get("asset_id"), source_version_id=asset.get("source_version_id")
        )
        return self.client.extract(asset["asset_id"], mode=self.mode), stored

    def lazy_load(self) -> Iterator[Document]:
        response, stored = self._extract()
        self.last_response = response
        state = response.get("state")
        if state in ("error", "unsupported"):
            raise WebciteExtractionError(self.file_path, response)
        if state == "partial":
            warnings.warn(
                f"Webcite read {self.file_path} partially; not read: {_lost_parts(response)}",
                stacklevel=2,
            )
        shared = {
            **stored,
            **_present(state=state, operation_id=response.get("operation_id")),
        }
        for unit in response.get("units") or []:
            yield from self._documents(unit, shared)

    def _documents(self, unit: Mapping[str, Any], shared: Mapping[str, Any]) -> Iterator[Document]:
        metadata = {
            "source": self.file_path,
            **(unit.get("provenance") or {}),
            **_present(
                kind=unit.get("kind"),
                index=unit.get("index"),
                extraction_method=unit.get("extraction_method"),
                content_sha256=unit.get("content_sha256"),
                page_type=(unit.get("reader") or {}).get("page_type"),
                mode=unit.get("mode"),
                unit_state=unit.get("state"),
                unit_reason=unit.get("reason"),
            ),
            **shared,
        }
        elements = unit.get("elements") or []
        if self.split == "element" and elements:
            geometry = unit.get("geometry") or {}
            page = _present(
                coordinate_system=geometry.get("coordinateSystem"),
                page_width=geometry.get("width"),
                page_height=geometry.get("height"),
                rotation=geometry.get("rotation"),
            )
            for position, element in enumerate(elements):
                block = _present(
                    element_index=position,
                    element_type=element.get("type"),
                    bbox=element.get("bbox"),
                    description=element.get("description"),
                )
                yield Document(
                    page_content=str(element.get("markdown") or ""),
                    metadata={**metadata, **page, **block},
                )
        elif unit.get("text"):
            yield Document(page_content=str(unit["text"]), metadata=metadata)
