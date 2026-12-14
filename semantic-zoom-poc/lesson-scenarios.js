// Local teaching models. Diagram actions select a known model by ID.
Draw.loadPlugin(function (ui) {
    'use strict';

    const graph = ui.editor.graph;
    const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
    const style = document.createElement('style');
    style.textContent = `
        .atlas-lesson-dialog { box-sizing: border-box; width: min(650px, 94vw); max-height: 88vh;
            padding: 24px; border: 1px solid #c9d6e3; border-radius: 12px;
            background: #fff; color: #17283b; font: 16px/1.45 system-ui, sans-serif; }
        .atlas-lesson-dialog::backdrop { background: #142d4766; }
        .atlas-lesson-dialog h2 { margin: 0 0 10px; font-size: 25px; }
        .atlas-lesson-dialog .lesson-controls { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
        .atlas-lesson-dialog label { display: flex; flex-direction: column; gap: 4px; min-width: 110px; }
        .atlas-lesson-dialog button { cursor: pointer; padding: 7px 12px; border-radius: 5px;
            background: #e9f1fe; color: #193f76; border: 1px solid #b3c9ec; font: inherit; }
        .atlas-lesson-dialog footer { margin-top: 18px; display: flex; justify-content: end; }
        .atlas-lesson-dialog .lesson-result { margin-top: 16px; }
        .atlas-lesson-dialog .lesson-flow { display: flex; gap: 6px; flex-wrap: wrap; align-items: center;
            padding: 0; margin: 12px 0; list-style: none; }
        .atlas-lesson-dialog .lesson-flow li { border: 1px solid #c9d6e3; border-radius: 6px;
            padding: 5px 9px; background: #f2f6fa; }
        .atlas-lesson-dialog .lesson-flow li[aria-current] { background: #e1f4ed;
            border-color: #9dcfc0; color: #146b59; font-weight: 700; }
        .atlas-lesson-dialog .lesson-bar { display: flex; overflow: hidden; height: 30px; border-radius: 4px;
            background: #245daa; color: white; }
        .atlas-lesson-dialog .lesson-bar div { text-align: center; line-height: 30px;
            transition: width 180ms ease; background: #614289; white-space: nowrap; }
        @media (prefers-reduced-motion: reduce) {
            .atlas-lesson-dialog .lesson-bar div { transition: none; }
        }
    `;
    document.head.append(style);

    const scenarios = new Map([
        ['reconcile', ['Reconciliation · вернуть нужное число копий', 'Модель предполагает достаточную квоту и здоровый Minion для замены.', model => {
            let desired = 3;
            let observed = 3;
            const decision = () => {
                const delta = desired - observed;
                model.show(`Нужно ${desired}, работает ${observed}. ${delta > 0 ? 'Запустить ещё ' + delta : delta < 0 ? 'Остановить лишние: ' + -delta : 'Состояния совпадают.'}`,
                    ['Desired', 'Controller', 'Scheduler', 'Agent', 'Observed'], delta === 0 ? 4 : 1);
            };
            model.range('Нужно копий', 1, 6, desired, value => { desired = value; decision(); });
            model.button('Сбой копии', () => { observed = Math.max(0, observed - 1); decision(); });
            model.button('Выполнить сверку', () => { observed = desired; decision(); });
            decision();
        }]],
        ['rack', ['Failure domain · отказ стойки', 'Три копии работают на разных серверах. Проверьте, что меняется, если серверы зависят от одной стойки.', model => {
            let spread = 0;
            let down = false;
            const result = () => {
                const placements = spread ? [1, 1, 1] : [3, 0, 0];
                model.show(`Доступно ${3 - (down ? placements[0] : 0)} из 3 копий.`,
                    placements.map((count, i) => `Rack ${'ABC'[i]} · ${count}${down && i === 0 ? ' · недоступна' : ''}`), down ? 0 : -1);
            };
            model.select('Размещение', ['Одна стойка', 'Разные стойки'], value => { spread = value; result(); });
            model.button('Отказать Rack A', () => { down = true; result(); });
            model.button('Восстановить Rack A', () => { down = false; result(); });
            result();
        }]],
        ['numa', ['NUMA · проверка ресурса с локальностью', 'Запрос: 6 CPU и 12 GiB. Node 0: 8 CPU и 8 GiB. Node 1: 4 CPU и 16 GiB.', model => {
            const show = strict => model.show(strict
                ? 'Ни один node не имеет одновременно 6 CPU и 12 GiB. Строгая политика не допускает размещение.'
                : 'На host достаточно CPU и памяти. Если политика разрешает удалённую RAM, часть доступа пойдёт через interconnect.',
            ['Node 0 · 8 CPU / 8 GiB', 'Interconnect', 'Node 1 · 4 CPU / 16 GiB'], strict ? -1 : 1);
            model.select('Политика памяти', ['Один NUMA node', 'Можно использовать удалённую RAM'], index => show(index === 0));
            show(true);
        }]],
        ['sharing', ['Как prod и batch делят 16 CPU', 'Учебная модель: batch готов занять остаток, prod ограничен восемью CPU по времени.', model => {
            const bar = document.createElement('div');
            bar.className = 'lesson-bar';
            bar.setAttribute('aria-hidden', 'true');
            const prod = document.createElement('div');
            const batch = document.createElement('span');
            batch.style.margin = 'auto';
            bar.append(prod, batch);
            model.result.after(bar);
            function show(value) {
                prod.style.width = `${value / 16 * 100}%`;
                prod.textContent = value > 1 ? String(value) : '';
                batch.textContent = `batch · ${16 - value}`;
                model.show(`prod получает ${value} CPU equivalents, batch — ${16 - value}.`);
            }
            model.range('Спрос prod, CPU equivalents', 0, 8, 2, show);
            show(2);
        }]],
        ['migration', ['Перенос IP · пакет и повтор TCP', 'Сценарий молчаливой потери. На новой машине приложение слушает порт, а ACL разрешает трафик.', model => {
            const phases = [
                ['Пакеты для IP идут на Host A. Приложение отвечает.', 1],
                ['Контейнер переехал на B, но FIB указывает на A. Пакет может потеряться.', 1],
                ['FIB обновлена. Новый SYN от клиента доходит до B. Старое TCP-соединение при обычном restart не восстановилось.', 2]
            ];
            const show = index => model.show(phases[index][0], ['Клиент · SYN', 'Host A', 'Host B'], phases[index][1]);
            model.select('Фаза', ['До переноса', 'Маршрут устарел', 'Маршруты сошлись'], show);
            show(0);
        }]],
        ['packet', ['От сокета до сетевого интерфейса', 'Упрощённый исходящий путь. Сетевая конфигурация и точки фильтрации зависят от реализации.', model => {
            model.steps(
                ['Socket', 'TCP/IP', 'eth0', 'veth-host', 'Host routing / ACL', 'NIC'],
                ['Python передаёт ядру данные через сокет.', 'Ядро формирует сегмент и выбирает маршрут внутри namespace.',
                    'Пакет выходит через интерфейс контейнера.', 'Второй конец виртуального кабеля находится на host.',
                    'Host проверяет маршрут и применяет настроенную политику.', 'Физическая NIC отправляет кадр в сеть.']);
        }]],
        ['topology', ['Socket, core и hardware thread', 'Меняйте параметры учебного сервера. Соседние SMT-потоки используют общие ресурсы ядра.', model => {
            const counts = [2, 8, 2];
            function show() {
                model.show(`${counts.join(' × ')} = ${counts.reduce((a, b) => a * b)} логических CPU.`,
                    ['Сокеты', 'Ядра на сокет', 'Потоки на ядро']);
            }
            ['Сокеты', 'Ядра на сокет', 'Потоки на ядро'].forEach((label, index) =>
                model.range(label, 1, index === 1 ? 16 : 2, counts[index], value => { counts[index] = value; show(); }));
            show();
        }]],
        ['mosfet', ['nMOS · gate и канал', 'Упрощённая модель. Напряжение действует электрическим полем на область канала.', model => {
            const show = high => model.show(high
                ? 'Напряжение gate достаточно. Между source и drain образуется проводимый канал.'
                : 'Gate без управляющего напряжения. Проводимый канал закрыт.',
            ['Source', high ? 'Канал открыт' : 'Канал закрыт', 'Drain'], high ? 1 : -1);
            model.select('Gate', ['Низкое напряжение', 'Достаточное напряжение'], value => show(value === 1));
            show(false);
        }]],
        ['adder', ['Half adder · два входных бита', 'XOR вычисляет младший бит, AND — перенос. Оба выхода меняются при изменении входов.', model => {
            let a = 0;
            let b = 0;
            const show = () => model.show(`${a} + ${b} = ${a & b}${a ^ b}₂. Перенос ${a & b}, сумма ${a ^ b}.`,
                [`A = ${a}`, `B = ${b}`, `XOR → ${a ^ b}`, `AND → ${a & b}`], 2);
            model.select('Вход A', ['0', '1'], value => { a = value; show(); });
            model.select('Вход B', ['0', '1'], value => { b = value; show(); });
            show();
        }]],
        ['counter', ['4-битный счётчик · один такт', 'Логика заранее вычисляет следующее число. На такте регистр сохраняет результат.', model => {
            let ticks = 0;
            function show() {
                const binary = (ticks % 16).toString(2).padStart(4, '0');
                model.show(`Тактов прошло: ${ticks}. Храним ${binary}₂ = ${ticks % 16}.`, [...binary], ticks ? 3 : -1);
            }
            model.button('Следующий такт', () => { ticks++; show(); });
            model.button('Сброс', () => { ticks = 0; show(); });
            show();
        }]],
        ['instruction', ['ADD R3, R1, R2', 'Пример простого datapath. R1 = 5, R2 = 3. Схема показывает роли, а не точные такты конкретного CPU.', model => {
            model.steps(['Fetch', 'Decode', 'Registers', 'ALU', 'Write back'],
                ['Получаем биты инструкции.', 'Декодер выбирает сложение и номера регистров.',
                    'Считываем 5 и 3.', 'Арифметическая схема выдаёт 8.', 'Регистр R3 сохраняет 8.']);
        }]]
    ]);

    function openScenario(scenario) {
        const [title, context, setup] = scenario;
        const dialog = document.createElement('dialog');
        dialog.className = 'atlas-lesson-dialog';
        const heading = document.createElement('h2');
        heading.id = 'atlas-lesson-title';
        heading.textContent = title;
        dialog.setAttribute('aria-labelledby', heading.id);
        const description = document.createElement('p');
        description.textContent = context;
        const controls = document.createElement('div');
        controls.className = 'lesson-controls';
        const result = document.createElement('div');
        result.className = 'lesson-result';
        result.setAttribute('role', 'status');
        const footer = document.createElement('footer');
        dialog.append(heading, description, controls, result, footer);

        function button(label, action, parent = controls) {
            const element = document.createElement('button');
            element.type = 'button';
            element.textContent = label;
            element.addEventListener('click', action);
            parent.append(element);
        }

        function show(text, path = [], current = -1) {
            const sentence = document.createElement('p');
            sentence.textContent = text;
            result.replaceChildren(sentence);
            if (!path.length) return;
            const flow = document.createElement('ol');
            flow.className = 'lesson-flow';
            path.forEach((name, index) => {
                const item = document.createElement('li');
                item.textContent = name;
                flow.append(item);
                if (index === current) {
                    item.setAttribute('aria-current', 'step');
                    if (!motion.matches) item.animate([{opacity: 0.45}, {opacity: 1}], {duration: 180});
                }
            });
            result.append(flow);
        }

        setup({
            show,
            result,
            button,
            range(label, min, max, value, update) {
                const wrapper = document.createElement('label');
                wrapper.textContent = label;
                const input = document.createElement('input');
                input.type = 'range';
                Object.assign(input, {min, max, value});
                input.addEventListener('input', () => update(input.valueAsNumber));
                wrapper.append(input);
                controls.append(wrapper);
            },
            select(label, labels, update) {
                const wrapper = document.createElement('label');
                wrapper.textContent = label;
                const select = document.createElement('select');
                labels.forEach(text => select.add(new Option(text)));
                select.addEventListener('change', () => update(select.selectedIndex));
                wrapper.append(select);
                controls.append(wrapper);
            },
            steps(path, descriptions) {
                let index = 0;
                const step = () => show(descriptions[index], path, index);
                button('Следующий шаг', () => { index = (index + 1) % path.length; step(); });
                button('С начала', () => { index = 0; step(); });
                step();
            }
        });
        button('Закрыть', () => dialog.close(), footer);
        dialog.addEventListener('close', () => dialog.remove(), {once: true});
        document.body.append(dialog);
        dialog.showModal();
    }

    const executeCustomActions = graph.executeCustomActions;
    graph.executeCustomActions = function (actions, done, cell) {
        const scenario = actions?.length === 1 && scenarios.get(actions[0]?.atlasScenario);
        if (!scenario) return executeCustomActions.apply(this, arguments);
        openScenario(scenario);
        if (typeof done === 'function') done();
    };
});
