import tkinter as tk
from tkinter import ttk, messagebox
import threading, time, subprocess, os, shutil
try:
    import mss
    from PIL import Image, ImageOps, ImageEnhance
    import pytesseract
except ImportError as e:
    raise SystemExit("Установи зависимости: py -m pip install mss pillow pytesseract\n" + str(e))

APP_TITLE = "Steam Sleep Monitor"
CHECK_EVERY = 5
CONFIRM_SECONDS = 30
COUNTDOWN_SECONDS = 15

for candidate in (r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                  r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"):
    if os.path.exists(candidate):
        pytesseract.pytesseract.tesseract_cmd = candidate
        break

class RegionPicker(tk.Toplevel):
    def __init__(self, master, callback):
        super().__init__(master)
        self.callback = callback
        self.attributes("-fullscreen", True)
        self.attributes("-alpha", 0.25)
        self.attributes("-topmost", True)
        self.configure(bg="black")
        self.canvas = tk.Canvas(self, bg="black", cursor="cross", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.create_text(25, 25, anchor="nw", fill="white",
            text="Выдели область со статусом загрузки Steam. Esc — отмена.",
            font=("Segoe UI", 18, "bold"))
        self.start = None
        self.rect = None
        self.canvas.bind("<ButtonPress-1>", self.begin)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.canvas.bind("<ButtonRelease-1>", self.finish)
        self.bind("<Escape>", lambda e: self.destroy())

    def begin(self, e):
        self.start = (e.x_root, e.y_root)
        if self.rect: self.canvas.delete(self.rect)
        self.rect = self.canvas.create_rectangle(e.x, e.y, e.x, e.y, outline="#00ff66", width=3)

    def drag(self, e):
        if self.start and self.rect:
            self.canvas.coords(self.rect, self.start[0]-self.winfo_rootx(),
                               self.start[1]-self.winfo_rooty(), e.x, e.y)

    def finish(self, e):
        if not self.start: return
        x1, y1 = self.start
        x2, y2 = e.x_root, e.y_root
        r = {"left": min(x1,x2), "top": min(y1,y2),
             "width": abs(x2-x1), "height": abs(y2-y1)}
        if r["width"] < 50 or r["height"] < 25:
            messagebox.showwarning("Мало", "Выдели область побольше.")
            return
        self.callback(r)
        self.destroy()

class App:
    def __init__(self, root):
        self.root = root
        root.title(APP_TITLE)
        root.geometry("520x400")
        root.minsize(480, 360)
        self.region = None
        self.cancel = threading.Event()
        self.status = tk.StringVar(value="Выбери область статуса загрузки Steam.")
        self.ocr = tk.StringVar(value="—")
        self.region_label = tk.StringVar(value="Область не выбрана")
        self.build()
        root.protocol("WM_DELETE_WINDOW", self.close)

    def build(self):
        f = ttk.Frame(self.root, padding=14); f.pack(fill="both", expand=True)
        ttk.Label(f, text=APP_TITLE, font=("Segoe UI",17,"bold")).pack(anchor="w")
        ttk.Label(f, text="Следит за статусом Steam и включает спящий режим только после подтверждения.",
                  wraplength=480).pack(anchor="w", pady=(4,12))
        row=ttk.Frame(f); row.pack(fill="x")
        ttk.Button(row,text="Выбрать область Steam",command=self.pick).pack(side="left")
        ttk.Label(row,textvariable=self.region_label).pack(side="left",padx=10)
        ttk.Separator(f).pack(fill="x",pady=12)
        ttk.Label(f,text="Состояние:",font=("Segoe UI",10,"bold")).pack(anchor="w")
        ttk.Label(f,textvariable=self.status,wraplength=480).pack(anchor="w",pady=(3,8))
        ttk.Label(f,text="Распознанный текст:",font=("Segoe UI",9,"bold")).pack(anchor="w")
        ttk.Label(f,textvariable=self.ocr,wraplength=480,foreground="#555").pack(anchor="w",pady=(3,10))
        row=ttk.Frame(f); row.pack(fill="x",pady=5)
        self.start_btn=ttk.Button(row,text="Начать отслеживание",command=self.start); self.start_btn.pack(side="left")
        self.stop_btn=ttk.Button(row,text="Остановить",command=self.stop,state="disabled"); self.stop_btn.pack(side="left",padx=8)
        ttk.Label(f,text="Оставь Steam открытым на странице «Загрузки». Если статус не распознан или загрузка на паузе, ПК не уснёт.",
                  wraplength=480,foreground="#8a5a00").pack(anchor="w",pady=(10,0))

    def pick(self):
        self.root.withdraw()
        self.root.after(250,lambda:RegionPicker(self.root,self.set_region))

    def set_region(self,r):
        self.region=r; self.region_label.set(f'{r["width"]}×{r["height"]} px')
        self.root.deiconify(); self.status.set("Область выбрана. Можно запускать.")

    def ui(self,var,value):
        self.root.after(0,lambda:var.set(value))

    def read_screen(self):
        with mss.mss() as s:
            shot=s.grab(self.region)
            img=Image.frombytes("RGB",shot.size,shot.rgb)
        img=ImageOps.grayscale(img); img=ImageEnhance.Contrast(img).enhance(2.2)
        try: return pytesseract.image_to_string(img,lang="rus+eng",config="--psm 6")
        except Exception: return pytesseract.image_to_string(img,lang="eng",config="--psm 6")

    def paused(self,t):
        t=t.lower()
        return any(x in t for x in ("приостанов","пауза","paused"))

    def complete(self,t):
        t=t.lower()
        return any(x in t for x in ("загрузка завершена","обновление завершено",
            "установка завершена","все загрузки завершены","download complete",
            "update complete","installation complete","all downloads complete"))

    def start(self):
        if not self.region:
            messagebox.showinfo("Область не выбрана","Сначала выбери область Steam."); return
        exe=pytesseract.pytesseract.tesseract_cmd
        if not (os.path.exists(exe) or shutil.which("tesseract")):
            messagebox.showerror("Нужен Tesseract OCR",
                "Установи Tesseract OCR для Windows (языки English и Russian), затем перезапусти программу.")
            return
        self.cancel.clear(); self.start_btn.configure(state="disabled"); self.stop_btn.configure(state="normal")
        threading.Thread(target=self.loop,daemon=True).start()

    def stop(self):
        self.cancel.set()
        self.ui(self.status,"Остановлено. Компьютер не будет отправлен в сон.")
        self.root.after(0,lambda:self.start_btn.configure(state="normal"))
        self.root.after(0,lambda:self.stop_btn.configure(state="disabled"))

    def loop(self):
        since=None; self.ui(self.status,"Слежу за Steam…")
        while not self.cancel.is_set():
            try: t=self.read_screen()
            except Exception as e:
                self.ui(self.status,"Ошибка чтения экрана: "+str(e)); time.sleep(CHECK_EVERY); continue
            shown=t.strip().replace("\n"," | ")[:180] or "(ничего не распознано)"
            self.ui(self.ocr,shown)
            if self.paused(t):
                since=None; self.ui(self.status,"Steam на паузе. Сон не включается.")
            elif self.complete(t):
                if since is None: since=time.time()
                left=max(0,CONFIRM_SECONDS-int(time.time()-since))
                self.ui(self.status,f"Похоже, завершено. Подтверждение: ещё {left} сек.")
                if time.time()-since>=CONFIRM_SECONDS:
                    self.countdown(); return
            else:
                since=None; self.ui(self.status,"Загрузка идёт или статус не распознан. Сон не включается.")
            for _ in range(CHECK_EVERY):
                if self.cancel.is_set(): break
                time.sleep(1)
        self.ui(self.status,"Отслеживание остановлено.")
        self.root.after(0,lambda:self.start_btn.configure(state="normal"))
        self.root.after(0,lambda:self.stop_btn.configure(state="disabled"))

    def countdown(self):
        for n in range(COUNTDOWN_SECONDS,0,-1):
            if self.cancel.is_set():
                self.ui(self.status,"Переход в сон отменён.")
                self.root.after(0,lambda:self.start_btn.configure(state="normal"))
                self.root.after(0,lambda:self.stop_btn.configure(state="disabled"))
                return
            self.ui(self.status,f"Загрузка завершена. Спящий режим через {n} сек. Нажми «Остановить» для отмены.")
            time.sleep(1)
        if not self.cancel.is_set():
            self.ui(self.status,"Отправляю ПК в спящий режим…")
            subprocess.Popen(["rundll32.exe","powrprof.dll,SetSuspendState","0,1,0"])

    def close(self):
        self.cancel.set(); self.root.destroy()

if __name__=="__main__":
    root=tk.Tk(); App(root); root.mainloop()
