import glob
import io
import os
import platform
import random
import time
from datetime import datetime, timedelta
import cv2
import requests
from PIL import Image

from apps.common.constants import DOWN_PLATFORM_FREEZE_EXCEL_PATH, BASE_DIR
from apps.utils import exception_utils
from apps.utils.browser_manager import BrowserManager
from apps.utils.loggings import web_app_log as logger
from apps.yzm.shumei.shumei_protocol_185 import get_captcha_result

BASE_URL = "https://travel.17u.cn/"

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.7204.183 Safari/537.36",
    # "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Safari/537.36",
    # "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.7204.183 Safari/537.36",
    # "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Safari/537.36",
    # "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.7204.183 Safari/537.36",
    # "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Safari/537.36"
]

linux_chrome_paths = [r"/opt/google/chrome-linux/chrome"]

window_chrome_paths = [r"fingerprint-chromium\ungoogled-chromium_139.0.7258.154-1.1_windows_x64\chrome.exe"]


class TongchengDp(object):
    URL = "https://travel.17u.cn/settlement/user/login"
    TIME_OUT = 20

    def __init__(self):
        # 生成随机文件名
        rand_num = random.randint(100000, 999999)
        if platform.system().lower() == 'windows':
            self.BK_IMAGE = f'bk_image_{rand_num}.png'
            self.FULL_SLIDER_IMAGE = f"full_slider_image_{rand_num}.png"
            self.SLIDER_IMAGE = f"slider_image_{rand_num}.png"
        else:
            self.BK_IMAGE = f'/tmp/bk_image_{rand_num}.png'
            self.FULL_SLIDER_IMAGE = f"/tmp/full_slider_image_{rand_num}.png"
            self.SLIDER_IMAGE = f"/tmp/slider_image_{rand_num}.png"

        # 存储生成的文件名用于后续清理
        self.generated_files = [
            self.BK_IMAGE,
            self.FULL_SLIDER_IMAGE,
            self.SLIDER_IMAGE,
        ]
        self.browser_manager = BrowserManager()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        # 删除生成的临时文件
        for file_path in self.generated_files:
            if os.path.exists(file_path):
                try:
                    os.remove(file_path)
                    logger.info(f"已删除临时文件: {file_path}")
                except Exception as e:
                    logger.error(f"删除临时文件 {file_path} 失败: {e}")


    def loadLoginPage(self, user_name, password):
        token = None
        # 初始化DrissionPage

        try:
            with self.browser_manager as browser:
                browser.get(TongchengDp.URL)

                # 输入用户名
                user_name_input = browser.ele('tag=input@@class=el-input__inner@@placeholder=请填写账号')
                if user_name_input:
                    user_name_input.input(user_name)
                time.sleep(1)
                # 输入密码
                password_input = browser.ele('tag=input@@class=el-input__inner@@placeholder=请填写密码')
                if password_input:
                    password_input.input(password)
                time.sleep(1)
                # 点击登录按钮
                login_btn = browser.ele("tag=button@@class:login-btn")
                if login_btn:
                    submit_btn = login_btn.prev()
                    submit_btn.click()
                for i in range(5):
                    try:
                        ret_cookie = self.loop(i,browser)
                        if ret_cookie is None:
                            logger.error(f"获取cookies失败，去进行尝试")
                        else:
                            logger.info(f"获取cookies成功：{ret_cookie}")
                            token = ret_cookie
                            break
                        time.sleep(5)
                    except exception_utils.SlideCrackingError as e:
                        raise e
                    except Exception as e:
                        logger.error(f"获取cookies失败：{e}")
            return token
        except Exception as e:
            logger.error(f"初始化浏览器失败：{e}")


    # def get_images(self):
    #     return 'bk_image.png','slider_image.png'

    def get_images(self,browser):
        ##必须加个停顿，要不然获取的背景图和滑块图不一致
        time.sleep(3)
        browser.wait.ele_displayed('tag=img@@class=shumei_captcha_loaded_img_bg', timeout=12)
        img = browser.ele('tag=img@@class=shumei_captcha_loaded_img_bg')
        # 获取背景图片
        image_url = img.attr('src')
        logger.info(f"背景图片链接：{image_url}")
        response = requests.get(image_url, stream=True)
        bk_image = Image.open(io.BytesIO(response.content))
        bk_image.save(self.BK_IMAGE)

        # 找到指定的元素
        image_url = browser.ele('tag=img@@class=shumei_captcha_loaded_img_fg').attr('src')
        logger.info(f"图片链接：{image_url}")
        response = requests.get(image_url, stream=True)
        image = Image.open(io.BytesIO(response.content))
        image.save(self.FULL_SLIDER_IMAGE)
        # 返回路径
        return self.BK_IMAGE, self.FULL_SLIDER_IMAGE

    def loop(self, count,browser):
        cookie_str = None
        try:
            # 得到验证码图片
            full_image, slider_image = self.get_images(browser)
            # 匹配缺口照片在完整照片的位置，因设备分辨率为2，所以图片匹配的像素距离除2；
            slider_offset = self.match_picture(full_image, slider_image) / 2
            slider_offset = slider_offset
            logger.info(f"第：{count}次破解滑块，match_picture 滑块移动：{slider_offset}")

            slider = browser.ele('tag=div@@class=shumei_captcha_slide_btn', timeout=3)
            self.browser_manager.drag_mouse_to_target(browser, slider, slider_offset)

            # 若失败，循环触发。
            if self.judge_show(browser):
                # 若成功，则点击交易记录，拦截https://travel.17u.cn/settlement/settle/report/trade/ticket请求获取请求头中的access_token值
                listen_url = "https://travel.17u.cn/settlement/settle/report/trade/ticket"
                browser.listen.start(listen_url)  # 开始监听，指定获取包含该文本的数据包
                ##点击交易记录
                browser.ele('tag=li@text()=交易记录').click()
                for _ in range(5):
                    res = browser.listen.wait(timeout=10)  # 等待并获取一个数据包
                    if res is None or type(res) == bool:
                        logger.info(f"【自动化执行任务】第：{_ + 1}次，请求失败！！无返回数据！！")
                        break
                    method = res.request.method
                    if method != "POST":
                        continue

                    ret_status = res.response.status
                    if ret_status != 200:
                        logger.info(f"【自动化执行任务】第：{_ + 1}次，请求失败！！状态码不正确：{ret_status}！！")
                        break

                    headers = res.request.headers
                    access_token = headers.get("access_token", "")
                    if access_token != "" and access_token is not None:
                        logger.error(f"【自动化执行任务】第：{_ + 1}次，获取token成功")
                        cookie_str = access_token
                        break
            else:
                logger.error(f"第：{count}次破解滑块失败")
                error_div = browser.ele("tag=div@@class=login-error")
                if error_div:
                    error_span = error_div.ele("tag=span")
                    error_text_str = error_span.text
                    if error_text_str != "":
                        logger.error(f"【自动化执行任务】第：{count}次，登录失败。原因：{error_text_str}")
                        raise exception_utils.SlideCrackingError(f"滑块破解成功，登录失败。原因：{error_text_str}")
        except exception_utils.SlideCrackingError as e:
            raise e
        except Exception as e:
            logger.error(f"第：{count}次破解滑块异常：{e}")

        return cookie_str



    @staticmethod
    def match_picture(full_image_path, slider_image_path):
        # 读取背景图片和缺口图片
        full_image = cv2.imread(full_image_path)
        slider_image = cv2.imread(slider_image_path)

        # 识别图片边缘，获取灰度图
        full_image_edge = cv2.Canny(full_image, 100, 200)
        slider_image_edge = cv2.Canny(slider_image, 100, 200)
        # full_image_edge_path = full_image_path.replace('.png', '_edge.png')
        # slider_image_edge_path = slider_image_path.replace('.png', '_edge.png')
        # cv2.imwrite(full_image_edge_path, full_image_edge)
        # cv2.imwrite(slider_image_edge_path, slider_image_edge)

        # 转换图片格式,灰度图像转换为 RGB 彩色图像，以便于与其他彩色图像进行叠加或处理
        # !!!很关键！否则缺口匹配将不准确
        full_image_grey = cv2.cvtColor(full_image_edge, cv2.COLOR_GRAY2RGB)
        slider_image_grey = cv2.cvtColor(slider_image_edge, cv2.COLOR_GRAY2RGB)
        # full_image_grey_path = full_image_path.replace('.png', '_grey.png')
        # slider_image_grey_path = slider_image_path.replace('.png', '_grey.png')
        # cv2.imwrite(full_image_grey_path, full_image_grey)
        # cv2.imwrite(slider_image_grey_path, slider_image_grey)

        # 缺口匹配
        res = cv2.matchTemplate(full_image_grey, slider_image_grey, cv2.TM_CCOEFF_NORMED)
        # 寻找最优匹配
        min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(res)

        # # 在背景图上标记匹配位置
        # # 获取滑块图片的尺寸f
        # slider_height, slider_width = slider_image.shape[:2]
        # # 绘制矩形框标记匹配位置
        # top_left = max_loc
        # bottom_right = (top_left[0] + slider_width, top_left[1] + slider_height)
        # cv2.rectangle(full_image, top_left, bottom_right, (0, 0, 255), 2)  # 红色框，线宽为2
        # # 保存标记了匹配位置的图片
        # marked_image_path = full_image_path.replace('.png', '_marked.png')
        # cv2.imwrite(marked_image_path, full_image)

        return max_loc[0]

    # 判断是否完成操作
    def judge_show(self,browser):
        info_manage_ele = browser.ele("tag=li@text()=交易记录", timeout=3)
        if info_manage_ele:
            return True






def login(user_name, password):
    """
    登录同程，获取token
    :param user_name: 用户名
    :param password: 密码
    :return: token字符串，失败返回None
    """
    rid = ""
    for i in range(5):
        try:
            res1_json = get_captcha_result()
            risk_level = res1_json.get("riskLevel", "")
            if risk_level == "PASS":
                rid = res1_json.get("rid", "")
                break
        except Exception as ex:
            logger.error(f"获取验证码异常: {ex}")
        time.sleep(1)

    if not rid:
        logger.error(f"用户：{user_name}, 获取验证码rid失败！")
        return None

    setup2_url = f"{BASE_URL}/settlement/oauth/login"
    setup2_body = {
        "account": user_name,
        "password": password,
        "jyResponse": rid,
        "jyType": "sm"
    }
    headers2 = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
        "Origin": "https://travel.17u.cn",
        "Referer": "https://travel.17u.cn/",
        "Content-Type": "application/json"
    }
    try:
        response2 = requests.post(setup2_url, headers=headers2, json=setup2_body, verify=False)
        ret2_status = response2.status_code
        if ret2_status == 200:
            ret2_json = response2.json()
            ret2_success = ret2_json.get("success")
            if ret2_success:
                token = ret2_json.get("data")
                logger.info(f"用户：{user_name}, 登录成功！！！！token={token}")
                return token
            else:
                logger.error(f"用户：{user_name}, 登录失败！！！！ret2Str={response2.text}")
        else:
            logger.error(f"用户：{user_name}, 登录接口返回状态码不正确！！状态码：{ret2_status}")
    except Exception as ex:
        logger.error(f"用户：{user_name}, 登录请求异常: {ex}")
    return None


def auto_login(user_name, password):
    """
       登录同程，获取token
       :param user_name: 用户名
       :param password: 密码
       :return: token字符串，失败返回None
       """
    ##使用dp打开同程网站 https://travel.17u.cn/settlement/user/login

    return login(user_name, password)


def get_user_info(token: str):
    """
    获取用户信息
    :param base_url: 基础url，例如 https://travel.17u.cn
    :param token: accessToken
    :return: 用户信息的json对象，失败返回None
    """
    setup1_url = f"{BASE_URL}/settlement/oauth/getUserInfo"
    body1 = {"accessToken": token}
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36",
        "Origin": BASE_URL,
        "Referer": f"{BASE_URL}/user/login",
        "Accept": "application/json, text/plain, */*",
        "Access_token": token
    }
    try:
        response = requests.post(setup1_url, headers=headers, json=body1, verify=False)
        if response.status_code != 200:
            logger.error(f"【获取用户信息】：用户{BASE_URL}，获取用户信息返回状态码不正确！！状态码：{response.status_code}")
            return None
        res1_str = response.text
        # logger.info(f"res1Str={res1_str}")
        return response.json()
    except Exception as ex:
        logger.error(f"【获取用户信息】：用户{BASE_URL}，请求异常：{ex}")
        return None


def down_excel(platform: str, current_date: str, user_name: str, appendix_flag: str, token: str, proxies=None):
    '''
    同程冻结文件下载
    :param current_date 当前日期，格式为 2025-06-24
    :param user_name: 用户名
    :param appendix_flag: 账号标识
    :param token: 用户token
    :param proxies: 代理配置
    :return:
    '''
    ##output_file输出文件
    output_path = f"{DOWN_PLATFORM_FREEZE_EXCEL_PATH}/{current_date}/{platform}"
    if not os.path.exists(output_path):
        os.makedirs(output_path)

    output_file = f"{output_path}/{current_date}_{platform}_{appendix_flag}_冻结明细.xlsx"

    if os.path.exists(output_file):
        logger.info(f"Excel文件:{output_file} 已存在，跳过下载！")
        return output_file

    # 解析 current_date
    dt = datetime.strptime(current_date, "%Y-%m-%d")
    # 当天 23:59:59
    dt_end = dt.replace(hour=23, minute=59, second=59)
    # 往前推 30 天的 23:59:59
    dt_begin = dt_end - timedelta(days=30)

    # 转为时间戳（毫秒）
    createTimeEnd = int(dt_end.timestamp() * 1000)
    createTimeBegin = int(dt_begin.timestamp() * 1000)

    # 转为 UTC（减去8小时）
    dt_end_utc = dt_end - timedelta(hours=8)
    dt_begin_utc = dt_begin - timedelta(hours=8)
    # ISO 格式字符串
    dt_end_utc_iso = dt_end_utc.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    dt_begin_utc_iso = dt_begin_utc.strftime("%Y-%m-%dT%H:%M:%S.000Z")

    url = f"{BASE_URL}/settlement/settle/report/supplier/freeze/export"
    headers = {
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "referer": "https://travel.17u.cn/settlement/trade/frozen",
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": "https://travel.17u.cn",
        "ACCESS_TOKEN": token
    }

    body_json = {
        "dateRange": [dt_begin_utc_iso, dt_end_utc_iso],
        "createTimeBegin": createTimeBegin,
        "createTimeEnd": createTimeEnd,
        "outTradeNo": "",
        "tradeType": ""
    }

    response = requests.post(url, headers=headers, proxies=proxies, verify=False, json=body_json)
    status_code = response.status_code
    if status_code != 200:
        logger.error(f"【同程导出冻结文件失败】用户名：{user_name}，状态码：{status_code}！！！！")
        return None

    # 查询最近导出数据任务并下载文件
    fileKey = None
    fileName = None
    setup3_url = f"{BASE_URL}/settlement/merchantFileTask/getPageList"
    setup3_body = {"page": 1, "pageSize": 10}
    headers_task = headers.copy()
    for i in range(10):
        try:
            time.sleep(3)
            response3 = requests.post(setup3_url, headers=headers_task, json=setup3_body, proxies=proxies, verify=False)
            if response3.status_code != 200:
                logger.error(
                    f"【同程查询任务失败】用户名：{user_name}，查询最近导出数据不正确！！status={response3.status_code}")
                return None
            else:
                ret3_json = response3.json()
                ret3_ok = ret3_json.get("success")
                if ret3_ok:
                    values = ret3_json.get("values", [])
                    if values and isinstance(values, list):
                        task = values[0]
                        task_status = task.get("taskStatus")
                        if task_status == 1:
                            fileKey = task.get("fileKey")
                            fileName = task.get("fileName")
                            logger.info(
                                f"【{platform}】用户名：{user_name}，执行步骤3：查询生成结果接口返回成功！！fileKey={fileKey},fileName={fileName}")
                            break
        except Exception as ex:
            logger.error(f"【{platform}】用户名：{user_name}，查询任务失败：查询生成结果异常！！ex={ex}")

    logger.info(f"【{platform}】用户名：{user_name},查询生成结果成功！！！！")
    # 下载文件
    if not fileKey or not fileName:
        logger.error(f"【{platform}】用户名：{user_name}，未获取到 fileKey 或 fileName，下载失败！")
        return None

    down_url = f"{BASE_URL}/settlement/merchantFileTask/downloadFile"
    down_body = {"fileKey": fileKey, "fileName": fileName}
    down_response = requests.post(down_url, headers=headers_task, json=down_body, proxies=proxies, verify=False)
    if down_response.status_code != 200:
        logger.error(f"文件名：{fileName}，下载失败，状态码：{down_response.status_code}")
        return None

    with open(output_file, "wb") as f:
        f.write(down_response.content)
    logger.info(f"Excel文件:{output_file} 下载成功！")
    return output_file


if __name__ == '__main__':

    with TongchengDp() as tc:
        try:
            tc.loadLoginPage("372194832@qq.com", "7OzKx9lF")

        except Exception as ex:
            logger.error(f"【同程登录】：用户{BASE_URL}，请求异常：{ex}")
        # while True:
        #     tc.loop(1)
        #     time.sleep(10)

        # listen_url = "https://travel.17u.cn/settlement/settle/report/trade/ticket"
        # browser.listen.start(listen_url)  # 开始监听，指定获取包含该文本的数据包
        #
        # ##点击交易记录
        # tc.chrome_page.ele('tag=li@text()=交易记录').click()
        #
        # ret_json = None
        # for _ in range(5):
        #     res = tc.chrome_page.listen.wait(timeout=3)  # 等待并获取一个数据包
        #     if res is None or type(res) == bool:
        #         logger.info(f"【自动化执行任务】第：{_ + 1}次，请求失败！！无返回数据！！")
        #         break
        #     method = res.request.method
        #     if method != "POST":
        #         continue
        #
        #     ret_status = res.response.status
        #     if ret_status != 200:
        #         logger.info(f"【自动化执行任务】第：{_ + 1}次，请求失败！！状态码不正确：{ret_status}！！")
        #         break
        #
        #     headers = res.request.headers
        #     access_token = headers.get("access_token", "")
        #
        # tc.chrome_page.ele('tag=li@text()=交易记录').click()
