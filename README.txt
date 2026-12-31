Bu telegram botunun adı Bosstify'dır. Fiyat ve sinyal gönderir, alım satım emri vermez.
Sinyaller henüz geçmiş veride sınanmadı ve yatırım tavsiyesi değildir.

KOMUTLAR
/start yazıldığında "Merhaba 👋" mesajını ve komut listesini atar.
/analyze [coin] yazıldığında girilen coin için, coin yazılmazsa belirlenmiş coinler için analiz sonucunu atar (AL/SAT/BEKLE).
/price [coin] yazıldığında girilen coinin, coin yazılmazsa belirlenmiş coinlerin anlık fiyatını gösterir.
/deneme yazıldığında parasız denemenin güncel sinyallerini ve sanal portföyün sonucunu gösterir. Aynı rapor her gün 03:10'da (Türkiye) kendiliğinden gelir.
/haber yazıldığında kripto haberlerinin son 3 gündeki tonunu ve son başlıkları (İngilizce) gösterir. Saatte bir yenilenir, sinyalleri etkilemez.
/startt yazıldığında belirlenmiş aralıklarla otomatik fiyat güncellemelerini başlatır. Bot yeniden başlarsa tekrar yazmak gerekir.
/stop yazıldığında otomatik fiyat güncellemelerini durdurur.

SİNYAL
1 saatlik kapanmış mumlarda 5'lik ortalama 20'lik ortalamayı yukarı keserse AL, aşağı keserse SAT.
Yeni bir kesişim yoksa BEKLE.

PARASIZ DENEME
Kırılım + BTC filtresi stratejisini 18 coinde, 1 Ocak 2027'den itibaren sanal 10.000 USDT ile izler.
Günlük kapanış 20 günün en yükseğini aşarsa AL, 10 günün en düşüğünün altına inerse SAT. BTC 100 günlük ortalamasının altındaysa hepsi nakitte.
Bu strateji geçmiş sınamada başarı ölçütünü geçemedi; gerçek parayla kullanma. Bot kapalı kalırsa mesaj gelmez ama sonuç eksilmez.

KURULUM
1. python3 -m venv .venv && source .venv/bin/activate
2. pip install -r requirements.txt
3. cp .env.example .env
4. .env içine @BotFather'dan aldığın token'ı yaz. Token'ı koda ya da GitHub'a koyma.
5. python cryptobot.py
6. Bota /start yaz, gelen ID'yi .env içindeki ALLOWED_USER_IDS satırına ekle ve botu yeniden başlat.

SÜREKLİ VE ÜCRETSİZ ÇALIŞTIRMA (RAILWAY)
Railway'in ücretsiz planı kart istemez ve ayda 5 dolarlık kullanım verir. Bot ölçümde yaklaşık 110 MB bellek kullandı, bu ayda yaklaşık 1 dolarlık kullanımdır.
1. Bilgisayardaki botu Ctrl+C ile durdur. Aynı token'la iki bot birlikte çalışamaz.
2. https://railway.com adresinde GitHub hesabınla giriş yap.
3. New Project > GitHub repo yolundan Trader_Bot deposunu seç, sonra Deploy Now yerine Add variables düğmesine bas.
4. TELEGRAM_BOT_TOKEN ve ALLOWED_USER_IDS değerlerini .env dosyandaki gibi ekle, sonra üstteki Deploy düğmesine bas.
5. Telegram'da /price btc ve /deneme yazarak dene.
Domain açmana gerek yok. main dalına giren her değişiklik kendiliğinden yayına alınır.

TEST
pip install -r requirements-dev.txt && pytest

STRATEJİ SINAMA
python compare_strategies.py stratejileri 2021'den bu yana gerçek Binance fiyatlarıyla, komisyon dahil karşılaştırır.
python compare_portfolios.py 18 coinle günlük portföy stratejilerini 2018'den bu yana sınar.
python compare_news.py haber tonunun stratejiye katkısını sınar. 2018-2026 sonucunda haber kuralları stratejiyi kötüleştirdi, bu yüzden sinyallere katılmadı.
