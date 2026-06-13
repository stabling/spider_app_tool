from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List

@dataclass
class UserInfo:
    """
    用户配置实体类
    """
    id: Optional[int] = None
    type: Optional[str] = None
    userName: Optional[str] = None
    wxId: Optional[str] = None
    wxDeviceGuid: Optional[str] = None
    info: Optional[str] = None
    cartOrderInfo: Optional[str] = None
    status: Optional[int] = None  # 0未分配，1已失效，2已分配
    ipAddr: Optional[str] = None
    createTime: Optional[datetime] = None
    updateTime: Optional[datetime] = None
    goodsId: Optional[str] = None  # 多个商品ID用逗号分隔
    groupId: Optional[str] = None
    authorization: Optional[str] = None
    webToken: Optional[str] = None
    addressId: Optional[str] = None
    ipadIp: Optional[str] = None
    authorizationStatus: Optional[int] = None  # 0离线，1在线
    ipadLoginStatus: Optional[int] = None    # 0离线，1在线
    idCardInfo: Optional[str] = None
    executeCount: Optional[int] = None

    # 如果需要默认值可以这样设置（示例）
    # execute_count: int = field(default=0)