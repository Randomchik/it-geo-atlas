"""Cloud and placement frame composition for canon-11."""


def edit(m):
    def move(i, positions):
        for uid, box in positions.items():
            m.move(uid, *box)

    def roles(assignments):
        for uid, role in assignments.items():
            if m.nodes[uid].get('atlasRole') is None:
                m.role(uid, role)

    def add(i, uid, x, y, w, h, text, role='step'):
        m.add(i, uid, x, y, w, h, text, role)

    def edge(src, dst, text, kind='control'):
        m.edge(src, dst, text, kind)

    # 0 · Access gate: subject, policy and decision are separate participants.
    move(0, {
        'acl': (465, 295, 270, 115),
        'cloud-service-perms': (925, 295, 345, 115),
    })
    roles({'acl': 'security', 'cloud-service-perms': 'security'})
    add(0, 'geo11-cloud-access-title', 95, 120, 1640, 55,
        'Допуск к управлению: субъект → правило → решение', 'caption')
    add(0, 'geo11-cloud-access-subject', 110, 295, 260, 115,
        'Субъект и действие\nкто запускает и что запрашивает', 'step')
    add(0, 'geo11-cloud-access-decision', 1370, 295, 340, 115,
        'Решение ACL\nразрешить или отклонить запрос', 'result')
    edge('geo11-cloud-access-subject', 'acl', 'проверка')
    edge('acl', 'cloud-service-perms', 'сверить права')
    edge('cloud-service-perms', 'geo11-cloud-access-decision', 'allow / deny')

    # 1 · Product quota, allocations and host reservation remain distinct.
    move(1, {
        'product': (155, 180, 250, 100),
        'quota-setup': (535, 160, 380, 135),
        'nova-operations-quota-meter': (1010, 160, 590, 125),
        'allocation-entity': (220, 535, 245, 95),
        'reservation-entity': (690, 525, 300, 110),
        'nova-operations-quota': (1190, 520, 500, 55),
        'capacity-cpu-context': (1160, 675, 440, 60),
    })
    add(1, 'geo11-cloud-quota-outcome', 1010, 340, 590, 100,
        'Остаток 5 vCPU < запрос 6 vCPU\nQuota check отклоняет запрос', 'loss')
    edge('quota-setup', 'geo11-cloud-quota-outcome', '6 > 5')

    # 2 · Separate observed card fields from unknown reservation/allocation effects.
    move(2, {
        'nova-operations-branch-title': (90, 95, 1660, 55),
        'nova-operations-branch-context': (95, 165, 1640, 55),
        'nova-operations-fields': (95, 245, 740, 45),
        'nova-operations-fields-context': (95, 315, 740, 95),
        'nova-operations-service-measures': (875, 250, 830, 260),
        'nova-operations-reservation-label': (95, 690, 740, 140),
        'nova-operations-other-actions': (875, 565, 830, 300),
    })
    roles({'nova-operations-fields': 'caption',
           'nova-operations-fields-context': 'caption',
           'nova-operations-reservation-label': 'loss'})
    add(2, 'geo11-cloud-demand', 105, 430, 260, 100,
        'Demand · 1 CPU\nзапрошено для сервиса', 'step')
    add(2, 'geo11-cloud-allocation', 430, 430, 290, 100,
        'Allocated · 1 CPU\nучтено по запросу', 'step')
    add(2, 'geo11-cloud-utilized-stop', 105, 560, 615, 110,
        'После STOP: Utilized = 0; показанный Allocation не изменился', 'result')
    edge('geo11-cloud-demand', 'geo11-cloud-allocation', 'выдача', 'control')
    edge('geo11-cloud-allocation', 'geo11-cloud-utilized-stop', 'STOP · расход стал 0', 'cause')
    add(2, 'geo11-cloud-stop-evidence', 95, 850, 740, 60,
        'Utilized показывает расход. Сам по себе он не подтверждает, что Allocation снят.', 'caption')

    # 5 · Request identity, manifest and independent workload policies.
    move(5, {
        'admin': (95, 140, 1640, 50),
        'admin-api': (95, 285, 190, 90),
        'service': (355, 285, 205, 90),
        'queue': (625, 285, 205, 90),
        'workload-class': (895, 285, 220, 90),
        'name-service': (195, 440, 220, 60),
        'name-dot-1': (435, 452, 35, 40),
        'name-queue': (485, 440, 210, 60),
        'name-dot-2': (715, 452, 35, 40),
        'name-class': (765, 440, 210, 60),
        'manifest': (125, 645, 260, 90),
        'class-priority': (565, 630, 190, 70),
        'class-sharing': (800, 630, 190, 70),
        'workload-axes': (1080, 540, 570, 270),
    })
    roles({'admin-api': 'interface'})
    add(5, 'geo11-cloud-request-result', 1150, 290, 500, 105,
        'Имя и manifest задают желаемые параметры запуска', 'result')
    edge('workload-class', 'geo11-cloud-request-result', 'политика отдельно от среды')

    # 6 · Failure scope: colocated hosts can still share a site-level dependency.
    move(6, {
        'failure-site': (180, 300, 550, 125),
        'failure-spread': (1090, 300, 570, 135),
    })
    roles({'failure-site': 'loss', 'failure-spread': 'result'})
    add(6, 'geo11-cloud-site-cause', 180, 545, 550, 105,
        'Одна площадка может объединять стойки общей зависимостью', 'step')
    add(6, 'geo11-cloud-site-outcome', 1090, 545, 570, 105,
        'Отказ этой зависимости затрагивает все копии внутри её границы', 'loss')
    edge('geo11-cloud-site-cause', 'failure-site', 'общая граница')
    edge('failure-site', 'geo11-cloud-site-outcome', 'отказ площадки', 'cause')
    edge('failure-spread', 'geo11-cloud-site-outcome', 'проверить стойки', 'related')

    # 8 · Logical ownership, service intent and physical execution.
    move(8, {
        'cloud-service-branch-title': (90, 90, 1660, 55),
        'cloud-service-branch-context': (95, 160, 1640, 45),
        'cloud-service-org': (95, 230, 760, 40),
        'cloud-service-org-context': (920, 230, 800, 45),
        'cloud-service-product': (110, 330, 235, 100),
        'cloud-service-queue': (440, 330, 235, 100),
        'cloud-service-service': (770, 330, 255, 100),
        'cloud-service-replica': (1120, 330, 255, 100),
        'cloud-service-host': (1450, 330, 270, 100),
        'cloud-service-membership': (170, 475, 1060, 70),
        'cloud-service-manifest-heading': (95, 600, 790, 40),
        'cloud-service-manifest-heading-context': (920, 600, 800, 40),
        'cloud-service-manifest-example': (125, 665, 530, 245),
        'cloud-service-kube-comparison': (760, 665, 950, 245),
    })
    add(8, 'geo11-cloud-logical-physical', 1260, 475, 450, 70,
        'Queue задаёт принадлежность и бюджет; Minion — место исполнения', 'caption')

    # 9 · STOP evidence timeline; keep the host reservation uncertainty explicit.
    move(9, {
        'stop-story': (90, 95, 1660, 45),
        'instance': (185, 250, 260, 105),
        'usage-entity': (1390, 250, 260, 105),
        'stop-before': (260, 390, 300, 105),
        'stop-after': (1320, 390, 330, 105),
        'nova-operations-run-before': (260, 525, 300, 85),
        'nova-operations-run-after': (1320, 525, 330, 85),
        'nova-source': (95, 665, 700, 175),
        'lifecycle': (870, 665, 820, 70),
        'nova-operations-lifecycle': (870, 755, 820, 155),
        'stop-check': (95, 855, 700, 70),
    })
    roles({'stop-after': 'result', 'stop-check': 'loss'})

    # 10 · Quota/admission and host reservation are sequential gates.
    move(10, {
        'admission': (485, 280, 260, 110),
        'admission-denied': (1020, 510, 180, 95),
        'sch-admit': (800, 285, 250, 105),
        'sch-reserve': (1300, 285, 260, 105),
        'deny-check': (1020, 660, 610, 115),
    })
    roles({'admission-denied': 'loss'})
    add(10, 'geo11-cloud-admit-request', 95, 285, 280, 105,
        'Запрос сервиса\n6 vCPU', 'command')
    add(10, 'geo11-cloud-admit-remaining', 430, 500, 350, 105,
        'Quota: осталось 5 vCPU\nзапрос превышает лимит', 'loss')
    add(10, 'geo11-cloud-admit-success', 1300, 465, 360, 105,
        'Если допуск пройден\nпроверить резерв на host', 'result')
    edge('geo11-cloud-admit-request', 'admission', 'проверить 6 > 5')
    edge('admission', 'geo11-cloud-admit-remaining', 'остатка недостаточно', 'cause')
    edge('geo11-cloud-admit-remaining', 'admission-denied', 'отказ', 'cause')
    edge('sch-admit', 'sch-reserve', 'после quota и прав')
    edge('sch-reserve', 'geo11-cloud-admit-success', 'host fit')

    # 11 · Queue membership and budgets; keep service classes inside their Queue.
    move(11, {
        'queue-placement-branch-title': (90, 90, 1660, 55),
        'queue-placement-branch-context': (95, 155, 1640, 50),
        'queue-placement-logical': (95, 225, 790, 40),
        'queue-placement-logical-context': (925, 225, 790, 50),
        'queue-placement-queue-test': (105, 305, 730, 205),
        'queue-placement-queue-test-heading': (125, 320, 680, 40),
        'queue-placement-service-a': (150, 390, 270, 90),
        'queue-placement-service-b': (480, 390, 315, 90),
        'queue-placement-queue-prod': (1000, 305, 730, 205),
        'queue-placement-queue-prod-heading': (1020, 320, 680, 40),
        'queue-placement-service-p': (1050, 390, 360, 90),
        'queue-placement-team-budget': (95, 560, 760, 40),
        'queue-placement-queue-budget': (920, 545, 795, 165),
        'queue-placement-queue-acl': (410, 745, 1000, 165),
    })
    roles({'queue-placement-queue-test': 'step', 'queue-placement-queue-prod': 'step'})
    add(11, 'geo11-cloud-queue-distinction', 95, 625, 760, 85,
        'Одна Queue объединяет policy и бюджет, не один физический host.', 'caption')

    # 14 · Desired/observed loop with the missing replica made explicit.
    move(14, {
        'api': (95, 260, 190, 90),
        'controller': (685, 260, 235, 95),
        'observed': (380, 445, 245, 90),
        'desired': (95, 445, 245, 90),
        'master': (1120, 260, 275, 95),
        'reconcile-ops': (1435, 245, 310, 130),
        'cluster-control-reconciliation': (95, 145, 1600, 45),
        'cluster-control-reconciliation-context': (95, 195, 1600, 45),
        'cluster-control-desired': (95, 600, 300, 105),
        'cluster-control-controller': (690, 600, 300, 105),
        'cluster-control-observed': (1280, 600, 350, 105),
        'cluster-control-demo-reconcile': (95, 770, 260, 55),
        'cluster-control-stale-info': (390, 760, 1320, 75),
        'cluster-control-state-v-coordination': (430, 850, 850, 80),
    })
    roles({'api': 'interface', 'observed': 'result'})
    add(14, 'geo11-cloud-reconcile-delta', 390, 290, 245, 90,
        'Δ = 3 − 2 = +1\nнужна ещё одна копия', 'result')
    edge('controller', 'geo11-cloud-reconcile-delta', 'сверить')
    edge('geo11-cloud-reconcile-delta', 'master', 'обновить placement')

    # 15 · Logical Queue membership versus placement on independent Minions.
    move(15, {
        'queue-placement-physical': (95, 115, 400, 45),
        'queue-placement-physical-context': (520, 115, 1200, 55),
        'queue-placement-minion-a': (120, 315, 690, 325),
        'queue-placement-minion-a-heading': (145, 335, 640, 45),
        'queue-placement-instance-a': (170, 430, 250, 95),
        'queue-placement-instance-b': (455, 430, 300, 95),
        'queue-placement-instance-p': (170, 540, 330, 75),
        'queue-placement-minion-b': (1020, 315, 690, 325),
        'queue-placement-minion-b-heading': (1045, 335, 640, 45),
        'queue-placement-instance-b2': (1080, 440, 380, 100),
    })
    add(15, 'geo11-cloud-queue-placement-note', 450, 735, 940, 90,
        'A: testing и production вместе. B: вторая testing-копия. Queue не задаёт один host.', 'caption')

    # 18 · Round-robin routing is visible as a request sequence and two hosts.
    move(18, {
        'pool-order': (95, 140, 720, 95),
        'proxy-pool': (730, 420, 390, 130),
        'vm-a': (1280, 270, 390, 120),
        'vm-b': (1280, 585, 390, 120),
    })
    roles({'pool-order': 'step', 'proxy-pool': 'balancer'})
    add(18, 'geo11-cloud-request-path', 95, 420, 480, 130,
        'Клиентские запросы\nбез привязки к реплике', 'step')
    add(18, 'geo11-cloud-request-outcome', 670, 755, 1000, 100,
        '№1 → A · №2 → B · №3 → A · №4 → B', 'result')
    edge('geo11-cloud-request-path', 'proxy-pool', 'GET', 'data')
    edge('vm-a', 'geo11-cloud-request-outcome', '№1, 3', 'related')
    edge('vm-b', 'geo11-cloud-request-outcome', '№2, 4', 'related')

    # 19 · Keep the 8-CPU packing model distinct from per-host Filter evidence.
    move(19, {
        'scheduler': (90, 155, 220, 95),
        'filter': (390, 155, 220, 95),
        'score': (690, 155, 220, 95),
        'placement-compare': (1000, 110, 730, 220),
        'cluster-control-branch-title': (90, 400, 1660, 55),
        'cluster-control-branch-context': (95, 465, 1640, 45),
        'cluster-control-filtering': (95, 540, 780, 40),
        'cluster-control-filtering-context': (920, 540, 800, 55),
        'cluster-control-candidates': (95, 670, 800, 250),
        'cluster-control-rank-answer': (965, 700, 745, 190),
        'cluster-control-scheduler': (90, 280, 250, 80),
    })
    roles({'cluster-control-rank-answer': 'caption'})
    add(19, 'geo11-cloud-packing-model', 1000, 340, 730, 45,
        'Packing / Spreading: сравнение трёх host по 8 CPU', 'caption')
    add(19, 'geo11-cloud-filter-model', 95, 590, 800, 35,
        'Отдельно: Filter проверяет минимум 4 CPU на копию', 'caption')
    add(19, 'geo11-cloud-filter-b', 965, 625, 745, 40,
        'Minion B: 2 CPU < 4 CPU → Filter исключает B до Score', 'loss')
    edge('geo11-cloud-filter-b', 'cluster-control-candidates', 'пример проверки', 'related')

    # 20 · Failure domains: physical rack layout determines correlated loss.
    move(20, {
        'hardware-placement-branch-title': (95, 95, 1640, 55),
        'hardware-placement-branch-context': (95, 165, 1640, 50),
        'hardware-placement-racks': (95, 260, 1000, 45),
        'hardware-placement-racks-context': (95, 325, 820, 75),
        'hardware-placement-rack-0': (980, 360, 240, 150),
        'hardware-placement-rack-0-heading': (1000, 375, 200, 40),
        'hardware-placement-server-0': (1000, 430, 200, 65),
        'hardware-placement-rack-1': (1250, 360, 240, 150),
        'hardware-placement-rack-1-heading': (1270, 375, 200, 40),
        'hardware-placement-server-1': (1270, 430, 200, 65),
        'hardware-placement-rack-2': (1520, 360, 240, 150),
        'hardware-placement-rack-2-heading': (1540, 375, 200, 40),
        'hardware-placement-server-2': (1540, 430, 200, 65),
        'hardware-placement-rack-impact': (160, 650, 790, 105),
        'hardware-placement-demo-rack': (1100, 680, 300, 60),
    })
    roles({'hardware-placement-rack-impact': 'result'})
    add(20, 'geo11-cloud-rack-colocation', 95, 430, 790, 110,
        'В исходном размещении все 3 копии — в Rack A.', 'step')
    add(20, 'geo11-cloud-rack-spread', 160, 790, 790, 105,
        'При распределении по A, B и C отказ A оставляет 2 из 3 копий.', 'result')
    edge('geo11-cloud-rack-colocation', 'hardware-placement-server-0', '3 копии')
    edge('hardware-placement-server-0', 'hardware-placement-rack-impact', 'сбой Rack A', 'cause')
    edge('hardware-placement-rack-impact', 'geo11-cloud-rack-spread', 'разнести по доменам', 'related')

    # 21 · Fragmentation: sum of free CPUs is not a fit on one host.
    move(21, {
        'fragmentation': (95, 100, 350, 50),
        'fragment-fit': (500, 100, 290, 100),
        'frag-heading-0': (95, 255, 700, 145),
        'frag-reject': (820, 285, 155, 90),
        'frag-heading-1': (95, 460, 700, 150),
        'frag-success': (820, 490, 155, 90),
        'frag-move': (1040, 500, 500, 55),
        'hardware-placement-fragmentation': (95, 660, 690, 45),
        'hardware-placement-fragmentation-context': (870, 660, 820, 55),
        'hardware-placement-frag-bars': (95, 730, 790, 175),
        'hardware-placement-frag-options': (960, 745, 745, 145),
    })
    roles({'fragmentation': 'command', 'fragment-fit': 'security',
           'frag-reject': 'loss', 'frag-success': 'result',
           'hardware-placement-frag-bars': 'step'})
    add(21, 'geo11-cloud-frag-before', 995, 245, 700, 55,
        'До переноса: на одном host нет 6 свободных CPU', 'caption')
    add(21, 'geo11-cloud-frag-after', 995, 430, 700, 55,
        'После переноса 2 CPU: на A достаточно места для запроса 6', 'caption')
    edge('frag-heading-0', 'frag-reject', '4 + 4 = 8 суммарно, но не на одном host')
    edge('frag-heading-1', 'frag-success', '6 CPU на A подходят', 'cause')
