import json
import time
from apps.utils.loggings import Logger
from curl_cffi import requests
# import requests
import re
logger = Logger('web_app', 'logs')
session = requests.Session()
session.impersonate = "chrome131"
# session.proxies = {"https": "http://127.0.0.1:9000", "http": "http://127.0.0.1:9000"}
session.verify = False


def send_text(sabre_prodatk, cmd):
    headers = {
        "accept": "application/json",
        "accept-language": "zh-CN,zh;q=0.9",
        "application-id": "SWS1:SBR-SRWWEB:336767046f",
        "authorization": f"Bearer {sabre_prodatk}",
        "cache-control": "no-cache",
        "content-type": "application/json; charset=UTF-8",
        "origin": "https://srw.sabre.com",
        "pragma": "no-cache",
        "priority": "u=1, i",
        "referer": "https://srw.sabre.com/",
        "sec-ch-ua": "\"Chromium\";v=\"146\", \"Not-A.Brand\";v=\"24\", \"Google Chrome\";v=\"146\"",
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": "\"Windows\"",
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-site",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36"
    }
    url = "https://api.platform.sabre.com/v129/srs/ptn/srs2web"
    params = {
        "Service": "SRS2Desktop:ExecuteCommandFlow:2.0.0",
        "_cmd": ""
    }
    data = {
        "d.CommandFlow": {
            "d.Command": cmd,
            "d.Data": [],
            "d.ConversationId": "_0_10447675381313315",
            "d.MsgId": "_0_10447675381313315",
            "d.ConvId": "_0_8414774959898079",
            "d.Preference": [
                {
                    "@secureInd": "true",
                    "d.Name": "skipPromoSpotsProcessing",
                    "d.Value": "true"
                },
                {
                    "@secureInd": "true",
                    "d.Name": "structureOnly",
                    "d.Value": "false"
                },
                {
                    "@secureInd": "true",
                    "d.Name": "textOnly",
                    "d.Value": "false"
                },
                {
                    "@secureInd": "true",
                    "d.Name": "remoteSilentRequest",
                    "d.Value": "true"
                },
                {
                    "@secureInd": "true",
                    "d.Name": "remoteSilentResponse",
                    "d.Value": "true"
                },
                {
                    "@secureInd": "true",
                    "d.Name": "executionSource",
                    "d.Value": "UNKNOWN"
                },
                {
                    "@secureInd": "true",
                    "d.Name": "scriptTaskSupported",
                    "d.Value": "true"
                },
                {
                    "@secureInd": "true",
                    "d.Name": "registeredExtensionPoints",
                    "d.Value": "dynamo.pnr.end:beforeEndCommand"
                }
            ],
            "d.RequestContext": {
                "d.Module": "sabre-ngv-settings-common"
            },
            "d.FlowResults": {
                "d.Error": [],
                "o.ExtensionPoint_Summary": {}
            },
            "d.SessionContext": {
                "d.atk": sabre_prodatk,
                "d.CurrentArea": "a"
            }
        }
    }
    data = json.dumps(data, separators=(',', ':'))
    response = session.post(url, headers=headers, params=params, data=data)
    ret_json = response.json()
    print(ret_json)
    return ret_json


# Sabre 登录配置
SABRE_LOGIN_CONFIG = {
    "userId": "2299",
    "password": "hzc19901",
    "group": "V2X8",
    "siteId": "default",
    "secret": "LBN4PDFIQQ2GFIAA"  # OTP 密钥
}

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
    "Accept-Encoding": "gzip, deflate, br, zstd",
    "sec-ch-ua": "\"Chromium\";v=\"148\", \"Google Chrome\";v=\"148\", \"Not/A)Brand\";v=\"99\"",
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": "\"Windows\"",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-User": "?1",
    "Sec-Fetch-Dest": "document",
    "Accept-Language": "zh-CN,zh;q=0.9"
}

url = "https://srw.sabre.com/26.4.10/"
params = {
    "ts": "54fa615-srse"
}
session.get(url, headers=headers, params=params)


url = "https://accounts.havail.sabre.com/login/agent"
params = {
    "goto": "https://srw.sabre.com/login/login.html?ts=54fa615-srse",
    "force": "true",
    "useKopis": "true"
}
response = session.get(url, headers=headers, params=params)

# 解析返回的 text 获取_csrf 的值
csrf_pattern = r'<input\s+type="hidden"\s+name="_csrf"\s+value="([^"]*)"'
csrf_match = re.search(csrf_pattern, response.text)
csrf_token = ""
if csrf_match:
    csrf_token = csrf_match.group(1)
    logger.info(f"【Sabre 登录】获取到 CSRF Token: {csrf_token}")
else:
    logger.error("【Sabre 登录】未找到 _csrf 值")
    exit(1)

url = "https://accounts.havail.sabre.com/login"
data = {
    "_csrf": csrf_token,
    "goto": "https://srw.sabre.com/login/login.html?ts=54fa615-srse",
    "RelayState": "",
    "siteId": SABRE_LOGIN_CONFIG["siteId"],
    "view": "agent",
    "mfaEnroll": "false",
    "userId": SABRE_LOGIN_CONFIG["userId"],
    "password": SABRE_LOGIN_CONFIG["password"],
    "group": SABRE_LOGIN_CONFIG["group"]
}

response = session.post(url, data=data)

redirect_url_pattern = r'<input\s+type="hidden"\s+value="([^"]+)"\s+name="mfaSuccessUri"'
redirect_url_match = re.search(redirect_url_pattern, response.text)
redirect_url = ""
if redirect_url_match:
    redirect_url = redirect_url_match.group(1)
    logger.info(f"【Sabre 登录】获取到 Redirect URL: {redirect_url}")
else:
    logger.error("【Sabre 登录】未找到 redirectUrl")
    exit(1)

replace_redirect_url = redirect_url.replace(" ", "%20")
replace_redirect_url = replace_redirect_url.replace("&amp;", "&")

# 步骤 3: 访问 redirectUrl 获取 id_token 和 access_token
response = session.get(replace_redirect_url, allow_redirects=False)
if response.status_code != 302:
    logger.error(f"【Sabre 登录】未收到 302 重定向响应，状态码：{response.status_code}")
    exit(1)