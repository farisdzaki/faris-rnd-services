# 🃏 Ancala IP R&D Intelligence Hub

Dashboard riset pasar IP lintas platform berbasis **Python + Streamlit** untuk mendukung strategi R&D **Ancala — Dalang Pemburu Wayang**:
1. **TikTok Video Market Radar:** Perbandingan performa video kategori kartu bergambar (Kwartet, Tarot, Card Game, TCG) lengkap dengan Save Rate, Share Rate, dan Engagement Rate.
2. **TikTok Comment Mining (Apify):** Klasifikasi otomatis 5 sinyal pasar (*Niat Beli*, *Pujian Estetika*, *Keluhan & Friksi*, *Efek Viral*, *Nostalgia*) serta distribusi sentimen.
3. **YouTube IP R&D Sentiment Analyzer:** Eksplorasi sentimen penonton dan kategori insight R&D dari dataset bawaan maupun penarikan *live* via YouTube Data API v3 + Gemini AI.

Seluruh dataset riset terbaru sudah dibundel di repositori sehingga dashboard langsung menampilkan grafik dan *verbatim* tanpa perlu memasukkan API key.

## Deploy Gratis ke Streamlit Community Cloud

1. **Unggah folder proyek ini ke GitHub** (pastikan `.env` dan `.venv/` tidak ikut terunggah — sudah diatur di `.gitignore`).
2. Buka **[share.streamlit.io](https://share.streamlit.io)**, masuk dengan akun GitHub, lalu klik **Create app**.
3. Pilih repositori GitHub, branch `main`, dan isi **Main file path** dengan `app.py`, lalu klik **Deploy**.

> **Opsional (Live YouTube Scraping):** Jika ingin mengaktifkan penarikan komentar YouTube langsung dari versi cloud, tambahkan `YOUTUBE_API_KEY` (dan `GEMINI_API_KEY` bila perlu) di menu **Settings → Secrets** pada dashboard Streamlit Cloud.

## Menjalankan Secara Lokal (macOS)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```
