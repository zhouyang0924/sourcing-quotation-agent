"""schema 与 ERP 字段映射测试（需求 3.3/3.4/4.6/4.7/5.6）。"""
from __future__ import annotations

import pytest

from app.schemas import (QuotationInput, QuotationItem, SchemaError,
                         SelectionInput, SelectionOutput)


def test_selection_input_requires_mpid():
    with pytest.raises(SchemaError):
        SelectionInput.from_dict({"product_title_en": "X"})


def test_selection_input_parses_fields():
    inp = SelectionInput.from_dict({
        "Mpid": "MP1", "product_title_en": "Water Bottle",
        "product_images": "http://img/a.jpg", "price": "12.5",
        "category": "Kitchen", "marketplace": "Amazon US",
    })
    assert inp.mpid == "MP1"
    assert inp.product_images == ["http://img/a.jpg"]
    assert inp.price == 12.5


def test_selection_output_erp_keys():
    out = SelectionOutput(mpid="MP1", recommendation="建议开发")
    d = out.to_erp_dict()
    assert d["Product Development Recommendation"] == "建议开发"
    assert d["Mpid"] == "MP1"


def test_quotation_input_parses_supplier_list():
    qi = QuotationInput.from_dict({
        "pid": "P1",
        "Product Development Recommendation": "建议开发",
        "supplier_list": [{"supplier_id": "S1", "item_id": "168801"}],
    })
    assert qi.pid == "P1"
    assert qi.recommendation == "建议开发"
    assert qi.supplier_list[0].supplier_id == "S1"


def test_quotation_item_erp_keys():
    item = QuotationItem(pid="P1", supplier_id="S1", item_status="一致")
    d = item.to_erp_dict()
    assert "Item status" in d and "Repackaging Fee" in d
    assert "Other Specifications Quotation" in d
