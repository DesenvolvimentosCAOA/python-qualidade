/* Utilitários globais das telas (cópia única), carregado no <head> do base.html antes de qualquer script de tela.
   QAPP.esc: texto seguro para montar HTML; null e undefined viram ''. */
(function () {
  'use strict';
  const MAPA = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  window.QAPP = window.QAPP || {};
  window.QAPP.esc = function (v) {
    return String(v == null ? '' : v).replace(/[&<>"']/g, (c) => MAPA[c]);
  };
}());
