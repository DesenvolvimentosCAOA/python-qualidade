# Entrega progressiva de evidencias

## Alteracoes

- Galerias de reclamacoes enviadas (SQE/Logistica) e pendencias SQE usam
  `static/js/evidence_media.js`. Paginas que reutilizam esses templates tambem
  recebem o carregamento progressivo.
- Imagens recebem a URL somente quando proximas da area visivel, com limite
  de duas requisicoes simultaneas por pagina. Videos nao carregam metadados
  antecipadamente: a origem e atribuida ao clicar em Reproduzir.
- Iniciar outro video libera o anterior. Ocultar a galeria/aba, remover o modal
  ou sair da pagina cancela imagens pendentes e libera videos. URLs blob de
  imagens sao revogadas quando os elementos sao removidos.
- Respostas de detalhes obsoletas sao ignoradas/canceladas ao trocar registros
  ou fechar o modal nos fluxos ajustados.
- As rotas de arquivos continuam exigindo login e acesso ao registro antes de
  qualquer resposta, inclusive revalidacao de cache e Range. A entrega usa
  streaming do Werkzeug, cache privado com revalidacao, ETag, Last-Modified,
  HEAD e Range. Arquivos de conteudo ativo/desconhecido sao anexos, nao HTML
  executavel na origem do QAPP. Traversal e caminhos fora da pasta sao recusados.
- Requisicoes individuais de midia nao atualizam presenca online e nao
  executam inicializacao de esquema de reclamacoes. Autorizacao e consulta
  do registro permanecem ativas.

Nenhum registro ou arquivo existente precisa ser migrado. Nao ha thumbnails
geradas durante uma requisicao, recodificacao de videos ou alteracao de uploads.
Reinicie o servico e recarregue a pagina; os scripts alterados usam versao na URL.

## Validacao

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_evidence_media.py
node tests/evidence_media.browser.cjs <caminho-do-modulo-playwright>
```

Os testes de rotas usam arquivos ficticios e substituem a consulta de registros;
nao acessam os bancos operacionais. O teste de navegador abre um servidor
efemero local e Chrome headless, verifica desktop/mobile, limite de concorrencia,
ausencia de preload de videos e cancelamento. O servidor e navegador sao fechados
ao terminar. O video ficticio valida o inicio da requisicao, nao codecs reais.

## Limites operacionais

O limite e por pagina, nao global para todos os usuarios. Arquivos originais
continuam passando pelo Waitress; muitos usuarios reproduzindo videos grandes
simultaneamente ainda consomem recursos. Nao foram aumentadas threads para
esconder o problema. Para escala maior, considere proxy com entrega interna de
arquivos apos autorizacao do QAPP; nunca exponha a pasta de evidencias publicamente.
Downloads ZIP continuam explicitos e nao sao disparados ao abrir a galeria.
Nao foi realizado teste de carga no servidor de producao.
