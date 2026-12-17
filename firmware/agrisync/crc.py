"""CRC helpers (pure Python, portable)."""


def crc8(data):
    """Dallas/Maxim CRC8 for 1-Wire (poly 0x31 reflected -> 0x8C)."""
    crc = 0
    for byte in data:
        b = byte
        for _ in range(8):
            mix = (crc ^ b) & 1
            crc >>= 1
            if mix:
                crc ^= 0x8C
            b >>= 1
    return crc & 0xFF
