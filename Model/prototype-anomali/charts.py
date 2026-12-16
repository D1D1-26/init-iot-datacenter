"""
charts.py — Membuat grafik untuk laporan/presentasi.

Untuk setiap jenis anomali, dibuat 1 gambar berisi 3 panel:
  - atas  : suhu inlet & outlet
  - tengah: daya listrik
  - bawah : panas per kW (ΔT/kW) — fitur kunci untuk anomali halus
Area abu-abu = waktu anomali disisipkan. Garis tegak = saat alert muncul.
"""

import matplotlib

matplotlib.use("Agg")                       # simpan ke file, tanpa membuka jendela
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

import config

# Warna (palet aman untuk buta warna)
SURFACE = "#ffffff"
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"
SERIES_1 = "#257de0"                        # biru   -> suhu inlet / daya / ΔT per kW
SERIES_2 = "#f47230"                        # oranye -> suhu outlet
EVENT_FILL = "#efefef"
STATUS = {"WARNING": "#fbb315", "CRITICAL": "#dc3c3d"}

plt.rcParams.update({
    "font.size": 10,
    "axes.edgecolor": GRID,
    "axes.labelcolor": TEXT_2,
    "xtick.color": TEXT_2,
    "ytick.color": TEXT_2,
    "axes.spines.top": False,
    "axes.spines.right": False,
})


def plot_event(scored, alerts, ev, path):
    pad = pd.Timedelta(minutes=60)
    t0, t1 = ev.start - pad, ev.end + pad
    w = scored[(scored.rack_id == ev.rack_id) & scored.timestamp.between(t0, t1)]
    al = alerts[(alerts.rack_id == ev.rack_id) & alerts.timestamp.between(t0, t1)]

    fig, axes = plt.subplots(3, 1, figsize=(9, 6.6), sharex=True, facecolor=SURFACE,
                             gridspec_kw={"height_ratios": [3, 2, 2], "hspace": 0.12})
    ax1, ax2, ax3 = axes

    # Panel 1: suhu (2 garis, diberi label langsung di ujung kanan)
    last = w.iloc[-1]
    for col, color, name in [("temp_outlet", SERIES_2, "Outlet"), ("temp_inlet", SERIES_1, "Inlet")]:
        ax1.plot(w.timestamp, w[col], color=color, lw=1.8)
        ax1.text(last.timestamp, last[col], f"  {name}", color=TEXT, va="center", fontsize=9)
    ax1.set_ylabel("Suhu (°C)")

    # Panel 2 & 3: satu garis masing-masing
    ax2.plot(w.timestamp, w.power_kw, color=SERIES_1, lw=1.8)
    ax2.set_ylabel("Daya (kW)")
    ax3.plot(w.timestamp, w.dt_per_kw, color=SERIES_1, lw=1.8)
    ax3.set_ylabel("ΔT per kW\n(°C/kW)")

    for ax in axes:
        ax.axvspan(ev.start, ev.end, color=EVENT_FILL, zorder=0)
        ax.grid(axis="y", color=GRID, lw=0.8)
        ax.set_facecolor(SURFACE)
        for a in al.itertuples():
            ax.axvline(a.timestamp, color=STATUS[a.severity], lw=2, zorder=3)

    # Label alert di atas panel pertama (bertingkat supaya tidak bertumpuk)
    xaxis = ax1.get_xaxis_transform()        # x = waktu, y = 0..1 tinggi panel
    for i, a in enumerate(al.itertuples()):
        ax1.text(a.timestamp, 1.03 + 0.14 * i, f"▼ {a.severity} {a.timestamp:%H:%M} ({a.layer})",
                 transform=xaxis, ha="left", va="bottom", color=TEXT, fontsize=9)
    ax3.text(ev.start, 0.04, " anomali disisipkan", transform=ax3.get_xaxis_transform(),
             color=TEXT_2, fontsize=9, va="bottom")

    ax3.set_xlim(t0, t1 + pd.Timedelta(minutes=12))   # ruang untuk label garis
    ax3.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))

    top = 0.97 - 0.035 * max(len(al) - 1, 0)
    fig.suptitle(f"Rak {ev.rack_id} — {ev.description}", x=0.08, y=top + 0.02, ha="left",
                 color=TEXT, fontsize=12, fontweight="bold")
    fig.text(0.08, top - 0.025, f"{ev.start:%d %b %Y} · area abu-abu = waktu anomali · garis tegak = alert",
             color=TEXT_2, fontsize=9)
    fig.subplots_adjust(left=0.1, right=0.95, bottom=0.06, top=top - 0.1)
    fig.savefig(path, dpi=130)
    plt.close(fig)


def plot_examples(scored, alerts, events):
    """Satu grafik untuk contoh pertama dari setiap jenis anomali."""
    config.RESULT_DIR.mkdir(exist_ok=True)
    paths = []
    for _, ev in events.groupby("type").head(1).iterrows():
        path = config.RESULT_DIR / f"grafik_{ev.type}.png"
        plot_event(scored, alerts, ev, path)
        paths.append(path)
    return paths
