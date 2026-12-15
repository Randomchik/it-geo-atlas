"""Build the scoped review matrix for the geographic migration of existing lessons."""
from collections import defaultdict
from xml.etree import ElementTree as ET
import json
from atlas_tools.__main__ import dump, index
from atlas_tools.topology import Architecture
from scripts.geo10.migrate import WORK
from scripts.geo10.overview import go

CASES=[
    ('Как запрос заказа 42 возвращается в браузер?', 'Браузер обращается к LB, а не к выбранной реплике.', 'Браузер → TLS на LB → API A или B → JSON через LB', 'У реплики уже есть заказ в локальной памяти.', 'При HIT эта реплика обойдётся без SELECT. Обратный путь по-прежнему проходит через LB.', ['orders-client','orders-lb','rep-a','rep-b']),
    ('Гарантирует ли балансировка, что второй запрос попадёт в тот же словарь?', 'У реплик разные процессы.', 'Пул LB → хост α или β → локальный словарь', 'Второй запрос попал в B после заполнения A.', 'Словарь A не гарантирует HIT в B.', ['proxy-pool','vm-a','vm-b']),
    ('Что меняется при запуске второго процесса API?', 'В границе хоста видны процесс и системные вызовы.', 'Процесс → виртуальная память → обращение к ядру', 'Добавили процесс на том же хосте.', 'Общий хост сам по себе не делает словари процессов общими.', ['host-container','proc-memory','proc-syscall']),
    ('Что получает приложение после разбора HTTP?', 'Байты запроса могут поступить частями.', 'HTTP parser → ASGI scope → приложение', 'Тело запроса ещё не получено полностью.', 'Метод и путь уже доступны в scope, тело читается через receive.', ['network-receive-parser','network-receive-asgi','asgi-body']),
    ('Что даёт приложению готовность сокета?', 'Байты хранятся в буфере ядра.', 'TCP/IP → буфер сокета → recv()', 'Пришла только часть HTTP-запроса.', 'Готовность позволяет попробовать чтение и не гарантирует полного запроса.', ['network-receive-tcpip','network-receive-buffer','network-receive-recv','network-receive-epoll','partial']),
    ('Куда устройство переносит данные при DMA?', 'Устройство обменивается данными с памятью.', 'Устройство → DMA → память', 'Изменили нагрузку CPU.', 'Передачу блока выполняет устройство. Подготовка и обработка завершения могут зависеть от CPU.', ['machine-execution-dma','machine-execution-cpu-memory','machine-execution-io-buffer'])
]


def matrix():
    before=(WORK/'before.drawio').read_bytes()
    after=(WORK/'draft.drawio').read_bytes()
    prev,cur=index(before),index(after)
    assert not prev.keys()-cur.keys()
    arch=Architecture(after)
    groups=defaultdict(list)
    for (page,uid),data in cur.items():
        if prev.get((page,uid))==data or uid.startswith('map-'): continue
        layer=arch.levels.get(uid)
        if layer is None:
            node=arch.cells.get(uid)
            parent=node.get('parent','') if node is not None else ''
            if parent.startswith('map-'): layer=int(parent[4:])
            elif uid.startswith('map-'): layer=int(uid[4:])
            else: layer=0
        groups[layer].append(uid)
    plan=dict(source='Единая карта compact-03 и одобренный прототип 09',
              through='Переход на концентрическую географию L0–L5, существующие механизмы и 14 упражнений',
              unavailable=[],inventory=[],mechanisms=[],scenarios=[])
    homes=json.loads((WORK/'geography.json').read_text())['compact']['homes']
    for n,(q,obs,path,variation,prediction,ids) in enumerate(CASES):
        fragment=f'L{n} · {path}'
        plan['inventory'].append(dict(fragment=fragment,outcome=prediction))
        extra={0:['orders-api-json-a','orders-api-json-b','orders-response-lb-client'],
               4:['network-receive-control-ready'],5:['machine-execution-dma-copy']}
        evidence=[dict(fragment=fragment,distinction=obs,ids=ids+extra.get(n,[]),decision='existing',reason='Сохраняем исходный механизм и его участников.'),
                  dict(fragment=fragment,distinction=f'Обзор L{n}, размещение всех кадров уровня и их входы',ids=sorted(groups[n]),
                       decision='changed',reason='Координаты, точки, контуры и прямые связи. Новые подписи навигации не меняют условия урока.')]
        plan['mechanisms'].append(dict(question=q,observation=obs,path=path,variation=variation,prediction=prediction,
                                     alternatives=[],next_questions=[],evidence=evidence))
        plan['scenarios'].append(dict(lod=n,via=[],entry=go(homes[n]),targets=ids))
    for a,b,targets in [('application.0/1','application.1/1',['vm-a','vm-b']),
                        ('application.1/1','application.0/1',['rep-a','rep-b']),
                        ('application.3/2','network.4/1',['network-receive-buffer','network-receive-recv']),
                        ('network.4/1','application.3/2',['network-receive-parser','network-receive-asgi']),
                        ('network.4/1','network.5/1',['network-receive-nic']),
                        ('network.5/1','network.4/1',['network-receive-buffer'])]:
        entry='link-'+go(a)[3:]+'--'+go(b)[3:]
        plan['scenarios'].append(dict(lod=int(a.split('.')[1][0]),via=[go(a)],entry=entry,targets=targets))
    (WORK/'lesson.json').write_bytes(dump(plan))
    (WORK/'scenarios.json').write_bytes(dump(plan['scenarios']))


if __name__=='__main__':
    matrix()
