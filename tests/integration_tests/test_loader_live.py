"""One live read through the Webcite API. Runs only when WEBCITE_API_KEY is set.

It reads a small public sample PDF in lite mode, which is charged per page
(https://webcite.co/pricing); a repeat within 24 hours is answered from the earlier read.
"""

from __future__ import annotations

import os

import pytest

from langchain_webcite import WebciteLoader

SAMPLE = "https://webcite.co/samples/number-checks/D04.pdf"

pytestmark = [
    pytest.mark.enable_socket,
    pytest.mark.skipif(not os.environ.get("WEBCITE_API_KEY"), reason="WEBCITE_API_KEY is not set"),
]


def test_loads_the_sample_pdf_page_by_page() -> None:
    loader = WebciteLoader(SAMPLE, mode="lite")
    docs = loader.load()
    response = loader.last_response
    assert response is not None
    assert response["state"] == "complete"
    assert len(docs) == len(response["units"]) >= 1
    assert [doc.metadata["page"] for doc in docs] == list(range(1, len(docs) + 1))
    for doc in docs:
        assert doc.page_content.strip()
        assert doc.metadata["source"] == SAMPLE
        assert doc.metadata["kind"] == "page"
        assert doc.metadata["state"] == "complete"
    print(
        {
            "documents": len(docs),
            "metadata": docs[0].metadata,
            "first_line": docs[0].page_content.splitlines()[0],
            "usage": response.get("usage"),
            "credits_used": (response.get("credit_usage") or {}).get("credits_used"),
        }
    )
