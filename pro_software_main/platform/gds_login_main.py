from apps.gds.S.saber import init_sabre_token, send_gds_s_cmd, auto_login_1S, get_1S_token_from_redis
from apps.gds.G.travelport import send_web_terminal_cryptic, send_fes_pnr_retrieve, get_1G_token_from_redis, \
    TRAVELPORT_HEADERS, TRAVELPORT_COOKIES, auto_login_1G
from apps.gds.A.amadeus import init_amadeus_token, auto_login_1A
from apps.utils.loggings import web_app_log as logger

def main():
    auto_login_1S()
    logger.info("Sabre GDS 定时登录任务已启动")

    # 启动 Travelport 1G GDS 定时登录任务（每 2 小时登录一次）
    # auto_login_1G()
    # logger.info("Travelport 1G GDS 定时登录任务已启动")
    #
    # auto_login_1A()
    # logger.info("Travelport 1A GDS 定时登录任务已启动")




if __name__ == '__main__':
    main()