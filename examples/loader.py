"""Load a PDF through Webcite as LangChain Documents, then split it for indexing.

Install: pip install langchain-webcite langchain-text-splitters
Run:     WEBCITE_API_KEY=... python examples/loader.py
"""

from langchain_text_splitters import RecursiveCharacterTextSplitter

from langchain_webcite import WebciteLoader

loader = WebciteLoader("https://webcite.co/samples/number-checks/D04.pdf", mode="lite")
docs = loader.load()

print(len(docs))
print(docs[0].metadata)
print(docs[0].page_content[:120])
print(loader.last_response["usage"])

chunks = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=80).split_documents(docs)
print(len(chunks), chunks[-1].metadata["page"])
