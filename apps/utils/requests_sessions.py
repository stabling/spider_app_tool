import requests
from apps.utils.exceptions import NeedDingtalkFailError
from apps.utils.loggings import web_app_log as logger


ua = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'


def suidao_proxy():
    '''
    快代理隧道，5次/s；5M/s
    :return:
    '''
    # 隧道域名:端口号
    tunnel = "d335.kdltps.com:15818"
    # 用户名密码方式
    username = "t13042750498128"
    password = "afyksllp"
    proxies = {
        "http": "http://%(user)s:%(pwd)s@%(proxy)s/" % {"user": username, "pwd": password, "proxy": tunnel},
        "https": "http://%(user)s:%(pwd)s@%(proxy)s/" % {"user": username, "pwd": password, "proxy": tunnel}
    }
    return proxies


def get_proxy_session():
    '''
    初始化session
    '''
    proxy = get_ip()
    # check_ip(ip, port)
    session = requests.Session()
    session.trust_env = False
    session.headers['User-Agent'] = ua

    session.proxies.update(proxy)
    logger.info(f'成功获取到有效ip[{proxy}]会话')

    return session


def get_proxy_session_max_try(try_num=10):
    for i in range(try_num):
        try:
            session = get_proxy_session()
            return session
        except Exception as e:
            if i == try_num - 1:
                raise e


def get_proxy_session_without_check():
    ip, port = '127.0.0.1', '10809'
    session = requests.Session()
    session.trust_env = False
    session.headers['User-Agent'] = ua
    full_ip = f'{ip}:{port}'
    proxies = {
        'https': full_ip,
        'http': full_ip
    }
    session.proxies = proxies
    return session


def get_haiwai_proxy_session():
    ip, port = get_haiwai_roxlabs_ip()
    session = requests.Session()
    session.trust_env = False
    session.headers['User-Agent'] = ua
    full_ip = f'{ip}:{port}'
    proxies = {
        'https': full_ip,
        'http': full_ip
    }
    session.proxies = proxies
    try:
        resp = session.get('http://myip.roxlabs.io')
    except:
        raise NeedDingtalkFailError('海外ip可用性检测失败')
    if 'ip forbidden' in resp.text:
        raise NeedDingtalkFailError(f'海外ip需要境外网络环境 - {resp.text}')
    print(f'成功获取到海外有效ip[{full_ip}]会话')
    return session


def get_tianqi_ip():
    url = 'http://api.tianqiip.com/getip?secret=fn50b0z8yyq72c84&num=1&type=json&port=1&time=3&mr=2&sign=a9e963b251f37f67d265fb0d95ea34bc'
    headers = {'User-Agent': ua}
    resp = requests.get(url, headers=headers)
    resp_data = resp.json()
    # print(resp_data)
    if resp_data['code'] != 1000:
        raise NeedDingtalkFailError(f'代理ip[天启]获取失败：{resp_data["msg"]}')
    ip_info = resp_data['data'][0]
    ip = ip_info['ip']
    port = ip_info['port']
    return ip, port


def get_xingkongdaili_ip():
    # 不限量
    api_url = "http://api2.xkdaili.com/tools/XApi.ashx?apikey=XK275383A3E4454E6713&qty=1&format=txt&split=0&iv=0&sign=2b16084576892badded53399095cf188"
    proxy_ip = requests.get(api_url).text
    proxies = {
        "http": "http://{}".format(proxy_ip.strip("\n")),
        "https": "http://{}".format(proxy_ip.strip("\n"))
    }
    return proxies

##获取易代理
def get_yidaili_ip():
    api_url = "http://api1.ydaili.cn/tools/BMeasureApi.ashx?action=BEAPI&secret=EA537E3350432FBFBE073DEBE3113A5682CBACB37B2ABA8F2C8DEBC1EF15B31E9AFDB039F5929AEC&number=1&orderId=SH20240602213810066&format=txt&split=1"
    proxy_ip = requests.get(api_url).text
    proxies = {
        "http": "http://{}".format(proxy_ip.strip("\n")),
        "https": "http://{}".format(proxy_ip.strip("\n"))
    }
    return proxies

def get_pinzan_ip():
    api_url = "https://service.ipzan.com/core-extract?num=1&no=20221108701285459876&minute=3&format=json&repeat=1&protocol=1&pool=ordinary&mode=auth&secret=htloqffvqtq1tdo"
    retJson = requests.get(api_url,).json()
    code = retJson["code"]
    proxies = {}
    if code == 0:
        logger.info("获取品赞代理ip成功！！")
        ip = retJson["data"]["list"][0]["ip"]
        port =retJson["data"]["list"][0]["port"]
        account =retJson["data"]["list"][0]["account"]
        password =retJson["data"]["list"][0]["password"]
        proxies = {
            "http": "http://{}:{}@{}:{}".format(account,password,ip,port),
            "https": "http://{}:{}@{}:{}".format(account,password,ip,port)
        }
    return proxies

def get_local_proxy_ip():
    proxies = {"http" : "http://127.0.0.1:8888",
               "https" : "http://127.0.0.1:8888"}
    return proxies

def get_haiwai_roxlabs_ip():
    '''
    获取海外代理
    '''
    url = 'http://api.tq.roxlabs.cn/getProxyIp?num=1&return_type=json&lb=1&sb=&flow=1&regions=gb&protocol=http'
    res = requests.get(url).json()
    if res.get('code') == 0:
        ip = res.get('data')[0].get('ip')
        port = res.get('data')[0].get('port')
        proxy = {
            'http': 'http://{}:{}'.format(ip, port),
            'https': 'http://{}:{}'.format(ip, port)
        }
        return proxy


def get_ip():
    # proxy = get_xingkongdaili_ip()
    # proxy = get_haiwai_roxlabs_ip()
    # proxy = get_yidaili_ip()
    proxy = get_pinzan_ip()
    # proxy = get_local_proxy_ip()
    return proxy


# def check_ip(ip, port):
#     full_ip = f'{ip}:{port}'
#     headers = {'User-Agent': ua}
#     proxies = {
#         'https': full_ip,
#         'http': full_ip
#     }
#     with requests_try('get', f'https://www.ipshudi.com/{ip}', is_save_response=False, headers=headers,
#                       proxies=proxies) as resp:
#         resp_type = type(resp)
#     if resp_type is str:
#         raise NeedDingtalkFailError(f'www.ipshudi.com判断ip所在地 - {resp}')
#     soup = BeautifulSoup(resp.text, 'lxml')
#     ip_soup = soup.select(
#         'body > div.wrapper > div.container > div:nth-child(1) > div > div.ft > table > tbody > tr:nth-child(2) > td:nth-child(2) > span')
#     print("======", ip_soup)
#     ip_content = ip_soup[0].text
#     print(f'当前ip[{full_ip}]归属地：{ip_content}')
#     limit_cities = ['成都', '北京']
#     for city in limit_cities:
#         if city in ip_content:
#             print(f'检测到当前ip[{full_ip}]归属地是{city}')
#             raise NeedDingtalkFailError(f'检测到当前ip[{full_ip}]归属地是{city}')


