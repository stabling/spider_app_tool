import pandas as pd
import os
import sys
from collections import defaultdict

# 添加项目根目录到Python路径，以便导入db_util
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, project_root)

from apps.utils.db_util import insert_auto_price_route_to_database

def read_excel_routes(file_path):
    """
    读取Excel文件，获取航线和航司两列数据
    :param file_path: Excel文件路径
    :return: 包含航线和航司数据的DataFrame
    """
    try:
        # 检查文件是否存在
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"文件不存在: {file_path}")
        
        # 读取Excel文件
        df = pd.read_excel(file_path)
        
        # 检查必要的列是否存在
        required_columns = ['航线', '航司']
        missing_columns = [col for col in required_columns if col not in df.columns]
        
        if missing_columns:
            raise ValueError(f"Excel文件中缺少以下列: {missing_columns}")
        
        # 提取需要的列
        result_df = df[['航线', '航司']].copy()
        
        # 去除空值行
        result_df.dropna(subset=['航线', '航司'], inplace=True)
        
        return result_df
        
    except Exception as e:
        print(f"读取Excel文件时出错: {e}")
        raise

def process_routes(routes_data):
    """
    处理航线数据：按航司分组，拆分航线，保留首段，检测重复
    :param routes_data: 原始航线数据DataFrame
    :return: 处理后的数据列表、去重后的数据列表和重复项信息
    """
    # 用于存储处理后的数据（包含所有数据）
    processed_data = []
    # 用于存储去重后的数据
    unique_data = []
    # 用于检测重复项
    route_dict = defaultdict(list)
    duplicates = []
    
    for index, row in routes_data.iterrows():
        airline = str(row['航司']).strip()
        route_str = str(row['航线']).strip()
        
        # 先按逗号拆分多段航线（如 "CGK-PEN,KUL-CGK"）
        if ',' in route_str:
            segments = route_str.split(',')
            # 只保留首段航线
            first_segment = segments[0].strip()
        else:
            first_segment = route_str
        
        # 再按-拆分首段航线获取始发地和目的地
        if '-' in first_segment:
            parts = first_segment.split('-')
            if len(parts) >= 2:
                origin = parts[0].strip()  # 始发地
                destination = parts[1].strip()  # 目的地
            else:
                origin = first_segment
                destination = ''
        else:
            origin = first_segment
            destination = ''
        
        # 创建唯一标识用于检测重复
        route_key = f"{airline}_{origin}_{destination}"
        
        # 构建数据项
        data_item = {
            'airline': airline,
            'origin': origin,
            'destination': destination,
            'original_route': route_str
        }
        
        # 检查是否重复
        if route_key in route_dict:
            duplicates.append({
                'airline': airline,
                'origin': origin,
                'destination': destination,
                'original_route': route_str,
                'first_occurrence_row': route_dict[route_key][0]
            })
        else:
            route_dict[route_key] = [index]
            # 只有不重复的数据才加入unique_data
            unique_data.append(data_item)
        
        # 添加到处理后的数据（包含所有数据）
        processed_data.append(data_item)
    
    return processed_data, unique_data, duplicates

def group_by_airline(processed_data):
    """
    按航司分组数据
    :param processed_data: 处理后的数据列表
    :return: 按航司分组的字典
    """
    airline_groups = defaultdict(list)
    
    for item in processed_data:
        airline_groups[item['airline']].append(item)
    
    return dict(airline_groups)

def generate_insert_sql(unique_data, platform='traveloka', threshold_rmb=10.00, output_file='insert_routes.sql'):
    """
    生成SQL插入语句文件（直接插入，不检查是否存在）
    :param unique_data: 去重后的航线数据列表
    :param platform: 平台名称，默认 'traveloka'
    :param threshold_rmb: 阈值金额，默认 10.00
    :param output_file: 输出的SQL文件名
    :return: 生成的SQL记录数
    """
    sql_statements = []
    
    print(f"\n=== 开始生成SQL语句 ===")
    print(f"平台: {platform}, 阈值: {threshold_rmb} RMB")
    print(f"待处理数据: {len(unique_data)} 条")
    print("-" * 60)
    
    for item in unique_data:
        airline = item['airline']
        origin = item['origin']
        destination = item['destination']
        route_name = f"{origin.lower()}-{destination.lower()}"
        
        # 生成直接插入的SQL语句
        sql = f"INSERT INTO `yuetu`.`yuetu_auto_price_pending_route` (`platform`, `airline_code`, `departure`, `destination`, `route_name`, `threshold_rmb`, `status`, `create_by`, `create_time`, `update_by`, `update_time`, `remark`) VALUES ('{platform}', '{airline}', '{origin}', '{destination}', '{route_name}', {threshold_rmb}, 'PENDING', '', NOW(), '', NOW(), NULL);"
        sql_statements.append(sql)
    
    # 写入SQL文件
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write('-- 自动调价航线数据导入SQL\n')
        f.write(f'-- 生成时间: {pd.Timestamp.now()}\n')
        f.write(f'-- 平台: {platform}\n')
        f.write(f'-- 总记录数: {len(sql_statements)}\n')
        f.write('-- ==========================================\n\n')
        f.write('\n'.join(sql_statements))
    
    print(f"✓ SQL文件已生成: {output_file}")
    print(f"✓ 共生成 {len(sql_statements)} 条SQL语句")
    print(f"✓ 文件大小: {os.path.getsize(output_file) / 1024:.2f} KB")
    print("-" * 60)
    print("使用说明:")
    print("1. 在MySQL客户端中执行: source /path/to/insert_routes.sql")
    print("2. 或者在Navicat/DBeaver等工具中直接运行该SQL文件")
    
    return len(sql_statements)

def insert_routes_to_database(unique_data, platform='traveloka', threshold_rmb=10.00):
    """
    将去重后的航线数据插入到数据库
    :param unique_data: 去重后的航线数据列表
    :param platform: 平台名称，默认 'traveloka'
    :param threshold_rmb: 阈值金额，默认 10.00
    :return: 插入统计信息
    """
    inserted_count = 0
    skipped_count = 0
    error_count = 0
    
    print(f"\n=== 开始插入数据库 ===")
    print(f"平台: {platform}, 阈值: {threshold_rmb} RMB")
    print(f"待插入数据: {len(unique_data)} 条")
    print("-" * 60)
    
    for item in unique_data:
        airline = item['airline']
        origin = item['origin']
        destination = item['destination']
        route_name = f"{origin.lower()}-{destination.lower()}"
        
        # 调用数据库插入方法
        result = insert_auto_price_route_to_database(
            platform=platform,
            airline_code=airline,
            departure=origin,
            destination=destination,
            route_name=route_name,
            threshold_rmb=threshold_rmb
        )
        
        if result['success']:
            if result['action'] == 'inserted':
                inserted_count += 1
                print(f"✓ [插入] {route_name} ({airline})")
            elif result['action'] == 'skipped':
                skipped_count += 1
                print(f"○ [跳过] {route_name} ({airline}) - 已存在")
        else:
            error_count += 1
            print(f"✗ [错误] {route_name} ({airline}) - {result['message']}")
    
    print("-" * 60)
    print(f"插入完成统计:")
    print(f"  成功插入: {inserted_count} 条")
    print(f"  跳过重复: {skipped_count} 条")
    print(f"  插入失败: {error_count} 条")
    
    return {
        'inserted': inserted_count,
        'skipped': skipped_count,
        'error': error_count,
        'total': len(unique_data)
    }

if __name__ == '__main__':
    # 示例用法
    excel_file = 'top_Routes.xlsx'  # 替换为你的Excel文件路径
    platform = 'traveloka'  # 平台名称，可以根据需要修改
    threshold_rmb = 10.00  # 阈值金额
    
    try:
        # 读取原始数据
        routes_data = read_excel_routes(excel_file)
        print("成功读取航线数据:")
        print(routes_data.head())  # 显示前几行数据
        print(f"\n总共读取了 {len(routes_data)} 条航线记录")
        
        # 处理航线数据
        processed_data, unique_data, duplicates = process_routes(routes_data)
        
        # 按航司分组（使用去重后的数据）
        airline_groups = group_by_airline(unique_data)
        
        print("\n=== 按航司分组的航线数据 ===")
        for airline, routes in airline_groups.items():
            print(f"\n航司: {airline}")
            print(f"{'始发地':<10} {'目的地':<10} {'原始航线':<20}")
            print("-" * 40)
            for route in routes:
                print(f"{route['origin']:<10} {route['destination']:<10} {route['original_route']:<20}")
        
        # 打印重复项
        if duplicates:
            print(f"\n=== 发现 {len(duplicates)} 个重复项 ===")
            print(f"{'航司':<10} {'始发地':<10} {'目的地':<10} {'原始航线':<20} {'首次出现行号':<15}")
            print("-" * 65)
            for dup in duplicates:
                print(f"{dup['airline']:<10} {dup['origin']:<10} {dup['destination']:<10} {dup['original_route']:<20} {dup['first_occurrence_row']:<15}")
        else:
            print("\n未发现重复项")
        
        print(f"\n总共处理了 {len(processed_data)} 条航线记录")
        print(f"去重后有 {len(unique_data)} 条唯一航线记录")
        print(f"发现 {len(duplicates)} 条重复记录")
        
        # 生成SQL文件（推荐方式，速度快）
        if unique_data:
            sql_file = f"insert_routes_{platform}_{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}.sql"
            count = generate_insert_sql(unique_data, platform, threshold_rmb, sql_file)
            print(f"\n✅ 完成！请执行生成的SQL文件: {sql_file}")
        else:
            print("\n没有数据需要处理")

            
    except Exception as e:
        print(f"程序执行出错: {e}")
        import traceback
        traceback.print_exc()