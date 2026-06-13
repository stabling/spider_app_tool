class YuetuAccount:
    def __init__(self, id, platform, appendix_type, appendix_flag, user_name, password, email_name, email_pwd, type,
                 token, url, status, create_time, domains,authorization):
        self.id = id
        self.platform = platform
        self.appendix_type = appendix_type
        self.appendix_flag = appendix_flag
        self.user_name = user_name
        self.password = password
        self.email_name = email_name
        self.email_pwd = email_pwd
        self.type = type
        self.token = token
        self.url = url
        self.status = status
        self.create_time = create_time
        self.domains = domains
        self.authorization = authorization
