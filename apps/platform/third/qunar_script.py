import json
import os
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from io import BytesIO
from urllib.parse import unquote, quote

import grpc
import pandas as pd
import requests
import urllib3
from bs4 import BeautifulSoup
from dateutil.relativedelta import relativedelta
from flask import jsonify
from google.protobuf.json_format import ParseDict

from apps.common.constants import DOWN_EXCEL_PATH, DOWN_PLATFORM_FREEZE_EXCEL_PATH, DOWN_PLATFORM_ALL_ORDER_EXCEL_PATH, \
    QUALITY_ORDER_QUNAR_EXCEL_PATH, BASE_DIR
from apps.common.functions import update_json_file_with_lock
from apps.utils.locks import qa_order_sync_detail_lock
from apps.utils.loggings import web_app_log as logger
from proto_data.service import aftersale_orders_pb2_grpc, aftersale_orders_pb2

BASE_URL = "https://fuwu.qunar.com"

pattern = r'bigview\.view\(({.*?})\)'

# 创建线程池用于并发处理
thread_pool = ThreadPoolExecutor(max_workers=10)
'''
去哪儿系统对接使用的接口
'''


def cookie_str_to_dict(cookie_str):
    cookies = {}
    for item in cookie_str.split(';'):
        item = item.strip()
        if not item:
            continue
        # 处理可能的值中包含等号的情况
        if '=' in item:
            key, value = item.split('=', 1)
            cookies[key.strip()] = value.strip()
    return cookies


def get_domain_all_order(token: str, domain: str, proxies=None):
    '''
    获取某个账号，域名下的所有押款订单
    :return:
    '''
    ##获取本地时间戳
    timestamp = int(time.time())

    url = f"https://{domain}/tts/backAdmin/ticketi/search/fuseDomainsRiskTicketSearch.do?domain={domain}&orderNo=&orderCreateDateBegin=&orderCreateDateEnd=&riskType=&flightDateBegin=&flightDateEnd=&depositType=2&issueStatus=&fuseDomains=&_v={timestamp}&limit=20&pageIndex=1&start=0&lastIndex=1&_={timestamp}"

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "referer": "https://fuwu.qunar.com/",
        "cookie": token
    }

    response = requests.get(url, headers=headers, proxies=proxies, verify=False)
    status_code = response.status_code
    if status_code != 200:
        logger.error(f"【去哪儿查询所有订单】查询失败，状态码不正确。status_codee={status_code}！！！！")
        return None

    ret_json = response.json()
    if not ret_json.get("ret", ""):
        logger.error(f"【去哪儿查询所有订单】查询失败，返回数据:{ret_json}")
        return None

    total_count = ret_json.get("data", {}).get("totalCount", "")
    logger.info(f"【去哪儿查询所有订单】查询成功，domain:{domain},总共有{total_count}条风险订单！！！！")


def get_account_all_domain(user_name, token, proxies=None):
    '''
    将用户查询出来的域名，设置到account的domains属性下
    :param account_info:
    :return:
    '''
    url = f"{BASE_URL}/index.do"

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "referer": "https://fuwu.qunar.com/",
    }

    domains = []
    if token is None or token == "":
        logger.error(f"【去哪儿查询域名】，token为空！！！！需要重新登录")
        return "login again"

    cookies = cookie_str_to_dict(token)
    for i in range(1, 10):
        try:
            ## 因为有302重定向，所以用session
            response = requests.session().get(url, headers=headers, cookies=cookies, proxies=proxies, verify=False)
            status_code = response.status_code
            if status_code != 200:
                logger.error(f"【去哪儿查询域名】查询失败，状态码不正确。status_codee={status_code}！！！！")
                return None

            history_list = response.history
            for item in history_list:
                if item.status_code == 302:
                    history_text = item.text
                    if "/login.jsp" in history_text:
                        return "login again"

            ret_str = response.text
            match = re.search(pattern, ret_str, re.DOTALL)
            if match is None:
                logger.error(f"【去哪儿查询域名】查询失败，没有匹配到返回的数据。")
                return None

            json_str = match.group(1)
            data = json.loads(json_str)
            # 获取js-mod-mainList-container对应的数据
            if data.get("domid") == "js-mod-mainList-container":
                module_data = data.get("moduleData", {}).get("data", {}).get("data", [])
                for item in module_data:
                    domains.append({"domain": item["domain"], "name": item["name"]})
            if len(domains) != 0:
                logger.info(f"【去哪儿查询域名】用户名：{user_name}查询成功，domains：{domains}")
                break
            time.sleep(5)
        except json.JSONDecodeError as e:
            logger.info(f"JSON解析错误: {e}")

    return domains


def export_ticket_excel(token: str, domain: str, current_date: str, proxies=None):
    '''
    去哪儿下载风险订单文件
    :param token:
    :param domain:
    :param current_date:
    :return:
    '''
    ##output_file输出文件
    output_path = f"{DOWN_EXCEL_PATH}/{domain}/{current_date}"
    if not os.path.exists(output_path):
        os.makedirs(output_path)

    output_file = f"{output_path}/{current_date}_原始风险订单.xlsx"

    if os.path.exists(output_file):
        logger.info(f"Excel文件:{output_file} 已存在，跳过下载！")
        return output_file

    url = f"https://{domain}/tts/backAdmin/ticketi/export/fuseDomains/exportExcel?domain={domain}&orderNo=&orderCreateDateBegin=&orderCreateDateEnd=&riskType=&flightDateBegin=&flightDateEnd=&depositType=2&issueStatus=&fuseDomains="
    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "referer": "https://fuwu.qunar.com/",
        "cookie": token
    }

    response = requests.get(url, headers=headers, proxies=proxies, verify=False, stream=True)
    status_code = response.status_code
    if status_code != 200:
        logger.error(f"【去哪儿查询所有订单】查询失败，状态码不正确。status_codee={status_code}！！！！")
        return None

    with open(output_file, "wb") as f:
        f.write(response.content)
    logger.info(f"Excel文件:{output_file} 下载成功！")
    return output_file


def down_quality_all_order(logger,token: str, domain: str, proxies=None):
    '''
    导出近3个月的所有节点，所有状态的质检单
    :param token:
    :param domain:
    :param proxies:
    :return:
    '''
    # 获取当前日期
    current_date = datetime.now().date()
    # 当前日期
    end_date = current_date
    # 当前日期 -3 个月（使用 relativedelta 处理月份）
    start_date = current_date - relativedelta(months=3)
    timestamp = int(datetime.now().timestamp())  # 同样返回浮点数
    url = f'https://fuwu.qunar.com/qualityCheck/agentTask/exportAgentQCInfo?domain={domain}&qualityCheckNo=&orderNo=&curtStatus=-1&curtStep=-1&createTimeStart={start_date}&createTimeEnd={end_date}&problemTypeLevel1=-1&problemTypeLevel2=-1&fusedomains=all&paymentType=-1'
    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "referer": "https://fuwu.qunar.com/",
        "accept": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/vnd.ms-excel,application/octet-stream",
        "cookie": token
    }

    response = requests.get(url, headers=headers, proxies=proxies, verify=False, stream=True)
    status_code = response.status_code
    if status_code != 200:
        logger.error(f"【去哪儿质检单下载】,域名:{domain},状态码不正确。status_code={status_code}!!!!")
        return None
    
    # 验证Content-Type
    content_type = response.headers.get('Content-Type', '')
    logger.info(f"【去哪儿质检单下载】响应Content-Type: {content_type}")
        
    # 检查是否为HTML或其他非Excel格式(通常是登录页面或错误页面)
    if 'text/html' in content_type or 'application/json' in content_type:
        # 尝试读取部分内容判断是否是错误页面
        content_sample = response.content[:500].decode('utf-8', errors='ignore')
        logger.error(f"【去哪儿质检单下载】返回的不是Excel文件,可能是HTML或JSON。Content-Type: {content_type}, 内容预览: {content_sample[:200]}")
        return None
        
    # 验证是否为有效的Excel格式
    if not ('application/vnd.ms-excel' in content_type or 
            'application/octet-stream' in content_type or 
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' in content_type):
        logger.error(f"【去哪儿质检单下载】不支持的Content-Type: {content_type}, 取消下载")
        return None
        
    ##output_file输出文件
    output_path = f"{QUALITY_ORDER_QUNAR_EXCEL_PATH}/{current_date}/"
    if not os.path.exists(output_path):
        os.makedirs(output_path)
    
    ##获取时分秒
    query_name = datetime.now().strftime("%H-%M-%S")
    
    # 读取前几个字节来检测文件类型
    file_signature = response.content[:8] if hasattr(response, 'content') else b''
    
    # 根据Content-Type和文件签名确定文件扩展名
    if 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' in content_type or file_signature.startswith(b'PK\x03\x04'):
        file_ext = '.xlsx'  # Excel 2007+
    elif 'application/vnd.ms-excel' in content_type or file_signature.startswith(b'\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1'):
        file_ext = '.xls'   # Excel 97-2003
    elif 'application/octet-stream' in content_type:
        # 对于二进制流，尝试根据文件签名判断
        if file_signature.startswith(b'PK\x03\x04'):
            file_ext = '.xlsx'
        elif file_signature.startswith(b'\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1'):
            file_ext = '.xls'
        else:
            logger.error(f"【去哪儿质检单下载】无法识别的二进制文件格式，文件签名: {file_signature.hex()}")
            return None
    else:
        logger.error(f"【去哪儿质检单下载】无法确定文件格式，Content-Type: {content_type}")
        return None
        
    output_file = f"{output_path}/{domain}_{query_name}{file_ext}"
    
    # 保存文件
    with open(output_file, 'wb') as f:
        if hasattr(response, 'content'):
            f.write(response.content)
        else:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)
        
    # 验证文件大小和内容
    file_size = os.path.getsize(output_file)
    if file_size < 100:  # 文件太小,可能不是有效的Excel
        logger.error(f"【去哪儿质检单下载】文件太小({file_size}字节),可能下载失败。文件路径: {output_file}")
        os.remove(output_file)  # 删除无效文件
        return None
    
    # 尝试使用pandas读取文件，验证文件有效性
    try:
        # 首先尝试默认引擎
        pd.read_excel(output_file)
    except Exception as e:
        logger.warning(f"【去哪儿质检单下载】使用默认引擎验证失败: {str(e)}，尝试使用openpyxl引擎")
        try:
            # 尝试使用openpyxl引擎（适用于.xlsx文件）
            pd.read_excel(output_file, engine='openpyxl')
        except Exception as e:
            logger.warning(f"【去哪儿质检单下载】使用openpyxl引擎验证失败: {str(e)}，尝试使用xlrd引擎")
            try:
                # 尝试使用xlrd引擎（适用于.xls文件）
                pd.read_excel(output_file, engine='xlrd')
            except Exception as e:
                logger.error(f"【去哪儿质检单下载】文件无效，所有引擎均无法读取: {str(e)}。文件路径: {output_file}")
                logger.error(f"【去哪儿质检单下载】文件签名: {file_signature.hex()}, Content-Type: {content_type}")
                
                # 保存文件以便分析，不删除
                error_output_file = output_file.replace('.xls', '_error.xls').replace('.xlsx', '_error.xlsx')
                import shutil
                shutil.copy(output_file, error_output_file)
                logger.error(f"【去哪儿质检单下载】问题文件已保存为: {error_output_file}")
                
                return None
        
    logger.info(f"Excel文件:{output_file} 下载成功!Content-Type: {content_type}, 文件大小: {file_size}字节")
    return output_file


def get_qa_order_service_grpc_client():
    # channel_address = 'allinone-grpc-vpc.gloryholiday.com'
    channel_address = "allinone-grpc.gloryholiday.com:6565"
    conn = grpc.insecure_channel(channel_address)  # 监听频道
    client = aftersale_orders_pb2_grpc.QaOrderServiceStub(channel=conn)
    return client


def read_excel_file_and_sync_data(logger,token, domain, qa_sync_order_detail_path, sync_qa_order_detail_map, down_file):
    '''
    :param token
    :param domain
    :param down_file:
    :return:
    '''
    # 读取Excel文件，尝试多种引擎和参数
    try:
        # 首先尝试默认引擎
        df = pd.read_excel(down_file)
    except Exception as e:
        logger.warning(f"【去哪儿质检单读取】使用默认引擎失败: {str(e)}，尝试使用openpyxl引擎")
        try:
            # 尝试使用openpyxl引擎（适用于.xlsx文件）
            df = pd.read_excel(down_file, engine='openpyxl')
        except Exception as e:
            logger.warning(f"【去哪儿质检单读取】使用openpyxl引擎失败: {str(e)}，尝试使用xlrd引擎")
            try:
                # 尝试使用xlrd引擎（适用于.xls文件）
                df = pd.read_excel(down_file, engine='xlrd')
            except Exception as e:
                logger.error(f"【去哪儿质检单读取】所有引擎均失败: {str(e)}")
                return None
    
    required_columns = ['订单号', '质检任务号', '创建时间', '问题类型', '当前状态', '当前节点', '最后处理人',
                        '赔付金额', '违约金', '全部处理人']

    for col in required_columns:
        if col not in df.columns:
            logger.error(f"Excel文件中缺少'{col}'列")
            return None

    for index, row in df.iterrows():
        ota_order_numbers = []
        ota_order_number = row['订单号'] if pd.notna(row['订单号']) else ""
        external_ref_id = row['质检任务号']
        ota_create_time = row['创建时间']
        qa_issue_type = row['问题类型'] if pd.notna(row['问题类型']) else ""
        ota_qa_operation_str = row['当前状态']
        # xxx = row['当前节点']
        # xxx = row['最后处理人']
        # xxx = row['全部处理人']
        final_charge = row['赔付金额']
        final_penalty = row['违约金']

        # 如果赔付金额是正数，则转为负数
        if final_charge > 0:
            final_charge = -final_charge

        # 如果违约金是正数，则转为负数
        if final_penalty > 0:
            final_penalty = -final_penalty

        ##扣分
        deduct_point = 0
        ##原始赔偿金
        original_charge = final_charge
        ##原始违约金
        original_penalty = final_penalty

        ##

        ##查询详情获取结束截止时间
        ota_operation_dead_line = ""
        ota_order_numbers.append(ota_order_number)
        # ota_order_numbers.append("njl250411164034568d6ed6")
        ota_qa_operation_code = 0
        if ota_qa_operation_str == "待质检":
            ota_qa_operation_code = 1
        elif ota_qa_operation_str == "流转中":
            ota_qa_operation_code = 2
        elif ota_qa_operation_str == "待扣款":
            ota_qa_operation_code = 3
        elif ota_qa_operation_str == "结束":
            ota_qa_operation_code = 4

        ##无扣款状态
        ota_qa_deduction_code = 0

        deduction_status = ""
        logger.info(f"质检任务号：{external_ref_id},开始同步至allblue系统！！")
        ##日志详情
        ota_qa_operation_logs = []
        ## 订单状态为结束
        is_sync_detail = False
        if ota_qa_operation_code == 4:
            is_exist = sync_qa_order_detail_map.get(external_ref_id, None)
            if is_exist is None:
                ota_qa_operation_logs, deduction_status, deduct_point = get_quality_order_detail(token, domain,
                                                                                                 ota_order_number,
                                                                                                 external_ref_id)
                if ota_qa_operation_logs is not None:
                    is_sync_detail = True

        else:
            ##获取质检单截止时间
            ota_operation_dead_line = get_quality_order_dead_line(token, domain, external_ref_id)
            ##获取日志
            ota_qa_operation_logs, deduction_status, deduct_point = get_quality_order_detail(token, domain,
                                                                                             ota_order_number,
                                                                                             external_ref_id)

        if deduction_status == "未扣款":
            ota_qa_deduction_code = 1
        elif deduction_status == "待扣款":
            ota_qa_deduction_code = 2
        elif deduction_status == "已扣款":
            ota_qa_deduction_code = 3

        trace_id = str(uuid.uuid4())
        dict_data = {
            "base_request": {
                "trace_id": trace_id,
                "operator": {
                    "user_id": "system",
                    "user_name": "system",
                    "department_branch": "爬虫部门"
                }
            },
            "qa_order": {
                "order_base_info": {
                    "bundle_ref_info": {
                        "ota_order_numbers": ota_order_numbers,
                    },
                    "creator": {
                        "user_id": "system",
                        "user_name": "system",
                        "department_branch": "爬虫部门"
                    }
                },
                "external_ref_id": external_ref_id,
                "final_charge": {
                    "amount": final_charge,
                    "currency": "CNY"
                },
                "final_penalty": {
                    "amount": final_penalty,
                    "currency": "CNY"
                },
                "original_charge": {
                    "amount": original_charge,
                    "currency": "CNY"
                },
                "original_penalty": {
                    "amount": original_penalty,
                    "currency": "CNY"
                },
                "deduct_point": deduct_point,
                "ota_qa_operation_logs": ota_qa_operation_logs,
                "ota_create_time": ota_create_time,
                "qa_issue_type": qa_issue_type,
                "ota_qa_deduction_status": ota_qa_deduction_code,
                "ota_qa_operation_status": ota_qa_operation_code,
                "order_type_info": {"order_type": 1, "source": domain, "remark": "脚本拉取"},
                "ota_operation_dead_line": ota_operation_dead_line
            }
        }
        try:
            logger.info(
                f"订单号：{ota_order_number},质检任务号：{external_ref_id},扣分：{deduct_point},赔付金额：{final_charge},违约金：{final_penalty}")

            if ota_qa_operation_logs is not None and len(ota_qa_operation_logs) > 0:
                qa_order_service_grpc_client = get_qa_order_service_grpc_client()
                request_from_json = ParseDict(dict_data, aftersale_orders_pb2.QaOrderRequest())
                # logger.info(f"质检任务号：{external_ref_id},同步的参数：{request_from_json}")
                ret_response = qa_order_service_grpc_client.ImportQaOrder(request_from_json)
                ret_status = ret_response.base_response.status
                if ret_status == 0:
                    logger.info(
                        f"质检任务号：{external_ref_id},同步成功。是否同步详情日志数据：True。 质检单状态：{ota_qa_operation_code}")
                    ####同步成功后，不需要再去查询详情
                    if ota_qa_operation_code == 4:
                        ##同步成功后，不需要再去查询详情
                        sync_qa_order_detail_map[external_ref_id] = True
                        content_dict = {"external_ref_id": external_ref_id}
                        update_json_file_with_lock(qa_sync_order_detail_path, qa_order_sync_detail_lock, content_dict)
                else:
                    logger.error(f"质检任务号：{external_ref_id},同步失败：{ret_response.base_response.message}")
            else:
                qa_order_service_grpc_client = get_qa_order_service_grpc_client()
                request_from_json = ParseDict(dict_data, aftersale_orders_pb2.QaOrderRequest())
                # logger.info(f"质检任务号：{external_ref_id},同步的参数：{request_from_json}")
                ret_response = qa_order_service_grpc_client.ImportQaOrder(request_from_json)
                ret_status = ret_response.base_response.status
                if ret_status == 0:
                    logger.info(
                        f"质检任务号：{external_ref_id},同步成功。是否同步了详情：{is_sync_detail}，质检单状态：{ota_qa_operation_code}")
                else:
                    logger.error(f"质检任务号：{external_ref_id},同步失败：{ret_response.base_response.message}")
        except Exception as e:
            logger.error(f"质检任务号：{external_ref_id},同步失败：{str(e)}")


def get_quality_order_dead_line(token: str, domain: str, external_ref_id: str, proxies=None):
    '''
    查询处理结束时间
    :param token:
    :param domain:
    :param external_ref_id
    :param proxies:
    :return:
    '''
    ota_operation_dead_line = ""

    # 获取当前日期
    current_date = datetime.now().date()
    # 当前日期
    end_date = current_date
    # 当前日期 -3 个月（使用 relativedelta 处理月份）
    start_date = current_date - relativedelta(months=3)
    timestamp = int(datetime.now().timestamp())  # 同样返回浮点数
    ## 查询流转中的剩余处理时长
    url = f'https://fuwu.qunar.com/qualityCheck/agentTask/agentQCTaskQuery?domain={domain}&qualityCheckNo={external_ref_id}&orderNo=&curtStatus=1&curtStep=-1&createTimeStart={start_date}&createTimeEnd={end_date}&problemTypeLevel1=-1&problemTypeLevel2=-1&fusedomains=all&paymentType=-1&_v={timestamp}&limit=20&pageIndex=1&start=0&lastIndex=1&_={timestamp}'
    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "referer": "https://fuwu.qunar.com/",
        "cookie": token
    }

    response = requests.get(url, headers=headers, proxies=proxies, verify=False, stream=True)
    status_code = response.status_code
    if status_code != 200:
        logger.error(f"【去哪儿查询所有质检单】查询失败，状态码不正确。status_codee={status_code}！！！！")
        return None

    ret_json = response.json()
    errcode = ret_json.get("errcode", 0)
    if errcode == 0:
        data_list = ret_json.get("data", {}).get("list", [])
        logger.info(f"【去哪儿查询质检单】 domain:{domain},质检任务号：{external_ref_id},返回{len(data_list)}条质检单！！！！")
        item = data_list[0]
        try:
            remain_time = item.get("remainTime")
            if remain_time is None or remain_time == "":
                return None

            # 提取小时、分钟、秒
            pattern = r"(\d+)小时(\d+)分(\d+)秒"
            match = re.match(pattern, remain_time)
            if not match:
                logger.info(f"【去哪儿查询质检单详情】查询失败，数据格式错误。{remain_time}")
                raise ValueError("时间格式不正确，应为 'X小时Y分Z秒'")

            hours = int(match.group(1))
            minutes = int(match.group(2))
            seconds = int(match.group(3))

            # 计算时间增量
            time_delta = timedelta(hours=hours, minutes=minutes, seconds=seconds)

            # 当前时间 + 时间增量 = 截止时间
            deadline = datetime.now() + time_delta
            ota_operation_dead_line = deadline.strftime("%Y-%m-%d %H:%M:%S")
            logger.info(
                f"【去哪儿查询质检单-列表】质检任务号：{external_ref_id},剩余处理时长：{remain_time},截止处理时间：{ota_operation_dead_line}")

        except Exception as e:
            logger.error(f"【去哪儿查询质检单详情】查询失败，数据格式错误。{e}")

    return ota_operation_dead_line


# def get_quality_order(token: str, domain: str, proxies=None):
#     '''
#     查询结束时间内的所有质检任务
#     :param token:
#     :param domain:
#     :param end_date:
#     :param proxies:
#     :return:
#     '''
#
#     # 获取当前日期
#     current_date = datetime.now().date()
#     # 当前日期
#     end_date = current_date
#     # 当前日期 -3 个月（使用 relativedelta 处理月份）
#     start_date = current_date - relativedelta(months=3)
#     timestamp = int(datetime.now().timestamp())  # 同样返回浮点数
#
#     ##
#     # url = f'https://fuwu.qunar.com/qualityCheck/agentTask/agentQCTaskQuery?domain={domain}&qualityCheckNo=&orderNo=&curtStatus=-1&curtStep=2&createTimeStart={start_date}&createTimeEnd={end_date}&problemTypeLevel1=-1&problemTypeLevel2=-1&fusedomains=all&paymentType=-1&_v={timestamp}&limit=20&pageIndex=1&start=0&lastIndex=1&_={timestamp}'
#
#     ## 全部状态，全部节点
#     url = f'https://fuwu.qunar.com/qualityCheck/agentTask/agentQCTaskQuery?domain={domain}&qualityCheckNo=&orderNo=&curtStatus=-1&curtStep=-1&createTimeStart={start_date}&createTimeEnd={end_date}&problemTypeLevel1=-1&problemTypeLevel2=-1&fusedomains=all&paymentType=-1&_v={timestamp}&limit=20&pageIndex=1&start=0&lastIndex=1&_={timestamp}'
#     headers = {
#         "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
#         "referer": "https://fuwu.qunar.com/",
#         "cookie": token
#     }
#
#     response = requests.get(url, headers=headers, proxies=proxies, verify=False, stream=True)
#     status_code = response.status_code
#     if status_code != 200:
#         logger.error(f"【去哪儿查询所有质检单】查询失败，状态码不正确。status_codee={status_code}！！！！")
#         return None
#
#     ret_json = response.json()
#     errcode = ret_json.get("errcode", 0)
#     if errcode == 0:
#         data_list = ret_json.get("data", {}).get("list", [])
#         logger.info(f"【去哪儿查询质检单】 domain:{domain},总共有{len(data_list)}条质检单！！！！")
#         for item in data_list:
#             try:
#                 order_no = item.get("orderNo")
#                 quality_check_no = item.get("qualityCheckNo")
#                 create_time = item.get("createTime")
#                 problem_type_str = item.get("problemTypeStr")
#                 cur_status_str = item.get("curStatusStr")
#                 remain_time = item.get("remainTime")
#                 logger.info(
#                     f"【去哪儿查询质检单-列表】订单号:{order_no},质检任务号：{quality_check_no},创建时间：{create_time},问题类型：{problem_type_str},当前状态：{cur_status_str},剩余处理时长：{remain_time}")
#                 get_quality_order_detail(token, domain, order_no, quality_check_no, proxies)
#             except Exception as e:
#                 logger.error(f"【去哪儿查询质检单详情】查询失败，数据格式错误。{e}")
#                 continue
#         logger.info(f"【去哪儿查询质检单】 domain:{domain},查询完毕！！！！\n")


def get_quality_order_detail(token: str, domain: str, order_no: str, quality_check_no: str, proxies=None):
    '''
    查询质检单详情
    :param token:
    :param domain:
    :param quality_check_no:
    :param proxies:
    :return:
    '''

    deduct_point = 0
    timestamp = int(datetime.now().timestamp())  # 同样返回浮点数
    url = f'https://fuwu.qunar.com/qualityui/agentHandle/inter?orderNo={order_no}&qualityCheckNo={quality_check_no}&_v={timestamp}&&fromSID=_QC_AGENT_TASK&domain={domain}&_={timestamp}'
    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "referer": "https://fuwu.qunar.com/",
        "cookie": token
    }

    response = requests.get(url, headers=headers, proxies=proxies, verify=False, stream=True)
    status_code = response.status_code
    if status_code != 200:
        logger.error(f"【去哪儿查询所有质检单】查询失败，状态码不正确。status_codee={status_code}！！！！")
        return None, None, deduct_point

    html_content = response.text
    # 解析HTML
    soup = BeautifulSoup(html_content, 'html.parser')

    # 找到包含目标数据的表格
    div_ = soup.find('div', class_='dispose')
    if div_ is None:
        if html_content.find("暂无质检工单信息") > 0:
            logger.error(f"【去哪儿查询质检单-详情】查询失败。质检任务号：{quality_check_no}，返回数据为空！！！")
        else:
            logger.error(f"【去哪儿查询质检单-详情】查询失败。质检任务号：{quality_check_no}，result={html_content}！！！")
        return None, None, deduct_point

    form = soup.find('form', {'name': 'agentTaskForm'})
    rows = form.find_all('div', class_='rows')
    cols = rows[1].find_all('div', class_='col')
    label_info = cols[3].find('div', class_='label-info')
    deduct_point = int(label_info.find('span').get_text(strip=True))

    deduction_status = None
    # 找到包含目标数据的表格
    info_div = soup.find('div', class_='info')
    if info_div is not None:
        info_table = info_div.find('table')
        info_tr = info_table.find('tbody').find_all('tr')[0]
        if info_tr is not None:
            deduction_status = info_tr.find_all('td')[2].get_text(strip=True)

    table = div_.find('table')

    # 获取表头
    headers = [th.get_text(strip=True) for th in table.find('thead').find_all('th')]

    # 准备结果列表
    result = []

    # 遍历表格的每一行(跳过表头)
    for row in table.find('tbody').find_all('tr'):
        # 获取所有单元格
        cells = row.find_all('td')

        # 确保有足够多的单元格
        if len(cells) == len(headers):
            item = {
                "external_ref_id": cells[0].get_text(strip=True) if cells[0].get_text(strip=True) else None,
                "operator": cells[1].get_text(strip=True),
                "operation_time": cells[2].get_text(strip=True),
                "operation": cells[3].get_text(strip=True),
                "remark": cells[4].get_text(strip=True)
            }
            result.append(item)

    # 转换为JSON
    json_output = json.dumps(result, ensure_ascii=False, indent=None, separators=(',', ':'))
    logger.info(f"【去哪儿查询质检单-详情】订单号:{order_no},详情数据：{json_output}")
    return result, deduction_status, deduct_point


def down_excel(platform: str, current_date: str, user_name: str, appendix_flag: str, domain: str, token: str,
               proxies=None):
    '''
    去哪儿下载风险订单文件
    :param token:
    :param domain:
    :param current_date:
    :return:
    '''
    ##output_file输出文件
    output_path = f"{DOWN_PLATFORM_FREEZE_EXCEL_PATH}/{current_date}/{platform}"
    if not os.path.exists(output_path):
        os.makedirs(output_path)

    output_file = f"{output_path}/{current_date}_{platform}_{appendix_flag}_{domain}_风险订单.xlsx"

    if os.path.exists(output_file):
        logger.info(f"Excel文件:{output_file} 已存在，跳过下载！")
        return output_file

    url = f"https://{domain}/tts/backAdmin/ticketi/export/fuseDomains/exportExcel?domain={domain}&orderNo=&orderCreateDateBegin=&orderCreateDateEnd=&riskType=&flightDateBegin=&flightDateEnd=&depositType=2&issueStatus=&fuseDomains="
    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "referer": "https://fuwu.qunar.com/",
        "cookie": token
    }

    response = requests.get(url, headers=headers, proxies=proxies, verify=False, stream=True)
    status_code = response.status_code
    if status_code != 200:
        logger.error(
            f"【去哪儿下载风险订单失败】用户名：{user_name}，域名：{domain},状态码不正确。status_codee={status_code}！！！！")
        return None

    with open(output_file, "wb") as f:
        f.write(response.content)
    logger.info(f"Excel文件:{output_file} 下载成功！")
    return output_file


def down_order_type_excel(platform: str, type_json, down_date: str, user_name: str, appendix_flag: str, domain: str,
                          token: str, proxies=None):
    '''
    应收订单：
    去哪儿下载服务单
    :param platform
    :param type
    :param token:
    :param domain:
    :param down_date:
    :return:
    '''
    ##output_file输出文件
    output_path = f"{DOWN_PLATFORM_ALL_ORDER_EXCEL_PATH}/{down_date}/{platform}"
    if not os.path.exists(output_path):
        os.makedirs(output_path)

    type_name_cn = type_json.get("type_name_cn", "")
    if type_name_cn == "":
        logger.error(f"【去哪儿下载】类型：用户名：{user_name}，域名：{domain},类型不正确!!!类型：{type_json}")
        return None

    output_file = f"{output_path}/{down_date}_{platform}_{appendix_flag}_{domain}_{type_name_cn}.xlsx"

    if os.path.exists(output_file):
        logger.info(f"Excel文件:{output_file} 已存在，跳过下载！")
        return output_file

    type_ = type_json.get("type_", 0)

    ### 服务单
    if type_ == 1:
        url = f"https://fuwu.qunar.com/servOrderList/export?listType=interOtaOrder&pageIndex=1&limit=1000&domain={domain}&startDate={down_date}&endDate={down_date}&contactMob=&ticketNum=&carrier=&flightNum=&otaOrderNo=&passengerName=&serviceOrder=0&status=0&extServer=0&flightType=0&fusedomains=all&serviceOrderType=0"
    ##退款待确认
    elif type_ == 2:
        url = f"https://fuwu.qunar.com/servOrderList/export/ota?listType=interOtaRefundAudit&pageIndex=1&limit=1000&domain={domain}&documentUrl=&documentName=&startDate=&endDate=&contactMob=&flightType=0&otaOrderNo=&passengerName=&refundTicketType=%EF%BC%8D1&ticketNum=&refundType=0&servOrderStartDate={down_date}&servOrderEndDate={down_date}&depStartDate=&depEndDate=&ticketIssuingChannels=&fusedomains=all"
    ##已向上游提交
    elif type_ == 3:
        url = f"https://fuwu.qunar.com/servOrderList/export/ota?listType=interOtaRefundAccept&pageIndex=1&limit=1000&domain={domain}&documentUrl=&documentName=&startDate=&endDate=&contactMob=&flightType=0&otaOrderNo=&passengerName=&refundTicketType=%EF%BC%8D1&ticketNum=&refundType=0&servOrderStartDate={down_date}&servOrderEndDate={down_date}&depStartDate=&depEndDate=&ticketIssuingChannels=&fusedomains=all"
    ##待退款
    elif type_ == 4:
        url = f"https://fuwu.qunar.com/servOrderList/export/ota?listType=interOtaRefundConfirmed&pageIndex=1&limit=1000&domain={domain}&documentUrl=&documentName=&startDate=&endDate=&contactMob=&flightType=0&otaOrderNo=&passengerName=&refundTicketType=%EF%BC%8D1&ticketNum=&refundType=0&servOrderStartDate={down_date}&servOrderEndDate={down_date}&depStartDate=&depEndDate=&ticketIssuingChannels=&fusedomains=all"
    ##退款完成
    elif type_ == 5:
        url = f"https://fuwu.qunar.com/servOrderList/export/ota?listType=interOtaRefunded&pageIndex=1&limit=1000&domain={domain}&startDate={down_date}&endDate={down_date}&refundStartDate={down_date}&refundEndDate={down_date}&otaOrderNo=&contactMob=&flightType=0&ticketNum=&passengerName=&refundTicketType=-1&ticketIssuingChannels=&refundType=0&refundMethod=&fusedomains=all&operatorPlatform="
    ##改签待处理
    elif type_ == 6:
        url = f"https://fuwu.qunar.com/servOrderList/export/barter?listType=interOtaBarter&pageIndex=1&limit=1000&domain={domain}&contactMob=&endDate={down_date}&flightType=0&fusedomains=all&otaOrderNo=&passengerName=&startDate={down_date}&ticketNum=&baterStatus[]=0&baterStatus[]=5&baterStatus[]=6&baterStatus[]=7&baterStatus[]=8&baterStatus[]=9&baterStatus[]=12&baterStatus[]=13&baterStatus[]=14"
    ##附加服务订单管理-已分账
    elif type_ == 7:
        url = f"https://fuwu.qunar.com/checkInApi/ittscheckin/mgr/export?domain={domain}&carrier&ckstatus=1&level=0&orderEndDate={down_date}&orderStartDate={down_date}&otaOrderNo=&passengerName&refundDate&saleSource=all&serviceProvider=-1&serviceType=&subOrderNo"
    ##附加服务订单管理-已处理
    elif type_ == 8:
        url = f"https://fuwu.qunar.com/checkInApi/ittscheckin/mgr/export?domain={domain}&carrier&ckstatus=3&level=0&orderEndDate={down_date}&orderStartDate={down_date}&otaOrderNo=&passengerName&refundDate&saleSource=all&serviceProvider=-1&serviceType=&subOrderNo"
    ##附加服务订单管理-已退款
    elif type_ == 9:
        url = f"https://fuwu.qunar.com/checkInApi/ittscheckin/mgr/export?domain={domain}&carrier&ckstatus=2&level=0&otaOrderNo=&passengerName&refundEndDate={down_date}&refundStartDate={down_date}&saleSource=all&serviceProvider=-1&serviceType=&subOrderNo"
    else:
        logger.error(f"【去哪儿下载】类型：用户名：{user_name}，域名：{domain},类型不正确!!!类型：{type_}")
        return None

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "referer": "https://fuwu.qunar.com/",
        "cookie": token
    }

    response = requests.get(url, headers=headers, proxies=proxies, verify=False, stream=True)
    status_code = response.status_code
    if status_code != 200:
        logger.error(
            f"【去哪儿下载】类型：{type_name_cn}，用户名：{user_name}，域名：{domain},状态码不正确。status_codee={status_code}！！！！")
        return None

    with open(output_file, "wb") as f:
        f.write(response.content)
    logger.info(f"Excel文件:{output_file} 下载成功！")
    return output_file


def extract_json_from_jsonp(jsonp_str):
    """
    从JSONP响应中提取JSON数据

    :param jsonp_str: JSONP格式的字符串
    :return: 提取的JSON数据(dict)
    """
    # 使用正则表达式提取JSON部分
    match = re.search(r'parent\.uploaded\(({.*?})\)', jsonp_str)
    if match:
        json_str = match.group(1)
        try:
            return json.loads(json_str)
        except json.JSONDecodeError:
            return None
    return None



def monitor_message(platform: str, user_name: str,domain:str,token: str, proxies=None):


    # 获取当前日期
    current_date = datetime.now()
    one_day_ago = current_date - relativedelta(days=1)

    start_time = one_day_ago.strftime("%Y-%m-%d")
    end_time = current_date.strftime("%Y-%m-%d")

    current_timestamp = int(time.time() * 1000)

    url = BASE_URL + f"/qbcp/ui/conversation/list?domain={domain}&orderNo=&startDate={start_time}&endDate={end_time}&status=0&source=all&sortType=4&urgencyDegree=0&_v={current_timestamp}&limit=30&pageIndex=1&start=0&lastIndex=1&_={current_timestamp}"


    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "Referer": "https://fuwu.qunar.com/uipage/qnfMessage/newMessage",
        "Origin": "https://fuwu.qunar.com",
        "cookie": token
    }

    list = []
    response = requests.get(url, headers=headers,verify=False, proxies=proxies)

    status_code = response.status_code
    if status_code != 200:
        logger.error(f"平台【{platform}】，账号：{user_name},查询失败。状态码不正确：{status_code}")
        return list

    ret_str = response.text
    if status_code == 302:
        history_text = response.text
        if "/login.jsp" in history_text:
            logger.error(f"平台【{platform}】，账号：{user_name},查询失败。登陆失效，请重新登录！！！！")
            return "login again"

    ret_json = response.json()
    total_count = ret_json.get("data",{}).get("totalCount", "")
    if total_count == "":
        # logger.error(f"平台【{platform}】，账号：{user_name},查询失败。,总数为空！！")
        return list

    list = ret_json.get("data", {}).get("list",[])
    logger.info(f"【{platform}】监控消息数据。用户名：{user_name}，返回总数据量：{total_count}")
    return list



def unlock_order(req_domain, external_ref_id, ota_order_number, token):
    """解锁订单"""
    timestamp = int(time.time())
    unlock_order_url = f"https://fuwu.qunar.com/qualityCheck/QCprocessor/agentUnlock?orderNo={ota_order_number}&qualityCheckNo={external_ref_id}&domain={req_domain}&_={timestamp}"
    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "referer": "https://fuwu.qunar.com/",
        "Origin": "https://fuwu.qunar.com",
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "cookie": token
    }

    response = requests.session().get(unlock_order_url, headers=headers, verify=False, timeout=30)


    if response.status_code != 200:
        logger.error(f"【去哪儿质检单】解锁操作异常，状态码: {response.status_code}")
        return None

    ret_json = response.json()
    ret_code = ret_json.get("errcode", 0)
    if ret_code == 0:
        logger.info(f"【去哪儿质检单】解锁操作成功")
    else:
        errmsg = ret_json.get("errmsg", "未知错误")
        logger.error(f"【去哪儿质检单】解锁操作成功失败: {errmsg}")


def handle_proof_request(req_domain, external_ref_id, attach_urls, comment, token):
    """处理举证请求"""
    try:

        if comment is None or comment == "":
            logger.error(f"【去哪儿质检单】处理举证请求失败，缺少必要参数")
            return jsonify({'code': 400, 'message': '缺少必要参数备注信息'}), 200

        # 创建会话以复用连接
        session = requests.Session()

        logger.info(
            f"【去哪儿质检单】处理举证请求开始,req_domain={req_domain},external_ref_id={external_ref_id},attach_urls={attach_urls},comment={comment},token={token}")

        commit_attach_urls = ""
        commit_attach_names = ""

        if attach_urls is not None:
            upload_url = "https://fuwu.qunar.com/qualityCheck/attachment/pageupload"
            headers = {
                "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
                "referer": "https://fuwu.qunar.com/",
                "Origin": "https://fuwu.qunar.com",
                "Upgrade-Insecure-Requests": "1",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
                "cookie": token
            }

            # 并发上传文件
            upload_futures = []

            for attach_url in attach_urls:
                future = thread_pool.submit(upload_file_concurrent, attach_url, upload_url, headers, session)
                upload_futures.append(future)

            # 收集上传结果
            commit_attach_names = ""
            commit_attach_urls = ""
            failed_uploads = []
            logger.info("开始准备上传图片文件！！！")
            for future in as_completed(upload_futures):
                result = future.result()
                if result["success"]:
                    commit_attach_names += quote("attachNames[]") + "=" + quote(result["file_name"]) + "&"
                    commit_attach_urls += quote("attachUrls[]") + "=" + quote(result["download_url"], safe="") + "&"
                else:
                    logger.error(f"上传文件失败: result={result}")
                    failed_uploads.append(result.get("error", "未知错误"))

            if failed_uploads:
                logger.warning(f"部分文件上传失败: {failed_uploads}")
                return jsonify({'code': 400, 'message': '部分文件上传失败'}), 200

            if not commit_attach_urls:
                return jsonify({'code': 400, 'message': '所有文件上传失败'}), 200

            logger.info(f"文件:{commit_attach_urls} 提交成功！")

            # 移除最后的&符号
            commit_attach_urls = commit_attach_urls[:-1]
            commit_attach_names = commit_attach_names[:-1]
        else:
            logger.info(f"【去哪儿质检单】没有上传文件!")

        # 提交举证请求
        url = "https://fuwu.qunar.com/qualityCheck/agentProcessor/proof"
        headers = {
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "referer": "https://fuwu.qunar.com/",
            "Origin": "https://fuwu.qunar.com",
            "X-Requested-With": "XMLHttpRequest",
            "cookie": token
        }

        body_str = f"domain={req_domain}&qualityCheckNo={external_ref_id}&{commit_attach_names}&{commit_attach_urls}&comment={quote(comment)}"

        logger.info(
            f"【去哪儿质检单】提交请求开始,body_str={body_str}")
        response = session.post(url, headers=headers, verify=False, data=body_str, timeout=30)

        if response.status_code != 200:
            logger.error(f"【去哪儿质检单】提交请求操作异常，状态码: {response.status_code}")
            return jsonify({'code': 500, 'message': '提交数据失败'}), 200

        ret_json = response.json()
        ret_code = ret_json.get("errcode", 0)
        if ret_code == 0:
            logger.info(f"【去哪儿质检单】举证操作成功")
            return jsonify({'code': 0, 'message': '操作成功'}), 200
        else:
            errmsg = ret_json.get("errmsg", "未知错误")
            logger.error(f"【去哪儿质检单】举证操作失败: {errmsg}")
            return jsonify({'code': ret_code, 'message': errmsg}), 200

    except Exception as e:
        logger.error(f"处理举证请求时出错: {str(e)}")
        return jsonify({'code': 500, 'message': '服务器内部错误'}), 200


def handle_confirm_penalty_request(req_domain, external_ref_id, token):
    """处理确认判罚请求"""
    try:
        url = "https://fuwu.qunar.com/qualityCheck/agentProcessor/confirmPenalty"
        headers = {
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "referer": "https://fuwu.qunar.com/",
            "Origin": "https://fuwu.qunar.com",
            "cookie": token
        }

        body_str = f"domain={req_domain}&qualityCheckNo={external_ref_id}&comment=&requestType=1"

        session = requests.Session()
        response = session.post(url, headers=headers, verify=False, data=body_str, timeout=30)

        if response.status_code != 200:
            logger.error(f"【去哪儿质检单】操作异常，状态码: {response.status_code}")
            return jsonify({'code': 500, 'message': '操作异常'}), 200

        ret_json = response.json()
        ret_code = ret_json.get("errcode", 0)
        if ret_code == 0:
            logger.info(f"【去哪儿质检单】确认判罚操作成功")
            return jsonify({'code': 0, 'message': '成功'}), 200
        else:
            errmsg = ret_json.get("errmsg", "未知错误")
            logger.error(f"【去哪儿质检单】确认判罚操作失败: {errmsg}")
            return jsonify({'code': ret_code, 'message': errmsg}), 200

    except Exception as e:
        logger.error(f"处理确认判罚请求时出错: {str(e)}")
        return jsonify({'code': 500, 'message': '服务器内部错误'}), 200


def upload_file_concurrent(attach_url, upload_url, headers, session):
    """并发上传单个文件"""
    try:
        # 从URL获取图片
        response = session.get(attach_url, timeout=30)
        response.raise_for_status()

        # 获取图片内容和文件名
        image_content = response.content
        filename = unquote(attach_url.split('/')[-1])

        # 准备上传的文件数据
        files = {
            'file': (filename, BytesIO(image_content), 'image/png')
        }

        # 发送POST请求上传文件
        upload_response = session.post(
            upload_url,
            files=files,
            headers=headers,
            verify=False,
            timeout=60
        )

        # 处理JSONP响应
        json_data = extract_json_from_jsonp(upload_response.text)
        if json_data is None:
            raise Exception(f"上传文件失败: {upload_response.text}")

        file_name = json_data.get("result", [])[0].get("fileName", "")
        download_url = json_data.get("result", [])[0].get("downloadUrl", "")

        return {
            "file_name": file_name,
            "download_url": download_url,
            "success": True
        }
    except Exception as e:
        logger.error(f"上传文件失败 {attach_url}: {str(e)}")
        return {
            "file_name": "",
            "download_url": "",
            "success": False,
            "error": str(e)
        }


if __name__ == '__main__':
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    current_date = datetime.now().strftime("%Y-%m-%d")
