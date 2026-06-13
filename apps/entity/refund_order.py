from dataclasses import dataclass, field
from typing import Optional, List
import re


@dataclass
class FlightSegment:
    """
    航段信息实体类
    """
    dep_code: Optional[str] = None  # 出发地代码
    arr_code: Optional[str] = None  # 目的地代码
    flight_no: Optional[str] = None  # 航班号
    airline: Optional[str] = None  # 航空公司代码

    @classmethod
    def from_dict(cls, data: dict) -> "FlightSegment":
        """从字典创建航段实例"""
        return cls(
            dep_code=data.get("dep_code"),
            arr_code=data.get("arr_code"),
            flight_no=data.get("flight_no"),
            airline=data.get("airline"),
        )


@dataclass
class NoRefundTaxItem:
    """
    不可退税项实体类
    """
    tax: Optional[str] = None  # 税费代码
    price: Optional[float] = None  # 税费金额（可选）

    @classmethod
    def from_dict(cls, data: dict) -> "NoRefundTaxItem":
        """从字典创建税费项实例"""
        return cls(
            tax=data.get("tax"),
            price=data.get("price"),
        )


@dataclass
class PassengerPriceItem:
    """
    乘客价格信息实体类
    用于存储每个乘客类型的价格信息
    """
    passenger_type: Optional[str] = None  # 乘客类型 (如: ADT, C07, INF)
    pq_type: Optional[str] = None  # PQ类型 (如: JCB, JNN, JNF)
    number: Optional[int] = None  # 数量
    provider_total_price: Optional[float] = None  # 总价

    @classmethod
    def from_dict(cls, data: dict) -> "PassengerPriceItem":
        """从字典创建乘客价格信息实例"""
        return cls(
            passenger_type=data.get("passenger_type"),
            pq_type=data.get("pq_type"),
            number=data.get("number"),
            provider_total_price=data.get("provider_total_price"),
        )


@dataclass
class RefundFeeDetail:
    """
    退票费用明细实体类
    用于解析类似：成人：单张结算价：1308退票费： 600 误机费： 0 已使用票面： 0 已使用税费： 0 其他： 0 开票费：0手续费：80 退款总计：（628.00 * 1）-5.23 =622.77
    """
    passenger_type: Optional[str] = None  # 乘客类型（成人/儿童等）
    settlement_price: Optional[float] = None  # 单张结算价
    refund_fee: Optional[float] = None  # 退票费
    no_show_fee: Optional[float] = None  # 误机费
    used_ticket_face: Optional[float] = None  # 已使用票面
    used_tax: Optional[float] = None  # 已使用税费
    other_fee: Optional[float] = None  # 其他费用
    invoice_fee: Optional[float] = None  # 开票费
    service_fee: Optional[float] = None  # 手续费
    refund_total_formula: Optional[str] = None  # 退款总计公式（如：（628.00 * 1）-5.23）
    refund_total_amount: Optional[float] = None  # 退款总计金额（如：622.77）

    @classmethod
    def from_text(cls, text: str) -> "RefundFeeDetail":
        """从文本字符串解析退票费用明细"""
        import logging
        logger = logging.getLogger('web_app_info')

        instance = cls()

        if not text:
            logger.warning("输入文本为空")
            return instance

        # logger.info(f"原始输入文本: {repr(text)}")

        # 预处理：移除所有换行符和多余空白，统一为单行文本
        cleaned_text = re.sub(r'\s+', ' ', text)
        # logger.info(f"清洗后的文本: {repr(cleaned_text)}")

        # 解析乘客类型（成人/儿童等）
        passenger_match = re.search(r'(成人|儿童|婴儿)', cleaned_text)
        if passenger_match:
            instance.passenger_type = passenger_match.group(1)

        # 解析单张结算价（先移除货币符号）
        text_no_currency = re.sub(r'[￥¥]', '', cleaned_text)
        # logger.info(f"移除货币符号后: {repr(text_no_currency)}")

        settlement_match = re.search(r'单张结算价[：:]\s*([\d.]+)', text_no_currency)
        if settlement_match:
            instance.settlement_price = float(settlement_match.group(1))
            # logger.info(f"单张结算价: {instance.settlement_price}")
        else:
            logger.warning("未匹配到单张结算价")

        # 解析退票费
        refund_fee_match = re.search(r'退票费[：:]\s*([\d.]+)', text_no_currency)
        if refund_fee_match:
            instance.refund_fee = float(refund_fee_match.group(1))

        # 解析误机费
        no_show_match = re.search(r'误机费[：:]\s*([\d.]+)', text_no_currency)
        if no_show_match:
            instance.no_show_fee = float(no_show_match.group(1))

        # 解析已使用票面
        used_ticket_match = re.search(r'已使用票面[：:]\s*([\d.]+)', text_no_currency)
        if used_ticket_match:
            instance.used_ticket_face = float(used_ticket_match.group(1))

        # 解析已使用税费
        used_tax_match = re.search(r'已使用税费[：:]\s*([\d.]+)', text_no_currency)
        if used_tax_match:
            instance.used_tax = float(used_tax_match.group(1))

        # 解析其他费用
        other_match = re.search(r'其他[：:]\s*([\d.]+)', text_no_currency)
        if other_match:
            instance.other_fee = float(other_match.group(1))

        # 解析开票费
        invoice_match = re.search(r'开票费[：:]\s*([\d.]+)', text_no_currency)
        if invoice_match:
            instance.invoice_fee = float(invoice_match.group(1))
            # logger.info(f"开票费: {instance.invoice_fee}")
        else:
            logger.warning("未匹配到开票费")

        # 解析手续费
        service_match = re.search(r'手续费[：:]\s*([\d.]+)', text_no_currency)
        if service_match:
            instance.service_fee = float(service_match.group(1))
            # logger.info(f"手续费: {instance.service_fee}")
        else:
            logger.warning("未匹配到手续费")

        # 解析退款总计（包含公式和最终金额）
        refund_total_match = re.search(r'退款总计[：:].*=\s*([\d.]+)\s*$', text_no_currency)
        if refund_total_match:
            # 提取公式部分（从"退款总计："之后到"="之前）
            formula_start = refund_total_match.start()
            equals_pos = text_no_currency.rfind('=', formula_start, refund_total_match.end())
            if equals_pos > 0:
                # 找到冒号的位置
                colon_match = re.search(r'退款总计[：:]', text_no_currency[formula_start:])
                if colon_match:
                    formula_text = text_no_currency[formula_start + colon_match.end():equals_pos].strip()
                    instance.refund_total_formula = formula_text
            instance.refund_total_amount = float(refund_total_match.group(1))
            # logger.info(f"退款总计: {instance.refund_total_amount}, 公式: {instance.refund_total_formula}")
        else:
            logger.warning("未匹配到退款总计")

        return instance


@dataclass
class GdsAutoRefundEntity:
    """
    GDS 自动退票请求实体类
    """
    pcc: Optional[str] = None
    gds_type: Optional[str] = None
    ticket_number: Optional[str] = None
    pnr: Optional[str] = None
    provider_refund_order_type: Optional[str] = None
    refund_order_sub_type: Optional[str] = None
    provider_charge: Optional[float] = None
    provider_charge_currency: Optional[str] = None
    no_refund_tax_list: Optional[List[NoRefundTaxItem]] = field(default_factory=list)
    refund_tax_total: Optional[float] = None
    segments: Optional[List[FlightSegment]] = field(default_factory=list)  # 航段列表
    child_order_number: Optional[str] = None
    print_config_cmd: Optional[List[str]] = field(default_factory=list)
    pcc_tkt_time: Optional[str] = None
    package_number: Optional[str] = None
    penalSum: Optional[float] = None  # 罚金总额
    receivableFromProviderWithService : Optional[float] = None  # 供应退回金额
    providerTakeBack : Optional[float] = None #providerTakeBack
    remark_data : Optional[float] = None #备注
    waider_code : Optional[float] = None #豁免码


    @classmethod
    def from_dict(cls, data: dict) -> "GdsAutoRefundEntity":
        """从字典创建实体实例"""
        # 解析航段列表
        segments = []
        raw_list = data.get("segments", [])
        if raw_list and isinstance(raw_list, list):
            for item_data in raw_list:
                if isinstance(item_data, dict):
                    segment = FlightSegment.from_dict(item_data)
                    segments.append(segment)

        return cls(
            pcc=data.get("pcc"),
            gds_type=data.get("gds_type"),
            ticket_number=data.get("ticket_number"),
            pnr=data.get("pnr"),
            provider_refund_order_type=data.get("provider_refund_order_type"),
            refund_order_sub_type=data.get("refund_order_sub_type"),
            provider_charge=data.get("provider_charge"),
            provider_charge_currency=data.get("provider_charge_currency"),
            no_refund_tax_list=[NoRefundTaxItem.from_dict(item) for item in data.get("no_refund_tax_list") or []],
            refund_tax_total=data.get("refund_tax_total"),
            segments=segments,
            child_order_number=data.get("child_order_number"),
            print_config_cmd=[item for item in data.get("print_config_cmd") or []],
            pcc_tkt_time=data.get("pcc_tkt_time"),
            package_number=data.get("package_number"),
            penalSum=data.get("penalSum"),
            receivableFromProviderWithService=data.get("receivableFromProviderWithService"),
            providerTakeBack=data.get("providerTakeBack"),
            remark_data=data.get("remark_data"),
            waider_code=data.get("waider_code"),
        )




@dataclass
class GdsAutoPriceEntity:
    """
    GDS 自动价格请求实体类
    """
    pcc: Optional[str] = None
    gds_type: Optional[str] = None
    pnr: Optional[str] = None
    passenger_type_list: Optional[List[PassengerPriceItem]] = field(default_factory=list)  # 乘客价格列表


    @classmethod
    def from_dict(cls, data: dict) -> "GdsAutoPriceEntity":
        """从字典创建实体实例"""
        # 解析乘客价格列表
        passenger_type_list = []
        raw_list = data.get("passenger_type_list", [])
        if raw_list and isinstance(raw_list, list):
            for item_data in raw_list:
                if isinstance(item_data, dict):
                    passenger_item = PassengerPriceItem.from_dict(item_data)
                    passenger_type_list.append(passenger_item)

        return cls(
            pcc=data.get("pcc"),
            gds_type=data.get("gds_type"),
            pnr=data.get("pnr"),
            passenger_type_list=passenger_type_list,
        )


@dataclass
class JintongRefundConfirmRequest:
    """
    今通退款确认请求实体类
    用于接收Java系统调用的退款确认参数
    """
    order_id: str  # 平台订单号（必填）
    settlement_price: Optional[float] = None  # 结算价格
    refund_fee: Optional[float] = None  # 退票费
    missed_flight_fee: Optional[float] = None  # 误机费
    used_fare: Optional[float] = None  # 已使用票面
    used_tax: Optional[float] = None  # 已使用税费
    other_fee: Optional[float] = None  # 其他费用
    issue_fee: Optional[float] = None  # 开票费
    service_fee: Optional[float] = None  # 手续费
    jintong_service_fee: Optional[float] = None  # 今通服务费
    refund_total_amount: Optional[float] = None  # 退款总金额
    refund_passenger_count: Optional[int] = None  # 退票人数
    refund_amount_id: Optional[int] = None
    type_account_id: Optional[int] = None
    bath_id: Optional[int] = None
    ticket_nos: Optional[str] = None
    all_total_amount: Optional[float] = None


    @classmethod
    def from_dict(cls, data: dict) -> "JintongRefundConfirmRequest":
        """从字典创建实体实例"""
        order_id = data.get("order_id")
        if not order_id or str(order_id).strip() == "":
            raise ValueError("order_id 参数不能为空")

        return cls(
            order_id=str(order_id).strip(),
            settlement_price=data.get("settlement_price"),
            refund_fee=data.get("refund_fee"),
            missed_flight_fee=data.get("missed_flight_fee"),
            used_fare=data.get("used_fare"),
            used_tax=data.get("used_tax"),
            other_fee=data.get("other_fee"),
            issue_fee=data.get("issue_fee"),
            service_fee=data.get("service_fee"),
            jintong_service_fee=data.get("jintong_service_fee"),
            refund_total_amount=data.get("refund_total_amount"),
            refund_passenger_count=data.get("refund_passenger_count"),
            refund_amount_id=data.get("refund_amount_id"),
            type_account_id=data.get("type_account_id"),
            bath_id=data.get("bath_id"),
            ticket_nos=data.get("ticket_nos"),
            all_total_amount=data.get("all_total_amount"),
        )
