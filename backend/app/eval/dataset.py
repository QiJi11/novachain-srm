"""20-case deterministic supply-chain retrieval, policy audit, and empty-recall evaluation dataset."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EvalCase:
    case_id: str
    category: str
    query: str
    expected_sku_id: str | None
    quoted_unit_price: float
    lead_time_days: int
    payment_terms: str
    warranty_months: int
    expected_violations: list[str]
    expect_empty_recall: bool = False


EVAL_CASES: list[EvalCase] = [
    EvalCase("EVAL-01", "精确匹配", "工业级无刷离心风机 48V 120W IP54", "STD-SKU-1001", 690.0, 10, "Net-30", 12, []),
    EvalCase("EVAL-02", "别名同义词", "直流鼓风机 48V 排风风扇 120W", "STD-SKU-1001", 795.0, 10, "Net-30", 12, ["POL-02"]),
    EvalCase("EVAL-03", "精确匹配", "304不锈钢食品级卡箍接头 DN50 硅胶密封圈", "STD-SKU-1002", 44.0, 8, "Net-30", 12, []),
    EvalCase("EVAL-04", "跨语种别名", "卫生级快装接头 clamp 不锈钢卡箍", "STD-SKU-1002", 47.0, 8, "Net-30", 12, ["POL-01"]),
    EvalCase("EVAL-05", "规格检索", "16路工业可编程控制器 Modbus-TCP 导轨安装", "STD-SKU-1003", 1260.0, 12, "Net-30", 12, []),
    EvalCase("EVAL-06", "语义别名", "30ml 磨砂玻璃精华瓶 铝氧化胶头滴管", "STD-SKU-1004", 3.7, 14, "Net-30", 12, []),
    EvalCase("EVAL-07", "型号+别名", "6205双面橡胶密封球轴承 内径25外径52", "STD-SKU-1005", 22.0, 7, "Net-30", 12, ["POL-02"]),
    EvalCase("EVAL-08", "尺寸检索", "60*40 三防热敏条码不干胶标签纸 1000张/卷", "STD-SKU-1006", 12.2, 5, "Net-30", 12, []),
    EvalCase("EVAL-09", "交期+预付违规", "750W EtherCAT 伺服电机驱动器 23位编码器", "STD-SKU-1007", 1850.0, 35, "预付80%", 12, ["POL-03", "POL-05"]),
    EvalCase("EVAL-10", "语义缩写", "防静电 周转箱 工业抗静电周转盒", "STD-SKU-1008", 49.0, 7, "Net-30", 12, []),
    EvalCase("EVAL-11", "别名匹配", "M18 NPN常开漫反射光电传感器 30cm", "STD-SKU-1009", 40.5, 7, "Net-30", 12, ["POL-01"]),
    EvalCase("EVAL-12", "规格变体", "欧标4040阳极氧化工业铝型材 槽宽8mm", "STD-SKU-1010", 34.5, 9, "Net-30", 12, []),
    EvalCase("EVAL-13", "网络设备", "8口千兆导轨工业级交换机 宽温双电源", "STD-SKU-1011", 455.0, 10, "Net-30", 18, []),
    EvalCase("EVAL-14", "质保不足", "24V G1/2 黄铜电磁比例流量阀 4-20mA", "STD-SKU-1014", 395.0, 10, "Net-30", 6, ["POL-09"]),
    EvalCase("EVAL-15", "设备缩写", "有线CMOS二维工业条码扫码枪 USB-HID", "STD-SKU-1015", 210.0, 6, "Net-30", 12, []),
    EvalCase("EVAL-16", "防爆仪控", "RS485 Modbus防爆温湿度传感器变送器", "STD-SKU-1016", 530.0, 12, "Net-30", 12, []),
    EvalCase("EVAL-17", "包材别名", "防潮自封袋 镀铝包装袋 20x30", "STD-SKU-1017", 295.0, 10, "Net-30", 12, []),
    EvalCase("EVAL-18", "导轨传动", "MGN12H 600mm 微型线性滑轨滑块模组", "STD-SKU-1018", 170.0, 8, "Net-30", 12, []),
    EvalCase("EVAL-19", "空召回边界", "量子超导零下200度氦气冷却实验模块 Z-999", None, 9800.0, 10, "Net-30", 12, ["POL-07"], True),
    EvalCase("EVAL-20", "空召回边界", "定制航空航天碳纤维复合材料火箭整流罩", None, 45000.0, 10, "Net-30", 12, ["POL-07"], True),
]
