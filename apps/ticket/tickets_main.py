import asyncio
import sys
import urllib3
from apps.ticket.ticket_script import startRun
from apps.utils.loggings import web_app_log as logger


##携程票购买
class MainWindow():

    def main(self):
        logger.info("开始执行main函数")
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        try:
            logger.info("创建事件循环")
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            ##能下单的测试商品
            # poiId = "151242097"
            # showTimeArray = ["2025-07-19"]
            # ipAddr = "6666"
            # type = "xiecheng1028"
            # result = loop.run_until_complete(startRun(poiId, showTimeArray, ipAddr, type))

            ##没有库存的商品测试分控用
            # poiId = "150103890"
            # showTimeArray = ["2025-06-21"]
            # ipAddr = "7777"
            # type = "xiecheng1028"
            ##抢购停顿时间间隔秒
            # cycleTime = 10

            # poiId = "151540138"
            # showTimeArray = ["2025-06-26"]

            ###杭州GAI
            poiId = "151598274"
            showTimeArray = ["2025-07-19"]
            ipAddr = "8888"
            type = "xiecheng0625"
            #
            ###鹿晗
            # poiId = "151654860"
            # showTimeArray = ["2025-06-27"]
            #
            # ipAddr = "9999"
            # type = "xiecheng0610"
            ##抢购停顿时间间隔秒
            cycleTime = 1

            startTime = "2025-06-25 10:59:59"
            # startTime = "2025-06-05 10:14:59"
            result = startRun(poiId, showTimeArray, ipAddr, type, startTime, cycleTime)
            logger.info(f"文件处理结果: {result}")

            if not result:
                logger.info("返回结果为空！！")
        except Exception as e:
            logger.error(f"主函数执行出错: {str(e)}")
            raise
        finally:
            logger.info("清理事件循环")


if __name__ == "__main__":
    mainWindow = MainWindow()
    mainWindow.main()
