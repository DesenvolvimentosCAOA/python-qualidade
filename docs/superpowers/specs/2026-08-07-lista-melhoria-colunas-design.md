# Lista Mestra de Melhoria: colunas visíveis

## Objetivo

Reorganizar a tabela e a exportação XLSX de `/sqe/administrativo/lista_melhoria` sem alterar o schema, os filtros por marca, a importação ou a edição dos registros.

## Comportamento

- A coluna `Status Melhoria` será apresentada com o rótulo `Status`.
- `Status` ocupará a posição atual da coluna `Marca`, imediatamente após `BQR`.
- `Marca` permanecerá disponível internamente, mas não será exibida na tabela nem exportada no XLSX.
- `Origem` permanecerá disponível internamente, mas não será exibida na tabela nem exportada no XLSX.
- `Causa Raiz` ficará imediatamente depois de `Resposta Email` e antes de `Ações Contenção`.
- A alteração será exclusiva da Lista Mestra de Melhoria; a Lista Mestra de Reposição não será modificada.

## Ordem visível

1. BQR
2. Status
3. Tipo
4. Part Number
5. Part Name
6. Lote
7. Data
8. Qtde
9. Data Email
10. Resposta Email
11. Causa Raiz
12. Ações Contenção
13. Ações Definitivas
14. Observações
15. BreakPoint

## Implementação

- Usar metadados de visibilidade nos campos para separar dados internos de colunas apresentadas.
- Aplicar a mesma regra de visibilidade na montagem da tabela e na exportação XLSX.
- Manter `Marca` no payload e nas consultas, pois ela define o escopo da lista ativa.
- Não adicionar migração ou alterar registros existentes.

## Validação

- Teste automatizado da ordem e dos rótulos das colunas visíveis de melhoria.
- Teste automatizado garantindo que `Marca` e `Origem` não sejam exportadas.
- Teste de regressão garantindo que a configuração de reposição permaneça inalterada.
- Verificação de sintaxe e execução dos testes relacionados à Lista Mestra.
