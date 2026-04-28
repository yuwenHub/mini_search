import random
from typing import Dict, List

from elasticsearch import Elasticsearch, helpers


ES_URL = "http://localhost:9200"
INDEX_NAME = "mini_search_ecommerce"


BASE_CATEGORY_TREE: Dict[str, Dict[str, object]] = {
    "母婴": {
        "sub_categories": ["奶粉", "纸尿裤", "童装", "童鞋", "婴儿床", "婴儿车", "玩具", "辅食", "洗护用品", "孕妇装"],
        "adjectives": ["进口", "天然", "有机", "舒适", "安全", "环保", "防敏", "益智", "便携", "多功能"],
        "brands": ["爱他美", "飞鹤", "美素佳儿", "帮宝适", "花王", "好奇", "巴拉巴拉", "好孩子", "贝亲", "强生"],
        "price_range": (30.0, 3000.0),
    },
    "玩具": {
        "sub_categories": ["积木", "拼图", "遥控车", "毛绒玩具", "芭比娃娃", "模型", "桌游", "早教机", "水枪", "手办"],
        "adjectives": ["益智", "创意", "互动", "安全", "环保", "早教", "电动", "智能", "拼装", "卡通"],
        "brands": ["乐高", "万代", "孩之宝", "费雪", "星钻", "启蒙", "奥迪双钻", "美泰", "多美", "木玩世家"],
        "price_range": (20.0, 1000.0),
    },
    "食品": {
        "sub_categories": ["零食", "坚果", "牛奶", "饮料", "方便面", "饼干", "巧克力", "糖果", "生鲜", "水果"],
        "adjectives": ["美味", "健康", "营养", "进口", "特产", "无糖", "低脂", "新鲜", "香脆", "醇厚"],
        "brands": ["三只松鼠", "百草味", "良品铺子", "蒙牛", "伊利", "康师傅", "统一", "旺旺", "奥利奥", "德芙"],
        "price_range": (10.0, 500.0),
    },
}


CLOTHING_CATEGORY_TREE: Dict[str, Dict[str, object]] = {
    "女装": {
        "sub_categories": ["春秋装", "连衣裙", "半身裙", "牛仔裤", "阔腿裤", "上衣", "衬衫", "针织衫", "风衣", "卫衣"],
        "adjectives": ["显瘦", "气质", "通勤", "百搭", "垂感", "韩版", "新款", "轻熟", "法式", "休闲"],
        "brands": ["ZARA", "优衣库", "UR", "ONLY", "VERO MODA", "太平鸟", "H&M", "伊芙丽", "欧时力", "MO&Co."],
        "price_range": (69.0, 1299.0),
    },
    "男装": {
        "sub_categories": ["春秋装", "休闲裤", "牛仔裤", "上衣", "衬衫", "夹克", "卫衣", "毛衣", "外套", "T恤"],
        "adjectives": ["商务", "休闲", "宽松", "百搭", "纯棉", "通勤", "新款", "简约", "挺括", "透气"],
        "brands": ["优衣库", "海澜之家", "杰克琼斯", "GXG", "太平鸟男装", "森马", "七匹狼", "罗蒙", "马克华菲", "利郎"],
        "price_range": (79.0, 1599.0),
    },
}


SEASON_HINTS = ["春装", "秋装", "春秋装"]
TOPS_HINTS = ["上衣", "衬衫", "针织衫", "卫衣", "毛衣", "T恤"]
SKIRT_HINTS = ["连衣裙", "半身裙"]
PANTS_HINTS = ["牛仔裤", "阔腿裤", "休闲裤"]


def _build_title(brand: str, season: str, adjective: str, category_lvl2: str) -> str:
    if category_lvl2 == "春秋装":
        return f"{brand} {season} {adjective} 春秋装 官方正品"
    return f"{brand} {season} {adjective} {category_lvl2} 官方正品"


def _build_description(category_lvl1: str, category_lvl2: str, season: str, adjective: str, brand: str) -> str:
    return (
        f"这是一款适合{season}穿着的{adjective}{category_lvl2}，由{brand}精心打造。"
        f"版型舒适，面料亲肤，适合日常通勤与休闲搭配，属于{category_lvl1}类目下的热销商品。"
    )


def _make_item(doc_id: int, category_lvl1: str, category_lvl2: str, adjective: str, brand: str, season: str, price_range) -> dict:
    price = round(random.uniform(price_range[0], price_range[1]), 2)
    views = random.randint(3000, 500000)
    ctr = random.uniform(0.02, 0.22)
    clicks = max(1, int(views * ctr))
    cvr = random.uniform(0.01, 0.12)
    sales = max(0, int(clicks * cvr))
    style_tags = []
    if category_lvl2 in TOPS_HINTS:
        style_tags.append("上衣")
    if category_lvl2 in SKIRT_HINTS:
        style_tags.append("裙子")
    if category_lvl2 in PANTS_HINTS:
        style_tags.append("裤子")
    if category_lvl2 == "春秋装":
        style_tags.append("春秋装")

    return {
        "id": str(doc_id),
        "title": _build_title(brand, season, adjective, category_lvl2),
        "description": _build_description(category_lvl1, category_lvl2, season, adjective, brand),
        "category_lvl1": category_lvl1,
        "category_lvl2": category_lvl2,
        "season": season,
        "style_tags": style_tags,
        "price": price,
        "views": views,
        "clicks": clicks,
        "sales": sales,
    }


def generate_mock_data(base_items: int = 1000, extra_clothing_items: int = 2000) -> List[dict]:
    data: List[dict] = []
    doc_id = 1

    for _ in range(base_items):
        category_lvl1 = random.choice(list(BASE_CATEGORY_TREE.keys()))
        cat_info = BASE_CATEGORY_TREE[category_lvl1]
        category_lvl2 = random.choice(cat_info["sub_categories"])
        adjective = random.choice(cat_info["adjectives"])
        brand = random.choice(cat_info["brands"])
        season = random.choice(["四季", "春夏", "秋冬"])
        data.append(
            _make_item(
                doc_id,
                category_lvl1,
                category_lvl2,
                adjective,
                brand,
                season,
                cat_info["price_range"],
            )
        )
        doc_id += 1

    clothing_focus_pool = [
        ("女装", "春装"),
        ("女装", "秋装"),
        ("女装", "春秋装"),
        ("男装", "春装"),
        ("男装", "秋装"),
        ("男装", "春秋装"),
    ]

    for _ in range(extra_clothing_items):
        category_lvl1, season = random.choice(clothing_focus_pool)
        cat_info = CLOTHING_CATEGORY_TREE[category_lvl1]
        category_lvl2 = random.choice(cat_info["sub_categories"])
        adjective = random.choice(cat_info["adjectives"])
        brand = random.choice(cat_info["brands"])
        data.append(
            _make_item(
                doc_id,
                category_lvl1,
                category_lvl2,
                adjective,
                brand,
                season,
                cat_info["price_range"],
            )
        )
        doc_id += 1

    return data


def setup_index() -> None:
    es = Elasticsearch(ES_URL)
    print("正在连接 Elasticsearch...")
    if not es.ping():
        raise RuntimeError("无法连接到 Elasticsearch，请确认 http://localhost:9200 可访问。")

    if es.indices.exists(index=INDEX_NAME):
        print(f"删除旧索引：{INDEX_NAME}")
        es.indices.delete(index=INDEX_NAME)

    mapping = {
        "mappings": {
            "properties": {
                "id": {"type": "keyword"},
                "title": {"type": "text", "analyzer": "standard"},
                "description": {"type": "text", "analyzer": "standard"},
                "category_lvl1": {"type": "keyword"},
                "category_lvl2": {"type": "keyword"},
                "season": {"type": "keyword"},
                "style_tags": {"type": "keyword"},
                "price": {"type": "double"},
                "views": {"type": "long"},
                "clicks": {"type": "long"},
                "sales": {"type": "long"},
            }
        }
    }

    print(f"创建新索引：{INDEX_NAME}")
    es.indices.create(index=INDEX_NAME, body=mapping)

    print("开始生成 3000 条商品测试数据，其中新增 2000 条服装数据...")
    mock_data = generate_mock_data(base_items=1000, extra_clothing_items=2000)
    actions = [
        {
            "_index": INDEX_NAME,
            "_id": item["id"],
            "_source": item,
        }
        for item in mock_data
    ]
    helpers.bulk(es, actions)
    es.indices.refresh(index=INDEX_NAME)
    print(f"成功写入 {len(mock_data)} 条商品文档。")


if __name__ == "__main__":
    random.seed(42)
    setup_index()
