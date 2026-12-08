# Mídia e evidências (fotos, vídeos, arquivos)

O banco guarda **só o nome** (ou o caminho relativo) dos arquivos; o binário fica em disco. Existem **famílias de mídia** com
endereçamento diferente. A principal (evidências de BQR) **não grava nada no banco**: o endereço é calculado a partir do BQR.

| Família | Onde é gravada | Como é achada | Banco guarda? |
|---|---|---|---|
| Evidências de BQR (SQE) | `D:\Evidências\SQE\{REPOSICAO\|MELHORIA\|SUBPARTE}\<BQR>\` | pasta do BQR + prefixo do nome | **Não** |
| Evidências de BQR (Logística) | `D:\Evidências\LOG\…\<BQR>\` | idem | Não |
| Nacionais (Controle) | reaproveita a pasta SQE | idem | Não |
| Fotos do Salvage | `D:\Salvage\Registros de Peças\<ID SVG>\` | nome gravado na tabela | **Sim** (só o nome) |
| Fotos de subcomponente | `D:\Cadastros\Componente\<Marca>\<sub_number>.<ext>` | marca + `sub_number` | Não |
| Ativos operacionais (IT e vídeo de reparo) | `SQE_OPERATIONAL_ASSET_ROOT` (padrão `D:\Arquivo\Registro de Atividades\{IT,VIDEO}`) | `id` em `sqe_operational_assets` | **Sim** (`relative_path`) |
| Fotos de defeito e anexos da Auditoria | `instance\audit_veicular_fotos` (`QAPP_AUDIT_PHOTO_DIR`) | tabelas `audit_veicular` | Sim |
| Anexos de chamados | `instance\chamados_anexos` (`QAPP_CHAMADOS_ANEXOS_DIR`) | `bd_chamados_anexos` | Sim |

A base `D:\` muda com `QAPP_DATA_DIR`; cada pasta tem variável própria que vale acima da base
([instalacao_e_ambientes.md](instalacao_e_ambientes.md)). **Homologação nunca aponta para a mídia de produção.**

## 1. Evidências de BQR (fluxo principal)

**Endereçamento.** `_resolve_evidence_target_dir(bqr, tipo)` = pasta base / subpasta do tipo / BQR higienizado para nome de
pasta do Windows. O vínculo registro↔arquivos é o **texto do BQR**: se ele mudar, a pasta antiga fica órfã.

**Nome do arquivo:** `{prefixo}-{slug-do-bqr}[-N].{ext}` (nunca sobrescreve; escolhe o `-N` livre). O prefixo define o grupo:

| Prefixo | Grupo |
|---|---|
| `lote` | Lote |
| `label` | Etiquetas (não existe para Subparte) |
| `pecaok` | Peça OK |
| `pecang` | Peça NG |
| `evidence` | Evidências gerais (em Subparte vira `sp`) |

A listagem **deduz o grupo pelo prefixo** (não há tabela de arquivos): renomear fora do padrão faz cair em "outros".
Novo grupo exige novo prefixo em `EVIDENCE_GROUP_META`/`EVIDENCE_PREFIX_TO_GROUP` e novo campo no upload.

**Envio.** Tela ID (`static/js/sqe/reclamacao/id.js`): o navegador comprime antes (imagens > 350 KB → máx. 2200 px, JPEG 0,78;
vídeos > 2 MB → máx. 1280 px, 24 fps, ~1,2 Mbps, até 180 s) e envia por `XMLHttpRequest` a
`POST /sqe/reclamacoes/id/evidencias/upload` (antes, `…/evidencias/create-folder`). O servidor aceita só `image/*` e
`video/*`; imagens ficam como vieram; **vídeos são convertidos para MP4 com FFmpeg** (timeout 300 s) e, se o FFmpeg
faltar ou falhar, ficam como estão. O registro (`id_ckd`) nasce em outra chamada; a ligação é só o BQR. Envio posterior:
em Reclamações Enviadas (dono do registro) e, para pendências, só com pendência **ABERTA**. A Logística tem o espelho.

**Entrega.** A URL nunca expõe o caminho: `/sqe/reclamacoes/enviadas/<source>/<rid>/evidencias/<arquivo>`. O servidor recalcula
a pasta pelo BQR do registro, exige login **e** que o registro seja visível ao perfil, e responde com
`evidence_media.send_evidence`: recusa nomes com `\`, `..` ou subpastas, confere que o arquivo está dentro da pasta, entrega
imagem/vídeo *inline* (jpeg, png, gif, webp, avif, bmp, mp4, webm, ogg, quicktime) e o resto como download, com `nosniff`,
suporte a **Range**/`ETag`/`HEAD`/`304` e `Cache-Control: private, no-cache`. A rota **autoriza o registro antes** de entregar.
Downloads em ZIP: `…/download-evidence-zip`, `videos-zip` dos relatórios e
`/nacionais/controle/registros-bqr/<bqr>/evidencias.zip`. Requisições de mídia não atualizam presença nem iniciam schema.

**Carregamento no navegador** (`static/js/evidence_media.js`): o HTML traz `data-evidence-src`; imagens baixam só perto da
área visível (`IntersectionObserver`, margem 80 px) e **no máximo 2 por vez**; vídeos só recebem `src` ao clicar em
Reproduzir (`preload="none"`); ao sair da tela, ocultar a aba ou fechar o modal, as requisições são abortadas, vídeos são
liberados e URLs `blob:` revogadas. Isso evita que muitas mídias consumam todas as threads do servidor. Para exibir mídia
numa tela nova, emita `data-evidence-src="<url>"` e carregue esse script.

## 2. Salvage
`_validated_image` confere tamanho (≤ 10 MB), abre com Pillow (HEIC via `pillow_heif`) e **converte para JPEG** (qualidade 78,
lado máx. 2200 px). Grava `{QAPP_SALVAGE_PHOTO_DIR}\<ID>\{id}etiqueta.jpg` e `{id}peça.jpg`; guarda o nome na tabela. A criação
roda em `BEGIN IMMEDIATE`; falha apaga os arquivos já salvos. Entrega: `GET /salvage/registros/ids/<id>/foto/<tipo>` (login +
acesso). Excluir arquivo valida o caminho e nunca atinge fotos de outro ID.

## 3. Subcomponentes
`_save_photo_file` grava em `{QAPP_SUBPART_PHOTO_DIR}\<Chery|Changan|Hyundai>\<sub_number>.<ext>` e **substitui** qualquer foto
anterior de mesmo nome-base; sem conversão. Entrega: `GET /sqe/sub-partes/foto?marca=…&sub_number=…` (`send_file`, sem Range). Excluir
um cadastro move a foto para `…\_excluidos\<Marca>` e registra em `bd_subpartes_exclusoes`.

## 4. Ativos operacionais (IT e vídeo de reparo)
Tipos `it` (xlsx/xls/xlsm/pptx/ppt → `\IT`) e `video_rep` (mp4/mov/webm/avi/mkv/m4v/3gp → `\VIDEO`); nome
`<tipo>_<12 hex>_<slug>.<ext>`; metadados em `sqe_operational_assets` (`relative_path` relativo à raiz: trocar a raiz não quebra o
banco, desde que a árvore seja copiada). Pré-visualização de Office em PDF usa **LibreOffice** (`LIBREOFFICE_PATH`, timeout 90 s).

## 5. O que acontece na prática

| Situação | Efeito |
|---|---|
| Migrar banco sem copiar `D:\Evidências`, `D:\Salvage`, `D:\Cadastros`, `D:\Arquivo` | Registros existem, mídia some (404) |
| **Renumerar um BQR** | Pasta e prefixos antigos ficam desligados: renomeie a pasta **e** os arquivos para o novo BQR |
| Apagar um registro | A pasta de evidências **não** é apagada (fica órfã) |
| Servidor sem FFmpeg | Vídeos entram sem conversão (maiores, formatos variados) |
| Dois uploads de mesmo nome | `-N` (exceto subcomponente, que sobrescreve) |
| Disco `D:` indisponível | Detalhe de Nacionais responde 503; outras telas mostram vazio/404 |
| Vídeos grandes | Limitados por `QAPP_MAX_UPLOAD_MB` (padrão 1024; igual no IIS), timeout do FFmpeg e threads do servidor |
| Restaurar backup de banco antigo | BQRs reemitidos podem apontar para pastas de outro registro |
