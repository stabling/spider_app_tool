import json
import asyncio
import threading
from typing import Dict, Any, Optional
from datetime import datetime

from apps.utils.loggings import web_app_log as logger
from apps.platform.third.huifei_script import DpLoginScript, login
from apps.utils.redis_util import RedisClient
from apps.models.yuetu_account import YuetuAccount
from apps.dao.yuetu_account_dao import updateTokenById


class LoginScenario:
    """登录场景枚举"""
    SUCCESS = "success"           # 直接登录成功
    NEED_CAPTCHA = "need_captcha" # 需要验证码
    CAPTCHA_SENT = "captcha_sent" # 验证码已发送
    LOGIN_FAILED = "login_failed" # 登录失败


class HuifeiLoginResponse:
    """慧飞登录响应模型"""
    
    def __init__(self, scenario: str, message: str, data: Optional[Dict] = None):
        self.scenario = scenario
        self.message = message
        self.data = data or {}
        self.timestamp = datetime.now().isoformat()
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "scenario": self.scenario,
            "message": self.message,
            "data": self.data,
            "timestamp": self.timestamp
        }


class CaptchaWaiter:
    """验证码等待器"""
    
    def __init__(self, user_id: str, redis_key: str):
        self.user_id = user_id
        self.redis_key = redis_key
        self.redis_client = RedisClient.instance(6)
        self.is_waiting = False
        
    async def wait_for_captcha(self, timeout: int = 300) -> Optional[str]:
        """异步等待验证码"""
        self.is_waiting = True
        start_time = datetime.now()
        
        try:
            while self.is_waiting:
                # 检查是否超时
                if (datetime.now() - start_time).seconds > timeout:
                    logger.warning(f"用户 {self.user_id} 等待验证码超时")
                    return None
                
                # 检查Redis中是否有验证码
                redis_data = self.redis_client.get(self.redis_key)
                if redis_data and redis_data.strip():
                    try:
                        redis_json = json.loads(redis_data)
                        if isinstance(redis_json, str):
                            redis_json = json.loads(redis_json)
                        captcha_code = redis_json.get("verifyCode")
                        if captcha_code:
                            logger.info(f"用户 {self.user_id} 获取到验证码: {captcha_code}")
                            return captcha_code
                    except json.JSONDecodeError:
                        logger.warning(f"用户 {self.user_id} Redis数据格式错误")
                
                # 等待一段时间后继续检查
                await asyncio.sleep(5)
                
        finally:
            self.is_waiting = False
            
        return None
    
    def stop_waiting(self):
        """停止等待"""
        self.is_waiting = False


class HuifeiLoginAPI:
    """慧飞登录API接口"""
    
    def __init__(self):
        self.active_waiters: Dict[str, CaptchaWaiter] = {}
        self.login_scripts: Dict[str, DpLoginScript] = {}
        self.browser_sessions: Dict[str, tuple] = {}  # 存储浏览器会话 (chrome_page, iframe)
    
    def huifei_login(self, account: YuetuAccount) -> Dict[str, Any]:
        """
        慧飞平台登录接口
        根据不同场景返回不同的响应数据
        """
        try:
            user_id = account.id
            user_name = account.user_name
            
            logger.info(f"开始处理用户 [{user_name}] 的登录请求")
            
            # 创建登录脚本实例
            login_script = DpLoginScript(user_id, user_name, account.password)
            self.login_scripts[user_id] = login_script

            # 尝试登录
            result = self._attempt_login(login_script)
            
            if result.scenario == LoginScenario.NEED_CAPTCHA:
                # 需要验证码，启动异步等待
                response = self._handle_captcha_scenario(user_id, user_name)
            else:
                # 直接返回结果
                response = result.to_dict()
                
            return response
            
        except Exception as e:
            logger.error(f"用户 [{getattr(account, 'user_name', 'unknown')}] 登录接口处理异常: {str(e)}")
            return HuifeiLoginResponse(
                LoginScenario.LOGIN_FAILED,
                f"登录处理异常: {str(e)}"
            ).to_dict()
    
    def _attempt_login(self, login_script: DpLoginScript) -> HuifeiLoginResponse:
        """
        尝试执行登录流程
        """
        try:
            # 调用新的初始化登录方法
            ret_json = login_script.initiate_login_process()

            login_success = ret_json["login_success"]
            token = ret_json["token"]
            need_code = ret_json["need_code"]
            
            if login_success:
                # 直接登录成功
                return HuifeiLoginResponse(
                    LoginScenario.SUCCESS,
                    "登录成功",
                    {"token": token}
                )
            elif login_success == False and need_code:
                # 需要验证码，保存浏览器会话
                # self.browser_sessions[login_script.user_id] = (chrome_page, iframe)
                return HuifeiLoginResponse(
                    LoginScenario.NEED_CAPTCHA,
                    "需要验证码，请等待验证码发送"
                )
            else:
                return HuifeiLoginResponse(
                    LoginScenario.LOGIN_FAILED,
                    "登录流程异常"
                )
                    
        except Exception as e:
            logger.error(f"登录尝试失败: {str(e)}")
            return HuifeiLoginResponse(
                LoginScenario.LOGIN_FAILED,
                f"登录过程异常: {str(e)}"
            )
    
    def _needs_captcha(self, login_script: DpLoginScript) -> bool:
        """
        判断是否需要验证码
        这里需要根据实际的登录脚本逻辑来判断
        """
        # 模拟判断逻辑
        # 实际应该检查页面元素或状态
        return True  # 假设都需要验证码用于演示
    
    def _handle_captcha_scenario(self, user_id: str, user_name: str) -> Dict[str, Any]:
        """
        处理需要验证码的场景
        """
        try:
            # 构造Redis key
            redis_key = f"dp_login::huifei::{user_id}"
            
            # 检查是否存在浏览器会话
            if user_id not in self.browser_sessions:
                return HuifeiLoginResponse(
                    LoginScenario.LOGIN_FAILED,
                    "未找到有效的浏览器会话"
                ).to_dict()
            
            chrome_page, iframe = self.browser_sessions[user_id]
            login_script = self.login_scripts[user_id]
            
            # 发送验证码请求
            if not login_script.send_captcha_request(iframe):
                return HuifeiLoginResponse(
                    LoginScenario.LOGIN_FAILED,
                    "验证码发送失败"
                ).to_dict()
            
            # 创建验证码等待器
            waiter = CaptchaWaiter(user_id, redis_key)
            self.active_waiters[user_id] = waiter
            
            # 异步启动验证码等待任务
            self._start_captcha_waiting(user_id, waiter,iframe)
            
            # 立即返回验证码发送成功的响应
            return HuifeiLoginResponse(
                LoginScenario.CAPTCHA_SENT,
                "验证码已发送，请等待接收验证码",
                {
                    "user_id": user_id,
                    "user_name": user_name,
                    "redis_key": redis_key,
                    "wait_timeout": 300  # 等待超时时间(秒)
                }
            ).to_dict()
            
        except Exception as e:
            logger.error(f"处理验证码场景失败: {str(e)}")
            return HuifeiLoginResponse(
                LoginScenario.LOGIN_FAILED,
                f"验证码处理失败: {str(e)}"
            ).to_dict()
    
    def _start_captcha_waiting(self, user_id: str, waiter: CaptchaWaiter,iframe: Any):
        """
        启动异步验证码等待任务
        """
        def wait_task():
            try:
                # 在新线程中运行异步任务
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                
                async def async_wait():
                    captcha_code = await waiter.wait_for_captcha()
                    if captcha_code:
                        # 验证码获取成功，可以继续登录流程
                        logger.info(f"用户 {user_id} 验证码获取成功: {captcha_code}")
                        # 触发后续的登录步骤
                        self._continue_login_process(user_id, captcha_code,iframe)
                    else:
                        logger.warning(f"用户 {user_id} 未获取到验证码")
                        # 清理浏览器资源
                        if user_id in self.login_scripts:
                            self.login_scripts[user_id].browser_manager.close_browser()
                        
                loop.run_until_complete(async_wait())
                loop.close()
                
            except Exception as e:
                logger.error(f"验证码等待任务异常: {str(e)}")
            finally:
                # 清理等待器和会话
                if user_id in self.active_waiters:
                    del self.active_waiters[user_id]
                if user_id in self.browser_sessions:
                    del self.browser_sessions[user_id]
        
        # 启动后台线程
        thread = threading.Thread(target=wait_task, daemon=True)
        thread.start()
        logger.info(f"为用户 {user_id} 启动验证码等待任务")
    
    def _continue_login_process(self, user_id: str, captcha_code: str, iframe: Any):
        """
        继续登录流程（获取验证码后）
        """
        try:
            if user_id in self.login_scripts:
                login_script = self.login_scripts[user_id]
                
                # 提交验证码
                if login_script.submit_captcha(iframe, captcha_code):
                    # 完成登录流程
                    token = login_script.finalize_login(user_id)
                    if token:
                        logger.info(f"用户 {user_id} 使用验证码 {captcha_code} 登录成功")
                        # 更新数据库中的token
                        updateTokenById(user_id, token)
                    else:
                        logger.warning(f"用户 {user_id} 验证码验证失败")
                else:
                    logger.error(f"用户 {user_id} 提交验证码失败")
                    login_script.browser_manager.close_browser()
            
        except Exception as e:
            logger.error(f"继续登录流程失败: {str(e)}")
            # 确保浏览器被关闭
            if user_id in self.login_scripts:
                self.login_scripts[user_id].browser_manager.close_browser()
    
    def cancel_captcha_waiting(self, user_id: str) -> Dict[str, Any]:
        """
        取消验证码等待
        """
        try:
            # 停止验证码等待
            if user_id in self.active_waiters:
                waiter = self.active_waiters[user_id]
                waiter.stop_waiting()
                del self.active_waiters[user_id]
                
            # 关闭浏览器
            if user_id in self.login_scripts:
                self.login_scripts[user_id].browser_manager.close_browser()
                del self.login_scripts[user_id]
                
            # 清理会话
            if user_id in self.browser_sessions:
                del self.browser_sessions[user_id]
                
            logger.info(f"用户 {user_id} 的验证码等待已取消")
            
            return {
                "success": True,
                "message": "验证码等待已取消"
            }
                
        except Exception as e:
            logger.error(f"取消验证码等待失败: {str(e)}")
            return {
                "success": False,
                "message": f"取消失败: {str(e)}"
            }
    
    def get_waiting_status(self, user_id: str) -> Dict[str, Any]:
        """
        获取验证码等待状态
        """
        try:
            is_waiting = user_id in self.active_waiters
            return {
                "user_id": user_id,
                "is_waiting": is_waiting,
                "message": "正在等待验证码" if is_waiting else "未在等待验证码"
            }
        except Exception as e:
            logger.error(f"获取等待状态失败: {str(e)}")
            return {
                "user_id": user_id,
                "is_waiting": False,
                "message": f"查询失败: {str(e)}"
            }


# 全局API实例
huifei_api = HuifeiLoginAPI()


def huifei_login_api(account: YuetuAccount) -> Dict[str, Any]:
    """
    慧飞登录API入口函数
    """
    return huifei_api.huifei_login(account)


def cancel_captcha_waiting_api(user_id: str) -> Dict[str, Any]:
    """
    取消验证码等待API
    """
    return huifei_api.cancel_captcha_waiting(user_id)


def get_waiting_status_api(user_id: str) -> Dict[str, Any]:
    """
    获取等待状态API
    """
    return huifei_api.get_waiting_status(user_id)