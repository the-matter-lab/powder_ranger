# Converted from 03_angle_tuning.ipynb

# %%
import pandas as pd
from matplotlib import pyplot as plt
import numpy as np
plt.rcParams['font.family'] = 'sans-serif'
plt.rcParams['font.sans-serif'] = 'Arial'

# %%
raw_data = pd.read_csv("./03_angle_tuning_data.csv")

# %%
full_scale_mg = {7.5: 127, 12.5: 665}  # target mass (mg) when target_scaling = 100

data_out = []
for d in [7.5,12.5]:
    sub_d = raw_data[raw_data.Screw_diameter==d]

    for target_scaling in range(25,126,25):
        target_mass = full_scale_mg[d]*target_scaling/100
        for mass_scaling in [0.7,0.8,0.9]:

            all_masses = []
            dose_param = f"{target_scaling}, {mass_scaling}"
            
            p_data = sub_d[sub_d["dosing_params"]==dose_param]
            for i in p_data.itertuples():
                log_str = i.dosing_log.split(", ")
                log_float = [float(j) for j in log_str]
                # print(log_float)
                all_masses.append(log_float[-1]*1000)
                
            # print(target_scaling, mass_scaling, np.mean(all_masses), np.std(all_masses))
            data_out.append([d,target_mass, mass_scaling, np.mean(all_masses), np.std(all_masses)])

# %%
np.array(data_out)

df_out = pd.DataFrame(data_out)
df_out.columns = ["screw_diameter","target_mass","angle_scaling","mean_mg","stdev_mg"]

# %%
df_out["CV"] = 100*df_out.stdev_mg/df_out.mean_mg
df_out["mean_error"] = df_out.mean_mg - df_out.target_mass
df_out["mean_error_percent"] = 100*df_out.mean_error/df_out.mean_mg  # relative to the measured mean, as in diameter_pitch_tuning.csv; use /df_out.target_mass for error relative to the target

# %%
# df_out

# %%
# df_out.to_csv("03b-angle-tuning-processed.csv")
