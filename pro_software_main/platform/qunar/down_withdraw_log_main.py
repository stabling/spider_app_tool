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
from pro_software_main.platform.qunar.qunar_script import QunarScript
from pro_software_main.tools import custom_exception

BASE_URL = "https://mppm.qunar.com"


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
        self.excel_file_path = f"{BASE_DIR}/out/去哪儿_提现日志数据汇总_{timestamp}.xlsx"

        # 创建包含表头的空DataFrame并保存
        df_header = pd.DataFrame(
            columns=["平台", "店铺", "商户号", "公司简称", "公司名称", "提现流水号",
                     "提现金额", "提现币种", "实际收款金额", "记账币种", "外币金额",
                     "结算币种", "汇率", "提现手续费", "账号", "户名",
                     "付款通道", "付款机构", "提现状态", "结算类型",
                     "提现申请时间", "提现确认时间"])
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

        # try:
        #     logger.info(f"【Excel导出】正在将{len(self.excel_data)}条记录导出到文件：{self.excel_file_path}...")
        #     self._append_to_excel(self.excel_data)
        #     logger.info(f"【Excel导出】已将{len(self.excel_data)}条记录导出到文件：{self.excel_file_path}")
        # except Exception as e:
        #     logger.error(f"导出Excel文件失败: {e}")

    def handle_withdrawal_json(self, platform, appendix_flag, html_content):
        """解析HTML格式的提现日志数据"""
        if not html_content:
            logger.info(f"平台【{platform}】用户：{appendix_flag}, 查询失败。")
            return None

        try:
            soup = BeautifulSoup(html_content, 'html.parser')

            # 查找表格中的所有数据行（排除表头）
            table = soup.find('table', class_='bg_tr')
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
                if len(cells) < 21:  # 根据HTML结构，应该有21列
                    continue

                try:
                    item = {
                        "序号": cells[0].get_text(strip=True),
                        "商户号": cells[1].get_text(strip=True),
                        "公司简称": cells[2].get_text(strip=True),
                        "公司名称": cells[3].get_text(strip=True),
                        "提现流水号": cells[4].get_text(strip=True),
                        "提现金额": float(cells[5].get_text(strip=True)) if cells[5].get_text(strip=True) else 0.0,
                        "提现币种": cells[6].get_text(strip=True),
                        "实际收款金额": float(cells[7].get_text(strip=True)) if cells[7].get_text(strip=True) else 0.0,
                        "记账币种": cells[8].get_text(strip=True),
                        "外币金额": float(cells[9].get_text(strip=True)) if cells[9].get_text(strip=True) else 0.0,
                        "结算币种": cells[10].get_text(strip=True),
                        "汇率": float(cells[11].get_text(strip=True)) if cells[11].get_text(strip=True) else 0.0,
                        "提现手续费": float(cells[12].get_text(strip=True)) if cells[12].get_text(strip=True) else 0.0,
                        "账号": cells[13].get_text(strip=True),
                        "户名": cells[14].get_text(strip=True),
                        "付款通道": cells[15].get_text(strip=True),
                        "付款机构": cells[16].get_text(strip=True),
                        "提现状态": cells[17].get_text(strip=True),
                        "结算类型": cells[18].get_text(strip=True),
                        "提现申请时间": cells[19].get_text(strip=True),
                        "提现确认时间": cells[20].get_text(strip=True)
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
            import traceback
            logger.error(traceback.format_exc())
            return None

    def _process_page_items(self, platform, appendix_flag, items):
        """处理单页数据并立即写入Excel"""
        if not items:
            return 0

        # # 如果Excel文件未初始化，先创建
        # if not self.excel_file_path:
        #     self._init_excel_file()

        page_data = []
        count = 0
        for item in items:
            try:
                excel_row = {
                    "平台": platform,
                    "店铺": appendix_flag,
                    "商户号": item.get("商户号", ""),
                    "公司简称": item.get("公司简称", ""),
                    "公司名称": item.get("公司名称", ""),
                    "提现流水号": item.get("提现流水号", ""),
                    "提现金额": item.get("提现金额", 0.0),
                    "提现币种": item.get("提现币种", ""),
                    "实际收款金额": item.get("实际收款金额", 0.0),
                    "记账币种": item.get("记账币种", ""),
                    "外币金额": item.get("外币金额", 0.0),
                    "结算币种": item.get("结算币种", ""),
                    "汇率": item.get("汇率", 0.0),
                    "提现手续费": item.get("提现手续费", 0.0),
                    "账号": item.get("账号", ""),
                    "户名": item.get("户名", ""),
                    "付款通道": item.get("付款通道", ""),
                    "付款机构": item.get("付款机构", ""),
                    "提现状态": item.get("提现状态", ""),
                    "结算类型": item.get("结算类型", ""),
                    "提现申请时间": item.get("提现申请时间", ""),
                    "提现确认时间": item.get("提现确认时间", "")
                }
                page_data.append(excel_row)
                count += 1
            except Exception as e:
                logger.error(f"【数据转换异常】item: {item}, 错误: {e}")

        # 立即将本页数据写入Excel
        # if page_data:
        #     self._append_to_excel(page_data)

        return count

    def get_withdrawal_list(self, platform: str, appendix_flag: str, token: str, current: int, page_size: int,
                            begin_date, end_date,
                            proxies=None):
        logger.info(
            f"【查询提现日志列表】开始监控，平台：{platform}，店铺名：{appendix_flag}.开始时间：{begin_date}，第：{current}页数据！！")

        # 从token中提取request_verifycation_token

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
            "Content-Type": "application/x-www-form-urlencoded",
            "Origin": "https://mppm.qunar.com",
            "Referer": "https://mppm.qunar.com/qunarMerchantManager/settlementquery.do",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
            "Cookie": token
        }

        url = f"{BASE_URL}/qunarMerchantManager/settlementquery.do"

        # 使用表单数据而不是JSON，page参数为当前页码
        body_data = f"page={current}&createtimeStr={begin_date}&createtimeEndStr={end_date}&status=99"

        response = requests.post(url, headers=headers, data=body_data, proxies=proxies, verify=False)
        status_code = response.status_code
        if status_code != 200:
            logger.error(
                f"【查询提现日志列表】平台：{platform}，店铺名：{appendix_flag}，状态码不正确。status_code={status_code}！！！！")
            return None

        ret_text = response.text
        if "用户登录" in ret_text:
            logger.error(f"platform：{platform},登录失效。需要重新登录！！")
            raise custom_exception.LoginException

        return ret_text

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

        # 生成2025年所有月份的起止日期
        # date_ranges = []
        # for month in range(1, 13):
        #     begin_date = f"2025-{month:02d}-01"
        #     # 计算该月的最后一天
        #     if month == 12:
        #         end_date = "2025-12-31"
        #     else:
        #         # 下个月1号减1天就是本月最后一天
        #         import calendar
        #         last_day = calendar.monthrange(2025, month)[1]
        #         end_date = f"2025-{month:02d}-{last_day:02d}"
        #
        #     date_ranges.append({
        #         "begin_date": begin_date,
        #         "end_date": end_date
        #     })
        #
        # logger.info(f"【日期范围】生成2025年共{len(date_ranges)}个日期范围")

        # for date_range in date_ranges:
        #     begin_date = date_range["begin_date"]
        #     end_date = date_range["end_date"]


        try:
            # 获取第一页数据
            ret_html = self.get_withdrawal_list(platform, appendix_flag, token, current_page, page_size,
                                                self.begin_date,
                                                self.end_date, self.proxies)
        except custom_exception.LoginException as e:
            qunar_script = QunarScript()
            token = qunar_script.login(account.user_name, account.password)
            logger.info(f"去哪儿重新登录！！token={token}")
            ret_html = self.get_withdrawal_list(platform, appendix_flag, token, current_page, page_size,
                                                self.begin_date,
                                                self.end_date, self.proxies)
            ##
            updateTokenById(account.id, token)


        # 解析第一页数据
        items = self.handle_withdrawal_json(platform, appendix_flag, ret_html)
        if not items:
            logger.info(f"平台【{platform}】店铺名：{appendix_flag},开始时间：{self.begin_date}，提现日志数据为空")
            return ""

        all_items.extend(items)

        # 处理第一页数据
        processed_count = self._process_page_items(platform, appendix_flag, items)
        logger.info(
            f"【第1页数据处理完成】店铺名 {appendix_flag} 本页处理 {processed_count} 条记录，累计 {self.total_exported_count} 条")

        # 从 HTML 中解析总页数
        soup = BeautifulSoup(ret_html, 'html.parser')
        pagination_div = soup.find('div', class_='pagination')
        total_pages = 1
        if pagination_div:
            # 查找“共X页”的文本
            pagination_text = pagination_div.get_text()
            match = re.search(r'共(\d+)页', pagination_text)
            if match:
                total_pages = int(match.group(1))

        logger.info(f"店铺名：{appendix_flag}, 总计 {total_pages} 页.")

        # 循环处理后续页面
        for page_num in range(2, total_pages + 1):
            time.sleep(2)
            logger.info(f"获取店铺名 {appendix_flag} 的第 {page_num}/{total_pages} 页数据...")
            ret_html = self.get_withdrawal_list(platform, appendix_flag, token, page_num, page_size, self.begin_date,
                                                self.end_date, self.proxies)
            if not ret_html:
                logger.error(f"平台【{platform}】店铺名：{appendix_flag}, 第 {page_num} 页数据获取失败")
                continue

            items = self.handle_withdrawal_json(platform, appendix_flag, ret_html)
            if not items:
                logger.warning(f"平台【{platform}】店铺名：{appendix_flag}, 第 {page_num} 页数据为空")
                continue

            all_items.extend(items)

            # 立即处理当前页数据
            # processed_count = self._process_page_items(platform, appendix_flag, items)
            logger.info(
                f"【第{page_num}页数据处理完成】店铺名 {appendix_flag} 本页处理 {processed_count} 条记录，累计 {self.total_exported_count} 条")


        return all_items

    def run(self):
        """执行监控主流程"""
        logger.info("【去哪儿提现日志】开始执行下载提现日志数据！！")
        self.excel_data.clear()
        self.excel_file_path = None
        self.total_exported_count = 0

        # 登录过了就不需要开启
        query_condition = {"type": "0", "platform": "qunar", "appendix_type": "AAT_PLATFORM"}
        if self.cid is not None:
            query_condition["appendix_flag"] = self.cid

        all_items = []
        accounts = get_accounts_by_condition(query_condition)
        logger.info(f"【去哪儿提现日志】共获取到账号数：{len(accounts)},重新查询登录后的账号数据！！")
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
        logger.info("【去哪儿提现日志】结束执行下载提现日志数据！")
        return all_items


if __name__ == "__main__":
    '''获取申请提现日志'''
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    monitor = WithDrawLogMain()

    ##改为定时任务监控执行
    monitor.run()
