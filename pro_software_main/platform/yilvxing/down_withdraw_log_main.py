import time
from datetime import datetime
import pandas as pd
import requests
import urllib3
from apps.dao.yuetu_account_dao import get_accounts_by_condition, updateTokenById
from apps.platform.third.yilvxing_script import YilvxingXy
from apps.utils.loggings import monitor_ticket_change_log as logger
from apps.common.constants import BASE_DIR
from pro_software_main.tools import custom_exception

BASE_URL = "https://www.etravelb2b.com"


class WithDrawLogMain:
    """封装提现日志逻辑"""

    def __init__(self, proxies=None, cid=None, begin_date=None, end_date=None):
        self.proxies = proxies
        self.excel_data = []
        self.http_session = requests.Session()
        self.excel_file_path = None
        self.total_exported_count = 0
        self.begin_date = begin_date
        self.end_date = end_date
        self.cid = cid

    def _init_excel_file(self):
        """初始化Excel文件，创建表头"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.excel_file_path = f"{BASE_DIR}/out/易旅行_提现日志数据汇总_{timestamp}.xlsx"

        # 创建包含表头的空DataFrame并保存
        df_header = pd.DataFrame(
            columns=["平台", "店铺", "交易时间", "商户订单号", "交易流水号", "交易状态", "银行卡", "金额", "币种"])
        df_header.to_excel(self.excel_file_path, index=False, engine='openpyxl')
        logger.info(f"【Excel文件初始化】创建文件：{self.excel_file_path}")

    def _append_to_excel(self, new_data):
        """追加数据到Excel文件"""
        if not new_data:
            return

        try:
            # 将新数据转换为DataFrame
            df_new = pd.DataFrame(new_data)

            # 使用 append 模式打开 ExcelWriter
            with pd.ExcelWriter(self.excel_file_path, engine='openpyxl', mode='a', if_sheet_exists='overlay') as writer:
                # 获取当前活动工作表
                worksheet = writer.sheets['Sheet1']
                # 获取当前行数（不包括表头）
                start_row = worksheet.max_row

                # 追加数据
                df_new.to_excel(writer, index=False, header=False, startrow=start_row, sheet_name='Sheet1')

            self.total_exported_count += len(new_data)
            logger.info(f"【Excel追加写入】成功追加 {len(new_data)} 条记录，累计已写入 {self.total_exported_count} 条")
        except Exception as e:
            logger.error(f"【Excel追加写入失败】错误: {e}")

    def _export_to_excel(self):
        """将收集到的数据导出到Excel文件（备用方法，用于最终导出剩余数据）"""
        if not self.excel_data:
            logger.info("【Excel导出】本次执行没有需要导出的数据")
            return

        # 如果没有初始化文件，则创建
        if not self.excel_file_path:
            self._init_excel_file()

        try:
            logger.info(f"【Excel导出】正在将{len(self.excel_data)}条记录导出到文件：{self.excel_file_path}...")
            self._append_to_excel(self.excel_data)
            logger.info(f"【Excel导出】已将{len(self.excel_data)}条记录导出到文件：{self.excel_file_path}")
        except Exception as e:
            logger.error(f"导出Excel文件失败: {e}")

    def handle_withdrawal_json(self, platform, appendix_flag, ret_json):
        if not ret_json:
            logger.info(f"平台【{platform}】用户：{appendix_flag}, 查询失败。")
            return None

        ret_data = ret_json.get("data", {}).get("data", [])

        if not ret_data:
            logger.info(f"平台【{platform}】用户：{appendix_flag}, 查询数据为空")
            return None
        return ret_data

    def _process_page_items(self, platform, appendix_flag, items):
        """处理单页数据并立即写入Excel"""
        if not items:
            return 0

        # 如果Excel文件未初始化，先创建
        if not self.excel_file_path:
            self._init_excel_file()

        page_data = []
        count = 0
        for item in items:
            try:
                # 时间戳转换为日期时间字符串（毫秒级时间戳）
                gmt_create = item.get("gmtCreate", 0)
                finish_time_val = item.get("finishTime", 0)

                # 处理有效的时间戳（排除负数和0）
                trade_time = ""
                if gmt_create and gmt_create > 0:
                    try:
                        trade_time = datetime.fromtimestamp(gmt_create / 1000).strftime("%Y-%m-%d %H:%M:%S")
                    except (OSError, ValueError, OverflowError):
                        trade_time = ""

                finish_time = ""
                if finish_time_val and finish_time_val > 0:
                    try:
                        finish_time = datetime.fromtimestamp(finish_time_val / 1000).strftime("%Y-%m-%d %H:%M:%S")
                    except (OSError, ValueError, OverflowError):
                        finish_time = ""

                # 提现状态映射
                withdraw_status = item.get("withdrawStatus", 0)
                status_map = {
                    1: "待审核",
                    2: "审核中",
                    3: "审核拒绝",
                    4: "打款中",
                    5: "打款失败",
                    6: "提现成功",
                    7: "已取消",
                    9: "处理中"
                }
                status_desc = status_map.get(withdraw_status, f"未知状态({withdraw_status})")

                excel_row = {
                    "平台": platform,
                    "店铺": appendix_flag,
                    "交易时间": trade_time,
                    "商户订单号": item.get("tradeSerialNo", ""),
                    "交易流水号": item.get("withdrawSerialNo", ""),
                    "交易状态": status_desc,
                    "银行卡": item.get("withdrawAccountNo", ""),
                    "金额": float(item.get("money", 0)),
                    "币种": item.get("currency", "CNY")
                }
                page_data.append(excel_row)
                count += 1
            except Exception as e:
                logger.error(f"【数据转换异常】item: {item}, 错误: {e}")

        # 立即将本页数据写入Excel
        if page_data:
            self._append_to_excel(page_data)

        return count

    def get_withdrawal_list(self, platform: str, appendix_flag: str, token: str, current: int, page_size: int,
                            proxies=None):
        logger.info(f"【查询提现日志列表】开始监控，平台：{platform}，店铺名：{appendix_flag}.第：{current}页数据！！")

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36",
            "Origin": BASE_URL,
            "Referer": f"{BASE_URL}/user/login",
            "Accept": "application/json, text/plain, */*",
            "Access_token": token
        }

        url = f"{BASE_URL}/settlement/settle/withdraw/findMerchantWithdrawList"

        # body_json = {"depositTimeRange": ["2025-01-01 00:00:00", "2026-01-01 00:00:00"], "withdrawSerialNo": "",
        #              "tradeSerialNo": "", "orderTimeBegin": "2025-01-01 00:00:00",
        #              "orderTimeEnd": "2026-01-01 00:00:00", "pageNumber": current, "pageSize": page_size,
        #              "sortType": ""}

        body_json = {"depositTimeRange": [self.begin_date, self.end_date], "withdrawSerialNo": "",
                     "tradeSerialNo": "", "orderTimeBegin": self.begin_date,
                     "orderTimeEnd": self.end_date, "pageNumber": current, "pageSize": page_size,
                     "sortType": ""}

        response = requests.post(url, headers=headers, proxies=proxies, json=body_json, verify=False)
        status_code = response.status_code
        if status_code != 200:
            logger.error(
                f"【查询提现日志列表】平台：{platform}，店铺名：{appendix_flag}，状态码不正确。status_code={status_code}！！！！")
            return None
        ret_json = response.json()
        if ret_json.get("success", False):
            logger.info(
                f"【查询提现日志列表】平台：{platform}，店铺名：{appendix_flag}。第：{current}页数据，查询成功！！！！结果={ret_json}")
            return ret_json
        else:
            ret_error_msg = ret_json.get("errorMessage", "")
            if "您还未登录" in ret_error_msg:
                logger.error(f"易旅行查询失败。ret_error_msg={ret_error_msg}")
                raise custom_exception.LoginException(ret_error_msg)

            logger.error(f"【查询提现日志列表】平台：{platform}，店铺名：{appendix_flag}。返回结果错误！！结果：{ret_json}")
            return None

    def _process_account(self, account):
        """处理单个携程账户的所有改签审核列表"""
        platform, token, appendix_flag = account.platform, account.token, account.appendix_flag
        logger.info(f"平台【{platform}】，开始查询店铺名：{appendix_flag}, 提现日志数据！")

        current_page = 1
        page_size = 20
        # 首先获取所有页面的数据
        all_items = []

        try:
            ret_json = self.get_withdrawal_list(platform, appendix_flag, token, current_page, page_size, self.proxies)
        except custom_exception.LoginException as e:
            xy = YilvxingXy()
            token = xy.run(account.user_name, account.password)
            logger.info(f"易旅行重新登录！！token={token}")
            ret_json = self.get_withdrawal_list(platform, appendix_flag, token, current_page, page_size, self.proxies)
            ##
            updateTokenById(account.id, token)

        items = self.handle_withdrawal_json(platform, appendix_flag, ret_json)
        if not items:
            logger.error(f"平台【{platform}】店铺名：{appendix_flag}, 提现日志数据为空")
            return None

        all_items.append(items)

        # 处理第一页数据
        processed_count = self._process_page_items(platform, appendix_flag, items)
        logger.info(
            f"【第1页数据处理完成】店铺名 {appendix_flag} 本页处理 {processed_count} 条记录，累计 {self.total_exported_count} 条")

        pagination = ret_json.get("data", {}).get("paginator", {})
        total_items = pagination.get("totalCount", 0)
        page_size = pagination.get("pageSize", page_size)
        total_pages = (total_items + page_size - 1) // page_size
        logger.info(f"店铺名：{appendix_flag}, 总计{total_items}条数据, {total_pages}页.")

        for page_num in range(2, total_pages + 1):
            time.sleep(2)
            logger.info(f"获取店铺名 {appendix_flag} 的第 {page_num}/{total_pages} 页数据...")
            ret_json = self.get_withdrawal_list(platform, appendix_flag, token, page_num, page_size,
                                                self.proxies)
            items = self.handle_withdrawal_json(platform, appendix_flag, ret_json)
            if not items:
                logger.error(f"平台【{platform}】店铺名：{appendix_flag}, 提现日志数据为空")
                return None
            all_items.append(items)

            # 立即处理当前页数据
            processed_count = self._process_page_items(platform, appendix_flag, items)
            logger.info(
                f"【第{page_num}页数据处理完成】店铺名 {appendix_flag} 本页处理 {processed_count} 条记录，累计 {self.total_exported_count} 条")

        logger.info(f"【所有数据处理完成】店铺名 {appendix_flag} 共处理 {len(all_items)} 页数据")

        return all_items

    def run(self):
        """执行监控主流程"""
        logger.info("【定时任务】开始执行下载提现日志数据！！")
        self.excel_data.clear()
        self.excel_file_path = None
        self.total_exported_count = 0

        query_condition = {"type": "0", "platform": "yilvxing"}
        if self.cid is not None:
            query_condition["appendix_flag"] = self.cid
        accounts = get_accounts_by_condition(query_condition)
        logger.info(f"【定时任务】共获取到账号数：{len(accounts)},重新查询登录后的账号数据！！")
        all_items = []

        for account in accounts:
            logger.info("-" * 70)
            item = {}
            cid = account.appendix_flag
            ret_data = self._process_account(account)
            item["cid"] = cid
            item["row_datas"] = ret_data
            all_items.append(item)

            logger.info("_" * 70 + "  \r\n")

        logger.info(f"【定时任务总结】总共写入 {self.total_exported_count} 条记录到文件：{self.excel_file_path}")
        logger.info("【定时任务】结束执行下载提现日志数据！")
        return all_items


if __name__ == "__main__":
    '''获取申请提现日志'''
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    monitor = WithDrawLogMain()

    ##改为定时任务监控执行
    monitor.run()
