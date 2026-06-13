import os
import pandas as pd
from datetime import datetime, timedelta

def generate_all_dates(start_date_str, end_date_str):
    start_date = datetime.strptime(start_date_str, '%Y-%m-%d')
    end_date = datetime.strptime(end_date_str, '%Y-%m-%d')
    
    dates = []
    current_date = start_date
    while current_date <= end_date:
        dates.append(current_date.strftime('%Y-%m-%d'))
        current_date += timedelta(days=1)
    
    return dates

def process_vcc_settlement_files(base_path, start_date_str, end_date_str, output_dir='out'):
    target_pattern = '_vcc-AAT_OTHER-新加坡账户_结算账单.csv'
    
    all_dates = generate_all_dates(start_date_str, end_date_str)
    print(f"处理日期范围: {start_date_str} 到 {end_date_str}，共 {len(all_dates)} 天")
    
    all_results = []
    found_no_record_dates = []
    missing_files_dates = []
    
    for date_str in all_dates:
        dir_path = os.path.join(base_path, date_str)
        
        if not os.path.isdir(dir_path):
            missing_files_dates.append(date_str)
            print(f"目录不存在: {dir_path}")
            continue
        
        found_file = False
        
        for filename in os.listdir(dir_path):
            if filename.endswith(target_pattern):
                found_file = True
                file_path = os.path.join(dir_path, filename)
                print(f"正在处理文件: {file_path}")
                
                try:
                    df = pd.read_csv(file_path, encoding='utf-8', on_bad_lines='skip')
                except UnicodeDecodeError:
                    try:
                        df = pd.read_csv(file_path, encoding='gbk', on_bad_lines='skip')
                    except UnicodeDecodeError:
                        df = pd.read_csv(file_path, encoding='utf-8-sig', on_bad_lines='skip')
                except pd.errors.ParserError as e:
                    print(f"  CSV解析错误: {e}")
                    found_no_record_dates.append(date_str)
                    continue
                
                try:
                    if 'ActivityType' not in df.columns or 'UserReference1' not in df.columns:
                        print(f"警告: 文件 {filename} 缺少必要的列")
                        found_no_record_dates.append(date_str)
                        continue
                    
                    mask = (
                        (df['ActivityType'] == 'Refund') &
                        (df['UserReference1'].str.contains('-BAG|-SEAT|-OTHER', na=False))
                    )
                    
                    filtered_df = df[mask].copy()
                    if not filtered_df.empty:
                        filtered_df['SourceFile'] = filename
                        all_results.append(filtered_df)
                        print(f"  找到 {len(filtered_df)} 条符合条件的记录")
                    else:
                        found_no_record_dates.append(date_str)
                        print(f"  文件存在但未找到符合条件的记录")
                
                except Exception as e:
                    print(f"处理文件 {filename} 时出错: {e}")
                    found_no_record_dates.append(date_str)
        
        if not found_file:
            missing_files_dates.append(date_str)
            print(f"目录 {date_str} 中未找到目标文件")
    
    os.makedirs(output_dir, exist_ok=True)
    output_filename = f"filtered_refunds_{start_date_str}_to_{end_date_str}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    output_path = os.path.join(output_dir, output_filename)
    
    with pd.ExcelWriter(output_path) as writer:
        if all_results:
            combined_df = pd.concat(all_results, ignore_index=True)
            combined_df.to_excel(writer, sheet_name='过滤数据', index=False)
            print(f"\n处理完成！共找到 {len(combined_df)} 条记录")
        else:
            pd.DataFrame().to_excel(writer, sheet_name='过滤数据', index=False)
        
        found_no_record_df = pd.DataFrame({'日期': found_no_record_dates})
        found_no_record_df.to_excel(writer, sheet_name='有文件无记录', index=False)
        print(f"有文件但无记录的日期: {found_no_record_dates}")
        
        missing_df = pd.DataFrame({'日期': missing_files_dates})
        missing_df.to_excel(writer, sheet_name='缺少文件', index=False)
        print(f"缺少文件的日期: {missing_files_dates}")
    
    print(f"结果已保存到: {output_path}")

if __name__ == '__main__':
    base_path = r'C:\yuetu\downloads\excelFiles'
    start_date = '2025-08-03'
    end_date = '2026-06-11'
    
    process_vcc_settlement_files(base_path, start_date, end_date)