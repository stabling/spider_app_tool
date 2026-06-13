from datetime import datetime
from dateutil.relativedelta import relativedelta
from apps.dao.yuetu_account_dao import get_accounts_by_platform, updateTokenById
from apps.entity.refund_order import RefundFeeDetail
from apps.platform.third.allblue_script import grpc_query_refund_order, grpc_query_refund_order_remark
from apps.platform.third.fuwu_jintong_script import FuwuJintong
from apps.utils.loggings import web_app_log as logger
from apps.utils.db_util import insert_refund_order_to_database
from apps.common.functions import json_file_with_lock
from apps.utils.locks import manual_new_task_order_lock, monitor_refund_order_lock
import time
import os
import platform
from apps.common.constants import BASE_DIR
import pandas as pd
from pathlib import Path
import re

# 本地存储文件路径（用于记录已处理的订单）
today_date_str = datetime.now().strftime("%Y-%m-%d")
jintong_refund_order_path = f'{BASE_DIR}/resource/jintong/refund_order_{today_date_str}.json'

# Excel文件路径
jintong_excel_dir = f'{BASE_DIR}/out/jintong'
Path(jintong_excel_dir).mkdir(parents=True, exist_ok=True)
jintong_excel_path = f'{jintong_excel_dir}/今通退票订单_{today_date_str}.xlsx'

# Excel列名
EXCEL_COLUMNS = ["平台订单号", "暂不能退", "行程", "PNR", "退废票原因", "支付时间", "申请时间", "总金额", "冻结金额",
                 "订单状态", "客票状态", "备注信息", "乘客类型", "单张结算价", "退票费", "误机费",
                 "已使用票面", "已使用税费", "其他费用", "开票费", "手续费", "退款总计金额"]

# 客票状态枚举映射
COUPON_STATUS_MAP = {
    0: "OPEN",
    1: "USED",
    2: "VOIDED",
    3: "EXCHANGED",
    4: "REFUND",
    5: "SUSPENDED",
    6: "TICKETED",
    7: "CONTROLLED",
    8: "CHECKED_IN",
    9: "BOARDED",
    10: "OTHERS",
    11: "UNKNOWNS",
    12: "UNAVAILABLE",
    13: "LRREGULAR_OPS",
    14: "REMOVED",
    15: "CARRIER_MODIFIED"
}

# 订单操作状态枚举映射（退票子单状态）
OPERATION_STATUS_MAP = {
    0: "待处理",
    1: "拒单",
    2: "机位取消",
    3: "待供应回复",
    4: "供应拒单",
    5: "待供应退款",
    6: "供应已退款",
    7: "处理完毕",
    8: "财务跟进中",
    9: "咨询中",
    10: "咨询完毕",
    11: "待供应退票"
}


def convert_coupon_status(status_code: int) -> str:
    """
    将客票状态码转换为中文描述
    :param status_code: 状态码 (0-15)
    :return: 中文状态描述
    """
    if status_code is None:
        return "未知"
    return COUPON_STATUS_MAP.get(status_code, f"未知状态({status_code})")


def convert_operation_status(status_code: int) -> str:
    """
    将订单操作状态码转换为中文描述
    :param status_code: 状态码 (0-10)
    :return: 中文状态描述
    """
    if status_code is None:
        return "未知"
    return OPERATION_STATUS_MAP.get(status_code, f"未知状态({status_code})")


def extract_ticket_status(refund_order, order_id: str) -> str:
    """
    安全提取退票单中的客票状态，避免 coupon_info 为空时报错
    """
    ticket_coupon_info_list = getattr(refund_order, "ticket_coupon_info", None) or []
    ticket_status_list = []

    for idx, ticket_coupon_info in enumerate(ticket_coupon_info_list, 1):
        coupon_info_list = getattr(ticket_coupon_info, "coupon_info", None) or []
        if not coupon_info_list:
            logger.warning(f"【第三方查询】订单编号：{order_id}，第{idx}个客票 coupon_info 为空，跳过")
            continue

        coupon_status = getattr(coupon_info_list[0], "coupon_status", None)
        ticket_status_cn = convert_coupon_status(coupon_status)
        ticket_status_list.append(ticket_status_cn)

    return ",".join(ticket_status_list) if ticket_status_list else None


def extract_refund_passenger_count(refund_order) -> int:
    flight_bundle_info = getattr(refund_order, "flight_bundle_info", None)
    flight_passenger_infos = getattr(flight_bundle_info, "flight_passenger_infos", None) or []
    if flight_passenger_infos:
        return len(flight_passenger_infos)

    ticket_coupon_info_list = getattr(refund_order, "ticket_coupon_info", None) or []
    if ticket_coupon_info_list:
        return len(ticket_coupon_info_list)

    return 0


def append_to_excel(order_id: str, is_non_refund: str, route: str, pnr: str, order_status: str, ticket_status: str,
                    remark_info, refund_fee_detail: RefundFeeDetail,
                    refund_reason: str = "", pay_time: str = "", apply_time: str = "",
                    total_amount: str = "", frozen_amount: str = ""):
    """
    将订单信息追加到Excel文件
    :param order_id: 平台订单号
    :is_non_refund 暂不能退 是/否
    :param route: 行程
    :param pnr: PNR编码
    :param order_status: 订单状态
    :param ticket_status: 客票状态
    :param remark_info: 备注信息
    :param refund_fee_detail: 退票费用明细对象
    :param refund_reason: 退废票原因
    :param pay_time: 支付时间
    :param apply_time: 申请时间
    :param total_amount: 总金额
    :param frozen_amount: 冻结金额
    """
    try:
        # 创建数据行
        new_row = {
            "平台订单号": order_id,
            "暂不能退": is_non_refund,
            "行程": route,
            "PNR": pnr,
            "退废票原因": refund_reason,
            "支付时间": pay_time,
            "申请时间": apply_time,
            "总金额": total_amount,
            "冻结金额": frozen_amount,
            "订单状态": order_status,
            "客票状态": ticket_status,
            "备注信息": remark_info if remark_info else "",
            "乘客类型": refund_fee_detail.passenger_type if refund_fee_detail and refund_fee_detail.passenger_type else "",
            "单张结算价": refund_fee_detail.settlement_price if refund_fee_detail and refund_fee_detail.settlement_price else "",
            "退票费": refund_fee_detail.refund_fee if refund_fee_detail and refund_fee_detail.refund_fee else "",
            "误机费": refund_fee_detail.no_show_fee if refund_fee_detail and refund_fee_detail.no_show_fee else "",
            "已使用票面": refund_fee_detail.used_ticket_face if refund_fee_detail and refund_fee_detail.used_ticket_face else "",
            "已使用税费": refund_fee_detail.used_tax if refund_fee_detail and refund_fee_detail.used_tax else "",
            "其他费用": refund_fee_detail.other_fee if refund_fee_detail and refund_fee_detail.other_fee else "",
            "开票费": refund_fee_detail.invoice_fee if refund_fee_detail and refund_fee_detail.invoice_fee else "",
            "手续费": refund_fee_detail.service_fee if refund_fee_detail and refund_fee_detail.service_fee else "",
            "退款总计金额": refund_fee_detail.refund_total_amount if refund_fee_detail and refund_fee_detail.refund_total_amount else ""
        }

        # 如果文件存在，读取现有数据
        if os.path.exists(jintong_excel_path):
            df_existing = pd.read_excel(jintong_excel_path)
            df_new = pd.DataFrame([new_row])
            df_combined = pd.concat([df_existing, df_new], ignore_index=True)
        else:
            # 文件不存在，创建新的DataFrame
            df_combined = pd.DataFrame([new_row], columns=EXCEL_COLUMNS)

        # 写入Excel文件
        df_combined.to_excel(jintong_excel_path, index=False, engine='openpyxl')
        logger.debug(f"【Excel写入】订单 {order_id} 已写入Excel")

    except Exception as e:
        logger.error(f"【Excel写入】订单 {order_id} 写入失败：{str(e)}")


def query_third_party_api(order_id: str, pnr: str):
    """
    调用第三方接口查询订单详情
    :param order_id: 订单编号
    :param pnr: PNR编码
    :param route: 行程信息
    :return: order_status,ticket_status,package_number,yuetu_pnr,refund_passenger_count
    """
    order_status = None
    ticket_status = None
    package_number = None
    yuetu_pnr = None

    try:
        logger.info(f"【第三方查询】平台订单号：{order_id}，PNR：{pnr}")
        refund_order_response = grpc_query_refund_order(order_id)

        total = refund_order_response.total
        logger.info(f"【第三方查询】查询返回数量：{total}")
        if total == 0:
            logger.warning(f"【第三方查询】订单编号：{order_id}，无结果")
            return order_status, ticket_status, package_number, yuetu_pnr

        refund_orders = refund_order_response.refund_orders
        is_notice_user = False
        operation_status = ""

        for refund_order in refund_orders:
            operation_status = refund_order.operation_status
            ## 3=待供应回复, 5=待供应退款,  6= 供应已退款，11=待供应退票，
            if operation_status == 3 or operation_status == 5 or operation_status == 6 or operation_status == 11:
                flight_bundle_info = getattr(refund_order, "flight_bundle_info", None)
                package_number = getattr(flight_bundle_info, "package_number", None)
                yuetu_pnr = refund_order.order_base_info.bundle_ref_info.yuetu_pnr
                is_notice_user = True
                # 转换为中文状态
                order_status = convert_operation_status(operation_status)

                # 收集所有客票状态
                ticket_status = extract_ticket_status(refund_order, order_id)
                break

        if not is_notice_user:
            # 如果没有需要通知的状态，取最后一条记录的状态
            logger.info(f"【第三方查询】订单编号：{order_id}，没有匹配到订单状态数据，取最后一条记录的状态")
            if refund_orders:
                last_refund_order = refund_orders[-1]
                operation_status = last_refund_order.operation_status
                order_status = convert_operation_status(operation_status)
                ticket_status = extract_ticket_status(last_refund_order, order_id)
                flight_bundle_info = getattr(last_refund_order, "flight_bundle_info", None)
                package_number = getattr(flight_bundle_info, "package_number", None)
                yuetu_pnr = last_refund_order.order_base_info.bundle_ref_info.yuetu_pnr

        logger.info(
            f"【第三方查询】订单编号：{order_id}，operation_status：{operation_status},订单状态：{order_status},package_number={package_number},yuetu_pnr={yuetu_pnr}")

        return order_status, ticket_status, package_number, yuetu_pnr

    except Exception as e:
        logger.error(f"【第三方查询】订单编号：{order_id}，查询失败：{str(e)}")
        return order_status, ticket_status, package_number, yuetu_pnr


def process_orders_with_third_party(appendix_flag, processed_order_map, all_data_list: list, user_name: str,
                                    batch_size: int = 10,
                                    delay: float = 1.0):
    """
    循环解析订单编号，调用第三方接口查询
    :param all_data_list: 订单数据列表
    :param user_name: 用户名
    :param batch_size: 每批处理的订单数量
    :param delay: 每个请求之间的延迟时间（秒）
    :return: 查询结果列表
    """
    if not all_data_list:
        logger.warning(f"【{user_name}】没有订单数据需要查询")
        return []

    total_orders = len(all_data_list)
    # logger.info(f"【{user_name}】开始调用第三方接口查询，共{total_orders}个订单")

    results = []
    success_count = 0
    failed_count = 0

    for index, order_data in enumerate(all_data_list, 1):
        order_id = order_data.get("订单编号", "")
        is_non_refund = order_data.get("暂不能退", "")
        pnr = order_data.get("PNR", "")
        route = order_data.get("行程", "")
        refund_reason = order_data.get("退废票原因", "")
        pay_time = order_data.get("支付时间", "")
        apply_time = order_data.get("申请时间", "")
        total_amount = order_data.get("总金额", "")
        frozen_amount = order_data.get("冻结金额", "")

        if not order_id:
            logger.warning(f"【{user_name}】第{index}/{total_orders}个订单缺少订单编号，跳过")
            failed_count += 1
            continue

        logger.info(f"【{user_name}】正在查询第{index}/{total_orders}个订单。平台订单号：{order_id}")
        is_handle = processed_order_map.get(order_id)
        if is_handle:
            logger.warning(f"【{user_name}】第{index}/{total_orders}个订单已处理。后续的数据不需要再处理！！")
            raise Exception(f"订单:{order_id}已处理，后续的订单不需要再处理！！")

        # 调用第三方接口查询
        order_status, ticket_status, package_number, yuetu_pnr = query_third_party_api(order_id, pnr)
        refund_fee_detail = None
        remark_info = ""

        if package_number != None:
            ret_remark_response = grpc_query_refund_order_remark(package_number)
            total = ret_remark_response.total
            logger.info(f"平台订单号：{order_id}，package_number:{package_number}。备注数量：{total}")
            for item in ret_remark_response.record:
                content = item.content
                remark_info += content
                if "单张结算价" in content:
                    remark_info = content
                    refund_fee_detail = RefundFeeDetail.from_text(remark_info)
                    logger.info(f"解析后的数据：{refund_fee_detail}")
                    break

        # 写入Excel
        # append_to_excel(order_id, is_non_refund, route, pnr, order_status, ticket_status, remark_info,
        #                 refund_fee_detail, refund_reason, pay_time, apply_time, total_amount, frozen_amount)
        insert_refund_order_to_database(appendix_flag,
                                        order_id, is_non_refund, route, pnr, order_status, ticket_status, remark_info,
                                        refund_fee_detail, refund_reason, pay_time, apply_time, total_amount,
                                        frozen_amount,
                                        package_number=package_number, yuetu_pnr=yuetu_pnr
                                        )
        success_count += 1
        logger.info(
            f"【{user_name}】第{index}/{total_orders}个订单查询完成。平台订单号：{order_id}，package_number:{package_number},订单状态：{order_status}，客票状态：{ticket_status}")

        # 添加延迟，避免请求过于频繁
        if index < total_orders:
            time.sleep(delay)

        # 每处理一批订单，输出进度
        if index % batch_size == 0:
            logger.info(f"【{user_name}】已处理 {index}/{total_orders} 个订单，成功：{success_count}，失败：{failed_count}")

    logger.info(f"【{user_name}】第三方接口查询完成，总计：{total_orders}，成功：{success_count}，失败：{failed_count}")
    return results


def main():
    platform_name = "fuwu_jintong"
    accounts = get_accounts_by_platform(platform_name)
    # 计算开始时间（当前时间的一个月前）和结束时间（当前时间）
    end_date = datetime.now().strftime("%Y-%m-%d")
    start_date = (datetime.now() - relativedelta(years=1) - relativedelta(months=1)).strftime("%Y-%m-%d")
    logger.info(f"平台：【{platform_name}】,存在{len(accounts)}条记录。开始执行数据下载！！！")

    # 读取本地已处理的订单记录
    logger.info(f"【今通退票订单】开始读取本地存储文件...")
    processed_orders_list = json_file_with_lock(jintong_refund_order_path, monitor_refund_order_lock)
    # 将已处理的订单转换为字典，方便快速查找
    processed_order_map = {item.get("order_id", ""): True for item in processed_orders_list}
    logger.info(f"【今通退票订单】本地已处理订单数量：{len(processed_order_map)}")

    for account in accounts:
        platform = account.platform
        user_name = account.user_name
        token = account.token
        appendix_flag = account.appendix_flag
        account_id = account.id
        pwd = account.password
        viewstate_value = None
        jt = FuwuJintong(token)

        logger.info(f"【{user_name}】appendix_flag:{appendix_flag},开始查询退票订单，时间范围：{start_date} 至 {end_date}")

        # 第一次查询，获取分页信息
        first_result = jt.get_refund_ticket(start_date, end_date, 1, viewstate=viewstate_value)
        ##首次查询失败去登录
        if not first_result:
            logger.error(f"【{user_name}】第一次查询失败，跳过该账户")
            token = jt.login_with_retry(user_name, pwd, account_id)
            logger.info(f"【{user_name}】登录成功！token={token}")
            first_result = jt.get_refund_ticket(start_date, end_date, 1, viewstate=viewstate_value)
        else:
            logger.info(f"【{user_name}】第一次查询成功，开始处理数据!!!")

        if not first_result:
            logger.error(f"【{user_name}】第二次查询失败，跳过该账户")
            continue

        # 获取总页数和总记录数
        total_pages = first_result.get("total_pages", 0)
        total_records = first_result.get("total_records", 0)
        # current_page = first_result.get("current_page", 1)
        viewstate_value = first_result.get("view_state", "")

        logger.info(f"【{user_name}】总记录数：{total_records}，总页数：{total_pages}")

        if total_pages == 0:
            logger.warning(f"【{user_name}】没有查询到任何数据")
            continue

        # 收集所有页面的数据
        data_list = first_result.get("data_list", [])
        logger.info(f"【{user_name}】第1页解析到 {len(data_list)} 条数据")
        process_orders_with_third_party(appendix_flag, processed_order_map, data_list, user_name)
        # 循环查询剩余页面
        # for page in range(1, 5):
        for page in range(2, total_pages + 1):
            logger.info(f"【{user_name}】开始查询第{page}/{total_pages}页...")
            page_result = jt.get_refund_ticket(start_date, end_date, page, viewstate=viewstate_value)
            if page_result:
                page_data = page_result.get("data_list", [])
                viewstate_value = page_result.get("view_state", "")
                logger.info(
                    f"【{user_name}】第{page}页解析到 {len(page_data)} 条数据.viewstate长度：{len(viewstate_value)}")
                process_orders_with_third_party(appendix_flag, processed_order_map, page_data, user_name)
            else:
                logger.error(f"【{user_name}】第{page}页查询失败")

        logger.info(f"【{user_name}】所有页面查询完成!!!")


if __name__ == '__main__':
    main()

    # platform_name = "fuwu_jintong"
    # accounts = get_accounts_by_platform(platform_name)
    # # 计算开始时间（当前时间的一个月前）和结束时间（当前时间）
    # end_date = datetime.now().strftime("%Y-%m-%d")
    # start_date = (datetime.now() - relativedelta(years=1) - relativedelta(months=1)).strftime("%Y-%m-%d")
    # logger.info(f"【查询今通订单信息】平台：【{platform_name}】,存在{len(accounts)}条记录。！！！")

    # account = accounts[0]
    # platform = account.platform
    # user_name = account.user_name
    # token = account.token
    # viewstate_value = None

    # order_id = "26031604471"
    # logger.info(f"【查询今通订单信息】订单号：{order_id}")

    # # 第一次查询，获取分页信息
    # first_result = get_refund_info(token,order_id)
