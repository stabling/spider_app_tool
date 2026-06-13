import logging
import sys
import uuid

import requests
import urllib3

# ========== JS加密相关代码的Python实现 ==========
import hashlib
import base64
from Crypto.PublicKey import RSA
from Crypto.Cipher import PKCS1_v1_5
import urllib.parse

from apps.ddddocr.services import OCRService

RSAPublicKey = """MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQCv8Tn5obWBiqKAuOEJO8g9BFAaziR8FmBFZWDHZHtuMfIJzJ4WW1LsLfg76Fk4DQND9ddpWjV6vhym1xuZ+d1WjzYdgY+FblSKIjlx0HjgCC4VzRnx0Hj2HH+Y3euLOJ+MNYdsgePUV/O0ua1fxKzbQqg0TqIR0HMJFlnw3QAvWwIDAQAB"""

###setup2 识别验证码
ocr = OCRService().get_ocr()

def getMD5(t):
    try:
        m = hashlib.md5()
        m.update(t.encode('utf-8'))
        return m.hexdigest()
    except Exception as n:
        return ""


def getRSA(t):
    try:
        key_str = (
                "-----BEGIN PUBLIC KEY-----\n" + RSAPublicKey + "\n-----END PUBLIC KEY-----"
        )
        rsakey = RSA.importKey(key_str)
        cipher = PKCS1_v1_5.new(rsakey)
        encrypted = cipher.encrypt(t.encode('utf-8'))
        return base64.b64encode(encrypted).decode('utf-8')
    except Exception as i:
        return ""


def getMD5Value(t):
    try:
        n = t or {}
        r = n.get('mobile', '')
        i = n.get('slideToken', '')
        s = n.get('appcode', '')
        o = f"{r}|{i}|{s}"
        a = getMD5(o)
        return a
    except Exception as l:
        return ""


def getRSAValue(t):
    import time
    n = int(time.time() * 1000)
    try:
        r = getMD5Value(t)
        i = f"{r}&{n}"
        print(i)
        s = getRSA(i)
        return urllib.parse.quote(s)
    except Exception as o:
        return ""


if __name__ == '__main__':
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    logging.basicConfig(level=logging.INFO, filename='../test.log',  # 指定日志文件名（默认存储在当前工作目录）
                        filemode='a',  # 文件模式：'a' 表示追加（默认），'w' 表示覆盖
                        format='%(asctime)s - %(levelname)s - %(message)s')

    # 添加控制台处理器
    console_handler = logging.StreamHandler()  # 默认输出到sys.stderr
    console_handler.setLevel(logging.INFO)  # 设置级别
    formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    console_handler.setFormatter(formatter)
    # 将处理器添加到根日志器
    logging.getLogger().addHandler(console_handler)

    ##setup1 获取验证码图片
    random_uuid = uuid.uuid4()
    setup1_url = f"https://fuwu.qunar.com/ota/captcha?uuid={random_uuid}&length=40&width=106"
    common_headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "referer": "https://fuwu.qunar.com/",
        "Origin": "https://fuwu.qunar.com"
    }
    logging.info(f"setup1_url={setup1_url}")
    setup1_response = requests.get(setup1_url, headers=common_headers, verify=False)
    logging.info(f"获取验证码返回状态码：{setup1_response.status_code}")


    valid_code = ocr.classification(setup1_response.content)

    if len(valid_code) != 4:
        logging.error(f"【识别验证码】验证码识别错误，识别长度不正确！！ valid_code={valid_code}")
        sys.exit(1)

    logging.info(f"【识别验证码】识别成功！！验证码：{valid_code}")

    ##setup3 调用接口校验验证码是否正确。
    setup3_url = f"https://fuwu.qunar.com/ota/verifyCaptcha?uuid={random_uuid}&code={valid_code}"

    setup3_response = requests.get(setup3_url, headers=common_headers, verify=False)
    if setup3_response.status_code != 200:
        logging.error(f"【验证验证码】验证码验证失败！！返回状态码：{setup3_response.status_code}")
        sys.exit(1)

    setup3_ret_json = setup3_response.json()
    logging.info(f"【验证验证码】返回内容：{setup3_ret_json}")

    ###setup4 发送短信接口
    setup4_url = "https://fuwu.qunar.com/ota/sendmessage"
    mobile = "13266897406"
    setup4_body_json = {"phoneLogin": True, "type": "3", "usersource": "ucenter", "mobile": mobile, "prenum": "86"}
    setup4_headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "referer": "https://fuwu.qunar.com/",
        "Origin": "https://fuwu.qunar.com",
        "Content-Type": "application/json"
    }

    setup4_response = requests.session().post(setup4_url, headers=setup4_headers, json=setup4_body_json,
                                              verify=False)
    if setup4_response.status_code != 200:
        logging.error(f"【发送验证码】验证码发送失败！！返回状态码：{setup4_response.status_code}")
        sys.exit(1)

    setup4_ret_json = setup4_response.json()
    logging.info(f"【发送验证码】返回内容：{setup4_ret_json}")

    ##老版本的

    ## 获取去哪儿验证码滑块返回的cst
    # setup1_url = "https://vercode.qunar.com/inner/captcha/snapshot"
    #
    # setup1_headers = {
    #     "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    #     "Content-Type": "text/plain;charset=UTF-8",
    #     "referer": "https://user.qunar.com/",
    #     "Origin": "https://user.qunar.com"
    # }
    #
    # setup1_body_str = '{"data":"9ERRcrGAE9CBN1y9fq/LVOHKR8HfzVnnhe8MixPU7/hUcM2Dyw+0EiXqkqS9xvXxHR4Y8aISrfhry+m4j4XtJSriHD55bpUwPSjFRxhRKl7bwIYdS4ceo1kLfu+9Hxv4Pf1bQK7GBdkHOn+pynXZ5rf/Cry06pPfR/Hf7BrFSk1rvLNqcTBvq6730+O1VcEkBJTDTx/lnSA+jwK9ypQ44HRjonU347dLl4qbCximrSN8OVHcFUXgOfIv0B8qpw/NGJBsICcW13u/6VrdJ1k9ix7bF3Y0GQPFBFPf10dEwgAr9pqnt78xazLdoxCL5Xo/nYV0SuRsrZyUvUZ1mwVQBlkkquDjeDHsRQGDmb78lUyADVsTmCn8ZTWvbIjMZngvFbB4sho0ZoFGS4zzh2JnonOTcDW+Y5ctONn5XKtOSBXzFm+ufF7rrdDwYz14iP/FSU5Ns4DIJdyaP7mqD7ghaezlSmL9t6qFanUzVzOpz6sUOuGvD1Mn5uLwwTvc/X3Q9Sj06pK+78iO6BVkxrHc5/1vB4mxj2q6QiquxVnb48XlgOidCz/VOgfGOci94EsMR6IZbrOAtcIS9RNkOHu0P/G2yNNJc372MPQtfjnzRwKFf8VcRH/zsFhQuA/KZSDqYQBU/4L4Drj8BGNSF38kUPU2GkEFTTigl5RrL1qEBX7xXK+6PIjrKcYC0HlDR0UvuCsNbVla1HqHIvM5iooVIw==","orca":2,"appCode":"register_pc","cs":"pc"}'
    # setup1_response = requests.post(setup1_url, headers=setup1_headers, proxies=get_local_proxy_ip(), data=setup1_body_str, verify=False)

    # slideToken = "46fe6843f2b35ba50f2fa84934e10eb0"
    # mobile = "13266897406"
    # ##
    # t = {"mobile": mobile, "slideToken": slideToken, "appcode": 'register_pc'}
    # t1 = getRSAValue(t)
    #
    # setup2_url = "https://user.qunar.com/weblogin/sendLoginCode"
    #
    # setup2_headers = {
    #     "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    #     "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
    #     "referer": "https://user.qunar.com/",
    #     "Origin": "https://user.qunar.com",
    #     "Cookie": f"QN1=00013a8027c471b88d48fa46; ctt_june=1683616182042##iK3wWRPnWUPwawPwa%3DXOWSXmWR3nVKoRXSjOW%3DGhEKiRXSHDWSHRXsiIWDjsiK3siK3saKg%3DVKvsasg%2BWSv%3DVuPwaUvt; JSESSIONID=0F4EFC7014CED5E035A770701557D6B1; ariaDefaultTheme=undefined; QN271AC=register_pc; _i=K11zeAwkDlyyy30OcOkMVawasCpy; ctf_june=1683616182042##iK3waKawawPwawPwaskGEKPNWDkDEKoIaKawVRiIXPXsWRaNVRanXKtNaK2NiK3siK3saKgAas3OaRXwaSv8WhPwaUvt; cs_june=84f7873438b355cb820391146f7f028eeb34ce1678bd05eb96a09eebe3d133670b3d79ffb27dfec1b3bcd2bc63d5fdbccff6c2b9b93a22e4cb86d391d2cc3078b17c80df7eee7c02a9c1a6a5b97c11796c477d19300ebe0ac59197b9d5247fdd5a737ae180251ef5be23400b098dd8ca; QN271SL={slideToken}; QN271RC={slideToken}",
    #     "Q-usersc-qtoken": t1
    # }

    # setup2_body_str = f"usersource=&source=&ret=http%3A%2F%2Ffuwu.qunar.com%2Fuserpass%2Fclean&ref=&business=&pid=&originChannel=&activityCode=&origin=&mobile={mobile}&prenum=86&loginSource=1&slideToken={slideToken}&smsType=0&appcode=register_pc"
    # setup2_response = requests.post(setup2_url, headers=setup2_headers, proxies=get_local_proxy_ip(),
    #                                 data=setup2_body_str, verify=False)
    # print(t1)

    ###新版本
