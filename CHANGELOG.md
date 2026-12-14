# Changelog

## 0.2.3 (14 December 2026)

- A source the API could not read (`snippet_source` of `grounding` or `fallback`) no longer has
  its model-written snippet shown as the passage; the snippet is used only when it was read from
  the page.

## 0.2.2 (13 December 2026)

- README: links to Webcite's measured benchmark results, and the retriever row no longer lists a
  stance field (source search returns none).

## 0.2.1 (9 December 2026)

- Verify and search tool text and retriever metadata include `deep_link`, which opens the cited
  passage, when the API returns one.
- Development installs resolve `webcite` from PyPI.

## 0.2.0 (9 December 2026)

- Added `WebciteLoader`, a LangChain document loader. It reads a PDF, scan, image, spreadsheet
  or office file from a local path or a direct URL through Webcite document extraction and
  returns one `Document` per page or sheet, or one per block with `split="element"`.
  Metadata carries `source`, `page`, `kind`, `index`, `extraction_method` and `state`, the
  API's `content_sha256`, `page_type`, `mode` and `operation_id` when returned, `asset_id` and
  `source_version_id` for an uploaded file, and `bbox` with the page geometry for a block.
- Added `WebciteExtractionError`, raised when Webcite answers that the document could not be
  read, with the API's `code` and `reason`.
- The tools, the toolkit and the retriever are unchanged.
