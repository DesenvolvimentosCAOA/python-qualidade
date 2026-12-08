/* Auditoria: dicionário das telas. Uma frase por linha:  português|inglês|chinês
   {} é um trecho que muda (número, nome, data); {n} só casa com número. Base: dicionário do AUDIT_FINAL (peças, tipos de defeito, processos, status etc.),
   mais as frases das telas deste módulo. Frase sem linha aqui continua em português. */
window.AUD_DICIONARIO = `
Ambiente de teste · dados fictícios|Test environment · fictitious data|测试环境 · 虚构数据
Carregando…|Loading…|加载中…
Idioma|Language|语言
Sem conexão com o servidor local. Ele está rodando (iniciar.bat)?|No connection to the local server. Is it running (iniciar.bat)?|无法连接本地服务器。是否已运行（iniciar.bat）？
Erro do servidor ({})|Server error ({})|服务器错误（{}）
Mais de um registro encontrado.|More than one record found.|找到多条记录。
Registro não encontrado.|Record not found.|未找到记录。
Erro inesperado|Unexpected error|意外错误
Gap|Gap|间隙
Flush|Flush|面差
Folga entre peças, LH e RH, com paralelismo|Gap between parts, LH and RH, with parallelism|零件间隙，左右两侧，含平行度
Desnível entre peças, LH e RH|Step between parts, LH and RH|零件面差，左右两侧
Camada de pintura|Paint thickness|漆膜厚度
66 pontos de espessura, faixa por cor|66 thickness points, range per color|66个厚度测点，按颜色设定范围
Cor|Color|颜色
DL, DA e DB em 25°, 45° e 75° por par de peças|DL, DA and DB at 25°, 45° and 75° per part pair|每对零件在25°、45°和75°的DL、DA、DB
Alastramento|Orange peel (wave scan)|橘皮（流平性）
LW, SW, CF, DOI e OP por peça|LW, SW, CF, DOI and OP per part|每个零件的LW、SW、CF、DOI和OP
Torque|Torque|扭矩
Torque e ângulo por junta|Torque and angle per joint|每个连接点的扭矩和角度
Air leakage|Air leakage|整车气密性
Vazão de ar (volume flow) por modelo|Air flow (volume flow) per model|各车型空气流量
Fechamento de porta|Door closing|车门关闭
Velocidade de fechamento das 4 portas|Closing speed of the 4 doors|四个车门的关闭速度
Velocidade de fechamento|Closing speed|关闭速度
Início|Home|首页
Auditoria|Audit|审核
Plano de ação|Action plan|行动计划
Análises|Analytics|分析
Histórico|History|历史记录
Cadastros|Settings|基础数据
Veículos|Vehicles|车辆
Sair|Sign out|退出
Mostrar o menu|Show menu|显示菜单
Ocultar o menu|Hide menu|隐藏菜单
Ações|Actions|行动项
Mais|More|更多
em|in|
{} ação(ões) em aberto para você|{} open action(s) for you|您有{}项未完成的行动
{} pedido(s) de usuário|{} user request(s)|{}条用户申请
Voltar para {}|Back to {}|返回{}
Não foi possível carregar: {}|Could not load: {}|加载失败：{}
Cadastros e regras|Settings and rules|基础数据与规则
Histórico de alterações|Change history|变更记录
Este navegador não lê código pela câmera. Digite o código.|This browser cannot read codes with the camera. Type the code.|此浏览器无法用摄像头扫码，请手动输入。
Cancelar leitura|Cancel scan|取消扫描
Não foi possível abrir a câmera. Digite o código.|Could not open the camera. Type the code.|无法打开摄像头，请手动输入。
Sem dados no período.|No data in this period.|该期间无数据。
Quantidade|Quantity|数量
Sem dado|No data|无数据
sem foto|no photo|无照片
sem cor informada|color not informed|未填写颜色
sem VIN|no VIN|无VIN
sem prazo|no due date|无期限
JAN|JAN|1月
FEV|FEB|2月
MAR|MAR|3月
ABR|APR|4月
MAI|MAY|5月
JUN|JUN|6月
JUL|JUL|7月
AGO|AUG|8月
SET|SEP|9月
OUT|OCT|10月
NOV|NOV|11月
DEZ|DEC|12月
Para-choque dianteiro|Front bumper|前保险杠
Para-choque traseiro|Rear bumper|后保险杠
Capô|Hood|发动机罩
Para-brisa|Windshield|前挡风玻璃
Teto|Roof|车顶
Vigia|Rear window|后窗
Tampa traseira|Tailgate|后背门
Para-choque FR|Front bumper|前保险杠
Para-choque RR|Rear bumper|后保险杠
Tampa|Lid|盖
Carroceria planificada|Flattened body view|车身展开图
Bom dia|Good morning|早上好
Boa tarde|Good afternoon|下午好
Boa noite|Good evening|晚上好
Bom dia, {}|Good morning, {}|早上好，{}
Boa tarde, {}|Good afternoon, {}|下午好，{}
Boa noite, {}|Good evening, {}|晚上好，{}
{} da meta · faltam {}|{} of target · {} to go|完成目标的{} · 还差{}
Meta de {}|{} target|{}年目标
auditorias no ano|audits this year|本年审核数
{} no mês · {} veículo(s) com medição fora do limite|{} this month · {} vehicle(s) with out-of-limit measurements|本月{} · {}辆车测量超差
Lançar|Record|录入
Ver veículos|View vehicles|查看车辆
Auditorias abertas|Open audits|未关闭审核
Nota média de {}|Average rating {}|{}平均评分
Ações em aberto|Open actions|未完成行动
Ações concluídas|Completed actions|已完成行动
Auditorias no mês|Audits this month|本月审核
Acima do teto no ano|Above ceiling this year|本年超上限
Medição fora do limite (30 dias)|Out-of-limit measurements (30 days)|超差测量（30天）
Nenhuma auditoria aberta.|No open audit.|没有未关闭的审核。
{} pedido(s) de usuário aguardando|{} user request(s) waiting|{}条用户申请待处理
{}: medição fora do limite|{}: out-of-limit measurement|{}：测量超差
medição fora do limite|out-of-limit measurement|测量超差
conferir demérito|check demerit|请核对扣分
Nada pendente.|Nothing pending.|没有待办事项。
Auditorias|Audits|审核
Nenhuma ação aberta para o seu setor/estação.|No open action for your sector/station.|您的部门/工位没有未完成行动。
Ações do meu setor/estação ({})|My sector/station actions ({})|本部门/工位行动（{}）
{n} de {n}|{} of {}|{}/{}
Auditoria final dos veículos CAOA Changan e CAOA Chery|Final audit of CAOA Changan and CAOA Chery vehicles|CAOA长安与CAOA奇瑞整车最终审核
Indicadores|Indicators|指标
Precisa de atenção|Needs attention|需要关注
Auditorias por mês em {}|Audits per month in {}|{}年每月审核数
Score das últimas auditorias|Score of recent audits|最近审核扣分
Comece pelo veículo: todos os lançamentos ficam ligados a ele.|Start with the vehicle: every record is linked to it.|从车辆开始：所有记录都与车辆关联。
Procure o veículo para consultar os lançamentos dele.|Find the vehicle to view its records.|查找车辆以查看其记录。
ABERTA|OPEN|未关闭
FECHADA|CLOSED|已关闭
CONCLUÍDA|COMPLETED|已完成
EM ANDAMENTO|IN PROGRESS|进行中
ATRASADA|OVERDUE|已逾期
Editar defeito|Edit defect|编辑缺陷
Salvar alterações|Save changes|保存更改
Defeito atualizado.|Defect updated.|缺陷已更新。
(sem arquivo, mantém a atual)|(no file keeps the current one)|（不选文件则保留当前照片）
ATRASADO|OVERDUE|已逾期
EM ABERTO|OPEN|未关闭
CONCLUÍDO|COMPLETED|已完成
Status (automático)|Status (automatic)|状态（自动）
Digite ou leia o código|Type or scan the code|输入或扫描条码
Páginas|Pages|页码
BARCODE ou VIN|BARCODE or VIN|条码或VIN
Ler código|Scan code|扫码
Abrir|Open|打开
Veículos recentes|Recent vehicles|最近车辆
Detalhes|Details|详情
Ocultar|Hide|收起
Responsável: {} {} · grupo {}{}|Owner: {} {} · group {}{}|负责人：{} {} · 小组{}{}
Responsável: {}|Owner: {}|负责人：{}
grupo {}|group {}|小组 {}
Nenhum defeito lançado.|No defect recorded.|未记录缺陷。
Fechar detalhes|Close details|关闭详情
{} a {} de {}|{} to {} of {}|第{}-{}条，共{}条
Página anterior|Previous page|上一页
Próxima página|Next page|下一页
Imprimir|Print|打印
Nenhum veículo ainda.|No vehicle yet.|暂无车辆。
Veículo não encontrado.|Vehicle not found.|未找到车辆。
Veículo não encontrado. Complete para cadastrar.|Vehicle not found. Fill in to register it.|未找到车辆，请填写信息进行登记。
Modelo|Model|车型
Selecione|Select|请选择
Fase do projeto|Project phase|项目阶段
Abrir a auditoria já|Open the audit now|立即开始审核
Cadastrar veículo|Register vehicle|登记车辆
Veículo cadastrado.|Vehicle registered.|车辆已登记。
Já existe um veículo com esse BARCODE.|A vehicle with this BARCODE already exists.|该条码的车辆已存在。
Relatório|Report|报告
Medição fora do limite em:|Out-of-limit measurement in:|以下项目测量超差：
. O resultado técnico é referência: confira se o desvio foi pontuado na auditoria.|. The technical result is a reference: check whether the deviation was scored in the audit.|。技术测量结果仅供参考：请确认该偏差是否已在审核中扣分。
O resultado técnico é referência: confira se o desvio foi pontuado na auditoria.|The technical result is a reference: check whether the deviation was scored in the audit.|技术测量结果仅供参考：请确认该偏差是否已在审核中扣分。
ações abertas|open actions|未完成行动
Nenhuma auditoria aberta para este veículo. Fase do projeto: {}.|No open audit for this vehicle. Project phase: {}.|该车没有未关闭的审核。项目阶段：{}。
Ver no carro|View on car|在车模上查看
Lançar defeitos no carro|Record defects on car|在车模上录入缺陷
Fechar auditoria|Close audit|关闭审核
Reabrir|Reopen|重新打开
Nova auditoria|New audit|新建审核
{} lançamentos|{} records|{}条记录
Ver|View|查看
Ver ou relançar|View or redo|查看或重测
Ver ou lançar|View or record|查看或录入
ação|action|行动
Nenhum defeito.|No defects.|无缺陷。
Defeitos da última auditoria|Defects from the last audit|最近一次审核的缺陷
Auditoria de defeitos|Defect audit|缺陷审核
Lançamento no carro 3D: peça, ponto, classe e tipo|Recording on the 3D car: part, point, class and type|在3D车模上录入：零件、位置、类别和类型
Naked test|Naked test|裸车测试
Problemas encontrados e criticidade|Problems found and severity|发现的问题及严重程度
Auditoria aberta.|Audit opened.|审核已开始。
Fechar a auditoria? Depois de fechada, os defeitos ficam só para consulta.|Close the audit? Once closed, defects are read-only.|确定关闭审核？关闭后缺陷仅可查看。
Reabrir a auditoria? A alteração fica registrada no histórico.|Reopen the audit? The change is recorded in the history.|确定重新打开审核？此变更将记入历史。
Relatório de auditoria final · {}|Final audit report · {}|最终审核报告 · {}
Score total (demérito)|Total score (demerit)|总扣分
até|up to|上限
Nota do veículo|Vehicle rating|整车评分
Sem registro.|No record.|无记录。
Tudo dentro do limite.|All within limits.|全部在限值内。
Nenhuma medição lançada.|No measurement recorded.|未录入测量数据。
Resultado geral|Overall result|总体结果
Demérito por departamento|Demerit by department|各部门扣分
Defeitos e ações|Defects and actions|缺陷与行动
Peça|Part|零件
Classe|Class|类别
Defeito|Defect|缺陷
Depto|Dept.|部门
Pts|Pts|分
pts|pts|分
Ação|Action|行动
Medições técnicas: pontos fora do limite|Technical measurements: out-of-limit points|技术测量：超差测点
APARÊNCIA|APPEARANCE|外观
FUNCIONAL|FUNCTIONAL|功能
Aparência|Appearance|外观
Funcional|Functional|功能
O que se vê: avaria, risco, pintura, folga, sujeira.|What you can see: damage, scratch, paint, gap, dirt.|可见问题：损伤、划痕、漆面、间隙、脏污。
O que não funciona como deveria: ruído, falha, infiltração, fixação.|What does not work as it should: noise, fault, leak, fastening.|功能异常：异响、故障、渗水、固定。
Abrir portas|Open doors|打开车门
Abrir porta-malas|Open trunk|打开后备箱
Abrir capô|Open hood|打开机盖
Fechar portas|Close doors|关闭车门
Fechar porta-malas|Close trunk|关闭后备箱
Fechar capô|Close hood|关闭机盖
Auditoria não encontrada.|Audit not found.|未找到审核。
Toque no carro para lançar um defeito|Tap the car to record a defect|点击车模录入缺陷
Auditoria fechada: somente consulta|Audit closed: read-only|审核已关闭：仅可查看
Auditoria fechada: somente consulta.|Audit closed: read-only.|审核已关闭：仅可查看。
Somente consulta|Read-only|仅可查看
Geral|Overview|总览
Frente|Front|前部
Lado LH|LH side|左侧
Lado RH|RH side|右侧
Traseira|Rear|后部
Topo|Top|顶部
Montando o carro…|Building the car…|正在生成车模…
Defeitos desta auditoria|Defects in this audit|本次审核缺陷
Toque dentro da peça destacada, ou use "Trocar peça".|Tap inside the highlighted part, or use "Change part".|请点击高亮零件内部，或使用“更换零件”。
Não foi possível carregar o carro 3D neste aparelho. Use a lista de peças ao lado.|Could not load the 3D car on this device. Use the part list on the side.|本设备无法加载3D车模，请使用侧边零件列表。
Não foi possível carregar o carro 3D neste aparelho.|Could not load the 3D car on this device.|本设备无法加载3D车模。
Nenhum defeito lançado ainda.|No defect recorded yet.|尚未记录缺陷。
Ver foto|View photo|查看照片
Remover|Remove|删除
Novo defeito|New defect|新增缺陷
Fechar|Close|关闭
Departamento {} · {} · lançado em {}|Department {} · {} · recorded on {}|部门{} · {} · 录入于{}
Departamento {} · {}|Department {} · {}|部门{} · {}
Remover este defeito? Ele fica inativo e a remoção é registrada no histórico.|Remove this defect? It becomes inactive and the removal is recorded in the history.|确定删除该缺陷？缺陷将失效，删除操作记入历史。
Defeito removido.|Defect removed.|缺陷已删除。
Toque num pino do carro ou num defeito da lista para ver os detalhes.|Tap a pin on the car or a defect in the list to see details.|点击车模上的标记或列表中的缺陷查看详情。
1 Peça|1 Part|1 零件
Lista do exterior|Exterior list|外部零件列表
1. Onde está o defeito?|1. Where is the defect?|1. 缺陷在哪里？
Toque na peça no carro. Gire com o dedo e aproxime com dois dedos.|Tap the part on the car. Rotate with one finger and zoom with two.|点击车模上的零件。单指旋转，双指缩放。
Ou escolha a região|Or choose the area|或选择区域
Ponto marcado no carro. Toque de novo para ajustar.|Point marked on the car. Tap again to adjust.|已在车模上标记位置，再次点击可调整。
2. Toque no ponto exato do defeito na peça destacada.|2. Tap the exact defect spot on the highlighted part.|2. 在高亮零件上点击缺陷的准确位置。
Não dá para marcar um ponto exato|Cannot mark an exact point|无法标记准确位置
Trocar peça|Change part|更换零件
Tipo de defeito|Defect type|缺陷类型
3. Que tipo de problema?|3. What kind of problem?|3. 属于哪类问题？
A partir de {} pontos uma ação é aberta automaticamente. Foto obrigatória.|From {} points an action is opened automatically. Photo required.|达到{}分自动生成行动项，必须上传照片。
(obrigatória)|(required)|（必填）
(opcional)|(optional)|（选填）
Ex.: risco de 3 cm na borda inferior, próximo à maçaneta|E.g.: 3 cm scratch on the lower edge, near the handle|例如：门把手附近下沿有3厘米划痕
Descreva o que é|Describe what it is|请描述问题
Pontuação (demérito)|Score (demerit)|扣分值
Departamento responsável|Responsible department|责任部门
Foto {}|Photo {}|照片{}
Foto|Photo|照片
Observação (opcional)|Note (optional)|备注（选填）
Observação|Note|备注
Salvar defeito|Save defect|保存缺陷
Cancelar|Cancel|取消
Escolha a pontuação.|Choose the score.|请选择分值。
Escolha o departamento.|Choose the department.|请选择部门。
Defeito com {} pontos ou mais exige foto.|A defect with {} points or more requires a photo.|{}分及以上的缺陷必须上传照片。
Foto maior que 8 MB.|Photo larger than 8 MB.|照片超过8 MB。
Defeito salvo e ação aberta para o grupo responsável.|Defect saved and action opened for the responsible group.|缺陷已保存，并已为责任小组生成行动项。
Defeito salvo.|Defect saved.|缺陷已保存。
Seu acesso é só de consulta nos lançamentos.|Your access to records is read-only.|您对记录仅有查看权限。
Processo desconhecido.|Unknown process.|未知工序。
Nenhum lançamento neste teste.|No record for this test.|该测试暂无记录。
Parte dos limites deste processo é|Some limits for this process are a|本工序部分限值为
exemplo provisório|provisional example|临时示例
. Substitua pela especificação oficial em Cadastros.|. Replace them with the official specification in Settings.|。请在基础数据中替换为正式规范。
Substitua pela especificação oficial em Cadastros.|Replace them with the official specification in Settings.|请在基础数据中替换为正式规范。
Novo lançamento|New record|新建记录
Último resultado|Latest result|最新结果
Peça A|Part A|零件A
Peça B|Part B|零件B
Paral.|Paral.|平行度
orientação|orientation|方向
a medir|to measure|待测量
em andamento|in progress|进行中
fora do limite|out of limit|超差
Colar da planilha|Paste from spreadsheet|从表格粘贴
Cole os valores na ordem da lista (um por linha ou separados por tabulação)|Paste the values in list order (one per line or tab-separated)|按列表顺序粘贴数值（每行一个或用制表符分隔）
Preencher|Fill in|填入
Salvar lançamento|Save record|保存记录
Os valores fora do limite ficam marcados e o resultado é gravado com o limite vigente.|Out-of-limit values are highlighted and the result is saved with the current limit.|超差数值会被标记，结果按现行限值保存。
{} valores preenchidos. Confira antes de salvar.|{} values filled in. Check before saving.|已填入{}个数值，请核对后保存。
Preencha ao menos um valor.|Fill in at least one value.|请至少填写一个数值。
Faltam {} valores. Salvar o lançamento parcial?|{} values missing. Save a partial record?|还缺{}个数值，是否保存部分记录？
{} valor(es) muito distantes do nominal (ex.: {} = {}). Pode ser erro de digitação. Salvar assim mesmo?|{} value(s) far from nominal (e.g.: {} = {}). It may be a typing error. Save anyway?|{}个数值与名义值偏差很大（例如：{} = {}），可能是输入错误。仍要保存吗？
Este veículo já tem lançamento deste processo. Registrar como remedição? O lançamento anterior é mantido.|This vehicle already has a record for this process. Save as a re-measurement? The previous record is kept.|该车已有本工序记录。是否作为复测保存？原记录保留。
Lançamento salvo.|Record saved.|记录已保存。
Nenhum lançamento ainda.|No record yet.|暂无记录。
Lançar agora|Record now|立即录入
Diferença entre as peças do par (R = √(ΔDA² + ΔDB²))|Difference between the parts of the pair (R = √(ΔDA² + ΔDB²))|成对零件间的差异（R = √(ΔDA² + ΔDB²)）
Par|Pair|零件对
Critério alternativo do BI (coluna Apv: DA/DB ±0,5 e DL ±1,5): {} de aprovação.|Alternative BI criterion (Apv column: DA/DB ±0.5 and DL ±1.5): {} pass rate.|BI备用判定标准（Apv列：DA/DB ±0.5，DL ±1.5）：合格率{}。
média {} µm|average {} µm|平均{} µm
Similaridade da camada por peça|Thickness similarity per part|各零件膜厚一致性
similaridade {}|similarity {}|一致性 {}
remedição|re-measurement|复测
fictício|fictitious|虚构
dado fictício|fictitious data|虚构数据
Aprovação|Pass rate|合格率
paralelismo LH × RH fora|LH × RH parallelism out|左右平行度超差
Lado|Side|侧
* limite de exemplo, provisório.|* example limit, provisional.|* 示例限值，临时。
{} valores · {} fora do limite|{} values · {} out of limit|{}个数值 · {}个超差
Valores|Values|数值
Ponto|Point|测点
Característica|Characteristic|特性
Valor|Value|数值
Limite|Limit|限值
Aprovação por lançamento|Pass rate per record|各次记录合格率
Nenhum lançamento.|No records.|无记录。
Ex.: ruído na porta traseira LH ou 'Sem problemas'|E.g.: noise in the LH rear door or 'No issues'|例如：左后门异响，或“无问题”
Novo registro|New entry|新增记录
Problema encontrado|Problem found|发现的问题
Nível / criticidade|Level / severity|等级/严重程度
Salvar|Save|保存
Sem problemas|No issues|无问题
Nenhum registro.|No entries.|无记录。
Registros|Entries|记录
Registro salvo.|Entry saved.|已保存。
Escolha a criticidade.|Choose the severity.|请选择严重程度。
NO ISSUES|NO ISSUES|无问题
BAIXA|LOW|低
MÉDIA|MEDIUM|中
ALTA|HIGH|高
Aberta|Open|未开始
Em andamento|In progress|进行中
Concluída|Completed|已完成
Atrasada|Overdue|逾期
Sem responsável|No owner|无负责人
há {} dias|{} days ago|{}天前
Em aberto|Open|未完成
Atrasadas|Overdue|逾期
Concluídas|Completed|已完成
Todas|All|全部
nº, veículo, peça…|no., vehicle, part…|编号、车辆、零件…
Ações abertas automaticamente pelos defeitos a partir de {} pontos|Actions opened automatically by defects from {} points|缺陷达到{}分时自动生成行动项
Para mim|Assigned to me|我的任务
Setor|Sector|部门
Salvar todas alterações|Save all changes|保存所有更改
Novo departamento|New department|新建部门
Criar departamento|Create department|创建部门
Turno do defeito|Defect shift|缺陷班次
Responsável do setor|Sector owner|部门负责人
Responsável da Qualidade|Quality owner|质量负责人
— sem responsável da Qualidade —|— no Quality owner —|— 无质量负责人 —
Qualidade|Quality|质量
Estação|Station|工位
— sem responsável —|— no owner —|— 无负责人 —
Usuários do setor ou da estação do grupo, os do turno em que o defeito foi lançado primeiro. Ao trocar o grupo, o sistema sugere outro responsável.|Users of the group's sector or station, those of the shift in which the defect was logged first. When the group changes, the system suggests another owner.|小组所属部门或工位的用户，优先显示缺陷登记班次的用户。更换小组时，系统会推荐其他负责人。
Setor e estação ligam o departamento aos usuários do QAPP: eles viram os responsáveis possíveis das ações e recebem o aviso no sino.|Sector and station link the department to QAPP users: they become the possible action owners and get the bell notice.|部门和工位将科室与QAPP用户关联：他们将成为行动项的可选负责人，并在通知铃中收到提醒。
Grupo responsável|Responsible group|责任小组
Todos|All|全部
Buscar|Search|搜索
Conclusão ({} de {})|Completion ({} of {})|完成率（{}/{}）
Nenhuma ação para você. A área responsável é definida em Cadastros > Usuários.|No action for you. The responsible area is set in Settings > Users.|没有分配给您的行动。责任区域在“基础数据 > 用户”中设置。
Nenhuma ação neste filtro.|No action for this filter.|当前筛选无行动项。
{} ação(ões)|{} action(s)|{}项行动
{} a {} de {} ações|{} to {} of {} actions|第{}-{}项，共{}项行动
Status|Status|状态
Progresso|Progress|进度
Prazo|Due date|期限
Responsável|Owner|负责人
clique para abrir|click to open|点击打开
clique para baixar|click to download|点击下载
Imagem anexada|Attached image|附件图片
Ver arquivo|View file|查看文件
Não foi possível ler essa imagem. Use JPG, PNG ou WEBP.|Could not read this image. Use JPG, PNG or WEBP.|无法读取该图片，请使用JPG、PNG或WEBP。
Este navegador não grava WEBP. Use o Chrome ou o Edge.|This browser cannot write WEBP. Use Chrome or Edge.|此浏览器无法生成WEBP，请使用Chrome或Edge。
sem área|no area|无区域
Nenhum usuário com esse nome.|No user with that name.|没有该姓名的用户。
Salvar para início de ação|Save and start action|保存并开始执行
Concluir|Complete|完成
{} de {} · veículo|{} of {} · vehicle|{}（{}） · 车辆
({}) · aberta há {} dias|({}) · open for {} days|（{}） · 已开启{}天
Salvar temporariamente|Save draft|暂存
Escreva um comentário|Write a comment|填写评论
Enviar|Send|发送
Status: de {} para {}|Status: from {} to {}|状态：由{}变为{}
Prazo: de {} para {}|Due date: from {} to {}|期限：由{}改为{}
Ação aberta|Action opened|行动项已生成
Comentário|Comment|评论
Aberta automaticamente pelo defeito de {} pontos|Opened automatically by a {}-point defect|由{}分缺陷自动生成
Usuário local|Local user|本机用户
Comece a digitar o nome|Start typing the name|开始输入姓名
O que foi feito para conter o problema agora|What was done to contain the problem now|目前为控制问题采取的措施
O que elimina a causa|What removes the root cause|消除根本原因的措施
Prazo (5 dias após a entrada)|Due date (5 days after entry)|期限（录入后5天）
Ação de contenção (imediata)|Containment action (immediate)|遏制措施（立即）
Ação definitiva (causa raiz)|Permanent action (root cause)|永久措施（根本原因）
Descrição do defeito (opcional)|Defect description (optional)|缺陷描述（选填）
Arquivos de evidência (imagem, PDF, Excel ou Word)|Evidence files (image, PDF, Excel or Word)|证据文件（图片、PDF、Excel或Word）
Comentários e histórico|Comments and history|评论与历史
Remover {}|Remove {}|删除{}
ainda não salvo|not saved yet|尚未保存
Apagar {}? O arquivo é excluído e não dá para desfazer.|Delete {}? The file is removed and this cannot be undone.|删除{}？文件将被删除且无法恢复。
Arquivo apagado.|File deleted.|文件已删除。
use imagem, PDF, Excel ou Word|use an image, PDF, Excel or Word|请使用图片、PDF、Excel或Word
maior que 10 MB|larger than 10 MB|超过10 MB
Não anexado. {}|Not attached. {}|未添加附件。{}
Ação salva.|Action saved.|行动项已保存。
Concluir sem evidência registrada?|Complete without recorded evidence?|未记录证据，确定完成？
Status atualizado.|Status updated.|状态已更新。
Resultados|Results|结果
Tendências|Trends|趋势
Pareto|Pareto|柏拉图
Pontos de medição|Measurement points|测量点
Defeitos no carro|Defects on car|车身缺陷分布
Resultados, tendências e pontos de atenção da qualidade|Quality results, trends and points of attention|质量结果、趋势与关注点
Últimos 3 meses|Last 3 months|最近3个月
Últimos 6 meses|Last 6 months|最近6个月
Últimos 12 meses|Last 12 months|最近12个月
Ano atual|Current year|本年度
Tudo|All|全部
Período|Period|期间
Marca|Brand|品牌
Sem auditorias.|No audits.|无审核。
Realizado|Actual|实际
Meta|Target|目标
Veículos auditados no período|Vehicles audited in the period|期间审核车辆数
Nota média|Average rating|平均评分
Score médio por veículo|Average score per vehicle|单车平均扣分
Defeitos por veículo|Defects per vehicle|单车缺陷数
Aprovação técnica por processo, contra a meta|Technical pass rate per process vs target|各工序技术合格率与目标对比
Quadro de resultados: nota média por modelo e mês|Scoreboard: average rating by model and month|成绩表：各车型每月平均评分
Acum.|YTD|累计
Demérito médio por departamento, contra o teto|Average demerit by department vs ceiling|各部门平均扣分与上限对比
Nota|Rating|评分
Score|Score|扣分
Sem classe (lançamento antigo)|No class (old record)|无类别（旧记录）
Sem medições no período.|No measurements in the period.|该期间无测量。
Nota média do veículo|Average vehicle rating|整车平均评分
Score médio (demérito) por veículo|Average score (demerit) per vehicle|单车平均扣分
Defeitos por veículo, por classe|Defects per vehicle, by class|单车缺陷数（按类别）
Veículos auditados por mês|Vehicles audited per month|每月审核车辆数
Aprovação técnica por processo|Technical pass rate per process|各工序技术合格率
Departamento|Department|部门
pontos de demérito|demerit points|扣分
ocorrências|occurrences|次数
Pontos|Points|分值
Ocorrências|Occurrences|次数
Sem defeitos no período.|No defects in the period.|该期间无缺陷。
Pareto de defeitos por {} ({})|Defect Pareto by {} ({})|按{}的缺陷柏拉图（{}）
% do total|% of total|占比
Pontos de demérito|Demerit points|扣分
Agrupar por|Group by|分组依据
Medir por|Measure by|统计依据
Aprovação por ponto|Pass rate per point|各测点合格率
25 p.p. abaixo da meta ou pior|25 p.p. below target or worse|低于目标25个百分点及以上
na meta ou acima|on target or above|达到或高于目标
O número no ponto é o % de aprovação. Toque ou passe o mouse para ver o detalhe.|The number on each point is the pass rate. Tap or hover for details.|测点上的数字为合格率。点击或悬停查看详情。
Aprovação geral|Overall pass rate|总体合格率
Paralelismo LH × RH|LH × RH parallelism|左右平行度
Processo|Process|工序
Resumo|Summary|汇总
Pontos mais críticos|Most critical points|最关键测点
Fora|Out|超差
Média|Average|平均
{}: {} de aprovação em {} medições|{}: {} pass rate over {} measurements|{}：{}次测量合格率{}
Peças com mais defeitos|Parts with most defects|缺陷最多的零件
Abrir veículo|Open vehicle|打开车辆
até 7 dias|up to 7 days|7天以内
mais de 60|over 60|60天以上
Tempo médio até concluir|Average time to complete|平均完成时间
Concluídas dentro do prazo|Completed on time|按期完成
Aging médio das abertas|Average aging of open actions|未完成项平均账龄
Ações por setor e estação|Actions by sector and station|按部门和工位统计行动项
Nenhuma ação aberta para o seu setor/estação ou com o seu nome.|No open action for your sector/station or assigned to you.|您的部门/工位或您名下没有未完成行动。
Ações do meu setor/estação|My sector/station actions|本部门/工位行动
Setor · Estação|Sector · Station|部门 · 工位
Grupo|Group|小组
% conclusão|% completion|完成率
Aging das ações abertas|Aging of open actions|未完成项账龄
{} dias|{} days|{}天
Metas e parâmetros|Targets and parameters|目标与参数
Departamentos|Departments|部门
Tipos de defeito|Defect types|缺陷类型
Os cadastros são só do administrador.|Settings are for the administrator only.|仅管理员可维护基础数据。
Tudo o que muda o cálculo fica aqui, com histórico de alteração|Everything that affects calculations is here, with change history|影响计算的设置均在此，并保留变更记录
Usuários ({})|Users ({})|用户（{}）
Usuários|Users|用户
Salvo.|Saved.|已保存。
Volume de produção|Production volume|产量
Taxa (%)|Rate (%)|抽检率（%）
Meta de auditorias por ano|Audit target per year|年度审核目标
Novo ano|New year|新增年度
Volume|Volume|产量
Adicionar|Add|添加
Parâmetros e metas dos processos|Process parameters and targets|工序参数与目标
Teto de pontos de demérito por veículo, por fase {}|Demerit ceiling per vehicle, by phase {}|单车扣分上限（按阶段）{}
Metas em fração (0,85 = 85%).|Targets as fractions (0,85 = 85%).|目标以小数表示（0,85 = 85%）。
Preencha o teto das quatro fases com um número maior que zero.|Fill in the ceiling for all four phases with a number above zero.|请为四个阶段填写大于零的上限。
Teto {}|{} ceiling|{}上限
Tipo|Type|类型
Preencha o teto das quatro fases.|Fill in the ceiling for all four phases.|请填写四个阶段的上限。
Desativar|Deactivate|停用
Reativar|Reactivate|启用
Novo tipo de {}|New type of {}|新增{}类型
Catálogo usado no lançamento no carro. Desativar tira o tipo da lista sem apagar o histórico.|Catalog used when recording on the car. Deactivating removes the type from the list without deleting history.|车模录入使用的目录。停用后从列表移除，历史保留。
Mínimo, máximo e nominal devem ser números.|Minimum, maximum and nominal must be numbers.|最小值、最大值和名义值必须为数字。
Mínimo maior que o máximo.|Minimum greater than maximum.|最小值大于最大值。
Informe mínimo ou máximo.|Enter a minimum or a maximum.|请填写最小值或最大值。
mín|min|最小
máx|max|最大
, vale o geral|, general limit applies|，沿用通用限值
sem limite próprio{}|no specific limit{}|无专用限值{}
Novo ponto|New point|新增测点
Novo limite|New limit|新增限值
Código:|Code:|代码：
Nome|Name|名称
Peça / grupo|Part / group|零件/分组
Ambos|Both|两者
Vertical|Vertical|垂直
Horizontal|Horizontal|水平
Sem orientação|No orientation|无方向
Ambas|Both|两者
Adicionar ponto|Add point|添加测点
Adicionar limite|Add limit|添加限值
Limites|Limits|限值
Pontos marcados como provisórios são exemplos: ajuste conforme a especificação oficial.|Points marked provisional are examples: adjust to the official specification.|标记为临时的测点仅为示例，请按正式规范调整。
provisório|provisional|临时
Código|Code|代码
Especificação|Specification|规范
Limites gerais (valem para os pontos sem limite próprio)|General limits (apply to points without their own)|通用限值（适用于无专用限值的测点）
Nada cadastrado.|Nothing registered.|暂无数据。
Orientação|Orientation|方向
Mínimo|Minimum|最小值
Máximo|Maximum|最大值
Nominal|Nominal|名义值
Informe o código e o nome.|Enter the code and the name.|请填写代码和名称。
Já existe o ponto {}.|Point {} already exists.|测点{}已存在。
Nada mudou.|Nothing changed.|未作任何更改。
Modelo, cor e lado valem para o limite: informe mínimo ou máximo.|Model, color and side apply to the limit: enter a minimum or maximum.|车型、颜色和侧别用于限值：请填写最小值或最大值。
Gravado pelo próprio banco a cada criação ou alteração: quem, quando, antes e depois|Recorded by the database on every creation or change: who, when, before and after|数据库自动记录每次新增或修改：操作人、时间、修改前后
{}: de {} para {} ·|{}: from {} to {} ·|{}：由{}改为{} ·
Sem registros.|No records.|无记录。
Tabela|Table|数据表
Últimos 200 registros.|Last 200 records.|最近200条记录。
Quando|When|时间
Quem|Who|操作人
Registro|Record|记录
Alteração|Change|变更
O servidor está na versão antiga. Feche a janela preta e abra o iniciar.bat de novo.|The server is running an old version. Close the black window and open iniciar.bat again.|服务器版本过旧，请关闭黑色窗口后重新打开iniciar.bat。
Visualização|Viewer|仅查看
Auditor|Auditor|审核员
Administrador|Administrator|管理员
Visualização: consulta e preenche contenção e ação definitiva. Plano de ação: preenche o plano. Auditor: lança veículos, defeitos e testes, preenche o plano e define grupo e responsável. Administrador: tudo, mais cadastros e usuários.|Viewer: reads and fills in containment and permanent actions. Action plan: fills in the plan. Auditor: records vehicles, defects and tests, fills in the plan and sets group and owner. Administrator: everything, plus settings and users.|仅查看：可查看并填写遏制措施和永久措施。行动计划：填写行动计划。审核员：录入车辆、缺陷和测试，填写计划并指定小组和负责人。管理员：全部权限，含基础数据和用户。
Entre com seu usuário e senha.|Sign in with your username and password.|请输入用户名和密码登录。
Primeiro acesso: crie o usuário administrador. Depois, os demais são cadastrados em Cadastros > Usuários.|First access: create the administrator user. Others are then registered in Settings > Users.|首次使用：请创建管理员。其他用户在“基础数据 > 用户”中添加。
Preencha seus dados. O administrador escolhe o seu nível de acesso antes da primeira entrada.|Fill in your details. The administrator sets your access level before your first sign-in.|请填写您的信息。首次登录前由管理员设置访问级别。
Informe seu usuário. O pedido chega ao administrador, que define uma senha nova e passa para você.|Enter your username. The request goes to the administrator, who sets a new password and gives it to you.|请输入用户名。申请将发送给管理员，由其设置新密码并告知您。
Entrar|Sign in|登录
Criar e entrar|Create and sign in|创建并登录
Me cadastrar|Register|注册
Pedir senha nova|Request new password|申请新密码
Seu nome|Your name|您的姓名
E-mail (opcional)|E-mail (optional)|邮箱（选填）
E-mail|E-mail|邮箱
Usuário|Username|用户名
Senha|Password|密码
Repita a senha|Repeat password|确认密码
Esqueci minha senha|Forgot my password|忘记密码
Voltar para entrar|Back to sign in|返回登录
As duas senhas estão diferentes.|The two passwords do not match.|两次输入的密码不一致。
Cadastro enviado. Aguarde o administrador liberar o seu acesso.|Registration sent. Wait for the administrator to grant access.|注册已提交，请等待管理员开通。
Pedido enviado. Procure o administrador para receber a senha nova.|Request sent. See the administrator to get your new password.|申请已提交，请向管理员获取新密码。
Só o administrador cadastra usuários.|Only the administrator registers users.|仅管理员可管理用户。
Escolha o acesso|Choose access|选择权限
Nenhuma|None|无
aguardando liberação|awaiting approval|待开通
desativado|deactivated|已停用
pediu senha nova em {}|asked for a new password on {}|于{}申请新密码
Liberar acesso|Grant access|开通权限
Recusar|Reject|拒绝
deixe vazio para manter|leave empty to keep|留空则不修改
Acesso|Access|权限
Área responsável|Responsible area|责任区域
Nova senha|New password|新密码
Nome, usuário, e-mail, área ou acesso|Name, username, e-mail, area or access|姓名、用户名、邮箱、区域或权限
Novo usuário|New user|新增用户
Senha (mínimo 6)|Password (min. 6)|密码（至少6位）
Cadastrar|Register|添加
Área responsável: as ações dessa área aparecem como "Para mim" e avisam a pessoa no menu Plano de ação.|Responsible area: actions of this area appear as "Assigned to me" and notify the person on the Action plan menu.|责任区域：该区域的行动项会显示在“我的任务”中，并在“行动计划”菜单提醒。
Procurar usuário|Find user|查找用户
{} usuário(s)|{} user(s)|{}个用户
{} de {} usuário(s)|{} of {} user(s)|{}/{}个用户
Nenhum usuário encontrado.|No user found.|未找到用户。
Escolha o nível de acesso antes de liberar.|Choose the access level before granting.|开通前请选择权限级别。
Desativar {}? Essa pessoa não consegue entrar.|Deactivate {}? This person will not be able to sign in.|停用{}？该用户将无法登录。
Recusar {}? Essa pessoa não consegue entrar.|Reject {}? This person will not be able to sign in.|拒绝{}？该用户将无法登录。
Porta dianteira {} (vidro)|{} front door (window)|{}前门（玻璃）
Porta traseira {} (vidro)|{} rear door (window)|{}后门（玻璃）
Lateral traseira {} (vidro)|{} rear quarter (window)|{}后侧围（玻璃）
Veículo meramente ilustrativo|Illustrative vehicle only|车辆图片仅供参考
Carregando o modelo 3D…|Loading 3D model…|正在加载3D模型…
Modelo 3D não carregou, usando o carro genérico|3D model did not load, using the generic car|3D模型加载失败，使用通用车模
CHICOTE ELÉTRICO|WIRING HARNESS|线束
RESERVATÓRIOS|RESERVOIRS|储液罐
cofre do motor|engine bay|发动机舱
Motor (bloco)|Engine (block)|发动机（缸体）
Motor (cabeçote)|Engine (cylinder head)|发动机（缸盖）
Motor (tampa de válvulas)|Engine (valve cover)|发动机（气门室盖）
Motor (bobina)|Engine (ignition coil)|发动机（点火线圈）
Chicote elétrico (conector da bobina)|Wiring harness (coil connector)|线束（线圈插头）
Motor (régua das bobinas)|Engine (coil rail)|发动机（线圈支架）
Motor (coletor de admissão)|Engine (intake manifold)|发动机（进气歧管）
Motor (corpo de borboleta)|Engine (throttle body)|发动机（节气门体）
Motor (manta térmica do turbo)|Engine (turbo heat shield)|发动机（涡轮隔热罩）
Motor (caixa do filtro de ar)|Engine (air filter box)|发动机（空滤壳）
Motor (tampa do filtro de ar)|Engine (air filter cover)|发动机（空滤盖）
Motor (mangueira do filtro de ar)|Engine (air filter hose)|发动机（空滤软管）
Motor (vareta de óleo)|Engine (oil dipstick)|发动机（机油尺）
Motor (tampa de óleo)|Engine (oil cap)|发动机（机油加注盖）
Motor (alternador)|Engine (alternator)|发动机（发电机）
Motor (mangueira do radiador)|Engine (radiator hose)|发动机（散热器软管）
Motor (tubo do ar-condicionado)|Engine (A/C pipe)|发动机（空调管路）
Bateria (bandeja)|Battery (tray)|蓄电池（托盘）
Bateria|Battery|蓄电池
Bateria (etiqueta)|Battery (label)|蓄电池（标签）
Bateria (polo positivo)|Battery (positive terminal)|蓄电池（正极）
Bateria (polo negativo)|Battery (negative terminal)|蓄电池（负极）
Chicote elétrico (caixa de fusíveis)|Wiring harness (fuse box)|线束（保险丝盒）
Chicote elétrico (tampa da caixa de fusíveis)|Wiring harness (fuse box cover)|线束（保险丝盒盖）
Chicote elétrico (motor)|Wiring harness (engine)|线束（发动机）
Chicote elétrico (lateral)|Wiring harness (side)|线束（侧面）
Chicote elétrico (cabo da bateria)|Wiring harness (battery cable)|线束（蓄电池线缆）
Reservatório de arrefecimento|Coolant reservoir|冷却液壶
Reservatório de arrefecimento (tampa)|Coolant reservoir (cap)|冷却液壶（盖）
Reservatório do lavador|Washer reservoir|洗涤液壶
Reservatório do lavador (tampa)|Washer reservoir (cap)|洗涤液壶（盖）
Reservatório de fluido de freio|Brake fluid reservoir|制动液壶
Reservatório de fluido de freio (tampa)|Brake fluid reservoir (cap)|制动液壶（盖）
Reservatório do arrefecimento do turbo|Turbo coolant reservoir|涡轮冷却液壶
Reservatório do arrefecimento do turbo (tampa)|Turbo coolant reservoir (cap)|涡轮冷却液壶（盖）
Para-lama dianteiro|Front fender|前翼子板
Porta dianteira|Front door|前车门
Porta traseira|Rear door|后车门
Lateral traseira|Rear quarter panel|后侧围
Soleira {}|{} sill|{}门槛
Retrovisor {}|{} mirror|{}后视镜
Roda {}|{} wheel|{}车轮
Farol {}|{} headlamp|{}前大灯
Lanterna {}|{} tail lamp|{}尾灯
Spoiler|Spoiler|扰流板
Vidro traseiro|Rear window|后挡风玻璃
Tampa do porta-malas|Trunk lid|后备箱盖
Portinhola de combustível|Fuel filler door|加油口盖
Banco dianteiro|Front seat|前排座椅
Banco traseiro|Rear seat|后排座椅
Carpete|Carpet|地毯
Carpete do porta-malas|Trunk carpet|后备箱地毯
Chicote elétrico|Wiring harness|线束
Console central|Center console|中控台
Estepe e ferramentas|Spare wheel and tools|备胎及工具
Farol LH|LH headlamp|左前大灯
Farol RH|RH headlamp|右前大灯
Forro de porta|Door trim|门内饰板
Forro de teto|Headliner|顶棚
Forro lateral do porta-malas|Trunk side trim|后备箱侧饰板
Lanterna LH|LH tail lamp|左尾灯
Lanterna RH|RH tail lamp|右尾灯
Lateral traseira LH|LH rear quarter panel|左后侧围
Lateral traseira RH|RH rear quarter panel|右后侧围
Motor|Engine|发动机
Painel de instrumentos|Instrument panel|仪表板
Para-lama dianteiro LH|LH front fender|左前翼子板
Para-lama dianteiro RH|RH front fender|右前翼子板
Porta dianteira LH|LH front door|左前门
Porta dianteira RH|RH front door|右前门
Porta traseira LH|LH rear door|左后门
Porta traseira RH|RH rear door|右后门
Reservatórios de fluido|Fluid reservoirs|储液罐
Retrovisor LH|LH mirror|左后视镜
Retrovisor RH|RH mirror|右后视镜
Roda dianteira LH|LH front wheel|左前轮
Roda dianteira RH|RH front wheel|右前轮
Roda traseira LH|LH rear wheel|左后轮
Roda traseira RH|RH rear wheel|右后轮
Soleira LH|LH sill|左门槛
Soleira RH|RH sill|右门槛
Vidro traseiro (vigia)|Rear window|后挡风玻璃
Volante|Steering wheel|方向盘
COFRE DO MOTOR|ENGINE BAY|发动机舱
PORTA-MALAS|TRUNK|后备箱
Cofre do motor|Engine bay|发动机舱
Exterior|Exterior|外部
Interior|Interior|内部
Porta-malas|Trunk|后备箱
EXTERNO|EXTERIOR|外部
INTERNO|INTERIOR|内部
externo|external|外部
interno|internal|内部
A DEFINIR|TO BE DEFINED|待定
LOGÍSTICA|LOGISTICS|物流
Amassado|Dent|凹痕
Avaria|Damage|损伤
Defeito de pintura|Paint defect|漆面缺陷
Encaixe incompleto|Incomplete fit|装配不到位
Falha elétrica|Electrical fault|电气故障
Fixação solta|Loose fastening|固定松动
Folga / desalinhamento|Gap / misalignment|间隙/错位
Infiltração de água|Water leak|漏水
Mancha|Stain|污渍
Mau funcionamento|Malfunction|功能异常
Não funciona|Does not work|不工作
Peça danificada|Damaged part|零件损坏
Peça faltante|Missing part|零件缺失
Rebarba|Burr|毛刺
Risco|Scratch|划痕
Ruído|Noise|异响
Sujeira / contaminação|Dirt / contamination|脏污/污染
Vazamento|Leak|泄漏
Casca de laranja|Orange peel|橘皮
Desalinhamento|Misalignment|错位
Folga excessiva|Excessive gap|间隙过大
Peça solta|Loose part|零件松动
Risco na pintura|Paint scratch|漆面划痕
Ruído ao fechar|Noise on closing|关闭异响
Sujeira na pintura|Dirt in paint|漆面颗粒
Defeito grave fictício {}|Fictitious severe defect {}|虚构严重缺陷{}
Ângulo|Angle|角度
Espessura|Thickness|厚度
Capô × farol|Hood × headlamp|机盖×大灯
Capô × para-lama|Hood × fender|机盖×翼子板
Farol × para-lama|Headlamp × fender|大灯×翼子板
Fixação do banco dianteiro|Front seat fastening|前排座椅固定
Fixação do cinto de segurança|Seat belt fastening|安全带固定
Lateral × lanterna|Quarter panel × tail lamp|侧围×尾灯
Lateral × tampa traseira|Quarter panel × tailgate|侧围×后背门
Para-choque dianteiro × para-lama|Front bumper × fender|前保×翼子板
Para-choque traseiro × lateral|Rear bumper × quarter panel|后保×侧围
Para-lama × porta dianteira|Fender × front door|翼子板×前门
Porca da roda|Wheel nut|车轮螺母
Porta dianteira × coluna A|Front door × A pillar|前门×A柱
Porta dianteira × porta traseira|Front door × rear door|前门×后门
Porta traseira × lateral|Rear door × quarter panel|后门×侧围
Tampa traseira × lanterna|Tailgate × tail lamp|后背门×尾灯
PORTINHOLA|FUEL DOOR|加油口盖
CAPO CENTRAL|HOOD CENTER|机盖中部
Ponto {}|Point {}|测点{}
Diferença máxima entre LH e RH no Gap (paralelismo)|Maximum LH-RH difference in Gap (parallelism)|间隙左右最大差值（平行度）
Meta de aprovação de air leakage|Air leakage pass target|气密性合格目标
Meta de aprovação de alastramento|Orange peel pass target|橘皮合格目标
Meta de aprovação de camada de pintura|Paint thickness pass target|膜厚合格目标
Meta de aprovação de cor|Color pass target|色差合格目标
Meta de aprovação de fechamento de porta|Door closing pass target|车门关闭合格目标
Meta de aprovação de Gap e Flush (OBJ do BI)|Gap and Flush pass target (BI OBJ)|间隙面差合格目标（BI OBJ）
Meta de aprovação de torque|Torque pass target|扭矩合格目标
Níveis de criticidade do naked test, separados por vírgula|Naked test severity levels, comma-separated|裸车测试严重等级，用逗号分隔
Pontuação do defeito a partir da qual a ação é aberta automaticamente|Defect score from which an action opens automatically|自动生成行动项的缺陷分值
Pontuações possíveis de um defeito, separadas por vírgula|Possible defect scores, comma-separated|缺陷可选分值，用逗号分隔
Teto de pontos de demérito por veículo|Demerit point ceiling per vehicle|单车扣分上限
Teto de pontos de demérito por veículo ({})|Demerit point ceiling per vehicle ({})|单车扣分上限（{}）
Seu nível de acesso não permite esta alteração.|Your access level does not allow this change.|您的权限不允许此修改。
Grupo responsável e responsável são alterados pelo auditor ou pelo administrador.|Responsible group and owner are changed by the auditor or administrator.|责任小组和负责人由审核员或管理员修改。
Acesse o sistema por http://localhost.|Open the system at http://localhost.|请通过 http://localhost 访问系统。
Pedido vindo de outro endereço foi recusado.|Request from another address was refused.|已拒绝来自其他地址的请求。
Muitas tentativas erradas. Aguarde {} minuto(s).|Too many wrong attempts. Wait {} minute(s).|错误次数过多，请等待{}分钟。
Usuário ou senha incorretos.|Incorrect username or password.|用户名或密码错误。
Seu cadastro ainda aguarda o administrador liberar o acesso.|Your registration is still waiting for administrator approval.|您的注册仍在等待管理员开通。
O primeiro acesso já foi feito. Entre com seu usuário e senha.|First access already done. Sign in with your username and password.|已完成首次设置，请用用户名和密码登录。
Faça primeiro o cadastro do administrador.|Register the administrator first.|请先注册管理员。
Há muitos cadastros aguardando liberação. Fale com o administrador.|Too many registrations awaiting approval. Talk to the administrator.|待开通的注册过多，请联系管理员。
Escolha o nível de acesso.|Choose the access level.|请选择权限级别。
Nível de acesso desconhecido.|Unknown access level.|未知权限级别。
Você não pode desativar nem tirar o administrador de você.|You cannot deactivate yourself or remove your own administrator role.|不能停用自己或取消自己的管理员权限。
Nada para alterar.|Nothing to change.|没有可修改的内容。
Usuário não encontrado.|User not found.|未找到用户。
Envie os dados em JSON.|Send the data as JSON.|请以JSON格式发送数据。
Pedido inválido.|Invalid request.|无效请求。
Seu nível de acesso não permite enviar arquivos.|Your access level does not allow uploading files.|您的权限不允许上传文件。
Seu nível de acesso não permite apagar arquivos.|Your access level does not allow deleting files.|您的权限不允许删除文件。
Ação não encontrada.|Action not found.|未找到行动项。
A ação está concluída: os arquivos não podem ser apagados.|The action is completed: files cannot be deleted.|行动项已完成，无法删除文件。
Esse arquivo não é desta ação.|This file does not belong to this action.|该文件不属于此行动项。
Não foi possível apagar o arquivo. Feche o programa que está com ele aberto e tente de novo.|Could not delete the file. Close the program that has it open and try again.|无法删除文件，请关闭正在使用它的程序后重试。
Arquivo grande demais (máximo 10 MB).|File too large (maximum 10 MB).|文件过大（最大10 MB）。
Arquivo já existe|File already exists|文件已存在
Anexe uma imagem, um PDF, um Excel ou um Word.|Attach an image, PDF, Excel or Word file.|请上传图片、PDF、Excel或Word文件。
A foto do defeito precisa ser uma imagem.|The defect photo must be an image.|缺陷照片必须是图片。
Área responsável desconhecida.|Unknown responsible area.|未知责任区域。
Usuário: de 3 a 40 caracteres, só letras sem acento, números, ponto, hífen ou _.|Username: 3 to 40 characters, only unaccented letters, numbers, dot, hyphen or _.|用户名：3至40个字符，仅限无重音字母、数字、点、连字符或下划线。
Informe o nome.|Enter the name.|请填写姓名。
A senha precisa de pelo menos {} caracteres.|The password needs at least {} characters.|密码至少{}个字符。
A senha pode ter no máximo {} caracteres.|The password can have at most {} characters.|密码最多{}个字符。
O nome pode ter no máximo {} caracteres.|The name can have at most {} characters.|姓名最多{}个字符。
E-mail inválido. Exemplo: nome@empresa.com.br|Invalid e-mail. Example: nome@empresa.com.br|邮箱格式错误。示例：nome@empresa.com.br
Já existe um usuário com esse login.|A user with this username already exists.|该用户名已存在。
A ação está concluída: somente consulta.|The action is completed: read-only.|行动项已完成，仅可查看。
A ação só avança: Aberta, Em andamento, Concluída.|The action only moves forward: Open, In progress, Completed.|行动项只能向前推进：未开始、进行中、已完成。
A ação está concluída: não recebe arquivos.|The action is completed: it does not accept files.|行动项已完成，不再接收文件。
Para tirar um arquivo use o X da evidência.|To remove a file use the X on the evidence.|请使用证据上的×删除文件。
No histórico só é possível acrescentar comentários.|Only comments can be added to the history.|历史记录中只能添加评论。
Informe a ação e o prazo antes de avançar.|Enter the action and the due date before moving on.|推进前请填写措施和期限。
{} auditoria(s) aberta(s)|{} open audit(s)|{}项未关闭审核
{} atrasadas|{} overdue|{}项逾期
meta {}|target {}|目标{}
· meta {}|· target {}|· 目标{}
meta até {}|target up to {}|目标上限{}
% acumulado|cumulative %|累计占比
(sem)|(none)|（无）
inicial|initial|初始
(gerado automaticamente; dá para editar na tabela)|(generated automatically; editable in the table)|（自动生成，可在表格中修改）
nom|nom|名义
orientação H|orientation H|方向H
orientação V|orientation V|方向V
orient. H|orient. H|方向H
orient. V|orient. V|方向V
score (teto {})|score (ceiling {})|扣分（上限{}）
nota|rating|评分
defeitos|defects|缺陷
{} registro(s)|{} record(s)|{}条记录
{} auditorias|{} audits|{}次审核
2 Ponto|2 Point|2 位置
3 Defeito|3 Defect|3 缺陷
4 Registro|4 Record|4 记录
1. Aberta|1. Open|1. 未开始
2. Em andamento|2. In progress|2. 进行中
3. Concluída|3. Completed|3. 已完成
NOK|NOK|不合格
SEM LIMITE|NO LIMIT|无限值
· ação|· action|· 行动
alteração|change|修改
criação|creation|新增
{} #{} · alteração|{} #{} · change|{} #{} · 修改
{} #{} · criação|{} #{} · creation|{} #{} · 新增
carga inicial|initial load|初始数据
vazio|empty|空
{}: de {} para {}|{}: from {} to {}|{}：由{}改为{}
PARALAMA LH|LH FENDER|左翼子板
PARALAMA RH|RH FENDER|右翼子板
LATERAL LH|LH QUARTER PANEL|左侧围
LATERAL RH|RH QUARTER PANEL|右侧围
PORTA FR LH|LH FRONT DOOR|左前门
PORTA FR RH|RH FRONT DOOR|右前门
PORTA RR LH|LH REAR DOOR|左后门
PORTA RR RH|RH REAR DOOR|右后门
Porta FR LH|LH front door|左前门
Porta FR RH|RH front door|右前门
Porta RR LH|LH rear door|左后门
Porta RR RH|RH rear door|右后门
SOLEIRA FR LH|LH FRONT SILL|左前门槛
SOLEIRA FR RH|RH FRONT SILL|右前门槛
SOLEIRA RR LH|LH REAR SILL|左后门槛
SOLEIRA RR RH|RH REAR SILL|右后门槛
TAMPA TRASEIRA|TAILGATE|后背门
PARA-CHOQUE FR|FRONT BUMPER|前保险杠
PARA-CHOQUE RR|REAR BUMPER|后保险杠
CAPÔ|HOOD|发动机罩
TETO|ROOF|车顶
{} LH|{} LH|{}（左）
{} RH|{} RH|{}（右）
Traduzido automaticamente|Machine translated|机器翻译
ver original|show original|查看原文
ver tradução|show translation|查看译文
JAN de {n}|JAN {}|{}年1月
FEV de {n}|FEB {}|{}年2月
MAR de {n}|MAR {}|{}年3月
ABR de {n}|APR {}|{}年4月
MAI de {n}|MAY {}|{}年5月
JUN de {n}|JUN {}|{}年6月
JUL de {n}|JUL {}|{}年7月
AGO de {n}|AUG {}|{}年8月
SET de {n}|SEP {}|{}年9月
OUT de {n}|OCT {}|{}年10月
NOV de {n}|NOV {}|{}年11月
DEZ de {n}|DEC {}|{}年12月
JAN/{}|JAN/{}|{}年1月
FEV/{}|FEB/{}|{}年2月
MAR/{}|MAR/{}|{}年3月
ABR/{}|APR/{}|{}年4月
MAI/{}|MAY/{}|{}年5月
JUN/{}|JUN/{}|{}年6月
JUL/{}|JUL/{}|{}年7月
AGO/{}|AUG/{}|{}年8月
SET/{}|SEP/{}|{}年9月
OUT/{}|OCT/{}|{}年10月
NOV/{}|NOV/{}|{}年11月
DEZ/{}|DEC/{}|{}年12月
Se ficar aberta, fecha sozinha em {}|If left open, it closes by itself on {}|如果一直未关闭，将于{}自动关闭
Auditoria reaberta: ao fechar de novo, nenhuma ação nova é criada.|Reopened audit: closing it again creates no new actions.|审核已重新打开：再次关闭不会生成新的行动项。
Falar defeitos|Speak defects|语音录入缺陷
Gravar|Record|录音
Parar e anotar|Stop and note down|停止并记录
Parar e anotar · {}|Stop and note down · {}|停止并记录 · {}
Transcrevendo…|Transcribing…|正在转写…
Fale agora. Dica: diga a peça e o problema, e fale “próximo defeito” entre um e outro.|Speak now. Tip: say the part and the problem, and say “next defect” between them.|请开始说话。提示：说出部位和问题，两个缺陷之间说“下一个缺陷”。
Fale os defeitos do carro, por exemplo: “risco na porta dianteira esquerda”. Depois complete cada um com a pontuação, o ponto no carro e a foto.|Speak the car's defects, for example: “scratch on the front left door”. Then complete each one with the score, the point on the car and the photo.|说出车辆的缺陷，例如：“左前门划痕”。之后为每个缺陷补充分数、车上的位置和照片。
Não completados|Not completed|未补充
A auditoria fechou antes de completar estes defeitos falados.|The audit closed before these spoken defects were completed.|审核在补充这些语音缺陷之前已关闭。
Peça a escolher|Part to choose|待选部位
Tipo a escolher|Type to choose|待选类型
Completar no carro|Complete on the car|在车上补充
Editar texto|Edit text|编辑文字
Descartar|Discard|丢弃
Salvar texto|Save text|保存文字
Descartar este defeito falado?|Discard this spoken defect?|丢弃这条语音缺陷？
Escreva o que foi o defeito.|Write what the defect was.|请写明缺陷内容。
Não entendi o áudio. Tente falar mais perto do microfone.|I could not understand the audio. Try speaking closer to the microphone.|没有听懂录音，请靠近麦克风再说一次。
Defeito anotado. Complete no carro quando quiser.|Defect noted. Complete it on the car whenever you want.|缺陷已记录，可随时在车上补充。
{} defeitos anotados. Complete cada um no carro quando quiser.|{} defects noted. Complete each one on the car whenever you want.|已记录{}条缺陷，可随时在车上逐条补充。
Completando o defeito falado: {}|Completing the spoken defect: {}|正在补充语音缺陷：{}
A partir de {} pontos uma ação será aberta ao fechar a auditoria. Foto obrigatória.|From {} points an action will be opened when the audit is closed. Photo required.|达到{}分将在审核关闭时生成行动项，必须上传照片。
Defeito salvo. A ação será aberta ao fechar a auditoria.|Defect saved. The action will be opened when the audit is closed.|缺陷已保存，行动项将在审核关闭时生成。
Ações abertas ao fechar a auditoria, pelos defeitos a partir de {} pontos|Actions opened when the audit is closed, from defects of {} points or more|审核关闭时，由{}分及以上的缺陷生成行动项
Aberta ao fechar a auditoria, pelo defeito de {} pontos|Opened when the audit was closed, by the {}-point defect|审核关闭时由{}分缺陷生成
Fecha sozinha em {}|Closes by itself on {}|将于{}自动关闭
Reaberta|Reopened|已重新打开
{} defeito(s) falado(s) para completar antes de fechar.|{} spoken defect(s) to complete before closing.|关闭前需补充{}条语音缺陷。
Há {} defeito(s) falado(s) para completar ou descartar antes de fechar.|There are {} spoken defect(s) to complete or discard before closing.|关闭前有{}条语音缺陷需补充或丢弃。
Fechar a auditoria? Os defeitos de {} pontos ou mais viram ações para os grupos responsáveis. Depois de fechada, os defeitos ficam só para consulta.|Close the audit? Defects of {} points or more become actions for the responsible groups. Once closed, the defects are read-only.|关闭审核？{}分及以上的缺陷将生成行动项分配给责任小组。关闭后缺陷仅供查阅。
Reabrir a auditoria? Ao fechar de novo, nenhuma ação nova é criada. A alteração fica registrada no histórico.|Reopen the audit? Closing it again creates no new actions. The change is recorded in the history.|重新打开审核？再次关闭不会生成新的行动项。此更改将记入历史。
Seu nível de acesso não permite lançar defeitos.|Your access level does not allow logging defects.|您的权限级别不允许录入缺陷。
A voz não está instalada neste computador. Rode: py -3.14 instalacao/instalar_voz.py|Voice is not installed on this computer. Run: py -3.14 instalacao/instalar_voz.py|此电脑未安装语音功能。请运行：py -3.14 instalacao/instalar_voz.py
Permita o uso do microfone para falar o defeito.|Allow microphone access to speak the defect.|请允许使用麦克风来口述缺陷。
Não foi possível abrir o microfone.|Could not open the microphone.|无法打开麦克风。
Este navegador não permite usar o microfone.|This browser does not allow using the microphone.|此浏览器不允许使用麦克风。
O microfone só funciona pelo endereço https.|The microphone only works on the https address.|麦克风仅可在 https 地址下使用。
O áudio é curto demais.|The audio is too short.|录音太短。
O áudio não é um arquivo WAV.|The audio is not a WAV file.|录音不是WAV文件。
O áudio está incompleto.|The audio is incomplete.|录音不完整。
O áudio precisa ser WAV de 16 kHz, mono, 16 bits.|The audio must be a 16 kHz, mono, 16-bit WAV.|录音必须是16 kHz、单声道、16位的WAV。
O áudio passa de 60 segundos.|The audio is longer than 60 seconds.|录音超过60秒。
Há defeitos falados ainda para completar. Complete ou descarte antes de fechar a auditoria.|There are spoken defects still to complete. Complete or discard them before closing the audit.|仍有语音缺陷待补充。关闭审核前请补充或丢弃。
Grave até 20 defeitos falados de uma vez.|Save up to 20 spoken defects at a time.|一次最多保存20条语音缺陷。
Altere um rascunho de cada vez.|Change one draft at a time.|一次只能修改一条草稿。
O texto do defeito falado deve ter de 1 a 600 caracteres.|The spoken defect text must be 1 to 600 characters.|语音缺陷文字须为1至600个字符。
Rascunho não encontrado.|Draft not found.|未找到草稿。
O defeito do rascunho precisa ser desta auditoria.|The draft's defect must belong to this audit.|草稿的缺陷必须属于此审核。
O defeito só é ligado ao concluir o rascunho.|The defect is only linked when the draft is completed.|草稿完成时才会关联缺陷。
Situação inválida para o rascunho.|Invalid status for the draft.|草稿状态无效。
Todo defeito exige foto.|Every defect requires a photo.|每个缺陷都必须上传照片。
O ponto foi colocado no centro da peça. Para ajustar, use “trocar peça / marcar ponto no carro”.|The point was placed at the centre of the part. To adjust it, use “change part / mark point on the car”.|标记点已放在零件中心。如需调整，请使用“更换零件/在车上标记点”。
trocar peça / marcar ponto no carro|change part / mark point on the car|更换零件/在车上标记点
Foto (obrigatória)|Photo (required)|照片（必填）
Sem foto|No photo|无照片
Foto maior que 20 MB.|Photo larger than 20 MB.|照片超过20 MB。
Todo defeito exige foto (envie a foto antes de salvar).|Every defect requires a photo (upload the photo before saving).|每个缺陷都必须上传照片（保存前请先上传）。
A foto do defeito precisa ser uma imagem WEBP (a tela converte sozinha).|The defect photo must be a WEBP image (the screen converts it automatically).|缺陷照片必须是WEBP图片（界面会自动转换）。
Ordenar|Sort|排序
Automática: 30+ primeiro, depois frente, lado esquerdo, traseira e lado direito|Automatic: 30+ first, then front, left side, rear and right side|自动：先30分及以上，然后按前部、左侧、后部、右侧
Manual (use as setas)|Manual (use the arrows)|手动（使用箭头）
Subir|Move up|上移
Descer|Move down|下移
Peças|Parts|部位
Peças da lista de escolha do lançamento. Região e lado definem a ordem automática dos defeitos da auditoria: frente (FR), lado esquerdo (LH), traseira (RR) e lado direito (RH); dentro do lado vale o número de Ordem. Peça nova aparece na lista, mas não no desenho 3D. Desativar tira a peça da lista sem apagar o histórico.|Parts shown in the logging list. Region and side set the automatic order of the audit's defects: front (FR), left side (LH), rear (RR) and right side (RH); within a side the Order number applies. A new part appears in the list but not in the 3D drawing. Deactivating removes the part from the list without erasing history.|录入时可选择的部位列表。区域和侧别决定审核缺陷的自动排序：前部(FR)、左侧(LH)、后部(RR)、右侧(RH)；同一侧内按“顺序”编号排列。新增部位会出现在列表中，但不会显示在3D图中。停用会将部位从列表中移除，但保留历史记录。
Nome da peça|Part name|部位名称
Região|Region|区域
Ordem|Order|顺序
no fim|at the end|末尾
Ex.: Tapete dianteiro|E.g.: Front mat|例如：前脚垫
Informe o nome da peça.|Enter the part name.|请填写部位名称。
Já existe uma peça com esse nome.|A part with that name already exists.|已存在同名部位。
FR · Frontal|FR · Front|FR · 前部
LH · Esquerdo|LH · Left|LH · 左侧
RR · Traseiro|RR · Rear|RR · 后部
RH · Direito|RH · Right|RH · 右侧
Nenhuma peça.|No parts.|没有部位。
Ativar|Activate|启用
Editar|Edit|编辑
Cada peça tem o número da região e a sequência de cadastro dentro dela (Bateria = 1.1, Motor = 1.2...). Esse número define a ordem automática dos defeitos da auditoria. "Parte do carro" só organiza a lista de escolha do lançamento. Peça nova aparece na lista, mas não no desenho 3D. Desativar tira a peça da lista sem apagar o histórico.|Each part has its region number and its registration sequence within it (Battery = 1.1, Engine = 1.2...). This number sets the automatic order of the audit's defects. "Car area" only organizes the logging list. A new part appears in the list but not in the 3D drawing. Deactivating removes the part from the list without erasing history.|每个部位都有区域编号和其中的登记序号（电池=1.1，发动机=1.2…）。该编号决定审核缺陷的自动排序。“车辆部分”仅用于整理录入时的选择列表。新增部位会出现在列表中，但不会显示在3D图中。停用会将部位从列表中移除，但保留历史记录。
Parte do carro|Car area|车辆部分
Sequência|Sequence|序号
Essa região já tem 99 peças.|This region already has 99 parts.|该区域已有99个部位。
Cofre do Motor|Engine Bay|发动机舱
Frontal|Front|前部
Habitáculo Motorista|Driver Cabin|驾驶员座舱
QTR LH|Quarter LH|左后侧围
Porta-Malas|Trunk|后备箱
QTR RH|Quarter RH|右后侧围
Automática: 30+ primeiro, depois a volta do veículo pela numeração das peças|Automatic: 30+ first, then around the vehicle by part numbering|自动：先30分及以上，然后按部位编号绕车一圈
Alterar ordem|Change order|调整顺序
Concluir ordem|Finish ordering|完成排序
Nº|No.|编号
Cada peça tem o número da região e a sequência de cadastro dentro dela (Bateria = 1.1, Motor = 1.2...). Esse número define a ordem automática dos defeitos da auditoria. "Parte do carro" só organiza a lista de escolha do lançamento. Para mudar a ordem das peças de uma região, use o botão ao lado do nome da região. Peça nova aparece na lista, mas não no desenho 3D. Desativar tira a peça da lista sem apagar o histórico.|Each part has its region number and its registration sequence within it (Battery = 1.1, Engine = 1.2...). This number sets the automatic order of the audit's defects. "Car area" only organizes the logging list. To change the order of a region's parts, use the button next to the region name. A new part appears in the list but not in the 3D drawing. Deactivating removes the part from the list without erasing history.|每个部位都有区域编号和其中的登记序号（电池=1.1，发动机=1.2…）。该编号决定审核缺陷的自动排序。“车辆部分”仅用于整理录入时的选择列表。要调整某区域内部位的顺序，请使用区域名称旁的按钮。新增部位会出现在列表中，但不会显示在3D图中。停用会将部位从列表中移除，但保留历史记录。
Ou escolha a região do carro|Or choose the car region|或选择车辆区域
Atualizando traduções…|Updating translations…|正在更新翻译…
Verificando o que falta|Checking what is missing|正在检查缺少的内容
Traduzindo {} de {}|Translating {} of {}|正在翻译 {} / {}
Pode levar alguns minutos. Não feche esta janela.|It may take a few minutes. Do not close this window.|可能需要几分钟，请勿关闭此窗口。
Todas as traduções já estão atualizadas.|All translations are already up to date.|所有翻译都已是最新。
Traduções atualizadas.|Translations updated.|翻译已更新。
A tradução automática não está instalada neste computador.|Automatic translation is not installed on this computer.|此电脑未安装自动翻译。
Abrir / cadastrar veículo|Open / register vehicle|打开 / 登记车辆
Andamento|Progress|进度
Antes|Before|变更前
Depois|After|变更后
Arquivo anexado.|File attached.|文件已附加。
Atualizar|Refresh|刷新
Atualizar traduções|Update translations|更新翻译
Atualizar traduções ({})|Update translations ({})|更新翻译（{}）
Traduzindo…|Translating…|翻译中…
Traduzindo… faltam {}|Translating… {} left|翻译中…还剩{}条
Auditoria de {}|Audit of {}|审核日期 {}
Auditoria fechada.|Audit closed.|审核已关闭。
Auditoria fechada. {} ação(ões) aberta(s).|Audit closed. {} action(s) opened.|审核已关闭。已开启{}项措施。
Auditoria reaberta.|Audit reopened.|审核已重新打开。
Auditorias realizadas × meta ({}, acumulado)|Audits done × target ({}, cumulative)|已完成审核 × 目标（{}，累计）
Ação #{}|Action #{}|措施 #{}
Ação atualizada.|Action updated.|措施已更新。
Ação definitiva|Permanent action|永久措施
BARCODE, peça, defeito ou responsável|BARCODE, part, defect or owner|条码、零件、缺陷或责任人
Cadastrar e abrir|Register and open|登记并打开
Campo|Field|字段
Carro 3D|3D car|3D车辆
Catálogo usado no lançamento de defeitos. Desativar tira o tipo da lista sem apagar o histórico.|Catalog used when recording defects. Deactivating removes the type from the list without deleting history.|录入缺陷时使用的目录。停用会将该类型从列表中移除，但不会删除历史记录。
Comentar|Comment|评论
Concluídas no prazo|Completed on time|按期完成
Contenção|Containment|围堵措施
Criticidade|Severity|严重程度
Defeito lançado.|Defect recorded.|缺陷已录入。
Defeitos|Defects|缺陷
Descrição|Description|描述
Digite o código do veículo|Enter the vehicle code|输入车辆代码
Erro|Error|错误
Escrever um comentário|Write a comment|写评论
Este navegador não converte para WEBP.|This browser cannot convert to WEBP.|此浏览器无法转换为WEBP。
Fale a peça e o defeito (ex.: "risco na porta dianteira esquerda"); diga "próximo defeito" entre um e outro. O áudio é transcrito neste computador e não é guardado.|Say the part and the defect (e.g. "scratch on the left front door"); say "next defect" between one and the other. The audio is transcribed on this computer and is not stored.|说出零件和缺陷（例如“左前门划痕”）；两个缺陷之间说“下一个缺陷”。音频在本机转写，不会保存。
Fale a peça e o defeito; diga "próximo defeito" entre um e outro. O áudio é transcrito neste computador e não é guardado.|Say the part and the defect; say "next defect" between one and the other. The audio is transcribed on this computer and is not stored.|说出零件和缺陷；两个缺陷之间说“下一个缺陷”。音频在本机转写，不会保存。
Fase|Phase|阶段
Fase {}|Phase {}|阶段 {}
Fecha sozinha em {} às 16h|Closes automatically on {} at 4 pm|将于 {} 下午4点自动关闭
Filtrar lista|Filter list|筛选列表
Gravando…|Recording…|录音中…
Gravando… {} s (toque em Parar quando terminar)|Recording… {} s (tap Stop when done)|录音中… {} 秒（完成后点击停止）
Gravar defeitos falados|Record spoken defects|录制口述缺陷
Histórico ({})|History ({})|历史（{}）
Idioma dos textos digitados|Language of typed texts|录入文字的语言
Não completados ({}): a auditoria foi fechada antes de completar.|Not completed ({}): the audit was closed before completing.|未完成（{}）：审核在完成前已关闭。
Não entendi nenhum defeito. Fale mais perto do microfone e tente de novo.|No defect was understood. Speak closer to the microphone and try again.|未识别出任何缺陷。请靠近麦克风再试一次。
Não foi possível gravar.|Could not record.|无法录音。
Operação|Operation|操作
Ordem alterada.|Order changed.|顺序已更改。
Para completar ({})|To complete ({})|待完成（{}）
Parar e transcrever|Stop and transcribe|停止并转写
Parte do BARCODE ou VIN|Part of the BARCODE or VIN|条码或VIN的一部分
Peça / defeito|Part / defect|零件 / 缺陷
Peça não reconhecida|Part not recognized|未识别零件
Peça: {}|Part: {}|零件：{}
Tipo: {}|Type: {}|类型：{}
Plano de Ação|Action plan|行动计划
Pontos e limites|Points and limits|测点与限值
Pontuação|Score|分值
Problema|Problem|问题
Registrar|Record|登记
Relatório de auditoria final|Final audit report|最终审核报告
Remedição|Re-measurement|重新测量
Resultado|Result|结果
Resultados, tendências e pontos de atenção da qualidade.|Results, trends and quality watch points.|质量结果、趋势和关注点。
Salvar tetos|Save ceilings|保存上限
Sem classe|No class|无分类
Sem conexão com o servidor.|No connection to the server.|无法连接服务器。
Sem medições lançadas.|No measurements recorded.|未录入测量。
Situação|Status|状态
Testes técnicos|Technical tests|技术测试
Tipo não reconhecido|Type not recognized|未识别类型
Todo defeito exige foto. Defeitos de {} pontos ou mais viram ação no plano quando a auditoria é fechada.|Every defect requires a photo. Defects of {} points or more become actions in the plan when the audit is closed.|每个缺陷都必须拍照。{}分及以上的缺陷在审核关闭时转为行动计划中的措施。
Toque dentro da peça destacada, ou cancele para escolher outra.|Tap inside the highlighted part, or cancel to choose another.|请点击高亮的零件内部，或取消后选择其他零件。
Toque na peça do carro onde está o defeito (ou use o formulário abaixo).|Tap the part of the car where the defect is (or use the form below).|请点击车上有缺陷的零件（或使用下方表单）。
Toque na peça do carro onde está o defeito.|Tap the part of the car where the defect is.|请点击车上有缺陷的零件。
Peça {}: toque no carro onde está o defeito.|Part {}: tap the car where the defect is.|零件 {}：请点击车上缺陷所在位置。
Transcrevendo neste computador…|Transcribing on this computer…|正在本机转写…
Tudo o que muda o cálculo fica aqui, com histórico de alteração.|Everything that changes the calculation is here, with change history.|所有影响计算的内容都在这里，并保留变更历史。
Veículo|Vehicle|车辆
Veículo não encontrado. Informe os dados para abrir a auditoria dele.|Vehicle not found. Enter its data to open its audit.|未找到车辆。请填写其信息以开启审核。
Veículos auditados|Vehicles audited|已审核车辆
Voltar|Back|返回
{} defeito(s) falado(s) a completar|{} spoken defect(s) to complete|{}个口述缺陷待完成
{} defeito(s) falado(s) para completar.|{} spoken defect(s) to complete.|{}个口述缺陷待完成。
{} defeitos no período|{} defects in the period|期间共{}个缺陷
{} têm ponto marcado no carro. Toque num ponto para ver o defeito.|{} have a point marked on the car. Tap a point to see the defect.|{}个已在车上标记位置。点击标记点查看缺陷。
{} pts · nota {}|{} pts · rating {}|{}分 · 评分{}
{} valores|{} values|{}个值
aprovação {}|pass rate {}|合格率{}
{} fora do limite|{} out of limit|{}个超限
VIN {}|VIN {}|VIN {}
VIN não informado|VIN not provided|未提供VIN
cor {}|color {}|颜色{}
Reaberta (não cria ações novas)|Reopened (creates no new actions)|已重新打开（不再新建措施）
sem dado|no data|无数据
a confirmar|to be confirmed|待确认
exemplo|example|示例
atrasada|overdue|逾期
inativo|inactive|停用
{} (inativo)|{} (inactive)|{}（停用）
{} (inativa)|{} (inactive)|{}（停用）
… e mais {}|… and {} more|…另有{}项
— problemas encontrados e criticidade|— problems found and severity|—— 发现的问题及严重程度
sem limite|no limit|无限值
Aprovação técnica|Technical pass rate|技术合格率
/ Veículo|/ Vehicle|/ 车辆
/ Testes técnicos|/ Technical tests|/ 技术测试
trocar peça no carro|change part on the car|在车上更换零件
(opcional; sem texto, vale o tipo)|(optional; without text, the type is used)|（选填；不填则使用缺陷类型）
Parte dos limites é exemplo provisório. Substitua pela especificação oficial.|Some of the limits are provisional examples. Replace them with the official specification.|部分限值为临时示例，请替换为正式规范。
mín {}|min {}|最小 {}
máx {}|max {}|最大 {}
{} (exemplo)|{} (example)|{}（示例）
Jan/{n}|Jan/{}|1月/{}
Fev/{n}|Feb/{}|2月/{}
Mar/{n}|Mar/{}|3月/{}
Abr/{n}|Apr/{}|4月/{}
Mai/{n}|May/{}|5月/{}
Jun/{n}|Jun/{}|6月/{}
Jul/{n}|Jul/{}|7月/{}
Ago/{n}|Aug/{}|8月/{}
Set/{n}|Sep/{}|9月/{}
Out/{n}|Oct/{}|10月/{}
Nov/{n}|Nov/{}|11月/{}
Dez/{n}|Dec/{}|12月/{}
Nota = teto da fase do veículo ({}) ÷ score × 100, limitada a 100. Faixas: 100 · 80 a 99 · 50 a 79 · abaixo de 50.|Rating = vehicle phase ceiling ({}) ÷ score × 100, capped at 100. Bands: 100 · 80 to 99 · 50 to 79 · below 50.|评分 = 车辆阶段上限（{}）÷ 扣分 × 100，最高为100。区间：100 · 80至99 · 50至79 · 50以下。
Sem ações.|No actions.|无措施。
Teto de pontos de demérito por veículo, por fase|Demerit points ceiling per vehicle, by phase|各阶段每车扣分上限
Teto de score por departamento em cada fase. Teto do veículo: {}. Tipo externo = projeto ou fornecedor.|Score ceiling per department in each phase. Vehicle ceiling: {}. External type = project or supplier.|各阶段每个部门的扣分上限。整车上限：{}。外部类型 = 项目或供应商。
O número da peça é a região mais a sequência (Bateria = 1.1) e define a ordem automática dos defeitos da auditoria.|The part number is the region plus the sequence (Battery = 1.1) and sets the automatic order of the audit defects.|零件编号由区域加序号组成（电池 = 1.1），并决定审核缺陷的自动排序。
Para-lama LH|Fender LH|左前翼子板
Para-lama RH|Fender RH|右前翼子板
Habitáculo Passageiro RR LH|Passenger compartment RR LH|左后乘员舱
Habitáculo Passageiro RR RH|Passenger compartment RR RH|右后乘员舱
Habitáculo Passageiro FR RH|Passenger compartment FR RH|右前乘员舱
(gerado; dá para editar na tabela)|(generated; you can edit it in the table)|（自动生成；可在表格中编辑）
Alterar um limite cria uma nova versão a partir de hoje; medições já feitas mantêm o limite da época.|Changing a limit creates a new version from today; measurements already taken keep the limit of the time.|修改限值会自今日起生成新版本；已完成的测量沿用当时的限值。
Salvar limite|Save limit|保存限值
Nenhuma alteração registrada.|No changes recorded.|暂无变更记录。
Fechada|Closed|已关闭
Fechadas|Closed|已关闭
Abertas|Open|未关闭
Só atrasadas|Overdue only|仅逾期
Anexos (imagem, PDF, Excel ou Word, até 10 MB)|Attachments (image, PDF, Excel or Word, up to 10 MB)|附件（图片、PDF、Excel或Word，最大10 MB）
fase {}|phase {}|阶段{}
FAI-{n} de {}|FAI-{} of {}|FAI-{}，日期 {}
Medições técnicas: pontos fora do limite (último lançamento)|Technical measurements: points out of limit (last record)|技术测量：超限测点（最近一次录入）
Nenhum arquivo.|No files.|暂无文件。
Nenhum veículo encontrado.|No vehicle found.|未找到车辆。
Nenhuma ação encontrada. As ações nascem ao fechar uma auditoria com defeitos de pontuação alta.|No actions found. Actions are created when an audit with high-score defects is closed.|未找到措施。关闭含高分缺陷的审核时会生成措施。
Reordenar|Reorder|重新排序
Sem marcar no carro|Without marking on the car|不在车上标记
`;
