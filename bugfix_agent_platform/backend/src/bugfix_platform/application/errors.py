"""应用层统一异常。"""


class CapabilityNotSupportedError(RuntimeError):
    """当前 Adapter 尚未实现目标架构能力。"""

