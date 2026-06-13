打包main.py 携程中转点查询工具
pyinstaller --name="携程中转点查询工具" --windowed --add-data "ui;ui" --add-data "apps;apps" --add-data "config;config" --add-data "resource;resource" main.py

打包每日风险单增量分析程序
pyinstaller --name="每日风险单增量分析" --windowed  --add-data "config;config" --add-data "resource;resource" order_main.py --console

##
pyinstaller --name="拼接工具" --windowed --onefile --clean 拼接工具.py


##依赖包导入到requirements.txt
pip freeze > requirements.txt

##安装requirements.txt
pip install -r requirements.txt




##环境中运行如果找不到service 就很有可能是没有吧proto_data加成源码目录
export PYTHONPATH=/opt/python/spider_app_tool/proto_data:$PYTHONPATH

windows报错：
set PYTHONPATH=


服务器上去启动抓java的https请求：
##启动抓包
mitmproxy --listen-host 0.0.0.0 -p 8888
##启动web页面
mitmweb --web-host 0.0.0.0 --web-port 8083

##浏览器访问
http://101.132.43.198:8083/#/flows


##将证书添加到java信任库
keytool -import -alias mitmproxy -keystore $JAVA_HOME/lib/security/cacerts -file ~/.mitmproxy/mitmproxy-ca-cert.cer -storepass changeit

##启动程序
java -Dhttps.proxyHost=localhost -Dhttps.proxyPort=8080 -jar yuetu-admin-2025-08-04.jar