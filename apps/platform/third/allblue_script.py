import re
import uuid

from curl_cffi import requests
from PIL import ImageFont, Image, ImageDraw

from apps.utils.loggings import web_app_log as logger
from apps.utils.redis_util import RedisClient
import grpc
from proto_data.service import aftersale_orders_pb2_grpc
from service import aftersale_orders_pb2
from google.protobuf.json_format import ParseDict

BASE_URL = "https://allblue.gloryholiday.com"
ACCOUNT = "zhichao.huang"
PASSWORD = "HZC123456"

##登录后的 token
BEARER_TOKEN = ""
# Redis 客户端实例
redis_client = RedisClient.instance(0)
# Redis 中存储 allblue token 的 key
ALLBLUE_TOKEN_REDIS_KEY = "allblue:bearer_token"

'''
Allblue系统对接使用的接口
'''
session = requests.Session(impersonate="chrome131")


# session.proxies = {"http": "http://127.0.0.1:9000", "https": "http://127.0.0.1:9000"}
# session.verify = False


def get_refund_order_service_grpc_client():
    channel_address = "allinone-grpc.gloryholiday.com:6565"
    conn = grpc.insecure_channel(channel_address)  # 监听频道
    client = aftersale_orders_pb2_grpc.RefundOrderServiceStub(channel=conn)
    return client


def get_remark_record_service_grpc_client():
    channel_address = "allinone-grpc.gloryholiday.com:6565"
    conn = grpc.insecure_channel(channel_address)  # 监听频道
    client = aftersale_orders_pb2_grpc.RemarkRecordServiceStub(channel=conn)
    return client


# 从 Redis 获取 token
def get_allblue_token_from_redis():
    """
    从 Redis 获取 allblue 的 token
    Returns:
        str: token 字符串，如果不存在则返回 None
    """
    try:
        token = redis_client.get(ALLBLUE_TOKEN_REDIS_KEY)
        if token:
            logger.info(f"【从 Redis 获取 allblue token】成功")
            return token
        else:
            logger.info("【从 Redis 获取 allblue token】token 不存在")
            return None
    except Exception as e:
        logger.error(f"【从 Redis 获取 allblue token】异常：{e}")
        return None


# 保存 token 到 Redis
def save_allblue_token_to_redis(token):
    """
    将 token 保存到 Redis，有效期 2 小时
    Args:
        token: token 字符串
    """
    try:
        # 设置过期时间为 2 小时（7200 秒）
        redis_client.set(ALLBLUE_TOKEN_REDIS_KEY, token, ex=7200)
        logger.info(f"【保存 allblue token 到 Redis】成功，有效期 2 小时")
        return True
    except Exception as e:
        logger.error(f"【保存 allblue token 到 Redis】异常：{e}")
        return False


# 登录接口，登录成功写入 token 到 BEARER_TOKEN 和 Redis
def allblue_login():
    is_login_success = False
    logger.info(f"【allblue 登录】用户名：{ACCOUNT}")
    global BEARER_TOKEN
    url = f"{BASE_URL}/api/auth/login"
    body_str = {"account": ACCOUNT, "password": PASSWORD, "rememberMe": False}
    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "content-type": "application/json;charset=UTF-8",
        "origin": "https://private-allblue.gloryholiday.com",
        "referer": "https://private-allblue.gloryholiday.com/"
    }

    response = session.post(url, headers=headers, json=body_str)
    ret_json = response.json()
    code = ret_json.get("code", 0)
    if code == 10000:
        token = ret_json.get("data", {}).get("token")
        BEARER_TOKEN = "Bearer " + token
        logger.info(f"【allblue 登录】用户名：{ACCOUNT}登录成功.")
        # 保存 token 到 Redis
        save_allblue_token_to_redis(BEARER_TOKEN)
        is_login_success = True
    else:
        logger.error("【allblue 登录】登录失败！！！！")
    return is_login_success


def allblue_query_order(order_number):
    # logger.info(f"【allblue查询订单】订单编号：{order_number}！")
    if BEARER_TOKEN == "":
        logger.error("allblue token数据为空，请先进行登录操作！！！")
        return None

    url = f"{BASE_URL}/api/flightOrder/orders"
    body_str = {"otaOrderStatuses": [], "packageNumber": "", "flightOrderId": "", "yuetuPnr": "", "cids": [],
                "otaOrderStatus": "", "otaOrderNumber": order_number, "orderStatus": "", "marketingCarrier": "",
                "marketingFlightNumber": "", "providerNames": [], "passengerNames": "",
                "travelAt": {"start": "", "end": ""}, "ticketNum": "", "airlineLocator": "", "providerOrderNo": "",
                "pnr": "", "tripDepCity": "", "tripRetCity": "", "otaOrderNumberExistLimit": True,
                "ticketExtended": "ALL", "providerSettleStatus": [], "platformSettleStatus": [],
                "providerReconciliationStatus": [], "platformReconciliationStatus": [], "flightOrderType": "",
                "createdAtTimeConformity": [], "otaReceivedTktAtConformity": [], "createdAt": {"start": "", "end": ""},
                "otaReceivedTktAt": {"start": "", "end": ""}, "quotationType": "", "ticketIssuer": "",
                "manualTicketing": "", "orderStatuses": [], "probe": "", "cabinDowngradeState": "NON_PROCESSING",
                "cabinDowngradeLowPrice": "", "asc": False, "sortBy": "created_at", "markRuleCondition": "",
                "orderRemarkQuery": {"orderRemarkType": ""}, "page": 1, "size": 20}
    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "content-type": "application/json;charset=UTF-8",
        "origin": "https://private-allblue.gloryholiday.com",
        "referer": "https://private-allblue.gloryholiday.com/",
        "Authorization": BEARER_TOKEN
    }

    ret_json = session.post(url, headers=headers, json=body_str).json()
    if ret_json.get("code", 0) == 10000:
        # logger.info(f"【allblue查询订单】订单编号：{order_number}查询成功！！！")
        return ret_json
    else:
        logger.error(f"【allblue查询订单】订单编号：{order_number}查询失败！！！！")
        return None


def allblue_query_order_by_yuetu_pnr(token, yuetu_pnr):
    # logger.info(f"【allblue查询订单】订单编号：{order_number}！")

    url = f"{BASE_URL}/api/flightOrder/orders"
    body_str = {"otaOrderStatuses": [], "packageNumber": "", "flightOrderId": "", "yuetuPnr": yuetu_pnr, "cids": [],
                "otaOrderStatus": "", "otaOrderNumber": "", "orderStatus": "", "marketingCarrier": "",
                "marketingFlightNumber": "", "providerNames": [], "passengerNames": "",
                "travelAt": {"start": "", "end": ""}, "ticketNum": "", "airlineLocator": "", "providerOrderNo": "",
                "pnr": "", "tripDepCity": "", "tripRetCity": "", "otaOrderNumberExistLimit": True,
                "ticketExtended": "ALL", "providerSettleStatus": [], "platformSettleStatus": [],
                "providerReconciliationStatus": [], "platformReconciliationStatus": [], "flightOrderType": "",
                "createdAtTimeConformity": [], "otaReceivedTktAtConformity": [], "createdAt": {"start": "", "end": ""},
                "otaReceivedTktAt": {"start": "", "end": ""}, "quotationType": "", "ticketIssuer": "",
                "manualTicketing": "", "orderStatuses": [], "probe": "", "cabinDowngradeState": "NON_PROCESSING",
                "cabinDowngradeLowPrice": "", "asc": False, "sortBy": "created_at", "markRuleCondition": "",
                "orderRemarkQuery": {"orderRemarkType": ""}, "page": 1, "size": 20}
    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "content-type": "application/json;charset=UTF-8",
        "origin": "https://private-allblue.gloryholiday.com",
        "referer": "https://private-allblue.gloryholiday.com/",
        "Authorization": token
    }

    ret_json = session.post(url, headers=headers, json=body_str).json()
    if ret_json.get("code", 0) == 10000:
        # logger.info(f"【allblue查询订单】订单编号：{order_number}查询成功！！！")
        return ret_json
    else:
        logger.error(f"【allblue查询订单】订单编号：{yuetu_pnr}查询失败！！！！")
        return None


##查询指定时间的订单
def allblue_query_order_by_time(token, curr_date, carrier, page_num, page_size):
    url = f"{BASE_URL}/api/flightOrder/orders"

    body_str = {"bundleProfit": {"ceilStr": "", "floorStr": ""}, "combineProfit": {"ceilStr": "", "floorStr": ""},
                "cabinQuery": {"cabin": ""}, "allProductField": "", "otaOrderStatuses": [], "packageNumber": "",
                "flightOrderId": "", "yuetuPnr": "", "cids": [], "otaOrderStatus": "", "otaOrderNumber": "",
                "orderStatus": "", "marketingCarrier": carrier, "marketingFlightNumber": "", "providerNames": [],
                "passengerNames": "", "travelAt": {"start": "", "end": ""}, "ticketNum": "", "airlineLocator": "",
                "providerOrderNo": "", "pnr": "", "tripDepCity": "", "tripRetCity": "",
                "otaOrderNumberExistLimit": True, "ticketExtended": "ALL", "providerSettleStatus": [],
                "platformSettleStatus": [], "providerReconciliationStatus": [], "platformReconciliationStatus": [],
                "flightOrderType": "", "createdAtTimeConformity": [], "otaReceivedTktAtConformity": [],
                "createdAt": {"start": f"{curr_date} 00:00:00", "end": ""},
                "otaReceivedTktAt": {"start": "", "end": ""},
                "quotationType": "", "ticketIssuer": "", "manualTicketing": "", "orderStatuses": [], "probe": "",
                "cabinDowngradeState": "NON_PROCESSING", "cabinDowngradeLowPrice": "", "asc": False,
                "sortBy": "created_at", "markRuleCondition": "", "orderRemarkQuery": {"orderRemarkType": ""},
                "page": page_num,
                "size": page_size, "scanLowPrice": "ALL", "yuetuConditionRemark": ""}

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "content-type": "application/json;charset=UTF-8",
        "origin": "https://private-allblue.gloryholiday.com",
        "referer": "https://private-allblue.gloryholiday.com/",
        "Authorization": token
    }

    ret_json = session.post(url, headers=headers, json=body_str).json()
    if ret_json.get("code", 0) == 10000:
        logger.info(f"【allblue查询订单】查询成功！！！")
        return ret_json
    else:
        logger.error(f"【allblue查询订单】查询失败！！！！")
        return None


def allblue_query_order_by_wait(token, curr_date,yuetu_pnr=None):
    url = f"{BASE_URL}/api/flightOrder/orders"
    # body_str = {"bundleProfit": {"ceilStr": "", "floorStr": ""}, "combineProfit": {"ceilStr": "", "floorStr": ""},
    #             "cabinQuery": {"cabin": ""}, "allProductField": "", "otaOrderStatuses": ["OTA_PAID"],
    #             "packageNumber": "", "flightOrderId": "", "yuetuPnr": "", "cids": [], "otaOrderStatus": "",
    #             "otaOrderNumber": "", "orderStatus": "", "marketingCarrier": "", "marketingFlightNumber": "",
    #             "providerNames": [], "passengerNames": "", "travelAt": {"start": "", "end": ""}, "ticketNum": "",
    #             "airlineLocator": "", "providerOrderNo": "", "pnr": "", "tripDepCity": "", "tripRetCity": "",
    #             "otaOrderNumberExistLimit": True, "ticketExtended": "ALL", "providerSettleStatus": [],
    #             "platformSettleStatus": [], "providerReconciliationStatus": [], "platformReconciliationStatus": [],
    #             "flightOrderType": "ORDER_MANUAL", "createdAtTimeConformity": [], "otaReceivedTktAtConformity": [],
    #             "createdAt": {"start": f"{curr_date} 00:00:00", "end": ""},
    #             "otaReceivedTktAt": {"start": "", "end": ""},
    #             "quotationType": "", "ticketIssuer": "", "manualTicketing": "", "orderStatuses": [], "probe": "",
    #             "cabinDowngradeState": "NON_PROCESSING", "cabinDowngradeLowPrice": "", "asc": False,
    #             "sortBy": "created_at", "markRuleCondition": "", "orderRemarkQuery": {"orderRemarkType": ""}, "page": 1,
    #             "size": 500, "scanLowPrice": "ALL", "yuetuConditionRemark": ""}

    body_str = {"bundleProfit": {"ceilStr": "", "floorStr": ""}, "combineProfit": {"ceilStr": "", "floorStr": ""},
                "cabinQuery": {"cabin": ""}, "allProductField": "", "otaOrderStatuses": [], "packageNumber": "",
                "flightOrderId": "", "yuetuPnr": yuetu_pnr, "cids": [], "otaOrderStatus": "", "otaOrderNumber": "",
                "orderStatus": "", "marketingCarrier": "", "marketingFlightNumber": "", "providerNames": [],
                "passengerNames": "", "travelAt": {"start": "", "end": ""}, "ticketNum": "", "airlineLocator": "",
                "providerOrderNo": "", "pnr": "", "tripDepCity": "", "tripRetCity": "",
                "otaOrderNumberExistLimit": True, "ticketExtended": "ALL", "providerSettleStatus": [],
                "platformSettleStatus": [], "providerReconciliationStatus": [], "platformReconciliationStatus": [],
                "flightOrderType": "", "createdAtTimeConformity": [], "otaReceivedTktAtConformity": [],
                "createdAt": {"start": f"{curr_date} 00:00:00", "end": ""}, "otaReceivedTktAt": {"start": "", "end": ""},
                "quotationType": "", "ticketIssuer": "", "manualTicketing": "", "orderStatuses": [], "probe": "",
                "cabinDowngradeState": "NON_PROCESSING", "cabinDowngradeLowPrice": "", "asc": False,
                "sortBy": "created_at", "markRuleCondition": "", "orderRemarkQuery": {"orderRemarkType": ""}, "page": 1,
                "size": 1000, "scanLowPrice": "ALL", "yuetuConditionRemark": "YUETU_WAIT_NEXT_DAY_TICKET"}


    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "content-type": "application/json;charset=UTF-8",
        "origin": "https://private-allblue.gloryholiday.com",
        "referer": "https://private-allblue.gloryholiday.com/",
        "Authorization": token
    }

    ret_json = session.post(url, headers=headers, json=body_str).json()
    if ret_json.get("code", 0) == 10000:
        logger.info(f"【allblue查询订单】查询成功！！！")
        return ret_json
    else:
        logger.error(f"【allblue查询订单】查询失败！！！！")
        return None


def allblue_query_price_comparison(token, source_platform, dep_city, arr_city, start_date):
    # 将日期格式从 2026-04-19 转换为 20260419
    if '-' in str(start_date):
        start_date = str(start_date).replace('-', '')

    url = f"{BASE_URL}/api/priceComparison/sourceSearch"

    body_str = {"productPosition": "", "tripType": 1, "live": True, "adultNumber": 1, "childNumber": 0, "inf": 0,
                "currency": "USD", "externalPlatforms": [], "sourcePlatform": source_platform, "godPerspective": True,
                "multiTrips": [{"route": {"fromCity": dep_city, "toCity": arr_city}, "cabinGrade": "",
                                "absDate": {"startDate": start_date, "endDate": ""}}], "market": "",
                "targetProviders": [], "validatingCarriers": [], "flightNumbers": [], "MultiTripType": None}

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "content-type": "application/json;charset=UTF-8",
        "origin": "https://private-allblue.gloryholiday.com",
        "referer": "https://private-allblue.gloryholiday.com/",
        "Authorization": token
    }

    ret_json = session.post(url, headers=headers, json=body_str).json()
    if ret_json.get("code", 0) == 10000:
        return ret_json
    else:
        logger.error(f"【allblue查询比价工具】查询失败！！！！")
        return None


def allblue_query_landing_counter(package_number):
    """
    查询allblue订单号对应的子单数量
    Args:
        order_number: 主单/子单号
    Returns:
    """
    if BEARER_TOKEN == "":
        logger.error("allblue token数据为空，请先进行登录操作！！！")
        return None

    url = f"{BASE_URL}/api/flightOrder/landing/getLandingCounter"
    body_str = {"packageNumber": package_number}

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "content-type": "application/json;charset=UTF-8",
        "origin": "https://private-allblue.gloryholiday.com",
        "referer": "https://private-allblue.gloryholiday.com/",
        "Authorization": BEARER_TOKEN
    }

    ret_json = session.post(url, headers=headers, json=body_str).json()
    if ret_json.get("code", 0) == 10000:
        # logger.info(f"【allblue查询订单号对应的子单数量】订单编号：{order_number}查询成功！！！")
        return ret_json
    else:
        logger.error(f"【allblue查询订单号对应的子单数量】主单/子单号：{package_number}查询失败！！！！")
        return None


def allblue_query_night_king_pnr(pnr_code, provider):
    """
    查询allblue订单号对应的子单数量
    Args:
        pnr_code: pnr编码
        provider：提供者
    Returns:
    """
    if BEARER_TOKEN == "":
        logger.error("allblue token数据为空，请先进行登录操作！！！")
        return None

    url = f"{BASE_URL}/api/nightKing/rtPnr"
    body_str = {"provider": provider, "pnrCode": pnr_code}

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "content-type": "application/json;charset=UTF-8",
        "origin": "https://private-allblue.gloryholiday.com",
        "referer": "https://private-allblue.gloryholiday.com/",
        "Authorization": BEARER_TOKEN
    }

    ret_json = session.post(url, headers=headers, json=body_str).json()
    if ret_json.get("code", 0) == 10000:
        # logger.info(f"【allblue查询订单号对应的子单数量】订单编号：{order_number}查询成功！！！")
        return ret_json
    else:
        logger.error(f"【allblue查询pnr信息】pnr:{pnr_code}，查询失败！！！！")
        return None


def allblue_query_after_sale_remark_list(token, package_number):
    """
    查询allblue售后备注列表
    Args:
        package_number: 主单号
    Returns:
    """
    logger.info(f"【allblue查询订单备注】package_number={package_number}")
    url = f"{BASE_URL}/api/afterSale/remarkRecord/list"
    body_str = {
        "refNumber": package_number,
        "categoryQuery": {
            "value": "RR_BUNDLE"
        }
    }
    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "content-type": "application/json;charset=UTF-8",
        "origin": "https://private-allblue.gloryholiday.com",
        "referer": "https://private-allblue.gloryholiday.com/",
        "Authorization": token
    }

    ret_json = session.post(url, headers=headers, json=body_str).json()
    if ret_json.get("code", 0) == 10000:
        return ret_json
    else:
        logger.error(f"【allblue查询订单备注】订单编号：{package_number}查询失败！！！！")
        return None


def allblue_query_flight_order_detail(token, package_number):
    """
    查询allblue订单号对应的子单数量
    Args:
        order_number: 主单/子单号
    Returns:
    """
    logger.info(f"【allblue查询订单详情】package_number={package_number}")

    url = f"{BASE_URL}/api/flightOrder/flightOrderDetail"
    body_str = {"packageNumber": package_number,"orderPosition":"FlightSubOrder"}
    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "content-type": "application/json;charset=UTF-8",
        "origin": "https://private-allblue.gloryholiday.com",
        "referer": "https://private-allblue.gloryholiday.com/",
        "Authorization": token
    }

    ret_json = session.post(url, headers=headers, json=body_str).json()
    if ret_json.get("code", 0) == 10000:
        return ret_json
    else:
        logger.error(f"【allblue查询订单详情】订单编号：{package_number}查询失败！！！！")
        return None


def allblue_query_flight_order_order(order_number):
    """
    查询退票订单对应的信息
    :param order_number: 订单号
    :return: dict: 处理后的结果数据
    """
    logger.info(f"【allblue查询退票订单指定乘机人信息】订单编号：{order_number}")
    if BEARER_TOKEN == "":
        logger.error("allblue token数据为空，请先进行登录操作！！！")
        return None

    url = f"{BASE_URL}/api/flightOrder/orders"
    body_str = {"otaOrderStatuses": [], "packageNumber": "", "flightOrderId": "", "yuetuPnr": "", "cids": [],
                "otaOrderStatus": "", "otaOrderNumber": order_number, "orderStatus": "", "marketingCarrier": "",
                "marketingFlightNumber": "", "providerNames": [], "passengerNames": "",
                "travelAt": {"start": "", "end": ""}, "ticketNum": "", "airlineLocator": "", "providerOrderNo": "",
                "pnr": "", "tripDepCity": "", "tripRetCity": "", "otaOrderNumberExistLimit": True,
                "ticketExtended": "ALL", "providerSettleStatus": [], "platformSettleStatus": [],
                "providerReconciliationStatus": [], "platformReconciliationStatus": [], "flightOrderType": "",
                "createdAtTimeConformity": [], "otaReceivedTktAtConformity": [], "createdAt": {"start": "", "end": ""},
                "otaReceivedTktAt": {"start": "", "end": ""}, "quotationType": "", "ticketIssuer": "",
                "manualTicketing": "", "orderStatuses": [], "probe": "", "cabinDowngradeState": "NON_PROCESSING",
                "cabinDowngradeLowPrice": "", "asc": False, "sortBy": "created_at", "markRuleCondition": "",
                "orderRemarkQuery": {"orderRemarkType": ""}, "page": 1, "size": 20}
    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "content-type": "application/json;charset=UTF-8",
        "origin": "https://private-allblue.gloryholiday.com",
        "referer": "https://private-allblue.gloryholiday.com/",
        "Authorization": BEARER_TOKEN
    }

    ret_json = session.post(url, headers=headers, json=body_str).json()
    if ret_json.get("code", 0) == 10000:
        return ret_json
    else:
        logger.error(f"【allblue查询订单】订单编号：{order_number}查询失败！！！！")
        return None


def allblue_query_order_passenger_info(order_number, passenger_count=None, passenger_name=None, file_name=None):
    """
    查询allblue订单号对应的乘机人支付金额等信息
    Args:
        order_number: 订单号
        passenger_name: 乘机人姓名
    Returns:
        dict: 处理后的结果数据
    """

    logger.info(f"【allblue查询订单指定乘机人信息】订单编号：{order_number}，乘机人名称：{passenger_name}！！")
    if BEARER_TOKEN == "":
        logger.error("allblue token数据为空，请先进行登录操作！！！")
        return None

    ret_json = allblue_query_order(order_number)
    if ret_json is None:
        return None

    ##获取航班平台订单信息
    order_json = ret_json.get("data", {}).get("viewInfo", [])[0]

    flight_order_bundle_info = order_json.get("flightOrderBundleInfo", {})

    ## 供应侧订单集合
    flight_orders_list = order_json.get("flightOrders", [])

    ## 获取回帖票号时间
    reply_ticket_number_time = flight_order_bundle_info.get("platformInfo", {}).get("otaReceivedTktTime", {}).get(
        "seconds", "")

    ##支付价金额
    payment_amount = None
    flight_order_type = flight_order_bundle_info.get("platformInfo", {}).get("flightOrderType", "")

    ## 供应侧订单集合  正常的为ORDER_TICKETING_SUCCESS
    if len(flight_orders_list) > 1:
        logger.info(f"订单编号：{order_number},存在多个供应商订单。需要过滤掉状态不正确的订单信息")
        filtered_data = [data for data in flight_orders_list if data.get("orderStatus") != "ORDER_CANCELLED"
                         and data.get("orderStatus") != "ORDER_CREATED_FAILED"
                         and data.get("orderStatus") != "ORDER_TICKETING_FAILED"
                         and data.get("orderStatus") != "ORDER_VOIDED"
                         and data.get("orderStatus") != "ORDER_CREATED"
                         ]
        # logger.info(f"过滤后的供应商订单集合：{filtered_data}")
        pax_tkt_num_info_list = filtered_data[0].get("paxTktNumInfos", [])
        pnr = filtered_data[0].get("pnrs", [])[0]
        provider_name = filtered_data[0].get("providerName", "")
    else:
        pax_tkt_num_info_list = flight_orders_list[0].get("paxTktNumInfos", [])
        pnr = flight_orders_list[0].get("pnrs", [])[0]
        provider_name = flight_orders_list[0].get("providerName", "")

    prefix_tkt_no_list = set()
    for pax_tkt_num_info in pax_tkt_num_info_list:
        name = pax_tkt_num_info.get("passengerInfo", {}).get("name", "")
        if passenger_name is None or name == passenger_name:
            ticket_number_info_list = pax_tkt_num_info.get("ticketNumberInfo", [])
            for ticket_number_info in ticket_number_info_list:
                prefix_tkt_no = ticket_number_info.get("prefixTktNo", "")
                tktNo = ticket_number_info.get("tktNo", "")
                if prefix_tkt_no == "":
                    prefix_tkt_no = tktNo[:3]
                    logger.info(f"乘机人：{name},订单号：{order_number}，订单前缀为空，已自动匹配前3位：{prefix_tkt_no}")
                prefix_tkt_no_list.add(prefix_tkt_no)
            # logger.info(f"乘机人：{name},已成功匹配。订单前缀集合：{prefix_tkt_no_list}")
            break

    ##通过订单前缀去map中查询航司编码，如果没有则在线去查询
    passengers = flight_order_bundle_info.get("platformInfo", {}).get("passengers", [])
    order_passenger_count = len(passengers)

    ##成人价格
    payment_amount_adt = None
    ##儿童价格
    payment_amount_chd = None
    ##婴儿价格
    payment_amount_inf = None
    ## 获取平台订单信息：  B端价格信息下的乘客信息集合
    passengers = flight_order_bundle_info.get("platformInfo", {}).get("passengers", [])
    payment_amount = 0
    for passenger_json in passengers:
        ## 名称为空，则是算所有人的总支付金额
        if passenger_name is None:
            ##如果不是包含行李的订单，取支付金额。
            if flight_order_type == "ORDER_BAGGAGE":
                ##如果包含了行李则去获取对外报价
                logger.info(f"订单：{order_number}包含了行李，取对外报价！！！")
                payment_amount = payment_amount + passenger_json.get("perPlatformSettleInfo", {}).get("outTotal", 0)
            else:
                payment_amount = payment_amount + passenger_json.get("perPlatformSettleInfo", {}).get("payTotal", 0)
        else:
            name = passenger_json.get("name", "")
            if name == passenger_name:
                ##如果不是包含行李的订单，取支付金额。
                if flight_order_type == "ORDER_BAGGAGE":
                    ##如果包含了行李则去获取对外报价
                    logger.info(f"订单：{order_number}包含了行李，取对外报价！！！")
                    payment_amount = passenger_json.get("perPlatformSettleInfo", {}).get("outTotal", 0)
                else:
                    payment_amount = passenger_json.get("perPlatformSettleInfo", {}).get("payTotal", 0)
                break

    ## 数量不为空，则去给价格赋值
    if passenger_count is not None:
        for passenger_json in passengers:
            passenger_type = passenger_json.get("passengerType", "")
            ##成人价格
            if passenger_type == "PT_ADT":
                if flight_order_type == "ORDER_BAGGAGE":
                    payment_amount_adt = passenger_json.get("perPlatformSettleInfo", {}).get("outTotal", 0)
                else:
                    payment_amount_adt = passenger_json.get("perPlatformSettleInfo", {}).get("payTotal", 0)
            ##儿童
            elif passenger_type == "PT_CHD":
                if flight_order_type == "ORDER_BAGGAGE":
                    payment_amount_chd = passenger_json.get("perPlatformSettleInfo", {}).get("outTotal", 0)
                else:
                    payment_amount_chd = passenger_json.get("perPlatformSettleInfo", {}).get("payTotal", 0)
            ##婴儿
            elif passenger_type == "PT_INF":
                if flight_order_type == "ORDER_BAGGAGE":
                    payment_amount_inf = passenger_json.get("perPlatformSettleInfo", {}).get("outTotal", 0)
                else:
                    payment_amount_inf = passenger_json.get("perPlatformSettleInfo", {}).get("payTotal", 0)

    ##外币的订单
    if file_name is not None and ("_ctripHK_" in file_name or "ctripHKlh" in file_name):
        ## 获取平台订单信息：  B端价格信息下的乘客信息集合
        pay_total_price = flight_order_bundle_info.get("platformInfo", {}).get("priceInfo", {}).get("summaryPriceInfo",
                                                                                                    {}).get(
            "payTotalPrice", "")
        if payment_amount_adt is not None:
            payment_amount_adt = int(pay_total_price) / int(order_passenger_count)
        elif payment_amount_chd is not None:
            payment_amount_chd = int(pay_total_price) / int(order_passenger_count)
        elif payment_amount_inf is not None:
            payment_amount_inf = int(pay_total_price) / int(order_passenger_count)

        payment_amount = pay_total_price

    depDate = order_json.get("bundleTripInfo", {}).get("depDateBeijing", "")
    retDate = order_json.get("bundleTripInfo", {}).get("retDateBeijing", "")
    carriers = order_json.get("bundleTripInfo", {}).get("carriers", [])

    latest_flight_date = depDate
    if retDate != "":
        latest_flight_date = retDate

    package_number = flight_order_bundle_info.get("packageNumber", "")

    if payment_amount is not None:
        logger.info(
            f"【allblue查询订单指定乘机人信息】pnr:{pnr},provider_name:{provider_name},package_number:{package_number},订单编号：{order_number}查询成功，乘机人名称：{passenger_name}，"
            f"支付金额：{payment_amount}，回帖票号时间：{reply_ticket_number_time}，最晚乘机日：{latest_flight_date}，"
            f"航司订单票号前缀集合：{prefix_tkt_no_list},单个成人价格：{payment_amount_adt},单个儿童价格：{payment_amount_chd}"
            f",单个婴儿价格：{payment_amount_inf}！！订单人数：{order_passenger_count},传入的乘机人数：{passenger_count}")
        return {'pnr': pnr, 'provider_name': provider_name, 'package_number': package_number,
                'payment_amount': payment_amount, 'reply_ticket_number_time': reply_ticket_number_time,
                'latest_flight_date': latest_flight_date, "carriers": str(carriers),
                "prefix_tkt_no_list": prefix_tkt_no_list, "payment_amount_adt": payment_amount_adt,
                "payment_amount_chd": payment_amount_chd, "payment_amount_inf": payment_amount_inf,
                "order_passenger_count": order_passenger_count, "passenger_count": passenger_count}


def text_to_image(text, output_path="output.png", font_size=20):
    # 选择字体（需要系统中存在该字体）
    try:
        font = ImageFont.truetype("arial.ttf", font_size)
    except:
        font = ImageFont.load_default()

    # 创建临时绘图对象来计算文本大小
    test_image = Image.new('RGB', (1, 1))
    test_draw = ImageDraw.Draw(test_image)

    # 新方法计算文本大小
    # 方法1：使用 textbbox (推荐)
    bbox = test_draw.textbbox((0, 0), text, font=font)
    text_width = bbox[2] - bbox[0]
    text_height = bbox[3] - bbox[1]

    # 或者方法2：使用 textlength (仅宽度)
    # text_width = test_draw.textlength(text, font=font)
    # text_height = font.size

    # 创建图片（留10像素边距）
    image = Image.new('RGB', (text_width + 20, text_height + 20), color=(255, 255, 255))
    draw = ImageDraw.Draw(image)

    # 绘制文本（居中显示）
    draw.text((10, 10), text, font=font, fill=(0, 0, 0))

    # 保存图片
    image.save(output_path)
    print(f"图片已保存到 {output_path}")


def is_numeric(s):
    """检查字符串是否为数字"""
    return s.isdigit()


def travelport_rt_pnr_to_segment_str(segment_arr):
    """将航段数组转换为字符串（简化版，原函数未提供）"""
    return ' '.join(segment_arr)


def one_G_handle(rt_pnr):
    head_index = rt_pnr.find("1.1")
    if head_index == -1:
        return "", "", []

    end_index = rt_pnr[head_index:].find("\n** ")
    if end_index == -1:
        end_index = rt_pnr[head_index:].find("\n)><")
        if end_index == -1:
            end_index = len(rt_pnr) - head_index

    content = rt_pnr[head_index:head_index + end_index]
    split = content.split('\n')
    if not split:
        return "", "", []

    name = split[0].strip()
    segment_arr = []
    segment_str_arr = []
    not_have_name = False

    for line in split[1:]:
        arr = line.split()
        if not arr:
            continue

        # 检查是否为人名行 (格式如 x.1)
        index = arr[0].find(".1")
        if not not_have_name and 0 < index <= 3:
            name += line.strip()
        else:
            # 开始航段后就不再有人名
            not_have_name = True
            if len(arr) == 1:
                continue
            if arr[1] == "T":
                continue
            segment_arr.append(arr)

    # 组装航段信息
    for segment in segment_arr:
        if not segment:
            continue

        str_num = segment[0].rstrip('.')
        if is_numeric(str_num):
            if len(segment) < 9:
                continue

            # 处理跨天符号
            if len(segment[8]) <= 1:
                segment = segment[:8] + segment[9:]

            if len(segment) >= 9:
                segment_str = travelport_rt_pnr_to_segment_str(segment[:9])
                segment_str_arr.append(segment_str)

    lines = rt_pnr.splitlines()  # 拆分成行列表
    if lines:  # 确保至少有一行
        lines[0] = lines[0].split('/')[0]  # 修改首行（去除 '/' 及之后内容）
        rt_pnr = '\n'.join(lines)  # 重新组合成字符串
    return rt_pnr, name, segment_str_arr


def one_A_handle(rt_pnr):
    head_index = rt_pnr.find("1.")
    if head_index == -1:
        return "", "", []

    end_index = len(rt_pnr) - head_index
    content = rt_pnr[head_index:head_index + end_index]
    split = content.split('\n')
    if not split:
        return "", "", []

    name = split[0].strip()
    segment_arr = []
    segment_str_arr = []
    not_have_name = False

    for line in split[1:]:
        arr = line.split()
        if not arr:
            continue

        # 检查是否为人名行 (格式如 1.)
        index = arr[0].find(".")
        if not not_have_name and 0 < index <= 3:
            name += line.strip()
        else:
            # 开始航段后就不再有人名
            not_have_name = True
            if len(arr) == 1:
                continue
            segment_arr.append(arr)

    # 组装航段信息
    for segment in segment_arr:
        if not segment:
            continue

        str_num = segment[0].rstrip('.')
        if is_numeric(str_num):
            if len(segment) < 9:
                continue

            # # 处理跨天符号
            # if len(segment[8]) <= 1:
            #     segment = segment[:8] + segment[9:]

            if len(segment) >= 9:
                segment_str = travelport_rt_pnr_to_segment_str(segment[:9])
                segment_str_arr.append(segment_str)

    lines = rt_pnr.splitlines()  # 拆分成行列表
    if lines:  # 确保至少有一行
        lines[0] = lines[0].split('/')[0]  # 修改首行（去除 '/' 及之后内容）
        rt_pnr = '\n'.join(lines)  # 重新组合成字符串
    return rt_pnr, name, segment_str_arr


def sabre_rt_pnr_to_segment_str(s):
    """将航段字符串数组拼接成特定格式的字符串

    参数:
        s: 航段信息字符串列表

    返回:
        str: 用"-"连接前11个元素（如果存在）的字符串
    """
    # return "-".join(s[:11]) if len(s) >= 11 else "-".join(s)
    return ' '.join(s)


def sabre_have_end_code(s):
    """检查字符串是否以"/E"结尾

    参数:
        s: 要检查的字符串

    返回:
        bool: 如果字符串以"/E"结尾返回True，否则返回False
    """
    return len(s) >= 2 and s[-2:] == "/E"


def one_S_handle(rt_pnr):
    """
    从 Sabre PNR 文本中提取姓名和航段信息

    参数:
        rt_pnr: Sabre PNR 文本字符串

    返回:
        tuple: (姓名, 航段信息列表)
    """
    head_index = rt_pnr.find("1.1")
    end_index = rt_pnr.find("\nTKT/TIME LIMIT")
    if end_index < 0:
        return "", "", []

    rt_pnr_replice = rt_pnr[:end_index]
    content = rt_pnr[head_index:end_index]
    split = content.split('\n')

    if not split:
        return "", "", []

    name = split[0].strip()
    segment_arr = []
    segment_str_arr = []
    not_have_name = False

    for line in split[1:]:
        arr = re.split(r'\s+', line.strip())
        if not arr:
            continue

        # 检查是否为人名行 (格式如 x.1)
        index = arr[0].find(".1")
        if not not_have_name and 0 < index <= 3:
            name += line.strip()
        else:
            # 开始航段后就不再有人名
            not_have_name = True

            if len(arr) >= 9:
                # 处理航班号过长的情况 (如 AC6961V -> AC 6961V)
                if len(arr[1]) > 2:
                    arr = [arr[0], arr[1][:2], arr[1][2:]] + arr[2:]

                # 处理非数字情况 (如 29JUL -> 29JU L)
                if not is_numeric(arr[2]):
                    split_pos = len(arr[2]) - 1
                    arr = [arr[0], arr[1], arr[2][:split_pos], arr[2][split_pos:]] + arr[3:]

                # 处理打包行程带*的情况 (如 IAHMUC*HK2 -> IAHMUC HK2)
                if len(arr[5]) > 6 and '*' in arr[5]:
                    parts = arr[5].split('*', 1)
                    arr = arr[:5] + [parts[0], parts[1]] + arr[6:]

            segment_arr.append(arr)

    # 组装航段信息
    i = 0
    while i < len(segment_arr):
        if is_numeric(segment_arr[i][0]):
            # 检查是否有/E结尾
            if sabre_have_end_code(segment_arr[i][-1]):
                if len(segment_arr[i]) < 10:
                    return "", "", []
                segment_str_arr.append(sabre_rt_pnr_to_segment_str(segment_arr[i]))
                i += 1
                continue

            # 检查下一行是否不是数字开头并且有/E
            if (i < len(segment_arr) - 1 and
                    not is_numeric(segment_arr[i + 1][0]) and
                    sabre_have_end_code(segment_arr[i + 1][-1])):
                segment_str_arr.append(sabre_rt_pnr_to_segment_str(segment_arr[i]))
                i += 2
            else:
                i += 1
        else:
            i += 1

    return rt_pnr_replice, name, segment_str_arr


def travelport_get_name_and_segment(rt_pnr):
    """Python版实现"""
    type = ""
    first_line = rt_pnr.splitlines()[0]
    last_line = rt_pnr.splitlines()[-1]

    head_index = rt_pnr.find("1.1")
    one_G_end_index = rt_pnr[head_index:].find("\n** ")

    ##首行包含/ 并且文本中存在1.1的字符，并且（尾行是字符)><  或者 字符串中包含\n**） 有这些特征则表示为1G
    if '/' in first_line and (one_G_end_index != -1 or last_line.endswith(')><')) and head_index != -1:
        type = "1G"

    ##文本中包含1.1的文本，并且包含TKT/TIME LIMIT的文本
    one_S_end_index = rt_pnr.find("\nTKT/TIME LIMIT")
    if one_S_end_index != -1 and head_index != -1:
        type = "1S"

    ##首字母包含RP/
    if rt_pnr.startswith("RP/"):
        type = "1A"

    if type == "1G":
        logger.info("识别为1G")
        rt_pnr, name, segment_str_arr = one_G_handle(rt_pnr)
        return type, rt_pnr, name, segment_str_arr
    elif type == "1S":
        logger.info("识别为1S")
        rt_pnr, name, segment_str_arr = one_S_handle(rt_pnr)
        return type, rt_pnr, name, segment_str_arr
    elif type == "1A":
        logger.info("识别为1A")
        rt_pnr, name, segment_str_arr = one_A_handle(rt_pnr)
        return type, rt_pnr, name, segment_str_arr
    else:
        logger.error(f"解析类型失败。不支持的类型。rt_pnr={rt_pnr}")
        return type, "", "", []

    # 查找结束位置


def allblue_query_change_order(use_token, platform_ref_number: str):
    """
    查询改签订单号
    """
    url = f"{BASE_URL}/api/afterSale/changeOrder/orders"
    body_str = {"platformSettleStatus": [], "providerSettleStatus": [], "platformReconciliationStatus": [],
                "providerReconciliationStatus": [],
                "orderNumber": "", "yuetuPnr": "", "otaOrderNumber": "", "ticketNumber": "", "priority": "",
                "changeType": "", "cids": [], "operationStatus": [],
                "creators": [], "followers": [], "createTime": {"start": "", "end": ""},
                "depTime": {"start": "", "end": ""}, "providerName": "", "pnr": "",
                "platformRefNumber": platform_ref_number, "latestStatusUpdateTime": {"start": "", "end": ""},
                "validatingCarrier": "", "markRuleCondition": [], "orderRemarkQuery": {"orderRemarkType": ""},
                "ownerMarkQuery": None, "changeTypes": None, "preExchBjsTime": None, "page": 1, "size": 10}
    # 使用传入的 token 或全局 token
    auth_token = use_token if use_token else BEARER_TOKEN

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "content-type": "application/json;charset=UTF-8",
        "origin": "https://private-allblue.gloryholiday.com",
        "referer": "https://private-allblue.gloryholiday.com/",
        "Authorization": auth_token
    }

    ret_json = session.post(url, headers=headers, json=body_str).json()
    if ret_json.get("code", 0) == 10000:
        return ret_json
    else:
        return None


def allblue_query_manual_tasks(use_token, start_at: str, page_number=1, select_task_id=None):
    """
    查询allblue的人工任务列表，废旧出新
    """
    try:
        logger.info("【查询人工任务】废旧出新订单列表！！！！")
        url = f"{BASE_URL}/api/flightOrder/manualTask/tasks"
        if select_task_id != None:
            body_str = {"size": 10, "page": page_number, "sortBy": "", "asc": "", "cids": [],
                        "manualTaskType": ["MTT_CABIN_DOWNGRADE_VOID_ISSUE"], "taskId": select_task_id, "handler": "",
                        "refNumber": "",
                        "providerNames": [], "manualTaskStatuses": ["MTS_PENDING", "MTS_PROCESSING", "MTS_CLOSED"],
                        "createTime": {"startAt": "", "endAt": ""}, "department": "MTD_TICKETING_GROUP",
                        "providerOrderNo": "", "lowPrice": "", "tktSource": [], "remark": ""}
        else:
            body_str = {"size": 10, "page": page_number, "sortBy": "", "asc": "", "cids": [],
                        "manualTaskType": ["MTT_CABIN_DOWNGRADE_VOID_ISSUE"], "taskId": "", "handler": "",
                        "refNumber": "",
                        "providerNames": [], "manualTaskStatuses": ["MTS_PENDING", "MTS_PROCESSING", "MTS_CLOSED"],
                        "createTime": {"startAt": start_at, "endAt": ""}, "department": "MTD_TICKETING_GROUP",
                        "providerOrderNo": "", "lowPrice": "", "tktSource": [], "remark": ""}
        # 使用传入的 token 或全局 token
        auth_token = use_token if use_token else BEARER_TOKEN

        headers = {
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
            "content-type": "application/json;charset=UTF-8",
            "origin": "https://private-allblue.gloryholiday.com",
            "referer": "https://private-allblue.gloryholiday.com/",
            "Authorization": auth_token
        }

        ret_json = session.post(url, headers=headers, json=body_str).json()
        if ret_json.get("code", 0) == 10000:
            return ret_json
        else:
            return None
    except Exception as e:
        logger.error(f"【查询人工任务】失败，异常：{e}")
        return None


##查询所有供应商的配置
def allblue_query_provider_configs(use_token):
    """
       查询 allblue 退票订单
       Args:
           yuetu_pnr: 内部单号
           use_token: 可选的 token，如果不传则使用全局的 BEARER_TOKEN
       Returns:
           dict: 查询结果，成功返回响应 JSON，失败返回 None
       """
    try:

        url = f"{BASE_URL}/api/marineford/ppConfig/provider/configs"
        body_str = {"page": 1, "size": 500, "providerName": "", "alias": "", "displayNumber": "", "providerType": "",
                    "provider": "", "enabled": True}

        # 使用传入的 token 或全局 token
        auth_token = use_token if use_token else BEARER_TOKEN

        headers = {
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
            "content-type": "application/json;charset=UTF-8",
            "origin": "https://private-allblue.gloryholiday.com",
            "referer": "https://private-allblue.gloryholiday.com/",
            "Authorization": auth_token
        }
        ret_json = session.post(url, headers=headers, json=body_str).json()
        if ret_json.get("code", 0) == 10000:
            return ret_json
        else:
            logger.error(f"【查询所有的供应商配置】失败，异常：{ret_json}")
            return None
    except Exception as e:
        logger.error(f"获取 token 失败。{e}")
        return None


##走 http 查询退票订单
def allblue_query_refund_order(use_token, page_number=1, yuetu_pnr=None, mark_rule_condition="中东", carrier=""):
    """
    查询 allblue 退票订单
    Args:
        yuetu_pnr: 内部单号
        use_token: 可选的 token，如果不传则使用全局的 BEARER_TOKEN
    Returns:
        dict: 查询结果，成功返回响应 JSON，失败返回 None
    """
    try:

        url = f"{BASE_URL}/api/afterSale/refundOrder/orders"
        body_str = {"providerRefundTypes": {"refundTypes": []}, "providerInvoluntaryType": [],
                    "depTime": {"start": "", "end": ""}, "createTime": {"start": "", "end": ""},
                    "platformRefundTime": {"start": "", "end": ""}, "providerRefundTime": {"start": "", "end": ""},
                    "latestStatusUpdateTime": {"start": "", "end": ""}, "markRuleCondition": "中东",
                    "cids": [],
                    "orderNumber": "", "keepFollowers": "", "yuetuPnr": yuetu_pnr, "otaOrderNumber": "",
                    "operationStatus": ["RFS_PROVIDER_REPLY", "RFS_PROVIDER_CLOSING"], "priority": "", "creators": [],
                    "followers": [], "refundTypeQuery": {"refundTypes": []}, "ticketNumber": "", "providerNames": [],
                    "pnr": "", "platformRefNumber": "", "involuntaryType": "", "providerSettleStatus": "PSS_ALL",
                    "platformSettleStatus": "PLASS_ALL", "providerOrderNo": "", "validatingCarrier": "",
                    "autoStatus": {"status": ""}, "scanMax": None, "markQuery": [],
                    "noShowBjsTime": {"start": "", "end": ""}, "pccTkttime": {"start": "", "end": ""},
                    "refundKeepQuery": {"keep": False}, "paxPnrCancel": {"cancelStatus": ""},
                    "orderRemarkQuery": {"orderRemarkType": ""}, "emdNumber": "",
                    "multiAutoStatus": [],
                    "refundedBjsTime": {"start": "", "end": ""}, "workFinishTime": {"start": "", "end": ""},
                    "uptoTime": {"start": "", "end": ""}, "currentStatusDeadlineBjsTime": {"start": "", "end": ""},
                    "relatedInfos": [], "manualMarkRefundQuery": "", "refundWayType": None, "refundWayComment": "",
                    "tktStatusOr": [], "expiredLossMarkQuery": {"mark": "", "markTime": {"start": "", "end": ""}},
                    "pushQuery": {"pushProvider": "IGNORE"}, "ownerMarkQuery": None,
                    "refuseDeadline": {"start": "", "end": ""}, "page": page_number, "asc": False, "size": 10}

        # 使用传入的 token 或全局 token
        auth_token = use_token if use_token else BEARER_TOKEN

        headers = {
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
            "content-type": "application/json;charset=UTF-8",
            "origin": "https://private-allblue.gloryholiday.com",
            "referer": "https://private-allblue.gloryholiday.com/",
            "Authorization": auth_token
        }

        ret_json = requests.post(url, headers=headers, json=body_str).json()
        if ret_json.get("code", 0) == 10000:
            return ret_json
        else:
            logger.error(f"【查询退票订单】失败，异常：{ret_json}")
            return None
    except Exception as e:
        logger.error(f"获取 token 失败。{e}")
        return None


def update_refund_order_ticket_status(use_token, child_order_number):
    url = f"{BASE_URL}/api/afterSale/refundOrder/UpdateRefundOrderTicketStatus"
    body_str = {"childOrderNumber": child_order_number}

    # 使用传入的 token 或全局 token
    auth_token = use_token if use_token else BEARER_TOKEN

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "content-type": "application/json;charset=UTF-8",
        "origin": "https://private-allblue.gloryholiday.com",
        "referer": "https://private-allblue.gloryholiday.com/",
        "Authorization": auth_token
    }

    ret_json = session.post(url, headers=headers, json=body_str, timeout=30).json()
    if ret_json.get("code", 0) == 10000:
        return ret_json
    else:
        return None


def grpc_query_refund_order(platform_order_no: str):
    client = get_refund_order_service_grpc_client()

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
        "page_request": {"page": 1, "size": 10, "asc": False},
        # "operation_status": [""],
        "provider_settle_status": "PSS_ALL",
        "platform_settle_status": "PLASS_ALL",
        "view_base_query": {"ota_order_number": platform_order_no},
        # "mark_rule_condition": ""
    }
    request_from_json = ParseDict(dict_data, aftersale_orders_pb2.RefundOrderViewRequest())

    ret_response = client.FindRefundOrderViews(request_from_json)
    return ret_response


def grpc_query_refund_order_remark(ref_number: str, category="RR_REFUND"):
    client = get_remark_record_service_grpc_client()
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
        "ref_number": ref_number,
        "category_query": {"value": category}
    }
    request_from_json = ParseDict(dict_data, aftersale_orders_pb2.FindRemarkRequest())
    ret_response = client.FindRemark(request_from_json)
    return ret_response


##走 grpc 添加退票订单备注RR_REFUND 表示退票订单备注，RR_BUNDLE表示机票子单备注
def grpc_add_refund_order_remark(ref_number: str, remark_content: str, category="RR_REFUND"):
    client = get_remark_record_service_grpc_client()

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
        "record": {"ref_number": ref_number, "content": remark_content + "\n", "category": category},
    }
    request_from_json = ParseDict(dict_data, aftersale_orders_pb2.CreateRemarkRequest())

    ret_response = client.CreateRemark(request_from_json)
    ret_status = ret_response.base_response.status
    # print(ret_status)
    # print(ret_response)




if __name__ == '__main__':
    # 从 Redis 获取 token
    # token = get_allblue_token_from_redis()
    # if not token:
    #     logger.info("【Redis 中未找到 allblue token】,尝试登录...")
    #     is_allblue_login = allblue_login()
    #     if not is_allblue_login:
    #         logger.error("【allblue 登录失败】,本次风险单查询失败！！！！")
    #     token = get_allblue_token_from_redis()
    # if not token:
    #     logger.error("【Redis 中未找到 allblue token】,登录失败！！！！")
    #
    # ret_json = allblue_query_change_order(token, "2195635465")
    #
    # orders = ret_json.get("data", {}).get("orders", [])
    # ota_order_numbers = ""
    # if orders != [] and len(orders) > 0:
    #     ota_order_numbers_list = orders[0].get("bundleRefInfo", {}).get("otaOrderNumbers", [])
    #     # 将列表转换为逗号分隔的字符串
    #     ota_order_numbers = ",".join(ota_order_numbers_list) if ota_order_numbers_list else ""
    #
    # print(ota_order_numbers)
    t = grpc_query_refund_order_remark("GH20260315QX9X1")
    print(t)
