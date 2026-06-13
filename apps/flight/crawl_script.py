import asyncio
import os
import random
import time
import json
from collections import Counter
from typing import List

import requests
from dateutil.relativedelta import relativedelta

from apps.common.constants import BASE_DIR
from apps.common.functions import json_file_with_lock, json_del_str, read_json_file
from apps.common.xiecheng_wugan import TripWugan
from apps.entity.flightEntity import FlightEntity, SegmentEntity
from apps.utils.locks import flight_cticket_lock
from apps.utils.requests_sessions import get_proxy_session
from apps.utils.exceptions import GeneralError

import uuid
import hashlib
import string
from apps.utils.loggings import web_app_log as logger
import pandas as pd
from datetime import datetime
import aiohttp

###每个ticket跑多少个数据
chunk_size = 30
##需要使用的ctikcet数量,默认为1
cticket_path = f'{BASE_DIR}/resource/flight/cticket.json'
batch_threads = 5

city_code_file = f'{BASE_DIR}/resource/flight/国家对.xlsx'
##城市码对应的城市名以及国家码 key=city_code  value=城市名_国家码
city_code_country_map = {}
##机场码对应的城市    key=air_code  value=code_城市名_国家码
air_code_country_map = {}

##携程机票的信息配置
business_site = 'ibu_nonmemberlogin_online_pic'
version = "2.0.22"
app_id = '100032497'


def get_remarktoken():
    '''
    构造remarktoken
    :return:
    '''
    uid = str(uuid.uuid4())
    new_time = str(int(time.time() * 1000))
    encode_str = uid + new_time
    return hashlib.md5(encode_str.encode()).hexdigest()


def get_vid():
    '''
    随即生成vid
    '''
    date_now = str(int(time.time() * 1000))
    e = 12
    r = string.digits + string.ascii_uppercase + string.ascii_lowercase
    t = format(random.randint(0, 0xFFFF), '04x')  # Generates a 4-character hexadecimal string
    n = ''.join(random.choice(r) for _ in range(e - len(t)))
    return date_now + '.' + t + n


def init_session(dep_keywords, arr_keywords, depart_date):
    '''
    去初始化session的cookie
    '''
    logger.info('调用ip。。。{}'.format('init_session'))
    headers = {
        "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
        "accept-language": "zh-CN,zh;q=0.9",
        "cache-control": "no-cache",
        "pragma": "no-cache",
        "priority": "u=0, i",
        "sec-ch-ua": "\"Google Chrome\";v=\"131\", \"Chromium\";v=\"131\", \"Not_A Brand\";v=\"24\"",
        "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    }

    url = f"https://hk.trip.com/flights/showfarefirst?lowpricesource=lowPriceCalendar&triptype=OW&class=Y&quantity=1&childqty=0&babyqty=0&dcity={dep_keywords}&acity={arr_keywords}&ddate={depart_date}&locale=zh-HK&curr=HKD"
    for _ in range(1):
        session = get_proxy_session()
        session.headers['User-Agent'] = headers['user-agent']
        try:
            session.get(url, headers=headers, verify=False)
            time.sleep(1)
            session.cookies.set("UBT_VID", get_vid())
            return session
        except Exception as e:
            logger.error(f"使用代理ip失败！！：{str(e)}")
            continue
    else:
        raise GeneralError('初始化session失败')


def update_to_white(session, token, rid, dep_city, arr_city, dep_adte):
    '''
    更新滑块到白名单
    '''
    url = "https://hk.trip.com/flightapi/updateToWhite"
    headers = {
        "Host": "hk.trip.com",
        "sec-ch-ua-platform": "\"macOS\"",
        "x-requested-with": "XMLHttpRequest",
        "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "sec-ch-ua": "\"Google Chrome\";v=\"131\", \"Chromium\";v=\"131\", \"Not_A Brand\";v=\"24\"",
        "content-type": "application/json",
        "referer": f"https://hk.trip.com/flights/showfarefirst?lowpricesource=lowPriceCalendar&triptype=OW&class=Y&quantity=1&childqty=0&babyqty=0&dcity={dep_city.lower()}&acity={arr_city.lower()}&ddate={dep_adte}&dcityName=Palm%20Springs&acityName=Vancouver&locale=zh-HK&curr=HKD",
        "accept-language": "zh-CN,zh;q=0.9",
    }
    data = {
        "rid": rid,
        "token": token,
        "checkState": "success",
        "version": "1.0.9",
        "sourceApi": "flightListSearch",
        "Head": {
            "ExtendFields": {
                "flightRegion": "I"
            }
        }
    }
    data = json.dumps(data, separators=(',', ':'))
    response = session.post(url, headers=headers, data=data)
    if 'true' in response.text:
        logger.info('更新滑块白名单成功...')
    else:
        logger.error('更新白名单失败...{}'.format(response.text))


def test_xc_data(proxies, cticket, departure_date, dep_city_name, dep_airport_code, arr_city_name, arr_airport_code):
    logger.info(
        f"开始校验cticket：{cticket}是否可用！！")
    url = "https://flights.ctrip.com/international/search/api/search/batchSearch"

    transactionID = "e39dbbeca0c64e8fb0242d133cda2241"
    sign_str = transactionID + dep_airport_code + arr_airport_code + departure_date
    # 创建 MD5 对象
    md5_hash = hashlib.md5()
    # 更新哈希对象（必须编码为 bytes）
    md5_hash.update(sign_str.encode('utf-8'))
    sign = md5_hash.hexdigest()

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36",
        "content-type": "application/json;charset=UTF-8",
        "origin": 'https://flights.ctrip.com',
        "referer": "https://flights.ctrip.com",
        "Accept": "application/json",
        "transactionID": transactionID,
        "scope": "i",
        "sign": sign,
        "Cookie": f"cticket={cticket};"
    }

    ##测试发现Rms-Token与Cookie不变。  只需要修改transactionID,sign,cookie这三个参数加json_data的修改就行
    json_data = {"flightWayEnum": "OW", "arrivalProvinceId": 25,
                 "extGlobalSwitches": {"useAllRecommendSwitch": True, "unfoldPriceListSwitch": True},
                 "arrivalCountryName": "中国", "infantCount": 0, "cabin": "Y_S", "cabinEnum": "Y_S",
                 "departCountryName": "韩国", "flightSegments": [
            {"departureDate": departure_date, "arrivalProvinceId": 25, "arrivalCountryName": "中国",
             "arrivalCountryCode": "CN", "departureCityName": dep_city_name, "departureCityCode": dep_airport_code,
             "departureCountryName": "韩国", "departureCountryCode": "KR", "arrivalCityName": arr_city_name,
             "arrivalCityCode": arr_airport_code, "departureCityTimeZone": 540, "arrivalCountryId": 1,
             "timeZone": 540,
             "departureCityId": 274, "departureCountryId": 42, "arrivalCityTimeZone": 480, "departureProvinceId": 0,
             "arrivalCityId": 35}], "childCount": 0, "segmentNo": 1, "scope": "i", "adultCount": 1,
                 "extensionAttributes": {"LoggingSampling": False, "isFlightIntlNewUser": False},
                 "transactionID": transactionID, "directFlight": False, "departureCityId": 274,
                 "isMultiplePassengerType": 0, "noRecommend": False, "army": "", "flightWay": "S",
                 "arrivalCityId": 35, "departProvinceId": 0}

    json_str = json.dumps(json_data, ensure_ascii=False)
    response = requests.post(url, headers=headers, data=json_str, verify=False, proxies=proxies).json()
    needUserLogin = response.get('data', {}).get('needUserLogin', True)
    logger.info(f"needUserLogin={needUserLogin}")
    return needUserLogin


##获取携程数据
async def get_xc_data(chunk_id, proxy, cticket, departure_date, dep_city_name, dep_city_code, arr_city_name,
                      arr_city_code,
                      semaphore, is_china=None):
    # logger.info(
    #     f"出发城市：{dep_city_name},到达城市：{arr_city_name},出发日期：{departure_date}开始查询中转信息！！！！！")
    url = "https://flights.ctrip.com/international/search/api/search/batchSearch"

    transactionID = "e39dbbeca0c64e8fb0242d133cda2241"
    sign_str = transactionID + dep_city_code + arr_city_code + departure_date
    # 创建 MD5 对象
    md5_hash = hashlib.md5()
    # 更新哈希对象（必须编码为 bytes）
    md5_hash.update(sign_str.encode('utf-8'))
    sign = md5_hash.hexdigest()

    if is_china is not None and is_china == True:
        scope = "d"
    else:
        scope = "i"

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36",
        "content-type": "application/json;charset=UTF-8",
        "origin": 'https://flights.ctrip.com',
        "referer": "https://flights.ctrip.com",
        "Accept": "application/json",
        "transactionID": transactionID,
        "scope": scope,
        "sign": sign,
        "Cookie": f"cticket={cticket};"
    }

    ##测试发现Rms-Token与Cookie不变。  只需要修改transactionID,sign,cookie这三个参数加json_data的修改就行
    json_data = {"flightWayEnum": "OW",
                 "extGlobalSwitches": {"useAllRecommendSwitch": True, "unfoldPriceListSwitch": True},
                 "infantCount": 0, "cabin": "Y_S", "cabinEnum": "Y_S",
                 "flightSegments": [
                     {"departureDate": departure_date, "arrivalProvinceId": 25, "arrivalCountryName": "中国",
                      "arrivalCountryCode": "CN", "departureCityName": dep_city_name,
                      "departureCityCode": dep_city_code,
                      "departureCountryName": "韩国", "departureCountryCode": "KR", "arrivalCityName": arr_city_name,
                      "arrivalCityCode": arr_city_code, "departureCityTimeZone": 540, "arrivalCountryId": 1,
                      "timeZone": 540,
                      "departureCityId": 274, "departureCountryId": 42, "arrivalCityTimeZone": 480,
                      "departureProvinceId": 0,
                      "arrivalCityId": 35}], "childCount": 0, "segmentNo": 1, "scope": scope, "adultCount": 1,
                 "extensionAttributes": {"LoggingSampling": False, "isFlightIntlNewUser": False},
                 "transactionID": transactionID, "directFlight": False,
                 "isMultiplePassengerType": 0, "noRecommend": False, "flightWay": "S"}

    json_str = json.dumps(json_data, ensure_ascii=False)

    try:
        # 使用信号量控制并发
        async with semaphore:
            async with aiohttp.ClientSession() as client_session:
                async with client_session.post(url, headers=headers, data=json_str, ssl=False, proxy=proxy) as response:
                    if response.status != 200:
                        logger(f"cticket={cticket}请求失败，状态码: {response.status}")
                        return []
                    ##判断返回值
                    content_type = response.headers.get('Content-Type', '').lower()
                    text = await response.text()

                    if 'application/json' in content_type:
                        ret_json = await response.json()  # 标准 JSON 解析
                    elif text.strip().startswith(('{', '[')):
                        ret_json = json.loads(text)  # 强制解析

                    # 请求后再停顿 1.5 秒（可选）
                    await asyncio.sleep(1.5)
                    needUserLogin = ret_json.get("data", {}).get("needUserLogin", True)
                    if needUserLogin:
                        logger.error(f"[Chunk-{chunk_id}]，cticket：{cticket}已失效需要重新获取一个新的再来重试！！！！")
                        return None
                    flight_list = ret_json.get("data", {}).get("flightItineraryList", [])
                    if flight_list:
                        logger.info(
                            f"[Chunk-{chunk_id}]出发地城市编码：{dep_city_name}，目的地城市编码：{arr_city_name},总共获取到的航线数据量：{len(flight_list)}")
                        flight_entity_list = []
                        for i, item in enumerate(flight_list):
                            itineraryId = item["itineraryId"]
                            flight_numbers = ",".join([s.split('_')[0] for s in itineraryId.split(',')])
                            flightSegments = item["flightSegments"]
                            for flightData in flightSegments:
                                airlineName = flightData["airlineName"]
                                transferCount = flightData["transferCount"]
                                duration = int(flightData["duration"])
                                flightList = flightData["flightList"]

                                minPriceModel = item["priceList"][0]
                                luggageVisaKey_str = minPriceModel.get("luggageVisaKey", None)
                                if luggageVisaKey_str is None:
                                    minPrice = minPriceModel.get("sortPrice")
                                    currency = "RMB"
                                else:
                                    luggageVisaKey_json = json.loads(minPriceModel["luggageVisaKey"])
                                    minPrice = luggageVisaKey_json["criteria"]["TotalPrice"]
                                    currency = luggageVisaKey_json["criteria"]["Currency"]

                                flightEntity = FlightEntity(flight_numbers, airlineName, transferCount, duration,
                                                            minPrice, currency)

                                for index, segment in enumerate(flightList):
                                    if index != len(flightList) - 1:
                                        arrivalCityName = segment["arrivalCityName"]
                                        arrivalAirportCode = segment["arrivalAirportCode"]
                                        arrivalAirportName = segment["arrivalAirportName"]
                                        transferDuration = segment["transferDuration"]
                                        if transferDuration != None and transferDuration != "":
                                            hour1 = int(transferDuration / 60)
                                            minute1 = int(transferDuration % 60)

                                        segmentEntity = SegmentEntity(arrivalCityName, arrivalAirportName,
                                                                      arrivalAirportCode,
                                                                      hour1, minute1)
                                        flightEntity.add_segment(segmentEntity)
                                flight_entity_list.append(flightEntity)

                        ret_flight_list = print_flights_sorted_by_price(flight_entity_list)
                        return ret_flight_list
                    else:
                        list = []
                        flight = FlightEntity("未获取到航班信息", "", 0, 0, 0, "")
                        segmentEntity = SegmentEntity("", "",
                                                      "",
                                                      0, 0)
                        flight.add_segment(segmentEntity)
                        list.append(flight)
                        return list
    except Exception as e:
        logger.exception(
            f"[Chunk-{chunk_id}]出发地城市编码：{dep_city_name}，目的地城市编码：{arr_city_name},获取信息异常。。{str(e)}")
        list = []
        flight = FlightEntity("未获取到航班信息", "", 0, 0, 0, "")
        segmentEntity = SegmentEntity("", "",
                                      "",
                                      0, 0)
        flight.add_segment(segmentEntity)
        list.append(flight)
        return list


def normalize(values: List[float]) -> List[float]:
    """归一化数据到 [0, 1] 范围（越小越好），处理全相同值的情况"""
    min_val = min(values)
    max_val = max(values)

    if max_val == min_val:
        # 所有值相同，返回 0 或 1，或者原列表
        return [0.0 for _ in values]  # 默认返回 0
        # 或者 return [1.0 for _ in values]
        # 或者 return values.copy()  # 如果不需要归一化

    return [(x - min_val) / (max_val - min_val) for x in values]


def print_flights_sorted_by_price(flights: List[FlightEntity]):
    """按价格排序并打印航班列表"""
    # 1. 统计所有航段出现次数
    segment_counter = Counter()
    for flight in flights:
        for segment in flight.get_segments():
            segment_key = f"{segment.arrivalCityName}({segment.arrivalAirportCode})_{segment.arrivalAirportName}"
            segment_counter[segment_key] += 1

    top_city_array = []
    # 2. 打印航段统计信息（按出现次数降序）
    # print("航班中转点航段出现次数统计:")
    for segment, count in segment_counter.most_common()[:3]:  # 自动按次数降序
        # print(f"  {segment}---{count}次")
        top_city_array.append(segment.split("_")[0])
    # print()

    # 打印表头
    # print("按价格排序的航班列表:")
    # print(f"{'航班ID':<50}{'航空公司':<10}{'转机次数':<10}{'价格':<10}{'耗时':<10}{'中转点信息'}")
    # print("-" * 120)

    # 按minPrice升序排序
    sorted_minPrice_flights = sorted(flights, key=lambda x: x.minPrice)
    ##直达航线
    zhi_da_flight: FlightEntity = None

    for flight in sorted_minPrice_flights:
        # 获取航段信息
        segments_info = ", ".join(
            f"{seg.arrivalCityName}({seg.arrivalAirportCode})"
            for seg in flight.get_segments()
        )
        if zhi_da_flight is None and flight.transferCount == 0:
            zhi_da_flight = flight

        # print(
        #     f"{flight.flightNumbers[:44] + '...' if len(flight.flightNumbers) > 44 else flight.flightNumbers:<50}"
        #     f"{flight.airlineName:<10}"
        #     f"{flight.transferCount:<10}"
        #     f"{int(flight.minPrice)}{flight.currency:<10}"
        #     f"{int(flight.duration)}分钟{'':<5}"
        #     f"{segments_info}"
        # )

    ###按价格60% 耗时40%的权重重新排序
    # 提取价格和耗时
    prices = [flight.minPrice for flight in flights]
    durations = [flight.duration for flight in flights]
    # 归一化（注意：值越小越好）
    if len(prices) == 1:
        norm_prices = 0
        norm_durations = 0
        flights[0].set_weighted_score(1)
    else:
        norm_prices = normalize(prices)
        norm_durations = normalize(durations)
        # 计算加权得分（价格权重60%，耗时权重40%）
        for i, flight in enumerate(flights):
            weighted_score = 0.6 * norm_prices[i] + 0.4 * norm_durations[i]
            flight.set_weighted_score(weighted_score)

    # 按加权得分升序排序的前5条数据
    ret_sorted_flights = sorted(flights, key=lambda x: x.get_weighted_score())[:5]

    ##注释
    # print(f"{'航班ID':<50}{'航空公司':<10}{'转机次数':<10}{'价格':<10}{'耗时':<10}{'加权得分':<10}{'中转点信息'}")
    # print("-" * 120)
    # for flight in ret_sorted_flights:
    #     segments_info = ", ".join(
    #         f"{seg.arrivalCityName}({seg.arrivalAirportCode})"
    #         for seg in flight.get_segments()
    #     )
    # print(
    #     f"{flight.flightNumbers[:44] + '...' if len(flight.flightNumbers) > 44 else flight.flightNumbers:<50}"
    #     f"{flight.airlineName:<10}"
    #     f"{flight.transferCount:<10}"
    #     f"{flight.minPrice}{flight.currency:<5}"
    #     f"{flight.duration}分钟{'':<5}"
    #     f"{flight.get_weighted_score():.4f}{'':<5}"
    #     f"{segments_info}"
    # )
    if zhi_da_flight is not None:
        # 检查直达航班的航班号是否已存在于结果列表中
        flight_numbers_exist = any(zhi_da_flight.flightNumbers == flight.flightNumbers for flight in ret_sorted_flights)
        if not flight_numbers_exist:
            logger.info(f"直达航线：{zhi_da_flight.flightNumbers}")
            ret_sorted_flights.append(zhi_da_flight)

    if ret_sorted_flights is not None and len(ret_sorted_flights) > 1:
        ret_sorted_flights[0].set_top_city(str(top_city_array))

    return ret_sorted_flights


def ts_to_yyyy_mm_dd_s(ts=None):
    if not ts:
        ts = time.time()
    ts += 28800
    ts_tuple = time.gmtime(ts)
    return time.strftime('%Y-%m-%d %H:%M:%S', ts_tuple)


def create_and_del_cticket(file_path):
    # 读取Excel文件
    df = pd.read_excel(file_path)
    # 获取总行数
    total_rows = len(df)
    # 排除表头（如果需统计数据行）
    # 检查必要的列是否存在
    if '订单航线_三字码' not in df.columns:
        raise ValueError("Excel文件中缺少'订单航线_三字码列")

    cticket_list_json = json_file_with_lock(cticket_path, flight_cticket_lock)
    total_cticket_num = len(cticket_list_json)

    ## 一个Token只能跑30条记录,算出需要的ticket数量
    use_cticket_num = int(total_rows / chunk_size)
    if total_rows % chunk_size != 0:
        use_cticket_num += 1

    ##需要使用的token数为线程并发数
    use_cticket_num = batch_threads
    logger.info(
        f"Excel文件数据行数（不含表头）: {total_rows}，总cticket数量：{total_cticket_num}，需要使用：{use_cticket_num}个cticket。开始校验cticket是否可用")

    ##python获取当前日期+3天的2025-05-30 这种格式数据
    future_date = datetime.now() + relativedelta(days=3)
    formatted_date = future_date.strftime('%Y-%m-%d')

    sanzi_index = df.columns.get_loc('订单航线_三字码')  # 检查是否返回有效整数
    first_data_row = df.iloc[0]  # 获取 Series
    route_code = first_data_row.iloc[sanzi_index]  # 用 i
    # route_code = first_data_row["订单航线_三字码"][1]
    # route_name = first_data_row["订单航线"][1]

    logger.info(f"订单航线_三字码：{route_code}")
    if route_code == '':
        logger.info("获取订单航线_三字码失败！！")
        return

    # dep_city_name, arr_city_name = route_name.split('-')
    dep_airport_code, arr_airport_code = route_code.split('-')
    del_cticket_list = []
    need_use_number = 0
    ## 循环获取cticket文件中的数据，测试校验
    for cticket_json in cticket_list_json:
        # if need_use_number > use_cticket_num:
        #     logger.info(
        #         f"可用的cticket数量：{need_use_number}，大于本次需要的使用数量：{use_cticket_num}.不需要再去校验多余的Token")
        #     break
        cticket = cticket_json["value"]
        needUserLogin = test_xc_data(None, cticket, formatted_date, "阿比让", dep_airport_code,
                                     "内罗毕",
                                     arr_airport_code)
        if needUserLogin:
            logger.error(f"cticket={cticket}失效了，需要删除已失效的数据")
            del_cticket_list.append(cticket)
        else:
            need_use_number += 1
            logger.info(f"cticket={cticket}可用!!!")

    if len(del_cticket_list) > 0:
        logger.info(f"删除已失效的cticket数据：{del_cticket_list}")
        json_del_str(cticket_path, flight_cticket_lock, 'value', del_cticket_list)

    else:
        logger.info(f"所有cticket都有效，不需要删除！！")

    ##删除之后重新获取文件数量。然后补差额
    cticket_list_json = json_file_with_lock(cticket_path, flight_cticket_lock)
    total_cticket_num = len(cticket_list_json)
    add_num = use_cticket_num - total_cticket_num
    if add_num > 0:
        add_num_success = 0
        logger.info(f"需要补充cticket数量：{add_num}")
        for i in range(add_num * 3):
            ticket_info = TripWugan(app_id, business_site, version).get_ticket_v2()
            if ticket_info is not None:
                ## 将cticket存入到
                ticket = ticket_info.get("ticket")
                expire_time_str = ticket_info.get("expire_time")
                content_dict = {"craete_time": ts_to_yyyy_mm_dd_s(), "value": ticket, "expireTime": expire_time_str}
                json_file_with_lock(cticket_path, flight_cticket_lock, content_dict)
                add_num_success += 1

            if add_num_success > add_num:
                logger.info("需要新增的cticket数量已完成！！！！")
                break
            time.sleep(1)


async def process_excel_file(file_path):
    try:
        semaphore = asyncio.Semaphore(batch_threads)  # 限制最大并发数为5

        '''
        读取航线匹配的城市码，数据存入到内存
        '''
        # 读取Excel文件
        city_code_df = pd.read_excel(city_code_file)
        logger.info("开始加载国家对.xlsx文件，将机场码作为key，国家码作为值存入Map中")
        # 遍历DataFrame的每一行
        for index, row in city_code_df.iterrows():
            city_code = row['城市码']  # 城市码列
            city_name = row['a.cityname_zh城市名']  # 城市名列
            country_code = row['国家二字码']  # 国家二字码列
            air_code = row['机场码']  # 城市码列

            # 检查城市码是否为空
            if pd.notna(city_code):
                # 将城市名和国家码组合作为值
                value = f"{city_name}_{country_code}"
                city_code_country_map[city_code] = value

            # 检查机场码是否为空
            if pd.notna(air_code):
                value = f"{city_code}_{city_name}_{country_code}"
                air_code_country_map[air_code] = value

        logger.info(
            f"加载国家对.xlsx文件成功！！城市Map数量：{len(city_code_country_map)},机场Map数量：{len(air_code_country_map)}")

        ##python获取当前日期+3天的2025-05-30 这种格式数据
        future_date = datetime.now() + relativedelta(days=3)
        formatted_date = future_date.strftime('%Y-%m-%d')
        # 读取Excel文件
        df = pd.read_excel(file_path)
        # 检查必要的列是否存在
        if '订单航线_三字码' not in df.columns:
            raise ValueError("Excel文件中缺少'订单航线_三字码")

        # 添加新列
        new_columns = ['航班号集合', '起飞时间', '航司名称', '中转次数', '含税价', '飞行时长', '中转机场码', '权重值',
                       '中转点排名']
        for col in new_columns:
            if col not in df.columns:
                df[col] = ''

        # 获取列索引
        sanzi_index = df.columns.get_loc('订单航线_三字码')
        # order_route_index = df.columns.get_loc('订单航线')

        # 计算总批次数
        batch_size = 150
        total_rows = len(df)
        total_batches = (total_rows + batch_size - 1) // batch_size

        logger.info(
            f"总记录数: {total_rows}, 每批处理: {batch_size}条, 总批次数: {total_batches}")
        # 存储所有批次的结果文件路径
        batch_files = []

        create_and_del_cticket(file_path)

        # 按批次处理数据
        for batch_index in range(total_batches):
            start_idx = batch_index * batch_size
            end_idx = min((batch_index + 1) * batch_size, total_rows)

            logger.info(
                f"开始处理第 {batch_index + 1}/{total_batches} 批数据 (记录 {start_idx + 1} 到 {end_idx})。每个cticket处理：{chunk_size}条请求。最大并发数：{batch_threads}")

            # 获取当前批次的数据
            current_batch = df.iloc[start_idx:end_idx]

            # 计算当前批次需要的cticket数量
            use_cticket_num = (len(current_batch) + chunk_size - 1) // chunk_size

            # 获取cticket列表
            cticket_list_json = read_json_file(cticket_path, batch_index, batch_threads)
            logger.info(f"获取cticket列表成功，当前cticket_list_json：{cticket_list_json}")
            total_cticket = len(cticket_list_json)

            if total_cticket < use_cticket_num:
                logger.error(f"cticket数量不足，当前数量：{total_cticket}，需要：{use_cticket_num}个cticket")
                continue

            # 将当前批次数据分成更小的chunks，确保每个线程处理相同数量的数据
            chunks = []
            chunk_size_per_thread = (len(current_batch) + batch_threads - 1) // batch_threads

            for i in range(batch_threads):
                start = i * chunk_size_per_thread
                end = min((i + 1) * chunk_size_per_thread, len(current_batch))
                if start < len(current_batch):
                    chunks.append(current_batch.iloc[start:end])

            # 创建异步任务
            tasks = []
            for i, chunk in enumerate(chunks):
                if i < len(cticket_list_json):
                    cticket = cticket_list_json[i]["value"]
                    logger.info(
                        f"创建第 {i + 1}/{len(chunks)} 个线程，处理数据量：{len(chunk)}，使用cticket: {cticket[:8]}...")
                    # proxy = get_local_proxy_ip()["http"]
                    proxy = None
                    task = process_chunk(proxy, formatted_date, cticket, chunk, sanzi_index, semaphore)
                    tasks.append(task)

            # 并发执行当前批次的所有任务
            logger.info(f"开始执行第 {batch_index + 1} 批次的 {len(tasks)} 个任务...")
            start_time = time.time()
            results = await asyncio.gather(*tasks)
            end_time = time.time()
            logger.info(f"第 {batch_index + 1} 批次任务执行完成，耗时: {end_time - start_time:.2f}秒")

            # 处理当前批次的结果
            expanded_rows = []
            for i, result in enumerate(results):
                if result:
                    logger.info(f"任务 {i + 1} 返回了 {len(result)} 条记录")
                    expanded_rows.extend(result)
                else:
                    logger.warning(f"任务 {i + 1} 没有返回任何记录")

            # 保存当前批次的结果
            if expanded_rows:
                expanded_df = pd.DataFrame(expanded_rows)
                batch_file = f"{os.path.splitext(file_path)[0]}_batch_{batch_index + 1}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
                expanded_df.to_excel(batch_file, index=False)
                batch_files.append(batch_file)
                logger.info(f"第 {batch_index + 1} 批次处理完成，已保存至: {batch_file}")

            # 如果不是最后一批，等待1分钟
            if batch_index < total_batches - 1:
                logger.info("等待60秒后处理下一批数据...")
                await asyncio.sleep(60)

                # 合并所有批次文件
        if batch_files:
            logger.info("开始合并所有批次文件...")
            all_data = []
            for file in batch_files:
                try:
                    df = pd.read_excel(file)
                    all_data.append(df)
                except Exception as e:
                    logger.error(f"读取文件 {file} 时出错: {str(e)}")
                    continue

            if all_data:
                # 合并所有数据
                merged_df = pd.concat(all_data, ignore_index=True)
                # 保存合并后的文件
                final_file = f"{os.path.splitext(file_path)[0]}_merged_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
                merged_df.to_excel(final_file, index=False)
                logger.info(f"所有批次文件已合并，保存至: {final_file}")

                # 删除临时批次文件
                for file in batch_files:
                    try:
                        os.remove(file)
                        logger.info(f"已删除临时文件: {file}")
                    except Exception as e:
                        logger.error(f"删除文件 {file} 时出错: {str(e)}")
        logger.info("所有批次数据处理完成")
        return True

    except Exception as e:
        logger.exception(f"处理文件时出错")


def get_contify_code(code):
    ##校验3字码是不是国内的城市，如果是国内。scope设置为d.否则设置为i
    is_china = False
    ##判断城市代码是否在map中
    countryInfo = city_code_country_map[code]
    if countryInfo is not None:
        city_name = countryInfo.split("_")[0]
        dep_country_code = countryInfo.split("_")[1]
        if is_china == False and dep_country_code == "CN":
            is_china = True
    else:
        logger.info("")
        ##城市代码中不存在，择取机场代码中查找
        countryInfo = air_code_country_map[code]
        if countryInfo is not None:
            dep_city_name = countryInfo.split("_")[0]
            dep_country_code = countryInfo.split("_")[1]
            if is_china == False and dep_country_code == "CN":
                is_china = True

    return city_name, is_china


async def process_chunk(proxy, formatted_date, cticket, chunk_data, sanzi_index, semaphore):
    chunk_id = id(chunk_data)  # 为每个chunk生成唯一标识
    # logger.info(f"[Chunk-{chunk_id}] 开始处理数据块，使用cticket: {cticket}")
    start_time = time.time()
    results = []

    for index, row in chunk_data.iterrows():
        route_code = row[sanzi_index]
        try:
            # route_name = row[order_route_index]
            if route_code:
                # dep_city_name, arr_city_name = route_name.split('-')
                dep_city_code, arr_city_code = route_code.split('-')
                dep_city_name = ""
                arr_city_name = ""

                dep_code_value = city_code_country_map.get(dep_city_code)
                if dep_code_value is None:
                    logger.error(
                        f"出发地城市代码:{dep_city_code}，找不到对应国家码记录，使用{dep_city_code}作为机场码去查找！！！")
                    dep_air_code_value = air_code_country_map.get(dep_city_code)
                    if dep_air_code_value is not None:
                        ##机场码
                        dep_air_code = dep_city_code
                        ##城市码
                        dep_city_code = dep_air_code_value.split("_")[0]
                        dep_city_name = dep_air_code_value.split("_")[1]
                        dep_country_code = dep_air_code_value.split("_")[2]
                        route_code = f"{dep_city_code}_{arr_city_code}"
                        logger.info(
                            f"出发地机场码代码:{dep_air_code}，找到了对应的城市码：{dep_city_code}记录。修改 route_code={route_code}字段！！")
                    else:
                        logger.error(f"出发地机场码代码:{dep_city_code}，找不到对应的城市码记录！！")
                else:
                    dep_city_name = dep_code_value.split("_")[0]
                    dep_country_code = dep_code_value.split("_")[1]

                arr_code_value = city_code_country_map.get(arr_city_code)
                if arr_code_value is None:
                    logger.error(
                        f"目的地城市代码:{arr_city_code}，找不到对应国家码记录，使用{arr_city_code}作为机场码去查找！！！")
                    arr_air_code_value = air_code_country_map.get(arr_city_code)
                    if arr_air_code_value is not None:
                        ##机场码
                        arr_air_code = arr_city_code
                        ##城市码
                        arr_city_code = arr_air_code_value.split("_")[0]

                        arr_city_name = arr_air_code_value.split("_")[1]
                        arr_country_code = arr_air_code_value.split("_")[2]
                        logger.info(
                            f"目的地机场代码:{arr_air_code}，找到了对应的城市码：{arr_city_code}记录。修改 route_code字段！！")
                        dep_city_code = route_code.split('-')[0]
                        route_code = f"{dep_city_code}_{arr_city_code}"
                    else:
                        logger.error(f"目的地机场码代码:{dep_city_code}，找不到对应的城市码记录！！")
                else:
                    arr_city_name = arr_code_value.split("_")[0]
                    arr_country_code = arr_code_value.split("_")[1]

                is_china = False
                ##出发地以及目的地都在国内
                if dep_country_code == "CN" and arr_country_code == "CN":
                    is_china = True
                logger.info(
                    f"[Chunk-{chunk_id}] 正在处理第 {index + 1}/{len(chunk_data)} 条记录: {route_code}，出发地城市名称：{dep_city_name}，目的地城市名称：{arr_city_name},是否国内航线：{is_china}。使用cticket: {cticket}")

                # # 使用异步方式调用API
                ret_flight_list = await get_xc_data(chunk_id, proxy, cticket, formatted_date,
                                                    dep_city_name, dep_city_code,
                                                    arr_city_name, arr_city_code, semaphore, is_china)

                if ret_flight_list is None:
                    logger.warning(
                        f"[Chunk-{chunk_id}] 第 {index + 1}/{len(chunk_data)} 条记录: {route_code} 查询cticket失效需要重新获取cticket")
                    new_cticket = ""
                    for i in range(3):
                        ticket_info = TripWugan(app_id, business_site, version).get_ticket_v2()
                        if ticket_info is not None:
                            ## 将cticket存入到
                            new_cticket = ticket_info.get("ticket")
                            expire_time_str = ticket_info.get("expire_time")
                            content_dict = {"craete_time": ts_to_yyyy_mm_dd_s(), "value": new_cticket,
                                            "expireTime": expire_time_str}
                            logger.info(
                                f"cticket获取成功: 三字码={sanzi_index},.cticket={new_cticket}")
                            json_file_with_lock(cticket_path, flight_cticket_lock, content_dict)
                            break
                        time.sleep(5)

                    if new_cticket != "" and new_cticket is not None:
                        cticket = new_cticket
                        ###重新再试一次
                        ret_flight_list = await get_xc_data(chunk_id, proxy, cticket, formatted_date,
                                                            dep_city_name, dep_city_code,
                                                            arr_city_name, arr_city_code, semaphore, is_china)

                if ret_flight_list:
                    # logger.info(
                    #     f"[Chunk-{chunk_id}] 成功获取到{route_code}的航班信息，总共 {len(ret_flight_list)} 条航班信息")
                    for i, flight in enumerate(ret_flight_list[:6]):  # 最多取6条记录
                        if i == 0:
                            new_row = row.copy()
                        else:
                            new_row = row.copy()
                            new_row[:] = ""

                        new_row['航班号集合'] = flight.flightNumbers
                        new_row['起飞时间'] = formatted_date
                        new_row['航司名称'] = flight.airlineName
                        new_row['中转次数'] = flight.transferCount
                        new_row['含税价'] = f"{flight.minPrice} {flight.currency}"
                        new_row['飞行时长'] = flight.duration
                        new_row['中转机场码'] = ", ".join(
                            f"{seg.arrivalCityName}({seg.arrivalAirportCode})"
                            for seg in flight.get_segments())
                        new_row['权重值'] = f"{flight.get_weighted_score():.4f}"
                        if flight.get_top_city() is not None:
                            new_row["中转点排名"] = {flight.get_top_city()}
                        results.append(new_row)
                else:
                    logger.warning(f"[Chunk-{chunk_id}] 未获取到航班信息: {route_code}")
        except Exception as e:
            logger.exception(f"[Chunk-{chunk_id}] 获取{route_code}航班信息出现异常: {str(e)}")

    end_time = time.time()
    duration = end_time - start_time
    logger.info(
        f"[Chunk-{chunk_id}],cticket={cticket}数据块处理完成，耗时: {duration:.2f}秒，处理了 {len(results)} 条记录。")
    return results

# async def asyn_execute_method(session, formatted_date, cticket, chunk_data, sanzi_index, order_route_index):
#     logger.info(f"票证 {cticket} 开始处理 {len(chunk_data)} 条记录")
#     for index, row in chunk_data.iterrows():
#         logger.info(f"线程 {cticket} 正在处理第 {index + 1}/{len(chunk_data)} 条记录: {row[0]}")
#         # 获取当前行的关键信息
#         route_code = row[sanzi_index]
#         route_name = row[order_route_index]
#         logger.info(f"正在处理： {route_code} {route_name}")
#         # 添加5行新记录
#         if route_code != '':
#             dep_city_name, arr_city_name = route_name.split('-')
#             dep_airport_code, arr_airport_code = route_code.split('-')
#             logger.info(f"正在查询： {dep_city_name}---{arr_city_name} 日期：{formatted_date}的航班信息...")
#             ret_flight_list = []
#             # try:
#             #     ret_flight_list = get_xc_data(session, cticket, formatted_date, dep_city_name, dep_airport_code,
#             #                                   arr_city_name, arr_airport_code)
#             # except Exception as e:
#             #     logger.error(
#             #         f"查询失败： {dep_city_name}---{arr_city_name} 日期：{formatted_date}的航班信息... {str(e)}")
#             # for i in range(0, 6):  # 1到5
#             #     new_row = row.copy()
#             #     if ret_flight_list is not None and i < len(ret_flight_list):
#             #         ret_flight = ret_flight_list[i]
#             #         # 设置新增列的值（示例值，根据实际需求修改）
#             #         new_row['航班号集合'] = ret_flight.flightNumbers
#             #         new_row['起飞时间'] = formatted_date
#             #         new_row['航司名称'] = ret_flight.airlineName
#             #         new_row['中转次数'] = ret_flight.transferCount
#             #         new_row['含税价'] = str(ret_flight.minPrice) + " " + ret_flight.currency
#             #         new_row['飞行时长'] = ret_flight.duration
#             #         new_row['中转机场码'] = ", ".join(
#             #             f"{seg.arrivalCityName}({seg.arrivalAirportCode})" for seg in ret_flight.get_segments())
#             #         new_row['权重值'] = format(ret_flight.get_weighted_score(), '.4f')
#
#             # # 其他列设为空（保留原始行中的值）
#             # for col in df.columns:
#             #     if col not in new_columns:
#             #         new_row[col] = np.nan
#             #
#             # expanded_rows.append(new_row)
#     logger.info(f"线程 {cticket} 完成所有记录处理")

# 遍历原始数据
# for i, (_, row) in enumerate(chunk_data):
#
# use_index = i % total_cticket_num
#
# logger.info(f"使用的cticket的索引下标:{use_index}, cticket:{cticket}！！！")
# # 添加原始行
# expanded_rows.append(row.copy())
