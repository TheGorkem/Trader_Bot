Bu telegram botunun adı Bosstify'dır. Fiyat ve sinyal gönderir, alım satım emri vermez.
Sinyaller henüz geçmiş veride sınanmadı ve yatırım tavsiyesi değildir.

KOMUTLAR
/start yazıldığında "Merhaba 👋" mesajını ve komut listesini atar.
/analyze [ad] yazıldığında coin, forex ya da hisse analizi atar. Örnek: /analyze btc, /analyze eurusd, /analyze altın, /analyze aapl, /analyze thyao
  Coinlerde AL/SAT/BEKLE sinyali, forex ve hissede yalnızca eğilim gösterir. Forex ve hissede al/sat kuralları geçmiş sınamayı geçemedi.
  Ad yazılmazsa belirlenmiş coinleri, forex çiftlerini ve hisseleri gösterir. Coin ile aynı adlı hisse için: /analyze hisse t
/price [ad] yazıldığında coin, forex ya da hisse fiyatını, ad yazılmazsa belirlenmiş coinlerin fiyatını gösterir.
/deneme yazıldığında parasız denemenin güncel sinyallerini ve sanal portföyün sonucunu gösterir. Aynı rapor her gün 03:10'da (Türkiye) kendiliğinden gelir.
/startt yazıldığında belirlenmiş aralıklarla otomatik fiyat güncellemelerini başlatır. Bot yeniden başlarsa tekrar yazmak gerekir.
/stop yazıldığında otomatik fiyat güncellemelerini durdurur.

SİNYAL
1 saatlik kapanmış mumlarda 5'lik ortalama 20'lik ortalamayı yukarı keserse AL, aşağı keserse SAT.
Yeni bir kesişim yoksa BEKLE.

FOREX VE HİSSE VERİSİ
https://twelvedata.com adresinden ücretsiz bir anahtar alıp TWELVE_DATA_API_KEY olarak ekle. Ücretsiz plan dakikada 8, günde 800 istek verir; bot aynı sembolü 10 dakika önbellekte tutar.
Ücretsiz plan yalnızca kişisel kullanım içindir. Bot başkalarına açılırsa ücretli lisans gerekir.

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
