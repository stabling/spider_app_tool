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
from pro_software_main.platform.eight_thousand_yi.eight_thousand_script import EightThousandYiScript
from pro_software_main.tools import custom_exception

BASE_URL = "https://mbillexprod.alipay.com"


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
        self.excel_file_path = f"{BASE_DIR}/out/支付宝_提现日志数据汇总_{timestamp}.xlsx"

        # 创建包含表头的空DataFrame并保存
        df_header = pd.DataFrame(
            columns=["平台", "店铺", "入账时间", "支付宝交易号", "商户订单号", "对方信息", "账务类型", "收支金额(元)",
                     "账户余额(元)", "付款备注", "备注"])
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

        status = ret_json.get("status", "")
        if status == "deny":
            logger.info("登录的token已失效，需要重新登录！！")
            raise custom_exception.LoginException

        if not ret_json.get("result", {}).get("detail", []):
            logger.info(f"平台【{platform}】用户：{appendix_flag}, 查询数据为空")
            return None



        return ret_json.get("result", {}).get("detail", [])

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
                # 金额转换（字符串转浮点数）
                def convert_amount(amount_str):
                    if amount_str is None or amount_str == "":
                        return 0
                    try:
                        return float(amount_str)
                    except (ValueError, TypeError):
                        return 0

                excel_row = {
                    "平台": platform,
                    "店铺": appendix_flag,
                    "入账时间": item.get("tradeTime", ""),
                    "支付宝交易号": item.get("tradeNo", ""),
                    "商户订单号": item.get("orderNo", ""),
                    "对方信息": item.get("othersideInfo", "") or item.get("otherAccountFullname", ""),
                    "账务类型": item.get("accountType", ""),
                    "收支金额(元)": convert_amount(item.get("tradeAmount", 0)),
                    "账户余额(元)": convert_amount(item.get("balance", 0)),
                    "付款备注": item.get("transMemo", ""),
                    "备注": item.get("buyerMemo", "") or item.get("bizDesc", "")
                }
                page_data.append(excel_row)
                count += 1
            except Exception as e:
                logger.error(f"【数据转换异常】item: {item}, 错误: {e}")

        # 立即将本页数据写入Excel
        if page_data:
            self._append_to_excel(page_data)

        return count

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

    def get_withdrawal_list(self, begin_date_str, end_date_str, platform: str, appendix_flag: str, token: str,
                            current: int, page_size: int,
                            proxies=None):
        logger.info(f"【查询提现日志列表】开始监控，平台：{platform}，店铺名：{appendix_flag}.第：{current}页数据！！")

        bill_user_id = self.get_cookie_value(token, "__TRACERT_COOKIE_bucUserId")

        # 构造查询URL
        setup1_url = f"{BASE_URL}/enterprise/fundAccountDetail.json?_output_charset=utf-8"

        # 提取sessionId
        session_id = self.get_cookie_value(token, "_CHIPS-ALIPAYJSESSIONID")
        logger.info(f"【阿里】用户名：{appendix_flag}，sessionId={session_id},bill_user_id={bill_user_id}")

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
        setup1_body_str = f"billUserId={bill_user_id}&pageNum={current}&pageSize=100&startDateInput={begin_date_str}&endDateInput={end_date_str}&showType=0&accountType=3&settleBillRadio=1&sortTarget=&sortType=&queryEntrance=1&querySettleAccount=false&switchToFrontEnd=true&_input_charset=gbk"

        # 发送POST请求
        response = requests.post(
            setup1_url,
            headers=headers,
            data=setup1_body_str.encode('utf-8'),
            verify=False,
        )

        ret_json = response.json()
        logger.info(f"【阿里】用户名：{bill_user_id}，billUserId：{bill_user_id}，response.json()：{ret_json}")
        return ret_json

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
        ret_json = self.get_withdrawal_list(self.begin_date, self.end_date, platform, appendix_flag, token, current_page,
                                            page_size, self.proxies)

        # 解析第一页数据
        items = self.handle_withdrawal_json(platform, appendix_flag, ret_json)
        if not items:
            logger.error(f"平台【{platform}】店铺名：{appendix_flag}, 提现日志数据为空")
            return None

        all_items.extend(items)

        # 处理第一页数据
        processed_count = self._process_page_items(platform, appendix_flag, items)
        logger.info(
            f"【第1页数据处理完成】店铺名 {appendix_flag}。开始日期：{self.begin_date}， 本页处理 {processed_count} 条记录，累计 {self.total_exported_count} 条")

        total_pages = ret_json.get("result", {}).get("paging", "")
        logger.info(f"店铺名：{appendix_flag}, 总计, {total_pages}页.")

        total_items = ret_json.get("result", {}).get("paging", {}).get("totalItems", {})
        page_size = ret_json.get("result", {}).get("paging", {}).get("sizePerPage", {})
        total_pages = (total_items + page_size - 1) // page_size
        logger.info(f"店铺名：{appendix_flag}, 总计{total_items}条数据, {total_pages}页.")

        for page_num in range(2, total_pages + 1):
            time.sleep(2)
            logger.info(f"获取店铺名 {appendix_flag} 的第 {page_num}/{total_pages} 页数据...")
            ret_json = self.get_withdrawal_list(self.begin_date, self.end_date, platform, appendix_flag, token,
                                                current_page, page_size, self.proxies)

            items = self.handle_withdrawal_json(platform, appendix_flag, ret_json)
            if not items:
                logger.error(f"平台【{platform}】店铺名：{appendix_flag}, 提现日志数据为空")
                return None
            all_items.append(items)

            # 立即处理当前页数据
            processed_count = self._process_page_items(platform, appendix_flag, items)
            logger.info(
                f"【第{page_num}页数据处理完成】店铺名 {appendix_flag} 本页处理 {processed_count} 条记录，累计 {self.total_exported_count} 条")

        return all_items

    def run(self):
        """执行监控主流程"""
        logger.info("【定时任务】开始执行下载提现日志数据！！")
        self.excel_data.clear()
        self.excel_file_path = None
        self.total_exported_count = 0

        # 登录过了就不需要开启
        query_condition = {"type": "0", "platform": "alipay", "appendix_type": "AAT_PLATFORM"}
        if self.cid is not None:
            query_condition["appendix_flag"] = self.cid
        all_items = []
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

        logger.info(f"【定时任务总结】总共写入 {self.total_exported_count} 条记录到文件：{self.excel_file_path}")
        logger.info("【定时任务】结束执行下载提现日志数据！")
        return all_items


if __name__ == "__main__":
    '''获取申请提现日志'''
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    monitor = WithDrawLogMain()

    ##改为定时任务监控执行
    monitor.run()
