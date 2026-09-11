"""切分策略注册表包：4 策略 + build_chunker 工厂 + strategy_manifest。"""
from .base import ChunkStrategy, build_chunker, strategy_manifest, DEFAULT, REGISTRY  # noqa: F401
from .types import Chunk  # noqa: F401