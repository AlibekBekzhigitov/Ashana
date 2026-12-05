import os
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

# =====================================================================
# ASHANA v2.2 — Publication Figures & Statistical Summary Generator
# Location: /Users/alibek2309/PycharmProjects/Ashana/visual_groups/group_behavior_analysis.py
# =====================================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(BASE_DIR)

OUT_FIG_DIR = os.path.join(BASE_DIR, "figures")
OUT_DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(OUT_FIG_DIR, exist_ok=True)
os.makedirs(OUT_DATA_DIR, exist_ok=True)


def find_csv(filename):
    """Ищет CSV в data/, в текущей директории скрипта или в корне проекта."""
    candidates = [
        os.path.join(BASE_DIR, "data", filename),
        os.path.join(BASE_DIR, filename),
        os.path.join(PROJECT_ROOT, "group_behavior", "data", filename),
        os.path.join(PROJECT_ROOT, "data", filename),
        os.path.join(PROJECT_ROOT, filename),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    raise FileNotFoundError(
        f"Не найден файл '{filename}'. Проверенные пути:\n" + "\n".join(f"  - {p}" for p in candidates)
    )


peak = pd.read_csv(find_csv("group_episodes_v23_peak.csv"))
mod = pd.read_csv(find_csv("group_episodes_v23_mod.csv"))
nohead = pd.read_csv(find_csv("group_episodes_v23_nohead.csv"))

plt.rcParams.update({
    'font.size': 10,
    'axes.titlesize': 11,
    'axes.labelsize': 10,
    'legend.fontsize': 8.5,
    'figure.dpi': 300,
    'savefig.dpi': 300,
    'axes.spines.top': False,
    'axes.spines.right': False,
})

COLORS = {
    'RAND': '#f97316',
    'CLUSTER_PREF': '#22c55e',
    'SCOUT_RESERVE': '#0ea5e9',
    'WORST': '#ec4899',
}
LABELS = {
    'RAND': 'RAND (Random)',
    'CLUSTER_PREF': 'CLUSTER_PREF (k-NN Table)',
    'SCOUT_RESERVE': 'SCOUT_RESERVE (Scout)',
    'WORST': 'WORST (Exposed)',
}


def calc_stats(df):
    act = df[df['patrol_interval_min'] > 0]
    rows = []
    for (fl, k, pol), grp in act.groupby(['floor', 'group_size', 'policy']):
        n = len(grp)
        for col in ['threshold_crossing_100', 'seated_and_undetected', 'all_seated']:
            m = grp[col].mean() * 100.0
            se = grp[col].std(ddof=1) * 100.0 / np.sqrt(n)
            rows.append({'floor': fl, 'K': k, 'policy': pol, 'metric': col, 'mean': m, 'ci95': 1.96 * se})
        for col in ['wait_seat_sec_per_member', 'wait_team_sec_per_member', 'cluster_cohesion']:
            m = grp[col].mean()
            se = grp[col].std(ddof=1) / np.sqrt(n)
            rows.append({'floor': fl, 'K': k, 'policy': pol, 'metric': col, 'mean': m, 'ci95': 1.96 * se})
    return pd.DataFrame(rows)


def compute_paired_contrasts(df):
    act = df[df['patrol_interval_min'] > 0]
    contrasts = []
    for fl in ['UP', 'DOWN']:
        for k in [1, 2, 3, 4, 6]:
            sub_r = act[(act['floor'] == fl) & (act['group_size'] == k) & (act['policy'] == 'RAND')].sort_values('scenario_id')
            for pol in ['CLUSTER_PREF', 'SCOUT_RESERVE', 'WORST']:
                if k == 1 and pol == 'SCOUT_RESERVE':
                    continue
                sub_p = act[(act['floor'] == fl) & (act['group_size'] == k) & (act['policy'] == pol)].sort_values('scenario_id')
                for metric_name, col in [('threshold_crossing_100', 'threshold_crossing_100'), ('seated_and_undetected', 'seated_and_undetected')]:
                    diff = (sub_p[col].values - sub_r[col].values) * 100.0
                    se = diff.std(ddof=1) / np.sqrt(len(diff))
                    contrasts.append({
                        'floor': fl, 'K': k, 'policy': pol, 'metric': metric_name,
                        'policy_pct': round(sub_p[col].mean() * 100.0, 2),
                        'rand_pct': round(sub_r[col].mean() * 100.0, 2),
                        'diff_vs_rand': round(diff.mean(), 2),
                        'ci95_low': round(diff.mean() - 1.96 * se, 2),
                        'ci95_high': round(diff.mean() + 1.96 * se, 2),
                    })
    return pd.DataFrame(contrasts)


def save_fig(fig, st, basename):
    plt.savefig(os.path.join(OUT_FIG_DIR, f'{basename}.png'), bbox_extra_artists=[st], bbox_inches='tight')
    plt.savefig(os.path.join(OUT_FIG_DIR, f'{basename}.pdf'), bbox_extra_artists=[st], bbox_inches='tight')
    plt.close(fig)


def generate_figures():
    st_peak = calc_stats(peak)
    st_nohead = calc_stats(nohead)
    ks = [1, 2, 3, 4, 6]

    # Figure 1: Joint Success Rate (Seated & Undetected) across K on UP vs DOWN
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), sharey=True)
    for ax, fl, title in zip(axes, ['UP', 'DOWN'], ['Upper Level (UP — Open Counter Sightlines)', 'Lower Level (DOWN — Stairwell Occlusion)']):
        for pol in ['RAND', 'CLUSTER_PREF', 'SCOUT_RESERVE', 'WORST']:
            sub = st_peak[(st_peak['floor'] == fl) & (st_peak['policy'] == pol) & (st_peak['metric'] == 'seated_and_undetected')].sort_values('K')
            if sub.empty:
                continue
            ax.errorbar(sub['K'], sub['mean'], yerr=sub['ci95'], marker='o', linewidth=2, capsize=3,
                        color=COLORS[pol], label=LABELS[pol])
        ax.set_title(title, fontweight='bold')
        ax.set_xlabel('Group Size (K)')
        ax.set_xticks(ks)
        ax.grid(True, linestyle='--', alpha=0.35)
    axes[0].set_ylabel('Seated & Undetected Success Rate (%)')
    axes[1].legend(loc='upper right', frameon=True)
    st1 = fig.suptitle('Figure 1. Joint Success Rate (Seated & Undetected, S < 100) Under Active Patrols', fontweight='bold', y=1.03)
    plt.tight_layout()
    save_fig(fig, st1, 'fig1_success_rate_v23')

    # Figure 2: Seat-Waiting Penalty & Threshold Crossing Rate on UP
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4))
    for pol in ['RAND', 'CLUSTER_PREF', 'SCOUT_RESERVE', 'WORST']:
        sub_w = st_peak[(st_peak['floor'] == 'UP') & (st_peak['policy'] == pol) & (st_peak['metric'] == 'wait_seat_sec_per_member')].sort_values('K')
        sub_d = st_peak[(st_peak['floor'] == 'UP') & (st_peak['policy'] == pol) & (st_peak['metric'] == 'threshold_crossing_100')].sort_values('K')
        axes[0].errorbar(sub_w['K'], sub_w['mean'], yerr=sub_w['ci95'], marker='s', linewidth=2, capsize=3, color=COLORS[pol], label=LABELS[pol])
        axes[1].errorbar(sub_d['K'], sub_d['mean'], yerr=sub_d['ci95'], marker='o', linewidth=2, capsize=3, color=COLORS[pol], label=LABELS[pol])

    axes[0].set_title('A. Seat-Waiting Time per Member (UP)', fontweight='bold')
    axes[0].set_xlabel('Group Size (K)')
    axes[0].set_ylabel('Mean Seat Wait (s / member)')
    axes[0].set_xticks(ks)
    axes[0].grid(True, linestyle='--', alpha=0.35)

    axes[1].set_title('B. Threshold Crossing Rate S >= 100 (UP)', fontweight='bold')
    axes[1].set_xlabel('Group Size (K)')
    axes[1].set_ylabel('Threshold Crossing Rate (%)')
    axes[1].set_xticks(ks)
    axes[1].grid(True, linestyle='--', alpha=0.35)
    axes[1].legend(loc='upper left', frameon=True)
    st2 = fig.suptitle('Figure 2. Mechanism Decomposition on Upper Level: Waiting Scarcity vs. Detection Risk', fontweight='bold', y=1.03)
    plt.tight_layout()
    save_fig(fig, st2, 'fig2_mechanism_up_v23')

    # Figure 3: Scout Head-Start Ablation & Cohesion Decay
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4))
    k_grp = [2, 3, 4, 6]
    x = np.arange(len(k_grp))
    w = 0.26

    c_vals = [st_peak[(st_peak['floor'] == 'UP') & (st_peak['K'] == k) & (st_peak['policy'] == 'CLUSTER_PREF') & (st_peak['metric'] == 'seated_and_undetected')]['mean'].values[0] for k in k_grp]
    nh_vals = [st_nohead[(st_nohead['floor'] == 'UP') & (st_nohead['K'] == k) & (st_nohead['policy'] == 'SCOUT_RESERVE') & (st_nohead['metric'] == 'seated_and_undetected')]['mean'].values[0] for k in k_grp]
    hs_vals = [st_peak[(st_peak['floor'] == 'UP') & (st_peak['K'] == k) & (st_peak['policy'] == 'SCOUT_RESERVE') & (st_peak['metric'] == 'seated_and_undetected')]['mean'].values[0] for k in k_grp]

    axes[0].bar(x - w, c_vals, width=w, color='#22c55e', label='CLUSTER_PREF (No Scout)')
    axes[0].bar(x, nh_vals, width=w, color='#38bdf8', label='SCOUT (Queues for Water)')
    axes[0].bar(x + w, hs_vals, width=w, color='#0284c7', label='SCOUT (Head-Start)')
    axes[0].set_title('A. Scout Head-Start Ablation (UP Success %)', fontweight='bold')
    axes[0].set_xticks(x)
    axes[0].set_xticklabels([f'K={k}' for k in k_grp])
    axes[0].set_ylabel('Seated & Undetected (%)')
    axes[0].grid(True, axis='y', linestyle='--', alpha=0.35)
    axes[0].legend(loc='upper right', frameon=True)

    for fl, ls, lbl_prefix in [('UP', '-', 'UP'), ('DOWN', '--', 'DOWN')]:
        for pol in ['RAND', 'CLUSTER_PREF', 'SCOUT_RESERVE']:
            sub = st_peak[(st_peak['floor'] == fl) & (st_peak['policy'] == pol) & (st_peak['metric'] == 'cluster_cohesion')].sort_values('K')
            axes[1].plot(sub['K'], sub['mean'], marker='o', linestyle=ls, linewidth=1.8, color=COLORS[pol], label=f'{lbl_prefix} {pol}')

    axes[1].set_title('B. Spatial Cluster Cohesion Decay Under Congestion', fontweight='bold')
    axes[1].set_xlabel('Group Size (K)')
    axes[1].set_ylabel('Mean Table Cohesion (max_same_table / K)')
    axes[1].set_xticks(ks)
    axes[1].grid(True, linestyle='--', alpha=0.35)
    axes[1].legend(loc='upper right', ncol=2, frameon=True, fontsize=7.5)
    st3 = fig.suptitle('Figure 3. Coordination Ablation & Congestion-Driven Group Fragmentation', fontweight='bold', y=1.03)
    plt.tight_layout()
    save_fig(fig, st3, 'fig3_ablation_cohesion_v23')

    contrasts_df = compute_paired_contrasts(peak)
    contrasts_path = os.path.join(OUT_DATA_DIR, 'paired_contrasts_v23_peak.csv')
    contrasts_df.to_csv(contrasts_path, index=False)
    print(f"Saved figures (PNG + PDF) to -> {OUT_FIG_DIR}")
    print(f"Saved paired contrasts CSV   -> {contrasts_path}")


if __name__ == "__main__":
    generate_figures()