from DrissionPage import Chromium, ChromiumOptions

# 创建配置对象（默认从 ini 文件中读取配置）
co = ChromiumOptions()
# 设置不加载图片、静音
co.no_imgs(True).mute(True)

co.set_browser_path("/opt/google/chrome-linux/chrome")
co.set_argument('--headless=new')  # 无界面系统必须
co.set_argument('--no-sandbox')
co.set_argument("--disable-gpu")
co.set_argument("--window-size=1920,1080")
co.set_argument('--disable-dev-shm-usage')  # 防止内存不足
# 以该配置创建页面对象
try:
    page = Chromium(addr_or_opts=co)
    tab = page.latest_tab
    tab.get("https://www.baidu.com")
    print(tab.title)
    tab.close()
    page.quit()
except:
    print("请检查配置文件")
    exit()

