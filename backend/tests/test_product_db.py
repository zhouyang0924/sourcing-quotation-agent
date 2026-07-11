"""产品库查重测试（需求 3.1 首轮 / 3.5）。"""
from __future__ import annotations

from app.tools import product_db


def test_seed_and_match():
    product_db.seed_products([
        {"SKU": "SKU-001", "product_title_en": "Wireless Mouse",
         "product_title_cn": "无线鼠标", "product_images": ["m1.jpg"]},
    ])
    dup = product_db.check_duplicate("无线鼠标", "Wireless Mouse", "Computer", [])
    assert dup["is_duplicate"] is True
    assert "SKU-001" in dup["matched_skus"]


def test_no_match_for_unrelated():
    product_db.seed_products([
        {"SKU": "SKU-001", "product_title_en": "Wireless Mouse",
         "product_title_cn": "无线鼠标"},
    ])
    dup = product_db.check_duplicate("瑜伽垫", "Yoga Mat", "Sports", [])
    assert dup["is_duplicate"] is False


def test_image_feature_match():
    product_db.seed_products([
        {"SKU": "SKU-002", "product_title_en": "Thing",
         "product_title_cn": "东西", "product_images": ["https://cdn/x/abc.jpg"]},
    ])
    dup = product_db.check_duplicate("完全不同", "Totally Different", "Misc",
                                     ["https://other/abc.jpg"])
    assert dup["is_duplicate"] is True
