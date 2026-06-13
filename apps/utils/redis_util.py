import threading
import redis
import configparser
from apps.common.constants import BASE_DIR

# 读取配置
config_path = f'{BASE_DIR}/config/config.ini'
config = configparser.ConfigParser()
config.read(config_path, encoding='utf-8')
redis_conf = config['redis']

class RedisClient:
    _instances = {}
    _lock = threading.Lock()

    def __init__(self, db=0):
        self._connect(db)

    def _connect(self, db=0):
        self._redis = redis.StrictRedis(
            host=redis_conf.get('host'),
            port=redis_conf.getint('port'),
            password=redis_conf.get('password'),
            db=db,
            decode_responses=True
        )

    @classmethod
    def instance(cls, db=0):
        if db not in cls._instances:
            with cls._lock:
                if db not in cls._instances:
                    cls._instances[db] = cls(db)
        return cls._instances[db]

    def get(self, key):
        try:
            return self._redis.get(key)
        except redis.ConnectionError:
            self._connect()
            return self._redis.get(key)

    def set(self, key, value, ex=None):
        try:
            return self._redis.set(key, value, ex=ex)
        except redis.ConnectionError:
            self._connect()
            return self._redis.set(key, value, ex=ex)


    def set_value(self, key, value, ex=None):
        try:
            return self._redis.set(key, value, ex=ex)
        except redis.ConnectionError:
            self._connect()
            return self._redis.set(key, value, ex=ex)

    def get_value(self, key):
        try:
            return self._redis.get(key)
        except redis.ConnectionError:
            self._connect()
            return self._redis.get(key)



    def lpush(self, key, *values):
        try:
            return self._redis.lpush(key, *values)
        except redis.ConnectionError:
            self._connect()
            return self._redis.lpush(key, *values)

    def rpush(self, key, *values):
        try:
            return self._redis.rpush(key, *values)
        except redis.ConnectionError:
            self._connect()
            return self._redis.rpush(key, *values)

    def lpop(self, key):
        try:
            return self._redis.lpop(key)
        except redis.ConnectionError:
            self._connect()
            return self._redis.lpop(key)

    def rpop(self, key):
        try:
            return self._redis.rpop(key)
        except redis.ConnectionError:
            self._connect()
            return self._redis.rpop(key)

    def lindex(self, key, index):
        try:
            return self._redis.lindex(key, index)
        except redis.ConnectionError:
            self._connect()
            return self._redis.lindex(key, index)

    def llen(self, key):
        try:
            return self._redis.llen(key)
        except redis.ConnectionError:
            self._connect()
            return self._redis.llen(key)

    def delete(self, key):
        """
        根据key删除密钥
        :param key: 要删除的键名
        :return: 被删除的键的数量
        """
        try:
            return self._redis.delete(key)
        except redis.ConnectionError:
            self._connect()
            return self._redis.delete(key)

    def get_client(self):
        return self._redis
