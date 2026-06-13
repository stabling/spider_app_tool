import json
import os

# 读取JSON文件
def read_json_file(file_path):
    with open(file_path, 'r', encoding='utf-8') as f:
        return json.load(f)

# 分析数据
def analyze_data(data1, data2):
    # 合并两个文件的数据
    all_orders = []
    
    if data1 and 'data' in data1 and 'orderQualityInfoList' in data1['data']:
        all_orders.extend(data1['data']['orderQualityInfoList'])
    
    if data2 and 'data' in data2 and 'orderQualityInfoList' in data2['data']:
        all_orders.extend(data2['data']['orderQualityInfoList'])
    
    print(f"Total orders: {len(all_orders)}")
    
    # 统计数据
    total_order_count = 0
    total_order_success_count = 0
    total_order_elapsed8s_count = 0
    total_order_elapsed14s_count = 0
    
    for order in all_orders:
        total_order_count += order['orderCount']
        total_order_success_count += order['orderSuccessCount']
        total_order_elapsed8s_count += order['orderElapsed8sCount']
        total_order_elapsed14s_count += order['orderElapsed14sCount']
    
    print(f"Total order count: {total_order_count}")
    print(f"Total order success count: {total_order_success_count}")
    print(f"Total order elapsed 8s count: {total_order_elapsed8s_count}")
    print(f"Total order elapsed 14s count: {total_order_elapsed14s_count}")
    
    # 计算各项指标
    if total_order_count > 0:
        # 成功率
        success_rate = (total_order_success_count / total_order_count) * 100
        print(f"Success rate: {success_rate:.2f}%")
        
        # 超时率
        timeout_rate = (total_order_elapsed14s_count / total_order_count) * 100
        print(f"Timeout rate: {timeout_rate:.2f}%")
        
        # 8秒以上比率
        elapsed8s_rate = (total_order_elapsed8s_count / total_order_count) * 100
        print(f"Elapsed 8s rate: {elapsed8s_rate:.2f}%")
    
    return {
        'total_order_count': total_order_count,
        'total_order_success_count': total_order_success_count,
        'total_order_elapsed8s_count': total_order_elapsed8s_count,
        'total_order_elapsed14s_count': total_order_elapsed14s_count
    }

# 主函数
def main():
    file2 = 'D:\\workshop\\yuetu\\yuetu_spider\\spider_app_tool\\test\\calc\\2.json'
    
    data2 = read_json_file(file2)
    
    analyze_data(None, data2)

if __name__ == '__main__':
    main()