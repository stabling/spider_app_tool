# encoding=utf-8
import os
import re
import json
import binascii
from curl_cffi import requests
from aws_waf_token import GenerateSolutionMetadata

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
            boundary = '------WebKitFormBoundaryDEh1exkMUpnsJEeb'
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
        url = "https://73472ccc2f21.c850e097.ap-southeast-1.token.awswaf.com/73472ccc2f21/challenge.js"
        headers = {
            'Host': '73472ccc2f21.c850e097.ap-southeast-1.token.awswaf.com',
            'Connection': 'keep-alive',
            'sec-ch-ua-platform': '"Windows"',
            'User-Agent': GenerateToken.USER_AGENT,
            'sec-ch-ua': GenerateToken.SEC_CH_UA,
            'sec-ch-ua-mobile': '?0',
            'Accept': '*/*',
            'Sec-Fetch-Site': 'cross-site',
            'Sec-Fetch-Mode': 'no-cors',
            'Sec-Fetch-Dest': 'script',
            'Sec-Fetch-Storage-Access': 'none',
            'Referer': 'https://www.vietjetair.com.cn/',
            'Accept-Encoding': 'gzip, deflate, br, zstd',
            'Accept-Language': 'zh-CN,zh;q=0.9'
        }
        response = requests.get(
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
        if len(last_string_list) != 3:
            raise

        _input = last_string_list[0]
        _hmac = last_string_list[1]
        _region = last_string_list[-1]
        print(f"匹配到的：hmac:【{_hmac}】,input:【{_input}】,region:{_region}")

        return {
            "input": _input,
            "hmac": _hmac,
            "region": _region
        }


    def mp_verify(self, solution_metadata):
        url = 'https://73472ccc2f21.c850e097.ap-southeast-1.token.awswaf.com/73472ccc2f21/mp_verify'
        headers = {
            'Host': '73472ccc2f21.c850e097.ap-southeast-1.token.awswaf.com',
            'Connection': 'keep-alive',
            # 'Content-Length': '10531',
            'sec-ch-ua-platform': '"Windows"',
            'User-Agent': GenerateToken.USER_AGENT,
            'sec-ch-ua': GenerateToken.SEC_CH_UA,
            'Content-Type': None,
            'sec-ch-ua-mobile': '?0',
            'Accept': '*/*',
            'Origin': 'https://www.vietjetair.com.cn',
            'Sec-Fetch-Site': 'cross-site',
            'Sec-Fetch-Mode': 'cors',
            'Sec-Fetch-Dest': 'empty',
            'Referer': 'https://www.vietjetair.com.cn/',
            'Accept-Encoding': 'gzip, deflate, br, zstd',
            'Accept-Language': 'zh-CN,zh;q=0.9',

        }
        fields = [
            {'name': 'solution_data', 'val': ('A' * 1366) + "=="},
            {'name': 'solution_metadata',
             'val': json.dumps(solution_metadata, separators=(',', ':'), ensure_ascii=False)},
        ]
        webKitFormBoundaryValue, contentType = TransferToWebkitForm.encode_multipart_formdata_self(fields)
        headers['Content-Type'] = contentType
        response = requests.post(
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
            domain="www.vietjetair.com.cn",
            referrer="https://www.vietjetair.com.cn/zh-CN/",
            location="https://www.vietjetair.com.cn/zh-CN/",
            userAgent=GenerateToken.USER_AGENT
        ).run(challenge_param)
        verify_result = self.mp_verify(solution_metadata)
        self.aws_waf_token = verify_result["token"]
        print(f"生成token ===> 【{self.aws_waf_token}】")


if __name__ == "__main__":
    proxies = None
    GenerateToken(proxies=proxies).run()