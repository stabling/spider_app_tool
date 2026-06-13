"""
基于logging的封装
"""
import logging
import os
from logging.handlers import RotatingFileHandler
from concurrent_log_handler import ConcurrentRotatingFileHandler

import colorlog

from apps.common.constants import BASE_DIR
from apps.common.functions import ts_to_yyyy_mm_dd


class CustomConcurrentRotatingFileHandler(ConcurrentRotatingFileHandler):
    def shouldRollover(self, record):
        if self.when.upper() == 'D':
            current_date = ts_to_yyyy_mm_dd()
            file_date = ts_to_yyyy_mm_dd(os.path.getctime(self.baseFilename))
            if current_date > file_date:
                return 1
            return 0
        else:
            return super().shouldRollover(record)


class Logger:
    CRITICAL = 50
    FATAL = CRITICAL
    ERROR = 40
    WARNING = 30
    WARN = WARNING
    INFO = 20
    DEBUG = 10
    NOTSET = 0
    FORMAT = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    # 颜色支持：cyan青色，green绿色，yellow黄色，red红色，bold_red深红色
    LOG_COLORS_CONFIG = {'DEBUG': 'cyan', 'INFO': 'green', 'WARNING': 'yellow', 'ERROR': 'red', 'CRITICAL': 'bold_red'}

    def __init__(self, name, folder, type_=1, backup_count=1, vol=1):
        """
        :param name: 日志文件前缀名
        :param folder: 日志所在文件夹
        :param type_: 日志分割类型，1=按天，2=按文件大小
        :param backup_count: 备份文件数
        :param vol: 天间隔数或者文件大小
        """
        self.name = name
        self.log_folder = f'{BASE_DIR}/{folder}'

        if not os.path.exists(self.log_folder):
            os.makedirs(self.log_folder)
        self.formatter = logging.Formatter(self.FORMAT)
        self.type_ = type_
        self.backup_count = backup_count
        self.vol = vol
        self.set_logger('info')

    def set_logger(self, level):
        if not hasattr(self, f'logger_{level}'):
            logger = logging.getLogger(self.name + '_' + level)
            logger.setLevel(eval(f'self.{level.upper()}'))
            if self.type_ == 1:
                # 每self.vol天产生一个日志文件，备份self.backup_count个日志文件
                file_handler = CustomConcurrentRotatingFileHandler(f'{self.log_folder}/{self.name}_{level}.log',
                                                                   'a',
                                                                   maxBytes=self.vol * 1024 * 1024,
                                                                   backupCount=self.backup_count,
                                                                   encoding='utf-8')
            else:
                # 日志文件超过self.vol兆过后就会分割成新的文件，备份self.backup_count个日志文件
                file_handler = RotatingFileHandler(f'{self.log_folder}/{self.name}_{level}.log', maxBytes=self.vol,
                                                   backupCount=self.backup_count,
                                                   encoding='utf-8')
            file_handler.setLevel(eval(f'self.{level.upper()}'))
            file_handler.setFormatter(self.formatter)
            logger.addHandler(file_handler)
            # 创建控制台日志处理器（带颜色需要单独安装，pip install colorlog）
            console_formatter = colorlog.ColoredFormatter(f'%(log_color)s{self.FORMAT}',
                                                          log_colors=self.LOG_COLORS_CONFIG)
            console_handler = logging.StreamHandler()
            console_handler.setLevel(eval(f'self.{level.upper()}'))
            console_handler.setFormatter(console_formatter)
            logger.addHandler(console_handler)
            # 设置对象的日志属性
            setattr(self, f'logger_{level}', logger)
        # 删除多余的日志处理器
        handlers_length = len(eval(f'self.logger_{level}.handlers'))
        if handlers_length > 2:
            for i in range(handlers_length - 2):
                eval(f'self.logger_{level}.handlers.pop()')

    def critical(self, msg, level='critical'):
        self.set_logger(level)
        self.logger_critical.critical(msg)

    def error(self, msg, level='error'):
        self.set_logger(level)
        self.logger_error.error(msg)

    def warning(self, msg, level='warning'):
        self.set_logger(level)
        self.logger_warning.warning(msg)

    def info(self, msg, level='info'):
        self.set_logger(level)
        self.logger_info.info(msg)

    def debug(self, msg, level='debug'):
        self.set_logger(level)
        self.logger_debug.debug(msg)

    def exception(self, msg, level='debug'):
        self.set_logger(level)
        self.logger_debug.exception(msg)


import logging as py_logging

# 设置根日志记录器级别，确保控制台输出能够正常工作
py_logging.getLogger().setLevel(py_logging.DEBUG)

http_requests_log = Logger('http_requests', 'logs')
web_app_log = Logger('web_app', 'logs')
quality_order_log = Logger('quality_order_app', 'logs')
monitor_message_log = Logger('monitor_message_app', 'logs')
monitor_flight_change_log = Logger('monitor_flight_change_app', 'logs')
monitor_ticket_change_log = Logger('monitor_ticket_change_app', 'logs')
auto_login_all_account_log = Logger('auto_login_all_account_app', 'logs')