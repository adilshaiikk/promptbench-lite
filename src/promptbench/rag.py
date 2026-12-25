"""Pure-stdlib RAG evaluation: chunking, TF-IDF retrieval, Precision@K, Recall@K, MRR, and faithfulness."""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from .core import DataError

_STOPWORDS = frozenset({
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
    "in", "on", "at", "to", "for", "of", "and", "or", "with", "by", "as",
    "it", "its", "this", "that", "these", "those", "from", "can", "may",
})


@dataclass(frozen=True)
class DocumentChunk:
    """A chunk of text extracted from a document."""

    chunk_id: str
    source: str
    text: str


@dataclass(frozen=True)
class RAGCase:
    """A single RAG evaluation case."""

    id: str
    question: str
    relevant_chunk_ids: tuple[str, ...] = ()
    expected_keywords: tuple[str, ...] = ()
    expected_facts: tuple[str, ...] = ()
    answer: str | None = None


@dataclass(frozen=True)
class RAGEvalResult:
    """Evaluation metrics for a single RAG query."""

    id: str
    question: str
    answer: str
    retrieved_ids: tuple[str, ...]
    precision_at_k: float | None
    recall_at_k: float | None
    reciprocal_rank: float | None
    keyword_precision: float | None
    context_recall: float | None
    faithfulness: float | None
    is_faithful: bool

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["retrieved_ids"] = list(self.retrieved_ids)
        return payload


def tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokenizer."""
    return re.findall(r"[a-z0-9]+", str(text).lower())


def _index_tokens(text: str) -> list[str]:
    tokens = tokenize(text)
    filtered = [tok for tok in tokens if tok not in _STOPWORDS]
    return filtered or tokens


def _content_tokens(text: str) -> set[str]:
    return {tok for tok in tokenize(text) if tok not in _STOPWORDS}


def chunk_text(
    text: str,
    source: str,
    chunk_size: int = 60,
    overlap: int = 15,
) -> list[DocumentChunk]:
    """Split text into word-based overlapping chunks."""
    if isinstance(chunk_size, bool) or not isinstance(chunk_size, int) or chunk_size < 1:
        raise ValueError("chunk_size must be a positive integer")
    if isinstance(overlap, bool) or not isinstance(overlap, int) or overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be a non-negative integer smaller than chunk_size")
    words = str(text).split()
    if not words:
        return []
    chunks: list[DocumentChunk] = []
    step = chunk_size - overlap
    idx = 0
    chunk_num = 0
    while idx < len(words):
        segment = " ".join(words[idx : idx + chunk_size])
        chunks.append(DocumentChunk(chunk_id=f"{source}#chunk-{chunk_num}", source=source, text=segment))
        if idx + chunk_size >= len(words):
            break
        chunk_num += 1
        idx += step
    return chunks


def _cosine_similarity(a: Mapping[str, float], b: Mapping[str, float]) -> float:
    common = set(a) & set(b)
    if not common:
        return 0.0
    dot = sum(a[k] * b[k] for k in common)
    norm_a = math.sqrt(sum(v * v for v in a.values()))
    norm_b = math.sqrt(sum(v * v for v in b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class TfidfRetriever:
    """Pure-Python TF-IDF cosine-similarity retriever."""

    def __init__(self) -> None:
        self.chunks: list[DocumentChunk] = []
        self._idf: dict[str, float] = {}
        self._vectors: list[dict[str, float]] = []

    def add_chunks(self, chunks: Iterable[DocumentChunk]) -> int:
        added = list(chunks)
        if not added:
            return 0
        self.chunks.extend(added)
        self._rebuild_index()
        return len(added)

    def add_raw_document(
        self,
        source: str,
        text: str,
        chunk_size: int = 60,
        overlap: int = 15,
    ) -> int:
        """Chunk a raw document string and index it."""
        return self.add_chunks(chunk_text(text, source=source, chunk_size=chunk_size, overlap=overlap))

    def add_documents(
        self,
        docs_dir: str | Path,
        chunk_size: int = 60,
        overlap: int = 15,
    ) -> int:
        """Load all .txt and .md files from a directory and index them."""
        directory = Path(docs_dir)
        if not directory.is_dir():
            raise DataError(f"Documents directory not found: {directory}")
        new_chunks: list[DocumentChunk] = []
        for path in sorted(directory.glob("*")):
            if path.suffix.lower() in {".txt", ".md"} and path.is_file():
                text = path.read_text(encoding="utf-8")
                new_chunks.extend(chunk_text(text, source=path.name, chunk_size=chunk_size, overlap=overlap))
        return self.add_chunks(new_chunks)

    def _rebuild_index(self) -> None:
        n_docs = len(self.chunks)
        if n_docs == 0:
            self._idf = {}
            self._vectors = []
            return
        df: Counter[str] = Counter()
        tokenized_docs: list[list[str]] = []
        for chunk in self.chunks:
            tokens = _index_tokens(chunk.text)
            tokenized_docs.append(tokens)
            for term in set(tokens):
                df[term] += 1

        self._idf = {
            term: math.log((n_docs + 1) / (freq + 1)) + 1.0
            for term, freq in df.items()
        }
        self._vectors = []
        for tokens in tokenized_docs:
            tf = Counter(tokens)
            total = max(1, len(tokens))
            self._vectors.append({term: (count / total) * self._idf.get(term, 1.0) for term, count in tf.items()})

    def retrieve(self, query: str, top_k: int = 3) -> list[tuple[DocumentChunk, float]]:
        """Return top-k most similar chunks with cosine similarity scores."""
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 1:
            raise ValueError("top_k must be a positive integer")
        if not self.chunks:
            return []
        q_tokens = _index_tokens(query)
        if not q_tokens:
            return []
        q_tf = Counter(q_tokens)
        q_total = len(q_tokens)
        q_vec = {term: (count / q_total) * self._idf.get(term, 1.0) for term, count in q_tf.items()}

        scored: list[tuple[DocumentChunk, float]] = []
        for chunk, doc_vec in zip(self.chunks, self._vectors):
            sim = _cosine_similarity(q_vec, doc_vec)
            if sim > 0.0:
                scored.append((chunk, round(sim, 4)))
        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:top_k]


def precision_at_k(
    retrieved_ids: Sequence[str],
    relevant_ids: Iterable[str],
    k: int | None = None,
) -> float:
    """Fraction of the top-k unique retrieved IDs that are in relevant_ids."""
    top_k = list(dict.fromkeys(retrieved_ids if k is None else retrieved_ids[: max(0, k)]))
    if not top_k:
        return 0.0
    relevant = set(relevant_ids)
    if not relevant:
        return 0.0
    hits = sum(1 for item_id in top_k if item_id in relevant)
    return round(hits / len(top_k), 4)


def recall_at_k(
    retrieved_ids: Sequence[str],
    relevant_ids: Iterable[str],
    k: int | None = None,
) -> float:
    """Fraction of relevant_ids present in the top-k retrieved IDs."""
    relevant = set(relevant_ids)
    if not relevant:
        return 0.0
    top_k = set(retrieved_ids if k is None else retrieved_ids[: max(0, k)])
    return round(len(top_k & relevant) / len(relevant), 4)


def reciprocal_rank(retrieved_ids: Sequence[str], relevant_ids: Iterable[str]) -> float:
    """Reciprocal of the 1-based rank of the first relevant item (0.0 if none)."""
    relevant = set(relevant_ids)
    if not relevant or not retrieved_ids:
        return 0.0
    for rank, item_id in enumerate(retrieved_ids, 1):
        if item_id in relevant:
            return round(1.0 / rank, 4)
    return 0.0


def mean_reciprocal_rank(queries: Sequence[tuple[Sequence[str], Iterable[str]]]) -> float:
    """Mean Reciprocal Rank (MRR) across a sequence of (retrieved_ids, relevant_ids) pairs."""
    if not queries:
        return 0.0
    total = sum(reciprocal_rank(retrieved, relevant) for retrieved, relevant in queries)
    return round(total / len(queries), 4)


def retrieval_precision(retrieved: Sequence[DocumentChunk], expected_keywords: Sequence[str]) -> float | None:
    """Fraction of retrieved chunks containing at least one expected keyword, or None if unmeasured."""
    if not expected_keywords:
        return None
    if not retrieved:
        return 0.0
    kw_lower = [str(kw).lower() for kw in expected_keywords]
    hits = sum(1 for chunk in retrieved if any(kw in chunk.text.lower() for kw in kw_lower))
    return round(hits / len(retrieved), 4)


def context_recall(retrieved: Sequence[DocumentChunk], expected_facts: Sequence[str]) -> float | None:
    """Fraction of expected facts supported by the combined retrieved context, or None if unmeasured."""
    if not expected_facts:
        return None
    combined_tokens = _content_tokens(" ".join(chunk.text for chunk in retrieved))
    if not combined_tokens:
        return 0.0
    matched = 0
    for fact in expected_facts:
        fact_tokens = _content_tokens(fact)
        if not fact_tokens:
            matched += 1
            continue
        if len(fact_tokens & combined_tokens) / len(fact_tokens) >= 0.5:
            matched += 1
    return round(matched / len(expected_facts), 4)


def _chunk_texts(retrieved: Sequence[DocumentChunk | str]) -> str:
    return " ".join(item.text if isinstance(item, DocumentChunk) else str(item) for item in retrieved)


def faithfulness_score(answer: str, retrieved: Sequence[DocumentChunk | str]) -> float:
    """Fraction of answer content tokens grounded in the retrieved context chunks."""
    ans_tokens = _content_tokens(answer)
    if not ans_tokens:
        return 0.0
    source_tokens = _content_tokens(_chunk_texts(retrieved))
    if not source_tokens:
        return 0.0
    return round(len(ans_tokens & source_tokens) / len(ans_tokens), 4)


groundedness_score = faithfulness_score


def default_extractive_generator(question: str, chunks: list[DocumentChunk]) -> str:
    """Simple extractive answer generator grounded in the top retrieved chunk."""
    if not chunks:
        return ""
    return chunks[0].text


def _str_tuple(value: Any, field: str, case_id: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise DataError(f"RAG case {case_id!r}: {field} must be a list of strings")
    return tuple(value)


def load_rag_cases(path: str | Path) -> list[RAGCase]:
    """Load RAG evaluation cases from JSON or JSONL."""
    source = Path(path)
    try:
        text = source.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise DataError(f"Cannot read {source}: {exc}") from exc

    if source.suffix.lower() == ".json":
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise DataError(f"{source}: invalid JSON: {exc.msg}") from exc
        raw_items = payload.get("cases") if isinstance(payload, dict) else payload
        if not isinstance(raw_items, list):
            raise DataError(f"{source}: JSON must be a list or an object with a 'cases' array")
    else:
        raw_items = []
        for line_number, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise DataError(f"{source}:{line_number}: invalid JSON: {exc.msg}") from exc
            if not isinstance(item, dict):
                raise DataError(f"{source}:{line_number}: each JSONL record must be an object")
            raw_items.append(item)

    cases: list[RAGCase] = []
    seen: set[str] = set()
    for index, item in enumerate(raw_items, 1):
        if not isinstance(item, dict):
            raise DataError(f"Record {index}: each RAG case must be an object")
        case_id = item.get("id")
        question = item.get("question") or item.get("prompt")
        if not isinstance(case_id, str) or not case_id.strip():
            raise DataError(f"Record {index}: id must be a non-empty string")
        if case_id in seen:
            raise DataError(f"Duplicate RAG case id: {case_id}")
        if not isinstance(question, str) or not question.strip():
            raise DataError(f"RAG case {case_id!r}: question must be a non-empty string")
        seen.add(case_id)
        answer = item.get("answer")
        if answer is not None and not isinstance(answer, str):
            raise DataError(f"RAG case {case_id!r}: answer must be a string")
        cases.append(
            RAGCase(
                id=case_id,
                question=question,
                relevant_chunk_ids=_str_tuple(item.get("relevant_chunk_ids"), "relevant_chunk_ids", case_id),
                expected_keywords=_str_tuple(item.get("expected_keywords"), "expected_keywords", case_id),
                expected_facts=_str_tuple(item.get("expected_facts"), "expected_facts", case_id),
                answer=answer,
            )
        )
    if not cases:
        raise DataError(f"{source}: no RAG test cases found")
    return cases


def evaluate_rag_case(
    case: RAGCase,
    retriever: TfidfRetriever,
    *,
    top_k: int = 3,
    answer: str | None = None,
    generator: Callable[[str, list[DocumentChunk]], str] | None = None,
    faithfulness_threshold: float = 0.6,
    use_default_generator: bool = True,
) -> RAGEvalResult:
    """Retrieve chunks for a RAGCase, obtain/generate answer, and score retrieval + faithfulness."""
    if isinstance(faithfulness_threshold, bool) or not isinstance(faithfulness_threshold, (int, float)) or not 0 <= faithfulness_threshold <= 1:
        raise ValueError("faithfulness_threshold must be between 0 and 1")
    retrieved = [chunk for chunk, _ in retriever.retrieve(case.question, top_k=top_k)]
    retrieved_ids = tuple(chunk.chunk_id for chunk in retrieved)

    resolved_answer = answer if answer is not None else case.answer
    if resolved_answer is None:
        if generator is not None:
            resolved_answer = generator(case.question, retrieved)
        elif use_default_generator:
            resolved_answer = default_extractive_generator(case.question, retrieved)

    p_at_k = (
        precision_at_k(retrieved_ids, case.relevant_chunk_ids, k=top_k)
        if case.relevant_chunk_ids
        else retrieval_precision(retrieved, case.expected_keywords)
    )
    r_at_k = (
        recall_at_k(retrieved_ids, case.relevant_chunk_ids, k=top_k)
        if case.relevant_chunk_ids
        else context_recall(retrieved, case.expected_facts)
    )
    rr: float | None = (
        reciprocal_rank(retrieved_ids, case.relevant_chunk_ids)
        if case.relevant_chunk_ids
        else (1.0 if (p_at_k is not None and p_at_k > 0) else (None if p_at_k is None else 0.0))
    )
    kw_prec = retrieval_precision(retrieved, case.expected_keywords)
    ctx_rec = context_recall(retrieved, case.expected_facts)
    faith: float | None = faithfulness_score(resolved_answer, retrieved) if resolved_answer is not None else None

    return RAGEvalResult(
        id=case.id,
        question=case.question,
        answer=resolved_answer or "",
        retrieved_ids=retrieved_ids,
        precision_at_k=p_at_k,
        recall_at_k=r_at_k,
        reciprocal_rank=rr,
        keyword_precision=kw_prec,
        context_recall=ctx_rec,
        faithfulness=faith,
        is_faithful=faith is not None and faith >= faithfulness_threshold,
    )


def evaluate_rag(
    cases: Iterable[RAGCase],
    retriever: TfidfRetriever,
    *,
    answers: Mapping[str, str] | None = None,
    generator: Callable[[str, list[DocumentChunk]], str] | None = None,
    top_k: int = 3,
    faithfulness_threshold: float = 0.6,
) -> list[RAGEvalResult]:
    answer_map = answers or {}
    return [
        evaluate_rag_case(
            case,
            retriever,
            top_k=top_k,
            answer=answer_map.get(case.id),
            generator=generator,
            faithfulness_threshold=faithfulness_threshold,
            use_default_generator=(answers is None),
        )
        for case in cases
    ]


def _avg_measured(values: Iterable[float | None]) -> float | None:
    measured = [v for v in values if v is not None]
    if not measured:
        return None
    return round(sum(measured) / len(measured), 4)


def summarize_rag(results: Iterable[RAGEvalResult]) -> dict[str, Any]:
    items = list(results)
    total = len(items)
    if total == 0:
        return {
            "total": 0,
            "faithful_count": 0,
            "faithful_rate": 0.0,
            "avg_precision_at_k": None,
            "avg_recall_at_k": None,
            "mrr": None,
            "avg_keyword_precision": None,
            "avg_context_recall": None,
            "avg_faithfulness": None,
        }
    faithful_count = sum(1 for item in items if item.is_faithful)
    return {
        "total": total,
        "faithful_count": faithful_count,
        "faithful_rate": round(faithful_count / total, 4),
        "avg_precision_at_k": _avg_measured(item.precision_at_k for item in items),
        "avg_recall_at_k": _avg_measured(item.recall_at_k for item in items),
        "mrr": _avg_measured(item.reciprocal_rank for item in items),
        "avg_keyword_precision": _avg_measured(item.keyword_precision for item in items),
        "avg_context_recall": _avg_measured(item.context_recall for item in items),
        "avg_faithfulness": _avg_measured(item.faithfulness for item in items),
    }
