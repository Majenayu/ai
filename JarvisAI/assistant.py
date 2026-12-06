import speech_recognition as sr
import pyttsx3
import requests
import json
import re
import os
import subprocess
import webbrowser
import time
import threading
from datetime import datetime
import wave
import contextlib

# === CONFIGURATION ===
from dotenv import load_dotenv
load_dotenv()
API_KEY = os.getenv("OPENROUTER_API_KEY", "")
API_URL = "https://openrouter.ai/api/v1/chat/completions"
HEADERS = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json",
    "HTTP-Referer": "https://your-site-or-project.com",
    "X-Title": "Sunday Assistant"
}

# === GLOBAL VARIABLES ===
tts_engine = None
recognizer = None
is_speaking = False
is_listening = False
last_status_timestamp = 0
command_id = 0
status_file_lock = threading.Lock()
last_logged_message = ""  # Track last logged message to prevent duplicates

# === GUI COMMUNICATION ===
def notify_gui(action, user_command=None, ai_response=None):
    """Send status updates to GUI with thread-safe file handling and validation"""
    global last_status_timestamp, command_id, last_logged_message
    status_file = os.environ.get('SUNDAY_STATUS_FILE')
    if not status_file:
        return  # Silently ignore if no GUI
    
    try:
        with status_file_lock:
            status_data = {
                'action': action,
                'timestamp': time.time(),
                'command_id': command_id,
                'user_command': user_command,
                'ai_response': ai_response
            }
            if user_command is not None:
                command_id += 1
            last_status_timestamp = status_data['timestamp']
            temp_file = status_file + '.tmp'
            with open(temp_file, 'w') as f:
                json.dump(status_data, f)
            os.replace(temp_file, status_file)  # Atomic write
            
            # Only log unique messages to console
            if user_command and user_command != last_logged_message:
                print(f"👤 User: {user_command}")
                last_logged_message = user_command
            elif ai_response and ai_response != last_logged_message:
                print(f"🤖 AI: {ai_response}")
                last_logged_message = ai_response
                
    except Exception as e:
        print(f"Error notifying GUI: {e}")
        pass

# === IMPROVED TTS SETUP ===
def init_tts():
    """Initialize TTS engine with optimized settings"""
    global tts_engine
    try:
        tts_engine = pyttsx3.init(driverName='sapi5')
        voices = tts_engine.getProperty('voices')
        
        if voices:
            for voice in voices:
                if any(name in voice.name.lower() for name in ['zira', 'hazel', 'female']):
                    tts_engine.setProperty('voice', voice.id)
                    print(f"🎙️ Voice set to: {voice.name}")
                    break
            else:
                tts_engine.setProperty('voice', voices[0].id)
                print(f"🎙️ Using default voice: {voices[0].name}")
        
        tts_engine.setProperty('rate', 160)
        tts_engine.setProperty('volume', 0.9)
        
        print("✅ TTS Engine initialized")
        return True
    except Exception as e:
        print(f"❌ TTS Init Error: {e}")
        return False

def speak(text):
    """Optimized speak function with multiple fallback methods"""
    global is_speaking
    
    if not text or not text.strip():
        return False
    
    clean_text = clean_text_for_tts(text)
    if not clean_text:
        return False
    
    is_speaking = True
    notify_gui('speaking', ai_response=clean_text)
    
    success = False
    if not success:
        success = speak_powershell(clean_text)
    if not success:
        success = speak_pyttsx3(clean_text)
    if not success:
        success = speak_windows_sapi(clean_text)
    
    is_speaking = False
    notify_gui('idle')
    
    if not success:
        print("❌ All TTS methods failed")
    
    return success

def clean_text_for_tts(text):
    """Clean text for better TTS performance"""
    if not text:
        return ""
    
    text = re.sub(r'[^\w\s.,!?;:\'-]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    
    if len(text) > 150:
        sentences = text.replace('!', '.').replace('?', '.').split('.')
        result = ""
        for sentence in sentences:
            if len(result + sentence + ".") <= 140:
                result += sentence.strip() + ". "
            else:
                break
        text = result.strip() if result else text[:140]
    
    return text

def speak_powershell(text):
    """PowerShell SAPI method"""
    try:
        safe_text = text.replace('"', "'").replace('`', "'")
        ps_command = f'''
        Add-Type -AssemblyName System.Speech
        $synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
        $synth.Rate = 2
        $synth.Volume = 100
        $synth.Speak("{safe_text}")
        $synth.Dispose()
        '''
        result = subprocess.run(
            ["powershell", "-Command", ps_command],
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        return result.returncode == 0
    except Exception:
        return False

def speak_pyttsx3(text):
    """pyttsx3 method"""
    try:
        if tts_engine:
            tts_engine.say(text)
            tts_engine.runAndWait()
            return True
    except Exception:
        pass
    try:
        engine = pyttsx3.init()
        engine.setProperty('rate', 160)
        engine.setProperty('volume', 0.9)
        engine.say(text)
        engine.runAndWait()
        engine.stop()
        return True
    except Exception:
        return False

def speak_windows_sapi(text):
    """Windows SAPI via VBS script"""
    try:
        safe_text = text.replace('"', '').replace("'", "")
        vbs_script = f'''
        Set obj = CreateObject("SAPI.SpVoice")
        obj.Rate = 2
        obj.Volume = 100
        obj.Speak "{safe_text}"
        '''
        with open("temp_tts.vbs", "w") as f:
            f.write(vbs_script)
        result = subprocess.run(
            ["cscript", "//nologo", "temp_tts.vbs"],
            capture_output=True,
            timeout=15,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        try:
            os.remove("temp_tts.vbs")
        except:
            pass
        return result.returncode == 0
    except Exception:
        return False

# === SPEECH RECOGNITION ===
def init_speech_recognition():
    """Initialize speech recognition with optimized settings"""
    global recognizer
    try:
        recognizer = sr.Recognizer()
        recognizer.energy_threshold = 250
        recognizer.dynamic_energy_threshold = True
        recognizer.pause_threshold = 1.0
        recognizer.phrase_time_limit = 10
        print("✅ Speech Recognition initialized")
        return True
    except Exception as e:
        print(f"❌ Speech Recognition Error: {e}")
        return False

def listen_for_wake_word():
    """Listen specifically for wake word with timeout"""
    global is_listening
    
    is_listening = True
    notify_gui('listening')
    
    try:
        with sr.Microphone() as source:
            recognizer.adjust_for_ambient_noise(source, duration=1.0)
            print("👂 Listening for wake word...")
            audio = recognizer.listen(source, timeout=30, phrase_time_limit=5)
        notify_gui('processing')
        query = recognizer.recognize_google(audio).lower()
        is_listening = False
        notify_gui('idle')
        return "sunday" in query
    except sr.WaitTimeoutError:
        is_listening = False
        notify_gui('idle')
        return False
    except Exception as e:
        print(f"❌ Wake word error: {e}")
        is_listening = False
        notify_gui('idle')
        return False

def listen_for_command():
    """Listen for user command after wake word"""
    global is_listening
    
    is_listening = True
    notify_gui('listening')
    
    try:
        with sr.Microphone() as source:
            recognizer.adjust_for_ambient_noise(source, duration=1.0)
            print("🎤 Listening for command...")
            audio = recognizer.listen(source, timeout=12, phrase_time_limit=10)
        notify_gui('processing')
        query = recognizer.recognize_google(audio)
        is_listening = False
        if query and isinstance(query, str) and query.strip():
            notify_gui('idle', user_command=query.strip())
            return query.strip()
        else:
            notify_gui('idle')
            return None
    except sr.WaitTimeoutError:
        print("⏱️ Command timeout")
        is_listening = False
        notify_gui('idle')
        return None
    except sr.UnknownValueError:
        print("🤷 Couldn't understand audio")
        is_listening = False
        notify_gui('idle')
        return None
    except Exception as e:
        print(f"❌ Recognition error: {e}")
        is_listening = False
        notify_gui('idle')
        return None

# === AI CHAT ===
def chat_with_ai(prompt):
    """Get AI response with retry/backoff and logged error details"""
    notify_gui('processing')
    if not API_KEY:
        error_msg = "No API key found. Set OPENROUTER_API_KEY in the .env file."
        print(f"API Key Error: {error_msg}")
        notify_gui('idle', ai_response=error_msg)
        return error_msg
    data = {
        "model": "mistralai/mistral-7b-instruct:free",
        "messages": [
            {"role": "system", "content": "You are Sunday, an AI assistant created by Majen. Keep responses under 30 words, conversational and helpful. No special characters or formatting."},
            {"role": "user", "content": prompt}
        ],
        "max_tokens": 50,
        "temperature": 0.7
    }
    retries = 3
    base_delay = 1
    for attempt in range(retries):
        try:
            response = requests.post(API_URL, headers=HEADERS, json=data, timeout=10)
            if response.status_code == 200:
                result = response.json()
                answer = result["choices"][0]["message"]["content"].strip()
                answer = re.sub(r'[*_#>\[\]{}|`]', '', answer)
                answer = re.sub(r'\s+', ' ', answer).strip()
                notify_gui('idle', ai_response=answer)
                return answer if answer else "I'm not sure how to respond to that."
            print(f"API error: status {response.status_code}, body: {response.text[:500]}, attempt {attempt + 1}/{retries}")
        except requests.exceptions.Timeout:
            print(f"API timeout on attempt {attempt + 1}/{retries}")
        except requests.exceptions.ConnectionError as e:
            print(f"Connection error on attempt {attempt + 1}/{retries}: {e}")
        except Exception as e:
            print(f"API error: {e!r}, attempt {attempt + 1}/{retries}")
        if attempt < retries - 1:
            time.sleep(base_delay * (2 ** attempt))
    error_msg = "Sorry, I'm having trouble connecting to my AI brain."
    notify_gui('idle', ai_response=error_msg)
    return error_msg
# === SYSTEM COMMANDS ===
def handle_system_command(command):
    """Handle system-specific commands"""
    command_lower = command.lower()
    
    if "shutdown" in command_lower or "shut down" in command_lower:
        speak("Shutting down the system in 5 seconds.")
        time.sleep(2)
        os.system("shutdown /s /t 3")
        return True
    
    elif "restart" in command_lower or "reboot" in command_lower:
        speak("Restarting the system in 5 seconds.")
        time.sleep(2)
        os.system("shutdown /r /t 3")
        return True
    
    elif "open chrome" in command_lower:
        speak("Opening Chrome.")
        chrome_paths = [
            "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
            "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe"
        ]
        for path in chrome_paths:
            if os.path.exists(path):
                subprocess.Popen([path])
                return True
        speak("I couldn't find Chrome on your system.")
        return True
    
    elif "search" in command_lower:
        if "search for" in command_lower:
            query = command_lower.replace("search for", "").strip()
        else:
            query = command_lower.replace("search", "").strip()
        if query:
            speak(f"Searching for {query}")
            url = f"https://www.google.com/search?q={query.replace(' ', '+')}"
            webbrowser.open(url)
        else:
            speak("What would you like me to search for?")
        return True
    
    elif "time" in command_lower or "what time" in command_lower:
        current_time = datetime.now().strftime("%I:%M %p")
        speak(f"It's {current_time}")
        return True
    
    elif "date" in command_lower or "what date" in command_lower:
        current_date = datetime.now().strftime("%B %d, %Y")
        speak(f"Today is {current_date}")
        return True
    
    return False

# === MAIN LOOP ===
def main():
    """Main Sunday assistant loop"""
    print("🚀 Starting Sunday Assistant...")
    print(f"📡 GUI Status File: {os.environ.get('SUNDAY_STATUS_FILE', 'Not connected')}")
    
    if not init_tts():
        print("❌ TTS initialization failed")
        return
    
    if not init_speech_recognition():
        print("❌ Speech recognition initialization failed")
        return
    
    initial_message = "Sunday assistant is now online and ready."
    speak(initial_message)
    time.sleep(0.5)
    notify_gui('idle', ai_response=initial_message)
    
    try:
        while True:
            print("\n🌙 Waiting for wake word 'Sunday'...")
            if listen_for_wake_word():
                print("🌅 Wake word detected!")
                speak("Yes, how can I help you?")
                conversation_active = True
                conversation_timeout = 0
                
                while conversation_active and conversation_timeout < 3:
                    command = listen_for_command()
                    if not command:
                        conversation_timeout += 1
                        if conversation_timeout >= 2:
                            speak("I didn't hear anything. Going back to sleep.")
                            conversation_active = False
                        continue
                    conversation_timeout = 0
                    command_lower = command.lower()
                    
                    if any(word in command_lower for word in ["exit", "quit", "stop", "bye", "sleep", "that's all", "thank you", "goodbye", "go to sleep"]):
                        speak("Going back to sleep. Say Sunday to wake me up.")
                        conversation_active = False
                        continue
                    
                    # Log user command immediately
                    notify_gui('processing', user_command=command)
                    time.sleep(0.1)  # Small delay to ensure GUI processes command
                    
                    if handle_system_command(command):
                        continue
                    
                    print(f"🧠 Getting AI response for: {command}")
                    response = chat_with_ai(command)
                    if response:
                        speak(response)
                    else:
                        speak("I'm sorry, I couldn't process that request.")
                    time.sleep(0.5)
                print("💤 Conversation ended")
            time.sleep(0.1)
    except KeyboardInterrupt:
        print("\n🛑 Sunday shutting down...")
        speak("Goodbye!")
        notify_gui('idle')
    except Exception as e:
        print(f"❌ Fatal error: {e}")
        speak("There was a critical error. Shutting down.")
        notify_gui('idle')
if __name__ == "__main__":
    main()