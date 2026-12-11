class ApiError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code


class DataUnavailable(ApiError):
    def __init__(self, detail: str = "Published data unavailable"):
        super().__init__(503, detail)
