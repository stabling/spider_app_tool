import pymysql
import configparser
from datetime import datetime
from decimal import Decimal, InvalidOperation
from apps.utils.loggings import web_app_log as logger
from apps.common.constants import BASE_DIR

# 读取config.ini配置
config_path = f'{BASE_DIR}/config/config.ini'
config = configparser.ConfigParser()
config.read(config_path, encoding='utf-8')

mysql_conf = config['mysql']


def get_connection():
    return pymysql.connect(
        host=mysql_conf.get('host'),
        port=mysql_conf.getint('port'),
        user=mysql_conf.get('user'),
        password=mysql_conf.get('password'),
        database=mysql_conf.get('database'),
        charset=mysql_conf.get('charset', 'utf8mb4'),
        cursorclass=pymysql.cursors.DictCursor
    )


def simple_query(sql, args=None):
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(sql, args)
            result = cursor.fetchall()
        return result
    finally:
        conn.close()


def simple_update(sql, args=None):
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(sql, args)
            # 对于 UPDATE、INSERT、DELETE 等操作需要提交
            if sql.strip().upper().startswith(('UPDATE', 'INSERT', 'DELETE')):
                conn.commit()
            result = cursor.fetchall()
        return result
    finally:
        conn.close()


def _parse_datetime_value(value):
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value

    text = str(value).strip()
    if not text:
        return None

    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d %H:%M",
        "%Y/%m/%d",
    ):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def _parse_decimal_value(value):
    if value in (None, ""):
        return None
    if isinstance(value, Decimal):
        return value

    text = str(value).strip()
    if not text:
        return None

    cleaned_text = text.replace(",", "").replace("￥", "").replace("¥", "")
    try:
        return Decimal(cleaned_text)
    except (InvalidOperation, ValueError, TypeError):
        return None


def _truncate_text(value, max_length):
    if value in (None, ""):
        return None

    text = str(value).strip()
    if not text:
        return None
    return text[:max_length]


def insert_refund_order_to_database(appendix_flag,order_id, is_non_refund, route, pnr, order_status, ticket_status, remark_info,
                                    refund_fee_detail=None, refund_reason="", pay_time="", apply_time="",
                                    total_amount="", frozen_amount="", remark="", package_number="",
                                    yuetu_pnr=""):
    connection = None
    cursor = None
    try:
        connection = get_connection()
        cursor = connection.cursor()

        platform_order_no = _truncate_text(order_id, 64)
        if not platform_order_no:
            logger.warning("【数据库保存】退款订单缺少平台订单号，跳过保存")
            return False

        insert_sql = """
        INSERT INTO yuetu_refund_order (
            platform_order_no,cannot_refund,appendix_flag, itinerary, pnr, refund_reason,
            pay_time, apply_time, total_amount, freeze_amount, order_status,
            ticket_status, remark_info, passenger_type, settlement_price,
            refund_fee, missed_flight_fee, used_fare, used_tax, other_fee,
            issue_fee, service_fee, refund_total_amount, remark, package_number,
            yuetu_pnr, create_time, update_time
        ) VALUES (
            %s,%s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s,
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s, %s, %s, NOW(), NOW()
        )
        """

        update_sql = """
        UPDATE yuetu_refund_order
        SET cannot_refund = %s,
            appendix_flag = %s,
            itinerary = %s,
            pnr = %s,
            refund_reason = %s,
            pay_time = %s,
            apply_time = %s,
            total_amount = %s,
            freeze_amount = %s,
            order_status = %s,
            ticket_status = %s,
            remark_info = %s,
            passenger_type = %s,
            settlement_price = %s,
            refund_fee = %s,
            missed_flight_fee = %s,
            used_fare = %s,
            used_tax = %s,
            other_fee = %s,
            issue_fee = %s,
            service_fee = %s,
            refund_total_amount = %s,
            remark = %s,
            package_number = %s,
            yuetu_pnr = %s,
            update_time = NOW()
        WHERE platform_order_no = %s
        """

        insert_values = (
            platform_order_no,
            _truncate_text(is_non_refund, 64),
            appendix_flag,
            _truncate_text(route, 255),
            _truncate_text(pnr, 64),
            _truncate_text(refund_reason, 255),
            _parse_datetime_value(pay_time),
            _parse_datetime_value(apply_time),
            _parse_decimal_value(total_amount),
            _parse_decimal_value(frozen_amount),
            _truncate_text(order_status, 64),
            _truncate_text(ticket_status, 64),
            _truncate_text(remark_info, 500),
            _truncate_text(getattr(refund_fee_detail, "passenger_type", None), 32),
            _parse_decimal_value(getattr(refund_fee_detail, "settlement_price", None)),
            _parse_decimal_value(getattr(refund_fee_detail, "refund_fee", None)),
            _parse_decimal_value(getattr(refund_fee_detail, "no_show_fee", None)),
            _parse_decimal_value(getattr(refund_fee_detail, "used_ticket_face", None)),
            _parse_decimal_value(getattr(refund_fee_detail, "used_tax", None)),
            _parse_decimal_value(getattr(refund_fee_detail, "other_fee", None)),
            _parse_decimal_value(getattr(refund_fee_detail, "invoice_fee", None)),
            _parse_decimal_value(getattr(refund_fee_detail, "service_fee", None)),
            _parse_decimal_value(getattr(refund_fee_detail, "refund_total_amount", None)),
            _truncate_text(remark, 500),
            _truncate_text(package_number, 64),
            _truncate_text(yuetu_pnr, 64)
        )

        update_values = insert_values[1:] + (platform_order_no,)

        cursor.execute("SELECT id FROM yuetu_refund_order WHERE platform_order_no = %s LIMIT 1", (platform_order_no,))
        existing_row = cursor.fetchone()

        if existing_row:
            cursor.execute(update_sql, update_values)
            logger.info(f"【数据库更新】退款订单 {order_id} 更新成功，影响{cursor.rowcount}行")
        else:
            cursor.execute(insert_sql, insert_values)
            logger.info(f"【数据库插入】退款订单 {order_id} 插入成功")

        connection.commit()
        return True
    except Exception as e:
        if connection:
            connection.rollback()
        logger.error(f"【数据库保存】退款订单 {order_id} 保存失败: {e}")
        logger.exception("详细堆栈信息：")
        return False
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def insert_manual_task_to_database(excel_row):
    """
    将数据插入到MySQL数据库

    Args:
        excel_row: 包含订单数据的字典

    Returns:
        bool: 插入成功返回True，失败返回False
    """
    ##处理状态 0表示待处理，1表示处理完成
    handler_status = 0

    connection = None
    cursor = None
    try:
        connection = get_connection()
        cursor = connection.cursor()

        # 构建SQL插入语句
        sql = """
        INSERT INTO yuetu_manual_task_orders ( exchange_date, created_at, order_type, internal_pnr,
            expected_profit, airline, first_flight_date, platform, remark,
            downgrade_type, check_status, checker, ticket_provider,
            gds_response, query_time, task_id,handler_status,handler
        ) VALUES (
            %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
        )
        """

        handler = ""

        check_status = excel_row.get('核实')
        if check_status == '校验通过':
            handler_status = 1
            handler = "系统"

        # 准备数据
        values = (
            excel_row.get('换开日期'),
            excel_row.get('创建时间'),
            excel_row.get('类型'),
            excel_row.get('内部单号'),
            excel_row.get('预计利润'),
            excel_row.get('航司'),
            excel_row.get('首段乘机日'),
            excel_row.get('平台'),
            excel_row.get('备注'),
            excel_row.get('降仓类型'),
            excel_row.get('核实'),
            excel_row.get('检查人'),
            excel_row.get('出票供应商'),
            excel_row.get('GDS查询返回'),
            excel_row.get('查询时间'),
            excel_row.get('任务id'),
            handler_status,
            handler
        )

        # 执行插入
        cursor.execute(sql, values)
        connection.commit()
        logger.info(f"【数据库插入】任务id:{excel_row.get('任务id')} 插入成功")
        return handler_status

    except Exception as e:
        if connection:
            connection.rollback()
        logger.error(f"【数据库插入】插入失败: {e}")
        return handler_status
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def insert_auto_price_route_to_database(platform, airline_code, departure, destination, route_name, threshold_rmb=10.00):
    """
    将自动调价航线数据插入到MySQL数据库（先查询是否存在，存在则跳过）

    Args:
        platform: 平台名称，如 'traveloka'
        airline_code: 航司代码，如 'VJ'
        departure: 始发地，如 'CGK'
        destination: 目的地，如 'SGN'
        route_name: 航线名称，如 'CGK-SGN'
        threshold_rmb: 阈值金额，默认 10.00

    Returns:
        dict: 包含操作结果的字典
              {'success': True/False, 'action': 'inserted'/'skipped'/'error', 'message': 说明信息}
    """
    connection = None
    cursor = None
    try:
        connection = get_connection()
        cursor = connection.cursor()

        # 先查询数据是否存在
        check_sql = """
        SELECT id FROM yuetu_auto_price_pending_route 
        WHERE platform = %s AND airline_code = %s AND departure = %s AND destination = %s 
        LIMIT 1
        """
        cursor.execute(check_sql, (platform, airline_code, departure, destination))
        existing_row = cursor.fetchone()

        if existing_row:
            logger.info(f"【数据库查询】航线 {route_name} ({platform}-{airline_code}) 已存在，跳过插入")
            return {
                'success': True,
                'action': 'skipped',
                'message': f'航线 {route_name} 已存在'
            }

        # 构建SQL插入语句
        insert_sql = """
        INSERT INTO yuetu_auto_price_pending_route (
            platform, airline_code, departure, destination, route_name, 
            threshold_rmb, status, create_by, create_time, update_by, update_time, remark
        ) VALUES (
            %s, %s, %s, %s, %s, %s, %s, %s, NOW(), %s, NOW(), NULL
        )
        """

        # 准备数据
        values = (
            platform,
            airline_code,
            departure,
            destination,
            route_name,
            threshold_rmb,
            'PENDING',  # status
            '',  # create_by
            ''   # update_by
        )

        # 执行插入
        cursor.execute(insert_sql, values)
        connection.commit()
        logger.info(f"【数据库插入】航线 {route_name} ({platform}-{airline_code}) 插入成功")
        return {
            'success': True,
            'action': 'inserted',
            'message': f'航线 {route_name} 插入成功'
        }

    except Exception as e:
        if connection:
            connection.rollback()
        logger.error(f"【数据库插入】航线 {route_name} 插入失败: {e}")
        logger.exception("详细堆栈信息：")
        return {
            'success': False,
            'action': 'error',
            'message': f'插入失败: {str(e)}'
        }
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()




def get_handler_status_by_task_id(task_id):
    """
    根据task_id查询订单的处理状态handler_status和核实状态check_status
    
    Args:
        task_id: 任务ID
    
    Returns:
        dict: 包含handler_status和check_status的字典，如果未找到记录则返回None
              例如: {'handler_status': '0', 'check_status': '校验通过'}
    """
    connection = None
    cursor = None
    try:
        connection = get_connection()
        cursor = connection.cursor()

        # 构建SQL查询语句
        sql = "SELECT handler_status, check_status,task_id FROM yuetu_manual_task_orders WHERE task_id = %s LIMIT 1"
        
        # 执行查询
        cursor.execute(sql, (task_id,))
        result = cursor.fetchone()
        
        if result:
            return {
                'handler_status': result.get('handler_status'),
                'check_status': result.get('check_status'),
                'task_id': result.get('task_id')
            }
        else:
            logger.warning(f"【数据库查询】任务id:{task_id} 未找到匹配的记录")
            return None

    except Exception as e:
        logger.error(f"【数据库查询】任务id:{task_id} 查询失败: {e}")
        logger.exception("详细堆栈信息：")
        return None
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()


def update_manual_task_by_task_id(task_id, excel_row):
    """
    根据task_id更新手动任务订单数据
    
    Args:
        task_id: 任务ID
        excel_row: 包含更新数据的字典
    
    Returns:
        bool: 更新成功返回True，失败返回False
    """

    handler_status = 0

    connection = None
    cursor = None
    try:
        connection = get_connection()
        cursor = connection.cursor()

        # 构建SQL更新语句 - 只更新指定的字段
        sql = """
        UPDATE yuetu_manual_task_orders 
        SET order_type = %s,
            expected_profit = %s,
            airline = %s,
            remark = %s,
            check_status = %s,
            ticket_provider = %s,
            gds_response = %s,
            query_time = %s
        WHERE task_id = %s
        """

        # 处理核实状态对应的handler_status
        check_status = excel_row.get('核实')

        # 准备数据（与SQL中的占位符顺序一致）
        values = (
            excel_row.get('类型'),
            excel_row.get('预计利润'),
            excel_row.get('航司'),
            excel_row.get('备注'),
            check_status,
            excel_row.get('出票供应商'),
            excel_row.get('GDS查询返回'),
            excel_row.get('查询时间'),
            task_id
        )

        if check_status == '校验通过':
            handler_status = 1
            sql = """
               UPDATE yuetu_manual_task_orders 
               SET order_type = %s,
                   expected_profit = %s,
                   airline = %s,
                   remark = %s,
                   check_status = %s,
                   ticket_provider = %s,
                   gds_response = %s,
                   query_time = %s,
                   handler_status = %s,
                   handler = %s
               WHERE task_id = %s
               """

            # 准备数据（与SQL中的占位符顺序一致）
            values = (
                excel_row.get('类型'),
                excel_row.get('预计利润'),
                excel_row.get('航司'),
                excel_row.get('备注'),
                check_status,
                excel_row.get('出票供应商'),
                excel_row.get('GDS查询返回'),
                excel_row.get('查询时间'),
                handler_status,
                "系统",
                task_id,
            )


        # 执行更新
        cursor.execute(sql, values)
        connection.commit()

        # 获取影响的行数
        affected_rows = cursor.rowcount

        if affected_rows > 0:
            logger.info(f"【数据库更新】任务id:{task_id} 更新成功，影响{affected_rows}行")
            return handler_status
        else:
            logger.warning(f"【数据库更新】任务id:{task_id} 未找到匹配的记录")
            insert_manual_task_to_database(excel_row)
            return handler_status

    except Exception as e:
        if connection:
            connection.rollback()
        logger.error(f"【数据库更新】任务id:{task_id} 更新失败: {e}")
        logger.exception("详细堆栈信息：")
        return handler_status
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()
