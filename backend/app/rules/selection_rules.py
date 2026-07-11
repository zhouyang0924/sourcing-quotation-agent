"""选品 Agent 业务规则库（需求 3.1 / 5.2）。

规则为确定性数据 + 纯函数扫描：
- 既是 **mock 模式** 的判定依据（离线零依赖可跑、可自检）；
- 也是 **LLM 模式** 的接地线索（grounding），降低模型自由发挥（需求 5.3/5.5）。

风险分两类，避免「例行认证」被误当否决项：
- **否决性风险**（``ALL_RISK_RULES``）：次轮命中即「不建议开发」（合规/知识产权/安全）。
- **非否决性提示**（``ADVISORY_RULES``）：命中只提示需办理认证（FCC/CE/RoHS 等），不否决，
  surfaced 为 ``compliance_notes``。

每个规则集带 ``VERSION``，便于后续新增 / 修改 / 版本管理（需求 5.2）。
"""
from __future__ import annotations

from dataclasses import dataclass

VERSION = "selection-rules-2026.06.10"


@dataclass(frozen=True)
class RiskRule:
    keywords: tuple[str, ...]
    risk_type: str          # 命中后写入 risk_items 的具体风险项
    category: str           # compliance / ip / safety
    level: str              # 高 / 中
    basis: str              # 判定依据


@dataclass(frozen=True)
class AdvisoryRule:
    """非否决性合规/认证提示：命中只提示需办理认证，不否决开发。"""
    keywords: tuple[str, ...]
    note: str


@dataclass(frozen=True)
class MarketRule:
    keywords: tuple[str, ...]
    dimension: str          # demand / competition / cycle / logistics
    issue: str              # 市场问题描述
    hard: bool              # True=硬伤(=>不建议)，False=顾虑(=>谨慎)


# —— 次轮·合规风险（否决性：食品/食品接触/儿童/医疗/化妆品/烟草/药品/管制/濒危）——
COMPLIANCE_RULES: tuple[RiskRule, ...] = (
    RiskRule(("食品", "food", "零食", "饮料", "edible", "茶叶", "咖啡豆"), "食品类", "compliance", "高", "食品类目需 FDA/食品经营许可，认证难度高"),
    RiskRule(("食品接触", "餐具", "水杯", "tableware", "cup", "straw", "吸管", "保鲜", "奶瓶", "饭盒", "砧板"), "食品接触类", "compliance", "高", "食品接触材料需 FDA/LFGB 检测"),
    RiskRule(("儿童", "婴儿", "玩具", "kids", "baby", "toy", "infant", "幼儿", "学步", "奶嘴"), "儿童/玩具类", "compliance", "高", "儿童用品需 CPC/CPSIA/EN71 等强制认证"),
    RiskRule(("医疗", "医用", "medical", "按摩仪", "血压", "体温", "理疗", "护具", "助听"), "医疗器械类", "compliance", "高", "医疗器械需医疗资质与高难度认证"),
    RiskRule(("化妆品", "护肤", "cosmetic", "口红", "面膜", "精油", "美瞳", "指甲油"), "化妆品类", "compliance", "高", "化妆品需备案与成分合规"),
    RiskRule(("电子烟", "vape", "烟油", "尼古丁", "nicotine", "tobacco", "烟草"), "烟草/电子烟类", "compliance", "高", "电子烟/烟草受严格管制并被多平台禁售"),
    RiskRule(("保健品", "膳食补充", "supplement", "维生素", "vitamin", "药品", "drug"), "药品/保健品类", "compliance", "高", "药品/膳食补充剂需 FDA 与成分合规"),
    RiskRule(("仿真枪", "弩", "管制刀具", "武器", "weapon", "防身", "pepper spray", "甩棍"), "管制/武器/防卫类", "compliance", "高", "武器/管制器具受法律管制并被平台禁售"),
    RiskRule(("象牙", "ivory", "濒危", "动物毛皮", "fur", "玳瑁"), "濒危/动物制品类", "compliance", "高", "涉 CITES/海关检疫，禁止或严格管制"),
)

# —— 次轮·知识产权风险（否决性：专利/商标/形象/仿冒/版权）——
IP_RULES: tuple[RiskRule, ...] = (
    RiskRule(("专利", "patent", "patented"), "疑似专利风险", "ip", "高", "描述含专利信号，需专利数据库检索"),
    RiskRule(("品牌", "正品", "brand", "licensed", "授权", "联名"), "疑似商标/品牌风险", "ip", "高", "涉品牌/授权，存在商标侵权嫌疑"),
    RiskRule(("迪士尼", "disney", "marvel", "漫威", "卡通形象", "明星同款", "三丽鸥", "宝可梦", "pokemon"), "疑似形象侵权", "ip", "高", "知名 IP 形象，侵权风险高"),
    RiskRule(("高仿", "replica", "山寨", "fake brand", "a货"), "疑似仿冒", "ip", "高", "仿冒正品涉商标侵权与平台封号"),
    RiskRule(("外观设计", "design patent", "独家设计", "外观专利"), "疑似外观专利风险", "ip", "中", "独特外观可能涉外观专利"),
    RiskRule(("字体", "font", "版权图案", "卡通", "cartoon", "插画"), "版权图案/字体风险", "ip", "中", "卡通/字体/图案可能涉版权"),
)

# —— 次轮·安全风险（否决性：电气/高温/锐器/化学/激光/强磁/气雾/小零件/绳带/重金属）——
SAFETY_RULES: tuple[RiskRule, ...] = (
    RiskRule(("锂电池", "battery", "充电", "电池", "lithium"), "电气/电池安全", "safety", "高", "含电池需 UN38.3/UL 认证，空运受限"),
    RiskRule(("加热", "发热", "高温", "heating", "电热"), "电气/高温安全", "safety", "高", "发热产品存在电气与烫伤隐患"),
    RiskRule(("锋利", "blade", "sharp", "切割", "刀片"), "物理/锐器安全", "safety", "中", "锐器存在物理伤害隐患"),
    RiskRule(("化学", "腐蚀", "易燃", "chemical", "flammable", "喷雾"), "化学安全", "safety", "高", "易燃/腐蚀/化学品运输与合规受限"),
    RiskRule(("激光", "laser", "紫外", "ultraviolet"), "辐射/激光安全", "safety", "中", "激光/紫外需安全等级认证"),
    RiskRule(("磁铁", "强磁", "magnet", "巴克球", "磁力球"), "强磁吞咽安全", "safety", "高", "强磁小件被多国禁售(CPSC)"),
    RiskRule(("气雾", "aerosol", "压力罐", "压缩气体", "高压罐"), "气雾/压力容器安全", "safety", "高", "气雾/压力罐属危险品限运"),
    RiskRule(("小零件", "small parts", "choking", "窒息"), "窒息小零件风险", "safety", "中", "小零件对儿童存窒息风险，需警示标识"),
    RiskRule(("勒颈", "拉绳", "drawstring", "长绳带"), "绳带勒颈风险", "safety", "中", "童装/窗帘绳带勒颈风险受限"),
    RiskRule(("含铅", "含汞", "lead", "mercury", "重金属"), "重金属安全", "safety", "高", "含铅/汞超标禁售"),
)

ALL_RISK_RULES: tuple[RiskRule, ...] = COMPLIANCE_RULES + IP_RULES + SAFETY_RULES

# —— 非否决性合规/认证提示（命中只提示需办证，不否决；surfaced as compliance_notes）——
ADVISORY_RULES: tuple[AdvisoryRule, ...] = (
    AdvisoryRule(("蓝牙", "bluetooth", "wifi", "无线", "wireless", "2.4g"), "电子无线产品需 FCC/CE/SRRC 等无线型号核准"),
    AdvisoryRule(("充电器", "adapter", "电源适配", "插头", "power supply"), "电源类需 UL/PSE/CE 及各国插头标准"),
    AdvisoryRule(("台灯", "灯具", "lamp", "luminaire", "吊灯", "灯带"), "灯具需能效/CE/UL 与目标市场电压适配"),
    AdvisoryRule(("塑料", "plastic", "硅胶", "silicone", "涂层", "coating"), "塑料/涂层需 RoHS/REACH/Prop65 评估"),
    AdvisoryRule(("服装", "面料", "textile", "fabric", "clothing", "内衣"), "纺织品需成分标签与燃烧性能要求"),
)

# —— 第三轮·市场维度（需求真实性 / 竞争格局 / 周期趋势 / 物流成本）——
MARKET_RULES: tuple[MarketRule, ...] = (
    MarketRule(("伪需求", "噱头", "智商税", "无实际用途"), "demand", "疑似伪需求陷阱", True),
    MarketRule(("场景错配", "用不上", "鸡肋"), "demand", "功能场景错配", False),
    MarketRule(("跟风", "网红爆款", "短视频爆款", "faddish"), "demand", "跟风爆款，生命周期短", False),
    MarketRule(("快速迭代", "审美迭代", "更新换代快"), "demand", "迭代过快生命周期短", False),
    MarketRule(("内卷", "价格战", "红海", "9.9", "白菜价"), "competition", "价格严重内卷", True),
    MarketRule(("同质化", "千篇一律", "无差异"), "competition", "同质化竞争过度", False),
    MarketRule(("大牌垄断", "品牌壁垒", "专利垄断"), "competition", "强品牌/专利壁垒", True),
    MarketRule(("amazon basics", "平台自营", "亚马逊自营", "自营挤压"), "competition", "平台自营/大牌挤压", True),
    MarketRule(("评论过万", "listing成熟", "头部垄断"), "competition", "头部 listing 垄断", False),
    MarketRule(("季节性", "节日", "圣诞", "万圣节", "夏季限定"), "cycle", "强季节性，需求波动大", False),
    MarketRule(("夕阳", "淘汰", "过时", "需求下滑"), "cycle", "夕阳品类/需求下滑", True),
    MarketRule(("禁售", "banned", "法规禁", "召回", "recall"), "cycle", "面临法规禁售/召回风险", True),
    MarketRule(("超大件", "重货", "体积大", "oversize", "笨重", "家具"), "logistics", "体积/重量大，物流成本占比过高", True),
    MarketRule(("易碎", "fragile", "玻璃", "陶瓷"), "logistics", "易碎品，头程破损与赔付风险", False),
    MarketRule(("液体", "liquid", "膏体", "gel"), "logistics", "液体/膏体限运与泄漏风险", False),
)


def _scan(text: str, rules, builder) -> list[dict]:
    t = (text or "").lower()
    hits: list[dict] = []
    for r in rules:
        kw = next((k for k in r.keywords if k.lower() in t), None)
        if kw:
            hits.append(builder(r, kw))
    return hits


def scan_risks(text: str) -> list[dict]:
    """扫描次轮三类否决性风险，返回命中清单（确定性）。"""
    return _scan(text, ALL_RISK_RULES, lambda r, kw: {
        "risk_type": r.risk_type, "category": r.category,
        "level": r.level, "evidence": kw, "basis": r.basis,
    })


def scan_advisory(text: str) -> list[dict]:
    """扫描非否决性合规/认证提示，返回 [{note, evidence}]。"""
    return _scan(text, ADVISORY_RULES, lambda r, kw: {"note": r.note, "evidence": kw})


def scan_market(text: str) -> list[dict]:
    """扫描第三轮市场问题，返回命中清单（确定性）。"""
    return _scan(text, MARKET_RULES, lambda m, kw: {
        "dimension": m.dimension, "issue": m.issue, "hard": m.hard, "evidence": kw,
    })
