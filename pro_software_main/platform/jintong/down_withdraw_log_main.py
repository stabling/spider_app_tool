import re
import time
from datetime import datetime
from bs4 import BeautifulSoup
import pandas as pd
import requests
import urllib3
from apps.dao.yuetu_account_dao import get_accounts_by_condition, updateTokenById
from apps.utils.loggings import monitor_ticket_change_log as logger
from apps.common.constants import BASE_DIR
from pro_software_main.platform.jintong.jintong_script import JinTongScript

BASE_URL = "https://pay.jintong.net"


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
        self.excel_file_path = f"{BASE_DIR}/out/今通_提现日志数据汇总_{timestamp}.xlsx"

        # 创建包含表头的空DataFrame并保存
        df_header = pd.DataFrame(
            columns=["平台", "店铺", "交易时间", "交易名称", "交易号", "收支", "状态", "金额(元)", "费用(元)",
                     "商户订单号", "交易流水号", "交易状态", "银行卡", "币种"])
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

    def handle_withdrawal_json(self, platform, appendix_flag, html_content):
        """解析HTML格式的提现日志数据"""
        if not html_content:
            logger.info(f"平台【{platform}】用户：{appendix_flag}, 查询失败。")
            return None

        try:
            soup = BeautifulSoup(html_content, 'html.parser')

            # 查找表格中的所有数据行（排除表头）
            table = soup.find('table')
            if not table:
                logger.error(f"平台【{platform}】用户：{appendix_flag}, 未找到表格数据")
                return None

            rows = table.find_all('tr')
            if len(rows) <= 1:  # 只有表头，没有数据
                logger.info(f"平台【{platform}】用户：{appendix_flag}, 查询数据为空")
                return None

            items = []
            # 跳过第一行（表头），从第二行开始解析
            for row in rows[1:]:
                cells = row.find_all('td')
                if len(cells) < 7:
                    continue

                try:
                    # 解析日期
                    date_span = cells[0].find('span', class_='time')
                    trade_time = date_span.get_text(strip=True) if date_span else cells[0].get_text(strip=True)

                    # 解析交易名称
                    trade_name = cells[1].get_text(strip=True)

                    # 解析交易号
                    trade_no = cells[2].get_text(strip=True)

                    # 解析收支
                    income_expense = cells[3].get_text(strip=True)

                    # 解析状态
                    status = cells[4].get_text(strip=True)

                    # 解析金额
                    amount_em = cells[5].find('em', class_='num_price')
                    amount = amount_em.get_text(strip=True) if amount_em else cells[5].get_text(strip=True)

                    # 解析费用
                    fee_em = cells[6].find('em', class_='num_price')
                    fee = fee_em.get_text(strip=True) if fee_em else cells[6].get_text(strip=True)

                    item = {
                        "trade_time": trade_time,
                        "trade_name": trade_name,
                        "trade_no": trade_no,
                        "income_expense": income_expense,
                        "status": status,
                        "amount": float(amount) if amount else 0.0,
                        "fee": float(fee) if fee else 0.0
                    }
                    items.append(item)
                except Exception as e:
                    logger.error(f"【解析单行数据异常】错误: {e}, 行内容: {row}")
                    continue

            if not items:
                logger.info(f"平台【{platform}】用户：{appendix_flag}, 解析后数据为空")
                return None

            logger.info(f"平台【{platform}】用户：{appendix_flag}, 成功解析 {len(items)} 条数据")
            return items

        except Exception as e:
            logger.error(f"平台【{platform}】用户：{appendix_flag}, HTML解析异常: {e}")
            return None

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
                excel_row = {
                    "平台": platform,
                    "店铺": appendix_flag,
                    "交易时间": item.get("trade_time", ""),
                    "商户订单号": item.get("trade_no", ""),
                    "交易流水号": "",
                    "交易状态": item.get("status", ""),
                    "银行卡": "",
                    "金额": item.get("amount", 0),
                    "币种": "CNY",
                    "交易名称": item.get("trade_name", ""),
                    "收支": item.get("income_expense", ""),
                    "费用": item.get("fee", 0)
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
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
            "Content-Type": "application/x-www-form-urlencoded",
            "Origin": "https://pay.jintong.net",
            "Referer": "https://pay.jintong.net",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Cookie": token
        }

        url = f"{BASE_URL}/corp/withdrawOrderQuery.htm"

        # 使用表单数据而不是JSON
        body_data = f"beginTime={self.begin_date[:10]}&endTime={self.end_date[:10]}&dealType=1&orderStatus=9&pager_offset={current}"

        response = requests.post(url, headers=headers, data=body_data, proxies=proxies, verify=False)
        status_code = response.status_code
        if status_code != 200:
            logger.error(
                f"【查询提现日志列表】平台：{platform}，店铺名：{appendix_flag}，状态码不正确。status_code={status_code}！！！！")
            return None

        html_content = response.text
        return html_content

    def _parse_total_pages(self, html_content):
        """从HTML中解析总页数"""
        try:
            soup = BeautifulSoup(html_content, 'html.parser')

            # 方法1: 从分页区域获取最大页码
            page_div = soup.find('div', class_='page')
            if page_div:
                # 查找所有页码链接
                page_links = page_div.find_all('a', href=True)
                max_page = 1
                for link in page_links:
                    href = link.get('href', '')
                    # 匹配 pager_offset=数字
                    match = re.search(r'pager_offset=(\d+)', href)
                    if match:
                        page_num = int(match.group(1))
                        max_page = max(max_page, page_num)

                if max_page > 1:
                    logger.info(f"从分页链接解析到最大页码: {max_page}")
                    return max_page

            # 方法2: 从当前页隐藏字段推断（如果有）
            cur_page_input = soup.find('input', id='curPage')
            if cur_page_input:
                cur_page = int(cur_page_input.get('value', 1))
                logger.info(f"当前页码: {cur_page}")

            # 默认返回1，表示需要进一步判断
            return 1

        except Exception as e:
            logger.error(f"解析总页数异常: {e}")
            return 1

    def _process_account(self, account):
        """处理单个今通账户的提现日志"""
        platform, token, appendix_flag = account.platform, account.token, account.appendix_flag
        logger.info(f"平台【{platform}】，开始查询店铺名：{appendix_flag}, 提现日志数据！")

        current_page = 1
        page_size = 10
        all_items = []

        # 获取第一页数据
        html_content = self.get_withdrawal_list(platform, appendix_flag, token, current_page, page_size, self.proxies)
        if not html_content:
            logger.error(f"平台【{platform}】店铺名：{appendix_flag}, 获取第一页数据失败")
            return None

        # 解析第一页数据
        items = self.handle_withdrawal_json(platform, appendix_flag, html_content)
        if not items:
            logger.error(f"平台【{platform}】店铺名：{appendix_flag}, 提现日志数据为空")
            return None

        all_items.extend(items)

        # 处理第一页数据
        processed_count = self._process_page_items(platform, appendix_flag, items)
        logger.info(
            f"【第1页数据处理完成】店铺名 {appendix_flag} 本页处理 {processed_count} 条记录，累计 {self.total_exported_count} 条")

        # 解析总页数
        total_pages = self._parse_total_pages(html_content)
        logger.info(f"店铺名：{appendix_flag}, 解析到总页数: {total_pages}")

        # 遍历剩余页面
        for page_num in range(2, total_pages + 1):
            time.sleep(0.5)
            logger.info(f"获取店铺名 {appendix_flag} 的第 {page_num}/{total_pages} 页数据...")

            html_content = self.get_withdrawal_list(platform, appendix_flag, token, page_num, page_size,
                                                    self.proxies)
            if not html_content:
                logger.error(f"平台【{platform}】店铺名：{appendix_flag}, 获取第{page_num}页数据失败")
                continue

            items = self.handle_withdrawal_json(platform, appendix_flag, html_content)
            if not items:
                logger.warning(f"平台【{platform}】店铺名：{appendix_flag}, 第{page_num}页数据为空")
                continue

            all_items.extend(items)

            # 立即处理当前页数据
            processed_count = self._process_page_items(platform, appendix_flag, items)
            logger.info(
                f"【第{page_num}页数据处理完成】店铺名 {appendix_flag} 本页处理 {processed_count} 条记录，累计 {self.total_exported_count} 条")

        logger.info(f"【所有数据处理完成】店铺名 {appendix_flag} 共处理 {len(all_items)} 条数据，{total_pages} 页")

        return all_items

    def run(self):
        """执行监控主流程"""
        logger.info("【定时任务】开始执行下载提现日志数据！！")
        self.excel_data.clear()
        self.excel_file_path = None
        self.total_exported_count = 0

        all_items = []

        query_condition = {"type": "0", "platform": "jintong"}
        if self.cid is not None:
            query_condition["appendix_flag"] = self.cid
        accounts = get_accounts_by_condition(query_condition)
        logger.info(f"【定时任务】共获取到账号数：{len(accounts)},重新查询登录后的账号数据！！")
        for account in accounts:
            logger.info("-" * 70)
            item = {}
            cid = account.appendix_flag
            ret_data = self._process_account(account)
            item["cid"] = cid
            item["row_datas"] = ret_data
            all_items.append(item)
            logger.info("_" * 70 + "  \r\n")

        # logger.info(f"【定时任务总结】总共写入 {self.total_exported_count} 条记录到文件：{self.excel_file_path}")
        logger.info("【定时任务】结束执行下载提现日志数据！")
        return all_items


if __name__ == "__main__":
    '''获取申请提现日志'''
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    monitor = WithDrawLogMain()

    ##改为定时任务监控执行
    monitor.run()
