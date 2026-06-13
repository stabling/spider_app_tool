import platform
import random
import socket
import os
import glob
import sys
import time

import requests
from DrissionPage import ChromiumPage, ChromiumOptions
import logging

from apps.common.constants import BASE_DIR

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.7204.183 Safari/537.36",
    # "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Safari/537.36",
    # "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.7204.183 Safari/537.36",
    # "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Safari/537.36",
    # "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.7204.183 Safari/537.36",
    # "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Safari/537.36"
]

linux_chrome_paths = [r"/opt/google/chrome-linux/chrome"]

window_chrome_paths = [r"fingerprint-chromium\ungoogled-chromium_139.0.7258.154-1.1_windows_x64\chrome.exe"]

logger = logging.getLogger(__name__)


class BrowserManager:

    def __init__(self, goto_url=None, session_manager=None, logging=None, local_port=None):
        if logging is not None:
            global logger
            logger = logging
        self.options = self.get_browser_options(local_port)
        self.browser = None
        self.session_manager = session_manager
        self.goto_url = goto_url

    def __enter__(self):
        self.browser = ChromiumPage(self.options)

        # 注入JavaScript代码隐藏webdriver属性和其他自动化特征
        """
        """

        stealth_js = """

        // 保存原始函数
        Element.prototype.originScrollIntoViewIfNeeded = Element.prototype.scrollIntoViewIfNeeded;
        window.record2 = 0;
        Element.prototype.scrollIntoViewIfNeeded = function(){
            window.record2++;
            return this.originScrollIntoViewIfNeeded(...arguments);
        };

        // 隐藏webdriver属性
        Object.defineProperty(navigator, 'webdriver', {
            get: () => undefined
        });

        // 伪装chrome属性
        if (navigator.webdriver === undefined) {
            delete navigator.__proto__.webdriver;
        }

        // 伪装plugins和mimeTypes
        function mockPlugins() {
            const plugins = [
                {
                    name: "Chrome PDF Plugin",
                    filename: "internal-pdf-viewer",
                    description: "Portable Document Format"
                },
                {
                    name: "Chrome PDF Viewer",
                    filename: "mhjfbmdgcfjbbpaeojofohoefgiehjai",
                    description: ""
                },
                {
                    name: "Native Client",
                    filename: "internal-nacl-plugin",
                    description: ""
                }
            ];

            Object.defineProperty(navigator, 'plugins', {
                get: () => ({
                    length: plugins.length,
                    item: (index) => plugins[index],
                    namedItem: (name) => plugins.find(p => p.name === name) || null,
                    [Symbol.iterator]: function* () {
                        for (let plugin of plugins) yield plugin;
                    }
                })
            });

            const mimeTypes = [
                { type: "application/pdf", suffixes: "pdf", description: "Portable Document Format" },
                { type: "text/pdf", suffixes: "pdf", description: "Portable Document Format" }
            ];

            Object.defineProperty(navigator, 'mimeTypes', {
                get: () => ({
                    length: mimeTypes.length,
                    item: (index) => mimeTypes[index],
                    namedItem: (name) => mimeTypes.find(m => m.type === name) || null,
                    [Symbol.iterator]: function* () {
                        for (let mimeType of mimeTypes) yield mimeType;
                    }
                })
            });
        }

        mockPlugins();

        // 重写getComputedStyle以避免被检测
        window.originalGetComputedStyle = window.getComputedStyle;
        window.getComputedStyle = function(element, pseudoElt) {
            // 检查是否是DrissionPage相关的调用
            const stack = new Error().stack;
            if (stack && stack.includes('dp')) {
                // 如果是DrissionPage的调用，使用原始方法
                return window.originalGetComputedStyle(element, pseudoElt);
            }
            // 其他情况正常返回
            return window.originalGetComputedStyle(element, pseudoElt);
        };

        // ✅ 优化6: 添加权限对象伪装
        Object.defineProperty(navigator, 'permissions', {
            get: () => ({
                query: async (descriptor) => {
                    return { state: 'granted', onchange: null };
                }
            })
        });

        // ✅ 优化6: Canvas指纹混淆
        const originalToDataURL = HTMLCanvasElement.prototype.toDataURL;
        const originalGetImageData = CanvasRenderingContext2D.prototype.getImageData;
        HTMLCanvasElement.prototype.toDataURL = function(type) {
            const context = this.getContext('2d');
            if (context) {
                const noise = Math.random() * 0.001;
                context.fillRect = new Proxy(context.fillRect, {
                    apply: function(target, thisArg, argumentsList) {
                        argumentsList[0] += noise;
                        argumentsList[1] += noise;
                        return target.apply(thisArg, argumentsList);
                    }
                });
            }
            return originalToDataURL.apply(this, arguments);
        };

        // ✅ 优化6: WebGL指纹混淆
        const getParameter = WebGLRenderingContext.prototype.getParameter;
        WebGLRenderingContext.prototype.getParameter = function(parameter) {
            if (parameter === this.VENDOR || parameter === this.RENDERER) {
                const noise = Math.random() * 0.01;
                const original = getParameter.apply(this, arguments);
                return original;
            }
            return getParameter.apply(this, arguments);
        };

        // ✅ 优化6: Chrome对象伪装
        if (!window.chrome) {
            window.chrome = {};
        }
        if (!window.chrome.runtime) {
            window.chrome.runtime = {};
        }
        """
        self.browser.run_js(stealth_js)

        ##随机窗口大小
        # 生成随机的窗口大小
        random_width = random.randint(1280, 1920)  # 宽度在800到1200像素之间
        random_height = random.randint(900, 1080)  # 高度在600到900像素之间
        self.browser.set.window.size(random_width, random_height)
        # 生成随机的窗口位置
        random_x = random.randint(0, 500)  # X坐标在0到500之间
        random_y = random.randint(0, 300)  # Y坐标在0到300之间
        ##随机x,y位置
        self.browser.set.window.location(random_x, random_y)
        if self.goto_url is not None:
            logger.debug(f"开始访问页面：{self.goto_url}")
            self.browser.get(self.goto_url, timeout=30)
            logger.debug(f"访问页面成功！！")
        return self.browser

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.browser:
            # 保存会话状态
            if self.session_manager:
                self.session_manager.save_storage(self.browser)
            # 不关闭浏览器
            self.browser.quit()


    def resolve_browser_path(self, pattern):
        """解析浏览器路径，处理相对路径和通配符"""
        # 处理相对路径
        if not os.path.isabs(pattern):
            pattern = os.path.join(BASE_DIR, pattern)

        # 处理通配符
        matches = glob.glob(pattern)
        if matches:
            # 如果有多个匹配项，选择最新的
            return max(matches, key=os.path.getmtime)
        else:
            # 如果没有匹配项，返回原始路径
            return pattern

    def is_port_in_use(self, port):
        """检查端口是否被占用"""
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(('localhost', port))
                return False
            except OSError:
                return True

    def get_browser_options(self, local_port):
        proxy_server = ""

        if local_port is not None:
            co = ChromiumOptions().set_local_port(str(local_port))
        else:
            co = ChromiumOptions().auto_port()
            auto_port = co._auto_port
            logger.info(f"使用随机端口：{auto_port}")

        random_str = random.randint(1000000, 99999999999)
        user_agent = random.choice(USER_AGENTS)

        if platform.system().lower() == 'windows':
            # co.headless(True)
            browser_index = random.randint(0, len(window_chrome_paths) - 1)
            browser_path = window_chrome_paths[browser_index]
            # 解析浏览器路径，处理相对路径和通配符
            resolved_browser_path = self.resolve_browser_path(browser_path)
            co.set_browser_path(resolved_browser_path)
            co.clear_flags()
            co.clear_flags_in_file()
            # 添加反检测参数
            co.set_argument('--disable-blink-features=AutomationControlled')
            co.set_argument('--no-first-run')
            co.set_argument('--disable-extensions')
            co.set_argument('--disable-plugins')
            co.set_argument('--disable-plugins-discovery')
            co.set_argument('--disable-web-security')
            co.set_argument('--allow-running-insecure-content')
            co.set_user_agent(user_agent)
            if local_port is not None:
                co.set_argument(f"--remote-debugging-port={local_port}")

        else:
            co.headless(True)
            browser_path = random.choice(linux_chrome_paths)
            # 解析浏览器路径，处理相对路径和通配符
            resolved_browser_path = self.resolve_browser_path(browser_path)
            co.set_browser_path(resolved_browser_path)
            logger.info(f"使用浏览器路径：{resolved_browser_path}")
            # 添加反检测参数
            # co.set_argument('--disable-blink-features=AutomationControlled')
            # co.set_argument('--no-first-run')
            # co.set_argument('--disable-extensions')
            # co.set_argument('--disable-plugins')
            # co.set_argument('--disable-plugins-discovery')
            # co.set_argument('--disable-web-security')
            # co.set_argument('--allow-running-insecure-content')
            # co.set_argument('--disable-features=TranslateUI')
            # co.set_argument('--disable-ipc-flooding-protection')
            # co.set_argument('--disable-background-timer-throttling')
            # co.set_argument('--disable-backgrounding-occluded-windows')
            # co.set_argument('--disable-renderer-backgrounding')
            # 设置User-Agent
            # co.set_user_agent(user_agent)
            co.set_argument('--headless=new')  # 无界面系统必须
            co.set_argument('--no-sandbox')
            co.set_argument("--disable-gpu")
            co.set_argument("--window-size=1920,1080")
            co.set_argument('--disable-dev-shm-usage')  # 防止内存不足
            # 添加用户数据目录避免冲突
            # co.set_argument('--user-data-dir=/tmp/chrome-user-data')
        logger.info(
            f"随机指纹：{random_str},代理：{proxy_server},是否自动浏览器端口：{co.is_auto_port}, User-Agent: {user_agent}")
        return co


    def drag_mouse_to_target(self, tab, start_element, slider_offset):
        """
        模拟人类鼠标拖动，添加轨迹以防止被风控检测

        Args:
            tab: 浏览器标签页对象
        """
        import math

        if start_element:
            # logger.info(f"已经移动到元素：{start_element}的位置！")
            tab.actions.move_to(start_element)

        # 获取当前鼠标位置（简化处理，实际可能需要通过JS获取）
        current_x = tab.actions.curr_x
        current_y = tab.actions.curr_y

        # 确定结束为位置
        target_x = current_x + slider_offset
        target_y = current_y + random.randint(-5, 5)

        # 计算距离
        distance = math.sqrt((target_x - current_x) ** 2 + (target_y - current_y) ** 2)

        # 根据距离确定步数（进一步减少步数以提高效率）
        steps = max(3, min(15, int(distance / random.randint(20, 40))))

        # 生成移动路径上的点

        points = []
        for i in range(steps + 1):
            t = i / steps
            # 添加随机扰动以模拟人类不规则移动
            random_x = random.randint(-5, 5)
            random_y = random.randint(-5, 5)

            # 使用缓动函数使移动更自然
            # 随机选择不同的缓动函数
            ease_type = random.choice(["ease_out", "ease_in_out", "linear"])
            if ease_type == "ease_out":
                ease_t = 1 - math.pow(1 - t, 2)  # easeOutQuad
            elif ease_type == "ease_in_out":
                ease_t = t < 0.5 and 2 * t * t or 1 - math.pow(-2 * t + 2, 2) / 2  # easeInOutQuad
            else:  # linear
                ease_t = t

            # 正确计算路径点：从当前位置到目标位置的插值，加上随机扰动
            x = int(current_x + (target_x - current_x) * ease_t + random_x)
            y = int(current_y + (target_y - current_y) * ease_t + random_y)
            points.append((x, y))

        # 执行移动
        actions = tab.actions
        # 按住鼠标左键
        actions.hold()
        for i, (x, y) in enumerate(points):
            curr_x = actions.curr_x
            curr_y = actions.curr_y
            ##目标位置减去当前坐标，就是移动的相对坐标
            move_x = x - curr_x
            move_y = y - curr_y
            actions.move(move_x, move_y, duration=random.uniform(0.5, 1.0))
            # logger.info(f"第:{i}次,移动的相对位置: {move_x}, {move_y},移动后的位置：{curr_x}, {curr_y}")
            # 根据路径点的位置调整延迟，开始和结束较慢，中间较快
            if i < len(points) * 0.2 or i > len(points) * 0.8:
                # 起始和结束阶段较慢
                time.sleep(random.uniform(1, 1.5))
            else:
                # 中间阶段较快
                time.sleep(random.uniform(0.1, 0.5))

        # 释放鼠标左键
        actions.release()
        return actions
