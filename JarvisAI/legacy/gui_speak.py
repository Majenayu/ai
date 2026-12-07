import tkinter as tk
from tkinter import ttk, scrolledtext
import json
import os
import threading
import time
from datetime import datetime
import subprocess
from PIL import Image, ImageTk
import queue
import math
import random

class SpeakModeDashboard:
    def __init__(self, root):
        self.root = root
        self.root.title("Sunday Assistant - Speak Mode")
        self.root.attributes('-fullscreen', True)
        self.root.configure(bg="#0a0a1a")
        
        self.queue = queue.Queue()
        self.status_file = "sunday_status.json"
        os.environ['SUNDAY_STATUS_FILE'] = self.status_file
        
        self.vibration_active = False
        self.vibration_offset = 0
        self.animation_time = 0
        self.particles = []
        self.is_speaking = False
        self.is_listening = False
        self.is_minimized = False
        self.drag_start_x = 0
        self.drag_start_y = 0
        self.last_user_input = None
        self.last_ai_response = None
        self.last_timestamp = 0
        self.assistant_process = None
        
        self.setup_styles()
        self.create_widgets()
        self.start_assistant()
        self.load_initial_history()
        self.animate_button()
        self.animate_particles()
        self.monitor_status()
        
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.root.bind('<Escape>', lambda e: self.on_closing())

    def setup_styles(self):
        style = ttk.Style()
        style.theme_use('clam')
        
        style.configure('TFrame', background='#0a0a1a')
        style.configure('TLabel', background='#0a0a1a', foreground='#00eeff', font=('Orbitron', 14))
        style.configure('Header.TLabel', font=('Orbitron', 32, 'bold'), foreground='#00ffcc')
        style.configure('Status.TLabel', font=('Orbitron', 18), foreground='#33ffcc')
        style.configure('TButton', 
                       background='#00ccff', 
                       foreground='#000000',
                       font=('Orbitron', 14, 'bold'),
                       padding=15,
                       borderwidth=0)
        style.map('TButton',
                 background=[('active', '#00aaff')],
                 foreground=[('active', '#000000')])
        style.configure('Indicator.TFrame', background='#0a0a1a')
        style.configure('Titlebar.TButton',
                       background='#0a0a1a',
                       foreground='#00eeff',
                       font=('Orbitron', 12))
        style.map('Titlebar.TButton',
                 background=[('active', '#1a1a2a')],
                 foreground=[('active', '#33ffcc')])

    def create_widgets(self):
        titlebar_frame = ttk.Frame(self.root, style='Indicator.TFrame')
        titlebar_frame.pack(fill=tk.X)

        close_button = ttk.Button(titlebar_frame, text="✕", command=self.on_closing,
                                style='Titlebar.TButton', width=3)
        close_button.pack(side=tk.RIGHT, padx=5, pady=5)

        minimize_button = ttk.Button(titlebar_frame, text="—", command=self.toggle_minimize,
                                  style='Titlebar.TButton', width=3)
        minimize_button.pack(side=tk.RIGHT, padx=5)

        self.main_frame = ttk.Frame(self.root, padding=30, style='Indicator.TFrame')
        self.main_frame.pack(fill=tk.BOTH, expand=True)

        header_label = ttk.Label(self.main_frame, text="S.U.N.D.A.Y. - Speak Mode", style='Header.TLabel')
        header_label.pack(pady=20)

        self.circle_canvas = tk.Canvas(self.main_frame, width=300, height=300, bg='#0a0a1a', highlightthickness=0)
        self.circle_canvas.pack(pady=20)

        status_frame = ttk.Frame(self.main_frame, style='Indicator.TFrame')
        status_frame.pack(fill=tk.X, pady=15)

        self.status_label = ttk.Label(status_frame, text="Initializing...", style='Status.TLabel')
        self.status_label.pack(side=tk.LEFT, padx=30)
        
        self.indicator_canvas = tk.Canvas(status_frame, width=40, height=40, bg='#0a0a1a', highlightthickness=0)
        self.indicator_canvas.pack(side=tk.RIGHT, padx=30)
        self.indicator = self.indicator_canvas.create_oval(5, 5, 35, 35, fill='', outline='#00eeff', width=3)

        history_frame = ttk.Frame(self.main_frame)
        history_frame.pack(fill=tk.BOTH, expand=True, pady=15)

        ttk.Label(history_frame, text="Conversation Log", font=('Orbitron', 14)).pack(anchor=tk.W)
        self.history_text = scrolledtext.ScrolledText(
            history_frame,
            height=10,
            bg='#1a1a2a',
            fg='#00eeff',
            font=('Orbitron', 12),
            insertbackground='#00eeff',
            relief=tk.FLAT,
            wrap=tk.WORD
        )
        self.history_text.pack(fill=tk.BOTH, expand=True, pady=10)
        self.history_text.config(state='disabled')

        button_frame = ttk.Frame(self.main_frame)
        button_frame.pack(fill=tk.X, pady=20)

        ttk.Button(button_frame, text="Activate", command=self.start_listening).pack(side=tk.LEFT, padx=15)
        ttk.Button(button_frame, text="Deactivate", command=self.stop_assistant).pack(side=tk.LEFT, padx=15)
        ttk.Button(button_frame, text="Clear Log", command=self.clear_history).pack(side=tk.LEFT, padx=15)

        self.minimized_canvas = tk.Canvas(self.root, width=160, height=160, bg='black', highlightthickness=0, bd=0)
        self.minimized_canvas.bind('<Button-1>', self.start_drag)
        self.minimized_canvas.bind('<B1-Motion>', self.drag_window)
        self.minimized_canvas.bind('<Double-Button-1>', self.toggle_minimize)
        self.minimized_canvas.place_forget()

    def load_initial_history(self):
        try:
            with open("chat_history.json", 'r') as f:
                content = f.read().strip()
                if content:
                    history = json.loads(content)
                    for entry in history:
                        if entry.get('user_command'):
                            self.add_to_history(f"User: {entry['user_command']}")
                        if entry.get('ai_response'):
                            self.add_to_history(f"AI: {entry['ai_response']}")
        except Exception as e:
            print(f"Error loading initial chat history: {e}")

    def draw_circular_button(self):
        self.circle_canvas.delete("all")
        
        self.animation_time = time.time()
        center_x = 150
        center_y = 150
        
        if self.is_speaking:
            main_color = '#0040ff'
            ring_color = '#4080ff'
            glow_color = '#2060ff'
        elif self.is_listening:
            main_color = '#ff0040'
            ring_color = '#ff4080'
            glow_color = '#ff2060'
        elif self.assistant_process and self.assistant_process.poll() is None:
            main_color = '#00ff88'
            ring_color = '#40ffaa'
            glow_color = '#20ff99'
        else:
            main_color = '#ffd700'
            ring_color = '#ffe55c'
            glow_color = '#ffd733'
        
        if (self.is_speaking or self.is_listening) and self.vibration_active:
            wave_speed = 35 if self.is_speaking else 20
            wave_count = 10 if self.is_speaking else 6
            max_radius = 130
            
            for i in range(wave_count):
                wave_phase = (self.animation_time * wave_speed + i * 0.8) % (2 * math.pi)
                wave_radius = 60 + (wave_phase / (2 * math.pi)) * max_radius
                wave_alpha = max(0.1, 0.9 - (wave_phase / (2 * math.pi)))
                
                if wave_radius < max_radius:
                    if self.is_speaking:
                        wave_radius += math.sin(self.animation_time * 40 + i) * 5
                        wave_width = max(2, int(6 * wave_alpha))
                    else:
                        wave_width = max(1, int(4 * wave_alpha))
                    
                    wave_color = self.get_faded_color(main_color, wave_alpha)
                    
                    self.circle_canvas.create_oval(
                        center_x - wave_radius, center_y - wave_radius,
                        center_x + wave_radius, center_y + wave_radius,
                        fill='', outline=wave_color, width=wave_width,
                        tags="ripple"
                    )
            
            if self.is_speaking:
                self.vibration_offset = math.sin(self.animation_time * 25) * 3
                pulse_size = 2 + abs(math.sin(self.animation_time * 20)) * 3
                
                for pulse_ring in range(3):
                    pulse_radius = 80 + pulse_ring * 8 + pulse_size
                    pulse_alpha = 0.7 - pulse_ring * 0.2
                    pulse_color = self.get_faded_color(main_color, pulse_alpha)
                    
                    if pulse_radius < 120:
                        self.circle_canvas.create_oval(
                            center_x - pulse_radius, center_y - pulse_radius,
                            center_x + pulse_radius, center_y + pulse_radius,
                            fill='', outline=pulse_color, width=2,
                            tags="pulse"
                        )
        
        button_center_x = center_x + (self.vibration_offset if self.vibration_active else 0)
        button_center_y = center_y + (self.vibration_offset * 0.3 if self.vibration_active else 0)
        
        glow_size = 90 + (6 if self.vibration_active else 0)
        self.circle_canvas.create_oval(
            button_center_x - glow_size, button_center_y - glow_size,
            button_center_x + glow_size, button_center_y + glow_size,
            fill='', outline=self.get_faded_color(glow_color, 0.3), width=2
        )
        
        self.circle_canvas.create_oval(
            button_center_x - 80, button_center_y - 80,
            button_center_x + 80, button_center_y + 80,
            fill='', outline=ring_color, width=3
        )
        
        button_size = 60
        self.circle_canvas.create_oval(
            button_center_x - button_size, button_center_y - button_size,
            button_center_x + button_size, button_center_y + button_size,
            fill=main_color, outline='white', width=3
        )
        
        self.circle_canvas.create_oval(
            button_center_x - 50, button_center_y - 50,
            button_center_x + 50, button_center_y + 50,
            fill='', outline='white', width=2
        )
        
        self.circle_canvas.create_text(
            button_center_x, center_y, text="SPEAK", fill='white', 
            font=('Orbitron', 12, 'bold')
        )

    def draw_minimized_view(self):
        self.minimized_canvas.delete("all")
        
        self.animation_time = time.time()
        center_x = 80
        center_y = 80
        
        if self.is_speaking:
            main_color = '#0040ff'
            ring_color = '#4080ff'
            glow_color = '#2060ff'
        elif self.is_listening:
            main_color = '#ff0040'
            ring_color = '#ff4080'
            glow_color = '#ff2060'
        elif self.assistant_process and self.assistant_process.poll() is None:
            main_color = '#00ff88'
            ring_color = '#40ffaa'
            glow_color = '#20ff99'
        else:
            main_color = '#ffd700'
            ring_color = '#ffe55c'
            glow_color = '#ffd733'
        
        if (self.is_speaking or self.is_listening) and self.vibration_active:
            wave_speed = 35 if self.is_speaking else 20
            wave_count = 10 if self.is_speaking else 6
            max_radius = 70
            
            for i in range(wave_count):
                wave_phase = (self.animation_time * wave_speed + i * 0.8) % (2 * math.pi)
                wave_radius = 25 + (wave_phase / (2 * math.pi)) * max_radius
                wave_alpha = max(0.1, 0.9 - (wave_phase / (2 * math.pi)))
                
                if wave_radius < max_radius:
                    if self.is_speaking:
                        wave_radius += math.sin(self.animation_time * 40 + i) * 3
                        wave_width = max(2, int(6 * wave_alpha))
                    else:
                        wave_width = max(1, int(4 * wave_alpha))
                    
                    wave_color = self.get_faded_color(main_color, wave_alpha)
                    
                    self.minimized_canvas.create_oval(
                        center_x - wave_radius, center_y - wave_radius,
                        center_x + wave_radius, center_y + wave_radius,
                        fill='', outline=wave_color, width=wave_width,
                        tags="ripple"
                    )
            
            if self.is_speaking:
                self.vibration_offset = math.sin(self.animation_time * 25) * 2
                pulse_size = 2 + abs(math.sin(self.animation_time * 20)) * 2
                
                for pulse_ring in range(3):
                    pulse_radius = 38 + pulse_ring * 5 + pulse_size
                    pulse_alpha = 0.7 - pulse_ring * 0.2
                    pulse_color = self.get_faded_color(main_color, pulse_alpha)
                    
                    if pulse_radius < 65:
                        self.minimized_canvas.create_oval(
                            center_x - pulse_radius, center_y - pulse_radius,
                            center_x + pulse_radius, center_y + pulse_radius,
                            fill='', outline=pulse_color, width=2,
                            tags="pulse"
                        )
        
        button_center_x = center_x + (self.vibration_offset if self.vibration_active else 0)
        button_center_y = center_y + (self.vibration_offset * 0.3 if self.vibration_active else 0)
        
        glow_size = 45 + (4 if self.vibration_active else 0)
        self.minimized_canvas.create_oval(
            button_center_x - glow_size, button_center_y - glow_size,
            button_center_x + glow_size, button_center_y + glow_size,
            fill='', outline=self.get_faded_color(glow_color, 0.3), width=1
        )
        
        self.minimized_canvas.create_oval(
            button_center_x - 38, button_center_y - 38,
            button_center_x + 38, button_center_y + 38,
            fill='', outline=ring_color, width=2
        )
        
        button_size = 30
        self.minimized_canvas.create_oval(
            button_center_x - button_size, button_center_y - button_size,
            button_center_x + button_size, button_center_y + button_size,
            fill=main_color, outline='white', width=2
        )
        
        self.minimized_canvas.create_oval(
            button_center_x - 25, button_center_y - 25,
            button_center_x + 25, button_center_y + 25,
            fill='', outline='white', width=1
        )
        
        self.minimized_canvas.create_text(
            button_center_x, button_center_y - 2, text="SPK", fill='white', 
            font=('Orbitron', 8, 'bold')
        )
        
        dot_size = 2 + (1 if self.vibration_active else 0)
        self.minimized_canvas.create_oval(
            button_center_x - dot_size, button_center_y + 8 - dot_size,
            button_center_x + dot_size, button_center_y + 8 + dot_size,
            fill='white', outline=''
        )

    def get_faded_color(self, color, alpha):
        color = color.lstrip('#')
        r, g, b = tuple(int(color[i:i+2], 16) for i in (0, 2, 4))
        new_r = int(r * alpha)
        new_g = int(g * alpha)
        new_b = int(b * alpha)
        return f"#{new_r:02x}{new_g:02x}{new_b:02x}"

    def start_vibration(self):
        if not self.vibration_active:
            self.vibration_active = True
            self.animate_button()

    def stop_vibration(self):
        self.vibration_active = False

    def animate_button(self):
        if self.vibration_active:
            if self.is_minimized:
                self.draw_minimized_view()
            else:
                self.draw_circular_button()
            self.root.after(20, self.animate_button)
        else:
            if self.is_minimized:
                self.draw_minimized_view()
            else:
                self.draw_circular_button()

    def animate_particles(self):
        if not self.is_minimized:
            center_x, center_y = 150, 150
            for particle in self.particles[:]:
                particle['angle'] += particle['speed']
                particle['radius'] += 0.5 if particle['direction'] == 1 else -0.5
                if particle['radius'] > 130 or particle['radius'] < 80:
                    particle['direction'] *= -1
                
                x = center_x + particle['radius'] * math.cos(math.radians(particle['angle']))
                y = center_y + particle['radius'] * math.sin(math.radians(particle['angle']))
                self.circle_canvas.coords(particle['id'], x-3, y-3, x+3, y+3)
            
            if random.random() < 0.1 and len(self.particles) < 20:
                self.add_particle(center_x, center_y)
        
        self.root.after(30, self.animate_particles)

    def add_particle(self, center_x, center_y):
        angle = random.randint(0, 360)
        radius = random.randint(80, 110)
        particle = self.circle_canvas.create_oval(
            center_x-3, center_y-3, center_x+3, center_y+3,
            fill='#33ffcc', outline=''
        )
        self.particles.append({
            'id': particle,
            'angle': angle,
            'radius': radius,
            'speed': random.uniform(1, 3),
            'direction': 1
        })

    def start_assistant(self):
        try:
            self.assistant_process = subprocess.Popen(
                ['python', 'assistant1.py'],
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            self.status_label.configure(text="System Online")
        except Exception as e:
            self.status_label.configure(text="System Error")
            self.add_to_history(f"AI: Error starting assistant: {e}")
            print(f"[{datetime.now().strftime('%H:%M:%S')}] AI: Error starting assistant: {e}")

    def stop_assistant(self):
        if self.assistant_process:
            self.assistant_process.terminate()
            self.assistant_process = None
            self.status_label.configure(text="System Offline")
            self.indicator_canvas.itemconfig(self.indicator, fill='', outline='#ff3333')
            self.stop_vibration()
            self.add_to_history("AI: Sunday assistant stopped.")
            print(f"[{datetime.now().strftime('%H:%M:%S')}] AI: Sunday assistant stopped.")

    def start_listening(self):
        self.status_label.configure(text="Listening...")
        self.indicator_canvas.itemconfig(self.indicator, fill='#00ff88', outline='#33ffaa')

    def start_drag(self, event):
        if self.is_minimized:
            self.drag_start_x = event.x
            self.drag_start_y = event.y

    def drag_window(self, event):
        if self.is_minimized:
            x = self.root.winfo_x() + event.x - self.drag_start_x
            y = self.root.winfo_y() + event.y - self.drag_start_y
            self.root.geometry(f"+{x}+{y}")

    def toggle_minimize(self, event=None):
        if not self.is_minimized:
            self.is_minimized = True
            self.root.attributes('-fullscreen', False)
            self.root.overrideredirect(True)
            self.root.configure(bg='black')
            self.root.wm_attributes("-transparentcolor", "black")
            self.root.attributes('-topmost', True)
            
            screen_width = self.root.winfo_screenwidth()
            screen_height = self.root.winfo_screenheight()
            self.root.geometry(f"160x160+{screen_width-170}+10")
            
            self.main_frame.pack_forget()
            self.minimized_canvas.place(x=0, y=0)
            self.draw_minimized_view()
        else:
            self.is_minimized = False
            self.minimized_canvas.place_forget()
            self.root.wm_attributes("-transparentcolor", "")
            self.root.configure(bg='#0a0a1a')
            self.root.overrideredirect(False)
            self.root.attributes('-fullscreen', True)
            self.main_frame.pack(fill=tk.BOTH, expand=True)
            self.draw_circular_button()

    def monitor_status(self):
        try:
            if os.path.exists(self.status_file):
                with open(self.status_file, 'r') as f:
                    content = f.read().strip()
                    if not content:
                        self.root.after(100, self.monitor_status)
                        return
                    data = json.loads(content)
                    action = data.get('action', 'unknown')
                    timestamp = data.get('timestamp', time.time())
                    user_command = data.get('user_command', '')
                    ai_response = data.get('ai_response', '')
                    mode = data.get('mode', 'speak')
                    
                    if timestamp <= self.last_timestamp:
                        self.root.after(100, self.monitor_status)
                        return
                    self.last_timestamp = timestamp
                    
                    print(f"[{datetime.now().strftime('%H:%M:%S')}] Status file: action={action}, user_command='{user_command}', ai_response='{ai_response}', mode={mode}")
                    
                    if mode != "speak":
                        self.on_closing()
                        return
                    
                    status_text = action.capitalize()
                    self.status_label.configure(text=status_text)
                    
                    old_speaking = self.is_speaking
                    old_listening = self.is_listening
                    self.is_speaking = action == 'speaking'
                    self.is_listening = action == 'listening'
                    
                    if self.is_speaking or self.is_listening:
                        if not (old_speaking or old_listening):
                            self.start_vibration()
                    else:
                        if old_speaking or old_listening:
                            self.stop_vibration()
                    
                    if user_command and user_command != self.last_user_input:
                        self.last_user_input = user_command
                        self.add_to_history(f"User: {user_command}")
                    
                    if ai_response and ai_response != self.last_ai_response:
                        self.last_ai_response = ai_response
                        self.add_to_history(f"AI: {ai_response}")
                    
                    colors = {
                        'listening': ('#00ff88', '#33ffaa'),
                        'speaking': ('#00ccff', '#33eeff'),
                        'processing': ('#ffcc00', '#ffee33'),
                        'idle': ('', '#00eeff')
                    }
                    fill, outline = colors.get(action, ('', '#00eeff'))
                    self.indicator_canvas.itemconfig(self.indicator, fill=fill, outline=outline)
                    
                    try:
                        with open(self.status_file, 'w') as f:
                            f.write('')
                    except Exception as e:
                        print(f"[{datetime.now().strftime('%H:%M:%S')}] Error clearing status file: {e}")
            
        except json.JSONDecodeError:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Error: Invalid JSON in status file")
        except Exception as e:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Error reading status file: {e}")
        
        self.root.after(100, self.monitor_status)

    def add_to_history(self, message):
        self.history_text.config(state='normal')
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.history_text.insert(tk.END, f"[{timestamp}] {message}\n")
        self.history_text.see(tk.END)
        self.history_text.config(state='disabled')

    def clear_history(self):
        self.history_text.config(state='normal')
        self.history_text.delete(1.0, tk.END)
        self.history_text.config(state='disabled')
        try:
            with open("chat_history.json", 'w') as f:
                json.dump([], f)
        except Exception as e:
            print(f"Error clearing chat history: {e}")

    def on_closing(self):
        if self.assistant_process:
            self.assistant_process.terminate()
        try:
            if os.path.exists(self.status_file):
                os.remove(self.status_file)
        except:
            pass
        self.stop_vibration()
        self.root.destroy()

def main():
    root = tk.Tk()
    app = SpeakModeDashboard(root)
    root.mainloop()

if __name__ == "__main__":
    main()