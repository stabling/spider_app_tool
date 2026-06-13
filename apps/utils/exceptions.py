class GeneralError(Exception):
    """一般性异常"""

    def __init__(self, *args, **kwargs):
        pass


class NeedDingtalkFailError(Exception):
    """需要发送到钉钉的失败异常"""

    def __init__(self, *args, **kwargs):
        pass


class NeedDingtalkReminderError(Exception):
    """需要发送到钉钉的温馨提示异常"""

    def __init__(self, *args, **kwargs):
        pass
