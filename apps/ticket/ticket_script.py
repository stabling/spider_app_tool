import asyncio
import datetime
import json
import random
import time

import aiohttp
import requests

from apps.common.constants import BASE_DIR
from apps.common.functions import read_json_file, json_file_with_lock, update_json_file_with_lock
from apps.common.xiecheng_wugan import TripWugan
from apps.entity.userInfo import UserInfo
from apps.utils.locks import ticket_cticket_lock
from apps.utils.loggings import web_app_log as logger

##需要使用的ctikcet数量,默认为1
cticket_path = f'{BASE_DIR}/resource/ticket/cticket.json'

CID = "09031111418635295790"
SHOW_TIME_PRICE_KEY_SKUID_MAP = {}
SHOW_TIME_PRICE_TITLE_MAP = {}
XC_BASE_URL = "https://m.ctrip.com"
BASE_URL = "http://124.221.59.113:9888"

##携程门票的信息配置
business_site = 'tour_taro_booking_flash_h5_pic'
version = "2.0.22"
app_id = '100015085'

##用户集合
USER_LIST = []

SUCCESS_USER_MAP = {}
##用户Token的集合
USER_TOKEN_MAP = {}

##每个用户用9个ticket来跑，停顿1秒，请求10次就换1个token。保证一分钟内一个ticket只请求10次。这样就不会触发风控。
USER_TOKEN_MIN_SIZE = 7
SECKILL_ID = 0
POI_ID = 0
CYCLE_TIME = 1


def ts_to_yyyy_mm_dd_s(ts=None):
    if not ts:
        ts = time.time()
    ts += 28800
    ts_tuple = time.gmtime(ts)
    return time.strftime('%Y-%m-%d %H:%M:%S', ts_tuple)


def startRun(poiId, showTimeArray, ipAddr, type, startTime, cycleTime=None):
    global POI_ID
    global CYCLE_TIME
    if cycleTime is not None:
        CYCLE_TIME = cycleTime
    POI_ID = poiId

    ##初始化项目配置
    initConfig(showTimeArray, ipAddr, type)

    if startTime is not None and startTime != "":
        # 将字符串转换为 datetime 对象
        target_time = datetime.datetime.strptime(startTime, "%Y-%m-%d %H:%M:%S")
        now = datetime.datetime.now()
        ## 当前时间大于等于目标时间时，执行不需要停顿。
        if now < target_time:
            # 计算需要等待的时间（秒）
            time_to_wait = (target_time - now).total_seconds()
            logger.error(
                f"当前时间: {now.strftime('%Y-%m-%d %H:%M:%S')},启动时间: {target_time.strftime('%Y-%m-%d %H:%M:%S')},需要等待: {time_to_wait:.2f} 秒 (约 {time_to_wait / 3600:.2f} 小时)")
            time.sleep(time_to_wait)

    ## 启动主程序
    asyncio.run(startGoGoGo())


##初始化配置
def initConfig(showTimeArray, ipAddr, type):
    ##初始化用户信息
    initUser(ipAddr, type)

    global SECKILL_ID
    while True:
        ##获取项目信息
        for showTime in showTimeArray:
            logger.info(f"开始获取{showTime}的演出信息数据")
            ret_product_id = getProject(showTime)
            if ret_product_id is None:
                logger.info(f"获取{showTime}的演出信息数据失败")
                time.sleep(0.5)
                SECKILL_ID = None
                continue
            else:
                SECKILL_ID = getSeckillUrl(ret_product_id)
                break

        if SECKILL_ID is not None:
            break
        time.sleep(0.5)

    ##循环用户，校验日期与票价是否与商品填写的一致
    batch_index = 0
    for user in USER_LIST:
        try:
            userInfo = UserInfo(**user)
            userName = userInfo.userName
            userInfoStr = userInfo.info
            userJson = json.loads(userInfoStr)
            price = userJson.get("price")
            userShowTime = userJson.get("showTime")
            key = userShowTime + "_" + price
            if SHOW_TIME_PRICE_KEY_SKUID_MAP.get(key):
                logger.info(f"用户：{userName}，提前校验成功！！！！,开始给用户分配cticket")
                bindUserToken(userInfo, batch_index, USER_TOKEN_MIN_SIZE)
                batch_index += 1
            else:
                logger.error(f"用户：{userName},提前校验失败！！！！key={key},不存在！！")
        except Exception as e:
            logger.error(f"用户：{userName},绑定token操作异常！！！！{e}")


def bindUserToken(userInfo, batch_index, batch_len):
    userName = userInfo.userName
    userId = userInfo.id
    token_list = read_json_file(cticket_path, batch_index, batch_len)
    USER_TOKEN_MAP[userId] = [item["value"] for item in token_list]
    logger.info(
        f"用户Id:{userId},batch_index:{batch_index},batch_len:{batch_len},用户:{userName}绑定{USER_TOKEN_MIN_SIZE}个cticket成功！！！map:{USER_TOKEN_MAP[userId]}")


async def startGoGoGo():
    logger.info("程序启动，开冲！！！！！！！！！！")
    tasks = []
    for index, user in enumerate(USER_LIST):
        userInfo = UserInfo(**user)
        userName = userInfo.userName
        try:
            logger.info(f"创建第{index}个任务成功！！！")
            ## TODO 放这就能一个用户一个代理

            # 创建异步任务
            task = asyncio.create_task(kill(userInfo, proxies))
            tasks.append(task)
        except Exception as e:
            logger.error(f"【抢购失败】用户：{userName}，执行失败！！！{e}")

    # 等待所有任务完成
    await asyncio.gather(*tasks)


def initUser(ipAddr, type):
    global USER_LIST
    if ipAddr is None or ipAddr == "":
        url = f"{BASE_URL}/kill/saveServerInfo?&type={type}"
        ret_json = requests.get(url).json()
        ret_code = ret_json.get("code", None)
        if ret_code == 0:
            ipAddr = ret_json.get("data")
            logger.info(f"当前客户端ip记录，入库成功。ip={ipAddr},type={type}")

    if ipAddr is None or ipAddr == "":
        logger.info(f"当前客户端ip记录查询失败！，不进行用户分配")
        return

    while True:
        try:
            url = f"{BASE_URL}/kill/getUserList?ipAddr={ipAddr}&type={type}"
            ret_json = requests.get(url).json()
            ret_code = ret_json.get("code", None)
            if ret_code == "0":
                USER_LIST = ret_json.get("data", [])
                logger.info(f"抢购的用户信息查询成功！！！,加载账号总数：{len(USER_LIST)}")
                break
            else:
                logger.error(f"查询ip:{ipAddr},类型：{type}，抢购的用户信息查询失败。等待下一分钟继续查询！！！！！！")
            time.sleep(60)
        except Exception as e:
            logger.error(f"查询ip:{ipAddr},类型：{type}，异常。{str(e)}")

    total_user_size = len(USER_LIST)
    need_ticket_size = total_user_size * USER_TOKEN_MIN_SIZE
    total_ticket_size = len(read_json_file(cticket_path))
    add_ticket_size = need_ticket_size - total_ticket_size
    if add_ticket_size < 0:
        add_ticket_size = 0

    logger.info(
        f"总共有：{total_user_size}个用户需要抢购，需要的ticket数量：{need_ticket_size},目前总ticket数：{total_ticket_size},需要新增的ticket数量：{add_ticket_size}")

    if add_ticket_size > 0:
        add_num_success = 0
        for i in range(add_ticket_size * 3):
            ticket_info = TripWugan(app_id, business_site, version).get_ticket_v1(proxies=proxies)
            logger.info(f"ticket_info={ticket_info}")
            if ticket_info is not None:
                ## 将cticket存入到
                ticket = ticket_info.get("ticket")
                expire_time_str = ticket_info.get("expire_time")
                content_dict = {"craete_time": ts_to_yyyy_mm_dd_s(), "value": ticket, "expireTime": expire_time_str}
                json_file_with_lock(cticket_path, ticket_cticket_lock, content_dict)
                add_num_success += 1

            if add_num_success > add_ticket_size:
                logger.info("需要新增的cticket数量已完成！！！！")
                break
            time.sleep(1)


##抢购
async def kill(userInfo: UserInfo, proxies):
    id = userInfo.id
    userName = userInfo.userName
    logger.info(f"【用户:{userName}】，线程启动完毕！!!!!!!!!")
    tokenList = USER_TOKEN_MAP[id]
    count = 0
    ##获取第0个token，做下标
    token_index = 0
    token = tokenList[token_index]
    is_sleep = False

    while True:
        try:
            ##第0次的时候来判断是否需要切换token
            if count != 0 and count % 10 == 0:
                token_index = (token_index + 1) % len(tokenList)
                logger.info(
                    f"【用户:{userName}】,count={count}，开始切换token，使用第：{token_index}个token，token长度：{len(tokenList)}")
                token = tokenList[token_index]
                if token_index + 1 == len(tokenList):
                    is_sleep = True

            task = await asyncio.create_task(startGo(userInfo, token, proxies))
            logger.info(f"【用户:{userName}】,请求总次数：{count + 1}！！！！")
            # TODO #发送10次并且是需要切换token，则停顿40秒
            # if count % 10 == 9 and is_sleep:
            #     logger.info(f"【用户:{userName}】,已使用完所有token，需要从第一个从新开始。停顿30秒")
            #     is_sleep = False
            # await asyncio.sleep(10)

            if task is not None and task == "200":
                SUCCESS_USER_MAP[id] = "true"
                logger.info(f"【用户:{userName}】,下单成功！！！")
                break
            elif task == "400":
                logger.info(f"【用户:{userName}】,token：{token}已失效，需要替换token！！！！！！")
                ticket_info = TripWugan(app_id, business_site, version).get_ticket_v1()
                if ticket_info is not None:
                    ## 将cticket存入到
                    ticket = ticket_info.get("ticket")
                    expire_time_str = ticket_info.get("expire_time")
                    content_dict = {"craete_time": ts_to_yyyy_mm_dd_s(), "value": ticket, "expireTime": expire_time_str}
                    logger.info(f"【用户:{userName}】,token：{token}已失效，更换新生成的token：{ticket}！！！")
                    update_json_file_with_lock(cticket_path, ticket_cticket_lock, content_dict, token)
                    token = ticket
                    ##修改json文件
                    tokenList[token_index] = ticket



        except Exception as e:
            logger.error(f"【用户:{userName}】，启动异常：{str(e)}")
        finally:
            count = count + 1
            await asyncio.sleep(CYCLE_TIME)

    return f"{userName},抢到了！！"


async def startGo(userInfo, token, proxies):
    userName = userInfo.userName
    infoStr = userInfo.info
    infoJson = json.loads(infoStr)
    ##价格
    price = int(infoJson.get("price"))
    showTime = infoJson.get("showTime")

    key = showTime + "_" + str(price)
    tid = SHOW_TIME_PRICE_KEY_SKUID_MAP[key]
    if tid is None:
        logger.error(f"用户：{userName}，下单失败！！！通过key:{key},没有找到对应的tid!!!")
        return None

    vtoken = await getCreateOrderRiskToken(True)
    logger.info(f"用户：{userName}，获取下单接口的vtoken={vtoken}!!!")
    if vtoken is None:
        logger.error(f"用户：{userName}，获取下单接口的vtoken失败!!!")
        return None
    # vtoken = 'p0300f8b3432f0d51edeaea2745ccbeb5d2634bc4749f!REGION!SIN'

    ret_code = await createOrder(userInfo, tid, vtoken, token, proxies)
    return ret_code


async def createOrder(userInfo, tid, vtoken, token, proxies):
    ret_code = "0"
    userName = userInfo.userName
    infoStr = userInfo.info
    group_id = userInfo.groupId
    infoJson = json.loads(infoStr)
    ## 购买张数
    quantity = int(infoJson.get("number"))
    ##联系人名称
    recipientName = infoJson.get("recipientName")
    ##联系人手机号
    recipientMobile = infoJson.get("recipientMobile")
    ##价格
    price = int(infoJson.get("price"))
    ##总金额
    amt = price * quantity

    showTime = infoJson.get("showTime")
    key = showTime + "_" + str(price)

    CID = "09031114414552927884"
    traceId = CID + "-" + str(int(time.time() * 1000)) + "-" + str(random.randint(5000000, 6000000))
    url = f"{XC_BASE_URL}/restapi/soa2/14921/CreateTicketOrder?_fxpcqlniredt={CID}&x-traceID={traceId}"

    titleName = SHOW_TIME_PRICE_TITLE_MAP[key]
    idcardInfoModArray = []
    detailArray = []
    # detailInfo = ""

    idCardInfo = userInfo.idCardInfo
    idCardInfoArrayJson = json.loads(idCardInfo)

    for idCardJson in idCardInfoArrayJson:
        name = idCardJson["name"]
        cardNo = idCardJson["cardno"]
        phone = idCardJson["phone"]
        idCardJson["resid"] = int(tid)
        detailStr = {"detailTitle": name, "detailComment": "身份证 " + cardNo + "\n手机号 " + phone}
        detailArray.append(detailStr)

        idcardInfoModArray.append(idCardJson)

    # if len(detailInfo) > 0:
    #     detailInfo = detailInfo[:-1]

    body_json = {"clientInfo": {"currency": "CNY", "locale": "zh-CN", "pageId": "10650051852", "channelId": 116,
                                "appPlatform": "", "extension": [], "syscode": "09", "oriSyscode": "09"},
                 "enviroment": "PROD",
                 "head": {"cid": CID, "ctok": "", "cver": "1.0", "lang": "01", "sid": "8888",
                          "syscode": "09", "auth": "", "xsid": "", "extension": [{"name": "protocal", "value": "https"},
                                                                                 {"name": "fingerprintKeys",
                                                                                  "value": "QcgJUJbXjTaY9nxQGeZ7ENaWfvSLY55yFYS3xp5eo9jpmYm3E7ovQfe1fvMYq8W5PvGMxBneSBEsHjpLWbJclxgzeNYLQygzwznY9DwnGwLSR3MvHJPcjbNw0TvL0jbJcsj7Px84K1kR4JASr0cjHAy3cjlavUseQ1YdcjhByPXv57wO1vNYTneh9j3EqTympjaLvkFEP7v43WPnjZyhDRdZI1YM7xo6WQOY6aYNqioAwBoRDPEfNW6SKfBvqsy0YkXr9SegMKZ9IFse8zihYsdrb7WNzKU8r3SEPDw1YQFYSpyMLRafvf3YnZyLdj1FvUqe0hYXUjAkyqJhAvbFYd6yOqjDhvSze7HYFLj7OyBJ1aYz8vOpWH4WdSj69wzTxaYpLJpziTcRDpv3TemgYzZiD8YUdv34RH0yMYamE00KmDvolyBMK3DKqYhQxgXWd5wbordPEXGR6YTbKdfrMaj4MYgBi9QilFin7jaqKU6JPowBYt5wlOrGgR6kyZoy5ZYUHwtfwTNyscYfHwbgiBMrZQJAYFlxSLvhoEa4Rdzyt3YcfWGnEUbj6zvOdRZlYagvhUE9LW0gwPySNYkj8YnAyQ0eQbRDqrMGvaTJqYGj0UWGUydQR6Tyl6YdBWXGYdsin3JlzYMmwUzEsqYkAwLgYB5vF8jNkjXYSortMJlvGTjDOwlzvUgj3zy4kjU7RPYpOyXcvXPWD9E86y5FJToencjLmYzmintjmARhzr7YSPyLEs6YcXEQXyMlJTne6DjhTYNFihOyowDMyUY0nRN4Eb6vZtR7Gy5NYMSWcPEmzjzXv36R76YH0vOSEsnW1DJ7kekLrTXEQYqUR6ayOAJdNEhcjmMWDTWdaWsOY6MY67Y9gRMtYAMWthYU1YT0YDsjn5e3zEzaWmdebOwh1eGUjpkY5Ayq6EOLjdLEmcrNGjkQwzoyplIQqRs6x1Ys9RQpWlfWzbWc3W5lYoYNtxTQvHselFvBdEkMW5MyfHj0J9hv6GEH9WgHy0qjPlw1jOhwnY1bRGhWpJGZEUDEShELHRA3ES7RG0W8keoYhNvdDifFWQGYh3EXPE6kY1TY8NYmpYk3Kq7Rg9"},
                                                                                 {"name": "crawlerKey",
                                                                                  "value": "925964b2fa6ae840be3dff1fb8bc66c732beecae1f26fe2a9136169af415f6d7"},
                                                                                 {"name": "H5", "value": "H5"}]},
                 "pageid": 10650051852, "contentType": "json", "amt": str(amt), "chargetype": 0, "ispayisc": False,
                 "rebate": False, "title": titleName, "insurs": [],
                 "prominput": [],
                 "from": "https://m.ctrip.com/webapp/tnt/booking?spotid=148451839&ext=source_gonglue&random=4035&ctm_ref=stream_module&optid=69279067&newBooking=true&reuseInstance=2&prePagePlatform=H5",
                 "skid": SECKILL_ID, "replayToken": "",
                 "extraParams": {"isRepeatOrderCheck": "1", "IsSupportRemind": "1", "IsRemindCheck": "1",
                                 "IsSupportMedicalsRemind": "1", "IsSupportStudentRemind": "1",
                                 "IsSupportReservoirOrder": "1", "hasRemindPopup": "0", "hasAdditionalSale": "0",
                                 "needAdditionalSaleRemind": "0", "hasInsurance": "0", "isSupportPeopleRemind": "1",
                                 "needInsuranceRemind": "0", "IsSupportRemindHtml": "0", "needSignDateTemplate": "1",
                                 "needExtendOrderDuration": "1",
                                 "ordersource": "{\"butype\":\"tkt\",\"shelfType\":\"ticket\",\"shelfPage\":\"shoplist\",\"sellingviewspotid\":\"151436958\",\"gsId\":\"40\",\"gsName\":\"%E6%BC%94%E5%87%BA%E7%A5%A8\",\"IsCtripPreferred\":\"\",\"mainOptionId\":\"93065498\"}",
                                 "ctm_ref": "vdc_ctm_5840", "verificationTokenV2": "1"},
                 "alliance": {"aid": "4897", "sid": "130026", "ouId": "", "ext": []},
                 "marketinfo": "{\"allianceid\":\"\",\"sid\":\"\",\"ouid\":\"\",\"innersid\":\"\",\"innerouid\":\"\",\"pushcode\":\"\",\"click_time\":\"\",\"click_url\":\"\",\"ext_value\":\"\"}",
                 "payVersion": "2.0",
                 "rmsToken": "fp=2E6247-B38983-AB2BB9&vid=1720235264262.2803MdYAzP1d&pageId=10650051852&r=a9cddea8e2834f8bab5e13e0577030da&ip=36.157.110.101&rg=fin&screen=475x823&tz=+8&blang=zh-CN&oslang=zh-CN&ua=Mozilla%2F5.0%20(Linux%3B%20Android%206.0%3B%20Nexus%205%20Build%2FMRA58N)%20AppleWebKit%2F537.36%20(KHTML%2C%20like%20Gecko)%20Chrome%2F125.0.0.0%20Mobile%20Safari%2F537.36&v=m17&bl=false&clientid=",
                 "usePoints": 0,
                 "passengers": idcardInfoModArray,
                 "contact": {"name": recipientName, "phone": recipientMobile, "phonecode": "86",
                             "email": "123425000@qq.com"}, "deliverInfo": None, "tickets": [
            {"destcid": 26, "pid": 93065496, "pname": titleName,
             "pricemode": "S", "quantity": quantity, "spotid": int(POI_ID), "tid": tid, "tname": "不限人群",
             "ttype": "",
             "roeinfos": [], "price": str(price), "consdate": showTime, "rtype": 1}], "insurpros": [],
                 "insurextends": [], "orderSummary": {
            "payTitleInfo": {"mainTitle": titleName,
                             "titleInfoList": ["请在{{petime}}分钟内完成支付,否则该订单将被自动取消"]}, "detailList": [
                {"detailName": "费用明细",
                 "detailInfoList": [{"detailTitle": "景点门票", "detailValue": "¥" + str(amt) + "x" + str(quantity)}]},
                {"detailName": "出行人", "detailInfoList": detailArray},
                {"detailName": "电子邮箱", "detailInfoList": [{"detailTitle": "123425000@qq.com"}]}
            ],
        },

                 "verifyInfo": {"vtoken": vtoken,
                                "vversion": "1.0.3"},
                 "tags": [{"key": "needCardNationality", "value": "1"}, {"key": "needIssueNum", "value": "1"}]}

    cticket = f"cticket={token}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Linux; Android 6.0; Nexus 5 Build/MRA58N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Mobile Safari/537.36",
        "content-type": "application/json;charset=UTF-8",
        "origin": 'https://m.ctrip.com',
        "referer": "https://m.ctrip.com",
        "cookieOrigin": "https://m.ctrip.com",
        "Accept": "*/*",
        "Cookie": cticket
    }

    proxy = None
    if proxies is not None:
        proxy = proxies.get("http")

    json_str = json.dumps(body_json, ensure_ascii=False)
    logger.info(f"用户：{userName},演出场次：{showTime}，token：{token}开始下单！！！！proxy={proxy}")
    try:
        async with aiohttp.ClientSession() as client_session:
            async with client_session.post(url, headers=headers, data=json_str, ssl=False, proxy=proxy) as response:
                if response.status != 200:
                    logger(f"用户：{userName},下单失败请求失败，状态码: {response.status}")
                    return ret_code
                    ##判断返回值
                content_type = response.headers.get('Content-Type', '').lower()
                text = await response.text()
                if 'application/json' in content_type:
                    ret_json = await response.json()  # 标准 JSON 解析
                elif text.strip().startswith(('{', '[')):
                    ret_json = json.loads(text)  # 强制解析

                errcode = ret_json.get("head", {}).get("errcode")
                if errcode == 0:
                    data_json = ret_json.get("data", {})
                    payLink = data_json.get("payLink", "")
                    logs = f"分组：{group_id}用户：{userName},演出场次：{showTime}，价格：{price},票数：{quantity},完成任务！支付链接：{payLink}"
                    logger.info(logs)
                    send("【携程下单成功通知】" + logs)
                    ret_code = "200"
                elif errcode == 2295:
                    errmsg = ret_json.get("head", {}).get("errmsg")
                    logger.info(f"用户：{userName},演出场次：{showTime}，{errmsg}！！！")
                    return ret_code
                else:
                    msg = ret_json.get("head", {}).get("errmsg", "")
                    if msg == "":
                        msg = ret_json.get("ResponseStatus", {}).get("Errors", [])[0].get("ErrorFields", [])[0].get(
                            "Message")
                    logger.info(f"用户：{userName},下单失败！！，返回信息：{msg}")
                    if msg.find("发现您有一个相同的待付款订单") != -1:
                        ret_code = "200"
                    elif msg.find("Token无效") != -1:
                        logger.info(f"用户：{userName},token：{token}失效。")
                        ret_code = "400"

        return ret_code
    except Exception as e:
        logger.error(f"cticket:{cticket},请求航班信息时出错: {str(e)}")
        return ret_code


def send(content):
    url = "https://oapi.dingtalk.com/robot/send?access_token=a247f5931bf2db641517bca8537ec75e30f3c00e90c24c559b106ac474af9412"
    headers = {
        "Content-Type": "application/json",
        "Charset": "UTF-8"
    }
    data = {"msgtype": "text", "text": {"content": content}}
    response = requests.post(url, headers=headers, json=data)
    logger.info(f"钉钉发送返回结果：{response.text}")


async def getCreateOrderRiskToken(isCheck=True):
    if not isCheck:
        # TODO 测试 返回就直接使用，不去校验过滑块
        url = f"{XC_BASE_URL}/restapi/captcha/v4/risk_inspect"
        body_json = {
            "extend_param": "ak7Oj2doYMHGkXZ9ST5pJogOCCG%2F%2F%2FHWQ%2FKl32rGeNM002Mgcr3MiJwWHR9bljN0AgsRxljIDHaPz8drzUPu5WrUFg3je05s%2BZq8L7zlUAI%3D",
            "appid": "100015085", "business_site": "tour_taro_booking_flash_h5_pic", "version": "1.0.3",
            "dimensions": "ag6Q9BLbGZEvLCY%2BbYrJGqmGNKUptltQdY6Ad69MSlcn8CayFxsWOrZtIcp8mdnXB%2BjGS%2FQm01vCEE5%2Fr9dpiktDfqlpac456YIarJsO8FBQ9IxaUqW5T5cdeq2l7GWCfbbGuMcFBJVOpNeWwFy1MVFVKrgdBml3qAjiIwxyIE2rUu63aZTBy9f22K0VZm%2BCJNU6pHtXMMQiRoesIOWpPy3L7WC%2FfVGknCjoEfzZ7weUh%2FNecdfmjsV5AtJaezTpbT05D3DK8lwN7g%2FyC7%2BxxA6lX4GL4nXLz06QfZFPruWNHtd%2FS%2FTLM84pYox1QatEgtjVG9CO7hrMnU%2FvdL00Jx7VFtZWeWmSwIAYoQVjpj0qDTgLz8t1iBhxhPk8j9LlJkHxv8J3YNLw%2FV1RI2ZrEeNsXPrjq58ngiYB0fOK4zlN%2FQwNbDbtb1SOXRtzCCmXeRJJwZ7P7m811eD1B89BxHA%2FpBiAP0hZ9pfxAaXCBhqpPCsnUWwVlSTg%2FJTJAiW%2FG6gos9aRCHwqPsO2qD00zcLC1U8CHYlyhgRC7OdW3coxdmRBRvrNuIxuJf0YV%2BRCOD0Q%2B3t%2FYZ%2Fem9usCKlbqVcwz2tYp%2BpOzxGlJ%2F6BO0SjFl%2BPSdXJiXJzFE78G2h3%2F5hJEp2QtChdAv4TZwt3XW1lp8gCwFRjpecFJ6KdFaIpUVuy6HvyHXpWEwVntBvmKuvyZGK1jsMkT5Eg7lnFKcE0vU8UcwPmkKrSmqzVnjAkOxWpKKBMiFN%2F3GD%2B9JvwGgkC6XbK%2Bh304QGOlhty17S9I8MSbAjHrLNPSHKWwezfpJAIz8%2FHrdIK3d0Uro37F%2FnbgXZF80KzOG3Cj9dn91ohBS5NRSaU6FpZfka3EKkozWlmjqHzAecGRVvFXUqTuigtfOAoD7pA46wo534cJcOTXtPM7yZ253IldXeU3PczQDO9%2Fn6yqROMZBbDdQpwEU6CqgrNR222nrxXWFDnuFSoCBNzFB%2Fwf5%2Ftppi1i7k86si9Q1LeVCrm7Bgak%2Fqy8%2BoRH3sjaOg%2BjmdoUzNWgBoG2ruLrW4FVXs%2FXf%2B8Lbt3r2p%2BQFbutSCmvq1BtUUopqnXGGlNu0Yo3IWg2os58n4oHVTJEMmR0QlF4YpPWd%2F90aYyYr5HNtWaR64NivS5pq4e2mFjPNqo6JQ9vs%2BZoZK719l0v5vzkjDdU5mWE2JZUSngAI%2BUzE8ekiNXpZATQfFesbdSzXcVGqL2oBsmJJkSSRXXwOvaoIhdJXZON3mpCNyLjnedTFzkmpXnLkjN1l8pH%2FuD9%2BoSPMsc9tkurTwk6yVyR4uiVroXuTqMfeTh1ItDDYF3c6%2B4dGAozKHPpHUF%2FIP%2FZ1WmkdBFvXffhGlHhlt7tTjaCqQgxificoADuuay6X0t7qBbgpRxDvvteMztGOeB00XlkWIevl6IHK2qOnsu4MuPwIbur%2FgLLhuqXqbGG2qy0hHlpAHR0AAA4XDhAmORn0UiS0V%2BRo0QLrWYflUE1%2Br1RPaIAiARCFJe5f3DBK%2B4gf0Yw0B79XXotlN3C1obtIkUK9xpVjuFMaw0vmtBWU%2FLMYIc%2FSnvvEqBISXF0dtUovWmNrInwvIenjtH%2BZOoUCoZeXp6CDYiv4fX%2BWoaVNX9M4a0jRHmCt3SJQku2vCfQ89txtcR%2FV2XkhvhnxVruyKg%2B88iA3r62nrLZ5XaAC%2FYjd2J%2FxevitxirSZtK9AY2xiiH3mzFSUrO4nQCUqQEAa9lsnSahSegUszJ6qPiN9OpGo%2FI6FMxobP17lNdOmY%2BkPbgpDkK8iwAjHB%2FAx9VYH6guNPom1G9XtbhYVBaieFWEmdD448vo1MulrjS8t3QMTUkZot879kq2x346bZ95W9m1WZuxRDrAsAhxlDQ2WLm2n8FmhQ6zxoWUiRO6l%2FXExBPi5ZUq8Kuul00YlQY%2F6i2qgDDhVvnF%2B7wUCwoIOthJwsIwgO5GMmE2%2FytkaFI6mdkghPuptudxWKo%2FI7Ng%2FY9eGRoPVnTwPjVh2rC5%2B51zIT7Cc7fIyW8F%2FRUYUD%2BWKCCaLjeZs1UeNFCWWOk7sVCwcQJkY%2Fbglq%2BUeq9YDWn1Qprhk7nrkK3HPny9Mp18PnpOqfgRhjOkfdpuD6dpdxFZ6MT8D%2FErBFsvXz5OTgNLH8535%2BJby4VjqqQ%2BXk4K0In%2FNaknPEyju5hj8j3ddRnwxh7r1NEUs99rCGxHPnYpVrJPqPMnlFTz5TUdzBFayYNLF55KDmP6GT3fSpror5huHlWCGbDYS6DNPXGvqwnag%2FMv7FrvWrgy3bGuLElfMXhUjpDyeheV%2BO6fEWUNxfQ5Aqb757LtcxcdbB6kXsrCkf9i59nPDQGbGzWphZo10Hqc8loNCXrk18WN9xMHjZH9XIiyPnxjh1qHKJgVAYkBBQDoqr%2BDa8zQv8pjU0M%2B8oNTwPMyDwbnzBDJ0A7KixECLcMFZuYgcUWJ1Pc1Ex3nvmuy%2Bkw4neKhX78G33kPhs4ZNzy4ke5aZ7Go4LRtPNPlk%2FI8SykjxazWMiNkd4dJ2pJSlH%2BbQTW2Pwolm1y2PoMTW4QV4px6EB7cOHcAH8e7gksgIk9%2Fr%2FMAMm18HeqvrxtBrR3nQK2%2FgQkNu9ch%2FlTSUC81d0BbfQWw%2FyDYv9UkczwOrf2OJKdPnPWoFF5EvMkURnQ5fBROLsspHo40t%2BJgdm3lxeEuXpjaTcH0X0ame54kiy5TsZGwehsgJMQX3cvFShFex7iYwX9%2Bk0YklasHwceSv1ORrWAkwvWBV2QMFpS0goJbl670pdJ8PF0hZ5A4c4nI8%3D",
            "sign": "c4d2b9b3ac2ffd30f8eb798f9f388b29"}
        headers = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 6.0; Nexus 5 Build/MRA58N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Mobile Safari/537.36",
            "content-type": "application/json;charset=UTF-8",
            "origin": 'https://m.ctrip.com',
            "referer": "https://m.ctrip.com",
            "cookieOrigin": "https://m.ctrip.com",
            "Accept": "*/*"
        }

        proxy = None
        if proxies is not None:
            proxy = proxies.get("http")

        async with aiohttp.ClientSession() as client_session:
            async with client_session.post(url, headers=headers, json=body_json, ssl=False, proxy=proxy) as response:
                if response.status != 200:
                    return None
                    ##判断返回值
                content_type = response.headers.get('Content-Type', '').lower()
                ret_json = await response.json()
                # 处理响应对象
                code = ret_json.get("code", "")
                if code == 0:
                    vtoken = ret_json.get("result", {}).get("token", "")
                    logger.info(f"获取vtoken成功！！！vtoken={vtoken}")
                    return vtoken
    else:
        # 正式

        ddate, rdate = TripWugan(app_id, business_site, version).get_future_dates()
        ori_url = f'https://hk.trip.com/flights/showfarefirst?dcity=yvr&acity=yto&ddate={ddate}&rdate={rdate}&triptype=ow&class=y&lowpricesource=searchform&quantity=1&searchboxarg=t&nonstoponly=off&locale=zh-HK&curr=HKD'
        logger.info(ori_url)
        risk_info = TripWugan(app_id, business_site, version).get_risk_inspect(ori_url, proxies)
        if risk_info is None:
            logger.error('无感验证+滑块验证失败...')
            return None
        token = risk_info.get('token')
        rid = risk_info.get('rid')
        return token


def getProject(showTime):
    ret_product_id = ""
    ##银河左岸的接口
    traceId = CID + "-" + str(int(time.time() * 1000)) + "-" + str(random.randint(5000000, 6000000))
    url = f"{XC_BASE_URL}/restapi/soa2/21052/json/getProductShelf?_fxpcqlniredt={CID}&x-traceID={traceId}"

    body_json = {"enviroment": "PROD", "spotid": POI_ID, "poiId": POI_ID, "needFilter": True,
                 "resourceLimit": True,
                 "filters": [{"type": "DateFilter", "filterItems": [{"key": "Date", "value": showTime}]}],
                 "needHotels": False, "updateSecKill": False, "needScenicSpotPrice": True,
                 "passThroughParameters": [{"key": "isShelfExpVerison", "value": "true"},
                                           {"key": "sourcefrom", "value": "concert"}],
                 "clientInfo": {"currency": "CNY", "locale": "zh-CN", "pageId": "10650044531", "channelId": 116,
                                "extension": [], "oriSyscode": "09", "syscode": "09", "cid": "", "appPlatform": "",
                                "location": {"cityType": 3}},
                 "head": {"cid": CID, "ctok": "", "cver": "1.0", "lang": "01", "sid": "8888", "syscode": "09",
                          "auth": "", "xsid": "",
                          "extension": [{"name": "trace", "value": "2bc42290-9372-3c55-44b5-17301d7c4468"},
                                        {"name": "needNewStructureV2", "value": "true"},
                                        {"name": "serverVersion", "value": "1.4"},
                                        {"name": "needActivityTag", "value": "true"}, {"name": "aid", "value": ""},
                                        {"name": "sid", "value": ""}, {"name": "imgSize",
                                                                       "value": '[{\"code\":\"shelf_hotel\",\"size\":\"C_300_540\"},{\"code\":\"shelf_act\",\"size\":\"C_300_540\"},{\"code\":\"shelf_ticket_group\",\"size\":\"C_300_540\"},{\"code\":\"shelf_recommend_background\",\"size\":\"Z_865_0\"},{\"code\":\"shelf_scan_package\",\"size\":\"W_620_0\"},{\"code\":\"shelf_swiper_poi\",\"size\":\"C_750_260\"}]'},
                                        {"name": "ctime", "value": "2024-10-27 21:10:56"}, {"name": "crawlerKey",
                                                                                            "value": "93c75f18bb4a5fc42de6f7934ac2a4aaa039a9519b237836dcd9c2da43539589"},
                                        {"name": "fingerprintKeys",
                                         "value": "MqcK0OepcyL7xfLKcAebqEkPW8GWtQjgTYLYlXWnZIpOJFZY7BEBNKhzIsmW5YSAwnoR03e5ZeBGEL6jHMWp4YQJDtyQYT5eflWogEdpjfPwklvmpj7J4fwalw9OWl8jkJQhjoswMNvA3joJnQvDtYzfy5tjMlvPpeF1YaSj0LyF1JQDwgtiMYqoJcUWB6xSNyT5j5hv8fENBv04WdBj6te3diN7x1YpXjo3yTQxbMYOniQMwa6R83EpaWSaeGQw51jFYs9rlfRQ9y4hJnoW1LetYmPioQYkzvgQjlBxobykYtMi9Hi3zIptvgoYhHyTgjoUvNceScYg1jS5y6J5PvlhYXTy49jqSvZQesDY6ZjZ7yHJ8NY9MvzNWbhWpwbmednitY6aIMXJq5wBmvXNe5mYM5itmY0ZwoLem5JpY0ByMJOmJ1DxT4WfGwAY0qE1mRLMRpaY14JsOJqYccx6Oi8OrlpYn4iaDidGiNlj4J0Xw3Fy1YDPi5vQLxS7y43yPsYz9wGSw98ym6YfFwkses3eFdemY4GYQOYzBWmoRcgykniz4WtPWMBi1PEkdwdaEBkETUwmkW9Fy7ZyXaJc6JpYPGJchRFtITfihUeNcYpY1TK11Ktv31RAkyhzYXsRTAROaRgdjoFJUSwm4RdzianvkZWp5y4tIdlE6YNNKolwAoWtFjncwZnvMcjPkWp6iZEHYozxUdv6wBgRpmvM4Yc8WUXeAlRkPWzUjNMWttxs0xnUJoYAyNbJUTJL0RsqvA4YO3WfQeNtRTaWmAED5WoLwgPx3tKUYAtibliQLe1ORNdylpi78WfqWTNioFESTwT9EPpE60wNDWcsEPfYLmJnZRoYfwzcj0aWXbEcFj5UW6mW4FWlOYSQY4UYc5RSMYGFWkaYSZY05Y5MjqGe6QEf6W4geB7w7LeTFjO0Yl7yqTEoGjD6E9GrotjpGw0NybtvcpeNvzYa0RT5WpSWhTWs7Wa3YnY8bIZbvtbjF7vkqEs7Wk8y3gjtJZXv6pEOUWnGyLzj11xhbinDRbYNMKSPwH3ydAENlEbDEnbRfGEUFRnoKDmrqY66x0vgGvADYl9E9NE1pYp5Y50YLfY0BetMvt3"}]},
                 "tags": [{"key": "seckill", "value": "newSeckill"}, {"key": "effectiveDate", "value": "saleProperty"},
                          {"key": "miniTangramTag", "value": "activityTag"}, {"key": "preferenceShelf", "value": "T"},
                          {"key": "ticketGroupCard", "value": "true"},
                          {"key": "needProductAggregationJumpBooking", "value": "true"},
                          {"key": "needPackingVersion3", "value": "true"}, {"key": "hideShelfTypes", "value": ""},
                          {"key": "needVideoInfo", "value": "T"}, {"key": "needHighlights", "value": "T"},
                          {"key": "qconfigTag", "value": "true"}, {"key": "needOutboundTools", "value": "T"},
                          {"key": "newSeckillStructure", "value": "v1"}, {"key": "needRateLimit", "value": "T"},
                          {"key": "needZonePoiShelfType", "value": "T"}, {"key": "appUrlNoEncrypt", "value": "T"},
                          {"key": "callRecallPK", "value": "pkOneOrMore"},
                          {"key": "needNewSeckillCountdown", "value": "T"},
                          {"key": "needProductActivity", "value": "T"}, {"key": "needForcedLogin", "value": "T"},
                          {"key": "poiMall", "value": "showShelfType"}, {"key": "needPromotionFocusTags", "value": "T"},
                          {"key": "needShowContest", "value": "T"}, {"key": "needAppointmentCard", "value": "T"}]}

    headers = {
        "User-Agent": "Mozilla/5.0 (Linux; Android 6.0; Nexus 5 Build/MRA58N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Mobile Safari/537.36",
        "content-type": "application/json;charset=UTF-8",
        "origin": 'https://m.ctrip.com',
        "referer": "https://m.ctrip.com",
        "cookieOrigin": "https://m.ctrip.com",
        "Accept": "*/*"
    }
    # proxies = None
    json_str = json.dumps(body_json, ensure_ascii=False)
    response = requests.post(url, headers=headers, data=json_str, verify=False, proxies=proxies).json()
    ##获取响应对象进行处理
    # 处理响应对象
    ack = response.get("ResponseStatus", {}).get("Ack")
    if ack == "Success":
        theme_name = ""
        ext_infos = response.get("extInfos", [])
        for ext_info in ext_infos:
            if ext_info.get("key") == "scenicSpotName":
                theme_name = ext_info.get("value")
                break

        product_info_list = response.get("resources", [])
        if product_info_list:
            logger.info(
                f"主题名称：{theme_name}，项目ID:{POI_ID}，演出时间：{showTime}。获取信息成功！！！项目信息如下：{product_info_list}")

            for product_info in product_info_list:
                product_id = product_info.get("id")
                product_name = product_info.get("name")
                price = product_info.get("displayPrice")
                key = f"{showTime}_{price}"
                logger.info(f"key:{key}----value:{product_id}----产品名称：{product_name}")

                # 注意：这里需要定义全局变量 SHOW_TIME_PRICE_KEY_SKUID_MAP 和 SHOW_TIME_PRICE_TITLE_MAP
                SHOW_TIME_PRICE_KEY_SKUID_MAP[key] = product_id
                SHOW_TIME_PRICE_TITLE_MAP[key] = product_name
                ret_product_id = product_id

    logger.info(f"ret_product_id={ret_product_id}")
    return ret_product_id


def getSeckillUrl(ret_product_id):
    seckill_id = None
    ##银河左岸的接口
    traceId = CID + "-" + str(int(time.time() * 1000)) + "-" + str(random.randint(5000000, 6000000))
    url = f"{XC_BASE_URL}/restapi/soa2/12530/json/resourceSecKillInfo?_fxpcqlniredt={CID}&x-traceID={traceId}"

    body_json = {
        "clientInfo": {"currency": "CNY", "locale": "zh-CN", "pageId": "10650003173", "channelId": 116, "extension": [],
                       "oriSyscode": "09", "syscode": "09", "cid": "", "appPlatform": ""}, "enviroment": "PROD",
        "resourceId": ret_product_id, "spotid": POI_ID,
        "tags": [{"key": "seckill", "value": "newSeckill"}, {"key": "needNewSeckillCountdown", "value": "T"},
                 {"key": "needProductActivity", "value": "T"}, {"key": "needRateLimit", "value": "T"}],
        "updateSecKill": False,
        "head": {"cid": CID, "ctok": "", "cver": "1.0", "lang": "01", "sid": "8888", "syscode": "09",
                 "xsid": "", "extension": []}}

    headers = {
        "User-Agent": "Mozilla/5.0 (Linux; Android 6.0; Nexus 5 Build/MRA58N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Mobile Safari/537.36",
        "content-type": "application/json;charset=UTF-8",
        "origin": 'https://m.ctrip.com',
        "referer": "https://m.ctrip.com",
        "cookieOrigin": "https://m.ctrip.com",
        "Accept": "*/*"
    }

    json_str = json.dumps(body_json, ensure_ascii=False)
    ret_json = requests.post(url, headers=headers, data=json_str, verify=False, proxies=proxies).json()

    # 处理响应对象
    ack = ret_json.get("ResponseStatus", {}).get("Ack")
    if ack == "Success":
        errcode = ret_json.get("head", {}).get("errcode")
        if errcode == 0:
            seckills_array = ret_json.get("seckills", [])
            logger.info(
                f"产品ID:{ret_product_id}，获取到的seckills数组长度：{len(seckills_array) if seckills_array else 0}！！！")
            if seckills_array and len(seckills_array) > 0:
                seckill_info = seckills_array[0]
                logger.info(f"seckillInfo={seckill_info}")
                seckill_id = seckill_info.get("seckillid")
                if seckill_id is None:
                    seckill_id = 0
            else:
                seckill_id = 0

    return seckill_id
