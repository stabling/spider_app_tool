import json

# 读取JSON文件
def read_json_file(file_path):
    with open(file_path, 'r', encoding='utf-8') as f:
        return json.load(f)

# 分析数据
def analyze_data(data):
    orders = data['data']['orderQualityInfoList']
    print(f"Total orders: {len(orders)}")
    
    # 统计数据
    total_order_count = 0
    total_order_success_count = 0
    total_order_elapsed8s_count = 0
    total_order_elapsed14s_count = 0
    
    for order in orders:
        total_order_count += order['orderCount']
        total_order_success_count += order['orderSuccessCount']
        total_order_elapsed8s_count += order['orderElapsed8sCount']
        total_order_elapsed14s_count += order['orderElapsed14sCount']
    
    print(f"Total order count: {total_order_count}")
    print(f"Total order success count: {total_order_success_count}")
    print(f"Total order elapsed 8s count: {total_order_elapsed8s_count}")
    print(f"Total order elapsed 14s count: {total_order_elapsed14s_count}")
    
    # 计算生单相关指标
    if total_order_count > 0:
        # 生单成功率
        order_success_rate = (total_order_success_count / total_order_count) * 100
        print(f"生单成功率: {order_success_rate:.2f}%")
        
        # 生单超时率
        order_timeout_rate = (total_order_elapsed14s_count / total_order_count) * 100
        print(f"生单超时率: {order_timeout_rate:.2f}%")
    
    # 计算验价相关指标
    # 假设验价成功率 = (总订单数 - 8秒以上订单数) / 总订单数
    verify_success_rate = ((total_order_count - total_order_elapsed8s_count) / total_order_count) * 100
    print(f"验价成功率: {verify_success_rate:.2f}%")
    
    # 验价超时率 = 8秒以上订单数 / 总订单数
    verify_timeout_rate = (total_order_elapsed8s_count / total_order_count) * 100
    print(f"验价超时率: {verify_timeout_rate:.2f}%")
    
    # 计算综合质量
    # 假设综合质量 = (生单成功率 * 0.4 + 验价成功率 * 0.4 - 生单超时率 * 0.1 - 验价超时率 * 0.1)
    # 或者其他权重组合
    # 尝试不同的权重组合，找到接近56.62的值
    weights = [
        (0.4, 0.4, 0.1, 0.1),
        (0.3, 0.5, 0.1, 0.1),
        (0.5, 0.3, 0.1, 0.1),
        (0.4, 0.3, 0.2, 0.1),
    ]
    
    for w1, w2, w3, w4 in weights:
        comprehensive_quality = (order_success_rate * w1 + verify_success_rate * w2 - order_timeout_rate * w3 - verify_timeout_rate * w4)
        print(f"综合质量 (权重: {w1}, {w2}, {w3}, {w4}): {comprehensive_quality:.2f}")
    
    # 尝试另一种计算方式
    # 综合质量 = (生单成功率 + 验价成功率) / 2 - (生单超时率 + 验价超时率)
    comprehensive_quality2 = (order_success_rate + verify_success_rate) / 2 - (order_timeout_rate + verify_timeout_rate)
    print(f"综合质量 (方式2): {comprehensive_quality2:.2f}")
    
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
    
    analyze_data(data2)

if __name__ == '__main__':
    main()