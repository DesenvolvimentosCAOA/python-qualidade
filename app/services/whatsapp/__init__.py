"""Integração WhatsApp (Configurações): ponte Node/Baileys + regras de fluxos, respostas e notificações.

- cliente.py   conversa com a ponte Node local (127.0.0.1 + token)
- runtime.py   inicia/encerra a ponte junto com o servidor (run.py) e processa as mensagens recebidas
- fluxos.py    decide a resposta automática de cada mensagem
- notificar.py API para o resto do sistema enviar notificações (eventos em eventos.py)
- dados.py     leitura/gravação no banco core
Ver docs/whatsapp.md."""
