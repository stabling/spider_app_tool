import time
from datetime import datetime, timedelta

import grpc
import pandas as pd
import requests
import urllib3
from google.protobuf.json_format import ParseDict

from apps.dao.yuetu_account_dao import get_accounts_by_condition
from apps.platform.third.xiecheng_script import (get_ticket_change_list as xiecheng_get_ticket_change_list,
                                                 xiecheng_change_order_confirm)
from apps.utils.loggings import monitor_ticket_change_log as logger
from apps.common.constants import BASE_DIR
from service import aftersale_orders_pb2, aftersale_orders_pb2_grpc

# --- 配置常量 ---
DINGDING_WEBHOOK_URL = "https://oapi.dingtalk.com/robot/send?access_token=603b64583861a1ab8b2cb009ccd8e9e170248d230d69e4115e2ed3657fb423f4"
GRPC_CHANNEL_ADDRESS = "allinone-grpc.gloryholiday.com:6565"
CHANGE_BUSINESS_LOSS_REASON_MAP = {
    0: "空",
    1: "亏损供应商服务费",
    2: "亏损售前收益",
    3: "公司系统退改报错亏损（现在为公司退改维护错亏损）",
    4: "降舱/价出票售后亏损",
    5: "提交平台申诉",
    6: "提交供应申诉",
    7: "退改个人差错",
    8: "gds问题",
    9: "汇率亏损",
    10: "其它",
    11: "退旧出新，实际不亏损",
    12: "ETERM和境外舱差",
    14: "供应商不在工作时间（现在为供应商不在服务时间）",
    15: "ETERM和境外价差",
    16: "改期后GDS关联有问题",
    17: "大夜进非紧急航班升舱亏损",
    18: "辅营亏损",
    19: "航司各市场退改规则不一致问题（现在为航司出票地规则不一致）",
    20: "原票出高/出低",
    21: "外采退改不一致",
    22: "特殊原因堆单亏损(疫情，天气，自然灾害)",
    23: "技术系统问题"
}


class TicketChangeMonitor:
    """封装监控改签审核列表的逻辑"""

    def __init__(self, proxies=None):
        self.proxies = proxies
        self.excel_data = []
        self.grpc_client = self._init_grpc_client()
        self.http_session = requests.Session()

    def _init_grpc_client(self):
        """初始化并返回gRPC客户端"""
        conn = grpc.insecure_channel(GRPC_CHANNEL_ADDRESS)
        return aftersale_orders_pb2_grpc.ChangeOrderServiceStub(channel=conn)

    def send_dingding_notification(self, content):
        """发送钉钉行动卡片通知"""
        headers = {"Content-Type": "application/json", "Charset": "UTF-8"}
        data = {
            "msgtype": "actionCard",
            "actionCard": {"title": "【每日自动改签审核通知】", "text": content},
        }
        try:
            response = self.http_session.post(DINGDING_WEBHOOK_URL, headers=headers, json=data)
            logger.info(f"钉钉发送返回结果：{response.text}")
        except requests.RequestException as e:
            logger.error(f"发送钉钉通知失败: {e}")

    def _export_to_excel(self):
        """将收集到的数据导出到Excel文件"""
        if not self.excel_data:
            logger.info("【Excel导出】本次执行没有需要导出的数据")
            return

        df = pd.DataFrame(self.excel_data)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{BASE_DIR}/out/改签单查询结果汇总_{timestamp}.xlsx"

        try:
            logger.info(f"【Excel导出】正在将{len(self.excel_data)}条记录导出到文件：{filename}...")
            df.to_excel(filename, index=False, engine='openpyxl')
            logger.info(f"【Excel导出】已将{len(self.excel_data)}条记录导出到文件：{filename}")
        except Exception as e:
            logger.error(f"导出Excel文件失败: {e}")

    def _process_change_item(self, item, user_name, token, full_list):
        """处理单个改签项"""
        stats = {"success": 0, "fail": 0, "appeal": 0, "not_found": 0}
        rbk_id = item.get("rbkId", "")
        logger.info(f"【查询改签单】开始查询改签单号：{rbk_id}")

        dict_data = {"platform_ref_number": str(rbk_id)}
        request_from_json = ParseDict(dict_data, aftersale_orders_pb2.ChangeOrderViewRequest())

        try:
            ret_response = self.grpc_client.FindChangeOrderViews(request_from_json)
            ret_status = ret_response.base_response.status

            if ret_status != 0:
                error_msg = ret_response.base_response.message
                logger.error(f"【查询改签单】改签单号：{rbk_id}, 查询失败：{error_msg}")
                self.excel_data.append({'用户名': user_name, '改签单号': rbk_id, '备注': f'查询失败：{error_msg}'})
                return stats

            change_order_list = ret_response.change_orders
            if not change_order_list:
                logger.error(f"【查询改签单】改签单号：{rbk_id}，没有找到记录！！！")
                stats["not_found"] += 1
                self.excel_data.append({'用户名': user_name, '改签单号': rbk_id, '备注': '查询为空'})
                return stats

            logger.info(f"【查询改签单】改签单号：{rbk_id}查询成功！！！")
            business_loss_reason = change_order_list[0].business_loss_reason
            loss_reason_text = CHANGE_BUSINESS_LOSS_REASON_MAP.get(business_loss_reason,
                                                                   f'未知代码: {business_loss_reason}')
            self.excel_data.append({'用户名': user_name, '改签单号': rbk_id, '备注': f'亏损原因：{loss_reason_text}'})

            if business_loss_reason == 5:
                logger.error(f"【查询改签单】改签单号：{rbk_id}，提交平台申诉!!! 无需确认。")
                stats["appeal"] += 1
                self.excel_data[-1]['备注'] += '（提交平台申诉）'
            else:
                ticket_no = item.get("ticketNo", "")
                ret_json = xiecheng_change_order_confirm(token, full_list, item)
                if ret_json.get("status", 0) == 200:
                    stats["success"] += 1
                    logger.info(f"【确认改签单】改签单号：{rbk_id}，新票号：{ticket_no}，确认成功！结果：{ret_json}")
                else:
                    stats["fail"] += 1
                    logger.error(f"【确认改签单】改签单号：{rbk_id}，新票号：{ticket_no}，确认失败！结果：{ret_json}")

        except Exception as e:
            logger.error(f"【查询改签单】改签单号：{rbk_id}, 查询异常：{e}")
            self.excel_data.append({'用户名': user_name, '改签单号': rbk_id, '备注': f'查询异常：{e}'})

        return stats

    def _process_change_list_page(self, token, user_name, ret_list):
        """处理一页改签列表数据"""
        page_stats = {"success": 0, "fail": 0, "appeal": 0, "not_found": 0}
        for item in ret_list:
            if item.get("childCnt", 0) >= 1:
                item_stats = self._process_change_item(item, user_name, token, ret_list)
                for key in page_stats:
                    page_stats[key] += item_stats[key]
        return page_stats

    def _process_account(self, account):
        """处理单个携程账户的所有改签审核列表"""
        platform, user_name, token = account.platform, account.user_name, account.token
        logger.info(f"平台【{platform}】，开始监控用户：{user_name}, 改签审核列表数据！")

        total_stats = {"success": 0, "fail": 0, "appeal": 0, "not_found": 0}
        current_page = 1
        page_size = 10

        ret_json = xiecheng_get_ticket_change_list(platform, user_name, token, current_page, page_size, self.proxies)
        if not ret_json:
            logger.info(f"平台【{platform}】用户：{user_name}, 查询失败。")
            return "查询改签审核列表数据失败！  \n"

        if not ret_json.get("data", {}).get("data"):
            logger.info(f"平台【{platform}】用户：{user_name}, 查询数据为空")
            return (
                f"总数:0,"
                f"成功数:{total_stats['success']},"
                f"申诉数:{total_stats['appeal']},"
                f"不存在数:{total_stats['not_found']}  \n"
            )

        pagination = ret_json.get("data", {}).get("pagination", {})
        total_items = pagination.get("total", 0)
        page_size = pagination.get("pageSize", page_size)
        total_pages = (total_items + page_size - 1) // page_size

        logger.info(f"用户：{user_name}, 总计{total_items}条数据, {total_pages}页.")

        # 首先获取所有页面的数据
        all_change_items = []
        for page_num in range(1, total_pages + 1):
            logger.info(f"获取用户 {user_name} 的第 {page_num}/{total_pages} 页数据...")
            if page_num > 1:
                ret_json = xiecheng_get_ticket_change_list(platform, user_name, token, page_num, page_size,
                                                           self.proxies)

            change_list = ret_json.get("data", {}).get("data", [])
            if not change_list:
                logger.warning(f"第 {page_num} 页数据为空，跳过。")
                continue
            all_change_items.extend(change_list)

        # 统一处理所有数据
        if all_change_items:
            logger.info(f"用户 {user_name} 的所有 {len(all_change_items)} 条数据获取完毕，开始处理...")
            total_stats = self._process_change_list_page(token, user_name, all_change_items)
        else:
            logger.info(f"用户 {user_name} 没有需要处理的数据。")

        return (
            f"总数:{total_items},"
            f"成功数:{total_stats['success']},"
            f"申诉数:{total_stats['appeal']},"
            f"不存在数:{total_stats['not_found']}  \n"
        )

    def run(self):
        """执行监控主流程"""
        logger.info("【定时任务】开始执行，监控平台改签审核列表！")
        self.excel_data.clear()

        query_condition = {"type": "0", "platform": "xiecheng"}
        accounts = get_accounts_by_condition(query_condition)
        notification_content = "【改签审核列表】  \n"

        for account in accounts:
            logger.info("-" * 70)
            notification_content += f"账号:{account.user_name}  \n"
            if account.platform == "xiecheng":
                result_str = self._process_account(account)
                notification_content += result_str
            else:
                logger.error(f"【定时任务】不支持的供应商：{account.platform}")
                notification_content += f"不支持的供应商平台！  \n"

            notification_content += "______________________________________  \n"
            logger.info("_" * 70 + "  \r\n")

        self._export_to_excel()
        self.send_dingding_notification(notification_content)
        logger.info("【定时任务】执行结束！")


if __name__ == "__main__":
    '''监控改签审核列表，并自动确认'''
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    monitor = TicketChangeMonitor()

    ##改为定时任务监控执行
    monitor.run()

    # while True:
    #     try:
    #
    #         now = datetime.now()
    #         # 设置下一次执行时间为当天的12点
    #         next_run_time = now.replace(hour=12, minute=0, second=0, microsecond=0)
    #         # 如果当前时间已经超过了12点，则将下一次执行时间设置为第二天的12点
    #         if now >= next_run_time:
    #             next_run_time += timedelta(days=1)
    #
    #         sleep_seconds = (next_run_time - now).total_seconds()
    #         logger.info(f"下一次执行时间: {next_run_time.strftime('%Y-%m-%d %H:%M:%S')}")
    #         time.sleep(sleep_seconds)
    #         monitor.run()
    #     except KeyboardInterrupt:
    #         logger.info("程序被手动中断，正在退出...")
    #         break
    #     except Exception as e:
    #         logger.critical(f"发生未处理的严重错误: {e}", exc_info=True)
    #         logger.info("将在1小时后重试...")
    #         time.sleep(3600)  # 发生错误后短暂休眠后重试

    # notification_content = ""
    # notification_content += "账号：悦途system  \n"
    # notification_content += "总数：130，成功数：128，申诉数：0，不存在数：2  \n"
    # notification_content += "______________________________________  \n"
    # notification_content += "账号：悦途二部system  \n"
    # notification_content += "总数：72，成功数：71，申诉数：0，不存在数：0  \n"
    # notification_content += "______________________________________  \n"
    # monitor.send_dingding_notification(notification_content)
