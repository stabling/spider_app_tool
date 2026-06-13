import time
from datetime import datetime, timedelta
from urllib.parse import quote

import requests
import urllib3
from apps.common.constants import BASE_DIR
from apps.common.functions import json_file_with_lock, update_json_file_with_lock
from apps.dao.yuetu_account_dao import get_accounts_by_platform, updateTokenById
from apps.platform.third.qunar_script import get_account_all_domain, down_quality_all_order, \
    read_excel_file_and_sync_data
from apps.utils.locks import qa_order_sync_detail_lock, logout_notify_lock
from apps.utils.loggings import quality_order_log as logger
from apps.platform.third.fuwu_alipay_script import get_alipay_quality_and_sync_data, login as fuwu_alipay_login, \
    get_alipay_violation_record_and_sync_data
from apps.platform.third.fuwu_yilvxing_script import get_yilvxing_quality_and_sync_data, login as fuwu_yilvxing_login
from apps.platform.third.fuwu_tongcheng_script import get_tongcheng_quality_and_sync_data, login as fuwu_tongcheng_login
from apps.common.confs import PLATFORM_LOGOUT_DINGDING_NOTICE_URL, SPIDER_WEB_URL


def send_logout_dingding_action_card(hook_url, content, login_url):
    headers = {
        "Content-Type": "application/json",
        "Charset": "UTF-8"
    }
    ##需要对url进行编码
    encoded_login_url = quote(login_url, safe='')

    #  Markdown 格式支持颜色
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


def main():
    '''
    去哪儿质检单监控2小时执行一次
    '''
    ##已经同步数据给财务系统的订单id集合。不需要再去查询详情
    qa_sync_order_detail_path = f'{BASE_DIR}/resource/qa_order/sync_order_detail.json'

    platform_list = [{"name": "fuwu_qunar", "name_cn": "去哪儿"}]
    # platform_list = [{"name": "fuwu_alipay", "name_cn": "飞猪"}]
    # platform_list = [{"name": "fuwu_yilvxing", "name_cn": "易旅行"}]
    # platform_list = [{"name": "fuwu_tongcheng", "name_cn": "同程"}]

    logger.info("【定时任务】开始执行质检单监控任务！！！")

    ###init，读取已同步的数据
    data_json_list = json_file_with_lock(qa_sync_order_detail_path, qa_order_sync_detail_lock)
    ##将data_json_list 转换为字典
    sync_qa_order_detail_map = {item.get("external_ref_id", ""): True for item in data_json_list}

    ##掉线已经通知过了，则不再钉钉通知
    logout_notify_path = f'{BASE_DIR}/resource/message/logout_notify.json'

    ###init，读取掉线通知过的数据
    logout_notify_list = json_file_with_lock(logout_notify_path, logout_notify_lock)
    ##将data_json_list 转换为字典
    logout_notify_map = {item.get("unique_id", ""): item.get("notify_time", "") for item in logout_notify_list}

    for platform_info in platform_list:
        platform_name = platform_info.get("name", "")
        platform_name_cn = platform_info.get("name_cn", "")
        try:
            logger.info(f"平台：【{platform_name_cn}】,查询数据库记录！！！！")
            accounts = get_accounts_by_platform(platform_name)
            logger.info(f"平台：【{platform_name_cn}】,存在{len(accounts)}条记录。开始执行数据下载！！！")
            for account in accounts:
                user_name = account.user_name
                token = account.token
                password = account.password



                if platform_name == "fuwu_qunar":

                    domains = get_account_all_domain(user_name, token)
                    if domains is None:
                        logger.error(f"用户名：{user_name},获取账户域名失败！请检查用户名密码！")
                        continue

                    if isinstance(domains, str) and domains == "login again":
                        is_send_notify_message = False
                        notify_time = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())
                        # 同步数据并发送通知
                        unique_id = f"{platform_name}_{user_name}"
                        # 检查是否已处理过
                        db_reply_time = logout_notify_map.get(unique_id)
                        if db_reply_time is not None:
                            logger.info(
                                f"平台【{platform_name}】用户：{user_name},最新的掉线通知时间：{notify_time},存储的最后掉线通知时间：{db_reply_time}")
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
                                    f"平台【{platform_name}】用户：{user_name},距离上次掉线通知已超过24小时，需要重新发送通知")
                            else:
                                logger.info(
                                    f"平台【{platform_name}】用户：{user_name},距离上次掉线通知未超过24小时，无需重复发送通知")

                        else:
                            is_send_notify_message = True

                        if is_send_notify_message:
                            milliseconds_timestamp = int(time.time() * 1000)
                            login_url = f"{SPIDER_WEB_URL}/white_page/index?platform_code={platform_name}&user_name={user_name}&timestamp={milliseconds_timestamp}"
                            logger.error(f"用户名：{user_name},登录已失效。钉钉通知需要重新登录！！！")
                            send_content = f"【账号掉线通知】  \n平台：{platform_name}  \n"
                            processed_content = f"用户：{user_name}  \n掉线通知时间：{notify_time}"

                            logout_notify_map[unique_id] = notify_time
                            content_dict = {"unique_id": unique_id, "notify_time": notify_time}
                            update_json_file_with_lock(logout_notify_path, logout_notify_lock, content_dict, unique_id)

                            send_content += processed_content
                            send_logout_dingding_action_card(PLATFORM_LOGOUT_DINGDING_NOTICE_URL, send_content, login_url)
                        else:
                            logger.info(f"用户名：{user_name},已经处理过掉线通知了。不再发送通知！！！")

                        continue


                    ###循环域名，来进行数据同步  业务逻辑在这
                    if isinstance(domains, list):
                        for domain in domains:
                            domain_name = domain.get("domain", "")
                            down_file = down_quality_all_order(logger,token, domain_name)
                            if down_file is not None:
                                read_excel_file_and_sync_data(logger,token, domain_name, qa_sync_order_detail_path,
                                                              sync_qa_order_detail_map, down_file)


                elif platform_name == "fuwu_alipay":
                    ret_data = get_alipay_quality_and_sync_data(platform_name, token, qa_sync_order_detail_path,
                                                                sync_qa_order_detail_map)
                    if ret_data == "login again":
                        ##重新登录
                        logger.info(f"用户名：{user_name},登录已失效")
                        token = fuwu_alipay_login(user_name, password)
                        if token is None:
                            logger.error(f"用户名：{user_name},登录失败，请检查用户名密码！")
                            return None
                        else:
                            logger.info(f"用户名：{user_name},登录成功！将token修改至数据库")
                            updateTokenById(account.id, token)
                            ret_data = get_alipay_quality_and_sync_data(platform_name, token, qa_sync_order_detail_path,
                                                                        sync_qa_order_detail_map)

                    if ret_data is not None:
                        logger.info(f"用户名：{user_name},查询质检单成功！！")

                    logger.info(f"用户名：{user_name},开始查询违规列表！！！")
                    get_alipay_violation_record_and_sync_data(platform_name, token, qa_sync_order_detail_path,
                                                              sync_qa_order_detail_map)
                elif platform_name == "fuwu_yilvxing":
                    ##供应 申诉处理
                    appeal_flow = 4
                    ret_data = get_yilvxing_quality_and_sync_data(platform_name, appeal_flow, token,
                                                                  qa_sync_order_detail_path,
                                                                  sync_qa_order_detail_map)
                    if ret_data == "login again":
                        ##重新登录
                        logger.info(f"用户名：{user_name},登录已失效")
                        token = fuwu_yilvxing_login(user_name, password)
                        if token is None:
                            logger.error(f"用户名：{user_name},登录失败，请检查用户名密码！")
                            return None
                        else:
                            logger.info(f"用户名：{user_name},登录成功！将token修改至数据库")
                            updateTokenById(account.id, token)
                            ret_data = get_yilvxing_quality_and_sync_data(platform_name, token,
                                                                          qa_sync_order_detail_path,
                                                                          sync_qa_order_detail_map)

                    if ret_data is not None:
                        logger.info(f"用户名：{user_name},查询[供应]质检单成功！！")

                    appeal_flow = 3
                    ###采购申诉处理
                    ret_data_1 = get_yilvxing_quality_and_sync_data(platform_name, appeal_flow, token,
                                                                    qa_sync_order_detail_path,
                                                                    sync_qa_order_detail_map)
                    if ret_data_1 is not None:
                        logger.info(f"用户名：{user_name},查询[采购]质检单成功！！")
                elif platform_name == "fuwu_tongcheng":
                    logger.info(f"用户名：{user_name},开始查询同程订单！！！")
                    ret_data = get_tongcheng_quality_and_sync_data(platform_name, token, qa_sync_order_detail_path,
                                                                   sync_qa_order_detail_map)
                    if ret_data == "login again":
                        ##重新登录
                        logger.info(f"用户名：{user_name},登录已失效")
                        token = fuwu_tongcheng_login(user_name, password)
                        if token is None:
                            logger.error(f"用户名：{user_name},登录失败，请检查用户名密码！")
                            return None
                        else:
                            logger.info(f"用户名：{user_name},登录成功！将token修改至数据库")
                            updateTokenById(account.id, token)
                            ret_data = get_tongcheng_quality_and_sync_data(platform_name, token,
                                                                           qa_sync_order_detail_path,
                                                                           sync_qa_order_detail_map)

        except Exception as e:
            logger.error(f"查询数据库记录失败：{e}")

    logger.info("【定时任务】执行结束，导出去哪儿服务的质检单！！！")


if __name__ == "__main__":
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    main()
