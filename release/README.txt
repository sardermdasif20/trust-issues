Prebuilt dashboard and flash images used by the portable launcher.

ESP32-S3 flash segments are separate to preserve NVS:
0x0 bootloader.bin
0x8000 partitions.bin
0xe000 boot_app0.bin
0x10000 firmware.bin

usb-gateway is PlatformIO environment esp32s3_n16r8.
hardware-test is PlatformIO environment hardware_test_n16r8.
Both target the ESP32-S3 N16R8 with the 16 MB partition map.

See docs/GUIDE.md for exact rebuild steps. The firmware and dashboard source
are under firmware and dashboard at the ZIP root.
