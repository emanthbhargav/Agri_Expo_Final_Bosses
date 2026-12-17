# Copy this file to secrets.py ON THE DEVICE (or in firmware/ before deploy)
# and fill in your 2.4 GHz Wi-Fi. NEVER commit secrets.py to version control.
#
# Without secrets.py the firmware runs fully offline over USB serial:
# telemetry + service CLI still work, clock stays unsynced, and the remote
# command validator rejects commands with CLOCK_UNSYNCED (as specified).

WIFI_SSID = "your-2.4ghz-ssid"
WIFI_PASSWORD = "your-wifi-password"

# Optional 16x2 I2C LCD (PCF8574 backpack on the shared I2C bus SDA21/SCL22).
# Leave unset to auto-detect 0x27 / 0x3F. Set to your detected address
# (e.g. 0x26) if yours is different, or 0 to disable the LCD.
# LCD_I2C_ADDR = 0x27

# MQTT broker credentials / TLS CA are NOT used yet: the MQTT/TLS telemetry
# and command transport is the next integration step once a broker exists
# (see the firmware contract doc 05 sections 3-7).
