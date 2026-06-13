import os
import io
import uuid
from datetime import datetime, timezone, timedelta

import cv2
import time
import numpy
from PIL import Image
from DrissionPage import ChromiumPage, ChromiumOptions
import requests
from google.protobuf.json_format import ParseDict

from apps.common.constants import DOWN_PLATFORM_FREEZE_EXCEL_PATH, DOWN_PLATFORM_ALL_ORDER_EXCEL_PATH
from apps.utils.loggings import web_app_log as logger
from apps.platform.third.qunar_script import get_qa_order_service_grpc_client

from apps.common.functions import update_json_file_with_lock
from service import aftersale_orders_pb2
from apps.utils.locks import qa_order_sync_detail_lock


class SliderCaptchaDemo(object):
    URL = "https://www.etravelb2b.com/login"
    BK_IMAGE = 'bk_image.png'
    FULL_SLIDER_IMAGE = "full_slider_image.png"
    SLIDER_IMAGE = "slider_image.png"

    TIME_OUT = 20

    def __init__(self, user, pwd):
        self.user = user
        self.pwd = pwd
        self.chrome_page = None
        self.panel_element = None

    def loadLoginPage(self):
        # 初始化DrissionPage
        co = ChromiumOptions()
        # # 可根据需要设置无头、代理等参数
        self.chrome_page = ChromiumPage(co)
        self.chrome_page.get(SliderCaptchaDemo.URL)
        # 若失败，循环触发。
        if self.judge_show():
            cookies_ = self.chrome_page.cookies(all_domains=True)
            cookieStr = ""
            for _ in cookies_:
                cookieStr += f"{_.get('name')}={_.get('value')}; "
            return cookieStr

        # 输入用户名
        self.chrome_page.ele('tag=input@@type=text').input(self.user)
        time.sleep(1)
        # 输入密码
        self.chrome_page.ele('tag=input@@type=password').input(self.pwd)
        time.sleep(1)
        # 点击登录按钮
        self.chrome_page.ele("tag=button@@class:login-btn").click()
        time.sleep(5)
        token = self.loop()
        ##完全关闭浏览器进程
        self.chrome_page.quit()
        return token

    # def get_images(self):
    #     return 'bk_image.png','slider_image.png'

    def get_images(self):
        # 切换到iframe
        self.chrome_page.wait.ele_displayed('#tcaptcha_iframe_dy', timeout=12)
        iframe = self.chrome_page.get_frame('tcaptcha_iframe_dy')
        # 获取背景图片
        bg_style = iframe.ele('#slideBg').attr('style')
        # 从background-image属性值中提取图片链接
        start_index = bg_style.index("(") + 1
        end_index = bg_style.index(")")

        image_url = bg_style[start_index:end_index]
        image_url = image_url.replace('"', '')
        logger.info(f"背景图片链接：{image_url}")
        response = requests.get(image_url, stream=True)
        bk_image = Image.open(io.BytesIO(response.content))
        bk_image.save(SliderCaptchaDemo.BK_IMAGE)

        # 找到指定的元素
        slider_element = iframe.ele("#tcOperation").ele("tag=div@@class=tc-fg-item")
        # 获取元素的background-image属性值
        slider_style = slider_element.attr('style')
        # 从background-image属性值中提取图片链接
        start_index = slider_style.index("(") + 1
        end_index = slider_style.index(")")
        image_url = slider_style[start_index:end_index]
        image_url = image_url.replace('"', '')
        logger.info(f"图片链接：{image_url}")

        response = requests.get(image_url, stream=True)
        image = Image.open(io.BytesIO(response.content))
        image.save(SliderCaptchaDemo.FULL_SLIDER_IMAGE)

        # 获取验证码x,y轴坐标
        crop_point = (71, 248)

        # 获取验证码的长宽
        crop_size = (61, 61)

        # 设备分辨率为2
        scale = 2
        rangle = (crop_point[0] * scale,
                  crop_point[1] * scale,
                  crop_point[0] * scale + crop_size[0] * scale,
                  crop_point[1] * scale + crop_size[1] * scale
                  )

        verification_image = image.crop(rangle)
        # verification_image = verification_image.convert('RGB')
        # 保存我们截取的验证码图片，并读取验证码内容
        verification_image.save(SliderCaptchaDemo.SLIDER_IMAGE)
        # 返回路径
        return SliderCaptchaDemo.BK_IMAGE, SliderCaptchaDemo.SLIDER_IMAGE

    def loop(self):
        # 得到验证码图片
        full_image, slider_image = self.get_images()
        # 匹配缺口照片在完整照片的位置，因设备分辨率为2，所以图片匹配的像素距离除2；因滑块相比图片最左边缘已偏移23，所以减去23
        slider_offset = self.match_picture(full_image, slider_image) / 2 - 23
        logger.info(f"match_picture 滑块移动：{slider_offset}")

        find_image_slider_offset = self.find_image(full_image, slider_image) / 2 - 23
        logger.info(f"find_image 滑块移动：{find_image_slider_offset}")

        # 机器模拟人工滑动轨迹
        self.sliding_track(slider_offset)
        # 若失败，循环触发。
        if self.judge_show():
            cookies_ = self.chrome_page.cookies(all_domains=True)
            cookieStr = ""
            for _ in cookies_:
                cookieStr += f"{_.get('name')}={_.get('value')}; "
            return cookieStr
        else:
            # self.loop()
            # Ding.dingMain(f"账户：{self.user} 破解滑块失败或者\"欢迎您\"不存在破解滑块成功后的页面")
            time.sleep(10)
            logger.error(f"账户：{self.user} 破解滑块失败或者\"欢迎您\"不存在破解滑块成功后的页面")

    @staticmethod
    def find_image(full_image, slider_image):
        # 读取图片文件信息
        img_full = cv2.imread(full_image)
        # 以灰度模式加载图片
        template = cv2.imread(slider_image)
        # 方法
        methods = [cv2.TM_SQDIFF_NORMED, cv2.TM_CCORR_NORMED, cv2.TM_CCOEFF_NORMED]
        # 记录每个方法的距离
        left = []
        # 最接近值
        min_ = []
        for method in methods:
            # 匹配
            res = cv2.matchTemplate(img_full, template, method)
            # 获取相关内容
            min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(res)
            if method == cv2.TM_SQDIFF_NORMED:
                min_.append(min_val - 0.0)
                left.append(min_loc[0])
            else:
                min_.append(1.0 - max_val)
                left.append(max_loc[0])
        index = min_.index(numpy.min(min_))

        return left[index]

    @staticmethod
    def match_picture(full_image_path, slider_image_path):
        # 读取背景图片和缺口图片
        full_image = cv2.imread(full_image_path)
        slider_image = cv2.imread(slider_image_path)

        # 识别图片边缘，获取灰度图
        full_image_edge = cv2.Canny(full_image, 100, 200)
        slider_image_edge = cv2.Canny(slider_image, 100, 200)
        cv2.imwrite("full_image_edge.png", full_image_edge)
        cv2.imwrite("slider_image_edge.png", slider_image_edge)

        # 转换图片格式,灰度图像转换为 RGB 彩色图像，以便于与其他彩色图像进行叠加或处理
        # !!!很关键！否则缺口匹配将不准确
        full_image_grey = cv2.cvtColor(full_image_edge, cv2.COLOR_GRAY2RGB)
        slider_image_grey = cv2.cvtColor(slider_image_edge, cv2.COLOR_GRAY2RGB)
        cv2.imwrite("full_image_grey.png", full_image_grey)
        cv2.imwrite("slider_image_grey.png", slider_image_grey)

        # 缺口匹配
        res = cv2.matchTemplate(full_image_grey, slider_image_grey, cv2.TM_CCOEFF_NORMED)
        # 寻找最优匹配
        min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(res)
        return max_loc[0]

    # 判断是否完成操作
    def judge_show(self):
        time.sleep(2)
        # show = "return document.getElementsByClassName('tc-captcha tc-drag')"
        # show_is = self.driver.execute_script(show)
        # return len(show_is) > 0
        info_manage_ele = self.chrome_page.ele("@text():政策管理")
        if info_manage_ele:
            return True

    def sliding_track(self, distance):

        # 获取按钮
        iframe = self.chrome_page.get_frame('tcaptcha_iframe_dy')
        slider = iframe.ele('#tcOperation').ele('tag=div@@class=tc-fg-item tc-slider-normal')
        ## TODO 轨迹的实现
        # 获取轨迹
        track = self.get_tracks(distance)
        # for t in track:
        #     # self.chrome_page.ele(f'//*[@id="tcOperation"]/div[@class="tc-fg-item tc-slider-normal"]', xoffset=t, yoffset=0).click()
        #     slider.click.at(offset_x=t, offset_y=0)
        ##没用轨迹直接用的元素的拖拽
        slider.drag(offset_x=distance, offset_y=0)
        time.sleep(5)

    @staticmethod
    def get_tracks(distance, rate=0.4, t=0.2, v=0):

        tracks = []
        # 加速减速的临界值
        mid = rate * distance
        # 当前位移
        s = 0
        # 循环
        while s < distance:
            # 初始速度
            v0 = v
            if s < mid:
                a = 20
            else:
                a = -3
            # 计算当前t时间段走的距离
            s0 = v0 * t + 0.5 * a * t * t
            # 计算当前速度
            v = v0 + a * t
            # 四舍五入距离，因为像素没有小数
            tracks.append(round(s0))
            # 计算当前距离
            s += s0
        return tracks


def login(user_name, password):
    """
    登录同程境内，获取token
    :param user_name: 用户名
    :param password: 密码
    :return: token字符串，失败返回None
    """
    tc_slide = SliderCaptchaDemo(user_name, password)
    token = tc_slide.loadLoginPage()
    if token is None:
        logger.info(f"账户：{user_name} 登录失败！！")
    else:
        logger.info(f"账户：{user_name} 登录成功！！，token：{token}")
    return token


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
        logger.error(f"【易旅行平台下载】用户名：{user_name},类型不正确!!!类型：{type_json}")
        return None

    output_file = f"{output_path}/{down_date}_{platform}_{appendix_flag}_{type_name_cn}.xlsx"

    if os.path.exists(output_file):
        logger.info(f"Excel文件:{output_file} 已存在，跳过下载！")
        return output_file

    type_ = type_json.get("type_", 0)

    ##查询导出列表数量有没有增加
    # 获取当前日期
    now = datetime.now()
    # 当天开始时间
    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    # 当天结束时间
    end_of_day = now.replace(hour=23, minute=59, second=59, microsecond=0)

    setup1_url = f"https://www.etravelb2b.com/idatacenter/filetasklog/query/list?page=1&pageSize=20&operator=&startTime={start_of_day}&endTime={end_of_day}"
    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "referer": "https://www.etravelb2b.com/idatacenter/page/flightpassengerticket/intl/listmerchant",
        "cookie": token
    }

    setup1_response = requests.get(setup1_url, headers=headers, proxies=proxies, verify=False, stream=True)
    setup1_status_code = setup1_response.status_code
    if setup1_status_code != 200 and setup1_status_code != 201:
        logger.error(
            f"【同程服务平台下载】类型：{type_name_cn}，用户名：{user_name}，获取列表数量失败。status_codee={setup1_status_code}！！！！")
        return None

    setup1_json = setup1_response.json()
    message = setup1_json.get("message", None)
    if message is not None and "您还未登录" in message:
        return "login again"

    ##点击下载前的总数
    old_total_count = setup1_json.get("data", {}).get("total", 0)
    ### 出票订单列表
    if type_ == 1:
        order_type = "出票"
    ## 退票订单列表
    elif type_ == 2:
        order_type = "退票"
    ## 改签订单列表
    elif type_ == 3:
        order_type = "改签"
    else:
        logger.error(f"【易旅行平台下载】类型：用户名：{user_name}，类型不正确!!!类型：{type_}")
        return None

    url = f"https://www.etravelb2b.com/idatacenter/flightPassengerTicket/download?dateType=2&buisinessLineType=%E5%9B%BD%E9%99%85&orderType={order_type}&orderSerialNo=&ticketNo=&orderPnr=&businessHandlerTimeStart={down_date}&businessHandlerTimeEnd={down_date}&merchant=&purchaser=&appeal=99&productTag=&orderAirline=&pageType=2"

    response = requests.get(url, headers=headers, proxies=proxies, verify=False, stream=True)
    status_code = response.status_code
    if status_code != 200 and status_code != 201:
        logger.error(
            f"【同程服务平台下载】类型：{type_name_cn}，用户名：{user_name}，状态码不正确。status_codee={status_code}！！！！")
        return None

    setup1_response = requests.get(setup1_url, headers=headers, proxies=proxies, verify=False, stream=True)
    setup1_status_code = setup1_response.status_code
    if setup1_status_code != 200 and setup1_status_code != 201:
        logger.error(
            f"【同程服务平台下载】类型：{type_name_cn}，用户名：{user_name}，获取列表数量失败。status_codee={setup1_status_code}！！！！")
        return None

    setup1_json = setup1_response.json()
    ##点击下载后的总数
    new_total_count = setup1_json.get("data", {}).get("total", 0)
    if int(new_total_count) == int(old_total_count) + 1:
        file_name = ""
        for i in range(1, 20):
            logger.info(f"【同程服务平台下载】类型：{type_name_cn}，用户名：{user_name}，存在下载任务！！第：{i}次查询")
            data_list = setup1_json.get("data", {}).get("list", [])
            data_json = data_list[0]
            task_status = data_json.get("taskStatus")
            if task_status != 3:
                logger.info(
                    f"【同程服务平台下载】类型：{type_name_cn}，用户名：{user_name},任务状态未完成。task_status={task_status}")
                time.sleep(5)
            else:
                file_name = data_json.get("fileName")
                logger.info(
                    f"【同程服务平台下载】类型：{type_name_cn}，用户名：{user_name},任务状态完成。file_name={file_name}")
                break

        if file_name == "":
            logger.error(f"【同程服务平台下载】类型：{type_name_cn}，用户名：{user_name}，下载失败！！！！")
            return None

        down_file_url = f"https://www.etravelb2b.com/idatacenter/filetasklog/downloadFile?filePath={file_name}"
        down_response = requests.get(down_file_url, headers=headers, proxies=proxies, verify=False)
        if down_response.status_code != 200:
            logger.error(
                f"【同程服务平台下载】类型：{type_name_cn}，用户名：{user_name}，下载失败。status_codee={down_response.status_code}！！！！")
            return None

        with open(output_file, "wb") as f:
            f.write(down_response.content)
        logger.info(f"【同程服务平台下载】类型：{type_name_cn}，Excel文件:{output_file} 下载成功！")
        return output_file
    else:
        logger.error(
            f"【同程服务平台下载】类型：{type_name_cn}，用户名：{user_name}，获取列表数量失败。status_codee={setup1_status_code}！！！！")
        return None


def get_yilvxing_quality_and_sync_data(platform_name, appeal_flow, token, qa_sync_order_detail_path, sync_qa_order_detail_map,
                                       proxies=None):
    """
    易旅行查询质检单
    :param proxies: 代理配置
    :return:
    """

    ###list下载地址
    list_url = "https://www.etravelb2b.com/orderappeal/appealInfo/reviewedAppeals"
    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Content-Type": "application/json;charset=UTF-8",
        "referer": "https://www.etravelb2b.com/",
        "origin": "https://www.etravelb2b.com",
        "Cookie": token
    }

    ##申诉单状态  2表示带业务审核
    # appealState = 2
    appealState = ""

    body_json = {"pageNumber": 1, "pageSize": 10, "sortType": "",
                 "requestData": {"orderSerialNo": "", "subOrderSerialNo": "", "selectedOrderNo": "", "appealNo": "",
                                 "appealState": appealState, "date": "", "appealFlow": appeal_flow, "appealAuthorName": "",
                                 "appealType": "", "complainantId": "", "paymentDate": "", "platFormOperation": "",
                                 "gmtModify": "", "startTime": "", "endTime": "", "paymentStartTime": "",
                                 "paymentEndTime": "", "gmtModifyStart": "", "gmtModifyEnd": ""}}


    response = requests.post(list_url, headers=headers, json=body_json, proxies=proxies, verify=False)
    if response.status_code != 200:
        logger.info(f"【{platform_name}】查询失败，状态码：{response.status_code}")
        return None

    ret_json = response.json()
    result = ret_json.get("result", False)
    if not result:
        logger.error(f"【{platform_name}】查询失败，返回数据:{ret_json}")
        message = ret_json.get("message", "")
        if "未登录" in message:
            return "login again"
        else:
            return None

    total = ret_json.get("data", {}).get("total", 0)
    logger.info(f"【{platform_name}】查询成功，总共有{total}条风险订单！！！！")

    list_data = ret_json.get("data", {}).get("list", [])

    for record in list_data:
        ota_order_numbers = []
        ##订单号
        ota_order_number = record.get("selectedOrderNo", "")
        ##质检任务号
        external_ref_id = record.get("appealNo", "")
        ota_order_numbers.append(ota_order_number)
        ##赔付金额
        final_charge = record.get("payAmount", "")
        ##违约金
        final_penalty = record.get("payAmount", "")
        ##日志详情
        ota_qa_operation_logs = []
        ###创建时间
        ota_create_time = record.get("gmtCreate", "")
        ##问题类型 1：出票、 2：退票、 3：改签、4：其他
        qa_issue_type = str(record.get("appealType", ""))
        ##扣款状态
        ota_qa_deduction_code = 0
        ##流程状态  1：新建、2：待业务审核、3：业务审核驳回、4：待财务审核、5：财务审核驳回、6：审核通过、7：已打款、8：打款中、9：'打款失败、10：已取消
        ota_qa_operation_code = record.get("appealState", "")
        ##质检单结束时间
        ota_operation_dead_line = record.get("gmtModified", "")

        trace_id = str(uuid.uuid4())
        dict_data = {
            "base_request": {
                "trace_id": trace_id,
                "operator": {
                    "user_id": "system",
                    "user_name": "system",
                    "department_branch": "爬虫部门"
                }
            },
            "qa_order": {
                "order_base_info": {
                    "bundle_ref_info": {
                        "ota_order_numbers": ota_order_numbers,
                    },
                    "creator": {
                        "user_id": "system",
                        "user_name": "system",
                        "department_branch": "爬虫部门"
                    }
                },
                "external_ref_id": external_ref_id,
                "final_charge": {
                    "amount": final_charge,
                    "currency": "CNY"
                },
                "final_penalty": {
                    "amount": final_penalty,
                    "currency": "CNY"
                },
                "ota_qa_operation_logs": ota_qa_operation_logs,
                "ota_create_time": ota_create_time,
                "qa_issue_type": qa_issue_type,
                "ota_qa_deduction_status": ota_qa_deduction_code,
                "ota_qa_operation_status": ota_qa_operation_code,
                "order_type_info": {"order_type": 1, "source": platform_name, "remark": "脚本拉取"},
                "ota_operation_dead_line": ota_operation_dead_line
            }
        }
        try:
            if ota_qa_operation_logs is not None and len(ota_qa_operation_logs) > 0:
                qa_order_service_grpc_client = get_qa_order_service_grpc_client()
                request_from_json = ParseDict(dict_data, aftersale_orders_pb2.QaOrderRequest())
                ret_response = qa_order_service_grpc_client.ImportQaOrder(request_from_json)
                ret_status = ret_response.base_response.status
                if ret_status == 0:
                    logger.info(f"质检任务号：{external_ref_id},同步成功。是否同步详情日志数据：True")
                    ####同步成功后，不需要再去查询详情
                    if ota_qa_operation_code == 4 and ota_qa_operation_logs is not None and len(
                            ota_qa_operation_logs) > 0:
                        ##同步成功后，不需要再去查询详情
                        sync_qa_order_detail_map[external_ref_id] = True
                        content_dict = {"external_ref_id": external_ref_id}
                        update_json_file_with_lock(qa_sync_order_detail_path, qa_order_sync_detail_lock, content_dict)
                else:
                    logger.error(f"质检任务号：{external_ref_id},同步失败：{ret_response.base_response.message}")
            else:
                qa_order_service_grpc_client = get_qa_order_service_grpc_client()
                request_from_json = ParseDict(dict_data, aftersale_orders_pb2.QaOrderRequest())
                ret_response = qa_order_service_grpc_client.ImportQaOrder(request_from_json)
                ret_status = ret_response.base_response.status
                if ret_status == 0:
                    logger.info(f"质检任务号：{external_ref_id},同步成功。")
                else:
                    logger.error(f"质检任务号：{external_ref_id},同步失败：{ret_response.base_response.message}")
        except Exception as e:
            logger.error(f"质检任务号：{external_ref_id},同步失败：{str(e)}")
