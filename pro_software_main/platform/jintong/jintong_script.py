from urllib.parse import quote
import requests
from apps.utils.loggings import web_app_log as logger
from apps.models.yuetu_account import YuetuAccount


class JinTongScript:
    """今通平台脚本"""

    def __init__(self):
        self.session = requests.Session()
        self.session.verify = False

    def login(self, account: YuetuAccount):
        """
        登录并下载余额日报表

        Args:
            account: 账户对象，包含 userName, password, id, token
            dateTimeStr: 日期字符串，格式为 yyyy-MM-dd
            saveFile: 保存文件的路径

        Returns:
            bool: 是否成功
        """
        userName = account.user_name
        password = account.password
        token = account.token if hasattr(account, 'token') else ""

        # 登录
        loginUrl = "https://pay.jintong.net/login.htm"
        loginBodyTmp = "memberType=2&loginName={}&operatorName=admin&passWord={}"
        loginBodyStr = loginBodyTmp.format(quote(userName), password)

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
            "Content-Type": "application/x-www-form-urlencoded",
            "Origin": "https://pay.jintong.net",
            "Referer": "https://pay.jintong.net",
            "Accept": "gzip, deflate, br"
        }

        try:
            loginRes = self.session.post(
                loginUrl,
                headers=headers,
                data=loginBodyStr,
                allow_redirects=False  # 禁止自动跟随重定向
            )

            # 如果是302跳转，则说明登录成功
            if loginRes.status_code != 302:
                logger.error(f"【今通】用户名：{userName},登录失败！！！状态码：{loginRes.status_code}")
                return False

            # 获取登录后的cookie
            loginCookies = loginRes.headers.get('Set-Cookie', '')
            token = f"JinPay=pay2; corp_loginName=finance%40gloryfare.com; {loginCookies.replace('Path=/', '')}"
            logger.info(f"【今通】用户名：{userName},登录成功！！！cookie={token}")
            return token




        except Exception as e:
            logger.error(f"【今通】执行过程中出现异常：{str(e)}")
            return False


if __name__ == "__main__":
    # 测试代码
    pass
