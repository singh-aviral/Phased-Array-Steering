import os, shutil, numpy as np, optuna, matplotlib.pyplot as plt
import ansys.aedt.core as pyaedt

OUT = "C:/pyaedt_lessons/p4_data"
PROJ, FLAG = f"{OUT}/p4.aedt", f"{OUT}/solved.flag"
if os.path.exists(OUT) and not os.path.exists(FLAG):      # half-built from a crash: start clean
    shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(OUT, exist_ok=True)

F0, N_EL, h = 2.45, 4, 1.6
L, W, y0, g, Wf = 27.49, 39.63, 6.75, 1.0, 3.0     # matched array design (from retune)
DX = 61.0                                          # spacing ~ lambda/2 at 2.45 GHz
SY = 80.0                                          # board height
SX = N_EL * DX + 10                                # board width
PORTS = [f"P{i+1}" for i in range(N_EL)]

# ---------- 1. Build + solve (only once) ----------
new = not os.path.exists(FLAG)
hfss = pyaedt.Hfss(project=PROJ, design="array", solution_type="Modal",
                   version="2025.2", student_version=True, new_desktop=True)
if new:
    m = hfss.modeler; m.model_units = "mm"
    m.create_box([-SX/2, -SY/2, 0], [SX, SY, h], name="sub", material="FR4_epoxy")
    gnd = m.create_rectangle("XY", [-SX/2, -SY/2, 0], [SX, SY], name="gnd")
    metals = [gnd]
    for i in range(N_EL):
        xc = (i - (N_EL - 1) / 2) * DX
        p = m.create_rectangle("XY", [xc - W/2, -L/2, h], [W, L], name=f"patch{i+1}")
        n1 = m.create_rectangle("XY", [xc + Wf/2, -L/2, h], [g, y0])
        n2 = m.create_rectangle("XY", [xc - Wf/2 - g, -L/2, h], [g, y0])
        m.subtract(p, [n1, n2], keep_originals=False)
        f = m.create_rectangle("XY", [xc - Wf/2, -SY/2, h], [Wf, SY/2 - L/2 + y0])
        m.unite([p, f])
        metals.append(p)
        ps = m.create_rectangle("XZ", [xc - Wf/2, -SY/2, 0], [h, Wf], name=f"port{i+1}")
        hfss.lumped_port(ps, integration_line=[[xc, -SY/2, 0], [xc, -SY/2, h]],
                         impedance=50, name=PORTS[i])
    hfss.assign_perfecte_to_sheets(metals, name="PEC")
    air = m.create_box([-SX/2 - 30, -SY/2 - 30, -30], [SX + 60, SY + 60, h + 60],
                       name="air", material="air")
    hfss.assign_radiation_boundary_to_objects(air, name="Rad")
    hfss.insert_infinite_sphere(theta_start=-90, theta_stop=90, theta_step=1,
                                phi_start=0, phi_stop=0, phi_step=10, name="Cut")
    setup = hfss.create_setup("Setup1")
    setup.props["Frequency"] = f"{F0}GHz"
    setup.props["MaximumPasses"] = 6; setup.props["MaximumDeltaS"] = 0.02
    setup.update()
    setup.create_frequency_sweep(unit="GHz", start_frequency=2.2, stop_frequency=2.7,
                                 name="Sweep", sweep_type="Interpolating")
    hfss.save_project()
    hfss.analyze_setup("Setup1")
    hfss.save_project()
    open(FLAG, "w").close()                       # mark as solved

# ---------- 2. Match and coupling ----------
def s_at(expr):
    d = hfss.post.get_solution_data(expr, setup_sweep_name="Setup1 : Sweep")
    fr, v = d.get_expression_data(expr, formula="real")
    return float(np.interp(F0, np.array(fr, float), np.array(v, float)))

print("\n--- Match and coupling at 2.45 GHz ---")
for p in PORTS:
    print(f"S11 at {p}: {s_at(f'dB(S({p},{p}))'):.1f} dB")
print(f"Coupling P1-P2: {s_at('dB(S(P2,P1))'):.1f} dB")

# ---------- 3. Helpers: set excitations, read pattern ----------
def excite(amps, phases_deg):
    hfss.edit_sources({f"{p}:1": (f"{a:.3f}W", f"{ph:.2f}deg")
                       for p, a, ph in zip(PORTS, amps, phases_deg)})

def pattern():
    d = hfss.post.get_solution_data(
        "dB(GainTotal)", setup_sweep_name="Setup1 : LastAdaptive",
        variations={"Theta": ["All"], "Phi": ["0deg"], "Freq": [f"{F0}GHz"]},
        primary_sweep_variable="Theta", context="Cut", report_category="Far Fields")
    th, gdb = d.get_expression_data("dB(GainTotal)", formula="real")
    return np.array(th, float), np.array(gdb, float)

def beam_stats(th, gdb):
    i = int(np.argmax(gdb)); lo = hi = i
    while lo > 0 and gdb[lo - 1] < gdb[lo]: lo -= 1          # walk down the main lobe
    while hi < len(gdb) - 1 and gdb[hi + 1] < gdb[hi]: hi += 1
    side = np.concatenate([gdb[:lo], gdb[hi + 1:]])
    sll = float(side.max() - gdb[i]) if side.size else -40.0
    return float(th[i]), float(gdb[i]), sll

def steer_phases(theta0):
    beta = -360 * (DX / (300 / F0)) * np.sin(np.radians(theta0))  # progressive phase
    return [n * beta for n in range(N_EL)]

# ---------- 4. Beam steering sweep ----------
print("\n--- Beam steering (equal amplitudes) ---")
plt.figure(figsize=(8, 5))
for t0 in [-30, -15, 0, 15, 30]:
    excite([1] * N_EL, steer_phases(t0))
    th, gdb = pattern()
    ang, gain, sll = beam_stats(th, gdb)
    print(f"target {t0:+3d} deg -> beam {ang:+5.1f} deg, gain {gain:.1f} dBi, SLL {sll:.1f} dB")
    plt.plot(th, gdb, label=f"{t0:+d} deg")
plt.ylim(-20, None); plt.xlabel("Theta (deg)"); plt.ylabel("Gain (dBi)")
plt.title("1x4 array beam steering at 2.45 GHz"); plt.grid(); plt.legend()
plt.savefig(f"{OUT}/steering.png", dpi=150, bbox_inches="tight")

# ---------- 5. Optuna: point at +20 deg with lowest sidelobes ----------
TARGET = 20
def objective(trial):
    amps = [trial.suggest_float(f"a{i}", 0.2, 1.0) for i in range(N_EL)]
    phs = [0] + [trial.suggest_float(f"p{i}", -180, 180) for i in range(1, N_EL)]
    excite(amps, phs)
    ang, gain, sll = beam_stats(*pattern())
    trial.set_user_attr("stats", (ang, gain, sll))
    return sll + 2 * abs(ang - TARGET)                      # low SLL, right angle

optuna.logging.set_verbosity(optuna.logging.WARNING)       # keep the output short
study = optuna.create_study(direction="minimize", sampler=optuna.samplers.TPESampler(seed=0))
amps0, phs0 = [1] * N_EL, steer_phases(TARGET)
study.enqueue_trial({**{f"a{i}": 1.0 for i in range(N_EL)},
                     **{f"p{i}": ((phs0[i] + 180) % 360) - 180 for i in range(1, N_EL)}})
study.optimize(objective, n_trials=60)

b = study.best_trial
ang, gain, sll = b.user_attrs["stats"]
print(f"\nOPTUNA BEST -> beam {ang:+.1f} deg, gain {gain:.1f} dBi, SLL {sll:.1f} dB")
print("Amplitudes:", [round(b.params[f'a{i}'], 2) for i in range(N_EL)])
print("Phases:", [0] + [round(b.params[f'p{i}'], 1) for i in range(1, N_EL)])

excite(amps0, phs0); th, g_plain = pattern()
excite([b.params[f"a{i}"] for i in range(N_EL)],
       [0] + [b.params[f"p{i}"] for i in range(1, N_EL)]); th, g_opt = pattern()
plt.figure(figsize=(8, 5))
plt.plot(th, g_plain, "--", label="Textbook phases")
plt.plot(th, g_opt, label="Optuna (phase + amplitude)")
plt.axvline(TARGET, c="k", ls=":"); plt.ylim(-20, None)
plt.xlabel("Theta (deg)"); plt.ylabel("Gain (dBi)"); plt.grid(); plt.legend()
plt.title(f"Beam at +{TARGET} deg: textbook vs optimized")
plt.savefig(f"{OUT}/optimized.png", dpi=150, bbox_inches="tight")
hfss.save_project()
hfss.release_desktop(close_projects=False, close_desktop=False)