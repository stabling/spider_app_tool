import json
import re
import time
import pyotp
from cssselect import Selector
from curl_cffi import requests
from loguru import logger
from  parsel import Selector
from apps.utils.redis_util import RedisClient

redis_client = RedisClient.instance(0)


def get_OTP(secret):
    totp = pyotp.TOTP(secret)
    return totp.now()

def callback_to_all_blue(func):
    """装饰器：回调结果给第三方接口"""
    def wrapper(self, priceType, pnrCode, officeId, ticketRebate, oriTotalAmount):
        result = func(self, priceType, pnrCode, officeId, ticketRebate, oriTotalAmount)
        # 假设第三方接口地址为 https://third-party-api.com/callback
        try:
            resp = requests.post(
                "http://allinone.gloryholiday.com/api/ticketing/result",
                json={
                    "pnrCode": pnrCode,
                    "ticketResult": 2 if result["status"] else 1,
                    "msg": result["msg"]
                },
                headers={"Content-Type": "application/json"}
            )
            if resp.status_code == 200:
                logger.info(f"回调ALL_BLUE接口成功, 返回内容: {resp.text}")
            else:
                logger.error(f"回调ALL_BLUE接口失败，状态码: {resp.status_code}, 返回内容: {resp.text}")
        except Exception as e:
            logger.error(f"回调ALL_BLUE接口异常: {str(e)}")
        return result
    return wrapper


class AmadeusHandler:

    def __init__(self, userAlias="", password="Hzc@123123456", officeId="BJSCC21L1",secret="JFRXEULYIF4S25TYJNLWILL2MNYECMLI"):
        self.userAlias = userAlias
        self.officeId = officeId
        self.password = password
        self.secret = secret
        self.session = requests.Session(impersonate="chrome131")
        # self.session.proxies = {
        #     "https": "http://127.0.0.1:9000",
        #     "http": "http://127.0.0.1:9000"
        # }
        # self.session.verify = False
        self.userAgent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20101 Firefox/126.0"

    def save_cookies(self, jsessionid, flowExKey, site):
        """未解决"""

        redis_client.set_value(f"cookies:GDS:amadeus:{self.userAlias}", json.dumps({
            "cookies": self.session.cookies.get_dict(domain="www.booking7.sellingplatformconnect.amadeus.com"),
            "jsessionid": jsessionid,
            "flowExKey": flowExKey,
            "site": site
        }))

    def login(self):
        self.session = requests.Session(impersonate="chrome131")
        self.session.proxies = {
            "https": "http://127.0.0.1:8888",
            "http": "http://127.0.0.1:8888"
        }
        self.session.verify = False

        self.session.get(
            "https://www.sellingplatformconnect.amadeus.com/login",
            headers={
                "User-Agent": self.userAgent,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2",
                "Accept-Encoding": "gzip, deflate, br, zstd",
                "Connection": "keep-alive",
                "Upgrade-Insecure-Requests": "1",
                "Priority": "u=1",
                "Pragma": "no-cache",
                "Cache-Control": "no-cache",
                "TE": "trailers",
            }
        )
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
        configurationToken = result["model"]["token"]

        response = self.session.post(
            "https://www.accounts.sellingplatformconnect.amadeus.com/LoginService/services/rs/auth2.0/initWithConfig",
            params={
                'service': 'SECO',
                'nonce': nonce,
            },
            headers = {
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
                'configurationToken': configurationToken
            }
        )
        # print(response.text)


        data = {
            "configurationToken": configurationToken,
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
            return {
                "status": 1,
                "msg": "用户名密码验证失败！"
            }
        elif "OTP" in result["authenticationFactors"]:
            return {
                "status": 1,
                "msg": "设备需验证！"
            }
        else:
            # timeBasedOtp = input("输入OTP:")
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
                    "Connection": "keep-alive",
                    "Sec-Fetch-Dest": "empty",
                    "Sec-Fetch-Mode": "cors",
                    "Sec-Fetch-Site": "same-site",
                    "Pragma": "no-cache",
                    "Cache-Control": "no-cache",
                    "TE": "trailers"
                },
                json={
                    "configurationToken": configurationToken,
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
            # print(result)
            # {"authenticationFactors":null,"authenticationFactorsManagement":null,"daysBeforePasswordExpiration":-1,"displayForceSigninPopup":false,"displayOTPMessage":false,"displayOrgAliasPanel":false,"isDefaultPassword":false,"localizedMessages":null,"responseMode":"fragment","responseStatus":[{"status":"26322","fieldRef":"","localizedMessage":"Authentication failed. Please check your credentials and try again.","message":"Authentication failed. Please check your credentials and try again.","type":"E"}],"state":""}
            if result["responseStatus"]:
                return {
                    "status": 1,
                    "msg": result["responseStatus"][0]["message"]
                }
            if "idToken" not in result:
                logger.debug("强制登录！")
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
                        "configurationToken": configurationToken,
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
                    return {
                        "status": 1,
                        "msg": result["responseStatus"][0]["message"]
                    }
            idToken = result["idToken"]
            accessToken = result["accessToken"]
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
                    logger.warning("还没缓过来！")
                    time.sleep(1)
                    continue
                else:
                    is_ok = True
                    break
            if not is_ok:
                return {
                    "status": 1,
                    "msg": "登录失败"
                }
            # print(resp.text)
            # 首次获取的会话id， 后面都根据这个id去生成窗口id
            jsessionid = re.findall(r"aria\.modules\.RequestMgr\.session = \{id:'(.*?)',paramName:'jsessionId'}", resp.text)[0]
            site = re.findall(r'"site":"(.*?)"', resp.text)[0]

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
                    "te": "trailers"
                }
            )
            flowExKey = re.findall(r"flowExKey=(.*?)&", resp.text)[0]

            #
            #
            # resp = self.session.get(
            #     url=f"https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/do/sellweb_home.taskmgr/CreateMonoSession;jsessionid={jsessionid}",
            #     params={
            #         "flowExKey": flowExKey,
            #         "initialAction": "createMain",
            #         "aria.target": "body.main.main",
            #         "aria.sprefix": "",
            #         "noloader": "true",
            #         "persoUpdateDateInMillis": "undefined",
            #         "LANGUAGE": "CN",
            #         "SITE": site,
            #         "aria.panelId": "1"
            #     },
            #     headers={
            #         "Host": "www.booking7.sellingplatformconnect.amadeus.com",
            #         "user-agent": self.userAgent,
            #         "accept": "*/*",
            #         "accept-language": "zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2",
            #         "referer": "https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login?SITE=LOGINURL&LANGUAGE=CN&e=j",
            #         "x-requested-with": "XMLHttpRequest",
            #         "sec-fetch-dest": "empty",
            #         "sec-fetch-mode": "cors",
            #         "sec-fetch-site": "same-origin",
            #         "pragma": "no-cache",
            #         "cache-control": "no-cache",
            #         "te": "trailers"
            #     }
            # )
            # print(resp.text)
            #
            # resp = self.session.get(
            #     url=f"https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/do/sellweb_home.taskmgr/UMCreateSessionKey;jsessionid={jsessionid}",
            #     params={
            #         "flowExKey": flowExKey,
            #         "tabType": "CMD",
            #         "preview": "false",
            #         "persoUpdateDateInMillis": "undefined",
            #         "initialAction": "createPNR",
            #         "LANGUAGE": "CN",
            #         "SITE": site,
            #         "aria.target": "body",
            #         "aria.panelId": "2"
            #     },
            #     headers={
            #         "User-Agent": self.userAgent,
            #         "Accept-Encoding": "gzip, deflate, br, zstd",
            #         "sec-ch-ua-platform": "\"Windows\"",
            #         "x-requested-with": "XMLHttpRequest",
            #         "sec-ch-ua": "\"Microsoft Edge\";v=\"135\", \"Not-A.Brand\";v=\"8\", \"Chromium\";v=\"135\"",
            #         "dnt": "1",
            #         "sec-ch-ua-mobile": "?0",
            #         "sec-fetch-site": "same-origin",
            #         "sec-fetch-mode": "cors",
            #         "sec-fetch-dest": "empty",
            #         "referer": "https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login?SITE=LOGINURL&LANGUAGE=CN&e=j",
            #         "accept-language": "zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6",
            #         "priority": "u=1, i"
            #     }
            # )
            # ENC = re.findall('"ENC":"(.*?)"', resp.text)[0]
            #
            # resp = self.session.get(
            #     url="https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/do/loginNewSession.UM/login",
            #     params={
            #         "LANGUAGE": "CN",
            #         "preview": "false",
            #         "SITE": site,
            #         "persoUpdateDateInMillis": "undefined",
            #         "initialAction": "createPNR",
            #         "tabType": "CMD",
            #         "aria.target": "body.main.s1",
            #         "aria.sprefix": "s1",
            #         "ENC": ENC,
            #         "ENCT": "1",
            #         "aria.panelId": "3"
            #     },
            #     headers={
            #         "Host": "www.booking7.sellingplatformconnect.amadeus.com",
            #         "user-agent": self.userAgent,
            #         "accept": "*/*",
            #         "accept-language": "zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2",
            #         "referer": "https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login",
            #         "x-requested-with": "XMLHttpRequest",
            #         "sec-fetch-dest": "empty",
            #         "sec-fetch-mode": "cors",
            #         "sec-fetch-site": "same-origin",
            #         "pragma": "no-cache",
            #         "cache-control": "no-cache",
            #         "te": "trailers"
            #     }
            # )
            # # print(resp.text)
            # jsessionid = re.findall("jsessionid=\"(.*?)\"", resp.text)[0]
            # selector = Selector(resp.text)
            # # print(selector.xpath("//div[@id='basket_id']/form/@action").extract_first())
            # flowExKey = \
            # re.findall("flowExKey=(.*?)", selector.xpath("//div[@id='basket_id']/form/@action").extract_first())[0]
            # # print(flowExKey)
            #
            # resp = self.session.post(
            #     f'https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/dac/jwt;jsessionid={jsessionid}',
            #     params = {
            #         'e': 'j',
            #         'LANGUAGE': 'CN',
            #         'SITE': site,
            #     },
            #     data={
            #         'data': '{}',
            #     },
            #     headers={
            #         'User-Agent': self.userAgent,
            #         'Accept': 'application/json, text/plain, */*',
            #         'Content-Type': 'application/x-www-form-urlencoded; application/x-www-form-urlencoded; charset=UTF-8',
            #         'sec-ch-ua-platform': '"Windows"',
            #         'x-requested-with': 'XMLHttpRequest',
            #         'sec-ch-ua': '"Not A(Brand";v="8", "Chromium";v="132", "Google Chrome";v="132"',
            #         'sec-ch-ua-mobile': '?0',
            #         'origin': 'https://www.booking7.sellingplatformconnect.amadeus.com',
            #         'sec-fetch-site': 'same-origin',
            #         'sec-fetch-mode': 'cors',
            #         'sec-fetch-dest': 'empty',
            #         'referer': 'https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login?SITE=LOGINURL&LANGUAGE=US&e=j',
            #         'accept-language': 'zh-HK,en;q=0.9,zh;q=0.8,zh-TW;q=0.7',
            #         'priority': 'u=1, i',
            #     }
            # )
            # result = json.loads(resp.text)
            #
            # resp = self.session.post(
            #     url="https://www.booking7.sellingplatformconnect.amadeus.com/cn/api/v2/bear/OfficeDisplay",
            #     params={
            #       "LANGUAGE": "CN",
            #       "SITE": site
            #     },
            #     json={
            #         "requestType": {
            #             "messageFunctionDetails": {
            #                 "messageFunction": "V20",
            #                 "codeListAgency": "1A"
            #             }
            #         },
            #         "displayOptions": {
            #             "oidField": [
            #                 "TCM"
            #             ]
            #         }
            #     },
            #     headers={
            #         'User-Agent': self.userAgent,
            #         'Accept': 'application/json, text/plain, */*',
            #         'Content-Type': 'application/json',
            #         'reef-tracing-id': jsessionid,
            #         'sec-ch-ua-platform': '"Windows"',
            #         'authorization': f'Bearer {result["Output"]["jwt"]}',
            #         'sec-ch-ua': '"Not A(Brand";v="8", "Chromium";v="132", "Google Chrome";v="132"',
            #         'sec-ch-ua-mobile': '?0',
            #         'x-requested-with': 'XMLHttpRequest',
            #         'origin': 'https://www.booking7.sellingplatformconnect.amadeus.com',
            #         'sec-fetch-site': 'same-origin',
            #         'sec-fetch-mode': 'cors',
            #         'sec-fetch-dest': 'empty',
            #         'referer': 'https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login?SITE=LOGINURL&LANGUAGE=US&e=j',
            #         'accept-language': 'zh-HK,en;q=0.9,zh;q=0.8,zh-TW;q=0.7',
            #         'priority': 'u=1, i',
            #     }
            # )
            # print(resp.text)
            # print(jsessionid)
            # print(self.session.cookies.get_dict(domain="www.booking7.sellingplatformconnect.amadeus.com"))

            self.save_cookies(jsessionid, flowExKey, site)
            return {
                "status": 0,
                "msg": "登录成功"
            }

    # def createWindow(self, jsessionid, flowExKey, site, windowId="1", retry=0, error=None):
    #     """新开窗口
    #     """
    #     if retry > 3:
    #         return {
    #             "status": 1,
    #             "msg": error
    #         }
    #
    #
    #     resp = self.session.get(
    #         url=f"https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/do/sellweb_home.taskmgr/UMCreateSessionKey;jsessionid={jsessionid}",
    #         params={
    #             "flowExKey": flowExKey,
    #             "tabType": "CMD",
    #             "preview": "false",
    #             "persoUpdateDateInMillis": "undefined",
    #             "initialAction": "createPNR",
    #             "LANGUAGE": "CN",
    #             "SITE": site,
    #             "aria.target": "body",
    #             "aria.panelId": "2"
    #         },
    #         headers={
    #             "User-Agent": self.userAgent,
    #             "Accept-Encoding": "gzip, deflate, br, zstd",
    #             "sec-ch-ua-platform": "\"Windows\"",
    #             "x-requested-with": "XMLHttpRequest",
    #             "sec-ch-ua": "\"Microsoft Edge\";v=\"135\", \"Not-A.Brand\";v=\"8\", \"Chromium\";v=\"135\"",
    #             "dnt": "1",
    #             "sec-ch-ua-mobile": "?0",
    #             "sec-fetch-site": "same-origin",
    #             "sec-fetch-mode": "cors",
    #             "sec-fetch-dest": "empty",
    #             "referer": "https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login?SITE=LOGINURL&LANGUAGE=CN&e=j",
    #             "accept-language": "zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6",
    #             "priority": "u=1, i"
    #         }
    #     )
    #     if "发生错误。 请刷新页面。" in resp.text:
    #         logger.warning("发生错误。 请刷新页面。执行重新登录")
    #         loginResult = self.login()
    #         if loginResult["status"]:
    #             return loginResult
    #         else:
    #             return self.createWindow(jsessionid, flowExKey, site, windowId, retry + 1, error="发生错误。 请刷新页面。")
    #     ENC = re.findall('"ENC":"(.*?)"', resp.text)[0]
    #
    #     resp = self.session.get(
    #         url="https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/do/loginNewSession.UM/login",
    #         params={
    #             "LANGUAGE": "CN",
    #             "preview": "false",
    #             "SITE": site,
    #             "persoUpdateDateInMillis": "undefined",
    #             "initialAction": "createPNR",
    #             "tabType": "CMD",
    #             "aria.target": f"body.main.s{windowId}",
    #             "aria.sprefix": f"s{windowId}",
    #             "ENC": ENC,
    #             "ENCT": "1",
    #             "aria.panelId": "3"
    #         },
    #         headers={
    #             "Host": "www.booking7.sellingplatformconnect.amadeus.com",
    #             "user-agent": self.userAgent,
    #             "accept": "*/*",
    #             "accept-language": "zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2",
    #             "referer": "https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login",
    #             "x-requested-with": "XMLHttpRequest",
    #             "sec-fetch-dest": "empty",
    #             "sec-fetch-mode": "cors",
    #             "sec-fetch-site": "same-origin",
    #             "pragma": "no-cache",
    #             "cache-control": "no-cache",
    #             "te": "trailers"
    #         }
    #     )
    #     # print(resp.text)
    #     jsessionid = re.findall("jsessionid=\"(.*?)\"", resp.text)[0]
    #     selector = Selector(resp.text)
    #     # print(selector.xpath("//div[@id='basket_id']/form/@action").extract_first())
    #     flowExKey = re.findall("flowExKey=(.*?)", selector.xpath("//div[@id='basket_id']/form/@action").extract_first())[0]
    #     # print(flowExKey)
    #
    #     resp = self.session.get(
    #         url=f"https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/do/bookingFileDisplay.pnrRetrieve/newPNRParts;jsessionid={jsessionid}.acs",
    #         params={
    #             "flowExKey": flowExKey,
    #             "LANGUAGE": "CN",
    #             "SITE": site,
    #             "aria.sprefix": f"s{windowId}",
    #             "aria.target": f"body.main.s{windowId}",
    #             "aria.panelId": "4"
    #         },
    #         headers={
    #             "Host": "www.booking7.sellingplatformconnect.amadeus.com",
    #             "user-agent": self.userAgent,
    #             "accept": "*/*",
    #             "accept-language": "zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2",
    #             "referer": "https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login?SITE=LOGINURL&LANGUAGE=CN&e=j&OFC=HKGH33905",
    #             "x-requested-with": "XMLHttpRequest",
    #             "sec-fetch-dest": "empty",
    #             "sec-fetch-mode": "cors",
    #             "sec-fetch-site": "same-origin",
    #             "te": "trailers"
    #         }
    #     )
    #     return {
    #         "status": 0,
    #         "msg": "创建窗口成功",
    #         "result": {
    #             "jsessionid": jsessionid
    #         }
    #     }

    def createWindow(self, jsessionid, site, targetOfficeId, retry=0, error=None):
        """新开目标窗口
        """
        if retry > 3:
            return {
                "status": 1,
                "msg": error
            }

        # 新开办公ID
        response = self.session.post(
            f'https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apfplus/modules/multiofficedisplay/UMGetLSSAuthParameters;jsessionid={jsessionid}',
            params={
                'LANGUAGE': 'CN',
                'SITE': site,
            },
            headers={
                'User-Agent': self.userAgent,
                # 'Accept-Encoding': 'gzip, deflate, br, zstd',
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
                'data': '{"officeId":"'+targetOfficeId+'"}',
            },
        )
        if response.status_code == 403:
            return {
                "status": 2,
                "msg": "请求被拒绝。 请刷新页面1。"
            }
        model = re.findall('"model":"(.*?)"', response.text)[0]

        resp = self.session.get(
            url="https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login?SITE=LOGINURL&LANGUAGE=CN&e=j"+model,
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
            return {
                "status": 2,
                "msg": "请求被拒绝。 请刷新页面2。"
            }

        target_jsessionid = re.findall(r"aria\.modules\.RequestMgr\.session = \{id:'(.*?)',paramName:'jsessionId'}", resp.text)[0]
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
                "te": "trailers"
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
                "te": "trailers"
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
                "sec-ch-ua-platform": "\"Windows\"",
                "x-requested-with": "XMLHttpRequest",
                "sec-ch-ua": "\"Microsoft Edge\";v=\"135\", \"Not-A.Brand\";v=\"8\", \"Chromium\";v=\"135\"",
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
        if "发生错误。 请刷新页面。" in resp.text:
            logger.warning("发生错误。 请刷新页面。执行重新登录")
            return {
                "status": 1,
                "msg": "发生错误。 请刷新页面。"
            }
            loginResult = self.login()
            if loginResult["status"]:
                return loginResult
            else:
                return self.createWindow(jsessionid, site, targetOfficeId, retry + 1, error="发生错误。 请刷新页面。")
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
                "te": "trailers"
            }
        )
        # print(resp.text)
        jsessionid = re.findall("jsessionid=\"(.*?)\"", resp.text)[0]
        selector = Selector(resp.text)
        # print(selector.xpath("//div[@id='basket_id']/form/@action").extract_first())
        flowExKey = re.findall("flowExKey=(.*?)", selector.xpath("//div[@id='basket_id']/form/@action").extract_first())[0]
        # print(flowExKey)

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
                # 'Accept-Encoding': 'gzip, deflate, br, zstd',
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

    def unlockSession(self, sessionId, site):
        resp = self.session.post(
            url=f"https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/do/sellweb_home.usermanagement_logout/unlockSession;jsessionid={sessionId}",
            headers={
                "accept": "*/*",
                "accept-language": "zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6",
                "content-type": "application/x-www-form-urlencoded; charset=UTF-8",
                "Origin": "https://www.booking7.sellingplatformconnect.amadeus.com",
                "priority": "u=1, i",
                "Referer": "https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login?SITE=LOGINURL&LANGUAGE=CN&e=j&OFC=HKGH33905",
                "user-agent": self.userAgent,
                "x-requested-with": "XMLHttpRequest",
            },
            data={
                "flowExKey": "e3s2",
                "PAGE_TICKET": "",
                "USER_ID": self.userAlias,
                "PASSWORD": self.password,
                "IS_MAIN_SESSION": "true",
                "LANGUAGE": "CN",
                "SITE": site,
                "aria.target": "body",
                "aria.panelId": "22"
            }
        )

        enc = re.findall(r'"enc":"(.*?)"', resp.text)[0]

        resp = self.session.post(
            url=f"https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/dac/jwt;jsessionid={sessionId}",
            headers={
                "Host": "www.booking7.sellingplatformconnect.amadeus.com",
                "user-agent": self.userAgent,
                "accept": "application/json, text/plain, */*",
                "accept-language": "zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2",
                "referer": "https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login?SITE=LOGINURL&LANGUAGE=CN&e=j&OFC=HKGH33905",
                "x-requested-with": "XMLHttpRequest",
                "content-type": "application/x-www-form-urlencoded; charset=UTF-8",
                "origin": "https://www.booking7.sellingplatformconnect.amadeus.com",
                "te": "trailers"
            },
            data={
                "data": "{}"
            }
        )
        return enc

    def unlockWindowSession(self, windowSessionId, enc):
        # https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/do/sellweb_home.usermanagement_logout/unlockSession;jsessionid=0VhbpRCysfwGWYsi8mqFG4F17bdbetv184NtUikd!1753336596653
        resp = self.session.post(
            url=f"https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/do/bookingFileDisplay.usermanagement_lock/unlockSession;jsessionid={windowSessionId}",
            headers={
                "accept": "*/*",
                "accept-language": "zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6",
                "content-type": "application/x-www-form-urlencoded; charset=UTF-8",
                "Origin": "https://www.booking7.sellingplatformconnect.amadeus.com",
                "priority": "u=1, i",
                "Referer": "https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login?SITE=LOGINURL&LANGUAGE=CN&e=j&OFC=HKGH33905",
                "user-agent": self.userAgent,
                "x-requested-with": "XMLHttpRequest",
            },
            params={
                "flowExKey": "e9s1",
                "ENC": enc,
                "ENCT": "1",
                "IS_MAIN_SESSION": "false",
                "apfActionType": "module_action",
                "LANGUAGE": "CN",
                "SITE": "M0SHM0SH",
                "aria.sprefix": "s1",
                "aria.target": "body.main.s1",
                "aria.panelId": "28"
            }
        )
        logger.debug(resp.text)

    def keepalive(self, windowSessionId, windowId=None):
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

    def inputCommand(self, targetOfficeId, command, retry=0, error=None):
        """输入指令"""
        if retry > 5:
            return {
                "status": 1,
                "msg": error
            }
        logger.debug(f"input---->{command}")
        cookies = redis_client.get_value(f"cookies:GDS:amadeus:{self.userAlias}")
        if not cookies:
            logger.debug("账户未登录，重新登录！")
            # return {
            #     "status": 1,
            #     "msg": "账户未登录，重新登录！"
            # }
            loginResult = self.login()
            if loginResult["status"]:
                return loginResult
            else:
                return self.inputCommand(targetOfficeId, command, retry + 1, error="账户重新登陆")
        cookies = json.loads(cookies)
        site = cookies["site"]
        jsessionid = cookies["jsessionid"]
        for k, v in cookies["cookies"].items():
            self.session.cookies.set(k, v, domain="www.booking7.sellingplatformconnect.amadeus.com", path="/")

        self.keepalive(cookies["jsessionid"])
        windowCookies = redis_client.get_value(f"cookies:GDS:amadeus:{self.userAlias}:{targetOfficeId}")
        if not windowCookies:
            createWindowResult = self.createWindow(jsessionid, cookies["site"], targetOfficeId)
            if createWindowResult["status"]:
                if createWindowResult["status"] == 2:
                    logger.debug(createWindowResult["msg"])
                    # return {
                    #     "status": 1,
                    #     "msg": "账户需重新登录！"
                    # }
                    loginResult = self.login()
                    if loginResult["status"]:
                        return loginResult
                    else:
                        return self.inputCommand(targetOfficeId, command, retry + 1, error="账户重新登陆")
                return createWindowResult
            windowSessionId = createWindowResult["result"]["jsessionid"]
            windowSite = createWindowResult["result"]["site"]
            redis_client.set_value(f"cookies:GDS:amadeus:{self.userAlias}:{targetOfficeId}", json.dumps({
                "jsessionid": windowSessionId,
                "site": windowSite
            }), ex=300)
            self.save_cookies(jsessionid, cookies["flowExKey"], site)
            return self.inputCommand(targetOfficeId, command, retry + 1, error="账户重新生成窗口")
        windowCookies = json.loads(windowCookies)
        windowSessionId = windowCookies["jsessionid"]
        windowSite = windowCookies["site"]

        resp = self.session.post(
            url=f"https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apfplus/modules/cryptic/cryptic;jsessionid={windowSessionId}",
            params={
                "LANGUAGE": "CN",
                "SITE": windowSite
            },
            headers={
                'User-Agent': self.userAgent,
                # 'Accept-Encoding': 'gzip, deflate, br, zstd',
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
        logger.debug(f"发送指令响应状态码：{resp.status_code}")
        if resp.status_code == 403:
            """
            logger.warning("状态码异常，请重新请求！")
            logger.debug(resp.text)
            if retry > 2:
                logger.warning("窗口失效，重新打开窗口")
                redis_client.delete(f"cookies:GDS:amadeus:{self.userAlias}:windowSessionId")
            # redis_client.conn.delete(f"cookies:amadeus:{self.userAlias}:{windowId}")
            self.save_cookies(cookies["jsessionid"], cookies["flowExKey"], site)
            """
            redis_client.delete(f"cookies:GDS:amadeus:{self.userAlias}:{targetOfficeId}")
            # return {
            #     "status": 1,
            #     "msg": "登录失效，需要重新接码登录"
            # }
            return self.inputCommand(targetOfficeId, command, retry + 1, error="窗口失效，重新打开窗口")
        if resp.status_code == 500:
            logger.warning("窗口锁定！")

            # 解锁账号窗口(已失效)
            # enc = self.unlockSession(cookies["jsessionid"], site)
            # self.unlockWindowSession(windowSessionId, enc)

            # 获取解锁所有windowID
            # keys = redis_client.conn.keys(f'cookies:amadeus:{self.userAlias}:*')
            # for key in keys:
            #     self.unlockWindowSession(key.replace(f'cookies:amadeus:{self.userAlias}:', ''),
            #                              redis_client.conn.get(key), enc)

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

        logger.debug(f'output---->{result["model"]["output"]["crypticResponse"]["response"]}')

        return {
            "status": 0,
            "msg": "请求成功",
            "result": {
                "command": result["model"]["output"]["crypticResponse"]["command"],
                "output": result["model"]["output"]["crypticResponse"]["response"]
            }
        }

    # def inputCommand(self, targetOfficeId, command, retry=0, error=None):
    #     """输入指令"""
    #     if retry > 5:
    #         return {
    #             "status": 1,
    #             "msg": error
    #         }
    #     logger.debug(f"input---->{command}")
    #     cookies = redis_client.get_value(f"cookies:GDS:amadeus:{self.userAlias}:{targetOfficeId}")
    #     if not cookies:
    #         logger.debug("账户未登录，重新登录！")
    #         loginResult = self.login()
    #         if loginResult["status"]:
    #             return loginResult
    #         else:
    #             return self.inputCommand(command, retry + 1, error="账户重新登陆")
    #     cookies = json.loads(cookies)
    #     site = cookies["site"]
    #     jsessionid = cookies["jsessionid"]
    #     self.session.cookies.update(cookies["cookies"])
    #
    #     resp = self.session.post(
    #         url=f"https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apfplus/modules/cryptic/cryptic;jsessionid={jsessionid}",
    #         params={
    #             "LANGUAGE": "CN",
    #             "SITE": site
    #         },
    #         headers={
    #             'User-Agent': self.userAgent,
    #             # 'Accept-Encoding': 'gzip, deflate, br, zstd',
    #             'Content-Type': 'application/x-www-form-urlencoded; application/x-www-form-urlencoded; charset=UTF-8',
    #             'sec-ch-ua-platform': '"Windows"',
    #             'x-requested-with': 'XMLHttpRequest',
    #             'sec-ch-ua': '"Microsoft Edge";v="135", "Not-A.Brand";v="8", "Chromium";v="135"',
    #             'dnt': '1',
    #             'sec-ch-ua-mobile': '?0',
    #             'origin': 'https://www.booking7.sellingplatformconnect.amadeus.com',
    #             'sec-fetch-site': 'same-origin',
    #             'sec-fetch-mode': 'cors',
    #             'sec-fetch-dest': 'empty',
    #             'referer': 'https://www.booking7.sellingplatformconnect.amadeus.com/app_sell2.0/apf/init/login?SITE=LOGINURL&LANGUAGE=CN&e=j',
    #             'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6',
    #             'priority': 'u=1, i',
    #         },
    #         data={
    #             "data": json.dumps({
    #                 "gds": "AMADEUS",
    #                 "isStatelessCloneRequired": False,
    #                 "tasks": [
    #                     {
    #                         "type": "CRY",
    #                         "command": {
    #                             "command": command,
    #                             "prohibitedList": "SITE_JCPCRYPTIC_PROHIBITED_COMMANDS_LIST_2"
    #                         }
    #                     },
    #                     {
    #                         "type": "PAR",
    #                         "parserType": "screens.ScreenTypeParser"
    #                     },
    #                     {
    #                         "type": "PAR",
    #                         "parserType": "screens.ScreenTypeParser"
    #                     },
    #                     {
    #                         "type": "PAR",
    #                         "parserType": "pnr.PnrParser"
    #                     }
    #                 ]
    #             }, separators=(',', ':'), ensure_ascii=False)
    #         }
    #     )
    #     self.save_cookies(cookies["jsessionid"], cookies["flowExKey"], site)
    #     logger.debug(f"发送指令响应状态码：{resp.status_code}")
    #     if resp.status_code == 403:
    #         logger.warning("状态码异常，请重新请求！")
    #         logger.debug(resp.text)
    #         if retry > 2:
    #             logger.warning("窗口失效，重新打开窗口")
    #             redis_client.delete(f"cookies:GDS:amadeus:{self.userAlias}:windowSessionId")
    #         # redis_client.conn.delete(f"cookies:amadeus:{self.userAlias}:{windowId}")
    #         self.save_cookies(cookies["jsessionid"], cookies["flowExKey"], site)
    #         return self.inputCommand(command, retry + 1, error="窗口失效，重新打开窗口")
    #     if resp.status_code == 500:
    #         logger.warning("窗口锁定！")
    #
    #         # 解锁账号窗口
    #         enc = self.unlockSession(cookies["jsessionid"])
    #
    #         # 获取解锁所有windowID
    #         # keys = redis_client.conn.keys(f'cookies:amadeus:{self.userAlias}:*')
    #         # for key in keys:
    #         #     self.unlockWindowSession(key.replace(f'cookies:amadeus:{self.userAlias}:', ''),
    #         #                              redis_client.conn.get(key), enc)
    #
    #         self.save_cookies(cookies["jsessionid"], cookies["flowExKey"], site)
    #
    #         return self.inputCommand(command, retry + 1, error="窗口锁定！")
    #     result = resp.json()
    #     logger.debug(f'output---->{result["model"]["output"]["crypticResponse"]["response"]}')
    #     return {
    #         "status": 0,
    #         "msg": "请求成功",
    #         "result": {
    #             "command": result["model"]["output"]["crypticResponse"]["command"],
    #             "output": result["model"]["output"]["crypticResponse"]["response"]
    #         }
    #     }

    def keep_health(self, officeId):
        lock_key = f"lock:GDS:amadeus:{self.userAlias}:{officeId}"
        if not redis_client.get_value(lock_key):
            result = self.inputCommand(officeId, "IG")
            logger.debug(result)
        else:
            logger.debug("窗口在使用，跳过")

    @callback_to_all_blue
    def bill(self, priceType, pnrCode, officeId, ticketRebate, oriTotalAmount):
        # return {
        #     "status": 1,
        #     "msg": "异常测试"
        # }
        # 任务执行，上锁
        lock_key = f"lock:GDS:amadeus:{self.userAlias}:{officeId}"
        try:
            # 尝试获取锁，设置超时时间为30秒
            redis_client.set_value(lock_key, 1)
            
            """开票逻辑"""
            result = self.inputCommand(officeId, "IG")
            if result["status"]:
                return result
            if priceType == "公布运价":
                result = self.inputCommand(officeId, f"RT {pnrCode}")
                if result["status"]:
                    return result
                # 录入返点
                result = self.inputCommand(officeId, f"FM{ticketRebate}")
                if result["status"]:
                    return result
                # 封口保存
                result = self.inputCommand(officeId, "RFWS;ER")
                if result["status"]:
                    return result
                # 开票
                result = self.inputCommand(officeId, "TTP/RT")
                if result["status"]:
                    return result
                if "OK ETICKET" in result["result"]["output"]:
                    return {
                        "status": 0,
                        "msg": "开票成功"
                    }
                else:
                    return {
                        "status": 1,
                        "msg": "开票失败"
                    }
            elif priceType == "私有运价":
                result = self.inputCommand(officeId, f"RT {pnrCode}")
                if result["status"]:
                    return result
                # 删除存价
                result = self.inputCommand(officeId, "TTE/ALL")
                if result["status"]:
                    return result
                # 重新存价
                result = self.inputCommand(officeId, "FXP/R,U")
                if result["status"]:
                    return result

                # 选择价格
                ouput_command = result["result"]["output"]
                pattern = r'(\d{2})\s+(\S+)\s+\*\s+\*\s+(\S+)\s+\*\s+(\d+\.\d{2})\s+\*\s+\*(\S)'
                # 使用 re.findall() 来匹配所有符合条件的行
                matches = re.findall(pattern, ouput_command)
                # 打印匹配结果
                for match in matches:
                    amd_price = float(match[3])
                    if amd_price == oriTotalAmount:
                        logger.debug(f"选择价格：{match[0]}")
                        result = self.inputCommand(officeId, f"FXT{match[0]}")
                        if result["status"]:
                            return result
                        break

                # 封口保存
                result = self.inputCommand(officeId, "RFWS;ER")
                if result["status"]:
                    return result
                # 开票
                result = self.inputCommand(officeId, "TTP/RT")
                if result["status"]:
                    return result
                if "OK ETICKET" in result["result"]["output"]:
                    return {
                        "status": 0,
                        "msg": "开票成功"
                    }
                else:
                    return {
                        "status": 1,
                        "msg": "开票失败"
                    }
            else:
                return {
                    "status": 1,
                    "msg": "未知运价类型"
                }
        except Exception as e:
            logger.exception(e)
            return {
                "status": 1,
                "msg": f"开票异常：{str(e)}"
            }
        finally:
            # 确保释放锁
            redis_client.delete(lock_key)




if __name__ == '__main__':
    amd = AmadeusHandler(
        # "WANG.YAO",
        # "YUETU20252025",
        # "BJSCC21L1"
        "HUANG.ZHICHAO",
        "Hzc@123123456",
        "BJSCC21L1",
        "JFRXEULYIF4S25TYJNLWILL2MNYECMLI"
    )
    # print(amd.bill(
    #     "私有运价",
    #     "6YOT88",
    #     "MELA82453",
    #     0
    # ))
    # print(amd.inputCommand("MELA82453", "IG"))
    r = amd.login()
    print(r)

    # import time
    #
    # while True:
    #     amd = Amadeus("ACL.THIRTYFOUR", "HKGH33905", "DEUFJ0624")
    #     # r = amd.login()
    #     # print(r)
    #     print(amd.inputCommand("2", "rt"))
    #     time.sleep(5)