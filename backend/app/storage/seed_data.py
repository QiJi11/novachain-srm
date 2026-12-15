"""Synthetic supply-chain SKUs, compliance policies, and built-in demo quotes for NovaChain Supply."""

from __future__ import annotations

from app.schemas import ComplianceRule, SkuCatalogItem


SKU_CATALOG: list[SkuCatalogItem] = [
    SkuCatalogItem(
        sku_id="STD-SKU-1001",
        name="工业级无刷离心风机 48V",
        category="机电动力",
        spec="48V DC / 120W / IP54 / 风量 420m3/h",
        unit="台",
        benchmark_price=680.0,
        tolerance_pct=8.0,
        min_order_qty=10,
        max_lead_time_days=14,
        aliases=["无刷风机 48V", "48V离心风机", "BLDC Blower 48V 120W"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1002",
        name="304不锈钢食品级卡箍接头 DN50",
        category="管件阀门",
        spec="SUS304 / DN50 / 快装卡盘 / 硅胶密封圈",
        unit="套",
        benchmark_price=42.5,
        tolerance_pct=8.0,
        min_order_qty=50,
        max_lead_time_days=10,
        aliases=["304卡箍 DN50", "卫生级快装接头 DN50", "SUS304 Clamp DN50"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1003",
        name="PLC 可编程逻辑控制器 16DI/16DO",
        category="工业控制",
        spec="24V DC / Modbus-TCP + RS485 / 导轨安装",
        unit="台",
        benchmark_price=1250.0,
        tolerance_pct=8.0,
        min_order_qty=2,
        max_lead_time_days=15,
        aliases=["16路PLC控制器", "Modbus PLC模块", "工业PLC 16进16出"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1004",
        name="高硼硅耐热玻璃精华滴管瓶 30ml",
        category="包材容器",
        spec="30ml / 磨砂白 / 铝氧化金色胶头滴管",
        unit="个",
        benchmark_price=3.6,
        tolerance_pct=10.0,
        min_order_qty=1000,
        max_lead_time_days=18,
        aliases=["30ml精华滴管瓶", "磨砂玻璃滴管瓶", "30ml Dropper Bottle"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1005",
        name="双列深沟球轴承 6205-2RS",
        category="机械传动",
        spec="内径25mm / 外径52mm / 双面橡胶密封 / P5精度",
        unit="个",
        benchmark_price=18.5,
        tolerance_pct=8.0,
        min_order_qty=100,
        max_lead_time_days=7,
        aliases=["6205-2RS轴承", "6205密封球轴承", "Bearing 6205-2RS"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1006",
        name="热敏不干胶条码标签纸 60x40mm",
        category="仓储耗材",
        spec="60x40mm / 三防热敏 / 1000张/卷 / 40mm管芯",
        unit="卷",
        benchmark_price=12.0,
        tolerance_pct=10.0,
        min_order_qty=50,
        max_lead_time_days=5,
        aliases=["60*40三防热敏标签", "热敏条码纸 60x40", "Thermal Label 60x40"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1007",
        name="伺服电机驱动器 750W EtherCAT",
        category="机电动力",
        spec="750W / 220V AC / EtherCAT 总线 / 23位编码器",
        unit="套",
        benchmark_price=1820.0,
        tolerance_pct=8.0,
        min_order_qty=1,
        max_lead_time_days=14,
        aliases=["750W伺服套装", "EtherCAT伺服驱动", "750W Servo Drive"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1008",
        name="聚丙烯防静电周转箱 600x400x280mm",
        category="仓储物流",
        spec="ESD抗静电 PP料 / 带防尘盖 / 承重35kg",
        unit="个",
        benchmark_price=48.0,
        tolerance_pct=8.0,
        min_order_qty=20,
        max_lead_time_days=7,
        aliases=["ESD防静电箱 600*400", "防静电塑料周转箱", "ESD Crate 600x400"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1009",
        name="光电漫反射接近开关 NPN 常开",
        category="传感检测",
        spec="检测距离30cm / DC 10-30V / M18螺纹 / 2m线",
        unit="个",
        benchmark_price=36.0,
        tolerance_pct=8.0,
        min_order_qty=20,
        max_lead_time_days=7,
        aliases=["M18光电传感器", "NPN漫反射开关", "Photoelectric Sensor M18"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1010",
        name="铝型材欧标流水线工作台架 4040",
        category="结构型材",
        spec="4040国标/欧标阳极氧化铝 / 槽宽8mm / 含角码",
        unit="米",
        benchmark_price=34.0,
        tolerance_pct=8.0,
        min_order_qty=30,
        max_lead_time_days=10,
        aliases=["4040工业铝型材", "欧标4040型材", "4040 Aluminum Extrusion"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1011",
        name="工业级千兆非网管8口交换机",
        category="网络通讯",
        spec="8x1000M RJ45 / -40~75C 宽温 / 双电源冗余",
        unit="台",
        benchmark_price=460.0,
        tolerance_pct=8.0,
        min_order_qty=2,
        max_lead_time_days=10,
        aliases=["8口工业交换机", "导轨千兆工业交换机", "8-Port Industrial Switch"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1012",
        name="双组份导热硅脂灌封胶 1kg",
        category="化工辅料",
        spec="导热系数 2.0 W/mK / UL94 V-0 / 1:1双组分",
        unit="桶",
        benchmark_price=145.0,
        tolerance_pct=8.0,
        min_order_qty=10,
        max_lead_time_days=12,
        aliases=["导热灌封胶 1kg", "双组分有机硅灌封胶", "Thermal Potting Silicone"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1013",
        name="五层瓦楞加硬外贸出口纸箱 50x40x35cm",
        category="包材容器",
        spec="BC楞 / 边压>=6500N/m / 空白无印刷",
        unit="个",
        benchmark_price=7.8,
        tolerance_pct=10.0,
        min_order_qty=200,
        max_lead_time_days=7,
        aliases=["五层加硬纸箱 50x40x35", "重型瓦楞快递箱", "5-Ply Carton 50x40x35"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1014",
        name="电磁比例流量控制阀 24V G1/2",
        category="管件阀门",
        spec="黄铜阀体 / G1/2内螺纹 / 4-20mA控制",
        unit="个",
        benchmark_price=390.0,
        tolerance_pct=8.0,
        min_order_qty=4,
        max_lead_time_days=14,
        aliases=["24V比例电磁阀", "G1/2流量比例阀", "Proportional Solenoid Valve"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1015",
        name="工业级扫码枪 有线二维CMOS",
        category="仓储耗材",
        spec="USB-HID / 识别屏幕码及破损DM码 / IP52",
        unit="把",
        benchmark_price=215.0,
        tolerance_pct=8.0,
        min_order_qty=5,
        max_lead_time_days=7,
        aliases=["二维工业扫码枪", "有线CMOS条码枪", "2D Barcode Scanner"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1016",
        name="防爆型温湿度变送器 RS485",
        category="传感检测",
        spec="精度+-0.3C / Modbus-RTU / Ex d IIC T6",
        unit="台",
        benchmark_price=520.0,
        tolerance_pct=8.0,
        min_order_qty=2,
        max_lead_time_days=14,
        aliases=["RS485温湿度传感器", "防爆温湿度探头", "Ex Temp Humidity Transmitter"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1017",
        name="真空镀铝防潮自封包装袋 20x30cm",
        category="包材容器",
        spec="双面20丝 / 食品级PET+AL+PE / 易撕口",
        unit="千个",
        benchmark_price=280.0,
        tolerance_pct=10.0,
        min_order_qty=5,
        max_lead_time_days=10,
        aliases=["铝箔防潮袋 20x30", "镀铝自封袋", "Foil Barrier Bag 20x30"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1018",
        name="线性导轨滑块模组 MGN12H 600mm",
        category="机械传动",
        spec="12mm导轨长600mm / 加长滑块 / 碳钢镀铬",
        unit="套",
        benchmark_price=168.0,
        tolerance_pct=8.0,
        min_order_qty=5,
        max_lead_time_days=10,
        aliases=["MGN12H直线导轨 600mm", "微型线性滑轨", "Linear Rail MGN12H"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1019",
        name="开关电源 24V 10A 240W 导轨式",
        category="工业控制",
        spec="输入110-240V AC / 输出24V 10A / 过载短路保护",
        unit="台",
        benchmark_price=118.0,
        tolerance_pct=8.0,
        min_order_qty=5,
        max_lead_time_days=7,
        aliases=["24V 240W导轨电源", "DIN开关电源 24V 10A", "DIN Rail PSU 24V 240W"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1020",
        name="化妆品乳化均质泵头 24/410",
        category="包材容器",
        spec="24牙 / 白色PP / 每次出液量 2.0ml / 配防尘罩",
        unit="千个",
        benchmark_price=420.0,
        tolerance_pct=10.0,
        min_order_qty=5,
        max_lead_time_days=15,
        aliases=["24/410乳液泵头", "2ml定量按压泵", "Lotion Pump 24/410"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1021",
        name="工业级边缘网关 ARM64 4G+网口",
        category="网络通讯",
        spec="四核ARM / 2GB RAM / 双网口+RS485 / Docker支持",
        unit="台",
        benchmark_price=890.0,
        tolerance_pct=8.0,
        min_order_qty=2,
        max_lead_time_days=14,
        aliases=["工业物联网边缘网关", "MQTT采集网关", "Industrial Edge Gateway"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1022",
        name="无尘室丁腈防静电手套 L码",
        category="仓储耗材",
        spec="Class 1000 / 无粉防滑指尖 / 100只/盒",
        unit="盒",
        benchmark_price=32.0,
        tolerance_pct=10.0,
        min_order_qty=40,
        max_lead_time_days=5,
        aliases=["Class1000丁腈手套", "无尘防静电手套L", "Cleanroom Nitrile Gloves"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1023",
        name="称重传感器悬臂梁 500kg OIML",
        category="传感检测",
        spec="合金钢 / 500kg / 灵敏度 2.0mV/V / IP67",
        unit="只",
        benchmark_price=260.0,
        tolerance_pct=8.0,
        min_order_qty=4,
        max_lead_time_days=12,
        aliases=["500kg悬臂梁传感器", "料斗称重传感器", "Load Cell 500kg"],
    ),
    SkuCatalogItem(
        sku_id="STD-SKU-1024",
        name="食品级硅胶耐高温软管 12x16mm",
        category="管件阀门",
        spec="内径12mm 外径16mm / -40~200C / 100米/卷",
        unit="卷",
        benchmark_price=310.0,
        tolerance_pct=8.0,
        min_order_qty=2,
        max_lead_time_days=10,
        aliases=["12x16食品硅胶管", "耐高温透明硅胶软管", "Silicone Tubing 12x16"],
    ),
]


COMPLIANCE_RULES: list[ComplianceRule] = [
    ComplianceRule(
        rule_id="POL-01",
        title="单品报价溢价警戒线（>8%）",
        category="价格合规",
        severity="MEDIUM",
        description="单品报价超出历史基准价 8% 且不超过 15% 时，需触发议价复核并留存比价依据。",
        threshold_value="8% < variance <= 15%",
        keywords=["单价", "溢价", "基准价", "偏高", "8%", "比价", "价格偏差"],
    ),
    ComplianceRule(
        rule_id="POL-02",
        title="单品报价严重超标红线（>15%）",
        category="价格合规",
        severity="HIGH",
        description="单品报价超出历史基准价 15% 时，禁止自动批准，必须退回供应商重新报价或拆单转签。",
        threshold_value="variance > 15%",
        keywords=["严重超标", "15%", "高价", "重新报价", "退回", "溢价红线"],
    ),
    ComplianceRule(
        rule_id="POL-03",
        title="预付款比例上限限制（<=30%）",
        category="付款条款",
        severity="HIGH",
        description="非定制战略物料预付款比例不得超过 30%；标准品推荐月结 Net-30 或货到验收付款。",
        threshold_value="prepay_pct <= 30%",
        keywords=["预付", "付款", "账期", "Net-30", "定金", "全款", "80%", "50%"],
    ),
    ComplianceRule(
        rule_id="POL-04",
        title="采购单笔金额人工审批门槛（>=5000元）",
        category="审批权限",
        severity="MEDIUM",
        description="所有写入 ERP 的采购单必须先经过预览、Payload SHA-256 哈希锁定与人工确认审批。",
        threshold_value="always HITL",
        keywords=["审批", "HITL", "写库", "ERP", "人工确认", "幂等"],
    ),
    ComplianceRule(
        rule_id="POL-05",
        title="标准物料交期上限（<=18天或超SKU上限）",
        category="交付履约",
        severity="MEDIUM",
        description="标准件交期超过对应 SKU 允许的最大交期或超过 18 天时，需标注停线风险并确认备货方案。",
        threshold_value="lead_time <= sku.max_lead_time_days",
        keywords=["交期", "货期", "交付周期", "天", "延迟", "备货", "超期"],
    ),
    ComplianceRule(
        rule_id="POL-06",
        title="最小起订量（MOQ）与数量有效性校验",
        category="订单规范",
        severity="HIGH",
        description="采购数量必须为正数且满足标准 SKU 最小起订量（或获得小单豁免批注），负数或零数量直接拦截。",
        threshold_value="quantity > 0",
        keywords=["MOQ", "起订量", "数量", "负数", "缺单位", "异常"],
    ),
    ComplianceRule(
        rule_id="POL-07",
        title="未入库物料（空召回）保守人工建档",
        category="主数据治理",
        severity="HIGH",
        description="当标准物料库检索低于相关性阈值（空召回）时，严禁强行凑数匹配近似 SKU，必须标记待建档。",
        threshold_value="empty_recall == true",
        keywords=["未入库", "新物料", "空召回", "主数据", "未知SKU", "建档"],
    ),
    ComplianceRule(
        rule_id="POL-08",
        title="结算币种规范（默认 CNY 含税）",
        category="财务税务",
        severity="MEDIUM",
        description="境内供应链结算应使用 CNY 含 13% 增值税专票口径，外币结算需额外走外汇与汇率锁汇审批。",
        threshold_value="currency == CNY",
        keywords=["币种", "USD", "美元", "欧元", "汇率", "含税", "CNY"],
    ),
    ComplianceRule(
        rule_id="POL-09",
        title="机电与控制设备质保期底线（>=12个月）",
        category="质量保障",
        severity="MEDIUM",
        description="机电动力、工业控制与传感类采购质保期不得低于 12 个月，缺少质保条款需退回补齐。",
        threshold_value="warranty_months >= 12",
        keywords=["质保", "保修", "售后", "12个月", "质量"],
    ),
    ComplianceRule(
        rule_id="POL-10",
        title="黑名单与异常关联供应商拦截",
        category="合规风控",
        severity="CRITICAL",
        description="命中违约黑名单或虚构空壳名录的供应商报价单直接判为 CRITICAL 并禁止生成 ERP 正式单据。",
        threshold_value="not in blacklist",
        keywords=["黑名单", "失信", "关联", "风控", "禁入"],
    ),
    ComplianceRule(
        rule_id="POL-11",
        title="包材类容差放宽窗口（<=10%）",
        category="价格合规",
        severity="LOW",
        description="纸箱、玻璃瓶、铝箔袋等印刷/包材类受纸浆与玻纤原料波动影响，允许基准价 ±10% 浮动。",
        threshold_value="category == 包材容器 -> 10%",
        keywords=["包材", "纸箱", "滴管瓶", "容差", "10%"],
    ),
    ComplianceRule(
        rule_id="POL-12",
        title="参数畸形文本清洗与强制结构化校验",
        category="数据质量",
        severity="MEDIUM",
        description="价格、数量含货币符号、全角字符或千分位逗号时需经清洗层自愈并留痕；缺失关键字段则中断落库。",
        threshold_value="strict pydantic schema",
        keywords=["清洗", "自愈", "格式", "畸形", "逗号", "货币符号"],
    ),
]


BLACKLISTED_SUPPLIERS = {"星辉空壳贸易有限公司", "宏远违规建材厂"}


DEMO_QUOTES: dict[str, dict[str, str]] = {
    "demo_compliant": {
        "demo_id": "demo_compliant",
        "title": "场景1：标准合规报价单（可直接审批入库）",
        "subtitle": "3项标准机电/控制/耗材，价格在基准±5%内，Net-30月结，演示端到端全自动核审 + HITL写回",
        "filename": "quote_compliant_novachain.md",
        "raw_text": (
            "供应商: 苏州精工智控科技有限公司\n"
            "报价单号: Q-20261215-001\n"
            "付款条款: Net-30\n"
            "结算币种: CNY\n"
            "质保期: 18个月\n\n"
            "| 行号 | 物料名称 | 规格型号 | 数量 | 单位 | 含税单价 | 交期(天) |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| 1 | 工业级无刷离心风机 48V | 48V DC / 120W / IP54 | 20 | 台 | 695.00 | 10 |\n"
            "| 2 | PLC 可编程逻辑控制器 16DI/16DO | 24V DC / Modbus-TCP | 4 | 台 | 1230.00 | 12 |\n"
            "| 3 | 开关电源 24V 10A 240W 导轨式 | 24V 10A 导轨式 | 12 | 台 | 115.00 | 5 |\n"
        ),
    },
    "demo_high_risk": {
        "demo_id": "demo_high_risk",
        "title": "场景2：高风险违规 + 未入库SKU空召回拦截",
        "subtitle": "含单价超基准22%、预付80%违规条款、交期45天超期、未知定制SKU空召回兜底",
        "filename": "quote_high_risk_audit.md",
        "raw_text": (
            "供应商: 华东迅捷自动化设备商行\n"
            "报价单号: Q-20261215-088\n"
            "付款条款: 预付80%发货前付清\n"
            "结算币种: CNY\n"
            "质保期: 6个月\n\n"
            "| 行号 | 物料名称 | 规格型号 | 数量 | 单位 | 含税单价 | 交期(天) |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| 1 | 伺服电机驱动器 750W EtherCAT | 750W / 220V / EtherCAT | 3 | 套 | 2220.00 | 45 |\n"
            "| 2 | 304不锈钢食品级卡箍接头 DN50 | SUS304 / DN50 | 80 | 套 | 47.20 | 8 |\n"
            "| 3 | 高硼硅耐热玻璃精华滴管瓶 30ml | 30ml / 磨砂白 | 500 | 个 | 3.75 | 14 |\n"
            "| 4 | 量子激光纳米超导冷却模组 X99 | 非标定制实验件 | 2 | 套 | 9800.00 | 30 |\n"
        ),
    },
    "demo_malformed_edge": {
        "demo_id": "demo_malformed_edge",
        "title": "场景3：畸形格式清洗与参数自愈边界测试",
        "subtitle": "混杂 ¥1,280.00 千分位货币符号、全角空格、单位别名、异常小数量，验证 Pydantic 自愈与边界拦截",
        "filename": "quote_malformed_self_heal.md",
        "raw_text": (
            "供应商:   宁波科瑞精密器件厂  \n"
            "报价单号: Q-20261215-907\n"
            "付款条款: 预付20% 货到Net-30\n"
            "结算币种: RMB\n"
            "质保期: 12个月\n\n"
            "| 行号 | 物料名称 | 规格型号 | 数量 | 单位 | 含税单价 | 交期(天) |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| 1 | 工业级边缘网关 ARM64 4G+网口 | 四核ARM / 2GB / 双网口 | 3 | 台 | ¥1,080.00 | 12天 |\n"
            "| 2 | 6205-2RS轴承 | 25x52mm 密封球轴承 | 60 | 只 | ￥19.20 | 6 |\n"
            "| 3 | 五层瓦楞加硬外贸出口纸箱 50x40x35cm | BC楞 无印刷 | 300 | 个 | 8.10 元 | 7 |\n"
        ),
    },
}


INITIAL_ENTERPRISE_SEED_QUOTES: list[dict[str, str]] = [
    {
        "run_id": "run-seed-001",
        "filename": "QT-20261212-104_苏州精工智控.md",
        "decision": "approve",
        "reviewer": "张敏(采购经理)",
        "note": "年度框架协议内价格一致，准予下发 ERP",
        "raw_text": (
            "供应商: 苏州精工智控科技有限公司\n"
            "报价单号: QT-20261212-104\n"
            "付款条款: Net-30\n"
            "结算币种: CNY\n"
            "质保期: 24个月\n\n"
            "| 行号 | 物料名称 | 规格型号 | 数量 | 单位 | 含税单价 | 交期(天) |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| 1 | 工业级无刷离心风机 48V | 48V DC / 120W / IP54 | 15 | 台 | 675.00 | 10 |\n"
            "| 2 | 开关电源 24V 10A 240W 导轨式 | 24V 10A 导轨式 | 20 | 台 | 116.00 | 5 |\n"
        ),
    },
    {
        "run_id": "run-seed-002",
        "filename": "QT-20261213-219_昆山恒瑞传感.md",
        "decision": "approve",
        "reviewer": "张敏(采购经理)",
        "note": "传感与控制备件紧急补库，核价无异常",
        "raw_text": (
            "供应商: 昆山恒瑞传感自动化有限公司\n"
            "报价单号: QT-20261213-219\n"
            "付款条款: Net-30\n"
            "结算币种: CNY\n"
            "质保期: 12个月\n\n"
            "| 行号 | 物料名称 | 规格型号 | 数量 | 单位 | 含税单价 | 交期(天) |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| 1 | 光电漫反射接近开关 NPN 常开 | M18 30cm | 40 | 个 | 35.50 | 6 |\n"
            "| 2 | 工业级千兆非网管8口交换机 | 8x1000M 双电源 | 4 | 台 | 458.00 | 8 |\n"
        ),
    },
    {
        "run_id": "run-seed-003",
        "filename": "QT-20261214-052_星辉空壳贸易.md",
        "decision": "reject",
        "reviewer": "张敏(采购经理)",
        "note": "命中风控黑名单供应商 [POL-10]，退回并冻结准入",
        "raw_text": (
            "供应商: 星辉空壳贸易有限公司\n"
            "报价单号: QT-20261214-052\n"
            "付款条款: 预付50%\n"
            "结算币种: CNY\n"
            "质保期: 12个月\n\n"
            "| 行号 | 物料名称 | 规格型号 | 数量 | 单位 | 含税单价 | 交期(天) |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| 1 | 双列深沟球轴承 6205-2RS | 25x52mm | 120 | 个 | 21.50 | 7 |\n"
        ),
    },
    {
        "run_id": "run-seed-004",
        "filename": "QT-20261215-001_苏州精工智控.md",
        "decision": "pending",
        "reviewer": "",
        "note": "",
        "raw_text": DEMO_QUOTES["demo_compliant"]["raw_text"],
    },
    {
        "run_id": "run-seed-005",
        "filename": "QT-20261215-088_华东迅捷自动化.md",
        "decision": "pending",
        "reviewer": "",
        "note": "",
        "raw_text": DEMO_QUOTES["demo_high_risk"]["raw_text"],
    },
]
