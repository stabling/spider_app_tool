import base64
import calendar
import math
import random
import threading
import time
import uuid
import sys
import os
import io
import html
from datetime import datetime
from functools import wraps
from urllib.parse import quote

import cv2
import numpy as np

# 初始化 Sabre token，检查 Redis 中是否存在有效的 token
from apps.gds.S.saber import send_gds_s_cmd, get_1S_token_from_redis
from apps.gds.G.travelport import send_web_terminal_cryptic, get_1G_token_from_redis
import apps.gds.G.travelport as travelport_module
from apps.platform.third.feichangzhun_script import search_flight_info
from pro_software_main.check_account_online import check_hf_login_status
from pro_software_main.platform.manual_task_auto_main import manual_task_auto
from pro_software_main.platform.yilvxing.down_withdraw_log_main import WithDrawLogMain as YlxMain
from pro_software_main.platform.xiecheng.down_withdraw_log_main import WithDrawLogMain as XcMain
from pro_software_main.platform.qunar.down_withdraw_log_main import WithDrawLogMain as QunarMain
from pro_software_main.platform.eight_thousand_yi.down_withdraw_log_main import WithDrawLogMain as EhousandMain
from pro_software_main.platform.jintong.down_withdraw_log_main import WithDrawLogMain as JtMain
from pro_software_main.platform.tongcheng.down_withdraw_log_main import WithDrawLogMain as TcMain
from pro_software_main.platform.alipay.down_withdraw_log_main import WithDrawLogMain as ALMain

# 添加proto_data目录到Python搜索路径
sys.path.append(os.path.join(os.path.dirname(__file__), 'proto_data'))

import requests
import urllib3
from flask import Flask, jsonify, request, send_file
import json
import tornado.web
import tornado.websocket
import tornado.ioloop
import tornado.httpserver
from tornado.web import Application as TornadoApplication

from apps.cloudflare import cloud_flare_utils, flaresolverr_service
from apps.dao.yuetu_account_dao import get_accounts_by_platform, get_accounts_by_condition, get_account_by_id
from apps.ddddocr.services import OCRService
from apps.platform.third.huifei_api import huifei_login_api
from apps.platform.third.fuwu_jintong_script import FuwuJintong
from apps.platform.third.qunar_script import get_account_all_domain, handle_proof_request, \
    handle_confirm_penalty_request, unlock_order
from apps.platform.third.tongcheng_script import TongchengDp
from apps.platform.third.yilvxing_script import YilvxingDp, YilvxingXy
from apps.reese84.reese84_script import Reese84
from apps.utils.loggings import web_app_log as logger, quality_order_log as quality_logger
from apps.yzm.shumei.shumei_protocol_185 import get_captcha_result
from apps.utils.redis_util import RedisClient
from apps.utils.email_utils import GetEmailMes
from apps.cloudflare.dtos import V1RequestBase
from apps.entity.refund_order import GdsAutoRefundEntity, JintongRefundConfirmRequest, GdsAutoPriceEntity
from pro_software_main.platform.xiecheng.auto_login_all_account_supplier_main import toLoginAllAccount
from apps.platform.third.allblue_script import allblue_login, allblue_query_refund_order, get_allblue_token_from_redis, \
    update_refund_order_ticket_status, grpc_query_refund_order
from apps.gds.gds_service import auto_gds_refund, gds_auto_refund_service, gds_auto_price_service, \
    gds_get_new_ticket_service
from apps.gds.gds_spider_service import gds_create_session_service, GdsSessionEntity, GdsCommandEntity, \
    gds_session_send_command_service

# 创建Flask应用实例
app = Flask(__name__)

ocr_service = OCRService()


# WebSocket连接管理器
class ConnectionManager:
    def __init__(self):
        self.connections = {}
        self.amadeus_handlers = {}
        self.office_ids = {}

    def add_connection(self, client_id, connection):
        self.connections[client_id] = connection

    def remove_connection(self, client_id):
        if client_id in self.connections:
            del self.connections[client_id]
        if client_id in self.amadeus_handlers:
            del self.amadeus_handlers[client_id]
        if client_id in self.office_ids:
            del self.office_ids[client_id]

    def get_connection(self, client_id):
        return self.connections.get(client_id)

    def set_amadeus_handler(self, client_id, handler):
        self.amadeus_handlers[client_id] = handler

    def get_amadeus_handler(self, client_id):
        return self.amadeus_handlers.get(client_id)

    def set_office_id(self, client_id, office_id):
        self.office_ids[client_id] = office_id

    def get_office_id(self, client_id):
        return self.office_ids.get(client_id)


connection_manager = ConnectionManager()


# Tornado WebSocket处理器
class WebSocketHandler(tornado.websocket.WebSocketHandler):
    def check_origin(self, origin):
        return True  # 允许所有来源的连接

    def open(self):
        self.client_id = str(uuid.uuid4())
        connection_manager.add_connection(self.client_id, self)
        logger.info(f'WebSocket客户端连接: {self.client_id}')

        # 发送欢迎提示
        self.write_message({'status': 'success', 'message': '欢迎连接到WebSocket服务！'})

        # # 初始化AmadeusHandler
        try:
            from apps.gds.A.amadeus import AmadeusHandler
            amd = AmadeusHandler(
                "HUANG.ZHICHAO",
                "Hzc@123123456",
                "BJSCC21L1",
                "JFRXEULYIF4S25TYJNLWILL2MNYECMLI"
            )
            connection_manager.set_amadeus_handler(self.client_id, amd)
            logger.info('AmadeusHandler初始化成功')
            # 发送切换工作空间提示
            # self.write_message({'status': 'info', 'message': '请执行switch 办公室ID来切换工作空间'})
        except Exception as e:
            logger.error(f'AmadeusHandler初始化失败: {str(e)}')
            self.write_message({'status': 'error', 'message': f'Amadeus初始化失败: {str(e)}'})

    def on_message(self, message):
        try:
            logger.info(f'收到 WebSocket 消息：{message}')

            # 尝试解析 JSON 消息
            try:
                data = json.loads(message)
                # 处理 JSON 格式的命令
                if isinstance(data, dict) and 'cmd' in data:
                    cmd = data['cmd']
                    gds_type = data.get('gds_type')  # 新增：获取 gds_type 字段

                    # 如果存在 gds_type 字段，根据类型发送对应指令
                    if gds_type:
                        if "1A" == gds_type:
                            logger.info(f'收到 GDS 类型：{gds_type}，将发送到对应的 GDS 系统')

                            if cmd.startswith('switch '):
                                try:
                                    office_id = cmd.split(' ', 1)[1].strip()
                                    if not office_id:
                                        self.write_message({'status': 'error', 'message': '请提供办公室 ID'})
                                        return

                                    # 执行切换办公室操作
                                    amd = connection_manager.get_amadeus_handler(self.client_id)
                                    if amd:
                                        # 设置 AmadeusHandler 的执行办公室 ID
                                        amd.executeOfficeId = office_id
                                        # 保存办公室ID
                                        connection_manager.set_office_id(self.client_id, office_id)
                                        logger.info(f'切换到办公室 ID: {office_id}')
                                        self.write_message(
                                            {'status': 'success', 'message': f'已切换到办公室 ID: {office_id}'})
                                    else:
                                        logger.error('AmadeusHandler 未初始化')
                                        self.write_message({'status': 'error', 'message': 'AmadeusHandler 未初始化'})
                                except Exception as e:
                                    logger.error(f'切换办公室失败：{str(e)}')
                                    self.write_message({'status': 'error', 'message': f'切换办公室失败：{str(e)}'})
                            else:
                                # 执行普通命令
                                amd = connection_manager.get_amadeus_handler(self.client_id)
                                office_id = connection_manager.get_office_id(self.client_id)
                                if amd and office_id:
                                    try:
                                        result = amd.inputCommand(office_id, cmd)
                                        logger.info(f'执行命令成功: {cmd}, 结果: {result}')

                                        # 处理output字段，将多行文本转换为数组
                                        if isinstance(result, dict) and 'result' in result and isinstance(
                                                result['result'],
                                                dict) and 'output' in \
                                                result['result']:
                                            output = result['result']['output']
                                            if isinstance(output, str):
                                                # 将多行文本按换行符分割成数组
                                                result['result']['output'] = output.strip().split('\n')

                                        # 添加type字段，用于前端区分消息类型
                                        self.write_message({
                                            'type': 'command_output',
                                            'status': 'success',
                                            'message': '命令执行成功',
                                            'data': result
                                        })
                                    except Exception as e:
                                        logger.error(f'执行命令失败：{str(e)}')
                                        self.write_message({'status': 'error', 'message': f'执行命令失败：{str(e)}'})
                                elif not office_id:
                                    self.write_message(
                                        {'status': 'error', 'message': '请先执行switch 办公室ID来切换工作空间'})
                                else:
                                    self.write_message({'status': 'error', 'message': 'AmadeusHandler 未初始化'})


                        elif "1S" == gds_type:
                            logger.info(f'收到 GDS 类型：{gds_type}，将发送到对应的 GDS 系统')
                            # 尝试从 Redis 获取 token
                            token_json = get_1S_token_from_redis()
                            if not token_json:
                                logger.error("【发送指令】Redis 中未找到有效的 1S token，请先登录")
                                self.write_message(
                                    {'status': 'error', 'message': f'执行 GDS 命令失败：未找到有效的 1S token'})
                            else:
                                # 尝试从 Redis 获取 token
                                token_json = get_1S_token_from_redis()
                                logger.info(f"【GDS 执行指令】1、执行指令：{cmd}")
                                ret_cmd_data = send_gds_s_cmd(token_json, cmd)
                                logger.warning(f"【GDS 执行指令】1、执行指令返回结果：\n{ret_cmd_data}")
                                # 添加type字段，用于前端区分消息类型
                                self.write_message({
                                    'type': 'command_output',
                                    'status': 'success',
                                    'message': '命令执行成功',
                                    'data': ret_cmd_data
                                })

                        elif "1G" == gds_type:
                            logger.info(f'收到 GDS 类型：{gds_type}，将发送到对应的 GDS 系统')
                            # 从 Redis 获取 token（包含 headers 和 cookies）
                            token_data = get_1G_token_from_redis()

                            if not token_data:
                                logger.error("【发送指令】Redis 中未找到有效的 1G token，请先登录")
                                self.write_message(
                                    {'status': 'error', 'message': f'执行 GDS 命令失败：未找到有效的 1G token'})
                            else:
                                travelport_module.TRAVELPORT_HEADERS = token_data.get("headers", {})
                                travelport_module.TRAVELPORT_COOKIES = token_data.get("cookies", {})
                                logger.info(f"【GDS 执行指令】1、执行指令：{cmd}")
                                ret_cmd_json = send_web_terminal_cryptic(cmd)
                                ret_cmd_data = ret_cmd_json.get("payload", "")
                                logger.warning(f"【GDS 执行指令】1、执行指令返回结果：\n{ret_cmd_data}")
                                # 添加type字段，用于前端区分消息类型
                                self.write_message({
                                    'type': 'command_output',
                                    'status': 'success',
                                    'message': '命令执行成功',
                                    'data': ret_cmd_data
                                })

                        else:
                            self.write_message({'status': 'error', 'message': '不支持的类型！！'})
                        return  # 直接返回，不再执行后续普通命令逻辑

                else:
                    # 回显消息给客户端
                    self.write_message({'status': 'info', 'message': f'收到消息：{data}'})
            except json.JSONDecodeError:
                # 处理字符串格式的命令
                if message.startswith('switch '):
                    try:
                        office_id = message.split(' ', 1)[1].strip()
                        if not office_id:
                            self.write_message({'status': 'error', 'message': '请提供办公室 ID'})
                            return

                        # 执行切换办公室操作
                        amd = connection_manager.get_amadeus_handler(self.client_id)
                        if amd:
                            # 设置 AmadeusHandler 的执行办公室 ID
                            amd.executeOfficeId = office_id
                            logger.info(f'切换到办公室 ID: {office_id}')
                            self.write_message({'status': 'success', 'message': f'已切换到办公室 ID: {office_id}'})
                        else:
                            logger.error('AmadeusHandler 未初始化')
                            self.write_message({'status': 'error', 'message': 'AmadeusHandler 未初始化'})
                    except Exception as e:
                        logger.error(f'切换办公室失败：{str(e)}')
                        self.write_message({'status': 'error', 'message': f'切换办公室失败：{str(e)}'})
                else:
                    # 回显消息给客户端
                    self.write_message({'status': 'info', 'message': f'收到消息：{message}'})
        except Exception as e:
            logger.error(f'处理 WebSocket 消息失败：{str(e)}')
            self.write_message({'status': 'error', 'message': f'处理消息失败：{str(e)}'})

    def on_close(self):
        logger.info(f'WebSocket客户端断开连接: {self.client_id}')
        connection_manager.remove_connection(self.client_id)


# 线程安全的全局变量管理
class ThreadSafeGlobalVars:
    def __init__(self):
        self._lock = threading.RLock()
        self._woniu_lock = threading.RLock()
        self._qunar_domain_token = []
        self._woniu_token = ""
        self._last_update_time = 0
        self._last_update_time_woniu = 0
        self._redis_cli = RedisClient.instance()
        self._cache_duration = 3600  # 缓存1小时

    def get_qunar_domain_token(self):
        with self._lock:
            current_time = time.time()
            # 如果缓存过期或为空，重新加载
            if current_time - self._last_update_time > self._cache_duration or len(self._qunar_domain_token) == 0:
                self._load_qunar_tokens()
            return self._qunar_domain_token.copy()

    def set_woniu_order_no(self, order_no):
        with self._woniu_lock:
            self._redis_cli.set('woniu_order_no', order_no)

    def get_woniu_order_no(self):
        with self._woniu_lock:
            return self._redis_cli.get('woniu_order_no')

    def get_woniu_token(self):
        with self._woniu_lock:
            current_time = time.time()
            # 如果缓存过期或为空，重新加载
            if current_time - self._last_update_time_woniu > self._cache_duration or self._woniu_token == "":
                self._load_woniu_token()
            return self._woniu_token

    def _load_woniu_token(self):
        """线程安全地加载蜗牛token数据"""
        try:
            query_condition = {"type": "12", "platform": "woniu"}
            accounts = get_accounts_by_condition(query_condition)
            if len(accounts) > 0:
                account = accounts[0]
                self._woniu_token = account.token
                self._last_update_time_woniu = time.time()
                logger.info(f"成功加载蜗牛Token的配置")


        except Exception as e:
            logger.error(f"加载蜗牛token失败: {str(e)}")

    def _load_qunar_tokens(self):
        """线程安全地加载去哪儿token数据"""
        try:
            accounts = get_accounts_by_platform("fuwu_qunar")
            logger.info(f"平台：qunar, 存在{len(accounts)}条记录。")

            new_tokens = []
            for account in accounts:
                user_name = account.user_name
                token = account.token
                domains = get_account_all_domain(user_name, token)
                for domain in domains:
                    domain_name = domain.get("domain", "")
                    logger.info(f"平台：qunar, 账号：{user_name}, 存在域名：{domain_name}")
                    new_tokens.append({"domain": domain_name, "token": token})

            self._qunar_domain_token = new_tokens
            self._last_update_time = time.time()
            logger.info(f"成功加载{len(new_tokens)}个去哪儿token配置")
        except Exception as e:
            logger.error(f"加载去哪儿token失败: {str(e)}")
            # 如果加载失败，保持原有数据不变


# 全局变量实例
global_vars = ThreadSafeGlobalVars()

# 支持平台配置
support_platform = [{"platform": "qunar", "name": "去哪儿", "db_name": "fuwu_qunar"}]
support_platform_map = {item.get("platform", ""): item.get("db_name", "") for item in support_platform}


def remove_lines_and_noise(image_bytes):
    """去除干扰线和噪点"""
    # 读取图片
    nparr = np.frombuffer(image_bytes, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

    # 转为灰度
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # 方法1: 形态学操作去除细线
    kernel = np.ones((2, 2), np.uint8)
    # 开运算去除小噪点
    opening = cv2.morphologyEx(gray, cv2.MORPH_OPEN, kernel)

    # 方法2: 使用霍夫变换检测并去除直线
    edges = cv2.Canny(opening, 50, 150, apertureSize=3)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=50,
                            minLineLength=30, maxLineGap=10)

    if lines is not None:
        # 将检测到的直线涂白（去除）
        mask = np.ones_like(gray) * 255
        for line in lines:
            x1, y1, x2, y2 = line[0]
            cv2.line(mask, (x1, y1), (x2, y2), 0, 2)
        result = cv2.bitwise_and(opening, mask)
    else:
        result = opening

    # 二值化
    _, binary = cv2.threshold(result, 127, 255, cv2.THRESH_BINARY_INV)

    # 转回bytes
    _, buffer = cv2.imencode('.png', binary)
    return buffer.tobytes()


##ocr接口
@app.route("/ocr", methods=["POST"])
def ocr_endpoint():
    try:
        # 从请求中获取文件和表单数据
        file = request.files.get('file')
        image = request.form.get('image')
        probability = request.form.get('probability', 'false').lower() == 'true'
        charsets = request.form.get('charsets')
        png_fix = request.form.get('png_fix', 'false').lower() == 'true'

        if file is None and image is None:
            return jsonify({"code": 400, "message": "Either file or image must be provided"})

        # 获取图像字节数据
        image_bytes = decode_image(file or image)
        # 去除干扰线
        # image_bytes = remove_lines_and_noise(image_bytes)

        result = ocr_service.ocr_classification(image_bytes, probability, charsets, png_fix)
        logger.info(f"获取图片验证码：{result}")
        return jsonify({"code": 200, "message": "Success", "data": result})
    except Exception as e:
        logger.error("获取图形验证码失败。e={}", str(e))
        return jsonify({"code": 500, "message": str(e)})


# 请求限流装饰器
def rate_limit(max_requests=100, window=60):
    """简单的请求限流装饰器"""
    requests_count = {}
    lock = threading.Lock()

    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            current_time = time.time()
            client_ip = request.remote_addr

            with lock:
                if client_ip not in requests_count:
                    requests_count[client_ip] = []

                # 清理过期的请求记录
                requests_count[client_ip] = [req_time for req_time in requests_count[client_ip]
                                             if current_time - req_time < window]

                if len(requests_count[client_ip]) >= max_requests:
                    return jsonify({'code': 429, 'message': '请求过于频繁，请稍后再试'}), 429

                requests_count[client_ip].append(current_time)

            return f(*args, **kwargs)

        return decorated_function

    return decorator


@app.route('/spider/qa/order/handle', methods=['POST'])
@rate_limit(max_requests=50, window=60)
def handle_qa_order():
    """处理质检订单请求"""
    try:
        # 从POST请求中获取JSON数据
        data = request.get_json()
        if not data:
            quality_logger.error(f"【质检单处理】请求数据格式错误！！！")
            return jsonify({'code': 400, 'message': '请求数据格式错误'}), 200

        # 提取参数
        platform = data.get('platform')
        req_domain = data.get('domain')
        external_ref_id = data.get('externalRefId', "")
        request_type = data.get('requestType', "")
        attach_urls = data.get('attachUrls', [])
        attach_names = data.get('attachNames', [])
        comment = data.get('comment', '')
        ota_order_number = data.get('otaOrderNumber', "")

        quality_logger.info(f"【开始处理】质检订单操作请求: {data}")

        # 校验参数
        if not platform or not req_domain or not external_ref_id or not ota_order_number:
            return jsonify({'code': 400, 'message': '缺少必要参数'}), 200

        # 支持平台对应的db名称
        platform_db_name = support_platform_map.get(platform, "")
        if platform_db_name != "fuwu_qunar":
            quality_logger.error(f"【质检单处理】不支持的平台: {platform}")
            return jsonify({'code': 400, 'message': '不支持的平台'}), 200

        # 获取token
        qunar_tokens = global_vars.get_qunar_domain_token()
        token = next((item["token"] for item in qunar_tokens if item["domain"] == req_domain), "")

        if not token:
            quality_logger.error(f"【质检单处理】域名不存在或token无效: {req_domain}")
            return jsonify({'code': 400, 'message': '域名不存在或token无效'}), 200

        ##解锁订单
        unlock_order(req_domain, external_ref_id, ota_order_number, token)

        # 处理不同类型的请求
        if request_type == 0:
            return handle_proof_request(req_domain, external_ref_id, attach_urls, comment, token)
        elif request_type == 1:
            return handle_confirm_penalty_request(req_domain, external_ref_id, token)
        else:
            quality_logger.error(f"【质检单处理】请求类型错误: {request_type}")
            return jsonify({'code': 400, 'message': '请求类型错误'}), 200

    except Exception as e:
        quality_logger.error(f"处理请求时出错: {str(e)}")
        return jsonify({'code': 500, 'message': '服务器内部错误'}), 200


@app.route('/health', methods=['GET'])
def health_check():
    """健康检查接口"""
    return jsonify({'code': 200, 'message': '服务正常', 'timestamp': time.time()}), 200


@app.route('/woniu/get_order_detail', methods=['GET'])
def get_woniu_order_detail():
    ##获取到蜗牛的Token
    woniu_token = global_vars.get_woniu_token()
    if woniu_token is None or woniu_token == "":
        logger.error("获取蜗牛token失败!!!")
        return jsonify({'code': 500, 'message': '获取蜗牛token失败'}), 500

    ##获取到
    order_no = request.args.get('order_no')
    if not order_no:
        logger.error("order_no参数缺失!!!")
        return jsonify({
            'code': '400',
            'message': 'order_no parameter is required'
        }), 400

    global_vars.set_woniu_order_no(order_no)
    logger.info(f"获取请求订单号: {order_no}成功。{global_vars.get_woniu_order_no()}")

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "Referer": "http://fwwnsl.51taopiao.cn/",
        "Origin": "http://fwwnsl.51taopiao.cn",
        "cookie": woniu_token
    }
    response = requests.session().get(f"http://fwwnsl.51taopiao.cn/uipage/order/interDetail?ttsOrderNo={order_no}",
                                      headers=headers, verify=False)

    # 检查请求是否成功
    if response.status_code == 200:
        return response.text


# 定义允许的域名列表
ALLOWED_ORIGINS = [
    'https://online.malaysiaairlines.com',
    'http://localhost:*',
    'http://127.0.0.1:*'
]


def add_cors_headers(response):
    origin = request.headers.get('Origin')
    if origin:
        # 检查origin是否在允许列表中
        if any(allowed in origin for allowed in ALLOWED_ORIGINS):
            response.headers['Access-Control-Allow-Origin'] = origin
        else:
            # 或者允许所有（不推荐生产环境）
            response.headers['Access-Control-Allow-Origin'] = '*'

    response.headers['Access-Control-Allow-Methods'] = 'POST, GET, OPTIONS, PUT, DELETE'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, X-Requested-With'
    response.headers['Access-Control-Allow-Credentials'] = 'true'
    response.headers['Access-Control-Max-Age'] = '3600'
    return response


@app.route('/api/save_reese84_redis', methods=['POST', 'OPTIONS'])
def save_reese84_redis():
    if request.method == 'OPTIONS':
        # 处理预检请求
        response = jsonify({'message': 'OK'})
        return add_cors_headers(response)

    json_data = request.get_json()
    logger.info(f"【reese84保存至redis】请求数据: {json_data}")
    carrier = json_data.get("carrier")
    reese84_val = json_data.get("reese84")
    if carrier is None:
        logger.error(f"【reese84保存至redis】请求数据格式错误！！！")
        return jsonify({'code': 400, 'message': '请求数据格式错误'}), 200

    if reese84_val is None:
        logger.error(f"【reese84保存至redis】请求数据格式错误！！！")
        return jsonify({'code': 400, 'message': '请求数据格式错误'}), 200

    logger.info(f"【reese84保存至redis】航司: {carrier},reese84:{reese84_val}")
    redis_key = "reese84:" + carrier + ":" + str(uuid.uuid4())
    redis_cli = RedisClient.instance(0)
    redis_cli.set(redis_key, reese84_val)
    return jsonify({'code': 200, 'message': '保存至redis成功！！'})


@app.route('/api/get_reese84_redis', methods=['GET'])
def get_reese84_redis():
    carrier = request.args.get("carrier")
    redis_cli = RedisClient.instance(0)

    # 构建模式以匹配所有以 "reese84:carrier:" 开头的键
    pattern = f"reese84:{carrier}:*"
    redis_client = redis_cli.get_client()

    # 获取所有匹配的键
    keys = redis_client.keys(pattern)

    if not keys:
        logger.info(f"【reese84获取】未找到 carrier: {carrier} 的 reese84 值")
        return jsonify({"code": 0, "message": "获取reese84成功", "data": None}), 200

    # 随机选择一个键
    selected_key = random.choice(keys)

    # 获取值
    reese84 = redis_cli.get(selected_key)

    # 删除该键
    # redis_client.delete(selected_key)

    logger.info(f"【reese84获取】获取成功，carrier: {carrier}, key: {selected_key}")
    return jsonify({"code": 0, "message": "获取reese84成功", "data": reese84}), 200


# @app.route('/api/huifei/login_all_user', methods=['POST'])
# def huifei_login_all_user():
#     try:
#         platform = "huifei"
#         query_condition = {"platform": platform}
#         logger.info(f"【检测账号是否在线】平台：{platform}")
#         accounts = get_accounts_by_condition(query_condition)
#         logger.info(f"【检测账号是否在线】平台：{platform},账号数量：{len(accounts)}")
#
#         for account in accounts:
#             user_name = account.user_name
#             try:
#                 token = account.token
#                 is_need_login = check_hf_login_status(user_name, token)
#
#                 if is_need_login:
#                     result = huifei_login_api(account)
#                     if result:
#                         logger.info(f"【检测账号是否在线】 账号：{user_name}，登录成功")
#                     else:
#                         logger.error(f"【检测账号是否在线】 账号：{user_name}，登录失败")
#
#             # 调用登录API
#             result = huifei_login_api(account)
#             return jsonify(result)
#
#     except Exception as e:
#         return jsonify({
#             "scenario": "login_failed",
#             "message": f"接口调用异常: {str(e)}",
#             "timestamp": __import__('datetime').datetime.now().isoformat()
#         }), 500

@app.route('/api/huifei/login_send_code', methods=['POST'])
def huifei_login_send_code():
    """
       慧飞登录接口
       请求体示例:
       {
           "user_id": "123"
       }
       """
    try:
        data = request.get_json()

        # 验证必要参数
        required_fields = ['userId']
        for field in required_fields:
            if field not in data:
                return jsonify({
                    "error": f"缺少必要参数: {field}"
                }), 400

        json_data = request.get_json()
        user_id = json_data.get("userId")
        account = get_account_by_id(user_id)

        # 调用登录API
        result = huifei_login_api(account)
        return jsonify(result)

    except Exception as e:
        return jsonify({
            "scenario": "login_failed",
            "message": f"接口调用异常: {str(e)}",
            "timestamp": __import__('datetime').datetime.now().isoformat()
        }), 500


@app.route('/api/get_reese84', methods=['POST'])
def get_reese84():
    json_data = request.get_json()
    logger.info(f"【reese84破解】请求数据: {json_data}")
    req_source_url = json_data.get("url")
    try:
        if req_source_url is None:
            logger.error(f"【reese84破解】请求数据格式错误！！！")
            return jsonify({'code': 400, 'message': '请求数据格式错误'}), 200

        if req_source_url.find("?s=") == -1:
            logger.error(f"【reese84破解】请求的url不正确！！！req_source_url={req_source_url}")
            return jsonify({'code': 400, 'message': '请求的url不正确'})

        reese84 = Reese84()
        # proxies = {
        #     "http": "http://127.0.0.1:8888",
        #     "https": "http://127.0.0.1:8888",
        # }
        proxies = None
        token = reese84.get_reese84(req_source_url, proxies=proxies)
        if token:
            logger.info(f"【reese84破解】获取成功: {token}")
            return jsonify({'code': 200, 'message': '获取成功', 'token': token})
        else:
            logger.error(f"【reese84破解】获取token失败！！！")
            return jsonify({'code': 500, 'message': '获取失败'}), 500
    except Exception as e:
        logger.error(f"【reese84破解】请求数据异常！！！{e}")
        return jsonify({'code': 400, 'message': '请求数据异常'}), 200


@app.route('/api/get_akamai3_data', methods=['GET'])
def get_akamai3_data():
    carrier = request.args.get('carrier')
    logger.info(f"【获取redis中的akamai参数】请求数据: {carrier}")
    if not carrier:
        logger.error(f"【获取redis中的akamai参数】请求数据格式错误！！！")
        return jsonify({'code': 400, 'message': '请求数据格式错误'}), 200

    redis_cli = RedisClient.instance(7)
    redis_key = "akamai3_" + carrier.lower()
    redis_akamai3 = redis_cli.lpop(redis_key)
    if redis_akamai3:
        logger.info(f"【获取redis中的akamai参数】获取成功: {redis_akamai3}")
        return jsonify({'code': 200, 'message': '获取成功', 'data': redis_akamai3})
    else:
        logger.error(f"【获取redis中的akamai参数】获取失败！！！")
        return jsonify({'code': 500, 'message': '获取失败'}), 500


@app.route('/api/cloudflare/v1', methods=['POST'])
def get_5s_dun_v1():
    req = V1RequestBase(request.json)
    res = flaresolverr_service.controller_v1_endpoint(req)
    if res.__error_500__:
        return jsonify({'code': 500, 'message': '获取失败'}), 500
    return cloud_flare_utils.object_to_dict(res)


@app.route('/api/read/email_code', methods=['POST'])
def get_email_code():
    try:
        # 从POST请求中获取JSON数据
        json_data = request.get_json()
        logger.info(f"【获取邮箱验证码】请求数据: {json_data}")
        if not json_data:
            logger.error(f"【获取邮箱验证码】请求数据格式错误！！！")
            return jsonify({'code': 400, 'message': '请求数据格式错误'}), 200

        platform = json_data.get("platform", "")
        type = json_data.get("type", "")
        email_name = json_data.get("emailName", "")
        email_pwd = json_data.get("emailPwd", "")
        send_time = json_data.get("sendTime", "")
        logger.info(f"【获取邮箱验证码】参数: {platform}, {type}, {email_name}, {email_pwd}, {send_time}")
        verify_code = ""

        for i in range(5):
            logger.info(f"【登录邮箱获取验证码】第{i}次获取所有邮件...")
            verify_code = GetEmailMes(email_name, email_pwd, platform, type).run(send_time)
            if verify_code is not None and verify_code != "":
                logger.info(f"【获取邮箱验证码】获取验证码成功: {verify_code}")
                break
            time.sleep(5)

        if verify_code is not None and verify_code != "":
            return jsonify({'code': 0, 'message': '获取验证码成功', 'data': verify_code}), 200
        else:
            return jsonify({'code': 101, 'message': '获取验证码为空'}), 200

    except Exception as e:
        quality_logger.error(f"处理请求时出错: {str(e)}")
        return jsonify()


@app.route('/api/flight/conversationList', methods=['POST'])
def flight_conver_sation_list():
    ##获取到蜗牛的Token
    woniu_token = global_vars.get_woniu_token()
    if woniu_token is None or woniu_token == "":
        logger.error("获取蜗牛token失败!!!")
        return jsonify({'code': 500, 'message': '获取蜗牛token失败'}), 500

    order_no = global_vars.get_woniu_order_no()
    if order_no is None or order_no == "":
        logger.error("获取订单号失败!!!")
        return jsonify({'code': 500, 'message': '获取订单号失败'}), 500

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "Referer": "http://fwwnsl.51taopiao.cn/",
        "Origin": "http://fwwnsl.51taopiao.cn",
        "Content-Type": "application/x-www-form-urlencoded",
        "cookie": woniu_token
    }
    data_str = f"orderNo={order_no}&type=1"
    response = requests.session().post("http://fwwnsl.51taopiao.cn/api/flight/conversationList", data=data_str,
                                       headers=headers, verify=False)

    # 检查请求是否成功
    if response.status_code == 200:
        return response.text


@app.route('/api/xiecheng/supplier/login', methods=['POST'])
def xiecheng_bet_login():
    # 从POST请求中获取JSON数据
    json_data = request.get_json()
    logger.info(f"【携程供应商登录】请求数据: {json_data}")
    if not json_data:
        logger.error(f"【携程供应商登录】请求数据格式错误！！！")
        return jsonify({'code': 400, 'message': '请求数据格式错误'}), 200

    appendix_flags = json_data.get("appendix_flags", "")
    success_data = toLoginAllAccount(appendix_flags)
    logger.info(f"【携程供应商登录】成功数据: {success_data}")
    return jsonify({'code': 0, 'message': '', 'data': success_data}), 200


@app.route('/api/nts/order/detail', methods=['POST'])
def nts_order_detail():
    ##获取到蜗牛的Token
    woniu_token = global_vars.get_woniu_token()
    if woniu_token is None or woniu_token == "":
        logger.error("获取蜗牛token失败!!!")
        return jsonify({'code': 500, 'message': '获取蜗牛token失败'}), 500

    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "Referer": "http://fwwnsl.51taopiao.cn/",
        "Origin": "http://fwwnsl.51taopiao.cn",
        "Content-Type": "application/x-www-form-urlencoded",
        "cookie": woniu_token
    }
    order_no = global_vars.get_woniu_order_no()
    if order_no is None or order_no == "":
        logger.error("获取订单号失败!!!")
        return jsonify({'code': 500, 'message': '获取订单号失败'}), 500

    data_str = f"ttsOrderNo={order_no}&orderType="
    response = requests.session().post("http://fwwnsl.51taopiao.cn/api/nts/order/detail", data=data_str,
                                       headers=headers, verify=False)

    # 检查请求是否成功
    if response.status_code == 200:
        return response.text


@app.route('/api/jintong/refund/info', methods=['POST'])
def get_jintong_refund_info():
    json_data = request.get_json()
    logger.info(f"【今通退票详情接口】请求数据: {json_data}")
    if not json_data:
        logger.error("【今通退票详情接口】请求数据格式错误")
        return jsonify({'code': 400, 'message': '请求数据格式错误'}), 200

    platform_order_no = str(json_data.get("platform_order_no", "")).strip()
    appendix_flag = str(json_data.get("appendix_flag", "")).strip()

    if not platform_order_no:
        logger.error("【今通退票详情接口】缺少 platform_order_no 参数")
        return jsonify({'code': 400, 'message': 'platform_order_no 参数不能为空'}), 200

    try:
        platform_name = "fuwu_jintong"
        query_condition = {"platform": platform_name, "appendix_flag": appendix_flag}
        accounts = get_accounts_by_condition(query_condition)
        logger.info(f"【今通退票详情接口】平台：【{platform_name}】,存在{len(accounts)}条记录。")
        if not accounts:
            logger.error(f"【今通退票详情接口】平台：【{platform_name}】未找到可用账号")
            return jsonify({'code': 404, 'message': '未找到可用账号'}), 200
        account = accounts[0]

        token = account.token
        if not token:
            logger.error(f"【今通退票详情接口】账号 token 为空，account_id={account.id}")
            return jsonify({'code': 500, 'message': '账号 token 为空'}), 200

        jt = FuwuJintong(token)
        # jt.session.verify = False
        # jt.session.proxies = {"http": "127.0.0.1:9000", "https": "127.0.0.1:9000"}
        refund_fee_fields = jt.get_refund_info(platform_order_no)
        if refund_fee_fields is None:

            token = jt.login_with_retry(account.user_name, account.password, account.id)
            if token != "":
                logger.info(f"【{account.user_name}】登录成功！token={token}")
                refund_fee_fields = jt.get_refund_info(platform_order_no)

        if refund_fee_fields is None:
            logger.error(f"【今通退票详情接口】查询失败，platform_order_no={platform_order_no}")
            return jsonify({'code': 500, 'message': '查询失败'}), 200

        ##调用grpc获取allblue的应退金额
        refund_order_response = grpc_query_refund_order(platform_order_no)
        refund_orders = refund_order_response.refund_orders
        payable_to_platform = 0.0
        for refund_order in refund_orders:
            operation_status = refund_order.operation_status
            ## 3=待供应回复, 5=待供应退款, 11=待供应退票
            if operation_status == 3 or operation_status == 5 or operation_status == 11:
                for refund_info in refund_order.passenger_refund_infos:
                    payable_to_platform += refund_info.payable_to_platform
                break

        # 保留2位小数
        payable_to_platform = round(payable_to_platform, 2)

        ##查询今通的订单状态+机票费用总计
        ret_json = jt.query_jintong_order_info(token, platform_order_no)
        all_total_amount = ret_json.get("total_fee")
        jintong_order_status = ret_json.get("jintong_order_status")
        logger.info(
            f"【今通退款确认接口】订单号: {platform_order_no} 总金额: {all_total_amount},订单状态：{jintong_order_status}")

        logger.info(
            f"【今通退票详情接口】查询成功，platform_order_no={platform_order_no}，应退客金额之和={payable_to_platform}")
        ret_data = {
            'platform_order_no': platform_order_no,
            'allblue_payable_to_platform': payable_to_platform,
            "all_total_amount": all_total_amount,
            "jintong_order_status": jintong_order_status,
        }
        # 将refund_fee_fields中的所有键值对展开合并到ret_data中
        if refund_fee_fields:
            ret_data.update(refund_fee_fields)

        return jsonify({'code': 0, 'message': 'success', 'data': ret_data}), 200
    except Exception as e:
        logger.error(f"【今通退票详情接口】查询失败，platform_order_no={platform_order_no}，异常：{str(e)}")
        return jsonify({'code': 500, 'message': str(e)}), 200


@app.route('/api/jintong/refund/confirm', methods=['POST'])
def confirm_jintong_refund():
    """
    今通退款确认接口 - 接收Java系统调用
    用于确认今通平台的退款订单信息
    """
    json_data = request.get_json()
    logger.info(f"【今通退款确认接口】请求数据: {json_data}")

    if not json_data:
        logger.error("【今通退款确认接口】请求数据格式错误")
        return jsonify({'code': 400, 'message': '请求数据格式错误'}), 200

    try:
        platform_name = "fuwu_jintong"
        accounts = get_accounts_by_platform(platform_name)
        logger.info(f"【今通退票详情接口】平台：【{platform_name}】,存在{len(accounts)}条记录。")
        if not accounts:
            logger.error(f"【今通退票详情接口】平台：【{platform_name}】未找到可用账号")
            return jsonify({'code': 404, 'message': '未找到可用账号'}), 200
        account = accounts[0]

        # 使用实体对象接收参数
        refund_request = JintongRefundConfirmRequest.from_dict(json_data)
        order_id = refund_request.order_id
        token = account.token

        # 记录接收到的退款信息
        logger.info(f"【今通退款确认接口】订单号: {refund_request.order_id}")
        logger.info(f"【今通退款确认接口】结算价格: {refund_request.settlement_price}")
        logger.info(f"【今通退款确认接口】退票费: {refund_request.refund_fee}")
        logger.info(f"【今通退款确认接口】误机费: {refund_request.missed_flight_fee}")
        logger.info(f"【今通退款确认接口】已使用票面: {refund_request.used_fare}")
        logger.info(f"【今通退款确认接口】已使用税费: {refund_request.used_tax}")
        logger.info(f"【今通退款确认接口】其他费用: {refund_request.other_fee}")
        logger.info(f"【今通退款确认接口】开票费: {refund_request.issue_fee}")
        logger.info(f"【今通退款确认接口】手续费: {refund_request.service_fee}")
        logger.info(f"【今通退款确认接口】今通服务费: {refund_request.jintong_service_fee}")
        logger.info(f"【今通退款确认接口】退款总金额: {refund_request.refund_total_amount}")
        logger.info(f"【今通退款确认接口】退票人数: {refund_request.refund_passenger_count}")
        logger.info(f"【今通退款确认接口】TypeAccountId: {refund_request.type_account_id}")
        logger.info(f"【今通退款确认接口】ID: {refund_request.refund_amount_id}")
        logger.info(f"【今通退款确认接口】BATHID: {refund_request.bath_id}")
        logger.info(f"【今通退款确认接口】ticket_nos: {refund_request.ticket_nos}")
        logger.info(f"【今通退款确认接口】今通退款总金额: {refund_request.all_total_amount}")

        jt = FuwuJintong(token)

        # 例如：保存退款信息到数据库、更新订单状态等
        jt.unlock_refund_order(token, order_id)
        logger.info(f"【今通退款确认接口】订单号: {order_id} 解锁成功")

        all_total_amount = refund_request.all_total_amount
        if all_total_amount is None:
            logger.error("【今通退款确认接口】订单号: {order_id} 总金额不能为空")
            return jsonify({'code': 400, 'message': '总金额不能为空'}), 200

        # 调用今通提交退票接口
        jt.commit_refund_order(
            bath_id=refund_request.bath_id,
            order_id=refund_request.order_id,
            user_name=account.username if hasattr(account, 'username') else "YUETU654321",
            trade_amount=refund_request.jintong_service_fee if refund_request.jintong_service_fee else 0,
            total_mount=refund_request.refund_total_amount if refund_request.refund_total_amount else 0,
            refund_num=refund_request.refund_passenger_count if refund_request.refund_passenger_count else 1,
            settlement_price=refund_request.settlement_price if refund_request.settlement_price else 0,
            refund_fee=refund_request.refund_fee if refund_request.refund_fee else 0,
            service_fee=refund_request.service_fee if refund_request.service_fee else 0,
            issue_fee=refund_request.issue_fee if refund_request.issue_fee else 0,
            jintong_service_fee=refund_request.jintong_service_fee if refund_request.jintong_service_fee else 0,
            refund_total_amount=refund_request.refund_total_amount if refund_request.refund_total_amount else 0,
            refund_amount_id=refund_request.refund_amount_id,
            type_account_id=refund_request.type_account_id,
            ticket_nos=refund_request.ticket_nos if refund_request.ticket_nos else "",
            all_total_amount=refund_request.all_total_amount,
            missed_flight_fee=refund_request.missed_flight_fee if refund_request.missed_flight_fee else 0,
            used_fare=refund_request.used_fare if refund_request.used_fare else 0,
            used_tax=refund_request.used_tax if refund_request.used_tax else 0,
            other_fee=refund_request.other_fee if refund_request.other_fee else 0
        )

        # 返回成功响应
        return jsonify({
            'code': 0,
            'message': 'success',
            'data': {
                'order_id': refund_request.order_id,
                'status': 'confirmed'
            }
        }), 200

    except ValueError as e:
        logger.error(f"【今通退款确认接口】参数校验失败：{str(e)}")
        return jsonify({'code': 400, 'message': str(e)}), 200
    except Exception as e:
        logger.error(f"【今通退款确认接口】处理失败，异常：{str(e)}")
        return jsonify({'code': 500, 'message': f'处理失败: {str(e)}'}), 200


@app.route('/api/intl/policy/query', methods=['POST'])
def queryPolicyDate():
    ## 获取慧飞的投放政策记录
    # 从POST请求中获取JSON数据
    json_data = request.get_json()
    logger.info(f"【获取平台的投放政策数据】请求数据: {json_data}")
    if not json_data:
        logger.error(f"【获取平台的投放政策数据】请求数据格式错误！！！")
        return jsonify({'code': 400, 'message': '请求数据格式错误'}), 200

    platform = json_data.get("platform", "")
    cid = json_data.get("cid", "")
    if platform == "" or cid == "":
        logger.error(f"【获取平台的投放政策数据】参数错误！！！platform={platform},cid={cid}")
        return jsonify({'code': 400, 'message': '参数错误'}), 200


@app.route('/reload-tokens', methods=['POST'])
def reload_tokens():
    """重新加载token配置"""
    try:
        # 强制重新加载token
        global_vars._load_qunar_tokens()
        return jsonify({'code': 0, 'message': 'token配置重新加载成功'}), 200
    except Exception as e:
        logger.error(f"重新加载token失败: {str(e)}")
        return jsonify({'code': 500, 'message': '重新加载token失败'}), 200


@app.route('/tongcheng/shumei/get_captcha', methods=['GET'])
def get_captcha():
    """
    同程使用
    """
    return get_captcha_result()


# 注意：已移除原始 WebSocket 处理路由 '/yuetu'
# 原因：与 Flask-SocketIO 的 WebSocket 处理冲突
# 所有 WebSocket 通信应统一通过 SocketIO 协议进行
# 使用 @socketio.on('connect'), @socketio.on('message') 等装饰器处理


@app.route('/spider/auto_login', methods=['POST'])
def auto_login():
    """
    同程自动化登录
    """
    try:
        # 从POST请求中获取JSON数据
        json_data = request.get_json()
        logger.info(f"【自动化登录】请求数据: {json_data}")
        if not json_data:
            logger.error(f"【自动化登录】请求数据格式错误！！！")
            return jsonify({'code': 400, 'message': '请求数据格式错误'}), 200

        platform = json_data.get("platform", "")
        user_name = json_data.get("username", "")
        password = json_data.get("password", "")
        if platform == "tongcheng":
            try:

                with TongchengDp() as tc:
                    ret_data = tc.loadLoginPage(user_name, password)
                    if ret_data is None:
                        logger.error(f"【同程自动化登录】登录失败")
                        return jsonify({'code': 500, 'message': '登录失败'}), 200
                    else:
                        return jsonify({'code': 0, 'message': '登录成功', 'data': ret_data}), 200
            except Exception as e:
                logger.error(f"【自动化登录】登录失败: {str(e)}")
                return jsonify({'code': 500, 'message': (str(e))}), 200
        elif platform == "yilvxing":
            try:
                xy = YilvxingXy()
                ret_data = xy.run(user_name, password)
                if ret_data is None:
                    logger.error(f"【易旅行自动化登录】登录失败")
                    return jsonify({'code': 500, 'message': '登录失败'}), 200
                else:
                    return jsonify({'code': 0, 'message': '登录成功', 'data': ret_data}), 200
            except Exception as e:
                logger.error(f"【自动化登录】登录失败: {str(e)}")
                return jsonify({'code': 500, 'message': (str(e))}), 200

        else:
            logger.error(f"【自动化登录】平台不支持: {platform}")
            return jsonify({'code': 500, 'message': '平台不支持'}), 200
    except Exception as e:
        logger.error(f"【自动化登录】登录失败: {str(e)}")
        return jsonify({'code': 500, 'message': (str(e))}), 200


def decode_image(image) -> bytes:
    if image is None:
        raise ValueError("No image provided")

    # 检查是否是上传的文件对象
    if hasattr(image, 'filename') and image.filename != '':
        return image.read()
    elif isinstance(image, str):
        try:
            # 检查是否是 base64 编码的图片
            if image.startswith(('data:image/', 'data:application/')):
                # 移除 MIME 类型前缀
                image = image.split(',')[1]
            return base64.b64decode(image)
        except:
            raise ValueError("Invalid base64 string")
    else:
        raise ValueError("Invalid image input")


@app.route('/spider/gds/create/session', methods=['POST'])
def spider_gds_create_session():
    try:
        json_data = request.get_json()
        logger.info(f"【GDS 创建session】请求数据：{json_data}")
        gds_session_entity = GdsSessionEntity.from_dict(json_data)
        ##调用服务区创建session
        session_id = gds_create_session_service(gds_session_entity)
        if session_id != "":
            return jsonify({'code': 0, 'message': '创建session成功', 'data': session_id}), 200
        else:
            logger.error(f"【GDS 创建session】创建session失败！！！")
            return jsonify({'code': 500, 'message': "创建失败！"})
    except Exception as e:
        logger.error(f"【GDS 创建session】失败：{str(e)}")
        return jsonify({'code': 500, 'message': (str(e))}), 200


@app.route('/spider/gds/session/input_command', methods=['POST'])
def spider_gds_input_command():
    try:
        json_data = request.get_json()
        logger.info(f"【GDS 发送指令】请求数据：{json_data}")
        gds_command_entity = GdsCommandEntity.from_dict(json_data)
        ##调用服务区创建session
        ret_data = gds_session_send_command_service(gds_command_entity)
        if ret_data != "":
            return jsonify({'code': 0, 'message': '发送指令成功', 'data': ret_data}), 200
        else:
            logger.error(f"【GDS 发送指令】发送指令失败！！！")
            return jsonify({'code': 500, 'message': "发送指令失败！"})
    except Exception as e:
        logger.error(f"【GDS 创建session】失败：{str(e)}")
        return jsonify({'code': 500, 'message': (str(e))}), 200

@app.route('/api/gds/refund/order/auto_refund', methods=['POST'])
def gds_auto_refund():
    try:
        json_data = request.get_json()
        logger.info(f"【GDS 自动退票】请求数据：{json_data}")
        refund_entity = GdsAutoRefundEntity.from_dict(json_data)
        ##调用GDS服务
        refund_result = gds_auto_refund_service(refund_entity)
        ##刷新客票状态
        if refund_result:
            token = get_allblue_token_from_redis()
            if not token:
                logger.info("【Redis 中未找到 allblue token】,尝试登录...")
                is_allblue_login = allblue_login()
                if not is_allblue_login:
                    logger.error("【allblue 登录失败】,本次风险单查询失败！！！！")
                token = get_allblue_token_from_redis()
            if not token:
                logger.error("【Redis 中未找到 allblue token】,登录失败！！！！")

            child_order_number = refund_entity.child_order_number
            update_refund_order_ticket_status(token, child_order_number)
            logger.info(f"【GDS 自动退票】退票成功！！！")
            return jsonify({'code': 0, 'message': '退票成功', 'data': refund_result}), 200
        else:
            return jsonify({'code': 500, 'message': '退票失败', 'data': refund_result}), 200
    except Exception as e:
        logger.error(f"【GDS 自动退票】失败: {str(e)}")
        return jsonify({'code': 500, 'message': (str(e))}), 200


@app.route('/api/gds/ticket/get_new_ticket', methods=['POST'])
def gds_get_new_ticket():
    try:
        json_data = request.get_json()
        logger.info(f"【GDS 获取新票号】请求数据：{json_data}")
        pnr = json_data.get("pnr")
        gds_type = json_data.get("gds_type")
        pcc = json_data.get("pcc")
        old_ticket_list = json_data.get("old_ticket_list", [])
        ret_data = gds_get_new_ticket_service(gds_type, pnr, pcc, old_ticket_list)
        return jsonify({'code': 0, 'message': '成功', 'data': ret_data}), 200

    except Exception as e:
        logger.error(f"【GDS 获取新票号】失败: {str(e)}")
        return jsonify({'code': 500, 'message': (str(e))}), 200


@app.route('/api/gds/price/auto_price', methods=['POST'])
def gds_auto_price():
    json_data = request.get_json()
    logger.info(f"【GDS 自动删/存价】请求数据：{json_data}")
    auto_price_entity = GdsAutoPriceEntity.from_dict(json_data)
    ##调用GDS服务
    try:
        ret_data = gds_auto_price_service(auto_price_entity)
    except Exception as e:
        logger.error(f"【GDS 自动删/存价】失败: {str(e)}")
        return jsonify({'code': 500, 'message': (str(e))}), 200
    return jsonify({'code': 0, 'message': '成功', 'data': ret_data}), 200


@app.route('/private/gds/refund/order/commit', methods=['POST'])
def private_refund_order_commit():
    # 从 POST 请求中获取 JSON 数据
    json_data = request.get_json()

    logger.info(f"【GDS 自动提交退票】请求数据：{json_data}")
    yuetu_pnr = json_data.get("yuetuPnr")

    # 从 Redis 获取 token
    token = get_allblue_token_from_redis()
    if not token:
        logger.info("【Redis 中未找到 allblue token】,尝试登录...")
        is_allblue_login = allblue_login()
        if not is_allblue_login:
            logger.error("【allblue 登录失败】,本次风险单查询失败！！！！")
            return jsonify({'code': 500, 'message': 'allblue 登录失败', 'data': ""}), 200
        token = get_allblue_token_from_redis()
    if not token:
        logger.error("【Redis 中未找到 allblue token】,登录失败！！！！")
        return jsonify({'code': 500, 'message': '登录失败', 'data': ""}), 200

    # 使用 Redis 中的 token 进行查询
    query_result = allblue_query_refund_order(use_token=token, yuetu_pnr=yuetu_pnr, mark_rule_condition="中东")

    # 如果查询失败，可能是 token 失效，重新登录
    if query_result is None:
        logger.warning("【使用 Redis token 查询失败】,token 可能已失效，尝试重新登录...")
        is_allblue_login = allblue_login()

        if not is_allblue_login:
            logger.error("【allblue 登录失败】,本次风险单查询失败！！！！")
            return jsonify({'code': 500, 'message': 'allblue 登录失败', 'data': ""}), 200

        token = get_allblue_token_from_redis()
        if not token:
            logger.error("【Redis 中未找到 allblue token】,登录失败！！！！")
            return jsonify({'code': 500, 'message': '登录失败', 'data': ""}), 200
        # 使用新的 token 再次查询
        query_result = allblue_query_refund_order(use_token=token, yuetu_pnr=yuetu_pnr, mark_rule_condition="中东")

    if query_result is None:
        logger.error(f"【allblue 查询退票子单】最终失败，内部单号：{yuetu_pnr}")
        return jsonify({'code': 500, 'message': '查询内部单号失败', 'data': ""}), 200

    # 处理退票订单并获取统计数据
    gds_success_stats, total_queried_orders, failure_reasons = handle_refund_order_list(1, query_result,
                                                                                        user_token=token)

    # 打印按 GDS 类型和航司分组统计的处理成功数量
    # print_gds_success_stats(gds_success_stats, total_queried_orders, failure_reasons)

    ##查看 Allblue 退票订单
    return jsonify({'code': 0, 'message': '操作成功', 'data': ""}), 200


@app.route('/api/feichangzhun/flight/search', methods=['POST'])
def search_feichangzhun_flight():
    # 从 POST 请求中获取 JSON 数据
    json_data = request.get_json()

    ###航班号
    flight_number = json_data.get("flightNumber")
    ##日期
    page_begin_number = json_data.get("date")

    ##查询数据库记录
    platform_name = "feichangzhun_xcx"
    logger.info(f"平台：【{platform_name}】,查询数据库记录！！！！")
    accounts = get_accounts_by_platform(platform_name)
    if accounts is None or len(accounts) == 0:
        logger.error(f"【查询数据库记录】失败: 不存在小程序的记录")
        return jsonify({'code': 500, 'message': "不存在记录"}), 200

    account = accounts[0]
    session_key = account.token
    logger.info(f"【查询数据库记录】成功: {account},session_key={session_key}")
    ### 请求返回示例{'count':1,'date':'2026-04-25','flightList':[[{'flightNumber':'CA1111','airlinesName':'中国国际航空','departureCode':'PEK','arrivalCode':'HET','AircraftNumber':'','departurePlanTimestamp':1777121700,'arrivalPlanTimestamp':['2026-04-25','22:20'],'departureEstimateTimestamp':0,'arrivalEstimateTimestamp':0,'departureActualTimestamp':0,'arrivalActualTimestamp':0,'flightStatus':'计划','departureTimezone':28800,'arrivalTimezone':28800,'isShare':0,'isStop':0,'shareFlight':'','departure':'北京','arrival':'呼和浩特','flightStatusCode':0,'depAirport':'北京首都','depCountryType':1,'arrAirport':'呼和浩特白塔','arrCountryType':1,'airlinesCode':'CA','depTips':'','arrTips':'','airlineIcon':'https://static.variflight.com/assets/image/aircorp/ca.png','color':'#007DFF','fserviceTip':'客机','orderStyle':-1,'PRCDate':'2026-04-25','delayTips':'','delayTipsColor':'','classifyFlightStatus':1,'specailFservice':0,'backshowTime':1,'depTopTime':'20:55','arrTopTime':'22:20','depBottomTime':'','arrBottomTime':'','paintedImage':'','pKey':'CA1111PEKHET2026-04-25','showBlueTag':1,'delline':0,'stopover':'','stopoverCity':'','fdate':'2026-04-25','departurePlanTimestamp2':['2026-04-25','20:55']}]],'airlineNames':None,'depAirport':'','arrAirport':''}
    try:
        ret_data_json = search_flight_info(page_begin_number, flight_number, session_key)
        if ret_data_json is None:
            logger.info(f"【飞常准查询航班信息】查询失败，航班号：{flight_number}")
            return jsonify({'code': 500, 'message': '查询飞常准数据失败'}), 200
        else:
            return jsonify({'code': 0, 'message': '操作成功', 'data': ret_data_json}), 200

    except Exception as e:
        logger.error(f"查询航班信息异常: {str(e)}")
        return jsonify({'code': 500, 'message': '查询飞常准数据异常'}), 200


# 中东退票自用接口
@app.route('/private/gds/refund/order/auto_refund', methods=['POST'])
def private_auto_refund():
    # 从 POST 请求中获取 JSON 数据
    json_data = request.get_json()

    ###打标参数
    mark_rule_condition = json_data.get("markRuleCondition")

    ###从第几页开始
    page_begin_number = json_data.get("pageBeginNumber")
    if page_begin_number is None:
        page_begin_number = 1

    ##航司参数
    carrier = json_data.get("carrier")
    logger.info(f"【GDS全自动提交退票】请求数据：{json_data}")

    # 从 Redis 获取 token
    token = get_allblue_token_from_redis()
    if not token:
        logger.info("【Redis 中未找到 allblue token】,尝试登录...")
        is_allblue_login = allblue_login()
        if not is_allblue_login:
            logger.error("【allblue 登录失败】,本次风险单查询失败！！！！")
            return jsonify({'code': 500, 'message': 'allblue 登录失败', 'data': ""}), 200
        token = get_allblue_token_from_redis()
    if not token:
        logger.error("【Redis 中未找到 allblue token】,登录失败！！！！")
        return jsonify({'code': 500, 'message': '登录失败', 'data': ""}), 200

    # 使用 Redis 中的 token 进行查询
    query_result = allblue_query_refund_order(use_token=token, mark_rule_condition=mark_rule_condition, carrier=carrier)

    # 如果查询失败，可能是 token 失效，重新登录
    if query_result is None:
        logger.warning("【使用 Redis token 查询失败】,token 可能已失效，尝试重新登录...")
        is_allblue_login = allblue_login()

        if not is_allblue_login:
            logger.error("【allblue 登录失败】,本次风险单查询失败！！！！")
            return jsonify({'code': 500, 'message': 'allblue 登录失败', 'data': ""}), 200

        token = get_allblue_token_from_redis()
        if not token:
            logger.error("【Redis 中未找到 allblue token】,登录失败！！！！")
            return jsonify({'code': 500, 'message': '登录失败', 'data': ""}), 200
        # 使用新的 token 再次查询
        query_result = allblue_query_refund_order(use_token=token, mark_rule_condition=mark_rule_condition,
                                                  carrier=carrier)

    if query_result:
        gds_success_stats = {}
        # 失败原因统计
        failure_reasons = {}
        # 总查询订单数（去重后的子单数量）
        total_queried_orders = 0

        total_order_size = query_result.get("data", {}).get("total", "")
        # 向上取整计算总页数
        total_number = math.ceil(int(total_order_size) / 10)
        logger.info(f"【GDS 全自动提交退票】查询出 allblue 订单数量：{total_order_size},总页数：{total_number}")
        if page_begin_number == 1:
            # 处理退票订单并获取统计数据
            gds_success_stats, total_queried_orders, failure_reasons = handle_refund_order_list(1, query_result,
                                                                                                user_token=token)

        # 循环处理多页数据，合并统计数据
        for page_number in range(page_begin_number + 1, int(total_number) + 1):
            logger.info(f"【GDS 全自动提交退票】开始处理第 {page_number} 页数据!!!")
            try:
                query_result = allblue_query_refund_order(use_token=token, page_number=page_number,
                                                          mark_rule_condition=mark_rule_condition, carrier=carrier)
                logger.info(f"【GDS 全自动提交退票】第 {page_number} 页数据.返回结果：{query_result}")
                page_stats, page_total_orders, page_failures = handle_refund_order_list(page_number, query_result,
                                                                                        user_token=token)
                # 合并统计数据：将当前页的统计累加到总统计中
                if page_stats:
                    for gds_type, carriers in page_stats.items():
                        if gds_type not in gds_success_stats:
                            gds_success_stats[gds_type] = {}
                        for carrier, data in carriers.items():
                            if carrier not in gds_success_stats[gds_type]:
                                gds_success_stats[gds_type][carrier] = {'count': 0, 'tickets': []}
                            if isinstance(data, dict):
                                gds_success_stats[gds_type][carrier]['count'] += data.get('count', 0)
                                gds_success_stats[gds_type][carrier]['tickets'].extend(data.get('tickets', []))
                            else:
                                # 兼容旧格式（纯数字）
                                gds_success_stats[gds_type][carrier]['count'] += data

                # 合并失败原因统计
                if page_failures:
                    for reason, page_data in page_failures.items():
                        if isinstance(page_data, dict) and 'tickets' in page_data:
                            # 需要人工处理的票号统计
                            if reason not in failure_reasons:
                                failure_reasons[reason] = {'count': 0, 'tickets': []}
                            failure_reasons[reason]['count'] += page_data['count']
                            failure_reasons[reason]['tickets'].extend(page_data['tickets'])
                        else:
                            # 普通的失败原因统计
                            if reason not in failure_reasons:
                                failure_reasons[reason] = 0
                            failure_reasons[reason] += page_data

                # 累加总查询订单数
                total_queried_orders += page_total_orders
                time.sleep(1)
            except Exception as e:
                logger.error(f"【GDS 全自动提交退票】第 {page_number} 页数据处理失败：{e}")

        # 打印按 GDS 类型和航司分组统计的处理成功数量
        print_gds_success_stats(gds_success_stats, total_queried_orders, failure_reasons)

        ##查看 Allblue 退票订单
        return jsonify({'code': 0, 'message': '操作成功', 'data': ""}), 200


@app.route('/api/manual_task/excel/list', methods=['GET'])
def get_manual_task_excel_list():
    """
    获取废旧出新订单Excel文件列表
    返回out目录下所有以"废旧出新订单_"开头的Excel文件
    """
    try:
        out_dir = os.path.join(os.path.dirname(__file__), 'out')
        if not os.path.exists(out_dir):
            return jsonify({'code': 404, 'message': '目录不存在', 'data': []}), 200

        # 查找所有以"废旧出新订单_"开头的xlsx文件
        excel_files = []
        for filename in os.listdir(out_dir):
            if filename.startswith('废旧出新订单_') and filename.endswith('.xlsx'):
                file_path = os.path.join(out_dir, filename)
                file_stat = os.stat(file_path)
                excel_files.append({
                    'filename': filename,
                    'filepath': file_path.replace('\\', '/'),
                    'size': file_stat.st_size,
                    'modified_time': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(file_stat.st_mtime))
                })

        # 按修改时间倒序排列
        excel_files.sort(key=lambda x: x['modified_time'], reverse=True)

        logger.info(f"【获取Excel文件列表】找到 {len(excel_files)} 个文件")
        return jsonify({'code': 0, 'message': '获取成功', 'data': excel_files}), 200
    except Exception as e:
        logger.error(f"【获取Excel文件列表】异常: {str(e)}")
        return jsonify({'code': 500, 'message': f'获取文件列表失败: {str(e)}'}), 200


def render_excel_preview_page(file_path, filename, page_title, max_rows=100, sheet=0, download_url=None):
    import pandas as pd

    if not os.path.exists(file_path):
        return jsonify({'code': 404, 'message': '文件不存在'}), 200

    try:
        max_rows = int(max_rows)
    except (TypeError, ValueError):
        max_rows = 100
    max_rows = max(1, min(max_rows, 2000))

    if isinstance(sheet, str):
        sheet = sheet.strip()
        if not sheet:
            sheet = 0
        elif sheet.isdigit():
            sheet = int(sheet)

    try:
        df = pd.read_excel(file_path, sheet_name=sheet, nrows=max_rows)
    except Exception:
        df = pd.read_excel(file_path, sheet_name=0, nrows=max_rows)

    if '备注' in df.columns:
        cols = [col for col in df.columns if col != '备注']
        cols.append('备注')
        df = df[cols]

    # 计算利润列（如果存在当天总金额和明天总金额列）
    if '当天总金额' in df.columns and '明天总金额' in df.columns:
        def parse_amount(value):
            if pd.isna(value):
                return None
            if isinstance(value, str):
                value = value.replace(',', '').replace('，', '').strip()
                if value == '':
                    return None
            return float(value)

        def calculate_profit(row):
            try:
                today_amount = parse_amount(row['当天总金额'])
                tomorrow_amount = parse_amount(row['明天总金额'])
                if today_amount is not None and tomorrow_amount is not None:
                    profit = today_amount - tomorrow_amount
                    profit = round(profit, 2)
                    # 如果利润小于等于0，添加HTML样式标红
                    if profit <= 0:
                        return f'<span style="color: red; font-weight: bold;">{profit}</span>'
                    return profit
            except (ValueError, TypeError):
                pass
            return ''

    if 'GDS查询返回' in df.columns:
        df['GDS查询返回'] = df['GDS查询返回'].apply(
            lambda x: str(x).replace('\n', '<br>') if pd.notna(x) else ''
        )

    if '备注' in df.columns:
        df['备注'] = df['备注'].apply(
            lambda x: str(x).replace('\n', '<br>') if pd.notna(x) else ''
        )

    html_table = df.to_html(
        index=False,
        classes='table table-striped table-bordered',
        na_rep='',
        justify='left',
        escape=False
    )

    safe_page_title = html.escape(page_title)
    safe_filename = html.escape(filename)
    safe_download_url = html.escape(download_url, quote=True) if download_url else ''

    download_button = ''
    if safe_download_url:
        download_button = f"""
            <a href="{safe_download_url}" class="btn btn-download">下载原始 Excel</a>
        """

    html_content = f"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{safe_page_title}</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}

        body {{
            font-family: 'Microsoft YaHei', Arial, sans-serif;
            background:
                radial-gradient(circle at top left, rgba(32, 178, 170, 0.18), transparent 28%),
                radial-gradient(circle at top right, rgba(255, 165, 0, 0.16), transparent 24%),
                linear-gradient(180deg, #f4f7fb 0%, #eef3f8 100%);
            padding: 24px;
            color: #1f2a37;
        }}

        .container {{
            width: 100%;
            background: rgba(255, 255, 255, 0.96);
            border: 1px solid rgba(148, 163, 184, 0.18);
            border-radius: 18px;
            box-shadow: 0 18px 50px rgba(15, 23, 42, 0.08);
            overflow: hidden;
        }}

        .header {{
            padding: 28px 32px 20px;
            background: linear-gradient(135deg, #0f766e 0%, #0f4c81 100%);
            color: #fff;
        }}

        .header h1 {{
            font-size: 26px;
            font-weight: 600;
            letter-spacing: 0.5px;
        }}

        .header p {{
            margin-top: 8px;
            font-size: 14px;
            opacity: 0.92;
        }}

        .toolbar {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
            padding: 16px 32px;
            border-bottom: 1px solid #e5e7eb;
            background: #f8fafc;
            flex-wrap: wrap;
        }}

        .summary {{
            font-size: 14px;
            color: #475569;
        }}

        .actions {{
            display: flex;
            gap: 12px;
            flex-wrap: wrap;
        }}

        .btn {{
            display: inline-flex;
            align-items: center;
            justify-content: center;
            padding: 10px 16px;
            border-radius: 999px;
            border: none;
            text-decoration: none;
            font-size: 14px;
            cursor: pointer;
            transition: transform 0.2s ease, box-shadow 0.2s ease, background 0.2s ease;
        }}

        .btn:hover {{
            transform: translateY(-1px);
        }}

        .btn-filter {{
            background: #0f766e;
            color: #fff;
            box-shadow: 0 10px 18px rgba(15, 118, 110, 0.2);
        }}

        .btn-download {{
            background: #e2e8f0;
            color: #0f172a;
        }}

        .btn-secondary {{
            background: #1d4ed8;
            color: #fff;
            box-shadow: 0 10px 18px rgba(29, 78, 216, 0.18);
        }}

        .content {{
            padding: 24px 24px 8px;
            overflow-x: auto;
        }}

        .table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 13px;
            background: #fff;
        }}

        .table th {{
            position: sticky;
            top: 0;
            z-index: 2;
            background: #134e4a;
            color: #fff;
            padding: 12px 10px;
            text-align: left;
            white-space: nowrap;
        }}

        .table td {{
            padding: 10px;
            border-bottom: 1px solid #e5e7eb;
            vertical-align: top;
            white-space: nowrap;
        }}

        .table tr:nth-child(even) {{
            background: #f8fafc;
        }}

        .table tr:hover {{
            background: #ecfeff;
        }}

        .gds-column {{
            white-space: normal !important;
            min-width: 320px;
            max-width: 520px;
            line-height: 1.6;
        }}

        .profit-negative {{
            color: red !important;
            font-weight: bold !important;
        }}

        .row-hidden {{
            display: none;
        }}

        .footer {{
            padding: 16px 32px 24px;
            font-size: 12px;
            color: #64748b;
        }}

        @media (max-width: 768px) {{
            body {{
                padding: 12px;
            }}

            .header,
            .toolbar,
            .footer {{
                padding-left: 16px;
                padding-right: 16px;
            }}

            .content {{
                padding: 16px 16px 8px;
            }}

            .header h1 {{
                font-size: 22px;
            }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>{safe_page_title}</h1>
            <p>当前文件：{safe_filename}</p>
        </div>

        <div class="toolbar">
            <div class="summary">显示前 {min(len(df), max_rows)} 行，当前共 {len(df.columns)} 列</div>
            <div class="actions">
                <button class="btn btn-filter" onclick="filterProfitRows(true)">需要人工介入的订单</button>
                <button class="btn btn-secondary" onclick="filterProfitRows(false)">查询所有订单</button>
                {download_button}
            </div>
        </div>

        <div class="content">
            {html_table}
        </div>

        <div class="footer">
            页面只展示前 {max_rows} 行数据，完整内容请下载原始 Excel 查看。
        </div>
    </div>

    <script>
        function filterProfitRows(onlyLossOrders) {{
            const table = document.querySelector('.table');
            if (!table) {{
                return;
            }}

            const headers = Array.from(table.querySelectorAll('th'));
            const profitColumnIndex = headers.findIndex((header) => header.textContent.trim() === '利润');
            const timeLimitColumnIndex = headers.findIndex((header) => header.textContent.trim() === '时限项');
            
            if (profitColumnIndex === -1 && timeLimitColumnIndex === -1) {{
                return;
            }}

            const bodyRows = table.querySelectorAll('tbody tr');
            bodyRows.forEach((row) => {{
                const cells = row.querySelectorAll('td');
                
                // 检查利润条件
                let shouldShowByProfit = true;
                if (onlyLossOrders && profitColumnIndex !== -1) {{
                    const profitCell = cells[profitColumnIndex];
                    if (profitCell) {{
                        const profitText = profitCell.textContent.trim().replace(/,/g, '');
                        const profitValue = Number(profitText);
                        shouldShowByProfit = !Number.isNaN(profitValue) && profitValue <= 0;
                    }} else {{
                        shouldShowByProfit = false;
                    }}
                }}
                
                // 检查列位时限性为空的条件
                let shouldShowByTimeLimit = true;
                if (onlyLossOrders && timeLimitColumnIndex !== -1) {{
                    const timeLimitCell = cells[timeLimitColumnIndex];
                    if (timeLimitCell) {{
                        const timeLimitText = timeLimitCell.textContent.trim();
                        shouldShowByTimeLimit = timeLimitText === '' || timeLimitText === null || timeLimitText === undefined;
                    }} else {{
                        shouldShowByTimeLimit = false;
                    }}
                }}
                
                // 如果只筛选亏损订单，则显示满足任一条件的行（利润<=0 或 列位时限性为空）
                const shouldShow = !onlyLossOrders || shouldShowByProfit || shouldShowByTimeLimit;
                row.classList.toggle('row-hidden', !shouldShow);
            }});
        }}

        document.addEventListener('DOMContentLoaded', function() {{
            const table = document.querySelector('.table');
            if (!table) {{
                return;
            }}

            const headers = table.querySelectorAll('th');
            let gdsColumnIndex = -1;
            let profitColumnIndex = -1;
            headers.forEach((header, index) => {{
                if (header.textContent.trim() === 'GDS查询返回') {{
                    gdsColumnIndex = index;
                }}
                if (header.textContent.trim() === '利润') {{
                    profitColumnIndex = index;
                }}
            }});

            const rows = table.querySelectorAll('tr');
            rows.forEach((row) => {{
                const cells = row.querySelectorAll('td');
                if (gdsColumnIndex !== -1 && cells[gdsColumnIndex]) {{
                    cells[gdsColumnIndex].classList.add('gds-column');
                }}
                if (profitColumnIndex !== -1 && cells[profitColumnIndex]) {{
                    const profitText = cells[profitColumnIndex].textContent.trim().replace(/,/g, '');
                    const profitValue = Number(profitText);
                    if (!Number.isNaN(profitValue) && profitValue <= 0) {{
                        cells[profitColumnIndex].classList.add('profit-negative');
                    }}
                }}
            }});
        }});
    </script>
</body>
</html>
    """

    return html_content, 200, {'Content-Type': 'text/html; charset=utf-8'}


@app.route('/check/allblue/wait_order', methods=['GET'])
def show_gds_price_query_home():
    """
    预览GDS价格查询Excel文件
    文件格式：gds_price_query_YYYY-MM-DD.xlsx
    参数: date - 日期，格式 YYYY-MM-DD，默认为当天
    """
    try:
        from datetime import datetime

        sheet = request.args.get('sheet', 0)
        max_rows = request.args.get('max_rows', 300)

        # 获取日期参数，如果未传则使用当天日期
        date = request.args.get('date')
        if not date:
            date = datetime.now().strftime("%Y-%m-%d")

        filename = f'gds_price_query_{date}.xlsx'
        file_path = os.path.join(
            os.path.dirname(__file__),
            'resource',
            'check_order',
            filename
        )

        logger.info(f"【首页预览GDS价格查询Excel】file_path={file_path}, date={date}, sheet={sheet}, max_rows={max_rows}")

        # 检查文件是否存在
        if not os.path.exists(file_path):
            return jsonify({'code': 404, 'message': f'文件不存在: {filename}'}), 200

        return render_excel_preview_page(
            file_path=file_path,
            filename=filename,
            page_title=f'GDS 价格查询数据 ({date})',
            max_rows=1000,
            sheet=sheet,
            download_url=f'/api/gds/price/query/download?date={date}'
        )
    except ImportError:
        logger.error("【首页预览GDS价格查询Excel】pandas库未安装")
        return jsonify({'code': 500, 'message': '服务器配置错误：缺少pandas库'}), 200
    except Exception as e:
        logger.error(f"【首页预览GDS价格查询Excel】异常: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return jsonify({'code': 500, 'message': f'首页加载失败: {str(e)}'}), 200


@app.route('/check/allblue/q_order_price', methods=['GET'])
def show_gds_q_order_price_home():
    """
    预览GDS Q订单价格Excel文件
    文件格式：gds_q_price_YYYY-MM-DD.xlsx
    参数: date - 日期，格式 YYYY-MM-DD，默认为当天
    """
    try:
        from datetime import datetime

        sheet = request.args.get('sheet', 0)
        max_rows = request.args.get('max_rows', 300)

        # 获取日期参数，如果未传则使用当天日期
        date = request.args.get('date')
        if not date:
            date = datetime.now().strftime("%Y-%m-%d")

        filename = f'gds_q_price_{date}.xlsx'

        file_path = os.path.join(
            os.path.dirname(__file__),
            'resource',
            'check_order',
            filename
        )

        logger.info(
            f"【首页预览GDS Q订单价格Excel】file_path={file_path}, date={date}, sheet={sheet}, max_rows={max_rows}")

        # 检查文件是否存在
        if not os.path.exists(file_path):
            return jsonify({'code': 404, 'message': f'文件不存在: {filename}'}), 200

        return render_excel_preview_page(
            file_path=file_path,
            filename=filename,
            page_title=f'GDS Q订单价格数据 ({date})',
            max_rows=max_rows,
            sheet=sheet,
            download_url=f'/api/gds/q_order_price/download?date={date}'
        )
    except ImportError:
        logger.error("【首页预览GDS Q订单价格Excel】pandas库未安装")
        return jsonify({'code': 500, 'message': '服务器配置错误：缺少pandas库'}), 200
    except Exception as e:
        logger.error(f"【首页预览GDS Q订单价格Excel】异常: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return jsonify({'code': 500, 'message': f'首页加载失败: {str(e)}'}), 200


@app.route('/api/gds/q_order_price/download', methods=['GET'])
def download_gds_q_order_price_excel():
    """
    下载指定日期的GDS Q订单价格Excel文件
    参数: date - 日期，格式 YYYY-MM-DD，默认为当天
    """
    try:
        from datetime import datetime

        # 获取日期参数，默认为当天
        date = request.args.get('date')
        if not date:
            date = datetime.now().strftime("%Y-%m-%d")

        filename = f'gds_q_price_{date}.xlsx'
        file_path = os.path.join(
            os.path.dirname(__file__),
            'resource',
            'check_order',
            filename
        )

        if not os.path.exists(file_path):
            return jsonify({'code': 404, 'message': f'文件不存在: {filename}'}), 200

        logger.info(f"【下载GDS Q订单价格Excel】文件名: {filename}")

        return send_file(
            file_path,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=filename
        )
    except Exception as e:
        logger.error(f"【下载GDS Q订单价格Excel】异常: {str(e)}")
        return jsonify({'code': 500, 'message': f'下载失败: {str(e)}'}), 200


@app.route('/api/gds/price/query/download', methods=['GET'])
def download_gds_price_query_excel():
    """
    下载指定日期的GDS价格查询Excel文件
    参数: date - 日期，格式 YYYY-MM-DD，默认为当天
    """
    try:
        from datetime import datetime

        # 获取日期参数，默认为当天
        date = request.args.get('date')
        if not date:
            date = datetime.now().strftime("%Y-%m-%d")

        filename = f'gds_price_query_{date}.xlsx'
        file_path = os.path.join(
            os.path.dirname(__file__),
            'resource',
            'check_order',
            filename
        )

        if not os.path.exists(file_path):
            return jsonify({'code': 404, 'message': f'文件不存在: {filename}'}), 200

        logger.info(f"【下载GDS价格查询Excel】文件名: {filename}")

        return send_file(
            file_path,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=filename
        )
    except Exception as e:
        logger.error(f"【下载GDS价格查询Excel】异常: {str(e)}")
        return jsonify({'code': 500, 'message': f'下载失败: {str(e)}'}), 200


@app.route('/api/manual_task/excel/download', methods=['GET'])
def download_manual_task_excel():
    """
    下载指定的废旧出新订单Excel文件
    参数: filename - 文件名
    """
    try:
        filename = request.args.get('filename')
        if not filename:
            return jsonify({'code': 400, 'message': '缺少filename参数'}), 200

        # 安全检查：防止路径遍历攻击
        if '..' in filename or '/' in filename or '\\' in filename:
            return jsonify({'code': 400, 'message': '非法的文件名'}), 200

        if not filename.endswith('.xlsx'):
            return jsonify({'code': 400, 'message': '只支持xlsx文件'}), 200

        out_dir = os.path.join(os.path.dirname(__file__), 'out')
        file_path = os.path.join(out_dir, filename)

        # 检查文件是否存在
        if not os.path.exists(file_path):
            return jsonify({'code': 404, 'message': '文件不存在'}), 200

        logger.info(f"【下载Excel文件】文件名: {filename}")

        # 发送文件
        return send_file(
            file_path,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=filename
        )
    except Exception as e:
        logger.error(f"【下载Excel文件】异常: {str(e)}")
        return jsonify({'code': 500, 'message': f'下载失败: {str(e)}'}), 200


@app.route('/api/manual_task/excel/view', methods=['GET'])
def view_manual_task_excel():
    """
    在线查看Excel文件（返回文件流，浏览器会尝试打开）
    参数: filename - 文件名
    """
    try:
        filename = request.args.get('filename')
        if not filename:
            return jsonify({'code': 400, 'message': '缺少filename参数'}), 200

        # 安全检查：防止路径遍历攻击
        if '..' in filename or '/' in filename or '\\' in filename:
            return jsonify({'code': 400, 'message': '非法的文件名'}), 200

        if not filename.endswith('.xlsx'):
            return jsonify({'code': 400, 'message': '只支持xlsx文件'}), 200

        out_dir = os.path.join(os.path.dirname(__file__), 'out')
        file_path = os.path.join(out_dir, filename)

        # 检查文件是否存在
        if not os.path.exists(file_path):
            return jsonify({'code': 404, 'message': '文件不存在'}), 200

        logger.info(f"【查看Excel文件】文件名: {filename}")

        # 创建响应对象，设置正确的头部以尝试在浏览器中打开
        from flask import make_response
        response = make_response(send_file(
            file_path,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=False
        ))

        # 设置Content-Disposition为inline，告诉浏览器尝试内联显示
        response.headers['Content-Disposition'] = f'inline; filename="{filename}"'
        # 添加额外的头部以提高兼容性
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Cache-Control'] = 'no-cache'

        return response
    except Exception as e:
        logger.error(f"【查看Excel文件】异常: {str(e)}")
        return jsonify({'code': 500, 'message': f'查看失败: {str(e)}'}), 200


# 将 '2026-04' 格式的月份转换为开始日期和结束日期
def convert_month_to_dates(month_str):
    """
    将 'YYYY-MM' 格式的月份字符串转换为该月的开始日期和结束日期

    Args:
        month_str: 格式为 'YYYY-MM' 的字符串，如 '2026-04'

    Returns:
        tuple: (begin_date, end_date) 格式为 'YYYY-MM-DD' 的字符串
    """
    # 解析年月
    year_month = datetime.strptime(month_str, '%Y-%m')

    # 获取该月第一天
    begin_date = year_month.replace(day=1).strftime('%Y-%m-%d %H:%M:%S')

    # 获取该月最后一天
    last_day = calendar.monthrange(year_month.year, year_month.month)[1]
    end_date = year_month.replace(day=last_day).strftime('%Y-%m-%d %H:%M:%S')

    return begin_date, end_date


@app.route('/api/get/withdraw/log', methods=['GET'])
def get_withdraw_log():
    platform = request.args.get('platform')
    download_month = request.args.get('download_month')
    cid = request.args.get('cid')
    begin_date, end_date = convert_month_to_dates(download_month)

    logger.info(f"【下载提现日志】平台： {platform},月份：{download_month},cid:{cid}")
    try:
        if platform == "yilvxing":
            ylx = YlxMain(cid=cid, begin_date=begin_date, end_date=end_date)
            ret_data = ylx.run()
        elif platform == "xiecheng":
            xc = XcMain(cid=cid, begin_date=begin_date, end_date=end_date)
            ret_data = xc.run()
        elif platform == "qunar":
            qunar = QunarMain(cid=cid, begin_date=begin_date, end_date=end_date)
            ret_data = qunar.run()
        elif platform == "8000yi":
            ehousand = EhousandMain(cid=cid, begin_date=begin_date, end_date=end_date)
            ret_data = ehousand.run()
        elif platform == "jintong":
            jt = JtMain(cid=cid, begin_date=begin_date, end_date=end_date)
            ret_data = jt.run()
        elif platform == "tongcheng":
            tc = TcMain(cid=cid, begin_date=begin_date, end_date=end_date)
            ret_data = tc.run()
        elif platform == "alipay":
            al = ALMain(cid=cid, begin_date=begin_date, end_date=end_date)
            ret_data = al.run()

        if ret_data:
            return jsonify({'code': 0, 'message': '下载成功', 'data': ret_data}), 200
        else:
            return jsonify({'code': 500, 'message': '下载失败'}), 200

    except Exception as e:
        logger.error(f"【下载提现日志异常】平台：{platform}，cid：{cid}")
        return jsonify({'code': 500, 'message': f'下载失败：{str(e)}'}), 200


# @app.route('/api/tx_slider/get_ticket', methods=['GET'])
# def get_tx_slider():
#     aid = request.args.get('aid', '2000000008')
#     referer = request.args.get('referer', 'https://007.qq.com/')
#     tdc_path = request.args.get('tdc_path', '')
#     logger.info(f"【获取TX滑块票据】aid: {aid}, referer: {referer}, tdc_path: {tdc_path}")
#
#     try:
#         from tx_slider_go import solve_once
#
#         result = solve_once(aid, referer, tdc_path)
#
#         return jsonify({'code': 0, 'message': 'success', 'data': result}), 200
#
#     except requests.exceptions.HTTPError as e:
#         if e.response.status_code == 403:
#             logger.error(f"【获取TX滑块票据】访问被拒绝: {str(e)}")
#             return jsonify({'code': 403, 'message': f'访问被拒绝，该aid({aid})可能未授权或referer不正确'}), 200
#         logger.error(f"【获取TX滑块票据】HTTP错误: {str(e)}")
#         return jsonify({'code': 500, 'message': f'HTTP请求失败: {str(e)}'}), 200
#     except Exception as e:
#         logger.error(f"【获取TX滑块票据】异常: {str(e)}")
#         return jsonify({'code': 500, 'message': f'获取票据失败: {str(e)}'}), 200


@app.route('/api/manual_task/check_again', methods=['GET'])
def check_again_manual_task():
    task_id = request.args.get('taskId')
    logger.info(f"【重新检查】任务ID: {task_id}")
    if task_id is None:
        return jsonify({'code': 400, 'message': '缺少taskId参数'}), 200

    try:
        manual_task_auto(task_id)
    except Exception as e:
        logger.error(f"【重新检查】异常: {str(e)}")
        return jsonify({'code': 500, 'message': f'重新检查失败: {str(e)}'}), 200

    return jsonify({'code': 0, 'message': '重新检查成功'}), 200


@app.route('/api/manual_task/excel/preview', methods=['GET'])
def preview_manual_task_excel():
    """
    在浏览器中预览Excel内容为HTML表格
    参数: 
        filename - 文件名
        sheet - 工作表名称或索引（可选，默认第一个）
        max_rows - 最大显示行数（可选，默认100）
    """
    try:
        import pandas as pd

        filename = request.args.get('filename')
        if not filename:
            return jsonify({'code': 400, 'message': '缺少filename参数'}), 200

        # 安全检查
        if '..' in filename or '/' in filename or '\\' in filename:
            return jsonify({'code': 400, 'message': '非法的文件名'}), 200

        if not filename.endswith('.xlsx'):
            return jsonify({'code': 400, 'message': '只支持xlsx文件'}), 200

        sheet = request.args.get('sheet', 0)  # 默认第一个工作表
        max_rows = int(request.args.get('max_rows', 100))  # 默认最多100行

        out_dir = os.path.join(os.path.dirname(__file__), 'out')
        file_path = os.path.join(out_dir, filename)

        # 检查文件是否存在
        if not os.path.exists(file_path):
            return jsonify({'code': 404, 'message': '文件不存在'}), 200

        logger.info(f"【预览Excel文件】文件名: {filename}, 工作表: {sheet}, 最大行数: {max_rows}")

        # 读取Excel文件
        try:
            # 尝试读取指定的工作表
            df = pd.read_excel(file_path, sheet_name=sheet, nrows=max_rows)
        except Exception as e:
            # 如果指定工作表失败，尝试读取第一个工作表
            df = pd.read_excel(file_path, sheet_name=0, nrows=max_rows)

        # 调整列顺序：将"备注"列放到最后
        if '备注' in df.columns:
            # 获取所有列名，移除"备注"
            cols = [col for col in df.columns if col != '备注']
            # 将"备注"添加到最后
            cols.append('备注')
            # 重新排列DataFrame的列
            df = df[cols]
            logger.info(f"【预览Excel文件】已将'备注'列移到最后")

        # 处理"GDS查询返回"列的换行符，将其转换为HTML换行标签
        if 'GDS查询返回' in df.columns or "备注" in df.columns:
            df['GDS查询返回'] = df['GDS查询返回'].apply(
                lambda x: str(x).replace('\n', '<br>') if pd.notna(x) else ''
            )

            df['备注'] = df['备注'].apply(
                lambda x: str(x).replace('\n', '<br>') if pd.notna(x) else ''
            )
            logger.info(f"【预览Excel文件】已处理'GDS查询返回'列的换行符")

        # 将DataFrame转换为HTML表格，允许HTML内容渲染
        html_table = df.to_html(
            index=False,
            classes='table table-striped table-bordered',
            na_rep='',
            justify='left',
            escape=False  # 不转义HTML字符，允许<br>标签生效
        )

        # 构建完整的HTML页面
        html_content = f"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Excel预览 - {filename}</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        
        body {{
            font-family: 'Microsoft YaHei', Arial, sans-serif;
            background: #f5f5f5;
            padding: 20px;
        }}
        
        .container {{
            max-width: 100%;
            margin: 0 auto;
            background: white;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            overflow: hidden;
        }}
        
        .header {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 20px 30px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}
        
        .header h1 {{
            font-size: 20px;
            font-weight: normal;
        }}
        
        .header .info {{
            font-size: 13px;
            opacity: 0.9;
        }}
        
        .toolbar {{
            padding: 15px 30px;
            background: #f8f9fa;
            border-bottom: 1px solid #dee2e6;
            display: flex;
            gap: 10px;
        }}
        
        .btn {{
            padding: 8px 16px;
            border: none;
            border-radius: 4px;
            cursor: pointer;
            font-size: 13px;
            text-decoration: none;
            display: inline-block;
            transition: all 0.3s;
        }}
        
        .btn-download {{
            background: #007bff;
            color: white;
        }}
        
        .btn-download:hover {{
            background: #0056b3;
        }}
        
        .content {{
            padding: 20px 30px;
            overflow-x: auto;
        }}
        
        .table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 13px;
        }}
        
        .table th {{
            background: #667eea;
            color: white;
            padding: 12px 8px;
            text-align: left;
            font-weight: 600;
            white-space: nowrap;
            position: sticky;
            top: 0;
        }}
        
        .table td {{
            padding: 10px 8px;
            border-bottom: 1px solid #dee2e6;
            white-space: nowrap;
        }}
        
        .table tr:hover {{
            background: #f8f9fa;
        }}
        
        .table tr:nth-child(even) {{
            background: #f8f9fa;
        }}
        
        .footer {{
            padding: 15px 30px;
            background: #f8f9fa;
            border-top: 1px solid #dee2e6;
            font-size: 12px;
            color: #6c757d;
            text-align: center;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📊 {filename}</h1>
            <div class="info">
                显示前 {min(len(df), max_rows)} 行数据 | 共 {len(df.columns)} 列
            </div>
        </div>
        
        <div class="toolbar">
            <a href="/api/manual_task/excel/download?filename={filename}" class="btn btn-download">
                ⬇️ 下载完整文件
            </a>
        </div>
        
        <div class="content">
            {html_table}
        </div>
        
        <div class="footer">
            提示：此页面仅显示前 {max_rows} 行数据，请下载完整文件查看全部内容
        </div>
    </div>
    
    <script>
        // 页面加载完成后，为"GDS查询返回"列添加样式类
        document.addEventListener('DOMContentLoaded', function() {{
            const table = document.querySelector('.table');
            if (table) {{
                const headers = table.querySelectorAll('th');
                let gdsColumnIndex = -1;
                
                // 查找"GDS查询返回"列的索引
                headers.forEach((header, index) => {{
                    if (header.textContent.trim() === 'GDS查询返回') {{
                        gdsColumnIndex = index;
                    }}
                }});
                
                // 如果找到该列，为所有单元格添加样式类
                if (gdsColumnIndex !== -1) {{
                    const rows = table.querySelectorAll('tr');
                    rows.forEach(row => {{
                        const cells = row.querySelectorAll('td');
                        if (cells[gdsColumnIndex]) {{
                            cells[gdsColumnIndex].classList.add('gds-column');
                        }}
                    }});
                    console.log('已为GDS查询返回列添加换行样式');
                }}
            }}
        }});
    </script>
</body>
</html>
        """

        return html_content, 200, {'Content-Type': 'text/html; charset=utf-8'}

    except ImportError:
        logger.error("【预览Excel文件】pandas库未安装")
        return jsonify({'code': 500, 'message': '服务器配置错误：缺少pandas库'}), 200
    except Exception as e:
        logger.error(f"【预览Excel文件】异常: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return jsonify({'code': 500, 'message': f'预览失败: {str(e)}'}), 200


###处理查询出来的退票订单数据
def handle_refund_order_list(page_number, query_result, user_token):
    order_list = query_result.get("data", {}).get("orders", [])

    ##航司配置的数据信息  航司对应的不可退税项，以及豁免码信息  pcc_tkt_date_range 出票日期范围 <=2026-02-28   dead_line_date_range 旅行日期范围 <=2026-04-15
    carrier_config_data_info = {
        "EY": {
            "not_refund_tax_list": ["XL", "Q7", "S4", "E3", "N9", "O7", "L8", "YL"],
            "exemption_code": "CW0052026MIDDL",
            "remark_data": "CW005-2026 MIddle East situation",
            "pcc_tkt_date_range": "<=2026-02-28",
            "dead_line_date": "<=2026-05-15"
        },
        "QR": {
            "not_refund_tax_list": ["E3", "S4", "6H", "O7"],
            "exemption_code": {"HNH": "COMMQ157", "": "INVOL"},
            "remark_data": "INVOL RFD JWC Security Situation",
            "pcc_tkt_date_range": "<=2026-04-30",
            "dead_line_date": "2026-02-28<=2026-06-15"
        },
        "KU": {
            "not_refund_tax_list": ["E3", "S4", "O7"],
            "exemption_code": "RY38",
            "remark_data": "INVOL KUWAIT APT CLOSURES",
            "pcc_tkt_date_range": "",
            "dead_line_date": "2026-02-28<=2026-04-30"
        },
        "GF": {
            "not_refund_tax_list": ["DU", "DV", "OC", "OA", "OB", "OD", "OE", "S4", "E3", "O7"],
            "exemption_code": "",
            "remark_data": "OSI GF AUTHORISED REFUND DUE TO CLOSURE OF BAHRAIN AIRSPACE",
            "pcc_tkt_date_range": "<=2026-03-11",
            "dead_line_date": "2026-02-28<=2026-04-15"
        },
        "EK": {
            "not_refund_tax_list": ["E3", "S4", "O7"],
            "exemption_code": "INVOLRefund",
            "remark_data": "",
            "pcc_tkt_date_range": "",
            "dead_line_date": "2026-02-28<=2026-05-31"
        }
    }

    pcc_print_config_data_info = {
        "1G": {"print_config": {"19P7": ["HMLMB65DCADA"], "282Q": ["HMLMB64555DA", "HMOMB667B1-U"]}},
        "1S": {"print_config": {"L47J": ["W*AT*ETKT*", "DSIV04DA74", "PTR/04DA75"],
                                "05XI": ["W*TC*ETKT", "DSIVACB5F2", "PTR/ACB690"],
                                "P65J": ["SI*", "PPS1"]}}

    }

    ##不支持的供应商
    # "nanhwa-nz3-g", "Polani-7Z2I-G", "UKBelair-3I5X-G", "INbelair-64FU-G"
    ##支持gds退票的供应商
    supper_refund_provider_name = ["USVoyzt-P65J-S", "USVoyzt-8P5T-G", "USVoyzt-ORD1S2459-A", "HM-USVoyzt-Y42K-S",
                                   "VOYZT-USVoyzt-7H3O-G", "ssvyzt", "CAVoyzt-8DE7-G", "HM-CAVoyzt -8KHI-S", "voyzt",
                                   "VOYZT-CAVoyzt-8DJ0-G", "CAVoyzt-YTOC42414-A", "LKVoyzt-CMBVS31VT-A",
                                   "LKVoyzt-89V8-G", "LKVoyzt-4RBL-S", "UKVoyzt-74XW-G", "UKVoyzt-8RUL-S",
                                   "SGVoyzt-7J61-G", "Richmond-73IF-G", "Richmond-KA4J-S", "Richmond-TPEW123IL-A",
                                   "ss05xi", "ssl47j1", "ssl47j2", "ssl47j3", "CAMondee-19P7-G", "USMondee-282Q-G",
                                   "ss97ojph", "ss97ojhk", "ss97oj", "ARK-V2X8-S-PH-MNL", "ARK-64BM-G-PHP",
                                   "ARK-64BM-G-USD", "JPTONGCHENG-HF7L-S", "JPTONGCHENG-TYOHW2122-A",
                                   "USTONGCHENG-2JO-G", "USTONGCHENG-1IPL-S", "USTONGCHENG-LAX1S24I9-A",
                                   "IWOFLY-M2GK-S", "IWOFLY-2384-A", "IWOFLY-7S7Y-G", "IWOFLY-MADI128FY-A",
                                   "ES-Skytours-3H3-G", "ES-Skytours-N9LL-S", "ES-Skytour-ALVI128AB-A",
                                   "DE-Skytour-BERL12432-A,", "DE-Skytours-N9JL-S", "DE-Skytours-7B6Z-G",
                                   "Myrealtrip-SELK138F2-A", "Myrealtrip-6OEL-S", "Myrealtrip-3F42-G",
                                   "Myrealtrip-SELK138D7-A", "HKSINO-7ABL-S", "HKSINO-HKGH228HI-A", "HKSINO-83YU-G",
                                   "HNH-BB7D-S", "HNH-GG2K-S", "HNH-7X7J-G", "JPTSD-332N-G", "JPTSD-OX8L-S",
                                   "JPTSD-TYOJA28GV-A", "Tidesquare-P48K-S", "Tidesquare-38XE-A", "Tidesquare-3Z27-G",
                                   "ABC-86Z1-G", "ABC-YYZC42427-A", "Interpark-SELK138G7-A", "CTG-SYDA828NP-A",
                                   "Aviatour-5TG6-G", "TRBilet-36DD-G", "Travelmedia-M6ML-S", "Travelmedia-3S0I-G",
                                   "KHFUT-6M7G-G", "KHFUT-PNHKB265W-A", "THFUT-32TV-G", "THFUT-BKKOK21BA-A",
                                   "WHYPAYMORE-33FX-G", "Mayf-Q5AJ-S", "Voyzt-4HBI-S", "USCTS-L47J-S", "ARK-97OJ-S",
                                   "ARK-97OJ-S-PH", "ABC-5S0L-S", "USMondee-CTS-NYCM02109-A", "Hanatour-868E-G",
                                   "Hanatour-SELK138H7-A", "UKVoyzt-LONU121DK-A", "SE-Skytours-7R53-G"]

    # 统计字典：按 GDS 类型和航司分组统计处理成功的数量
    # 结构：{gds_type: {carrier: count}}
    gds_success_stats = {}

    # 失败原因统计
    failure_reasons = {}
    # 总查询订单数（去重后的子单数量）
    total_queried_orders = 0
    # 需要人工处理的票号列表
    manual_process_tickets = []

    for number, order in enumerate(order_list):
        try:
            ##是否刷新过客票状态
            is_refund_order_status = False
            logger.info("-----------------------------------------------\n")
            carrier = order.get("validatingCarrier", "")
            child_order_number = order.get("orderBaseInfo", {}).get("orderNumber", "")
            ticket_coupon_info_array = order.get("ticketCouponInfo", [])
            if ticket_coupon_info_array is None:
                logger.error(
                    f"【查询退票子单】第：{page_number}页，开票航司：{carrier}，获取订单退票数据失败！！！")
                # 统计失败原因
                reason = "获取订单退票数据失败"
                if reason not in failure_reasons:
                    failure_reasons[reason] = {'count': 0, 'tickets': []}
                failure_reasons[reason]['count'] += 1
                continue

            # 累加总查询订单数
            total_queried_orders += len(ticket_coupon_info_array)

            logger.info(
                f"【查询退票子单】第：{page_number}页，第：{number + 1}条记录，开票航司：{carrier}，child_order_number：{child_order_number}！！")

            carrier_config_info = carrier_config_data_info.get(carrier, {})
            if carrier_config_info == "" or carrier_config_info == {}:
                logger.error(
                    f"【查询退票子单】第：{page_number}页，第：{number + 1}条记录，开票航司：{carrier}，不存在航司配置。不支持自动退票！！！")
                # 统计失败原因
                reason = f"航司{carrier}无配置"
                if reason not in failure_reasons:
                    failure_reasons[reason] = {'count': 0, 'tickets': []}
                failure_reasons[reason]['count'] += 1
                continue

            ##刷新客票状态之前获取到的订单状态。
            if ticket_coupon_info_array and len(ticket_coupon_info_array) > 0:
                ##一个订单的多个退票子单
                for index, ticket_coupon_info in enumerate(ticket_coupon_info_array):
                    provider_alias = order.get("orderBaseInfo", {}).get("providerRefInfo", {}).get("providerAlias", "")

                    if provider_alias.lower() not in [name.lower() for name in supper_refund_provider_name]:
                        logger.error(f"当前供应商：{provider_alias}，没有退票的实操权限！！！！！")
                        # 统计失败原因
                        reason = "供应商无权限"
                        if reason not in failure_reasons:
                            failure_reasons[reason] = {'count': 0, 'tickets': []}
                        failure_reasons[reason]['count'] += 1
                        continue

                    is_use = False
                    coupon_status = ""
                    coupon_info_list = ticket_coupon_info.get("couponInfo", [])
                    if coupon_info_list and len(coupon_info_list) > 0:
                        for coupon_info in coupon_info_list:
                            coupon_status = coupon_info.get("couponStatus", "")
                            if coupon_status == "USED" or coupon_status == "EXCHANGED" or coupon_status == "SUSPENDED" or coupon_status == "REFUND":
                                is_use = True
                                break
                    ticket_number = ticket_coupon_info.get("ticketNumber", "")
                    if is_use:
                        logger.error(
                            f"【查询退票子单】第：{page_number}页，第：{number + 1}条记录，子单号索引：{index + 1}，开票航司：{carrier}，退票子单的票号：{ticket_number}，退票子单的退票状态：{coupon_status}，已使用，不处理！！！")
                        # 统计失败原因
                        reason = "部分已使用"
                        if reason not in failure_reasons:
                            failure_reasons[reason] = {'count': 0, 'tickets': []}
                        failure_reasons[reason]['count'] += 1
                        failure_reasons[reason]['tickets'].append(ticket_number)
                        continue

                    ##当前订单没有刷新过客票状态
                    ret_order_status_json = {}
                    if not is_refund_order_status:

                        logger.info(
                            f"【查询退票子单】第：{page_number}页，第：{number + 1}条记录，子单号索引：{index + 1}，开票航司：{carrier}，退票子单的票号：{ticket_number}，查询客票状态！！！！")
                        ret_order_status_json = update_refund_order_ticket_status(use_token=user_token,
                                                                                  child_order_number=child_order_number)
                        if ret_order_status_json is None:
                            logger.error("【查询退票子单】查询退票子单失败！！！！")
                            # 统计失败原因
                            reason = "查询客票状态失败"
                            if reason not in failure_reasons:
                                failure_reasons[reason] = {'count': 0, 'tickets': []}
                            failure_reasons[reason]['count'] += 1
                            failure_reasons[reason]['tickets'].append(ticket_number)
                            continue

                        if ret_order_status_json.get("code") != 10000:
                            logger.error(
                                f"【查询退票子单】第：{page_number}页，开票航司：{carrier}，获取退票订单状态失败！！！")
                            # 统计失败原因
                            reason = "获取订单状态失败"
                            if reason not in failure_reasons:
                                failure_reasons[reason] = {'count': 0, 'tickets': []}
                            failure_reasons[reason]['count'] += 1
                            failure_reasons[reason]['tickets'].append(ticket_number)
                            continue
                        is_refund_order_status = True

                    refund_way = ""
                    passenger_refund_infos = order.get("passengerRefundInfos", [])
                    if passenger_refund_infos and len(passenger_refund_infos) > 0:
                        refund_way = passenger_refund_infos[index].get("refundWay", {}).get("type", "")

                    # refund_ticket_number = passenger_refund_infos[index].get("tktInfo", {}).get("tktNumbers", [])[0]

                    ##行程
                    segments = passenger_refund_infos[index].get("segments", [])
                    ##[{"dep_code": "DEL", "arr_code": "KWI", "flight_no": "384", "airline": "KU"},
                    ##{"dep_code": "KWI", "arr_code": "CAI", "flight_no": "545", "airline": "KU"}]
                    flight_array = []
                    for segment in segments:
                        flight_number = segment.get("flightNumber", "")
                        dep_air_port = segment.get("depAirport", "")
                        arr_air_port = segment.get("arrAirport", "")
                        airline = flight_number[:2]
                        flight_no = flight_number[2:]
                        flight_array.append({"dep_code": dep_air_port, "arr_code": arr_air_port, "flight_no": flight_no,
                                             "airline": airline})

                    ##刷新后的客票状态
                    refund_ticket_coupon_info_array = ret_order_status_json.get("data", {}).get("ticketCouponInfo", [])
                    child_coupon_status = ""
                    ##刷新后判断当前订单有没有被使用过
                    refund_is_use = False
                    for refund_ticket_coupon_info in refund_ticket_coupon_info_array:
                        refund_ticket_number = refund_ticket_coupon_info.get("ticketNumber", "")
                        if refund_ticket_number == ticket_number:
                            couponInfo_array = refund_ticket_coupon_info.get("couponInfo", [])
                            for couponInfo in couponInfo_array:
                                child_coupon_status = couponInfo.get("couponStatus", "")
                                if child_coupon_status == "USED" or child_coupon_status == "EXCHANGED" or child_coupon_status == "SUSPENDED" or child_coupon_status == "REFUND":
                                    refund_is_use = True
                                    break

                    if refund_is_use:
                        logger.error(
                            f"【查询退票子单】第：{page_number}页，开票航司：{carrier}，票号：{ticket_number}，票号状态：{child_coupon_status}，刷新订单后，发现已经有行程被使用过，请手动处理！！！！")
                        # 统计失败原因
                        reason = "刷新后客票已使用"
                        failure_reasons[reason] = failure_reasons.get(reason, 0) + 1
                        continue

                    dead_line = order.get("orderBaseInfo", {}).get("deadLine", "")
                    pcc_tkt_time = order.get("pccTktTime", "")
                    mark_rule_conditions = order.get("mark", {}).get("markRuleConditions")

                    pnr = order.get("orderBaseInfo", {}).get("providerRefInfo", {}).get("pnrs", [])[0]

                    package_number = order.get("orderBaseInfo", {}).get("bundleRefInfo", {}).get("packageNumber", "")

                    logger.info(
                        f"【查询退票子单】第：{page_number}页，开票航司：{carrier}，pnr:{pnr},票号：{ticket_number}，票号状态：{child_coupon_status}，起飞时间：{dead_line}"
                        f"，出票时间：{pcc_tkt_time}，供应商：{provider_alias}，打标：{mark_rule_conditions},退票方式：{refund_way}。是否被使用：{is_use}。packageNumber={package_number}")
                    if refund_way != "RW_GDS":
                        logger.error(
                            f"【查询退票子单】第：{page_number}页，开票航司：{carrier}，pnr:{pnr},票号：{ticket_number}，退票方式不是 GDS。{refund_way}请手动处理！！！！")
                        # 统计失败原因
                        reason = "非 GDS 退票方式"
                        failure_reasons[reason] = failure_reasons.get(reason, 0) + 1
                        continue

                    split_provider_array = provider_alias.split("-")
                    if len(split_provider_array) < 3:
                        logger.error(
                            f"【查询退票子单】第：{page_number}页，开票航司：{carrier}，pnr:{pnr},票号：{ticket_number}，供应商名称{provider_alias}拆分失败请手动处理！！！！")
                        # 统计失败原因
                        reason = "供应商名称解析失败"
                        failure_reasons[reason] = failure_reasons.get(reason, 0) + 1
                        continue

                    # 兼容3位和4位的供应商名称格式
                    if len(split_provider_array) == 3:
                        # 3位格式：供应商-PCC-GDS
                        pcc_config = split_provider_array[1]
                        gds_type = split_provider_array[2].upper()
                        provider_name_first = split_provider_array[0]
                    elif len(split_provider_array) == 4:
                        # 4位格式：国家-供应商-PCC-GDS
                        pcc_config = split_provider_array[2]
                        gds_type = split_provider_array[3].upper()
                        provider_name_first = split_provider_array[1]
                    else:
                        logger.error(
                            f"【查询退票子单】第：{page_number}页，开票航司：{carrier}，pnr:{pnr},票号：{ticket_number}，供应商名称{provider_alias}格式异常请手动处理！！！！")
                        # 统计失败原因
                        reason = "供应商名称格式异常"
                        failure_reasons[reason] = failure_reasons.get(reason, 0) + 1
                        continue

                    ###自动退票
                    is_commit_success, returned_ticket_number = auto_gds_refund(carrier, ticket_number, pnr,
                                                                                pcc_tkt_time, dead_line,
                                                                                package_number
                                                                                , pcc_config, gds_type,
                                                                                provider_name_first,
                                                                                pcc_print_config_data_info,
                                                                                carrier_config_data_info, user_token,
                                                                                child_order_number, flight_array)

                    # 统计处理成功的数量（按 GDS 类型和航司分组）
                    if is_commit_success:
                        if gds_type not in gds_success_stats:
                            gds_success_stats[gds_type] = {}
                        if carrier not in gds_success_stats[gds_type]:
                            gds_success_stats[gds_type][carrier] = {'count': 0, 'tickets': []}
                        gds_success_stats[gds_type][carrier]['count'] += 1
                        if returned_ticket_number:
                            gds_success_stats[gds_type][carrier]['tickets'].append(returned_ticket_number)
                    else:
                        # 如果需要人工处理，记录票号
                        if returned_ticket_number:
                            manual_process_tickets.append(returned_ticket_number)
                            # 统计需要人工处理的原因
                            reason = "GDS系统查询不到金额（人工处理）"
                            if reason not in failure_reasons:
                                failure_reasons[reason] = {'count': 0, 'tickets': []}
                            failure_reasons[reason]['count'] += 1
                            failure_reasons[reason]['tickets'].append(returned_ticket_number)


        except Exception as e:
            logger.error(f"【查询退票子单】第：{page_number}页，解析数据异常：{e}")
            # 统计失败原因
            reason = "程序异常"
            failure_reasons[reason] = failure_reasons.get(reason, 0) + 1

    # 返回统计数据
    return gds_success_stats, total_queried_orders, failure_reasons


def export_gds_stats_to_excel(gds_success_stats, total_queried_orders=0, failure_reasons=None):
    """
    导出GDS退票处理统计数据到Excel
    
    参数:
        gds_success_stats: GDS成功统计字典
        total_queried_orders: 总查询订单数
        failure_reasons: 失败原因统计字典
    """
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
        from datetime import datetime

        # 创建工作簿
        wb = Workbook()
        ws = wb.active
        ws.title = "GDS退票处理统计"

        # 定义样式
        header_fill_blue = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        header_fill_green = PatternFill(start_color="70AD47", end_color="70AD47", fill_type="solid")
        header_font_white = Font(bold=True, size=11, color="FFFFFF")
        center_alignment = Alignment(horizontal="center", vertical="center")
        thin_border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )

        # 收集所有成功的票号
        all_success_tickets = []
        if gds_success_stats:
            for gds_type, carriers in gds_success_stats.items():
                for carrier, data in carriers.items():
                    if isinstance(data, dict):
                        all_success_tickets.extend(data.get('tickets', []))
        # 去重保持顺序
        all_success_tickets = list(dict.fromkeys(all_success_tickets))

        # 定义需要处理的失败原因类型
        reason_types = [
            ("部分已使用", "部分已使用（票号）"),
            ("查询客票状态失败", "查询客票状态失败（票号）"),
            ("GDS系统查询不到金额（人工处理）", "GDS系统查询不到金额（票号）")
        ]

        # 准备数据
        max_rows = len(all_success_tickets) if all_success_tickets else 0
        reason_data = {}

        for reason_key, header_name in reason_types:
            tickets = []
            if failure_reasons and reason_key in failure_reasons:
                data = failure_reasons[reason_key]
                if isinstance(data, dict) and 'tickets' in data:
                    tickets = list(dict.fromkeys(data['tickets']))  # 去重保持顺序
            reason_data[reason_key] = tickets
            max_rows = max(max_rows, len(tickets))

        # 如果没有数据，至少显示一行
        max_rows = max(max_rows, 1)

        # 写入标题行 - 成功订单列（绿色）
        headers = ["处理成功（票号）", "处理人", "处理状态", "备注"]
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = header_font_white
            cell.fill = header_fill_green
            cell.alignment = center_alignment
            cell.border = thin_border

        # 写入标题行 - 失败原因列（蓝色）
        col_offset = 5
        for reason_key, header_name in reason_types:
            headers = [header_name, "处理人", "处理状态", "备注"]
            for i, header in enumerate(headers):
                cell = ws.cell(row=1, column=col_offset + i, value=header)
                cell.font = header_font_white
                cell.fill = header_fill_blue
                cell.alignment = center_alignment
                cell.border = thin_border
            col_offset += 4

        # 写入数据行
        for row in range(max_rows):
            excel_row = row + 2

            # 写入成功订单数据（第1-4列）
            ticket_value = all_success_tickets[row] if row < len(all_success_tickets) else ""
            cell = ws.cell(row=excel_row, column=1, value=ticket_value)
            cell.alignment = Alignment(horizontal="left", vertical="center")
            cell.border = thin_border

            # 处理人
            cell = ws.cell(row=excel_row, column=2, value="")
            cell.alignment = center_alignment
            cell.border = thin_border

            # 处理状态
            cell = ws.cell(row=excel_row, column=3, value="")
            cell.alignment = center_alignment
            cell.border = thin_border

            # 备注
            cell = ws.cell(row=excel_row, column=4, value="")
            cell.alignment = center_alignment
            cell.border = thin_border

            # 写入失败原因数据（从第5列开始）
            col = 5
            for reason_key, header_name in reason_types:
                tickets = reason_data.get(reason_key, [])
                # 票号
                ticket_value = tickets[row] if row < len(tickets) else ""
                cell = ws.cell(row=excel_row, column=col, value=ticket_value)
                cell.alignment = Alignment(horizontal="left", vertical="center")
                cell.border = thin_border

                # 处理人
                cell = ws.cell(row=excel_row, column=col + 1, value="")
                cell.alignment = center_alignment
                cell.border = thin_border

                # 处理状态
                cell = ws.cell(row=excel_row, column=col + 2, value="")
                cell.alignment = center_alignment
                cell.border = thin_border

                # 备注
                cell = ws.cell(row=excel_row, column=col + 3, value="")
                cell.alignment = center_alignment
                cell.border = thin_border

                col += 4

        # 调整列宽
        # 成功订单列
        ws.column_dimensions['A'].width = 35  # 票号列
        ws.column_dimensions['B'].width = 12  # 处理人
        ws.column_dimensions['C'].width = 12  # 处理状态
        ws.column_dimensions['D'].width = 20  # 备注

        # 失败原因列
        for i in range(len(reason_types)):
            col_base = i * 4 + 5
            col_letter = chr(64 + col_base) if col_base <= 26 else None
            if col_letter:
                ws.column_dimensions[col_letter].width = 35  # 票号列
                ws.column_dimensions[chr(64 + col_base + 1)].width = 12  # 处理人
                ws.column_dimensions[chr(64 + col_base + 2)].width = 12  # 处理状态
                ws.column_dimensions[chr(64 + col_base + 3)].width = 20  # 备注

        # 生成文件名
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"GDS退票处理统计_{timestamp}.xlsx"

        # 保存到out目录
        out_dir = os.path.join(os.path.dirname(__file__), 'out')
        os.makedirs(out_dir, exist_ok=True)
        file_path = os.path.join(out_dir, filename)

        wb.save(file_path)
        logger.info(f"【导出Excel成功】文件已保存至: {file_path}")

        return file_path

    except Exception as e:
        logger.error(f"【导出Excel失败】错误: {e}")
        logger.exception("详细堆栈信息：")
        raise


def print_gds_success_stats(gds_success_stats, total_queried_orders=0, failure_reasons=None):
    """打印按 GDS 类型和航司分组统计的处理成功数量，以及失败原因统计，并导出到Excel"""
    logger.info("=" * 60)
    logger.info("【GDS 退票处理统计汇总】")
    logger.info(f"\n总查询订单数（子单）：{total_queried_orders}")

    # 计算处理成功总数
    total_success_count = 0
    all_success_tickets = []  # 收集所有成功的票号
    if gds_success_stats:
        for gds_type, carriers in gds_success_stats.items():
            for carrier, data in carriers.items():
                if isinstance(data, dict):
                    total_success_count += data.get('count', 0)
                    all_success_tickets.extend(data.get('tickets', []))
                else:
                    # 兼容旧格式（纯数字）
                    total_success_count += data

    logger.info(f"处理成功数：{total_success_count}")
    # 打印成功的票号列表
    if all_success_tickets:
        unique_success_tickets = list(dict.fromkeys(all_success_tickets))  # 去重保持顺序
        logger.info(f"处理成功票号：{','.join(unique_success_tickets)}")

    # 计算失败总数
    total_failure_count = 0
    if failure_reasons:
        for reason, data in failure_reasons.items():
            if isinstance(data, dict) and 'count' in data:
                # 需要人工处理的票号统计
                total_failure_count += data['count']
            else:
                # 普通的失败原因统计
                total_failure_count += data
    logger.info(f"处理失败数：{total_failure_count}")

    # 打印失败原因详情
    if failure_reasons and len(failure_reasons) > 0:
        logger.info("\n【失败原因统计】")
        for reason, data in sorted(failure_reasons.items(),
                                   key=lambda x: x[1]['count'] if isinstance(x[1], dict) else x[1], reverse=True):
            if isinstance(data, dict) and 'tickets' in data:
                # 有需要人工处理的票号列表
                count = data['count']
                tickets = data['tickets']
                # 去重并格式化票号列表
                unique_tickets = list(dict.fromkeys(tickets))  # 保持顺序去重
                tickets_str = ','.join(unique_tickets)
                logger.info(f"  {reason}: {count} ({tickets_str})")
            else:
                # 普通的失败原因统计
                logger.info(f"  {reason}: {data}")

    # 打印成功详情
    if gds_success_stats:
        logger.info("\n【GDS 退票处理成功统计】")
        total_count = 0
        for gds_type, carriers in gds_success_stats.items():
            logger.info(f"\n【GDS 类型：{gds_type}】")
            gds_subtotal = 0
            for carrier, data in carriers.items():
                if isinstance(data, dict):
                    count = data.get('count', 0)
                    tickets = data.get('tickets', [])
                    tickets_str = ','.join(tickets) if tickets else ""
                    logger.info(f"  航司：{carrier}, 处理成功数量：{count}, 票号：{tickets_str}")
                    gds_subtotal += count
                else:
                    # 兼容旧格式（纯数字）
                    logger.info(f"  航司：{carrier}, 处理成功数量：{data}")
                    gds_subtotal += data
            logger.info(f"  {gds_type}小计：{gds_subtotal}")
            total_count += gds_subtotal
        logger.info(f"\n总计可处理数量：{total_count}")

    logger.info("=" * 60)

    # 导出统计数据到Excel
    try:
        export_gds_stats_to_excel(gds_success_stats, total_queried_orders, failure_reasons)
    except Exception as e:
        logger.error(f"【导出Excel失败】错误: {e}")
        logger.exception("详细堆栈信息：")

    # 返回统计数据
    return gds_success_stats, total_queried_orders, failure_reasons


# Flask 与 Tornado 集成的请求处理器
class FlaskHandler(tornado.web.RequestHandler):
    def __init__(self, application, request, **kwargs):
        super(FlaskHandler, self).__init__(application, request, **kwargs)
        self.flask_app = app

    def prepare(self):
        # 处理Flask请求
        environ = {
            'wsgi.version': (1, 0),
            'wsgi.url_scheme': 'http',
            'wsgi.multithread': False,
            'wsgi.multiprocess': False,
            'wsgi.run_once': False,
            'REQUEST_METHOD': self.request.method,
            'SCRIPT_NAME': '',
            'PATH_INFO': self.request.path,
            'QUERY_STRING': self.request.query,
            'CONTENT_TYPE': self.request.headers.get('Content-Type', ''),
            'CONTENT_LENGTH': self.request.headers.get('Content-Length', ''),
            'REMOTE_ADDR': self.request.remote_ip,
            'REMOTE_PORT': '0',  # Tornado的HTTPServerRequest没有remote_port属性
            'SERVER_NAME': self.request.host.split(':')[0],
            'SERVER_PORT': self.request.host.split(':')[1] if ':' in self.request.host else '80',
            'SERVER_PROTOCOL': 'HTTP/' + self.request.version,
        }

        # 添加请求头
        for key, value in self.request.headers.items():
            environ['HTTP_' + key.upper().replace('-', '_')] = value

        # 处理请求体
        if self.request.body:
            environ['wsgi.input'] = io.BytesIO(self.request.body)
        else:
            environ['wsgi.input'] = None

        # 调用Flask应用
        response = self.flask_app(environ, self._start_response)
        self.response_body = b''.join(response)

    def _start_response(self, status, response_headers):
        self.set_status(int(status.split(' ')[0]))
        for key, value in response_headers:
            self.set_header(key, value)

        def write_body(data):
            self.response_body += data

        return write_body

    def get(self):
        self.write(self.response_body)

    def post(self):
        self.write(self.response_body)

    def put(self):
        self.write(self.response_body)

    def delete(self):
        self.write(self.response_body)

    def patch(self):
        self.write(self.response_body)

    def options(self):
        self.write(self.response_body)


if __name__ == "__main__":
    logger.info("服务启动，监听端口: 9913")

    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    cloud_flare_utils.get_current_platform()

    # 启动 Sabre GDS 定时登录任务（每 3 小时登录一次）
    # 无论 Redis 是否有缓存，定时任务都应该等待 3 小时后再执行
    # 因为启动时已经处理过登录了（要么从 Redis 加载，要么刚登录过）

    # 创建 Tornado 应用
    tornado_app = TornadoApplication([
        (r"/yuetu", WebSocketHandler),  # WebSocket路由
        (r".*", FlaskHandler),  # 其他请求交给Flask处理
    ])

    # 启动Tornado服务器
    server = tornado.httpserver.HTTPServer(tornado_app)
    server.listen(9913, address='0.0.0.0')

    logger.info("Tornado服务器启动成功，监听端口: 9913")
    logger.info("WebSocket服务地址: ws://localhost:9913/yuetu")

    # 启动事件循环
    tornado.ioloop.IOLoop.current().start()
