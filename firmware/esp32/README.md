# firmware/esp32

Planned ESP32 / ESP32-S3 firmware. Candidate responsibilities: read supported instrument data (UART/BLE), forward readings, receive validated commands, manage Wi-Fi, drive switching matrices and IC clips.

Prerequisites before any code: hardware selection, electrical protection design, the protocol in `protocols/hardware-communication` reaching v1, and a test bench with isolated low-voltage circuits. Toolchain choice (ESP-IDF vs. Arduino core vs. Rust) is deferred to that point and will be recorded as an ADR.
