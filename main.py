# This program in MicroPython for the ESP32-C3 Super Mini is for sounding the
# alarm if the sump pump fails. It sounds a local alarm through an H-bridge
# connected speaker and sends notifications through Gmail and Telegram.
#
# Rob Frohne, Updated March 2025

from machine import Pin, Timer
import time
import gc
import network
import socket
import config  # Import configuration with credentials

# Configure garbage collection
gc.enable()
gc.threshold(gc.mem_free() // 4)

# Memory monitoring functions
def get_free_memory():
    """Return amount of free memory in bytes"""
    gc.collect()
    return gc.mem_free()

def print_memory_status(label="Current"):
    """Print memory status with a label"""
    free_mem = get_free_memory()
    print(f"=== {label} Memory: {free_mem} bytes free ===")

# GPIO pin definitions for ESP32-C3 Super Mini
LED_PIN = 8           # Built-in LED
SENSOR_GND_PIN = 3    # Virtual GND for float switch (set LOW)
WATER_SENSOR_PIN = 4  # Water sensor input (with pull-up)
SPEAKER_IN_A = 6      # H-Bridge input A
SPEAKER_IN_B = 7      # H-Bridge input B

# Speaker control functions
def toggle(p):
    """Toggle pin value"""
    p.value(not p.value())

def alarmSound(t):
    """This is to vibrate the speaker via H-bridge"""
    global in_a
    global in_b
    a = in_a.value()
    a = 0 if a else 1  # Toggle a
    b = 0 if a else 1  # b = not a
    in_a.value(a)
    in_b.value(b)

def blink_led(times=1):
    """Blink the LED a specified number of times"""
    for _ in range(times):
        led.value(1)
        time.sleep(0.2)
        led.value(0)
        time.sleep(0.2)

def connect_wifi(ssid, password, max_retries=3):
    """Connect to WiFi with retries"""
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    
    if wlan.isconnected():
        print("Already connected to WiFi:", wlan.ifconfig()[0])
        return True
        
    for attempt in range(max_retries):
        print(f"WiFi connection attempt {attempt+1}/{max_retries}")
        wlan.connect(ssid, password)
        
        # Wait with timeout
        for _ in range(20):
            if wlan.isconnected():
                print("WiFi connected:", wlan.ifconfig()[0])
                blink_led(2)  # Signal connection success
                return True
            time.sleep(0.5)
            blink_led(1)  # Signal waiting
    
    print("WiFi connection failed after retries")
    return False

def make_http_request(url, method="GET", headers=None, data=None, timeout=30):
    """General HTTP request function with optimized memory usage"""
    import urequests  # Import only when needed to save memory
    
    gc.collect()  # Force garbage collection before request
    print_memory_status("Before HTTP request")
    
    try:
        if method.upper() == "GET":
            response = urequests.get(url, timeout=timeout)
        else:  # POST
            response = urequests.post(url, headers=headers, data=data, timeout=timeout)
        
        status = response.status_code
        if status == 200:
            print(f"HTTP {method} request successful")
            result = True
        else:
            print(f"HTTP {method} request failed with status: {status}")
            result = False
            
        response.close()
        return result, status
    except OSError as e:
        print(f"Network error: {e}")
        return False, -1
    except Exception as e:
        print(f"HTTP request failed: {e}")
        return False, -1
    finally:
        # Clean up
        gc.collect()
        print_memory_status(f"After HTTP {method} request")

def _import_requests():
    """Import requests (or urequests alias on older MicroPython firmware)"""
    try:
        import requests
        return requests
    except ImportError:
        import urequests
        return urequests

def sync_time():
    """Sync UTC clock via NTP after WiFi connects (non-fatal if it fails)"""
    if time.localtime()[0] >= 2024:
        return
    try:
        import ntptime
        ntptime.settime()
        print("Clock synced via NTP")
    except Exception as e:
        print(f"NTP sync skipped: {e}")

def send_telegram_alert():
    """Send alert through Telegram Bot API using HTTPS POST JSON"""
    print("Preparing Telegram alert...")
    bot_token = config.TELEGRAM_BOT_TOKEN
    chat_id = config.TELEGRAM_CHAT_ID
    message = "🚨 SUMP ALARM! Water level is high! Check the sump pump immediately!"
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {"chat_id": chat_id, "text": message}

    requests = _import_requests()
    response = None
    try:
        print("Sending POST request to Telegram...")
        response = requests.post(url, json=payload, timeout=20)
        if response.status_code == 200:
            print("Telegram message sent successfully")
            return True
        print(f"Telegram failed with status code: {response.status_code}")
        return False
    except Exception as e:
        print(f"Telegram alert failed: {e}")
        return False
    finally:
        if response:
            try:
                response.close()
            except Exception:
                pass

def send_ntfy_alert():
    """Send push notification via ntfy.sh (free service)"""
    print("Preparing Ntfy alert...")
    topic = config.NTFY_TOPIC
    url = f"https://ntfy.sh/{topic}"
    headers = {
        "Title": "SUMP ALARM!",
        "Priority": "urgent",
        "Tags": "warning,rotating_light"
    }
    message = "Water level is high! Check the sump pump immediately!"

    requests = _import_requests()
    response = None
    try:
        response = requests.post(url, headers=headers, data=message, timeout=15)
        if response.status_code == 200:
            print("Ntfy alert sent successfully")
            return True
        print(f"Ntfy failed with status: {response.status_code}")
        return False
    except Exception as e:
        print(f"Ntfy alert failed: {e}")
        return False
    finally:
        if response:
            try:
                response.close()
            except Exception:
                pass

def send_gmail_alert(recipients):
    """Send email alert using Gmail's SMTP server with App Password"""
    print("Preparing Gmail alert...")
    if not recipients:
        print("No email recipients configured - skipping Gmail")
        return True

    try:
        import email_sender

        gc.collect()
        gmail = email_sender.GmailSender(config.GMAIL_USER, config.GMAIL_APP_PASSWORD)

        t = time.localtime()
        alert_time = f"{t[0]:04d}-{t[1]:02d}-{t[2]:02d} {t[3]:02d}:{t[4]:02d}:{t[5]:02d} UTC"

        subject = "URGENT: Sump Pump Alert!"
        message = (
            "The water level in your sump is high! Please check the sump immediately!\n\n"
            f"Alert Time: {alert_time}\n"
            "Do not flush the toilet or run the water downstairs!\n\n"
            "This is an automated message from your Sump Pump Alarm system."
        )

        print("Sending email via Gmail SMTP...")
        success = gmail.send_email(recipients, subject, message)
        if success:
            print(f"Email alert sent to {', '.join(recipients)}")
            return True
        print("Email alert failed")
        return False
    except Exception as e:
        print(f"Email alert error: {e}")
        return False

def send_notifications(sent_channels):
    """Send notifications for any channel not yet marked True"""
    print_memory_status("Start of notifications")

    print("Connecting to WiFi...")
    if not connect_wifi(config.WIFI_SSID, config.WIFI_PASSWORD):
        print("WiFi connection failed, cannot send notifications")
        return False

    print("WiFi connected")
    sync_time()
    gc.collect()

    if not sent_channels["telegram"]:
        try:
            if send_telegram_alert():
                sent_channels["telegram"] = True
                print("Telegram notification succeeded")
        except Exception as e:
            print(f"Telegram module failure: {e}")
        gc.collect()

    if not sent_channels["gmail"]:
        try:
            if send_gmail_alert(config.EMAIL_RECIPIENTS):
                sent_channels["gmail"] = True
                print("Gmail notification succeeded")
        except Exception as e:
            print(f"Gmail module failure: {e}")
        gc.collect()

    if not sent_channels["ntfy"]:
        try:
            if send_ntfy_alert():
                sent_channels["ntfy"] = True
                print("Ntfy notification succeeded")
        except Exception as e:
            print(f"Ntfy module failure: {e}")
        gc.collect()

    print_memory_status("End of notifications")
    return all(sent_channels.values())

# Debouncing configuration
DEBOUNCE_SECONDS = 15      # Switch must be on for this many seconds before alarm
SAMPLE_INTERVAL_MS = 100   # Sample interval in milliseconds for debouncing
SAMPLES_REQUIRED = 10      # Number of consecutive samples required to confirm state
RETRY_INTERVAL_MS = 600_000  # Retry failed channels every 10 minutes

def read_sensor_debounced(samples=SAMPLES_REQUIRED, interval_ms=SAMPLE_INTERVAL_MS):
    """Read sensor with debouncing - requires multiple consistent readings"""
    consistent_count = 0
    last_value = pin.value()
    
    for _ in range(samples):
        time.sleep_ms(interval_ms)
        current_value = pin.value()
        if current_value == last_value:
            consistent_count += 1
        else:
            consistent_count = 0
            last_value = current_value
    
    # Return the value only if we got consistent readings
    if consistent_count >= samples - 1:
        return last_value
    else:
        # Inconsistent readings - assume no water (fail-safe)
        return 0

# Initialization
print_memory_status("Startup")
sent_channels = {"telegram": False, "gmail": False, "ntfy": False}
lastRetryMs = None
notBuzzingYet = True
secondsFlooded = 0
alarmTriggered = False  # Track if we've already triggered the alarm

# Initialize GPIO
led = Pin(LED_PIN, Pin.OUT)

# Float switch: GPIO3 acts as virtual GND, GPIO4 is sensor input
# Switch is NORMALLY CLOSED (no water) and OPEN when water is HIGH
# - No water: switch closed, GPIO4 pulled to GND via GPIO3 → reads 0
# - Water HIGH: switch open, GPIO4 pulled HIGH by internal pull-up → reads 1
sensor_gnd = Pin(SENSOR_GND_PIN, Pin.OUT)
sensor_gnd.value(0)  # Set GPIO3 LOW to act as GND
pin = Pin(WATER_SENSOR_PIN, Pin.IN, Pin.PULL_UP)  # Water sensor input

tim = Timer(0)  # Use timer 0
in_a = Pin(SPEAKER_IN_A, Pin.OUT)  # To H-Bridge IN_A
in_b = Pin(SPEAKER_IN_B, Pin.OUT)  # To H-Bridge IN_B

print('ESP32-C3 Sump Alarm System Starting')
print('Version 2.2 - November 2025 (with debouncing)')
print(f'Debounce threshold: {DEBOUNCE_SECONDS} seconds')
blink_led(3)  # Signal startup
print_memory_status("After initialization")

# Forever loop (read_sensor_debounced takes ~1s: 10 samples x 100ms)
while True:
    sensor_value = read_sensor_debounced()

    if sensor_value == 1:  # Water detected (float switch open -> pulled HIGH)
        secondsFlooded += 1
        print(f"Water detected for {secondsFlooded} seconds (alarm at {DEBOUNCE_SECONDS}s)")

        # Start alarm after DEBOUNCE_SECONDS of continuous detection
        if secondsFlooded == DEBOUNCE_SECONDS and not alarmTriggered:
            print("ALERT: Water level is high! (confirmed after debounce)")
            led.value(1)  # Solid LED to indicate alarm
            alarmTriggered = True

            # Start the buzzer
            notBuzzingYet = False
            tim.init(period=1, mode=Timer.PERIODIC, callback=alarmSound)

            # Try to send notifications
            lastRetryMs = time.ticks_ms()
            try:
                send_notifications(sent_channels)
            except Exception as e:
                print("Notification error but alarm continues:", e)

        # Keep alarm on and retry failed channels every RETRY_INTERVAL_MS
        elif secondsFlooded > DEBOUNCE_SECONDS:
            print("ALERT: Water level is high!")
            led.value(1)

            if notBuzzingYet:
                notBuzzingYet = False
                tim.init(period=1, mode=Timer.PERIODIC, callback=alarmSound)

            if (
                not all(sent_channels.values())
                and lastRetryMs is not None
                and time.ticks_diff(time.ticks_ms(), lastRetryMs) >= RETRY_INTERVAL_MS
            ):
                lastRetryMs = time.ticks_ms()
                try:
                    gc.collect()
                    send_notifications(sent_channels)
                except Exception as e:
                    print(f"Retry notification error: {e}")
    else:
        toggle(led)  # Blink LED in normal operation
        if secondsFlooded > 0:
            print(f"Water level restored (was high for {secondsFlooded}s, alarm triggered: {alarmTriggered})")

        secondsFlooded = 0
        sent_channels = {"telegram": False, "gmail": False, "ntfy": False}
        lastRetryMs = None
        notBuzzingYet = True
        alarmTriggered = False
        tim.deinit()  # Stop alarm sound
