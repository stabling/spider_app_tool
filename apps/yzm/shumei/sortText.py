# 去除首尾空格并按行分割
data = """
sy: lN908/15DcI=
jp: Wq4jwGqOHYM=
rversion: 1.0.4
tb: M5GiCKj9tik=
ostype: web
callback: sm_1742462528186
act.os: web_pc
tm: x4G+ucbSqR8ArBQ6t+mUZDnfuhcpFksMepbiuOzbMCWvxFbccPQ3MsI+2vlR1YGv3ThSGqFZXUOBF8O+JaXYNSIXkYsGxR73HQfwSsW12PqBF8O+JaXYNfbBAlscX2zh83l3AOAyfjSBF8O+JaXYNePPgWMlT/o15MGWs2Xh91pV2Zinfso2qlCJ0wVOC+SblsGb60P+rJE58Jv/kOKYCASj2v8IwTaQRPDiZMEGI5uKYZLDKMXw+rppBZwkrgMYl9Jr59a8kh0jp/f0nbBNFBNsn2ySP3V9Me1r6iq+uRCNvIYv0A3hiYNJKjxzhPWgCs7gvw6RXLfJOJl5HCnO/Es8eY4zeTXn5zIeQpQu8+wE/24knh5bnj/aUD2lwRpeYooTWsRPaj3UbDO+T8opDA==
aj: Z8JptdSbQHg=
dj: 7SnISxDhfjI=
wz: ufdT5h7SVes=
organization: xQsKB7v2qSFLFxnvmjdO
gp: 7kP9OL4ZRNU=
fc: 2VKLJM6OJCc=
uc: b8IY1XIB1iA=
sdkver: 1.1.3
og: IxbGpVfruz0=
protocol: 184
ly: UOQlC3J9I/s=
rid: 202503201722026b8a88a2ac1f8894a3
captchaUuid: 20250320172154s3BjXmmtY4drtTQTEh
"""


lines = data.strip().split('\n')
# 存储键值对的字典
key_value_pairs = {}
for line in lines:
    key, value = line.split(': ', 1)
    key_value_pairs[key] = value

# 按键排序
sorted_pairs = sorted(key_value_pairs.items())

# 输出排序后的键值对
for key, value in sorted_pairs:
    print(f"{key}: {value}")