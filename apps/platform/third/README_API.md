# 慧飞登录API使用说明

## 接口概述

该API提供了慧飞平台的智能登录功能，能够根据不同场景自动处理登录流程，包括：
- 直接登录成功
- 需要验证码的场景处理
- 异步验证码等待机制

## 主要功能

### 1. 智能登录处理
根据登录过程中的不同情况返回相应结果：
- **SUCCESS**: 直接登录成功，返回token
- **NEED_CAPTCHA**: 需要验证码，自动发送验证码请求
- **CAPTCHA_SENT**: 验证码已发送，异步等待验证码输入
- **LOGIN_FAILED**: 登录失败

### 2. 异步验证码处理
- 自动检测是否需要验证码
- 异步等待Redis中的验证码数据
- 超时时间为5分钟
- 支持手动取消等待

## API接口说明

### 1. 登录接口 `/api/huifei/login`

**请求方式**: POST

**请求参数**:
```json
{
    "user_id": "用户ID",
    "user_name": "用户名", 
    "password": "密码"
}
```

**响应示例**:

**直接登录成功**:
```json
{
    "scenario": "success",
    "message": "登录成功",
    "data": {
        "token": "cookie_token_string"
    },
    "timestamp": "2024-01-01T12:00:00"
}
```

**需要验证码**:
```json
{
    "scenario": "captcha_sent",
    "message": "验证码已发送，请等待接收验证码",
    "data": {
        "user_id": "12345",
        "user_name": "test_user",
        "redis_key": "dp_login::huifei::12345",
        "wait_timeout": 300
    },
    "timestamp": "2024-01-01T12:00:00"
}
```

**登录失败**:
```json
{
    "scenario": "login_failed",
    "message": "登录失败原因",
    "data": {},
    "timestamp": "2024-01-01T12:00:00"
}
```

### 2. 查询等待状态 `/api/huifei/waiting-status/{user_id}`

**请求方式**: GET

**响应示例**:
```json
{
    "user_id": "12345",
    "is_waiting": true,
    "message": "正在等待验证码"
}
```

### 3. 取消等待 `/api/huifei/cancel-waiting/{user_id}`

**请求方式**: POST

**响应示例**:
```json
{
    "success": true,
    "message": "验证码等待已取消"
}
```

## 使用流程

### 场景1: 直接登录成功
```python
# 客户端调用
response = requests.post('http://localhost:5000/api/huifei/login', json={
    'user_id': '12345',
    'user_name': 'test_user',
    'password': 'password'
})

# 服务器立即返回成功结果
result = response.json()
if result['scenario'] == 'success':
    token = result['data']['token']
    # 直接使用token进行后续操作
```

### 场景2: 需要验证码处理
```python
# 1. 客户端发起登录请求
response = requests.post('http://localhost:5000/api/huifei/login', json={
    'user_id': '12345',
    'user_name': 'test_user', 
    'password': 'password'
})

result = response.json()
if result['scenario'] == 'captcha_sent':
    user_id = result['data']['user_id']
    redis_key = result['data']['redis_key']
    
    # 2. 客户端可以轮询检查等待状态
    while True:
        status_response = requests.get(f'http://localhost:5000/api/huifei/waiting-status/{user_id}')
        status = status_response.json()
        if not status['is_waiting']:
            break
        time.sleep(5)  # 每5秒检查一次
    
    # 3. 或者客户端主动取消等待
    # requests.post(f'http://localhost:5000/api/huifei/cancel-waiting/{user_id}')
```

## 技术特点

### 1. 异步处理
- 验证码等待在后台异步进行
- 不阻塞主线程和其他请求
- 支持超时自动清理

### 2. 资源管理
- 自动管理浏览器实例生命周期
- 异常情况下自动清理资源
- 支持手动强制清理

### 3. 错误处理
- 完善的异常捕获和处理机制
- 详细的错误日志记录
- 友好的错误信息返回

### 4. 可扩展性
- 模块化设计，易于扩展
- 支持多种登录场景
- 可配置的超时时间

## 注意事项

1. **Redis配置**: 确保Redis服务正常运行，数据库6可用
2. **浏览器依赖**: 需要安装Chrome浏览器和对应驱动
3. **并发控制**: 建议对同一用户ID的请求进行并发控制
4. **安全性**: 生产环境建议添加身份验证和请求限制
5. **日志监控**: 建议监控关键操作日志，及时发现问题

## 启动服务

```bash
# 启动API服务
python apps/platform/third/huifei_api_server.py

# 服务将在 http://localhost:5000 启动
```

## 测试示例

可以使用curl命令测试接口：

```bash
# 登录测试
curl -X POST http://localhost:5000/api/huifei/login \
  -H "Content-Type: application/json" \
  -d '{"user_id":"12345","user_name":"test","password":"test123"}'

# 查询等待状态
curl http://localhost:5000/api/huifei/waiting-status/12345

# 取消等待
curl -X POST http://localhost:5000/api/huifei/cancel-waiting/12345
```