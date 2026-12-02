# Optional experiment: external feeder food-reserve scale

Status: **idea only; hardware prototype required**. This optional, independently powered accessory is not part of the current PetKit Home implementation or release plan. It may be revisited after the owner builds a working scale and validates its measurements on a real feeder.

## Goal

Estimate the **total food reserve in the hopper or hoppers and the bowl together**, so an owner can receive a low-food warning before a scheduled serving finds a hopper empty. The concept starts with the D4S Gemini and could be evaluated for other PetKit feeders. The feeder remains unmodified: no changes to firmware, internal PCB, bowl mounting, power input or PetKit device protocol.

A shared weighing platform cannot determine how much is in either individual hopper or the bowl. Dispensing transfers food within that platform, so it is not reliably visible as a decrease in total mass. This accessory is **not** intended to measure dispensing, food eaten or individual meals. A hopper can be empty while food remains in another hopper or the bowl, so native hopper-empty alerts must stay independent.

## Prototype concept

- A mechanically isolated upper platform carries the complete feeder and bowl; load cells connect it to a fixed base without other contact paths. Cables need enough slack and strain relief to avoid loading the platform.
- An ESP32 and HX711 with four compatible half-bridge load cells are a candidate design, powered by a separate suitable 5 V USB supply. Choose cells and mounting from actual requirements: four 50 kg cells and 2–5 g detection accuracy are **unverified**, not a proven specification.
- Calibrate the load-cell system using known masses, then separately establish an empty-feeder baseline. Avoid subtracting the empty weight twice if the scale has already been tared with the feeder in place.
- Optionally record a user-defined full-food reference. Percentage is relative to that reference, which need not equal maximum physical capacity; retain the gram reading when it is exceeded. Invalid or missing calibration should produce unknown status, not fabricated zeros.
- Test repeatability, corner loading, temperature drift, cable effects, stable readings, mechanical stability and the size of changes that can be trusted. Confirm refill and feeder movement workflows on hardware before defining thresholds or purchase recommendations.
- Refill is explicitly user-confirmed. Unexpected upward changes may be surfaced for review, but must not silently rewrite calibration or imply a refill. The model also depends on the feeder/bowl configuration remaining comparable to the calibrated baseline.

## Potential integration after prototype validation

The scale stays an independent companion device with its own identity, state, calibration and availability. It could publish readings over MQTT and work directly with Home Assistant or other clients. PetKit Home could optionally associate a scale with a feeder and consume its local readings, store stable history and confirmed refills, and expose reserve weight, configured-reference percentage, last stable measurement, availability and low/critical thresholds through its API and HA integration. Standalone operation must remain supported.

PetKit Home's records should identify the scale as the source and keep estimated total reserve separate from native feeder data. If the scale is also discovered directly by HA, define entity ownership to avoid confusing duplicates. Retained MQTT state can restore the latest value; durable server history and any future replay are separate concerns. Avoid promising API, firmware, dashboard or device support before testing an actual prototype.
