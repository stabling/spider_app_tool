import re
import time
from datetime import datetime
from urllib.parse import quote

import requests
import urllib3
from apps.common.constants import BASE_DIR
from apps.common.functions import json_file_with_lock, update_json_file_with_lock
from apps.dao.yuetu_account_dao import get_accounts_by_condition, updateTokenById
from apps.utils.locks import message_sync_order_lock, logout_notify_lock
from apps.utils.loggings import monitor_message_log as logger
from apps.platform.third.woniu_script import monitor_message as woniu_monitor_message, login as woniu_login
from apps.common.confs import SPIDER_WEB_URL, PLATFORM_LOGOUT_DINGDING_NOTICE_URL


def send_dingding_action_card(one_level_message_type, content, single_url):
    if "退票" in one_level_message_type or "改期" in one_level_message_type:
        url = "https://oapi.dingtalk.com/robot/send?access_token=c39a30594ec1c6edc297b1e11879143b045ae300c83ce32f1811f653d7931cd6"
    else:
        url = "https://oapi.dingtalk.com/robot/send?access_token=5baa25ccf7bb75d7b525c95e49f3df68150ee1b3bf8d14c5a2193e678d14b30d"

    headers = {
        "Content-Type": "application/json",
        "Charset": "UTF-8"
    }
    # 使用 Markdown 格式支持颜色
    data = {
        "msgtype": "actionCard",
        "actionCard": {
            "title": "通知消息",
            "text": content,
            "btnOrientation": "1",
            "btns": [
                {
                    "title": "登录",
                    "actionURL": "dingtalk://dingtalkclient/page/link?url=https://fwwnsl.51taopiao.cn/uipage/login/index"
                }, {
                    "title": "查看详情",
                    "actionURL": f"dingtalk://dingtalkclient/page/link?url={single_url}"
                }
            ]
        }
    }
    response = requests.post(url, headers=headers, json=data)
    logger.info(f"钉钉发送返回结果：{response.text}")

def send_logout_dingding_action_card(hook_url, content, login_url):
    headers = {
        "Content-Type": "application/json",
        "Charset": "UTF-8"
    }
    ##需要对url进行编码
    encoded_login_url = quote(login_url, safe='')

    # 使用 Markdown 格式支持颜色
    data = {
        "msgtype": "actionCard",
        "actionCard": {
            "title": "通知消息",
            "text": content,
            "btnOrientation": "1",
            "btns": [
                {
                    "title": "验证码登录",
                    "actionURL": f"dingtalk://dingtalkclient/page/link?url={encoded_login_url}"
                }
            ]
        }
    }
    response = requests.post(hook_url, headers=headers, json=data)
    logger.info(f"钉钉发送返回结果：{response.text}。登录按钮url={login_url}")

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


def process_woniu_message_data(platform, user_name, list_data, sync_order_map, message_sync_order_path,
                               proxies, token):
    for item in list_data:

        # 获取平台特定的字段
        unique_id = item.get("messageNo", "")
        reply_time = item.get("replyTime", "")
        order_no = item.get("orderNo", "")

        ##是否新增的消息
        is_new_message = False

        # 检查是否已处理过
        db_reply_time = sync_order_map.get(unique_id, None)
        if db_reply_time is not None:
            logger.info(
                f"供应商【{platform}】用户：{user_name},消息id：{unique_id},最新的回复时间：{reply_time},存储的最后回复时间：{db_reply_time}")
            ###查询最后的消息回复时间，与订单存储的回复时间比对。如果新于。则需要通知
            if isinstance(db_reply_time, set):
                db_reply_time_str = ', '.join(sorted(db_reply_time))  # 排序后连接
            else:
                db_reply_time_str = str(db_reply_time)

            if db_reply_time_str == reply_time:
                logger.info(f"供应商【{platform}】用户：{user_name},消息id：{unique_id},无更新消息！！！")
                continue
        else:
            is_new_message = True

        ##新消息
        if is_new_message:
            send_content = f"【新增消息通知】  \n供应商：{platform}  \n"
        else:
            send_content = f"【消息更新通知】  \n供应商：{platform}  \n"

        first_one_message_source = item.get("firstOneMessageSource", "")
        one_level_message_type = item.get("oneLevelMessageType", "")
        message_type = item.get("messageType", "")
        status = item.get("status", "")
        urgency = item.get("urgency", "")
        processed_content = f"供应商订单号：{order_no}  \n首条消息来源：{first_one_message_source}  \n消息类型：{one_level_message_type}  \n二级类型：{message_type}  \n最新回复时间：{reply_time}  \n状态：{status}  \n紧急程度：{urgency}"
        send_content += processed_content

        # 同步数据并发送通知
        sync_order_map[unique_id] = reply_time
        content_dict = {"unique_id": unique_id, "reply_time": reply_time}
        update_json_file_with_lock(message_sync_order_path, message_sync_order_lock, content_dict, unique_id)
        single_url = f"https://fwwnsl.51taopiao.cn/uipage/order/interDetail?ttsOrderNo={order_no}"
        encoded_single_url = quote(single_url, safe='')
        send_dingding_action_card(one_level_message_type, send_content, encoded_single_url)


def process_woniu_platform(platform, user_name, token, proxies, sync_order_map,
                           message_sync_order_path, logout_notify_map, logout_notify_path):
    logger.info(f"供应商【{platform}】，开始监控用户：{user_name},消息列表数据！！！")

    list_data = woniu_monitor_message(platform, user_name, token, proxies)

    if list_data is None or len(list_data) == 0:
        logger.info(f"供应商【{platform}】用户：{user_name},无消息数据！！！")
        return

    ##登录失效
    if list_data == "login again":
        is_send_notify_message = False
        notify_time = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
        # 同步数据并发送通知
        unique_id = f"{platform}_{user_name}"
        # 检查是否已处理过
        db_reply_time = logout_notify_map.get(unique_id, None)
        if db_reply_time is not None:
            logger.info(
                f"平台【{platform}】用户：{user_name},最新的掉线通知时间：{notify_time},存储的最后掉线通知时间：{db_reply_time}")
            ## 需要判断最新的掉线通知时间，与存储的最后掉线通知时间比对。如果大于24小时，则再去is_send_notify_message=True
            # 将时间字符串转换为时间戳进行比较
            notify_time_obj = time.strptime(notify_time, '%Y-%m-%d %H:%M:%S')
            db_reply_time_obj = time.strptime(db_reply_time, '%Y-%m-%d %H:%M:%S')
            notify_timestamp = time.mktime(notify_time_obj)
            db_reply_timestamp = time.mktime(db_reply_time_obj)

            # 判断时间差是否超过24小时(24*60*60秒)
            if notify_timestamp - db_reply_timestamp > 24 * 60 * 60:
                is_send_notify_message = True
                logger.info(
                    f"平台【{platform}】用户：{user_name},距离上次掉线通知已超过24小时，需要重新发送通知")
            else:
                logger.info(
                    f"平台【{platform}】用户：{user_name},距离上次掉线通知未超过24小时，无需重复发送通知")

        else:
            is_send_notify_message = True

        if is_send_notify_message:
            milliseconds_timestamp = int(time.time() * 1000)
            login_url = f"{SPIDER_WEB_URL}/white_page/index?platform_code={platform}&user_name={user_name}&timestamp={milliseconds_timestamp}"
            logger.error(f"用户名：{user_name},登录已失效。钉钉通知需要重新登录！！！")
            send_content = f"【账号掉线通知】  \n平台：{platform}  \n"
            processed_content = f"用户：{user_name}  \n掉线通知时间：{notify_time}"

            logout_notify_map[unique_id] = notify_time
            content_dict = {"unique_id": unique_id, "notify_time": notify_time}
            update_json_file_with_lock(logout_notify_path, logout_notify_lock, content_dict, unique_id)

            send_content += processed_content
            send_logout_dingding_action_card(PLATFORM_LOGOUT_DINGDING_NOTICE_URL, send_content, login_url)
        else:
            logger.info(f"用户名：{user_name},已经处理过掉线通知了。不再发送通知！！！")

        # token, list_data = handle_login_retry(platform, user_name, password, woniu_login,
        #                                       woniu_monitor_message, proxies, account_id)
        # if token is None:
        #     logger.info(f"供应商【{platform}】用户：{user_name},重新登录失败！！！！")
        #     return
        #
    else:
        # logger.info(f"供应商【{platform}】用户：{user_name},数据量：{len(list_data)}！！！")
        process_woniu_message_data(platform, user_name, list_data, sync_order_map, message_sync_order_path,
                                   proxies, token)


def parse_dotnet_date(dotnet_date_str):
    # 使用正则表达式提取时间戳
    match = re.search(r'/Date\((\d+)\)/', dotnet_date_str)
    if not match:
        raise ValueError("Invalid .NET date format")

    timestamp = int(match.group(1))
    # 转换为秒并创建datetime对象
    return datetime.fromtimestamp(timestamp / 1000)


def main():
    '''
    消息监控10分钟监控一次
    '''

    proxies = None

    ##已经通知过了，则不再钉钉通知
    message_sync_order_path = f'{BASE_DIR}/resource/message/sync_order.json'

    ###init，读取已同步的数据
    data_json_list = json_file_with_lock(message_sync_order_path, message_sync_order_lock)
    ##将data_json_list 转换为字典
    sync_order_map = {item.get("unique_id", ""): item.get("reply_time", "") for item in data_json_list}

    ##掉线已经通知过了，则不再钉钉通知
    logout_notify_path = f'{BASE_DIR}/resource/message/logout_notify.json'

    ###init，读取掉线通知过的数据
    logout_notify_list = json_file_with_lock(logout_notify_path, logout_notify_lock)
    ##将data_json_list 转换为字典
    logout_notify_map = {item.get("unique_id", ""): item.get("notify_time", "") for item in logout_notify_list}

    query_condition = {"type": "12"}
    logger.info("【定时任务】开始执行，监控供应商消息数据！！！")
    accounts = get_accounts_by_condition(query_condition)
    for account in accounts:
        platform = account.platform
        token = account.token
        user_name = account.user_name

        if platform == "woniu":
            process_woniu_platform(platform, user_name, token, proxies,
                                   sync_order_map, message_sync_order_path, logout_notify_map, logout_notify_path)

    logger.info("【定时任务】执行结束，监控供应商消息数据！！！")


if __name__ == "__main__":
    ##每隔10分钟执行一次
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    main()
