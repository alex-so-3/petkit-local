"""Manufacturer-independent contracts (LocalPaw Phase 2, ADR-0003/0004/0006/0008).

Nothing here knows a manufacturer, a transport or an integration: this package
imports only the standard library and `petkit_local.utils`, and
`tests/test_core_boundaries.py` fails the build if that changes. Manufacturer
adapters (`petkit_local.manufacturers.*`) implement these contracts; integrations
(`petkit_local.ha`, future generic MQTT/REST) consume them.
"""
