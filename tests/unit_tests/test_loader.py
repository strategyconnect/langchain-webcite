from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
import webcite
from webcite import Webcite

from langchain_webcite import WebciteExtractionError, WebciteLoader
from tests.conftest import RecordedApi, load

W9 = "https://www.irs.gov/pub/irs-pdf/fw9.pdf"
UPLOADED = {
    "asset_id": "asset-1",
    "asset_url": "evidence://asset-1",
    "source_version_id": "version-1",
    "filename": "w9.pdf",
    "size": 8,
}


def client_answering(answer: Callable[[httpx.Request], httpx.Response]) -> Webcite:
    return Webcite("test-key", http_client=httpx.Client(transport=httpx.MockTransport(answer)))


def client_returning(body: dict[str, Any], status: int = 201) -> Webcite:
    return client_answering(lambda _: httpx.Response(status, json=body))


def test_url_gives_one_document_per_page(client: Webcite, api: RecordedApi) -> None:
    docs = WebciteLoader(W9, client=client).load()
    assert len(docs) == 1
    assert docs[0].page_content.startswith("Form **W-9**")
    assert docs[0].metadata == {
        "source": W9,
        "page": 1,
        "kind": "page",
        "index": 1,
        "extraction_method": "ocr",
        "page_type": "form",
        "state": "complete",
    }
    assert api.paths == ["/api/v1/extract"]
    assert api.bodies[0] == {"asset_url": W9}


def test_mode_is_sent_when_set(client: Webcite, api: RecordedApi) -> None:
    WebciteLoader(W9, client=client, mode="lite").load()
    assert api.bodies[0] == {"asset_url": W9, "mode": "lite"}


def test_element_split_gives_one_document_per_block_with_its_box(client: Webcite) -> None:
    unit = load("doc-irs-w9.json")["units"][0]
    docs = WebciteLoader(W9, client=client, split="element").load()
    assert len(docs) == len(unit["elements"]) == 45
    title = docs[1]
    assert title.page_content == "# Request for Taxpayer Identification Number and Certification"
    assert title.metadata["source"] == W9
    assert title.metadata["page"] == 1
    assert title.metadata["element_type"] == "title"
    assert title.metadata["element_index"] == 1
    assert title.metadata["bbox"] == unit["elements"][1]["bbox"]
    assert title.metadata["coordinate_system"] == "normalized-top-left-v1"
    assert title.metadata["page_width"] == 611.976
    assert title.metadata["page_height"] == 791.968
    assert title.metadata["rotation"] == 0


def test_element_split_keeps_a_page_that_has_no_elements() -> None:
    unit = {
        "kind": "page",
        "index": 1,
        "text": "Plain page",
        "provenance": {"page": 1},
        "extraction_method": "text_layer",
    }
    client = client_returning({"state": "complete", "units": [unit]})
    docs = WebciteLoader(W9, client=client, split="element").load()
    assert [d.page_content for d in docs] == ["Plain page"]
    assert "bbox" not in docs[0].metadata


def test_unit_fields_become_metadata() -> None:
    unit = {
        "kind": "sheet",
        "index": 2,
        "text": "a,b\n1,2",
        "provenance": {"sheet": "Q3", "range": "A1:B2"},
        "extraction_method": "spreadsheet_cells",
        "content_sha256": "ab12",
        "mode": "lite",
    }
    body = {"state": "complete", "operation_id": "op-9", "units": [unit]}
    docs = WebciteLoader("https://example.org/book.xlsx", client=client_returning(body)).load()
    assert docs[0].metadata == {
        "source": "https://example.org/book.xlsx",
        "sheet": "Q3",
        "range": "A1:B2",
        "kind": "sheet",
        "index": 2,
        "extraction_method": "spreadsheet_cells",
        "content_sha256": "ab12",
        "mode": "lite",
        "state": "complete",
        "operation_id": "op-9",
    }


def test_local_file_is_uploaded_then_extracted(tmp_path: Path) -> None:
    file = tmp_path / "w9.pdf"
    file.write_bytes(b"%PDF-1.7")
    seen: list[tuple[str, bytes]] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, request.content))
        if request.url.path == "/api/v1/upload":
            return httpx.Response(200, json={"successCode": 200, "data": UPLOADED})
        return httpx.Response(201, json=load("doc-irs-w9.json"))

    docs = WebciteLoader(file, client=client_answering(answer)).load()
    assert [path for path, _ in seen] == ["/api/v1/upload", "/api/v1/extract"]
    assert b"%PDF-1.7" in seen[0][1]
    assert b'filename="w9.pdf"' in seen[0][1]
    assert json.loads(seen[1][1]) == {"asset_id": "asset-1"}
    assert docs[0].metadata["source"] == str(file)
    assert docs[0].metadata["asset_id"] == "asset-1"
    assert docs[0].metadata["source_version_id"] == "version-1"
    assert docs[0].metadata["page"] == 1


def test_lazy_load_sends_nothing_until_iterated(client: Webcite, api: RecordedApi) -> None:
    documents = WebciteLoader(W9, client=client).lazy_load()
    assert api.paths == []
    assert next(iter(documents)).metadata["page"] == 1
    assert api.paths == ["/api/v1/extract"]


async def test_aload_returns_the_same_documents(client: Webcite) -> None:
    loader = WebciteLoader(W9, client=client)
    assert await loader.aload() == loader.load()


def test_last_response_keeps_the_usage_receipt(client: Webcite) -> None:
    loader = WebciteLoader(W9, client=client)
    assert loader.last_response is None
    loader.load()
    assert loader.last_response is not None
    assert loader.last_response["usage"]["credits"] == 0.4966


@pytest.mark.parametrize("state", ["error", "unsupported"])
def test_a_read_that_returned_nothing_raises_with_code_and_reason(state: str) -> None:
    body = {
        "state": state,
        "code": "source_encrypted",
        "reason": "extraction_failed:File is password-protected",
        "operation_id": "op-7",
        "units": [],
    }
    with pytest.raises(WebciteExtractionError) as raised:
        WebciteLoader(W9, client=client_returning(body)).load()
    error = raised.value
    assert error.state == state
    assert error.code == "source_encrypted"
    assert error.reason == "extraction_failed:File is password-protected"
    assert error.operation_id == "op-7"
    for part in (W9, "source_encrypted", "File is password-protected", "op-7"):
        assert part in str(error)


def test_partial_read_returns_the_pages_that_were_read_and_warns() -> None:
    read = {
        "kind": "page",
        "index": 1,
        "text": "Page one",
        "provenance": {"page": 1},
        "extraction_method": "text_layer",
    }
    lost = {
        "kind": "page",
        "index": 2,
        "text": "",
        "provenance": {"page": 2},
        "extraction_method": "none",
        "state": "unreadable",
        "reason": "the page could not be read",
    }
    body = {
        "state": "partial",
        "complete": False,
        "code": "partial_extraction",
        "reason": "partial_extraction",
        "lost": [
            {
                "kind": "page",
                "index": 2,
                "state": "unreadable",
                "reason": "the page could not be read",
                "code": "extraction_error",
            }
        ],
        "units": [read, lost],
    }
    with pytest.warns(UserWarning, match="page 2"):
        docs = WebciteLoader(W9, client=client_returning(body)).load()
    assert [d.page_content for d in docs] == ["Page one"]
    assert docs[0].metadata["state"] == "partial"


def test_a_partly_read_page_says_so_in_its_metadata() -> None:
    unit = {
        "kind": "page",
        "index": 1,
        "text": "Half a page",
        "provenance": {"page": 1},
        "extraction_method": "ocr",
        "state": "partial",
        "reason": "the page could not be read",
    }
    body = {"state": "partial", "complete": False, "code": "partial_extraction", "units": [unit]}
    with pytest.warns(UserWarning):
        docs = WebciteLoader(W9, client=client_returning(body)).load()
    assert docs[0].metadata["unit_state"] == "partial"
    assert docs[0].metadata["unit_reason"] == "the page could not be read"


def test_api_errors_are_raised_as_the_sdk_raises_them() -> None:
    refused = {"statusCode": 401, "message": "Unauthorized", "error": "Unauthorized"}
    with pytest.raises(webcite.AuthenticationError):
        WebciteLoader(W9, client=client_returning(refused, status=401)).load()


def test_api_key_argument_is_used(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("WEBCITE_API_KEY", raising=False)
    assert WebciteLoader(W9, api_key="arg-key").client._config.api_key == "arg-key"


def test_reads_key_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WEBCITE_API_KEY", "env-key")
    assert WebciteLoader(W9).client._config.api_key == "env-key"


def test_missing_key_fails_with_the_action_to_take(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("WEBCITE_API_KEY", raising=False)
    with pytest.raises(webcite.AuthenticationError, match="WEBCITE_API_KEY"):
        WebciteLoader(W9)
