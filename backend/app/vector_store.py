from pathlib import Path
import re
from typing import Any
from uuid import uuid4

from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings

from .config import settings


class VectorStoreService:
    def __init__(self) -> None:
        self.embedding = OpenAIEmbeddings(model=settings.embedding_model, api_key=settings.openai_api_key)
        self.store = Chroma(
            collection_name="collab_qa_docs",
            embedding_function=self.embedding,
            persist_directory=str(settings.vectorstore_dir),
        )
        self.splitter = RecursiveCharacterTextSplitter(chunk_size=1200, chunk_overlap=150)

    def ingest_text(self, doc_id: str, source_path: Path, text: str, metadata: dict[str, Any] | None = None) -> int:
        chunks = self.splitter.split_text(text)
        metadata = metadata or {}
        docs = [
            Document(
                page_content=chunk,
                metadata={
                    "doc_id": doc_id,
                    "chunk_id": str(uuid4()),
                    "source": str(source_path),
                    **metadata,
                },
            )
            for chunk in chunks
        ]
        if docs:
            self.store.add_documents(docs)
        return len(docs)

    def similarity_search(
        self,
        query: str,
        top_k: int = 4,
        metadata_filter: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        found = self.store.similarity_search_with_score(query, k=top_k, filter=metadata_filter)
        out: list[dict[str, Any]] = []
        for doc, score in found:
            out.append(
                {
                    "doc_id": doc.metadata.get("doc_id", ""),
                    "chunk_id": doc.metadata.get("chunk_id", ""),
                    "text": doc.page_content,
                    "score": float(score),
                    "source": doc.metadata.get("source", ""),
                    "user_id": doc.metadata.get("user_id", ""),
                    "source_type": doc.metadata.get("source_type", ""),
                    "filename": doc.metadata.get("filename", ""),
                    "content_hash": doc.metadata.get("content_hash", ""),
                    "visibility_scope": doc.metadata.get("visibility_scope", ""),
                    "owner_role": doc.metadata.get("owner_role", ""),
                }
            )
        return out

    def hybrid_search(
        self,
        query: str,
        top_k: int = 4,
        metadata_filter: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        semantic_hits = self.similarity_search(query=query, top_k=max(8, top_k * 3), metadata_filter=metadata_filter)
        keyword_hits = self.keyword_search(query=query, top_k=max(8, top_k * 3), metadata_filter=metadata_filter)

        combined: dict[str, dict[str, Any]] = {}

        for hit in semantic_hits:
            key = str(hit.get("chunk_id") or hit.get("doc_id"))
            item = dict(hit)
            item["semantic_component"] = max(0.0, 1.0 / (1.0 + float(hit.get("score", 0.0))))
            item["keyword_component"] = 0.0
            combined[key] = item

        for hit in keyword_hits:
            key = str(hit.get("chunk_id") or hit.get("doc_id"))
            if key in combined:
                combined[key]["keyword_component"] = max(
                    combined[key].get("keyword_component", 0.0),
                    float(hit.get("keyword_score", 0.0)),
                )
            else:
                item = dict(hit)
                item["semantic_component"] = 0.0
                item["keyword_component"] = float(hit.get("keyword_score", 0.0))
                combined[key] = item

        ranked = self._rerank_results(query=query, hits=list(combined.values()))
        return ranked[:top_k]

    def keyword_search(
        self,
        query: str,
        top_k: int = 8,
        metadata_filter: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        payload = self.store.get(where=metadata_filter, include=["documents", "metadatas"])
        docs = payload.get("documents") or []
        metas = payload.get("metadatas") or []
        tokens = [tok for tok in re.findall(r"[a-z0-9]+", query.lower()) if len(tok) > 1]
        if not tokens:
            return []

        out: list[dict[str, Any]] = []
        for text, meta in zip(docs, metas):
            if not isinstance(meta, dict):
                continue
            lowered = (text or "").lower()
            overlap = sum(lowered.count(tok) for tok in tokens)
            if overlap <= 0:
                continue
            out.append(
                {
                    "doc_id": meta.get("doc_id", ""),
                    "chunk_id": meta.get("chunk_id", ""),
                    "text": text or "",
                    "score": 0.0,
                    "keyword_score": float(overlap),
                    "source": meta.get("source", ""),
                    "user_id": meta.get("user_id", ""),
                    "source_type": meta.get("source_type", ""),
                    "filename": meta.get("filename", ""),
                    "content_hash": meta.get("content_hash", ""),
                    "visibility_scope": meta.get("visibility_scope", ""),
                    "owner_role": meta.get("owner_role", ""),
                }
            )

        out.sort(key=lambda item: item.get("keyword_score", 0.0), reverse=True)
        return out[:top_k]

    def has_embedding_for_hash(self, content_hash: str, visibility_scope: str, user_id: str | None = None) -> bool:
        clauses: list[dict[str, Any]] = [
            {"content_hash": content_hash},
            {"visibility_scope": visibility_scope},
        ]
        if user_id and visibility_scope == "private":
            clauses.append({"user_id": user_id})
        where: dict[str, Any] = {"$and": clauses}
        found = self.store.get(where=where, include=["metadatas"])
        ids = found.get("ids") or []
        return len(ids) > 0

    def _rerank_results(self, query: str, hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
        tokens = {tok for tok in re.findall(r"[a-z0-9]+", query.lower()) if len(tok) > 1}
        for item in hits:
            text = str(item.get("text", "")).lower()
            overlap = 0.0
            if tokens:
                overlap = float(sum(1 for tok in tokens if tok in text)) / float(len(tokens))
            semantic_component = float(item.get("semantic_component", 0.0))
            keyword_component = float(item.get("keyword_component", 0.0))
            rerank_score = 0.55 * semantic_component + 0.30 * keyword_component + 0.15 * overlap
            item["rerank_score"] = rerank_score

        hits.sort(key=lambda item: float(item.get("rerank_score", 0.0)), reverse=True)
        return hits

    def delete_document_chunks(self, doc_id: str) -> None:
        payload = self.store.get(where={"doc_id": doc_id}, include=["metadatas"])
        ids = payload.get("ids") or []
        if ids:
            self.store.delete(ids=ids)


vector_service = VectorStoreService()
