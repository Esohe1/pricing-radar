"""Collector registry. To add a provider: add it to config/providers.json and register a
Collector subclass here whose ``parse_<source_id>`` methods understand its sources."""
from __future__ import annotations

from .bachs import BachsCollector
from .base import Collector, ExtractionError
from .flutterwave import FlutterwaveCollector
from .interswitch import InterswitchCollector
from .monnify import MonnifyCollector
from .paystack import PaystackCollector
from .seerbit import SeerBitCollector

REGISTRY = {
    "interswitch": InterswitchCollector,
    "paystack": PaystackCollector,
    "flutterwave": FlutterwaveCollector,
    "monnify": MonnifyCollector,
    "seerbit": SeerBitCollector,
    "bachs": BachsCollector,
}


def get_collector(provider_cfg: dict) -> Collector:
    cls = REGISTRY.get(provider_cfg["collector"])
    if cls is None:
        raise KeyError(f"No collector registered for {provider_cfg['collector']!r}")
    return cls(provider_cfg)


__all__ = ["REGISTRY", "get_collector", "Collector", "ExtractionError"]
