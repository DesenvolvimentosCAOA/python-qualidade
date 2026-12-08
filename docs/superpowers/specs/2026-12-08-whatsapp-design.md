# Design: WhatsApp em Configurações (08/12/2026)

**Pedido:** novo sistema Configurações (só administrador) com conexão WhatsApp, fluxos de resposta e tela de
respostas automáticas, intervalo de 4 s e máximo de 8 mensagens/min; desenvolvimento em Node; pacote offline.

**Decisões do usuário:** conexão por QR Code com Baileys (não oficial); novo sistema "Configurações" no grupo
Sistema; notificações + respostas; ponte funciona junto com o servidor — no servidor de testes envia só para
administradores, em produção segue a configuração real; telefone em campo novo do usuário; cada notificação vai
para "todos com número" ou usuários específicos; quem conversa com os fluxos também é configurado pelo admin;
eventos de notificação serão criados depois (documentar como).

**Abordagens consideradas:** (1) ponte Node filha do run.py + regras no Flask — **escolhida**; (2) serviço Windows
separado — contraria "funcionar junto com o servidor" e exige outra instalação/ACL; (3) lógica dos fluxos no Node —
duplicaria autorização e dados fora das camadas do QAPP.

**Desenho:** ver [docs/whatsapp.md](../../whatsapp.md). Chamadas do builder: limite 4 s/8 por min aplicado a todo
envio (não só respostas); fluxo por gatilho exato; sessão expira (padrão 30 min); números desconhecidos ignorados;
dados no bind `core` (sem bind novo); Flask lê a caixa de entrada da ponte a cada 2 s (evita webhook HTTPS com
certificado autoassinado).

## Revisão 1 (08/12/2026): fluxos por evento do app + fluxograma

**Pedido:** criar fluxos a partir de informações do app (ex.: auditoria fechada) e vê-los como fluxogramas que
mostrem respostas e caminho. **Decisões do usuário:** há fluxos informativos e fluxos com respostas/avaliações a
fundo; destinatários por fluxo = envolvidos do evento e/ou usuários fixos; edição por formulário + fluxograma
automático (sem editor de arrastar). **Calls do builder:** etapas Informativa/Menu/Pergunta; respostas gravadas em
`wa_execucoes` sem alterar outros módulos; conversa iniciada por evento segue mesmo fora de "Quem pode conversar";
evento `auditoria_fechada` disparado após commit no fechamento manual e automático, em segundo plano.
