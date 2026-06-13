import hashlib
from datetime import datetime

import requests

from apps.utils.loggings import web_app_log as logger

BASE_URL = "https://atrip-api.atriptech.com/"


class Entity(object):
    def __init__(self, user_name, pwd):
        self.user_name = user_name
        self.pwd = pwd
        # 创建 MD5 对象
        self.md5_hash = hashlib.md5()

    def loginPortocol(self):
        logger.info(f"atlas协议登录开始!!")
        setup1_url = BASE_URL + "login.do"
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36",
            "Referer": "https://atrip-api.atriptech.com/",
            "Origin": "https://atrip-api.atriptech.com",
            "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
        }

        # 更新哈希对象（必须编码为 bytes）
        self.md5_hash.update(self.pwd.encode('utf-8'))
        md5_pwd = self.md5_hash.hexdigest()
        body_str = f"loginNm={self.user_name}&loginPwd={md5_pwd}"
        try:

            response = requests.post(setup1_url, headers=headers, data=body_str, verify=False)
            if response.status_code != 200:
                logger.error(
                    f"【获取用户信息】：用户{self.user_name}，登录失败！！状态码：{response.status_code}")
                return None

            ret_json = response.json()
            rsp_code = ret_json.get("rspCode")
            if rsp_code == "0000":
                logger.info(f"【获取用户信息】：用户{self.user_name}，登录成功！！！")
                token = ret_json.get("token")
                return token
            else:
                logger.error(f"【获取用户信息】：用户{self.user_name}，登录返回结果错误！！结果：{ret_json}")
                return None

        except Exception as e:
            logger.error(f"【获取用户信息】：用户{self.user_name}，请求异常：{e}")


def monitor_flight_change(platform: str, user_name: str, token: str, proxies=None):
    url = f"https://atrip-api.atriptech.com/event/pagedQuery"

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "referer": "https://atriptech.com",
        "Content-Type": "application/json",
        "Token": token

    }

    body_json = {"eventStatus": ["0"], "pageIndex": 1, "pageSize": 10}

    response = requests.post(url, headers=headers, json=body_json, proxies=proxies, verify=False)
    status_code = response.status_code
    ret_str = response.text
    if status_code != 200:
        logger.error(f"【{platform}】监控航变数据。返回状态码不正确！！ 用户名：{user_name}，status_codee={status_code}！！！！")
        if "Illegal Access" in ret_str:
            logger.error(f"【{platform}】监控航变数据。用户名：{user_name}，登陆失效，请重新登录！！！！")
            return "login again"

    if 'token invalid' in ret_str:
        logger.error(f"【{platform}】监控航变数据。用户名：{user_name}，登陆失效，请重新登录！！！！")
        return "login again"


    ret_json = response.json()
    ret_code = ret_json.get("code", 0)
    if ret_code != 200:
        logger.error(f"【{platform}】监控航变数据。用户名：{user_name}，返回结果错误！！结果：{ret_code}")
        return None

    total = ret_json.get("data", {}).get("total", 0)
    list = ret_json.get("data", {}).get("records", [])
    logger.info(f"【{platform}】监控航变数据。用户名：{user_name}，返回总数据量：{total}")
    return list


def login(user_name, password):
    """
    登录atlas，获取token
    :param user_name: 用户名
    :param password: 密码
    :return: token字符串，失败返回None
    """
    entity = Entity(user_name, password)
    token = entity.loginPortocol()
    if token is None:
        logger.info(f"账户：{user_name} 登录失败！！")
    else:
        logger.info(f"账户：{user_name} 登录成功！！，token：{token}")
    return token


if __name__ == '__main__':
    current_date = datetime.now().strftime("%Y-%m-%d")
