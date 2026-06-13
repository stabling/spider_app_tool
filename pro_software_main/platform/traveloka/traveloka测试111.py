# encoding=utf-8
import os
import re
import json
import binascii
import time
import uuid
from datetime import datetime, timedelta
from openpyxl import load_workbook
from openpyxl import Workbook

from apps.platform.third.allblue_script import allblue_query_price_comparison, get_allblue_token_from_redis, \
    allblue_login
from apps.utils.loggings import web_app_log as logger
import pandas as pd
from curl_cffi import requests

from aws_waf_token import GenerateSolutionMetadata

session = requests.Session()
session.proxies = {
    "https": "http://127.0.0.1:9000",
    "http": "http://127.0.0.1:9000",
}
session.verify = False


class TransferToWebkitForm:

    @staticmethod
    def choose_boundary() -> str:
        """
        Our embarrassingly-simple replacement for mimetools.choose_boundary.
        """
        return binascii.hexlify(os.urandom(16)).decode()

    @staticmethod
    def encode_multipart_formdata_self(fields: list, boundary=None):
        '''
        :param fields:
        :param boundary:
        :return:
        '''
        if boundary is None:
            boundary = '------WebKitFormBoundaryZ9owKqVu9SXax7MG'
        webkitformStr = ''
        for _ in fields:
            webkitformStr += f'''{boundary}\r\nContent-Disposition: form-data; name="{_['name']}"\r\n\r\n{_['val']}\r\n'''
        webkitformStr += f'''{boundary}--\r\n'''
        content_type = f"multipart/form-data; boundary={boundary[2:]}"
        return webkitformStr, content_type


class GenerateToken:
    USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36"
    SEC_CH_UA = '"Google Chrome";v="129", "Not=A?Brand";v="8", "Chromium";v="129"'

    def __init__(self, proxies=None):
        self.aws_waf_token = None
        self.proxies = proxies

    def req_challenge(self):
        url = "https://d9253bf4bdfd.edge.sdk.awswaf.com/d9253bf4bdfd/1fcfec27aa97/challenge.compact.js"
        headers = {
            "User-Agent": GenerateToken.USER_AGENT,
            "Accept-Encoding": "gzip, deflate, br, zstd",
            "pragma": "no-cache",
            "cache-control": "no-cache",
            "sec-ch-ua-platform": "\"Windows\"",
            "sec-ch-ua": GenerateToken.SEC_CH_UA,
            "sec-ch-ua-mobile": "?0",
            "sec-fetch-site": "cross-site",
            "sec-fetch-mode": "no-cors",
            "sec-fetch-dest": "script",
            "sec-fetch-storage-access": "active",
            "referer": "https://www.traveloka.com/",
            "accept-language": "zh-CN,zh;q=0.9"
        }
        response = requests.get(
            url,
            headers=headers,
            timeout=6,
            proxies=self.proxies,
            verify=False
        )

        _input = re.findall(r"eyJ[A-Za-z0-9+/=]+?'", response.text)[0][:-1]
        all_strings = re.findall("'([A-Za-z0-9+\-/=]+?)'", response.text)
        filter_string_by_length = list(filter(lambda x: len(x) >= 14, all_strings))
        sub_strings = filter_string_by_length[
                      filter_string_by_length.index(_input) - 2: filter_string_by_length.index(_input) + 3]
        final_strings = list(filter(lambda x: '123456789' not in x, sub_strings))
        last_string_list = []
        for _ in final_strings:
            if "-" in _:
                last_string_list.append(_)
            if len(_) >= 35:
                last_string_list.append(_)
        # if len(last_string_list) != 2:
        #     raise

        _input = last_string_list[0]
        _hmac = last_string_list[1]
        _region = "ap-east-1"
        logger.info(f"匹配到的：hmac:【{_hmac}】,input:【{_input}】,region:{_region}")

        return {
            "input": _input,
            "hmac": _hmac,
            "region": _region
        }

    def mp_verify(self, solution_metadata):
        url = "https://d9253bf4bdfd.edge.sdk.awswaf.com/d9253bf4bdfd/1fcfec27aa97/mp_verify"
        headers = {
            "User-Agent": GenerateToken.USER_AGENT,
            "Accept-Encoding": "gzip, deflate, br, zstd",
            "pragma": "no-cache",
            "cache-control": "no-cache",
            "sec-ch-ua-platform": "\"Windows\"",
            "sec-ch-ua": GenerateToken.SEC_CH_UA,
            "sec-ch-ua-mobile": "?0",
            "origin": "https://www.traveloka.com",
            "sec-fetch-site": "cross-site",
            "sec-fetch-mode": "cors",
            "sec-fetch-dest": "empty",
            "referer": "https://www.traveloka.com/",
            "accept-language": "zh-CN,zh;q=0.9",
            "priority": "u=1, i"
        }

        ##测试
        fields = [
            {'name': 'solution_data', 'val': ('A' * 1366) + "=="},
            {'name': 'solution_metadata',
             'val': json.dumps(solution_metadata, separators=(',', ':'), ensure_ascii=False)},
        ]
        webKitFormBoundaryValue, contentType = TransferToWebkitForm.encode_multipart_formdata_self(fields)
        headers['Content-Type'] = contentType

        response = requests.post(
            url,
            headers=headers,
            data=webKitFormBoundaryValue,
            timeout=60,
            proxies=self.proxies,
            verify=False
        )
        return json.loads(response.text)

    def run(self):
        challenge_param = self.req_challenge()

        solution_metadata = GenerateSolutionMetadata(
            domain="www.traveloka.com",
            referrer="https://www.traveloka.com/",
            location="https://www.traveloka.com/",
            userAgent=GenerateToken.USER_AGENT
        ).run(challenge_param)
        verify_result = self.mp_verify(solution_metadata)
        self.aws_waf_token = verify_result["token"]
        # print(f"获取到的token:【{self.aws_waf_token}】")
        return self.aws_waf_token


def search_flight_data(origin_code, destination_code, departure_date, search_id=None,
                       retry_count=0):
    # 如果没有传入search_id，则生成新的
    if search_id is None:
        search_id = str(uuid.uuid4())

    headers = {
        "User-Agent": GenerateToken.USER_AGENT,
        "Accept-Encoding": "gzip, deflate, br, zstd",
        "Content-Type": "application/json",
        "pragma": "no-cache",
        "cache-control": "no-cache",
        "x-route-prefix": "zh-en",
        "sec-ch-ua-platform": "\"Windows\"",
        "t-a-v": "262276",
        "tv-clientsessionid": "T1-web.01KPAFRS3KQMS4STFS0DW0W8JB",
        "sec-ch-ua": GenerateToken.SEC_CH_UA,
        "sec-ch-ua-mobile": "?0",
        "tv-country": "EN",
        "x-client-interface": "desktop",
        "www-app-version": "release_webfpr_20260410-f3e2ef718c",
        "fpr-search-id": "956682a0-1a90-4fbb-853a-36901ed9db5c",
        "tv-currency": "USD",
        "tv-mcc-id": "01KPAN5JE0B8J7YCZCRTA4MKCK",
        "x-domain": "flight",
        "tv-language": "zh_EN",
        "x-did": "MDFLUDg1TTdXRE03UUVQQkRZNjZSR0tQRFQ=",
        "origin": "https://www.traveloka.com",
        "sec-fetch-site": "same-origin",
        "sec-fetch-mode": "cors",
        "sec-fetch-dest": "empty",
        "referer": "https://www.traveloka.com/zh-en/flight/fullsearch?ap=JKTA.DPS&dt=22-04-2026.NA&ps=1.0.0&sc=ECONOMY",
        "accept-language": "zh-CN,zh;q=0.9",
        "priority": "u=1, i"
    }
    url = "https://www.traveloka.com/api/v2/flight/search/initial"
    data = {
        "fields": [],
        "data": {
            "tripType": "ONE_WAY",
            "seatPublishedClass": "ECONOMY",
            "journeys": [
                {
                    "originCode": origin_code,
                    "destinationCode": destination_code,
                    "departureDate": departure_date
                }
            ],
            "journeyIndex": 0,
            "selectedFlights": [],
            "numSeats": {
                "numAdults": 1,
                "numChildren": 0,
                "numInfants": 0
            },
            "searchId": search_id,
            "currency": "USD",
            "additionalData": {
                "utmId": None,
                "utmSource": None,
                "utmIdMarketing": None,
                "pageName": "SEARCH_RESULT",
                "searchSource": "ONE_WAY",
                "visitId": "2667a92f-233c-427c-9745-0d3b854a8c27",
                "usePromoFinder": True,
                "useDateFlow": False,
                "isBreakSmartCombo": False,
                "prefetchFlag": False
            },
            "filter": {
                "standAlone": True
            },
            "inventoryPricingDisplayType": "INDEPENDENT",
            "sharedFlights": [],
            "trackingMap": {}
        },
        "clientInterface": "desktop"
    }

    data = json.dumps(data, separators=(',', ':'))
    response = session.post(url, headers=headers, data=data)
    logger.info(f"查询航线：{origin_code} - {destination_code}，响应状态码: {response.status_code}")

    # 处理403状态码：直接重试一次
    if response.status_code == 403:
        logger.warning(f"查询航线：{origin_code} - {destination_code}，收到403状态码，等待2秒后重试...")
        time.sleep(2)
        response = session.post(url, headers=headers, data=data)
        logger.info(f"查询航线：{origin_code} - {destination_code}，重试后响应状态码: {response.status_code}")

    # 处理405状态码：重新获取token后再试一次
    if response.status_code == 405 or response.status_code == 202:
        logger.warning(f"查询航线：{origin_code} - {destination_code}，重新获取AWS WAF Token...")
        # ##tvl_tvs存入到session
        # session.cookies.clear()
        # get_tvl_tvs(aws_waf_token)
        # new_aws_waf_token = GenerateToken().run()
        # ##设置到cookie中去
        # session.cookies.set("aws-waf-token", new_aws_waf_token)
        # logger.info(f"查询航线：{origin_code} - {destination_code}，获取到新token:【{new_aws_waf_token}】")
        # time.sleep(1)
        # response = session.post(url, headers=headers, data=data)
        # logger.info(f"查询航线：{origin_code} - {destination_code}，重试后响应状态码: {response.status_code}")

    if response.status_code != 200:
        logger.error(f"查询航线：{origin_code} - {destination_code}，请求错误: {response.status_code}")
        return None

    ret_json = response.json()
    refresh_delay = ret_json.get("data", {}).get("meta", {}).get("refreshDelay", "")

    # 如果重试次数已达到3次，退出
    if retry_count >= 3:
        logger.warning(f"查询航线：{origin_code} - {destination_code}，已达到最大重试次数(3次)，停止查询")
        return None

    # 如果refresh_delay = 2。则递归调用，使用相同的search_id，重试次数+1
    if refresh_delay == "2":
        logger.info(f"查询航线：{origin_code} - {destination_code}，搜索未完成，第{retry_count + 1}次重试，等待3秒...")
        time.sleep(3)
        # 递归调用，使用相同的search_id，重试次数+1
        return search_flight_data(
            origin_code,
            destination_code,
            departure_date,
            search_id=search_id,
            retry_count=retry_count + 1
        )

    # search_completed不为true，解析数据
    logger.info("开始解析航班数据...")
    search_results = ret_json.get("data", {}).get("searchResults", [])
    logger.info(f"查询航线：{origin_code} - {destination_code}，总共查询到:【{len(search_results)}】条航班记录！！！")
    return search_results


def get_tvl_tvs(aws_waf_token):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36 Edg/138.0.0.0",
        "Accept-Encoding": "gzip, deflate, br, zstd",
        "Content-Type": "application/json",
        "x-route-prefix": "en-en",
        "www-app-version": "release_webdlp_20260409-ddeb2f6be2",
        "sec-ch-ua-platform": "\"Windows\"",
        "t-a-v": "262276",
        "tv-clientsessionid": "T1-web.01KPAQ8JQYVAT8CR5VA6QFTG0N",
        "tv-currency": "USD",
        "sec-ch-ua": "\"Not)A;Brand\";v=\"8\", \"Chromium\";v=\"138\", \"Microsoft Edge\";v=\"138\"",
        "sec-ch-ua-mobile": "?0",
        "tv-country": "EN",
        "tv-mcc-id": "01KPAQ8JQMK0YVKARZ5Q7W0MTX",
        "x-domain": "user",
        "tv-language": "en_EN",
        "x-client-interface": "desktop",
        "origin": "https://www.traveloka.com",
        "sec-fetch-site": "same-origin",
        "sec-fetch-mode": "cors",
        "sec-fetch-dest": "empty",
        "referer": "https://www.traveloka.com/en-en",
        "accept-language": "zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6",
        "priority": "u=1, i"
    }
    # cookies = {
    #     "aws-waf-token": aws_waf_token,
    # }
    url = "https://www.traveloka.com/api/v2/user/context/web"
    data = {
        "clientInterface": "desktop",
        "data": {
            "client": "MOBILE_WEB",
            "info": {
                "User-Agent": GenerateToken.USER_AGENT
            },
            "query": {}
        },
        "context": {},
        "fields": []
    }
    data = json.dumps(data, separators=(',', ':'))
    response = session.post(url, headers=headers, data=data)

    logger.info(f"获取tvl_tvs响应: {response.text}")
    logger.info(f"获取tvl_tvs状态: {response}")


if __name__ == "__main__":
    proxies = None
    aws_waf_token = GenerateToken().run()
    logger.info(f"获取到的token:【{aws_waf_token}】")

    # # 读取当前路径下的xlsx文件
    # current_dir = os.path.dirname(os.path.abspath(__file__))
    #
    # # 读取Excel文件
    # df = pd.read_excel("悦途TOP航司航线.xlsx")
    #
    # # 计算出发时间（当前时间+3天）
    # departure_date = (datetime.now() + timedelta(days=3)).strftime("%Y-%m-%d")
    # logger.info(f"出发日期: {departure_date}")
    # logger.info(f"共找到 {len(df)} 条航线数据\n")
    #
    # # 从 Redis 获取 token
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
    # ##tvl_tvs存入到session
    # get_tvl_tvs(aws_waf_token)
    # ##设置到cookie中去
    # session.cookies.update({"aws-waf-token": "02d47139-05e7-4a20-9e63-a7430cd562ae:AAoAvNgM1JgGAAAA:5F/NwyMAE6HFt6L4XjtV+zeMOpUb9JbIXnlPw1ZCZ0SykYR4PvX4YRHcOlcKuQPKsdyMnSZh2J38PPTzPboAeoxRo/uxL9K03Q7aQnbiasqT36EYyUBdTZfkoDyG9NQ7Hh9uvvw+0mPfOdfK8qEuPWbs/P3O/oJExOLzhIzO2w6RODQT40O7Y0K79uTRd6JjHCY="})
    #
    # # 准备输出Excel文件
    # output_file = os.path.join(current_dir,
    #                            f"allblue_traveloka_航线_比价结果_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx")
    # excel_headers = [
    #     '始发地', '目的地', '出发日期', '航班类型', '航班号', '第一段行程起飞时间', '供应商', '舱位',
    #     '货币', '承运航司', '运价类型', '成人价格', 'allblue行李', '行程信息',
    #     '是否匹配官网', '官网成人价格', '官网行李'
    # ]
    #
    # # 如果文件不存在，创建新文件并写入表头
    # if not os.path.exists(output_file):
    #     wb = Workbook()
    #     ws = wb.active
    #     ws.title = "比价结果"
    #     ws.append(excel_headers)
    #     wb.save(output_file)
    #     logger.info(f"创建新的Excel文件: {output_file}")
    #
    # # 遍历每一行数据
    # for index, row in df.iterrows():
    #     origin_code = str(row['dep_code'])
    #     destination_code = str(row['arr_code'])
    #     logger.info(f"处理第 {index + 1} 条航线: {origin_code} ->{destination_code}。日期：{departure_date}")
    #
    #     try:
    #         ## allblue比价工具返回的数据
    #         allblue_ret_comparison_json = allblue_query_price_comparison(token, "traveloka", origin_code,
    #                                                                      destination_code, departure_date)
    #         ret_data = allblue_ret_comparison_json.get("data", {}).get("data", [])
    #         logger.info(f"allblue比价工具返回的数据条数: {len(ret_data)}")
    #
    #         # 收集所有allblue的航线数据
    #         all_allblue_rows = []
    #
    #         if ret_data:
    #             for item_idx, item in enumerate(ret_data, 1):
    #                 logger.info(f"\n========== 处理第 {item_idx}/{len(ret_data)} 条航线数据 ==========")
    #                 flight_numbers_raw = item.get("flightNumbers", [])
    #                 logger.info(f"  原始航班数据: {flight_numbers_raw}")
    #                 flight_codes = []
    #                 flight_display = ""
    #                 for flight_number_one in flight_numbers_raw:
    #                     for flight_number_json in flight_number_one:
    #                         flight_codes.append(flight_number_json.get("flight", ""))
    #
    #                 logger.info(f"  提取后的航班号列表: {flight_codes}, 数量: {len(flight_codes)}")
    #
    #                 # 处理航班号展示：直飞显示单个，中转用_连接
    #                 if len(flight_codes) == 1:
    #                     flight_display = flight_codes[0]
    #                     flight_type = "直飞"
    #                 elif len(flight_codes) > 1:
    #                     flight_display = "_".join(flight_codes)
    #                     flight_type = f"中转({len(flight_codes)}程)"
    #                 else:
    #                     flight_display = ""
    #                     flight_type = "未知"
    #                     logger.warning(f"  警告: 未提取到有效的航班号")
    #
    #                 # logger.info(f"  航班类型: {flight_type}, 航班号: {flight_display}")
    #                 routing_list = item.get("routings", [])
    #                 logger.info(f"  航班号下的供应商数量：{len(routing_list)}")
    #                 for idx, routing in enumerate(routing_list, 1):
    #                     provider_name = routing.get('providerName', '')
    #                     cabin = routing.get('cabin', '')
    #                     currency = routing.get('currency', '')
    #                     validating_carrier = routing.get('validatingCarrier', '')
    #                     fare_type = routing.get('fareType', '')
    #                     show = routing.get('show', False)
    #                     if not show:
    #                         continue
    #
    #                     after_ai_policy_price = routing.get('afterAiPolicyPrice', {}).get("adult", 0)
    #
    #                     # 价格保疙2位小数，四舍五入
    #                     adult_show_price = round(after_ai_policy_price, 2)
    #
    #                     logger.info(f"对外展示的[{idx}] 供应商: {provider_name}")
    #                     # logger.info(f"        舱位: {cabin}")
    #                     # logger.info(f"        货币: {currency}")
    #                     # logger.info(f"        承运航司: {validating_carrier}")
    #                     # logger.info(f"        运价类型: {fare_type}")
    #                     # logger.info(f"        是否展示: {show}")
    #                     # logger.info(f"        成人价格: {adult_show_price} {currency}")
    #
    #                     # 收集所有行程段的信息
    #                     itinerary_segments = []
    #                     # 获取所有行程段的列表
    #                     itineraries = routing.get("itinerary", [])
    #                     for itinerary_idx, itinerary in enumerate(itineraries, 1):
    #                         segments = itinerary.get("segment", [])
    #                         # logger.info(f"        --- 第{itinerary_idx}段行程 (共{len(segments)}个航段) ---")
    #
    #                         for seg_idx, segment in enumerate(segments, 1):
    #                             carrier = segment.get("carrier", "")
    #                             flight_number = segment.get("flightNumber", "")
    #                             operating_carrier = segment.get("operatingCarrier", "")
    #                             operating_flight_number = segment.get("operatingFlightNumber", "")
    #                             code_share = segment.get("codeShare", False)
    #                             departure_airport = segment.get("departureAirport", "")
    #                             departure_time = segment.get("departureTime", "")
    #                             arrival_airport = segment.get("arrivalAirport", "")
    #                             arrival_time = segment.get("arrivalTime", "")
    #                             duration = segment.get("duration", 0)
    #                             seg_cabin = segment.get("cabin", "")
    #                             booking_class = segment.get("bookingClass", "")
    #                             aircraft_code = segment.get("aircraftCode", "")
    #                             fare_basis = segment.get("fareBasis", "")
    #                             seats = segment.get("seats", 0)
    #                             departure_terminal = segment.get("departureTerminal", "")
    #                             arrival_terminal = segment.get("arrivalTerminal", "")
    #
    #                             # 行李信息
    #                             baggage = segment.get("baggage", {})
    #                             free_baggage_piece = baggage.get("freeBaggagePiece", "")
    #                             free_baggage_weight = baggage.get("freeBaggageWeight", "")
    #
    #                             # 构建行程信息字典
    #                             segment_info = {
    #                                 "carrier": carrier,
    #                                 "flight_number": flight_number,
    #                                 "departure_airport": departure_airport,
    #                                 "departure_time": departure_time,
    #                                 "arrival_airport": arrival_airport,
    #                                 "arrival_time": arrival_time,
    #                                 "free_baggage_piece": free_baggage_piece,
    #                                 "free_baggage_weight": free_baggage_weight
    #                             }
    #                             itinerary_segments.append(segment_info)
    #
    #
    #                     # 将行程信息转换为JSON字符串
    #                     itinerary_json = json.dumps(itinerary_segments, ensure_ascii=False)
    #
    #                     # 构建allblue行李信息（多段行程用逗号分割）
    #                     allblue_baggage_list = []
    #                     for seg_info in itinerary_segments:
    #                         piece = seg_info.get("free_baggage_piece", "")
    #                         weight = seg_info.get("free_baggage_weight", "")
    #                         if piece != "" and weight != "":
    #                             allblue_baggage_list.append(f"{piece}件/{weight}KG")
    #                     allblue_baggage_str = ",".join(allblue_baggage_list) if allblue_baggage_list else ""
    #                     logger.info(f"        allblue行李信息: {allblue_baggage_str}")
    #
    #                     # 获取第一段行程的起飞时间
    #                     first_departure_time = ""
    #                     if itinerary_segments:
    #                         first_departure_time = itinerary_segments[0].get("departure_time", "")
    #
    #                     # 初始化官网匹配相关字段
    #                     is_matched = "否"
    #                     official_adult_price = ""
    #                     official_baggage = ""
    #
    #                     # 准备Excel数据行（待匹配）
    #                     excel_row = [
    #                         origin_code,
    #                         destination_code,
    #                         departure_date,
    #                         flight_type,
    #                         flight_display,
    #                         first_departure_time,
    #                         provider_name,
    #                         cabin,
    #                         currency,
    #                         validating_carrier,
    #                         fare_type,
    #                         adult_show_price,
    #                         allblue_baggage_str,
    #                         itinerary_json,
    #                         is_matched,
    #                         official_adult_price,
    #                         official_baggage,
    #                         itinerary_segments  # 临时存储用于匹配
    #                     ]
    #
    #                     all_allblue_rows.append(excel_row)
    #
    #         # 查询官网数据
    #         traveloka_ret_array = search_flight_data(origin_code, destination_code, departure_date)
    #
    #         # 如果获取到官网数据，进行匹配
    #         if traveloka_ret_array and all_allblue_rows:
    #             logger.info(f"  开始匹配官网数据...")
    #             official_flights = traveloka_ret_array
    #             logger.info(f"  官网返回的航班数量: {len(official_flights)}")
    #
    #             # 遍历每个allblue行数据进行匹配
    #             for row_idx, allblue_row in enumerate(all_allblue_rows):
    #                 itinerary_segments = allblue_row[-1]  # 最后一个是临时的行程段数据
    #
    #                 if not itinerary_segments:
    #                     continue
    #
    #                 # 获取allblue的第一个航段信息用于匹配
    #                 first_segment = itinerary_segments[0]
    #                 allblue_carrier = first_segment.get("carrier", "")
    #                 allblue_flight_number = first_segment.get("flight_number", "")
    #                 allblue_departure_time = first_segment.get("departure_time", "")
    #
    #                 # 在官网数据中查找匹配的航班
    #                 for official_flight in official_flights:
    #                     connecting_routes = official_flight.get("connectingFlightRoutes", [])
    #                     if not connecting_routes:
    #                         continue
    #
    #                     first_route = connecting_routes[0]
    #                     segments = first_route.get("segments", [])
    #                     if not segments:
    #                         continue
    #
    #                     first_official_segment = segments[0]
    #
    #                     # 提取官网航班号（格式可能是 "8B-680"，需要转换成 "8B680"）
    #                     official_flight_number_raw = first_official_segment.get("flightNumber", "")
    #                     official_flight_number = official_flight_number_raw.replace("-", "")
    #                     official_airline_code = first_official_segment.get("airlineCode", "")
    #
    #                     # 提取官网起飞时间（需要从departureDate和departureTime组合）
    #                     dep_date = first_official_segment.get("departureDate", {})
    #                     dep_time = first_official_segment.get("departureTime", {})
    #                     if dep_date and dep_time:
    #                         official_dep_year = str(dep_date.get("year", ""))
    #                         official_dep_month = str(dep_date.get("month", "")).zfill(2)
    #                         official_dep_day = str(dep_date.get("day", "")).zfill(2)
    #                         official_dep_hour = str(dep_time.get("hour", "")).zfill(2)
    #                         official_dep_minute = str(dep_time.get("minute", "")).zfill(2)
    #                         official_departure_time = f"{official_dep_year}{official_dep_month}{official_dep_day}{official_dep_hour}{official_dep_minute}"
    #                     else:
    #                         official_departure_time = ""
    #
    #                     # 匹配逻辑：航班号相同且起飞时间相同
    #                     flight_match = (allblue_carrier + allblue_flight_number) == (
    #                             official_airline_code + official_flight_number)
    #                     time_match = allblue_departure_time == official_departure_time
    #
    #                     if flight_match and time_match:
    #                         logger.info(
    #                             f"    ✓ 匹配成功! allblue: {allblue_carrier}{allblue_flight_number} {allblue_departure_time} == 官网: {official_airline_code}{official_flight_number} {official_departure_time}")
    #
    #                         # 更新匹配状态
    #                         allblue_row[14] = "是"  # is_matched
    #
    #                         # 获取官网成人价格
    #                         fare_info = official_flight.get("fare", {})
    #                         adult_fare = fare_info.get("adult", {})
    #                         currency_value = adult_fare.get("currencyValue", {})
    #                         official_price = currency_value.get("amount", "")
    #                         num_decimal = int(adult_fare.get("numOfDecimalPoint", "2"))
    #                         if official_price:
    #                             official_price_float = float(official_price) / (10 ** num_decimal)
    #                             allblue_row[15] = round(official_price_float, 2)  # official_adult_price
    #
    #                         # 获取官网行李信息
    #                         facilities = first_official_segment.get("facilities", {})
    #                         baggage_info = facilities.get("baggage", {})
    #                         baggage_weight = baggage_info.get("weight", "")
    #                         baggage_quantity = baggage_info.get("quantity", "")
    #                         baggage_unit = baggage_info.get("unitOfMeasure", "")
    #                         if baggage_weight and baggage_quantity:
    #                             allblue_row[
    #                                 16] = f"{baggage_quantity}件/{baggage_weight}{baggage_unit}"  # official_baggage
    #
    #                         break  # 找到匹配后退出循环
    #
    #                 # 移除临时的行程段数据
    #                 all_allblue_rows[row_idx] = allblue_row[:-1]
    #
    #         # 将所有匹配后的数据写入Excel
    #         for final_row in all_allblue_rows:
    #             try:
    #                 wb = load_workbook(output_file)
    #                 ws = wb.active
    #                 ws.append(final_row)
    #                 wb.save(output_file)
    #                 logger.info(
    #                     f"    已写入Excel: {final_row[0]}->{final_row[1]}, {final_row[6]}, 匹配: {final_row[14]}")
    #             except Exception as e:
    #                 logger.error(f"    写入Excel失败: {str(e)}")
    #     except Exception as e:
    #         logger.error(f"  查询失败: {str(e)}")
    #
    #     # 避免请求过快，适当延迟
    #     time.sleep(2)
