class ApiError(Exception):
    """业务异常：统一返回 {code, message, extra}。"""

    def __init__(self, message, status=400, code=None, extra=None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code or status
        self.extra = extra


def fail(message, status=400, code=None, extra=None):
    raise ApiError(message, status=status, code=code, extra=extra)