import json
from apps.utils.loggings import web_app_log as logging
import os
import tempfile
import urllib.parse
from DrissionPage.errors import BrowserConnectError
from DrissionPage import Chromium, ChromiumOptions

from apps.common.constants import BASE_DIR

FLARESOLVERR_VERSION = None
PLATFORM_VERSION = None
CHROME_EXE_PATH = ""
CHROME_MAJOR_VERSION = None
USER_AGENT = None
XVFB_DISPLAY = None


def get_config_log_html() -> bool:
    return os.environ.get('LOG_HTML', 'false').lower() == 'true'


def get_config_headless() -> bool:
    return os.environ.get('HEADLESS', 'true').lower() == 'true'



def get_current_platform() -> str:
    global PLATFORM_VERSION
    if PLATFORM_VERSION is not None:
        return PLATFORM_VERSION
    PLATFORM_VERSION = os.name
    return PLATFORM_VERSION


def create_proxy_extension(proxy: dict) -> str:
    parsed_url = urllib.parse.urlparse(proxy['url'])
    scheme = parsed_url.scheme
    host = parsed_url.hostname
    port = parsed_url.port
    username = proxy['username']
    password = proxy['password']
    ###扩展程序的 manifest.json 文件版本问题。Chrome 已经不再支持 Manifest V2，需要使用 Manifest V3
    manifest_json = """
      {
    "manifest_version": 3,
    "name": "Proxy Manager",
    "version": "2.0",
    "permissions": [
        "proxy",
        "webRequest",
        "webRequestAuthProvider"
    ],
    "host_permissions": [
        "<all_urls>"
    ],
    "background": {
        "service_worker": "background.js",
        "type": "module"
    }
}
    """

    background_js = """
    // 设置代理配置
    var config = {
        mode: "fixed_servers",
        rules: {
            singleProxy: {
                scheme: "%s",
                host: "%s",
                port: parseInt(%s)
            },
            bypassList: ["localhost"]
        }
    };

    // 设置代理
    chrome.proxy.settings.set(
        {value: config, scope: "regular"},
        function() {
            if (chrome.runtime.lastError) {
                console.error("代理设置错误:", chrome.runtime.lastError.message);
            } else {
                console.log("代理设置成功");
            }
        }
    );

    // 认证回调函数
    function callbackFn(details) {
        console.log("认证请求被触发:", details.url);
        return {
            authCredentials: {
                username: "%s",
                password: "%s"
            }
        };
    }

    // 添加认证监听器 - 修改了API使用方式
    chrome.webRequest.onAuthRequired.addListener(
        callbackFn,
        {urls: ["<all_urls>"]},
        ["blocking"]
    );
    """ % (
        scheme,
        host,
        port,
        username,
        password
    )

    ##window环境下创建临时目录。返回的路径是短路径，并且文件经常被删除。 改为在C:\\yuetu\\extension_dir目录下创建临时文件
    proxy_extension_dir = tempfile.mkdtemp()
    # 返回完整路径
    # ull_path = os.path.realpath(proxy_extension_dir)
    ##
    # proxy_dir = ''.join(random.choices(string.ascii_lowercase, k=32))
    # proxy_extension_dir = 'C:\\yuetu\\extension_dir\\' + proxy_dir
    # os.mkdir(proxy_extension_dir)

    with open(os.path.join(proxy_extension_dir, "manifest.json"), "w") as f:
        f.write(manifest_json)

    with open(os.path.join(proxy_extension_dir, "background.js"), "w") as f:
        f.write(background_js)

    return proxy_extension_dir


def get_webdriver(proxy: dict = None) -> Chromium:
    global USER_AGENT
    logging.debug('Launching web browser...')

    options = ChromiumOptions()
    options.set_browser_path(CHROME_EXE_PATH)
    # options.set_argument('--window-size=1920,1080')
    # options.set_argument('--disable-search-engine-choice-screen')
    # options.set_argument('--disable-setuid-sandbox')
    # options.set_argument('--disable-dev-shm-usage')
    # options.set_argument('--no-zygote')
    # options.set_argument('--ignore-certificate-errors')
    # options.set_argument('--ignore-ssl-errors')
    ##无头模式
    # options.headless(True)

    # 反检测配置
    args = [
        '--no-sandbox',
        '--disable-gpu'
        '--disable-dev-shm-usage',
        # '--disable-blink-features=AutomationControlled',
        # '--disable-automation',
        # '--disable-web-security',
        '--allow-running-insecure-content',
        # '--disable-extensions',
        # '--disable-plugins',
        '--window-size=1920,1080',
        # '--headless=new'
    ]

    options.set_user_agent('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
    for arg in args:
        options.set_argument(arg)

    ##proxy
    if proxy and all(key in proxy for key in ['url', 'username', 'password']):
        if proxy['url'] != "" and proxy['url'] is not None:
            proxy_extension_dir = create_proxy_extension(proxy)
            ##添加插件目录
            options.add_extension(proxy_extension_dir)
        else:
            logging.info("代理url为空，不添加插件！！！！！")
    elif proxy and 'url' in proxy:
        proxy_url = proxy['url']
        logging.debug(f"Using webdriver proxy: {proxy_url}")
        options.set_proxy(proxy_url)

    try:
        # headless = get_config_headless()
        browser = Chromium(addr_or_opts=options)

        browser.set.timeouts(base=30, page_load=60, script=30)
        # if headless:
        #     browser.set.window.size(1920, 1080)
        if USER_AGENT is None:
            USER_AGENT = browser.get_tab().user_agent
        return browser
    except BrowserConnectError as e:
        logging.error(f"Failed to start browser: {str(e)}")
        raise Exception(f"Failed to start browser: {str(e)}")
    except Exception as e:
        logging.error(f"Error initializing browser: {str(e)}")
        raise Exception(f"Error initializing browser: {str(e)}")


def get_chrome_exe_path():
    global CHROME_EXE_PATH
    if CHROME_EXE_PATH is not None and CHROME_EXE_PATH != "":
        return CHROME_EXE_PATH

    CHROME_EXE_PATH = "D:\workshop\yuetu\yuetu_spider\google_chrome_tool\chrome4\App\chrome.exe"
    return CHROME_EXE_PATH


def get_chrome_major_version():
    global CHROME_MAJOR_VERSION
    if CHROME_MAJOR_VERSION is not None:
        return CHROME_MAJOR_VERSION

    chrome_path = get_chrome_exe_path()
    if not chrome_path:
        return ''

    browser = None
    try:
        browser = get_webdriver()
        CHROME_MAJOR_VERSION = browser.version
    except Exception as e:
        logging.error(f"Error getting Chrome version: {str(e)}")
    finally:
        if browser is not None:
            browser.quit()

    return CHROME_MAJOR_VERSION


def get_user_agent(driver=None):
    global USER_AGENT

    if USER_AGENT is not None:
        return USER_AGENT

    # if driver is not None:
    #     try:
    #         USER_AGENT = driver.run_js('return navigator.userAgent')
    #         return USER_AGENT
    #     except Exception as e:
    #         logging.warning(f"Failed to get user agent from driver: {str(e)}")
    #
    # chrome_version = get_chrome_major_version() or '120'
    # USER_AGENT = (
    #     f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    #     f"AppleWebKit/537.36 (KHTML, like Gecko) "
    #     f"Chrome/{chrome_version} Safari/537.36"
    # )

    return USER_AGENT


def start_xvfb_display():
    global XVFB_DISPLAY

    if os.name != 'posix' or 'DISPLAY' in os.environ:
        return

    try:
        from xvfbwrapper import Xvfb
        XVFB_DISPLAY = Xvfb()
        XVFB_DISPLAY.start()
        os.environ['DISPLAY'] = f':{XVFB_DISPLAY.new_display}'
    except ImportError:
        logging.warning("xvfbwrapper not installed. Install with: pip install xvfbwrapper")
    except Exception as e:
        logging.warning(f"Failed to start Xvfb: {str(e)}")


def object_to_dict(_object):
    if _object is None:
        return {}
    if hasattr(_object, '__dict__'):
        # Handle custom objects by converting their __dict__ to a dictionary
        result = {}
        for key, value in _object.__dict__.items():
            # Skip private attributes
            if key.startswith('_'):
                continue
            # Recursively convert nested objects
            result[key] = object_to_dict(value)
        return result
    elif isinstance(_object, (list, tuple)):
        # Handle lists and tuples
        return [object_to_dict(item) for item in _object]
    elif isinstance(_object, dict):
        # Handle dictionaries
        return {key: object_to_dict(value) for key, value in _object.items()}
    else:
        # Return primitives as-is
        return _object
