import time

import pandas as pd
from loguru import logger
import os
import json
from apps.common.constants import BASE_DIR
from apps.platform.third.allblue_script import allblue_query_order_by_yuetu_pnr, allblue_login, \
    get_allblue_token_from_redis
from apps.utils.locks import order_prefix_air_code_lock
from apps.utils.loggings import web_app_log as app_logger

# 航司代码映射文件路径
order_prefix_air_code_path = f'{BASE_DIR}/resource/order/order_prefix_air_code.json'


def load_airline_mapping():
    """
    加载航司代码映射关系
    
    Returns:
        dict: 订单前缀到航司信息的映射字典
    """
    try:
        if not os.path.exists(order_prefix_air_code_path):
            app_logger.error(f"【航司映射】配置文件不存在: {order_prefix_air_code_path}")
            return {}

        with open(order_prefix_air_code_path, 'r', encoding='utf-8') as f:
            data_list = json.load(f)

        # 转换为字典格式，key为order_prefix
        mapping = {item['order_prefix']: item for item in data_list}
        app_logger.info(f"【航司映射】成功加载 {len(mapping)} 条航司映射关系")
        return mapping

    except Exception as e:
        app_logger.error(f"【航司映射】加载失败: {str(e)}")
        return {}


def extract_order_prefix(order_number):
    """
    从订单号中提取订单前缀（票号前3位）
    
    Args:
        order_number: 订单号/票号
    
    Returns:
        str: 订单前缀，如果提取失败返回None
    """
    try:
        if not order_number or not isinstance(order_number, str):
            return None

        # 去除空格和特殊字符
        order_number = order_number.strip()

        # 提取前3位作为订单前缀
        if len(order_number) >= 3:
            prefix = order_number[:3]
            # 验证是否为数字
            if prefix.isdigit():
                return prefix

        return None

    except Exception as e:
        app_logger.warning(f"【订单前缀提取】失败，订单号: {order_number}, 错误: {str(e)}")
        return None


def get_airline_info(order_number, airline_mapping):
    """
    根据订单号获取航司信息
    
    Args:
        order_number: 订单号/票号
        airline_mapping: 航司映射字典
    
    Returns:
        dict: 包含air_code和cn_name的字典，如果未找到返回None
    """
    try:
        prefix = extract_order_prefix(order_number)
        if prefix is None:
            return None

        airline_info = airline_mapping.get(prefix)
        if airline_info:
            return {
                'air_code': airline_info.get('air_code', ''),
                'cn_name': airline_info.get('cn_name', '')
            }

        return None

    except Exception as e:
        app_logger.warning(f"【航司信息查询】失败，订单号: {order_number}, 错误: {str(e)}")
        return None


def read_excel_file(file_path, sheet_name=None):
    """
    读取Excel文件并返回DataFrame
    
    Args:
        file_path: Excel文件路径
        sheet_name: 工作表名称或索引，默认为None（读取第一个工作表）
    
    Returns:
        DataFrame: 读取的数据
        None: 读取失败时返回None
    """
    try:
        # 检查文件是否存在
        if not os.path.exists(file_path):
            logger.error(f"【Excel读取】文件不存在: {file_path}")
            return None

        logger.info(f"【Excel读取】开始读取文件: {file_path}")

        # 首先尝试默认引擎
        try:
            if sheet_name:
                df = pd.read_excel(file_path, sheet_name=sheet_name)
            else:
                df = pd.read_excel(file_path)
        except Exception as e:
            logger.warning(f"【Excel读取】使用默认引擎失败: {str(e)}，尝试使用openpyxl引擎")
            try:
                # 尝试使用openpyxl引擎（适用于.xlsx文件）
                if sheet_name:
                    df = pd.read_excel(file_path, sheet_name=sheet_name, engine='openpyxl')
                else:
                    df = pd.read_excel(file_path, engine='openpyxl')
            except Exception as e:
                logger.warning(f"【Excel读取】使用openpyxl引擎失败: {str(e)}，尝试使用xlrd引擎")
                try:
                    # 尝试使用xlrd引擎（适用于.xls文件）
                    if sheet_name:
                        df = pd.read_excel(file_path, sheet_name=sheet_name, engine='xlrd')
                    else:
                        df = pd.read_excel(file_path, engine='xlrd')
                except Exception as e:
                    logger.error(f"【Excel读取】所有引擎都失败: {str(e)}")
                    return None

        logger.info(f"【Excel读取成功】共 {len(df)} 行数据，{len(df.columns)} 列")
        logger.info(f"【Excel表头】{df.columns.tolist()}")

        return df

    except Exception as e:
        logger.error(f"【Excel读取异常】错误: {str(e)}")
        return None


def get_excel_sheet_names(file_path):
    """
    获取Excel文件中所有工作表的名称
    
    Args:
        file_path: Excel文件路径
    
    Returns:
        list: 工作表名称列表
        None: 读取失败时返回None
    """
    try:
        if not os.path.exists(file_path):
            logger.error(f"【获取Sheet名称】文件不存在: {file_path}")
            return None

        # 尝试不同的引擎获取sheet名称
        try:
            excel_file = pd.ExcelFile(file_path)
            sheet_names = excel_file.sheet_names
            logger.info(f"【获取Sheet名称成功】工作表列表: {sheet_names}")
            return sheet_names
        except Exception as e:
            logger.error(f"【获取Sheet名称失败】错误: {str(e)}")
            return None

    except Exception as e:
        logger.error(f"【获取Sheet名称异常】错误: {str(e)}")
        return None


def read_excel_with_columns(file_path, columns=None, sheet_name=None):
    """
    读取Excel文件的指定列
    
    Args:
        file_path: Excel文件路径
        columns: 需要读取的列名列表或列索引列表，默认为None（读取所有列）
        sheet_name: 工作表名称或索引，默认为None（读取第一个工作表）
    
    Returns:
        DataFrame: 读取的数据
        None: 读取失败时返回None
    """
    try:
        df = read_excel_file(file_path, sheet_name)
        if df is None:
            return None

        if columns:
            # 检查列是否存在
            existing_columns = [col for col in columns if col in df.columns]
            missing_columns = [col for col in columns if col not in df.columns]

            if missing_columns:
                logger.warning(f"【Excel读取】以下列不存在: {missing_columns}")

            if existing_columns:
                df = df[existing_columns]
                logger.info(f"【Excel读取】已筛选指定列: {existing_columns}")
            else:
                logger.error(f"【Excel读取】指定的列都不存在")
                return None

        return df

    except Exception as e:
        logger.error(f"【Excel读取异常】错误: {str(e)}")
        return None


def read_excel_and_add_airline(token, file_path, order_column='内部订单号', sheet_name=None, output_file=None):
    """
    读取Excel文件，根据内部订单号添加航司列
    
    Args:
        file_path: Excel文件路径
        order_column: 内部订单号列名，默认为'内部订单号'
        sheet_name: 工作表名称或索引，默认为None（读取第一个工作表）
        output_file: 输出文件路径，默认为None（在原文件名后添加_含航司）
    
    Returns:
        str: 输出文件路径，失败返回None
    """
    try:
        # 读取Excel文件
        df = read_excel_file(file_path, sheet_name)
        if df is None:
            return None

        # 检查订单号列是否存在
        if order_column not in df.columns:
            app_logger.error(f"【Excel处理】未找到列: {order_column}，可用列: {df.columns.tolist()}")
            return None

        total_rows = len(df)
        app_logger.info(f"【Excel处理】开始处理 {total_rows} 行数据，订单号列: {order_column}")

        # 添加航司代码和航司名称列
        air_codes = []
        cn_names = []

        for idx, row in df.iterrows():
            current_row = idx + 1  # pandas索引从0开始，显示时从1开始
            order_number = str(row[order_column]) if pd.notna(row[order_column]) else ''
            
            # 每处理10条或最后一条时打印进度
            if current_row % 10 == 0 or current_row == total_rows:
                app_logger.info(f"【Excel处理】进度: {current_row}/{total_rows} ({current_row*100//total_rows}%)")

            marketingCarrier = ""
            ret_data = allblue_query_order_by_yuetu_pnr(token, order_number)
            try:
                marketingCarrier = ret_data.get("data", {}).get("viewInfo", [])[0].get("flightOrders", [])[0].get("tripInfo", {}).get(
                        "itineraries", [])[0].get("segments", [])[0].get("marketingCarrier", "")
            except Exception as e:
                app_logger.error(f"【Excel处理】查询订单失败，第{current_row}行，订单号: {order_number}, 错误: {str(e)}")

            air_codes.append(marketingCarrier)
            # time.sleep(0.5)

        # 将航司信息添加到DataFrame
        df['航司代码'] = air_codes

        app_logger.info(f"【Excel处理】已添加航司列，统计: {df['航司代码'].value_counts().to_dict()}")

        # 确定输出文件路径
        if output_file is None:
            base_name = os.path.splitext(file_path)[0]
            ext = os.path.splitext(file_path)[1]
            output_file = f"{base_name}_含航司{ext}"

        # 保存到新文件
        try:
            df.to_excel(output_file, index=False, engine='openpyxl')
            app_logger.info(f"【Excel处理】文件保存成功: {output_file}")
            app_logger.info(f"【Excel处理】共处理 {len(df)} 行数据")
            return output_file
        except Exception as e:
            app_logger.error(f"【Excel处理】文件保存失败: {str(e)}")
            return None

    except Exception as e:
        app_logger.error(f"【Excel处理】异常: {str(e)}")
        return None


if __name__ == '__main__':
    # 测试代码
    test_file = '质检数据.xlsx'

    # 示例1: 读取整个Excel文件
    logger.info("=" * 50)
    logger.info("示例1: 读取整个Excel文件")
    df = read_excel_file(test_file)
    if df is not None:
        print(df.head())
        print(f"\n数据形状: {df.shape}")

    token = get_allblue_token_from_redis()
    if not token:
        logger.info("【Redis 中未找到 allblue token】,尝试登录...")
        is_allblue_login = allblue_login()
        if not is_allblue_login:
            logger.error("【allblue 登录失败】,本次查询当天的废旧出新订单失败！！！！")
        token = get_allblue_token_from_redis()
    if not token:
        logger.error("【Redis 中未找到 allblue token】,登录失败！！！！")

    # # 示例2: 读取Excel并添加航司列
    logger.info("=" * 50)
    logger.info("示例2: 读取Excel并添加航司列")
    output = read_excel_and_add_airline(token, test_file, order_column='内部订单号')

    if output:
        logger.info(f"处理完成，输出文件: {output}")
        # 读取结果查看
        result_df = read_excel_file(output)
        if result_df is not None:
            print(result_df.head())
            print(f"\n航司统计:")
            print(result_df['航司代码'].value_counts())
