# import logging

from apps.utils.loggings import web_app_log as logging
import platform
import sys
import time
from datetime import timedelta
from html import escape
from urllib.parse import unquote, quote

import DrissionPage
from DrissionPage import Chromium

from func_timeout import FunctionTimedOut, func_timeout
from apps.cloudflare import cloud_flare_utils
from apps.cloudflare.dtos import (STATUS_ERROR, STATUS_OK, ChallengeResolutionResultT,
                  ChallengeResolutionT, HealthResponse, IndexResponse,
                  V1RequestBase, V1ResponseBase)

ACCESS_DENIED_TITLES = [
    # Cloudflare
    'Access denied',
    # Cloudflare http://bitturk.net/ Firefox
    'Attention Required! | Cloudflare'
]
ACCESS_DENIED_SELECTORS = [
    # Cloudflare
    'div.cf-error-title span.cf-code-label span',
    # Cloudflare http://bitturk.net/ Firefox
    '#cf-error-details div.cf-error-overview h1'
]
CHALLENGE_TITLES = [
    # Cloudflare
    'Just a moment...',
    # Cloudflare
    '请稍候…',
    # DDoS-GUARD
    'DDoS-Guard'
]
CHALLENGE_SELECTORS = [
    # Cloudflare
    '#cf-challenge-running', '.ray_id', '.attack-box', '#cf-please-wait', '#challenge-spinner', '#trk_jschal_js',
    '#turnstile-wrapper', '.lds-ring',
    # Custom CloudFlare for EbookParadijs, Film-Paleis, MuziekFabriek and Puur-Hollands
    'td.info #js_info',
    # Fairlane / pararius.com
    'div.vc div.text-box h2'
]
SHORT_TIMEOUT = 0.2


def test_browser_installation():
    logging.info("Testing web browser installation...")
    logging.info("Platform: " + platform.platform())

    chrome_exe_path = cloud_flare_utils.get_chrome_exe_path()
    if chrome_exe_path is None:
        logging.error("Chrome / Chromium web browser not installed!")
        sys.exit(1)
    else:
        logging.info("Chrome / Chromium path: " + chrome_exe_path)

    chrome_major_version = cloud_flare_utils.get_chrome_major_version()
    if chrome_major_version == '':
        logging.error("Chrome / Chromium version not detected!")
        sys.exit(1)
    else:
        logging.info("Chrome / Chromium major version: " + chrome_major_version)

    user_agent = cloud_flare_utils.get_user_agent()
    # user_agent = "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36"

    logging.info("FlareSolverr User-Agent: " + user_agent)
    logging.info("Test successful!")


def index_endpoint() -> IndexResponse:
    res = IndexResponse({})
    res.msg = "FlareSolverr is ready!"
    res.version = cloud_flare_utils.get_flaresolverr_version()
    res.userAgent = cloud_flare_utils.get_user_agent()
    return res


def health_endpoint() -> HealthResponse:
    res = HealthResponse({})
    res.status = STATUS_OK
    return res


def controller_v1_endpoint(req: V1RequestBase) -> V1ResponseBase:
    start_ts = int(time.time() * 1000)
    logging.info(f"Incoming request => POST /v1 body: {cloud_flare_utils.object_to_dict(req)}")
    res: V1ResponseBase
    try:
        res = _controller_v1_handler(req)
    except Exception as e:
        res = V1ResponseBase({})
        res.__error_500__ = True
        res.status = STATUS_ERROR
        res.message = "Error: " + str(e)
        logging.error(res.message)

    res.startTimestamp = start_ts
    res.endTimestamp = int(time.time() * 1000)
    logging.debug(f"Response => POST /v1 body: {cloud_flare_utils.object_to_dict(res)}")
    logging.info(f"Response in {(res.endTimestamp - res.startTimestamp) / 1000} s")
    return res


def _controller_v1_handler(req: V1RequestBase) -> V1ResponseBase:
    # do some validations
    if req.cmd is None:
        raise Exception("Request parameter 'cmd' is mandatory.")
    # if req.headers is not None:
    #     logging.warning("Request parameter 'headers' was removed in FlareSolverr v2.")
    if req.userAgent is not None:
        logging.warning("Request parameter 'userAgent' was removed in FlareSolverr v2.")

    # set default values
    if req.maxTimeout is None or int(req.maxTimeout) < 1:
        req.maxTimeout = 60000

    # execute the command
    res: V1ResponseBase
    if req.cmd == 'request.get':
        res = _cmd_request_get(req)
    elif req.cmd == 'request.post':
        res = _cmd_request_post(req)
    else:
        raise Exception(f"Request parameter 'cmd' = '{req.cmd}' is invalid.")

    return res


def _cmd_request_get(req: V1RequestBase) -> V1ResponseBase:
    # do some validations
    if req.url is None:
        raise Exception("Request parameter 'url' is mandatory in 'request.get' command.")
    if req.postData is not None:
        raise Exception("Cannot use 'postBody' when sending a GET request.")
    if req.returnRawHtml is not None:
        logging.warning("Request parameter 'returnRawHtml' was removed in FlareSolverr v2.")
    if req.download is not None:
        logging.warning("Request parameter 'download' was removed in FlareSolverr v2.")

    challenge_res = _resolve_challenge(req, 'GET')
    res = V1ResponseBase({})
    res.status = challenge_res.status
    res.message = challenge_res.message
    res.solution = challenge_res.result
    return res


def _cmd_request_post(req: V1RequestBase) -> V1ResponseBase:
    # do some validations
    if req.postData is None:
        raise Exception("Request parameter 'postData' is mandatory in 'request.post' command.")
    if req.returnRawHtml is not None:
        logging.warning("Request parameter 'returnRawHtml' was removed in FlareSolverr v2.")
    if req.download is not None:
        logging.warning("Request parameter 'download' was removed in FlareSolverr v2.")

    challenge_res = _resolve_challenge(req, 'POST')
    res = V1ResponseBase({})
    res.status = challenge_res.status
    res.message = challenge_res.message
    res.solution = challenge_res.result
    return res



def _resolve_challenge(req: V1RequestBase, method: str) -> ChallengeResolutionT:
    """
    使用DrissionPage解析Cloudflare挑战
    """
    timeout = int(req.maxTimeout) / 1000  # 转换为秒
    browser = None

    try:
        if req.session:
            # 使用现有会话
            session_id = req.session
            ttl = timedelta(minutes=req.session_ttl_minutes) if req.session_ttl_minutes else None
        else:
            # 创建新的浏览器实例
            browser = cloud_flare_utils.get_webdriver(req.proxy)
            logging.debug('New instance of web browser has been created to perform the request')

        # 设置超时
        browser.set.timeouts(base=timeout, page_load=timeout, script=timeout)

        # 设置代理（如果需要）
        if hasattr(req, 'proxy') and req.proxy:
            # 注意：DrissionPage的代理设置需要在创建浏览器实例时设置
            # 这里我们记录警告，因为动态修改代理需要重新创建浏览器实例
            logging.warning("Proxy settings should be configured when creating the browser instance. "
                            "Current proxy settings will not take effect.")

        # 执行挑战解决逻辑
        return func_timeout(timeout, _evil_logic, (req, browser, method))

    except FunctionTimedOut:
        # # 创建截图目录
        # screenshot_dir = Path('screenshots')
        # screenshot_dir.mkdir(exist_ok=True)
        # # 生成带时间戳的文件名
        # timestamp = time.strftime('%Y%m%d_%H%M%S')
        # filename = screenshot_dir / f'error_{timestamp}.png'
        # # 截取整个页面
        # browser.latest_tab.get_screenshot(path=filename, full_page=True)
        # print(f"截图已保存: {filename}")
        raise Exception(f'Error solving the challenge. Timeout after {timeout} seconds.')
    except Exception as e:
        raise Exception('Error solving the challenge. ' + str(e).replace('\n', '\\n'))
    # finally:
    # # 如果没有使用会话，关闭浏览器
    # if not req.session and driver is not None:
    #     try:
    #         driver.quit()
    #         logging.debug('A used instance of web browser has been destroyed')
    #     except Exception as e:
    #         logging.error(f'Error closing web browser: {str(e)}')


def click_verify(page: DrissionPage):
    try:
        logging.debug("Try to find the Cloudflare verify checkbox...")
        # actions = ActionChains(driver)
        # ##按tab+空格来过点击
        # actions.pause(5).send_keys(Keys.TAB).pause(1).send_keys(Keys.SPACE).perform()
        logging.debug("Cloudflare verify checkbox found and clicked!")
    except Exception:
        logging.debug("Cloudflare verify checkbox not found on the page.")
    # finally:
    #     driver.switch_to.default_content()

    try:
        logging.debug("Try to find the Cloudflare 'Verify you are human' button...")
        # button = driver.find_element(
        #     by="xpath",
        #     value="//input[@type='button' and @value='Verify you are human']",
        # )
        # if button:
        #     actions = ActionChains(driver)
        #     actions.move_to_element_with_offset(button, 5, 7)
        #     actions.click(button)
        #     actions.perform()
        #     logging.debug("The Cloudflare 'Verify you are human' button found and clicked!")
    except Exception:
        logging.debug("The Cloudflare 'Verify you are human' button not found on the page.")

    time.sleep(2)


def search_recursively_shadow_root_with_iframe(ele):
    if ele.shadow_root:
        if ele.shadow_root.child().tag == "iframe":
            return ele.shadow_root.child()
    else:
        for child in ele.children():
            result = search_recursively_shadow_root_with_iframe(child)
            if result:
                return result
    return None


def search_recursively_shadow_root_with_cf_input(ele):
    if ele.shadow_root:
        if ele.shadow_root.ele("tag:input"):
            return ele.shadow_root.ele("tag:input")
    else:
        for child in ele.children():
            result = search_recursively_shadow_root_with_cf_input(child)
            if result:
                return result
    return None


def locate_cf_button(tab):
    button = None
    eles = tab.eles("tag:input", timeout=3)
    logging.info(f"locate_cf_button查询到元素数量：{len(eles)}")
    for ele in eles:
        logging.info(f"ele={ele}")
        if "name" in ele.attrs.keys() and "type" in ele.attrs.keys():
            logging.info(f"name={ele.attrs.keys()}")
            if "turnstile" in ele.attrs["name"] and ele.attrs["type"] == "hidden":
                logging.info(f"ele.parent().shadow_root.child={ele.parent().shadow_root.child()}")
                if ele.parent().shadow_root.child()("tag:body") is not None:
                    button = ele.parent().shadow_root.child()("tag:body").shadow_root("tag:input")
                    break

    if button:
        logging.info("找到了需要点击的元素按钮！！")

    return button
    # else:
    #     # If the button is not found, search it recursively
    #     logging.info("Basic search failed. Searching for button recursively.")
    #     ele = tab.ele("tag:body",timeout=3)
    #     iframe = search_recursively_shadow_root_with_iframe(ele)
    #     if iframe:
    #         logging.info("exist iframe")
    #         button = search_recursively_shadow_root_with_cf_input(iframe("tag:body"))
    #         logging.info("exist iframe search cf button")
    #     else:
    #         logging.info("Iframe not found. Button search failed.")
    #     return button


def click_verification_button(tab):
    try:
        button = locate_cf_button(tab)
        if button:
            logging.info("Verification button found. Attempting to click.")
            button.click()
        else:
            logging.info("Verification button not found.")

    except Exception as e:
        logging.error(f"Error clicking verification button: {e}")


# def screenshot(tab):
#     # 创建截图目录
#     screenshot_dir = Path('screenshots')
#     screenshot_dir.mkdir(exist_ok=True)
#
#     # 生成带时间戳的文件名
#     timestamp = time.strftime('%Y%m%d_%H%M%S')
#     filename = screenshot_dir / f'error_{timestamp}.png'
#     # 截取整个页面
#     tab.get_screenshot(path=filename, full_page=True)
#     print(f"截图已保存: {filename}")


def _evil_logic(req: V1RequestBase, browser: Chromium, method: str) -> ChallengeResolutionT:
    res = ChallengeResolutionT({})
    res.status = STATUS_OK
    res.message = ""

    # 导航到页面
    logging.debug(f'Navigating to... {req.url}')
    tab = browser.new_tab()
    # 重新加载页面（带cookie）
    try:
        # 设置cookies（如果需要）
        if req.cookies is not None and len(req.cookies) > 0:
            logging.debug('Setting cookies...')
            for cookie in req.cookies:
                tab.set.cookies(cookie)

        # 请求头中如果有x-requested-with 会导致5s盾报错。提示请取消阻止 challenges.cloudflare.com 后继续。 所以请求中如果有x-requested-with 第一次请求的时候移除。等过了5秒盾。去真正请求真实post url的时候再去带上这个参数。
        if hasattr(req, "headers") and req.headers:
            # 删除请求头中的 "x-requested-with"
            key_to_remove = 'x-requested-with'
            new_headers = {k: v for k, v in req.headers.items() if k != key_to_remove}
            tab.set.headers(new_headers)

        # 设置User-Agent（如果需要）
        if hasattr(req, 'userAgent') and req.userAgent:
            tab.set.user_agent(req.userAgent)

        if method == 'POST':
            ##清楚浏览器缓存
            clear_browser_data_last_hour(tab)
            ##
            req_url_str = _get_post_str(req)
            tab.get(req_url_str)
            # tab.get(req_url_str)
        else:
            tab.get(req.url)

        page_title = tab.title
        logging.info(f"page_title={page_title}")
        # 检查访问被拒绝的标题
        for title in ACCESS_DENIED_TITLES:
            if title == page_title:
                raise Exception('Cloudflare has blocked this request. '
                                'Probably your IP is banned for this site, check in your web browser.')

        # 检查访问被拒绝的选择器
        for selector in ACCESS_DENIED_SELECTORS:
            if tab.ele(selector, timeout=1):
                raise Exception('Cloudflare has blocked this request. '
                                'Probably your IP is banned for this site, check in your web browser.')

        logging.info(f"开始检测看是否存在校验！！！！！")
        # 通过标题查找挑战
        challenge_found = False
        for title in CHALLENGE_TITLES:
            if title.lower() == page_title.lower():
                challenge_found = True
                logging.info("Challenge detected. Title found: " + page_title)
                break

        # 通过选择器查找挑战
        if not challenge_found:
            for selector in CHALLENGE_SELECTORS:
                if tab.ele(selector, timeout=0.5):
                    challenge_found = True
                    logging.info("Challenge detected. Selector found: " + selector)
                    break

        attempt = 0

        if challenge_found:
            while True:
                try:
                    ##不存在元素
                    is_not_exist = True
                    attempt = attempt + 1
                    # 等待标题变化
                    for title in CHALLENGE_TITLES:
                        logging.debug("Waiting for title (attempt " + str(attempt) + "): " + title)
                        if tab.ele(title, timeout=SHORT_TIMEOUT):
                            is_not_exist = False
                            logging.info(f"存在标题：{title}!!,继续等待标题消失...")
                            break

                    # 等待所有挑战选择器消失
                    for selector in CHALLENGE_SELECTORS:
                        logging.debug("Waiting for selector (attempt " + str(attempt) + "): " + selector)
                        if tab.ele(selector, timeout=SHORT_TIMEOUT):
                            logging.info(f"存在元素：{selector}!!,继续等待元素消失...")
                            is_not_exist = False
                            break

                    # 所有元素都未找到，退出循环
                    if is_not_exist:
                        logging.info("所有元素不存在，可以退出查询！")
                        break

                    # screenshot(tab)
                    logging.info("开始检测是否存在点击框！！")
                    ## 检测是否存在点选按钮。存在则去点击
                    click_verification_button(tab)
                    logging.info("结束检测点击框按钮！！")

                except Exception as e:
                    logging.error(f"异常：e={str(e)}")

            logging.info("Challenge solved!")
            # screenshot(tab)
            res.message = "Challenge solved!"
        else:
            logging.info("Challenge not detected!")
            res.message = "Challenge not detected!"

        # 准备返回结果
        challenge_res = ChallengeResolutionResultT({})
        challenge_res.url = tab.url
        challenge_res.status = 200  # DrissionPage不直接提供状态码，默认200

        ret_html = tab.html
        ## 如果页面源码中有包含 您未获授权
        if ret_html.find("您未获授权") > 0:
            logging.info("提示您未获取授权，则去刷新网页！！")
            if method == 'POST':
                if hasattr(req, "headers") and req.headers:
                    tab.set.headers(req.headers)

                ##重新发送post请求
                req_url_str = _get_post_str(req)
                tab.get(req_url_str)
            else:
                ## 刷新网页
                tab.get(req.url)

        # 获取cookies
        cookies = []
        for cookie in tab.cookies():
            cookies.append({"name": cookie.get("name"), "value": cookie.get("value")})
        challenge_res.cookies = cookies

        # 获取User-Agent
        user_agent = tab.user_agent
        challenge_res.userAgent = user_agent if user_agent else cloud_flare_utils.get_user_agent()

        if not req.returnOnlyCookies:
            # 获取headers（DrissionPage不直接提供，可以自定义）
            challenge_res.headers = {}
            # 获取页面源码
            challenge_res.response = tab.html

        res.result = challenge_res
        return res
    except Exception as e:
        logging.info(f"处理异常！！！！！！str(e)")
    # finally:
    #     tab.close()


def clear_browser_data_last_hour(tab):
    # 创建浏览器页面对象
    try:
        # 打开Chrome设置中的清除浏览数据页面
        tab.get("chrome://settings/clearBrowserData")
        # 等待页面加载
        # page.wait.ele_displayed('//*[@id="clearBrowsingDataConfirm"]', timeout=10)
        time.sleep(1)
        # 点击"清除数据"按钮
        # clear_button = tab.ele('#clearButton')
        ##一步步定位到了清除数据按钮。
        tab.ele("tag=settings-ui").sr("tag=settings-main@@id=main").sr("tag=settings-basic-page").sr(
            "tag=settings-section@@section=privacy").ele("tag=settings-privacy-page").sr(
            "tag=settings-clear-browsing-data-dialog").sr("#clearBrowsingDataDialog").ele("#clearButton").click()

        # 等待清除操作完成
        time.sleep(3)
        print("成功清除最近1小时的浏览数据")
    except Exception as e:
        print(f"清除数据时出错: {e}")


def _get_post_str(req: V1RequestBase):
    """组装post请求的url字符串数据"""
    post_form = f'<form id="hackForm" action="{req.url}" method="POST">'
    # 根据 postData 的类型进行处理
    if isinstance(req.postData, dict):
        # 如果是字典类型，直接遍历键值对
        for name, value in req.postData.items():
            # 对名称和值进行编码处理
            encoded_name = escape(quote(str(name)))
            encoded_value = escape(quote(str(value)))
            post_form += f'<input type="hidden" name="{encoded_name}" value="{encoded_value}">'

    elif isinstance(req.postData, str):
        # 如果是字符串类型，按照原来的查询字符串方式处理
        query_string = req.postData if not req.postData.startswith('?') else req.postData[1:]
        pairs = query_string.split('&')

        for pair in pairs:
            if not pair:  # 跳过空字符串
                continue

            parts = pair.split('=', 1)  # 只分割一次，防止值中有等号
            # 处理名称
            try:
                name = unquote(parts[0])
            except Exception:
                name = parts[0]

            # 处理值（如果有）
            value = ''
            if len(parts) > 1:
                try:
                    value = unquote(parts[1])
                except Exception:
                    value = parts[1]

            # 对名称和值进行编码处理
            encoded_name = escape(quote(name))
            encoded_value = escape(quote(value))
            post_form += f'<input type="hidden" name="{encoded_name}" value="{encoded_value}">'

    else:
        # 处理其他类型（如None或其他不可识别类型）
        # 可以选择抛出异常或静默处理
        logging.error("未能识别的类型")
        raise Exception("发送post请求失败，postData类型不正确！！")

    post_form += '</form>'
    html_content = f"""
        <!DOCTYPE html>
        <html>
        <body>
            {post_form}
            <script>document.getElementById('hackForm').submit();</script>
        </body>
        </html>"""
    req_url_str = "data:text/html;charset=utf-8,{html_content}".format(html_content=html_content)
    return req_url_str
