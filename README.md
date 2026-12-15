# it-geo-atlas

Engineering Atlas 2.0 — универсальный инженерный атлас для веб-разработчиков. На одной карте можно проследить работу веб-системы от взаимодействия сервисов до оборудования (L0–L5) и проверить себя без исходных уроков. [Бизнес-требования и OpenSpec](openspec/changes/define-engineering-atlas/proposal.md). [Лаунчер](semantic-zoom-poc/README.md) открывает [единую карту](semantic-zoom-poc/minion-runner-atlas.drawio), [классику](ItAtlas.drawio) или демо. [Методика](learning-methodology.md) · [Инструкция проекта](project-instructions.md) · [Справочник доменов](docs/web-architecture-v2/wiki/README.md) · [История решений](docs/history.md) · [История миграции](docs/master-03/README.md).

[Концентрическая география](docs/concentric.md) описывает центры L0–L5, рост 18 направлений, обновление обзора и переходы из попапов.

## Установка и быстрые проверки

Запускайте из корня клона в POSIX shell. Проверено с Python 3.10 (стандартная библиотека), Git, curl 7.71+ и Node.js 20 с npm. Для браузера нужны Google Chrome, Playwright 1.64.1 из lockfile и работающий Docker с Compose, поддерживающим additional_contexts и BuildKit.

```sh
unset NODE_PATH ATLAS_VIEWER
npm ci
npm test
python3 -B atlas_preview.py semantic-zoom-poc/minion-runner-atlas.drawio
python3 -B docs/web-architecture-v2/locate.py --between processing storage
```

## Изолированный стенд и Chrome

Выберите свободный порт и уникальное имя проекта для каждого клона. Сохраните переменные в том же терминале до остановки. Без переменных используются 8765 и it-geo-atlas. Старый ATLAS_VIEWER переопределяет адрес только в Node, поэтому уберите его перед проверкой.

```sh
export ATLAS_PORT=8780 COMPOSE_PROJECT_NAME=atlas-check
export COMPOSE_FILE=semantic-zoom-poc/compose.yaml
docker compose config
docker compose up -d --build
url="http://127.0.0.1:$ATLAS_PORT/atlas"
curl --retry 30 --retry-all-errors --retry-delay 1 -fsS "$url/minion-runner-atlas.drawio" | cmp - semantic-zoom-poc/minion-runner-atlas.drawio
echo "$url/open.html"
npm run test:browser
```

Compose публикует только 127.0.0.1. ATLAS_PORT задаёт порт, DRAWIO_SERVER_URL и адрес тестов. Образ jgraph/drawio:32.8.0 получает классику через дополнительный контекст из корня. После изменения XML или плагинов повторите сборку и сверку байтов. Браузерные тесты проверяют заметки, зум, три автономных HTML без сети и контроль камеры с намеренно неполным сценарием. Экспорты остаются во временном каталоге. Для остановки выполните `docker compose down` с теми же переменными после проверки урока.

## Пробный урок

В свежем клоне при работающем стенде выполните один раз

```sh
python3 -B -m atlas_tools start git-smoke
python3 -B -m atlas_tools locate git-smoke
python3 -B -m atlas_tools.compact git-smoke density
python3 -B -m atlas_tools.compact git-smoke plan network 4 1840 1040
python3 -B scripts/atlas_git_smoke.py
git status --short
```

Скрипт использует реестр текущей версии и координаты, выданные планировщиком. Он резервирует кадр на копии, добавляет пример recv(3), выполняет bind, check и viewer-check с входом и возвратом в Full HD. Снимки и отчёт находятся в atlas-work/git-smoke/viewer. Тест не применяет урок. Не используйте имя git-smoke для своих черновиков.

## Работа автора

Следуйте [протоколу](atlas-agent.md), [командам](atlas_tools/README.md) и [правилам размещения](atlas_tools/compact.md). Хук Codex в доверенном проекте блокирует прямую правку основной карты через apply_patch. Запускайте Codex внутри этого Git-клона.

1. Создайте копию через start, проверьте locate и density. Спланируйте место через compact plan, затем зарезервируйте его с --reserve.
2. Заполните lesson.json, добавьте фигуры в draft.drawio, свяжите ID с адресом через compact bind. Запустите check и viewer-check на полученном scenarios.json. Браузер подменяет XML только в тестовой вкладке.
3. Проверьте снимки и заключение review.json, выполните ready. Только по отдельной команде владельца примените согласованный fingerprint через apply.
4. Проверьте XML и добавьте в **один коммит** карту и atlas-domains/&lt;SHA-256 XML&gt;.json. Корневой atlas-domains.json хранит исходную географию. Снимок выбирается по байтам XML. Не меняйте контрольные суммы вручную. Локальная пересборка и git push выполняются отдельно.

## Состав и права

В atlas_tools/fixtures сохранены входы регрессий и исторического плана. Его locate.py сверяет исходные SHA. Координаты новых уроков берите из текущего реестра. Рабочие уроки, журналы, личные вложения, резервные копии, эксперименты LikeC4 и atlas-comparison-poc в поставку не входят. Отложенный прототип 8766 сохранён отдельно в compose.lesson.yaml и live, основной запуск его не затрагивает.

Карты и учебные материалы не получили отдельной публичной лицензии. Перед распространением подтвердите права у владельца. HTML включает все листы, скрытые заметки, плагины и viewer-static.min.js из локального образа. Сам просмотрщик и готовые экспорты в Git не включены. Для передачи HTML проверьте содержимое и приложите [лицензию draw.io 32.8.0](https://github.com/jgraph/drawio/blob/v32.8.0/LICENSE), необходимые уведомления и лицензии сторонних библиотек. Учитывайте [условия для наборов значков и трафаретов](https://github.com/jgraph/drawio/blob/v32.8.0/README.md#license).
