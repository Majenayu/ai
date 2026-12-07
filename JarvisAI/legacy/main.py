import subprocess
import os
import time
import json

def start_gui(mode):
    """Start the appropriate GUI based on mode"""
    if mode == "speak":
        subprocess.Popen(['python', 'gui_speak.py'], creationflags=subprocess.CREATE_NO_WINDOW)
    elif mode == "text":
        subprocess.Popen(['python', 'gui_text.py'], creationflags=subprocess.CREATE_NO_WINDOW)

def main():
    status_file = "sunday_status.json"
    os.environ['SUNDAY_STATUS_FILE'] = status_file
    
    # Start assistant
    assistant_process = subprocess.Popen(['python', 'assistant1.py'], creationflags=subprocess.CREATE_NO_WINDOW)
    
    current_mode = "speak"  # Default mode
    start_gui(current_mode)
    
    try:
        while True:
            if os.path.exists(status_file):
                with open(status_file, 'r') as f:
                    content = f.read().strip()
                    if content:
                        data = json.loads(content)
                        mode = data.get('mode', current_mode)
                        if mode != current_mode:
                            current_mode = mode
                            start_gui(current_mode)
            time.sleep(0.1)
    except KeyboardInterrupt:
        assistant_process.terminate()
        try:
            if os.path.exists(status_file):
                os.remove(status_file)
        except:
            pass

if __name__ == "__main__":
    main()