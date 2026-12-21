# Converted from 02_pitch_diameter.ipynb

# %%
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
plt.rcParams['font.family'] = 'sans-serif'
plt.rcParams['font.sans-serif'] = 'Arial'

# %%
data = pd.read_csv("./02_pitch_diameter.csv")

# %%
def mean_sd(series, powder, by):
    sub_data = data[(data.Series==series)&(data.Powder==powder)]
    masses = (sub_data.Dosed_mass_g*1000).groupby(sub_data[by])  # same units as mass/10 in the old tuning-3A/3C files
    return list(masses.mean()), list(masses.std(ddof=0))  # population SD, same as np.std

# %%
means_bd, stdevs_bd = mean_sd("Diameter", "Bicarb", "Diameter_mm")
means_sd, stdevs_sd = mean_sd("Diameter", "Starch", "Diameter_mm")

# %%
means_bl, stdevs_bl = mean_sd("Pitch", "Bicarb", "Pitch_mm")
means_sl, stdevs_sl = mean_sd("Pitch", "Starch", "Pitch_mm")

# the plot cell puts the 4 pitches at x = 1-4, so pad x = 0 with an empty point
means_bl, stdevs_bl = [np.nan] + means_bl, [np.nan] + stdevs_bl
means_sl, stdevs_sl = [np.nan] + means_sl, [np.nan] + stdevs_sl

# %%
mksn = 4
csizen = 5

# %%
fss = 12
fig,axs = plt.subplots(2,2,sharey="row",figsize=(5,4))

axs[0][0].errorbar(range(5),means_bd,yerr=stdevs_bd,marker="o",markersize=mksn,capsize=csizen,linestyle="")
axs[0][0].set_xticks(range(5))
axs[0][0].set_xticklabels([5.0,7.5,10.0,12.5,15],fontsize=fss)
axs[0][0].set_ylim(-50,2000)
axs[0][0].set_yticks(np.arange(0,2001,500))
axs[0][0].set_yticklabels(np.arange(0,2.10,0.50),fontsize=fss)
# axs[0][0].set_ylabel("Sodium bicarbonate")

axs[0][1].errorbar(range(5),means_bl,yerr=stdevs_bl,marker="o",markersize=mksn,capsize=csizen,linestyle="")
axs[0][1].set_xticks(range(1,5))
axs[0][1].set_xticklabels([7.75,10.33,15.50,17.72],fontsize=fss)

axs[1][0].errorbar(range(5),means_sd,yerr=stdevs_sd,marker="o",markersize=mksn,capsize=csizen,linestyle="")
axs[1][0].set_xticks(range(5))
axs[1][0].set_xticklabels([5.0,7.5,10.0,12.5,15],fontsize=fss)
axs[1][0].set_yticks(np.arange(0,801,200))
axs[1][0].set_yticklabels(np.round(np.arange(0,0.810,0.20),2),fontsize=fss)
axs[1][0].set_xlabel("Diameter (mm)")
# axs[1][0].set_ylabel("Starch")

axs[1][1].errorbar(range(5),means_sl,yerr=stdevs_sl,marker="o",markersize=mksn,capsize=csizen,linestyle="")
axs[1][1].set_xticks(range(1,5))
axs[1][1].set_xticklabels([7.75,10.33,15.50,17.72],fontsize=fss)
axs[1][1].set_xlabel("Screw pitch (mm)")
fig.supylabel("Mass per revolution (g)")
plt.tight_layout()
plt.savefig("pitch_diameter_test.png",dpi=600)
