import glob
import io
import os
import pandas as pd
import plotly.express as px
import streamlit as st
from dotenv import load_dotenv

from analyzer import analyze_local_heuristic, analyze_with_gemini, clean_comments
from tiktok_analyzer import (
    load_and_analyze_tiktok_comments,
    load_tiktok_videos_csv,
    summarize_tiktok_categories,
)
from youtube_fetcher import extract_video_id, fetch_youtube_comments

load_dotenv()

APP_DIR = os.path.dirname(os.path.abspath(__file__))


def get_secret(key: str, default: str = "") -> str:
    """Ambil API key dari environment (.env) atau Streamlit Cloud secrets secara aman."""
    val = os.getenv(key, "")
    if val:
        return val
    try:
        return str(st.secrets.get(key, default)) if key in st.secrets else default
    except Exception:
        return default


st.set_page_config(
    page_title="Ancala IP R&D Intelligence Hub",
    page_icon="🃏",
    layout="wide",
)

st.title("🃏 Ancala IP R&D Intelligence Hub")
st.caption(
    "Dashboard riset pasar IP lintas platform: TikTok Card Market Radar (Kwartet, Tarot, Card Game, TCG), "
    "TikTok Comment Mining (Apify), dan YouTube IP R&D Sentiment Analyzer."
)

# --- SIDEBAR KONFIGURASI ---
with st.sidebar:
    st.header("⚙️ Pengaturan Global")

    youtube_api_key = st.text_input(
        "YouTube Data API v3 Key",
        value=get_secret("YOUTUBE_API_KEY"),
        type="password",
        help="Opsional — hanya dibutuhkan jika ingin menarik komentar YouTube baru secara live.",
    )

    analysis_mode = st.radio(
        "Mode Analisis Sentimen (YouTube)",
        options=["Lokal Cepat (Gratis, Offline)", "AI Gemini (Akurasi Tinggi + Ringkasan R&D)"],
        index=0,
    )

    gemini_api_key = ""
    max_ai_rows = 100
    if analysis_mode.startswith("AI Gemini"):
        gemini_api_key = st.text_input(
            "Gemini API Key (Opsional)",
            value=get_secret("GEMINI_API_KEY"),
            type="password",
            help="Dapatkan di Google AI Studio (aistudio.google.com).",
        )
        max_ai_rows = st.slider(
            "Maks. komentar dianalisis AI",
            min_value=25,
            max_value=250,
            value=100,
            step=25,
        )

    st.divider()
    st.subheader("Filter Komentar")
    min_words = st.slider(
        "Filter minimal kata per komentar",
        min_value=1,
        max_value=10,
        value=3,
        help="Membuang komentar pendek tanpa konteks.",
    )
    drop_links = st.checkbox("Buang komentar spam / tautan promosi", value=True)
    drop_manifestation = st.checkbox(
        "Buang komentar manifestasi/klaim ('aamiin', 'claim')",
        value=True,
        help="Khusus TikTok Comment Mining agar sinyal pembeli fisik tidak tercampur spam ramalan.",
    )

# --- NAVIGASI 3 TAB UTAMA ---
tab_tiktok_video, tab_tiktok_comments, tab_youtube = st.tabs([
    "🃏 TikTok Video Market Radar",
    "💬 TikTok Comment Mining (Apify)",
    "🎬 YouTube IP R&D Scraper",
])

# ==============================================================================
# TAB 1: TIKTOK VIDEO MARKET RADAR (APIFY TIKTOK SCRAPER CSV)
# ==============================================================================
with tab_tiktok_video:
    st.subheader("Radar Pasar Kartu Bergambar di TikTok Indonesia")
    st.caption(
        "Unggah file CSV dari Apify TikTok Scraper, atau gunakan dataset lokal terbaru yang otomatis terdeteksi di folder proyek."
    )

    local_tiktok_files = sorted(
        glob.glob(os.path.join(APP_DIR, "*tiktok-scraper*.csv")),
        key=os.path.getmtime,
        reverse=True,
    )

    col_src1, col_src2 = st.columns([2, 1])
    with col_src1:
        uploaded_video_csv = st.file_uploader(
            "Upload CSV Apify TikTok Scraper (opsional jika sudah ada file lokal)",
            type=["csv"],
            key="tiktok_video_uploader",
        )
    with col_src2:
        selected_local_file = None
        if local_tiktok_files:
            selected_local_file = st.selectbox(
                "Atau pilih dataset lokal di folder proyek",
                options=local_tiktok_files,
                format_func=lambda p: os.path.basename(p),
            )

    source_video = uploaded_video_csv if uploaded_video_csv is not None else selected_local_file

    if source_video is None:
        st.info("Belum ada file CSV Apify TikTok Scraper. Unggah file CSV di atas untuk memulai.")
    else:
        try:
            vdf, raw_vcount, dropped_vcount = load_tiktok_videos_csv(source_video)
        except Exception as exc:
            st.error(f"Gagal membaca CSV TikTok: {exc}")
            vdf = pd.DataFrame()

        if not vdf.empty:
            # Opsi filter konten manifestasi Tarot
            exclude_manif = st.checkbox(
                "Sembunyikan konten Tarot tipe 'Ramalan/Manifestasi' (fokus ke konten produk & gameplay)",
                value=False,
            )
            work_vdf = vdf[~vdf["is_manifestation"]].copy() if exclude_manif else vdf.copy()

            # KPI Ringkasan
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Video Unik Valid", f"{len(work_vdf):,}", delta=f"-{dropped_vcount} baris kosong/duplikat", delta_color="off")
            k2.metric("Total Views", f"{work_vdf['views'].sum():,}")
            k3.metric("Total Saves (Minat Koleksi)", f"{work_vdf['saves'].sum():,}")
            k4.metric("Total Shares (Social Currency)", f"{work_vdf['shares'].sum():,}")

            # Tabel Ringkasan per Kategori
            summary_df = summarize_tiktok_categories(work_vdf)
            st.markdown("### 📊 Perbandingan Performa per Kategori Kartu")
            st.dataframe(summary_df, use_container_width=True, hide_index=True)

            # Visualisasi Perbandingan
            g1, g2 = st.columns(2)
            with g1:
                fig_er = px.bar(
                    summary_df,
                    x="Kategori",
                    y=["Median Save Rate (%)", "Median Share Rate (%)"],
                    barmode="group",
                    title="Median Save Rate vs. Share Rate per Kategori (%)",
                    color_discrete_sequence=["#0d9488", "#f59e0b"],
                )
                st.plotly_chart(fig_er, use_container_width=True)

            with g2:
                fig_views = px.bar(
                    summary_df,
                    x="Kategori",
                    y="Median Views",
                    title="Median Views per Kategori Kartu",
                    color="Kategori",
                    color_discrete_sequence=px.colors.qualitative.Set2,
                )
                fig_views.update_layout(showlegend=False)
                st.plotly_chart(fig_views, use_container_width=True)

            # Generator URL Prioritas untuk Tahap 2 (Apify Comments Scraper)
            st.markdown("### 🎯 Generator URL Prioritas untuk Apify Comments Scraper (Tahap 2)")
            gen_c1, gen_c2 = st.columns([1, 2])
            with gen_c1:
                top_n = st.slider("Ambil Top N video per kategori (berdasarkan jumlah komentar)", 1, 10, 3)
                skip_manif_in_urls = st.checkbox("Lewati video Tarot manifestasi dari daftar URL", value=True)
            with gen_c2:
                url_pool_df = work_vdf[~work_vdf["is_manifestation"]] if skip_manif_in_urls else work_vdf
                url_lines = []
                for cat in ["Kwartet", "Card Game", "Trading Card (TCG)", "Tarot", "Lainnya"]:
                    sub = url_pool_df[url_pool_df["category"] == cat].sort_values(
                        by=["comments", "views"], ascending=False
                    ).head(top_n)
                    if not sub.empty:
                        url_lines.append(f"# {cat.upper()}")
                        url_lines.extend(sub["url"].tolist())
                st.text_area(
                    "Salin daftar URL ini langsung ke Apify TikTok Comments Scraper:",
                    value="\n".join(url_lines),
                    height=180,
                )

            # Eksplorasi Tabel Video Lengkap
            st.markdown("### 🔍 Eksplorasi Daftar Video TikTok")
            fc1, fc2 = st.columns(2)
            with fc1:
                sel_cats = st.multiselect(
                    "Filter Kategori",
                    options=sorted(work_vdf["category"].unique()),
                    default=sorted(work_vdf["category"].unique()),
                )
            with fc2:
                sort_metric = st.selectbox(
                    "Urutkan berdasarkan",
                    options=["comments", "views", "saves", "shares", "save_rate_pct", "er_pct"],
                    format_func=lambda x: {
                        "comments": "Jumlah Komentar Terbanyak",
                        "views": "Views Terbanyak",
                        "saves": "Saves Terbanyak",
                        "shares": "Shares Terbanyak",
                        "save_rate_pct": "Save Rate (%) Tertinggi",
                        "er_pct": "Engagement Rate (%) Tertinggi",
                    }[x],
                )

            filtered_vdf = work_vdf[work_vdf["category"].isin(sel_cats)].sort_values(by=sort_metric, ascending=False)
            st.dataframe(
                filtered_vdf[
                    ["category", "author", "date", "views", "comments", "saves", "shares", "save_rate_pct", "share_rate_pct", "er_pct", "caption", "url"]
                ],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "category": "Kategori",
                    "author": "Akun",
                    "date": "Tanggal",
                    "views": st.column_config.NumberColumn("Views", format="%d"),
                    "comments": st.column_config.NumberColumn("Komentar", format="%d"),
                    "saves": st.column_config.NumberColumn("Saves", format="%d"),
                    "shares": st.column_config.NumberColumn("Shares", format="%d"),
                    "save_rate_pct": st.column_config.NumberColumn("Save %", format="%.2f%%"),
                    "share_rate_pct": st.column_config.NumberColumn("Share %", format="%.2f%%"),
                    "er_pct": st.column_config.NumberColumn("ER %", format="%.2f%%"),
                    "caption": st.column_config.TextColumn("Caption", width="large"),
                    "url": st.column_config.LinkColumn("Link TikTok"),
                },
            )

            # Ekspor Video Radar
            exp_v1, exp_v2 = st.columns(2)
            with exp_v1:
                st.download_button(
                    "📥 Download CSV Video Radar",
                    data=filtered_vdf.to_csv(index=False).encode("utf-8-sig"),
                    file_name="ancala_tiktok_video_radar.csv",
                    mime="text/csv",
                    use_container_width=True,
                )
            with exp_v2:
                v_buf = io.BytesIO()
                with pd.ExcelWriter(v_buf, engine="openpyxl") as writer:
                    summary_df.to_excel(writer, index=False, sheet_name="Ringkasan_Kategori")
                    filtered_vdf.to_excel(writer, index=False, sheet_name="Detail_Video")
                st.download_button(
                    "📥 Download Excel (.xlsx)",
                    data=v_buf.getvalue(),
                    file_name="ancala_tiktok_video_radar.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                )

# ==============================================================================
# TAB 2: TIKTOK COMMENT MINING (APIFY COMMENTS SCRAPER CSV)
# ==============================================================================
with tab_tiktok_comments:
    st.subheader("Comment Mining TikTok: 5 Sinyal Pasar Kartu Bergambar")
    st.caption(
        "Unggah CSV hasil Apify TikTok Comments Scraper untuk memetakan Niat Beli, Pujian Estetika, "
        "Keluhan/Friksi, Efek Viral (Tag Teman), dan Sinyal Nostalgia."
    )

    local_comment_files = sorted(
        glob.glob(os.path.join(APP_DIR, "*tiktok-comments*.csv")),
        key=os.path.getmtime,
        reverse=True,
    )

    cc1, cc2 = st.columns([2, 1])
    with cc1:
        uploaded_comm_csv = st.file_uploader(
            "Upload CSV Apify TikTok Comments Scraper",
            type=["csv"],
            key="tiktok_comments_uploader",
        )
    with cc2:
        selected_local_comm = None
        if local_comment_files:
            selected_local_comm = st.selectbox(
                "Atau pilih file komentar lokal",
                options=local_comment_files,
                format_func=lambda p: os.path.basename(p),
            )

    source_comm = uploaded_comm_csv if uploaded_comm_csv is not None else selected_local_comm

    if source_comm is None:
        st.info(
            "Belum ada file CSV komentar TikTok. Jalankan Apify **TikTok Comments Scraper** memakai daftar URL "
            "dari Tab 1, lalu unggah file CSV-nya di sini."
        )
    else:
        try:
            cdf, raw_ccount = load_and_analyze_tiktok_comments(
                source_comm,
                min_words=min_words,
                drop_manifestation=drop_manifestation,
            )
        except Exception as exc:
            st.error(f"Gagal memproses CSV komentar TikTok: {exc}")
            cdf = pd.DataFrame()

        if not cdf.empty:
            total_c = len(cdf)
            buy_pct = (cdf["card_signal"] == "Niat Beli (Purchase Intent)").mean() * 100
            pain_pct = (cdf["card_signal"] == "Keluhan & Friksi").mean() * 100
            pos_cpct = (cdf["sentiment"] == "Positif").mean() * 100

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Total Komentar Mentah", f"{raw_ccount:,}")
            m2.metric("Lolos Filter Bersih", f"{total_c:,}")
            m3.metric("Sinyal Niat Beli", f"{buy_pct:.1f}%")
            m4.metric("Sentimen Positif", f"{pos_cpct:.1f}%", delta=f"Keluhan {pain_pct:.1f}%", delta_color="off")

            ch1, ch2 = st.columns(2)
            with ch1:
                sig_counts = cdf["card_signal"].value_counts().reset_index()
                sig_counts.columns = ["Sinyal Pasar", "Jumlah"]
                fig_sig = px.bar(
                    sig_counts,
                    x="Jumlah",
                    y="Sinyal Pasar",
                    orientation="h",
                    title="Sebaran 5 Sinyal Pasar Kartu",
                    color="Jumlah",
                    color_continuous_scale="Teal",
                )
                fig_sig.update_layout(yaxis={"categoryorder": "total ascending"}, coloraxis_showscale=False)
                st.plotly_chart(fig_sig, use_container_width=True)

            with ch2:
                csent = cdf["sentiment"].value_counts().reset_index()
                csent.columns = ["Sentimen", "Jumlah"]
                fig_csent = px.pie(
                    csent,
                    names="Sentimen",
                    values="Jumlah",
                    hole=0.45,
                    title="Distribusi Sentimen Komentar TikTok",
                    color="Sentimen",
                    color_discrete_map={"Positif": "#22c55e", "Netral": "#94a3b8", "Negatif": "#ef4444"},
                )
                st.plotly_chart(fig_csent, use_container_width=True)

            # Filter Verbatim Komentar TikTok
            st.markdown("### 🔍 Eksplorasi Verbatim Komentar TikTok")
            tf1, tf2 = st.columns(2)
            with tf1:
                sel_signals = st.multiselect(
                    "Filter Sinyal Pasar",
                    options=sorted(cdf["card_signal"].unique()),
                    default=sorted(cdf["card_signal"].unique()),
                )
            with tf2:
                sel_csent = st.multiselect(
                    "Filter Sentimen",
                    options=["Positif", "Netral", "Negatif"],
                    default=["Positif", "Netral", "Negatif"],
                    key="tiktok_sent_filter",
                )

            filt_cdf = cdf[
                cdf["card_signal"].isin(sel_signals) & cdf["sentiment"].isin(sel_csent)
            ].sort_values(by="like_count", ascending=False)

            st.dataframe(
                filt_cdf[["card_signal", "sentiment", "like_count", "reply_count", "comment_text", "author", "date", "video_url"]],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "card_signal": "Sinyal Pasar",
                    "sentiment": "Sentimen",
                    "like_count": st.column_config.NumberColumn("Likes", format="%d"),
                    "reply_count": st.column_config.NumberColumn("Balasan", format="%d"),
                    "comment_text": st.column_config.TextColumn("Komentar", width="large"),
                    "author": "Akun",
                    "date": "Tanggal",
                    "video_url": st.column_config.LinkColumn("Video"),
                },
            )

            st.download_button(
                "📥 Download Hasil Analisis Komentar TikTok (CSV)",
                data=filt_cdf.to_csv(index=False).encode("utf-8-sig"),
                file_name="ancala_tiktok_comment_signals.csv",
                mime="text/csv",
                use_container_width=True,
            )

# ==============================================================================
# TAB 3: YOUTUBE IP R&D SCRAPER (EXISTING FUNCTIONALITY PRESERVED)
# ==============================================================================
with tab_youtube:
    st.subheader("🎬 YouTube IP R&D Sentiment Analyzer")
    st.caption(
        "Menampilkan dataset riset sentimen IP YouTube terbaru secara otomatis. "
        "Buka panel di bawah jika ingin menarik komentar baru secara live dengan YouTube API Key."
    )

    # Auto-load dataset YouTube bawaan jika belum ada sesi live scraping
    if "analyzed_df" not in st.session_state:
        default_yt_candidates = sorted(
            glob.glob(os.path.join(APP_DIR, "youtube_ip_rnd_insights*.csv")),
            key=os.path.getmtime,
            reverse=True,
        )
        latest_fallback = os.path.join(APP_DIR, "latest_results.csv")
        if os.path.exists(latest_fallback):
            default_yt_candidates.append(latest_fallback)

        for yt_path in default_yt_candidates:
            try:
                preloaded_df = pd.read_csv(yt_path)
                required_cols = {"video_title", "sentiment", "rnd_category", "comment_text"}
                if required_cols.issubset(set(preloaded_df.columns)) and not preloaded_df.empty:
                    st.session_state["analyzed_df"] = preloaded_df
                    st.session_state["raw_count"] = len(preloaded_df)
                    st.session_state["yt_source_label"] = os.path.basename(yt_path)
                    break
            except Exception:
                continue

    if st.session_state.get("yt_source_label"):
        st.info(f"📂 Dataset aktif: **{st.session_state['yt_source_label']}** (siap dieksplorasi tanpa API key).")

    with st.expander("🔄 Tarik Data Baru dari YouTube (Opsional — Butuh YouTube API Key)", expanded=False):
        yc1, yc2 = st.columns(2)
        with yc1:
            max_comments_per_video = st.slider(
                "Maks. komentar ditarik per video",
                min_value=50,
                max_value=500,
                value=150,
                step=50,
            )
        with yc2:
            sort_order = st.selectbox(
                "Urutan penarikan YouTube",
                options=["relevance", "time"],
                format_func=lambda x: "Paling Relevan / Populer" if x == "relevance" else "Terbaru",
            )

        urls_input = st.text_area(
            "Tempel URL atau Video ID YouTube (satu baris satu video)",
            height=120,
            placeholder=(
                "https://www.youtube.com/watch?v=...\n"
                "https://youtu.be/...\n"
                "https://www.youtube.com/shorts/..."
            ),
        )

        run_btn = st.button("🚀 Tarik & Analisis Komentar YouTube", type="primary", use_container_width=True)

        if run_btn:
            if not youtube_api_key.strip():
                st.error("Masukkan YouTube Data API v3 Key di sidebar terlebih dahulu.")
            elif analysis_mode.startswith("AI Gemini") and not gemini_api_key.strip():
                st.error("Masukkan Gemini API Key di sidebar, atau ganti mode ke 'Lokal Cepat'.")
            else:
                raw_lines = [line.strip() for line in urls_input.splitlines() if line.strip()]
                video_ids = []
                invalid_lines = []
                for line in raw_lines:
                    vid = extract_video_id(line)
                    if vid:
                        if vid not in video_ids:
                            video_ids.append(vid)
                    else:
                        invalid_lines.append(line)

                if invalid_lines:
                    st.warning(f"URL tidak valid dan dilewati: {', '.join(invalid_lines)}")

                if not video_ids:
                    st.error("Belum ada URL YouTube yang valid untuk diproses.")
                else:
                    all_comments = []
                    video_summaries = []
                    progress = st.progress(0, text="Memulai penarikan komentar...")

                    for i, vid in enumerate(video_ids):
                        progress.progress(
                            i / len(video_ids),
                            text=f"Menarik komentar video {i + 1}/{len(video_ids)} ({vid})...",
                        )
                        try:
                            meta, comments = fetch_youtube_comments(
                                api_key=youtube_api_key.strip(),
                                video_id=vid,
                                max_comments=max_comments_per_video,
                                order=sort_order,
                            )
                            all_comments.extend(comments)
                            video_summaries.append(meta)
                        except Exception as exc:
                            st.warning(f"Gagal memproses {vid}: {exc}")

                    progress.progress(0.85, text="Membersihkan spam & menjalankan analisis sentimen...")
                    raw_df = pd.DataFrame(all_comments)
                    cleaned_df = clean_comments(raw_df, min_words=min_words, drop_links=drop_links)

                    ai_summary = ""
                    if analysis_mode.startswith("AI Gemini"):
                        try:
                            analyzed_df, ai_summary = analyze_with_gemini(
                                cleaned_df,
                                gemini_api_key=gemini_api_key.strip(),
                                max_rows=max_ai_rows,
                            )
                        except Exception as exc:
                            st.warning(f"Analisis Gemini gagal ({exc}). Beralih otomatis ke mode Lokal Cepat.")
                            analyzed_df = analyze_local_heuristic(cleaned_df)
                    else:
                        analyzed_df = analyze_local_heuristic(cleaned_df)

                    progress.progress(1.0, text="Selesai!")
                    progress.empty()

                    st.session_state["raw_count"] = len(raw_df)
                    st.session_state["video_summaries"] = video_summaries
                    st.session_state["analyzed_df"] = analyzed_df
                    st.session_state["ai_summary"] = ai_summary
                    st.session_state["yt_source_label"] = "Live YouTube Scrape"

                    if not analyzed_df.empty:
                        try:
                            auto_save_path = os.path.join(APP_DIR, "latest_results.csv")
                            analyzed_df.to_csv(auto_save_path, index=False, encoding="utf-8-sig")
                        except OSError:
                            pass

    if "analyzed_df" in st.session_state:
        df = st.session_state["analyzed_df"]
        raw_count = st.session_state.get("raw_count", len(df))
        ai_summary = st.session_state.get("ai_summary", "")

        if df.empty:
            st.info("Tidak ada komentar yang tersisa setelah filter. Coba turunkan batas minimal kata.")
        else:
            st.divider()
            total_clean = len(df)
            pos_pct = (df["sentiment"] == "Positif").mean() * 100
            neg_pct = (df["sentiment"] == "Negatif").mean() * 100
            neu_pct = (df["sentiment"] == "Netral").mean() * 100

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Total Komentar Ditarik", f"{raw_count:,}")
            c2.metric("Lolos Filter R&D", f"{total_clean:,}")
            c3.metric("Sentimen Positif", f"{pos_pct:.1f}%")
            c4.metric("Sentimen Negatif / Kritik", f"{neg_pct:.1f}%", delta=f"Netral {neu_pct:.1f}%", delta_color="off")

            if ai_summary:
                with st.expander("🧠 Ringkasan Eksekutif R&D IP (Gemini AI)", expanded=True):
                    st.markdown(ai_summary)

            col_left, col_right = st.columns(2)
            with col_left:
                sent_counts = df["sentiment"].value_counts().reset_index()
                sent_counts.columns = ["Sentimen", "Jumlah"]
                fig_sent = px.pie(
                    sent_counts,
                    names="Sentimen",
                    values="Jumlah",
                    hole=0.45,
                    title="Distribusi Sentimen Penonton",
                    color="Sentimen",
                    color_discrete_map={"Positif": "#22c55e", "Netral": "#94a3b8", "Negatif": "#ef4444"},
                )
                st.plotly_chart(fig_sent, use_container_width=True)

            with col_right:
                cat_counts = df["rnd_category"].value_counts().reset_index()
                cat_counts.columns = ["Kategori R&D", "Jumlah"]
                fig_cat = px.bar(
                    cat_counts,
                    x="Jumlah",
                    y="Kategori R&D",
                    orientation="h",
                    title="Sebaran Topik Insight R&D",
                    color="Jumlah",
                    color_continuous_scale="Teal",
                )
                fig_cat.update_layout(yaxis={"categoryorder": "total ascending"}, coloraxis_showscale=False)
                st.plotly_chart(fig_cat, use_container_width=True)

            st.subheader("🔍 Eksplorasi Verbatim Penonton")
            f1, f2, f3 = st.columns(3)
            with f1:
                selected_videos = st.multiselect(
                    "Filter Video",
                    options=sorted(df["video_title"].unique()),
                    default=sorted(df["video_title"].unique()),
                )
            with f2:
                selected_sentiments = st.multiselect(
                    "Filter Sentimen",
                    options=["Positif", "Netral", "Negatif"],
                    default=["Positif", "Netral", "Negatif"],
                )
            with f3:
                selected_categories = st.multiselect(
                    "Filter Kategori R&D",
                    options=sorted(df["rnd_category"].unique()),
                    default=sorted(df["rnd_category"].unique()),
                )

            filtered = df[
                df["video_title"].isin(selected_videos)
                & df["sentiment"].isin(selected_sentiments)
                & df["rnd_category"].isin(selected_categories)
            ].sort_values(by="like_count", ascending=False)

            display_cols = [
                "video_title",
                "sentiment",
                "rnd_category",
                "like_count",
                "reply_count",
                "comment_text",
                "author",
                "published_at",
            ]
            st.dataframe(
                filtered[display_cols],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "video_title": "Judul Video",
                    "sentiment": "Sentimen",
                    "rnd_category": "Kategori R&D",
                    "like_count": st.column_config.NumberColumn("Likes", format="%d"),
                    "reply_count": st.column_config.NumberColumn("Balasan", format="%d"),
                    "comment_text": st.column_config.TextColumn("Komentar Penonton", width="large"),
                    "author": "Akun",
                    "published_at": "Tanggal",
                },
            )

            st.subheader("📥 Ekspor Data Hasil Riset")
            exp1, exp2 = st.columns(2)
            with exp1:
                st.download_button(
                    label="Download CSV (Siap Buka di Google Sheets)",
                    data=filtered.to_csv(index=False).encode("utf-8-sig"),
                    file_name="youtube_ip_rnd_insights.csv",
                    mime="text/csv",
                    use_container_width=True,
                )
            with exp2:
                excel_buffer = io.BytesIO()
                with pd.ExcelWriter(excel_buffer, engine="openpyxl") as writer:
                    filtered.to_excel(writer, index=False, sheet_name="Komentar_RnD")
                    if st.session_state.get("video_summaries"):
                        pd.DataFrame(st.session_state["video_summaries"]).to_excel(
                            writer, index=False, sheet_name="Ringkasan_Video"
                        )
                st.download_button(
                    label="Download Excel (.xlsx)",
                    data=excel_buffer.getvalue(),
                    file_name="youtube_ip_rnd_insights.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                )
