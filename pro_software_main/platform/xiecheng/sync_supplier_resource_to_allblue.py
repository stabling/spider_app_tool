import json
import time
from datetime import datetime, timezone, timedelta

import urllib3
import requests
# from kafka import KafkaProducer

from apps.dao.yuetu_account_dao import get_accounts_by_condition, updateTokenById
from apps.utils.loggings import web_app_log as logger
from pro_software_main.platform.xiecheng.auto_login_all_account_supplier_main import toLoginAllAccount, \
    SupplierManagementLogin
from pro_software_main.tools import custom_exception


class SupplierResource:

    def __init__(self, proxies=None):
        self.proxies = proxies
        self.excel_data = []
        self.session = requests.Session()
        # # Kafka配置
        # self.kafka_bootstrap_servers = '106.15.90.38:9092'  # 根据实际环境修改
        # self.kafka_topic = 'SupplierResourcePad'
        # self.producer = None

    """封装监控改签审核列表的逻辑"""

    def run(self):
        """执行监控主流程"""
        query_condition = {"type": "0", "platform": "supplier_xiecheng"}
        accounts = get_accounts_by_condition(query_condition)
        logger.info(f"【定时任务-获取供应商资源全景面板】开始获取携程供应商管理系统账号！！账号数据：{len(accounts)}")
        for account in accounts:
            try:
                user_name = account.user_name
                logger.info("-" * 70)
                now_utc = datetime.now(timezone.utc)

                # # 计算一个月前的日期（30天）
                # total_days = 30  # 30天 + 今天
                total_days = 1


                one_month_ago_utc = now_utc - timedelta(days=total_days)

                # 打印日期范围信息
                logger.info(f"【定时任务-获取供应商资源全景面板】当前UTC时间: {now_utc.strftime('%Y-%m-%d %H:%M:%S')}")
                logger.info(f"【定时任务-获取供应商资源全景面板】查询日期范围: {one_month_ago_utc.strftime('%Y-%m-%d')} 至 {now_utc.strftime('%Y-%m-%d')}")
                logger.info("=" * 70)

                # 循环查询每一天的数据

                success_count = 0
                failed_count = 0


                one_day_ago_utc = now_utc - timedelta(days=total_days)
                for day_offset in range(total_days):

                    # 计算当前查询的日期
                    current_date = one_day_ago_utc + timedelta(days=day_offset)
                    date_str = current_date.strftime('%Y-%m-%d')

                    logger.info(f"\n[{day_offset + 1}/{total_days}] 正在查询日期: {date_str}")

                    try:
                        # 处理该日期的数据
                        self._process_account(account, date_str)
                        success_count += 1
                        logger.info(f"✓ 日期 {date_str} 查询成功")
                    except Exception as date_error:
                        failed_count += 1
                        logger.error(f"✗ 日期 {date_str} 查询失败: {date_error}")
                        continue

                    # 每次请求之间添加短暂延迟，避免请求过快
                    time.sleep(1)

                # 打印该账号的统计信息
                logger.info("\n" + "-" * 70)
                logger.info(f"【账号 {user_name} 查询完成统计】")
                logger.info(f"  - 总天数: {total_days}")
                logger.info(f"  - 成功: {success_count}")
                logger.info(f"  - 失败: {failed_count}")
                logger.info("-" * 70)

                logger.info("_" * 70 + "  \r\n")
            except Exception as e:
                logger.error(f"【定时任务-获取供应商资源全景面板】账号：{account.user_name} ！！！错误信息：{e}")
                continue

    # def _init_kafka_producer(self):
    #     """初始化Kafka生产者"""
    #     try:
    #         if self.producer is None:
    #             self.producer = KafkaProducer(
    #                 bootstrap_servers=self.kafka_bootstrap_servers,
    #                 value_serializer=lambda v: json.dumps(v, ensure_ascii=False).encode('utf-8'),
    #                 key_serializer=lambda k: k.encode('utf-8') if k else None,
    #                 # 增加超时和重试配置
    #                 request_timeout_ms=30000,  # 请求超时30秒
    #                 retries=3,  # 重试3次
    #                 retry_backoff_ms=1000,  # 重试间隔1秒
    #                 connections_max_idle_ms=540000,  # 连接最大空闲时间9分钟
    #                 max_block_ms=60000  # 阻塞最大时间60秒
    #             )
    #             logger.info(f"【Kafka】生产者初始化成功 - 服务器: {self.kafka_bootstrap_servers}")
    #     except Exception as e:
    #         logger.error(f"【Kafka】生产者初始化失败: {e}")
    #         logger.exception("详细堆栈信息：")
    #         self.producer = None

    # def _send_to_kafka(self, cid, date_str, formatted_data_list):
    #     """
    #     发送数据到Kafka
    #     :param cid: 客户ID
    #     :param date_str: 日期字符串
    #     :param formatted_data_list: 格式化后的数据列表
    #     """
    #     try:
    #         # 初始化Kafka生产者
    #         self._init_kafka_producer()
    #
    #         if self.producer is None:
    #             logger.error("【Kafka】生产者未初始化，无法发送消息")
    #             return False
    #
    #         # 构建Kafka消息
    #         kafka_message = {
    #             "cid": cid,
    #             "reqDate": date_str,
    #             "data": formatted_data_list
    #         }
    #
    #         logger.info(f"【Kafka】准备发送消息 - Topic: {self.kafka_topic}, Key: {date_str}, 数据条数: {len(formatted_data_list)}")
    #
    #         # 发送到Kafka
    #         future = self.producer.send(
    #             self.kafka_topic,
    #             key=date_str,
    #             value=kafka_message
    #         )
    #
    #         # 等待发送结果（增加超时时间）
    #         record_metadata = future.get(timeout=30)
    #
    #         logger.info(f"【Kafka】消息发送成功 - Topic: {record_metadata.topic}, "
    #                     f"Partition: {record_metadata.partition}, "
    #                     f"Offset: {record_metadata.offset}, "
    #                     f"数据条数: {len(formatted_data_list)}")
    #
    #         return True
    #
    #     except Exception as e:
    #         logger.error(f"【Kafka】消息发送失败: {e}")
    #         logger.error(f"【Kafka】服务器地址: {self.kafka_bootstrap_servers}")
    #         logger.error(f"【Kafka】Topic: {self.kafka_topic}")
    #         logger.error(f"【Kafka】请检查：1.Kafka服务是否启动 2.网络是否通畅 3.防火墙是否阻止9092端口 4.advertised.listeners配置是否正确")
    #         logger.exception("详细堆栈信息：")
    #         return False

    def _process_account(self, account, date_str):

        account_ = account.user_name
        password_ = account.password
        email_ = account.email_name
        email_pwd_ = account.email_pwd
        token = account.token
        cid = account.appendix_flag
        ##按照航司维度
        try:
            self._process_account_type(account_, token, cid, date_str, 3)
        except custom_exception.LoginException as e:
            logger.info(f"账号：{cid}，开始重新登录！！")
            supplier_management = SupplierManagementLogin(account_, password_, email_, email_pwd_)
            ret_token = supplier_management.run()
            if ret_token != "":
                # 调用接口成功
                logger.info(f"{account_}登录成功，调用入库接口！！")
                token = ret_token
                updateTokenById(account.id, token)

        ##按照日期维度
        self._process_account_type(account_, token, cid, date_str, 1)

    def _process_account_type(self, user_name, token, cid, date_str, type):

        type_name = ""
        if type == 3:
            type_name = "航司"
        elif type == 1:
            type_name = "日期"

        logger.info(f"【定时任务-获取供应商资源全景面板】账号：{user_name} ！！！按照: {type_name} 维度聚合，开始执行！！！")
        headers = {
            "accept": "application/json",
            "accept-language": "zh-CN,zh;q=0.9",
            "authorization": token,
            "cache-control": "no-cache",
            "content-type": "application/json; charset=utf-8",
            "origin": "https://intlflightsupplier.ctrip.com",
            "pragma": "no-cache",
            "priority": "u=1, i",
            "referer": "https://intlflightsupplier.ctrip.com/",
            "sec-ch-ua": "\"Chromium\";v=\"148\", \"Google Chrome\";v=\"148\", \"Not/A)Brand\";v=\"99\"",
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": "\"Windows\"",
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-origin",
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36"
        }

        url = "https://intlflightsupplier.ctrip.com/partnerportal/api/srmMaidongQuery"

        # 生成动态的requestID（时间戳）和date字段
        timestamp_ms = int(time.time() * 1000)  # 毫秒级时间戳
        request_id = str(timestamp_ms)

        # 生成ISO格式的UTC时间（当前时间）
        now_utc = datetime.now(timezone.utc)
        date_iso = now_utc.strftime('%Y-%m-%dT%H:%M:%S.') + f"{now_utc.microsecond // 1000:03d}Z"

        data = {
            "header": {
                "requestID": request_id
            },
            "date": date_iso,
            "orderByKey": 1,
            "orderByType": 1,
            "aggDimensionList": [
                type
            ],
            "body": {
                "paginationCondition": {
                    "startIndex": 0,
                    "pageSize": 10
                },
                "searchType": 1,
                "searchCondition": {
                    "date": date_str
                },
                "aggDimensionList": [
                    type
                ],
                "orderByType": 1,
                "orderByKey": 1
            }
        }
        data = json.dumps(data, separators=(',', ':'))
        response = requests.post(url, headers=headers, data=data)

        ret_text = response.text
        if ret_text == "":
            logger.error(f"【定时任务-获取供应商资源全景面板】账号：{user_name} 请求接口失败,账号大概率已掉线！！")
            raise custom_exception.LoginException

        ret_json = json.loads(ret_text)

        status = ret_json.get("status", None)
        if status != 1:
            msg = ret_json.get("msg", "")
            logger.error(
                f"【定时任务-获取供应商资源全景面板】账号：{user_name} 获取接口数据失败！！！错误信息：{ret_json}。msg={msg}")
            return

        ret_data_list = ret_json.get("data", {}).get("responseBody", {}).get("srmMaidongList", [])
        logger.info(
            f"【定时任务-获取供应商资源全景面板】账号：{user_name} 获取接口数据成功！！！数据条数：{len(ret_data_list)}")

        # 封装后的数据列表
        formatted_data_list = []

        for ret_data in ret_data_list:
            carrier = ret_data.get("airline", "")
            if type == 1:
                logger.info("按照日期的维度。航司字段则填写：summary")
                carrier = "summary"

            # 数据映射封装
            formatted_data = {
                "carrier": carrier,  # 航司代码
                "reqTotalCount": ret_data.get("searchCount", 0),  # 总查询次数
                "supplierQuotationCount": ret_data.get("agentHasPriceAgentCount", 0),  # 供应商报价票台数
                "supplierWinningCount": round(ret_data.get("agentWinAgentCount", 0), 1),  # 供应商胜出票台数（四舍五入保留1位小数）
                "myQuotationCount": ret_data.get("agentHasPriceCount", 0),  # 我的报价数
                "myWinningCount": ret_data.get("agentWinCount", 0),  # 我的胜出数
                "myCoverageRate": ret_data.get("resourceCoverageRate", 0),  # 我的覆盖率
                "myWinningRate": ret_data.get("winRate", 0)  # 我的胜出率
            }

            formatted_data_list.append(formatted_data)

            # 打印日志（可选）
            logger.info(f"航司: {formatted_data['carrier']}, "
                        f"总查询: {formatted_data['reqTotalCount']}, "
                        f"供应商报价: {formatted_data['supplierQuotationCount']}, "
                        f"供应商胜出: {formatted_data['supplierWinningCount']}, "
                        f"我的报价数: {formatted_data['myQuotationCount']}, "
                        f"我的胜出数: {formatted_data['myWinningCount']}, "
                        f"我的覆盖率: {formatted_data['myCoverageRate']}, "
                        f"我的胜出率: {formatted_data['myWinningRate']}")

        logger.info(
            f"【定时任务-获取供应商资源全景面板】账号：{user_name}.维度：{type_name}.数据封装完成，共 {len(formatted_data_list)} 条")

        # 发送数据到http
        if formatted_data_list:
            success = self.send_http_request(cid, date_str, formatted_data_list)
            if success:
                logger.info(f"【定时任务-获取供应商资源全景面板】账号：{user_name} 发送成功")
            else:
                logger.error(f"【定时任务-获取供应商资源全景面板】账号：{user_name} 发送失败")
        else:
            logger.warning(f"【定时任务-获取供应商资源全景面板】账号：{user_name} 没有数据需要发送")

    def send_http_request(self, cid, date_str, formatted_data_list):
        """
        发送HTTP请求到指定URL
        :param cid: 客户ID
        :param date_str: 日期字符串
        :param formatted_data_list: 格式化后的数据列表
        :return: 是否发送成功
        """
        try:
            url = "http://api.gloryholiday.com/supplierresource/push"

            # 构建请求数据
            payload = {
                "cid": cid,
                "reqDate": date_str,
                "data": formatted_data_list
            }

            headers = {
                "Content-Type": "application/json; charset=utf-8"
            }

            logger.info(
                f"【HTTP】准备发送请求 - CID: {cid}, URL: {url}, 日期: {date_str}, 数据条数: {len(formatted_data_list)}")

            # 发送POST请求
            response = requests.post(
                url,
                json=payload,
                headers=headers,
                timeout=30  # 设置超时时间为30秒
            )

            # 检查响应状态
            if response.status_code == 200:
                logger.info(f"【HTTP】请求发送成功 - CID: {cid}, 状态码: {response.status_code}")
                logger.debug(f"【HTTP】响应内容: {response.text}")
                return True
            else:
                logger.error(f"【HTTP】请求发送失败 - CID: {cid}, 状态码: {response.status_code}, 响应: {response.text}")
                return False

        except Exception as e:
            logger.error(f"【HTTP】请求发送异常 - CID: {cid}, 错误: {e}")
            logger.exception("详细堆栈信息：")
            return False


if __name__ == '__main__':
    '''监控供应商资源全景面板'''
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    supplier = SupplierResource()

    ##改为定时任务监控执行
    supplier.run()
