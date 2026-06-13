import json
import os
import platform
from pathlib import Path

IS_PRODUCT = True

# BASE_DIR = os.path.dirname(os.path.dirname(__file__))
# 获取当前文件的绝对路径，并向上追溯至项目根目录
PARENT_DIR = Path(__file__).resolve().parent.parent  # 假设项目根目录是祖父目录
BASE_DIR = f'{PARENT_DIR}/../'

# 根据操作系统设置基础路径
if platform.system() == 'Windows':
    YUETU_BASE_PATH = 'C:\\yuetu'
else:  # Linux 和其他 Unix-like 系统
    YUETU_BASE_PATH = '/opt/yuetu'

##Excel下载文件目录
DOWN_EXCEL_PATH = f'{YUETU_BASE_PATH}\\downloads\\ticketExcelFiles' if platform.system() == 'Windows' else f'{YUETU_BASE_PATH}/downloads/ticketExcelFiles'

##平台冻结资金文件目录
DOWN_PLATFORM_FREEZE_EXCEL_PATH = f'{YUETU_BASE_PATH}\\downloads\\platform\\freeze\\' if platform.system() == 'Windows' else f'{YUETU_BASE_PATH}/downloads/platform/freeze/'

##平台所有订单文件目录
DOWN_PLATFORM_ALL_ORDER_EXCEL_PATH = f'{YUETU_BASE_PATH}\\downloads\\platform\\allOrder\\' if platform.system() == 'Windows' else f'{YUETU_BASE_PATH}/downloads/platform/allOrder/'

##去哪儿平台的质检单目录
QUALITY_ORDER_QUNAR_EXCEL_PATH = f'{YUETU_BASE_PATH}\\downloads\\platform\\qualityOrder\\qunar' if platform.system() == 'Windows' else f'{YUETU_BASE_PATH}/downloads/platform/qualityOrder/qunar'