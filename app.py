import json
import os
import re
import time
import urllib.error
import urllib.request
from typing import List

import numpy as np
import uvicorn
from elasticsearch import Elasticsearch
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

try:
    import faiss
    from rank_bm25 import BM25Okapi
    from sentence_transformers import SentenceTransformer

    HAS_RAG_DEPS = True
except ImportError:
    faiss = None
    BM25Okapi = None
    SentenceTransformer = None
    HAS_RAG_DEPS = False


def _sigmoid(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, -30.0, 30.0)
    return 1.0 / (1.0 + np.exp(-x))


def _relu(x: np.ndarray) -> np.ndarray:
    return np.maximum(0.0, x)


_rng = np.random.default_rng(42)
_W_SHARED = _rng.normal(loc=0.0, scale=0.2, size=(8, 5)).astype(np.float32)
_B_SHARED = _rng.normal(loc=0.0, scale=0.1, size=(8,)).astype(np.float32)
_W_CTR = _rng.normal(loc=0.0, scale=0.2, size=(1, 8)).astype(np.float32)
_B_CTR = _rng.normal(loc=0.0, scale=0.1, size=(1,)).astype(np.float32)
_W_CVR = _rng.normal(loc=0.0, scale=0.2, size=(1, 8)).astype(np.float32)
_B_CVR = _rng.normal(loc=0.0, scale=0.1, size=(1,)).astype(np.float32)


ES_URL = os.getenv("ES_URL", "http://localhost:9200")
INDEX_NAME = os.getenv("ES_INDEX_NAME", "mini_search_ecommerce")

CATEGORY_LVL1_HINTS = ["女装", "男装", "母婴", "玩具", "食品"]
CATEGORY_LVL2_HINTS = [
    "春秋装", "连衣裙", "半身裙", "牛仔裤", "阔腿裤", "上衣", "衬衫", "针织衫", "风衣", "卫衣",
    "休闲裤", "夹克", "毛衣", "外套", "T恤", "奶粉", "纸尿裤", "童装", "童鞋", "婴儿床",
    "婴儿车", "玩具", "辅食", "洗护用品", "孕妇装", "积木", "拼图", "遥控车", "毛绒玩具", "芭比娃娃",
    "模型", "桌游", "早教机", "水枪", "手办", "零食", "坚果", "牛奶", "饮料", "方便面",
    "饼干", "巧克力", "糖果", "生鲜", "水果",
]
SEASON_HINTS = ["春装", "秋装", "春秋装", "春夏", "秋冬"]
STYLE_TAG_HINTS = ["裙子", "裤子", "上衣", "春秋装"]

QUERY_ALIAS_MAP = {
    "裙子": ["连衣裙", "半身裙"],
    "裤子": ["牛仔裤", "阔腿裤", "休闲裤"],
    "上衣": ["上衣", "衬衫", "针织衫", "卫衣", "毛衣", "T恤"],
    "春秋外套": ["风衣", "外套", "夹克", "春秋装"],
}


app = FastAPI(title="E-commerce Mini Search")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

es = Elasticsearch(ES_URL)

if not os.path.exists("static"):
    os.makedirs("static")

app.mount("/static", StaticFiles(directory="static"), name="static")


class RagRequest(BaseModel):
    query: str


def _tokenize_text(text: str) -> List[str]:
    return re.findall(r"[\u4e00-\u9fff]|[a-z0-9]+", text.lower())


def _expand_category_hints(query_text: str) -> dict:
    matched_lvl1 = [item for item in CATEGORY_LVL1_HINTS if item in query_text]
    matched_lvl2 = [item for item in CATEGORY_LVL2_HINTS if item in query_text]
    matched_seasons = [item for item in SEASON_HINTS if item in query_text]
    matched_tags = [item for item in STYLE_TAG_HINTS if item in query_text]

    for alias, expanded in QUERY_ALIAS_MAP.items():
        if alias in query_text:
            matched_tags.append(alias)
            matched_lvl2.extend(expanded)

    return {
        "lvl1": sorted(set(matched_lvl1)),
        "lvl2": sorted(set(matched_lvl2)),
        "season": sorted(set(matched_seasons)),
        "tags": sorted(set(matched_tags)),
    }


def _build_recall_query(query_text: str) -> dict:
    hints = _expand_category_hints(query_text)
    base_query = {
        "multi_match": {
            "query": query_text,
            "fields": [
                "title^1.2",
                "description^0.3",
                "category_lvl1^0.2",
                "category_lvl2^0.2",
                "season^0.2",
                "style_tags^0.2",
            ],
            "type": "best_fields",
        }
    }

    should_queries = [base_query]
    for item in hints["lvl2"]:
        should_queries.append({"term": {"category_lvl2": {"value": item, "boost": 260}}})
        should_queries.append({"match_phrase": {"title": {"query": item, "boost": 70}}})
    for item in hints["lvl1"]:
        should_queries.append({"term": {"category_lvl1": {"value": item, "boost": 140}}})
    for item in hints["season"]:
        should_queries.append({"term": {"season": {"value": item, "boost": 110}}})
        should_queries.append({"match_phrase": {"title": {"query": item, "boost": 45}}})
    for item in hints["tags"]:
        should_queries.append({"term": {"style_tags": {"value": item, "boost": 180}}})

    return {
        "bool": {
            "should": should_queries,
            "minimum_should_match": 1,
        }
    }


def _es_recall(query_text: str, size: int = 100) -> List[dict]:
    es_res = es.search(index=INDEX_NAME, query=_build_recall_query(query_text), size=size)
    candidates = []
    for hit in es_res["hits"]["hits"]:
        doc = dict(hit["_source"])
        doc["_id"] = hit["_id"]
        doc["es_score"] = float(hit["_score"] or 0.0)
        candidates.append(doc)
    return candidates


def _esmm_rerank(candidates: List[dict]) -> List[dict]:
    if not candidates:
        return []

    features_list = []
    for doc in candidates:
        es_score = doc["es_score"]
        price = doc["price"] / 10000.0
        ctr_history = doc["clicks"] / (doc["views"] + 1.0)
        cvr_history = doc["sales"] / (doc["clicks"] + 1.0)
        log_sales = np.log1p(doc["sales"]) / 10.0
        features_list.append([es_score, price, ctr_history, cvr_history, log_sales])

    features = np.asarray(features_list, dtype=np.float32)
    hidden = _relu(features @ _W_SHARED.T + _B_SHARED)
    p_ctr = _sigmoid(hidden @ _W_CTR.T + _B_CTR).reshape(-1)
    p_cvr = _sigmoid(hidden @ _W_CVR.T + _B_CVR).reshape(-1)
    p_ctcvr = p_ctr * p_cvr
    max_es_score = max(feature[0] for feature in features_list) if features_list else 1.0

    for i, doc in enumerate(candidates):
        es_normalized = features_list[i][0] / max_es_score if max_es_score > 0 else 0.0
        doc["p_ctr"] = float(p_ctr[i])
        doc["p_cvr"] = float(p_cvr[i])
        doc["p_ctcvr"] = float(p_ctcvr[i])
        doc["fine_score"] = 0.88 * es_normalized + 0.12 * doc["p_ctcvr"]

    candidates.sort(key=lambda item: item["fine_score"], reverse=True)
    return candidates


class RagRetriever:
    def __init__(self):
        self.embedder = None
        self.index = None
        self.bm25 = None
        self.documents: List[dict] = []
        self.vector_error = None

    def refresh(self) -> None:
        self.embedder = None
        self.index = None
        self.bm25 = None
        self.documents = []
        self.vector_error = None

    def ensure_ready(self) -> None:
        if not HAS_RAG_DEPS:
            raise RuntimeError(
                "RAG dependencies are not available. Please install sentence-transformers, "
                "faiss-cpu and rank-bm25 first."
            )

        if self.bm25 is not None and self.documents:
            return

        es_res = es.search(index=INDEX_NAME, query={"match_all": {}}, size=5000)
        hits = es_res["hits"]["hits"]
        if not hits:
            raise RuntimeError("No documents found in Elasticsearch. Please load test data first.")

        self.documents = []
        tokenized_docs = []
        texts = []
        for hit in hits:
            doc = dict(hit["_source"])
            doc["_id"] = hit["_id"]
            merged_text = f"{doc.get('title', '')}。{doc.get('description', '')}"
            self.documents.append(doc)
            tokenized_docs.append(_tokenize_text(merged_text))
            texts.append(merged_text)

        self.bm25 = BM25Okapi(tokenized_docs)
        if os.getenv("RAG_ENABLE_VECTOR", "0") != "1":
            self.vector_error = "Vector retrieval is disabled. Set RAG_ENABLE_VECTOR=1 after the embedding model is cached locally."
            return

        model_name = os.getenv(
            "RAG_EMBEDDING_MODEL",
            "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        )
        try:
            self.embedder = SentenceTransformer(model_name)
            embeddings = self.embedder.encode(
                texts,
                convert_to_numpy=True,
                normalize_embeddings=True,
            ).astype("float32")
            self.index = faiss.IndexFlatIP(embeddings.shape[1])
            self.index.add(embeddings)
        except Exception as exc:
            self.embedder = None
            self.index = None
            self.vector_error = str(exc)

    def search(self, query_text: str, top_k: int = 3) -> List[dict]:
        self.ensure_ready()

        # 当前优先复用搜索链路，确保类目权重显著高于普通关键词。
        es_candidates = _es_recall(query_text, size=80)
        es_ranked = _esmm_rerank(es_candidates)
        if es_ranked:
            for doc in es_ranked:
                doc["rag_score"] = doc.get("fine_score", doc.get("es_score", 0.0))
                doc["rag_vector_error"] = self.vector_error
            return es_ranked[:top_k]

        tokenized_query = _tokenize_text(query_text)
        bm25_scores = self.bm25.get_scores(tokenized_query)
        candidate_ids = set(np.argsort(bm25_scores)[-20:].tolist())

        if self.embedder is not None and self.index is not None:
            query_embedding = self.embedder.encode(
                [query_text],
                convert_to_numpy=True,
                normalize_embeddings=True,
            ).astype("float32")
            vector_scores, vector_indices = self.index.search(query_embedding, min(20, len(self.documents)))
            candidate_ids.update(vector_indices[0].tolist())
            vector_score_map = {
                int(doc_id): float(score)
                for doc_id, score in zip(vector_indices[0].tolist(), vector_scores[0].tolist())
                if doc_id >= 0
            }
        else:
            vector_score_map = {}

        max_bm25 = max(float(score) for score in bm25_scores) if len(bm25_scores) else 1.0
        ranked = []
        for doc_id in candidate_ids:
            if doc_id < 0 or doc_id >= len(self.documents):
                continue
            dense_score = vector_score_map.get(doc_id, 0.0)
            sparse_score = float(bm25_scores[doc_id]) / max_bm25 if max_bm25 > 0 else 0.0
            final_score = 0.25 * dense_score + 0.75 * sparse_score
            doc = dict(self.documents[doc_id])
            doc["rag_score"] = final_score
            doc["rag_vector_error"] = self.vector_error
            ranked.append(doc)

        ranked.sort(key=lambda item: item["rag_score"], reverse=True)
        return ranked[:top_k]


rag_retriever = RagRetriever()


def _truncate_text(text: str, limit: int = 48) -> str:
    clean = re.sub(r"\s+", " ", text).strip()
    return clean[:limit] + ("..." if len(clean) > limit else "")


def _build_rag_prompt(query_text: str, products: List[dict]) -> str:
    lines = [f"用户需求：{query_text}", "候选商品："]
    for idx, item in enumerate(products, start=1):
        lines.append(
            f"{idx}. {item.get('title', '')}；描述：{_truncate_text(item.get('description', ''))}"
        )
    lines.append("请用2到3句中文写推荐文案，优先突出最相关商品，不要编造不存在的属性。")
    return "\n".join(lines)


def _check_local_llm(base_url: str) -> None:
    models_url = base_url.rstrip("/") + "/models"
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(models_url, timeout=10) as response:
            if response.status != 200:
                raise RuntimeError(f"Health check returned status {response.status}")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"Cannot reach local LLM service at {models_url}: {exc}") from exc


def _call_local_llm(prompt: str) -> str:
    base_url = os.getenv("RAG_LLM_BASE_URL", "http://localhost:11434/v1")
    model_name = os.getenv("RAG_LLM_MODEL", "qwen2.5-0.5b-instruct-q4_k_m.gguf")
    timeout_seconds = float(os.getenv("RAG_LLM_TIMEOUT_SECONDS", "180"))
    max_tokens = int(os.getenv("RAG_LLM_MAX_TOKENS", "120"))

    _check_local_llm(base_url)

    payload = {
        "model": model_name,
        "temperature": 0.45,
        "max_tokens": max_tokens,
        "messages": [
            {
                "role": "system",
                "content": "你是一名电商推荐助手，请基于商品信息输出自然、简洁、可信的中文推荐文案。",
            },
            {"role": "user", "content": prompt},
        ],
    }
    body = json.dumps(payload).encode("utf-8")
    chat_url = base_url.rstrip("/") + "/chat/completions"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    last_error: Exception | None = None
    for _ in range(2):
        try:
            request = urllib.request.Request(
                chat_url,
                data=body,
                headers={"Content-Type": "application/json; charset=utf-8"},
                method="POST",
            )
            with opener.open(request, timeout=timeout_seconds) as response:
                response_body = json.loads(response.read().decode("utf-8"))
            return response_body["choices"][0]["message"]["content"].strip()
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError, KeyError, json.JSONDecodeError) as exc:
            last_error = exc

    raise RuntimeError(
        f"Local LLM request failed at {base_url} with model {model_name}: {last_error}"
    ) from last_error


@app.get("/", response_class=HTMLResponse)
async def serve_index():
    return FileResponse("static/index.html")


@app.get("/api/search")
async def search(q: str = Query(..., description="Search query")):
    start_time = time.time()
    try:
        candidates = _es_recall(q, size=100)
    except Exception as exc:
        return {"error": f"Elasticsearch search failed: {exc}"}

    if not candidates:
        return {
            "query": q,
            "total_found": 0,
            "results": [],
            "time_ms": round((time.time() - start_time) * 1000, 2),
        }

    reranked = _esmm_rerank(candidates)
    return {
        "query": q,
        "total_found": len(reranked),
        "results": reranked[:10],
        "time_ms": round((time.time() - start_time) * 1000, 2),
        "ranker_used": "Category-Boosted ES Recall + ESMM",
    }


@app.post("/api/rag/recommend")
def rag_recommend(request: RagRequest):
    query_text = request.query.strip()
    if not query_text:
        return {"error": "Please provide a non-empty query."}

    start_time = time.time()
    try:
        products = rag_retriever.search(query_text, top_k=3)
    except Exception as exc:
        return {"error": f"RAG retrieval failed: {exc}"}

    if not products:
        return {"error": "No related products were found for RAG recommendation."}

    prompt = _build_rag_prompt(query_text, products)
    try:
        llm_output = _call_local_llm(prompt)
        llm_status = "ok"
        llm_error = None
    except Exception as exc:
        llm_status = "failed"
        llm_error = str(exc)
        llm_output = (
            "RAG 已经完成商品检索，但本地 LLM 服务不可用或超时。"
            "请确认 RAG_LLM_BASE_URL 指向的服务已经启动，并且模型名称正确。"
        )

    return {
        "query": query_text,
        "prompt": prompt,
        "llm_output": llm_output,
        "llm_status": llm_status,
        "llm_error": llm_error,
        "results": products,
        "time_ms": round((time.time() - start_time) * 1000, 2),
        "retriever_used": "Category-Boosted ES Recall + ESMM",
    }


if __name__ == "__main__":
    print("Mini search service started: http://localhost:8000")
    uvicorn.run(app, host="0.0.0.0", port=8000)
