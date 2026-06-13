from datetime import time
from time import sleep

from apps.dao.yuetu_account_dao import get_accounts_by_condition, updateTokenById
from apps.utils.loggings import web_app_log as logger
import requests
from apps.platform.third.yilvxing_script import YilvxingXy, shumei_register, detect_distance, shumei_verify

session = requests.Session()
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:135.0) Gecko/20100101 Firefox/135.0",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.5",
    "Accept-Encoding": "gzip, deflate, br, zstd",
    "Referer": "https://www.etravelb2b.com/",
    "Origin": "https://www.etravelb2b.com",
}

# 测试接口配置
TEST_NOTICE_ID = "136"
TEST_URL = f"https://www.etravelb2b.com/crm/common/usernotice/findDetailById"
TEST_HEADERS = {
    "accept": "application/json, text/plain, */*",
    "accept-language": "zh-CN,zh;q=0.9",
    "cache-control": "no-cache",
    "pragma": "no-cache",
    "priority": "u=1, i",
    "referer": f"https://www.etravelb2b.com/crm/common/usernotice/detailPage?noticeId={TEST_NOTICE_ID}",
    "sec-ch-ua": '"Chromium";v="148", "Google Chrome";v="148", "Not/A)Brand";v="99"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-origin",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36"
}

def get_rid():
    ylx_xy = YilvxingXy()
    # 1. 获取公钥
    logger.info("\n[1/4] 获取 RSA 公钥...")
    public_key = ylx_xy.get_public_key()
    logger.info(f"  公钥: {public_key[:40]}...")

    rid = ""
    # 2. 数美滑块
    logger.info("\n[2/4] 数美滑块验证...")
    max_retry = 10
    for attempt in range(max_retry):
        logger.info(f"  尝试 {attempt + 1}/{max_retry}...")

        reg = shumei_register(session)
        logger.info(f"  rid: {reg['rid']}")

        distance = detect_distance(reg["bg_url"], reg["fg_url"], session)
        logger.info(f"  滑动距离: {distance}px")

        result = shumei_verify(session, reg, distance)
        logger.info(f"  结果: {result.get('riskLevel')}")

        if result.get("riskLevel") == "PASS":
            rid = reg["rid"]
            logger.info(f"  验证成功! rid={rid}")
            break
        else:
            logger.info(f"  验证失败, 重试...")
            sleep(1)

    return rid


def test_login_status(cookie: str) -> bool:
    """测试登录状态"""
    try:
        # 解析 cookie 为字典
        cookie_dict = {}
        for item in cookie.split(";"):
            item = item.strip()
            if "=" in item:
                key, value = item.split("=", 1)
                cookie_dict[key] = value

        resp = requests.get(TEST_URL, headers=TEST_HEADERS, cookies=cookie_dict, params={"id": TEST_NOTICE_ID})

        if resp.status_code == 200:
            data = resp.json()
            if data.get("result"):
                logger.info(f"【测试接口响应】{data}")
                return True
            else:
                logger.info(f"【测试接口】返回失败: {data}")
                return False
        else:
            logger.info(f"【测试接口】状态码: {resp.status_code}")
            return False
    except Exception as e:
        logger.error(f"【测试登录异常】: {e}")
        return False



def run():
    """执行监控主流程"""
    logger.info("【定时任务】开始自动登录易旅行账号！！！")


    query_condition = {"type": "0", "platform": "fuwu_yilvxing"}
    accounts = get_accounts_by_condition(query_condition)
    logger.info(f"【定时任务】共获取到账号数：{len(accounts)},重新查询登录后的账号数据！！")

    for account in accounts:
        logger.info("-" * 70)
        item = {}
        cid = account.appendix_flag
        rid = get_rid()
        logger.info(f"【定时任务】获取到账号：{account.user_name},获取到验证rid:{rid}.开始进行登录！！")
        result = login(account.user_name, account.password, rid)
        ret_token = ""
        if result.get("cookie"):
            logger.info("\n" + "=" * 60)
            logger.info("[+] 登录成功!")
            logger.info("=" * 60)
            ret_token = result.get("cookie", "")
            # 保存cookie到数据库
            updateTokenById(account.id, ret_token)
            logger.info(f"【数据库更新】账号 {account.user_name} 的 cookie 已保存。ret_token={ret_token}")

            # 测试登录状态
            logger.info(f"【测试登录】正在测试登录状态...")
            test_result = test_login_status(ret_token)
            if test_result:
                logger.info(f"【测试登录】登录状态有效!")
            else:
                logger.error(f"【测试登录】登录状态无效!")
        else:
            logger.error(f"\n[-] 登录失败: {result}")






def login(account: str, password: str, rid: str) -> dict:
    """提交登录"""
    data = {
        "account": account,
        "password": password,
        "jyResponse": rid,
        "jyType": "sm",
    }
    resp = requests.post(f"https://www.etravelb2b.com/loginForm", json=data, headers={**HEADERS,"Content-Type": "application/json",})
    # 返回 cookie 字符串
    return {"cookie": "; ".join([f"{k}={v}" for k, v in resp.cookies.items()])}


if __name__ == '__main__':
    run()
