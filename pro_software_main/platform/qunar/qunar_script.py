import re
import os
import time
import base64
import requests
from apps.utils.loggings import web_app_log as logger
from apps.ddddocr.services import OCRService

# 初始化OCR服务
ocr_service = OCRService()
ocr = ocr_service.get_ocr()


class QunarScript:
    """去哪儿平台脚本"""

    def __init__(self):
        self.session = requests.Session()
        self.session.verify = False

    def login(self, user_name: str, password: str) -> str:
        """
        登录去哪儿平台
        
        Args:
            user_name: 用户名
            password: 密码
            
        Returns:
            str: 登录成功返回cookie字符串，失败返回空字符串
        """
        if not user_name or not password:
            logger.info(f"用户：{user_name}，调用登录接口，用户名或者密码为空")
            return ""
        
        ret_token = ""
        
        try:
            # setup1: 获取登录页面，提取验证码URL
            setup1_url = "https://mppm.qunar.com/qunarMerchantManager/login.do"
            
            headers1 = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36",
                "Origin": "https://dcp.qunar.com",
                "Referer": "https://dcp.qunar.com/accountSelect.do",
                "Accept": "text/plain, */*; q=0.01"
            }
            
            response1 = self.session.get(setup1_url, headers=headers1)
            response1_str = response1.text
            
            # 提取验证码图片URL
            img_url_match = re.search(r'img id="vcodeimg" src=(.+?)>', response1_str)
            if not img_url_match:
                logger.error(f"用户：{user_name}，获取验证码url为空")
                return ""
            
            img_url = img_url_match.group(1).strip('"').strip("'")
            logger.info(f"用户：{user_name}，获取到验证码URL：{img_url}")
            
            max_retries = 10
            retry_count = 0
            attempt_count = 0
            while retry_count < max_retries:
                attempt_count += 1
                try:
                    time.sleep(1)
                except Exception:
                    pass
                
                logger.info(f"用户：{user_name}，第{attempt_count}次尝试获取验证码（有效重试：{retry_count}/{max_retries}）...")
                
                response2 = self.session.get(img_url, headers=headers1)
                
                if response2.status_code != 200:
                    logger.error(f"用户：{user_name}，根据图片URL：{img_url}，获取数据失败，状态码：{response2.status_code}，不计入重试次数")
                    continue
                
                qn25_cookie = response2.cookies.get("QN25", "")
                setup4_cookie_str = f"QN25={qn25_cookie}"
                
                img_base64 = base64.b64encode(response2.content).decode('utf-8')
                
                logger.info(f"用户：{user_name}，开始调用ddddocr获取验证码图片！！")
                try:
                    img_code = ocr.classification(response2.content)
                except Exception as e:
                    logger.error(f"用户：{user_name}，OCR识别异常：{str(e)}，不计入重试次数")
                    continue
                
                if not img_code or len(img_code) != 4:
                    logger.info(f"用户：{user_name}，获取验证码失败，验证码为空或长度不等于4，不计入重试次数！！！imgCode={img_code}")
                    continue
                
                retry_count += 1
                logger.info(f"用户：{user_name}，第{retry_count}次获取验证码成功，imgCode={img_code}")

                try:
                    captcha_dir = os.path.join(os.path.dirname(__file__), "captcha_images")
                    os.makedirs(captcha_dir, exist_ok=True)
                    captcha_path = os.path.join(captcha_dir, f"{user_name}_captcha_{retry_count}.png")
                    with open(captcha_path, "wb") as f:
                        f.write(response2.content)
                    logger.info(f"用户：{user_name}，验证码图片已保存到：{captcha_path}，imgCode={img_code}")
                except Exception as e:
                    logger.error(f"用户：{user_name}，保存验证码图片异常：{str(e)}")
                
                setup4_body_tmp = "lmerchant={}&codeFlag=0&userName={}&passWord={}&codeinput={}&loginBtn=%E7%99%BB%E5%BD%95"
                setup4_body_str = setup4_body_tmp.format(user_name, user_name, password, img_code)
                
                headers4 = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36",
                    "Origin": "https://dcp.qunar.com",
                    "Referer": "https://dcp.qunar.com/accountSelect.do",
                    "Accept": "text/plain, */*; q=0.01",
                    "Content-Type": "application/x-www-form-urlencoded"
                }
                
                response4 = self.session.post(
                    setup1_url,
                    headers=headers4,
                    data=setup4_body_str,
                    cookies={"QN25": qn25_cookie}
                )
                
                if response4.status_code == 200:
                    if "当前用户" in response4.text:
                        cookies_dict = self.session.cookies.get_dict()
                        cookie_str = "; ".join([f"{k}={v}" for k, v in cookies_dict.items()])
                        logger.info(f"用户：{user_name}，去哪儿登录成功，获取到返回的cookies={cookie_str}！！！")
                        ret_token = cookie_str
                        break
                    else:
                        logger.info(f"用户：{user_name}，去哪儿登录失败，没有获取到sessionId!!!。")
                else:
                    logger.error(f"用户：{user_name}，登录请求失败，状态码：{response4.status_code}")
            
            return ret_token
            
        except Exception as e:
            logger.error(f"【去哪儿登录】用户：{user_name}，执行过程中出现异常：{str(e)}")
            return ""

    def get_account_num(self, date_time_str: str, token: str) -> requests.Response:
        """
        获取账户数量
        
        Args:
            date_time_str: 日期时间字符串，格式如 "2026-04-10"
            token: 认证token/cookie
            
        Returns:
            requests.Response: HTTP响应对象，失败返回None
        """
        try:
            # 构造URL
            setup1_url_tmp = "https://dcp.qunar.com/getAccountNum.do?accountType=QUNAR&accountingType=99&status=1&orderid=&createtimeStr={}&createtimeEndStr={}&accCurId=CNY"
            setup1_url = setup1_url_tmp.format(date_time_str, date_time_str)
            
            logger.info(f"【去哪儿查询账户】请求URL：{setup1_url}")
            
            # 设置请求头
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36",
                "Origin": "https://dcp.qunar.com",
                "Referer": "https://dcp.qunar.com/accountSelect.do",
                "Accept": "text/plain, */*; q=0.01",
                "Cookie": token
            }
            
            # 发送POST请求
            response = self.session.post(
                setup1_url,
                headers=headers
            )
            
            # 检查响应状态码
            if response.status_code != 200:
                logger.error(f"【去哪儿查询账户】请求失败，状态码：{response.status_code}")
                return None
            
            logger.info(f"【去哪儿查询账户】请求成功，状态码：{response.status_code}")
            return response
            
        except Exception as e:
            logger.error(f"【去哪儿查询账户】执行过程中出现异常：{str(e)}")
            return None


if __name__ == "__main__":
    # 测试代码
    pass
