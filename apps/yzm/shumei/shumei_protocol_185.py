import platform

import cv2
import execjs
import numpy as np
import requests
import re
import json
import random
from io import BytesIO
from PIL import Image
from apps.utils.loggings import web_app_log as logger
from .DesUtils import get_encrypt_content
from flask import Flask, jsonify
import os

from ...ddddocr.services import OCRService

bg_img_file = "bg.jpg"
fg_img_file = "fg.jpg"

if platform.system().lower() == "linux":
    bg_img_file = "/tmp/bg.jpg"
    fg_img_file = "/tmp/fg.png"

det = OCRService().get_det()
def get_target_improved(img_bytes: bytes = None):
    """改进的滑块目标检测函数"""
    try:
        # 转换为numpy数组
        nparr = np.frombuffer(img_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_UNCHANGED)

        # 分离alpha通道
        if img.shape[2] == 4:
            alpha = img[:, :, 3]
            _, mask = cv2.threshold(alpha, 10, 255, cv2.THRESH_BINARY)
        else:
            # 如果没有alpha通道，使用阈值处理
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            _, mask = cv2.threshold(gray, 200, 255, cv2.THRESH_BINARY)

        # 查找轮廓
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return None, 0, 0

        # 找到最大轮廓
        max_contour = max(contours, key=cv2.contourArea)
        x, y, w, h = cv2.boundingRect(max_contour)

        # 添加一些边界
        padding = 2
        x = max(0, x - padding)
        y = max(0, y - padding)
        w = min(img.shape[1] - x, w + 2 * padding)
        h = min(img.shape[0] - y, h + 2 * padding)

        # 裁剪图像
        target = img[y:y + h, x:x + w]
        return target, x, y
    except Exception as e:
        print(f"Error in get_target_improved: {e}")
        return None, 0, 0


def slide_match_improved(target_bytes: bytes = None, background_bytes: bytes = None,
                         threshold: float = 0.7, debug: bool = False):
    """改进的滑块匹配函数

    Args:
        target_bytes: 滑块图片的二进制数据
        background_bytes: 背景图片的二进制数据
        threshold: 匹配阈值，高于此值才认为匹配成功
        debug: 是否输出调试信息

    Returns:
        dict: 包含匹配结果的信息
    """
    try:
        # 1. 处理目标图片
        target, target_x, target_y = get_target_improved(target_bytes)
        if target is None:
            if debug:
                print("Failed to extract target from image")
            return None

        # 2. 处理背景图片
        background = cv2.imdecode(np.frombuffer(background_bytes, np.uint8), cv2.IMREAD_COLOR)
        if background is None:
            if debug:
                print("Failed to load background image")
            return None

        # 3. 图像预处理 - 使用Sobel算子增强边缘
        def preprocess_image(image):
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            # 使用Sobel算子检测边缘
            sobelx = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3)
            sobely = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=3)
            magnitude = np.sqrt(sobelx ** 2 + sobely ** 2)
            # 归一化到0-255
            magnitude = cv2.normalize(magnitude, None, 0, 255, cv2.NORM_MINMAX, cv2.CV_8U)
            return magnitude

        # 4. 多尺度匹配
        def multi_scale_template_matching(image, template, scales=[1.0, 0.9, 1.1]):
            max_val = -1
            max_loc = None
            best_scale = 1.0

            for scale in scales:
                # 调整模板大小
                if scale != 1.0:
                    resized_template = cv2.resize(template, None, fx=scale, fy=scale)
                else:
                    resized_template = template

                # 确保模板不大于图像
                if resized_template.shape[0] > image.shape[0] or resized_template.shape[1] > image.shape[1]:
                    continue

                # 执行模板匹配
                result = cv2.matchTemplate(image, resized_template, cv2.TM_CCOEFF_NORMED)
                _, local_max_val, _, local_max_loc = cv2.minMaxLoc(result)

                if local_max_val > max_val:
                    max_val = local_max_val
                    max_loc = local_max_loc
                    best_scale = scale

            return max_val, max_loc, best_scale

        # 预处理图像
        processed_target = preprocess_image(target)
        processed_bg = preprocess_image(background)

        # 执行多尺度匹配
        max_val, max_loc, best_scale = multi_scale_template_matching(
            processed_bg, processed_target, scales=[0.9, 0.95, 1.0, 1.05, 1.1])

        if debug:
            print(f"Best match value: {max_val}, Best scale: {best_scale}")

        # 检查匹配分数是否达到阈值
        if max_val < threshold:
            if debug:
                print(f"No good match found (score: {max_val} < {threshold})")
            return None

        # 计算目标位置
        h, w = target.shape[:2]
        if best_scale != 1.0:
            w = int(w * best_scale)
            h = int(h * best_scale)

        x, y = max_loc

        return {
            "target_x": int(target_x),
            "target_y": int(target_y),
            "target": [x, y, x + w, y + h],
            "match_score": float(max_val),
            "scale_used": float(best_scale)
        }

    except Exception as e:
        if debug:
            print(f"Error in slide_match_improved: {e}")
        return None


def get_captcha_result():
    # 先获取captchaUuid
    organization = "xQsKB7v2qSFLFxnvmjdO"
    script_path = os.path.join(os.path.dirname(__file__), "shumei_getCaptchauuid.js")
    with open(script_path, encoding='utf-8') as file:
        content = file.read()
    captchaUuid = execjs.compile(content).call("getCaptchaUuid")

    logger.info(f'captchaUuid --->{captchaUuid}')

    url = "https://captcha1.fengkongcloud.cn/ca/v1/register"

    params = {"data": "%7B%7D", "appId": "default", "callback": "sm_1742458602593",
              "organization": "xQsKB7v2qSFLFxnvmjdO",
              "rversion": "1.0.4", "lang": "zh-cn", "channel": "default",
              "captchaUuid": captchaUuid,
              "model": "slide", "sdkver": "1.1.3"}
    headers = {
        "accept": "*/*",
        "accept-language": "zh-CN,zh;q=0.9",
        "cache-control": "no-cache",
        "pragma": "no-cache",
        "sec-ch-ua": "\"Chromium\";v=\"134\", \"Not:A-Brand\";v=\"24\", \"Google Chrome\";v=\"134\"",
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": "\"Windows\"",
        "sec-fetch-dest": "script",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "cross-site"
    }

    response = requests.get(url, headers=headers, params=params, verify=False)  # 设置代理为空
    # 解析反参 获取背景图还有滑块图地址 出来的图片是 600*300  / 90*300   是页面的2倍 不缩放了 直接搞 试了下缩放 不太稳
    json_string = response.text

    json_string = re.sub(r'^\w+\((.*)\)$', r'\1', json_string)
    data = json.loads(json_string)
    logger.info(f'register 数据解析完成--->{data}')
    # 获取验证接口需要的数据
    requestId = data['requestId']
    bg = data['detail']['bg']
    fg = data['detail']['fg']
    k = data['detail']['k']
    l = data['detail']['l']
    rid = data['detail']['rid']

    # 使用ddddocr获取缺口x轴信息
    # 背景图片地址 滑块图片地址
    bg_url = "https://castatic.fengkongcloud.com" + bg
    fg_url = "https://castatic.fengkongcloud.com" + fg

    bg_res = requests.get(bg_url, verify=False)  # 设置代理为空
    fg_res = requests.get(fg_url, verify=False)  # 设置代理为空

    # 打开图片
    bg_img = Image.open(BytesIO(bg_res.content))
    fg_img = Image.open(BytesIO(fg_res.content))

    # 转换为RGB模式（移除alpha通道）
    bg_img_rgp = bg_img.convert('RGB')
    fg_img_rgp = fg_img.convert('RGB')

    # 保存图片
    bg_img_rgp.save(bg_img_file)
    fg_img_rgp.save(fg_img_file)

    with open(fg_img_file, 'rb') as f:
        target_bytes = f.read()

    with open(bg_img_file, 'rb') as f:
        background_bytes = f.read()

    res = det.slide_match(target_bytes, background_bytes)
    logger.info(f'ddddorc ---> {res}')
    x_move = res['target'][0]
    if x_move == 0:
        logger.info(f"ddddocr没有识别出来，换成自定义的方式来识别检测！！！")
        # 使用改进的匹配方法
        res = slide_match_improved(target_bytes, background_bytes, threshold=0.4, debug=True)
        x_move = res['target'][0] - res['target_x']
        logger.info(f'自定义滑块匹配返回结果 ---> {res}')

    x_end = int(round(x_move / 2, 0))
    logger.info(f'需要拖动的距离是:{x_end}。x_move:{x_move},target[0]={res["target"][0]},target_x={res["target_x"]},图片缩放了一倍正常图片大小600*300。  页面显示的图片大小是300 * 150')

    # 拼装参数  主要是 hi  di qg
    # hi 就是x轴信息 / 300

    # di 模拟轨迹
    def get_sm_track(distance):
        track_length = random.randint(4, 10)
        track = [[0, -2, 0]]
        m = distance % track_length
        e = int(distance / track_length)
        for i in range(track_length):
            x = (i + 1) * e + m + random.randint(20, 40)
            y = -2 + (random.randint(-1, 10))
            t = (i + 1) * 100 + random.randint(-3, 5)
            if i == track_length - 1:
                x = distance
                track.append([x, y, t])
            else:
                track.append([x, y, t])
        return track

    track = get_sm_track(x_end)
    logger.info(f'track:{track}')
    # 开始时间戳 - 结束时间戳  去轨迹数组最后一个时间 加上100毫秒
    time_end = track[len(track) - 1][2] + 100
    logger.info(f'time_end:{time_end}')

    ## x_end/300
    gg = get_encrypt_content(x_end / 300, "5129c2c2", "1")

    ##轨迹数据的key
    hg = get_encrypt_content(track, "be221ccf", "1")
    ###时间
    th = get_encrypt_content(time_end, "231a540d", "1")

    va_url = "https://captcha1.fengkongcloud.cn/ca/v2/fverify"

    va_headers = {
        "accept": "*/*",
        "accept-language": "zh-CN,zh;q=0.9",
        "cache-control": "no-cache",
        "pragma": "no-cache",
        "sec-ch-ua": "\"Chromium\";v=\"134\", \"Not:A-Brand\";v=\"24\", \"Google Chrome\";v=\"134\"",
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": "\"Windows\"",
        "sec-fetch-dest": "script",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "cross-site"
    }

    va_params = {
        "act.os": "web_pc",
        "bq": "1szrpYdSRZQ=",
        "bs": "buSMMGfrQ6U=",
        "fm": "BNYA+9sHvZU=",
        "captchaUuid": captchaUuid,
        "gg": gg,
        "hg": hg,
        "lf": "LCntkg8Oqr0=",
        "ny": "cvSxP/Xnulg=",
        "organization": organization,
        "callback": "sm_1742458602593",
        "ostype": "web",
        "protocol": "185",
        "qt": "QcZFnVbE0HA=",
        "rid": rid,
        "rversion": "1.0.4",
        "sdkver": "1.1.3",
        "sl": "ld3hnK7eLbY=",
        "th": th,
        "to": "bftazdO+dKs=",
        "yh": "wFVE7H+kToU="
    }

    fverify_res = requests.get(va_url, headers=va_headers, params=va_params, verify=False)  # 设置代理为空
    logger.info(fverify_res.text)
    # 使用正则表达式提取 JSON 部分
    match = re.search(r'\((.*)\)', fverify_res.text)
    if match:
        json_str = match.group(1)
        try:
            # 解析 JSON 字符串为 Python 字典
            json_obj = json.loads(json_str)
            json_obj["rid"] = rid
            logger.info(json_obj)
            return json_obj
        except json.JSONDecodeError:
            logger.error("无法解析 JSON 字符串。")
    else:
        logger.error("未找到有效的 JSON 数据。")

    return "{}"
