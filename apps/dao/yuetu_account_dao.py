from apps.utils.db_util import simple_query, simple_update
from apps.models.yuetu_account import YuetuAccount


def get_accounts_by_platform(platform):
    sql = f"SELECT * FROM yuetu_account WHERE platform='{platform}' AND status=1"
    result = simple_query(sql)
    # 假设 result 是 list of dict

    accounts = []
    for row in result:
        account = analysis_account(row)
        accounts.append(account)
    return accounts


def get_account_by_id(user_id):
    result = simple_query(f"SELECT * FROM yuetu_account WHERE id={user_id} AND status=1")
    if len(result) == 0:
        return None
    account = analysis_account(result[0])
    return account


def analysis_account(row):
    account = YuetuAccount(
        id=row.get('id'),
        platform=row.get('platform'),
        appendix_type=row.get('appendix_type'),
        appendix_flag=row.get('appendix_flag'),
        user_name=row.get('user_name'),
        password=row.get('password'),
        email_name=row.get('email_name'),
        email_pwd=row.get('email_pwd'),
        type=row.get('type'),
        token=row.get('token'),
        url=row.get('url'),
        status=row.get('status'),
        create_time=row.get('create_time'),
        domains=row.get("domains"),
        authorization=row.get("authorization")
    )
    return account


def get_accounts_by_condition(condition):
    type = condition.get("type", "")
    sql = "SELECT * FROM yuetu_account WHERE `status`=1 "
    if type != "":
        sql = sql + f"AND type='{type}'"

    platform = condition.get("platform", "")
    if platform != "":
        sql = sql + f"AND platform='{platform}'"

    appendix_flags = condition.get("appendix_flags", "")
    if appendix_flags != "":
        # 将逗号分隔的字符串转换为SQL IN语句需要的格式
        flags_list = appendix_flags.split(",")
        # 为每个标志添加单引号并用逗号连接
        flags_sql = "', '".join(flags_list)
        sql = sql + f" AND appendix_flag in ('{flags_sql}')"

    appendix_type = condition.get("appendix_type", "")
    if appendix_type != "":
        sql = sql + f" AND appendix_type='{appendix_type}'"

    appendix_flag = condition.get("appendix_flag", "")
    if appendix_flag != "":
        sql = sql + f" AND appendix_flag='{appendix_flag}'"

    result = simple_query(sql)
    # 假设 result 是 list of dict
    accounts = []
    for row in result:
        account = analysis_account(row)
        accounts.append(account)
    return accounts


def updateTokenById(id, token):
    sql = f"UPDATE yuetu_account set token='{token}',update_time=now() WHERE id={id}"
    result = simple_update(sql)
    return result
