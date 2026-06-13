import base64

import configparser
import datetime
import json
import os
import random
import time
from pytz import timezone

from apps.utils.exceptions import GeneralError


def base64_encode(s):
    """
    base64加密
    :param s: 加密前的字符串
    :return: 加密后的字符串
    """
    result = base64.b64encode(s.encode())
    return result.decode()


def base64_decode(s):
    """
    base64解密
    :param s: 加密过的字符串
    :return: 解密后的字符串
    """
    result = base64.b64decode(s)
    return result.decode()


def compare_num_str(s1, s2):
    try:
        int1 = float(s1)
        int2 = float(s2)
        if int1 == int2:
            return 0
        elif int1 > int2:
            return 1
        else:
            return -1
    except:
        return -2


def get_now_ts():
    ts = int(time.time())
    return ts


def get_now_datetime():
    d = datetime.datetime.now()
    return d


def check_download_completed(file_path, interval=1):
    n = 0
    nn = 0
    while True:
        if n == 100:
            return False
        n += 1
        if not os.path.exists(file_path):
            time.sleep(interval)
            continue
        size1 = os.stat(file_path).st_size
        time.sleep(interval)
        size2 = os.stat(file_path).st_size
        if size1 == size2:
            if nn == 2:
                return True
            nn += 1


def dict_value_convert_string(dict_data):
    for k, v in dict_data.items():
        if k == 'taskId':
            continue
        else:
            if v:
                dict_data[k] = str(v)
            else:
                dict_data[k] = ''
    return dict_data


def ts_to_yyyy_mm_dd(ts=None):
    if not ts:
        ts = time.time()
    ts += 28800
    ts_tuple = time.gmtime(ts)
    return time.strftime('%Y-%m-%d', ts_tuple)


def ts_to_yyyy_mm_dd_s(ts=None):
    if not ts:
        ts = time.time()
    ts += 28800
    ts_tuple = time.gmtime(ts)
    return time.strftime('%Y-%m-%d %H:%M:%S', ts_tuple)


def get_now_datetime_str_yyyy_mm_dd_h_m_s_m():
    tz = timezone('Asia/Chongqing')
    d = datetime.datetime.now(tz=tz)
    ms = int(d.microsecond / 1000)
    dstr = d.strftime('%Y-%m-%d %H:%M:%S')
    return f'{dstr}.{ms}'


def datetime_to_yyyy_mm_dd(d):
    return d.strftime('%Y-%m-%d')


def datetime_to_yyyy_mm_dd_h_m_s(d):
    return d.strftime('%Y-%m-%d %H:%M:%S')


def yyyy_mm_dd_h_m_s_to_ts(datetime_str):
    ts_tuple = time.strptime(datetime_str, '%Y-%m-%d %H:%M:%S')
    ts = int(time.mktime(ts_tuple))
    return ts


def modify_field_length(obj):
    for k in obj.__dict__:
        if k == '_sa_instance_state':
            continue
        if type(obj.__dict__[k]) is str:
            l = type(obj).__dict__[k].type.length
            obj.__dict__[k] = obj.__dict__[k][:l]
        else:
            obj.__dict__[k] = ''
    return obj


def read_file(file_path, section):
    if not os.path.exists(file_path):
        raise GeneralError(f'配置文件<{file_path}>不存在')
    config = configparser.ConfigParser()
    config.read(file_path)
    if not config.has_section(section):
        raise GeneralError(f'配置文件<{file_path}>，节点<{section}>不存在')
    result = dict(config.items(section))
    return result


def write_file(file_path, section_dict):
    dir_path = os.path.dirname(file_path)
    if not os.path.exists(dir_path):
        os.makedirs(dir_path)
    config = configparser.ConfigParser()
    for k, v in section_dict.items():
        config.add_section(k)
        for ok, ov in v.items():
            config.set(k, ok, ov)
    with open(file_path, 'w') as F:
        config.write(F)


def json_file_with_lock(path, lock, content_dict=None):
    try:
        lock.acquire()
        # 如果文件存在则读取，否则初始化为空列表
        if os.path.exists(path):
            with open(path, encoding='utf-8') as fp:
                read_json = json.load(fp)
        else:
            read_json = []
            # 文件不存在时创建空文件，并设置权限为所有用户可读写
            with open(path, 'w', encoding='utf-8') as fp:
                json.dump(read_json, fp, ensure_ascii=False, indent=4)
            # 设置文件权限：所有者和组可读写，其他用户只读 (664)
            try:
                os.chmod(path, 0o664)
            except Exception as e:
                print(f"设置文件权限失败: {e}")

        # 如果没有提供内容，仅返回读取的数据
        if not content_dict:
            return read_json
        
        # 追加新内容并写入文件
        with open(path, 'w', encoding='utf-8') as fp:
            json.dump(read_json, fp, ensure_ascii=False, indent=4)
        return read_json
    finally:
        lock.release()


def update_json_file_with_lock(path, lock, content_dict=None, replace_value=None):
    """
    修改 JSON 文件（带线程锁）

    :param path: JSON 文件路径
    :param lock: 线程锁对象
    :param content_dict: 要新增的字典（可选）
    :param replace_value: 要替换的 value 值（如果找到匹配项，则替换整个对象）
    :return: 操作后的完整 JSON 数据
    """
    try:
        lock.acquire()

        # 读取现有数据或初始化空列表
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as fp:
                data = json.load(fp)
        else:
            data = []
            # 文件不存在时创建空文件，并设置权限为所有用户可读写
            with open(path, 'w', encoding='utf-8') as fp:
                json.dump(data, fp, ensure_ascii=False, indent=4)
            # 设置文件权限：所有者和组可读写，其他用户只读 (664)
            try:
                os.chmod(path, 0o664)
            except Exception as e:
                print(f"设置文件权限失败: {e}")

        # 如果指定了 replace_value，则查找并替换匹配项
        if replace_value is not None and content_dict is not None:
            for item in data:
                if item.get('value') == replace_value or item.get("unique_id") == replace_value:
                    item.update(content_dict)  # 更新匹配到的对象
                    break
            else:
                data.append(content_dict)  # 未找到匹配项时新增
        elif content_dict is not None:
            data.append(content_dict)  # 普通新增模式

        # 写回文件
        with open(path, 'w', encoding='utf-8') as fp:
            json.dump(data, fp, ensure_ascii=False, indent=4)

        return data
    finally:
        lock.release()

def read_json_file(file_path,batch_index=None,batch_len = None):
    """
    读取JSON文件，支持批次处理
    :param file_path: JSON文件路径
    :param batch_index下标
    :param batch_len: 长度
    :return: 读取的JSON数据或None
    """
    try:
        # 读取模式
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        if batch_len is not None:
            # 计算每批次的cticket数量
            total_records = len(data)

            # 计算当前批次的起始和结束索引
            start_idx = batch_index * batch_len
            end_idx = min(start_idx + batch_len, total_records)

            # 如果当前批次数据不足，从开始补充
            if end_idx - start_idx < batch_len:
                remaining = batch_len - (end_idx - start_idx)
                return data[start_idx:end_idx] + data[:remaining]

            return data[start_idx:end_idx]
        else:
            return data

    except Exception as e:
        print(f"处理JSON文件时出错: {str(e)}")
        return None


def json_del_str(path, lock, key, del_values):
    try:
        lock.acquire()
        if os.path.exists(path):
            with open(path, encoding='utf-8') as fp:
                read_json = json.load(fp)
        else:
            read_json = []
            # 文件不存在时创建空文件，并设置权限
            with open(path, 'w', encoding='utf-8') as fp:
                json.dump(read_json, fp, ensure_ascii=False, indent=4)
            try:
                os.chmod(path, 0o664)
            except Exception as e:
                print(f"设置文件权限失败: {e}")

        # 使用列表推导式过滤掉目标 value
        json_data = [item for item in read_json if item[key] not in del_values]

        with open(path, 'w', encoding='utf-8') as fp:
            json.dump(json_data, fp, ensure_ascii=False, indent=4)
        return read_json
    finally:
        lock.release()


# def json_file_with_lock(path, lock, content_dict=None):
#    try:
#        if content_dict:
#            lock.acquire()
#        else:
#            pass
#        if os.path.exists(path):
#            with open(path, encoding='utf-8') as fp:
#                read_json = json.load(fp)
#        else:
#            read_json = {}
#        if not content_dict:
#            return read_json
#        with open(path, 'w', encoding='utf-8') as fp:
#            read_json.update(content_dict)
#            json.dump(read_json, fp, ensure_ascii=False)
#        return read_json
#    finally:
#        if content_dict:
#            lock.release()
#        else:
#            pass


def generate_random_str(length=16, is_number=False):
    """
    生成一个指定长度的随机字符串
    """
    random_str = ''
    base_str = 'abcdefghigklmnopqrstuvwxyz0123456789'
    if is_number:
        base_str = '0123456789'
    n = len(base_str) - 1
    for i in range(length):
        random_str += base_str[random.randint(0, n)]
    return random_str

