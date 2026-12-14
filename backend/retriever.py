from __future__ import annotations

import math
import re
from typing import Optional

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .corpus import DocumentStore
from .models import (
    ArchiveWarning,
    DocumentCategory,
    DocumentChunk,
    DocumentStatus,
    RetrievedChunk,
)

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does",
    "for", "from", "how", "i", "if", "in", "into", "is", "it", "its", "may",
    "me", "my", "of", "on", "or", "our", "should", "tell", "that", "the",
    "their", "them", "these", "this", "to", "us", "was", "we", "what",
    "when", "where", "which", "who", "will", "with", "would", "you", "your",
}

TOKEN_RE = re.compile(r"[a-z0-9]+(?:[./-][a-z0-9]+)*%?", re.IGNORECASE)


def tokenize(text: str) -> list[str]:
    """Domain-aware tokenizer keeping tax codes, percentages, and hyphenated terms."""
    raw_tokens = TOKEN_RE.findall(text.lower())
    tokens: list[str] = []
    for tok in raw_tokens:
        cleaned = tok.strip(".-/")
        if not cleaned or cleaned in STOPWORDS:
            continue
        tokens.append(cleaned)
        # Also emit stripped percentage/hyphen parts for partial recall
        if cleaned.endswith("%") and len(cleaned) > 1:
            tokens.append(cleaned[:-1])
        if "-" in cleaned:
            for part in cleaned.split("-"):
                if part and part not in STOPWORDS:
                    tokens.append(part)
    return tokens


class HybridRetriever:
    """BM25 + TF-IDF cosine hybrid retriever with Reciprocal Rank Fusion."""

    def __init__(self, store: DocumentStore) -> None:
        self.store = store
        self.chunks: list[DocumentChunk] = []
        self.tokenized_docs: list[list[str]] = []
        self.doc_freqs: dict[str, int] = {}
        self.doc_lens: np.ndarray = np.array([])
        self.avg_doc_len: float = 1.0
        self.vectorizer: Optional[TfidfVectorizer] = None
        self.tfidf_matrix = None
        self.rebuild_index()

    def rebuild_index(self) -> None:
        self.chunks = list(self.store.chunks)
        if not self.chunks:
            self.tokenized_docs = []
            self.doc_freqs = {}
            self.doc_lens = np.array([])
            self.avg_doc_len = 1.0
            self.vectorizer = None
            self.tfidf_matrix = None
            return

        indexed_texts = [
            f"{c.doc_title} | {c.section_path} | {c.text}" for c in self.chunks
        ]
        self.tokenized_docs = [tokenize(t) for t in indexed_texts]
        self.doc_freqs = {}
        for doc_tokens in self.tokenized_docs:
            for term in set(doc_tokens):
                self.doc_freqs[term] = self.doc_freqs.get(term, 0) + 1

        self.doc_lens = np.array([max(len(d), 1) for d in self.tokenized_docs], dtype=float)
        self.avg_doc_len = float(np.mean(self.doc_lens)) if len(self.doc_lens) else 1.0

        self.vectorizer = TfidfVectorizer(
            lowercase=True,
            ngram_range=(1, 2),
            sublinear_tf=True,
            token_pattern=r"(?u)\b[a-zA-Z0-9][a-zA-Z0-9%.+-]*\b",
        )
        self.tfidf_matrix = self.vectorizer.fit_transform(indexed_texts)

    def _compute_bm25(self, query_tokens: list[str], k1: float = 1.5, b: float = 0.75) -> np.ndarray:
        n_docs = len(self.tokenized_docs)
        scores = np.zeros(n_docs, dtype=float)
        if n_docs == 0 or not query_tokens:
            return scores

        for term in query_tokens:
            df = self.doc_freqs.get(term, 0)
            if df == 0:
                continue
            idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
            for idx, doc_tokens in enumerate(self.tokenized_docs):
                tf = doc_tokens.count(term)
                if tf == 0:
                    continue
                denom = tf + k1 * (1.0 - b + b * (self.doc_lens[idx] / self.avg_doc_len))
                scores[idx] += idf * ((tf * (k1 + 1.0)) / denom)
        return scores

    def _compute_vector_scores(self, query: str) -> np.ndarray:
        if self.vectorizer is None or self.tfidf_matrix is None or not self.chunks:
            return np.zeros(len(self.chunks), dtype=float)
        q_vec = self.vectorizer.transform([query])
        return cosine_similarity(q_vec, self.tfidf_matrix).flatten()

    def search(
        self,
        query: str,
        top_k: int = 5,
        category_filter: Optional[DocumentCategory] = None,
        include_archived_audit: bool = False,
    ) -> tuple[list[RetrievedChunk], list[ArchiveWarning]]:
        if not self.chunks:
            return [], []

        q_tokens = tokenize(query)
        bm25_raw = self._compute_bm25(q_tokens)
        vec_raw = self._compute_vector_scores(query)

        # Normalize raw scores safely to [0, 1] for interpretable relevance thresholds
        bm25_max = float(np.max(bm25_raw)) if len(bm25_raw) else 0.0
        bm25_norm = bm25_raw / bm25_max if bm25_max > 0 else np.zeros_like(bm25_raw)

        # Calibrate relevance using BM25, TF-IDF cosine, and query-term coverage
        # (prevents OOV queries with 1 generic shared word like "fee" from inflating TF-IDF cosine).
        unique_q_tokens = set(q_tokens)
        q_len = max(len(unique_q_tokens), 1)
        coverages = np.array(
            [
                len(unique_q_tokens & set(doc_tokens)) / q_len
                for doc_tokens in self.tokenized_docs
            ],
            dtype=float,
        )
        bm25_abs = np.tanh(bm25_raw / 6.0)
        vec_calibrated = np.clip(vec_raw * 2.2, 0.0, 1.0) * (0.35 + 0.65 * coverages)
        abs_relevance = (0.45 * bm25_abs + 0.35 * vec_calibrated + 0.20 * coverages) * (
            0.3 + 0.7 * np.minimum(1.0, coverages * 2.0)
        )

        def rank_subset(indices: list[int]) -> list[RetrievedChunk]:
            if not indices:
                return []
            bm25_sorted = sorted(indices, key=lambda i: bm25_raw[i], reverse=True)
            vec_sorted = sorted(indices, key=lambda i: vec_raw[i], reverse=True)
            bm25_rank = {idx: rank + 1 for rank, idx in enumerate(bm25_sorted)}
            vec_rank = {idx: rank + 1 for rank, idx in enumerate(vec_sorted)}

            scored: list[RetrievedChunk] = []
            for idx in indices:
                chunk = self.chunks[idx]
                b_score = float(bm25_raw[idx])
                v_score = float(vec_raw[idx])
                # Skip chunks with zero lexical and zero vector overlap
                if b_score <= 0.0 and v_score <= 0.01:
                    continue
                rrf = (1.0 / (40 + bm25_rank[idx])) + (1.0 / (40 + vec_rank[idx]))
                rel = float(min(1.0, abs_relevance[idx]))
                # Require meaningful signal rather than faint accidental overlap
                if rel < 0.08:
                    continue
                scored.append(
                    RetrievedChunk(
                        chunk=chunk,
                        bm25_score=round(b_score, 4),
                        vector_score=round(v_score, 4),
                        rrf_score=round(rrf, 5),
                        relevance_score=round(rel, 4),
                    )
                )

            scored.sort(
                key=lambda item: (item.relevance_score, item.rrf_score, bm25_norm[self.chunks.index(item.chunk)]),
                reverse=True,
            )
            return scored[:top_k]

        eligible_indices = [
            i
            for i, c in enumerate(self.chunks)
            if (include_archived_audit or c.is_currently_effective)
            and (category_filter is None or c.category == category_filter)
        ]
        results = rank_subset(eligible_indices)

        # Always run shadow check on non-effective docs to catch outdated/draft traps
        archived_indices = [
            i
            for i, c in enumerate(self.chunks)
            if (not c.is_currently_effective)
            and (category_filter is None or c.category == category_filter)
        ]
        archived_hits = rank_subset(archived_indices)

        warnings: list[ArchiveWarning] = []
        seen_doc_ids: set[str] = set()
        top_approved_score = results[0].relevance_score if results else 0.0

        for hit in archived_hits:
            c = hit.chunk
            if c.doc_id in seen_doc_ids:
                continue
            # Emit warning when archived/draft doc matches strongly or beats approved material
            if hit.relevance_score >= 0.25 or (
                hit.relevance_score >= 0.14 and hit.relevance_score >= top_approved_score
            ):
                seen_doc_ids.add(c.doc_id)
                doc_meta = self.store.get_document(c.doc_id)
                sup_by = doc_meta.superseded_by if doc_meta else None
                if c.status == DocumentStatus.DRAFT:
                    msg = (
                        f"Unapproved draft '{c.doc_title}' ({c.version}) matches this topic "
                        f"but is NOT approved for client advice or distribution."
                    )
                elif c.status == DocumentStatus.SUPERSEDED:
                    replacement = f" by {sup_by}" if sup_by else ""
                    msg = (
                        f"Superseded document '{c.doc_title}' ({c.version}) was replaced{replacement} "
                        f"and excluded from grounding."
                    )
                else:
                    msg = (
                        f"Expired document '{c.doc_title}' ({c.version}, expired {c.expiry_date}) "
                        f"matches this query and was excluded from grounding."
                    )
                warnings.append(
                    ArchiveWarning(
                        doc_id=c.doc_id,
                        doc_title=c.doc_title,
                        version=c.version,
                        status=c.status,
                        superseded_by=sup_by,
                        section_path=c.section_path,
                        relevance_score=hit.relevance_score,
                        message=msg,
                    )
                )

        return results, warnings
