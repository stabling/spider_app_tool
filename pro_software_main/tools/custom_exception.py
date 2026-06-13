
class LoginException(Exception):
    def __init__(self, message="用户未登录"):
        self.message = message
        super().__init__(self.message)
