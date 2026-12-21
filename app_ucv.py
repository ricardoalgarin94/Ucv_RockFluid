# ==============================================================================
# UCV RockFluid - Deconvolución de Coreflood (kr y Pc)
# Interfaz de escritorio. Se empaqueta con PyInstaller en un único ejecutable.
# ==============================================================================

import json
import queue
import threading
import traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import matplotlib
matplotlib.use("TkAgg")
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk

import motor_rockfluid as motor

ETIQUETAS = [
    ("L_cm", "Longitud del tapón (cm)"),
    ("D_cm", "Diámetro del tapón (cm)"),
    ("phi", "Porosidad efectiva (fracción)"),
    ("K_abs_mD", "Permeabilidad absoluta (mD)"),
    ("Swi", "Swi (fracción)"),
    ("Sor_init", "Sor inicial (se optimiza)"),
    ("mu_w_cP", "Viscosidad fase desplazante (cP)"),
    ("mu_o_cP", "Viscosidad fase desplazada (cP)"),
    ("q_inj_cc_min", "Caudal de inyección (cc/min)"),
    ("krw_end_Swi", "krw en Swi"),
    ("kro_end_Swi", "kro en Swi"),
    ("krw_end_Sor", "krw en 1-Sor"),
    ("Pce_psi", "Presión capilar umbral Pce (lpc)"),
]


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("UCV RockFluid - Deconvolución de Coreflood (kr y Pc)")
        self.geometry("1280x780")
        self.minsize(1000, 650)

        self.df = motor.datos_ejemplo()
        self.fuente = "Datos de ejemplo (sintéticos, Sor=0.25 nw=3 no=2 λ=1.2)"
        self.cancelar = threading.Event()
        self.resultado = None  # (params, np_fit, dp_fit, core)
        self.cola = queue.Queue()
        self.entradas = {}

        self._construir_ui()
        self._dibujar()
        self.after(100, self._procesar_cola)

    # ---------------------------------------------------------------- interfaz
    def _construir_ui(self):
        izq = ttk.Frame(self, padding=8)
        izq.pack(side=tk.LEFT, fill=tk.Y)

        marco = ttk.LabelFrame(izq, text="Datos del núcleo y fluidos", padding=8)
        marco.pack(fill=tk.X)
        for fila, (clave, texto) in enumerate(ETIQUETAS):
            ttk.Label(marco, text=texto).grid(row=fila, column=0, sticky="w", pady=2)
            var = tk.StringVar(value=str(motor.CORE_PARAMS_DEFAULT[clave]))
            ttk.Entry(marco, textvariable=var, width=10, justify="right").grid(row=fila, column=1, padx=(8, 0))
            self.entradas[clave] = var

        datos = ttk.LabelFrame(izq, text="Datos de laboratorio", padding=8)
        datos.pack(fill=tk.X, pady=8)
        self.lbl_fuente = ttk.Label(datos, text=self.fuente, wraplength=270, foreground="#555")
        self.lbl_fuente.pack(anchor="w", pady=(0, 4))
        ttk.Button(datos, text="Cargar CSV de laboratorio...", command=self._cargar_csv).pack(fill=tk.X, pady=1)
        ttk.Button(datos, text="Usar datos de ejemplo", command=self._usar_ejemplo).pack(fill=tk.X, pady=1)
        ttk.Button(datos, text="Guardar plantilla CSV...", command=self._guardar_plantilla).pack(fill=tk.X, pady=1)

        ttk.Button(marco, text="Guardar parámetros...", command=self._guardar_proyecto).grid(
            row=len(ETIQUETAS), column=0, sticky="we", pady=(8, 0))
        ttk.Button(marco, text="Cargar...", command=self._cargar_proyecto).grid(
            row=len(ETIQUETAS), column=1, pady=(8, 0), padx=(8, 0))

        acc = ttk.LabelFrame(izq, text="Cálculo", padding=8)
        acc.pack(fill=tk.X)
        self.btn_run = ttk.Button(acc, text="▶  Ejecutar deconvolución", command=self._ejecutar)
        self.btn_run.pack(fill=tk.X, pady=1)
        self.btn_cancel = ttk.Button(acc, text="■  Cancelar", command=self.cancelar.set, state="disabled")
        self.btn_cancel.pack(fill=tk.X, pady=1)
        self.btn_inc = ttk.Button(acc, text="Exportar .INC (CMG)...", command=self._exportar_inc, state="disabled")
        self.btn_inc.pack(fill=tk.X, pady=1)
        self.btn_png = ttk.Button(acc, text="Guardar gráficos (PNG)...", command=self._guardar_png)
        self.btn_png.pack(fill=tk.X, pady=1)
        self.barra = ttk.Progressbar(acc, mode="indeterminate")
        self.barra.pack(fill=tk.X, pady=(6, 0))

        der = ttk.Frame(self, padding=(0, 8, 8, 8))
        der.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.fig = Figure(figsize=(9, 5), dpi=100)
        self.canvas = FigureCanvasTkAgg(self.fig, master=der)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        NavigationToolbar2Tk(self.canvas, der).update()

        self.log = tk.Text(der, height=9, state="disabled", bg="#fafafa", font=("Consolas", 9))
        self.log.pack(fill=tk.X, pady=(6, 0))
        self._log("Listo. Revisa los datos, carga tu CSV (opcional) y pulsa «Ejecutar deconvolución».")

    def _log(self, msg):
        self.log.configure(state="normal")
        self.log.insert(tk.END, msg + "\n")
        self.log.see(tk.END)
        self.log.configure(state="disabled")

    # ------------------------------------------------------------------ datos
    def _leer_core(self):
        core = {}
        for clave, texto in ETIQUETAS:
            txt = self.entradas[clave].get().strip().replace(",", ".")
            try:
                core[clave] = float(txt)
            except ValueError:
                raise ValueError(f"Valor no numérico en «{texto}»: {txt!r}")
        if core["L_cm"] <= 0 or core["D_cm"] <= 0 or core["K_abs_mD"] <= 0 or core["q_inj_cc_min"] <= 0:
            raise ValueError("Longitud, diámetro, permeabilidad y caudal deben ser positivos.")
        if not (0 < core["phi"] < 1) or not (0 <= core["Swi"] < 1):
            raise ValueError("La porosidad y Swi deben estar entre 0 y 1.")
        return core

    def _cargar_csv(self):
        ruta = filedialog.askopenfilename(title="Selecciona el CSV de laboratorio",
                                          filetypes=[("CSV", "*.csv"), ("Todos", "*.*")])
        if not ruta:
            return
        try:
            self.df = motor.cargar_datos_laboratorio(ruta)
        except Exception as e:
            messagebox.showerror("Error al leer el CSV", str(e))
            return
        self.fuente = ruta
        self.lbl_fuente.configure(text=ruta)
        self.resultado = None
        self.btn_inc.configure(state="disabled")
        self._log(f"CSV cargado: {len(self.df)} filas.")
        self._dibujar()

    def _usar_ejemplo(self):
        self.df = motor.datos_ejemplo()
        self.lbl_fuente.configure(text="Datos de ejemplo (sintéticos, Sor=0.25 nw=3 no=2 λ=1.2)")
        self.resultado = None
        self.btn_inc.configure(state="disabled")
        self._log("Usando datos de ejemplo.")
        self._dibujar()

    def _guardar_plantilla(self):
        ruta = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="plantilla_coreflood.csv",
                                            filetypes=[("CSV", "*.csv")])
        if ruta:
            motor.datos_ejemplo().to_csv(ruta, index=False)
            self._log(f"Plantilla guardada en: {ruta}")

    def _guardar_proyecto(self):
        ruta = filedialog.asksaveasfilename(defaultextension=".json", initialfile="parametros_nucleo.json",
                                            filetypes=[("Parámetros", "*.json")])
        if ruta:
            with open(ruta, "w", encoding="utf-8") as f:
                json.dump({k: v.get() for k, v in self.entradas.items()}, f, indent=2)
            self._log(f"Parámetros guardados en: {ruta}")

    def _cargar_proyecto(self):
        ruta = filedialog.askopenfilename(filetypes=[("Parámetros", "*.json"), ("Todos", "*.*")])
        if not ruta:
            return
        try:
            with open(ruta, encoding="utf-8") as f:
                datos = json.load(f)
            for k, v in datos.items():
                if k in self.entradas:
                    self.entradas[k].set(str(v))
            self._log(f"Parámetros cargados de: {ruta}")
        except Exception as e:
            messagebox.showerror("Error al leer parámetros", str(e))

    # ---------------------------------------------------------------- cálculo
    def _ejecutar(self):
        try:
            core = self._leer_core()
        except ValueError as e:
            messagebox.showerror("Datos inválidos", str(e))
            return
        df = self.df.copy()
        for aviso in motor.diagnosticar_datos(core, df):
            self._log("AVISO: " + aviso)
        self.cancelar.clear()
        self.btn_run.configure(state="disabled")
        self.btn_cancel.configure(state="normal")
        self.btn_inc.configure(state="disabled")
        self.barra.start(12)

        def trabajo():
            try:
                params, np_fit, dp_fit = motor.ejecutar_deconvolucion(
                    core, df, log=lambda m: self.cola.put(("log", m)), cancelar=self.cancelar)
                self.cola.put(("ok", (params, np_fit, dp_fit, core)))
            except motor.Cancelado:
                self.cola.put(("cancelado", "Cálculo cancelado por el usuario."))
            except Exception:
                self.cola.put(("error", traceback.format_exc()))

        threading.Thread(target=trabajo, daemon=True).start()

    def _procesar_cola(self):
        try:
            while True:
                tipo, dato = self.cola.get_nowait()
                if tipo == "log":
                    self._log(dato)
                elif tipo == "ok":
                    self.resultado = dato
                    self._fin_calculo()
                    self._dibujar()
                    self.btn_inc.configure(state="normal")
                elif tipo == "cancelado":
                    self._fin_calculo()
                    self._log(dato)
                elif tipo == "error":
                    self._fin_calculo()
                    self._log(dato)
                    messagebox.showerror("Error en el cálculo", dato.splitlines()[-1])
        except queue.Empty:
            pass
        self.after(100, self._procesar_cola)

    def _fin_calculo(self):
        self.barra.stop()
        self.btn_run.configure(state="normal")
        self.btn_cancel.configure(state="disabled")

    # ---------------------------------------------------------------- gráficos
    def _dibujar(self):
        self.fig.clear()
        ax1, ax2, ax3 = self.fig.subplots(1, 3)
        df = self.df
        ax1.plot(df["Tiempo_min"], df["Np_cc"], "ko", label="Lab experimental")
        ax2.plot(df["Tiempo_min"], df["dP_psi"], "ro", label="dP lab experimental")
        if self.resultado:
            params, np_fit, dp_fit, core = self.resultado
            ax1.plot(df["Tiempo_min"], np_fit, "b-", lw=2, label="Simulación 1D ajustada")
            ax2.plot(df["Tiempo_min"], dp_fit, "g-", lw=2, label="dP simulado")
            Sw, krw, kro, _ = motor.curvas_kr(params, core)
            ax3.plot(Sw, krw, "b-", lw=2, label="krw (fase desplazante)")
            ax3.plot(Sw, kro, "g-", lw=2, label="kro (fase desplazada)")
            ax3.legend(fontsize=8)
        else:
            ax3.text(0.5, 0.5, "Ejecuta la deconvolución\npara ver las curvas kr",
                     ha="center", va="center", transform=ax3.transAxes, color="#777")
        ax1.set_title("Producción acumulada", fontsize=10)
        ax1.set_xlabel("Tiempo (min)"); ax1.set_ylabel("Np acumulado (cc)")
        ax2.set_title("Diferencial de presión", fontsize=10)
        ax2.set_xlabel("Tiempo (min)"); ax2.set_ylabel("ΔP (lpc)")
        ax3.set_title("Curvas kr resultantes", fontsize=10)
        ax3.set_xlabel("Sw (frac)"); ax3.set_ylabel("kr")
        for ax in (ax1, ax2, ax3):
            ax.grid(True, alpha=0.3)
        ax1.legend(fontsize=8); ax2.legend(fontsize=8)
        self.fig.tight_layout()
        self.canvas.draw_idle()

    def _guardar_png(self):
        ruta = filedialog.asksaveasfilename(defaultextension=".png", initialfile="ajuste_coreflood.png",
                                            filetypes=[("PNG", "*.png")])
        if ruta:
            self.fig.savefig(ruta, dpi=200)
            self._log(f"Gráficos guardados en: {ruta}")

    def _exportar_inc(self):
        if not self.resultado:
            return
        params, _, _, core = self.resultado
        ruta = filedialog.asksaveasfilename(defaultextension=".inc", initialfile="UCV_Deconvolucion_RockFluid.inc",
                                            filetypes=[("Include CMG", "*.inc"), ("Todos", "*.*")])
        if ruta:
            motor.exportar_inc_cmg(params, core, ruta)
            self._log(f"Archivo .INC exportado: {ruta}")


if __name__ == "__main__":
    App().mainloop()
