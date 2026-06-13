import json
import os
import random
import time

import pandas as pd
import re

from Crypto.Cipher import AES
from bs4 import BeautifulSoup
from Crypto.Util.Padding import pad
from apps.common.constants import DOWN_PLATFORM_ALL_ORDER_EXCEL_PATH
from apps.utils.loggings import web_app_log as logger
from apps.dao.yuetu_account_dao import updateTokenById
from curl_cffi import requests


class FuwuJintong:
    def __init__(self,token):
        self.session = requests.Session()
        self.session.impersonate = "chrome131"
        self.session.headers.update({
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Content-Type": "application/x-www-form-urlencoded",
            "Origin": "https://www.jintong.net",
            "Pragma": "no-cache",
            "Referer": "https://www.jintong.net/share/RegistrationPage/RefundTicketNew.aspx?state=Y&StartDate=2025-03-27&EndDate=2026-04-27",
            "Sec-Fetch-Dest": "iframe",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "same-origin",
            "Sec-Fetch-User": "?1",
            "Upgrade-Insecure-Requests": "1",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36",
            "sec-ch-ua": "\"Google Chrome\";v=\"147\", \"Not.A/Brand\";v=\"8\", \"Chromium\";v=\"147\"",
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": "\"Windows\"",
            "Priority": "u=0, i"
        })
        self.session.cookies.clear()
        self.session.cookies.update({k.strip(): v.strip() for k, v in [c.split('=') for c in token.split(';') if '=' in c]})
        self.ocr = None

    def _init_ocr(self):
        """初始化OCR引擎"""
        if self.ocr is None:
            try:
                import ddddocr
                self.ocr = ddddocr.DdddOcr(show_ad=False)

            except ImportError:
                raise Exception('请安装ddddocr: pip install ddddocr')

    def encrypt_password(self, password: str) -> str:
        """AES-CBC加密密码"""
        key = b'12345678900000001234567890000000'  # 32字节
        iv = b'1234567890000000'  # 16字节

        cipher = AES.new(key, AES.MODE_CBC, iv)
        padded_data = pad(password.encode('utf-8'), AES.block_size)
        encrypted = cipher.encrypt(padded_data)
        return encrypted.hex()


    def get_captcha(self) -> str:
        """
        获取验证码图片并解析
        循环获取直到识别成功

        返回: 算式答案
        """
        max_retries = 30
        answer = ""

        for i in range(max_retries):
            # 生成随机key
            keys = ''.join(random.choices('abcdefghijklmnopqrstuvwxyz0123456789', k=8))

            url = f'https://www.jintong.net/cgi/Valid_Code.ashx?keys={keys}'
            response = self.session.get(url)

            if response.status_code != 200:
                raise Exception('获取验证码失败')

            # 识别验证码
            captcha_text = self._recognize_captcha(response.content)

            if captcha_text:
                if len(captcha_text) == 4 and re.match(r'^(?=.*[A-Za-z])[A-Za-z0-9]+$', captcha_text):
                    logger.info(f'  OCR识别: {captcha_text} -> 答案: {captcha_text}')
                    answer = captcha_text
                    break

        return answer



    def _recognize_captcha(self, image_bytes: bytes) -> str:
        """识别验证码图片"""
        self._init_ocr()
        return self.ocr.classification(image_bytes)

    def login(self, username: str, password: str, captcha_code: str, account_id: int = None) -> str:
        """
        执行登录
        返回: 登录结果
        """
        session_cookie = ""
        # 加密密码
        encrypted_pwd = self.encrypt_password(password)

        # 登录接口
        timestamp = format(int(time.time() * 1000), '36')
        url = f'https://www.jintong.net/cgi/UserLogonHandler.ashx?method=UserLogin&from={timestamp}'

        data = {
            'LoginName': username,
            'Password': encrypted_pwd,
            'CheckCode': captcha_code,
            'SmsCode': ''
        }

        header = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Referer': 'https://www.jintong.net/login.aspx',
            'Origin': 'https://www.jintong.net'
        }



        response = self.session.post(url,headers=header, data=data)
        result = response.text.strip()

        # 登录成功后保存session cookie到数据库
        if result in ['1', '2']:
            session_cookie = self._get_session_id()
            if session_cookie and account_id:
                updateTokenById(account_id, session_cookie)
                logger.info(f"【今通登录】账号ID {account_id} 的 session cookie 已保存")
        else:
            logger.error(f"【今通登录】登录失败：{self._get_message(result)}")



        return session_cookie

    def _get_session_id(self) -> str:
        """获取 ASP.NET_SessionId cookie"""
        session_id = self.session.cookies.get('ASP.NET_SessionId')
        if session_id:
            return f"ASP.NET_SessionId={session_id}"
        return ""

    def _get_message(self, code: str) -> str:
        """获取错误消息"""
        messages = {
            '1': '登录成功',
            '2': '登录成功（需完善信息）',
            'NeedKickOtherUser': '需要踢掉其他设备',
            '验证码不正确': '验证码错误',
            '用户名或密码不正确': '用户名或密码错误',
        }
        return messages.get(code, f'未知状态: {code}')

    def login_with_retry(self, username: str, password: str, account_id: int = None) -> str:
        """
        带重试的登录（自动处理验证码识别失败）

        参数:
            username: 用户名
            password: 密码
            max_attempts: 最大重试次数
            manual_captcha: 手动输入的验证码（如果提供则跳过OCR识别）
            account_id: 账号ID，用于登录成功后保存session cookie到数据库

        返回: 登录结果
        """
        answer = ""
        self.session.cookies.clear()
        self.session.headers.clear()

        answer = self.get_captcha()
        token = ""
        if answer != "":
            token = self.login(username, password, answer, account_id)
        return token


    def _format_currency_display(self,amount):
        if amount in (None, ""):
            return ""

        try:
            amount_float = float(amount)
            if amount_float.is_integer():
                return f"￥{int(amount_float)}"
            amount_text = f"{amount_float:.2f}".rstrip("0").rstrip(".")
            return f"￥{amount_text}"
        except (TypeError, ValueError):
            return f"￥{amount}"

    def query_jintong_order_info(self,token, order_id):
        url = "https://www.jintong.net/Provider/displayorder.aspx"
        params = {
            "id": order_id,
            "rr": "0.4997410133602622"
        }


        response = self.session.get(url, params=params)
        status_code = response.status_code
        if status_code != 200:
            logger.error(f"【今通平台】状态码：{status_code}")
            return None, None
        logger.info(f"【今通平台】订单号：{order_id}，状态码：{status_code},查询机票费用总计！！！")
        soup = BeautifulSoup(response.text, "html.parser")

        # 提取订单状态
        state_span = soup.find('span', attrs={"id": "lblState"})
        jintong_order_status = None
        if state_span:
            state_text = state_span.get_text(strip=True)
            logger.info(f"【今通平台】订单号：{order_id}，订单状态：{state_text}")
            # 提取状态文本，例如：【申请退票】
            import re as re_module
            status_match = re_module.search(r'【(.+?)】', state_text)
            if status_match:
                jintong_order_status = status_match.group(1)
                logger.info(f"【今通平台】订单号：{order_id}，解析后的状态：{jintong_order_status}")
        else:
            logger.warning(f"【今通平台】订单号：{order_id}，未找到lblState元素")

        # 提取机票费用总计
        cost_span = soup.find('span', attrs={"id": "costaid", "class": "tdpnr"})
        if cost_span:
            cost_text = cost_span.get_text(strip=True)
            # 清理空白字符，提取数字
            import re as re_module
            match = re_module.search(r'[\d,]+\.?\d*', cost_text)
            if match:
                total_fee = float(match.group(0).replace(',', ''))
                logger.info(f"【今通平台】订单号：{order_id}，机票费用总计：{total_fee}")
                return {
                    "total_fee": total_fee,
                    "jintong_order_status": jintong_order_status
                }
            else:
                logger.warning(f"【今通平台】订单号：{order_id}，未能从文本中提取金额: {cost_text}")
                return {
                    "total_fee": None,
                    "jintong_order_status": jintong_order_status
                }
        else:
            logger.warning(f"【今通平台】订单号：{order_id}，未找到costaid元素")
            return {
                "total_fee": None,
                "jintong_order_status": jintong_order_status
            }

    def unlock_refund_order(self,token, order_id):
        url = "https://www.jintong.net/cgi/Lockstate.ashx"
        params = {
            "method": "unloking",
            "orderid": order_id,
            "ri": "NaN"
        }


        response = self.session.post(url, params=params)
        status_code = response.status_code
        response_text = response.text

        logger.info(f"【今通解锁订单】订单号：{order_id}，状态码：{status_code}")
        if status_code != 200:
            logger.error(f"【今通解锁订单】订单号：{order_id}，请求失败，状态码：{status_code}")

    def get_refund_info(self,platform_order_no):
        url = "https://www.jintong.net/cgi/Refund/RefundHandler.ashx"
        params = {
            "method": "GetReFundInfo"
        }
        data = {
            "OrderID": platform_order_no
        }


        response = self.session.post(url, params=params, data=data)
        status_code = response.status_code
        response_text = response.text

        logger.info(f"【今通退票详情】订单号：{platform_order_no},状态码：{status_code}")
        if status_code != 200:
            logger.error(f"【今通退票详情】订单号：{platform_order_no}，请求失败，状态码：{status_code}")
            return None

        try:
            response_json = response.json()
        except Exception:
            response_json = _parse_refund_info_response_text(response_text)

        parsed_fields = None
        if isinstance(response_json, dict):
            refund_result_list = response_json.get("result", []) or []
            parsed_fields = parse_refund_fee_fields(refund_result_list)

        return parsed_fields

    def commit_refund_order(self, bath_id, order_id, user_name, trade_amount, total_mount, refund_num,
                            settlement_price, refund_fee, service_fee, issue_fee, jintong_service_fee,
                            refund_total_amount, refund_amount_id, type_account_id, ticket_nos, all_total_amount,
                            missed_flight_fee, used_fare, used_tax, other_fee):
        """
        提交今通退票订单
        :param bath_id: 批次ID
        :param order_id: 订单号
        :param user_name: 用户名
        :param trade_amount: 交易金额（今通服务费）
        :param total_mount: 总金额
        :param refund_num: 退票人数
        :param settlement_price: 单张结算价格
        :param refund_fee: 退票费
        :param service_fee: 手续费
        :param issue_fee: 开票费
        :param jintong_service_fee: 今通服务费
        :param refund_total_amount: 退款总计金额
        :param refund_amount_id: 退款金额ID
        :param type_account_id: 类型账户ID
        :param ticket_nos: 票号
        :all_total_amount
        :return:
        """

        url = "https://www.jintong.net/cgi/Refund/RefundHandler.ashx"
        params = {
            "method": "EditAmount"
        }

        # 构造json_str数组
        # RefundAmount = 退票费 + 误机费 + 已使用票面 + 已使用税费 + 其他费用
        refund_amount = refund_fee
        json_data = [{
            "RefundNum": refund_num,
            "TicketPrice": settlement_price,
            "RefundAmount": refund_amount,
            "TypeAccountId": type_account_id,
            "MachineErrorAmount": missed_flight_fee,
            "UseAmount": used_fare,
            "UseTaxAmount": used_tax,
            "OtherAmount": other_fee,
            "TicketFee": issue_fee if issue_fee else 0,
            "RefundFormalitiesAmount": service_fee if service_fee else 0,
            "Currency": 0,
            "ID": str(refund_amount_id)
        }]

        # 将字典列表转换为JSON字符串，去掉空格
        json_str = json.dumps(json_data, ensure_ascii=False, separators=(',', ':'))
        logger.info(f"【今通提交退票】构造的json_str: {json_str}。ticket_nos={ticket_nos}")

        # Totalmount 格式化为两位小数
        total_mount_formatted = f"{total_mount:.2f}" if total_mount else "0.00"

        data = {
            "json": json_str,
            "BathID": bath_id,
            "AgencyAdult": "0",
            "AgencyChd": "0",
            "AgencyBaby": "0",
            "TradeAmount": trade_amount,
            "Totalmount": total_mount_formatted,
            "CurrencyCode": "CNY",
            "ExchangeRate": "1"
        }

        logger.info(f"【今通提交退票】1、提交数据：\n{data}")
        response = self.session.post(url, params=params, data=data)
        logger.info(f"【今通提交退票-EditAmount】响应: {response.text}")
        logger.info(f"【今通提交退票-EditAmount】状态码: {response.status_code}")

        # 第二步：ProviderRefundRecord
        url = "https://www.jintong.net/cgi/ProviderHandler.ashx"
        params = {
            "method": "ProviderRefundRecord"
        }
        data = {
            "OrderID": order_id,
            "TicketNos": ticket_nos
        }

        logger.info(f"【今通提交退票】2、提交数据：\n{data}")
        response = self.session.post(url, params=params, data=data)
        logger.info(f"【今通提交退票-ProviderRefundRecord】响应: {response.text}")
        logger.info(f"【今通提交退票-ProviderRefundRecord】状态码: {response.status_code}")

        # 第三步：RefundToPlatForm
        url = "https://www.jintong.net/cgi/Refund/RefundHandler.ashx"
        params = {
            "method": "RefundToPlatForm",
            "max": "mojptc96"
        }

        data = {
            "id": order_id,
            "userName": user_name,
            "receivablesAmount": all_total_amount,
            "bathno": bath_id
        }

        logger.info(f"【今通提交退票】3、提交数据：\n{data}")

        response = self.session.post(url, params=params, data=data)
        logger.info(f"【今通提交退票-RefundToPlatForm】响应: {response.text}")
        logger.info(f"【今通提交退票-RefundToPlatForm】状态码: {response.status_code}")

    def get_refund_ticket(self,start_date, end_date, current, viewstate, state='Y'):
        """
        state=Y表示的是 退票未审的订单
        https://www.jintong.net/default.aspx
        今通查询退票未审核的订单
        """

        url = "https://www.jintong.net/share/RegistrationPage/RefundTicketNew.aspx"
        params = {
            "state": state,
            "StartDate": start_date,
            "EndDate": end_date
        }

        data = {
            "__EVENTTARGET": "pager",
            "__EVENTARGUMENT": current,
            "__VIEWSTATE": viewstate,
            "txtStarttime": start_date,
            "txtEndtime": end_date,
            "ddlRefundstate": "Y",
            "orderid": "",
            "pnrcode": "",
            "txtTicketNo": "",
            "pager_input": "1"
        }


        response = self.session.post(url, params=params, data=data)

        status_code = response.status_code
        if status_code != 200:
            logger.error(f"【今通平台下载】状态码：{status_code}")
            return None
        soup = BeautifulSoup(response.text, "html.parser")

        # 解析 __VIEWSTATE
        viewstate_input = soup.find('input', attrs={"name": "__VIEWSTATE", "id": "__VIEWSTATE"})
        viewstate_value = None
        if viewstate_input:
            viewstate_value = viewstate_input.get('value', '')
            logger.info(f"【今通平台下载】解析到 __VIEWSTATE，长度：{len(viewstate_value)}")
        else:
            logger.warning("【今通平台下载】未找到 __VIEWSTATE 字段")

        # 找到 html中table的标签，并且属性class包含 table的。 具体文件查看2.html
        table = soup.find('table', attrs={"class": "table"})

        if not table:
            logger.error(f"【今通平台下载】未找到表格数据")
            return None

        # 解析表头字段
        thead = table.find('thead')
        tbody = table.find('tbody')

        # 获取表头字段名称
        headers = []
        if thead:

            header_ths = thead.find_all('th')
            for th in header_ths:
                # 跳过display:none的列
                if th.get('style') and 'display:none' in th.get('style', ''):
                    continue
                headers.append(th.get_text(strip=True))
        else:
            # 如果没有thead，从tbody的第一行tr获取
            first_row = tbody.find('tr') if tbody else None
            if first_row:
                header_ths = first_row.find_all('th')
                for th in header_ths:
                    if th.get('style') and 'display:none' in th.get('style', ''):
                        continue
                    headers.append(th.get_text(strip=True))

        logger.info(f"【今通平台下载】表格字段：{headers}")

        # 获取总记录数和总页数
        total_records = 0
        total_pages = 0
        current_page = 0

        pager_div = soup.find('div', id='pager')
        if pager_div:
            pager_info_div = pager_div.find('div', align='left')
            if pager_info_div:
                pager_text = pager_info_div.get_text(strip=True)
                logger.info(f"【今通平台下载】分页信息：{pager_text}")

                # 匹配 "记录总数：307条  页次：1/31"
                match_total = re.search(r'记录总数：(\d+)条', pager_text)
                match_page = re.search(r'页次：(\d+)/(\d+)', pager_text)

                if match_total:
                    total_records = int(match_total.group(1))
                if match_page:
                    current_page = int(match_page.group(1))
                    total_pages = int(match_page.group(2))

                logger.info(f"【今通平台下载】总记录数：{total_records}，当前页：{current_page}，总页数：{total_pages}")

        # 解析当页数据列表
        data_list = []
        if tbody:
            # 跳过第一行（表头行），获取所有数据行
            all_rows = tbody.find_all('tr')[1:]

            for row in all_rows:
                tds = row.find_all('td')
                if len(tds) < 12:
                    continue

                # 提取订单编号（第一个td中的a标签文本）
                order_id_td = tds[0]
                order_link = order_id_td.find('a')
                order_id = order_link.get_text(strip=True) if order_link else \
                order_id_td.get_text(strip=True).split('\n')[
                    0]

                # 提取“暂不能退”标识
                is_non_refund = False
                temp_span = order_id_td.find('span')
                if temp_span:
                    temp_text = temp_span.get_text(strip=True)
                    if '【暂】' in temp_text or '暂' in temp_text:
                        is_non_refund = True

                # 提取PNR（第4个td，索引为3）
                pnr = tds[3].get_text(strip=True)

                # 提取行程（第5个td，索引为4）
                route = tds[4].get_text(strip=True)

                # 提取航班日期（第6个td，索引为5）
                flight_date = tds[5].get_text(strip=True)

                # 提取总金额（第7个td，索引为6）
                total_amount_td = tds[6]
                total_amount = total_amount_td.get_text(strip=True)
                # 清理货币符号，只保留数字和小数点
                if total_amount:
                    match = re.search(r'[\d,]+\.?\d*', total_amount)
                    if match:
                        total_amount = match.group(0)

                # 提取冻结金额（第8个td，索引为7）
                frozen_amount_td = tds[7]
                frozen_amount_span = frozen_amount_td.find('span')
                if frozen_amount_span:
                    frozen_amount = frozen_amount_span.get_text(strip=True)
                else:
                    frozen_amount = frozen_amount_td.get_text(strip=True)
                # 清理货币符号，只保留数字和小数点
                if frozen_amount:
                    match = re.search(r'[\d,]+\.?\d*', frozen_amount)
                    if match:
                        frozen_amount = match.group(0)

                # 提取退废票原因（第9个td，索引为8）
                refund_reason_td = tds[8]
                refund_reason_span = refund_reason_td.find('span')
                refund_reason = refund_reason_span.get('alt', '') if refund_reason_span and refund_reason_span.get(
                    'alt') else refund_reason_td.get_text(strip=True)

                # 提取支付时间（第10个td，索引为9）
                pay_time = tds[9].get_text(strip=True)

                # 提取申请时间（第11个td，索引为10）
                apply_time = tds[10].get_text(strip=True)

                # 提取订单状态（第12个td，索引为11）
                order_status_td = tds[11]
                # 获取主要的状态文本（通常是第一个span或a标签的文本）
                status_link = order_status_td.find('a')
                if status_link:
                    order_status = status_link.get_text(strip=True)
                else:
                    # 如果没有链接，尝试获取第一个span的文本
                    status_span = order_status_td.find('span')
                    order_status = status_span.get_text(strip=True) if status_span else order_status_td.get_text(
                        strip=True)

                order_data = {
                    "订单编号": order_id,
                    "暂不能退": is_non_refund,
                    "PNR": pnr,
                    "行程": route,
                    "航班日期": flight_date,
                    "总金额": total_amount,
                    "冻结金额": frozen_amount,
                    "退废票原因": refund_reason,
                    "支付时间": pay_time,
                    "申请时间": apply_time,
                    "订单状态": order_status
                }

                data_list.append(order_data)

            # logger.info(f"【今通平台下载】当页解析到 {len(data_list)} 条数据")

        # 返回解析结果
        result = {
            "headers": headers,
            "total_records": total_records,
            "total_pages": total_pages,
            "current_page": current_page,
            "data_list": data_list,
            "view_state": viewstate_value
        }

        return result




def parse_refund_fee_fields(refund_result_list):
    if len(refund_result_list) == 0:
        error_msg = f"【今通退票详情】查询的今通数据为空。请联系管理员！！"
        logger.error(error_msg)
        raise Exception(error_msg)

    logger.info(f"【今通退票详情】查询的今通订单的历史处理条数：{len(refund_result_list)}")

    for refund_info_data in refund_result_list:
        refund_type = refund_info_data.get("RefundType", None)
        reason = refund_info_data.get("RefundType", None)
        if refund_type is None and reason is None:
            error_msg = f"【今通退票详情】查询的今通数据类型为空。请联系管理员！！"
            logger.error(error_msg)
            raise Exception(error_msg)

        if refund_type != 1 and reason != 1:
            logger.warning(f"【今通退票详情】查询不是退票类型。,继续处理下一条历史记录！！refund_type={refund_type}，reason={reason}")
            continue

        refund_type_account_list = refund_info_data.get("RefundTypeAccount", []) or []
        if not refund_type_account_list:
            error_msg = f"【今通退票详情】查询的今通数据类型为空。请联系管理员！！"
            logger.error(error_msg)
            raise Exception(error_msg)

        if len(refund_type_account_list) > 1:
            error_msg = f"【今通退票详情】查询的今通数据类型为空。请联系管理员！！"
            logger.error(error_msg)
            raise Exception(error_msg)

        refund_type_account = refund_type_account_list[0] or {}

        passengers = refund_info_data.get("Passengers", [])
        logger.info(f"【今通退票详情】乘客信息数量：{len(passengers)}")
        passengers_types = []
        for passenger in passengers:
            passenger_type_display = passenger.get("PassengerTypeDisplay", "")
            passengers_types.append(passenger_type_display)

        logger.info(f"【今通退票详情】乘客类型：{passengers_types}")

        # 检查乘客类型是否一致
        if passengers_types and len(set(passengers_types)) > 1:
            error_msg = f"【今通退票详情】乘客类型不一致，存在多种类型：{passengers_types}。需要人工处理！！"
            logger.error(error_msg)
            raise Exception(error_msg)

        refund_amount_list = refund_type_account.get("RefundAmount", []) or []
        if len(refund_amount_list) > 1:
            error_msg = f"【今通退票详情】查询的今通数据，返回的价格类型大于1个。则表示不止一种乘客类型退票！！"
            logger.error(error_msg)
            raise Exception(error_msg)


        refund_amount = refund_amount_list[0]
        settlement_price = refund_amount.get("TicketPrice")
        issue_fee = refund_amount.get("TicketFee")
        service_fee = refund_amount.get("RefundFormalitiesAmount")
        jintong_service_fee = refund_type_account.get("TradeAmount")
        refund_passenger_count = refund_amount.get("RefundNum")
        refund_amount_id = refund_amount.get("ID")
        type_account_id = refund_amount.get("TypeAccountId")
        bath_id = refund_info_data.get("ID", "")
        # 循环获取所有乘客的票号，以逗号分隔
        ticket_nos_list = [passenger.get("TicketNo", "") for passenger in passengers if passenger.get("TicketNo")]
        ticket_nos = ",".join(ticket_nos_list)

        return {
            "settlement_price": settlement_price,
            "issue_fee": issue_fee,
            "service_fee": service_fee,
            "jintong_service_fee": jintong_service_fee,
            "refund_passenger_count": refund_passenger_count,
            "refund_amount_id": refund_amount_id,
            "type_account_id": type_account_id,
            "bath_id": bath_id,
            "ticket_nos": ticket_nos,
        }


def _parse_refund_info_response_text(response_text):
    if not response_text:
        return None

    try:
        return json.loads(response_text)
    except Exception:
        pass

    result_match = re.search(r"result\s*:\s*(\[\s*\{.*\}\s*\])\s*\}", response_text, re.S)
    if not result_match:
        return None

    result_json_text = result_match.group(1)
    try:
        result_list = json.loads(result_json_text)
    except Exception:
        return None

    info_match = re.search(r"info\s*:\s*'([^']*)'", response_text)
    info_text = info_match.group(1) if info_match else ""
    return {
        "info": info_text,
        "result": result_list
    }






def readAllRowsData(type_, all_rows):
    # 初始化结果列表
    results = []
    if type_ == 1:
        for row in all_rows:
            tds = row.find_all('td')
            order = {
                "订单编号": tds[0].get_text(strip=True).split('\n')[0],
                "乘机人": tds[1].get_text(strip=True).replace('1.', '').replace('2.', ',').strip(),
                "PNR": tds[2].get_text(strip=True),
                "行程": tds[3].get_text(strip=True),
                "航班日期": tds[4].get_text(strip=True),
                "总金额": tds[5].get_text(strip=True),
                "返点": tds[6].get_text(strip=True),
                "已支付": tds[7].get_text(strip=True),
                "订单状态": tds[8].get_text(strip=True)
            }
            results.append(order)
    elif type_ == 2:
        for row in all_rows:
            tds = row.find_all('td')
            # 每10个td是一组完整订单信息（根据你的HTML结构）
            order = {
                "订单编号": tds[0].get_text(strip=True).split('\n')[0],
                "乘机人": tds[1].get_text(strip=True).replace('1.', '').replace('2.', ',').strip(),
                "PNR": tds[3].get_text(strip=True),
                "行程": tds[4].get_text(strip=True),
                "航班日期": tds[5].get_text(strip=True),
                "总金额": tds[6].get_text(strip=True),
                "冻结金额": tds[7].get_text(strip=True),
                "退废票原因": tds[8].get_text(strip=True),
                "支付时间": tds[9].get_text(strip=True),
                "申请时间": tds[10].get_text(strip=True),
                "订单状态": tds[11].get_text(strip=True)
            }
            results.append(order)

    # 打印结果
    return results


def down_order_type_excel(platform: str, type_json, down_date: str, user_name: str, appendix_flag: str, token: str,
                          proxies=None):
    '''
    易旅行
    :param platform
    :param type_json
    :param token:
    :param down_date:
    :return:
    '''
    ##output_file输出文件
    output_path = f"{DOWN_PLATFORM_ALL_ORDER_EXCEL_PATH}/{down_date}/{platform}"
    if not os.path.exists(output_path):
        os.makedirs(output_path)

    type_name_cn = type_json.get("type_name_cn", "")
    if type_name_cn == "":
        logger.error(f"【今通平台下载】用户名：{user_name},类型不正确!!!类型：{type_json}")
        return None

    output_file = f"{output_path}/{down_date}_{platform}_{appendix_flag}_{type_name_cn}.xlsx"

    if os.path.exists(output_file):
        logger.info(f"Excel文件:{output_file} 已存在，跳过下载！")
        return output_file

    type_ = type_json.get("type_", 0)

    url = ""
    body_str = ""

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "referer": "https://www.jintong.net/Web.Change/TrocUserOrderList.aspx?r=0.3155770866699764&u=YUETU654321",
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
        "cookie": token
    }

    ### 出票列表
    if type_ == 1:
        url = f"https://www.jintong.net/share/RegistrationPage/Drawer_Display.aspx?station=E&time={down_date}^{down_date}"
        body_str = f"__EVENTTARGET=&__EVENTARGUMENT=&__LASTFOCUS=&__VIEWSTATE=%2FwEPDwULLTE5MDcyNzY1NjAPZBYCAgEPZBYEAgYPZBYCAgEPZBYCAgEPEGRkFCsBAGQCBw8QZGQWAWZkZCMrGo4VASGeEcDbG1cmqMIXWm8HzN2qjnEyjU9Sg0QV&__VIEWSTATEGENERATOR=969D1DB0&div_idh=div_idE&Start=0&pagesize=0&Hiddenfield1=&txtStarttime={down_date}&txtEndtime={down_date}&Orderstate=E&txtorder=&txtpnr=&txtnumber=&RadioButtonList1=0&btnSearch=%E6%9F%A5%E8%AF%A2"
    ## 退票列表
    elif type_ == 2:
        url = f"https://www.jintong.net/share/RegistrationPage/RefundTicketNew.aspx?state=Y&r=0.4043597711051804&u=YUETU654321"
        body_str = f"__EVENTTARGET=&__EVENTARGUMENT=&__VIEWSTATE=%2FwEPDwUKMjA2MTU2ODY3Mw9kFgICAw9kFgQCCQ8WAh4LXyFJdGVtQ291bnQCBhYMZg9kFhxmDxUBATFkAgEPFgIeBFRleHQFcDxhIGhyZWY9ImphdmFzY3JpcHQ6bG9rc2VsZignMjUwNTE1NjY2ODInLCcnKSI%2BMjUwNTE1NjY2ODI8L2E%2BPGJyIC8%2BPHNwYW4gc3R5bGU9J2NvbG9yOnJlZDsnPue0p%2BaApemAgOelqDwvc3Bhbj5kAgIPFgIfAQVCMS5MVS9NRUlYVUFOIE1TPGJyLz48c3BhbiBzdHlsZT0nY29sb3I6Z3JlZW4nPlvlt7LpgIBdPC9zcGFuPjxici8%2BZAIDDxYCHwEFBTwvYnI%2BZAIEDxUBDUhTOUIzTS9GNFlGSklkAgUPFgIfAQUw6aaW5bCUKOS7geW3nSkoSUNOKS3lpKfov54oRExDKTxici8%2BKENaNjc2KTxici8%2BZAIGDxYCHwEFDzIwMjUtMDctMDY8YnIvPmQCBw8WAh8BBQjvv6U1NDkuMGQCCA8WAh8BBWc8c3BhbiBjbGFzcz0ic3Bhbi1lcnJvciBzcGFuLWZhaWwiIGF0ci1tZXNzYWdlPSLor7vlj5bplJnor6865rKh5pyJ5p%2Bl6K%2Bi5Yiw5Ya757uT5oiQ5Yqf6K6w5b2VIj48L3NwYW4%2BZAIJDw8WAh8BBRXmjInlrqLop4Toh6rmhL%2FpgIDnpagWAh4DYWx0BRXmjInlrqLop4Toh6rmhL%2FpgIDnpahkAgoPFgIfAQUQMjAyNS0wNS0xNSAxMzo0NmQCCw8WAh8BBRAyMDI1LTA3LTA2IDIyOjUyZAINDxYCHwEFwQM8c3BhbiBzdHlsZT0nY29sb3I6IzAwODAwMDtmb250LXdlaWdodDpib2xkOyc%2BPGEgaHJlZj0iamF2YXNjcmlwdDpsb2tzZWxmKCcyNTA1MTU2NjY4MicsJycpIj7pgIDmrL7lrozmiJA8L2E%2BPC9zcGFuPjxiciAvPjxzcGFuIGlkPSIyNTA1MTU2NjY4MlNQIiBzdHlsZT0nY29sb3I6Z3JlZW47Zm9udC13ZWlnaHQ6bm9ybWFsOycgPuaCpumAlOmAgOaUuee7hC3plIE8L3NwYW4%2BPGEgaWQ9IjI1MDUxNTY2NjgyTE9LIiBzdHlsZT0nY29sb3I6Ymx1ZTtmb250LXdlaWdodDpub3JtYWw7ZGlzcGxheTpibG9jazsnICBocmVmPSIgamF2YXNjcmlwdDpsb2tzU2hvdygnL1Byb3ZpZGVyL2Rpc3BsYXlvcmRlci5hc3B4P2lkPTI1MDUxNTY2NjgyJm5hbWU95oKm6YCU6YCA5pS557uEJykgIiA%2B6ZSB5Y2V5p%2Bl55yLPC9hPjxzcGFuIHN0eWxlPSdjb2xvcjpSZWQ7Jz5HbG9yeWZhcmU8L3NwYW4%2BLeWHumQCDg8PFgIeD0NvbW1hbmRBcmd1bWVudAUyMjUwNTE1NjY2ODIgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICBkZAIBD2QWHGYPFQEBMWQCAQ8WAh8BBXA8YSBocmVmPSJqYXZhc2NyaXB0Omxva3NlbGYoJzI1MDYxOTU0NDcwJywnJykiPjI1MDYxOTU0NDcwPC9hPjxiciAvPjxzcGFuIHN0eWxlPSdjb2xvcjpyZWQ7Jz7ntKfmgKXpgIDnpag8L3NwYW4%2BZAICDxYCHwEFVTEuTElVL0hBSUFOIE1SPGJyLz4yLk1BL1NBSVlFREkgTVI8YnIvPjxzcGFuIHN0eWxlPSdjb2xvcjpncmVlbic%2BW%2BW3sumAgF08L3NwYW4%2BPGJyLz5kAgMPFgIfAQUKPC9icj48L2JyPmQCBA8VAQ1GVVhPNk8vRjZOUEM5ZAIFDxYCHwEFW%2BS4iua1tyjmtabkuJwpKFBWRykt5byA572XKENBSSk8YnIvPihNUzk1Mik8YnIvPuW8gOe9lyhDQUkpLemYv%2BWFi%2BaLiShBQ0MpPGJyLz4oTVM4ODEpPGJyLz5kAgYPFgIfAQUeMjAyNS0wNy0wNjxici8%2BMjAyNS0wNy0wNzxici8%2BZAIHDxYCHwEFCe%2B%2FpTM3NDkuMGQCCA8WAh8BBWE8c3BhbiBjbGFzcz0ic3Bhbi1lcnJvciBzcGFuLWZhaWwiIGF0ci1tZXNzYWdlPSLor7vlj5bplJnor6865rKh5pyJ6ZyA6KaB5p%2Bl6K%2Bi55qE5pWw5o2uIj48L3NwYW4%2BZAIJDw8WAh8BBRXmjInlrqLop4Toh6rmhL%2FpgIDnpagWAh8CBRXmjInlrqLop4Toh6rmhL%2FpgIDnpahkAgoPFgIfAQUQMjAyNS0wNi0xOSAxNDoyMWQCCw8WAh8BBRAyMDI1LTA3LTA2IDE1OjQ2ZAINDxYCHwEFwQM8c3BhbiBzdHlsZT0nY29sb3I6IzAwODAwMDtmb250LXdlaWdodDpib2xkOyc%2BPGEgaHJlZj0iamF2YXNjcmlwdDpsb2tzZWxmKCcyNTA2MTk1NDQ3MCcsJycpIj7pgIDmrL7lrozmiJA8L2E%2BPC9zcGFuPjxiciAvPjxzcGFuIGlkPSIyNTA2MTk1NDQ3MFNQIiBzdHlsZT0nY29sb3I6Z3JlZW47Zm9udC13ZWlnaHQ6bm9ybWFsOycgPuaCpumAlOmAgOaUuee7hC3plIE8L3NwYW4%2BPGEgaWQ9IjI1MDYxOTU0NDcwTE9LIiBzdHlsZT0nY29sb3I6Ymx1ZTtmb250LXdlaWdodDpub3JtYWw7ZGlzcGxheTpibG9jazsnICBocmVmPSIgamF2YXNjcmlwdDpsb2tzU2hvdygnL1Byb3ZpZGVyL2Rpc3BsYXlvcmRlci5hc3B4P2lkPTI1MDYxOTU0NDcwJm5hbWU95oKm6YCU6YCA5pS557uEJykgIiA%2B6ZSB5Y2V5p%2Bl55yLPC9hPjxzcGFuIHN0eWxlPSdjb2xvcjpSZWQ7Jz5HbG9yeWZhcmU8L3NwYW4%2BLeWHumQCDg8PFgIfAwUyMjUwNjE5NTQ0NzAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICBkZAICD2QWHGYPFQEBMWQCAQ8WAh8BBXA8YSBocmVmPSJqYXZhc2NyaXB0Omxva3NlbGYoJzI1MDYxNjQyMDgxJywnJykiPjI1MDYxNjQyMDgxPC9hPjxiciAvPjxzcGFuIHN0eWxlPSdjb2xvcjpyZWQ7Jz7ntKfmgKXpgIDnpag8L3NwYW4%2BZAICDxYCHwEFPzEuTEkvQ0hFTiBNUjxici8%2BPHNwYW4gc3R5bGU9J2NvbG9yOmdyZWVuJz5b5bey6YCAXTwvc3Bhbj48YnIvPmQCAw8WAh8BBQU8L2JyPmQCBA8VAQ1IWUxHQ0svRkIzRDRKZAIFDxYCHwEFMOWMl%2BS6rCjpppbpg70pKFBFSykt5pu86LC3KEJLSyk8YnIvPihURzYxNSk8YnIvPmQCBg8WAh8BBQ8yMDI1LTA3LTA2PGJyLz5kAgcPFgIfAQUJ77%2BlMTQyOC4wZAIIDxYCHwEFYTxzcGFuIGNsYXNzPSJzcGFuLWVycm9yIHNwYW4tZmFpbCIgYXRyLW1lc3NhZ2U9Iuivu%2BWPlumUmeivrzrmsqHmnInpnIDopoHmn6Xor6LnmoTmlbDmja4iPjwvc3Bhbj5kAgkPDxYCHwEFFeaMieWuouinhOiHquaEv%2BmAgOelqBYCHwIFFeaMieWuouinhOiHquaEv%2BmAgOelqGQCCg8WAh8BBRAyMDI1LTA2LTE2IDE1OjMxZAILDxYCHwEFEDIwMjUtMDctMDYgMTU6MzNkAg0PFgIfAQXBAzxzcGFuIHN0eWxlPSdjb2xvcjojMDA4MDAwO2ZvbnQtd2VpZ2h0OmJvbGQ7Jz48YSBocmVmPSJqYXZhc2NyaXB0Omxva3NlbGYoJzI1MDYxNjQyMDgxJywnJykiPumAgOasvuWujOaIkDwvYT48L3NwYW4%2BPGJyIC8%2BPHNwYW4gaWQ9IjI1MDYxNjQyMDgxU1AiIHN0eWxlPSdjb2xvcjpncmVlbjtmb250LXdlaWdodDpub3JtYWw7JyA%2B5oKm6YCU6YCA5pS557uELemUgTwvc3Bhbj48YSBpZD0iMjUwNjE2NDIwODFMT0siIHN0eWxlPSdjb2xvcjpibHVlO2ZvbnQtd2VpZ2h0Om5vcm1hbDtkaXNwbGF5OmJsb2NrOycgIGhyZWY9IiBqYXZhc2NyaXB0Omxva3NTaG93KCcvUHJvdmlkZXIvZGlzcGxheW9yZGVyLmFzcHg%2FaWQ9MjUwNjE2NDIwODEmbmFtZT3mgqbpgJTpgIDmlLnnu4QnKSAiID7plIHljZXmn6XnnIs8L2E%2BPHNwYW4gc3R5bGU9J2NvbG9yOlJlZDsnPkdsb3J5ZmFyZTwvc3Bhbj4t5Ye6ZAIODw8WAh8DBTIyNTA2MTY0MjA4MSAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgIGRkAgMPZBYcZg8VAQEwZAIBDxYCHwEFPjxhIGhyZWY9ImphdmFzY3JpcHQ6bG9rc2VsZignMjUwNjA1ODQ1MzQnLCcnKSI%2BMjUwNjA1ODQ1MzQ8L2E%2BZAICDxYCHwEFWjEuTUVORy9TSU1JTiBNUzxici8%2BPHNwYW4gc3R5bGU9J2NvbG9yOnJlZCc%2BW%2BmAgCzlt7LlrqFdPC9zcGFuPjxici8%2BMi5XQU5HL1lVQU5NRUkgTVM8YnIvPmQCAw8WAh8BBQo8L2JyPjwvYnI%2BZAIEDxUBDUtFMDM5Ri9GMU9CWU5kAgUPFgIfAQUo5piG5piOKEtNRykt5pu86LC3KEJLSyk8YnIvPihURzYxMyk8YnIvPmQCBg8WAh8BBQ8yMDI1LTA2LTEzPGJyLz5kAgcPFgIfAQUI77%2BlODIzLjBkAggPFgIfAQVCPHNwYW4gY2xhc3M9InNwYW4tc3VjY2VzcyIgYXRyLW1lc3NhZ2U9IlNVQ0NFU1M6Ij7vv6U4MTkuNzE8L3NwYW4%2BZAIJDw8WAh8BBRXmjInlrqLop4Toh6rmhL%2FpgIDnpagWAh8CBRXmjInlrqLop4Toh6rmhL%2FpgIDnpahkAgoPFgIfAQUQMjAyNS0wNi0wNSAxMzozM2QCCw8WAh8BBRAyMDI1LTA3LTA2IDE5OjExZAINDxYCHwEFwQM8c3BhbiBzdHlsZT0nY29sb3I6IzAwODAwMDtmb250LXdlaWdodDpib2xkOyc%2BPGEgaHJlZj0iamF2YXNjcmlwdDpsb2tzZWxmKCcyNTA2MDU4NDUzNCcsJycpIj7nlLPor7fpgIDnpag8L2E%2BPC9zcGFuPjxiciAvPjxzcGFuIGlkPSIyNTA2MDU4NDUzNFNQIiBzdHlsZT0nY29sb3I6Z3JlZW47Zm9udC13ZWlnaHQ6bm9ybWFsOycgPuaCpumAlOmAgOaUuee7hC3plIE8L3NwYW4%2BPGEgaWQ9IjI1MDYwNTg0NTM0TE9LIiBzdHlsZT0nY29sb3I6Ymx1ZTtmb250LXdlaWdodDpub3JtYWw7ZGlzcGxheTpibG9jazsnICBocmVmPSIgamF2YXNjcmlwdDpsb2tzU2hvdygnL1Byb3ZpZGVyL2Rpc3BsYXlvcmRlci5hc3B4P2lkPTI1MDYwNTg0NTM0Jm5hbWU95oKm6YCU6YCA5pS557uEJykgIiA%2B6ZSB5Y2V5p%2Bl55yLPC9hPjxzcGFuIHN0eWxlPSdjb2xvcjpSZWQ7Jz5HbG9yeWZhcmU8L3NwYW4%2BLeWHumQCDg8PFgIfAwUyMjUwNjA1ODQ1MzQgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICBkZAIED2QWHGYPFQEBMGQCAQ8WAh8BBT48YSBocmVmPSJqYXZhc2NyaXB0Omxva3NlbGYoJzI1MDcwMzg0NTQ4JywnJykiPjI1MDcwMzg0NTQ4PC9hPmQCAg8WAh8BBUYxLldBTkcvQ0hVTllBTiBNUzxici8%2BPHNwYW4gc3R5bGU9J2NvbG9yOnJlZCc%2BW%2BmAgCzmnKrlrqFdPC9zcGFuPjxici8%2BZAIDDxYCHwEFBTwvYnI%2BZAIEDxUBDUpaQkUzSi9GWFJIUzVkAgUPFgIfAQUz6aaW5bCUKOS7geW3nSkoSUNOKS3lk4jlsJTmu6goSFJCKTxici8%2BKENaNjg0KTxici8%2BZAIGDxYCHwEFDzIwMjUtMDctMjY8YnIvPmQCBw8WAh8BBQnvv6UyMTkyLjBkAggPFgIfAQVDPHNwYW4gY2xhc3M9InNwYW4tc3VjY2VzcyIgYXRyLW1lc3NhZ2U9IlNVQ0NFU1M6Ij7vv6UyMTgzLjIzPC9zcGFuPmQCCQ8PFgIfAQUV5oyJ5a6i6KeE6Ieq5oS%2F6YCA56WoFgIfAgUV5oyJ5a6i6KeE6Ieq5oS%2F6YCA56WoZAIKDxYCHwEFEDIwMjUtMDctMDMgMTE6NDlkAgsPFgIfAQUQMjAyNS0wNy0wNiAxMzo0MWQCDQ8WAh8BBcEDPHNwYW4gc3R5bGU9J2NvbG9yOiMwMDgwMDA7Zm9udC13ZWlnaHQ6Ym9sZDsnPjxhIGhyZWY9ImphdmFzY3JpcHQ6bG9rc2VsZignMjUwNzAzODQ1NDgnLCcnKSI%2B55Sz6K%2B36YCA56WoPC9hPjwvc3Bhbj48YnIgLz48c3BhbiBpZD0iMjUwNzAzODQ1NDhTUCIgc3R5bGU9J2NvbG9yOmdyZWVuO2ZvbnQtd2VpZ2h0Om5vcm1hbDsnID7mgqbpgJTpgIDmlLnnu4Qt6ZSBPC9zcGFuPjxhIGlkPSIyNTA3MDM4NDU0OExPSyIgc3R5bGU9J2NvbG9yOmJsdWU7Zm9udC13ZWlnaHQ6bm9ybWFsO2Rpc3BsYXk6YmxvY2s7JyAgaHJlZj0iIGphdmFzY3JpcHQ6bG9rc1Nob3coJy9Qcm92aWRlci9kaXNwbGF5b3JkZXIuYXNweD9pZD0yNTA3MDM4NDU0OCZuYW1lPeaCpumAlOmAgOaUuee7hCcpICIgPumUgeWNleafpeecizwvYT48c3BhbiBzdHlsZT0nY29sb3I6UmVkOyc%2BR2xvcnlmYXJlPC9zcGFuPi3lh7pkAg4PDxYCHwMFMjI1MDcwMzg0NTQ4ICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgZGQCBQ9kFhxmDxUBATBkAgEPFgIfAQU%2BPGEgaHJlZj0iamF2YXNjcmlwdDpsb2tzZWxmKCcyNTA3MDMwODQyOCcsJycpIj4yNTA3MDMwODQyODwvYT5kAgIPFgIfAQU9MS5TSFUvREk8YnIvPjxzcGFuIHN0eWxlPSdjb2xvcjpyZWQnPlvpgIAs5pyq5a6hXTwvc3Bhbj48YnIvPmQCAw8WAh8BBQU8L2JyPmQCBA8VAQ1KR1E5SFgvRlpTQVQ3ZAIFDxYCHwEFU%2Bi0nemygeeJuShCRVkpLeWkmuWTiChET0gpPGJyLz4oUVI0MjcpPGJyLz7lpJrlk4goRE9IKS3lub%2Flt54oQ0FOKTxici8%2BKENaMzM0KTxici8%2BZAIGDxYCHwEFHjIwMjUtMDctMzE8YnIvPjIwMjUtMDgtMDE8YnIvPmQCBw8WAh8BBQnvv6UzNTMxLjBkAggPFgIfAQVDPHNwYW4gY2xhc3M9InNwYW4tc3VjY2VzcyIgYXRyLW1lc3NhZ2U9IlNVQ0NFU1M6Ij7vv6UzNTE2Ljg4PC9zcGFuPmQCCQ8PFgIfAQUV5oyJ5a6i6KeE6Ieq5oS%2F6YCA56WoFgIfAgUV5oyJ5a6i6KeE6Ieq5oS%2F6YCA56WoZAIKDxYCHwEFEDIwMjUtMDctMDMgMjE6MzJkAgsPFgIfAQUQMjAyNS0wNy0wNiAxMzowN2QCDQ8WAh8BBcEDPHNwYW4gc3R5bGU9J2NvbG9yOiMwMDgwMDA7Zm9udC13ZWlnaHQ6Ym9sZDsnPjxhIGhyZWY9ImphdmFzY3JpcHQ6bG9rc2VsZignMjUwNzAzMDg0MjgnLCcnKSI%2B55Sz6K%2B36YCA56WoPC9hPjwvc3Bhbj48YnIgLz48c3BhbiBpZD0iMjUwNzAzMDg0MjhTUCIgc3R5bGU9J2NvbG9yOmdyZWVuO2ZvbnQtd2VpZ2h0Om5vcm1hbDsnID7mgqbpgJTpgIDmlLnnu4Qt6ZSBPC9zcGFuPjxhIGlkPSIyNTA3MDMwODQyOExPSyIgc3R5bGU9J2NvbG9yOmJsdWU7Zm9udC13ZWlnaHQ6bm9ybWFsO2Rpc3BsYXk6YmxvY2s7JyAgaHJlZj0iIGphdmFzY3JpcHQ6bG9rc1Nob3coJy9Qcm92aWRlci9kaXNwbGF5b3JkZXIuYXNweD9pZD0yNTA3MDMwODQyOCZuYW1lPeaCpumAlOmAgOaUuee7hCcpICIgPumUgeWNleafpeecizwvYT48c3BhbiBzdHlsZT0nY29sb3I6UmVkOyc%2BR2xvcnlmYXJlPC9zcGFuPi3lh7pkAg4PDxYCHwMFMjI1MDcwMzA4NDI4ICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgZGQCCg8PFgYeDkN1c3RvbUluZm9UZXh0BSHorrDlvZXmgLvmlbDvvJo25p2hICDpobXmrKHvvJoxLzEeEEN1cnJlbnRQYWdlSW5kZXgCAR4LUmVjb3JkY291bnQCBmRkZBtDRMfn7BxKOY%2BbTp7JNboLrLXTf5ajJGBTFJmqeu0u&__VIEWSTATEGENERATOR=032E3F29&txtStarttime={down_date}&txtEndtime={down_date}&ddlRefundstate=ALL&orderid=&pnrcode=&txtTicketNo=&btnSearch=%E6%9F%A5%E8%AF%A2"
    ## 改签列表
    elif type_ == 3:
        url = "https://www.jintong.net/Web.Change/TrocUserOrderList.aspx?r=0.3155770866699764&u=YUETU654321"
        body_str = f"inpPage=1&inpTotal=8&inpUser=1&isExport=1&inpState=-1&btnSelect=%E5%85%A8%E9%83%A8%E7%8A%B6%E6%80%81&inpOrder=&inpParOrder=&inpfDate={down_date}&inptDate={down_date}&hfActionType=1&btnExprot="
    else:
        logger.error(f"【今通平台下载】类型：{type_name_cn}用户名：{user_name}，类型不正确!!!类型：{type_}")
        return None

    response = requests.post(url, headers=headers, proxies=proxies, data=body_str, verify=False, stream=True)
    status_code = response.status_code
    if status_code != 200:
        logger.error(
            f"【今通平台下载】类型：{type_name_cn}，用户名：{user_name}，状态码不正确。status_codee={status_code}！！！！")
        return None

    ##出票或者退票
    if type_ == 1:
        all_results = []
        html = response.text
        soup = BeautifulSoup(html, 'html.parser')
        ##获取到总条数。然后去循环每一页的记录
        # 找到 id="pagelist" 的 td（注意：HTML 中有重复 id，这里取第一个）
        td = soup.find('td', id='pagelist')
        if td:
            text = td.get_text(strip=True)
            logger.info(text)
            match = re.search(r'共(\d+)条记录', text)  # 正则匹配数字
            if match:
                total_records = int(match.group(1))
                logger.info(f"【今通平台下载】类型：{type_name_cn}，用户名：{user_name}，开始下载第1页！！！！")
                all_rows = soup.find('tbody').find_all('tr')[1:]
                results = readAllRowsData(type_, all_rows)
                all_results = all_results + results
                for page in range(2, int(total_records / 15) + 2):
                    start = (page - 1) * 15
                    url = f"https://www.jintong.net/share/RegistrationPage/Drawer_Display.aspx?station=E&time={down_date}^{down_date}&start={start}"
                    logger.info(f"【今通平台下载】类型：{type_name_cn}，用户名：{user_name}，开始下载第{page}页！！！！")
                    response = requests.get(url, headers=headers, proxies=proxies, verify=False, stream=True)
                    html = response.text
                    soup = BeautifulSoup(html, 'html.parser')
                    all_rows = soup.find('tbody').find_all('tr')[1:]
                    results = readAllRowsData(type_, all_rows)
                    all_results = all_results + results

        df = pd.DataFrame(all_results,
                          columns=["订单编号", "乘机人", "PNR", "行程", "航班日期", "总金额", "返点", "已支付",
                                   "订单状态"])
        df.to_excel(output_file, index=False)
    elif type_ == 2:
        all_results = []
        html = response.text
        soup = BeautifulSoup(html, 'html.parser')
        ##获取到总条数。然后去循环每一页的记录
        # 找到 id="pagelist" 的 td（注意：HTML 中有重复 id，这里取第一个）
        page_div = soup.find('div', id='pager').find('div')
        if page_div:
            text = page_div.get_text(strip=True)
            logger.info(text)
            match = re.search(r'记录总数：(\d+)条', text)  # 正则匹配数字
            if match:
                total_records = int(match.group(1))
                logger.info(f"【今通平台下载】类型：{type_name_cn}，用户名：{user_name}，开始下载第1页！！！！")
                all_rows = soup.find('tbody').find_all('tr')[1:]
                results = readAllRowsData(type_, all_rows)
                all_results = all_results + results
                for page in range(2, int(total_records / 15) + 2):
                    start = (page - 1) * 15
                    url = f"https://www.jintong.net/share/RegistrationPage/Drawer_Display.aspx?station=E&time={down_date}^{down_date}&start={start}"
                    logger.info(f"【今通平台下载】类型：{type_name_cn}，用户名：{user_name}，开始下载第{page}页！！！！")
                    response = requests.get(url, headers=headers, proxies=proxies, verify=False, stream=True)
                    html = response.text
                    soup = BeautifulSoup(html, 'html.parser')
                    all_rows = soup.find('tbody').find_all('tr')[1:]
                    results = readAllRowsData(type_, all_rows)
                    all_results = all_results + results

        df = pd.DataFrame(all_results,
                          columns=["订单编号", "乘机人", "PNR", "行程", "航班日期", "总金额", "冻结金额", "退废票原因",
                                   "支付时间", "申请时间", "订单状态"])
        df.to_excel(output_file, index=False)


    else:
        # 验证Content-Type
        content_type = response.headers.get('Content-Type', '')
        if 'application/ms-excel' not in content_type:
            logger.warning(f"非预期的Content-Type: {content_type}")
            with open(output_file, 'wb') as f:
                f.write(b'')
        else:
            # 保存文件
            with open(output_file, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
            logger.info(f"Excel文件:{output_file} 下载成功！")
    return output_file