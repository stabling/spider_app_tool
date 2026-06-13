from apps.common.constants import BASE_DIR
from apps.common.functions import read_file

path = f'{BASE_DIR}/config/config.ini'
base_conf = read_file(path, 'base')

# 阿里邮箱配置
SMTP_SERVER = "smtp.qiye.aliyun.com"
SMTP_PORT = 25
FROM_ADDR = "zhichao.huang@gloryfare.com"
##第三方的登录密码
EMAIL_PWD = "Y6udYM1fq2KdvdDa"
TO_ADDRS = ["zuying.man@gloryholiday.com","yuhang.wang@gloryholiday.com"]

##账号掉线提醒钉钉通知地址
PLATFORM_LOGOUT_DINGDING_NOTICE_URL = "https://oapi.dingtalk.com/robot/send?access_token=638350f5d9bad622ab0217397acf5acc023a8aee6d512e97c3be9b910b53a8d8"
SPIDER_WEB_URL = "http://spiders.gloryholiday.com:9911"

##发送邮件的内容
SEND_ORDER_DIFF_MAIL_BODY = "去哪儿风险订单，定时任务，勿回。。。"
