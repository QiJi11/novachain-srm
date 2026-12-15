"""Generate realistic sample .xlsx and .csv supplier quote files for testing and demos."""

from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import Workbook


SAMPLES_DIR = Path(__file__).resolve().parents[1] / "data" / "samples"


def generate_samples() -> list[Path]:
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []

    # 1. Compliant Excel quote
    wb1 = Workbook()
    ws1 = wb1.active
    ws1.title = "报价明细"
    ws1.append(["供应商", "苏州精工智控科技有限公司"])
    ws1.append(["报价单号", "Q-20261215-001"])
    ws1.append(["付款条款", "Net-30"])
    ws1.append(["结算币种", "CNY"])
    ws1.append(["质保期", "18个月"])
    ws1.append([])
    ws1.append(["行号", "物料名称", "规格型号", "数量", "单位", "含税单价", "交期(天)"])
    ws1.append([1, "工业级无刷离心风机 48V", "48V DC / 120W / IP54", 20, "台", 695.0, 10])
    ws1.append([2, "PLC 可编程逻辑控制器 16DI/16DO", "24V DC / Modbus-TCP", 4, "台", 1230.0, 12])
    ws1.append([3, "开关电源 24V 10A 240W 导轨式", "24V 10A 导轨式", 12, "台", 115.0, 5])
    p1 = SAMPLES_DIR / "sample_compliant_quote.xlsx"
    wb1.save(p1)
    created.append(p1)

    # 2. High-risk Excel quote (overprice + prepay + lead time + unknown SKU)
    wb2 = Workbook()
    ws2 = wb2.active
    ws2.title = "SupplierQuote"
    ws2.append(["供应商", "华东迅捷自动化设备商行"])
    ws2.append(["报价单号", "Q-20261215-088"])
    ws2.append(["付款条款", "预付80%发货前付清"])
    ws2.append(["结算币种", "CNY"])
    ws2.append(["质保期", "6个月"])
    ws2.append([])
    ws2.append(["行号", "物料名称", "规格型号", "数量", "单位", "含税单价", "交期(天)"])
    ws2.append([1, "伺服电机驱动器 750W EtherCAT", "750W / 220V / EtherCAT", 3, "套", 2220.0, 45])
    ws2.append([2, "304不锈钢食品级卡箍接头 DN50", "SUS304 / DN50", 80, "套", 47.2, 8])
    ws2.append([3, "高硼硅耐热玻璃精华滴管瓶 30ml", "30ml / 磨砂白", 500, "个", 3.75, 14])
    ws2.append([4, "量子激光纳米超导冷却模组 X99", "非标定制实验件", 2, "套", 9800.0, 30])
    p2 = SAMPLES_DIR / "sample_high_risk_quote.xlsx"
    wb2.save(p2)
    created.append(p2)

    # 3. Malformed CSV quote testing self-healing & negative qty guard
    p3 = SAMPLES_DIR / "sample_malformed_quote.csv"
    with p3.open("w", encoding="utf-8-sig", newline="") as f:
        f.write("供应商: 宁波科瑞精密器件厂\n")
        f.write("报价单号: Q-20261215-907\n")
        f.write("付款条款: 预付20% 货到Net-30\n")
        f.write("结算币种: RMB\n")
        f.write("质保期: 12个月\n")
        writer = csv.writer(f)
        writer.writerow(["行号", "物料名称", "规格型号", "数量", "单位", "含税单价", "交期(天)"])
        writer.writerow([1, "工业级边缘网关 ARM64 4G+网口", "四核ARM / 2GB / 双网口", 3, "台", "¥1,080.00", "12天"])
        writer.writerow([2, "6205-2RS轴承", "25x52mm 密封球轴承", 60, "只", "￥19.20", 6])
        writer.writerow([3, "无效负数量测试物料", "异常行", -5, "个", 10.0, 5])
    created.append(p3)

    return created


if __name__ == "__main__":
    paths = generate_samples()
    for p in paths:
        print(f"GENERATED: {p}")
