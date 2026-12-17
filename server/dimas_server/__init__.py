"""DI-MAS 数据接入、聚合与分析调度模块。"""

from .contracts import (
    ContractValidationError,
    HeartRawRecord,
    WaterRawRecord,
    parse_heart_record,
    parse_water_record,
)
from .pipeline import AggregationPipeline
from .heart_adapter import (
    HeartAdapterConfig,
    HeartEdgePayloadError,
    HeartResultIngestor,
    build_heart_record,
)
from .water_adapter import AdapterConfig, VendorPayloadError, build_water_record
from .water_collector import WaterCollector, WaterCollectorConfig
from .water_vendor import MordeniotClient, VendorApiError

__all__ = [
    "ContractValidationError",
    "AggregationPipeline",
    "HeartRawRecord",
    "HeartAdapterConfig",
    "HeartEdgePayloadError",
    "HeartResultIngestor",
    "WaterRawRecord",
    "AdapterConfig",
    "MordeniotClient",
    "VendorApiError",
    "VendorPayloadError",
    "WaterCollector",
    "WaterCollectorConfig",
    "build_water_record",
    "build_heart_record",
    "parse_heart_record",
    "parse_water_record",
]
