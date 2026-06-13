import re
from datetime import datetime, timedelta
from urllib.parse import quote

import requests
import json

from apps.utils.loggings import monitor_ticket_change_log as logger


class AlipayScript:
    """支付宝脚本类"""

    def __init__(self):
        pass

    def get_cookie_value(self, cookie_str, cookie_name):
        """
        从cookie字符串中提取指定cookie的值
        
        Args:
            cookie_str: cookie字符串
            cookie_name: cookie名称
            
        Returns:
            str: cookie值，未找到返回空字符串
        """
        if not cookie_str or not cookie_name:
            return ""

        # 使用正则表达式匹配cookie值
        pattern = rf'{cookie_name}=([^;]+)'
        match = re.search(pattern, cookie_str)
        if match:
            return match.group(1)
        return ""

    def query_fund_account_detail(self, url, token, bill_user_id, begin_date_str, end_date_str, current_page):
        """
        查询资金账户明细
        
        Args:
            url: 基础URL
            token: 认证token（包含cookie）
            bill_user_id: 账单用户ID
            begin_date_str: 开始时间字符串
            end_date_str: 结束时间字符串
            current_page: 当前页码

        Returns:
            dict: 查询结果，失败返回None
        """
        try:
            # 构造查询URL
            setup1_url = f"{url}/enterprise/fundAccountDetail.json?_output_charset=utf-8"

            # 提取sessionId
            session_id = self.get_cookie_value(token, "_CHIPS-ALIPAYJSESSIONID")
            logger.info(f"【阿里】用户名：{bill_user_id}，sessionId={session_id}")

            # 拼接完整的token
            token = token + ";ALIPAYJSESSIONID=" + session_id

            # 构造请求头
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36",
                "Origin": "https://b.alipay.com",
                "Referer": "https://b.alipay.com",
                "Accept": "application/json, text/plain, */*",
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                "Cookie": token
            }

            # 构造请求体
            setup1_body_str = f"billUserId={bill_user_id}&pageNum={current_page}&pageSize=100&startDateInput={begin_date_str}&endDateInput={end_date_str}&showType=0&accountType=3&settleBillRadio=1&sortTarget=&sortType=&queryEntrance=1&querySettleAccount=false&switchToFrontEnd=true&_input_charset=gbk"
            logger.info(f"【阿里】查询资金账户明细，请求体: {setup1_body_str}")

            # 发送POST请求
            response = requests.post(
                setup1_url,
                headers=headers,
                data=setup1_body_str.encode('utf-8'),
                verify=False,
            )

            logger.info(f"【阿里】用户名：{bill_user_id}，billUserId：{bill_user_id}，response.body()：{response.text}")

            # 检查响应状态码
            if response.status_code != 200:
                logger.error(f"【阿里】用户名：{bill_user_id}，请求失败，状态码：{response.status_code}")
                return None

            # 解析JSON响应
            res_json = response.json()

            # 检查success字段
            if not res_json.get("success"):
                logger.error(f"【阿里】用户名：{bill_user_id}，执行步骤1失败。result={json.dumps(res_json, ensure_ascii=False)}")
                return None

            logger.info(f"【阿里】用户名：{bill_user_id}，查询成功")
            return res_json

        except Exception as e:
            logger.error(f"【阿里】查询资金账户明细异常: {e}")
            return None


if __name__ == "__main__":
    # 测试代码
    alipay_script = AlipayScript()

    # 测试get_cookie_value
    test_cookie = "_CHIPS-ALIPAYJSESSIONID=abc123; other_cookie=xyz"
    session_id = alipay_script.get_cookie_value(test_cookie, "_CHIPS-ALIPAYJSESSIONID")
    print(f"Session ID: {session_id}")
    url = "https://mbillexprod.alipay.com"
    token = 'cna=rwgKIS2gCTQCAQAAAAAcW/EK; mobileSendTime=-1; credibleMobileSendTime=-1; ctuMobileSendTime=-1; riskMobileBankSendTime=-1; riskMobileAccoutSendTime=-1; riskMobileCreditSendTime=-1; riskCredibleMobileSendTime=-1; riskOriginalAccountMobileSendTime=-1; spanner=QGpaFW4SXy9EXtClWMqo34FV1TsMu5gx4EJoL7C0n0A=; __TRACERT_COOKIE_bucUserId=2088921762410439; ctoken=PxQ3V28NAhOqBjcX; _CHIPS-ctoken=PxQ3V28NAhOqBjcX; rtk=c68+Et83+/VHocTlS6ZGL8tAJxgU3MnjTByD4eflUOD+3Mu0UJ1; jsh_t_c_e=jsh_t_0.8990806728288554; _CHIPS-ALIPAYJSESSIONID=RZ439gWnLx7iA4KBkcTbvT1aCJs60fauthGZ00RZ43; zone=GZ00G'
    # 从token中提取bill_user_id
    bill_user_id = alipay_script.get_cookie_value(token, "__TRACERT_COOKIE_bucUserId")
    print(f"Bill User ID: {bill_user_id}")
    begin_date_str = "2025-04-09 00:00:00"
    end_date_str = "2025-09-01 00:00:00"
    current_page = 1
    # 测试query_fund_account_detail
    result = alipay_script.query_fund_account_detail(url, token, bill_user_id, begin_date_str, end_date_str,
                                                     current_page)

    print(f"Query result: {result}")
