"""
飞猪登录自动化 - 阿里滑块自动处理
流程：直接导航到淘宝登录页 → 输入密码 → 强制显示滑块 → 滑动滑块 → 登录
"""

from DrissionPage import ChromiumPage, ChromiumOptions
import time
import random


class FliggyLogin:
    def __init__(self):
        self.page = None

    def start_browser(self):
        """启动浏览器"""
        co = ChromiumOptions()
        co.set_argument('--no-sandbox')
        co.set_argument('--disable-blink-features=AutomationControlled')
        co.set_argument('--window-size=1920,1080')

        self.page = ChromiumPage(co)

        # 反检测
        self.page.run_js('''
            Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
        ''')
        print("[*] 浏览器已启动")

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

    def handle_slider(self, timeout=30):
        """处理阿里云盾滑块"""
        print("[*] 检测滑块中...")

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
                            print(f"[+] 找到滑块: {sel}, 尺寸: {info['w']}x{info['h']}")
                            break
                        else:
                            slider = None
                except:
                    pass
            if slider:
                break
            time.sleep(0.3)

        if not slider:
            print("[!] 超时未找到滑块")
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
        print(f"[*] 轨道: {track_width}px, 滑动: {slide_distance}px")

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
            print("[*] 滑动完成，等待验证...")

            time.sleep(2)

            # 检查结果
            try:
                error = self.page.ele('.nc-result-error', timeout=1)
                if error:
                    print("[!] 滑块验证失败")
                    return False
            except:
                pass

            print("[+] 滑块验证通过")
            return True

        except Exception as e:
            print(f"[!] 滑动出错: {e}")
            import traceback
            traceback.print_exc()
            try:
                self.page.actions.release()
            except:
                pass
            return False

    def login(self, username, password):
        """主登录流程"""
        try:
            self.start_browser()

            # 直接导航到淘宝登录页面
            url = "https://havanalogin.taobao.com/mini_login.htm?lang=zh_CN&appName=taobao&appEntrance=fliggy_ebk&styleType=vertical&bizParams=&notLoadSsoView=true&notKeepLogin=false&isMobile=false&loginId=" + username + "&disableLoginIdInput=true&cssUrl=https%3A%2F%2Fg.alicdn.com%2Ftrip%2Fhotel-ebk-login%2F1.0.4%2Flogin.css&redirectType=topRedirect&returnUrl=https://saas.flight.fliggy.com/common/index"
            self.page.get(url)
            print(f"[*] 已打开淘宝登录页")
            print(f"[*] 账号: {username}")

            # 等待页面加载
            time.sleep(3)

            # ========== 输入密码 ==========
            print("[*] 输入密码...")
            password_input = self.page.ele('#fm-login-password', timeout=5)
            if not password_input:
                print("[!] 找不到密码输入框")
                return False

            password_input.click()
            time.sleep(0.1)

            # 清空并输入密码
            password_input.clear()
            time.sleep(0.1)
            for char in password:
                password_input.input(char)
                time.sleep(random.uniform(0.05, 0.12))

            time.sleep(0.5)
            print("[+] 密码已输入")

            # ========== 处理滑块 ==========
            time.sleep(1)

            # 检测滑块
            slider_found = False
            for sel in ['#nc_1_n1z', '.nc_iconfont.btn_slide', '[id*="nc_"]']:
                try:
                    s = self.page.ele(sel, timeout=1)
                    if s:
                        slider_found = True
                        break
                except:
                    pass

            if slider_found:
                print("[!] 检测到滑块，开始处理...")
                for attempt in range(3):
                    print(f"[*] 第 {attempt + 1} 次尝试...")
                    if self.handle_slider():
                        print("[+] 滑块通过")
                        break
                    else:
                        if attempt < 2:
                            print("[*] 等待 2 秒后重试...")
                            time.sleep(2)
                            # 刷新滑块
                            self.page.run_js('''
                                var refresh = document.getElementById('nc_1__btn_2');
                                if (refresh) refresh.click();
                            ''')
                            time.sleep(1)
            else:
                print("[+] 未检测到滑块")

            # ========== 点击登录 ==========
            time.sleep(1)
            print("[*] 点击登录...")

            login_btn = self.page.ele('.fm-button.fm-submit', timeout=3)
            if login_btn:
                login_btn.click()
            else:
                login_btn = self.page.ele('button[type="submit"]', timeout=2)
                if login_btn:
                    login_btn.click()
                else:
                    print("[!] 找不到登录按钮")
                    return False

            # ========== 等待登录结果 ==========
            print("[*] 等待登录结果...")
            time.sleep(5)

            current_url = self.page.url
            print(f"[*] 当前页面: {current_url}")

            if 'login' not in current_url.lower():
                print("[+] 登录成功！")
                cookies = self.page.cookies()
                print(f"[*] 获取 {len(cookies)} 个 cookies")

                # 保存 cookies 到文件
                import json
                import os
                config_dir = 'D:\\nixian\\config'
                os.makedirs(config_dir, exist_ok=True)
                cookie_file = os.path.join(config_dir, 'fliggy_cookies.json')
                with open(cookie_file, 'w', encoding='utf-8') as f:
                    json.dump(cookies, f, ensure_ascii=False, indent=2)
                print(f"[*] Cookies 已保存到: {cookie_file}")

                return True
            else:
                # 检查是否有错误信息
                try:
                    error_msg = self.page.ele('.login-error-msg', timeout=2)
                    if error_msg and error_msg.text:
                        print(f"[!] 登录失败: {error_msg.text}")
                except:
                    pass
                print("[!] 登录可能失败，请检查账号密码")
                return False

        except Exception as e:
            print(f"[!] 登录出错: {e}")
            import traceback
            traceback.print_exc()
            return False
        finally:
            print("\n按 Enter 关闭浏览器...")
            input()
            self.page.quit()


if __name__ == "__main__":
    print("=" * 50)
    print("飞猪 SaaS 登录自动化")
    print("=" * 50)
    print()
    print("流程：直接打开淘宝登录页 → 输入密码 → 滑动滑块 → 登录")
    print()

    username = input("请输入账号: ").strip()
    password = input("请输入密码: ").strip()

    if not username or not password:
        print("[!] 账号密码不能为空")
        exit(1)

    bot = FliggyLogin()
    bot.login(username, password)
