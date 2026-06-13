'''
西岸航空公司接口查询
'''
import requests
import urllib3
from bs4 import BeautifulSoup

from apps.utils.loggings import web_app_log as logger


def get_carriers_info(order_prefix: str,proxies=None):
    '''
    获取航司信息
    :return:
    '''
    if len(order_prefix) != 3:
        logger.error(f"订单前缀长度错误，请检查！！！order_prefix={order_prefix}")
        return None


    url = f"https://www.seabay.cn/cn/airlines/{order_prefix}.html"

    logger.error(f"【航司信息】查询url={url}！！！！")
    response = requests.get(url, verify=False,proxies=proxies)
    status_code = response.status_code
    if status_code != 200:
        logger.error(f"【航司信息】查询失败，状态码不正确。status_codee={status_code}！！！！")
        return None

    html = response.text
    soup = BeautifulSoup(html, 'html.parser')
    row = soup.find('tr').find_next_sibling('tr')  # 找到数据行
    if row is None:
        logger.error(f"【航司信息】查询失败，数据行不存在！！！！air_code={order_prefix}")
        return None

    # 获取第一个 <td> 标签对象（Prefix）
    prefix_tag = row.find('td')
    prefix = prefix_tag.get_text(strip=True)  # 提取文本 "838"

    # 获取下一个 <td> 兄弟标签（IATA Code）
    iata_code_tag = prefix_tag.find_next_sibling('td')
    iata_code = iata_code_tag.get_text(strip=True)  # 提取文本 "WS"

    # 获取第三个 <td> 中的 <a> 标签文本（中文名）
    chinese_name_tag = iata_code_tag.find_next_sibling('td').find('a')
    chinese_name = chinese_name_tag.get_text(strip=True)  # 提取文本 "西捷航空"
    return {
        "order_prefix": prefix,
        "air_code": iata_code,
        "cn_name": chinese_name
    }
if __name__ == '__main__':
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    ret_json = get_carriers_info("566", {})
    print(ret_json)
    ret_json = get_carriers_info("838", {})
    print(ret_json)

    # 创建一个空列表存储数据
    # data = []
    # max_retries = 3  # 设置最大重试次数
    #
    # for num in range(521, 551):
    #     if num % 50 == 0:
    #         proxies = get_pinzan_ip()  # 每50次请求更换一次代理
    #
    #     air_code = str(num).zfill(3)
    #     logger.info(f"开始查询：{air_code}的信息！")
    #
    #     retry_count = 0
    #     success = False
    #
    #     while retry_count < max_retries and not success:
    #         try:
    #             ret_json = get_carriers_info(air_code, proxies)
    #             if ret_json is not None:
    #                 prefix = ret_json.get("order_prefix", "")
    #                 air_code = ret_json.get("air_code", "")
    #                 cn_name = ret_json.get("cn_name", "")
    #
    #                 # 添加数据到列表
    #                 data.append({
    #                     "订单前缀": prefix,
    #                     "航空公司代码": air_code,
    #                     "中文名称": cn_name
    #                 })
    #
    #             success = True
    #
    #         except Exception as e:
    #             retry_count += 1
    #             if retry_count < max_retries:
    #                 logger.warning(f"查询失败：{air_code}，正在重试 {retry_count}/{max_retries}。错误：{str(e)}")
    #                 time.sleep(1)  # 重试前等待1秒
    #             else:
    #                 logger.error(f"查询失败：{air_code}，已达到最大重试次数。错误：{str(e)}")
    #
    #     if not success:
    #         logger.error(f"最终未能获取 {air_code} 的信息")
    #
    # # 转换为 DataFrame 并写入 Excel
    # if data:  # 只有data不为空时才写入
    #     df = pd.DataFrame(data)
    #     try:
    #         df.to_excel("订单号前缀对应的航司.xlsx", index=False)
    #         print("数据已成功写入 Excel 文件：订单号前缀对应的航司.xlsx")
    #     except Exception as e:
    #         logger.error(f"写入Excel文件失败：{str(e)}")
    # else:
    #     logger.error("没有获取到任何数据，未创建Excel文件")



