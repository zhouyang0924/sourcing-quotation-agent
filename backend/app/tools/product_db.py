"""产品库查重工具（需求 3.1 首轮 / 3.5）。

以产品名（中文+英文）、类目、图片特征为检索条件做同款匹配（确定性算法）。
数据来自 store.products 表。提供 seed 接口便于离线演示与测试。
"""
from __future__ import annotations

from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import urlparse

from app import store

# 名称相似度阈值（>= 即视为疑似同款）。
NAME_THRESHOLD = 0.72


def _norm(s: str) -> str:
    return "".join(ch.lower() for ch in (s or "") if ch.isalnum() or ch > "\u4e00")


def _ratio(a: str, b: str) -> float:
    a, b = _norm(a), _norm(b)
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def _image_basenames(images: list[str]) -> set[str]:
    out = set()
    for u in images or []:
        name = Path(urlparse(str(u)).path).name or str(u)
        if name:
            out.add(name.lower())
    return out


def check_duplicate(name_cn: str, name_en: str, category: str,
                    images: list[str] | None = None) -> dict:
    """返回 {is_duplicate, matched_skus, best_score, evidence}。"""
    images = images or []
    in_imgs = _image_basenames(images)
    matched: list[tuple[str, float, str]] = []

    for p in store.all_products():
        score_en = _ratio(name_en, p.get("product_title_en", ""))
        score_cn = _ratio(name_cn, p.get("product_title_cn", ""))
        name_score = max(score_en, score_cn)

        evidence = f"名称相似度 {name_score:.2f}"
        # 图片完全同名 => 强证据，直接判同款。
        img_hit = bool(in_imgs & _image_basenames(p.get("product_images", [])))
        if img_hit:
            name_score = max(name_score, 0.95)
            evidence = "图片特征命中 + " + evidence

        if name_score >= NAME_THRESHOLD or img_hit:
            matched.append((p["sku"], round(name_score, 3), evidence))

    matched.sort(key=lambda x: x[1], reverse=True)
    return {
        "is_duplicate": bool(matched),
        "matched_skus": [m[0] for m in matched],
        "best_score": matched[0][1] if matched else 0.0,
        "evidence": matched[0][2] if matched else "产品库无相似款",
    }


def seed_products(products: list[dict]) -> int:
    """批量写入/更新产品库（演示与测试用）。返回写入条数。"""
    n = 0
    for d in products:
        imgs = d.get("product_images") or []
        if isinstance(imgs, str):
            imgs = [imgs]
        store.upsert_product(
            sku=str(d.get("SKU") or d.get("sku")),
            title_en=str(d.get("product_title_en", "")),
            title_cn=str(d.get("product_title_cn", "")),
            images=[str(x) for x in imgs],
        )
        n += 1
    return n
