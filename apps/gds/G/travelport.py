from curl_cffi import requests
import json
import time
import re
import threading

from apps.entity.refund_order import NoRefundTaxItem
from apps.utils.loggings import Logger
from apps.utils.redis_util import RedisClient
from apps.utils.email_utils import GetEmailMes
from apps.common.confs import EMAIL_PWD, SMTP_SERVER, SMTP_PORT, FROM_ADDR, TO_ADDRS, SEND_ORDER_DIFF_MAIL_BODY

logger = Logger('web_app', 'logs')

# Redis 客户端
redis_client = RedisClient()

# 全局变量存储登录凭证
TRAVELPORT_HEADERS = None
TRAVELPORT_COOKIES = None
LAST_LOGIN_TIME = None

# Redis key 配置
TRAVELPORT_TOKEN_REDIS_KEY = "travelport:1g:token"
TRAVELPORT_TOKEN_EXPIRE_SECONDS = 3 * 60 * 60  # 3 小时

# Travelport 登录配置
TRAVELPORT_LOGIN_CONFIG = {
    "username": "ZHICHAO.HUANG@GLORYFARE.COM",
    "password": "Hzc@123123123",
    "email_username": "ZHICHAO.HUANG@GLORYFARE.COM"  # 用于接收验证码的邮箱
}
sign_data = {
    "signin": "59689",
    "password": "HZC10201",
    "pcc": "337L"
}

session = requests.Session(impersonate="chrome131")

# 月份英文缩写映射
month_map = {
    "01": "JAN", "02": "FEB", "03": "MAR", "04": "APR",
    "05": "MAY", "06": "JUN", "07": "JUL", "08": "AUG",
    "09": "SEP", "10": "OCT", "11": "NOV", "12": "DEC"
}


# session.verify = False
# session.proxies = {
#     "http": "http://127.0.0.1:9000",
#     "https": "http://127.0.0.1:9000"
# }

def parse_pcc_tkt_time(pcc_tkt_time):
    pcc_tkt_time_formatted = pcc_tkt_time

    if pcc_tkt_time and len(pcc_tkt_time) >= 10:
        # 从 "2026-02-07 04:28:17" 提取年月日
        date_part = pcc_tkt_time.split(" ")[0]  # "2026-02-07"
        year, month, day = date_part.split("-")  # "2026", "02", "07"

        month_en = month_map.get(month, month)
        # 年份取后两位
        year_short = year[-2:]
        # 格式化成 "02FEB26"
        pcc_tkt_time_formatted = f"{day}{month_en}{year_short}"

    return pcc_tkt_time_formatted


def parse_search_date_time(search_time):
    """
    将日期时间字符串转换为GDS日期格式
    
    Args:
        search_time: 日期时间字符串，如 "2026-05-16 04:28:17"
        
    Returns:
        str: GDS格式的日期，如 "16MAY"
    """
    search_time_formatted = search_time
    ret_search_time_formatted = ""
    
    if search_time_formatted and len(search_time_formatted) >= 10:
        try:
            # 从 "2026-05-16 04:28:17" 提取年月日
            date_part = search_time_formatted[:10]  # "2026-05-16"
            
            # 解析日期
            from datetime import datetime
            date_obj = datetime.strptime(date_part, "%Y-%m-%d")
            
            # 格式化成 "16MAY" (日+月份英文大写)
            ret_search_time_formatted = date_obj.strftime("%d%b").upper()
            
        except Exception as e:
            logger.error(f"【解析搜索日期】日期格式化失败：{search_time_formatted}, 错误：{str(e)}")
            ret_search_time_formatted = ""
    
    return ret_search_time_formatted

def parse_ret_trne(ret_trne_json, refund_order_sub_type=None,penalSum=None):
    ret_trne_payload_data = ret_trne_json.get("payload", "")

    logger.warning(
        f"【GDS 全自动提交退票】执行退票指令返回结果：\n{ret_trne_payload_data}。")
    credit_amt = ""
    cash_amt = ""
    ###tax_amt的·........少一位
    tax_amt = ""
    if ret_trne_payload_data:
        # 按行分割
        lines = ret_trne_payload_data.split("\n")
        for line in lines:
            # 提取票号：DOCUMENT NUMBER 后面的数字
            if "DOCUMENT NUMBER" in line:
                # 查找 "DOCUMENT NUMBER" 后面的票号
                parts = line.split("DOCUMENT NUMBER")
                if len(parts) > 1:
                    # 从剩余部分提取数字
                    doc_part = parts[1].strip()
                    # 提取第一个连续的数字字符串（至少 10 位）
                    numbers = re.findall(r'\d{10,}', doc_part)
                    if numbers:
                        ticket_no = numbers[0]


            # 提取信用额度：CREDIT AMT EX TAX PAID     后面的金额
            elif "CREDIT AMT EX TAX PAID" in line:
                # 查找金额部分
                parts = line.split("CREDIT AMT EX TAX PAID")
                if len(parts) > 1:
                    amount_part = parts[1].strip()
                    # 提取数字和点（金额）
                    amounts = re.findall(r'[\d.]+', amount_part)
                    if amounts:
                        credit_amt = amounts[0]

            # 提取税额：TOTAL TAX AMOUNT PAID      后面的金额
            elif "TOTAL TAX AMOUNT PAID" in line:
                # 查找金额部分
                parts = line.split("TOTAL TAX AMOUNT PAID")
                if len(parts) > 1:
                    amount_part = parts[1].strip()
                    # 提取数字和点（金额）

                    amounts = re.findall(r'[\d.]+', amount_part)
                    if amounts:
                        tax_amt = amounts[0]
            elif "CASH AMT EX TAX PAID" in line:
                # 查找现金部分
                parts = line.split("CASH AMT EX TAX PAID")
                if len(parts) > 1:
                    amount_part = parts[1].strip()
                    # 提取数字和点（金额）
                    amounts = re.findall(r'[\d.]+', amount_part)
                    if amounts:
                        cash_amt = amounts[0]

    if cash_amt == "........." and credit_amt == "........." and tax_amt == "........":
        logger.error(f"【GDS 全自动提交退票】解析到所有金额都为空。需要人工处理！！！")
        # 返回 False 表示需要人工处理，并返回票号信息
        raise Exception(f"【GDS 全自动提交退票】解析到所有金额都为空。需要人工处理！！！")

    ##如果是全程未使用，则需要修改
    update_trne_cmd = ret_trne_payload_data

    ##需要修改的金额
    update_cash_amt_used = ""

    update_credit_amt_used = ""

    update_tax_amt_used = ""

    ##如果是仅退税，则需要将cash_amt设置为票面
    if refund_order_sub_type == "taxRefundOnly":
        if cash_amt != "" and cash_amt != '.........':
            update_cash_amt_used = format_amount_to_dots(cash_amt)

        if credit_amt != "" and credit_amt != '.........':
            update_credit_amt_used = format_amount_to_dots(credit_amt)

        if tax_amt != "" and tax_amt != '........':
            # 判断是整数还是小数
            if '.' not in tax_amt:
                update_tax_amt_used = "0......."
            else:
                update_tax_amt_used = "0.00...."
    elif refund_order_sub_type == "finesLower":
        if cash_amt != "" and cash_amt != '.........':
            # 判断是整数还是小数
            if '.' not in cash_amt:
                update_cash_amt_used = "0........"
            else:
                update_cash_amt_used = "0.00....."
        if credit_amt != "" and credit_amt != '.........':
            # 判断是整数还是小数
            if '.' not in credit_amt:
                update_credit_amt_used = "0........"
            else:
                update_credit_amt_used = "0.00....."

        if tax_amt != "" and tax_amt != '........':
            update_tax_amt_used = format_amount_to_dots2(tax_amt,penalSum)

    else:
        if cash_amt != "" and cash_amt != '.........':
            # 判断是整数还是小数
            if '.' not in cash_amt:
                update_cash_amt_used = "0........"
            else:
                update_cash_amt_used = "0.00....."

        if credit_amt != "" and credit_amt != '.........':
            # 判断是整数还是小数
            if '.' not in credit_amt:
                update_credit_amt_used = "0........"
            else:
                update_credit_amt_used = "0.00....."

        if tax_amt != "" and tax_amt != '........':
            # 判断是整数还是小数
            if '.' not in tax_amt:
                update_tax_amt_used = "0......."
            else:
                update_tax_amt_used = "0.00...."

    if update_cash_amt_used != "":
        update_trne_cmd = update_trne_cmd.replace("CASH AMT USED      ·.........",
                                                  f"CASH AMT USED      ·{update_cash_amt_used}") #CASH AMT USED      ·........." 变成 CASH AMT USED       值'

    if update_credit_amt_used != "":
        update_trne_cmd = update_trne_cmd.replace("CREDIT AMT USED    ·.........",
                                                  f"CREDIT AMT USED    ·{update_credit_amt_used}") #CREDIT AMT USED    ·......... 变成 'CREDIT AMT USED    值'

    if update_tax_amt_used != "":
        update_trne_cmd = update_trne_cmd.replace("CANCELLATION CHARGE ·........",
                                                  f"CANCELLATION CHARGE ·{update_tax_amt_used}") #CANCELLATION CHARGE ·........ 变成 CANCELLATION CHARGE ·值



    update_trne_cmd = update_trne_cmd.replace("UNUSED TAXES TO BE REFUNDED Y/N ·.",
                                              "UNUSED TAXES TO BE REFUNDED Y/N ·Y")  #UNUSED TAXES TO BE REFUNDED Y/N ·Y

    # 删除 UNUSED TAXES 行 ·Y 后面的所有字符
    if "UNUSED TAXES TO BE REFUNDED Y/N ·Y" in update_trne_cmd:
        lines = update_trne_cmd.split("\n")
        updated_lines = []
        for line in lines:
            if "UNUSED TAXES TO BE REFUNDED Y/N ·Y" in line:
                # 找到 ·Y 的位置，保留到该位置（包含·Y）
                end_index = line.find("·Y") + 2
                line = line[:end_index]
            updated_lines.append(line)
        update_trne_cmd = "\n".join(updated_lines)

    # 去掉首字母的 >
    if update_trne_cmd.startswith(">"):
        update_trne_cmd = update_trne_cmd[1:]

    return update_trne_cmd


def format_amount_to_dots(amount_str):
    """
    将金额字符串格式化为固定长度的点号填充格式
    整数格式：19 -> 19....... (数字+7个点，总共9位)
    小数格式：19.00 -> 19.00... (数字+3个点，总共8位)

    Args:
        amount_str: 金额字符串，如 "19" 或 "19.00"

    Returns:
        格式化后的字符串
    """
    if not amount_str or amount_str in ['.........', '........']:
        return amount_str

    # 判断是整数还是小数
    if '.' not in amount_str:
        # 整数格式：补充到9位（数字 + 7个点）
        dots_needed = 9 - len(amount_str)
        if dots_needed < 0:
            dots_needed = 0
        return amount_str + '.' * dots_needed
    else:
        # 小数格式：补充到8位（数字 + 剩余点）
        dots_needed = 8 - len(amount_str)
        if dots_needed < 0:
            dots_needed = 0
        return amount_str + '.' * dots_needed

def format_amount_to_dots2(amount_str_0,amount_str):
    """
    将金额字符串格式化为固定长度的点号填充格式
    整数格式：19 -> 19....... (数字+7个点，总共9位)
    小数格式：19.00 -> 19.00... (数字+3个点，总共8位)

    Args:
        amount_str: 金额字符串，如 "19" 或 "19.00"

    Returns:
        格式化后的字符串
    """
    # 获取参考值的小数位数
    ref_str = str(amount_str_0)
    if '.' in ref_str:
        decimal_places = len(ref_str.split('.')[1])
    else:
        decimal_places = 0

    # 格式化目标值
    if decimal_places == 0:
        amount_str = str(int(float(amount_str)))
    else:
        amount_str = f"{float(amount_str):.{decimal_places}f}"


    if not amount_str or amount_str in ['.........', '........']:
        return amount_str

    # 判断是整数还是小数
    if '.' not in amount_str:
        # 整数格式：补充到9位（数字 + 7个点）
        dots_needed = 9 - len(amount_str)
        if dots_needed < 0:
            dots_needed = 0
        return amount_str + '.' * dots_needed
    else:
        # 小数格式：补充到8位（数字 + 剩余点）
        dots_needed = 8 - len(amount_str)
        if dots_needed < 0:
            dots_needed = 0
        return amount_str + '.' * dots_needed

def parse_ret_tax(refund_order_sub_type,ret_tax_json, not_refund_tax_list):
    """
    解析并处理不可退税项目

    Args:
        refund_order_sub_type: 退票类型
        ret_tax_json: 税费响应JSON
        not_refund_tax_list: 不可退税项列表，可以是：
            - List[str]: ["E3", "YR"]
            - List[NoRefundTaxItem]: [{"tax":"E3"}, {"tax":"YR","price":10.40}]

    Returns:
        更新后的税费指令字符串
    """
    totalTax = 0
    update_tax_cmd = ""
    # 解析并处理不可退税项目
    tax_payload = ret_tax_json.get("payload", "")
    logger.warning(f"【GDS 全自动提交退票】接收带确认税费响应：\n{tax_payload}")

    ##已经替换的不可退税项
    replace_tax_list = []
    all_tax_list = []

    # 构建税费代码到价格的映射字典
    tax_price_map = {}
    if not_refund_tax_list:
        for item in not_refund_tax_list:
            if isinstance(item, NoRefundTaxItem):
                # NoRefundTaxItem 对象或字典格式
                tax_code = item.tax
                price = item.price
                if tax_code:
                    tax_price_map[tax_code] = price
            elif isinstance(item, str):
                # 字符串格式
                tax_price_map[item] = None

    if tax_payload:
        # 按行分割
        lines = tax_payload.split("\n")
        updated_lines = []

        for line in lines:
            updated_line = line
            # 查找包含税费的行（格式如：1: ·20.40...·AE）
            # 使用正则匹配税费项：数字：·金额...·代码（点号数量可能为 3 个或更多）
            tax_pattern = r'(\d+:\s*·)([\d.]+)(\.*·)([A-Z0-9]+)'
            matches = re.findall(tax_pattern, line)

            if matches:
                for match in matches:
                    full_match = ''.join(match)
                    tax_amount = match[1]
                    tax_code = match[3]  # 税费代码（如 AE, F6, TP, ZR）
                    all_tax_list.append(tax_code)
                    # 如果税费代码在不可退税列表中，则替换金额
                    if tax_code in tax_price_map:
                        price = tax_price_map[tax_code]
                        # 金额不为空，并且不是仅退税
                        if price is not None and refund_order_sub_type != "taxRefundOnly":
                            # 计算税项金额与指定价格的差值
                            tax_amount_float = float(tax_amount)
                            price_float = float(price)
                            diff = tax_amount_float - price_float
                            
                            if diff == 0:
                                # 差值为0，打印提示信息
                                logger.info(f"【GDS 全自动提交退票】不可退税项目 {tax_code}，税项金额 {tax_amount} 与指定价格 {price} 相等，差值为0")
                                # 无指定价格，替换为空
                                replaced_text = f"{match[0]}........·.."
                                logger.info(f"【GDS 全自动提交退票】不可退税项目 {tax_code}，已替换金额为空")
                            else:
                                # 差值不为0，使用相减后的值
                                logger.info(f"【GDS 全自动提交退票】不可退税项目 {tax_code}，税项金额 {tax_amount} 与指定价格 {price} 不相等，差值为 {diff}，使用差值作为替换金额")
                                formatted_price = format_amount_to_dots(str(diff))
                                replaced_text = f"{match[0]}{formatted_price}·{tax_code}"
                        else:
                            # 无指定价格，替换为空
                            replaced_text = f"{match[0]}........·.."
                            logger.info(f"【GDS 全自动提交退票】不可退税项目 {tax_code}，已替换金额为空")

                        updated_line = updated_line.replace(full_match, replaced_text)
                        replace_tax_list.append(tax_code)

            updated_lines.append(updated_line)

        # 重新组合 payload
        update_tax_cmd = "\n".join(updated_lines)

        # 去掉首字母的 >
        if update_tax_cmd.startswith(">"):
            update_tax_cmd = update_tax_cmd[1:]
            logger.info(f"【GDS 全自动提交退票】已移除税费指令首字母的 >")

    return update_tax_cmd


def parse_ret_trne2(ret_trne2_json, refund_tax_total=None, exemption_code=None,refund_order_sub_type=None,refundFee_finesLower=None):
    # exemption_code 表示豁免码
    # 提取 payload 并换行打印
    retne2_payload_print = ret_trne2_json.get("payload", "")
    logger.warning(f"【GDS 全自动提交退票】修改后的税费指令响应：\n{retne2_payload_print}")

    # 解析退票金额响应，判断哪个金额不为 0
    retne2_payload = ret_trne2_json.get("payload", "")
    total_credit_amount = ""
    total_cash_amount = ""
    need_update_refund_amount = False
    refund_amount_value = ""

    if not retne2_payload:
        return None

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

    logger.info(
        f"【GDS 全自动提交退票】退款金额汇总 - 信用退款：{total_credit_amount}, 现金退款：{total_cash_amount},传入的退款金额：{refundFee_finesLower}")

    # 将字符串转换为浮点数进行金额比较（使用绝对值差值判断）
    cash_amount_float = float(total_cash_amount) if total_cash_amount else 0.0
    credit_amount_float = float(total_credit_amount) if total_credit_amount else 0.0  #credit_amount_float 89.7
    if refund_tax_total is None:
        logger.info(f"【GDS 全自动提交退票】传入的退款金额未指定，不需要比对金额！！")
    else:
        if refund_order_sub_type == 'finesLower':
            #refundFee_finesLower = 供应退回金额+供应收回金额
            refundFee_finesLower = float(refundFee_finesLower) if refundFee_finesLower else 0.0
            # 使用绝对值差值判断，避免浮点数精度问题（允许 0.01 的误差）
            tolerance = 0.01
            cash_match = abs(cash_amount_float - refundFee_finesLower) < tolerance
            credit_match = abs(credit_amount_float - refundFee_finesLower) < tolerance

            if not cash_match and not credit_match:
                logger.error(
                    f"【GDS 全自动提交退票】退款金额不一致，请检查！信用退款：{total_credit_amount}, 现金退款：{total_cash_amount},传入的退款金额：{refund_tax_total}")
                raise Exception("【GDS 全自动提交退票】退款金额不一致，请检查！")
        else:
            refund_tax_float = float(refund_tax_total) if refund_tax_total else 0.0
            # 使用绝对值差值判断，避免浮点数精度问题（允许 0.01 的误差）
            tolerance = 0.01
            cash_match = abs(cash_amount_float - refund_tax_float) < tolerance
            credit_match = abs(credit_amount_float - refund_tax_float) < tolerance

            if not cash_match and not credit_match:
                logger.error(
                    f"【GDS 全自动提交退票】退款金额不一致，请检查！信用退款：{total_credit_amount}, 现金退款：{total_cash_amount},传入的退款金额：{refund_tax_total}")
                raise Exception("【GDS 全自动提交退票】退款金额不一致，请检查！")

    update_retne2_payload = retne2_payload

    # 如果需要更新 REFUND AMOUNT
    if need_update_refund_amount and refund_amount_value:
        # 将金额填充到 REFUND AMOUNT ·.........格式中
        # 例如：REFUND AMOUNT ·74.80....

        # 使用正则匹配 REFUND AMOUNT 行并替换金额（只替换第一个）
        refund_pattern = r'(REFUND AMOUNT\s*·)[\d.]+(\.*)'
        replacement = f'\\g<1>{refund_amount_value}\\g<2>'
        # count=1 表示只替换第一个匹配项
        update_retne2_payload = re.sub(refund_pattern, replacement, update_retne2_payload,
                                       count=1)

    ## 修改 THIRD SCREEN Y/N ·. 改为 THIRD SCREEN Y/N ·Y
    if "THIRD SCREEN Y/N ·." in update_retne2_payload or "THIRD SCREEN Y/N ·N" in update_retne2_payload:
        update_retne2_payload = update_retne2_payload.replace("THIRD SCREEN Y/N ·.", "THIRD SCREEN Y/N ·Y").replace(
            "THIRD SCREEN Y/N ·N", "THIRD SCREEN Y/N ·Y")
        # logger.info(f"【GDS 全自动提交退票】修改 THIRD SCREEN 为 Y: {update_retne2_payload}")

    updated_retne2_cmd = update_retne2_payload

    # 处理 A/L AUTHORITY 豁免码，根据长度替换对应数量的点号
    if exemption_code:
        # # 第一步：找到 A/L AUTHORITY 行并替换
        # lines = updated_retne2_cmd.split("\n")
        # updated_lines = []
        # authority_replaced = False
        # remaining_exemption_code = exemption_code  # 剩余待填充的豁免码
        #
        # for line in lines:
        #     updated_line = line
        #
        #     # 查找 A/L AUTHORITY 开头的行
        #     if "A/L AUTHORITY ·" in line and not authority_replaced:
        #         # 先找到原始行中 A/L AUTHORITY ·后面的所有点号
        #         authority_match = re.search(r'A/L AUTHORITY\s*·(\.*)', line)
        #         if authority_match:
        #             original_dots = authority_match.group(1)
        #             total_length = len(original_dots)
        #             code_length = len(remaining_exemption_code)
        #
        #             # 如果豁免码能完全放入当前行
        #             if code_length <= total_length:
        #                 remaining_dots = '.' * (total_length - code_length)
        #                 updated_line = f"A/L AUTHORITY ·{remaining_exemption_code}{remaining_dots}"
        #                 remaining_exemption_code = ""
        #                 authority_replaced = True
        #             else:
        #                 # 当前行放不下，直接截取
        #                 line_content = remaining_exemption_code[:total_length]
        #                 # 更新剩余数据
        #                 remaining_exemption_code = remaining_exemption_code[total_length:]
        #
        #                 # 填充当前行
        #                 remaining_dots = '.' * (total_length - len(line_content))
        #                 updated_line = f"A/L AUTHORITY ·{line_content}{remaining_dots}"
        #                 authority_replaced = True
        #
        #     # 处理后续的数据行（以·开头的行）
        #     elif remaining_exemption_code and line.strip().startswith("·") and "A/L AUTHORITY" not in line:
        #         # 计算这一行的容量（减 1 是因为开头的·）
        #         line_capacity = len(line.strip()) - 1
        #
        #         # 如果剩余数据能完全放入当前行
        #         if len(remaining_exemption_code) <= line_capacity:
        #             remaining_dots = '.' * (line_capacity - len(remaining_exemption_code))
        #             updated_line = f"·{remaining_exemption_code}{remaining_dots}"
        #             remaining_exemption_code = ""
        #         else:
        #             # 继续按字符分割（豁免码不需要按单词分割）
        #             line_content = remaining_exemption_code[:line_capacity]
        #             # 更新剩余数据
        #             remaining_exemption_code = remaining_exemption_code[line_capacity:]
        #
        #             # 填充当前行
        #             remaining_dots = '.' * (line_capacity - len(line_content))
        #             updated_line = f"·{line_content}{remaining_dots}"
        #
        #     updated_lines.append(updated_line)
        #
        # updated_retne2_cmd = "\n".join(updated_lines)

        # 使用正则表达式动态匹配 A/L AUTHORITY 行，并根据 exemption_code 长度补充点号
        authority_pattern = r'(A/L AUTHORITY\s*·)(\.+)'

        def replace_authority(match):
            prefix = match.group(1)  # "A/L AUTHORITY ·"
            original_dots = match.group(2)  # 原始的点号部分
            # 计算需要补充的点号数量，保持总长度一致
            total_length = len(original_dots)
            code_length = len(exemption_code)
            # 如果 exemption_code 长度小于原始点号长度，则补充点号
            if code_length < total_length:
                remaining_dots = '.' * (total_length - code_length)
                return f"{prefix}{exemption_code}{remaining_dots}"
            else:
                # 如果 exemption_code 太长，只保留 exemption_code
                return f"{prefix}{exemption_code}"

        updated_retne2_cmd = re.sub(authority_pattern, replace_authority,
                                        updated_retne2_cmd)

        # 去掉首字母的 >
    if updated_retne2_cmd.startswith(">"):
        updated_retne2_cmd = updated_retne2_cmd[1:]
    # logger.info(f"【GDS 全自动提交退票】9、修改后的确认金额指令：\n{updated_retne2_cmd}")

    return updated_retne2_cmd


def parse_ret_trne3(ret_trne3_json, remark_data=None):
    # 解析返回结果
    retne3_payload = ret_trne3_json.get("payload", "")
    logger.warning(f"【GDS 全自动提交退票】确认金额指令返回结果：\n{retne3_payload}")

    # 处理 REMARKS 和 FOURTH SCREEN
    if not retne3_payload:
        logger.error("【GDS 全自动提交退票】确认金额指令返回结果为空")
        return None

    updated_retne3_cmd = []

    # 第一步：将 remark_data 替换到 REMARKS 行，根据长度替换对应数量的点号
    lines = retne3_payload.split("\n")
    updated_lines = []
    remark_replaced = False
    remaining_remark_data = remark_data  # 剩余待填充的 remark_data

    for line in lines:
        updated_line = line
        if remark_data:
            # 查找 REMARKS 开头的行
            if "REMARKS ·" in line and not remark_replaced:
                # 先找到原始行中 REMARKS ·后面的所有点号
                remark_match = re.search(r'REMARKS\s*·(\.*)', line)
                if remark_match:
                    original_dots = remark_match.group(1)
                    total_length = len(original_dots)
                    remark_length = len(remaining_remark_data)

                    # 如果 remark_data 能完全放入第一行
                    if remark_length <= total_length:
                        remaining_dots = '.' * (total_length - remark_length)
                        updated_line = f"REMARKS ·{remaining_remark_data}{remaining_dots}"
                        remaining_remark_data = ""
                        remark_replaced = True
                    else:
                        # 第一行放不下，直接截取
                        line_content = remaining_remark_data[:total_length]
                        # 更新剩余数据
                        remaining_remark_data = remaining_remark_data[total_length:]

                        # 填充第一行
                        remaining_dots = '.' * (total_length - len(line_content))
                        updated_line = f"REMARKS ·{line_content}{remaining_dots}"
                        remark_replaced = True

            # 处理后续的数据行（以·开头的行）
            elif remaining_remark_data and line.strip().startswith("·") and "REMARKS" not in line:
                # 计算这一行的容量（减 1 是因为开头的·）
                line_capacity = len(line.strip()) - 1

                # 如果剩余数据能完全放入当前行
                if len(remaining_remark_data) <= line_capacity:
                    remaining_dots = '.' * (line_capacity - len(remaining_remark_data))
                    updated_line = f"·{remaining_remark_data}{remaining_dots}"
                    remaining_remark_data = ""
                else:
                    # 继续按单词分割
                    words = remaining_remark_data.split()
                    line_content = ""

                    for word in words:
                        if line_content:
                            test_content = f"{line_content} {word}"
                        else:
                            test_content = word

                        if len(test_content) <= line_capacity:
                            line_content = test_content
                        else:
                            break

                    # 更新剩余数据
                    if line_content:
                        remaining_remark_data = remaining_remark_data[len(line_content):].lstrip()
                    else:
                        # 如果第一个单词就放不下，强制截取
                        if words:
                            first_word = words[0]
                            line_content = first_word[:line_capacity] if line_capacity > 0 else ""
                            remaining_remark_data = first_word[line_capacity:].lstrip()

                    # 填充当前行
                    remaining_dots = '.' * (line_capacity - len(line_content))
                    updated_line = f"·{line_content}{remaining_dots}"

        updated_lines.append(updated_line)

    updated_retne3_cmd = "\n".join(updated_lines)

    # 将 FOURTH MIR FREETEXT SCREEN Y/N ·. 替换成 FOURTH MIR FREETEXT SCREEN Y/N ·N
    if "FOURTH MIR FREETEXT SCREEN Y/N ·." in updated_retne3_cmd:
        updated_retne3_cmd = updated_retne3_cmd.replace(
            "FOURTH MIR FREETEXT SCREEN Y/N ·.",
            "FOURTH MIR FREETEXT SCREEN Y/N ·N"
        )

    # 去掉首字母的 >
    if updated_retne3_cmd.startswith(">"):
        updated_retne3_cmd = updated_retne3_cmd[1:]

    return updated_retne3_cmd


def send_web_terminal_cryptic(payload, max_retries=3, retry_delay=2):
    """
    发送终端加密请求，带重试机制
    
    Args:
        payload: 请求载荷
        max_retries: 最大重试次数，默认 3 次
        retry_delay: 重试间隔（秒），默认 2 秒
    
    Returns:
        dict: 响应 JSON 数据
    
    Raises:
        Exception: 当所有重试都失败时抛出异常
    """
    url = "https://sp.travelport.com/service/fes-terminal-communication/terminals/send-terminal-cryptic"
    data = {
        "payload": payload,
        "dynamicId": "8C3C6E",
        "connectionId": "8C3C6E",
        "core": "1G",
        "enableAutoStream": True
    }

    data = json.dumps(data, separators=(',', ':'))

    last_exception = None
    for attempt in range(max_retries):
        try:
            response = session.post(url, data=data)
            status_code = response.status_code
            if status_code == 412:
                logger.warning(f"【1G终端】发送指令返回412，请重新登录！！")
                redis_client.delete(TRAVELPORT_TOKEN_REDIS_KEY)
                break

            ret_json = response.json()
            return ret_json
        except Exception as e:
            last_exception = e
            error_msg = str(e)
            logger.warning(f"send_web_terminal_cryptic 请求失败 (第{attempt + 1}/{max_retries}次): {error_msg}")

            # 如果是超时或连接错误，进行重试
            if any(keyword in error_msg.lower() for keyword in ['timeout', 'connection', 'timed out']):
                if attempt < max_retries - 1:
                    logger.info(f"等待 {retry_delay} 秒后重试...")
                    time.sleep(retry_delay)
                    continue
            else:
                # 其他类型错误直接抛出
                break

    # 所有重试都失败
    error_message = f"send_web_terminal_cryptic 请求失败，已重试{max_retries}次：{str(last_exception)}"
    logger.error(error_message)
    raise Exception(error_message)


def send_fes_pnr_retrieve(pnr):
    url = "https://sp.travelport.com/service/fes-pnr-retrieve"
    params = {
        "entry": f"*{pnr}",
        "extended": "false",
        "resultModel": "true"
    }
    response = session.get(url, params=params)
    return response.json()


def get_1G_token_from_redis():
    """
    从 Redis 获取 Travelport 1G token
    Returns:
        dict: token 数据（包含 headers 和 cookies），失败返回 None
    """
    try:
        cached_data = redis_client.get_value(TRAVELPORT_TOKEN_REDIS_KEY)
        if cached_data:
            logger.info(f"【1G Token】从 Redis 获取到缓存的 token")
            return json.loads(cached_data)
        else:
            logger.info(f"【1G Token】Redis 中无缓存 token")
            return travelport_login()

    except Exception as e:
        logger.error(f"【1G Token】从 Redis 获取 token 失败：{str(e)}")
        return None


def save_token_to_redis(headers, cookies):
    """
    将 Travelport 1G token 保存到 Redis
    Args:
        headers: 请求头
        cookies: Cookie
    """
    token_data = {}
    try:
        token_data = {
            "headers": headers,
            "cookies": cookies
        }
        redis_client.set_value(
            TRAVELPORT_TOKEN_REDIS_KEY,
            json.dumps(token_data),
            ex=TRAVELPORT_TOKEN_EXPIRE_SECONDS
        )
        logger.info(f"【1G Token】已将 token 保存到 Redis，过期时间：{TRAVELPORT_TOKEN_EXPIRE_SECONDS // 3600}小时")
    except Exception as e:
        logger.error(f"【1G Token】保存 token 到 Redis 失败：{str(e)}")

    return token_data


def travelport_login():
    """
    Travelport 1G GDS 登录流程
    Returns:
        bool: 登录是否成功
    """
    global TRAVELPORT_HEADERS, TRAVELPORT_COOKIES, LAST_LOGIN_TIME

    try:
        logger.info("【Travelport 1G 登录】开始执行登录流程...")

        # 使用全局 session
        # login_session.verify = False
        # login_session.proxies = {"https": "http://127.0.0.1:9000", "http": "http://127.0.0.1:9000"}

        # ========== 步骤 1: 访问首页获取 state ==========
        login_page_url = "https://sp.travelport.com/"
        login_page_params = {"iss": "https://auth.travelport.com/"}
        login_page_headers = {
            "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
            "accept-language": "zh-CN,zh;q=0.9",
            "cache-control": "no-cache",
            "pragma": "no-cache",
            "priority": "u=0, i",
            "sec-ch-ua": '"Chromium";v="146", "Not-A.Brand";v="24", "Google Chrome";v="146"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"Windows"',
            "sec-fetch-dest": "document",
            "sec-fetch-mode": "navigate",
            "sec-fetch-site": "none",
            "sec-fetch-user": "?1",
            "upgrade-insecure-requests": "1",
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36"
        }

        login_page_response = session.get(login_page_url, headers=login_page_headers, params=login_page_params)
        login_page_html = login_page_response.text

        # 提取 state
        state_match = re.search(r'<input\s+type="hidden"\s+name="state"\s+value="([^"]+)"', login_page_html)
        if state_match:
            state_value = state_match.group(1)
            logger.info(f"【Travelport 1G 登录】获取到 State: {state_value}")
        else:
            logger.error("【Travelport 1G 登录】未找到 state 参数")
            return

        # ========== 步骤 2: 提交用户名 ==========
        submit_username_url = "https://auth.travelport.com/u/login/identifier"
        submit_username_params = {"state": state_value}
        submit_username_data = {
            "state": state_value,
            "username": TRAVELPORT_LOGIN_CONFIG["username"],
            "js-available": "true",
            "webauthn-available": "true",
            "is-brave": "false",
            "webauthn-platform-available": "false"
        }

        submit_username_response = session.post(
            submit_username_url,
            headers=login_page_headers,
            params=submit_username_params,
            data=submit_username_data
        )
        logger.info(f"【Travelport 1G 登录】提交用户名完成")

        # ========== 步骤 3: 提交密码 ==========
        submit_password_url = "https://auth.travelport.com/u/login/password"
        submit_password_params = {"state": state_value}
        submit_password_data = {
            "state": state_value,
            "username": TRAVELPORT_LOGIN_CONFIG["username"],
            "password": TRAVELPORT_LOGIN_CONFIG["password"]
        }

        # 记录发送验证码的时间
        sending_time = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
        logger.info(f"【Travelport 1G 登录】发送验证码时间：{sending_time}")

        password_headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
            "Accept-Encoding": "gzip, deflate, br, zstd",
            "Content-Type": "application/x-www-form-urlencoded",
            "sec-ch-ua": "\"Chromium\";v=\"146\", \"Not-A.Brand\";v=\"24\", \"Google Chrome\";v=\"146\"",
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": "\"Windows\"",
            "upgrade-insecure-requests": "1",
            "sec-fetch-site": "same-origin",
            "sec-fetch-mode": "navigate",
            "sec-fetch-user": "?1",
            "sec-fetch-dest": "document",
            "accept-language": "zh-CN,zh;q=0.9",
            "priority": "u=0, i",
            "cache-control": "no-cache",
            "origin": "https://auth.travelport.com",
            "pragma": "no-cache",
            "referer": "https://auth.travelport.com"
        }
        ##调用get请求先！！
        session.get(submit_password_url, headers=password_headers, params=submit_password_params)

        # 发送密码，获取 resume 重定向地址
        submit_password_response = session.post(
            submit_password_url,
            headers=password_headers,
            params=submit_password_params,
            data=submit_password_data,
            allow_redirects=False
        )
        password_response_html = submit_password_response.text

        # 提取 resume href
        href_match = re.search(r'<a href="([^"]+)">', password_response_html)
        if href_match:
            resume_href = href_match.group(1)
            logger.info(f"【Travelport 1G 登录】获取到 Href: {resume_href}")
        else:
            logger.error("【Travelport 1G 登录】未找到 resume href")
            return

        if "authorize/resume" not in resume_href:
            logger.error("【Travelport 1G 登录】登录失败，没有获取到 resume 的重定向地址")
            return

        # ========== 步骤 4: 访问 resume 地址 ==========
        resume_url = "https://auth.travelport.com" + resume_href
        logger.info(f"【Travelport 1G 登录】访问 resume 地址：{resume_url}")

        resume_response = session.get(resume_url, headers=login_page_headers, allow_redirects=False)
        resume_html = resume_response.text

        # 提取新的 state
        next_href_match = re.search(r'<a\s+href="([^"]+)"', resume_html)
        new_state_value = ""

        if next_href_match:
            next_href_value = next_href_match.group(1)
            logger.info(f"【Travelport 1G 登录】提取到 href: {next_href_value}")

            # 从 href 中提取 state 参数
            next_state_match = re.search(r'[?&]state=([^&]+)', next_href_value)
            if next_state_match:
                new_state_value = next_state_match.group(1)
                logger.info(f"【Travelport 1G 登录】提取到 new_state: {new_state_value}")
            else:
                logger.error("【Travelport 1G 登录】未找到 new_state 参数")
                return
        else:
            logger.error("【Travelport 1G 登录】未找到 href")
            return

        # ========== 步骤 5: 触发邮件验证码发送 ==========
        trigger_verify_url = "https://auth.travelport.com" + next_href_value
        trigger_verify_response = session.get(trigger_verify_url, headers=login_page_headers,
                                              allow_redirects=False)
        logger.info(f"【Travelport 1G 登录】已触发邮件验证码发送.状态码：{trigger_verify_response.status_code}")

        # ========== 步骤 6: 读取邮件验证码 ==========
        verify_code = None
        for n_ in range(6):  # 最多等待 6 次，每次 10 秒
            time.sleep(10)
            logger.info(f"【Travelport 1G 登录】第{n_ + 1}次尝试获取邮箱验证码...")
            verify_code = GetEmailMes(
                TRAVELPORT_LOGIN_CONFIG["email_username"],
                EMAIL_PWD,
                "1G",
                "login"
            ).run(sending_time)
            if verify_code:
                logger.info(f"【Travelport 1G 登录】成功获取邮箱验证码：{verify_code}")
                break

        if not verify_code:
            logger.error("【Travelport 1G 登录】邮箱验证码获取失败")
            return

        # ========== 步骤 7: 提交验证码 ==========
        submit_verify_url = "https://auth.travelport.com/u/mfa-email-challenge"
        submit_verify_params = {"state": new_state_value}
        submit_verify_data = {
            "state": new_state_value,
            "code": verify_code
        }
        logger.info(f"【Travelport 1G 登录】输入验证码调用登录接口")

        submit_verify_response = session.post(
            submit_verify_url,
            headers=login_page_headers,
            params=submit_verify_params,
            data=submit_verify_data
        )
        verify_response_html = submit_verify_response.text

        # ========== 步骤 8: 提取 csrf-token ==========
        csrf_token_match = re.search(r'<meta\s+name="csrf-token"\s+content="([^"]+)"', verify_response_html)
        if csrf_token_match:
            csrf_token_value = csrf_token_match.group(1)
            logger.info(f"【Travelport 1G 登录】提取到 csrf-token: {csrf_token_value}")
        else:
            logger.error("【Travelport 1G 登录】未找到 csrf-token")
            return

        # ========== 步骤 9: 创建会话 ==========
        # 抽取通用 headers 模板
        common_api_headers = {
            "accept": "*/*",
            "accept-language": "zh-CN,zh;q=0.9",
            "core": "1G",
            "origin": "https://sp.travelport.com",
            "priority": "u=1, i",
            "referer": "https://sp.travelport.com/?iss=https%3A%2F%2Fauth.travelport.com%2F",
            "sec-ch-ua": '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"Windows"',
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-origin",
            "tracestate": "dd=s:1;o:rum",
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "user-language-preference": "English",
        }

        create_session_headers = common_api_headers.copy()
        create_session_headers.update({
            "content-length": "0",
            "csrf-token": csrf_token_value,
            "gtidhost": "1G-undefined",
            "hostconnectionid": "8C3C6E",
            "staticgtid": "8C3C6E",
            "traceid": "6f363bdc-8ae8-46d0-a5ba-f907af02a49f",
            "traceparent": "00-6f363bdc-8ae8-46d0-a5ba-f907af02a49f-23392629380d41ec-01, 00-000000000000000097f924fd57109189-09ac2501dd3faf8e-01",
            "transactionid": "6f363bdc-8ae8-46d0-a5ba-f907af02a49f",
            "travelportplussessionidentifier": "undefined",
        })

        create_session_url = "https://sp.travelport.com/service/fes-session-manager/api/tpplussession"
        create_session_params = {"": ""}

        create_session_response = session.post(
            create_session_url,
            headers=create_session_headers,
            params=create_session_params
        )
        create_session_json = create_session_response.json()
        session_identifier = create_session_json.get("travelportPlusSessionIdentifier", "")

        if not session_identifier:
            logger.error("【Travelport 1G 登录】未能获取 travelportPlusSessionIdentifier")
            return

        logger.info(f"【Travelport 1G 登录】获取到 travelportPlusSessionIdentifier: {session_identifier}")

        test_headers = common_api_headers.copy()
        test_headers.update({
            "content-type": "application/json",
            "csrf-token": csrf_token_value,
            "travelportplussessionidentifier": session_identifier
        })

        test_terminal_url = "https://sp.travelport.com/service/fes-terminal-communication/terminals/send-terminal-cryptic"
        test_terminal_data = {
            "payload": "I",
            "dynamicId": "8C3C6E",
            "connectionId": "8C3C6E",
            "core": "1G",
            "enableAutoStream": True
        }
        test_terminal_data_str = json.dumps(test_terminal_data, separators=(',', ':'))

        test_terminal_response = session.post(
            test_terminal_url,
            headers=test_headers,
            data=test_terminal_data_str
        )

        if test_terminal_response.status_code == 200:
            ret_text = test_terminal_response.text
            logger.info(f"【Travelport 1G 登录】登录成功！终端响应正常ret_text={ret_text}")

            login_headers = test_headers.copy()
            ##调用*pnr 这四个参数必填。暂时没有去找这几个参数哪来的
            login_headers.update(({"transactionid": "74a7cbb6-0f06-4524-980c-8914d5294d37",
                                   "gtidhost": "1G-8C3C6E",
                                   "accessgroup": "5D70A6AC-0231-4FC8-BDD5-3ED9BFE368C1",
                                   "workflowid": "493aad12-4856-4fda-a609-76033e0e470d",
                                   }))

            if "SIGN IN" in ret_text or "TIME EXPIRED" in ret_text:
                logger.info("【Travelport 1G 登录】终端响应包含 SIGN IN。需要登录！！")
                # ========== 步骤 10: 调用登录接口 ==========
                login_headers = common_api_headers.copy()
                login_headers.update({
                    "content-type": "application/json",
                    "csrf-token": csrf_token_value,
                    "travelportplussessionidentifier": session_identifier,
                    "gtidhost": "1G-8C3C6E",
                    "hostconnectionid": "8C3C6E",
                    "origin": "https://sp.travelport.com",
                    "pragma": "no-cache",
                    "priority": "u=1, i",
                    "referer": "https://sp.travelport.com/",
                    "sec-ch-ua": "\"Chromium\";v=\"146\", \"Not-A.Brand\";v=\"24\", \"Google Chrome\";v=\"146\"",
                    "sec-ch-ua-mobile": "?0",
                    "sec-ch-ua-platform": "\"Windows\"",
                    "sec-fetch-dest": "empty",
                    "sec-fetch-mode": "cors",
                    "sec-fetch-site": "same-origin",
                    "traceid": "2fbfa8d72da53a6d47fe273f593821c8",
                    "traceparent": "00-2fbfa8d72da53a6d47fe273f593821c8-74d2876392b2cb65-01, 00-0000000000000000078b124ab7b9948f-13db184f0a7d70f2-01",
                    "tracestate": "dd=s:1;o:rum",
                    "transactionid": "2fbfa8d72da53a6d47fe273f593821c8",
                    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36",
                    "user-email": "zhichao.huang@gloryfare.com",
                    "user-gtid": "8C3C6E",
                    "user-id": "TP55181366",
                    "user-language-preference": "English",
                    "x-datadog-origin": "rum",
                    "x-datadog-parent-id": "1430764034377740530",
                    "x-datadog-sampling-priority": "1",
                    "x-datadog-trace-id": "543548292147549327",
                    "accessgroup": "5D70A6AC-0231-4FC8-BDD5-3ED9BFE368C1",
                    "workflowid": "493aad12-4856-4fda-a609-76033e0e470d"
                })

                sign_url = "https://sp.travelport.com/service/fes-session-manager/api/signOnAndEmulate"

                sign_data_json = json.dumps(sign_data, separators=(',', ':'))
                sign_data_response = session.post(sign_url, headers=login_headers, data=sign_data_json)
                login_status_code = sign_data_response.status_code
                logger.info(
                    f"【Travelport 1G 登录】登录终端连接状态码：{login_status_code}，响应：{sign_data_response.text}")
            elif "IGNORED" in ret_text:
                logger.info("【Travelport 1G 登录】终端响应包含 IGNORED。测试指令发送成功！！！！")

            # 保存全局变量
            TRAVELPORT_HEADERS = login_headers
            TRAVELPORT_COOKIES = dict(session.cookies)
            LAST_LOGIN_TIME = time.time()
            # 保存到 Redis
            json_token = save_token_to_redis(TRAVELPORT_HEADERS, TRAVELPORT_COOKIES)
            return json_token
        else:
            logger.error(f"【Travelport 1G 登录】终端测试失败，状态码：{test_terminal_response.status_code}")
            return

    except Exception as e:
        logger.error(f"【Travelport 1G 登录】登录失败，异常：{str(e)}")
        return


def auto_login_1G(interval_hours=3, immediate=False):
    """
    定时自动登录 Travelport 1G GDS
    Args:
        interval_hours: 登录间隔（小时），默认 3 小时
        immediate: 是否立即执行第一次登录，默认 False（先等待一个间隔）
    """
    # Travelport 1G GDS 自动登录
    init_travelport_token()
    # def login_loop():
    #     # 如果不是立即执行，先等待一个间隔
    #     if not immediate:
    #         logger.info(f"【1G 定时登录】首次执行将等待{interval_hours}小时")
    #         time.sleep(interval_hours * 3600)
    #
    #     while True:
    #         try:
    #             logger.info(f"【1G 定时登录】开始执行定时登录任务（间隔：{interval_hours}小时）")
    #             success = travelport_login()
    #             if success:
    #                 logger.info(f"【1G 定时登录】登录成功，将在{interval_hours}小时后再次执行")
    #             else:
    #                 logger.error(f"【1G 定时登录】登录失败，将在下次定时任务重试")
    #
    #             # 等待指定时间（转换为秒）
    #             time.sleep(interval_hours * 3600)
    #         except Exception as e:
    #             logger.error(f"【1G 定时登录】执行异常：{str(e)}")
    #             time.sleep(300)  # 如果异常，5 分钟后重试
    #
    # # 创建并启动线程
    # login_thread = threading.Thread(target=login_loop, daemon=True)
    # login_thread.start()
    # logger.info(f"【1G 定时登录】已启动定时登录线程，间隔：{interval_hours}小时")
    # return login_thread


def init_travelport_token():
    """
    初始化 Travelport 1G token，从 Redis 加载已存在的 token
    Returns:
        bool: 是否成功初始化（True 表示从 Redis 加载成功，False 表示需要重新登录）
    """
    global TRAVELPORT_HEADERS, TRAVELPORT_COOKIES

    try:
        # 尝试从 Redis 获取 token
        cached_data = get_1G_token_from_redis()

        if cached_data:
            logger.info(f"【1G 初始化】从 Redis 获取到缓存的 token，无需重新登录")
            TRAVELPORT_HEADERS = cached_data.get("headers")
            TRAVELPORT_COOKIES = cached_data.get("cookies")
            session.cookies = TRAVELPORT_COOKIES
            session.headers = TRAVELPORT_HEADERS
            return True
        else:
            logger.info(f"【1G 初始化】Redis 中无缓存 token，需要执行登录")
            return False
    except Exception as e:
        logger.error(f"【1G 初始化】加载 token 失败：{str(e)}")
        return False
