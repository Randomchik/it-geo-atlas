# Справочник автора · Engineering Atlas 2.0

[Схема](../matrix.md) · [Карта всех уровней](../maps/all.png) · [Инструкция](../author.md) · [Границы между доменами](boundaries.md)

Выбери, чьё состояние объясняет прогноз. Затем найди масштаб вопроса. Номер после точки обозначает LOD, после косой черты — ветвь сверху вниз. Нажми адрес в таблице для перехода к теме. Примеры ниже учебные. Они не означают, что материал уже есть на постоянной карте.

| Домен | Кто чем управляет | Представленные уровни | Ось X |
|---|---|---|---:|
| [Клиент и UI](client.md) | Браузер и UI владеют документом, состоянием представления и кадром | [`client.0`](client.md#l0) · [`client.2`](client.md#l2) · [`client.3`](client.md#l3) · [`client.4`](client.md#l4) | 1024 |
| [Доступ](identity.md) | Проверяющий хранит идентичность, права и решение о допуске субъекта | [`identity.0`](identity.md#l0) · [`identity.1`](identity.md#l1) · [`identity.3`](identity.md#l3) | 3072 |
| [Вход и прокси](edge.md) | Прокси владеет входной сессией и выбором upstream | [`edge.0`](edge.md#l0) · [`edge.1`](edge.md#l1) · [`edge.2`](edge.md#l2) · [`edge.3`](edge.md#l3) | 5120 |
| [Сеть](network.md) | Маршрутизатор и стек поддерживают путь и транспортное состояние | [`network.0`](network.md#l0) · [`network.1`](network.md#l1) · [`network.2`](network.md#l2) · [`network.3`](network.md#l3) · [`network.4`](network.md#l4) · [`network.5`](network.md#l5) | 7168 |
| [Приложение](application.md) | Обработчик определяет семантику операции и управляет состоянием вызова | [`application.0`](application.md#l0) · [`application.1`](application.md#l1) · [`application.2`](application.md#l2) · [`application.3`](application.md#l3) | 9216 |
| [Конкурентность](concurrency.md) | Участники протокола согласуют доступ, порядок и число одновременно разрешённых работ | [`concurrency.0`](concurrency.md#l0) · [`concurrency.1`](concurrency.md#l1) · [`concurrency.2`](concurrency.md#l2) · [`concurrency.3`](concurrency.md#l3) · [`concurrency.4`](concurrency.md#l4) · [`concurrency.5`](concurrency.md#l5) | 11264 |
| [Сообщения](messaging.md) | Брокер и потребитель управляют подтверждениями, смещениями и повторной доставкой | [`messaging.0`](messaging.md#l0) · [`messaging.1`](messaging.md#l1) · [`messaging.2`](messaging.md#l2) · [`messaging.3`](messaging.md#l3) | 13312 |
| [Обработка данных](processing.md) | Вычислитель ведёт план, промежуточные наборы и прогресс преобразования | [`processing.0`](processing.md#l0) · [`processing.1`](processing.md#l1) · [`processing.2`](processing.md#l2) · [`processing.3`](processing.md#l3) · [`processing.4`](processing.md#l4) | 15360 |
| [Хранение](storage.md) | Держатель данных отвечает за записи, их копии, сохранность и видимость | [`storage.0`](storage.md#l0) · [`storage.1`](storage.md#l1) · [`storage.2`](storage.md#l2) · [`storage.3`](storage.md#l3) · [`storage.4`](storage.md#l4) · [`storage.5`](storage.md#l5) | 17408 |
| [Наблюдаемость](telemetry.md) | Инструментация и коллектор управляют контекстом трассы и рядами измерений | [`telemetry.0`](telemetry.md#l0) · [`telemetry.1`](telemetry.md#l1) · [`telemetry.2`](telemetry.md#l2) · [`telemetry.3`](telemetry.md#l3) · [`telemetry.4`](telemetry.md#l4) | 19456 |
| [Runtime языка](runtime.md) | Интерпретатор или движок управляет объектами языка и очередью готовых задач | [`runtime.2`](runtime.md#l2) · [`runtime.3`](runtime.md#l3) · [`runtime.4`](runtime.md#l4) | 21504 |
| [Изоляция](isolation.md) | Контейнерная среда или гипервизор задаёт границы окружения и видимости ресурсов | [`isolation.1`](isolation.md#l1) · [`isolation.2`](isolation.md#l2) · [`isolation.4`](isolation.md#l4) | 23552 |
| [Ресурсы ОС](execution.md) | ОС ведёт состояние задач, память и бюджеты исполнения | [`execution.2`](execution.md#l2) · [`execution.4`](execution.md#l4) | 25600 |
| [Устройства](hardware.md) | Процессор, память и контроллеры хранят физическое состояние и выполняют операции | [`hardware.2`](hardware.md#l2) · [`hardware.5`](hardware.md#l5) | 27648 |
| [Площадка](infrastructure.md) | Инвентарь описывает ёмкость и границы физического отказа | [`infrastructure.0`](infrastructure.md#l0) · [`infrastructure.1`](infrastructure.md#l1) · [`infrastructure.2`](infrastructure.md#l2) | 29696 |
| [Оркестрация](orchestration.md) | Контроллер и агент владеют желаемым состоянием, назначениями и отчётами | [`orchestration.0`](orchestration.md#l0) · [`orchestration.1`](orchestration.md#l1) · [`orchestration.2`](orchestration.md#l2) | 31744 |
| [Бюджеты](capacity.md) | Продукт и служба учёта владеют квотами и резервами | [`capacity.0`](capacity.md#l0) · [`capacity.1`](capacity.md#l1) | 33792 |
| [Поставка](build.md) | CI и реестр хранят происхождение, версию и состояние выпуска артефакта | [`build.0`](build.md#l0) · [`build.1`](build.md#l1) · [`build.2`](build.md#l2) · [`build.3`](build.md#l3) | 35840 |

## Где закончить объяснение

Оставь на текущем уровне факты, достаточные для решения задачи. Глубже иди, если без механизма меняется прогноз. Например, при выборе числа workers достаточно знать доступный CPU. Чтобы объяснить отказ в процессорном времени уже готовому потоку, перейди к [`execution.4/1`](execution.md#l4).

Если области нет, не создавай промежуточный уровень. Сверь верхний и нижний пределы домена, затем найди связанного владельца или зафиксируй пробел.

Страницы собраны командой `python3 -B wiki.py` из файлов справочника в guide/ и географии plan.json. Изменения вноси в источники.
