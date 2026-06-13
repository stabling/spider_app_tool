# _*_ coding: utf-8 _*_
# Author: xiaoyin
# @Time   :2024/10/31 16:17
# @File   :va_reese84.py
# @Description:
import os
import tempfile
from urllib.parse import quote, urlparse
from curl_cffi import requests
import json
import re
from apps.utils.loggings import web_app_log as logger
import subprocess
from datetime import datetime

from apps.common.constants import BASE_DIR


class Reese84(object):
    def __init__(self):
        self.headers = {
            "accept": "application/json; charset=utf-8",
            "accept-language": "zh-CN,zh-TW;q=0.9,zh;q=0.8,en-US;q=0.7,en;q=0.6",
            "adrum": "isAjax:true",
            "cache-control": "no-cache",
            "content-type": "text/plain; charset=utf-8",
            "origin": "https://book.virginaustralia.com",
            "referer": "https://book.virginaustralia.com/dx/VADX/",
            "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36"
        }
        # 尝试两个可能的路径，根据文件实际位置选择正确的路径
        possible_paths = [
            os.path.join(BASE_DIR, "apps", "reese84", "js", "run.js"),  # web main.py调用路径
            os.path.join(BASE_DIR, "js", "run.js")  # 当前脚本main方法路径
        ]

        for path in possible_paths:
            if os.path.exists(path):
                self.va_run_js_path = path
                break
        else:
            # 如果都没有找到，使用默认路径并抛出错误
            self.va_run_js_path = os.path.join(BASE_DIR, "apps", "reese84", "js", "run.js")
            raise FileNotFoundError(f"无法找到run.js文件，尝试了以下路径: {possible_paths}")
        logger.info(f"使用文件路径: {self.va_run_js_path}")

    def get_token(self, source_code_path, data):
        js_data = json.dumps(data)
        out = subprocess.check_output(["node", self.va_run_js_path, js_data, "env.js", source_code_path])
        logger.info(f"{self.va_run_js_path}, {js_data}, env.js, {source_code_path}")
        return json.loads(out.decode())

    def get_js_code(self, req_source_url):

        ##获取请求url中的?s=的参数当文件名
        day_str = datetime.now().strftime("%Y-%m-%d")
        source_name = req_source_url.split('?s=')[1] + f"_source.js"
        source_conf_name = req_source_url.split('?s=')[1] + f"_config.json"

        response_code_name = req_source_url.split('?s=')[1] + f"_response_code.js"

        # 使用系统临时目录而不是应用目录
        out_path = os.path.join(tempfile.gettempdir(), 'reese84', day_str)
        logger.info(f"保存文件路径:{out_path}")
        if not os.path.exists(out_path):
            os.makedirs(out_path)

        source_code_path = os.path.join(out_path, source_name)
        source_conf_path = os.path.join(out_path, source_conf_name)
        response_code_path = os.path.join(out_path, response_code_name)
        # 初始化变量
        ws = poa = poi = aih = None

        if os.path.exists(source_conf_path):
            logger.info(f"配置文件已存在:{source_conf_path}，读取文件！！")
            with open(source_conf_path, 'r', encoding='utf-8') as f:
                config_data = json.load(f)
            ws = config_data.get('ws')
            poa = config_data.get('poa')
            poi = config_data.get('poi')
            aih = config_data.get('aih')

        else:
            logger.info(f"配置文件不存在:{source_conf_path}, 开始解析返回, 并输入！！")
            response = requests.get(req_source_url, headers=self.headers)
            ws = re.findall("'ws':'(.+?)','poa", response.text)[0].replace('\\', '')
            poa = re.findall("'poa':'(.+?)','utils", response.text)[0].replace('\\', '')
            poi = re.findall("'ut']='(.+?)',this", response.text)[0]
            aih = re.findall("'aih':'(.+?)'", response.text)[0]
            code = re.search(r'^(.+?)\n', response.text).group(1)
            response_code = response.text

            # 保存JS带解析的源码
            with open(source_code_path, 'w', encoding='utf-8') as f:
                f.write(code)

            # 保存返回的js源码用来替换
            with open(response_code_path, 'w', encoding='utf-8') as f:
                f.write(response_code)

            # 保存配置信息到JSON文件
            config_data = {
                'ws': ws,
                'poa': poa,
                'poi': poi,
                'aih': aih,
                "gcs": ["onProtectionInitialized"]
            }
            with open(source_conf_path, 'w', encoding='utf-8') as f:
                json.dump(config_data, f, indent=2)

        data = {
            "ws": ws,
            "poa": poa,
            "poi": poi,
            "aih": aih,
            "gcs": ["onProtectionInitialized"]
        }

        result = self.get_token(source_code_path, data)
        return result

    def get_reese84(self, req_source_url, proxies=None):
        com_jc = self.get_js_code(req_source_url)


        ##调用接口校验
        post_url = req_source_url.split("?")[0]
        parsed = urlparse(req_source_url)
        hostname = parsed.hostname
        print(f"提交校验接口地址：{post_url}，域名：{hostname}")
        params = {
            "d": hostname
        }
        headers = {
            "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36",
            "accept": "application/json; charset=utf-8",
            "accept-language": "zh-CN,zh-TW;q=0.9,zh;q=0.8,en-US;q=0.7,en;q=0.6",
            "cache-control": "no-cache",
            "content-type": "text/plain; charset=utf-8",
        }
        data = {
            "solution": {
                "interrogation": {
                    "p": com_jc['p'],
                    "st": com_jc["st"],
                    "sr": com_jc["sr"],
                    "cr": com_jc["cr"],
                    "og": com_jc["og"]
                },
                "version": "stable"
            },
            "old_token": None,
            "error": None,
            "performance": {
                "uaWV_cnJnb&Rhb[luQ==": 3237
            }
        }
        data = json.dumps(data, separators=(',', ':'))

        resp = requests.post(post_url, headers=headers, params=params, data=data, proxies=proxies, verify=False).json()
        return resp['token']


if __name__ == '__main__':
    reese84 = Reese84()
    req_source_url = "https://online.malaysiaairlines.com/eyward-both-in-good-milld-Ile-his-shough-them-th/1C6gqW7DCJxcjna2gXOHEpZ86Z_N1PlOqK21enI-F7g?s=ya3JUJj7"
    # com_jc = reese84.get_js_code(req_source_url)
    # print(com_jc)
    token = reese84.get_reese84(req_source_url)
    print(f"token={token}")
