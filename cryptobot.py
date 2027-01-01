"""Bosstify Telegram botu: fiyat ve al / sat / bekle sinyali gönderir, emir vermez."""
import asyncio
import datetime
import functools
import logging
import os
from dataclasses import dataclass

import httpx
from dotenv import load_dotenv
from telegram.error import TelegramError
from telegram.ext import ApplicationBuilder, CommandHandler

from market_data import (
    BASE_URL,
    MarketDataError,
    UnknownSymbolError,
    fetch_closed_candles,
    fetch_price,
    normalize_symbol,
)
from paper import paper_report
from quotes import MissingKeyError, Quotes, RateLimitError, forex_pair
from signals import moving_average_signal

logger = logging.getLogger(__name__)

DEFAULT_SYMBOLS = ("BTCUSDT", "BNBUSDT", "ETHUSDT", "DOGEUSDT", "SOLUSDT")
DEFAULT_MARKETS = ("EUR/USD", "USD/TRY", "XAU/USD", "AAPL", "NVDA", "THYAO")
PAPER_JOB = "paper"
PAPER_TIME = datetime.time(0, 10, tzinfo=datetime.timezone.utc)  # günlük mum 00:00'da kapanır
PAPER_RETRY_SECONDS = 1800
TRENDS = {"up": "yukarı", "down": "aşağı", "flat": "yatay"}
MENU = (
    ("start", "karşılama mesajı ve komut listesi"),
    ("analyze", "coin, forex ve hisse analizi, örnek: /analyze eurusd"),
    ("price", "güncel fiyat, örnek: /price aapl"),
    ("deneme", "parasız denemenin sinyalleri ve sonucu"),
    ("startt", "otomatik fiyat güncellemelerini başlatır"),
    ("stop", "otomatik güncellemeleri durdurur"),
)
HELP = (
    "Merhaba 👋 Ben Bosstify.\n\n"
    + "\n".join(f"/{name} - {text}" for name, text in MENU[1:])
    + "\n\nAdı yazmazsan belirlenmiş listeyi gönderirim. "
    "Coin ile aynı adlı hisse için: /analyze hisse t"
)


@dataclass(frozen=True)
class Settings:
    token: str
    allowed_user_ids: frozenset
    update_interval_minutes: int
    twelve_data_key: str = ""


def load_settings(env):
    token = env.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN tanımlı değil. .env.example dosyasına bak.")
    try:
        ids = frozenset(
            int(part) for part in env.get("ALLOWED_USER_IDS", "").split(",") if part.strip())
    except ValueError:
        raise SystemExit("ALLOWED_USER_IDS virgülle ayrılmış sayılardan oluşmalı.") from None
    try:
        interval = int(env.get("UPDATE_INTERVAL_MINUTES") or 60)
    except ValueError:
        interval = 0
    if interval < 1:
        raise SystemExit("UPDATE_INTERVAL_MINUTES en az 1 olan bir tam sayı olmalı.")
    return Settings(token, ids, interval, env.get("TWELVE_DATA_API_KEY", "").strip())


def configure_logging():
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # httpx istek adreslerini INFO ile yazar ve Telegram adresinde token bulunur.
    logging.getLogger("httpx").setLevel(logging.WARNING)


def format_price(value):
    if value == 0 or value >= 1:
        return f"{value:,.2f}"
    return f"{value:.8f}".rstrip("0")


async def price_line(http, symbol):
    return f"{symbol}: {format_price(await fetch_price(http, symbol))}"


async def signal_text(http, symbol):
    signal = moving_average_signal(await fetch_closed_candles(http, symbol))
    if signal is None:
        return f"{symbol}: Yetersiz veri, sinyal yok ❌"
    return (
        f"📊 {symbol} (1 saatlik)\n"
        f"🚦 Sinyal: {signal.action}\n"
        f"Eğilim: {TRENDS[signal.trend]}\n"
        f"Son kapanış: {format_price(signal.close)}\n"
        f"Ortalama (5 / 20): {format_price(signal.short_average)}"
        f" / {format_price(signal.long_average)}"
    )


async def market_price_line(quotes, symbol):
    quote = await quotes.candles(symbol)
    return f"{quote.name}: {quote.price(quote.last)}"


async def market_text(quotes, symbol):
    """Forex ve hisse için eğilim. Al / sat kuralları sınamayı geçmediği için sinyal yok."""
    quote = await quotes.candles(symbol)
    signal = moving_average_signal(quote.candles)
    if signal is None:
        return f"{quote.name}: Yetersiz veri ❌"
    candle = quote.candles.index[-1].tz_convert("Europe/Istanbul")
    return (
        f"📊 {quote.name} (1 saatlik)\n"
        f"Eğilim: {TRENDS[signal.trend]}\n"
        f"Son kapanış: {quote.price(signal.close)}\n"
        f"Ortalama (5 / 20): {quote.price(signal.short_average)}"
        f" / {quote.price(signal.long_average)}\n"
        f"Son mum: {candle:%d.%m.%Y %H:%M}"
    )


async def describe(describe_one, source, symbols):
    """Her sembol için bir metin üretir; birinin hatası diğerlerini durdurmaz."""
    async def safe(symbol):
        try:
            return await describe_one(source, symbol)
        except UnknownSymbolError:
            return f"{symbol}: Bulunamadı ❌"
        except MissingKeyError:
            return f"{symbol}: Forex ve hisse için TWELVE_DATA_API_KEY ayarlanmamış ❌"
        except RateLimitError:
            return f"{symbol}: İstek sınırı doldu, bir dakika sonra tekrar dene ⏳"
        except MarketDataError as error:
            logger.warning("%s verisi alınamadı: %s", symbol, error)
            return f"{symbol}: Veri alınamadı ❌"

    return await asyncio.gather(*(safe(symbol) for symbol in symbols))


def build_app(settings, http):
    async def close_http(_app):
        await http.aclose()

    async def publish_menu(app):
        try:
            await app.bot.set_my_commands(MENU)
        except TelegramError as error:
            logger.warning("Telegram komut menüsü güncellenemedi: %s", error)

    quotes = Quotes(http, settings.twelve_data_key)

    app = (ApplicationBuilder().token(settings.token)
           .post_init(publish_menu).post_shutdown(close_http).build())

    def is_allowed(update):
        user = update.effective_user
        return user is not None and user.id in settings.allowed_user_ids

    def allowed_only(command):
        @functools.wraps(command)
        async def wrapper(update, context):
            if not is_allowed(update):
                await update.effective_message.reply_text("Bu botu kullanma iznin yok.")
                return
            await command(update, context)
        return wrapper

    async def start(update, context):
        if is_allowed(update):
            await update.effective_message.reply_text(HELP)
        elif update.effective_user:
            await update.effective_message.reply_text(
                "Merhaba 👋 Bu bot şu an herkese açık değil.\n"
                f"Telegram kullanıcı ID'n: {update.effective_user.id}")

    async def describe_named(args, coin, market):
        """Önce forex adına, sonra coinlere, en son hisselere bakar."""
        if args[0].lower() == "hisse" and len(args) > 1:
            return (await describe(market, quotes, [args[1].upper()]))[0]
        pair = forex_pair(args[0])
        if pair:
            return (await describe(market, quotes, [pair]))[0]
        try:
            symbol = normalize_symbol(args[0])
            return await coin(http, symbol)
        except UnknownSymbolError:
            if settings.twelve_data_key:
                return (await describe(market, quotes, [args[0].upper()]))[0]
            return (f"{args[0].upper()}: Coinler arasında bulunamadı ❌ "
                    "Forex ve hisse için TWELVE_DATA_API_KEY ayarlanmamış.")
        except MarketDataError as error:
            logger.warning("%s verisi alınamadı: %s", symbol, error)
            return f"{symbol}: Veri alınamadı ❌"

    @allowed_only
    async def analyze(update, context):
        if context.args:
            text = await describe_named(context.args, signal_text, market_text)
        else:
            parts = await describe(signal_text, http, DEFAULT_SYMBOLS)
            if settings.twelve_data_key:
                parts += await describe(market_text, quotes, DEFAULT_MARKETS)
            else:
                parts.append("Forex ve hisse için TWELVE_DATA_API_KEY ayarlanmamış.")
            text = "\n\n".join(parts)
        await update.effective_message.reply_text(text)

    @allowed_only
    async def price(update, context):
        if context.args:
            text = await describe_named(context.args, price_line, market_price_line)
        else:
            text = "\n".join(await describe(price_line, http, DEFAULT_SYMBOLS))
        await update.effective_message.reply_text(text)

    async def send_prices(context):
        lines = await describe(price_line, http, DEFAULT_SYMBOLS)
        await context.bot.send_message(chat_id=context.job.chat_id, text="\n".join(lines))

    @allowed_only
    async def deneme(update, context):
        try:
            text = await paper_report(http)
        except MarketDataError as error:
            logger.warning("Deneme verisi alınamadı: %s", error)
            text = "Deneme verisi alınamadı ❌ Biraz sonra tekrar dene."
        await update.effective_message.reply_text(text)

    async def send_paper_report(context):
        try:
            text = await paper_report(http)
        except MarketDataError as error:
            logger.warning("Günlük deneme raporu ertelendi: %s", error)
            context.job_queue.run_once(send_paper_report, PAPER_RETRY_SECONDS, name=PAPER_JOB)
            return
        for user_id in settings.allowed_user_ids:
            try:
                await context.bot.send_message(chat_id=user_id, text=text)
            except TelegramError as error:
                logger.warning("Günlük rapor %s kullanıcısına gönderilemedi: %s", user_id, error)

    def cancel_updates(context, chat_id):
        jobs = context.job_queue.get_jobs_by_name(str(chat_id))
        for job in jobs:
            job.schedule_removal()
        return bool(jobs)

    @allowed_only
    async def startt(update, context):
        chat_id = update.effective_chat.id
        cancel_updates(context, chat_id)
        minutes = settings.update_interval_minutes
        context.job_queue.run_repeating(
            send_prices, interval=minutes * 60, first=1, chat_id=chat_id, name=str(chat_id))
        await update.effective_message.reply_text(
            f"Her {minutes} dakikada bir fiyat göndereceğim. Durdurmak için /stop yaz.")

    @allowed_only
    async def stop(update, context):
        stopped = cancel_updates(context, update.effective_chat.id)
        await update.effective_message.reply_text(
            "Otomatik güncellemeler durduruldu." if stopped
            else "Şu an çalışan bir otomatik güncelleme yok.")

    for name, command in {"start": start, "analyze": analyze, "price": price, "deneme": deneme,
                          "startt": startt, "stop": stop}.items():
        app.add_handler(CommandHandler(name, command))
    app.job_queue.run_daily(send_paper_report, PAPER_TIME, name=PAPER_JOB)
    return app


def main():
    load_dotenv()
    configure_logging()
    settings = load_settings(os.environ)
    if not settings.allowed_user_ids:
        logger.warning("ALLOWED_USER_IDS boş: komutları kimse kullanamaz. ID için /start yaz.")
    http = httpx.AsyncClient(base_url=BASE_URL, timeout=10)
    build_app(settings, http).run_polling()


if __name__ == "__main__":
    main()
