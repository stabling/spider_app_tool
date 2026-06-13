import json
import re
import time
from urllib.parse import unquote, quote

import pyotp
from curl_cffi import requests

from apps.entity.refund_order import NoRefundTaxItem
from apps.utils.loggings import Logger
from apps.utils.redis_util import RedisClient

session = requests.Session(impersonate="chrome131")
# session.verify = False
# session.proxies = {
#     "https": "http://127.0.0.1:9000",
#     "http": "http://127.0.0.1:9000",
# }
logger = Logger('web_app', 'logs')

# Redis key 配置
SABRE_TOKEN_REDIS_KEY = "sabre:prodtk:token"
SABRE_TOKEN_EXPIRE_SECONDS = 2 * 60 * 60  # 2 小时

##1小时
SABRE_TOKEN_EXPIRE_TIME = 60 * 60

# 月份英文缩写映射到中文
month_map = {
    'JAN': '1 月', 'FEB': '2 月', 'MAR': '3 月', 'APR': '4 月',
    'MAY': '5 月', 'JUN': '6 月', 'JUL': '7 月', 'AUG': '8 月',
    'SEP': '9 月', 'OCT': '10 月', 'NOV': '11 月', 'DEC': '12 月'
}

# Sabre 登录配置
SABRE_LOGIN_CONFIG = {
    "userId": "2299",
    "password": "hzc19902",
    "group": "V2X8",
    "siteId": "default",
    "secret": "LBN4PDFIQQ2GFIAA"  # OTP 密钥
}


##otpauth://totp/sabre-ts.okta.com:2299-V2X8-AA?secret=LBN4PDFIQQ2GFIAA&issuer=sabre-ts.okta.com

def get_OTP(secret):
    """生成 OTP 验证码"""
    totp = pyotp.TOTP(secret)
    return totp.now()


def send_gds_s_cmd_get_json(token_json, cmd, type=1, retry_count=0, max_retries=3):
    """
    发送 GDS Sabre 命令并获取 JSON 响应
    
    Args:
        token_json: token 数据字典，包含 login_token 和 last_token
        cmd: 要执行的命令
        type: 请求类型，1=普通命令，2=静默请求
        retry_count: 当前重试次数（内部使用）
        max_retries: 最大重试次数，默认3次
    
    Returns:
        dict: 响应JSON数据，失败返回空字符串
    """
    if token_json is None:
        logger.error("token为空！！！，请先进行登录")
        raise Exception("请先登录")

    # 检查重试次数
    if retry_count >= max_retries:
        logger.error(f"【GDS命令】重试次数已达上限({max_retries}次)，放弃执行命令: {cmd}")
        return ""

    ##转换成大写
    cmd_ = cmd.upper()
    last_token = token_json.get("last_token", "")
    session_token = f"Bearer {last_token}"

    headers = {
        "accept": "application/json",
        "accept-language": "zh-CN,zh;q=0.9",
        "application-id": "SWS1:SBR-SRWWEB:336767046f",
        "authorization": session_token,
        "cache-control": "no-cache",
        "content-type": "application/json; charset=UTF-8",
        "origin": "https://srw.sabre.com",
        "pragma": "no-cache",
        "priority": "u=1, i",
        "referer": "https://srw.sabre.com/",
        "sec-ch-ua": "\"Chromium\";v=\"146\", \"Not-A.Brand\";v=\"24\", \"Google Chrome\";v=\"146\"",
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": "\"Windows\"",
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-site",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36"
    }
    url = "https://api.platform.sabre.com/v128/srs/ptn/srs2web"
    params = {
        "Service": "SRS2Desktop:ExecuteCommandFlow:2.0.0",
        "_cmd": ""
    }

    time.sleep(1)
    ret_value = ""

    remote_type = "remoteCommandBarInput"
    execution_source = "COMMAND_BAR"
    if type == 2:
        remote_type = "remoteSilentRequest"
        execution_source = "UNKNOWN"

    atk_token = last_token
    data = {"d.CommandFlow": {"d.Command": cmd_, "d.Data": [], "d.ConversationId": "_0_23058190261786504",
                              "d.MsgId": "_0_23058190261786504", "d.ConvId": "_0_16581337491921355", "d.Preference": [
            {"@secureInd": "true", "d.Name": "skipPromoSpotsProcessing", "d.Value": "true"},
            {"@secureInd": "true", "d.Name": "structureOnly", "d.Value": "false"},
            {"@secureInd": "true", "d.Name": "textOnly", "d.Value": "false"},
            {"@secureInd": "true", "d.Name": remote_type, "d.Value": "true"},
            {"@secureInd": "true", "d.Name": "executionSource", "d.Value": execution_source},
            {"@secureInd": "true", "d.Name": "scriptTaskSupported", "d.Value": "true"},
            {"@secureInd": "true", "d.Name": "registeredExtensionPoints",
             "d.Value": "dynamo.pnr.end:beforeEndCommand"}],
                              "d.RequestContext": {"d.Module": "sabre-ngv-hotkeys"},
                              "d.FlowResults": {"d.Error": [], "o.ExtensionPoint_Summary": {}}, "d.SessionContext": {
            "d.atk": atk_token,
            "d.CurrentArea": "a"}}}
    data = json.dumps(data, separators=(',', ':'))
    response = session.post(url, headers=headers, params=params, data=data, impersonate="chrome131")
    if response.status_code != 200:
        logger.error(f"请求失败！！！状态码不正确：{response.status_code}")
        if response.status_code == 401:
            logger.warning(f"【GDS命令】401认证失败，尝试刷新token（第{retry_count + 1}/{max_retries}次重试）")
            try:
                login_token = token_json.get("login_token", "")
                if not login_token:
                    logger.error("【GDS命令】login_token 不存在，无法刷新token")
                    return ""

                # 清除终端会话
                clear_terminal_session(login_token)

                # 获取新的 last_token
                new_last_token = get_current_session_token(login_token)
                if not new_last_token:
                    logger.error("【GDS命令】获取新的 last_token 失败")
                    return ""

                # 更新 Redis 中的 token
                update_last_token(new_last_token)

                # 更新本地的 token_json
                token_json["last_token"] = new_last_token

                logger.info(f"【GDS命令】Token 刷新成功，准备重试命令: {cmd}")

                # 递归重试，增加重试计数
                return send_gds_s_cmd_get_json(token_json, cmd, type, retry_count + 1, max_retries)

            except Exception as e:
                logger.error(f"【GDS命令】刷新 token 异常：{str(e)}")
                return ""
        return ret_value
    ret_json = response.json()

    ##如果是ER指令。则需要获取到响应数据。重发一次
    if cmd == "ER":
        logger.info("执行ER指令，需要获取到响应重新执行！！！")
        req_data_json = json.dumps(ret_json, separators=(',', ':'))
        response = session.post(url, headers=headers, params=params, data=req_data_json, impersonate="chrome131")
        ret_json = response.json()

    return ret_json


def parse_ret_summary_text(ret_summary_text):
    ret_amount = None
    if ret_summary_text:
        # logger.info("COMPARISON SUMMARY 解析")

        # 查找所有包含 TOTAL 的行
        lines = ret_summary_text.split('\n')
        total_lines = []

        for line in lines:
            # 匹配以 TOTAL 开头的行（可能前面有空格）
            if 'TOTAL' in line:
                total_lines.append(line)

        # logger.info(f"找到 {len(total_lines)} 个包含 TOTAL 的行")

        if total_lines:
            last_total_line = total_lines[-1]
            # logger.info(f"最后一个 TOTAL 行：{last_total_line}")
            amount_pattern = r'TOTAL\s+([\-]?\d+\.?\d*)'
            match = re.search(amount_pattern, last_total_line)

            if match:
                ret_amount = match.group(1)
                logger.info(f"✓ 提取到 TOTAL 金额：{ret_amount}")
            else:
                # 尝试更灵活的模式，匹配行末尾的数字
                flexible_pattern = r'([\-]?\d+\.?\d*)\s*$'
                match = re.search(flexible_pattern, last_total_line)
                if match:
                    ret_amount = match.group(1)
                    logger.info(f"✓ 提取到 TOTAL 金额：{ret_amount}")
                else:
                    logger.error("✗ 未能从该行提取到金额")
        else:
            logger.error("✗ 未找到 TOTAL 行")
    else:
        logger.error("未获取到 SUMMARY 文本")

    return ret_amount


def process_tax_items(ret_update_tax_detail_text, not_refund_tax_list, page_num=1):
    """
    处理税项数据，匹配不可退税项并生成更新指令

    Args:
        ret_update_tax_detail_text: 税项修改详情文本
        not_refund_tax_list: 不可退税项列表
        page_num: 当前页码

    Returns:
        list: 匹配的不可退税项列表
    """
    # 初始化税项列表
    tax_items = []

    if ret_update_tax_detail_text:
        # logger.info("TAX COMPARISON SUMMARY 解析")

        # 查找所有包含税种的行
        lines = ret_update_tax_detail_text.split('\n')

        for line in lines:

            # 已修改格式：<      17.90>  <YQ>
            tax_pattern = r'<\s*([\d.]+)\s*>\s*<([A-Z0-9]{2,})>'
            match = re.search(tax_pattern, line)

            if match:
                amount = match.group(1)  # 税项金额（正值）
                tax_code = match.group(2)  # 税种代码

                # 尝试从行尾提取负值金额
                negative_amount_pattern = r'([\-]?\d+\.?\d*)\s*$'
                neg_match = re.search(negative_amount_pattern, line)
                negative_amount = neg_match.group(1) if neg_match else f"-{amount}"

                tax_item = {
                    'tax_code': tax_code,
                    'amount': amount,
                    'negative_amount': negative_amount
                }
                tax_items.append(tax_item)

    logger.info(f"共找到 {len(tax_items)} 个税项（第{page_num}页）")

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

    matched_not_refund_items = []
    # 匹配不可退税项
    if tax_items and tax_price_map:
        # 遍历所有税项，查找不可退税项
        for tax_item in tax_items:
            tax_code = tax_item['tax_code']
            if tax_code in tax_price_map:
                matched_not_refund_items.append(tax_item)
                logger.info(
                    f"⚠ 匹配到不可退税项：{tax_item['tax_code']}, 金额：{tax_item['amount']}, 退税额：{tax_item['negative_amount']}")

        if matched_not_refund_items:
            logger.info(f"共匹配到 {len(matched_not_refund_items)} 个不可退税项")
            # 计算不可退税总金额
            total_not_refund = sum(float(item['amount']) for item in matched_not_refund_items)
            logger.info(f"不可退税项总金额：{total_not_refund:.2f}")
        else:
            logger.info("未匹配到不可退税项")

    # 返回匹配的不可退税项列表
    return matched_not_refund_items, tax_items


def parse_commit_tax(exemption_code, ret_commit_tax_text):
    last_send_cmd = "WF{}&M"
    remark_info = ""
    # 解析 ret_commit_tax_text，提取所有<>中的数据
    if ret_commit_tax_text:
        # logger.info("REFUND INFORMATION <>数据解析")

        # 提取备注信息：TOTAL REFUND 及其后续内容，截取 WAIVER 之前的部分
        refund_match = re.search(r'(TOTAL REFUND.+?)(?:\n|$)', ret_commit_tax_text)
        if refund_match:
            remark_info = refund_match.group(1).strip()
            # 截取 WAIVER 之前的内容
            if 'WAIVER' in remark_info:
                remark_info = remark_info.split('WAIVER')[0].strip()
            logger.info(f"【GDS 全自动提交退票】提取到备注信息：{remark_info}")
        else:
            logger.warning("【GDS 全自动提交退票】未提取到 TOTAL REFUND 信息")

        bracket_contents = extract_bracket_contents(ret_commit_tax_text, "REFUND INFORMATION")

        # 按照要求填充数据：
        # 1. WAIVER 的<>（第 3 个，索引 2）需要填充 14 位豁免码
        # 2. REFUND 的<>（第 6 个，索引 5）需要替换为<X>

        # 假设 waiver_code 是 14 位豁免码，例如："ABC123456789XY"
        waiver_code = exemption_code

        # 构建替换映射
        replace_map = {}
        if len(bracket_contents) > 2:
            # WAIVER 位置（索引 2），填充 14 位豁免码，保持原有空格长度
            original_len = len(bracket_contents[2])
            filled_waiver = waiver_code.ljust(original_len) if original_len > len(waiver_code) else waiver_code[
                                                                                                    :original_len]
            replace_map[2] = filled_waiver

        # REFUND 位置（索引 5），替换为 X
        replace_map[5] = "X"

        # 格式化结果
        formatted_refund_result = format_bracket_result(bracket_contents, replace_map=replace_map)

        # logger.info(f"\n格式化结果：\n{formatted_refund_result}")
        last_send_cmd = last_send_cmd.replace("{}", formatted_refund_result)
    else:
        logger.error("未获取到 REFUND INFORMATION 文本")
    return last_send_cmd, remark_info


def check_refund_tax(ret_update_tax_detail_text, last_total_amount, all_matched_not_refund_items):
    lines = ret_update_tax_detail_text.split('\n')
    total_lines = []
    last_update_total_amount = 0
    for line in lines:
        # 匹配以 TOTAL 开头的行（可能前面有空格）
        if 'TOTAL' in line:
            total_lines.append(line)

    # logger.info(f"找到 修改税费之后的，{len(total_lines)} 个包含 TOTAL 的行")

    if total_lines:
        last_total_line = total_lines[-1]
        # logger.info(f"最后一个 TOTAL 行：{last_total_line}")
        amount_pattern = r'TOTAL\s+([\-]?\d+\.?\d*)'
        match = re.search(amount_pattern, last_total_line)

        if match:
            last_update_total_amount = match.group(1)
            logger.info(f"✓ 提取到 TOTAL 金额：{last_update_total_amount}")
        else:
            # 尝试更灵活的模式，匹配行末尾的数字
            flexible_pattern = r'([\-]?\d+\.?\d*)\s*$'
            match = re.search(flexible_pattern, last_total_line)
            if match:
                last_update_total_amount = match.group(1)
                logger.info(f"✓ 提取到 TOTAL 金额：{last_update_total_amount}")
            else:
                logger.error("✗ 未能从该行提取到金额")
                return False
    else:
        logger.error("✗ 未找到 TOTAL 行")
        return False

    # 计算税费差额，与 all_matched_not_refund_items 的所有不可退税相等，则表示金额正确
    if 'last_update_total_amount' in locals() and last_total_amount:
        # 计算更新后的总金额差异（取绝对值）
        tax_diff = abs(float(last_total_amount)) - abs(float(last_update_total_amount))

        # 计算所有不可退税项的总金额
        total_not_refund = sum(float(item['amount']) for item in all_matched_not_refund_items)

        logger.info(f"\n{'=' * 60}")
        logger.info(f"【税费验证】")
        logger.info(f"原总金额：{abs(float(last_total_amount)):.2f}")
        logger.info(f"更新后总金额：{abs(float(last_update_total_amount)):.2f}")
        logger.info(f"税费差额：{tax_diff:.2f}")
        logger.info(f"不可退税项总金额：{total_not_refund:.2f}")

        if abs(tax_diff - total_not_refund) < 0.01:
            logger.info(f"✓ 验证通过：税费差额等于不可退税项总金额")
            return True
        else:
            logger.warning(f"⚠ 验证失败：税费差额 ({tax_diff:.2f}) ≠ 不可退税项总金额 ({total_not_refund:.2f})")
            return False


def parse_not_refund_tax(token_json, all_matched_not_refund_items, all_tax_items, not_refund_tax_list,
                         page_num,
                         ret_update_tax_detail):
    ##最多处理3页的税费数据，防止死循环
    for i in range(3):
        # 处理当前页的税项。是否有修改过。有修改过的格式与没有修改进入修改页的格式不一样
        matched_not_refund_items, tax_items = process_tax_items(
            ret_update_tax_detail, not_refund_tax_list, page_num)

        ##所有的不可退税项加上当页的返回
        all_tax_items.append(tax_items)

        # 收集所有页的不可退税项
        if matched_not_refund_items:
            all_matched_not_refund_items.extend(matched_not_refund_items)

        send_update_tax_cmd = "WF{}&M"

        # 解析 修改页的数据
        # if matched_not_refund_items:
        logger.info("匹配到了不可退税项，TAX UPDATE <>数据解析")
        bracket_contents = extract_bracket_contents(ret_update_tax_detail, "TAX UPDATE")

        # 提取所有不可退税项的税种代码，用于快速匹配
        not_refund_codes = [item['tax_code'] for item in matched_not_refund_items]

        # 计算需要清空和替换的位置
        clear_indices = set()
        replace_map = {}

        # 循环处理每个<>数据，确定需要清空的位置
        for idx, content in enumerate(bracket_contents):
            should_clear = False

            # 如果是税种代码位置（奇数索引），检查是否在已匹配的不可退税列表中
            if idx % 2 == 1:  # 税种代码位置
                tax_code = content.strip()
                if tax_code in not_refund_codes:
                    should_clear = True
                    # logger.info(f"第{idx + 1}个位置：不可退税项 {tax_code} 将清空")

            # 如果是金额位置（偶数索引），检查下一个位置的税种代码是否是不可退税项
            next_tax_code = bracket_contents[idx + 1].strip() if idx + 1 < len(bracket_contents) else ""
            if idx % 2 == 0 and next_tax_code in not_refund_codes:  # 金额位置
                should_clear = True

            if should_clear:
                clear_indices.add(idx)

        # 格式化结果
        formatted_result = format_bracket_result(bracket_contents, clear_indices=clear_indices,
                                                 replace_map=replace_map)

        send_update_tax_cmd = send_update_tax_cmd.replace("{}", formatted_result)
        logger.info(f"发送的更新税费指令：{send_update_tax_cmd}")

        # 处理分页逻辑
        if len(tax_items) == 6:
            logger.info(f"当前页找到 {len(tax_items)} 个税项，准备翻页（第{page_num + 1}页）")

            # 构建完整的翻页指令，将第六项改为<A>
            send_next_update_tax_cmd = replace_last_bracket(send_update_tax_cmd, 6, '<A>')

            ret_update_tax_detail = send_gds_s_cmd(token_json, send_next_update_tax_cmd, 2)
            logger.warning(f"翻页结果：\n{ret_update_tax_detail}")
            time.sleep(1)
            page_num += 1

        else:
            logger.info(f"当前页共{len(tax_items)}个税项，已是最后一页")
            send_next_update_tax_cmd = replace_last_bracket(send_update_tax_cmd, 2, '<X>')
            ret_update_tax_detail = send_gds_s_cmd(token_json, send_next_update_tax_cmd, 2)
            logger.warning(f"确认清除不可退税项返回的结果：\n{ret_update_tax_detail}")
            break

    return ret_update_tax_detail


def replace_last_bracket(text, last_index=6, replacement='<A>'):
    """
    将文本中倒数第六个<>替换成指定内容

    Args:
        text: 要处理的文本
        replacement: 替换内容，默认<A>

    Returns:
        str: 替换后的文本
    """
    bracket_positions = [(m.start(), m.end()) for m in re.finditer(r'<[^>]*>', text)]

    if len(bracket_positions) >= last_index:
        second_last_start, second_last_end = bracket_positions[-last_index]
        text = text[:second_last_start] + replacement + text[second_last_end:]

    return text


def parse_ret_refund_ticket(response_text, expected_flights=None):
    """
    解析 GDS 响应文本
    - 统计< >的数量
    - 提取航线数据
    - 校验航线（如果提供了预期航线列表）
    - 生成指令模板

    Args:
        response_text: GDS 响应文本
        expected_flights: 预期的航线列表，格式如 [{"dep_code":"KWI","arr_code":"CDG","flight_no":"167","airline":"KU"}]
    """
    if not response_text:
        logger.error("响应为空")
        return None

    # 1. 统计< >的数量
    arrow_pattern = r'<\s*>'
    arrows = re.findall(arrow_pattern, response_text)
    arrow_count = len(arrows)

    logger.info(f"\n{'=' * 60}")
    logger.info(f"【GDS 响应分析】")
    logger.info(f"发现 < > 数量：{arrow_count}")

    # 2. 生成指令模板 WF< >< >< >< >&M
    # arrows_str = ' '.join(['< >'] * arrow_count)
    # cmd_template = f"WF{arrows_str}&M"
    # logger.info(f"生成的指令模板：{cmd_template}")

    # 3. 提取航线数据
    flight_data_list = []
    lines = response_text.split('\n')

    # 查找航班信息行（格式：序号 航司 航班号 舱位 日期 起降地 状态 < >）
    # 例如：1   KU  167   L 29MAR KWICDG     LPOKW           OK    < >
    #      1   KU  384   V 05MAR DELKWI     VL1INZRO        OK    < >
    #      2 X KU  545   V 05MAR KWICAI     VL1INZRO        OK    < > （带转机标记 X）
    #      3 O QR  401   O 04MAY AMMDOH     OJR9P6RE        OK    < > （带其他标记 O）
    # 修改：支持任意字母或无标记的中间字符 (?:[A-Z]\s+)? 匹配可选的字母 + 空格
    # 修改：描述字段支持包含斜杠等特殊字符，使用 (\S+) 匹配非空白字符
    flight_pattern = r'(\d+)\s+(?:[A-Z]\s+)?([A-Z0-9]{2})\s+(\d+)\s+([A-Z])\s+(\d+[A-Z]{3})\s+([A-Z]{6})\s+(\S+)\s+(OK|HL|KK|KL)\s+<\s*>'

    for line in lines:
        match = re.search(flight_pattern, line)
        if match:
            seq = match.group(1)  # 序号
            airline = match.group(2)  # 航司代码
            flight_no = match.group(3)  # 航班号
            class_code = match.group(4)  # 舱位
            flight_date = match.group(5)  # 日期
            city_pair = match.group(6)  # 起降城市对
            destination = match.group(7)  # 描述
            status = match.group(8)  # 状态

            # 转换日期格式为中文
            flight_date_chinese = convert_date_to_chinese(flight_date)

            dep_city = city_pair[:3]

            arr_city = city_pair[3:]

            flight_info = {
                '序号': seq,
                '航司': airline,
                '航班号': flight_no,
                '舱位': class_code,
                '日期': flight_date_chinese,
                '起飞地': dep_city,
                '目的地': arr_city,
                '状态': status
            }
            flight_data_list.append(flight_info)

    logger.info(f"共找到 {len(flight_data_list)} 条航线记录")

    # 4. 校验航线（如果提供了预期航线列表）
    validation_passed = True
    validated_flags = []  # 存储每个位置的验证结果：'R'表示通过，' '表示未匹配

    if expected_flights and len(expected_flights) > 0:
        # 遍历每条解析出的航线，与预期航线进行匹配
        for idx, flight in enumerate(flight_data_list):
            matched = False
            match_reason = ""

            # 在预期航线列表中查找匹配的航线
            for expected in expected_flights:
                # 校验航司、航班号、起飞地、目的地
                airline_match = flight['航司'] == expected.get('airline', '')
                flight_no_match = flight['航班号'] == expected.get('flight_no', '')
                dep_match = flight['起飞地'] == expected.get('dep_code', '')
                arr_match = flight['目的地'] == expected.get('arr_code', '')

                if airline_match and flight_no_match and dep_match and arr_match:
                    matched = True
                    match_reason = "✓ 完全匹配"
                    break

            if matched:
                validated_flags.append('R')  # 校验通过
            else:
                validated_flags.append(' ')  # 未匹配，使用空格
                validation_passed = False

        # 检查是否有预期航线未被匹配
        if len(flight_data_list) != len(expected_flights):
            logger.warning(
                f"⚠ 警告：解析出的航线数量 ({len(flight_data_list)}) 与预期航线数量 ({len(expected_flights)}) 不一致")
            validation_passed = False

        logger.info(f"校验结果：{'✓ 通过' if validation_passed else '✗ 失败'}")
    else:
        # 没有提供预期航线，默认全部标记为 '< >'
        validated_flags = [' '] * arrow_count

    if validation_passed == False:
        logger.error("未通过校验")
        return None

    # 5. 生成指令模板 WF<R> <R> <X> < > < >&M
    # 规则：前面是航线标记（R 或空格），最后三个固定是 <X> < > < >
    arrows_with_marks = []

    # 第一步：添加航线标记（根据实际匹配的航线数量）
    for i in range(len(validated_flags)):
        flag = validated_flags[i]
        if flag == 'R':
            arrows_with_marks.append('<R>')  # 校验通过
        else:
            arrows_with_marks.append('< >')  # 未匹配

    # 第二步：添加固定的最后三个标记 <X> < > < >
    # 确保总共有足够的箭头数量
    total_needed = len(validated_flags) + 3  # 航线数量 + 3 个固定标记

    # 如果解析出的箭头数量少于需要的数量，补充到足够数量
    while len(arrows_with_marks) < total_needed:
        # 倒数第三个位置是 X，最后两个是空格
        remaining = total_needed - len(arrows_with_marks)
        if remaining == 3:
            arrows_with_marks.append('<X>')  # 倒数第三个
        elif remaining == 2 or remaining == 1:
            arrows_with_marks.append('< >')  # 倒数第二和第一个

    # 如果实际箭头数量多于需要的数量，多余的保持空格
    for i in range(len(arrows_with_marks), arrow_count):
        arrows_with_marks.append('< >')

    arrows_str = ''.join(arrows_with_marks)  # 直接连接，不要空格
    generate_send_cmd = f"WF{arrows_str}&M"
    logger.info(f"生成的指令：{generate_send_cmd}")
    logger.info(f"航线数量：{len(validated_flags)}, 总标记数：{len(arrows_with_marks)}")
    return generate_send_cmd


##1 表示输入的指令，2 表示页面的输入。默认是 1
def send_gds_s_cmd(token_json, cmd, type=1):
    ret_value = ""
    ret_json = send_gds_s_cmd_get_json(token_json, cmd, type)
    if ret_json is None:
        logger.error("发送1S指令。返回数据为空！！！")
        return ret_value

    command_flow_json = ret_json.get("d.CommandFlow", {})
    # ret_command = command_flow_json.get("d.Command", "")
    # logger.info("执行返回的命令：\n" + ret_command)
    ret_data = command_flow_json.get("d.Data", [])
    for item in ret_data:
        ret_data_text = item.get("d.Screen", {}).get("d.Text", "")
        if ret_data_text != "":
            ret_value = ret_data_text
    return ret_value


def extract_bracket_contents(text, title="数据"):
    """
    提取文本中所有<>中的内容

    Args:
        text: 要解析的文本
        title: 标题名称，用于打印

    Returns:
        list: 包含所有<>内容的列表
    """
    if not text:
        logger.error(f"未获取到{title}文本")
        return []

    bracket_pattern = r'<([^>]*?)>'
    bracket_contents = re.findall(bracket_pattern, text)
    return bracket_contents


# 解析返回结果，统计< >数量和提取航线数据
def parse_ret_wfrn_ticket(refund_order_sub_type, ret_wfrn_ticket, no_refund_tax_list, refund_tax_total=None):
    """
    解析 WFRN 退票返回结果，处理不可退税项

    Args:
        refund_order_sub_type: 退票类型（taxRefundOnly表示仅退税）
        ret_wfrn_ticket: WFRN 指令返回的结果文本
        no_refund_tax_list: 不可退税项列表
        refund_tax_total: 预期的退税总金额（从 refund_entity 传入）

    Returns:
        str: 生成的 WF 指令，如果失败则返回 None
    """
    if not ret_wfrn_ticket:
        logger.error("WFRN 返回结果为空")
        return None

    logger.info(f"开始解析 WFRN 返回结果，配置的不可退税项列表：{no_refund_tax_list}")

    # 提取所有<>中的内容
    bracket_contents = extract_bracket_contents(ret_wfrn_ticket, "EXCH TAX INFO")

    if not bracket_contents:
        logger.warning("未找到任何 <> 数据")
        return None

    logger.info(f"共找到 {len(bracket_contents)} 个 <> 位置")

    # 匹配税项数据（格式：<      6.02>  <YR>）
    # 偶数索引是金额，奇数索引是税码
    matched_not_refund_items = []

    for idx in range(0, len(bracket_contents) - 1, 2):  # 步长为2，每次处理一对（金额+税码）
        amount_content = bracket_contents[idx].strip()
        tax_code_content = bracket_contents[idx + 1].strip()

        # 检查是否为有效的税项（金额和税码都不为空）
        if amount_content and tax_code_content:
            # 检查税码是否在不可退税项列表中
            if tax_code_content in no_refund_tax_list:
                matched_not_refund_items.append({
                    'amount_index': idx,
                    'tax_code_index': idx + 1,
                    'tax_code': tax_code_content,
                    'amount': amount_content
                })
                logger.info(f"⚠ 匹配到不可退税项：位置{idx}/{idx + 1}, 税码={tax_code_content}, 金额={amount_content}")

    logger.info(f"共匹配到 {len(matched_not_refund_items)} 个不可退税项")

    # 计算需要清空的位置（金额和税码都需要清空）
    clear_indices = set()

    # 如果不是仅退税类型，且有传入金额，则需要根据金额差值处理
    if refund_order_sub_type != 'taxRefundOnly' and refund_tax_total is not None:
        logger.info(f"【GDS 全自动提交退票】退票类型不是仅退税，开始根据传入金额 {refund_tax_total} 处理不可退税项")

        for item in matched_not_refund_items:
            tax_code = item['tax_code']
            original_amount_str = item['amount']
            amount_index = item['amount_index']
            tax_code_index = item['tax_code_index']

            try:
                # 解析原始金额
                original_amount = float(original_amount_str)
                # 解析传入的退款总金额
                refund_total = float(refund_tax_total)
                # 计算差值
                diff = original_amount - refund_total

                logger.info(f"⚠ 不可退税项 {tax_code}：原始金额={original_amount}, 传入金额={refund_total}, 差值={diff}")

                if diff == 0:
                    # 差值为0，删除这一项（清空金额和税码）
                    logger.info(f"✓ 不可退税项 {tax_code} 差值为0，删除该项")
                    clear_indices.add(amount_index)
                    clear_indices.add(tax_code_index)
                else:
                    # 差值不为0，填写差值金额，保留税码
                    logger.info(f"✓ 不可退税项 {tax_code} 差值不为0，使用差值 {diff} 作为新金额")
                    # 将差值存储到 replace_map 中，用于后续格式化
                    if 'replace_map' not in locals():
                        replace_map_temp = {}
                    replace_map_temp[amount_index] = str(diff)
                    # 注意：不清空 tax_code_index，保留税码
            except Exception as e:
                logger.error(f"✗ 处理不可退税项 {tax_code} 时出错：{e}，使用默认清空逻辑")
                clear_indices.add(amount_index)
                clear_indices.add(tax_code_index)

        # 如果有需要替换的金额，使用 replace_map
        if 'replace_map_temp' in locals() and replace_map_temp:
            replace_map = replace_map_temp
        else:
            replace_map = {}
    else:
        # 仅退税类型或未传入金额，保持现有流程：清空所有匹配的不可退税项
        logger.info(f"【GDS 全自动提交退票】退票类型为仅退税或未传入金额，清空所有匹配的不可退税项")
        for item in matched_not_refund_items:
            clear_indices.add(item['amount_index'])
            clear_indices.add(item['tax_code_index'])
        replace_map = {}

    ##替换倒数第二个的<>为<X>进入到下一步
    replace_map[len(bracket_contents) - 2] = "X"
    # 格式化结果，将匹配的税项清空或替换
    formatted_result = format_bracket_result(bracket_contents, clear_indices=clear_indices, replace_map=replace_map)

    # 格式化结果
    send_cmd = f"WF{formatted_result}&M"
    logger.info(f"清除不可退税项后生成的指令：{send_cmd}")

    return send_cmd


def parse_place_tpe_text(ret_place_tpe_text, refund_tax_total=None):
    """
    解析 WFRR COMPARISON SUMMARY 返回结果，校验总金额并生成最终指令

    Args:
        ret_place_tpe_text: WFRR 指令返回的结果文本
        refund_tax_total: 预期的退税总金额（从 refund_entity 传入）

    Returns:
        str: 生成的 WF 指令，如果失败则返回 None
    """
    if not ret_place_tpe_text:
        logger.error("WFRR 返回结果为空")
        return None

    logger.info(f"开始解析 WFRR COMPARISON SUMMARY 返回结果")

    # 提取所有<>中的内容
    bracket_contents = extract_bracket_contents(ret_place_tpe_text, "COMPARISON SUMMARY")

    if not bracket_contents:
        logger.warning("未找到任何 <> 数据")
        return None

    logger.info(f"共找到 {len(bracket_contents)} 个 <> 位置")

    # 解析 TOTAL 金额（格式：TOTAL       -14.02）
    total_pattern = r'TOTAL\s+([\-]?\d+\.?\d*)'
    matches = re.findall(total_pattern, ret_place_tpe_text)

    if not matches:
        logger.error("未能解析到 TOTAL 金额")
        return None

    # 取最后一个 TOTAL 作为最终总金额
    place_tpe_total = float(matches[-1])
    logger.info(f"解析到 WFRR TOTAL 金额：{place_tpe_total}")

    # 校验总金额是否与预期一致（使用绝对值比较，因为GDS返回的可能是负数）
    if refund_tax_total is not None:
        expected_total = float(refund_tax_total)
        # 使用绝对值进行比较，因为退票金额在GDS中可能以负数表示
        if abs(abs(place_tpe_total) - abs(expected_total)) < 0.01:
            logger.info(f"✓ 总金额校验通过：WFRR返回={place_tpe_total}, 预期={expected_total}")

            # 替换第一个<>为0，第三个<>为X
            replace_map = {}
            if len(bracket_contents) >= 3:
                replace_map[0] = '0'  # 第一个<>替换为0
                replace_map[2] = 'X'  # 第三个<>替换为X
                logger.info(f"替换规则：第1个<>='0', 第3个<>='X'")
            else:
                logger.warning(f"<>数量不足3个，无法执行替换规则")

            # 格式化结果
            formatted_result = format_bracket_result(bracket_contents, replace_map=replace_map)
            send_cmd = f"WF{formatted_result}&M"
            logger.info(f"生成的最终指令：{send_cmd}")
            return send_cmd
        else:
            logger.error(
                f"✗ 总金额校验失败！WFRR返回={place_tpe_total}, 预期={expected_total}, "
                f"差值={abs(abs(place_tpe_total) - abs(expected_total)):.2f}")
            return None
    else:
        logger.warning("未提供 refund_tax_total 参数，跳过金额校验")
        # 即使没有校验，也执行替换规则
        replace_map = {}
        if len(bracket_contents) >= 3:
            replace_map[0] = '0'
            replace_map[2] = 'X'

        formatted_result = format_bracket_result(bracket_contents, replace_map=replace_map)
        send_cmd = f"WF{formatted_result}&M"
        logger.info(f"生成的最终指令（未校验）：{send_cmd}")
        return send_cmd


def parse_check_ticket_text(check_ticket_res):
    """
    解析 WFR 退票指令返回结果，识别航线行<>和操作按钮<>，生成确认指令

    规则：
      - 航线行（包含 FLT/BK/DATE 等字段）的 <> 替换为 <R>
      - 倒数第三个 <>（通常是 NEXT 按钮）替换为 <X>

    Args:
        check_ticket_res: WFR 指令返回的结果文本

    Returns:
        str: 生成的 WF 指令，如果失败则返回 None
    """
    if not check_ticket_res:
        logger.error("WFR 返回结果为空")
        return None

    logger.info(f"开始解析 WFR 退票返回结果")

    # 按行拆分文本
    lines = check_ticket_res.split('\n')

    # 用正则定位每个 <> 所在的行索引和该行中的位置
    bracket_pattern = re.compile(r'<([^>]*?)>')
    bracket_info = []  # [(line_idx, match_obj), ...]

    for line_idx, line in enumerate(lines):
        for match in bracket_pattern.finditer(line):
            bracket_info.append((line_idx, match))

    total_count = len(bracket_info)
    logger.info(f"共找到 {total_count} 个 <> 位置")

    if total_count == 0:
        logger.warning("未找到任何 <> 数据")
        return None

    # --- 判断哪些 <> 在 OK 后面（航线行） ---
    flight_bracket_indices = set()

    for line_idx, match in bracket_info:
        line_text = lines[line_idx]
        # 同一行中 OK 后面跟着 <>，则为航线行
        if re.search(r'OK\s+<[^>]*>', line_text):
            flight_bracket_indices.add(bracket_info.index((line_idx, match)))

    logger.info(f"检测到 {len(flight_bracket_indices)} 个航线行 <>，位置索引：{sorted(flight_bracket_indices)}")

    # --- 构建替换规则 ---
    replace_map = {}

    # 规则1：航线行的 <> 全部替换为 R
    for idx in flight_bracket_indices:
        replace_map[idx] = 'R'
    logger.info(f"航线行替换规则：{sorted(flight_bracket_indices)} → <R>")

    # 规则2：倒数第三个 <> 替换为 X（通常是 NEXT 按钮）
    if total_count >= 3:
        third_last_idx = total_count - 3
        replace_map[third_last_idx] = 'X'
        logger.info(f"倒数第三个 <>（索引 {third_last_idx}）→ <X>")

    # 提取所有 <> 内容用于 format_bracket_result
    bracket_contents = extract_bracket_contents(check_ticket_res, "WFR退票")

    # 格式化结果
    formatted_result = format_bracket_result(bracket_contents, replace_map=replace_map)
    send_cmd = f"WF{formatted_result}&M"
    logger.info(f"生成的最终指令：{send_cmd}")
    return send_cmd


def parse_comparision_summary_text(ret_comparision_summary_text):
    """
    解析 WFR REFUND INFORMATION 返回结果，替换REFUND行后面的第一个<>为X

    Args:
        ret_comparision_summary_text: WFR 指令返回的结果文本

    Returns:
        str: 生成的 WF 指令，如果失败则返回 None
    """
    if not ret_comparision_summary_text:
        logger.error("WFR REFUND INFORMATION 返回结果为空")
        return None

    logger.info(f"开始解析 WFR REFUND INFORMATION 返回结果")

    # 提取所有<>中的内容
    bracket_contents = extract_bracket_contents(ret_comparision_summary_text, "REFUND INFORMATION")

    if not bracket_contents:
        logger.warning("未找到任何 <> 数据")
        return None

    logger.info(f"共找到 {len(bracket_contents)} 个 <> 位置")

    # 查找最后一行以"REFUND"开头且包含<>的行，并定位该行的第一个<>在所有<>中的索引位置
    replace_map = {}
    lines = ret_comparision_summary_text.split('\n')

    # 从后往前查找，找到最后一行以REFUND开头的行
    refund_line_index = -1
    for i in range(len(lines) - 1, -1, -1):
        line = lines[i].strip()
        # 检查该行是否以REFUND开头（去除前导空格后）
        if line.upper().startswith('REFUND'):
            # 检查该行是否包含<>
            bracket_pattern = r'<([^>]*?)>'
            line_brackets = re.findall(bracket_pattern, lines[i])
            if line_brackets:
                refund_line_index = i
                break

    if refund_line_index >= 0:
        # 计算REFUND行第一个<>的全局索引
        refund_bracket_index = 0
        temp_index = 0
        for i, line in enumerate(lines):
            bracket_pattern = r'<([^>]*?)>'
            line_brackets = re.findall(bracket_pattern, line)

            if i == refund_line_index and line_brackets:
                # 这就是目标REFUND行，第一个<>的索引就是当前的temp_index
                refund_bracket_index = temp_index
                replace_map[refund_bracket_index] = 'X'
                logger.info(f"替换规则：REFUND行的第一个<>(索引{refund_bracket_index})='X'")
                break

            temp_index += len(line_brackets)
    else:
        logger.warning(f"未找到以REFUND开头且包含<>的行")

    # 格式化结果
    formatted_result = format_bracket_result(bracket_contents, replace_map=replace_map)
    send_cmd = f"WF{formatted_result}&M"
    logger.info(f"生成的最终指令：{send_cmd}")

    return send_cmd


def format_bracket_result(bracket_contents, clear_indices=None, replace_map=None):
    """
    格式化<>数据结果

    Args:
        bracket_contents: <>内容列表
        clear_indices: 需要清空的索引位置列表（替换为相同长度的空格）
        replace_map: 替换映射字典 {索引：替换内容}

    Returns:
        str: 格式化后的字符串
    """
    result_parts = []

    for idx, content in enumerate(bracket_contents):
        if replace_map and idx in replace_map:
            # 使用指定的替换内容
            result_parts.append(f"<{replace_map[idx]}>")
        elif clear_indices and idx in clear_indices:
            # 清空为相同长度的空格
            result_parts.append(f"<{' ' * len(content)}>")
        else:
            # 保持原样
            result_parts.append(f"<{content}>")

    return ''.join(result_parts)


# 解析返回结果，统计< >数量和提取航线数据
def parse_gds_response(response_text, expected_flights=None):
    """
    解析 GDS 响应文本
    - 统计< >的数量
    - 提取航线数据
    - 校验航线（如果提供了预期航线列表）
    - 生成指令模板

    Args:
        response_text: GDS 响应文本
        expected_flights: 预期的航线列表，格式如 [{"dep_code":"KWI","arr_code":"CDG","flight_no":"167","airline":"KU"}]
    """
    if not response_text:
        print("响应为空")
        return None

    # 1. 统计< >的数量
    import re
    arrow_pattern = r'<\s*>'
    arrows = re.findall(arrow_pattern, response_text)
    arrow_count = len(arrows)

    print(f"\n{'=' * 60}")
    logger.info(f"\n{'=' * 60}")
    print(f"【GDS 响应分析】")
    logger.info(f"【GDS 响应分析】")
    print(f"{'=' * 60}")
    logger.info(f"{'=' * 60}")
    print(f"发现 < > 数量：{arrow_count}")
    logger.info(f"发现 < > 数量：{arrow_count}")

    # 2. 生成指令模板 WF< >< >< >< >&M
    arrows_str = ' '.join(['< >'] * arrow_count)
    cmd_template = f"WF{arrows_str}&M"
    print(f"生成的指令模板：{cmd_template}")
    logger.info(f"生成的指令模板：{cmd_template}")

    # 3. 提取航线数据
    flight_data_list = []
    lines = response_text.split('\n')

    # 查找航班信息行（格式：序号 航司 航班号 舱位 日期 起降地 状态 < >）
    # 例如：1   KU  167   L 29MAR KWICDG     LPOKW           OK    < >
    #      1   KU  384   V 05MAR DELKWI     VL1INZRO        OK    < >
    #      2 X KU  545   V 05MAR KWICAI     VL1INZRO        OK    < > （带转机标记 X）
    flight_pattern = r'(\d+)\s+(?:X\s+)?([A-Z0-9]{2})\s+(\d+)\s+([A-Z])\s+(\d+[A-Z]{3})\s+([A-Z]{6})\s+([A-Z0-9]+)\s+(OK|HL|KK|KL)\s+<\s*>'

    for line in lines:
        match = re.search(flight_pattern, line)
        if match:
            seq = match.group(1)  # 序号
            airline = match.group(2)  # 航司代码
            flight_no = match.group(3)  # 航班号
            class_code = match.group(4)  # 舱位
            flight_date = match.group(5)  # 日期
            city_pair = match.group(6)  # 起降城市对
            destination = match.group(7)  # 描述
            status = match.group(8)  # 状态

            # 转换日期格式为中文
            flight_date_chinese = convert_date_to_chinese(flight_date)

            dep_city = city_pair[:3]

            arr_city = city_pair[3:]

            flight_info = {
                '序号': seq,
                '航司': airline,
                '航班号': flight_no,
                '舱位': class_code,
                '日期': flight_date_chinese,
                '起飞地': dep_city,
                '目的地': arr_city,
                '状态': status
            }
            flight_data_list.append(flight_info)

            logger.info(f"\n【航线 {seq}】")
            logger.info(f"  航司：{airline}")
            logger.info(f"  航班号：{flight_no}")
            logger.info(f"  舱位：{class_code}")
            logger.info(f"  日期：{flight_date_chinese}")
            logger.info(f"  航线：{dep_city} -> {arr_city}")
            logger.info(f"  状态：{status}")

    print(f"\n共找到 {len(flight_data_list)} 条航线记录")
    logger.info(f"\n共找到 {len(flight_data_list)} 条航线记录")

    # 4. 校验航线（如果提供了预期航线列表）
    validation_passed = True
    validated_flags = []  # 存储每个位置的验证结果：'R'表示通过，' '表示未匹配

    if expected_flights and len(expected_flights) > 0:
        print(f"\n【航线校验】")
        logger.info(f"\n【航线校验】")
        print(f"{'=' * 60}")
        logger.info(f"{'=' * 60}")
        print(f"预期航线数量：{len(expected_flights)}")
        logger.info(f"预期航线数量：{len(expected_flights)}")

        # 遍历每条解析出的航线，与预期航线进行匹配
        for idx, flight in enumerate(flight_data_list):
            matched = False
            match_reason = ""

            # 在预期航线列表中查找匹配的航线
            for expected in expected_flights:
                # 校验航司、航班号、起飞地、目的地
                airline_match = flight['航司'] == expected.get('airline', '')
                flight_no_match = flight['航班号'] == expected.get('flight_no', '')
                dep_match = flight['起飞地'] == expected.get('dep_code', '')
                arr_match = flight['目的地'] == expected.get('arr_code', '')

                if airline_match and flight_no_match and dep_match and arr_match:
                    matched = True
                    match_reason = "✓ 完全匹配"
                    break

            if matched:
                validated_flags.append('R')  # 校验通过
                logger.info(
                    f"航线 {idx + 1}: {flight['航司']}{flight['航班号']} {flight['起飞地']}->{flight['目的地']} {match_reason}")
            else:
                validated_flags.append(' ')  # 未匹配，使用空格
                logger.info(
                    f"航线 {idx + 1}: {flight['航司']}{flight['航班号']} {flight['起飞地']}->{flight['目的地']} ✗ 未找到匹配的预期航线")
                validation_passed = False

        # 检查是否有预期航线未被匹配
        if len(flight_data_list) != len(expected_flights):
            print(f"⚠ 警告：解析出的航线数量 ({len(flight_data_list)}) 与预期航线数量 ({len(expected_flights)}) 不一致")
            validation_passed = False

        print(f"\n校验结果：{'✓ 通过' if validation_passed else '✗ 失败'}")
        print(f"{'=' * 60}\n")
    else:
        # 没有提供预期航线，默认全部标记为 '< >'
        validated_flags = [' '] * arrow_count

    # 5. 生成指令模板 WF<R> <R> <X> < > < >&M
    # 规则：前面是航线标记（R 或空格），最后三个固定是 <X> < > < >
    arrows_with_marks = []

    # 第一步：添加航线标记（根据实际匹配的航线数量）
    for i in range(len(validated_flags)):
        flag = validated_flags[i]
        if flag == 'R':
            arrows_with_marks.append('<R>')  # 校验通过
        else:
            arrows_with_marks.append('< >')  # 未匹配

    # 第二步：添加固定的最后三个标记 <X> < > < >
    # 确保总共有足够的箭头数量
    total_needed = len(validated_flags) + 3  # 航线数量 + 3 个固定标记

    # 如果解析出的箭头数量少于需要的数量，补充到足够数量
    while len(arrows_with_marks) < total_needed:
        # 倒数第三个位置是 X，最后两个是空格
        remaining = total_needed - len(arrows_with_marks)
        if remaining == 3:
            arrows_with_marks.append('<X>')  # 倒数第三个
        elif remaining == 2 or remaining == 1:
            arrows_with_marks.append('< >')  # 倒数第二和第一个

    # 如果实际箭头数量多于需要的数量，多余的保持空格
    for i in range(len(arrows_with_marks), arrow_count):
        arrows_with_marks.append('< >')

    arrows_str = ''.join(arrows_with_marks)  # 直接连接，不要空格
    cmd_template = f"WF{arrows_str}&M"
    logger.info(f"生成的指令模板：{cmd_template}")
    logger.info(f"校验标记详情：{validated_flags}")
    logger.info(f"箭头标记详情：{arrows_with_marks}")
    logger.info(f"航线数量：{len(validated_flags)}, 总标记数：{len(arrows_with_marks)}")

    logger.info(f"{'=' * 60}\n")

    return cmd_template


def convert_date_to_chinese(date_str):
    """
    将日期格式从 29MAR 转换为 3 月 29 日
    """
    if not date_str:
        return date_str

    # 匹配日期格式：数字 + 3 个字母的月份缩写
    match = re.match(r'(\d+)([A-Z]{3})', date_str)
    if match:
        day = match.group(1)
        month_en = match.group(2)
        month_cn = month_map.get(month_en, month_en)
        return f"{month_cn}{day}日"
    return date_str


def sabre_login():
    """
    Sabre GDS 登录流程
    Returns:
        bool: 登录是否成功
    """

    try:
        session.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
            "Accept-Encoding": "gzip, deflate, br, zstd",
            "Content-Type": "application/x-www-form-urlencoded",
            "Cache-Control": "max-age=0",
            "sec-ch-ua": "\"Chromium\";v=\"148\", \"Google Chrome\";v=\"148\", \"Not/A)Brand\";v=\"99\"",
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": "\"Windows\"",
            "sec-ch-ua-platform-version": "\"15.0.0\"",
            "Upgrade-Insecure-Requests": "1",
            "Origin": "https://accounts.havail.sabre.com",
            "Sec-Fetch-Site": "same-origin",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-User": "?1",
            "Sec-Fetch-Dest": "document",
            "Referer": "https://accounts.havail.sabre.com/login/agent?goto=https%3A%2F%2Fsrw.sabre.com%2Flogin%2Flogin.html%3Fts%3D54fa615-srse",
            "Accept-Language": "zh-CN,zh;q=0.9"
        }
        logger.info("【Sabre 登录】开始执行登录流程...")

        url = "https://srw.sabre.com/26.4.10/"
        params = {
            "ts": "54fa615-srse"
        }
        session.get(url, params=params)

        url = "https://accounts.havail.sabre.com/login/agent"
        params = {
            "goto": "https://srw.sabre.com/login/login.html?ts=54fa615-srse",
            "force": "true",
            "useKopis": "true"
        }
        response = session.get(url, params=params)

        # 解析返回的 text 获取_csrf 的值
        csrf_pattern = r'<input\s+type="hidden"\s+name="_csrf"\s+value="([^"]*)"'
        csrf_match = re.search(csrf_pattern, response.text)
        csrf_token = ""
        if csrf_match:
            csrf_token = csrf_match.group(1)
            logger.info(f"【Sabre 登录】获取到 CSRF Token: {csrf_token}")
        else:
            logger.error("【Sabre 登录】未找到 _csrf 值")
            return False

        # 步骤 2: 提交登录表单
        url = "https://accounts.havail.sabre.com/login"
        data = {
            "_csrf": csrf_token,
            "goto": "https://srw.sabre.com/login/login.html?ts=54fa615-srse",
            "RelayState": "",
            "siteId": SABRE_LOGIN_CONFIG["siteId"],
            "view": "agent",
            "mfaEnroll": "false",
            "userId": SABRE_LOGIN_CONFIG["userId"],
            "password": SABRE_LOGIN_CONFIG["password"],
            "group": SABRE_LOGIN_CONFIG["group"]
        }
        response = session.post(url, data=data)

        # 解析返回的 text 获取 redirectUrl 的值

        # <input type="hidden" value="00ECPkFV9bZU59M9Cxp-b78xRmmgH4bzdCTVzRAOdM" name="stateToken" id="stateToken"/>
        # <input type="hidden" value="https://sabre-ts.okta.com" name="tenantUrl" id="tenantUrl"/>
        # <input type="hidden" value="https://sabre-ts.okta.com/oauth2/default/v1/authorize?client_id=0oa7rnibifogaYBz9697&amp;response_type=id_token token&amp;response_mode=fragment&amp;scope=openid&amp;redirect_uri=https://accounts.havail.sabre.com/authn/oidc/callback&amp;state=https%3A%2F%2Fsrw.sabre.com%2F26.3.4%2F..%2Flogin%2Findex.html%3Fts%3D1775027755483%26lang%3Den_US&amp;nonce=b3zh2pR2tQTItqKjYzFDiQ" name="mfaSuccessUri" id="mfaSuccessUri"/>
        # <input type="hidden" value="/logout" name="mfaErrorUri" id="mfaErrorUri"/>

        ###TODO 还需要获取一个&sessionToken=20111WeQTg50ySO9jCBSHo4HJikNgacyAYvkgQ456gAkSgvrL79nKTg 才能登录

        redirect_url_pattern = r'<input\s+type="hidden"\s+value="([^"]+)"\s+name="mfaSuccessUri"'
        redirect_url_match = re.search(redirect_url_pattern, response.text)
        redirect_url = ""
        if redirect_url_match:
            redirect_url = redirect_url_match.group(1)
            logger.info(f"【Sabre 登录】获取到 Redirect URL: {redirect_url}")
        else:
            logger.error("【Sabre 登录】未找到 redirectUrl")
            return False

        state_token_pattern = r'<input\s+type="hidden"\s+value="([^"]+)"\s+name="stateToken"'
        state_token_match = re.search(state_token_pattern, response.text)
        state_token = ""
        if state_token_match:
            state_token = state_token_match.group(1)
            logger.info(f"【Sabre 登录】获取到 state_token: {state_token}")
        else:
            logger.error("【Sabre 登录】未找到 state_token")
            return False

        logger.info(f"state_token={state_token}")

        ##
        introspect_url = "https://sabre-ts.okta.com/api/v1/authn/introspect"

        data = {
            "stateToken": state_token
        }

        _header = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36",
            "Accept": "application/json",
            "Accept-Encoding": "gzip, deflate, br, zstd",
            "Content-Type": "application/json",
            "sec-ch-ua-platform": "\"Windows\"",
            "accept-language": "en",
            "sec-ch-ua": "\"Chromium\";v=\"148\", \"Google Chrome\";v=\"148\", \"Not/A)Brand\";v=\"99\"",
            "sec-ch-ua-mobile": "?0",
            "x-okta-user-agent-extended": "okta-auth-js/7.0.1 okta-signin-widget-7.15.1",
            "sec-ch-ua-platform-version": "\"15.0.0\"",
            "origin": "https://accounts.havail.sabre.com",
            "sec-fetch-site": "cross-site",
            "sec-fetch-mode": "cors",
            "sec-fetch-dest": "empty",
            "sec-fetch-storage-access": "none",
            "referer": "https://accounts.havail.sabre.com/",
            "priority": "u=1, i"
        }
        data = json.dumps(data, separators=(',', ':'))
        introspect_response = session.post(introspect_url, headers=_header, data=data)
        if introspect_response.status_code != 200:
            logger.error("【Sabre 登录】调用introspect接口失败")
            return False

        introspect_json = introspect_response.json()
        verify_url = introspect_json.get("_embedded", {}).get("factors", [])[0].get("_links", {}).get("verify", {}).get(
            "href", "")
        if verify_url == "":
            logger.error(f"获取校验URL失败！！！ret_json={introspect_json}")
            return False
        logger.info(f"获取校验url={verify_url}")

        params = {
            "rememberDevice": "false"
        }

        ##getOTP秘钥
        otp = get_OTP(SABRE_LOGIN_CONFIG["secret"])

        data = {
            "passCode": otp,
            "stateToken": state_token
        }

        data = json.dumps(data, separators=(',', ':'))
        verify_response = session.post(verify_url, headers=_header, params=params, data=data)

        if verify_response.status_code != 200:
            logger.error("【Sabre 登录】 OTP校验失败状态码不正确！！！")
            return False

        session_token = verify_response.json().get("sessionToken", "")
        if session_token == "":
            logger.error("【Sabre 登录】 sessionToken为空！！！")
            return False

        replace_redirect_url = redirect_url.replace(" ", "%20")
        replace_redirect_url = replace_redirect_url.replace("&amp;", "&")
        replace_redirect_url = replace_redirect_url + "&sessionToken=" + session_token
        logger.info(f"最终访问的登录url:{replace_redirect_url}")
        # 步骤 3: 访问 redirectUrl 获取 id_token 和 access_token
        response = session.get(replace_redirect_url, allow_redirects=False)
        if response.status_code != 302:
            logger.error(f"【Sabre 登录】未收到 302 重定向响应，状态码：{response.status_code}")
            return False

        location = response.headers.get('Location')
        # logger.info(f"【Sabre 登录】Location: {location}")

        # 截取 fragment 部分
        fragment = location.split('#')[1] if '#' in location else ""

        # 解析 id_token
        id_token_pattern = r'id_token=([^&]+)'
        id_token_match = re.search(id_token_pattern, fragment)
        id_token = id_token_match.group(1) if id_token_match else ""
        logger.info(f"【Sabre 登录】获取到 ID Token")

        # 解析 access_token
        access_token_pattern = r'access_token=([^&]+)'
        access_token_match = re.search(access_token_pattern, fragment)
        access_token = access_token_match.group(1) if access_token_match else ""
        logger.info(f"【Sabre 登录】获取到 Access Token")

        # 步骤 4: 获取第二个 CSRF token
        url_value = location.split('#')[0]
        ret_response = session.get(url_value)
        ret_text = ret_response.text

        csrf_pattern = r'<input\s+type="hidden"\s+name="_csrf"\s+value="([^"]*)"'
        csrf_match = re.search(csrf_pattern, ret_text)
        csrf_token = ""
        if csrf_match:
            csrf_token = csrf_match.group(1)
            logger.info(f"【Sabre 登录】获取到第二个 CSRF Token")
        else:
            logger.error("【Sabre 登录】未找到第二个 _csrf 值")
            return False

        # 步骤 5: 设置 session
        setup_url = "https://accounts.havail.sabre.com/authn/oidc/session/setup"

        headers = {
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Content-Type": "application/x-www-form-urlencoded",
            "Origin": "https://accounts.havail.sabre.com",
            "Pragma": "no-cache",
            "Referer": "https://accounts.havail.sabre.com/authn/oidc/callback",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "same-origin",
            "Upgrade-Insecure-Requests": "1",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36",
            "sec-ch-ua": "\"Chromium\";v=\"146\", \"Not-A.Brand\";v=\"24\", \"Google Chrome\";v=\"146\"",
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": "\"Windows\"",
            "sec-ch-ua-platform-version": "\"15.0.0\""
        }

        data = {
            "_csrf": csrf_token,
            "id_token": id_token,
            "access_token": access_token,
            "token_type": "Bearer",
            "expires_in": "46800",
            "scope": "openid",
            "state": "https%3A%2F%2Fsrw.sabre.com%2Flogin%2Flogin.html%3Fts%3D0dddcd2-srse"
        }
        ret_response = session.post(setup_url, headers=headers, data=data, allow_redirects=False)

        # 步骤 6: 从 Set-Cookie 中提取 SabrePRODATK
        if ret_response.status_code == 302:
            set_cookie = ret_response.headers.get('Set-Cookie')
            if set_cookie:
                sabre_prodatk_pattern = r'SabrePRODATK=([^;]+)'
                sabre_prodatk_match = re.search(sabre_prodatk_pattern, set_cookie)

                if sabre_prodatk_match:
                    login_token = sabre_prodatk_match.group(1)
                    LAST_LOGIN_TIME = time.time()
                    logger.info(f"【Sabre 登录】获取到 login_token成功！！login_token={login_token}")

                    # 清除终端会话
                    clear_terminal_session(login_token)
                    last_token = get_current_session_token(login_token)
                    logger.info(f"【Sabre 登录】登录成功！！获取到最终的last_token={last_token}")
                    if last_token:
                        logger.info(f"【Sabre 登录】获取到登录窗口的凭证：{last_token}")
                        # 将 login_token 和 last_token 以 JSON 格式保存到 Redis，过期时间 3 小时
                        save_token_to_redis(login_token, last_token)
                    else:
                        logger.warning(f"【Sabre 登录】未能获取到登录窗口的凭证")
                    return True
                else:
                    logger.error("【Sabre 登录】未在 Set-Cookie 中找到 SabrePRODATK")
                    return False
            else:
                logger.error("【Sabre 登录】未收到 Set-Cookie 头")
                return False
        else:
            logger.error(f"【Sabre 登录】未收到 302 重定向响应，状态码：{ret_response.status_code}")
            return False

    except Exception as e:
        logger.error(f"【Sabre 登录】登录失败，异常：{str(e)}")
        return False


def clear_terminal_session(token):
    """
    清除终端会话
    """

    try:
        headers = {
            "accept": "*/*",
            "accept-language": "zh-CN,zh;q=0.9",
            "application-id": "SWS1:SBR-SRWWEB:336767046f",
            "authorization": f"Bearer {token}",
            "cache-control": "no-cache",
            "origin": "https://srw.sabre.com",
            "pragma": "no-cache",
            "priority": "u=1, i",
            "referer": "https://srw.sabre.com/",
            "sec-ch-ua": "\"Chromium\";v=\"146\", \"Not-A.Brand\";v=\"24\", \"Google Chrome\";v=\"146\"",
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": "\"Windows\"",
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-site",
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36"
        }
        url = "https://api.platform.sabre.com/v1/srs/ntn/edgews/TaClearServlet"
        params = {
            "cmd": "clearAndTerminate",
            "lniata": "DF2F7F"
        }
        response = session.get(url, headers=headers, params=params)
        logger.info(f"【清除会话】清除终端会话完成")
    except Exception as e:
        logger.error(f"【清除会话】清除会话失败：{str(e)}")


def save_token_to_redis(login_token, last_token):
    """
    将 login_token 和 last_token 以 JSON 格式保存到 Redis
    Args:
        login_token: 登录凭证 token
        last_token: 会话 token
    Returns:
        bool: 是否保存成功
    """
    try:
        redis_client = RedisClient.instance()
        token_data = {
            "login_token": login_token,
            "last_token": last_token
        }
        redis_client.set_value(
            SABRE_TOKEN_REDIS_KEY,
            json.dumps(token_data),
            ex=SABRE_TOKEN_EXPIRE_SECONDS
        )
        logger.info(f"【Redis】成功将 token 保存到 Redis，过期时间：{SABRE_TOKEN_EXPIRE_SECONDS}秒")
        return True
    except Exception as e:
        logger.error(f"【Redis】保存 token 失败：{str(e)}")
        return False


def update_last_token(new_last_token):
    """
    仅更新 last_token 的值，保持 login_token 不变，过期时间不变
    Args:
        new_last_token: 新的会话 token
    Returns:
        bool: 是否更新成功
    """
    try:
        redis_client = RedisClient.instance()

        # 先获取现有的 token 数据
        token_json = redis_client.get(SABRE_TOKEN_REDIS_KEY)
        if not token_json:
            logger.warning(f"【Redis】Redis 中未找到 token 数据，无法更新 last_token")
            return False

        # 解析现有数据
        try:
            token_data = json.loads(token_json)
        except json.JSONDecodeError as e:
            logger.error(f"【Redis】解析现有 token 数据失败：{str(e)}")
            return False

        # 更新 last_token，保持 login_token 不变
        token_data["last_token"] = new_last_token

        # 保存更新后的数据，保持原有过期时间
        redis_client.set_value(
            SABRE_TOKEN_REDIS_KEY,
            json.dumps(token_data),
            ex=SABRE_TOKEN_EXPIRE_TIME
        )

        logger.info(f"【Redis】成功更新 last_token")
        return True

    except Exception as e:
        logger.error(f"【Redis】更新 last_token 失败：{str(e)}")
        return False


def get_1S_token_from_redis():
    """
    从 Redis 获取 token
    Returns:
        dict: token 数据，包含 login_token 和 last_token，如果不存在则返回 None
    """
    try:
        redis_client = RedisClient.instance()
        token_json = redis_client.get(SABRE_TOKEN_REDIS_KEY)
        if token_json:
            logger.info(f"【Redis】从 Redis 获取到缓存的 token")
            # 解析 JSON 数据
            try:
                token_data = json.loads(token_json)
                logger.info(f"【Redis】成功解析 token 数据")
                return token_data
            except json.JSONDecodeError as e:
                logger.error(f"【Redis】解析 token JSON 失败：{str(e)}，尝试重新登录")
                sabre_login()
                token_json = redis_client.get(SABRE_TOKEN_REDIS_KEY)
                if token_json:
                    try:
                        return json.loads(token_json)
                    except:
                        return None
                return None
        else:
            logger.info(f"【Redis】Redis 中未找到缓存的 token,开始重新登录")
            sabre_login()
            token_json = redis_client.get(SABRE_TOKEN_REDIS_KEY)
            if token_json:
                try:
                    token_data = json.loads(token_json)
                    logger.info(f"【Redis】从 Redis 获取到缓存:{token_data}")
                    return token_data
                except:
                    return None
            return None
    except Exception as e:
        logger.error(f"【Redis】获取 token 失败：{str(e)}")
        return None


def get_current_session_token(login_token):
    """
    获取当前会话 token
    Returns:
        str: 当前会话 token
    """
    try:
        headers = {
            "accept": "application/json",
            "accept-language": "zh-CN,zh;q=0.9",
            "application-id": "SWS1:SBR-SRWWEB:336767046f",
            "authorization": f"Bearer {login_token}",
            "cache-control": "no-cache",
            "content-type": "application/json; charset=UTF-8",
            "origin": "https://srw.sabre.com",
            "pragma": "no-cache",
            "priority": "u=1, i",
            "referer": "https://srw.sabre.com/",
            "sec-ch-ua": "\"Chromium\";v=\"146\", \"Not-A.Brand\";v=\"24\", \"Google Chrome\";v=\"146\"",
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": "\"Windows\"",
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-site",
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36"
        }

        url = "https://api.platform.sabre.com/v129/srs/ptn/srs2web"
        params = {
            "Service": "SRS2Desktop:ExecuteCommandFlow:2.0.0",
            "_cmd": ""
        }
        data = {
            "d.CommandFlow": {
                "d.Command": "¤A",
                "d.Data": [],
                "d.ConversationId": "_0_10447675381313315",
                "d.MsgId": "_0_10447675381313315",
                "d.ConvId": "_0_8414774959898079",
                "d.Preference": [
                    {
                        "@secureInd": "true",
                        "d.Name": "skipPromoSpotsProcessing",
                        "d.Value": "true"
                    },
                    {
                        "@secureInd": "true",
                        "d.Name": "structureOnly",
                        "d.Value": "false"
                    },
                    {
                        "@secureInd": "true",
                        "d.Name": "textOnly",
                        "d.Value": "false"
                    },
                    {
                        "@secureInd": "true",
                        "d.Name": "remoteSilentRequest",
                        "d.Value": "true"
                    },
                    {
                        "@secureInd": "true",
                        "d.Name": "remoteSilentResponse",
                        "d.Value": "true"
                    },
                    {
                        "@secureInd": "true",
                        "d.Name": "executionSource",
                        "d.Value": "UNKNOWN"
                    },
                    {
                        "@secureInd": "true",
                        "d.Name": "scriptTaskSupported",
                        "d.Value": "true"
                    },
                    {
                        "@secureInd": "true",
                        "d.Name": "registeredExtensionPoints",
                        "d.Value": "dynamo.pnr.end:beforeEndCommand"
                    }
                ],
                "d.RequestContext": {
                    "d.Module": "sabre-ngv-settings-common"
                },
                "d.FlowResults": {
                    "d.Error": [],
                    "o.ExtensionPoint_Summary": {}
                },
                "d.SessionContext": {
                    "d.atk": login_token,
                    "d.CurrentArea": "a"
                }
            }
        }
        data = json.dumps(data, separators=(',', ':'))
        response = session.post(url, headers=headers, params=params, data=data)
        ret_json = response.json()
        last_token = ret_json.get("d.CommandFlow", {}).get("d.SessionContext", {}).get("d.CurrentSessionToken", "")
        if last_token:
            logger.info(f"【获取 Token】获取到当前会话 Token")
        return last_token
    except Exception as e:
        logger.error(f"【获取 Token】获取失败：{str(e)}")
        return ""


def auto_login_1S(interval_hours=3, immediate=False):
    """
    定时自动登录 Sabre GDS
    Args:
        interval_hours: 登录间隔（小时），默认 3 小时
        immediate: 是否立即执行第一次登录，默认 False（先等待一个间隔）
    """

    has_cached_token = init_sabre_token()
    if not has_cached_token:
        # Redis 中没有有效 token，执行登录
        logger.info("开始执行 Sabre GDS 登录...")
        sabre_login()

    # def login_loop():
    #     # 如果不是立即执行，先等待一个间隔
    #     if not immediate:
    #         logger.info(f"【定时登录】首次执行将等待{interval_hours}小时")
    #         time.sleep(interval_hours * 3600)
    #
    #     while True:
    #         try:
    #             logger.info(f"【定时登录】开始执行定时登录任务（间隔：{interval_hours}小时）")
    #             success = sabre_login()
    #             if success:
    #                 logger.info(f"【定时登录】登录成功，将在{interval_hours}小时后再次执行")
    #             else:
    #                 logger.error(f"【定时登录】登录失败，将在下次定时任务重试")
    #
    #             # 等待指定时间（转换为秒）
    #             time.sleep(interval_hours * 3600)
    #         except Exception as e:
    #             logger.error(f"【定时登录】执行异常：{str(e)}")
    #             time.sleep(300)  # 如果异常，5 分钟后重试
    #
    # # 创建并启动线程
    # login_thread = threading.Thread(target=login_loop, daemon=True)
    # login_thread.start()
    # logger.info(f"【定时登录】已启动定时登录线程，间隔：{interval_hours}小时")
    # return login_thread


def init_sabre_token():
    """
    初始化 Sabre token，从 Redis 加载已存在的 token
    Returns:
        bool: 是否成功初始化（True 表示从 Redis 加载成功，False 表示需要重新登录）
    """

    try:
        # 尝试从 Redis 获取 token
        token_json = get_1S_token_from_redis()

        if token_json:
            logger.info(f"【初始化】从 Redis 获取到缓存的 token，无需重新登录")
            # TODO: 这里可以根据业务需求决定是否需要验证 token 有效性
            # 如果有验证接口，可以调用验证，如果无效则返回 False
            return True
        else:
            logger.info(f"【初始化】Redis 中无缓存 token，需要执行登录")
            return False
    except Exception as e:
        logger.error(f"【初始化】加载 token 失败：{str(e)}")
        return False
