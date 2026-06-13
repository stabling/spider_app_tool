from apps.utils.loggings import Logger

# 任务请求日志
flight_request_log = Logger('flight_request', 'logs')
# 任务结果日志
flight_result_log = Logger('flight_result', 'logs')
# 任务重试日志
flight_retry_log = Logger('flight_retry', 'logs')
# 任务异常日志
flight_error_log = Logger('flight_error', 'logs')
