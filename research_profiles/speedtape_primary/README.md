# Основной профиль исследования Fleet65 — SpeedTape H1 veto (paper only)

Версия **fleet65-speedtape-h1-veto-paper-v1** заморожена по решению владельца проекта на результате **$1 010,94**. Это default entry point для дальнейших бумажных исследований, не активный/live торговый бот.

Полная цепочка: ABC + sweep/supertrend veto + AMD far target + ограничение противоположным OB + strong D1 + действующий текущий M15 Fibonacci (1,618 / структурный SL с сохранением риска) + активные Tokyo/London/New York sessions + вето противоположного свежего H1 сигнала именно собственного 65 SpeedTape Pine. У 65 SpeedTape это volume/range, не секундные принты биржи: volume×1,3 либо density×1,5, тень ≥30%, закрытие в соответствующей половине свечи, память с сигнального H1 бара и пяти последующих H1 баров включительно. Только завершённые H1 доступны в момент M15 сигнала. WAIT разрешён, opposite запрещён. Никаких доработок $1 016,50 или дополнительных фильтров.

## Запуск: reproducible offline paper replay

Из корня репозитория после установки requirements.txt:

    python -m bot.research.speedtape_primary --data-dir /path/to/prepared/market-data --output-dir /path/to/new/output --verify

По умолчанию используется сохранённый список 391 pre-Fib кандидата, но Fib, сессии и H1 veto пересчитываются из подтверждённых минутных данных. Параметры, SHA входов, 275 ожидаемых допущенных планов и 6 контрольных журналов в этой папке. При любых несовпадениях проверка останавливается. Выходной каталог должен быть новым. Никакой сети/ордеров.

Полная регенерация upstream из свечей, с повторной сверкой исходного списка кандидатов, планов и шести журналов:

    python -m bot.research.speedtape_primary --data-dir /path/to/prepared/market-data --output-dir /path/to/new/rebuild --verify --rebuild-upstream

Для новой независимой проверки нужны непрерывные официальные закрытые данные и funding; сохраните начало минутного архива 2025-11-10 UTC, mark с 2025-12-20, старший D1 от 2024-11-11 UTC. Подайте подготовленные массивы с новыми закрытыми свечами и датами:

    python -m bot.research.speedtape_primary --data-dir /path/to/prepared/extended-data --output-dir /path/to/new/forward --rebuild-upstream --start 2026-12-20 --end 2027-01-08

Этот путь не обещает получить свечи автоматически. Требуется отдельно подготовленный DATA каталог; никакого fallback к spot futures или к неподтверждённым источникам. Форматы, SHA, URL исходных архивов и источники корректировок mark/funding/D1 перечислены в input_manifest.json и соседних source manifest. Raw market archive не коммитится.

- klines_SYMBOL.npy: 6 колонок [open,high,low,close,base_volume,quote_volume], каждая минута без пропуска от 2025-11-10 UTC.
- marks_SYMBOL.npy: 4 колонки [open,high,low,close], от 2025-12-20 UTC.
- funding.csv: symbol,funding_time_ms,funding_rate,mark_price (реальные funding).
- trend-daily/SYMBOL.npy: [timestamp_s,open,high,low,close,base_volume,quote_volume] от 2024-11-11 UTC, только закрытые D1.
- Номинал не более $400 на позицию ($20×20), начальные $300 paper, максимум две позиции, один стоп/TP, без time stop, маржа risk-equivalent (не превышает плановый прежний cash risk). Комиссия .04% и проскальзывание .01% на сторону, стресс вдвое, mark-aware DD / actual funding, stop первым в неоднозначной минуте.

## Зафиксированные исходы
Проверенный год 20.12.2025–19.12.2026 UTC: **$1010.94** balance, +$710.94 net, 72/114, win 63.16%, mark DD12.07%; stress $968.18/DD12.72%. Первые 9 месяцев $688.17/DD12.07%, последние 3 месяца (отдельные $300) $622.76/DD13.14%, stress $605.35/DD13.81%. В последнем квартале DD немного выше прежней $928.20 версии. Результат выбран ретроспективно из просмотренной истории, не доказательство будущей доходности. Независимая проверка нужна.

Прежние $807.57/$890.97/$928.20 остаются отдельными контрольными версиями; работа с новым профилем их не меняет. Этот каталог и модули не меняют прежний spot runner и не подключают реальный API. Native TradingView runtime не проверялся, H1 side-memory портирован из оригинального Pine с source hash в profile.json.
