import asyncio
import logging
import os
import shutil
import time
from datetime import datetime, timedelta
import pandas as pd
import urllib3
from apps.common.confs import SEND_ORDER_DIFF_MAIL_BODY
from apps.common.constants import DOWN_EXCEL_PATH
from apps.common.functions import json_file_with_lock
from apps.dao.yuetu_account_dao import get_accounts_by_platform
from apps.platform.third.qunar_script import get_domain_all_order, export_ticket_excel, get_account_all_domain
from apps.utils.locks import order_prefix_air_code_lock
from apps.utils.loggings import web_app_log as logger
from apps.order.order_script import process_excel_file, order_prefix_air_code_path
from apps.utils.mail_sender import AliMailSender

##每日风险单增量分析
class MainWindow():
    def get_latest_file_path(self, domain_name, original_path):
        """
        获取昨日文件路径，如果不存在则返回最近日期的文件路径
        返回:
            dict: {
                "directory": 目录路径,
                "filename": 文件名,
                "full_path": 完整路径,
                "date": 文件日期,
                "is_yesterday": 是否是昨日文件
            }
        """
        # 获取昨天的日期
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")

        # 提取基础目录（到tkt.trade.qunar.com）
        parts = original_path.replace("\\", "/").split("/")
        base_dir = "/".join(parts[:parts.index(domain_name) + 1])

        # 构建昨日文件路径
        yesterday_filename = f"{yesterday}_原始风险订单.xlsx"
        yesterday_path = os.path.join(base_dir, yesterday, yesterday_filename).replace("\\", "/")

        # 如果昨日文件存在，直接返回
        if os.path.exists(yesterday_path):
            return {
                "directory": os.path.join(base_dir, yesterday).replace("\\", "/"),
                "filename": yesterday_filename,
                "full_path": yesterday_path,
                "date": yesterday,
                "is_yesterday": True
            }

        # 如果昨日文件不存在，查找base_dir下所有日期目录
        date_dirs = []
        for dir_name in os.listdir(base_dir):
            try:
                # 验证是否是YYYY-MM-DD格式的目录
                datetime.strptime(dir_name, "%Y-%m-%d")
                date_dirs.append(dir_name)
            except ValueError:
                continue

        # 如果没有找到任何日期目录
        if not date_dirs:
            logging.error(f"在 {base_dir} 下未找到任何有效的日期目录")
            return None

        # 按日期排序（从新到旧）
        date_dirs.sort(reverse=True)
        if len(date_dirs) > 1:
            latest_date = date_dirs[1]
        else:
            logger.error(f"在 {base_dir} 目录下只存在一个目录")
            return None

        # 构建最近日期的文件路径
        latest_filename = f"{latest_date}_原始风险订单.xlsx"
        latest_path = os.path.join(base_dir, latest_date, latest_filename).replace("\\", "/")

        # 验证文件是否存在
        if not os.path.exists(latest_path):
            logger.error(f"在 {latest_date} 目录下未找到文件 {latest_filename}")
            return None

        return {
            "directory": os.path.join(base_dir, latest_date).replace("\\", "/"),
            "filename": latest_filename,
            "full_path": latest_path,
            "date": latest_date,
            "is_yesterday": False
        }

    def compare_file_diff(self, old_file_path, old_date, new_file_path, new_date):
        '''
        比对文件差异，并将文件存储在new_file_path的同级目录下
        :param new_date:
        :param old_date:
        :param old_file_path:
        :param new_file_path:
        :return:
        '''
        try:
            # 读取两个Excel文件
            df1 = pd.read_excel(old_file_path)
            df2 = pd.read_excel(new_file_path)

            # 假设我们要用'列A'和'列B'作为匹配键，比较'列C'的值是否一致
            key_columns = ['订单号', '乘机人姓名']
            compare_column = '押款金额'

            # 合并两个DataFrame
            merged = df1.merge(df2, on=key_columns, how='outer',
                               suffixes=('_file1', '_file2'),
                               indicator=True)

            # 处理差异数据
            # 1. 仅file1存在的数据
            # only_in_file1 = merged[merged['_merge'] == 'left_only'].copy()
            # # 保留file1的数据
            # for col in df1.columns:
            #     if col in key_columns:
            #         continue
            #     if f'{col}_file1' in only_in_file1.columns:
            #         only_in_file1[col] = only_in_file1[f'{col}_file1']
            # only_in_file1['差异类型'] = '仅file1存在'

            # 2. 仅file2存在的数据
            only_in_file2 = merged[merged['_merge'] == 'right_only'].copy()
            # 保留file2的数据
            for col in df2.columns:
                if col in key_columns:
                    continue
                if f'{col}_file2' in only_in_file2.columns:
                    only_in_file2[col] = only_in_file2[f'{col}_file2']
            only_in_file2['差异类型'] = '仅file2存在'

            # 3. 共同存在但金额不一致的数据
            common_rows = merged[merged['_merge'] == 'both'].copy()
            common_rows['值是否一致'] = common_rows[f'{compare_column}_file1'] == common_rows[f'{compare_column}_file2']
            mismatched = common_rows[~common_rows['值是否一致']].copy()
            # 保留file2的数据
            for col in df2.columns:
                if col in key_columns:
                    continue
                if f'{col}_file2' in mismatched.columns:
                    mismatched[col] = mismatched[f'{col}_file2']
            mismatched['差异类型'] = '金额不一致'
            mismatched['file1_押款金额'] = mismatched[f'{compare_column}_file1']
            mismatched['file2_押款金额'] = mismatched[f'{compare_column}_file2']

            # 合并所有差异数据
            # diff_data = pd.concat([mismatched, only_in_file1, only_in_file2])
            diff_data = pd.concat([mismatched, only_in_file2])

            # 选择输出列
            output_cols = list(df2.columns) + ['file1_押款金额', '差异类型']

            ##获取文件2目录的绝对路径
            dir_path = os.path.dirname(new_file_path)
            out_file = f"{dir_path}/{new_date}_{old_date}_diff.xlsx"

            logger.info(f"已比对文件差异成功！！！！，差异结果保存在 {out_file}")
            # 保存结果 - 确保至少一个可见工作表
            with pd.ExcelWriter(out_file, engine='openpyxl') as writer:
                diff_data[output_cols].to_excel(writer, sheet_name='All Differences', index=False, columns=output_cols)

                # 确保至少一个可见工作表
                if len(writer.sheets) == 0:  # 如果没有工作表被创建
                    pd.DataFrame().to_excel(writer, sheet_name='Empty Sheet')  # 创建一个空工作表

            return out_file

        except Exception as e:
            logger.error(f"比对文件时出错: {str(e)}")

    def wait_until_next_run(self):
        """
        计算到下一个运行时间（明天早上9点）需要等待的秒数
        """
        now = datetime.now()
        next_run = now.replace(hour=9, minute=0, second=0, microsecond=0)
        
        # 如果当前时间已经超过今天的9点，则下次运行是明天的9点
        if now.hour >= 9:
            next_run += timedelta(days=1)
            
        # 计算需要等待的时间（秒）
        wait_seconds = (next_run - now).total_seconds()
        logger.info(f"当前时间: {now.strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info(f"下次运行时间: {next_run.strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info(f"需要等待 {wait_seconds} 秒")
        
        return wait_seconds

    def run_scheduler(self):
        """
        调度器：每天早上9点运行main函数
        """
        while True:
            # 计算等待时间
            wait_seconds = self.wait_until_next_run()
            
            # 等待到下次运行时间
            if wait_seconds > 0:
                logger.info(f"程序将等待 {wait_seconds} 秒后运行...")
                time.sleep(wait_seconds)
            
            # 执行主函数
            try:
                self.main()
                logger.info("今日任务执行完成")
            except Exception as e:
                logger.error(f"执行任务时出错: {str(e)}")
            
            # 等待一小段时间确保不会在同一天内重复执行
            time.sleep(60)

    def main(self):
        logger.info("开始执行main函数")
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        send_file_list = []

        ###init，读取配置文件order_prefix_air_code.json
        data_json_list = json_file_with_lock(order_prefix_air_code_path, order_prefix_air_code_lock)
        ##将data_json_list 转换为字典
        order_prefix_map = {data["order_prefix"]: data for data in data_json_list}

        ###setup1 去下载获取去哪儿所有用户的最新的数据
        current_date = datetime.now().strftime("%Y-%m-%d")
        pack_dir = f"{DOWN_EXCEL_PATH}\\{current_date}"
        platform_list = [{"name": "fuwu_qunar", "name_cn": "去哪儿"}]

        for platform_info in platform_list:
            platform_name = platform_info.get("name", "")
            platform_name_cn = platform_info.get("name_cn", "")
            logger.info(f"平台：【{platform_name_cn}】,查询数据库记录！！！！")
            accounts = get_accounts_by_platform(platform_name)
            logger.info(f"平台：【{platform_name_cn}】,存在{len(accounts)}条记录。开始执行数据下载！！！")
            for account in accounts:
                user_name = account.user_name
                token = account.token
                domains = get_account_all_domain(user_name, token)
                for domain in domains:
                    domain_name = domain.get("domain", "")
                    images_dir = f"{pack_dir}\\images\\{domain_name}"
                    if not os.path.exists(images_dir):
                        os.makedirs(images_dir)

                    get_domain_all_order(token, domain_name)
                    down_file_path = export_ticket_excel(token, domain_name, current_date)
                    if down_file_path is None:
                        logger.error(f"用户：{user_name},域名：{domain_name},没有获取到下载的文件名")
                        continue
                    ## 上一次最新的文件名
                    latest_file_info = self.get_latest_file_path(domain_name, down_file_path)
                    if latest_file_info is None:
                        logger.error(
                            f"用户：{user_name},域名：{domain_name},没有获取到上一次的文件，直接全量比较！down_file_path={down_file_path}")
                        diff_file_path = down_file_path
                    else:
                        latest_date = latest_file_info.get("date", "")
                        latest_full_path = latest_file_info.get("full_path", "")
                        logger.info(f"latest_date={latest_date},latest_full_path={latest_full_path}")
                        ## 比对上一次的文件和当前导出生成的文件差异。存储到新文件2025-06-06_2025-06-05_差异记录.xlsx
                        diff_file_path = self.compare_file_diff(latest_full_path, latest_date, down_file_path, current_date)

                    if diff_file_path is not None:
                        logger.info(f"开始处理文件: {diff_file_path}")
                        result = loop.run_until_complete(
                            process_excel_file(domain_name, current_date, diff_file_path, order_prefix_map, pack_dir))
                        logger.info(f"文件处理结果: {result}")
                        # if not result:
                        #     raise Exception("文件处理失败")
                        # else:
                        if result:
                            send_file_list.append(result)


        if len(send_file_list) > 0:
            # 压缩目录
            archive_path = shutil.make_archive(current_date, 'zip', pack_dir)
            #
            logger.info(f"待发送的附件数：{archive_path},开始发送邮件")
            email_sender = AliMailSender()
            email_sender.send_email(f"【去哪儿】风险订单筛选结果邮件,日期：{current_date}", archive_path,
                                    SEND_ORDER_DIFF_MAIL_BODY)


if __name__ == "__main__":
    mainWindow = MainWindow()
    # 如果需要定时执行，使用 run_scheduler
    mainWindow.run_scheduler()
    
    # 如果只需要立即执行一次，使用 main
    # mainWindow.main()