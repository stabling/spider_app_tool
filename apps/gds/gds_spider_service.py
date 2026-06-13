import json
import asyncio
import time
from dataclasses import dataclass
from typing import Optional

from apps.dao.yuetu_account_dao import get_account_by_id, get_accounts_by_condition
from apps.gds.A.amadeus_spider import AmadeusSpiderHandler
from apps.utils.loggings import web_app_log as logger
from apps.utils.redis_util import RedisClient
from pro_software_main.tools import custom_exception


@dataclass
class GdsSessionEntity:
    pcc: Optional[str] = None
    gds_type: Optional[str] = None
    user_id: Optional[int] = None
    session_uuid: Optional[str] = None
    window_id: Optional[int] = None

    @classmethod
    def from_dict(cls, data: dict) -> "GdsSessionEntity":
        return cls(pcc=data.get("pcc"),
                   gds_type=data.get("gds_type"),
                   user_id=data.get("user_id"),
                   session_uuid=data.get("session_uuid"),
                   window_id=data.get("window_id"))


@dataclass
class GdsCommandEntity:
    gds_type: Optional[str] = None
    pcc: Optional[str] = None
    session_uuid: Optional[str] = None
    command: Optional[str] = None
    user_id: Optional[int] = None

    @classmethod
    def from_dict(cls, data: dict) -> "GdsCommandEntity":
        return cls(gds_type=data.get("gds_type"),
                   pcc=data.get("pcc"),
                   session_uuid=data.get("session_uuid"),
                   command=data.get("command"),
                   user_id=data.get("user_id"))


def gds_session_send_command_service(entity: GdsCommandEntity):
    ret_data = ""
    try:
        gds_type = entity.gds_type
        pcc = entity.pcc
        user_id = entity.user_id
        session_uuid = entity.session_uuid
        command = entity.command

        if gds_type == "1A":
            account = get_account_by_id(user_id)
            handler = AmadeusSpiderHandler(account)
            ret_data = handler.inputCommand(pcc, session_uuid, command)
        return ret_data

    except Exception as e:
        logger.error(f"GDS 发送指令】发送异常！！e={e}")
        return ret_data


##创建session
def gds_create_session_service(entity: GdsSessionEntity):
    session_id = ""
    try:
        gds_type = entity.gds_type
        user_id = entity.user_id
        pcc = entity.pcc
        account = get_account_by_id(user_id)
        appendix_flag = account.appendix_flag
        user_name = account.user_name
        ##session的唯一Id。
        session_uuid = entity.session_uuid
        ##窗口Id
        window_id = entity.window_id
        logger.info(
            f"【GDS 创建session】开始创建session!! gdsType={gds_type}，session_uuid:{session_uuid},窗口Id：{window_id}，用户Id:{user_id}，登录名：{user_name}，用户别名：{appendix_flag}")
        if gds_type == "1A":
            handler = AmadeusSpiderHandler(account)

            redis_token_json = handler.get_1A_user_token_from_redis()
            if not redis_token_json:
                logger.error("【1A获取用户的登录token】获取为空，重新登录生成！！")
                ## 查询当前账号有没有
                login_success = handler.login()
                ##重新获取token
                redis_token_json = handler.get_1A_user_token_from_redis()
            else:
                login_success = True

            ## 登录成功
            if login_success:
                logger.info(f"创建pcc:{pcc},对应的窗口！！！")
                try:
                    session_id = create_window(handler, window_id, session_uuid, pcc, redis_token_json)
                    logger.info(f"创建窗口成功！！窗口id:{window_id},session_id={session_id}")
                except custom_exception.LoginException as e:
                    logger.error("【GDS 1A】用户登录掉线，重新登录！！！")
                    login_success = handler.login()
                    if not login_success:
                        logger.error("登录失败！！！！")
                        return session_id

                    redis_token_json = handler.get_1A_user_token_from_redis()
                    session_id = create_window(handler, window_id, session_uuid, pcc, redis_token_json)
            return session_id

    except Exception as e:
        logger.error(f"【GDS 创建session】创建异常！！e={e}")
        return session_id


def create_window(handler, window_id, session_uuid, pcc, redis_token_json):
    jsessionid = redis_token_json.get("jsessionid")
    site = redis_token_json.get("site")
    cookies = redis_token_json.get("cookies")
    handler.init_session_cookies(cookies)
    session_id = handler.createWindow(window_id, session_uuid, jsessionid, site, pcc)
    return session_id




##保持心跳逻辑
def keep_health():
    logger.info("开始保持心跳！！！！")

    redis_client = RedisClient.instance()
    redis = redis_client.get_client()

    ##查询当前redis中的GDS:SPIDER:1A:*   *表示的是账号
    account_keys = []
    for key in redis.scan_iter("GDS:SPIDER:1A:*"):
        # 判断是否是账号级别的key（不是窗口级别）
        if key.count(':') == 3:  # GDS:SPIDER:1A:account
            account_keys.append(key)

    logger.info(f"【保持心跳】查询到账号数量：{len(account_keys)}")
    for account_key in account_keys:
        try:
            logger.info(f"【保持心跳】账号key：{account_key}")
            account_data = redis_client.get_value(account_key)
            parts = account_key.split(':')
            appendix_flag = parts[3]
            platform = parts[2]

            query_condition = {"platform": platform, "appendix_flag": appendix_flag}
            accounts = get_accounts_by_condition(query_condition)
            logger.info(f"获取GDS：{platform},账号别名：{appendix_flag}的数据库账号数量：{len(accounts)}！！")
            account = accounts[0]
            handler = AmadeusSpiderHandler(account)

            count = 8
            try:
                account_info = json.loads(account_data)
                jsessionid = account_info.get("jsessionid")
                site = account_info.get("site")
                cookies = account_info.get("cookies")
                ##初始化cookies
                handler.init_session_cookies(cookies)
                logger.info("【保持主账号的心跳】")
                handler.keepalive(jsessionid, site, count)
                count = count + 1
            except Exception as e:
                logger.error(f"【保持心跳】解析账号数据失败：{e}")

            ##获取账号下的所有窗口GDS:SPIDER:1A:appendix_flag:*:*  第1个表示账号，第二个表示pcc,第三个表示sessionId
            window_keys = []
            for key in redis.scan_iter(f"GDS:SPIDER:1A:{appendix_flag}:*:*"):
                if key.count(':') == 5:  # GDS:SPIDER:1A:account:pcc:sessionId
                    window_keys.append(key)

            logger.info(f"【保持心跳】账号：{appendix_flag}，查询到窗口数量：{len(window_keys)}")
            for window_key in window_keys:

                parts = window_key.split(':')
                if len(parts) >= 6:
                    account = parts[3]
                    pcc = parts[4]
                    session_uuid = parts[5]
                    logger.info(f"【保持窗口心跳】详情 - 账号：{account}，pcc：{pcc}，session_uuid：{session_uuid}")

                    window_data = redis_client.get_value(window_key)
                    if window_data:
                        try:
                            window_info = json.loads(window_data)
                            session_id = window_info.get("sessionid")
                            site = window_info.get("site")
                            handler.keepalive(session_id, site, count)
                            count = count + 1
                            handler.inputCommand(pcc, session_uuid, "IG")
                        except Exception as e:
                            logger.error(f"【保持心跳】解析窗口数据失败：{e}")
        except Exception as e:
            logger.error(f"{account_key}，保持心跳失败！！！e={e}")


if __name__ == '__main__':
    while True:
        keep_health()
        time.sleep(3 * 60)
