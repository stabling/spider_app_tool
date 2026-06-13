import execjs
import requests
import re
import json
import random
from io import BytesIO
from PIL import Image
from .DesUtils import get_encrypt_content
from flask import Flask, jsonify
import os

from ...ddddocr.services import OCRService

app = Flask(__name__)
ocr_service = OCRService()

def get_captcha_result():
    # 先获取captchaUuid
    organization = "xQsKB7v2qSFLFxnvmjdO"
    script_path = os.path.join(os.path.dirname(__file__), "shumei_getCaptchauuid.js")
    with open(script_path, encoding='utf-8') as file:
        content = file.read()
    captchaUuid = execjs.compile(content).call("getCaptchaUuid")

    print('captchaUuid --->', captchaUuid)

    url = "https://captcha1.fengkongcloud.cn/ca/v1/register"

    params = {"data": "%7B%7D", "appId": "default", "callback": "sm_1742458602593",
              "organization": "xQsKB7v2qSFLFxnvmjdO",
              "rversion": "1.0.4", "lang": "zh-cn", "channel": "DEFAULT",
              "captchaUuid": "202503201616333RXDX44t2W4GBAiHfN",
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
    print('register 数据解析完成--->', data)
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

    # 保存图片
    bg_img.save("bg.jpg")
    fg_img.save("fg.png")

    # 获取x轴的值
    det = ocr_service.get_det()


    with open('fg.png', 'rb') as f:
        target_bytes = f.read()

    with open('bg.jpg', 'rb') as f:
        background_bytes = f.read()

    res = det.slide_match(target_bytes, background_bytes)

    print('ddddorc ---> ', res)
    x_end = int(round(res['target'][0] / 2, 0))
    print('x_end:', x_end)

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
    print('track:', track)
    # 开始时间戳 - 结束时间戳  去轨迹数组最后一个时间 加上100毫秒
    time_end = track[len(track) - 1][2] + 100
    print('time_end:', time_end)

    ##轨迹数据的key
    tm = get_encrypt_content(track, "0569c403", "1")
    ## x_end/300
    tb = get_encrypt_content(x_end / 300, "59fcff86", "1")
    ###时间
    ly = get_encrypt_content(time_end, "65986a6b", "1")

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

    va_params = {"ostype": "web",
                 "act.os": "web_pc",
                 "rversion": "1.0.4",
                 "sdkver": "1.1.3",
                 "protocol": "184",
                 "model": "slide",
                 "captchaUuid": captchaUuid,
                 "organization": organization,
                 "rid": rid,
                 "dj": "7SnISxDhfjI%3D",
                 "wz": "ufdT5h7SVes%3D",
                 "sy": "lN908%2F15DcI%3D",
                 "callback": "sm_1742461964075",
                 "gp": "7kP9OL4ZRNU%3D",
                 "aj": "Z8JptdSbQHg%3D",
                 "fc": "2VKLJM6OJCc%3D",
                 "jp": "Wq4jwGqOHYM%3D",
                 "og": "IxbGpVfruz0%3D",
                 "tm": tm,
                 "tb": tb,
                 "ly": ly,
                 "uc": "b8IY1XIB1iA%3D",
                 }

    fverify_res = requests.get(va_url, headers=va_headers, params=va_params, verify=False)  # 设置代理为空
    print(fverify_res.text)
    # 使用正则表达式提取 JSON 部分
    match = re.search(r'\((.*)\)', fverify_res.text)
    if match:
        json_str = match.group(1)
        try:
            # 解析 JSON 字符串为 Python 字典
            json_obj = json.loads(json_str)
            json_obj["rid"] = rid
            print(json_obj)
            return json_obj
        except json.JSONDecodeError:
            print("无法解析 JSON 字符串。")
    else:
        print("未找到有效的 JSON 数据。")

    return "{}"
