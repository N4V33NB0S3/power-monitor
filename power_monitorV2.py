import os
import time
import requests
import datetime
import csv
from prometheus_client import start_http_server, Gauge, Counter
import threading

# --- ⬇️ EDIT THESE VALUES ⬇️ ---
CHILD_NODE_IP = "IP_address for your child node"  # IP of the device NOT on UPS
TELEGRAM_BOT_TOKEN = "token from telegram"
TELEGRAM_CHAT_ID = "chat id from telegram"
# Path for the log file. Make sure the directory exists.
LOG_FILE_PATH = "/home/naveenbose/logs/power_outage_log.csv"
METRICS_PORT = 8000

FAILURE_THRESHOLD = 3
# Number of consecutive successes before declaring power is restored
SUCCESS_THRESHOLD = 3
# --- ⬆️ NO MORE EDITS NEEDED ⬆️ ---

CHECK_INTERVAL = 15  # Seconds between checks
HEARTBEAT_INTERVAL = 86400
last_heartbeat_time = time.time()

# --- Prometheus Metrics Definition ---
POWER_STATUS = Gauge('power_status', 'Indicates if the power is on (1) or off (0)')
POWER_OUTAGES_TOTAL = Counter('power_outages_total', 'Total number of power outages detected')
LAST_OUTAGE_TIMESTAMP = Gauge('last_outage_timestamp_seconds', 'UNIX timestamp of the last power outage start')
LAST_OUTAGE_DURATION = Gauge('last_outage_duration_seconds', 'Duration of the last power outage in seconds')

# --- Script Variables ---
power_is_on = True
power_down_time = None
failure_count = 0
success_count = 0

def log_event_to_csv(event_type, timestamp, duration="N/A"):
    file_exists = os.path.isfile(LOG_FILE_PATH)
    try:
        with open(LOG_FILE_PATH, 'a', newline='') as csvfile:
            writer = csv.writer(csvfile)
            if not file_exists:
                writer.writerow(['EventType', 'Timestamp', 'DowntimeDuration'])
            writer.writerow([event_type, timestamp, duration])
    except IOError as e:
        print(f"Error: Could not write to log file {LOG_FILE_PATH}: {e}")

def send_telegram_message(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    params = {"chat_id": TELEGRAM_CHAT_ID, "text": message}
    try:
        requests.get(url, params=params, timeout=10).raise_for_status()
        print(f"Message sent to Telegram: {message}")
    except requests.exceptions.RequestException as e:
        print(f"Error sending message to Telegram: {e}")

def check_host_alive(hostname):
    response = os.system(f"ping -c 1 -W 2 {hostname} > /dev/null 2>&1")
    return response == 0

def start_metrics_server():
    start_http_server(METRICS_PORT)

def main_monitoring_loop():
    global power_is_on, power_down_time, failure_count, success_count

    print("Starting RELIABLE Power Outage Monitor...")
    power_is_on = check_host_alive(CHILD_NODE_IP)
    POWER_STATUS.set(1 if power_is_on else 0)
    print(f"Initial status: Power is {'ON' if power_is_on else 'OFF'}. Metrics on port {METRICS_PORT}")
    
    while True:
        is_alive_now = check_host_alive(CHILD_NODE_IP)

        if not is_alive_now:
            success_count = 0  # Reset success counter on any failure
            if power_is_on:
                failure_count += 1
                print(f"Host offline. Potential outage... ({failure_count}/{FAILURE_THRESHOLD})")
                if failure_count >= FAILURE_THRESHOLD:
                    # --- TRIGGER POWER OUTAGE ACTIONS ---
                    power_is_on = False
                    power_down_time = time.time()
                    timestamp_str = datetime.datetime.fromtimestamp(power_down_time).strftime('%Y-%m-%d %H:%M:%S')

                    POWER_STATUS.set(0)
                    POWER_OUTAGES_TOTAL.inc()
                    LAST_OUTAGE_TIMESTAMP.set(power_down_time)
                    
                    print(f"{timestamp_str} - POWER OUTAGE CONFIRMED")
                    log_event_to_csv("Power Outage", timestamp_str)
                    message = f"🚨 POWER OUTAGE DETECTED!\n\nTime: {timestamp_str}"
                    send_telegram_message(message)
                    failure_count = 0  # Reset counter after triggering

        else: # Host is alive
            failure_count = 0  # Reset failure counter on any success
            if not power_is_on:
                success_count += 1
                print(f"Host online. Potential restoration... ({success_count}/{SUCCESS_THRESHOLD})")
                if success_count >= SUCCESS_THRESHOLD:
                    # --- TRIGGER POWER RESTORED ACTIONS ---
                    power_is_on = True
                    if power_down_time:
                        uptime = time.time()
                        downtime_seconds = int(uptime - power_down_time)
                        
                        mins, secs = divmod(downtime_seconds, 60)
                        hours, mins = divmod(mins, 60)
                        downtime_str = f"{hours:02d}h {mins:02d}m {secs:02d}s"
                        
                        POWER_STATUS.set(1)
                        LAST_OUTAGE_DURATION.set(downtime_seconds)

                        timestamp_str = datetime.datetime.fromtimestamp(uptime).strftime('%Y-%m-%d %H:%M:%S')
                        
                        print(f"{timestamp_str} - POWER RESTORED. Downtime: {downtime_str}")
                        log_event_to_csv("Power Restored", timestamp_str, downtime_str)
                        message = f"✅ POWER RESTORED!\n\nTime: {timestamp_str}\nTotal Downtime: {downtime_str}"
                        send_telegram_message(message)
                        
                        power_down_time = None
                    success_count = 0 # Reset counter after triggering

                    global last_heartbeat_time
                    if (time.time() - last_heartbeat_time) > HEARTBEAT_INTERVAL:
                        print("Sending daily heartbeat...")
                        send_telegram_message("❤️ System OK. Power monitor is running.")
                        last_heartbeat_time = time.time()

        time.sleep(CHECK_INTERVAL)

if __name__ == '__main__':
    metrics_thread = threading.Thread(target=start_metrics_server, daemon=True)
    metrics_thread.start()
    main_monitoring_loop()
