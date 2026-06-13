# encoding=utf-8
import os
import re
import json
import binascii
import time
import uuid
from curl_cffi import requests

from pro_software_main.platform.traveloka.aws_waf_token import GenerateSolutionMetadata

session = requests.Session()
session.proxies = {
    "https": "http://127.0.0.1:9000",
    "http": "http://127.0.0.1:9000",
}
session.verify = False


class TransferToWebkitForm:

    @staticmethod
    def choose_boundary() -> str:
        """
        Our embarrassingly-simple replacement for mimetools.choose_boundary.
        """
        return binascii.hexlify(os.urandom(16)).decode()

    @staticmethod
    def encode_multipart_formdata_self(fields: list, boundary=None):
        '''
        :param fields:
        :param boundary:
        :return:
        '''
        if boundary is None:
            boundary = '------WebKitFormBoundaryZ9owKqVu9SXax7MG'
        webkitformStr = ''
        for _ in fields:
            webkitformStr += f'''{boundary}\r\nContent-Disposition: form-data; name="{_['name']}"\r\n\r\n{_['val']}\r\n'''
        webkitformStr += f'''{boundary}--\r\n'''
        content_type = f"multipart/form-data; boundary={boundary[2:]}"
        return webkitformStr, content_type


class GenerateToken:
    USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36"
    SEC_CH_UA = '"Google Chrome";v="129", "Not=A?Brand";v="8", "Chromium";v="129"'

    def __init__(self, proxies=None):
        self.aws_waf_token = None
        self.proxies = proxies

    def req_challenge(self):
        url = "https://d9253bf4bdfd.edge.sdk.awswaf.com/d9253bf4bdfd/1fcfec27aa97/challenge.compact.js"
        headers = {
            "User-Agent": GenerateToken.USER_AGENT,
            "Accept-Encoding": "gzip, deflate, br, zstd",
            "pragma": "no-cache",
            "cache-control": "no-cache",
            "sec-ch-ua-platform": "\"Windows\"",
            "sec-ch-ua": GenerateToken.SEC_CH_UA,
            "sec-ch-ua-mobile": "?0",
            "sec-fetch-site": "cross-site",
            "sec-fetch-mode": "no-cors",
            "sec-fetch-dest": "script",
            "sec-fetch-storage-access": "active",
            "referer": "https://www.traveloka.com/",
            "accept-language": "zh-CN,zh;q=0.9"
        }
        response = session.get(
            url,
            headers=headers,
            timeout=6,
            proxies=self.proxies,
            verify=False
        )

        _input = re.findall(r"eyJ[A-Za-z0-9+/=]+?'", response.text)[0][:-1]
        all_strings = re.findall("'([A-Za-z0-9+\-/=]+?)'", response.text)
        filter_string_by_length = list(filter(lambda x: len(x) >= 14, all_strings))
        sub_strings = filter_string_by_length[
                      filter_string_by_length.index(_input) - 2: filter_string_by_length.index(_input) + 3]
        final_strings = list(filter(lambda x: '123456789' not in x, sub_strings))
        last_string_list = []
        for _ in final_strings:
            if "-" in _:
                last_string_list.append(_)
            if len(_) >= 35:
                last_string_list.append(_)
        # if len(last_string_list) != 2:
        #     raise

        _input = last_string_list[0]
        _hmac = last_string_list[1]
        _region = "ap-east-1"
        print(f"匹配到的：hmac:【{_hmac}】,input:【{_input}】,region:{_region}")

        return {
            "input": _input,
            "hmac": _hmac,
            "region": _region
        }

    def mp_verify(self, solution_metadata):
        url = "https://d9253bf4bdfd.edge.sdk.awswaf.com/d9253bf4bdfd/1fcfec27aa97/mp_verify"
        headers = {
            "User-Agent": GenerateToken.USER_AGENT,
            "Accept-Encoding": "gzip, deflate, br, zstd",
            "pragma": "no-cache",
            "cache-control": "no-cache",
            "sec-ch-ua-platform": "\"Windows\"",
            "sec-ch-ua": GenerateToken.SEC_CH_UA,
            "sec-ch-ua-mobile": "?0",
            "origin": "https://www.traveloka.com",
            "sec-fetch-site": "cross-site",
            "sec-fetch-mode": "cors",
            "sec-fetch-dest": "empty",
            "referer": "https://www.traveloka.com/",
            "accept-language": "zh-CN,zh;q=0.9",
            "priority": "u=1, i"
        }

        ##测试
        fields = [
            {'name': 'solution_data', 'val': ('A' * 1366) + "=="},
            {'name': 'solution_metadata',
             'val': json.dumps(solution_metadata, separators=(',', ':'), ensure_ascii=False)},
        ]
        webKitFormBoundaryValue, contentType = TransferToWebkitForm.encode_multipart_formdata_self(fields)
        headers['Content-Type'] = contentType

        response = session.post(
            url,
            headers=headers,
            data=webKitFormBoundaryValue,
            timeout=60,
            proxies=self.proxies,
            verify=False
        )
        return json.loads(response.text)

    def run(self):
        challenge_param = self.req_challenge()

        solution_metadata = GenerateSolutionMetadata(
            domain="www.traveloka.com",
            referrer="https://www.traveloka.com/",
            location="https://www.traveloka.com/",
            userAgent=GenerateToken.USER_AGENT
        ).run(challenge_param)
        verify_result = self.mp_verify(solution_metadata)
        self.aws_waf_token = verify_result["token"]
        # print(f"获取到的token:【{self.aws_waf_token}】")
        return self.aws_waf_token


def search_flight_data(origin_code, destination_code, departure_date, search_id=None,
                       retry_count=0):
    # 如果没有传入search_id，则生成新的
    if search_id is None:
        search_id = str(uuid.uuid4())

    headers = {
        "User-Agent": GenerateToken.USER_AGENT,
        "Accept-Encoding": "gzip, deflate, br, zstd",
        "Content-Type": "application/json",
        "pragma": "no-cache",
        "cache-control": "no-cache",
        "x-route-prefix": "zh-en",
        "sec-ch-ua-platform": "\"Windows\"",
        "t-a-v": "262276",
        "tv-clientsessionid": "T1-web.01KPAFRS3KQMS4STFS0DW0W8JB",
        "sec-ch-ua": GenerateToken.SEC_CH_UA,
        "sec-ch-ua-mobile": "?0",
        "tv-country": "EN",
        "x-client-interface": "desktop",
        "www-app-version": "release_webfpr_20260410-f3e2ef718c",
        "fpr-search-id": "956682a0-1a90-4fbb-853a-36901ed9db5c",
        "tv-currency": "USD",
        "tv-mcc-id": "01KPAN5JE0B8J7YCZCRTA4MKCK",
        "x-domain": "flight",
        "tv-language": "zh_EN",
        "x-did": "MDFLUDg1TTdXRE03UUVQQkRZNjZSR0tQRFQ=",
        "origin": "https://www.traveloka.com",
        "sec-fetch-site": "same-origin",
        "sec-fetch-mode": "cors",
        "sec-fetch-dest": "empty",
        "referer": "https://www.traveloka.com/zh-en/flight/fullsearch?ap=JKTA.DPS&dt=22-04-2026.NA&ps=1.0.0&sc=ECONOMY",
        "accept-language": "zh-CN,zh;q=0.9",
        "priority": "u=1, i"
    }
    url = "https://www.traveloka.com/api/v2/flight/search/initial"
    data = {
        "fields": [],
        "data": {
            "tripType": "ONE_WAY",
            "seatPublishedClass": "ECONOMY",
            "journeys": [
                {
                    "originCode": origin_code,
                    "destinationCode": destination_code,
                    "departureDate": departure_date
                }
            ],
            "journeyIndex": 0,
            "selectedFlights": [],
            "numSeats": {
                "numAdults": 1,
                "numChildren": 0,
                "numInfants": 0
            },
            "searchId": search_id,
            "currency": "USD",
            "additionalData": {
                "utmId": None,
                "utmSource": None,
                "utmIdMarketing": None,
                "pageName": "SEARCH_RESULT",
                "searchSource": "ONE_WAY",
                "visitId": "2667a92f-233c-427c-9745-0d3b854a8c27",
                "usePromoFinder": True,
                "useDateFlow": False,
                "isBreakSmartCombo": False,
                "prefetchFlag": False
            },
            "filter": {
                "standAlone": True
            },
            "inventoryPricingDisplayType": "INDEPENDENT",
            "sharedFlights": [],
            "trackingMap": {}
        },
        "clientInterface": "desktop"
    }

    data = json.dumps(data, separators=(',', ':'))
    response = session.post(url, headers=headers, data=data)
    print(f"查询航线：{origin_code} - {destination_code}，响应状态码: {response.status_code}")

    # 处理403状态码：直接重试一次
    if response.status_code == 403:
        print(f"查询航线：{origin_code} - {destination_code}，收到403状态码，等待2秒后重试...")
        time.sleep(2)
        response = session.post(url, headers=headers, data=data)
        print(f"查询航线：{origin_code} - {destination_code}，重试后响应状态码: {response.status_code}")

    # 处理405状态码：重新获取token后再试一次
    if response.status_code == 405 or response.status_code == 202:
        print(f"查询航线：{origin_code} - {destination_code}，重新获取AWS WAF Token...")
        # ##tvl_tvs存入到session
        # session.cookies.clear()
        # get_tvl_tvs(aws_waf_token)
        # new_aws_waf_token = GenerateToken().run()
        # ##设置到cookie中去
        # session.cookies.set("aws-waf-token", new_aws_waf_token)
        # print(f"查询航线：{origin_code} - {destination_code}，获取到新token:【{new_aws_waf_token}】")
        # time.sleep(1)
        # response = session.post(url, headers=headers, data=data)
        # print(f"查询航线：{origin_code} - {destination_code}，重试后响应状态码: {response.status_code}")

    if response.status_code != 200:
        print(f"查询航线：{origin_code} - {destination_code}，请求错误: {response.status_code}")
        return None

    ret_json = response.json()
    refresh_delay = ret_json.get("data", {}).get("meta", {}).get("refreshDelay", "")

    # 如果重试次数已达到3次，退出
    if retry_count >= 3:
        print(f"查询航线：{origin_code} - {destination_code}，已达到最大重试次数(3次)，停止查询")
        return None

    # 如果refresh_delay = 2。则递归调用，使用相同的search_id，重试次数+1
    if refresh_delay == "2":
        print(f"查询航线：{origin_code} - {destination_code}，搜索未完成，第{retry_count + 1}次重试，等待3秒...")
        time.sleep(3)
        # 递归调用，使用相同的search_id，重试次数+1
        return search_flight_data(
            origin_code,
            destination_code,
            departure_date,
            search_id=search_id,
            retry_count=retry_count + 1
        )

    # search_completed不为true，解析数据
    print("开始解析航班数据...")
    search_results = ret_json.get("data", {}).get("searchResults", [])
    print(f"查询航线：{origin_code} - {destination_code}，总共查询到:【{len(search_results)}】条航班记录！！！")
    return search_results


def get_tvl_tvs(aws_waf_token):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36 Edg/138.0.0.0",
        "Accept-Encoding": "gzip, deflate, br, zstd",
        "Content-Type": "application/json",
        "x-route-prefix": "en-en",
        "www-app-version": "release_webdlp_20260409-ddeb2f6be2",
        "sec-ch-ua-platform": "\"Windows\"",
        "t-a-v": "262276",
        "tv-clientsessionid": "T1-web.01KPAQ8JQYVAT8CR5VA6QFTG0N",
        "tv-currency": "USD",
        "sec-ch-ua": "\"Not)A;Brand\";v=\"8\", \"Chromium\";v=\"138\", \"Microsoft Edge\";v=\"138\"",
        "sec-ch-ua-mobile": "?0",
        "tv-country": "EN",
        "tv-mcc-id": "01KPAQ8JQMK0YVKARZ5Q7W0MTX",
        "x-domain": "user",
        "tv-language": "en_EN",
        "x-client-interface": "desktop",
        "origin": "https://www.traveloka.com",
        "sec-fetch-site": "same-origin",
        "sec-fetch-mode": "cors",
        "sec-fetch-dest": "empty",
        "referer": "https://www.traveloka.com/en-en",
        "accept-language": "zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6",
        "priority": "u=1, i"
    }
    cookies = {
        "aws-waf-token": aws_waf_token,
    }
    url = "https://www.traveloka.com/api/v2/user/context/web"
    data = {
        "clientInterface": "desktop",
        "data": {
            "client": "MOBILE_WEB",
            "info": {
                "User-Agent": GenerateToken.USER_AGENT
            },
            "query": {}
        },
        "context": {},
        "fields": []
    }
    data = json.dumps(data, separators=(',', ':'))
    response = session.post(url, headers=headers, data=data)

    print(f"获取tvl_tvs响应: {response.text}")
    print(f"获取tvl_tvs状态: {response}")


if __name__ == "__main__":
    proxies = {
    "https": "http://127.0.0.1:9000",
    "http": "http://127.0.0.1:9000",
}


    aws_waf_token = GenerateToken(proxies=proxies).run()
    print(f"获取到的token:【{aws_waf_token}】")


    get_tvl_tvs(aws_waf_token)

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36",
        "Accept-Encoding": "gzip, deflate, br, zstd",
        "Content-Type": "application/json",
        "pragma": "no-cache",
        "cache-control": "no-cache",
        "x-route-prefix": "zh-en",
        "sec-ch-ua-platform": "\"Windows\"",
        "t-a-v": "262276",
        "tv-clientsessionid": "T1-web.01KPAFRS3KQMS4STFS0DW0W8JB",
        "sec-ch-ua": "\"Google Chrome\";v=\"129\", \"Not=A?Brand\";v=\"8\", \"Chromium\";v=\"129\"",
        "sec-ch-ua-mobile": "?0",
        "tv-country": "EN",
        "x-client-interface": "desktop",
        "www-app-version": "release_webfpr_20260410-f3e2ef718c",
        "fpr-search-id": "956682a0-1a90-4fbb-853a-36901ed9db5c",
        "tv-currency": "USD",
        "tv-mcc-id": "01KPAN5JE0B8J7YCZCRTA4MKCK",
        "x-domain": "flight",
        "tv-language": "zh_EN",
        "x-did": "MDFLUDg1TTdXRE03UUVQQkRZNjZSR0tQRFQ=",
        "origin": "https://www.traveloka.com",
        "sec-fetch-site": "same-origin",
        "sec-fetch-mode": "cors",
        "sec-fetch-dest": "empty",
        "referer": "https://www.traveloka.com/zh-en/flight/fullsearch?ap=JKTA.DPS&dt=22-04-2026.NA&ps=1.0.0&sc=ECONOMY",
        "accept-language": "zh-CN,zh;q=0.9",
        "priority": "u=1, i"
    }
    cookies = {
        "aws-waf-token": aws_waf_token
    }

    url = "https://www.traveloka.com/api/v2/flight/search/initial"
    data = {
        "fields": [],
        "data": {
            "tripType": "ONE_WAY",
            "seatPublishedClass": "ECONOMY",
            "journeys": [
                {
                    "originCode": "KUL",
                    "destinationCode": "CGK",
                    "departureDate": "2026-04-23"
                }
            ],
            "journeyIndex": 0,
            "selectedFlights": [],
            "numSeats": {
                "numAdults": 1,
                "numChildren": 0,
                "numInfants": 0
            },
            "searchId": "25d406c1-56ad-4fe7-9427-57e09036655a",
            "currency": "USD",
            "additionalData": {
                "utmId": None,
                "utmSource": None,
                "utmIdMarketing": None,
                "pageName": "SEARCH_RESULT",
                "searchSource": "ONE_WAY",
                "visitId": "2667a92f-233c-427c-9745-0d3b854a8c27",
                "usePromoFinder": True,
                "useDateFlow": False,
                "isBreakSmartCombo": False,
                "prefetchFlag": False
            },
            "filter": {
                "standAlone": True
            },
            "inventoryPricingDisplayType": "INDEPENDENT",
            "sharedFlights": [],
            "trackingMap": {}
        },
        "clientInterface": "desktop"
    }

    data = json.dumps(data, separators=(',', ':'))
    response = session.post(url, headers=headers, cookies=cookies, data=data)

    print("最终的响应码" + response.text)
    print(response)
