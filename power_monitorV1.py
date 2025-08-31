import os
import time
import requests
import datetime
import csv

# --- ⬇️ EDIT THESE VALUES ⬇️ ---
CHILD_NODE_IP = "IP_address"  # IP of the device NOT on UPS
TELEGRAM_BOT_TOKEN = "telegram token"
TELEGRAM_CHAT_ID = "telegram chat id"
# Path for the log file. Make sure the directory exists.
LOG_FILE_PATH = "/home/naveenbose/logs/power_outage_log.csv" 
# --- ⬆️ NO MORE EDITS NEEDED ⬆️ ---

CHECK_INTERVAL = 15  # Seconds between checks

# --- SCRIPT VARIABLES ---
power_is_on = True
power_down_time = None

def log_event_to_csv(event_type, timestamp, duration="N/A"):
    """Appends a new event row to the CSV log file."""
    file_exists = os.path.isfile(LOG_FILE_PATH)
    try:
        with open(LOG_FILE_PATH, 'a', newline='') as csvfile:
            writer = csv.writer(csvfile)
            # Write header only if the file is created for the first time
            if not file_exists:
                writer.writerow(['EventType', 'Timestamp', 'DowntimeDuration'])
            # Write the event data row
            writer.writerow([event_type, timestamp, duration])
    except IOError as e:
        print(f"Error: Could not write to log file {LOG_FILE_PATH}: {e}")

def send_telegram_message(message):
    """Sends a message to the configured Telegram chat."""
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    params = {"chat_id": TELEGRAM_CHAT_ID, "text": message}
    try:
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        print(f"Message sent to Telegram: {message}")
    except requests.exceptions.RequestException as e:
        print(f"Error sending message to Telegram: {e}")

def check_host_alive(hostname):
    """Pings a host to see if it is online. Returns True if alive, False otherwise."""
    response = os.system(f"ping -c 1 -W 2 {hostname} > /dev/null 2>&1")
    return response == 0

# --- MAIN LOGIC ---
print("Starting Power Outage Monitor with CSV Logging...")
power_is_on = check_host_alive(CHILD_NODE_IP)
print(f"Initial status: {'Power is ON' if power_is_on else 'Power is OFF'}")

if not power_is_on:
    power_down_time = time.time()

while True:
    is_alive_now = check_host_alive(CHILD_NODE_IP)

    # Case 1: Power just went out
    if power_is_on and not is_alive_now:
        power_is_on = False
        power_down_time = time.time()
        timestamp_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        print(f"{timestamp_str} - POWER OUTAGE DETECTED")
        log_event_to_csv("Power Outage", timestamp_str)
        message = f"🚨 POWER OUTAGE DETECTED!\n\nTime: {timestamp_str}"
        send_telegram_message(message)

    # Case 2: Power just came back
    elif not power_is_on and is_alive_now:
        power_is_on = True
        if power_down_time:
            uptime = time.time()
            downtime_seconds = int(uptime - power_down_time)
            
            # Format downtime duration
            mins, secs = divmod(downtime_seconds, 60)
            hours, mins = divmod(mins, 60)
            downtime_str = f"{hours:02d}h {mins:02d}m {secs:02d}s"

            timestamp_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            print(f"{timestamp_str} - POWER RESTORED. Downtime: {downtime_str}")
            log_event_to_csv("Power Restored", timestamp_str, downtime_str)
            message = f"✅ POWER RESTORED!\n\nTime: {timestamp_str}\nTotal Downtime: {downtime_str}"
            send_telegram_message(message)
            
            power_down_time = None

    time.sleep(CHECK_INTERVAL)
