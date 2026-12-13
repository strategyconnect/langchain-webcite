# langchain-webcite

Webcite ([webcite.co](https://webcite.co)) reads documents, checks every claim against sources, and cites the exact evidence. It turns PDFs, scans, spreadsheets and office files into Markdown with page and cell positions, binds each citation to the quoted passage, and checks figures and numbers. This package provides a LangChain document loader, tools and a retriever for the [Webcite API](https://webcite.co/api-docs). Webcite (webcite.co) is an API and MCP server, not the WebCite archive at webcitation.org. The API key is read from the `WEBCITE_API_KEY` environment variable.

## Install

```bash
pip install langchain-webcite
export WEBCITE_API_KEY=...   # create one at https://webcite.co/api-keys
```

Python 3.10 or newer. Depends on `langchain-core` and the official
[`webcite`](https://github.com/strategyconnect/webcite-python) Python SDK.

## First call

```python
from langchain_webcite import WebciteVerifyClaimTool

tool = WebciteVerifyClaimTool(max_citations=2)
print(tool.invoke({"claim": "The Great Wall of China is visible from the Moon with the naked eye."}))
```

Output, rendered from the response recorded from the API on 24 November 2026
([webcite.co/samples/claim-great-wall.json](https://webcite.co/samples/claim-great-wall.json)),
shortened here:

```json
{"claim": "The Great Wall of China is visible from the Moon with the naked eye.",
 "verdict": "contradicted",
 "summary": "The claim that the Great Wall of China is visible from the Moon with the naked eye is false ...",
 "citations": [{"id": "1", "url": "https://www.nasa.gov/image-article/great-wall/", "title": "nasa.gov",
   "stance": "contradicts",
   "passage": "... Despite myths to the contrary, the wall isn't visible from the moon, ..."}, ...],
 "credits": 4}
```

Pass `source_urls` to check the claim against specific pages instead of searching the web.
When the tool is called by a model (with a `ToolCall`), the full API response is attached as the
`ToolMessage` artifact, so nothing is lost when the model only sees the compact text.

A verification costs 4 credits. Pricing: the Free plan is $0 with 100 credits, renewing every 30 days while credits remain. Builder is $20 per month with 500 credits per month and $0.04 per additional credit. See [webcite.co/pricing](https://webcite.co/pricing).

## Document loader

`WebciteLoader` reads a PDF, scan, image, spreadsheet or office file through Webcite and returns
LangChain `Document` objects, one per page or sheet. Each one carries the page number and the
fields a citation needs.

```python
from langchain_webcite import WebciteLoader

loader = WebciteLoader("https://webcite.co/samples/number-checks/D04.pdf", mode="lite")
docs = loader.load()

print(len(docs))
print(docs[0].metadata)
print(docs[0].page_content[:120])
print(loader.last_response["usage"])
```

Output from a run against the API on 9 December 2026 (the operation id is shortened):

```text
3
{'source': 'https://webcite.co/samples/number-checks/D04.pdf', 'page': 1, 'kind': 'page', 'index': 1, 'extraction_method': 'ocr', 'page_type': 'table', 'mode': 'lite', 'state': 'complete', 'operation_id': 'ff24df74-...'}
# Halvering Payroll Systems: board pack summary

*Prepared by management for the board meeting of 5 March 2026. Figures
{'credits': 0.1551, 'pages': 3, 'page_charges': [{'page': 1, 'page_type': 'table', 'credits': 0.0741}, {'page': 2, 'page_type': 'table', 'credits': 0.0673}, {'page': 3, 'page_type': 'complex_text', 'credits': 0.0137}]}
```

`file_path` is a local path or a direct URL. A URL is read by Webcite directly. A local file is
uploaded first, which is free, and its Documents also carry `asset_id` and `source_version_id`.
`page` is the 1-based page number Webcite returns, and `sheet` names the tab for a workbook.
`mode="lite"` is the faster, lower-cost read and `mode="standard"` the higher-accuracy read.
Extraction is one request that returns when every page is read, charged per page; the receipt
is on `loader.last_response["usage"]`.

Pass `split="element"` for one Document per block on the page (title, text, table, picture and
so on), each with its bounding box:

```python
loader = WebciteLoader("D04.pdf", mode="lite", split="element")
docs = loader.load()
print(len(docs))
print(docs[0].metadata)
```

Recorded on 9 December 2026 from a local copy of the same file, saved one folder up, so `source`
reads `../sample/D04.pdf` (ids shortened):

```text
28
{'source': '../sample/D04.pdf', 'page': 1, 'kind': 'page', 'index': 1, 'extraction_method': 'ocr', 'page_type': 'table', 'mode': 'lite', 'asset_id': '12293fa8-...', 'source_version_id': 'd94c4c27-...', 'state': 'complete', 'operation_id': '7f522011-...', 'coordinate_system': 'normalized-top-left-v1', 'page_width': 595, 'page_height': 842, 'rotation': 0, 'element_index': 0, 'element_type': 'title', 'bbox': [0.10120248414218984, 0.07279869723808455, 0.687394154293887, 0.09260511048792942]}
```

`bbox` is `[x0, y0, x1, y1]` as fractions of the page width and height, with the origin at the
top left. A page that comes back without blocks stays one Document.

A document Webcite could not read raises `WebciteExtractionError` with the API's `code` and
`reason`. A partial read returns the pages that were read, sets `state` to `partial` in their
metadata and warns with the pages that were left out.

To split the pages for indexing, pass them to a text splitter; page metadata stays on every
chunk. Continuing from the first example (`pip install langchain-text-splitters`):

```python
from langchain_text_splitters import RecursiveCharacterTextSplitter

chunks = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=80).split_documents(docs)
print(len(chunks), chunks[-1].metadata["page"])
```

```text
10 3
```

## Measured results

- [Citation-resolves benchmark](https://webcite.co/benchmarks/citation-resolves): four AI models with web search wrote short reports carrying 1,266 citations on 7 December 2026. 1,004 opened as readable text, 4 were dead links, and 441 opened on a page that stated every fact in the sentence it was cited for.
- [Number-check benchmark](https://webcite.co/benchmarks/number-checks): a published set of 40 PDFs with 45 planted errors. The document check flagged 3 of 45 on 7 December 2026 and 45 of 45 on 8 December, after a fix. Webcite wrote the documents and wrote the checks after seeing them; the PDFs, answer key and scoring script are public.
- [Citation accuracy benchmark](https://webcite.co/benchmarks/citation-accuracy): 448 labelled citations for testing whether a quote is in its source.
- In its own full run, Webcite scored 91.74 overall on [ParseBench 2](https://webcite.co/benchmarks), the public document parsing benchmark.

## Who makes Webcite

Webcite is built by StrategyConnect (StrategyConnect FZCO, Dubai). Marvin and Webcite are both products of StrategyConnect. [Marvin](https://consultmarvin.com) is the team's strategy agent harness. Webcite is the evidence layer.

## What is in the package

| Class | Kind | What it does | Credits |
|---|---|---|---|
| `WebciteLoader` | Document loader | Reads a PDF, scan, image, spreadsheet or office file from a path or URL into `Document`s, one per page or per block, with page, state and bounding-box metadata | Per page, at cost |
| `WebciteVerifyClaimTool` | Tool | Checks a claim and returns a verdict, a summary and citations with the page URL, stance, the source passage and, when available, a `deep_link` that opens the passage | 4 per claim |
| `WebciteSearchSourcesTool` | Tool | Finds sources for a query, with the matching passage | 2 per search |
| `WebciteExtractDocumentTool` | Tool | Reads a PDF, scan, image, spreadsheet or office file at a URL into Markdown | Per page, at cost |
| `WebciteRetriever` | Retriever | Source search as LangChain `Document`s (passage as content; URL, title and, when available, a `deep_link` that opens the passage as metadata). For a stance on a claim, use `WebciteVerifyClaimTool` | 2 per query |
| `WebciteToolkit` | Toolkit | The three tools sharing one client | |

## Use the tools in an agent

```python
from langchain.agents import create_agent
from langchain_webcite import WebciteToolkit

agent = create_agent(
    "anthropic:claude-sonnet-5",
    tools=WebciteToolkit().get_tools(),
    system_prompt="Check each claim with webcite_verify_claim and cite the URLs it returns.",
)
agent.invoke({"messages": [{"role": "user", "content": "Can you see the Great Wall from the Moon?"}]})
```

## Parse a document to Markdown

```python
from langchain_webcite import WebciteExtractDocumentTool

tool = WebciteExtractDocumentTool()          # mode="lite" for the faster, cheaper read
print(tool.invoke({"url": "https://www.irs.gov/pub/irs-pdf/fw9.pdf"}))
```

The first line is a JSON header; the Markdown follows. Recorded output for page 1 of the form
([webcite.co/samples/doc-irs-w9.json](https://webcite.co/samples/doc-irs-w9.json)):

```text
{"state": "complete", "pages": 1, "credits": 0.4966}

Form **W-9**
(Rev. March 2024)
...
```

Check `state`: anything other than `complete` comes with a `reason` naming what was not read.
Long documents are cut at `max_chars` (50,000 by default) and the header says so.

## Retrieve sources

```python
from langchain_webcite import WebciteRetriever

retriever = WebciteRetriever(k=3)
for doc in retriever.invoke("Apple total net sales fiscal 2024"):
    print(doc.metadata["url"], doc.page_content[:80])
```

## Configuration

Every class takes an optional `client`, a `webcite.Webcite` instance. Without one it creates
`Webcite()`, which reads `WEBCITE_API_KEY` (and `WEBCITE_API_URL` if set). Pass your own client to
set a timeout, retries or a custom `httpx` client:

```python
from webcite import Webcite
from langchain_webcite import WebciteToolkit

tools = WebciteToolkit(client=Webcite(timeout=120, max_retries=2)).get_tools()
```

The same capabilities are also available to any MCP client from the hosted server at
`https://api.webcite.co/mcp` (OAuth or API key).

## Development

```bash
make install   # uv sync --all-groups
make check     # ruff, mypy, pytest
make build     # wheel and sdist in dist/
```

Tests run the LangChain standard tool and retriever tests (`langchain-tests`) and the loader
tests against recorded API responses in `tests/fixtures`, with sockets disabled. One test in
`tests/integration_tests` reads a 3-page sample PDF through the live API; it runs only when
`WEBCITE_API_KEY` is set and is charged for those pages. Examples are in [`examples/`](examples).

## Links

- [Webcite API reference](https://webcite.co/api-docs)
- [Webcite Python SDK](https://github.com/strategyconnect/webcite-python)
- Support: support@webcite.co

MIT licensed.
