import hashlib
import time

import requests
from apps.utils.loggings import web_app_log as logger
from apps.ddddocr.services import OCRService

# 确保 brotli 支持
try:
    import brotli

    BROTLI_SUPPORTED = True
except ImportError:
    BROTLI_SUPPORTED = False
    logger.warning("Brotli compression not supported. Install brotlipy for full support.")

###setup2 识别验证码
ocr = OCRService().get_ocr()


def get_pinzan_ip(is_ret_api_proxy=True):
    api_url = "https://service.ipzan.com/core-extract?num=1&no=20221108701285459876&minute=3&format=json&repeat=1&protocol=1&pool=ordinary&mode=auth&secret=htloqffvqtq1tdo"
    retJson = requests.get(api_url).json()
    code = retJson["code"]
    if code == 0:

        ip = retJson["data"]["list"][0]["ip"]
        port = retJson["data"]["list"][0]["port"]
        account = retJson["data"]["list"][0]["account"]
        password = retJson["data"]["list"][0]["password"]

        if is_ret_api_proxy:
            proxies = {
                "http": "http://{}:{}@{}:{}".format(account, password, ip, port),
                "https": "http://{}:{}@{}:{}".format(account, password, ip, port)
            }
        else:
            proxies = {"url": f"http://{ip}:{port}", "username": account, "password": password}
        logger.info(f"获取品赞代理ip成功！！proxies={proxies}")
        return proxies
    else:
        logger.error("获取品赞代理ip失败！！")
        return None


def login():
    session = requests.Session()

    proxy_dict = get_pinzan_ip()

    # requests 不支持zstd 需要去掉
    # "Accept-Encoding": "gzip, deflate, br, zstd",

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Content-Length": "0",
        "sec-ch-ua-platform": "\"Windows\"",
        "X-Requested-With": "XMLHttpRequest",
        "sec-ch-ua": "\"Chromium\";v=\"134\", \"Not:A-Brand\";v=\"24\", \"Google Chrome\";v=\"134\"",
        "sec-ch-ua-mobile": "?0",
        "Origin": "https://map.variflight.com",
        "Sec-Fetch-Site": "same-origin",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Dest": "empty",
        "Referer": "https://map.variflight.com/",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "Accept-Language": "zh-CN,zh;q=0.9"
    }

    # 只有在支持 brotli 的情况下才明确指定编码
    if BROTLI_SUPPORTED:
        headers["Accept-Encoding"] = "gzip, deflate, br"
    else:
        headers["Accept-Encoding"] = "gzip, deflate"
    cookie_url = "https://map.variflight.com/public/cacm"
    params = {
        "@t": "xAPT"
    }
    response = session.post(cookie_url, headers=headers, proxies=proxy_dict, params=params, verify=False)
    cookies = response.cookies
    logger.info(f"【获取cookies】cookies={cookies}")

    ## 调用接口获取到验证码
    captcha_url = "https://map.variflight.com/public/getCaptcha?_@=login"

    valid_code = ""
    captcha_response = session.get(captcha_url, headers=headers, proxies=proxy_dict, verify=False)
    captcha_code = captcha_response.status_code
    if captcha_code == 200:
        logger.info("获取验证码成功！！")
        ##调用验证码识别接口
        valid_code = ocr.classification(captcha_response.content)

        if len(valid_code) != 4:
            logger.error(f"【识别验证码】验证码识别错误，识别长度不正确！！ valid_code={valid_code}")
        else:
            logger.info(f"【识别验证码】识别成功！！验证码：{valid_code}")

    ##从cookie中获取PHPSESSID 放到headers中的Authorization
    phpsessid = cookies.get('PHPSESSID')
    if phpsessid:
        headers['Authorization'] = phpsessid
        logger.info(f"已将PHPSESSID添加到Authorization头部: {phpsessid}")
    else:
        logger.warning("未找到PHPSESSID cookie")

    login_url = "https://map.variflight.com/public/login"
    data = {
        "urNPE": "q1307405258",
        "ur05": "hzc123456",
        "yzm": valid_code
    }
    login_response = session.post(login_url, headers=headers, data=data, proxies=proxy_dict, verify=False)

    # 解析登录响应
    try:
        response_json = login_response.json()
        logger.info(f"登录响应: {response_json}")

        if response_json.get('code') == 150:
            logger.info("登录成功")
            # 可以在这里继续后续操作
        else:
            logger.error(f"登录失败: {response_json.get('msg', '未知错误')}")
    except Exception as e:
        logger.error(f"解析登录响应失败: {str(e)}")
        logger.error(f"原始响应内容: {login_response.text}")


def build_query_string(obj, encode=False, separator="&"):
    """
    将字典转换为查询字符串

    Args:
        obj: 字典对象
        encode: 是否对值进行URL编码，默认False
        separator: 分隔符，默认"&"

    Returns:
        排序后的查询字符串
    """
    params = []
    for key in obj:
        value = obj[key]
        if value is None:
            param_value = ""
        elif encode:
            param_value = str(value)  # urlencode会自动处理编码
        else:
            param_value = str(value)
        params.append((key, param_value))

    # 按key排序
    params.sort(key=lambda x: x[0])

    # 使用指定的分隔符连接
    return separator.join(f"{k}={v}" for k, v in params)


def md5_encrypt(text):
    """
    对文本进行MD5加密

    Args:
        text: 需要加密的文本

    Returns:
        MD5加密后的32位小写字符串
    """
    md5 = hashlib.md5()
    md5.update(text.encode('utf-8'))
    return md5.hexdigest().upper()


def get_sign(url, params):
    if "https://app.variflight.com/weixinapp" in url:
        sign_str = "wyXFqCl7uOwkvuha4ZkDlJczXV5NR2Bw"
    else:
        sign_str = "7tFwVBF3LCAKPFg4HuzA2QoKDco4Rss5"

    # 不编码
    result1 = build_query_string(params, encode=False)
    # 对排序后的结果进行MD5加密
    md5_result = md5_encrypt(result1)
    md5_source = md5_result + sign_str
    md5_result2 = md5_encrypt(md5_source)
    return md5_result2


def login_By_code():
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36 MicroMessenger/7.0.20.1781(0x6700143B) NetType/WIFI MiniProgramEnv/Windows WindowsWechat/WMPF WindowsWechat(0x63090a13) UnifiedPCWindowsWechat(0xf254101e) XWEB/19027",
        "App-Code": "variflight",
        "xweb_xhr": "1",
        "Content-Type": "application/x-www-form-urlencoded",
        "Sec-Fetch-Site": "cross-site",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Dest": "empty",
        "Referer": "https://servicewechat.com/wx1c1b6e46a5b0cbab/286/page-frame.html",
        "Accept-Language": "zh-CN,zh;q=0.9"
    }
    url = "https://app.variflight.com/weixinapp/user/loginByCode"
    timestamp = int(time.time() * 1000)
    params = {
        "code": "0c3MXF0w3an1T634y94w395KkH0MXF0x",
        "uversion": "1",
        "version": "5.9.0",
        "timestamp": timestamp,
    }
    signature = get_sign(url, params)
    params["signature"] = signature

    response = requests.get(url, headers=headers, params=params)

    print(response.text)
    print(response)

def search_flight_info(date, fnum,session_key):
    ret_data = None

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36 MicroMessenger/7.0.20.1781(0x6700143B) NetType/WIFI MiniProgramEnv/Windows WindowsWechat/WMPF WindowsWechat(0x63090a13) UnifiedPCWindowsWechat(0xf254173b) XWEB/19027",
        "App-Code": "variflight",
        "xweb_xhr": "1",
        "Content-Type": "application/x-www-form-urlencoded",
        "Sec-Fetch-Site": "cross-site",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Dest": "empty",
        "Referer": "https://servicewechat.com/wx1c1b6e46a5b0cbab/286/page-frame.html",
        "Accept-Language": "zh-CN,zh;q=0.9"
    }
    url = "https://app.variflight.com/weixinapp/flight/search"

    timestamp = int(time.time() * 1000)

    params = {
        "date": date,
        "search_date": "",
        "fnum": fnum,
        "uversion": "1",
        "throw404": "true",
        "forceAirportCode": "",
        "brand": "microsoft",
        "system": "Windows 11 x64",
        "model": "microsoft",
        "platform": "windows",
        "deviceVersion": "Windows 11 x64",
        "deviceType": "microsoft",
        "uid": "159638357",
        "unionId": "ok6JOuLWJEoL0v_V_jIo7w9Zdqlc",
        "openId": "oyHr50JxMzedjtnFQ7HAcpKmnkYA",
        "openid": "oyHr50JxMzedjtnFQ7HAcpKmnkYA",
        "deviceID": "ok6JOuLWJEoL0v_V_jIo7w9Zdqlc",
        "sessionKey": session_key,
        "appKey": "J8wNX5ts",
        "version": "5.9.0",
        "timestamp": timestamp,
    }

    # params = {
    #     "openId": "oyHr50JxMzedjtnFQ7HAcpKmnkYA",
    #     "sessionKey": "122f5f23bf1673f6bf72286aff6e871e1776225956",
    #     "unionId": "ok6JOuLWJEoL0v_V_jIo7w9Zdqlc",
    #     "expires_in": "7200",
    #     "openid": "oyHr50JxMzedjtnFQ7HAcpKmnkYA",
    #     "unionid": "ok6JOuLWJEoL0v_V_jIo7w9Zdqlc",
    #     "vipLevel": "0",
    #     "uid": "159638357",
    #     "nickName": "",
    #     "avatarUrl": "",
    #     "isProPlus": "-1",
    #     "version": "5.9.0",
    #     "timestamp": "1776225994670",
    #     "signature": "9ADC9A82ED1B690651254D8135F483F9"
    # }

    signature = get_sign(url, params)
    params["signature"] = signature

    response = requests.get(url, headers=headers, params=params)
    status_code = response.status_code
    if status_code != 200:
        logger.info(f"请求失败。状态码：{status_code}")
        return ret_data


    ret_json = response.json()
    logger.info(f"查询航线返回数据：{ret_json}")
    code = ret_json.get("code", -1)
    if code != 0:
        logger.info(f"请求失败。错误码：{code}")
        return ret_data

    # 解析数据
    data = ret_json.get("data", {})
    count = data.get("count", 0)
    date = data.get("date", "")
    flight_list = data.get("flightList", [])

    logger.info(f"日期: {date},总数: {count},航班列表数量: {len(flight_list)}")


    # 遍历航班列表
    for idx, flight_group in enumerate(flight_list):
        logger.info(f"\n--- 航班组 {idx + 1} ---")
        if not flight_group:
            logger.info("  无航班信息")
            continue

        for flight_idx, flight in enumerate(flight_group):
            logger.info(f"    航班号: {flight.get('flightNumber', 'N/A')}")
            logger.info(f"    航空公司: {flight.get('airlinesName', 'N/A')}")
            logger.info(f"    出发地: {flight.get('departure', 'N/A')} ({flight.get('departureCode', 'N/A')})")
            logger.info(f"    到达地: {flight.get('arrival', 'N/A')} ({flight.get('arrivalCode', 'N/A')})")
            logger.info(f"    出发机场: {flight.get('depAirport', 'N/A')}")
            logger.info(f"    到达机场: {flight.get('arrAirport', 'N/A')}")

            # 处理时间信息
            departure_plan = flight.get('departurePlanTimestamp2', [])
            arrival_plan = flight.get('arrivalPlanTimestamp', [])
            if departure_plan and len(departure_plan) >= 2:
                logger.info(f"    计划出发时间: {departure_plan[0]} {departure_plan[1]}")
            if arrival_plan and len(arrival_plan) >= 2:
                logger.info(f"    计划到达时间: {arrival_plan[0]} {arrival_plan[1]}")

            logger.info(f"    航班状态: {flight.get('flightStatus', 'N/A')}")
            logger.info(f"    是否共享航班: {'是' if flight.get('isShare', 0) == 1 else '否'}")
            logger.info(f"    是否经停: {'是' if flight.get('isStop', 0) == 1 else '否'}")
            logger.info(f"    机型服务: {flight.get('fserviceTip', 'N/A')}")

    return data


if __name__ == '__main__':
    # date = "2026-04-15"
    # fnum = "TK1036"
    # search_flight_info(date, fnum)
    login_By_code()
