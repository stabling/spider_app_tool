import os.path
import time
from datetime import datetime, timedelta

import grpc
import pandas as pd
import requests
import urllib3
from google.protobuf.json_format import ParseDict

from apps.dao.yuetu_account_dao import get_accounts_by_condition
from apps.platform.third.xiecheng_script import (get_other_product_list as xiecheng_get_other_product_list,
                                                 xiecheng_other_product_confirm)
from apps.utils.loggings import monitor_ticket_change_log as logger
from apps.common.constants import BASE_DIR
from service import order_service_pb2, order_service_pb2_grpc

# --- 配置常量 ---
DINGDING_WEBHOOK_URL = "https://oapi.dingtalk.com/robot/send?access_token=603b64583861a1ab8b2cb009ccd8e9e170248d230d69e4115e2ed3657fb423f4"
GRPC_CHANNEL_ADDRESS = "aux-order-service-grpc.gloryholiday.com:6565"
OTHER_PRODUCT_TYPE_MAP = {
    "8": "行李额出票待审核",
    "20": "值机出票待审核",
    "31": "选座出票待审核",
    "1015": "手提行李出票待审核",
}

OPERATION_STATUS_MAP = {
    1: "UNTREATED",  # "待处理"
    2: "FOLLOWING",  # "跟进中",
    3: "TREATED",  # "处理完毕",
    6: "SUBMIT_TO_FINANCE",  # "提交财务审核",
    7: "FINANCE_APPROVED",  # "财务审核完毕",
    8: "REVERT_TO_OPERATION",  # "亏损待平台审核",
    4: "CANCELED",  # "订单取消",
    9: "PENDING_PAYMENT",  #: "未支付",
}


class OtherProductReviewMonitor:
    """其他产品审核监控"""

    def __init__(self, proxies=None):
        self.proxies = proxies
        self.http_session = requests.Session()
        self.excel_data = []
        self.grpc_client = self._init_grpc_client()

    def _init_grpc_client(self):
        """初始化并返回gRPC客户端"""
        conn = grpc.insecure_channel(GRPC_CHANNEL_ADDRESS)
        return order_service_pb2_grpc.OrderServiceStub(channel=conn)

    def send_dingding_notification(self, content):
        """发送钉钉行动卡片通知"""
        headers = {"Content-Type": "application/json", "Charset": "UTF-8"}
        data = {
            "msgtype": "actionCard",
            "actionCard": {"title": "【每日自动其他产品审核通知】", "text": content},
        }
        try:
            response = self.http_session.post(DINGDING_WEBHOOK_URL, headers=headers, json=data)
            logger.info(f"钉钉发送返回结果：{response.text}")
        except requests.RequestException as e:
            logger.error(f"发送钉钉通知失败: {e}")

    def _process_other_product_item(self, product_type, item, user_name):
        """处理单个其他产品审核列表"""
        ota_order_number = str(item.get("issueBillID", ""))

        dict_data = {"ota_parent_order_number": ota_order_number, "page_size": 10, "current_page": 0}
        request_from_json = ParseDict(dict_data, order_service_pb2.SearchOrderRequest())
        product_type_cn = OTHER_PRODUCT_TYPE_MAP.get(product_type)
        logger.info(f"【产品类型-{product_type_cn}】用户：{user_name},操作单号：{ota_order_number},开始处理数据！！！")
        try:
            ret_response = self.grpc_client.searchOrder(request_from_json)
            ret_status = ret_response.base_response.status
            if ret_status != 200:
                error_msg = ret_response.base_response.message
                logger.error(f"【查询增值订单列表】渠道主单号：{ota_order_number}, 查询失败：{error_msg}")
                self.excel_data.append(
                    {'用户名': user_name, '产品类型': product_type_cn, '渠道主单号': ota_order_number,
                     '备注': f'查询失败：{error_msg}'})
                return "fail"

            va_order_list = ret_response.va_order
            if va_order_list is None or len(va_order_list) == 0:
                logger.error(f"【查询增值订单列表】渠道主单号：{ota_order_number}，没有找到记录！！！")
                self.excel_data.append(
                    {'用户名': user_name, '产品类型': product_type_cn, '渠道主单号': ota_order_number,
                     '备注': '查询为空'})
                return "not_found"

            logger.info(f"【查询增值订单列表】渠道主单号：{ota_order_number}查询成功！！！")
            is_submit = True
            operation_status = 0
            for va_order in va_order_list:
                operation_status = va_order.operation_status
                if operation_status == 8:
                    is_submit = False
                    break

            loss_reason_text = OPERATION_STATUS_MAP.get(operation_status)
            self.excel_data.append(
                {'用户名': user_name, '产品类型': product_type_cn, '渠道主单号': ota_order_number,
                 '备注': f'订单状态：{loss_reason_text}'})

            if not is_submit:
                logger.error(f"【查询增值订单列表】渠道主单号：{ota_order_number}，存在提交平台申诉!!! 无需确认。")
                self.excel_data[-1]['备注'] += '订单状态：提交平台申诉'
                return "appeal"

            return "success"

        except Exception as e:
            logger.error(f"【查询增值订单列表】改签单号：{ota_order_number}, 查询异常：{e}")
            self.excel_data.append(
                {'用户名': user_name, '产品类型': product_type_cn, '渠道主单号': ota_order_number,
                 '备注': f'查询异常：{e}'})
            return "fail"

    def _process_other_product_list_page(self, page_stats, product_type, token, user_name, ret_list):

        """处理一页改签列表数据"""

        xpurchase_id_list = []
        for item in ret_list:
            status = self._process_other_product_item(product_type, item, user_name)
            for key in page_stats:
                if status == key:
                    page_stats[key] += 1
                if status == "success":
                    xpurchase_id_list.append(item.get("xpurchaseID"))
                    break

        commit_number = len(xpurchase_id_list)
        if commit_number > 0:
            product_type_cn = OTHER_PRODUCT_TYPE_MAP.get(product_type)

            ret_json = xiecheng_other_product_confirm(token, product_type, product_type_cn, xpurchase_id_list)
            if ret_json.get("status", 0) == 200:
                logger.info(
                    f"【确认增值订单】增值单数量：{commit_number}，产品类型：{product_type_cn}，确认成功！结果：{ret_json}")
            else:
                logger.error(
                    f"【确认增值订单】增值单数量：{commit_number}，产品类型：{product_type_cn}，确认失败！结果：{ret_json}")

        return page_stats

    def _process_account(self, account, product_type: str):
        """
        处理单个携程账户的所有其他产品审核列表
        """
        product_type_cn = OTHER_PRODUCT_TYPE_MAP.get(product_type)

        platform, user_name, token = account.platform, account.user_name, account.token
        logger.info(f"平台【{platform}】，开始监控用户：【{user_name}】, 类型：【{product_type_cn}】列表数据！")

        total_stats = {"success": 0, "fail": 0, "appeal": 0, "not_found": 0}
        current_page = 1
        page_size = 100

        ret_json = xiecheng_get_other_product_list(platform, user_name, token, product_type, product_type_cn,
                                                   current_page, page_size,
                                                   self.proxies)
        if not ret_json:
            logger.info(f"平台【{platform}】用户：{user_name}, 类型：【{product_type_cn}】查询失败。")
            return f"产品类型:{product_type_cn}, 查询{product_type_cn}审核列表数据失败！  \n"

        if not ret_json.get("data", {}).get("data"):
            logger.info(f"平台【{platform}】用户：{user_name}, 类型：【{product_type_cn}】查询数据为空")
            return (
                f"产品类型:{product_type_cn},"
                f"总数:0,"
                f"成功数:{total_stats['success']},"
                f"申诉数:{total_stats['appeal']},"
                f"不存在数:{total_stats['not_found']}  \n"
            )

        pagination = ret_json.get("data", {}).get("pagination", {})
        total_items = pagination.get("totalCount", 0)
        page_size = pagination.get("pageSize", page_size)
        total_pages = (total_items + page_size - 1) // page_size

        logger.info(f"用户：{user_name}, 类型：【{product_type_cn}】，总计{total_items}条数据, {total_pages}页.")
        page_data_dict = {}  # 用于存储每一页的数据，key为页码，value为该页数据
        # 首先获取所有页面的数据
        for page_num in range(1, total_pages + 1):
            logger.info(f"获取用户 {user_name},类型：【{product_type_cn}】的第 {page_num}/{total_pages} 页数据...")
            if page_num > 1:
                ret_json = xiecheng_get_other_product_list(platform, user_name, token, product_type, product_type_cn,
                                                           page_num,
                                                           page_size,
                                                           self.proxies)

            current_page_data = ret_json.get("data", {}).get("data", [])
            if not current_page_data:
                logger.warning(f"第 {page_num} 页数据为空，跳过。")
                continue

            page_data_dict[page_num] = current_page_data

        # 统一处理所有数据

        page_stats = {"success": 0, "fail": 0, "appeal": 0, "not_found": 0}
        for page_num, page_data in page_data_dict.items():
            total_stats = self._process_other_product_list_page(page_stats, product_type, token, user_name, page_data)
            logger.info(f"处理第 {page_num} 页数据，共 {len(page_data)} 条记录。page_stats={page_stats}")

        return (
            f"产品类型:{product_type_cn},"
            f"总数:{total_items},"
            f"成功数:{total_stats['success']},"
            f"申诉数:{total_stats['appeal']},"
            f"不存在数:{total_stats['not_found']}  \n"
        )

    def _export_to_excel(self):
        """将收集到的数据导出到Excel文件"""
        if not self.excel_data:
            logger.info("【Excel导出】本次执行没有需要导出的数据")
            return

        df = pd.DataFrame(self.excel_data)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = os.path.join(BASE_DIR, "out").join(f"其他产品查询结果汇总_{timestamp}.xlsx")
        try:
            df.to_excel(filename, index=False, engine='openpyxl')
            logger.info(f"【Excel导出】已将{len(self.excel_data)}条记录导出到文件：{filename}")
        except Exception as e:
            logger.error(f"导出Excel文件失败: {e}")

    def run(self):
        """执行监控主流程"""
        logger.info("【监控其他产品审核列表】开始执行！！！！！")
        query_condition = {"type": "0", "platform": "xiecheng"}
        accounts = get_accounts_by_condition(query_condition)
        notification_content = ""

        for account in accounts:
            logger.info("-" * 70)
            notification_content += f"账号:{account.user_name}  \n"
            if account.platform == "xiecheng":
                for product_type, OTHER_PRODUCT_TYPE_MAP_VALUE in OTHER_PRODUCT_TYPE_MAP.items():
                    result_str = self._process_account(account, product_type)
                    notification_content += result_str
            else:
                logger.error(f"【定时任务】不支持的供应商：{account.platform}")
                notification_content += f"不支持的供应商平台！  \n"

            notification_content += "______________________________________  \n"
            logger.info("_" * 70 + "  \r\n")

        self._export_to_excel()
        self.send_dingding_notification(notification_content)
        logger.info("【监控其他产品审核列表】执行结束！！！！！")


if __name__ == "__main__":
    '''监控其他产品审核列表，并自动确认'''
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    monitor = OtherProductReviewMonitor()

    # item = {"issueBillID": "124101065866", "xpurchaseID": "1851081635845439606"}
    # monitor._process_other_product_item("8", item, "悦途system",
    #                                     "SO007147_CTX=eyJsYW5nIjoiemgtQ04iLCJmbGlnaHRBZ2VuY3kiOjMxMzgsInVpZCI6MjMxNjMwLCJ1c2VyTmFtZSI6IuaCpumAlHN5c3RlbSIsIm9mZnNldCI6OH0=; SO007147_CTX.sig=XdSBDhVU5KBpSDXN2cpfVG7lYIhsD6oOXCAAKg3E9YI; cl=zh-CN; locale=zh-CN; ntbooking=ORn2t+HEPLu3HV9zTN4C466wmT5cYKGl14S/+Je4rfEFfPnSgvIKKe76ISR9TDeeChvIyVcqiz2ZnDXwwpsWtDCMQuNqDnkoCXr4Xox4eCHNCxpLTMAn5WyEEcqKmY6wydeFe8+xyLnabR2+Mxgn4s2qD5kPgAGQnL0Q7UdnsGk=; ntoken=5b0517ba1af06412f007a98b68691146; ")

    ##改为宝塔面板设置定时任务执行
    monitor.run()
    #
    # while True:
    #     try:
    #         now = datetime.now()
    #         # 设置下一次执行时间为当天的12点
    #         next_run_time = now.replace(hour=12, minute=0, second=0, microsecond=0)
    #         # 如果当前时间已经超过了12点，则将下一次执行时间设置为第二天的12点
    #         if now >= next_run_time:
    #             next_run_time += timedelta(days=1)
    #
    #         sleep_seconds = (next_run_time - now).total_seconds()
    #         logger.info(
    #             f"下一次执行时间: {next_run_time.strftime('%Y-%m-%d %H:%M:%S')}")
    #         time.sleep(sleep_seconds)
    #         monitor.run()
    #     except KeyboardInterrupt:
    #         logger.info("程序被手动中断，正在退出...")
    #         break
    #     except Exception as e:
    #         logger.error(f"发生未处理的严重错误: {e}")
