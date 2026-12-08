# Acessos e notificações

Onde ficam as regras de quem pode ver e fazer o quê, e como o sino de notificações usa essas mesmas regras.

## Onde está centralizado

Tudo mora no banco **core** (`dbfiles/core/app.db`), criado em `app/schema/schema_usuarios.py`, e é lido por um único motor:
`app/access_control.py` (`get_profile_and_permissions` e `user_can_access`). Todas as telas, o menu e o sino usam esse motor.

| Tabela | Regra | Tela de edição (Usuários › Gestão › Acessos) |
|---|---|---|
| `usuarios` | Quem é a pessoa: matrícula, setor, **cargo**, **estações** (várias), turno | Cadastro/edição de usuário |
| `global_acessos` | Páginas liberadas para todos | Aba "Acesso Global" |
| `setor_cargo_acessos` | Páginas por **setor + cargo** | Aba "Setor e cargo" |
| `cargo_acessos` | Páginas por **cargo** | Aba "Cargo" |
| `estacao_acessos` | Páginas por **estação** (quem tem várias soma todas) | Aba "Estação" |
| `usuario_acessos` | Exceções por usuário | Aba "Individual" |
| `usuario_notificacoes_desativadas` | Notificações que o usuário desligou (novo) | Perfil › Notificações |

As camadas **se somam** (a pessoa recebe a união de tudo que as camadas liberam). **Não existe mais nível**: o cadastro tem só
setor, cargo e estações (`app/common/estacoes.py`). Estações de Qualidade QA: BODY, PAINT, TRIM, FAI, PDI, GALPÃO, STAFF.
A estação **ADMINISTRADOR** dá acesso total (substitui o antigo nível administrador; só administrador a concede) e **PENDENTE**
marca o registro público aguardando aprovação (quem aprova define as estações). Usuário "básico" para as regras de Sub-Partes e de
reclamações = quem não tem a regra especial / não tem estação.

**Migração única** (`app/schema/migracao_niveis.py`, marca `niveis_para_estacoes` em `_usuarios_meta`): o acesso que cada pessoa tinha
pelo nível foi copiado para o acesso individual (`usuario_acessos`), `administrador`/`pendente` viraram estação, o texto antigo de
Estação ficou em `usuarios.Estacao_legado` e as tabelas antigas viraram `legado_nivel_acessos` e `legado_setor_nivel_acessos`
(nada foi apagado).

## Catálogo de setores, cargos e estações

- Ficam no banco core (`catalogo_setor`, `catalogo_cargo`, `catalogo_estacao`); a carga inicial é igual às antigas listas do código.
- Editar em **Usuários › Gestão › Catálogo** (somente administrador): adicionar item e ativar/desativar. Setores e cargos só se desativam: item inativo
  deixa de ser oferecido nos formulários, mas continua valendo para quem já o tem. Estações também podem ser **excluídas** (uma ou todas de um setor),
  só se nenhum usuário as tem e não há permissões marcadas para elas em Acessos; senão nada é excluído e o aviso diz qual está em uso.
- Uma estação pertence a um setor (pode estar em mais de um). Vale na hora, sem reiniciar (cópia em memória no processo que salvou;
  com mais de um processo, os outros pegam na próxima inicialização). `ADMINISTRADOR` e `PENDENTE` são reservadas.

## Notificações do sino

- O catálogo único está em `app/services/notificacoes.py` (`CATALOGO`): chave, nome, descrição, página que dá acesso.
- **Quem recebe**: quem tem acesso à página da notificação (qualquer uma das indicadas). Como o acesso à página já é definido por
  global, setor+cargo, cargo, estação e usuário, a notificação segue as mesmas regras. Chamados é por participação no chamado.
  Pedidos de Sub-Partes exigem ainda ser quem atende os pedidos.
- **Desligar**: cada usuário escolhe em Perfil › Notificações (API `GET /api/notificacoes/preferencias` e
  `PUT /api/notificacoes/preferencias/<chave>`). O sino deixa de contar e de mostrar o item desligado.
  Só vale para o próprio usuário; contas sem matrícula numérica (ex.: o usuário técnico `admin`) recebem tudo.
- **Ações da Auditoria** (`auditoria_acoes`): conta as ações não concluídas do setor/estação do usuário ou com a matrícula dele (ver docs/auditoria_veicular.md).
- Para criar uma notificação nova: acrescente uma entrada em `CATALOGO`, a contagem em `montar_navbar` e, se quiser ícone próprio,
  em `itemStyles` de `static/js/base.js`.

## Regras especiais (antes fixas no código)

As decisões que não são "abrir uma página" agora são **regras especiais** da própria matriz: aparecem em Usuários › Acessos
no sistema "Regras especiais" e podem ser liberadas por global, setor+cargo, cargo, estação ou usuário. Catálogo e resolvedor:
`app/common/capacidades.py` (`CAPACIDADES`, `pode(profile, chave)`); o motor de acessos calcula `profile['capacidades']`.

| Regra especial | Onde é usada |
|---|---|
| Pendências: gerir todas (SQE e Logística) | rotas de pendências SQE/Logística e sino |
| Sub-Partes: ver e atender todos os pedidos | `services/sqe/subpartes/base.py` e sino |
| Reclamações enviadas: ver registros de todos | `services/sqe|logistica/reclamacoes/enviadas.py` |
| Reclamações enviadas SQE: ver também as de usuários sem estação | `services/sqe/reclamacoes/enviadas.py` |
| Reclamações SQE: cancelar ID após o relatório | `routes/sqe/reclamacoes/cancelamento.py` |
| IDF pré-fechamento: ações de gestão | `services/nacionais/idf_pre_fechamento.py` |
| Paradas de Linha: excluir registros | `routes/banco_dados/impacto_manufatura/base.py` |
| Auditoria: definir grupo e responsável da ação | `routes/audit_veicular/acoes.py` |

- **Sem padrão no código**: quem manda é só a matriz. Quem já tinha a regra pelo nível a recebeu no acesso individual na migração;
  para novos usuários, conceda por setor+cargo, cargo ou estação.
- **Administrador** (estação ADMINISTRADOR) tem todas. Perfis montados à mão (testes) sem `capacidades` só têm a regra se forem admin.
- Nova regra: acrescente em `CAPACIDADES` e use `pode(profile, chave)`; nunca compare cargo/estação no código.

Continuam só para Administrador, por desenho: Controle de Sistema e ferramentas do Registro Geral, e as proteções de
conta administradora em Usuários.
