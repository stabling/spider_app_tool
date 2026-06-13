import hashlib
import json
import os
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import requests
from DrissionPage import ChromiumPage, ChromiumOptions
from bs4 import BeautifulSoup
from google.protobuf.json_format import ParseDict
from openpyxl.workbook import Workbook

from apps.common.constants import DOWN_PLATFORM_FREEZE_EXCEL_PATH, DOWN_PLATFORM_ALL_ORDER_EXCEL_PATH
from apps.common.functions import update_json_file_with_lock
from apps.platform.third.qunar_script import get_qa_order_service_grpc_client
from apps.utils.loggings import web_app_log as logger
from service import aftersale_orders_pb2
from apps.utils.locks import qa_order_sync_detail_lock


class CustomJSONEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, set):
            return list(obj)
        elif isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)



BASE_URL = "https://quark.taobao.com"


class SliderCaptchaDemo(object):
    URL = "https://fsc.fliggy.com/#/medicalCenter/processCenter/processDetails?tabKey"
    TIME_OUT = 20

    def __init__(self, user, pwd):
        self.user = user
        self.pwd = pwd
        self.chrome_page = None
        self.panel_element = None

    def loadLoginPage(self):
        # 初始化DrissionPage
        co = ChromiumOptions()
        self.chrome_page = ChromiumPage(co)
        self.chrome_page.get(SliderCaptchaDemo.URL, timeout=5)
        if self.judge_show():
            cookies_ = self.chrome_page.cookies(all_domains=True)
            cookie_str = ""
            for _ in cookies_:
                cookie_str += f"{_.get('name')}={_.get('value')}; "
            token = cookie_str
            return token

        # 输入用户名
        self.chrome_page.ele('#fm-login-id').clear().input(self.user)
        time.sleep(1)
        # 输入密码
        self.chrome_page.ele('#fm-login-password').clear().input(self.pwd)
        time.sleep(1)
        # 点击登录按钮
        self.chrome_page.ele("tag=button@@class:password-login").click()
        time.sleep(5)
        token = None
        if self.judge_show():
            cookies_ = self.chrome_page.cookies()
            cookie_str = ""
            for _ in cookies_:
                cookie_str += f"{_.get('name')}={_.get('value')}; "
            token = cookie_str + ";LOGIN_MODE=uic"
        ##完全关闭浏览器进程
        # self.chrome_page.quit()
        return token

    # 判断是否完成操作
    def judge_show(self):
        time.sleep(2)
        # show = "return document.getElementsByClassName('tc-captcha tc-drag')"
        # show_is = self.driver.execute_script(show)
        # return len(show_is) > 0
        info_manage_ele = self.chrome_page.ele("@text():首页")
        if info_manage_ele:
            return True


def login(user_name, password):
    """
    登录阿里境内，获取token
    :param user_name: 用户名
    :param password: 密码
    :return: token字符串，失败返回None
    """
    tc_slide = SliderCaptchaDemo(user_name, password)
    token = tc_slide.loadLoginPage()
    if token is None:
        logger.info(f"账户：{user_name} 登录失败！！")
    else:
        logger.info(f"账户：{user_name} 登录成功！！，token：{token}")
    return token


def get_user_info(token: str):
    """
    阿里境内获取用户信息
    :param base_url: 基础url，例如 https://travel.17u.cn
    :param token: accessToken
    :return: 用户信息的json对象，失败返回None
    """

    return None


def down_excel(platform: str, current_date: str, user_name: str, appendix_flag: str, token: str, proxies=None):
    '''
    阿里境内冻结文件下载
    :param current_date 当前日期，格式为 2025-06-24
    :param user_name: 用户名
    :param appendix_flag: 账号标识
    :param token: 用户token
    :param proxies: 代理配置
    :return:
    '''

    ##output_file输出文件

    output_path = f"{DOWN_PLATFORM_FREEZE_EXCEL_PATH}/{current_date}/{platform}"
    if not os.path.exists(output_path):
        os.makedirs(output_path)

    file_name = f"{current_date}_{platform}_{appendix_flag}_冻结明细.xlsx"
    output_file = f"{output_path}/{file_name}"

    if os.path.exists(output_file):
        logger.info(f"Excel文件:{output_file} 已存在，跳过下载！")
        return output_file

    url = f"{BASE_URL}/fbi/.json?action=report/ReportDownloadAction&event_submit_doDownloadWidgetData=true"
    # url = f"{BASE_URL}/fbi/.json?action=report/ReportDownloadAction&event_submit_doDownloadPreCheck=true"

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "referer": "https://quark.taobao.com/",
        "Cookie": token
    }

    endDate = datetime.strptime(current_date, "%Y-%m-%d")
    startDate = endDate - timedelta(days=30)
    startTime = str(startDate)
    endTime = str(endDate)
    body_json_str = {"reportId": 1564230, "widgetId": "mm2j1wceg_5b5yrw", "queryId": "mm2j1wf72_zwwjgp",
                     "dataType": "unifiedTable",
                     "reportIdToken": "MFiKuv2/9PI8HZ9Mxjnel9UPkPjdj4As/sA2jrnz5hYDyCPB1HGpVPYPLjh8WCc/NKhhrZM/fFoQjyT5X/BhiglzRLOizHu8rctgSEioQ4HGG7MkzuInqeCFwWdP/7v/N1TawBtMXp4dlln08fQG24JfqHTDRfyeQTJRjy8+LuN6hnfLUBqMW7B13w0/pogQgCcn3D/e27qfr3JD31mtXQpEiAnDIpBT0rRtgNDxbMZwkJsNGobbE1g6kA4rMbUZwZdtRgm973F9LmBJfY+GAF14uciUpbz9UM/saaf2Y5nhwiMIJgKxVog+E72RDCiA1zQkd/M0fXLTh+GRFwimnQ==",
                     "secureParams": "abIl64YS6ln6J0ovBvQi5M0oTlw35o2vDM7LKnW9nLhjq+J81frUOtH8Zk4ecvFS4Ztumzb2cYAuNznC3n7QOFy8uaGzx1+gaqwyuj8e7M/voEpQyEyuFTr2A0L2UTUPpUMkvNRwGXDt04JOaYDoghRLrfT10Tr+b3evr8FGLM2ZLJXLQjRbq58cgHfAytGh5nIU/sjOZQyRyKlrSK2kHSI+oxfW6fAVOL4+JZ852LRlC77671708FgwDpGAr6KYPfCfLD0DAQP9/eXyzqKLT14rfP1odOgZ8jwCq3eGzn4yKA5ekTFUcDytnvD+zIrfEcysHbaOfK24fIqbaho8MQ==",
                     "metaTime": "2024-10-28 21:30:49", "configs": [{"datasetGuid": 55170239, "type": "download",
                                                                     "config": {"env": "view", "fileType": "excel",
                                                                                "skipComplexFields": False,
                                                                                "skipAclt": False, "notifyWay": [],
                                                                                "fileName": "商家国际资金冻结对账报表"}},
                                                                    {"datasetGuid": 55170239, "type": "datasetId"},
                                                                    {"datasetGuid": 55170239, "type": "count",
                                                                     "config": {"needCount": True}},
                                                                    {"datasetGuid": 55170239, "type": "field",
                                                                     "config": {"guids": ["mm2j1xb5d_1nms7w",
                                                                                          "mm2j1xc5u_iikh9n",
                                                                                          "mm2j219zt_t2vq2f",
                                                                                          "mm2j21ufw_sk4wb2",
                                                                                          "mm2j1xec3_q150ib",
                                                                                          "mm2j1zgve_2w0ngb",
                                                                                          "mm2j2077z_msqax2",
                                                                                          "mm2j208mg_51cgss",
                                                                                          "mm2j20a1u_jan09s"]}},
                                                                    {"datasetGuid": 55170239, "type": "condition",
                                                                     "config": {"id": "mm2j23dng_55o9i7",
                                                                                "name": "en-mm2j23dng_n6371e",
                                                                                "value": startTime,
                                                                                "valueType": "dateTimePicker"}},
                                                                    {"datasetGuid": 55170239, "type": "condition",
                                                                     "config": {"id": "mm2j23hfs_m2rx4z",
                                                                                "name": "en-mm2j23hfs_kndrgt",
                                                                                "value": endTime,
                                                                                "valueType": "dateTimePicker"}},
                                                                    {"datasetGuid": 55170239, "type": "condition",
                                                                     "config": {"id": "mm2j24woq_l1nkxa",
                                                                                "name": "en-mm2j24woq_tcew5b",
                                                                                "value": "", "valueType": "text"}},
                                                                    {"datasetGuid": 55170239, "type": "condition",
                                                                     "config": {"id": "mm2j256nv_kcdsz4",
                                                                                "name": "en-mm2j256nv_daug31",
                                                                                "value": "已冻结",
                                                                                "valueType": "select"}},
                                                                    {"datasetGuid": 55170239, "type": "condition",
                                                                     "config": {"id": "mm2j26e8f_2uj80e",
                                                                                "name": "agentIds",
                                                                                "value": "5124,5324,4615",
                                                                                "valueType": "text"}}]}
    # 1. 将字典转换成 JSON 字符串

    json_str = json.dumps(body_json_str, cls=CustomJSONEncoder, ensure_ascii=False)  # ensure_ascii=False 保留中文
    # 2. 对整个 JSON 字符串进行 URL 编码
    url_encoded_str = quote(json_str)
    # print(url_encoded_str)
    body_str = f"params={url_encoded_str}"
    # print(body_str)

    poll_key = ""

    setup1_response = requests.post(url, headers=headers, proxies=proxies, data=body_str, verify=False)
    setup1_json = setup1_response.json()
    ret_code = setup1_json.get("code")
    if ret_code == 0:
        poll_key = setup1_json.get("data")

    if poll_key is None:
        logger.error(f"【阿里国际】调用导出获取poll_key失败！！返回json对象={setup1_json}")
        return None

    ##TODO 循环调用https://quark.taobao.com/fbi/.json?action=common/downloadAction&event_submit_doGetDownloadTips=true 获取下载结果以及下载文件名

    for i in range(1, 10):
        url = f"{BASE_URL}/fbi/.json?action=common/downloadAction&event_submit_doGetDownloadTips=true"
        body_str = f"pollKey={poll_key}"
        setup2_response = requests.post(url, headers=headers, proxies=proxies, data=body_str, verify=False)
        setup2_json = setup2_response.json()
        ret_code = setup2_json.get("code")
        status_val = setup2_json.get("data", {}).get("status")

        if ret_code == 0 and status_val == "success":
            file_name = setup2_json.get("data", {}).get("fileName")
            logger.info(f"【阿里国际】用户名：{user_name},生成结果成功！！！！file_name={file_name}")
            break
        else:
            logger.info(f"【阿里国际】用户名：{user_name},还未生成结果！！！！ret_code={ret_code},status_val={status_val}")
            time.sleep(5)

    file_oss_key = None
    task_id = None
    url = f"{BASE_URL}/dashboard/downloads.htm"
    setup3_response = requests.get(url, headers=headers, proxies=proxies, verify=False)
    if setup3_response.status_code == 200:
        setup3_html = setup3_response.text
        soup = BeautifulSoup(setup3_html, 'html.parser')
        file_name_input = soup.find('input', {'class': 'file-name', 'value': file_name})

        if file_name_input:
            # 找到同级的file-oss-key元素
            file_oss_key_input = file_name_input.find_previous_sibling('input', {'class': 'file-oss-key'})
            if file_oss_key_input:
                file_oss_key = file_oss_key_input['value']

                logger.info(f"匹配的file-oss-key值为:{file_oss_key}")
                tr = file_name_input.find_parent('tr')
                if tr:
                    task_id = tr.get('data-id')
                    logger.info(f"匹配的tr的data-id值为:{task_id}")

            else:
                logger.error("未找到对应的file-oss-key")
                return None
        else:
            logger.error("未找到指定的file-name")
            return None

    file_name_encode = quote(file_name)
    ###down下载文件
    down_url = f"{BASE_URL}/.dox?action=DashboardAction&event_submit_doDownloadLocal=true&taskId={task_id}&fileOssKey={file_oss_key}&fileType=xlsx&fileName={file_name_encode}"

    down_response = requests.get(down_url, headers=headers, proxies=proxies, verify=False)
    if down_response.status_code != 200:
        logger.error(f"文件名：{file_name}，下载失败，状态码：{down_response.status_code}")
        return None

    with open(output_file, "wb") as f:
        f.write(down_response.content)
    logger.info(f"Excel文件:{output_file} 下载成功！")
    return output_file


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


def get_sign(_m_h5_tk_val, timestamp, app_key, req_data):
    # sign_str = transactionID + dep_airport_code + arr_airport_code + departure_date
    # 创建 MD5 对象
    md5_hash = hashlib.md5()

    # 更新哈希对象（必须编码为 bytes）
    sign_str = f"{_m_h5_tk_val}&{timestamp}&{app_key}&{req_data}"
    logger.info(f"待加密字符串：{sign_str}")
    md5_hash.update(sign_str.encode('utf-8'))
    sign = md5_hash.hexdigest()
    return sign


def get_alipay_violation_record_and_sync_data(platform_name, token, qa_sync_order_detail_path, sync_qa_order_detail_map,
                                              proxies=None):
    """
    飞猪查询违规列表
    """

    cookies = cookie_str_to_dict(token)
    _m_h5_tk = cookies.get("_m_h5_tk")
    _m_h5_tk_enc = cookies.get("_m_h5_tk_enc")

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "referer": "https://fsc.fliggy.com/",
        "origin": "https://fsc.fliggy.com",
        "Cookie": token
    }

    if _m_h5_tk is None:
        logger.error(f"【阿里国际】cookie没有包含_m_h5_tk，获取cookie异常！！！")
        return None

    app_key = "12574478"

    timestamp = int(time.time() * 1000)

    req_data = '{"violationStatus":null,"pageNum":1,"pageSize":200,"callSource":null,"hotelSubAccount":0}'
    _m_h5_tk_val = _m_h5_tk.split("_")[0]
    sign = get_sign(_m_h5_tk_val, timestamp, app_key, req_data)
    encode_req_data = quote(req_data)
    list_url = f"https://h5api.m.fliggy.com/h5/mtop.fliggy.punish.detail.list/1.0/?jsv=2.7.4&appKey={app_key}&t={timestamp}&sign={sign}&v=1.0&type=originaljson&dataType=json&api=mtop.fliggy.punish.detail.list&data={encode_req_data}"
    response = requests.get(list_url, headers=headers, proxies=proxies, verify=False)
    status_code = response.status_code
    if status_code != 200:
        logger.error(f"【飞猪查询违规列表】获取cookie异常，状态码不正确。status_codee={status_code}！！！！")
        return None

    ret_json = response.json()
    ret_str = str(ret_json.get("ret", []))
    if "SUCCESS" in ret_str:
        total = ret_json.get("data", {}).get("total", 0)
        logger.info(f"【飞猪查询违规列表】查询总数：{total}")
        ret_data_list = ret_json.get("data", {}).get("data", [])
    else:
        logger.error(f"【飞猪查询违规列表】查询异常。ret_str={ret_str}")


def get_alipay_quality_and_sync_data(platform_name, token, qa_sync_order_detail_path, sync_qa_order_detail_map,
                                     proxies=None):
    '''
    查询阿里商家赔付对账报表
    '''

    ###list下载地址
    list_url = f"{BASE_URL}/fbi/.json?action=report/WidgetAction&event_submit_doGetWidgetData=true&componentName=fbi-common-table&_widgetId=mm2j16j8j_q5fcpv&_ts_=md8l3zlt"
    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "referer": "https://quark.taobao.com/",
        "Cookie": token
    }

    end_date = datetime.now()
    start_date = end_date - timedelta(days=30)
    start_time = str(start_date.strftime("%Y-%m-%d"))
    end_time = str(end_date.strftime("%Y-%m-%d"))

    body_json = {"widgetId": "mm2j16j8j_q5fcpv", "queryId": "mm2j16njf_kxseku", "dataType": "unifiedTable",
                 "configs": [{"datasetGuid": 55134264, "type": "datasetId"},
                             {"datasetGuid": 55134264, "type": "count", "config": {"needCount": True}},
                             {"datasetGuid": 55134264, "type": "field", "config": {
                                 "guids": ["mm2j16sky_6hxsut", "mm2j16tpo_dd4lk5", "mm2j16v1s_tsb3w5",
                                           "mm2j16vz6_fdtf9p", "mm2j16ww0_me78ua", "mm2j16y0r_i8t37t",
                                           "mm2j16yy3_a0dnd1", "mm2j1700z_ikho1p", "mm2j1710m_eris7t",
                                           "mm2j171xy_h13quh", "mm2j172y2_mg4rzw", "mm2j174rc_skux33"]}},
                             {"datasetGuid": 55134264, "type": "condition",
                              "config": {"id": "mm2j1dvc4_7ci8xt", "name": "店铺id", "value": "",
                                         "valueType": "text"}}, {"datasetGuid": 55134264, "type": "condition",
                                                                 "config": {"id": "mm50foi9k_y4uwi3",
                                                                            "name": "en-mm50foi9k_27jx7r",
                                                                            "value": "", "valueType": "text"}},
                             {"datasetGuid": 55134264, "type": "condition",
                              "config": {"id": "mm50fo4d4_6jj7vp", "name": "en-mm50fo4d4_dp6h2c", "value": "",
                                         "valueType": "text"}}, {"datasetGuid": 55134264, "type": "condition",
                                                                 "config": {"id": "mm50fozko_ez1pcw",
                                                                            "name": "en-mm50fozko_cra5dw",
                                                                            "value": "", "valueType": "text"}},
                             {"datasetGuid": 55134264, "type": "condition",
                              "config": {"id": "mm50fpffz_0djaox", "name": "en-mm50fpffz_daehgb", "value": "",
                                         "valueType": "text"}}, {"datasetGuid": 55134264, "type": "condition",
                                                                 "config": {"id": "mm50fs17m_lh7mno",
                                                                            "name": "en-mm50fs17m_fs4pa5",
                                                                            "value": "平台划扣商家",
                                                                            "valueType": "select"}},
                             {"datasetGuid": 55134264, "type": "condition",
                              "config": {"id": "mm50fdx93_govr46", "name": "en-mm50fdx93_0hgjiw",
                                         "value": {"start": start_time, "end": end_time},
                                         "valueType": "dateTimeRange"}},
                             {"datasetGuid": 55134264, "type": "condition",
                              "config": {"id": "mm50fijir_olpxc1", "name": "agentIds", "value": "5124,5324,4615",
                                         "valueType": "text"}},
                             {"datasetGuid": 55134264, "type": "pagination", "config": {"limit": 100, "offset": 0}}],
                 "reportIdToken": "BNxKbo9IpdVg4G1qeT11JQKaSBysXwInjTVA22JmkdzGPZXfCRMXycUtk2kfuqyv2BGvjmqfgVq9Vxot4cW2Xvq3L5uAMx70vWEaKu5x/F5p4gx7JX6Rti7vQgrb2evmXlSHHvcvwCFiP0wLXjDB3j+byDRX6FglQ4IDSiJyDK9F2gyyMtzZ96y5AbW/H15zievviVz6CGVyebzakOJdrAtq+/zZkC7nxAjvng9IA3DoJLNqbQiRPES0JHZ4rDjKEoh2bIfcmzqM+mfN+s6NLH6+8L4mqghivRRDhggQMAHq9fDXUj/ZFplMX0Ip9TfLkmaC9l6KRbNmMFlnDR8eLQ==",
                 "secureParams": "B2Y1abnouDzOEOz6ytpcQUCGrfu9G0XT/56Iy7doWuC1OcPL9bokG5Fz9PDfkEmJdD2fymn39fyxisccGpe4yFr5JZkovvbSvn7LQ3/2tv5KfnDFtMSUCBob2eAY7xvLvhmYI6muaxd9tj9E9R6ifUShltRMXJZf/g/wNAlFiy3yLvw2MLZwHIj14tJv/g2IvFHohMjy8MYyloWg80nTxntl345thcMYRIaogzAN9QDJVFjEHwyai9Y1QBCpWj5tJyRniM0H8nSYcQGu1fRPGf7s9MFl6Wxp8GUVaEZY8AATjuekGBobxtC8zc3Wbb6KcPvRBO/x5LcLXDE6WW9wZQ==",
                 "metaTime": "2024-12-23 11:16:47", "needDebugInfo": False, "reportId": 1564195}

    body_json_str = json.dumps(body_json, cls=CustomJSONEncoder, ensure_ascii=False)  # ensure_ascii=False 保留中文
    # 2. 对整个 JSON 字符串进行 URL 编码
    url_encoded_str = quote(body_json_str)
    body_str = f"params={url_encoded_str}"

    response = requests.post(list_url, headers=headers, data=body_str, proxies=proxies, verify=False)
    content_type = response.headers.get('Content-Type', '')
    if 'text/html' in content_type:
        login_again = response.text.find("登录中心")
        if login_again > 0:
            logger.error(f"【阿里质检单】登录失效需要重新登录！")
            return "login again"

    if response.status_code != 200:
        logger.info(f"【阿里质检单】查询失败，状态码：{response.status_code}")
        return None

    ret_json = response.json()

    ret_code = ret_json.get("code", None)
    if ret_code is None or ret_code != 0:
        logger.error(f"【阿里质检单】查询失败，返回码：{ret_json}")
        return None

    ret_val_json = ret_json.get("data", {}).get("value", {})

    count = ret_val_json.get("page", {}).get("count", 0)
    logger.info(f"【阿里质检单】查询成功，总共有{count}条风险订单！！！！")
    field_names = [
        "赔付单号", "大淘订单号", "飞猪订单号", "关联订单号",
        "赔付创建时间", "赔付状态", "金额", "币种",
        "赔付出账时间", "工单类型", "赔付原因", "店铺id"
    ]

    # 存储所有记录的列表
    all_records = []

    for record in ret_val_json.get("values", []):
        current_record = {}
        for i, field in enumerate(record):
            current_record[field_names[i]] = field["v"]
        all_records.append(current_record)

    for record in all_records:
        ota_order_numbers = []
        ##订单号
        ota_order_number = record.get("飞猪订单号", "")
        ##质检任务号
        external_ref_id = record.get("赔付单号", "")
        ota_order_numbers.append(ota_order_number)
        ##赔付金额
        final_charge = record.get("金额", "")
        ##违约金
        final_penalty = 0
        ##日志详情
        ota_qa_operation_logs = []

        ###创建时间
        ota_create_time = record.get("赔付创建时间", "")
        ##问题类型
        qa_issue_type = record.get("工单类型", "")
        ##扣款状态
        ota_qa_deduction_code = record.get("赔付状态", None)
        ##流程状态
        ota_qa_operation_code = 0
        ##质检单结束时间
        ota_operation_dead_line = record.get("赔付出账时间", "")

        qa_operation_log = {
            "external_ref_id": external_ref_id,
            "operator": "",
            "operation_time": record.get("赔付出账时间", ""),
            "operation": "",
            "remark": record.get("赔付原因", "")
        }

        ota_qa_operation_logs.append(qa_operation_log)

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
                "ota_qa_operation_logs": ota_qa_operation_logs,
                "ota_create_time": ota_create_time,
                "qa_issue_type": qa_issue_type,
                "ota_qa_deduction_status": ota_qa_deduction_code,
                "ota_qa_operation_status": ota_qa_operation_code,
                "order_type_info": {"order_type": 1, "source": platform_name, "remark": "脚本拉取"},
                "ota_operation_dead_line": ota_operation_dead_line
            }
        }
        try:
            is_sync_info = True

            if ota_qa_deduction_code == "0":
                is_exist = sync_qa_order_detail_map.get(external_ref_id, None)
                if is_exist is not None:
                    is_sync_info = False

            ##如果没有存储在本地，则进行数据同步
            if is_sync_info:
                qa_order_service_grpc_client = get_qa_order_service_grpc_client()
                request_from_json = ParseDict(dict_data, aftersale_orders_pb2.QaOrderRequest())
                # logger.info(f"质检任务号：{external_ref_id},同步的参数：{request_from_json}")
                ret_response = qa_order_service_grpc_client.ImportQaOrder(request_from_json)
                ret_status = ret_response.base_response.status
                if ret_status == 0:
                    logger.info(f"质检任务号：{external_ref_id},同步成功。")
                    ##同步成功后，不需要再去查询详情
                    sync_qa_order_detail_map[external_ref_id] = True
                    content_dict = {"external_ref_id": external_ref_id}
                    update_json_file_with_lock(qa_sync_order_detail_path, qa_order_sync_detail_lock, content_dict)

                else:
                    logger.error(f"质检任务号：{external_ref_id},同步失败：{ret_response.base_response.message}")
            else:
                logger.info(f"质检任务号：{external_ref_id},已是赔付状态，并且已同步过allblue。不再进行同步！！")
                continue
        except Exception as e:
            logger.error(f"质检任务号：{external_ref_id},同步失败：{str(e)}")


def down_order_list_excel(platform: str, type_json, down_date: str, user_name: str, appendix_flag: str, token: str,
                          proxies=None):
    '''
    阿里业务平台订单列表  ---暂时没用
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
        logger.error(f"【阿里业务平台下载】用户名：{user_name},类型不正确!!!类型：{type_json}")
        return None

    output_file = f"{output_path}/{down_date}_{platform}_{appendix_flag}_{type_name_cn}.xlsx"

    if os.path.exists(output_file):
        logger.info(f"Excel文件:{output_file} 已存在，跳过下载！")
        return output_file

    type_ = type_json.get("type_", 0)

    date_obj = datetime.strptime(down_date, "%Y-%m-%d")

    # 获取当前时间的小时、分钟、秒、微秒
    now = datetime.now()
    custom_time = date_obj.replace(
        hour=now.hour,
        minute=now.minute,
        second=now.second,
        microsecond=now.microsecond
    )

    # 转换为 UTC 并格式化
    utc_time = custom_time.astimezone(timezone.utc)
    iso_format = utc_time.isoformat(timespec="milliseconds").replace("+00:00", "Z")

    cookies = cookie_str_to_dict(token)
    xsrf_token = cookies.get("XSRF-TOKEN")
    logger.info(f"【阿里业务平台下载】用户名：{user_name},获取到的x-xsrf-token={xsrf_token}")

    data_size = 10000
    ### 出票列表
    if type_ == 1:
        url = f"https://saas.flight.fliggy.com/tp/liteorder/query?_input_charset=UTF-8&_output_charset=UTF-8"
        body_json = {"count": data_size, "start": 0, "sortType": 2, "tradeType": 1, "sellBizStatus": [],
                     "payTimeRange": [iso_format, iso_format], "orderSignBO": {}, "tpOrderExtra": {},
                     "autoRefresh": False}

    ## 退票列表
    elif type_ == 2:
        url = f""
        body_json = {}
    ## 改签列表
    elif type_ == 3:
        url = f""
        body_json = {}
    else:
        logger.error(f"【阿里业务平台下载】类型：用户名：{user_name}，类型不正确!!!类型：{type_}")
        return None

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "referer": "https://saas.flight.fliggy.com/common/index",
        "x-xsrf-token": xsrf_token,
        "cookie": token
    }

    response = requests.post(url, headers=headers, proxies=proxies, json=body_json, verify=False, stream=True)
    status_code = response.status_code
    if status_code != 200 and status_code != 201:
        logger.error(
            f"【阿里业务平台下载】类型：{type_name_cn}，用户名：{user_name}，状态码不正确。status_codee={status_code}！！！！")
        return None

    content_type = response.headers.get("Content-Type", "")
    if "application/json" in content_type:
        ret_json = response.json()
        count = ret_json.get("module", {}).get("count", None)
        if count is None:
            logger.error(f"【阿里业务平台下载】类型：{type_name_cn}，用户名：{user_name}，查询结果为空！！！！")
            return None

        if int(count) > data_size:
            logger.error(f"【阿里业务平台下载】类型：{type_name_cn}，用户名：{user_name}，数据量过大，请检查！！！！")
            return None

        logger.info(f"【阿里业务平台下载】类型：{type_name_cn}，用户名：{user_name}，查询出总数：{count}")
        data_array = ret_json.get("module", {}).get("data", [])

        # 创建Excel工作簿
        wb = Workbook()
        ws = wb.active
        # 设置列头
        headers = [
            "处理截止时间",
            "当前处理人",
            "飞猪订单号",
            "订单状态",
            "支付时间",
            "航段/航班号/舱位/起飞时间",
            "航司",
            "航程类型",
            "PNR",
            "乘机人姓名",
            "联系人手机号",
            "产品类型"
        ]
        # 写入列头
        ws.append(headers)

        for data_json in data_array:
            ##处理截止时间
            serve_deadline = data_json.get("tpOrderExtra", {}).get("serveDeadline", "")
            serve_deadline_object = datetime.fromtimestamp(int(serve_deadline) / 1000)
            serve_deadline_format = serve_deadline_object.strftime("%Y-%m-%d %H:%M:%S")
            ##处理人
            operator = data_json.get("operator", "")

            ##显示锁单按钮
            show_lock_btn = data_json.get("showLockBtn", False)
            ##显示解锁按钮
            show_unlock_btn = data_json.get("showUnLockBtn", False)
            ##飞猪订单号
            sell_out_order_id = data_json.get("sellOutOrderId", "")
            ##订单状态                  "sellBizStatus"   1表示待支付，2表示待出票，3表示已完成，4表示已取消
            sell_biz_status = data_json.get("sellBizStatus", 0)
            ##支付时间
            pay_time = data_json.get("payTime", "")
            pay_time_object = datetime.fromtimestamp(int(pay_time) / 1000)
            pay_time_format = pay_time_object.strftime("%Y-%m-%d %H:%M:%S")
            ##航段/航班号/舱位/起飞时间
            segment_list = data_json.get("segmentVOList", [])
            seqment_str = ""
            for segment_json in segment_list:
                ##出发城市编码
                dep_city = segment_json.get("tpOrderSegmentDO", {}).get("depCity", "")
                ##到达城市编码
                arr_city = segment_json.get("tpOrderSegmentDO", {}).get("arrCity", "")
                ##起飞时间
                dep_time = segment_json.get("tpOrderSegmentDO", {}).get("depTime", "")
                dt_object = datetime.fromtimestamp(int(dep_time) / 1000)
                dep_time_format = dt_object.strftime("%Y-%m-%d %H:%M:%S")
                ##航班号
                flight_no = segment_json.get("tpOrderSegmentDO", {}).get("flightNo", "")
                ##舱位
                cabin = segment_json.get("tpOrderSegmentCabinBO", {}).get("cabin", "")
                seqment_str += f"{dep_city}-{arr_city},{flight_no},{cabin},{dep_time_format}\r\n"

            ##航司
            airline = str(data_json.get("airlines", ""))
            ##航程类型 1单程，2往返，3多程
            trip_type = data_json.get("tripType", "")

            ##PNR
            pnrs = str(data_json.get("pnrs", ""))
            ##乘机人姓名
            passenger_names = str(data_json.get("passengerNames", ""))
            ##联系人手机号
            phone = data_json.get("phone", "")
            ##产品类型
            orderServiceType = data_json.get("orderSignBO", {}).get("orderServiceType", "")

            if sell_biz_status == 1:
                order_status = "待支付"
            elif sell_biz_status == 2:
                order_status = "待出票"
            elif sell_biz_status == 3:
                order_status = "已完成"
                serve_deadline_format = "耗时" + data_json.get("orderDuration", 0)
            elif sell_biz_status == 4:
                order_status = "已取消"
            else:
                order_status = "未知"

            if trip_type == 1:
                trip_type_name = "单程"
            elif trip_type == 2:
                trip_type_name = "往返"
            elif trip_type == 3:
                trip_type_name = "多程"
            else:
                trip_type_name = "未知"

            if orderServiceType == 1:
                order_service_type_name = "普通订单"
            elif orderServiceType == 2:
                order_service_type_name = "金牌订单"
            elif orderServiceType == 3:
                order_service_type_name = "极速订单"
            elif orderServiceType == 4:
                order_service_type_name = "限时免费"
            elif orderServiceType == 5:
                order_service_type_name = "延时订单"
            elif orderServiceType == 6:
                order_service_type_name = "精选"
            else:
                order_service_type_name = "未知"

            row = [serve_deadline_format,
                   operator + f" {'锁单' if show_lock_btn else ''}" + f" {'解锁' if show_unlock_btn else ''}",
                   sell_out_order_id, order_status, pay_time_format, seqment_str, airline, trip_type_name, pnrs,
                   passenger_names, phone, order_service_type_name]
            ws.append(row)
        wb.save(output_file)
        logger.info(f"Excel文件:{output_file}。保存成功！")
        return output_file
    else:
        logger.error(
            f"【阿里业务平台下载】类型：{type_name_cn}，用户名：{user_name}，返回结果错误。status_codee={status_code}！！！！")
        return None


def down_order_type_excel(platform: str, type_json, down_date: str, user_name: str, appendix_flag: str, token: str,
                          proxies=None):
    '''
    阿里业务平台下载订单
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
        logger.error(f"【阿里业务平台下载】用户名：{user_name},类型不正确!!!类型：{type_json}")
        return None

    output_file = f"{output_path}/{down_date}_{platform}_{appendix_flag}_{type_name_cn}.xlsx"

    if os.path.exists(output_file):
        logger.info(f"Excel文件:{output_file} 已存在，跳过下载！")
        return output_file

    type_ = type_json.get("type_", 0)

    url = f"{BASE_URL}/fbi/.json?action=report/ReportDownloadAction&event_submit_doDownloadWidgetData=true"

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "referer": "https://quark.taobao.com/",
        "Cookie": token
    }

    start_time = down_date + " 00:00:00"
    end_time = down_date + " 23:59:59"

    if type_ == 1:
        body_json_str = {"reportId": 1563824, "widgetId": "mm2irodol_9g0740", "queryId": "mm2irozsy_dmnuyd",
                         "dataType": "unifiedTable",
                         "reportIdToken": "j1ZZM3h8+f367O/jC6THsrp2w3k17nIHH64NEXyKdTk3Dcx3GAzXjLp8OzomLSAzYA184yJQFhnqix4qrQ+SNT855t8mVoI+WAmRHeDmzgmAVHur527hV14pu3/7NKSp1A+Wj+uoEsO53m539qPMcrsMsAsKfB8tSWMZ891BP/MS80FQaezQsAeIG5DILFUJER9JU8HPOrvsA6u5vNCD+zLJxH8dDgrB2M/JolNlfttvpF8CnUQB/ntehAhz5t2/5JwasSKzPfaLWPdIhMRXsP7ZN/ScB/XwLZh5Ap1XlynNyIhbKlHmn+lTodHXoWB5bGKTCgbj8Deuj0RjNxWEHA==",
                         "secureParams": "SSNQF6WB0RPDpbaTYbinRjUrAVzd5VkBKqGcf6k7vPIGi0pWJuNSF7OkBgxAtYtojHeX2sWEuw5PZYckgmFI/ynfW5/7zjkeypzz0c9JFErn9fv2jqjczS1V7fCaCCiiADNs3cal7mJKFOiw+lqPyYgyAoL89Ohto3L9kDHPH9nVu41tggsuv/yAAfKyi6ZN4bUHhBTqGO9HWCVhu+7B0m1LKt5QDbEIjMVdjdsQqLiCc9eqJsrH/6u4gyWPaGRjxYXItTSTTF//9jp+eSzBqKIcwYSvuQpuwCUyYgrhUqG7vxbCl8eaIl4UaXjnUlK7DPW+ve2uDEon6jsDE775WQ==",
                         "metaTime": "2024-12-23 16:36:29", "configs": [{"datasetGuid": 55113230, "type": "download",
                                                                         "config": {"env": "view", "fileType": "excel",
                                                                                    "skipComplexFields": False,
                                                                                    "skipAclt": False, "notifyWay": [],
                                                                                    "fileName": "商家出票对账报表"}},
                                                                        {"datasetGuid": 55113230, "type": "datasetId"},
                                                                        {"datasetGuid": 55113230, "type": "count",
                                                                         "config": {"needCount": True}},
                                                                        {"datasetGuid": 55113230, "type": "field",
                                                                         "config": {"guids": ["mm2iruh10_5gozhk",
                                                                                              "mm2irv6n6_nfkels",
                                                                                              "mm2irviy7_y8dze9",
                                                                                              "mm2irw47y_lmi81i",
                                                                                              "mm2irwiaw_bg4nd9",
                                                                                              "mm2irws60_u137sn",
                                                                                              "mm2irx67m_870nps",
                                                                                              "mm2irxhlr_8dr0av",
                                                                                              "mm2irxsvr_r5hnkj",
                                                                                              "mm2iryau2_dm8tjc",
                                                                                              "mm2iryjcj_q9a311",
                                                                                              "mm2iryrsp_ldabqn",
                                                                                              "mm2irz4b6_b98j1f",
                                                                                              "mm50s8sh6_5dbped",
                                                                                              "mm2irzv88_l8z5z4",
                                                                                              "mm2is07lj_q4r35o",
                                                                                              "mm2irzjsl_1ky4bf",
                                                                                              "mm2ssyqdv_6xdkte",
                                                                                              "mm2is1egl_profpv",
                                                                                              "mm2is1nc1_wqgz7n",
                                                                                              "mm2srfqlj_6srdgr",
                                                                                              "mm2is1wom_myuf7x",
                                                                                              "mm2is26cr_wi6881",
                                                                                              "mm2is2g2a_yfpae8"]}},
                                                                        {"datasetGuid": 55113230, "type": "condition",
                                                                         "config": {"id": "mm2k2i7jl_6jvy2x",
                                                                                    "name": "en-mm2k2i7jl_72k8g7",
                                                                                    "value": start_time,
                                                                                    "valueType": "dateTimePicker"}},
                                                                        {"datasetGuid": 55113230, "type": "condition",
                                                                         "config": {"id": "mm2k2ieuw_g48bh4",
                                                                                    "name": "en-mm2k2ieuw_k1e7m6",
                                                                                    "value": end_time,
                                                                                    "valueType": "dateTimePicker"}},
                                                                        {"datasetGuid": 55113230, "type": "condition",
                                                                         "config": {"id": "mm2is2yu9_lkck02",
                                                                                    "name": "en-mm2is2yu9_3eqevk",
                                                                                    "value": start_time,
                                                                                    "valueType": "dateTimePicker"}},
                                                                        {"datasetGuid": 55113230, "type": "condition",
                                                                         "config": {"id": "mm2is3tli_bqdjpv",
                                                                                    "name": "en-mm2is3tli_e6bkxt",
                                                                                    "value": end_time,
                                                                                    "valueType": "dateTimePicker"}},
                                                                        {"datasetGuid": 55113230, "type": "condition",
                                                                         "config": {"id": "mm2is5432_d541sh",
                                                                                    "name": "agentIds",
                                                                                    "value": "5124,5324,4615",
                                                                                    "valueType": "text"}}]}
    elif type_ == 2:
        body_json_str = {"reportId": 1563972, "widgetId": "mm2ity2qx_kd51oj", "queryId": "mm2ity5x2_936wy2",
                         "dataType": "unifiedTable",
                         "reportIdToken": "A4vpGg1RBkbNYIbKnLUdK12w9nEXZ0DeL6i6OPaCQ+gygPApcS/Y/uAIEhxOpLQl5o3hC/XDTQP3JyHPH5LWnC3z2fATlyAFbJBz5xuWNxLExYWagmrIi7m2MKOgck62C/uRFS1IIgX5Q4BEqlW5uHyGjT1rQnHcgTeVHER3ZFwT2n4wxZ/NCml5jUb6D24iDwJVVrNXnxto/e5OqqiGL0U88OwaClF/2DGwIry+Qw08Mwj3HSF4ptxZocR/JL3Y5HCem8CRYY7SQKB/pdALoWR/ZNh9rYaEK7cUCu4s5Qa+eC+XjKDy7NLGzriHLvHHkuQUGkRZVJ74DRKVYsI50g==",
                         "secureParams": "LZoXHYhkJaEl5avJCI2AP6M2c7+C3lHNrgNjhHpUh4Nt3brDYNLmFqNVfauqOaJZc+fDpp93E0xsi/CF5JWsSJ3evXDcULJea8hgHXjSpqY1LyMQNrK8AT+SOVWPUzCvukTqv4L7lEaxfTRMrLeRFsvFNUi7eIEf/K3MplLm9mh16d11VjIhE+MbtR3YyDhkMmjQc15oHIqT0KhtnnmHVqsCmESVBWJRixB0wh02cS0PCJYcruY88kgxqkHM0S0maZejOUTh8GBfZ8KNvJOYidQwLwuzHlK0xm7XZZdK2EdbjXWcL1CyyTw8hS3FfyAGNsJy9Xv4ZrUIlBiW5bpUlw==",
                         "metaTime": "2024-11-07 09:27:17", "configs": [{"datasetGuid": 55146266, "type": "download",
                                                                         "config": {"env": "view", "fileType": "excel",
                                                                                    "skipComplexFields": False,
                                                                                    "skipAclt": False, "notifyWay": [],
                                                                                    "fileName": "商家退票对账报表"}},
                                                                        {"datasetGuid": 55146266, "type": "datasetId"},
                                                                        {"datasetGuid": 55146266, "type": "count",
                                                                         "config": {"needCount": True}},
                                                                        {"datasetGuid": 55146266, "type": "field",
                                                                         "config": {"guids": ["mm2itzc3x_cjyrdy",
                                                                                              "mm2itzn9r_ec4fe0",
                                                                                              "mm2itztyh_3swzuu",
                                                                                              "mm2iu0120_4f18v3",
                                                                                              "mm2iu0c7f_iok0gq",
                                                                                              "mm2iu0myg_n5fjgr",
                                                                                              "mm2iu0ul0_vemrax",
                                                                                              "mm2iu16cm_m4rz4s",
                                                                                              "mm2iu1des_w6go3l",
                                                                                              "mm2iu1k2l_8opjnf",
                                                                                              "mm2iu239c_b1dsm0",
                                                                                              "mm2iu2cez_5d1jum",
                                                                                              "mm2iu72d2_mfgcfc",
                                                                                              "mm2iu7mdf_3jjngk",
                                                                                              "mm2iu7yz5_1weldn",
                                                                                              "mm2iu8i7q_b43yci",
                                                                                              "mm2iu8wap_zk82r9",
                                                                                              "mm2iu9esw_t8yzly",
                                                                                              "mm36mnqtj_dddfnh",
                                                                                              "mm2iu9ti2_ggbcn5",
                                                                                              "mm2iua256_otzwpu",
                                                                                              "mm2iuaccb_kafio2",
                                                                                              "mm2iuale8_c2f7nt",
                                                                                              "mm2iuay7d_x6sqc2",
                                                                                              "mm2iubdxk_buo3p1"]}},
                                                                        {"datasetGuid": 55146266, "type": "condition",
                                                                         "config": {"id": "mm2iuby1c_wzu0b4",
                                                                                    "name": "en-mm2iuby1c_51e0mx",
                                                                                    "value": {"start": down_date,
                                                                                              "end": down_date},
                                                                                    "valueType": "dateTimeRange"}},
                                                                        {"datasetGuid": 55146266, "type": "condition",
                                                                         "config": {"id": "mm2iuey5l_j2oumb",
                                                                                    "name": "en-mm2iuey5l_5dsmuu",
                                                                                    "value": {"start": down_date,
                                                                                              "end": down_date},
                                                                                    "valueType": "dateTimeRange"}},
                                                                        {"datasetGuid": 55146266, "type": "condition",
                                                                         "config": {"id": "mm2iug036_ebia4z",
                                                                                    "name": "agentIds",
                                                                                    "value": "5124,5324,4615",
                                                                                    "valueType": "text"}}]}
    elif type_ == 3:
        body_json_str = {"reportId": 1563997, "widgetId": "mm2iv75bb_81jkwk", "queryId": "mm2iv79bc_p1eug2",
                         "dataType": "unifiedTable",
                         "reportIdToken": "Xwd8MdR92ahGm6v6i4tlwbiTjpyA1IZEVbiXN+PcCKMI32soGLwPmQFVtyJuShxGrlYGIc+YA8mpX+UqkeKiK27nZo4izlZ0Lygtp6rNZmq+AviFYlihF6+CAHWJ2S5QAac1O4LOX3kSuoHiqBZJSP0JrP1+/jPy9CdXzeNoSZQdDcPkAjzUi6Ovxng5gJY6/9A+gSHEmgKNfJdfd+7Khch96Zhpt+Fr4+zS8g5ivp0UePo/f6D284dqN2eMRyaeUKfAval2WW+ISdprpQhbl4FL2kDVVwAGZnAc+K+/Dd09gLJ4eUCZZxls5idMpX9I/HRltRFxaVnX3PVZOBIPgg==",
                         "secureParams": "Rgc42KgNpBbgURwb+CbbLJaQpZzN6l4bP0acsIVZNK5CLGBBmB/hMHbUJKW1g8AVdUkA+baElpaPGmmpFlQEPUYypC2fRFmnta1ZJ5pSDAUFyCdKkOtrQsVjnwQhmFhH6kSkfbr0WKEh+lG3fdPrLq+lHXcDJzsd4jLpSSt/UhyJpyT3Qfq74miKBNY84PfIPNBcBwY64MXtqF0ljZBnT4eYz21O27e678l4oVsc6BiL/dgsqhDHMXVNzgmEiQC53zvfamG8A5vqA20KQSJUY2GCHM/zJMFi/di3AVNcfblRjqljFLSC29jTW0s+alYFZ4Y/0pR1HJWu5tYxAPIC5Q==",
                         "metaTime": "2024-11-01 10:09:59", "configs": [{"datasetGuid": 55135277, "type": "download",
                                                                         "config": {"env": "view", "fileType": "excel",
                                                                                    "skipComplexFields": False,
                                                                                    "skipAclt": False, "notifyWay": [],
                                                                                    "fileName": "商家改签对账报表"}},
                                                                        {"datasetGuid": 55135277, "type": "datasetId"},
                                                                        {"datasetGuid": 55135277, "type": "count",
                                                                         "config": {"needCount": True}},
                                                                        {"datasetGuid": 55135277, "type": "field",
                                                                         "config": {"guids": ["mm2iv7lze_6xy3v2",
                                                                                              "mm2iv7s45_3redwi",
                                                                                              "mm2iv7z32_4iuh5n",
                                                                                              "mm2y3jt6j_mzpz0i",
                                                                                              "mm2iv89ph_kipzpr",
                                                                                              "mm2iv8gkp_68r8ke",
                                                                                              "mm2iv8rr0_pmwnky",
                                                                                              "mm2iv97q0_hdqjwj",
                                                                                              "mm2iv9n46_2qmmcz",
                                                                                              "mm2iv9t76_ghql7x",
                                                                                              "mm2iv9zcx_1jy1vy",
                                                                                              "mm2iva5ns_0qgex4",
                                                                                              "mm2ivadh9_lxhrha",
                                                                                              "mm2ivak0w_hn2ldu",
                                                                                              "mm2ivat3a_9r6kav",
                                                                                              "mm2ivb2d3_p7frzr",
                                                                                              "mm2ivbc0b_ay3fq8",
                                                                                              "mm2ivbj1k_kavtfn",
                                                                                              "mm2sqledi_fz9bwg",
                                                                                              "mm2ivbrk1_01trmz",
                                                                                              "mm2ivceqr_t8ek6h",
                                                                                              "mm2ivc7z8_fz3byt"]}},
                                                                        {"datasetGuid": 55135277, "type": "condition",
                                                                         "config": {"id": "mm2ivcnmf_wq6vye",
                                                                                    "name": "en-mm2ivcnmf_px41ik",
                                                                                    "value": start_time,
                                                                                    "valueType": "dateTimePicker"}},
                                                                        {"datasetGuid": 55135277, "type": "condition",
                                                                         "config": {"id": "mm2ivd8jw_i3gkyi",
                                                                                    "name": "en-mm2ivd8jw_1oozq4",
                                                                                    "value": end_time,
                                                                                    "valueType": "dateTimePicker"}},
                                                                        {"datasetGuid": 55135277, "type": "condition",
                                                                         "config": {"id": "mm2ivdkn7_afczqf",
                                                                                    "name": "agentIds",
                                                                                    "value": "5124,5324,4615",
                                                                                    "valueType": "text"}}]}
    elif type_ == 4:
        url = f"https://saas.flight.fliggy.com/tp/liteorder/query?_input_charset=UTF-8&_output_charset=UTF-8"
        # 解析日期部分（不含时间）
        parsed_date = datetime.strptime(down_date, "%Y-%m-%d").date()  # 转为 date 对象

        # 获取当前时间（UTC）
        current_time_utc = datetime.now(timezone.utc).time()  # 转为 time 对象

        # 合并日期和当前时间（保留原日期，时间设为当前 UTC 时间）
        date_with_current_time = datetime.combine(parsed_date, current_time_utc).replace(tzinfo=timezone.utc)

        # 格式化为 ISO 字符串并确保 "Z" 表示 UTC
        iso_format = date_with_current_time.isoformat(timespec="milliseconds")  # 精确到毫秒

        data_size = 1000

        # 如果末尾是 +00:00 而不是 Z，可以替换
        if iso_format.endswith("+00:00"):
            iso_format = iso_format[:-6] + "Z"

        body_json = {"count": data_size, "start": 0, "sortType": 2, "tradeType": 1, "sellBizStatus": [],
                     "payTimeRange": [iso_format, iso_format], "orderSignBO": {},
                     "tpOrderExtra": {"orderItemType": 2}, "autoRefresh": False}

        cookies = cookie_str_to_dict(token)
        xsrf_token = cookies.get("XSRF-TOKEN")

        headers = {
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "referer": "https://saas.flight.fliggy.com/common/index",
            "Origin": "https://saas.flight.fliggy.com",
            "Cookie": token,
            "x-xsrf-token": xsrf_token
        }

        response = requests.post(url, headers=headers, proxies=proxies, json=body_json, verify=False, stream=True)
        status_code = response.status_code
        if status_code != 200 and status_code != 201:
            logger.error(
                f"【阿里业务平台下载】类型：{type_name_cn}，用户名：{user_name}，状态码不正确。status_codee={status_code}！！！！")
            return None

        content_type = response.headers.get("Content-Type", "")
        if "application/json" in content_type:
            ret_json = response.json()
            count = ret_json.get("module", {}).get("count", None)
            if count is None:
                logger.error(f"【阿里业务平台下载】类型：{type_name_cn}，用户名：{user_name}，查询结果为空！！！！")
                return None

            if int(count) > data_size:
                logger.error(f"【阿里业务平台下载】类型：{type_name_cn}，用户名：{user_name}，数据量过大，请检查！！！！")
                return None

            logger.info(f"【阿里业务平台下载】类型：{type_name_cn}，用户名：{user_name}，查询出总数：{count}")
            data_array = ret_json.get("module", {}).get("data", [])

            # 创建Excel工作簿
            wb = Workbook()
            ws = wb.active
            # 设置列头
            headers = [
                "剩余处理时间",
                "当前处理人",
                "飞猪订单号",
                "订单状态",
                "支付时间",
                "航段/航班号/舱位/起飞时间",
                "航司",
                "航程类型",
                "PNR",
                "乘机人姓名",
                "联系人手机号",
                "产品类型"
            ]
            # 写入列头
            ws.append(headers)

            for data_json in data_array:
                ##处理截止时间
                serve_deadline = data_json.get("orderDuration", "")

                ##处理人
                operator = data_json.get("operator", "")
                ##飞猪订单号
                sell_out_order_id = data_json.get("sellOutOrderId", "")
                ##订单状态                  "sellBizStatus"   1表示待支付，2表示待出票，3表示已完成，4表示已取消
                sell_biz_status = data_json.get("sellBizStatus", 0)
                ##支付时间
                pay_time = data_json.get("payTime", "")
                pay_time_object = datetime.fromtimestamp(int(pay_time) / 1000)
                pay_time_format = pay_time_object.strftime("%Y-%m-%d %H:%M:%S")
                ##航段/航班号/舱位/起飞时间
                segment_list = data_json.get("segmentVOList", [])
                seqment_str = ""
                for segment_json in segment_list:
                    ##出发城市编码
                    dep_city = segment_json.get("tpOrderSegmentDO", {}).get("depCity", "")
                    ##到达城市编码
                    arr_city = segment_json.get("tpOrderSegmentDO", {}).get("arrCity", "")
                    ##起飞时间
                    dep_time = segment_json.get("tpOrderSegmentDO", {}).get("depTime", "")
                    dt_object = datetime.fromtimestamp(int(dep_time) / 1000)
                    dep_time_format = dt_object.strftime("%Y-%m-%d %H:%M:%S")
                    ##航班号
                    flight_no = segment_json.get("tpOrderSegmentDO", {}).get("flightNo", "")
                    ##舱位
                    cabin = segment_json.get("tpOrderSegmentCabinBO", {}).get("cabin", "")
                    seqment_str += f"{dep_city}-{arr_city},{flight_no},{cabin},{dep_time_format}\r\n"

                ##航司
                airline = str(data_json.get("airlines", ""))
                ##航程类型 1单程，2往返，3多程
                trip_type = data_json.get("tripType", "")

                ##PNR
                pnrs = str(data_json.get("pnrs", ""))
                ##乘机人姓名
                passenger_names = str(data_json.get("passengerNames", ""))
                ##联系人手机号
                phone = data_json.get("phone", "")
                ##产品类型
                orderServiceType = data_json.get("orderSignBO", {}).get("orderServiceType", "")
                serve_deadline_format = ""
                if sell_biz_status == 1:
                    order_status = "待支付"
                elif sell_biz_status == 2:
                    order_status = "待出票"
                elif sell_biz_status == 3:
                    order_status = "已完成"
                    # 使用正则表达式提取天、小时、分钟、秒
                    pattern = r'(?:(\d+)天)?(?:(\d+)时)?(?:(\d+)分)?(?:(\d+)秒)?'
                    match = re.fullmatch(pattern, serve_deadline)
                    if not match:
                        return ""

                    days, hours, minutes, seconds = match.groups()

                    # 将各部分转换为整数，空的部分视为0
                    days = int(days) if days else 0
                    hours = int(hours) if hours else 0
                    minutes = int(minutes) if minutes else 0
                    seconds = int(seconds) if seconds else 0

                    # 计算总分钟数（四舍五入）
                    total_minutes = days * 24 * 60 + hours * 60 + minutes
                    orderDuration = f"耗时{total_minutes}分钟"
                    serve_deadline_format = orderDuration
                elif sell_biz_status == 4:
                    order_status = "已取消"
                else:
                    order_status = "未知"

                if trip_type == 1:
                    trip_type_name = "单程"
                elif trip_type == 2:
                    trip_type_name = "往返"
                elif trip_type == 3:
                    trip_type_name = "多程"
                else:
                    trip_type_name = "未知"

                if orderServiceType == 1:
                    order_service_type_name = "普通订单"
                elif orderServiceType == 2:
                    order_service_type_name = "金牌订单"
                elif orderServiceType == 3:
                    order_service_type_name = "极速订单"
                elif orderServiceType == 4:
                    order_service_type_name = "限时免费"
                elif orderServiceType == 5:
                    order_service_type_name = "延时订单"
                elif orderServiceType == 6:
                    order_service_type_name = "精选"
                else:
                    order_service_type_name = "未知"

                row = [serve_deadline_format,
                       operator,
                       sell_out_order_id, order_status, pay_time_format, seqment_str, airline, trip_type_name, pnrs,
                       passenger_names, phone, order_service_type_name]
                ws.append(row)
            wb.save(output_file)
            logger.info(f"Excel文件:{output_file}。保存成功！")
            return output_file
        else:
            logger.error(f"【阿里业务平台下载】用户名：{user_name},业务类型：{type_name_cn}。下载失败！")
            return None

    else:
        logger.error(f"【阿里业务平台下载】用户名：{user_name},业务类型：{type_name_cn}。业务类型不存在！")
        return None

    # 1. 将字典转换成 JSON 字符串

    json_str = json.dumps(body_json_str, cls=CustomJSONEncoder, ensure_ascii=False)  # ensure_ascii=False 保留中文
    # 2. 对整个 JSON 字符串进行 URL 编码
    url_encoded_str = quote(json_str)
    # print(url_encoded_str)
    body_str = f"params={url_encoded_str}"
    # print(body_str)

    poll_key = None

    setup1_response = requests.post(url, headers=headers, proxies=proxies, data=body_str, verify=False)

    content_type = setup1_response.headers.get('Content-Type', '')
    if 'text/html' in content_type:
        login_again = setup1_response.text.find("登录中心")
        if login_again > 0:
            logger.error(f"【阿里业务平台下载】用户名：{user_name},业务类型：{type_name_cn}。登录失效需要重新登录！")
            return "login again"
    else:
        setup1_json = setup1_response.json()
        ret_code = setup1_json.get("code")
        if ret_code == 0:
            poll_key = setup1_json.get("data")
        elif ret_code == 201000:
            return "login again"

        if poll_key is None:
            logger.error(
                f"【阿里业务平台下载】用户名：{user_name},业务类型：{type_name_cn}。调用导出获取poll_key失败！！返回json对象={setup1_json}")
            return None

    ##TODO 循环调用https://quark.taobao.com/fbi/.json?action=common/downloadAction&event_submit_doGetDownloadTips=true 获取下载结果以及下载文件名

    file_name = ""

    for i in range(1, 10):
        url = f"{BASE_URL}/fbi/.json?action=common/downloadAction&event_submit_doGetDownloadTips=true"
        body_str = f"pollKey={poll_key}"
        setup2_response = requests.post(url, headers=headers, proxies=proxies, data=body_str, verify=False)
        setup2_json = setup2_response.json()
        ret_code = setup2_json.get("code")
        status_val = setup2_json.get("data", {}).get("status")

        if ret_code == 0 and status_val == "success":
            file_name = setup2_json.get("data", {}).get("fileName")
            logger.info(
                f"【【阿里业务平台下载】用户名：{user_name},业务类型：{type_name_cn},生成结果成功！！！！file_name={file_name}")
            break
        else:
            logger.info(
                f"【【阿里业务平台下载】用户名：{user_name},业务类型：{type_name_cn},还未生成结果！！！！ret_code={ret_code},status_val={status_val}")
            time.sleep(5)

    file_oss_key = None
    task_id = None
    url = f"{BASE_URL}/dashboard/downloads.htm"
    setup3_response = requests.get(url, headers=headers, proxies=proxies, verify=False)
    if setup3_response.status_code == 200:
        setup3_html = setup3_response.text
        soup = BeautifulSoup(setup3_html, 'html.parser')
        file_name_input = soup.find('input', {'class': 'file-name', 'value': file_name})

        if file_name_input:
            # 找到同级的file-oss-key元素
            file_oss_key_input = file_name_input.find_previous_sibling('input', {'class': 'file-oss-key'})
            if file_oss_key_input:
                file_oss_key = file_oss_key_input['value']

                logger.info(f"匹配的file-oss-key值为:{file_oss_key}")
                tr = file_name_input.find_parent('tr')
                if tr:
                    task_id = tr.get('data-id')
                    logger.info(f"匹配的tr的data-id值为:{task_id}")

            else:
                logger.error("未找到对应的file-oss-key")
                return None
        else:
            logger.error("未找到指定的file-name")
            return None

    file_name_encode = quote(file_name)
    ###down下载文件
    down_url = f"{BASE_URL}/.dox?action=DashboardAction&event_submit_doDownloadLocal=true&taskId={task_id}&fileOssKey={file_oss_key}&fileType=xlsx&fileName={file_name_encode}"

    down_response = requests.get(down_url, headers=headers, proxies=proxies, verify=False)
    if down_response.status_code != 200:
        logger.error(f"文件名：{file_name}，下载失败，状态码：{down_response.status_code}")
        return None

    with open(output_file, "wb") as f:
        f.write(down_response.content)
    logger.info(f"Excel文件:{output_file} 下载成功！")
    return output_file


if __name__ == '__main__':
    current_date = "2025-06-26"
    endDate = datetime.strptime(current_date, "%Y-%m-%d")
    startDate = endDate - timedelta(days=30)
    startTime = str(startDate)  # 预期是 "2025-05-27 00:00:00"，但实际可能是 ["2025-05-27 00:00:00"]
    print(startTime)  # 输出 ["2025-05-27 00:00:00"]
