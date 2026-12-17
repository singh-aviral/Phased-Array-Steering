import os, numpy as np, optuna
import ansys.aedt.core as pyaedt

OUT = "C:/pyaedt_lessons/p4t_data"; os.makedirs(OUT, exist_ok=True)
PROJ, DB = f"{OUT}/p4t.aedt", f"sqlite:///{OUT}/study.db"
F0, N_EL, h, g, Wf = 2.45, 4, 1.6, 1.0, 3.0
DX, SY = 61.0, 80.0
SX = N_EL * DX + 10
PORTS = [f"P{i+1}" for i in range(N_EL)]
N_TRIALS = 25

# ---------- 1. Build a parametric array (only once) ----------
new = not os.path.exists(PROJ)
hfss = pyaedt.Hfss(project=PROJ, design="array_tune", solution_type="Modal",
                   version="2025.2", student_version=True, new_desktop=True)
if new:
    m = hfss.modeler; m.model_units = "mm"
    hfss["L"], hfss["W"], hfss["y0"] = "28.13mm", "41.04mm", "7.99mm"
    m.create_box([-SX/2, -SY/2, 0], [SX, SY, h], name="sub", material="FR4_epoxy")
    gnd = m.create_rectangle("XY", [-SX/2, -SY/2, 0], [SX, SY], name="gnd")
    metals = [gnd]
    for i in range(N_EL):
        xc = (i - (N_EL - 1) / 2) * DX
        X = lambda s: f"{xc}mm{s}"                    # x position as an expression
        p = m.create_rectangle("XY", [X("-W/2"), "-L/2", f"{h}mm"], ["W", "L"], name=f"patch{i+1}")
        n1 = m.create_rectangle("XY", [X(f"+{Wf/2}mm"), "-L/2", f"{h}mm"], [f"{g}mm", "y0"])
        n2 = m.create_rectangle("XY", [X(f"-{Wf/2 + g}mm"), "-L/2", f"{h}mm"], [f"{g}mm", "y0"])
        m.subtract(p, [n1, n2], keep_originals=False)
        f = m.create_rectangle("XY", [X(f"-{Wf/2}mm"), f"{-SY/2}mm", f"{h}mm"],
                               [f"{Wf}mm", f"{SY/2}mm-L/2+y0"])
        m.unite([p, f]); metals.append(p)
        ps = m.create_rectangle("XZ", [xc - Wf/2, -SY/2, 0], [h, Wf], name=f"port{i+1}")
        hfss.lumped_port(ps, integration_line=[[xc, -SY/2, 0], [xc, -SY/2, h]],
                         impedance=50, name=PORTS[i])
    hfss.assign_perfecte_to_sheets(metals, name="PEC")
    air = m.create_box([-SX/2 - 30, -SY/2 - 30, -30], [SX + 60, SY + 60, h + 60],
                       name="air", material="air")
    hfss.assign_radiation_boundary_to_objects(air, name="Rad")
    setup = hfss.create_setup("Setup1")
    setup.props["Frequency"] = f"{F0}GHz"
    setup.props["MaximumPasses"] = 6; setup.props["MaximumDeltaS"] = 0.02
    setup.update()
    setup.create_frequency_sweep(unit="GHz", start_frequency=2.2, stop_frequency=2.7,
                                 name="Sweep", sweep_type="Interpolating")
    hfss.save_project()

def port_s11():
    out = []
    for p in PORTS:
        e = f"dB(S({p},{p}))"
        d = hfss.post.get_solution_data(e, setup_sweep_name="Setup1 : Sweep")
        fr, v = d.get_expression_data(e, formula="real")
        out.append(float(np.interp(F0, np.array(fr, float), np.array(v, float))))
    return out

# ---------- 2. Optuna: worst port below -10 dB ----------
def objective(trial):
    L = trial.suggest_float("L", 26, 31)
    W = trial.suggest_float("W", 34, 44)
    y0 = trial.suggest_float("y0", 4, 11)
    hfss["L"], hfss["W"], hfss["y0"] = f"{L:.2f}mm", f"{W:.2f}mm", f"{y0:.2f}mm"
    try:
        hfss.analyze_setup("Setup1"); s = port_s11()
    except Exception as e:
        print("Solve failed:", e); return 0.0
    trial.set_user_attr("s11", s)
    print(f"[trial {trial.number}] L={L:.2f} W={W:.2f} y0={y0:.2f}  S11 ports = "
          + ", ".join(f"{v:.1f}" for v in s))
    return max(s)                                  # worst port

study = optuna.create_study(study_name="match", storage=DB, direction="minimize",
                            load_if_exists=True, sampler=optuna.samplers.TPESampler(seed=0))
if len(study.trials) == 0:
    study.enqueue_trial({"L": 28.13, "W": 41.04, "y0": 7.99})
left = N_TRIALS - len(study.trials)
if left > 0:
    study.optimize(objective, n_trials=left)

b = study.best_trial
print("\nBEST:", {k: round(v, 2) for k, v in b.params.items()})
print("S11 per port at 2.45 GHz:", [round(v, 1) for v in b.user_attrs["s11"]])
hfss.save_project()
hfss.release_desktop(close_projects=False, close_desktop=False)