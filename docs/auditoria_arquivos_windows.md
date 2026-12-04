# Auditoria de arquivos no Windows (preparado em 25/11/2026, NÃO executado)

Complementa a tela **Usuários › Gestão › Auditoria** do QAPP. A tela registra o que acontece *pelo navegador*.
Este roteiro registra quem mexe nos arquivos **direto no servidor**: Explorer, Área de Trabalho Remota ou
compartilhamentos `C$`/`D$`.

## Por que é necessário (situação verificada em 25/11/2026)

- Em `C:\QAPP` (código e bancos), `D:\Evidências`, `D:\Salvage` e `D:\Cadastros`, o grupo
  **Usuários autenticados** tem permissão de **Modificar**.
- Pela rede há só os compartilhamentos administrativos (`C$`, `D$`, restritos a administradores:
  `CAOA\Domain Admins` e as contas locais `Administrador` e `caoa`).
- A Área de Trabalho Remota está liberada para `CAOA\henrique.marques` e para os administradores.
- Em `C:\QAPP` existem 3 permissões de Modificar para contas que aparecem só como SID (contas excluídas ou de
  outro domínio). A TI deve identificar ou remover.

## O que os scripts fazem

| Script | Função |
|---|---|
| `scripts/auditoria_windows/habilitar_auditoria_arquivos.ps1` | Liga a política "Sistema de Arquivos", aumenta o Log de Segurança para 1 GB e acrescenta regras de auditoria (SACL) nas pastas |
| `scripts/auditoria_windows/consultar_auditoria_arquivos.ps1` | Lista quem leu, gravou, apagou ou mudou permissão, com filtros e exportação CSV |
| `scripts/auditoria_windows/desabilitar_auditoria_arquivos.ps1` | Retorno: remove as regras e devolve a política e o tamanho do log ao estado anterior |

- **Pastas de dados** (`C:\QAPP\dbfiles`, `instance`, `config`, `D:\Evidências`, `D:\Salvage`, `D:\Cadastros`,
  `D:\Arquivo`, `D:\Backup_QAPP`): auditam **leitura/cópia**, gravação, exclusão e mudança de permissão.
- **Pasta do código** (`C:\QAPP`): audita só gravação, exclusão e permissão. Auditar leitura de `.venv` e
  `node_modules` só geraria ruído.
- **Só pessoas são auditadas**: logon interativo (local e Área de Trabalho Remota) e rede. O serviço do QAPP roda
  como LocalSystem em logon de serviço, fica fora dessas identidades e por isso não enche o log.
- **Nenhuma permissão de acesso é alterada.** Os scripts acrescentam apenas regras de auditoria.

## Como ativar

1. Abrir o PowerShell **como Administrador** no servidor.
2. Se a política de execução bloquear scripts, liberar só para esta janela:
   `Set-ExecutionPolicy -Scope Process Bypass`.
3. Executar:
   ```powershell
   cd C:\QAPP\scripts\auditoria_windows
   .\habilitar_auditoria_arquivos.ps1
   ```
4. Conferir se a política ficou ativa: `auditpol /get /subcategory:{0CCE921D-69AE-11D9-BED3-505054503030}`
   deve mostrar sucesso e falha.
5. **Conferir de novo depois de 2 horas.** Se o domínio aplicar uma política de auditoria por GPO, ela pode
   sobrescrever a configuração local. Nesse caso, a TI precisa ativar
   *Configuração Avançada de Política de Auditoria › Acesso a Objetos › Auditar Sistema de Arquivos* na GPO
   desta máquina. As regras das pastas continuam valendo.

## Como consultar

No PowerShell como Administrador:

```powershell
cd C:\QAPP\scripts\auditoria_windows
.\consultar_auditoria_arquivos.ps1 -Dias 7                       # tudo dos últimos 7 dias
.\consultar_auditoria_arquivos.ps1 -Dias 30 -SomenteAlteracoes   # só gravação, exclusão e permissão
.\consultar_auditoria_arquivos.ps1 -Dias 30 -Caminho dbfiles     # só os bancos
.\consultar_auditoria_arquivos.ps1 -Dias 30 -Usuario fulano -Csv D:\Backup_QAPP\auditoria_arquivos.csv
```

A coluna **Ação** traz o tipo de acesso: Leitura/cópia, Gravação, Exclusão ou Mudança de permissão.
**Programa** mostra o executável usado (ex.: `explorer.exe` para quem copiou pelo Explorer).

## Retenção

- O Log de Segurança fica com 1 GB e é **circular**: ao encher, os eventos mais antigos são sobrescritos. Com a
  auditoria restrita a pessoas, isso deve cobrir meses, mas depende do uso.
- Para guardar por mais tempo, exportar periodicamente com `-Csv`. Isso pode virar tarefa agendada depois, com
  autorização.

## Retorno

```powershell
cd C:\QAPP\scripts\auditoria_windows
.\desabilitar_auditoria_arquivos.ps1
```

Remove as regras das pastas e restaura a política e o tamanho do log registrados em `estado_anterior.txt`.
Eventos já gravados não são apagados.

## Limitações

- Leitura não diferencia "abrir" de "copiar": quem abre um arquivo também pode copiá-lo. O registro mostra quem
  e quando.
- Administradores conseguem limpar o Log de Segurança, mas isso gera o evento 1102 ("log limpo"), que também
  fica registrado.
- Para **impedir** o acesso, e não só registrá-lo, o passo seguinte é remover o "Modificar" de
  *Usuários autenticados* dessas pastas. Isso deve ser combinado com a TI.
