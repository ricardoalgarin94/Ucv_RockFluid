# ==============================================================================
# MOTOR DE DECONVOLUCIÓN AUTOMÁTICA DE COREFLOOD (AJUSTE HISTÓRICO kr Y Pc)
# ESCUELA DE PETRÓLEO UCV - Cabina de Mando Termodinámica & Roca-Fluido
# Este módulo contiene SOLO la lógica de cálculo (sin interfaz gráfica).
# La física y los algoritmos son los del notebook original.
# ==============================================================================

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

PSI_PER_ATM = 14.696
CFL = 0.5


class Cancelado(Exception):
    pass


CORE_PARAMS_DEFAULT = {
    "L_cm": 7.62,
    "D_cm": 3.81,
    "phi": 0.185,
    "K_abs_mD": 45.0,
    "Swi": 0.220,
    "Sor_init": 0.280,
    "mu_w_cP": 0.65,
    "mu_o_cP": 2.40,
    "q_inj_cc_min": 1.50,
    "krw_end_Swi": 0.00,
    "kro_end_Swi": 0.85,
    "krw_end_Sor": 0.35,
    "Pce_psi": 3.50,
}


def datos_ejemplo():
    """Datos sintéticos COHERENTES con CORE_PARAMS_DEFAULT, generados con el propio simulador
    (Sor=0.25, nw=3.0, no=2.0, lambda=1.2) + ruido de 1-1.5 %. Sirven para verificar que el
    programa recupera los parámetros conocidos."""
    t_min = np.array([0.0, 1.5, 3.0, 4.5, 6.0, 8.0, 10.0, 13.0, 16.0, 20.0, 25.0, 32.0, 40.0, 50.0, 60.0])
    np_cc = np.array([0.0, 2.26, 4.49, 6.53, 6.96, 7.18, 7.43, 7.70, 7.68, 7.78, 7.97, 8.06, 8.12, 8.10, 8.22])
    dp_psi = np.array([15.57, 19.31, 21.22, 20.24, 17.58, 15.79, 15.18, 14.00, 13.68, 13.07, 12.52, 11.64, 11.65, 11.45, 11.28])
    return pd.DataFrame({"Tiempo_min": t_min, "Np_cc": np_cc, "dP_psi": dp_psi})


def cargar_datos_laboratorio(ruta_csv=None):
    if ruta_csv is None:
        return datos_ejemplo()
    # sep=None detecta coma o punto y coma automáticamente
    df = pd.read_csv(ruta_csv, sep=None, engine="python")
    df.columns = [c.strip() for c in df.columns]
    faltan = [c for c in ("Tiempo_min", "Np_cc", "dP_psi") if c not in df.columns]
    if faltan:
        raise ValueError("Faltan columnas en el CSV: " + ", ".join(faltan) +
                         "\nColumnas requeridas: Tiempo_min, Np_cc, dP_psi")
    df = df[["Tiempo_min", "Np_cc", "dP_psi"]].astype(float).dropna().reset_index(drop=True)
    if len(df) < 5:
        raise ValueError("El CSV necesita al menos 5 filas de datos.")
    return df


def calcular_kr_pc(Sw, Swi, Sor, krw_max, kro_max, nw, no, Pce, lambda_pc):
    """Corey para kr y Brooks-Corey para Pc = P_oil - P_water (lpc).
    CORRECCIÓN v2: Pc ahora DISMINUYE al aumentar Sw (máxima en Swi, cero en 1-Sor),
    que es la convención que espera CMG en la columna Pcow del .INC."""
    S_norm = np.clip((Sw - Swi) / max(1.0 - Swi - Sor, 1e-4), 0.0, 1.0)
    krw = krw_max * (S_norm ** nw)
    kro = kro_max * ((1.0 - S_norm) ** no)
    k = 1.0 / max(lambda_pc, 0.2)
    Pc = Pce * ((S_norm + 0.05) ** (-k) - 1.05 ** (-k))
    return krw, kro, np.maximum(Pc, 0.0)


def dpc_dsw_abs(Sw, Swi, Sor, Pce, lambda_pc):
    """|dPc/dSw| analítico (lpc por unidad de Sw), usado para el límite de estabilidad."""
    rango = max(1.0 - Swi - Sor, 1e-4)
    S_norm = np.clip((Sw - Swi) / rango, 0.0, 1.0)
    k = 1.0 / max(lambda_pc, 0.2)
    return Pce * k * (S_norm + 0.05) ** (-k - 1.0) / rango


def simular_coreflood_1d(params_opt, core, t_exp_min, n_cells=35, efecto_salida=True):
    """Simulador 1D IMPES. Mejoras v2:
      - Paso de tiempo con CFL advectivo que incluye max(dfw/dSw) y límite capilar
        (la v1 usaba 0.25*phi*dx/u, que NO converge: subestimaba Np hasta ~40%).
      - Término capilar con el signo correcto para Pc = Po - Pw y mobilidad
        promediada (media aritmética) entre celdas.
      - Efecto capilar de salida (Pc = 0 fuera del tapón) realmente implementado.
      - Bucle de flujos vectorizado (misma matemática, más rápido).
    """
    Sor, nw, no, lambda_pc = params_opt

    A_cm2 = np.pi * (core["D_cm"] / 2.0) ** 2
    L_cm = core["L_cm"]
    dx = L_cm / n_cells
    phi = core["phi"]
    K_darcy = core["K_abs_mD"] / 1000.0
    u_tot = (core["q_inj_cc_min"] / 60.0) / A_cm2  # cm/s

    mu_w, mu_o, Swi = core["mu_w_cP"], core["mu_o_cP"], core["Swi"]
    Pce_atm = core["Pce_psi"] / PSI_PER_ATM
    rango = max(1.0 - Swi - Sor, 1e-4)

    Sw = np.full(n_cells, Swi, dtype=float)
    t_end_s = t_exp_min[-1] * 60.0
    # CFL advectivo correcto: u * max(dfw/dSw) * dt / (phi*dx) <= CFL
    Sg = np.linspace(Swi, 1.0 - Sor, 400)
    krw_g, kro_g, _ = calcular_kr_pc(Sg, Swi, Sor, core["krw_end_Sor"], core["kro_end_Swi"], nw, no, core["Pce_psi"], lambda_pc)
    lw_g, lo_g = krw_g / mu_w, kro_g / mu_o
    fw_g = lw_g / np.maximum(lw_g + lo_g, 1e-12)
    dfw_max = max(np.max(np.gradient(fw_g, Sg)), 1.0)
    dt_adv = CFL * phi * dx / (max(u_tot, 1e-9) * dfw_max)
    # Límite capilar (difusivo): D(S) = K*lam_w*lam_o/lam_t*|dPc/dS|/phi, máximo sobre toda la curva
    mob_g = lw_g * lo_g / np.maximum(lw_g + lo_g, 1e-12)
    D_max = np.max(K_darcy * mob_g * dpc_dsw_abs(Sg, Swi, Sor, Pce_atm, lambda_pc) / phi)
    dt_diff = 0.2 * dx * dx / max(D_max, 1e-12)
    dt_fijo = min(dt_adv, dt_diff)

    _, kro0, _ = calcular_kr_pc(Sw, Swi, Sor, core["krw_end_Sor"], core["kro_end_Swi"], nw, no, core["Pce_psi"], lambda_pc)
    dp_init_atm = (u_tot * L_cm * mu_o) / (K_darcy * np.mean(kro0))

    t_curr, np_cum_cc = 0.0, 0.0
    t_hist, np_hist, dp_hist = [0.0], [0.0], [dp_init_atm * PSI_PER_ATM]
    flux_w = np.zeros(n_cells + 1)
    flux_w[0] = u_tot

    while t_curr < t_end_s:
        krw, kro, Pc_psi = calcular_kr_pc(Sw, Swi, Sor, core["krw_end_Sor"], core["kro_end_Swi"], nw, no, core["Pce_psi"], lambda_pc)
        Pc_atm = Pc_psi / PSI_PER_ATM

        lam_w = krw / mu_w
        lam_o = kro / mu_o
        lam_t = np.maximum(lam_w + lam_o, 1e-8)
        fw = lam_w / lam_t
        mob = lam_w * lam_o / lam_t           # lam_w*lam_o/lam_t

        # Flujo de agua en caras internas: advección (upwind) + difusión capilar
        mob_f = 0.5 * (mob[:-1] + mob[1:])
        dPc_dx = (Pc_atm[1:] - Pc_atm[:-1]) / dx
        flux_w[1:-1] = u_tot * fw[:-1] + K_darcy * mob_f * dPc_dx

        # Cara de salida
        if efecto_salida:
            q_out = K_darcy * mob[-1] * (0.0 - Pc_atm[-1]) / (0.5 * dx)
            flux_w[-1] = min(max(u_tot * fw[-1] + q_out, 0.0), u_tot)
        else:
            flux_w[-1] = u_tot * fw[-1]

        dt = min(dt_fijo, t_end_s - t_curr)

        Sw = np.clip(Sw + (dt / (phi * dx)) * (flux_w[:-1] - flux_w[1:]), Swi, 1.0 - Sor)

        np_cum_cc += max(A_cm2 * (u_tot - flux_w[-1]), 0.0) * dt
        dp_tot_psi = np.sum((u_tot * dx) / (K_darcy * lam_t)) * PSI_PER_ATM

        t_curr += dt
        t_hist.append(t_curr / 60.0)
        np_hist.append(np_cum_cc)
        dp_hist.append(dp_tot_psi)

    return np.interp(t_exp_min, t_hist, np_hist), np.interp(t_exp_min, t_hist, dp_hist)


def diagnosticar_datos(core, df):
    """Devuelve una lista de avisos si los datos de laboratorio son incoherentes con el núcleo."""
    avisos = []
    A = np.pi * (core["D_cm"] / 2.0) ** 2
    vp = A * core["L_cm"] * core["phi"]
    ooip = vp * (1.0 - core["Swi"])
    if df["Np_cc"].max() > ooip * 1.02:
        avisos.append(f"Np máximo del laboratorio ({df['Np_cc'].max():.2f} cc) supera el petróleo "
                      f"in situ del tapón ({ooip:.2f} cc = VP·(1-Swi), VP={vp:.2f} cc). Revisa porosidad, Swi o los datos.")
    u = (core["q_inj_cc_min"] / 60.0) / A
    dp0 = u * core["L_cm"] * core["mu_o_cP"] / ((core["K_abs_mD"] / 1000.0) * core["kro_end_Swi"]) * PSI_PER_ATM
    dp_lab = float(np.median(df["dP_psi"]))
    if dp_lab > 0 and not (1 / 3.0 < dp_lab / dp0 < 3.0):
        avisos.append(f"El ΔP de laboratorio (mediana {dp_lab:.2f} lpc) difiere más de 3x del ΔP de Darcy a Swi "
                      f"({dp0:.2f} lpc). Revisa K, caudal, viscosidades o unidades.")
    if np.any(np.diff(df["Tiempo_min"].values) <= 0):
        avisos.append("La columna Tiempo_min debe ser estrictamente creciente.")
    return avisos


def ejecutar_deconvolucion(core, df_exp, log=lambda msg: None, cancelar=None):
    t_exp = df_exp["Tiempo_min"].values
    np_exp = df_exp["Np_cc"].values
    dp_exp = df_exp["dP_psi"].values

    x0 = np.array([core["Sor_init"], 2.5, 2.5, 1.5])
    bounds_low = [0.05, 1.0, 1.0, 0.3]
    bounds_high = [0.60, 6.0, 6.0, 5.0]
    x0 = np.clip(x0, np.array(bounds_low) + 1e-6, np.array(bounds_high) - 1e-6)

    contador = {"n": 0}

    def residuos(x):
        if cancelar is not None and cancelar.is_set():
            raise Cancelado()
        contador["n"] += 1
        np_sim, dp_sim = simular_coreflood_1d(x, core, t_exp)
        err_np = (np_sim - np_exp) / max(np.max(np_exp), 1.0)
        err_dp = (dp_sim[1:] - dp_exp[1:]) / max(np.max(dp_exp[1:]), 1.0)
        return np.concatenate([err_np * 1.5, err_dp])

    log("Iniciando deconvolución numérica 1D (ajuste histórico kr y Pc)...")
    # diff_step relativo grande: el simulador tiene ruido numérico pequeño y el valor
    # por defecto de scipy (1e-8) produce gradientes basura.
    res = least_squares(residuos, x0, bounds=(bounds_low, bounds_high), ftol=1e-6, xtol=1e-6,
                        diff_step=1e-2, x_scale=[0.1, 1.0, 1.0, 1.0], max_nfev=80)

    Sor_opt, nw_opt, no_opt, lam_opt = res.x
    np_fit, dp_fit = simular_coreflood_1d(res.x, core, t_exp)

    def r2(y, f):
        ss = np.sum((y - np.mean(y)) ** 2)
        return 1.0 - np.sum((y - f) ** 2) / ss if ss > 0 else float("nan")

    log(f"Simulaciones ejecutadas: {contador['n']}  |  {res.message}")
    log("--- PARÁMETROS ROCA-FLUIDO DECONVOLUCIONADOS ---")
    log(f"Sor óptimo      : {Sor_opt:.4f}")
    log(f"Exponente nw    : {nw_opt:.3f}")
    log(f"Exponente no    : {no_opt:.3f}")
    log(f"Índice Pc (lam) : {lam_opt:.3f}")
    log(f"Calidad del ajuste: R² Np = {r2(np_exp, np_fit):.4f} | R² ΔP = {r2(dp_exp, dp_fit):.4f}")
    en_borde = [n for n, v, lo, hi in zip(["Sor", "nw", "no", "lambda"], res.x, bounds_low, bounds_high)
                if v <= lo * 1.001 or v >= hi * 0.999]
    if en_borde:
        log("AVISO: parámetro(s) en el límite del rango permitido: " + ", ".join(en_borde) +
            ". El resultado puede no ser único o los datos no lo restringen.")
    return res.x, np_fit, dp_fit


def curvas_kr(params_opt, core, n=20):
    Sor, nw, no, lam = params_opt
    Sw_grid = np.linspace(core["Swi"], 1.0 - Sor, n)
    krw, kro, Pc = calcular_kr_pc(Sw_grid, core["Swi"], Sor, core["krw_end_Sor"],
                                  core["kro_end_Swi"], nw, no, core["Pce_psi"], lam)
    return Sw_grid, krw, kro, Pc


def exportar_inc_cmg(params_opt, core, nombre_archivo="UCV_Deconvolucion_RockFluid.inc"):
    Sor, nw, no, lam = params_opt
    Sw_grid, krw, kro, Pc = curvas_kr(params_opt, core)

    lines = [
        "** ==========================================================================",
        "** ARCHIVO ROCA-FLUIDO (.INC) GENERADO POR DECONVOLUCIÓN AUTOMÁTICA UCV",
        f"** Parámetros Ajustados: Swi={core['Swi']:.3f} | Sor={Sor:.3f} | nw={nw:.2f} | no={no:.2f}",
        "** Listo para importar en CMG Builder (Rock-Fluid -> Import)",
        "** ==========================================================================",
        "*ROCKFLUID",
        "*RPT 1",
        "*SWT",
        "**   Sw        krw       krow      Pcow (lpc)",
    ]
    for s, kw, ko, p in zip(Sw_grid, krw, kro, Pc):
        lines.append(f"    {s:<8.4f}  {kw:<8.5f}  {ko:<8.5f}  {p:<8.3f}")

    with open(nombre_archivo, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return Sw_grid, krw, kro, Pc
