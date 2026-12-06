import json
import time
import speech_recognition as sr

STATUS_FILE = "sunday_status.json"

def write_status(data):
    data["timestamp"] = time.time()
    with open(STATUS_FILE, "w") as f:
        json.dump(data, f, indent=2)

recognizer = sr.Recognizer()
mic = sr.Microphone()

print("🎤 Listening... say 'hello'")

while True:
    try:
        with mic as source:
            recognizer.adjust_for_ambient_noise(source, duration=0.5)
            audio = recognizer.listen(source)

        text = recognizer.recognize_google(audio).lower()
        print("You said:", text)

        # ONLY SEND WHEN SOMETHING IS HEARD
        write_status({
            "user_command": text
        })

        time.sleep(0.5)

    except sr.UnknownValueError:
        pass
    except Exception as e:
        print("Error:", e)
        time.sleep(1)
