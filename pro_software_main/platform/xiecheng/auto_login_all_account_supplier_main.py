# encoding=utf-8
import hashlib
import json
import time
import uuid
import math
import base64
import execjs
import random

# import requests
from curl_cffi import requests
import re
from urllib.parse import urlparse, parse_qs
import datetime

from apps.common.constants import BASE_DIR
from apps.dao.yuetu_account_dao import get_accounts_by_condition
from apps.ddddocr.services import OCRService
from apps.utils import exception_utils
from apps.utils.email_utils import GetEmailMes
from apps.utils.loggings import auto_login_all_account_log as logger
from retry import retry

IP_ADDRESS = "127.0.0.1"
# SEND_SERVER_IP1 = "192.168.1.117"
SEND_SERVER_IP2 = "spiders.gloryholiday.com"

det = OCRService().get_det()


class SlideDealWith:
    '''
    滑块处理
    '''

    @staticmethod
    def getGapDistance(process_value):
        '''
        缺口距离
        :param process_value:
        :return:
        '''
        # 完整背景图片
        original_image = process_value['original_image']
        totalBgPicBytes = base64.b64decode(original_image)
        # 含缺口的背景图片
        processed_image = process_value['processed_image']
        gapBgPicBytes = base64.b64decode(processed_image)
        # 缺口图片
        jigsaw_image = process_value['jigsaw_image']
        gapPicBytes = base64.b64decode(jigsaw_image)

        # 通过比较两张图的不同之处进行判断滑块目标坑位的位置
        res = det.slide_comparison(gapBgPicBytes, totalBgPicBytes)
        # {'target': [66, 23]}
        target_x = res['target'][0]
        # 目前看来这个是最合适的
        return math.floor(target_x * 0.93) - 5

    @staticmethod
    def get_slider_track(distance, intervalTime, verifyObject, initial=618):
        '''
        生成轨迹
        :param distance:
        :param intervalTime:
        :param verifyObject:
        :param initial:
        :return:
        '''
        slidingTrack = []
        jigsawSlidingTrack = []
        preJigsawSlidingTrack = []
        yRandomList = [481, 484, 483, 480, 478, 476, 480, 479, 477, 476]
        xRandomList = [0, 1, 2]
        start = {
            'x': initial,
            't': int(time.time() * 1000)  # 开始滑动初始时间
        }
        maxSlideDistance = initial + distance
        x, t = start['x'], start['t']
        while x < maxSlideDistance:
            x += random.choice(xRandomList)
            if x > maxSlideDistance:
                x = maxSlideDistance
            y = random.choice(yRandomList)
            t += random.randint(3, 18)
            slidingTrack.append({"x": x, "y": y})
            jigsawSlidingTrack.append({"x": x, "y": y, 't': t})
        slidingTime = t - start['t'] + random.randint(210, 300)  # 总滑动时间
        # 伪造开始滑动之前的轨迹
        # 初始 x 轴 可以随意制造
        preX = random.randint(410, 500)
        t_ = start['t'] - random.randint(8000, 9000)
        while preX < initial:
            preX += random.choice(xRandomList)
            if preX > initial:
                preX = initial
            y_ = random.choice(yRandomList)
            t_ += random.randint(3, 18)
            preJigsawSlidingTrack.append({"x": preX, "y": y_, "t": t_})

        verifyObject["st"] = start['t']  # 开始滑滑块的时间
        verifyObject["slidingTime"] = slidingTime
        verifyObject["jigsawViewDuration"] = intervalTime
        verifyObject["slidingTrack"] = slidingTrack
        verifyObject["jigsawSlidingTrack"] = jigsawSlidingTrack
        verifyObject["preJigsawSlidingTrack"] = preJigsawSlidingTrack
        verifyObject["value"] = int(distance / 280 * 300)
        return verifyObject


class SupplierManagementLogin:
    ###供应商管理系统登录

    def __init__(self, account_, password_, email_, emailPassword_):
        '''
        :param account_: 账号
        :param password_: 密码
        '''
        self.account = account_
        self.pwd = password_
        self.email = email_
        self.emailPassword = emailPassword_
        self.session = requests.Session()
        # # 移除所有环境代理影响
        self.session.trust_env = False
        # self.proxies = {"http": "127.0.0.1:8888", "https": "127.0.0.1:8888"}
        self.proxies = None
        self.CHROME_VERSION = "chrome131"

    def risk_inspect(self, originalTimeStamp):
        headers = {
            'accept': '*/*',
            'accept-language': 'zh-CN,zh;q=0.9',
            'cache-control': 'no-cache',
            'content-type': 'application/json;charset=UTF-8',
            'origin': 'https://tbooking.ctrip.com',
            'pragma': 'no-cache',
            'priority': 'u=1, i',
            'referer': 'https://tbooking.ctrip.com/',
            'sec-ch-ua': '"Chromium";v="134", "Not:A-Brand";v="24", "Google Chrome";v="134"',
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': '"Windows"',
            'sec-fetch-dest': 'empty',
            'sec-fetch-mode': 'cors',
            'sec-fetch-site': 'same-site',
            'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36',
        }
        crack_js = f"{BASE_DIR}/crack_js/supplier_crack.js"
        print(f"开始校验判断是否有滑块！！crack_js={crack_js}")

        with open(crack_js, mode='r', encoding='utf-8') as f:
            tbookingJS = f.read()

        ctx = execjs.compile(tbookingJS)
        riskInspectParam = ctx.call('getRiskInspectParam', originalTimeStamp)
        json_data = {
            'extend_param': riskInspectParam['extend_param'],
            'appid': riskInspectParam['appid'],
            'business_site': riskInspectParam['business_site'],
            'version': riskInspectParam['version'],
            'dimensions': riskInspectParam['dimensions'],
            'sign': riskInspectParam['sign']
        }

        response = self.session.post(
            'https://ic.ctrip.com/captcha/v4/risk_inspect',
            headers=headers, json=json_data, verify=False, proxies=self.proxies, impersonate=self.CHROME_VERSION)
        return json.loads(response.text)

    def verify_jigsaw(self, verifyJigsawParam):

        headers = {
            'accept': '*/*',
            'accept-language': 'zh-CN,zh;q=0.9',
            'cache-control': 'no-cache',
            'content-type': 'application/json;charset=UTF-8',
            'origin': 'https://tbooking.ctrip.com',
            'pragma': 'no-cache',
            'priority': 'u=1, i',
            'referer': 'https://tbooking.ctrip.com/',
            'sec-ch-ua': '"Chromium";v="134", "Not:A-Brand";v="24", "Google Chrome";v="134"',
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': '"Windows"',
            'sec-fetch-dest': 'empty',
            'sec-fetch-mode': 'cors',
            'sec-fetch-site': 'same-site',
            'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36',
        }
        json_data = {
            'appid': verifyJigsawParam['appid'],
            'business_site': verifyJigsawParam['business_site'],
            'token': verifyJigsawParam['token'],
            'rid': verifyJigsawParam['rid'],
            'version': verifyJigsawParam['version'],
            'verify_msg': verifyJigsawParam['verify_msg'],
            'dimensions': verifyJigsawParam['dimensions'],
            'extend_param': verifyJigsawParam['extend_param'],
            'sign': verifyJigsawParam['sign'],
        }
        response = self.session.post(
            'https://ic.ctrip.com/captcha/v4/verify_jigsaw',
            headers=headers, json=json_data, verify=False, proxies=self.proxies, impersonate=self.CHROME_VERSION)
        return json.loads(response.text)

    def md5_encrypt(self, text):
        """基础MD5加密"""
        md5 = hashlib.md5()
        md5.update(text.encode('utf-8'))
        return md5.hexdigest()

    def to_login(self, _token, verify_obj):

        headers = {
            "accept": "application/json",
            "accept-language": "zh-CN,zh;q=0.9",
            "authorization;": "",
            "content-type": "application/json; charset=utf-8",
            "origin": "https://intlflightsupplier.ctrip.com",
            "priority": "u=1, i",
            "referer": "https://intlflightsupplier.ctrip.com/",
            "sec-ch-ua": "\"Google Chrome\";v=\"131\", \"Chromium\";v=\"131\", \"Not_A Brand\";v=\"24\"",
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": "\"Windows\"",
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-origin",
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        }

        md5_account_pwd = self.md5_encrypt(self.account + "#" + self.pwd)

        if _token is None:
            token = verify_obj.get("token", "")
        else:
            token = _token
        vid = verify_obj.get("vid", "")
        rid = verify_obj.get("rid", "")

        verify_code = verify_obj.get("email_verify_code", "")
        is_send_email_code = False
        if verify_code != "":
            is_send_email_code = True

        json_data = {
            "loginName": self.account,
            "password": md5_account_pwd,
            "enablePassword": self.pwd,
            "token": token,
            "version": "2.0.30",
            "ip": "240e:3b3:2c06:a230:f183:45fd:25e1:b20f",
            "rId": rid,
            "isSendEmailVerifiCode": is_send_email_code,
            "emailVerifiCode": verify_code,
            "uId": "",
            "clientId": "09031102319857923821",
            "imei": "",
            "idfa": "",
            'rmsToken': f'fp=&vid={vid}&pageId=10650052332&r={verify_obj["uuid"]}&ip={verify_obj["ip"]}&rg=undefined&kpData=0_0_0&kpControl=0_0_0-0_0_0&kpEmp=0_0_0_0_0_0_0_0_0_0-0_0_0_0_0_0_0_0_0_0-0_0_0_0_0_0_0_0_0_0&screen=1536x864&tz=+8&blang=zh-CN&oslang=zh-CN&ua=Mozilla%2F5.0%20(Windows%20NT%2010.0%3B%20Win64%3B%20x64)%20AppleWebKit%2F537.36%20(KHTML%2C%20like%20Gecko)%20Chrome%2F134.0.0.0%20Safari%2F537.36&d=intlflightsupplier.ctrip.com&v=25&kpg=6_0_0_0_11252_10_0_0_0_0&adblock=F&cck=F',
            "vId": vid,
            "platform": "PC",
            "sourceFrom": "FLIGHT__intl_management",
            "ua": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        }

        response = self.session.post('https://intlflightsupplier.ctrip.com/partnerportal/login',
                                     headers=headers,
                                     json=json_data,
                                     verify=False,
                                     proxies=self.proxies, impersonate=self.CHROME_VERSION
                                     )
        return json.loads(response.text)

    def getVerificationCode(self, account, pwd):
        '''
        发送验证码
        :param account:
        :param pwd):
        :return:
        '''
        headers = {
            'accept': 'application/json',
            'accept-language': 'zh-CN,zh;q=0.9',
            'content-type': 'application/json',
            'origin': 'https://intlflightsupplier.ctrip.com',
            'referer': 'https://intlflightsupplier.ctrip.com/',
            'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36'
        }

        md5_pwd = self.md5_encrypt(account + "#" + pwd)

        json_data = {"loginName": account, "password": md5_pwd}

        response = self.session.post(
            'https://intlflightsupplier.ctrip.com/partnerportal/sendEmailVerifiCode',
            headers=headers,
            json=json_data, verify=False,
            proxies=self.proxies, impersonate=self.CHROME_VERSION
        )
        return json.loads(response.text)

    def getCookieBticket(self, account_, cookieDict):
        headers = {
            'accept': 'application/json, text/plain, */*',
            'accept-language': 'zh-CN,zh;q=0.9',
            'cache-control': 'no-cache',
            'content-type': 'application/json',
            'origin': 'https://tbooking.ctrip.com',
            'pragma': 'no-cache',
            'priority': 'u=1, i',
            'referer': 'https://tbooking.ctrip.com/ntbooking/ntpage/login?returnUrl=%2Fntbooking%2Foffline%2Fntpage%2Fdefault',
            'sec-ch-ua': '"Chromium";v="134", "Not:A-Brand";v="24", "Google Chrome";v="134"',
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': '"Windows"',
            'sec-fetch-dest': 'empty',
            'sec-fetch-mode': 'cors',
            'sec-fetch-site': 'same-origin',
            'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36',
        }

        response = self.session.get(
            'https://tbooking.ctrip.com/ntbooking/offline/ntpage/default',
            headers=headers,
            cookies=cookieDict,
            verify=False, impersonate=self.CHROME_VERSION, proxies=self.proxies
        )

        defalutHtml = response.text
        # 使用正则表达式匹配 ThirdPartAuthToken 的值
        match = re.search(r'"ThirdPartAuthToken":"([^"]+)"', defalutHtml)
        token_value = ""
        if match:
            token_value = match.group(1)
        else:
            logger.info("ThirdPartAuthToken not found")
            return

        print(token_value)
        response = self.session.get(
            'https://business.ctrip.com/user/api/thirdpart/login?token=' + token_value + '&successurl=https%3A%2F%2Fimvendor.ctrip.com%2FmessageCount&failurl=https%3A%2F%2Ftbooking.ctrip.com%2Ftbooking%2Flogin.aspx',
            headers=headers,
            cookies=cookieDict,
            verify=False, impersonate=self.CHROME_VERSION, proxies=self.proxies
        )

        print("最终 URL:", response.url)  # 输出重定向后的 URL
        # print("状态码:", response.status_code)  # 可能是 200（最终页面）

        parsed_url = urlparse(response.url)
        query_params = parse_qs(parsed_url.query)  # 返回字典，如 {'token': ['abc123'], 'id': ['456']}
        # 获取 token 的值
        token = query_params.get('token', [None])[0]  # 防止 KeyError
        sysid = query_params.get('sysid', [None])[0]  # 防止 KeyError
        print(f"token:{token},sysid:{sysid}")

        headers = {
            'accept': 'application/json, text/plain, */*',
            'accept-language': 'zh-CN,zh;q=0.9',
            'cache-control': 'no-cache',
            'content-type': 'application/x-www-form-urlencoded',
            'origin': 'https://tbooking.ctrip.com',
            'pragma': 'no-cache',
            'priority': 'u=1, i',
            'referer': 'https://tbooking.ctrip.com/',
            'sec-ch-ua': '"Chromium";v="134", "Not:A-Brand";v="24", "Google Chrome";v="134"',
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': '"Windows"',
            'sec-fetch-dest': 'empty',
            'sec-fetch-mode': 'cors',
            'sec-fetch-site': 'same-origin',
            'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36',
        }

        response = self.session.post(
            'https://business.ctrip.com/user/api/ssoproxy/writecookie',
            headers=headers,
            cookies=cookieDict,
            data='ticket=' + token + '&duid=&domain=.ctrip.com&sysid=' + sysid,
            verify=False, impersonate=self.CHROME_VERSION, proxies=self.proxies
        )

        retJson = json.loads(response.text)
        retCode = retJson["returnCode"]
        if retCode == 0:
            print(f"{account_}获取bticket成功!!")
            cookieDict = self.session.cookies.get_dict()
            return cookieDict
        else:
            print(f"{account_}获取bticket失败")
            return

    def getCookieCtx(self, account_, cookieDict):
        headers = {
            'accept': 'application/json, text/plain, */*',
            'accept-language': 'zh-CN,zh;q=0.9',
            'cache-control': 'no-cache',
            'content-type': 'application/json',
            'origin': 'https://tbooking.ctrip.com',
            'pragma': 'no-cache',
            'priority': 'u=1, i',
            'referer': 'https://tbooking.ctrip.com/ntbooking/offline/ntpage/default',
            'sec-ch-ua': '"Chromium";v="134", "Not:A-Brand";v="24", "Google Chrome";v="134"',
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': '"Windows"',
            'sec-fetch-dest': 'empty',
            'sec-fetch-mode': 'cors',
            'sec-fetch-site': 'same-origin',
            'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36',
        }

        response = self.session.get(
            'https://tbooking.ctrip.com/ntbookingsettlement/ntpage/',
            headers=headers,
            cookies=cookieDict,
            verify=False, impersonate=self.CHROME_VERSION, proxies=self.proxies
        )

        cookieDict = self.session.cookies.get_dict()
        cookieStr = ''
        for k_, v_ in cookieDict.items():
            cookieStr += f'{k_}={v_}; '

        print(f'携程tbooking后台账号：{account_}登录成功后，获取SO007147_CTX：{cookieStr}')
        return cookieStr

    def sendUserDataToServer(self, account_, cookieStr_, sendServerIp_):
        '''
        保存用户数据至服务器
        '''
        url = "http://" + sendServerIp_ + ":9912/yuetu/whitelist/loginSuccess/callBack"

        payload = {
            "platform": "supplier_xiecheng",
            "userName": account_,
            "token": cookieStr_
        }
        headers = {
            "Accept": "*/*",
            "Accept-Encoding": "gzip, deflate, br",
            "User-Agent": "PostmanRuntime-ApipostRuntime/1.1.0",
            "Connection": "keep-alive",
            "Content-Type": "application/json"
        }

        response = self.session.post(url, json=payload, headers=headers, verify=False, proxies=self.proxies,
                                     impersonate=self.CHROME_VERSION)
        logger.info(response.text)
        return response.json()

    def checkVerificationCode(self, email_1, uid_1, encryToken_, verifyCode):
        '''
        验证码核验
        :param email_1:
        :param uid_1:
        :param encryToken_:
        :param verifyCode:
        :return:
        '''
        headers = {
            'accept': 'application/json, text/plain, */*',
            'accept-language': 'zh-CN,zh;q=0.9',
            'cache-control': 'no-cache',
            'content-type': 'application/json',
            'origin': 'https://tbooking.ctrip.com',
            'pragma': 'no-cache',
            'priority': 'u=1, i',
            'referer': 'https://tbooking.ctrip.com/ntbooking/ntpage/login',
            'sec-ch-ua': '"Chromium";v="134", "Not:A-Brand";v="24", "Google Chrome";v="134"',
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': '"Windows"',
            'sec-fetch-dest': 'empty',
            'sec-fetch-mode': 'cors',
            'sec-fetch-site': 'same-origin',
            'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36'
        }
        json_data = {
            'account': email_1,
            'verificationCode': verifyCode,
            'encryToken': encryToken_,
            'uid': uid_1,
            'lang': 'zh-CN',
        }
        response = self.session.post(
            'https://tbooking.ctrip.com/ntbooking/ntapi/checkVerificationCode.xhtml',
            headers=headers,
            json=json_data,
            verify=False, impersonate=self.CHROME_VERSION, proxies=self.proxies
        )
        return json.loads(response.text)

    def crackSlide(self, originalTime, originalTimeStamp):
        print("开始校验判断是否有滑块！！")
        riskInspectResult = self.risk_inspect(originalTimeStamp)
        if riskInspectResult["code"] != 0 or riskInspectResult["message"] != "Success":
            print("获取验证接口报错")
            return

        process_value = riskInspectResult['result']['risk_info']['process_value']
        distance = SlideDealWith.getGapDistance(process_value)
        intervalTime = int(time.time() * 1000) - originalTime + 9000
        verifyObject = {
            'vid': originalTimeStamp,
            "ip": IP_ADDRESS,
            "uuid": str(uuid.uuid4()).replace('-', ''),
            "token": riskInspectResult['result']['token'],
            "rid": riskInspectResult['result']['rid'],
            "originalTimeStamp": originalTimeStamp,
            "pageId": 10651171056,
        }
        ## 生成轨迹存储至verifyObject
        SlideDealWith.get_slider_track(distance, intervalTime, verifyObject)

        crack_js = f"{BASE_DIR}/crack_js/supplier_crack.js"
        with open(crack_js, mode='r', encoding='utf-8') as f:
            tbookingJS = f.read()
        ctx = execjs.compile(tbookingJS)
        verifyJigsawParam = ctx.call('getVerifyJigsawParam', verifyObject)
        verifyJigsawResult = self.verify_jigsaw(verifyJigsawParam)
        return verifyJigsawResult, verifyObject

    @retry(tries=10, delay=10)
    def run(self):
        '''
        登录主方法
        :return:
        '''
        session_id = ""
        original_time = int(time.time() * 1000)
        # originalTimeStamp = f'{originalTime - 9000}.512aB13req4g'
        ##_0x1643cb = _0x29d880(_0xf5c62d['stringify'](_0x344fb6), 0x0),   源码中查看_0x344fb6的值就能看到
        original_time_stamp = f'{original_time - 9000}.2oqg06'
        print("开始获取滑块！！")
        try:
            process_type = ""
            verify_result = {}
            verify_obj = {}
            for i in range(5):
                verify_result, verify_obj = self.crackSlide(original_time, original_time_stamp)
                process_type = verify_result.get("result", {}).get("risk_info", {}).get("process_type", "")
                if process_type == "NONE":
                    print(f"第：{i}次获取滑块返回！！！！，滑块破解成功！！！")
                    break
                else:
                    print(f"第：{i}次获取滑块返回！！！！，滑块破解失败，正在重新获取滑块！！！process_type={process_type}")
                time.sleep(3)

            print(f"获取滑块后的返回类型，如果是None.则表示滑块成功。。process_type={process_type}")
            if verify_result['message'] == "Success" and process_type == "NONE":
                token = verify_result.get("result", {}).get("token", "")
                to_login_result = self.to_login(token, verify_obj)
                logger.info(f"调用登录接口返回：{to_login_result}!!")
                is_login_success = to_login_result.get("success", False)
                status_code = to_login_result.get('status', "")
                ##登录失败并且提示账户存在风险,请进行邮箱验证。或者登录成功
                if (is_login_success == False and status_code == 293) or is_login_success:
                    # TODO: 登录成功后需判定是否要获取邮箱验证码信息
                    ##成功则不需要二次验证
                    logger.info(f"是否登录成功，is_login_success={is_login_success}。登录不成功则需要进行二次邮箱校验！！！")
                    if not is_login_success:

                        ret_email = to_login_result.get("data", {}).get("email", "")
                        # if ret_email != self.email:
                        #     logger.error(
                        #         f"用户：{self.account}，登录失败，需要进行二次认证返回的邮箱：{ret_email},与数据库存储的邮箱：{self.email}不匹配！！！！")
                        #     raise exception_utils.VerifyCodeSendError("需要进行二次认证返回的邮箱与配置的邮箱不一致！！")

                        # 发送验证码
                        sending_time = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                        time.sleep(5)
                        ret_verification_code = self.getVerificationCode(self.account, self.pwd)
                        logger.info(f"开始发送邮箱验证码！！！！")
                        if not ret_verification_code.get("success", False):
                            raise exception_utils.VerifyCodeSendError("邮箱验证码发送失败")
                        # 获取邮箱验证码
                        verify_code = None
                        for n_ in range(6):
                            time.sleep(10)
                            verify_code = GetEmailMes(self.email, self.emailPassword, "xiecheng_supplier", "login").run(
                                sending_time)
                            if verify_code:
                                break
                        if not verify_code:
                            logger.error(f"获取邮箱验证码失败！！！！")
                            raise exception_utils.VerifyCodeGetError("邮箱验证码获取失败")

                        logger.info(f"获取邮箱验证码成功。验证码:{verify_code}")
                        verify_obj["email_verify_code"] = verify_code
                        to_login_result = self.to_login(None, verify_obj)
                        logger.info(f"第二次调用登录接口返回：{to_login_result}!!")

                    status_code = to_login_result.get("status", 0)
                    if status_code != 1:
                        logger.error(f"登录失败！状态码不正确!!!status_code={status_code}")
                        raise exception_utils.SubmitError("登录失败,状态码不正确！")
                    session_id = to_login_result.get("data", {}).get("sessionId", "")
                    logger.info(f"登录成功，获取到session_id={session_id}")
                else:
                    logger.error("账号密码提交失败")
                    raise exception_utils.SubmitError("账号密码提交失败")
            else:
                logger.error("滑块破解失败")
                raise exception_utils.SlideCrackingError("滑块破解失败")
        except Exception as e:
            logger.error(f"登录出现异常：{str(e)}")

        return session_id


def toLoginAllAccount(appendix_flags=None):
    ##登录所有账号,多个用户支持逗号分割
    query_condition = {"type": "0", "platform": "supplier_xiecheng", "appendix_flags": appendix_flags}
    accounts = get_accounts_by_condition(query_condition)
    logger.info(f"【携程供应商管理系统自动登录】查询出存在：{len(accounts)}个账号！！！appendix_flags={appendix_flags}")

    success_data = []
    for account in accounts:
        account_ = account.user_name
        password_ = account.password
        appendix_flag_ = account.appendix_flag
        email_ = account.email_name
        email_pwd_ = account.email_pwd
        logger.info(f"开始登录账号：{account_}")
        appendix_flag_token = {}
        try:
            supplier_management = SupplierManagementLogin(account_, password_, email_, email_pwd_)

            session_id = supplier_management.run()

            if session_id != "":
                # 调用接口回调入库
                logger.info(f"{account_}登录成功，调用入库接口！！")
                ##本地局域网服务器入库，给报表统计使用
                # ip1 = SEND_SERVER_IP1
                # supplier_management.sendUserDataToServer(account_, session_id, ip1)
                ##远端服务器入库，给AI使用
                ip2 = SEND_SERVER_IP2
                ret_json = supplier_management.sendUserDataToServer(account_, session_id, ip2)
                if ret_json.get("code", 0) == 200:
                    logger.info(f"appendix_flag={appendix_flag_}登录成功！！")
                    appendix_flag_token["appendixFlag"] = appendix_flag_
                    appendix_flag_token["token"] = session_id
                    success_data.append(appendix_flag_token)
        except Exception as e:
            logger.info(f'携程供应商管理系统后台账号：{account_}登录失败，请及时联系技术！')
        time.sleep(1)
    return success_data


if __name__ == "__main__":
    success_appendix_flags = toLoginAllAccount(appendix_flags="ctrip")
