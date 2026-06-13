import os
import os.path

# 获取当前脚本所在目录
base_dir = os.path.dirname(os.path.abspath(__file__))

# 递归查找所有.ui文件
def listUiFile():
    ui_files = []
    for root, dirs, files in os.walk(base_dir):
        for filename in files:
            if os.path.splitext(filename)[1] == '.ui':
                ui_files.append(os.path.join(root, filename))
    return ui_files

# 把扩展名为.ui的转换成.py的文件
def transPyFile(uifile):
    return os.path.splitext(uifile)[0] + '.py'

# 通过命令把.ui文件转换成.py文件
def runMain():
    ui_list = listUiFile()
    for uifile in ui_list:
        pyfile = transPyFile(uifile)
        cmd = f'pyuic5 -o "{pyfile}" "{uifile}"'
        os.system(cmd)

if __name__ == "__main__":
    runMain()