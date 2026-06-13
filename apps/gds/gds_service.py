import json
import os
import sys
import time
from dataclasses import dataclass
from typing import Optional

from openpyxl.reader.excel import load_workbook

from apps.common.constants import BASE_DIR
from apps.common.functions import json_file_with_lock, update_json_file_with_lock
from apps.dao.yuetu_account_dao import get_account_by_id
from apps.entity.refund_order import GdsAutoRefundEntity, GdsAutoPriceEntity, PassengerPriceItem
from apps.gds.A.amadeus import get_1A_token_from_redis, AmadeusHandler
from apps.gds.G.travelport import send_web_terminal_cryptic, send_fes_pnr_retrieve, get_1G_token_from_redis
from apps.gds.S.saber import send_gds_s_cmd, get_1S_token_from_redis, send_gds_s_cmd_get_json, \
    parse_ret_wfrn_ticket, parse_place_tpe_text, parse_comparision_summary_text, parse_ret_refund_ticket, \
    parse_ret_summary_text, parse_not_refund_tax, check_refund_tax, parse_commit_tax, parse_check_ticket_text
from apps.utils.loggings import web_app_log as logger
from apps.platform.third.allblue_script import grpc_add_refund_order_remark, update_refund_order_ticket_status, \
    get_allblue_token_from_redis, allblue_login, allblue_query_order_by_wait, allblue_query_order_by_time, \
    allblue_query_flight_order_detail
import re
import apps.gds.G.travelport as travelport_module
from apps.utils.locks import wait_order_lock, loc_order_lock
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill
from datetime import datetime, timedelta




def parse_ff_price_data(query_ff_payload):
    """
    解析*FF命令返回的价格数据（支持多FQ块格式）

    Args:
        query_ff_payload: *FF命令返回的文本数据

    Returns:
        list: 包含价格信息的字典列表，每个字典包含：
            - fq_index: FQ序号 (如: 1, 2, 3)
            - sequence: PNR中的序号 (如: 1, 2, 3)
            - passenger_name: 乘客姓名 (如: WANG/YAO MS)
            - passenger_type: 乘客类型 (如: JCB, JNN, JNF, ADT等，从价格行提取)
            - currency: 币种 (如: USD, CNY)
            - amount: 金额 (float) - 该FQ块下所有乘客的金额总和
            - passenger_count: 乘客数量
            - fq_command: 完整的FQ指令 (如: FQP1*JCB/-*8DE7*:BF0001/ET/CWS)
    """
    if not query_ff_payload:
        logger.warning("【解析*FF价格数据】输入数据为空")
        return []

    price_list = []

    fq_blocks = re.split(r'(?=^FQ\d+\s+-)', query_ff_payload, flags=re.MULTILINE)

    for block in fq_blocks:
        if not block.strip():
            continue

        fq_match = re.search(r'^FQ(\d+)\s+-', block, re.MULTILINE)
        if not fq_match:
            continue

        fq_index = int(fq_match.group(1))

        fq_command_pattern = r'>\s*(FQP\d+[^\n]*)'
        fq_command_match = re.search(fq_command_pattern, block)
        fq_command = fq_command_match.group(1).strip() if fq_command_match else None

        price_pattern = r'P(\d+)\s+(.*?)\s{2,}(ADT|CHD|INF|JCB|CNN\d*|INS|JNN|JNF)\s+\S+\s+(?:\S+\s+\*\s+)?([A-Z]{3})\s+([\d,]+\.?\d*)'
        price_matches = re.findall(price_pattern, block)

        if price_matches:
            first_passenger = price_matches[0]
            total_amount = 0.0
            passenger_count = 0

            for pm in price_matches:
                passenger_type = pm[2]
                currency = pm[3]
                amount_str = pm[4].replace(',', '')

                try:
                    amount = float(amount_str)
                    total_amount += amount
                    passenger_count += 1
                except ValueError:
                    logger.warning(f"【解析*FF价格数据】FQ{fq_index} 金额转换失败: {amount_str}")
                    continue

            price_info = {
                'fq_index': fq_index,
                'sequence': int(first_passenger[0]),
                'passenger_name': first_passenger[1].strip(),
                'passenger_type': first_passenger[2],
                'currency': first_passenger[3],
                'amount': total_amount,
                'passenger_count': passenger_count,
                'fq_command': fq_command
            }
            price_list.append(price_info)
            logger.info(
                f"【解析*FF价格数据】解析到FQ{fq_index}: 序号={first_passenger[0]}, 乘客姓名={first_passenger[1].strip()}, 乘客类型={first_passenger[2]}, "
                f"人数={passenger_count}, 总金额={first_passenger[3]} {total_amount}, FQ指令={fq_command}")
        else:
            logger.warning(f"【解析*FF价格数据】FQ{fq_index} 未找到价格信息")

    if not price_list:
        logger.warning(f"【解析*FF价格数据】未解析到任何价格数据，原始数据:\n{query_ff_payload}")
    else:
        logger.info(f"【解析*FF价格数据】共解析到 {len(price_list)} 条价格记录")

    return price_list


def parse_fq_sub_total(query_fq_payload):
    """
    解析FQ命令返回的数据，提取SUB TOTAL金额
    
    Args:
        query_fq_payload: FQ命令返回的文本数据
        
    Returns:
        float: SUB TOTAL金额，如果未找到则返回None
    """
    if not query_fq_payload:
        logger.warning("【解析FQ价格数据】输入数据为空")
        return None

    # 匹配 SUB TOTAL 行的正则表达式
    # 格式示例: SUB TOTAL          65.68
    # 或者: SUB TOTAL           1280.00
    sub_total_pattern = r'SUB\s+TOTAL\s+([\d,]+\.?\d*)'

    match = re.search(sub_total_pattern, query_fq_payload)
    if match:
        amount_str = match.group(1).replace(',', '')
        try:
            sub_total = float(amount_str)
            logger.info(f"【解析FQ价格数据】解析到SUB TOTAL金额: {sub_total}")
            return sub_total
        except ValueError:
            logger.warning(f"【解析FQ价格数据】SUB TOTAL金额转换失败: {amount_str}")
            return None
    else:
        logger.warning(f"【解析FQ价格数据】未找到SUB TOTAL，原始数据:\n{query_fq_payload}")
        return None


def parse_fq_command_with_sequence(query_fq_payload):
    """
    解析FQ命令返回的数据，提取FQ序号与乘客类型的映射关系及价格
    
    Args:
        query_fq_payload: FQ命令返回的文本数据
        
    Returns:
        dict: FQ序号到乘客信息的映射，例如: 
              {
                  1: {'passenger_type': 'ADT', 'amount': 185.28, 'currency': 'CAD'},
                  2: {'passenger_type': 'C09', 'amount': 185.28, 'currency': 'CAD'}
              }
    """
    if not query_fq_payload:
        logger.warning("【解析FQ命令带序号】输入数据为空")
        return {}

    fq_sequence_map = {}

    sub_total_amount = None
    price_including_taxes = None

    sub_total_pattern = r'SUB\s+TOTAL\s+([\d,]+\.?\d*)'
    sub_total_match = re.search(sub_total_pattern, query_fq_payload)
    if sub_total_match:
        try:
            sub_total_amount = float(sub_total_match.group(1).replace(',', ''))
            logger.info(f"【解析FQ命令带序号】提取到SUB TOTAL: {sub_total_amount}")
        except ValueError as e:
            logger.warning(f"【解析FQ命令带序号】SUB TOTAL金额转换失败: {str(e)}")

    price_pattern = r'\*\*PRICE\s+INCLUDING\s+TAXES\s+AND\s+FEES\s+([\d,]+\.?\d*)'
    price_match = re.search(price_pattern, query_fq_payload)
    if price_match:
        try:
            price_including_taxes = float(price_match.group(1).replace(',', ''))
            logger.info(f"【解析FQ命令带序号】提取到PRICE INCLUDING TAXES AND FEES: {price_including_taxes}")
        except ValueError as e:
            logger.warning(f"【解析FQ命令带序号】PRICE金额转换失败: {str(e)}")

    fq_pattern = r'FQ[A-Z]\s+([\d\-,]+)\s+([A-Z]{3})\s+([\d,]+\.?\d*)\s+([\d,]+\.?\d*)\s+([\d,]+\.?\d*)\s+(ADT|CHD|INF|CNN\d*|C\d{2}|JCB|JNN|JNF)'

    matches = re.finditer(fq_pattern, query_fq_payload)

    for match in matches:
        passenger_range = match.group(1)
        currency = match.group(2)
        base_fare = float(match.group(3).replace(',', ''))
        taxes = float(match.group(4).replace(',', ''))
        fqp_total = float(match.group(5).replace(',', ''))
        passenger_type = match.group(6)

        if sub_total_amount is not None:
            total = sub_total_amount
        elif price_including_taxes is not None:
            total = price_including_taxes
        else:
            total = fqp_total

        # 处理乘客范围：如果是范围格式（如 1-3），展开为多个序号
        if '-' in passenger_range:
            # 解析范围，如 "1-3"
            parts = passenger_range.split('-')
            fq_index = int(parts[0])
        else:
            fq_index = int(passenger_range)

        # 序号
        try:
            fq_sequence_map[fq_index] = {
                'passenger_type': passenger_type,
                'amount': total,
                'currency': currency,
                'base_fare': base_fare,
                'taxes': taxes
            }
            logger.info(f"【解析FQ命令带序号】FQ{fq_index}: 乘客类型={passenger_type}, 币种={currency}, 总额={total}")
        except ValueError:
            # 如果不是数字，直接使用字符串作为键
            fq_sequence_map[passenger_range] = {
                'passenger_type': passenger_type,
                'amount': total,
                'currency': currency,
                'base_fare': base_fare,
                'taxes': taxes
            }
            logger.info(
                f"【解析FQ命令带序号】FQ{passenger_range}: 乘客类型={passenger_type}, 币种={currency}, 总额={total}")

    if fq_sequence_map:
        logger.info(f"【解析FQ命令带序号】共解析到 {len(fq_sequence_map)} 个FQ序号: {list(fq_sequence_map.keys())}")
    else:
        logger.warning(f"【解析FQ命令带序号】未解析到任何FQ序号，原始数据:\n{query_fq_payload[:500]}")

    return fq_sequence_map


def parse_fq_passenger_prices(query_fq_payload):
    """
    解析FQ命令返回的数据，提取各乘客类型的GRAND TOTAL价格

    Args:
        query_fq_payload: FQ命令返回的文本数据

    Returns:
        dict: 乘客类型到价格的映射，例如: {'ADT': 103.55, 'C07': 103.55, 'INF': 0.0}
    """
    if not query_fq_payload:
        logger.warning("【解析FQ乘客价格】输入数据为空")
        return {}

    passenger_prices = {}

    # 按乘客类型分割数据块（ADT、C07、CNN、INF等）
    # 格式示例: ADT 或 C07 或 INF （单独一行，后面紧跟 DESCRIPTION 行）
    # 注意：CNN 可能带数字后缀（如 CNN6），需要使用正则匹配
    passenger_types = ['ADT', 'CHD', 'INF', 'JCB', 'JNN', 'JNF']
    c_type_pattern = r'^\s*C(0[7-9]|1[0-2])\s*$'  # C07-C12
    cnn_type_pattern = r'^\s*CNN\d*\s*$'  # CNN, CNN6, CNN9等

    for ptype in passenger_types:
        # 查找乘客类型标记行（如 "ADT" 单独一行）
        # 关键：必须后面紧跟 DESCRIPTION 行，以确保是价格块而不是行李政策
        pattern = rf'^\s*{re.escape(ptype)}\s*$'
        matches = list(re.finditer(pattern, query_fq_payload, re.MULTILINE))

        if not matches:
            continue

        # 遍历所有匹配，找到真正包含 GRAND TOTAL 的那个块
        found_valid_block = False
        for match in matches:
            start_pos = match.end()

            # 在该乘客类型块中查找 GRAND TOTAL
            # 格式示例: GRAND TOTAL         103.55
            grand_total_pattern = r'GRAND\s+TOTAL\s+([\d,]+\.?\d*)'

            # 只在该乘客类型块内搜索（到下一个乘客类型或文件末尾）
            # 查找下一个乘客类型的位置
            next_type_pos = len(query_fq_payload)

            # 检查所有已知乘客类型
            all_patterns = [rf'^\s*{re.escape(t)}\s*$' for t in passenger_types]
            all_patterns.append(c_type_pattern)
            all_patterns.append(cnn_type_pattern)

            for other_pattern in all_patterns:
                other_match = re.search(other_pattern, query_fq_payload[start_pos:], re.MULTILINE)
                if other_match:
                    next_type_pos = min(next_type_pos, start_pos + other_match.start())

            # 在当前块内搜索
            block_text = query_fq_payload[start_pos:next_type_pos]
            grand_total_match = re.search(grand_total_pattern, block_text)

            if grand_total_match:
                amount_str = grand_total_match.group(1).replace(',', '')
                try:
                    amount = float(amount_str)
                    # 使用实际匹配到的乘客类型作为key
                    actual_type = match.group(0).strip()
                    passenger_prices[actual_type] = amount
                    logger.info(f"【解析FQ乘客价格】{actual_type}: GRAND TOTAL = {amount}")
                    found_valid_block = True
                    break  # 找到有效的块就跳出
                except ValueError:
                    logger.warning(f"【解析FQ乘客价格】{ptype} 金额转换失败: {amount_str}")

        if not found_valid_block:
            logger.warning(f"【解析FQ乘客价格】{ptype} 未找到GRAND TOTAL")

    # 特殊处理 C 类型（C07-C12）
    c_matches = list(re.finditer(c_type_pattern, query_fq_payload, re.MULTILINE))
    for match in c_matches:
        ptype = match.group(0).strip()
        start_pos = match.end()

        grand_total_pattern = r'GRAND\s+TOTAL\s+([\d,]+\.?\d*)'

        # 查找下一个乘客类型的位置
        next_type_pos = len(query_fq_payload)
        all_patterns = [rf'^\s*{re.escape(t)}\s*$' for t in passenger_types]
        all_patterns.append(c_type_pattern)
        all_patterns.append(cnn_type_pattern)

        for other_pattern in all_patterns:
            other_match = re.search(other_pattern, query_fq_payload[start_pos:], re.MULTILINE)
            if other_match:
                next_type_pos = min(next_type_pos, start_pos + other_match.start())

        block_text = query_fq_payload[start_pos:next_type_pos]
        grand_total_match = re.search(grand_total_pattern, block_text)

        if grand_total_match and ptype not in passenger_prices:
            amount_str = grand_total_match.group(1).replace(',', '')
            try:
                amount = float(amount_str)
                passenger_prices[ptype] = amount
                logger.info(f"【解析FQ乘客价格】{ptype}: GRAND TOTAL = {amount}")
            except ValueError:
                logger.warning(f"【解析FQ乘客价格】{ptype} 金额转换失败: {amount_str}")

    # 特殊处理 CNN 类型（CNN, CNN6, CNN9等）
    cnn_matches = list(re.finditer(cnn_type_pattern, query_fq_payload, re.MULTILINE))
    for match in cnn_matches:
        ptype = match.group(0).strip()
        start_pos = match.end()

        grand_total_pattern = r'GRAND\s+TOTAL\s+([\d,]+\.?\d*)'

        # 查找下一个乘客类型的位置
        next_type_pos = len(query_fq_payload)
        all_patterns = [rf'^\s*{re.escape(t)}\s*$' for t in passenger_types]
        all_patterns.append(c_type_pattern)
        all_patterns.append(cnn_type_pattern)

        for other_pattern in all_patterns:
            other_match = re.search(other_pattern, query_fq_payload[start_pos:], re.MULTILINE)
            if other_match:
                next_type_pos = min(next_type_pos, start_pos + other_match.start())

        block_text = query_fq_payload[start_pos:next_type_pos]
        grand_total_match = re.search(grand_total_pattern, block_text)

        if grand_total_match and ptype not in passenger_prices:
            amount_str = grand_total_match.group(1).replace(',', '')
            try:
                amount = float(amount_str)
                passenger_prices[ptype] = amount
                logger.info(f"【解析FQ乘客价格】{ptype}: GRAND TOTAL = {amount}")
            except ValueError:
                logger.warning(f"【解析FQ乘客价格】{ptype} 金额转换失败: {amount_str}")

    if passenger_prices:
        logger.info(f"【解析FQ乘客价格】共解析到 {len(passenger_prices)} 种乘客类型价格: {passenger_prices}")
    else:
        logger.warning(f"【解析FQ乘客价格】未解析到任何乘客价格，原始数据:\n{query_fq_payload[:500]}")

    return passenger_prices


def parse_save_ff_multiple_prices(save_payload):
    """
    解析*FF保存后返回的多条价格数据
    
    Args:
        save_payload: *FF保存命令返回的文本数据
        
    Returns:
        list: 包含价格信息的字典列表，每个字典包含：
            - fq_index: FQ序号 (如: 1, 2)
            - sequence: PNR中的序号 (如: 1)
            - passenger_type: 乘客类型 (如: JCB, ADT)
            - currency: 币种 (如: USD, CNY)
            - amount: 金额 (float)
            - raw_block: 原始数据块
    """
    if not save_payload:
        logger.warning("【解析保存FF多条价格数据】输入数据为空")
        return []

    price_list = []

    # 按 FQ 序号分割数据块
    # 格式: FQ1  - S1 ... 或 FQ2  - S1 ...
    fq_blocks = re.split(r'(?=^FQ\d+\s+-)', save_payload, flags=re.MULTILINE)

    for block in fq_blocks:
        if not block.strip():
            continue

        # 提取 FQ 序号
        fq_match = re.search(r'^FQ(\d+)\s+-', block, re.MULTILINE)
        if not fq_match:
            continue

        fq_index = int(fq_match.group(1))

        # 提取价格行（支持一个FQ块内有多条乘客记录）
        # 格式1: P1  WANG/YAO MS               JCB   A  15MAY26 *  USD   64.55
        # 格式2: P1  WANG/YAO MR               JCB   X             CAD  182.13 (没有日期和*)
        #       P2  WANG/XIANG MISS           C09   G  15MAY26 *  CAD  185.28
        #       P2  WANG/XIAO MISS            CNN6  G  15MAY26 *  USD   72.43 (CNN后带数字)
        # 支持所有乘客类型：ADT, CHD, INF, JCB, CNN, CNN6, INS, JNN, JNF, C07-C12等
        price_pattern = r'P(\d+)\s+(.+?)\s{2,}(ADT|CHD|INF|JCB|CNN\d*|INS|JNN|JNF|C07|C08|C09|C10|C11|C12)\s+\S+\s+(?:\S+\s+\*\s+)?([A-Z]{3})\s+([\d,]+\.?\d*)'

        # 使用 finditer 匹配所有价格行
        price_matches = list(re.finditer(price_pattern, block))

        if not price_matches:
            logger.warning(f"【解析保存FF多条价格数据】FQ{fq_index} 未找到价格信息")
            continue

        # 遍历所有匹配的价格记录
        for price_match in price_matches:
            sequence = int(price_match.group(1))
            passenger_name = price_match.group(2).strip()  # 提取乘客名称
            passenger_type = price_match.group(3)
            currency = price_match.group(4)
            amount_str = price_match.group(5).replace(',', '')

            # 提取完整的FQ指令
            # 格式: >FQP1*JCB/-*8DE7*:BF0001/ET/CWS
            fq_command_pattern = r'>\s*(FQP\d+[^\n]*)'
            fq_command_match = re.search(fq_command_pattern, block)
            fq_command = fq_command_match.group(1).strip() if fq_command_match else None

            try:
                amount = float(amount_str)
            except ValueError:
                logger.warning(f"【解析保存FF多条价格数据】FQ{fq_index} 序号{sequence} 金额转换失败: {amount_str}")
                continue

            price_info = {
                'fq_index': fq_index,
                'sequence': sequence,
                'passenger_name': passenger_name,  # 新增乘客名称字段
                'passenger_type': passenger_type,
                'currency': currency,
                'amount': amount,
                'fq_command': fq_command,
                'raw_block': block.strip()
            }
            price_list.append(price_info)
            logger.info(
                f"【解析保存FF多条价格数据】解析到FQ{fq_index}，乘客名称={passenger_name}, 乘客类型={passenger_type}, 币种={currency}, 金额={amount}")

    if not price_list:
        logger.warning(f"【解析保存FF多条价格数据】未解析到任何价格数据，原始数据:\n{save_payload}")
    else:
        logger.info(f"【解析保存FF多条价格数据】共解析到 {len(price_list)} 条价格记录")

    return price_list


def save_adtk_to_excel(excel_path, pnr, adtk_line):
    """
    将PNR和ADTK数据保存到Excel文件
    
    Args:
        excel_path: Excel文件路径
        pnr: PNR编码
        adtk_line: SSR ADTK行数据
    """
    try:
        # 确保目录存在
        dir_path = os.path.dirname(excel_path)
        if not os.path.exists(dir_path):
            os.makedirs(dir_path)

        # 如果文件存在，则加载；否则创建新的
        if os.path.exists(excel_path):
            from openpyxl import load_workbook
            wb = load_workbook(excel_path)
            ws = wb.active
        else:
            wb = Workbook()
            ws = wb.active
            ws.title = "GDS ADTK Data"

            # 设置表头
            headers = ["序号", "PNR", "SSR ADTK数据", "查询时间"]
            ws.append(headers)

            # 设置表头样式
            header_font = Font(bold=True, color="FFFFFF")
            header_alignment = Alignment(horizontal="center", vertical="center")
            header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")

            for cell in ws[1]:
                cell.font = header_font
                cell.alignment = header_alignment
                cell.fill = header_fill

            # 设置列宽
            ws.column_dimensions['A'].width = 8
            ws.column_dimensions['B'].width = 15
            ws.column_dimensions['C'].width = 80
            ws.column_dimensions['D'].width = 20

        # 获取当前行数（作为序号）
        row_num = ws.max_row

        # 获取当前时间
        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # 添加数据行
        data_row = [row_num - 1, pnr, adtk_line, current_time]
        ws.append(data_row)

        # 设置数据行样式
        data_alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        for cell in ws[row_num]:
            cell.alignment = data_alignment

        # 保存文件
        wb.save(excel_path)
        logger.info(f"【保存ADTK数据到Excel】成功保存PNR={pnr}的数据到 {excel_path}")

    except Exception as e:
        logger.error(f"【保存ADTK数据到Excel】失败：{str(e)}")
        raise


def auto_gds_get_hand_luggage(carrier, pnr, pcc_config, gds_type):
    ##gds返回的结果
    gds_hand_luggage_str = ""
    ##解析出来的手提行李信息
    parse_hand_luggage_data = ""

    ##获取GDS对应的行李数据
    logger.info(
        f"【GDS全自动检查手提行李-{gds_type}-{pnr}】获取GDS对应的行李数据。PCC：{pcc_config},航司：{carrier}")
    if gds_type == "G":
        gds = "1G"
        # 从 Redis 获取 token（包含 headers 和 cookies）
        token_data = get_1G_token_from_redis()

        if not token_data:
            logger.error("【发送指令】Redis 中未找到有效的 1G token，请先登录")
            return gds_hand_luggage_str, parse_hand_luggage_data

        travelport_module.session.headers = token_data.get("headers", {})
        travelport_module.session.cookies = token_data.get("cookies", {})

        logger.info(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】PCC：{pcc_config}。开始执行1G指令！！")
        ##1、刷新指令
        flush_cmd = "I"
        logger.info(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】1、执行刷新指令：{flush_cmd}")
        ret_flush_json = send_web_terminal_cryptic(flush_cmd)
        flush_payload = ret_flush_json.get("payload", "")
        logger.warning(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】1、执行刷新指令返回结果：\n{flush_payload}")
        time.sleep(1)

        ##2、切换配置
        # SEM/282Q/AG
        switch_config_cmd = f"SEM/{pcc_config}/AG"
        logger.info(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】2、执行切换配置指令：{switch_config_cmd}")
        ret_switch_config_json = send_web_terminal_cryptic(switch_config_cmd)
        switch_config_payload = ret_switch_config_json.get("payload", "")
        logger.warning(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】2、执行切换配置指令返回结果：\n{switch_config_payload}")
        time.sleep(1)

        ##3、*PNR  打开PNR
        # *PNR
        logger.info(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】3、执行打开PNR指令：*{pnr}")
        ret_pnr_json = send_fes_pnr_retrieve(pnr)
        # logger.warning(f"【GDS 全自动检查手提行李】3、执行打开PNR指令：*{pnr},执行结果：\n{ret_pnr_json}")

        fqc_carrier_cmd = f"FQC{carrier}"
        logger.info(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】4、执行FQC航司：{fqc_carrier_cmd}")
        ret_fqc_carrier_json = send_web_terminal_cryptic(fqc_carrier_cmd)
        ret_fqc_carrier_payload = ret_fqc_carrier_json.get("payload", "")
        # logger.warning(f"【GDS 全自动提交退票】4、执行FQC航司：{fqc_carrier_cmd},执行结果：\n{ret_fqc_carrier_payload}")

        # 解析 FQC 返回的行李信息
        if ret_fqc_carrier_payload:
            lines = ret_fqc_carrier_payload.split('\n')
            baggage_lines = []
            carry_on_lines = []
            current_section = None

            for line_idx, line in enumerate(lines):
                stripped_line = line.strip()
                # 检测 BAGGAGE ALLOWANCE 标记（托运行李开始）
                # 必须是独立的标题行，不能是 BAG 行中的内容
                if stripped_line == 'BAGGAGE ALLOWANCE':
                    current_section = 'baggage'
                    logger.debug(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】第{line_idx}行：检测到托运行李开始标记")
                    continue
                # 检测 CARRY ON ALLOWANCE 标记（手提行李开始，托运行李结束）
                elif stripped_line == 'CARRY ON ALLOWANCE':
                    current_section = 'carry_on'
                    logger.debug(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】第{line_idx}行：检测到手提行李开始标记")
                    continue
                # 检测到 BAGGAGE DISCOUNTS（手提行李结束）
                elif 'BAGGAGE DISCOUNTS' in stripped_line:
                    if current_section:
                        logger.debug(
                            f"【GDS全自动检查手提行李-{gds_type}-{pnr}】第{line_idx}行：检测到结束标记，当前区域：{current_section}")
                        current_section = None
                    continue

                # 根据当前区域收集数据（包括空行）
                if current_section == 'baggage':
                    baggage_lines.append(line)
                elif current_section == 'carry_on':
                    carry_on_lines.append(line)

            # 组合成字符串并清理多余空行
            baggage_info = '\n'.join(baggage_lines).strip() if baggage_lines else ""
            carry_on_info = '\n'.join(carry_on_lines).strip() if carry_on_lines else ""

            logger.info(
                f"【GDS全自动检查手提行李-{gds_type}-{pnr}】4、提取托运行李信息（共{len(baggage_lines)}行）：\n{baggage_info}")
            logger.info(
                f"【GDS全自动检查手提行李-{gds_type}-{pnr}】4、提取手提行李信息（共{len(carry_on_lines)}行）：\n{carry_on_info}")

            # 从完整段落中提取关键行李件数信息（BAG 行之前的第一行）
            baggage_piece = ""
            carry_on_piece = ""

            if baggage_info:
                baggage_lines_list = baggage_info.split('\n')
                for line in baggage_lines_list:
                    stripped = line.strip()
                    # 找到第一个不以 BAG 开头的非空行（通常是 "GQ ATHAMS  0PC" 这种格式）
                    if stripped and not stripped.startswith('BAG') and not stripped.startswith('VIEWTRIP'):
                        # 匹配航司代码 + 地名的格式
                        if re.match(r'^[A-Z0-9]{2}\s+\w+', stripped):
                            baggage_piece = stripped
                            break

            if carry_on_info:
                carry_on_lines_list = carry_on_info.split('\n')
                for line in carry_on_lines_list:
                    stripped = line.strip()
                    # 找到第一个不以 BAG 开头的非空行
                    if stripped and not stripped.startswith('BAG'):
                        if re.match(r'^[A-Z0-9]{2}\s+\w+', stripped):
                            carry_on_piece = stripped
                            break

            logger.info(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】4、提取托运行李件数：{baggage_piece}")
            logger.info(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】4、提取手提行李件数：{carry_on_piece}")

            parse_hand_luggage_data = carry_on_piece

            # 判断是否成功提取到行李信息
            if baggage_info or carry_on_info:
                gds_hand_luggage_str = f"托运行李件信息:{baggage_piece}\n手提行李信息：{carry_on_piece}"
                logger.info(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】4、返回结果：{gds_hand_luggage_str}")
            else:
                # 如果都没获取到，返回原始命令结果
                gds_hand_luggage_str = f"GDS查询错误，命令返回结果：{ret_fqc_carrier_payload}"
                logger.warning(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】4、未提取到行李信息，返回原始数据")
    elif gds_type == "S":
        gds = "1S"
        token_json = get_1S_token_from_redis()
        if not token_json:
            logger.error("【发送指令】Redis 中未找到有效的 1S token，登录失败！！")
            return gds_hand_luggage_str, parse_hand_luggage_data

        ##1、刷新指令
        flush_cmd = "I"
        logger.info(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】1、执行刷新指令：{flush_cmd}")
        ret_flush_data = send_gds_s_cmd(token_json, flush_cmd)
        logger.warning(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】1、执行刷新指令返回结果：\n{ret_flush_data}")
        # ###切换配置
        switch_config_cmd = f"AAA{pcc_config}"
        logger.info(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】2、执行切换配置指令：{switch_config_cmd}")
        ret_switch_config = send_gds_s_cmd(token_json, switch_config_cmd)
        logger.warning(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】2、执行切换配置指令返回结果：\n{ret_switch_config}")

        ## 3、 打开PNR
        logger.info(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】3、执行打开PNR指令：*{pnr}")
        ret_pnr_data = send_gds_s_cmd(token_json, f"*{pnr}")
        # logger.warning(f"【GDS 全自动检查手提行李】3、打开PNR返回结果：\n{ret_pnr_data}")

        ## 4、 WPA航司
        # ###切换配置
        wpa_carrier_cmd = f"WPA{carrier}"
        logger.info(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】4、执行查询航司信息：{wpa_carrier_cmd}")
        ret_json = send_gds_s_cmd_get_json(token_json, wpa_carrier_cmd)
        # logger.warning(f"【GDS 全自动检查手提行李】4、执行查询航司信息返回结果：\n{ret_json}")

        command_flow_json = ret_json.get("d.CommandFlow", {})
        # ret_command = command_flow_json.get("d.Command", "")
        # logger.info("执行返回的命令：\n" + ret_command)
        ret_data = command_flow_json.get("d.Data", [])
        baggage_provisions_text = []

        # 检查是否有错误信息
        flow_results = command_flow_json.get("d.FlowResults", {})
        errors = flow_results.get("d.Error", [])
        if errors:
            error_msg = errors[0].get("d.Message", "") if errors else ""
            logger.warning(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】4、WPA查询返回错误：{error_msg}")
            gds_hand_luggage_str = f"GDS查询错误：{error_msg}"
            return gds_hand_luggage_str, parse_hand_luggage_data

        for item in ret_data:
            ret_data_text = item.get("d.Screen", {}).get("d.Text", "")
            if ret_data_text:
                # 安全地获取行李数据，避免索引越界
                pnr_pricing_rs_list = item.get("d.Structure", {}).get("o.ExtensionPoint_Summary", {}).get(
                    "ppr.PNRPricingRS", [])
                if not pnr_pricing_rs_list or len(pnr_pricing_rs_list) == 0:
                    logger.warning(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】4、未找到PNRPricingRS数据")
                    gds_hand_luggage_str = "GDS查询错误：未找到PNRPricingRS数据"
                    continue

                summary = pnr_pricing_rs_list[0].get("ppr.Summary", {})
                passenger_details = summary.get("ppr.PassengerDetails", {})
                passenger_detail_list = passenger_details.get("ppr.PassengerDetail", [])

                if not passenger_detail_list or len(passenger_detail_list) == 0:
                    logger.warning(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】4、未找到PassengerDetail数据")
                    continue

                baggage_provisions_texts = passenger_detail_list[0].get("ppr.BaggageProvisionsTexts", {})
                baggage_provisions_text = baggage_provisions_texts.get("ppr.BaggageProvisionsText", [])
                break

        logger.info(f"执行返回的命令：{baggage_provisions_text}")
        for index, text in enumerate(baggage_provisions_text):
            if "CARRY ON ALLOWANCE" in text:
                # 获取下一个元素
                if index + 1 < len(baggage_provisions_text):
                    gds_hand_luggage_str = baggage_provisions_text[index + 1]
                else:
                    gds_hand_luggage_str = ""
                break

        if gds_hand_luggage_str == "" and len(baggage_provisions_text) > 0:
            gds_hand_luggage_str = "\n ".join(baggage_provisions_text) if baggage_provisions_text else ""

        parse_hand_luggage_data = parse_gds_baggage_allowance(gds_hand_luggage_str)
        ##如果为空则设置0KG
        if parse_hand_luggage_data == "NIL":
            parse_hand_luggage_data = "0KG"

        logger.warning(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】4、执行查询航司返回行李结果：\n{gds_hand_luggage_str}")
    elif gds_type == "A":
        gds = "1A"
        authorization_token = get_1A_token_from_redis()
        if not authorization_token:
            logger.error("【发送指令】Redis 中未找到有效的 1S token，登录失败！！")
            return gds_hand_luggage_str, parse_hand_luggage_data

        amadeus = AmadeusHandler()
        rt_pnr_cmd = f"RT{pnr}"
        logger.info(f"GDS全自动检查手提行李-{gds_type}-{pnr}1、使用PCC:{pcc_config},执行RT编码命令：{rt_pnr_cmd}")
        ret_rt_pnr_data = amadeus.inputCommand(pcc_config, rt_pnr_cmd)
        logger.warning(
            f"GDS全自动检查手提行李-{gds_type}-{pnr}1、使用PCC:{pcc_config},执行RT编码命令返回结果：\n{ret_rt_pnr_data}")
        time.sleep(1)
        fxk_g_bg_cmd = "FXK/G-BG"
        logger.info(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】2、使用PCC:{pcc_config},执行查询行李命令：{fxk_g_bg_cmd}")
        ret_fxk_g_bg_data = amadeus.inputCommand(pcc_config, fxk_g_bg_cmd)
        logger.warning(
            f"【GDS全自动检查手提行李-{gds_type}-{pnr}】2、使用PCC:{pcc_config},执行查询行李命令返回结果：\n{ret_fxk_g_bg_data}")

        # 解析 FXK/G-BG 返回的行李信息
        if ret_fxk_g_bg_data:
            lines = ret_fxk_g_bg_data.split('\n')
            baggage_piece = ""
            carry_on_piece = ""
            baggage_line_content = ""
            carry_on_line_content = ""

            for line in lines:
                stripped_line = line.strip()
                # 提取托运行李信息（FREE BAGGAGE ALLOWANCE）
                if 'FREE BAGGAGE ALLOWANCE' in stripped_line and not baggage_piece:
                    # 匹配格式如：FBA  FREE BAGGAGE ALLOWANCE 0PC - 或 FREE BAGGAGE ALLOWANCE 32KG -
                    match = re.search(r'FREE BAGGAGE ALLOWANCE\s*(\d+(?:PC|KG))', stripped_line)
                    if match:
                        baggage_piece = match.group(1)
                        baggage_line_content = stripped_line

                # 提取手提行李信息（CARRYON HAND BAGGAGE ALLOWANCE）
                elif 'CARRYON HAND BAGGAGE ALLOWANCE' in stripped_line and not carry_on_piece:
                    # 匹配格式如：COA  CARRYON HAND BAGGAGE ALLOWANCE 0PC - 或 CARRYON HAND BAGGAGE ALLOWANCE8KG -
                    match = re.search(r'CARRYON HAND BAGGAGE ALLOWANCE\s*(\d+(?:PC|KG))', stripped_line)
                    if match:
                        carry_on_piece = match.group(1)
                        carry_on_line_content = stripped_line

                # 如果上面没匹配到，尝试匹配 CARRYON ALLOWANCE 格式
                elif 'CARRYON ALLOWANCE' in stripped_line and not carry_on_piece:
                    # 匹配格式如：CARRYON ALLOWANCE 0PC 或 CARRYON ALLOWANCE 7KG
                    match = re.search(r'CARRYON ALLOWANCE\s*(\d+(?:PC|KG))', stripped_line)
                    if match:
                        carry_on_piece = match.group(1)
                        carry_on_line_content = stripped_line

            logger.warning(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】2、提取免费行李数据：{baggage_piece}")
            logger.warning(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】2、免费行李完整行：{baggage_line_content}")
            logger.warning(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】2、提取手提托运行李数据：{carry_on_piece}")
            logger.warning(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】2、手提行李完整行：{carry_on_line_content}")
            if carry_on_line_content == "":
                logger.info(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】2、第一页没有找到手提行李数据，执行第1次MD翻页！！")
                logger.info(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】2、使用PCC:{pcc_config},执行翻页指令：MD")
                ret_md_data = amadeus.inputCommand(pcc_config, "MD")
                logger.warning(
                    f"【GDS全自动检查手提行李-{gds_type}-{pnr}】2、使用PCC:{pcc_config},执行第1次MD翻页返回结果：\n{ret_md_data}")

                # 解析第一次MD翻页后的行李信息
                if ret_md_data:
                    lines = ret_md_data.split('\n')
                    carry_on_piece = ""
                    carry_on_line_content = ""

                    for line in lines:
                        stripped_line = line.strip()
                        # 提取手提行李信息（CARRYON HAND BAGGAGE ALLOWANCE）
                        if 'CARRYON HAND BAGGAGE ALLOWANCE' in stripped_line and not carry_on_piece:
                            match = re.search(r'CARRYON HAND BAGGAGE ALLOWANCE\s*(\d+(?:PC|KG))', stripped_line)
                            if match:
                                carry_on_piece = match.group(1)
                                carry_on_line_content = stripped_line

                        # 如果上面没匹配到，尝试匹配 CARRYON ALLOWANCE 格式
                        elif 'CARRYON ALLOWANCE' in stripped_line and not carry_on_piece:
                            match = re.search(r'CARRYON ALLOWANCE\s*(\d+(?:PC|KG))', stripped_line)
                            if match:
                                carry_on_piece = match.group(1)
                                carry_on_line_content = stripped_line

                # 如果第一次MD翻页后仍未找到，执行第2次MD翻页
                if carry_on_line_content == "":
                    logger.info(
                        f"【GDS全自动检查手提行李-{gds_type}-{pnr}】2、第1次MD翻页仍未找到手提行李数据，执行第2次MD翻页！！")
                    logger.info(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】2、使用PCC:{pcc_config},执行第2次翻页指令：MD")
                    ret_md_data_2nd = amadeus.inputCommand(pcc_config, "MD")
                    logger.warning(
                        f"【GDS全自动检查手提行李-{gds_type}-{pnr}】2、使用PCC:{pcc_config},执行第2次MD翻页返回结果：\n{ret_md_data_2nd}")

                    # 解析第二次MD翻页后的行李信息
                    if ret_md_data_2nd:
                        lines = ret_md_data_2nd.split('\n')
                        carry_on_piece = ""
                        carry_on_line_content = ""

                        for line in lines:
                            stripped_line = line.strip()
                            # 提取手提行李信息（CARRYON HAND BAGGAGE ALLOWANCE）
                            if 'CARRYON HAND BAGGAGE ALLOWANCE' in stripped_line and not carry_on_piece:
                                match = re.search(r'CARRYON HAND BAGGAGE ALLOWANCE\s*(\d+(?:PC|KG))', stripped_line)
                                if match:
                                    carry_on_piece = match.group(1)
                                    carry_on_line_content = stripped_line

                            # 如果上面没匹配到，尝试匹配 CARRYON ALLOWANCE 格式
                            elif 'CARRYON ALLOWANCE' in stripped_line and not carry_on_piece:
                                match = re.search(r'CARRYON ALLOWANCE\s*(\d+(?:PC|KG))', stripped_line)
                                if match:
                                    carry_on_piece = match.group(1)
                                    carry_on_line_content = stripped_line

                    if carry_on_line_content:
                        logger.info(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】2、第2次MD翻页成功找到手提行李数据")
                    else:
                        logger.warning(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】2、第2次MD翻页仍未找到手提行李数据")

            # 判断是否成功提取到行李信息
            if baggage_piece or carry_on_piece:
                gds_hand_luggage_str = f"免费行李信息：{baggage_line_content} \n手提托运行李信息：{carry_on_line_content}"
                parse_hand_luggage_data = carry_on_piece
            else:
                # 如果都没获取到，返回原始命令结果
                gds_hand_luggage_str = f"GDS查询错误，命令返回结果：{ret_fxk_g_bg_data}"
    else:
        logger.error(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】GDS 类型错误！！")
        gds_hand_luggage_str = f"GDS查询错误"

    logger.info(f"【GDS全自动检查手提行李-{gds_type}-{pnr}】 解析手提行李数据：{parse_hand_luggage_data}")
    return gds_hand_luggage_str, parse_hand_luggage_data


def parse_gds_baggage_allowance(baggage_str):
    """
    解析GDS行李额度字符串，提取行李值
    
    支持的格式：
    - AMSATH ATHAMS-01P/GQ  -> 提取 01P
    - SGNHKG-07KG/VJ       -> 提取 07KG
    - SCLAEP AEPSCL-NIL/H2 -> 提取 NIL
    
    Args:
        baggage_str: GDS行李额度字符串
        
    Returns:
        str: 提取的行李值（如 01P, 07KG, NIL），如果未找到则返回空字符串
    """
    if not baggage_str:
        return ""

    try:
        # 清理字符串，去除首尾空格
        baggage_str = baggage_str.strip()

        # 匹配模式：在横杠(-)和斜杠(/)之间的内容
        # 例如：AMSATH ATHAMS-01P/GQ -> 匹配 01P
        # 例如：SGNHKG-07KG/VJ -> 匹配 07KG
        # 例如：SCLAEP AEPSCL-NIL/H2 -> 匹配 NIL
        match = re.search(r'-([\w]+)/', baggage_str)

        if match:
            result = match.group(1)
            logger.info(f"【解析GDS行李】从 '{baggage_str}' 中提取到行李值: {result}")
            return result
        else:
            logger.warning(f"【解析GDS行李】无法从 '{baggage_str}' 中提取行李值")
            return ""

    except Exception as e:
        logger.error(f"【解析GDS行李】解析异常: {str(e)}, 原始字符串: {baggage_str}")
        return ""


def gds_auto_price_service(auto_price_entity: GdsAutoPriceEntity):
    ret_data = None

    gds_type = auto_price_entity.gds_type
    pnr = auto_price_entity.pnr
    pcc = auto_price_entity.pcc
    passenger_type_list = auto_price_entity.passenger_type_list

    logger.info(f"【GDS全自动查/删价格-{gds_type}-{pnr}】,开始执行GDS全自动价格!!")
    if gds_type == "G":
        gds = "1G"
        # 从 Redis 获取 token（包含 headers 和 cookies）
        token_data = get_1G_token_from_redis()

        if not token_data:
            logger.error("【发送指令】Redis 中未找到有效的 1G token，请先登录")
            raise Exception("1G登录失败！！")

        travelport_module.session.headers = token_data.get("headers", {})
        travelport_module.session.cookies = token_data.get("cookies", {})

        logger.info(f"【GDS全自动查/删价格-{gds_type}-{pnr}】PCC：{pcc}。开始执行1G指令！！")
        ##1、刷新指令
        # I
        flush_cmd = "I"
        logger.info(f"【GDS全自动查/删价格--{gds_type}-{pnr}】1、执行刷新指令：{flush_cmd}")
        ret_flush_json = send_web_terminal_cryptic(flush_cmd)
        flush_payload = ret_flush_json.get("payload", "")
        logger.warning(f"【GDS全自动查/删价格--{gds_type}-{pnr}】1、执行刷新指令返回结果：\n{flush_payload}")
        time.sleep(1)
        if "IGNORED" not in flush_payload:
            raise Exception("执行1G指令返回异常！！！")

        ##2、切换配置
        # SEM/55K2/AG
        switch_config_cmd = f"SEM/{pcc}/AG"
        logger.info(f"【GDS全自动查/删价格--{gds_type}-{pnr}】2、执行切换配置指令：{switch_config_cmd}")
        ret_switch_config_json = send_web_terminal_cryptic(switch_config_cmd)
        switch_config_payload = ret_switch_config_json.get("payload", "")
        logger.warning(f"【GDS全自动查/删价格--{gds_type}-{pnr}】2、执行切换配置指令返回结果：\n{switch_config_payload}")
        time.sleep(1)

        ##3、打开pnr
        # *GWCV8W
        open_pnr_cmd = f"*{pnr}"
        logger.info(f"【GDS全自动查/删价格--{gds_type}-{pnr}】3、执行打开编码：{open_pnr_cmd}")
        ret_open_pnr_json = send_web_terminal_cryptic(open_pnr_cmd)
        open_pnr_payload = ret_open_pnr_json.get("payload", "")
        logger.warning(f"【GDS全自动查/删价格--{gds_type}-{pnr}】3、执行打开编码返回结果：\n{open_pnr_payload}")
        time.sleep(1)

        ##4、看存的价格
        # *FF
        query_ff_cmd = f"*FF"
        logger.info(f"【GDS全自动查/删价格--{gds_type}-{pnr}】4、执行看存价编码：{query_ff_cmd}")
        ret_query_ff_json = send_web_terminal_cryptic(query_ff_cmd)
        query_ff_payload = ret_query_ff_json.get("payload", "")
        logger.warning(f"【GDS全自动查/删价格--{gds_type}-{pnr}】4、执行看存价编码返回结果：\n{query_ff_payload}")
        time.sleep(1)

        ## 解析*FF返回的价格数据
        price_list = parse_ff_price_data(query_ff_payload)
        if price_list:
            logger.info(f"【GDS全自动查/删价格--{gds_type}-{pnr}】解析到 {len(price_list)} 条价格记录:")
            for price_info in price_list:
                logger.info(f"  - 序号: {price_info['sequence']}, 乘客类型: {price_info['passenger_type']}, "
                            f"币种: {price_info['currency']}, 金额: {price_info['amount']}")

            # 按照乘客类型匹配传入的价格和GDS查询到的价格
            # 注意：使用 pq_type 进行匹配，因为 GDS 返回的 passenger_type 实际上对应传入的 pq_type
            logger.info(f"【GDS全自动查/删价格--{gds_type}-{pnr}】开始按乘客类型匹配价格:")
            price_match_result = {}
            for ff_price in price_list:
                gds_passenger_type = ff_price['passenger_type']  # GDS返回的类型（如 JCB, JNN, JNF）
                ff_amount = ff_price['amount']

                # 在传入的列表中查找相同 pq_type 的价格
                matched_item = None
                for item in passenger_type_list:
                    if item.pq_type == gds_passenger_type:
                        matched_item = item
                        break

                if matched_item:
                    provider_price = matched_item.provider_total_price
                    price_diff = ff_amount - provider_price if provider_price else None
                    price_match_result[gds_passenger_type] = {
                        'fq_index': ff_price.get('fq_index'),
                        'ff_amount': ff_amount,
                        'provider_passenger_type': matched_item.passenger_type,
                        'provider_pq_type': matched_item.pq_type,
                        'provider_amount': provider_price,
                        'difference': price_diff,
                        'currency': ff_price['currency']
                    }
                    logger.info(f"  ✓ FQ{ff_price.get('fq_index')} {gds_passenger_type}: "
                                f"GDS价格={ff_amount}, 传入价格={provider_price} "
                                f"(乘客类型={matched_item.passenger_type}), 差额={price_diff}")

                    # 校验价格是否一致（允许0.01的浮点误差）
                    # if provider_price is not None and ff_amount - provider_price > 0.01:
                    #     logger.error(f"【GDS全自动查/删价格--{gds_type}-{pnr}】✗ 价格不一致！"
                    #                  f"FQ{ff_price.get('fq_index')} {gds_passenger_type}: "
                    #                  f"GDS价格={ff_amount} ≠ 传入价格={provider_price}, 差额={price_diff}。GDS价格高于原始价格则不去操作。")
                    #     raise Exception(
                    #         f"传入价格与查询价格不一致！FQ{ff_price.get('fq_index')} {gds_passenger_type}:GDS查询价格={ff_amount} ≠ 传入价格={provider_price}")
                else:
                    logger.warning(f"  ⚠ FQ{ff_price.get('fq_index')} {gds_passenger_type}: "
                                   f"GDS中有此类型({ff_amount})，但传入列表中未找到匹配的pq_type")
                    price_match_result[gds_passenger_type] = {
                        'fq_index': ff_price.get('fq_index'),
                        'ff_amount': ff_amount,
                        'provider_passenger_type': None,
                        'provider_pq_type': None,
                        'provider_amount': None,
                        'difference': None,
                        'currency': ff_price['currency']
                    }

            # 检查是否有传入的类型在GDS中未找到
            for item in passenger_type_list:
                if item.pq_type not in price_match_result:
                    logger.warning(f"  ⚠ {item.passenger_type} ({item.pq_type}): "
                                   f"传入列表中有此类型，但GDS中未找到")
        else:
            logger.warning(f"【GDS全自动查/删价格--{gds_type}-{pnr}】没有解析到价格数据")
            raise Exception("没有解析到价格数据！请检查GDS是否正常！")

        ##4、查询当前舱位的最低价格并逐一比较
        logger.info(f"【GDS全自动查/删价格--{gds_type}-{pnr}】5、开始逐个执行FQ指令并比较价格")

        # 建立 pq_type -> FQ指令 的映射
        pq_type_to_fq_command = {}
        for ff_price_info in price_list:
            gds_passenger_type = ff_price_info['passenger_type']
            fq_command = ff_price_info.get('fq_command')
            ff_price_amount = ff_price_info.get('amount')  # 从*FF解析结果中获取价格
            if fq_command:
                pq_type_to_fq_command[gds_passenger_type] = {
                    'fq_index': ff_price_info['fq_index'],
                    'fq_command': fq_command,
                    'ff_price_amount': ff_price_amount  # 设置ff价格
                }

        logger.info(
            f"【GDS全自动查/删价格--{gds_type}-{pnr}】pq_type到FQ指令的映射: {list(pq_type_to_fq_command.keys())}。获取到的FQ命令：{len(price_list)}")

        # 循环所有的FQ命令，收集需要调价的信息
        adjust_price_list = []  # 存储需要调价的乘客信息

        for item in price_list:
            passenger_type = item['passenger_type']
            pg_item = pq_type_to_fq_command.get(passenger_type)

            if not pg_item:
                logger.warning(f"  ⚠ {passenger_type}: 未找到对应的FQ指令信息")
                continue

            fq_index = pg_item['fq_index']
            fq_command = pg_item['fq_command']
            ff_price_amount = pg_item["ff_price_amount"]

            # 执行FQ指令
            logger.info(f"【GDS全自动查/删价格--{gds_type}-{pnr}】5.{fq_index}、执行FQ指令：{fq_command}")
            ret_fq_json = send_web_terminal_cryptic(fq_command)
            fq_payload = ret_fq_json.get("payload", "")
            logger.warning(f"【GDS全自动查/删价格--{gds_type}-{pnr}】5.{fq_index}、执行FQ指令返回结果：\n{fq_payload}")
            time.sleep(1)

            # 解析FQ返回的价格
            fq_sequence_map = parse_fq_command_with_sequence(fq_payload)

            # 获取该序号对应的价格（通常FQG序号与FQ序号一致）
            fq_price_info = fq_sequence_map.get(fq_index)

            if not fq_price_info:
                logger.warning(f"  ⚠ FQ{fq_index}: 未解析到价格信息")
                continue

            actual_passenger_type = fq_price_info['passenger_type']
            fq_price = fq_price_info['amount']
            logger.info(f"FQ{fq_index} 对应 GDS类型={actual_passenger_type}, 价格={fq_price}")
            if fq_price <= ff_price_amount:
                logger.info(
                    f"  ✓ →{actual_passenger_type}: FQ查询最低价={fq_price} <= FF查询价格={ff_price_amount}, (可以调价)")
                # 收集需要调价的信息
                adjust_price_list.append({
                    'passenger_type': passenger_type,
                    'fq_index': fq_index,
                    'fq_command': fq_command,
                    'ff_price_amount': ff_price_amount,
                    'fq_price': fq_price,
                    'actual_passenger_type': actual_passenger_type
                })
            else:
                logger.info(
                    f"  ✗ →{actual_passenger_type}: FQ查询最低价={fq_price} > FF查询价格={ff_price_amount} (不需要调价)")

        # 如果有需要调价的数据，执行保存操作
        if adjust_price_list and len(adjust_price_list) > 0:
            logger.info(
                f"【GDS全自动查/删价格--{gds_type}-{pnr}】共 {len(adjust_price_list)} 个乘客类型可以调价，开始执行保存")

            # 执行 *FF 保存（只需执行一次）
            logger.info(f"【GDS全自动查/删价格--{gds_type}-{pnr}】6、执行保存编码：*FF")
            ret_save_json = send_web_terminal_cryptic(query_ff_cmd)
            query_ff_payload = ret_save_json.get("payload", "")
            logger.warning(f"【GDS全自动查/删价格--{gds_type}-{pnr}】6、执行保存编码返回结果：\n{query_ff_payload}")
            time.sleep(1)

            # 解析保存后的多条价格记录
            multiple_prices = parse_ff_price_data(query_ff_payload)

            logger.info(
                f"【GDS全自动查/删价格--{gds_type}-{pnr}】保存前的记录数：{len(price_list)}，保存后的价格记录数：{len(multiple_prices)}")

            ##需要存在的数量 与解析的数量相同 才去删除
            need_save_count = len(price_list) + len(adjust_price_list)
            if len(multiple_prices) == need_save_count:
                # 找出新价格和老价格的FQ序号
                # adjust_price_list 中保存的是刚刚调价的新价格对应的 fq_index
                old_from_adjust = [item['fq_index'] for item in adjust_price_list]
                all_fq_indices = [price['fq_index'] for price in multiple_prices]

                # 老价格 = 所有序号 - 新调价序号
                new_fq_indices = [idx for idx in all_fq_indices if idx not in old_from_adjust]

                old_item_list = []
                new_item_list = []
                for item in multiple_prices:
                    index = item["fq_index"]
                    if index in old_from_adjust:
                        old_item_list.append(item)
                    elif index in new_fq_indices:
                        new_item_list.append(item)
                logger.info(
                    f"【GDS全自动查/删价格--{gds_type}-{pnr}】调价前的老价格FQ序号: {old_from_adjust}, 新增的新价格FQ序号: {new_fq_indices}。老的选项数量：{len(old_item_list)}")

                # 将老的FQ序号列表转换为以.分隔的字符串格式
                old_delete_list = '.'.join(str(idx) for idx in old_from_adjust)

                delete_fx_cmd = f"FX{old_delete_list}"
                logger.info(f"【GDS全自动查/删价格--{gds_type}-{pnr}】7、删除老记录：{delete_fx_cmd}")
                ret_delete_json = send_web_terminal_cryptic(delete_fx_cmd)
                delete_payload = ret_delete_json.get("payload", "")
                logger.warning(
                    f"【GDS全自动查/删价格--{gds_type}-{pnr}】7、删除FX{old_delete_list}返回结果：\n{delete_payload}")
                if "SPECIFIED FILED FARES CANCELLED" in delete_payload:
                    logger.info(f"【GDS全自动查/删价格--{gds_type}-{pnr}】✓ 删除FX{old_delete_list}成功")
                    # 执行 *FF 保存（只需执行一次）
                    logger.info(f"【GDS全自动查/删价格--{gds_type}-{pnr}】6、执行保存编码：*FF")
                    ret_save_json = send_web_terminal_cryptic(query_ff_cmd)
                    query_ff_payload = ret_save_json.get("payload", "")
                    logger.warning(
                        f"【GDS全自动查/删价格--{gds_type}-{pnr}】6、执行保存编码返回结果：\n{query_ff_payload}")
                    time.sleep(1)
                # 遍历每个老的FQ序号
                # for old_item in old_item_list:
                #     old_index = old_item["fq_index"]
                #     old_delete_item = None
                #
                #     for item in multiple_prices:
                #         fq_cmd = item["fq_command"]
                #         if fq_cmd == old_item["fq_command"]:
                #             delete_index = item["fq_index"]
                #             old_delete_item = item
                #             logger.info(
                #                 f"【GDS全自动查/删价格--{gds_type}-{pnr}】老的序号：{old_index}，找到需要删除的序号：{delete_index}")
                #             break
                #
                #     if old_delete_item is None:
                #         logger.warning(f"【GDS全自动查/删价格--{gds_type}-{pnr}】未找到需要删除的序号：{old_index}")
                #         raise Exception("未找到需要删除的序号")
                #
                #     old_passenger_name = old_delete_item["passenger_name"]
                #     old_amount = old_delete_item["amount"]
                #     old_delete_index = old_delete_item["fq_index"]
                #
                #     should_delete = False
                #
                #     for new_item in multiple_prices:
                #         new_fq_index = new_item["fq_index"]
                #         new_passenger_name = new_item["passenger_name"]
                #         new_amount = new_item["amount"]
                #         if old_passenger_name == new_passenger_name and old_delete_index != new_fq_index:
                #             if old_amount >= new_amount:
                #                 logger.info(
                #                     f"【GDS全自动查/删价格--{gds_type}-{pnr}】乘客[{old_passenger_name}]价格比对通过: "
                #                     f"老价格({old_delete_index})={old_amount} >= 新价格({new_fq_index})={new_amount}")
                #                 should_delete = True
                #             else:
                #                 logger.warning(
                #                     f"【GDS全自动查/删价格--{gds_type}-{pnr}】乘客[{old_passenger_name}]价格比对失败: "
                #                     f"老价格({old_delete_index})={old_amount} < 新价格({new_fq_index})={new_amount}")
                #             break
                #
                #     # 如果满足删除条件，则执行删除操作
                #     if should_delete:
                #         delete_fx_cmd = f"FX{old_delete_index}"
                #         logger.info(f"【GDS全自动查/删价格--{gds_type}-{pnr}】7、删除老记录：{delete_fx_cmd}")
                #         ret_delete_json = send_web_terminal_cryptic(delete_fx_cmd)
                #         delete_payload = ret_delete_json.get("payload", "")
                #         logger.warning(
                #             f"【GDS全自动查/删价格--{gds_type}-{pnr}】7、删除FQ{old_delete_index}返回结果：\n{delete_payload}")
                #
                #         if "SPECIFIED FILED FARES CANCELLED" in delete_payload:
                #             logger.info(f"【GDS全自动查/删价格--{gds_type}-{pnr}】✓ 删除FQ{old_delete_index}成功")
                #             ##删除成功后需要重新查询ff
                #             # 执行 *FF 保存（只需执行一次）
                #             logger.info(f"【GDS全自动查/删价格--{gds_type}-{pnr}】6、执行保存编码：*FF")
                #             ret_save_json = send_web_terminal_cryptic(query_ff_cmd)
                #             query_ff_payload = ret_save_json.get("payload", "")
                #             logger.warning(
                #                 f"【GDS全自动查/删价格--{gds_type}-{pnr}】6、执行保存编码返回结果：\n{query_ff_payload}")
                #             time.sleep(1)
                #             # 解析保存后的多条价格记录
                #             multiple_prices = parse_ff_price_data(query_ff_payload)
                #         else:
                #             logger.error(f"【GDS全自动查/删价格--{gds_type}-{pnr}】✗ 删除FQ{old_delete_index}失败")
                #             raise Exception(f"删除FQ{old_delete_index}失败！")
                #         time.sleep(1)

                # else:
                #     logger.warning(
                #         f"【GDS全自动查/删价格--{gds_type}-{pnr}】乘客[{old_passenger_name}]不满足删除条件")
                #     raise Exception("乘客不满足删除条件")

                save_sign_cmd = f"R.HZC *"
                logger.info(f"【GDS全自动查/删价格--{gds_type}-{pnr}】8、执行签名编码：{save_sign_cmd}")
                ret_save_sign_json = send_web_terminal_cryptic(save_sign_cmd)
                save_sign_payload = ret_save_sign_json.get("payload", "")
                logger.warning(f"【GDS全自动查/删价格--{gds_type}-{pnr}】8、执行签名编码返回结果：\n{save_sign_payload}")
                time.sleep(1)

                save_er_cmd = f"ER"
                logger.info(f"【GDS全自动查/删价格--{gds_type}-{pnr}】9、执行ER封口指令")
                ret_save_er_json = send_web_terminal_cryptic(save_er_cmd)
                save_er_payload = ret_save_er_json.get("payload", "")
                logger.warning(f"【GDS全自动查/删价格--{gds_type}-{pnr}】9、执行ER封口指令返回结果：\n{save_er_payload}")
                time.sleep(1)
                return True

            else:
                logger.warning(
                    f"【GDS全自动查/删价格--{gds_type}-{pnr}】⚠ 保存后记录数减少，可能存在异常。需要出现的数据量：{need_save_count},实际解析的数据量：{len(multiple_prices)}")
                raise Exception(
                    f"操作失败，保存后记录数异常！需要出现的数据量：{need_save_count},实际解析的数据量：{len(multiple_prices)}")
        else:
            logger.info(f"【GDS全自动查/删价格--{gds_type}-{pnr}】✗ 没有乘客类型需要调价")
            raise Exception("操作失败，没有乘客类型需要调价！")


def gds_get_new_ticket_service(gds_type: str, pnr: str, pcc: str, old_ticket_list):
    logger.info(f"【GDS获取新票号--{gds_type}-{pnr}】开始执行指令！")
    ret_data_list = []
    if gds_type == "S":
        gds = "1S"
        # 从 Redis 获取 token
        token_json = get_1S_token_from_redis()

        if not token_json:
            logger.error("【发送指令】Redis 中未找到有效的 session token")
            return ""

        ##1、刷新指令
        flush_cmd = "I"
        logger.info(f"【GDS获取新票号-{gds_type}-{pnr}】1、执行刷新指令：{flush_cmd}")
        ret_flush_data = send_gds_s_cmd(token_json, flush_cmd)
        logger.warning(f"【GDS获取新票号-{gds_type}-{pnr}】1、执行刷新指令返回结果：\n{ret_flush_data}")
        # ###切换配置
        switch_config_cmd = f"AAA{pcc}"
        logger.info(f"【GDS获取新票号-{gds_type}-{pnr}】2、执行切换配置指令：{switch_config_cmd}")
        ret_switch_config = send_gds_s_cmd(token_json, switch_config_cmd)
        logger.warning(f"【GDS获取新票号-{gds_type}-{pnr}】2、执行切换配置指令返回结果：\n{ret_switch_config}")

        ## 打开PNR
        ret_pnr_data = send_gds_s_cmd(token_json, f"*{pnr}")
        logger.warning(f"【GDS GDS获取新票号】3、打开PNR返回结果：\n{ret_pnr_data}")
        ret_pnr_info = {"cmd": f"*{pnr}", "payload": ret_pnr_data}
        ret_data_list.append(ret_pnr_info)
        ## 执行T获取票号信息
        ret_t_data = send_gds_s_cmd(token_json, "*T")
        logger.warning(f"【GDS获取新票号-{gds_type}-{pnr}】4、执行T获取票号信息返回结果：\n{ret_t_data}")
        ret_t_info = {"cmd": f"*T", "payload": ret_t_data}
        ret_data_list.append(ret_t_info)

        ticket_pattern = r'TE\s+(\d{13})'
        ticket_matches = re.findall(ticket_pattern, ret_t_data)

        if ticket_matches:
            new_ticket_list = [t for t in ticket_matches if t not in old_ticket_list]

            if not new_ticket_list:
                logger.warning(f"【GDS获取新票号-{gds_type}-{pnr}】未找到新票号（所有票号均在老票号列表中）")
                return ""

            logger.info(
                f"【GDS获取新票号-{gds_type}-{pnr}】提取到票号集合：{ticket_matches}, 排除老票号后：{new_ticket_list}")

            for new_ticket in new_ticket_list:
                new_t_cmd = f"WETR*T{new_ticket}"
                logger.warning(f"【GDS获取新票号-{gds_type}-{pnr}】5、执行:{new_t_cmd}获取新票号信息")
                ret_new_t_data = send_gds_s_cmd(token_json, new_t_cmd)
                logger.warning(
                    f"【GDS获取新票号-{gds_type}-{pnr}】5、执行:{new_t_cmd}获取新票号信息返回结果：\n{ret_new_t_data}")
        ret_new_t_info = {"cmd": new_t_cmd, "payload": ret_new_t_data}
        ret_data_list.append(ret_new_t_info)

    elif gds_type == "G":
        gds = "1G"
        # 从 Redis 获取 token（包含 headers 和 cookies）
        token_data = get_1G_token_from_redis()

        if not token_data:
            logger.error("【发送指令】Redis 中未找到有效的 1G token，请先登录")
            return False

        travelport_module.session.headers = token_data.get("headers", {})
        travelport_module.session.cookies = token_data.get("cookies", {})

        logger.info(f"【GDS获取新票号-{gds_type}-{pnr}】GDS 类型：{gds}，PCC：{pcc}。开始执行1G指令！！")
        ##1、刷新指令
        flush_cmd = "I"
        logger.info(f"【GDS获取新票号-{gds_type}-{pnr}】1、执行刷新指令：{flush_cmd}")
        ret_flush_json = send_web_terminal_cryptic(flush_cmd)
        flush_payload = ret_flush_json.get("payload", "")
        logger.warning(f"【GDS获取新票号-{gds_type}-{pnr}】1、执行刷新指令返回结果：\n{flush_payload}")
        time.sleep(1)

        ##2、切换配置
        # SEM/282Q/AG
        switch_config_cmd = f"SEM/{pcc}/AG"
        logger.info(f"【GDS获取新票号-{gds_type}-{pnr}】2、执行切换配置指令：{switch_config_cmd}")
        ret_switch_config_json = send_web_terminal_cryptic(switch_config_cmd)
        switch_config_payload = ret_switch_config_json.get("payload", "")
        logger.warning(f"【GDS获取新票号-{gds_type}-{pnr}】2、执行切换配置指令返回结果：\n{switch_config_payload}")
        time.sleep(1)

        # *PNR
        ret_info = send_fes_pnr_retrieve(pnr)
        logger.info(f"打开pnr返回:{ret_info}")

        ## *HTE 指令查看新旧票号
        hte_cmd = "*HTE"
        logger.info(f"【GDS获取新票号-{gds_type}-{pnr}】3、执行提取新旧票号指令：{hte_cmd}")
        ret_hte_cmd_json = send_web_terminal_cryptic(hte_cmd)
        logger.warning(f"【GDS获取新票号-{gds_type}-{pnr}】3、执行提取新旧票号指令返回结果：\n{ret_hte_cmd_json}")
        ##
        ret_hte_payload = ret_hte_cmd_json.get("payload", "")
        ret_hte_info = {"cmd": hte_cmd, "payload": ret_hte_payload}
        ret_data_list.append(ret_hte_info)

        hte_ticket_pattern = r">\*TE\d{3}[^0-9]*(\d{13})"
        hte_ticket_matches = re.findall(hte_ticket_pattern, ret_hte_payload)

        if hte_ticket_matches:
            new_ticket_list = [t for t in hte_ticket_matches if t not in old_ticket_list]

            if not new_ticket_list:
                logger.warning(f"【GDS获取新票号-{gds_type}-{pnr}】未找到新票号（所有票号均在老票号列表中）")
                return ""

            logger.info(
                f"【GDS获取新票号-{gds_type}-{pnr}】提取到票号集合：{hte_ticket_matches}, 排除老票号后：{new_ticket_list}")

            for new_ticket in new_ticket_list:
                te_cmd = f"*TE/{new_ticket}"
                logger.info(f"【GDS获取新票号-{gds_type}-{pnr}】4、执行提新票号信息指令：{te_cmd}")
                ret_te_cmd_json = send_web_terminal_cryptic(te_cmd)
                logger.warning(f"【GDS获取新票号-{gds_type}-{pnr}】4、执行提新票号信息指令返回结果：\n{ret_te_cmd_json}")
                ret_te_payload = ret_te_cmd_json.get("payload", "")
                ret_te_info = {"cmd": te_cmd, "payload": ret_te_payload}
                ret_data_list.append(ret_te_info)
        else:
            logger.warning(f"【GDS获取新票号-{gds_type}-{pnr}】未从HTE返回结果中提取到任何票号，payload：{ret_hte_payload}")


    elif gds_type == "A":
        authorization_token = get_1A_token_from_redis()
        if not authorization_token:
            logger.error("【发送指令】Redis 中未找到有效的 1A token，登录失败！！")
            raise Exception("【GDS 全自动提交退票】登录失败！！！！")

        amadeus = AmadeusHandler()
        rt_pnr_cmd = f"RT{pnr}"
        logger.info(f"GDS获取新票号-{gds_type}-{pnr}1、使用PCC:{pcc},执行RT编码命令：{rt_pnr_cmd}")
        ret_rt_pnr_data = amadeus.inputCommand(pcc, rt_pnr_cmd)
        logger.warning(
            f"GDS获取新票号-{gds_type}-{pnr}1、使用PCC:{pcc},执行RT编码命令返回结果：\n{ret_rt_pnr_data}")
        time.sleep(1)
        ret_te_info = {"cmd": rt_pnr_cmd, "payload": ret_rt_pnr_data}
        ret_data_list.append(ret_te_info)

        rttn_cmd = "RTTN"
        logger.info(f"【GDS获取新票号-{gds_type}-{pnr}】2、使用PCC:{pcc},执行查看新旧票号命令：{rttn_cmd}")
        ret_rttn_data = amadeus.inputCommand(pcc, rttn_cmd).replace("\r", "\n")
        logger.warning(
            f"【GDS获取新票号-{gds_type}-{pnr}】2、使用PCC:{pcc},执行查看新旧票号命令返回结果：\n{ret_rttn_data}")

        rttn_ticket_pattern = r"FA\s+PAX\s+(\d{3}-\d{10})"
        rttn_ticket_matches = re.findall(rttn_ticket_pattern, ret_rttn_data)

        if rttn_ticket_matches:
            new_ticket_list = [t for t in rttn_ticket_matches if
                               t.replace('-', '') not in [old_t.replace('-', '') for old_t in old_ticket_list]]

            if not new_ticket_list:
                logger.warning(f"【GDS获取新票号-{gds_type}-{pnr}】未找到新票号（所有票号均在老票号列表中）")
                return ""

            logger.info(
                f"【GDS获取新票号-{gds_type}-{pnr}】提取到票号集合：{rttn_ticket_matches}, 排除老票号后：{new_ticket_list}")

            ret_te_info = {"cmd": rttn_cmd, "payload": ret_rttn_data}
            ret_data_list.append(ret_te_info)

            for new_ticket in new_ticket_list:
                twd_tkt_cmd = f"TWD/TKT{new_ticket}"
                logger.info(f"【GDS获取新票号-{gds_type}-{pnr}】4、使用PCC:{pcc},查看新票号数据命令：{twd_tkt_cmd}")
                ret_twd_tkt_data = amadeus.inputCommand(pcc, twd_tkt_cmd).replace("\r", "\n")
                logger.warning(
                    f"【GDS获取新票号-{gds_type}-{pnr}】4、使用PCC:{pcc},执行查看新票号数据命令返回结果：\n{ret_twd_tkt_data}")

                ret_te_info = {"cmd": twd_tkt_cmd, "payload": ret_twd_tkt_data}
                ret_data_list.append(ret_te_info)
        else:
            logger.warning(f"【GDS获取新票号-{gds_type}-{pnr}】未从结果中提取到任何票号，payload：{ret_rttn_data}")

    return ret_data_list


def gds_auto_refund_service(refund_entity: GdsAutoRefundEntity):
    gds_type = refund_entity.gds_type

    ticket_number = refund_entity.ticket_number
    pcc = refund_entity.pcc
    provider_charge = refund_entity.provider_charge
    refund_tax_total = refund_entity.refund_tax_total
    no_refund_tax_list = refund_entity.no_refund_tax_list
    ##退票类型
    refund_order_sub_type = refund_entity.refund_order_sub_type
    package_number = refund_entity.package_number
    pnr = refund_entity.pnr
    penalSum = refund_entity.penalSum
    remark_data = refund_entity.remark_data  # 备注
    receivableFromProviderWithService = refund_entity.receivableFromProviderWithService
    providerTakeBack = refund_entity.providerTakeBack
    waider_code = refund_entity.waider_code  # 豁免码
    refundFee_finesLower = float(receivableFromProviderWithService) + float(providerTakeBack)
    logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】,开始执行GDS全自动退票!!")
    if gds_type == "A":
        authorization_token = get_1A_token_from_redis()
        if not authorization_token:
            logger.error("【发送指令】Redis 中未找到有效的 1S token，登录失败！！")
            return False

        amadeus = AmadeusHandler()

        mod_ticket_number = ticket_number[0:3] + "-" + ticket_number[3:]
        twd_tkt_ticket_cmd = f"TWD/TKT{mod_ticket_number}"
        logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】1、使用PCC:{pcc},执行TWD/TKT退票指令：{twd_tkt_ticket_cmd}")
        ret_twd_tkt_ticket_data = amadeus.inputCommand(pcc, twd_tkt_ticket_cmd)
        logger.warning(
            f"【GDS全自动退票-{gds_type}-{pnr}】1、使用PCC:{pcc},执行TWD/TKT退票指令返回结果：\n{ret_twd_tkt_ticket_data}")

        # 解析航线和状态
        analysis_segments, ticket_status = amadeus.parse_twd_tkt_segments(ret_twd_tkt_ticket_data)
        request_segments = refund_entity.segments

        is_check_ok = amadeus.check_segments(analysis_segments, request_segments, ticket_status)
        if not is_check_ok:
            logger.error(f"【GDS全自动退票-{gds_type}-{pnr}】GDS 全自动检查手提行李失败！！")
            return False

        trf_ticket_cmd = f"TRF{mod_ticket_number}"
        logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】2、使用PCC:{pcc},执行TRF退票指令：{trf_ticket_cmd}")
        ret_trf_ticket_data = amadeus.inputCommand(pcc, trf_ticket_cmd)
        logger.warning(
            f"【GDS全自动退票-{gds_type}-{pnr}】2、使用PCC:{pcc},执行TRF退票指令返回结果：\n{ret_trf_ticket_data}")

        # 解析 TRF 金额并比对
        trf_amounts = amadeus.parse_trf_amounts(ret_trf_ticket_data)
        fare_paid = trf_amounts["fare_paid"]
        logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】TRF 金额解析: FARE_PAID={fare_paid}, "
                    f"FARE_USED={trf_amounts['fare_used']}, FARE_REFUND={trf_amounts['fare_refund']}, "
                    f"TAX_REFUND={trf_amounts['tax_refund']}, REFUND_TOTAL={trf_amounts['refund_total']}")

        # 比对入参与 TRF 查询结果
        if fare_paid is None or provider_charge is None:
            logger.error(f"【GDS全自动退票-{gds_type}-{pnr}】获取金额失败！！！")
            return False

        if abs(fare_paid - float(provider_charge)) > 0.01:
            logger.error(
                f"【GDS全自动退票-{gds_type}-{pnr}】FARE PAID 比对失败: "
                f"TRF查询结果={trf_amounts['fare_paid']}, 入参provider_charge={provider_charge}")
            return False

        logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】TRF 金额比对通过")

        trfu_ticket_cmd = f"TRFU/U{provider_charge}"
        logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】3、使用PCC:{pcc},执行TRFU/U退票指令：{trfu_ticket_cmd}")
        ret_trfu_ticket_data = amadeus.inputCommand(pcc, trfu_ticket_cmd)
        logger.warning(
            f"【GDS全自动退票-{gds_type}-{pnr}】3、使用PCC:{pcc},执行TRFU/U退票指令返回结果：\n{ret_trfu_ticket_data}")

        # 解析 TRFU/U 后的金额并校验
        trfu_amounts = amadeus.parse_trf_amounts(ret_trfu_ticket_data)
        logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】TRFU/U 后金额解析: FARE_PAID={trfu_amounts['fare_paid']}, "
                    f"FARE_USED={trfu_amounts['fare_used']}, FARE_REFUND={trfu_amounts['fare_refund']}, "
                    f"TAX_REFUND={trfu_amounts['tax_refund']}, REFUND_TOTAL={trfu_amounts['refund_total']}")

        # 校验使用后的 FARE REFUND 必须为 0
        if trfu_amounts["fare_refund"] is not None:
            if abs(trfu_amounts["fare_refund"] - 0.0) > 0.01:
                logger.error(
                    f"【GDS全自动退票-{gds_type}-{pnr}】TRFU/U 后 FARE REFUND 校验失败: "
                    f"期望=0.00, 实际={trfu_amounts['fare_refund']}")
                return False
            logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】TRFU/U 后 FARE REFUND 校验通过(=0.00)")
        else:
            logger.warning(f"【GDS全自动退票-{gds_type}-{pnr}】TRFU/U 后未能解析到 FARE REFUND，跳过校验")

        trf_cmd = f"TRF"
        logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】4、使用PCC:{pcc},执行TRF退票指令：{trf_cmd}")
        ret_trf_data = amadeus.inputCommand(pcc, trf_cmd)
        logger.warning(f"【GDS全自动退票-{gds_type}-{pnr}】4、使用PCC:{pcc},执行TRF退票指令返回结果：\n{ret_trf_data}")

        trft_cmd = f"TRFT"
        logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】5、使用PCC:{pcc},执行TRFT退票展开税项指令：{trft_cmd}")
        ret_trft_data = amadeus.inputCommand(pcc, trft_cmd)
        logger.warning(
            f"【GDS全自动退票-{gds_type}-{pnr}】5、使用PCC:{pcc},执行TRFT退票展开税项指令返回结果：\n{ret_trft_data}")
        ##处理不可退税项数据
        check_result = amadeus.handle_and_check_tax_data(no_refund_tax_list, pcc, refund_tax_total, ret_trft_data)
        if check_result:
            logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】不可退税项校验通过")
            ##如果存在INVALID NET则去执行一下TRFU/NF
            if "INVALID NET FARE AMOUNT" in ret_trfu_ticket_data:
                trfu_nf_cmd = f"TRFU/NF"
                logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】6、使用PCC:{pcc},执行TRFU/NF退票指令：{trfu_nf_cmd}")
                ret_trfu_nf_cmd = amadeus.inputCommand(pcc, trfu_nf_cmd)
                logger.warning(
                    f"【GDS全自动退票-{gds_type}-{pnr}】6、使用PCC:{pcc},执行TRFU/NF退票指令返回结果：\n{ret_trfu_nf_cmd}")

            # ##真正的退票
            trfp_cmd = f"TRFP"
            logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】6、使用PCC:{pcc},执行TRFP退票指令：{trfp_cmd}")
            ret_trfp_data = amadeus.inputCommand(pcc, trfp_cmd)
            logger.warning(
                f"【GDS全自动退票-{gds_type}-{pnr}】6、使用PCC:{pcc},执行TRFP退票指令返回结果：\n{ret_trfp_data}")

            # 解析 TRFP 返回结果，判断退票是否成功
            if ret_trfp_data and "OK - REFUND PROCESSED" in ret_trfp_data:
                grpc_add_refund_order_remark(package_number, ret_trfp_data)
                logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】✓ TRFP 退票成功：检测到 'OK - REFUND PROCESSED'")
                return True
            else:
                logger.error(f"【GDS全自动退票-{gds_type}-{pnr}】✗ TRFP 退票失败：未检测到 'OK - REFUND PROCESSED' 标识")
                return False
        else:
            logger.error(f"【GDS全自动退票-{gds_type}-{pnr}】不可退税项校验失败")
            return False

    elif gds_type == "S":
        gds = "1S"
        # 从 Redis 获取 token
        token_json = get_1S_token_from_redis()

        if not token_json:
            logger.error("【发送指令】Redis 中未找到有效的 session token")
            return ""

        print_config_cmd_array = refund_entity.print_config_cmd
        logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】获取到打印机的配置指令：{print_config_cmd_array}")

        ##1、刷新指令
        flush_cmd = "I"
        logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】1、执行刷新指令：{flush_cmd}")
        ret_flush_data = send_gds_s_cmd(token_json, flush_cmd)
        logger.warning(f"【GDS全自动退票-{gds_type}-{pnr}】1、执行刷新指令返回结果：\n{ret_flush_data}")
        # ###切换配置
        switch_config_cmd = f"AAA{pcc}"
        logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】2、执行切换配置指令：{switch_config_cmd}")
        ret_switch_config = send_gds_s_cmd(token_json, switch_config_cmd)
        logger.warning(f"【GDS全自动退票-{gds_type}-{pnr}】2、执行切换配置指令返回结果：\n{ret_switch_config}")
        ##3、连接打印机
        if len(print_config_cmd_array) == 0:
            logger.error(f"【GDS全自动退票-{gds_type}-{pnr}】未获取到打印机的配置指令")
            return ""

        for print_config_cmd in print_config_cmd_array:
            logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】3、执行打印机配置指令：{print_config_cmd}")
            ret_print_json = send_gds_s_cmd(token_json, print_config_cmd)
            logger.warning(f"【GDS全自动退票-{gds_type}-{pnr}】3、执行打印机配置指令返回结果：\n{ret_print_json}")
            time.sleep(1)

        if refund_order_sub_type == 'finesLower':
            ##4、退票指令 WFR 票号¥A 航司
            flight_array = refund_entity.segments
            carrier = flight_array[0].airline
            ##使用指令
            check_ticket_cmd = f"WFR{ticket_number}¥A{carrier}"
            logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】4、执行退票指令：{check_ticket_cmd}")
            check_ticket_res = send_gds_s_cmd(token_json, check_ticket_cmd)
            logger.warning(f"【GDS全自动退票-{gds_type}-{pnr}】4、执行退票指令返回结果：\n{check_ticket_res}")

            # 解析返回结果：航线行<>填R，倒数第三个<>（NEXT）填X
            check_flight_cmd = parse_check_ticket_text(check_ticket_res)
            logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】5、执行退票指令：{check_flight_cmd}")
            check_flight_res = send_gds_s_cmd(token_json, check_flight_cmd, 2)  # 2是页面输入
            logger.warning(f"【GDS全自动退票-{gds_type}-{pnr}】5、执行退票指令返回结果：\n{check_flight_res}")

            # 获取退票费
            print(11111111111111111111)





        else:
            ##4、退票指令 WFR 票号¥A 航司
            flight_array = refund_entity.segments
            carrier = flight_array[0].airline

            ##获取不可退税项
            wfrn_ticket_cmd = f"WFRN{ticket_number}¥A{carrier}"
            logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】4、执行退票指令：{wfrn_ticket_cmd}")
            ret_wfrn_ticket = send_gds_s_cmd(token_json, wfrn_ticket_cmd)
            logger.warning(f"【GDS全自动退票-{gds_type}-{pnr}】4、执行退票指令返回结果：\n{ret_wfrn_ticket}")
            # 执行解析，并校验航线。并生成命令。
            ret_send_cmd = parse_ret_wfrn_ticket(refund_order_sub_type, ret_wfrn_ticket, no_refund_tax_list,
                                                 refund_tax_total)
            if not ret_send_cmd:
                logger.error(f"【GDS全自动退票-{gds_type}-{pnr}】解析退票结果失败！请检查返回数据是否正确！！！")

            logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】5、去除不可退税项，发送确认指令：{ret_send_cmd}")
            ret_place_tpe_text = send_gds_s_cmd(token_json, ret_send_cmd, 2)
            logger.warning(
                f"【GDS全自动退票-{gds_type}-{pnr}】5、去除不可退税项，发送确认指令返回结果：\n{ret_place_tpe_text}")
            ret_send_place_tpe_cmd = parse_place_tpe_text(ret_place_tpe_text, refund_tax_total)

            logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】6、确认不可退税金额，发送确认指令：{ret_send_place_tpe_cmd}")
            ret_comparision_summary_text = send_gds_s_cmd(token_json, ret_send_place_tpe_cmd, 2)
            logger.warning(
                f"【GDS全自动退票-{gds_type}-{pnr}】6、确认不可退税金额，发送确认指令返回结果：\n{ret_comparision_summary_text}")

            ret_send_refund_cmd = parse_comparision_summary_text(ret_comparision_summary_text)
            logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】7、执行确认指令：{ret_send_refund_cmd}")
            ret_refund_text = send_gds_s_cmd(token_json, ret_send_refund_cmd, 2)
            logger.warning(f"【GDS全自动退票-{gds_type}-{pnr}】7、执行确认指令返回结果：\n{ret_refund_text}")

            if "REFUND TRANSACTION PROCESSED" in ret_refund_text:
                logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】✓ 退票成功：检测到 'OK - REFUND TRANSACTION PROCESSED'")
                grpc_add_refund_order_remark(package_number, ret_refund_text)
                return True
            else:
                logger.error(f"【GDS全自动退票-{gds_type}-{pnr}】执行确认指令返回结果异常")
                return False

    elif gds_type == "G":
        gds = "1G"
        # 从 Redis 获取 token（包含 headers 和 cookies）
        token_data = get_1G_token_from_redis()

        if not token_data:
            logger.error("【发送指令】Redis 中未找到有效的 1G token，请先登录")
            return False

        travelport_module.session.headers = token_data.get("headers", {})
        travelport_module.session.cookies = token_data.get("cookies", {})

        logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】GDS 类型：{gds}，PCC：{pcc}。开始执行1G指令！！")
        ##1、刷新指令
        flush_cmd = "I"
        logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】1、执行刷新指令：{flush_cmd}")
        ret_flush_json = send_web_terminal_cryptic(flush_cmd)
        flush_payload = ret_flush_json.get("payload", "")
        logger.warning(f"【GDS全自动退票-{gds_type}-{pnr}】1、执行刷新指令返回结果：\n{flush_payload}")
        time.sleep(1)

        ##2、切换配置
        # SEM/282Q/AG
        switch_config_cmd = f"SEM/{pcc}/AG"
        logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】2、执行切换配置指令：{switch_config_cmd}")
        ret_switch_config_json = send_web_terminal_cryptic(switch_config_cmd)
        switch_config_payload = ret_switch_config_json.get("payload", "")
        logger.warning(f"【GDS全自动退票-{gds_type}-{pnr}】2、执行切换配置指令返回结果：\n{switch_config_payload}")
        time.sleep(1)

        print_config_cmd_array = refund_entity.print_config_cmd

        ##3、连接打印机
        for print_config_cmd in print_config_cmd_array:
            logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】3、执行打印机配置指令：{print_config_cmd}")
            ret_print_json = send_web_terminal_cryptic(print_config_cmd)
            ret_print_payload = ret_print_json.get("payload", "")
            logger.warning(
                f"【GDS全自动退票-{gds_type}-{pnr}】3、执行打印机配置指令返回结果：\n{ret_print_payload}")
            time.sleep(1)

        pcc_tkt_time = refund_entity.pcc_tkt_time

        pcc_tkt_time_formatted = travelport_module.parse_pcc_tkt_time(pcc_tkt_time)

        trne_cmd = f"TRNE{ticket_number}/{pcc_tkt_time_formatted}"
        logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】4、执行退票指令：{trne_cmd}")
        ret_trne_json = send_web_terminal_cryptic(trne_cmd)
        rc_code = parse_rc_code(pnr, ret_trne_json)

        if rc_code is not None:
            logger.info(
                f"【GDS全自动退票-{gds_type}-{pnr}】执行退票指令返回了rc_code：{rc_code}。需要重新执行新的指令！！")
            trne_rc_cmd = f"TRNE{ticket_number}/{pcc_tkt_time_formatted}/RC-{rc_code}"
            logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】4、执行退票指令：{trne_rc_cmd}")
            ret_trne_json = send_web_terminal_cryptic(trne_rc_cmd)

        ##解析退票结果 refund_order_sub_type 退票类型如果是taxRefundOnly则表示仅退税，默认是中东的非自愿全退模式。如果是finesLower则表示罚金小于票面
        ret_update_cmd = travelport_module.parse_ret_trne(ret_trne_json, refund_order_sub_type, penalSum)
        logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】5、发送金额确认修改后的指令：\n{ret_update_cmd}")
        ret_tax_json = send_web_terminal_cryptic(ret_update_cmd)

        update_tax_cmd = travelport_module.parse_ret_tax(refund_order_sub_type, ret_tax_json, no_refund_tax_list)
        logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】6、发送修改后的税费指令：\n{update_tax_cmd}")
        if update_tax_cmd is None or update_tax_cmd == "":
            logger.error(
                f"【GDS全自动退票-{gds_type}-{pnr}】执行修改税费指令返回结果异常。"f"refund_order_sub_type={refund_order_sub_type}，ret_tax_json={ret_tax_json}，no_refund_tax_list={no_refund_tax_list}")
            return False
        else:
            # 税费相加
            total_tax = calculate_tax(update_tax_cmd)
            logger.info(f'计算总税费结果：{total_tax}')

        ##发送确认税费修改，返回确认退票金额数据
        ret_trne2_json = send_web_terminal_cryptic(update_tax_cmd)
        time.sleep(1)
        ##豁免码不用填
        exemption_code = None
        update_trne2_cmd = travelport_module.parse_ret_trne2(ret_trne2_json, refund_tax_total, exemption_code,
                                                             refund_order_sub_type, refundFee_finesLower)
        logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】7、发送确认退票金额的指令：\n{update_trne2_cmd}")
        # 获取总退票金额
        refund_total = getTotalRefundAmount(update_trne2_cmd)
        logger.info(f'获取总退票金额结果：{refund_total}')
        # ======================发送确认退票金额指令======================
        ret_trne3_json = send_web_terminal_cryptic(update_trne2_cmd)
        # remark_data = None
        update_trne3_cmd = travelport_module.parse_ret_trne3(ret_trne3_json, remark_data)
        logger.info(f"【GDS全自动退票-{gds_type}-{pnr}】8、发送最终的退票指令：\n{update_trne3_cmd}")
        # ======================发送最终确认退票金额指令======================
        ret_retne4_json = send_web_terminal_cryptic(update_trne3_cmd)
        time.sleep(1)
        retne4_payload = ret_retne4_json.get("payload", "")
        logger.warning(f"【GDS全自动退票-{gds_type}-{pnr}】8、处理 REMARKS 或 FOURTH SCREEN 返回结果：\n{retne4_payload}")

        # 验证是否成功：检查是否包含 AUTOMATED REFUND NOTICE ISSUED
        if retne4_payload and (
                "AUTOMATED REFUND NOTICE ISSUED" in retne4_payload or "ET REFUND COUPON SENT" in retne4_payload):
            logger.info(
                f"【GDS全自动退票-{gds_type}-{pnr}】✓ 退票成功！检测到 AUTOMATED REFUND NOTICE ISSUED.添加退票成功标记到allblue。package_number={package_number},pnr={pnr}")
            grpc_add_refund_order_remark(package_number, retne4_payload)
        else:
            logger.error(
                f"【GDS全自动检查手提行李-{gds_type}-{pnr}】⚠ 未检测到 AUTOMATED REFUND NOTICE ISSUED，退票可能未成功。package_number={package_number},pnr={pnr}")
            return False

        return {
            'refund_tax': total_tax,
            'refund_fare': refund_total
        }


# if __name__ == '__main__':
#     check_ticket_res = '''WF  WFR      EXCH DATABASE TKT - ELECTRONIC          SCREEN 10
#          YASUTA/RUMIKO MS               TKT  3507359451763
#
#  ENTER A VALID TRANSACTION CODE  X-EXCH/R-REFUND/F-FLOWN
#           FLT  BK DATE  BRDOFF      FB/TKT DES     STAT  CODE
#   1   YP  732   Q 12JUN NRTICN     QOYS2           OK    <R>
#
#
#
#
#
#
#
# BASE  JPY          16000    EQV  USD         102.00
#         18.50    YQ          15.70    SW          10.90    XT
# TTL  USD         147.10                     VALIDATING CXR YP
#  NEXT <X>             MULTIDOCS < >                    QUIT < > '''
#     ret_data = parse_check_ticket_text(check_ticket_res)
#     print(ret_data)


def init_gds_price_excel(excel_file_path):
    """
    初始化GDS价格查询Excel文件，创建表头
    
    Args:
        excel_file_path: Excel文件路径
    """
    try:
        from pathlib import Path
        # 确保目录存在
        Path(excel_file_path).parent.mkdir(parents=True, exist_ok=True)

        if not Path(excel_file_path).exists():
            # 创建新的Excel文件
            wb = Workbook()
            ws = wb.active
            ws.title = "GDS价格查询"

            # 设置表头（按照用户要求）
            headers = ["gds类型", "航司", "始发地机场码", "目的地机场码", "内部订单号", "pnr", '时序性',
                       "平台最晚出票时限", "供应商", "当日总金额",
                       "明日总金额", "币种", "利润"]
            ws.append(headers)

            # 设置表头样式
            header_font = Font(bold=True, color="FFFFFF")
            header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
            header_alignment = Alignment(horizontal="center", vertical="center")

            for cell in ws[1]:
                cell.font = header_font
                cell.fill = header_fill
                cell.alignment = header_alignment

            # 调整列宽
            ws.column_dimensions['A'].width = 15  # gds类型
            ws.column_dimensions['B'].width = 15  # 航司
            ws.column_dimensions['C'].width = 15  # 始发地机场码
            ws.column_dimensions['D'].width = 15  # 目的地机场码
            ws.column_dimensions['E'].width = 50  # 内部订单号
            ws.column_dimensions['F'].width = 15  # pnr
            ws.column_dimensions['G'].width = 15  # 时序性
            ws.column_dimensions['H'].width = 15  # 平台最晚时限
            ws.column_dimensions['I'].width = 15  # 供应商
            ws.column_dimensions['J'].width = 15  # 当日总金额
            ws.column_dimensions['K'].width = 10  # 明日总金额
            ws.column_dimensions['L'].width = 10  # 币种
            ws.column_dimensions['N'].width = 10  # 利润
            wb.save(excel_file_path)
            logger.info(f"【GDS价格查询】创建Excel文件：{excel_file_path}")
        else:
            logger.info(f"【GDS价格查询】Excel文件已存在：{excel_file_path}")
    except Exception as e:
        logger.error(f"【GDS价格查询】初始化Excel文件失败：{str(e)}")


def append_to_gds_price_excel(excel_file_path, line_11_number, gds_type, airline, dep_airport, arr_airport, yuetu_pnr,
                              pnr,
                              fxx_price_amount,
                              fxx_next_price_amount, currency, provider_alias, otaTktDeadline):
    """
    追加数据到GDS价格查询Excel文件
    
    Args:
        excel_file_path: Excel文件路径
        gds_type: GDS类型
        airline: 航司
        dep_airport: 始发地机场码
        arr_airport: 目的地机场码
        yuetu_pnr: 内部订单号
        pnr: PNR编码
        fxx_price_amount: 16号价格
        fxx_next_price_amount: 18号价格
        currency: 币种
    """
    try:
        # 如果文件不存在，先创建
        from pathlib import Path
        if not Path(excel_file_path).exists():
            init_gds_price_excel(excel_file_path)

        # 加载工作簿
        wb = load_workbook(excel_file_path)
        ws = wb.active

        # 计算利润：16号价格 - 18号价格
        profit = ""
        if fxx_price_amount != "" and fxx_next_price_amount != "":
            try:
                profit = float(fxx_price_amount) - float(fxx_next_price_amount)
                # 保留2位小数
                profit = round(profit, 2)
            except (ValueError, TypeError) as e:
                logger.warning(f"【GDS价格查询】计算利润失败：{str(e)}")
                profit = ""

        # 追加数据（按照新的列顺序）
        row_data = [gds_type, airline, dep_airport, arr_airport, yuetu_pnr, pnr, line_11_number, otaTktDeadline,
                    provider_alias, fxx_price_amount,
                    fxx_next_price_amount, currency,
                    profit]
        ws.append(row_data)

        # 获取新添加的行号
        new_row = ws.max_row

        # 如果利润为负数，将该单元格标红
        if profit != "" and profit < 0:
            # J列是利润列（第10列）
            profit_cell = ws.cell(row=new_row, column=10)
            red_font = Font(color="00FF0000", bold=True)  # openpyxl使用ARGB格式，需要8位
            profit_cell.font = red_font

        # 保存
        wb.save(excel_file_path)
        logger.info(f"【GDS价格查询】成功追加数据到Excel：PNR={pnr}, 利润={profit}")
    except Exception as e:
        logger.error(f"【GDS价格查询】追加数据到Excel失败：{str(e)}")


##查询allblue订单然后去q价格。看这个航线是不是有减税
def gds_query_allblue_order():
    ###init，读取已同步的数据
    curr_date = datetime.now().strftime("%Y-%m-%d")

    ##已经同步数据给财务系统的订单id集合。不需要再去查询详情
    allblue_order_detail_path = f'{BASE_DIR}/resource/check_order/allblue_order_detail_{curr_date}.json'
    ##已查询过的航线信息。存储的是 loc=航司_出发机场_到达机场
    allblue_loc_detail_path = f'{BASE_DIR}/resource/check_order/allblue_loc_detail_{curr_date}.json'

    # Excel文件路径
    excel_file_path = f'{BASE_DIR}/resource/check_order/gds_q_price_{curr_date}.xlsx'

    carrier = ""

    data_json_list = json_file_with_lock(allblue_order_detail_path, wait_order_lock)
    ##将data_json_list 转换为字典
    sync_qa_order_detail_map = {item.get("pnr", ""): True for item in data_json_list}

    loc_data_json_list = json_file_with_lock(allblue_loc_detail_path, loc_order_lock)
    ##将将data_json_list 转换为字典
    loc_detail_map = {item.get("loc", ""): True for item in loc_data_json_list}

    # 初始化Excel文件（如果不存在则自动创建）
    init_gds_price_excel(excel_file_path)

    token = get_allblue_token_from_redis()
    if not token:
        logger.info("【Redis 中未找到 allblue token】,尝试登录...")
        is_allblue_login = allblue_login()
        if not is_allblue_login:
            logger.error("【allblue 登录失败】,本次查询当天的废旧出新订单失败！！！！")
        token = get_allblue_token_from_redis()
    if not token:
        logger.error("【Redis 中未找到 allblue token】,登录失败！！！！")

    ##查询订单 - 支持分页循环查询，边查边处理
    page_size = 50  # 每页数量

    # 先查询第一页获取总数
    logger.info(f"【GDS 全自动查询】正在查询第 1 页...")
    query_curr_date = curr_date
    # query_curr_date = "2026-05-16"
    ret_data = allblue_query_order_by_time(token, query_curr_date, carrier, 1, page_size)

    if not ret_data:
        logger.error("【GDS 全自动查询】第 1 页查询失败")
        return

    # 获取总数并计算总页数
    total = int(ret_data.get("data", {}).get("total", 0))
    total_pages = (total + page_size - 1) // page_size  # 向上取整计算总页数

    logger.info(f"【GDS 全自动查询】总计 {total} 条订单，共 {total_pages} 页，每页 {page_size} 条")

    # 循环处理每一页
    for page_num in range(1, total_pages + 1):
        if page_num > 1:
            # 从第二页开始需要重新查询

            logger.info(f"【GDS 全自动查询】正在查询第 {page_num}/{total_pages} 页...")
            ret_data = allblue_query_order_by_time(token, query_curr_date, carrier, page_num, page_size)

            if not ret_data:
                logger.error(f"【GDS 全自动查询】第 {page_num} 页查询失败，跳过")
                continue

        current_page_list = ret_data.get("data", {}).get("viewInfo", [])

        if not current_page_list:
            logger.warning(f"【GDS 全自动查询】第 {page_num} 页无数据，跳过")
            continue

        logger.info(f"【GDS 全自动查询】第 {page_num}/{total_pages} 页，当前页{len(current_page_list)}条")
        # 计算当前页的全局起始索引
        global_index = (page_num - 1) * page_size
        # 立即处理当前页的数据
        hande_order(loc_detail_map, sync_qa_order_detail_map, total, current_page_list, excel_file_path,
                    allblue_order_detail_path, allblue_loc_detail_path, global_index)

        # 如果不是最后一页，等待1秒再继续
        if page_num < total_pages:
            time.sleep(1)


def hande_order(loc_detail_map, sync_qa_order_detail_map, total_count, list, excel_file_path, allblue_order_detail_path,
                allblue_loc_detail_path, global_index=0):
    for index, item in enumerate(list, start=1):
        # 计算全局序号
        current_index = global_index + index
        try:
            carriers = item.get("bundleTripInfo", {}).get("carriers", [])

            flight_orders = item.get("flightOrders", [])
            yuetu_pnr = flight_orders[0].get("yuetuPnr", "")
            pnr = flight_orders[0].get("pnrs", [])[0]
            provider_alias = flight_orders[0].get("providerAlias", "")

            dep_city_code = flight_orders[0].get("tripInfo", {}).get("depLoc", {}).get("cityCode", "")
            dep_air_code = flight_orders[0].get("tripInfo", {}).get("depLoc", {}).get("airportCode", "")
            arr_city_code = flight_orders[0].get("tripInfo", {}).get("arrLoc", {}).get("cityCode", "")
            carrier = flight_orders[0].get("tripInfo", {}).get("validatingCarrier", "")
            cid = item.get("flightOrderBundleInfo", {}).get("platformInfo", {}).get("cid", "")
            if cid == "ttn":
                logger.info(f"【GDS 全自动查询】第:{current_index}/{total_count}条记录，pnr={pnr}，跳过ttn站点的订单")
                continue

            ##指定菲律宾始发
            # if dep_air_code not in ("MNL", "CEB", "CRK", "DVO", "ILO", "DGT", "ZAM", "LAO", "BAG", "SFS"):
            #     continue

            loc_key = carrier + "_" + dep_city_code + "_" + arr_city_code
            is_exist = loc_detail_map.get(loc_key, False)
            if is_exist:
                logger.info(
                    f"【GDS 全自动查询】第:{current_index}/{total_count}条记录，pnr={pnr}，当前航线已查询过：{loc_key}，跳过本次查询！！！")
                continue

            # 获取当前时间的下1天，并格式化为GDS日期格式（如：16MAY26）
            # tomorrow = datetime.now() + timedelta(days=1)
            # next_date_format = tomorrow.strftime("%d%b%y").upper()
            # 指定年月日：2026年5月30日
            specified_date = datetime(2026, 6, 16)
            next_date_format = specified_date.strftime("%d%b%y").upper()

            split_provider_array = provider_alias.split("-")
            # 兼容3位和4位的供应商名称格式
            if len(split_provider_array) == 3:
                # 3位格式：供应商-PCC-GDS
                pcc_config = split_provider_array[1]
                gds_type = split_provider_array[2].upper()
            elif len(split_provider_array) == 4:
                # 4位格式：国家-供应商-PCC-GDS
                pcc_config = split_provider_array[2]
                gds_type = split_provider_array[3].upper()
            else:
                logger.error(
                    f"【GDS 全自动查询】查询第:{current_index}/{total_count}条记录，pnr={pnr}，供应商名称：{provider_alias}。供应商解析失败！！！！")
                continue

            logger.info(
                f"【GDS 全自动查询】查询第:{current_index}/{total_count}条记录，下一天日期：{next_date_format},cid:{cid},内部订单号：{yuetu_pnr}，pnr={pnr}，供应商名称：{provider_alias}"
                f"。航司：{carriers}。出发城市：{dep_city_code}，到达城市：{arr_city_code},gds_type={gds_type},pcc_config={pcc_config}")

            fxx_price_amount = ""
            fxx_next_price_amount = ""
            fxx_next_price_currency = ""
            fxx_price_currency = ""
            line_11_content = ""

            if gds_type == "A":
                gds = "1A"
                authorization_token = get_1A_token_from_redis()
                if not authorization_token:
                    logger.error("【发送指令】Redis 中未找到有效的 1S token，登录失败！！")
                    raise Exception("【GDS 全自动提交退票】登录失败！！！！")

                is_exist = sync_qa_order_detail_map.get(pnr)
                if is_exist:
                    logger.info(
                        f"【GDS 全自动查询】第:{current_index}/{total_count}条记录，pnr={pnr}，供应商名称：{provider_alias}，已处理过，跳过")
                    continue

                try:
                    amadeus = AmadeusHandler()
                    rt_pnr_cmd = f"RT{pnr}"
                    logger.info(f"GDS-Q价格-{gds_type}-{pnr}1、使用PCC:{pcc_config},执行RT编码命令：{rt_pnr_cmd}")
                    ret_rt_pnr_data = amadeus.inputCommand(pcc_config, rt_pnr_cmd)
                    logger.warning(
                        f"GDS-Q价格-{gds_type}-{pnr}1、使用PCC:{pcc_config},执行RT编码命令返回结果：\n{ret_rt_pnr_data}")
                    time.sleep(1)

                    line_11_content = parse_rt_pnr_limit_time(ret_rt_pnr_data)
                    logger.info(
                        f"【GDS-Q价格-{gds_type}-{pnr}】1、使用PCC:{pcc_config},line_11_content：\n{line_11_content}")

                    fxx_cmd = "FXX"
                    logger.info(
                        f"【GDS-Q价格-{gds_type}-{pnr}】2、使用PCC:{pcc_config},执行FXX查询行李命令：{fxx_cmd}")
                    ret_fxx_data = amadeus.inputCommand(pcc_config, fxx_cmd).replace("\r", "\n")
                    logger.warning(
                        f"【GDS-Q价格-{gds_type}-{pnr}】2、使用PCC:{pcc_config},执行FXX查询命令返回结果：\n{ret_fxx_data}")

                    # 提取当天总价数据
                    fxx_price_data = parse_fxx_total_price(ret_fxx_data)
                    if fxx_price_data:
                        logger.info(
                            f"【GDS-Q价格-{gds_type}-{pnr}】2、提取到FXX总价：{fxx_price_data['currency']} {fxx_price_data['amount']}")
                        fxx_price_currency = fxx_price_data['currency']
                        fxx_price_amount = fxx_price_data['amount']

                        fxx_next_cmd = f"FXX/R,{next_date_format}"
                        logger.info(
                            f"【GDS-Q价格-{gds_type}-{pnr}】3、使用PCC:{pcc_config},执行FXX/R查询行李命令：{fxx_next_cmd}")
                        ret_fxx_next_data = amadeus.inputCommand(pcc_config, fxx_next_cmd).replace("\r", "\n")
                        logger.warning(
                            f"【GDS-Q价格-{gds_type}-{pnr}】3、使用PCC:{pcc_config},执行FXX/R查询行李命令返回结果：\n{ret_fxx_next_data}")
                        fxx_next_price_data = parse_fxx_total_price(ret_fxx_next_data)
                        if fxx_next_price_data:
                            logger.info(
                                f"【GDS-Q价格-{gds_type}-{pnr}】2、提取到明天FXX总价：{fxx_next_price_data['currency']} {fxx_next_price_data['amount']}")
                        else:
                            logger.warning(f"【GDS-Q价格-{gds_type}-{pnr}】2、未能提取到明天FXX总价数据")

                        fxx_next_price_currency = fxx_next_price_data['currency']
                        fxx_next_price_amount = fxx_next_price_data['amount']

                    else:
                        logger.warning(f"【GDS-Q价格-{gds_type}-{pnr}】2、未能提取到FXX总价数据")

                    logger.info(
                        f"-------------------------------------------------pnr={pnr},当天的总价：{fxx_price_amount},明天的总价：{fxx_next_price_amount}，币种：{fxx_next_price_currency}")



                except Exception as e:
                    logger.error(
                        f"【GDS 全自动查询】第:{current_index}/{total_count}条记录，pnr={pnr}，查询异常：{str(e)}，跳过此条记录，继续下一条")
                    continue
            elif gds_type == "S":
                gds = "1S"
                logger.info(f"【查位以及隔天运价】GDS 类型：{gds}，PCC：{pcc_config}。开始执行1S指令！！")
                # 从 Redis 获取 token
                token_json = get_1S_token_from_redis()

                if not token_json:
                    logger.error(
                        f"【GDS 全自动查询】第:{current_index}/{total_count}条记录，pnr={pnr}，Redis 中未找到有效的 session token，跳过")
                    continue

                # print_config_cmd_array = pcc_print_config_data_info.get(gds, {}).get("print_config", {}).get(pcc_config, [])
                # logger.info(f"【GDS 全自动提交退票】获取到打印机的配置指令：{print_config_cmd_array}")

                ##1、刷新指令
                flush_cmd = "I"
                logger.info(f"【GDS 查位以及隔天运价】1、执行刷新指令：{flush_cmd}")
                ret_flush_data = send_gds_s_cmd(token_json, flush_cmd)
                logger.warning(f"【GDS 查位以及隔天运价】1、执行刷新指令返回结果：\n{ret_flush_data}")
                # ###切换配置
                switch_config_cmd = f"AAA{pcc_config}"
                logger.info(f"【GDS 查位以及隔天运价】2、执行切换配置指令：{switch_config_cmd}")
                ret_switch_config = send_gds_s_cmd(token_json, switch_config_cmd)
                logger.warning(f"【GDS 查位以及隔天运价】2、执行切换配置指令返回结果：\n{ret_switch_config}")

                logger.info(f"【GDS 全自动提交退票】3、执行打开PNR指令：*{pnr}")
                ret_pnr_data = send_gds_s_cmd(token_json, f"*{pnr}")

                ##获取当前的日期
                curr_local_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                logger.debug(f"【GDS 查位以及隔天运价】获取当前本地时间：{curr_local_time}")

                ##4、查位置
                pcc_tkt_time_formatted = travelport_module.parse_search_date_time(curr_local_time)
                city_code = dep_city_code + arr_city_code

                search_location_cmd = f"1{pcc_tkt_time_formatted}{city_code}¥{carriers[0]}"
                logger.info(f"【GDS 查位以及隔天运价】4、执行查位置命令：{search_location_cmd}")
                ret_search_location = send_gds_s_cmd(token_json, search_location_cmd)
                logger.warning(f"【GDS 查位以及隔天运价】4、执行查位置命令返回结果：\n{ret_search_location}")

                search_curr_price_cmd = f"WPA{carriers[0]}"
                logger.info(f"【GDS 查位以及隔天运价】5、执行查当天价格命令：{search_curr_price_cmd}")
                ret_search_curr_price = send_gds_s_cmd(token_json, search_curr_price_cmd)
                logger.warning(f"【GDS 查位以及隔天运价】5、执行查当天价格命令返回结果：\n{ret_search_curr_price}")

                # 解析WPA返回的总价
                wpa_price_data = parse_wpa_wpb_total_price(ret_search_curr_price)
                if wpa_price_data:
                    logger.info(
                        f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】5、提取到WPA当天的总价：{wpa_price_data['currency']} {wpa_price_data['amount']}")
                    # 如果之前没有获取到FXX价格，则使用WPA价格作为备选
                    fxx_price_currency = wpa_price_data['currency']
                    fxx_price_amount = wpa_price_data['amount']
                    logger.info(f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】使用WPA价格作为备选：{fxx_price_amount}")
                else:
                    logger.warning(f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】5、未能提取到WPA总价数据")

                logger.debug(f"【GDS 查位以及隔天运价】隔天日期格式：{next_date_format}")

                search_next_price_cmd = f"WPB{next_date_format}"
                logger.info(f"【GDS 查位以及隔天运价】6、执行查隔天价格命令：{search_next_price_cmd}")
                ret_search_next_price = send_gds_s_cmd(token_json, search_next_price_cmd)
                logger.warning(f"【GDS 查位以及隔天运价】6、执行查隔天价格命令返回结果：\n{ret_search_next_price}")

                # 解析WPB返回的总价
                wpb_price_data = parse_wpa_wpb_total_price(ret_search_next_price)
                if wpb_price_data:
                    logger.info(
                        f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】6、提取到WPB隔天的总价：{wpb_price_data['currency']} {wpb_price_data['amount']}")
                    # 如果之前没有获取到FXX价格，则使用WPB价格作为备选
                    fxx_next_price_currency = wpb_price_data['currency']
                    fxx_next_price_amount = wpb_price_data['amount']
                    logger.info(f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】使用WPB价格作为备选：{fxx_next_price_amount}")
                else:
                    logger.warning(f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】6、未能提取到WPB总价数据")
            elif gds_type == "G":
                gds = "1G"
                # 从 Redis 获取 token（包含 headers 和 cookies）
                token_data = get_1G_token_from_redis()

                if not token_data:
                    logger.error(
                        f"【GDS 全自动查询】第:{current_index}/{total_count}条记录，pnr={pnr}，Redis 中未找到有效的 1G token，请先登录，跳过")
                    continue

                travelport_module.session.headers = token_data.get("headers", {})
                travelport_module.session.cookies = token_data.get("cookies", {})

                logger.info(f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】GDS 类型：{gds}，PCC：{pcc_config}。开始执行1G指令！！")
                ##1、刷新指令
                flush_cmd = "I"
                logger.info(f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】1、执行刷新指令：{flush_cmd}")
                ret_flush_json = send_web_terminal_cryptic(flush_cmd)
                flush_payload = ret_flush_json.get("payload", "")
                logger.warning(f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】1、执行刷新指令返回结果：\n{flush_payload}")
                time.sleep(1)

                ##2、切换配置
                # SEM/282Q/AG
                switch_config_cmd = f"SEM/{pcc_config}/AG"
                logger.info(f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】2、执行切换配置指令：{switch_config_cmd}")
                ret_switch_config_json = send_web_terminal_cryptic(switch_config_cmd)
                switch_config_payload = ret_switch_config_json.get("payload", "")
                logger.warning(
                    f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】2、执行切换配置指令返回结果：\n{switch_config_payload}")
                time.sleep(1)

                ##提PNR 必须要
                ret_info = send_fes_pnr_retrieve(pnr)
                # line_11_content = parse_rt_pnr_limit_time(ret_info)

                # vr_cmd = f"*VR"
                # logger.info(f"【GDS 查位以及隔天运价】查询时限性：{vr_cmd}")
                # ret_vr_json = send_web_terminal_cryptic(vr_cmd)
                # line_11_content = ret_vr_json.get("payload", "")
                # logger.info(f"【GDS 全自动提交退票】执行查询时限性返回结果：\n{line_11_content}")

                ##获取当前的日期
                # curr_local_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                # logger.debug(f"【GDS 查位以及隔天运价】获取当前本地时间：{curr_local_time}")
                # ##4、查位置
                # pcc_tkt_time_formatted = travelport_module.parse_search_date_time(curr_local_time)
                # city_code = dep_city_code + arr_city_code
                #
                # search_location_cmd = f"A{pcc_tkt_time_formatted}{city_code}/{carriers[0]}"
                # logger.info(f"【GDS 查位以及隔天运价】4、执行查位置命令：{search_location_cmd}")
                # ret_search_json = send_web_terminal_cryptic(search_location_cmd)
                # ret_search_data = ret_search_json.get("payload", "")
                # logger.info(f"【GDS 查位以及隔天运价】4、执行查位置命令返回结果：\n{ret_search_data}")

                search_curr_price_cmd = f"FQC{carriers[0]}"
                logger.info(f"【GDS 查位以及隔天运价】5、执行查当天价格命令：{search_curr_price_cmd}")
                ret_search_curr_price = send_web_terminal_cryptic(search_curr_price_cmd)
                ret_search_curr_data = ret_search_curr_price.get("payload", "")
                logger.warning(f"【GDS 查位以及隔天运价】5、执行查当天价格命令返回结果：\n{ret_search_curr_data}")

                # 解析FQC返回的总价
                fqc_price_data = parse_fqc_total_price(ret_search_curr_data)
                if fqc_price_data:
                    logger.info(
                        f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】5、提取到FQC当天的总价：{fqc_price_data['currency']} {fqc_price_data['amount']}")
                    # 如果之前没有获取到FXX价格，则使用FQC价格作为备选
                    fxx_price_currency = fqc_price_data['currency']
                    fxx_price_amount = fqc_price_data['amount']
                    logger.info(f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】使用FQC价格作为备选：{fxx_price_amount}")
                else:
                    logger.warning(f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】5、未能提取到FQC总价数据")

                search_next_price_cmd = f"FQ.T{next_date_format}"
                logger.info(f"【GDS 查位以及隔天运价】6、执行查隔天价格命令：{search_next_price_cmd}")
                ret_search_next_price = send_web_terminal_cryptic(search_next_price_cmd)
                ret_search_next_data = ret_search_next_price.get("payload", "")
                logger.warning(f"【GDS 查位以及隔天运价】6、执行查隔天价格命令返回结果：\n{ret_search_next_data}")

                # 解析FQC返回的总价
                fq_next_price_data = parse_fqc_total_price(ret_search_next_data)
                if fq_next_price_data:
                    logger.info(
                        f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】5、提取到FQ.T明天的总价：{fq_next_price_data['currency']} {fq_next_price_data['amount']}")
                    # 如果之前没有获取到FXX价格，则使用FQC价格作为备选
                    fxx_next_price_currency = fq_next_price_data['currency']
                    fxx_next_price_amount = fq_next_price_data['amount']
                    logger.info(f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】使用FQC价格作为备选：{fxx_price_amount}")
            else:
                logger.error(
                    f"【GDS 全自动查询】第:{current_index}/{total_count}条记录，pnr={pnr}，供应商名称：{provider_alias}，GDS类型：{gds_type}，GDS类型错误！！！！")
                continue

            if fxx_price_amount != "":
                should_write_excel = False
                if fxx_price_amount != "":
                    try:
                        if fxx_next_price_amount != "":
                            if float(fxx_next_price_amount) < float(fxx_price_amount):
                                should_write_excel = True
                                logger.info(
                                    f"【GDS 全自动查询】第:{current_index}/{total_count}条记录，pnr={pnr}，明天价格({fxx_next_price_amount})今日价格({fxx_price_amount})，写入Excel")
                            else:
                                logger.info(
                                    f"【GDS 全自动查询】第:{current_index}/{total_count}条记录，pnr={pnr}，明天价格({fxx_next_price_amount})不低于今日价格({fxx_price_amount})，不写入Excel")
                        else:
                            should_write_excel = True
                            logger.info(
                                f"【GDS 全自动查询】第:{current_index}/{total_count}条记录，pnr={pnr}，无明天价格，写入Excel")

                    except (ValueError, TypeError) as e:
                        logger.warning(
                            f"【GDS 全自动查询】第:{current_index}/{total_count}条记录，pnr={pnr}，价格比较失败：{str(e)}")

                if should_write_excel:
                    append_to_gds_price_excel(excel_file_path, line_11_content, gds_type,
                                              carriers[0] if carriers else "", dep_city_code,
                                              arr_city_code, yuetu_pnr, pnr, fxx_price_amount,
                                              fxx_next_price_amount,
                                              fxx_price_currency, provider_alias, "")

                # 不管低于或者高于都去写入到json文件中
                content_dict = {"pnr": pnr}
                update_json_file_with_lock(allblue_order_detail_path, wait_order_lock, content_dict)

                # 同时写入航线信息到 allblue_loc_detail_path
                loc_content_dict = {"loc": loc_key}
                update_json_file_with_lock(allblue_loc_detail_path, loc_order_lock, loc_content_dict)

                # 同时更新内存中的map，避免当前批次中重复查询相同航线
                loc_detail_map[loc_key] = True

                logger.info(
                    f"【GDS 全自动查询】第:{current_index}/{total_count}条记录，pnr={pnr}，供应商名称：{provider_alias}，已查询！！！！")
            else:
                logger.error(
                    f"【GDS 全自动查询】第:{current_index}/{total_count}条记录，pnr={pnr}，供应商名称：{provider_alias}，查询失败！！！！")
                # 不管低于或者高于都去写入到json文件中
                content_dict = {"pnr": pnr}
                update_json_file_with_lock(allblue_order_detail_path, wait_order_lock, content_dict)
        except Exception as e:
            logger.error(
                f"【GDS 全自动查询】第:{current_index}/{total_count}条记录，pnr={pnr}，供应商名称：{provider_alias}，查询异常：{str(e)}")


def gds_query_allblue_wait_order():
    ###init，读取已同步的数据
    ##已经同步数据给财务系统的订单id集合。不需要再去查询详情

    # 获取当前日期，生成带日期的Excel文件路径
    curr_date = datetime.now().strftime("%Y-%m-%d")
    wait_order_detail_path = f'{BASE_DIR}/resource/check_order/wait_order_detail_{curr_date}.json'

    excel_file_path = f'{BASE_DIR}/resource/check_order/gds_price_query_{curr_date}.xlsx'

    data_json_list = json_file_with_lock(wait_order_detail_path, wait_order_lock)
    ##将data_json_list 转换为字典
    sync_qa_order_detail_map = {item.get("pnr", ""): True for item in data_json_list}

    token = get_allblue_token_from_redis()
    if not token or token == "Bearer ":
        logger.info("【Redis 中未找到 allblue token】,尝试登录...")
        is_allblue_login = allblue_login()
        if not is_allblue_login:
            logger.error("【allblue 登录失败】,本次查询当天的废旧出新订单失败！！！！")
        token = get_allblue_token_from_redis()
    if not token:
        logger.error("【Redis 中未找到 allblue token】,登录失败！！！！")

    ##查询订单
    yuetu_pnr = "STTQR3"
    # yuetu_pnr = None
    ret_data = allblue_query_order_by_wait(token, curr_date, yuetu_pnr)
    total = ret_data.get("data", {}).get("total", 0)
    logger.info(f"【GDS 全自动查询】查询所有等待中的订单数量：{total}")

    # 初始化Excel文件
    init_gds_price_excel(excel_file_path)

    list = ret_data.get("data", {}).get("viewInfo", [])
    total_count = len(list)
    # all_carriers = ["HX"]
    for index, item in enumerate(list, start=1):
        carriers = item.get("bundleTripInfo", {}).get("carriers", [])
        try:

            # 检查carriers中是否至少有一个航司在all_carriers中
            # has_valid_carrier = any(carrier in all_carriers for carrier in carriers)
            # if not has_valid_carrier:
            #     logger.info(f"【GDS 全自动查询】查询第:{index}/{total_count}条记录，carriers={carriers}，没有需要的航司，过滤掉")
            #     continue

            flight_orders = item.get("flightOrders", [])
            yuetu_pnr = flight_orders[0].get("yuetuPnr", "")
            pnr = flight_orders[0].get("pnrs", [])[0]
            provider_alias = flight_orders[0].get("providerAlias", "")
            package_number = flight_orders[0].get("packageNumber", [])

            dep_city_code = flight_orders[0].get("tripInfo", {}).get("depLoc", {}).get("cityCode", "")
            arr_city_code = flight_orders[0].get("tripInfo", {}).get("arrLoc", {}).get("cityCode", "")
            logger.info(
                f"【GDS 全自动查询】查询第:{index}/{total_count}条记录，内部订单号：{yuetu_pnr}，pnr={pnr}，供应商名称：{provider_alias}。航司：{carriers}。出发城市：{dep_city_code}，到达城市：{arr_city_code}.packageNumber={package_number}")

            split_provider_array = provider_alias.split("-")
            # 兼容3位和4位的供应商名称格式
            if len(split_provider_array) == 3:
                # 3位格式：供应商-PCC-GDS
                pcc_config = split_provider_array[1]
                gds_type = split_provider_array[2].upper()
            elif len(split_provider_array) == 4:
                # 4位格式：国家-供应商-PCC-GDS
                pcc_config = split_provider_array[2]
                gds_type = split_provider_array[3].upper()
            else:
                logger.error(
                    f"【GDS 全自动查询】查询第:{index}/{total_count}条记录，pnr={pnr}，供应商名称：{provider_alias}。供应商解析失败！！！！")
                continue

            fxx_price_amount = ""
            fxx_next_price_amount = ""
            fxx_next_price_currency = ""
            line_11_content = ""

            is_exist = sync_qa_order_detail_map.get(pnr)
            if is_exist:
                logger.info(
                    f"【GDS 全自动查询】第:{index}/{total_count}条记录，pnr={pnr}，供应商名称：{provider_alias}，已处理过，跳过")
                continue

            # 查询订单详情
            ret_data = allblue_query_flight_order_detail(token, package_number)
            otaTktDeadline = ret_data.get("data", {}).get("flightOrderBundleInfo", {}).get("platformInfo", {}).get(
                "otaTktDeadline", "")
            logger.info(
                f"内部订单号：{yuetu_pnr}，pnr={pnr}，供应商名称：{provider_alias}，平台最晚出票时限：{otaTktDeadline}")

            if gds_type == "A":
                gds = "1A"
                authorization_token = get_1A_token_from_redis()
                if not authorization_token:
                    logger.error("【发送指令】Redis 中未找到有效的 1S token，登录失败！！")
                    raise Exception("【GDS 全自动提交退票】登录失败！！！！")

                try:
                    amadeus = AmadeusHandler()
                    rt_pnr_cmd = f"RT{pnr}"
                    logger.info(f"GDS-Q价格-{gds_type}-{pnr}1、使用PCC:{pcc_config},执行RT编码命令：{rt_pnr_cmd}")
                    ret_rt_pnr_data = amadeus.inputCommand(pcc_config, rt_pnr_cmd)
                    logger.warning(
                        f"GDS-Q价格-{gds_type}-{pnr}1、使用PCC:{pcc_config},执行RT编码命令返回结果：\n{ret_rt_pnr_data}")
                    time.sleep(1)

                    line_11_content = parse_rt_pnr_limit_time(ret_rt_pnr_data)
                    logger.info(
                        f"【GDS-Q价格-{gds_type}-{pnr}】1、使用PCC:{pcc_config},line_11_content：\n{line_11_content}")

                    fxx_cmd = "FXX"
                    logger.info(
                        f"【GDS-Q价格-{gds_type}-{pnr}】2、使用PCC:{pcc_config},执行FXX查询行李命令：{fxx_cmd}")
                    ret_fxx_data = amadeus.inputCommand(pcc_config, fxx_cmd).replace("\r", "\n")
                    logger.warning(
                        f"【GDS-Q价格-{gds_type}-{pnr}】2、使用PCC:{pcc_config},执行FXX查询命令返回结果：\n{ret_fxx_data}")

                    # 提取当天总价数据
                    fxx_price_data = parse_fxx_total_price(ret_fxx_data)
                    if fxx_price_data:
                        logger.info(
                            f"【GDS-Q价格-{gds_type}-{pnr}】2、提取到FXX总价：{fxx_price_data['currency']} {fxx_price_data['amount']}")
                        fxx_price_currency = fxx_price_data['currency']
                        fxx_price_amount = fxx_price_data['amount']

                        # 获取当前时间的下一天，并格式化为GDS日期格式（如：16MAY26）
                        tomorrow = datetime.now() + timedelta(days=1)
                        tomorrow_str = tomorrow.strftime("%d%b%y").upper()

                        fxx_next_cmd = f"FXX/R,{tomorrow_str}"
                        logger.info(
                            f"【GDS-Q价格-{gds_type}-{pnr}】3、使用PCC:{pcc_config},执行FXX/R查询行李命令：{fxx_next_cmd}")
                        ret_fxx_next_data = amadeus.inputCommand(pcc_config, fxx_next_cmd).replace("\r", "\n")
                        logger.warning(
                            f"【GDS-Q价格-{gds_type}-{pnr}】3、使用PCC:{pcc_config},执行FXX/R查询行李命令返回结果：\n{ret_fxx_next_data}")
                        fxx_next_price_data = parse_fxx_total_price(ret_fxx_next_data)
                        if fxx_next_price_data:
                            logger.info(
                                f"【GDS-Q价格-{gds_type}-{pnr}】2、提取到明天FXX总价：{fxx_next_price_data['currency']} {fxx_next_price_data['amount']}")
                        else:
                            logger.warning(f"【GDS-Q价格-{gds_type}-{pnr}】2、未能提取到明天FXX总价数据")

                        fxx_next_price_currency = fxx_next_price_data['currency']
                        fxx_next_price_amount = fxx_next_price_data['amount']

                    else:
                        logger.warning(f"【GDS-Q价格-{gds_type}-{pnr}】2、未能提取到FXX总价数据")

                    logger.info(
                        f"-------------------------------------------------pnr={pnr},当天的总价：{fxx_price_amount},明天的总价：{fxx_next_price_amount}，币种：{fxx_next_price_currency}")



                except Exception as e:
                    logger.error(
                        f"【GDS 全自动查询】第:{index}/{total_count}条记录，pnr={pnr}，查询异常：{str(e)}，跳过此条记录，继续下一条")
                    continue
            elif gds_type == "S":
                gds = "1S"
                logger.info(f"【查位以及隔天运价】GDS 类型：{gds}，PCC：{pcc_config}。开始执行1S指令！！")
                # 从 Redis 获取 token
                token_json = get_1S_token_from_redis()

                if not token_json:
                    logger.error(
                        f"【GDS 全自动查询】第:{index}/{total_count}条记录，pnr={pnr}，Redis 中未找到有效的 session token，跳过")
                    continue

                # print_config_cmd_array = pcc_print_config_data_info.get(gds, {}).get("print_config", {}).get(pcc_config, [])
                # logger.info(f"【GDS 全自动提交退票】获取到打印机的配置指令：{print_config_cmd_array}")

                ##1、刷新指令
                flush_cmd = "I"
                logger.info(f"【GDS 查位以及隔天运价】1、执行刷新指令：{flush_cmd}")
                ret_flush_data = send_gds_s_cmd(token_json, flush_cmd)
                logger.warning(f"【GDS 查位以及隔天运价】1、执行刷新指令返回结果：\n{ret_flush_data}")
                # ###切换配置
                switch_config_cmd = f"AAA{pcc_config}"
                logger.info(f"【GDS 查位以及隔天运价】2、执行切换配置指令：{switch_config_cmd}")
                ret_switch_config = send_gds_s_cmd(token_json, switch_config_cmd)
                logger.warning(f"【GDS 查位以及隔天运价】2、执行切换配置指令返回结果：\n{ret_switch_config}")

                logger.info(f"【GDS 全自动提交退票】3、执行打开PNR指令：*{pnr}")
                ret_pnr_data = send_gds_s_cmd(token_json, f"*{pnr}")
                line_11_content = parse_rt_pnr_limit_time(ret_pnr_data)
                logger.info(f"1S获取时限性：{line_11_content}")

                ##获取当前的日期
                curr_local_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                logger.debug(f"【GDS 查位以及隔天运价】获取当前本地时间：{curr_local_time}")

                ##4、查位置
                pcc_tkt_time_formatted = travelport_module.parse_search_date_time(curr_local_time)
                city_code = dep_city_code + arr_city_code

                search_location_cmd = f"1{pcc_tkt_time_formatted}{city_code}¥{carriers[0]}"
                logger.info(f"【GDS 查位以及隔天运价】4、执行查位置命令：{search_location_cmd}")
                ret_search_location = send_gds_s_cmd(token_json, search_location_cmd)
                # ret_trne_payload_data = ret_search_location.get("payload", "")
                logger.warning(f"【GDS 查位以及隔天运价】4、执行查位置命令返回结果：\n{ret_search_location}")

                search_curr_price_cmd = f"WPA{carriers[0]}"
                logger.info(f"【GDS 查位以及隔天运价】5、执行查当天价格命令：{search_curr_price_cmd}")
                ret_search_curr_price = send_gds_s_cmd(token_json, search_curr_price_cmd)
                logger.warning(f"【GDS 查位以及隔天运价】5、执行查当天价格命令返回结果：\n{ret_search_curr_price}")

                # 解析WPA返回的总价
                wpa_price_data = parse_wpa_wpb_total_price(ret_search_curr_price)
                if wpa_price_data:
                    logger.info(
                        f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】5、提取到WPA当天的总价：{wpa_price_data['currency']} {wpa_price_data['amount']}")
                    # 如果之前没有获取到FXX价格，则使用WPA价格作为备选
                    fxx_price_currency = wpa_price_data['currency']
                    fxx_price_amount = wpa_price_data['amount']
                    logger.info(f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】使用WPA价格作为备选：{fxx_price_amount}")
                else:
                    logger.warning(f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】5、未能提取到WPA总价数据")

                # 获取隔天日期并格式化为GDS格式（如：16MAY26）
                tomorrow = datetime.now() + timedelta(days=1)
                next_date_format = tomorrow.strftime("%d%b%y").upper()
                logger.debug(f"【GDS 查位以及隔天运价】隔天日期格式：{next_date_format}")

                search_next_price_cmd = f"WPB{next_date_format}"
                logger.info(f"【GDS 查位以及隔天运价】6、执行查隔天价格命令：{search_next_price_cmd}")
                ret_search_next_price = send_gds_s_cmd(token_json, search_next_price_cmd)
                logger.warning(f"【GDS 查位以及隔天运价】6、执行查隔天价格命令返回结果：\n{ret_search_next_price}")

                # 解析WPB返回的总价
                wpb_price_data = parse_wpa_wpb_total_price(ret_search_next_price)
                if wpb_price_data:
                    logger.info(
                        f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】6、提取到WPB隔天的总价：{wpb_price_data['currency']} {wpb_price_data['amount']}")
                    # 如果之前没有获取到FXX价格，则使用WPB价格作为备选
                    fxx_next_price_currency = wpb_price_data['currency']
                    fxx_next_price_amount = wpb_price_data['amount']
                    logger.info(f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】使用WPB价格作为备选：{fxx_next_price_amount}")
                else:
                    logger.warning(f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】6、未能提取到WPB总价数据")
            elif gds_type == "G":
                gds = "1G"
                # 从 Redis 获取 token（包含 headers 和 cookies）
                token_data = get_1G_token_from_redis()

                if not token_data:
                    logger.error("【发送指令】Redis 中未找到有效的 1G token，请先登录")
                    continue

                travelport_module.session.headers = token_data.get("headers", {})
                travelport_module.session.cookies = token_data.get("cookies", {})

                logger.info(f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】GDS 类型：{gds}，PCC：{pcc_config}。开始执行1G指令！！")
                ##1、刷新指令
                flush_cmd = "I"
                logger.info(f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】1、执行刷新指令：{flush_cmd}")
                ret_flush_json = send_web_terminal_cryptic(flush_cmd)
                flush_payload = ret_flush_json.get("payload", "")
                logger.warning(f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】1、执行刷新指令返回结果：\n{flush_payload}")
                time.sleep(1)

                ##2、切换配置
                # SEM/282Q/AG
                switch_config_cmd = f"SEM/{pcc_config}/AG"
                logger.info(f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】2、执行切换配置指令：{switch_config_cmd}")
                ret_switch_config_json = send_web_terminal_cryptic(switch_config_cmd)
                switch_config_payload = ret_switch_config_json.get("payload", "")
                logger.warning(
                    f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】2、执行切换配置指令返回结果：\n{switch_config_payload}")
                time.sleep(1)

                ret_info = send_fes_pnr_retrieve(pnr)
                # line_11_content = parse_rt_pnr_limit_time(ret_info)

                vr_cmd = f"*VR"
                logger.info(f"【GDS 查位以及隔天运价】查询时限性：{vr_cmd}")
                ret_vr_json = send_web_terminal_cryptic(vr_cmd)
                line_11_content = ret_vr_json.get("payload", "")
                logger.info(f"【GDS 全自动提交退票】执行查询时限性返回结果：\n{line_11_content}")

                ##获取当前的日期
                curr_local_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                logger.debug(f"【GDS 查位以及隔天运价】获取当前本地时间：{curr_local_time}")

                ##4、查位置
                pcc_tkt_time_formatted = travelport_module.parse_search_date_time(curr_local_time)
                city_code = dep_city_code + arr_city_code

                search_location_cmd = f"A{pcc_tkt_time_formatted}{city_code}/{carriers[0]}"
                logger.info(f"【GDS 查位以及隔天运价】4、执行查位置命令：{search_location_cmd}")
                ret_search_json = send_web_terminal_cryptic(search_location_cmd)
                ret_search_data = ret_search_json.get("payload", "")
                logger.info(f"【GDS 全自动提交退票】4、执行查位置命令返回结果：\n{ret_search_data}")

                search_curr_price_cmd = f"FQC{carriers[0]}"
                logger.info(f"【GDS 查位以及隔天运价】5、执行查当天价格命令：{search_curr_price_cmd}")
                ret_search_curr_price = send_web_terminal_cryptic(search_curr_price_cmd)
                ret_search_curr_data = ret_search_curr_price.get("payload", "")
                logger.warning(f"【GDS 查位以及隔天运价】5、执行查当天价格命令返回结果：\n{ret_search_curr_data}")

                # 解析FQC返回的总价
                fqc_price_data = parse_fqc_total_price(ret_search_curr_data)
                if fqc_price_data:
                    logger.info(
                        f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】5、提取到FQC当天的总价：{fqc_price_data['currency']} {fqc_price_data['amount']}")
                    # 如果之前没有获取到FXX价格，则使用FQC价格作为备选
                    fxx_price_currency = fqc_price_data['currency']
                    fxx_price_amount = fqc_price_data['amount']
                    logger.info(f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】使用FQC价格作为备选：{fxx_price_amount}")
                else:
                    logger.warning(f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】5、未能提取到FQC总价数据")

                tomorrow = datetime.now() + timedelta(days=1)
                next_date_format = tomorrow.strftime("%d%b%y").upper()
                search_next_price_cmd = f"FQ.T{next_date_format}"
                logger.info(f"【GDS 查位以及隔天运价】6、执行查隔天价格命令：{search_next_price_cmd}")
                ret_search_next_price = send_web_terminal_cryptic(search_next_price_cmd)
                ret_search_next_data = ret_search_next_price.get("payload", "")
                logger.warning(f"【GDS 查位以及隔天运价】6、执行查隔天价格命令返回结果：\n{ret_search_next_data}")

                # 解析FQC返回的总价
                fq_next_price_data = parse_fqc_total_price(ret_search_next_data)
                if fq_next_price_data:
                    logger.info(
                        f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】5、提取到FQ.T明天的总价：{fq_next_price_data['currency']} {fq_next_price_data['amount']}")
                    # 如果之前没有获取到FXX价格，则使用FQC价格作为备选
                    fxx_next_price_currency = fq_next_price_data['currency']
                    fxx_next_price_amount = fq_next_price_data['amount']
                    logger.info(f"【GDS 查位以及隔天运价-{gds_type}-{pnr}】使用FQC价格作为备选：{fxx_price_amount}")
            else:
                logger.error(
                    f"【GDS 全自动查询】第:{index}/{total_count}条记录，pnr={pnr}，供应商名称：{provider_alias}，GDS类型：{gds_type}，GDS类型错误！！！！")
                # continue

            if fxx_price_amount != "":
                # 将数据追加到Excel
                append_to_gds_price_excel(excel_file_path, line_11_content, gds_type, carriers[0] if carriers else "",
                                          dep_city_code,
                                          arr_city_code, yuetu_pnr, pnr, fxx_price_amount,
                                          fxx_next_price_amount,
                                          fxx_next_price_currency, provider_alias, otaTktDeadline)
                content_dict = {"pnr": pnr}
                update_json_file_with_lock(wait_order_detail_path, wait_order_lock, content_dict)
                logger.info(
                    f"【GDS 全自动查询】第:{index}/{total_count}条记录，pnr={pnr}，供应商名称：{provider_alias}，已查询！！！！")
            else:
                logger.error(
                    f"【GDS 全自动查询】第:{index}/{total_count}条记录，pnr={pnr}，供应商名称：{provider_alias}，查询失败！！！！")
                # 将数据追加到Excel
                append_to_gds_price_excel(excel_file_path, line_11_content, gds_type, carriers[0] if carriers else "",
                                          dep_city_code,
                                          arr_city_code, yuetu_pnr, pnr, fxx_price_amount,
                                          fxx_next_price_amount,
                                          fxx_next_price_currency, provider_alias, otaTktDeadline)
                content_dict = {"pnr": pnr}
                update_json_file_with_lock(wait_order_detail_path, wait_order_lock, content_dict)
        except Exception as e:
            logger.error(f"操作失败！！e={str(e)}")


def parse_rt_pnr_limit_time(ret_rt_pnr_data):
    """
    解析RT编码命令返回结果，提取ADTK或OPC行数据
    
    Args:
        ret_rt_pnr_data: RT命令返回的字符串结果
        
    Returns:
        str: ADTK或OPC行的数据内容，如果未找到则返回空字符串
    """
    if not ret_rt_pnr_data:
        return ""

    try:
        # 按行分割
        lines = ret_rt_pnr_data.split('\n')

        adtk_line = None
        opc_line = None

        # 遍历所有行，查找ADTK和OPC
        for line in lines:
            stripped_line = line.strip()
            # 不区分大小写查找ADTK
            if 'ADTK' in stripped_line.upper():
                adtk_line = stripped_line
                logger.info(f"【GDS-Q价格】成功提取ADTK行数据：{adtk_line}")
                return adtk_line
            # 不区分大小写查找OPC
            elif 'OPC' in stripped_line.upper():
                opc_line = stripped_line
                logger.info(f"【GDS-Q价格】成功提取OPC行数据：{opc_line}")
                # 继续查找，看是否有ADTK（ADTK优先级更高）
                continue

        if opc_line:
            logger.info(f"【GDS-Q价格】未找到ADTK，返回OPC行数据：{opc_line}")
            return opc_line

        for line in lines:
            stripped_line = line.strip()
            if 'STANDARD TIME' in stripped_line.upper():
                logger.info(f"【GDS-Q价格】未找到ADTK/OPC，返回STANDARD TIME行数据：{stripped_line}")
                return stripped_line

        logger.warning(f"【GDS-Q价格】未在RT返回结果中找到ADTK或OPC数据")
        return ""
    except Exception as e:
        logger.error(f"【GDS-Q价格】解析ADTK/OPC数据时出错：{str(e)}")
        return ""


def parse_fxx_total_price(ret_fxx_data):
    """
    解析FXX命令返回结果，提取总价
    优先提取FARE FAMILIES上面的总价，如果未找到则提取第一条乘客记录的价格
    
    Args:
        ret_fxx_data: FXX命令返回的字符串结果
        
    Returns:
        dict: 包含货币和金额的字典，如 {"currency": "HKD", "amount": 2954}，如果未找到则返回空字典
    """
    if not ret_fxx_data:
        return {}

    try:
        # 按行分割
        lines = ret_fxx_data.split('\n')

        # 方法1：查找FARE FAMILIES行的位置，提取其上方的总价
        fare_families_line_idx = None
        for i, line in enumerate(lines):
            stripped_line = line.strip()
            if 'FARE FAMILIES' in stripped_line:
                fare_families_line_idx = i
                break

        if fare_families_line_idx is not None:
            # 从FARE FAMILIES上面往回查找，找到第一个符合格式的货币+金额行
            # 需要跳过 "NO BAG"、"BAGGAGE" 等无关行
            for i in range(fare_families_line_idx - 1, -1, -1):
                line = lines[i]
                stripped_line = line.strip()

                # 跳过无关行（行李提示、空行等）
                if not stripped_line or 'NO BAG' in stripped_line.upper() or 'BAGGAGE' in stripped_line.upper():
                    logger.debug(f"【GDS-Q价格】跳过无关行：{stripped_line}")
                    continue

                # 匹配格式：货币代码(3-4个字母) + 多个空格 + 数字（支持小数）
                match = re.match(r'^([A-Z]{3,4})\s+([\d,]+\.?\d*)$', stripped_line)
                if match:
                    currency = match.group(1)
                    amount_str = match.group(2).replace(',', '')

                    try:
                        amount_float = float(amount_str)
                        # 如果是整数，转换为int
                        if amount_float == int(amount_float):
                            amount = int(amount_float)
                        else:
                            amount = amount_float
                        logger.info(f"【GDS-Q价格】成功提取FXX总价（FARE FAMILIES上方）：{currency} {amount}")
                        return {"currency": currency, "amount": amount}
                    except ValueError as e:
                        logger.warning(f"【GDS-Q价格】金额转换失败：{amount_str}, 错误：{str(e)}")
                        continue

        # 方法2：如果方法1失败，尝试提取第一条乘客记录的价格
        # 格式示例1（多人订单）：01 CHOW/MO PU*       ADT     1       3050    1340       4390
        # 格式示例2（单人订单）：01 QK21WJAR+* *          * P1         *      4490  *      *Y
        # 需要提取最后一列的金额
        logger.info(f"【GDS-Q价格】方法1未找到总价，尝试方法2：提取第一条乘客记录价格")

        for line in lines:
            stripped_line = line.strip()

            # 尝试匹配格式1：多人订单格式
            # 01 CHOW/MO PU*       ADT     1       3050    1340       4390
            # 01 HUANG/LI MS       ADT     1      31.00   49.10      80.10
            passenger_pattern1 = r'^\d{2}\s+.*?\s+(ADT|CHD|INF|CNN\d*|C\d{2}|JCB|JNN|JNF)\s+\d+\s+([A-Z]{3})?\s*([\d,]+\.?\d*)\s+([\d,]+\.?\d*)\s+([\d,]+\.?\d*)$'
            match1 = re.search(passenger_pattern1, stripped_line)

            # 尝试匹配格式2：单人/多人订单格式（带*分隔符）
            # 01 QK21WJAR+* *          * P1         *      4490  *      *Y
            # 01 QR21WTAR   *          * P1-4       *      3325  *      *Y
            # 01 QR31WLAR   *          * P1-3,5,7-8 *      2798  *      *Y  （支持逗号分隔的乘客范围）
            passenger_pattern2 = r'^\d{2}\s+[^*]+\*.*?\*\s*P[\d\-,]+\s*\*\s*([\d,]+\.?\d*)'
            match2 = re.search(passenger_pattern2, stripped_line)

            if match1:
                # 格式1：提取最后一列的金额（总额）
                total_amount_str = match1.group(5).replace(',', '')

                # 尝试从行中提取货币代码
                currency_match = re.search(r'FARE<([A-Z]{3})>', ret_fxx_data)
                if currency_match:
                    currency = currency_match.group(1)
                else:
                    currency = "HKD"
                    logger.warning(f"【GDS-Q价格】未找到货币代码，默认使用HKD")

                try:
                    # 支持小数金额
                    amount_float = float(total_amount_str)
                    # 如果是整数，转换为int
                    if amount_float == int(amount_float):
                        amount = int(amount_float)
                    else:
                        amount = amount_float
                    logger.info(f"【GDS-Q价格】成功提取FXX总价（第一条乘客记录-格式1）：{currency} {amount}")
                    return {"currency": currency, "amount": amount}
                except ValueError as e:
                    logger.warning(f"【GDS-Q价格】金额转换失败：{total_amount_str}, 错误：{str(e)}")
                    continue

            elif match2:
                # 格式2：提取金额
                amount_str = match2.group(1).replace(',', '')

                # 尝试从行中提取货币代码
                currency_match = re.search(r'FARE<([A-Z]{3})>', ret_fxx_data)
                if currency_match:
                    currency = currency_match.group(1)
                else:
                    currency = "HKD"
                    logger.warning(f"【GDS-Q价格】未找到货币代码，默认使用HKD")

                try:
                    amount = int(float(amount_str))
                    logger.info(f"【GDS-Q价格】成功提取FXX总价（第一条乘客记录-格式2）：{currency} {amount}")
                    return {"currency": currency, "amount": amount}
                except ValueError:
                    logger.warning(f"【GDS-Q价格】金额转换失败：{amount_str}")
                    continue

        # 方法3：如果方法2也失败，尝试提取独立的货币+金额行（在税费行之后）
        # 格式示例：
        # SGD    25.30-YR
        # SGD    16.90-CN
        # 
        # SGD   147.20
        logger.info(f"【GDS-Q价格】方法2未找到总价，尝试方法3：提取独立的货币+金额行")

        for i, line in enumerate(lines):
            stripped_line = line.strip()

            # 匹配格式：货币代码 + 空格 + 数字（可能带小数），且该行后面是空行或FARE FAMILIES
            # 例如：SGD   147.20
            independent_price_pattern = r'^([A-Z]{3})\s+([\d,]+\.?\d+)$'
            match3 = re.match(independent_price_pattern, stripped_line)

            if match3:
                # 检查这一行前面是否有税费行（如 -YR, -CN, -XT等）
                has_tax_before = False
                for j in range(max(0, i - 5), i):
                    prev_line = lines[j].strip()
                    if '-YR' in prev_line or '-CN' in prev_line or '-XT' in prev_line or '-HK' in prev_line:
                        has_tax_before = True
                        break

                # 检查这一行后面是否是空行、FARE FAMILIES、RATE USED或其他提示信息
                next_line_is_valid = False
                if i + 1 < len(lines):
                    next_line = lines[i + 1].strip()
                    # 允许后面是：空行、FARE FAMILIES、RATE USED、BAG提示、TICKET提示等
                    if (next_line == '' or
                            'FARE FAMILIES' in next_line or
                            'RATE USED' in next_line or
                            'BAG' in next_line.upper() or
                            'TICKET' in next_line.upper() or
                            'CHARGE' in next_line.upper() or
                            'PRICED WITH' in next_line.upper()):
                        next_line_is_valid = True

                if has_tax_before and next_line_is_valid:
                    currency = match3.group(1)
                    amount_str = match3.group(2).replace(',', '')

                    try:
                        amount_float = float(amount_str)
                        if amount_float == int(amount_float):
                            amount = int(amount_float)
                        else:
                            amount = amount_float
                        logger.info(f"【GDS-Q价格】成功提取FXX总价（独立行-方法3）：{currency} {amount}")
                        return {"currency": currency, "amount": amount}
                    except ValueError as e:
                        logger.warning(f"【GDS-Q价格】金额转换失败：{amount_str}, 错误：{str(e)}")
                        continue

        # 方法4：如果方法3也失败，尝试提取 "NO CHARGEABLE" 或类似提示行的上一行
        # 格式示例：
        # USD   202.15
        # NO CHARGEABLE ANCILLARY SERVICE
        logger.info(f"【GDS-Q价格】方法3未找到总价，尝试方法4：提取NO CHARGEABLE上一行")

        for i, line in enumerate(lines):
            stripped_line = line.strip()

            # 查找包含 "NO CHARGEABLE" 的行
            if 'NO CHARGEABLE' in stripped_line.upper():
                # 检查上一行是否是货币+金额格式
                if i > 0:
                    prev_line = lines[i - 1].strip()
                    price_pattern = r'^([A-Z]{3,4})\s+([\d,]+\.?\d*)$'
                    match4 = re.match(price_pattern, prev_line)

                    if match4:
                        currency = match4.group(1)
                        amount_str = match4.group(2).replace(',', '')

                        try:
                            amount_float = float(amount_str)
                            if amount_float == int(amount_float):
                                amount = int(amount_float)
                            else:
                                amount = amount_float
                            logger.info(f"【GDS-Q价格】成功提取FXX总价（NO CHARGEABLE上一行-方法4）：{currency} {amount}")
                            return {"currency": currency, "amount": amount}
                        except ValueError as e:
                            logger.warning(f"【GDS-Q价格】金额转换失败：{amount_str}, 错误：{str(e)}")
                            continue

        logger.warning(f"【GDS-Q价格】四种方法均未找到总价数据")
        return {}
    except Exception as e:
        logger.error(f"【GDS-Q价格】解析FXX总价时出错：{str(e)}")
        return {}


def parse_fqc_total_price(ret_fqc_data):
    """
    解析FQC命令返回结果，提取总价
    
    数据格式示例：
    格式1（带DESCRIPTION和SUB TOTAL）：
    >FQCMH                                                          
       PSGR                  FARE     TAXES         TOTAL PSG DES   
    FQG 1-2       MYR      430.00     195.00      1250.00 ADT       
        GUARANTEED AT TIME OF TICKETING                             
    BAGGAGE ALLOWANCE
    ADT
     MH KULBKK  25K  
    
    DESCRIPTION                BASE MYR      TAX MYR      TOTAL MYR 
    TKT FEES  - MH                                                  
     NO FEES APPLY                 0.00         0.00           0.00 
    CC FEES   - MH                                                  
     NO FEES APPLY                 0.00         0.00           0.00 
                                 ------       ------         ------ 
                                   0.00         0.00           0.00 
                                                                    
                                           SUB TOTAL         625.00 
                                           FEE TOTAL           0.00 
                                         GRAND TOTAL         625.00 
    
    格式2（GRAND TOTAL格式）：
    FQC7C                                                          
       PSGR                  FARE     TAXES         TOTAL PSG DES   
    FQP 1         KRW       12000     102100       114100 ADT       
    GRAND TOTAL INCLUDING TAXES ****     KRW       114100           
      **FEE TOTAL                                       0           
      **PRICE INCLUDING TAXES AND FEES             114100           
    
    Args:
        ret_fqc_data: FQC命令返回的字符串结果
        
    Returns:
        dict: 包含货币和金额的字典，如 {"currency": "MYR", "amount": 625.00}，如果未找到则返回空字典
    """
    if not ret_fqc_data:
        return {}

    try:
        lines = ret_fqc_data.split('\n')

        currency = None
        amount = None

        for line in lines:
            stripped_line = line.strip()

            if not currency:
                desc_match = re.search(r'DESCRIPTION.*?BASE\s+([A-Z]{3})', stripped_line)
                if desc_match:
                    currency = desc_match.group(1)
                    logger.info(f"【GDS-FQC价格】从DESCRIPTION行提取到币种：{currency}")
                    continue

                fqp_match = re.search(r'FQP\s+\d+\s+([A-Z]{3})\s+\d+', stripped_line)
                if fqp_match:
                    currency = fqp_match.group(1)
                    logger.info(f"【GDS-FQC价格】从FQP行提取到币种：{currency}")
                    continue

                grand_total_match = re.search(r'GRAND\s+TOTAL.*?([A-Z]{3})\s+([\d,]+\.?\d*)', stripped_line,
                                              re.IGNORECASE)
                if grand_total_match:
                    currency = grand_total_match.group(1)
                    amount_str = grand_total_match.group(2).replace(',', '')
                    try:
                        amount = float(amount_str)
                        if amount == int(amount):
                            amount = int(amount)
                        logger.info(f"【GDS-FQC价格】从GRAND TOTAL行提取到：{currency} {amount}")
                        return {"currency": currency, "amount": amount}
                    except ValueError:
                        continue

            price_match = re.search(r'\*\*PRICE\s+INCLUDING\s+TAXES\s+AND\s+FEES\s+([\d,]+\.?\d*)', stripped_line)
            if price_match:
                amount_str = price_match.group(1).replace(',', '')
                try:
                    amount = float(amount_str)
                    if amount == int(amount):
                        amount = int(amount)
                    logger.info(f"【GDS-FQC价格】成功提取PRICE INCLUDING TAXES AND FEES：{currency} {amount}")
                    return {"currency": currency, "amount": amount}
                except ValueError:
                    continue

            sub_total_match = re.search(r'SUB\s+TOTAL\s+([\d,]+\.?\d*)', stripped_line)
            if sub_total_match:
                amount_str = sub_total_match.group(1).replace(',', '')
                try:
                    amount = float(amount_str)
                    if amount == int(amount):
                        amount = int(amount)
                    logger.info(f"【GDS-FQC价格】成功提取SUB TOTAL：{currency} {amount}")
                    return {"currency": currency, "amount": amount}
                except ValueError:
                    continue

        if currency and amount:
            return {"currency": currency, "amount": amount}

        logger.warning(f"【GDS-FQC价格】未找到有效的价格数据行")
        return {}

    except Exception as e:
        logger.error(f"【GDS-FQC价格】解析FQC总价时出错：{str(e)}")
        return {}


def parse_wpa_wpb_total_price(ret_wpa_data):
    """
    解析1S GDS系统WPA/WPB命令返回结果，提取总价
    
    数据格式示例：
    格式1（带后缀）：
    23JUN DEPARTURE DATE-----LAST DAY TO PURCHASE 16MAY/1859
           BASE FARE      EQUIV AMT  TAXES/FEES/CHARGES    TOTAL
     1-    CAD194.00      EUR121.00     102.99XT       EUR223.99ADT
        XT     40.53YQ       8.08XG      54.38W1 
              194.00         121.00     102.99            223.99TTL
    ADT-01  ACUD0HBI LCUD0HBK
     YYC WS YTO82.00WS YYC112.00CAD194.00END
    NONREF/NOCHGS/NOPRE RSVDSEAT
    
    格式2（TOTAL行）：
    TOTAL VND   2958000
    
    Args:
        ret_wpa_data: WPA/WPB命令返回的字符串结果
        
    Returns:
        dict: 包含货币和金额的字典，如 {"currency": "EUR", "amount": 223.99}，如果未找到则返回空字典
    """
    if not ret_wpa_data:
        return {}

    try:
        lines = ret_wpa_data.split('\n')

        for line in lines:
            stripped_line = line.strip()

            price_match = re.search(r'([A-Z]{3})([\d,]+\.?\d*)(?:ADT|TTL)', stripped_line)

            if price_match:
                currency = price_match.group(1)
                amount_str = price_match.group(2).replace(',', '')
                passenger_type = "ADT/TTL"

                try:
                    amount = float(amount_str)
                    if amount == int(amount):
                        amount = int(amount)

                    logger.info(f"【GDS-WPA/WPB价格】成功提取总价：{currency} {amount} ({passenger_type})")
                    return {"currency": currency, "amount": amount}
                except ValueError as e:
                    logger.warning(f"【GDS-WPA/WPB价格】金额转换失败：{amount_str}, 错误：{str(e)}")
                    continue

            total_match = re.search(r'TOTAL\s+([A-Z]{3})\s+([\d,]+\.?\d*)', stripped_line, re.IGNORECASE)

            if total_match:
                currency = total_match.group(1)
                amount_str = total_match.group(2).replace(',', '')

                try:
                    amount = float(amount_str)
                    if amount == int(amount):
                        amount = int(amount)

                    logger.info(f"【GDS-WPA/WPB价格】成功提取总价：{currency} {amount} (TOTAL行)")
                    return {"currency": currency, "amount": amount}
                except ValueError as e:
                    logger.warning(f"【GDS-WPA/WPB价格】金额转换失败：{amount_str}, 错误：{str(e)}")
                    continue

        logger.warning(f"【GDS-WPA/WPB价格】未找到有效的价格数据行")
        return {}

    except Exception as e:
        logger.error(f"【GDS-WPA/WPB价格】解析WPA/WPB总价时出错：{str(e)}")
        return {}


def parse_rc_code(pnr, ret_trne_json):
    rc_code = None
    ret_trne_payload_data = ret_trne_json.get("payload", "")
    if "NOT OPEN FOR REFUND" in ret_trne_payload_data or "NOT AUTHORISED TO MAKE" in ret_trne_payload_data or "FUNCTION NOT ALLOWED FROM THIS LOCATION" in ret_trne_payload_data:
        logger.error(f"【GDS 全自动提交退票】退票失败，请检查配置！！！！ret_trne_payload_data={ret_trne_payload_data}")
        raise Exception("【GDS 全自动提交退票】退票失败，请检查配置！！！！")

    if "RC-NN (ROUTING CODE) REQUIRED" in ret_trne_payload_data:
        ##加拿大的票需要查询
        ret_pnr_json = send_fes_pnr_retrieve(pnr)
        logger.warning(f"【GDS 全自动提交退票】查询结果：\n{ret_pnr_json}")
        ret_text = ret_pnr_json.get("bookingFile", {}).get("bookingFileRemark", {})

        if isinstance(ret_text, dict):
            # 遍历字典查找包含 G*RC/ 的项
            for key, value in ret_text.items():
                if isinstance(value, dict):
                    text_content = value.get("text", "")
                    # 使用正则匹配 G*RC/后面的数字
                    match = re.search(r'G\*RC/(\d+)', text_content)
                    if match:
                        rc_code = match.group(1)
                        # logger.info(f"【GDS 全自动提交退票】找到 ROUTING CODE: {rc_code}, 来自索引：{key}")
                        break
        elif isinstance(ret_text, str):
            # 如果是字符串，直接匹配
            match = re.search(r'G\*RC/(\d+)', ret_text)
            if match:
                rc_code = match.group(1)

        if rc_code is None:
            logger.error(f"【GDS 全自动提交退票】查询结果：{ret_text}，未找到 ROUTING CODE，请检查配置！！！！")
            raise Exception("【GDS 全自动提交退票】，退票失败，未找到 ROUTING CODE，请检查配置！！！！")

    return rc_code


###中东退票调用
def auto_gds_refund(carrier, ticket_number, pnr, pcc_tkt_time, dead_line, package_number, pcc_config, gds_type,
                    provider_name_first, pcc_print_config_data_info, carrier_config_data_info, use_token,
                    child_order_number, flight_array):
    is_commit_success = False
    remark_data = carrier_config_data_info.get(carrier, {}).get("remark_data", [])
    ##指定航司的不可退税项目
    not_refund_tax_list = carrier_config_data_info.get(carrier, {}).get("not_refund_tax_list", [])
    exemption_code_data = carrier_config_data_info.get(carrier, {}).get("exemption_code")
    exemption_code = ""
    if exemption_code_data:
        if isinstance(exemption_code_data, str):
            # 如果是字符串类型，直接使用
            exemption_code = exemption_code_data
        elif isinstance(exemption_code_data, dict):
            # 如果是字典类型，根据 provider_name_first 获取对应的值
            exemption_code = exemption_code_data.get(provider_name_first, "")
            if exemption_code == "":
                exemption_code = exemption_code_data.get("")

    logger.info(f"【GDS 全自动提交退票】豁免码为字典类型，根据供应商 {provider_name_first} 获取到豁免码：{exemption_code}")

    ##pcc_tkt_date_range 出票日期范围 <=2026-02-28   dead_line_date_range 旅行日期范围 <=2026-04-15
    ###还有这种格式 2026-02-28<=2026-06-18
    pcc_tkt_date_range = carrier_config_data_info.get(carrier, {}).get("pcc_tkt_date_range", "")
    dead_line_date_range = carrier_config_data_info.get(carrier, {}).get("dead_line_date_range", "")

    # 校验出票日期和旅行日期是否在指定范围内
    if pcc_tkt_date_range or dead_line_date_range:
        is_valid = validate_date_range(
            pcc_tkt_time=pcc_tkt_time,
            dead_line=dead_line,
            pcc_tkt_date_range=pcc_tkt_date_range,
            dead_line_date_range=dead_line_date_range
        )

        if not is_valid:
            logger.error(
                f"【查询退票子单】开票航司：{carrier}，pnr:{pnr},票号：{ticket_number}，校验出票日期和旅行日期不在退票范围内！！")
            return is_commit_success, ticket_number

    logger.info(f"【查询退票子单】开票航司：{carrier}，pnr:{pnr},票号：{ticket_number}，开始执行自动退票！！")

    if gds_type == "G":
        gds = "1G"

        # 从 Redis 获取 token（包含 headers 和 cookies）
        token_data = get_1G_token_from_redis()

        if not token_data:
            logger.error("【发送指令】Redis 中未找到有效的 1G token，请先登录")
            return is_commit_success, ticket_number

        travelport_module.session.headers = token_data.get("headers", {})
        travelport_module.session.cookies = token_data.get("cookies", {})
        logger.info(f"【GDS 全自动提交退票】从 Redis 获取到 1G token，已设置到全局变量")
        print_config_cmd_array = pcc_print_config_data_info.get(gds, {}).get("print_config", {}).get(pcc_config, [])
        logger.info(f"【GDS 全自动提交退票】获取到打印机的配置指令：{print_config_cmd_array}")
        # if not print_config_cmd_array:
        #     logger.error(
        #         f"【GDS 全自动提交退票】，开票航司：{carrier}，票号：{ticket_number}未找到打印机的配置指令，请检查配置！！！！")
        #     return is_commit_success

        logger.info(f"【查询退票子单】GDS 类型：{gds}，PCC：{pcc_config}。开始执行1G指令！！")
        ##1、刷新指令
        flush_cmd = "I"
        logger.info(f"【GDS 全自动提交退票】1、执行刷新指令：{flush_cmd}")
        ret_flush_json = send_web_terminal_cryptic(flush_cmd)
        flush_payload = ret_flush_json.get("payload", "")
        logger.warning(f"【GDS 全自动提交退票】1、执行刷新指令返回结果：\n{flush_payload}")
        time.sleep(1)
        if flush_payload == "":
            logger.error(
                f"【GDS 全自动提交退票】1、执行刷新指令返回结果为空，大概率是token失效。则直接停止程序")
            sys.exit()

        ##2、切换配置
        # SEM/282Q/AG
        switch_config_cmd = f"SEM/{pcc_config}/AG"
        logger.info(f"【GDS 全自动提交退票】2、执行切换配置指令：{switch_config_cmd}")
        ret_switch_config_json = send_web_terminal_cryptic(switch_config_cmd)
        switch_config_payload = ret_switch_config_json.get("payload", "")
        logger.warning(f"【GDS 全自动提交退票】2、执行切换配置指令返回结果：\n{switch_config_payload}")
        time.sleep(1)

        ##3、连接打印机
        for print_config_cmd in print_config_cmd_array:
            logger.info(f"【GDS 全自动提交退票】3、执行打印机配置指令：{print_config_cmd}")
            ret_print_json = send_web_terminal_cryptic(print_config_cmd)
            ret_print_payload = ret_print_json.get("payload", "")
            logger.warning(f"【GDS 全自动提交退票】3、执行打印机配置指令返回结果：\n{ret_print_payload}")
            time.sleep(1)

        ###6、退票指令 TRNE 票号/出票日期
        ##出票日期  2026-02-07 04:28:17   需要转换成 02FEB26 这种格式
        # 解析日期并转换格式

        pcc_tkt_time_formatted = travelport_module.parse_pcc_tkt_time(pcc_tkt_time)

        trne_cmd = f"TRNE{ticket_number}/{pcc_tkt_time_formatted}"

        logger.info(f"【GDS 全自动提交退票】4、执行退票指令：{trne_cmd}")
        ret_trne_json = send_web_terminal_cryptic(trne_cmd)
        rc_code = parse_rc_code(pnr, ret_trne_json)
        if rc_code is not None:
            logger.info(f"【GDS 全自动提交退票】执行退票指令返回了rc_code：{rc_code}。需要重新执行新的指令！！")
            trne_rc_cmd = f"TRNE{ticket_number}/{pcc_tkt_time_formatted}/RC-{rc_code}"
            logger.info(f"【GDS 全自动提交退票】4、执行退票指令：{trne_rc_cmd}")
            ret_trne_json = send_web_terminal_cryptic(trne_rc_cmd)

        ##解析退票结果 refund_order_sub_type 默认是中东的非自愿全退模式
        refund_order_sub_type = "fullRefund"
        ret_update_cmd = travelport_module.parse_ret_trne(ret_trne_json, refund_order_sub_type)

        logger.info(f"【GDS 全自动提交退票】5、发送金额确认修改后的指令：\n{ret_update_cmd}")
        ret_tax_json = send_web_terminal_cryptic(ret_update_cmd)

        update_tax_cmd = travelport_module.parse_ret_tax(refund_order_sub_type, ret_tax_json, not_refund_tax_list)
        logger.info(f"【GDS 全自动提交退票】6、发送修改后的税费指令：\n{update_tax_cmd}")

        ##发送确认税费修改，返回确认退票金额数据
        ret_trne2_json = send_web_terminal_cryptic(update_tax_cmd)
        time.sleep(1)
        ##豁免码填写
        refund_tax_total = None
        update_trne2_cmd = travelport_module.parse_ret_trne2(ret_trne2_json, refund_tax_total, exemption_code)
        logger.info(f"【GDS 全自动提交退票】7、发送确认退票金额的指令：\n{update_trne2_cmd}")

        ret_trne3_json = send_web_terminal_cryptic(update_trne2_cmd)

        update_trne3_cmd = travelport_module.parse_ret_trne3(ret_trne3_json, remark_data)
        logger.info(f"【GDS 全自动提交退票】8、发送最终的退票指令：\n{update_trne3_cmd}")

        ret_retne4_json = send_web_terminal_cryptic(update_trne3_cmd)
        time.sleep(1)
        retne4_payload = ret_retne4_json.get("payload", "")
        logger.warning(f"【GDS 全自动提交退票】8、处理 REMARKS 或 FOURTH SCREEN 返回结果：\n{retne4_payload}")

        # 验证是否成功：检查是否包含 AUTOMATED REFUND NOTICE ISSUED
        if retne4_payload and (
                "AUTOMATED REFUND NOTICE ISSUED" in retne4_payload or "ET REFUND COUPON SENT" in retne4_payload):
            ##4、打开PNR
            # *PNR
            ret_info = send_fes_pnr_retrieve(pnr)
            # logger.warning(
            #     f"【GDS 全自动提交退票】3、执行打开PNR指令：*{pnr},执行结果：\n{ret_info}")

            ##5、备注内容
            # SI.航司*备注内容
            # R.签名
            # ER
            if remark_data:
                remark_one_cmd = f"SI.{carrier}*{remark_data}"
                remark_two_cmd = "R.SYSTEM"
                remark_three_cmd = "ER"
                logger.info(f"【GDS 全自动提交退票】5、执行备注指令：{remark_one_cmd.upper()}")
                ret_remark_one = send_web_terminal_cryptic(remark_one_cmd)
                logger.info(
                    f"【GDS 全自动提交退票】5、执行备注指令返回结果：\n{ret_remark_one.get('payload', '')}")
                time.sleep(1)
                logger.info(f"【GDS 全自动提交退票】5、执行备注指令：{remark_two_cmd}")
                ret_remark_two = send_web_terminal_cryptic(remark_two_cmd)
                logger.info(
                    f"【GDS 全自动提交退票】5、执行备注指令返回结果：\n{ret_remark_two.get('payload', '')}")
                time.sleep(1)
                logger.info(f"【GDS 全自动提交退票】5、执行备注指令：{remark_three_cmd}")
                ret_remark_three = send_web_terminal_cryptic(remark_three_cmd)
                time.sleep(1)

                logger.info(f"【GDS 全自动提交退票】5、执行备注指令返回结果：\n{ret_remark_three.get('payload', '')}")

            logger.info(
                f"【GDS 全自动提交退票】✓ 退票成功！检测到 AUTOMATED REFUND NOTICE ISSUED.添加退票成功标记到allblue。package_number={package_number},pnr={pnr}")
            is_commit_success = True
            grpc_add_refund_order_remark(package_number, retne4_payload)
            ##刷新客票状态
            update_refund_order_ticket_status(use_token, child_order_number)
            logger.info(f"【GDS 全自动提交退票】刷新客票状态成功！")
        else:
            logger.error(
                f"【GDS 全自动提交退票】⚠ 未检测到 AUTOMATED REFUND NOTICE ISSUED，退票可能未成功。package_number={package_number},pnr={pnr}")
        return is_commit_success, ticket_number
    elif gds_type == "S":
        gds = "1S"
        logger.info(f"【查询退票子单】GDS 类型：{gds}，PCC：{pcc_config}。开始执行1S指令！！")
        # 从 Redis 获取 token
        token_json = get_1S_token_from_redis()

        if not token_json:
            logger.error("【发送指令】Redis 中未找到有效的 session token")
            return ""

        print_config_cmd_array = pcc_print_config_data_info.get(gds, {}).get("print_config", {}).get(pcc_config, [])
        logger.info(f"【GDS 全自动提交退票】获取到打印机的配置指令：{print_config_cmd_array}")

        ##1、刷新指令
        flush_cmd = "I"
        logger.info(f"【GDS 全自动提交退票】1、执行刷新指令：{flush_cmd}")
        ret_flush_data = send_gds_s_cmd(token_json, flush_cmd)
        logger.warning(f"【GDS 全自动提交退票】1、执行刷新指令返回结果：\n{ret_flush_data}")
        # ###切换配置
        switch_config_cmd = f"AAA{pcc_config}"
        logger.info(f"【GDS 全自动提交退票】2、执行切换配置指令：{switch_config_cmd}")
        ret_switch_config = send_gds_s_cmd(token_json, switch_config_cmd)
        logger.warning(f"【GDS 全自动提交退票】2、执行切换配置指令返回结果：\n{ret_switch_config}")
        ##3、连接打印机
        if len(print_config_cmd_array) == 0:
            logger.error(f"【GDS 全自动提交退票】未获取到打印机的配置指令")
            return ""

        for print_config_cmd in print_config_cmd_array:
            logger.info(f"【GDS 全自动提交退票】3、执行打印机配置指令：{print_config_cmd}")
            ret_print_json = send_gds_s_cmd(token_json, print_config_cmd)
            logger.warning(f"【GDS 全自动提交退票】3、执行打印机配置指令返回结果：\n{ret_print_json}")
            time.sleep(1)

        ##4、退票指令 WFR 票号¥A 航司
        if remark_data:
            refund_ticket_cmd = f"WFR{ticket_number}¥A{carrier}¥ED/{remark_data}"
        else:
            refund_ticket_cmd = f"WFR{ticket_number}¥A{carrier}"

        logger.info(f"【GDS 全自动提交退票】4、执行退票指令：{refund_ticket_cmd}")
        ret_refund_ticket = send_gds_s_cmd(token_json, refund_ticket_cmd)
        logger.warning(f"【GDS 全自动提交退票】4、执行退票指令返回结果：\n{ret_refund_ticket}")
        # 执行解析，并校验航线。并生成命令。
        logger.info(f"【GDS 全自动提交退票】执行解析，并校验航线: {flight_array}。并生成命令。")
        ret_send_cmd = parse_ret_refund_ticket(ret_refund_ticket, flight_array)
        if not ret_send_cmd:
            logger.error(f"【GDS 全自动提交退票】解析退票结果失败！请检查返回数据是否正确！！！")
            return is_commit_success, ticket_number

        logger.info(f"【GDS 全自动提交退票】5、航线校验通过，发送航线确认指令：{ret_send_cmd}")
        ret_summary_text = send_gds_s_cmd(token_json, ret_send_cmd, 2)
        last_total_amount = parse_ret_summary_text(ret_summary_text)
        logger.warning(f"【GDS 全自动提交退票】5、执行航线确认指令返回数据：\n{ret_summary_text}")

        ##非自愿，直接不需要填写罚金。直接进入到 tax 税费项。
        logger.info(f"【GDS 全自动提交退票】6、非自愿，直接不需要填写罚金。直接进入到 tax 税费项。")
        go_to_tax_cmd = "WF<            ><X>< >< >&M"
        ret_tax_detail = send_gds_s_cmd(token_json, go_to_tax_cmd, 2)
        logger.warning(f"【GDS 全自动提交退票】6、执行tax 税费项返回结果：\n{ret_tax_detail}")

        ##直接输入X进入tax税项的修改页。统一流程
        logger.info(f"【GDS 全自动提交退票】7、直接输入X进入tax税项的修改页。统一流程")
        ret_update_tax_detail = send_gds_s_cmd(token_json, "WF< ><X>< >< >&M", 2)
        logger.warning(f"【GDS 全自动提交退票】7、执行tax 税费项返回结果：\n{ret_update_tax_detail}")
        # 处理税项（支持分页）
        page_num = 1
        all_tax_items = []  # 保存所有税项
        all_matched_not_refund_items = []  # 保存所有页的不可退税项

        ##处理不可退税项，会去循环处理每页的数据
        ret_update_tax_detail_text = parse_not_refund_tax(token_json, all_matched_not_refund_items,
                                                          all_tax_items,
                                                          not_refund_tax_list, page_num,
                                                          ret_update_tax_detail)

        is_check_ok = check_refund_tax(ret_update_tax_detail_text, last_total_amount, all_matched_not_refund_items)
        if not is_check_ok:
            logger.error(f"【GDS 全自动提交退票】【错误】税项校验失败！请检查返回数据是否正确！！！")
            return is_commit_success, ticket_number

        ##非自愿，直接不需要填写罚金。已经修改了税费。直接点击下一步
        commit_tax_cmd = "WF<            >< ><X>< >&M"
        logger.info(f"【GDS 全自动提交退票】8、非自愿，直接不需要填写罚金。已经修改了税费。直接点击下一步")
        ret_commit_tax_text = send_gds_s_cmd(token_json, commit_tax_cmd, 2)
        logger.warning(f"【GDS 全自动提交退票】8、执行tax 税费项返回结果：\n{ret_commit_tax_text}")
        time.sleep(1)

        last_send_cmd, remark_info = parse_commit_tax(exemption_code, ret_commit_tax_text)

        ##TODO 成功的处理
        logger.info(f"最后调用的确认退票指令：{last_send_cmd}")
        ret_last_data = send_gds_s_cmd(token_json, last_send_cmd, 2)
        ##如果返回的数据包含这个。则认为成功！！
        if ret_last_data and "CREATE REFUND ACCOUNTING LINE DATA" in ret_last_data:
            logger.info(f"【GDS 全自动提交退票】9、确认退票成功")
            ##4、打开PNR
            # *PNR
            logger.info(f"【GDS 全自动提交退票】10、执行打开PNR指令：*{pnr}")
            ret_pnr_data = send_gds_s_cmd(token_json, f"*{pnr}")
            # logger.warning(f"【GDS 全自动提交退票】10、打开PNR返回结果：\n{ret_pnr_data}")

            ##5、豁免码
            # 3OSI 航司 豁免码
            # 6SYSTEM
            # ER
            if remark_data:
                remark_one_cmd = f"3OSI {carrier} {remark_data}"
                remark_two_cmd = "6SYSTEM"
                remark_three_cmd = "ER"
                logger.info(
                    f"【GDS 全自动提交退票】5、执行备注指令：\n{remark_one_cmd}")
                ret_remark_one = send_gds_s_cmd(token_json, remark_one_cmd)
                logger.info(f"【GDS 全自动提交退票】5、返回结果：\n{ret_remark_one}")
                time.sleep(1)
                logger.info(f"【GDS 全自动提交退票】5、执行备注指令：\n{remark_two_cmd}")
                ret_remark_two = send_gds_s_cmd(token_json, remark_two_cmd)
                logger.info(f"【GDS 全自动提交退票】5、返回结果：\n{ret_remark_two}")
                time.sleep(1)
                logger.info(f"【GDS 全自动提交退票】5、执行备注指令：\n{remark_three_cmd}")
                ret_remark_three = send_gds_s_cmd(token_json, remark_three_cmd)
                logger.info(
                    f"【GDS 全自动提交退票】5、执行备注返回结果：\n{ret_remark_three}")

            logger.info(
                f"【GDS 全自动提交退票】✓ 退票成功！检测到 AUTOMATED REFUND NOTICE ISSUED.添加退票成功标记到allblue。package_number={package_number},pnr={pnr}")
            is_commit_success = True
            grpc_add_refund_order_remark(package_number, remark_info)
            ##刷新客票状态
            update_refund_order_ticket_status(use_token, child_order_number)
            logger.info(f"【GDS 全自动提交退票】刷新客票状态成功！")
        else:
            logger.error(f"【GDS 全自动提交退票】9、确认退票失败！！ret_last_data={ret_last_data}")

        return is_commit_success, ticket_number

    elif gds_type == "A":
        gds = "1A"
        authorization_token = get_1A_token_from_redis()
        if not authorization_token:
            logger.error("【发送指令】Redis 中未找到有效的 1S token，登录失败！！")
            return is_commit_success, ticket_number

        amadeus = AmadeusHandler()

        mod_ticket_number = ticket_number[0:3] + "-" + ticket_number[3:]
        trf_ticket_cmd = f"TRF{mod_ticket_number}"
        logger.info(f"【GDS 全自动退票-{gds_type}-{pnr}】2、使用PCC:{pcc_config},执行TRF退票指令：{trf_ticket_cmd}")
        ret_trf_ticket_data = amadeus.inputCommand(pcc_config, trf_ticket_cmd)
        logger.warning(
            f"【GDS 全自动退票-{gds_type}-{pnr}】2、使用PCC:{pcc_config},执行TRF退票指令返回结果：\n{ret_trf_ticket_data}")

        # 解析 REFUND TOTAL 金额
        refund_total_amount = None
        if ret_trf_ticket_data:
            # 匹配 REFUND TOTAL 后面的金额
            refund_total_pattern = r'REFUND TOTAL\s+([\d.]+)'
            match = re.search(refund_total_pattern, ret_trf_ticket_data)
            if match:
                refund_total_amount = match.group(1)
                logger.info(f"✓ 解析到 REFUND TOTAL 金额：{refund_total_amount}")
            else:
                logger.warning("✗ 未能从 TRF 返回结果中解析到 REFUND TOTAL 金额")

        trft_cmd = f"TRFT"
        logger.info(f"【GDS 全自动退票-{gds_type}-{pnr}】3、使用PCC:{pcc_config},执行展开税项码指令：{trft_cmd}")
        ret_trft_data = amadeus.inputCommand(pcc_config, trft_cmd)
        logger.warning(
            f"【GDS 全自动退票-{gds_type}-{pnr}】3、使用PCC:{pcc_config},执行展开税项码指令返回结果：\n{ret_trft_data}")

        ##处理不可退税项数据
        check_result = amadeus.handle_and_check_tax_data(not_refund_tax_list, pcc_config, refund_total_amount,
                                                         ret_trft_data)
        if check_result:
            logger.info("【GDS 全自动退票】不可退税项校验通过")
            ##如果存在INVALID NET则去执行一下TRFU/NF
            if "INVALID NET FARE AMOUNT" in ret_trf_ticket_data:
                trfu_nf_cmd = f"TRFU/NF"
                logger.info(
                    f"【GDS 全自动退票-{gds_type}-{pnr}】6、使用PCC:{pcc_config},执行TRFU/NF退票指令：{trfu_nf_cmd}")
                ret_trfu_nf_cmd = amadeus.inputCommand(pcc_config, trfu_nf_cmd)
                logger.warning(
                    f"【GDS 全自动退票-{gds_type}-{pnr}】6、使用PCC:{pcc_config},执行TRFU/NF退票指令返回结果：\n{ret_trfu_nf_cmd}")

            # ##真正的退票
            trfp_cmd = f"TRFP"
            logger.info(f"【GDS 全自动退票-{gds_type}-{pnr}】6、使用PCC:{pcc_config},执行TRFP退票指令：{trfp_cmd}")
            ret_trfp_data = amadeus.inputCommand(pcc_config, trfp_cmd)
            logger.warning(
                f"【GDS 全自动退票-{gds_type}-{pnr}】6、使用PCC:{pcc_config},执行TRFP退票指令返回结果：\n{ret_trfp_data}")

            # 解析 TRFP 返回结果，判断退票是否成功
            if ret_trfp_data and "OK - REFUND PROCESSED" in ret_trfp_data:
                grpc_add_refund_order_remark(package_number, ret_trfp_data)
                logger.info("✓ TRFP 退票成功：检测到 'OK - REFUND PROCESSED'")
                return True
            else:
                logger.error("✗ TRFP 退票失败：未检测到 'OK - REFUND PROCESSED' 标识")
                return False
        else:
            logger.error("【GDS 全自动退票】不可退税项校验失败")
    else:
        logger.error(f"【GDS 全自动提交退票】gds 类型：{gds_type}暂不支持自动化退票！！！")
        return is_commit_success, ticket_number


def validate_date_range(pcc_tkt_time, dead_line, pcc_tkt_date_range, dead_line_date_range):
    """
    校验出票日期和旅行日期是否在指定范围内

    Args:
        pcc_tkt_time: 出票时间（格式：2026-02-07 04:28:17）
        dead_line: 旅行日期（格式：2026-04-15 10:30:00）
        pcc_tkt_date_range: 出票日期范围配置（如：<=2026-02-28、<2026-02-28、2026-02-28<=2026-06-18）
        dead_line_date_range: 旅行日期范围配置（如：<=2026-04-15、<2026-04-15、2026-03-01<=2026-04-15）

    Returns:
        bool: 校验通过返回 True，失败返回 False
    """
    try:
        from datetime import datetime

        # 解析出票日期（只取日期部分）
        pcc_tkt_date_str = pcc_tkt_time.split(" ")[0] if pcc_tkt_time and " " in pcc_tkt_time else pcc_tkt_time
        pcc_tkt_date = datetime.strptime(pcc_tkt_date_str, "%Y-%m-%d") if pcc_tkt_date_str else None

        # 解析旅行日期（只取日期部分）
        dead_line_date_str = dead_line.split(" ")[0] if dead_line and " " in dead_line else dead_line
        dead_line_date = datetime.strptime(dead_line_date_str, "%Y-%m-%d") if dead_line_date_str else None

        # 校验出票日期范围
        if pcc_tkt_date_range and pcc_tkt_date:
            # 支持多种格式：<=2026-02-28、<2026-02-28、2026-02-28<=2026-06-18、2026-02-28<2026-06-18
            if pcc_tkt_date_range.startswith("<="):
                # 格式：<=2026-02-28（小于等于）
                max_date_str = pcc_tkt_date_range[2:]
                max_date = datetime.strptime(max_date_str, "%Y-%m-%d")
                if pcc_tkt_date > max_date:
                    logger.error(
                        f"【GDS 全自动提交退票】出票日期 {pcc_tkt_date_str} 超出最大限制 {max_date_str}，跳过此订单")
                    return False
            elif pcc_tkt_date_range.startswith("<"):
                # 格式：<2026-02-28（严格小于）
                max_date_str = pcc_tkt_date_range[1:]
                max_date = datetime.strptime(max_date_str, "%Y-%m-%d")
                if pcc_tkt_date >= max_date:
                    logger.error(
                        f"【GDS 全自动提交退票】出票日期 {pcc_tkt_date_str} 必须小于 {max_date_str}，跳过此订单")
                    return False
            elif "<=" in pcc_tkt_date_range:
                # 格式：2026-02-28<=2026-06-18（包含边界）
                parts = pcc_tkt_date_range.split("<=")
                min_date_str = parts[0]
                max_date_str = parts[1]
                min_date = datetime.strptime(min_date_str, "%Y-%m-%d")
                max_date = datetime.strptime(max_date_str, "%Y-%m-%d")
                if pcc_tkt_date < min_date or pcc_tkt_date > max_date:
                    logger.error(
                        f"【GDS 全自动提交退票】出票日期 {pcc_tkt_date_str} 不在范围 [{min_date_str}, {max_date_str}] 内，跳过此订单")
                    return False
            elif "<" in pcc_tkt_date_range:
                # 格式：2026-02-28<2026-06-18（不包含上界）
                parts = pcc_tkt_date_range.split("<")
                min_date_str = parts[0]
                max_date_str = parts[1]
                min_date = datetime.strptime(min_date_str, "%Y-%m-%d")
                max_date = datetime.strptime(max_date_str, "%Y-%m-%d")
                if pcc_tkt_date < min_date or pcc_tkt_date >= max_date:
                    logger.error(
                        f"【GDS 全自动提交退票】出票日期 {pcc_tkt_date_str} 必须在范围 [{min_date_str}, {max_date_str}) 内，跳过此订单")
                    return False

        # 校验旅行日期范围
        if dead_line_date_range and dead_line_date:
            # 支持多种格式：<=2026-04-15、<2026-04-15、2026-03-01<=2026-04-15、2026-03-01<2026-04-15
            if dead_line_date_range.startswith("<="):
                # 格式：<=2026-04-15（小于等于）
                max_date_str = dead_line_date_range[2:]
                max_date = datetime.strptime(max_date_str, "%Y-%m-%d")
                if dead_line_date > max_date:
                    logger.error(
                        f"【GDS 全自动提交退票】旅行日期 {dead_line_date_str} 超出最大限制 {max_date_str}，跳过此订单")
                    return False
            elif dead_line_date_range.startswith("<"):
                # 格式：<2026-04-15（严格小于）
                max_date_str = dead_line_date_range[1:]
                max_date = datetime.strptime(max_date_str, "%Y-%m-%d")
                if dead_line_date >= max_date:
                    logger.error(
                        f"【GDS 全自动提交退票】旅行日期 {dead_line_date_str} 必须小于 {max_date_str}，跳过此订单")
                    return False
            elif "<=" in dead_line_date_range:
                # 格式：2026-03-01<=2026-04-15（包含边界）
                parts = dead_line_date_range.split("<=")
                min_date_str = parts[0]
                max_date_str = parts[1]
                min_date = datetime.strptime(min_date_str, "%Y-%m-%d")
                max_date = datetime.strptime(max_date_str, "%Y-%m-%d")
                if dead_line_date < min_date or dead_line_date > max_date:
                    logger.error(
                        f"【GDS 全自动提交退票】旅行日期 {dead_line_date_str} 不在范围 [{min_date_str}, {max_date_str}] 内，跳过此订单")
                    return False
            elif "<" in dead_line_date_range:
                # 格式：2026-03-01<2026-04-15（不包含上界）
                parts = dead_line_date_range.split("<")
                min_date_str = parts[0]
                max_date_str = parts[1]
                min_date = datetime.strptime(min_date_str, "%Y-%m-%d")
                max_date = datetime.strptime(max_date_str, "%Y-%m-%d")
                if dead_line_date < min_date or dead_line_date >= max_date:
                    logger.error(
                        f"【GDS 全自动提交退票】旅行日期 {dead_line_date_str} 必须在范围 [{min_date_str}, {max_date_str}) 内，跳过此订单")
                    return False

        logger.info(
            f"【GDS 全自动提交退票】出票日期 {pcc_tkt_date_str} 和旅行日期 {dead_line_date_str} 校验通过")
        return True

    except Exception as e:
        logger.error(f"【GDS 全自动提交退票】日期范围校验失败：{e}")
        return False


def calculate_tax(ret_tax_json):
    totalTax = 0
    # 解析并处理不可退税项目
    tax_payload = ret_tax_json
    # 构建税费代码到价格的映射字典
    lines = tax_payload.split("\n")
    for line in lines:
        # 查找包含税费的行（格式如：1: ·20.40...·AE）
        # 使用正则匹配税费项：数字：·金额...·代码（点号数量可能为 3 个或更多）
        tax_pattern = r'(\d+:\s*·)([\d.]+)(\.*·)([A-Z0-9]+)'
        matches = re.findall(tax_pattern, line)
        if matches:
            for match in matches:
                tax_amount = match[1]
                totalTax += float(re.match(r'(\d+\.\d+)', tax_amount).group(1))
                # 如果税费代码在不可退税列表中，则替换金额

    return totalTax


def getTotalRefundAmount(retne2_payload):
    # exemption_code 表示豁免码
    # 提取 payload 并换行打印
    total_credit_amount = ""
    total_cash_amount = ""
    totalAmount = ''

    lines = retne2_payload.split("\n")
    for line in lines:
        # 提取 TOTAL CREDIT REFUND DUE 后面的金额
        if "TOTAL CREDIT REFUND DUE" in line:
            parts = line.split("TOTAL CREDIT REFUND DUE")
            if len(parts) > 1:
                amount_part = parts[1].strip()
                # 提取数字和点
                amounts = re.findall(r'[\d.]+', amount_part)
                if amounts:
                    total_credit_amount = amounts[0]
                    if float(total_credit_amount) > 0:
                        need_update_refund_amount = True
                        refund_amount_value = total_credit_amount
                        logger.info(
                            f"【GDS 全自动提交退票】TOTAL CREDIT REFUND DUE 金额为：{total_credit_amount}，需要更新 REFUND AMOUNT")

        # 提取 TOTAL CASH REFUND DUE 后面的金额
        elif "TOTAL CASH REFUND DUE" in line:
            parts = line.split("TOTAL CASH REFUND DUE")
            if len(parts) > 1:
                amount_part = parts[1].strip()
                # 提取数字和点
                amounts = re.findall(r'[\d.]+', amount_part)
                if amounts:
                    total_cash_amount = amounts[0]
    # 将字符串转换为浮点数进行金额比较（使用绝对值差值判断）
    cash_amount_float = float(total_cash_amount) if total_cash_amount else 0.0
    credit_amount_float = float(total_credit_amount) if total_credit_amount else 0.0  # credit_amount_float 89.7
    if cash_amount_float:
        totalAmount = cash_amount_float
    if credit_amount_float:
        totalAmount = credit_amount_float

    return totalAmount
