Bu telegram botunun adı Bosstify'dır. Fiyat ve sinyal gönderir, alım satım emri vermez.
Sinyaller henüz geçmiş veride sınanmadı ve yatırım tavsiyesi değildir.

KOMUTLAR
/start yazıldığında "Merhaba 👋" mesajını ve komut listesini atar.
/analyze [coin] yazıldığında girilen coin için, coin yazılmazsa belirlenmiş coinler için analiz sonucunu atar (AL/SAT/BEKLE).
/price [coin] yazıldığında girilen coinin, coin yazılmazsa belirlenmiş coinlerin anlık fiyatını gösterir.
/startt yazıldığında belirlenmiş aralıklarla otomatik fiyat güncellemelerini başlatır. Bot yeniden başlarsa tekrar yazmak gerekir.
/stop yazıldığında otomatik fiyat güncellemelerini durdurur.

SİNYAL
1 saatlik kapanmış mumlarda 5'lik ortalama 20'lik ortalamayı yukarı keserse AL, aşağı keserse SAT.
Yeni bir kesişim yoksa BEKLE.

KURULUM
1. python3 -m venv .venv && source .venv/bin/activate
2. pip install -r requirements.txt
3. cp .env.example .env
4. .env içine @BotFather'dan aldığın token'ı yaz. Token'ı koda ya da GitHub'a koyma.
5. python cryptobot.py
6. Bota /start yaz, gelen ID'yi .env içindeki ALLOWED_USER_IDS satırına ekle ve botu yeniden başlat.

TEST
pip install -r requirements-dev.txt && pytest

STRATEJİ SINAMA
python compare_strategies.py stratejileri 2021'den bu yana gerçek Binance fiyatlarıyla, komisyon dahil karşılaştırır.
python compare_portfolios.py 18 coinle günlük portföy stratejilerini 2018'den bu yana sınar.
