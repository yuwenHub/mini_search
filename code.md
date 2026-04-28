# Code Log

## 2026-04-14

1. Created `code.md` at the repository root to serve as the working log and step record file.
2. Inspected `app.py` and `static/index.html` to diagnose why the homepage loads but UI buttons appear non-functional.
3. Confirmed the primary issue is in `static/index.html`: JavaScript references views and cart DOM nodes that do not exist in the HTML, and the file also contains encoding/corruption artifacts.
4. Key findings:
   - `showView()` assumes `cart-view` and `arch-algo-view` exist, but those IDs are not present in the HTML.
   - Clicking the cart icon or algorithm architecture entry will therefore hit `null.classList`, breaking the interaction path.
   - `renderCart()` expects `cart-items-container`, `cart-empty-msg`, and `cart-footer`, but none of those nodes exist in the page.
   - `addToCart()` relies on `event.currentTarget` without receiving an event argument, which is fragile and can fail depending on browser context.
   - The HTML contains visible mojibake/encoding corruption, indicating the frontend file has been damaged or saved with the wrong encoding at some point.
5. Rebuilt `static/index.html` to restore a consistent SPA structure with complete views for search, detail, cart, architecture index, system architecture, data flow, and algorithm explanation.
6. Reimplemented frontend interaction logic:
   - Safe `showView()` routing across all views.
   - Search request/render flow using `/api/search`.
   - Product detail rendering.
   - Cart add/remove/update/checkout flow.
7. Added `codeX_debug.txt` to capture the issue list, root causes, fix strategy, and verification notes for later review.
8. Cleaned up backend `app.py` by removing corrupted comments and text strings, and rewrote the affected sections into a stable readable version.
9. Normalized backend comments and prompt text to ASCII-safe wording to avoid terminal/codepage mojibake when the file is viewed in different environments.
10. Verified the updated `app.py` still passes `python -m py_compile`.
11. Moved the architecture links to the top-left area of the frontend header and added a new `架构说明 Codex` entry directly under `架构说明`.
12. Added new frontend views for detailed Codex documentation:
    - `arch-codex-index-view`
    - `arch-codex-system-view`
    - `arch-codex-data-view`
    - `arch-codex-algo-view`
13. Expanded the architecture content so the Codex section now provides separate pages for system architecture, data flow, and algorithm list with code-module breakdowns and diagrams.

## 2026-04-15

1. Generated `codeList.txt` at the repository root.
2. Organized the project files into modules: backend service, data generation, frontend SPA, dependency config, and documentation/debug records.
3. Excluded `.venv` third-party package files from the detailed list so `codeList.txt` stays focused on project-owned code and documents.

## 2026-04-22

1. Removed the visible `架构说明` entry from the page header while keeping its target pages in the frontend.
2. Moved the `架构说明 Codex` entry to a fixed button at the bottom-left corner of the page.
3. Added a new fixed `RAG` entry at the bottom-left corner of the page.
4. Expanded `app.py` with a new `/api/rag/recommend` endpoint for RAG product recommendation.
5. Added RAG retrieval dependencies to `requirements.txt`: `sentence-transformers`, `faiss-cpu`, `rank-bm25`, and `openai`.
6. Implemented a hybrid RAG retriever in `app.py` based on SentenceTransformer embeddings, FAISS vector search, and BM25 lexical reranking.
7. Implemented local LLM prompt generation flow in `app.py`, using the format `为X推荐 A，B，C，写一段推荐文本`.
8. Rebuilt `static/index.html` into a clean UTF-8 page and added:
   - `rag-input-view`
   - `rag-result-view`
   - RAG input form
   - Prompt display area
   - LLM output display area
   - Top-3 product card display area
9. Updated the `架构说明 Codex` content to include the new RAG system architecture, data flow, and algorithm details.
10. Regenerated `codeList.txt` so it now covers both the original search flow and the new RAG recommendation flow.
11. Attempted to install the new RAG packages into the project virtual environment; the install command did not complete successfully within the tool session, so the dependency list was updated and the backend now reports clear errors if the packages or local LLM service are unavailable.

## 2026-04-23

1. Investigated the RAG runtime error: `RAG dependencies are not available`.
2. Found that the existing `.venv` pointed to a missing Python 3.11 path: `C:\Users\cyw\AppData\Local\Programs\Python\Python311\python.exe`.
3. Preserved the broken environment by moving it to `.venv_broken_20260423`.
4. Recreated `.venv` using the available Python 3.14 installation.
5. Fixed pip initialization by running `ensurepip` with elevated permissions because normal temp-directory wheel extraction was denied.
6. Installed and verified RAG dependencies:
   - `sentence-transformers`
   - `faiss-cpu`
   - `rank-bm25`
   - `openai`
7. Installed and verified service dependencies:
   - `fastapi`
   - `uvicorn`
   - `elasticsearch`
   - `pydantic`
   - `numpy`
8. Updated `requirements.txt` to Python 3.14-compatible dependency ranges.
9. Verified imports for all required packages and confirmed `app.HAS_RAG_DEPS=True`.
10. Restored missing virtual-environment activation scripts after the Python 3.14 `.venv` rebuild:
    - `.venv/Scripts/Activate.ps1`
    - `.venv/Scripts/activate.bat`
11. Verified PowerShell activation switches `python` to `.venv/Scripts/python.exe`.
12. Rewrote `setup_detail.txt` as a clean Chinese setup and daily-demo guide.
13. Updated the daily shutdown/restart demo flow to use `.\.venv\Scripts\Activate.ps1` instead of the old `.\.venv\Scripts\activate` command.
14. Added RAG dependency, RAG demo, local LLM configuration, and troubleshooting notes to `setup_detail.txt`.

## 2026-04-23 RAG 卡住与 ES 客户端版本修复

1. 用户反馈 RAG 点击确认后页面长时间停留在“正在检索相关商品并请求本地 LLM 生成推荐文案，请稍候...”。
2. 检查发现后端 RAG 链路存在两个问题：
   - 本地 LLM 默认地址 `http://localhost:11434/v1` 当前不可连接，LLM 请求会等待较久。
   - RAG 接口原来是 `async def`，但内部执行同步的模型加载、向量检索和 LLM HTTP 调用，可能阻塞 FastAPI 事件循环。
3. 重写 `app.py` 为干净 UTF-8 版本，清理后端乱码提示词和文本。
4. 将 `/api/rag/recommend` 改为同步接口 `def rag_recommend(...)`，让 FastAPI 在线程池中执行阻塞任务，避免拖住首页和普通搜索接口。
5. 为本地 LLM OpenAI-compatible 调用增加 `RAG_LLM_TIMEOUT_SECONDS`，默认 10 秒。
6. LLM 失败时后端不再直接让页面停留在加载态，而是返回：
   - 输入给 LLM 的 prompt
   - RAG 检索到的商品结果
   - LLM 不可用或超时的说明
   - 详细错误 `llm_error`
7. 用户随后提供明确错误：`compatible-with=9` 被 Elasticsearch 拒绝。
8. 定位原因：虚拟环境中安装的是 `elasticsearch 9.3.0` Python 客户端，但当前 Elasticsearch 服务端版本是 `8.10.1`，服务端只接受兼容版本 7 或 8。
9. 将 `requirements.txt` 中 `elasticsearch>=9.3.0` 改为 `elasticsearch>=8.0.0,<9.0.0`。
10. 使用提升权限安装 `elasticsearch 8.19.3` 和 `elastic-transport 8.17.1`，替换原来的 9.x 客户端。
11. 验证结果：
    - Python 客户端版本为 `(8, 19, 3)`。
    - Elasticsearch 服务端版本为 `8.10.1`。
    - `mini_search_ecommerce` 索引可正常查询，测试数据总数为 1000。
    - `app.py` 可正常导入，`HAS_RAG_DEPS=True`。
    - `_es_recall("手机", size=3)` 可正常返回 3 条结果。
12. 备注：如果旧的 `python app.py` 进程仍在运行，需要停止后重新启动服务，新的依赖版本和代码修改才会生效。

## 2026-04-23 本地 LLM 无响应排查

1. 检查 `app.py`、`setup_detail.txt` 和 `README.md` 中的本地 LLM 配置，确认后端默认使用：
   - `RAG_LLM_BASE_URL=http://localhost:11434/v1`
   - `RAG_LLM_MODEL=qwen2.5:7b-instruct`
2. 检查机器上的相关进程，没有发现 `ollama`、`vllm`、本地模型服务等进程。
3. 检查端口状态：
   - `9200` 正常，Elasticsearch 可访问。
   - `11434` 未监听，`Test-NetConnection localhost -Port 11434` 为 `False`。
   - `8000` 未监听，说明当时 FastAPI 服务本身也没有运行。
4. 检查环境变量，`RAG_LLM_BASE_URL`、`RAG_LLM_MODEL`、`RAG_LLM_API_KEY`、`RAG_LLM_TIMEOUT_SECONDS` 当前都未设置。
5. 检查 Docker 容器状态，当前只有 `es-local` 容器在运行，没有任何 LLM 容器。
6. 检查本机可执行命令，存在 `python` 和 `docker`，但不存在 `ollama`。
7. 排查结论：
   - 本地 LLM 没有响应，不是请求参数小问题，而是本地根本没有启动任何 OpenAI-compatible 模型服务。
   - 当前后端对 `http://localhost:11434/v1` 的调用没有目标服务可连。
## 2026-04-23 Docker 本地 LLM 方案

1. 用户决定停止 Ollama 安装，改用 Docker 模型服务方案。
2. 检查确认没有 `Ollama`、`OllamaSetup`、`ollama` 残留进程。
3. 拉取 OpenAI-compatible 的 llama.cpp server 镜像：`ghcr.io/ggml-org/llama.cpp:server`。
4. 尝试下载 Qwen2.5 0.5B Instruct GGUF 模型用于中文推荐，但 Hugging Face 大文件下载中断，未成功得到完整模型文件。
5. 为了先验证 Docker LLM 链路，下载小型测试模型：`models/stories15M-q4_0.gguf`。
6. 启动 Docker 本地 LLM 容器：
   - 容器名：`llama-cpp-local`
   - 镜像：`ghcr.io/ggml-org/llama.cpp:server`
   - 端口映射：`localhost:11434 -> container:8080`
   - 模型挂载：`models:/models`
7. 验证 `http://localhost:11434/v1/models` 可访问。
8. 验证 `http://localhost:11434/v1/chat/completions` 可返回 OpenAI-compatible 响应。
9. 将 `app.py` 默认 `RAG_LLM_MODEL` 改为当前 Docker 服务实际加载的 `stories15M-q4_0.gguf`。
10. 使用项目代码 `app._call_local_llm(...)` 验证后端能调用 Docker LLM 服务。
11. 备注：当前 `stories15M-q4_0.gguf` 只是接口联调用的小模型，中文推荐质量很差。后续需要替换为 Qwen、DeepSeek、Yi 等中文能力更好的 GGUF 模型。
## 2026-04-23 RAG 向量模型与测试 LLM 限制

1. 直接调用 `rag_recommend` 验证链路时，发现 sentence-transformers 默认模型需要从 Hugging Face 下载，但当前网络连接会被远端断开。
2. 为避免 RAG 因 embedding 模型下载失败而整体不可用，已在 `app.py` 中增加 BM25-only 降级逻辑：
   - 如果 SentenceTransformer 加载失败，仍然使用 BM25 从 ES 数据中召回 top3 商品。
   - 结果中会带上 `rag_vector_error`，便于查看向量模型失败原因。
3. 使用当前 Docker LLM 测试模型 `stories15M-q4_0.gguf` 调用 RAG 时，llama.cpp 返回上下文过短错误：
   - prompt tokens: 455
   - model context: 128
4. 结论：当前 Docker LLM 服务已可用，但 `stories15M-q4_0.gguf` 只适合接口联调，不适合 RAG 推荐生成。
5. 尝试切换到 Qwen GGUF 作为正式小模型，但后续下载检查命令被拒绝，因此未继续下载大模型。
## 2026-04-23 下载可用 Qwen 模型并完成 Docker LLM 联调

1. `hf download` 多次没有实际下载进度，缓存文件仍为 0 字节。
2. 新增 `.tmp/resume_download.py`，使用 Python 标准库实现 HTTP Range 断点续传下载。
3. 成功下载 Qwen2.5 0.5B Instruct GGUF 模型：
   - 文件：`models/qwen2.5-0.5b-instruct-q4_k_m.gguf`
   - 大小：491,400,032 bytes，约 468.64 MB
4. 停止并删除旧的 `llama-cpp-local` 测试容器。
5. 使用 Qwen 模型重建 `llama-cpp-local` 容器：
   - 镜像：`ghcr.io/ggml-org/llama.cpp:server`
   - 端口：`localhost:11434 -> container:8080`
   - 上下文：`-c 2048`
6. 修改 `app.py` 默认 `RAG_LLM_MODEL` 为 `qwen2.5-0.5b-instruct-q4_k_m.gguf`。
7. 修改 `app.py` 默认 `RAG_LLM_TIMEOUT_SECONDS` 为 120 秒，适配 CPU 本地推理耗时。
8. 为 `_es_recall` 增加类目词和短语 boost，修复“毛衣”被“毛绒玩具”误召回的问题。
9. 将 RAG 向量检索默认关闭，避免演示时被 Hugging Face embedding 模型下载拖住：
   - 默认使用 ES multi_match + ESMM 精排。
   - 设置 `RAG_ENABLE_VECTOR=1` 后才启用 SentenceTransformer + FAISS。
10. 使用 FastAPI `TestClient` 验证 `/api/rag/recommend` 返回 200。
11. 测试 query：`想买一件秋冬保暖毛衣`。
12. 验证结果：
    - 召回商品为毛衣类商品。
    - `llm_status=ok`。
    - Qwen 能生成中文推荐文案。
13. 备注：工具方式启动后台 Uvicorn 的子进程会在命令结束后被清理；日常演示需要在用户自己的 PowerShell 窗口中执行 `python app.py` 保持服务常驻。
## 2026-04-24 服装数据扩充、粗排权重调整与本地 LLM 修复

1. 重写 `index_data.py`，清理原有乱码文本。
2. 将商品测试数据扩充为 3000 条：
   - 基础类目数据 1000 条
   - 新增服装数据 2000 条
3. 新增服装重点覆盖：
   - 春装
   - 秋装
   - 春秋装
   - 裙子
   - 裤子
   - 上衣
4. 新增字段：
   - `season`
   - `style_tags`
5. 重新创建 Elasticsearch 索引 `mini_search_ecommerce` 并写入 3000 条数据。
6. 重写 `app.py`，清理原有乱码提示词、字符串和损坏文本。
7. 粗排算法改为“类目强优先”：
   - `category_lvl2` 权重远高于普通关键词
   - `style_tags` 权重远高于普通关键词
   - `season` 和 `category_lvl1` 权重高于普通关键词
   - `multi_match` 只作为补充，不再主导粗排
8. 精排仍使用 ESMM，但其输入已是强类目偏置后的候选集合。
9. 验证粗排结果：
   - `春秋装` 返回春秋装服饰
   - `裙子` 返回半身裙
   - `裤子` 返回阔腿裤
   - `上衣` 返回针织衫
   - `想买一件春秋装上衣` 返回春秋装针织衫
10. 修复本地 LLM 报错问题：
    - 缩短 RAG prompt
    - 增加本地 `/v1/models` 健康检查
    - 增加两次调用重试
    - 默认 `RAG_LLM_TIMEOUT_SECONDS` 调整为 180 秒
    - 默认 `RAG_LLM_MAX_TOKENS` 调整为 120
11. 验证本地 Qwen 联调：
    - `app.rag_recommend(...)` 返回 `llm_status=ok`
    - FastAPI `TestClient` 调用 `/api/rag/recommend` 返回 200 且 `llm_status=ok`
12. 修复 ESMM 数值溢出警告：
    - `_sigmoid` 中增加 `np.clip`
