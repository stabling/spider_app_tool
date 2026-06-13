import pandas as pd
from openpyxl import load_workbook
import tkinter as tk
from tkinter import filedialog, messagebox
import os


def run_merge(file_path):
    try:
        # 获取sheet名称
        xl = pd.ExcelFile(file_path)
        sheets = xl.sheet_names
        # 读取第一个和第二个sheet
        whitelist_df = pd.read_excel(file_path, sheet_name=0, usecols=[1])
        direct_df = pd.read_excel(file_path, sheet_name=1, usecols=[1])

        whitelist_routes = whitelist_df.iloc[:, 0].dropna().astype(str).tolist()
        direct_routes = direct_df.iloc[:, 0].dropna().astype(str).tolist()

        direct_route_map = {}
        direct_route_end_map = {}
        for route in direct_routes:
            parts = route.split('-')
            if len(parts) == 2:
                start, end = parts
                if start not in direct_route_map:
                    direct_route_map[start] = []
                direct_route_map[start].append(route)
                if end not in direct_route_end_map:
                    direct_route_end_map[end] = []
                direct_route_end_map[end].append(route)

        result = []
        for wl_route in whitelist_routes:
            wl_parts = wl_route.split('-')
            if len(wl_parts) == 2:
                wl_start, wl_end = wl_parts
                # 正向拼接
                next_routes = direct_route_map.get(wl_end, [])
                for dr in next_routes:
                    dr_parts = dr.split('-')
                    if len(dr_parts) == 2:
                        _, dr_end = dr_parts
                        merged = f"{wl_start}-{wl_end}-{dr_end}"
                        # 过滤首尾相同
                        if wl_start != dr_end:
                            result.append((merged, f"{sheets[0]}+{sheets[1]}"))
                # 反向拼接
                prev_routes = direct_route_end_map.get(wl_start, [])
                for dr in prev_routes:
                    dr_parts = dr.split('-')
                    if len(dr_parts) == 2:
                        dr_start, _ = dr_parts
                        merged = f"{dr_start}-{wl_start}-{wl_end}"
                        # 过滤首尾相同
                        if dr_start != wl_end:
                            result.append((merged, f"{sheets[1]}+{sheets[0]}"))

        # 写入新sheet
        wb = load_workbook(file_path)
        output_sheet = '拼接结果'
        if output_sheet in wb.sheetnames:
            del wb[output_sheet]
        ws = wb.create_sheet(output_sheet)
        ws.append(["拼接航线", "拼接类型"])
        for r in result:
            ws.append([r[0], r[1]])
        wb.save(file_path)
        return len(result)
    except Exception as e:
        raise e


def select_file():
    file_path = filedialog.askopenfilename(
        title='选择Excel文件',
        filetypes=[('Excel Files', '*.xls *.xlsx')]
    )
    if file_path:
        entry_file.delete(0, tk.END)
        entry_file.insert(0, file_path)


def start_merge():
    file_path = entry_file.get()
    if not file_path or not os.path.exists(file_path):
        messagebox.showerror('错误', '请选择有效的Excel文件')
        return
    try:
        count = run_merge(file_path)
        messagebox.showinfo('完成', f'已生成{count}条拼接航线，结果已写入新sheet: 拼接结果')
    except Exception as e:
        messagebox.showerror('出错', f'处理失败: {e}')


# GUI界面
root = tk.Tk()
root.title('航线拼接工具')
root.geometry('400x160')

frame = tk.Frame(root)
frame.pack(pady=20)

lbl_file = tk.Label(frame, text='Excel文件:')
lbl_file.grid(row=0, column=0, padx=5, pady=5)

entry_file = tk.Entry(frame, width=30)
entry_file.grid(row=0, column=1, padx=5, pady=5)

btn_browse = tk.Button(frame, text='选择文件', command=select_file)
btn_browse.grid(row=0, column=2, padx=5, pady=5)

btn_merge = tk.Button(root, text='开始拼接', width=20, command=start_merge)
btn_merge.pack(pady=10)

root.mainloop() 