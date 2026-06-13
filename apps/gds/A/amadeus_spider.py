import json
import re
import time
import pyotp
from curl_cffi import requests, curl
from parsel import Selector
from apps.models.yuetu_account import YuetuAccount
from apps.utils.loggings import Logger
from apps.utils.redis_util import RedisClient
from pro_software_main.tools import custom_exception

logger = Logger('web_app', 'logs')

AMADEUS_TOKEN_EXPIRE_SECONDS = 3 * 60 * 60  # 3 小时
MAX_RETRY = 3  # 最大重试次数
RETRY_DELAY = 5  # 重试间隔（秒）

# 月份英文缩写映射到中文
month_map = {
    'JAN': '1 月', 'FEB': '2 月', 'MAR': '3 月', 'APR': '4 月',
    'MAY': '5 月', 'JUN': '6 月', 'JUL': '7 月', 'AUG': '8 月',
    'SEP': '9 月', 'OCT': '10 月', 'NOV': '11 月', 'DEC': '12 月'
}


class AmadeusSpiderHandler:
    """Amadeus GDS 操作处理器"""

    def __init__(self, account: YuetuAccount):
        self.userAlias = account.user_name
        self.appendix_flag = account.appendix_flag
        ##用户登录的token
        self.AMADEUS_SPIDER_TOKEN_REDIS_KEY = "GDS:SPIDER:1A:" + self.appendix_flag
        ##窗口对应的session
        self.officeId = account.domains
        self.password = account.password
        self.secret = account.authorization
        self.session = requests.Session(impersonate="chrome131")
        self.session.verify = False
        # self.session.proxies = {"https": "http://127.0.0.1:9000", "http": "http://127.0.0.1:9000"}
        self.userAgent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20101 Firefox/126.0"

    def get_OTP(self):
        """生成 OTP 验证码"""
        totp = pyotp.TOTP(self.secret)
        return totp.now()

    def get_1A_user_token_from_redis(self):
        """从 Redis 获取 token"""
        try:
            redis_client = RedisClient.instance()

            token = redis_client.get_value(self.AMADEUS_SPIDER_TOKEN_REDIS_KEY)
            if token:
                logger.info(
                    f"【1A获取用户的登录token】从 Redis中获取用户登录的Token！！appendix_flag={self.appendix_flag},key={self.AMADEUS_SPIDER_TOKEN_REDIS_KEY}")
                return json.loads(token)
            else:
                return None
        except Exception as e:
            logger.error(f"【1A获取用户的登录token】获取 token 失败：{str(e)}")
            return None

    def save_token_to_redis(self, jsessionid, flowExKey, site):
        """将 token 保存到 Redis"""
        try:
            redis_client = RedisClient.instance()
            token_data = {
                "cookies": self.session.cookies.get_dict(domain="www.booking7.sellingplatformconnect.amadeus.com"),
                "jsessionid": jsessionid,
                "flowExKey": flowExKey,
                "site": site
            }
            redis_client.set_value(self.AMADEUS_SPIDER_TOKEN_REDIS_KEY, json.dumps(token_data),
                                   ex=AMADEUS_TOKEN_EXPIRE_SECONDS)
            logger.info(f"【Redis】成功将 token 保存到 Redis，过期时间：{AMADEUS_TOKEN_EXPIRE_SECONDS}秒")
            return True
        except Exception as e:
            logger.error(f"【Redis】保存 token 失败：{str(e)}")
            return False

    def init_session_cookies(self, cookies):
        # 设置 cookies
        for k, v in cookies.items():
            self.session.cookies.set(k, v, domain="www.booking7.sellingplatformconnect.amadeus.com", path="/")

    def login(self):
        """
        Amadeus GDS 登录流程
        Returns:
            bool: 登录是否成功
        """
        try:
            logger.info("【Amadeus 登录】开始执行登录流程...")
            # 步骤 1: 访问登录页面
            ##重置session
            self.session = requests.Session(impersonate="chrome131")
            self.session.verify = False
            # self.session.proxies = {"https": "http://127.0.0.1:9000", "http": "http://127.0.0.1:9000"}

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
                timeBasedOtp = self.get_OTP()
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
                    message = result["responseStatus"][0]["message"]
                    logger.error(f"认证失败。失败原因：{message}")
                    return False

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
                        return False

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

                # 保存到 Redis
                self.save_token_to_redis(jsessionid, flowExKey, site)
                logger.info(f"【Amadeus 登录】登录成功！")
            return True
        except Exception as e:
            logger.error(f"【Amadeus 登录】登录失败，异常：{str(e)}")
            return False

    def createWindow(self, window_id, session_uuid, jsessionid, site, pcc):
        """创建新窗口"""
        session_id = None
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
                'data': '{"officeId":"' + pcc + '"}',
            },
        )

        if response.status_code == 403:
            logger.error(f"创建session失败！！！状态码返回403")
            raise custom_exception.LoginException

        model = re.findall('"model":"(.*?)"', response.text)[0]
        logger.info(f"【GDS 1A创建窗口】window_id={window_id},model={model}")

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
            logger.error(f"创建session失败！！！没有获取到jsessionId！！")
            raise custom_exception.LoginException()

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
                "aria.sprefix": f"s{window_id}",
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
            return session_id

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
                "aria.sprefix": f"s{window_id}",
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

        session_id = re.findall("jsessionid=\"(.*?)\"", resp.text)[0]
        selector = Selector(resp.text)
        flowExKey = \
            re.findall("flowExKey=(.*?)", selector.xpath("//div[@id='basket_id']/form/@action").extract_first())[0]

        resp = self.session.get(
            url=f"https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/do/bookingFileDisplay.pnrRetrieve/newPNRParts;jsessionid={session_id}.acs",
            params={
                "flowExKey": flowExKey,
                "LANGUAGE": "CN",
                "SITE": target_site,
                "aria.sprefix": f"s{window_id}",
                "aria.target": f"body.main.s{window_id}",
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

        ##窗口的sessionId
        result_data = {"site": target_site, "sessionId": session_id, "sprefix": f"s{window_id}"}
        key = f"{self.AMADEUS_SPIDER_TOKEN_REDIS_KEY}:{pcc}:{session_uuid}"
        redis_client = RedisClient.instance()
        redis_client.set_value(key, json.dumps(result_data), ex=AMADEUS_TOKEN_EXPIRE_SECONDS)
        return session_id

    ##保持登录账号的心跳
    def keepalive(self, jsessionid, site, count, window_id=None):

        headers = {
            "User-Agent": self.userAgent,
            "Accept": "*/*",
            "Accept-Language": "zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2",
            "Accept-Encoding": "gzip, deflate, br, zstd",
            "Referer": f"https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login?SITE={site}&LANGUAGE=CN&e=j&OFC=HKGH33905",
            "X-Requested-With": "XMLHttpRequest",
            "Connection": "keep-alive",
            "Pragma": "no-cache",
            "Cache-Control": "no-cache"
        }

        if window_id is None:
            ##主账号的jsessionid
            url = f"https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/keepalive;jsessionid={jsessionid}?&LANGUAGE=CN&SITE={site}&aria.target=body&aria.panelId={count}"
        else:
            ##pcc窗口对应的的jsessionid
            url = f"https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/keepalive;jsessionid={jsessionid}?=&LANGUAGE=CN&SITE={site}&aria.sprefix=s{window_id}&aria.target=body.main.s{window_id}&aria.panelId={count}"

        # 重试机制
        for retry_count in range(MAX_RETRY):
            try:
                resp = self.session.get(url=url, headers=headers)
                logger.info(f"【GDS 1A保持心跳】发送请求返回：{resp.text}")

                return
            except curl.CurlError as e:
                logger.error(f"【GDS 1A保持心跳】第 {retry_count + 1} 次请求失败，curl错误：{e}")
                if retry_count < MAX_RETRY - 1:
                    logger.info(f"【GDS 1A保持心跳】等待 {RETRY_DELAY} 秒后重试...")
                    time.sleep(RETRY_DELAY)
                else:
                    logger.error(f"【GDS 1A保持心跳】已达到最大重试次数 {MAX_RETRY}，放弃重试")
            except Exception as e:
                logger.error(f"【GDS 1A保持心跳】第 {retry_count + 1} 次请求失败，异常：{e}")
                if retry_count < MAX_RETRY - 1:
                    logger.info(f"【GDS 1A保持心跳】等待 {RETRY_DELAY} 秒后重试...")
                    time.sleep(RETRY_DELAY)
                else:
                    logger.error(f"【GDS 1A保持心跳】已达到最大重试次数 {MAX_RETRY}，放弃重试")

    def inputCommand(self, pcc, session_uuid, command):
        """输入指令"""
        ret_body = None
        try:
            redis_client = RedisClient.instance()
            cookies_json = redis_client.get_value(self.AMADEUS_SPIDER_TOKEN_REDIS_KEY)

            cookies = json.loads(cookies_json)

            # 设置 cookies
            for k, v in cookies["cookies"].items():
                self.session.cookies.set(k, v, domain="www.booking7.sellingplatformconnect.amadeus.com", path="/")

            redis_key = f"{self.AMADEUS_SPIDER_TOKEN_REDIS_KEY}:{pcc}:{session_uuid}"

            # 获取或创建窗口
            windowCookies_json = redis_client.get_value(redis_key)
            if windowCookies_json is None:
                logger.error(f"【GDS 1A执行指令失败】没有找到：{redis_key}对应的记录！！")
                return ret_body

            windowCookies = json.loads(windowCookies_json)
            sessionId = windowCookies["sessionId"]
            windowSite = windowCookies["site"]

            url = f"https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apfplus/modules/cryptic/cryptic;jsessionid={sessionId}"
            params = {
                "LANGUAGE": "CN",
                "SITE": windowSite
            }
            headers = {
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
            }
            data = {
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

            # 重试机制发送指令
            resp = None
            for retry_count in range(MAX_RETRY):
                try:
                    resp = self.session.post(url=url, params=params, headers=headers, data=data)
                    break
                except curl.CurlError as e:
                    logger.error(f"【GDS 1A发送指令】第 {retry_count + 1} 次请求失败，curl错误：{e}")
                    if retry_count < MAX_RETRY - 1:
                        logger.info(f"【GDS 1A发送指令】等待 {RETRY_DELAY} 秒后重试...")
                        time.sleep(RETRY_DELAY)
                    else:
                        logger.error(f"【GDS 1A发送指令】已达到最大重试次数 {MAX_RETRY}，放弃重试")
                        return ret_body
                except Exception as e:
                    logger.error(f"【GDS 1A发送指令】第 {retry_count + 1} 次请求失败，异常：{e}")
                    if retry_count < MAX_RETRY - 1:
                        logger.info(f"【GDS 1A发送指令】等待 {RETRY_DELAY} 秒后重试...")
                        time.sleep(RETRY_DELAY)
                    else:
                        logger.error(f"【GDS 1A发送指令】已达到最大重试次数 {MAX_RETRY}，放弃重试")
                        return ret_body

            if resp is None:
                logger.error(f"【GDS 1A发送指令】请求失败，resp为None")
                return ret_body

            status_code = resp.status_code
            if status_code != 200:
                logger.error(f"【GDS 1A发送请求】请求失败，响应状态码：{resp.status_code}")
                return ret_body
            result = resp.json()
            if "crypticResponse" not in result["model"]["output"]:
                # redis_client.delete(redis_key)
                logger.warning(f"请求失败，响应状态码：{resp.status_code}，响应体：{result}")
                return ret_body
            ret_body = result["model"]["output"]["crypticResponse"]["response"]
            if ret_body != "":
                logger.info(f"【GDS 1A发送指令】指令发送成功，返回数据：{ret_body}")
            return ret_body
        except Exception as e:
            logger.error(f"【GDS 1A发送指令】 发送指令异常！e={e}")
            return ret_body
