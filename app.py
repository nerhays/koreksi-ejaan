from flask import Flask, render_template, request
from Levenshtein import distance
import re

app = Flask(__name__)

# ==========================
# KAMUS SINGKATAN INFORMAL
# ==========================

SINGKATAN = {
    "yg": "yang", "dgn": "dengan", "krn": "karena", "krna": "karena",
    "utk": "untuk", "tdk": "tidak", "sdh": "sudah", "udh": "sudah",
    "blm": "belum", "jg": "juga", "lg": "lagi", "org": "orang",
    "bgt": "banget", "gk": "tidak", "ga": "tidak", "gak": "tidak",
    "ngk": "tidak", "nggak": "tidak", "trs": "terus", "sm": "sama",
    "aja": "saja", "aj": "saja", "klo": "kalau", "klu": "kalau",
    "kl": "kalau", "kalo": "kalau", "gmn": "bagaimana", "gimana": "bagaimana",
    "tp": "tapi", "tpi": "tapi", "ttg": "tentang",
    "dr": "dari", "pd": "pada", "bs": "bisa", "bsa": "bisa",
    "skrg": "sekarang", "skrang": "sekarang", "skrng": "sekarang",
    "kmrn": "kemarin", "bsk": "besok", "hrs": "harus",
    "msh": "masih", "sdg": "sedang", "jd": "jadi", "jdi": "jadi",
    "spy": "supaya", "bnyk": "banyak", "byk": "banyak",
    "tmn": "teman", "tmen": "teman", "tman": "teman",
    "sya": "saya", "sy": "saya", "aq": "aku",
    "gw": "saya", "gue": "saya", "lo": "kamu", "lu": "kamu",
    "km": "kamu", "kmu": "kamu",
    "thx": "terima kasih", "makasih": "terima kasih", "mks": "terima kasih",
    "ok": "oke", "oke": "oke", "okelah": "okelah",
    "mkn": "makan", "mnum": "minum", "dtg": "datang", "prgi": "pergi",
    "brng": "barang", "mknn": "makanan", "mnm": "minuman",
}

# ==========================
# KATA SANGAT UMUM (bobot prioritas)
# ==========================

KATA_UMUM = {
    "yang", "dan", "di", "ke", "dari", "ini", "itu", "ada", "tidak", "dengan",
    "adalah", "untuk", "dalam", "pada", "juga", "akan", "sudah", "bisa", "atau",
    "saya", "kami", "kita", "mereka", "dia", "ia", "kamu", "anda", "aku",
    "sedang", "belajar", "makan", "minum", "pergi", "datang", "kerja",
    "mau", "harus", "boleh", "ingin", "minta", "ambil", "beri",
    "lihat", "dengar", "tahu", "pikir", "rasa", "ingat", "cari",
    "tulis", "baca", "menulis", "membaca", "berbicara", "berkata",
    "banyak", "sedikit", "besar", "kecil", "panjang", "pendek", "tinggi",
    "bagus", "baik", "buruk", "baru", "lama", "cepat", "lambat",
    "panas", "dingin", "senang", "sedih", "marah", "takut", "berani",
    "sudah", "belum", "lagi", "juga", "sangat", "sekali", "saja",
    "mungkin", "tentu", "pasti", "lebih", "paling", "cukup",
    "kemarin", "hari", "besok", "sekarang", "nanti", "dulu", "masih",
    "orang", "teman", "keluarga", "rumah", "sekolah", "kantor", "jalan",
    "waktu", "tahun", "bulan", "menit", "kata", "hal", "cara", "tempat",
    "karena", "supaya", "agar", "tetapi", "tapi", "namun", "sedangkan",
    "kalau", "jika", "ketika", "saat", "setelah", "sebelum", "selama",
    "walaupun", "meskipun", "bahwa", "seperti", "sebagai",
    "makanan", "minuman", "uang", "nama", "nomor", "alamat",
    "tangan", "kaki", "kepala", "mata", "telinga", "mulut",
    "buku", "meja", "kursi", "pintu", "air", "udara", "tanah",
}

# ==========================
# LOAD KAMUS KBBI
# ==========================

with open("list_1.0.0.txt", "r", encoding="utf-8") as f:
    kamus_raw = [line.strip().lower() for line in f if line.strip()]

# Hanya kata tunggal (tanpa spasi dan tanda hubung) untuk koreksi token
kamus_kata_tunggal = [k for k in kamus_raw if " " not in k and "-" not in k]
kamus_set = set(kamus_kata_tunggal)

print(f"Total entri kamus   : {len(kamus_raw)}")
print(f"Kata tunggal        : {len(kamus_kata_tunggal)}")

# ==========================
# INDEX KONSONAN (untuk vowel-drop matching)
# ==========================

VOKAL = set("aiueo")

def hapus_vokal(kata):
    return "".join(c for c in kata if c not in VOKAL)

konsonan_index = {}
for word in kamus_kata_tunggal:
    key = hapus_vokal(word)
    konsonan_index.setdefault(key, []).append(word)

# ==========================
# NORMALISASI
# ==========================

def normalisasi(kata):
    """Lowercase + buang karakter bukan huruf (kecuali tanda hubung)."""
    return re.sub(r"[^a-z\-]", "", kata.lower().strip())

# ==========================
# SCORING KANDIDAT
# ==========================

def hitung_skor(input_kata, kandidat):
    """
    Skor lebih rendah = kandidat lebih baik.
    Komponen:
      - Levenshtein distance
      - Penalti jika huruf pertama berbeda (typo jarang mengubah huruf pertama)
      - Penalti selisih panjang kata
      - Bonus panjang prefix yang cocok
      - Bonus jika kata termasuk dalam daftar kata umum
    """
    lev = distance(input_kata, kandidat)

    # Huruf pertama berbeda → penalti besar
    prefix_penalty = 0.0
    if input_kata and kandidat and input_kata[0] != kandidat[0]:
        prefix_penalty = 1.5

    # Perbedaan panjang kata
    len_diff_penalty = abs(len(input_kata) - len(kandidat)) * 0.3

    # Hitung panjang prefix yang identik
    cp = 0
    for a, b in zip(input_kata, kandidat):
        if a == b:
            cp += 1
        else:
            break
    prefix_bonus = -cp * 0.2

    # Bonus untuk kata sangat umum
    freq_bonus = -0.8 if kandidat in KATA_UMUM else 0.0

    return lev + prefix_penalty + len_diff_penalty + prefix_bonus + freq_bonus

# ==========================
# KOREKSI KATA
# ==========================

def koreksi_kata(kata):
    """
    Kembalikan (kata_terkoreksi, list_top_kandidat).
    Strategi (berurutan):
      1. Cek singkatan informal
      2. Cek apakah kata sudah benar
      3. Levenshtein standar (threshold dinamis)
      4. Vowel-drop matching (untuk typo seperti sdang→sedang, blajar→belajar)
      5. Fallback threshold lebih longgar
    """
    kata_norm = normalisasi(kata)

    if not kata_norm:
        return kata, []

    # 1. Singkatan informal
    if kata_norm in SINGKATAN:
        return SINGKATAN[kata_norm], [("singkatan", 0)]

    # 2. Sudah benar
    if kata_norm in kamus_set:
        return kata_norm, []

    panjang = len(kata_norm)
    if panjang <= 3:
        threshold = 1
    elif panjang <= 5:
        threshold = 2
    else:
        threshold = 3

    kandidat_set = {}

    # 3. Levenshtein standar
    for word in kamus_kata_tunggal:
        d = distance(kata_norm, word)
        if d <= threshold:
            skor = hitung_skor(kata_norm, word)
            if word not in kandidat_set or kandidat_set[word][1] > skor:
                kandidat_set[word] = (d, skor)

    # 4. Vowel-drop matching — beri bonus ekstra karena konsonan identik
    key_input = hapus_vokal(kata_norm)
    if len(key_input) >= 2 and key_input in konsonan_index:
        for word in konsonan_index[key_input]:
            d = distance(kata_norm, word)
            skor = hitung_skor(kata_norm, word) - 1.5  # bonus vowel-drop
            if word not in kandidat_set or kandidat_set[word][1] > skor:
                kandidat_set[word] = (d, skor)

    # 5. Fallback: threshold lebih longgar
    if not kandidat_set:
        for word in kamus_kata_tunggal:
            d = distance(kata_norm, word)
            if d <= threshold + 1:
                skor = hitung_skor(kata_norm, word)
                kandidat_set[word] = (d, skor)

    if not kandidat_set:
        return kata_norm, []

    sorted_kandidat = sorted(
        kandidat_set.items(),
        key=lambda x: (x[1][1], x[1][0], x[0])
    )

    top_kandidat = [(w, d) for w, (d, s) in sorted_kandidat[:10]]
    return sorted_kandidat[0][0], top_kandidat

# ==========================
# KOREKSI KALIMAT
# ==========================

def koreksi_kalimat(teks):
    """
    Tokenisasi → koreksi per kata → kembalikan:
      - teks terkoreksi
      - detail perubahan
    Kapitalisasi asli dipertahankan.
    """
    # Tokenisasi: pisahkan kata alfabet dari tanda baca
    tokens = re.findall(r"[a-zA-Z\-]+|[^a-zA-Z\s]|\s+", teks)

    hasil  = []
    detail = []

    for token in tokens:
        # Spasi / tanda baca: lewati
        if not re.search(r"[a-zA-Z]", token):
            hasil.append(token)
            continue

        # Simpan pola kapitalisasi
        is_upper = token.isupper()
        is_title = token.istitle()

        koreksi, top_kandidat = koreksi_kata(token)

        # Kembalikan kapitalisasi
        if is_upper:
            koreksi = koreksi.upper()
        elif is_title:
            koreksi = koreksi.capitalize()

        hasil.append(koreksi)

        if token.lower() != koreksi.lower():
            detail.append({
                "salah"        : token,
                "benar"        : koreksi,
                "kandidat_top" : top_kandidat[:5],
            })

    return "".join(hasil), detail

# ==========================
# ROUTE
# ==========================

@app.route("/", methods=["GET", "POST"])
def index():
    hasil  = ""
    detail = []

    if request.method == "POST":
        teks = request.form.get("teks", "").strip()
        if teks:
            hasil, detail = koreksi_kalimat(teks)

    return render_template("index.html", hasil=hasil, detail=detail)

# ==========================
# MAIN
# ==========================

if __name__ == "__main__":
    app.run(debug=True)