/* Auxiliares de evidência (foto/vídeo) compartilhados pelas telas de reclamação SQE e Logística (ID e Enviadas).
   Cópia única do que antes estava repetido em cada tela; a compressão em si continua em cada tela (limites próprios). */
(function () {
  'use strict';
  function isDesktopDropEnabled() {
    try {
      return !!(window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches);
    } catch (_) {
      return false;
    }
  }

  function isAcceptedEvidenceFile(file) {
    return !!(file && /^(image|video)\//i.test(String(file.type || '')));
  }

  function canCompressEvidenceImage(file) {
    const type = String(file?.type || '').toLowerCase();
    return ['image/jpeg', 'image/jpg', 'image/png', 'image/webp'].includes(type);
  }

  function canvasToBlob(canvas, mimeType, quality) {
    return new Promise((resolve, reject) => {
      canvas.toBlob((blob) => {
        if (blob) resolve(blob);
        else reject(new Error('Falha ao converter imagem comprimida.'));
      }, mimeType, quality);
    });
  }

  function renameFileExtension(fileName, nextExtension) {
    const baseName = String(fileName || 'arquivo').replace(/\.[^.]+$/, '');
    return `${baseName}${nextExtension}`;
  }

  function mergeEvidenceFiles(currentFiles, incomingFiles) {
    const merged = Array.from(currentFiles || []);
    Array.from(incomingFiles || []).forEach((file) => {
      if (!isAcceptedEvidenceFile(file)) return;
      const alreadyIncluded = merged.some((current) => (
        current.name === file.name &&
        current.size === file.size &&
        current.lastModified === file.lastModified
      ));
      if (!alreadyIncluded) merged.push(file);
    });
    return merged;
  }

  window.QAPPEvidencias = { isDesktopDropEnabled, isAcceptedEvidenceFile, canCompressEvidenceImage, canvasToBlob, renameFileExtension, mergeEvidenceFiles };
}());
