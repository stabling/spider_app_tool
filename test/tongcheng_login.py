# encoding=utf-8
import io
import cv2
import time
import numpy
import requests
from PIL import Image
from DrissionPage import ChromiumPage, ChromiumOptions
import logging as logger

class SliderCaptchaDemo(object):
    URL = "https://ebk.17u.cn/sso/authentication/require"
    BK_IMAGE = 'bk_image.png'
    FULL_SLIDER_IMAGE = "full_slider_image.png"
    SLIDER_IMAGE = "slider_image.png"

    TIME_OUT = 20

    def __init__(self, user, pwd):
        self.user = user
        self.pwd = pwd
        self.chrome_page = None
        self.panel_element = None

    def loadLoginPage(self):
        # 初始化DrissionPage
        co = ChromiumOptions()
        # 可根据需要设置无头、代理等参数
        # co.headless(True)
        self.chrome_page = ChromiumPage(co)
        self.chrome_page.get(SliderCaptchaDemo.URL)
        # 输入用户名
        self.chrome_page.ele('#userNameInput').input(self.user)
        time.sleep(1)
        # 输入密码
        self.chrome_page.ele('#passwordInput').input(self.pwd)
        time.sleep(1)
        # 点击登录按钮
        self.chrome_page.ele("tag=button@@class:loginBtn").click()
        time.sleep(5)
        return self.loop()

    # def get_images(self):
    #     return 'bk_image.png','slider_image.png'

    def get_images(self):
        # 切换到iframe
        self.chrome_page.wait.ele_displayed('#tcaptcha_iframe_dy', timeout=12)
        iframe = self.chrome_page.get_frame('tcaptcha_iframe_dy')
        # 获取背景图片
        bg_style = iframe.ele('#slideBg').attr('style')
        # 从background-image属性值中提取图片链接
        start_index = bg_style.index("(") + 1
        end_index = bg_style.index(")")

        image_url = bg_style[start_index:end_index]
        image_url = image_url.replace('"', '')
        logger.info(f"背景图片链接：{image_url}")
        response = requests.get(image_url, stream=True)
        bk_image = Image.open(io.BytesIO(response.content))
        bk_image.save(SliderCaptchaDemo.BK_IMAGE)

        # 找到指定的元素
        slider_element = iframe.ele("#tcOperation").ele("tag=div@@class=tc-fg-item")
        # 获取元素的background-image属性值
        slider_style = slider_element.attr('style')
        # 从background-image属性值中提取图片链接
        start_index = slider_style.index("(") + 1
        end_index = slider_style.index(")")
        image_url = slider_style[start_index:end_index]
        image_url = image_url.replace('"', '')
        logger.info(f"图片链接：{image_url}")

        response = requests.get(image_url, stream=True)
        image = Image.open(io.BytesIO(response.content))
        image.save(SliderCaptchaDemo.FULL_SLIDER_IMAGE)

        # 获取验证码x,y轴坐标
        crop_point = (71, 248)

        # 获取验证码的长宽
        crop_size = (61, 61)

        # 设备分辨率为2
        scale = 2
        rangle = (crop_point[0] * scale,
                  crop_point[1] * scale,
                  crop_point[0] * scale + crop_size[0] * scale,
                  crop_point[1] * scale + crop_size[1] * scale
                  )

        verification_image = image.crop(rangle)
        # verification_image = verification_image.convert('RGB')
        # 保存我们截取的验证码图片，并读取验证码内容
        verification_image.save(SliderCaptchaDemo.SLIDER_IMAGE)
        # 返回路径
        return SliderCaptchaDemo.BK_IMAGE, SliderCaptchaDemo.SLIDER_IMAGE

    def loop(self):
        # 得到验证码图片
        full_image, slider_image = self.get_images()
        # 匹配缺口照片在完整照片的位置，因设备分辨率为2，所以图片匹配的像素距离除2；因滑块相比图片最左边缘已偏移23，所以减去23
        slider_offset = self.match_picture(full_image, slider_image) / 2 - 23
        logger.info(f"match_picture 滑块移动：{slider_offset}")

        find_image_slider_offset = self.find_image(full_image, slider_image) / 2 - 23
        logger.info(f"find_image 滑块移动：{find_image_slider_offset}")

        # 机器模拟人工滑动轨迹
        self.sliding_track(slider_offset)
        # 若失败，循环触发。
        if self.judge_show():
            cookies_ = self.chrome_page.cookies(all_domains=True)
            cookieStr = ""
            for _ in cookies_:
                cookieStr += f"{_.get('name')}={_.get('value')}; "
            print(f"账户：{self.user} 破解滑块成功，cookies：{cookieStr}")
            return cookieStr
        else:
            # self.loop()
            # Ding.dingMain(f"账户：{self.user} 破解滑块失败或者\"欢迎您\"不存在破解滑块成功后的页面")
            time.sleep(60)
            logger.info(f"账户：{self.user} 破解滑块失败或者\"欢迎您\"不存在破解滑块成功后的页面")

    @staticmethod
    def find_image(full_image, slider_image):
        # 读取图片文件信息
        img_full = cv2.imread(full_image)
        # 以灰度模式加载图片
        template = cv2.imread(slider_image)
        # 方法
        methods = [cv2.TM_SQDIFF_NORMED, cv2.TM_CCORR_NORMED, cv2.TM_CCOEFF_NORMED]
        # 记录每个方法的距离
        left = []
        # 最接近值
        min_ = []
        for method in methods:
            # 匹配
            res = cv2.matchTemplate(img_full, template, method)
            # 获取相关内容
            min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(res)
            if method == cv2.TM_SQDIFF_NORMED:
                min_.append(min_val - 0.0)
                left.append(min_loc[0])
            else:
                min_.append(1.0 - max_val)
                left.append(max_loc[0])
        index = min_.index(numpy.min(min_))

        return left[index]

    @staticmethod
    def match_picture(full_image_path, slider_image_path):
        # 读取背景图片和缺口图片
        full_image = cv2.imread(full_image_path)
        slider_image = cv2.imread(slider_image_path)

        # 识别图片边缘，获取灰度图
        full_image_edge = cv2.Canny(full_image, 100, 200)
        slider_image_edge = cv2.Canny(slider_image, 100, 200)
        cv2.imwrite("full_image_edge.png", full_image_edge)
        cv2.imwrite("slider_image_edge.png", slider_image_edge)

        # 转换图片格式,灰度图像转换为 RGB 彩色图像，以便于与其他彩色图像进行叠加或处理
        # !!!很关键！否则缺口匹配将不准确
        full_image_grey = cv2.cvtColor(full_image_edge, cv2.COLOR_GRAY2RGB)
        slider_image_grey = cv2.cvtColor(slider_image_edge, cv2.COLOR_GRAY2RGB)
        cv2.imwrite("full_image_grey.png", full_image_grey)
        cv2.imwrite("slider_image_grey.png", slider_image_grey)

        # 缺口匹配
        res = cv2.matchTemplate(full_image_grey, slider_image_grey, cv2.TM_CCOEFF_NORMED)
        # 寻找最优匹配
        min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(res)
        return max_loc[0]

    # 判断是否完成操作
    def judge_show(self):
        time.sleep(2)
        #show = "return document.getElementsByClassName('tc-captcha tc-drag')"
        #show_is = self.driver.execute_script(show)
        #return len(show_is) > 0
        info_manage_ele = self.chrome_page.ele("@text():信息管理")
        if info_manage_ele:
            return True

    def sliding_track(self, distance):


        # 获取按钮
        iframe = self.chrome_page.get_frame('tcaptcha_iframe_dy')
        slider = iframe.ele('#tcOperation').ele('tag=div@@class=tc-fg-item tc-slider-normal')
        ## TODO 轨迹的实现
        # 获取轨迹
        track = self.get_tracks(distance)
        # for t in track:
        #     # self.chrome_page.ele(f'//*[@id="tcOperation"]/div[@class="tc-fg-item tc-slider-normal"]', xoffset=t, yoffset=0).click()
        #     slider.click.at(offset_x=t, offset_y=0)
        ##没用轨迹直接用的元素的拖拽
        slider.drag(offset_x=distance, offset_y=0)
        time.sleep(5)

    @staticmethod
    def get_tracks(distance, rate=0.4, t=0.2, v=0):

        tracks = []
        # 加速减速的临界值
        mid = rate * distance
        # 当前位移
        s = 0
        # 循环
        while s < distance:
            # 初始速度
            v0 = v
            if s < mid:
                a = 20
            else:
                a = -3
            # 计算当前t时间段走的距离
            s0 = v0 * t + 0.5 * a * t * t
            # 计算当前速度
            v = v0 + a * t
            # 四舍五入距离，因为像素没有小数
            tracks.append(round(s0))
            # 计算当前距离
            s += s0
        return tracks


def handleSingleAccount(user_, pwd_):
    tc_slide = SliderCaptchaDemo(user_, pwd_)
    return tc_slide.loadLoginPage()


def startExcute():
    '''
    :return:
    '''
    try:
        userInfo = [
            {
                "username": "huangzhichaoyt",
                "password": "YUEtu852369"
            }
        ]
        result = []
        for user in userInfo:
            token = handleSingleAccount(user.get("username"), user.get("password"))
            result.append({"status": 1, "username": user.get("username"), "token": token, "time": time.time()})
    except Exception as e:
        logger.error(f"报错信息：{str(e)}")
        raise Exception("~~出错啦，请尽快解决!!!~~")


if __name__ == "__main__":
    startExcute()


