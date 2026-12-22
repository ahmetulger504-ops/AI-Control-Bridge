# AI Control Bridge

**Yapay zekâ ajanları için güvenlik odaklı yerel masaüstü giriş katmanı.**

AI Control Bridge, MCP destekli yapay zekâların Windows masaüstünde klavye ve fare girdisi göndermesini sağlayan, sınırlandırılmış ve test edilebilir bir kontrol altyapısıdır. Güvenilir tuş basılı tutma, bağımsız giriş kiraları, çoklu monitör koordinatları, Unicode metin girişi ve acil durdurma üzerine kuruludur.

> **Durum:** erken alfa · **Gerçek giriş:** Windows 10/11 · **Aktarım:** yerel MCP stdio

[English](README.md) · [Mimari diyagram](README.md#architecture) ·
[Güvenlik modeli](docs/SECURITY_MODEL.md) · [Yol haritası](ROADMAP.md)

## Windows kurulumu (x64)

**[Yayımlanmış Windows x64 kurucusunu indir (alpha.2)](https://github.com/ahmetulger504-ops/AI-Control-Bridge/releases/download/v0.1.0-alpha.2/AI-Control-Bridge-Windows-x64-Setup.exe)** · [Sürüm notları ve SHA-256](https://github.com/ahmetulger504-ops/AI-Control-Bridge/releases/tag/v0.1.0-alpha.2)

Yerel Codex ile denemek için kaynak kodu ZIP’i yerine kurulum dosyasını indir. Python, PowerShell, yönetici hesabı veya herkese açık sunucu gerekmez.

1. Kurucuyu çalıştır. **Başlat → AI Control Bridge → Connect to Codex** yolunu izle.
2. **Codex’e bağlan (simülasyon)** veya İngilizce arayüzde **Connect to Codex (simulation)** seçeneğine tıkla, sonra Codex’i kapatıp yeniden aç.
3. Codex’ten `ai-control-bridge-windows` aracının `get_status` komutunu çalıştırmasını iste. Yanıtta `RecordingBackend` görünürse simülasyon hazırdır; Windows’a gerçek tuş gönderilmez.

Kurucu imzasızdır. Windows veya kurum güvenlik engellerini aşma. Gerçek giriş ayrı bir seçenektir, her sunucu açılışında yerel onay ister ve oyun uyumluluğu doğrulanmamıştır. Kaldırmadan önce **Connect to Codex → Bu Codex bağlantısını kaldır** (İngilizce: **Remove this Codex connection**) ile bağlantıyı kaldır.

## Kontrol Laboratuvarı (yalnızca simülasyon)

![Linux CI’da çekilen gerçek Control Lab simülasyon penceresi](docs/images/control-lab.png)

`aicb dashboard` ile işlem planı düzenleyebilir, önizleyebilir, simüle edebilir, basılı sanal tuşları ve sınırlı işlem geçmişini görebilirsin. STOP / LOCK düğmesi yeni işlemleri de engeller. Resume ile tekrar açılır. Bu panel **yalnızca simülasyon** yapar; ayrı çalışan MCP sunucusunu izlemez ve gerçek klavyeye dokunmaz. MCP olmadan yerel paketi `--no-deps` ile kurup kullanılabilir.

```powershell
aicb preview --plan examples/control-lab.json
aicb preview --plan examples/control-lab.json --format text
aicb replay --plan examples/control-lab.json
aicb diagnostics
```

Yeni MCP araçları `preview_sequence` ve `pause_input` komutlarıdır. MCP üzerinden yeniden etkinleştirme aracı yoktur; yerel operatör sunucuyu yeniden başlatır. İşlem planı fiziksel klavyeyi kaydetmez, yalnızca açıkça yazılan komutları saklar. Ayrıntılar: [Kullanım kılavuzu](docs/CONTROL_LAB.md), [Testler](docs/TEST_RESULTS.md).

## Neden geliştiriliyor?

Birçok bilgisayar kontrol arayüzü tuşa kısa süre basabiliyor ancak birden fazla tuşu basılı tutarken fareyi hareket ettirme, yalnızca tek bir görevin sahip olduğu girdileri bırakma veya bir işlem grubunu güvenli biçimde iptal etme konusunda yeterince esnek değil. AI Control Bridge bu kontrol katmanını ekler; kabuk veya rastgele kod çalıştırma yetkisi sunmaz.

## Özellikler

### Klavye
- Harf, rakam, fonksiyon, gezinme ve değiştirici tuşları için izin listesi.
- Kısa basış, süreli basılı tutma, eş zamanlı tuş kombinasyonu ve hotkey.
- Windows `SendInput` üzerinden Unicode metin girişi.
- Gizli/opaque bırakma anahtarı döndüren kalıcı klavye kiraları.

### Fare
- Sol, sağ ve orta fare tuşunu basılı tutma ve tıklama.
- Mutlak ve göreli imleç hareketi.
- Birincil ekranın solunda veya üstünde konumlanan monitörleri de kapsayan sanal masaüstü koordinatları.
- Sınırlandırılmış dikey ve yatay kaydırma.
- Ara noktalara bölünmüş sürükleme.

### İşlem yönetimi
- Katı doğrulamadan geçen eylem dizileri (en fazla 25 adım).
- Paralel eylem grupları (en fazla 8 eylem, grupta en fazla 1 fare eylemi).
- Her işlem için bağımsız giriş kiraları.
- Acil durdurma, işlem nesliyle iptal, watchdog ile otomatik bırakma ve bırakma hatası yeniden denemesi.
- Test ve dry-run için gerçek masaüstüne dokunmayan `RecordingBackend`.

### MCP ve geliştirici arayüzü
- Resmî MCP Python SDK 2.x sunucusu, yerel stdio aktarımı.
- Python `InputController` API'si ve `aicb` komut satırı aracı.
- Türkçe ve İngilizce dokümantasyon.
- Python 3.11, 3.12 ve 3.13 için Windows/Linux CI matrisi.

## Güvenlik sınırları

| Sınır | Varsayılan |
|---|---:|
| Basılı girişin azami ömrü | 30 saniye |
| Tuş kombinasyonu | 8 tuş |
| Eylem dizisi | 25 adım |
| Dizinin tahmini zamanlı çalışma süresi | 120 saniye |
| Paralel grup | 8 eylem |
| Paralel gruptaki fare eylemi | 1 |
| Tek metin girişi | 1.000 Unicode karakter |
| Her eksende kaydırma | ±1.200 wheel birimi |
| Her eksende göreli imleç hareketi | ±5.000 piksel |

- Etkin MCP aktarımı yalnızca yerel `stdio` şeklindedir; ağ dinleyicisi açılmaz.
- Kabuk, PowerShell, rastgele Python kodu, süreç başlatma, dosya sistemi, ekran görüntüsü, mikrofon veya kimlik bilgisi aracı sunulmaz.
- `type_text`, takip edilen Ctrl/Alt/Windows değiştirici tuşları basılıyken çalışmayı reddeder. Metin içeriği sunucu tanı kayıtlarına veya kayıt backend'ine yazılmaz.
- `key_up` ve `mouse_up` ilgili fiziksel girdinin tüm sahiplerini zorla bırakır. Yalnızca bir görevin girdilerini bırakmak için `release_lease` tercih edilmelidir.
- Watchdog, süreç çalışırken en iyi çabayla bırakma yapar. Elektrik kesintisi, işletim sistemi arızası veya sürecin zorla sonlandırılması sonrasında garanti veremez.
- Anti-cheat, güvenli masaüstü, UAC, uygulama erişim kontrolleri veya işletim sistemi kısıtlamaları aşılmaz.

## Kaynak koddan çalıştırmak için gereksinimler

- Python 3.11 veya üzeri.
- Gerçek masaüstü girdisi için Windows 10/11.
- Resmî MCP Python SDK 2.x uyumlu MCP istemcisi.

Denetleyici ve kayıt backend'i Linux'ta test edilebilir. Gerçek giriş yalnızca Windows'ta çalışır.

## Kurulum (PowerShell)

```powershell
git clone https://github.com/ahmetulger504-ops/AI-Control-Bridge.git
cd AI-Control-Bridge
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

## İlk kontroller

```powershell
aicb doctor
aicb version
aicb keys
python -m pytest
ruff check .
```

## Önce güvenli şekilde dene

Dry-run modunda Windows'a gerçek giriş gönderilmez. Eylem türleri ve güvenli tanı bilgileri kaydedilir; yazılan metnin kendisi yerine yalnızca karakter sayısı saklanır.

```powershell
aicb serve --dry-run
```

MCP Inspector için:

```powershell
$env:AICB_DRY_RUN = "1"
uv run mcp dev mcp_server.py
```

Gerçek masaüstünü kontrol etmek istediğine açıkça karar vermeden `AICB_DRY_RUN=1` ayarını kaldırma.

## Gerçek Windows kontrolünü başlat

Dry-run testinden sonra, yalnızca görünür ve hassas olmayan bir masaüstü oturumunda:

```powershell
aicb serve
```

MCP istemci yapılandırma örneği:

```json
{
  "mcpServers": {
    "ai-control-bridge": {
      "command": "C:\\path\\to\\AI-Control-Bridge\\.venv\\Scripts\\python.exe",
      "args": ["-m", "aicontrolbridge"],
      "cwd": "C:\\path\\to\\AI-Control-Bridge"
    }
  }
}
```

İstemci yapılandırma konumları değişebilir. Bu proje ChatGPT'nin yerleşik Computer Use kontrolünü değiştirmez; yerel sunucu yapılandırıldığında MCP destekli istemcilere ek araçlar sağlar.

## MCP araçları

| Araç | Görev |
|---|---|
| `get_status` / `get_capabilities` | Aktif giriş kiralarını, ekran sınırlarını, desteklenen tuşları ve limitleri görme |
| `key_down` / `key_up` | Manuel tuş basılı tutma / o tuşun tüm sahiplerini zorla bırakma |
| `hold_key` / `hold_keys` / `tap_key` / `press_hotkey` | Süreli tuş basışları ve kombinasyonlar |
| `acquire_keys` / `acquire_mouse` | Kalıcı ama süre sınırlandırılmış kira oluşturup gizli bırakma anahtarı alma |
| `release_lease` | Yalnızca tek kira anahtarının sahip olduğu girdileri bırakma |
| `mouse_down` / `mouse_up` / `click_mouse` | Fare tuşu kontrolü |
| `move_mouse` / `move_mouse_relative` / `get_cursor_position` | İmleç kontrolü ve konum sorgusu |
| `scroll_mouse` | Dikey ve yatay kaydırma |
| `type_text` | En fazla 1.000 karakter Unicode metin girişi |
| `drag_mouse` | Sınırlandırılmış sürükleme |
| `run_sequence` | En fazla 25 doğrulanmış sıralı eylem |
| `run_parallel` | En fazla 8 klavye/fare eylemini eş zamanlı yürütme; en fazla 1 fare eylemi |
| `emergency_stop` | Beklemeleri iptal etme, kiraları geçersiz kılma ve takip edilen girdileri bırakma |

### Örnek: W basılıyken imleci hareket ettirme

```json
[
  {"action": "key_down", "key": "W"},
  {"action": "move_mouse_relative", "dx": 120, "dy": -20},
  {"action": "wait", "duration": 1.0},
  {"action": "key_up", "key": "W"}
]
```

### Örnek: klavye ve fareyi aynı anda kontrol etme

```json
[
  {"action": "hold_keys", "keys": ["W", "SHIFT"], "duration": 2.0},
  {"action": "hold_mouse", "button": "right", "duration": 2.0}
]
```

Bu listeyi `run_parallel` aracına gönder. Paralel grupta birden fazla klavye eylemi olabilir ancak yalnızca bir fare basılı tutma veya sürükleme eylemi olabilir.

### Örnek: kalıcı kira anahtarı

```python
from aicontrolbridge import InputController

with InputController() as desktop:
    lease = desktop.acquire_keys(["W", "SHIFT"])
    try:
        desktop.move_mouse_relative(40, 0)
    finally:
        desktop.release_lease(lease["lease_id"])
```

Çağıran taraf bırakmayı unutsa bile kira, yapılandırılmış azami basılı tutma süresi içinde otomatik sona erer.

## Python API ve güvenli demo

```python
from aicontrolbridge import InputController
from aicontrolbridge.backends.recording import RecordingBackend

with InputController(RecordingBackend()) as desktop:
    desktop.press_hotkey(["CTRL", "S"])
    desktop.type_text("Dry-run merhaba")
    desktop.scroll_mouse(delta_y=120)
    print(desktop.get_status())
```

Örnekleri çalıştır:

```powershell
python examples/hold_and_move.py
python examples/parallel_control.py
python examples/type_text_and_scroll.py
```

## Doğrulama durumu

Geliştirme çalışma alanında denetleyici ve taklit Win32 testleri bulunur. Resmî MCP bellek içi entegrasyon testleri projededir; çevrimdışı geliştirme ortamında MCP SDK yoksa atlanabilir. **Bu paket için fiziksel Windows masaüstü testi yapıldığı iddia edilmemektedir.** Ayrıntılar:

- `docs/STATUS.md`
- `docs/TEST_RESULTS.md`
- `docs/TEST_PLAN.md`
- `docs/WINDOWS_SMOKE_TEST.md`
- `docs/ARCHITECTURE.md`
- `docs/SECURITY_MODEL.md`

## Çalışan örnekler

Güvenli kayıt backend'iyle paralel eylem ve token tabanlı sahiplik örnekleri:

```powershell
python examples/parallel_actions.py
python examples/parallel_control.py
python examples/tokenized_lease.py
python examples/type_text_and_scroll.py
```

## Bilinen kısıtlamalar

- Gerçek giriş yalnızca Windows'ta desteklenir. macOS ve Linux backend'leri henüz yoktur.
- Ekran görüntüsü, OCR, pencere listeleme/odaklama veya görsel doğrulama sunulmaz.
- Yönetici uygulamaları, güvenli masaüstü, uzak oturumlar veya korumalı oyunlar sentetik girdiyi reddedebilir. Bu sınırlar aşılmaz.
- Fiziksel Windows davranışı, ekran ölçeklendirme, çoklu monitör uç durumları ve gerçek MCP istemci uyumluluğu manuel olarak doğrulanmalıdır.

## Katkı

`CONTRIBUTING.md` dosyasına bak. Her hata düzeltmesi veya yeni denetleyici davranışı için odaklı test ekle. Kimlik bilgilerini, ekran görüntülerini veya kullanıcı tarafından yazılan metni test/fixture dosyalarına koyma.

## Lisans

MIT. Ayrıntılar `LICENSE` dosyasında.
