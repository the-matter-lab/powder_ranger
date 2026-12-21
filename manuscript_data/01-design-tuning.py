# Converted from 01-design-tuning.ipynb

# %%
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

# import matplotlib.pyplot as plt
# Set Arial as the global font family
plt.rcParams['font.family'] = 'sans-serif'
plt.rcParams['font.sans-serif'] = 'Arial'

# %%
mks_ = 4

# %%

c = pd.read_csv("./01a_starch_leucine_angle_masses.csv")
c_leu = c[(c["Powder"]=="Leucine") & (c["Helix"]=="Single")]

fig,axs = plt.subplots(1,3,sharey=True,figsize=(4.5,2))

for w_ax, (angle, df_angle) in zip(axs, c_leu.groupby("Angle")):
    masses = df_angle.groupby("Orientation")["Dosed_mass_g"]
    stats_mean = masses.mean()
    stats_sds = masses.std(ddof=0)  # population SD, same as np.std in the original
    w_ax.errorbar(stats_mean.index,stats_mean,yerr=stats_sds,fmt="o",capsize=5,color="tab:blue",markersize=mks_)

    w_ax.set_xticks(stats_mean.index)
    w_ax.set_ylim(0,0.8)
    w_ax.set_title(f"{angle}° rotation")

axs[0].set_ylabel("Mass (g)")

plt.tight_layout()
fig.supxlabel("Initial screw orientation")
plt.savefig("single_helix_leucine2.png",dpi=600)
pass

# %%
# to agent: editable
c_leu_d = c[(c["Powder"]=="Leucine") & (c["Helix"]=="Double")]

fig,axs = plt.subplots(1,3,sharey=True,figsize=(4.5,2))

for w_ax, (angle, df_angle) in zip(axs, c_leu_d.groupby("Angle")):
    masses = df_angle.groupby("Orientation")["Dosed_mass_g"]
    stats_mean = masses.mean()
    stats_sds = masses.std(ddof=0)  # population SD, same as np.std in the original
    w_ax.errorbar(stats_mean.index,stats_mean,yerr=stats_sds,fmt="o",capsize=5,color="tab:blue",markersize=mks_)

    w_ax.set_xticks(stats_mean.index)
    w_ax.set_yticks(np.arange(0,0.81,0.2))
    w_ax.set_xlim(0.5,2.5)
    w_ax.set_ylim(0,0.8)
    w_ax.set_title(f"{angle}° rotation")

axs[0].set_ylabel("Mass (g)")

plt.tight_layout()
fig.supxlabel("Initial screw orientation")
plt.savefig("double_helix_leucine2.png",dpi=600)
pass

# %%
c_star = c[(c["Powder"]=="Starch") & (c["Helix"]=="Single")]

fig,axs = plt.subplots(1,3,sharey=True,figsize=(4.5,2))

for w_ax, (angle, df_angle) in zip(axs, c_star.groupby("Angle")):
    masses = df_angle.groupby("Orientation")["Dosed_mass_g"]
    stats_mean = masses.mean()
    stats_sds = masses.std(ddof=0)  # population SD, same as np.std in the original
    w_ax.errorbar(stats_mean.index,stats_mean,yerr=stats_sds,fmt="o",capsize=4,color="tab:blue",markersize=mks_)

    w_ax.set_xticks(stats_mean.index)
    w_ax.set_ylim(0,1.250)
    w_ax.set_yticks(np.arange(0,1.251,0.250))
    w_ax.set_title(f"{angle}° rotation")

axs[0].set_ylabel("Mass (g)")

# fig.supxlabel("Initial screw orientation")
plt.tight_layout()

plt.savefig("single_helix_starch2.png",dpi=600)
pass

# %%
c_star_d = c[(c["Powder"]=="Starch") & (c["Helix"]=="Double")]

fig,axs = plt.subplots(1,3,sharey=True,figsize=(4.5,2))

for w_ax, (angle, df_angle) in zip(axs, c_star_d.groupby("Angle")):
    masses = df_angle.groupby("Orientation")["Dosed_mass_g"]
    stats_mean = masses.mean()
    stats_sds = masses.std(ddof=0)  # population SD, same as np.std in the original
    w_ax.errorbar(stats_mean.index,stats_mean,yerr=stats_sds,fmt="o",capsize=5,color="tab:blue",markersize=mks_)

    w_ax.set_xticks(stats_mean.index)
    w_ax.set_yticks(np.arange(0,1.261,0.250))
    w_ax.set_xlim(0.5,2.5)
    w_ax.set_ylim(0,1.250)
    w_ax.set_title(f"{angle}° rotation")

axs[0].set_ylabel("Mass (g)")

plt.tight_layout()
# fig.supxlabel("Initial screw orientation")
plt.savefig("double_helix_starch2a.png",dpi=600)
pass

# %%
dosing = pd.read_csv("./dosing_organized.csv", encoding="utf-8-sig")
starch_cal = dosing[dosing["powder"]=="starch"].set_index("dosing type")
trials = [f"T{i}" for i in range(1,11)]

vib2 = starch_cal.loc["calibration", trials].to_numpy(dtype=float)
vib1 = starch_cal.loc["calibration_v1", trials].to_numpy(dtype=float)
vib0 = starch_cal.loc["calibration_v0", trials].to_numpy(dtype=float)

# %%
fig,ax = plt.subplots(figsize=(3,2))

x_plot = range(3)
y_plot = [np.mean(i) for i in [vib0,vib1,vib2]]
y_err = [np.std(i) for i in [vib0,vib1,vib2]]

ax.set_xticks(range(3))
ax.set_xticklabels(["a","b","c"])
ax.set_ylim((-0.1,0.2))
# ax.set_yticks(np.arange(0,0.131,0.02))
# ax.set_xticklabels(["a","b","c"])

plt.errorbar(x_plot,y_plot,yerr=y_err,marker="o",capsize=5,color="tab:blue",markersize=mks_,linestyle="")
plt.savefig("taptic_figure.png",dpi=600)
pass
