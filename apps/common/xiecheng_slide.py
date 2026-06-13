# _*_ coding: utf-8 _*_
# Author: xiaoyin
# @Time   :2024/11/25 17:03
# @File   :xiecheng_slide.py
# @Description:携程滑块
import hashlib
import random
import time
import string
from apps.common.encrypt import aes_encrypt, get_rt_sting
import json
from datetime import datetime, timedelta
import requests
import base64
from apps.common.parse_slide_image import get_distance
from loguru import logger


class XieChengSlide(object):

    def __init__(self):
        self.screen_info = {"resolution_width": 1512, "resolution_height": 982, "language": "zh-HK"}
        self.headers = {
            "accept": "*/*",
            "accept-language": "zh-CN,zh;q=0.9",
            "cache-control": "no-cache",
            "content-type": "application/json;charset=UTF-8",
            "origin": "https://hk.trip.com",
            "pragma": "no-cache",
            "priority": "u=1, i",
            "referer": "https://hk.trip.com/",
            "sec-ch-ua": "\"Google Chrome\";v=\"131\", \"Chromium\";v=\"131\", \"Not_A Brand\";v=\"24\"",
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": "\"macOS\"",
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-site",
            "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        }
        # self.vid = self.get_vid()
        self.vid = '1732608617268.4409IiDpd3mc'
        self.guid = '09034152419782979109'

    def get_vid(self):
        '''
        随即生成vid
        '''
        date_now = str(int(time.time() * 1000))
        e = 12
        r = string.digits + string.ascii_uppercase + string.ascii_lowercase
        t = format(random.randint(0, 0xFFFF), '04x')  # Generates a 4-character hexadecimal string
        n = ''.join(random.choice(r) for _ in range(e - len(t)))
        return date_now + '.' + t + n

    def get_date_15_days_later(self):
        # 获取当前日期
        current_date = datetime.now()
        # 计算15天后的日期
        future_date = current_date + timedelta(days=15)
        # 格式化为 YYYY-MM-DD 格式
        return future_date.strftime("%Y-%m-%d")

    def generate_random_string(self, x=32, t=0):
        '''
        生成随机的字符串
        Args:
            x: 需要生成多少位数的字符串：int
            t: 使用哪个来生成

        Returns:

        '''
        n = ""
        a = ["ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789",
             "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
             "0123456789",
             "0123456789abcdef"][t]
        c = len(a)
        for _ in range(x):
            n += a[random.randint(0, c - 1)]
        return n

    def get_dimensions(self, ua, vid, guid):
        timestemp = self.get_date_15_days_later()
        dec_url = f"https://hk.trip.com/flights/showfarefirst?flighttype=OW&dcity=PSP&acity=YVR&ddate={timestemp}&quantity=1&class=Y&NonstopOnly=off&from=undefined&lowpricesource=historySearch&locale=zh-HK&curr=HKD"

        dec_data = {
            "rt": get_rt_sting(vid, ua),
            "ua": ua,
            "p": "pc",
            "fp": "C9A79A-5FDC7A-DC0786",
            "vid": vid,
            "identify": "aC9A79A-5FDC7A-DC0786",
            "guid": guid,
            "h5_duid": None,
            "pc_duid": None,
            "hb_uid": None,
            "pc_uid": None,
            "h5_uid": None,
            "infosec_openid": None,
            "device_id": self.generate_random_string(32, 3),
            "client_id": self.generate_random_string(32, 0),
            "pid": self.generate_random_string(16, 2),
            "sid": self.generate_random_string(16, 1),
            "login_uid": self.generate_random_string(10, 2),
            "client_type": "PC",
            "site": {"type": "PC",
                     "url": dec_url,
                     "ref": "", "title": "棕櫚泉至溫哥華特價機票 | Trip.com",
                     "keywords": "特價, 平, 便宜, 優惠, 機票, 搜尋航班, 搜尋機票, Trip.com,棕櫚泉至溫哥華，棕櫚泉至溫哥華航班，棕櫚泉至溫哥華機票，棕櫚泉至溫哥華特價機票，特價機票，Trip.com"},
            "device": {"width": 1512, "height": 982, "os": "", "pixelRatio": 2, "did": ""},
            "user": {"tid": "", "uid": "", "vid": ""}}
        # aaa = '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'
        return json.dumps(dec_data, separators=(',', ':'))
        # return aaa

    def get_tracks(self, distance, tt):
        """
        生成滑动轨迹
        """
        _y = 0
        tracks_1 = list()
        y, v, t, current = 0, 0, 1, 0
        mid = distance * 0.7
        # exceed = random.randint(5, 15)
        # z = random.randint(30, 100)
        z = 0
        while current < distance:
            if current < mid / 2:
                a = 2
            elif current < mid:
                a = 3
            else:
                a = -3
            a /= 2
            v0 = v
            s = random.choice([1, 2, 3, 0, 0, 0])
            current += int(s)
            v = v0 + a * t
            y = _y + random.randint(-2, 3)
            z = z + random.randint(1, 8)
            if current > distance:
                current = distance
            tracks_1.append([current, y, tt + z])

        jigsawSlidingTrack = []
        slidingTrack = []
        for i, x in enumerate(tracks_1):
            jigsawSlidingTrack.append({
                'x': x[0] + 550,
                'y': x[1] + 553,
                't': x[2]
            })
        for i, x in enumerate(tracks_1):
            slidingTrack.append({
                'x': x[0] + 550,
                'y': x[1] + 553,
            })

        jigsawSlidingTrack.append(jigsawSlidingTrack[-1])
        slidingTrack.append(slidingTrack[-1])
        start_t = tt - 1150
        preJigsawSlidingTrack = [
            {"x": 631, "y": 357}, {"x": 630, "y": 358}, {"x": 630, "y": 359}, {"x": 629, "y": 361},
            {"x": 628, "y": 362}, {"x": 626, "y": 365}, {"x": 625, "y": 368}, {"x": 623, "y": 371},
            {"x": 620, "y": 375}, {"x": 618, "y": 380}, {"x": 615, "y": 385}, {"x": 612, "y": 391},
            {"x": 610, "y": 396}, {"x": 607, "y": 402}, {"x": 604, "y": 408}, {"x": 602, "y": 414},
            {"x": 599, "y": 421}, {"x": 597, "y": 429}, {"x": 594, "y": 436}, {"x": 591, "y": 443},
            {"x": 589, "y": 450}, {"x": 587, "y": 457}, {"x": 585, "y": 462}, {"x": 584, "y": 466},
            {"x": 583, "y": 469}, {"x": 581, "y": 473}, {"x": 580, "y": 476}, {"x": 578, "y": 480},
            {"x": 577, "y": 484}, {"x": 576, "y": 487}, {"x": 575, "y": 491}, {"x": 574, "y": 494},
            {"x": 573, "y": 497}, {"x": 572, "y": 500}, {"x": 571, "y": 502}, {"x": 571, "y": 503},
            {"x": 571, "y": 505}, {"x": 571, "y": 506}, {"x": 570, "y": 511}, {"x": 569, "y": 513},
            {"x": 569, "y": 514}, {"x": 568, "y": 516}, {"x": 568, "y": 518}, {"x": 568, "y": 520},
            {"x": 566, "y": 523}, {"x": 565, "y": 525}, {"x": 564, "y": 527}, {"x": 563, "y": 530},
            {"x": 562, "y": 532}, {"x": 562, "y": 533}, {"x": 561, "y": 535}, {"x": 560, "y": 537},
            {"x": 560, "y": 538}, {"x": 559, "y": 539}, {"x": 559, "y": 540}, {"x": 559, "y": 540},
            {"x": 558, "y": 541}, {"x": 558, "y": 541}, {"x": 558, "y": 542}, {"x": 558, "y": 542},
            {"x": 557, "y": 543}, {"x": 557, "y": 544}, {"x": 557, "y": 544}, {"x": 556, "y": 545},
            {"x": 556, "y": 545}, {"x": 556, "y": 545}, {"x": 556, "y": 546}, {"x": 556, "y": 546},
            {"x": 556, "y": 546}, {"x": 556, "y": 546}, {"x": 556, "y": 546}, {"x": 555, "y": 546},
            {"x": 555, "y": 547}, {"x": 555, "y": 547}, {"x": 555, "y": 547}, {"x": 555, "y": 547},
            {"x": 555, "y": 548}, {"x": 555, "y": 548}, {"x": 554, "y": 548}, {"x": 554, "y": 549},
            {"x": 554, "y": 549}, {"x": 554, "y": 549}, {"x": 553, "y": 550}, {"x": 553, "y": 550},
            {"x": 553, "y": 550}, {"x": 553, "y": 551}, {"x": 553, "y": 551}, {"x": 553, "y": 551},
            {"x": 552, "y": 551}, {"x": 552, "y": 551}, {"x": 552, "y": 551}, {"x": 552, "y": 551},
            {"x": 552, "y": 551}, {"x": 552, "y": 552}, {"x": 551, "y": 552}, {"x": 551, "y": 552},
            {"x": 551, "y": 552, }, {"x": 551, "y": 552}
        ]
        preJigsawSlidingList = []
        for i in preJigsawSlidingTrack:
            dic = {}
            dic['x'] = i['x']
            dic['y'] = i['y']
            dic['t'] = start_t
            start_t += random.randint(8, 10)
            preJigsawSlidingList.append(dic)
        data = {
            'jigsawSlidingTrack': jigsawSlidingTrack,
            'slidingTrack': slidingTrack,
            'preJigsawSlidingTrack': preJigsawSlidingList
        }
        return data

    def calculate_track(self, distance):
        '''
        构造track
        :param distance:
        :return:
        '''
        st = int(time.time() * 1000)
        tracks = self.get_tracks(distance=distance, tt=st)
        slidingTime = tracks['jigsawSlidingTrack'][-1]['t'] - st
        track = {
            "st": st,
            "slidingTime": slidingTime,
            "display": "1512x982",
            "keykoardTrack": [],
            "jigsawKeyboardEventExist": False,
            "jigsawPicWidth": 426,
            "jigsawPicHeight": 213,
            "jigsawViewDuration": 59792,
            "slidingTrack": tracks['slidingTrack'],
            "timezone": -480,
            "flashState": False,
            "language": "zh-CN",
            "platform": "MacIntel",
            "cpuClass": None,
            "hasSessStorage": True,
            "hasLocalStorage": True,
            "hasIndexedDB": True,
            "hasDataBase": False,
            "doNotTrack": False,
            "touchSupport": False,
            "mediaStreamTrack": True,
            "value": int(distance / 426 * 300),
            "preJigsawSlidingTrack": tracks["preJigsawSlidingTrack"],
            "jigsawSlidingTrack": tracks["jigsawSlidingTrack"]
        }
        return aes_encrypt(json.dumps(track, separators=(',', ':')))

    def get_pic_info(self, proxy):
        url = "https://ic.trip.com/captcha/v4/risk_inspect"
        dimensions = self.get_dimensions(self.headers["user-agent"], self.vid, self.guid)
        data = {
            "extend_param": aes_encrypt(json.dumps(self.screen_info, separators=(',', ':'))),
            "appid": 100014851,  # 固定
            "business_site": "ibu_airticketsbook_online_pic",  # 固定
            "version": "1.0.9",
            "dimensions": aes_encrypt(dimensions)
        }
        sign_str = "appid=" + str(data["appid"]) + "&business_site=" + data["business_site"] + "&version=" + data[
            "version"] + "&dimensions=" + data["dimensions"] + "&extend_param=" + data["extend_param"]

        sign = hashlib.md5(sign_str.encode("utf-8")).hexdigest()
        data["sign"] = sign
        data = json.dumps(data, separators=(',', ':'))
        response = requests.post(url, headers=self.headers, data=data, proxies=proxy, verify=False)
        response = response.json()
        if response.get('message') == 'Success':
            process_value = response["result"]['risk_info']['process_value']
            process_type = response["result"]['risk_info']['process_type']
            processed_image = process_value['processed_image']
            jigsaw_image = process_value['jigsaw_image']
            rid = response["result"]['rid']
            token = response["result"]['token']

            image_info = {
                'processed_image': base64.b64decode(processed_image),
                'jigsaw_image': base64.b64decode(jigsaw_image),
                'rid': rid,
                'token': token,
                'process_type': process_type
            }
            return image_info
        else:
            logger.error('获取验证码失败...')

    def get_slide_result(self, proxy):
        '''
        可能会有存在处理滑块失败的情况，这里就判断一下，如果失败，就重试
        :return:
        '''
        for i in range(3):
            image_info = self.get_pic_info(proxy)
            if image_info['process_type'] == "JIGSAW":
                logger.info('验证码类型:滑块...')
                distance = get_distance(image_info['processed_image'], image_info['jigsaw_image']) - 1
                verify_msg = self.calculate_track(distance)
                image_info['verify_msg'] = verify_msg
                verify_result = self.verify_slide(image_info, proxy)
                if verify_result.get('message') == 'Success' and verify_result['result']['risk_info'][
                    'process_type'] == 'NONE':
                    token = verify_result['result']['token']
                    rid = verify_result['result']['rid']
                    slide_result = {
                        'token': token,
                        'rid': rid
                    }
                    logger.info('处理滑块成功...{}'.format(slide_result))
                    return slide_result
                else:
                    logger.error('处理滑块失败')
                    continue

    def verify_slide(self, image_info, proxy):
        '''
        验证滑块
        :param image_info:
        :return:
        '''
        url = "https://ic.trip.com/captcha/v4/verify_jigsaw"
        dimensions = self.get_dimensions(self.headers["user-agent"], self.vid, self.guid)
        data = {
            "appid": 100014851,
            "business_site": "ibu_airticketsbook_online_pic",
            "token": image_info['token'],
            "rid": image_info['rid'],
            "version": "1.0.9",
            "verify_msg": image_info['verify_msg'],
            "dimensions": aes_encrypt(dimensions),
            # "dimensions": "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",
            "extend_param": aes_encrypt(json.dumps(self.screen_info, separators=(',', ':'))),
        }
        # 'appid=100014851&business_site=ibu_airticketsbook_online_pic&version=1.0.9&verify_msg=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&dimensions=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&extend_param=ak7Oj2doYMHGkXZ9ST5pJqzIQN4N+6HRGiw2huX5gy3W2z4SdmxYo8DAnErFs/6RL68pmA43TjHLsobngxvduiJRkGRKmIOqeHzW0cs6YG4=&token=p1769ef157326cefae58e67b84fa6b293d13c0502aee9!REGION!SIN&captcha_type=JIGSAW'
        t = "appid=" + str(data['appid']) + "&business_site=" + data['business_site'] + "&version=" + data[
            'version'] + "&verify_msg=" + data['verify_msg'] + "&dimensions=" + data['dimensions'] + "&extend_param=" + \
            data['extend_param'] + "&token=" + data['token'] + "&captcha_type=" + image_info['process_type']
        sign = hashlib.md5(t.encode("utf-8")).hexdigest()
        data["sign"] = sign
        data = json.dumps(data, separators=(',', ':'))
        response = requests.post(url, headers=self.headers, data=data, verify=False, proxies=proxy)
        if response.status_code == 200:
            return response.json()

    def __ease_out_expo(self, sep):
        if sep == 1:
            return 1
        else:
            return 1 - pow(2, -10 * sep)

    def get_slide_track(self, distance):
        """
        根据滑动距离生成滑动轨迹
        :param distance: 需要滑动的距离
        :return: 滑动轨迹<type 'list'>: [[x,y,t], ...]
            x: 已滑动的横向距离
            y: 已滑动的纵向距离, 除起点外, 均为0
            t: 滑动过程消耗的时间, 单位: 毫秒
        """

        if not isinstance(distance, int) or distance < 0:
            raise ValueError(f"distance类型必须是大于等于0的整数: distance: {distance}, type: {type(distance)}")
        # 初始化轨迹列表
        slide_track = [
            [random.randint(-50, -10), random.randint(-50, -10), 0],
            [0, 0, 0],
        ]
        # 共记录count次滑块位置信息,总共记录多少次滑块信息
        if distance > 100:
            count = 20 + int(distance / 2)
        else:
            count = 10 + int(distance / 2)
        # 初始化滑动时间
        t = random.randint(50, 100)
        # 记录上一次滑动的距离
        _x = 0
        _y = 0
        for i in range(count):
            # 已滑动的横向距离
            x = round(self.__ease_out_expo(i / count) * distance)
            # 滑动过程消耗的时间
            t += random.randint(5, 10)
            if x == _x:
                continue
            slide_track.append([x, _y, t])
            _x = x
        # 最后一次轨迹会重复
        slide_track.append(slide_track[-1])
        return slide_track

    def subtract_arrays(self, arr):
        '''
        获取需要位移的数组
        :param arr:
        :return:
        '''
        # 获取数组的长度
        num_cols = len(arr[0])
        result = [[0 for _ in range(num_cols)] for _ in range(len(arr) - 1)]
        for i in range(len(arr) - 1):
            for j in range(num_cols):
                result[i][j] = arr[i + 1][j] - arr[i][j]
        return result

    def get_track_result(self, processed_image, jigsaw_image):
        distance = get_distance(processed_image, jigsaw_image, im_show=False)
        track = self.get_slide_track(distance)[1:]
        return self.subtract_arrays(track)


if __name__ == '__main__':
    spider = XieChengSlide()
    track = spider.get_slide_result()
    logger.info(track)
