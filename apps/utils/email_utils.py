# encoding=utf-8
import re
import email
import imaplib
import chardet
import datetime
from email.header import decode_header
from email.utils import parsedate_to_datetime
import pytz
from apps.utils.loggings import web_app_log as logger

# 时区设置
china_tz = pytz.timezone('Asia/Shanghai')  # 目标时区（中国）
utc_tz = pytz.utc  # 阿里服务器可能使用的时区（UTC）
from apps.common.confs import EMAIL_PWD, SMTP_SERVER, SMTP_PORT, FROM_ADDR, TO_ADDRS, SEND_ORDER_DIFF_MAIL_BODY


class GetEmailMes(object):
    '''
    目前绑定了一个账号 固定值即可
    '''
    IMAP_SERVER = 'imap.qiye.aliyun.com'  # IMAP服务器

    def __init__(self, username, password, platform, type):
        self.username = username
        self.password = password
        self.platform = platform
        self.type = type

    def fetch_latest_emails(self, day_):
        '''
        获取从前 day_ 天之后的所有邮件（邮件列表，按日期从新到旧排序）
        :param day_:
        :return:
        '''
        mail = None
        try:
            # 1. 连接QQ邮箱IMAP服务器
            mail = imaplib.IMAP4_SSL(GetEmailMes.IMAP_SERVER)
            mail.login(self.username, self.password)
            mail.select('INBOX')  # 选择收件箱
            # 2. 获取近 day_ 天的邮件
            # today = datetime.date.today()
            # since_date = today - datetime.timedelta(days=day_)
            # since_date_str = since_date.strftime('%d-%b-%Y')
            # status, messages = mail.search(None, f'SINCE "{since_date_str}"')
            # 获取当前时间（中国时区）
            now_china = datetime.datetime.now(china_tz)
            # 计算查询的起始时间（中国时区）
            since_china = now_china - datetime.timedelta(days=day_)
            # 将中国时区时间转换为 UTC 时间（阿里服务器可能使用 UTC）
            since_utc = since_china.astimezone(utc_tz)

            # 格式化 IMAP 搜索日期（必须为 "dd-Mon-YYYY" 格式，例如 "21-May-2024"）
            since_str = since_utc.strftime("%d-%b-%Y")
            status, messages = mail.search(None, f'SINCE "{since_str}"')
            if status != 'OK':
                logger.info("没有找到邮件")
                return []
            # 3. 获取邮件ID列表
            message_ids = messages[0].split()
            logger.info(f"总共有 {len(message_ids)} 封邮件")
            emails = []
            for msg_id in message_ids:
                # 4. 获取邮件内容
                status, data = mail.fetch(msg_id, '(RFC822)')
                if status != 'OK':
                    logger.info(f"获取邮件 {msg_id} 失败")
                    continue
                # 5. 解析邮件
                raw_email = data[0][1]
                email_message = email.message_from_bytes(raw_email)
                # 6. 提取邮件信息
                email_info = self.extract_email_info(email_message)
                if email_info:
                    emails.append(email_info)
            return sorted(emails, key=lambda x: x['date'], reverse=True)
        except Exception as e:
            logger.error(f"邮箱操作发生错误: {e}")
            return []
        finally:
            # 关闭连接
            if mail:
                mail.close()
                mail.logout()

    def extract_email_info(self, email_message):
        """
        从邮件对象中提取信息（备注：若匹配日期失败 忽略此封邮件）
        """
        # 解码邮件主题
        subject, encoding = decode_header(email_message['Subject'])[0]
        if isinstance(subject, bytes):
            subject = subject.decode(encoding if encoding else 'utf-8')
        # 获取发件人
        from_ = email_message.get('From')
        # 解析日期
        date_str = email_message.get('Date')
        try:
            email_date = parsedate_to_datetime(date_str)
            email_date = email_date.replace(tzinfo=pytz.utc).astimezone(china_tz)  # 将邮件转换为中国时区
        except:
            return
        # 获取邮件正文
        body = self.get_email_body(email_message)
        return {
            'subject': subject,
            'from': from_,
            'date': email_date.strftime('%Y-%m-%d %H:%M:%S'),
            'body': body  # 截取部分内容
        }

    def get_email_body(self, email_message):
        """
        安全获取邮件正文内容，处理各种编码问题
        """
        body = ""
        for part in email_message.walk():
            content_type = part.get_content_type()
            content_disposition = str(part.get("Content-Disposition"))
            # 跳过附件
            if "attachment" in content_disposition:
                continue
            if content_type in ["text/plain", "text/html"]:
                try:
                    payload = part.get_payload(decode=True)
                    if payload is None:
                        continue
                    # 检测编码
                    encoding = part.get_content_charset() or chardet.detect(payload)['encoding']
                    # 尝试解码
                    try:
                        part_body = payload.decode(encoding or 'utf-8')
                        if content_type == "text/html":
                            # 简单去除HTML标签
                            import re
                            part_body = re.sub('<[^<]+?>', '', part_body)
                        body += part_body + "\n"
                    except (UnicodeDecodeError, LookupError):
                        # 尝试常见中文编码
                        for enc in ['gbk', 'gb2312', 'big5', 'utf-8']:
                            try:
                                part_body = payload.decode(enc)
                                if content_type == "text/html":
                                    part_body = re.sub('<[^<]+?>', '', part_body)
                                body += part_body + "\n"
                                break
                            except:
                                continue
                        else:
                            # 所有尝试都失败，使用替换模式
                            part_body = payload.decode('utf-8', errors='replace')
                            if content_type == "text/html":
                                part_body = re.sub('<[^<]+?>', '', part_body)
                            body += part_body + "\n"

                except Exception as e:
                    print(f"解析正文时出错: {e}")
                    continue
        return body.strip()

    def run(self, sendingTime):
        '''
        处理邮件 获取验证码信息
        :param sendingTime: 大概发送验证码的时间
        :return:
        '''
        verification_code = ""

        recentEmails = self.fetch_latest_emails(day_=1)
        if not recentEmails:
            return

        filteredEmails = list(filter(lambda x: x['date'] >= sendingTime, recentEmails))
        logger.info(f"符合时间条件的邮件数量为：{len(filteredEmails)}")

        for i, email in enumerate(filteredEmails, 1):
            ##vcc平台,并且是登录类型
            logger.info(f"开始解析第{i}封邮件！！")
            if self.platform == "vcc":
                if self.type == "login":
                    if "TripLink - Email Verification Code" in email['subject']:
                        body_str = email['body']
                        ##获取到邮件正文
                        mail_message = body_str.split("Dear customer")[1]
                        match = re.search(r'\b\d{6}\b', mail_message)
                        if match:
                            verification_code = match.group()
                            logger.info(f"获取匹配到了邮箱验证码={verification_code}")
                            break
            elif self.platform == "tbooking" and self.type == "login":
                if "TBooking登陆验证" in email['subject']:  # 匹配邮箱符合 “TBooking登陆验证” 的邮箱主题
                    logger.info(f"当前符合条件的邮件详情：{email}")
                    mes_body = email['body']
                    return re.findall('您的邮箱验证码：(.+?)。', mes_body)[0]
                logger.info(f"第{i}封邮件解析结束，没有找到匹配的数据！！")
            elif self.platform == "xiecheng_supplier" and self.type == "login":
                if "携程国际机票供应商管理系统登录验证码" in email['subject']:  # 匹配邮箱符合 “TBooking登陆验证” 的邮箱主题
                    logger.info(f"当前符合条件的邮件详情：{email}")
                    mes_body = email['body']
                    return re.findall('邮箱验证码是：\s*(\d+)', mes_body)[0]
                logger.info(f"第{i}封邮件解析结束，没有找到匹配的数据！！")
            elif self.platform == "1G" and self.type == "login":
                logger.info("开始获取1G的邮件验证码！！")
                if "Your authentication code" in email["subject"]:
                    body_str = email['body']
                    ##获取到邮件正文
                    # 匹配格式：Your code is:\n\n140598
                    match = re.search(r'Your code is:\s*(\d+)', body_str, re.IGNORECASE)
                    if match:
                        verification_code = match.group(1)
                        logger.info(f"获取匹配到了邮箱验证码={verification_code}")
                        break

            else:
                logger.error(f"没有找到对应平台：{self.platform}，以及对应类型的邮件解析：{self.type}.直接输出body")
                mes_body = email['body']
                logger.info(f"第{i}封邮件。邮箱内容为：{mes_body}")

        return verification_code


if __name__ == '__main__':
    # email_utils = GetEmailMes("ctripsystem@gloryfare.com", "Yuetu123456.", "","").run("2026-03-11 08:00:00")
    # email_utils = GetEmailMes("ctriphklhsystem@gloryfare.com", "Yuetu123456789.", "", "").run("2026-03-31 08:00:00")
    # email_utils.fetch_latest_emails(day_=1)

    # email_utils = GetEmailMes(FROM_ADDR, EMAIL_PWD, "", "").run("2026-04-02 08:00:00")
    verifyCode = GetEmailMes(FROM_ADDR, EMAIL_PWD, "1G", "login").run("2026-04-02 08:00:00")

