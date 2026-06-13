# _*_ coding: utf-8 _*_
# Author: xiaoyin
# @Time   :2024/12/3 16:22
# @File   :g2.py
# @Description:无感验证也过了，就差滑块了
import re
import time
import string
import random
import json
from apps.common.encrypt import get_rt_sting, aes_encrypt
import hashlib
import requests
from loguru import logger
import uuid
from datetime import datetime, timedelta
from apps.common.parse_slide_image import get_distance
import base64


class TripWugan(object):
    def __init__(self, app_id: str, business_site, version):
        self.vid = self.get_vid()
        self.screen_info = {"resolution_width": 1512, "resolution_height": 982, "language": "zh-HK"}
        self.headers = {
            "Host": "ic.trip.com",
            "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "content-type": "application/json;charset=UTF-8",
            "accept": "*/*",
            "origin": "https://hk.trip.com",
            "referer": "https://hk.trip.com/",
            "accept-language": "zh-CN,zh;q=0.9",
        }
        self.guid = '09031077117217745594'
        self.cookies = {
            "EBK_CurrentLocale": "zh-CN",
            "CurrentLanguage": "SimpChinese",
            "GUID": self.guid,
            "UBT_VID": self.vid,
            "_RGUID": "fed5bcf1-a926-4c79-8470-b75f58c04c75"
        }
        self.rt_string = get_rt_sting(self.vid, self.headers['user-agent'])
        self.app_id = app_id
        self.business_site = business_site
        self.version = version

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

    def generate_params(self, url):
        params = {
            "rt": self.rt_string,
            "ua": self.headers['user-agent'],
            "p": "pc",
            "fp": "C9A79A-5FDC7A-DC0786",
            "vid": self.vid,
            "sfp": None,
            "identify": "aC9A79A-5FDC7A-DC0786",
            "svid": None,
            "guid": self.guid,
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
                     # "url": "https://hk.trip.com/flights/showfarefirst?dcity=psp&acity=yvr&ddate=2024-12-08&rdate=2024-12-11&triptype=ow&class=y&lowpricesource=searchform&quantity=1&searchboxarg=t&nonstoponly=off&locale=zh-HK&curr=HKD",
                     "url": url,
                     "ref": "", "title": "棕櫚泉至溫哥華特價機票 | Trip.com",
                     "keywords": "特價, 平, 便宜, 優惠, 機票, 搜尋航班, 搜尋機票, Trip.com,棕櫚泉至溫哥華，棕櫚泉至溫哥華航班，棕櫚泉至溫哥華機票，棕櫚泉至溫哥華特價機票，特價機票，Trip.com"},
            "device": {"width": 1512, "height": 982, "os": "", "pixelRatio": 2, "did": ""},
            "user": {"tid": "", "uid": "", "vid": ""}
        }
        params_string = json.dumps(params, separators=(',', ':'), ensure_ascii=False)
        return params_string

    def get_risk_inspect(self, oriurl, proxies):
        # aes_encrypt(params_string)
        params_string = self.generate_params(url=oriurl)
        url = "https://ic.trip.com/captcha/v4/risk_inspect"
        data = {
            "extend_param": "ak7Oj2doYMHGkXZ9ST5pJqzIQN4N+6HRGiw2huX5gy3W2z4SdmxYo8DAnErFs/6RL68pmA43TjHLsobngxvduiJRkGRKmIOqeHzW0cs6YG4=",
            "appid": self.app_id,
            "business_site": self.business_site,
            "version": self.version,
            "dimensions": aes_encrypt(params_string)
        }
        t = "appid=" + str(data['appid']) + "&business_site=" + data['business_site'] + "&version=" + data[
            'version'] + "&dimensions=" + data['dimensions'] + "&extend_param=" + \
            data['extend_param']
        sign = hashlib.md5(t.encode("utf-8")).hexdigest()
        data["sign"] = sign
        data = json.dumps(data, separators=(',', ':'))
        response = requests.post(url, headers=self.headers, data=data, proxies=proxies, verify=False).json()
        process_type = response.get('result', {}).get('risk_info', {}).get('process_type', '')
        logger.info(f'调用risk_inspect接口返回process_type:{process_type}')

        if response.get('message', '') == 'Success' and process_type == 'NONE':
            logger.info('无感验证成功...')
            token = response['result']['token']
            rid = response['result']['rid']
            return {
                'token': token,
                'rid': rid,
            }
        elif process_type == "JIGSAW":
            process_value = response["result"]['risk_info']['process_value']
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
            logger.info('验证码类型:滑块...')
            distance = get_distance(image_info['processed_image'], image_info['jigsaw_image']) - 1
            verify_msg = self.calculate_track(distance)
            image_info['verify_msg'] = verify_msg
            verify_result = self.verify_slide(image_info, proxies)
            verify_process_type = verify_result['result']['risk_info']['process_type']
            logger.info(f'滑块验证结果process_type:{verify_process_type}')

            if verify_result.get('message') == 'Success' and verify_process_type == 'NONE':
                token = verify_result['result']['token']
                rid = verify_result['result']['rid']
                slide_result = {
                    'token': token,
                    'rid': rid
                }
                logger.info('处理滑块成功...{}'.format(slide_result))
                return slide_result

    def get_risk_inspect_v1(self, proxies):
        # aes_encrypt(params_string)
        url = "https://ic.ctrip.com/captcha/risk_inspect?callback=captcha03402343759814703&extend_param=2V6x7pDkvcrysIz84iab1jG1VfOUuMWaHKrexYRjc4%2F8bIWQ6h1jguBc%2FTs6RsMwzHtkZILJxfFlkBP8sw6Naf0GWPLXfXzJmWqAq7eIraE%3D&appid=100008493&business_site=crm_nonmemberlogin_h5&version=1.0.18&dimensions=sjFrzOHAKuE8GW4kTS97aNLPG%2BbyTm3WM2g2fYyJQwN0US5ewZqBFofqRHAryzNsUWSy7QW9Vh%2FQUXv2CXQEWwfnyHNptL7acxarDbhoYUI1UlssTFo3d3EmqUXNjKqQc6w3GyDBMMZjeZ2T6lFfIFdXtnzds%2BGD5awNgwiagu%2F6wg6OhzlR4wxaJXSRAi7PwA4XgLKQRGFmFKhsGJxhJPCnNs3LuM1gqHkzq3ssoLQMmsMQvHV559fx4QuLnXLHLP7wcK5URMQ78bEsngWtngGelX0H9s1F85ltBnuTvmXlvL4k8u3ANpzvzsK8VkJHFKAWRtnkHDefTnPtdO5%2FKAZ3uImKJx4pwtEFILkl6Gp3Uyownw0JIxi6yqoQpr6qERcdFOVnVAOOem9EB9TNu4H03UX1exozYda%2FVJMw5qbIZACiTNtw2k%2BJpNOAJn7TJp0cDfDCPH5jJamfFQayhECFVgoRnJoWPksP%2BoPKnNT2zanlzTBXJGX3My5GCd1j%2BrT7gW4my5VXe8kdLuc9j5EUoUE17bVT%2FzZNyBuSn3yR4N3kcf8qfW3fMePDq54APCYhOgwa34J2DzVQaqx7CwG3dnNFQSWGuD933YHQ3Q2PU3PlVQa6HxRoU6tkPjfvcH0u2VtPEEz5Y6%2BuQHmItM3fIN0sOkKvcjYmYdupDvHfzxOAmovYHQN%2ByVe4nbzYMc2nHvEclE3OTR6rS6lgQKjQdpCHqzsTJDU0qTgtLR6%2F41VFniPfhXlyG8A2L8vezyYZl8%2FzjXX0EWnaen8xMqN7o6zvAMMkA%2FeAqKMtQmQeOzPoHupJwpo%2FGnX2R1dNY4pV2WGD2c2zWI7qfiiVpjSnD72Slf6bbbkwSNsNvxU3IWwx1H5lUMMPE2bpgRkzRiWoqMDq5x%2FXzp7mD5lfqnKX7m%2B8YLzwkpZ1w65Y%2FSmhHv%2FUb87H5adQRU5LyydXKP%2FA8U%2B1WjL%2BmodG9XZwR6%2Fvkm0e3yAAEuEDolMQCjqKoNN%2FltE%2FF0BF8cvN36uc5ftsUdlUeYOCFobGw7fv4oPYNJOH6i4%2FFR6HJ%2FyxzIHXbNU8rhpNcYAD%2FWv0nJKOxupMPheiAj34fckUAbGpNAALS5RLxMdRxW9fBI3uUQZVc6%2B76mJPqD6VAkOdvmJ5fmNNq%2FXep3hM2%2FZimNJ%2FZGkDQA6XJUM%2FAJ9aGbYuQHN95YUtwbGKwt0hElRylOG923TZEbPH6UKSpCs6t6ARyg%3D%3D&sign=17f71ef16cb48bd0e6dc4243c956b97f"
        headers = {
            "sec-ch-ua-platform": "\"macOS\"",
            "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "content-type": "application/json; charset=UTF-8",
            "accept": "*/*",
            "origin": "https://m.ctrip.com/",
            "referer": "https://m.ctrip.com/*"
        }
        response = requests.get(url, headers=headers, proxies=proxies, verify=False)
        ret_str = response.text
        if response.status_code != 200:
            logger.error("携程无感校验，返回状态码异常！！！！")

        match = re.search(r'\(\{(.*?)}\)', ret_str)
        if match:
            json_str = "{" + match.group(1) + "}"
            try:
                ret_json = json.loads(json_str)
                process_type = ret_json.get('result', {}).get('risk_info', {}).get('process_type', '')
                if ret_json.get('message', '') == 'Success' and process_type == 'NONE':
                    logger.info('无感验证成功...')
                    token = ret_json['result']['token']
                    rid = ret_json['result']['rid']
                    return {
                        'token': token,
                        'rid': rid,
                    }
                elif process_type == "SLIDER":
                    # process_value = response["result"]['risk_info']['process_value']
                    # processed_image = process_value['processed_image']
                    # jigsaw_image = process_value['jigsaw_image']
                    # rid = response["result"]['rid']
                    # token = response["result"]['token']
                    #
                    # image_info = {
                    #     'processed_image': base64.b64decode(processed_image),
                    #     'jigsaw_image': base64.b64decode(jigsaw_image),
                    #     'rid': rid,
                    #     'token': token,
                    #     'process_type': process_type
                    # }
                    logger.info('验证码类型:滑块...')
                    # distance = get_distance(image_info['processed_image'], image_info['jigsaw_image']) - 1
                    # verify_msg = self.calculate_track(distance)
                    # image_info['verify_msg'] = verify_msg
                    verify_result = self.verify_slide_v1(proxies)
                    if verify_result is None:
                        logger.error("验证码类型：滑块，验证失败！！！！")

                    verify_process_type = verify_result['result']['risk_info']['process_type']

                    logger.info(f'滑块验证结果process_type:{verify_process_type}')

                    if verify_result.get('message') == 'Success' and verify_process_type == 'NONE':
                        token = verify_result['result']['token']
                        rid = verify_result['result']['rid']
                        slide_result = {
                            'token': token,
                            'rid': rid
                        }
                        logger.info('处理滑块成功...{}'.format(slide_result))
                        return slide_result
                    else:
                        logger.info(f'处理滑块失败！！！')
                elif process_type == "ICON":
                    logger.error("滑块验证类型：图片点选暂不支持！！！")
                else:
                    logger.error(f"滑块验证类型：{process_type}暂不支持！！！")

            except json.JSONDecodeError as e:
                logger.error(f"JSON 解析错误: {e}")
        else:
            logger.error("未找到括号内的 JSON 字符串")

    def get_date_15_days_later(self):
        # 获取当前日期
        current_date = datetime.now()
        # 计算15天后的日期
        future_date = current_date + timedelta(days=15)
        # 格式化为 YYYY-MM-DD 格式
        return future_date.strftime("%Y-%m-%d")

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
        return json.dumps(dec_data, separators=(',', ':'))
        # return aaa

    def verify_slide(self, image_info, proxies):
        '''
        验证滑块
        :param image_info:
        :return:
        '''
        url = "https://ic.trip.com/captcha/v4/verify_jigsaw"
        dimensions = self.get_dimensions(self.headers["user-agent"], self.vid, self.guid)
        data = {
            "appid": self.app_id,
            "business_site": self.business_site,
            "token": image_info['token'],
            "rid": image_info['rid'],
            "version": self.version,
            "verify_msg": image_info['verify_msg'],
            "dimensions": aes_encrypt(dimensions),
            "extend_param": aes_encrypt(json.dumps(self.screen_info, separators=(',', ':'))),
        }
        t = "appid=" + str(data['appid']) + "&business_site=" + data['business_site'] + "&version=" + data[
            'version'] + "&verify_msg=" + data['verify_msg'] + "&dimensions=" + data['dimensions'] + "&extend_param=" + \
            data['extend_param'] + "&token=" + data['token'] + "&captcha_type=" + image_info['process_type']
        sign = hashlib.md5(t.encode("utf-8")).hexdigest()
        data["sign"] = sign
        data = json.dumps(data, separators=(',', ':'))
        response = requests.post(url, headers=self.headers, data=data, verify=False, proxies=proxies)
        if response.status_code == 200:
            return response.json()

    ## v1.x版本的校验滑块
    def verify_slide_v1(self, proxies):
        '''
        验证滑块
        :param image_info:
        :return:
        '''
        url = "https://ic.ctrip.com/captcha/risk_inspect?callback=captcha03402343759814703&extend_param=2V6x7pDkvcrysIz84iab1jG1VfOUuMWaHKrexYRjc4%2F8bIWQ6h1jguBc%2FTs6RsMwzHtkZILJxfFlkBP8sw6Naf0GWPLXfXzJmWqAq7eIraE%3D&appid=100008493&business_site=crm_nonmemberlogin_h5&version=1.0.18&dimensions=sjFrzOHAKuE8GW4kTS97aNLPG%2BbyTm3WM2g2fYyJQwN0US5ewZqBFofqRHAryzNsUWSy7QW9Vh%2FQUXv2CXQEWwfnyHNptL7acxarDbhoYUI1UlssTFo3d3EmqUXNjKqQc6w3GyDBMMZjeZ2T6lFfIFdXtnzds%2BGD5awNgwiagu%2F6wg6OhzlR4wxaJXSRAi7PwA4XgLKQRGFmFKhsGJxhJPCnNs3LuM1gqHkzq3ssoLQMmsMQvHV559fx4QuLnXLHLP7wcK5URMQ78bEsngWtngGelX0H9s1F85ltBnuTvmXlvL4k8u3ANpzvzsK8VkJHFKAWRtnkHDefTnPtdO5%2FKAZ3uImKJx4pwtEFILkl6Gp3Uyownw0JIxi6yqoQpr6qERcdFOVnVAOOem9EB9TNu4H03UX1exozYda%2FVJMw5qbIZACiTNtw2k%2BJpNOAJn7TJp0cDfDCPH5jJamfFQayhECFVgoRnJoWPksP%2BoPKnNT2zanlzTBXJGX3My5GCd1j%2BrT7gW4my5VXe8kdLuc9j5EUoUE17bVT%2FzZNyBuSn3yR4N3kcf8qfW3fMePDq54APCYhOgwa34J2DzVQaqx7CwG3dnNFQSWGuD933YHQ3Q2PU3PlVQa6HxRoU6tkPjfvcH0u2VtPEEz5Y6%2BuQHmItM3fIN0sOkKvcjYmYdupDvHfzxOAmovYHQN%2ByVe4nbzYMc2nHvEclE3OTR6rS6lgQKjQdpCHqzsTJDU0qTgtLR6%2F41VFniPfhXlyG8A2L8vezyYZl8%2FzjXX0EWnaen8xMqN7o6zvAMMkA%2FeAqKMtQmQeOzPoHupJwpo%2FGnX2R1dNY4pV2WGD2c2zWI7qfiiVpjSnD72Slf6bbbkwSNsNvxU3IWwx1H5lUMMPE2bpgRkzRiWoqMDq5x%2FXzp7mD5lfqnKX7m%2B8YLzwkpZ1w65Y%2FSmhHv%2FUb87H5adQRU5LyydXKP%2FA8U%2B1WjL%2BmodG9XZwR6%2Fvkm0e3yAAEuEDolMQCjqKoNN%2FltE%2FF0BF8cvN36uc5ftsUdlUeYOCFobGw7fv4oPYNJOH6i4%2FFR6HJ%2FyxzIHXbNU8rhpNcYAD%2FWv0nJKOxupMPheiAj34fckUAbGpNAALS5RLxMdRxW9fBI3uUQZVc6%2B76mJPqD6VAkOdvmJ5fmNNq%2FXep3hM2%2FZimNJ%2FZGkDQA6XJUM%2FAJ9aGbYuQHN95YUtwbGKwt0hElRylOG923TZEbPH6UKSpCs6t6ARyg%3D%3D&sign=17f71ef16cb48bd0e6dc4243c956b97f"
        response = requests.get(url, headers=self.headers, verify=False, proxies=proxies)
        if response.status_code == 200:
            ret_str = response.text
            match = re.search(r'\(\{(.*?)}\)', ret_str)
            if match:
                json_str = "{" + match.group(1) + "}"
                ret_json = json.loads(json_str)
                return ret_json
        else:
            logger.error(f"滑块验证失败！！response={response.text}")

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

    def get_proxy(self):
        # 不限量
        api_url = "http://api2.xkdaili.com/tools/XApi.ashx?apikey=XK275383A3E4454E6713&qty=1&format=txt&split=0&iv=0&sign=2b16084576892badded53399095cf188"
        proxy_ip = requests.get(api_url).text
        proxies = {
            "http": "http://{}".format(proxy_ip.strip("\n")),
            "https": "http://{}".format(proxy_ip.strip("\n"))
        }
        # proxies = {
        #     "http": "http://127.0.0.1:8888",
        #     "https": "http://127.0.0.1:8888",
        # }
        return proxies

    def xc_non_member_login(self, token, rid, proxies):
        '''
        可以试着传入session来获取cticket
        :param token:
        :param rid:
        :return:
        '''
        headers = {
            "Host": "hk.trip.com",
            "cache-control": "max-age=0",
            "sec-ch-ua-platform": "\"macOS\"",
            "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "currency": "HKD",
            "content-type": "application/json; charset=UTF-8",
            "locale": "zh-HK",
            "accept": "*/*",
            "origin": "https://hk.trip.com",
            "referer": "https://hk.trip.com/flights/*"
        }
        url = "https://hk.trip.com/restapi/soa2/27024/nonMemberLogin"
        data = {
            "accessCode": "IBUPCAUTEHNTICATE",
            "frontRiskInfo": {
                "token": token,
                "sliderVersion": self.version,
                "businessSite": self.business_site,
                "rid": rid
            },
            "clientInfo": {
                "locale": "zh-HK",
                "rmsToken": self.rt_string,
                "pageId": "10320667452"
            },
            "head": {
                "extension": [
                    {
                        "name": "group",
                        "value": "trip"
                    },
                    {
                        "name": "platform",
                        "value": "PC"
                    },
                    {
                        "name": "moduleName"
                    },
                    {
                        "name": "sdkName",
                        "value": "onlinePopup"
                    },
                    {
                        "name": "sdkVersion",
                        "value": "3.1.6"
                    },
                    {
                        "name": "platform",
                        "value": "PC"
                    },
                    {
                        "name": "sysCode",
                        "value": "999"
                    },
                    {
                        "name": "sequence",
                        "value": str(uuid.uuid4())
                    }
                ]
            }
        }
        data = json.dumps(data, separators=(',', ':'))
        for i in range(1):
            try:
                response = requests.post(url, headers=headers, cookies=self.cookies, data=data, proxies=proxies,
                                         verify=False)
                logger.info(response.cookies.get_dict())
                if response.json().get('returnCode') == 0:
                    logger.info('获取ticket登入成功...')
                    ticket = response.json().get('ticket')
                    expire_time_str = response.json().get('expireTime')
                    timestamp_str = expire_time_str.split("(")[1].split("+")[0]
                    expire_timestamp = int(timestamp_str) / 1000  # 转换为秒
                    dt = datetime.fromtimestamp(expire_timestamp)
                    expire_time = dt.strftime("%Y-%m-%d %H:%M:%S")
                    return {"ticket": ticket, "expire_time": expire_time}
            except:
                continue
        return None

    def xc_non_member_register_and_login_with_risk(self, token, rid, proxies):
        '''
        可以试着传入session来获取cticket
        :param token:
        :param rid:
        :return:
        '''
        headers = {
            "cache-control": "max-age=0",
            "sec-ch-ua-platform": "\"macOS\"",
            "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "content-type": "application/json; charset=UTF-8",
            "accept": "*/*",
            "origin": "https://m.ctrip.com",
            "referer": "https://m.ctrip.com/"
        }
        url = "https://passport.ctrip.com/gateway/api/soa2/15431/NonMemberRegisterAndLoginWithRisk"
        data = {"AccountHead": {"Token": token,
                                "SliderVersion": "1.0.18", "Platform": "h5", "Extension": {}},
                "Data": {"accountHead": {"sourceID": "1", "locale": "zh_CN", "group": "ctrip", "platform": "h5"},
                         "extendedProperties": {"rmsToken": "",
                                                "Referer": "https://m.ctrip.com/webapp/you/xgspoi/activityPoi/207/151242097.html?poiId=151242097&seo=0&isHideNavBar=YES&wxpopup=206&inpopup=true&popupfrom=trip_activity&sepopup=206&lasttraceid=4c330e51-2ea1-c8b7-5b67-174e9f231351&source=poi",
                                                "Url": "https://m.ctrip.com/webapp/tnt/booking?spotid=151242097&poiid=151242097&date=2025-07-19&selectDate=2025-07-19&token=TTD-01H4sIAAAAAAAAAFWOTQ%2BCMAyG%2F0vPO8ACIXDUg%2BEkidwMB2QlEOa67ENdjP%2FdadRg0kPz9unT3sFqcrWAKs1TnvGkLBi4oDEGDLQh4Yf3OGFwotunM2jJmwFrYaE6ljwvypyX3Wrhl2dJ%2FsqRtMTGkEbjwsdy7s2C7jChHKEae2mRAd4cKlGrkV6GOywYoIJxlg5NOw%2BR3xnyOhoYXHrp45%2BQ8SxWCg%2F25RWi2CsZNj4078srul1xdqLrlpRD6xqa%2F6Hu8QSahyIBHAEAAA%3D%3D&ext=source_gonglue&ext-butype=tkt&ext-shelfType=ticket&ext-IsCtripPreferred=&ext-shelfPage=shoplist&ext-sellingviewspotid=151242097&label=&hasDiscountInfo=false&hasElement=false&aid=&sid=&optid=92579529&ext-gsId=40&ext-gsName=%E6%BC%94%E5%87%BA%E7%A5%A8&lasttraceid=ee35348b-8ae0-b0d3-658f-178fe2033026",
                                                "UserAgent": headers.get("user-agent"),
                                                "clientID": ""}}}

        data = json.dumps(data)
        for i in range(1):
            try:
                response = requests.post(url, headers=headers, cookies=self.cookies, data=data, proxies=proxies,
                                         verify=False)
                logger.info(f"response={response.text}")
                ret_json = response.json()
                if ret_json.get('ReturnCode') == 0:
                    logger.info('获取ticket登入成功...')
                    result_data_str = ret_json.get('Result', {})
                    ret_data_json = json.loads(result_data_str)

                    ticket = ret_data_json.get("ticket", "")
                    expire_time_str = ret_data_json.get("expireTime", "")
                    timestamp_str = expire_time_str.split("(")[1].split("+")[0]
                    expire_timestamp = int(timestamp_str) / 1000  # 转换为秒
                    dt = datetime.fromtimestamp(expire_timestamp)
                    expire_time = dt.strftime("%Y-%m-%d %H:%M:%S")
                    return {"ticket": ticket, "expire_time": expire_time}
            except:
                continue
        return None

    def get_future_dates(self):
        """获取当前时间的 15 天后和 18 天后的日期"""
        today = datetime.now()
        date_15_days_later = today + timedelta(days=15)
        date_18_days_later = today + timedelta(days=18)
        return date_15_days_later.strftime('%Y-%m-%d'), date_18_days_later.strftime('%Y-%m-%d')

    ##机票高版本：2.0.22 的滑块验证
    def get_ticket_v2(self, proxies=None):
        ddate, rdate = self.get_future_dates()
        ori_url = f'https://hk.trip.com/flights/showfarefirst?dcity=yvr&acity=yto&ddate={ddate}&rdate={rdate}&triptype=ow&class=y&lowpricesource=searchform&quantity=1&searchboxarg=t&nonstoponly=off&locale=zh-HK&curr=HKD'
        logger.info(ori_url)
        risk_info = self.get_risk_inspect(ori_url, proxies)
        if risk_info is None:
            logger.error('无感验证+滑块验证失败...')
            return None
        token = risk_info.get('token')
        rid = risk_info.get('rid')
        return self.xc_non_member_login(token, rid, proxies)

    ##门票低版本：1.0.18的滑块验证
    def get_ticket_v1(self, proxies=None):
        ddate, rdate = self.get_future_dates()
        # ori_url = f'https://hk.trip.com/flights/showfarefirst?dcity=yvr&acity=yto&ddate={ddate}&rdate={rdate}&triptype=ow&class=y&lowpricesource=searchform&quantity=1&searchboxarg=t&nonstoponly=off&locale=zh-HK&curr=HKD'
        # logger.info(ori_url)
        risk_info = self.get_risk_inspect_v1(proxies)
        if risk_info is None:
            logger.error('v1版本无感验证+滑块验证失败...')
            return None
        token = risk_info.get('token')
        rid = risk_info.get('rid')
        return self.xc_non_member_register_and_login_with_risk(token, rid, proxies)
#
# if __name__ == '__main__':
#     TripWugan().get_ticket_v2()
