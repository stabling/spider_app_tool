# encoding=utf-8


class VerifyCodeSendError(Exception):
    """验证码发送失败"""
    def __init__(self, *args, **kwargs):
        pass


class VerifyCodeGetError(Exception):
    """验证码获取失败"""
    def __init__(self, *args, **kwargs):
        pass


class VerifyCodeCheckError(Exception):
    """验证码核验失败"""
    def __init__(self, *args, **kwargs):
        pass


class SubmitError(Exception):
    """账号密码提交失败"""
    def __init__(self, *args, **kwargs):
        pass


class SlideCrackingError(Exception):
    """滑块破解发生错误"""
    def __init__(self, *args, **kwargs):
        pass


