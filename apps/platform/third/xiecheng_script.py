import os
from datetime import datetime, timedelta, timezone, date, time

import requests
from dateutil.relativedelta import relativedelta

from apps.common.constants import DOWN_PLATFORM_FREEZE_EXCEL_PATH, DOWN_PLATFORM_ALL_ORDER_EXCEL_PATH
from apps.utils.loggings import web_app_log as logger

BASE_URL = "https://tbooking.ctrip.com"


def down_excel(platform: str, current_date: str, user_name: str, appendix_flag: str, token: str, type_: int,
               proxies=None):
    '''
    携程冻结文件下载
    :param current_date 当前日期
    :param user_name: 用户名
    :param appendix_flag: 账号标识
    :param token: 用户token
    :param type_: 1表示退票冻结，2表示出票冻结，3表示风控冻结
    :param proxies: 代理配置
    :return:
    '''

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "referer": "https://tbooking.ctrip.com",
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": "https://tbooking.ctrip.com",
        "cookie": token
    }

    ##
    if type_ == 1:
        query_type = "RefundFrozen"
        query_name = "退票冻结"
        url = f"{BASE_URL}/ntbookingsettlement/ntapi/accountCover/downloadData.xhtml"
        body_json = {"queryType": query_type, "xpurchaseType": "-1"}
    elif type_ == 2:
        query_type = "IssueFrozen"
        query_name = "出票冻结"
        url = f"{BASE_URL}/ntbookingsettlement/ntapi/accountCover/downloadData.xhtml"
        body_json = {"queryType": query_type, "xpurchaseType": "-1"}
    elif type_ == 3:
        query_name = "风控冻结"
        url = f"{BASE_URL}/ntbookingsettlement/ntapi/accountCover/riskControl/downloadData.xhtml"
        body_json = {"freezeReason": "0", "freezeStatus": "0", "freezeStartDate": None, "freezeEndDate": None}
    else:
        logger.info(f"传入的类型参数不支持！！！类型={type_}")
        return None

    ##output_file输出文件
    output_path = f"{DOWN_PLATFORM_FREEZE_EXCEL_PATH}/{current_date}/{platform}"
    if not os.path.exists(output_path):
        os.makedirs(output_path)

    output_file = f"{output_path}/{current_date}_{platform}_{appendix_flag}_{query_name}.xlsx"

    if os.path.exists(output_file):
        logger.info(f"Excel文件:{output_file} 已存在，跳过下载！")
        return output_file

    response = requests.post(url, headers=headers, proxies=proxies, verify=False, json=body_json)
    status_code = response.status_code
    if status_code != 200:
        logger.error(f"【携程文件下载失败】用户名：{user_name}，文件类型：{query_name}，状态码：{status_code}！！！！")
        return None

    with open(output_file, "wb") as f:
        f.write(response.content)
    logger.info(f"Excel文件:{output_file} 下载成功！")
    return output_file


def down_order_type_excel(platform: str, type_json, down_date: str, user_name: str, appendix_flag: str, token: str,
                          proxies=None):
    '''
    携程下载订单
    :param platform
    :param type_json
    :param token:
    :param down_date:
    :return:
    '''
    ##output_file输出文件
    output_path = f"{DOWN_PLATFORM_ALL_ORDER_EXCEL_PATH}/{down_date}/{platform}"
    if not os.path.exists(output_path):
        os.makedirs(output_path)

    type_name_cn = type_json.get("type_name_cn", "")
    if type_name_cn == "":
        logger.error(f"【携程下载】类型：用户名：{user_name},类型不正确!!!类型：{type_json}")
        return None

    output_file = f"{output_path}/{down_date}_{platform}_{appendix_flag}_{type_name_cn}.xlsx"

    if os.path.exists(output_file):
        logger.info(f"Excel文件:{output_file} 已存在，跳过下载！")
        return output_file

    type_ = type_json.get("type_", 0)

    # 将字符串解析为 datetime 对象（默认格式为 "%Y-%m-%d"）
    down_date_obj = datetime.strptime(down_date, "%Y-%m-%d")

    # 计算时间戳（秒级），然后乘以 1000 得到毫秒级
    down_date_timestamp = int(down_date_obj.timestamp()) * 1000

    # 1. 将时间戳转为 datetime 对象（UTC 时区）
    utc_time = datetime.fromtimestamp(down_date_timestamp / 1000, tz=timezone.utc)

    # 2. 转换为 UTC-8 时区
    utc_minus_8 = utc_time - timedelta(hours=8)

    # 3. 格式化为 ISO 字符串并替换 "+00:00" 为 "Z"
    down_date_iso_format = utc_minus_8.isoformat(timespec="milliseconds") + "Z"

    ### 出票费审核列表
    if type_ == 1:
        url = f"https://tbooking.ctrip.com/ntbookingsettlement/ntapi/issue/auditList/download.xhtml"
        body_json = {"ticketStatus": "0", "issueTicketStartTime": down_date_timestamp,
                     "issueTicketEndTime": down_date_timestamp}
    ## 退票费审核列表
    elif type_ == 2:
        url = "https://tbooking.ctrip.com/ntbookingsettlement/ntapi/refund/downloadRefund.xhtml"
        body_json = {"flightClass": "I", "startEndDate": [down_date_iso_format, down_date_iso_format],
                     "confirmStatus": "", "currentPage": 1, "refundFinishStartTime": down_date_timestamp,
                     "refundFinishEndTime": down_date_timestamp, "accountCycleStartTime": None,
                     "accountCycleEndTime": None, "download": True}
    ## 改签审核列表
    elif type_ == 3:
        url = f"https://tbooking.ctrip.com/ntbookingsettlement/ntapi/rebook/auditList/download.xhtml"
        body_json = {"rebookStatus": "0", "rebookDateBegin": down_date_timestamp, "rebookDateEnd": down_date_timestamp}
    elif type_ == 4:
        url = f"https://tbooking.ctrip.com/ntbookingsettlement/ntapi/xPurchase/export.xhtml"
        body_json = {"useNewAPI": True, "xproductType": [8], "xpurchaseOperateType": 1,
                     "enterTimeStart": down_date_timestamp, "enterTimeEnd": down_date_timestamp,
                     "settlementStatus": "4", "operateNo": "", "xproductOrderID": "", "refundBillID": "", "qrcode": "",
                     "productName": "", "ticketNo": ""}
    elif type_ == 5:
        url = f"https://tbooking.ctrip.com/ntbookingsettlement/ntapi/xPurchase/export.xhtml"
        body_json = {"useNewAPI": True, "xproductType": [8], "xpurchaseOperateType": 2,
                     "enterTimeStart": down_date_timestamp, "enterTimeEnd": down_date_timestamp,
                     "settlementStatus": "4", "operateNo": "", "xproductOrderID": "", "refundBillID": "", "qrcode": "",
                     "productName": "", "ticketNo": ""}
    elif type_ == 6:
        url = f"https://tbooking.ctrip.com/ntbookingsettlement/ntapi/xPurchase/export.xhtml"
        body_json = {"useNewAPI": True, "xproductType": [20], "xpurchaseOperateType": 1,
                     "enterTimeStart": down_date_timestamp, "enterTimeEnd": down_date_timestamp,
                     "settlementStatus": "4", "operateNo": "", "xproductOrderID": "", "refundBillID": "", "qrcode": "",
                     "productName": "", "ticketNo": ""}
    elif type_ == 7:
        url = f"https://tbooking.ctrip.com/ntbookingsettlement/ntapi/xPurchase/export.xhtml"
        body_json = {"useNewAPI": True, "xproductType": [20], "xpurchaseOperateType": 2,
                     "enterTimeStart": down_date_timestamp, "enterTimeEnd": down_date_timestamp,
                     "settlementStatus": "4", "operateNo": "", "xproductOrderID": "", "refundBillID": "", "qrcode": "",
                     "productName": "", "ticketNo": ""}
    elif type_ == 8:
        url = f"https://tbooking.ctrip.com/ntbookingsettlement/ntapi/xPurchase/export.xhtml"
        body_json = {"useNewAPI": True, "xproductType": [31], "xpurchaseOperateType": 1,
                     "enterTimeStart": down_date_timestamp, "enterTimeEnd": down_date_timestamp,
                     "settlementStatus": "4", "operateNo": "", "xproductOrderID": "", "refundBillID": "", "qrcode": "",
                     "productName": "", "ticketNo": ""}
    elif type_ == 9:
        url = f"https://tbooking.ctrip.com/ntbookingsettlement/ntapi/xPurchase/export.xhtml"
        body_json = {"useNewAPI": True, "xproductType": [31], "xpurchaseOperateType": 2,
                     "enterTimeStart": down_date_timestamp, "enterTimeEnd": down_date_timestamp,
                     "settlementStatus": "4", "operateNo": "", "xproductOrderID": "", "refundBillID": "", "qrcode": "",
                     "productName": "", "ticketNo": ""}
    elif type_ == 10:
        url = f"https://tbooking.ctrip.com/ntbookingsettlement/ntapi/xPurchase/export.xhtml"
        body_json = {"useNewAPI": True, "xproductType": [1015], "xpurchaseOperateType": 1,
                     "enterTimeStart": down_date_timestamp, "enterTimeEnd": down_date_timestamp,
                     "settlementStatus": "4", "operateNo": "", "xproductOrderID": "", "refundBillID": "", "qrcode": "",
                     "productName": "", "ticketNo": ""}
    else:
        logger.error(f"【携程下载】类型：用户名：{user_name}，类型不正确!!!类型：{type_}")
        return None

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "referer": "https://tbooking.ctrip.com/ntbooking/settlement/ntpage/issueAudit",
        "cookie": token
    }

    response = requests.post(url, headers=headers, proxies=proxies, json=body_json, verify=False, stream=True)
    status_code = response.status_code
    if status_code != 200:
        logger.error(f"【携程下载】类型：{type_name_cn}，用户名：{user_name}，状态码不正确。status_codee={status_code}！！！！")
        return None

    with open(output_file, "wb") as f:
        f.write(response.content)
    logger.info(f"Excel文件:{output_file} 下载成功！")
    return output_file


def get_other_product_list(platform: str, user_name: str, token: str, product_type: str, product_type_cn: str,
                           current: int, page_size: int,
                           proxies=None):
    logger.info(
        f"【监控其他产品审核列表】开始监控，平台：{platform}，用户名：{user_name}。产品类型：{product_type_cn}。第：{current}页数据！！")
    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "referer": "https://tbooking.ctrip.com",
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": "https://tbooking.ctrip.com",
        "cookie": token
    }

    url = f"{BASE_URL}/ntbookingsettlement/ntapi/xPurchase/query.xhtml"
    # 获取当前日期的 00:00:00
    today = date.today()
    today_midnight = datetime.combine(today, time.min)  # 00:00:00
    yesterday = today_midnight - timedelta(days=1)
    # 获取一个月前的日期时间
    one_month_ago = today_midnight - relativedelta(months=1)
    # 毫秒级时间戳
    yesterday_timestamp_ms = int(yesterday.timestamp() * 1000)
    one_month_ago_timestamp_ms = int(one_month_ago.timestamp() * 1000)

    ##查询待处理的状态
    body_json = {"useNewAPI": True, "xproductType": [product_type], "xpurchaseOperateType": 1,
                 "enterTimeStart": one_month_ago_timestamp_ms, "enterTimeEnd": yesterday_timestamp_ms,
                 "settlementStatus": "0", "operateNo": "", "xproductOrderID": "", "refundBillID": "", "qrcode": "",
                 "productName": "", "ticketNo": "", "pageInfo": {"currentPage": current, "pageSize": page_size}}

    logger.info(
        f"【监控其他产品审核列表】平台：{platform}，用户名：{user_name}，产品类型：{product_type_cn}，rebookDateBegin:{one_month_ago_timestamp_ms},rebookDateEnd：{yesterday_timestamp_ms}")

    response = requests.post(url, headers=headers, proxies=proxies, json=body_json, verify=False)
    status_code = response.status_code
    if status_code != 200:
        logger.error(
            f"【监控其他产品审核列表】平台：{platform}，用户名：{user_name}，产品类型：{product_type_cn}，状态码不正确。status_codee={status_code}！！！！")
        return None

    ret_json = response.json()
    if ret_json.get("status", 0) == 200:
        logger.info(
            f"【监控其他产品审核列表】平台：{platform}，用户名：{user_name}，产品类型：{product_type_cn}。第：{current}页数据，查询成功！！！！")
        return ret_json
    else:
        logger.error(
            f"【监控其他产品审核列表】平台：{platform}，用户名：{user_name}，产品类型：{product_type_cn}。返回结果错误！！结果：{ret_json}")
        return None


def get_ticket_change_list(platform: str, user_name: str, token: str, current: int, page_size: int, proxies=None):
    logger.info(f"【监控改签审核列表】开始监控，平台：{platform}，用户名：{user_name}.第：{current}页数据！！")

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "referer": "https://tbooking.ctrip.com",
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": "https://tbooking.ctrip.com",
        "cookie": token
    }

    url = f"{BASE_URL}/ntbookingsettlement/ntapi/rebook/auditList/query.xhtml"
    # 获取当前日期的 00:00:00
    today = date.today()
    today_midnight = datetime.combine(today, time.min)  # 00:00:00
    yesterday = today_midnight - timedelta(days=1)
    # 获取一个月前的日期时间
    one_month_ago = today_midnight - relativedelta(months=1)
    # 毫秒级时间戳
    yesterday_timestamp_ms = int(yesterday.timestamp() * 1000)
    one_month_ago_timestamp_ms = int(one_month_ago.timestamp() * 1000)

    body_json = {"rebookDateBegin": one_month_ago_timestamp_ms, "rebookDateEnd": yesterday_timestamp_ms,
                 "rebookStatus": "1", "pagination": {"current": current, "pageSize": page_size}}

    logger.info(
        f"【监控改签审核列表】平台：{platform}，用户名：{user_name}，rebookDateBegin:{one_month_ago_timestamp_ms},rebookDateEnd：{yesterday_timestamp_ms}")

    response = requests.post(url, headers=headers, proxies=proxies, json=body_json, verify=False)
    status_code = response.status_code
    if status_code != 200:
        logger.error(
            f"【监控改签审核列表】平台：{platform}，用户名：{user_name}，状态码不正确。status_codee={status_code}！！！！")
        return None

    ret_json = response.json()
    if ret_json.get("status", 0) == 200:
        logger.info(
            f"【监控改签审核列表】平台：{platform}，用户名：{user_name}。第：{current}页数据，查询成功！！！！结果={ret_json}")
        return ret_json
    else:
        logger.error(f"【监控改签审核列表】平台：{platform}，用户名：{user_name}。返回结果错误！！结果：{ret_json}")
        return None

def get_withdrawal_list(platform: str, appendix_flag: str, token: str, current: int, page_size: int, proxies=None):
    logger.info(f"【查询提现日志列表】开始监控，平台：{platform}，店铺名：{appendix_flag}.第：{current}页数据！！")

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "referer": "https://tbooking.ctrip.com",
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": "https://tbooking.ctrip.com",
        "cookie": token
    }

    url = f"{BASE_URL}/ntbookingsettlement/ntapi/accountCover/getWithdrawalsLog.xhtml"

    body_json = {"pagination":{"current":current,"pageSize":page_size}}

    response = requests.post(url, headers=headers, proxies=proxies, json=body_json, verify=False)
    status_code = response.status_code
    if status_code != 200:
        logger.error(
            f"【查询提现日志列表】平台：{platform}，店铺名：{appendix_flag}，状态码不正确。status_code={status_code}，响应内容={response.text[:500]}")
        return None

    try:
        ret_json = response.json()
    except Exception as e:
        logger.error(
            f"【查询提现日志列表】平台：{platform}，店铺名：{appendix_flag}，解析JSON失败。响应内容={response.text[:500]}")
        return None
    if ret_json.get("status", 0) == 200:
        logger.info(
            f"【查询提现日志列表】平台：{platform}，店铺名：{appendix_flag}。第：{current}页数据，查询成功！！！！结果={ret_json}")
        return ret_json
    else:
        logger.error(f"【查询提现日志列表】平台：{platform}，店铺名：{appendix_flag}。返回结果错误！！结果：{ret_json}")
        return None

def get_caiwu_list(platform: str, appendix_flag: str, token: str, current: int, page_size: int, proxies=None):
    """
    查询并下载提现日志列表（Excel文件）
    
    Args:
        platform: 平台名称
        appendix_flag: 店铺标识
        token: 登录token/cookie
        current: 当前页码（未使用，保留参数兼容性）
        page_size: 每页大小（未使用，保留参数兼容性）
        proxies: 代理设置
        
    Returns:
        str: 下载的文件路径，失败返回None
    """
    logger.info(f"【查询提现日志列表】开始监控，平台：{platform}，店铺名：{appendix_flag}")

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36",
        "Referer": "https://tbooking.ctrip.com/ntbooking/settlement/ntpage/accountManager/accountCash",
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": "https://tbooking.ctrip.com",
        "Accept": "application/json, text/plain, */*",
        "Cookie": token
    }

    url = f"{BASE_URL}/ntbookingsettlement/ntapi/accountCash/downloadData.xhtml"



    body_str = {"accountType":"0","ticketNo":"","accountBillNo":"","operateStartDate":1775029773000,"operateEndDate":1777535373000,"referenceId":""}
    
    logger.info(f"【查询提现日志列表】请求URL: {url}")
    logger.info(f"【查询提现日志列表】请求体: {body_str}")

    response = requests.post(url, headers=headers, proxies=proxies, json=body_str, verify=False)
    status_code = response.status_code
    
    if status_code != 200:
        logger.error(
            f"【查询提现日志列表】平台：{platform}，店铺名：{appendix_flag}，状态码不正确。status_code={status_code}")
        return None

    # 检查响应类型
    content_type = response.headers.get('Content-Type', '')
    logger.info(f"【查询提现日志列表】响应Content-Type: {content_type}")

    if 'application/octet-stream' in content_type or 'application/vnd.ms-excel' in content_type or 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' in content_type:
        # 是文件流，保存为Excel文件
        try:
            # 生成文件名
            from datetime import datetime
            today_str = datetime.now().strftime("%Y%m%d_%H%M%S")
            down_file_name = f"{platform}_{appendix_flag}_2026年4月_资金账户数据.xlsx"
            
            # 确定保存路径
            import os
            from apps.common.constants import BASE_DIR
            save_dir = os.path.join(BASE_DIR, "out")
            os.makedirs(save_dir, exist_ok=True)
            save_file = os.path.join(save_dir, down_file_name)
            
            # 写入文件
            with open(save_file, 'wb') as f:
                f.write(response.content)
            
            logger.info(f"【查询提现日志列表】平台：{platform}，店铺名：{appendix_flag}，文件下载成功，保存路径：{save_file}")
            return save_file
            
        except Exception as e:
            logger.error(f"【查询提现日志列表】平台：{platform}，店铺名：{appendix_flag}，文件保存失败：{e}")
            logger.exception("详细堆栈信息：")
            return None
    else:
        # 不是文件流，可能是JSON错误信息
        try:
            ret_json = response.json()
            logger.error(f"【查询提现日志列表】平台：{platform}，店铺名：{appendix_flag}，返回类型不正确，Content-Type={content_type}，返回结果：{ret_json}")
        except:
            logger.error(f"【查询提现日志列表】平台：{platform}，店铺名：{appendix_flag}，返回类型不正确，Content-Type={content_type}，返回内容：{response.text[:500]}")
        return None


def _create_detail_from_item(item):
    """从单个订单项（父订单或子订单）创建并返回detail字典"""
    cid = item.get('cid')
    confirm_date_change_fee = float(item.get("dateChangeFeeReduceRelatedEmdFee", 0))
    confirm_tax_diff = float(item.get("taxDiff", 0))
    confirm_price_differential = float(item.get("priceDifferential", 0))
    supplier_service_fee = float(item.get("supplierServiceFee", 0))
    airline_service_fee = float(item.get("airlineServiceFee", 0))

    confirm_service_fee = supplier_service_fee + airline_service_fee
    confirm_rebook_money = float(item.get("totalRebookFee", 0))
    confirm_upgrade_fee = confirm_date_change_fee + confirm_service_fee
    flight_class = item.get("flightClass", "")

    if flight_class == "N":
        old_fee = float(item.get("totalRebookFee", 0))
        old_fee_1 = confirm_date_change_fee + confirm_tax_diff + confirm_price_differential + confirm_service_fee
        logger.error(f"【改签单】改签单号：{cid}，舱位等级为：N(基础经济舱)")
    else:
        old_fee = confirm_date_change_fee + confirm_tax_diff + confirm_price_differential + confirm_service_fee
        old_fee_1 = float(item.get("totalRebookFee", 0))

    if abs(old_fee - old_fee_1) > 0.01:  # 使用浮点数比较
        logger.error(
            f"【改签单】改签单号：{cid}，舱位等级为：{flight_class}, old_fee != old_fee_1.  old_fee={old_fee},old_fee_1={old_fee_1}")

    detail = {
        "cid": cid,
        "confirmDateChangeFee": confirm_date_change_fee,
        "confirmTaxDiff": confirm_tax_diff,
        "confirmPriceDifferential": confirm_price_differential,
        "confirmServiceFee": confirm_service_fee,
        "confirmRebookMoney": confirm_rebook_money,
        "confirmUpgradeFee": confirm_upgrade_fee,
        "oldFee": old_fee
    }
    logger.info(f"【改签单】改签单号：{cid}，舱位等级为：{flight_class}, detail={detail}")
    return detail


def xiecheng_change_order_confirm(token, ret_list, item):
    details = []
    detail = _create_detail_from_item(item)
    details.append(detail)
    child_cnt = item.get("childCnt", 0)
    rbk_id = item.get("rbkId", 0)
    ticket_no = item.get("ticketNo", "")
    flight_class = item.get("flightClass", "")

    if child_cnt > 1:
        # 找到所有相关的子订单 (childCnt=0 且 rbkId 相同)
        child_items = [child for child in ret_list
                       if child.get("ticketNo", "") == ticket_no and child.get('childCnt') == 0]
        logger.info(
            f"【确认改签单】改签单号：{rbk_id}，改签新票号：{ticket_no}，找到{len(child_items)}个子订单。")
        if len(child_items) == 0:
            logger.error(f"【确认改签单】改签单号：{rbk_id}，没有找到子订单！！！")

        for child_item in child_items:
            child_detail = _create_detail_from_item(child_item)
            details.append(child_detail)

    url = f"{BASE_URL}/ntbookingsettlement/ntapi/rebook/auditList/confirm.xhtml"

    body_json = {"rbkLi": [{"details": details, "ticketNo": ticket_no, "flightClass": flight_class, "rbkId": rbk_id}]}

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "referer": "https://tbooking.ctrip.com",
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": "https://tbooking.ctrip.com",
        "cookie": token
    }

    logger.info(f"【确认改签单】改签单号：{rbk_id}，改签新票号：{ticket_no}，开始确认改签单！！！")
    response = requests.post(url, headers=headers, proxies=None, json=body_json, verify=False)
    status_code = response.status_code
    if status_code != 200:
        logger.error(
            f"【确认改签单】改签单号：{rbk_id}，改签新票号：{ticket_no}，状态码不正确。status_codee={status_code}！！！！")
        return None

    ret_json = response.json()
    return ret_json


def monitor_message(platform: str, user_name: str, token: str, proxies=None):
    url = BASE_URL + "/ntbookingoffline/ntapi/feedback/queryFeedbackInit.xhtml"
    # 获取当前日期
    current_date = datetime.now()
    one_day_ago = current_date - relativedelta(days=1)

    start_time = one_day_ago.strftime("%Y-%m-%d")
    end_time = current_date.strftime("%Y-%m-%d")

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "Referer": "https://tbooking.ctrip.com/",
        "Origin": "https://tbooking.ctrip.com",
        "Content-Type": "application/json;charset=UTF-8",
        "cookie": token
    }

    list = []

    ##获取
    body_str = {"type": "QueryList", "PageIndex": 1, "PageSize": 500, "BusinessType": "", "FirstTypeNo": "",
                "Status": "", "OriginForm": 2, "selectSupplier": [],
                "TimeParam": {"StartTime": start_time, "EndTime": end_time}}

    response = requests.post(url, headers=headers, json=body_str, verify=False, proxies=proxies)

    status_code = response.status_code
    if status_code != 200:
        logger.error(f"平台【{platform}】，账号：{user_name},查询失败。状态码不正确：{status_code}")
        return list

    ret_str = response.text
    if 'NO_LOGIN' in ret_str:
        logger.error(f"平台【{platform}】，账号：{user_name},查询失败。登陆失效，请重新登录！！！！")
        return "login again"

    ret_json = response.json()
    total_count = ret_json.get("totalCount", "")
    if total_count == "":
        logger.error(f"平台【{platform}】，账号：{user_name},查询失败。,总数为空！！")
        return list

    list = ret_json.get("records", [])
    logger.info(f"【{platform}】监控消息数据。用户名：{user_name}，返回总数据量：{total_count}")
    return list


##携程增值订单提交确认
def xiecheng_other_product_confirm(token, product_type, product_type_cn, xpurchase_id_list):
    url = f"{BASE_URL}/ntbookingsettlement/ntapi/xPurchase/differConfirm.xhtml"

    body_json = {"useNewAPI": True, "xproductType": product_type, "queryType": 1, "xpurchaseIDs": xpurchase_id_list}

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "referer": "https://tbooking.ctrip.com",
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": "https://tbooking.ctrip.com",
        "cookie": token
    }

    logger.info(f"【确认其他产品】产品类型：{product_type_cn}，操作单数量：{len(xpurchase_id_list)}，开始确认改签单！！！")
    response = requests.post(url, headers=headers, json=body_json, verify=False)
    status_code = response.status_code
    if status_code != 200:
        logger.error(
            f"【确认其他产品】产品类型：{product_type_cn}，操作单数量：{len(xpurchase_id_list)}，确认失败状态码不正确！！！")
        return None

    ret_json = response.json()
    return ret_json


if __name__ == '__main__':
    current_date = datetime.now().strftime("%Y-%m-%d")
