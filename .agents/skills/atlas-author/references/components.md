# Компоненты единой карты

Скрипт строит XML-фрагменты в памяти и печатает их в stdout. Он не загружает и не меняет файл карты. Запускай из корня Engineering Atlas, где лежит atlas-visual-key-v2.drawio. Для варианта из плагина подставь путь к его scripts/component.py.

```sh
python3 .agents/skills/atlas-author/scripts/component.py --help
python3 .agents/skills/atlas-author/scripts/component.py fragment api jobs-api layer-3 600 200 'Jobs · API' 'читает задание'
python3 .agents/skills/atlas-author/scripts/component.py fragment api jobs-api layer-3 600 200 'Jobs · API' 'читает задание' --tooltip 'GET /jobs' --note-title 'Ошибки' --note '<p>При timeout клиент повторяет запрос.</p>' --sidebar-title 'Контракт' --sidebar '<p>GET /jobs/{id}</p>'
python3 .agents/skills/atlas-author/scripts/component.py relation request layer-3 client jobs-api-port 'GET /jobs'
python3 .agents/skills/atlas-author/scripts/component.py relation schedule layer-3 control-plane worker 'запустить копию' --kind control
python3 .agents/skills/atlas-author/scripts/component.py relation rejection layer-3 quota admission 'лимит исчерпан' --kind cause
python3 .agents/skills/atlas-author/scripts/component.py relation outcomes layer-3 admission allowed 'квота доступна' --kind branch
python3 .agents/skills/atlas-author/scripts/component.py relation detail layer-3 service cache 'см. разбор кэша на этом LOD' --kind related
python3 .agents/skills/atlas-author/scripts/component.py topic learn-timeout layer-3 620 360 jobs-api 'Что произойдёт при timeout?' mentioned 'чат:реплика-42'
python3 .agents/skills/atlas-author/scripts/component.py comparison placement layer-1 600 400 'Размещение' 'Упаковка' '8 / 4 / 0' 'Баланс' '4 / 4 / 4'
python3 .agents/skills/atlas-author/scripts/component.py explanation placement-why layer-1 600 530 'Почему' 'Свободный ресурс есть в обоих вариантах, но его фрагментация различается.'
```

Для Python также доступны `fragment(role, uid, parent, x, y, title, detail, *, note=None, note_title=None, sidebar=None, sidebar_title=None, tooltip=None)`, `add_details(xml_fragment, ...)`, `relation(...)`, `topic(...)`, `comparison(...)` и `explanation(...)`. Дополнительные свойства прикрепляются независимо к корню. `note` и `sidebar` принимают HTML; `tooltip` — обычный текст. `add_details` декорирует готовый фрагмент, не меняя детей. `fragment` сохраняет исторические ID детей композитных фигур. Корневой объект получает `atlasRole`, равный ключу `TEMPLATES`; дети получают свои обычные ID, но без `atlasRole`. Имена `TEMPLATES` соответствуют только формам из легенды V2. Демонстрационные tooltip и пояснения из легенды не копируются.

`relation` принимает `kind=data`, `control`, `cause`, `branch` или `related` (по умолчанию `data`). Все связи направлены и подписаны. `data` — сплошная синяя стрелка потока; `control` — фиолетовый штриховой след управления; `cause` — красный след с открытым круглым маркером причины у источника; `branch` — бирюзовый мелкий пунктир к исходу ветвления знаний; `related` — серый штрих-точка с открытым наконечником к связанному разбору на этом LOD. Допустимое множество сохраняется и в `relationKind` на внешнем `object` и `mxCell` ребра; `relationType` оставлен для совместимости. Старые вызовы без `kind` продолжают создавать `data`.

Стрелка связи не означает владение: владельца подпиши у сущности или покажи отдельной ролью. Кнопка перехода дополняет связь между участниками, не заменяет её; направления уровней отмечай `↑ L2` и `↓ L3`. Не изображай владение стрелкой и не используй тип `related` для навигации кнопки. `topic` требует якорь, вопрос, происхождение (`mentioned`/`suggested`) и ссылку на источник; статус по умолчанию `open`. Локальная пара сравнения и отдельное пояснение маркируются `kind=comparison` и `kind=explanation`, а не как роли легенды. Они являются самостоятельными объектами, не заменяют фигуры двух вариантов, когда у тех есть собственные связи.

Координаты задаются относительно указанного родителя. Выбирай уникальные ID, реального родителя и фактический LOD. API автоматически содержит вход `{uid}-port`; подключай поток к нему. У контейнера и хоста заголовок остаётся дочерней частью, а сущности и связи создаются отдельными фрагментами. Подписи экранируются как обычный текст.

Проверить примеры на реальной карте без сохранения изменений:

```sh
python3 -m unittest atlas_tools.test_components
```

Проверка выявляет ошибки генерации и пересечение тестовых ID с текущей картой, но не проверяет расположение, визуальную читаемость и смысл утверждений. Перед применением проверь готовый черновик в Lightbox.
