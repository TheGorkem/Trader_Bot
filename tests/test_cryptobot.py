import logging
from types import SimpleNamespace

import httpx
import pytest

import cryptobot
from cryptobot import Settings, build_app, format_price, load_settings

HOUR = 3_600_000
TOKEN = "123:test"


class Chat:
    """Bir Telegram sohbetinin yerine geçer ve gönderilen mesajları tutar."""

    def __init__(self, handler, allowed=(1,), user_id=1, key=""):
        self.sent = []
        self.requested = []

        def record(request):
            self.requested.append(request.url.params.get("symbol"))
            return handler(request)

        self.http = httpx.AsyncClient(
            transport=httpx.MockTransport(record), base_url="https://example.test")
        settings = Settings(TOKEN, frozenset(allowed), 60, key)
        self.app = build_app(settings, self.http)

        async def reply_text(text):
            self.sent.append(text)

        async def send_message(chat_id, text):
            self.sent.append(text)

        self.update = SimpleNamespace(
            effective_user=SimpleNamespace(id=user_id),
            effective_chat=SimpleNamespace(id=7),
            effective_message=SimpleNamespace(reply_text=reply_text),
        )
        self.context = SimpleNamespace(
            args=[], application=self.app, job_queue=self.app.job_queue,
            bot=SimpleNamespace(send_message=send_message), job=None)

    async def send(self, command, *args):
        self.context.args = list(args)
        handler = next(h for h in self.app.handlers[0] if command in h.commands)
        await handler.callback(self.update, self.context)

    def jobs(self):
        return [j for j in self.app.job_queue.jobs()
                if not j.removed and j.name != cryptobot.PAPER_JOB]


def prices(request):
    symbol = request.url.params["symbol"]
    if symbol == "NOPEUSDT":
        return httpx.Response(400, json={"code": -1121, "msg": "Invalid symbol."})
    return httpx.Response(200, json={"symbol": symbol, "price": "0.1234"})


def rising(request):
    rows = [[i * HOUR, "1", "1", "1", str(i + 1), "1", (i + 1) * HOUR - 1,
             "1", 1, "1", "1", "0"] for i in range(40)]
    return httpx.Response(200, json=rows)


def test_settings_need_a_token():
    with pytest.raises(SystemExit, match="TELEGRAM_BOT_TOKEN"):
        load_settings({})


def test_settings_are_read_from_the_environment():
    settings = load_settings({"TELEGRAM_BOT_TOKEN": TOKEN, "ALLOWED_USER_IDS": "1, 22",
                              "UPDATE_INTERVAL_MINUTES": "15", "TWELVE_DATA_API_KEY": " k "})
    assert settings == Settings(TOKEN, frozenset({1, 22}), 15, "k")


def test_nobody_is_allowed_by_default():
    settings = load_settings({"TELEGRAM_BOT_TOKEN": TOKEN, "ALLOWED_USER_IDS": ""})
    assert settings.allowed_user_ids == frozenset()
    assert settings.update_interval_minutes == 60


@pytest.mark.parametrize("name,value", [
    ("ALLOWED_USER_IDS", "gorkem"),
    ("UPDATE_INTERVAL_MINUTES", "0"),
    ("UPDATE_INTERVAL_MINUTES", "sık"),
])
def test_invalid_settings_name_the_setting(name, value):
    with pytest.raises(SystemExit, match=name):
        load_settings({"TELEGRAM_BOT_TOKEN": TOKEN, name: value})


def test_token_never_reaches_the_logs(caplog):
    # httpx her isteğin adresini INFO ile yazar; Telegram adresinde token vardır.
    cryptobot.configure_logging()
    assert not logging.getLogger("httpx").isEnabledFor(logging.INFO)


@pytest.mark.parametrize("value,text", [
    (0.1234, "0.1234"), (0.00001234, "0.00001234"), (98765.4321, "98,765.43"),
    (1.5, "1.50"), (0.0, "0.00"),
])
def test_format_price(value, text):
    assert format_price(value) == text


async def test_start_tells_a_stranger_their_id_only():
    chat = Chat(prices, user_id=99)
    await chat.send("start")
    assert "99" in chat.sent[0]
    assert "/analyze" not in chat.sent[0]


async def test_start_lists_the_commands():
    chat = Chat(prices)
    await chat.send("start")
    for command in ("/analyze", "/price", "/startt", "/stop"):
        assert command in chat.sent[0]


@pytest.mark.parametrize("command", ["analyze", "price", "startt", "stop"])
async def test_strangers_cannot_use_commands(command):
    chat = Chat(prices, user_id=99)
    await chat.send(command, "btc")
    assert chat.requested == []
    assert chat.jobs() == []
    assert "iznin yok" in chat.sent[0]


async def test_price_of_one_coin():
    chat = Chat(prices)
    await chat.send("price", "doge")
    assert chat.requested == ["DOGEUSDT"]
    assert "DOGEUSDT: 0.1234" in chat.sent[0]


async def test_price_without_a_coin_covers_the_default_list():
    chat = Chat(prices)
    await chat.send("price")
    assert sorted(chat.requested) == sorted(cryptobot.DEFAULT_SYMBOLS)
    assert len(chat.sent) == 1


async def test_unknown_coin():
    chat = Chat(prices)
    await chat.send("price", "nope")
    assert "bulunamadı" in chat.sent[0]


async def test_binance_failure_is_reported():
    chat = Chat(lambda r: httpx.Response(500))
    await chat.send("price", "btc")
    assert "alınamadı" in chat.sent[0]


async def test_analyze_uses_the_coin_that_was_typed():
    chat = Chat(rising)
    await chat.send("analyze", "xrp")
    assert chat.requested == ["XRPUSDT"]
    assert len(chat.sent) == 1
    assert "XRPUSDT" in chat.sent[0]
    assert "BEKLE" in chat.sent[0]


async def test_analyze_without_a_coin_covers_the_default_list():
    chat = Chat(rising)
    await chat.send("analyze")
    assert sorted(chat.requested) == sorted(cryptobot.DEFAULT_SYMBOLS)


async def test_analyze_says_when_there_is_too_little_data():
    chat = Chat(lambda r: httpx.Response(200, json=[]))
    await chat.send("analyze", "btc")
    assert "yetersiz veri" in chat.sent[0].lower()


async def test_startt_schedules_updates_once():
    chat = Chat(prices)
    await chat.send("startt")
    await chat.send("startt")
    assert len(chat.jobs()) == 1
    assert "60" in chat.sent[0]


async def test_scheduled_update_sends_prices():
    chat = Chat(prices)
    await chat.send("startt")
    chat.context.job = chat.jobs()[0]
    await chat.jobs()[0].callback(chat.context)
    assert "BTCUSDT: 0.1234" in chat.sent[-1]


async def test_stop_cancels_updates():
    chat = Chat(prices)
    await chat.send("startt")
    await chat.send("stop")
    assert chat.jobs() == []


async def test_stop_when_nothing_is_running():
    chat = Chat(prices)
    await chat.send("stop")
    assert "çalışan" in chat.sent[0]


async def test_paper_report_command(monkeypatch):
    async def report(http):
        return "sanal portföy"

    monkeypatch.setattr(cryptobot, "paper_report", report)
    chat = Chat(prices)
    await chat.send("deneme")
    assert chat.sent == ["sanal portföy"]


async def test_strangers_cannot_see_the_paper_report():
    chat = Chat(prices, user_id=99)
    await chat.send("deneme")
    assert chat.requested == []
    assert "iznin yok" in chat.sent[0]


async def test_paper_report_command_says_when_data_is_missing():
    chat = Chat(lambda r: httpx.Response(500))
    await chat.send("deneme")
    assert "alınamadı" in chat.sent[0]


def paper_job(chat):
    return chat.app.job_queue.get_jobs_by_name(cryptobot.PAPER_JOB)


async def test_daily_paper_report_goes_to_every_allowed_user(monkeypatch):
    async def report(http):
        return "günlük"

    monkeypatch.setattr(cryptobot, "paper_report", report)
    chat = Chat(prices, allowed=(1, 2))
    received = []

    async def send_message(chat_id, text):
        if chat_id == 1:
            raise cryptobot.TelegramError("bota hiç yazmamış")
        received.append((chat_id, text))

    chat.context.bot = SimpleNamespace(send_message=send_message)
    chat.context.job = paper_job(chat)[0]
    await chat.context.job.callback(chat.context)
    assert received == [(2, "günlük")]


async def test_daily_paper_report_is_retried_when_data_is_missing():
    chat = Chat(lambda r: httpx.Response(500))
    chat.context.job = paper_job(chat)[0]
    await chat.context.job.callback(chat.context)
    assert chat.sent == []
    assert len(paper_job(chat)) == 2


class MenuBot:
    def __init__(self, error=None):
        self.menu, self.error = None, error

    async def set_my_commands(self, commands):
        if self.error:
            raise self.error
        self.menu = [name for name, _ in commands]


async def test_telegram_menu_lists_every_command():
    chat = Chat(prices)
    bot = MenuBot()
    await chat.app.post_init(SimpleNamespace(bot=bot))
    handled = {c for h in chat.app.handlers[0] for c in h.commands}
    assert set(bot.menu) == handled
    assert "deneme" in bot.menu


async def test_bot_still_starts_when_the_menu_cannot_be_updated():
    chat = Chat(prices)
    await chat.app.post_init(SimpleNamespace(bot=MenuBot(cryptobot.TelegramError("ağ yok"))))


def every_market(request):
    """Binance yalnızca coinleri, Twelve Data forex ve hisseleri tanır."""
    if request.url.host == "api.twelvedata.com":
        symbol = request.url.params["symbol"]
        if symbol == "NOPE":
            return httpx.Response(404, json={"code": 404, "status": "error"})
        values = [{"datetime": f"2026-12-{1 + i // 24:02d} {i % 24:02d}:00:00", "open": "1", "high": "1",
                   "low": "1", "close": str(100 + i)} for i in reversed(range(60))]
        return httpx.Response(200, json={
            "meta": {"symbol": symbol, "currency": "USD", "exchange": "NASDAQ"}, "values": values})
    if request.url.params["symbol"] in ("AAPLUSDT", "NOPEUSDT"):
        return httpx.Response(400, json={"code": -1121, "msg": "Invalid symbol."})
    return rising(request)


async def test_analyze_forex():
    chat = Chat(every_market, key="k")
    await chat.send("analyze", "eurusd")
    assert chat.requested == ["EUR/USD"]
    assert "EUR/USD" in chat.sent[0]
    assert "Eğilim: yukarı" in chat.sent[0]


async def test_analyze_falls_back_to_stocks_when_there_is_no_such_coin():
    chat = Chat(every_market, key="k")
    await chat.send("analyze", "aapl")
    assert chat.requested == ["AAPLUSDT", "AAPL"]
    assert "AAPL (NASDAQ)" in chat.sent[0]


async def test_forex_and_stocks_show_the_trend_but_no_buy_or_sell():
    chat = Chat(every_market, key="k")
    await chat.send("analyze", "aapl")
    assert "Sinyal" not in chat.sent[0]
    assert "AL" not in chat.sent[0].replace("AAPL", "")


async def test_hisse_keyword_skips_the_coin_with_the_same_name():
    chat = Chat(every_market, key="k")
    await chat.send("analyze", "hisse", "sol")
    assert chat.requested == ["SOL"]


async def test_analyze_unknown_everywhere():
    chat = Chat(every_market, key="k")
    await chat.send("analyze", "nope")
    assert "Bulunamadı" in chat.sent[0]


async def test_analyze_without_a_symbol_covers_every_market():
    chat = Chat(every_market, key="k")
    await chat.send("analyze")
    wanted = {*cryptobot.DEFAULT_SYMBOLS, *cryptobot.DEFAULT_MARKETS}
    assert set(chat.requested) == wanted
    assert len(cryptobot.DEFAULT_MARKETS) <= 8  # ücretsiz planın dakikalık sınırı


async def test_forex_without_a_key_explains_what_is_missing():
    chat = Chat(every_market)
    await chat.send("analyze", "eurusd")
    assert "TWELVE_DATA_API_KEY" in chat.sent[0]


async def test_analyze_without_a_symbol_or_key_still_shows_coins():
    chat = Chat(every_market)
    await chat.send("analyze")
    assert set(chat.requested) == set(cryptobot.DEFAULT_SYMBOLS)
    assert chat.sent[0].count("TWELVE_DATA_API_KEY") == 1


async def test_price_of_a_stock():
    chat = Chat(every_market, key="k")
    await chat.send("price", "aapl")
    assert "AAPL (NASDAQ): 159.00 USD" in chat.sent[0]


async def test_forex_prices_show_four_decimals():
    def handler(request):
        return httpx.Response(200, json={"meta": {}, "values": [
            {"datetime": "2026-12-01 00:00:00", "close": "1.05512"}]})

    chat = Chat(handler, key="k")
    await chat.send("price", "eurusd")
    await chat.send("price", "altın")
    assert chat.sent == ["EUR/USD: 1.0551", "XAU/USD: 1.06"]
