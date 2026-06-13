import re
import time
import uuid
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
from apps.platform.third.xiecheng_script import monitor_message as xiecheng_monitor_message
from apps.platform.third.qunar_script import monitor_message as qunar_monitor_message, get_account_all_domain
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


def get_sync_data(source_type, order_no, message_type, message_type_two, first_one_message_source_code,
                  urgency_degree, message_status, message_create_time, reply_time, providerName="",
                  cid="",
                  event_tracking_number=""):
    ret_data = {}
    # 消息渠道来源（0-全部 1-平台 2-供应商
    if source_type == 1:
        ret_data = {
            "sourceType": source_type,
            "cid": cid,
            "providerOrderNo": "",
            "platformOrderNo": str(order_no),
            "messageType": message_type,
            "messageTypeTwo": message_type_two,
            "firstOneMessageSource": first_one_message_source_code,
            "messageCreateTime": message_create_time,
            "urgencyDegree": urgency_degree,
            "replyTime": reply_time,
            "messageStatus": message_status,
            "eventTrackingNumber": str(event_tracking_number)
        }
    elif source_type == 2:
        ret_data = {
            "sourceType": source_type,
            "providerName": providerName,
            "providerOrderNo": str(order_no),
            "PlatformOrderNo": "",
            "messageType": message_type,
            "messageTypeTwo": message_type_two,
            "firstOneMessageSource": first_one_message_source_code,
            "messageCreateTime": message_create_time,
            "urgencyDegree": urgency_degree,
            "replyTime": reply_time,
            "messageStatus": message_status}

    return ret_data


def sync_allblue_action_card(sync_data_list):
    # sync_allblue_url = "http://dev-allinone.gloryholiday.com/crawler/data/psmessage/result"
    sync_allblue_url = "http://allinone.gloryholiday.com/crawler/data/psmessage/result"

    headers = {
        "Content-Type": "application/json",
        "Charset": "UTF-8"
    }

    uuid_str = uuid.uuid4().hex
    # 消息渠道来源（0-全部 1-平台 2-供应商
    data = {"traceId": uuid_str,
            "psMessage": sync_data_list}

    logger.info(f"同步参数：{data}")
    response = requests.post(sync_allblue_url, headers=headers, json=data)
    logger.info(f"同步allblue返回结果：{response.text}")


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


def process_woniu_message_data(list_data, sync_order_map):
    source_type = 2

    sync_data_list = []

    for item in list_data:
        # 获取平台特定的字段
        unique_id = item.get("messageNo", "")
        reply_time = item.get("replyTime", "")
        order_no = item.get("orderNo", "")

        # ##是否新增的消息
        # is_new_message = False
        #
        # # 检查是否已处理过
        # db_reply_time = sync_order_map.get(unique_id, None)
        # if db_reply_time is not None:
        #     logger.info(
        #         f"供应商【{platform}】用户：{user_name},消息id：{unique_id},最新的回复时间：{reply_time},存储的最后回复时间：{db_reply_time}")
        #     ###查询最后的消息回复时间，与订单存储的回复时间比对。如果新于。则需要通知
        #     if isinstance(db_reply_time, set):
        #         db_reply_time_str = ', '.join(sorted(db_reply_time))  # 排序后连接
        #     else:
        #         db_reply_time_str = str(db_reply_time)
        #
        #     if db_reply_time_str == reply_time:
        #         logger.info(f"供应商【{platform}】用户：{user_name},消息id：{unique_id},无更新消息！！！")
        #         continue
        # else:
        #     is_new_message = True
        #
        # ##新消息
        # if is_new_message:
        #     send_content = f"【新增消息通知】  \n供应商：{platform}  \n"
        # else:
        #     send_content = f"【消息更新通知】  \n供应商：{platform}  \n"

        first_one_message_source = item.get("firstOneMessageSource", "")
        one_level_message_type = item.get("oneLevelMessageType", "")
        message_type = item.get("messageType", "")
        status = item.get("status", "")
        urgency = item.get("urgency", "")
        urgency_degree = item.get("urgencyDegree", 0)
        status_code = item.get("statusCode", 0)
        # processed_content = f"供应商订单号：{order_no}  \n首条消息来源：{first_one_message_source}  \n消息类型：{one_level_message_type}  \n二级类型：{message_type}  \n最新回复时间：{reply_time}  \n状态：{status}  \n紧急程度：{urgency}"
        # send_content += processed_content

        due_time = item.get("dueTime", "")
        dt = datetime.strptime(due_time, "%Y-%m-%dT%H:%M:%S.%f%z")
        message_create_time = dt.strftime("%Y-%m-%d %H:%M:%S")
        # 同步数据并发送通知
        sync_order_map[unique_id] = reply_time
        # content_dict = {"unique_id": unique_id, "reply_time": reply_time}
        # update_json_file_with_lock(message_sync_order_path, message_sync_order_lock, content_dict, unique_id)
        first_one_message_source_code = 0
        if first_one_message_source == "运营":
            first_one_message_source_code = 1
        elif first_one_message_source == "采购":
            first_one_message_source_code = 2
        elif first_one_message_source == "对方发起":
            first_one_message_source_code = 3
        elif first_one_message_source == "我方发起":
            first_one_message_source_code = 4
        else:
            logger.error(f"未知的类消息来源类型：{first_one_message_source}")

        ## 消息状态 （0-全部 1-待回复 2-已回复 3-已解决 4-已关闭）【必输】
        message_status = 0
        if status_code == 1:
            message_status = 2
        elif status_code == 2:
            message_status = 3
        elif status_code == 0:
            message_status = 1

        sync_data = get_sync_data(source_type, order_no, one_level_message_type, message_type,
                                  first_one_message_source_code,
                                  urgency_degree, message_status, message_create_time, reply_time,
                                  providerName="qunar_woniu")
        sync_data_list.append(sync_data)

    if len(sync_data_list) > 0:
        sync_allblue_action_card(sync_data_list)
        logger.info(f"蜗牛同步消息数量：{len(sync_data_list)}")


def process_platform_message(platform, user_name, token, proxies, sync_order_map, message_sync_order_path,
                             sync_close_order_map, message_sync_close_order_path, logout_notify_map,
                             logout_notify_path, appendix_flag):
    if platform == "woniu":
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
            logger.info(f"供应商【{platform}】用户：{user_name},数据量：{len(list_data)}！！！")
            process_woniu_message_data(list_data, sync_order_map)
    elif platform == "xiecheng":
        source_type = 1

        logger.info(f"平台【{platform}】,开始监控用户：{user_name},消息列表数据")
        list_data = xiecheng_monitor_message(platform, user_name, token, proxies)
        if list_data is None or len(list_data) == 0:
            logger.info(f"平台【{platform}】用户：{user_name},无消息数据！！！")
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

        else:

            sync_data_list = []

            for item in list_data:
                # 获取平台特定的字段
                unique_id = item.get("MainId", "")
                order_no = item.get("BusinessNo", "")

                message_type = item.get("FirstTypeName", "")
                message_type_two = item.get("SecondTypeName", "")

                status = item.get("Status", "")
                ##S表示已结束， W表示处理中
                message_status = 0
                if status == "S":
                    sync_close_order = sync_close_order_map.get(unique_id, "")
                    ##该订单已同步。则不需要再去查询详情。以及进行同步操作
                    if sync_close_order != "":
                        logger.info(f"用户名：{user_name},订单唯一编码：{unique_id}。关闭订单已同步过。不再去进行同步！！！")
                        continue
                    message_status = 3
                elif status == "W":
                    message_status = 1

                reply_time = ""
                ##回复时间。得查询详情获取最后的回复时间
                messages_url = "https://m.ctrip.com/restapi/soa2/16037/getMessagesBySession"
                headers = {
                    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                    "referer": "https://tbooking.ctrip.com",
                    "Content-Type": "application/json;charset=UTF-8",
                    "Origin": "https://tbooking.ctrip.com",
                    "cookie": token
                }

                session_id = item.get("IMSessionId", "")
                if session_id != "":
                    data = {"sessionId": session_id, "head": {"cver": "2", "extension": [{"name": "cpc", "value": "pc"},
                                                                                         {"name": "protocal",
                                                                                          "value": "https"},
                                                                                         {"name": "amp-product-type",
                                                                                          "value": "IM"},
                                                                                         {"name": "amp-account-source",
                                                                                          "value": "tbk"},
                                                                                         {"name": "client-source",
                                                                                          "value": ""},
                                                                                         {"name": "locale",
                                                                                          "value": "zh-CN"}]}}
                    response = requests.post(messages_url, headers=headers, json=data)
                    status_code = response.status_code
                    if status_code == 200:
                        ret_json = response.json()
                        ack_val = ret_json.get("ResponseStatus", {}).get("Ack", "")
                        if ack_val == "Failure":
                            logger.error(f"用户名：{user_name},订单唯一编码：{unique_id}。获取订单详情失败！！！")
                            continue

                        last_message_info = ret_json.get("messages", [])[-1]
                        create_timestamp = last_message_info.get("createTime", "")
                        ##
                        dt = datetime.fromtimestamp(create_timestamp / 1000)
                        reply_time = dt.strftime('%Y-%m-%d %H:%M:%S')

                ##紧急程度0-全部  1-紧急 2-重要 3-一般 4-2h 5-外溢风险）
                urgency_degree = ""

                ##对方发起
                first_one_message_source = 3
                # 创建时间
                message_create_time = item.get("DataChange_CreateTime", "")
                # 同步数据并发送通知

                sync_order_map[unique_id] = reply_time

                sync_data = get_sync_data(source_type, order_no, message_type, message_type_two,
                                          first_one_message_source,
                                          urgency_degree, message_status, message_create_time, reply_time,
                                          cid=appendix_flag, event_tracking_number=unique_id)

                sync_data_list.append(sync_data)

                if status == "S":
                    sync_close_order_map[unique_id] = reply_time
                    logger.info(
                        f"用户名：{user_name},平台：{platform}.订单唯一编码：{unique_id}。状态已关闭。需要同步给allblue并记录到文件。")
                    content_dict = {"unique_id": unique_id, "reply_time": reply_time}
                    update_json_file_with_lock(message_sync_close_order_path, message_sync_order_lock, content_dict,
                                               unique_id)

            if len(sync_data_list) > 0:
                sync_allblue_action_card(sync_data_list)
                logger.info(f"携程同步消息数量：{len(sync_data_list)}")


    elif platform == "fuwu_qunar":
        source_type = 1
        logger.info(f"平台【{platform}】，开始监控用户：{user_name}的消息列表数据！！！")

        domains = get_account_all_domain(user_name, token)
        if domains is None:
            logger.error(f"用户名：{user_name},获取账户域名失败！请检查用户名密码！")
            return

        if isinstance(domains, str) and domains == "login again":
            is_send_notify_message = False
            notify_time = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
            # 同步数据并发送通知
            unique_id = f"{platform}_{user_name}"
            # 检查是否已处理过
            db_reply_time = logout_notify_map.get(unique_id)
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

        ###循环域名，来进行数据同步  业务逻辑在这
        if isinstance(domains, list):
            for domain in domains:
                domain_name = domain.get("domain", "")
                list_data = qunar_monitor_message(platform, user_name, domain_name, token, proxies)

                if list_data is None or len(list_data) == 0:
                    logger.info(f"平台【{platform}】用户：{user_name},域名：{domain_name}，无消息数据！！！")
                    continue

                logger.info(f"平台【{platform}】用户：{user_name},域名：{domain_name},消息数据量：{len(list_data)}！！！")
                sync_data_list = []
                for item in list_data:
                    # 获取平台特定的字段
                    unique_id = item.get("taskNo", "")

                    order_no = item.get("orderNo", "")
                    message_type = item.get("msgType", "")
                    message_type_two = item.get("msgTypeTwo", "")

                    handle_status = item.get("handleStatus", "")
                    ##S表示已结束， W表示处理中
                    message_status = 0
                    if handle_status == "待回复":
                        message_status = 1
                    elif handle_status == "已回复":
                        message_status = 2
                    elif handle_status == "已解决":
                        message_status = 3
                    elif handle_status == "已关闭":
                        message_status = 4

                    reply_time = item.get("updateTime", "")

                    ##紧急程度0-全部  1-紧急 2-重要 3-一般 4-2h 5-外溢风险）
                    urgency_degree = item.get("urgencyDegree", "")

                    ##对方发起
                    first_one_message_source = 3
                    # 创建时间
                    message_create_time = item.get("deptTime", "")
                    # 同步数据并发送通知
                    sync_order_map[unique_id] = reply_time

                    sync_data = get_sync_data(source_type, order_no, message_type, message_type_two,
                                              first_one_message_source,
                                              urgency_degree, message_status, message_create_time, reply_time,
                                              cid=domain_name)
                    sync_data_list.append(sync_data)

                if len(sync_data_list) > 0:
                    sync_allblue_action_card(sync_data_list)
                    logger.info(f"去哪儿同步消息数量：{len(sync_data_list)}")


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
    蜗牛消息监控 10分钟监控一次
    '''

    proxies = None

    # proxies = {"http": "http://127.0.0.1:8888", "https": "http://127.0.0.1:8888"}

    ##已经通知过了，则不再钉钉通知
    message_sync_order_path = f'{BASE_DIR}/resource/message/sync_order.json'

    ##已经通知过了的关闭的订单
    message_sync_close_order_path = f'{BASE_DIR}/resource/message/sync_close_order.json'

    ###init，读取已同步的数据
    data_json_list = json_file_with_lock(message_sync_order_path, message_sync_order_lock)
    ##将data_json_list 转换为字典
    sync_order_map = {item.get("unique_id", ""): item.get("reply_time", "") for item in data_json_list}

    ###init，读取已同步的已关闭的订单数据
    close_data_json_list = json_file_with_lock(message_sync_close_order_path, message_sync_order_lock)
    ##将data_json_list 转换为字典
    sync_close_order_map = {item.get("unique_id", ""): item.get("reply_time", "") for item in close_data_json_list}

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
        appendix_flag = account.appendix_flag

        if platform == "woniu":
            process_platform_message(platform, user_name, token, proxies,
                                     sync_order_map, message_sync_order_path, sync_close_order_map,
                                     message_sync_close_order_path, logout_notify_map, logout_notify_path,
                                     appendix_flag)

    logger.info("【定时任务】执行结束，监控供应商消息数据！！！")

    query_condition = {"type": "0", "platform": "xiecheng"}
    accounts = get_accounts_by_condition(query_condition)
    logger.info(f"【定时任务】开始执行，监控携程平台消息数据！！！用户数：{len(accounts)}")
    for account in accounts:
        platform = account.platform
        token = account.token
        user_name = account.user_name
        appendix_flag = account.appendix_flag
        if appendix_flag != "ctrip" and appendix_flag != "ctripHK":
            continue

        logger.info(f"开始处理主站：{appendix_flag}的消息记录！！！")
        process_platform_message(platform, user_name, token, proxies,
                                 sync_order_map, message_sync_order_path, sync_close_order_map,
                                 message_sync_close_order_path, logout_notify_map, logout_notify_path, appendix_flag)

    logger.info("【定时任务】执行结束，监控携程消息数据！！！")
    #

    query_condition = {"type": "0", "platform": "fuwu_qunar"}
    accounts = get_accounts_by_condition(query_condition)
    logger.info(f"【定时任务】开始执行，监控去哪儿平台消息数据！！！用户数：{len(accounts)}")
    for account in accounts:
        platform = account.platform
        token = account.token
        user_name = account.user_name
        appendix_flag = account.appendix_flag
        process_platform_message(platform, user_name, token, proxies,
                                 sync_order_map, message_sync_order_path, sync_close_order_map,
                                 message_sync_close_order_path, logout_notify_map, logout_notify_path, appendix_flag)

    logger.info("【定时任务】执行结束，监控去哪儿消息数据！！！")


if __name__ == "__main__":
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    main()
