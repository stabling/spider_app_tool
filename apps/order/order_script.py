import asyncio
import os
import shutil
from datetime import datetime, timedelta  # 同时导入

import openpyxl
import pandas as pd

from apps.common.constants import BASE_DIR
from apps.common.functions import update_json_file_with_lock
from apps.platform.third.allblue_script import allblue_login, allblue_query_order_passenger_info, \
    allblue_query_landing_counter, text_to_image, travelport_get_name_and_segment, allblue_query_night_king_pnr
from apps.platform.third.seabay_script import get_carriers_info
from apps.utils.locks import order_prefix_air_code_lock
from apps.utils.loggings import web_app_log as logger

batch_threads = 10
##订单前缀对应的航司编码，默认
order_prefix_air_code_path = f'{BASE_DIR}/resource/order/order_prefix_air_code.json'


async def process_excel_file(domain_name, current_date, file_path, order_prefix_map, pack_dir):
    try:
        semaphore = asyncio.Semaphore(batch_threads)  # 限制最大并发数为5

        # 读取Excel文件
        df = pd.read_excel(file_path)
        # 检查必要的列是否存在
        required_columns = ['订单号', '乘机人姓名', '押款金额']
        for col in required_columns:
            if col not in df.columns:
                raise ValueError(f"Excel文件中缺少'{col}'列")

        # 创建结果DataFrame
        result_df = pd.DataFrame(
            columns=df.columns.tolist() + ['是否触发差异告警', '是否押全款', '支付价金额', '支付金额*5%',
                                           '支付金额*5%-押金',
                                           '平台回帖票号时间',
                                           '最晚乘机日', '触发原因', '订单航司集合', '开票航司code', "开票航司中文名"])

        total_rows = len(df)  # 先获取总行数

        ##需要处理的押款金额大于50条的数据总数
        count = 0
        # 遍历每一行
        # for index, row in df.iterrows():
        #     deposit_amount_tmp = float(row['押款金额'])
        #     ##押款金额大于50
        #     if deposit_amount_tmp > 50:
        #         count = count + 1

        logger.info(f"总共有：{total_rows}条记录需要进行处理!!!!")
        is_allblue_login = allblue_login()
        if not is_allblue_login:
            logger.error("【allblue登录失败】,本次风险单查询失败！！！！")
            return

        # 筛选出需要处理的数据
        # filtered_df = df[df['押款金额'].astype(float) > 50].copy()
        filtered_df = df.copy()
        # 将数据分成多个批次
        batch_size = len(filtered_df) // batch_threads + (1 if len(filtered_df) % batch_threads else 0)
        batches = [filtered_df[i:i + batch_size] for i in range(0, len(filtered_df), batch_size)]

        async def process_batch(batch_df):
            async with semaphore:
                tasks = []
                for _, row in batch_df.iterrows():
                    task = asyncio.create_task(call_third_party_api(row['订单号'], passenger_name=row['乘机人姓名']))
                    tasks.append((row, task))

                # 等待所有任务完成
                for row, task in tasks:
                    try:
                        result_data = await task
                        # 将结果添加到结果DataFrame
                        result_row = row.to_dict()
                        order_number = row['订单号']
                        passenger_name = row['乘机人姓名']

                        if result_row is None:
                            logger.error(f"订单号: {order_number},乘机人: {passenger_name}，查询失败！！！！")
                            continue

                        payment_amount = int(result_data['payment_amount'])
                        reply_ticket_number_time = int(result_data['reply_ticket_number_time'])
                        latest_flight_date_str = result_data['latest_flight_date']
                        carriers_str = result_data["carriers"]
                        ##订单前缀集合
                        prefix_tkt_no_list = result_data["prefix_tkt_no_list"]
                        ##主单/子单号
                        package_number = result_data['package_number']

                        ##开票航司集合
                        issuing_air_set = set()
                        ##开票航司中文
                        cn_name_set = set()
                        ## 循环订单前缀去查询一样
                        for prefix_tkt_no in prefix_tkt_no_list:
                            air_code_json = order_prefix_map.get(prefix_tkt_no)
                            ##如果通过前缀匹配到了航司，则直接
                            if air_code_json is not None:
                                air_code = air_code_json.get("air_code", "")
                                cn_name = air_code_json.get("cn_name", "")
                                issuing_air_set.add(air_code)
                                cn_name_set.add(cn_name)
                            else:
                                ##没有找到对应的航司编码，则去在线查询，写入到order_prefix_air_code.json文件
                                if prefix_tkt_no is None and prefix_tkt_no != "":
                                    logger.errot(f"订单号：{order_number},乘机人：{passenger_name},订单前缀为空")
                                    continue
                                else:
                                    carriers_info = get_carriers_info(prefix_tkt_no)
                                    if carriers_info is not None:
                                        logger.info(
                                            f"航司前缀：{prefix_tkt_no},在线查询成功:{carriers_info}，写入json文件中！！！！！！！")
                                        update_json_file_with_lock(order_prefix_air_code_path,
                                                                   order_prefix_air_code_lock,
                                                                   content_dict=carriers_info)
                                        order_prefix_map[prefix_tkt_no] = carriers_info

                        reply_ticket_time = datetime.fromtimestamp(reply_ticket_number_time)
                        deposit_amount = int(row['押款金额'])
                        reason = ""
                        payment_amount_5 = payment_amount * 0.05
                        difference_amount = payment_amount_5 - deposit_amount
                        ##差异金额在10元以上，则认为需要触发告警
                        is_alarm = False
                        is_pay_in_full = False
                        if payment_amount == deposit_amount:
                            is_pay_in_full = True
                        latest_flight_date = datetime.strptime(latest_flight_date_str, "%Y-%m-%d %H:%M")
                        if abs(difference_amount) > 10:
                            is_alarm = True
                            reason = "差异金额在10元以上，触发告警"
                            ##但是如果差异在10元以上，但是回帖票号时间与当前时间比在24小时以内的则不触发
                            if abs(reply_ticket_time - datetime.now()) < timedelta(hours=24):
                                is_alarm = False
                                reason = "差异金额在10元以上,但回帖时间在24小时内，不触发告警"

                        ##当前日期 -2天 > 最晚乘机日期
                        if datetime.now() - timedelta(days=2) > latest_flight_date:
                            reason = "订单最晚乘机日+2天大于当前日期，触发告警"
                            is_alarm = True

                        result_row.update({
                            '是否触发差异告警': is_alarm,
                            '是否押全款': is_pay_in_full,
                            '支付价金额': payment_amount,
                            '支付金额*5%': payment_amount_5,
                            '支付金额*5%-押金': difference_amount,
                            '平台回帖票号时间': reply_ticket_time,
                            '最晚乘机日': latest_flight_date,
                            '触发原因': reason,
                            '订单航司集合': carriers_str,
                            '开票航司code': str(issuing_air_set),
                            '开票航司中文名': str(cn_name_set)
                        })
                        result_df.loc[len(result_df)] = result_row

                    except Exception as e:
                        logger.error(f"处理订单 {row['订单号']} 时出错: {str(e)}")

        # 并发处理所有批次
        batch_tasks = [process_batch(batch) for batch in batches]
        await asyncio.gather(*batch_tasks)
        ##输出目录
        output_dir = os.path.dirname(file_path)
        output_file = f"{output_dir}/{domain_name}_{current_date}_比对结果.xlsx"
        # 保存结果到新的Excel文件
        result_df.to_excel(output_file, index=False)
        logger.info(f"与allblue比对处理完成，结果已保存到: {output_file}")

        images_dir = f"{pack_dir}\\images\\{domain_name}"

        ## 打开文件处理数据，在最后一列新增pnr图片地址
        add_img_url_to_excel(output_file, images_dir)
        ##将文件拷贝至pack_dir目录下
        shutil.copy2(output_file, pack_dir)
        logger.info(f"拷贝文件：{output_file},至：{pack_dir}目录成功！！！")
        return output_file

    except Exception as e:
        logger.exception(f"处理文件时出错: {str(e)}")


def add_img_url_to_excel(file_path, images_dir):
    # 加载工作簿
    wb = openpyxl.load_workbook(file_path)
    ws = wb.active

    # 确定列索引（假设列名在第一行）
    headers = [cell.value for cell in ws[1]]
    try:
        solution_col = headers.index("处理方案") + 1  # openpyxl从1开始计数
        alert_col = headers.index("是否触发差异告警") + 1
        passenger_name_col = headers.index("乘机人姓名") + 1
        order_number_col = headers.index("订单号") + 1
    except ValueError as e:
        print(f"列名未找到: {e}")
        return

    # 最后一列的列号
    last_col = ws.max_column

    # 添加新列标题（如果还没有）
    if last_col == len(headers):  # 还没有添加过列
        ws.cell(row=1, column=last_col + 1, value="PNR图片地址")

    # 创建新的工作簿用于存储带图片的Excel
    new_wb = openpyxl.Workbook()
    new_ws = new_wb.active

    # 获取当前日期并格式化
    current_date = datetime.now().strftime('%Y-%m-%d')
    new_excel_path = os.path.join(images_dir, f'{current_date}.xlsx')

    # 设置凭证列宽度为60
    new_ws.column_dimensions['J'].width = 60

    # 创建加粗字体样式
    bold_font = openpyxl.styles.Font(bold=True)

    # 复制前9列的表头并加粗
    for col in range(1, 10):
        cell = new_ws.cell(row=1, column=col, value=ws.cell(row=1, column=col).value)
        cell.font = bold_font

    # 添加凭证列并加粗
    cell = new_ws.cell(row=1, column=10, value="凭证")
    cell.font = bold_font

    new_row = 2  # 新Excel的数据从第2行开始

    pnr_img_value = ""

    # 从第二行开始处理数据
    for row in range(2, ws.max_row + 1):
        try:
            solution = ws.cell(row=row, column=solution_col).value
            alert = ws.cell(row=row, column=alert_col).value
            order_number = ""
            # 检查条件
            if solution == "需提交解押申请" and alert == True:
                order_number = ws.cell(row=row, column=order_number_col).value
                passenger_name = ws.cell(row=row, column=passenger_name_col).value
                logger.info(
                    f"订单号：{order_number},乘机人：{passenger_name}需提交解押申请！！！查询allblue数据。获取解押pnr的图片信息！！！")
                order_json = allblue_query_order_passenger_info(order_number, passenger_name=passenger_name)
                package_number = order_json.get("package_number", "")
                pnr = order_json.get("pnr", "")
                provider_name = order_json.get("provider_name", "")

                counter_json = allblue_query_landing_counter(package_number)
                flight_order_number = counter_json.get("data", {}).get("flightOrder", 0)
                ##改期子单数量
                change_number = counter_json.get("data", {}).get("change", 0)
                ##航变子单数量
                flight_change_number = counter_json.get("data", {}).get("flightChange", 0)
                ##退票子单数量
                refund_number = counter_json.get("data", {}).get("refundRetention", 0)
                logger.info(
                    f"pnr:{pnr},package_number:{package_number},订单编号：{order_number}，机票子单数量：{flight_order_number}，改期子单数量：{change_number}，退票子单数量：{refund_number}，航变子单数量：{flight_change_number}")
                ##查询pnr信息需要pnrCode 还有provider字段。供应侧订单信息并且是已出票的里面有
                if flight_order_number == 0:
                    logger.error("查询异常，机票子单数量为0，请检查！！！")
                    ws.cell(row=row, column=last_col + 1, value="查询异常，机票子单数量为0")
                    continue

                if change_number > 0 or refund_number > 0 or flight_change_number > 0:
                    ws.cell(row=row, column=last_col + 1, value="改期子单或者退票子单或者航变子单的数量不为0")
                    logger.error(
                        f"pnr:{pnr},package_number:{package_number},订单编号：{order_number}，改期退票航变子单存在,不去提交解押！！！！")
                    continue

                pnr_json = allblue_query_night_king_pnr(pnr, provider_name)
                rt_pnr = pnr_json.get("data", {}).get("content", "")
                if rt_pnr == "":
                    logger.error(
                        f"pnr:{pnr},package_number:{package_number},订单编号：{order_number}，provider_name：{provider_name} 查询pnr信息为空，请检查！！！")
                    ws.cell(row=row, column=last_col + 1, value="查询异常，pnr返回信息为空")
                    continue

                type, rt_pnr_replice, name, segments = travelport_get_name_and_segment(rt_pnr)
                if (rt_pnr_replice == ""):
                    logger.error(f"type:{type},pnr:{pnr},package_number:{package_number},解析pnr信息为空，请检查！！！")
                    ws.cell(row=row, column=last_col + 1, value="解析pnr信息异常")
                    continue

                logger.info(f"旅客姓名:{name},航班信息：{segments}")

                is_create_file = True
                if len(segments) == 0:
                    logger.error(f"type:{type},pnr:{pnr},package_number:{package_number},pnr解析后返回的航线为空")
                    ws.cell(row=row, column=last_col + 1, value="pnr解析后返回的航线为空")
                    continue

                for segment in segments:
                    if type == "1G":
                        flight_status = segment.split(" ")[6]
                    elif type == "1S":
                        flight_status = segment.split(" ")[7]
                    elif type == "1A":
                        flight_status = segment.split(" ")[6]

                    if flight_status.find("HK") == -1:
                        is_create_file = False
                        logger.info(f"航段信息：{segment}, 航班状态：{flight_status}不是HK则不正确，不去创建图片！！")
                        break

                if not is_create_file:
                    ws.cell(row=row, column=last_col + 1, value="pnr解析后返回的航班状态不包含HK")
                    continue

                file_name = order_number + "-" + passenger_name.replace("/", "_") + ".png"
                out_file_name = f"{images_dir}\\{file_name}"
                logger.info(f"航班信息正常，并且无改期，退票，航班子单。可以生成图片：{out_file_name}")

                # 复制前9列数据到新Excel
                for col in range(1, 10):
                    new_ws.cell(row=new_row, column=col, value=ws.cell(row=row, column=col).value)

                ##生成图片
                text_to_image(rt_pnr_replice, output_path=out_file_name)

                # 添加图片到新Excel
                img = openpyxl.drawing.image.Image(out_file_name)
                img.width = 400  # 设置图片宽度
                img.height = 300  # 设置图片高度
                new_ws.add_image(img, f'J{new_row}')

                # 调整行高以适应图片
                new_ws.row_dimensions[new_row].height = 225

                new_row += 1
                ws.cell(row=row, column=last_col + 1, value=file_name)
        except Exception as e:
            logger.error(f"处理订单:{order_number}异常：{e}")
            ws.cell(row=row, column=last_col + 1, value="处理订单异常")

    # 保存原始工作簿
    wb.save(file_path)

    # 保存新的带图片的Excel到images_dir目录
    new_wb.save(new_excel_path)
    print(f"处理完成，原始结果已保存到 {file_path}")
    print(f"带图片的Excel已保存到 {new_excel_path}")


async def call_third_party_api(order_no, passenger_count=None, passenger_name=None, file_name=None):
    """
    调用第三方接口获取支付信息并处理数据
    Args:
        order_no: 订单号
        passenger_name: 乘机人姓名
    Returns:
        dict: 处理后的结果数据
    """
    try:
        return allblue_query_order_passenger_info(order_no, passenger_count=passenger_count, passenger_name=passenger_name, file_name=file_name)
    except Exception as e:
        logger.error(f"调用第三方接口失败 - 订单号: {order_no}, 乘机人: {passenger_name}, 错误: {str(e)}")
        raise
