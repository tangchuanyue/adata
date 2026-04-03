# -*- coding: utf-8 -*-
"""
代理:https://jahttp.zhimaruanjian.com/getapi/

@desc: adata 请求工具类
@author: 1nchaos
@time:2023/3/30
@log: 封装请求次数
"""

import threading
import time
from urllib.parse import urlparse
from collections import defaultdict, deque

import requests


class RateLimiter:
    """
    域名级别的频率限制器
    默认每个域名每分钟最多30次请求
    """
    _instance = None
    _instance_lock = threading.Lock()
    
    DEFAULT_REQUESTS_PER_MINUTE = 30
    
    def __new__(cls):
        if cls._instance is None:
            with cls._instance_lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._init()
        return cls._instance
    
    def _init(self):
        # 存储每个域名的请求时间戳队列 {domain: deque([timestamp, ...])}
        self._domain_requests = defaultdict(deque)
        # 存储每个域名的自定义限制 {domain: requests_per_minute}
        self._domain_limits = {}
        self._lock = threading.Lock()
    
    def set_limit(self, domain: str, requests_per_minute: int):
        """
        设置指定域名的频率限制
        :param domain: 域名，如 'push2his.eastmoney.com'
        :param requests_per_minute: 每分钟最大请求次数
        """
        with self._lock:
            self._domain_limits[domain] = requests_per_minute
    
    def get_limit(self, domain: str) -> int:
        """
        获取指定域名的频率限制
        """
        return self._domain_limits.get(domain, self.DEFAULT_REQUESTS_PER_MINUTE)
    
    def acquire(self, url: str):
        """
        获取请求许可，如果超过频率限制则等待
        :param url: 请求的URL
        """
        domain = urlparse(url).netloc
        if not domain:
            return
        
        limit = self.get_limit(domain)
        window_seconds = 60  # 1分钟窗口
        
        with self._lock:
            now = time.time()
            request_queue = self._domain_requests[domain]
            
            # 清理窗口外的旧记录
            cutoff_time = now - window_seconds
            while request_queue and request_queue[0] < cutoff_time:
                request_queue.popleft()
            
            # 如果当前请求数已达到限制，需要等待
            if len(request_queue) >= limit:
                # 计算需要等待的时间（直到最早的请求超出窗口）
                wait_time = request_queue[0] + window_seconds - now
                if wait_time > 0:
                    time.sleep(wait_time)
                    # 等待后重新获取当前时间并清理
                    now = time.time()
                    cutoff_time = now - window_seconds
                    while request_queue and request_queue[0] < cutoff_time:
                        request_queue.popleft()
            
            # 记录当前请求时间
            request_queue.append(now)


class SunProxy(object):
    _data = {}
    _instance_lock = threading.Lock()

    def __init__(self):
        pass

    def __new__(cls, *args, **kwargs):
        if not hasattr(SunProxy, "_instance"):
            with SunProxy._instance_lock:
                if not hasattr(SunProxy, "_instance"):
                    SunProxy._instance = object.__new__(cls)

    @classmethod
    def set(cls, key, value):
        cls._data[key] = value

    @classmethod
    def get(cls, key):
        return cls._data.get(key)

    @classmethod
    def delete(cls, key):
        if key in cls._data:
            del cls._data[key]


class SunRequests(object):
    def __init__(self, sun_proxy: SunProxy = None) -> None:
        super().__init__()
        self.sun_proxy = sun_proxy
        self._rate_limiter = RateLimiter()

    def set_rate_limit(self, domain: str, requests_per_minute: int):
        """
        设置指定域名的请求频率限制
        :param domain: 域名，如 'push2his.eastmoney.com' 或 'eastmoney.com'
        :param requests_per_minute: 每分钟最大请求次数
        """
        self._rate_limiter.set_limit(domain, requests_per_minute)

    def request(self, method='get', url=None, times=3, retry_wait_time=1588, proxies=None, wait_time=None, **kwargs):
        """
        简单封装的请求，参考requests，增加循环次数和次数之间的等待时间
        :param proxies: 代理配置
        :param method: 请求方法： get；post
        :param url: url
        :param times: 次数，int
        :param retry_wait_time: 重试等待时间，毫秒
        :param wait_time: 等待时间：毫秒；表示每个请求的间隔时间，在请求之前等待sleep，主要用于防止请求太频繁的限制。
        :param kwargs: 其它 requests 参数，用法相同
        :return: res
        """
        # 0. 频率限制检查
        if url:
            self._rate_limiter.acquire(url)
        
        # 1. 获取设置代理
        proxies = self.__get_proxies(proxies)
        # 2. 请求数据结果
        res = None
        for i in range(times):
            if wait_time:
                time.sleep(wait_time / 1000)
            res = requests.request(method=method, url=url, proxies=proxies, **kwargs)
            if res.status_code in (200, 404):
                return res
            time.sleep(retry_wait_time / 1000)
            if i == times - 1:
                return res
        return res

    def __get_proxies(self, proxies):
        """
        获取代理配置
        """
        if proxies is None:
            proxies = {}
        is_proxy = SunProxy.get('is_proxy')
        ip = SunProxy.get('ip')
        proxy_url = SunProxy.get('proxy_url')
        if not ip and is_proxy and proxy_url:
            ip = requests.get(url=proxy_url).text.replace('\r\n', '') \
                .replace('\r', '').replace('\n', '').replace('\t', '')
        if is_proxy and ip:
            proxies = {'https': f"http://{ip}", 'http': f"http://{ip}"}
        return proxies


sun_requests = SunRequests()
