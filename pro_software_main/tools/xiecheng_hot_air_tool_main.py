import asyncio
import sys
import urllib3
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QMainWindow, QFileDialog, QMessageBox, QDialog, QLabel, QVBoxLayout

from apps.common.constants import BASE_DIR
from apps.flight.crawl_script import process_excel_file
from ui.main_view import Ui_MainWindow
from apps.utils.loggings import web_app_log as logger
from apps.flight.crawl_script import get_xc_data

class MainWindow(QMainWindow):
    ###热门航线中转点获取工具

    def confirm_file(self):
        """确认文件"""
        file_path = self.ui.filePathInput.text()
        if not file_path:
            QMessageBox.critical(self, "错误", "请先选择文件")
            return
        
        self.file_path = file_path
        logger.info(f"开始处理文件: {file_path}")
        
        # 创建处理中的对话框
        processing_dialog = QDialog(self)
        processing_dialog.setWindowTitle("处理中")
        processing_dialog.setFixedSize(200, 100)
        
        # 添加提示标签
        label = QLabel("正在处理中...", processing_dialog)
        label.setAlignment(Qt.AlignCenter)
        layout = QVBoxLayout()
        layout.addWidget(label)
        processing_dialog.setLayout(layout)
        
        # 显示对话框
        processing_dialog.show()
        
        try:
            # 处理文件
            self.main()
            processing_dialog.close()
            logger.info("文件处理完成")
            QMessageBox.information(self, "完成", "文件处理完成！")
        except Exception as e:
            processing_dialog.close()
            error_msg = f"处理文件时出错：{str(e)}"
            logger.error(error_msg)
            QMessageBox.critical(self, "错误", error_msg)


    def __init__(self):
        super().__init__()
        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)
        self.file_path = ""
        self.ui.selectFileBtn.clicked.connect(self.select_excel_file)
        self.ui.confirmBtn.clicked.connect(self.confirm_file)

    def select_excel_file(self):
        # 设置文件过滤器，只显示 .xls 和 .xlsx 文件
        self.file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择 Excel 文件",
            "",  # 默认目录（空字符串表示当前目录）
            "Excel 文件 (*.xls *.xlsx);;所有文件 (*)"
        )

        if self.file_path:
            # 在这里处理选中的文件
            # QMessageBox.information(self, "信息", f"已选择文件: {file_path}")
            self.ui.filePathInput.setText(self.file_path)



    def main(self):
        logger.info("开始执行main函数")
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        try:
            logger.info("创建事件循环")
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            logger.info(f"开始处理文件: {self.file_path}")
            result = loop.run_until_complete(process_excel_file(self.file_path))
            logger.info(f"文件处理结果: {result}")
            
            if not result:
                raise Exception("文件处理失败")
        except Exception as e:
            logger.error(f"主函数执行出错: {str(e)}")
            raise
        finally:
            if loop.is_running():
                loop.stop()
            if not loop.is_closed():
                loop.close()

    async def test(self):
        semaphore = asyncio.Semaphore(5)
        # await get_xc_data(None,  "F0EDFAE61E2E3EF052C48F894EE28E4EA855B4453E77AAD8F8E5CC2F7F6E24FC", "2025-06-02", "成都", "CTU", "盐城", "YNZ",semaphore)
        await get_xc_data(None,  "F0EDFAE61E2E3EF052C48F894EE28E4EA855B4453E77AAD8F8E5CC2F7F6E24FC", "2025-06-02", "成都", "ABJ", "盐城", "NBO",semaphore)

###热门航线中转点获取工具
if __name__ == "__main__":
    app = QApplication(sys.argv)
    mainWindow = MainWindow()

    # logger.info("开始执行测试协程")
    # try:
    #     # 创建并运行事件循环来执行异步test方法
    #     loop = asyncio.new_event_loop()
    #     asyncio.set_event_loop(loop)
    #     loop.run_until_complete(mainWindow.main())
    #     logger.info("测试协程执行完成")
    # except Exception as e:
    #     logger.error(f"执行测试协程出错: {str(e)}")
    # finally:
    #     logger.info("清理事件循环")
    #     if loop.is_running():
    #         loop.stop()
    #     if not loop.is_closed():
    #         loop.close()

    mainWindow.show()
    sys.exit(app.exec_())