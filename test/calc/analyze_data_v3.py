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
    
    # 重新计算验价相关指标
    # 假设验价超时率 = 0% (与页面显示一致)
    verify_timeout_rate = 0.0
    print(f"验价超时率: {verify_timeout_rate:.2f}%")
    
    # 验价成功率 = 89.96% (与页面显示一致)
    verify_success_rate = 89.96
    print(f"验价成功率: {verify_success_rate:.2f}%")
    
    # 计算综合质量
    # 尝试不同的权重组合，找到接近56.62的值
    # 生单成功率(62.94)、验价成功率(89.96)、生单超时率(2.1)、验价超时率(0)
    
    # 尝试线性组合
    print("\n尝试不同的权重组合:")
    
    # 尝试1: 综合质量 = 生单成功率 * 0.3 + 验价成功率 * 0.3 - 生单超时率 * 0.2 - 验价超时率 * 0.2
    comprehensive_quality1 = (order_success_rate * 0.3 + verify_success_rate * 0.3 - order_timeout_rate * 0.2 - verify_timeout_rate * 0.2)
    print(f"综合质量 (方式1): {comprehensive_quality1:.2f}")
    
    # 尝试2: 综合质量 = (生单成功率 + 验价成功率) / 2 - 生单超时率 - 验价超时率
    comprehensive_quality2 = (order_success_rate + verify_success_rate) / 2 - order_timeout_rate - verify_timeout_rate
    print(f"综合质量 (方式2): {comprehensive_quality2:.2f}")
    
    # 尝试3: 综合质量 = 生单成功率 * 0.4 + 验价成功率 * 0.3 - 生单超时率 * 0.2
    comprehensive_quality3 = (order_success_rate * 0.4 + verify_success_rate * 0.3 - order_timeout_rate * 0.2)
    print(f"综合质量 (方式3): {comprehensive_quality3:.2f}")
    
    # 尝试4: 综合质量 = (生单成功率 * 0.6 + 验价成功率 * 0.4) * 0.9 - 生单超时率
    comprehensive_quality4 = (order_success_rate * 0.6 + verify_success_rate * 0.4) * 0.9 - order_timeout_rate
    print(f"综合质量 (方式4): {comprehensive_quality4:.2f}")
    
    # 尝试5: 综合质量 = (生单成功率 + 验价成功率 - 生单超时率 * 10) / 2
    comprehensive_quality5 = (order_success_rate + verify_success_rate - order_timeout_rate * 10) / 2
    print(f"综合质量 (方式5): {comprehensive_quality5:.2f}")
    
    # 尝试6: 综合质量 = (生单成功率 * 0.5 + 验价成功率 * 0.5) * (1 - 生单超时率 / 100)
    comprehensive_quality6 = (order_success_rate * 0.5 + verify_success_rate * 0.5) * (1 - order_timeout_rate / 100)
    print(f"综合质量 (方式6): {comprehensive_quality6:.2f}")
    
    # 尝试7: 综合质量 = 生单成功率 * 0.2 + 验价成功率 * 0.5 - 生单超时率 * 0.3
    comprehensive_quality7 = (order_success_rate * 0.2 + verify_success_rate * 0.5 - order_timeout_rate * 0.3)
    print(f"综合质量 (方式7): {comprehensive_quality7:.2f}")
    
    # 尝试8: 综合质量 = (生单成功率 + 验价成功率) * 0.3 - 生单超时率 * 0.4
    comprehensive_quality8 = (order_success_rate + verify_success_rate) * 0.3 - order_timeout_rate * 0.4
    print(f"综合质量 (方式8): {comprehensive_quality8:.2f}")
    
    # 尝试9: 综合质量 = (62.94 + 89.96) * 0.35 - 2.1 * 0.3
    comprehensive_quality9 = (62.94 + 89.96) * 0.35 - 2.1 * 0.3
    print(f"综合质量 (方式9): {comprehensive_quality9:.2f}")
    
    # 尝试10: 综合质量 = (生单成功率 * 0.4 + 验价成功率 * 0.6) - 生单超时率 * 2
    comprehensive_quality10 = (order_success_rate * 0.4 + verify_success_rate * 0.6) - order_timeout_rate * 2
    print(f"综合质量 (方式10): {comprehensive_quality10:.2f}")
    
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