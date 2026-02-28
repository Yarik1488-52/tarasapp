import tkinter as tk
from tkinter import messagebox, scrolledtext, simpledialog, filedialog
import paho.mqtt.client as mqtt
import sqlite3, json, os, threading, cv2, base64
from PIL import Image, ImageTk, ImageDraw, ImageOps

APP_DATA = os.getenv('APPDATA')
DB_PATH = os.path.join(APP_DATA, "taras_v18.db")
CONFIG_PATH = os.path.join(APP_DATA, "taras_cfg.json")
BROKER = "broker.emqx.io"

class TarasV18:
    def __init__(self, root):
        self.root = root
        self.root.title("Taras Messenger V18 Titanium")
        self.root.geometry("1100x800")
        self.root.configure(bg="#0e1621")
        try: self.root.iconbitmap("logo.ico")
        except: pass

        self.user = None
        self.target = None
        self.is_video_on = False
        
        self.init_db()
        self.auto_login()

    def make_circle(self, image_path_or_b64, size=(80, 80)):
        """Перетворює фото на кругле"""
        try:
            if len(image_path_or_b64) > 500: # Це base64
                import io
                img = Image.open(io.BytesIO(base64.b64decode(image_path_or_b64)))
            else: # Це шлях до файлу
                img = Image.open(image_path_or_b64)
            
            img = ImageOps.fit(img, size, centering=(0.5, 0.5))
            mask = Image.new('L', size, 0)
            draw = ImageDraw.Draw(mask)
            draw.ellipse((0, 0) + size, fill=255)
            
            output = Image.new('RGBA', size, (0, 0, 0, 0))
            output.paste(img, (0, 0), mask=mask)
            return ImageTk.PhotoImage(output)
        except:
            return None

    def init_db(self):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('CREATE TABLE IF NOT EXISTS users (name TEXT PRIMARY KEY, pass TEXT, avatar TEXT)')
        c.execute('CREATE TABLE IF NOT EXISTS contacts (owner TEXT, name TEXT)')
        c.execute('CREATE TABLE IF NOT EXISTS msgs (f_from TEXT, t_to TEXT, txt TEXT)')
        conn.commit(); conn.close()

    def auto_login(self):
        if os.path.exists(CONFIG_PATH):
            with open(CONFIG_PATH, 'r') as f: self.start_app(json.load(f).get("user"))
        else: self.login_ui()

    def login_ui(self):
        self.f_auth = tk.Frame(self.root, bg="#17212b", padx=50, pady=50)
        self.f_auth.place(relx=0.5, rely=0.5, anchor="center")
        tk.Label(self.f_auth, text="TITANIUM LOGIN", fg="#6ab3f3", bg="#17212b", font=("Arial", 14)).pack(pady=10)
        self.u_ent = tk.Entry(self.f_auth, font=("Arial", 12), justify="center"); self.u_ent.pack(pady=5)
        self.p_ent = tk.Entry(self.f_auth, font=("Arial", 12), show="*", justify="center"); self.p_ent.pack(pady=5)
        tk.Button(self.f_auth, text="УВІЙТИ", bg="#2481cc", fg="white", command=self.process_auth).pack(pady=20)

    def process_auth(self):
        u, p = self.u_ent.get().strip(), self.p_ent.get().strip()
        conn = sqlite3.connect(DB_PATH); c = conn.cursor()
        c.execute('SELECT pass FROM users WHERE name=?', (u,))
        row = c.fetchone()
        if row and row[0] == p: self.start_app(u)
        elif not row:
            c.execute('INSERT INTO users VALUES (?, ?, ?)', (u, p, None))
            conn.commit(); self.start_app(u)
        else: messagebox.showerror("Err", "Пароль невірний")
        conn.close()

    def start_app(self, username):
        self.user = username
        with open(CONFIG_PATH, 'w') as f: json.dump({"user": username}, f)
        if hasattr(self, 'f_auth'): self.f_auth.destroy()
        
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self.client.on_message = self.on_message
        self.client.connect(BROKER, 1883)
        self.client.subscribe(f"taras/v18/{self.user}/#")
        threading.Thread(target=self.client.loop_forever, daemon=True).start()
        self.main_ui()

    def main_ui(self):
        # Sidebar
        side = tk.Frame(self.root, bg="#17212b", width=280)
        side.pack(side="left", fill="y")
        
        self.av_box = tk.Label(side, bg="#17212b"); self.av_box.pack(pady=20)
        self.update_my_avatar()

        tk.Label(side, text=f"@{self.user}", fg="white", bg="#17212b", font=("Arial", 10, "bold")).pack()
        
        self.l_box = tk.Listbox(side, bg="#17212b", fg="white", font=("Arial", 12), bd=0, selectbackground="#2b5278")
        self.l_box.pack(fill="both", expand=True, padx=10, pady=10)
        self.l_box.bind('<<ListboxSelect>>', self.select_chat)
        
        tk.Button(side, text="+ КОНТАКТ", bg="#2481cc", fg="white", command=self.add_contact).pack(fill="x", padx=15, pady=10)

        # Work area
        self.work = tk.Frame(self.root, bg="#0e1621")
        self.work.pack(side="right", fill="both", expand=True)
        
        head = tk.Frame(self.work, bg="#17212b", height=70)
        head.pack(fill="x")
        self.info = tk.Label(head, text="Виберіть чат", fg="white", bg="#17212b", font=("Arial", 12, "bold"))
        self.info.pack(side="left", padx=20)
        
        tk.Button(head, text="⚙", bg="#17212b", fg="#6ab3f3", font=("Arial", 20), bd=0, command=self.open_settings).pack(side="right", padx=15)
        tk.Button(head, text="📞", bg="#17212b", fg="#28a745", font=("Arial", 20), bd=0, command=self.call_btn).pack(side="right", padx=5)

        self.display = scrolledtext.ScrolledText(self.work, bg="#0e1621", fg="white", state='disabled', font=("Arial", 12), bd=0)
        self.display.pack(fill="both", expand=True, padx=10, pady=10)

        entry_f = tk.Frame(self.work, bg="#17212b")
        entry_f.pack(fill="x")
        self.ent = tk.Entry(entry_f, bg="#242f3d", fg="white", font=("Arial", 14), bd=0, insertbackground="white")
        self.ent.pack(side="left", fill="x", expand=True, padx=20, pady=25)
        self.ent.bind("<Return>", lambda e: self.send_msg())
        
        self.refresh_contacts()

    def update_my_avatar(self):
        b64 = self.get_av_b64(self.user)
        if b64:
            img = self.make_circle(b64, (100, 100))
            self.av_box.config(image=img); self.av_box.image = img
        else:
            self.av_box.config(text="👤", font=("Arial", 50), fg="#6ab3f3")

    def show_call_ui(self, name, mode, av_data):
        self.win_call = tk.Toplevel(self.root)
        self.win_call.geometry("400x550")
        self.win_call.configure(bg="#1c2733")
        self.win_call.overrideredirect(True)
        
        # Центрування
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        self.win_call.geometry(f"+{int(sw/2-200)}+{int(sh/2-275)}")

        # КРУГЛА АВАТАРКА У ВИКЛИКУ
        av_lbl = tk.Label(self.win_call, bg="#1c2733")
        av_lbl.pack(pady=50)
        
        if av_data:
            img = self.make_circle(av_data, (200, 200)) # Велике коло
            av_lbl.config(image=img); av_lbl.image = img
        else:
            tk.Label(av_lbl, text="👤", font=("Arial", 100), fg="#6ab3f3", bg="#1c2733").pack()

        tk.Label(self.win_call, text=f"@{name}", fg="white", font=("Arial", 20, "bold"), bg="#1c2733").pack()
        status_lbl = tk.Label(self.win_call, text="Вхідний виклик...", fg="#aaa", bg="#1c2733")
        status_lbl.pack(pady=10)

        btn_f = tk.Frame(self.win_call, bg="#1c2733")
        btn_f.pack(side="bottom", pady=40)

        if mode == "incoming":
            def acc():
                self.client.publish(f"taras/v18/{name}/call", json.dumps({"action": "accept", "from": self.user}))
                self.win_call.destroy(); self.is_video_on = True
                threading.Thread(target=self.run_video, daemon=True).start()
            tk.Button(btn_f, text="ПРИЙНЯТИ", bg="#28a745", fg="white", font=("Arial", 12), width=15, command=acc).pack(side="left", padx=10)
        
        tk.Button(btn_f, text="ВІДХИЛИТИ", bg="#d9534f", fg="white", font=("Arial", 12), width=15, command=self.win_call.destroy).pack(side="right", padx=10)

    def call_btn(self):
        if not self.target: return
        my_av = self.get_av_b64(self.user)
        self.client.publish(f"taras/v18/{self.target}/call", json.dumps({"action": "request", "from": self.user, "av": my_av}))
        self.show_call_ui(self.target, "outgoing", None)

    def on_message(self, client, userdata, msg):
        data = json.loads(msg.payload.decode())
        sender = data.get('from')
        if "msg" in msg.topic:
            self.save_msg(sender, self.user, data['txt'])
            if self.target == sender: self.root.after(0, self.refresh_chat)
        elif "call" in msg.topic:
            if data['action'] == 'request':
                self.root.after(0, lambda: self.show_call_ui(sender, "incoming", data.get('av')))
            elif data['action'] == 'accept':
                if hasattr(self, 'win_call'): self.win_call.destroy()
                self.is_video_on = True
                threading.Thread(target=self.run_video, daemon=True).start()

    def open_settings(self):
        s_win = tk.Toplevel(self.root); s_win.geometry("300x400"); s_win.configure(bg="#1c2733")
        tk.Button(s_win, text="ОБРАТИ ФОТО", command=self.change_av, width=20).pack(pady=30)
        tk.Button(s_win, text="ВИЙТИ", command=self.logout, bg="red", fg="white").pack(pady=20)

    def change_av(self):
        p = filedialog.askopenfilename()
        if p:
            img = Image.open(p).resize((400, 400))
            import io
            buffer = io.BytesIO()
            img.save(buffer, format="PNG")
            b64 = base64.b64encode(buffer.getvalue()).decode('utf-8')
            conn = sqlite3.connect(DB_PATH)
            conn.execute('UPDATE users SET avatar=? WHERE name=?', (b64, self.user))
            conn.commit(); conn.close()
            self.update_my_avatar()

    def get_av_b64(self, name):
        conn = sqlite3.connect(DB_PATH); c = conn.cursor()
        c.execute('SELECT avatar FROM users WHERE name=?', (name,))
        res = c.fetchone(); conn.close()
        return res[0] if res else None

    def save_msg(self, f, t, x):
        conn = sqlite3.connect(DB_PATH); conn.execute('INSERT INTO msgs VALUES (?, ?, ?)', (f, t, x))
        conn.commit(); conn.close()

    def refresh_chat(self):
        self.display.config(state='normal'); self.display.delete('1.0', tk.END)
        conn = sqlite3.connect(DB_PATH); c = conn.cursor()
        c.execute('SELECT f_from, txt FROM msgs WHERE (f_from=? AND t_to=?) OR (f_from=? AND t_to=?)', (self.user, self.target, self.target, self.user))
        for r in c.fetchall():
            self.display.insert(tk.END, f"{r[0]}: {r[1]}\n")
        self.display.config(state='disabled'); self.display.see(tk.END)

    def send_msg(self):
        txt = self.ent.get().strip()
        if txt and self.target:
            self.client.publish(f"taras/v18/{self.target}/msg", json.dumps({"from": self.user, "txt": txt}))
            self.save_msg(self.user, self.target, txt); self.ent.delete(0, tk.END); self.refresh_chat()

    def add_contact(self):
        n = simpledialog.askstring("Додати", "Нікнейм:")
        if n:
            conn = sqlite3.connect(DB_PATH); conn.execute('INSERT INTO contacts VALUES (?, ?)', (self.user, n))
            conn.commit(); conn.close(); self.refresh_contacts()

    def refresh_contacts(self):
        self.l_box.delete(0, tk.END)
        conn = sqlite3.connect(DB_PATH); c = conn.cursor()
        c.execute('SELECT name FROM contacts WHERE owner=?', (self.user,))
        for r in c.fetchall(): self.l_box.insert(tk.END, r[0])
        conn.close()

    def select_chat(self, e):
        sel = self.l_box.curselection()
        if sel:
            self.target = self.l_box.get(sel[0])
            self.info.config(text=f"Чат з @{self.target}"); self.refresh_chat()

    def run_video(self):
        cap = cv2.VideoCapture(0)
        while self.is_video_on:
            ret, frame = cap.read()
            if ret:
                cv2.imshow("Titanium Video Call", frame)
                if cv2.waitKey(1) & 0xFF == ord('q'): break
            else: break
        self.is_video_on = False; cap.release(); cv2.destroyAllWindows()

    def logout(self):
        if os.path.exists(CONFIG_PATH): os.remove(CONFIG_PATH)
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    app = TarasV18(root)
    root.mainloop()
