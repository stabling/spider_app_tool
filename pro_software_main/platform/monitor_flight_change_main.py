import re
import time
from datetime import datetime

import requests
import urllib3
from apps.common.constants import BASE_DIR
from apps.common.functions import json_file_with_lock, update_json_file_with_lock
from apps.dao.yuetu_account_dao import get_accounts_by_condition, updateTokenById
from apps.utils.locks import flight_change_sync_order_lock
from apps.utils.loggings import monitor_flight_change_log as logger
from apps.platform.third.eight_thousand_yi_script import monitor_flight_change as et_monitor_flight_change, \
    login as eight_thousand_yi_login, get_flight_change_detail
from apps.platform.third.atlas_script import monitor_flight_change as atlas_monitor_flight_change, login as atlas_login
from apps.platform.third.meiya_script import monitor_flight_change as meiya_monitor_flight_change, login as meiya_login

def send_dingding_txt(content):
    ##航变消息通知
    url = "https://oapi.dingtalk.com/robot/send?access_token=5baa25ccf7bb75d7b525c95e49f3df68150ee1b3bf8d14c5a2193e678d14b30d"
    headers = {
        "Content-Type": "application/json",
        "Charset": "UTF-8"
    }
    data = {"msgtype": "text", "text": {"content": f"{content}"}}
    response = requests.post(url, headers=headers, json=data)
    logger.info(f"钉钉发送返回结果：{response.text}")


def send_dingding_markdown(content):
    url = "https://oapi.dingtalk.com/robot/send?access_token=5baa25ccf7bb75d7b525c95e49f3df68150ee1b3bf8d14c5a2193e678d14b30d"
    headers = {
        "Content-Type": "application/json",
        "Charset": "UTF-8"
    }
    # 使用 Markdown 格式支持颜色
    data = {
        "msgtype": "markdown",
        "markdown": {
            "title": "通知消息",
            "text": content  # 这里可以包含 Markdown 语法
        }
    }
    response = requests.post(url, headers=headers, json=data)
    logger.info(f"钉钉发送返回结果：{response.text}")


def handle_login_retry(platform, user_name, password, login_func, monitor_func, proxies, account_id):
    logger.info(f"供应商【{platform}】用户：{user_name},登录失效，请重新登录！！！")
    token = login_func(user_name, password)
    if token is None:
        logger.error(f"供应商【{platform}】用户名：{user_name},登录失败，请检查用户名密码！")
        return None, None
    else:
        list_data = monitor_func(platform, user_name, token, proxies)
        logger.info(f"供应商【{platform}】用户名：{user_name},登录成功！将token修改至数据库")
        updateTokenById(account_id, token)
        return token, list_data


def process_flight_change_data(platform, user_name, list_data, sync_order_map, flight_change_sync_order_path,
                               proxies, token, platform_config):
    for item in list_data:
        send_content = f"【新增航变数据通知】{platform_config['content_separator']}供应商：{platform}{platform_config['content_separator']}用户：{user_name}{platform_config['content_separator']}"
        # 获取平台特定的字段
        order_id = item.get(platform_config['order_id_field'], "")
        create_time = item.get(platform_config['create_time_field'], "")
        unique_id = item.get(platform_config['unique_id_field'], "")

        # 验证必要字段
        if not platform_config['validate_fields'](order_id, unique_id):
            logger.error(f"供应商【{platform}】用户：{user_name},航变数据：订单号不存在！！！")
            continue

        # 检查是否已处理过
        is_exist = sync_order_map.get(unique_id, None)
        if is_exist is not None:
            logger.info(f"供应商【{platform}】用户：{user_name},航变数据：订单号：{order_id},已通知给用户。当前不再通知！！！")
            continue

        # 处理平台特定的详情逻辑
        processed_content = platform_config['process_detail'](platform, user_name, token, item, order_id, create_time,
                                                              unique_id, proxies)
        if processed_content is None:
            continue

        send_content += processed_content

        # 同步数据并发送通知
        sync_order_map[unique_id] = True
        content_dict = {"unique_id": unique_id}
        update_json_file_with_lock(flight_change_sync_order_path, flight_change_sync_order_lock, content_dict)
        platform_config['send_notification'](send_content)


def process_atlas_platform(platform, user_name, appendix_flag, token, password, proxies, account_id, sync_order_map,
                           flight_change_sync_order_path):
    logger.info(f"供应商【{platform}】，开始监控用户：{user_name},航变数据！！！")
    list_data = atlas_monitor_flight_change(platform, user_name, token, proxies)

    if list_data is None or len(list_data) == 0:
        logger.info(f"供应商【{platform}】用户：{user_name},无航变数据！！！")
        return

    if list_data == "login again":
        token, list_data = handle_login_retry(platform, user_name, password, atlas_login,
                                              atlas_monitor_flight_change, proxies, account_id)
        if token is None or list_data is None or len(list_data) == 0:
            logger.info(f"供应商【{platform}】用户：{user_name},重新登录成功后，查询无航变数据！！！")
            return

    # atlas平台配置
    platform_config = {
        'content_separator': '  \n',
        'order_id_field': 'orderNo',
        'create_time_field': 'eventTime',
        'unique_id_field': 'eventId',
        'validate_fields': lambda order_id, unique_id: order_id != "" and unique_id != "",
        'process_detail': lambda platform, user_name, token, item, order_id, create_time, unique_id, proxies:
        f"供应商订单号：{order_id}  \n事件id：{unique_id}  \n创建时间：{create_time}  \n<font color='red'>重要提示：请人工登录后台查航变</font>",
        'send_notification': send_dingding_markdown
    }

    platform_str = f"{platform} <b>【{appendix_flag}】</b>"

    process_flight_change_data(platform_str, user_name, list_data, sync_order_map, flight_change_sync_order_path,
                               proxies, token, platform_config)


def process_meiya_platform(platform, user_name, token, password, proxies, account_id, sync_order_map,
                           flight_change_sync_order_path):
    logger.info(f"供应商【{platform}】，开始监控用户：{user_name},航变数据！！！")

    list_data = meiya_monitor_flight_change(platform, user_name, token, proxies)

    if list_data is None or len(list_data) == 0:
        logger.info(f"供应商【{platform}】用户：{user_name},无航变数据！！！")
        return

    if list_data == "login again":
        token, list_data = handle_login_retry(platform, user_name, password, meiya_login,
                                              meiya_monitor_flight_change, proxies, account_id)
        if token is None or list_data is None or len(list_data) == 0:
            logger.info(f"供应商【{platform}】用户：{user_name},重新登录成功后，查询无航变数据！！！")
            return

    # 美亚平台配置
    platform_config = {
        'content_separator': '\r\n',
        'order_id_field': 'OrderID',
        'create_time_field': 'CreateTime',
        'unique_id_field': 'OrderID',
        'validate_fields': lambda order_id, unique_id: order_id != "" and unique_id != "",
        'process_detail': lambda platform, user_name, token, item, order_id, create_time, unique_id, proxies:
        process_meiya_detail(platform, user_name, token, item, order_id, create_time, unique_id, proxies),
        'send_notification': send_dingding_txt
    }

    process_flight_change_data(platform, user_name, list_data, sync_order_map, flight_change_sync_order_path,
                               proxies, token, platform_config)


def parse_dotnet_date(dotnet_date_str):
    # 使用正则表达式提取时间戳
    match = re.search(r'/Date\((\d+)\)/', dotnet_date_str)
    if not match:
        raise ValueError("Invalid .NET date format")

    timestamp = int(match.group(1))
    # 转换为秒并创建datetime对象
    return datetime.fromtimestamp(timestamp / 1000)


def process_meiya_detail(platform, user_name, token, item, order_id, create_time, unique_id, proxies):
    pnr_content = item.get("RtcContentQT", "")
    logger.info(f"供应商【{platform}】用户：{user_name},航变数据：订单号：{order_id},查询详情成功！！！pnr内容：{pnr_content}")

    dt = parse_dotnet_date(create_time)
    formatted_time = dt.strftime("%Y-%m-%d %H:%M:%S")

    ##如果pnr为空。择取获取
    if pnr_content == "":
        ##原航班行程
        voyage_change_flights = item.get("voyageChangeLibraryFlights",[])
        ##保护航班行程
        voyage_change_protect_flights = item.get("voyageChangeLibraryProtectFlights", [])

        ##原航班行程拼接字符串
        voyage_change_flights_str = ""
        for flight in voyage_change_flights:
            voyage_change_flights_str += get_flights_str(flight)

        ##保护航班行程拼接字符串
        voyage_change_protect_flights_str = ""
        for flight in voyage_change_protect_flights:
            voyage_change_protect_flights_str += get_flights_str(flight)

        return f"供应商订单号：{order_id}\r\n创建时间：{formatted_time}\r\n原航班行程：\r\n{voyage_change_flights_str}保护航班行程：\r\n{voyage_change_protect_flights_str}"
    else:
        return f"供应商订单号：{order_id}\r\n创建时间：{formatted_time}\r\npnr内容：\r\n{pnr_content}"


def get_flights_str(flight):
    dep_time = flight.get('DepTime', '')
    des_time = flight.get('DestTime', '')
    dep_ = parse_dotnet_date(dep_time)
    des_ = parse_dotnet_date(des_time)
    dep_date_str = dep_.strftime("%Y-%m-%d")
    dep_time_str = dep_.strftime("%H:%M")
    des_time_str = des_.strftime("%H:%M")
    return  f"{flight.get('Airline', '')}{flight.get('FlightNo', '')} {flight.get('DepAir', '')}-{flight.get('DesAir', '')} {flight.get('ClassNo', '')} {dep_date_str} {dep_time_str} {des_time_str}\r\n"


def process_8000yi_platform(platform, user_name, token, password, proxies, account_id, sync_order_map,
                            flight_change_sync_order_path):
    logger.info(f"供应商【{platform}】，开始监控用户：{user_name},航变数据！！！")
    list_data = et_monitor_flight_change(platform, user_name, token, proxies)

    if list_data is None or len(list_data) == 0:
        logger.info(f"供应商【{platform}】用户：{user_name},无航变数据！！！")
        return

    if list_data == "login again":
        token, list_data = handle_login_retry(platform, user_name, password, eight_thousand_yi_login,
                                              et_monitor_flight_change, proxies, account_id)
        if token is None:
            logger.error(f"供应商【{platform}】用户：{user_name},重新登录失败！！")
            return

        if  list_data is None or len(list_data) == 0:
            logger.info(f"供应商【{platform}】用户：{user_name},重新登录成功后，查询无航变数据！！！")
            return

    # 8000yi平台配置
    platform_config = {
        'content_separator': '\r\n',
        'order_id_field': 'orderId',
        'create_time_field': 'createTime',
        'unique_id_field': 'orderId',  # 800yi使用orderId作为唯一标识
        'validate_fields': lambda order_id, unique_id: order_id != "" and unique_id != "",
        'process_detail': lambda platform, user_name, token, item, order_id, create_time, unique_id, proxies:
        process_8000yi_detail(platform, user_name, token, item, order_id, create_time, unique_id, proxies),
        'send_notification': send_dingding_txt
    }

    process_flight_change_data(platform, user_name, list_data, sync_order_map, flight_change_sync_order_path,
                               proxies, token, platform_config)


def process_8000yi_detail(platform, user_name, token, item, order_id, create_time, unique_id, proxies):
    id = item.get("id", "")
    detail_info_json = get_flight_change_detail(platform, user_name, token, id, order_id, proxies)
    if detail_info_json is None:
        logger.error(f"供应商【{platform}】用户：{user_name},航变数据：订单号：{order_id},查询详情失败！！！")
        return None

    pnr_content = detail_info_json.get("item", {}).get("pnrContent", "")

    # 使用正则表达式匹配符合规律的内容
    pattern = r'\d+\.  .*?(?=\s*\d+\.\S|\Z)'
    matches = re.findall(pattern, pnr_content, re.DOTALL)

    # 合并匹配结果
    result = ''.join(matches).strip()
    logger.info(
        f"供应商【{platform}】用户：{user_name},航变数据：订单号：{order_id},查询详情成功！！！pnr内容：{pnr_content}。\n截取出来的内容:{result}")

    return f"供应商订单号：{order_id}\r\n创建时间：{create_time}\r\npnr内容：\r\n{result}"


def main():
    '''
    航变监控 1小时监控一次
    '''

    proxies = None

    ##已经通知过了，则不再钉钉通知
    flight_change_sync_order_path = f'{BASE_DIR}/resource/flight_change/sync_order.json'

    ###init，读取已同步的数据
    data_json_list = json_file_with_lock(flight_change_sync_order_path, flight_change_sync_order_lock)
    ##将data_json_list 转换为字典
    sync_order_map = {item.get("unique_id", ""): True for item in data_json_list}

    query_condition = {"type": "11"}
    logger.info("【定时任务】开始执行，监控供应商航变数据！！！")
    accounts = get_accounts_by_condition(query_condition)
    for account in accounts:
        platform = account.platform
        token = account.token
        user_name = account.user_name
        password = account.password
        appendix_flag = account.appendix_flag

        if platform == "atlas":
            process_atlas_platform(platform, user_name, appendix_flag, token, password, proxies, account.id,
                                   sync_order_map, flight_change_sync_order_path)
        elif platform == "8000yi":
            process_8000yi_platform(platform, user_name, token, password, proxies, account.id, sync_order_map,
                                    flight_change_sync_order_path)
        elif platform == "meiya":
            process_meiya_platform(platform, user_name, token, password, proxies, account.id, sync_order_map,
                                   flight_change_sync_order_path)

    logger.info("【定时任务】执行结束，监控供应商航变数据！！！")


if __name__ == "__main__":
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    main()