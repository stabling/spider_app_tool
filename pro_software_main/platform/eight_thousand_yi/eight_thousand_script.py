import random
import string
import base64
import re

import cv2
import numpy as np
import requests
from apps.utils.loggings import web_app_log as logger
from apps.models.yuetu_account import YuetuAccount
from apps.ddddocr.services import OCRService

###setup2 识别验证码
ocr = OCRService().get_ocr()


class EightThousandYiScript:
    """八千亿平台脚本"""

    def __init__(self):
        self.session = requests.Session()
        self.session.verify = False

    def in_stream_to_base64_str(self, input_stream):
        """将输入流转换为Base64字符串"""
        return base64.b64encode(input_stream.read()).decode('utf-8')

    def remove_lines_and_noise(self, image_bytes):
        """去除干扰线和噪点"""
        # 读取图片
        nparr = np.frombuffer(image_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

        # 转为灰度
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

        # 方法1: 形态学操作去除细线
        kernel = np.ones((2, 2), np.uint8)
        # 开运算去除小噪点
        opening = cv2.morphologyEx(gray, cv2.MORPH_OPEN, kernel)

        # 方法2: 使用霍夫变换检测并去除直线
        edges = cv2.Canny(opening, 50, 150, apertureSize=3)
        lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=50,
                                minLineLength=30, maxLineGap=10)

        if lines is not None:
            # 将检测到的直线涂白（去除）
            mask = np.ones_like(gray) * 255
            for line in lines:
                x1, y1, x2, y2 = line[0]
                cv2.line(mask, (x1, y1), (x2, y2), 0, 2)
            result = cv2.bitwise_and(opening, mask)
        else:
            result = opening

        # 二值化
        _, binary = cv2.threshold(result, 127, 255, cv2.THRESH_BINARY_INV)

        # 转回bytes
        _, buffer = cv2.imencode('.png', binary)
        return buffer.tobytes()

    def login(self, user_name, password):
        """
        登录八千亿平台
        
        Args:
            account: 账户对象，包含 user_name, password, id
            
        Returns:
            str: 登录成功返回cookie，失败返回None
        """

        try:
            # 生成随机字符串
            randomStr = str(random.random())  # 例如: "0.5412202415518617"
            randomSessionId = ''.join(random.choices(string.ascii_lowercase + string.digits, k=2))

            # 构造cookie
            cookieStr = "ASP.NET_SessionId=khgiito1kg4jgpayv2thpfaa"

            # 尝试获取验证码，最多重试10次
            imgCode = None
            max_retries = 10
            for retry_count in range(1, max_retries + 1):
                logger.info(f"用户：{user_name}，第{retry_count}次尝试获取验证码...")

                # setup1: 获取验证码图片
                randomStr = str(random.random())  # 每次重试生成新的随机字符串
                setup1Url = f"http://gj.8000yi.com/Controls/ValidateReg.ashx?{randomStr}"

                headers1 = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36",
                    "Referer": "http://gj.8000yi.com/?",
                    "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
                    "Cookie": cookieStr
                }

                response1 = self.session.get(setup1Url, headers=headers1)

                # 如果状态码不为200，则返回失败
                if response1.status_code != 200:
                    logger.error(f"用户：{user_name}，获取数据失败，返回状态码不为200！！！")
                    return None

                ##去除干扰线
                # processed_img = self.remove_lines_and_noise(response1.content)
                ##调用验证码识别接口
                imgCode = ocr.classification(response1.content)

                if imgCode and len(imgCode) == 4:
                    logger.info(f"用户：{user_name}，第{retry_count}次获取验证码成功，imgCode={imgCode}")
                    break
                else:
                    logger.warning(
                        f"用户：{user_name}，第{retry_count}次获取验证码失败，验证码为空或长度不等于4，将重新获取...imgCode={imgCode}")
                    if retry_count == max_retries:
                        logger.error(f"用户：{user_name}，已重试{max_retries}次，验证码识别仍然失败，终止登录流程")
                        return None



            # setup3: 登录
            setup3Url = "http://gj.8000yi.com/Default.aspx"
            setup3BodyTmp = "Action=Login&UserName={}&Password={}&ValidCode={}"
            setup3BodyStr = setup3BodyTmp.format(user_name, password, imgCode)

            headers3 = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36",
                "Origin": "http://gj.8000yi.com",
                "Referer": "http://gj.8000yi.com/?",
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                "Cookie": cookieStr
            }

            response3 = self.session.post(
                setup3Url,
                headers=headers3,
                data=setup3BodyStr
            )

            ret3Status = response3.status_code

            if ret3Status != 200:
                logger.error(f"用户：{user_name}，登录失败，返回状态码不为200！！！")
                return None

            if "OK|0" not in response3.text:
                logger.error(f"用户：{user_name}，登录失败，返回信息为：{response3.text}")
                return None

            logger.info(f"用户：{user_name}，登录成功！")

            # setup4: 获取主页数据
            setup4Url = "http://gj.8000yi.com/Index.aspx"

            headers4 = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
                "Cookie": cookieStr
            }

            response4 = self.session.get(setup4Url, headers=headers4)

            ret4Status = response4.status_code
            if ret4Status != 200:
                logger.error(f"用户：{user_name}，获取首页数据失败，返回状态码不为200！！！")
                return None

            # setup5: 获取前端登录页面跳转地址
            setup5Url = "http://gj.8000yi.com/Wallet/WalletLogin.aspx"

            headers5 = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36",
                "Cookie": cookieStr
            }

            response5 = self.session.get(setup5Url, headers=headers5, allow_redirects=False)

            ret5Status = response5.status_code
            if ret5Status != 302:
                logger.error(f"用户：{user_name}，获取前端登录页面跳转地址，返回状态码不为302！！！ret5Status={ret5Status}")
                return None

            setup6Url = response5.headers.get("Location")
            logger.info(f"用户：{user_name}，获取前端登录页面跳转地址，跳转地址setup6Url：{setup6Url}")

            # setup6: 跟随第一次重定向
            response6 = self.session.get(setup6Url, headers=headers5, allow_redirects=False)

            ret6Status = response6.status_code
            if ret6Status != 302:
                logger.error(f"用户：{user_name}，获取前端登录页面跳转地址，返回状态码不为302！！！ret6Status={ret6Status}")
                return None

            setup7Url = response6.headers.get("Location")
            logger.info(f"用户：{user_name}，获取前端登录页面跳转地址，跳转地址setup7Url：{setup7Url}")

            # setup7: 跟随第二次重定向
            response7 = self.session.get(setup7Url, headers=headers5, allow_redirects=False)

            ret7Status = response7.status_code
            if ret7Status != 302:
                logger.error(f"用户：{user_name}，获取前端登录页面跳转地址，返回状态码不为302！！！ret7Status={ret7Status}")
                return None

            logger.info(f"用户：{user_name}，访问地址setup7Url：{setup7Url}。获取的响应：{response7.text}")

            # setup8: 登录8000yi钱包
            setup8Url = "http://wallet.8000yi.com/HomeIndex/LoginMain"
            logger.info(f"用户：{user_name}，开始登录8000yi钱包主url：{setup8Url}")

            response8 = self.session.get(setup8Url, headers=headers5, allow_redirects=False)

            ret8Status = response8.status_code
            if ret8Status != 302:
                logger.error(f"用户：{user_name}，登录8000yi钱包，返回状态码不为302！！！ret8Status={ret8Status}")
                return None

            logger.info(f"用户：{user_name}，访问地址setup7Url：{setup7Url}。获取的响应：{response7.text}")

            # setup9: 获取用户钱包数据和RequestVerificationToken
            setup9Url = "http://wallet.8000yi.com/Records/RecorDayBill"

            response9 = self.session.get(setup9Url, headers=headers5)

            ret9Status = response9.status_code
            logger.info(f"ret9Status={ret9Status}")
            if ret9Status != 200:
                logger.error(f"用户：{user_name}，获取用户钱包返回状态码不正确！！！")
                return None

            # 获取响应中的cookie
            requestVerificationToken = response9.headers.get('Set-Cookie', '')

            # 从HTML中提取__RequestVerificationToken
            match = re.search(r'name="__RequestVerificationToken".*?value="(.*?)"', response9.text)
            requstBodyVerificationToken = match.group(1) if match else ""

            # 拼装新的cookie
            cookieStr = cookieStr + ";" + requestVerificationToken + ";request_verifycation_token=" + requstBodyVerificationToken
            logger.info(
                f"用户：{user_name}，获取用户钱包返回状态码为200，拼装新的cookie：{cookieStr}")
            return cookieStr

        except Exception as e:
            logger.error(f"【八千亿登录】用户：{user_name}，执行过程中出现异常：{str(e)}")
            return None


if __name__ == "__main__":
    # 测试代码
    pass
