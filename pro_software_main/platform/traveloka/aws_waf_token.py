# encoding=utf-8
import time
import json
import math
import uuid
import base64
from Crypto.Cipher import AES
from Crypto.Random import get_random_bytes


class AESGCM:

    def __init__(self):
        pass

    def hex_to_bytes(self, hex_string):
        """
        将十六进制字符串转换为字节字符串

        Args:
            hex_string: 十六进制字符串，如 "6f71a512b1e035ea..."

        Returns:
            bytes: 转换后的字节数据
        """
        result = b''
        i = 0

        # 处理奇数长度的情况
        if len(hex_string) % 2 == 1:
            i = 1
            result += bytes([int(hex_string[0], 16)])

        # 每两个十六进制字符转换成一个字节
        while i < len(hex_string):
            result += bytes([int(hex_string[i:i + 2], 16)])
            i += 2

        return result

    def aes_gcm_encrypt(self, plaintext, key, nonce, associated_data=None):
        """
        AES-GCM 加密

        Args:
            plaintext: 要加密的明文（字符串或字节）
            key: 加密密钥（16、24 或 32 字节，对应 AES-128、192、256）
            associated_data: 附加认证数据（可选，不加密但会被认证）

        Returns:
            ciphertext: 密文
            nonce: 随机数（加密时使用）
            tag: 认证标签
        """
        if isinstance(plaintext, str):
            plaintext = plaintext.encode('utf-8')

        # 创建 AES-GCM 密码器
        cipher = AES.new(key, AES.MODE_GCM, nonce=nonce)

        # 可选：添加附加认证数据
        if associated_data:
            if isinstance(associated_data, str):
                associated_data = associated_data.encode('utf-8')
            cipher.update(associated_data)

        # 加密
        ciphertext = cipher.encrypt(plaintext)

        # 获取认证标签
        tag = cipher.digest()

        return ciphertext, nonce, tag

    def run(
            self,
            plaintext,
            key_hex="6f71a512b1e035eaab53d8be73120d3fb68a0ca346b9560aab3e5cdf753d5e98",
            iv_array=None
    ):

        key = self.hex_to_bytes(key_hex)
        if iv_array:
            nonce = b''.join(bytes([x]) for x in iv_array)
        else:
            # 生成随机 nonce（通常 12 字节）
            nonce = get_random_bytes(12)
        # 加密
        ciphertext, nonce, tag = self.aes_gcm_encrypt(plaintext, key, nonce=nonce)
        ciphertext_hex = ciphertext.hex()
        nonce_base64 = base64.b64encode(nonce).decode()
        tag_hex = tag.hex()
        return {'name': 'Zoey', 'present': f'{nonce_base64}::{tag_hex}::{ciphertext_hex}'}


class CRC_CALCULATOR:
    IEEE_POLYNOMIAL = 3988292384

    def __init__(self):
        self.crcTable = None

    def buildCrcTable(self):
        self.crcTable = [0] * 256
        for _ in range(256):
            crc = _
            for inner_ in range(8):
                if (crc & 1) == 1:
                    crc = (crc >> 1) ^ CRC_CALCULATOR.IEEE_POLYNOMIAL
                else:
                    crc >>= 1
            self.crcTable[_] = crc

    def calculate(self, data: str):
        self.crcTable or self.buildCrcTable()
        crc = 4294967295
        for _ in range(len(data)):
            idx = 255 & (crc ^ ord(data[_]))
            crc = (crc >> 8) ^ self.crcTable[idx]
        return 4294967295 ^ crc


class GeneralMethod:

    @staticmethod
    def convert_to_hex_string(value):
        """
        将32位整数转换为8位十六进制字符串
        对应 JavaScript 函数 function(_0x1585d5)
        """
        alphabet = "0123456789ABCDEF"  # 假设是 '0123456789ABCDEF'

        # 提取每个4位（十六进制位）并映射到字母表
        return ''.join([
            alphabet[(value >> 28) & 0xF],  # 第1位（最高4位）
            alphabet[(value >> 24) & 0xF],  # 第2位
            alphabet[(value >> 20) & 0xF],  # 第3位
            alphabet[(value >> 16) & 0xF],  # 第4位
            alphabet[(value >> 12) & 0xF],  # 第5位
            alphabet[(value >> 8) & 0xF],  # 第6位
            alphabet[(value >> 4) & 0xF],  # 第7位
            alphabet[value & 0xF]  # 第8位（最低4位）
        ])

    @staticmethod
    def createHistogram(_0x47dd34):
        _0x50c4a6 = [0] * 256
        for _ in range(len(_0x47dd34)):
            _0x50c4a6[_0x47dd34[_]] += 1
        return _0x50c4a6


class GenerateSolutionMetadata:

    def __init__(self, domain, referrer, location, userAgent):
        self.domain = domain
        self.referrer = referrer
        self.location = location
        self.userAgent = userAgent

    @staticmethod
    def generate_canvas_obj():
        with open("env_json.json", mode="r", encoding="utf-8") as f:
            env_json = json.loads(f.read())
        fingerPrint = env_json["canvas"]["fingerPrint"]
        imageData = env_json["canvas"]["imageData"]
        crc_calculator = CRC_CALCULATOR()
        _0x1f7921 = [
            "yes",
            "canvas fp:" + fingerPrint
        ]
        return {
            "hash": crc_calculator.calculate("~".join(_0x1f7921)),
            "emailHash": None,
            "histogramBins": GeneralMethod.createHistogram(imageData)
        }

    def generate_env_obj(self):
        '''
        capabilities对象：
            css：
              document.createElement('div') 将 style 属性补全即可
            jss:
              return {
                'audio': !!document["createElement"]("audio")["canPlayType"],
                'geolocation': !!navigator["geolocation"],
                'localStorage': window["localStorage"],
                'touch': "ontouchend" in window,
                'video': !!document["createElement"]("video")["canPlayType"],
                'webWorker': !!window["Worker"]
              };
            elapsed：运行时间检测

        stealth对象：
            t1、t2、i：定义了 window["performance"]["timing"] 属性 navigationStart
            mte：(document["createElement"]("AUDIO")["canPlayType"]({'length': 1}), 0)
            mtd："probably" === document["createElement"]("VIDEO")["canPlayType"]("video/mp4; codecs=\"avc1.42E01E\"") !== MediaSource["isTypeSupported"]("video/mp4; codecs=\"avc1.42E01E\"")

        crypto对象：
            _0x29a11e = this["supportsWebCrypto"](),   //支持返回1
            _0x398bc4 = this["supportsWebCryptoSubtle"]();  //支持返回1
            {
                'crypto': _0x29a11e,
                'subtle': _0x398bc4,
                'encrypt': _0x398bc4 && "function" == typeof window["crypto"]["subtle"]["encrypt"],
                'decrypt': _0x398bc4 && "function" == typeof window["crypto"]["subtle"]["decrypt"],
                'wrapKey': _0x398bc4 && "function" == typeof window["crypto"]["subtle"]["wrapKey"],
                'unwrapKey': _0x398bc4 && "function" == typeof window["crypto"]["subtle"]["unwrapKey"],
                'sign': _0x398bc4 && "function" == typeof window["crypto"]["subtle"]["sign"],
                'verify': _0x398bc4 && "function" == typeof window["crypto"]["subtle"]["verify"],
                'digest': _0x398bc4 && "function" == typeof window["crypto"]["subtle"]["digest"],
                'deriveBits': _0x398bc4 && "function" == typeof window["crypto"]["subtle"]["deriveBits"],
                'deriveKey': _0x398bc4 && "function" == typeof window["crypto"]["subtle"]["deriveKey"],
                'getRandomValues': _0x29a11e && "function" == typeof window["crypto"]["getRandomValues"],
                'randomUUID': _0x29a11e && "function" == typeof window["crypto"]["randomUUID"]
            }

        :return:
        '''
        start_timestamp = int(time.time() * 1000)
        _canvas = GenerateSolutionMetadata.generate_canvas_obj()
        _uuid = str(uuid.uuid4())
        BASE_ENV_MES = {
            "metrics": {
                "fp2": 0,
                "browser": 1,
                "capabilities": 0,
                "gpu": 8,
                "dnt": 0,
                "math": 0,
                "screen": 0,
                "navigator": 1,
                "auto": 0,
                "stealth": 0,
                "subtle": 0,
                "canvas": 37,
                "formdetector": 1,
                "be": 1
            },
            "start": start_timestamp,
            "flashVersion": None,
            "plugins": [
                {
                    "name": "PDF Viewer",
                    "str": "PDF Viewer "
                },
                {
                    "name": "Chrome PDF Viewer",
                    "str": "Chrome PDF Viewer "
                },
                {
                    "name": "Chromium PDF Viewer",
                    "str": "Chromium PDF Viewer "
                },
                {
                    "name": "Microsoft Edge PDF Viewer",
                    "str": "Microsoft Edge PDF Viewer "
                },
                {
                    "name": "WebKit built-in PDF",
                    "str": "WebKit built-in PDF "
                }
            ],
            "dupedPlugins": "PDF Viewer Chrome PDF Viewer Chromium PDF Viewer Microsoft Edge PDF Viewer WebKit built-in PDF ||1536-864-824-32-*-*-*",
            "screenInfo": "1536-864-824-32-*-*-*",
            "referrer": self.referrer,
            "userAgent": self.userAgent,
            "location": self.location,
            "webDriver": False,
            "capabilities": {
                "css": {
                    "textShadow": 1,
                    "WebkitTextStroke": 1,
                    "boxShadow": 1,
                    "borderRadius": 1,
                    "borderImage": 1,
                    "opacity": 1,
                    "transform": 1,
                    "transition": 1
                },
                "js": {
                    "audio": True,
                    "geolocation": True,
                    "localStorage": "supported",
                    "touch": False,
                    "video": True,
                    "webWorker": True
                },
                "elapsed": 0
            },
            "gpu": {
                "vendor": "Google Inc. (Intel)",
                "model": "ANGLE (Intel, Intel(R) Iris(R) Xe Graphics (0x000046A8) Direct3D11 vs_5_0 ps_5_0, D3D11)",
                "extensions": [
                    "ANGLE_instanced_arrays",
                    "EXT_blend_minmax",
                    "EXT_clip_control",
                    "EXT_color_buffer_half_float",
                    "EXT_depth_clamp",
                    "EXT_disjoint_timer_query",
                    "EXT_float_blend",
                    "EXT_frag_depth",
                    "EXT_polygon_offset_clamp",
                    "EXT_shader_texture_lod",
                    "EXT_texture_compression_bptc",
                    "EXT_texture_compression_rgtc",
                    "EXT_texture_filter_anisotropic",
                    "EXT_texture_mirror_clamp_to_edge",
                    "EXT_sRGB",
                    "KHR_parallel_shader_compile",
                    "OES_element_index_uint",
                    "OES_fbo_render_mipmap",
                    "OES_standard_derivatives",
                    "OES_texture_float",
                    "OES_texture_float_linear",
                    "OES_texture_half_float",
                    "OES_texture_half_float_linear",
                    "OES_vertex_array_object",
                    "WEBGL_blend_func_extended",
                    "WEBGL_color_buffer_float",
                    "WEBGL_compressed_texture_s3tc",
                    "WEBGL_compressed_texture_s3tc_srgb",
                    "WEBGL_debug_renderer_info",
                    "WEBGL_debug_shaders",
                    "WEBGL_depth_texture",
                    "WEBGL_draw_buffers",
                    "WEBGL_lose_context",
                    "WEBGL_multi_draw",
                    "WEBGL_polygon_mode"
                ]
            },
            "dnt": None,
            "math": {
                "tan": str(math.tan(-1e+300)),
                "sin": str(math.sin(-1e+300)),
                "cos": str(math.cos(-1e+300))
            },
            "automation": {
                "wd": {
                    "properties": {
                        "document": [],
                        "window": [],
                        "navigator": []
                    }
                },
                "phantom": {
                    "properties": {
                        "window": []
                    }
                }
            },
            "stealth": {
                "t1": 0,
                "t2": 0,
                "i": 1,
                "mte": 0,
                "mtd": False
            },
            "crypto": {
                "crypto": 1,
                "subtle": 1,
                "encrypt": True,
                "decrypt": True,
                "wrapKey": True,
                "unwrapKey": True,
                "sign": True,
                "verify": True,
                "digest": True,
                "deriveBits": True,
                "deriveKey": True,
                "getRandomValues": True,
                "randomUUID": True
            },
            "canvas": {
                "hash": _canvas["hash"],
                "emailHash": _canvas["emailHash"],
                "histogramBins": _canvas["histogramBins"]
            },
            "formDetected": False,
            "numForms": 0,
            "numFormElements": 0,
            "be": {
                "si": False
            },
            "end": start_timestamp + 1,
            "errors": [],
            "version": "2.4.0",
            "id": _uuid
        }
        return BASE_ENV_MES

    def run(self, challenge_param):
        base_env = self.generate_env_obj()
        env_data_string = json.dumps(base_env, separators=(',', ':'), ensure_ascii=False)
        crc_calculator = CRC_CALCULATOR()
        checksum = GeneralMethod.convert_to_hex_string(crc_calculator.calculate(env_data_string))
        splicing_checksum_env = checksum + "#" + env_data_string
        aes_result = AESGCM().run(splicing_checksum_env)
        signals = [
            {
                "name": aes_result['name'],
                "value": {
                    "Present": aes_result['present']
                }
            }
        ]
        req_obj = {
            "challenge": {
                "input": challenge_param['input'],
                "hmac": challenge_param['hmac'],
                # "region": challenge_param['region']
                "region": "ap-east-1"
            },
            "solution": None,
            "signals": signals,
            "checksum": checksum,
            "existing_token": None,
            "client": "Browser",
            "domain": self.domain,
            "metrics": [
                {
                    "name": "2",
                    "value": 1.2000000476837158,
                    "unit": "2"
                },
                {
                    "name": "100",
                    "value": 0,
                    "unit": "2"
                },
                {
                    "name": "101",
                    "value": 1,
                    "unit": "2"
                },
                {
                    "name": "102",
                    "value": 0,
                    "unit": "2"
                },
                {
                    "name": "103",
                    "value": 5,
                    "unit": "2"
                },
                {
                    "name": "104",
                    "value": 0,
                    "unit": "2"
                },
                {
                    "name": "105",
                    "value": 0,
                    "unit": "2"
                },
                {
                    "name": "106",
                    "value": 0,
                    "unit": "2"
                },
                {
                    "name": "107",
                    "value": 1,
                    "unit": "2"
                },
                {
                    "name": "108",
                    "value": 0,
                    "unit": "2"
                },
                {
                    "name": "110",
                    "value": 0,
                    "unit": "2"
                },
                {
                    "name": "111",
                    "value": 11,
                    "unit": "2"
                },
                {
                    "name": "3",
                    "value": 3.300000011920929,
                    "unit": "2"
                },
                {
                    "name": "7",
                    "value": 1,
                    "unit": "4"
                },
                {
                    "name": "1",
                    "value": 26.5,
                    "unit": "2"
                },
                {
                    "name": "4",
                    "value": 4.899999976158142,
                    "unit": "2"
                },
                {
                    "name": "5",
                    "value": 0.10000002384185791,
                    "unit": "2"
                },
                {
                    "name": "6",
                    "value": 31.5,
                    "unit": "2"
                }
            ]
        }
        return req_obj

