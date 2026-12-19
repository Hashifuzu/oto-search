# OtoSearch

Cari lagu dan OST dalam format FLAC dari judul, nama artis, atau tautan YouTube.

[![Unduh OtoSearch 2.3.3 untuk Windows x64, EXE 125 MB](docs/unduh-windows.svg)](https://github.com/Hashifuzu/oto-search/releases/download/v2.3.3/OtoSearch-2.3.3.exe)

**[Unduh langsung (.exe)](https://github.com/Hashifuzu/oto-search/releases/download/v2.3.3/OtoSearch-2.3.3.exe)** · [Catatan rilis dan SHA-256](https://github.com/Hashifuzu/oto-search/releases/tag/v2.3.3)

Buka `OtoSearch-2.3.3.exe` tanpa instalasi. Tempel tautan YouTube di **Judul lagu** atau ketik judul dan tekan **Cari**.

![Beranda OtoSearch dengan kolom Judul lagu, Artis, dan Riwayat pencarian](docs/otosearch.png)

OtoSearch menggunakan Microsoft Edge WebView2 Runtime bawaan Windows. Pencarian utama tidak memerlukan Python, akun, atau kunci API. Riwayat dan simpanan versi sebelumnya tetap tersedia. File EXE belum ditandatangani secara digital.

## Tampilan dan pencarian versi 2.3.3

OtoSearch memakai tema gelap monokrom dengan dua kolom pencarian. Sampul album mempertahankan warna asli dari katalog di hasil pencarian, riwayat, dan daftar tersimpan. Piringan berputar saat kolom aktif atau pencarian awal berjalan. Gerakan mengikuti pengaturan aksesibilitas Windows. Beranda menampilkan lima pencarian terbaru. Klik judul untuk membuka hasilnya atau buka tab **Riwayat** untuk melihat semua pencarian.

Logo hitam-putih ada di bilah navigasi dan ikon Windows. Tekan logo untuk kembali ke pencarian. Gambar piringan hitam menandai lagu tanpa sampul. Buka **Kecocokan metadata** di bawah baris unduhan untuk melihat alasan pemilihan lagu.

Aplikasi mulai membaca hasil web begitu daftar tautan tersedia. Setiap mesin pencari dapat mengirim satu kandidat dengan judul dan petunjuk FLAC untuk diperiksa lebih awal. Pemeriksaan ini dihitung dalam batas enam halaman. Hasil berikutnya tetap dinilai dan tautan yang sama untuk konteks yang sama hanya diperiksa sekali. Target tombol aktif di bawah lima detik bergantung pada jaringan, respons situs, dan ketersediaan lagu.

## Satu pencarian untuk semua sumber

1. Isi **Judul lagu** dan tambahkan **Artis** bila diketahui. Tekan Enter atau **Cari**. Contohnya, isi judul **Sakura no Uta** dan artis **Hana**. Untuk menyertakan nama game, masukkan **CLANNAD OP - Mag Mell** di kolom judul. Tempel tautan YouTube di **Judul lagu** untuk mencari otomatis. Hasil akan mengisi judul dan artis dari metadata yang tersedia.
2. Kamu bisa membuka, menyimpan, atau mengunduh hasil awal selama aplikasi memeriksa sumber lain. Pencarian juga berjalan ketika hasil awal sudah memiliki FLAC. Saat hasil baru muncul, pilihan yang sudah kamu klik tetap dipertahankan.
3. Begitu ada FLAC yang cocok, tombol **Unduh FLAC** bisa langsung digunakan. Jika kamu sudah memilih lagu lain, tombol baru muncul di daftar **Siap diunduh**. Buka **Siap diunduh** untuk pilihan lain. Periksa kembali artis dan versi, lalu tekan **Unduh FLAC**. Berkas disimpan di Downloads\OtoSearch.
4. Tekan **Batal** untuk menghentikan pemeriksaan lanjutan dan mempertahankan hasil awal. Pencarian baru menggantikan pencarian sebelumnya. Membuka hasil dari riwayat atau favorit tidak mengulang pencarian. Tekan **Cari** untuk memperbaruinya.
5. **Sumber lain** menyatukan tautan toko, katalog dan halaman terkait. Sebagian situs memerlukan login, pembelian, atau konfirmasi. Gunakan hanya berkas yang boleh kamu unduh. Tautan KHInsider langsung tetap membuka halaman sumber di aplikasi.

## Unduhan selama pencarian

Aplikasi menyiapkan pembaca katalog terisolasi dan model pencocokan lokal saat dibuka. Langkah ini memakai RAM dan CPU lebih awal. Aplikasi baru mengirim kueri saat pencarian dimulai.

Saat satu sumber menemukan FLAC yang sesuai, OtoSearch menyimpan kandidat itu sebelum menampilkan tombolnya. Klik **Unduh FLAC** tanpa menunggu tulisan “Memeriksa sumber lain…” hilang. **Batal** di sebelah tulisan itu menghentikan pencarian tambahan. Untuk membatalkan transfer, gunakan tombol pada panel unduhan.

Jika pencarian yang sama pernah menemukan FLAC dengan tanda tangan header atau checksum dalam 24 jam terakhir, hasil itu bisa ditampilkan lebih dulu. Aplikasi menandainya sebagai hasil riwayat. Sumber tetap dicari ulang dan file diperiksa saat diunduh. Jika tautan sudah berubah, tunggu hasil pencarian baru. Menghapus riwayat menghapus juga hasil cepat yang tidak disimpan sebagai favorit.

Target lima detik berlaku untuk waktu hingga tombol unduh pertama tersedia. Pencarian yang belum pernah dilakukan, situs yang lambat, atau ketersediaan FLAC yang terbatas bisa memperpanjang waktu tunggu. Pencarian tetap berjalan setelah lima detik.

## Pencarian paralel

Setelah judul tersedia, aplikasi menjalankan pencarian katalog musik, KHInsider, Internet Archive, Yahoo! JAPAN dan Bing secara bersamaan. Ketika ada kecocokan awal yang cukup kuat, aplikasi langsung menampilkannya. Sumber yang belum selesai tetap diperiksa. Langkah yang perlu informasi tambahan, misalnya pemeriksaan file di halaman album atau pencarian ulang dengan nama alternatif, menunggu informasi itu tersedia.

OtoSearch mempertahankan urutan penilaian kandidat meskipun sumber merespons pada waktu yang berbeda. Pencarian lanjutan memakai ulang permintaan yang sama dalam satu pencarian. Kueri baru tetap diproses jika ada metadata tambahan. Durasi bergantung pada jaringan, perangkat, dan layanan yang merespons.

## Pemeriksaan sumber dan privasi

Setiap pencarian lagu yang baru menggunakan katalog dan penelusuran web. Aplikasi mengirim judul dan kredit lagu yang tersedia ke Yahoo! JAPAN dan Bing. Situs yang diperiksa menerima permintaan langsung dari PC.

Model Multilingual E5 berjalan lokal. WebView2 membuka Yahoo! JAPAN dan Bing dengan profil pencarian terpisah, tanpa jembatan JavaScript ke aplikasi. Pencarian memakai judul, artis, nama game atau album yang tersedia termasuk alternatif ejaan Jepang dan romaji. Hasil yang tampil tergantung indeks, wilayah, dan ketersediaan mesin pencari. Sebagian layanan kadang meminta konfirmasi atau tidak merespons. Buka Sumber lain untuk melihat tautan yang tersedia.

Aplikasi menilai hasil dengan AI dan informasi judul, memeriksa maksimal enam halaman, dan menampilkan hingga sepuluh tautan yang relevan. Setiap sumber dibatasi dua halaman. Pada tiap halaman, aplikasi dapat mengecek dua tautan audio publik. Pemeriksaan ini mengakses halaman dan membaca bagian awal kandidat audio melalui HTTPS. Situs tujuan menerima permintaan langsung dari PC. Halaman dibaca sebagai HTML statis tanpa menjalankan JavaScript atau memakai akun browser pengguna. Hanya tautan HTTPS publik yang didukung. Alamat lokal, pengalihan ke jaringan privat, tautan dengan kredensial, arsip ZIP/RAR, pemutar streaming, dan unduhan dengan akses terbatas tidak didukung. Jika hanya halaman rilis yang ditemukan, cek ketersediaannya langsung di situs tersebut.

Aplikasi mencocokkan nama lagu dengan nama berkas, teks tautan atau tag FLAC, lalu mencari bukti tambahan berupa kredit, game, album atau durasi. Saat transfer, ukuran dan header diperiksa kembali. Jika FFmpeg tersedia, audio juga diperiksa sampai akhir. Pemeriksaan format tidak membuktikan kualitas sumber rekaman atau versi lagu. Batas ukuran adalah 1 GiB.

## Pencocokan sumber FLAC

- Pencarian katalog AI membaca hasil pencarian lagu dan album KHInsider serta metadata Internet Archive. Nama lagu, artis, album, atau game dapat menjadi kueri publik di katalog itu. Model lokal memeringkat sampai 80 kandidat, kemudian aplikasi memeriksa maksimal empat album KHInsider dan tiga item Internet Archive. Buka **Sumber lain** untuk melihat tautan dan memeriksa sendiri bila dibutuhkan. Klik Batal untuk menghentikan pencarian setelah permintaan yang sedang berjalan selesai.
- Untuk KHInsider, aplikasi memeriksa nama, konteks album atau durasi, tautan publik trek, dan header audio asli. Jika hanya terjemahan yang cocok, aplikasi juga mensyaratkan satu durasi yang cocok dalam selisih tiga detik, konteks album yang sesuai dan skor semantik yang menonjol. Hasil **Kemungkinan terjemahan** masih perlu dicek. Artis belum tentu tercantum. Jika situs meminta verifikasi manual, buka album melalui tombol KHInsider. Untuk Internet Archive, ketersediaan mengikuti metadata file dan checksum yang diterbitkan, kemudian isi file diperiksa saat diunduh.
- Penilaian AI berjalan di CPU dengan Multilingual E5 Small, ONNX Runtime, dan tokenizer di dalam aplikasi. Tidak memerlukan API key, model tambahan, atau akun AI. Internet diperlukan untuk membaca sumber publik. Model mengukur kedekatan makna teks. Cakupan pencarian web mengikuti indeks yang tersedia. Hasil pencarian tidak menjamin ketersediaan lagu, ketepatan versi, atau mutu sumber rekaman.
- Model [intfloat/multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) dalam [format ONNX oleh Xenova](https://huggingface.co/Xenova/multilingual-e5-small/tree/761b726dd34fb83930e26aab4e9ac3899aa1fa78) disertakan di folder model. Aplikasi memeriksa SHA-256 kedua file saat model dimuat. Folder ini diperlukan saat membangun ulang paket.

## Mencari lagu

1. Ctrl+K memilih kolom **Judul lagu**. Tekan Tab untuk pindah ke **Artis**.
2. Link YouTube yang ditempel langsung memulai pencarian. Untuk teks yang diketik, tekan Enter atau Cari. Contoh untuk mencoba unduhan — https://youtu.be/NPdgPZ0u3zQ
3. Bandingkan kredit dan durasinya. Klik kandidat lain jika ada, lalu tekan Simpan untuk menandai pilihanmu. Buka lagi lewat Tersimpan.
4. Tombol YouTube, Bilibili, VGMdb dan Spotify membuka pencarian di browser. KHInsider dibuka di dalam OtoSearch. Tombol pada kartu utama membuka halaman rilis, tautan rekaman yang sudah dikurasi, atau cuplikan iTunes jika tersedia.

## Unduhan KHInsider

1. Tempel https://youtu.be/PHhHFN3SlcA untuk Sakura no Uta atau https://youtu.be/B2iReisKmTk untuk Negai Boshi.
2. Tekan **Unduh FLAC**. OtoSearch membuka halaman KHInsider dalam WebView2 terpisah dan memeriksa tautan Download FLAC yang tampil, nomor trek, nama dan durasi. Pemilihan langsung juga tersedia untuk trek yang sudah diperiksa lewat AI lokal. Versi piano atau instrumental tidak dipilih otomatis.
3. Untuk album lainnya, tempel link halaman album atau halaman lagu dari https://downloads.khinsider.com/ di kolom pencarian. Kamu juga dapat menekan KHInsider di bagian katalog hasil. Pilih album, buka trek dan tekan **Unduh FLAC** pada bilah atas atau tautan Download FLAC di halaman.
4. Setelah selesai, tekan **Buka folder**. File disimpan di Downloads\OtoSearch. Untuk lagu yang dipilih secara manual nama file diawali dengan KHInsider.

Jika situs meminta verifikasi, ikuti langkah di jendela KHInsider. Bila situs tidak menyediakan FLAC atau memblokir akses, aplikasi tidak dapat memaksakan unduhan. Menutup jendela pemilihan membatalkan proses. Klik Browser di kartu sumber untuk membuka halaman di browser biasa. OtoSearch tidak mengonversi berkas MP3. Ekstensi .mp3 pada URL halaman trek KHInsider bisa mengarah ke halaman berisi pilihan MP3 dan FLAC.

Saat menggunakan fitur ini, situs beserta server unduhannya menerima permintaan langsung dari perangkat. Jendela KHInsider memakai profil InPrivate terpisah tanpa akses ke fungsi aplikasi atau profil browser pribadi. Alamat file dibaca ulang saat diminta, tidak disimpan sebagai tautan permanen. Pengecekan mencakup header, durasi dan ukuran berkas, serta pembacaan audio hingga akhir jika FFmpeg tersedia.

## Contoh lagu

Lagu baru dapat dicari langsung lewat judul atau link YouTube. Bila ada kandidat lain yang dapat diunduh, periksa bagian **Siap diunduh**. Sumber yang berbeda bisa memuat aransemen yang berbeda.

- Musicubicle menyediakan musik latar karya しゃけごん, termasuk musik bergaya RPG. Contoh “しゃけごん - 構えよ”. https://www.musicubicle.com/contents/free-music-by-syakegon
- OpenGameArt menyediakan musik untuk game yang diunggah kreatornya. Aplikasi mencari judul yang sesuai pada kategori Music dengan lampiran FLAC tunggal atau nama berkas yang cocok. Contoh “Digital Showdown”. https://opengameart.org/content/digital-showdown
- Koleksi Tanner Helland di GitHub menyediakan lagu, remix dan aransemen piano yang diterbitkan komposernya. Contoh “Tanner Helland - A Memory Away”. https://github.com/tannerhelland/free-music
- VocaDB dan TouhouDB membantu mengenali video lewat ID YouTube dan nama alternatif. Hasil “Info lagu” dapat membuka referensi. Album, artis dan ejaan alternatif digunakan untuk mencari kandidat tambahan bila memungkinkan. Katalog ini tidak menyediakan berkas musik untuk diunduh melalui aplikasi. https://vocadb.net/ dan https://touhoudb.com/
- Tombol mora dan OTOTOY membuka pencarian di toko Jepang. Pembelian, login dan persyaratan wilayah mengikuti toko masing-masing.

## Mengunduh file FLAC

Semua pencarian video memeriksa katalog publik Internet Archive, termasuk lagu yang belum pernah dicari. Aplikasi mencari berdasarkan judul, artis dan metadata album jika tersedia, lalu memeriksa daftar file dari sejumlah hasil teratas. Khusus Internet Archive, unduhan langsung memerlukan berkas asli unggahan dengan SHA-1 yang tersedia. Batas tiap unduhan adalah 1 GiB. Pada Musicubicle, OpenGameArt dan koleksi Tanner Helland, aplikasi membaca header FLAC sebelum menyediakan tombol unduh, membandingkan header dan ukuran file setelah transfer, lalu memeriksa audio dengan FFmpeg jika terpasang. Untuk Tanner Helland, aplikasi juga memeriksa hash objek Git. Lagu Musicubicle dan OpenGameArt tidak disertai checksum untuk seluruh berkas dari penerbit. Sumber dapat membatasi atau menarik file. Gunakan musik sesuai ketentuan sumber dan lisensinya.

- **Unduh FLAC** menyimpan satu lagu ke folder Downloads\OtoSearch milik Windows. Aplikasi memeriksa ukuran, checksum jika tersedia, header FLAC dan durasi sebelum menampilkan hasil akhir. Nama yang sama mendapat nomor tambahan. Kamu bisa membatalkan unduhan atau membuka folder setelah selesai.
- **Buka halaman FLAC**, **Buka album** atau **Lihat file** membuka sumber di browser bila unduhan langsung tidak tersedia.
- **Simpan** menandai hasil pencarian sebagai favorit dan tidak mengunduh audio.

Tidak ada konversi dari YouTube. Format berkas dan checksum yang sesuai tidak membuktikan kualitas master. File dari sumber publik dapat berupa konversi dari format lain. Metadata pencarian tidak memastikan rekaman identik.

Jika tidak ada hasil FLAC, aplikasi mengecek tautan pembelian dari MusicBrainz bila ID rilis terkait tersedia. Pencarian manual di Qobuz, Bandcamp, OTOTOY dan KHInsider tersedia melalui tombol masing-masing. Format harus dicek di toko. Jika judul salah, perbaiki melalui tombol Koreksi judul pada hasil kosong atau ketik ulang di kolom pencarian.

## Cara membaca hasil

Untuk URL, OtoSearch membaca judul, deskripsi dan durasi dari halaman publik YouTube. Jika halaman tidak tersedia, aplikasi mencoba oEmbed untuk mendapatkan judul. Hanya ID video yang dipakai. Lagu dengan judul video tidak informatif, dialog, atau beberapa lagu dalam satu video bisa luput. Coba masukkan judul dan penyanyi langsung jika nama lagu diketahui.

Pencarian otomatis memakai katalog MusicBrainz dan iTunes. Skor metadata adalah peringkat berdasarkan judul, artis, game, versi dan durasi. Angka ini bukan probabilitas dan tidak membuktikan bahwa dua rekaman sama. Label versi adalah perkiraan dari teks. Data hasil bisa berubah dan setiap katalog dapat mengalami pembatasan akses.

Indeks lokal memuat delapan trek CD GLOV-2020 dari MusicBrainz dan 15 trek MAKURA-801-V1 dari KHInsider. Tautan serta data FLAC kedua album dikurasi manual. Indeks dicocokkan dengan metadata lagu, terlepas dari ID video.
- https://downloads.khinsider.com/game-soundtracks/album/sakura-no-uta-vocal-cd-2015
- https://downloads.khinsider.com/game-soundtracks/album/einstein-yori-ai-wo-komete-complete-vocal-collection-2020

- https://musicbrainz.org/release/c4636175-2428-42aa-9ec5-26a91ecc4ff9
- https://www.youtube.com/watch?v=i1nZhqPa0Xs

## Audio lokal opsional

Alat audio butuh ffmpeg.exe dengan muxer Chromaprint dan ffprobe.exe di PATH. Fitur ini tidak diperlukan untuk link YouTube.

- Bandingkan dua file dengan Ctrl + klik. Komputer mencari bagian yang paling mirip dengan membandingkan bit sidik audio pada beberapa potongan dari delapan menit pertama. Gunakan musik yang jelas dengan durasi minimal 15 detik. Kesamaan bagian pendek atau pengulangan bisa menghasilkan skor tinggi.
- Untuk identifikasi file saja, masukkan application key AcoustID milikmu dan user key jika diminta. Baca https://acoustid.org/webservice untuk ketentuannya. Aplikasi mengirim sidik audio dari maksimal 120 detik dan durasi, lalu mencari metadata kandidat. Kunci hanya ada dalam sesi aplikasi. Layanan ini belum diuji dengan kredensial aktif.

## Privasi

Riwayat dan simpanan ada di %LOCALAPPDATA%\OtoSearch\library.db. Hapus riwayat melalui tab Riwayat. Item bertanda Simpan tetap ada sampai tanda itu dilepas. Aplikasi menyimpan hingga 70 pencarian biasa, ditambah yang ditandai. Pencarian online mengirim ID video ke YouTube, VocaDB dan TouhouDB. Kueri teks dapat dikirim ke MusicBrainz, iTunes, VocaDB, TouhouDB, OpenGameArt dan Internet Archive. Untuk koleksi kreator, aplikasi membaca daftar publik dari Musicubicle dan GitHub. Pemeriksaan format mengakses awal file dari sumber yang cocok. Tampilan memakai WebView2 tanpa server yang mendengarkan jaringan lokal.

## Menjalankan kode sumber

Pakai Windows x64, Python 3.12, dan PowerShell. Masuk ke folder sumber, kemudian jalankan perintah ini.

    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe -m unittest -v
    .\.venv\Scripts\python.exe main.py

Untuk membuat ulang executable, jalankan .\build.ps1 -Python .\.venv\Scripts\python.exe. Hasilnya ada di folder outputs di sebelah folder kode sumber. Opsi --self-test menguji pencarian YouTube dan simpan pada profil terpisah, lalu menulis OtoSearch-check.txt di direktori kerja.

Opsi --self-test --test-transfer juga menjalankan simulasi tempel URL dan mengunduh contoh musik Creative Commons ke test-downloads di folder kerja.

Opsi --self-test --test-providers menggunakan profil uji, mengunduh contoh Musicubicle dan memeriksa pencocokan judul Jepang melalui VocaDB.

Opsi --self-test --test-web menguji pencarian web untuk Canon in F minor dari Chopin. Opsi --self-test --test-ai menguji pencarian terpadu dengan Mag Mell dari CLANNAD di profil sementara tanpa mengunduh lagu penuh.

Opsi --self-test --test-kh menguji tombol kedua trek KHInsider sampai transfer selesai ke folder test-downloads di direktori kerja.

Uji waktu tombol dengan --self-test --test-ai --test-speed --test-web. Di OtoSearch-check.txt, angka pertama menyatakan waktu dalam milidetik dari awal tindakan uji sampai tombol aktif masuk ke tampilan. Nilai True menyatakan pencarian sumber lain masih berjalan saat itu.
