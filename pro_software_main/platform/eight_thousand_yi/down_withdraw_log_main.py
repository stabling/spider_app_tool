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
from pro_software_main.platform.eight_thousand_yi.eight_thousand_script import EightThousandYiScript
from pro_software_main.tools import custom_exception

BASE_URL = "https://wallet.8000yi.com"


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
        self.excel_file_path = f"{BASE_DIR}/out/八千翼_提现日志数据汇总_{timestamp}.xlsx"

        # 创建包含表头的空DataFrame并保存
        df_header = pd.DataFrame(
            columns=["平台", "店铺", "流水号", "提现时间", "名称", "金额", "支付账号", "渠道", "状态", "失败原因"])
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

        if not ret_json.get("returndata", {}).get("ListResult", []):
            logger.info(f"平台【{platform}】用户：{appendix_flag}, 查询数据为空")
            return None

        return ret_json.get("returndata", {}).get("ListResult", [])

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
                # 解析时间戳 /Date(1767088055000)/ 格式
                def parse_timestamp(timestamp_str):
                    if not timestamp_str or not isinstance(timestamp_str, str):
                        return ""
                    match = re.search(r'/Date\((\d+)\)/', timestamp_str)
                    if match:
                        timestamp_ms = int(match.group(1))
                        return datetime.fromtimestamp(timestamp_ms / 1000).strftime('%Y-%m-%d %H:%M:%S')
                    return timestamp_str

                # 金额转换（分转元）
                def convert_amount(amount):
                    if amount is None:
                        return 0
                    try:
                        return float(amount) / 100
                    except (ValueError, TypeError):
                        return 0

                excel_row = {
                    "平台": platform,
                    "店铺": appendix_flag,
                    "流水号": item.get("DrawmoneyNo", ""),
                    "提现时间": parse_timestamp(item.get("ApplyTime", "")),
                    "名称": item.get("walletName", ""),
                    "金额": item.get("Dwmoney", 0),
                    "支付账号": item.get("ReceivableAccount", ""),
                    "渠道": item.get("DmSubStatusText", ""),
                    "状态": item.get("DWStateText", ""),
                    "失败原因": item.get("ThirdPartyWhy", "") if item.get("DWStateText") == "提现失败" else ""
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

        # 从token中提取request_verifycation_token
        request_verification_token = ""
        if token and "request_verifycation_token=" in token:
            # 使用正则表达式提取token值
            match = re.search(r'request_verifycation_token=([^;]+)', token)
            if match:
                request_verification_token = match.group(1)
                logger.info(f"从token中提取到request_verification_token: {request_verification_token}")
            else:
                logger.warning(f"未能从token中提取request_verification_token，token: {token}")
        else:
            logger.warning(f"token中不包含request_verifycation_token，token: {token}")
            raise custom_exception.LoginException

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
            "Content-Type": "application/x-www-form-urlencoded",
            "Origin": "https://wallet.8000yi.com",
            "Referer": "https://wallet.8000yi.com/Withdraw/SearchWithdrawRecord",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Cookie": token
        }

        url = f"{BASE_URL}/Withdraw/SearchWithdrawRecord"

        # 使用表单数据而不是JSON
        body_data = f"TransactionType=0&AgainMoney=0&EndMoney=0&againtime={self.begin_date[:10]}&endtime={self.end_date[:10]}&WiState=0&PageNum={current}&Applytype=QT&__RequestVerificationToken={request_verification_token}"

        response = requests.post(url, headers=headers, data=body_data, proxies=proxies, verify=False)
        status_code = response.status_code
        if status_code != 200:
            logger.error(
                f"【查询提现日志列表】平台：{platform}，店铺名：{appendix_flag}，状态码不正确。status_code={status_code}！！！！")
            return None

        ret_json = response.json()
        ret_msg = ret_json.get("returnmessage", "")
        if "重新登录" in ret_msg:
            logger.error(f"platform：{platform},登录失效。需要重新登录！！")
            raise custom_exception.LoginException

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
        try:
            # 获取第一页数据
            ret_json = self.get_withdrawal_list(platform, appendix_flag, token, current_page, page_size, self.proxies)
        except custom_exception.LoginException as e:
            eight_script = EightThousandYiScript()
            token = eight_script.login(account.user_name, account.password)
            logger.info(f"去哪儿重新登录！！token={token}")
            if token is not None:
                ret_json = self.get_withdrawal_list(platform, appendix_flag, token, current_page, page_size,
                                                    self.proxies)
                ##
                updateTokenById(account.id, token)

        # 解析第一页数据
        items = self.handle_withdrawal_json(platform, appendix_flag, ret_json)
        if not items:
            logger.error(f"平台【{platform}】店铺名：{appendix_flag}, 提现日志数据为空")
            return None

        all_items.extend(items)

        # 处理第一页数据
        processed_count = self._process_page_items(platform, appendix_flag, items)
        logger.info(
            f"【第1页数据处理完成】店铺名 {appendix_flag} 本页处理 {processed_count} 条记录，累计 {self.total_exported_count} 条")

        total_pages = ret_json.get("returndata", {}).get("PageCount", "")
        logger.info(f"店铺名：{appendix_flag}, 总计, {total_pages}页.")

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
        logger.info("【八千翼】开始执行下载提现日志数据！！")
        self.excel_data.clear()
        self.excel_file_path = None
        self.total_exported_count = 0

        # 登录过了就不需要开启
        query_condition = {"type": "0", "platform": "8000yi", "appendix_type": "AAT_PLATFORM"}
        if self.cid is not None:
            query_condition["appendix_flag"] = self.cid


        all_items = []
        accounts = get_accounts_by_condition(query_condition)
        logger.info(f"【八千翼】共获取到账号数：{len(accounts)},重新查询登录后的账号数据！！")
        for account in accounts:
            logger.info("-" * 70)
            item = {}
            cid = account.appendix_flag
            ret_data = self._process_account(account)
            item["cid"] = cid
            item["row_datas"] = ret_data
            all_items.append(item)
            logger.info("_" * 70 + "  \r\n")

        logger.info("【八千翼】结束执行下载提现日志数据！")
        return all_items


if __name__ == "__main__":
    '''获取申请提现日志'''
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    monitor = WithDrawLogMain()

    ##改为定时任务监控执行
    monitor.run()
