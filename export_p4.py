import optuna
s = optuna.load_study(study_name="match", storage="sqlite:///C:/pyaedt_lessons/p4t_data/study.db")
df = s.trials_dataframe(attrs=("number", "params", "value", "user_attrs"))
df.to_csv("C:/pyaedt_lessons/p4t_data/match_trials.csv", index=False)
print(df.round(2).to_string())