# Certificado HTTPS

Código: `app/services/https_local.py`; scripts: `scripts/instalar_certificado_qapp.ps1`.

## 1. Três formas de ter HTTPS

| Modo | Quem termina o TLS | Certificado | Quando usar |
|---|---|---|---|
| **A. Autoassinado pelo QAPP** (padrão) | cheroot dentro do `run.py` | gerado sozinho em `instance/certs/` | Funciona sem TI; cada PC precisa confiar nele |
| **B. Certificado da TI** | cheroot dentro do `run.py` | arquivo em `instance/certs/ti/` | Rede com CA corporativa: sem alertas |
| **C. IIS + ARR** | IIS (443) | instalado no IIS (`LocalMachine\My`) | Quando a TI quer o IIS na frente; o QAPP fica em HTTP local |

O modo é escolhido pelo ambiente, sem configuração extra: se existir certificado válido em `instance/certs/ti/`, vale o B;
senão, o A. O modo C liga-se com `QAPP_BEHIND_PROXY=1` (seção 6).

## 2. Modo A: certificado autoassinado

### O que é gerado
- Arquivos `instance/certs/qapp.crt` (pode ser distribuído) e `instance/certs/qapp.key` (**privado: nunca copie, envie ou
  versione**; `*.key`, `*.pem`, `*.pfx` estão no `.gitignore`).
- RSA 2048, SHA-256, validade **825 dias**, `ExtendedKeyUsage = serverAuth`.
- `Subject`/`Issuer` iguais (autoassinado). `SubjectAlternativeName` com:
  - o apelido `QAPP_NOME` (se houver), o nome da máquina, o FQDN e `localhost`;
  - os IPs `127.0.0.1`, o IP que o QAPP anuncia (`app/services/rede.py`) e os IPv4 do nome da máquina.

### Quando é refeito
No início do QAPP, o certificado existente é **reaproveitado** se: (1) todos os nomes atuais estão nele, (2) o IP anunciado
está nele e (3) faltam mais de 30 dias para vencer. Caso contrário gera-se um **novo par de chaves** e sobrescreve-se
`qapp.crt`/`qapp.key`.

> Consequência: **trocar o IP do servidor, renomear a máquina ou chegar perto do vencimento gera um certificado novo**, e
> todo PC que havia instalado o anterior volta a mostrar alerta até instalar o novo `.crt` (seção 3). Prefira que os
> usuários acessem pelo **nome** do servidor (e mantenha o nome); o nome vale para qualquer IP *já presente no certificado*, mas
> um IP novo exige certificado novo.
> Arquivos `qapp-<ip>.crt/.key` que apareçam em `instance/certs/` são sobras de versões antigas e **não são usados**.

### Gerar sem subir o servidor
```powershell
cd C:\QAPP
.\scripts\instalar_certificado_qapp.ps1 -SomenteGerar       # gera (ou confirma) e mostra o caminho do .crt
```

## 3. Instalar como confiável (modo A)

**No servidor** (PowerShell como Administrador):
```powershell
cd C:\QAPP
.\scripts\instalar_certificado_qapp.ps1
```
O script gera o certificado se faltar e o importa em `Cert:\LocalMachine\Root` (Autoridades de Certificação Raiz
Confiáveis). Feche e abra o navegador.

**Em outro computador**: copie **somente** `instance\certs\qapp.crt` e, como Administrador:
```powershell
.\instalar_certificado_qapp.ps1 -Arquivo .\qapp.crt
```
(o script funciona sozinho com `-Arquivo`, sem o resto do projeto). Para toda a empresa, a TI pode distribuir o `.crt` por
GPO (*Configuração do Computador › Configurações do Windows › Configurações de Segurança › Políticas de Chave Pública ›
Autoridades de Certificação Raiz Confiáveis*).

Firefox usa repositório próprio (ou habilite `security.enterprise_roots.enabled`).

**Remover** (quando trocar o certificado): `certmgr.msc` › Autoridades de Certificação Raiz Confiáveis › Certificados,
procure pelo nome do servidor e exclua o antigo.

## 4. Modo B: certificado fornecido pela TI

Coloque em `instance\certs\ti\` (crie a pasta) **um** destes conjuntos:

| Formato | Arquivos | Senha |
|---|---|---|
| PFX/PKCS#12 | um `.pfx` ou `.p12` | `QAPP_TLS_SENHA`, se tiver |
| PEM/CER + chave | um `.crt`/`.cer`/`.pem` **e** um `.key` (PEM; certificado pode trazer a cadeia) | `QAPP_TLS_SENHA`, se a chave for criptografada |

O QAPP:
1. confere que a chave privada é a do certificado e que ele não está vencido (vencido → ignora e usa o autoassinado);
2. registra aviso se faltam menos de 30 dias (veja a limitação do log abaixo: acompanhe o vencimento pelo calendário);
3. converte para PEM em `instance\certs\ti\convertido\qapp_ti.crt|key` (o cheroot só lê PEM; **os arquivos da TI não são alterados**);
4. usa esse par no HTTPS. Em qualquer erro (senha errada, arquivo corrompido, pasta com formato errado) **sobe com o
   autoassinado**, sem derrubar o serviço (o motivo vai ao log, mas o texto não aparece em `operations.jsonl`).

O certificado da TI precisa cobrir o nome que os usuários digitam (CN/SAN). Para trocar/renovar: substitua os arquivos em
`ti\` e **reinicie o serviço** (o certificado é lido apenas na inicialização). Para voltar ao autoassinado, esvazie a
pasta `ti\` (inclusive `convertido\`) e reinicie.

Para ver qual está em uso: os avisos do QAPP sobre o certificado são mensagens de log comuns, e o formato de
`logs\operations.jsonl` **não grava o texto** das mensagens (só `event: runtime_message`), então não dependa do log.
Use o navegador (cadeado › certificado: emissor e validade), a existência de `instance\certs\ti\convertido\qapp_ti.crt`
(sinal de que o certificado da TI foi lido com sucesso) ou:
```powershell
$c = New-Object Security.Cryptography.X509Certificates.X509Certificate2 'C:\QAPP\instance\certs\qapp.crt'
$c.Subject; $c.NotAfter; $c.DnsNameList
```

## 5. Desenvolvimento e homologação

- **Desenvolvimento** (porta 5000) usa o mesmo certificado, passado ao Flask (`ssl_context`).
- **Homologação isolada** (`scripts/homologate_qapp.py --serve`, porta 5032) sobe em **HTTP, só em `127.0.0.1`**
  (Waitress), sem certificado: é uma cópia para teste na própria máquina.
- O certificado vale por nome/IP, não por porta: serve igualmente a 5000 e 8000.

## 6. Modo C: IIS + ARR (proxy reverso)

```text
navegador ──HTTPS 443──▶ IIS (URL Rewrite + ARR) ──HTTP──▶ Waitress 127.0.0.1:8000 (QAPP)
```

Com `QAPP_BEHIND_PROXY=1` o QAPP: usa Waitress (HTTP) em vez do cheroot, confia em **um** salto de
`X-Forwarded-For/Proto/Host` (`ProxyFix`), marca o cookie de sessão como `Secure` e envia `Strict-Transport-Security`.

> **Nunca** ative `QAPP_BEHIND_PROXY=1` com o Waitress exposto na rede: o cliente poderia forjar o IP (burlando o limite de
> tentativas de login) e se passar por HTTPS.

**Pré-requisitos:** janela combinada; backup verificado; PowerShell como Administrador; instaladores oficiais
*IIS URL Rewrite 2.1* e *Application Request Routing 3.0*; certificado com chave privada em `Cert:\LocalMachine\My`
cobrindo o nome (ou IP, como SAN) que os usuários digitam.

**Passos**
1. Instale URL Rewrite e depois ARR; reabra o Gerenciador do IIS.
2. ARR: servidor › *Application Request Routing Cache* › *Server Proxy Settings* › **Enable proxy**; desmarque *Reverse
   rewrite host in response headers*; *Time-out* 300 s (uploads e exportações grandes).
3. Libere a variável usada pela regra:
   ```powershell
   & "$env:windir\System32\inetsrv\appcmd.exe" set config -section:system.webServer/rewrite/allowedServerVariables /+"[name='HTTP_X_FORWARDED_PROTO']" /commit:apphost
   ```
4. Preserve o Host original (necessário para a checagem de origem/CSRF):
   ```powershell
   & "$env:windir\System32\inetsrv\appcmd.exe" set config -section:system.webServer/proxy /preserveHostHeader:"True" /commit:apphost
   ```
5. Crie o site `QAPP`: pasta física (ex.: `C:\inetpub\qapp`) contendo **só** uma cópia de `deploy\iis\web.config`; binding
   **https 443** com o certificado; opcional binding **http 80** (o `web.config` redireciona para HTTPS).
6. Em `AppEnvironmentExtra` do serviço NSSM, acrescente (preservando as demais): `QAPP_PRODUCTION_HOST=127.0.0.1`,
   `QAPP_BEHIND_PROXY=1` e, se houver mais de um nome de acesso, `QAPP_TRUSTED_ORIGINS=nome1,nome2`. Reinicie o serviço.
7. Firewall: libere TCP 443; a 8000 deixa de ser alcançável pela rede. Atualize favoritos e `QAPP_MONITOR_HOST=127.0.0.1`.

O `web.config` já: redireciona HTTP→HTTPS, faz o proxy para `http://127.0.0.1:8000`, define `X-Forwarded-Proto=https`,
remove `X-Powered-By`/`Server` e libera `maxAllowedContentLength` de 1 GB (igual a `QAPP_MAX_UPLOAD_MB`).

**Validação:** `https://<nome>/login` abre com cadeado; `http://<nome>/` redireciona; login, upload de vídeo grande e
exportação XLSX funcionam; respostas trazem `Strict-Transport-Security` e `Set-Cookie … Secure`; `logs\operations.jsonl`
sem salto de 403/429 (429 para todos = `ProxyFix` inativo, confira `QAPP_BEHIND_PROXY=1`); a porta 8000 não responde a
partir de outra máquina.

**Retorno:** remova `QAPP_PRODUCTION_HOST`, `QAPP_BEHIND_PROXY` (e `QAPP_TRUSTED_ORIGINS`) de `AppEnvironmentExtra`,
reinicie o serviço (volta ao HTTPS direto) e pare/remova o site no IIS. **HSTS:** depois que um navegador recebeu o
cabeçalho (1 ano), ele recusa HTTP para aquele nome; faça o retorno antes de acessarem por HTTPS ou use outro nome.

## 7. Calendário e checklist

| Quando | O quê |
|---|---|
| ~60 dias antes do vencimento | Autoassinado: reinicie em janela combinada (gera novo se faltarem < 30 dias) e redistribua o `.crt`. TI: peça a renovação |
| Mudou IP ou nome do servidor | Reinicie (gera novo) e reinstale o `.crt` nos PCs |
| Alerta de certificado no navegador | Confirme se o `.crt` instalado é o atual (comparar datas/SAN); acesse pelo nome que está no SAN |
| Microfone da Auditoria não abre | Página precisa estar em HTTPS confiável; `Permissions-Policy` já libera `microphone=(self)` |

## 8. Problemas comuns

| Sintoma | Causa provável | Ação |
|---|---|---|
| `ERR_CERT_AUTHORITY_INVALID` | `.crt` não instalado nesse PC, ou foi regerado | Reinstale (seção 3) |
| `ERR_CERT_COMMON_NAME_INVALID` | Acesso por um nome/IP que não está no SAN | Use o nome certo ou gere novo (reinicie; defina `QAPP_NOME`) |
| Servidor não sobe: erro de `cryptography`/`cheroot` | Dependências ausentes no `.venv` | `pip install -r requirements.txt` (ou wheelhouse) |
| Colocou o certificado da TI mas o navegador mostra o autoassinado | Senha errada (`QAPP_TLS_SENHA`), chave não corresponde, venceu ou formato errado; o QAPP cai no autoassinado sem avisar na tela | Confira os arquivos de `ti\` e a senha; teste com `openssl`/`certutil -dump`; reinicie |
| Chrome ignora o `.crt` recém-instalado | Navegador aberto | Feche todas as janelas e reabra |
