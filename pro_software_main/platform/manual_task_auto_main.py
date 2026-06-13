import math
import os
import re
import platform
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import urllib3
import pandas as pd
from openpyxl import load_workbook
import requests
from apps.common.constants import BASE_DIR, YUETU_BASE_PATH
from apps.common.functions import json_file_with_lock, update_json_file_with_lock
from apps.gds.gds_service import auto_gds_get_hand_luggage
from apps.utils.db_util import insert_manual_task_to_database, update_manual_task_by_task_id, \
    get_handler_status_by_task_id
from apps.utils.locks import manual_new_task_order_lock
from apps.utils.loggings import web_app_log as logger
from apps.platform.third.allblue_script import allblue_login, allblue_query_manual_tasks, get_allblue_token_from_redis, \
    allblue_query_flight_order_detail, allblue_query_after_sale_remark_list, grpc_add_refund_order_remark, \
    allblue_query_provider_configs
from apps.utils.redis_util import RedisClient
import json

# 全局新增记录计数器
new_records_counter = 0

##已经检查过的订单
today_date_str = datetime.now().strftime("%Y-%m-%d")


def extract_baggage_from_remark(remark_text):
    """
    从备注文本中提取手提行李信息
    
    支持的格式：·
    - "手提行李: CXR-SGN:1件" -> 提取 "1件"
    - "手提行李：2PC" -> 提取 "2PC"
    - "手提行李: 7KG" -> 提取 "7KG"
    
    Args:
        remark_text: 备注文本
        
    Returns:
        str: 提取的行李信息（如 "1件", "2PC", "7KG"），如果未找到则返回空字符串
    """
    if not remark_text:
        return ""

    try:
        # 匹配 "手提行李" 后面的内容
        # 支持中文冒号和英文冒号
        match = re.search(r'手提行李[:：]\s*([^\n托运：]+)', remark_text)

        if match:
            baggage_info = match.group(1).strip()
            logger.info(f"【提取备注行李】从备注中提取到行李信息: {baggage_info}")
            return baggage_info
        else:
            logger.warning(f"【提取备注行李】无法从备注中提取行李信息")
            return ""

    except Exception as e:
        logger.error(f"【提取备注行李】解析异常: {str(e)}")
        return ""


def normalize_baggage_unit(baggage_str):
    """
    标准化行李单位
    
    Args:
        baggage_str: 行李字符串（如 "1件", "07KG", "1PC", "01P"）
        
    Returns:
        tuple: (数值, 单位) ，例如 (1, "PC") 或 (7, "KG")
    """
    if not baggage_str:
        return (0, "")

    # 清理字符串
    baggage_str = baggage_str.strip().upper()

    # 匹配数字和单位（支持 P、PC、KG、K、件）
    match = re.search(r'(\d+)\s*(件|PC|P|KG|K)', baggage_str)

    if match:
        number = int(match.group(1))
        unit = match.group(2)

        # 将中文"件"和单字母"P"都转换为"PC"
        if unit in ["件", "P"]:
            unit = "PC"

        # 将K 转换为"KG"
        if unit in ["K"]:
            unit = "KG"

        return (number, unit)

    return (0, "")


def extract_all_baggage_from_remark(remark_text):
    """
    从备注文本中提取所有行李信息
    
    支持的格式：
    - "手提行李: CXR-SGN:1件" -> 提取 [(1, "PC")]
    - "手提行李: PVG-CJU:1件/每人/每件尺寸长宽高不超过20*40*55CM/每件重量10KG" -> 提取 [(1, "PC"), (10, "KG")]
    - "SHA-TSA:1件7KG;TSA-SHA:1件7KG" -> 提取 [(1, "PC"), (7, "KG"), (1, "PC"), (7, "KG")]
    - "总重不得超过7公斤" -> 提取 [(7, "KG")]
    - "重量10千克" -> 提取 [(10, "KG")]
    
    Args:
        remark_text: 备注文本
        
    Returns:
        list: 行李信息列表，如 [(1, "PC"), (10, "KG")]
    """
    if not remark_text:
        return []

    try:
        # 先尝试匹配 "手提行李" 后面的内容
        match = re.search(r'手提行李[:：]\s*([^\n]+)', remark_text)

        if match:
            # 有"手提行李"前缀，只在该段落中查找
            baggage_section = match.group(1).strip()
            logger.info(f"【提取备注行李】找到手提行李前缀，提取段落: {baggage_section}")
        else:
            # 没有"手提行李"前缀，使用整个文本
            baggage_section = remark_text
            logger.info(f"【提取备注行李】未找到手提行李前缀，使用整个备注文本")

        # 在 baggage_section 中查找所有的数字+单位组合（包括中文单位）
        # 支持：件、PC、P、KG、公斤、千克
        all_matches = re.findall(r'(\d+)\s*(件|PC|P|KG|公斤|千克)', baggage_section)

        result = []
        for num_str, unit in all_matches:
            number = int(num_str)
            # 标准化单位
            if unit in ["件", "P"]:
                unit = "PC"
            elif unit in ["公斤", "千克"]:
                unit = "KG"
            result.append((number, unit))

        if result:
            logger.info(f"【提取备注行李】从备注中提取到 {len(result)} 个行李信息: {result}")
        else:
            logger.warning(f"【提取备注行李】未在备注中找到任何行李信息")

        return result

    except Exception as e:
        logger.error(f"【提取备注行李】解析异常: {str(e)}")
        return []


def compare_baggage_info(remark_baggage, gds_baggage):
    """
    比较备注中的行李信息与GDS返回的行李信息
    
    Args:
        remark_baggage: 备注中的行李信息（可能包含多个，如 "1件/每人/每件重量10KG"）
        gds_baggage: GDS返回的行李信息（单一单位，如 "01P", "07KG"）
        
    Returns:
        bool: True表示匹配，False表示不匹配
    """
    if not remark_baggage or not gds_baggage:
        logger.warning(f"【行李比较】参数为空: remark={remark_baggage}, gds={gds_baggage}")
        return False

    try:
        # 从备注中提取所有行李信息
        all_remark_baggage = extract_all_baggage_from_remark(remark_baggage)

        if not all_remark_baggage:
            logger.warning(f"【行李比较】备注中未提取到行李信息")
            return False

        # 标准化GDS返回的行李信息
        gds_num, gds_unit = normalize_baggage_unit(gds_baggage)

        logger.info(f"【行李比较】GDS返回: {gds_num}{gds_unit}, 备注中有 {len(all_remark_baggage)} 个行李信息")

        # 根据GDS的单位类型，从备注中找对应单位的行李信息
        matched_remark = None
        for remark_num, remark_unit in all_remark_baggage:
            if remark_unit == gds_unit:
                matched_remark = (remark_num, remark_unit)
                break

        # 如果GDS是重量(KG)但备注中没有重量信息，检查是否有件数(PC)信息
        if not matched_remark and gds_unit == "KG":
            # 检查备注中是否完全没有重量(KG)信息
            has_kg_in_remark = False
            for remark_num, remark_unit in all_remark_baggage:
                if remark_unit == "KG":
                    has_kg_in_remark = True
                    break

            # 只有当备注中没有重量信息时，才检查是否有1件的情况
            if not has_kg_in_remark:
                # 查找备注中是否有PC单位的行李信息，且件数为1
                pc_remark = None
                for remark_num, remark_unit in all_remark_baggage:
                    if remark_unit == "PC" and remark_num == 1:
                        pc_remark = (remark_num, remark_unit)
                        break

                if pc_remark:
                    logger.info(
                        f"【行李比较】GDS返回重量({gds_num}{gds_unit})，备注中无重量信息但有1件({pc_remark[0]}{pc_remark[1]})，视为通过")
                    return True

        if not matched_remark:
            logger.warning(f"【行李比较】备注中没有与GDS相同单位({gds_unit})的行李信息")
            return False

        remark_num, remark_unit = matched_remark
        logger.info(f"【行李比较】匹配到备注行李: {remark_num}{remark_unit}, GDS: {gds_num}{gds_unit}")

        # 比较数值是否一致
        if remark_num != gds_num:
            logger.warning(f"【行李比较】数值不一致: 备注={remark_num}, GDS={gds_num}")
            return False

        logger.info(f"【行李比较】校验通过: {remark_num}{remark_unit} == {gds_num}{gds_unit}")
        return True

    except Exception as e:
        logger.error(f"【行李比较】比较异常: {str(e)}")
        return False


def send_dingding_notification(total_records, new_records):
    """
    发送钉钉通知消息
    
    Args:
        total_records: 总记录数
        new_records: 新增记录数
        filename: Excel文件名
    """
    try:
        # 钉钉 webhook 地址
        url = "https://oapi.dingtalk.com/robot/send?access_token=92b492bf1cdb079e1cd277bf7782a986ddf8b19670666fd9af41cef4dccd70cd"
        headers = {
            "Content-Type": "application/json",
            "Charset": "UTF-8"
        }

        # 构建文件查看地址，对文件名进行URL编码

        # 构建消息内容
        content = f"【监控压单通知】\n"
        content += f"总记录数：{total_records}\n"
        content += f"新增记录数：{new_records}\n"
        # content += f"查看地址：{file_view_url}"

        data = {"msgtype": "text", "text": {"content": content}}
        response = requests.post(url, headers=headers, json=data)
        logger.info(f"【钉钉通知】发送返回结果：{response.text}")

        if response.status_code == 200:
            result = response.json()
            if result.get('errcode') == 0:
                logger.info(f"【钉钉通知】发送成功！总记录数：{total_records}, 新增记录数：{new_records}")
            else:
                logger.error(f"【钉钉通知】发送失败：{result.get('errmsg')}")
        else:
            logger.error(f"【钉钉通知】HTTP请求失败，状态码：{response.status_code}")

    except Exception as e:
        logger.error(f"【钉钉通知】发送异常：{str(e)}")


def get_excel_existing_rows(excel_path):
    """
    获取Excel文件中现有的数据行数（不包括表头）
    
    Args:
        excel_path: Excel文件路径
        
    Returns:
        int: 现有数据行数，如果文件不存在则返回0
    """
    try:
        if not Path(excel_path).exists():
            logger.info(f"【序号初始化】Excel文件不存在: {excel_path}，起始序号为1")
            return 0

        # 加载工作簿
        book = load_workbook(excel_path, read_only=True)
        ws = book.active

        # 获取最大行数，减去表头行（1行）
        max_row = ws.max_row
        existing_rows = max_row - 1 if max_row > 1 else 0

        book.close()

        logger.info(f"【序号初始化】Excel文件已有 {existing_rows} 条数据，新数据将从序号 {existing_rows + 1} 开始")
        return existing_rows

    except Exception as e:
        logger.error(f"【序号初始化】读取Excel行数失败: {e}，默认从1开始")
        return 0


def manual_task_auto(select_task_id=None):
    '''
    废旧出新 1小时监控一次
    '''

    logger.info("【定时任务】开始执行，监控查询当天的废旧出新订单！！！")
    # 从 Redis 获取 token
    token = get_allblue_token_from_redis()
    if not token:
        logger.info("【Redis 中未找到 allblue token】,尝试登录...")
        is_allblue_login = allblue_login()
        if not is_allblue_login:
            logger.error("【allblue 登录失败】,本次查询当天的废旧出新订单失败！！！！")
        token = get_allblue_token_from_redis()
    if not token:
        logger.error("【Redis 中未找到 allblue token】,登录失败！！！！")

    # 获取当前日期的0点
    start_at = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).strftime("%Y-%m-%d %H:%M:%S")
    logger.info(f"【定时任务】查询开始时间：{start_at}")
    page_begin_number = 1

    ##查询所有的供应商配置   给句订单命名，找到对应的类型，与PCC
    # Redis 客户端实例
    redis_client = RedisClient.instance(0)
    provider_config_key = "allblue:provider_configs"

    # 先从 Redis 中查询是否存在
    provider_config_json = redis_client.get(provider_config_key)

    # 构建以别名为key的映射字典
    provider_config_map = {}

    if provider_config_json:
        # Redis 中存在，直接解析使用
        logger.info("【供应商配置】从 Redis 中获取到供应商配置")
        provider_config_map = json.loads(provider_config_json)
    else:
        # Redis 中不存在，调用接口查询
        logger.info("【供应商配置】Redis 中未找到，开始调用接口查询")
        ret_provider_json = allblue_query_provider_configs(token)
        if not ret_provider_json:
            logger.error("【供应商配置】查询供应商配置失败！！！")
            return

        provider_list = ret_provider_json.get("data", {}).get("configs", [])
        logger.info(f"【供应商配置】查询供应商数量：{len(provider_list)}")

        for provider in provider_list:
            provider_type = provider.get("providerInfo", {}).get("provider", "")
            pcc = provider.get("providerInfo", {}).get("pcc", "")
            alias = provider.get("providerInfo", {}).get("alias", "")

            if alias:  # 确保别名不为空
                provider_config_map[alias] = {
                    "provider_type": provider_type,
                    "pcc": pcc
                }

        # 将结果存入 Redis，过期时间3天（259200秒）
        try:
            redis_client.set(provider_config_key, json.dumps(provider_config_map, ensure_ascii=False), ex=259200)
            logger.info(f"【供应商配置】已将 {len(provider_config_map)} 个供应商配置存入 Redis，过期时间3天")
        except Exception as e:
            logger.error(f"【供应商配置】存入 Redis 失败：{e}")

    logger.info(f"【供应商配置】当前供应商配置数量：{len(provider_config_map)}")

    # 重置新增记录计数器（序号不再使用全局计数器，改为每次读取Excel行数）
    global new_records_counter
    new_records_counter = 0
    # ##测试单 1G
    ret_json = allblue_query_manual_tasks(token, start_at, page_begin_number, select_task_id)
    if ret_json:
        total_order_size = ret_json.get("data", {}).get("total", "")
        # 向上取整计算总页数
        total_number = math.ceil(int(total_order_size) / 10)
        logger.info(f"【查询当天的废旧出新订单】订单数量：{total_order_size},总页数：{total_number}")
        if total_order_size > 0:
            # 处理退票订单并获取统计数据
            handle_manual_tasks(token, page_begin_number, ret_json, provider_config_map)

        # 循环处理多页数据，合并统计数据
        for page_number in range(page_begin_number + 1, int(total_number) + 1):
            try:
                ret_json = allblue_query_manual_tasks(token, start_at, page_number, select_task_id)
                handle_manual_tasks(token, page_number, ret_json, provider_config_map)

            except Exception as e:
                logger.error(f"【查询当天的废旧出新订单】第 {page_number} 页数据处理异常：{e}")

        # logger.info(f"【定时任务】执行结束，Excel文件已保存至：{excel_path}")
        # 如果有新增记录，发送钉钉通知（仅Linux服务器）
        # if new_records_counter > 0:
        # 检查是否为Linux系统
        # if platform.system() == 'Linux' and select_task_id is None:
        #     提取文件名（不含路径）
        # send_dingding_notification(int(total_order_size), new_records_counter)
        # logger.info(f"【定时任务】已发送钉钉通知，新增记录数：{new_records_counter}")
        # else:
        #     logger.info(f"【定时任务】当前系统为 {platform.system()}，不发送钉钉通知")
        # else:
        #     logger.info(f"【定时任务】本次无新增记录，不发送钉钉通知")


def handle_manual_tasks(token, page_number, ret_json, provider_config_map):
    """
    处理手工任务并将数据写入Excel
    """
    logger.info(f"【查询当天的废旧出新订单】开始处理第 {page_number} 页数据!!!")
    ret_code = ret_json.get("code", 0)
    if ret_code != 10000:
        logger.error(f"【查询当天的废旧出新订单】第 {page_number} 页数据处理异常：{ret_json}")
        return None

    data_json_list = ret_json.get("data", {}).get("tasks", [])

    # 用于存储本页需要写入Excel的数据
    excel_data_list = []

    for record_index, item in enumerate(data_json_list, start=1):
        task_id = item.get("taskId", "")
        package_number = item.get("packageNumber", "")
        flight_number_array = item.get("flightNumbers", [])
        first_itinerary = item.get("departureTimeOfFirstItinerary", "")
        first_itinerary_str = first_itinerary[0:4] + "-" + first_itinerary[4:6] + "-" + first_itinerary[
                                                                                        6:8] + " " + first_itinerary[
                                                                                                     8:10] + ":" + first_itinerary[
                                                                                                                   10:12]

        first_flight_number = flight_number_array[0]
        logger.info(
            f"【查询当天的废旧出新订单】开始处理第 {page_number} 页第 {record_index} 条记录，任务id:{task_id},"
            f"packageNumber:{package_number}，第一航班号：{first_flight_number}，第一起飞日期：{first_itinerary_str}！！！")

        ##根据package_number去查询备注内容
        ret_after_sale_remark_json = allblue_query_after_sale_remark_list(token, package_number)

        ##根据package_number去查询订单详情
        ret_order_detail_json = allblue_query_flight_order_detail(token, package_number)

        ##查询数据库是否已处理完成
        ret_json = get_handler_status_by_task_id(task_id)
        if ret_json is not None:
            handler_status = ret_json.get("handler_status", None)
            if handler_status == 1:
                logger.warning(f"【查询当天的废旧出新订单】任务id:{task_id}，packageNumber:{package_number}。已处理完成，跳过！！！")
                continue
            check_status = ret_json.get("check_status", None)
            if check_status != "订单异常" and check_status != "GDS查询异常":
                logger.warning(f"【查询当天的废旧出新订单】任务id:{task_id}，packageNumber:{package_number}。校验状态不是订单异常check_status={check_status}，跳过！！！")
                continue

            logger.info(f"【查询当天的废旧出新订单】任务id:{task_id}，packageNumber:{package_number}。handler_status={handler_status},check_status={check_status},处理开始！！！")

        ##处理当前页的数据
        excel_row = extract_excel_data(
            # serial_number,
            item,
            ret_order_detail_json,
            ret_after_sale_remark_json,
            first_itinerary_str, provider_config_map
        )


        if excel_row:

            ret_check_status = excel_row.get('核实')
            if ret_json is None:
                # 每处理一条记录就立即写入Excel
                insert_manual_task_to_database(excel_row)
                logger.info(
                    f"【查询当天的废旧出新订单】添加--任务id:{task_id}，packageNumber:{package_number}订单。核实结果：{ret_check_status}")
            else:
                handler_status = ret_json.get("handler_status", None)
                ret_task_id = ret_json.get("task_id", None)
                ##数据库中不存在，则根据首次的条件来判断要不要计入到已处理完成的Map中。
                if handler_status == 0:
                    ret_check_status = excel_row.get('核实')
                    update_manual_task_by_task_id(ret_task_id, excel_row)
                    logger.info(
                        f"【查询当天的废旧出新订单】修改--任务id:{task_id}，packageNumber:{package_number}订单。核实结果：{ret_check_status}")

            # 新增记录计数器+1
            global new_records_counter
            new_records_counter += 1
            logger.info(
                f"【查询当天的废旧出新订单】第 {page_number} 页第 {record_index} 条记录已写入Excel，当前新增总数：{new_records_counter}")

    return excel_data_list


def extract_excel_data(task_item, order_detail_json, remark_json, first_itinerary, provider_config_map):
    """
    从任务数据和订单详情中提取Excel需要的字段
    
    Excel字段：序号、换开日期、类型、内部单号、预计利润、航司、首段乘机日、平台、备注、降仓类型、核实、检查人、出票供应商
    """
    try:
        # 基本信息
        task_id = task_item.get("taskId", "")
        package_number = task_item.get("packageNumber", "")
        ##创建时间
        created_at = task_item.get("createdAt", "")
        ##创建人
        created_by = task_item.get("createdBy", "")

        # 从订单详情中提取信息
        order_data = {}
        if order_detail_json and order_detail_json.get("code") == 10000:
            order_data = order_detail_json.get("data", {})

        # 提取平台订单相关信息
        flight_order_bundle_info = order_data.get("flightOrderBundleInfo", {})
        platform_info = flight_order_bundle_info.get("platformInfo", {})
        carrier_code = platform_info.get("tripInfo", {}).get("validatingCarrier", "")
        ## 提取供应侧订单信息
        flight_orders_array = order_data.get("flightOrders", [])
        logger.info(
            f"【查询当天的废旧出新订单】任务id:{task_id},packageNumber:{package_number}，供应侧订单数量：{len(flight_orders_array)}")
        ##被替换票的总成本（倒数第二条记录）
        order_voided_total_cost = ""
        ##当前出票的总成本（最后一条记录）
        order_success_total_cost = ""

        ##币种
        currency = ""
        ##任务状态  MTS_CLOSED表示关闭
        task_status = task_item.get("manualTaskStatus", "")
        ##最终的出票供应商
        ticket_provider_alias = ""
        ##最终出票的PNR
        ticket_pnr = ""
        check_status = ""

        # 根据记录位置判断：最后一条是当前出票，倒数第二条是被替换的票
        if len(flight_orders_array) == 1:
            # 只有一条记录，作为当前出票
            success_order = flight_orders_array[0]
            order_success_total_cost = round(
                success_order.get("priceInfo", {}).get("summaryPriceInfo", {}).get("providerTotalCost", 0), 2)
            currency = success_order.get("priceInfo", {}).get("summaryPriceInfo", {}).get("voidFeeCurrency", "")
            ticket_provider_alias = success_order.get("providerAlias", "")
            ticket_pnr = success_order.get("pnrs", [])[0] if success_order.get("pnrs") else ""
            logger.info(
                f"【查询当天的废旧出新订单】任务id:{task_id},packageNumber:{package_number}，只有1条记录，作为当前出票，成本：{order_success_total_cost}")
        elif len(flight_orders_array) >= 2:
            logger.info(
                f"【查询当天的废旧出新订单】任务id:{task_id},packageNumber:{package_number}，有 {len(flight_orders_array)} 条记录，开始循环处理")

            # 检查最后一个订单的状态
            last_order = flight_orders_array[-1]
            order_status = last_order.get("orderStatus", "")

            if order_status != "ORDER_TICKETING_SUCCESS":
                check_status = "订单异常"
                logger.warning(
                    f"【查询当天的废旧出新订单】任务id:{task_id},packageNumber:{package_number}，最后一条订单状态为{order_status}，标记为订单异常")
            else:
                # 循环查找最后一个ORDER_TICKETING_SUCCESS状态的订单（当前出票）
                for order in flight_orders_array:
                    order_status = order.get("orderStatus", "")
                    ##已出票的订单
                    if order_status == "ORDER_TICKETING_SUCCESS":
                        last_success_order = order
                        # 获取当前出票信息
                        order_success_total_cost = round(
                            last_success_order.get("priceInfo", {}).get("summaryPriceInfo", {}).get("providerTotalCost",
                                                                                                    0), 2)
                        currency = last_success_order.get("priceInfo", {}).get("summaryPriceInfo", {}).get(
                            "voidFeeCurrency",
                            "")
                        ticket_provider_alias = last_success_order.get("providerAlias", "")
                        ticket_pnr = last_success_order.get("pnrs", [])[0] if last_success_order.get("pnrs") else ""
                        logger.info(
                            f"【查询当天的废旧出新订单】任务id:{task_id},packageNumber:{package_number}，当前出票成本：{order_success_total_cost}，供应商：{ticket_provider_alias}，PNR：{ticket_pnr}")

                    ####已废票的订单
                    elif order_status == "ORDER_VOIDED":
                        last_voided_order = order
                        order_voided_total_cost = round(
                            last_voided_order.get("priceInfo", {}).get("summaryPriceInfo", {}).get("providerTotalCost",
                                                                                                   0), 2)
                        logger.info(
                            f"【查询当天的废旧出新订单】任务id:{task_id},packageNumber:{package_number}，被替换票成本：{order_voided_total_cost}")

        # 内部单号（ YueTu PNR）
        yuetu_pnr = platform_info.get("yuetuPnr", "")

        # 平台
        cid = platform_info.get("cid", "")

        # 航司信息
        marketing_carrier = carrier_code

        # 订单类型
        flight_order_type = ""
        first_pnr_str = yuetu_pnr[0:1]
        if first_pnr_str == "F":
            flight_order_type = "直连"
        elif first_pnr_str == "S":
            flight_order_type = "手工"

        # 备注信息
        remark_info = ""
        if remark_json and remark_json.get("code") == 10000:
            remark_list = remark_json.get("data", {}).get("record", [])
            for remark in remark_list:
                remark_info += remark.get("content", "") + "\n"

        logger.info(
            f"【查询当天的废旧出新订单】任务id:{task_id},packageNumber:{package_number}，出票的PNR：{ticket_pnr}，"
            f"yuetu_pnr：{yuetu_pnr}，check_status：{check_status}备注中有手提行李。需要去GDS校验手提行李信息！！")
        ##出票供应商
        # split_provider_array = ticket_provider_alias.split("-")
        # # 兼容3位和4位的供应商名称格式
        # if len(split_provider_array) == 3:
        #     # 3位格式：供应商-PCC-GDS
        #     pcc_config = split_provider_array[1]
        #     gds_type = split_provider_array[2].upper()
        # elif len(split_provider_array) == 4:
        #     # 4位格式：国家-供应商-PCC-GDS
        #     pcc_config = split_provider_array[2]
        #     gds_type = split_provider_array[3].upper()
        #     if gds_type != "A" and gds_type != "G" and gds_type != "S":
        #         # 4位格式：USCTS-L47J-S-JCB
        #         pcc_config = split_provider_array[1]
        #         gds_type = split_provider_array[2].upper()
        #
        # else:
        #     logger.warning(
        #         f"【查询当天的废旧出新订单】任务id:{task_id},packageNumber:{package_number}，供应商名称{ticket_provider_alias}格式异常")
        #     pcc_config = ""
        #     gds_type = ""

        ret_hand_luggage_str = ""

        expected_profit = None

        logger.info(
            f"【查询当天的废旧出新订单】任务id:{task_id},packageNumber:{package_number}，供应商：{ticket_provider_alias}，check_status={check_status}")
        ##没有设置状态，则表示需要去查询GDS
        if check_status == "":
            pcc_config = ""
            gds_type = ""
            provider_config = provider_config_map.get(ticket_provider_alias)
            if provider_config:
                pcc_config = provider_config.get("pcc", "")
                provider_type = provider_config.get("provider_type", "")
                if provider_type == "AMADEUS":
                    gds_type = "A"
                elif provider_type == "TRAVELPORT":
                    gds_type = "G"
                elif provider_type == "SABRE":
                    gds_type = "S"

            # 首段乘机日
            if order_voided_total_cost != "" and order_success_total_cost != "":
                # 预计利润
                expected_profit = order_voided_total_cost - order_success_total_cost
                logger.info(
                    f"【查询当天的废旧出新订单】任务id:{task_id},packageNumber:{package_number}，被替换票的总成本：{order_voided_total_cost}，当前出票的总成本：{order_success_total_cost}。币种：{currency}.预期利润：{expected_profit}")

            logger.info(
                f"【查询当天的废旧出新订单】任务id:{task_id},packageNumber:{package_number}，供应商：{ticket_provider_alias}，PCC：{pcc_config}，GDS：{gds_type}")

            ##调用GDS去获取手提行李数据
            ret_hand_luggage_str, parse_hand_luggage_data = auto_gds_get_hand_luggage(marketing_carrier, ticket_pnr,
                                                                                      pcc_config, gds_type)

            if ret_hand_luggage_str == "":
                logger.error(f"【查询当天的废旧出新订单】任务id:{task_id},packageNumber:{package_number}，行李返回为空！！")
                return None

            ##核实成功，则将GDS数据插入到备注。并且将记录插入到文件中
            # if ret_hand_luggage_str != "":
            ##插入行李信息到allblue的机票子单备注
            # grpc_add_refund_order_remark(package_number, ret_hand_luggage_str,category="RR_BUNDLE")
            logger.info(
                f"【查询当天的废旧出新订单】任务id:{task_id},packageNumber:{package_number}，parse_hand_luggage_data={parse_hand_luggage_data}")

            if "GDS查询错误" in ret_hand_luggage_str:
                check_status = "GDS查询异常"
            else:
                # 比较备注中的行李信息与GDS返回的行李信息
                if "手提行李" not in remark_info:
                    check_status = "备注异常"
                    logger.warning(f"【行李校验】任务id:{task_id}，备注中没有手提行李信息，标记为异常")
                elif not parse_hand_luggage_data:
                    check_status = "GDS返回异常"
                    logger.warning(f"【行李校验】任务id:{task_id}，GDS未返回行李数据，标记为异常")
                else:
                    # 从备注中提取手提行李信息
                    remark_baggage = extract_baggage_from_remark(remark_info)
                    # 从GDS数据中提取行李信息
                    gds_baggage = parse_hand_luggage_data

                    logger.info(f"【行李校验】任务id:{task_id}，备注提取: {remark_baggage}, GDS返回: {gds_baggage}")

                    # 比较两者
                    if compare_baggage_info(remark_baggage, gds_baggage):
                        check_status = "校验通过"
                        logger.info(f"【行李校验】任务id:{task_id}，行李信息匹配，校验通过")
                    else:
                        # 如果gds解析到的数量不为0，并且备注中包含了"具体行李信息请咨询航空公司"则认为校验通过
                        gds_num, gds_unit = normalize_baggage_unit(gds_baggage)
                        if gds_num != 0 and "具体行李信息请咨询航空公司" in remark_info:
                            check_status = "校验通过"
                            logger.info(
                                f"【行李校验】任务id:{task_id}，GDS返回非零({gds_num}{gds_unit})且备注包含咨询提示，视为校验通过")
                        else:
                            check_status = "校验不匹配"
                            logger.warning(f"【行李校验】任务id:{task_id}，行李信息不匹配，校验失败")

        logger.info(
            f"【查询当天的废旧出新订单】任务id:{task_id},packageNumber:{package_number}，。check_status={check_status}")
        # 构建Excel行数据
        excel_row = {
            "换开日期": created_at[0:10],
            "创建时间": created_at,
            "类型": flight_order_type,
            "内部单号": yuetu_pnr,
            "预计利润": expected_profit,
            "航司": marketing_carrier,
            "首段乘机日": first_itinerary,
            "平台": cid,
            "备注": remark_info,
            "降仓类型": created_by,
            "核实": check_status,
            "检查人": "system",
            "出票供应商": ticket_provider_alias,
            "GDS查询返回": ret_hand_luggage_str,
            "查询时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "任务id": task_id
        }

        return excel_row

    except Exception as e:
        logger.error(f"【提取Excel数据异常】task_id: {task_item.get('taskId', '')}, 错误: {e}")
        return None


def write_to_excel(excel_path, data_list, is_first_page):
    """
    将数据写入Excel文件
    
    Args:
        excel_path: Excel文件路径
        data_list: 数据列表
        is_first_page: 是否是第一页（是否需要写入表头）
    """
    try:
        # 定义Excel表头字段
        columns = [
            "序号", "换开日期", "创建时间", "类型", "内部单号", "预计利润",
            "航司", "首段乘机日", "平台", "备注", "降仓类型",
            "核实", "检查人", "出票供应商", "GDS查询返回", "查询时间", "任务id"
        ]

        # 创建DataFrame
        df = pd.DataFrame(data_list, columns=columns)

        # 检查文件是否存在
        file_exists = Path(excel_path).exists()

        if not file_exists:
            # 文件不存在：创建新文件（写入表头）
            df.to_excel(excel_path, index=False, engine='openpyxl')
            logger.info(f"【Excel写入】创建新文件：{excel_path}，共 {len(data_list)} 条记录")
        else:
            # 文件存在：追加数据（不写入表头）
            try:
                # 加载现有工作簿
                book = load_workbook(excel_path)
                ws = book.active
                start_row = ws.max_row + 1  # 从最后一行的下一行开始

                # 逐行写入数据
                for row_idx, row in enumerate(df.values, start=start_row):
                    for col_idx, value in enumerate(row, start=1):
                        ws.cell(row=row_idx, column=col_idx, value=value)

                # 保存工作簿
                book.save(excel_path)
                logger.info(
                    f"【Excel写入】追加数据到文件：{excel_path}，新增 {len(data_list)} 条记录，当前总行数：{ws.max_row}")
            except Exception as e:
                logger.error(f"【Excel追加写入失败】错误: {e}")
                logger.exception("详细堆栈信息：")

    except Exception as e:
        logger.error(f"【Excel写入异常】错误: {e}")
        logger.exception("详细堆栈信息：")


if __name__ == "__main__":
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    try:
        manual_task_auto()
    except Exception as e:
        logger.error(f"废旧出新查询核对订单异常：{e}")
