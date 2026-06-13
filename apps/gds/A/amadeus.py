import json
import re
import time
import pyotp
from curl_cffi import requests
from parsel import Selector

from apps.entity.refund_order import FlightSegment, NoRefundTaxItem
from apps.utils.loggings import Logger
from apps.utils.redis_util import RedisClient

logger = Logger('web_app', 'logs')

# 全局变量存储 token
AMADEUS_JSESSIONID = None
AMADEUS_FLOWEXKEY = None
AMADEUS_SITE = None
LAST_LOGIN_TIME = None

# Redis key 配置
AMADEUS_TOKEN_REDIS_KEY = "amadeus:prodtk:token"
AMADEUS_TOKEN_EXPIRE_SECONDS = 3 * 60 * 60  # 3 小时

# 月份英文缩写映射到中文
month_map = {
    'JAN': '1 月', 'FEB': '2 月', 'MAR': '3 月', 'APR': '4 月',
    'MAY': '5 月', 'JUN': '6 月', 'JUL': '7 月', 'AUG': '8 月',
    'SEP': '9 月', 'OCT': '10 月', 'NOV': '11 月', 'DEC': '12 月'
}

# Amadeus 登录配置
AMADEUS_LOGIN_CONFIG = {
    "userAlias": "HUANG.ZHICHAO",
    "password": "Hzc@123123456",
    "officeId": "BJSCC21L1",
    "secret": "JFRXEULYIF4S25TYJNLWILL2MNYECMLI"  # OTP 密钥
}


def get_OTP(secret):
    """生成 OTP 验证码"""
    totp = pyotp.TOTP(secret)
    return totp.now()


class AmadeusHandler:
    """Amadeus GDS 操作处理器"""

    def __init__(self, userAlias="", password="", officeId="", secret=""):
        self.userAlias = userAlias or AMADEUS_LOGIN_CONFIG["userAlias"]
        self.officeId = officeId or AMADEUS_LOGIN_CONFIG["officeId"]
        self.password = password or AMADEUS_LOGIN_CONFIG["password"]
        self.secret = secret or AMADEUS_LOGIN_CONFIG["secret"]
        self.session = requests.Session(impersonate="chrome131")
        self.session.verify = False
        # self.session.proxies = {
        #     "http": "http://127.0.0.1:9000",
        #     "https": "http://127.0.0.1:9000"
        # }
        self.userAgent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20101 Firefox/126.0"

    def save_cookies(self, jsessionid, flowExKey, site):
        """保存 cookies 到 Redis"""
        try:
            redis_client = RedisClient.instance()
            redis_client.set_value(
                f"cookies:GDS:amadeus:{self.userAlias}",
                json.dumps({
                    "cookies": self.session.cookies.get_dict(domain="www.booking7.sellingplatformconnect.amadeus.com"),
                    "jsessionid": jsessionid,
                    "flowExKey": flowExKey,
                    "site": site
                }),
                ex=AMADEUS_TOKEN_EXPIRE_SECONDS
            )
            # logger.info(f"【Amadeus】已保存 cookies 到 Redis.jsessionid={jsessionid}")
        except Exception as e:
            logger.error(f"【Amadeus】保存 cookies 失败：{str(e)}")

    def login(self):
        """
        Amadeus GDS 登录流程
        Returns:
            bool: 登录是否成功
        """
        global AMADEUS_JSESSIONID, AMADEUS_FLOWEXKEY, AMADEUS_SITE, LAST_LOGIN_TIME

        try:
            logger.info("【Amadeus 登录】开始执行登录流程...")
            # 重置 session
            self.session = requests.Session(impersonate="chrome131")
            # self.session.proxies = {"https": "http://127.0.0.1:9000", "http": "http://127.0.0.1:9000"}
            self.session.verify = False

            # 步骤 1: 访问登录页面
            self.session.get(
                "https://www.sellingplatformconnect.amadeus.com/login",
                headers={
                    "User-Agent": self.userAgent,
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
                    "Accept-Language": "zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2",
                    "Connection": "keep-alive",
                    "Upgrade-Insecure-Requests": "1",
                    "Priority": "u=1",
                    "Pragma": "no-cache",
                    "Cache-Control": "no-cache",
                    "TE": "trailers",
                }
            )

            # 步骤 2: 获取配置 Token
            response = self.session.post(
                "https://www.sellingplatformconnect.amadeus.com/app_seco_login/apfplus/modules/newlogin/buildConfigToken?SITE=LOGINURL&LANGUAGE=CN&e=j",
                headers={
                    "accept": "application/json, text/plain, */*",
                    "accept-language": "zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7",
                    "cache-control": "no-cache",
                    "content-type": "application/x-www-form-urlencoded; charset=UTF-8",
                    "origin": "https://www.sellingplatformconnect.amadeus.com",
                    "pragma": "no-cache",
                    "priority": "u=1, i",
                    "referer": "https://www.sellingplatformconnect.amadeus.com/login",
                    "user-agent": self.userAgent
                },
                data={
                    "data": '{"isMobile":false,"onSupportMode":null,"baseUri":"https://www.sellingplatformconnect.amadeus.com/login"}'
                }
            )

            CDATA = re.findall(r"<data><!\[CDATA\[(.*?)\]\]", response.text, re.S)[0]
            result = json.loads(CDATA.strip())
            nonce = result["model"]["nonce"]
            configuration_token = result["model"]["token"]
            logger.info(f"【Amadeus 登录】获取到 nonce={nonce},configuration_token={configuration_token}")

            # 步骤 3: 初始化认证
            self.session.post(
                "https://www.accounts.sellingplatformconnect.amadeus.com/LoginService/services/rs/auth2.0/initWithConfig",
                params={
                    'service': 'SECO',
                    'nonce': nonce,
                },
                headers={
                    'User-Agent': self.userAgent,
                    'Accept': 'application/json, text/plain, */*',
                    'Content-Type': 'application/json; application/json; charset=UTF-8',
                    'sec-ch-ua-platform': '"Windows"',
                    'sec-ch-ua': '"Not A(Brand";v="8", "Chromium";v="132", "Google Chrome";v="132"',
                    'sec-ch-ua-mobile': '?0',
                    'origin': 'https://www.sellingplatformconnect.amadeus.com',
                    'sec-fetch-site': 'same-site',
                    'sec-fetch-mode': 'cors',
                    'sec-fetch-dest': 'empty',
                    'referer': 'https://www.sellingplatformconnect.amadeus.com/',
                    'accept-language': 'zh-HK,en;q=0.9,zh;q=0.8,zh-TW;q=0.7',
                    'priority': 'u=1, i',
                },
                json={
                    'configurationToken': configuration_token
                }
            )

            # 步骤 4: 提交用户信息
            data = {
                "configurationToken": configuration_token,
                "officeId": self.officeId,
                "userAlias": self.userAlias,
                "language": "zh_cn",
                "authMode": "HOS"
            }
            data = json.dumps(data, separators=(',', ':'))
            resp = self.session.post(
                "https://www.accounts.sellingplatformconnect.amadeus.com/LoginService/services/rs/auth2.0/identify",
                params={
                    "service": "SECO",
                    "nonce": nonce
                },
                headers={
                    "User-Agent": self.userAgent,
                    "Accept": "application/json, text/plain, */*",
                    "Accept-Language": "zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2",
                    "Accept-Encoding": "gzip, deflate, br, zstd",
                    "Referer": "https://www.sellingplatformconnect.amadeus.com/",
                    "Content-Type": "application/json; charset=UTF-8",
                    "Origin": "https://www.sellingplatformconnect.amadeus.com",
                    "Connection": "keep-alive",
                    "Sec-Fetch-Dest": "empty",
                    "Sec-Fetch-Mode": "cors",
                    "Sec-Fetch-Site": "same-site",
                    "Priority": "u=1",
                    "Pragma": "no-cache",
                    "Cache-Control": "no-cache",
                    "TE": "trailers"
                },
                data=data
            )
            result = resp.json()

            if not result["authenticationFactors"]:
                logger.error("【Amadeus 登录】用户名密码验证失败！")
                return False
            elif "OTP" in result["authenticationFactors"]:
                logger.error("【Amadeus 登录】设备需验证！")
                return False
            else:
                # 步骤 5: 提交密码和 OTP
                timeBasedOtp = get_OTP(self.secret)
                accessToken = result["accessToken"]
                resp = self.session.post(
                    "https://www.accounts.sellingplatformconnect.amadeus.com/LoginService/services/rs/auth2.0/authenticate",
                    params={
                        "service": "SECO",
                        "nonce": nonce
                    },
                    headers={
                        "User-Agent": self.userAgent,
                        "Accept": "application/json, text/plain, */*",
                        "Accept-Language": "zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2",
                        "Accept-Encoding": "gzip, deflate, br, zstd",
                        "Referer": "https://www.sellingplatformconnect.amadeus.com/",
                        "Content-Type": "application/json; charset=UTF-8",
                        "Origin": "https://www.sellingplatformconnect.amadeus.com",
                        "Sec-Fetch-Dest": "empty",
                        "Sec-Fetch-Mode": "cors",
                        "Sec-Fetch-Site": "same-site",
                        "Pragma": "no-cache",
                        "Cache-Control": "no-cache",
                        "TE": "trailers"
                    },
                    json={
                        "configurationToken": configuration_token,
                        "accessToken": accessToken,
                        "authenticationFactors": {
                            "password": self.password,
                            "uba": "{}",
                            "timeBasedOtp": timeBasedOtp
                        },
                        "language": "zh_cn",
                        "authMode": "HOS"
                    }
                )
                result = resp.json()

                # 如果认证失败，尝试强制登录
                if result["responseStatus"]:
                    logger.error(result["responseStatus"][0]["message"])
                    return

                if "idToken" not in result:
                    logger.warning(f"【Amadeus 登录】首次认证失败，尝试强制登录")
                    accessToken = result["accessToken"]
                    resp = self.session.post(
                        "https://www.accounts.sellingplatformconnect.amadeus.com/LoginService/services/rs/auth2.0/authenticate",
                        params={
                            "service": "SECO",
                            "nonce": nonce
                        },
                        headers={
                            "User-Agent": self.userAgent,
                            "Accept": "application/json, text/plain, */*",
                            "Accept-Language": "zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2",
                            "Accept-Encoding": "gzip, deflate, br, zstd",
                            "Referer": "https://www.sellingplatformconnect.amadeus.com/",
                            "Content-Type": "application/json; charset=UTF-8",
                            "Origin": "https://www.sellingplatformconnect.amadeus.com",
                            "Connection": "keep-alive",
                            "Sec-Fetch-Dest": "empty",
                            "Sec-Fetch-Mode": "cors",
                            "Sec-Fetch-Site": "same-site",
                            "Pragma": "no-cache",
                            "Cache-Control": "no-cache",
                            "TE": "trailers"
                        },
                        json={
                            "configurationToken": configuration_token,
                            "accessToken": accessToken,
                            "authenticationFactors": {
                                "uba": "{}",
                                "timeBasedOtp": timeBasedOtp
                            },
                            "forceSignIn": True,
                            "language": "zh_cn",
                            "authMode": "HOS"
                        }
                    )
                    result = resp.json()
                    if result["responseStatus"]:
                        return

                idToken = result["idToken"]
                accessToken = result["accessToken"]
                logger.info(f"【Amadeus 登录】获取到 ID Token 和 Access Token")

                # 步骤 6: 重定向到 Booking Farm
                data = {
                    "accessToken": accessToken,
                    "idToken": idToken,
                    "nonce": nonce
                }
                resp = self.session.post(
                    url="https://www.sellingplatformconnect.amadeus.com/app_seco_login/apfplus/modules/newlogin/redirectBookingFarm",
                    params={
                        "SITE": "LOGINURL",
                        "LANGUAGE": "CN",
                        "e": "j"
                    },
                    headers={
                        "User-Agent": self.userAgent,
                        "Accept": "application/json, text/plain, */*",
                        "Accept-Language": "zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2",
                        "Accept-Encoding": "gzip, deflate, br, zstd",
                        "Referer": "https://www.sellingplatformconnect.amadeus.com/login/?event=LOGIN_LOGOUT",
                        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                        "Origin": "https://www.sellingplatformconnect.amadeus.com",
                        "Connection": "keep-alive",
                        "Sec-Fetch-Dest": "empty",
                        "Sec-Fetch-Mode": "cors",
                        "Sec-Fetch-Site": "same-origin",
                        "Pragma": "no-cache",
                        "Cache-Control": "no-cache",
                        "TE": "trailers"
                    },
                    data={
                        "data": json.dumps(data, separators=(',', ':'))
                    }
                )

                # 步骤 7: 登录到 Booking7 平台
                is_ok = False
                for _ in range(10):
                    resp = self.session.post(
                        url="https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login",
                        headers={
                            "Host": "www.booking7.sellingplatformconnect.amadeus.com",
                            "user-agent": self.userAgent,
                            "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
                            "accept-language": "zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2",
                            "referer": "https://www.sellingplatformconnect.amadeus.com/",
                            "content-type": "application/x-www-form-urlencoded",
                            "origin": "https://www.sellingplatformconnect.amadeus.com",
                            "upgrade-insecure-requests": "1",
                            "sec-fetch-dest": "document",
                            "sec-fetch-mode": "navigate",
                            "sec-fetch-site": "same-site",
                            "sec-fetch-user": "?1",
                            "priority": "u=1",
                            "pragma": "no-cache",
                            "cache-control": "no-cache",
                            "te": "trailers"
                        },
                        params={
                            "SITE": "LOGINURL",
                            "LANGUAGE": "CN",
                            "e": "j",
                        },
                        data={
                            "ACCESS_TOKEN": accessToken,
                            "ID_TOKEN": idToken,
                            "NONCE": nonce,
                            "ACTION": "UMSignInByAccessToken"
                        }
                    )
                    if "You don't have permission to access" in resp.text:
                        logger.warning("【Amadeus 登录】还没缓过来，等待 1 秒后重试")
                        time.sleep(1)
                        continue
                    else:
                        is_ok = True
                        break

                if not is_ok:
                    logger.error("【Amadeus 登录】登录失败，多次重试无效")
                    return False

                # 提取会话信息
                jsessionid = \
                    re.findall(r"aria\.modules\.RequestMgr\.session = \{id:'(.*?)',paramName:'jsessionId'}", resp.text)[
                        0]
                site = re.findall(r'"site":"(.*?)"', resp.text)[0]
                logger.info(f"【Amadeus 登录】获取到 JSessionID 和 Site")

                # 步骤 8: 创建主会话
                resp = self.session.post(
                    url=f"https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/view/sellweb_home;jsessionid={jsessionid}",
                    data={
                        "LANGUAGE": "CN",
                        "SITE": site,
                        "ACTION": "UMSignInByAccessToken",
                        "aria.panelId": "0"
                    },
                    headers={
                        "Host": "www.booking7.sellingplatformconnect.amadeus.com",
                        "user-agent": self.userAgent,
                        "accept": "*/*",
                        "accept-language": "zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2",
                        "referer": "https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login?SITE=LOGINURL&LANGUAGE=CN&e=j",
                        "x-requested-with": "XMLHttpRequest",
                        "content-type": "application/x-www-form-urlencoded; charset=UTF-8",
                        "origin": "https://www.booking7.sellingplatformconnect.amadeus.com",
                        "pragma": "no-cache",
                        "cache-control": "no-cache",
                    }
                )
                flowExKey = re.findall(r"flowExKey=(.*?)&", resp.text)[0]
                logger.info(f"【Amadeus 登录】获取到 FlowExKey")

                # 保存到全局变量
                AMADEUS_JSESSIONID = jsessionid
                AMADEUS_FLOWEXKEY = flowExKey
                AMADEUS_SITE = site
                LAST_LOGIN_TIME = time.time()

                # 保存到 Redis
                self.save_cookies(jsessionid, flowExKey, site)
                save_token_to_redis(jsessionid, flowExKey, site)
                logger.info(f"【Amadeus 登录】登录成功！")

            return True
        except Exception as e:
            logger.error(f"【Amadeus 登录】登录失败，异常：{str(e)}")
            return False

    def createWindow(self, jsessionid, site, targetOfficeId, retry=0, error=None):
        """创建新窗口"""
        if retry > 3:
            return {
                "status": 1,
                "msg": error
            }

        try:
            # 新开办公 ID
            response = self.session.post(
                f'https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apfplus/modules/multiofficedisplay/UMGetLSSAuthParameters;jsessionid={jsessionid}',
                params={
                    'LANGUAGE': 'CN',
                    'SITE': site,
                },
                headers={
                    'User-Agent': self.userAgent,
                    'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
                    'sec-ch-ua-platform': '"Windows"',
                    'x-requested-with': 'XMLHttpRequest',
                    'sec-ch-ua': '"Microsoft Edge";v="135", "Not-A.Brand";v="8", "Chromium";v="135"',
                    'dnt': '1',
                    'sec-ch-ua-mobile': '?0',
                    'origin': 'https://www.booking7.sellingplatformconnect.amadeus.com',
                    'sec-fetch-site': 'same-origin',
                    'sec-fetch-mode': 'cors',
                    'sec-fetch-dest': 'empty',
                    'referer': 'https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login?SITE=LOGINURL&LANGUAGE=CN&e=j',
                    'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6',
                    'priority': 'u=1, i',
                },
                data={
                    'data': '{"officeId":"' + targetOfficeId + '"}',
                },
            )

            if response.status_code == 403:
                logger.info("请求被拒绝。请刷新页面 1。")
                return {
                    "status": 2,
                    "msg": "请求被拒绝。请刷新页面 1。"
                }

            model = re.findall('"model":"(.*?)"', response.text)[0]

            resp = self.session.get(
                url="https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login?SITE=LOGINURL&LANGUAGE=CN&e=j" + model,
                headers={
                    'User-Agent': self.userAgent,
                    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
                    'sec-ch-ua': '"Microsoft Edge";v="135", "Not-A.Brand";v="8", "Chromium";v="135"',
                    'sec-ch-ua-mobile': '?0',
                    'sec-ch-ua-platform': '"Windows"',
                    'dnt': '1',
                    'upgrade-insecure-requests': '1',
                    'sec-fetch-site': 'same-origin',
                    'sec-fetch-mode': 'navigate',
                    'sec-fetch-user': '?1',
                    'sec-fetch-dest': 'document',
                    'referer': 'https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login?SITE=LOGINURL&LANGUAGE=CN&e=j',
                    'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6',
                    'priority': 'u=0, i',
                }
            )

            if not re.findall(r"aria\.modules\.RequestMgr\.session = \{id:'(.*?)',paramName:'jsessionId'}", resp.text):
                logger.info("请求被拒绝。请刷新页面 2。")
                return {
                    "status": 2,
                    "msg": "请求被拒绝。请刷新页面 2。"
                }

            target_jsessionid = \
                re.findall(r"aria\.modules\.RequestMgr\.session = \{id:'(.*?)',paramName:'jsessionId'}", resp.text)[0]
            target_site = re.findall(r'"site":"(.*?)"', resp.text)[0]

            resp = self.session.post(
                url=f"https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/view/sellweb_home;jsessionid={target_jsessionid}",
                data={
                    "LANGUAGE": "CN",
                    "SITE": target_site,
                    "ACTION": "UMSignInByAccessToken",
                    "aria.panelId": "1"
                },
                headers={
                    "Host": "www.booking7.sellingplatformconnect.amadeus.com",
                    "user-agent": self.userAgent,
                    "accept": "*/*",
                    "accept-language": "zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2",
                    "referer": "https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login?SITE=LOGINURL&LANGUAGE=CN&e=j",
                    "x-requested-with": "XMLHttpRequest",
                    "content-type": "application/x-www-form-urlencoded; charset=UTF-8",
                    "origin": "https://www.booking7.sellingplatformconnect.amadeus.com",
                    "pragma": "no-cache",
                    "cache-control": "no-cache",
                }
            )
            flowExKey = re.findall(r"flowExKey=(.*?)&", resp.text)[0]

            resp = self.session.get(
                url=f"https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/do/sellweb_home.taskmgr/CreateMonoSession;jsessionid={target_jsessionid}",
                params={
                    "flowExKey": flowExKey,
                    "initialAction": "createMain",
                    "aria.target": "body.main.main",
                    "aria.sprefix": "",
                    "noloader": "true",
                    "persoUpdateDateInMillis": "undefined",
                    "LANGUAGE": "CN",
                    "SITE": target_site,
                    "aria.panelId": "1"
                },
                headers={
                    "Host": "www.booking7.sellingplatformconnect.amadeus.com",
                    "user-agent": self.userAgent,
                    "accept": "*/*",
                    "accept-language": "zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2",
                    "referer": "https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login?SITE=LOGINURL&LANGUAGE=CN&e=j",
                    "x-requested-with": "XMLHttpRequest",
                    "sec-fetch-dest": "empty",
                    "sec-fetch-mode": "cors",
                    "sec-fetch-site": "same-origin",
                    "pragma": "no-cache",
                    "cache-control": "no-cache",
                }
            )

            resp = self.session.get(
                url=f"https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/do/sellweb_home.taskmgr/UMCreateSessionKey;jsessionid={target_jsessionid}",
                params={
                    "flowExKey": flowExKey,
                    "tabType": "CMD",
                    "preview": "false",
                    "persoUpdateDateInMillis": "undefined",
                    "initialAction": "createPNR",
                    "LANGUAGE": "CN",
                    "SITE": target_site,
                    "aria.target": "body",
                    "aria.panelId": "2"
                },
                headers={
                    "User-Agent": self.userAgent,
                    "Accept-Encoding": "gzip, deflate, br, zstd",
                    "x-requested-with": "XMLHttpRequest",
                    "sec-ch-ua": '"Microsoft Edge";v="135", "Not-A.Brand";v="8", "Chromium";v="135"',
                    "dnt": "1",
                    "sec-ch-ua-mobile": "?0",
                    "sec-fetch-site": "same-origin",
                    "sec-fetch-mode": "cors",
                    "sec-fetch-dest": "empty",
                    "referer": "https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login?SITE=LOGINURL&LANGUAGE=CN&e=j",
                    "accept-language": "zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6",
                    "priority": "u=1, i"
                }
            )

            if "发生错误。请刷新页面。" in resp.text:
                logger.warning("【创建窗口】发生错误。请刷新页面。")
                return {
                    "status": 1,
                    "msg": "发生错误。请刷新页面。"
                }

            ENC = re.findall('"ENC":"(.*?)"', resp.text)[0]

            resp = self.session.get(
                url="https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/do/loginNewSession.UM/login",
                params={
                    "LANGUAGE": "CN",
                    "preview": "false",
                    "SITE": target_site,
                    "persoUpdateDateInMillis": "undefined",
                    "initialAction": "createPNR",
                    "tabType": "CMD",
                    "aria.target": "body.main.s1",
                    "aria.sprefix": "s1",
                    "ENC": ENC,
                    "ENCT": "1",
                    "aria.panelId": "3"
                },
                headers={
                    "Host": "www.booking7.sellingplatformconnect.amadeus.com",
                    "user-agent": self.userAgent,
                    "accept": "*/*",
                    "accept-language": "zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2",
                    "referer": "https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login",
                    "x-requested-with": "XMLHttpRequest",
                    "sec-fetch-dest": "empty",
                    "sec-fetch-mode": "cors",
                    "sec-fetch-site": "same-origin",
                    "pragma": "no-cache",
                    "cache-control": "no-cache",
                }
            )

            jsessionid = re.findall("jsessionid=\"(.*?)\"", resp.text)[0]
            selector = Selector(resp.text)
            flowExKey = \
                re.findall("flowExKey=(.*?)", selector.xpath("//div[@id='basket_id']/form/@action").extract_first())[0]

            resp = self.session.get(
                url=f"https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/do/bookingFileDisplay.pnrRetrieve/newPNRParts;jsessionid={jsessionid}.acs",
                params={
                    "flowExKey": flowExKey,
                    "LANGUAGE": "CN",
                    "SITE": target_site,
                    "aria.sprefix": "s1",
                    "aria.target": "body.main.s1",
                    "aria.panelId": "4"
                },
                headers={
                    'User-Agent': self.userAgent,
                    'sec-ch-ua-platform': '"Windows"',
                    'x-requested-with': 'XMLHttpRequest',
                    'sec-ch-ua': '"Microsoft Edge";v="135", "Not-A.Brand";v="8", "Chromium";v="135"',
                    'dnt': '1',
                    'sec-ch-ua-mobile': '?0',
                    'sec-fetch-site': 'same-origin',
                    'sec-fetch-mode': 'cors',
                    'sec-fetch-dest': 'empty',
                    'referer': 'https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login',
                    'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6',
                    'priority': 'u=1, i',
                }
            )

            return {
                "status": 0,
                "msg": "创建窗口成功",
                "result": {
                    "site": target_site,
                    "jsessionid": jsessionid
                }
            }

        except Exception as e:
            logger.error(f"【创建窗口】异常：{str(e)}")
            return {
                "status": 1,
                "msg": str(e)
            }

    def inputCommand(self, targetOfficeId, command, retry=0, error=None):
        """输入指令"""
        if retry > 5:
            return {
                "status": 1,
                "msg": error
            }

        # logger.debug(f"input---->{command}")
        redis_client = RedisClient.instance()
        cookies = redis_client.get_value(f"cookies:GDS:amadeus:{self.userAlias}")

        if not cookies:
            logger.debug("账户未登录，重新登录！")
            loginResult = self.login()
            if not loginResult:
                return self.inputCommand(targetOfficeId, command, retry + 1, error="账户重新登陆")
            cookies = redis_client.get_value(f"cookies:GDS:amadeus:{self.userAlias}")

        cookies = json.loads(cookies)
        site = cookies["site"]
        jsessionid = cookies["jsessionid"]

        # 设置 cookies
        for k, v in cookies["cookies"].items():
            self.session.cookies.set(k, v, domain="www.booking7.sellingplatformconnect.amadeus.com", path="/")

        # Keepalive
        self.keepalive(cookies["jsessionid"])

        # 获取或创建窗口
        windowCookies = redis_client.get_value(f"cookies:GDS:amadeus:{self.userAlias}:{targetOfficeId}")
        if not windowCookies:
            createWindowResult = self.createWindow(jsessionid, cookies["site"], targetOfficeId)
            if createWindowResult["status"]:
                if createWindowResult["status"] == 2:
                    logger.debug(createWindowResult["msg"])
                    loginResult = self.login()
                    if loginResult:
                        return self.inputCommand(targetOfficeId, command, retry + 1, error="账户重新登陆")
                return createWindowResult

            windowSessionId = createWindowResult["result"]["jsessionid"]
            windowSite = createWindowResult["result"]["site"]
            redis_client.set_value(
                f"cookies:GDS:amadeus:{self.userAlias}:{targetOfficeId}",
                json.dumps({
                    "jsessionid": windowSessionId,
                    "site": windowSite
                }),
                ex=300
            )
            self.save_cookies(jsessionid, cookies["flowExKey"], site)
            return self.inputCommand(targetOfficeId, command, retry + 1, error="账户重新生成窗口")

        windowCookies = json.loads(windowCookies)
        windowSessionId = windowCookies["jsessionid"]
        windowSite = windowCookies["site"]

        # 发送指令
        resp = self.session.post(
            url=f"https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apfplus/modules/cryptic/cryptic;jsessionid={windowSessionId}",
            params={
                "LANGUAGE": "CN",
                "SITE": windowSite
            },
            headers={
                'User-Agent': self.userAgent,
                'Content-Type': 'application/x-www-form-urlencoded; application/x-www-form-urlencoded; charset=UTF-8',
                'sec-ch-ua-platform': '"Windows"',
                'x-requested-with': 'XMLHttpRequest',
                'sec-ch-ua': '"Microsoft Edge";v="135", "Not-A.Brand";v="8", "Chromium";v="135"',
                'dnt': '1',
                'sec-ch-ua-mobile': '?0',
                'origin': 'https://www.booking7.sellingplatformconnect.amadeus.com',
                'sec-fetch-site': 'same-origin',
                'sec-fetch-mode': 'cors',
                'sec-fetch-dest': 'empty',
                'referer': 'https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login?SITE=LOGINURL&LANGUAGE=CN&e=j',
                'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6',
                'priority': 'u=1, i',
            },
            data={
                "data": json.dumps({
                    "gds": "AMADEUS",
                    "isStatelessCloneRequired": False,
                    "tasks": [
                        {
                            "type": "CRY",
                            "command": {
                                "command": command,
                                "prohibitedList": "SITE_JCPCRYPTIC_PROHIBITED_COMMANDS_LIST_2"
                            }
                        },
                        {
                            "type": "PAR",
                            "parserType": "screens.ScreenTypeParser"
                        },
                        {
                            "type": "PAR",
                            "parserType": "screens.ScreenTypeParser"
                        },
                        {
                            "type": "PAR",
                            "parserType": "pnr.PnrParser"
                        }
                    ]
                }, separators=(',', ':'), ensure_ascii=False)
            }
        )

        self.save_cookies(cookies["jsessionid"], cookies["flowExKey"], site)
        # logger.debug(f"发送指令响应状态码：{resp.status_code}")

        if resp.status_code == 403:
            redis_client.delete(f"cookies:GDS:amadeus:{self.userAlias}:{targetOfficeId}")
            return self.inputCommand(targetOfficeId, command, retry + 1, error="窗口失效，重新打开窗口")

        if resp.status_code == 500:
            logger.warning("窗口锁定！")
            self.save_cookies(cookies["jsessionid"], cookies["flowExKey"], site)
            return self.inputCommand(targetOfficeId, command, retry + 1, error="窗口锁定！")

        result = resp.json()
        if "crypticResponse" not in result["model"]["output"]:
            redis_client.delete(f"cookies:GDS:amadeus:{self.userAlias}:{targetOfficeId}")
            logger.warning(f"请求失败，响应状态码：{resp.status_code}，响应体：{result}")
            return {
                "status": 1,
                "msg": "请求失败，响应状态码：" + str(resp.status_code) + "，响应体：" + str(result)
            }

        # logger.debug(f'output---->{result["model"]["output"]["crypticResponse"]["response"]}')
        ret_body = result["model"]["output"]["crypticResponse"]["response"]
        return ret_body

    def keepalive(self, windowSessionId, windowId=None):
        """保持会话活跃"""
        if windowId:
            url = f"https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/keepalive;jsessionid={windowSessionId}?=&LANGUAGE=CN&SITE=M0SHM0SH&aria.sprefix=s{windowId}&aria.target=body.main.s{windowId}&aria.panelId=31"
        else:
            url = f"https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/keepalive;jsessionid={windowSessionId}?&LANGUAGE=CN&SITE=M0SHM0SH&aria.target=body&aria.panelId=15"

        resp = self.session.get(
            url=url,
            headers={
                "User-Agent": self.userAgent,
                "Accept": "*/*",
                "Accept-Language": "zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2",
                "Accept-Encoding": "gzip, deflate, br, zstd",
                "Referer": "https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login?SITE=LOGINURL&LANGUAGE=CN&e=j&OFC=HKGH33905",
                "X-Requested-With": "XMLHttpRequest",
                "Connection": "keep-alive",
                "Pragma": "no-cache",
                "Cache-Control": "no-cache"
            }
        )

    def parse_twd_tkt_segments(self, twd_tkt_data: str):
        """
        解析 TWD/TKT 返回结果，提取航线段和状态信息
        返回: (segments_list, ticket_status)
        """
        segments = []
        ticket_status = ""
        lines = twd_tkt_data.split("\n") if twd_tkt_data else []

        # 匹配航段行，例如：
        #  1 OICN TW 241   D 29APR0835 OK DKJLB         O   29APR29APR 0K
        #  1 OSIN TW 162   A 18APR2300 OK ASNLB         O   18APR18APR 15K
        #  1  ICN TW 241   D 29APR0835 OK DKJLB         O   29APR29APR 0K
        #  1 OGYD J28233   H 06MAY1430 OK HK0R1ACL      O   06MAY06MAY 1PC  (航空代码和航班号连在一起)
        segment_pattern = re.compile(
            r"^\s*(\d+)\s+(?:[A-Z]\s*)?([A-Z]{3})\s+([A-Z]{2}|[A-Z]\d|\d[A-Z])[\s]*(\d{1,4})\s+([A-Z])\s+(\d{2}[A-Z]{3}\d{4})\s+([A-Z]{2})\s+([A-Z0-9]+)"
        )

        i = 0
        while i < len(lines):
            line = lines[i]
            match = segment_pattern.match(line)
            if match:
                seg_no = match.group(1)
                origin = match.group(2)
                carrier = match.group(3)
                flight_no = match.group(4)
                cabin = match.group(5)
                dep_datetime = match.group(6)
                booking_status = match.group(7)
                fare_basis = match.group(8)

                # 获取目的地（通常在下一行，缩进显示）
                destination = ""
                if i + 1 < len(lines):
                    next_line = lines[i + 1].strip()
                    if next_line and len(next_line) == 3 and next_line.isalpha():
                        destination = next_line
                        i += 1

                # 从 match 后的剩余文本提取票券状态
                coupon_status = ""
                remaining = line[match.end():].strip() if hasattr(match, 'end') else ""
                if remaining:
                    # 状态通常是 fare_basis 后的第一个独立大写字母，且在日期 29APR29APR 之前
                    status_match = re.search(r'^\s*([A-Z])\b', remaining)
                    if status_match:
                        coupon_status = status_match.group(1)
                    else:
                        # 备用：在行中找 fare_basis 和日期之间的单个大写字母
                        backup_match = re.search(
                            re.escape(fare_basis) + r'\s+([A-Z])\s+\d{2}[A-Z]{3}\d{2}[A-Z]{3}',
                            line
                        )
                        if backup_match:
                            coupon_status = backup_match.group(1)

                segments.append({
                    "segment_no": seg_no,
                    "origin": origin,
                    "destination": destination,
                    "carrier": carrier,
                    "flight_no": flight_no,
                    "cabin": cabin,
                    "departure_datetime": dep_datetime,
                    "booking_status": booking_status,
                    "fare_basis": fare_basis,
                    "coupon_status": coupon_status,
                })

                # 票券状态映射
                status_map = {
                    "O": "OPEN",
                    "A": "AIRPORT CONTROL",
                    "E": "EXCHANGED",
                    "F": "FLOWN/USED",
                    "R": "REFUNDED",
                    "X": "CANCELLED",
                    "V": "VOID",
                    "L": "LIFTED/BOARDED",
                    "P": "PRINTED",
                    "S": "SUSPENDED",
                }
                if coupon_status in status_map:
                    ticket_status = status_map[coupon_status]
            i += 1

        return segments, ticket_status

    def handle_and_check_tax_data(self, not_refund_tax_list, pcc_config, refund_total_amount, ret_trft_data):
        """
        处理并检查税项数据

        Returns:
            bool: 校验是否成功
        """
        # 解析 TRFT 返回的税项，并与不可退税项列表匹配
        # 构建税费代码到价格的映射字典
        tax_price_map = {}
        if not_refund_tax_list:
            for item in not_refund_tax_list:
                if isinstance(item, NoRefundTaxItem):
                    # NoRefundTaxItem 对象或字典格式
                    tax_code = item.tax
                    price = item.price
                    if tax_code:
                        tax_price_map[tax_code] = price
                elif isinstance(item, str):
                    # 字符串格式
                    tax_price_map[item] = None

        if ret_trft_data:
            logger.info(f"开始匹配不可退税项，配置的不可退税项列表：{tax_price_map}")

            # 解析税项数据（格式：T1       102.00 YQ）
            tax_lines = ret_trft_data.split('\n')
            matched_not_refund_items = []  # 存储匹配到的不可退税项信息

            for line in tax_lines:
                # 匹配税项行：T数字 + 金额 + 税码
                tax_pattern = r'T(\d+)\s+([\d.]+)\s+([A-Z0-9]{2,})'
                match = re.search(tax_pattern, line)
                if match:
                    tax_index = match.group(1)  # 税项序号
                    tax_amount = match.group(2)  # 税项金额
                    tax_code = match.group(3)  # 税种代码
                    # 检查是否在不可退税项列表中
                    if tax_code in tax_price_map:
                        matched_not_refund_items.append({
                            'tax_index': tax_index,
                            'tax_code': tax_code,
                            'tax_amount': tax_amount
                        })
                        logger.info(
                            f"⚠ 匹配到不可退税项：T{tax_index} {tax_code}, 金额：{tax_amount}")

            if matched_not_refund_items:
                logger.info(f"共匹配到 {len(matched_not_refund_items)} 个不可退税项")

                # 计算不可退税项总金额
                total_not_refund_amount = sum(float(item['tax_amount']) for item in matched_not_refund_items)
                logger.info(f"不可退税项总金额：{total_not_refund_amount:.2f}")

                # 循环删除每个不可退税项
                for item in matched_not_refund_items:
                    tax_index = item['tax_index']
                    tax_code = item['tax_code']
                    delete_cmd = f"TRFU/TX{tax_index}"
                    logger.info(f"执行删除不可退税项指令：{delete_cmd}")
                    ret_delete_data = self.inputCommand(pcc_config, delete_cmd)
                    logger.warning(f"删除税项 T{tax_index} {tax_code} 返回结果：\n{ret_delete_data}")
                    time.sleep(1)

                # 删除完成后，执行 TRF 指令回到退票页面
                logger.info(f"所有不可退税项删除完成，执行 TRF 指令回到退票页面")
                ret_trf_back_data = self.inputCommand(pcc_config, "TRF")
                logger.warning(f"回到退票页面返回结果：\n{ret_trf_back_data}")

                # 重新解析 REFUND TOTAL 金额（删除不可退税项后金额会变化）
                if ret_trf_back_data and refund_total_amount:
                    refund_total_pattern = r'REFUND TOTAL\s+([\d.]+)'
                    match = re.search(refund_total_pattern, ret_trf_back_data)
                    if match:
                        new_refund_total = match.group(1)
                        logger.info(f"✓ 删除不可退税项后，新的 REFUND TOTAL 金额：{new_refund_total}")
                        if abs(float(new_refund_total) - float(refund_total_amount)) < 0.01:
                            logger.info(
                                f"✓ 金额校验通过：{refund_total_amount} 与最终的退票金额：{new_refund_total}数据一致！！")
                            return True
                        else:
                            logger.error(
                                f"【GDS 全自动退票】TAX REFUND 比对失败: {refund_total_amount} 与最终的退票金额：{new_refund_total}数据一致！！")
                            return False
                    else:
                        logger.warning("✗ 未能从 TRF 返回结果中解析到 REFUND TOTAL 金额")
                        return False
                else:
                    logger.warning("缺少必要的校验数据（ret_trf_back_data 或 refund_total_amount 为空）")
                    return False
            else:
                logger.info("未匹配到不可退税项")
                return True
        else:
            # 没有不可退税项配置或TRFT数据为空，直接校验REFUNDABLE TAX TOTAL
            logger.info("无不可退税项配置，直接校验REFUNDABLE TAX TOTAL金额")

            if ret_trft_data and refund_total_amount:
                # 解析 REFUNDABLE TAX TOTAL 金额
                refundable_tax_pattern = r'REFUNDABLE TAX TOTAL\s+\w+\s+([\d.]+)'
                match = re.search(refundable_tax_pattern, ret_trft_data)

                if match:
                    refundable_tax_total = match.group(1)
                    logger.info(f"✓ 解析到 REFUNDABLE TAX TOTAL 金额：{refundable_tax_total}")

                    # 与传入的金额进行比对
                    expected_amount = float(refund_total_amount)
                    actual_amount = float(refundable_tax_total)

                    # 允许 0.01 的浮点数误差
                    if abs(expected_amount - actual_amount) < 0.01:
                        logger.info(
                            f"✓ 退税项金额校验通过：传入金额={refund_total_amount}, "
                            f"REFUNDABLE TAX TOTAL={refundable_tax_total}")
                        return True
                    else:
                        logger.error(
                            f"✗ 退税项金额校验失败！传入金额={refund_total_amount}, "
                            f"REFUNDABLE TAX TOTAL={refundable_tax_total}, "
                            f"差值={abs(expected_amount - actual_amount):.2f}")
                        return False
                else:
                    logger.warning("✗ 未能从 TRFT 返回结果中解析到 REFUNDABLE TAX TOTAL 金额")
                    return False
            else:
                logger.warning("缺少必要的校验数据（ret_trft_data 或 refund_total_amount 为空）")
                return False

    def parse_trf_amounts(self, trf_data: str) -> dict:
        """
        解析 TRF 退票指令返回结果中的金额信息
        返回: {
            "fare_paid": float|None,
            "fare_used": float|None,
            "fare_refund": float|None,
            "tax_refund": float|None,
            "refund_total": float|None,
        }
        """
        amounts = {
            "fare_paid": None,
            "fare_used": None,
            "fare_refund": None,
            "tax_refund": None,
            "refund_total": None,
        }
        if not trf_data:
            return amounts

        patterns = {
            "fare_paid": r"FARE\s+PAID\s+(?:[A-Z]{3}\s+)?([\d.]+)",
            "fare_used": r"FARE\s+USED\s+([\d.]+)",
            "fare_refund": r"FARE\s+REFUND\s+([\d.]+)",
            "tax_refund": r"TAX\s+REFUND\s+([\d.]+)",
            "refund_total": r"REFUND\s+TOTAL\s+([\d.]+)",
        }

        for key, pattern in patterns.items():
            match = re.search(pattern, trf_data)
            if match:
                try:
                    amounts[key] = float(match.group(1))
                except ValueError:
                    amounts[key] = None

        return amounts

    def check_segments(self, segments, request_segments, ticket_status):
        logger.info(f"【GDS 全自动退票】解析到航段数：{len(segments)}, 票状态：{ticket_status}")
        for seg in segments:
            logger.info(f"【GDS 全自动退票】航段 {seg['segment_no']}: {seg['origin']}-{seg['destination']} "
                        f"航司:{seg['carrier']}{seg['flight_no']} 舱位:{seg['cabin']} "
                        f"日期:{seg['departure_datetime']} 订座:{seg['booking_status']} 状态:{seg['coupon_status']}")

        # 从输入的 segments 实体中获取 dep_code, arr_code, carrier
        dep_code = None
        arr_code = None
        carrier = None
        if request_segments and len(request_segments) > 0:
            # 取第一个航段的信息
            first_segment = request_segments[0]
            dep_code = first_segment.dep_code
            arr_code = first_segment.arr_code
            carrier = first_segment.airline
            logger.info(
                f"【GDS 全自动退票】从输入segments获取比对参数: dep_code={dep_code}, arr_code={arr_code}, carrier={carrier}")
        else:
            logger.warning("【GDS 全自动退票】输入segments为空，将跳过航段比对")

        # 航段比对逻辑
        is_match = False

        if not segments:
            match_msg = "TWD/TKT 未解析到任何航段"
        elif not request_segments or len(request_segments) == 0:
            # 如果输入segments为空，跳过比对，直接认为通过
            is_match = True
            match_msg = "输入segments为空，跳过航段比对"
        else:
            # 只有当输入segments不为空时才进行比对
            for seg in segments:
                seg_origin = seg.get("origin", "")
                seg_destination = seg.get("destination", "")
                seg_carrier = seg.get("carrier", "")
                seg_status = seg.get("coupon_status", "")

                origin_match = seg_origin == dep_code if dep_code else True
                dest_match = seg_destination == arr_code if arr_code else True
                carrier_match = seg_carrier == carrier if carrier else True
                status_match = seg_status == "O"

                if origin_match and dest_match and carrier_match:
                    if status_match:
                        is_match = True
                        match_msg = (f"航段 {seg['segment_no']} 比对通过: "
                                     f"{seg_origin}-{seg_destination} 航司:{seg_carrier} 状态:OPEN")
                        break
                    else:
                        match_msg = (f"航段 {seg['segment_no']} 航线匹配但状态不符: "
                                     f"期望 OPEN，实际 {seg_status}")
                        break
            else:
                match_msg = (f"未找到匹配航段，入参: {dep_code}-{arr_code} 航司:{carrier}，"
                             f"查询结果无对应航线")

        if not is_match:
            logger.error(f"【GDS 全自动退票】航段比对失败: {match_msg}")
            return False

        logger.info(f"【GDS 全自动退票】航段比对通过: {match_msg}")
        return True


def save_token_to_redis(jsessionid, flowExKey, site):
    """将 token 保存到 Redis"""
    try:
        redis_client = RedisClient.instance()
        token_data = {
            "jsessionid": jsessionid,
            "flowExKey": flowExKey,
            "site": site
        }
        redis_client.set_value(
            AMADEUS_TOKEN_REDIS_KEY,
            json.dumps(token_data),
            ex=AMADEUS_TOKEN_EXPIRE_SECONDS
        )
        logger.info(f"【Redis】成功将 token 保存到 Redis，过期时间：{AMADEUS_TOKEN_EXPIRE_SECONDS}秒")
        return True
    except Exception as e:
        logger.error(f"【Redis】保存 token 失败：{str(e)}")
        return False


def get_1A_token_from_redis():
    """从 Redis 获取 token"""
    try:
        redis_client = RedisClient.instance()
        token = redis_client.get_value(AMADEUS_TOKEN_REDIS_KEY)
        if token:
            logger.info(f"【Redis】从 Redis 获取到缓存的 token")
            return json.loads(token)
        else:
            logger.info(f"【Redis】Redis 中未找到缓存的 token,开始重新登录")
            handler = AmadeusHandler()
            handler.login()
            token = redis_client.get_value(AMADEUS_TOKEN_REDIS_KEY)
            logger.info(f"【Redis】Redis 中重新获取token：{token}")
            return token
    except Exception as e:
        logger.error(f"【Redis】获取 token 失败：{str(e)}")
        return None


def init_amadeus_token():
    """初始化 Amadeus token，从 Redis 加载已存在的 token"""
    global AMADEUS_JSESSIONID, AMADEUS_FLOWEXKEY, AMADEUS_SITE

    try:
        cached_token = get_1A_token_from_redis()
        if cached_token:
            logger.info(f"【初始化】从 Redis 获取到缓存的 token，无需重新登录")
            AMADEUS_JSESSIONID = cached_token.get("jsessionid")
            AMADEUS_FLOWEXKEY = cached_token.get("flowExKey")
            AMADEUS_SITE = cached_token.get("site")
            return True
        else:
            logger.info(f"【初始化】Redis 中无缓存 token，需要执行登录")
            return False
    except Exception as e:
        logger.error(f"【初始化】加载 token 失败：{str(e)}")
        return False


def auto_login_1A(interval_hours=3, immediate=False):
    """
    定时自动登录 Amadeus GDS
    Args:
        interval_hours: 登录间隔（小时），默认 3 小时
        immediate: 是否立即执行第一次登录，默认 False（先等待一个间隔）
    """
    has_cached_token = init_amadeus_token()
    if not has_cached_token:
        # Redis 中没有有效 token，执行登录
        logger.info("开始执行 Amadeus GDS 登录...")
        handler = AmadeusHandler()
        handler.login()

    # def login_loop():
    #     # 如果不是立即执行，先等待一个间隔
    #     if not immediate:
    #         logger.info(f"【定时登录】首次执行将等待{interval_hours}小时")
    #         time.sleep(interval_hours * 3600)
    #
    #     while True:
    #         try:
    #             logger.info(f"【定时登录】开始执行定时登录任务（间隔：{interval_hours}小时）")
    #             handler = AmadeusHandler()
    #             success = handler.login()
    #             if success:
    #                 logger.info(f"【定时登录】登录成功，将在{interval_hours}小时后再次执行")
    #             else:
    #                 logger.error(f"【定时登录】登录失败，将在下次定时任务重试")
    #
    #             # 等待指定时间（转换为秒）
    #             time.sleep(interval_hours * 3600)
    #         except Exception as e:
    #             logger.error(f"【定时登录】执行异常：{str(e)}")
    #             time.sleep(300)  # 如果异常，5 分钟后重试
    #
    # # 创建并启动线程
    # login_thread = threading.Thread(target=login_loop, daemon=True)
    # login_thread.start()
    # logger.info(f"【定时登录】已启动定时登录线程，间隔：{interval_hours}小时")
    # return login_thread
