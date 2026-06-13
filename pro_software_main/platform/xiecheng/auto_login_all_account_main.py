# encoding=utf-8
import json
import time
import uuid
import math
import base64
import execjs
import random

import requests
import re
from urllib.parse import urlparse, parse_qs
import datetime

from apps.common.constants import BASE_DIR
from apps.dao.yuetu_account_dao import get_accounts_by_condition
from apps.utils import exception_utils
from apps.utils.email_utils import GetEmailMes
from apps.utils.loggings import auto_login_all_account_log as logger
from retry import retry
from apps.ddddocr.services import OCRService

IP_ADDRESS = "127.0.0.1"
SEND_SERVER_IP1 = "192.168.1.117"
SEND_SERVER_IP2 = "spiders.gloryholiday.com"

det = OCRService().det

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


class TbookinLogin:

    def __init__(self, account_, password_, email_, emailPassword_):
        '''
        :param account_: 账号
        :param password_: 密码
        '''
        self.account = account_
        self.pwd = password_
        self.email = email_
        self.emailPassword = emailPassword_
        self.session = requests.session()
        # # 移除所有环境代理影响
        self.session.trust_env = False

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
        crack_js = f"{BASE_DIR}/crack_js/crack.js"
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
            headers=headers,
            json=json_data, verify=False
        )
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
            headers=headers,
            json=json_data, verify=False
        )
        return json.loads(response.text)

    def toLogin(self, verifyJigsawParam, verifyObject):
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
            'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36',
        }

        json_data = {
            'userName': self.account,
            'pwd': verifyJigsawParam['pwd'],
            'securityToken': verifyJigsawParam['securityToken'],
            'codeVersion': '2.0.28',
            'rmsToken': f'fp=&vid={verifyObject["vid"]}&pageId=10650052332&r={verifyObject["uuid"]}&ip={verifyObject["ip"]}&rg=undefined&kpData=0_0_0&kpControl=0_0_0-0_0_0&kpEmp=0_0_0_0_0_0_0_0_0_0-0_0_0_0_0_0_0_0_0_0-0_0_0_0_0_0_0_0_0_0&screen=1536x864&tz=+8&blang=zh-CN&oslang=zh-CN&ua=Mozilla%2F5.0%20(Windows%20NT%2010.0%3B%20Win64%3B%20x64)%20AppleWebKit%2F537.36%20(KHTML%2C%20like%20Gecko)%20Chrome%2F134.0.0.0%20Safari%2F537.36&d=tbooking.ctrip.com&v=25&kpg=6_0_0_0_11252_10_0_0_0_0&adblock=F&cck=F',
            'resolutionDetail': 'ScreenWidth:1536px;ScreenHeight:864px;',
        }
        response = self.session.post(
            'https://tbooking.ctrip.com/ntbooking/ntapi/login.xhtml',
            headers=headers,
            json=json_data,
            verify=False
        )
        return json.loads(response.text)

    def getVerificationCode(self, email_, uid_, token_):
        '''
        发送验证码
        :param email_:
        :param uid_:
        :param token_:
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
            'account': email_,
            'agent': 'mozilla/5.0 (windows nt 10.0; win64; x64) applewebkit/537.36 (khtml, like gecko) chrome/134.0.0.0 safari/537.36',
            'uid': uid_,
            'lang': 'zh-CN',
            'token': token_,
            'codeVersion': '2.0.28',
        }
        response = self.session.post(
            'https://tbooking.ctrip.com/ntbooking/ntapi/getVerificationCode.xhtml',
            headers=headers,
            json=json_data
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
            cookies=cookieDict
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
            cookies=cookieDict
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
            data='ticket=' + token + '&duid=&domain=.ctrip.com&sysid=' + sysid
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
            cookies=cookieDict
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
            "platform": "xiecheng",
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

        response = requests.request("POST", url, json=payload, headers=headers)
        print(response.text)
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
            json=json_data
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
            "originalTimeStamp": originalTimeStamp
        }
        ## 生成轨迹,存储至verifyObject
        SlideDealWith.get_slider_track(distance, intervalTime, verifyObject)

        crack_js = f"{BASE_DIR}/crack_js/crack.js"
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
        originalTime = int(time.time() * 1000)
        originalTimeStamp = f'{originalTime - 9000}.512aB13req4g'
        print("开始获取滑块！！")
        try:

            process_type = ""
            verifyJigsawResult = {}
            verifyObject = {}
            for i in range(5):
                verifyJigsawResult, verifyObject = self.crackSlide(originalTime, originalTimeStamp)
                process_type = verifyJigsawResult.get("result", {}).get("risk_info", {}).get("process_type", "")
                if process_type == "NONE":
                    print(f"第：{i}次获取滑块返回！！！！，滑块破解成功！！！")
                    break
                else:
                    print(f"第：{i}次获取滑块返回！！！！，滑块破解失败，正在重新获取滑块！！！process_type={process_type}")
                time.sleep(3)

            print(f"获取滑块后的返回类型，如果是None.则表示滑块成功。。process_type={process_type}")
            if verifyJigsawResult['message'] == "Success" and process_type == "NONE":
                encrypt_pwd_file = f'{BASE_DIR}/crack_js/encrypt_pwd.js'
                print(f"encrypt_pwd_file={encrypt_pwd_file}")
                with open(encrypt_pwd_file, mode='r', encoding='utf-8') as f:
                    loginJS = f.read()
                ctx = execjs.compile(loginJS)
                verifyJigsawParam = ctx.call('getEncryptResult', verifyJigsawResult['result']['token'], self.pwd)
                print("密码加密成功！！，开始判断是否需要二次验证！！")
                toLoginResult = self.toLogin(verifyJigsawParam, verifyObject)
                print(f"调用登录接口返回：{toLoginResult}!!")
                if toLoginResult['isValid'] and toLoginResult['code'] == "200":
                    # TODO: 登录成功后需判定是否要获取邮箱验证码信息
                    email_1 = toLoginResult["tbkUser"]["email"]
                    ifNeedDoubleVerify = toLoginResult["tbkUser"]["ifNeedDoubleVerify"]
                    encryToken_ = toLoginResult["tbkUser"]["encryToken"]
                    uid_1 = toLoginResult["tbkUser"]["uid"]
                    print(f"登录成功,判断是否需要二次验证:{ifNeedDoubleVerify}")
                    if ifNeedDoubleVerify:
                        verifyJigsawResult_1, verifyObject_1 = self.crackSlide(originalTime, originalTimeStamp)
                        # print(f"verifyJigsawResult_1={verifyJigsawResult_1}")
                        if verifyJigsawResult_1['message'] == "Success":
                            token_1 = verifyJigsawResult_1['result']['token']
                            # 发送验证码
                            sendingTime = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                            time.sleep(5)
                            getVerificationCodeResult = self.getVerificationCode(email_1, uid_1, token_1)
                            if getVerificationCodeResult["code"] != 0 or getVerificationCodeResult[
                                "message"] != "success":
                                raise exception_utils.VerifyCodeSendError("邮箱验证码发送失败")
                            # 获取邮箱验证码
                            verifyCode = None
                            for n_ in range(6):
                                time.sleep(10)
                                verifyCode = GetEmailMes(self.email, self.emailPassword, "tbooking", "login").run(
                                    sendingTime)
                                if verifyCode:
                                    break
                            if not verifyCode:
                                raise exception_utils.VerifyCodeGetError("邮箱验证码获取失败")
                            checkVerificationCodeResult = self.checkVerificationCode(email_1, uid_1, encryToken_,
                                                                                     verifyCode)
                            if checkVerificationCodeResult["code"] == 0 and checkVerificationCodeResult[
                                "message"] == "成功":
                                cookieDict = self.session.cookies.get_dict()
                                cookieStr = ''
                                for k_, v_ in cookieDict.items():
                                    cookieStr += f'{k_}={v_}; '
                                return cookieStr, cookieDict
                            else:
                                raise exception_utils.VerifyCodeCheckError("邮箱验证码核验失败")
                        else:
                            raise exception_utils.SlideCrackingError("滑块破解失败")
                    else:
                        cookieDict = self.session.cookies.get_dict()
                        cookieStr = ''
                        for k_, v_ in cookieDict.items():
                            cookieStr += f'{k_}={v_}; '
                        return cookieStr, cookieDict
                else:
                    print("账号密码提交失败")
                    raise exception_utils.SubmitError("账号密码提交失败")
            else:
                print("滑块破解失败")
                raise exception_utils.SlideCrackingError("滑块破解失败")
        except Exception as e:
            print(e)


def toLoginAllAccount():
    ##每日自动登录所有账号

    query_condition = {"type": "0", "platform": "xiecheng"}
    accounts = get_accounts_by_condition(query_condition)
    logger.info(f"【携程自动登录】查询出存在：{len(accounts)}个账号！！！")

    success_data = []
    for account in accounts:
        account_ = account.user_name
        password_ = account.password

        email_ = account.email_name
        email_pwd_ = account.email_pwd
        logger.info(f"开始登录账号：{account_}")
        try:
            tbookingLogin = TbookinLogin(account_, password_, email_, email_pwd_)
            cookieStr_, cookieDict = tbookingLogin.run()
            logger.info(f"登录账号：{account_}运行成功！！！BASE_DIR={BASE_DIR}")

            ##获取bticket参数
            cookieDict = tbookingLogin.getCookieBticket(account_, cookieDict)
            ##获取获取SO007147_CTX参数
            cookieStr_ = tbookingLogin.getCookieCtx(account_, cookieDict)
            if (cookieStr_ != ""):
                # 调用接口回调入库
                logger.info(f"{account_}登录成功，调用入库接口！！")
                ##本地局域网服务器入库，给报表统计使用
                ip1 = SEND_SERVER_IP1
                tbookingLogin.sendUserDataToServer(account_, cookieStr_, ip1)
                ##远端服务器入库，给AI使用
                ip2 = SEND_SERVER_IP2
                ret_json= tbookingLogin.sendUserDataToServer(account_, cookieStr_, ip2)
            success_data.append(account_)
        except Exception as e:
            logger.info(f'携程tbooking后台账号：{account_}登录失败，请及时联系技术！')
        time.sleep(1)
    return success_data


if __name__ == "__main__":
    # while True:
    #     success_data = toLoginAllAccount()
    #     logger.info(f'当天已成功登录的账号有：{success_data}，等待明天再次执行登录')
    #     # 休眠一天
    #     time.sleep(60 * 60 * 24)


    while True:
        try:
            now = datetime.datetime.now()
            # 设置下一次执行时间为当天的7点
            next_run_time = now.replace(hour=7, minute=0, second=0, microsecond=0)
            # 如果当前时间已经超过了7点，则将下一次执行时间设置为第二天的7点
            if now >= next_run_time:
                next_run_time += datetime.timedelta(days=1)

            sleep_seconds = (next_run_time - now).total_seconds()
            logger.info(
                f"下一次执行时间: {next_run_time.strftime('%Y-%m-%d %H:%M:%S')}")
            time.sleep(sleep_seconds)
            success_data = toLoginAllAccount()
            logger.info(f'当天已成功登录的账号有：{success_data}，等待明天再次执行登录')
        except KeyboardInterrupt:
            logger.info("程序被手动中断，正在退出...")
            break
        except Exception as e:
            logger.error(f"发生未处理的严重错误: {e}")