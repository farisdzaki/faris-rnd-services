import re
from typing import Tuple
import pandas as pd

# Kamus 5 Sinyal Pasar Kartu Bergambar (Kwartet, Tarot, Card Game, TCG)
CARD_SIGNAL_KEYWORDS = {
    "Niat Beli (Purchase Intent)": [
        "beli dimana", "beli di mana", "spill link", "spill toko", "keranjang kuning",
        "harga", "berapaan", "brp", "shopee", "tokped", "tokopedia", "tiktok shop",
        "mau beli", "pengen beli", "linknya", "pre order", "preorder", "ready",
        "checkout", "co ", "jual dimana", "jual di mana", "ada di", "toko oren",
    ],
    "Estetika & Kualitas Fisik": [
        "ilustrasi", "gambar", "artstyle", "art style", "desain", "design",
        "kertas", "tebal", "tipis", "matte", "glossy", "holo", "foil", "emboss",
        "packaging", "box", "kotak", "warna", "estetik", "aesthetic", "cetak",
        "kualitas", "bahan", "laminasi", "cardstock", "finishing", "sleeve",
    ],
    "Keluhan & Friksi": [
        "ribet", "susah", "bingung", "mahal", "kemahalan", "lecek", "gampang rusak",
        "tipis banget", "bosen", "bosan", "monoton", "kurang", "kecewa", "jelek",
        "maksa", "garing", "kw", "palsu", "bootleg", "lama", "overprice",
    ],
    "Efek Viral / Ajak Teman": [
        "@", "ayo beli", "yuk beli", "main bareng", "mabar", "nongkrong",
        "tongkrongan", "temen", "teman", "bestie", "circle", "ajak", "gas ",
        "kumpul", "keluarga", "seru banget buat", "cocok buat",
    ],
    "Nostalgia Wave": [
        "jadul", "zaman sd", "jaman sd", "waktu sd", "masa kecil", "kangen",
        "dulu", "90an", "2000an", "nostalgia", "bocil", "tepuk", "tepok",
        "warung", "abang", "sd dulu", "teringat", "inget", "ingat",
    ],
}

MANIFESTATION_PATTERNS = [
    r"\ba+mi+n\b",
    r"\bclaim\b",
    r"\bklaim\b",
    r"\bmanifest\w*\b",
    r"\bsemesta\b",
    r"\bterwujud\b",
    r"\bterima kasih semesta\b",
]

POSITIVE_CARD_WORDS = {
    "keren", "bagus", "suka", "seru", "lucu", "estetik", "aesthetic", "mantap",
    "cakep", "cantik", "gokil", "worth it", "recommended", "rekomen", "pengen",
    "mau", "unik", "kreatif", "detail", "tebal", "premium", "bangga", "asik",
    "🔥", "❤️", "😍", "💜", "👏",
}

NEGATIVE_CARD_WORDS = {
    "jelek", "mahal", "kemahalan", "tipis", "ribet", "susah", "bingung", "bosen",
    "bosan", "kecewa", "kurang", "palsu", "kw", "overprice", "garing", "lecek",
    "👎", "🤮",
}


def map_card_category(raw_input: str, caption: str = "") -> str:
    """Petakan input hashtag/query atau caption ke 4 kategori kartu utama."""
    combined = f"{raw_input or ''} {caption or ''}".lower()
    if any(k in combined for k in ["kwartet", "kartutepuk", "kartutepok", "mainanjadul"]):
        return "Kwartet"
    if any(k in combined for k in ["tarot", "pickacard", "oracle"]):
        return "Tarot"
    if any(k in combined for k in ["cardgame", "card game", "boardgame", "board game", "tongkrongan", "waroong", "uno"]):
        return "Card Game"
    if any(k in combined for k in ["tcg", "pokemon", "onepiece", "one piece", "yugioh", "trading card", "slab", "booster"]):
        return "Trading Card (TCG)"
    return "Lainnya"


def is_manifestation_video(caption: str) -> bool:
    """Deteksi konten Tarot bertipe ramalan/manifestasi (bukan ulasan produk fisik)."""
    text = (caption or "").lower()
    return any(k in text for k in ["manifestasi", "ramalan", "spiritualjourney", "#ramalantarot"])


def load_tiktok_videos_csv(file_or_path) -> Tuple[pd.DataFrame, int, int]:
    """Muat dan bersihkan CSV hasil Apify TikTok Scraper."""
    raw_df = pd.read_csv(file_or_path, encoding="utf-8-sig")
    raw_count = len(raw_df)

    url_col = "webVideoUrl" if "webVideoUrl" in raw_df.columns else None
    if not url_col:
        raise ValueError("Kolom 'webVideoUrl' tidak ditemukan. Pastikan ini file dari Apify TikTok Scraper.")

    df = raw_df.dropna(subset=[url_col]).copy()
    df[url_col] = df[url_col].astype(str).str.strip()
    df = df[df[url_col] != ""]
    df = df.drop_duplicates(subset=[url_col]).reset_index(drop=True)
    dropped_count = raw_count - len(df)

    def safe_num(col_name: str) -> pd.Series:
        if col_name in df.columns:
            return pd.to_numeric(df[col_name], errors="coerce").fillna(0).astype(int)
        return pd.Series([0] * len(df), index=df.index)

    out = pd.DataFrame()
    out["url"] = df[url_col]
    out["input_query"] = df["input"].fillna("") if "input" in df.columns else ""
    out["caption"] = df["text"].fillna("").astype(str).str.replace(r"\s+", " ", regex=True).str.strip() if "text" in df.columns else ""
    out["author"] = df["authorMeta/name"].fillna("") if "authorMeta/name" in df.columns else ""
    out["date"] = df["createTimeISO"].fillna("").astype(str).str.slice(0, 10) if "createTimeISO" in df.columns else ""
    out["language"] = df["textLanguage"].fillna("") if "textLanguage" in df.columns else ""

    out["views"] = safe_num("playCount")
    out["likes"] = safe_num("diggCount")
    out["comments"] = safe_num("commentCount")
    out["shares"] = safe_num("shareCount")
    out["saves"] = safe_num("collectCount")

    out["category"] = [
        map_card_category(inp, cap) for inp, cap in zip(out["input_query"], out["caption"])
    ]
    out["is_manifestation"] = out["caption"].apply(is_manifestation_video)

    views_safe = out["views"].replace(0, pd.NA)
    out["save_rate_pct"] = ((out["saves"] / views_safe) * 100).fillna(0.0).round(2)
    out["share_rate_pct"] = ((out["shares"] / views_safe) * 100).fillna(0.0).round(2)
    out["comment_rate_pct"] = ((out["comments"] / views_safe) * 100).fillna(0.0).round(2)
    out["er_pct"] = (
        ((out["likes"] + out["comments"] + out["shares"] + out["saves"]) / views_safe) * 100
    ).fillna(0.0).round(2)

    return out, raw_count, dropped_count


def summarize_tiktok_categories(df: pd.DataFrame) -> pd.DataFrame:
    """Buat tabel ringkasan metrik median & total per kategori kartu."""
    if df.empty:
        return pd.DataFrame()

    rows = []
    for cat, grp in df.groupby("category"):
        rows.append({
            "Kategori": cat,
            "Jumlah Video": len(grp),
            "Total Views": int(grp["views"].sum()),
            "Median Views": int(grp["views"].median()),
            "Total Komentar": int(grp["comments"].sum()),
            "Median Komentar": int(grp["comments"].median()),
            "Median Save Rate (%)": round(float(grp["save_rate_pct"].median()), 2),
            "Median Share Rate (%)": round(float(grp["share_rate_pct"].median()), 2),
            "Median ER (%)": round(float(grp["er_pct"].median()), 2),
        })
    return pd.DataFrame(rows).sort_values(by="Median ER (%)", ascending=False).reset_index(drop=True)


def _classify_card_comment(text: str) -> Tuple[str, str]:
    lower = text.lower()
    pos = sum(1 for w in POSITIVE_CARD_WORDS if w in lower)
    neg = sum(1 for w in NEGATIVE_CARD_WORDS if w in lower)
    if pos > neg:
        sentiment = "Positif"
    elif neg > pos:
        sentiment = "Negatif"
    else:
        sentiment = "Netral"

    best_signal = "Umum / Lainnya"
    best_hits = 0
    for signal, keywords in CARD_SIGNAL_KEYWORDS.items():
        hits = sum(1 for kw in keywords if kw in lower)
        if hits > best_hits:
            best_hits = hits
            best_signal = signal

    return sentiment, best_signal


def load_and_analyze_tiktok_comments(
    file_or_path,
    min_words: int = 2,
    drop_manifestation: bool = True,
) -> Tuple[pd.DataFrame, int]:
    """Muat, bersihkan, dan analisis CSV hasil Apify TikTok Comments Scraper."""
    raw_df = pd.read_csv(file_or_path, encoding="utf-8-sig")
    raw_count = len(raw_df)

    # Deteksi otomatis kolom teks komentar dari berbagai versi Apify TikTok Comments Scraper
    text_col = next((c for c in ["text", "comment", "commentText", "body"] if c in raw_df.columns), None)
    if not text_col:
        raise ValueError(
            "Kolom teks komentar ('text' / 'comment') tidak ditemukan. "
            "Pastikan ini file hasil Apify TikTok Comments Scraper."
        )

    like_col = next((c for c in ["diggCount", "likes", "likeCount"] if c in raw_df.columns), None)
    reply_col = next((c for c in ["replyCommentTotal", "replyCount", "replies"] if c in raw_df.columns), None)
    author_col = next((c for c in ["uniqueId", "author", "authorMeta/name", "user"] if c in raw_df.columns), None)
    url_col = next((c for c in ["videoWebUrl", "submittedVideoUrl", "webVideoUrl", "videoUrl"] if c in raw_df.columns), None)
    date_col = next((c for c in ["createTimeISO", "createTime", "date"] if c in raw_df.columns), None)

    out = pd.DataFrame()
    out["comment_text"] = (
        raw_df[text_col].fillna("").astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
    )
    out["like_count"] = pd.to_numeric(raw_df[like_col], errors="coerce").fillna(0).astype(int) if like_col else 0
    out["reply_count"] = pd.to_numeric(raw_df[reply_col], errors="coerce").fillna(0).astype(int) if reply_col else 0
    out["author"] = raw_df[author_col].fillna("").astype(str) if author_col else ""
    out["video_url"] = raw_df[url_col].fillna("").astype(str) if url_col else ""
    out["date"] = raw_df[date_col].fillna("").astype(str).str.slice(0, 10) if date_col else ""

    # Bersihkan komentar kosong, duplikat, dan terlalu pendek
    out = out[out["comment_text"] != ""].drop_duplicates(subset=["comment_text"])
    out = out[out["comment_text"].str.split().str.len() >= min_words]

    # Opsional: saring komentar manifestasi/klaim spam ("aamiin", "claim")
    if drop_manifestation:
        manif_regex = "|".join(MANIFESTATION_PATTERNS)
        out = out[~out["comment_text"].str.contains(manif_regex, case=False, regex=True)]

    out = out.reset_index(drop=True)
    if out.empty:
        out["sentiment"] = []
        out["card_signal"] = []
        return out, raw_count

    classified = out["comment_text"].apply(_classify_card_comment)
    out["sentiment"] = classified.apply(lambda x: x[0])
    out["card_signal"] = classified.apply(lambda x: x[1])
    return out, raw_count
