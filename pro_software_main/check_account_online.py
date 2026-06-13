import time

from apps.platform.third.huifei_api import huifei_login_api
from apps.utils.loggings import web_app_log as logger
from apps.dao.yuetu_account_dao import get_accounts_by_condition
import requests
from apps.common.confs import SPIDER_WEB_URL, PLATFORM_LOGOUT_DINGDING_NOTICE_URL
from urllib.parse import quote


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


def check_hf_account_online():
    ##查询所有慧飞账号
    platform = "huifei"
    query_condition = {"platform": platform}
    logger.info(f"【检测账号是否在线】平台：{platform}")
    accounts = get_accounts_by_condition(query_condition)
    logger.info(f"【检测账号是否在线】平台：{platform},账号数量：{len(accounts)}")

    for account in accounts:
        user_name = account.user_name
        try:
            token = account.token
            is_need_login = check_hf_login_status(user_name, token)
            notify_time = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())

            if is_need_login:
                # 不去发送钉钉通知，直接登录
                milliseconds_timestamp = int(time.time() * 1000)
                login_url = f"{SPIDER_WEB_URL}/white_page/index?platform_code={platform}&user_name={user_name}&timestamp={milliseconds_timestamp}"
                logger.error(f"用户名：{user_name},登录已失效。钉钉通知需要重新登录！！！")
                send_content = f"【账号掉线通知】  \n平台：慧飞  \n"
                processed_content = f"用户：{user_name}  \n掉线通知时间：{notify_time}"
                send_content += processed_content
                send_logout_dingding_action_card(PLATFORM_LOGOUT_DINGDING_NOTICE_URL, send_content, login_url)

                ##调用http://139.224.135.215:9913/api/huifei/login_send_code服务器传入
                url = "http://139.224.135.215:9913/api/huifei/login_send_code"

                payload = {"userId": account.id}
                headers = {
                    "Content-Type": "application/json",
                    "Accept": "*/*",
                    "Accept-Encoding": "gzip, deflate, br",
                    "User-Agent": "PostmanRuntime-ApipostRuntime/1.1.0",
                    "Connection": "keep-alive"
                }

                response = requests.request("POST", url, json=payload, headers=headers)
                logger.info(f"主动调用发送验证码！！response={response}")
                # result = huifei_login_api(account)
                # if result:
                #     logger.info(f"【检测账号是否在线】 账号：{user_name}，登录成功")
                # else:
                #     logger.error(f"【检测账号是否在线】 账号：{user_name}，登录失败")

        except Exception as e:
            logger.error(f"【检测账号是否在线】 账号：{user_name}，异常：{e}")


def check_hf_login_status(user_name, token):
    is_need_login = False

    headers = {
        "accept": "*/*",
        "accept-language": "zh-CN,zh;q=0.9",
        "cache-control": "no-cache",
        "pragma": "no-cache",
        "priority": "u=1, i",
        "referer": "https://seller.fliggy.com/",
        "sec-ch-ua": "\"Not(A:Brand\";v=\"8\", \"Chromium\";v=\"144\", \"Google Chrome\";v=\"144\"",
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": "\"Windows\"",
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-origin",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/144.0.0.0 Safari/537.36",
        "Cookie": token
    }
    url = "https://seller.fliggy.com/api/blocks/main"
    response = requests.get(url, headers=headers)
    ret_str = response.text
    if ret_str.find("<title>登录</title>") > -1:
        logger.error(f"【检测账号是否在线】 账号：{user_name}，登陆失效，请重新登录！！！！")
        is_need_login = True
        return is_need_login

    ret_json = response.json()
    ret_code = ret_json.get("code", -1)
    if ret_code == 0:
        logger.info(f"【检测账号是否在线】 账号：{user_name}，在线中")
    else:
        logger.error(f"【检测账号是否在线】 账号：{user_name}，返回数据失败。ret_json:{ret_json}")
    return is_need_login


if __name__ == '__main__':
    ##检测慧飞账号是否在线
    check_hf_account_online()
