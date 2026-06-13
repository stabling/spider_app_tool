import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests
import urllib3
from openpyxl import load_workbook
from apps.dao.yuetu_account_dao import get_accounts_by_condition
from apps.platform.third.xiecheng_script import (get_withdrawal_list as xiecheng_get_withdrawal_list)
from apps.utils.loggings import web_app_log as logger
from apps.common.constants import BASE_DIR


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
        self.excel_file_path = f"{BASE_DIR}/out/携程_提现日志数据汇总_{timestamp}.xlsx"

        # 创建包含表头的空DataFrame并保存
        df_header = pd.DataFrame(
            columns=["平台", "用户名", "申请号", "申请时间", "提现金额", "状态", "流水号", "完成时间"])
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

        if not ret_json.get("data", {}).get("logList", []):
            logger.info(f"平台【{platform}】用户：{appendix_flag}, 查询数据为空")
            return None

        return ret_json.get("data", {}).get("logList", [])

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
                # 时间戳转换为日期时间字符串
                apply_time = datetime.fromtimestamp(item.get("dataChangeCreateTime", 0) / 1000).strftime(
                    "%Y-%m-%d %H:%M:%S") if item.get("dataChangeCreateTime") else ""
                finished_time = datetime.fromtimestamp(item.get("finishedTime", 0) / 1000).strftime(
                    "%Y-%m-%d %H:%M:%S") if item.get("finishedTime") else ""

                excel_row = {
                    "平台": platform,
                    "店铺": appendix_flag,
                    "申请号": item.get("transNo", ""),
                    "申请时间": apply_time,
                    "提现金额": item.get("applyAmount", 0),
                    "状态": item.get("processStatusDesc", ""),
                    "流水号": item.get("externalReferenceNO", ""),
                    "完成时间": finished_time
                }
                page_data.append(excel_row)
                count += 1
            except Exception as e:
                logger.error(f"【数据转换异常】item: {item}, 错误: {e}")

        # 立即将本页数据写入Excel
        if page_data:
            self._append_to_excel(page_data)

        return count

    def _process_account(self, account):
        """处理单个携程账户的所有改签审核列表"""
        platform, token, appendix_flag = account.platform, account.token, account.appendix_flag
        logger.info(f"平台【{platform}】，开始查询店铺名：{appendix_flag}, 提现日志数据！")

        current_page = 1
        page_size = 100

        ret_json = xiecheng_get_withdrawal_list(platform, appendix_flag, token, current_page, page_size, self.proxies)
        all_items = []

        items = self.handle_withdrawal_json(platform, appendix_flag, ret_json)
        if not items:
            logger.error(f"平台【{platform}】店铺名：{appendix_flag}, 提现日志数据为空")
            return None

        pagination = ret_json.get("data", {}).get("pagination", {})
        total_items = pagination.get("total", 0)
        page_size = pagination.get("pageSize", page_size)
        total_pages = (total_items + page_size - 1) // page_size
        logger.info(f"店铺名：{appendix_flag}, 总计{total_items}条数据, {total_pages}页.")

        for page_num in range(1, total_pages + 1):
            if page_num > 1:
                time.sleep(2)
                logger.info(f"获取店铺名 {appendix_flag} 的第 {page_num}/{total_pages} 页数据...")
                ret_json = xiecheng_get_withdrawal_list(platform, appendix_flag, token, page_num, page_size,
                                                        self.proxies)
                items = self.handle_withdrawal_json(platform, appendix_flag, ret_json)
                if not items:
                    logger.error(f"平台【{platform}】店铺名：{appendix_flag}, 提现日志数据为空")
                    return None

            # 时间范围过滤：逐条检查，跳过不在范围内的记录
            filtered_items = []
            should_stop = False
            for item in items:
                apply_time = datetime.fromtimestamp(item.get("dataChangeCreateTime", 0) / 1000).strftime(
                    "%Y-%m-%d %H:%M:%S") if item.get("dataChangeCreateTime") else ""

                if not apply_time:
                    filtered_items.append(item)
                    continue

                apply_date_only = apply_time.split(' ')[0]
                if apply_date_only < self.begin_date:
                    # 比开始日期还早，数据按时间倒序排列，后续不会再有范围内的数据
                    logger.info(f"【提现日志数据过滤】店铺名：{appendix_flag}, 时间范围：{self.begin_date} ~ {self.end_date}, "
                                f"申请时间：{apply_time}，早于开始日期，停止查找")
                    should_stop = True
                    break
                elif apply_date_only > self.end_date:
                    # 比结束日期还晚，跳过当前记录继续往后找
                    logger.debug(f"【提现日志数据过滤】店铺名：{appendix_flag}, 时间范围：{self.begin_date} ~ {self.end_date}, "
                                 f"申请时间：{apply_time}，晚于结束日期，跳过")
                    continue
                else:
                    filtered_items.append(item)

            # 处理当页过滤后的数据
            # processed_count = self._process_page_items(platform, appendix_flag, filtered_items)
            # logger.info(
            #     f"【第{page_num}页数据处理完成】店铺名 {appendix_flag} 本页处理 {processed_count} 条记录，累计 {self.total_exported_count} 条")

            all_items.extend(filtered_items)

            if should_stop:
                break

        logger.info(f"【所有数据处理完成】店铺名 {appendix_flag} 共收集 {len(all_items)} 条数据")

        return all_items

    def run(self):
        """执行监控主流程"""
        logger.info("【定时任务】开始执行下载提现日志数据！！")
        self.excel_data.clear()
        self.excel_file_path = None
        self.total_exported_count = 0

        query_condition = {"type": "0", "platform": "xiecheng"}
        if self.cid is not None:
            query_condition["appendix_flag"] = self.cid

        accounts = get_accounts_by_condition(query_condition)
        logger.info(f"【定时任务】共获取到账号数：{len(accounts)}")

        all_items = []

        for account in accounts:
            logger.info("-" * 70)
            if account.platform == "xiecheng":
                item = {}
                cid = account.appendix_flag
                # self._process_account(account)
                ret_data = self._process_account(account)
                item["cid"] = cid
                item["row_datas"] = ret_data
                all_items.append(item)
                time.sleep(1)

            logger.info("_" * 70 + "  \r\n")

        # logger.info(
        #     f"【定时任务总结】总共写入 {self.total_exported_count} 条记录到文件：{self.excel_file_path}。数据量：{len(all_items)}")
        logger.info("【定时任务】结束执行下载提现日志数据！")
        return all_items


if __name__ == "__main__":
    '''获取申请提现日志'''
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    monitor = WithDrawLogMain()

    ##改为定时任务监控执行
    monitor.run()
