# Gunicorn配置文件
import multiprocessing
import os

# 服务器配置
bind = "0.0.0.0:9913"
workers = multiprocessing.cpu_count()
worker_class = "gthread"
threads = 4
worker_connections = 1000
max_requests = 1000
max_requests_jitter = 50
timeout = 120
keepalive = 2

# 进程配置
preload_app = True
daemon = False
pidfile = "/tmp/spider_web.pid"
user = None
group = None
tmp_upload_dir = None

# 日志配置
accesslog = "logs/gunicorn_access.log"
errorlog = "logs/gunicorn_error.log"
loglevel = "info"
access_log_format = '%(h)s %(l)s %(u)s %(t)s "%(r)s" %(s)s %(b)s "%(f)s" "%(a)s" %(D)s'

# 安全配置
limit_request_line = 4094
limit_request_fields = 100
limit_request_field_size = 8190

# 性能配置
backlog = 2048
worker_tmp_dir = "/dev/shm"  # 使用内存文件系统提高性能

def when_ready(server):
    """当所有worker准备就绪时调用"""
    server.log.info("所有worker已准备就绪")

def worker_int(worker):
    """worker收到中断信号时调用"""
    worker.log.info("worker收到中断信号")

def pre_fork(server, worker):
    """fork worker之前调用"""
    server.log.info("准备fork worker")

def post_fork(server, worker):
    """fork worker之后调用"""
    server.log.info(f"Worker {worker.pid} 已启动")

def post_worker_init(worker):
    """worker初始化后调用"""
    worker.log.info(f"Worker {worker.pid} 初始化完成")

def worker_abort(worker):
    """worker异常退出时调用"""
    worker.log.info(f"Worker {worker.pid} 异常退出") 