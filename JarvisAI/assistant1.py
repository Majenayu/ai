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
last_logged_message = ""
current_mode = "speak"  # Default mode
mode_file = "sunday_mode.json"  # File to persist mode

# Load persisted mode
if os.path.exists(mode_file):
    try:
        with open(mode_file, 'r') as f:
            current_mode = json.load(f).get("mode", "speak")
    except Exception:
        current_mode = "speak"

# === CHAT HISTORY MANAGEMENT ===
def load_chat_history():
    """Load chat history from file"""
    try:
        if os.path.exists(chat_history_file):
            with open(chat_history_file, 'r') as f:
                content = f.read().strip()
                return json.loads(content) if content else []
        return []
    except Exception as e:
        print(f"Error loading chat history: {e}")
        return []

def save_chat_history(history):
    """Save chat history to file"""
    try:
        with status_file_lock:
            temp_file = chat_history_file + '.tmp'
            with open(temp_file, 'w') as f:
                json.dump(history, f)
            os.replace(temp_file, chat_history_file)
    except Exception as e:
        print(f"Error saving chat history: {e}")

def save_mode(mode):
    """Save current mode to file"""
    try:
        with open(mode_file, 'w') as f:
            json.dump({"mode": mode}, f)
    except Exception as e:
        print(f"Error saving mode: {e}")

# === GUI COMMUNICATION ===
def notify_gui(action, user_command=None, ai_response=None, mode=None):
    """Send status updates to GUI with thread-safe file handling"""
    global last_status_timestamp, command_id, last_logged_message
    status_file = os.environ.get('SUNDAY_STATUS_FILE')
    if not status_file:
        return
    
    try:
        with status_file_lock:
            status_data = {
                'action': action,
                'timestamp': time.time(),
                'command_id': command_id,
                'user_command': user_command,
                'ai_response': ai_response,
                'mode': mode or current_mode
            }
            if user_command is not None:
                command_id += 1
            last_status_timestamp = status_data['timestamp']
            temp_file = status_file + '.tmp'
            with open(temp_file, 'w') as f:
                json.dump(status_data, f)
            os.replace(temp_file, status_file)
            
            if user_command and user_command != last_logged_message:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] User: {user_command}")
                last_logged_message = user_command
            elif ai_response and ai_response != last_logged_message:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] AI: {ai_response}")
                last_logged_message = ai_response
                
    except Exception as e:
        print(f"Error notifying GUI: {e}")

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
            notify_gui('processing', user_command=query.strip())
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
    """Get AI response with retry logic and fallback"""
    notify_gui('processing')
    
    # Expanded fallback responses for common queries
    fallback_responses = {
        "capital of india": "The capital of India is New Delhi.",
        "where are you now": "I'm right here in your computer, ready to assist!",
        "how can i help you": "Just keep asking me questions, and I'll do my best to help you!",
        "what's the time now": f"It's {datetime.now().strftime('%I:%M %p')} IST on {datetime.now().strftime('%B %d, %Y')}.",
        "time now": f"It's {datetime.now().strftime('%I:%M %p')} IST on {datetime.now().strftime('%B %d, %Y')}.",
        "date now": f"Today is {datetime.now().strftime('%B %d, %Y')}.",
        "what day is it": f"It's {datetime.now().strftime('%A, %B %d, %Y')}.",
        "test mode": "Test mode is not a valid command. Did you mean 'text mode activate'?",
        "activate test mode": "Activating text mode. Please switch to the text mode GUI.",
        "activate text mode": "Text mode activated. Please switch to the text mode GUI.",
        "activate speaker": "Speak mode is already active. Say 'Sunday' to start."
    }
    
    # Check for fallback response
    prompt_lower = prompt.lower().strip()
    for key in fallback_responses:
        if key in prompt_lower:
            notify_gui('idle', ai_response=fallback_responses[key])
            return fallback_responses[key]
    
    # Validate API key
    if not API_KEY:
        error_msg = "Please set OPENROUTER_API_KEY in the .env file."
        notify_gui('idle', ai_response=error_msg)
        print(f"❌ API Key Error: {error_msg}")
        return error_msg
    
    # Try API with retries and exponential backoff
    retries = 3
    base_delay = 2
    for attempt in range(retries):
        try:
            data = {
                "model": "mistralai/mistral-7b-instruct:free",
                "messages": [
                    {"role": "system", "content": "You are Sunday, an AI assistant created by Majen. Keep responses under 30 words, conversational and helpful. No special characters or formatting."},
                    {"role": "user", "content": prompt}
                ],
                "max_tokens": 50,
                "temperature": 0.7
            }
            
            response = requests.post(API_URL, headers=HEADERS, json=data, timeout=15)
            
            if response.status_code == 200:
                result = response.json()
                answer = result["choices"][0]["message"]["content"].strip()
                answer = re.sub(r'[*_#>\[\]{}|`]', '', answer)
                answer = re.sub(r'\s+', ' ', answer).strip()
                notify_gui('idle', ai_response=answer)
                return answer if answer else "I'm not sure how to respond to that."
            else:
                print(f"API error: Status code {response.status_code}, Body: {response.text[:500]}, Attempt {attempt + 1}/{retries}")
        except requests.exceptions.Timeout:
            print(f"API timeout on attempt {attempt + 1}/{retries}")
        except requests.exceptions.ConnectionError as e:
            print(f"Connection error on attempt {attempt + 1}/{retries}: {e}")
        except Exception as e:
            print(f"API error: {e}, Attempt {attempt + 1}/{retries}")
        
        if attempt < retries - 1:
            delay = base_delay * (2 ** attempt)  # Exponential backoff
            print(f"Retrying in {delay} seconds...")
            time.sleep(delay)
    
    error_msg = "Sorry, I'm having trouble connecting to my AI brain. Please try again later or check your internet."
    notify_gui('idle', ai_response=error_msg)
    print(f"❌ All API attempts failed: {error_msg}")
    return error_msg

# === SYSTEM COMMANDS ===
def handle_system_command(command):
    """Handle system-specific commands and mode switching"""
    global current_mode
    command_lower = command.lower()
    
    # Mode switching with immediate response and persistence
    if "speak mode activate" in command_lower:
        current_mode = "speak"
        save_mode(current_mode)
        notify_gui('mode_change', mode=current_mode)
        speak("Speak mode activated.")
        return True
    elif "text mode activate" in command_lower or "test mode activate" in command_lower:
        current_mode = "text"
        save_mode(current_mode)
        notify_gui('mode_change', mode=current_mode)
        speak("Text mode activated. Please switch to the text mode GUI.")
        return True
    
    # System commands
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
    print(f"🎚️ Initial Mode: {current_mode}")
    
    if not init_tts():
        print("❌ TTS initialization failed")
        return
    
    if not init_speech_recognition():
        print("❌ Speech recognition initialization failed")
        return
    
    initial_message = f"Sunday assistant is now online in {current_mode} mode."
    speak(initial_message)
    time.sleep(0.5)
    notify_gui('idle', ai_response=initial_message, mode=current_mode)
    
    # Load and display chat history
    chat_history = load_chat_history()
    for entry in chat_history:
        notify_gui(entry['type'], user_command=entry.get('user_command'), ai_response=entry.get('ai_response'))
    
    try:
        while True:
            if current_mode == "speak":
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
                        
                        chat_history = load_chat_history()
                        chat_history.append({
                            'type': 'processing',
                            'user_command': command,
                            'timestamp': datetime.now().strftime("%H:%M:%S")
                        })
                        save_chat_history(chat_history)
                        time.sleep(0.1)
                        
                        if handle_system_command(command):
                            continue
                        
                        print(f"🧠 Getting AI response for: {command}")
                        response = chat_with_ai(command)
                        if response:
                            speak(response)
                            chat_history = load_chat_history()
                            chat_history.append({
                                'type': 'idle',
                                'ai_response': response,
                                'timestamp': datetime.now().strftime("%H:%M:%S")
                            })
                            save_chat_history(chat_history)
                        else:
                            speak("I'm sorry, I couldn't process that request.")
                        time.sleep(0.5)
                    print("💤 Conversation ended")
            else:  # Text mode waits for GUI input
                print(f"📝 Running in {current_mode} mode, waiting for text input...")
                time.sleep(0.1)
                chat_history = load_chat_history()
                for entry in chat_history:
                    if entry['timestamp'] > last_status_timestamp:
                        if entry.get('user_command'):
                            command = entry['user_command']
                            notify_gui('processing', user_command=command)
                            if handle_system_command(command):
                                continue
                            response = chat_with_ai(command)
                            if response:
                                speak(response)  # Optional: Remove if text mode shouldn't speak
                                chat_history = load_chat_history()
                                chat_history.append({
                                    'type': 'idle',
                                    'ai_response': response,
                                    'timestamp': datetime.now().strftime("%H:%M:%S")
                                })
                                save_chat_history(chat_history)
                            else:
                                notify_gui('idle', ai_response="I'm sorry, I couldn't process that request.")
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