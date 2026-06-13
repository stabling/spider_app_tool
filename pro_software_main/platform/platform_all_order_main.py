import asyncio
import os
import shutil
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Set

import pandas as pd
import urllib3
from PyQt5 import QtWidgets
from PyQt5.QtCore import QDate

from apps.common.constants import BASE_DIR, DOWN_PLATFORM_FREEZE_EXCEL_PATH, DOWN_PLATFORM_ALL_ORDER_EXCEL_PATH
from apps.dao.yuetu_account_dao import get_accounts_by_platform, updateTokenById
from apps.order.order_script import call_third_party_api
from apps.platform.third.eight_thousand_yi_script import down_order_type_excel as eight_thousand_yi_down_order_type_excel,login as eight_thousand_yi_login
from apps.platform.third.qunar_script import get_account_all_domain, down_order_type_excel as qunar_down_order_type_excel
from apps.platform.third.xiecheng_script import down_order_type_excel as xiecheng_down_order_type_excel
from apps.utils.locks import order_prefix_air_code_lock
from apps.utils.loggings import web_app_log as logger
from ui.platform_all_order.platform_all_order import Ui_AllOrderGroupBox
from apps.platform.third.fuwu_tongcheng_script import login as fuwu_tongcheng_login, down_order_type_excel as fuwu_tongcheng_down_order_type_excel
from apps.platform.third.fuwu_alipay_script import down_order_type_excel as fuwu_alipay_down_order_type_excel,login as fuwu_alipay_login
from apps.platform.third.allblue_script import allblue_login
from apps.common.functions import json_file_with_lock
from apps.platform.third.seabay_script import get_carriers_info
from apps.common.functions import update_json_file_with_lock
from apps.platform.third.fuwu_yilvxing_script import down_order_type_excel as fuwu_yilvxing_down_order_type_excel,login as fuwu_yilvxing_login
from apps.platform.third.fuwu_jintong_script import down_order_type_excel as fuwu_jintong_down_order_type_excel
# from utils.requests_sessions import get_local_proxy_ip

##订单前缀对应的航司编码，默认
order_prefix_air_code_path = f'{BASE_DIR}/resource/order/order_prefix_air_code.json'

##多平台应收，应付所有订单的下载，以及上传财务系统
class MainWindow(QtWidgets.QGroupBox):
    def __init__(self):
        super().__init__()
        self.ui = Ui_AllOrderGroupBox()
        self.ui.setupUi(self)
        self.ui.downButton.clicked.connect(self.down_excel_file)
        self.ui.importButton.clicked.connect(self.import_excel_file)
        ###对接的平台
        # self.platform_list = [{"name": "8000yi", "name_cn": "八千翼"},{"name":"fuwu_qunar","name_cn":"去哪儿"},{"name":"xiecheng","name_cn":"携程"},{"name": "fuwu_tongcheng", "name_cn": "同程业务平台"},{"name": "fuwu_alipay", "name_cn": "阿里业务平台"},{"name": "fuwu_yilvxing", "name_cn": "易旅行"},{"name": "fuwu_jintong", "name_cn": "今通"}]
        self.platform_list = [{"name": "fuwu_alipay", "name_cn": "阿里业务平台"}]

        ###查询文件的日期
        self.search_date_time = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        date = QDate.fromString(self.search_date_time, "yyyy-MM-dd")
        self.ui.dateEdit.setDisplayFormat("yyyy-MM-dd")  # 强制补零
        self.ui.dateEdit.setDate(date)
        self.down_current_path = os.path.join(DOWN_PLATFORM_ALL_ORDER_EXCEL_PATH, self.search_date_time)

    def write_and_show_log_info(self, msg):
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        log_msg = f"{now} {msg}"
        logger.info(msg)
        self.ui.logTextEdit.append(log_msg)
        
        # 滚动到最底部，确保最新日志可见
        self.ui.logTextEdit.verticalScrollBar().setValue(
            self.ui.logTextEdit.verticalScrollBar().maximum()
        )
        
        # 强制更新界面
        QtWidgets.QApplication.processEvents()

    def write_and_show_log_error(self,msg):
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        log_msg = f"{now} {msg}"
        logger.error(msg)
        self.ui.logTextEdit.append(log_msg)


    def down_excel_file(self):
        platform_names_cn = '、'.join([p['name_cn'] for p in self.platform_list])
        self.search_date_time = self.ui.dateEdit.text()
        self.write_and_show_log_info(f"开始下载Excel文件，下载查询文件日期：{self.search_date_time}。目前对接平台集合： 【{platform_names_cn}】")
        # proxies = get_local_proxy_ip()
        proxies = None

        for platform_info in self.platform_list:
            platform_name = platform_info.get("name", "")
            platform_name_cn = platform_info.get("name_cn", "")
            try:
                logger.info(f"平台：【{platform_name_cn}】,查询数据库记录！！！！")
                accounts = get_accounts_by_platform(platform_name)
                self.write_and_show_log_info(f"平台：【{platform_name_cn}】,存在{len(accounts)}条记录。开始执行数据下载！！！")
                for account in accounts:
                    self.write_and_show_log_info(f"--------------------------------------------------")
                    # self.write_and_show_log_info(f"开始处理平台数据：{platform_name_cn},账号：{account.user_name}")
                    platform = account.platform
                    user_name = account.user_name
                    token = account.token
                    appendix_flag = account.appendix_flag
                    password = account.password
                    ##携程
                    if platform == "tools":
                        ##退票，出票，风控冻结订单下载
                        self.xiecheng_type_list = [
                            {"type_": 1, "type_name_cn": "出票费审核列表"},
                            {"type_": 2, "type_name_cn": "退票费审核列表"},
                            {"type_": 3, "type_name_cn": "改签审核列表"},
                            {"type_": 4, "type_name_cn": "行李额_出票"},
                            {"type_": 5, "type_name_cn": "行李额_退票"},
                            {"type_": 6, "type_name_cn": "值机_出票"},
                            {"type_": 7, "type_name_cn": "值机_退票"},
                            {"type_": 8, "type_name_cn": "选座_出票"},
                            {"type_": 9, "type_name_cn": "选座_退票"},
                            {"type_": 10, "type_name_cn": "手提行李箱_出票"}
                        ]

                        for type_info in self.xiecheng_type_list:
                            type_name_cn = type_info.get("type_name_cn", "")
                            down_file = xiecheng_down_order_type_excel(platform=platform,type_json=type_info, down_date=self.search_date_time,
                                                              user_name=user_name, appendix_flag=appendix_flag,
                                                              token=token,proxies=proxies)
                            if down_file is not None:
                                self.write_and_show_log_info(
                                    f"用户名：{user_name},文件类型：{type_name_cn},文件下载成功。")
                            else:
                                self.write_and_show_log_error(
                                    f"用户名：{user_name},文件类型：{type_name_cn},文件下载失败！！")

                    ##去哪儿
                    elif platform_name == "fuwu_qunar":
                        domains = get_account_all_domain(user_name, token)
                        for domain in domains:
                            domain_name = domain.get("domain", "")
                            self.qunar_type_list = [{"type_": 1, "type_name_cn": "服务单"},
                                                       {"type_": 2, "type_name_cn": "退款待确认"},
                                                       {"type_": 3, "type_name_cn": "已向上游提交"},
                                                       {"type_": 4, "type_name_cn": "待退款"},
                                                       {"type_": 5, "type_name_cn": "退款完成"},
                                                       {"type_": 6, "type_name_cn": "改签待处理"},
                                                       {"type_": 7, "type_name_cn": "附加服务订单_已分账"},
                                                       {"type_": 8, "type_name_cn": "附加服务订单_已处理"},
                                                       {"type_": 9, "type_name_cn": "附加服务订单_已退款"},]

                            for type_info in self.qunar_type_list:
                                type_name_cn = type_info.get("type_name_cn","")
                                ##下载不同类型的订单
                                down_file = qunar_down_order_type_excel(platform=platform,type_json=type_info, down_date=self.search_date_time,
                                                                  user_name=user_name, appendix_flag=appendix_flag,
                                                                  domain=domain_name,token=token, proxies=proxies)
                                if down_file is not None:
                                    self.write_and_show_log_info(
                                        f"用户名：{user_name},域名：{domain_name},文件类型：{type_name_cn},文件下载成功。")
                                else:
                                    self.write_and_show_log_error(
                                        f"用户名：{user_name},域名：{domain_name},文件类型：{type_name_cn},文件下载失败！！")


                    ##易旅行
                    elif platform_name == "fuwu_yilvxing":
                        self.fuwu_tongcheng_type_list = [{"type_": 1, "type_name_cn": "出票订单报表"},
                                                         {"type_": 2, "type_name_cn": "退票订单报表"},
                                                         {"type_": 3, "type_name_cn": "改签订单报表"}]

                        for type_info in self.fuwu_tongcheng_type_list:
                            type_name_cn = type_info.get("type_name_cn", "")
                            down_file = fuwu_yilvxing_down_order_type_excel(platform=platform,type_json=type_info, down_date=self.search_date_time,
                                                                  user_name=user_name, appendix_flag=appendix_flag,token=token, proxies=proxies)
                            if down_file is not None:
                                if down_file == "login again":
                                    ##重新登录
                                    self.write_and_show_log_error(f"用户名：{user_name},登录已失效")
                                    token = fuwu_yilvxing_login(user_name, password)
                                    if token is None:
                                        self.write_and_show_log_error(
                                            f"用户名：{user_name},登录失败，请检查用户名密码！")
                                    else:
                                        self.write_and_show_log_info(
                                            f"用户名：{user_name},登录成功！将token修改至数据库")
                                        updateTokenById(account.id, token)
                                        down_file = fuwu_yilvxing_down_order_type_excel(platform=platform,
                                                                                         type_json=type_info,
                                                                                         down_date=self.search_date_time,
                                                                                         user_name=user_name,
                                                                                         appendix_flag=appendix_flag,
                                                                                         token=token,
                                                                                         proxies=proxies)

                                if down_file is not None:
                                    self.write_and_show_log_info(
                                        f"用户名：{user_name},文件类型：{type_name_cn},文件下载成功。")
                                else:
                                    self.write_and_show_log_info(
                                        f"用户名：{user_name},文件类型：{type_name_cn},文件下载失败。")

                            else:
                                self.write_and_show_log_info(
                                    f"用户名：{user_name},文件类型：{type_name_cn},文件下载失败。")


                    elif platform_name == "fuwu_tongcheng":

                        self.fuwu_tongcheng_type_list = [{"type_": 1, "type_name_cn": "出票订单列表"},
                                                   {"type_": 2, "type_name_cn": "退票订单列表"},
                                                   {"type_": 3, "type_name_cn": "改签订单列表"},
                                                   {"type_": 4, "type_name_cn": "行李额出票订单列表"},
                                                   {"type_": 5, "type_name_cn": "值机出票订单列表"},
                                                   {"type_": 6, "type_name_cn": "辅营退票订单列表"}]

                        for type_info in self.fuwu_tongcheng_type_list:
                            type_name_cn = type_info.get("type_name_cn", "")

                            down_file = fuwu_tongcheng_down_order_type_excel(platform=platform,type_json=type_info, down_date=self.search_date_time,
                                                                      user_name=user_name, appendix_flag=appendix_flag,token=token, proxies=proxies)
                            if down_file is not None:
                                if down_file == "login again":
                                    ##重新登录
                                    self.write_and_show_log_error(f"用户名：{user_name},登录已失效")
                                    token = fuwu_tongcheng_login(user_name, password)
                                    if token is None:
                                        self.write_and_show_log_error(f"用户名：{user_name},登录失败，请检查用户名密码！")
                                    else:
                                        self.write_and_show_log_info(
                                            f"用户名：{user_name},登录成功！将token修改至数据库")
                                        updateTokenById(account.id, token)
                                        down_file = fuwu_tongcheng_down_order_type_excel(platform=platform,
                                                                                         type_json=type_info,
                                                                                         down_date=self.search_date_time,
                                                                                         user_name=user_name,
                                                                                         appendix_flag=appendix_flag,
                                                                                         token=token, proxies=proxies)
                                        if down_file is not None:
                                            self.write_and_show_log_info(
                                                f"用户名：{user_name},文件类型：{type_name_cn},文件下载成功。")
                                        else:
                                            self.write_and_show_log_info(
                                                f"用户名：{user_name},文件类型：{type_name_cn},文件下载失败。")
                                else:
                                    self.write_and_show_log_info(f"用户名：{user_name},文件类型：{type_name_cn},文件下载成功。")
                            else:
                                self.write_and_show_log_error(
                                    f"用户名：{user_name},文件类型：{type_name_cn},文件下载失败！！")


                    elif platform_name == "fuwu_alipay":
                        self.fuwu_alipay_type_list = [{"type_": 1, "type_name_cn": "出票对账报表"},
                                                      {"type_": 2, "type_name_cn": "退票对账报表"},
                                                      {"type_": 3, "type_name_cn": "改签对账报表"},
                                                      {"type_": 4, "type_name_cn": "出票列表行李"}]
                        for type_info in self.fuwu_alipay_type_list:
                            type_name_cn = type_info.get("type_name_cn", "")

                            down_file = fuwu_alipay_down_order_type_excel(platform=platform, type_json=type_info,
                                                                          down_date=self.search_date_time,
                                                                          user_name=user_name,
                                                                          appendix_flag=appendix_flag,
                                                                          token=token, proxies=proxies)

                            if down_file is not None:
                                if down_file == "login again":
                                    ##重新登录
                                    self.write_and_show_log_error(f"用户名：{user_name},登录已失效")
                                    token = fuwu_alipay_login(user_name, password)
                                    if token is None:
                                        self.write_and_show_log_error(f"用户名：{user_name},登录失败，请检查用户名密码！")
                                    else:
                                        self.write_and_show_log_info(
                                            f"用户名：{user_name},登录成功！将token修改至数据库")
                                        updateTokenById(account.id, token)
                                        down_file = fuwu_alipay_down_order_type_excel(platform=platform,
                                                                                         type_json=type_info,
                                                                                         down_date=self.search_date_time,
                                                                                         user_name=user_name,
                                                                                         appendix_flag=appendix_flag,
                                                                                         token=token, proxies=proxies)
                                        if down_file is not None:
                                            self.write_and_show_log_info(
                                                f"用户名：{user_name},文件类型：{type_name_cn},文件下载成功。")

                                self.write_and_show_log_info(
                                    f"用户名：{user_name},文件类型：{type_name_cn},文件下载成功。")
                            else:
                                self.write_and_show_log_info(
                                    f"用户名：{user_name},文件类型：{type_name_cn},文件下载失败。")

                    elif platform_name == "8000yi":
                        self.eight_thousand_yi_type_list = [{"type_": 1, "type_name_cn": "出票报表"},
                                                      {"type_": 2, "type_name_cn": "退票报表"},
                                                      {"type_": 3, "type_name_cn": "改签报表"}]
                        # self.eight_thousand_yi_type_list = [{"type_": 1, "type_name_cn": "出票报表"}]
                        for type_info in self.eight_thousand_yi_type_list:
                            type_name_cn = type_info.get("type_name_cn", "")
                            down_file = eight_thousand_yi_down_order_type_excel(platform=platform, type_json=type_info,
                                                                          down_date=self.search_date_time,
                                                                          user_name=user_name,
                                                                          appendix_flag=appendix_flag,
                                                                          token=token, proxies=proxies)

                            if down_file is not None:

                                if down_file == "login again":
                                    ##重新登录
                                    self.write_and_show_log_error(f"用户名：{user_name},登录已失效")
                                    token = eight_thousand_yi_login(user_name, password)
                                    if token is None:
                                        self.write_and_show_log_error(f"用户名：{user_name},登录失败，请检查用户名密码！")
                                    else:
                                        self.write_and_show_log_info(
                                            f"用户名：{user_name},登录成功！将token修改至数据库")
                                        updateTokenById(account.id, token)
                                        down_file = eight_thousand_yi_down_order_type_excel(platform=platform,
                                                                                         type_json=type_info,
                                                                                         down_date=self.search_date_time,
                                                                                         user_name=user_name,
                                                                                         appendix_flag=appendix_flag,
                                                                                         token=token, proxies=proxies)
                                        if down_file is not None:
                                            self.write_and_show_log_info(
                                                f"用户名：{user_name},文件类型：{type_name_cn},文件下载成功。")
                                        else:
                                            self.write_and_show_log_info(
                                                f"用户名：{user_name},文件类型：{type_name_cn},文件下载失败。")
                                else:
                                    self.write_and_show_log_info(
                                        f"用户名：{user_name},文件类型：{type_name_cn},文件下载成功。")
                            else:
                                self.write_and_show_log_info(
                                    f"用户名：{user_name},文件类型：{type_name_cn},文件下载失败。")


                    elif platform_name == "fuwu_jintong":

                        self.fuwu_jintong_type_list = [{"type_": 1, "type_name_cn": "出票订单列表"},
                                                   {"type_": 2, "type_name_cn": "退票订单列表"},
                                                   {"type_": 3, "type_name_cn": "改签订单列表"}]
                        # self.fuwu_jintong_type_list = [{"type_": 2, "type_name_cn": "退票订单列表"}]

                        for type_info in self.fuwu_jintong_type_list:
                            type_name_cn = type_info.get("type_name_cn", "")

                            down_file = fuwu_jintong_down_order_type_excel(platform=platform, type_json=type_info,
                                                                             down_date=self.search_date_time,
                                                                             user_name=user_name,
                                                                             appendix_flag=appendix_flag, token=token,
                                                                             proxies=proxies)

                            if down_file is not None:
                                self.write_and_show_log_info(
                                    f"用户名：{user_name},文件类型：{type_name_cn},文件下载成功。")
                            else:
                                self.write_and_show_log_info(
                                    f"用户名：{user_name},文件类型：{type_name_cn},文件下载失败。")

                self.write_and_show_log_info(f"--------------------------------------------------\n")



            # 获取账号的冻结资金
            except Exception as e:
                logger.error(f"平台：{platform_name_cn}，下载Excel文件异常。e={e}")
                self.write_and_show_log_error(f"平台：{platform_name_cn},下载Excel文件异常，请联系管理员")

        self.write_and_show_log_info(
            f"下载Excel文件完成，下载查询文件日期：{self.search_date_time}。目前对接平台集合： 【{platform_names_cn}】")

    def get_all_files(self,directory):
        path = Path(directory)
        return [str(file) for file in path.rglob('*') if file.is_file()]

    def copy_files_with_suffix(self, source_dir: str) -> Set[Path]:
        """
        复制文件到同级 output_file 目录，并返回新文件路径集合
        修复：跳过 output_file 目录，避免无限循环
        """
        source_dir = Path(source_dir).absolute()
        new_files = set()

        for file_path in source_dir.rglob('*'):
            # 跳过 output_file 目录及其内容
            if "output_file" in file_path.parts:
                continue

            if file_path.is_file():
                output_dir = file_path.parent / "output_file"
                output_dir.mkdir(exist_ok=True)

                new_name = f"{file_path.stem}_diff.xlsx"
                new_path = output_dir / new_name

                shutil.copy2(file_path, new_path)
                new_files.add(new_path)

        return new_files


    def analysis_excel_file(self):
        self.write_and_show_log_info("开始增量分析Excel文件")
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        current_date = self.search_date_time
        # 获取昨天的日期
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        latest_path = self.get_latest_path()
        if latest_path is None:
            logger.error(
                f"没有获取到上一次的日期目录，直接全量比较！down_file_path={self.down_current_path}")
            current_path = self.down_current_path
            diff_file_path_list = self.copy_files_with_suffix(current_path)
            logger.info(f"需要全量处理的文件数量：{len(diff_file_path_list)}")
        else:
            latest_date = latest_path.get("date", "")
            latest_full_path = latest_path.get("full_path", "")
            logger.info(f"latest_date={latest_date},latest_full_path={latest_full_path}")
            ## 比对上一次的文件和当前导出生成的文件差异。存储到新文件2025-06-06_2025-06-05_差异记录.xlsx
            diff_file_path_list = self.compare_file_diff_list(latest_full_path, latest_date, self.down_current_path, current_date)
            logger.info(f"需要处理的差异文件数量：{len(diff_file_path_list)}")




        ###init，读取配置文件order_prefix_air_code.json
        data_json_list = json_file_with_lock(order_prefix_air_code_path, order_prefix_air_code_lock)
        ##将data_json_list 转换为字典
        order_prefix_map = {data["order_prefix"]: data for data in data_json_list}
        for diff_file_path in diff_file_path_list:
            if diff_file_path is not None:
                logger.info(f"开始处理文件: {diff_file_path}")
                result = loop.run_until_complete(self.process_excel_file(current_date, diff_file_path,order_prefix_map))
                logger.info(f"文件处理结果: {result}")

            self.write_and_show_log_info("增量分析Excel文件完成！！！！！！")






    async def process_excel_file(self,current_date, diff_file_path, order_prefix_map):
        try:
            batch_threads = 10
            semaphore = asyncio.Semaphore(batch_threads)  # 限制最大并发数为10

            ##将路径拆分为各部分
            normalized_path = os.path.normpath(diff_file_path)  # 标准化路径（统一分隔符）
            parts = normalized_path.split(os.sep)

            # 找到'output_file'的索引，然后获取前一个元素
            output_file_index = parts.index('output_file')
            platform_name = parts[output_file_index - 1]
            file_name = parts[-1]
            self.write_and_show_log_info(f"正在处理平台：{platform_name},文件名：{file_name}的数据！！")
            ##输出目录
            output_dir = os.path.dirname(diff_file_path)
            old_filename = os.path.basename(diff_file_path)
            # 拆分文件名部分
            parts = old_filename.split('_')
            # 添加 _diff 后缀
            new_filename = '_'.join(parts).replace('.xlsx', '_比对结果.xlsx')
            output_file = os.path.join(output_dir, new_filename)
            if os.path.exists(output_file):
                logger.info(f"文件：{output_file},已存在！！！不需要再去重新比对！！！")
                return output_file

            # 读取Excel文件
            df = pd.read_excel(diff_file_path)

            ##订单id列名
            order_id_line_name = ""
            ##乘机人列姓名
            passenger_line_name = ""
            ##金额列名称
            amount_line_name = ""
            ##押金百分比
            deposit_percentage = 5
            ##是否是退票订单
            is_refund_order = False
            ##解冻状态字段
            unfreeze_status_field_name = ""
            ##携程的风险订单存在备注列。需要获取里面的乘客人数
            remark_field_name = ""


            # 检查必要的列是否存在
            if platform_name == "fuwu_alipay":
                order_id_line_name = "订单id"
                amount_line_name = "冻结金额(元)"
                required_columns = [order_id_line_name, amount_line_name]
                ##阿里押金8%
                deposit_percentage = 8
            elif platform_name == "fuwu_qunar":
                order_id_line_name = "订单号"
                passenger_line_name = "乘机人姓名"
                amount_line_name = "押款金额"
                ##去哪儿押金5%
                deposit_percentage = 5
                required_columns = [order_id_line_name, passenger_line_name, amount_line_name]
            elif platform_name == "tongcheng":
                order_id_line_name = "商户订单号"
                amount_line_name = "金额（元）"
                required_columns = [order_id_line_name, amount_line_name]
                ##同程押金10%
                deposit_percentage = 10
                unfreeze_status_field_name = "解冻状态"
                # 移除前5行和最后2行
                df = pd.read_excel(diff_file_path, header=5)
                df = df.iloc[:-2].reset_index(drop=True)

            elif platform_name == "fuwu_tongcheng":
                order_id_line_name = "订单号"
                amount_line_name = "担保金额"
                ##同程押金10%
                deposit_percentage = 10
                required_columns = [order_id_line_name, amount_line_name]

            elif platform_name == "tools":
                order_id_line_name = "单据号"
                amount_line_name = "款项金额"

                if "_出票冻结_" in file_name:
                    deposit_percentage = 100
                    logger.error(f"携程，订单类型：出票冻结，不需要算冻结比例！！！file_name={file_name}")
                    return None
                elif "_退票冻结_" in file_name:
                    deposit_percentage = 100
                    logger.error(f"携程，订单类型：退票冻结，不需要算冻结比例！！！file_name={file_name}")
                    return None
                elif "_风控冻结_" in file_name:
                    order_id_line_name = "出票单号"
                    amount_line_name = "冻结款项金额"
                    remark_field_name = "金额备注"
                    if "_ctrip_" in file_name  or "_ctrip2_" in file_name:
                        deposit_percentage = 9
                    elif "_ctriplh_" in file_name:
                        deposit_percentage = 7
                    elif "_ctrip2HK_" in file_name or "_ctrip2HKlh_" in file_name or"_ctripHK_" in file_name or "_ctripHKlh_" in file_name:
                        deposit_percentage = 20
                    else:
                        logger.error(f"携程，未能匹配风控冻结类型，对应的账号押款百分比。file_name={file_name}")
                        return None
                else:
                    logger.error(f"携程，订单类型不需要算冻结比例！！！file_name={file_name}")
                    return None

                required_columns = [order_id_line_name, amount_line_name]


            elif platform_name == "yilvxing":
                order_id_line_name = "商户订单号"
                amount_line_name = "金额（元）"
                ##易旅行押金10%
                deposit_percentage = 10
                required_columns = [order_id_line_name, amount_line_name]
                unfreeze_status_field_name = "解冻状态"
                # 移除前5行和最后2行
                df = pd.read_excel(diff_file_path, header=5)
                df = df.iloc[:-2].reset_index(drop=True)
            else:
                logger.error(f"不支持的订单平台：{platform_name}")
                return None


            for col in required_columns:
                if col not in df.columns:
                    raise ValueError(f"Excel文件中缺少'{col}'列")

            # 创建结果DataFrame
            result_df = pd.DataFrame(columns=df.columns.tolist() + ['是否触发差异告警', '是否押全款', '支付价金额', f'支付金额*{deposit_percentage}%',
                                               f'支付金额*{deposit_percentage}%-押金',
                                               '平台回帖票号时间',
                                               '最晚乘机日', '触发原因', '订单航司集合', '开票航司code',
                                               "开票航司中文名"])

            total_rows = len(df)  # 先获取总行数

            logger.info(f"总共有：{total_rows}条记录需要进行处理!!!!")
            is_allblue_login = allblue_login()
            if not is_allblue_login:
                logger.error("【allblue登录失败】,本次风险单查询失败！！！！")
                return

            # 筛选出需要处理的数据
            # filtered_df = df[df['押款金额'].astype(float) > 50].copy()
            filtered_df = df.copy()
            # 将数据分成多个批次
            batch_size = len(filtered_df) // batch_threads + (1 if len(filtered_df) % batch_threads else 0)
            batches = [filtered_df[i:i + batch_size] for i in range(0, len(filtered_df), batch_size)]

            async def process_batch(batch_df):
                async with semaphore:
                    tasks = []
                    for _, row in batch_df.iterrows():
                        try:
                            order_number = row[order_id_line_name]
                            passenger_name = None
                            passenger_count = None

                            if passenger_line_name != "":
                                passenger_name = row[passenger_line_name]

                            if row[amount_line_name] is None:
                                deposit_amount = 0
                            else:
                                deposit_amount = int(row[amount_line_name])

                            if deposit_amount == 0:
                                logger.info(f"订单号:{order_number}。冻结金额为0，不处理")
                                continue

                            if unfreeze_status_field_name != "":
                                unfreeze_status = row[unfreeze_status_field_name]
                                if unfreeze_status == "完全解冻":
                                    logger.info(f"订单号:{order_number}。已经完全解冻，不需要去处理")
                                    continue

                            if order_number == "0" or order_number == 0:
                                logger.error(f"订单编号值为0。不去查询！！！")
                                continue

                            if remark_field_name != "":
                                remark_value = row[remark_field_name]
                                passenger_count = remark_value.split("，")[0].split("：")[1]
                                # logger.info(f"订单号:{order_number},乘客人数：{passenger_count}")

                            task = asyncio.create_task(call_third_party_api(order_number,passenger_count=passenger_count,passenger_name=passenger_name,file_name=file_name))
                            tasks.append((row, task))
                        except Exception as e:
                            logger.error(f"订单号: {order_number},处理异常。e={str(e)}")
                            continue


                    # 等待所有任务完成
                    for row, task in tasks:
                        try:
                            result_data = await task
                            # 将结果添加到结果DataFrame
                            result_row = row.to_dict()
                            order_number = row[order_id_line_name]
                            if passenger_line_name != "":
                                passenger_name = row[passenger_line_name]

                            payment_amount = int(result_data['payment_amount'])
                            reply_ticket_number_time = int(result_data['reply_ticket_number_time'])
                            latest_flight_date_str = result_data['latest_flight_date']
                            carriers_str = result_data["carriers"]
                            ##订单前缀集合
                            prefix_tkt_no_list = result_data["prefix_tkt_no_list"]
                            ##主单/子单号
                            # package_number = result_data['package_number']
                            passenger_count = result_data["passenger_count"]

                            deposit_amount = int(row[amount_line_name])

                            ##开票航司集合
                            issuing_air_set = set()
                            ##开票航司中文
                            cn_name_set = set()
                            ## 循环订单前缀去查询一样
                            for prefix_tkt_no in prefix_tkt_no_list:
                                air_code_json = order_prefix_map.get(prefix_tkt_no)
                                ##如果通过前缀匹配到了航司，则直接
                                if air_code_json is not None:
                                    air_code = air_code_json.get("air_code", "")
                                    cn_name = air_code_json.get("cn_name", "")
                                    issuing_air_set.add(air_code)
                                    cn_name_set.add(cn_name)
                                else:
                                    ##没有找到对应的航司编码，则去在线查询，写入到order_prefix_air_code.json文件
                                    if prefix_tkt_no is None and prefix_tkt_no != "":
                                        logger.errot(f"订单号：{order_number},乘机人：{passenger_name},订单前缀为空")
                                        continue
                                    else:
                                        carriers_info = get_carriers_info(prefix_tkt_no)
                                        if carriers_info is not None:
                                            logger.info(
                                                f"航司前缀：{prefix_tkt_no},在线查询成功:{carriers_info}，写入json文件中！！！！！！！")
                                            update_json_file_with_lock(order_prefix_air_code_path,
                                                                       order_prefix_air_code_lock,
                                                                       content_dict=carriers_info)
                                            order_prefix_map[prefix_tkt_no] = carriers_info

                            reply_ticket_time = datetime.fromtimestamp(reply_ticket_number_time)
                            reason = ""
                            payment_amount_deposit = payment_amount * deposit_percentage / 100
                            difference_amount = payment_amount_deposit - deposit_amount
                            ##差异金额在10元以上，则认为需要触发告警
                            is_alarm = False
                            is_pay_in_full = False
                            if payment_amount == deposit_amount:
                                is_pay_in_full = True
                            latest_flight_date = datetime.strptime(latest_flight_date_str, "%Y-%m-%d %H:%M")
                            if abs(difference_amount) > 10:
                                if passenger_count is None:
                                    is_alarm = True
                                    reason = "差异金额在10元以上，触发告警"
                                    logger.error(f"订单号:{order_number}，差异金额在10元以上，触发告警")
                                else:
                                    ##如果是携程的有乘客人数。需要获取成人，儿童，婴儿的价格
                                    payment_amount_adt = result_data['payment_amount_adt']
                                    payment_amount_chd = result_data['payment_amount_chd']
                                    payment_amount_inf = result_data['payment_amount_inf']
                                    passenger_count = int(result_data['passenger_count'])
                                    if payment_amount_adt != None:
                                        payment_amount = int(payment_amount_adt) * int(passenger_count)
                                        payment_amount_deposit = payment_amount * deposit_percentage / 100
                                        difference_amount = payment_amount_deposit - deposit_amount
                                        if abs(difference_amount) > 10:
                                            is_alarm = True
                                            reason = "差异金额在10元以上，触发告警"
                                            logger.error(
                                                f"订单号:{order_number},单个成人票价：{payment_amount_adt}，乘客人数：{passenger_count}，差异金额在10元以上，触发告警")
                                        else:
                                            is_alarm = False

                                    if is_alarm and payment_amount_chd != None:
                                        payment_amount = int(payment_amount_chd) * int(passenger_count)
                                        payment_amount_deposit = payment_amount * deposit_percentage / 100
                                        difference_amount = payment_amount_deposit - deposit_amount
                                        if abs(difference_amount) > 10:
                                            is_alarm = True
                                            reason = "差异金额在10元以上，触发告警"
                                            logger.error(
                                                f"订单号:{order_number},单个儿童票价：{payment_amount_chd}，乘客人数：{passenger_count}，差异金额在10元以上，触发告警")
                                        else:
                                            is_alarm = False

                                    if is_alarm and payment_amount_inf != None:
                                        payment_amount = int(payment_amount_inf) * int(passenger_count)
                                        payment_amount_deposit = payment_amount * deposit_percentage / 100
                                        difference_amount = payment_amount_deposit - deposit_amount
                                        if abs(difference_amount) > 10:
                                            is_alarm = True
                                            reason = "差异金额在10元以上，触发告警"
                                            logger.error(
                                                f"订单号:{order_number},单个婴儿票价：{payment_amount_inf}，乘客人数：{passenger_count}，差异金额在10元以上，触发告警")
                                        else:
                                            is_alarm = False


                                ##但是如果差异在10元以上，但是回帖票号时间与当前时间比在24小时以内的则不触发
                                if abs(reply_ticket_time - datetime.now()) < timedelta(hours=24):
                                    is_alarm = False
                                    reason = "差异金额在10元以上,但回帖时间在24小时内，不触发告警"


                            ##当前日期 -2天 > 最晚乘机日期
                            if datetime.now() - timedelta(days=2) > latest_flight_date:
                                reason = "订单最晚乘机日+2天大于当前日期，触发告警"
                                is_alarm = True

                            result_row.update({
                                '是否触发差异告警': is_alarm,
                                '是否押全款': is_pay_in_full,
                                '支付价金额': payment_amount,
                                f'支付金额*{deposit_percentage}%': payment_amount_deposit,
                                f'支付金额*{deposit_percentage}%-押金': difference_amount,
                                '平台回帖票号时间': reply_ticket_time,
                                '最晚乘机日': latest_flight_date,
                                '触发原因': reason,
                                '订单航司集合': carriers_str,
                                '开票航司code': str(issuing_air_set),
                                '开票航司中文名': str(cn_name_set)
                            })
                            result_df.loc[len(result_df)] = result_row

                        except Exception as e:
                            logger.error(f"处理订单 {row[order_id_line_name]} 时出错: {str(e)}")

            # 并发处理所有批次
            batch_tasks = [process_batch(batch) for batch in batches]
            await asyncio.gather(*batch_tasks)
            # 保存结果到新的Excel文件
            result_df.to_excel(output_file, index=False)
            logger.info(f"与allblue比对处理完成，结果已保存到: {output_file}")
            return output_file

        except Exception as e:
            logger.error(f"处理文件:{diff_file_path},出现异常: {str(e)}")






    def import_excel_file(self):
        logger.info("上传Excel文件")






    def get_latest_path(self):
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

        base_dir = DOWN_PLATFORM_FREEZE_EXCEL_PATH


        yesterday_path = os.path.join(base_dir, yesterday).replace("\\", "/")

        # 如果昨日文件存在，直接返回
        if os.path.exists(yesterday_path):
            return {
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
            logger.error(f"在 {base_dir} 下未找到任何有效的日期目录")
            return None

        # 按日期排序（从新到旧）
        date_dirs.sort(reverse=True)
        if len(date_dirs) > 1:
            latest_date = date_dirs[1]
        else:
            logger.error(f"在 {base_dir} 目录下只存在一个目录")
            return None

        latest_path = os.path.join(base_dir, latest_date).replace("\\", "/")
        return {
            "full_path": latest_path,
            "date": latest_date,
            "is_yesterday": False
        }


    def compare_file_diff_list(self, old_path, old_date, new_path, new_date):
        '''
        比对文件差异，并将文件存储在new_file_path的同级目录下
        :param new_date:
        :param old_date:
        :param old_path:
        :param new_path:
        :return:
        '''

        old_file_list = []
        new_file_list = []

        for platform_info in self.platform_list:
            try:
                platform_name = platform_info.get("name", "")
                platform_name_cn = platform_info.get("name_cn", "")
                logger.info(f"平台：【{platform_name_cn}】,查询数据库记录！！！！")
                accounts = get_accounts_by_platform(platform_name)
                self.write_and_show_log_info(f"平台：【{platform_name_cn}】,存在{len(accounts)}条记录。开始执行数据比对分析。上一次比对的日期：{old_date}，当前日期：{new_date}！！！")
                for account in accounts:
                    user_name = account.user_name
                    token = account.token
                    appendix_flag = account.appendix_flag

                    if platform_name == "fuwu_alipay" or platform_name == "tongcheng" or platform_name == "fuwu_tongcheng" or platform_name == "yilvxing":
                        old_file_path = f"{old_path}/{platform_name}/{old_date}_{platform_name}_{appendix_flag}_冻结明细.xlsx"
                        new_file_path = f"{new_path}/{platform_name}/{new_date}_{platform_name}_{appendix_flag}_冻结明细.xlsx"
                        old_file_list.append(old_file_path)
                        new_file_list.append(new_file_path)
                    elif platform_name == "fuwu_qunar":
                        domains = get_account_all_domain(user_name, token)
                        for domain in domains:
                            domain_name = domain.get("domain", "")
                            old_file_path = f"{old_path}/{platform_name}/{old_date}_{platform_name}_{appendix_flag}_{domain_name}_风险订单.xlsx"
                            new_file_path = f"{new_path}/{platform_name}/{new_date}_{platform_name}_{appendix_flag}_{domain_name}_风险订单.xlsx"
                            old_file_list.append(old_file_path)
                            new_file_list.append(new_file_path)
                    elif platform_name == "tools":
                        for type_info in self.xiecheng_type_list:
                            type_name_cn = type_info.get("type_name_cn", "")
                            old_file_path = f"{old_path}/{platform_name}/{old_date}_{platform_name}_{appendix_flag}_{type_name_cn}.xlsx"
                            new_file_path = f"{new_path}/{platform_name}/{new_date}_{platform_name}_{appendix_flag}_{type_name_cn}.xlsx"
                            old_file_list.append(old_file_path)
                            new_file_list.append(new_file_path)
            except Exception as e:
                logger.error(f"循环获取数据时出错: {str(e)}")


        diff_file_list = []

        for index in range(len(old_file_list)):
            try:
                old_file = old_file_list[index]
                new_file = new_file_list[index]
                # 假设我们要用'列A'和'列B'作为匹配键，比较'列C'的值是否一致
                key_columns = []
                compare_column = ""
                ##获取文件2目录的绝对路径
                dir_path = os.path.dirname(new_file) + "/output_file/"
                old_filename = os.path.basename(new_file)

                ##不存在则创建目录
                if not os.path.exists(dir_path):
                    os.makedirs(dir_path)

                # 拆分文件名部分
                parts = old_filename.split('_')
                # 在第一个日期后插入第二个日期 (2025-06-25)
                parts.insert(1, old_date)
                # 添加 _diff 后缀
                new_filename = '_'.join(parts).replace('.xlsx', '_diff.xlsx')
                out_file = os.path.join(dir_path, new_filename)
                if os.path.exists(out_file):
                    logger.info(f"比对后的结果差异文件已存在!!out_file={out_file}")
                    diff_file_list.append(out_file)
                    continue


                if new_file.find("fuwu_alipay") > 0:
                    # 读取两个Excel文件
                    df1 = pd.read_excel(old_file)
                    df2 = pd.read_excel(new_file)
                    key_columns = ['订单id']
                    compare_column = '冻结金额(元)'
                elif new_file.find("fuwu_qunar") > 0:
                    # 读取两个Excel文件
                    df1 = pd.read_excel(old_file)
                    df2 = pd.read_excel(new_file)
                    key_columns = ['订单号', '乘机人姓名']
                    compare_column = '押款金额'
                elif new_file.find("tongcheng_tongcheng") > 0:
                    # 读取两个Excel文件，忽略前5行，以第6行作为表头
                    df1 = pd.read_excel(old_file)
                    df2 = pd.read_excel(new_file)
                    key_columns = ['商户订单号']
                    compare_column = '金额（元）'
                elif new_file.find("fuwu_tongcheng") > 0:
                    df1 = pd.read_excel(old_file)
                    df2 = pd.read_excel(new_file)
                    key_columns = ['订单号']
                    compare_column = '担保金额'
                elif new_file.find("tools") > 0:
                    df1 = pd.read_excel(old_file)
                    df2 = pd.read_excel(new_file)
                    if new_file.find("出票冻结") > 0:
                        key_columns = ['单据号','票号', "起飞-到达"]
                        compare_column = '款项金额'
                        logger.info("携程出票不需要比对差异。不去计算押款百分比！！")
                        continue
                    elif new_file.find("风控冻结") > 0:
                        key_columns = ['出票单号']
                        compare_column = "冻结款项金额"
                    elif new_file.find("退票冻结") > 0:
                        key_columns = ['单据号']
                        compare_column = "款项金额"
                        logger.info("携程退票不需要比对差异。不去计算押款百分比！！")
                        continue
                elif new_file.find("yilvxing") > 0:
                    df1 = pd.read_excel(old_file)
                    df2 = pd.read_excel(new_file)
                    key_columns = ['商户订单号']
                    compare_column = '金额（元）'
                else:
                    logger.error(f"不支持的文件类型.new_file={new_file}")
                    continue

                # 合并两个DataFrame
                merged = df1.merge(df2, on=key_columns, how='outer',
                                   suffixes=('_file1', '_file2'),
                                   indicator=True)
                # 处理差异数据
                # 1. 仅file1存在的数据
                only_in_file1 = merged[merged['_merge'] == 'left_only'].copy()
                # 保留file1的数据
                for col in df1.columns:
                    if col in key_columns:
                        continue
                    if f'{col}_file1' in only_in_file1.columns:
                        only_in_file1[col] = only_in_file1[f'{col}_file1']
                only_in_file1['差异类型'] = '仅file1存在'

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
                common_rows['值是否一致'] = common_rows[f'{compare_column}_file1'] == common_rows[
                    f'{compare_column}_file2']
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

                logger.info(f"已比对文件差异成功！！！！，差异结果保存在 {out_file}")
                # 保存结果 - 确保至少一个可见工作表
                with pd.ExcelWriter(out_file, engine='openpyxl') as writer:
                    diff_data[output_cols].to_excel(writer, sheet_name='All Differences', index=False,
                                                    columns=output_cols)

                    # 确保至少一个可见工作表
                    if len(writer.sheets) == 0:  # 如果没有工作表被创建
                        pd.DataFrame().to_excel(writer, sheet_name='Empty Sheet')  # 创建一个空工作表
                diff_file_list.append(out_file)
            except Exception as e:
                logger.error(f"处理文件 {new_file} 时出错: {str(e)}")

        return diff_file_list




if __name__ == "__main__":
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    app = QtWidgets.QApplication(sys.argv)
    mainWindow = MainWindow()
    mainWindow.show()
    sys.exit(app.exec_())

