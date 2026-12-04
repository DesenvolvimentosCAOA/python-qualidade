# HTTPS do QAPP com IIS + ARR (preparado em 16/11/2026, NÃO executado)

Decisão do usuário: proxy reverso no IIS já instalado. O certificado ainda está **a definir**
(CA corporativa da TI ou autoassinado).

## Desenho

```
navegador ──HTTPS 443──▶ IIS (URL Rewrite + ARR) ──HTTP──▶ Waitress 127.0.0.1:8000 (QAPP)
```

- O QAPP deixa de ouvir no IP da rede e passa a atender só o IIS local.
- O IIS termina o TLS e repassa `X-Forwarded-For`, `X-Forwarded-Proto=https` e o `Host` original.
- Com `QAPP_BEHIND_PROXY=1`, o QAPP:
  - confia em **um** salto desses cabeçalhos (`ProxyFix`);
  - marca o cookie de sessão como `Secure`;
  - envia `Strict-Transport-Security`.

> **Nunca** ative `QAPP_BEHIND_PROXY=1` com o Waitress exposto na rede. O cliente poderia
> forjar o IP (o que burla o limite de tentativas de login) e se passar por HTTPS.

## Situação verificada na máquina (16/11/2026)

- Serviço `W3SVC` (IIS): em execução.
- URL Rewrite: **não instalado**. ARR: **não instalado**.
- Porta 443: livre. Repositório de certificados da máquina (`LocalMachine\My`): vazio.

## Pré-requisitos

1. Janela de manutenção combinada (o QAPP muda de endereço e é reiniciado).
2. Backup verificado (`scripts/run_qapp_backup.ps1`).
3. PowerShell **como Administrador**.
4. Instaladores oficiais da Microsoft, baixados pela TI/administrador:
   - **IIS URL Rewrite 2.1**;
   - **Application Request Routing 3.0**.
5. Certificado com chave privada importado em `Cert:\LocalMachine\My`, cobrindo o nome que os
   usuários vão digitar (ex.: `qapp.empresa.local` ou o IP `172.16.47.139`, como SAN):
   - **CA corporativa:** a TI emite o certificado. Nenhum alerta nos navegadores da empresa.
   - **Autoassinado:** `New-SelfSignedCertificate -DnsName <nome> -CertStoreLocation Cert:\LocalMachine\My`.
     Cada navegador mostra alerta até o certificado ser distribuído como confiável (GPO da TI).

## Passos

1. **Instalar** URL Rewrite e depois ARR. Reabrir o Gerenciador do IIS.
2. **Ativar o proxy do ARR:** Gerenciador do IIS › servidor › *Application Request Routing Cache* ›
   *Server Proxy Settings* › marcar **Enable proxy**. Desmarcar *Reverse rewrite host in response headers*.
   Em *Time-out*, colocar 300 s (uploads e exportações grandes).
3. **Liberar a variável de servidor** usada pela regra:
   ```powershell
   & "$env:windir\System32\inetsrv\appcmd.exe" set config -section:system.webServer/rewrite/allowedServerVariables /+"[name='HTTP_X_FORWARDED_PROTO']" /commit:apphost
   ```
4. **Preservar o Host original** (necessário para a checagem de origem/CSRF do QAPP):
   ```powershell
   & "$env:windir\System32\inetsrv\appcmd.exe" set config -section:system.webServer/proxy /preserveHostHeader:"True" /commit:apphost
   ```
5. **Criar o site** `QAPP` no IIS:
   - pasta física `C:\inetpub\qapp`, com uma cópia de `deploy\iis\web.config` dentro (só o web.config,
     nunca o código ou os bancos);
   - binding **https 443** com o certificado do pré-requisito 5;
   - opcional: binding **http 80**, que o `web.config` redireciona para HTTPS.
6. **Apontar o QAPP para o IIS:** em `AppEnvironmentExtra` do NSSM
   (`HKLM:\SYSTEM\CurrentControlSet\Services\QAPP\Parameters`), acrescentar, preservando as demais entradas:
   - `QAPP_PRODUCTION_HOST=127.0.0.1`
   - `QAPP_BEHIND_PROXY=1`
   - se os usuários acessarem por mais de um nome, `QAPP_TRUSTED_ORIGINS=nome1,nome2`
     (sem `https://`; com porta, se não for a 443).

   Depois, reiniciar o serviço `QAPP`.
7. **Firewall:** liberar a entrada TCP 443. A 8000 deixa de ser alcançável pela rede porque o Waitress
   passa a ouvir só em 127.0.0.1. Se existir regra de entrada para 8000, ela pode ser desativada.
8. **Monitor/atalhos:** atualizar favoritos e links para `https://<nome>/`. O monitor local
   (`QAPP_MONITOR_HOST`) deve apontar para `127.0.0.1`.

## Validação

- `https://<nome>/login` abre com cadeado (CA corporativa) ou com o alerta esperado (autoassinado).
- `http://<nome>/` redireciona para HTTPS, se o binding 80 existir.
- Login, navegação, upload de evidência (vídeo grande) e exportação XLSX funcionam.
- Nos cabeçalhos da resposta aparecem `Strict-Transport-Security` e um `Set-Cookie` com `Secure`.
- `logs/operations.jsonl` não mostra salto de 403 nem de 429 depois da troca.
  Se aparecer 429 para todos, o `ProxyFix` não está ativo e todos chegam como 127.0.0.1:
  conferir `QAPP_BEHIND_PROXY=1`.
- `http://172.16.47.139:8000` não responde mais a partir de outra máquina.

## Retorno

1. Em `AppEnvironmentExtra`, remover `QAPP_PRODUCTION_HOST=127.0.0.1` e `QAPP_BEHIND_PROXY=1`
   (e `QAPP_TRUSTED_ORIGINS`, se tiver sido criado). Reiniciar o serviço `QAPP`.
   O QAPP volta a atender em `http://172.16.47.139:8000` como antes.
2. Parar ou remover o site `QAPP` do IIS. Os módulos URL Rewrite e ARR podem ficar instalados.

## Observações

- O HSTS (`max-age=1 ano`) só é enviado em HTTPS. Depois que um navegador o recebe, ele recusa HTTP
  para aquele nome. Faça o retorno via HTTP **antes** de alguém acessar por HTTPS, ou use outro nome.
- O limite de upload precisa ser igual nos dois lados: `maxAllowedContentLength` no `web.config` e
  `QAPP_MAX_UPLOAD_MB` no QAPP.
