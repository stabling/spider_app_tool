import hashlib
from datetime import datetime
import requests
from dateutil.relativedelta import relativedelta
from apps.utils.loggings import web_app_log as logger

BASE_URL = "https://b2b.meiya.com/"


class Entity(object):
    def __init__(self, user_name, pwd):
        self.user_name = user_name
        self.pwd = pwd
        # 创建 MD5 对象
        self.md5_hash = hashlib.md5()

    def loginPortocol(self):
        logger.info(f"美亚协议登录开始!!")
        url = BASE_URL + "/SystemService/AgentLogin"
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36",
            "Referer": "https://b2bv2.meiya.com/",
            "Origin": "https://b2bv2.meiya.com",
            "Content-Type": "application/json",
        }

        body_json = {"UserName": self.user_name, "Password": self.pwd, "IsSavePwd": True, "LoginMethod": 0,
                     "IsVue": True}
        try:

            response = requests.post(url, headers=headers, json=body_json, verify=False)
            if response.status_code != 200:
                logger.error(
                    f"【用户登录】：用户{self.user_name}，登录失败！！状态码：{response.status_code}")
                return None

            ret_json = response.json()
            rsp_code = ret_json.get("Code")
            if rsp_code == 20000:
                cookies = response.cookies
                # 将所有cookie组合成一个token字符串
                token = "; ".join([f"{name}={value}" for name, value in cookies.items()])
                logger.info(f"【用户登录】：用户{self.user_name}，登录成功！！！token={token}")
                return token
            else:
                logger.error(f"【用户登录】：用户{self.user_name}，登录返回结果错误！！结果：{ret_json}")
                return None

        except Exception as e:
            logger.error(f"【用户登录】：用户{self.user_name}，请求异常：{e}")


def monitor_flight_change(platform: str, user_name: str, token: str, proxies=None):
    url = BASE_URL + "/OrderService/QueryVoyageChangeLibrary"
    # 获取当前日期
    current_date = datetime.now()
    one_year_ago = current_date - relativedelta(years=1)
    formatted_date = one_year_ago.strftime("%Y-%m-%d")

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "Referer": "https://b2bv2.meiya.com/",
        "Origin": "https://b2bv2.meiya.com",
        "Content-Type": "application/json",
        "cookie": token
    }

    ##获取

    body_json = {"object_data": {"CreateTimeBegin": formatted_date, "CreateTimeEnd": "", "PNR": "", "OrderId": "",
                                 "ProductSubType": "-1", "Status": "0", "PageIndex": 1, "PageSize": 15}}

    response = requests.post(url, headers=headers, json=body_json, proxies=proxies, verify=False)
    ret_str = response.text

    if '用户已经退出' in ret_str:
        logger.error(f"【{platform}】监控航变数据。用户名：{user_name}，登陆失效，请重新登录！！！！")
        return "login again"

    ret_json = response.json()
    ret_code = ret_json.get("code", "")
    if ret_code != "20000":
        logger.error(f"【{platform}】监控航变数据。用户名：{user_name}，返回结果错误！！结果：{ret_code}")
        return None

    total = ret_json.get("detail", {}).get("ResultCount", 0)
    list = ret_json.get("detail", {}).get("Models", [])
    logger.info(f"【{platform}】监控航变数据。用户名：{user_name}，返回总数据量：{total}")
    return list


def login(user_name, password):
    """
    登录美亚，获取token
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
