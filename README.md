# 电商迷你搜索引擎 (E-commerce Mini Search)

这是一个在本地构建的端到端**电商商品搜索引擎**项目。系统采用了工业级推荐与搜索系统经典的“两阶段检索架构”，并深度集成了电商属性数据。

## 架构说明
1. **粗排 (Recall)**: 基于 Elasticsearch 的 BM25 算法，在商品的标题 (`title`) 和描述 (`description`) 中进行全文检索，快速召回候选商品集。
2. **精排 (Fine Ranking)**: 使用 PyTorch 构建的 **ESMM (Entire Space Multi-Task Model)** 完整空间多任务模型。模型提取 ES 粗排得分以及商品的价格、曝光量、点击率、转化率等特征，同时预测点击率 (pCTR) 和转化率 (pCVR)，最终以计算出的 pCTCVR (曝光到购买的转化率) 作为主要排序依据。

## 项目结构
- `plan.txt`: 项目设计计划书
- `requirements.txt`: Python 依赖包列表
- `index_data.py`: 测试数据生成与 ES 灌库脚本（包含模拟的商品曝光、点击、销量数据）
- `app.py`: FastAPI 后端主程序（包含搜索 API 和 ESMM PyTorch 模型定义与推理）
- `static/index.html`: 电商风格的商品搜索前端页面

## 快速启动指南

### 1. 启动 Elasticsearch
你需要一个运行在本地的 Elasticsearch 实例。
```bash
# Docker 启动单节点 ES 示例
docker run -d --name es-local -p 9200:9200 -e "discovery.type=single-node" -e "xpack.security.enabled=false" elasticsearch:8.10.1
```

### 2. 配置 Python 环境
建议使用虚拟环境安装依赖包：
```bash
python -m venv venv
.\venv\Scripts\activate  # Windows 激活虚拟环境
pip install -r requirements.txt
```

### 3. 构建索引并导入电商数据
这会在你的 ES 中创建 `mini_search_ecommerce` 索引，并灌入预设的商品数据：
```bash
python index_data.py
```

### 4. 启动搜索引擎服务
运行 FastAPI 服务：
```bash
python app.py
```

### 5. 开始搜索
打开浏览器，访问: [http://localhost:8000](http://localhost:8000)
尝试搜索 "手机", "苹果", "降噪" 等关键词，查看 ESMM 模型的预测转化率和重排序结果！