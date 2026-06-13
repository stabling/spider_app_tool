import os
import time
import tkinter as tk
import threading
import requests
import pandas as pd
from loguru import logger
from openpyxl import load_workbook
from openpyxl.styles import Font, Alignment, PatternFill
from concurrent.futures import ThreadPoolExecutor, as_completed
from tkinter import filedialog
from tkinter import messagebox
from collections import defaultdict



search_cabin_class = ["E", "P", "B", "F"]
# search_cabin_class = ["E-Economy", "P-PremiumEconomy", "B-Businessclass", "F-Firstclass"]
xlsx_fields = [
    "origin_destination",
    "origin",
    "origin_type",
    "destination",
    "destination_type",
    "adults",
    "lead_days",
    "travelling_date",
    "trip_type",
    "marketing_carrier_code",
    "marketing_flight_number",
    "operating_carrier_code",
    "operating_flight_number",
    "number_of_segments",
    "origin_airport",
    "destination_airport",
    "depart_datetime",
    "arriving_datetime",
    "booking_class",
    "cabin_class",
    "local_base",
    "local_taxes",
    "local_fees",
    "local_total_base_taxes_and_fees",
    "usd_base",
    "usd_taxes",
    "usd_fees",
    "usd_total_base_taxes_and_fees",
    "usd_ticketing_fee",
    "usd_rebates",
    "usd_commissions",
    "local_ticketing_fee",
    "local_rebates",
    "local_commissions",
    "usd_gds_incentives",
    "currency",
    "fare_basis_code",
    "pos",
    "datadate",
    "response_time",
    "fare_type"
]
field_map = {
    "originDestination": "origin_destination",
    "origin": "origin",
    "originType": "origin_type",
    "destination": "destination",
    "destinationType": "destination_type",
    "adults": "adults",
    "leadDays": "lead_days",
    "travellingDate": "travelling_date",
    "tripType": "trip_type",
    "marketingCarrierCode": "marketing_carrier_code",
    "marketingFlightNumber": "marketing_flight_number",
    "operatingCarrierCode": "operating_carrier_code",
    "operatingFlightNumber": "operating_flight_number",
    "numberOfSegments": "number_of_segments",
    "originAirport": "origin_airport",
    "destinationAirport": "destination_airport",
    "departDatetime": "depart_datetime",
    "arrivingDatetime": "arriving_datetime",
    "bookingClass": "booking_class",
    "cabinClass": "cabin_class",
    "localBase": "local_base",
    "localTaxes": "local_taxes",
    "localFees": "local_fees",
    "localTotalBaseTaxesAndFees": "local_total_base_taxes_and_fees",
    "usdBase": "usd_base",
    "usdTaxes": "usd_taxes",
    "usdFees": "usd_fees",
    "usdTotalBaseTaxesAndFees": "usd_total_base_taxes_and_fees",
    "usdTicketingFee": "usd_ticketing_fee",
    "usdRebates": "usd_rebates",
    "usdCommissions": "usd_commissions",
    "localTicketingFee": "local_ticketing_fee",
    "localRebates": "local_rebates",
    "localCommissions": "local_commissions",
    "usdGdsIncentives": "usd_gds_incentives",
    "currency": "currency",
    "fareBasisCode": "fare_basis_code",
    "pos": "pos",
    "dataDate": "datadate",
    "responseTime": "response_time",
    "fareType": "fare_type"
}

cabin_class_map = {
    "E": "Economy",
    "P": "Premium Economy",
    "B": "Business",
    "F": "First"
}
fare_type_map = {
    "PUB": "Publish",
    "PRI": "Private"
}

# 新增全局耗时统计字典
search_time_stats = defaultdict(int)

def process_row(row, cabin_class):
    data = row.to_dict()
    data["cabinClass"] = cabin_class
    logger.debug(f"处理行数据: {data}")
    start_time = time.time()
    result = search_all_blue(data)
    elapsed = time.time() - start_time
    elapsed_sec = int(elapsed) if elapsed == int(elapsed) else int(elapsed) + 1  # 向上取整
    logger.info(f"search_all_blue耗时: {elapsed:.2f}s (向上取整: {elapsed_sec}s)")
    # 线程安全地更新统计
    lock = threading.Lock()
    with lock:
        search_time_stats[elapsed_sec] += 1
    if result["status"]:
        logger.warning(f"入参：{data}， 查询异常：{result['msg']}")
        return []
    logger.debug(f"查询结果包含 {len(result['routings'])} 条路由")
    return result["routings"]


def search_all_blue(data):
    resp = requests.post(
        url="http://api.gloryholiday.com/jinjiejia/search",
        json={
            "cid": "agoda",
            "origin": data["origin"],
            "destination": data["destination"],
            "dataDate": str(data["datadate"]),
            "route": "",
            "leadDays": data["lead_days"],
            "pos": "",
            "cabinClass": data["cabinClass"]
        },
        timeout=30
        # json=data
    )
    result = resp.json()
    return result




def run(input_file_path, output_folder_path):

    # 分离文件名和扩展名
    file_name, file_extension = os.path.splitext(os.path.basename(input_file_path))
    output_file_name = f"{file_name}_output{file_extension}"
    output_file_path = os.path.join(output_folder_path, output_file_name)
    # 读取 Excel 文件
    file_path = input_file_path

    logger.info(f"开始读取 Excel 文件: {file_path}")
    df = pd.read_excel(file_path, sheet_name='Sheet1')
    logger.success(f"成功读取 Excel 文件，共有 {len(df)} 行数据")

    # 使用线程池并发处理
    routings = []
    with ThreadPoolExecutor(max_workers=50) as executor:
        future_to_row = {executor.submit(process_row, row, cabin_class): (index, cabin_class)
                         for index, row in df.iterrows()
                         for cabin_class in search_cabin_class}

        for future in as_completed(future_to_row):
            index, cabin_class = future_to_row[future]
            try:
                result = future.result()
                routings.extend(result)
                logger.success(f"行 {index}，舱位 {cabin_class} 处理完成，添加了 {len(result)} 条路由")
            except Exception as exc:
                logger.exception(exc)
                logger.error(f"行 {index}，舱位 {cabin_class} 生成异常: {exc}")

    # 输出耗时分布统计
    if search_time_stats:
        logger.info("search_all_blue耗时分布统计（单位：秒，向上取整）：")
        for sec in sorted(search_time_stats.keys()):
            logger.info(f"耗时{sec}s 的有 {search_time_stats[sec]} 次")

    logger.info(f"开始处理数据，共有 {len(routings)} 条路由")
    # 字段样式驼峰转换下划线
    converted_routings = [
        {field_map.get(k, k): v for k, v in routing.items()} for routing in routings
    ]
    logger.info(f"数据处理完成，共有 {len(converted_routings)} 条路由")
    # 创建新的 DataFrame 并保存为 Excel 文件
    new_df = pd.DataFrame(converted_routings, columns=xlsx_fields)
    logger.info("数据转换PD格式成功")
    new_df["cabin_class"] = new_df["cabin_class"].apply(lambda x: cabin_class_map.get(x, x))
    new_df["fare_type"] = new_df["fare_type"].apply(lambda x: fare_type_map.get(x, x))
    logger.info("开始写入数据")
    with pd.ExcelWriter(output_file_path, engine='xlsxwriter') as writer:
        new_df.to_excel(writer, index=False, sheet_name='Sheet1')

        workbook = writer.book
        worksheet = writer.sheets['Sheet1']

        # 定义样式
        header_format = workbook.add_format({
            'bold': True,
            'text_wrap': True,
            'valign': 'top',
            'fg_color': '#4F81BD',
            'font_color': '#FFFFFF',
            'border': 1
        })

        # 应用表头样式
        for col_num, data in enumerate(new_df.columns):
            worksheet.write(0, col_num, data, header_format)
    logger.success(f"数据已写入 Excel 文件: {output_file_path}")
    return output_file_path


def process_file(input_file_path, output_folder_path):
    try:
        output_file_path = run(input_file_path, output_folder_path)

        # 显示成功消息框
        messagebox.showinfo("Success", f"File processed successfully!\nSaved to {output_file_path}")
    except Exception as e:
        # 显示错误消息框
        messagebox.showerror("Error", f"An error occurred: {e}")
    finally:
        # 恢复按钮状态
        start_button.config(text="Start Processing", state=tk.NORMAL)

def upload_file():
    file_path = filedialog.askopenfilename()
    if file_path:
        input_path_entry.delete(0, tk.END)
        input_path_entry.insert(0, file_path)

def choose_output_folder():
    folder_path = filedialog.askdirectory()
    if folder_path:
        output_path_entry.delete(0, tk.END)
        output_path_entry.insert(0, folder_path)

def start_processing():
    input_file_path = input_path_entry.get()
    output_folder_path = output_path_entry.get()
    if input_file_path and output_folder_path:
        # 修改按钮状态为"处理中"
        start_button.config(text="Processing...", state=tk.DISABLED)

        # 启动文件处理线程
        threading.Thread(target=process_file, args=(input_file_path, output_folder_path)).start()
    else:
        messagebox.showwarning("Path Not Selected", "Please upload a file and select an output folder first.")

def create_gui():
    global input_path_entry, output_path_entry, start_button

    # 创建主窗口
    root = tk.Tk()
    root.title("File Processor")
    root.geometry("700x300")  # 增加窗口大小

    # 创建标题标签
    title_label = tk.Label(root, text="File Processor", font=("Arial", 18))
    title_label.grid(row=0, column=0, columnspan=3, pady=20)

    # 创建输入文件路径标签和文本框
    input_label = tk.Label(root, text="Input File:", font=("Arial", 12))
    input_label.grid(row=1, column=0, padx=10, pady=5, sticky="e")
    input_path_entry = tk.Entry(root, font=("Arial", 10), width=50)
    input_path_entry.grid(row=1, column=1, padx=10, pady=5)

    # 创建上传按钮
    upload_button = tk.Button(root, text="Upload File", command=upload_file, width=16, height=1, bg="lightblue", font=("Arial", 12))
    upload_button.grid(row=1, column=2, padx=10, pady=5)

    # 创建输出文件夹标签和文本框
    output_label = tk.Label(root, text="Output Folder:", font=("Arial", 12))
    output_label.grid(row=2, column=0, padx=10, pady=5, sticky="e")
    output_path_entry = tk.Entry(root, font=("Arial", 10), width=50)
    output_path_entry.grid(row=2, column=1, padx=10, pady=5)

    # 创建选择输出文件夹按钮
    output_button = tk.Button(root, text="Select Output Folder", command=choose_output_folder, width=16, height=1, bg="lightyellow", font=("Arial", 12))
    output_button.grid(row=2, column=2, padx=10, pady=5)

    # 创建开始运行按钮，调整大小
    start_button = tk.Button(root, text="Start Processing", command=start_processing, width=20, height=2, bg="lightgreen", font=("Arial", 14))
    start_button.grid(row=3, column=0, columnspan=3, pady=20)

    # 运行主循环
    root.mainloop()

if __name__ == "__main__":
    create_gui()