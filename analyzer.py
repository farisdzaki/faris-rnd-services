import json
import re
from typing import List, Tuple
import pandas as pd

# Kamus sentimen khusus konteks media sosial & animasi Indonesia
POSITIVE_WORDS = {
    "keren", "bagus", "mantap", "suka", "seru", "gokil", "merinding", "baper",
    "nangis", "haru", "terharu", "sedih banget", "menyentuh", "epik", "epic",
    "masterpiece", "bangga", "hebat", "lucu", "ngakak", "kocak", "relate",
    "relatable", "semangat", "lanjut", "ditunggu", "terbaik", "best", "top",
    "memukau", "halus", "smooth", "detail", "berkelas", "niat", "kreatif",
    "unik", "segar", "fresh", "filosofis", "dalam", "bermakna", "keren banget",
    "suka banget", "pecah", "api", "🔥", "❤️", "😭", "👏", "🙌",
}

NEGATIVE_WORDS = {
    "jelek", "cringe", "kaku", "aneh", "bosan", "membosankan", "garing",
    "kecewa", "kurang", "buruk", "maksa", "dipaksakan", "alay", "lebay",
    "lambat", "bertele", "bingung", "membingungkan", "parah", "sampah",
    "plagiat", "jiplak", "mirip banget", "menggurui", "ceramah", "klise",
    "monoton", "suara kurang", "dubbing kaku", "tidak jelas", "ga jelas",
    "gak jelas", "nggak jelas", "males", "skip", "👎", "🤮",
}

RND_CATEGORY_KEYWORDS = {
    "Cerita & Filosofi": [
        "cerita", "alur", "plot", "twist", "pesan", "moral", "filosofi", "makna",
        "pelajaran", "realita", "kehidupan", "konflik", "ending", "lore", "dunia",
        "budaya", "nusantara", "sejarah", "relate", "mengena", "dalam",
    ],
    "Karakter & Emosi": [
        "karakter", "tokoh", "sifat", "pengembangan", "baper", "nangis", "terharu",
        "merinding", "sedih", "persahabatan", "keluarga", "hubungan", "villain",
        "musuh", "favorit", "kasian", "kasihan", "sayang", "emosi",
    ],
    "Visual & Animasi": [
        "animasi", "visual", "gambar", "grafis", "warna", "lighting", "gerakan",
        "smooth", "halus", "kaku", "artstyle", "art style", "desain", "musik",
        "sound", "dubbing", "suara", "voice", "lagu", "ost", "kualitas",
    ],
    "Teori & Harapan": [
        "teori", "kayaknya", "jangan-jangan", "jangan jangan", "mungkin", "bakal",
        "episode", "part", "lanjut", "season", "bioskop", "film", "sekuel",
        "kapan", "semoga", "ditunggu", "prediksi", "misteri",
    ],
    "Kritik & Masukan": [
        "saran", "masukan", "kurang", "perbaiki", "semoga diperbaiki", "cringe",
        "maksa", "klise", "menggurui", "terlalu cepat", "terlalu lambat",
        "kecewa", "agak aneh", "dubbingnya", "suaranya",
    ],
}

SPAM_PATTERNS = [
    r"https?://",
    r"www\.",
    r"cek profil",
    r"slot\s*gacor",
    r"judol",
    r"wa\.me",
    r"t\.me/",
]


def clean_comments(
    df: pd.DataFrame,
    min_words: int = 4,
    drop_links: bool = True,
) -> pd.DataFrame:
    """Bersihkan komentar dari spam, duplikat, dan komentar pendek tanpa konteks."""
    if df.empty:
        return df.copy()

    cleaned = df.copy()
    cleaned["comment_text"] = (
        cleaned["comment_text"]
        .astype(str)
        .str.replace(r"\s+", " ", regex=True)
        .str.strip()
    )

    # Hapus duplikat teks komentar persis sama
    cleaned = cleaned.drop_duplicates(subset=["comment_text"])

    # Hapus spam/tautan promosi
    if drop_links:
        spam_regex = "|".join(SPAM_PATTERNS)
        cleaned = cleaned[~cleaned["comment_text"].str.contains(spam_regex, case=False, regex=True)]

    # Saring komentar terlalu pendek (contoh: "pertama!", "keren bang")
    word_counts = cleaned["comment_text"].str.split().str.len()
    cleaned = cleaned[word_counts >= min_words].copy()

    return cleaned.reset_index(drop=True)


def _score_local_row(text: str) -> Tuple[str, int, str]:
    lower = text.lower()
    pos_hits = sum(1 for w in POSITIVE_WORDS if w in lower)
    neg_hits = sum(1 for w in NEGATIVE_WORDS if w in lower)
    score = pos_hits - neg_hits

    if score > 0:
        sentiment = "Positif"
    elif score < 0:
        sentiment = "Negatif"
    else:
        sentiment = "Netral"

    best_cat = "Umum"
    best_hits = 0
    for category, keywords in RND_CATEGORY_KEYWORDS.items():
        hits = sum(1 for kw in keywords if kw in lower)
        if hits > best_hits:
            best_hits = hits
            best_cat = category

    return sentiment, score, best_cat


def analyze_local_heuristic(df: pd.DataFrame) -> pd.DataFrame:
    """Analisis sentimen dan klasifikasi kategori R&D secara lokal (tanpa API tambahan)."""
    result = df.copy()
    if result.empty:
        result["sentiment"] = []
        result["sentiment_score"] = []
        result["rnd_category"] = []
        return result

    parsed = result["comment_text"].apply(_score_local_row)
    result["sentiment"] = parsed.apply(lambda x: x[0])
    result["sentiment_score"] = parsed.apply(lambda x: x[1])
    result["rnd_category"] = parsed.apply(lambda x: x[2])
    return result


def analyze_with_gemini(
    df: pd.DataFrame,
    gemini_api_key: str,
    max_rows: int = 100,
) -> Tuple[pd.DataFrame, str]:
    """
    Klasifikasi sentimen + kategori R&D dengan Gemini API (akurat untuk bahasa gaul Indonesia)
    dan hasilkan ringkasan eksekutif untuk pengembangan IP.
    """
    from google import genai
    from google.genai import types

    if df.empty:
        return df.copy(), "Tidak ada komentar yang lolos filter untuk dianalisis."

    client = genai.Client(api_key=gemini_api_key)

    # Prioritaskan komentar dengan like tertinggi agar paling representatif
    work_df = df.sort_values(by="like_count", ascending=False).head(max_rows).copy().reset_index(drop=True)
    sentiments: List[str] = ["Netral"] * len(work_df)
    categories: List[str] = ["Umum"] * len(work_df)

    batch_size = 25
    for start in range(0, len(work_df), batch_size):
        batch = work_df.iloc[start : start + batch_size]
        payload = [
            {"id": int(idx), "text": row["comment_text"][:350]}
            for idx, row in batch.iterrows()
        ]

        prompt = (
            "Kamu adalah analis riset konsumen untuk pengembangan IP animasi di Indonesia. "
            "Klasifikasikan setiap komentar YouTube berikut (memahami bahasa gaul/sarkasme Indonesia) "
            "ke dalam JSON array dengan kunci: id (int), sentiment ('Positif' | 'Netral' | 'Negatif'), "
            "dan rnd_category ('Cerita & Filosofi' | 'Karakter & Emosi' | 'Visual & Animasi' | "
            "'Teori & Harapan' | 'Kritik & Masukan' | 'Umum').\n\n"
            f"Data komentar:\n{json.dumps(payload, ensure_ascii=False)}"
        )

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.1,
            ),
        )

        try:
            items = json.loads(response.text)
            for item in items:
                idx = int(item["id"])
                if 0 <= idx < len(work_df):
                    sentiments[idx] = item.get("sentiment", "Netral")
                    categories[idx] = item.get("rnd_category", "Umum")
        except Exception:
            # Fallback ke heuristik lokal jika satu batch gagal parsing JSON
            for idx, row in batch.iterrows():
                s, _, c = _score_local_row(row["comment_text"])
                sentiments[idx] = s
                categories[idx] = c

    work_df["sentiment"] = sentiments
    work_df["rnd_category"] = categories

    # Buat Ringkasan Eksekutif R&D IP
    sample_comments = "\n".join(
        f"- [{row['sentiment']} | {row['rnd_category']} | {row['like_count']} likes] {row['comment_text'][:220]}"
        for _, row in work_df.head(50).iterrows()
    )
    summary_prompt = (
        "Kamu adalah konsultan R&D IP animasi untuk pasar Indonesia (target all-ages/remaja dengan kedalaman cerita). "
        "Berdasarkan sampel komentar penonton teratas di bawah ini, buat ringkasan eksekutif ringkas dalam Bahasa Indonesia dengan 4 poin:\n"
        "1. **Apa yang paling memikat penonton** (hook cerita, emosi, atau karakter)\n"
        "2. **Keluhan atau hal yang bikin ilfeel** (kritik visual, alur, atau tone)\n"
        "3. **Pola bahasa & interaksi komunitas** (teori, meme, atau ekspektasi)\n"
        "4. **Rekomendasi konkret untuk pengembangan IP fiksi baru**\n\n"
        f"Sampel komentar:\n{sample_comments}"
    )
    summary_resp = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=summary_prompt,
        config=types.GenerateContentConfig(temperature=0.3),
    )

    return work_df, summary_resp.text
