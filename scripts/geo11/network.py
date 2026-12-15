"""Local explanations of network decisions, handoff and packet processing."""


def edit(m):
    p='network-fabric-network-vocabulary'
    m.move(p,95,130,1650,780)
    m.move(p+'-title',130,150,1580,48)
    m.label(p+'-title','Как клиент находит реплику и что нужно для доставки пакета?')
    for name,x,y,title,detail,role in [
        ('dns',180,252,'DNS','orders.example → IP сервиса','step'),
        ('discovery',735,252,'Service discovery','доступные адреса A и B','step'),
        ('mesh',1290,252,'Прокси mesh','выбирает реплику B','balancer'),
        ('vlan',180,482,'VLAN · L2','граница рассылки кадров','environment'),
        ('vxlan',180,727,'VTEP · VXLAN','передаёт кадр L2 поверх IP','switch'),
        ('bgp',735,482,'Маршрутизатор · BGP','объявляет префикс сети B','switch'),
        ('vrf',1290,482,'VRF · таблица маршрутов','путь к сети B через шлюз','step'),
        ('acl',735,727,'ACL · доступ','к B на 443 разрешено','security'),
        ('sdn',1010,610,'Контроллер SDN','программирует узлы сети','process'),
        ('qos',1290,727,'QoS · класс','очередь и приоритет пакета','security')]:
        uid=p+'-'+name
        m.move(uid,x,y,370,94)
        m.role(uid,role)
        m.label(uid,f'<b>{title}</b><br>{detail}')
    m.add(3,'fabric-scope',165,367,1510,60,
          'Пример с mesh. DNS может вернуть один адрес сервиса. Список живых реплик обновляется отдельно.','caption')
    m.add(3,'fabric-path',145,842,1550,48,
          'Даже при верном IP нужны маршрут и разрешение ACL. VXLAN нужен лишь при переносе L2 через IP-сеть.','caption')
    m.edge(p+'-mesh',p+'-vrf','пакет к B','data')
    m.edge(p+'-vxlan',p+'-acl','допуск трафика','related')
    m.nodes['go-network-0-1'].set('atlasLandmark',p)
    for uid in ('fabric-scope','fabric-path'):
        x,y,w,h=m.box(uid)
        px,py,_,_=m.box(p)
        m.c(uid).set('parent',p)
        m.c(uid).find('mxGeometry').attrib.update(x=str(x-px),y=str(y-py))

    p='network-relocation-'
    for uid,obj in m.nodes.items():
        if 'Пакет в пути · два исхода' in obj.get('label',''):
            m.label(uid,obj.get('label').replace('Пакет в пути · два исхода','Пакет на старом хосте'))
    m.add(12,'move-question',80,100,1680,76,
          '<b>IP уже у B, но часть маршрутов ещё ведёт к A. Что получит отправитель?</b>','caption')
    for row,(suffix,root,items) in enumerate([
        ('a','stale-packet',[
            ('Нет маршрута к B','Пакет потерян<br>возможен ICMP'),
            ('Пакет принят локально','Порт закрыт<br>TCP может вернуть RST'),
            ('Фильтр молча отбросил','Клиент ждёт<br>повтор или таймаут'),
            ('A пересылает пакет','Доставка на B<br>проверим сокет')]),
        ('b','preservation',[
            ('Адрес сервиса','IP тот же<br>DNS можно сохранить'),
            ('Путь к IP','В FIB новый хоп<br>к хосту B'),
            ('TCP и TLS','Состояние осталось на A<br>старый поток оборвётся'),
            ('Сеанс приложения','Можно восстановить<br>из общего хранилища')])]):
        y=191+row*376
        m.move(p+root,705,y,430,74)
        m.label(p+root,['<b>Пакет достиг старого хоста A</b>','<b>Что сохранилось после переезда?</b>'][row])
        for j,(title,detail) in enumerate(items):
            uid=f'geo-move-{suffix}{j}'
            x=83+j*440
            m.move(uid,x,y+135,350,67)
            m.move(uid+'-out',x,y+261,350,86)
            m.label(uid,'<b>'+title+'</b>')
            m.label(uid+'-out',detail)
            m.role(uid+'-out','loss' if (not row and j<3 or row and j==2) else 'result')
    m.edge('geo-move-a3-out','geo-owner-1','Кто выбрал хоп к A?','related')
    m.edge('geo-owner-1-job',p+'preservation','Что меняется после сходимости?','related')
    m.label(p+'state-owners','Почему для переезда A → B достаточно изменить маршрут?')
    m.label(p+'state-owners-context','IP сохранили. Вторая строка показывает смену пути. Остальные строки — другие решения.')
    m.label(p+'identity-v-routing','<b>Что изменилось?</b><br>Кто обновит состояние?')
    m.move(p+'identity-v-routing',59,481,256,130)
    for j,(trigger,owner,effect,role) in enumerate([
        ('Новое имя','DNS','orders.example → IP','step'),
        ('Переезд A → B','Маршрутизатор · FIB','тот же IP → хоп к B','switch'),
        ('Нужна ещё копия','Scheduler','новая копия → хост C','process'),
        ('Копия A недоступна','LB + discovery','новый запрос → B','balancer')]):
        for k,(prefix,text,r) in enumerate([('geo-cause-',trigger,'step'),('geo-owner-',owner,role),('geo-owner-',effect,'result')]):
            uid=prefix+str(j)+('-job' if k==2 else '')
            m.label(uid,'<b>'+text+'</b>')
            m.move(uid,[485,935,1375][k],251+j*165,[265,280,350][k],90)
            m.role(uid,r)
    m.add(13,'move-state',190,852,1460,59,
          'Смена маршрута не переносит память ядра. У прежнего TCP-соединения на B нет состояния.','caption')

    p='network-fabric-'
    m.move(p+'branch-title',175,90,1490,51)
    m.move(p+'branch-context',170,150,1500,45)
    m.move(p+'fabric',100,208,730,45)
    m.move(p+'fabric-context',100,270,670,68)
    for i in (1,2):
        uid=p+'spine'+str(i)
        m.move(uid,250+(i-1)*360,383,200,74)
        m.role(uid,'switch')
    for i in (1,2,3):
        x=94+(i-1)*338
        m.move(p+'leaf'+str(i),x,596,220,73)
        m.role(p+'leaf'+str(i),'switch')
        m.move(p+'host'+str(i),x,753,220,74)
    m.move(p+'lanwan',1080,208,655,40)
    m.move(p+'lanwan-context',1040,266,722,59)
    m.move(p+'netns',1100,343,557,279)
    m.move(p+'underlay-overlay',1045,642,683,223)
    m.move(p+'domain-caveat',160,864,1520,49)
    p='network-relocation-'
    m.move('route',108,100,675,48)
    m.move(p+'branch-title',390,210,1290,60)
    m.move(p+'branch-context',390,300,1300,47)
    m.label(p+'branch-context','IP сохраняется. Сначала сеть меняет путь к IP, затем ядро B проверяет состояние TCP.')
    m.move(p+'bgp',105,398,720,44)
    m.move(p+'bgp-context',870,391,855,62)
    for j,name in enumerate(('old-host','bird','reflector','fib','new-host')):
        m.move(p+name,65+j*356,542,245,88)
    m.role(p+'bird','process')
    m.role(p+'reflector','switch')
    m.move('geo-network-2',65,237,308,94)
    m.label('geo-network-2','Куда идёт пакет?')
    m.move(p+'convergence',123,753,1060,128)
    m.move(p+'demo-move',1310,793,330,44)

    m.label('network-policy','Что решает судьбу входящего TCP-соединения?')
    m.move('network-policy',160,95,1500,54)
    m.move('net-policy',115,197,285,88)
    m.role('net-policy','security')
    m.move('policy-distribution',605,197,280,88)
    m.add(22,'host-filter',1060,197,300,88,'<b>Проверка ACL</b><br>TCP на порт 443','security')
    m.add(22,'host-drop',1520,197,215,88,'<b>DROP</b><br>SYN не дошёл до LISTEN','loss')
    m.add(22,'host-listen',1060,386,300,88,'<b>Сокет в ядре Linux</b><br>LISTEN на 443','step')
    m.add(22,'host-backlog',1520,386,230,88,'<b>Очередь accept</b><br>ждёт приложения','result')
    m.add(22,'host-sysctl',605,386,280,88,'<b>net.core.somaxconn</b><br>предел backlog','security')
    m.edge('policy-distribution','host-filter','правила')
    m.edge('host-filter','host-drop','запрет','cause')
    m.edge('host-filter','host-listen','разрешённый SYN','data')
    m.edge('host-sysctl','host-listen','ограничивает')
    m.edge('host-listen','host-backlog','после ACK','data')
    m.reference('network-packet-bridge-routing','Bridge, Router и veth','<b>Bridge или Router?</b><br>Кадр по MAC внутри L2 или IP-пакет между сетями')
    m.move('network-packet-bridge-routing',77,359,360,126)
    m.move('network-packet-kernel-not-hardware',1230,693,483,136)
    m.move('cloud-configuration-network-tuning',75,556,1055,44)
    m.move('cloud-configuration-network-tuning-context',75,610,1055,52)
    m.reference('cloud-configuration-sysctl-vars','Сетевые sysctl и область действия',
                '<b>TCP keepalive</b><br>На сокете включены пробы. После простоя истекает tcp_keepalive_time.')
    m.move('cloud-configuration-sysctl-vars',90,711,341,116)
    m.add(22,'tcp-probe',547,711,257,116,'<b>Проба без ответа</b><br>повтор через tcp_keepalive_intvl')
    m.add(22,'tcp-dead',896,711,281,116,'<b>Лимит проб исчерпан</b><br>соединение закрывается','loss')
    m.edge('cloud-configuration-sysctl-vars','tcp-probe','таймер')
    m.edge('tcp-probe','tcp-dead','снова нет ответа','cause')
    m.reference('cloud-configuration-runtime-settings','Параметры запуска вне сетевого стека',
                '<b>Другие настройки запуска</b><br>Vault и registry, JVM, память, логи и mesh задают отдельно от сетевых sysctl.')
    m.move('cloud-configuration-runtime-settings',1250,522,485,132)
    m.add(22,'tcp-extra',95,850,1100,53,'Число проб задаёт tcp_keepalive_probes. Все параметры и примеры доступны в свойствах блока TCP keepalive.','caption')
    m.edge('network-packet-bridge-routing','network-packet-veth','два конца veth','related')
    m.label('network-relocation-linked-title','На B пришёл пакет для того же IP. Есть ли нужный сокет?')
    m.edge('network-packet-policy','network-relocation-linked-reset','чем отличается сброс от DROP?','related')
    m.edge('old-v-new','network-relocation-linked-old-data','старый поток','branch')
    m.edge('old-v-new','network-relocation-linked-syn','новое соединение','branch')
    m.edge('network-relocation-linked-request','network-packet-socket','ответ через сокет приложения','related')
    m.move('ip-case',349,128,1354,740)
    m.move('old-v-new',45,422,245,144)
    m.label('old-v-new','<b>К хосту B</b><br>старый сегмент или новый SYN?')
    m.role('network-relocation-linked-new-socket','result')
    m.label('network-relocation-linked-context','Маршрут ведёт на B · TCP 443 слушает · состояние соединений A не перенесено')
    m.role('network-relocation-linked-listener','step')
    m.label('network-packet-branch-context','Пакет идёт из контейнера наружу. Если правило запретит передачу, кадр не выйдет через NIC.')
    m.edge('host-datapath','network-packet-policy','правила хоста')
    m.label('geo-peer','Физическая сеть')
    m.label('network-packet-eth0','<b>eth0 · veth</b><br>конец в контейнере')
    m.nodes['geo-peer'].set('kind','comparison')
    m.move('network-packet-branch-title',230,225,1370,48)

    p='network-packet-'
    m.move(p+'rule',190,95,1460,48)
    m.move(p+'rule-context',160,156,1520,48)
    for j,name in enumerate(('declaration','inherit','compile','hooks')):
        m.move(p+name,88+450*j,297,290,88)
    m.role(p+'declaration','security')
    m.role(p+'inherit','security')
    m.move(p+'hooks-table',841,504,298,104)
    m.move(p+'policy-overlay',1275,489,472,132)
    for j,uid in enumerate(('geo-netfilter','geo-bpf','geo-nft','geo-tc')):
        m.move(uid,345+825*(j%2),658+142*(j//2),350,80)
    m.label('geo-nft','<b>nftables</b><br>правила на хуках Netfilter')
    m.label('geo-tc','<b>XDP · tc · cgroup</b><br>точки запуска eBPF')
    m.label('geo-netfilter','Netfilter · хуки стека Linux')
    m.label('geo-bpf','eBPF · загруженная программа')
