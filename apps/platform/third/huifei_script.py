import json
import os
import random
import time
from datetime import datetime
from typing import Optional, Any

from DrissionPage import ChromiumPage

from apps.dao.yuetu_account_dao import get_accounts_by_platform, updateTokenById
from apps.utils.browser_manager import BrowserManager
from apps.utils.exception_utils import (
    VerifyCodeSendError,
    VerifyCodeGetError,
    VerifyCodeCheckError,
    SubmitError
)
from apps.utils.exceptions import GeneralError, NeedDingtalkFailError
from apps.utils.loggings import web_app_log as logger
from apps.utils.redis_util import RedisClient


class CustomJSONEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, set):
            return list(obj)
        elif isinstance(obj, datetime):
            return obj.isoformat()
        return super().default(obj)


class HuifeiBrowserManager:
    """慧飞专用浏览器管理器，使用项目中的BrowserManager"""

    def __init__(self, user_id: str, user_name: str):
        self.user_id = user_id
        self.user_name = user_name
        self.browser_manager: Optional[BrowserManager] = None
        self.chrome_page: Optional[ChromiumPage] = None

    @property
    def is_active(self) -> bool:
        """检查浏览器是否处于活动状态"""
        return self.chrome_page is not None

    def __enter__(self):
        """上下文管理器入口"""
        return self.create_browser()

    def __exit__(self, exc_type, exc_val, exc_tb):
        """上下文管理器出口，确保浏览器关闭"""
        self.close_browser()

    def _get_random_port(self) -> int:
        """获取随机端口"""
        # 避免使用常见端口范围
        return random.randint(10000, 60000)

    def create_browser(self) -> ChromiumPage:
        """创建浏览器实例"""
        try:
            port = self._get_random_port()
            logger.info(f"账户 [{self.user_name}] 使用端口 {port} 启动浏览器")

            # 使用项目中的BrowserManager创建浏览器
            self.browser_manager = BrowserManager(local_port=port)
            self.chrome_page = self.browser_manager.__enter__()

            logger.info(f"账户 [{self.user_name}] 浏览器创建成功")
            return self.chrome_page

        except Exception as e:
            logger.error(f"账户 [{self.user_name}] 创建浏览器失败: {str(e)}")
            raise GeneralError(f"浏览器创建失败: {str(e)}")

    def close_browser(self):
        """关闭浏览器实例"""
        try:
            if self.browser_manager:
                self.browser_manager.__exit__(None, None, None)
                logger.info(f"账户 [{self.user_name}] 浏览器已关闭")
        except Exception as e:
            logger.error(f"账户 [{self.user_name}] 关闭浏览器时出错: {str(e)}")
        finally:
            self.browser_manager = None
            self.chrome_page = None


class DpLoginScript(object):
    URL = "https://saas2.flight.fliggy.com/user/login?redirect=https%3A%2F%2Fsaas2.flight.fliggy.com#/web/intl-policy/normal"
    TIME_OUT = 20

    def __init__(self, user_id: str, user_name: str, password: str):
        self.user_id = user_id
        self.user_name = user_name
        self.password = password
        self.browser_manager = HuifeiBrowserManager(user_id, user_name)
        self.redis_client = RedisClient.instance(6)
        self.redis_key = f"dp_login::huifei::{user_id}"
        self.page = self.browser_manager.create_browser()

    def loadLoginPage(self) -> Optional[str]:
        """加载登录页面并执行登录流程"""
        try:
            with self.browser_manager as self.page:
                logger.info(f"账户 [{self.user_name}] 开始登录流程")

                # 访问登录页面
                self.page.get(DpLoginScript.URL, timeout=self.TIME_OUT)
                logger.info(f"账户 [{self.user_name}] 页面加载完成")

                # 检查是否已经登录
                if self._check_already_logged_in():
                    return self._extract_cookies()

                # 执行登录流程
                return self._execute_login_flow()

        except Exception as e:
            logger.error(f"账户 [{self.user_name}] 登录过程中发生错误: {str(e)}")
            # 登录过程异常时截图保存
            if self.page:
                self._save_screenshot("login_process_error")
            raise GeneralError(f"登录失败: {str(e)}")

    def force_show_slider(self):
        """强制显示滑块容器"""
        self.page.run_js('''
            var ncContainer = document.getElementById('nocaptcha-password');
            if (ncContainer) {
                ncContainer.style.display = 'block';
                ncContainer.style.visibility = 'visible';
                ncContainer.style.opacity = '1';
                ncContainer.style.height = 'auto';
                ncContainer.style.width = '100%';
            }
        ''')
        print("[*] 已强制显示滑块容器")

    def generate_human_track(self, distance):
        """生成仿人类滑动轨迹（ease-out 缓动）"""
        tracks = []
        current = 0
        t = 0.15
        v = 0
        mid = distance * 0.7

        while current < distance:
            if current < mid:
                a = random.uniform(2.5, 4.5)
            else:
                a = -random.uniform(1.5, 3.5)

            v0 = v
            v = v0 + a * t
            v = max(0.3, v)

            move = v0 * t + 0.5 * a * t * t
            move = max(1, int(move))

            if current + move > distance:
                move = distance - current

            current += move
            tracks.append(move)

        tracks.extend([random.choice([-1, 0, 0, 1]) for _ in range(4)])
        return tracks


    def handle_slider(self, timeout=30):
        """处理阿里云盾滑块"""
        logger.info("[*] 检测滑块中...")

        # 先强制显示滑块
        self.force_show_slider()
        time.sleep(1)

        start_time = time.time()
        slider = None

        while time.time() - start_time < timeout:
            selectors = [
                '#nc_1_n1z',
                '.nc_iconfont.btn_slide',
                '[id*="nc_"][id*="_n1z"]',
            ]

            for sel in selectors:
                try:
                    slider = self.page.ele(sel, timeout=0.3)
                    if slider:
                        # 检查尺寸
                        info = self.page.run_js('''
                            var el = arguments[0];
                            var rect = el.getBoundingClientRect();
                            return {w: rect.width, h: rect.height};
                        ''', slider)
                        if info and info['w'] > 0:
                            logger.info(f"[+] 找到滑块: {sel}, 尺寸: {info['w']}x{info['h']}")
                            break
                        else:
                            slider = None
                except:
                    pass
            if slider:
                break
            time.sleep(0.3)

        if not slider:
            logger.info("[!] 超时未找到滑块")
            return False

        # 获取滑块和轨道位置
        slider_rect = self.page.run_js('''
            var el = arguments[0];
            var rect = el.getBoundingClientRect();
            return {x: rect.left, y: rect.top, w: rect.width, h: rect.height, cx: rect.left + rect.width/2, cy: rect.top + rect.height/2};
        ''', slider)

        # 获取轨道宽度（使用 nc_scale 或 nc_wrapper）
        track_width = self.page.run_js('''
            var track = document.getElementById('nc_1_n1t') || document.getElementById('nc_1_wrapper');
            if (track) {
                var rect = track.getBoundingClientRect();
                return rect.width;
            }
            return 293; // 默认宽度
        ''')

        if not track_width or track_width == 0:
            track_width = 293

        # 滑动距离（85%-95%）
        slide_distance = int(track_width * random.uniform(0.85, 0.95))
        logger.info(f"[*] 轨道: {track_width}px, 滑动: {slide_distance}px")

        start_x = slider_rect['cx']
        start_y = slider_rect['cy']

        try:
            # 使用 DrissionPage 的 actions 进行拖拽
            # 先移动到滑块位置
            self.page.actions.move_to(slider)
            time.sleep(random.uniform(0.1, 0.2))

            # 按住
            self.page.actions.hold()
            time.sleep(random.uniform(0.05, 0.1))

            # 分段移动
            track_list = self.generate_human_track(slide_distance)
            current_x = start_x

            for i, move in enumerate(track_list):
                current_x += move
                y_offset = random.uniform(-1, 1)
                self.page.actions.move(start_x + move, y_offset)

                # 动态延迟
                progress = i / len(track_list)
                if progress < 0.2 or progress > 0.8:
                    delay = random.uniform(0.01, 0.025)
                else:
                    delay = random.uniform(0.003, 0.01)
                time.sleep(delay)

            time.sleep(random.uniform(0.05, 0.1))

            # 释放
            self.page.actions.release()
            logger.info("[*] 滑动完成，等待验证...")

            time.sleep(2)

            # 检查结果
            try:
                error = self.page.ele('.nc-result-error', timeout=1)
                if error:
                    logger.info("[!] 滑块验证失败")
                    return False
            except:
                pass

            logger.info("[+] 滑块验证通过")
            return True

        except Exception as e:
            logger.info(f"[!] 滑动出错: {e}")
            return False

    def initiate_login_process(self):
        """初始化登录流程，返回(是否需要验证码, chrome_page, iframe)"""
        try:
            ret_json = {"login_success":False,"token":"","need_code":False}

            # 访问登录页面
            self.page.get(DpLoginScript.URL, timeout=self.TIME_OUT)
            logger.info(f"账户 [{self.user_name}] 页面加载完成")

            # 检查是否已经登录
            if self._check_already_logged_in():
                token = self._extract_cookies()
                # 更新数据库中的token
                updateTokenById(self.user_id, token)
                self.browser_manager.close_browser()
                ret_json["login_success"] = True
                ret_json["token"] = token
                return ret_json

            # 输入用户名
            self._input_username()

            # 输入密码
            iframe = self._input_password()
            # 检测滑块
            slider_found = False
            for sel in ['#nc_1_n1z', '.nc_iconfont.btn_slide', '[id*="nc_"]']:
                s = self.page.ele(sel, timeout=1)
                if s:
                    slider_found = True
                    break


            if slider_found:
                logger.info("[!] 检测到滑块，开始处理...")
                for attempt in range(3):
                    logger.info(f"[*] 第 {attempt + 1} 次尝试...")
                    if self.handle_slider():
                        logger.info("[+] 滑块通过")
                        break
                    else:
                        if attempt < 2:
                            logger.info("[*] 等待 2 秒后重试...")
                            time.sleep(2)
                            # 刷新滑块
                            self.page.run_js('''
                                var refresh = document.getElementById('nc_1__btn_2');
                                if (refresh) refresh.click();
                            ''')
                            time.sleep(1)
            else:
                logger.info("[+] 未检测到滑块")

            # 点击登录按钮
            iframe.ele("tag=button@@class:password-login").click()
            logger.info(f"账户 [{self.user_name}] 已点击登录按钮")
            time.sleep(2)

            # 检查是否登录成功
            if self._check_already_logged_in():
                token = self._extract_cookies() + ";LOGIN_MODE=uic"
                self._save_login_status(True)
                # 更新数据库中的token
                updateTokenById(self.user_id, token)
                logger.info(f"账户 [{self.user_name}] 登录成功，token已更新到数据库")
                self.browser_manager.close_browser()
                ret_json["login_success"] = True
                ret_json["token"] = token
                return ret_json

            # 检查是否需要验证码
            try:
                get_code_button = iframe.ele('#J_GetCode', timeout=3)
                logger.info(f"账户 [{self.user_name}] 检查验证码按钮: {'找到' if get_code_button else '未找到'}")
                if get_code_button:
                    ret_json["login_success"] = False
                    ret_json["need_code"] = True
                    return ret_json
                else:
                    logger.warning(f"账户 [{self.user_name}] 未找到验证码按钮，可能是登录失败")
                    # 登录失败时截图保存
                    self._save_screenshot("login_failed_no_captcha")
                    self.browser_manager.close_browser()
                    ret_json["login_success"] = False
                    ret_json["need_code"] = False
                    return ret_json

            except Exception as e:
                logger.error(f"账户 [{self.user_name}] 检查验证码按钮时出错: {str(e)}")
                # 异常时截图保存
                self._save_screenshot("captcha_check_error")
                self.browser_manager.close_browser()
                ret_json["login_success"] = False
                ret_json["need_code"] = False
                return ret_json

        except Exception as e:
            logger.error(f"账户 [{self.user_name}] 初始化登录流程失败: {str(e)}")
            # 失败时截图保存
            if self.page:
                self._save_screenshot("init_login_process_error")
            self.browser_manager.close_browser()
            raise GeneralError(f"登录初始化失败: {str(e)}")

    def send_captcha_request(self, iframe: Any) -> bool:
        """发送验证码请求"""
        try:
            get_code_button = iframe.ele('#J_GetCode', timeout=3)
            if get_code_button:
                iframe.ele('#J_GetCode').click()
                logger.info(f"账户 [{self.user_name}] 点击获取验证码")
                return True
            else:
                logger.warning(f"账户 [{self.user_name}] 未找到获取验证码按钮")
                return False
        except Exception as e:
            logger.error(f"账户 [{self.user_name}] 发送验证码请求失败: {str(e)}")
            return False

    def submit_captcha(self, iframe: Any, captcha_code: str) -> bool:
        """提交验证码"""
        try:
            # 输入验证码
            iframe.ele('#J_Checkcode').clear().input(captcha_code)
            logger.info(f"账户 [{self.user_name}] 已输入验证码: {captcha_code}")
            time.sleep(1)

            # 点击提交按钮
            iframe.ele("#btn-submit").click()
            logger.info(f"账户 [{self.user_name}] 已点击提交按钮")
            time.sleep(2)
            return True
        except Exception as e:
            logger.error(f"账户 [{self.user_name}] 提交验证码失败: {str(e)}")
            return False

    def finalize_login(self, user_id) -> Optional[str]:
        """完成登录流程并获取token"""
        try:
            # 检查是否登录成功
            if self._check_already_logged_in():
                token = self._extract_cookies() + ";LOGIN_MODE=uic"
                self._save_login_status(True)
                # 更新数据库中的token
                updateTokenById(user_id, token)
                logger.info(f"账户 [{self.user_name}] 登录成功")
                return token
            else:
                self._save_login_status(False)
                logger.warning(f"账户 [{self.user_name}] 验证码验证后仍未登录成功")
                return None
        except Exception as e:
            logger.error(f"账户 [{self.user_name}] 完成登录流程失败: {str(e)}")
            self._save_login_status(False)
            return None
        finally:
            self.browser_manager.close_browser()

    def _check_already_logged_in(self) -> bool:
        """检查是否已经登录"""
        try:
            result = self.judge_show()
            logger.info(f"账户 [{self.user_name}] 登录状态检查结果: {'已登录' if result else '未登录'}")
            return result
        except Exception as e:
            logger.warning(f"账户 [{self.user_name}] 检查登录状态时出错: {str(e)}")
            return False

    def _extract_cookies(self) -> str:
        """提取cookies"""
        try:
            cookies = self.page.cookies(all_domains=True)
            cookie_str = "".join([f"{cookie.get('name')}={cookie.get('value')}; " for cookie in cookies])
            logger.info(f"账户 [{self.user_name}] 已登录，提取cookies成功")
            return cookie_str.strip()
        except Exception as e:
            logger.error(f"账户 [{self.user_name}] 提取cookies失败: {str(e)}")
            raise GeneralError(f"提取cookies失败: {str(e)}")

    def _execute_login_flow(self) -> Optional[str]:
        """执行完整的登录流程"""
        try:
            # 输入用户名
            self._input_username()

            # 输入密码
            iframe = self._input_password()

            # 尝试登录
            iframe.ele("tag=button@@class:password-login").click()
            time.sleep(2)

            # 检查是否登录成功
            if self._check_already_logged_in():
                token = self._extract_cookies() + ";LOGIN_MODE=uic"
                self._save_login_status(True)
                # 更新数据库中的token
                updateTokenById(self.user_id, token)
                return token

            # 处理验证码
            return self._handle_captcha_flow(iframe)

        except Exception as e:
            logger.error(f"账户 [{self.user_name}] 执行登录流程失败: {str(e)}")
            self._save_login_status(False)
            raise SubmitError(f"登录提交失败: {str(e)}")

    def _input_username(self):
        """输入用户名"""
        try:
            username_element = self.page.ele('#user_nick', timeout=10)
            username_element.clear().input(self.user_name)
            time.sleep(1)
            self.page.ele("#next_btn").click()
            time.sleep(1)
            logger.info(f"账户 [{self.user_name}] 用户名输入完成")
        except Exception as e:
            logger.error(f"账户 [{self.user_name}] 输入用户名失败: {str(e)}")
            raise SubmitError(f"用户名输入失败: {str(e)}")

    def _input_password(self) -> Any:
        """输入密码并返回iframe"""
        try:
            self.page.wait.ele_displayed('#alibaba-login-box', timeout=10)
            iframe = self.page.get_frame('#alibaba-login-box')
            password_element = iframe.ele('#fm-login-password', timeout=10)
            password_element.clear().input(self.password)
            time.sleep(2)
            logger.info(f"账户 [{self.user_name}] 密码输入完成")
            return iframe
        except Exception as e:
            logger.error(f"账户 [{self.user_name}] 输入密码失败: {str(e)}")
            raise SubmitError(f"密码输入失败: {str(e)}")

    def _handle_captcha_flow(self, iframe: Any) -> Optional[str]:
        """处理验证码流程"""
        try:
            # 等待并点击获取验证码按钮
            get_code_button = iframe.wait.ele_displayed('#J_GetCode', timeout=5)
            if not get_code_button:
                logger.error(f"账户 [{self.user_name}] 未找到获取验证码按钮")
                # 未找到验证码按钮时截图
                self._save_screenshot("no_captcha_button")
                raise VerifyCodeSendError("未找到获取验证码按钮")

            iframe.ele('#J_GetCode').click()
            logger.info(f"账户 [{self.user_name}] 点击获取验证码")

            # 等待并获取验证码
            captcha_code = self._wait_for_captcha()
            if not captcha_code:
                logger.error(f"账户 [{self.user_name}] 获取验证码超时")
                # 验证码超时时截图
                self._save_screenshot("captcha_timeout")
                raise VerifyCodeGetError("验证码获取超时")

            # 输入验证码
            self._input_captcha(iframe, captcha_code)

            # 检查最终登录结果
            if self._check_already_logged_in():
                self._save_login_status(True)
                return self._extract_cookies() + ";LOGIN_MODE=uic"
            else:
                logger.error(f"账户 [{self.user_name}] 验证码验证后仍未登录成功")
                # 验证码验证失败时截图
                self._save_screenshot("captcha_verify_failed")
                self._save_login_status(False)
                return None

        except Exception as e:
            logger.error(f"账户 [{self.user_name}] 验证码处理失败: {str(e)}")
            # 验证码处理异常时截图
            self._save_screenshot("captcha_process_error")
            self._save_login_status(False)
            raise VerifyCodeCheckError(f"验证码处理失败: {str(e)}")

    def _wait_for_captcha(self) -> Optional[str]:
        """等待验证码"""
        max_wait_time = 300  # 5分钟
        check_interval = 10
        elapsed_time = 0

        while elapsed_time < max_wait_time:
            try:
                redis_data = self.redis_client.get(self.redis_key)
                if redis_data and redis_data.strip() != "":
                    redis_json = json.loads(redis_data)
                    if isinstance(redis_json, str):
                        redis_json = json.loads(redis_json)
                    captcha_code = redis_json.get("verifyCode")
                    if captcha_code:
                        logger.info(f"账户 [{self.user_name}] 获取到验证码")
                        return captcha_code
            except json.JSONDecodeError:
                logger.warning(f"账户 [{self.user_name}] Redis数据格式错误")
            except Exception as e:
                logger.warning(f"账户 [{self.user_name}] 获取验证码时出错: {str(e)}")

            logger.info(f"账户 [{self.user_name}] 等待验证码...已等待 {elapsed_time} 秒")
            time.sleep(check_interval)
            elapsed_time += check_interval

        return None

    def _input_captcha(self, iframe: Any, captcha_code: str):
        """输入验证码"""
        try:
            iframe.ele('#J_Checkcode').clear().input(captcha_code)
            logger.info(f"账户 [{self.user_name}] 已输入验证码: {captcha_code}")
            time.sleep(1)
            iframe.ele("#btn-submit").click()
            logger.info(f"账户 [{self.user_name}] 已点击提交按钮")
            time.sleep(2)
        except Exception as e:
            logger.error(f"账户 [{self.user_name}] 输入验证码失败: {str(e)}")
            raise VerifyCodeCheckError(f"验证码输入失败: {str(e)}")

    def _save_screenshot(self, reason: str):
        """保存截图到指定目录"""
        try:
            # 创建截图目录（使用/tmp目录避免只读文件系统问题）
            screenshot_dir = os.path.join("/tmp", "screenshots", "huifei")
            os.makedirs(screenshot_dir, exist_ok=True)

            # 生成截图文件名
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            # 清理用户名中的特殊字符
            clean_username = self.user_name.replace(":", "_").replace("/", "_").replace("\\", "_")
            filename = f"{clean_username}_{reason}_{timestamp}.png"
            filepath = os.path.join(screenshot_dir, filename)

            # 保存截图
            self.page.get_screenshot(filepath)
            logger.info(f"账户 [{self.user_name}] 截图已保存: {filepath} (原因: {reason})")

        except Exception as e:
            logger.error(f"账户 [{self.user_name}] 保存截图失败: {str(e)}")

    def _save_login_status(self, success: bool):
        """保存登录状态到Redis"""
        try:
            status = "login_success" if success else "login_failed"
            self.redis_client.set(self.redis_key, f"{{\"status\":\"{status}\"}}", ex=300)  # 设置5分钟过期时间
            logger.info(f"账户 [{self.user_name}] 登录状态已保存: {status}")

        except Exception as e:
            logger.error(f"账户 [{self.user_name}] 保存登录状态失败: {str(e)})")

    def judge_show(self) -> bool:
        """判断是否完成登录操作"""
        try:
            info_manage_ele = self.page.ele("@text():欢迎使用飞猪慧飞平台", timeout=5)
            logger.debug(f"账户 [{self.user_name}] 查找欢迎文本元素: {'找到' if info_manage_ele else '未找到'}")
            if info_manage_ele:
                logger.info(f"账户 [{self.user_name}] 检测到登录成功页面")
                return True
            else:
                logger.debug(f"账户 [{self.user_name}] 未检测到登录成功页面")
                return False
        except Exception as e:
            logger.debug(f"账户 [{self.user_name}] 检查页面元素时出错: {str(e)}")
            return False


def login(account) -> Optional[str]:
    """
    登录阿里境内，获取token
    :param account: 账户对象
    :return: token字符串，失败返回None
    """
    try:
        user_name = account.user_name
        password = account.password
        user_id = account.id

        logger.info(f"开始登录账户: {user_name}")

        dp_login_script = DpLoginScript(user_id, user_name, password)
        token = dp_login_script.loadLoginPage()

        if token:
            logger.info(f"账户 [{user_name}] 登录成功")
        else:
            logger.warning(f"账户 [{user_name}] 登录失败")

        return token

    except GeneralError as e:
        logger.error(f"账户 [{getattr(account, 'user_name', 'unknown')}] 登录发生一般性错误: {str(e)}")
        return None
    except NeedDingtalkFailError as e:
        logger.error(f"账户 [{getattr(account, 'user_name', 'unknown')}] 登录失败需通知: {str(e)}")
        raise
    except Exception as e:
        logger.error(f"账户 [{getattr(account, 'user_name', 'unknown')}] 登录发生未知错误: {str(e)}")
        return None




def main():
    """主函数"""
    platform = "huifei"
    success_count = 0
    failed_count = 0

    try:
        logger.info(f"开始处理平台 [{platform}] 的登录任务")
        accounts = get_accounts_by_platform(platform)

        if not accounts:
            logger.warning(f"平台 [{platform}] 未找到任何账户记录")
            return

        logger.info(f"平台 [{platform}] 找到 {len(accounts)} 条账户记录")

        for i, account in enumerate(accounts, 1):
            try:
                logger.info(f"[{i}/{len(accounts)}] 开始处理账户: {account.user_name}")
                logger.info("-" * 50)

                token = login(account)
                if token:
                    success_count += 1
                    logger.info(f"账户 [{account.user_name}] 处理完成 - 成功")
                else:
                    failed_count += 1
                    logger.warning(f"账户 [{account.user_name}] 处理完成 - 失败")

            except NeedDingtalkFailError:
                failed_count += 1
                logger.error(f"账户 [{account.user_name}] 发生严重错误，需要通知")
            except Exception as e:
                failed_count += 1
                logger.error(f"账户 [{account.user_name}] 处理过程中发生异常: {str(e)}")

            # 在账户间添加短暂延迟
            if i < len(accounts):
                time.sleep(2)

        # 输出统计信息
        logger.info("=" * 50)
        logger.info(f"平台 [{platform}] 登录任务完成")
        logger.info(f"总账户数: {len(accounts)}")
        logger.info(f"成功数量: {success_count}")
        logger.info(f"失败数量: {failed_count}")
        logger.info(f"成功率: {success_count / len(accounts) * 100:.1f}%" if accounts else "成功率: 0%")

    except Exception as e:
        logger.error(f"平台 [{platform}] 执行过程中发生严重错误: {str(e)}")
        raise


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        logger.info("用户中断程序执行")
    except Exception as e:
        logger.error(f"程序执行发生致命错误: {str(e)}")
        raise
