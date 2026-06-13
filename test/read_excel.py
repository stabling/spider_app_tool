import pandas as pd
from openpyxl import load_workbook

# 文件名和sheet名
file_path = '拼接白名单积分数据111.xlsx'
whitelist_sheet = '白名单'
direct_sheet = 'Direct-ZLYZ-private'
output_sheet = '拼接结果'

# 读取白名单和Direct-ZLYZ-private的第二列（假设第二列为B列，且有表头）
whitelist_df = pd.read_excel(file_path, sheet_name=whitelist_sheet, usecols=[1])
direct_df = pd.read_excel(file_path, sheet_name=direct_sheet, usecols=[1])

# 去除空值和表头
whitelist_routes = whitelist_df.iloc[:, 0].dropna().astype(str).tolist()
direct_routes = direct_df.iloc[:, 0].dropna().astype(str).tolist()

# 解析Direct-ZLYZ-private的起点和终点
# 例如 YTO-YQR -> 起点:YTO, 终点:YQR
direct_route_map = {}
direct_route_end_map = {}
for route in direct_routes:
    parts = route.split('-')
    if len(parts) == 2:
        start, end = parts
        if start not in direct_route_map:
            direct_route_map[start] = []
        direct_route_map[start].append(route)
        # 终点映射
        if end not in direct_route_end_map:
            direct_route_end_map[end] = []
        direct_route_end_map[end].append(route)

# 拼接结果
result = []
for wl_route in whitelist_routes:
    wl_parts = wl_route.split('-')
    if len(wl_parts) == 2:
        wl_start, wl_end = wl_parts
        # 正向拼接：白名单终点=Direct起点
        next_routes = direct_route_map.get(wl_end, [])
        for dr in next_routes:
            dr_parts = dr.split('-')
            if len(dr_parts) == 2:
                _, dr_end = dr_parts
                result.append(f"{wl_start}-{wl_end}-{dr_end}")
        # 反向拼接：Direct终点=白名单起点
        prev_routes = direct_route_end_map.get(wl_start, [])
        for dr in prev_routes:
            dr_parts = dr.split('-')
            if len(dr_parts) == 2:
                dr_start, _ = dr_parts
                result.append(f"{dr_start}-{wl_start}-{wl_end}")

# 写入新sheet
wb = load_workbook(file_path)
if output_sheet in wb.sheetnames:
    del wb[output_sheet]
ws = wb.create_sheet(output_sheet)
ws.append(["拼接航线"])
for r in result:
    ws.append([r])
wb.save(file_path)
print(f"已生成{len(result)}条拼接航线，写入sheet: {output_sheet}")
