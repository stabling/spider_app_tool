# Spider Web Service Linux 部署指南

## 概述

本项目是一个基于Flask的Web服务，用于处理去哪儿平台的质检订单。经过优化后，支持在Linux环境下高并发部署。

## 主要改进

### 1. 并发处理优化
- 使用线程安全的全局变量管理
- 实现文件并发上传
- 添加请求限流机制
- 优化数据库连接和缓存

### 2. 生产环境支持
- 集成Gunicorn WSGI服务器
- 支持systemd服务管理
- 完善的日志记录
- 健康检查接口

### 3. 性能优化
- 连接池复用
- 内存缓存机制
- 异步文件处理
- 超时控制

## 系统要求

- Linux (Ubuntu 18.04+ / CentOS 7+)
- Python 3.8+
- 至少2GB内存
- 网络连接

需要安装nodejs用来执行js：
yum install -y nodejs

需要安装：ddddocr需要
yum install -y mesa-libGL


## 快速部署

### 1. 克隆项目
```bash
git clone <your-repo-url>
cd spider_app_tool
```

### 2. 修改配置
编辑 `deploy.sh` 文件，修改以下路径：
```bash
APP_DIR="/path/to/your/spider_app_tool"  # 应用目录
VENV_DIR="/path/to/your/venv"           # 虚拟环境目录
```

### 3. 执行部署
```bash
chmod +x deploy.sh
sudo ./deploy.sh install
```

## 手动部署步骤

### 1. 安装系统依赖
```bash
# Ubuntu/Debian
sudo apt-get update
sudo apt-get install -y python3 python3-pip python3-venv nginx

# CentOS/RHEL
sudo yum update -y
sudo yum install -y python3 python3-pip python3-venv nginx
```

### 2. 创建虚拟环境
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 3. 配置服务
```bash
# 复制服务文件
sudo cp spider-web.service /etc/systemd/system/

# 修改路径
sudo sed -i "s|/path/to/your/spider_app_tool|$(pwd)|g" /etc/systemd/system/spider-web.service
sudo sed -i "s|/path/to/your/venv|$(pwd)|g" /etc/systemd/system/spider-web.service

# 重新加载systemd
sudo systemctl daemon-reload
sudo systemctl enable spider-web
```

### 4. 启动服务
```bash
sudo systemctl start spider-web
sudo systemctl status spider-web
```

## 服务管理

### 基本命令
```bash
# 启动服务
sudo systemctl start spider-web

# 停止服务
sudo systemctl stop spider-web

# 重启服务
sudo systemctl restart spider-web

# 查看状态
sudo systemctl status spider-web

# 查看日志
sudo journalctl -u spider-web -f
```

### 使用部署脚本
```bash
./deploy.sh start    # 启动
./deploy.sh stop     # 停止
./deploy.sh restart  # 重启
./deploy.sh status   # 状态
./deploy.sh logs     # 日志
```

## 配置说明

### Gunicorn配置 (gunicorn.conf.py)
- `workers`: 根据CPU核心数自动设置
- `worker_connections`: 每个worker的最大连接数
- `timeout`: 请求超时时间
- `max_requests`: worker重启前的最大请求数

### 应用配置
- 线程池大小: 10个并发线程
- 请求限流: 每分钟50个请求
- Token缓存: 1小时自动刷新

## 监控和维护

### 健康检查
```bash
curl http://localhost:9913/health
```

### 重新加载配置
```bash
curl -X POST http://localhost:9913/reload-tokens
```

### 日志查看
```bash
# 应用日志
tail -f logs/spider_web.log

# Gunicorn访问日志
tail -f logs/gunicorn_access.log

# Gunicorn错误日志
tail -f logs/gunicorn_error.log

# 系统服务日志
journalctl -u spider-web -f
```

## 性能调优

### 1. 系统级优化
```bash
# 增加文件描述符限制
echo "* soft nofile 65536" >> /etc/security/limits.conf
echo "* hard nofile 65536" >> /etc/security/limits.conf

# 优化内核参数
echo "net.core.somaxconn = 65535" >> /etc/sysctl.conf
echo "net.ipv4.tcp_max_syn_backlog = 65535" >> /etc/sysctl.conf
sysctl -p
```

### 2. Gunicorn优化
根据服务器配置调整 `gunicorn.conf.py`：
```python
# 高并发配置
workers = multiprocessing.cpu_count() * 4
worker_connections = 2000
max_requests = 2000
```

### 3. 应用级优化
- 调整线程池大小
- 优化数据库连接池
- 增加缓存机制

## 故障排除

### 常见问题

1. **服务启动失败**
   ```bash
   # 检查日志
   journalctl -u spider-web -n 50
   
   # 检查端口占用
   netstat -tlnp | grep 9913
   ```

2. **权限问题**
   ```bash
   # 修复权限
   sudo chown -R www-data:www-data /path/to/your/spider_app_tool
   sudo chmod -R 755 /path/to/your/spider_app_tool
   ```

3. **内存不足**
   ```bash
   # 检查内存使用
   free -h
   
   # 减少worker数量
   # 编辑 gunicorn.conf.py
   ```

### 性能监控
```bash
# 查看进程状态
ps aux | grep gunicorn

# 查看网络连接
netstat -an | grep 9913

# 查看系统资源
htop
```

## 安全建议

1. **防火墙配置**
   ```bash
   # 只允许必要端口
   sudo ufw allow 9913
   ```

2. **SSL/TLS配置**
   - 使用Nginx作为反向代理
   - 配置SSL证书
   - 启用HTTPS

3. **访问控制**
   - 配置IP白名单
   - 添加认证机制
   - 定期更新依赖

## 更新部署

### 代码更新
```bash
# 拉取最新代码
git pull

# 重启服务
sudo systemctl restart spider-web
```

### 依赖更新
```bash
source /path/to/your/venv/bin/activate
pip install -r requirements.txt --upgrade
sudo systemctl restart spider-web
```

## 联系支持

如遇到问题，请查看日志文件或联系技术支持团队。 

linux
服务器运行脚本报错：No moudle name 这种
    from apps.common.constants import BASE_DIR
ModuleNotFoundError: No module named 'apps'

linux:
在运行脚本前设置环境变量：
export PYTHONPATH="/opt/python/spider_app_tool:$PYTHONPATH"
ModuleNotFoundError: No module named 'service'
export PYTHONPATH="/opt/python/spider_app_tool/proto_data:$PYTHONPATH"


window服务器运行报错：
则创建虚拟环境：然后再去运行
python -m venv .venv

如果报错是grpc的找不到模块，则设置环境变量
set PYTHONPATH=D:\workshop\spider_app_tool\proto_data

