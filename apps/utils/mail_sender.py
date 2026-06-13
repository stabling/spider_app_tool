# _*_ coding: utf-8 _*_
# Author: xiaoyin
# @Time   :2024/5/24 11:29
# @File   :mail_sender.py
# @Description:

import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
import os
from apps.utils.loggings import web_app_log as logger

from apps.common.confs import EMAIL_PWD, SMTP_SERVER, SMTP_PORT, FROM_ADDR, TO_ADDRS, SEND_ORDER_DIFF_MAIL_BODY


class AliMailSender:
    def __init__(self):
        self.smtp_server = SMTP_SERVER
        self.smtp_port = SMTP_PORT
        self.from_addr = FROM_ADDR
        self.password = EMAIL_PWD

    def send_email(self, subject, attachment_path, message, to_addr=TO_ADDRS):
        """
        发送邮件的方法
        :param to_addrs: 收件人的邮箱地址（可以是字符串列表或逗号分隔的字符串）
        :param subject: 邮件主题
        :param attachment_paths: 附件的文件路径列表
        """
        attachment_paths = []
        if isinstance(attachment_path, str):
            attachment_paths.append(attachment_path)
        else:
            attachment_paths = attachment_path

        to_addrs = ', '.join(to_addr) if isinstance(to_addr, list) else to_addr
        # 创建一个多部分的MIMEMultipart对象
        msg = MIMEMultipart()
        msg['From'] = self.from_addr
        msg['To'] = to_addrs
        msg['Subject'] = subject

        # 添加邮件正文
        msg.attach(MIMEText(message, 'plain'))

        # 添加附件（如果有）
        if attachment_paths:
            for attachment_path in attachment_paths:
                self.add_attachment(msg, attachment_path)

        # 连接到SMTP服务器并发送邮件
        try:
            server = smtplib.SMTP(self.smtp_server, self.smtp_port)
            server.starttls()
            server.login(self.from_addr, self.password)
            text = msg.as_string()
            server.sendmail(self.from_addr, to_addrs.split(', '), text)
            logger.info("Email sent successfully!")
        except Exception as e:
            logger.error(f"Failed to send email: {str(e)}")
        finally:
            server.quit()

    def add_attachment(self, msg, attachment_path):
        """
        添加附件的方法
        :param msg: MIMEMultipart对象
        :param attachment_path: 附件的文件路径
        """
        try:
            with open(attachment_path, 'rb') as attachment:
                part = MIMEBase('application', 'xlsx', name=os.path.basename(attachment_path))
                part.set_payload(attachment.read())
                encoders.encode_base64(part)
                part.add_header('Content-Disposition', f'attachment; filename= {os.path.basename(attachment_path)}')
                msg.attach(part)
        except Exception as e:
            logger.error(f"Failed to add attachment: {str(e)}")


if __name__ == '__main__':
    email_sender = AliMailSender()

    # attachment_pathssss_1 = "C:\\yuetu\\downloads\\ticketExcelFiles\\njl.th.qunar.com\\2025-06-09\\njl.th.qunar.com_2025-06-09_比对结果.xlsx"
    # attachment_pathssss_2 = "C:\\yuetu\\downloads\\ticketExcelFiles\\vef.trade.qunar.com\\2025-06-09\\vef.trade.qunar.com_2025-06-09_比对结果.xlsx"
    # attachment_pathssss_3 = "C:\\yuetu\\downloads\\ticketExcelFiles\\ufy.trade.qunar.com\\2025-06-09\\ufy.trade.qunar.com_2025-06-09_比对结果.xlsx"
    # attachment_pathssss_4 = "C:\\yuetu\\downloads\\ticketExcelFiles\\tbu.trade.qunar.com\\2025-06-09\\tbu.trade.qunar.com_2025-06-09_比对结果.xlsx"
    # attachment_pathssss_5 = "C:\\yuetu\\downloads\\ticketExcelFiles\\tbs.th.qunar.com\\2025-06-09\\tbs.th.qunar.com_2025-06-09_比对结果.xlsx"
    # attachment_pathssss_6 = "C:\\yuetu\\downloads\\ticketExcelFiles\\tkt.trade.qunar.com\\2025-06-09\\tkt.trade.qunar.com_2025-06-09_比对结果.xlsx"
    # attachment_pathssss_list = [attachment_pathssss_1]
    # email_sender.send_email("日期：2025-06-09  【去哪儿】风险订单筛选结果邮件 ", attachment_pathssss_list,
    #                         SEND_ORDER_DIFF_MAIL_BODY)


