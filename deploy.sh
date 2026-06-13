#!/bin/bash

# Spider Web Service 部署脚本
# 使用方法: ./deploy.sh [start|stop|restart|status|install]

set -e

# 配置变量
SERVICE_NAME="spider-web"
SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"
APP_DIR="/opt/python/spider_app_tool"
VENV_DIR="/opt/python/spider_app_tool/venv"
USER="root"
GROUP="root"

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# 检查是否为root用户
check_root() {
    if [[ $EUID -ne 0 ]]; then
        log_error "此脚本需要root权限运行"
        exit 1
    fi
}

# 创建必要的目录和文件
setup_directories() {
    log_info "创建必要的目录..."
    
    # 创建应用目录
    mkdir -p "$APP_DIR"
    mkdir -p "$APP_DIR/logs"
    
    # 创建虚拟环境目录
    mkdir -p "$(dirname $VENV_DIR)"
    
    # 设置权限
    chown -R $USER:$GROUP "$APP_DIR"
    chmod -R 755 "$APP_DIR"
    chmod 755 "$APP_DIR/logs"
}

# 安装依赖
install_dependencies() {
    log_info "安装系统依赖..."
    
    # 更新包管理器
    if command -v apt-get &> /dev/null; then
        apt-get update
        apt-get install -y python3 python3-pip python3-venv nginx
    elif command -v yum &> /dev/null; then
        yum update -y
        yum install -y python3 python3-pip python3-venv nginx
    else
        log_error "不支持的包管理器"
        exit 1
    fi
}

# 创建虚拟环境
create_venv() {
    log_info "创建Python虚拟环境..."
    
    if [ ! -d "$VENV_DIR" ]; then
        python3 -m venv "$VENV_DIR"
    fi
    
    # 激活虚拟环境并安装依赖
    source "$VENV_DIR/bin/activate"
    pip install --upgrade pip
    pip install gunicorn flask requests loguru urllib3
    pip install -r requirements.txt
}

## 添加用户和组
add_user_and_group() {
    log_info "添加用户和组..."
    useradd -r -s /bin/bash -d /home/yuetu yuetu
    usermod -aG sudo yuetu
}

# 安装systemd服务
install_service() {
    log_info "安装systemd服务..."
    
    # 复制服务文件
    cp spider-web.service "$SERVICE_FILE"
    
    # 替换路径变量
    sed -i "s|/path/to/your/spider_app_tool|$APP_DIR|g" "$SERVICE_FILE"
    sed -i "s|/path/to/your/venv|$VENV_DIR|g" "$SERVICE_FILE"
    
    # 重新加载systemd
    systemctl daemon-reload
    systemctl enable "$SERVICE_NAME"
    
    log_info "服务已安装并启用"
}

# 启动服务
start_service() {
    log_info "启动服务..."
    systemctl start "$SERVICE_NAME"
    sleep 2
    systemctl status "$SERVICE_NAME" --no-pager
}

# 停止服务
stop_service() {
    log_info "停止服务..."
    systemctl stop "$SERVICE_NAME"
}

# 重启服务
restart_service() {
    log_info "重启服务..."
    systemctl restart "$SERVICE_NAME"
    sleep 2
    systemctl status "$SERVICE_NAME" --no-pager
}

# 查看服务状态
status_service() {
    systemctl status "$SERVICE_NAME" --no-pager
}

# 查看日志
view_logs() {
    log_info "查看服务日志..."
    journalctl -u "$SERVICE_NAME" -f
}

# 完整安装
full_install() {
    log_info "开始完整安装..."
    check_root
    setup_directories
    add_user_and_group
    # install_dependencies
    create_venv
    install_service
    start_service
    log_info "安装完成！"
}

# 主函数
main() {
    case "$1" in
        "install")
            full_install
            ;;
        "start")
            start_service
            ;;
        "stop")
            stop_service
            ;;
        "restart")
            restart_service
            ;;
        "status")
            status_service
            ;;
        "logs")
            view_logs
            ;;
        *)
            echo "使用方法: $0 {install|start|stop|restart|status|logs}"
            echo ""
            echo "命令说明:"
            echo "  install  - 完整安装服务"
            echo "  start    - 启动服务"
            echo "  stop     - 停止服务"
            echo "  restart  - 重启服务"
            echo "  status   - 查看服务状态"
            echo "  logs     - 查看服务日志"
            exit 1
            ;;
    esac
}

# 运行主函数
main "$@" 