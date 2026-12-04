document.addEventListener('DOMContentLoaded', function () {
  const form = document.getElementById('reclamacao-search');
  const result = document.getElementById('reclamacao-result');

  form.addEventListener('submit', function (ev) {
    ev.preventDefault();
    const id = document.getElementById('reclamacao-id').value.trim();
    if (!id) {
      result.innerHTML = '<div class="alert alert-warning">Informe um ID.</div>';
      return;
    }

    const isNumeric = /^[0-9]+$/.test(id);
    const tryExternal = function(externalId){
      return fetch('/api/sqe/reclamacao/' + encodeURIComponent(externalId), { credentials: 'same-origin' })
        .then(r => r.ok ? r.json() : Promise.reject(r));
    };

    const tryNumeric = function(n){
      return fetch('/api/sqe/reclamacao/int/' + encodeURIComponent(n), { credentials: 'same-origin' })
        .then(r => r.ok ? r.json() : Promise.reject(r));
    };

    result.innerHTML = '<div class="spinner-border" role="status"><span class="visually-hidden">Loading...</span></div>';

    const externalIdCandidate = id.match(/^SQE-\d+/i) ? id : 'SQE-' + id;
    tryExternal(externalIdCandidate)
      .then(data => {
        result.innerHTML = '<div class="card"><div class="card-body">' +
          '<h5>' + data.title + '</h5>' +
          '<p><strong>External ID:</strong> ' + data.external_id + '</p>' +
          '<p>' + (data.description || '') + '</p>' +
          '</div></div>';
      })
      .catch(() => {
        if (isNumeric) {
          tryNumeric(id).then(data => {
            result.innerHTML = '<div class="card"><div class="card-body">' +
              '<h5>' + data.title + '</h5>' +
              '<p><strong>External ID:</strong> ' + data.external_id + '</p>' +
              '<p>' + (data.description || '') + '</p>' +
              '</div></div>';
          }).catch(() => {
            result.innerHTML = '<div class="alert alert-danger">Reclamação não encontrada.</div>';
          });
        } else {
          result.innerHTML = '<div class="alert alert-danger">Reclamação não encontrada.</div>';
        }
      });
  });
});
