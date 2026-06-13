import os
import random
import string
import time
from datetime import datetime

import requests
from dateutil.relativedelta import relativedelta

from apps.common.constants import DOWN_PLATFORM_ALL_ORDER_EXCEL_PATH
from apps.ddddocr.services import OCRService
from apps.utils.loggings import web_app_log as logger

BASE_URL = "https://tbooking.ctrip.com/"


class SliderCaptchaDemo(object):
    def __init__(self, user_name, pwd):
        self.user_name = user_name
        self.pwd = pwd
        self.ocr = OCRService().ocr

    def generate_random_string(self, length=24):
        characters = string.ascii_lowercase + string.digits  # 小写字母和数字
        return ''.join(random.choice(characters) for _ in range(length))

    def loginPortocol(self):

        logger.info(f"八千翼协议登录!!")
        is_login_ok = False
        ret_token = ""

        ###获取验证码
        for i in range(5):
            random_float = random.random()
            setup1_url = f"http://gj.8000yi.com/Controls/ValidateReg.ashx?{random_float}"
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36",
                "Referer": "http://gj.8000yi.com/?",
                "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
            }
            try:
                session = requests.session()
                session.cookies.clear()
                response = session.get(setup1_url, headers=headers, verify=False)
                if response.status_code != 200:
                    logger.error(
                        f"【获取用户信息】：第{i}次，用户{self.user_name}，获取验证码图片返回状态码不正确！！状态码：{response.status_code}")
                    continue

                session_id = ""
                # 直接从响应cookies中获取
                if 'ASP.NET_SessionId' in response.cookies:
                    session_id = response.cookies['ASP.NET_SessionId']

                if session_id == "":
                    logger.error(
                        f"【获取用户信息】：第{i}次，用户{self.user_name}，获取验证码图片返回session_id为空！！response.cookies={response.cookies}")
                    continue

                token = f"ASP.NET_SessionId={session_id}"
                logger.info(f"【获取用户信息】：第{i}次，用户{self.user_name}，获取验证码图片成功！！！token：{token}")


                valid_code = self.ocr.classification(response.content)
                logger.info(f"【获取用户信息】：用户{self.user_name}，获取验证码图片成功！！！验证码：{valid_code}")

                if len(valid_code) != 4:
                    logger.error(
                        f"【获取用户信息】：用户{self.user_name}，获取验证码图片返回长度错误！！长度：{len(valid_code)}")
                    continue

                ## 登录
                setup2_url = "http://gj.8000yi.com/Default.aspx"
                headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36",
                    "Referer": "http://gj.8000yi.com/?",
                    "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                    "Origin": "http://gj.8000yi.com",
                    "cookie": token
                }

                setup2_body = f"Action=Login&UserName={self.user_name}&Password={self.pwd}&ValidCode={valid_code}"
                response2 = requests.post(setup2_url, headers=headers, data=setup2_body, verify=False)
                setup2_code = response2.status_code
                if setup2_code != 200:
                    logger.error(f"【获取用户信息】：用户{self.user_name}，登录返回状态码不正确！！状态码：{setup2_code}")
                    continue

                setup2_ret_str = response2.text
                if "OK|0" in setup2_ret_str:
                    logger.info(f"【获取用户信息】：用户{self.user_name}，登录成功！！！")
                    is_login_ok = True
                    ret_token = token
                    break
                elif "验证码错误" in setup2_ret_str:
                    logger.error(f"【获取用户信息】：用户{self.user_name}，验证码错误")
                    time.sleep(1)
                    continue
                else:
                    logger.error(f"【获取用户信息】：用户{self.user_name}，登录返回结果错误！！结果：{setup2_ret_str}")
                    continue

            except Exception as e:
                logger.error(f"【获取用户信息】：用户{self.user_name}，请求异常：{e}")

        if is_login_ok:
            logger.info(f"登录成功！！！！token={ret_token}")
            return ret_token
        else:
            logger.error(f"【获取用户信息】：用户{self.user_name}，登录失败！！！！")
            return None


def get_flight_change_detail(platform: str, user_name: str, token: str, id: str, order_id: str, proxies=None):
    url = f"http://gj.8000yi.com/Order/FlightNotificationList.aspx?Action=GetModel&ID={id}"
    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "referer": "http://gj.8000yi.com/Report/TicketBillList.aspx",
        "cookie": token
    }
    response = requests.get(url, headers=headers, proxies=proxies, verify=False)
    status_code = response.status_code
    if status_code != 200:
        logger.error(
            f"【8000yi供应商】查询航变订单记录详情。返回状态码不正确！！ 用户名：{user_name}，订单id:{order_id},status_codee={status_code}！！！！")
        return None

    ret_json = response.json()

    ret = ret_json.get("ret", False)
    if ret == False:
        logger.error(
            f"【8000yi供应商】查询航变订单记录详情。用户名：{user_name}，订单id:{order_id},返回结果错误！！结果：{ret}")
        return None

    logger.info(f"【8000yi供应商】用户名：{user_name}，订单id:{order_id},查询航变订单记录详情成功！！")
    return ret_json


def monitor_flight_change(platform: str, user_name: str, token: str, proxies=None):
    current_date = datetime.now()
    begin_time = current_date - relativedelta(months=2)
    formatted_begin_time = begin_time.strftime('%Y-%m-%d')

    url = f"http://gj.8000yi.com/Order/FlightNotificationList.aspx?Action=GetList&Page=1&SalerName=&SalerID=&ProviderName=&ProviderID=&BeginTime={formatted_begin_time}&EndTime=&View=False&Operate=False&Notify=&OrderID=&Customer=&Self=False&Source="

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "referer": "http://gj.8000yi.com/Report/TicketBillList.aspx",
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
        "cookie": token

    }

    response = requests.get(url, headers=headers, proxies=proxies, verify=False)
    status_code = response.status_code
    if status_code != 200:
        logger.error(f"【8000yi供应商】监控航变数据。返回状态码不正确！！ 用户名：{user_name}，status_codee={status_code}！！！！")
        return None

    ret_str = response.text
    if '重新登陆' in ret_str:
        logger.error(f"【8000yi供应商】监控航变数据。用户名：{user_name}，登陆失效，请重新登录！！！！")
        return "login again"

    content_type = response.headers.get('Content-Type', '')
    if 'application/json' not in content_type:
        logger.error(f"【8000yi供应商】监控航变数据。用户名：{user_name}，返回结果错误！！结果：{ret_str}")
        return None

    ret_json = response.json()

    ret = ret_json.get("ret", False)
    if ret == False:
        logger.error(f"【8000yi供应商】监控航变数据。用户名：{user_name}，返回结果错误！！结果：{ret}")
        return None

    list = ret_json.get("list", [])
    logger.info(f"【8000yi供应商】监控航变数据。用户名：{user_name}，返回总数据量：{len(list)}!!")
    return list


def login(user_name, password):
    """
    登录八千翼，获取token
    :param user_name: 用户名
    :param password: 密码
    """
    tc_slide = SliderCaptchaDemo(user_name, password)
    token = tc_slide.loginPortocol()
    if token is None:
        logger.info(f"账户：{user_name} 登录失败！！")
    else:
        logger.info(f"账户：{user_name} 登录成功！！，token：{token}")
    return token


def down_order_type_excel(platform: str, type_json, down_date: str, user_name: str, appendix_flag: str, token: str,
                          proxies=None):
    '''
    八千翼下载订单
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
        logger.error(f"【八千翼下载】类型：{type_name_cn},用户名：{user_name},类型不正确!!!类型：{type_json}")
        return None

    output_file = f"{output_path}/{down_date}_{platform}_{appendix_flag}_{type_name_cn}.xlsx"

    if os.path.exists(output_file):
        logger.info(f"【八千翼下载】类型：{type_name_cn},Excel文件:{output_file} 已存在，跳过下载！")
        return output_file

    type_ = type_json.get("type_", 0)

    url = "http://gj.8000yi.com/Report/TicketBillList.aspx"
    ### 出票列表
    if type_ == 1:
        body_str = f"DateFrom={down_date}&DateTo={down_date}&OrderID=&Pnr=&Office=&TicketNo=&Carrier=&TicketType=0&PayWay=&ReceiptWay=&Saler=&Provider=&DepCity=&Arrcity=&OperatorMan=&DevelopMan=&Isaudit=&UserType=0&OrderType=-1&FlyDateEnd=&FlyDateStart=&Action=Export"
    ## 退票列表
    elif type_ == 2:
        body_str = f"DateFrom={down_date}&DateTo={down_date}&OrderID=&Pnr=&Office=&TicketNo=&Carrier=&TicketType=2&PayWay=&ReceiptWay=&Saler=&Provider=&DepCity=&Arrcity=&OperatorMan=&DevelopMan=&Isaudit=&UserType=0&OrderType=-1&FlyDateEnd=&FlyDateStart=&Action=Export"
    ## 改签列表
    elif type_ == 3:
        body_str = f"DateFrom={down_date}&DateTo={down_date}&OrderID=&Pnr=&Office=&TicketNo=&Carrier=&TicketType=3&PayWay=&ReceiptWay=&Saler=&Provider=&DepCity=&Arrcity=&OperatorMan=&DevelopMan=&Isaudit=&UserType=0&OrderType=-1&FlyDateEnd=&FlyDateStart=&Action=Export"
    else:
        logger.error(f"【八千翼下载】类型：{type_name_cn}用户名：{user_name}，类型不正确!!!类型：{type_}")
        return None

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "referer": "http://gj.8000yi.com/Report/TicketBillList.aspx",
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
        "cookie": token

    }

    response = requests.post(url, headers=headers, proxies=proxies, data=body_str, verify=False, stream=True)
    status_code = response.status_code
    if status_code != 200:
        logger.error(f"【八千翼下载】类型：{type_name_cn}，用户名：{user_name}，状态码不正确。status_codee={status_code}！！！！")
        return None

    # 验证Content-Type
    content_type = response.headers.get('Content-Type', '')
    if 'application/ms-excel' not in content_type:
        logger.warning(f"非预期的Content-Type: {content_type}")
        text = response.text
        if text.find("重新登陆") > 0:
            logger.error(f"【八千翼下载】类型：{type_name_cn}，用户名：{user_name}，登陆失效，请重新登录！！！！")
            return "login again"
    else:
        # 保存文件
        with open(output_file, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                f.write(chunk)
        logger.info(f"Excel文件:{output_file} 下载成功！")
    return output_file


if __name__ == '__main__':
    current_date = datetime.now().strftime("%Y-%m-%d")
