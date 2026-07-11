"""数据模型与 ERP 字段映射（零依赖：标准库 dataclass）。

严格对齐需求说明书：
- 3.3 选品 Agent ERP 输入字段
- 3.4 选品 Agent 输出字段
- 3.5 产品库字段
- 4.6 报价 Agent ERP 输入字段
- 4.7 报价 Agent 输出字段

内部统一用 snake_case，对外用 ``to_erp_dict()`` 映射回 ERP 原始 key
（含带空格 / PascalCase 的字段，如 "Product Development Recommendation"）。
需求 5.6：Agent 输出必须为结构化数据，本模块提供 from_dict 校验入口。
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Optional


class TaskType(str, Enum):
    SELECTION = "selection"   # 选品判断任务
    QUOTATION = "quotation"   # 报价/询盘任务
    UNKNOWN = "unknown"


class DuplicateStatus(str, Enum):
    DEVELOPED = "已开发"
    NEW = "未开发"


class RiskLevel(str, Enum):
    HIGH = "高"
    MEDIUM = "中"
    LOW = "低"


class DevRecommendation(str, Enum):
    DEVELOP = "建议开发"
    CAUTION = "谨慎开发"
    REJECT = "不建议开发"


class SchemaError(ValueError):
    """输入校验失败（需求 7.1「ERP 任务接收接口」要求可识别非法输入）。"""


def _require(d: dict, key: str) -> Any:
    if key not in d or d[key] in (None, ""):
        raise SchemaError(f"缺少必填字段: {key}")
    return d[key]


# ---------------------------------------------------------------------------
# 选品 Agent —— 3.3 输入
# ---------------------------------------------------------------------------
@dataclass
class SelectionInput:
    mpid: str                       # Mpid: potential product ID
    product_title_en: str = ""      # 竞品英文标题
    product_images: list[str] = field(default_factory=list)
    competitor_link: str = ""       # 竞品链接
    price: Optional[float] = None   # 竞品售价
    category: str = ""              # 产品类目
    marketplace: str = ""           # 站点，例如 Amazon US

    @classmethod
    def from_dict(cls, d: dict) -> "SelectionInput":
        imgs = d.get("product_images") or []
        if isinstance(imgs, str):
            imgs = [imgs]
        price = d.get("price")
        try:
            price = float(price) if price not in (None, "") else None
        except (TypeError, ValueError):
            price = None
        return cls(
            mpid=str(_require(d, "Mpid") if "Mpid" in d else _require(d, "mpid")),
            product_title_en=str(d.get("product_title_en", "")),
            product_images=[str(x) for x in imgs],
            competitor_link=str(d.get("competitor_link", "")),
            price=price,
            category=str(d.get("category", "")),
            marketplace=str(d.get("marketplace", "")),
        )


# ---------------------------------------------------------------------------
# 选品 Agent —— 3.4 输出
# ---------------------------------------------------------------------------
@dataclass
class SelectionOutput:
    mpid: str
    product_name_cn: str = ""
    product_name_en: str = ""
    category: str = ""
    core_function: str = ""
    selling_points: list[str] = field(default_factory=list)
    duplicate_status: str = DuplicateStatus.NEW.value
    matched_skus: list[str] = field(default_factory=list)
    risk_level: str = RiskLevel.LOW.value
    risk_items: list[str] = field(default_factory=list)
    compliance_notes: list[str] = field(default_factory=list)  # 非否决性认证提示（FCC/CE/RoHS…）
    market_result: str = ""
    suggested_price: Optional[float] = None
    recommendation: str = ""            # Product Development Recommendation
    # —— 可追溯性（需求 3.2(3) / 7.3）——
    rejected_round: Optional[int] = None   # 在第几轮被否决（1/2/3），None=未被否决
    basis: list[str] = field(default_factory=list)  # 判定依据

    def to_erp_dict(self) -> dict[str, Any]:
        return {
            "Mpid": self.mpid,
            "product_name_cn": self.product_name_cn,
            "product_name_en": self.product_name_en,
            "category": self.category,
            "core_function": self.core_function,
            "selling_points": self.selling_points,
            "duplicate_status": self.duplicate_status,
            "matched_skus": self.matched_skus,
            "risk_level": self.risk_level,
            "risk_items": self.risk_items,
            "compliance_notes": self.compliance_notes,
            "market_result": self.market_result,
            "suggested_price": self.suggested_price,
            "Product Development Recommendation": self.recommendation,
            "rejected_round": self.rejected_round,
            "basis": self.basis,
        }


# ---------------------------------------------------------------------------
# 产品库 —— 3.5
# ---------------------------------------------------------------------------
@dataclass
class Product:
    sku: str
    product_title_en: str = ""
    product_title_cn: str = ""
    product_images: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "Product":
        imgs = d.get("product_images") or []
        if isinstance(imgs, str):
            imgs = [imgs]
        return cls(
            sku=str(_require(d, "SKU") if "SKU" in d else _require(d, "sku")),
            product_title_en=str(d.get("product_title_en", "")),
            product_title_cn=str(d.get("product_title_cn", "")),
            product_images=[str(x) for x in imgs],
        )


# ---------------------------------------------------------------------------
# 报价 Agent —— 4.6 输入
# ---------------------------------------------------------------------------
@dataclass
class SupplierRef:
    supplier_id: str
    supplier_name: str = ""
    item_id: str = ""   # 1688 商品 ID


@dataclass
class QuotationInput:
    pid: str
    recommendation: str = ""        # Product Development Recommendation（选品输出）
    product_name_cn: str = ""
    product_title_en: str = ""
    product_images: list[str] = field(default_factory=list)
    supplier_list: list[SupplierRef] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "QuotationInput":
        imgs = d.get("product_images") or []
        if isinstance(imgs, str):
            imgs = [imgs]
        suppliers: list[SupplierRef] = []
        for s in (d.get("supplier_list") or []):
            if isinstance(s, str):
                suppliers.append(SupplierRef(supplier_id=s))
            else:
                suppliers.append(SupplierRef(
                    supplier_id=str(s.get("supplier_id", "")),
                    supplier_name=str(s.get("supplier_name", "")),
                    item_id=str(s.get("item_id", "")),
                ))
        return cls(
            pid=str(_require(d, "pid")),
            recommendation=str(d.get("Product Development Recommendation", d.get("recommendation", ""))),
            product_name_cn=str(d.get("product_name_cn", "")),
            product_title_en=str(d.get("product_title_en", "")),
            product_images=[str(x) for x in imgs],
            supplier_list=suppliers,
        )


# ---------------------------------------------------------------------------
# 报价 Agent —— 4.7 输出（每个供应商一条）
# ---------------------------------------------------------------------------
@dataclass
class QuotationItem:
    pid: str
    supplier_id: str
    supplier_name: str = ""
    item_id: str = ""
    item_status: str = ""           # Item status: 与 potential product 是否一致
    price_30: Optional[float] = None
    price_50: Optional[float] = None
    price_100: Optional[float] = None
    moq: Optional[int] = None
    lead_time: str = ""             # 大货交期
    package_info: str = ""
    repackaging_fee: Optional[float] = None
    customization: Optional[bool] = None
    customization_fee: Optional[float] = None
    package_size: str = ""
    package_weight: str = ""
    other_specifications_quotation: str = ""
    recommended_supplier: bool = False
    recommendation_reason: str = ""
    # —— 报价有效性（需求 4.2）+ 异常报价（需求 2.2/4.1）——
    validity: str = ""              # 有效 / 不完整 / 无效
    missing_fields: list[str] = field(default_factory=list)
    anomalies: list[str] = field(default_factory=list)

    def to_erp_dict(self) -> dict[str, Any]:
        return {
            "pid": self.pid,
            "supplier_id": self.supplier_id,
            "supplier_name": self.supplier_name,
            "item_id": self.item_id,
            "Item status": self.item_status,
            "price_30": self.price_30,
            "price_50": self.price_50,
            "price_100": self.price_100,
            "moq": self.moq,
            "lead_time": self.lead_time,
            "package_info": self.package_info,
            "Repackaging Fee": self.repackaging_fee,
            "customization": self.customization,
            "customization_fee": self.customization_fee,
            "Package size": self.package_size,
            "Package weight": self.package_weight,
            "Other Specifications Quotation": self.other_specifications_quotation,
            "recommended_supplier": self.recommended_supplier,
            "recommendation_reason": self.recommendation_reason,
            "validity": self.validity,
            "missing_fields": self.missing_fields,
            "anomalies": self.anomalies,
        }


@dataclass
class QuotationOutput:
    """报价 Agent 汇总输出（需求 4.4：返回所有供应商报价 + 推荐最优）。"""
    pid: str
    quotations: list[QuotationItem] = field(default_factory=list)
    recommended_supplier_id: Optional[str] = None
    has_valid_supplier: bool = False
    note: str = ""                  # 无有效供应商时的原因说明（需求 4.4(2)）

    def to_erp_dict(self) -> dict[str, Any]:
        return {
            "pid": self.pid,
            "quotations": [q.to_erp_dict() for q in self.quotations],
            "recommended_supplier_id": self.recommended_supplier_id,
            "has_valid_supplier": self.has_valid_supplier,
            "note": self.note,
        }


def dataclass_to_dict(obj: Any) -> dict:
    return asdict(obj)
