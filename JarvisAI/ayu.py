import pyttsx3

engine = pyttsx3.init()
voices = engine.getProperty('voices')

for i, voice in enumerate(voices):
    print(f"[{i}] {voice.name} - {voice.id}")
    engine.setProperty('voice', voice.id)
    engine.say(f"This is voice number {i}")
    engine.runAndWait()
